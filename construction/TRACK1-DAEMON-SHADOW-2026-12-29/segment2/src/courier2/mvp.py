from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

from .util import (
    atomic_write_json,
    object_digest,
    parse_utc,
    read_json,
    sha256_prefixed,
    utc_now,
)

CLAIM_CEILING = "TEST_ENV_ONLY"
MVP_CONFIG_REL = "config/mvp-mode.json"
MVP_STATE_REL = "state/mvp-mode.json"

ID_RE = re.compile(r"^[A-Za-z0-9._:@/-]{1,160}$")
BOARD_CARD_RE = re.compile(r"^CARD-[A-Za-z0-9._:-]{1,80}$")
OWNER_APPROVAL_ID_RE = re.compile(r"^OWNER-APPROVAL-[A-Za-z0-9._:-]{1,80}$")
REPLY_ENVELOPE_ID_RE = re.compile(r"^mvpreply_[0-9a-f]{16,64}$")
OWNER_EVENT_SOURCES = {"owner", "owner_verified", "owner_directive"}

BOARD_TERMINAL_STATUSES = {
    "DONE", "NEEDS_FIX", "UNLOCK_NEXT_CARD", "FOLLOWUP_CARD",
}
BOARD_STATUSES = {
    "TODO", "IN_PROGRESS", "BLOCKED", *sorted(BOARD_TERMINAL_STATUSES),
}
REPLY_STATUSES = {"COMPLETED", "NEEDS_FIX", "FAILED", "BLOCKED"}
SCHEDULE_ACTIONS = {
    "CLOSE_CARD", "NEEDS_FIX", "UNLOCK_NEXT_CARD", "OPEN_FOLLOWUP_CARD",
}
SCHEDULE_TO_BOARD_STATUS = {
    "CLOSE_CARD": "DONE",
    "NEEDS_FIX": "NEEDS_FIX",
    "UNLOCK_NEXT_CARD": "UNLOCK_NEXT_CARD",
    "OPEN_FOLLOWUP_CARD": "FOLLOWUP_CARD",
}

_MODE_EVENTS = {"MVP_MODE_ENABLED", "MVP_MODE_DISABLED", "KILL_SWITCH_ACTIVATED"}


class MvpError(RuntimeError):
    pass


class MvpValidationError(MvpError, ValueError):
    def __init__(self, code: str, reason: str):
        super().__init__(f"{code}: {reason}")
        self.code = code
        self.reason = reason


def _parse_payload(row: Mapping[str, Any]) -> dict[str, Any]:
    try:
        raw = row.get("payload_json")
        if raw is None:
            raw = row.get("payload")
        if isinstance(raw, Mapping):
            return dict(raw)
        value = json.loads(str(raw or "{}"))
        return value if isinstance(value, dict) else {}
    except Exception:  # noqa: BLE001
        return {}


def _safe_id(value: Any, *, name: str, pattern: re.Pattern[str]) -> str:
    if (
        not isinstance(value, str)
        or not pattern.fullmatch(value)
        or "/" in value
        or "\\" in value
        or ".." in value
        or "\x00" in value
    ):
        raise MvpValidationError(f"{name.upper()}_INVALID", f"{name} is missing or invalid")
    return value


def _safe_hash(value: Any, *, name: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"(?:sha256:)?[0-9a-f]{64}", value):
        raise MvpValidationError(f"{name.upper()}_INVALID", f"{name} must be sha256 hex")
    return value


def _parse_ts(value: Any, *, name: str) -> datetime:
    dt = parse_utc(value if isinstance(value, str) else None)
    if dt is None:
        raise MvpValidationError(f"{name.upper()}_INVALID", f"{name} must be an ISO-8601 timestamp")
    return dt


def load_mvp_config(root: Path | str | None = None) -> dict[str, Any]:
    if root is None:
        from .config import project_root
        root = project_root()
    path = Path(root) / MVP_CONFIG_REL
    if not path.exists():
        return {
            "schema": "TRACK1-S2-MVP-MODE-CONFIG/1",
            "default_enabled": False,
            "separate_from_activation_gate": True,
            "single_seat": True,
            "max_inflight": 1,
            "owner_approval": {"required_per_dispatch": True, "max_age_seconds": 3600},
            "kill_switch": {"max_dispatch_rejection_ms": 1000},
        }
    data = read_json(path)
    if not isinstance(data, dict):
        raise MvpValidationError("MVP_CONFIG_INVALID", "config must be an object")
    return data


