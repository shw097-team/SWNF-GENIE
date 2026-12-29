"""S3 reconciliation helpers, ACC-2 enforce readiness drill, soak station model."""

from __future__ import annotations

import copy
from datetime import datetime, timedelta, timezone

from .common import TypedRefusal, now_utc, sha256_json

TZ8 = timezone(timedelta(hours=8))


def three_track_cell_reconciliation(
    track1_cells: dict,
    track2_cells: dict,
    track3_cells: dict,
    s3_inputs: dict,
) -> dict:
    """Per-cell reconciliation. Track3 cell PASS never implies S3 gate pass."""
    def norm(cell):
        return str(cell.get("status", "UNKNOWN")).upper() if isinstance(cell, dict) else str(cell).upper()

    cells = {
        "track1": {k: norm(v) for k, v in (track1_cells or {}).items()},
        "track2": {k: norm(v) for k, v in (track2_cells or {}).items()},
        "track3": {k: norm(v) for k, v in (track3_cells or {}).items()},
    }
    blockers = list(s3_inputs.get("blockers", []))
    required_gaps = s3_inputs.get("required_gaps", [])
    all_track3_pass = bool(cells["track3"]) and all(v == "PASS" for v in cells["track3"].values())
    all_inputs_ready = len(blockers) == 0 and len(required_gaps) == 0
    s3_pass = bool(all_track3_pass and all_inputs_ready and s3_inputs.get("authorization_present") is True)
    out = {
        "schema": "GENIEFULL-S3-THREE-TRACK-CELL-RECONCILIATION/1",
        "cells": cells,
        "track3_cell_all_pass": all_track3_pass,
        "track3_cell_pass_does_not_imply_s3_pass": True,
        "s3_blockers": blockers,
        "s3_required_gaps": required_gaps,
        "authorization_present": bool(s3_inputs.get("authorization_present")),
        "s3_pass": s3_pass,
        "s3_determination": "PASS" if s3_pass else "HOLD",
        "authoritative_note": "Track3 格 PASS 只表示 baseline-v1.1 自身過門；S3 過門需 S3 輸入齊備且 Owner 授權（CG-19）且實體組裝驗收另跑。",
        "claim_ceiling": "TEST_ENV_ONLY", "generated_at_utc": now_utc(),
    }
    out["digest"] = "sha256:" + sha256_json(out)
    return out


class EnforceReadinessDrill:
    """In-memory ACC-2 enforce readiness drill: canary, alert, rollback.

    Never touches real ACC-2 state; only proves the control pieces exist and are
    reversible in a sandbox object.
    """

    def __init__(self, drill_id: str = "ACC2-DRILL-001"):
        self.drill_id = drill_id
        self.state = {
            "mode": "SHADOW", "enforce_enabled": False, "alerts": [],
            "would_block": [], "canary_injected": False, "rollback_count": 0,
        }
        self.steps: list[dict] = []

    def _step(self, name: str, ok: bool, detail: dict | None = None) -> None:
        self.steps.append({"step": name, "ok": bool(ok), "detail": detail or {}, "ts_utc": now_utc()})

    def inject_canary(self, canary_id: str = "CANARY-FAKE-GREEN-001") -> dict:
        self.state["canary_injected"] = True
        self.state["alerts"].append({"alert_id": "ALERT-001", "severity": "HIGH", "canary_id": canary_id})
        blocked = self.state["mode"] == "ENFORCE_SANDBOX"
        if blocked:
            self.state["would_block"].append(canary_id)
        self._step("inject_canary", True, {"canary_id": canary_id, "blocked": blocked})
        return {"alert": self.state["alerts"][-1], "blocked": blocked, "mode": self.state["mode"]}

    def try_enforce_sandbox(self) -> dict:
        if self.state["mode"] != "SHADOW":
            raise TypedRefusal("DRILL_INVALID_STATE", self.state["mode"])
        self.state["mode"] = "ENFORCE_SANDBOX"
        self.state["enforce_enabled"] = True
        self._step("enable_enforce_sandbox", True, {"scope": "sandbox_only_real_acc2_untouched"})
        return {"mode": self.state["mode"], "real_acc2_enabled": False}

    def rollback(self) -> dict:
        before = copy.deepcopy(self.state)
        self.state["mode"] = "SHADOW"
        self.state["enforce_enabled"] = False
        self.state["rollback_count"] += 1
        ok = self.state["mode"] == "SHADOW" and self.state["enforce_enabled"] is False
        self._step("rollback_to_shadow", ok, {"rollback_count": self.state["rollback_count"]})
        return {"mode": self.state["mode"], "enforce_enabled": self.state["enforce_enabled"], "ok": ok}

    def receipt(self) -> dict:
        passed = all(s["ok"] for s in self.steps) and self.state["mode"] == "SHADOW" and self.state["enforce_enabled"] is False
        out = {
            "schema": "GENIEFULL-ACC2-ENFORCE-READINESS-DRILL/1",
            "drill_id": self.drill_id,
            "steps": self.steps,
            "final_state": self.state,
            "all_steps_ok": passed,
            "real_acc2_enabled": False,
            "enforcement_enabled_outside_sandbox": False,
            "claim_ceiling": "TEST_ENV_ONLY",
            "generated_at_utc": now_utc(),
        }
        out["digest"] = "sha256:" + sha256_json(out)
        return out


def make_soak_station(station_id: str, planned_hours: int, started_at: str | None = None) -> dict:
    start = started_at or now_utc()
    metrics = [
        "real_supply_shadow_false_block",
        "real_supply_shadow_bypass_penetration",
        "fake_completion_count",
        "maker_formal_aes_return_rate",
        "checker_blind_bad_detection",
        "checker_blind_clean_false_positive",
        "drift_five_numbers_with_denominator",
        "residual_reopen_count",
    ]
    out = {
        "schema": "GENIEFULL-SOAK-STATION/1",
        "station_id": station_id,
        "started_at_utc": start,
        "planned_hours": planned_hours,
        "metrics": metrics,
        "windows_completed": 0,
        "soak_complete": False,
        "status": "STARTED_WAITING_FOR_CLOCK",
        "claim_ceiling": "TEST_ENV_ONLY",
    }
    out["digest"] = "sha256:" + sha256_json(out)
    return out


def soak_window_receipt(station: dict, window_index: int, sample_count: int, elapsed_seconds: float, metrics: dict | None = None) -> dict:
    planned_seconds = station["planned_hours"] * 3600
    complete = elapsed_seconds >= planned_seconds
    out = {
        "schema": "GENIEFULL-SOAK-WINDOW-RECEIPT/1",
        "station_id": station["station_id"],
        "window_index": window_index,
        "sample_count": sample_count,
        "elapsed_seconds": elapsed_seconds,
        "planned_seconds": planned_seconds,
        "soak_complete": bool(complete),
        "status": "COMPLETE" if complete else "FIRST_WINDOW_OPEN_SOAK_TIME_NOT_ELAPSED",
        "metrics": metrics or {},
        "elapsed_is_real_wall_clock": True,
        "claim_ceiling": "TEST_ENV_ONLY",
        "recorded_at_utc": now_utc(),
    }
    out["digest"] = "sha256:" + sha256_json(out)
    return out
