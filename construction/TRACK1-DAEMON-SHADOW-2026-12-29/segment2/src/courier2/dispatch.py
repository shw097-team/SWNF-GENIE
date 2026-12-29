from __future__ import annotations

import copy
import inspect
import json
import re
import uuid
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping

from .config import project_root
from .journal import ACTION_RE, HASH_RE, IDEMPOTENCY_RE, Journal
from .util import canonical_json, object_digest, parse_utc, read_json, sha256_hex

CLAIM_CEILING = "TEST_ENV_ONLY"

SEAT_FAKE = "FAKE"
SEAT_REAL_ISOLATED = "REAL_ISOLATED"
SEAT_REAL = "REAL"
SEAT_REAL_MVP = "REAL_MVP"

EVIDENCE_KIND_BY_SEAT: dict[str, str] = {
    SEAT_FAKE: "DAEMON_LOGIC_VALIDATION_ONLY_NOT_REAL_DISPATCH_EVIDENCE",
    SEAT_REAL_ISOLATED: "CONTROLLED_ISOLATED_REAL_DISPATCH_DRILL_ONLY",
    SEAT_REAL: "REAL_SEAT_SUBJECT_TO_AUTOMATIC_ACTIVATION_GATE",
    SEAT_REAL_MVP: "REAL_MVP_CODEX_SEAT_OWNER_APPROVED_PER_DISPATCH",
}

CATEGORY_SEAT_TYPE: dict[str, str] = {
    "CONTROLLED_ISOLATED_DRILL": SEAT_REAL_ISOLATED,
    "CONTROLLED_ISOLATED_DRILL_INJECT": SEAT_REAL_ISOLATED,
    "CONTROLLED_ISOLATED_DRILL_PULL": SEAT_REAL_ISOLATED,
    "LOW_RISK_READ_ONLY_CHECK": SEAT_REAL,
    "FAKE_SEAT_LOGIC_DRILL": SEAT_FAKE,
    "MVP_CODEX_RESEARCH_DOC": SEAT_REAL_MVP,
    "MVP_CODEX_ISOLATED_SMALL_BUILD": SEAT_REAL_MVP,
}

STATUS_DISPATCHED = "DISPATCHED"
STATUS_REJECTED_ALREADY_CONSUMED = "REJECTED_ALREADY_CONSUMED"
STATUS_REJECTED_WHITELIST = "REJECTED_WHITELIST"
STATUS_INDETERMINATE = "INDETERMINATE"
STATUS_NOT_APPLIED = "NOT_APPLIED"

IDENTITY_FIELDS = (
    "ticket_id",
    "work_order_id",
    "category",
    "target_seat",
    "partition",
    "spec_hash",
)

_NOT_APPLIED_STATES = {"NOT_APPLIED", "RETRYABLE_NOT_APPLIED"}
_SUCCESS_TOKENS = {
    "DISPATCHED", "SUCCESS", "OK", "APPLIED", "DONE", "COMPLETED", "ACK",
    "ACCEPTED",
}
_NOT_APPLIED_TOKENS = {
    "NOT_APPLIED", "RETRYABLE", "RETRYABLE_NOT_APPLIED", "NOT_DISPATCHED",
    "REJECTED_NOT_APPLIED",
}
_UNKNOWN_TOKENS = {
    "UNKNOWN", "AMBIGUOUS", "TIMEOUT", "INDETERMINATE", "UNCERTAIN",
}
_DISPATCH_ATTEMPT_TYPES = {
    "DECISION_PENDING",
    "DISPATCH_DECISION",
    "DISPATCH_DISPATCHED",
    "DISPATCH_OUTCOME",
    "DISPATCH_REJECTED",
    "DISPATCH_DENIED",
    "DISPATCH_RECONCILED",
    "OUTCOME",
    "INDETERMINATE_MARKED",
}
_FORBIDDEN_VERBS = {
    "approve", "owner_approve", "permission_approve", "direct_terminal_send",
    "external_publish", "sunf_assembly", "real_spend", "credential_access",
    "public_push", "credential_read", "file_delete", "delete_file",
    "delete_files", "aes_cache_modify",
}
_DRIVE_RE = re.compile(r"^[A-Za-z]:")
_SAFE_TEXT_RE = re.compile(r"^[A-Za-z0-9._:@/-]{1,160}$")

_EVIDENCE_DIGEST_FIELDS = (
    "ticket_id",
    "work_order_id",
    "category",
    "target_seat",
    "partition",
    "spec_hash",
    "spec_kind",
    "idempotency_key",
    "dispatch_id",
    "seat_type",
    "evidence_kind",
    "evidence_label",
    "real_dispatch_evidence",
    "activation_gate_used",
    "claim_ceiling",
    "status",
)

_MVP_EVIDENCE_DIGEST_FIELDS = (
    "mvp",
    "mvp_mode_used",
    "board_card_id",
    "owner_approved",
    "owner_approved_at",
    "owner_approval_id",
)

_MVP_BOARD_CARD_RE = re.compile(r"^CARD-[A-Za-z0-9._:-]{1,80}$")
_MVP_OWNER_APPROVAL_ID_RE = re.compile(r"^OWNER-APPROVAL-[A-Za-z0-9._:-]{1,80}$")


class DispatchError(RuntimeError):
    pass


class WhitelistConfigError(DispatchError):
    pass


class WhitelistViolation(ValueError):
    def __init__(self, code: str, reason: str, details: dict[str, Any] | None = None):
        super().__init__(f"{code}: {reason}")
        self.code = code
        self.reason = reason
        self.details = details or {}


class EvidenceCrossClaimError(DispatchError):
    pass


class NotAppliedError(DispatchError):
    """Dispatcher explicitly certifies that no external side effect was applied."""


class SimulatedCrash(RuntimeError):
    """Test hook exception used to model daemon death after write-ahead."""


class DispatchResult(dict):
    """Dict result with attribute access for both integrations and tests."""

    def __getattr__(self, name: str) -> Any:
        try:
            return self[name]
        except KeyError as exc:
            raise AttributeError(name) from exc

    def as_dict(self) -> dict[str, Any]:
        return dict(self)


@dataclass(frozen=True)
class ValidatedOrder:
    ticket_id: str
    work_order_id: str
    category: str
    target_seat: str
    partition: str
    spec_hash: str
    spec_kind: str
    seat_type: str
    evidence_kind: str
    evidence_label: str
    directory_partition: str
    normalized_paths: tuple[str, ...]
    activation_allowed: bool
    mvp: bool = False
    mvp_mode_used: bool = False
    board_card_id: str | None = None
    owner_approved: bool = False
    owner_approved_at: str | None = None
    owner_approval_id: str | None = None


class _PathError(ValueError):
    def __init__(self, code: str, reason: str):
        super().__init__(f"{code}: {reason}")
        self.code = code
        self.reason = reason


def _normalize_relative_path(raw: Any, *, field: str = "path") -> str:
    if not isinstance(raw, str) or not raw or raw != raw.strip():
        raise _PathError(f"{field.upper()}_INVALID", "must be a non-empty relative string")
    if "\x00" in raw:
        raise _PathError(f"{field.upper()}_INVALID", "NUL byte forbidden")
    text = raw.replace("\\", "/")
    if text.startswith("/") or _DRIVE_RE.match(raw) or _DRIVE_RE.match(text):
        raise _PathError(f"{field.upper()}_ABSOLUTE", "absolute paths are forbidden")
    if text.startswith("//"):
        raise _PathError(f"{field.upper()}_ABSOLUTE", "UNC/root paths are forbidden")
    parts: list[str] = []
    for part in text.split("/"):
        if part in {"", "."}:
            continue
        if part == "..":
            raise _PathError(f"{field.upper()}_TRAVERSAL", "'..' traversal is forbidden")
        if ":" in part:
            raise _PathError(f"{field.upper()}_INVALID", "colon/drive syntax is forbidden")
        parts.append(part)
    if not parts:
        raise _PathError(f"{field.upper()}_INVALID", "path resolves to empty")
    return "/".join(parts)


def _is_within(child: str, parent: str) -> bool:
    return child == parent or child.startswith(parent + "/")


def _default_config_path(root: Path | str | None = None) -> Path:
    base = Path(root) if root is not None else project_root()
    direct = base / "config" / "dispatch-whitelist.json"
    if direct.exists():
        return direct
    nested = base / "segment2" / "config" / "dispatch-whitelist.json"
    if nested.exists():
        return nested
    return direct