class MvpModeController:
    """Owner-controlled mvp_mode switch, separate from the activation gate.

    The journal is authoritative when attached: mvp_mode is enabled only when
    the latest MVP mode event is an Owner-sourced ``MVP_MODE_ENABLED`` row and
    no kill-switch latch has been recorded afterwards.  A hand-written state
    file alone can never enable the mode.
    """

    def __init__(self, root: Path | str, journal: Any | None = None,
                 config: Mapping[str, Any] | None = None):
        self.root = Path(root)
        self.journal = journal
        self.config = dict(config) if config is not None else load_mvp_config(self.root)
        self.state_path = self.root / MVP_STATE_REL
        self.config_digest = object_digest(self.config)

    def _base_state(self) -> dict[str, Any]:
        return {
            "schema": "TRACK1-S2-MVP-MODE-STATE/1",
            "mvp_mode_enabled": False,
            "enabled": False,
            "kill_switch_latched": False,
            "owner_directive_ref": None,
            "updated_at_utc": None,
            "last_event_id": None,
            "last_seq": None,
            "source_projection": "DEFAULT_DISABLED",
            "config_digest": self.config_digest,
            "activation_gate_separate": True,
            "activation_gate_not_claimed_passed": True,
        }

    def _project_from_journal(self) -> dict[str, Any]:
        state = self._base_state()
        state["source_projection"] = "JOURNAL_PROJECTION_DEFAULT_DISABLED"
        if self.journal is None:
            return state
        for row in self.journal.events():
            et = row.get("event_type")
            if et not in _MODE_EVENTS:
                continue
            payload = _parse_payload(row)
            if et == "KILL_SWITCH_ACTIVATED":
                if not (payload.get("mvp") is True or payload.get("scope") == "MVP_MODE"):
                    continue
                state["kill_switch_latched"] = True
                state["mvp_mode_enabled"] = False
                state["enabled"] = False
                state["last_event_id"] = row.get("event_id")
                state["last_seq"] = row.get("seq")
                state["updated_at_utc"] = row.get("ts_utc")
                state["source_projection"] = "JOURNAL_PROJECTION"
                continue
            if et == "MVP_MODE_ENABLED":
                source = str(row.get("source") or "").strip().lower().replace("-", "_")
                if source not in OWNER_EVENT_SOURCES:
                    continue
                state["kill_switch_latched"] = False
                state["mvp_mode_enabled"] = True
                state["enabled"] = True
                state["owner_directive_ref"] = payload.get("owner_directive_ref")
                state["last_event_id"] = row.get("event_id")
                state["last_seq"] = row.get("seq")
                state["updated_at_utc"] = row.get("ts_utc")
                state["source_projection"] = "JOURNAL_PROJECTION"
            elif et == "MVP_MODE_DISABLED":
                state["mvp_mode_enabled"] = False
                state["enabled"] = False
                state["last_event_id"] = row.get("event_id")
                state["last_seq"] = row.get("seq")
                state["updated_at_utc"] = row.get("ts_utc")
                state["source_projection"] = "JOURNAL_PROJECTION"
        return state

    def load_state(self) -> dict[str, Any]:
        if self.journal is not None:
            return self._project_from_journal()
        state = self._base_state()
        state["source_projection"] = "JOURNAL_REQUIRED_FAIL_CLOSED"
        state["state_file_present_ignored"] = self.state_path.exists()
        return state

    def _write_cache(self, state: Mapping[str, Any]) -> None:
        atomic_write_json(self.state_path, dict(state))

    def dispatch_gate(self) -> dict[str, Any]:
        state = self.load_state()
        if self.journal is None:
            return {"allowed": False, "code": "MVP_JOURNAL_REQUIRED",
                    "reason": "journal is authoritative; a state file alone cannot enable mvp_mode",
                    "state": state}
        if self.config.get("separate_from_activation_gate") is not True:
            return {"allowed": False, "code": "MVP_CONFIG_INVALID",
                    "reason": "mvp_mode must stay separate from the activation gate",
                    "state": state}
        if state.get("kill_switch_latched"):
            return {"allowed": False, "code": "MVP_KILL_SWITCH_LATCHED",
                    "reason": "MVP kill switch is latched", "state": state}
        if not state.get("mvp_mode_enabled"):
            return {"allowed": False, "code": "MVP_MODE_DISABLED",
                    "reason": "MVP mode switch is off", "state": state}
        return {"allowed": True, "code": None, "reason": None, "state": state}

    def enable(self, *, owner_directive_ref: str, source: str = "owner_directive") -> dict[str, Any]:
        if self.journal is None:
            raise MvpError("MVP_ENABLE_REQUIRES_JOURNAL")
        ref = _safe_id(owner_directive_ref, name="owner_directive_ref", pattern=ID_RE)
        row = self.journal.append_event(
            "MVP_MODE_ENABLED",
            {
                "mvp": True,
                "mvp_mode_enabled": True,
                "owner_directive_ref": ref,
                "activation_gate_separate": True,
                "activation_gate_not_claimed_passed": True,
                "claim_ceiling": CLAIM_CEILING,
                "config_digest": self.config_digest,
            },
            state="ENABLED",
            source=source,
        )
        state = self.load_state()
        state["last_event_id"] = row.get("event_id")
        state["last_seq"] = row.get("seq")
        state["updated_at_utc"] = row.get("ts_utc")
        self._write_cache(state)
        return state

    def disable(self, *, reason_code: str = "OWNER_DISABLE",
                source: str = "owner_directive") -> dict[str, Any]:
        if self.journal is None:
            raise MvpError("MVP_DISABLE_REQUIRES_JOURNAL")
        code = _safe_id(reason_code, name="reason_code", pattern=ID_RE)
        row = self.journal.append_event(
            "MVP_MODE_DISABLED",
            {"mvp": True, "mvp_mode_enabled": False, "reason_code": code,
             "claim_ceiling": CLAIM_CEILING},
            state="DISABLED",
            source=source,
        )
        state = self.load_state()
        state["last_event_id"] = row.get("event_id")
        state["last_seq"] = row.get("seq")
        state["updated_at_utc"] = row.get("ts_utc")
        self._write_cache(state)
        return state

    def kill_switch(self, reason_code: str = "OWNER_KILL_SWITCH") -> dict[str, Any]:
        if self.journal is None:
            raise MvpError("MVP_KILL_SWITCH_REQUIRES_JOURNAL")
        code = _safe_id(reason_code, name="reason_code", pattern=ID_RE)
        row = self.journal.append_event(
            "KILL_SWITCH_ACTIVATED",
            {
                "mvp": True,
                "scope": "MVP_MODE",
                "mvp_mode_enabled": False,
                "latched": True,
                "reason_code": code,
                "claim_ceiling": CLAIM_CEILING,
            },
            state="KILLED",
            source="kill_switch",
        )
        state = self.load_state()
        state["last_event_id"] = row.get("event_id")
        state["last_seq"] = row.get("seq")
        state["updated_at_utc"] = row.get("ts_utc")
        self._write_cache(state)
        return state


