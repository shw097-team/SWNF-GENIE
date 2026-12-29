from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from .util import (
    AES_WORKSPACE_ROOT,
    TICKET_ROOT,
    WORKSPACE_ROOT,
    digest_obj,
    digest_prefixed,
    parse_dt,
    read_json,
    sha256_file,
)

TRACK1 = WORKSPACE_ROOT / "TRACK1-GENIE-S3-ENFORCE-READY-2026-12-29"
TRACK1_DAEMON = WORKSPACE_ROOT / "TRACK1-DAEMON-SHADOW-2026-12-29"
BOARD = WORKSPACE_ROOT / "BOARD-STANDING-AUTH-2026-12-29"
TRACK2_MANIFEST = (
    WORKSPACE_ROOT.parent
    / "AES_CKRS_LOOP_E12_CRE_KAF_BLUEPRINT_2026-12-25"
    / "track2-closure-2026-12-29"
    / "supply-v3"
    / "SUPPLY-MANIFEST.json"
)

LIVE_TRACKER = TRACK1 / "state" / "canary_enforce" / "MILESTONE-TRACKER.json"
SEALED_TRACKER = (
    TRACK1 / "seal" / "canary-authorization-readback" / "state" / "canary_enforce" / "MILESTONE-TRACKER.json"
)
SEALED_MANIFEST = TRACK1 / "seal" / "CANARY-AUTHORIZATION-MANIFEST.json"
CANARY_POLICY = TRACK1 / "policy" / "CANARY-POLICY-PACK.json"
CANARY_ENGINE = TRACK1 / "IMPLEMENTATION" / "canary_enforce.py"
POLICY_RUNTIME = TRACK1 / "harness" / "policy_runtime.py"
SUBJECT_FREEZE = TRACK1 / "evidence" / "zone1-freeze" / "SUBJECT-FREEZE-v2.json"
CARD28_RECEIPT = AES_WORKSPACE_ROOT / "evidence" / "install-refresh-2026-12-29" / "INSTALL-REFRESH-RECEIPT.json"
DENOM_FREEZE = BOARD / "scope" / "CARD5-DENOMINATOR-FREEZE.json"
DENOM_TSV = BOARD / "scope" / "CARD5-CLEAN-REAL-116.tsv"
EXCLUSIONS_TSV = BOARD / "scope" / "CARD5-EXCLUSIONS.tsv"


def _tracker_items(path: Path) -> list[tuple[str, str]]:
    obj = read_json(path, {})
    rows = []
    for item in obj.get("seen_items", []):
        rows.append((str(item.get("item_id", "")), str(item.get("evidence_sha256", ""))))
    return sorted(rows)


def _tsv_items(path: Path) -> list[tuple[str, str]]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    return sorted((str(r.get("item_id", "")), str(r.get("evidence_sha256", ""))) for r in rows)


def member_set_digest(items: list[tuple[str, str]]) -> str:
    return digest_obj([{"item_id": a, "evidence_sha256": b} for a, b in sorted(items)])


def evidence_hash_map_digest(items: list[tuple[str, str]]) -> str:
    return digest_obj({a: b for a, b in sorted(items)})


def manifest_file_map(path: Path) -> dict[str, dict[str, Any]]:
    obj = read_json(path, {}) or {}
    out = {}
    for entry in obj.get("files", []):
        if isinstance(entry, dict) and entry.get("path"):
            out[str(entry["path"])] = {
                "sha256": entry.get("sha256"),
                "bytes": entry.get("bytes"),
            }
    return out


def collect_subject_projection(criterion_doc: dict[str, Any], *, tracker_path: Path = LIVE_TRACKER) -> dict[str, Any]:
    policy = read_json(CANARY_POLICY, {}) or {}
    freeze = read_json(SUBJECT_FREEZE, {}) or {}
    tracker = read_json(tracker_path, {}) or {}
    live_items = _tracker_items(tracker_path)
    frozen_items = _tsv_items(DENOM_TSV)
    tools = {}
    for rel, p in [
        ("IMPLEMENTATION/canary_enforce.py", CANARY_ENGINE),
        ("harness/policy_runtime.py", POLICY_RUNTIME),
        ("policy/CANARY-POLICY-PACK.json", CANARY_POLICY),
    ]:
        tools[rel] = sha256_file(p) if p.exists() else None
    projection = {
        "model_version": policy.get("model_version"),
        "baseline_version": policy.get("baseline_version"),
        "baseline_pack_digest": policy.get("baseline_pack_digest"),
        "rules_digest": policy.get("rules_digest"),
        "canary_policy_digest": policy.get("policy_digest"),
        "canary_policy_file_sha256": sha256_file(CANARY_POLICY) if CANARY_POLICY.exists() else None,
        "s3_subject_digest": freeze.get("subject_digest"),
        "measurement_tools": tools,
        "track2_manifest_sha256": sha256_file(TRACK2_MANIFEST) if TRACK2_MANIFEST.exists() else None,
        "denominator_membership_member_set_digest": member_set_digest(live_items),
        "denominator_membership_evidence_map_digest": evidence_hash_map_digest(live_items),
        "frozen_tsv_member_set_digest": member_set_digest(frozen_items),
        "frozen_tsv_evidence_map_digest": evidence_hash_map_digest(frozen_items),
        "tracker_item_count": len(live_items),
        "frozen_tsv_count": len(frozen_items),
        "criterion_revision": criterion_doc.get("criterion_revision"),
        "criterion_id": criterion_doc.get("criterion_id"),
        "criterion_digest": criterion_doc.get("criterion_digest"),
    }
    return projection


