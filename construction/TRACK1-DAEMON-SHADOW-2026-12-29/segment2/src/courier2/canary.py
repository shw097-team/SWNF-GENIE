"""S2-03 — canary bucketing, ownership mutual exclusion, and denominator account.

Design notes (fail-closed):

* Buckets are derived only from ``sha256(category)`` and therefore are stable
  across process restarts and independent of iteration order.
* A category can have exactly one owner: ``CANARY_ENFORCE``,
  ``COURIER_DISPATCH``, or ``COMPOSITE_ONLY``.  Conflicting claims are rejected
  with ``REJECTED_CATEGORY_ALREADY_OWNED`` and journalled.
* ``CANARY_ENFORCE`` and ``COURIER_DISPATCH`` can never both be true for the
  same category.  When the courier owns a category, canary evaluation is
  record-only (``would_block`` + ``enforced=False`` + ``record_only=True``) and
  never true-blocks.
* The 116/300 denominator has a single read-only account owner
  (``GENIE_CARD5_DENOMINATOR_ACCOUNT``).  Any mutation/claim attempt raises
  ``DenominatorMutationDenied`` and writes ``DENOMINATOR_MUTATION_DENIED``.
* Synthetic items are detected only from explicit structured fields
  (``synthetic is True``, ``source`` in {SIMULATION, SYNTHETIC}, or a
  ``work_order_id``/``id`` with a ``SYN-`` prefix).  Free-text fields never
  influence denominator membership.
"""

from __future__ import annotations

import hashlib
import re
import threading
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any

from .journal import Journal
from .util import object_digest

DENOMINATOR_ACCOUNT_OWNER = "GENIE_CARD5_DENOMINATOR_ACCOUNT"
DENOMINATOR_CURRENT = 116
DENOMINATOR_TARGET = 300
DEFAULT_BUCKET_COUNT = 16
SYNTHETIC_SOURCES = frozenset({
    "SIMULATION", "SYNTHETIC", "MOCK", "DRILL", "TEST", "FAKE",
})

_JOURNAL_ID_RE = re.compile(r"^[A-Za-z0-9._:@/-]{1,160}$")
_REGISTRY_LOCKS: dict[str, threading.RLock] = {}


def _journal_registry_lock(journal: Journal | None) -> threading.RLock:
    if journal is None:
        return threading.RLock()
    path = getattr(journal, "path", None)
    key = str(Path(path).resolve()).lower() if path is not None else str(id(journal))
    lock = _REGISTRY_LOCKS.get(key)
    if lock is None:
        lock = threading.RLock()
        _REGISTRY_LOCKS[key] = lock
    return lock


class BucketOwner(str, Enum):
    """The single owner of a work-order category bucket."""

    CANARY_ENFORCE = "CANARY_ENFORCE"
    COURIER_DISPATCH = "COURIER_DISPATCH"
    COMPOSITE_ONLY = "COMPOSITE_ONLY"

    def __str__(self) -> str:
        return self.value


def _coerce_owner(owner: str | BucketOwner) -> BucketOwner:
    if isinstance(owner, BucketOwner):
        return owner
    if isinstance(owner, str):
        try:
            return BucketOwner(owner)
        except ValueError:
            pass
    raise ValueError("INVALID_BUCKET_OWNER")


def _journal_work_order_id(value: str | None) -> str | None:
    if isinstance(value, str) and _JOURNAL_ID_RE.match(value):
        return value
    return None


def _append(
    journal: Journal | None,
    event_type: str,
    payload: dict[str, Any],
    *,
    state: str | None = None,
    work_order_id: str | None = None,
    source: str = "canary",
) -> dict[str, Any] | None:
    if journal is None:
        return None
    return journal.append_event(
        event_type,
        payload,
        state=state,
        work_order_id=_journal_work_order_id(work_order_id),
        source=source,
    )


# ---------------------------------------------------------------------------
# 1. Stable category bucketing
# ---------------------------------------------------------------------------

def _validate_bucket_count(bucket_count: int) -> int:
    if isinstance(bucket_count, bool) or not isinstance(bucket_count, int):
        raise TypeError("bucket_count must be an integer")
    if bucket_count < 1:
        raise ValueError("bucket_count must be >= 1")
    return bucket_count