def record_owner_approval(
    journal: Any,
    *,
    work_order_id: str,
    spec_hash: str,
    board_card_id: str,
    owner_approval_id: str,
    owner_approved_at: str,
    owner_directive_ref: str,
    source: str = "owner_directive",
) -> dict[str, Any]:
    wo = _safe_id(work_order_id, name="work_order_id", pattern=ID_RE)
    spec = _safe_hash(spec_hash, name="spec_hash")
    card = _safe_id(board_card_id, name="board_card_id", pattern=BOARD_CARD_RE)
    approval_id = _safe_id(owner_approval_id, name="owner_approval_id", pattern=OWNER_APPROVAL_ID_RE)
    approved_dt = _parse_ts(owner_approved_at, name="owner_approved_at")
    ref = _safe_id(owner_directive_ref, name="owner_directive_ref", pattern=ID_RE)
    normalized_source = str(source or "").strip().lower().replace("-", "_")
    if normalized_source not in OWNER_EVENT_SOURCES:
        raise MvpValidationError("OWNER_APPROVAL_SOURCE_INVALID", "approval source must be owner")
    payload = {
        "mvp": True,
        "work_order_id": wo,
        "spec_hash": spec,
        "board_card_id": card,
        "owner_approved": True,
        "owner_approved_at": owner_approved_at,
        "owner_approval_id": approval_id,
        "owner_directive_ref": ref,
        "approval_scope": "SINGLE_DISPATCH",
        "claim_ceiling": CLAIM_CEILING,
    }
    return journal.append_event(
        "MVP_OWNER_APPROVAL",
        payload,
        state="APPROVED",
        spec_hash=spec,
        work_order_id=wo,
        source=normalized_source,
        ts_utc=approved_dt.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
    )


