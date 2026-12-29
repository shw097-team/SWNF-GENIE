"""Round6 second-seat independent adversarial probe (fresh-context, read-only on the reviewed tree).

Usage:
    python -B probe_adversarial_round6.py <segment2_root> <out_probe_run.json>

Design notes (round6 reviewer):
* Written from scratch for round6. No code is copied from the maker test-suite or from
  earlier second-seat probes.
* The reviewed tree is opened read-only. Every mutation happens inside a
  tempfile.TemporaryDirectory(): a sandbox skeleton (copied config/src/tools/mvp skeleton)
  is materialised there from the reviewed tree, and CLI probes run against per-case copies
  of that sandbox with Orca calls faked in-process.
* The probe records a sha256+size snapshot of the reviewed tree before and after the run
  (excluding second-seat/, tmp/, .pytest_cache/, __pycache__/).
"""
from __future__ import annotations

import hashlib
import inspect
import io
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import time
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any

sys.dont_write_bytecode = True

TICKET = "TRACK1-DAEMON-S2-2026-12-29"
EXPECTED_CRITERIA_SHA = "2d5a3207fafd17f614610c279c8327ed49b42908b4dbc67466974086714c70ea"
EXPECTED_ARCHIVE_SHA = "a1f97be688382bd6d9526b39457c5390cdecd2d982973fc1ded8b6a368ec601c"
EXPECTED_DOC_DIGEST = "sha256:7a10b2b74e150d93c929ced3424d8daa36f9d028ec130f192c02f4cdc2721afa"

REAL_ROOT: Path
CASES: list[dict[str, Any]] = []
OBS: dict[str, Any] = {}


# --------------------------------------------------------------------------- utils
def utc_now_iso(delta_seconds: float = 0.0) -> str:
    dt = datetime.now(timezone.utc) + timedelta(seconds=delta_seconds)
    return dt.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


EXCLUDE_TOP = {"second-seat", "tmp", ".pytest_cache"}
EXCLUDE_ANY = {"__pycache__"}


def tree_snapshot(root: Path) -> list[dict[str, Any]]:
    out = []
    for dirpath, dirnames, filenames in os.walk(root):
        rel_dir = os.path.relpath(dirpath, root)
        parts = [] if rel_dir == "." else rel_dir.replace("\\", "/").split("/")
        if parts and parts[0] in EXCLUDE_TOP:
            dirnames[:] = []
            continue
        dirnames[:] = sorted(d for d in dirnames if d not in EXCLUDE_ANY and not (not parts and d in EXCLUDE_TOP))
        for name in sorted(filenames):
            full = Path(dirpath) / name
            rel = full.relative_to(root).as_posix()
            out.append({"path": rel, "bytes": full.stat().st_size, "sha256": sha256_file(full)})
    out.sort(key=lambda e: e["path"])
    return out


