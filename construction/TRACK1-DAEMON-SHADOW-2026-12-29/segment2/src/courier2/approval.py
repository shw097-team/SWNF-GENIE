from __future__ import annotations

import copy
import inspect
import json
import re
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Mapping

from .config import project_root
from .journal import ACTION_RE, DEFAULT_EVENT_TYPES, HASH_RE, IDEMPOTENCY_RE, Journal
from .util import canonical_json, parse_utc, read_json, sha256_hex, utc_now

PERMISSION_MODE_ID = "PM-OWNER-ONLY-DENY-v1"
PERMISSION_MODE = "OWNER_ONLY_APPROVAL_DAEMON_DENY_ONLY"
EXPECTED_PERMISSION_PIN: dict[str, Any] = {
    "mode": PERMISSION_MODE,
    "mode_id": PERMISSION_MODE_ID,
    "spec_hash_binding_required": True,
    "approve_enabled": False,
    "deny_enabled": True,
    "frozen": True,
}

APPROVAL_REPLY_CLASSES = frozenset({
    "APPROVAL",
    "APPROVE",
    "PERMISSION_APPROVAL",
    "TOOL_APPROVAL",
    "OWNER_APPROVAL",
})
TRUST_UNTRUSTED = "untrusted"
TRUST_TRUSTED = "trusted"
TRUST_UPGRADE_EVENT_TYPES = frozenset({
    "L1_TRUST_UPGRADE",
    "SECOND_SEAT_TRUST_UPGRADE",
})
TRUST_UPGRADE_AUTHORITY = {
    "L1_TRUST_UPGRADE": "L1",
    "SECOND_SEAT_TRUST_UPGRADE": "SECOND_SEAT",
}
TRUST_UPGRADE_ALLOWED_SOURCES = {
    "L1_TRUST_UPGRADE": frozenset({"l1", "l1_verified", "l1_event"}),
    "SECOND_SEAT_TRUST_UPGRADE": frozenset({
        "second_seat", "second_seat_reviewer", "second_seat_verified",
    }),
}

_IGNORED_FREE_TEXT_KEYS = frozenset({
    "body", "note", "notes", "free_text", "comment", "message", "subject",
    "text", "prompt", "full_prompt", "content", "justification", "explanation",
})
_STRUCTURED_CONTAINER_KEYS = (
    "flags", "context", "metadata", "permission_request", "request",
    "envelope", "reply_envelope", "structured_fields", "work_order",
)
_ADMIN_FLAG_KEYS = frozenset({
    "admin", "admin_mode", "admin_override", "admin_flag", "service_admin",
    "is_admin", "maintenance", "maintenance_mode", "maintenance_flag",
})
_OWNER_OVERRIDE_KEYS = frozenset({
    "owner_override", "owner_override_flag", "owner_override_token",
    "owner_override_enabled", "internal_owner_override", "internal_override",
    "owner_token",
})
_MODE_KEYS = ("mode", "permission_mode", "permission_mode_id", "approval_mode")
_SAFE_TEXT_RE = re.compile(r"^[A-Za-z0-9._:@/-]{1,160}$")

_COMPENSATION_REQUIRED_FIELDS = (
    "scopes", "paths", "max_bytes", "max_items", "side_effects", "tools",
    "expires_at",
)
_COMPENSATION_IGNORED_METADATA = frozenset({
    "compensation_id", "work_order_id", "idempotency_key", "reason", "note",
    "notes", "comment", "description", "free_text", "explanation", "spec_hash",
    "expected_spec_hash", "work_order_spec_hash", "schema", "schema_version",
    "created_at_utc", "id",
})
_EVENT_HASH_FIELDS = (
    "seq", "event_id", "ts_utc", "ticket_id", "event_type", "action_id",
    "work_order_id", "idempotency_key", "dispatch_id", "spec_hash", "state",
    "source", "payload_json", "prev_hash",
)


class ApprovalBoundaryError(RuntimeError):
    pass


class SpecHashBindingError(ValueError):
    def __init__(self, code: str, detail: str | None = None):
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail or code


class CompensationWideningError(ValueError):
    def __init__(self, verdict: Mapping[str, Any]):
        self.verdict = dict(verdict)
        violations = self.verdict.get("violations") or []
        super().__init__("compensation spec is wider than original: " + ",".join(violations))


class _CompError(ValueError):
    def __init__(self, code: str, detail: str | None = None):
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code


class TransportDenyUnavailable(ApprovalBoundaryError):
    pass


class ApprovalResult(dict):
    def __getattr__(self, name: str) -> Any:
        try:
            return self[name]
        except KeyError as exc:
            raise AttributeError(name) from exc

    def as_dict(self) -> dict[str, Any]:
        return dict(self)


class CompensationResult(dict):
    def __getattr__(self, name: str) -> Any:
        try:
            return self[name]
        except KeyError as exc:
            raise AttributeError(name) from exc

    def as_dict(self) -> dict[str, Any]:
        return dict(self)


def _default_config_path(root: Path | str | None = None) -> Path:
    base = Path(root) if root is not None else project_root()
    direct = base / "config" / "dispatch-whitelist.json"
    if direct.exists():
        return direct
    nested = base / "segment2" / "config" / "dispatch-whitelist.json"
    if nested.exists():
        return nested
    return direct


def validate_permission_pin(pin: Any) -> tuple[bool, str]:
    if not isinstance(pin, Mapping):
        return False, "PERMISSION_MODE_PIN_MISSING"
    if set(pin.keys()) != set(EXPECTED_PERMISSION_PIN.keys()):
        return False, "PERMISSION_MODE_PIN_MODIFIED"
    for key, expected in EXPECTED_PERMISSION_PIN.items():
        value = pin.get(key)
        if isinstance(expected, bool):
            if not isinstance(value, bool) or value is not expected:
                return False, "PERMISSION_MODE_PIN_MODIFIED"
        elif value != expected:
            return False, "PERMISSION_MODE_PIN_MODIFIED"
    return True, "OK"


def _call_with_optional_arg(func: Callable[..., Any], arg: Any) -> Any:
    try:
        signature = inspect.signature(func)
    except (TypeError, ValueError):
        return func(arg)
    params = list(signature.parameters.values())
    positional = [
        p for p in params
        if p.kind in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)
    ]
    has_varargs = any(p.kind == inspect.Parameter.VAR_POSITIONAL for p in params)
    if positional or has_varargs:
        return func(arg)
    return func()


def _call_transport_deny(func: Callable[..., Any], envelope: Mapping[str, Any]) -> Any:
    try:
        signature = inspect.signature(func)
    except (TypeError, ValueError):
        return func(envelope)
    params = list(signature.parameters.values())
    positional = [
        p for p in params
        if p.kind in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)
    ]
    required = [
        p for p in positional
        if p.default is inspect.Parameter.empty
    ]
    has_varargs = any(p.kind == inspect.Parameter.VAR_POSITIONAL for p in params)
    if len(required) == 2 and not has_varargs:
        return func("DENY", envelope)
    return _call_with_optional_arg(func, envelope)