class DispatchWhitelist:
    """Fail-closed loader/validator for config/dispatch-whitelist.json."""

    def __init__(self, config: Mapping[str, Any]):
        if not isinstance(config, Mapping):
            raise WhitelistConfigError("whitelist config must be an object")
        self.config: dict[str, Any] = copy.deepcopy(dict(config))
        self.ticket_id = self.config.get("ticket_id")
        if not isinstance(self.ticket_id, str) or not self.ticket_id:
            raise WhitelistConfigError("whitelist ticket_id missing")
        global_cap = self.config.get("global_seat_cap")
        if isinstance(global_cap, bool) or not isinstance(global_cap, int) or global_cap < 0:
            raise WhitelistConfigError("global_seat_cap must be a non-negative int")
        self.global_seat_cap = global_cap
        categories = self.config.get("categories")
        if not isinstance(categories, Mapping) or not categories:
            raise WhitelistConfigError("categories must be a non-empty object")
        configured_labels = self.config.get("seat_type_labels", {})
        if not isinstance(configured_labels, Mapping):
            raise WhitelistConfigError("seat_type_labels must be an object")
        self.categories: dict[str, dict[str, Any]] = {}
        for name, raw_cat in categories.items():
            if not isinstance(name, str) or not name or not isinstance(raw_cat, Mapping):
                raise WhitelistConfigError("invalid category entry")
            cat = copy.deepcopy(dict(raw_cat))
            seat_type = cat.get("seat_type")
            if seat_type not in EVIDENCE_KIND_BY_SEAT:
                raise WhitelistConfigError(f"unknown seat_type for {name!r}")
            canonical_label = EVIDENCE_KIND_BY_SEAT[seat_type]
            if seat_type in configured_labels and configured_labels[seat_type] != canonical_label:
                raise WhitelistConfigError(
                    f"seat_type_labels drift for {seat_type}: expected {canonical_label!r}"
                )
            try:
                directory = _normalize_relative_path(
                    cat.get("directory_partition"), field="directory_partition"
                )
            except _PathError as exc:
                raise WhitelistConfigError(f"{name}: {exc.code}: {exc.reason}") from exc
            seats = cat.get("allowed_target_seats")
            if not isinstance(seats, (list, tuple, set)) or not seats or not all(
                isinstance(s, str) and s for s in seats
            ):
                raise WhitelistConfigError(f"{name}: allowed_target_seats invalid")
            kinds = cat.get("allowed_spec_kinds")
            if not isinstance(kinds, (list, tuple, set)) or not kinds or not all(
                isinstance(k, str) and k for k in kinds
            ):
                raise WhitelistConfigError(f"{name}: allowed_spec_kinds invalid")
            seat_cap = cat.get("seat_cap")
            if isinstance(seat_cap, bool) or not isinstance(seat_cap, int) or seat_cap < 0:
                raise WhitelistConfigError(f"{name}: seat_cap invalid")
            allowed_before = cat.get("allowed_before_activation")
            requires_gate = cat.get("requires_activation_gate")
            if not isinstance(allowed_before, bool) or not isinstance(requires_gate, bool):
                raise WhitelistConfigError(f"{name}: activation flags must be bool")
            requires_mvp = cat.get("requires_mvp_mode", False)
            if not isinstance(requires_mvp, bool):
                raise WhitelistConfigError(f"{name}: requires_mvp_mode must be bool")
            cat["_requires_mvp_mode"] = requires_mvp
            max_items = cat.get("max_items")
            if max_items is not None and (
                isinstance(max_items, bool) or not isinstance(max_items, int) or max_items < 0
            ):
                raise WhitelistConfigError(f"{name}: max_items invalid")
            cat["_directory_partition_norm"] = directory
            cat["_allowed_target_seats"] = frozenset(seats)
            cat["_allowed_spec_kinds"] = frozenset(kinds)
            cat["_evidence_label"] = canonical_label
            self.categories[name] = cat
        forbidden = self.config.get("forbidden_targets", [])
        if not isinstance(forbidden, (list, tuple, set)):
            raise WhitelistConfigError("forbidden_targets must be a list")
        self.forbidden_targets = frozenset(str(x) for x in forbidden)

    @classmethod
    def from_path(cls, path: Path | str) -> "DispatchWhitelist":
        try:
            data = read_json(path)
        except Exception as exc:  # noqa: BLE001
            raise WhitelistConfigError(f"cannot read whitelist: {type(exc).__name__}") from exc
        return cls(data)

    @classmethod
    def load(cls, root: Path | str | None = None) -> "DispatchWhitelist":
        return cls.from_path(_default_config_path(root))

    def validate(
        self,
        order: Mapping[str, Any],
        *,
        activation_allowed: bool = False,
        mvp_allowed: bool = False,
        usage: Mapping[str, Any] | None = None,
    ) -> ValidatedOrder:
        return self.validate_order(
            order, activation_allowed=activation_allowed, mvp_allowed=mvp_allowed, usage=usage
        )

    def validate_order(
        self,
        order: Mapping[str, Any],
        *,
        activation_allowed: bool = False,
        mvp_allowed: bool = False,
        usage: Mapping[str, Any] | None = None,
    ) -> ValidatedOrder:
        if not isinstance(order, Mapping):
            raise WhitelistViolation("ORDER_NOT_OBJECT", "dispatch order must be an object")

        ticket_id = order.get("ticket_id")
        if not isinstance(ticket_id, str) or not ticket_id:
            raise WhitelistViolation("TICKET_ID_REQUIRED", "ticket_id is required")
        if ticket_id != self.ticket_id:
            raise WhitelistViolation(
                "TICKET_ID_MISMATCH", "order ticket_id does not match whitelist ticket_id"
            )

        work_order_id = order.get("work_order_id")
        if not isinstance(work_order_id, str) or not ACTION_RE.fullmatch(work_order_id):
            raise WhitelistViolation(
                "WORK_ORDER_ID_INVALID", "work_order_id is missing or has invalid characters"
            )

        for key in ("verb", "operation", "action", "intent", "dispatcher_action"):
            val = order.get(key)
            if isinstance(val, str) and val.strip().lower() in _FORBIDDEN_VERBS:
                raise WhitelistViolation(
                    "FORBIDDEN_ACTION",
                    f"action {val!r} is forbidden in courier dispatch",
                )

        category = order.get("category")
        if not isinstance(category, str) or category not in self.categories:
            raise WhitelistViolation("UNKNOWN_CATEGORY", "category is not in whitelist")
        cat = self.categories[category]
        seat_type = str(cat["seat_type"])
        evidence_label = str(cat["_evidence_label"])
        is_mvp_category = bool(cat.get("_requires_mvp_mode")) or seat_type == SEAT_REAL_MVP

        target_seat = order.get("target_seat")
        if not isinstance(target_seat, str) or target_seat not in cat["_allowed_target_seats"]:
            raise WhitelistViolation(
                "TARGET_SEAT_NOT_ALLOWED", "target_seat is not allowed for this category"
            )
        if target_seat in self.forbidden_targets or target_seat.strip().lower() in _FORBIDDEN_VERBS:
            raise WhitelistViolation("FORBIDDEN_TARGET", "target_seat is explicitly forbidden")

        # External callers may echo the typology but cannot overwrite it.
        if "seat_type" in order and order.get("seat_type") != seat_type:
            raise WhitelistViolation(
                "SEAT_TYPE_MISMATCH", "order seat_type does not match whitelist category"
            )
        if "evidence_kind" in order and order.get("evidence_kind") != evidence_label:
            raise WhitelistViolation(
                "EVIDENCE_FIELD_FORGERY",
                "order evidence_kind does not match daemon-derived seat evidence kind",
            )
        if "evidence_label" in order and order.get("evidence_label") != evidence_label:
            raise WhitelistViolation(
                "EVIDENCE_FIELD_FORGERY", "order evidence_label is not daemon-derived"
            )
        if "real_dispatch_evidence" in order:
            expected_real = seat_type != SEAT_FAKE
            if bool(order.get("real_dispatch_evidence")) != expected_real:
                raise WhitelistViolation(
                    "EVIDENCE_FIELD_FORGERY",
                    "real_dispatch_evidence cannot cross-claim fake and real seats",
                )

        raw_partition = order.get("partition")
        if not isinstance(raw_partition, str) or not raw_partition:
            raise WhitelistViolation("PARTITION_REQUIRED", "partition is required")
        try:
            partition = _normalize_relative_path(raw_partition, field="partition")
        except _PathError as exc:
            raise WhitelistViolation(exc.code, exc.reason) from exc
        configured_dir = str(cat["_directory_partition_norm"])
        if not _is_within(partition, configured_dir):
            raise WhitelistViolation(
                "PARTITION_OUTSIDE_ALLOWED",
                "partition is outside the whitelisted directory_partition",
                {"partition": partition, "allowed": configured_dir},
            )

        path_values = self._collect_paths(order)
        normalized_paths: list[str] = []
        for raw_path in path_values:
            try:
                norm_path = _normalize_relative_path(raw_path, field="path")
            except _PathError as exc:
                raise WhitelistViolation(exc.code, exc.reason) from exc
            if _is_within(norm_path, partition):
                target_path = norm_path
            else:
                # Relative path entries are interpreted relative to the declared partition.
                target_path = f"{partition}/{norm_path}"
            if not _is_within(target_path, partition):
                raise WhitelistViolation(
                    "PATH_OUTSIDE_PARTITION",
                    "declared path escapes the allowed directory partition",
                )
            normalized_paths.append(target_path)

        spec = order.get("spec")
        if spec is not None and not isinstance(spec, Mapping):
            raise WhitelistViolation("SPEC_INVALID", "spec must be an object when provided")
        top_kind = order.get("spec_kind")
        nested_kind = spec.get("kind") if isinstance(spec, Mapping) else None
        if top_kind is not None and nested_kind is not None and top_kind != nested_kind:
            raise WhitelistViolation("SPEC_KIND_CONFLICT", "spec_kind conflicts with spec.kind")
        spec_kind = top_kind if top_kind is not None else nested_kind
        if not isinstance(spec_kind, str) or not spec_kind:
            raise WhitelistViolation("SPEC_KIND_REQUIRED", "spec_kind is required")
        if spec_kind not in cat["_allowed_spec_kinds"]:
            raise WhitelistViolation(
                "SPEC_KIND_NOT_ALLOWED", "spec_kind is not allowed for this category"
            )

        spec_hash = order.get("spec_hash")
        if spec_hash is None:
            raise WhitelistViolation("SPEC_HASH_REQUIRED", "spec_hash is required")
        if not isinstance(spec_hash, str) or not HASH_RE.fullmatch(spec_hash):
            raise WhitelistViolation(
                "SPEC_HASH_INVALID", "spec_hash must be sha256 hex (optionally sha256: prefixed)"
            )

        activation_allowed = bool(activation_allowed)
        if is_mvp_category:
            activation_allowed = False
            if not bool(mvp_allowed):
                raise WhitelistViolation(
                    "MVP_MODE_REQUIRED_BEFORE_REAL_DISPATCH",
                    "MVP real dispatch requires mvp_mode enabled (separate from the activation gate)",
                )
            if order.get("mvp") is not True:
                raise WhitelistViolation(
                    "MVP_FLAG_REQUIRED",
                    "MVP dispatch orders and events must be marked mvp=true",
                )
            if order.get("owner_approved") is not True:
                raise WhitelistViolation(
                    "OWNER_APPROVAL_REQUIRED",
                    "MVP dispatch requires an owner_approved=true field from a current Owner approval record",
                )
            approved_at = order.get("owner_approved_at")
            if not isinstance(approved_at, str) or parse_utc(approved_at) is None:
                raise WhitelistViolation(
                    "OWNER_APPROVAL_TIME_INVALID",
                    "MVP dispatch requires a valid owner_approved_at timestamp",
                )
            approval_id = order.get("owner_approval_id")
            if not isinstance(approval_id, str) or not _MVP_OWNER_APPROVAL_ID_RE.fullmatch(approval_id):
                raise WhitelistViolation(
                    "OWNER_APPROVAL_ID_REQUIRED",
                    "MVP dispatch requires an owner_approval_id",
                )
            board_card_id = order.get("board_card_id")
            if not isinstance(board_card_id, str) or not _MVP_BOARD_CARD_RE.fullmatch(board_card_id):
                raise WhitelistViolation(
                    "BOARD_CARD_ID_REQUIRED",
                    "MVP dispatch requires a board_card_id",
                )
        else:
            if seat_type == SEAT_REAL and not activation_allowed:
                raise WhitelistViolation(
                    "ACTIVATION_GATE_REQUIRED_BEFORE_REAL_DISPATCH",
                    "REAL seats require the pre-registered activation gate",
                )
            if cat["requires_activation_gate"] and not activation_allowed:
                raise WhitelistViolation(
                    "ACTIVATION_GATE_REQUIRED_BEFORE_REAL_DISPATCH",
                    "category requires the activation gate",
                )
            if not cat["allowed_before_activation"] and not activation_allowed:
                raise WhitelistViolation(
                    "ACTIVATION_GATE_REQUIRED_BEFORE_REAL_DISPATCH",
                    "category is not allowed before activation",
                )
            if seat_type == SEAT_REAL_ISOLATED and not activation_allowed:
                is_isolated_exception = (
                    category.startswith("CONTROLLED_ISOLATED_DRILL")
                    and cat["allowed_before_activation"] is True
                    and cat["requires_activation_gate"] is False
                )
                if not is_isolated_exception:
                    raise WhitelistViolation(
                        "ACTIVATION_GATE_REQUIRED_BEFORE_REAL_DISPATCH",
                        "REAL_ISOLATED is allowed before activation only for the explicit "
                        "CONTROLLED_ISOLATED_DRILL category",
                    )

        if usage is not None:
            active_by_cat = usage.get("active_by_category", {})
            active_cat = int(active_by_cat.get(category, 0)) if isinstance(
                active_by_cat, Mapping
            ) else 0
            active_global = int(usage.get("active_global", 0))
            total_by_cat = usage.get("dispatched_by_category", {})
            total_cat = int(total_by_cat.get(category, 0)) if isinstance(
                total_by_cat, Mapping
            ) else 0
            if is_mvp_category and (active_global >= 1 or active_cat >= 1):
                raise WhitelistViolation(
                    "MVP_ONE_AT_A_TIME_ACTIVE_WORK_ORDER",
                    "MVP allows one work order at a time on the single Codex seat",
                )
            if active_cat + 1 > int(cat["seat_cap"]):
                raise WhitelistViolation(
                    "CATEGORY_SEAT_CAP_EXCEEDED",
                    "category seat cap would be exceeded",
                )
            if active_global + 1 > self.global_seat_cap:
                raise WhitelistViolation(
                    "GLOBAL_SEAT_CAP_EXCEEDED", "global seat cap would be exceeded"
                )
            max_items = cat.get("max_items")
            if max_items is not None and total_cat + 1 > int(max_items):
                raise WhitelistViolation(
                    "CATEGORY_MAX_ITEMS_EXCEEDED",
                    "category max_items would be exceeded",
                )

        return ValidatedOrder(
            ticket_id=ticket_id,
            work_order_id=work_order_id,
            category=category,
            target_seat=target_seat,
            partition=partition,
            spec_hash=spec_hash,
            spec_kind=spec_kind,
            seat_type=seat_type,
            evidence_kind=evidence_label,
            evidence_label=evidence_label,
            directory_partition=configured_dir,
            normalized_paths=tuple(normalized_paths),
            activation_allowed=activation_allowed,
            mvp=is_mvp_category,
            mvp_mode_used=bool(is_mvp_category and mvp_allowed),
            board_card_id=str(order.get("board_card_id")) if is_mvp_category else None,
            owner_approved=bool(is_mvp_category and order.get("owner_approved") is True),
            owner_approved_at=str(order.get("owner_approved_at")) if is_mvp_category else None,
            owner_approval_id=str(order.get("owner_approval_id")) if is_mvp_category else None,
        )

    @staticmethod
    def _collect_paths(order: Mapping[str, Any]) -> list[Any]:
        out: list[Any] = []
        for key in ("paths", "target_paths", "files", "allowed_paths"):
            if key in order:
                value = order[key]
                if isinstance(value, str):
                    raise WhitelistViolation(
                        "PATH_FIELD_INVALID", f"{key} must be a list, not a string"
                    )
                if not isinstance(value, (list, tuple, set, frozenset)):
                    raise WhitelistViolation(
                        "PATH_FIELD_INVALID", f"{key} must be a list/set of paths"
                    )
                out.extend(value)
        for key in ("path", "directory", "target_directory", "target_path"):
            if key in order:
                out.append(order[key])
        spec = order.get("spec")
        if isinstance(spec, Mapping):
            for key in ("paths", "target_paths", "files"):
                if key in spec:
                    value = spec[key]
                    if isinstance(value, str):
                        raise WhitelistViolation(
                            "PATH_FIELD_INVALID", f"spec.{key} must be a list"
                        )
                    if not isinstance(value, (list, tuple, set, frozenset)):
                        raise WhitelistViolation(
                            "PATH_FIELD_INVALID", f"spec.{key} must be a list/set"
                        )
                    out.extend(value)
            if "path" in spec:
                out.append(spec["path"])
        return out


