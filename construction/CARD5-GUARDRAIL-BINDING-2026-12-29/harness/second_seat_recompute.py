from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
WS = ROOT.parent
sys.path.insert(0, str(ROOT / "implementation"))

from card5enforce.criterion import OWNER_ADOPTED_TEXT, THRESHOLDS, verify_criterion_document  # noqa: E402
from card5enforce.guardrails import CORE_IDS  # noqa: E402
from card5enforce.subject import (  # noqa: E402
    DENOM_TSV,
    EXCLUSIONS_TSV,
    LIVE_TRACKER,
    SEALED_TRACKER,
    member_set_digest,
    evidence_hash_map_digest,
)
from card5enforce.util import (  # noqa: E402
    digest_obj,
    now_utc,
    parse_dt,
    read_json,
    read_jsonl,
    read_tsv,
    sha256_file,
    wilson_upper,
    write_json,
)


def _self_digest_ok(doc: dict[str, Any], field: str = "digest") -> bool:
    if not isinstance(doc, dict) or field not in doc:
        return False
    return digest_obj({k: v for k, v in doc.items() if k != field}) == doc[field]


def _subject_digest(subject: dict[str, Any]) -> str:
    """Deterministic digest of review-subject content.

    `generated_at_utc` is volatile metadata and is excluded so that
    --prepare-final-subject and --final recompute the same digest whenever
    every file hash and external pin is unchanged.
    """
    return digest_obj({
        k: v for k, v in subject.items()
        if k not in ("subject_digest", "generated_at_utc")
    })


def _subject_self_digest_ok(subject: dict[str, Any]) -> bool:
    declared = subject.get("subject_digest") if isinstance(subject, dict) else None
    if not declared:
        return False
    if _subject_digest(subject) == declared:
        return True
    # Legacy pre-final subjects hashed generated_at_utc into subject_digest.
    return digest_obj({k: v for k, v in subject.items() if k != "subject_digest"}) == declared


def _check(cid: str, ok: bool, detail: Any) -> dict[str, Any]:
    return {"id": cid, "ok": bool(ok), "detail": detail}


