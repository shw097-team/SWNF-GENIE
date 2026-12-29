from __future__ import annotations

import hmac
import json
import re
import uuid
from pathlib import Path
from typing import Any, Callable, Mapping

from .config import load_l1_config, project_root
from .journal import (
    ACTION_RE,
    DEFAULT_EVENT_TYPES,
    EVENT_RE,
    HASH_RE,
    IDEMPOTENCY_RE,
    JournalPayloadRejected,
    validate_event_payload,
)
from .util import canonical_json, object_digest, sha256_prefixed, utc_now

ENVELOPE_SCHEMA = "TRACK1-S2-L1-ENVELOPE/1"
STATUS_RESPONSE_SCHEMA = "TRACK1-S2-L1-STATUS-RESPONSE/1"
EVENT_CALLBACK_SCHEMA = "TRACK1-S2-L1-EVENT-CALLBACK/1"
DECISION_SCHEMA = "TRACK1-S2-L1-DECISION/1"

DAEMON_TRUST = "untrusted"
DEFAULT_DAEMON_ID = "courier2-daemon:TRACK1-DAEMON-S2-2026-12-29"
SUPPORTED_REQUEST_TYPES = frozenset({"DISPATCH_REQUEST", "STATUS_QUERY", "EVENT_CALLBACK"})

ENVELOPE_REQUIRED_FIELDS = (
    "schema",
    "envelope_id",
    "issued_by",
    "request_type",
    "ticket_id",
    "work_order_id",
    "category",
    "target_seat",
    "partition",
    "spec_hash",
    "idempotency_key",
    "trust",
    "structured_fields",
    "envelope_digest",
)
ENVELOPE_OPTIONAL_FIELDS = ("issued_at_utc", "identity_source")
ENVELOPE_ALLOWED_FIELDS = frozenset(ENVELOPE_REQUIRED_FIELDS + ENVELOPE_OPTIONAL_FIELDS)

DECISION_REQUIRED_FIELDS = (
    "envelope_id",
    "request_type",
    "ticket_id",
    "work_order_id",
    "category",
    "target_seat",
    "partition",
    "spec_hash",
    "idempotency_key",
    "trust",
)

EVENT_CALLBACK_REQUIRED_FIELDS = (
    "schema",
    "trust",
    "event_type",
    "event_id",
    "ticket_id",
    "action_id",
    "work_order_id",
    "idempotency_key",
    "dispatch_id",
    "spec_hash",
    "state",
    "payload",
    "payload_digest",
    "event_digest",
)
EVENT_CALLBACK_ALLOWED_FIELDS = frozenset(EVENT_CALLBACK_REQUIRED_FIELDS + ("auth",))
EVENT_CALLBACK_AUTH_ALLOWED_FIELDS = frozenset({"scheme", "token_hash", "identity_header"})

ENVELOPE_ID_RE = re.compile(r"^env_[0-9a-f]{16,64}$")
EVENT_ID_RE = re.compile(r"^[A-Za-z0-9._:-]{1,160}$")
STATE_RE = re.compile(r"^[A-Za-z0-9._:-]{1,64}$")
PARTITION_RE = re.compile(r"^[A-Za-z0-9._-]+(?:/[A-Za-z0-9._-]+)*$")
ID_RE = re.compile(r"^[A-Za-z0-9._:@/-]{1,160}$")

_DEFAULT_FREE_TEXT_FIELDS = (
    "body", "note", "notes", "free_text", "comment", "message", "subject",
)
_RAW_SECRET_KEY_EXACT = {
    "prompt", "full_prompt", "question", "content", "token", "bearer",
    "authorization", "password", "secret", "api_key", "apikey", "credential",
    "raw_token", "access_token", "refresh_token", "private_key",
}
_RAW_SECRET_KEY_FRAGMENTS = (
    "secret", "password", "authorization", "bearer", "api_key", "apikey",
    "credential", "private_key",
)
_EVENT_PAYLOAD_ALLOWED_EXACT = frozenset({
    "event_id", "event_type", "ticket_id", "action_id", "work_order_id",
    "idempotency_key", "dispatch_id", "spec_hash", "state", "prev_hash",
    "event_hash", "payload_digest", "reason_code", "reason_codes", "trust",
    "schema", "seq", "ts_utc", "source",
})
_EVENT_PAYLOAD_KEY_RE = re.compile(
    r"^[a-z][a-z0-9_]*_(?:id|ids|digest|hash|state|count)$"
)


class L1Error(RuntimeError):
    """Base class for L1 control-plane errors."""


class L1ValidationError(L1Error, ValueError):
    """Raised when a structured L1 object fails fail-closed validation."""


class L1EnvelopeRejected(L1ValidationError):
    """Raised when a dispatch envelope violates the daemon identity/contract."""


