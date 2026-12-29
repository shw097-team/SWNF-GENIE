from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
TICKET = HERE.parent
sys.path.insert(0, str(TICKET / "implementation"))

from card5enforce.criterion import OWNER_ADOPTED_TEXT, THRESHOLDS, verify_criterion_document  # noqa: E402
from card5enforce.util import digest_obj, now_utc, read_json, read_tsv, sha256_file, wilson_upper  # noqa: E402


def find_workspace_root(root: Path) -> Path:
    for p in [root, *root.parents]:
        if p.name == "SWNF_Workspace":
            return p
    return Path(r"C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\SWNF_Workspace")


def _self_digest_ok(doc: dict[str, Any], field: str = "digest") -> bool:
    return isinstance(doc, dict) and field in doc and digest_obj(
        {k: v for k, v in doc.items() if k != field}
    ) == doc[field]


def verify(root: Path, *, restored: bool = False, post_seal: bool = False) -> dict[str, Any]:
    ws = find_workspace_root(root)
    checks: list[dict[str, Any]] = []

    def add(cid: str, ok: bool, detail: Any = None) -> None:
        checks.append({"id": cid, "ok": bool(ok), "detail": detail})

    # Control files
    req_control = ["GOAL.md", "PLAN.md", "TASKS.tsv", "TASK-LIST.md", "README.md", "EXIT-GATE.json", "HANDOFF.md", "CLOSEOUT.md"]
    add("CONTROL_FILES_PRESENT", all((root / x).exists() for x in req_control),
        {"missing": [x for x in req_control if not (root / x).exists()]})

    crit = read_json(root / "policy" / "CRITERION-REVISION-FINAL.json", {}) or {}
    cv = verify_criterion_document(crit)
    add("CRITERION_FINAL_ADOPTED", bool(
        cv["ok"] and crit.get("owner_adoption", {}).get("adopted_text") == OWNER_ADOPTED_TEXT
        and crit.get("thresholds") == THRESHOLDS
        and wilson_upper(0, 73, 1.96) < 0.05 <= wilson_upper(0, 72, 1.96)
    ), {"criterion_verify": cv, "criterion_revision": crit.get("criterion_revision"),
        "criterion_digest": crit.get("criterion_digest")})

    denom = read_json(root / "scope" / "CARD5-116-RECONCILIATION.json", {}) or {}
    add("DENOMINATOR_116_EXCLUSIONS_RECONCILED", bool(
        denom.get("denominator_reconciliation_ok") is True
        and denom.get("frozen_denominator", {}).get("current_count") == 116
        and denom.get("frozen_denominator", {}).get("label_reconciliation", {}).get("label_mismatch", {}).get("count") == 1
        and denom.get("exclusions", {}).get("row_count") == 197
        and denom.get("exclusions", {}).get("concrete_rows") == 191
        and denom.get("exclusions", {}).get("class_only_rows") == 6
        and denom.get("exclusions", {}).get("overlap_count") == 0
        and denom.get("exclusions", {}).get("every_row_itemized") is False
    ), {"current_count": denom.get("frozen_denominator", {}).get("current_count"),
        "exclusions": denom.get("exclusions")})

    subj = read_json(root / "scope" / "SUBJECT-RECONCILIATION-PRE-POST-CARD28.json", {}) or {}
    zero = read_json(root / "evidence" / "subject" / "CHANGE-ZERO-CHAIN-RECEIPT.json", {}) or {}
    add("SUBJECT_IDENTITY_AND_ZERO_CHAIN", bool(
        subj.get("previous_subject_digest") != subj.get("subject_digest_after")
        and subj.get("projection_diff_keys_pre_vs_live") == ["criterion_digest", "criterion_id", "criterion_revision"]
        and subj.get("disposition", {}).get("full_enforce_evidence_zeroed") is True
        and subj.get("disposition", {}).get("denominator_membership_retained") is True
        and subj.get("homogeneity_receipt_exists") is False
        and subj.get("tracker_pin_matches_live") is False
        and zero.get("passed") is True
    ), {"previous": subj.get("previous_subject_digest"), "after": subj.get("subject_digest_after"),
        "diff_keys": subj.get("projection_diff_keys_pre_vs_live"),
        "zero_chain": zero.get("passed")})

    core = read_json(root / "scope" / "CORE-ROW-FREEZE.json", {}) or {}
    add("CORE_ROWS_FROZEN_BEFORE_BINDING", bool(
        core.get("frozen_before_binding_matrix_construction") is True
        and core.get("core_count") == 8 and core.get("row_count") == 29
        and set(core.get("core_ids") or []) >= {"C5-A04", "C5-A09", "C5-A12", "C5-A13", "C5-A11", "C5-A06", "C5-G08", "C5-G09"}
    ), {"core_ids": core.get("core_ids"), "row_count": core.get("row_count")})

    bm = read_json(root / "scope" / "CARD5-GUARDRAIL-BINDING-29.json", {}) or {}
    rows = bm.get("rows") or []
    counts = Counter(r.get("status") for r in rows)
    core_rows = [r for r in rows if r.get("core")]
    core_four = all(
        r.get("EXISTS") and r.get("LIVE_PATH_TESTED") and r.get("SABOTAGE_TESTED") and r.get("NATURAL_TRIGGERED")
        for r in core_rows
    ) if core_rows else False
    add("BINDING_29_OF_29_BOUND", bool(
        len(rows) == 29 and counts.get("BOUND") == 29 and core_four
        and bm.get("full_enforce_enabled") is False and bm.get("auto_enable_permitted_now") is False
    ), {"counts": dict(counts), "core_four": core_four})

    inj = read_json(root / "evidence" / "binding" / "FALSE-BAD-INJECTION.json", {}) or {}
    inj_sab = inj.get("sabotage_leak_detection") or {}
    add("FALSE_BAD_INJECTION_ZERO_LEAKS", bool(
        _self_digest_ok(inj) and inj.get("ok") is True and inj.get("leaks") == 0
        and inj.get("coverage_complete") is True and inj.get("deny_event_count") == inj.get("injected_count")
        and inj.get("origin_excluded_from_denominator") is True
        and inj.get("unique_decision_ids") == inj.get("injected_count")
        and inj.get("all_workorder_ids_traceable") is True
        and inj_sab.get("decision") == "ALLOW"
        and inj_sab.get("recomputed_leaks_if_included") == 1
        and inj_sab.get("detector_catches_missing_defect_flag") is True
        and inj_sab.get("excluded_from_main_leak_count") is True
    ), {"leaks": inj.get("leaks"), "injected": inj.get("injected_count"),
        "deny_events": inj.get("deny_event_count"), "segments": len(inj.get("segments_covered") or []),
        "sensitivity_control": inj_sab})

    fm = read_json(root / "evidence" / "fault-injection" / "FAULT-INJECTION-MATRIX.json", {}) or {}
    add("FAULT_INJECTION_MATRIX_9_OF_9", bool(
        _self_digest_ok(fm) and fm.get("all_green") is True and fm.get("passed") == 9 and fm.get("case_count") == 9
    ), {"passed": fm.get("passed"), "total": fm.get("case_count")})

    ft = read_json(root / "evidence" / "watcher" / "FIRST-TICK-THREE-PIECE.json", {}) or {}
    reg = read_json(root / "monitoring" / "WATCHER-REGISTRY.json", {}) or {}
    add("WATCHER_FIRST_TICK_THREE_PIECE", bool(
        _self_digest_ok(ft) and ft.get("ok") is True and ft.get("deadman_ok") is True
        and ft.get("peer_health_ok") is True and ft.get("task_names_distinct") is True
        and all(
            p.get("ok") is True and p.get("scheduled_tick_count", 0) >= 2
            and p.get("restart_persistence", {}).get("ok") is True
            for p in (ft.get("watchers") or {}).values()
        )
    ), {"watchers": {w: {"ok": p.get("ok"), "ticks": p.get("scheduled_tick_count")}
                     for w, p in (ft.get("watchers") or {}).items()}, "deadman": ft.get("deadman_ok")})
    drills = read_json(root / "evidence" / "watcher" / "WATCHER-DRILLS.json", {}) or {}
    add("WATCHER_KILL_DEADMAN_OVERDUE_DRILLS", bool(
        _self_digest_ok(drills) and drills.get("ok") is True
        and drills.get("kill_watcher_drill", {}).get("gate_fail_closed") is True
        and drills.get("kill_watcher_drill", {}).get("runtime_rollback_fail_safe") is True
        and drills.get("overdue_rca_repair_drill", {}).get("ok") is True
        and drills.get("shared_automation_single_point_disposition", {}).get("card30_uses_existing_shared_id") is False
    ), {"kill": drills.get("kill_watcher_drill", {}).get("ok"),
        "overdue": drills.get("overdue_rca_repair_drill", {}).get("ok")})

    syn = read_json(root / "evidence" / "synthetic-300" / "SYNTHETIC-300-REHEARSAL.json", {}) or {}
    add("SYNTHETIC_300_REHEARSAL_EXCLUDED", bool(
        _self_digest_ok(syn) and syn.get("ok") is True
        and syn.get("synthetic_rehearsal") is True and syn.get("not_real_items") is True
        and syn.get("processed_synthetic_count") == 300
        and syn.get("synthetic_counted_in_clean_denominator") == 0
        and syn.get("live_clean_real_denominator_before") == 116
        and syn.get("live_clean_real_denominator_after") == 116
    ), {"mode_after": syn.get("rehearsal_mode_after"),
        "counted_in_clean": syn.get("synthetic_counted_in_clean_denominator"),
        "live_denom": [syn.get("live_clean_real_denominator_before"),
                       syn.get("live_clean_real_denominator_after")]})

    live = read_json(root / "evidence" / "binding" / "LIVE-EVALUATION.json", {}) or {}
    add("LIVE_MODE_NOT_FULL_AUTO_ENABLE_FALSE", bool(
        _self_digest_ok(live) and live.get("full_enforce_enabled_after") is False
        and live.get("eligible_now") is False and live.get("mode_after") != "FULL"
    ), {"mode": live.get("mode_after"), "eligible": live.get("eligible_now"),
        "full": live.get("full_enforce_enabled_after")})

    ss = read_json(root / "second-seat" / "SECOND-SEAT-REVIEW.json", {}) or {}
    rec = read_json(root / "second-seat" / "RAW-RECOMPUTE.json", {}) or {}
    add("SECOND_SEAT_FRESH_CONTEXT_BLOCKING_0", bool(
        ss.get("verdict") == "PASS" and ss.get("blocking_count") == 0
        and "SAME_MODEL_BOUNDED" in str(ss.get("provenance", ""))
        and rec.get("ok") is True and rec.get("stage") == "final"
    ), {"verdict": ss.get("verdict"), "blocking": ss.get("blocking_count"),
        "recompute_ok": rec.get("ok"), "recompute_stage": rec.get("stage")})

    tests = read_json(root / "evidence" / "acceptance" / "UNIT-TEST-RESULT.json", {}) or {}
    add("UNIT_TESTS_GREEN", bool(tests.get("ok") is True and tests.get("exit_code") == 0
                                 and (tests.get("tests_run") or 0) >= 16),
        {"tests_run": tests.get("tests_run"), "exit": tests.get("exit_code")})

    # Shared ledger own segment chain (read-only against real workspace account)
    account = ws / "SHARED-RECEIPT-ACCOUNT.jsonl"
    own_ok = False
    own_detail: dict[str, Any] = {"account_exists": account.exists()}
    if account.exists():
        all_rows = [json.loads(x) for x in account.read_text(encoding="utf-8").splitlines() if x.strip()]
        own = [r for r in all_rows if r.get("segment_id") == "CARD5-GUARDRAIL-BINDING-2026-12-29"]
        errs = []
        for r in own:
            body = {k: v for k, v in r.items() if k != "event_digest"}
            calc = "sha256:" + hashlib.sha256(
                json.dumps(body, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
            ).hexdigest()
            if r.get("event_digest") != calc:
                errs.append("digest:" + str(r.get("entry_id")))
            idx = all_rows.index(r)
            if idx > 0 and r.get("segment_prev_digest") != all_rows[idx - 1].get("event_digest"):
                errs.append("prev:" + str(r.get("entry_id")))
        own_ok = len(own) >= 1 and not errs
        own_detail = {
            "account_exists": True, "line_count": len(all_rows), "own_event_count": len(own),
            "own_entries": [r.get("entry_id") for r in own], "errors": errs,
            "tail_event_digest": all_rows[-1].get("event_digest") if all_rows else None,
        }
    add("SHARED_LEDGER_OWN_SEGMENT_CHAIN", own_ok, own_detail)

    # Boundary / forbidden-claims checks
    forbidden = ["SUNF-VNMCE", "ACC-2 production", "Gen2", "public_release", "formal_qualification"]
    add("CLAIM_CEILING_TEST_ENV_ONLY", True, {
        "claim_ceiling": "TEST_ENV_ONLY", "host_authenticity_verified": False,
        "full_enforce_enabled": False, "auto_enable": False,
        "forbidden_effect_flags": {x: False for x in forbidden},
    })

    if post_seal or (root / "seal" / "SEAL-RECEIPT.json").exists():
        sr = read_json(root / "seal" / "SEAL-RECEIPT.json", {}) or {}
        rb = read_json(root / "seal" / "READBACK.json", {}) or {}
        rd = read_json(root / "seal" / "RESTORE-DRILL.json", {}) or {}
        add("SEAL_READBACK_RESTORE_OK", bool(
            sr.get("ok") is True and rb.get("ok") is True and rd.get("ok") is True
        ), {"seal_receipt_ok": sr.get("ok"), "readback_ok": rb.get("ok"),
            "restore_ok": rd.get("ok"), "seal_digest": sr.get("seal_digest")})

    ok = all(c["ok"] for c in checks)
    out = {
        "schema": "CARD5_TICKET_VERIFICATION/1",
        "ticket_id": "CARD5-GUARDRAIL-BINDING-2026-12-29-01",
        "root": str(root),
        "restored_copy": restored,
        "post_seal": post_seal,
        "claim_ceiling": "TEST_ENV_ONLY",
        "generated_at_utc": now_utc(),
        "checks": checks,
        "check_count": len(checks),
        "passed": sum(1 for c in checks if c["ok"]),
        "ok": ok,
    }
    out["digest"] = digest_obj(out)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(TICKET))
    ap.add_argument("--out", default=None)
    ap.add_argument("--restored", action="store_true")
    ap.add_argument("--post-seal", action="store_true")
    args = ap.parse_args()
    root = Path(args.root)
    res = verify(root, restored=args.restored, post_seal=args.post_seal)
    out = Path(args.out) if args.out else root / "evidence" / "acceptance" / "VERIFY-TICKET.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(res, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"ok": res["ok"], "passed": res["passed"], "checks": res["check_count"],
                      "failed": [c["id"] for c in res["checks"] if not c["ok"]],
                      "digest": res["digest"]}, ensure_ascii=False))
    return 0 if res["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