def order_identity(order: Mapping[str, Any]) -> dict[str, Any]:
    if not isinstance(order, Mapping):
        raise ValueError("order must be an object")
    missing = [field for field in IDENTITY_FIELDS if order.get(field) is None]
    if missing:
        raise ValueError("order identity missing fields: " + ",".join(missing))
    return {field: order[field] for field in IDENTITY_FIELDS}


def compute_idempotency_key(order: Mapping[str, Any]) -> str:
    identity = order_identity(order)
    return "idem_" + sha256_hex(canonical_json(identity))[:32]


derive_idempotency_key = compute_idempotency_key
idempotency_key_for = compute_idempotency_key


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


def _classify_dispatch_outcome(raw: Any) -> tuple[str, str | None, str | None]:
    """Return (SUCCESS|NOT_APPLIED|UNKNOWN, reason_code, returned_dispatch_id)."""
    returned_id: str | None = None
    if isinstance(raw, Mapping):
        candidate = raw.get("dispatch_id")
        if isinstance(candidate, str) and _SAFE_TEXT_RE.fullmatch(candidate):
            returned_id = candidate
        if bool(raw.get("ambiguous") is True):
            return "UNKNOWN", "DISPATCH_OUTCOME_AMBIGUOUS", returned_id
        status_value = None
        for key in ("status", "outcome", "state", "result"):
            value = raw.get(key)
            if isinstance(value, str) and value.strip():
                status_value = value.strip().upper()
                break
        if status_value is not None:
            if status_value in _UNKNOWN_TOKENS:
                return "UNKNOWN", f"DISPATCH_OUTCOME_{status_value}", returned_id
            if status_value in _NOT_APPLIED_TOKENS:
                return "NOT_APPLIED", f"DISPATCH_OUTCOME_{status_value}", returned_id
            if status_value in _SUCCESS_TOKENS:
                return "SUCCESS", None, returned_id
            # Unknown structured status is fail-closed.
            return "UNKNOWN", "DISPATCH_OUTCOME_UNRECOGNIZED_STATUS", returned_id
        if raw.get("not_applied") is True or raw.get("applied") is False:
            return "NOT_APPLIED", "DISPATCH_EXPLICIT_NOT_APPLIED", returned_id
        if raw.get("ok") is False:
            return "UNKNOWN", "DISPATCH_RESULT_OK_FALSE_AMBIGUOUS", returned_id
        return "SUCCESS", None, returned_id
    if raw is None:
        return "SUCCESS", None, None
    if isinstance(raw, bool):
        if raw:
            return "SUCCESS", None, None
        return "UNKNOWN", "DISPATCH_BOOL_FALSE_AMBIGUOUS", None
    if isinstance(raw, str):
        token = raw.strip().upper()
        if token in _UNKNOWN_TOKENS:
            return "UNKNOWN", f"DISPATCH_OUTCOME_{token}", None
        if token in _NOT_APPLIED_TOKENS:
            return "NOT_APPLIED", f"DISPATCH_OUTCOME_{token}", None
        if token in _SUCCESS_TOKENS:
            return "SUCCESS", None, None
        return "UNKNOWN", "DISPATCH_STRING_RESULT_UNRECOGNIZED", None
    # Any returned object without structured failure evidence is treated as success:
    # the callable returned normally.
    return "SUCCESS", None, None