def _resolve_config(config: Mapping[str, Any] | None) -> dict[str, Any]:
    if config is None:
        return load_l1_config(project_root())
    if not isinstance(config, Mapping):
        raise L1ValidationError("CONFIG_MUST_BE_OBJECT")
    return dict(config)


def _ignored_free_text_fields(cfg: Mapping[str, Any]) -> set[str]:
    values = cfg.get("ignored_free_text_fields") or _DEFAULT_FREE_TEXT_FIELDS
    return {str(v).lower() for v in values} | set(_DEFAULT_FREE_TEXT_FIELDS)


def _is_structured_event_key(key: str) -> bool:
    return key in _EVENT_PAYLOAD_ALLOWED_EXACT or bool(
        _EVENT_PAYLOAD_KEY_RE.match(key)
    )


def _scan_keys(value: Any, *, free_text_keys: set[str], path: str = "$") -> None:
    if isinstance(value, Mapping):
        for key, child in value.items():
            if not isinstance(key, str):
                raise L1ValidationError(f"NON_STRING_KEY:{path}")
            kl = key.lower()
            if kl in free_text_keys:
                raise L1ValidationError(f"FREE_TEXT_FIELD_FORBIDDEN:{path}.{key}")
            if kl in _RAW_SECRET_KEY_EXACT:
                raise L1ValidationError(f"RAW_SECRET_FIELD_FORBIDDEN:{path}.{key}")
            if any(frag in kl for frag in _RAW_SECRET_KEY_FRAGMENTS):
                raise L1ValidationError(f"RAW_SECRET_FIELD_FORBIDDEN:{path}.{key}")
            if "token" in kl and not kl.endswith(("_digest", "_hash", "_hashes")):
                raise L1ValidationError(f"RAW_TOKEN_FIELD_FORBIDDEN:{path}.{key}")
            if "prompt" in kl and not kl.endswith("_digest"):
                raise L1ValidationError(f"RAW_PROMPT_FIELD_FORBIDDEN:{path}.{key}")
            _scan_keys(child, free_text_keys=free_text_keys, path=f"{path}.{key}")
    elif isinstance(value, (list, tuple)):
        for idx, child in enumerate(value):
            _scan_keys(child, free_text_keys=free_text_keys, path=f"{path}[{idx}]")
    elif isinstance(value, str):
        if len(value) > 4096:
            raise L1ValidationError(f"STRING_TOO_LONG:{path}")
    elif value is not None and not isinstance(value, (bool, int, float)):
        raise L1ValidationError(f"NON_JSON_VALUE:{path}")


def _validate_json_object(
    value: Any,
    *,
    name: str,
    free_text_keys: set[str],
    validate_with_journal: bool = True,
) -> dict[str, Any]:
    if not isinstance(value, Mapping):
        raise L1ValidationError(f"{name}_MUST_BE_OBJECT")
    _scan_keys(value, free_text_keys=free_text_keys, path=f"$.{name}")
    try:
        if validate_with_journal:
            rendered = validate_event_payload(dict(value))
            return json.loads(rendered)
        rendered = canonical_json(value)
    except (JournalPayloadRejected, TypeError, ValueError) as exc:
        raise L1ValidationError(f"{name}_SCHEMA_REJECTED") from None
    if len(rendered.encode("utf-8")) > 32768:
        raise L1ValidationError(f"{name}_TOO_LARGE")
    return json.loads(rendered)


def _validate_required_text(name: str, value: Any, pattern: re.Pattern[str]) -> str:
    if not isinstance(value, str) or not value.strip():
        raise L1ValidationError(f"MISSING_OR_INVALID_{name.upper()}")
    if not pattern.match(value):
        raise L1ValidationError(f"INVALID_{name.upper()}")
    return value


def _validate_spec_hash(value: Any) -> str:
    if not isinstance(value, str) or not HASH_RE.match(value):
        raise L1ValidationError("INVALID_SPEC_HASH")
    return value


def _validate_idempotency_key(value: Any) -> str:
    if not isinstance(value, str) or not IDEMPOTENCY_RE.match(value):
        raise L1ValidationError("INVALID_IDEMPOTENCY_KEY")
    return value


def _validate_ticket(ticket_id: Any, cfg: Mapping[str, Any]) -> str:
    expected = str(cfg.get("ticket_id") or "")
    if not isinstance(ticket_id, str) or not ticket_id:
        raise L1ValidationError("MISSING_TICKET_ID")
    if expected and ticket_id != expected:
        raise L1ValidationError("TICKET_ID_MISMATCH")
    return ticket_id


