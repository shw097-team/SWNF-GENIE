from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
WS = ROOT.parent
SHARED = WS / "SHARED-RECEIPT-ACCOUNT.jsonl"
STATE = ROOT / "state"
LEDGER = ROOT / "ledger"
SEGMENT_ID = "CARD5-GUARDRAIL-BINDING-2026-12-29"
TICKET_ID = "CARD5-GUARDRAIL-BINDING-2026-12-29-01"
ACTOR = "codex-main-card5-guardrail-binding-2026-12-29"


def canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _read_fd_all(fd: int) -> bytes:
    os.lseek(fd, 0, os.SEEK_SET)
    chunks = []
    while True:
        b = os.read(fd, 1 << 20)
        if not b:
            break
        chunks.append(b)
    return b"".join(chunks)


def _build_event(
    existing_text: str,
    payload: dict[str, Any],
    event_type: str,
    entry_id: str,
    ts: datetime | None = None,
) -> dict[str, Any]:
    lines = [ln for ln in existing_text.splitlines() if ln.strip()]
    prev_digest = None
    seq = 1
    if lines:
        tail = json.loads(lines[-1])
        prev_digest = tail.get("event_digest")
        for ln in lines:
            ev = json.loads(ln)
            if ev.get("segment_id") == SEGMENT_ID:
                seq = max(seq, int(ev.get("segment_seq", 0)) + 1)
    ts = ts or now_utc()
    local = ts.astimezone(timezone(timedelta(hours=8)))
    ev = {
        "schema": "SWNF_SHARED_RECEIPT_EVENT_V1",
        "entry_id": entry_id,
        "event_type": event_type,
        "ticket_id": TICKET_ID,
        "segment_id": SEGMENT_ID,
        "segment_seq": seq,
        "segment_prev_digest": prev_digest,
        "track": "BOARD",
        "track_id": "card5-guardrail-binding-2026-12-29",
        "actor": ACTOR,
        "claim_ceiling": "TEST_ENV_ONLY",
        "host_authenticity_verified": False,
        "ts_local": local.isoformat(timespec="seconds"),
        "ts_utc": ts.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "payload": payload,
    }
    ev["event_digest"] = "sha256:" + hashlib.sha256(
        canonical_json(ev).encode("utf-8")
    ).hexdigest()
    return ev