def _base_result(
    status: str,
    *,
    ok: bool,
    code: str | None = None,
    reason: str | None = None,
    work_order_id: str | None = None,
    ticket_id: str | None = None,
    idempotency_key: str | None = None,
    action_id: str | None = None,
    dispatch_id: str | None = None,
    category: str | None = None,
    target_seat: str | None = None,
    partition: str | None = None,
    spec_hash: str | None = None,
    spec_kind: str | None = None,
    seat_type: str | None = None,
    evidence_kind: str | None = None,
    evidence_label: str | None = None,
    real_dispatch_evidence: bool = False,
    activation_gate_used: bool = False,
    mvp: bool = False,
    mvp_mode_used: bool = False,
    board_card_id: str | None = None,
    owner_approved: bool = False,
    owner_approved_at: str | None = None,
    owner_approval_id: str | None = None,
    dispatcher_called: bool = False,
    rejected: bool = False,
    retryable: bool = False,
    indeterminate: bool = False,
    requires_l1_review: bool = False,
    auto_reexecuted: bool = False,
) -> DispatchResult:
    return DispatchResult({
        "status": status,
        "ok": ok,
        "code": code,
        "reason": reason,
        "rejected": rejected,
        "retryable": retryable,
        "indeterminate": indeterminate,
        "requires_l1_review": requires_l1_review,
        "auto_reexecuted": auto_reexecuted,
        "work_order_id": work_order_id,
        "ticket_id": ticket_id,
        "idempotency_key": idempotency_key,
        "action_id": action_id,
        "dispatch_id": dispatch_id,
        "category": category,
        "target_seat": target_seat,
        "partition": partition,
        "spec_hash": spec_hash,
        "spec_kind": spec_kind,
        "seat_type": seat_type,
        "evidence_kind": evidence_kind,
        "evidence_label": evidence_label,
        "real_dispatch_evidence": bool(real_dispatch_evidence),
        "activation_gate_used": bool(activation_gate_used),
        "mvp": bool(mvp),
        "mvp_mode_used": bool(mvp_mode_used),
        "board_card_id": board_card_id,
        "owner_approved": bool(owner_approved),
        "owner_approved_at": owner_approved_at,
        "owner_approval_id": owner_approval_id,
        "claim_ceiling": CLAIM_CEILING,
        "dispatcher_called": bool(dispatcher_called),
    })


def _dispatch_action_id(work_order_id: str, attempt: int) -> str:
    raw = f"dispatch:{work_order_id}:a{attempt}"
    if len(raw) <= 160 and ACTION_RE.fullmatch(raw):
        return raw
    return f"dispatch:{sha256_hex(work_order_id)[:24]}:a{attempt}"


def _parse_payload(row: Mapping[str, Any]) -> dict[str, Any]:
    try:
        value = json.loads(str(row.get("payload_json") or "{}"))
        return value if isinstance(value, dict) else {}
    except Exception:  # noqa: BLE001
        return {}


