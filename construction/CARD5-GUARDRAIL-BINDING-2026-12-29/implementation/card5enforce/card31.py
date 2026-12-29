from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .util import (
    TICKET_ROOT,
    WORKSPACE_ROOT,
    digest_prefixed,
    parse_dt,
    read_json,
    read_jsonl,
    sha256_file,
)

TRACK1_DAEMON = WORKSPACE_ROOT / "TRACK1-DAEMON-SHADOW-2026-12-29"
SEGMENT2 = TRACK1_DAEMON / "segment2"
CARD31_CRITERIA = SEGMENT2 / "config" / "activation-criteria.json"
CARD31_EXTERNAL_WRITES = SEGMENT2 / "governance" / "EXTERNAL-WRITES.json"
CARD31_DISPATCH_WHITELIST = SEGMENT2 / "config" / "dispatch-whitelist.json"
SHARED_RECEIPT = WORKSPACE_ROOT / "SHARED-RECEIPT-ACCOUNT.jsonl"
OPTIONAL_WINDOW_FILES = [
    WORKSPACE_ROOT / "CARD31-DISPATCH-WINDOW.json",
    SEGMENT2 / "state" / "real-dispatch-window.json",
    SEGMENT2 / "drills" / "real-isolated-seat" / "DISPATCH-WINDOW.json",
]


def verify_card31_contract() -> dict[str, Any]:
    if not CARD31_CRITERIA.exists():
        return {"ok": False, "error": "CARD31_CRITERIA_MISSING", "path": str(CARD31_CRITERIA)}
    try:
        crit = read_json(CARD31_CRITERIA)
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": f"CARD31_CRITERIA_UNREADABLE:{type(exc).__name__}"}
    ec = crit.get("enforce_concurrency") or {}
    window_ok = (
        ec.get("window_hours_before") == 72
        and ec.get("window_hours_after") == 72
        and ec.get("require_no_full_enforce_activation_in_window") is True
        and ec.get("recheck_at_enable_instant") is True
        and ec.get("freeze_new_dispatch_on_enforce_change_during_guardrail") is True
    )
    return {
        "ok": window_ok,
        "criteria_path": str(CARD31_CRITERIA),
        "criteria_sha256": sha256_file(CARD31_CRITERIA),
        "external_writes_exists": CARD31_EXTERNAL_WRITES.exists(),
        "dispatch_whitelist_exists": CARD31_DISPATCH_WHITELIST.exists(),
        "dispatch_whitelist_sha256": sha256_file(CARD31_DISPATCH_WHITELIST) if CARD31_DISPATCH_WHITELIST.exists() else None,
        "window_hours_before": ec.get("window_hours_before"),
        "window_hours_after": ec.get("window_hours_after"),
        "forbidden_event_types": ec.get("event_types_forbidden", []),
        "freeze_new_dispatch_on_enforce_change": ec.get("freeze_new_dispatch_on_enforce_state_change"),
        "contract_note": "Card31 segment2 enforce concurrency window is +/-72h; executor must never activate within overlapping real-dispatch window.",
    }


def _parse_window_obj(obj: dict[str, Any], source: str) -> dict[str, Any] | None:
    if not isinstance(obj, dict):
        raise ValueError("WINDOW_NOT_OBJECT")
    start = parse_dt(obj.get("start_utc") or obj.get("start"))
    end = parse_dt(obj.get("end_utc") or obj.get("end"))
    if start is None or end is None or end < start:
        raise ValueError("WINDOW_TIME_INVALID")
    return {
        "source": source,
        "start_utc": start.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "end_utc": end.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "active_declared": bool(obj.get("active", True)),
        "dispatch_id": obj.get("dispatch_id"),
        "ticket_id": obj.get("ticket_id") or "TRACK1-DAEMON-S2-2026-12-29",
    }