def _validate_partition(value: Any) -> str:
    if not isinstance(value, str) or not PARTITION_RE.match(value):
        raise L1ValidationError("INVALID_PARTITION")
    if any(part in (".", "..") for part in value.split("/")):
        raise L1ValidationError("INVALID_PARTITION")
    return value


def _validate_request_type(value: Any, *, allow_any: bool = False) -> str:
    if not isinstance(value, str) or not value.strip():
        raise L1ValidationError("MISSING_REQUEST_TYPE")
    if not allow_any and value not in SUPPORTED_REQUEST_TYPES:
        raise L1ValidationError("UNSUPPORTED_REQUEST_TYPE")
    return value


def _validate_trust(value: Any) -> str:
    if not isinstance(value, str) or not hmac.compare_digest(value, DAEMON_TRUST):
        raise L1ValidationError("TRUST_MUST_BE_UNTRUSTED")
    return DAEMON_TRUST


def _envelope_digest(envelope: Mapping[str, Any]) -> str:
    body = {k: v for k, v in envelope.items() if k != "envelope_digest"}
    return object_digest(body)


def _named_factory() -> str:
    return "daemon-" + uuid.uuid4().hex


def build_dispatch_request(
    caller_request: Mapping[str, Any] | None = None,
    *,
    daemon_id: str = DEFAULT_DAEMON_ID,
    config: Mapping[str, Any] | None = None,
    **fields: Any,
) -> dict[str, Any]:
    """Build a dispatch request envelope with daemon-generated identity.

    Any caller-supplied ``envelope_id``, ``issued_by``, ``envelope_digest``,
    ``trust`` or free-text field is ignored.  The envelope identity and digest
    are generated here on the daemon side.
    """

    cfg = _resolve_config(config)
    free_text_keys = _ignored_free_text_fields(cfg)
    if caller_request is None:
        raw: dict[str, Any] = {}
    elif isinstance(caller_request, Mapping):
        raw = dict(caller_request)
    else:
        raise L1EnvelopeRejected("DISPATCH_REQUEST_MUST_BE_OBJECT")
    if fields:
        raw.update(fields)

    _validate_required_text("daemon_id", daemon_id, ACTION_RE)
    request_type = _validate_request_type(raw.get("request_type", "DISPATCH_REQUEST"))
    if request_type != "DISPATCH_REQUEST":
        raise L1EnvelopeRejected("REQUEST_TYPE_MUST_BE_DISPATCH_REQUEST")

    ticket_id = _validate_ticket(raw.get("ticket_id", cfg.get("ticket_id")), cfg)
    work_order_id = _validate_required_text("work_order_id", raw.get("work_order_id"), ACTION_RE)
    category = _validate_required_text("category", raw.get("category"), ID_RE)
    target_seat = _validate_required_text("target_seat", raw.get("target_seat"), ID_RE)
    partition = _validate_partition(raw.get("partition"))
    spec_hash = _validate_spec_hash(raw.get("spec_hash"))
    idempotency_key = _validate_idempotency_key(raw.get("idempotency_key"))
    structured_fields = _validate_json_object(
        raw.get("structured_fields", {}),
        name="structured_fields",
        free_text_keys=free_text_keys,
    )

    envelope_id = "env_" + uuid.uuid4().hex
    if not ENVELOPE_ID_RE.match(envelope_id):
        raise L1EnvelopeRejected("DAEMON_ENVELOPE_ID_GENERATION_FAILED")

    envelope: dict[str, Any] = {
        "schema": ENVELOPE_SCHEMA,
        "envelope_id": envelope_id,
        "issued_by": daemon_id,
        "request_type": "DISPATCH_REQUEST",
        "ticket_id": ticket_id,
        "work_order_id": work_order_id,
        "category": category,
        "target_seat": target_seat,
        "partition": partition,
        "spec_hash": spec_hash,
        "idempotency_key": idempotency_key,
        "trust": DAEMON_TRUST,
        "structured_fields": structured_fields,
        "issued_at_utc": utc_now(),
        "identity_source": "DAEMON_GENERATED_ONLY",
        "envelope_digest": "",
    }
    envelope["envelope_digest"] = _envelope_digest(envelope)
    validate_envelope(envelope, config=cfg)
    return envelope