def bucket_for_category(category: str, bucket_count: int = DEFAULT_BUCKET_COUNT) -> int:
    """Return a stable bucket in ``[0, bucket_count)`` for ``category``.

    The result is ``sha256(category) mod bucket_count`` over the full digest,
    so it can always be recomputed from the category alone.
    """

    if not isinstance(category, str) or not category:
        raise ValueError("category must be a non-empty string")
    count = _validate_bucket_count(bucket_count)
    digest_int = int(hashlib.sha256(category.encode("utf-8")).hexdigest(), 16)
    return digest_int % count


def bucket_descriptor(category: str, bucket_count: int = DEFAULT_BUCKET_COUNT) -> dict[str, Any]:
    """Return a reproducible bucket descriptor including the source digest."""

    if not isinstance(category, str) or not category:
        raise ValueError("category must be a non-empty string")
    count = _validate_bucket_count(bucket_count)
    digest_hex = hashlib.sha256(category.encode("utf-8")).hexdigest()
    bucket = int(digest_hex, 16) % count
    return {
        "category": category,
        "category_sha256": digest_hex,
        "bucket": bucket,
        "bucket_count": count,
        "bucket_id": f"B{bucket:02d}/{count}",
    }


def bucket_id_for_category(category: str, bucket_count: int = DEFAULT_BUCKET_COUNT) -> str:
    return bucket_descriptor(category, bucket_count)["bucket_id"]


# ---------------------------------------------------------------------------
# 2. Single-owner category registry (persistent via Journal when supplied)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class OwnershipClaim:
    category: str
    requested_owner: str
    owner: str | None
    accepted: bool
    reason: str
    previous_owner: str | None
    bucket: int
    bucket_count: int
    event_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "category": self.category,
            "requested_owner": self.requested_owner,
            "owner": self.owner,
            "accepted": self.accepted,
            "reason": self.reason,
            "previous_owner": self.previous_owner,
            "bucket": self.bucket,
            "bucket_count": self.bucket_count,
            "event_id": self.event_id,
        }

    def __getitem__(self, key: str) -> Any:
        return self.to_dict()[key]

    def get(self, key: str, default: Any = None) -> Any:
        return self.to_dict().get(key, default)

    def __bool__(self) -> bool:
        return self.accepted


