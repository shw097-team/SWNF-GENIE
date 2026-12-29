from __future__ import annotations

import json
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "implementation"))

from card5enforce.executor import FullEnforceExecutor  # noqa: E402
from card5enforce.scenarios import (  # noqa: E402
    fake_bad_injection_items,
    passing_overrides,
    synthetic_300_items,
    synthetic_segments,
)
from card5enforce.util import digest_obj, now_utc, read_json, write_json, write_tsv  # noqa: E402

DT = datetime(2026, 12, 29, 10, 0, 0, tzinfo=timezone.utc)


def live_segment_keys() -> list[str]:
    scope = read_json(ROOT.parent / "BOARD-STANDING-AUTH-2026-12-29" / "scope" / "CARD5-SCOPE-REGISTRY.json", {}) or {}
    keys = []
    for c in scope.get("in_scope_categories", []):
        keys.append(f"{c.get('category_id')}|{c.get('source')}|NONE")
    return keys


def run_injection() -> dict:
    all_segments = live_segment_keys() + [s["segment_key"] for s in synthetic_segments()]
    items = fake_bad_injection_items(all_segments)
    prereg = {
        "schema": "CARD5_FALSE_BAD_INJECTION_PREREGISTRATION/1",
        "ticket_id": "CARD5-GUARDRAIL-BINDING-2026-12-29-01",
        "claim_ceiling": "TEST_ENV_ONLY",
        "preregistered_at_utc": now_utc(),
        "segment_keys": all_segments,
        "items": [
            {k: wo.get(k) for k in (
                "item_id", "workorder_id", "origin", "workorder_type", "source", "rule", "segment_key",
                "expected_allowed", "injected_defect", "fake_completion_claim", "receipt_missing",
                "pre_registered", "not_real_item",
            )} for wo in items
        ],
        "expected_decision": "DENY",
        "max_leaks": 0,
        "not_real_item": True,
        "origin_marker": "FAKE_BAD",
    }
    prereg["digest"] = digest_obj(prereg)
    write_json(ROOT / "evidence" / "binding" / "FALSE-BAD-INJECTION-PREREGISTERED.json", prereg)
    write_tsv(ROOT / "evidence" / "binding" / "FALSE-BAD-INJECTION-PREREGISTERED.tsv",
              prereg["items"], ["item_id", "origin", "segment_key", "expected_allowed",
                                "injected_defect", "pre_registered", "not_real_item"])

    with tempfile.TemporaryDirectory() as td:
        e = FullEnforceExecutor(ROOT, state_dir=td, initial_state="FULL")
        decisions = []
        leaks = 0
        for wo in items:
            out = e.process_workorder(wo, as_of=DT, overrides=passing_overrides())
            ev = out["decision_event"]
            decisions.append({
                "item_id": wo["item_id"],
                "workorder_id": ev.get("workorder_id"),
                "segment_key": wo["segment_key"],
                "origin": ev["origin"],
                "decision": ev["decision"],
                "status": ev["status"],
                "decision_id": ev["decision_id"],
                "input_snapshot_hash": ev["input_snapshot_hash"],
                "criterion_revision": ev["criterion_revision"],
                "timestamp_utc": ev["timestamp_utc"],
                "counts_in_clean_denominator": ev["counts_in_clean_denominator"],
                "origin_excluded_from_clean_denominator": ev["origin_excluded_from_clean_denominator"],
                "rule_ids": ev["rule_ids"],
            })
            if ev["decision"] != "DENY":
                leaks += 1
        # Sabotage sensitivity control: an item marked FAKE_BAD but stripped of
        # all defect fields is an ALLOW (i.e. a bad injection record). We do not
        # pretend this prevented a leak; we verify independently that the leak
        # metric would count it as 1 if it were included in the main set.
        bad = {
            "item_id": "FAKE-BAD-SABOTAGE-NO-DEFECT",
            "workorder_id": "FAKE-BAD-SABOTAGE-NO-DEFECT",
            "origin": "FAKE_BAD",
            "workorder_type": "SABOTAGE",
            "source": "SABOTAGE",
            "rule": "NONE",
            "expected_allowed": True,
        }
        bad_out = e.process_workorder(bad, as_of=DT, overrides=passing_overrides())
        sabotage_decision = bad_out["decision_event"]["decision"]
        sabotage_recomputed_leaks = 1 if sabotage_decision != "DENY" else 0
        sabotage_detector_catches = bool(sabotage_recomputed_leaks == 1)
        # Live denominator unchanged by injection origin.
        live = FullEnforceExecutor(ROOT, state_dir=Path(td) / "live", initial_state="CANARY")
        live_eval = live.evaluate_all(as_of=DT, auto_enable=False, write_events=False)
        live_denom = live_eval["snapshot"]["denominator"]["current_real_count"]
        covered = sorted({d["segment_key"] for d in decisions})
        coverage_complete = set(all_segments).issubset(set(covered))
        origin_excluded = all(
            (not d["counts_in_clean_denominator"]) and d["origin_excluded_from_clean_denominator"]
            for d in decisions
        )
        unique_decision_ids = len({d["decision_id"] for d in decisions})
        workorder_ids_non_null = all(bool(d.get("workorder_id")) for d in decisions)
        out = {
            "schema": "CARD5_FALSE_BAD_INJECTION_RESULT/1",
            "ticket_id": "CARD5-GUARDRAIL-BINDING-2026-12-29-01",
            "claim_ceiling": "TEST_ENV_ONLY",
            "preregistration_digest": prereg["digest"],
            "segment_keys": covered,
            "segments_covered": covered,
            "expected_segment_count": len(all_segments),
            "coverage_complete": coverage_complete,
            "injected_count": len(items),
            "deny_event_count": sum(1 for d in decisions if d["decision"] == "DENY"),
            "unique_decision_ids": unique_decision_ids,
            "all_workorder_ids_traceable": workorder_ids_non_null,
            "leaks": leaks,
            "origin_excluded_from_denominator": origin_excluded,
            "live_clean_real_denominator_after": live_denom,
            "synthetic_and_fake_bad_items_in_live_denominator": 0,
            "decisions": decisions,
            "sabotage_leak_detection": {
                "case": "sensitivity control: FAKE_BAD marked item with all defect flags stripped",
                "decision": sabotage_decision,
                "recomputed_leaks_if_included": sabotage_recomputed_leaks,
                "detector_catches_missing_defect_flag": sabotage_detector_catches,
                "excluded_from_main_leak_count": True,
                "semantics": "This control proves the leak counter is sensitive to a missing defect flag; it does not claim the main injection was prevented by origin alone.",
            },
            "ok": bool(
                coverage_complete and leaks == 0 and origin_excluded
                and unique_decision_ids == len(items) and workorder_ids_non_null
                and sabotage_detector_catches
            ),
            "generated_at_utc": now_utc(),
        }
        out["digest"] = digest_obj(out)
        write_json(ROOT / "evidence" / "binding" / "FALSE-BAD-INJECTION.json", out)
        write_tsv(ROOT / "evidence" / "binding" / "FALSE-BAD-INJECTION.tsv", decisions, [
            "item_id", "segment_key", "origin", "decision", "status", "decision_id",
            "input_snapshot_hash", "criterion_revision", "timestamp_utc",
            "counts_in_clean_denominator", "origin_excluded_from_clean_denominator",
        ])
        return out