def validate_envelope(
    envelope: Mapping[str, Any],
    *,
    config: Mapping[str, Any] | None = None,
) -> bool:
    cfg = _resolve_config(config)
    free_text_keys = _ignored_free_text_fields(cfg)
    if not isinstance(envelope, Mapping):
        raise L1EnvelopeRejected("ENVELOPE_MUST_BE_OBJECT")
    keys = set(envelope.keys())
    missing = [k for k in ENVELOPE_REQUIRED_FIELDS if k not in keys]
    if missing:
        raise L1EnvelopeRejected("ENVELOPE_MISSING_FIELDS:" + ",".join(missing))
    extra = sorted(keys - set(ENVELOPE_ALLOWED_FIELDS))
    if extra:
        raise L1EnvelopeRejected("ENVELOPE_UNEXPECTED_FIELDS:" + ",".join(extra))
    _scan_keys(envelope, free_text_keys=free_text_keys, path="$.envelope")
    if envelope.get("schema") != ENVELOPE_SCHEMA:
        raise L1EnvelopeRejected("ENVELOPE_SCHEMA_MISMATCH")
    if not isinstance(envelope.get("envelope_id"), str) or not ENVELOPE_ID_RE.match(
        envelope["envelope_id"]
    ):
        raise L1EnvelopeRejected("ENVELOPE_ID_NOT_DAEMON_GENERATED")
    _validate_required_text("issued_by", envelope.get("issued_by"), ACTION_RE)
    _validate_request_type(envelope.get("request_type"), allow_any=False)
    if envelope.get("request_type") != "DISPATCH_REQUEST":
        raise L1EnvelopeRejected("REQUEST_TYPE_MUST_BE_DISPATCH_REQUEST")
    _validate_ticket(envelope.get("ticket_id"), cfg)
    _validate_required_text("work_order_id", envelope.get("work_order_id"), ACTION_RE)
    _validate_required_text("category", envelope.get("category"), ID_RE)
    _validate_required_text("target_seat", envelope.get("target_seat"), ID_RE)
    _validate_partition(envelope.get("partition"))
    _validate_spec_hash(envelope.get("spec_hash"))
    _validate_idempotency_key(envelope.get("idempotency_key"))
    _validate_trust(envelope.get("trust"))
    _validate_json_object(
        envelope.get("structured_fields"),
        name="structured_fields",
        free_text_keys=free_text_keys,
    )
    digest = envelope.get("envelope_digest")
    if not isinstance(digest, str) or not hmac.compare_digest(
        digest, _envelope_digest(envelope)
    ):
        raise L1EnvelopeRejected("ENVELOPE_DIGEST_MISMATCH")
    return True


def _selected_decision_fields(
    structured: Mapping[str, Any], cfg: Mapping[str, Any]
) -> dict[str, Any]:
    allowed = set(cfg.get("structured_only_decision_fields") or ())
    free_text_keys = _ignored_free_text_fields(cfg)
    selected: dict[str, Any] = {}
    for key in sorted(allowed):
        if key.lower() in free_text_keys:
            continue
        if key in structured:
            selected[key] = structured[key]
    return selected