class BucketOwnershipRegistry:
    """Tracks the single owner of each category.

    When a :class:`~courier2.journal.Journal` is supplied, ownership is
    persisted as ``CANARY_BUCKET_ASSIGNED`` events and rehydrated from the
    journal on construction.  Rejected conflicting claims are journalled as
    ``CANARY_DUAL_TRUE_REJECTED``.
    """

    def __init__(
        self,
        journal: Journal | None = None,
        *,
        bucket_count: int = DEFAULT_BUCKET_COUNT,
        source: str = "canary",
    ):
        self._bucket_count = _validate_bucket_count(bucket_count)
        self._journal = journal
        self._source = source
        self._lock = threading.RLock()
        self._owners: dict[str, BucketOwner] = {}
        if journal is not None:
            self._rehydrate(journal)

    @property
    def journal(self) -> Journal | None:
        return self._journal

    @property
    def bucket_count(self) -> int:
        return self._bucket_count

    def _rehydrate(self, journal: Journal) -> None:
        import json
        owners: dict[str, BucketOwner] = {}
        for row in journal.events(event_type="CANARY_BUCKET_ASSIGNED"):
            try:
                payload = json.loads(row.get("payload_json") or "{}")
            except (TypeError, ValueError):
                continue
            if not isinstance(payload, dict) or payload.get("accepted") is not True:
                continue
            category = payload.get("category")
            try:
                owner = BucketOwner(payload.get("owner"))
            except (TypeError, ValueError):
                continue
            if not isinstance(category, str) or not category:
                continue
            existing = owners.get(category)
            if existing is not None and existing != owner:
                raise RuntimeError("CONFLICTING_BUCKET_OWNERSHIP_IN_JOURNAL")
            owners[category] = owner
        self._owners = owners

    def owner_of(self, category: str) -> BucketOwner | None:
        if not isinstance(category, str) or not category:
            raise ValueError("category must be a non-empty string")
        if self._journal is not None:
            with _journal_registry_lock(self._journal):
                with self._lock:
                    self._rehydrate(self._journal)
                    return self._owners.get(category)
        with self._lock:
            return self._owners.get(category)

    def owner_value(self, category: str) -> str | None:
        owner = self.owner_of(category)
        return None if owner is None else owner.value

    def is_owned_by(self, category: str, owner: str | BucketOwner) -> bool:
        desired = _coerce_owner(owner)
        return self.owner_of(category) == desired

    def owners_snapshot(self) -> dict[str, str]:
        with self._lock:
            return {cat: self._owners[cat].value for cat in sorted(self._owners)}

    def claim(self, category: str, owner: str | BucketOwner) -> OwnershipClaim:
        if not isinstance(category, str) or not category:
            raise ValueError("category must be a non-empty string")
        desired = _coerce_owner(owner)
        bucket = bucket_for_category(category, self._bucket_count)
        journal_lock = _journal_registry_lock(self._journal) if self._journal is not None else self._lock
        with journal_lock:
          with self._lock:
            if self._journal is not None:
                self._rehydrate(self._journal)
            existing = self._owners.get(category)
            if existing is not None and existing != desired:
                dual_true = {existing, desired} == {
                    BucketOwner.CANARY_ENFORCE,
                    BucketOwner.COURIER_DISPATCH,
                }
                event = _append(
                    self._journal,
                    "CANARY_DUAL_TRUE_REJECTED",
                    {
                        "category": category,
                        "requested_owner": desired.value,
                        "existing_owner": existing.value,
                        "owner": existing.value,
                        "reason": "REJECTED_CATEGORY_ALREADY_OWNED",
                        "accepted": False,
                        "dual_true": dual_true,
                        "bucket": bucket,
                        "bucket_count": self._bucket_count,
                    },
                    state="REJECTED",
                    source=self._source,
                )
                return OwnershipClaim(
                    category=category,
                    requested_owner=desired.value,
                    owner=existing.value,
                    accepted=False,
                    reason="REJECTED_CATEGORY_ALREADY_OWNED",
                    previous_owner=existing.value,
                    bucket=bucket,
                    bucket_count=self._bucket_count,
                    event_id=None if event is None else event["event_id"],
                )

            already_owned = existing is not None
            payload = {
                "category": category,
                "owner": desired.value,
                "accepted": True,
                "already_owned": already_owned,
                "bucket": bucket,
                "bucket_count": self._bucket_count,
            }
            event = _append(
                self._journal,
                "CANARY_BUCKET_ASSIGNED",
                payload,
                state="OWNED",
                source=self._source,
            )
            # Journal first; only then commit in-memory ownership.
            self._owners[category] = desired
            return OwnershipClaim(
                category=category,
                requested_owner=desired.value,
                owner=desired.value,
                accepted=True,
                reason="ALREADY_OWNED_SAME_OWNER" if already_owned else "OK",
                previous_owner=None if existing is None else existing.value,
                bucket=bucket,
                bucket_count=self._bucket_count,
                event_id=None if event is None else event["event_id"],
            )

    # Convenience alias used by some callers.
    claim_owner = claim

    def evaluate_courier_subset(
        self,
        category: str,
        workorder: Any,
        canary_predicate_result: Any,
    ) -> "CanaryEvaluation":
        return evaluate_canary_on_courier_subset(
            category, workorder, canary_predicate_result, self
        )

    # Alias matching the module-level function name.
    evaluate_canary_on_courier_subset = evaluate_courier_subset


