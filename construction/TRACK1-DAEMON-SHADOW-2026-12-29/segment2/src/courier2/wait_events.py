from __future__ import annotations

import inspect
import re
from typing import Any

from .util import (
    canonical_json,
    object_digest,
    sha256_hex,
    sha256_prefixed,
    utc_now,
)


SCHEMA_RECEIPT = "TRACK1-S2-WAIT-EVENTS-RECEIPT/1"
SCHEMA_STATUS = "TRACK1-S2-WAIT-EVENTS-STATUS/1"
SCHEMA_DRILL = "TRACK1-S2-WAIT-EVENTS-DRILL/1"

AUTHORITY_SCOPE = "SEGMENT3_PIPELINE_PREBUILT_ONLY"
PREBUILT = True
TAKEOVER_EFFECTIVE = False
MANUAL_PASTE_RETIRED = False
MANUAL_PASTE_ACTIVE = True
SEGMENT3_REQUIRES_OWNER_AUTHORIZATION = True
TRUST_UNTRUSTED = "untrusted"

DEFAULT_READ_ONLY_COMMANDS = ("task-list", "worker-list", "inbox")
ALLOWED_READ_ONLY_COMMANDS = {
    "task-list", "worker-list", "inbox", "status", "dispatch-show",
    "wait-events", "wait_events", "skills-get", "help", "version",
    "read_events", "observe", "poll_events", "wait_events", "poll", "read",
}
MUTATING_COMMANDS = {
    "reply", "check", "ack", "acknowledge", "consume", "dispatch", "deny",
    "deny_prompt", "stop", "worker-stop", "cancel", "approve", "retry",
    "delete", "update", "write", "send", "post", "kill", "resume",
}
OBSERVER_READ_METHODS = ("read_events", "observe", "poll_events", "wait_events", "poll", "read")

_STR_DIGEST_RE = re.compile(r"^(?:sha256:)?[0-9a-fA-F]{64}$")
_SAFE_ID_RE = re.compile(r"^[A-Za-z0-9_.:/@-]{1,120}$")
_SAFE_STATE_RE = re.compile(r"^[A-Za-z0-9_.:/@-]{1,64}$")
_SAFE_TOKEN_RE = re.compile(r"^[A-Za-z0-9_.:/@-]{1,160}$")

# Only structural fields may feed the event digest. Raw prompt/body/token-like
# fields are never read into an envelope.
SAFE_ITEM_KEYS = {
    "event_id", "id", "task_id", "worker_id", "seat_id", "message_id",
    "dispatch_id", "work_order_id", "idempotency_key", "spec_hash",
    "state", "status", "event_state", "kind", "type", "event_type",
    "seq", "ts_utc", "updated_at", "created_at", "category", "digest",
    "digests", "result_digest", "payload_digest", "evidence_digest",
    "task_list_digest", "worker_list_digest", "inbox_digest", "counts",
    "cursor", "next_cursor", "source", "trust", "read_only",
    "mapped_commands", "priority", "lane", "phase", "terminal",
}
ID_KEYS = {
    "task": ("task_id", "id", "event_id", "work_order_id", "dispatch_id"),
    "worker": ("worker_id", "seat_id", "id", "event_id"),
    "message": ("message_id", "id", "event_id"),
    "digest": ("id", "event_id", "digest"),
}
STATE_KEYS = ("state", "status", "event_state")


class WaitEventsError(RuntimeError):
    pass


def _safe_struct(value: Any, depth: int = 0) -> Any:
    if depth > 4:
        return None
    if isinstance(value, bool) or value is None:
        return value
    if isinstance(value, (int, float)):
        return value
    if isinstance(value, str):
        if len(value) <= 512:
            return value
        return {"string_digest": sha256_prefixed(value)}
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        for key in sorted(str(k) for k in value.keys()):
            if key not in SAFE_ITEM_KEYS:
                continue
            out[key] = _safe_struct(value.get(key), depth + 1) if key in value else None
        return out
    if isinstance(value, (list, tuple)):
        return [_safe_struct(item, depth + 1) for item in list(value)[:50]]
    return None