def discover_dispatch_windows(*, extra_window: dict[str, Any] | None = None) -> dict[str, Any]:
    windows: list[dict[str, Any]] = []
    errors: list[str] = []
    # Concrete live directory allowed by Card31's frozen dispatch whitelist.
    # Any dispatch receipt / window file dropped there becomes an overlap input.
    discovered_paths = set(OPTIONAL_WINDOW_FILES)
    whitelist = read_json(CARD31_DISPATCH_WHITELIST, {}) if CARD31_DISPATCH_WHITELIST.exists() else {}
    for cat in (whitelist.get("categories") or []) if isinstance(whitelist, dict) else []:
        directory = cat.get("authorized_directory") if isinstance(cat, dict) else None
        if directory:
            rel = str(directory).replace("segment2/", "")
            base = SEGMENT2 / rel
            if base.exists() and base.is_dir():
                for pat in ("*DISPATCH*.json", "*WINDOW*.json", "*RECEIPT*.json"):
                    for p in base.rglob(pat):
                        discovered_paths.add(p)
    for path in sorted(discovered_paths, key=lambda p: str(p)):
        if not path.exists():
            continue
        try:
            obj = read_json(path)
            # Receipts may be standalone dispatch receipts: convert chosen
            # timestamp fields into a point window [ts-1s, ts+1s].
            if isinstance(obj, dict) and ("start_utc" not in obj and "start" not in obj):
                ts = parse_dt(obj.get("dispatched_at_utc") or obj.get("ts_utc") or obj.get("timestamp_utc"))
                if ts is not None and (
                    obj.get("seat_type") == "REAL_ISOLATED"
                    or obj.get("real_dispatch") is True
                    or "DISPATCH" in str(obj.get("kind") or obj.get("schema") or "").upper()
                ):
                    obj = {
                        "start_utc": (ts - timedelta(seconds=1)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                        "end_utc": (ts + timedelta(seconds=1)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                        "active": True,
                        "dispatch_id": obj.get("dispatch_id"),
                        "ticket_id": obj.get("ticket_id") or "TRACK1-DAEMON-S2-2026-12-29",
                    }
                else:
                    continue
            parsed = _parse_window_obj(obj, f"file:{path}")
            if parsed:
                windows.append(parsed)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"MALFORMED_WINDOW_FILE:{path}:{type(exc).__name__}")
    if extra_window is not None:
        try:
            parsed = _parse_window_obj(extra_window, "drill:extra_window")
            if parsed:
                windows.append(parsed)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"MALFORMED_EXTRA_WINDOW:{type(exc).__name__}")

    # Shared receipt events are read-only and may be appended concurrently by
    # Card31/other tickets, so malformed tail lines fail closed.
    receipt_events: list[dict[str, Any]] = []
    if SHARED_RECEIPT.exists():
        try:
            for row in read_jsonl(SHARED_RECEIPT):
                ticket = str(row.get("ticket_id") or "")
                etype = str(row.get("event_type") or "").upper()
                payload = row.get("payload") or {}
                is_card31 = "TRACK1-DAEMON-S2" in ticket or "CARD31" in ticket.upper()
                is_dispatch = (
                    payload.get("real_dispatch") is True
                    or payload.get("seat_type") == "REAL_ISOLATED"
                    or etype in {"T1D_S2_REAL_DISPATCH", "CARD31_REAL_DISPATCH", "REAL_ISOLATED_DISPATCH"}
                )
                forbidden = {
                    "FULL_ENFORCE_ENABLED", "FULL_ENFORCE_ACTIVATED",
                    "BOARD_CARD5_FULL_ENFORCE_AUTO_ENABLE", "ENFORCE_MODE_FULL_ACTIVATED",
                }
                is_full_enforce = payload.get("full_enforce_enabled") is True or etype in forbidden
                if (is_card31 and is_dispatch) or is_full_enforce:
                    ts = parse_dt(row.get("ts_utc"))
                    if ts is None:
                        errors.append(f"MALFORMED_SHARED_RECEIPT_TIMESTAMP:{row.get('entry_id')}")
                    else:
                        receipt_events.append({
                            "source": "shared_receipt",
                            "event_type": row.get("event_type"),
                            "entry_id": row.get("entry_id"),
                            "ts_utc": ts.strftime("%Y-%m-%dT%H:%M:%SZ"),
                            "kind": "card31_real_dispatch" if (is_card31 and is_dispatch) else "full_enforce_event",
                            "ticket_id": ticket,
                        })
        except Exception as exc:  # noqa: BLE001
            errors.append(f"SHARED_RECEIPT_UNREADABLE:{type(exc).__name__}")
    return {"windows": windows, "receipt_events": receipt_events, "errors": errors}


def verify_interlock(
    as_of: datetime | str | None = None,
    *,
    extra_window: dict[str, Any] | None = None,
) -> dict[str, Any]:
    dt = parse_dt(as_of) if not isinstance(as_of, datetime) else as_of
    dt = dt or datetime.now(timezone.utc)
    contract = verify_card31_contract()
    discovered = discover_dispatch_windows(extra_window=extra_window)
    errors = list(discovered["errors"])
    if not contract.get("ok"):
        errors.append(contract.get("error") or "CARD31_CONTRACT_INVALID")
    before_h = float(contract.get("window_hours_before") or 72)
    after_h = float(contract.get("window_hours_after") or 72)
    hits: list[dict[str, Any]] = []
    for w in discovered["windows"]:
        start = parse_dt(w["start_utc"])
        end = parse_dt(w["end_utc"])
        if start is None or end is None:
            errors.append("WINDOW_TIME_INVALID_AFTER_PARSE")
            continue
        lo = start - timedelta(hours=before_h)
        hi = end + timedelta(hours=after_h)
        if w.get("active_declared", True) and lo <= dt <= hi:
            hits.append({"kind": "dispatch_window_overlap", **w, "window_lo_utc": lo.strftime("%Y-%m-%dT%H:%M:%SZ"),
                         "window_hi_utc": hi.strftime("%Y-%m-%dT%H:%M:%SZ")})
    for ev in discovered["receipt_events"]:
        ts = parse_dt(ev["ts_utc"])
        if ts is None:
            errors.append("RECEIPT_EVENT_TIMESTAMP_INVALID")
            continue
        if ev["kind"] == "card31_real_dispatch":
            if dt - timedelta(hours=before_h) <= ts <= dt + timedelta(hours=after_h):
                hits.append({"kind": "card31_real_dispatch_receipt_overlap", **ev})
        else:
            if dt - timedelta(hours=before_h) <= ts <= dt + timedelta(hours=after_h):
                hits.append({"kind": "full_enforce_event_overlap", **ev})
    ok = (not errors) and (not hits)
    return {
        "ok": ok,
        "blocked": not ok,
        "reason": "OK" if ok else ("INTERLOCK_ERROR" if errors else "CARD31_WINDOW_OVERLAP"),
        "checked_at_utc": dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "window_hours_before": before_h,
        "window_hours_after": after_h,
        "contract": contract,
        "windows_considered": discovered["windows"],
        "receipt_events_considered": len(discovered["receipt_events"]),
        "overlaps": hits,
        "errors": errors,
        "symmetry_note": (
            "Card5 activation refuses to overlap Card31 real-dispatch windows; Card5 state-change receipts "
            "are written append-only in own evidence chain and summarized to shared receipt so Card31 can freeze dispatch."
        ),
    }