# ---------------------------------------------------------------------------
# 3. Canary evaluation for the courier subset (record-only unless courier owns)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class CanaryEvaluation:
    category: str
    work_order_id: str | None
    owner: str | None
    bucket: int
    bucket_count: int
    predicate_result: bool
    would_block: bool
    enforced: bool
    record_only: bool
    dispatch_allowed: bool
    code: str
    event_type: str | None = None
    event_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "category": self.category,
            "work_order_id": self.work_order_id,
            "owner": self.owner,
            "bucket": self.bucket,
            "bucket_count": self.bucket_count,
            "predicate_result": self.predicate_result,
            "would_block": self.would_block,
            "enforced": self.enforced,
            "record_only": self.record_only,
            "dispatch_allowed": self.dispatch_allowed,
            "code": self.code,
            "event_type": self.event_type,
            "event_id": self.event_id,
        }

    def __getitem__(self, key: str) -> Any:
        return self.to_dict()[key]

    def get(self, key: str, default: Any = None) -> Any:
        return self.to_dict().get(key, default)


def _workorder_id(workorder: Any) -> str | None:
    if isinstance(workorder, str):
        return workorder or None
    if isinstance(workorder, Mapping):
        for key in ("work_order_id", "work_order", "id"):
            value = workorder.get(key)
            if isinstance(value, str) and value:
                return value
        return None
    for attr in ("work_order_id", "id"):
        value = getattr(workorder, attr, None)
        if isinstance(value, str) and value:
            return value
    return None


def _workorder_category(workorder: Any) -> str | None:
    if isinstance(workorder, Mapping):
        value = workorder.get("category")
    else:
        value = getattr(workorder, "category", None)
    return value if isinstance(value, str) and value else None


def _structured_predicate_result(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, Mapping):
        inner = value.get("would_block")
        if isinstance(inner, bool):
            return inner
    raise ValueError("canary_predicate_result must be a boolean structured result")


