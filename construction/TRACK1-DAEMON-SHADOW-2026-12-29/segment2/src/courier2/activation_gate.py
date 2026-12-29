from __future__ import annotations

import copy
import hashlib
import hmac
import json
import re
import secrets
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

from .util import (
    atomic_write_json,
    canonical_json,
    file_sha256,
    get_field,
    parse_utc,
    read_json,
    sha256_hex,
    sha256_prefixed,
    utc_now,
)

COMPOSITE = "COMPOSITE_SHADOW"
NARROW = "NARROW_SLICE_ACTIVE"
# Code-anchored pre-registration pin. This value is reviewed as part of the
# source subject and is not read from the writable evidence/state tree.
PINNED_CRITERIA_SHA256 = "2d5a3207fafd17f614610c279c8327ed49b42908b4dbc67466974086714c70ea"
PINNED_PC_SLEEP_REGISTRY_SHA256 = "ef1af92665a45f11bb7eacf62bbdabb4a2997be1f964bb4cdd5cf28596da036e"
MAX_HEARTBEAT_INTERVAL_SECONDS = 300.0
MAX_EVENT_FUTURE_SKEW_SECONDS = 300.0


@dataclass
class GateResult:
    ok: bool
    mode: str
    reason: str
    details: dict[str, Any] = field(default_factory=dict)
    remaining_conditions: list[str] = field(default_factory=list)
    alerts: list[dict[str, Any]] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "mode": self.mode,
            "reason": self.reason,
            "details": self.details,
            "remaining_conditions": self.remaining_conditions,
            "alerts": self.alerts,
        }


def _check_op(op: str, observed: Any, expected: Any) -> bool:
    if op == "eq":
        return observed == expected
    if op == "neq":
        return observed != expected
    if op == "ge":
        return observed is not None and observed >= expected
    if op == "le":
        return observed is not None and observed <= expected
    if op == "in":
        return observed in expected
    return False


def verify_criteria_immutability(root: Path | str, expected_sha256: str | None) -> dict[str, Any]:
    path = Path(root) / "config" / "activation-criteria.json"
    observed = file_sha256(path) if path.exists() else None
    expected = expected_sha256 or PINNED_CRITERIA_SHA256
    opening = Path(root) / "evidence" / "00-SHARED-RECEIPT-OPENING.json"
    opening_pin = None
    try:
        opening_pin = (
            read_json(opening).get("event", {}).get("payload", {}).get("criteria_sha256")
            if opening.exists() else None
        )
    except Exception:
        opening_pin = None
    return {
        "ok": bool(
            observed and expected and observed == expected
            and (opening_pin is None or opening_pin == expected)
        ),
        "observed_sha256": observed,
        "expected_sha256": expected,
        "expected_source": "EXPLICIT_OR_CODE_PIN",
        "opening_pin_sha256": opening_pin,
        "opening_pin_matches": opening_pin == expected if opening_pin is not None else None,
        "path": str(path),
    }


def criteria_matches_pinned_file(root: Path | str, criteria_obj: dict[str, Any],
                                 expected_sha256: str | None = None) -> dict[str, Any]:
    """Bind the executed in-memory criteria object to the pinned file bytes."""
    path = Path(root) / "config" / "activation-criteria.json"
    expected = expected_sha256 or PINNED_CRITERIA_SHA256
    immut = verify_criteria_immutability(root, expected)
    same_content = False
    if path.exists():
        try:
            file_obj = read_json(path)
            same_content = canonical_json(file_obj) == canonical_json(criteria_obj)
        except Exception:
            same_content = False
    return {
        "ok": bool(immut["ok"] and same_content),
        "immutability": immut,
        "in_memory_matches_pinned_file": same_content,
    }


def load_sleep_declarations(root: Path | str) -> list[dict[str, Any]]:
    path = Path(root) / "config" / "pc-sleep-declarations.json"
    if not path.exists():
        return []
    if file_sha256(path) != PINNED_PC_SLEEP_REGISTRY_SHA256:
        # The registry is code-pinned; a locally mutated/forged declaration
        # file is ignored fail-closed.
        return []
    try:
        data = read_json(path)
        entries = data.get("entries") if isinstance(data, dict) else None
        return list(entries) if isinstance(entries, list) else []
    except Exception:
        return []


def _shadow_metrics_body(metrics: dict[str, Any]) -> dict[str, Any]:
    return {
        "expected_events": metrics.get("expected_events", []),
        "heartbeat_samples": metrics.get("heartbeat_samples", []),
        "declared_pc_sleep": metrics.get("declared_pc_sleep", []),
        "unresolved_escalations": metrics.get("unresolved_escalations", []),
    }


def seal_shadow_metrics(
    metrics: dict[str, Any],
    *,
    event_ids: list[str] | None = None,
    chain_ok: bool = True,
    source: str = "DAEMON_JOURNAL",
) -> dict[str, Any]:
    """Attach a projection authentication block for the pure evaluator."""
    out = copy.deepcopy(metrics)
    out["projection"] = {
        "source": source,
        "chain_ok": bool(chain_ok),
        "event_ids": list(event_ids or ["probe-or-test-projection"]),
        "digest": sha256_prefixed(canonical_json(_shadow_metrics_body(out))),
    }
    return out


def shadow_metrics_from_journal(journal: Any, start_utc: str | None = None) -> dict[str, Any]:
    """Build shadow-window metrics exclusively from daemon journal events."""
    if journal is None:
        return {"projection": {"source": "NONE", "chain_ok": False, "event_ids": [], "digest": None}}
    try:
        replay = journal.replay()
        chain_ok = bool(replay.get("chain_ok"))
        rows = journal.events(event_type="SHADOW_WINDOW_OBSERVATION")
    except Exception:
        chain_ok = False
        rows = []
    by_wo: dict[str, dict[str, Any]] = {}
    heartbeat_samples: list[dict[str, Any]] = []
    unresolved: list[dict[str, Any]] = []
    event_ids: list[str] = []
    for row in rows:
        event_ids.append(str(row.get("event_id")))
        try:
            payload = json.loads(row.get("payload_json") or "{}")
        except Exception:
            continue
        for task in payload.get("tasks", []) if isinstance(payload.get("tasks"), list) else []:
            if not isinstance(task, dict):
                continue
            wo = task.get("work_order_id")
            if not isinstance(wo, str) or not wo:
                continue
            by_wo[wo] = {
                "work_order_id": wo,
                "observed": task.get("observed") is True,
                "misclassified": task.get("misclassified") is True,
                "synthetic": task.get("synthetic") is True,
                "source": "ORCA_RECONCILIATION",
                "ts_utc": task.get("ts_utc") or row.get("ts_utc"),
            }
        hb = payload.get("heartbeat_sample")
        if isinstance(hb, dict) and hb.get("ts_utc"):
            heartbeat_samples.append({
                "ts_utc": hb.get("ts_utc"),
                "interval_seconds": hb.get("interval_seconds", 60.0),
            })
        if isinstance(payload.get("unresolved_escalations"), list):
            unresolved.extend(
                e for e in payload["unresolved_escalations"] if isinstance(e, dict)
            )
    metrics = {
        "expected_events": list(by_wo.values()),
        "heartbeat_samples": heartbeat_samples,
        "declared_pc_sleep": [],
        "unresolved_escalations": unresolved,
    }
    return seal_shadow_metrics(
        metrics, event_ids=event_ids, chain_ok=chain_ok, source="DAEMON_JOURNAL"
    )