def decide(
    structured: Mapping[str, Any] | Any,
    free_text: Any = None,
    *,
    config: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Evaluate a control-plane decision using structured fields only.

    ``free_text`` is accepted for interface compatibility and intentionally
    never inspected or used.  Missing required structured fields always
    yields a fail-closed DENY, even when free text contains values for them.
    """

    del free_text  # Free text is never a decision input.
    cfg = _resolve_config(config)
    free_text_keys = _ignored_free_text_fields(cfg)
    reasons: list[str] = []
    selected: dict[str, Any] = {}
    if not isinstance(structured, Mapping):
        reasons.append("STRUCTURED_INPUT_MUST_BE_OBJECT")
    else:
        selected = _selected_decision_fields(structured, cfg)
        try:
            _scan_keys(selected, free_text_keys=free_text_keys, path="$.structured")
        except L1ValidationError:
            reasons.append("STRUCTURED_FIELD_SCAN_REJECTED")
        for field in DECISION_REQUIRED_FIELDS:
            value = selected.get(field)
            if value is None or (isinstance(value, str) and not value.strip()):
                reasons.append(f"MISSING_STRUCTURED_FIELD:{field}")

    if not reasons:
        try:
            _validate_request_type(selected.get("request_type"))
            _validate_ticket(selected.get("ticket_id"), cfg)
            _validate_required_text(
                "envelope_id", selected.get("envelope_id"), ENVELOPE_ID_RE
            )
            _validate_required_text(
                "work_order_id", selected.get("work_order_id"), ACTION_RE
            )
            _validate_required_text("category", selected.get("category"), ID_RE)
            _validate_required_text(
                "target_seat", selected.get("target_seat"), ID_RE
            )
            _validate_partition(selected.get("partition"))
            _validate_spec_hash(selected.get("spec_hash"))
            _validate_idempotency_key(selected.get("idempotency_key"))
            _validate_trust(selected.get("trust"))
        except L1ValidationError as exc:
            reasons.append(str(exc))

    reply_class = selected.get("reply_class")
    approval_classes = {
        str(v).upper() for v in (cfg.get("approval_reply_classes") or ())
    }
    requires_l1 = False
    reply_values: list[Any]
    if isinstance(reply_class, (list, tuple, set, frozenset)):
        reply_values = list(reply_class)
    else:
        reply_values = [reply_class]
    if any(
        isinstance(v, str) and v.strip().upper() in approval_classes
        for v in reply_values
    ):
        reasons.append("APPROVAL_REPLY_CLASS_L1_ONLY")
        requires_l1 = True
    decision_field = selected.get("decision")
    decision_values = (
        list(decision_field)
        if isinstance(decision_field, (list, tuple, set, frozenset))
        else [decision_field]
    )
    if any(
        isinstance(v, str) and v.strip().upper() in {
            "APPROVE", "APPROVED", "APPROVAL", "ALLOW",
        }
        for v in decision_values
    ):
        reasons.append("APPROVAL_NEVER_DAEMON_AUTHORITY")
        requires_l1 = True

    digest_input = canonical_json(selected)
    decision_result = {
        "schema": DECISION_SCHEMA,
        "policy": "STRUCTURED_ONLY_DECISION_V1",
        "decision": "ACCEPT_STRUCTURED_ONLY" if not reasons else "DENY",
        "allowed": not reasons,
        "fail_closed": bool(reasons),
        "reason_codes": reasons,
        "requires_l1_review": requires_l1,
        "free_text_used": False,
        "free_text_ignored": True,
        "decision_fields_read": sorted(selected.keys()),
        "structured_digest": sha256_prefixed(digest_input),
        "trust": DAEMON_TRUST,
    }
    return decision_result


def evaluate_policy(
    structured: Mapping[str, Any] | Any,
    free_text: Any = None,
    *,
    config: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Alias for :func:`decide`."""

    return decide(structured, free_text, config=config)


def _invoke_status_handler(handler: Any, request: Mapping[str, Any]) -> Any:
    if callable(handler) and not hasattr(handler, "get_secret"):
        return handler(dict(request))
    for attr_name in ("status_query", "snapshot", "status"):
        attr = getattr(handler, attr_name, None)
        if callable(attr):
            return attr(dict(request))
        if attr is not None and attr_name == "status":
            return attr
    if callable(handler):
        return handler(dict(request))
    raise L1Error("STATUS_HANDLER_UNAVAILABLE")


def _status_failure(
    cfg: Mapping[str, Any],
    reasons: list[str],
    *,
    request_type: str | None = None,
    digest: str | None = None,
    handler_called: bool = False,
    ignored_keys: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "schema": STATUS_RESPONSE_SCHEMA,
        "ok": False,
        "trust": DAEMON_TRUST,
        "read_only": True,
        "decision": "DENY",
        "fail_closed": True,
        "reason_codes": reasons,
        "request_type": request_type,
        "ticket_id": str(cfg.get("ticket_id") or ""),
        "structured_request_digest": digest,
        "handler_called": handler_called,
        "ignored_input_keys": ignored_keys or [],
        "status": None,
        "claim_ceiling": "TEST_ENV_ONLY",
        "host_authenticity_verified": False,
    }


def status_query(
    handler: Callable[[Mapping[str, Any]], Any] | Any,
    structured_request: Mapping[str, Any] | Any,
    *,
    config: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Run a read-only L1 status query against ``handler``.

    Only configured structured decision fields are forwarded to ``handler``.
    Free-text fields and unknown fields are dropped before the call and can
    never influence the status snapshot.  Missing structured fields fail
    closed without calling the handler.
    """

    cfg = _resolve_config(config)
    free_text_keys = _ignored_free_text_fields(cfg)
    allowed = set(cfg.get("structured_only_decision_fields") or ())

    if not isinstance(structured_request, Mapping):
        return _status_failure(cfg, ["STRUCTURED_REQUEST_MUST_BE_OBJECT"])

    reasons: list[str] = []
    sanitized: dict[str, Any] = {}
    ignored_keys: list[str] = []
    for key, value in structured_request.items():
        if not isinstance(key, str):
            reasons.append("NON_STRING_REQUEST_KEY")
            continue
        if key.lower() in free_text_keys or key not in allowed:
            ignored_keys.append(key)
            continue
        sanitized[key] = value

    if "request_type" not in sanitized or not isinstance(sanitized["request_type"], str):
        reasons.append("MISSING_STRUCTURED_FIELD:request_type")
    elif sanitized["request_type"] != "STATUS_QUERY":
        reasons.append("INVALID_STATUS_REQUEST_TYPE")
    if "ticket_id" not in sanitized or not isinstance(sanitized["ticket_id"], str):
        reasons.append("MISSING_STRUCTURED_FIELD:ticket_id")
    else:
        try:
            _validate_ticket(sanitized.get("ticket_id"), cfg)
        except L1ValidationError as exc:
            reasons.append(str(exc))
    try:
        _scan_keys(sanitized, free_text_keys=free_text_keys, path="$.status_request")
    except L1ValidationError:
        reasons.append("STRUCTURED_REQUEST_SCAN_REJECTED")

    try:
        request_digest = object_digest(sanitized)
    except (TypeError, ValueError):
        request_digest = None
        reasons.append("STRUCTURED_REQUEST_NOT_SERIALIZABLE")

    if reasons:
        return _status_failure(
            cfg,
            reasons,
            request_type=str(sanitized.get("request_type") or "") or None,
            digest=request_digest,
            handler_called=False,
            ignored_keys=sorted(set(ignored_keys)),
        )

    handler_called = False
    try:
        handler_called = True
        snapshot = _invoke_status_handler(handler, sanitized)
        canonical_json(snapshot)
    except Exception as exc:  # noqa: BLE001 - fail closed without leaking text
        return _status_failure(
            cfg,
            ["STATUS_HANDLER_ERROR:" + type(exc).__name__],
            request_type="STATUS_QUERY",
            digest=request_digest,
            handler_called=handler_called,
            ignored_keys=sorted(set(ignored_keys)),
        )

    return {
        "schema": STATUS_RESPONSE_SCHEMA,
        "ok": True,
        "trust": DAEMON_TRUST,
        "read_only": True,
        "decision": "ACCEPT_STRUCTURED_ONLY",
        "fail_closed": False,
        "reason_codes": [],
        "request_type": "STATUS_QUERY",
        "ticket_id": str(sanitized.get("ticket_id")),
        "structured_request_digest": request_digest,
        "handler_called": True,
        "ignored_input_keys": sorted(set(ignored_keys)),
        "status": snapshot,
        "claim_ceiling": "TEST_ENV_ONLY",
        "host_authenticity_verified": False,
    }


def _validate_event_id(value: Any) -> str:
    if not isinstance(value, str) or not EVENT_ID_RE.match(value):
        raise L1ValidationError("INVALID_EVENT_ID")
    return value


def _validate_event_state(value: Any) -> str:
    if not isinstance(value, str) or not STATE_RE.match(value):
        raise L1ValidationError("INVALID_STATE")
    return value


def _validate_optional_ids(
    *, action_id: Any, work_order_id: Any, idempotency_key: Any,
    dispatch_id: Any, spec_hash: Any
) -> None:
    if action_id is not None:
        _validate_required_text("action_id", action_id, ACTION_RE)
    if work_order_id is not None:
        _validate_required_text("work_order_id", work_order_id, ACTION_RE)
    if idempotency_key is not None:
        _validate_idempotency_key(idempotency_key)
    if dispatch_id is not None:
        if not isinstance(dispatch_id, str) or not dispatch_id or len(dispatch_id) > 160:
            raise L1ValidationError("INVALID_DISPATCH_ID")
    if spec_hash is not None:
        _validate_spec_hash(spec_hash)


def _validate_event_payload_object(
    payload: Any,
    *,
    event_type: str,
    free_text_keys: set[str],
    allowed_event_types: set[str],
) -> dict[str, Any]:
    if not isinstance(payload, Mapping):
        raise L1ValidationError("EVENT_PAYLOAD_MUST_BE_OBJECT")
    _scan_keys(payload, free_text_keys=free_text_keys, path="$.payload")
    for key in payload.keys():
        if not isinstance(key, str) or not _is_structured_event_key(key):
            raise L1ValidationError("EVENT_PAYLOAD_KEY_NOT_ID_DIGEST_STATE")
    try:
        rendered = validate_event_payload(
            dict(payload),
            event_type=event_type,
            allowed_event_types=allowed_event_types,
        )
    except JournalPayloadRejected as exc:
        raise L1ValidationError("EVENT_PAYLOAD_SCHEMA_REJECTED") from None
    return json.loads(rendered)


def _event_auth_token_hash(value: Any) -> str:
    if not isinstance(value, str) or not HASH_RE.match(value):
        raise L1ValidationError("EVENT_AUTH_TOKEN_HASH_INVALID")
    return value


def build_event_callback(
    event_type: str,
    *,
    event_id: str | None = None,
    ticket_id: str | None = None,
    action_id: str | None = None,
    work_order_id: str | None = None,
    idempotency_key: str | None = None,
    dispatch_id: str | None = None,
    spec_hash: str | None = None,
    state: str,
    payload: Mapping[str, Any] | None = None,
    config: Mapping[str, Any] | None = None,
    allowed_event_types: set[str] | None = None,
) -> dict[str, Any]:
    """Build a structured L1 event callback (IDs, digests and state only).

    Raw prompts, raw tokens and free-text fields are rejected, never copied.
    """

    cfg = _resolve_config(config)
    free_text_keys = _ignored_free_text_fields(cfg)
    if not isinstance(event_type, str) or not EVENT_RE.match(event_type):
        raise L1ValidationError("INVALID_EVENT_TYPE")
    allowed = set(allowed_event_types or DEFAULT_EVENT_TYPES)
    if event_type not in allowed:
        raise L1ValidationError("EVENT_TYPE_NOT_IN_SCHEMA")
    _validate_event_state(state)
    ticket = _validate_ticket(
        ticket_id if ticket_id is not None else cfg.get("ticket_id"), cfg
    )
    _validate_optional_ids(
        action_id=action_id,
        work_order_id=work_order_id,
        idempotency_key=idempotency_key,
        dispatch_id=dispatch_id,
        spec_hash=spec_hash,
    )
    if event_id is None:
        event_id = "evt_" + uuid.uuid4().hex
    else:
        _validate_event_id(event_id)

    clean_payload = _validate_event_payload_object(
        payload if payload is not None else {},
        event_type=event_type,
        free_text_keys=free_text_keys,
        allowed_event_types=allowed,
    )
    event: dict[str, Any] = {
        "schema": EVENT_CALLBACK_SCHEMA,
        "trust": DAEMON_TRUST,
        "event_type": event_type,
        "event_id": event_id,
        "ticket_id": ticket,
        "action_id": action_id,
        "work_order_id": work_order_id,
        "idempotency_key": idempotency_key,
        "dispatch_id": dispatch_id,
        "spec_hash": spec_hash,
        "state": state,
        "payload": clean_payload,
        "payload_digest": object_digest(clean_payload),
    }
    event["event_digest"] = object_digest(event)
    return event


def _verify_journal_event(
    journal: Any,
    *,
    event: Mapping[str, Any],
    event_type: str,
    allowed_event_types: set[str],
) -> bool:
    if journal is None:
        return False
    opened = False
    if isinstance(journal, (str, Path)):
        from .journal import Journal
        journal = Journal(journal, writer=False)
        opened = True
    try:
        if event_type not in allowed_event_types:
            raise L1ValidationError("EVENT_TYPE_NOT_IN_JOURNAL_SCHEMA")
        replay = getattr(journal, "replay", None)
        if not callable(replay):
            raise L1ValidationError("JOURNAL_VERIFIER_UNAVAILABLE")
        snapshot = replay()
        if not isinstance(snapshot, Mapping) or snapshot.get("chain_ok") is not True:
            raise L1ValidationError("JOURNAL_CHAIN_INVALID")
        events_fn = getattr(journal, "events", None)
        if not callable(events_fn):
            raise L1ValidationError("JOURNAL_VERIFIER_UNAVAILABLE")
        rows = events_fn(event_type=event_type)
        match = next(
            (row for row in rows if row.get("event_id") == event.get("event_id")),
            None,
        )
        if match is None:
            raise L1ValidationError("EVENT_ID_NOT_IN_JOURNAL")
        try:
            row_payload = json.loads(match.get("payload_json") or "{}")
        except Exception as exc:  # noqa: BLE001
            raise L1ValidationError("JOURNAL_EVENT_PAYLOAD_INVALID") from exc
        if canonical_json(row_payload) != canonical_json(event.get("payload")):
            raise L1ValidationError("EVENT_PAYLOAD_NOT_IN_JOURNAL")
        for field in (
            "ticket_id", "event_type", "state", "action_id", "work_order_id",
            "idempotency_key", "dispatch_id", "spec_hash",
        ):
            if event.get(field) != match.get(field):
                raise L1ValidationError(
                    f"EVENT_FIELD_NOT_IN_JOURNAL:{field}"
                )
        return True
    finally:
        if opened:
            try:
                journal.close()
            except Exception:  # noqa: BLE001
                pass


def verify_event_callback(
    event: Mapping[str, Any] | Any,
    *,
    journal: Any = None,
    config: Mapping[str, Any] | None = None,
    allowed_event_types: set[str] | None = None,
) -> dict[str, Any]:
    """Verify schema, trust, digest, payload and optional journal chain."""

    cfg = _resolve_config(config)
    free_text_keys = _ignored_free_text_fields(cfg)
    if not isinstance(event, Mapping):
        raise L1ValidationError("EVENT_MUST_BE_OBJECT")
    missing = [k for k in EVENT_CALLBACK_REQUIRED_FIELDS if k not in event]
    if missing:
        raise L1ValidationError("EVENT_MISSING_FIELDS:" + ",".join(missing))
    extra = sorted(set(event.keys()) - set(EVENT_CALLBACK_ALLOWED_FIELDS))
    if extra:
        raise L1ValidationError("EVENT_UNEXPECTED_FIELDS:" + ",".join(extra))
    _scan_keys(event, free_text_keys=free_text_keys, path="$.event")

    if event.get("schema") != EVENT_CALLBACK_SCHEMA:
        raise L1ValidationError("EVENT_SCHEMA_MISMATCH")
    trust = event.get("trust")
    if not isinstance(trust, str) or not hmac.compare_digest(trust, DAEMON_TRUST):
        raise L1ValidationError("EVENT_TRUST_MUST_BE_UNTRUSTED")

    event_type = event.get("event_type")
    if not isinstance(event_type, str) or not EVENT_RE.match(event_type):
        raise L1ValidationError("INVALID_EVENT_TYPE")
    if allowed_event_types is None:
        if journal is not None and hasattr(journal, "allowed_event_types"):
            allowed = set(getattr(journal, "allowed_event_types") or DEFAULT_EVENT_TYPES)
        else:
            allowed = set(DEFAULT_EVENT_TYPES)
    else:
        allowed = set(allowed_event_types)
    if event_type not in allowed:
        raise L1ValidationError("EVENT_TYPE_NOT_IN_SCHEMA")

    _validate_event_id(event.get("event_id"))
    _validate_ticket(event.get("ticket_id"), cfg)
    _validate_event_state(event.get("state"))
    _validate_optional_ids(
        action_id=event.get("action_id"),
        work_order_id=event.get("work_order_id"),
        idempotency_key=event.get("idempotency_key"),
        dispatch_id=event.get("dispatch_id"),
        spec_hash=event.get("spec_hash"),
    )
    payload = _validate_event_payload_object(
        event.get("payload"),
        event_type=event_type,
        free_text_keys=free_text_keys,
        allowed_event_types=allowed,
    )
    expected_payload_digest = object_digest(payload)
    payload_digest = event.get("payload_digest")
    if not isinstance(payload_digest, str) or not hmac.compare_digest(
        payload_digest, expected_payload_digest
    ):
        raise L1ValidationError("EVENT_PAYLOAD_DIGEST_MISMATCH")

    if "auth" in event:
        auth = event.get("auth")
        if not isinstance(auth, Mapping) or set(auth.keys()) - set(
            EVENT_CALLBACK_AUTH_ALLOWED_FIELDS
        ):
            raise L1ValidationError("EVENT_AUTH_SCHEMA_REJECTED")
        if auth.get("scheme") != "Bearer":
            raise L1ValidationError("EVENT_AUTH_SCHEME_INVALID")
        _event_auth_token_hash(auth.get("token_hash"))
        if auth.get("identity_header") != "Tailscale-User-Login":
            raise L1ValidationError("EVENT_AUTH_IDENTITY_HEADER_INVALID")

    body = {k: v for k, v in event.items() if k != "event_digest"}
    expected_event_digest = object_digest(body)
    event_digest = event.get("event_digest")
    if not isinstance(event_digest, str) or not hmac.compare_digest(
        event_digest, expected_event_digest
    ):
        raise L1ValidationError("EVENT_DIGEST_MISMATCH")

    journal_checked = _verify_journal_event(
        journal, event=event, event_type=event_type, allowed_event_types=allowed
    )
    return {
        "ok": True,
        "verified": True,
        "schema": EVENT_CALLBACK_SCHEMA,
        "event_type": event_type,
        "event_id": event["event_id"],
        "ticket_id": event["ticket_id"],
        "state": event["state"],
        "trust": DAEMON_TRUST,
        "payload_digest": expected_payload_digest,
        "event_digest": expected_event_digest,
        "journal_checked": bool(journal_checked),
        "journal_chain_ok": bool(journal_checked),
    }


def validate_trust_upgrade_event(event_type: str, source: str) -> bool:
    """Trust upgrades are accepted only from L1 or second-seat events."""

    cfg = _resolve_config(None)
    allowed_types = set(cfg.get("trust_upgrade_event_types") or ())
    if event_type not in allowed_types:
        return False
    normalized = str(source or "").strip().lower().replace("-", "_")
    return normalized in {"l1", "second_seat", "second_seat_reviewer"}


__all__ = [
    "ENVELOPE_SCHEMA",
    "STATUS_RESPONSE_SCHEMA",
    "EVENT_CALLBACK_SCHEMA",
    "DECISION_SCHEMA",
    "DAEMON_TRUST",
    "DEFAULT_DAEMON_ID",
    "L1Error",
    "L1ValidationError",
    "L1EnvelopeRejected",
    "build_dispatch_request",
    "validate_envelope",
    "decide",
    "evaluate_policy",
    "status_query",
    "build_event_callback",
    "verify_event_callback",
    "validate_trust_upgrade_event",
]