def _sanitize_state(value: Any) -> str:
    if isinstance(value, str):
        text = value.strip()
        if _SAFE_STATE_RE.fullmatch(text):
            return text
    return "OBSERVED"


def _sanitize_id(value: Any) -> str:
    text = str(value).strip()
    if _SAFE_ID_RE.fullmatch(text):
        return text
    return "sha_" + sha256_hex(text)[:16]


def _sanitize_command_list(raw: Any) -> list[str] | None:
    if raw is None:
        return None
    if isinstance(raw, str):
        raw = [raw]
    if not isinstance(raw, (list, tuple, set)):
        return None
    out: list[str] = []
    for item in raw:
        if isinstance(item, str) and item.strip():
            out.append(item.strip())
        else:
            return None
    return out


def _call_read_observer(observer: Any, timeout_seconds: float) -> tuple[Any, str]:
    fn = None
    method_name = None
    for name in OBSERVER_READ_METHODS:
        candidate = getattr(observer, name, None)
        if callable(candidate):
            fn = candidate
            method_name = name
            break
    if fn is None and callable(observer):
        fn = observer
        method_name = "__call__"
    if fn is None:
        raise WaitEventsError("OBSERVER_HAS_NO_READ_ONLY_ENTRY")
    try:
        sig = inspect.signature(fn)
    except (TypeError, ValueError):
        return fn(timeout_seconds), method_name
    params = list(sig.parameters.values())
    has_varkw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params)
    named_timeout = any(
        p.name == "timeout_seconds"
        and p.kind in (inspect.Parameter.POSITIONAL_OR_KEYWORD, inspect.Parameter.KEYWORD_ONLY)
        for p in params
    )
    positional = [
        p for p in params
        if p.kind in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)
    ]
    has_varargs = any(p.kind == inspect.Parameter.VAR_POSITIONAL for p in params)
    if named_timeout and not positional:
        return fn(timeout_seconds=timeout_seconds), method_name
    if named_timeout and positional:
        try:
            return fn(timeout_seconds=timeout_seconds), method_name
        except TypeError:
            pass
    if has_varargs or positional:
        return fn(timeout_seconds), method_name
    return fn(), method_name


def _normalize_item(kind: str, item: Any) -> dict[str, Any]:
    """Produce an untrusted envelope with only event_id/digest/state/trust."""
    if isinstance(item, str):
        text = item
        if kind == "digest" and _STR_DIGEST_RE.fullmatch(text.strip()):
            norm = text.strip().lower()
            if not norm.startswith("sha256:"):
                norm = "sha256:" + norm
            digest = norm
            hex_part = norm.split(":", 1)[1]
            return {
                "event_id": f"digest:{hex_part[:16]}",
                "digest": digest,
                "state": "OBSERVED",
                "trust": TRUST_UNTRUSTED,
            }
        material = f"{kind}:{text}"
        digest = sha256_prefixed(material)
        return {
            "event_id": f"{kind}:sha_{sha256_hex(material)[:16]}",
            "digest": digest,
            "state": "OBSERVED",
            "trust": TRUST_UNTRUSTED,
        }

    if not isinstance(item, dict):
        safe: Any = {"value_digest": sha256_prefixed(canonical_json(item))}
        return {
            "event_id": f"{kind}:sha_{sha256_hex(canonical_json(safe))[:16]}",
            "digest": object_digest({"kind": kind, "safe": safe}),
            "state": "OBSERVED",
            "trust": TRUST_UNTRUSTED,
        }

    state_raw = None
    for key in STATE_KEYS:
        if key in item:
            state_raw = item.get(key)
            break
    state = _sanitize_state(state_raw)

    if kind == "digest":
        for key in ("digest", "value", "hash"):
            candidate = item.get(key)
            if isinstance(candidate, str) and _STR_DIGEST_RE.fullmatch(candidate.strip()):
                norm = candidate.strip().lower()
                if not norm.startswith("sha256:"):
                    norm = "sha256:" + norm
                raw_id = None
                for id_key in ID_KEYS["digest"]:
                    if isinstance(item.get(id_key), str):
                        raw_id = item[id_key]
                        break
                hex_part = norm.split(":", 1)[1]
                eid = _sanitize_id(raw_id) if raw_id else hex_part[:16]
                return {
                    "event_id": f"digest:{eid}",
                    "digest": norm,
                    "state": state,
                    "trust": TRUST_UNTRUSTED,
                }

    safe = _safe_struct(item)
    if not isinstance(safe, dict):
        safe = {}
    digest = object_digest({"kind": kind, "safe": safe})
    raw_id = None
    for key in ID_KEYS.get(kind, ("id", "event_id")):
        if key in safe and safe[key] is not None:
            raw_id = safe[key]
            break
    if raw_id is None or isinstance(raw_id, (dict, list)):
        event_id = f"{kind}:sha_{sha256_hex(canonical_json(safe))[:16]}"
    else:
        event_id = f"{kind}:{_sanitize_id(raw_id)}"
    return {
        "event_id": event_id,
        "digest": digest,
        "state": state,
        "trust": TRUST_UNTRUSTED,
    }