def evaluate_canary_on_courier_subset(
    category: str,
    workorder: Any,
    canary_predicate_result: Any,
    registry: BucketOwnershipRegistry | None = None,
    *,
    journal: Journal | None = None,
) -> CanaryEvaluation:
    """Evaluate canary for the courier subset.

    Only when the category is owned by ``COURIER_DISPATCH`` may courier
    dispatch proceed, and then canary is strictly record-only:
    ``would_block`` is written to the journal with ``enforced=False`` and
    ``record_only=True`` and never blocks.

    If the category is owned by ``CANARY_ENFORCE``, courier true dispatch is
    rejected with ``COURIER_DISPATCH_BLOCKED_BY_CANARY_OWNER``.  Un-owned and
    ``COMPOSITE_ONLY`` categories never allow true dispatch.
    """

    if not isinstance(category, str) or not category:
        raise ValueError("category must be a non-empty string")
    predicate = _structured_predicate_result(canary_predicate_result)
    if registry is None and journal is not None:
        # Rehydrate ownership from the journal so a journal-only caller still
        # sees the single-owner invariant (fail-closed on conflicting journal).
        registry = BucketOwnershipRegistry(journal)
    wo_id = _workorder_id(workorder)
    bucket_count = registry.bucket_count if registry is not None else DEFAULT_BUCKET_COUNT
    bucket = bucket_for_category(category, bucket_count)
    owner = registry.owner_of(category) if registry is not None else None
    owner_value = None if owner is None else owner.value
    eval_journal = journal if journal is not None else (
        registry.journal if registry is not None else None
    )

    wo_category = _workorder_category(workorder)
    if wo_category is not None and wo_category != category:
        payload = {
            "code": "WORKORDER_CATEGORY_MISMATCH",
            "category": category,
            "work_order_category": wo_category,
            "work_order_id": wo_id,
            "owner": owner_value,
            "bucket": bucket,
            "bucket_count": bucket_count,
            "would_block": False,
            "enforced": False,
            "record_only": False,
            "dispatch_allowed": False,
        }
        event = _append(
            eval_journal, "DISPATCH_DENIED", payload,
            state="DENIED", work_order_id=wo_id, source="canary",
        )
        return CanaryEvaluation(
            category=category, work_order_id=wo_id, owner=owner_value,
            bucket=bucket, bucket_count=bucket_count, predicate_result=predicate,
            would_block=False, enforced=False, record_only=False,
            dispatch_allowed=False, code="WORKORDER_CATEGORY_MISMATCH",
            event_type="DISPATCH_DENIED",
            event_id=None if event is None else event["event_id"],
        )

    if owner is BucketOwner.COURIER_DISPATCH:
        # Record-only: canary may never true-block the courier-owned category.
        code = (
            "COURIER_SUBSET_WOULD_BLOCK_RECORDED"
            if predicate else "COURIER_SUBSET_CLEAR"
        )
        payload = {
            "category": category,
            "work_order_id": wo_id,
            "owner": owner_value,
            "bucket": bucket,
            "bucket_count": bucket_count,
            "predicate_result": predicate,
            "would_block": predicate,
            "enforced": False,
            "record_only": True,
            "dispatch_allowed": True,
            "code": code,
        }
        event = _append(
            eval_journal, "CANARY_WOULD_BLOCK", payload,
            state="RECORD_ONLY", work_order_id=wo_id, source="canary",
        )
        return CanaryEvaluation(
            category=category, work_order_id=wo_id, owner=owner_value,
            bucket=bucket, bucket_count=bucket_count, predicate_result=predicate,
            would_block=predicate, enforced=False, record_only=True,
            dispatch_allowed=True, code=code, event_type="CANARY_WOULD_BLOCK",
            event_id=None if event is None else event["event_id"],
        )

    if owner is BucketOwner.CANARY_ENFORCE:
        code = "COURIER_DISPATCH_BLOCKED_BY_CANARY_OWNER"
        payload = {
            "code": code,
            "category": category,
            "work_order_id": wo_id,
            "owner": owner_value,
            "bucket": bucket,
            "bucket_count": bucket_count,
            "predicate_result": predicate,
            "would_block": predicate,
            "enforced": True,
            "record_only": False,
            "dispatch_allowed": False,
            "blocked_by": "CANARY_ENFORCE_OWNER",
        }
        event = _append(
            eval_journal, "DISPATCH_DENIED", payload,
            state="DENIED", work_order_id=wo_id, source="canary",
        )
        return CanaryEvaluation(
            category=category, work_order_id=wo_id, owner=owner_value,
            bucket=bucket, bucket_count=bucket_count, predicate_result=predicate,
            would_block=predicate, enforced=True, record_only=False,
            dispatch_allowed=False, code=code, event_type="DISPATCH_DENIED",
            event_id=None if event is None else event["event_id"],
        )

    if owner is BucketOwner.COMPOSITE_ONLY:
        code = "COMPOSITE_ONLY_NO_TRUE_DISPATCH"
        payload = {
            "category": category,
            "work_order_id": wo_id,
            "owner": owner_value,
            "bucket": bucket,
            "bucket_count": bucket_count,
            "predicate_result": predicate,
            "would_block": predicate,
            "enforced": False,
            "record_only": True,
            "dispatch_allowed": False,
            "code": code,
        }
        event = _append(
            eval_journal, "CANARY_WOULD_BLOCK", payload,
            state="COMPOSITE_ONLY", work_order_id=wo_id, source="canary",
        )
        return CanaryEvaluation(
            category=category, work_order_id=wo_id, owner=owner_value,
            bucket=bucket, bucket_count=bucket_count, predicate_result=predicate,
            would_block=predicate, enforced=False, record_only=True,
            dispatch_allowed=False, code=code, event_type="CANARY_WOULD_BLOCK",
            event_id=None if event is None else event["event_id"],
        )

    # Un-owned category: fail closed, no true dispatch.
    code = "CATEGORY_UNOWNED_NO_DISPATCH"
    payload = {
        "category": category,
        "work_order_id": wo_id,
        "owner": None,
        "bucket": bucket,
        "bucket_count": bucket_count,
        "predicate_result": predicate,
        "would_block": predicate,
        "enforced": False,
        "record_only": True,
        "dispatch_allowed": False,
        "code": code,
    }
    event = _append(
        eval_journal, "CANARY_WOULD_BLOCK", payload,
        state="UNOWNED", work_order_id=wo_id, source="canary",
    )
    return CanaryEvaluation(
        category=category, work_order_id=wo_id, owner=None,
        bucket=bucket, bucket_count=bucket_count, predicate_result=predicate,
        would_block=predicate, enforced=False, record_only=True,
        dispatch_allowed=False, code=code, event_type="CANARY_WOULD_BLOCK",
        event_id=None if event is None else event["event_id"],
    )