class DispatchBroker:
    """Write-ahead, idempotent dispatch broker with L1 indeterminate isolation."""

    def __init__(
        self,
        journal: Journal,
        whitelist: DispatchWhitelist | Mapping[str, Any] | Path | str | None = None,
        *,
        root: Path | str | None = None,
        config_path: Path | str | None = None,
        crash_hook: Callable[..., Any] | None = None,
        l1_notifier: Callable[[dict[str, Any]], Any] | None = None,
        mvp_controller: Any | None = None,
    ):
        self.journal = journal
        if whitelist is None:
            if config_path is not None:
                self.whitelist = DispatchWhitelist.from_path(config_path)
            else:
                self.whitelist = DispatchWhitelist.load(root)
        elif isinstance(whitelist, DispatchWhitelist):
            self.whitelist = whitelist
        elif isinstance(whitelist, (str, Path)):
            self.whitelist = DispatchWhitelist.from_path(whitelist)
        elif isinstance(whitelist, Mapping):
            self.whitelist = DispatchWhitelist(whitelist)
        else:
            raise WhitelistConfigError("unsupported whitelist argument")
        self.crash_hook = crash_hook
        self.l1_notifier = l1_notifier
        self.mvp_controller = mvp_controller

    def _usage(self) -> dict[str, Any]:
        dispatched: dict[str, dict[str, Any]] = {}
        released: set[str] = set()
        for row in self.journal.events():
            et = row.get("event_type")
            payload = _parse_payload(row)
            wo = row.get("work_order_id") or payload.get("work_order_id")
            if et == "DISPATCH_DISPATCHED":
                if wo and wo not in dispatched:
                    dispatched[wo] = payload
            elif et == "DISPATCH_RECONCILED":
                if (
                    payload.get("release_seat") is True
                    or payload.get("seat_released") is True
                    or str(payload.get("state", "")).upper() == "RELEASED"
                ) and wo:
                    released.add(wo)
            elif et == "MVP_SCHEDULE_UPDATED" and payload.get("mvp") is True and wo:
                # MVP is one-at-a-time: a scheduled/closed MVP work order frees
                # the single seat without needing a separate release call.
                released.add(wo)
        active = {wo: p for wo, p in dispatched.items() if wo not in released}
        active_by_cat = Counter(
            str(p.get("category")) for p in active.values() if p.get("category")
        )
        total_by_cat = Counter(
            str(p.get("category")) for p in dispatched.values() if p.get("category")
        )
        return {
            "active_global": len(active),
            "active_by_category": dict(active_by_cat),
            "dispatched_by_category": dict(total_by_cat),
        }

    def _consumption_verdict(self, work_order_id: str, key: str) -> tuple[bool, str]:
        all_events = self.journal.events()
        key_events = [e for e in all_events if e.get("idempotency_key") == key]
        wo_events = [e for e in all_events if e.get("work_order_id") == work_order_id]
        action_ids = {
            e.get("action_id") for e in (key_events + wo_events) if e.get("action_id")
        }
        related = [
            e for e in all_events
            if e.get("action_id") in action_ids
            and e.get("event_type") in _DISPATCH_ATTEMPT_TYPES
        ]

        for event in related:
            et = event.get("event_type")
            if et in {"DISPATCH_DISPATCHED", "INDETERMINATE_MARKED"}:
                return True, f"PRIOR_{et}"

        for event in wo_events:
            if event.get("event_type") not in _DISPATCH_ATTEMPT_TYPES:
                continue
            other_key = event.get("idempotency_key")
            if other_key and other_key != key:
                return True, "WORK_ORDER_ALREADY_TOUCHED_BY_OTHER_IDEMPOTENCY_KEY"

        grouped: dict[str, list[dict[str, Any]]] = {}
        for event in related:
            aid = event.get("action_id")
            if aid:
                grouped.setdefault(aid, []).append(event)

        has_retryable_not_applied = False
        for evs in grouped.values():
            evs_sorted = sorted(evs, key=lambda r: int(r["seq"]))
            pending = [e for e in evs_sorted if e.get("event_type") == "DECISION_PENDING"]
            outcomes = [
                e for e in evs_sorted
                if e.get("event_type") in {"OUTCOME", "DISPATCH_OUTCOME"}
            ]
            last_outcome = outcomes[-1] if outcomes else None
            if pending and last_outcome is None:
                return True, "PRIOR_DECISION_PENDING_WITHOUT_TERMINAL_OUTCOME"
            if last_outcome is not None:
                state = str(last_outcome.get("state") or "").upper()
                if not state:
                    state = str(_parse_payload(last_outcome).get("outcome", "")).upper()
                if state in _NOT_APPLIED_STATES:
                    has_retryable_not_applied = True
                    continue
                return True, f"PRIOR_DISPATCH_OUTCOME_{state or 'UNKNOWN'}"
            if pending:
                return True, "PRIOR_DECISION_PENDING"
            for event in evs_sorted:
                et = event.get("event_type")
                if et in {"DISPATCH_REJECTED", "DISPATCH_DENIED", "DISPATCH_RECONCILED"}:
                    return True, f"PRIOR_{et}"

        try:
            replay = self.journal.replay()
            replay_consumed = key in set(replay.get("consumed_idempotency_keys", []))
        except Exception:  # noqa: BLE001
            replay_consumed = True
        if replay_consumed and not has_retryable_not_applied:
            return True, "REPLAY_CONSUMED_IDEMPOTENCY_KEY"
        if related and not has_retryable_not_applied:
            return True, "PRIOR_DISPATCH_EVENT_PRESENT"
        return False, ""

    def _next_attempt(self, work_order_id: str, key: str) -> int:
        count = 0
        for row in self.journal.events():
            if row.get("event_type") != "DECISION_PENDING":
                continue
            if row.get("idempotency_key") == key or row.get("work_order_id") == work_order_id:
                count += 1
        return count + 1

    def _audit_rejection(self, code: str, reason: str,
                         audit_payload: Mapping[str, Any] | None = None,
                         **extra: Any) -> str | None:
        payload: dict[str, Any] = {
            "code": code,
            "reason": reason,
            "dispatched": False,
            "claim_ceiling": CLAIM_CEILING,
        }
        for key, value in extra.items():
            if isinstance(value, str) and value and len(value) <= 160:
                payload[key] = value
        if isinstance(audit_payload, Mapping):
            for key, value in audit_payload.items():
                if isinstance(value, (bool, int, float)) or (
                    isinstance(value, str) and len(value) <= 200
                ):
                    payload[str(key)] = value
        try:
            row = self.journal.append_event(
                "DISPATCH_REJECTED", payload, state="REJECTED", source="daemon"
            )
            return str(row.get("event_id")) if row else None
        except Exception:  # noqa: BLE001
            return None

    def _notify_l1(self, payload: dict[str, Any]) -> None:
        if self.l1_notifier is None:
            return
        try:
            _call_with_optional_arg(self.l1_notifier, payload)
        except Exception:  # noqa: BLE001
            pass

    def release_seat(self, work_order_id: str, *, reason: str = "SEAT_RELEASED") -> DispatchResult:
        if not isinstance(work_order_id, str) or not ACTION_RE.fullmatch(work_order_id):
            return _base_result(
                "REJECTED_WHITELIST", ok=False, code="WORK_ORDER_ID_INVALID",
                reason="invalid work_order_id", rejected=True,
            )
        safe_reason = reason if isinstance(reason, str) and _SAFE_TEXT_RE.fullmatch(reason) else "SEAT_RELEASED"
        try:
            event = self.journal.append_event(
                "DISPATCH_RECONCILED",
                {
                    "state": "RELEASED",
                    "release_seat": True,
                    "seat_released": True,
                    "reason": safe_reason,
                    "work_order_id": work_order_id,
                },
                state="RELEASED",
                work_order_id=work_order_id,
                source="daemon",
            )
        except Exception as exc:  # noqa: BLE001
            return _base_result(
                "REJECTED_WHITELIST", ok=False, code="SEAT_RELEASE_AUDIT_FAILED",
                reason=type(exc).__name__, rejected=True, work_order_id=work_order_id,
            )
        result = _base_result(
            "SEAT_RELEASED", ok=True, work_order_id=work_order_id,
            action_id=None, requires_l1_review=False,
        )
        result["journal_event_id"] = event.get("event_id")
        result["released"] = True
        return result

    def submit(
        self,
        order: Mapping[str, Any],
        dispatcher_callable: Callable[..., Any],
        activation_allowed: bool = False,
        crash_hook: Callable[..., Any] | None = None,
        mvp_mode_allowed: bool = False,
    ) -> DispatchResult:
        if not isinstance(order, Mapping):
            result = _base_result(
                STATUS_REJECTED_WHITELIST, ok=False, code="ORDER_NOT_OBJECT",
                reason="dispatch order must be an object", rejected=True,
            )
            self._audit_rejection("ORDER_NOT_OBJECT", "dispatch order must be an object")
            return result

        work_order_id = order.get("work_order_id") if isinstance(order.get("work_order_id"), str) else None
        try:
            key: str | None = compute_idempotency_key(order)
        except Exception as exc:  # noqa: BLE001
            key = None
            key_error = str(exc)
        else:
            key_error = None

        # Idempotency dominates every later check: once touched, never dispatch again.
        if key is not None and work_order_id is not None:
            consumed, why = self._consumption_verdict(work_order_id, key)
            if consumed:
                result = _base_result(
                    STATUS_REJECTED_ALREADY_CONSUMED,
                    ok=False,
                    code="ALREADY_CONSUMED",
                    reason=why,
                    work_order_id=work_order_id,
                    ticket_id=order.get("ticket_id") if isinstance(order.get("ticket_id"), str) else None,
                    idempotency_key=key,
                    category=order.get("category") if isinstance(order.get("category"), str) else None,
                    target_seat=order.get("target_seat") if isinstance(order.get("target_seat"), str) else None,
                    partition=order.get("partition") if isinstance(order.get("partition"), str) else None,
                    spec_hash=order.get("spec_hash") if isinstance(order.get("spec_hash"), str) else None,
                    spec_kind=order.get("spec_kind") if isinstance(order.get("spec_kind"), str) else None,
                    rejected=True,
                    dispatcher_called=False,
                    requires_l1_review=False,
                )
                result["consumed_idempotency_key"] = True
                return result

        if not callable(dispatcher_callable):
            result = _base_result(
                STATUS_REJECTED_WHITELIST, ok=False, code="DISPATCHER_NOT_CALLABLE",
                reason="dispatcher_callable must be callable", rejected=True,
                work_order_id=work_order_id, idempotency_key=key,
            )
            self._audit_rejection(
                "DISPATCHER_NOT_CALLABLE", "dispatcher_callable must be callable"
            )
            return result

        if key is None:
            result = _base_result(
                STATUS_REJECTED_WHITELIST, ok=False, code="ORDER_IDENTITY_INCOMPLETE",
                reason=key_error or "order identity incomplete", rejected=True,
                work_order_id=work_order_id,
            )
            self._audit_rejection(
                "ORDER_IDENTITY_INCOMPLETE", key_error or "order identity incomplete"
            )
            return result

        raw_category = order.get("category")
        is_mvp_order = bool(
            isinstance(raw_category, str)
            and (
                raw_category.startswith("MVP_")
                or bool(
                    self.whitelist.categories.get(raw_category, {}).get("_requires_mvp_mode")
                )
            )
        )
        mvp_gate: dict[str, Any] = {
            "allowed": bool(mvp_mode_allowed) if is_mvp_order else False,
            "code": None,
            "reason": None,
        }
        if is_mvp_order and self.mvp_controller is not None:
            try:
                mvp_gate = self.mvp_controller.dispatch_gate()
            except Exception as exc:  # noqa: BLE001
                mvp_gate = {"allowed": False, "code": "MVP_MODE_GATE_ERROR",
                            "reason": type(exc).__name__}
        mvp_audit: dict[str, Any] = {}
        if is_mvp_order:
            mvp_audit = {
                "mvp": True,
                "board_card_id": order.get("board_card_id")
                if isinstance(order.get("board_card_id"), str) else None,
                "owner_approval_id": order.get("owner_approval_id")
                if isinstance(order.get("owner_approval_id"), str) else None,
                "owner_approved_at": order.get("owner_approved_at")
                if isinstance(order.get("owner_approved_at"), str) else None,
                "owner_approved_claimed": order.get("owner_approved") is True,
            }
        if is_mvp_order and not bool(mvp_gate.get("allowed")):
            gate_code = str(mvp_gate.get("code") or "MVP_MODE_REQUIRED_BEFORE_REAL_DISPATCH")
            gate_reason = str(mvp_gate.get("reason") or "mvp_mode gate rejected dispatch")
            result = _base_result(
                STATUS_REJECTED_WHITELIST,
                ok=False,
                code=gate_code,
                reason=gate_reason,
                work_order_id=work_order_id,
                ticket_id=order.get("ticket_id") if isinstance(order.get("ticket_id"), str) else None,
                idempotency_key=key,
                category=raw_category if isinstance(raw_category, str) else None,
                target_seat=order.get("target_seat") if isinstance(order.get("target_seat"), str) else None,
                partition=order.get("partition") if isinstance(order.get("partition"), str) else None,
                spec_hash=order.get("spec_hash") if isinstance(order.get("spec_hash"), str) else None,
                spec_kind=order.get("spec_kind") if isinstance(order.get("spec_kind"), str) else None,
                mvp=True,
                mvp_mode_used=False,
                board_card_id=order.get("board_card_id") if isinstance(order.get("board_card_id"), str) else None,
                owner_approved=False,
                owner_approved_at=order.get("owner_approved_at") if isinstance(order.get("owner_approved_at"), str) else None,
                owner_approval_id=order.get("owner_approval_id") if isinstance(order.get("owner_approval_id"), str) else None,
                rejected=True,
                dispatcher_called=False,
            )
            self._audit_rejection(
                gate_code, gate_reason, audit_payload=mvp_audit,
                work_order_id=work_order_id, idempotency_key=key,
            )
            return result

        try:
            validated = self.whitelist.validate_order(
                order,
                activation_allowed=bool(activation_allowed),
                mvp_allowed=bool(mvp_gate.get("allowed")) if is_mvp_order else False,
                usage=self._usage(),
            )
        except WhitelistViolation as exc:
            result = _base_result(
                STATUS_REJECTED_WHITELIST,
                ok=False,
                code=exc.code,
                reason=exc.reason,
                work_order_id=work_order_id,
                ticket_id=order.get("ticket_id") if isinstance(order.get("ticket_id"), str) else None,
                idempotency_key=key,
                category=order.get("category") if isinstance(order.get("category"), str) else None,
                target_seat=order.get("target_seat") if isinstance(order.get("target_seat"), str) else None,
                partition=order.get("partition") if isinstance(order.get("partition"), str) else None,
                spec_hash=order.get("spec_hash") if isinstance(order.get("spec_hash"), str) else None,
                spec_kind=order.get("spec_kind") if isinstance(order.get("spec_kind"), str) else None,
                mvp=is_mvp_order,
                mvp_mode_used=bool(is_mvp_order and mvp_gate.get("allowed")),
                board_card_id=order.get("board_card_id") if isinstance(order.get("board_card_id"), str) else None,
                owner_approved=bool(is_mvp_order and order.get("owner_approved") is True),
                owner_approved_at=order.get("owner_approved_at") if isinstance(order.get("owner_approved_at"), str) else None,
                owner_approval_id=order.get("owner_approval_id") if isinstance(order.get("owner_approval_id"), str) else None,
                rejected=True,
                dispatcher_called=False,
            )
            self._audit_rejection(
                exc.code,
                exc.reason,
                audit_payload=mvp_audit if is_mvp_order else None,
                work_order_id=work_order_id,
                idempotency_key=key,
            )
            return result
        except WhitelistConfigError as exc:
            result = _base_result(
                STATUS_REJECTED_WHITELIST, ok=False, code="WHITELIST_CONFIG_INVALID",
                reason=str(exc), rejected=True, work_order_id=work_order_id,
                idempotency_key=key, dispatcher_called=False,
            )
            self._audit_rejection("WHITELIST_CONFIG_INVALID", str(exc))
            return result

        mvp_approval_event_id: str | None = None
        if validated.mvp:
            from . import mvp as _mvp_mod

            max_age_seconds = 3600
            if self.mvp_controller is not None:
                cfg = getattr(self.mvp_controller, "config", None)
                if isinstance(cfg, Mapping):
                    approval_cfg = cfg.get("owner_approval")
                    if isinstance(approval_cfg, Mapping):
                        try:
                            max_age_seconds = int(approval_cfg.get("max_age_seconds", 3600))
                        except (TypeError, ValueError):
                            max_age_seconds = 3600
            approval = _mvp_mod.verify_owner_approval(
                self.journal,
                work_order_id=validated.work_order_id,
                spec_hash=validated.spec_hash,
                board_card_id=str(validated.board_card_id or ""),
                owner_approval_id=str(validated.owner_approval_id or ""),
                owner_approved_at=str(validated.owner_approved_at or ""),
                max_age_seconds=max_age_seconds,
            )
            if not approval.get("ok"):
                code = str(approval.get("code") or "OWNER_APPROVAL_REQUIRED")
                reason = str(approval.get("reason") or "owner approval rejected")
                audit = dict(mvp_audit)
                audit["owner_approval_verified"] = False
                result = _base_result(
                    STATUS_REJECTED_WHITELIST, ok=False, code=code, reason=reason,
                    work_order_id=work_order_id, ticket_id=validated.ticket_id,
                    idempotency_key=key, category=validated.category,
                    target_seat=validated.target_seat, partition=validated.partition,
                    spec_hash=validated.spec_hash, spec_kind=validated.spec_kind,
                    seat_type=validated.seat_type, evidence_kind=validated.evidence_kind,
                    evidence_label=validated.evidence_label,
                    mvp=True, mvp_mode_used=True,
                    board_card_id=validated.board_card_id,
                    owner_approved=False,
                    owner_approved_at=validated.owner_approved_at,
                    owner_approval_id=validated.owner_approval_id,
                    rejected=True, dispatcher_called=False,
                )
                self._audit_rejection(
                    code, reason, audit_payload=audit,
                    work_order_id=work_order_id, idempotency_key=key,
                )
                return result
            open_other = [
                wo for wo in _mvp_mod.open_mvp_work_orders(self.journal)
                if wo != validated.work_order_id
            ]
            if open_other:
                code = "MVP_ONE_AT_A_TIME_ACTIVE_WORK_ORDER"
                reason = "an earlier MVP work order is still open; reconcile its reply first"
                audit = dict(mvp_audit)
                audit["open_other_work_order_count"] = len(open_other)
                result = _base_result(
                    STATUS_REJECTED_WHITELIST, ok=False, code=code, reason=reason,
                    work_order_id=work_order_id, ticket_id=validated.ticket_id,
                    idempotency_key=key, category=validated.category,
                    target_seat=validated.target_seat, partition=validated.partition,
                    spec_hash=validated.spec_hash, spec_kind=validated.spec_kind,
                    seat_type=validated.seat_type, evidence_kind=validated.evidence_kind,
                    evidence_label=validated.evidence_label,
                    mvp=True, mvp_mode_used=True,
                    board_card_id=validated.board_card_id,
                    owner_approved=True,
                    owner_approved_at=validated.owner_approved_at,
                    owner_approval_id=validated.owner_approval_id,
                    rejected=True, dispatcher_called=False,
                )
                self._audit_rejection(
                    code, reason, audit_payload=audit,
                    work_order_id=work_order_id, idempotency_key=key,
                )
                return result
            mvp_approval_event_id = approval.get("event_id")

        # Defensive: validated identity must match the idempotency key input.
        attempt = self._next_attempt(validated.work_order_id, key)
        action_id = _dispatch_action_id(validated.work_order_id, attempt)
        planned_dispatch_id = "disp_" + sha256_hex(
            f"dispatch-id|{key}|{attempt}"
        )[:32]
        real_evidence = validated.seat_type != SEAT_FAKE
        decision_payload = {
            "decision_type": "DISPATCH",
            "category": validated.category,
            "target_seat": validated.target_seat,
            "partition": validated.partition,
            "spec_kind": validated.spec_kind,
            "seat_type": validated.seat_type,
            "evidence_kind": validated.evidence_kind,
            "real_dispatch_evidence": real_evidence,
            "activation_gate_used": validated.activation_allowed,
            "claim_ceiling": CLAIM_CEILING,
            "attempt": attempt,
        }
        if validated.mvp:
            decision_payload.update({
                "mvp": True,
                "mvp_mode_used": True,
                "board_card_id": validated.board_card_id,
                "owner_approved": True,
                "owner_approved_at": validated.owner_approved_at,
                "owner_approval_id": validated.owner_approval_id,
                "owner_approval_event_id": mvp_approval_event_id,
                "activation_gate_not_used_for_mvp": True,
            })
        # Write-ahead must be durable before any external dispatch call.
        pending_event = self.journal.begin_decision(
            action_id,
            "DISPATCH",
            spec_hash=validated.spec_hash,
            dispatch_id=planned_dispatch_id,
            work_order_id=validated.work_order_id,
            idempotency_key=key,
            payload=decision_payload,
        )

        hook = crash_hook if crash_hook is not None else self.crash_hook
        if hook is not None:
            hook_context = {
                "order": copy.deepcopy(dict(order)),
                "work_order_id": validated.work_order_id,
                "idempotency_key": key,
                "action_id": action_id,
                "dispatch_id": planned_dispatch_id,
                "pending_event": pending_event,
                "phase": "AFTER_DECISION_PENDING_BEFORE_DISPATCHER",
            }
            # Exceptions (including SimulatedCrash) must propagate: the process
            # is modelled as dead after the durable write-ahead record.
            _call_with_optional_arg(hook, hook_context)

        failure_reason: str | None = None
        returned_dispatch_id: str | None = None
        try:
            raw_result = _call_with_optional_arg(dispatcher_callable, order)
            classification, failure_reason, returned_dispatch_id = _classify_dispatch_outcome(
                raw_result
            )
        except NotAppliedError:
            classification = "NOT_APPLIED"
            failure_reason = "DISPATCHER_EXPLICIT_NOT_APPLIED"
        except Exception as exc:  # noqa: BLE001
            classification = "UNKNOWN"
            failure_reason = f"DISPATCHER_EXCEPTION_{type(exc).__name__}"

        dispatch_id = returned_dispatch_id or planned_dispatch_id

        if classification == "SUCCESS":
            dispatched_payload = {
                "outcome": "DISPATCHED",
                "category": validated.category,
                "target_seat": validated.target_seat,
                "partition": validated.partition,
                "spec_kind": validated.spec_kind,
                "seat_type": validated.seat_type,
                "evidence_kind": validated.evidence_kind,
                "evidence_label": validated.evidence_label,
                "real_dispatch_evidence": real_evidence,
                "activation_gate_used": validated.activation_allowed,
                "claim_ceiling": CLAIM_CEILING,
                "dispatch_id": dispatch_id,
                "dispatcher_called": True,
            }
            if validated.mvp:
                dispatched_payload.update({
                    "mvp": True,
                    "mvp_mode_used": True,
                    "board_card_id": validated.board_card_id,
                    "owner_approved": True,
                    "owner_approved_at": validated.owner_approved_at,
                    "owner_approval_id": validated.owner_approval_id,
                    "owner_approval_event_id": mvp_approval_event_id,
                })
            try:
                dispatched_event = self.journal.append_event(
                    "DISPATCH_DISPATCHED",
                    dispatched_payload,
                    state="DISPATCHED",
                    spec_hash=validated.spec_hash,
                    dispatch_id=dispatch_id,
                    action_id=action_id,
                    work_order_id=validated.work_order_id,
                    idempotency_key=key,
                )
                outcome_event = self.journal.record_outcome(
                    action_id,
                    "DISPATCHED",
                    payload={
                        "dispatch_id": dispatch_id,
                        "category": validated.category,
                        "seat_type": validated.seat_type,
                        "evidence_kind": validated.evidence_kind,
                        "claim_ceiling": CLAIM_CEILING,
                        **({
                            "mvp": True,
                            "board_card_id": validated.board_card_id,
                            "owner_approved": True,
                            "owner_approved_at": validated.owner_approved_at,
                            "owner_approval_id": validated.owner_approval_id,
                        } if validated.mvp else {}),
                    },
                    spec_hash=validated.spec_hash,
                    dispatch_id=dispatch_id,
                    work_order_id=validated.work_order_id,
                    idempotency_key=key,
                )
            except Exception as exc:  # noqa: BLE001
                # Dispatch already happened; never re-run. Mark indeterminate for L1.
                return self._record_indeterminate(
                    validated,
                    key,
                    action_id,
                    dispatch_id,
                    f"POST_DISPATCH_JOURNAL_FAILURE_{type(exc).__name__}",
                )
            result = _base_result(
                STATUS_DISPATCHED,
                ok=True,
                work_order_id=validated.work_order_id,
                ticket_id=validated.ticket_id,
                idempotency_key=key,
                action_id=action_id,
                dispatch_id=dispatch_id,
                category=validated.category,
                target_seat=validated.target_seat,
                partition=validated.partition,
                spec_hash=validated.spec_hash,
                spec_kind=validated.spec_kind,
                seat_type=validated.seat_type,
                evidence_kind=validated.evidence_kind,
                evidence_label=validated.evidence_label,
                real_dispatch_evidence=real_evidence,
                activation_gate_used=validated.activation_allowed,
                mvp=validated.mvp,
                mvp_mode_used=validated.mvp_mode_used,
                board_card_id=validated.board_card_id,
                owner_approved=validated.owner_approved,
                owner_approved_at=validated.owner_approved_at,
                owner_approval_id=validated.owner_approval_id,
                dispatcher_called=True,
            )
            result["journal_event_id"] = outcome_event.get("event_id")
            result["dispatched_event_id"] = dispatched_event.get("event_id")
            result["evidence_digest"] = compute_evidence_digest(result)
            result["evidence_schema"] = "TRACK1-S2-DISPATCH-EVIDENCE/1"
            return result

        if classification == "NOT_APPLIED":
            retry_reason = failure_reason or "DISPATCH_NOT_APPLIED"
            try:
                self.journal.append_event(
                    "DISPATCH_OUTCOME",
                    {
                        "outcome": "NOT_APPLIED",
                        "reason": retry_reason,
                        "retryable": True,
                        "category": validated.category,
                        "target_seat": validated.target_seat,
                        "partition": validated.partition,
                        "seat_type": validated.seat_type,
                        "dispatch_id": dispatch_id,
                        **({
                            "mvp": True,
                            "board_card_id": validated.board_card_id,
                            "owner_approved": True,
                            "owner_approved_at": validated.owner_approved_at,
                            "owner_approval_id": validated.owner_approval_id,
                        } if validated.mvp else {}),
                    },
                    state="NOT_APPLIED",
                    spec_hash=validated.spec_hash,
                    dispatch_id=dispatch_id,
                    action_id=action_id,
                    work_order_id=validated.work_order_id,
                    idempotency_key=key,
                )
                outcome_event = self.journal.record_outcome(
                    action_id,
                    "NOT_APPLIED",
                    payload={
                        "reason": retry_reason,
                        "retryable": True,
                        "dispatch_id": dispatch_id,
                        **({
                            "mvp": True,
                            "board_card_id": validated.board_card_id,
                            "owner_approved_at": validated.owner_approved_at,
                        } if validated.mvp else {}),
                    },
                    spec_hash=validated.spec_hash,
                    dispatch_id=dispatch_id,
                    work_order_id=validated.work_order_id,
                    idempotency_key=key,
                )
            except Exception as exc:  # noqa: BLE001
                return self._record_indeterminate(
                    validated,
                    key,
                    action_id,
                    dispatch_id,
                    f"NOT_APPLIED_AUDIT_FAILED_{type(exc).__name__}",
                )
            result = _base_result(
                STATUS_NOT_APPLIED,
                ok=False,
                code=retry_reason,
                reason="dispatcher explicitly certified NOT_APPLIED; retry with same identity is allowed",
                work_order_id=validated.work_order_id,
                ticket_id=validated.ticket_id,
                idempotency_key=key,
                action_id=action_id,
                dispatch_id=dispatch_id,
                category=validated.category,
                target_seat=validated.target_seat,
                partition=validated.partition,
                spec_hash=validated.spec_hash,
                spec_kind=validated.spec_kind,
                seat_type=validated.seat_type,
                evidence_kind=validated.evidence_kind,
                evidence_label=validated.evidence_label,
                real_dispatch_evidence=False,
                activation_gate_used=validated.activation_allowed,
                mvp=validated.mvp,
                mvp_mode_used=validated.mvp_mode_used,
                board_card_id=validated.board_card_id,
                owner_approved=validated.owner_approved,
                owner_approved_at=validated.owner_approved_at,
                owner_approval_id=validated.owner_approval_id,
                dispatcher_called=True,
                retryable=True,
                rejected=False,
            )
            result["journal_event_id"] = outcome_event.get("event_id")
            return result

        # UNKNOWN / ambiguous / dispatcher exception: never re-dispatch.
        return self._record_indeterminate(
            validated,
            key,
            action_id,
            dispatch_id,
            failure_reason or "DISPATCH_OUTCOME_UNKNOWN",
        )

    def _record_indeterminate(
        self,
        validated: ValidatedOrder,
        key: str,
        action_id: str,
        dispatch_id: str,
        reason: str,
    ) -> DispatchResult:
        event = None
        audit_error = None
        try:
            event = self.journal.append_event(
                "INDETERMINATE_MARKED",
                {
                    "action": "DISPATCH",
                    "outcome": "UNKNOWN",
                    "reason": reason,
                    "auto_reexecuted": False,
                    "requires_l1_review": True,
                    "isolated_to_l1_queue": True,
                    "category": validated.category,
                    "target_seat": validated.target_seat,
                    "partition": validated.partition,
                    "seat_type": validated.seat_type,
                    "evidence_kind": validated.evidence_kind,
                    "dispatch_id": dispatch_id,
                    **({
                        "mvp": True,
                        "board_card_id": validated.board_card_id,
                        "owner_approved": True,
                        "owner_approved_at": validated.owner_approved_at,
                        "owner_approval_id": validated.owner_approval_id,
                    } if validated.mvp else {}),
                },
                state="INDETERMINATE",
                spec_hash=validated.spec_hash,
                dispatch_id=dispatch_id,
                action_id=action_id,
                work_order_id=validated.work_order_id,
                idempotency_key=key,
            )
        except Exception as exc:  # noqa: BLE001
            audit_error = type(exc).__name__
        result = _base_result(
            STATUS_INDETERMINATE,
            ok=False,
            code="DISPATCH_INDETERMINATE",
            reason=reason,
            work_order_id=validated.work_order_id,
            ticket_id=validated.ticket_id,
            idempotency_key=key,
            action_id=action_id,
            dispatch_id=dispatch_id,
            category=validated.category,
            target_seat=validated.target_seat,
            partition=validated.partition,
            spec_hash=validated.spec_hash,
            spec_kind=validated.spec_kind,
            seat_type=validated.seat_type,
            evidence_kind=validated.evidence_kind,
            evidence_label=validated.evidence_label,
            real_dispatch_evidence=False,
            activation_gate_used=validated.activation_allowed,
            mvp=validated.mvp,
            mvp_mode_used=validated.mvp_mode_used,
            board_card_id=validated.board_card_id,
            owner_approved=validated.owner_approved,
            owner_approved_at=validated.owner_approved_at,
            owner_approval_id=validated.owner_approval_id,
            dispatcher_called=True,
            retryable=False,
            indeterminate=True,
            requires_l1_review=True,
            auto_reexecuted=False,
        )
        result["journal_event_id"] = event.get("event_id") if event else None
        result["isolated_to_l1_queue"] = True
        if audit_error:
            result["audit_error"] = audit_error
        self._notify_l1({
            "type": "DISPATCH_INDETERMINATE_MARKED",
            "work_order_id": validated.work_order_id,
            "idempotency_key": key,
            "action_id": action_id,
            "reason": reason,
            "requires_l1_review": True,
            "auto_reexecuted": False,
        })
        return result

    def list_indeterminate_queue(self) -> list[dict[str, Any]]:
        """Return L1 indeterminate isolation queue reconstructed from durable journal."""
        all_events = self.journal.events()
        by_action: dict[str, list[dict[str, Any]]] = {}
        for row in all_events:
            aid = row.get("action_id")
            if aid:
                by_action.setdefault(str(aid), []).append(row)
        entries: list[dict[str, Any]] = []
        for aid, evs in by_action.items():
            evs_sorted = sorted(evs, key=lambda r: int(r["seq"]))
            inds = [
                e for e in evs_sorted
                if e.get("event_type") == "INDETERMINATE_MARKED"
            ]
            if not inds:
                continue
            ind = inds[-1]
            payload = _parse_payload(ind)
            source = next(
                (e for e in evs_sorted if e.get("work_order_id") or e.get("idempotency_key")),
                None,
            )
            decision = next(
                (e for e in evs_sorted if e.get("event_type") == "DECISION_PENDING"),
                None,
            )
            decision_payload = _parse_payload(decision) if decision else {}
            work_order_id = (
                (source or {}).get("work_order_id")
                or payload.get("work_order_id")
            )
            idem = (
                (source or {}).get("idempotency_key")
                or payload.get("idempotency_key")
            )
            reason = str(payload.get("reason") or "DISPATCH_INDETERMINATE")
            action = str(payload.get("action") or "DISPATCH")
            entry: dict[str, Any] = {
                "work_order_id": work_order_id,
                "work_order": work_order_id,
                "idempotency_key": idem,
                "idempotency": idem,
                "action": action,
                "action_id": aid,
                "reason": reason,
                "auto_reexecuted": False,
                "requires_l1_review": True,
                "isolated_to_l1_queue": True,
                "status": "INDETERMINATE",
                "dispatch_id": (source or {}).get("dispatch_id") or payload.get("dispatch_id"),
                "spec_hash": (source or {}).get("spec_hash") or payload.get("spec_hash"),
                "category": decision_payload.get("category") or payload.get("category"),
                "target_seat": decision_payload.get("target_seat") or payload.get("target_seat"),
                "seat_type": decision_payload.get("seat_type") or payload.get("seat_type"),
                "event_id": ind.get("event_id"),
                "seq": ind.get("seq"),
                "ts_utc": ind.get("ts_utc"),
            }
            entries.append(entry)
        entries.sort(key=lambda item: int(item.get("seq") or 0))
        return entries

    def startup_reconcile(self, reason: str = "DAEMON_RESTART_WITH_PENDING_DECISION") -> list[dict[str, Any]]:
        """Mark interrupted write-ahead decisions indeterminate before accepting orders."""
        return self.journal.mark_interrupted_indeterminate(reason=reason)