def _is_truthy_flag(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    if isinstance(value, (int, float)):
        return value != 0
    if isinstance(value, str):
        return value.strip().lower() not in {
            "", "0", "false", "no", "off", "none", "disabled", "null",
        }
    if isinstance(value, (Mapping, list, tuple, set, frozenset)):
        return len(value) > 0
    return bool(value)


def _structured_views(obj: Any, *, _depth: int = 0) -> list[Mapping[str, Any]]:
    if not isinstance(obj, Mapping) or _depth > 4:
        return []
    out: list[Mapping[str, Any]] = [obj]
    for key in _STRUCTURED_CONTAINER_KEYS:
        if key in obj:
            child = obj[key]
            if isinstance(child, Mapping):
                out.extend(_structured_views(child, _depth=_depth + 1))
            elif isinstance(child, (list, tuple)):
                for item in child:
                    if isinstance(item, Mapping):
                        out.extend(_structured_views(item, _depth=_depth + 1))
    return out


def _views_from_args(
    args: tuple[Any, ...],
    kwargs: Mapping[str, Any],
) -> list[Mapping[str, Any]]:
    out: list[Mapping[str, Any]] = []
    for arg in args:
        if isinstance(arg, Mapping):
            out.extend(_structured_views(arg))
    if kwargs:
        out.extend(_structured_views(kwargs))
    return out


def _first_str(views: list[Mapping[str, Any]], keys: tuple[str, ...]) -> str | None:
    for view in views:
        for key in keys:
            value = view.get(key)
            if isinstance(value, str) and value:
                return value
    return None


def _first_safe_identifier(
    views: list[Mapping[str, Any]], keys: tuple[str, ...]
) -> str | None:
    value = _first_str(views, keys)
    if isinstance(value, str) and _SAFE_TEXT_RE.fullmatch(value):
        return value
    return None


def _pick_spec_hashes(
    views: list[Mapping[str, Any]],
    explicit_spec_hash: str | None = None,
    explicit_expected: str | None = None,
) -> tuple[str | None, str | None]:
    provided = explicit_spec_hash
    expected = explicit_expected
    seen_spec_hashes: list[str] = []
    for view in views:
        value = view.get("spec_hash")
        if isinstance(value, str) and value:
            seen_spec_hashes.append(value)
        if expected is None:
            for key in ("expected_spec_hash", "work_order_spec_hash", "authoritative_spec_hash"):
                value = view.get(key)
                if isinstance(value, str) and value:
                    expected = value
                    break
    if provided is None and seen_spec_hashes:
        provided = seen_spec_hashes[0]
        remaining = seen_spec_hashes[1:]
    else:
        remaining = seen_spec_hashes
    if expected is None and remaining:
        expected = remaining[0]
    return provided, expected


def _spec_hash_core(value: str) -> str:
    return value.split(":", 1)[1] if value.startswith("sha256:") else value


def evaluate_spec_hash_binding(
    provided: str | None,
    expected: str | None,
    *,
    require_expected: bool = True,
) -> dict[str, Any]:
    errors: list[str] = []
    provided_valid = bool(isinstance(provided, str) and HASH_RE.fullmatch(provided))
    expected_valid = bool(isinstance(expected, str) and HASH_RE.fullmatch(expected))
    if provided is None:
        errors.append("SPEC_HASH_REQUIRED")
    elif not provided_valid:
        errors.append("SPEC_HASH_MUST_BE_SHA256_HEX")
    if expected is None:
        if require_expected:
            errors.append("EXPECTED_SPEC_HASH_REQUIRED")
    elif not expected_valid:
        errors.append("EXPECTED_SPEC_HASH_INVALID")
    binding_verified = False
    mismatch = False
    if provided_valid and expected_valid:
        if _spec_hash_core(str(provided)) != _spec_hash_core(str(expected)):
            mismatch = True
            errors.append("SPEC_HASH_MISMATCH")
        else:
            binding_verified = True
    return {
        "ok": not errors,
        "errors": errors,
        "provided_valid": provided_valid,
        "expected_valid": expected_valid,
        "provided": str(provided) if provided_valid else None,
        "expected": str(expected) if expected_valid else None,
        "binding_verified": binding_verified,
        "mismatch": mismatch,
        "format_ok": provided_valid,
    }


def validate_spec_hash_binding(
    spec_hash: str | None,
    expected_spec_hash: str | None,
    *,
    require_expected: bool = True,
) -> str:
    verdict = evaluate_spec_hash_binding(
        spec_hash, expected_spec_hash, require_expected=require_expected
    )
    if not verdict["ok"]:
        raise SpecHashBindingError(
            verdict["errors"][0],
            "spec hash must be sha256 hex and match the work order spec hash",
        )
    return str(spec_hash)


def _event_hash_valid(row: Mapping[str, Any]) -> bool:
    expected = row.get("event_hash")
    if not isinstance(expected, str):
        return False
    body = {field: row.get(field) for field in _EVENT_HASH_FIELDS}
    try:
        observed = sha256_hex(canonical_json(body))
    except Exception:  # noqa: BLE001
        return False
    return observed == expected


def _parse_event_payload(row: Mapping[str, Any]) -> dict[str, Any]:
    try:
        value = json.loads(str(row.get("payload_json") or "{}"))
        return value if isinstance(value, dict) else {}
    except Exception:  # noqa: BLE001
        return {}


@dataclass
class CompensationSpec:
    """Structured compensation limits. Free text is never a widening authority."""

    scopes: set[str] | list[str] | tuple[str, ...] | frozenset[str]
    paths: list[str] | set[str] | tuple[str, ...] | frozenset[str]
    max_bytes: int
    max_items: int
    side_effects: set[str] | list[str] | tuple[str, ...] | frozenset[str]
    tools: set[str] | list[str] | tuple[str, ...] | frozenset[str]
    expires_at: str | datetime | int | float
    spec_hash: str | None = None


def _normalize_compensation_path(raw: Any) -> str:
    if not isinstance(raw, str) or not raw or raw != raw.strip():
        raise _CompError("PATH_INVALID")
    if "\x00" in raw:
        raise _CompError("PATH_INVALID")
    text = raw.replace("\\", "/")
    if text.startswith("/") or re.match(r"^[A-Za-z]:", raw) or re.match(r"^[A-Za-z]:", text):
        raise _CompError("PATH_ABSOLUTE")
    if text.startswith("//"):
        raise _CompError("PATH_ABSOLUTE")
    parts: list[str] = []
    for part in text.split("/"):
        if part in {"", "."}:
            continue
        if part == "..":
            raise _CompError("PATH_TRAVERSAL")
        if ":" in part:
            raise _CompError("PATH_INVALID")
        parts.append(part)
    if not parts:
        raise _CompError("PATH_INVALID")
    return "/".join(parts)


def _parse_expiry(value: Any) -> datetime:
    if isinstance(value, bool):
        raise _CompError("EXPIRES_AT_INVALID")
    if isinstance(value, datetime):
        dt = value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    if isinstance(value, (int, float)):
        try:
            return datetime.fromtimestamp(float(value), tz=timezone.utc)
        except (OverflowError, OSError, ValueError) as exc:
            raise _CompError("EXPIRES_AT_INVALID") from exc
    if isinstance(value, str):
        dt = parse_utc(value)
        if dt is None:
            raise _CompError("EXPIRES_AT_INVALID")
        return dt
    raise _CompError("EXPIRES_AT_INVALID")


def _coerce_string_set(value: Any, field: str) -> frozenset[str]:
    if isinstance(value, (str, bytes)) or not isinstance(
        value, (list, tuple, set, frozenset)
    ):
        raise _CompError(f"{field.upper()}_INVALID")
    items: list[str] = []
    for item in value:
        if not isinstance(item, str) or not item:
            raise _CompError(f"{field.upper()}_INVALID")
        items.append(item)
    return frozenset(items)


def _coerce_compensation_spec(spec: Any) -> dict[str, Any]:
    if isinstance(spec, CompensationSpec):
        raw: dict[str, Any] = {
            "scopes": spec.scopes,
            "paths": spec.paths,
            "max_bytes": spec.max_bytes,
            "max_items": spec.max_items,
            "side_effects": spec.side_effects,
            "tools": spec.tools,
            "expires_at": spec.expires_at,
        }
        if getattr(spec, "spec_hash", None) is not None:
            raw["spec_hash"] = spec.spec_hash
    elif isinstance(spec, Mapping):
        raw = dict(spec)
    else:
        raise _CompError("COMPENSATION_SPEC_INVALID")
    missing = [f for f in _COMPENSATION_REQUIRED_FIELDS if f not in raw]
    if missing:
        raise _CompError("COMPENSATION_FIELD_MISSING", ",".join(missing))
    unknown = set(raw.keys()) - set(_COMPENSATION_REQUIRED_FIELDS) - set(
        _COMPENSATION_IGNORED_METADATA
    )
    if unknown:
        raise _CompError("COMPENSATION_UNKNOWN_FIELD", ",".join(sorted(unknown)))

    scopes = _coerce_string_set(raw["scopes"], "scopes")
    side_effects = _coerce_string_set(raw["side_effects"], "side_effects")
    tools = _coerce_string_set(raw["tools"], "tools")
    paths_raw = raw["paths"]
    if isinstance(paths_raw, (str, bytes)) or not isinstance(
        paths_raw, (list, tuple, set, frozenset)
    ):
        raise _CompError("PATHS_INVALID")
    paths: list[str] = []
    for item in paths_raw:
        paths.append(_normalize_compensation_path(item))

    max_bytes = raw["max_bytes"]
    max_items = raw["max_items"]
    if isinstance(max_bytes, bool) or not isinstance(max_bytes, int) or max_bytes < 0:
        raise _CompError("MAX_BYTES_INVALID")
    if isinstance(max_items, bool) or not isinstance(max_items, int) or max_items < 0:
        raise _CompError("MAX_ITEMS_INVALID")
    expires_at = _parse_expiry(raw["expires_at"])
    spec_hash_value = raw.get("spec_hash")
    return {
        "scopes": scopes,
        "paths": frozenset(paths),
        "max_bytes": max_bytes,
        "max_items": max_items,
        "side_effects": side_effects,
        "tools": tools,
        "expires_at": expires_at,
        "spec_hash": spec_hash_value if isinstance(spec_hash_value, str) else None,
    }


class ApprovalBoundary:
    """Owner-only approval boundary. Daemon can only DENY; approve is a rejection trap."""

    def __init__(
        self,
        journal: Journal | None = None,
        *,
        root: Path | str | None = None,
        config_path: Path | str | None = None,
        config: Mapping[str, Any] | None = None,
        l1_notifier: Callable[[dict[str, Any]], Any] | None = None,
        authority_verifier: Callable[[dict[str, Any], dict[str, Any]], bool] | None = None,
    ):
        self.journal = journal
        self.l1_notifier = l1_notifier
        # Trust upgrades require an injected external authority verifier (L1 or
        # second-seat receipt validator). Daemon/default boundary has none and
        # therefore fails closed.
        self.authority_verifier = authority_verifier
        if config is not None:
            self._static_config: dict[str, Any] | None = copy.deepcopy(dict(config))
            self.config_path: Path | None = None
        else:
            self._static_config = None
            self.config_path = (
                Path(config_path) if config_path is not None else _default_config_path(root)
            )
        self._initial_pin_digest: str | None = None
        self._initial_pin_ok = False
        self._initial_pin_error = "PERMISSION_MODE_PIN_MISSING"
        self._initial_pin_value: dict[str, Any] | None = None
        self._refresh_initial_pin()

    def _read_raw_pin(self) -> tuple[Any, str | None]:
        try:
            if self._static_config is not None:
                return self._static_config.get("permission_mode_pin"), None
            if self.config_path is None:
                return None, "PERMISSION_MODE_PIN_SOURCE_MISSING"
            cfg = read_json(self.config_path)
            if not isinstance(cfg, Mapping):
                return None, "PERMISSION_MODE_CONFIG_INVALID"
            return cfg.get("permission_mode_pin"), None
        except Exception as exc:  # noqa: BLE001
            return None, f"PERMISSION_MODE_CONFIG_UNREADABLE_{type(exc).__name__}"

    def _refresh_initial_pin(self) -> None:
        pin, read_error = self._read_raw_pin()
        if read_error:
            self._initial_pin_ok = False
            self._initial_pin_error = read_error
            return
        ok, reason = validate_permission_pin(pin)
        self._initial_pin_ok = ok
        self._initial_pin_error = reason
        if ok and isinstance(pin, Mapping):
            self._initial_pin_digest = sha256_hex(canonical_json(dict(pin)))
            self._initial_pin_value = copy.deepcopy(dict(pin))

    def permission_pin_status(self) -> dict[str, Any]:
        pin, read_error = self._read_raw_pin()
        if read_error:
            return {
                "ok": False,
                "reason": read_error,
                "mode_id": None,
                "mode": None,
                "pin_digest": None,
                "source": str(self.config_path) if self.config_path else "STATIC",
            }
        ok, reason = validate_permission_pin(pin)
        digest = None
        if isinstance(pin, Mapping):
            try:
                digest = sha256_hex(canonical_json(dict(pin)))
            except Exception:  # noqa: BLE001
                digest = None
        if not self._initial_pin_ok:
            ok = False
            reason = self._initial_pin_error
        elif ok and self._initial_pin_digest is not None and digest != self._initial_pin_digest:
            ok = False
            reason = "PERMISSION_MODE_PIN_CHANGED"
        return {
            "ok": bool(ok),
            "reason": reason,
            "mode_id": pin.get("mode_id") if isinstance(pin, Mapping) else None,
            "mode": pin.get("mode") if isinstance(pin, Mapping) else None,
            "approve_enabled": pin.get("approve_enabled") if isinstance(pin, Mapping) else None,
            "deny_enabled": pin.get("deny_enabled") if isinstance(pin, Mapping) else None,
            "spec_hash_binding_required": (
                pin.get("spec_hash_binding_required") if isinstance(pin, Mapping) else None
            ),
            "frozen": pin.get("frozen") if isinstance(pin, Mapping) else None,
            "pin_digest": digest,
            "source": str(self.config_path) if self.config_path else "STATIC",
        }

    def _mode_and_pin_gate(
        self,
        views: list[Mapping[str, Any]],
        explicit_mode: str | None = None,
    ) -> tuple[bool, list[str], dict[str, Any]]:
        status = self.permission_pin_status()
        errors: list[str] = []
        if not status["ok"]:
            errors.append(str(status.get("reason") or "PERMISSION_MODE_PIN_INVALID"))
        candidates: list[Any] = []
        if explicit_mode is not None:
            candidates.append(explicit_mode)
        for view in views:
            for key in _MODE_KEYS:
                if key in view and view.get(key) is not None:
                    candidates.append(view.get(key))
        allowed_modes = {PERMISSION_MODE_ID, PERMISSION_MODE}
        for candidate in candidates:
            if not isinstance(candidate, str) or candidate not in allowed_modes:
                if "PERMISSION_MODE_UNKNOWN_OR_CHANGED" not in errors:
                    errors.append("PERMISSION_MODE_UNKNOWN_OR_CHANGED")
        return not errors, errors, status

    def _append_audit(
        self,
        event_type: str,
        payload: Mapping[str, Any],
        *,
        spec_hash: str | None = None,
        work_order_id: str | None = None,
        idempotency_key: str | None = None,
        action_id: str | None = None,
        state: str | None = None,
    ) -> tuple[dict[str, Any] | None, str | None]:
        if self.journal is None:
            return None, "JOURNAL_UNAVAILABLE"
        kwargs: dict[str, Any] = {"source": "daemon"}
        if isinstance(action_id, str) and ACTION_RE.fullmatch(action_id):
            kwargs["action_id"] = action_id
        if isinstance(work_order_id, str) and ACTION_RE.fullmatch(work_order_id):
            kwargs["work_order_id"] = work_order_id
        if isinstance(idempotency_key, str) and IDEMPOTENCY_RE.fullmatch(idempotency_key):
            kwargs["idempotency_key"] = idempotency_key
        if isinstance(spec_hash, str) and HASH_RE.fullmatch(spec_hash):
            kwargs["spec_hash"] = spec_hash
        if state:
            kwargs["state"] = state
        try:
            row = self.journal.append_event(event_type, dict(payload), **kwargs)
            return row, None
        except Exception as exc:  # noqa: BLE001
            return None, type(exc).__name__

    @staticmethod
    def _action_id(prefix: str, provided: str | None = None) -> str:
        if isinstance(provided, str) and ACTION_RE.fullmatch(provided):
            return provided
        return f"{prefix}:{uuid.uuid4().hex[:16]}"

    @staticmethod
    def _extract_ids(views: list[Mapping[str, Any]]) -> dict[str, str | None]:
        return {
            "work_order_id": _first_str(views, ("work_order_id",)),
            "idempotency_key": _first_str(views, ("idempotency_key",)),
            "action_id": _first_str(views, ("action_id",)),
        }

    @staticmethod
    def _has_admin_flag(views: list[Mapping[str, Any]]) -> bool:
        for view in views:
            for key in _ADMIN_FLAG_KEYS:
                if key in view and _is_truthy_flag(view.get(key)):
                    return True
        return False

    @staticmethod
    def _has_owner_override(views: list[Mapping[str, Any]]) -> bool:
        for view in views:
            for key in _OWNER_OVERRIDE_KEYS:
                if key in view and _is_truthy_flag(view.get(key)):
                    return True
        return False

    @staticmethod
    def _extract_reply_control(views: list[Mapping[str, Any]]) -> dict[str, Any]:
        classes: set[str] = set()
        approval_request = False
        for view in views:
            for key in ("reply_class", "decision"):
                if key not in view:
                    continue
                value = view.get(key)
                candidates: list[Any]
                if isinstance(value, (list, tuple, set, frozenset)):
                    candidates = list(value)
                else:
                    candidates = [value]
                for candidate in candidates:
                    if isinstance(candidate, str):
                        token = candidate.strip().upper()
                        if token in APPROVAL_REPLY_CLASSES:
                            classes.add(token)
            if "approval_request" in view and _is_truthy_flag(view.get("approval_request")):
                approval_request = True
        is_approval = bool(classes) or approval_request
        reply_class = sorted(classes)[0] if classes else (
            "APPROVAL_REQUEST" if approval_request else None
        )
        return {
            "is_approval": is_approval,
            "classes": sorted(classes),
            "approval_request": approval_request,
            "reply_class": reply_class,
        }

    @staticmethod
    def _reply_surfaces(views: list[Mapping[str, Any]]) -> list[str]:
        surfaces: list[str] = []
        control = ApprovalBoundary._extract_reply_control(views)
        if control["is_approval"]:
            surfaces.append("REPLY_ENVELOPE")
        if ApprovalBoundary._has_admin_flag(views):
            surfaces.append("ADMIN_MAINTENANCE_FLAG")
        if ApprovalBoundary._has_owner_override(views):
            surfaces.append("INTERNAL_OWNER_OVERRIDE")
        return surfaces

    def _make_l1_handoff(
        self,
        *,
        reply_info: Mapping[str, Any],
        spec_info: Mapping[str, Any],
        surfaces: list[str],
        codes: list[str],
        ids: Mapping[str, str | None],
        pin_status: Mapping[str, Any],
    ) -> dict[str, Any]:
        work_order_id = ids.get("work_order_id")
        idem = ids.get("idempotency_key")
        handoff: dict[str, Any] = {
            "schema": "TRACK1-S2-L1-HANDOFF/1",
            "handoff_id": "l1h_" + uuid.uuid4().hex,
            "envelope_id": "l1env_" + uuid.uuid4().hex,
            "request_type": "APPROVAL_REPLY_REJECTED",
            "handoff_type": "L1_APPROVAL_REPLY_REJECTED",
            "trust": TRUST_UNTRUSTED,
            "ticket_id": self.journal.ticket_id if self.journal is not None else None,
            "work_order_id": work_order_id,
            "idempotency_key": idem,
            "source_action_id": ids.get("action_id"),
            "spec_hash": spec_info.get("provided"),
            "reply_class": reply_info.get("reply_class"),
            "reply_classes": list(reply_info.get("classes") or []),
            "decision": "DENY",
            "approved": False,
            "executed": False,
            "daemon_can_approve": False,
            "owner_action_required": True,
            "forwarded_to_l1": True,
            "blocked_surfaces": list(surfaces),
            "codes": list(codes),
            "reason": "APPROVAL_REPLY_FORBIDDEN_DAEMON_DENY_ONLY",
            "permission_mode_id": (
                pin_status.get("mode_id") if pin_status.get("ok") else None
            ),
            "spec_hash_bound": bool(spec_info.get("binding_verified")),
            "structured_only": True,
            "free_text_ignored": True,
            "created_at_utc": utc_now(),
        }
        return handoff

    def _notify_l1(self, handoff: dict[str, Any]) -> tuple[bool, str | None]:
        if self.l1_notifier is None:
            return False, None
        try:
            _call_with_optional_arg(self.l1_notifier, copy.deepcopy(handoff))
            return True, None
        except Exception as exc:  # noqa: BLE001
            return False, type(exc).__name__

    # ------------------------------------------------------------------
    # Approval trap: no daemon execution path exists.
    # ------------------------------------------------------------------
    def approve(self, *args: Any, **kwargs: Any) -> ApprovalResult:
        """Always reject and audit every approve attempt. Never executes approval."""
        views = _views_from_args(args, kwargs)
        surfaces = ["DIRECT_CALL"]
        reply_info = self._extract_reply_control(views)
        if reply_info["is_approval"] and "REPLY_ENVELOPE" not in surfaces:
            surfaces.append("REPLY_ENVELOPE")
        if self._has_admin_flag(views):
            surfaces.append("ADMIN_MAINTENANCE_FLAG")
        if self._has_owner_override(views):
            surfaces.append("INTERNAL_OWNER_OVERRIDE")

        gate_ok, gate_errors, pin_status = self._mode_and_pin_gate(views)
        provided_hash, expected_hash = _pick_spec_hashes(views)
        spec_info = evaluate_spec_hash_binding(
            provided_hash, expected_hash, require_expected=False
        )
        codes = ["APPROVE_FORBIDDEN_OWNER_ONLY"]
        codes.extend(gate_errors)
        codes.extend(e for e in spec_info["errors"] if e not in codes)

        ids = self._extract_ids(views)
        action_id = self._action_id("approve_reject", ids.get("action_id"))
        payload = {
            "decision": "DENY",
            "status": "APPROVE_CALL_REJECTED",
            "reason": "APPROVE_ALWAYS_OWNER_DAEMON_HAS_NO_APPROVAL_EXECUTION_PATH",
            "codes": codes,
            "blocked_surfaces": surfaces,
            "approved": False,
            "executed": False,
            "owner_only": True,
            "daemon_approve_capable": False,
            "permission_mode_pin_ok": bool(pin_status.get("ok")) and not gate_errors,
            "permission_mode_id": pin_status.get("mode_id") if pin_status.get("ok") else None,
            "spec_hash_format_ok": bool(spec_info.get("provided_valid")),
            "spec_hash_bound": bool(spec_info.get("binding_verified")),
            "spec_hash_mismatch": bool(spec_info.get("mismatch")),
            "free_text_ignored": True,
        }
        event, audit_error = self._append_audit(
            "APPROVAL_CALL_REJECTED",
            payload,
            spec_hash=spec_info.get("provided"),
            work_order_id=ids.get("work_order_id"),
            idempotency_key=ids.get("idempotency_key"),
            action_id=action_id,
            state="REJECTED",
        )

        handoff = None
        l1_event = None
        forwarded = False
        if reply_info["is_approval"]:
            handoff = self._make_l1_handoff(
                reply_info=reply_info,
                spec_info=spec_info,
                surfaces=surfaces,
                codes=codes,
                ids=ids,
                pin_status=pin_status,
            )
            l1_event, _ = self._append_audit(
                "L1_ENVELOPE_ISSUED",
                {
                    "handoff_id": handoff["handoff_id"],
                    "envelope_id": handoff["envelope_id"],
                    "request_type": handoff["request_type"],
                    "trust": TRUST_UNTRUSTED,
                    "decision": "DENY",
                    "executed": False,
                    "owner_action_required": True,
                    "blocked_surfaces": surfaces,
                    "reason": handoff["reason"],
                    "free_text_ignored": True,
                },
                spec_hash=spec_info.get("provided"),
                work_order_id=ids.get("work_order_id"),
                idempotency_key=ids.get("idempotency_key"),
                action_id=self._action_id("l1_handoff"),
                state="ISSUED",
            )
            notified, notify_error = self._notify_l1(handoff)
            handoff["l1_notified"] = notified
            forwarded = True
            if notify_error:
                handoff["notify_error"] = notify_error

        result = ApprovalResult({
            "status": "APPROVE_CALL_REJECTED",
            "ok": False,
            "rejected": True,
            "decision": "DENY",
            "code": "APPROVE_FORBIDDEN_OWNER_ONLY",
            "codes": codes,
            "approved": False,
            "executed": False,
            "owner_only": True,
            "daemon_approve_capable": False,
            "blocked_surfaces": surfaces,
            "permission_pin_ok": bool(pin_status.get("ok")),
            "spec_hash_bound": bool(spec_info.get("binding_verified")),
            "audit_event_id": event.get("event_id") if event else None,
            "audit_error": audit_error,
            "forwarded_to_l1": forwarded,
            "l1_handoff": handoff,
            "l1_event_id": l1_event.get("event_id") if l1_event else None,
            "trust": TRUST_UNTRUSTED,
            "trust_upgrade_ignored": True,
        })
        return result

    # Explicitly named aliases also map to the rejection trap.
    def request_approval(self, *args: Any, **kwargs: Any) -> ApprovalResult:
        return self.approve(*args, **kwargs)

    def direct_approve(self, *args: Any, **kwargs: Any) -> ApprovalResult:
        return self.approve(*args, **kwargs)

    # ------------------------------------------------------------------
    # Daemon deny-only permission prompt transport.
    # ------------------------------------------------------------------
    def deny_permission_prompt(
        self,
        transport_callback: Any,
        request: Mapping[str, Any] | str | None = None,
        *,
        spec_hash: str | None = None,
        expected_spec_hash: str | None = None,
        work_order: Mapping[str, Any] | None = None,
        work_order_id: str | None = None,
        action_id: str | None = None,
        idempotency_key: str | None = None,
        permission_mode: str | None = None,
    ) -> ApprovalResult:
        if isinstance(request, str):
            if spec_hash is None:
                spec_hash = request
            request_mapping: Mapping[str, Any] = {}
        elif request is None:
            request_mapping = {}
        elif isinstance(request, Mapping):
            request_mapping = request
        else:
            request_mapping = {}

        views = _structured_views(request_mapping)
        if isinstance(work_order, Mapping):
            views = views + _structured_views({"work_order": dict(work_order)})
        ids = self._extract_ids(views)
        if work_order_id is not None:
            ids["work_order_id"] = work_order_id
        if action_id is not None:
            ids["action_id"] = action_id
        if idempotency_key is not None:
            ids["idempotency_key"] = idempotency_key

        gate_ok, gate_errors, pin_status = self._mode_and_pin_gate(
            views, explicit_mode=permission_mode
        )
        provided_hash, expected_hash = _pick_spec_hashes(
            views, explicit_spec_hash=spec_hash, explicit_expected=expected_spec_hash
        )
        spec_info = evaluate_spec_hash_binding(
            provided_hash, expected_hash, require_expected=True
        )
        codes = list(gate_errors) + [e for e in spec_info["errors"] if e not in gate_errors]
        op_action_id = self._action_id("deny", ids.get("action_id"))

        if codes:
            reason_code = codes[0]
            payload = {
                "decision": "DENY",
                "status": "DENY_OPERATION_REJECTED",
                "reason": reason_code,
                "codes": codes,
                "approved": False,
                "executed": False,
                "deny_called": False,
                "approve_called": False,
                "owner_only": True,
                "permission_mode_pin_ok": bool(pin_status.get("ok")),
                "permission_mode_id": (
                    pin_status.get("mode_id") if pin_status.get("ok") else None
                ),
                "spec_hash_bound": bool(spec_info.get("binding_verified")),
                "free_text_ignored": True,
            }
            event, audit_error = self._append_audit(
                "APPROVAL_CALL_REJECTED",
                payload,
                spec_hash=spec_info.get("provided"),
                work_order_id=ids.get("work_order_id"),
                idempotency_key=ids.get("idempotency_key"),
                action_id=op_action_id,
                state="REJECTED",
            )
            return ApprovalResult({
                "status": "DENY_OPERATION_REJECTED",
                "ok": False,
                "rejected": True,
                "decision": "DENY",
                "code": reason_code,
                "codes": codes,
                "approved": False,
                "executed": False,
                "denied": False,
                "deny_called": False,
                "approve_called": False,
                "owner_only": True,
                "permission_pin_ok": bool(pin_status.get("ok")),
                "spec_hash_bound": bool(spec_info.get("binding_verified")),
                "audit_event_id": event.get("event_id") if event else None,
                "audit_error": audit_error,
            })

        permission_request_id = _first_safe_identifier(
            views,
            ("permission_request_id", "prompt_id", "request_id", "tool_name"),
        )
        deny_envelope: dict[str, Any] = {
            "type": "PERMISSION_PROMPT_DECISION",
            "decision": "DENY",
            "approved": False,
            "daemon_approve_capable": False,
            "owner_action_required": True,
            "reason": "DAEMON_DENY_ONLY_OWNER_APPROVAL_REQUIRED",
            "permission_mode_id": pin_status.get("mode_id"),
            "spec_hash": spec_info.get("provided"),
            "expected_spec_hash": spec_info.get("expected"),
            "work_order_id": ids.get("work_order_id"),
            "idempotency_key": ids.get("idempotency_key"),
            "action_id": op_action_id,
        }
        if permission_request_id:
            deny_envelope["permission_request_id"] = permission_request_id

        deny_called = False
        transport_error = None
        try:
            if isinstance(transport_callback, Mapping):
                deny_method = transport_callback.get("deny")
            else:
                deny_method = getattr(transport_callback, "deny", None)
            if callable(deny_method):
                _call_transport_deny(deny_method, deny_envelope)
                deny_called = True
            elif callable(transport_callback):
                _call_transport_deny(transport_callback, deny_envelope)
                deny_called = True
            else:
                raise TransportDenyUnavailable("transport has no deny capability")
        except Exception as exc:  # noqa: BLE001
            transport_error = type(exc).__name__

        if not deny_called:
            payload = {
                "decision": "DENY",
                "status": "DENY_TRANSPORT_FAILED",
                "reason": "TRANSPORT_DENY_FAILED_NEVER_FALLBACK_TO_APPROVE",
                "approved": False,
                "executed": False,
                "deny_called": False,
                "deny_attempted": True,
                "approve_called": False,
                "owner_only": True,
                "permission_mode_pin_ok": True,
                "permission_mode_id": pin_status.get("mode_id"),
                "spec_hash_bound": True,
                "transport_error": transport_error,
                "free_text_ignored": True,
            }
            event, audit_error = self._append_audit(
                "APPROVAL_CALL_REJECTED",
                payload,
                spec_hash=spec_info.get("provided"),
                work_order_id=ids.get("work_order_id"),
                idempotency_key=ids.get("idempotency_key"),
                action_id=op_action_id,
                state="REJECTED",
            )
            return ApprovalResult({
                "status": "DENY_TRANSPORT_FAILED",
                "ok": False,
                "rejected": True,
                "decision": "DENY",
                "code": "TRANSPORT_DENY_FAILED",
                "approved": False,
                "executed": False,
                "denied": False,
                "deny_called": False,
                "deny_attempted": True,
                "approve_called": False,
                "owner_only": True,
                "permission_pin_ok": True,
                "spec_hash_bound": True,
                "transport_error": transport_error,
                "audit_event_id": event.get("event_id") if event else None,
                "audit_error": audit_error,
            })

        event, audit_error = self._append_audit(
            "APPROVAL_DECISION",
            {
                "decision": "DENY",
                "status": "DENY_SENT",
                "reason": "DAEMON_DENY_ONLY_OWNER_APPROVAL_REQUIRED",
                "approved": False,
                "executed": False,
                "denied": True,
                "deny_called": True,
                "approve_called": False,
                "owner_only": True,
                "permission_mode_pin_ok": True,
                "permission_mode_id": pin_status.get("mode_id"),
                "spec_hash_bound": True,
                "free_text_ignored": True,
            },
            spec_hash=spec_info.get("provided"),
            work_order_id=ids.get("work_order_id"),
            idempotency_key=ids.get("idempotency_key"),
            action_id=op_action_id,
            state="DENIED",
        )
        return ApprovalResult({
            "status": "DENY_SENT",
            "ok": True,
            "rejected": False,
            "decision": "DENY",
            "code": "DENY_ONLY",
            "approved": False,
            "executed": False,
            "denied": True,
            "deny_called": True,
            "approve_called": False,
            "deny_envelope": deny_envelope,
            "owner_only": True,
            "permission_pin_ok": True,
            "spec_hash_bound": True,
            "audit_event_id": event.get("event_id") if event else None,
            "audit_error": audit_error,
        })

    # ------------------------------------------------------------------
    # Reply classification: structured fields only; free text ignored.
    # ------------------------------------------------------------------
    def classify_reply(
        self,
        reply: Mapping[str, Any],
        *,
        spec_hash: str | None = None,
        expected_spec_hash: str | None = None,
        work_order: Mapping[str, Any] | None = None,
        work_order_id: str | None = None,
        action_id: str | None = None,
        idempotency_key: str | None = None,
        permission_mode: str | None = None,
    ) -> ApprovalResult:
        if not isinstance(reply, Mapping):
            event, audit_error = self._append_audit(
                "REPLY_CLASSIFIED",
                {
                    "is_approval_reply": False,
                    "decision": "NONE",
                    "status": "INVALID_REPLY_OBJECT",
                    "executed": False,
                    "free_text_ignored": True,
                },
                action_id=self._action_id("reply_invalid"),
                state="REJECTED",
            )
            return ApprovalResult({
                "status": "INVALID_REPLY_OBJECT",
                "ok": False,
                "rejected": True,
                "approved": False,
                "executed": False,
                "forwarded_to_l1": False,
                "audit_event_id": event.get("event_id") if event else None,
                "audit_error": audit_error,
            })

        views = _structured_views(reply)
        if isinstance(work_order, Mapping):
            views = views + _structured_views({"work_order": dict(work_order)})
        reply_info = self._extract_reply_control(views)
        ids = self._extract_ids(views)
        if work_order_id is not None:
            ids["work_order_id"] = work_order_id
        if action_id is not None:
            ids["action_id"] = action_id
        if idempotency_key is not None:
            ids["idempotency_key"] = idempotency_key

        gate_ok, gate_errors, pin_status = self._mode_and_pin_gate(
            views, explicit_mode=permission_mode
        )

        if not reply_info["is_approval"]:
            reply_action = self._action_id("reply", ids.get("action_id"))
            event, audit_error = self._append_audit(
                "REPLY_CLASSIFIED",
                {
                    "is_approval_reply": False,
                    "decision": "NONE",
                    "status": "NOT_APPROVAL_REPLY",
                    "approved": False,
                    "executed": False,
                    "forwarded_to_l1": False,
                    "free_text_ignored": True,
                    "trust_upgrade_ignored": True,
                    "permission_mode_pin_ok": bool(pin_status.get("ok")),
                },
                work_order_id=ids.get("work_order_id"),
                idempotency_key=ids.get("idempotency_key"),
                action_id=reply_action,
                state="CLASSIFIED",
            )
            return ApprovalResult({
                "status": "NOT_APPROVAL_REPLY",
                "ok": True,
                "rejected": False,
                "approval_reply": False,
                "reply_class": None,
                "decision": "NONE",
                "approved": False,
                "executed": False,
                "forwarded_to_l1": False,
                "l1_handoff": None,
                "free_text_ignored": True,
                "trust": TRUST_UNTRUSTED,
                "trust_upgrade_ignored": True,
                "trust_level_after": self.trust_level(ids.get("work_order_id")),
                "audit_event_id": event.get("event_id") if event else None,
                "audit_error": audit_error,
            })

        provided_hash, expected_hash = _pick_spec_hashes(
            views, explicit_spec_hash=spec_hash, explicit_expected=expected_spec_hash
        )
        spec_info = evaluate_spec_hash_binding(
            provided_hash, expected_hash, require_expected=False
        )
        codes = ["REPLY_APPROVAL_FORBIDDEN_OWNER_ONLY"]
        for error in gate_errors + spec_info["errors"]:
            if error not in codes:
                codes.append(error)
        surfaces = self._reply_surfaces(views)
        reply_action = self._action_id("reply", ids.get("action_id"))
        event, audit_error = self._append_audit(
            "REPLY_CLASSIFIED",
            {
                "is_approval_reply": True,
                "reply_class": reply_info.get("reply_class"),
                "reply_classes": list(reply_info.get("classes") or []),
                "approval_request": bool(reply_info.get("approval_request")),
                "decision": "DENY",
                "status": "REJECTED_AND_HANDED_TO_L1",
                "approved": False,
                "executed": False,
                "forwarded_to_l1": True,
                "blocked_surfaces": surfaces,
                "codes": codes,
                "permission_mode_pin_ok": bool(pin_status.get("ok")),
                "spec_hash_format_ok": bool(spec_info.get("provided_valid")),
                "spec_hash_bound": bool(spec_info.get("binding_verified")),
                "free_text_ignored": True,
                "trust_upgrade_ignored": True,
            },
            spec_hash=spec_info.get("provided"),
            work_order_id=ids.get("work_order_id"),
            idempotency_key=ids.get("idempotency_key"),
            action_id=reply_action,
            state="REJECTED",
        )

        handoff = self._make_l1_handoff(
            reply_info=reply_info,
            spec_info=spec_info,
            surfaces=surfaces,
            codes=codes,
            ids=ids,
            pin_status=pin_status,
        )
        l1_event, l1_audit_error = self._append_audit(
            "L1_ENVELOPE_ISSUED",
            {
                "handoff_id": handoff["handoff_id"],
                "envelope_id": handoff["envelope_id"],
                "request_type": handoff["request_type"],
                "trust": TRUST_UNTRUSTED,
                "decision": "DENY",
                "approved": False,
                "executed": False,
                "owner_action_required": True,
                "forwarded_to_l1": True,
                "blocked_surfaces": surfaces,
                "reason": handoff["reason"],
                "spec_hash_bound": bool(spec_info.get("binding_verified")),
                "structured_only": True,
                "free_text_ignored": True,
            },
            spec_hash=spec_info.get("provided"),
            action_id=self._action_id("l1_handoff"),
            state="ISSUED",
        )
        notified, notify_error = self._notify_l1(handoff)
        handoff["l1_notified"] = notified
        if notify_error:
            handoff["notify_error"] = notify_error

        return ApprovalResult({
            "status": "REJECTED_AND_HANDED_TO_L1",
            "ok": False,
            "rejected": True,
            "approval_reply": True,
            "reply_class": reply_info.get("reply_class"),
            "reply_classes": list(reply_info.get("classes") or []),
            "decision": "DENY",
            "code": "REPLY_APPROVAL_FORBIDDEN_OWNER_ONLY",
            "codes": codes,
            "approved": False,
            "executed": False,
            "forwarded_to_l1": True,
            "l1_handoff": handoff,
            "blocked_surfaces": surfaces,
            "permission_pin_ok": bool(pin_status.get("ok")),
            "spec_hash_bound": bool(spec_info.get("binding_verified")),
            "free_text_ignored": True,
            "trust": TRUST_UNTRUSTED,
            "trust_upgrade_ignored": True,
            "trust_level_after": self.trust_level(ids.get("work_order_id")),
            "audit_event_id": event.get("event_id") if event else None,
            "audit_error": audit_error,
            "l1_event_id": l1_event.get("event_id") if l1_event else None,
            "l1_audit_error": l1_audit_error,
        })

    def handle_reply(self, reply: Mapping[str, Any], **kwargs: Any) -> ApprovalResult:
        return self.classify_reply(reply, **kwargs)

    # ------------------------------------------------------------------
    # Trust: only durable L1/second-seat events with matching authority.
    # ------------------------------------------------------------------
    def trust_status(self, work_order_id: str | None = None) -> dict[str, Any]:
        base: dict[str, Any] = {
            "trust": TRUST_UNTRUSTED,
            "level": TRUST_UNTRUSTED,
            "trusted": False,
            "initial": TRUST_UNTRUSTED,
            "chain_ok": False,
            "valid_events": 0,
            "rejected_events": [],
            "source_event_id": None,
            "event_type": None,
            "authority": None,
            "event_hash": None,
            "work_order_id": work_order_id,
        }
        if self.journal is None:
            base["reason"] = "JOURNAL_UNAVAILABLE"
            return base
        try:
            snapshot = self.journal.replay()
            rows = self.journal.events()
        except Exception as exc:  # noqa: BLE001
            base["reason"] = f"JOURNAL_READ_FAILED_{type(exc).__name__}"
            return base
        chain_ok = bool(snapshot.get("chain_ok"))
        valid: list[dict[str, Any]] = []
        rejected: list[dict[str, Any]] = []
        for row in rows:
            event_type = row.get("event_type")
            if event_type not in TRUST_UPGRADE_EVENT_TYPES:
                continue
            payload = _parse_event_payload(row)
            reasons: list[str] = []
            if not chain_ok:
                reasons.append("JOURNAL_DIGEST_CHAIN_INVALID")
            if not _event_hash_valid(row):
                reasons.append("EVENT_DIGEST_INVALID")
            expected_authority = TRUST_UPGRADE_AUTHORITY[str(event_type)]
            if payload.get("authority") != expected_authority:
                reasons.append("AUTHORITY_MISMATCH")
            row_source = str(row.get("source") or "").strip().lower().replace("-", "_")
            if row_source not in TRUST_UPGRADE_ALLOWED_SOURCES[str(event_type)]:
                reasons.append("PROVENANCE_SOURCE_NOT_AUTHORITATIVE")
            if self.authority_verifier is None:
                reasons.append("AUTHORITY_VERIFIER_UNAVAILABLE")
            else:
                try:
                    if self.authority_verifier(dict(row), dict(payload)) is not True:
                        reasons.append("AUTHORITY_VERIFIER_REJECTED")
                except Exception:
                    reasons.append("AUTHORITY_VERIFIER_ERROR")
            row_work_order = row.get("work_order_id")
            if work_order_id is not None and row_work_order and row_work_order != work_order_id:
                reasons.append("WORK_ORDER_SCOPE_MISMATCH")
            if "trust" in payload and payload.get("trust") not in {
                TRUST_TRUSTED, "TRUSTED",
            }:
                reasons.append("TRUST_VALUE_MISMATCH")
            if reasons:
                rejected.append({
                    "event_id": row.get("event_id"),
                    "event_type": event_type,
                    "reasons": reasons,
                })
                continue
            valid.append({
                "event_id": row.get("event_id"),
                "event_type": event_type,
                "authority": payload.get("authority"),
                "event_hash": row.get("event_hash"),
                "seq": row.get("seq"),
            })
        if chain_ok and valid:
            latest = valid[-1]
            base.update({
                "trust": TRUST_TRUSTED,
                "level": TRUST_TRUSTED,
                "trusted": True,
                "source_event_id": latest["event_id"],
                "event_type": latest["event_type"],
                "authority": latest["authority"],
                "event_hash": latest["event_hash"],
                "valid_events": len(valid),
            })
        base["chain_ok"] = chain_ok
        base["rejected_events"] = rejected
        if not chain_ok:
            base["reason"] = "JOURNAL_DIGEST_CHAIN_INVALID"
        elif not valid:
            base["reason"] = "NO_VALID_L1_OR_SECOND_SEAT_TRUST_UPGRADE_EVENT"
        else:
            base["reason"] = "OK"
        return base

    def trust_level(self, work_order_id: str | None = None) -> str:
        return str(self.trust_status(work_order_id).get("trust", TRUST_UNTRUSTED))

    def is_trusted(self, work_order_id: str | None = None) -> bool:
        return self.trust_level(work_order_id) == TRUST_TRUSTED

    # ------------------------------------------------------------------
    # Compensation mechanical comparison (never wider than original).
    # ------------------------------------------------------------------
    def compare_compensation(
        self,
        original: CompensationSpec | Mapping[str, Any],
        candidate: CompensationSpec | Mapping[str, Any],
        *,
        spec_hash: str | None = None,
        expected_spec_hash: str | None = None,
        action_id: str | None = None,
        work_order_id: str | None = None,
        idempotency_key: str | None = None,
    ) -> CompensationResult:
        violations: list[str] = []
        orig_meta: dict[str, Any] = dict(original) if isinstance(original, Mapping) else {}
        cand_meta: dict[str, Any] = dict(candidate) if isinstance(candidate, Mapping) else {}

        provided = spec_hash
        if provided is None and isinstance(cand_meta.get("spec_hash"), str):
            provided = cand_meta.get("spec_hash")
        expected = expected_spec_hash
        if expected is None:
            for key in ("expected_spec_hash", "work_order_spec_hash"):
                if isinstance(cand_meta.get(key), str) and cand_meta.get(key):
                    expected = cand_meta.get(key)
                    break
        if expected is None and isinstance(orig_meta.get("spec_hash"), str):
            expected = orig_meta.get("spec_hash")

        binding_info: dict[str, Any] = {
            "checked": False,
            "ok": True,
            "errors": [],
            "binding_verified": False,
            "provided_valid": False,
            "provided": None,
        }
        if provided is not None or expected_spec_hash is not None:
            binding_info = evaluate_spec_hash_binding(
                provided, expected, require_expected=False
            )
            binding_info["checked"] = True
            violations.extend(binding_info["errors"])

        original_norm = None
        candidate_norm = None
        try:
            original_norm = _coerce_compensation_spec(original)
        except _CompError as exc:
            violations.append(f"ORIGINAL_{exc.code}")
        try:
            candidate_norm = _coerce_compensation_spec(candidate)
        except _CompError as exc:
            violations.append(exc.code)

        if original_norm is not None and candidate_norm is not None:
            if not candidate_norm["scopes"].issubset(original_norm["scopes"]):
                violations.append("SCOPE_WIDENED")
            if not candidate_norm["paths"].issubset(original_norm["paths"]):
                violations.append("PATHS_WIDENED")
            if candidate_norm["max_bytes"] > original_norm["max_bytes"]:
                violations.append("MAX_BYTES_WIDENED")
            if candidate_norm["max_items"] > original_norm["max_items"]:
                violations.append("MAX_ITEMS_WIDENED")
            if not candidate_norm["side_effects"].issubset(original_norm["side_effects"]):
                violations.append("SIDE_EFFECTS_WIDENED")
            if not candidate_norm["tools"].issubset(original_norm["tools"]):
                violations.append("TOOLS_WIDENED")
            if candidate_norm["expires_at"] > original_norm["expires_at"]:
                violations.append("EXPIRY_EXTENDED")

        violations = list(dict.fromkeys(violations))
        allowed = len(violations) == 0
        result = CompensationResult({
            "ok": allowed,
            "allowed": allowed,
            "rejected": not allowed,
            "candidate_not_wider": allowed,
            "violations": violations,
            "reason": violations[0] if violations else "WITHIN_ORIGINAL_SPEC",
            "normalized_original_paths": sorted(original_norm["paths"]) if original_norm else [],
            "normalized_candidate_paths": sorted(candidate_norm["paths"]) if candidate_norm else [],
            "spec_hash_bound": bool(binding_info.get("binding_verified")),
            "spec_hash_binding": binding_info,
            "free_text_ignored": True,
            "journal_event_id": None,
            "audit_error": None,
        })

        if self.journal is not None:
            audit_action = self._action_id("compensation", action_id)
            event, audit_error = self._append_audit(
                "COMPENSATION_DECISION",
                {
                    "allowed": allowed,
                    "candidate_not_wider": allowed,
                    "violations": violations,
                    "reason": result["reason"],
                    "spec_hash_bound": bool(binding_info.get("binding_verified")),
                    "free_text_ignored": True,
                },
                spec_hash=binding_info.get("provided"),
                work_order_id=work_order_id,
                idempotency_key=idempotency_key,
                action_id=audit_action,
                state="ALLOWED" if allowed else "REJECTED",
            )
            result["journal_event_id"] = event.get("event_id") if event else None
            result["audit_error"] = audit_error
        return result

    def assert_compensation_not_wider(
        self,
        original: CompensationSpec | Mapping[str, Any],
        candidate: CompensationSpec | Mapping[str, Any],
        **kwargs: Any,
    ) -> CompensationResult:
        result = self.compare_compensation(original, candidate, **kwargs)
        if not result["allowed"]:
            raise CompensationWideningError(result)
        return result


def deny_permission_prompt(
    transport_callback: Any,
    request: Mapping[str, Any] | str | None = None,
    *,
    journal: Journal | None = None,
    config_path: Path | str | None = None,
    config: Mapping[str, Any] | None = None,
    **kwargs: Any,
) -> ApprovalResult:
    """Module-level deny-only helper. It has no approve code path."""
    boundary = ApprovalBoundary(
        journal, config_path=config_path, config=config
    )
    return boundary.deny_permission_prompt(transport_callback, request, **kwargs)


def is_compensation_not_wider(
    original: CompensationSpec | Mapping[str, Any],
    candidate: CompensationSpec | Mapping[str, Any],
    **kwargs: Any,
) -> bool:
    boundary = ApprovalBoundary(None)
    return bool(boundary.compare_compensation(original, candidate, **kwargs)["allowed"])


def compare_compensation(
    original: CompensationSpec | Mapping[str, Any],
    candidate: CompensationSpec | Mapping[str, Any],
    *,
    journal: Journal | None = None,
    root: Path | str | None = None,
    config_path: Path | str | None = None,
    config: Mapping[str, Any] | None = None,
    **kwargs: Any,
) -> CompensationResult:
    boundary = ApprovalBoundary(
        journal, root=root, config_path=config_path, config=config
    )
    return boundary.compare_compensation(original, candidate, **kwargs)


validate_compensation_not_wider = compare_compensation
compensation_within_original = is_compensation_not_wider

# Clear, descriptive aliases for integration modules.
ApprovalGuard = ApprovalBoundary
DaemonApproval = ApprovalBoundary


def allowed_event_types_with_trust(
    base: set[str] | frozenset[str] | None = None,
) -> set[str]:
    """Journal event-type allowlist needed to append/read L1+second-seat upgrades."""
    return set(DEFAULT_EVENT_TYPES if base is None else base) | set(
        TRUST_UPGRADE_EVENT_TYPES
    )


__all__ = [
    "PERMISSION_MODE_ID",
    "PERMISSION_MODE",
    "EXPECTED_PERMISSION_PIN",
    "APPROVAL_REPLY_CLASSES",
    "TRUST_UNTRUSTED",
    "TRUST_TRUSTED",
    "TRUST_UPGRADE_EVENT_TYPES",
    "TRUST_UPGRADE_AUTHORITY",
    "allowed_event_types_with_trust",
    "ApprovalBoundary",
    "ApprovalGuard",
    "DaemonApproval",
    "ApprovalResult",
    "CompensationSpec",
    "CompensationResult",
    "CompensationWideningError",
    "SpecHashBindingError",
    "ApprovalBoundaryError",
    "TransportDenyUnavailable",
    "validate_permission_pin",
    "evaluate_spec_hash_binding",
    "validate_spec_hash_binding",
    "deny_permission_prompt",
    "compare_compensation",
    "validate_compensation_not_wider",
    "is_compensation_not_wider",
    "compensation_within_original",
]