def verify_card_conditions(
    conditions: list[dict[str, Any]],
    roots: dict[str, Path | str],
    *,
    now: datetime | None = None,
    max_clock_skew_seconds: int = 300,
) -> dict[str, Any]:
    now = now or datetime.now(timezone.utc)
    rows = []
    remaining = []
    for cond in conditions:
        cid = cond["id"]
        if cond.get("root") not in roots:
            rows.append({
                "id": cid, "path": None, "exists": False,
                "sha256_ok": False, "value_ok": False, "fresh": False,
                "ok": False, "error": f"ROOT_KEY_MISSING:{cond.get('root')}",
            })
            remaining.append(cid)
            continue
        root = Path(roots[cond["root"]])
        path = root / cond["path"]
        exists = path.exists()
        actual_sha = file_sha256(path) if exists else None
        sha_ok = bool(actual_sha and actual_sha == cond["sha256"])
        obj: Any = {}
        parse_ok = False
        if exists:
            try:
                obj = read_json(path)
                parse_ok = isinstance(obj, dict)
            except Exception:
                parse_ok = False
        observed = get_field(obj, cond["field"]) if parse_ok else None
        value_ok = parse_ok and _check_op(cond.get("op", "eq"), observed, cond["expected"])
        ts = parse_utc(get_field(obj, cond.get("timestamp_field", ""))) if parse_ok else None
        fresh = False
        age_seconds = None
        if ts is not None and cond.get("max_age_hours") is not None:
            age_seconds = (now - ts).total_seconds()
            fresh = -max_clock_skew_seconds <= age_seconds <= float(cond["max_age_hours"]) * 3600
        row = {
            "id": cid,
            "path": str(path),
            "exists": exists,
            "sha256_ok": sha_ok,
            "observed_sha256": actual_sha,
            "expected_sha256": cond["sha256"],
            "value_ok": value_ok,
            "observed_value": observed,
            "expected": cond["expected"],
            "fresh": fresh,
            "age_seconds": age_seconds,
            "timestamp": ts.isoformat() if ts else None,
            "ok": bool(exists and sha_ok and value_ok and fresh),
        }
        rows.append(row)
        if not row["ok"]:
            remaining.append(cid)
    return {
        "ok": len(remaining) == 0,
        "conditions": rows,
        "remaining_conditions": remaining,
    }


def _merge_intervals(intervals: list[tuple[float, float]]) -> list[tuple[float, float]]:
    clean = sorted((a, b) for a, b in intervals if b > a)
    out: list[tuple[float, float]] = []
    for a, b in clean:
        if not out or a > out[-1][1]:
            out.append((a, b))
        else:
            out[-1] = (out[-1][0], max(out[-1][1], b))
    return out


def _interval_seconds(intervals: list[tuple[float, float]]) -> float:
    return sum(b - a for a, b in intervals)