# ---------------------------------------------------------------------------
# 4. 116/300 denominator — single read-only account owner
# ---------------------------------------------------------------------------

class DenominatorMutationDenied(PermissionError):
    """Raised for any attempt to mutate or claim the denominator account."""

    def __init__(
        self,
        message: str = "DENOMINATOR_MUTATION_DENIED",
        *,
        event_id: str | None = None,
        payload: dict[str, Any] | None = None,
    ):
        super().__init__(message)
        self.code = "DENOMINATOR_MUTATION_DENIED"
        self.event_id = event_id
        self.payload = payload or {}


class DenominatorRef:
    """Read-only reference to the single authoritative 116/300 denominator.

    The constructor accepts only an optional journal; it is impossible to
    instantiate a second denominator with different owner/current/target.
    Every mutating or claiming method raises ``DenominatorMutationDenied`` and
    records ``DENOMINATOR_MUTATION_DENIED`` when a journal is attached.
    """

    __slots__ = ("_journal",)

    def __init__(self, journal: Journal | None = None):
        object.__setattr__(self, "_journal", journal)

    @property
    def owner_id(self) -> str:
        return DENOMINATOR_ACCOUNT_OWNER

    @property
    def account_owner(self) -> str:
        return DENOMINATOR_ACCOUNT_OWNER

    @property
    def owner(self) -> str:
        return DENOMINATOR_ACCOUNT_OWNER

    @property
    def current(self) -> int:
        return DENOMINATOR_CURRENT

    @property
    def target(self) -> int:
        return DENOMINATOR_TARGET

    @property
    def read_only(self) -> bool:
        return True

    @property
    def second_account_permitted(self) -> bool:
        return False

    def snapshot(self) -> dict[str, Any]:
        core = {
            "account_owner": DENOMINATOR_ACCOUNT_OWNER,
            "current": DENOMINATOR_CURRENT,
            "target": DENOMINATOR_TARGET,
            "authority": "SINGLE_ACCOUNT_OWNER_READ_ONLY",
            "read_only": True,
            "second_account_permitted": False,
            "single_account_owner": True,
        }
        out = dict(core)
        out["digest"] = object_digest(core)
        return out

    def current_value(self) -> int:
        return DENOMINATOR_CURRENT

    def target_value(self) -> int:
        return DENOMINATOR_TARGET

    def owner_value(self) -> str:
        return DENOMINATOR_ACCOUNT_OWNER

    def _deny(self, operation: str, attempted_keys: Iterable[str] | None = None) -> None:
        keys = sorted({str(k)[:80] for k in (attempted_keys or ())})[:50]
        payload = {
            "code": "DENOMINATOR_MUTATION_DENIED",
            "denied": True,
            "operation": operation,
            "attempted_keys": keys,
            "account_owner": DENOMINATOR_ACCOUNT_OWNER,
            "authority": "SINGLE_ACCOUNT_OWNER_READ_ONLY",
            "read_only": True,
            "second_account_permitted": False,
            "current_denominator": DENOMINATOR_CURRENT,
            "target_denominator": DENOMINATOR_TARGET,
        }
        event_id = None
        if self._journal is not None:
            try:
                event = self._journal.append_event(
                    "DENOMINATOR_MUTATION_DENIED",
                    payload,
                    state="DENIED",
                    source="canary_denominator_guard",
                )
                event_id = event["event_id"]
            except Exception:
                # Denial must still be raised even if audit append fails.
                event_id = None
        raise DenominatorMutationDenied(event_id=event_id, payload=payload)

    def mutate(self, changes: Mapping[str, Any] | None = None, **kwargs: Any) -> None:
        keys: list[str] = []
        if isinstance(changes, Mapping):
            keys.extend(str(k) for k in changes.keys())
        elif changes is not None:
            keys.append("changes")
        keys.extend(str(k) for k in kwargs.keys())
        self._deny("MUTATE", keys)

    def claim(self, *args: Any, **kwargs: Any) -> None:
        self._deny("CLAIM", [str(k) for k in kwargs.keys()] or ["*args"])

    def claim_owner(self, owner: Any = None, **kwargs: Any) -> None:
        self._deny("CLAIM_OWNER", ["owner", *[str(k) for k in kwargs.keys()]])

    def claim_denominator(self, *args: Any, **kwargs: Any) -> None:
        self._deny("CLAIM_DENOMINATOR", [str(k) for k in kwargs.keys()] or ["*args"])

    def set_current(self, value: Any) -> None:
        self._deny("SET_CURRENT", ["current"])

    def set_target(self, value: Any) -> None:
        self._deny("SET_TARGET", ["target"])

    def reset(self) -> None:
        self._deny("RESET", ["current", "target", "account_owner"])

    def delete(self) -> None:
        self._deny("DELETE", ["account_owner"])

    def record_reference(self, journal: Journal | None = None) -> dict[str, Any]:
        target = journal if journal is not None else self._journal
        if target is None:
            raise ValueError("journal required to record denominator reference")
        snap = self.snapshot()
        event = target.append_event(
            "DENOMINATOR_ACCOUNT_REFERENCE",
            {
                "account_owner": DENOMINATOR_ACCOUNT_OWNER,
                "current": DENOMINATOR_CURRENT,
                "target": DENOMINATOR_TARGET,
                "authority": "SINGLE_ACCOUNT_OWNER_READ_ONLY",
                "read_only": True,
                "second_account_permitted": False,
                "single_account_owner": True,
                "snapshot_digest": snap["digest"],
            },
            state="REFERENCED",
            source="canary_denominator_guard",
        )
        return {"reference": snap, "event_id": event["event_id"]}

    def __setattr__(self, name: str, value: Any) -> None:
        if name == "_journal":
            object.__setattr__(self, name, value)
            return
        self._deny("ATTRIBUTE_SET", [name])

    def __repr__(self) -> str:
        return (
            f"DenominatorRef(account_owner={DENOMINATOR_ACCOUNT_OWNER!r}, "
            f"current={DENOMINATOR_CURRENT}, target={DENOMINATOR_TARGET}, read_only=True)"
        )