def verify_owner_approval(
    journal: Any,
    *,
    work_order_id: str,
    spec_hash: str,
    board_card_id: str,
    owner_approval_id: str,
    owner_approved_at: str,
    now: datetime | None = None,
    max_age_seconds: int = 3600,
) -> dict[str, Any]:
    now = now or datetime.now(timezone.utc)
    approved_dt = parse_utc(owner_approved_at)
    if approved_dt is None:
        return {"ok": False, "code": "OWNER_APPROVAL_TIME_REQUIRED", "reason": "invalid approval timestamp"}
    rows = list(journal.events())
    consumed_ids: set[str] = set()
    candidates: list[tuple[dict[str, Any], dict[str, Any], str]] = []
    for row in rows:
        payload = _parse_payload(row)
        et = row.get("event_type")
        if et == "DISPATCH_DISPATCHED" and payload.get("owner_approval_id"):
            consumed_ids.add(str(payload.get("owner_approval_id")))
        if et != "MVP_OWNER_APPROVAL":
            continue
        source = str(row.get("source") or "").strip().lower().replace("-", "_")
        candidates.append((row, payload, source))
    matched = []
    for row, payload, source in candidates:
        if source not in OWNER_EVENT_SOURCES:
            continue
        if (
            (row.get("work_order_id") or payload.get("work_order_id")) == work_order_id
            and payload.get("work_order_id") == work_order_id
            and payload.get("spec_hash") == spec_hash
            and payload.get("board_card_id") == board_card_id
            and payload.get("owner_approval_id") == owner_approval_id
            and payload.get("owner_approved") is True
            and payload.get("owner_approved_at") == owner_approved_at
        ):
            matched.append((row, payload))
    if not matched:
        same_id = [
            (row, payload) for row, payload, _ in candidates
            if payload.get("owner_approval_id") == owner_approval_id
        ]
        if same_id:
            return {"ok": False, "code": "OWNER_APPROVAL_MISMATCH",
                    "reason": "approval record does not match work order/spec/board card/timestamp"}
        return {"ok": False, "code": "OWNER_APPROVAL_REQUIRED",
                "reason": "no Owner approval record in journal"}
    if owner_approval_id in consumed_ids:
        return {"ok": False, "code": "OWNER_APPROVAL_ALREADY_USED",
                "reason": "approval record already bound to a dispatched work order"}
    age = (now - approved_dt).total_seconds()
    if age < -300:
        return {"ok": False, "code": "OWNER_APPROVAL_NOT_YET_VALID",
                "reason": "approval timestamp is in the future"}
    if age > float(max_age_seconds):
        return {"ok": False, "code": "OWNER_APPROVAL_EXPIRED",
                "reason": "approval is older than the allowed per-dispatch window"}
    row, payload = matched[-1]
    return {
        "ok": True,
        "code": None,
        "reason": None,
        "event_id": row.get("event_id"),
        "event_seq": row.get("seq"),
        "owner_approval_id": owner_approval_id,
        "owner_approved_at": owner_approved_at,
        "owner_directive_ref": payload.get("owner_directive_ref"),
    }


def open_mvp_work_orders(journal: Any) -> list[str]:
    held: list[str] = []
    resolved: set[str] = set()
    for row in journal.events():
        et = row.get("event_type")
        payload = _parse_payload(row)
        if payload.get("mvp") is not True:
            continue
        wo = str(row.get("work_order_id") or payload.get("work_order_id") or "")
        if not wo:
            continue
        if et == "DISPATCH_DISPATCHED":
            if wo not in held:
                held.append(wo)
        elif et == "INDETERMINATE_MARKED":
            if wo not in held:
                held.append(wo)
        elif et == "DECISION_PENDING" and payload.get("decision_type") == "DISPATCH":
            if wo not in held:
                held.append(wo)
        elif et == "OUTCOME":
            state = str(row.get("state") or payload.get("outcome") or "").upper()
            if state in {"NOT_APPLIED", "NOT_DISPATCHED_CONFIRMED"}:
                resolved.add(wo)
        elif et == "DISPATCH_RECONCILED":
            resolution = str(payload.get("resolution") or row.get("state") or "").upper()
            if (
                payload.get("release_seat") is True
                or payload.get("not_dispatched_confirmed") is True
                or resolution in {
                    "NOT_DISPATCHED_CONFIRMED",
                    "REFUSED_BEFORE_START_CONFIRMED",
                    "L1_RESOLVED_NOTHING_STARTED",
                    "RELEASED",
                }
            ):
                resolved.add(wo)
        elif et == "MVP_SCHEDULE_UPDATED" and payload.get("schedule_action") in SCHEDULE_ACTIONS:
            resolved.add(wo)
    return [wo for wo in held if wo not in resolved]


def latest_owner_approval(journal: Any, work_order_id: str) -> dict[str, Any] | None:
    latest: dict[str, Any] | None = None
    for row in journal.events():
        if row.get("event_type") != "MVP_OWNER_APPROVAL":
            continue
        payload = _parse_payload(row)
        if payload.get("work_order_id") == work_order_id and payload.get("owner_approved") is True:
            latest = {
                "owner_approved": True,
                "owner_approved_at": payload.get("owner_approved_at"),
                "owner_approval_id": payload.get("owner_approval_id"),
                "owner_approval_event_id": row.get("event_id"),
            }
    return latest


def _add_owner_provenance(
    payload: dict[str, Any],
    *,
    owner_approved: bool | None = None,
    owner_approved_at: str | None = None,
    owner_approval_id: str | None = None,
) -> None:
    if owner_approved is True:
        payload["owner_approved"] = True
        if owner_approved_at:
            payload["owner_approved_at"] = owner_approved_at
        if owner_approval_id:
            payload["owner_approval_id"] = owner_approval_id