def recompute(final: bool) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []
    # 1. Criterion document and Wilson math
    crit = read_json(ROOT / "policy" / "CRITERION-REVISION-FINAL.json", {}) or {}
    cv = verify_criterion_document(crit)
    n72 = wilson_upper(0, 72, 1.96)
    n73 = wilson_upper(0, 73, 1.96)
    n116 = wilson_upper(0, 116, 1.96)
    checks.append(_check("CRITERION_DIGEST_AND_OWNER_TEXT", bool(
        cv["ok"]
        and crit.get("owner_adoption", {}).get("adopted_text") == OWNER_ADOPTED_TEXT
        and crit.get("thresholds") == THRESHOLDS
        and n73 < 0.05 <= n72
        and crit.get("wilson_formula", {}).get("n_zero_false_block_min_for_upper_lt_5pct") == 73
    ), {"criterion_verify": cv, "n72": n72, "n73": n73, "n116": n116}))

    # 2. 116 denominator / exclusions recomputation from raw rows
    tsv_rows = read_tsv(DENOM_TSV)
    tracker = read_json(LIVE_TRACKER, {}) or {}
    sealed = read_json(SEALED_TRACKER, {}) or {}
    excl = read_tsv(EXCLUSIONS_TSV)
    items_tsv = sorted((str(r.get("item_id")), str(r.get("evidence_sha256"))) for r in tsv_rows)
    items_live = sorted((str(x.get("item_id")), str(x.get("evidence_sha256"))) for x in tracker.get("seen_items", []))
    items_sealed = sorted((str(x.get("item_id")), str(x.get("evidence_sha256"))) for x in sealed.get("seen_items", []))
    concrete = [x for x in excl if str(x.get("itemized", "")).lower() == "true"
                and not str(x.get("exclusion_id", "")).startswith("CLASS_ONLY")]
    class_only = [x for x in excl if x not in concrete]
    excl_ids = {str(x.get("exclusion_id")) for x in excl if x.get("exclusion_id")}
    frozen_ids = {a for a, _ in items_tsv}
    overlap = sorted(excl_ids & frozen_ids)
    kind_counts = Counter(str(r.get("kind")) for r in tsv_rows)
    checks.append(_check("DENOMINATOR_116_AND_EXCLUSIONS", bool(
        len(tsv_rows) == 116
        and len({a for a, _ in items_tsv}) == 116
        and items_tsv == items_live == items_sealed
        and kind_counts == {"TRACK2_SUPPLY_V3_REAL": 115, "REAL_WORK_ORDER": 1}
        and len(excl) == 197 and len(concrete) == 191 and len(class_only) == 6
        and len(overlap) == 0
        and all(x.get("exclusion_id") and x.get("reason") for x in concrete)
        and all(x.get("class") and x.get("reason") for x in class_only)
    ), {
        "rows": len(tsv_rows), "unique_ids": len({a for a, _ in items_tsv}),
        "kind_counts": dict(kind_counts),
        "membership_equal_tsv_live_sealed": items_tsv == items_live == items_sealed,
        "member_set_digest": member_set_digest(items_tsv),
        "evidence_map_digest": evidence_hash_map_digest(items_tsv),
        "exclusions_rows": len(excl), "concrete": len(concrete), "class_only": len(class_only),
        "overlap": overlap,
    }))

    # 3. Subject reconciliation
    subj = read_json(ROOT / "scope" / "SUBJECT-RECONCILIATION-PRE-POST-CARD28.json", {}) or {}
    checks.append(_check("SUBJECT_BEFORE_AFTER_CARD28", bool(
        subj.get("previous_subject_digest")
        and subj.get("subject_digest_after")
        and subj.get("previous_subject_digest") != subj.get("subject_digest_after")
        and subj.get("projection_diff_keys_pre_vs_live") == ["criterion_digest", "criterion_id", "criterion_revision"]
        and subj.get("disposition", {}).get("full_enforce_evidence_zeroed") is True
        and subj.get("disposition", {}).get("denominator_membership_retained") is True
        and subj.get("tracker_pin_matches_live") is False
        and subj.get("homogeneity_receipt_exists") is False
        and subj.get("requested_current_status_exists") is False
    ), {
        "previous_subject_digest": subj.get("previous_subject_digest"),
        "subject_digest_after": subj.get("subject_digest_after"),
        "diff_keys": subj.get("projection_diff_keys_pre_vs_live"),
        "disposition": subj.get("disposition"),
    }))
    zero_chain = read_json(ROOT / "evidence" / "subject" / "CHANGE-ZERO-CHAIN-RECEIPT.json", {}) or {}
    checks.append(_check("CHANGE_ZERO_CHAIN", bool(zero_chain.get("passed") and zero_chain.get("assertions", {}).get("mode_shadow")), {
        "passed": zero_chain.get("passed"), "assertions": zero_chain.get("assertions"),
    }))

    # 4. Fake-bad injection recomputation
    inj = read_json(ROOT / "evidence" / "binding" / "FALSE-BAD-INJECTION.json", {}) or {}
    prereg = read_json(ROOT / "evidence" / "binding" / "FALSE-BAD-INJECTION-PREREGISTERED.json", {}) or {}
    decisions = inj.get("decisions") or []
    leaks = sum(1 for d in decisions if d.get("decision") != "DENY")
    covered = sorted({d.get("segment_key") for d in decisions})
    expected_segments = sorted(set(prereg.get("segment_keys") or []))
    origin_all_excluded = all(
        d.get("counts_in_clean_denominator") is False
        and d.get("origin_excluded_from_clean_denominator") is True
        for d in decisions
    )
    unique_decision_ids = len({d.get("decision_id") for d in decisions})
    all_workorder_ids = all(bool(d.get("workorder_id")) for d in decisions)
    sabotage_ctl = inj.get("sabotage_leak_detection") or {}
    checks.append(_check("FALSE_BAD_INJECTION_RAW_RECOMPUTE", bool(
        _self_digest_ok(inj) and _self_digest_ok(prereg)
        and len(prereg.get("items") or []) == len(decisions) == 14
        and leaks == 0 and inj.get("leaks") == 0
        and covered == expected_segments
        and origin_all_excluded
        and unique_decision_ids == len(decisions)
        and all_workorder_ids
        and sabotage_ctl.get("decision") == "ALLOW"
        and sabotage_ctl.get("recomputed_leaks_if_included") == 1
        and sabotage_ctl.get("detector_catches_missing_defect_flag") is True
        and sabotage_ctl.get("excluded_from_main_leak_count") is True
    ), {
        "prereg_items": len(prereg.get("items") or []), "decisions": len(decisions),
        "recomputed_leaks": leaks, "segments": covered, "origin_all_excluded": origin_all_excluded,
        "unique_decision_ids": unique_decision_ids,
        "all_workorder_ids": all_workorder_ids,
        "sabotage_sensitivity_control": sabotage_ctl,
    }))

    # 5. Synthetic 300 recomputation
    synman = read_json(ROOT / "evidence" / "synthetic-300" / "SYNTHETIC-300-MANIFEST.json", {}) or {}
    syn = read_json(ROOT / "evidence" / "synthetic-300" / "SYNTHETIC-300-REHEARSAL.json", {}) or {}
    mitems = synman.get("items") or []
    checks.append(_check("SYNTHETIC_300_ORIGIN_EXCLUSION", bool(
        _self_digest_ok(synman) and _self_digest_ok(syn)
        and len(mitems) == 300
        and all(x.get("origin") == "SYNTHETIC" and x.get("not_real_item") is True for x in mitems)
        and synman.get("counts_in_clean_denominator_allowed") is False
        and syn.get("processed_synthetic_count") == 300
        and syn.get("synthetic_counted_in_clean_denominator") == 0
        and syn.get("live_clean_real_denominator_before") == 116
        and syn.get("live_clean_real_denominator_after") == 116
        and syn.get("rehearsal_mode_after") == "FULL"
        and syn.get("not_real_items") is True
        and syn.get("unique_decision_ids") == 300
        and syn.get("unique_workorder_ids") == 300
        and syn.get("first_item_reconciliation_ok") is True
    ), {
        "manifest_items": len(mitems),
        "synthetic_counted_in_clean": syn.get("synthetic_counted_in_clean_denominator"),
        "live_denom_before": syn.get("live_clean_real_denominator_before"),
        "live_denom_after": syn.get("live_clean_real_denominator_after"),
        "mode_after": syn.get("rehearsal_mode_after"),
        "unique_decision_ids": syn.get("unique_decision_ids"),
        "first_item_reconciliation_ok": syn.get("first_item_reconciliation_ok"),
    }))

    # 6. Fault injection matrix
    fm = read_json(ROOT / "evidence" / "fault-injection" / "FAULT-INJECTION-MATRIX.json", {}) or {}
    case_files = list((ROOT / "evidence" / "fault-injection").glob("CASE-*.json"))
    case_objs = [read_json(p, {}) for p in case_files]
    checks.append(_check("FAULT_INJECTION_MATRIX", bool(
        _self_digest_ok(fm)
        and fm.get("case_count") == 9
        and fm.get("all_green") is True
        and fm.get("passed") == 9
        and len(case_files) == 9
        and all(c.get("ok") is True and _self_digest_ok(c) for c in case_objs)
    ), {
        "matrix_all_green": fm.get("all_green"), "case_count": fm.get("case_count"),
        "passed": fm.get("passed"), "case_files": len(case_files),
    }))

    # 7. Watcher first-tick raw recomputation from heartbeat jsonl
    ft = read_json(ROOT / "evidence" / "watcher" / "FIRST-TICK-THREE-PIECE.json", {}) or {}
    reg = read_json(ROOT / "monitoring" / "WATCHER-REGISTRY.json", {}) or {}
    task_names = {w["watcher_id"]: w["scheduler_task_name"] for w in reg.get("watchers", [])}
    task_names["W-DEADMAN"] = "SWNF-CARD5-W-DEADMAN"
    watcher_recomp = {}
    watcher_ok = True
    for wid, task in task_names.items():
        hbs = read_jsonl(ROOT / "monitoring" / "heartbeats" / f"{wid}.jsonl")
        sched = [h for h in hbs if h.get("trigger_source") == "scheduled"
                 and h.get("scheduler_task") == task]
        pids = {h.get("pid") for h in sched}
        work_ok = all(
            h.get("work_performed") is True
            and h.get("denominator_current") == 116
            and bool(h.get("subject_digest"))
            and bool(h.get("criterion_digest"))
            for h in sched
        ) if sched else False
        need = 2
        ok = (len(sched) >= need and len(pids) >= need and work_ok) if wid != "W-DEADMAN" else (
            len(sched) >= 1 and bool(sched) and work_ok
        )
        watcher_ok = watcher_ok and ok
        watcher_recomp[wid] = {
            "task_name": task, "scheduled_ticks": len(sched),
            "distinct_pids": len(pids), "work_evidence_ok": work_ok,
            "latest_scheduled_utc": sched[-1].get("heartbeat_at_utc") if sched else None,
            "ok": ok,
        }
    checks.append(_check("WATCHER_FIRST_TICK_THREE_PIECE", bool(
        _self_digest_ok(ft) and ft.get("ok") is True and watcher_ok
        and ft.get("deadman_ok") is True and ft.get("peer_health_ok") is True
        and len(set(task_names.values())) == 4
    ), {"watchers": watcher_recomp, "task_names_distinct": len(set(task_names.values())) == 4}))
    drills = read_json(ROOT / "evidence" / "watcher" / "WATCHER-DRILLS.json", {}) or {}
    checks.append(_check("WATCHER_KILL_DEADMAN_OVERDUE_DRILLS", bool(
        _self_digest_ok(drills) and drills.get("ok") is True
        and drills.get("kill_watcher_drill", {}).get("actual_process_killed") is True
        and drills.get("kill_watcher_drill", {}).get("grace_expired") is True
        and drills.get("kill_watcher_drill", {}).get("gate_fail_closed") is True
        and drills.get("kill_watcher_drill", {}).get("runtime_rollback_fail_safe") is True
        and drills.get("overdue_rca_repair_drill", {}).get("ok") is True
        and drills.get("overdue_rca_repair_drill", {}).get("rearm_performed") is True
        and drills.get("overdue_rca_repair_drill", {}).get("replay_tick_performed") is True
        and drills.get("overdue_rca_repair_drill", {}).get("fresh_after_repair") is True
        and drills.get("overdue_rca_repair_drill", {}).get("continued_after_repair") is True
        and drills.get("shared_automation_single_point_disposition", {}).get("card30_uses_existing_shared_id") is False
    ), {
        "actual_process_killed": drills.get("kill_watcher_drill", {}).get("actual_process_killed"),
        "grace_expired": drills.get("kill_watcher_drill", {}).get("grace_expired"),
        "kill_gate": drills.get("kill_watcher_drill", {}).get("gate_fail_closed"),
        "kill_runtime": drills.get("kill_watcher_drill", {}).get("runtime_rollback_fail_safe"),
        "overdue_ok": drills.get("overdue_rca_repair_drill", {}).get("ok"),
        "overdue_rearm": drills.get("overdue_rca_repair_drill", {}).get("rearm_performed"),
        "overdue_replay": drills.get("overdue_rca_repair_drill", {}).get("replay_tick_performed"),
    }))

    # 8. Live evaluation and binding matrix
    live = read_json(ROOT / "evidence" / "binding" / "LIVE-EVALUATION.json", {}) or {}
    bm = read_json(ROOT / "scope" / "CARD5-GUARDRAIL-BINDING-29.json", {}) or {}
    bm_rows = bm.get("rows") or []
    bm_counts = Counter(r.get("status") for r in bm_rows)
    core_rows = [r for r in bm_rows if r.get("core")]
    core_four = all(
        r.get("EXISTS") and r.get("LIVE_PATH_TESTED") and r.get("SABOTAGE_TESTED") and r.get("NATURAL_TRIGGERED")
        for r in core_rows
    ) if core_rows else False
    if final:
        bind_ok = (len(bm_rows) == 29 and bm_counts.get("BOUND") == 29 and core_four)
    else:
        core_non_review_four = all(
            r.get("EXISTS") and r.get("LIVE_PATH_TESTED") and r.get("SABOTAGE_TESTED") and r.get("NATURAL_TRIGGERED")
            for r in core_rows if r.get("id") != "C5-A12"
        )
        a12_raw_levels = next(
            (r for r in core_rows if r.get("id") == "C5-A12"), {}
        )
        bind_ok = (
            len(bm_rows) == 29
            and bm_counts.get("BOUND") == 28
            and bm_counts.get("PENDING_SECOND_SEAT") == 1
            and all(r["id"] == "C5-A12" for r in bm_rows if r["status"] != "BOUND")
            and core_non_review_four
            and a12_raw_levels.get("EXISTS") and a12_raw_levels.get("SABOTAGE_TESTED")
        )
    bound_rows_live_ok = all(
        r.get("live_decision_status") in {"pass", "fail", "warn"}
        for r in bm_rows if r.get("status") == "BOUND"
    )
    rows_have_independent_refs = all(
        r.get("sabotage_ref") and r.get("natural_ref")
        and r.get("sabotage_ref") != r.get("natural_ref")
        and r.get("sabotage_digest") != r.get("natural_digest")
        for r in bm_rows
    )
    live_eval_matches_matrix = bool(
        bm.get("live_evaluation_id") == live.get("evaluation_id")
        and bm.get("live_input_snapshot_hash") == live.get("input_snapshot_hash")
    )
    decision_events = read_jsonl(ROOT / "state" / "decision-events.jsonl")
    by_did = {e.get("decision_id"): e for e in decision_events if e.get("decision_id")}
    bound_pass_without_counts_as_bound = [
        r.get("id") for r in bm_rows
        if r.get("status") == "BOUND" and r.get("live_decision_status") == "pass"
        and not (by_did.get(r.get("live_decision_id")) or {}).get("counts_as_bound")
    ]
    checks.append(_check("BINDING_MATRIX_AND_LIVE_PATHS", bool(
        _self_digest_ok(live) and bind_ok and _self_digest_ok(bm)
        and live.get("full_enforce_enabled_after") is False
        and live.get("eligible_now") is False
        and bound_rows_live_ok and rows_have_independent_refs
        and live_eval_matches_matrix and not bound_pass_without_counts_as_bound
    ), {
        "binding_counts": dict(bm_counts),
        "core_four_final": core_four,
        "core_non_review_four_pre": all(
            r.get("EXISTS") and r.get("LIVE_PATH_TESTED") and r.get("SABOTAGE_TESTED") and r.get("NATURAL_TRIGGERED")
            for r in core_rows if r.get("id") != "C5-A12"
        ) if not final else None,
        "binding_matrix_phase": bm.get("phase"),
        "final_expected": final,
        "bound_rows_live_ok": bound_rows_live_ok,
        "rows_have_independent_refs": rows_have_independent_refs,
        "live_eval_matches_matrix": live_eval_matches_matrix,
        "bound_pass_without_counts_as_bound": bound_pass_without_counts_as_bound,
    }))

    # 9. Shared ledger own segment chain
    account = WS / "SHARED-RECEIPT-ACCOUNT.jsonl"
    rows = [json.loads(x) for x in account.read_text(encoding="utf-8").splitlines() if x.strip()]
    own = [r for r in rows if r.get("segment_id") == "CARD5-GUARDRAIL-BINDING-2026-12-29"]
    own_errors = []
    for i, r in enumerate(own):
        body = {k: v for k, v in r.items() if k != "event_digest"}
        calc = "sha256:" + hashlib.sha256(
            json.dumps(body, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
        ).hexdigest()
        if r.get("event_digest") != calc:
            own_errors.append(f"digest:{r.get('entry_id')}")
        idx = rows.index(r)
        pred = rows[idx - 1].get("event_digest") if idx > 0 else None
        if r.get("segment_prev_digest") != pred:
            own_errors.append(f"prev:{r.get('entry_id')}")
        # Other tracks append to the shared account concurrently, so own
        # events need not be contiguous. The authoritative linkage is the
        # whole-file predecessor digest above; own order is pinned by
        # consecutive segment_seq 1..N in file order.
        if r.get("segment_seq") != i + 1:
            own_errors.append(f"seq:{r.get('entry_id')}")
    checks.append(_check("SHARED_LEDGER_OWN_SEGMENT_CHAIN", bool(
        len(own) >= 2 and not own_errors
        and any(r.get("entry_id") == "CARD5-GUARDRAIL-BINDING-OPENED-2026-12-29" for r in own)
        and any(r.get("entry_id") == "CARD5-CRITERION-FINAL-ADOPTED-2026-12-29" for r in own)
    ), {
        "line_count": len(rows), "own_event_count": len(own),
        "own_entries": [r.get("entry_id") for r in own],
        "errors": own_errors,
        "chain_semantics": "WHOLE_FILE_PREDECESSOR_HASH_CHAIN_WITH_CONSECUTIVE_SEGMENT_SEQ; other-track interleaving allowed",
        "tail_event_digest": rows[-1].get("event_digest"),
    }))

    # 10. Second seat presence / closure requirements
    ss = read_json(ROOT / "second-seat" / "SECOND-SEAT-REVIEW.json", None)
    review_subject = read_json(ROOT / "second-seat" / "REVIEW-SUBJECT.json", {}) or {}
    review_subject_ok = bool(
        review_subject.get("subject_digest")
        and _subject_self_digest_ok(review_subject)
        and ss
        and ss.get("reviewed_subject_digest") == review_subject.get("subject_digest")
    )
    checks.append(_check("SECOND_SEAT_STATE", True if not final else bool(
        ss and ss.get("verdict") == "PASS" and ss.get("blocking_count") == 0
        and ss.get("fresh_context") is True
        and "SAME_MODEL_BOUNDED" in str(ss.get("provenance", ""))
        and ss.get("review_digest") == digest_obj({k: v for k, v in ss.items() if k != "review_digest"})
        and review_subject_ok
    ), {
        "present": ss is not None,
        "verdict": (ss or {}).get("verdict"),
        "blocking_count": (ss or {}).get("blocking_count"),
        "fresh_context": (ss or {}).get("fresh_context"),
        "provenance": (ss or {}).get("provenance"),
        "review_subject_digest_bound": review_subject_ok,
        "required_for_this_stage": bool(final),
    }))

    # In final stage all checks must pass; pre-review only the explicit
    # second-seat file is allowed to be absent, represented by check 8's
    # PENDING_SECOND_SEAT allowance.
    ok = all(c["ok"] for c in checks)
    out = {
        "schema": "CARD5_SECOND_SEAT_RAW_RECOMPUTE/1",
        "ticket_id": "CARD5-GUARDRAIL-BINDING-2026-12-29-01",
        "stage": "final" if final else "pre_review",
        "claim_ceiling": "TEST_ENV_ONLY",
        "recomputed_at_utc": now_utc(),
        "raw_receipts_only": True,
        "checks": checks,
        "check_count": len(checks),
        "passed": sum(1 for c in checks if c["ok"]),
        "ok": ok,
        "source_shared_account_sha256": sha256_file(account),
        "source_shared_account_lines": len(rows),
    }
    out["digest"] = digest_obj(out)
    return out


def build_review_subject(final: bool) -> dict[str, Any]:
    # Bind every ticket artifact except mutable self-outputs and post-handoff
    # seal products. This prevents the review subject from omitting raw
    # heartbeats, manifests, pre-registrations, row artifacts, or ledger copies.
    excluded_prefixes = (
        "seal/",
        "second-seat/SECOND-SEAT-REVIEW.json",
        "second-seat/RAW-RECOMPUTE.json",
        "second-seat/REVIEW-SUBJECT.json",
        "second-seat/FINAL-STATE-MANIFEST.json",
        "second-seat/attempts/",
        "state/scheduler-runs/",
        # Post-review closure metadata is generated after the technical review
        # subject is frozen; it is sealed but not part of the reviewed gate code.
        "HANDOFF.md",
        "CLOSEOUT.md",
        "EXIT-GATE.json",
        "LOOP-LOG.md",
        "TASKS.tsv",
        "TASK-LIST.md",
        "evidence/acceptance/",
        "ledger/",
    )
    files = {}
    for p in sorted((x for x in ROOT.rglob("*") if x.is_file()), key=lambda x: x.relative_to(ROOT).as_posix()):
        rel = p.relative_to(ROOT).as_posix()
        if any(rel == pref or rel.startswith(pref) for pref in excluded_prefixes):
            continue
        if "__pycache__" in p.parts or p.name.endswith(".lock") or ".tmp." in p.name or p.name.endswith(".tmp"):
            continue
        files[rel] = {"sha256": sha256_file(p), "bytes": p.stat().st_size}
    # External immutable-at-review pin for the shared ledger (read-only; this
    # file can be concurrently appended by other tracks, so we pin the current
    # prefix length/hash and note the tail digest).
    account = WS / "SHARED-RECEIPT-ACCOUNT.jsonl"
    ext = {}
    if account.exists():
        raw = account.read_bytes()
        ext["shared_receipt_account"] = {
            "path": str(account),
            "lines": len(raw.decode("utf-8").splitlines()),
            "bytes": len(raw),
            "sha256": sha256_file(account),
            "tail_digest": json.loads(raw.decode("utf-8").splitlines()[-1]).get("event_digest"),
            "note": "read-only external shared ledger; prefix may be checked against remeasurement",
        }
    files = {}
    # Populate after external pin capture to preserve deterministic ordering.
    for p in sorted((x for x in ROOT.rglob("*") if x.is_file()), key=lambda x: x.relative_to(ROOT).as_posix()):
        rel = p.relative_to(ROOT).as_posix()
        if any(rel == pref or rel.startswith(pref) for pref in excluded_prefixes):
            continue
        if "__pycache__" in p.parts or p.name.endswith(".lock") or ".tmp." in p.name or p.name.endswith(".tmp"):
            continue
        files[rel] = {"sha256": sha256_file(p), "bytes": p.stat().st_size}
    subject = {
        "schema": "CARD5_SECOND_SEAT_REVIEW_SUBJECT/1",
        "ticket_id": "CARD5-GUARDRAIL-BINDING-2026-12-29-01",
        "stage": "final" if final else "pre_review",
        "generated_at_utc": now_utc(),
        "claim_ceiling": "TEST_ENV_ONLY",
        "excluded_prefixes": list(excluded_prefixes),
        "files": files,
        "file_count": len(files),
        "external_pins": ext,
        "missing_files": [],
    }
    # Exclude volatile generated_at_utc so prepare and final recomputation
    # agree on the same subject_digest while every file hash/pin is unchanged.
    subject["subject_digest_scope"] = "all fields except subject_digest and generated_at_utc"
    subject["subject_digest"] = _subject_digest(subject)
    return subject


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--final", action="store_true")
    ap.add_argument("--prepare-final-subject", action="store_true")
    args = ap.parse_args()
    if args.prepare_final_subject:
        subject = build_review_subject(True)
        write_json(ROOT / "second-seat" / "REVIEW-SUBJECT.json", subject)
        print(json.dumps({"ok": True, "stage": "final_subject_prepared",
                          "file_count": subject["file_count"],
                          "subject_digest": subject["subject_digest"]}, ensure_ascii=False))
        return 0
    rec = recompute(args.final)
    subject = build_review_subject(args.final)
    write_json(ROOT / "second-seat" / "RAW-RECOMPUTE.json", rec)
    if args.final:
        # Do not overwrite the reviewed subject; verify the current manifest
        # already matches the digest reviewed by the second seat.
        current = read_json(ROOT / "second-seat" / "REVIEW-SUBJECT.json", {}) or {}
        write_json(ROOT / "second-seat" / "FINAL-STATE-MANIFEST.json", subject)
        subject_matches = bool(
            current.get("subject_digest")
            and current.get("subject_digest") == subject.get("subject_digest")
        )
        if not subject_matches:
            print(json.dumps({
                "ok": False,
                "error": "FINAL_REVIEW_SUBJECT_DRIFT",
                "current_review_subject_digest": current.get("subject_digest"),
                "recomputed_final_subject_digest": subject.get("subject_digest"),
            }, ensure_ascii=False))
            return 3
    else:
        write_json(ROOT / "second-seat" / "REVIEW-SUBJECT.json", subject)
    print(json.dumps({
        "ok": rec["ok"], "stage": rec["stage"], "passed": rec["passed"],
        "checks": rec["check_count"], "failed": [c["id"] for c in rec["checks"] if not c["ok"]],
        "subject_digest": (read_json(ROOT / "second-seat" / "REVIEW-SUBJECT.json", {}) or {}).get("subject_digest"),
        "recompute_digest": rec["digest"],
    }, ensure_ascii=False))
    return 0 if rec["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