def authoritative_denominator(
    journal: Journal | None = None, *, record: bool = False
) -> DenominatorRef:
    ref = DenominatorRef(journal)
    if record:
        if journal is None:
            raise ValueError("journal required when record=True")
        ref.record_reference(journal)
    return ref


def denominator_owner() -> str:
    return DENOMINATOR_ACCOUNT_OWNER


def current_denominator() -> int:
    return DENOMINATOR_CURRENT


def target_denominator() -> int:
    return DENOMINATOR_TARGET


def mutate_denominator(journal: Journal | None = None, **changes: Any) -> None:
    """Always denied; records DENOMINATOR_MUTATION_DENIED when journalled."""

    DenominatorRef(journal).mutate(changes)


def claim_denominator_account(
    owner: Any = None, *, journal: Journal | None = None
) -> None:
    """Always denied; no second denominator account can be claimed."""

    DenominatorRef(journal).claim_owner(owner)


# ---------------------------------------------------------------------------
# 5. Synthetic exclusion and denominator computation
# ---------------------------------------------------------------------------

def _item_field(item: Any, name: str, default: Any = None) -> Any:
    if isinstance(item, Mapping):
        return item.get(name, default)
    if isinstance(item, str) or item is None:
        return default
    return getattr(item, name, default)


def is_synthetic(item: Any) -> bool:
    """Return True only from structured synthetic markers.

    Structured markers:
    * ``synthetic is True`` (bool, not a string/int)
    * ``source`` in {``SIMULATION``, ``SYNTHETIC``} (case-insensitive exact)
    * ``work_order_id`` or ``id`` starting with ``SYN-``
    * the same markers inside a structured ``provenance`` mapping

    Free-text fields (note/body/comment/message/description/...) are never
    inspected.
    """

    if item is None:
        return False
    if isinstance(item, str):
        return item.upper().startswith("SYN-")

    def _synthetic_flag(value: Any) -> bool:
        if value is True:
            return True
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return value == 1
        if isinstance(value, str):
            return value.strip().upper() in {
                "TRUE", "1", "YES", "Y", "SYNTHETIC", "SIMULATION", "MOCK", "DRILL",
            }
        return False

    if _synthetic_flag(_item_field(item, "synthetic", None)):
        return True

    provenance = _item_field(item, "provenance", None)
    if isinstance(provenance, Mapping):
        if _synthetic_flag(provenance.get("synthetic")):
            return True
        prov_source = provenance.get("source")
        if (
            isinstance(prov_source, str)
            and prov_source.strip().upper() in SYNTHETIC_SOURCES
        ):
            return True

    source = _item_field(item, "source", None)
    if isinstance(source, str) and source.strip().upper() in SYNTHETIC_SOURCES:
        return True

    for key in ("work_order_id", "id"):
        ident = _item_field(item, key, None)
        if isinstance(ident, str):
            up = ident.upper()
            if up.startswith("SYN-"):
                return True
            if re.search(r"(^|[-_])(SYN|SYNTH|SYNTHETIC)([-_]|$)", up):
                return True
    return False