def append_event(
    account: Path,
    *,
    payload: dict[str, Any],
    event_type: str,
    entry_id: str,
    out_path: Path | None = None,
    attempts: int = 40,
) -> dict[str, Any]:
    account = Path(account)
    account.parent.mkdir(parents=True, exist_ok=True)
    last_error = None
    for attempt in range(1, attempts + 1):
        fd = None
        locked = False
        try:
            fd = os.open(str(account), os.O_RDWR | os.O_CREAT | getattr(os, "O_BINARY", 0), 0o600)
            if os.name == "nt":
                import msvcrt
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            locked = True
            existing = _read_fd_all(fd)
            orig_len = len(existing)
            orig_sha = hashlib.sha256(existing).hexdigest()
            text = existing.decode("utf-8")
            existing_events = [json.loads(ln) for ln in text.splitlines() if ln.strip()]
            # Idempotency and conflict check.
            for idx, prev in enumerate(existing_events):
                if prev.get("entry_id") != entry_id:
                    continue
                if (prev.get("event_type") != event_type
                        or canonical_json(prev.get("payload")) != canonical_json(payload)):
                    raise RuntimeError("ENTRY_ID_CONFLICT_WITH_DIFFERENT_PAYLOAD")
                copy = dict(prev)
                dg = copy.pop("event_digest", None)
                digest_ok = dg == "sha256:" + hashlib.sha256(
                    canonical_json(copy).encode("utf-8")
                ).hexdigest()
                predecessor = existing_events[idx - 1].get("event_digest") if idx > 0 else None
                pred_ok = prev.get("segment_prev_digest") == predecessor
                result = _result(
                    account=account, attempt=attempt, ok=bool(digest_ok and pred_ok),
                    already_present=True, before_count=len(existing_events),
                    after_count=len(existing_events), existing_bytes_unchanged=True,
                    predecessor_chain_ok=pred_ok, event_digest_valid=digest_ok,
                    event=prev, orig_len=orig_len, orig_sha=orig_sha,
                )
                _unlock_close(fd, locked)
                fd = None
                if out_path:
                    out_path.parent.mkdir(parents=True, exist_ok=True)
                    out_path.write_text(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
                return result
            ev = _build_event(text, payload, event_type, entry_id)
            line = canonical_json(ev) + "\n"
            sep = b"" if (not existing or existing.endswith(b"\n")) else b"\n"
            os.lseek(fd, 0, os.SEEK_END)
            os.write(fd, sep + line.encode("utf-8"))
            os.fsync(fd)
            _unlock_close(fd, locked)
            fd = None
            after = account.read_bytes()
            prefix_unchanged = hashlib.sha256(after[:orig_len]).hexdigest() == orig_sha
            lines_after = [ln for ln in after.decode("utf-8").splitlines() if ln.strip()]
            found_idx = None
            for idx, ln in enumerate(lines_after):
                obj = json.loads(ln)
                if obj.get("entry_id") == entry_id and obj.get("event_digest") == ev["event_digest"]:
                    found_idx = idx
                    break
            if found_idx is None:
                raise RuntimeError("READBACK_ENTRY_MISSING")
            found = json.loads(lines_after[found_idx])
            pred_dg = json.loads(lines_after[found_idx - 1]).get("event_digest") if found_idx > 0 else None
            chain_ok = found.get("segment_prev_digest") == pred_dg
            result = _result(
                account=account, attempt=attempt, ok=bool(prefix_unchanged and chain_ok),
                already_present=False, before_count=len(existing_events),
                after_count=len(lines_after), existing_bytes_unchanged=prefix_unchanged,
                predecessor_chain_ok=chain_ok, event_digest_valid=True, event=found,
                orig_len=orig_len, orig_sha=orig_sha,
            )
            if out_path:
                out_path.parent.mkdir(parents=True, exist_ok=True)
                out_path.write_text(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
            return result
        except Exception as exc:  # noqa: BLE001
            last_error = str(exc)
            if fd is not None:
                _unlock_close(fd, locked)
                fd = None
            time.sleep(0.05 * min(attempt, 20))
    raise RuntimeError(f"SHARED_RECEIPT_APPEND_FAILED: {last_error}")


def _unlock_close(fd: int, locked: bool) -> None:
    if locked:
        try:
            os.lseek(fd, 0, os.SEEK_SET)
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(fd, fcntl.LOCK_UN)
        except OSError:
            pass
    os.close(fd)


def _result(
    *, account: Path, attempt: int, ok: bool, already_present: bool,
    before_count: int, after_count: int, existing_bytes_unchanged: bool,
    predecessor_chain_ok: bool, event_digest_valid: bool, event: dict[str, Any],
    orig_len: int, orig_sha: str,
) -> dict[str, Any]:
    return {
        "schema": "CARD5_SHARED_RECEIPT_APPEND_RESULT/1",
        "ok": ok,
        "account": str(account),
        "attempt": attempt,
        "already_present": already_present,
        "idempotent_no_write": already_present,
        "existing_line_count": before_count,
        "after_line_count": after_count,
        "existing_bytes_unchanged": existing_bytes_unchanged,
        "prefix_sha256_before": orig_sha,
        "prefix_len_before": orig_len,
        "predecessor_chain_ok": predecessor_chain_ok,
        "event_digest_valid": event_digest_valid,
        "readback_found": True,
        "event": event,
        "mode": "file_byte_lock_read_tail_append_fsync_readback",
        "claim_ceiling": "TEST_ENV_ONLY",
    }


def verify_own_segment(account: Path) -> dict[str, Any]:
    """Verify this ticket's events against the shared append-only hash chain.

    The shared account is appended concurrently by other tracks, so another
    track's event may appear between two of this ticket's own events. The
    authoritative linkage for every event is the immediate predecessor line in
    the whole account (`segment_prev_digest` == previous line's
    `event_digest`); own events must additionally carry consecutive
    `segment_seq` 1..N in file order. Contiguity of own events is reported but
    is not required.
    """
    account = Path(account)
    rows = [json.loads(ln) for ln in account.read_text(encoding="utf-8").splitlines() if ln.strip()]
    own = [r for r in rows if r.get("segment_id") == SEGMENT_ID]
    errors = []
    interleaved_gaps = 0
    prev_idx = None
    for i, r in enumerate(own):
        body = {k: v for k, v in r.items() if k != "event_digest"}
        calc = "sha256:" + hashlib.sha256(canonical_json(body).encode()).hexdigest()
        if r.get("event_digest") != calc:
            errors.append(f"EVENT_DIGEST_MISMATCH:{r.get('entry_id')}")
        idx = rows.index(r)
        actual = rows[idx - 1].get("event_digest") if idx > 0 else None
        if r.get("segment_prev_digest") != actual:
            errors.append(f"SEGMENT_PREV_MISMATCH:{r.get('entry_id')}")
        if r.get("segment_seq") != i + 1:
            errors.append(f"SEGMENT_SEQ_MISMATCH:{r.get('entry_id')}")
        if prev_idx is not None and idx != prev_idx + 1:
            interleaved_gaps += 1
        prev_idx = idx
    return {
        "ok": len(errors) == 0,
        "segment_id": SEGMENT_ID,
        "own_event_count": len(own),
        "chain_semantics": "WHOLE_FILE_PREDECESSOR_HASH_CHAIN_WITH_CONSECUTIVE_SEGMENT_SEQ; other-track interleaving allowed",
        "own_events_contiguous": interleaved_gaps == 0,
        "interleaved_gap_count": interleaved_gaps,
        "events": [{
            "entry_id": r.get("entry_id"), "event_type": r.get("event_type"),
            "segment_seq": r.get("segment_seq"), "event_digest": r.get("event_digest"),
            "line_number": rows.index(r) + 1,
        } for r in own],
        "errors": errors,
    }


def payload_opening() -> tuple[str, str, dict[str, Any]]:
    criterion = json.loads((ROOT / "policy" / "CRITERION-REVISION-FINAL.json").read_text(encoding="utf-8"))
    recon = json.loads((ROOT / "scope" / "CARD5-116-RECONCILIATION.json").read_text(encoding="utf-8"))
    live = json.loads((ROOT / "state" / "live-contacts-baseline.json").read_text(encoding="utf-8"))
    return (
        "CARD5-GUARDRAIL-BINDING-OPENED-2026-12-29",
        "CARD5_GUARDRAIL_BINDING_OPENED",
        {
            "ticket": TICKET_ID,
            "goal_id": "G-CARD5-GUARDRAIL-BINDING-2026-12-29",
            "plan_id": "P-CARD5-GUARDRAIL-BINDING-R1",
            "criterion_revision": criterion["criterion_revision"],
            "criterion_digest": criterion["criterion_digest"],
            "denominator_current": recon["frozen_denominator"]["current_count"],
            "denominator_target": recon["frozen_denominator"]["target"],
            "exclusions_rows": recon["exclusions"]["row_count"],
            "live_read_contacts": len(live["reads"]),
            "live_write_contacts": len(live["writes"]),
            "subagents_read_only": True,
            "write_scope": "own ticket plus append-only shared receipt summaries",
            "claim_ceiling": "TEST_ENV_ONLY",
            "full_enforce_enabled": False,
            "auto_enable_permitted_now": False,
        },
    )


def payload_criterion() -> tuple[str, str, dict[str, Any]]:
    criterion = json.loads((ROOT / "policy" / "CRITERION-REVISION-FINAL.json").read_text(encoding="utf-8"))
    recon = json.loads((ROOT / "scope" / "CARD5-116-RECONCILIATION.json").read_text(encoding="utf-8"))
    subject = json.loads((ROOT / "scope" / "SUBJECT-RECONCILIATION-PRE-POST-CARD28.json").read_text(encoding="utf-8"))
    return (
        "CARD5-CRITERION-FINAL-ADOPTED-2026-12-29",
        "CARD5_CRITERION_FINAL_ADOPTED_2026_12_29",
        {
            "ticket": TICKET_ID,
            "single_governance_batch_entry": True,
            "criterion_id": criterion["criterion_id"],
            "criterion_revision": criterion["criterion_revision"],
            "criterion_digest": criterion["criterion_digest"],
            "owner_adopted_at_local": criterion["owner_adoption"]["adopted_at_local"],
            "owner_adopted_at_utc": criterion["owner_adoption"]["adopted_at_utc"],
            "adopted_text": criterion["owner_adoption"]["adopted_text"],
            "thresholds": criterion["thresholds"],
            "wilson_formula": criterion["wilson_formula"],
            "segment_classification_frozen": criterion["segment_classification"],
            "peeking_protection": criterion["peeking_protection"],
            "retrospective_applicability": criterion["retrospective_applicability"],
            "denominator_reconciliation": {
                "current": recon["frozen_denominator"]["current_count"],
                "target": recon["frozen_denominator"]["target"],
                "frozen_items_sha_ok": recon["frozen_denominator"]["frozen_items_sha_ok"],
                "exclusions_rows": recon["exclusions"]["row_count"],
                "exclusions_overlap_count": recon["exclusions"]["overlap_count"],
                "reconciliation_ok": recon["denominator_reconciliation_ok"],
            },
            "subject_disposition": subject["disposition"],
            "effective_path": "SHARED-RECEIPT-ACCOUNT.jsonl single append-only entry; readback + hash chain verified",
            "canary_criteria_not_modified": True,
            "canary_state_semantics_not_modified": True,
            "no_full_enforce_enablement": True,
        },
    )


def payload_closing() -> tuple[str, str, dict[str, Any]]:
    exit_gate = json.loads((ROOT / "EXIT-GATE.json").read_text(encoding="utf-8"))
    seal_receipt = json.loads((ROOT / "seal" / "SEAL-RECEIPT.json").read_text(encoding="utf-8")) if (ROOT / "seal" / "SEAL-RECEIPT.json").exists() else {}
    return (
        "CARD5-GUARDRAIL-BINDING-CLOSED-2026-12-29",
        "CARD5_GUARDRAIL_BINDING_CLOSED",
        {
            "ticket": TICKET_ID,
            "goal_id": "G-CARD5-GUARDRAIL-BINDING-2026-12-29",
            "binding_counts": exit_gate.get("binding_counts"),
            "binding_matrix_digest": exit_gate.get("binding_matrix_digest"),
            "fault_matrix_digest": exit_gate.get("fault_matrix_digest"),
            "watcher_first_tick_ok": exit_gate.get("watcher_first_tick_ok"),
            "synthetic_300_rehearsal_ok": exit_gate.get("synthetic_300_rehearsal_ok"),
            "second_seat_blocking_count": exit_gate.get("second_seat_blocking_count"),
            "second_seat_verdict": exit_gate.get("second_seat_verdict"),
            "seal_readback_restore_ok": exit_gate.get("seal_readback_restore_ok", seal_receipt.get("ok")),
            "seal_digest": exit_gate.get("seal_digest", seal_receipt.get("seal_digest")),
            "seal_archive_sha256": seal_receipt.get("archive_sha256"),
            "full_enforce_enabled": False,
            "auto_enable": False,
            "remaining_blockers_to_auto_enable": exit_gate.get("remaining_blockers_to_auto_enable", []),
            "claim_ceiling": "TEST_ENV_ONLY",
            "next_phase_awaits_owner": True,
        },
    )


def payload_contacts() -> tuple[str, str, dict[str, Any]]:
    live = json.loads((ROOT / "state" / "live-contacts-baseline.json").read_text(encoding="utf-8"))
    return (
        "CARD5-GUARDRAIL-BINDING-CONTACTS-REFRESH-2026-12-29",
        "CARD5_GUARDRAIL_BINDING_CONTACTS_REFRESH",
        {
            "ticket": TICKET_ID,
            "pre_effect_live_read_contacts": 31,
            "pre_effect_live_write_contacts": len(live.get("writes") or []),
            "opening_event_recorded_read_contacts": 30,
            "additive_contact_added_before_first_live_executor_run": "LIVE-31 BOARD Card18 proposal pack (read-only digest)",
            "current_contact_inventory_ref": "config/LIVE-CONTACTS.tsv",
            "baseline_captured_at_utc": live.get("captured_at_utc"),
            "reason": "Opening line 144 was appended before LIVE-31 was added additively; this governance note reconciles the count without rewriting the opening bytes.",
            "live_reads_snapshot": [
                {"id": r.get("id"), "path": r.get("path"), "exists": r.get("exists"), "sha256": r.get("sha256")}
                for r in live.get("reads") or []
            ],
            "claim_ceiling": "TEST_ENV_ONLY",
        },
    )


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--event", choices=["opening", "criterion", "contacts", "closing", "all", "verify"], default="all")
    ap.add_argument("--account", default=str(SHARED))
    args = ap.parse_args()
    account = Path(args.account)
    if args.event == "verify":
        print(json.dumps(verify_own_segment(account), ensure_ascii=False, indent=2))
        return 0 if verify_own_segment(account)["ok"] else 2
    events = []
    if args.event in ("opening", "all"):
        events.append(("opening", payload_opening()))
    if args.event in ("criterion", "all"):
        events.append(("criterion", payload_criterion()))
    if args.event in ("contacts", "all"):
        events.append(("contacts", payload_contacts()))
    if args.event in ("closing", "all"):
        events.append(("closing", payload_closing()))
    results = []
    for key, (entry_id, etype, payload) in events:
        if key == "closing" and not (ROOT / "EXIT-GATE.json").exists():
            print(json.dumps({"ok": False, "error": "CLOSING_REQUIRES_EXIT_GATE"}, ensure_ascii=False))
            return 2
        out_path = LEDGER / f"shared-receipt-{key}-append.json"
        res = append_event(account, payload=payload, event_type=etype, entry_id=entry_id, out_path=out_path)
        results.append({"key": key, **{k: res[k] for k in (
            "ok", "already_present", "after_line_count", "existing_bytes_unchanged",
            "predecessor_chain_ok", "event_digest_valid",
        )}, "event": {k: res["event"].get(k) for k in (
            "entry_id", "event_type", "segment_id", "segment_seq", "segment_prev_digest", "event_digest",
        )}})
        if not res["ok"]:
            print(json.dumps({"ok": False, "results": results}, ensure_ascii=False, indent=2))
            return 3
    verify = verify_own_segment(account)
    summary = {
        "schema": "CARD5_SHARED_RECEIPT_APPEND_SUMMARY/1",
        "ticket_id": TICKET_ID,
        "segment_id": SEGMENT_ID,
        "account": str(account),
        "results": results,
        "own_segment_verification": verify,
        "ok": bool(verify["ok"] and all(r["ok"] for r in results)),
        "claim_ceiling": "TEST_ENV_ONLY",
        "append_mode": "concurrent-safe file byte lock + tail read + fsync + readback + hash-chain verification",
    }
    summary["summary_digest"] = "sha256:" + hashlib.sha256(canonical_json(summary).encode()).hexdigest()
    (ROOT / "ledger" / "SHARED-RECEIPT-APPEND-SUMMARY.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if summary["ok"] else 3


if __name__ == "__main__":
    raise SystemExit(main())
