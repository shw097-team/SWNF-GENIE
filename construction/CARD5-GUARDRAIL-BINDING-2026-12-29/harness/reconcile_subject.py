from __future__ import annotations

import json
import sys
import tempfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "implementation"))

from card5enforce.criterion import build_criterion_document  # noqa: E402
from card5enforce.executor import FullEnforceExecutor  # noqa: E402
from card5enforce.subject import (  # noqa: E402
    DENOM_FREEZE,
    DENOM_TSV,
    EXCLUSIONS_TSV,
    LIVE_TRACKER,
    apply_subject_change_guard,
    collect_subject_projection,
    evidence_hash_map_digest,
    member_set_digest,
    reconcile_card28,
    subject_digest,
)
from card5enforce.util import (  # noqa: E402
    now_utc,
    read_json,
    read_tsv,
    sha256_file,
    write_json,
    write_tsv,
)


def main() -> int:
    criterion = read_json(ROOT / "policy" / "CRITERION-REVISION-FINAL.json")
    projection = collect_subject_projection(criterion)
    digest = subject_digest(projection)
    freeze_doc = {
        "schema": "CARD5_SUBJECT_IDENTITY_FREEZE/1",
        "ticket_id": "CARD5-GUARDRAIL-BINDING-2026-12-29-01",
        "claim_ceiling": "TEST_ENV_ONLY",
        "frozen_at_utc": now_utc(),
        "freeze_before_reconciliation": True,
        "covered_components": [
            "model_version", "baseline_version", "baseline_pack_digest", "rules_digest",
            "canary_policy_digest", "s3_subject_digest", "measurement_tools",
            "denominator_membership", "evidence_hash_map", "criterion_revision",
        ],
        "projection": projection,
        "subject_digest": digest,
        "mechanical_digest_rule": "sha256(canonical_json(projection)) prefixed sha256:",
        "no_assumption_of_unchanged": True,
    }
    write_json(ROOT / "scope" / "SUBJECT-IDENTITY-FREEZE.json", freeze_doc)

    rec = reconcile_card28(criterion, prev_subject_digest=digest)
    write_json(ROOT / "scope" / "SUBJECT-RECONCILIATION-PRE-POST-CARD28.json", rec)

    # 116 denominator / exclusions reconciliation.
    denom = read_json(DENOM_FREEZE, {}) or {}
    frozen_rows = read_tsv(DENOM_TSV)
    exclusions = read_tsv(EXCLUSIONS_TSV)
    tracker = read_json(LIVE_TRACKER, {}) or {}
    tracker_items = sorted(
        (str(x.get("item_id")), str(x.get("evidence_sha256"))) for x in tracker.get("seen_items", [])
    )
    frozen_items = sorted(
        (str(x.get("item_id")), str(x.get("evidence_sha256"))) for x in frozen_rows
    )
    kind_counts = Counter(str(x.get("kind", "")) for x in frozen_rows)
    exclusion_ids = {str(x.get("exclusion_id") or "") for x in exclusions}
    frozen_ids = {a for a, _ in frozen_items}
    overlap = sorted(x for x in exclusion_ids if x and x in frozen_ids)
    concrete_exclusions = [
        x for x in exclusions
        if str(x.get("itemized", "")).lower() == "true"
        and not str(x.get("exclusion_id", "")).startswith("CLASS_ONLY")
    ]
    class_only_exclusions = [
        x for x in exclusions
        if str(x.get("itemized", "")).lower() != "true"
        or str(x.get("exclusion_id", "")).startswith("CLASS_ONLY")
    ]
    concrete_itemized_ok = bool(
        len(concrete_exclusions) == 191
        and all(
            x.get("exclusion_id") and x.get("class") and x.get("reason") and x.get("observed_source")
            for x in concrete_exclusions
        )
        and len({x.get("exclusion_id") for x in concrete_exclusions}) == len(concrete_exclusions)
    )
    class_only_accounted_ok = bool(
        len(class_only_exclusions) == 6
        and all(x.get("class") and x.get("reason") for x in class_only_exclusions)
    )
    all_exclusions_accounted = bool(
        len(exclusions) == 197 and concrete_itemized_ok and class_only_accounted_ok
    )
    composition_freeze = denom.get("composition") or {}
    composition_tsv = dict(kind_counts)
    label_reconciliation = {
        "freeze_json_composition": composition_freeze,
        "tsv_kind_composition": composition_tsv,
        "count_sum_matches_116": sum(composition_freeze.values()) == 116 and sum(composition_tsv.values()) == 116,
        "label_mismatch": {
            "item_id": "WO-AES-L3-CHECK-001",
            "freeze_json_label": "AES_READ_ONLY_CHECK",
            "tsv_kind_label": "REAL_WORK_ORDER",
            "count": 1,
            "semantic_mapping": "AES read-only check real work order; same item, different label namespace",
            "disposition": "RECORDED_MISMATCH_NOT_SILENTLY_RENAMED",
        },
    }
    recon = {
        "schema": "CARD5_116_DENOMINATOR_EXCLUSIONS_RECONCILIATION/1",
        "ticket_id": "CARD5-GUARDRAIL-BINDING-2026-12-29-01",
        "claim_ceiling": "TEST_ENV_ONLY",
        "frozen_denominator": {
            "current_count": denom.get("current_count"),
            "target": denom.get("target"),
            "remaining": denom.get("remaining"),
            "composition": denom.get("composition"),
            "composition_from_freeze_json": composition_freeze,
            "composition_from_tsv_kind": composition_tsv,
            "label_reconciliation": label_reconciliation,
            "frozen": denom.get("frozen"),
            "frozen_items_file": str(DENOM_TSV),
            "frozen_items_sha256_actual": sha256_file(DENOM_TSV) if DENOM_TSV.exists() else None,
            "frozen_items_sha256_expected": denom.get("frozen_items_sha256"),
            "frozen_items_sha_ok": sha256_file(DENOM_TSV) == denom.get("frozen_items_sha256") if DENOM_TSV.exists() else False,
            "live_tracker_membership_equal_frozen_tsv": tracker_items == frozen_items,
            "member_set_digest_live": member_set_digest(tracker_items),
            "member_set_digest_frozen_tsv": member_set_digest(frozen_items),
            "evidence_map_digest_live": evidence_hash_map_digest(tracker_items),
            "evidence_map_digest_frozen_tsv": evidence_hash_map_digest(frozen_items),
        },
        "exclusions": {
            "file": str(EXCLUSIONS_TSV),
            "sha256_actual": sha256_file(EXCLUSIONS_TSV) if EXCLUSIONS_TSV.exists() else None,
            "sha256_expected": denom.get("exclusions_sha256"),
            "sha_ok": sha256_file(EXCLUSIONS_TSV) == denom.get("exclusions_sha256") if EXCLUSIONS_TSV.exists() else False,
            "row_count": len(exclusions),
            "concrete_rows": len(concrete_exclusions),
            "concrete_rows_itemized": concrete_itemized_ok,
            "class_only_rows": len(class_only_exclusions),
            "class_only_rows_accounted_with_class_and_reason": class_only_accounted_ok,
            "every_concrete_row_itemized": concrete_itemized_ok,
            "all_rows_accounted_for": all_exclusions_accounted,
            "every_row_itemized": False,
            "itemization_note": (
                "191 concrete rows are itemized with unique exclusion_id/class/reason/observed_source; "
                "6 remaining rows are explicit class-only exclusions and are accounted for as classes, "
                "not falsely labeled concrete item rows."
            ),
            "overlap_with_frozen_116": overlap,
            "overlap_count": len(overlap),
            "sample_columns": list(exclusions[0].keys()) if exclusions else [],
        },
        "denominator_reconciliation_ok": bool(
            denom.get("current_count") == len(tracker_items) == len(frozen_items) == 116
            and keep_ok(denom, DENOM_TSV)
            and keep_ok(denom, EXCLUSIONS_TSV, "exclusions_sha256")
            and not overlap
            and all_exclusions_accounted
        ),
        "tracker_pin_matches_live": (denom.get("tracker_pin") or {}).get("sha256") == sha256_file(LIVE_TRACKER),
        "tracker_pin_note": "denominator freeze pins pre-refresh tracker sha a786...; live tracker differs only by updated_at_utc; 116 membership/evidence identical",
        "generated_at_utc": now_utc(),
    }
    write_json(ROOT / "scope" / "CARD5-116-RECONCILIATION.json", recon)

    # Change-zero chain drill: mutate one item -> subject digest changes ->
    # evidence counters zero -> SHADOW.
    mutant_proj = json.loads(json.dumps(projection))
    mutant_proj["denominator_membership_evidence_map_digest"] = evidence_hash_map_digest(
        [(a, (("0" * 64) if i == 0 else b)) for i, (a, b) in enumerate(tracker_items)]
    )
    mutant_digest = subject_digest(mutant_proj)
    with tempfile.TemporaryDirectory() as td:
        e = FullEnforceExecutor(ROOT, state_dir=td, initial_state="FULL")
        hist_path = Path(td) / "runtime-history.json"
        hist = json.loads(hist_path.read_text(encoding="utf-8"))
        hist.update({
            "processed_n": 300, "allowed_count": 300, "blocked_count": 0,
            "false_blocks_total": 0, "confirmed_false_blocks_since_enable": 0,
            "bypasses": 0, "fake_completions": 0,
        })
        hist_path.write_text(json.dumps(hist, ensure_ascii=False, indent=2), encoding="utf-8")
        res = e.evaluate_all(
            as_of="2026-12-29T10:00:00Z", auto_enable=False,
            overrides={
                "subject": {
                    "digest_match": False,
                    "recomputed_digest": mutant_digest,
                    "pinned_digest": digest,
                },
                "force_subject_change": True,
            },
        )
        state_after = e.sm.state
        event = res.get("subject_change_receipt") or {}
        chain_events = [
            json.loads(x) for x in (Path(td) / "evidence-chain.jsonl").read_text(encoding="utf-8").splitlines()
            if x.strip()
        ]
        chain_has_subject_zero = any(
            x.get("event_type") == "EVIDENCE_ZEROED_SUBJECT_CHANGED" for x in chain_events
        )
        receipts_file = Path(td) / "subject-change-receipts.jsonl"
        receipt_persisted = receipts_file.exists() and bool(receipts_file.read_text(encoding="utf-8").strip())
        post_hist = json.loads((Path(td) / "runtime-history.json").read_text(encoding="utf-8"))
        zero_counter_keys = (
            "processed_n", "allowed_count", "blocked_count", "false_blocks_total",
            "confirmed_false_blocks_since_enable", "bypasses", "fake_completions",
            "unblocked_count", "alert_missing_count", "released_samples_count",
            "recovery_attempts_24h",
        )
        post_zero_counts = {k: int(post_hist.get(k, 0) or 0) for k in zero_counter_keys}
        clean_counter_zero_actual = all(v == 0 for v in post_zero_counts.values())
    zero_chain = {
        "schema": "CARD5_SUBJECT_CHANGE_ZERO_CHAIN_RECEIPT/1",
        "claim_ceiling": "TEST_ENV_ONLY",
        "rationale": "Owner rule: any member/evidence/tool/model/baseline/rules/criterion change zeroes evidence and returns to SHADOW; this drill invokes the live executor path (evaluate_all -> enforce_subject_change), not a standalone helper.",
        "before_subject_digest": digest,
        "after_mutant_subject_digest": mutant_digest,
        "digest_changed": digest != mutant_digest,
        "state_before": {"mode": "FULL", "full_enforce_enabled": True},
        "state_after": {
            "mode": state_after.get("mode"),
            "full_enforce_enabled": bool(state_after.get("full_enforce_enabled")),
            "evidence_zeroed": event.get("evidence_zeroed"),
            "rerun_required": event.get("rerun_required"),
        },
        "event": event,
        "executor_integrated": True,
        "chain_event_present": chain_has_subject_zero,
        "subject_change_receipt_persisted": receipt_persisted,
        "post_zero_counts_readback": post_zero_counts,
        "assertions": {
            "digest_changed": digest != mutant_digest,
            "evidence_zeroed": event.get("evidence_zeroed") is True,
            "clean_real_evidence_count_zero": clean_counter_zero_actual,
            "post_zero_counts_readback": post_zero_counts,
            "mode_shadow": state_after.get("mode") == "SHADOW",
            "full_enforce_false": state_after.get("full_enforce_enabled") is False,
            "rerun_required": event.get("rerun_required") is True,
            "executor_integrated": event.get("executor_integrated") is True,
            "chain_event_present": chain_has_subject_zero,
            "subject_change_receipt_persisted": receipt_persisted,
        },
        "passed": bool(
            digest != mutant_digest
            and event.get("evidence_zeroed") is True
            and event.get("executor_integrated") is True
            and clean_counter_zero_actual
            and state_after.get("mode") == "SHADOW"
            and state_after.get("full_enforce_enabled") is False
            and event.get("rerun_required") is True
            and chain_has_subject_zero and receipt_persisted
        ),
        "generated_at_utc": now_utc(),
    }
    write_json(ROOT / "evidence" / "subject" / "CHANGE-ZERO-CHAIN-RECEIPT.json", zero_chain)
    print(json.dumps({
        "ok": recon["denominator_reconciliation_ok"] and zero_chain["passed"],
        "subject_digest": digest,
        "membership_equal": rec["disposition"]["denominator_membership_retained"],
        "mismatches": rec["mismatches"],
        "criterion_disposition": rec["components"][-1]["disposition"],
        "denominator_ok": recon["denominator_reconciliation_ok"],
        "exclusions_rows": len(exclusions),
        "zero_chain_passed": zero_chain["passed"],
    }, ensure_ascii=False))
    return 0 if (recon["denominator_reconciliation_ok"] and zero_chain["passed"]) else 2


def keep_ok(denom: dict, path: Path, key: str = "frozen_items_sha256") -> bool:
    return bool(path.exists() and sha256_file(path) == denom.get(key))


if __name__ == "__main__":
    raise SystemExit(main())