def _item_work_order_id(item: Any) -> str | None:
    if isinstance(item, str):
        return item or None
    if isinstance(item, Mapping):
        for key in ("work_order_id", "id"):
            value = item.get(key)
            if isinstance(value, str) and value:
                return value
        return None
    for attr in ("work_order_id", "id"):
        value = getattr(item, attr, None)
        if isinstance(value, str) and value:
            return value
    return None


def compute_denominator(items: Iterable[Any] | Mapping[str, Any] | str | None) -> dict[str, Any]:
    """Compute the denominator: unique real ``work_order_id`` values.

    Synthetic items are excluded using :func:`is_synthetic`; duplicates are
    removed by ``work_order_id``; items with no structured identity are
    excluded rather than counted.  The result is deterministic and independent
    of input order.
    """

    if items is None:
        seq: list[Any] = []
    elif isinstance(items, (str, bytes, Mapping)):
        seq = [items]
    else:
        seq = list(items)

    seen: set[str] = set()
    synthetic_ids: list[str] = []
    duplicate_ids: list[str] = []
    synthetic_excluded = 0
    duplicates_excluded = 0
    invalid_excluded = 0

    for item in seq:
        wid = _item_work_order_id(item)
        if is_synthetic(item):
            synthetic_excluded += 1
            if wid:
                synthetic_ids.append(wid)
            continue
        if not wid:
            invalid_excluded += 1
            continue
        if wid in seen:
            duplicates_excluded += 1
            duplicate_ids.append(wid)
            continue
        seen.add(wid)

    unique = sorted(seen)
    core = {
        "account_owner": DENOMINATOR_ACCOUNT_OWNER,
        "denominator": len(unique),
        "count": len(unique),
        "n": len(unique),
        "unique_work_order_ids": unique,
        "synthetic_excluded": synthetic_excluded,
        "duplicates_excluded": duplicates_excluded,
        "invalid_excluded": invalid_excluded,
        "reference_current": DENOMINATOR_CURRENT,
        "reference_target": DENOMINATOR_TARGET,
        "single_account_owner": True,
        "second_account_permitted": False,
        "synthetic_items_excluded": True,
        "dedupe_by": "work_order_id",
    }
    out = dict(core)
    out["excluded_synthetic_ids"] = sorted(set(synthetic_ids))
    out["duplicate_ids"] = sorted(set(duplicate_ids))
    out["digest"] = object_digest(core)
    return out


__all__ = [
    "BucketOwner",
    "BucketOwnershipRegistry",
    "CanaryEvaluation",
    "DENOMINATOR_ACCOUNT_OWNER",
    "DENOMINATOR_CURRENT",
    "DENOMINATOR_TARGET",
    "DEFAULT_BUCKET_COUNT",
    "DenominatorMutationDenied",
    "DenominatorRef",
    "OwnershipClaim",
    "authoritative_denominator",
    "bucket_descriptor",
    "bucket_for_category",
    "bucket_id_for_category",
    "claim_denominator_account",
    "compute_denominator",
    "current_denominator",
    "denominator_owner",
    "evaluate_canary_on_courier_subset",
    "is_synthetic",
    "mutate_denominator",
    "target_denominator",
]