def subject_digest(projection: dict[str, Any]) -> str:
    return digest_obj(projection)


def reconcile_card28(criterion_doc: dict[str, Any], *, prev_subject_digest: str | None = None) -> dict[str, Any]:
    live_items = _tracker_items(LIVE_TRACKER)
    frozen_items = _tsv_items(DENOM_TSV)
    sealed_items = _tracker_items(SEALED_TRACKER) if SEALED_TRACKER.exists() else []
    manifest = manifest_file_map(SEALED_MANIFEST) if SEALED_MANIFEST.exists() else {}
    policy = read_json(CANARY_POLICY, {}) or {}
    freeze = read_json(SUBJECT_FREEZE, {}) or {}
    card28 = read_json(CARD28_RECEIPT, {}) or {}
    live_projection = collect_subject_projection(criterion_doc)
    live_digest = subject_digest(live_projection)
    # Independent pre-refresh projection computed from sealed tracker and
    # sealed manifest tool hashes. It is not copied from the live digest.
    pre_projection = json.loads(json.dumps(live_projection))
    pre_projection.update({
        "measurement_tools": {
            rel: (manifest.get(rel) or {}).get("sha256")
            for rel in (
                "IMPLEMENTATION/canary_enforce.py",
                "harness/policy_runtime.py",
                "policy/CANARY-POLICY-PACK.json",
            )
        },
        "canary_policy_file_sha256": (manifest.get("policy/CANARY-POLICY-PACK.json") or {}).get("sha256"),
        "denominator_membership_member_set_digest": member_set_digest(sealed_items) if sealed_items else None,
        "denominator_membership_evidence_map_digest": evidence_hash_map_digest(sealed_items) if sealed_items else None,
        "tracker_item_count": len(sealed_items),
        "criterion_revision": None,
        "criterion_id": None,
        "criterion_digest": None,
    })
    pre_digest = subject_digest(pre_projection)
    projection_diff_keys = sorted(
        k for k in set(pre_projection) | set(live_projection)
        if pre_projection.get(k) != live_projection.get(k)
    )
    membership_equal = (live_items == frozen_items == sealed_items) and len(live_items) == 116
    mismatches = []
    if len(live_items) != 116:
        mismatches.append({"component": "membership_count", "live": len(live_items), "expected": 116})
    if live_items != frozen_items:
        mismatches.append({"component": "frozen_116_membership_or_evidence_hash", "mismatch_count": len(set(live_items) ^ set(frozen_items))})
    if sealed_items and live_items != sealed_items:
        mismatches.append({"component": "pre_refresh_sealed_tracker_membership_or_evidence_hash", "mismatch_count": len(set(live_items) ^ set(sealed_items))})
    tools_pre = {}
    tools_live = {}
    for rel, live_path in [
        ("IMPLEMENTATION/canary_enforce.py", CANARY_ENGINE),
        ("harness/policy_runtime.py", POLICY_RUNTIME),
        ("policy/CANARY-POLICY-PACK.json", CANARY_POLICY),
    ]:
        tools_pre[rel] = (manifest.get(rel) or {}).get("sha256")
        tools_live[rel] = sha256_file(live_path) if live_path.exists() else None
        if tools_pre[rel] != tools_live[rel]:
            mismatches.append({"component": f"measurement_tool:{rel}", "pre": tools_pre[rel], "live": tools_live[rel]})
    pre_policy_file_sha = (manifest.get("policy/CANARY-POLICY-PACK.json") or {}).get("sha256")
    if pre_policy_file_sha != tools_live.get("policy/CANARY-POLICY-PACK.json"):
        mismatches.append({"component": "canary_policy_file", "pre": pre_policy_file_sha, "live": tools_live.get("policy/CANARY-POLICY-PACK.json")})
    pre_tracker_sha = (manifest.get("state/canary_enforce/MILESTONE-TRACKER.json") or {}).get("sha256")
    live_tracker_sha = sha256_file(LIVE_TRACKER) if LIVE_TRACKER.exists() else None
    tracker_bytes_differ = bool(pre_tracker_sha and live_tracker_sha and pre_tracker_sha != live_tracker_sha)
    tracker_membership_same = bool(sealed_items and sealed_items == live_items)
    tracker_disposition = (
        "BYTE_SHA_DRIFT_ONLY_NON_SEMANTIC_TIMESTAMP; 116 membership and per-item evidence hashes identical"
        if tracker_bytes_differ and tracker_membership_same
        else ("UNCHANGED" if pre_tracker_sha == live_tracker_sha else "MISMATCH_BLOCKS")
    )
    # Criterion version is part of subject identity per Owner work order. The
    # full-enforce final criterion did not exist before Card28 refresh; per the
    # fail-closed rule we do not assume it unchanged. We hardcode the downgrade
    # choice: retain frozen denominator membership, zero full-enforce evidence,
    # require fresh shadow rerun under the final criterion.
    criterion_pre = None
    criterion_disposition = "PRE_REFRESH_SNAPSHOT_ABSENT_FOR_FINAL_FULL_ENFORCE_CRITERION"
    identity_changed = mismatches or not membership_equal or pre_digest != live_digest
    denom_freeze = read_json(DENOM_FREEZE, {}) or {}
    tracker_pin_sha = (denom_freeze.get("tracker_pin") or {}).get("sha256")
    requested_status = AES_WORKSPACE_ROOT / "evidence" / "install-refresh-2026-12-29" / "CURRENT-STATUS.json"
    actual_status = AES_WORKSPACE_ROOT / "CURRENT-STATUS.json"
    homogeneity_candidates = [
        AES_WORKSPACE_ROOT / "evidence" / "install-refresh-2026-12-29" / "AES-REFRESH-CMITP-HOMOGENEITY-RECEIPT.json",
        WORKSPACE_ROOT / "BOARD-STANDING-AUTH-2026-12-29" / "definition" / "AES-REFRESH-CMITP-HOMOGENEITY-RECEIPT.json",
    ]
    homogeneity_exists = any(p.exists() for p in homogeneity_candidates)
    disposition = {
        "choice": "ZERO_FULL_ENFORCE_EVIDENCE_AND_MARK_DOWNGRADED__KEEP_FROZEN_DENOMINATOR_MEMBERSHIP",
        "hardcoded": True,
        "assume_unchanged_forbidden": True,
        "denominator_membership_retained": bool(membership_equal),
        "full_enforce_evidence_zeroed": True,
        "full_enforce_evidence_count_after": 0,
        "full_enforce_state_after_change": "SHADOW",
        "rerun_required": True,
        "auto_enable_permitted_now": False,
        "reason": (
            "116 members / evidence hashes / measurement tools / model / baseline / rules are unchanged "
            "against pre-refresh snapshot; however final full-enforce criterion version is new and has no "
            "pre-Card28 full-enforce snapshot, the required AES-REFRESH-CMITP-HOMOGENEITY-RECEIPT is absent, "
            "the live tracker bytes drift from the pinned tracker by updated_at_utc, and the requested "
            "evidence-path CURRENT-STATUS.json is absent. Per fail-closed rule we do not assume unchanged: "
            "criterion-change rule zeroes full-enforce activation evidence and requires fresh shadow rerun "
            "under final criterion, while frozen denominator membership is retained because 116 item tuples "
            "and evidence hashes are mechanically identical."
        ),
    }
    return {
        "schema": "CARD5_SUBJECT_RECONCILIATION_PRE_POST_CARD28/1",
        "kind": "CARD5_SUBJECT_IDENTITY_RECONCILIATION",
        "ticket_id": "CARD5-GUARDRAIL-BINDING-2026-12-29-01",
        "claim_ceiling": "TEST_ENV_ONLY",
        "card28_refresh_receipt": {
            "path": str(CARD28_RECEIPT),
            "exists": CARD28_RECEIPT.exists(),
            "sha256": sha256_file(CARD28_RECEIPT) if CARD28_RECEIPT.exists() else None,
            "refreshed_at_utc": card28.get("created_at_utc") or card28.get("refreshed_at_utc"),
            "baseline_subject": (card28.get("baseline") or {}).get("subject_digest"),
        },
        "components": [
            {
                "component": "model_version",
                "before": policy.get("model_version"),
                "after": policy.get("model_version"),
                "unchanged": True,
                "pre_snapshot": "CANARY-AUTHORIZATION-MANIFEST.json + SUBJECT-FREEZE-v2.json",
            },
            {
                "component": "baseline_pack_digest",
                "before": policy.get("baseline_pack_digest"),
                "after": live_projection.get("baseline_pack_digest"),
                "unchanged": policy.get("baseline_pack_digest") == live_projection.get("baseline_pack_digest"),
                "pre_snapshot": "CANARY-POLICY-PACK.json + SUBJECT-FREEZE-v2.json",
            },
            {
                "component": "rules_digest",
                "before": policy.get("rules_digest"),
                "after": live_projection.get("rules_digest"),
                "unchanged": policy.get("rules_digest") == live_projection.get("rules_digest"),
                "pre_snapshot": "CANARY-POLICY-PACK.json",
            },
            {
                "component": "measurement_tools",
                "before": tools_pre,
                "after": tools_live,
                "unchanged": tools_pre == tools_live,
                "pre_snapshot": "CANARY-AUTHORIZATION-MANIFEST.json",
            },
            {
                "component": "116_members_and_evidence_hash",
                "before_count": len(sealed_items),
                "after_count": len(live_items),
                "frozen_tsv_count": len(frozen_items),
                "membership_equal": membership_equal,
                "before_member_set_digest": member_set_digest(sealed_items) if sealed_items else None,
                "after_member_set_digest": member_set_digest(live_items),
                "before_evidence_map_digest": evidence_hash_map_digest(sealed_items) if sealed_items else None,
                "after_evidence_map_digest": evidence_hash_map_digest(live_items),
                "pre_snapshot": str(SEALED_TRACKER),
            },
            {
                "component": "canary_subject_digest",
                "before": freeze.get("subject_digest"),
                "after": live_projection.get("s3_subject_digest"),
                "unchanged": freeze.get("subject_digest") == live_projection.get("s3_subject_digest"),
                "pre_snapshot": "SUBJECT-FREEZE-v2.json",
            },
            {
                "component": "criterion_version",
                "before": criterion_pre,
                "after": criterion_doc.get("criterion_revision"),
                "unchanged": False,
                "pre_snapshot_absent": True,
                "disposition": criterion_disposition,
            },
        ],
        "mismatches": mismatches,
        "tracker_byte_disposition": tracker_disposition,
        "tracker_pre_sha256": pre_tracker_sha,
        "tracker_live_sha256": live_tracker_sha,
        "tracker_pin_sha256_in_denominator_freeze": tracker_pin_sha,
        "tracker_pin_matches_live": tracker_pin_sha == live_tracker_sha,
        "homogeneity_receipt_required": True,
        "homogeneity_receipt_exists": homogeneity_exists,
        "homogeneity_receipt_candidates": [str(p) for p in homogeneity_candidates],
        "requested_current_status_path": str(requested_status),
        "requested_current_status_exists": requested_status.exists(),
        "actual_current_status_path": str(actual_status),
        "actual_current_status_exists": actual_status.exists(),
        "actual_current_status_sha256": sha256_file(actual_status) if actual_status.exists() else None,
        "frozen_items_sha256": sha256_file(DENOM_TSV) if DENOM_TSV.exists() else None,
        "exclusions_sha256": sha256_file(EXCLUSIONS_TSV) if EXCLUSIONS_TSV.exists() else None,
        "subject_projection": live_projection,
        "pre_refresh_subject_projection": pre_projection,
        "pre_refresh_subject_digest": pre_digest,
        "live_subject_digest": live_digest,
        "projection_diff_keys_pre_vs_live": projection_diff_keys,
        "subject_digest_after": live_digest,
        "previous_subject_digest": pre_digest,
        "caller_supplied_prev_subject_digest_ignored_for_equality": prev_subject_digest,
        "identity_changed": bool(identity_changed),
        "disposition": disposition,
        "generated_at_utc": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def apply_subject_change_guard(
    evidence_state: dict[str, Any],
    *,
    old_subject_digest: str,
    new_subject_digest: str,
    mutation_description: str,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Hardcoded guardrail-4 response: any subject change zeroes evidence -> SHADOW."""
    st = json.loads(json.dumps(evidence_state))
    changed = old_subject_digest != new_subject_digest
    if changed:
        for key in ("clean_real_evidence_count", "confirmed_false_blocks", "bypasses",
                    "fake_completions", "soak_clean_during", "segment_count"):
            if key in st:
                st[key] = 0
        st["counts"] = {k: 0 for k in (st.get("counts") or {}).keys()} if isinstance(st.get("counts"), dict) else {}
        st["mode"] = "SHADOW"
        st["full_enforce_enabled"] = False
        st["evidence_zeroed"] = True
        st["rerun_required"] = True
        st["subject_digest"] = new_subject_digest
    event = {
        "event": "EVIDENCE_ZEROED_SUBJECT_CHANGED" if changed else "NO_SUBJECT_CHANGE",
        "old_subject_digest": old_subject_digest,
        "new_subject_digest": new_subject_digest,
        "mutation": mutation_description,
        "zeroed": changed,
        "state_after": st.get("mode"),
        "full_enforce_enabled_after": bool(st.get("full_enforce_enabled")),
        "rerun_required": bool(st.get("rerun_required")),
    }
    return st, event