def record_board_card_created(
    journal: Any,
    *,
    board_card_id: str,
    work_order_id: str,
    category: str,
    spec_hash: str,
    title_digest: str,
    requested_by: str = "GENERAL_MANAGER",
) -> dict[str, Any]:
    card = _safe_id(board_card_id, name="board_card_id", pattern=BOARD_CARD_RE)
    wo = _safe_id(work_order_id, name="work_order_id", pattern=ID_RE)
    cat = _safe_id(category, name="category", pattern=ID_RE)
    spec = _safe_hash(spec_hash, name="spec_hash")
    tdigest = _safe_hash(title_digest, name="title_digest")
    by = _safe_id(requested_by, name="requested_by", pattern=ID_RE)
    return journal.append_event(
        "MVP_BOARD_CARD_CREATED",
        {
            "mvp": True,
            "board_card_id": card,
            "work_order_id": wo,
            "category": cat,
            "spec_hash": spec,
            "title_digest": tdigest,
            "card_status": "TODO",
            "requested_by": by,
            "owner_approval_required": True,
            "claim_ceiling": CLAIM_CEILING,
        },
        state="TODO",
        spec_hash=spec,
        work_order_id=wo,
    )


def record_dispatch_requested(
    journal: Any,
    *,
    board_card_id: str,
    work_order_id: str,
    category: str,
    spec_hash: str,
    envelope_digest: str,
    requested_by: str = "MUSE_STRUCTURED_REQUEST",
) -> dict[str, Any]:
    card = _safe_id(board_card_id, name="board_card_id", pattern=BOARD_CARD_RE)
    wo = _safe_id(work_order_id, name="work_order_id", pattern=ID_RE)
    cat = _safe_id(category, name="category", pattern=ID_RE)
    spec = _safe_hash(spec_hash, name="spec_hash")
    env_digest = _safe_hash(envelope_digest, name="envelope_digest")
    by = _safe_id(requested_by, name="requested_by", pattern=ID_RE)
    return journal.append_event(
        "MVP_DISPATCH_REQUESTED",
        {
            "mvp": True,
            "board_card_id": card,
            "work_order_id": wo,
            "category": cat,
            "spec_hash": spec,
            "envelope_digest": env_digest,
            "requested_by": by,
            "owner_approval_required": True,
            "claim_ceiling": CLAIM_CEILING,
        },
        state="REQUESTED",
        spec_hash=spec,
        work_order_id=wo,
    )


def record_board_update(
    journal: Any,
    *,
    board_card_id: str,
    work_order_id: str,
    card_status: str,
    reason_code: str,
    dispatch_id: str | None = None,
    owner_approved: bool | None = None,
    owner_approved_at: str | None = None,
    owner_approval_id: str | None = None,
) -> dict[str, Any]:
    card = _safe_id(board_card_id, name="board_card_id", pattern=BOARD_CARD_RE)
    wo = _safe_id(work_order_id, name="work_order_id", pattern=ID_RE)
    if card_status not in BOARD_STATUSES:
        raise MvpValidationError("BOARD_STATUS_INVALID", "card_status is not a known board status")
    code = _safe_id(reason_code, name="reason_code", pattern=ID_RE)
    payload: dict[str, Any] = {
        "mvp": True,
        "board_card_id": card,
        "work_order_id": wo,
        "card_status": card_status,
        "reason_code": code,
        "claim_ceiling": CLAIM_CEILING,
    }
    if dispatch_id:
        payload["dispatch_id"] = str(dispatch_id)[:160]
    _add_owner_provenance(
        payload, owner_approved=owner_approved,
        owner_approved_at=owner_approved_at, owner_approval_id=owner_approval_id,
    )
    return journal.append_event(
        "MVP_BOARD_CARD_UPDATED",
        payload,
        state=card_status,
        dispatch_id=dispatch_id,
        work_order_id=wo,
    )


def record_seat_started(
    journal: Any,
    *,
    board_card_id: str,
    work_order_id: str,
    dispatch_id: str,
    seat_id: str,
    orca_task_id: str,
    orca_dispatch_id: str,
    seat_workdir: str,
    owner_approved: bool | None = None,
    owner_approved_at: str | None = None,
    owner_approval_id: str | None = None,
) -> dict[str, Any]:
    card = _safe_id(board_card_id, name="board_card_id", pattern=BOARD_CARD_RE)
    wo = _safe_id(work_order_id, name="work_order_id", pattern=ID_RE)
    seat = _safe_id(seat_id, name="seat_id", pattern=ID_RE)
    payload = {
        "mvp": True,
        "board_card_id": card,
        "work_order_id": wo,
        "dispatch_id": str(dispatch_id)[:160],
        "seat_id": seat,
        "seat_type": "REAL_MVP_CODEX_SEAT",
        "orca_task_id": str(orca_task_id)[:160],
        "orca_dispatch_id": str(orca_dispatch_id)[:160],
        "seat_workdir_digest": sha256_prefixed(seat_workdir),
        "claim_ceiling": CLAIM_CEILING,
        "llm_agent_started": True,
    }
    _add_owner_provenance(
        payload, owner_approved=owner_approved,
        owner_approved_at=owner_approved_at, owner_approval_id=owner_approval_id,
    )
    return journal.append_event(
        "MVP_SEAT_STARTED", payload, state="STARTED",
        dispatch_id=dispatch_id, work_order_id=wo,
    )


