from __future__ import annotations

from typing import Any

from .util import CLAIM_CEILING, digest_obj, sha256_json, wilson_upper

CRITERION_ID = "CARD5-FULL-ENFORCE-GATE-FINAL-2026-12-29"
CRITERION_REVISION = "CARD5-GATE-v2.0-FINAL-2026-12-29T17:38+08"
OWNER_ADOPTED_LOCAL = "2026-12-29T17:38:00+08:00"
OWNER_ADOPTED_UTC = "2026-12-29T09:38:00Z"

OWNER_ADOPTED_TEXT = (
    "clean真件≥300零誤擋＋每段n≥73零誤擋（Wilson雙側95%上界<5%，z=1.96公式凍結，"
    "n=73上界4.999%）＋soak 72h期間clean≥30/護欄零觸發/到期重判＋假壞件分段注入漏放0"
    "＋啟用前第二席原始重算"
)

THRESHOLDS = {
    "clean_real_min_n": 300,
    "clean_real_confirmed_false_blocks_max": 0,
    "segment_min_n": 73,
    "segment_confirmed_false_blocks_max": 0,
    "wilson_z_frozen": 1.96,
    "wilson_confidence_two_sided": 0.95,
    "wilson_upper_lt": 0.05,
    "soak_hours": 72,
    "soak_clean_real_min": 30,
    "soak_guardrail_triggers_max": 0,
    "soak_expiry_reevaluation_required": True,
    "false_bad_injection_leaks_max": 0,
    "false_bad_injection_per_segment_required": True,
    "pre_enable_second_seat_raw_recompute_blocking_max": 0,
    "pre_enable_second_seat_required": True,
}