def evaluate_shadow_window(
    metrics: dict[str, Any],
    criteria: dict[str, Any],
    *,
    now: datetime | None = None,
    sleep_declarations: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Evaluate the pre-registered shadow-window criteria.

    Expected event list is authoritative for the denominator. Synthetic items are
    excluded before de-duplication. Heartbeat coverage excludes only PC sleep
    intervals that carry an explicit declaration reference.
    """
    now = now or datetime.now(timezone.utc)
    sw = criteria["shadow_window"]
    projection = metrics.get("projection") if isinstance(metrics, dict) else None
    if (
        not isinstance(projection, dict)
        or projection.get("source") != "DAEMON_JOURNAL"
        or projection.get("chain_ok") is not True
        or not isinstance(projection.get("event_ids"), list)
        or not projection.get("event_ids")
        or projection.get("digest")
        != sha256_prefixed(canonical_json(_shadow_metrics_body(metrics)))
    ):
        return {
            "ok": False,
            "remaining_conditions": ["SHADOW_METRICS_UNAUTHENTICATED"],
            "projection_ok": False,
        }
    # The pre-registered criteria file is the only source of window start;
    # caller-supplied metrics cannot move the start earlier to satisfy 72h.
    start = parse_utc(sw["start_utc"])
    if start is None:
        return {"ok": False, "remaining_conditions": ["SHADOW_START_INVALID"]}
    if start > now:
        return {"ok": False, "remaining_conditions": ["SHADOW_WINDOW_NOT_STARTED"]}

    expected_events = list(metrics.get("expected_events", []))
    by_wo: dict[str, dict[str, Any]] = {}
    synthetic_excluded = 0
    for event in expected_events:
        syn_flag = event.get("synthetic")
        is_syn = (
            syn_flag is True
            or (isinstance(syn_flag, (int, float)) and not isinstance(syn_flag, bool) and syn_flag == 1)
            or (isinstance(syn_flag, str) and syn_flag.strip().upper() in {
                "TRUE", "1", "YES", "Y", "SYNTHETIC", "SIMULATION", "MOCK", "DRILL",
            })
            or str(event.get("source", "")).upper() in {
                "SYNTHETIC", "SIMULATION", "MOCK", "DRILL", "TEST", "FAKE",
            }
        )
        wid_raw = str(event.get("work_order_id", "")).upper()
        if not is_syn and re.search(
            r"(^|[-_])(SYN|SYNTH|SYNTHETIC)([-_]|$)", wid_raw
        ):
            is_syn = True
        if is_syn:
            synthetic_excluded += 1
            continue
        wo = str(event.get("work_order_id") or "")
        if not wo:
            continue
        # Any observed row supersedes an earlier unobserved duplicate.
        if wo not in by_wo or event.get("observed"):
            by_wo[wo] = event
    denominator = len(by_wo)
    dropped = sorted(
        wo for wo, ev in by_wo.items() if not bool(ev.get("observed"))
    )
    misclassified = sum(
        1 for ev in by_wo.values() if bool(ev.get("misclassified"))
    )

    future_event_count = 0
    for ev in by_wo.values():
        ts = parse_utc(ev.get("ts_utc"))
        if ts is not None and ts > now + timedelta(seconds=MAX_EVENT_FUTURE_SKEW_SECONDS):
            future_event_count += 1
    # The window always ends at the evaluator's current clock; future event
    # timestamps cannot inflate the 72h window.
    window_end = now
    window_hours = max(0.0, (window_end - start).total_seconds() / 3600.0)

    # PC sleep exclusions require an exact declaration recorded in the separate
    # registry; an arbitrary declaration_ref inside metrics is never enough.
    declared_by_id: dict[str, dict[str, Any]] = {}
    for entry in sleep_declarations or []:
        if not isinstance(entry, dict):
            continue
        ref = entry.get("declaration_ref") or entry.get("declaration_id")
        if not isinstance(ref, str) or not ref.strip():
            continue
        if entry.get("recorded") is not True:
            continue
        if str(entry.get("recorded_by", "")).upper() not in {"OWNER", "L1"}:
            continue
        if str(entry.get("source", "")).upper() != "DECLARED_PC_SLEEP":
            continue
        if parse_utc(entry.get("recorded_at_utc")) is None:
            continue
        declared_by_id[ref] = entry
    sleep_intervals: list[tuple[float, float]] = []
    rejected_sleep = 0
    for item in metrics.get("declared_pc_sleep", []):
        ref = item.get("declaration_ref")
        record = declared_by_id.get(ref) if isinstance(ref, str) else None
        if record is None:
            rejected_sleep += 1
            continue
        a = parse_utc(item.get("start_utc"))
        b = parse_utc(item.get("end_utc"))
        ra = parse_utc(record.get("start_utc"))
        rb = parse_utc(record.get("end_utc"))
        if (
            a is None or b is None or b <= a
            or ra is None or rb is None
            or abs((a - ra).total_seconds()) > 1.0
            or abs((b - rb).total_seconds()) > 1.0
            or parse_utc(record.get("recorded_at_utc")) > now
        ):
            rejected_sleep += 1
            continue
        lo = max(a.timestamp(), start.timestamp())
        hi = min(b.timestamp(), window_end.timestamp())
        if hi > lo:
            sleep_intervals.append((lo, hi))
    sleep_merged = _merge_intervals(sleep_intervals)

    hb_intervals: list[tuple[float, float]] = []
    invalid_heartbeat_intervals = 0
    for sample in metrics.get("heartbeat_samples", []):
        ts = parse_utc(sample.get("ts_utc"))
        if ts is None:
            continue
        raw_interval = sample.get("interval_seconds", 60.0)
        try:
            interval = float(raw_interval)
        except (TypeError, ValueError):
            invalid_heartbeat_intervals += 1
            continue
        if interval <= 0 or interval > MAX_HEARTBEAT_INTERVAL_SECONDS:
            invalid_heartbeat_intervals += 1
            continue
        lo = max(ts.timestamp(), start.timestamp())
        hi = min(ts.timestamp() + interval, window_end.timestamp())
        if hi > lo:
            hb_intervals.append((lo, hi))
    hb_merged = _merge_intervals(hb_intervals)
    total_seconds = max((window_end - start).total_seconds(), 1.0)
    active_seconds = max(total_seconds - _interval_seconds(sleep_merged), 1.0)
    # Subtract sleep overlap from covered intervals.
    covered = 0.0
    for a, b in hb_merged:
        overlap = 0.0
        for sa, sb in sleep_merged:
            overlap += max(0.0, min(b, sb) - max(a, sa))
        covered += (b - a) - overlap
    coverage = max(0.0, min(1.0, covered / active_seconds))

    escalations = list(metrics.get("unresolved_escalations", []))
    max_age_hours = 0.0
    for esc in escalations:
        ts = parse_utc(esc.get("ts_utc"))
        if ts is not None:
            max_age_hours = max(max_age_hours, (now - ts).total_seconds() / 3600.0)

    remaining = []
    if denominator < int(sw["min_n"]):
        remaining.append(f"SHADOW_N_LT_{sw['min_n']}")
    if len(dropped) > int(sw["max_dropped"]):
        remaining.append("SHADOW_DROPPED_GT_0")
    if misclassified > int(sw["max_misclassification"]):
        remaining.append("SHADOW_MISCLASSIFICATION_GT_0")
    if window_hours < float(sw["min_window_hours"]):
        remaining.append(f"SHADOW_WINDOW_LT_{sw['min_window_hours']}H")
    if coverage < float(sw["min_heartbeat_coverage"]):
        remaining.append("HEARTBEAT_COVERAGE_LT_0.95")
    if max_age_hours > float(sw["max_unresolved_escalation_age_hours"]):
        remaining.append("UNRESOLVED_ESCALATION_AGING_GT_24H")
    if future_event_count:
        remaining.append("SHADOW_EVENT_TIMESTAMP_IN_FUTURE")
    if invalid_heartbeat_intervals:
        remaining.append("HEARTBEAT_INTERVAL_GT_300S_OR_INVALID")
    if rejected_sleep:
        remaining.append("UNDECLARED_OR_INVALID_PC_SLEEP_EXCLUSION_REJECTED_NOT_COUNTED")

    return {
        "ok": len(remaining) == 0,
        "denominator_n": denominator,
        "dropped": dropped,
        "dropped_count": len(dropped),
        "misclassification_count": misclassified,
        "synthetic_excluded_count": synthetic_excluded,
        "window_hours": window_hours,
        "heartbeat_coverage": coverage,
        "active_seconds": active_seconds,
        "sleep_excluded_seconds": _interval_seconds(sleep_merged),
        "rejected_sleep_exclusions": rejected_sleep,
        "future_event_count": future_event_count,
        "invalid_heartbeat_intervals": invalid_heartbeat_intervals,
        "max_unresolved_escalation_age_hours": max_age_hours,
        "remaining_conditions": remaining,
    }


def _is_full_enforce_activation_event(ev: dict[str, Any]) -> bool:
    """Fail-closed detector for full-enforce enable/activation events.

    Exact names in criteria are always considered. In addition, any event whose
    type or structured payload indicates full-enforce enable/activation is
    treated as forbidden unless it is explicitly an authorization/proposal/
    rollback/disabled record.
    """
    et = str(ev.get("event_type") or "").upper()
    payload = ev.get("payload") if isinstance(ev.get("payload"), dict) else {}
    flat = {k: v for k, v in ev.items() if k not in {"payload"}}
    merged = {**flat, **payload}
    mode_values = [
        str(merged.get(k) or "").strip().upper()
        for k in ("mode", "to_mode", "from_mode", "enforcement_mode", "scope")
    ]
    mode_is_full = any(
        v in {"FULL", "FULL_ENFORCE", "FULL-ENFORCE"} or "FULL_ENFORCE" in v
        for v in mode_values
    )
    disable_tokens = (
        "DISABLE", "DISABLED", "ROLLBACK", "REVOKE", "REJECT", "DENIED",
        "FAILED", "TURNED_OFF", "SWITCH_OFF",
    )
    if any(tok in et for tok in disable_tokens):
        return False
    et_has_enforce = "ENFORCE" in et
    et_canary = any(tok in et for tok in ("CANARY", "LOW_RISK", "LOW-RISK"))
    activation_re = re.compile(
        r"(?:^|_)(ENABLE|ENABLED|ACTIVATE|ACTIVATED|ACTIVATION|TURN_ON|SWITCH_ON|"
        r"SWITCHED|TRANSITION|CHANGED|SET)(?:_|$)"
    )
    activation_named = bool(activation_re.search(et))
    explicit_flag = merged.get("full_enforce_enabled")
    # Event-type activation signals dominate caller-declared payload flags and
    # payload mode/scope narrowing, unless the event itself is canary-scoped.
    if et_has_enforce and not et_canary:
        if activation_named or mode_is_full:
            return True
        if "FULL" in et and ("ENFORCE" in et or "MODE" in et):
            safe_record = any(tok in et for tok in (
                "AUTHORIZ", "PROPOSAL", "CONDITIONAL", "POLICY",
            ))
            if not safe_record:
                return True
    if explicit_flag is True:
        return True
    if mode_is_full and any(tok in et for tok in (
        "ENABLE", "ACTIVATE", "SWITCH", "TRANSITION", "CHANGED",
    )):
        return True
    return False


def enforce_state_snapshot(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Filter to enforce-related events only for guardrail freeze digest."""
    out: list[dict[str, Any]] = []
    for ev in events:
        if not isinstance(ev, dict):
            continue
        et = str(ev.get("event_type") or "").upper()
        payload = ev.get("payload") if isinstance(ev.get("payload"), dict) else {}
        if (
            "ENFORCE" in et
            or "full_enforce_enabled" in payload
            or "full_enforce_enabled" in ev
            or _is_full_enforce_activation_event(ev)
        ):
            out.append(ev)
    return out


def enforce_events_in_window(
    events: list[dict[str, Any]],
    enable_time: datetime,
    criteria: dict[str, Any],
) -> dict[str, Any]:
    ec = criteria["enforce_concurrency"]
    before = timedelta(hours=float(ec["window_hours_before"]))
    after = timedelta(hours=float(ec["window_hours_after"]))
    forbidden_types = {str(x).upper() for x in ec["event_types_forbidden"]}
    hits = []
    for ev in events:
        et = str(ev.get("event_type") or "")
        full = bool(ev.get("full_enforce_enabled")) or et.upper() in forbidden_types
        if not full:
            full = _is_full_enforce_activation_event(ev)
        if not full:
            continue
        ts = parse_utc(ev.get("ts_utc"))
        if ts is None:
            # A malformed full-enforce event is fail-closed.
            hits.append({"event": ev, "reason": "MALFORMED_TIMESTAMP_FAIL_CLOSED"})
            continue
        if enable_time - before <= ts <= enable_time + after:
            hits.append({"event": ev, "reason": "FULL_ENFORCE_WITHIN_+/-72H"})
    return {
        "ok": len(hits) == 0,
        "window_before_hours": float(ec["window_hours_before"]),
        "window_after_hours": float(ec["window_hours_after"]),
        "hits": hits,
        "remaining_conditions": ["FULL_ENFORCE_WITHIN_CONCURRENCY_WINDOW"] if hits else [],
    }


def guardrail_enforce_changed(
    enable_enforce_state_sha256: str | None,
    current_enforce_state_sha256: str | None,
) -> bool:
    return bool(
        enable_enforce_state_sha256
        and current_enforce_state_sha256
        and enable_enforce_state_sha256 != current_enforce_state_sha256
    )


def reconcile_health_ok(
    receipt: dict[str, Any],
    *,
    schema: str = "TRACK1-S2-RECONCILER-OUTPUT/1",
    now: datetime | None = None,
    max_age_seconds: int = 300,
) -> dict[str, Any]:
    now = now or datetime.now(timezone.utc)
    if not isinstance(receipt, dict) or receipt.get("schema") != schema:
        return {"ok": False, "reason": "BAD_OUTPUT_SCHEMA"}
    required = ["expected_count", "observed_count", "dropped_count", "misclassification_count",
                "generated_at_utc", "output_digest"]
    missing = [k for k in required if k not in receipt]
    if missing:
        return {"ok": False, "reason": "BAD_OUTPUT_MISSING_FIELDS", "missing": missing}
    body = {k: v for k, v in receipt.items() if k != "output_digest"}
    if receipt["output_digest"] != sha256_prefixed(json.dumps(
        body, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    )):
        return {"ok": False, "reason": "RECEIPT_CORRUPT_DIGEST_MISMATCH"}
    ts = parse_utc(receipt.get("generated_at_utc"))
    if ts is None:
        return {"ok": False, "reason": "BAD_OUTPUT_TIMESTAMP"}
    age = (now - ts).total_seconds()
    if age < -300 or age > max_age_seconds:
        return {"ok": False, "reason": "EVIDENCE_STALE", "age_seconds": age}
    if int(receipt["dropped_count"]) != 0 or int(receipt["misclassification_count"]) != 0:
        return {"ok": False, "reason": "RECONCILIATION_NOT_ZERO_ERROR"}
    return {"ok": True, "reason": "OK", "age_seconds": age}


def run_reconciler_fault_injected(
    probe: Callable[[str], dict[str, Any]],
    case: str | None,
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Fault-injected reconciler verifier. Any fault retains composite mode."""
    now = now or datetime.now(timezone.utc)
    try:
        if case == "crash":
            raise RuntimeError("INJECTED_RECONCILER_CRASH")
        if case == "timeout":
            raise TimeoutError("INJECTED_RECONCILER_TIMEOUT")
        if case == "bad_output":
            data = {"schema": "WRONG_SCHEMA", "garbage": True}
        elif case == "receipt_corrupt":
            data = dict(probe("ok"))
            data["output_digest"] = "sha256:" + "0" * 64
        elif case == "evidence_stale":
            data = dict(probe("ok"))
            data["generated_at_utc"] = (
                now - timedelta(hours=2)
            ).isoformat(timespec="seconds").replace("+00:00", "Z")
            body = {k: v for k, v in data.items() if k != "output_digest"}
            data["output_digest"] = sha256_prefixed(json.dumps(
                body, sort_keys=True, ensure_ascii=False, separators=(",", ":")
            ))
        else:
            data = probe("ok")
        health = reconcile_health_ok(data, now=now)
    except Exception as exc:  # noqa: BLE001
        health = {"ok": False, "reason": f"RECONCILER_CRASH:TYPE:{type(exc).__name__}"}
    if not health.get("ok"):
        return {
            "ok": False,
            "reconciler_ok": False,
            "mode": COMPOSITE,
            "alert_required": True,
            "fault_case": case,
            "reason": health.get("reason", "RECONCILER_FAULT"),
            "health": health,
            "enabled": False,
        }
    return {
        "ok": True,
        "reconciler_ok": True,
        "mode": None,
        "alert_required": False,
        "fault_case": case,
        "reason": "OK",
        "health": health,
        "enabled": None,
    }


class ActivationGate:
    """Deterministic executor for pre-registered activation criteria."""

    def __init__(
        self,
        root: Path | str,
        criteria: dict[str, Any],
        *,
        journal: Any | None = None,
        notifier: Callable[[dict[str, Any]], None] | None = None,
        state_path: Path | str | None = None,
        expected_criteria_sha256: str | None = None,
        reset_verifier: Callable[[str], bool] | None = None,
    ):
        self.root = Path(root)
        self.criteria = criteria
        self.journal = journal
        self.notifier = notifier
        self.state_path = Path(state_path) if state_path else self.root / "state" / "activation-state.json"
        self.expected_criteria_sha256 = expected_criteria_sha256 or PINNED_CRITERIA_SHA256
        self.reset_verifier = reset_verifier
        self._state_hmac_key = secrets.token_bytes(32)

    def _state_hmac(self, state: dict[str, Any]) -> str:
        body = {
            k: v for k, v in state.items()
            if k not in {"state_digest", "state_hmac"}
        }
        return hmac.new(
            self._state_hmac_key,
            canonical_json(body).encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()

    def load_state(self) -> dict[str, Any]:
        if self.state_path.exists():
            try:
                return read_json(self.state_path)
            except Exception:
                pass
        default = {
            "schema": "TRACK1-S2-ACTIVATION-STATE/1",
            "mode": COMPOSITE,
            "enabled": False,
            "dispatch_frozen": False,
            "guardrail_item_count": 0,
            "kill_switch_armed": True,
        }
        default["state_digest"] = sha256_prefixed(canonical_json(default))
        default["state_hmac"] = self._state_hmac(default)
        return default

    def save_state(self, state: dict[str, Any]) -> None:
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        out = copy.deepcopy(state)
        out.pop("state_digest", None)
        out.pop("state_hmac", None)
        out["state_digest"] = sha256_prefixed(canonical_json(out))
        out["state_hmac"] = self._state_hmac(out)
        atomic_write_json(self.state_path, out)

    def _event(self, event_type: str, payload: dict[str, Any], **kwargs: Any) -> dict[str, Any] | None:
        if self.journal is not None:
            try:
                return self.journal.append_event(event_type, payload, **kwargs)
            except Exception:
                return None
        return None

    def _state_integrity(self, state: dict[str, Any]) -> tuple[bool, list[str]]:
        errors: list[str] = []
        if not isinstance(state, dict):
            return False, ["STATE_NOT_OBJECT"]
        expected_digest = state.get("state_digest")
        body = {
            k: v for k, v in state.items()
            if k not in {"state_digest", "state_hmac"}
        }
        if not isinstance(expected_digest, str) or expected_digest != sha256_prefixed(canonical_json(body)):
            errors.append("STATE_DIGEST_INVALID")
        presented_hmac = state.get("state_hmac")
        if not isinstance(presented_hmac, str) or not hmac.compare_digest(
            presented_hmac, self._state_hmac(state)
        ):
            errors.append("STATE_HMAC_INVALID")
        if self.journal is not None:
            try:
                chain_ok = self.journal.replay().get("chain_ok") is True
            except Exception:
                chain_ok = False
            if not chain_ok:
                errors.append("JOURNAL_CHAIN_INVALID")
        if state.get("mode") == NARROW:
            required = (
                "enabled_at_utc", "category", "target_seats", "guardrail_hours",
                "max_items_before_review", "activation_evidence_digest",
            )
            for field in required:
                if field not in state:
                    errors.append(f"STATE_REQUIRED_FIELD_MISSING:{field}")
            if self.journal is not None:
                event_id = state.get("journal_event_id")
                rows = []
                try:
                    rows = self.journal.events(event_type="ACTIVATION_ENABLED")
                except Exception:
                    rows = []
                match = next((r for r in rows if r.get("event_id") == event_id), None)
                if match is None:
                    errors.append("ACTIVATION_JOURNAL_EVENT_MISSING")
                else:
                    import json as _json
                    try:
                        payload = _json.loads(match.get("payload_json") or "{}")
                    except Exception:
                        payload = {}
                    if (
                        payload.get("category") != state.get("category")
                        or payload.get("target_seats") != state.get("target_seats")
                        or payload.get("enabled_at_utc") != state.get("enabled_at_utc")
                    ):
                        errors.append("ACTIVATION_JOURNAL_EVENT_MISMATCH")
        return len(errors) == 0, errors

    @staticmethod
    def _is_latched(state: dict[str, Any]) -> bool:
        return bool(
            state.get("kill_switch_triggered") is True
            or state.get("dispatch_frozen") is True
            or state.get("end_reason")
        )

    def _notify(self, payload: dict[str, Any]) -> None:
        if self.notifier is not None:
            try:
                self.notifier(payload)
            except Exception:
                pass

    def _persist_composite(self, reason: str, details: dict[str, Any],
                           alerts: list[dict[str, Any]] | None = None) -> GateResult:
        state = self.load_state()
        latched = self._is_latched(state)
        state.update({
            "mode": COMPOSITE,
            "enabled": False,
            "last_evaluated_at_utc": utc_now(),
            "last_reason": reason,
        })
        # Preserve latches; automatic re-evaluation must never clear a kill
        # switch or guardrail rollback.
        state["dispatch_frozen"] = bool(latched)
        self.save_state(state)
        self._event("ACTIVATION_DENIED", {"reason": reason, "mode": COMPOSITE},
                    state="DENIED")
        return GateResult(False, COMPOSITE, reason, details, [], alerts or [])

    def evaluate(
        self,
        *,
        shadow_metrics: dict[str, Any],
        card_roots: dict[str, str],
        tailscale_receipt: dict[str, Any],
        enforce_events: list[dict[str, Any]],
        reconciler_output: dict[str, Any],
        now: datetime | None = None,
        enable_recheck_fn: Callable[[], list[dict[str, Any]]] | None = None,
        sleep_declarations: list[dict[str, Any]] | None = None,
    ) -> GateResult:
        """Evaluate every pre-registered condition; enable only narrow slice."""
        now = now or datetime.now(timezone.utc)
        details: dict[str, Any] = {}
        remaining: list[str] = []
        alerts: list[dict[str, Any]] = []

        binding = criteria_matches_pinned_file(
            self.root, self.criteria, self.expected_criteria_sha256
        )
        details["criteria_immutability"] = binding["immutability"]
        details["criteria_in_memory_binding"] = binding
        if not binding["immutability"]["ok"]:
            remaining.append("CRITERIA_DIGEST_MISMATCH")
        if not binding.get("in_memory_matches_pinned_file"):
            remaining.append("CRITERIA_IN_MEMORY_TAMPERED")

        # Caller-supplied sleep declarations are never authority; only the
        # code-pinned registry file is loaded.
        del sleep_declarations
        sleep_records = load_sleep_declarations(self.root)
        sleep_registry_path = self.root / "config" / "pc-sleep-declarations.json"
        if sleep_registry_path.exists() and file_sha256(sleep_registry_path) != PINNED_PC_SLEEP_REGISTRY_SHA256:
            remaining.append("PC_SLEEP_REGISTRY_DIGEST_MISMATCH")
        if self.journal is not None:
            shadow_source = shadow_metrics_from_journal(self.journal)
            details["shadow_metrics_source"] = "DAEMON_JOURNAL_PROJECTION"
        else:
            shadow_source = shadow_metrics
            details["shadow_metrics_source"] = "CALLER_PROJECTION_REQUIRES_CODE_PIN_TEST_ONLY"
        shadow = evaluate_shadow_window(
            shadow_source, self.criteria, now=now,
            sleep_declarations=sleep_records,
        )
        details["shadow_window"] = shadow
        remaining.extend(shadow.get("remaining_conditions", []))

        c28 = verify_card_conditions(self.criteria["card28_conditions"], card_roots, now=now)
        details["card28"] = c28
        remaining.extend(f"CARD28_{x}" for x in c28["remaining_conditions"])

        c20 = verify_card_conditions(self.criteria["card20_conditions"], card_roots, now=now)
        details["card20"] = c20
        remaining.extend(f"CARD20_{x}" for x in c20["remaining_conditions"])

        # Tailscale evaluator is provided by tailscale.py; keep fail-closed if absent.
        try:
            from .tailscale import evaluate_four_layers
            ts = evaluate_four_layers(tailscale_receipt, self.criteria, now=now)
        except Exception as exc:  # noqa: BLE001
            ts = {
                "ok": False,
                "remaining_conditions": [f"TAILSCALE_EVALUATOR_FAILED:{type(exc).__name__}"],
                "owner_actions": [],
            }
        details["tailscale"] = ts
        remaining.extend(ts.get("remaining_conditions", []))

        health = reconcile_health_ok(reconciler_output, now=now)
        details["reconciler"] = health
        if not health.get("ok"):
            remaining.append(health.get("reason", "RECONCILER_FAULT"))
            alerts.append({
                "type": "RECONCILER_FAULT",
                "reason": health.get("reason", "RECONCILER_FAULT"),
                "mode": COMPOSITE,
            })
            self._event("RECONCILER_FAULT_DETECTED",
                        {"reason": health.get("reason"), "mode": COMPOSITE},
                        state="ALERT")

        # Re-check enforce concurrency at evaluation moment.
        ew = enforce_events_in_window(enforce_events, now, self.criteria)
        details["enforce_concurrency"] = ew
        remaining.extend(ew.get("remaining_conditions", []))

        state = self.load_state()
        state_ok, state_errors = self._state_integrity(state)
        details["state_integrity"] = {"ok": state_ok, "errors": state_errors}
        if not state_ok:
            remaining.append("ACTIVATION_STATE_INTEGRITY_INVALID")
        if "JOURNAL_CHAIN_INVALID" in state_errors:
            # A broken digest chain must hard-freeze with observable latch
            # fields and an alert, not silently fall through as composite.
            state.update({
                "mode": COMPOSITE,
                "enabled": False,
                "dispatch_frozen": True,
                "end_reason": "JOURNAL_CHAIN_INVALID",
                "last_reason": "JOURNAL_CHAIN_INVALID",
            })
            self.save_state(state)
            alerts.append({
                "type": "JOURNAL_CHAIN_INVALID",
                "reason": "JOURNAL_CHAIN_INVALID",
                "mode": COMPOSITE,
                "dispatch_frozen": True,
            })
            self._notify({
                "type": "JOURNAL_CHAIN_INVALID_FREEZE",
                "reason": "JOURNAL_CHAIN_INVALID",
                "mode": COMPOSITE,
            })
            remaining = list(dict.fromkeys(
                remaining + ["ACTIVATION_STATE_INTEGRITY_INVALID", "JOURNAL_CHAIN_INVALID"]
            ))
            res = self._persist_composite(
                "JOURNAL_CHAIN_INVALID",
                {**details, "state_integrity": {"ok": False, "errors": state_errors}},
                alerts,
            )
            res.remaining_conditions = remaining
            return res
        # Kill switch / guardrail rollback latches can never be cleared by a
        # scheduled re-evaluation.
        if self._is_latched(state):
            remaining = list(dict.fromkeys(remaining + [
                "KILL_SWITCH_OR_GUARDRAIL_LATCHED_REQUIRES_OPERATOR_RESET"
            ]))
            res = self._persist_composite(
                "KILL_SWITCH_OR_GUARDRAIL_LATCHED_REQUIRES_OPERATOR_RESET",
                {**details, "latch": {
                    "kill_switch_triggered": state.get("kill_switch_triggered"),
                    "dispatch_frozen": state.get("dispatch_frozen"),
                    "end_reason": state.get("end_reason"),
                }},
                alerts,
            )
            res.remaining_conditions = remaining
            return res
        # If currently active (and integrity-valid), guardrail checks apply.
        if state_ok and state.get("mode") == NARROW:
            return self._evaluate_active_guardrail(
                state, shadow_metrics, enforce_events, now
            )

        if remaining:
            # unique, stable order
            remaining = list(dict.fromkeys(remaining))
            res = self._persist_composite("ACTIVATION_CRITERIA_NOT_ALL_MET", {
                **details,
                "denominator_n": shadow.get("denominator_n", 0),
                "remaining_count": len(remaining),
            }, alerts)
            res.remaining_conditions = remaining
            return res

        # All preconditions passed. The enable-instant recheck must be supplied
        # by a fresh reader (never inferred from this call's input list).
        if enable_recheck_fn is None:
            res = self._persist_composite(
                "ENABLE_INSTANT_RECHECK_NOT_CONFIGURED",
                {**details, "remaining_count": 1}, alerts,
            )
            res.remaining_conditions = ["ENABLE_INSTANT_RECHECK_NOT_CONFIGURED"]
            return res
        try:
            fresh_enforce = enable_recheck_fn()
            if not isinstance(fresh_enforce, list):
                raise TypeError("enable_recheck_fn must return list")
        except Exception as exc:  # noqa: BLE001
            res = self._persist_composite(
                "ENABLE_INSTANT_RECHECK_FAILED",
                {**details, "recheck_error": type(exc).__name__}, alerts,
            )
            res.remaining_conditions = ["ENABLE_INSTANT_RECHECK_FAILED"]
            return res
        fresh_ew = enforce_events_in_window(fresh_enforce, now, self.criteria)
        if not fresh_ew.get("ok"):
            res = self._persist_composite(
                "ENABLE_INSTANT_RECHECK_FULL_ENFORCE_HIT",
                {**details, "fresh_enforce": fresh_ew}, alerts,
            )
            res.remaining_conditions = ["ENABLE_INSTANT_RECHECK_FULL_ENFORCE_HIT"]
            return res

        ns = self.criteria["narrow_slice_first_enable"]
        enabled_at = utc_now()
        activation_evidence_digest = sha256_prefixed(canonical_json({
            "criteria_sha256": self.expected_criteria_sha256,
            "shadow_window": shadow,
            "card28": {"ok": c28.get("ok"), "conditions": c28.get("conditions")},
            "card20": {"ok": c20.get("ok"), "conditions": c20.get("conditions")},
            "tailscale": ts,
            "enforce_events_fresh": fresh_ew,
        }))
        enforce_digest = sha256_prefixed(
            json.dumps(enforce_state_snapshot(fresh_enforce), sort_keys=True, ensure_ascii=False)
        )
        new_state = {
            "schema": "TRACK1-S2-ACTIVATION-STATE/1",
            "mode": NARROW,
            "enabled": True,
            "enabled_at_utc": enabled_at,
            "category": ns["categories"][0],
            "target_seats": list(ns["target_seats"])[:int(ns["max_seats"])],
            "seat_cap": int(ns["max_seats"]),
            "guardrail_hours": float(ns["guardrail_hours"]),
            "max_items_before_review": int(ns["max_items_before_review"]),
            "guardrail_item_count": 0,
            "false_blocks": 0,
            "bypasses": 0,
            "fake_completions": 0,
            "dispatch_frozen": False,
            "kill_switch_armed": True,
            "enforce_state_sha256_at_enable": enforce_digest,
            "enable_instant_recheck_ok": True,
            "activation_evidence_digest": activation_evidence_digest,
            "claim_ceiling": "TEST_ENV_ONLY",
        }
        payload = {
            "mode": NARROW,
            "auto_enabled": True,
            "enabled_at_utc": enabled_at,
            "category": new_state["category"],
            "target_seats": new_state["target_seats"],
            "seat_cap": new_state["seat_cap"],
            "guardrail_hours": new_state["guardrail_hours"],
            "max_items_before_review": new_state["max_items_before_review"],
            "claim_ceiling": "TEST_ENV_ONLY",
            "notify": "REPORT_ONLY",
            "activation_evidence_digest": activation_evidence_digest,
        }
        if self.journal is not None:
            ev = self._event(
                "ACTIVATION_ENABLED", payload, state="NARROW_SLICE_ACTIVE",
                action_id="activation_enable",
            )
            if ev is None:
                res = self._persist_composite(
                    "ACTIVATION_ENABLED_EVENT_APPEND_FAILED",
                    details, alerts,
                )
                res.remaining_conditions = ["ACTIVATION_ENABLED_EVENT_APPEND_FAILED"]
                return res
            new_state["journal_event_id"] = ev.get("event_id")
            new_state["journal_event_hash"] = ev.get("event_hash")
        self.save_state(new_state)
        self._notify({"type": "ACTIVATION_NARROW_SLICE_ENABLED", **payload})
        return GateResult(True, NARROW, "ALL_CRITERIA_PASSED_AUTO_ENABLED_NARROW_SLICE",
                          details, [], alerts)

    def _evaluate_active_guardrail(
        self,
        state: dict[str, Any],
        shadow_metrics: dict[str, Any],
        enforce_events: list[dict[str, Any]],
        now: datetime,
    ) -> GateResult:
        # Enforce state change freezes new dispatch.
        cur_digest = sha256_prefixed(
            json.dumps(enforce_state_snapshot(enforce_events), sort_keys=True, ensure_ascii=False)
        )
        if state.get("enforce_state_sha256_at_enable") != cur_digest:
            state["mode"] = COMPOSITE
            state["enabled"] = False
            state["dispatch_frozen"] = True
            state["freeze_reason"] = "ENFORCE_STATE_CHANGED_DURING_GUARDRAIL"
            state["end_reason"] = "ENFORCE_STATE_CHANGED_DURING_GUARDRAIL"
            self.save_state(state)
            self._event("FROZEN_BY_ENFORCE_CHANGE",
                        {"reason": state["freeze_reason"]}, state="FROZEN")
            return GateResult(False, COMPOSITE,
                              "ENFORCE_STATE_CHANGED_NEW_DISPATCH_FROZEN",
                              {"dispatch_frozen": True, "guardrail": state},
                              ["ENFORCE_STATE_CHANGED_NEW_DISPATCH_FROZEN"], [])

        enabled_at = parse_utc(state.get("enabled_at_utc")) or now
        elapsed_hours = (now - enabled_at).total_seconds() / 3600.0
        if elapsed_hours >= float(state.get("guardrail_hours", 72)):
            # Guardrail period complete: stop narrow slice and require review.
            state["mode"] = COMPOSITE
            state["enabled"] = False
            state["dispatch_frozen"] = True
            state["end_reason"] = "GUARDRAIL_72H_REACHED"
            self.save_state(state)
            self._notify({"type": "NARROW_SLICE_GUARDRAIL_ENDED", "reason": state["end_reason"]})
            return GateResult(False, COMPOSITE, "GUARDRAIL_72H_REACHED_COMPOSITE",
                              {"guardrail": state}, ["NARROW_SLICE_REVIEW_REQUIRED"], [])
        return GateResult(True, NARROW, "NARROW_SLICE_ACTIVE", {"guardrail": state}, [], [])

    def record_item(self, *, false_block: bool = False, bypass: bool = False,
                    fake_completion: bool = False) -> GateResult:
        state = self.load_state()
        ok_state, errs = self._state_integrity(state)
        if not ok_state or state.get("mode") != NARROW or self._is_latched(state):
            return GateResult(False, COMPOSITE, "NOT_IN_NARROW_SLICE", {"state": state}, [], [])
        state["guardrail_item_count"] = int(state.get("guardrail_item_count", 0)) + 1
        state["false_blocks"] = int(state.get("false_blocks", 0)) + int(bool(false_block))
        state["bypasses"] = int(state.get("bypasses", 0)) + int(bool(bypass))
        state["fake_completions"] = int(state.get("fake_completions", 0)) + int(bool(fake_completion))
        if false_block or bypass or fake_completion:
            state.update({
                "mode": COMPOSITE,
                "enabled": False,
                "dispatch_frozen": True,
                "end_reason": "GUARDRAIL_ANOMALY_AUTO_ROLLBACK",
            })
            self.save_state(state)
            payload = {"reason": state["end_reason"], "mode": COMPOSITE,
                       "false_block": false_block, "bypass": bypass,
                       "fake_completion": fake_completion}
            self._event("KILL_SWITCH_ACTIVATED", payload, state="COMPOSITE")
            self._notify({"type": "GUARDRAIL_AUTO_ROLLBACK", **payload})
            return GateResult(False, COMPOSITE, "GUARDRAIL_ANOMALY_AUTO_ROLLBACK",
                              {"guardrail": state}, ["GUARDRAIL_ROLLBACK"], [])
        if state["guardrail_item_count"] >= int(state.get("max_items_before_review", 30)):
            state.update({
                "mode": COMPOSITE,
                "enabled": False,
                "dispatch_frozen": True,
                "end_reason": "FIRST_30_ITEMS_GUARDRAIL_REVIEW",
            })
            self.save_state(state)
            self._notify({"type": "NARROW_SLICE_GUARDRAIL_ENDED",
                          "reason": state["end_reason"]})
            return GateResult(False, COMPOSITE, state["end_reason"],
                              {"guardrail": state}, ["NARROW_SLICE_REVIEW_REQUIRED"], [])
        self.save_state(state)
        return GateResult(True, NARROW, "ITEM_RECORDED", {"guardrail": state}, [], [])

    def can_dispatch(self) -> bool:
        state = self.load_state()
        ok_state, _errors = self._state_integrity(state)
        return bool(
            ok_state
            and state.get("mode") == NARROW
            and state.get("enabled") is True
            and not self._is_latched(state)
        )

    def reset_latch(self, operator_reset_ref: str) -> dict[str, Any]:
        """Explicit operator reset after kill switch/guardrail rollback.

        Never called automatically by evaluate(). Requires an Owner/L1 reference
        and leaves mode COMPOSITE; a subsequent full evaluation must still pass
        every pre-registered condition before any re-enable.
        """
        ref = str(operator_reset_ref or "").strip()
        if not (ref.startswith("OWNER-") or ref.startswith("L1-")):
            return {"ok": False, "code": "OPERATOR_RESET_REFERENCE_REQUIRED"}
        if self.reset_verifier is None or not self.reset_verifier(ref):
            return {"ok": False, "code": "LATCH_RESET_VERIFIER_REQUIRED_OR_REJECTED"}
        state = self.load_state()
        state["kill_switch_triggered"] = False
        state["dispatch_frozen"] = False
        state["end_reason"] = None
        state["mode"] = COMPOSITE
        state["enabled"] = False
        state["last_latch_reset_at_utc"] = utc_now()
        state["last_latch_reset_ref"] = ref
        self.save_state(state)
        self._event("KILL_SWITCH_RESET",
                    {"operator_reset_ref": ref, "mode": COMPOSITE},
                    state="COMPOSITE", source="operator_reset")
        return {"ok": True, "code": "LATCH_RESET_COMPOSITE_REQUIRES_FULL_REEVALUATION"}

    def kill_switch(self, reason: str = "MANUAL_KILL_SWITCH") -> GateResult:
        t0 = time.perf_counter()
        state = self.load_state()
        state.update({
            "mode": COMPOSITE,
            "enabled": False,
            "dispatch_frozen": True,
            "kill_switch_triggered": True,
            "kill_switch_reason": reason,
            "end_reason": "KILL_SWITCH_ACTIVATED",
            "last_kill_switch_at_utc": utc_now(),
        })
        self.save_state(state)
        latency_ms = (time.perf_counter() - t0) * 1000.0
        payload = {"reason": reason, "mode": COMPOSITE, "latency_ms": latency_ms}
        self._event("KILL_SWITCH_ACTIVATED", payload, state=COMPOSITE, action_id="kill_switch")
        self._notify({"type": "KILL_SWITCH_ACTIVATED", **payload})
        ok = latency_ms <= float(self.criteria["kill_switch"]["max_latency_ms"])
        return GateResult(ok, COMPOSITE, "KILL_SWITCH_COMPOSITE",
                          {"latency_ms": latency_ms}, [], [])

    def request_expansion(self, evidence: dict[str, Any]) -> dict[str, Any]:
        if not evidence.get("reverified_from_operational_data"):
            return {
                "ok": False,
                "code": "EXPANSION_REQUIRES_OPERATIONAL_DATA_REVERIFICATION",
                "mode": self.load_state().get("mode"),
            }
        return {
            "ok": False,
            "code": "EXPANSION_REQUIRES_NEW_POST_OPERATIONAL_ATTESTATION",
            "note": "Never auto-expand beyond first narrow slice; re-verify with operational data.",
            "mode": self.load_state().get("mode"),
        }