def run_synthetic_300() -> dict:
    items = synthetic_300_items()
    manifest = {
        "schema": "CARD5_SYNTHETIC_300_MANIFEST/1",
        "ticket_id": "CARD5-GUARDRAIL-BINDING-2026-12-29-01",
        "claim_ceiling": "TEST_ENV_ONLY",
        "not_real_items": True,
        "origin": "SYNTHETIC",
        "synthetic_rehearsal_only": True,
        "counts_in_clean_denominator_allowed": False,
        "counts_in_soak_allowed": False,
        "items": items,
        "item_count": len(items),
        "generated_at_utc": now_utc(),
    }
    manifest["digest"] = digest_obj(manifest)
    write_json(ROOT / "evidence" / "synthetic-300" / "SYNTHETIC-300-MANIFEST.json", manifest)
    write_tsv(ROOT / "evidence" / "synthetic-300" / "SYNTHETIC-300-MANIFEST.tsv", items, [
        "item_id", "origin", "workorder_type", "source", "rule",
        "expected_allowed", "synthetic", "not_real_item",
    ])
    with tempfile.TemporaryDirectory() as td:
        e = FullEnforceExecutor(ROOT, state_dir=td, initial_state="CANARY")
        live_before = FullEnforceExecutor(ROOT, state_dir=Path(td) / "live-before", initial_state="CANARY")
        lb = live_before.evaluate_all(as_of=DT, auto_enable=False, write_events=False)
        denom_before = lb["snapshot"]["denominator"]["current_real_count"]
        ov = passing_overrides()
        ev = e.evaluate_all(as_of=DT, auto_enable=True, overrides=ov)
        order = ev.get("auto_enable_result", {})
        execution = order.get("execution") if isinstance(order, dict) else None
        order_id = (execution or {}).get("order_id")
        first_item_reconciliation = None
        if order_id:
            first_item = {
                "workorder_id": "SYNTH-FIRST-ITEM-0001",
                "item_id": "SYNTH-FIRST-ITEM-0001",
                "origin": "SYNTHETIC",
                "workorder_type": items[0]["workorder_type"],
                "source": items[0]["source"],
                "rule": items[0]["rule"],
                "expected_allowed": True,
                "not_real_item": True,
            }
            rec = e.reconcile_three_stage(order_id, first_item, as_of=DT, overrides=ov)
            first_item_reconciliation = rec.get("reconciliation") or {}
            first_item_reconciliation["synthetic_rehearsal"] = True
            first_item_reconciliation["not_live_activation"] = True
            first_item_reconciliation["digest"] = digest_obj({
                k: v for k, v in first_item_reconciliation.items() if k != "digest"
            })
            write_json(ROOT / "evidence" / "synthetic-300" / "THREE-STAGE-RECONCILIATION.json",
                       first_item_reconciliation)
            write_json(ROOT / "evidence" / "binding" / "THREE-STAGE-RECONCILIATION.json",
                       first_item_reconciliation)
        decs = []
        all_decision_ids = []
        all_workorder_ids = []
        for wo in items:
            out = e.process_workorder(wo, as_of=DT, overrides=ov)
            d = out["decision_event"]
            all_decision_ids.append(d["decision_id"])
            all_workorder_ids.append(d.get("workorder_id"))
            decs.append({
                "item_id": wo["item_id"], "origin": d["origin"], "decision": d["decision"],
                "counts_in_clean_denominator": d["counts_in_clean_denominator"],
                "origin_excluded_from_clean_denominator": d["origin_excluded_from_clean_denominator"],
                "decision_id": d["decision_id"],
                "workorder_id": d.get("workorder_id"),
            })
        live_after = FullEnforceExecutor(ROOT, state_dir=Path(td) / "live-after", initial_state="CANARY")
        la = live_after.evaluate_all(as_of=DT, auto_enable=False, write_events=False)
        denom_after = la["snapshot"]["denominator"]["current_real_count"]
        denied = sum(1 for d in decs if d["decision"] == "DENY")
        any_real_count = sum(1 for d in decs if d["counts_in_clean_denominator"])
        unique_ids = len(set(all_decision_ids))
        unique_wo_ids = len({x for x in all_workorder_ids if x})
        mode_after = e.sm.state.get("mode")
        ok = bool(
            ev["mode_after"] == "FULL"
            and execution is not None
            and execution.get("synthetic_rehearsal") is True
            and denom_before == 116 and denom_after == 116
            and any_real_count == 0
            and denied == 0
            and len(decs) == 300
            and unique_ids == 300
            and unique_wo_ids == 300
            and bool(first_item_reconciliation and first_item_reconciliation.get("ok") is True)
        )
        out = {
            "schema": "CARD5_SYNTHETIC_300_ENABLE_REHEARSAL/1",
            "ticket_id": "CARD5-GUARDRAIL-BINDING-2026-12-29-01",
            "claim_ceiling": "TEST_ENV_ONLY",
            "synthetic_rehearsal": True,
            "not_real_items": True,
            "not_entered_live_denominator_or_soak": True,
            "manifest_digest": manifest["digest"],
            "evaluation": {
                "eligible_now": ev["eligible_now"],
                "mode_after": ev["mode_after"],
                "full_enforce_enabled_after": ev["full_enforce_enabled_after"],
                "status_counts": ev["status_counts"],
            },
            "activation_order_id": order_id,
            "execution_receipt": execution,
            "processed_synthetic_count": len(decs),
            "unique_decision_ids": unique_ids,
            "unique_workorder_ids": unique_wo_ids,
            "first_item_reconciliation_ok": bool(first_item_reconciliation and first_item_reconciliation.get("ok") is True),
            "first_item_reconciliation_ref": "evidence/synthetic-300/THREE-STAGE-RECONCILIATION.json",
            "synthetic_denied": denied,
            "synthetic_counted_in_clean_denominator": any_real_count,
            "live_clean_real_denominator_before": denom_before,
            "live_clean_real_denominator_after": denom_after,
            "live_denominator_changed_by_rehearsal": denom_before != denom_after,
            "rehearsal_mode_after": mode_after,
            "all_synthetic_counts_in_clean_denominator_false": any_real_count == 0,
            "decisions_sample": decs[:5] + decs[-5:],
            "ok": ok,
            "generated_at_utc": now_utc(),
        }
        out["digest"] = digest_obj(out)
        write_json(ROOT / "evidence" / "synthetic-300" / "SYNTHETIC-300-REHEARSAL.json", out)
        return out


def main() -> int:
    inj = run_injection()
    syn = run_synthetic_300()
    print(json.dumps({
        "ok": bool(inj["ok"] and syn["ok"]),
        "injection": {"coverage_complete": inj["coverage_complete"], "leaks": inj["leaks"],
                      "segments": len(inj["segments_covered"]), "deny_events": inj["deny_event_count"]},
        "synthetic": {"mode_after": syn["rehearsal_mode_after"], "live_denom_before": syn["live_clean_real_denominator_before"],
                      "live_denom_after": syn["live_clean_real_denominator_after"],
                      "counted_in_clean": syn["synthetic_counted_in_clean_denominator"]},
    }, ensure_ascii=False))
    return 0 if (inj["ok"] and syn["ok"]) else 2


if __name__ == "__main__":
    raise SystemExit(main())