def build_criterion_document() -> dict[str, Any]:
    n73 = wilson_upper(0, 73, 1.96)
    n72 = wilson_upper(0, 72, 1.96)
    n116 = wilson_upper(0, 116, 1.96)
    if not (n73 < 0.05 <= n72):
        raise AssertionError(f"WILSON_BOUNDARY_INCONSISTENT:{n72}:{n73}")
    body: dict[str, Any] = {
        "schema": "CARD5-FULL-ENFORCE-CRITERION-FINAL/2",
        "kind": "CARD5_GUARDRAIL_BINDING_FINAL_CRITERION",
        "criterion_id": CRITERION_ID,
        "criterion_revision": CRITERION_REVISION,
        "status": "ADOPTED_BY_OWNER_EFFECTIVE_ON_SINGLE_GOVERNANCE_ENTRY",
        "claim_ceiling": CLAIM_CEILING,
        "owner_adoption": {
            "adopted_at_local": OWNER_ADOPTED_LOCAL,
            "adopted_at_utc": OWNER_ADOPTED_UTC,
            "timezone": "Asia/Taipei",
            "authority": "Owner direct instruction 2026-12-29 17:38",
            "adopted_text": OWNER_ADOPTED_TEXT,
            "verbatim_quote": True,
            "candidate_predecessor": (
                "TRACK1-DAEMON-SHADOW-2026-12-29/governance/CRITERION-REVISION-CANDIDATE.json "
                "(candidate only, never effective)"
            ),
            "canary_policy_not_modified": True,
            "genie_policy_not_modified": True,
        },
        "thresholds": dict(THRESHOLDS),
        "wilson_formula": {
            "frozen": True,
            "z": 1.96,
            "formula": (
                "upper = center + z*sqrt((p*(1-p)+z^2/(4n))/n)/(1+z^2/n); "
                "center = (p+z^2/(2n))/(1+z^2/n); p=k/n"
            ),
            "sides": 2,
            "confidence": 0.95,
            "n_zero_false_block_min_for_upper_lt_5pct": 73,
            "upper_at_n_72_k_0": n72,
            "upper_at_n_73_k_0": n73,
            "upper_at_n_116_k_0": n116,
            "at_n_73_display": "4.999%",
            "no_threshold_change_after_data_observation": True,
        },
        "segment_classification": {
            "frozen": True,
            "frozen_at_adoption_utc": OWNER_ADOPTED_UTC,
            "tuple_fields_ordered": ["workorder_type", "source", "rule"],
            "segment_key": "workorder_type|source|rule",
            "new_segment_rule": (
                "any previously unseen workorder_type/source/rule tuple is automatically "
                "registered as a new segment with status SHADOW; it cannot satisfy full-enforce "
                "activation until n>=73 and zero false blocks under the frozen criterion"
            ),
            "new_source_default": "SHADOW",
            "below_n_73_default": "CANARY_OR_WARN_ONLY_NOT_FULL_ENFORCE",
            "existing_taxonomy_preobserved_disclosed": True,
            "pre_existing_116_evidence_not_reused_as_final_proof": True,
            "new_sources_after_adoption_auto_shadow": True,
        },
        "false_block_and_exclusion_itemization": {
            "confirmed_false_block_labels_required": True,
            "every_false_block_itemized": True,
            "every_excluded_item_itemized": True,
            "required_false_block_fields": [
                "label_id", "item_id", "segment_key", "evidence_ref",
                "labeled_by", "labeled_at_utc", "confirmed",
            ],
            "no_aggregate_only_false_block_count": True,
            "exclusions_cannot_be_silently_removed": True,
            "recount_at_300_forbidden": True,
        },
        "peeking_protection": {
            "criterion_digest_pinned": True,
            "thresholds_frozen_at_adoption": True,
            "thresholds_frozen_at_adoption_utc": OWNER_ADOPTED_UTC,
            "pre_existing_116_observation_disclosed": True,
            "pre_existing_116_evidence_is_not_final_criterion_proof": True,
            "post_freeze_data_driven_threshold_change_forbidden": True,
            "any_threshold_byte_change_effect": "CRITERION_DIGEST_MISMATCH_FAIL_CLOSED",
            "observation_log_must_precede_peek_check": True,
            "peeking_drill_required": True,
        },
        "retrospective_applicability": {
            "effective_when": (
                "single governance batch event CARD5_CRITERION_FINAL_ADOPTED_2026_12_29 appended "
                "to SHARED-RECEIPT-ACCOUNT.jsonl with readback and hash-chain verification"
            ),
            "applies_from": OWNER_ADOPTED_UTC,
            "prior_candidate_or_old_threshold_results_are_not_final_criterion_proof": True,
            "final_criterion_adopted_after_initial_116_observation": True,
            "no_retroactive_claim_that_criterion_preceded_116_observation": True,
            "denominator_membership_unchanged_by_criterion_change": True,
            "full_enforce_evidence_epoch_after_adoption": "NEW_FINAL_CRITERION_EPOCH",
            "no_retroactive_exemption_from_segment_n_ge_73": True,
            "no_auto_enable_before_all_final_criteria_pass": True,
        },
        "governance": {
            "single_entry_point": "SHARED-RECEIPT-ACCOUNT.jsonl",
            "activation_path": "GOVERNANCE_BATCH_SINGLE_ENTRY_POINT_ONLY",
            "effective_event_id": "CARD5-CRITERION-FINAL-ADOPTED-2026-12-29",
            "effective_event_type": "CARD5_CRITERION_FINAL_ADOPTED_2026_12_29",
            "append_only": True,
            "no_second_authorization_or_criterion_ledger": True,
            "canary_criteria_not_modified": True,
            "canary_current_state_semantics_not_modified": True,
        },
    }
    body["criterion_digest"] = digest_obj(body)
    return body


def criterion_pin() -> dict[str, str]:
    doc = build_criterion_document()
    return {
        "criterion_id": doc["criterion_id"],
        "criterion_revision": doc["criterion_revision"],
        "criterion_digest": doc["criterion_digest"],
        "thresholds_sha256": "sha256:" + sha256_json(doc["thresholds"]),
        "wilson_formula_sha256": "sha256:" + sha256_json(doc["wilson_formula"]),
    }


def verify_criterion_document(doc: dict[str, Any]) -> dict[str, Any]:
    errors: list[str] = []
    declared = doc.get("criterion_digest")
    body = {k: v for k, v in doc.items() if k != "criterion_digest"}
    computed = digest_obj(body)
    if declared != computed:
        errors.append("CRITERION_DIGEST_MISMATCH")
    if doc.get("criterion_revision") != CRITERION_REVISION:
        errors.append("CRITERION_REVISION_MISMATCH")
    if doc.get("thresholds") != THRESHOLDS:
        errors.append("THRESHOLD_MISMATCH")
    if doc.get("peeking_protection", {}).get("criterion_digest_pinned") is not True:
        errors.append("PEEKING_PROTECTION_MISSING")
    return {
        "ok": len(errors) == 0,
        "errors": errors,
        "declared_digest": declared,
        "computed_digest": computed,
    }