def _base_prebuilt_flags() -> dict[str, Any]:
    return {
        "prebuilt": PREBUILT,
        "takeover_effective": TAKEOVER_EFFECTIVE,
        "manual_paste_retired": MANUAL_PASTE_RETIRED,
        "manual_paste_active": MANUAL_PASTE_ACTIVE,
        "authority_scope": AUTHORITY_SCOPE,
        "segment3_requires_owner_authorization": SEGMENT3_REQUIRES_OWNER_AUTHORIZATION,
    }


def _journal_prebuilt_flags() -> dict[str, Any]:
    """Journal-safe subset (journal payload guard rejects 'authorization' keys)."""
    return {
        "prebuilt": PREBUILT,
        "takeover_effective": TAKEOVER_EFFECTIVE,
        "manual_paste_retired": MANUAL_PASTE_RETIRED,
        "manual_paste_active": MANUAL_PASTE_ACTIVE,
        "authority_scope": AUTHORITY_SCOPE,
        "segment3_owner_auth_required": SEGMENT3_REQUIRES_OWNER_AUTHORIZATION,
        "trust": TRUST_UNTRUSTED,
    }


class WaitEventsChannel:
    """Prebuilt segment-3 wait_events return channel.

    Read-only observer polling only: this class never calls reply/check/ack/
    consume or any other mutating command. Returned envelopes always carry
    trust="untrusted" and contain only event_id, digest, state. Takeover is
    never effective and manual paste is never retired in this prebuild.
    """

    def __init__(self, observer: Any, journal: Any | None = None, cursor: int = 0):
        if not isinstance(cursor, int) or isinstance(cursor, bool) or cursor < 0:
            raise ValueError("CURSOR_MUST_BE_NON_NEGATIVE_INT")
        self.observer = observer
        self.journal = journal
        self._cursor = int(cursor)
        self._seen: dict[str, dict[str, Any]] = {}
        self._events: list[dict[str, Any]] = []
        self._poll_index = 0
        self._refusals: list[dict[str, Any]] = []
        self._last_read_only_commands: list[str] = list(DEFAULT_READ_ONLY_COMMANDS)
        self._last_commands_called: list[str] = []
        self._journal_event_ids: list[str] = []

    # -- immutable prebuilt flags ------------------------------------------------
    @property
    def takeover_effective(self) -> bool:
        return TAKEOVER_EFFECTIVE

    @takeover_effective.setter
    def takeover_effective(self, value: Any) -> None:
        if value:
            self._refuse("takeover_effective", value)

    @property
    def manual_paste_retired(self) -> bool:
        return MANUAL_PASTE_RETIRED

    @manual_paste_retired.setter
    def manual_paste_retired(self, value: Any) -> None:
        if value:
            self._refuse("manual_paste_retired", value)

    @property
    def cursor(self) -> int:
        return self._cursor

    @property
    def seen_count(self) -> int:
        return len(self._seen)

    @property
    def events(self) -> list[dict[str, Any]]:
        return [dict(e) for e in self._events]

    @property
    def seen_digests(self) -> list[str]:
        return sorted(self._seen.keys())

    def _refuse(self, field: str, value: Any) -> dict[str, Any]:
        reason = (
            "SEGMENT3_TAKEOVER_REQUIRES_OWNER_AUTHORIZATION"
            if field == "takeover_effective"
            else "MANUAL_PASTE_RETIREMENT_NOT_ALLOWED_PREBUILT_ONLY"
        )
        entry = {
            "field": field,
            "attempted_value": (
                bool(value) if isinstance(value, bool) else "<redacted_non_bool>"
            ),
            "refused": True,
            "reason": reason,
            "ts_utc": utc_now(),
        }
        self._refusals.append(entry)
        return {
            "ok": False,
            "refused": True,
            "reason": reason,
            "field": field,
            **_base_prebuilt_flags(),
            "trust": TRUST_UNTRUSTED,
        }

    # Explicit refusal entry points (in case callers try to enable takeover).
    def enable_takeover(self) -> dict[str, Any]:
        return self._refuse("takeover_effective", True)

    def retire_manual_paste(self) -> dict[str, Any]:
        return self._refuse("manual_paste_retired", True)

    def status(self) -> dict[str, Any]:
        return {
            "schema": SCHEMA_STATUS,
            "ok": True,
            "trust": TRUST_UNTRUSTED,
            **_base_prebuilt_flags(),
            "prebuilt_only": True,
            "cursor": self._cursor,
            "seen_count": len(self._seen),
            "poll_count": self._poll_index,
            "read_only_commands": list(self._last_read_only_commands),
            "mutating_commands_called": [],
            "read_only_commands_only": True,
            "refused_overrides": list(self._refusals),
            "ts_utc": utc_now(),
        }

    def _receipt(self, *, ok: bool, reason: str | None = None,
                 new_events: list[dict[str, Any]] | None = None,
                 duplicate_count: int = 0,
                 cursor_before: int | None = None,
                 cursor_after: int | None = None,
                 observed_counts: dict[str, int] | None = None,
                 read_only_commands: list[str] | None = None,
                 commands_called: list[str] | None = None,
                 mutating_commands_called: list[str] | None = None,
                 extra: dict[str, Any] | None = None) -> dict[str, Any]:
        events = list(new_events or [])
        receipt: dict[str, Any] = {
            "schema": SCHEMA_RECEIPT,
            "ok": bool(ok),
            "reason": reason,
            "trust": TRUST_UNTRUSTED,
            **_base_prebuilt_flags(),
            "prebuilt_only": True,
            "poll_index": self._poll_index,
            "new_events": events,
            "events": events,
            "new_count": len(events),
            "duplicate_count": int(duplicate_count),
            "seen_count": len(self._seen),
            "cursor_before": cursor_before,
            "cursor_after": cursor_after,
            "cursor": cursor_after,
            "read_only_commands": list(
                read_only_commands if read_only_commands is not None
                else self._last_read_only_commands
            ),
            "commands_called": list(
                commands_called if commands_called is not None
                else self._last_commands_called
            ),
            "mutating_commands_called": list(mutating_commands_called or []),
            "read_only_commands_only": not bool(mutating_commands_called),
            "observed_counts": dict(observed_counts or {}),
            "refused_overrides": list(self._refusals),
            "ts_utc": utc_now(),
        }
        if extra:
            receipt.update(extra)
        return receipt

    def _append_journal(self, receipt: dict[str, Any], new_events: list[dict[str, Any]]) -> None:
        if self.journal is None:
            return
        try:
            poll_payload = {
                "poll_index": receipt["poll_index"],
                "ok": receipt["ok"],
                "reason": receipt["reason"],
                "cursor_before": receipt["cursor_before"],
                "cursor_after": receipt["cursor_after"],
                "new_count": receipt["new_count"],
                "duplicate_count": receipt["duplicate_count"],
                "seen_count": receipt["seen_count"],
                "observed_counts": receipt["observed_counts"],
                "read_only_commands": receipt["read_only_commands"],
                "mutating_commands_called": receipt["mutating_commands_called"],
                "trust": TRUST_UNTRUSTED,
                **_journal_prebuilt_flags(),
                "prebuilt_only": True,
            }
            poll_ev = self.journal.append_event(
                "WAIT_EVENTS_POLL",
                poll_payload,
                state="PREBUILT_ONLY",
                source="wait_events_prebuilt",
            )
            poll_event_id = poll_ev.get("event_id") if isinstance(poll_ev, dict) else None
            if poll_event_id:
                self._journal_event_ids.append(poll_event_id)
            receipt_payload = {
                "poll_index": receipt["poll_index"],
                "ok": receipt["ok"],
                "reason": receipt["reason"],
                "trust": TRUST_UNTRUSTED,
                **_journal_prebuilt_flags(),
                "prebuilt_only": True,
                "new_count": receipt["new_count"],
                "duplicate_count": receipt["duplicate_count"],
                "seen_count": receipt["seen_count"],
                "cursor_before": receipt["cursor_before"],
                "cursor_after": receipt["cursor_after"],
                "new_event_digests": [e["digest"] for e in new_events[:200]],
                "new_events": new_events[:200],
                "read_only_commands": receipt["read_only_commands"],
                "mutating_commands_called": receipt["mutating_commands_called"],
                "observed_counts": receipt["observed_counts"],
                "poll_event_id": poll_event_id,
            }
            rec_ev = self.journal.append_event(
                "WAIT_EVENTS_RECEIPT",
                receipt_payload,
                state="PREBUILT_ONLY",
                source="wait_events_prebuilt",
            )
            receipt_event_id = rec_ev.get("event_id") if isinstance(rec_ev, dict) else None
            if receipt_event_id:
                self._journal_event_ids.append(receipt_event_id)
            receipt["journal_poll_event_id"] = poll_event_id
            receipt["journal_receipt_event_id"] = receipt_event_id
            receipt["journal_event_ids"] = [e for e in (poll_event_id, receipt_event_id) if e]
        except Exception as exc:
            receipt["ok"] = False
            receipt["reason"] = f"JOURNAL_APPEND_FAILED:{type(exc).__name__}"
            receipt["journal_error"] = str(exc)[:300]

    def poll(self, timeout_seconds: float = 0, **overrides: Any) -> dict[str, Any]:
        """Poll the read-only observer once and return a prebuilt receipt."""
        for field in ("takeover_effective", "manual_paste_retired"):
            if field in overrides and overrides[field]:
                self._refuse(field, overrides[field])
        for field, value in overrides.items():
            if field not in ("takeover_effective", "manual_paste_retired") and value:
                self._refuse(field, value)

        self._poll_index += 1
        cursor_before = self._cursor
        if (
            not isinstance(timeout_seconds, (int, float))
            or isinstance(timeout_seconds, bool)
            or timeout_seconds < 0
        ):
            receipt = self._receipt(
                ok=False,
                reason="INVALID_TIMEOUT",
                cursor_before=cursor_before,
                cursor_after=self._cursor,
            )
            self._append_journal(receipt, [])
            return receipt

        # 1) call read-only observer
        try:
            raw, method_name = _call_read_observer(self.observer, float(timeout_seconds))
            self._last_commands_called = [method_name]
        except Exception as exc:
            receipt = self._receipt(
                ok=False,
                reason=f"OBSERVER_ERROR:{type(exc).__name__}",
                cursor_before=cursor_before,
                cursor_after=self._cursor,
            )
            self._append_journal(receipt, [])
            return receipt

        # 2) audit declared/called commands (fail-closed on mutating commands)
        declared = _sanitize_command_list(getattr(self.observer, "read_only_commands", None))
        if declared is None and isinstance(raw, dict):
            declared = _sanitize_command_list(raw.get("read_only_commands"))
        declared = declared if declared is not None else list(DEFAULT_READ_ONLY_COMMANDS)
        self._last_read_only_commands = declared
        calls_attr = getattr(self.observer, "calls", None)
        calls = _sanitize_command_list(calls_attr) if calls_attr is not None else [method_name]
        if calls is None:
            calls = [method_name]
        self._last_commands_called = calls
        mutating_called = sorted({
            c for c in calls if c.lower() in MUTATING_COMMANDS
        })
        bad_declared = sorted({
            c for c in declared
            if c.lower() in MUTATING_COMMANDS or c.lower() not in ALLOWED_READ_ONLY_COMMANDS
        })
        if mutating_called or bad_declared:
            receipt = self._receipt(
                ok=False,
                reason=(
                    "MUTATING_COMMAND_DETECTED"
                    if mutating_called else "NON_READ_ONLY_COMMAND_DECLARED"
                ),
                cursor_before=cursor_before,
                cursor_after=self._cursor,
                read_only_commands=declared,
                commands_called=calls,
                mutating_commands_called=mutating_called,
                extra={"bad_declared_commands": bad_declared},
            )
            self._append_journal(receipt, [])
            return receipt

        # 3) validate observer output shape
        if not isinstance(raw, dict):
            receipt = self._receipt(
                ok=False,
                reason="OBSERVER_OUTPUT_INVALID:not_object",
                cursor_before=cursor_before,
                cursor_after=self._cursor,
                read_only_commands=declared,
                commands_called=calls,
            )
            self._append_journal(receipt, [])
            return receipt
        sections: dict[str, list[Any]] = {}
        for section in ("tasks", "workers", "messages", "digests"):
            value = raw.get(section, [])
            if value is None:
                value = []
            if not isinstance(value, (list, tuple)):
                receipt = self._receipt(
                    ok=False,
                    reason=f"OBSERVER_OUTPUT_INVALID:{section}_not_list",
                    cursor_before=cursor_before,
                    cursor_after=self._cursor,
                    read_only_commands=declared,
                    commands_called=calls,
                )
                self._append_journal(receipt, [])
                return receipt
            sections[section] = list(value)
        observed_counts = {k: len(v) for k, v in sections.items()}

        # 4) normalize envelopes, dedupe by structural digest, advance cursor
        all_envelopes: list[dict[str, Any]] = []
        for section, kind in (
            ("tasks", "task"),
            ("workers", "worker"),
            ("messages", "message"),
            ("digests", "digest"),
        ):
            for item in sections[section]:
                all_envelopes.append(_normalize_item(kind, item))

        new_envelopes: list[dict[str, Any]] = []
        duplicate_count = 0
        for env in all_envelopes:
            digest = env["digest"]
            if digest in self._seen:
                duplicate_count += 1
                continue
            self._seen[digest] = env
            self._events.append(env)
            new_envelopes.append(env)

        remote_cursor = raw.get("next_cursor", raw.get("cursor"))
        new_cursor = self._cursor + len(new_envelopes)
        if isinstance(remote_cursor, int) and not isinstance(remote_cursor, bool) and remote_cursor >= 0:
            new_cursor = max(new_cursor, remote_cursor)
        self._cursor = max(self._cursor, new_cursor)

        receipt = self._receipt(
            ok=True,
            reason="POLL_OK_PREBUILT_ONLY",
            new_events=new_envelopes,
            duplicate_count=duplicate_count,
            cursor_before=cursor_before,
            cursor_after=self._cursor,
            observed_counts=observed_counts,
            read_only_commands=declared,
            commands_called=calls,
        )
        self._append_journal(receipt, new_envelopes)
        return receipt


