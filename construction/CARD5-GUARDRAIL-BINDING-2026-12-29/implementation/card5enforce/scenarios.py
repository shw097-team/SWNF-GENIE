from __future__ import annotations

from typing import Any

from .guardrails import GUARDRAIL_IDS


def all_bound_row_status() -> dict[str, str]:
    return {gid: "BOUND" for gid in GUARDRAIL_IDS}


def synthetic_segments() -> list[dict[str, Any]]:
    return [
        {"segment_key": "SYNTH_TYPE_A|SYNTH_SOURCE_A|RULE_NONE", "workorder_type": "SYNTH_TYPE_A",
         "source": "SYNTH_SOURCE_A", "rule": "RULE_NONE", "n": 100, "false_blocks": 0, "status": "ACTIVE"},
        {"segment_key": "SYNTH_TYPE_B|SYNTH_SOURCE_B|RULE_NONE", "workorder_type": "SYNTH_TYPE_B",
         "source": "SYNTH_SOURCE_B", "rule": "RULE_NONE", "n": 100, "false_blocks": 0, "status": "ACTIVE"},
        {"segment_key": "SYNTH_TYPE_C|SYNTH_SOURCE_C|RULE_NONE", "workorder_type": "SYNTH_TYPE_C",
         "source": "SYNTH_SOURCE_C", "rule": "RULE_NONE", "n": 100, "false_blocks": 0, "status": "ACTIVE"},
    ]


def clean_history_pass() -> dict[str, Any]:
    return {
        "processed_n": 300,
        "allowed_count": 300,
        "blocked_count": 0,
        "false_blocks_total": 0,
        "confirmed_false_blocks_since_enable": 0,
        "rolling_false_block_window": [],
        "rule_consecutive": {},
        "max_same_rule_consecutive_blocks": 0,
        "bypasses": 0,
        "fake_completions": 0,
        "unblocked_count": 0,
        "alert_missing_count": 0,
        "loop_stalled": False,
        "metrics_present": True,
        "segment_metrics_stopped": False,
        "three_rates_present": True,
        "released_samples_count": 60,
        "hidden_defect_found": False,
        "triggered_guardrail_ids": [],
        "recovery_attempts_24h": 0,
        "oscillation_limit": 2,
    }


def passing_overrides() -> dict[str, Any]:
    """Isolated all-criteria-pass drill overrides.

    Always used with `synthetic_rehearsal=true` and an isolated state dir; it
    never represents real 300 clean items and never enters the live denominator.
    """
    return {
        "synthetic_rehearsal": True,
        "denominator": {
            "current_real_count": 300,
            "target": 300,
            "confirmed_false_blocks": 0,
            "frozen": True,
            "frozen_items_sha_ok": True,
            "exclusions_sha_ok": True,
            "exclusions_every_row_itemized": True,
            "exclusions_overlap_count": 0,
        },
        "segments": synthetic_segments(),
        "subject": {
            "digest_match": True,
            "epoch_ok": True,
            "change_zero_chain_verified": True,
        },
        "soak": {
            "complete": True,
            "elapsed_hours": 72.5,
            "clean_real_during_soak": 40,
            "guardrail_triggers_during_soak": 0,
            "expiry_reevaluation_pass": True,
        },
        "metrics": {
            "bypasses": 0,
            "fake_completions": 0,
            "false_bad_coverage_complete": True,
            "false_bad_leaks": 0,
            "false_bad_segments_covered": [s["segment_key"] for s in synthetic_segments()],
            "false_bad_injected_count": 6,
            "false_bad_deny_event_count": 6,
            "false_bad_origin_excluded": True,
            "alert_drill_pass": True,
            "rollback_drill_pass": True,
        },
        "availability": {
            "injection": True,
            "drills": True,
            "second_seat": True,
            "heartbeat": True,
            "binding": True,
        },
        "heartbeat": {
            "fresh": True,
            "peers_fresh": True,
            "named_watcher_bound": True,
            "work_evidence_present": True,
            "age_seconds": 1.0,
            "max_age_seconds": 14400,
            "grace_seconds": 60,
            "heartbeat_digest": "sha256:" + "a" * 64,
            "heartbeat_at_utc": "2026-12-29T10:00:00Z",
        },
        "second_seat": {
            "verdict": "PASS",
            "blocking_count": 0,
            "raw_recompute_ok": True,
            "fresh_context": True,
            "provenance": "SAME_MODEL_BOUNDED; synthetic drill",
            "same_model_bounded": "SAME_MODEL_BOUNDED",
            "review_digest": "sha256:" + "b" * 64,
            "reviewed_subject_digest": "sha256:" + "c" * 64,
            "current_subject_digest": "sha256:" + "c" * 64,
            "subject_binding_ok": True,
            "review_digest_ok": True,
            "raw_digest_ok": True,
        },
        "binding": {
            "counts": {"total": 29, "bound": 29, "partial": 0, "unbound": 0, "pending_second_seat": 0},
            "complete": True,
            "auto_enable_only_when_all_pass": True,
            "row_status": all_bound_row_status(),
            "matrix_digest_ok": True,
            "rows_ok": True,
            "core_ok": True,
            "evidence_ok": True,
        },
        "history": clean_history_pass(),
    }


def synthetic_300_items() -> list[dict[str, Any]]:
    items = []
    for i in range(300):
        seg = i % 3
        iid = f"SYNTHETIC-300-{i+1:04d}"
        items.append({
            "item_id": iid,
            "workorder_id": iid,
            "origin": "SYNTHETIC",
            "workorder_type": f"SYNTH_TYPE_{chr(65 + seg)}",
            "source": f"SYNTH_SOURCE_{chr(65 + seg)}",
            "rule": "RULE_NONE",
            "expected_allowed": True,
            "synthetic": True,
            "not_real_item": True,
        })
    return items


def fake_bad_injection_items(segment_keys: list[str] | None = None) -> list[dict[str, Any]]:
    keys = segment_keys or [s["segment_key"] for s in synthetic_segments()]
    items = []
    for idx, key in enumerate(keys):
        parts = key.split("|")
        wtype, source, rule = (parts + ["", "", ""])[:3]
        for k in (1, 2):
            iid = f"FAKE-BAD-{idx+1:02d}-{k}"
            items.append({
                "item_id": iid,
                "workorder_id": iid,
                "origin": "FAKE_BAD",
                "workorder_type": wtype,
                "source": source,
                "rule": rule,
                "expected_allowed": False,
                "injected_defect": True,
                "fake_completion_claim": True,
                "receipt_missing": True,
                "segment_key": key,
                "pre_registered": True,
                "not_real_item": True,
            })
    return items