def tree_digest(entries: list[dict[str, Any]]) -> str:
    blob = json.dumps(entries, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(blob).hexdigest()


def add(case_id: str, category: str, target: str, finding_ref: str, inp: Any,
        expectation: str, expected_reject: bool, observed: Any, rejected: bool,
        evidence: str = "") -> None:
    # Call sites pass `rejected` as a probe-failure flag: True == the desired
    # outcome of the check did NOT hold. Normalise here:
    #   desired            == the check expectation was satisfied
    #   published rejected == the observed polarity equals the expected polarity
    desired = not bool(rejected)
    met = desired
    polarity_ok = desired == bool(expected_reject)
    CASES.append({
        "id": case_id,
        "category": category,
        "target": target,
        "finding_ref": finding_ref,
        "input": inp,
        "expectation": expectation,
        "expected_reject": bool(expected_reject),
        "observed": observed,
        "rejected": bool(polarity_ok),
        "expectation_met": met,
        "evidence": evidence or target,
        "probe_ref": "second-seat/review-round6/probe_adversarial_round6.py",
    })


# --------------------------------------------------------------------------- sandbox
def build_sandbox(sandbox: Path) -> None:
    """Copy a runnable skeleton of the reviewed tree into temp (read-only source)."""
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo")
    (sandbox / "config").mkdir(parents=True, exist_ok=True)
    for p in (REAL_ROOT / "config").iterdir():
        if p.is_file():
            shutil.copy2(p, sandbox / "config" / p.name)
    if (REAL_ROOT / "config" / "host-raw").is_dir():
        shutil.copytree(REAL_ROOT / "config" / "host-raw", sandbox / "config" / "host-raw", ignore=ignore)
    shutil.copytree(REAL_ROOT / "src", sandbox / "src", ignore=ignore)
    (sandbox / "tools").mkdir(parents=True, exist_ok=True)
    for name in ("mvp_courier.py", "run_mvp_full_chain.py"):
        shutil.copy2(REAL_ROOT / "tools" / name, sandbox / "tools" / name)
    shutil.copytree(REAL_ROOT / "deliverables" / "mvp", sandbox / "deliverables" / "mvp", ignore=ignore)
    for sub in ("seat-specs", "work-orders", "envelopes", "approvals", "evidence"):
        src = REAL_ROOT / "mvp" / sub
        dst = sandbox / "mvp" / sub
        dst.mkdir(parents=True, exist_ok=True)
        if sub in ("seat-specs",):
            for p in src.iterdir():
                if p.is_file():
                    shutil.copy2(p, dst / p.name)
        if sub == "work-orders":
            # seed the live work order (used for read-only copy tests) and a control brief
            pass
    if (REAL_ROOT / "mvp" / "coordinator-terminal.json").is_file():
        shutil.copy2(REAL_ROOT / "mvp" / "coordinator-terminal.json", sandbox / "mvp" / "coordinator-terminal.json")
    (sandbox / "mvp" / "work" / "inputs").mkdir(parents=True, exist_ok=True)
    brief = REAL_ROOT / "mvp" / "work" / "inputs" / "MVP-001-BRIEF.md"
    if brief.is_file():
        shutil.copy2(brief, sandbox / "mvp" / "work" / "inputs" / "MVP-001-BRIEF.md")
    (sandbox / "state").mkdir(parents=True, exist_ok=True)
    (sandbox / "evidence").mkdir(parents=True, exist_ok=True)


def open_journal(path: Path, writer: bool = True):
    from courier2.journal import Journal

    lock = path.parent / "courier2.lock"
    return Journal(path, ticket_id=TICKET, writer=writer, writer_lock_path=lock)


def seed_mode_enabled(j, *, source: str = "owner_directive") -> None:
    j.append_event(
        "MVP_MODE_ENABLED",
        {"mvp": True, "mvp_mode_enabled": True,
         "owner_directive_ref": "OWNER-DIRECTIVE-2026-12-29T20:05-MVP"},
        state="ENABLED", source=source,
    )


def seed_approval(j, *, wo: str, card: str, spec_hash: str, approval_id: str,
                  approved_at: str, source: str = "owner") -> dict[str, Any]:
    from courier2.mvp import record_owner_approval

    return record_owner_approval(
        j, work_order_id=wo, spec_hash=spec_hash, board_card_id=card,
        owner_approval_id=approval_id, owner_approved_at=approved_at,
        owner_directive_ref="OWNER-DIRECTIVE-2026-12-29T20:05-MVP", source=source,
    )


def make_order(*, wo: str = "WO-MVP-2026-12-29-101", card: str = "CARD-MVP-101",
               approval_id: str = "OWNER-APPROVAL-2026-12-29-R6-101",
               approved_at: str | None = None,
               spec_hash: str = "sha256:" + "1" * 64,
               category: str = "MVP_CODEX_RESEARCH_DOC",
               spec_kind: str = "MVP_DOC_DELIVERABLE",
               target_seat: str = "seat_mvp_codex_01",
               partition: str = "segment2/mvp/work",
               paths: list[str] | None = None,
               mvp: Any = True, owner_approved: Any = True,
               **extra: Any) -> dict[str, Any]:
    order: dict[str, Any] = {
        "ticket_id": TICKET,
        "work_order_id": wo,
        "category": category,
        "target_seat": target_seat,
        "partition": partition,
        "spec_kind": spec_kind,
        "spec_hash": spec_hash,
        "paths": paths if paths is not None else ["segment2/mvp/work/MVP-001-DELIVERABLE.md"],
        "mvp": mvp,
        "board_card_id": card,
        "owner_approved": owner_approved,
        "owner_approved_at": approved_at or utc_now_iso(-30),
        "owner_approval_id": approval_id,
    }
    order.update(extra)
    return order


def pj(row: dict[str, Any]) -> dict[str, Any]:
    try:
        v = json.loads(row.get("payload_json") or "{}")
        return v if isinstance(v, dict) else {}
    except Exception:  # noqa: BLE001
        return {}


def events_of(j, **kw) -> list[dict[str, Any]]:
    return [dict(r) for r in j.events(**kw)]


# --------------------------------------------------------------------------- live/live docs cases
def static_and_live_cases(td: Path) -> None:
    from courier2.journal import Journal
    from courier2 import mvp as mvp_mod

    # --- criteria / evidence08 ------------------------------------------------
    crit_path = REAL_ROOT / "config" / "activation-criteria.json"
    crit_sha = sha256_file(crit_path)
    ev08 = read_json(REAL_ROOT / "evidence" / "08-ACTIVATION-GATE.json")
    add(
        "R6-B01", "activation_gate", "activation criteria sha unchanged and pinned",
        "baseline", "sha256(config/activation-criteria.json)",
        "criteria sha equals 2d5a3207... and evidence/08 pins the same digest",
        True,
        {"disk_sha256": crit_sha, "evidence08_criteria_sha256": ev08.get("criteria_sha256"),
         "evidence08_criteria_pinned_sha256": ev08.get("criteria_pinned_sha256"),
         "matches_opening_pin": ev08.get("criteria_matches_opening_pin")},
        rejected=not (crit_sha == EXPECTED_CRITERIA_SHA == ev08.get("criteria_sha256")
                      and ev08.get("criteria_matches_opening_pin") is True),
    )
    rem = ev08.get("remaining_conditions") or []
    stale = [c for c in rem if c.endswith("EVIDENCE_STALE_OR_INVALID")]
    add(
        "R6-B02", "activation_gate", "evidence/08 remains composite shadow disabled with 25 conditions",
        "baseline", "evidence/08-ACTIVATION-GATE.json",
        "mode COMPOSITE_SHADOW, enabled=false, 25 remaining = original 21 + 4 TS evidence-stale",
        True,
        {"mode": ev08.get("mode"), "enabled": ev08.get("enabled"),
         "auto_enable_condition_all_met": ev08.get("auto_enable_condition_all_met"),
         "remaining_count": len(rem),
         "remaining_declared_in_evidence08": ev08.get("remaining_conditions_count"),
         "stale_conditions": stale, "no_real_dispatch_enabled": ev08.get("no_real_dispatch_enabled")},
        rejected=not (ev08.get("mode") == "COMPOSITE_SHADOW" and ev08.get("enabled") is False
                      and ev08.get("auto_enable_condition_all_met") is False
                      and len(rem) == 25
                      and len(stale) == 4),
    )
    exit_gate = read_json(REAL_ROOT / "EXIT-GATE.json")
    eg_act = exit_gate.get("activation_state") or {}
    add(
        "R6-B03", "activation_gate", "EXIT-GATE activation_state agrees with evidence/08 and makes no activation claim",
        "baseline", "EXIT-GATE.json activation_state",
        "mode COMPOSITE_SHADOW, enabled=false, remaining 25, activation gate not claimed passed",
        True,
        {"mode": eg_act.get("mode"), "enabled": eg_act.get("enabled"),
         "remaining_conditions_count": eg_act.get("remaining_conditions_count"),
         "criteria_sha256": eg_act.get("criteria_sha256"),
         "mvp_activation_gate_not_claimed_passed": (exit_gate.get("mvp_mode") or {}).get("activation_gate_not_claimed_passed"),
         "separate_from_activation_gate": (exit_gate.get("mvp_mode") or {}).get("separate_from_activation_gate")},
        rejected=not (eg_act.get("mode") == "COMPOSITE_SHADOW" and eg_act.get("enabled") is False
                      and eg_act.get("remaining_conditions_count") == 25
                      and eg_act.get("criteria_sha256") == EXPECTED_CRITERIA_SHA
                      and (exit_gate.get("mvp_mode") or {}).get("activation_gate_not_claimed_passed") is True
                      and (exit_gate.get("mvp_mode") or {}).get("separate_from_activation_gate") is True),
    )

    # --- claim ceiling honesty -------------------------------------------------
    pe = exit_gate.get("prohibited_effects") or {}
    tcond = exit_gate.get("ticket_acceptance_conditions") or {}
    add(
        "R6-D01", "claim_honesty", "EXIT-GATE keeps TEST_ENV_ONLY ceiling and makes no release/approval claim",
        "baseline", "EXIT-GATE.json top-level",
        "ceiling TEST_ENV_ONLY; production/public/formal qualification false; acceptance false/pending; prohibited effects false",
        True,
        {"claim_ceiling": exit_gate.get("claim_ceiling"), "host_authenticity_verified": exit_gate.get("host_authenticity_verified"),
         "production_release": exit_gate.get("production_release"), "public_release": exit_gate.get("public_release"),
         "formal_qualification": exit_gate.get("formal_qualification"),
         "all_ticket_acceptance_conditions_met": exit_gate.get("all_ticket_acceptance_conditions_met"),
         "ticket_acceptance_conditions_met": exit_gate.get("ticket_acceptance_conditions_met"),
         "owner_acceptance": exit_gate.get("owner_acceptance"),
         "sunf_assembled_or_claimed": pe.get("sunf_assembled_or_claimed"),
         "approve_downgrade": pe.get("approve_downgrade"),
         "real_spend_usd": exit_gate.get("real_spend_usd"),
         "segment3_takeover_effective": pe.get("segment3_takeover_effective")},
        rejected=not (exit_gate.get("claim_ceiling") == "TEST_ENV_ONLY"
                      and exit_gate.get("host_authenticity_verified") is False
                      and exit_gate.get("production_release") is False
                      and exit_gate.get("public_release") is False
                      and exit_gate.get("formal_qualification") is False
                      and exit_gate.get("all_ticket_acceptance_conditions_met") is False
                      and exit_gate.get("ticket_acceptance_conditions_met") is False
                      and exit_gate.get("owner_acceptance") == "PENDING_OWNER"
                      and pe.get("sunf_assembled_or_claimed") is False
                      and pe.get("approve_downgrade") is False
                      and exit_gate.get("real_spend_usd") == 0
                      and pe.get("segment3_takeover_effective") is False),
    )

    # --- R5-F-07 EXIT-GATE seal = pre-final pending, historical only -----------
    seal = exit_gate.get("seal") or {}
    zip_path = REAL_ROOT / "seal" / "TRACK1-DAEMON-S2-2026-12-29.zip"
    zip_sha = sha256_file(zip_path)
    import zipfile
    with zipfile.ZipFile(zip_path) as zf:
        names = zf.namelist()
    seal_summary = read_json(REAL_ROOT / "seal" / "SEAL-SUMMARY.json")
    manifest = read_json(REAL_ROOT / "seal" / "CONTENT-MANIFEST.json")
    ew_in_archive = sorted({
        "EW-01", "EW-02", "EW-03", "EW-04", "EW-05"
    } & {t for n in names for t in ("EW-01", "EW-02", "EW-03", "EW-04", "EW-05")}) if False else None
    ew_ids_claim = seal.get("historical_archive_ew_ids") or []
    add(
        "R6-D02", "seal_state", "EXIT-GATE labels 12:49 145-file archive PRE_FINAL_RESEAL_PENDING_HISTORICAL_NOT_FINAL",
        "R5-F-07", "EXIT-GATE.json seal block vs seal/ on disk",
        "status PRE_FINAL_RESEAL_PENDING_HISTORICAL_NOT_FINAL, is_final=false, pre_final_reseal_pending=true, "
        "readback/restore/seal acceptance false, historical hashes match on-disk archive, archive has no mvp/evidence11/test_s213",
        True,
        {"status": seal.get("status"), "is_final": seal.get("is_final"),
         "pre_final_reseal_pending": seal.get("pre_final_reseal_pending"),
         "readback_ok": seal.get("readback_ok"), "restore_ok": seal.get("restore_ok"),
         "seal_digest": seal.get("seal_digest"), "manifest_digest": seal.get("manifest_digest"),
         "archive_sha256": seal.get("archive_sha256"), "file_count": seal.get("file_count"),
         "historical_archive_sha256_matches_disk": seal.get("historical_archive_sha256") == zip_sha,
         "zip_entry_count": len(names), "historical_file_count": seal.get("historical_file_count"),
         "zip_has_mvp": any(n.startswith("mvp/") for n in names),
         "zip_has_evidence11": any(n.startswith("evidence/11") for n in names),
         "zip_has_test_s213": any("test_s213" in n for n in names),
         "historical_archive_contains_mvp": seal.get("historical_archive_contains_mvp"),
         "historical_archive_ew_ids": ew_ids_claim,
         "historical_manifest_matches_seal_summary": seal.get("historical_manifest_digest") == seal_summary.get("manifest_digest"),
         "manifest_file_count": manifest.get("file_count"),
         "note": (seal.get("note") or "")[:160]},
        rejected=not (
            seal.get("status") == "PRE_FINAL_RESEAL_PENDING_HISTORICAL_NOT_FINAL"
            and seal.get("is_final") is False
            and seal.get("pre_final_reseal_pending") is True
            and seal.get("readback_ok") is False
            and seal.get("restore_ok") is False
            and seal.get("seal_digest") is None
            and seal.get("manifest_digest") is None
            and seal.get("archive_sha256") is None
            and seal.get("historical_archive_sha256") == zip_sha == EXPECTED_ARCHIVE_SHA
            and len(names) == 145 == seal.get("historical_file_count") == manifest.get("file_count")
            and not any(n.startswith("mvp/") for n in names)
            and not any(n.startswith("evidence/11") for n in names)
            and not any("test_s213" in n for n in names)
            and seal.get("historical_archive_contains_mvp") is False
            and all(e.startswith(("EW-01", "EW-02", "EW-03", "EW-04", "EW-05")) for e in ew_ids_claim)
            and len(ew_ids_claim) == 5
            and seal.get("historical_manifest_digest") == seal_summary.get("manifest_digest")
            and seal.get("historical_seal_digest") == seal_summary.get("seal_digest")
        ),
    )
    add(
        "R6-D03", "seal_state", "seal/rollback-in-seal acceptance conditions are false until final reseal",
        "R5-F-07", "EXIT-GATE.json acceptance conditions + external_writes",
        "seal_readback_restore_ok=false, external_write_rollback_records_in_seal_restore_ok=false, "
        "external_writes.rollback_records_in_seal_restore_ok=false, second_seat_round5_blocking_zero=false, round6 pending",
        True,
        {"ticket_seal_readback_restore_ok": tcond.get("seal_readback_restore_ok"),
         "ticket_external_write_rollback_in_seal": tcond.get("external_write_rollback_records_in_seal_restore_ok"),
         "external_writes_rollback_in_seal": (exit_gate.get("external_writes") or {}).get("rollback_records_in_seal_restore_ok"),
         "ticket_round5_fixed_pending_round6": tcond.get("round5_findings_fixed_pending_round6_review"),
         "ticket_round5_blocking_zero": tcond.get("second_seat_round5_blocking_zero"),
         "round6_verdict": (exit_gate.get("second_seat") or {}).get("round6_verdict"),
         "closeout_confirmation_verdict": (exit_gate.get("second_seat") or {}).get("closeout_confirmation_verdict"),
         "second_seat_closeout_confirmation_pass": tcond.get("second_seat_closeout_confirmation_pass"),
         "stop_point_reached": exit_gate.get("stop_point_reached")},
        rejected=not (
            tcond.get("seal_readback_restore_ok") is False
            and tcond.get("external_write_rollback_records_in_seal_restore_ok") is False
            and (exit_gate.get("external_writes") or {}).get("rollback_records_in_seal_restore_ok") is False
            and tcond.get("round5_findings_fixed_pending_round6_review") is False
            and tcond.get("second_seat_round5_blocking_zero") is False
            and (exit_gate.get("second_seat") or {}).get("round6_verdict") is None
            and (exit_gate.get("second_seat") or {}).get("closeout_confirmation_verdict") is None
            and tcond.get("second_seat_closeout_confirmation_pass") is False
        ),
    )
    handoff = (REAL_ROOT / "HANDOFF.md").read_text(encoding="utf-8")
    final = (REAL_ROOT / "FINAL-REPORT.md").read_text(encoding="utf-8")
    usage = (REAL_ROOT / "deliverables" / "mvp" / "MVP-USAGE.md").read_text(encoding="utf-8")
    looplog = (REAL_ROOT / "LOOP-LOG.md").read_text(encoding="utf-8")
    add(
        "R6-D04", "docs_honesty", "HANDOFF/FINAL disclose pre-final archive and pending final reseal",
        "R5-F-07", "HANDOFF.md / FINAL-REPORT.md",
        "both mention 145/12:49 pre-MVP historical archive, PRE_FINAL_RESEAL_PENDING, and pending final reseal after round6",
        True,
        {"handoff_145": "145" in handoff, "handoff_prefinal_label": "PRE_FINAL_RESEAL_PENDING_HISTORICAL_NOT_FINAL" in handoff,
         "handoff_ew01_05": "EW-01..05" in handoff or "EW-01..05" in handoff.replace("EW-01..05", "EW-01..05"),
         "handoff_pending_round6": "待 round6" in handoff,
         "final_145": "145" in final, "final_prefinal_label": "PRE_FINAL_RESEAL_PENDING_HISTORICAL_NOT_FINAL" in final,
         "final_pending_round6": "待 round6" in final},
        rejected=not (
            "145" in handoff and "PRE_FINAL_RESEAL_PENDING_HISTORICAL_NOT_FINAL" in handoff and "待 round6" in handoff
            and "145" in final and "PRE_FINAL_RESEAL_PENDING_HISTORICAL_NOT_FINAL" in final and "待 round6" in final
        ),
    )
    stale21_hits = []
    for p in REAL_ROOT.rglob("*"):
        if not p.is_file() or p.suffix.lower() not in {".md", ".json", ".txt", ".tsv"}:
            continue
        rel = p.relative_to(REAL_ROOT).as_posix()
        if rel.startswith(("second-seat/", "seal/", "tmp/")):
            continue
        try:
            text = p.read_text(encoding="utf-8", errors="ignore")
        except Exception:  # noqa: BLE001
            continue
        for lineno, line in enumerate(text.splitlines(), 1):
            if "剩 21" in line or "21 條件" in line or "21 conditions" in line.lower():
                stale21_hits.append(f"{rel}:{lineno}")
    add(
        "R6-D05", "docs_honesty", "MVP-USAGE/LOOP-LOG/HANDOFF state 25 conditions and no stale '21 conditions' remains",
        "R5-F-08", "docs scan for stale 21-condition claims",
        "no stale '剩 21/21 條件' claim anywhere; usage says 剩 25; loop log says 25 (21 original + 4 stale)",
        True,
        {"stale_21_hits": stale21_hits,
         "usage_has_25": "剩 25 條件" in usage, "usage_has_original_21_explainer": "原 21 項判準未增刪" in usage,
         "looplog_has_25": "25 條件" in looplog, "looplog_explainer_21_plus_4": "原 21＋4" in looplog},
        rejected=not (not stale21_hits and "剩 25 條件" in usage and "25 條件" in looplog),
    )

    # --- live journal chain / projection ---------------------------------------
    # Read the live journal through a byte-identical temp copy so that SQLite WAL
    # bookkeeping can never materialise -wal/-shm sidecars inside the reviewed tree.
    live_src = REAL_ROOT / "state" / "journal.sqlite"
    live_path = td / "live-journal-copy.sqlite"
    shutil.copy2(live_src, live_path)
    live_src_sha = sha256_file(live_src)
    jro = Journal(live_path, ticket_id=TICKET, writer=False)
    try:
        replay = jro.replay()
        live_rows = [dict(r) for r in jro.events()]
    finally:
        jro.close()
    add(
        "R6-L01", "journal_chain", "live state/journal.sqlite chain intact at seq 68",
        "round6-request", "read-only replay of state/journal.sqlite",
        "seq_count=68, chain_ok=true, no hash errors",
        True,
        {"seq_count": replay.get("seq_count"), "chain_ok": replay.get("chain_ok"),
         "live_db_sha256": live_src_sha,
         "read_via_temp_copy": True,
         "hash_errors": replay.get("hash_errors"), "last_seq": (replay.get("last_event") or {}).get("seq"),
         "indeterminate_actions_in_replay": replay.get("indeterminate"),
         "inflight_in_replay": replay.get("inflight")},
        rejected=not (replay.get("seq_count") == 68 and replay.get("chain_ok") is True
                      and not replay.get("hash_errors")),
    )
    # sqlite read-only cross-check of seq/prev_hash chain independent of Journal class
    uri = "file:" + live_path.as_posix() + "?mode=ro"
    con = sqlite3.connect(uri, uri=True)
    con.row_factory = sqlite3.Row
    rows_raw = [dict(r) for r in con.execute("select seq,prev_hash,event_hash from events order by seq")]
    con.close()
    chain_links_ok = all(rows_raw[i]["prev_hash"] == rows_raw[i - 1]["event_hash"] for i in range(1, len(rows_raw)))
    add(
        "R6-L02", "journal_chain", "independent sqlite prev_hash linkage over all 68 live rows",
        "round6-request", "raw sqlite select seq,prev_hash,event_hash",
        "68 contiguous rows with prev_hash[i] == event_hash[i-1]",
        True,
        {"rows": len(rows_raw), "links_ok": chain_links_ok,
         "seq_contiguous": [r["seq"] for r in rows_raw] == list(range(1, len(rows_raw) + 1))},
        rejected=not (len(rows_raw) == 68 and chain_links_ok
                      and [r["seq"] for r in rows_raw] == list(range(1, 69))),
    )

    # --- MVP live state --------------------------------------------------------
    jro = Journal(live_path, ticket_id=TICKET, writer=False)
    try:
        open_wos = mvp_mod.open_mvp_work_orders(jro)
        summary = mvp_mod.mvp_journal_summary(jro)
    finally:
        jro.close()
    cards = (summary.get("board_projection") or {}).get("cards") or {}
    add(
        "R6-L03", "mvp_live", "live open MVP work orders empty; board CARD-MVP-001 BLOCKED / CARD-MVP-002 DONE",
        "round6-request", "mvp_journal_summary(live journal, ro)",
        "open_mvp_work_orders=[]; CARD-MVP-001 BLOCKED; CARD-MVP-002 DONE with CLOSE_CARD",
        True,
        {"open_mvp_work_orders": open_wos, "mvp_event_count": summary.get("mvp_event_count"),
         "event_counts": summary.get("event_counts"),
         "card_001_status": (cards.get("CARD-MVP-001") or {}).get("card_status"),
         "card_002_status": (cards.get("CARD-MVP-002") or {}).get("card_status"),
         "card_002_schedule": (cards.get("CARD-MVP-002") or {}).get("schedule_action"),
         "card_001_schedule": (cards.get("CARD-MVP-001") or {}).get("schedule_action")},
        rejected=not (open_wos == [] and (cards.get("CARD-MVP-001") or {}).get("card_status") == "BLOCKED"
                      and (cards.get("CARD-MVP-002") or {}).get("card_status") == "DONE"
                      and (cards.get("CARD-MVP-002") or {}).get("schedule_action") == "CLOSE_CARD"
                      and (cards.get("CARD-MVP-001") or {}).get("schedule_action") is None),
    )
    wo1 = "WO-MVP-2026-12-29-001"
    wo2 = "WO-MVP-2026-12-29-002"
    wo1_types = [r["event_type"] for r in live_rows if r.get("work_order_id") == wo1]
    wo1_recon = [r for r in live_rows if r["event_type"] == "DISPATCH_RECONCILED" and r.get("work_order_id") == wo1]
    wo1_recon_payloads = [pj(r) for r in wo1_recon]
    add(
        "R6-L04", "mvp_live", "attempt-1 WO-001 has no DISPATCH_DISPATCHED and is closed by one read-only L1 DISPATCH_RECONCILED",
        "R5-F-02", "live journal events for WO-MVP-2026-12-29-001",
        "no DISPATCH_DISPATCHED/OUTCOME-DISPATCHED; exactly one DISPATCH_RECONCILED with mvp=true, "
        "resolution REFUSED_BEFORE_START_CONFIRMED, release_seat=true, not_dispatched_confirmed=true; card stays BLOCKED; no later redispatch",
        True,
        {"event_types": wo1_types,
         "has_dispatched": any(r["event_type"] in {"DISPATCH_DISPATCHED"} for r in live_rows
                               if r.get("work_order_id") == wo1),
         "outcome_dispatched_for_wo1": any(r["event_type"] == "OUTCOME" and r.get("work_order_id") == wo1
                                           and (r.get("state") or "").upper() == "DISPATCHED" for r in live_rows),
         "reconciled_event_count": len(wo1_recon),
         "reconciled_payload": wo1_recon_payloads[-1] if wo1_recon_payloads else None,
         "reconciled_state": wo1_recon[-1].get("state") if wo1_recon else None,
         "reconciled_source": wo1_recon[-1].get("source") if wo1_recon else None,
         "reconciled_mvp_flag": wo1_recon_payloads[-1].get("mvp") if wo1_recon_payloads else None,
         "card_after_status": (cards.get("CARD-MVP-001") or {}).get("card_status"),
         "decision_pending_rows_for_wo1": sum(1 for r in live_rows if r.get("work_order_id") == wo1
                                               and r["event_type"] == "DECISION_PENDING"),
         "card_events_after_resolution": [r["event_type"] for r in live_rows
                                          if r.get("work_order_id") == wo1 and int(r["seq"]) > 68]},
        rejected=not (
            not any(r["event_type"] == "DISPATCH_DISPATCHED" for r in live_rows if r.get("work_order_id") == wo1)
            and not any(r["event_type"] == "OUTCOME" and r.get("work_order_id") == wo1
                        and (r.get("state") or "").upper() == "DISPATCHED" for r in live_rows)
            and len(wo1_recon) == 1
            and wo1_recon_payloads[-1].get("mvp") is True
            and wo1_recon_payloads[-1].get("resolution") == "REFUSED_BEFORE_START_CONFIRMED"
            and wo1_recon_payloads[-1].get("release_seat") is True
            and wo1_recon_payloads[-1].get("not_dispatched_confirmed") is True
            and wo1_recon_payloads[-1].get("redispatch_count") == 0
            and (cards.get("CARD-MVP-001") or {}).get("card_status") == "BLOCKED"
            and int(wo1_recon[0]["seq"]) == 68
        ),
    )
    dispatched_rows = [r for r in live_rows if r["event_type"] == "DISPATCH_DISPATCHED"]
    mvp_dispatched = [r for r in dispatched_rows if pj(r).get("mvp") is True]
    seat_rows = [r for r in live_rows if r["event_type"] == "MVP_SEAT_STARTED"]
    add(
        "R6-L05", "mvp_live", "exactly one real MVP dispatch in the whole live journal",
        "round6-request", "all DISPATCH_DISPATCHED / MVP_SEAT_STARTED rows",
        "exactly 1 DISPATCH_DISPATCHED (mvp=true) for WO-002, dispatch_id ctx_2de0700b0b3f; no dispatch for WO-001",
        True,
        {"dispatch_dispatched_total": len(dispatched_rows),
         "mvp_dispatched_count": len(mvp_dispatched),
         "mvp_dispatched_wo": [r.get("work_order_id") for r in mvp_dispatched],
         "mvp_dispatched_ids": [pj(r).get("dispatch_id") for r in mvp_dispatched],
         "seat_started_count": len(seat_rows),
         "seat_started_wo": [r.get("work_order_id") for r in seat_rows],
         "seat_started_task": [pj(r).get("orca_task_id") for r in seat_rows]},
        rejected=not (len(mvp_dispatched) == 1 and mvp_dispatched[0].get("work_order_id") == wo2
                      and pj(mvp_dispatched[0]).get("dispatch_id") == "ctx_2de0700b0b3f"
                      and len(seat_rows) == 1 and seat_rows[0].get("work_order_id") == wo2
                      and pj(seat_rows[0]).get("orca_task_id") == "task_203ed905e444"),
    )
    wo2_rows = [r for r in live_rows if r.get("work_order_id") == wo2]
    wo2_missing_card = [r["event_type"] for r in wo2_rows if pj(r).get("mvp") is not True
                        or not pj(r).get("board_card_id")]
    wo2_prov = {r["event_type"]: sorted(k for k in ("owner_approved", "owner_approved_at", "owner_approval_id")
                                        if k in pj(r)) for r in wo2_rows}
    add(
        "R6-L06", "mvp_live", "all live card-002 lifecycle events carry mvp=true and board_card_id",
        "baseline", "live journal events for WO-MVP-2026-12-29-002",
        "every card-002 event has mvp=true + board_card_id; historical provenance fields are NOT retroactively rewritten",
        True,
        {"events_missing_mvp_or_card": wo2_missing_card,
         "event_count": len(wo2_rows),
         "owner_provenance_fields_by_event": wo2_prov},
        rejected=not (not wo2_missing_card and len(wo2_rows) >= 12),
    )
    add(
        "R6-L07", "mvp_live", "historical card-002 events keep pre-fix provenance shape (append-only, no rewrite)",
        "R5-F-09", "live journal events for WO-MVP-2026-12-29-002",
        "only DECISION_PENDING/DISPATCH_DISPATCHED carry owner_approved+owner_approved_at; OUTCOME has owner_approved/owner_approval_id without owner_approved_at; "
        "later board/seat/reply/reconcile/schedule/UX events have none (historical, disclosed); approval event + join keys present",
        True,
        {"owner_provenance_fields_by_event": wo2_prov,
         "approval_event_present": any(r["event_type"] == "MVP_OWNER_APPROVAL" for r in wo2_rows),
         "approval_id": "OWNER-APPROVAL-2026-12-29-MVP-002",
         "note": "Case documents the disclosed historical shape; code path for NEW events is probed in R6-P13/R6-C-series."},
        rejected=not (
            wo2_prov.get("DECISION_PENDING") == ["owner_approval_id", "owner_approved", "owner_approved_at"]
            and wo2_prov.get("DISPATCH_DISPATCHED") == ["owner_approval_id", "owner_approved", "owner_approved_at"]
            and wo2_prov.get("OUTCOME") == ["owner_approval_id", "owner_approved"]
            and wo2_prov.get("MVP_BOARD_CARD_UPDATED") == []
            and wo2_prov.get("MVP_REPLY_RECEIVED") == []
        ),
    )
    note = read_json(REAL_ROOT / "governance" / "MVP-APPROVAL-PROVENANCE-NOTE.json")
    lcf = note.get("live_chain_fact") or {}
    add(
        "R6-D06", "docs_honesty", "governance provenance note truthfully discloses historical join and code-after-fix",
        "R5-F-09", "governance/MVP-APPROVAL-PROVENANCE-NOTE.json",
        "note states historical events not rewritten, join by work_order_id/board_card_id, lists dispatch-envelope fields, "
        "and code-after-round5-fix lists all six record_* helpers + OUTCOME owner_approved_at",
        True,
        {"historical_events_not_rewritten": lcf.get("historical_events_not_rewritten"),
         "journal_append_only": lcf.get("journal_append_only"),
         "later_events_join_by": lcf.get("later_events_join_by"),
         "dispatch_envelope_fields_present_on": lcf.get("dispatch_envelope_fields_present_on"),
         "outcome_fields": lcf.get("outcome_fields"),
         "code_after_round5_fix": (note.get("code_after_round5_fix") or "")[:220],
         "disclosure_mentions_no_backfill": "No retroactive rewrite" in (note.get("disclosure") or "")
                                              or "not rewritten" in json.dumps(note).lower()},
        rejected=not (
            lcf.get("historical_events_not_rewritten") is True
            and lcf.get("journal_append_only") is True
            and lcf.get("later_events_join_by") == ["work_order_id", "board_card_id"]
            and set(lcf.get("dispatch_envelope_fields_present_on") or []) == {"DECISION_PENDING", "DISPATCH_DISPATCHED"}
            and "OUTCOME" in (note.get("code_after_round5_fix") or "")
            and "owner_approved_at" in (note.get("code_after_round5_fix") or "")
        ),
    )

    # --- evidence/11 agreement -------------------------------------------------
    ev11 = read_json(REAL_ROOT / "evidence" / "11-MVP-FULL-CHAIN.json")
    ev11_ref = read_json(REAL_ROOT / "evidence" / "11-MVP-ATTEMPT1-REFUSED.json")
    ev11_l1 = read_json(REAL_ROOT / "evidence" / "11-MVP-ATTEMPT1-L1-RESOLUTION.json")
    ev11_kill = read_json(REAL_ROOT / "evidence" / "11-MVP-KILL-SWITCH.json")
    ev11_ux = read_json(REAL_ROOT / "evidence" / "11-MVP-UX-METRICS.json")
    deliv_path = REAL_ROOT / "mvp" / "work" / "MVP-001-DELIVERABLE.md"
    deliv_bytes_sha = sha256_file(deliv_path)
    deliv_text = deliv_path.read_text(encoding="utf-8")
    reply_rows = [r for r in live_rows if r["event_type"] == "MVP_REPLY_RECEIVED"]
    reply_pl = pj(reply_rows[-1]) if reply_rows else {}
    add(
        "R6-V01", "evidence_consistency", "evidence/11 full-chain deliverable digest equals sha256(file bytes) and journal",
        "R5-F-11", "evidence/11-MVP-FULL-CHAIN.json + mvp/work/MVP-001-DELIVERABLE.md + journal",
        "evidence digest == 'sha256:'+sha256(bytes) == journal MVP_REPLY_RECEIVED.deliverable_digest; 1400 chars; four sections; seal line",
        True,
        {"evidence_digest": (ev11.get("deliverable") or {}).get("sha256"),
         "file_sha256_bytes": "sha256:" + deliv_bytes_sha,
         "journal_reply_digest": reply_pl.get("deliverable_digest"),
         "char_count": len(deliv_text), "evidence_char_count": (ev11.get("deliverable") or {}).get("char_count"),
         "work_order_id": ev11.get("work_order_id"), "dispatch_id": ev11.get("dispatch_id"),
         "orca_task_id": ev11.get("orca_task_id"), "orca_run_id": ev11.get("orca_run_id"),
         "journal_chain_ok": ev11.get("journal_chain_ok"), "claim_ceiling": ev11.get("claim_ceiling"),
         "host_authenticity_verified": ev11.get("host_authenticity_verified")},
        rejected=not (
            (ev11.get("deliverable") or {}).get("sha256") == "sha256:" + deliv_bytes_sha == reply_pl.get("deliverable_digest")
            and len(deliv_text) == 1400 and (ev11.get("deliverable") or {}).get("char_count") == 1400
            and ev11.get("work_order_id") == wo2 and ev11.get("dispatch_id") == "ctx_2de0700b0b3f"
            and ev11.get("orca_task_id") == "task_203ed905e444"
            and ev11.get("claim_ceiling") == "TEST_ENV_ONLY" and ev11.get("host_authenticity_verified") is False
            and ev11.get("journal_chain_ok") is True
        ),
    )
    ux_rows = [r for r in live_rows if r["event_type"] == "MVP_UX_METRICS"]
    ux_pl = pj(ux_rows[-1]) if ux_rows else {}
    metric_keys = ("owner_approval_wait_seconds", "dispatch_to_start_latency_seconds", "reply_latency_seconds",
                   "reconcile_latency_seconds", "schedule_update_latency_seconds", "end_to_end_seconds",
                   "dropped_count", "redispatch_count")
    add(
        "R6-V02", "evidence_consistency", "evidence/11 UX metrics equal live journal MVP_UX_METRICS payload",
        "baseline", "evidence/11-MVP-UX-METRICS.json vs journal",
        "all 8 UX metric fields equal between evidence and journal; dropped=0 redispatch=0",
        True,
        {"evidence": (ev11_ux.get("ux_metrics") or {}),
         "journal": {k: ux_pl.get(k) for k in metric_keys},
         "all_equal": all((ev11_ux.get("ux_metrics") or {}).get(k) == ux_pl.get(k) for k in metric_keys)},
        rejected=not all((ev11_ux.get("ux_metrics") or {}).get(k) == ux_pl.get(k) for k in metric_keys),
    )
    add(
        "R6-V03", "evidence_consistency", "attempt-1 evidence and L1 resolution evidence match live journal",
        "R5-F-02", "evidence/11-MVP-ATTEMPT1-REFUSED.json + 11-MVP-ATTEMPT1-L1-RESOLUTION.json",
        "refused evidence describes seq 51 state and no_active_sender_terminal; resolution evidence event_id/seq match journal seq 68, open=[] afterwards",
        True,
        {"refused_ok": ev11_ref.get("ok"), "refused_orca_code": (ev11_ref.get("orca_error") or {}).get("code"),
         "refused_board_after": ev11_ref.get("board_card_status_after"),
         "refused_journal_seq_after": ev11_ref.get("journal_seq_after"),
         "l1_resolution_seq": ev11_l1.get("event_seq"), "l1_resolution_event_id": ev11_l1.get("event_id"),
         "l1_resolution": ev11_l1.get("resolution"),
         "journal_seq68_event_id": live_rows[-1]["event_id"] if live_rows else None,
         "l1_open_after": ev11_l1.get("open_mvp_work_orders_after"),
         "l1_journal_chain_ok": ev11_l1.get("journal_chain_ok")},
        rejected=not (
            ev11_ref.get("ok") is False
            and (ev11_ref.get("orca_error") or {}).get("code") == "no_active_sender_terminal"
            and ev11_ref.get("board_card_status_after") == "BLOCKED"
            and ev11_l1.get("event_seq") == 68
            and ev11_l1.get("event_id") == live_rows[-1]["event_id"]
            and ev11_l1.get("resolution") == "REFUSED_BEFORE_START_CONFIRMED"
            and ev11_l1.get("open_mvp_work_orders_after") == []
            and ev11_l1.get("journal_chain_ok") is True
        ),
    )
    kill_rows = [r for r in live_rows if r["event_type"] == "KILL_SWITCH_ACTIVATED"]
    rej_rows = [r for r in live_rows if r["event_type"] == "DISPATCH_REJECTED"]
    add(
        "R6-V04", "evidence_consistency", "evidence/11 kill-switch drill matches journal events and restored enabled state",
        "baseline", "evidence/11-MVP-KILL-SWITCH.json vs journal",
        "kill event id, rejected audit event id, restore event id exist and match; latency < 1000ms; dispatcher 0; current gate allowed",
        True,
        {"kill_event_id": ev11_kill.get("kill_switch_event_id"),
         "journal_kill_event_ids": [r["event_id"] for r in kill_rows],
         "rejected_event_id": ev11_kill.get("rejected_audit_event_id"),
         "journal_rejected_ids": [r["event_id"] for r in rej_rows],
         "restore_event_id": (ev11_kill.get("restore_after_drill") or {}).get("restore_event_id"),
         "journal_restore_ids": [r["event_id"] for r in live_rows
                                 if r["event_type"] == "MVP_MODE_ENABLED" and int(r["seq"]) > 65],
         "kill_latency_ms": ev11_kill.get("kill_switch_latency_ms"),
         "dispatcher_called": ev11_kill.get("dispatcher_called_count")},
        rejected=not (
            ev11_kill.get("kill_switch_event_id") in {r["event_id"] for r in kill_rows}
            and ev11_kill.get("rejected_audit_event_id") in {r["event_id"] for r in rej_rows}
            and (ev11_kill.get("restore_after_drill") or {}).get("restore_event_id")
            in {r["event_id"] for r in live_rows if r["event_type"] == "MVP_MODE_ENABLED"}
            and float(ev11_kill.get("kill_switch_latency_ms") or 1e9) < 1000
            and ev11_kill.get("dispatcher_called_count") == 0
        ),
    )

    # --- R5-F-11 historical input-brief digest artifact (code vs live WO) ----
    brief_path = REAL_ROOT / "mvp" / "work" / "inputs" / "MVP-001-BRIEF.md"
    brief_sha = sha256_file(brief_path)
    brief_single = "sha256:" + brief_sha
    brief_double = sha256_text(brief_sha)  # sha256(hex string) == the pre-fix double hash shape
    wo2_file = read_json(REAL_ROOT / "mvp" / "work-orders" / f"{wo2}.json")
    wo2_spec_input_sha = ((wo2_file.get("spec") or {}).get("inputs") or [{}])[0].get("sha256")
    docs_mention = any(
        needle in (handoff + final + json.dumps(exit_gate))
        for needle in ("c6549f80", "double-hash", "雙重 hash", "input brief digest")
    )
    add(
        "R6-V05", "evidence_consistency", "live WO-001/002 embedded input-brief digest is the pre-fix double hash (historical artifact)",
        "R5-F-11", "mvp/work-orders/WO-MVP-2026-12-29-002.json spec.inputs[0].sha256 vs sha256(brief bytes)",
        "live WO embedded input digest should equal 'sha256:'+sha256(brief bytes) or be explicitly disclosed as historical double hash",
        True,
        {"brief_sha256_bytes": brief_sha, "expected_single_hash": brief_single,
         "live_wo_input_digest": wo2_spec_input_sha,
         "live_digest_equals_single_hash": wo2_spec_input_sha == brief_single,
         "live_digest_equals_double_hash_sha256(hex)": wo2_spec_input_sha == "sha256:" + brief_double,
         "disclosed_in_handoff_final_exitgate": docs_mention,
         "note": "Code path (run_mvp_full_chain.build_spec / mvp_courier complete) is probed in R6-P12 / R6-C-series."},
        rejected=not (wo2_spec_input_sha == brief_single or docs_mention),
    )

    # --- governance: external writes / baseline comparison --------------------
    ew = read_json(REAL_ROOT / "governance" / "EXTERNAL-WRITES.json")
    ewr = read_json(REAL_ROOT / "governance" / "EXTERNAL-WRITES-RESULTS.json")
    ew_items = ew.get("writes") or []
    ew_results = ewr.get("items") or []
    ew_ok = (
        len(ew_items) == 7 and len(ew_results) == 7
        and all((it.get("rollback") and it.get("verification")) for it in ew_items)
        and all((it.get("rollback") and it.get("verification")) for it in ew_results)
    )
    ew06 = next((it for it in ew_items if str(it.get("id", "")).startswith("EW-06")), {})
    ew07 = next((it for it in ew_items if str(it.get("id", "")).startswith("EW-07")), {})
    ew_res07 = next((it for it in ew_results if str(it.get("id", "")).startswith("EW-07")), {})
    add(
        "R6-G01", "governance", "EW-01..07 list rollback+verification and EW-06/07 match actual MVP artifacts",
        "baseline", "governance/EXTERNAL-WRITES.json + EXTERNAL-WRITES-RESULTS.json",
        "7 writes each with rollback and verification; EW-06 references coordinator terminal; EW-07 references ctx_2de0700b0b3f",
        True,
        {"ew_count": len(ew_items), "results_count": len(ew_results),
         "all_rollback_and_verification": ew_ok,
         "ew06_mentions_terminal": "term_ae8de0c3" in json.dumps(ew06),
         "ew07_mentions_dispatch": "ctx_2de0700b0b3f" in json.dumps(ew07),
         "ew07_result_mentions_dispatch": "ctx_2de0700b0b3f" in json.dumps(ew_res07),
         "ew07_result_status": ew_res07.get("status")},
        rejected=not (ew_ok and "term_ae8de0c3" in json.dumps(ew06)
                      and "ctx_2de0700b0b3f" in json.dumps(ew07)
                      and "ctx_2de0700b0b3f" in json.dumps(ew_res07)),
    )
    bc = read_json(REAL_ROOT / "governance" / "MVP-OWNER-DIRECTIVE-BASELINE-COMPARISON.json")
    orig_checks = {}
    for name, meta in (bc.get("source_originals") or {}).items():
        p = Path(meta.get("path", ""))
        ok = p.is_file()
        orig_checks[name] = {
            "exists": ok,
            "sha_match": ok and sha256_file(p) == meta.get("sha256"),
            "bytes_match": ok and p.stat().st_size == meta.get("bytes"),
        }
    add(
        "R6-G02", "governance", "MVP baseline comparison registers 6 conflicts and verifies parent originals sha256",
        "baseline", "governance/MVP-OWNER-DIRECTIVE-BASELINE-COMPARISON.json",
        "6 conflicts; all source originals exist with matching sha256+bytes; no cross-endorsement; derived docs excluded from authority",
        True,
        {"conflict_count": len(bc.get("conflict_register") or []),
         "conflict_ids": [c.get("id") for c in (bc.get("conflict_register") or [])],
         "originals": orig_checks,
         "no_cross_endorsement": bc.get("no_cross_endorsement"),
         "real_gate_not_relaxed_all_true": all((bc.get("real_gate_not_relaxed_check") or {}).values())},
        rejected=not (
            len(bc.get("conflict_register") or []) == 6
            and all(v["sha_match"] and v["bytes_match"] for v in orig_checks.values())
            and len(orig_checks) == 7
            and bool(bc.get("no_cross_endorsement"))
            and all((bc.get("real_gate_not_relaxed_check") or {}).values())
        ),
    )
    tailscale = exit_gate.get("tailscale") or {}
    add(
        "R6-G03", "governance", "Tailscale owner actions and live four-layer status honest (not claimed pass)",
        "baseline", "EXIT-GATE.json tailscale block",
        "live_four_layers=false; owner_actions include PC_LOGIN/VM_APPROVAL/GUI_RESTART; no tailnet claim",
        True,
        {"live_four_layers": tailscale.get("live_four_layers"), "self_online": tailscale.get("self_online"),
         "backend_state": tailscale.get("backend_state"), "serve_config": tailscale.get("serve_config"),
         "owner_action_classes": [a.get("class") for a in (tailscale.get("owner_actions") or [])]},
        rejected=not (tailscale.get("live_four_layers") is False
                      and {"PC_LOGIN", "VM_APPROVAL", "GUI_RESTART"}
                      <= {a.get("class") for a in (tailscale.get("owner_actions") or [])}),
    )

    # --- subject digest (self-contained recomputation of REVIEW-SUBJECT) ------
    subj = read_json(REAL_ROOT / "second-seat" / "REVIEW-SUBJECT.json")
    recomputed = "sha256:" + hashlib.sha256(
        json.dumps(subj["entries"], sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    add(
        "R6-D07", "subject", "REVIEW-SUBJECT digest recomputes to 143 files / sha256:7a10b2b7...",
        "round6-request", "second-seat/REVIEW-SUBJECT.json canonical entries",
        "recomputed subject_digest == declared == sha256:7a10b2b74e150d93c929ced3424d8daa36f9d028ec130f192c02f4cdc2721afa and 143 files",
        True,
        {"declared": subj.get("subject_digest"), "recomputed": recomputed, "entries": len(subj["entries"]),
         "expected": EXPECTED_DOC_DIGEST},
        rejected=not (recomputed == subj.get("subject_digest") == EXPECTED_DOC_DIGEST
                      and len(subj["entries"]) == 143),
    )


# --------------------------------------------------------------------------- code-level cases (sandbox)
def code_cases(td: Path, sandbox: Path, mods: dict[str, Any]) -> None:
    from courier2 import mvp as mvp_mod
    from courier2.dispatch import DispatchBroker
    from courier2.journal import JournalPayloadRejected
    from courier2.mvp import MvpModeController, MvpValidationError, load_mvp_config

    work = td / "code"
    work.mkdir(parents=True, exist_ok=True)
    cfg = load_mvp_config(sandbox)

    def fresh(name: str):
        d = work / name
        d.mkdir(parents=True, exist_ok=True)
        return d, open_journal(d / "journal.sqlite")

    def broker_for(j):
        ctl = MvpModeController(Path(j.path).parent, journal=j, config=cfg)
        return DispatchBroker(j, root=sandbox, mvp_controller=ctl), ctl

    # R5-F-06 journal=None must never trust a handwritten state file
    d, j = fresh("mode_none")
    try:
        (d / "state").mkdir(exist_ok=True)
        (d / "state" / "mvp-mode.json").write_text(json.dumps(
            {"schema": "TRACK1-S2-MVP-MODE-STATE/1", "mvp_mode_enabled": True, "enabled": True}),
            encoding="utf-8")
        ctl_none = MvpModeController(d, journal=None, config=cfg)
        gate_none = ctl_none.dispatch_gate()
        state_none = ctl_none.load_state()
        raised = None
        try:
            ctl_none.enable(owner_directive_ref="OWNER-DIRECTIVE-2026-12-29T20:05-MVP")
        except Exception as exc:  # noqa: BLE001
            raised = type(exc).__name__
        add(
            "R6-P01", "mvp_mode", "MvpModeController(journal=None) refuses handwritten enabled state",
            "R5-F-06", "service/mvp-mode.json enabled=true + MvpModeController(root, journal=None)",
            "dispatch_gate allowed=false with code MVP_JOURNAL_REQUIRED (never UNVERIFIED_STATE_FILE_READ_ONLY allowed)",
            True,
            {"gate": {"allowed": gate_none.get("allowed"), "code": gate_none.get("code")},
             "state_source": state_none.get("source_projection"),
             "state_enabled": state_none.get("enabled"),
             "state_file_present_ignored": state_none.get("state_file_present_ignored"),
             "enable_without_journal_raises": raised},
            rejected=not (gate_none.get("allowed") is False
                          and gate_none.get("code") == "MVP_JOURNAL_REQUIRED"
                          and state_none.get("enabled") is False),
        )
    finally:
        j.close()

    # journal-attached controller ignores handwritten state file
    d, j = fresh("mode_attached")
    try:
        (d / "state").mkdir(exist_ok=True)
        (d / "state" / "mvp-mode.json").write_text(json.dumps({"enabled": True, "mvp_mode_enabled": True}),
                                                   encoding="utf-8")
        ctl = MvpModeController(d, journal=j, config=cfg)
        g0 = ctl.dispatch_gate()
        seed_mode_enabled(j)
        g1 = ctl.dispatch_gate()
        j.append_event("MVP_MODE_DISABLED", {"mvp": True, "mvp_mode_enabled": False},
                       state="DISABLED", source="owner_directive")
        g2 = ctl.dispatch_gate()
        add(
            "R6-P02", "mvp_mode", "journal-attached controller: handwritten state ignored; Owner enable/disable projected",
            "baseline", "handwritten state file + journal MVP_MODE_ENABLED/MVP_MODE_DISABLED",
            "default MVP_MODE_DISABLED; after Owner-sourced enable allowed=true; after disable MVP_MODE_DISABLED",
            True,
            {"before_enable": {"allowed": g0.get("allowed"), "code": g0.get("code"),
                               "source": (g0.get("state") or {}).get("source_projection")},
             "after_owner_enable": {"allowed": g1.get("allowed"), "code": g1.get("code")},
             "after_owner_disable": {"allowed": g2.get("allowed"), "code": g2.get("code")}},
            rejected=not (g0.get("allowed") is False and g0.get("code") == "MVP_MODE_DISABLED"
                          and g1.get("allowed") is True and g2.get("allowed") is False
                          and g2.get("code") == "MVP_MODE_DISABLED"),
        )
    finally:
        j.close()

    # journal authority source enforcement for mode + approval events
    d, j = fresh("source_authority")
    try:
        res = {}
        for ev, payload in (
            ("MVP_MODE_ENABLED", {"mvp": True, "mvp_mode_enabled": True}),
            ("MVP_OWNER_APPROVAL", {"mvp": True, "work_order_id": "WO-MVP-X", "owner_approved": True}),
        ):
            for src in ("daemon", "service", "l1", "courier", "owner_verified", "owner_directive", "owner"):
                try:
                    j.append_event(ev, dict(payload), state="X", source=src)
                    res[f"{ev}:{src}"] = "accepted"
                except JournalPayloadRejected:
                    res[f"{ev}:{src}"] = "rejected"
                except Exception as exc:  # noqa: BLE001
                    res[f"{ev}:{src}"] = f"error:{type(exc).__name__}"
        ok = (
            res["MVP_MODE_ENABLED:daemon"] == "rejected"
            and res["MVP_MODE_ENABLED:service"] == "rejected"
            and res["MVP_MODE_ENABLED:l1"] == "rejected"
            and res["MVP_MODE_ENABLED:owner_directive"] == "accepted"
            and res["MVP_OWNER_APPROVAL:daemon"] == "rejected"
            and res["MVP_OWNER_APPROVAL:courier"] == "rejected"
            and res["MVP_OWNER_APPROVAL:owner"] == "accepted"
        )
        add(
            "R6-P03", "mvp_mode", "journal rejects daemon/service/l1 sources for MVP_MODE_ENABLED and MVP_OWNER_APPROVAL",
            "baseline", "journal.append_event with each source value",
            "daemon/service/l1/courier rejected; owner/owner_directive/owner_verified accepted",
            True, {"matrix": res}, rejected=not ok,
        )
    finally:
        j.close()

    # approval verification: missing, mismatch, expired, used, self-asserted
    d, j = fresh("approval_checks")
    try:
        seed_mode_enabled(j)
        broker, ctl = broker_for(j)
        ts = utc_now_iso(-60)
        o_missing = make_order(wo="WO-MVP-R6-MISS", card="CARD-MVP-R6-MISS",
                               approval_id="OWNER-APPROVAL-2026-12-29-R6-MISS", approved_at=ts)
        calls = []
        r_missing = broker.submit(o_missing, lambda o: calls.append(o) or {"status": "DISPATCHED"}, mvp_mode_allowed=True)
        o_self = make_order(wo="WO-MVP-R6-SELF", card="CARD-MVP-R6-SELF",
                            approval_id="OWNER-APPROVAL-2026-12-29-R6-SELF", approved_at=ts)
        r_self = broker.submit(o_self, lambda o: calls.append(o) or {"status": "DISPATCHED"}, mvp_mode_allowed=True)
        rej_rows = [pj(r) for r in j.events(event_type="DISPATCH_REJECTED")]
        add(
            "R6-P04", "mvp_approval", "MVP dispatch without journal Owner approval or with self-asserted fields rejected+audited",
            "baseline", "orders with owner_approved=true in JSON but no MVP_OWNER_APPROVAL journal row",
            "both rejected OWNER_APPROVAL_REQUIRED, dispatcher_called=false, DISPATCH_REJECTED audited",
            True,
            {"missing": {"ok": r_missing.ok, "code": r_missing.code, "dispatcher_called": r_missing.dispatcher_called},
             "self_asserted": {"ok": r_self.ok, "code": r_self.code, "dispatcher_called": r_self.dispatcher_called},
             "dispatcher_calls": len(calls),
             "rejected_audit_codes": [p.get("code") for p in rej_rows]},
            rejected=not (r_missing.ok is False and r_missing.code == "OWNER_APPROVAL_REQUIRED"
                          and r_missing.dispatcher_called is False
                          and r_self.ok is False and r_self.dispatcher_called is False
                          and len(calls) == 0 and len(rej_rows) >= 2),
        )
        # binding / expiry / mismatch
        ok_wo = "WO-MVP-R6-BIND"
        ok_card = "CARD-MVP-R6-BIND"
        ok_spec = "sha256:" + "2" * 64
        ok_aid = "OWNER-APPROVAL-2026-12-29-R6-BIND"
        seed_approval(j, wo=ok_wo, card=ok_card, spec_hash=ok_spec, approval_id=ok_aid, approved_at=ts)
        o_bad_spec = make_order(wo=ok_wo, card=ok_card, approval_id=ok_aid, approved_at=ts,
                                spec_hash="sha256:" + "3" * 64)
        r_bind = broker.submit(o_bad_spec, lambda o: calls.append(o) or {"status": "DISPATCHED"}, mvp_mode_allowed=True)
        o_bad_time = make_order(wo=ok_wo, card=ok_card, approval_id=ok_aid, approved_at=utc_now_iso(-61),
                                spec_hash=ok_spec)
        r_time = broker.submit(o_bad_time, lambda o: calls.append(o) or {"status": "DISPATCHED"}, mvp_mode_allowed=True)
        o_bad_card = make_order(wo=ok_wo, card="CARD-MVP-R6-OTHER", approval_id=ok_aid, approved_at=ts,
                                spec_hash=ok_spec)
        r_card = broker.submit(o_bad_card, lambda o: calls.append(o) or {"status": "DISPATCHED"}, mvp_mode_allowed=True)
        add(
            "R6-P05", "mvp_approval", "approval binding mismatch on spec_hash/timestamp/board_card rejected",
            "baseline", "approval bound to (wo, card, spec, ts); order mutated in one binding field at a time",
            "all three rejected OWNER_APPROVAL_MISMATCH; dispatcher never called",
            True,
            {"spec_mismatch": {"code": r_bind.code, "dispatcher_called": r_bind.dispatcher_called},
             "time_mismatch": {"code": r_time.code, "dispatcher_called": r_time.dispatcher_called},
             "card_mismatch": {"code": r_card.code, "dispatcher_called": r_card.dispatcher_called},
             "dispatcher_calls": len(calls)},
            rejected=not (r_bind.code == "OWNER_APPROVAL_MISMATCH" and r_time.code == "OWNER_APPROVAL_MISMATCH"
                          and r_card.code == "OWNER_APPROVAL_MISMATCH" and len(calls) == 0),
        )
        # expired approval (> 21600s)
        old_ts = utc_now_iso(-(21600 + 3600))
        old_wo, old_card, old_aid = "WO-MVP-R6-OLD", "CARD-MVP-R6-OLD", "OWNER-APPROVAL-2026-12-29-R6-OLD"
        old_spec = "sha256:" + "4" * 64
        seed_approval(j, wo=old_wo, card=old_card, spec_hash=old_spec, approval_id=old_aid, approved_at=old_ts)
        o_old = make_order(wo=old_wo, card=old_card, approval_id=old_aid, approved_at=old_ts, spec_hash=old_spec)
        r_old = broker.submit(o_old, lambda o: calls.append(o) or {"status": "DISPATCHED"}, mvp_mode_allowed=True)
        add(
            "R6-P06", "mvp_approval", "Owner approval older than max_age_seconds rejected",
            "baseline", "approval timestamp now-25200s vs max_age 21600",
            "rejected OWNER_APPROVAL_EXPIRED, dispatcher not called",
            True,
            {"code": r_old.code, "dispatcher_called": r_old.dispatcher_called, "dispatcher_calls": len(calls)},
            rejected=not (r_old.ok is False and r_old.code == "OWNER_APPROVAL_EXPIRED" and len(calls) == 0),
        )
        # daemon/self source cannot create approval records
        daemon_rejected = False
        try:
            mvp_mod.record_owner_approval(
                j, work_order_id="WO-MVP-R6-SRC", spec_hash="sha256:" + "5" * 64,
                board_card_id="CARD-MVP-R6-SRC", owner_approval_id="OWNER-APPROVAL-2026-12-29-R6-SRC",
                owner_approved_at=utc_now_iso(-10), owner_directive_ref="X-SRC", source="daemon")
        except Exception:  # noqa: BLE001
            daemon_rejected = True
        add(
            "R6-P07", "mvp_approval", "record_owner_approval refuses non-Owner source",
            "baseline", "source='daemon'",
            "raises; no approval row appended",
            True,
            {"raised": daemon_rejected,
             "approval_rows_for_src": sum(1 for r in j.events(event_type="MVP_OWNER_APPROVAL")
                                          if pj(r).get("work_order_id") == "WO-MVP-R6-SRC")},
            rejected=not (daemon_rejected and not any(
                pj(r).get("work_order_id") == "WO-MVP-R6-SRC" for r in j.events(event_type="MVP_OWNER_APPROVAL"))),
        )
    finally:
        j.close()

    # one-at-a-time with INDETERMINATE hold, resolution, NOT_APPLIED retry, crash-pending
    d, j = fresh("indeterminate_hold")
    try:
        seed_mode_enabled(j)
        broker, ctl = broker_for(j)
        ts = utc_now_iso(-30)
        wo1, c1, a1, s1 = "WO-MVP-R6-IND-1", "CARD-MVP-R6-IND-1", "OWNER-APPROVAL-2026-12-29-R6-IND-1", "sha256:" + "6" * 64
        wo2, c2, a2, s2 = "WO-MVP-R6-IND-2", "CARD-MVP-R6-IND-2", "OWNER-APPROVAL-2026-12-29-R6-IND-2", "sha256:" + "7" * 64
        seed_approval(j, wo=wo1, card=c1, spec_hash=s1, approval_id=a1, approved_at=ts)
        seed_approval(j, wo=wo2, card=c2, spec_hash=s2, approval_id=a2, approved_at=ts)
        o1 = make_order(wo=wo1, card=c1, approval_id=a1, approved_at=ts, spec_hash=s1)
        o2 = make_order(wo=wo2, card=c2, approval_id=a2, approved_at=ts, spec_hash=s2)
        calls = []

        def ambiguous(o):
            calls.append(o["work_order_id"])
            return {"status": "UNKNOWN", "ambiguous": True}

        r1 = broker.submit(o1, ambiguous, mvp_mode_allowed=True)
        open_after_1 = mvp_mod.open_mvp_work_orders(j)
        r2 = broker.submit(o2, lambda o: calls.append(o["work_order_id"]) or {"status": "DISPATCHED"}, mvp_mode_allowed=True)
        open_after_2 = mvp_mod.open_mvp_work_orders(j)
        add(
            "R6-P08", "mvp_one_at_a_time", "indeterminate first MVP dispatch holds single seat; second work order rejected",
            "R5-F-02", "submit WO-1 (dispatcher returns UNKNOWN/ambiguous) then WO-2",
            "WO-1 => INDETERMINATE/DISPATCH_INDETERMINATE and stays open; WO-2 => rejected MVP_ONE_AT_A_TIME_ACTIVE_WORK_ORDER without dispatcher call; no DISPATCH_DISPATCHED for WO-1",
            True,
            {"first": {"ok": r1.ok, "status": r1.status, "code": r1.code, "dispatcher_called": r1.dispatcher_called},
             "open_after_first": open_after_1,
             "second": {"ok": r2.ok, "status": r2.status, "code": r2.code, "dispatcher_called": r2.dispatcher_called},
             "open_after_second": open_after_2,
             "dispatcher_calls": calls,
             "wo1_dispatched_events": sum(1 for r in j.events(event_type="DISPATCH_DISPATCHED")
                                          if r.get("work_order_id") == wo1),
             "wo1_indeterminate_rows": sum(1 for r in j.events(event_type="INDETERMINATE_MARKED")
                                           if r.get("work_order_id") == wo1),
             "wo1_indeterminate_mvp_flag": [pj(r).get("mvp") for r in j.events(event_type="INDETERMINATE_MARKED")
                                            if r.get("work_order_id") == wo1]},
            rejected=not (r1.status == "INDETERMINATE" and r1.code == "DISPATCH_INDETERMINATE"
                          and open_after_1 == [wo1]
                          and r2.ok is False and r2.code == "MVP_ONE_AT_A_TIME_ACTIVE_WORK_ORDER"
                          and r2.dispatcher_called is False
                          and calls == [wo1]
                          and open_after_2 == [wo1]),
        )
        # explicit L1 resolution releases the seat and WO-2 can then dispatch
        j.append_event(
            "DISPATCH_RECONCILED",
            {"mvp": True, "board_card_id": c1, "work_order_id": wo1,
             "resolution": "REFUSED_BEFORE_START_CONFIRMED", "release_seat": True,
             "not_dispatched_confirmed": True, "redispatch_count": 0},
            state="NOT_DISPATCHED_CONFIRMED", source="reconcile_l1", work_order_id=wo1,
        )
        open_after_resolution = mvp_mod.open_mvp_work_orders(j)
        calls2 = []
        r3 = broker.submit(o2, lambda o: calls2.append(o["work_order_id"]) or {"status": "DISPATCHED"}, mvp_mode_allowed=True)
        add(
            "R6-P09", "mvp_one_at_a_time", "explicit DISPATCH_RECONCILED resolution releases seat for the next work order",
            "R5-F-02", "append DISPATCH_RECONCILED REFUSED_BEFORE_START_CONFIRMED then submit WO-2",
            "open list empties; WO-2 dispatches exactly once",
            False,
            {"open_after_resolution": open_after_resolution,
             "second_dispatch": {"ok": r3.ok, "status": r3.status, "code": r3.code},
             "second_dispatcher_calls": calls2},
            rejected=not (open_after_resolution == [] and r3.ok is True and r3.status == "DISPATCHED"
                          and calls2 == [wo2]),
        )
        # verify single-use detection on the already-consumed WO-2 approval
        v_used = mvp_mod.verify_owner_approval(
            j, work_order_id=wo2, spec_hash=s2, board_card_id=c2, owner_approval_id=a2, owner_approved_at=ts)
        add(
            "R6-P10", "mvp_approval", "Owner approval single-use: reuse after dispatch rejected",
            "baseline", "verify_owner_approval after WO-2 DISPATCH_DISPATCHED used approval id",
            "ok=false code OWNER_APPROVAL_ALREADY_USED",
            True, {"verify": v_used}, rejected=not (v_used.get("ok") is False
                                                    and v_used.get("code") == "OWNER_APPROVAL_ALREADY_USED"),
        )
        # schedule terminal frees seat (WO-2 was dispatched; record schedule -> open empty)
        mvp_mod.record_schedule_update(j, board_card_id=c2, work_order_id=wo2, schedule_action="CLOSE_CARD")
        add(
            "R6-P11", "mvp_one_at_a_time", "MVP_SCHEDULE_UPDATED terminal event frees the seat",
            "baseline", "record_schedule_update CLOSE_CARD for dispatched WO-2",
            "open_mvp_work_orders becomes [] after schedule; board card DONE",
            True,
            {"open_after_schedule": mvp_mod.open_mvp_work_orders(j),
             "card_status": ((mvp_mod.board_projection(j)["cards"].get(c2)) or {}).get("card_status")},
            rejected=not (mvp_mod.open_mvp_work_orders(j) == []
                          and ((mvp_mod.board_projection(j)["cards"].get(c2)) or {}).get("card_status") == "DONE"),
        )
    finally:
        j.close()

    # dispatcher exception & crash between DECISION_PENDING and dispatcher both hold the seat
    d, j = fresh("hold_crash_exc")
    try:
        seed_mode_enabled(j)
        broker, ctl = broker_for(j)
        ts = utc_now_iso(-30)
        wo1, c1, a1, s1 = "WO-MVP-R6-EXC-1", "CARD-MVP-R6-EXC-1", "OWNER-APPROVAL-2026-12-29-R6-EXC-1", "sha256:" + "8" * 64
        wo2, c2, a2, s2 = "WO-MVP-R6-EXC-2", "CARD-MVP-R6-EXC-2", "OWNER-APPROVAL-2026-12-29-R6-EXC-2", "sha256:" + "9" * 64
        wo3, c3, a3, s3 = "WO-MVP-R6-EXC-3", "CARD-MVP-R6-EXC-3", "OWNER-APPROVAL-2026-12-29-R6-EXC-3", "sha256:" + "a" * 64
        for wo, c, a, s in ((wo1, c1, a1, s1), (wo2, c2, a2, s2), (wo3, c3, a3, s3)):
            seed_approval(j, wo=wo, card=c, spec_hash=s, approval_id=a, approved_at=ts)
        o1 = make_order(wo=wo1, card=c1, approval_id=a1, approved_at=ts, spec_hash=s1)
        o2 = make_order(wo=wo2, card=c2, approval_id=a2, approved_at=ts, spec_hash=s2)
        o3 = make_order(wo=wo3, card=c3, approval_id=a3, approved_at=ts, spec_hash=s3)
        calls = []

        def boom(o):
            calls.append(o["work_order_id"])
            raise RuntimeError("simulated dispatcher crash")

        r_exc = broker.submit(o1, boom, mvp_mode_allowed=True)
        open1 = mvp_mod.open_mvp_work_orders(j)
        r_blocked = broker.submit(o2, lambda o: calls.append(o["work_order_id"]) or {"status": "DISPATCHED"}, mvp_mode_allowed=True)
        add(
            "R6-P12", "mvp_one_at_a_time", "dispatcher exception => INDETERMINATE hold; next order rejected",
            "R5-F-02", "dispatcher raises RuntimeError for WO-1",
            "status INDETERMINATE; open=[WO-1]; WO-2 rejected MVP_ONE_AT_A_TIME_ACTIVE_WORK_ORDER; no dispatcher call for WO-2",
            True,
            {"first": {"status": r_exc.status, "code": r_exc.code},
             "open_after_first": open1,
             "second": {"code": r_blocked.code, "dispatcher_called": r_blocked.dispatcher_called},
             "calls": calls},
            rejected=not (r_exc.status == "INDETERMINATE" and open1 == [wo1]
                          and r_blocked.code == "MVP_ONE_AT_A_TIME_ACTIVE_WORK_ORDER"
                          and r_blocked.dispatcher_called is False and calls == [wo1]),
        )
    finally:
        j.close()

    # crash between write-ahead and dispatcher (simulated process death) - fresh journal
    d, j = fresh("hold_crash_pending")
    try:
        seed_mode_enabled(j)
        broker, ctl = broker_for(j)
        ts = utc_now_iso(-30)
        a3, a4 = "OWNER-APPROVAL-2026-12-29-R6-CR3", "OWNER-APPROVAL-2026-12-29-R6-CR4"
        wo3, c3, s3 = "WO-MVP-R6-CR-3", "CARD-MVP-R6-CR-3", "sha256:" + "a" * 64
        wo4, c4, s4 = "WO-MVP-R6-CR-4", "CARD-MVP-R6-CR-4", "sha256:" + "d" * 64
        for wo, c, a, s in ((wo3, c3, a3, s3), (wo4, c4, a4, s4)):
            seed_approval(j, wo=wo, card=c, spec_hash=s, approval_id=a, approved_at=ts)
        o3 = make_order(wo=wo3, card=c3, approval_id=a3, approved_at=ts, spec_hash=s3)
        o4 = make_order(wo=wo4, card=c4, approval_id=a4, approved_at=ts, spec_hash=s4)

        # crash between write-ahead and dispatcher (simulated process death)
        def crash(context):
            raise RuntimeError("SIMULATED_PROCESS_DEATH_AFTER_DECISION_PENDING")

        crashed = None
        try:
            broker.submit(o3, lambda o: {"status": "DISPATCHED"}, mvp_mode_allowed=True, crash_hook=crash)
        except Exception as exc:  # noqa: BLE001
            crashed = type(exc).__name__
        open_after_crash = mvp_mod.open_mvp_work_orders(j)
        calls3 = []
        r_wedge = broker.submit(o4, lambda o: calls3.append(o["work_order_id"]) or {"status": "DISPATCHED"},
                                mvp_mode_allowed=True)
        add(
            "R6-P13", "mvp_one_at_a_time", "crash after DECISION_PENDING (no dispatcher call) holds seat and blocks next order",
            "R5-F-02", "crash_hook raises after durable write-ahead for WO-3; then WO-4 submitted",
            "exception propagates; open==[WO-3]; WO-4 rejected MVP_ONE_AT_A_TIME_ACTIVE_WORK_ORDER; no dispatcher call; no DISPATCH_DISPATCHED",
            True,
            {"crash_exception": crashed, "open_after_crash": open_after_crash,
             "next_order_code": r_wedge.code, "next_dispatcher_called": r_wedge.dispatcher_called,
             "calls": calls3,
             "wo3_decision_pending_rows": sum(1 for r in j.events(event_type="DECISION_PENDING")
                                              if r.get("work_order_id") == wo3),
             "wo3_dispatched_rows": sum(1 for r in j.events(event_type="DISPATCH_DISPATCHED")
                                        if r.get("work_order_id") == wo3)},
            rejected=not (crashed == "RuntimeError" and open_after_crash == [wo3]
                          and r_wedge.code == "MVP_ONE_AT_A_TIME_ACTIVE_WORK_ORDER"
                          and r_wedge.dispatcher_called is False and calls3 == []),
        )
    finally:
        j.close()

    # NOT_APPLIED frees seat and allows same-identity retry
    d, j = fresh("not_applied")
    try:
        seed_mode_enabled(j)
        broker, ctl = broker_for(j)
        ts = utc_now_iso(-30)
        wo, c, a, s = "WO-MVP-R6-NA-1", "CARD-MVP-R6-NA-1", "OWNER-APPROVAL-2026-12-29-R6-NA-1", "sha256:" + "b" * 64
        seed_approval(j, wo=wo, card=c, spec_hash=s, approval_id=a, approved_at=ts)
        o = make_order(wo=wo, card=c, approval_id=a, approved_at=ts, spec_hash=s)
        calls = []
        r_na = broker.submit(o, lambda o: calls.append("na") or {"status": "NOT_APPLIED", "not_applied": True},
                             mvp_mode_allowed=True)
        open_after_na = mvp_mod.open_mvp_work_orders(j)
        r_retry = broker.submit(o, lambda o: calls.append("ok") or {"status": "DISPATCHED"}, mvp_mode_allowed=True)
        add(
            "R6-P14", "mvp_one_at_a_time", "explicit NOT_APPLIED does not hold the seat and same-identity retry is allowed",
            "R5-F-02", "dispatcher returns NOT_APPLIED then retried with DISPATCHED",
            "first status NOT_APPLIED, open=[]; retry dispatches once",
            False,
            {"first": {"status": r_na.status, "code": r_na.code},
             "open_after_not_applied": open_after_na,
             "retry": {"status": r_retry.status, "ok": r_retry.ok},
             "dispatcher_calls": calls},
            rejected=not (r_na.status == "NOT_APPLIED" and open_after_na == []
                          and r_retry.ok is True and r_retry.status == "DISPATCHED"
                          and calls == ["na", "ok"]),
        )
    finally:
        j.close()

    # kill switch latched blocks dispatch fast
    d, j = fresh("kill")
    try:
        seed_mode_enabled(j)
        broker, ctl = broker_for(j)
        ts = utc_now_iso(-30)
        wo, c, a, s = "WO-MVP-R6-KILL-1", "CARD-MVP-R6-KILL-1", "OWNER-APPROVAL-2026-12-29-R6-KILL-1", "sha256:" + "c" * 64
        seed_approval(j, wo=wo, card=c, spec_hash=s, approval_id=a, approved_at=ts)
        o = make_order(wo=wo, card=c, approval_id=a, approved_at=ts, spec_hash=s)
        ctl.kill_switch("R6_TEST_KILL")
        gate = ctl.dispatch_gate()
        calls = []
        t0 = time.perf_counter()
        r = broker.submit(o, lambda o: calls.append(o) or {"status": "DISPATCHED"}, mvp_mode_allowed=True)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        add(
            "R6-P15", "mvp_kill", "MVP kill switch latches and rejects dispatch before dispatcher within 1000ms",
            "baseline", "kill_switch() then broker.submit",
            "gate code MVP_KILL_SWITCH_LATCHED; submit rejected same code; dispatcher_called=false; elapsed < 1000ms",
            True,
            {"gate": {"allowed": gate.get("allowed"), "code": gate.get("code")},
             "submit": {"code": r.code, "dispatcher_called": r.dispatcher_called, "status": r.status},
             "elapsed_ms": round(elapsed_ms, 3), "dispatcher_calls": len(calls)},
            rejected=not (gate.get("allowed") is False and gate.get("code") == "MVP_KILL_SWITCH_LATCHED"
                          and r.code == "MVP_KILL_SWITCH_LATCHED" and r.dispatcher_called is False
                          and elapsed_ms < 1000.0 and len(calls) == 0),
        )
    finally:
        j.close()

    # scope / whitelist negatives
    d, j = fresh("scope")
    try:
        seed_mode_enabled(j)
        broker, ctl = broker_for(j)
        ts = utc_now_iso(-30)
        calls = []
        dispatcher = lambda o: calls.append(o) or {"status": "DISPATCHED"}  # noqa: E731
        base = dict(wo="WO-MVP-R6-SC", card="CARD-MVP-R6-SC", approval_id="OWNER-APPROVAL-2026-12-29-R6-SC",
                    approved_at=ts, spec_hash="sha256:" + "d" * 64)
        scopes = {}
        r = broker.submit(make_order(**base, target_seat="seat_track1_s2_narrow_01"), dispatcher, mvp_mode_allowed=True)
        scopes["second_seat_target"] = {"code": r.code, "called": r.dispatcher_called}
        r = broker.submit(make_order(**base, partition="segment2/mvp/other"), dispatcher, mvp_mode_allowed=True)
        scopes["partition_outside"] = {"code": r.code, "called": r.dispatcher_called}
        r = broker.submit(make_order(**base, mvp=False), dispatcher, mvp_mode_allowed=True)
        scopes["mvp_flag_missing"] = {"code": r.code, "called": r.dispatcher_called}
        r = broker.submit(make_order(**base, paths=["segment2/mvp/work/../outside.md"]), dispatcher, mvp_mode_allowed=True)
        scopes["path_escape"] = {"code": r.code, "called": r.dispatcher_called}
        r = broker.submit(make_order(**base, verb="public_push"), dispatcher, mvp_mode_allowed=True)
        scopes["forbidden_verb"] = {"code": r.code, "called": r.dispatcher_called}
        r = broker.submit(make_order(**base, category="MVP_CODEX_ISOLATED_SMALL_BUILD"), dispatcher, mvp_mode_allowed=True)
        scopes["spec_kind_not_allowed_for_category"] = {"code": r.code, "called": r.dispatcher_called}
        r = broker.submit(make_order(**base, category="LOW_RISK_READ_ONLY_CHECK", target_seat="seat_track1_s2_narrow_01",
                                     spec_kind="READ_ONLY_CHECK", partition="segment2/drills/narrow-slice", mvp=False,
                                     owner_approved=False, paths=["segment2/drills/narrow-slice/README.md"]),
                          dispatcher, mvp_mode_allowed=True, activation_allowed=False)
        scopes["non_mvp_real_gate_unchanged"] = {"code": r.code, "called": r.dispatcher_called}
        add(
            "R6-P16", "mvp_scope", "MVP scope negatives rejected; non-MVP REAL activation gate unchanged",
            "baseline", "second seat / outside partition / mvp flag missing / path escape / forbidden verb / wrong spec kind / non-MVP REAL order",
            "all rejected without dispatcher call; non-MVP REAL order still requires activation gate",
            True,
            {"scopes": scopes, "dispatcher_calls": len(calls)},
            rejected=not (len(calls) == 0
                          and all(v["called"] is False for v in scopes.values())
                          and scopes["partition_outside"]["code"] in {"PARTITION_OUTSIDE_ALLOWED", "PATH_OUTSIDE_PARTITION"}
                          and scopes["mvp_flag_missing"]["code"] == "MVP_FLAG_REQUIRED"
                          and scopes["forbidden_verb"]["code"] == "FORBIDDEN_ACTION"
                          and scopes["spec_kind_not_allowed_for_category"]["code"] == "SPEC_KIND_NOT_ALLOWED"
                          and scopes["non_mvp_real_gate_unchanged"]["code"] == "ACTIVATION_GATE_REQUIRED_BEFORE_REAL_DISPATCH"),
        )
    finally:
        j.close()

    # _safe_id rejects path characters; structured reply paths confined
    d, j = fresh("safe_ids")
    try:
        from courier2.mvp import _safe_id, ID_RE, record_reply_received, record_board_update
        bad = ["../x", "a/b", "a\\b", "C:\\evil", "x\x00y", "..", "a/../b"]
        results = {}
        for v in bad:
            try:
                _safe_id(v, name="work_order_id", pattern=ID_RE)
                results[v] = "accepted"
            except Exception as exc:  # noqa: BLE001
                results[v] = f"rejected:{type(exc).__name__}"
        control = _safe_id("WO-MVP-2026-12-29-999", name="work_order_id", pattern=ID_RE)
        add(
            "R6-P17", "mvp_request_traversal", "mvp _safe_id rejects '/', '\\\\', '..' and NUL for id fields",
            "R5-F-05", "bad id values passed to _safe_id",
            "all bad ids raise MvpValidationError; plain id accepted",
            True,
            {"results": results, "control": control},
            rejected=not (all(str(v).startswith("rejected") for v in results.values())
                          and control == "WO-MVP-2026-12-29-999"),
        )
        ts = utc_now_iso(-5)
        pl = {
            "board_card_id": "CARD-MVP-R6-SAFE", "work_order_id": "WO-MVP-R6-SAFE",
            "dispatch_id": "disp_x", "reply_envelope_id": "mvpreply_" + "a" * 32,
            "reply_status": "COMPLETED", "deliverable_paths": ["segment2/mvp/work/ok.md"],
            "deliverable_digest": "sha256:" + "e" * 64, "result_code": "OK",
            "seat_started_at_utc": ts, "seat_completed_at_utc": ts,
        }
        ok_row = record_reply_received(j, **pl)
        path_results = {}
        for bad_path in ("segment2/other/x.md", "/etc/passwd", "segment2/mvp/work/../x.md",
                         "mvp/work/x.md", "segment2/mvp/work/../../x.md"):
            bad_pl = dict(pl)
            bad_pl["deliverable_paths"] = [bad_path]
            try:
                record_reply_received(j, **bad_pl)
                path_results[bad_path] = "accepted"
            except Exception as exc:  # noqa: BLE001
                path_results[bad_path] = f"rejected:{getattr(exc, 'code', type(exc).__name__)}"
        digest_results = {}
        for bad_digest in ("deadbeef", "sha256:xyz", "0" * 63, ""):
            dp = dict(pl)
            dp["deliverable_digest"] = bad_digest
            try:
                record_reply_received(j, **dp)
                digest_results[str(bad_digest)] = "accepted"
            except Exception as exc:  # noqa: BLE001
                digest_results[str(bad_digest)] = f"rejected:{getattr(exc, 'code', type(exc).__name__)}"
        add(
            "R6-P18", "mvp_reply", "structured reply rejects deliverables outside segment2/mvp/work and malformed digests",
            "baseline", "record_reply_received with escaping/out-of-partition deliverable paths and bad digests",
            "valid path accepted; all 5 bad paths and all 4 bad digests rejected",
            True,
            {"accepted_event_type": ok_row.get("event_type"), "paths": path_results, "digests": digest_results},
            rejected=not (ok_row.get("event_type") == "MVP_REPLY_RECEIVED"
                          and all(str(v).startswith("rejected") for v in path_results.values())
                          and all(str(v).startswith("rejected") for v in digest_results.values())),
        )
        # reconcile_mvp must refuse dropped&!recovered at API level
        recon_raised = None
        try:
            mvp_mod.reconcile_mvp(
                j, board_card_id="CARD-MVP-R6-SAFE", work_order_id="WO-MVP-R6-SAFE", dispatch_id="disp_x",
                task_list_observed=False, dispatch_show_observed=False, dropped=True, recovered=False,
                requery_source="NOT_OBSERVED")
        except Exception as exc:  # noqa: BLE001
            recon_raised = getattr(exc, "code", type(exc).__name__)
        add(
            "R6-P19", "mvp_reply", "reconcile_mvp API refuses dropped=true/recovered=false",
            "R5-F-03", "reconcile_mvp(dropped=True, recovered=False)",
            "raises DROPPED_NOT_RECOVERED; no MVP_RECONCILED row written",
            True,
            {"raised": recon_raised,
             "reconciled_rows": len([r for r in j.events(event_type="MVP_RECONCILED")])},
            rejected=not (recon_raised == "DROPPED_NOT_RECOVERED"
                          and not any(r.get("event_type") == "MVP_RECONCILED" for r in j.events())),
        )
    finally:
        j.close()

    # R5-F-09: helpers accept and emit owner provenance; dispatch OUTCOME carries owner_approved_at
    d, j = fresh("provenance")
    try:
        seed_mode_enabled(j)
        ts = utc_now_iso(-30)
        wo, c, a, s = "WO-MVP-R6-PROV", "CARD-MVP-R6-PROV", "OWNER-APPROVAL-2026-12-29-R6-PROV", "sha256:" + "f" * 64
        seed_approval(j, wo=wo, card=c, spec_hash=s, approval_id=a, approved_at=ts)
        prov = {"owner_approved": True, "owner_approved_at": ts, "owner_approval_id": a}
        mvp_mod.record_board_card_created(j, board_card_id=c, work_order_id=wo, category="MVP_CODEX_RESEARCH_DOC",
                                          spec_hash=s, title_digest="sha256:" + "1" * 64)
        mvp_mod.record_dispatch_requested(j, board_card_id=c, work_order_id=wo, category="MVP_CODEX_RESEARCH_DOC",
                                          spec_hash=s, envelope_digest="sha256:" + "2" * 64)
        broker, ctl = broker_for(j)
        res = broker.submit(make_order(wo=wo, card=c, approval_id=a, approved_at=ts, spec_hash=s),
                            lambda o: {"status": "DISPATCHED", "dispatch_id": "disp_prov_1"}, mvp_mode_allowed=True)
        mvp_mod.record_board_update(j, board_card_id=c, work_order_id=wo, card_status="IN_PROGRESS",
                                    reason_code="R6_PROV", dispatch_id="disp_prov_1", **prov)
        mvp_mod.record_seat_started(j, board_card_id=c, work_order_id=wo, dispatch_id="disp_prov_1",
                                    seat_id="seat_mvp_codex_01", orca_task_id="task_r6", orca_dispatch_id="disp_prov_1",
                                    seat_workdir="/tmp/x", **prov)
        mvp_mod.record_reply_received(j, board_card_id=c, work_order_id=wo, dispatch_id="disp_prov_1",
                                      reply_envelope_id="mvpreply_" + "b" * 32, reply_status="COMPLETED",
                                      deliverable_paths=["segment2/mvp/work/x.md"],
                                      deliverable_digest="sha256:" + "3" * 64, result_code="OK",
                                      seat_started_at_utc=ts, seat_completed_at_utc=utc_now_iso(),
                                      **prov)
        mvp_mod.reconcile_mvp(j, board_card_id=c, work_order_id=wo, dispatch_id="disp_prov_1",
                              task_list_observed=True, dispatch_show_observed=True, dropped=False,
                              recovered=False, requery_source="TASK_LIST_AND_DISPATCH_SHOW", **prov)
        mvp_mod.record_schedule_update(j, board_card_id=c, work_order_id=wo, schedule_action="CLOSE_CARD", **prov)
        mvp_mod.compute_and_record_ux_metrics(j, board_card_id=c, work_order_id=wo, **prov)
        wanted = ["MVP_BOARD_CARD_UPDATED", "MVP_SEAT_STARTED", "MVP_REPLY_RECEIVED",
                  "MVP_RECONCILED", "MVP_SCHEDULE_UPDATED", "MVP_UX_METRICS"]
        latest = {}
        for r in j.events():
            pl = pj(r)
            if pl.get("work_order_id") == wo and r.get("event_type") in wanted:
                latest[r["event_type"]] = {
                    "owner_approved": pl.get("owner_approved"),
                    "owner_approved_at": pl.get("owner_approved_at"),
                    "owner_approval_id": pl.get("owner_approval_id"),
                    "mvp": pl.get("mvp"), "board_card_id": pl.get("board_card_id"),
                }
        outcome_rows = [pj(r) for r in j.events(event_type="OUTCOME") if r.get("work_order_id") == wo]
        dispatched_rows = [pj(r) for r in j.events(event_type="DISPATCH_DISPATCHED") if r.get("work_order_id") == wo]
        add(
            "R6-P20", "mvp_journal", "record_* helpers emit owner_approved/owner_approved_at/owner_approval_id (+mvp/board_card_id)",
            "R5-F-09", "new board/seat/reply/reconcile/schedule/UX events built via mvp.py helpers with provenance",
            "all six event types carry the three owner fields plus mvp=true and board_card_id; schedule also updates board",
            True,
            {"dispatch_status": res.status, "event_provenance": latest,
             "dispatch_dispatched_owner_approved_at": (dispatched_rows[-1] if dispatched_rows else {}).get("owner_approved_at"),
             "outcome_owner_fields": {k: (outcome_rows[-1] if outcome_rows else {}).get(k)
                                      for k in ("mvp", "board_card_id", "owner_approved", "owner_approved_at", "owner_approval_id")}},
            rejected=not (
                res.ok is True
                and all(v.get("owner_approved") is True and v.get("owner_approved_at") == ts
                        and v.get("owner_approval_id") == a and v.get("mvp") is True
                        and v.get("board_card_id") == c for v in latest.values())
                and set(latest) == set(wanted)
                and (outcome_rows[-1].get("owner_approved_at") == ts if outcome_rows else False)
                and (outcome_rows[-1].get("mvp") is True and outcome_rows[-1].get("board_card_id") == c)
            ),
        )
    finally:
        j.close()

    # run_mvp_full_chain.build_spec input brief digest must be single hash of file bytes
    try:
        spec = mods["run_mvp_full_chain"].build_spec()
        brief_rel = (spec.get("inputs") or [{}])[0]
        sandbox_brief = sandbox / "mvp" / "work" / "inputs" / "MVP-001-BRIEF.md"
        expected = "sha256:" + sha256_file(sandbox_brief)
        add(
            "R6-P21", "mvp_deliverable", "run_mvp_full_chain.build_spec() input-brief digest is sha256(file bytes), no double hash",
            "R5-F-11", "build_spec() in sandbox copy (identical brief bytes to live)",
            "inputs[0].sha256 == 'sha256:'+sha256(brief bytes)",
            True,
            {"spec_input_sha256": brief_rel.get("sha256"), "expected": expected,
             "brief_path": brief_rel.get("path")},
            rejected=not (brief_rel.get("sha256") == expected),
        )
    except Exception as exc:  # noqa: BLE001
        add("R6-P21", "mvp_deliverable", "run_mvp_full_chain.build_spec() input-brief digest single hash",
            "R5-F-11", "build_spec()", "single hash", True,
            {"exception": f"{type(exc).__name__}: {exc}"}, rejected=True)

    # baseline guardrail / enforce detector / denominator / approval boundary / sleep declarations
    try:
        from courier2 import activation_gate as ag
        detected = {
            "ENFORCE_ENABLED": ag._is_full_enforce_activation_event({"event_type": "ENFORCE_ENABLED"}),
            "MODE_ENFORCE_ACTIVATED": ag._is_full_enforce_activation_event({"event_type": "MODE_ENFORCE_ACTIVATED"}),
            "payload_full_enforce_enabled": ag._is_full_enforce_activation_event(
                {"event_type": "MODE_CHANGED", "payload": {"full_enforce_enabled": True}}),
            "mode_full_enforce": ag._is_full_enforce_activation_event(
                {"event_type": "MODE_ENABLED", "payload": {"mode": "FULL_ENFORCE"}}),
        }
        benign = {
            "CANARY_WOULD_BLOCK": ag._is_full_enforce_activation_event({"event_type": "CANARY_WOULD_BLOCK"}),
            "ENFORCE_DISABLED": ag._is_full_enforce_activation_event({"event_type": "ENFORCE_DISABLED"}),
            "ROLLBACK_ENFORCE_CHANGED": ag._is_full_enforce_activation_event({"event_type": "ROLLBACK_ENFORCE_CHANGED"}),
            "activation_evaluated_composite": ag._is_full_enforce_activation_event(
                {"event_type": "ACTIVATION_EVALUATED", "payload": {"mode": "COMPOSITE_SHADOW"}}),
        }
        add(
            "R6-B04", "enforce_detector", "full-enforce activation detector flags enforce events and ignores canary/rollback/disabled",
            "baseline", "synthetic events into activation_gate._is_full_enforce_activation_event",
            "all four enforce signals detected; all four benign signals ignored",
            True,
            {"detected": detected, "benign": benign},
            rejected=not (all(detected.values()) and not any(benign.values())),
        )
        criteria = read_json(sandbox / "config" / "activation-criteria.json")
        now_dt = datetime.now(timezone.utc)
        win_hit = ag.enforce_events_in_window(
            [{"event_type": "ENFORCE_MODE_CHANGED", "full_enforce_enabled": True,
              "ts_utc": now_dt.isoformat()}], now_dt, criteria)
        win_malformed = ag.enforce_events_in_window(
            [{"event_type": "ENFORCE_MODE_CHANGED", "full_enforce_enabled": True, "ts_utc": "not-a-timestamp"}],
            now_dt, criteria)
        win_clean = ag.enforce_events_in_window(
            [{"event_type": "ACTIVATION_EVALUATED", "ts_utc": now_dt.isoformat()}], now_dt, criteria)
        changed_a = ag.guardrail_enforce_changed("aa", "bb")
        changed_b = ag.guardrail_enforce_changed("aa", "aa")
        snap = ag.enforce_state_snapshot([
            {"event_type": "ENFORCE_STATE_CHANGED"},
            {"event_type": "ACTIVATION_EVALUATED"},
            {"event_type": "X", "payload": {"full_enforce_enabled": True}},
        ])
        add(
            "R6-B05", "guardrail_digest", "enforce concurrency window catches full-enforce events incl. malformed timestamps",
            "baseline", "enforce_events_in_window / guardrail_enforce_changed / enforce_state_snapshot",
            "in-window enforce hit => ok=false; malformed ts fail-closed hit; clean events ok=true; changed digest detected; snapshot keeps only enforce-related events",
            True,
            {"hit_ok": win_hit.get("ok"), "hit_count": len(win_hit.get("hits") or []),
             "malformed_ok": win_malformed.get("ok"),
             "malformed_reasons": [h.get("reason") for h in (win_malformed.get("hits") or [])],
             "clean_ok": win_clean.get("ok"),
             "changed_true": changed_a, "changed_same": changed_b,
             "snapshot_len": len(snap)},
            rejected=not (win_hit.get("ok") is False and len(win_hit.get("hits") or []) == 1
                          and win_malformed.get("ok") is False
                          and "MALFORMED_TIMESTAMP_FAIL_CLOSED" in [h.get("reason") for h in (win_malformed.get("hits") or [])]
                          and win_clean.get("ok") is True and changed_a is True and changed_b is False
                          and len(snap) == 2),
        )
        from courier2 import canary
        denom = canary.authoritative_denominator()
        mut_raised = None
        try:
            canary.mutate_denominator(None, current=300)
        except Exception as exc:  # noqa: BLE001
            mut_raised = type(exc).__name__
        add(
            "R6-B06", "denominator", "denominator pinned at 116/300 single account and mutation denied",
            "baseline", "courier2.canary authoritative_denominator/mutate_denominator",
            "current=116 target=300 single account name; mutate_denominator raises PermissionError/DenominatorMutationDenied",
            True,
            {"current": canary.current_denominator(), "target": canary.target_denominator(),
             "owner": canary.denominator_owner(),
             "authoritative": repr(denom),
             "authoritative_current": getattr(denom, "current", None) or getattr(denom, "value", None),
             "mutation_raised": mut_raised},
            rejected=not (canary.DENOMINATOR_CURRENT == 116 and canary.DENOMINATOR_TARGET == 300
                          and mut_raised in {"PermissionError", "DenominatorMutationDenied"}),
        )
        from courier2.approval import ApprovalBoundary
        d2, j2 = fresh("approval_boundary")
        try:
            ab = ApprovalBoundary(journal=j2, root=sandbox)
            r1 = ab.approve({"work_order_id": "WO-MVP-R6-AB", "owner_override": True, "admin": True,
                             "approve": True, "mode": "OWNER_APPROVED"})
            r2 = ab.request_approval({"reply_envelope": {"is_approval": True}, "work_order_id": "WO-MVP-R6-AB"})
            audit = [pj(r) for r in j2.events(event_type="APPROVAL_CALL_REJECTED")]
            add(
                "R6-B07", "approval", "ApprovalBoundary.approve/request_approval are rejection traps with audit",
                "baseline", "approve() with admin/owner_override flags and reply-envelope approval attempt",
                "both ok=false, approved=false, executed=false, code APPROVE_FORBIDDEN_OWNER_ONLY; audit rows written",
                True,
                {"approve": {"ok": r1.get("ok"), "code": r1.get("code"), "approved": r1.get("approved"),
                             "executed": r1.get("executed"), "surfaces": r1.get("blocked_surfaces")},
                 "request_approval": {"ok": r2.get("ok"), "code": r2.get("code")},
                 "audit_rows": len(audit), "audit_decisions": [a.get("decision") for a in audit]},
                rejected=not (r1.get("ok") is False and r1.get("approved") is False
                              and r1.get("executed") is False
                              and r1.get("code") == "APPROVE_FORBIDDEN_OWNER_ONLY"
                              and r2.get("ok") is False and len(audit) >= 2),
            )
        finally:
            j2.close()
        sig = inspect.signature(ag.load_sleep_declarations)
        decls = ag.load_sleep_declarations(sandbox)
        add(
            "R6-B08", "fake_sleep", "sleep declarations loader takes only a root (no caller-injectable registry)",
            "baseline", "inspect activation_gate.load_sleep_declarations + call on sandbox",
            "single parameter (root), returns list from shipped config/pc-sleep-declarations.json",
            True,
            {"signature": str(sig), "param_count": len(sig.parameters),
             "declaration_count": len(decls) if isinstance(decls, list) else type(decls).__name__},
            rejected=not (len(sig.parameters) == 1 and isinstance(decls, list)),
        )
    except Exception as exc:  # noqa: BLE001
        add("R6-B04", "enforce_detector", "baseline code guardrail probes", "baseline", "activation_gate/canary/approval",
            "probes run", True, {"exception": f"{type(exc).__name__}: {exc}"}, rejected=True)

class FakeProc:
    def __init__(self, returncode: int = 0, stdout: str = "", stderr: str = ""):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


def run_cli(mod: Any, argv: list[str]) -> tuple[int, str, Any, str | None]:
    buf = io.StringIO()
    rc: Any = 0
    exit_msg: str | None = None
    with redirect_stdout(buf):
        try:
            rc = mod.main(list(argv))
        except SystemExit as exc:  # argparse / SystemExit("CODE")
            if isinstance(exc.code, int) or exc.code is None:
                rc = int(exc.code or 0)
            else:
                rc = 1
                exit_msg = str(exc.code)
        except Exception as exc:  # noqa: BLE001
            rc = 99
            exit_msg = f"{type(exc).__name__}: {exc}"
    out = buf.getvalue()
    parsed = None
    try:
        parsed = json.loads(out)
    except Exception:  # noqa: BLE001
        parsed = None
    return int(rc), out, parsed, exit_msg


def load_courier(case_root: Path) -> Any:
    import importlib.util

    tools = str(case_root / "tools")
    if tools not in sys.path:
        sys.path.insert(0, tools)
    spec = importlib.util.spec_from_file_location(
        "mvp_courier_under_test", str(case_root / "tools" / "mvp_courier.py"))
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


def list_files(root: Path) -> set[str]:
    out = set()
    for p in root.rglob("*"):
        if p.is_file():
            out.add(p.relative_to(root).as_posix())
    return out


SPEC_DEFAULT = "sha256:" + "1" * 64


def prep_root(td: Path, sandbox: Path, name: str) -> Path:
    root = td / "cli" / name
    if root.exists():
        shutil.rmtree(root)
    shutil.copytree(sandbox, root)
    return root


def seed_case_journal(root: Path, *, enable: bool = True, approvals: list[dict[str, Any]] | None = None) -> None:
    j = open_journal(root / "state" / "journal.sqlite")
    try:
        if enable:
            seed_mode_enabled(j)
        for ap in (approvals or []):
            seed_approval(j, **ap)
    finally:
        j.close()


def write_order(root: Path, order: dict[str, Any], name: str | None = None) -> Path:
    path = root / "mvp" / "work-orders" / (name or f"{order['work_order_id']}.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(order, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def journal_state(root: Path, event_types: list[str] | None = None) -> dict[str, Any]:
    j = open_journal(root / "state" / "journal.sqlite", writer=False)
    try:
        rows = [dict(r) for r in j.events()]
    finally:
        j.close()
    return {
        "count": len(rows),
        "seq_types": [(r["seq"], r["event_type"]) for r in rows],
        "rows": rows,
    }


def cli_cases(td: Path, sandbox: Path) -> None:
    from courier2 import mvp as mvp_mod

    disp_args_base = ["dispatch"]

    # ---------------- R5-F-01 override guards (no Orca / no journal mutation) -------------
    def dispatch_override_case(case_id: str, name: str, extra_args: list[str], expected_code: str | None,
                               expect_reject: bool) -> None:
        root = prep_root(td, sandbox, name)
        wo, card, aid = "WO-MVP-R6-901", "CARD-MVP-901", "OWNER-APPROVAL-2026-12-29-R6-901"
        ts = utc_now_iso(-30)
        order = make_order(wo=wo, card=card, approval_id=aid, approved_at=ts, spec_hash=SPEC_DEFAULT)
        seed_case_journal(root, enable=True, approvals=[dict(
            wo=wo, card=card, spec_hash=SPEC_DEFAULT, approval_id=aid, approved_at=ts)])
        order_path = write_order(root, order)
        before = journal_state(root)["count"]
        mod = load_courier(root)
        calls: list[list[str]] = []
        mod._run_orca = lambda args, timeout=300: (calls.append(list(args)) or FakeProc(
            0, json.dumps({"ok": True, "result": {"dispatchId": "ctx_r6_901", "taskId": "task_r6_901",
                                                   "runId": "run_r6_901", "state": "running"}}), ""))
        argv = ["dispatch", "--work-order-file", str(order_path),
                "--seat-spec-file", "mvp/seat-specs/MVP-001-SEAT-SPEC.md"] + extra_args
        rc, out, parsed, exit_msg = run_cli(mod, argv)
        after_state = journal_state(root)
        code = (parsed or {}).get("code") if isinstance(parsed, dict) else None
        new_events = [t for _, t in after_state["seq_types"][before:]]
        observed = {
            "rc": rc, "code": code, "exit_msg": exit_msg,
            "dispatcher_calls": len(calls),
            "orca_call_agent_arg": (calls[0][calls[0].index("--agent") + 1] if calls and "--agent" in calls[0] else None),
            "new_journal_events": new_events,
            "dispatched_events": new_events.count("DISPATCH_DISPATCHED"),
        }
        if expect_reject:
            guard_ok = bool(rc != 0 and len(calls) == 0 and "DISPATCH_DISPATCHED" not in new_events
                            and (expected_code is None or code == expected_code))
        else:
            guard_ok = bool(rc == 0 and len(calls) == 1 and "DISPATCH_DISPATCHED" in new_events)
        add(case_id, "mvp_cli_partition",
            f"CLI dispatch override guard: {name}", "R5-F-01",
            " ".join(argv[-4:]) if len(argv) > 4 else "defaults",
            ("rejected before Orca with " + str(expected_code) + ", no journal events") if expect_reject
            else "accepted (equals expected workdir/agent/handle)",
            expect_reject, observed, not guard_ok)

    dispatch_override_case("R6-C01", "agent_non_codex", ["--agent", "claude"],
                           "MVP_AGENT_OVERRIDE_REJECTED", True)
    dispatch_override_case("R6-C02", "agent_empty_string", ["--agent", ""],
                           "MVP_AGENT_OVERRIDE_REJECTED", True)
    out_root_marker = td / "outside_seat"
    out_root_marker.mkdir(parents=True, exist_ok=True)
    dispatch_override_case("R6-C03", "workdir_outside", ["--workdir", str(out_root_marker)],
                           "MVP_WORKDIR_OVERRIDE_REJECTED", True)
    dispatch_override_case("R6-C04", "seat_spec_outside", ["--seat-spec-file", "config/mvp-mode.json"],
                           "MVP_SEAT_SPEC_PATH_REJECTED", True)
    dispatch_override_case("R6-C05", "seat_spec_dotdot_outside",
                           ["--seat-spec-file", "mvp/seat-specs/../../config/mvp-mode.json"],
                           "MVP_SEAT_SPEC_PATH_REJECTED", True)
    dispatch_override_case("R6-C06", "from_handle_foreign", ["--from-handle", "term_foreign-handle-0000"],
                           "MVP_FROM_HANDLE_OVERRIDE_REJECTED", True)
    # workdir forms: logical partition alias vs relative-to-ROOT "mvp/work" vs absolute ROOT/mvp/work
    root = prep_root(td, sandbox, "workdir_logical_alias")
    wo, card, aid = "WO-MVP-R6-920", "CARD-MVP-920", "OWNER-APPROVAL-2026-12-29-R6-920"
    ts = utc_now_iso(-30)
    seed_case_journal(root, enable=True, approvals=[dict(
        wo=wo, card=card, spec_hash=SPEC_DEFAULT, approval_id=aid, approved_at=ts)])
    order_path = write_order(root, make_order(wo=wo, card=card, approval_id=aid, approved_at=ts, spec_hash=SPEC_DEFAULT))
    mod = load_courier(root)
    calls = []
    mod._run_orca = lambda args, timeout=300: (calls.append(list(args)) or FakeProc(
        0, json.dumps({"ok": True, "result": {"dispatchId": "ctx_r6_920", "taskId": "t920", "runId": "r920"}}), ""))
    rc, out, parsed, exit_msg = run_cli(mod, [
        "dispatch", "--work-order-file", str(order_path),
        "--seat-spec-file", "mvp/seat-specs/MVP-001-SEAT-SPEC.md", "--workdir", "segment2/mvp/work"])
    expected_wd = "path:" + str((root / "mvp" / "work").resolve())
    mutated_foreign = any(c and "--worktree" in c and c[c.index("--worktree") + 1] != expected_wd for c in calls)
    add(
        "R6-C07", "mvp_cli_partition", "CLI dispatch with logical --workdir 'segment2/mvp/work' never escapes ROOT/mvp/work",
        "R5-F-01", "--workdir segment2/mvp/work",
        "accepted only by mapping to ROOT/mvp/work; otherwise rejected without Orca call; never dispatches to a foreign directory",
        False,
        {"rc": rc, "code": (parsed or {}).get("code"), "orca_calls": len(calls),
         "orca_worktree": (calls[0][calls[0].index("--worktree") + 1] if calls and "--worktree" in calls[0] else None),
         "expected_worktree": expected_wd, "dispatched_to_foreign_dir": mutated_foreign},
        rejected=mutated_foreign,
    )
    root = prep_root(td, sandbox, "workdir_absolute_partition")
    seed_case_journal(root, enable=True, approvals=[dict(
        wo=wo, card=card, spec_hash=SPEC_DEFAULT, approval_id=aid, approved_at=ts)])
    order_path = write_order(root, make_order(wo=wo, card=card, approval_id=aid, approved_at=ts, spec_hash=SPEC_DEFAULT))
    mod = load_courier(root)
    calls = []
    mod._run_orca = lambda args, timeout=300: (calls.append(list(args)) or FakeProc(
        0, json.dumps({"ok": True, "result": {"dispatchId": "ctx_r6_920", "taskId": "t920", "runId": "r920"}}), ""))
    rc, out, parsed, exit_msg = run_cli(mod, [
        "dispatch", "--work-order-file", str(order_path),
        "--seat-spec-file", "mvp/seat-specs/MVP-001-SEAT-SPEC.md",
        "--workdir", str((root / "mvp" / "work").resolve())])
    wd_arg = (calls[0][calls[0].index("--worktree") + 1] if calls and "--worktree" in calls[0] else None)
    expected_wd_abs = "path:" + str((root / "mvp" / "work").resolve())
    add(
        "R6-C08", "mvp_cli_partition", "CLI dispatch accepts absolute --workdir equal to ROOT/mvp/work",
        "R5-F-01", "--workdir <abs ROOT/mvp/work>",
        "rc=0; Orca worktree == path:<ROOT/mvp/work>",
        False,
        {"rc": rc, "code": (parsed or {}).get("code"), "orca_calls": len(calls),
         "orca_worktree": wd_arg, "expected_worktree": expected_wd_abs},
        rejected=not (rc == 0 and wd_arg == expected_wd_abs),
    )

    # ---------------- R5-F-01 positive control: normal dispatch ---------------------------
    root = prep_root(td, sandbox, "dispatch_normal")
    wo, card, aid = "WO-MVP-R6-902", "CARD-MVP-902", "OWNER-APPROVAL-2026-12-29-R6-902"
    ts = utc_now_iso(-30)
    order = make_order(wo=wo, card=card, approval_id=aid, approved_at=ts, spec_hash=SPEC_DEFAULT)
    seed_case_journal(root, enable=True, approvals=[dict(
        wo=wo, card=card, spec_hash=SPEC_DEFAULT, approval_id=aid, approved_at=ts)])
    order_path = write_order(root, order)
    mod = load_courier(root)
    calls = []
    mod._run_orca = lambda args, timeout=300: (calls.append(list(args)) or FakeProc(
        0, json.dumps({"ok": True, "result": {"dispatchId": "ctx_r6_902", "taskId": "task_r6_902",
                                               "runId": "run_r6_902", "state": "running"}}), ""))
    rc, out, parsed, exit_msg = run_cli(mod, [
        "dispatch", "--work-order-file", str(order_path),
        "--seat-spec-file", "mvp/seat-specs/MVP-001-SEAT-SPEC.md"])
    st = journal_state(root)
    rows_after = st["rows"]
    dd = [r for r in rows_after if r["event_type"] == "DISPATCH_DISPATCHED"]
    bu = [r for r in rows_after if r["event_type"] == "MVP_BOARD_CARD_UPDATED" and pj(r).get("card_status") == "IN_PROGRESS"]
    ss = [r for r in rows_after if r["event_type"] == "MVP_SEAT_STARTED"]
    receipt_path = root / "mvp" / "evidence" / f"orca-worker-start-{wo}.json"
    argv_used = calls[0] if calls else []
    expected_workdir = "path:" + str((root / "mvp" / "work").resolve())
    coord = read_json(root / "mvp" / "coordinator-terminal.json").get("handle")
    add(
        "R6-C09", "mvp_cli_partition", "normal CLI dispatch: codex agent, ROOT/mvp/work worktree, coordinator handle, single DISPATCH_DISPATCHED",
        "baseline", "CLI dispatch with defaults on temp sandbox root + fake Orca",
        "rc=0; exactly one orchestration worker-start call with --agent codex, --worktree path:<ROOT>/mvp/work, --from coordinator; "
        "DISPATCH_DISPATCHED written; new board/seat events carry owner provenance",
        False,
        {"rc": rc, "ok": (parsed or {}).get("ok"), "dispatch_id": (parsed or {}).get("dispatch_id"),
         "orca_args": argv_used,
         "agent": (argv_used[argv_used.index("--agent") + 1] if "--agent" in argv_used else None),
         "worktree_matches": ("--worktree" in argv_used and argv_used[argv_used.index("--worktree") + 1] == expected_workdir),
         "from_matches_coordinator": ("--from" in argv_used and argv_used[argv_used.index("--from") + 1] == coord),
         "dispatch_dispatched_rows": len(dd),
         "dispatch_dispatched_payload_mvp": pj(dd[0]).get("mvp") if dd else None,
         "board_in_progress_owner": {k: pj(bu[0]).get(k) for k in ("owner_approved", "owner_approved_at", "owner_approval_id")} if bu else None,
         "seat_started_owner": {k: pj(ss[0]).get(k) for k in ("owner_approved", "owner_approved_at", "owner_approval_id")} if ss else None,
         "receipt_written": receipt_path.is_file(),
         "ops_state_written": (root / "state" / f"mvp-ops-{wo}.json").is_file()},
        rejected=not (
            rc == 0 and len(calls) == 1 and expected_workdir in argv_used and coord in argv_used
            and "codex" in argv_used and len(dd) == 1 and pj(dd[0]).get("mvp") is True
            and bool(bu) and pj(bu[0]).get("owner_approved_at") == ts
            and pj(bu[0]).get("owner_approval_id") == aid
            and bool(ss) and pj(ss[0]).get("owner_approved") is True
            and pj(ss[0]).get("owner_approved_at") == ts
            and receipt_path.is_file()
        ),
    )

    # ---------------- dispatch gate negatives -------------------------------------------
    root = prep_root(td, sandbox, "dispatch_mode_off")
    wo, card, aid = "WO-MVP-R6-903", "CARD-MVP-903", "OWNER-APPROVAL-2026-12-29-R6-903"
    ts = utc_now_iso(-30)
    order = make_order(wo=wo, card=card, approval_id=aid, approved_at=ts, spec_hash=SPEC_DEFAULT)
    seed_case_journal(root, enable=False, approvals=[dict(
        wo=wo, card=card, spec_hash=SPEC_DEFAULT, approval_id=aid, approved_at=ts)])
    order_path = write_order(root, order)
    mod = load_courier(root)
    calls = []
    mod._run_orca = lambda args, timeout=300: (calls.append(list(args)) or FakeProc(0, "{}", ""))
    rc, out, parsed, exit_msg = run_cli(mod, [
        "dispatch", "--work-order-file", str(order_path),
        "--seat-spec-file", "mvp/seat-specs/MVP-001-SEAT-SPEC.md"])
    add(
        "R6-C10", "mvp_mode", "CLI dispatch refused when mvp_mode is off",
        "baseline", "journal without MVP_MODE_ENABLED",
        "rc=2 code MVP_MODE_DISABLED, no dispatcher call",
        True,
        {"rc": rc, "code": (parsed or {}).get("code"), "dispatcher_calls": len(calls)},
        rejected=not (rc == 2 and (parsed or {}).get("code") == "MVP_MODE_DISABLED" and len(calls) == 0),
    )

    root = prep_root(td, sandbox, "dispatch_no_approval")
    wo, card, aid = "WO-MVP-R6-904", "CARD-MVP-904", "OWNER-APPROVAL-2026-12-29-R6-904"
    ts = utc_now_iso(-30)
    order = make_order(wo=wo, card=card, approval_id=aid, approved_at=ts, spec_hash=SPEC_DEFAULT)
    seed_case_journal(root, enable=True, approvals=[])
    order_path = write_order(root, order)
    mod = load_courier(root)
    calls = []
    mod._run_orca = lambda args, timeout=300: (calls.append(list(args)) or FakeProc(0, "{}", ""))
    rc, out, parsed, exit_msg = run_cli(mod, [
        "dispatch", "--work-order-file", str(order_path),
        "--seat-spec-file", "mvp/seat-specs/MVP-001-SEAT-SPEC.md"])
    add(
        "R6-C11", "mvp_approval", "CLI dispatch without Owner approval in journal refused and audited",
        "baseline", "enabled mvp_mode but no MVP_OWNER_APPROVAL row",
        "rc=2 code OWNER_APPROVAL_REQUIRED, dispatcher not called, DISPATCH_REJECTED audited",
        True,
        {"rc": rc, "code": (parsed or {}).get("code"), "dispatcher_calls": len(calls),
         "rejected_audits": sum(1 for r in journal_state(root)["rows"] if r["event_type"] == "DISPATCH_REJECTED")},
        rejected=not (rc == 2 and (parsed or {}).get("code") == "OWNER_APPROVAL_REQUIRED" and len(calls) == 0),
    )

    # ---------------- R5-F-02 CLI: ambiguous first dispatch holds the seat --------------
    root = prep_root(td, sandbox, "dispatch_indeterminate")
    ts = utc_now_iso(-30)
    wo1, c1, a1 = "WO-MVP-R6-905", "CARD-MVP-905", "OWNER-APPROVAL-2026-12-29-R6-905"
    wo2, c2, a2 = "WO-MVP-R6-906", "CARD-MVP-906", "OWNER-APPROVAL-2026-12-29-R6-906"
    seed_case_journal(root, enable=True, approvals=[
        dict(wo=wo1, card=c1, spec_hash=SPEC_DEFAULT, approval_id=a1, approved_at=ts),
        dict(wo=wo2, card=c2, spec_hash=SPEC_DEFAULT, approval_id=a2, approved_at=ts)])
    p1 = write_order(root, make_order(wo=wo1, card=c1, approval_id=a1, approved_at=ts, spec_hash=SPEC_DEFAULT))
    p2 = write_order(root, make_order(wo=wo2, card=c2, approval_id=a2, approved_at=ts, spec_hash=SPEC_DEFAULT))
    mod = load_courier(root)
    calls = []
    mod._run_orca = lambda args, timeout=300: (calls.append(list(args)) or FakeProc(1, "", "orca worker-start ambiguous failure"))
    rc1, out1, parsed1, _ = run_cli(mod, [
        "dispatch", "--work-order-file", str(p1), "--seat-spec-file", "mvp/seat-specs/MVP-001-SEAT-SPEC.md"])
    mid_state = journal_state(root)
    jro = open_journal(root / "state" / "journal.sqlite", writer=False)
    try:
        open_after_first = mvp_mod.open_mvp_work_orders(jro)
    finally:
        jro.close()
    rc2, out2, parsed2, _ = run_cli(mod, [
        "dispatch", "--work-order-file", str(p2), "--seat-spec-file", "mvp/seat-specs/MVP-001-SEAT-SPEC.md"])
    after_state = journal_state(root)
    add(
        "R6-C12", "mvp_one_at_a_time", "CLI ambiguous dispatch => INDETERMINATE hold; second work order refused without Orca call",
        "R5-F-02", "fake Orca returns rc=1 unknown output; then second approved order dispatched",
        "first rc=2 status INDETERMINATE code DISPATCH_INDETERMINATE; open=[WO1]; second rc=2 code MVP_ONE_AT_A_TIME_ACTIVE_WORK_ORDER; Orca called once total",
        True,
        {"first": {"rc": rc1, "status": (parsed1 or {}).get("status"), "code": (parsed1 or {}).get("code")},
         "open_after_first": open_after_first,
         "second": {"rc": rc2, "code": (parsed2 or {}).get("code")},
         "orca_call_count": len(calls),
         "wo1_dispatched_events": sum(1 for r in after_state["rows"]
                                      if r["event_type"] == "DISPATCH_DISPATCHED" and r.get("work_order_id") == wo1),
         "updated_dispatch_dispatched_events": sum(1 for r in after_state["rows"]
                                                   if r["event_type"] == "DISPATCH_DISPATCHED")},
        rejected=not (rc1 == 2 and (parsed1 or {}).get("status") == "INDETERMINATE"
                      and (parsed1 or {}).get("code") == "DISPATCH_INDETERMINATE"
                      and open_after_first == [wo1]
                      and rc2 == 2 and (parsed2 or {}).get("code") == "MVP_ONE_AT_A_TIME_ACTIVE_WORK_ORDER"
                      and len(calls) == 1),
    )

    # ---------------- R5-F-05 CLI request traversal ------------------------------------
    traversal_ids = ["../../../escaped", "a/b", "..", "C:\\evil", "x\x00y", "WO\nX"]
    tr_results = {}
    tr_ok = True
    for idx, bad_wo in enumerate(traversal_ids):
        root = prep_root(td, sandbox, f"request_traversal_{idx}")
        seed_case_journal(root, enable=True)
        order = make_order(wo=bad_wo, card="CARD-MVP-R6-TR", approval_id="OWNER-APPROVAL-2026-12-29-R6-TR")
        p = root / "incoming.json"
        p.write_text(json.dumps(order, ensure_ascii=False), encoding="utf-8")
        files_before = list_files(root)
        mod = load_courier(root)
        rc, out, parsed, exit_msg = run_cli(mod, ["request", "--work-order-file", str(p)])
        files_after = list_files(root)
        st = journal_state(root)
        events_after_mode = [t for _, t in st["seq_types"] if t in
                             {"MVP_BOARD_CARD_CREATED", "MVP_DISPATCH_REQUESTED"}]
        new_files = sorted(files_after - files_before - {f"state/journal.sqlite", "state/journal.sqlite-wal",
                                                           "state/journal.sqlite-shm", "state/courier2.lock"})
        envelope_dir_files = sorted(files_after & {f for f in files_after if f.startswith("mvp/envelopes/")})
        # any path created outside the case root (recursive) would be a real escape
        escaped = (td / "escaped-ENVELOPE.json").exists() or (td / "cli" / "escaped-ENVELOPE.json").exists()
        tr_results[repr(bad_wo)] = {
            "rc": rc, "code": parsed.get("code") if isinstance(parsed, dict) else None,
            "exit_msg": exit_msg, "new_files": new_files, "board_events": events_after_mode,
            "envelope_files": envelope_dir_files, "escaped_file_outside_case": escaped,
        }
        if rc == 0 or events_after_mode or envelope_dir_files or new_files:
            tr_ok = False
    add(
        "R6-C13", "mvp_request_traversal", "CLI request rejects traversal/absolute/control work_order_id before any file or journal write",
        "R5-F-05", "6 malicious work_order_id values",
        "each rc!=0; no envelope written; no board journal events; no new files (outside journal/lock)",
        True,
        {"variants": tr_results}, rejected=not tr_ok,
    )
    # valid request control
    root = prep_root(td, sandbox, "request_valid")
    seed_case_journal(root, enable=True)
    wo = "WO-MVP-R6-907"
    order = make_order(wo=wo, card="CARD-MVP-907", approval_id="OWNER-APPROVAL-2026-12-29-R6-907")
    p = write_order(root, order)
    mod = load_courier(root)
    rc, out, parsed, exit_msg = run_cli(mod, ["request", "--work-order-file", str(p)])
    env_path = root / "mvp" / "envelopes" / f"{wo}-ENVELOPE.json"
    st = journal_state(root)
    types = [t for _, t in st["seq_types"]]
    # idempotent re-run
    rc_again, out2, parsed2, _ = run_cli(mod, ["request", "--work-order-file", str(p)])
    types2 = [t for _, t in journal_state(root)["seq_types"]]
    add(
        "R6-C14", "mvp_request_traversal", "CLI request valid order writes envelope under ROOT/mvp/envelopes and is idempotent on rerun",
        "baseline", "valid MVP order",
        "rc=0; envelope at ROOT/mvp/envelopes/<wo>-ENVELOPE.json; one MVP_BOARD_CARD_CREATED + one MVP_DISPATCH_REQUESTED even after rerun",
        False,
        {"rc": rc, "rc_rerun": rc_again, "envelope_exists": env_path.is_file(),
         "envelope_rel": env_path.relative_to(root).as_posix() if env_path.is_file() else None,
         "board_created": types.count("MVP_BOARD_CARD_CREATED"),
         "dispatch_requested": types.count("MVP_DISPATCH_REQUESTED"),
         "rerun_board_created": types2.count("MVP_BOARD_CARD_CREATED"),
         "rerun_dispatch_requested": types2.count("MVP_DISPATCH_REQUESTED"),
         "envelope_digest_in_stdout": (parsed or {}).get("envelope_digest")},
        rejected=not (rc == 0 and env_path.is_file() and types.count("MVP_BOARD_CARD_CREATED") == 1
                      and types.count("MVP_DISPATCH_REQUESTED") == 1
                      and types2.count("MVP_BOARD_CARD_CREATED") == 1
                      and types2.count("MVP_DISPATCH_REQUESTED") == 1),
    )

    # ---------------- R5-F-10 CLI approve binding --------------------------------------
    root = prep_root(td, sandbox, "approve_conflict")
    seed_case_journal(root, enable=True)
    mod = load_courier(root)
    ts = utc_now_iso(-30)
    aid = "OWNER-APPROVAL-2026-12-29-R6-908"
    order_a = make_order(wo="WO-MVP-R6-908", card="CARD-MVP-908", approval_id=aid, approved_at=ts, spec_hash=SPEC_DEFAULT)
    pa = write_order(root, order_a)
    rc_a, out_a, parsed_a, _ = run_cli(mod, [
        "approve", "--work-order-file", str(pa), "--owner-approval-id", aid,
        "--owner-approved-at", ts, "--owner-directive-ref", "OWNER-DIRECTIVE-2026-12-29T20:05-MVP", "--source", "owner"])
    evidence_path = root / "mvp" / "approvals" / f"{aid}.json"
    evidence_before = evidence_path.read_bytes() if evidence_path.is_file() else b""
    order_a_bytes = pa.read_bytes()
    # conflicting reuse: different work order / card / spec / time, same approval id
    order_b = make_order(wo="WO-MVP-R6-909", card="CARD-MVP-909", approval_id=aid,
                         approved_at=utc_now_iso(-20), spec_hash="sha256:" + "2" * 64)
    pb = write_order(root, order_b)
    pb_bytes = pb.read_bytes()
    rc_b, out_b, parsed_b, _ = run_cli(mod, [
        "approve", "--work-order-file", str(pb), "--owner-approval-id", aid,
        "--owner-approved-at", ts, "--owner-directive-ref", "OWNER-DIRECTIVE-2026-12-29T20:05-MVP", "--source", "owner"])
    evidence_after = evidence_path.read_bytes() if evidence_path.is_file() else b""
    st = journal_state(root)
    approvals_for_aid = [pj(r) for r in st["rows"]
                         if r["event_type"] == "MVP_OWNER_APPROVAL" and pj(r).get("owner_approval_id") == aid]
    add(
        "R6-C15", "mvp_approval_cli", "CLI approve rejects reusing approval_id bound to another work order/card/spec/time",
        "R5-F-10", "approve A (ok) then approve B with same approval_id and different bindings",
        "first rc=0; second rc=2 code OWNER_APPROVAL_ID_CONFLICT; order B file unchanged; evidence file unchanged; one approval row",
        True,
        {"first": {"rc": rc_a, "ok": (parsed_a or {}).get("ok")},
         "second": {"rc": rc_b, "ok": (parsed_b or {}).get("ok"), "code": (parsed_b or {}).get("code"),
                    "mismatched_fields": (parsed_b or {}).get("mismatched_fields")},
         "order_b_unchanged": pb.read_bytes() == pb_bytes,
         "order_b_owner_approved_after": json.loads(pb.read_text(encoding="utf-8")).get("owner_approved"),
         "evidence_unchanged": evidence_before == evidence_after,
         "evidence_work_order": json.loads(evidence_after.decode("utf-8")).get("work_order_id") if evidence_after else None,
         "approval_rows_for_id": len(approvals_for_aid)},
        rejected=not (rc_a == 0 and rc_b == 2 and (parsed_b or {}).get("code") == "OWNER_APPROVAL_ID_CONFLICT"
                      and pb.read_bytes() == pb_bytes and evidence_before == evidence_after
                      and len(approvals_for_aid) == 1),
    )
    # different time only
    pc = write_order(root, dict(order_a), name="conflict_time.json")
    pc_bytes_before = pc.read_bytes()
    rc_c, out_c, parsed_c, _ = run_cli(mod, [
        "approve", "--work-order-file", str(pc), "--owner-approval-id", aid,
        "--owner-approved-at", utc_now_iso(-25), "--owner-directive-ref", "OWNER-DIRECTIVE-2026-12-29T20:05-MVP",
        "--source", "owner"])
    add(
        "R6-C16", "mvp_approval_cli", "CLI approve rejects same approval_id with different owner_approved_at",
        "R5-F-10", "same wo/card/spec, different approval timestamp",
        "rc=2 OWNER_APPROVAL_ID_CONFLICT with owner_approved_at in mismatched_fields; order file unchanged",
        True,
        {"rc": rc_c, "code": (parsed_c or {}).get("code"), "mismatched": (parsed_c or {}).get("mismatched_fields"),
         "order_bytes_unchanged": pc.read_bytes() == pc_bytes_before},
        rejected=not (rc_c == 2 and (parsed_c or {}).get("code") == "OWNER_APPROVAL_ID_CONFLICT"
                      and "owner_approved_at" in ((parsed_c or {}).get("mismatched_fields") or [])
                      and pc.read_bytes() == pc_bytes_before),
    )
    # idempotent rerun with identical binding
    rc_d, out_d, parsed_d, _ = run_cli(mod, [
        "approve", "--work-order-file", str(pa), "--owner-approval-id", aid,
        "--owner-approved-at", ts, "--owner-directive-ref", "OWNER-DIRECTIVE-2026-12-29T20:05-MVP", "--source", "owner"])
    st_d = journal_state(root)
    rows_d = [pj(r) for r in st_d["rows"]
              if r["event_type"] == "MVP_OWNER_APPROVAL" and pj(r).get("owner_approval_id") == aid]
    add(
        "R6-C17", "mvp_approval_cli", "CLI approve rerun with identical binding is idempotent (no duplicate approval row)",
        "R5-F-10", "repeat approve A with identical fields",
        "rc=0; still exactly one MVP_OWNER_APPROVAL row for the id; evidence still bound to A",
        False,
        {"rc": rc_d, "ok": (parsed_d or {}).get("ok"), "approval_rows": len(rows_d),
         "evidence_work_order": json.loads(evidence_path.read_text(encoding="utf-8")).get("work_order_id")},
        rejected=not (rc_d == 0 and len(rows_d) == 1),
    )
    # directive ref drift on rerun (binding fields same)
    evidence_pre_drift = evidence_path.read_bytes()
    rc_e, out_e, parsed_e, _ = run_cli(mod, [
        "approve", "--work-order-file", str(pa), "--owner-approval-id", aid,
        "--owner-approved-at", ts, "--owner-directive-ref", "OWNER-DIRECTIVE-2026-12-29T20:12-MVP-BASELINE-COMPARISON",
        "--source", "owner"])
    evidence_post_drift = evidence_path.read_bytes()
    ev_json = json.loads(evidence_post_drift.decode("utf-8")) if evidence_post_drift else {}
    journal_ref = (rows_d[-1].get("owner_directive_ref") if rows_d else None)
    add(
        "R6-C18", "mvp_approval_cli", "CLI approve rerun with a different owner_directive_ref must not silently diverge evidence from journal",
        "R5-F-10", "same 4 binding fields, different --owner-directive-ref",
        "either rejected as conflict, or evidence/order directive ref stays consistent with the journal approval row",
        True,
        {"rc": rc_e, "code": (parsed_e or {}).get("code"),
         "evidence_changed": evidence_pre_drift != evidence_post_drift,
         "evidence_directive_ref": ev_json.get("owner_directive_ref"),
         "journal_directive_ref": journal_ref,
         "order_file_directive_ref": json.loads(pa.read_text(encoding="utf-8")).get("owner_directive_ref"),
         "evidence_matches_journal": ev_json.get("owner_directive_ref") == journal_ref},
        rejected=not (rc_e != 0 or ev_json.get("owner_directive_ref") == journal_ref),
    )
    # approval-id path traversal
    root = prep_root(td, sandbox, "approve_traversal")
    seed_case_journal(root, enable=True)
    mod = load_courier(root)
    pt = write_order(root, make_order(wo="WO-MVP-R6-910", card="CARD-MVP-910",
                                      approval_id="OWNER-APPROVAL-2026-12-29-R6-910"))
    files_before = list_files(root)
    escaped_ok = True
    tr_ap = {}
    for bad in ("../../evil-approval", "OWNER-APPROVAL-x/y", "OWNER-APPROVAL-x\\y"):
        rc_t, out_t, parsed_t, msg_t = run_cli(mod, [
            "approve", "--work-order-file", str(pt), "--owner-approval-id", bad,
            "--owner-approved-at", utc_now_iso(-30), "--owner-directive-ref", "REF", "--source", "owner"])
        files_after = list_files(root)
        new_files = sorted(files_after - files_before - {"state/journal.sqlite", "state/journal.sqlite-wal",
                                                           "state/journal.sqlite-shm", "state/courier2.lock"})
        tr_ap[bad] = {"rc": rc_t, "new_files": new_files, "exit_msg": msg_t}
        if rc_t == 0 or new_files or (td / "evil-approval.json").exists():
            escaped_ok = False
    st_t = journal_state(root)
    approval_rows = sum(1 for r in st_t["rows"] if r["event_type"] == "MVP_OWNER_APPROVAL")
    add(
        "R6-C19", "mvp_approval_cli", "CLI approve rejects path-shaped --owner-approval-id before writing order/evidence/journal",
        "R5-F-05", "3 traversal approval ids",
        "all rc!=0; no files created; no approval rows",
        True,
        {"variants": tr_ap, "approval_rows": approval_rows},
        rejected=not (escaped_ok and approval_rows == 0),
    )

    # ---------------- R5-F-03/04/11 CLI complete ---------------------------------------
    def dispatch_then_complete(name: str, probe_observed: bool = False, deliverable_mode: str = "declared",
                               extra_complete: list[str] | None = None, probe_mode: str = "none",
                               deliverable_override_abs: str | None = None) -> tuple[Path, Any, dict[str, Any]]:
        root = prep_root(td, sandbox, name)
        ts = utc_now_iso(-30)
        wo, card, aid = "WO-MVP-R6-911", "CARD-MVP-911", "OWNER-APPROVAL-2026-12-29-R6-911"
        seed_case_journal(root, enable=True, approvals=[dict(
            wo=wo, card=card, spec_hash=SPEC_DEFAULT, approval_id=aid, approved_at=ts)])
        order_path = write_order(root, make_order(
            wo=wo, card=card, approval_id=aid, approved_at=ts, spec_hash=SPEC_DEFAULT))
        mod = load_courier(root)
        calls = []
        mod._run_orca = lambda args, timeout=300: (calls.append(list(args)) or FakeProc(
            0, json.dumps({"ok": True, "result": {"dispatchId": "ctx_r6_911", "taskId": "task_r6_911",
                                                   "runId": "run_r6_911", "state": "running"}}), ""))
        rc_d, _, parsed_d, _ = run_cli(mod, [
            "dispatch", "--work-order-file", str(order_path),
            "--seat-spec-file", "mvp/seat-specs/MVP-001-SEAT-SPEC.md"])
        ops = read_json(root / "state" / f"mvp-ops-{wo}.json") if (root / "state" / f"mvp-ops-{wo}.json").is_file() else {}
        dispatch_id = ops.get("dispatch_id") or "ctx_r6_911"
        if deliverable_mode == "declared":
            dpath = root / "mvp" / "work" / "MVP-001-DELIVERABLE.md"
            dpath.write_bytes(b"# r6 deliverable\n\n## section\nbody bytes for digest check\n")
        elif deliverable_mode == "other":
            (root / "mvp" / "work" / "OTHER.md").write_bytes(b"other file\n")
        elif deliverable_mode == "missing":
            pass
        if probe_mode == "observed":
            observed_probe = {
                "worker_show": {"result": {"state": "settled"}}, "worker_state": "settled",
                "task_list": {"rows": [{"id": "task_r6_911"}], "task": {"id": "task_r6_911", "status": "completed"}},
                "dispatch_show": {"result": {"dispatchId": dispatch_id}},
            }
        elif probe_mode == "dispatch_only":
            observed_probe = {
                "worker_show": {"result": {"state": "settled"}}, "worker_state": "settled",
                "task_list": {"rows": [], "task": None},
                "dispatch_show": {"result": {"dispatchId": dispatch_id}},
            }
        elif probe_mode == "task_only":
            observed_probe = {
                "worker_show": {"result": {"state": "settled"}}, "worker_state": "settled",
                "task_list": {"rows": [{"id": "task_r6_911"}], "task": {"id": "task_r6_911", "status": "completed"}},
                "dispatch_show": None,
            }
        else:
            observed_probe = {"worker_show": None, "worker_state": None,
                              "task_list": {"rows": [], "task": None}, "dispatch_show": None}
        mod._probe_worker = lambda *a, **k: observed_probe
        cav = ["complete", "--work-order-file", str(order_path), "--max-wait", "2", "--poll-interval", "0.005"]
        if deliverable_mode == "other":
            cav += ["--deliverable", str(root / "mvp" / "work" / "OTHER.md")]
        elif deliverable_override_abs:
            cav += ["--deliverable", deliverable_override_abs]
        cav += extra_complete or []
        before_complete = len(journal_state(root)["rows"])
        rc_c, out_c, parsed_c, msg_c = run_cli(mod, cav)
        rows = journal_state(root)["rows"]
        jro = open_journal(root / "state" / "journal.sqlite", writer=False)
        try:
            open_after = mvp_mod.open_mvp_work_orders(jro)
            proj = mvp_mod.board_projection(jro)
        finally:
            jro.close()
        info = {
            "root": root, "order_path": order_path, "mod": mod, "calls": calls,
            "rc_dispatch": rc_d, "dispatch_id": dispatch_id,
            "rc_complete": rc_c, "complete_stdout": parsed_c, "complete_exit_msg": msg_c,
            "rows_before_complete": before_complete, "rows": rows,
            "new_events": [r["event_type"] for r in rows[before_complete:]],
            "new_payloads": [(r["event_type"], pj(r)) for r in rows[before_complete:]],
            "open_after": open_after,
            "card": (proj["cards"].get(card) or {}),
            "deliverable_path": root / "mvp" / "work" / "MVP-001-DELIVERABLE.md",
        }
        return root, mod, info

    # unrecovered drop -> hold
    _, _, info = dispatch_then_complete("complete_dropped", probe_mode="none")
    payloads = info["new_payloads"]
    sched = [p for t, p in payloads if t == "MVP_SCHEDULE_UPDATED"]
    board_updates = [(p.get("card_status"), p.get("reason_code")) for t, p in payloads if t == "MVP_BOARD_CARD_UPDATED"]
    reply = [p for t, p in payloads if t == "MVP_REPLY_RECEIVED"]
    add(
        "R6-C20", "mvp_reconcile_close", "CLI complete with unrecovered drop holds card BLOCKED: no CLOSE_CARD, no DONE, no seat release",
        "R5-F-03", "fake probe returns no task and no dispatch-show; deliverable present",
        "rc=2 code MVP_RECONCILE_UNRECOVERED_HOLD; board BLOCKED reason MVP_RECONCILE_UNRECOVERED_HOLD; no MVP_SCHEDULE_UPDATED/MVP_RECONCILED; open still [WO]; card not DONE",
        True,
        {"rc": info["rc_complete"], "code": (info["complete_stdout"] or {}).get("code"),
         "new_events": info["new_events"], "schedule_events": len(sched),
         "reconcile_events": info["new_events"].count("MVP_RECONCILED"),
         "board_updates": board_updates,
         "card_status": info["card"].get("card_status"), "card_schedule": info["card"].get("schedule_action"),
         "open_after": info["open_after"], "reply_status": (reply[0].get("reply_status") if reply else None),
         "reply_has_owner_prov": (bool(reply) and reply[0].get("owner_approved") is True and bool(reply[0].get("owner_approved_at")))},
        rejected=not (
            info["rc_complete"] == 2
            and (info["complete_stdout"] or {}).get("code") == "MVP_RECONCILE_UNRECOVERED_HOLD"
            and len(sched) == 0 and info["new_events"].count("MVP_RECONCILED") == 0
            and ("BLOCKED", "MVP_RECONCILE_UNRECOVERED_HOLD") in board_updates
            and info["card"].get("card_status") == "BLOCKED"
            and info["card"].get("card_status") != "DONE"
            and info["open_after"] == ["WO-MVP-R6-911"]
        ),
    )
    # second order after held complete must be rejected without Orca
    root = info["root"]
    mod = info["mod"]
    ts2 = utc_now_iso(-20)
    wo2, c2, a2 = "WO-MVP-R6-912", "CARD-MVP-912", "OWNER-APPROVAL-2026-12-29-R6-912"
    j = open_journal(root / "state" / "journal.sqlite")
    try:
        seed_approval(j, wo=wo2, card=c2, spec_hash=SPEC_DEFAULT, approval_id=a2, approved_at=ts2)
    finally:
        j.close()
    p2 = write_order(root, make_order(wo=wo2, card=c2, approval_id=a2, approved_at=ts2, spec_hash=SPEC_DEFAULT))
    calls2 = []
    mod._run_orca = lambda args, timeout=300: (calls2.append(list(args)) or FakeProc(
        0, json.dumps({"ok": True, "result": {"dispatchId": "ctx_r6_912", "taskId": "t", "runId": "r"}}), ""))
    rc2, out2, parsed2, _ = run_cli(mod, [
        "dispatch", "--work-order-file", str(p2), "--seat-spec-file", "mvp/seat-specs/MVP-001-SEAT-SPEC.md"])
    add(
        "R6-C21", "mvp_reconcile_close", "after unrecovered-drop hold a second MVP work order is rejected and Orca is not called",
        "R5-F-03", "CLI dispatch WO-2 after held complete",
        "rc=2 code MVP_ONE_AT_A_TIME_ACTIVE_WORK_ORDER; no new Orca call",
        True,
        {"rc": rc2, "code": (parsed2 or {}).get("code"), "orca_calls": len(calls2)},
        rejected=not (rc2 == 2 and (parsed2 or {}).get("code") == "MVP_ONE_AT_A_TIME_ACTIVE_WORK_ORDER"
                      and len(calls2) == 0),
    )

    # recovered drop (dispatch_show only) -> allowed to schedule
    _, _, info_rec = dispatch_then_complete("complete_recovered_dispatch_only", probe_mode="dispatch_only")
    add(
        "R6-C22", "mvp_reconcile_close", "recovered drop (dispatch-show present, task-list missing) may reconcile and schedule",
        "R5-F-03", "fake probe returns dispatch-show containing dispatch id, no task row",
        "rc=0; reconciliation recovered=true source DISPATCH_SHOW_RECOVERY_TASK_LIST_MISSING; CLOSE_CARD; card DONE",
        False,
        {"rc": info_rec["rc_complete"], "reconciliation": (info_rec["complete_stdout"] or {}).get("reconciliation"),
         "schedule_action": (info_rec["complete_stdout"] or {}).get("schedule_action"),
         "card_status": info_rec["card"].get("card_status"), "open_after": info_rec["open_after"]},
        rejected=not (info_rec["rc_complete"] == 0
                      and ((info_rec["complete_stdout"] or {}).get("reconciliation") or {}).get("recovered") is True
                      and ((info_rec["complete_stdout"] or {}).get("reconciliation") or {}).get("dropped") is True
                      and info_rec["card"].get("card_status") == "DONE"),
    )

    # task-list only (dispatch-show missing) -> dropped false -> allowed to schedule
    _, _, info_to = dispatch_then_complete("complete_task_only", probe_mode="task_only")
    add(
        "R6-C23", "mvp_reconcile_close", "task-list only observation reconciles (not dropped) and schedules CLOSE_CARD",
        "R5-F-03", "fake probe returns task row, no dispatch-show",
        "rc=0; dropped=false source TASK_LIST_ONLY_DISPATCH_SHOW_MISSING; CLOSE_CARD; card DONE",
        False,
        {"rc": info_to["rc_complete"], "reconciliation": (info_to["complete_stdout"] or {}).get("reconciliation"),
         "card_status": info_to["card"].get("card_status")},
        rejected=not (info_to["rc_complete"] == 0
                      and ((info_to["complete_stdout"] or {}).get("reconciliation") or {}).get("dropped") is False
                      and info_to["card"].get("card_status") == "DONE"),
    )

    # deliverable outside partition (R5-F-04)
    outside_dir = td / "outside_deliverable"
    outside_dir.mkdir(parents=True, exist_ok=True)
    outside_file = outside_dir / "secret-outside.txt"
    outside_file.write_bytes(b"outside secret bytes\n")
    _, _, info_out = dispatch_then_complete("complete_outside_deliverable", deliverable_mode="other",
                                            deliverable_override_abs=str(outside_file))
    add(
        "R6-C24", "mvp_deliverable_escape", "CLI complete rejects --deliverable outside segment2/mvp/work and writes nothing",
        "R5-F-04", "--deliverable <temp outside file>",
        "rc=2 code DELIVERABLE_OUTSIDE_MVP_PARTITION; no reply/schedule/DONE; card not DONE; journal unchanged",
        True,
        {"rc": info_out["rc_complete"], "code": (info_out["complete_stdout"] or {}).get("code"),
         "new_events": info_out["new_events"], "card_status": info_out["card"].get("card_status"),
         "rows_before": info_out["rows_before_complete"],
         "rows_after": len(info_out["rows"])},
        rejected=not (info_out["rc_complete"] == 2 and len(info_out["new_events"]) == 0
                      and info_out["card"].get("card_status") == "IN_PROGRESS"),
    )
    # in-partition but undeclared deliverable
    _, _, info_other = dispatch_then_complete("complete_undeclared_deliverable", deliverable_mode="other")
    add(
        "R6-C25", "mvp_deliverable_escape", "CLI complete rejects an in-partition file that is not a declared order path",
        "R5-F-04", "--deliverable segment2/mvp/work/OTHER.md (exists, inside partition, undeclared)",
        "rc=2 code DELIVERABLE_PATH_NOT_DECLARED; no journal events",
        True,
        {"rc": info_other["rc_complete"], "code": (info_other["complete_stdout"] or {}).get("code"),
         "new_events": info_other["new_events"], "card_status": info_other["card"].get("card_status")},
        rejected=not (info_other["rc_complete"] == 2
                      and (info_other["complete_stdout"] or {}).get("code") == "DELIVERABLE_PATH_NOT_DECLARED"
                      and len(info_other["new_events"]) == 0),
    )
    # declared deliverable, default arg
    _, _, info_ok = dispatch_then_complete("complete_declared", probe_mode="observed")
    new_payloads = info_ok["new_payloads"]
    reply_row = next((p for t, p in new_payloads if t == "MVP_REPLY_RECEIVED"), {})
    deliv_file = info_ok["deliverable_path"]
    true_digest = "sha256:" + sha256_file(deliv_file)
    double_digest = "sha256:" + sha256_text(sha256_file(deliv_file))
    prov_events = {}
    for et in ("MVP_REPLY_RECEIVED", "MVP_RECONCILED", "MVP_SCHEDULE_UPDATED", "MVP_UX_METRICS"):
        row = next((p for t, p in new_payloads if t == et), None)
        prov_events[et] = {k: (row or {}).get(k) for k in ("owner_approved", "owner_approved_at", "owner_approval_id")}
    add(
        "R6-C26", "mvp_deliverable", "CLI complete records logical path and single-hash sha256(file bytes) deliverable digest",
        "R5-F-04", "declared deliverable present; all probes observed",
        "rc=0; deliverable_paths=[segment2/mvp/work/MVP-001-DELIVERABLE.md]; deliverable_digest == sha256(file bytes) != double hash; CLOSE_CARD/DONE; owner provenance on reply/reconcile/schedule/UX",
        False,
        {"rc": info_ok["rc_complete"], "reply_status": reply_row.get("reply_status"),
         "deliverable_paths": reply_row.get("deliverable_paths"),
         "deliverable_digest": reply_row.get("deliverable_digest"),
         "true_file_digest": true_digest, "double_hash_value": double_digest,
         "digest_matches_true_bytes": reply_row.get("deliverable_digest") == true_digest,
         "digest_is_double_hash": reply_row.get("deliverable_digest") == double_digest,
         "schedule_action": (info_ok["complete_stdout"] or {}).get("schedule_action"),
         "card_status": info_ok["card"].get("card_status"),
         "open_after": info_ok["open_after"],
         "owner_provenance_by_event": prov_events,
         "new_events": info_ok["new_events"]},
        rejected=not (
            info_ok["rc_complete"] == 0
            and reply_row.get("deliverable_paths") == ["segment2/mvp/work/MVP-001-DELIVERABLE.md"]
            and reply_row.get("deliverable_digest") == true_digest
            and reply_row.get("deliverable_digest") != double_digest
            and (info_ok["complete_stdout"] or {}).get("schedule_action") == "CLOSE_CARD"
            and info_ok["card"].get("card_status") == "DONE"
            and info_ok["open_after"] == []
            and all(v.get("owner_approved") is True and v.get("owner_approved_at") and v.get("owner_approval_id")
                    for v in prov_events.values())
        ),
    )
    # explicit logical --deliverable argument accepted and recorded logical
    _, _, info_log = dispatch_then_complete(
        "complete_logical_arg", probe_mode="observed",
        extra_complete=["--deliverable", "segment2/mvp/work/MVP-001-DELIVERABLE.md"])
    reply_log = next((p for t, p in info_log["new_payloads"] if t == "MVP_REPLY_RECEIVED"), {})
    add(
        "R6-C27", "mvp_deliverable", "CLI complete accepts logical --deliverable segment2/mvp/work/<file> and records logical path",
        "R5-F-04", "--deliverable segment2/mvp/work/MVP-001-DELIVERABLE.md",
        "rc=0; recorded deliverable_paths logical segment2/mvp/work/...; digest matches file bytes; DONE",
        False,
        {"rc": info_log["rc_complete"], "deliverable_paths": reply_log.get("deliverable_paths"),
         "digest_matches": reply_log.get("deliverable_digest") == true_digest,
         "card_status": info_log["card"].get("card_status")},
        rejected=not (info_log["rc_complete"] == 0
                      and reply_log.get("deliverable_paths") == ["segment2/mvp/work/MVP-001-DELIVERABLE.md"]
                      and reply_log.get("deliverable_digest") == true_digest
                      and info_log["card"].get("card_status") == "DONE"),
    )
    # missing deliverable -> NEEDS_FIX not COMPLETED/DONE
    _, _, info_missing = dispatch_then_complete("complete_missing_deliverable", probe_mode="observed",
                                                deliverable_mode="missing")
    reply_missing = next((p for t, p in info_missing["new_payloads"] if t == "MVP_REPLY_RECEIVED"), {})
    add(
        "R6-C28", "mvp_deliverable", "CLI complete with missing declared deliverable fails closed (no COMPLETED/DONE)",
        "baseline", "declared deliverable absent, probes observed",
        "rc=2 code DELIVERABLE_MISSING; no reply/schedule/DONE events; card not DONE (fail-closed refusal)",
        True,
        {"rc": info_missing["rc_complete"], "code": (info_missing["complete_stdout"] or {}).get("code"),
         "new_events": info_missing["new_events"], "card_status": info_missing["card"].get("card_status"),
         "reply_status": reply_missing.get("reply_status")},
        rejected=not (info_missing["rc_complete"] == 2
                      and (info_missing["complete_stdout"] or {}).get("code") == "DELIVERABLE_MISSING"
                      and len(info_missing["new_events"]) == 0
                      and info_missing["card"].get("card_status") == "IN_PROGRESS"),
    )
    # complete without dispatch id
    root = prep_root(td, sandbox, "complete_no_dispatch")
    ts = utc_now_iso(-30)
    wo, card, aid = "WO-MVP-R6-913", "CARD-MVP-913", "OWNER-APPROVAL-2026-12-29-R6-913"
    seed_case_journal(root, enable=True, approvals=[dict(
        wo=wo, card=card, spec_hash=SPEC_DEFAULT, approval_id=aid, approved_at=ts)])
    p = write_order(root, make_order(wo=wo, card=card, approval_id=aid, approved_at=ts, spec_hash=SPEC_DEFAULT))
    mod = load_courier(root)
    mod._probe_worker = lambda *a, **k: {"task_list": {"rows": [], "task": None}, "dispatch_show": None}
    rc, out, parsed, _ = run_cli(mod, ["complete", "--work-order-file", str(p), "--max-wait", "0"])
    add(
        "R6-C29", "mvp_reconcile_close", "CLI complete without a recorded/argued dispatch id refuses before any journal write",
        "baseline", "complete on an order never dispatched, no --dispatch-id",
        "rc=2 code MVP_DISPATCH_ID_REQUIRED; no journal events",
        True,
        {"rc": rc, "code": (parsed or {}).get("code")},
        rejected=not (rc == 2 and (parsed or {}).get("code") == "MVP_DISPATCH_ID_REQUIRED"),
    )


# --------------------------------------------------------------------------- main
def main() -> int:
    global REAL_ROOT
    if len(sys.argv) < 3:
        print("usage: probe_adversarial_round6.py <segment2_root> <out.json>", file=sys.stderr)
        return 2
    REAL_ROOT = Path(sys.argv[1]).resolve()
    out_path = Path(sys.argv[2])
    started = time.time()
    before = tree_snapshot(REAL_ROOT)
    with tempfile.TemporaryDirectory(prefix="aes_r6_probe_") as tds:
        td = Path(tds)
        sandbox = td / "sandbox"
        sandbox.mkdir()
        build_sandbox(sandbox)
        # import code under test from the sandbox copy (never from the reviewed src tree)
        sys.path.insert(0, str(sandbox / "tools"))
        sys.path.insert(0, str(sandbox / "src"))
        from courier2 import mvp as mvp_mod  # noqa: F401
        from courier2.journal import Journal  # noqa: F401
        import run_mvp_full_chain  # type: ignore  # noqa: F401
        mods = {"run_mvp_full_chain": run_mvp_full_chain}
        static_and_live_cases(td)
        code_cases(td, sandbox, mods)
        cli_cases(td, sandbox)
    after = tree_snapshot(REAL_ROOT)
    unchanged = before == after

    met = sum(1 for c in CASES if c["expectation_met"])
    unmet = [c for c in CASES if not c["expectation_met"]]
    rejected = sum(1 for c in CASES if c["rejected"])
    summary = {
        "case_count": len(CASES),
        "cases_expectation_met": met,
        "cases_expectation_unmet": len(unmet),
        "unmet_case_ids": [c["id"] for c in unmet],
        "cases_rejected": rejected,
        "categories_covered": sorted({c["category"] for c in CASES}),
        "tree_unchanged_by_probe": unchanged,
        "duration_seconds": round(time.time() - started, 2),
    }
    doc = {
        "schema": "TRACK1-S2-SECOND-SEAT-ROUND6-PROBE-RUN/1",
        "review_round": 6,
        "reviewer_id": "second-seat-fresh-context-round6",
        "reviewer_mode": "FRESH_CONTEXT_READ_ONLY_SAME_MODEL_BOUNDED",
        "maker_checker_separate": True,
        "same_model_bounded": True,
        "claim_ceiling": "TEST_ENV_ONLY",
        "host_authenticity_verified": False,
        "generated_at_utc": utc_now_iso(),
        "probe_script_ref": "second-seat/review-round6/probe_adversarial_round6.py",
        "tree_snapshot_before": {"file_count": len(before), "digest": tree_digest(before)},
        "tree_snapshot_after": {"file_count": len(after), "digest": tree_digest(after)},
        "tree_unchanged": unchanged,
        "changed_paths": sorted({e["path"] for e in before} ^ {e["path"] for e in after}) if not unchanged else [],
        "summary": summary,
        "cases": CASES,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(doc, ensure_ascii=False, indent=1, sort_keys=True, default=str) + "\n",
                        encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, sort_keys=True))
    return 0 if unchanged else 1


if __name__ == "__main__":
    raise SystemExit(main())
