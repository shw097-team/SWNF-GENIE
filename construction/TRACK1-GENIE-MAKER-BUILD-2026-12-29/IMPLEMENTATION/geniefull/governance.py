"""Version governance, flywheel return events, additive candidate build, second-seat gate."""

from __future__ import annotations

from pathlib import Path

from .common import TypedRefusal, now_utc, sha256_json, sha256_text

MAJOR_SURFACES = {"interfaces", "thresholds", "ledger_semantics", "claim_ceiling", "immutability", "ledger_fields", "gate_semantics"}
MINOR_SURFACES = {"concept_add", "concept_delete", "concept_disposition_flip", "consumer_alignment", "conflict_add", "conflict_flip"}
PATCH_SURFACES = {"typo", "punctuation", "locator_format", "non_semantic_note"}


def classify_change(surfaces: list[str]) -> dict:
    """Mechanical change classification; unknown surfaces escalate to MAJOR."""
    s = {str(x).strip().lower() for x in surfaces or []}
    if s & MAJOR_SURFACES:
        cls = "MAJOR"
    elif s & MINOR_SURFACES:
        cls = "MINOR"
    elif s and s <= PATCH_SURFACES:
        cls = "PATCH"
    else:
        cls = "MAJOR"
    return {
        "class": cls, "surfaces": sorted(s),
        "requires_independent_review": True,
        "requires_owner_acceptance": cls == "MAJOR",
        "requires_shared_receipt": True,
        "delete_list_required": "concept_delete" in s or "concept_disposition_flip" in s,
        "claim_ceiling": "TEST_ENV_ONLY", "classified_at_utc": now_utc(),
    }


def validate_flywheel_event(event: dict) -> dict:
    required = ("source_event_id", "subject_digest", "proposed_change", "consumer", "rollback_ref")
    missing = [k for k in required if not event.get(k)]
    if missing:
        raise TypedRefusal("FLYWHEEL_EVENT_INCOMPLETE", ",".join(missing))
    out = {"schema": "GENIEFULL-FLYWHEEL-EVENT/1", **{k: event[k] for k in required},
           "accepted": True, "claim_ceiling": "TEST_ENV_ONLY", "created_at_utc": now_utc()}
    out["digest"] = "sha256:" + sha256_json(out)
    return out


def build_minor_candidate(
    candidate_id: str,
    baseline_version: str,
    baseline_pack_digest: str,
    new_concept: dict,
    provenance: dict,
    flywheel_event: dict,
    rollback_ref: str,
) -> dict:
    """Build an additive minor-version candidate bundle (never edits current baseline)."""
    for k in ("concept_id", "canonical_name", "definition", "consumers", "locator", "source_digest"):
        if not new_concept.get(k):
            raise TypedRefusal("NEW_CONCEPT_FIELDS_REQUIRED", k)
    ev = validate_flywheel_event(flywheel_event)
    cand = {
        "schema": "GENIEFULL-GOVERNANCE-MINOR-CANDIDATE/1",
        "candidate_id": candidate_id,
        "candidate_version": f"{baseline_version}+{candidate_id}",
        "change_class": "MINOR",
        "base_baseline_version": baseline_version,
        "base_pack_digest": baseline_pack_digest,
        "additive_only": True,
        "baseline_bytes_modified": False,
        "new_concept": new_concept,
        "provenance": provenance,
        "flywheel_event": ev,
        "rollback_ref": rollback_ref,
        "delete_list": [],
        "status": "CANDIDATE_PENDING_SECOND_SEAT",
        "claim_ceiling": "TEST_ENV_ONLY",
        "created_at_utc": now_utc(),
    }
    cand["subject_digest"] = "sha256:" + sha256_json(cand)
    return cand


def second_seat_gate(candidate: dict, reviewer: str, verdict: str, blocking: int, majors: int, review_digest: str) -> dict:
    """Only PASS with blocking=0 and major=0 can activate a candidate for the ticket's own ledger."""
    if not reviewer or reviewer in ("track1-main", "builder", "proposer"):
        return {"activated": False, "reason": "REVIEWER_NOT_INDEPENDENT", "claim_ceiling": "TEST_ENV_ONLY"}
    ok = str(verdict).upper() == "PASS" and blocking == 0 and majors == 0
    return {
        "schema": "GENIEFULL-GOVERNANCE-SECOND-SEAT-GATE/1",
        "activated": bool(ok),
        "reason": "PASS" if ok else "BLOCKING_OR_MAJOR_FINDINGS",
        "reviewer": reviewer, "verdict": str(verdict).upper(), "blocking": blocking,
        "majors": majors, "review_digest": review_digest,
        "candidate_subject_digest": candidate.get("subject_digest"),
        "scope": "TRACK1_OWN_LEDGER_ONLY_NOT_CURRENT_BASELINE",
        "current_baseline_modified": False,
        "claim_ceiling": "TEST_ENV_ONLY", "recorded_at_utc": now_utc(),
    }
