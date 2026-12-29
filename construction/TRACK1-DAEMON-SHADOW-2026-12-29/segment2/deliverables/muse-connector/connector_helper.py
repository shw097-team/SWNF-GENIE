"""Claude-side Muse custom-connector helper.

Security properties:

* Raw bearer tokens are obtained ONLY from an injected Secure Vault provider
  (``get_secret(name) -> str``).  This module never reads tokens from CLI
  arguments, files or environment variables and has no file-write interface.
* Outputs carry only ``sha256`` token hashes.  Raw tokens are never placed in
  returned request envelopes, receipts, error messages or logs.
* Token hashes are compared with :func:`hmac.compare_digest`.
* Every control-plane object is fixed ``trust="untrusted"`` and only carries
  structured identifier / digest / state fields.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import re
import uuid
from datetime import datetime, timezone
from typing import Any, Iterable, Mapping

REQUEST_SCHEMA = "TRACK1-S2-MUSE-CONNECTOR-REQUEST/1"
EVENT_CALLBACK_SCHEMA = "TRACK1-S2-L1-EVENT-CALLBACK/1"
TOKEN_ROTATION_SCHEMA = "TRACK1-S2-TOKEN-ROTATION-RECEIPT/1"
RECEIPT_SCHEMA = "TRACK1-S2-MUSE-CONNECTOR-RECEIPT/1"

DEFAULT_SECRET_NAME = "muse/l1/bearer_token"
DEFAULT_TICKET_ID = "TRACK1-DAEMON-S2-2026-12-29"
DAEMON_TRUST = "untrusted"
IDENTITY_HEADER = "Tailscale-User-Login"

_ALLOWED_STRUCTURED_FIELDS = frozenset({
    "envelope_id", "request_type", "ticket_id", "work_order_id", "category",
    "target_seat", "partition", "spec_hash", "idempotency_key", "trust",
    "reply_class", "decision", "status", "event_id",
})
_CALLER_IDENTITY_FIELDS = frozenset({"envelope_id", "issued_by", "envelope_digest", "trust"})
_FREE_TEXT_FIELDS = frozenset({
    "body", "note", "notes", "free_text", "comment", "message", "subject",
})
_RAW_SECRET_KEYS = frozenset({
    "prompt", "full_prompt", "question", "content", "token", "bearer",
    "authorization", "password", "secret", "api_key", "apikey", "credential",
    "raw_token", "access_token", "refresh_token", "private_key",
})
_RAW_SECRET_FRAGMENTS = (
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
_HASH_RE = re.compile(r"^(?:sha256:)?[0-9a-f]{64}$")
_IDEMPOTENCY_RE = re.compile(r"^idem_[0-9a-f]{32,64}$")
_ID_RE = re.compile(r"^[A-Za-z0-9._:@/-]{1,160}$")
_PARTITION_RE = re.compile(r"^[A-Za-z0-9._-]+(?:/[A-Za-z0-9._-]+)*$")
_EVENT_RE = re.compile(r"^[A-Z][A-Z0-9_]{1,79}$")
_STATE_RE = re.compile(r"^[A-Za-z0-9._:-]{1,64}$")
_EVENT_ID_RE = re.compile(r"^[A-Za-z0-9._:-]{1,160}$")


class ConnectorError(ValueError):
    """Base class for connector helper errors (never contains raw tokens)."""


class SecureVaultError(ConnectorError):
    """Secure Vault provider failure or unavailable secret."""


class ConnectorValidationError(ConnectorError):
    """Structured request/event failed fail-closed validation."""


def _canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def _sha256_prefixed(value: bytes | str) -> str:
    if isinstance(value, str):
        value = value.encode("utf-8")
    return "sha256:" + hashlib.sha256(value).hexdigest()


def _object_digest(value: Any) -> str:
    return _sha256_prefixed(_canonical_json(value))


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _clear_exception_chain(err: BaseException) -> None:
    try:
        err.__cause__ = None
        err.__context__ = None
        err.__suppress_context__ = True
    except Exception:  # noqa: BLE001
        pass


def hash_token(token: str) -> str:
    """Return ``sha256:<hex>`` for a token; never echoes the raw token."""

    if not isinstance(token, str) or not token:
        raise SecureVaultError("TOKEN_MUST_BE_NON_EMPTY_STRING")
    return _sha256_prefixed(token.encode("utf-8"))


def normalize_token_hash(value: str) -> str:
    if not isinstance(value, str) or not _HASH_RE.match(value):
        raise ConnectorValidationError("TOKEN_HASH_FORMAT_INVALID")
    lower = value.lower()
    return lower if lower.startswith("sha256:") else "sha256:" + lower


def constant_time_equals(left: str | bytes, right: str | bytes) -> bool:
    """Constant-time comparison using :func:`hmac.compare_digest`."""

    if isinstance(left, str):
        left = left.encode("utf-8")
    if isinstance(right, str):
        right = right.encode("utf-8")
    if not isinstance(left, (bytes, bytearray)) or not isinstance(right, (bytes, bytearray)):
        return False
    return hmac.compare_digest(bytes(left), bytes(right))


def verify_token(candidate_token: str, expected_hash: str) -> bool:
    """Constant-time verification of a candidate token against a stored hash."""

    try:
        actual = hash_token(candidate_token)
        expected = normalize_token_hash(expected_hash)
    except Exception:  # noqa: BLE001
        return False
    return constant_time_equals(actual, expected)


def _vault_get_secret(secure_vault: Any, secret_name: str) -> str:
    if secure_vault is None:
        raise SecureVaultError("SECURE_VAULT_PROVIDER_REQUIRED")
    if not isinstance(secret_name, str) or not secret_name:
        raise SecureVaultError("SECURE_VAULT_SECRET_NAME_INVALID")
    getter = getattr(secure_vault, "get_secret", None)
    if callable(getter):
        fetcher = getter
    elif callable(secure_vault):
        fetcher = secure_vault
    else:
        raise SecureVaultError("SECURE_VAULT_PROVIDER_INVALID")
    failed = False
    value: Any = None
    try:
        value = fetcher(secret_name)
    except Exception:  # noqa: BLE001 - provider errors may embed secrets
        failed = True
    if failed:
        err = SecureVaultError("SECURE_VAULT_PROVIDER_ERROR")
        _clear_exception_chain(err)
        raise err from None
    if not isinstance(value, str) or not value:
        raise SecureVaultError("SECURE_VAULT_SECRET_EMPTY_OR_INVALID")
    return value


def resolve_token_hash(
    secure_vault: Any,
    secret_name: str = DEFAULT_SECRET_NAME,
) -> str:
    raw_token = _vault_get_secret(secure_vault, secret_name)
    digest = hash_token(raw_token)
    raw_token = ""  # drop local reference as early as possible
    return digest


def _auth_metadata(secure_vault: Any, secret_name: str) -> dict[str, Any]:
    token_digest = resolve_token_hash(secure_vault, secret_name)
    return {
        "scheme": "Bearer",
        "token_hash": token_digest,
        "vault_ref": secret_name,
        "token_source": "SECURE_VAULT_PROVIDER_ONLY",
        "identity_header": IDENTITY_HEADER,
        "raw_token_present": False,
    }


def _scan_no_forbidden(value: Any, path: str = "$") -> None:
    if isinstance(value, Mapping):
        for key, child in value.items():
            if not isinstance(key, str):
                raise ConnectorValidationError(f"NON_STRING_KEY:{path}")
            kl = key.lower()
            if kl in _FREE_TEXT_FIELDS:
                raise ConnectorValidationError(f"FREE_TEXT_FIELD_FORBIDDEN:{path}.{key}")
            if kl in _RAW_SECRET_KEYS:
                raise ConnectorValidationError(f"RAW_SECRET_FIELD_FORBIDDEN:{path}.{key}")
            if any(frag in kl for frag in _RAW_SECRET_FRAGMENTS):
                raise ConnectorValidationError(f"RAW_SECRET_FIELD_FORBIDDEN:{path}.{key}")
            if "token" in kl and not kl.endswith(("_digest", "_hash", "_hashes")):
                raise ConnectorValidationError(f"RAW_TOKEN_FIELD_FORBIDDEN:{path}.{key}")
            if "prompt" in kl and not kl.endswith("_digest"):
                raise ConnectorValidationError(f"RAW_PROMPT_FIELD_FORBIDDEN:{path}.{key}")
            _scan_no_forbidden(child, f"{path}.{key}")
    elif isinstance(value, (list, tuple)):
        for idx, child in enumerate(value):
            _scan_no_forbidden(child, f"{path}[{idx}]")
    elif isinstance(value, str):
        if len(value) > 4096:
            raise ConnectorValidationError(f"STRING_TOO_LONG:{path}")
    elif value is not None and not isinstance(value, (bool, int, float)):
        raise ConnectorValidationError(f"NON_JSON_VALUE:{path}")


def _require_text(name: str, value: Any, pattern: re.Pattern[str]) -> str:
    if not isinstance(value, str) or not value.strip() or not pattern.match(value):
        raise ConnectorValidationError(f"INVALID_{name.upper()}")
    return value


def _validate_spec_hash(value: Any) -> str:
    if not isinstance(value, str) or not _HASH_RE.match(value):
        raise ConnectorValidationError("INVALID_SPEC_HASH")
    return value


def _validate_idempotency_key(value: Any) -> str:
    if not isinstance(value, str) or not _IDEMPOTENCY_RE.match(value):
        raise ConnectorValidationError("INVALID_IDEMPOTENCY_KEY")
    return value


def _validate_partition(value: Any) -> str:
    if not isinstance(value, str) or not _PARTITION_RE.match(value):
        raise ConnectorValidationError("INVALID_PARTITION")
    if any(part in (".", "..") for part in value.split("/")):
        raise ConnectorValidationError("INVALID_PARTITION")
    return value


def _validate_ticket(value: Any) -> str:
    if value is None:
        value = DEFAULT_TICKET_ID
    if not isinstance(value, str) or not value.strip() or not _ID_RE.match(value):
        raise ConnectorValidationError("INVALID_TICKET_ID")
    return value


def _sanitize_structured_request(request: Mapping[str, Any]) -> dict[str, Any]:
    """Keep only structured fields, dropping free text and caller identity."""

    if not isinstance(request, Mapping):
        raise ConnectorValidationError("STRUCTURED_REQUEST_MUST_BE_OBJECT")
    sanitized: dict[str, Any] = {}
    for key, value in request.items():
        if not isinstance(key, str):
            raise ConnectorValidationError("NON_STRING_REQUEST_KEY")
        kl = key.lower()
        if kl in _FREE_TEXT_FIELDS or kl in _CALLER_IDENTITY_FIELDS:
            continue
        if key not in _ALLOWED_STRUCTURED_FIELDS:
            continue
        sanitized[key] = value
    _scan_no_forbidden(sanitized, "$.structured_request")
    return sanitized


def _validate_structured_fields(value: Any) -> dict[str, Any]:
    if not isinstance(value, Mapping):
        raise ConnectorValidationError("STRUCTURED_FIELDS_MUST_BE_OBJECT")
    _scan_no_forbidden(value, "$.structured_fields")
    try:
        rendered = _canonical_json(dict(value))
    except (TypeError, ValueError):
        raise ConnectorValidationError("STRUCTURED_FIELDS_NOT_JSON") from None
    if len(rendered.encode("utf-8")) > 32768:
        raise ConnectorValidationError("STRUCTURED_FIELDS_TOO_LARGE")
    return json.loads(rendered)


def _is_structured_event_key(key: str) -> bool:
    return key in _EVENT_PAYLOAD_ALLOWED_EXACT or bool(_EVENT_PAYLOAD_KEY_RE.match(key))


def _validate_event_payload(value: Any) -> dict[str, Any]:
    if not isinstance(value, Mapping):
        raise ConnectorValidationError("EVENT_PAYLOAD_MUST_BE_OBJECT")
    _scan_no_forbidden(value, "$.payload")
    for key in value.keys():
        if not isinstance(key, str) or not _is_structured_event_key(key):
            raise ConnectorValidationError("EVENT_PAYLOAD_KEY_NOT_ID_DIGEST_STATE")
    try:
        rendered = _canonical_json(dict(value))
    except (TypeError, ValueError):
        raise ConnectorValidationError("EVENT_PAYLOAD_NOT_JSON") from None
    if len(rendered.encode("utf-8")) > 32768:
        raise ConnectorValidationError("EVENT_PAYLOAD_TOO_LARGE")
    return json.loads(rendered)


def build_status_request(
    structured_request: Mapping[str, Any],
    *,
    secure_vault: Any,
    secret_name: str = DEFAULT_SECRET_NAME,
) -> dict[str, Any]:
    """Build a read-only GET /status connector request (hash-only auth)."""

    sanitized = _sanitize_structured_request(structured_request)
    request_type = sanitized.get("request_type", "STATUS_QUERY")
    if request_type != "STATUS_QUERY":
        raise ConnectorValidationError("STATUS_REQUEST_TYPE_INVALID")
    ticket = _validate_ticket(sanitized.get("ticket_id"))
    query = dict(sanitized)
    query["request_type"] = "STATUS_QUERY"
    query["ticket_id"] = ticket
    return {
        "schema": REQUEST_SCHEMA,
        "method": "GET",
        "path": "/status",
        "request_type": "STATUS_QUERY",
        "ticket_id": ticket,
        "query": query,
        "read_only": True,
        "trust": DAEMON_TRUST,
        "auth": _auth_metadata(secure_vault, secret_name),
    }


def build_dispatch_request(
    structured_request: Mapping[str, Any],
    *,
    secure_vault: Any,
    secret_name: str = DEFAULT_SECRET_NAME,
) -> dict[str, Any]:
    """Build a POST /dispatch-request body.

    Caller-supplied ``envelope_id`` / ``issued_by`` / ``envelope_digest`` /
    ``trust`` are stripped; the daemon generates envelope identity.
    """

    sanitized = _sanitize_structured_request(structured_request)
    request_type = sanitized.get("request_type", "DISPATCH_REQUEST")
    if request_type != "DISPATCH_REQUEST":
        raise ConnectorValidationError("DISPATCH_REQUEST_TYPE_INVALID")
    ticket = _validate_ticket(sanitized.get("ticket_id"))
    work_order_id = _require_text(
        "work_order_id", sanitized.get("work_order_id"), _ID_RE
    )
    category = _require_text("category", sanitized.get("category"), _ID_RE)
    target_seat = _require_text("target_seat", sanitized.get("target_seat"), _ID_RE)
    partition = _validate_partition(sanitized.get("partition"))
    spec_hash = _validate_spec_hash(sanitized.get("spec_hash"))
    idempotency_key = _validate_idempotency_key(sanitized.get("idempotency_key"))
    structured_fields = _validate_structured_fields(
        structured_request.get("structured_fields", {})
    )
    return {
        "schema": REQUEST_SCHEMA,
        "method": "POST",
        "path": "/dispatch-request",
        "request_type": "DISPATCH_REQUEST",
        "ticket_id": ticket,
        "work_order_id": work_order_id,
        "category": category,
        "target_seat": target_seat,
        "partition": partition,
        "spec_hash": spec_hash,
        "idempotency_key": idempotency_key,
        "structured_fields": structured_fields,
        "trust": DAEMON_TRUST,
        "envelope_identity": "DAEMON_GENERATED_ONLY",
        "auth": _auth_metadata(secure_vault, secret_name),
    }


def build_event_callback(
    event: Mapping[str, Any],
    *,
    secure_vault: Any = None,
    secret_name: str = DEFAULT_SECRET_NAME,
) -> dict[str, Any]:
    """Build a structured, untrusted L1 event callback (IDs/digests/state)."""

    if not isinstance(event, Mapping):
        raise ConnectorValidationError("EVENT_MUST_BE_OBJECT")
    _scan_no_forbidden(event, "$.event")
    allowed_input = {
        "event_type", "event_id", "ticket_id", "action_id", "work_order_id",
        "idempotency_key", "dispatch_id", "spec_hash", "state", "payload",
    }
    extra = sorted(set(event.keys()) - allowed_input)
    if extra:
        raise ConnectorValidationError("EVENT_UNEXPECTED_FIELDS:" + ",".join(extra))
    event_type = event.get("event_type")
    if not isinstance(event_type, str) or not _EVENT_RE.match(event_type):
        raise ConnectorValidationError("INVALID_EVENT_TYPE")
    state = event.get("state")
    if not isinstance(state, str) or not _STATE_RE.match(state):
        raise ConnectorValidationError("INVALID_STATE")
    ticket = _validate_ticket(event.get("ticket_id"))
    event_id = event.get("event_id")
    if event_id is None:
        event_id = "evt_" + uuid.uuid4().hex
    elif not isinstance(event_id, str) or not _EVENT_ID_RE.match(event_id):
        raise ConnectorValidationError("INVALID_EVENT_ID")
    for name in ("action_id", "work_order_id"):
        value = event.get(name)
        if value is not None:
            _require_text(name, value, _ID_RE)
    idempotency_key = event.get("idempotency_key")
    if idempotency_key is not None:
        _validate_idempotency_key(idempotency_key)
    dispatch_id = event.get("dispatch_id")
    if dispatch_id is not None and (
        not isinstance(dispatch_id, str) or not dispatch_id or len(dispatch_id) > 160
    ):
        raise ConnectorValidationError("INVALID_DISPATCH_ID")
    spec_hash = event.get("spec_hash")
    if spec_hash is not None:
        _validate_spec_hash(spec_hash)
    payload = _validate_event_payload(event.get("payload", {}))

    callback: dict[str, Any] = {
        "schema": EVENT_CALLBACK_SCHEMA,
        "trust": DAEMON_TRUST,
        "event_type": event_type,
        "event_id": event_id,
        "ticket_id": ticket,
        "action_id": event.get("action_id"),
        "work_order_id": event.get("work_order_id"),
        "idempotency_key": idempotency_key,
        "dispatch_id": dispatch_id,
        "spec_hash": spec_hash,
        "state": state,
        "payload": payload,
        "payload_digest": _object_digest(payload),
    }
    if secure_vault is not None:
        callback["auth"] = {
            "scheme": "Bearer",
            "token_hash": resolve_token_hash(secure_vault, secret_name),
            "identity_header": IDENTITY_HEADER,
        }
    callback["event_digest"] = _object_digest(callback)
    return callback


def _normalize_previous_hashes(previous_hashes: Any) -> list[str]:
    if previous_hashes is None:
        return []
    if isinstance(previous_hashes, str):
        items: Iterable[Any] = [previous_hashes]
    elif isinstance(previous_hashes, Mapping):
        items = list(previous_hashes.keys())
    elif isinstance(previous_hashes, Iterable):
        items = list(previous_hashes)
    else:
        raise ConnectorValidationError("PREVIOUS_TOKEN_HASHES_INVALID")
    normalized: list[str] = []
    for item in items:
        digest = normalize_token_hash(item)
        if digest not in normalized:
            normalized.append(digest)
    return normalized


def rotate_token_hashes(
    previous_hashes: Any = None,
    secure_vault: Any = None,
    secret_name: str = DEFAULT_SECRET_NAME,
) -> dict[str, Any]:
    """Rotate a vault-held token and return a hash-only rotation receipt.

    The new token is read exclusively from ``secure_vault.get_secret``; no raw
    token argument is accepted.
    """

    previous = _normalize_previous_hashes(previous_hashes)
    new_hash = resolve_token_hash(secure_vault, secret_name)
    changed = new_hash not in previous
    all_hashes = previous + ([new_hash] if changed else [])
    return {
        "schema": TOKEN_ROTATION_SCHEMA,
        "event_type": "TOKEN_HASH_ROTATED",
        "rotation_id": "tokrot_" + uuid.uuid4().hex,
        "vault_ref": secret_name,
        "previous_token_hashes": previous,
        "active_token_hash": new_hash,
        "token_hashes": all_hashes,
        "changed": changed,
        "hash_algorithm": "sha256",
        "hash_format": "sha256:<64 hex>",
        "token_source": "SECURE_VAULT_PROVIDER_ONLY",
        "raw_token_persisted": False,
        "raw_token_in_receipt": False,
        "ts_utc": _utc_now(),
    }


class ConnectorHelper:
    """Stateful facade around an injected Secure Vault provider."""

    def __init__(
        self,
        secure_vault: Any,
        secret_name: str = DEFAULT_SECRET_NAME,
    ):
        if secure_vault is None:
            raise SecureVaultError("SECURE_VAULT_PROVIDER_REQUIRED")
        self._secure_vault = secure_vault
        self.secret_name = secret_name

    def __repr__(self) -> str:
        return f"ConnectorHelper(secret_name={self.secret_name!r})"

    def token_hash(self) -> str:
        return resolve_token_hash(self._secure_vault, self.secret_name)

    def verify_token(self, candidate_token: str) -> bool:
        return verify_token(candidate_token, self.token_hash())

    def build_status_request(
        self, structured_request: Mapping[str, Any]
    ) -> dict[str, Any]:
        return build_status_request(
            structured_request,
            secure_vault=self._secure_vault,
            secret_name=self.secret_name,
        )

    def build_dispatch_request(
        self, structured_request: Mapping[str, Any]
    ) -> dict[str, Any]:
        return build_dispatch_request(
            structured_request,
            secure_vault=self._secure_vault,
            secret_name=self.secret_name,
        )

    def build_event_callback(self, event: Mapping[str, Any]) -> dict[str, Any]:
        return build_event_callback(
            event,
            secure_vault=self._secure_vault,
            secret_name=self.secret_name,
        )

    def rotate_token_hashes(
        self,
        previous_hashes: Any = None,
        *,
        secret_name: str | None = None,
    ) -> dict[str, Any]:
        return rotate_token_hashes(
            previous_hashes,
            secure_vault=self._secure_vault,
            secret_name=secret_name or self.secret_name,
        )

    def receipt(
        self,
        receipt_type: str,
        *,
        event_id: str | None = None,
        status: str | None = None,
    ) -> dict[str, Any]:
        return {
            "schema": RECEIPT_SCHEMA,
            "receipt_type": str(receipt_type),
            "event_id": event_id,
            "status": status,
            "trust": DAEMON_TRUST,
            "token_hash": self.token_hash(),
            "raw_token_in_receipt": False,
        }


__all__ = [
    "REQUEST_SCHEMA",
    "EVENT_CALLBACK_SCHEMA",
    "TOKEN_ROTATION_SCHEMA",
    "RECEIPT_SCHEMA",
    "DEFAULT_SECRET_NAME",
    "DAEMON_TRUST",
    "ConnectorError",
    "SecureVaultError",
    "ConnectorValidationError",
    "hash_token",
    "normalize_token_hash",
    "constant_time_equals",
    "verify_token",
    "resolve_token_hash",
    "build_status_request",
    "build_dispatch_request",
    "build_event_callback",
    "rotate_token_hashes",
    "ConnectorHelper",
]