def record_reply_received(
    journal: Any,
    *,
    board_card_id: str,
    work_order_id: str,
    dispatch_id: str,
    reply_envelope_id: str,
    reply_status: str,
    deliverable_paths: list[str],
    deliverable_digest: str,
    result_code: str,
    seat_started_at_utc: str,
    seat_completed_at_utc: str,
    owner_approved: bool | None = None,
    owner_approved_at: str | None = None,
    owner_approval_id: str | None = None,
) -> dict[str, Any]:
    card = _safe_id(board_card_id, name="board_card_id", pattern=BOARD_CARD_RE)
    wo = _safe_id(work_order_id, name="work_order_id", pattern=ID_RE)
    env = _safe_id(reply_envelope_id, name="reply_envelope_id", pattern=REPLY_ENVELOPE_ID_RE)
    if reply_status not in REPLY_STATUSES:
        raise MvpValidationError("REPLY_STATUS_INVALID", "reply_status is not a structured status")
    if not isinstance(deliverable_paths, list) or not deliverable_paths:
        raise MvpValidationError("DELIVERABLE_PATHS_REQUIRED", "deliverable_paths must be a non-empty list")
    norm_paths: list[str] = []
    for raw in deliverable_paths:
        if not isinstance(raw, str) or not raw or raw.startswith(("/", "\\")) or ".." in raw.replace("\\", "/").split("/"):
            raise MvpValidationError("DELIVERABLE_PATH_INVALID", "deliverable path must stay in MVP partition")
        rel = raw.replace("\\", "/")
        if not (rel == "segment2/mvp/work" or rel.startswith("segment2/mvp/work/")):
            raise MvpValidationError("DELIVERABLE_PATH_OUTSIDE_MVP_PARTITION", "deliverable path must be under segment2/mvp/work")
        norm_paths.append(rel)
    digest = _safe_hash(deliverable_digest, name="deliverable_digest")
    code = _safe_id(result_code, name="result_code", pattern=ID_RE)
    started_dt = _parse_ts(seat_started_at_utc, name="seat_started_at_utc")
    completed_dt = _parse_ts(seat_completed_at_utc, name="seat_completed_at_utc")
    if completed_dt < started_dt:
        raise MvpValidationError("REPLY_TIME_ORDER_INVALID", "completed_at is before started_at")
    payload = {
        "mvp": True,
        "board_card_id": card,
        "work_order_id": wo,
        "dispatch_id": str(dispatch_id)[:160],
        "reply_envelope_id": env,
        "reply_status": reply_status,
        "result_code": code,
        "deliverable_paths": norm_paths,
        "deliverable_digest": digest,
        "seat_started_at_utc": seat_started_at_utc,
        "seat_completed_at_utc": seat_completed_at_utc,
        "trust": "untrusted",
        "claim_ceiling": CLAIM_CEILING,
    }
    _add_owner_provenance(
        payload, owner_approved=owner_approved,
        owner_approved_at=owner_approved_at, owner_approval_id=owner_approval_id,
    )
    return journal.append_event(
        "MVP_REPLY_RECEIVED", payload, state=reply_status,
        dispatch_id=dispatch_id, work_order_id=wo,
    )


def reconcile_mvp(
    journal: Any,
    *,
    board_card_id: str,
    work_order_id: str,
    dispatch_id: str,
    task_list_observed: bool,
    dispatch_show_observed: bool,
    dropped: bool,
    recovered: bool,
    requery_source: str,
    owner_approved: bool | None = None,
    owner_approved_at: str | None = None,
    owner_approval_id: str | None = None,
) -> dict[str, Any]:
    card = _safe_id(board_card_id, name="board_card_id", pattern=BOARD_CARD_RE)
    wo = _safe_id(work_order_id, name="work_order_id", pattern=ID_RE)
    source_code = _safe_id(requery_source, name="requery_source", pattern=ID_RE)
    if dropped and not recovered:
        raise MvpValidationError("DROPPED_NOT_RECOVERED", "dropped item must be recovered by read-only requery before reconciliation")
    payload = {
        "mvp": True,
        "board_card_id": card,
        "work_order_id": wo,
        "dispatch_id": str(dispatch_id)[:160],
        "task_list_observed": bool(task_list_observed),
        "dispatch_show_observed": bool(dispatch_show_observed),
        "dropped": bool(dropped),
        "recovered": bool(recovered),
        "dropped_count": 1 if dropped else 0,
        "redispatch_count": 0,
        "requery_source": source_code,
        "reconciliation_mode": "READ_ONLY_REQUERY_TASK_LIST_DISPATCH_SHOW",
        "reconciliation_ok": bool(task_list_observed or dispatch_show_observed or recovered),
        "claim_ceiling": CLAIM_CEILING,
    }
    _add_owner_provenance(
        payload, owner_approved=owner_approved,
        owner_approved_at=owner_approved_at, owner_approval_id=owner_approval_id,
    )
    return journal.append_event(
        "MVP_RECONCILED", payload, state="RECONCILED",
        dispatch_id=dispatch_id, work_order_id=wo,
    )


