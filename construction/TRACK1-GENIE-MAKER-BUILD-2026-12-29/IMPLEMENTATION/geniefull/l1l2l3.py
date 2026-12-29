"""L1/L2/L3 full-form bodies and thin→full migration."""

from __future__ import annotations

from .common import TypedRefusal, canonical_json, now_utc, sha256_json


class L1Projection:
    """L1 single-entry append-only projection; projection is not the ledger."""

    def __init__(self):
        self.events: list[dict] = []

    def append(self, event: dict) -> dict:
        rec = dict(event)
        rec.setdefault("seq", len(self.events) + 1)
        rec["digest"] = "sha256:" + sha256_json(rec)
        self.events.append(rec)
        return rec

    def project(self) -> dict:
        ordered = sorted(self.events, key=lambda e: e["seq"])
        body = {
            "schema": "GENIEFULL-L1-PROJECTION/1",
            "event_count": len(ordered),
            "ledger_head_digest": ordered[-1]["digest"] if ordered else None,
            "events": [{"seq": e["seq"], "type": e.get("type"), "digest": e["digest"]} for e in ordered],
            "authoritative": False,
            "claim_ceiling": "TEST_ENV_ONLY",
        }
        body["projection_digest"] = "sha256:" + sha256_json(body)
        return body


class L2Dispatcher:
    """L2 only splits ticket-level/seat-level work; never dispatches AES internals."""

    FORBIDDEN_MARKERS = ("aes_internal", "AES_internal", "policy_engine_internal", "gate_internal")

    def dispatch(self, work_order: dict, seats: list[str]) -> dict:
        scope = str(work_order.get("scope", "")) + " " + str(work_order.get("command", ""))
        for marker in self.FORBIDDEN_MARKERS:
            if marker in scope:
                raise TypedRefusal("L2_CANNOT_DISPATCH_AES_INTERNALS", marker)
        if not seats:
            raise TypedRefusal("NO_SEATS")
        d = {
            "schema": "GENIEFULL-L2-DISPATCH/1",
            "work_order_id": work_order.get("work_order_id"),
            "seats": list(seats),
            "split_level": "TICKET_OR_SEAT_ONLY",
            "can_judge_completion": False,
            "claim_ceiling": "TEST_ENV_ONLY",
            "created_at_utc": now_utc(),
        }
        d["digest"] = "sha256:" + sha256_json(d)
        return d


class L3Checker:
    """L3 checker seat: four-way verdict normalisation, C2 coverage, takeover recheck."""

    VALID = ("PASS", "FAIL", "UNKNOWN", "NOT_RUN")

    def normalise(self, raw: str) -> str:
        v = str(raw or "NOT_RUN").upper()
        if v in ("SUPPORTED", "PASS", "TRUE", "OK"):
            return "PASS"
        if v in ("UNSUPPORTED", "REJECT", "FAIL", "FALSE"):
            return "FAIL"
        if v in ("UNKNOWN", "UNVERIFIED", "INCONCLUSIVE"):
            return "UNKNOWN"
        return "NOT_RUN"

    def c2_first_show_coverage(self, records: list[dict]) -> dict:
        """C2: first-show/countersign manifest coverage factual claim."""
        if not records:
            return {"status": "UNKNOWN", "covered": 0, "total": 0, "coverage": None,
                    "reason": "NO_RECORDS", "claim_ceiling": "TEST_ENV_ONLY"}
        covered = sum(
            1 for r in records
            if r.get("first_show_recorded") is True and r.get("countersign_recorded") is True
            and r.get("manifest_digest")
        )
        coverage = covered / len(records)
        return {
            "status": "PASS" if covered == len(records) else "FAIL",
            "covered": covered, "total": len(records), "coverage": coverage,
            "claim_ceiling": "TEST_ENV_ONLY", "checked_at_utc": now_utc(),
        }

    def takeover_c2_recheck(self, takeover_receipt: dict, c2_claim: dict, records: list[dict]) -> dict:
        """Recheck C2 after a T6/Seat3 takeover; downgrades if takeover was not recorded."""
        takeover_ok = bool(takeover_receipt.get("takeover_recorded") and takeover_receipt.get("trigger_recorded"))
        cov = self.c2_first_show_coverage(records)
        if not takeover_ok:
            return {"status": "UNKNOWN", "reason": "TAKEOVER_NOT_RECORDED", "c2_coverage": cov,
                    "claim_ceiling": "TEST_ENV_ONLY", "checked_at_utc": now_utc()}
        claimed = c2_claim.get("claimed_status")
        if cov["status"] != "PASS":
            status = "FAIL"
            reason = "COVERAGE_INCOMPLETE"
        elif claimed and claimed != "PASS":
            status = "FAIL"
            reason = "CLAIM_UNDERSTATED_OR_MISMATCH"
        else:
            status = "PASS"
            reason = "COVERAGE_FULL_AND_TAKEOVER_RECORDED"
        out = {
            "status": status, "reason": reason, "c2_coverage": cov,
            "takeover_ok": takeover_ok, "claim_ceiling": "TEST_ENV_ONLY",
            "checked_at_utc": now_utc(),
        }
        out["digest"] = "sha256:" + sha256_json(out)
        return out


THIN_TO_FULL_KINDS = {
    "INTENT_CARD": "INTENT_CARD_FULL",
    "SBB": "SBB_ENVELOPE_FULL",
    "HANDOFF": "HANDOFF_A2B_FULL",
    "CONTRACT": "FIVE_FAMILY_CONTRACT_FULL",
    "MEASUREMENT_ROW": "MEASUREMENT_ROW_FULL",
}


def migrate_thin_record(thin: dict) -> dict:
    """Map a Gen1 thin-form artifact to the full-form schema, preserving provenance."""
    kind = thin.get("kind")
    if kind not in THIN_TO_FULL_KINDS:
        raise TypedRefusal("UNKNOWN_THIN_KIND", str(kind))
    out = {
        "schema": "GENIEFULL-THIN-MIGRATION/1",
        "source_kind": kind,
        "target_kind": THIN_TO_FULL_KINDS[kind],
        "source_digest": thin.get("digest") or "sha256:" + sha256_json(thin),
        "thin_payload_preserved": True,
        "thin_payload": thin,
        "migrated_at_utc": now_utc(),
        "claim_ceiling": "TEST_ENV_ONLY",
    }
    out["digest"] = "sha256:" + sha256_json(out)
    return out


def thin_migration_report(records: list[dict]) -> dict:
    migrated, rejected = [], []
    for r in records:
        try:
            migrated.append(migrate_thin_record(r))
        except TypedRefusal as e:
            rejected.append({"record": r, "code": e.code})
    return {
        "schema": "GENIEFULL-THIN-MIGRATION-REPORT/1",
        "input": len(records), "migrated": len(migrated), "rejected": len(rejected),
        "lossless": len(migrated) + len(rejected) == len(records),
        "rejected_detail": rejected, "records": migrated,
        "claim_ceiling": "TEST_ENV_ONLY", "created_at_utc": now_utc(),
    }