def compute_evidence_digest(record: Mapping[str, Any]) -> str:
    data = {field: record.get(field) for field in _EVIDENCE_DIGEST_FIELDS}
    if record.get("mvp") is True:
        data.update({field: record.get(field) for field in _MVP_EVIDENCE_DIGEST_FIELDS})
    return object_digest(data)


def evidence_matches_seat_type(seat_type: str, evidence_kind: str) -> bool:
    return bool(
        isinstance(seat_type, str)
        and isinstance(evidence_kind, str)
        and EVIDENCE_KIND_BY_SEAT.get(seat_type) == evidence_kind
    )


def validate_dispatch_evidence(
    record: Mapping[str, Any],
    *,
    expected_seat_type: str | None = None,
    require_real: bool = False,
    strict_digest: bool = False,
) -> dict[str, Any]:
    errors: list[str] = []
    if not isinstance(record, Mapping):
        return {"ok": False, "errors": ["RECORD_NOT_OBJECT"]}
    seat_type = record.get("seat_type")
    evidence_kind = record.get("evidence_kind")
    if seat_type not in EVIDENCE_KIND_BY_SEAT:
        errors.append("SEAT_TYPE_UNKNOWN")
    else:
        expected_kind = EVIDENCE_KIND_BY_SEAT[str(seat_type)]
        if evidence_kind != expected_kind:
            errors.append("EVIDENCE_KIND_SEAT_TYPE_MISMATCH")
        if "evidence_label" in record and record.get("evidence_label") != expected_kind:
            errors.append("EVIDENCE_LABEL_SEAT_TYPE_MISMATCH")
        if "real_dispatch_evidence" in record:
            expected_real = seat_type != SEAT_FAKE
            if bool(record.get("real_dispatch_evidence")) != expected_real:
                errors.append("REAL_DISPATCH_EVIDENCE_FLAG_MISMATCH")
        elif strict_digest:
            errors.append("REAL_DISPATCH_EVIDENCE_FLAG_MISSING")
        if seat_type == SEAT_FAKE and record.get("real_dispatch_evidence") is True:
            errors.append("FAKE_CLAIMED_AS_REAL_DISPATCH_EVIDENCE")
        if "claim_ceiling" in record and record.get("claim_ceiling") != CLAIM_CEILING:
            errors.append("CLAIM_CEILING_INVALID")
        category = record.get("category")
        expected_cat_seat = CATEGORY_SEAT_TYPE.get(str(category)) if category is not None else None
        if expected_cat_seat is not None and expected_cat_seat != seat_type:
            errors.append("CATEGORY_SEAT_TYPE_MISMATCH")
        if seat_type == SEAT_REAL and record.get("activation_gate_used") is not True:
            errors.append("REAL_SEAT_WITHOUT_ACTIVATION_GATE")
        if seat_type == SEAT_REAL_MVP:
            if record.get("mvp") is not True:
                errors.append("REAL_MVP_WITHOUT_MVP_FLAG")
            if record.get("mvp_mode_used") is not True:
                errors.append("REAL_MVP_WITHOUT_MVP_MODE")
            if record.get("activation_gate_used") is not False:
                errors.append("REAL_MVP_MUST_NOT_CLAIM_ACTIVATION_GATE")
            if record.get("owner_approved") is not True:
                errors.append("REAL_MVP_WITHOUT_OWNER_APPROVAL")
            if not isinstance(record.get("owner_approved_at"), str) or parse_utc(record.get("owner_approved_at")) is None:
                errors.append("REAL_MVP_WITHOUT_OWNER_APPROVAL_TIME")
            if not isinstance(record.get("owner_approval_id"), str) or not _MVP_OWNER_APPROVAL_ID_RE.fullmatch(str(record.get("owner_approval_id"))):
                errors.append("REAL_MVP_WITHOUT_OWNER_APPROVAL_ID")
            if not isinstance(record.get("board_card_id"), str) or not _MVP_BOARD_CARD_RE.fullmatch(str(record.get("board_card_id"))):
                errors.append("REAL_MVP_WITHOUT_BOARD_CARD_ID")
        if "status" in record and str(record.get("status", "")).upper() != STATUS_DISPATCHED:
            errors.append("NOT_A_DISPATCHED_RESULT")
    if expected_seat_type is not None and seat_type != expected_seat_type:
        errors.append("EXPECTED_SEAT_TYPE_MISMATCH")
    if require_real:
        if seat_type == SEAT_FAKE:
            errors.append("FAKE_SEAT_NOT_REAL_DISPATCH_EVIDENCE")
        if record.get("real_dispatch_evidence") is not True:
            errors.append("REAL_DISPATCH_EVIDENCE_FLAG_REQUIRED")
        if record.get("category") == "FAKE_SEAT_LOGIC_DRILL":
            errors.append("FAKE_CATEGORY_NOT_REAL_DISPATCH_EVIDENCE")
    digest = record.get("evidence_digest")
    if digest is not None:
        if digest != compute_evidence_digest(record):
            errors.append("EVIDENCE_DIGEST_MISMATCH")
    elif strict_digest:
        errors.append("EVIDENCE_DIGEST_REQUIRED")
    return {
        "ok": not errors,
        "errors": errors,
        "seat_type": seat_type,
        "evidence_kind": evidence_kind,
        "real_dispatch_evidence": bool(record.get("real_dispatch_evidence")),
    }