def record_schedule_update(
    journal: Any,
    *,
    board_card_id: str,
    work_order_id: str,
    schedule_action: str,
    next_board_card_id: str | None = None,
    new_board_card_id: str | None = None,
    owner_approved: bool | None = None,
    owner_approved_at: str | None = None,
    owner_approval_id: str | None = None,
) -> dict[str, Any]:
    card = _safe_id(board_card_id, name="board_card_id", pattern=BOARD_CARD_RE)
    wo = _safe_id(work_order_id, name="work_order_id", pattern=ID_RE)
    if schedule_action not in SCHEDULE_ACTIONS:
        raise MvpValidationError("SCHEDULE_ACTION_INVALID", "schedule_action is not a known action")
    payload: dict[str, Any] = {
        "mvp": True,
        "board_card_id": card,
        "work_order_id": wo,
        "schedule_action": schedule_action,
        "board_status_after": SCHEDULE_TO_BOARD_STATUS[schedule_action],
        "claim_ceiling": CLAIM_CEILING,
    }
    if next_board_card_id is not None:
        payload["next_board_card_id"] = _safe_id(next_board_card_id, name="next_board_card_id", pattern=BOARD_CARD_RE)
    if new_board_card_id is not None:
        payload["new_board_card_id"] = _safe_id(new_board_card_id, name="new_board_card_id", pattern=BOARD_CARD_RE)
    _add_owner_provenance(
        payload, owner_approved=owner_approved,
        owner_approved_at=owner_approved_at, owner_approval_id=owner_approval_id,
    )
    schedule_row = journal.append_event(
        "MVP_SCHEDULE_UPDATED", payload, state=schedule_action, work_order_id=wo,
    )
    board_row = record_board_update(
        journal,
        board_card_id=card,
        work_order_id=wo,
        card_status=SCHEDULE_TO_BOARD_STATUS[schedule_action],
        reason_code=f"SCHEDULE_{schedule_action}",
        owner_approved=owner_approved,
        owner_approved_at=owner_approved_at,
        owner_approval_id=owner_approval_id,
    )
    return {"schedule_event": schedule_row, "board_update_event": board_row}


def compute_and_record_ux_metrics(
    journal: Any,
    *,
    board_card_id: str,
    work_order_id: str,
    owner_approved: bool | None = None,
    owner_approved_at: str | None = None,
    owner_approval_id: str | None = None,
) -> dict[str, Any]:
    card = _safe_id(board_card_id, name="board_card_id", pattern=BOARD_CARD_RE)
    wo = _safe_id(work_order_id, name="work_order_id", pattern=ID_RE)
    rows = [
        r for r in journal.events(work_order_id=wo)
        if _parse_payload(r).get("mvp") is True
    ]
    by_type: dict[str, dict[str, Any]] = {}
    for row in rows:
        by_type.setdefault(str(row.get("event_type")), row)
    approval = by_type.get("MVP_OWNER_APPROVAL")
    dispatched = by_type.get("DISPATCH_DISPATCHED")
    started = by_type.get("MVP_SEAT_STARTED")
    reply = by_type.get("MVP_REPLY_RECEIVED")
    reconcile = by_type.get("MVP_RECONCILED")
    schedule = by_type.get("MVP_SCHEDULE_UPDATED")

    def _dt(row: dict[str, Any] | None, payload_key: str | None = None) -> datetime | None:
        if row is None:
            return None
        if payload_key:
            dt = parse_utc(_parse_payload(row).get(payload_key))
            if dt is not None:
                return dt
        return parse_utc(row.get("ts_utc"))

    approval_ts = _dt(approval, "owner_approved_at")
    dispatched_ts = _dt(dispatched)
    started_ts = _dt(started)
    reply_ts = _dt(reply)
    reconcile_ts = _dt(reconcile)
    schedule_ts = _dt(schedule)

    def _delta(a: datetime | None, b: datetime | None) -> float | None:
        if a is None or b is None:
            return None
        return round(max(0.0, (b - a).total_seconds()), 3)

    reconcile_payload = _parse_payload(reconcile) if reconcile else {}
    metrics = {
        "owner_approval_wait_seconds": _delta(approval_ts, dispatched_ts),
        "dispatch_to_start_latency_seconds": _delta(dispatched_ts, started_ts),
        "reply_latency_seconds": _delta(started_ts or dispatched_ts, reply_ts),
        "reconcile_latency_seconds": _delta(reply_ts, reconcile_ts),
        "schedule_update_latency_seconds": _delta(reconcile_ts, schedule_ts),
        "end_to_end_seconds": _delta(approval_ts, schedule_ts),
        "dropped_count": int(reconcile_payload.get("dropped_count", 0) or 0),
        "redispatch_count": int(reconcile_payload.get("redispatch_count", 0) or 0),
    }
    payload = {
        "mvp": True,
        "board_card_id": card,
        "work_order_id": wo,
        "ux_schema": "TRACK1-S2-MVP-UX-METRICS/1",
        **metrics,
        "claim_ceiling": CLAIM_CEILING,
    }
    _add_owner_provenance(
        payload, owner_approved=owner_approved,
        owner_approved_at=owner_approved_at, owner_approval_id=owner_approval_id,
    )
    event = journal.append_event("MVP_UX_METRICS", payload, state="RECORDED", work_order_id=wo)
    return {"metrics": metrics, "event": event}


