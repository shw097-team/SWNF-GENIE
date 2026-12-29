"""LAFE full form — seats, quota ledger, four measures, promotion/retirement gates."""

from __future__ import annotations

from .common import TypedRefusal, now_utc, sha256_json

POOLS = {"daily": 55, "checker": 20, "trial": 15, "reserve": 10}
MEASURE_KEYS = ("CAR", "spawn_load_fee", "checker_handling_minutes", "wall_hits")


class SeatRegistry:
    def __init__(self):
        self.seats: dict[str, dict] = {}

    def register(self, seat_id: str, role: str, model: str, read_only: bool, resident: bool = False, status: str = "READY") -> dict:
        if role not in ("SEAT1_BUILDER", "SEAT2_CHECKER", "SEAT3_TAKEOVER"):
            raise TypedRefusal("INVALID_SEAT_ROLE", role)
        if role in ("SEAT2_CHECKER", "SEAT3_TAKEOVER") and not read_only:
            raise TypedRefusal("CHECKER_SEAT_MUST_BE_READ_ONLY", seat_id)
        rec = {
            "seat_id": seat_id, "role": role, "model": model, "read_only": read_only,
            "resident": resident, "status": status, "registered_at_utc": now_utc(),
            "claim_ceiling": "TEST_ENV_ONLY",
        }
        rec["digest"] = "sha256:" + sha256_json(rec)
        self.seats[seat_id] = rec
        return rec

    def get(self, seat_id: str) -> dict:
        if seat_id not in self.seats:
            raise TypedRefusal("SEAT_NOT_FOUND", seat_id)
        return self.seats[seat_id]

    def can_build(self, seat_id: str) -> bool:
        s = self.get(seat_id)
        return s["role"] == "SEAT1_BUILDER" and s["status"] == "READY"

    def can_check(self, seat_id: str) -> bool:
        s = self.get(seat_id)
        return s["role"] in ("SEAT2_CHECKER", "SEAT3_TAKEOVER") and s["read_only"] and s["status"] == "READY"


class QuotaLedger:
    """Paper quota pools. reserve is hard-locked and cannot be borrowed."""

    def __init__(self):
        self.remaining = dict(POOLS)
        self.charges: list[dict] = []

    def charge(self, pool: str, units: int, off_peak: bool = False, work_order_id: str = "", subject_ref: str = "") -> dict:
        if pool not in self.remaining:
            raise TypedRefusal("UNKNOWN_POOL", pool)
        if pool == "reserve":
            raise TypedRefusal("RESERVE_HARD_LOCKED")
        if pool == "trial" and not off_peak:
            raise TypedRefusal("TRIAL_OFF_PEAK_ONLY")
        if not isinstance(units, int) or units <= 0:
            raise TypedRefusal("INVALID_CHARGE_UNITS")
        if self.remaining[pool] < units:
            raise TypedRefusal("QUOTA_EXHAUSTED_429", f"pool={pool} remaining={self.remaining[pool]} units={units}")
        self.remaining[pool] -= units
        rec = {
            "charge_id": f"CHG-{len(self.charges)+1:04d}", "pool": pool, "units": units,
            "off_peak": off_peak, "work_order_id": work_order_id, "subject_ref": subject_ref,
            "remaining_after": self.remaining[pool], "claim_ceiling": "TEST_ENV_ONLY",
            "created_at_utc": now_utc(),
        }
        rec["digest"] = "sha256:" + sha256_json(rec)
        self.charges.append(rec)
        return rec


def validate_measure_four(values: dict) -> dict:
    extra = set(values) - set(MEASURE_KEYS)
    if extra:
        raise TypedRefusal("UNKNOWN_MEASURE_KEYS", ",".join(sorted(extra)))
    missing = set(MEASURE_KEYS) - set(values)
    if missing:
        raise TypedRefusal("MISSING_MEASURE_KEYS", ",".join(sorted(missing)))
    out = {k: values[k] for k in MEASURE_KEYS}
    out["digest"] = "sha256:" + sha256_json(out)
    return out


def promotion_gate(n: int, intercepted_true_defects: int, CAR: float, median_handling_minutes: float, evidence_digest: str = "") -> dict:
    reasons = []
    if n < 20:
        reasons.append(f"N_LT_20:{n}")
    if intercepted_true_defects < 3:
        reasons.append(f"INTERCEPTED_LT_3:{intercepted_true_defects}")
    if CAR > 1.15:
        reasons.append(f"CAR_GT_1_15:{CAR}")
    if median_handling_minutes > 15:
        reasons.append(f"MEDIAN_GT_15:{median_handling_minutes}")
    status = "PASS" if not reasons else "UNKNOWN"
    out = {
        "schema": "GENIEFULL-LAFE-PROMOTION-GATE/1",
        "status": status, "reasons": reasons, "n": n,
        "intercepted_true_defects": intercepted_true_defects, "CAR": CAR,
        "median_handling_minutes": median_handling_minutes,
        "evidence_digest": evidence_digest, "claim_ceiling": "TEST_ENV_ONLY",
        "created_at_utc": now_utc(),
    }
    out["digest"] = "sha256:" + sha256_json(out)
    return out


def retirement_gate(consecutive_failures: int, horizon: int = 3) -> dict:
    retire = consecutive_failures >= horizon
    out = {"retire": retire, "consecutive_failures": consecutive_failures, "horizon": horizon,
           "claim_ceiling": "TEST_ENV_ONLY", "created_at_utc": now_utc()}
    out["digest"] = "sha256:" + sha256_json(out)
    return out