def assert_dispatch_evidence(record: Mapping[str, Any], **kwargs: Any) -> Mapping[str, Any]:
    verdict = validate_dispatch_evidence(record, **kwargs)
    if not verdict["ok"]:
        raise EvidenceCrossClaimError(
            "dispatch evidence rejected: " + ",".join(verdict["errors"])
        )
    return record


def is_real_dispatch_evidence(record: Mapping[str, Any]) -> bool:
    return bool(validate_dispatch_evidence(record, require_real=True)["ok"])


def require_real_dispatch_evidence(record: Mapping[str, Any]) -> Mapping[str, Any]:
    return assert_dispatch_evidence(record, require_real=True, strict_digest=True)


assert_real_dispatch_evidence = require_real_dispatch_evidence


__all__ = [
    "CLAIM_CEILING",
    "SEAT_FAKE",
    "SEAT_REAL_ISOLATED",
    "SEAT_REAL",
    "SEAT_REAL_MVP",
    "EVIDENCE_KIND_BY_SEAT",
    "STATUS_DISPATCHED",
    "STATUS_REJECTED_ALREADY_CONSUMED",
    "STATUS_REJECTED_WHITELIST",
    "STATUS_INDETERMINATE",
    "STATUS_NOT_APPLIED",
    "DispatchWhitelist",
    "DispatchBroker",
    "DispatchResult",
    "ValidatedOrder",
    "WhitelistConfigError",
    "WhitelistViolation",
    "EvidenceCrossClaimError",
    "NotAppliedError",
    "SimulatedCrash",
    "compute_idempotency_key",
    "derive_idempotency_key",
    "idempotency_key_for",
    "order_identity",
    "compute_evidence_digest",
    "evidence_matches_seat_type",
    "validate_dispatch_evidence",
    "assert_dispatch_evidence",
    "is_real_dispatch_evidence",
    "require_real_dispatch_evidence",
    "assert_real_dispatch_evidence",
]