def board_projection(journal: Any) -> dict[str, Any]:
    cards: dict[str, dict[str, Any]] = {}
    for row in journal.events():
        et = row.get("event_type")
        payload = _parse_payload(row)
        if payload.get("mvp") is not True:
            continue
        card_id = payload.get("board_card_id")
        if not card_id:
            continue
        if et == "DISPATCH_REJECTED" and card_id not in cards:
            # A rejected probe is an audit event, not a board card.
            continue
        entry = cards.setdefault(card_id, {
            "board_card_id": card_id,
            "work_order_id": payload.get("work_order_id"),
            "card_status": None,
            "owner_approved": False,
            "reply_status": None,
            "schedule_action": None,
            "dispatch_id": None,
            "events": [],
        })
        entry["events"].append(et)
        if et == "MVP_BOARD_CARD_CREATED":
            entry["card_status"] = payload.get("card_status", "TODO")
            entry["category"] = payload.get("category")
            entry["spec_hash"] = payload.get("spec_hash")
        elif et == "MVP_OWNER_APPROVAL":
            entry["owner_approved"] = payload.get("owner_approved") is True
            entry["owner_approved_at"] = payload.get("owner_approved_at")
            entry["owner_approval_id"] = payload.get("owner_approval_id")
        elif et == "MVP_BOARD_CARD_UPDATED":
            entry["card_status"] = payload.get("card_status")
            entry["board_update_reason"] = payload.get("reason_code")
            if payload.get("dispatch_id"):
                entry["dispatch_id"] = payload.get("dispatch_id")
        elif et == "DISPATCH_DISPATCHED":
            entry["dispatch_id"] = payload.get("dispatch_id") or row.get("dispatch_id")
            if entry["card_status"] == "TODO":
                entry["card_status"] = "IN_PROGRESS"
        elif et == "MVP_REPLY_RECEIVED":
            entry["reply_status"] = payload.get("reply_status")
            entry["deliverable_paths"] = payload.get("deliverable_paths")
            entry["deliverable_digest"] = payload.get("deliverable_digest")
        elif et == "MVP_RECONCILED":
            entry["reconciled"] = payload.get("reconciliation_ok") is True
            entry["dropped"] = payload.get("dropped") is True
            entry["recovered"] = payload.get("recovered") is True
        elif et == "MVP_SCHEDULE_UPDATED":
            entry["schedule_action"] = payload.get("schedule_action")
            entry["card_status"] = payload.get("board_status_after")
    return {"schema": "TRACK1-S2-MVP-BOARD-PROJECTION/1", "cards": cards}


def mvp_journal_summary(journal: Any) -> dict[str, Any]:
    counts: dict[str, int] = {}
    mvp_event_count = 0
    board_cards: set[str] = set()
    for row in journal.events():
        payload = _parse_payload(row)
        if payload.get("mvp") is True:
            mvp_event_count += 1
            et = str(row.get("event_type"))
            counts[et] = counts.get(et, 0) + 1
            if payload.get("board_card_id"):
                board_cards.add(str(payload.get("board_card_id")))
    projection = board_projection(journal)
    return {
        "schema": "TRACK1-S2-MVP-JOURNAL-SUMMARY/1",
        "mvp_event_count": mvp_event_count,
        "event_counts": dict(sorted(counts.items())),
        "board_card_count": len(board_cards),
        "open_mvp_work_orders": open_mvp_work_orders(journal),
        "board_projection": projection,
    }