def run_prebuilt_drill(observer: Any, journal: Any | None = None) -> dict[str, Any]:
    """Two-poll wait_events prebuild drill.

    First poll must receive 2 events; second poll adds the 3rd without
    duplicating the first 2. Manual paste remains active; takeover stays false.
    """
    channel = WaitEventsChannel(observer, journal=journal)
    first = channel.poll(timeout_seconds=0)
    second = channel.poll(timeout_seconds=0)
    first_events = list(first.get("new_events") or [])
    second_events = list(second.get("new_events") or [])
    first_digests = {e.get("digest") for e in first_events}
    second_digests = {e.get("digest") for e in second_events}
    overlap = sorted(d for d in (first_digests & second_digests) if d)
    first_count = len(first_events)
    second_count = len(second_events)
    dedupe_ok = bool(
        first.get("ok")
        and second.get("ok")
        and first_count == 2
        and second_count == 1
        and not overlap
        and channel.seen_count == 3
        and len(second_digests) == 1
    )
    cursor_advanced = bool(
        isinstance(second.get("cursor_after"), int)
        and isinstance(first.get("cursor_after"), int)
        and second["cursor_after"] > first["cursor_after"]
    )
    read_only_commands: list[str] = []
    for r in (first, second):
        for cmd in r.get("read_only_commands") or []:
            if cmd not in read_only_commands:
                read_only_commands.append(cmd)
    mutating_called: list[str] = []
    for r in (first, second):
        for cmd in r.get("mutating_commands_called") or []:
            if cmd not in mutating_called:
                mutating_called.append(cmd)
    read_only_commands_only = bool(
        read_only_commands
        and all(
            cmd.lower() in ALLOWED_READ_ONLY_COMMANDS
            and cmd.lower() not in MUTATING_COMMANDS
            for cmd in read_only_commands
        )
        and not mutating_called
    )
    journal_ok = all(
        not str(r.get("reason") or "").startswith("JOURNAL_APPEND_FAILED")
        for r in (first, second)
    )
    all_events = first_events + second_events
    flags_ok = all(
        r.get("prebuilt") is True
        and r.get("takeover_effective") is False
        and r.get("manual_paste_retired") is False
        and r.get("manual_paste_active") is True
        and r.get("authority_scope") == AUTHORITY_SCOPE
        and r.get("segment3_requires_owner_authorization") is True
        and r.get("trust") == TRUST_UNTRUSTED
        for r in (first, second)
    )
    ok = bool(
        first.get("ok")
        and second.get("ok")
        and dedupe_ok
        and cursor_advanced
        and read_only_commands_only
        and journal_ok
        and flags_ok
    )
    failures: list[str] = []
    if not first.get("ok"):
        failures.append("FIRST_POLL_FAILED")
    if not second.get("ok"):
        failures.append("SECOND_POLL_FAILED")
    if first_count != 2:
        failures.append(f"FIRST_POLL_EXPECTED_2_GOT_{first_count}")
    if second_count != 1:
        failures.append(f"SECOND_POLL_EXPECTED_1_NEW_GOT_{second_count}")
    if overlap:
        failures.append("DUPLICATE_EVENTS_RETURNED")
    if not cursor_advanced:
        failures.append("CURSOR_NOT_ADVANCED")
    if not read_only_commands_only:
        failures.append("NON_READ_ONLY_OR_MUTATING_COMMAND")
    if not journal_ok:
        failures.append("JOURNAL_APPEND_FAILED")
    if not flags_ok:
        failures.append("PREBUILT_FLAGS_VIOLATED")

    journal_events: list[str] = []
    for r in (first, second):
        for eid in r.get("journal_event_ids") or []:
            if eid not in journal_events:
                journal_events.append(eid)
    drill = {
        "schema": SCHEMA_DRILL,
        "ok": ok,
        "failures": failures,
        "prebuilt_only": True,
        "prebuilt": PREBUILT,
        "takeover_effective": TAKEOVER_EFFECTIVE,
        "manual_paste_active": MANUAL_PASTE_ACTIVE,
        "manual_paste_retired": MANUAL_PASTE_RETIRED,
        "authority_scope": AUTHORITY_SCOPE,
        "segment3_requires_owner_authorization": SEGMENT3_REQUIRES_OWNER_AUTHORIZATION,
        "trust": TRUST_UNTRUSTED,
        "dedupe_ok": dedupe_ok,
        "cursor_advanced": cursor_advanced,
        "cursor_before": first.get("cursor_before"),
        "cursor_after": second.get("cursor_after"),
        "read_only_commands": read_only_commands,
        "read_only_commands_only": read_only_commands_only,
        "mutating_commands_called": mutating_called,
        "poll_count": 2,
        "first_new_count": first_count,
        "second_new_count": second_count,
        "total_unique_events": channel.seen_count,
        "events": all_events,
        "polls": [first, second],
        "journal_event_ids": journal_events,
        "requires_owner_authorization_for_segment3_takeover": True,
        "ts_utc": utc_now(),
    }
    return drill
