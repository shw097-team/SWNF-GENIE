"""S2-04 — reconciliation is authoritative, wakes are hints only.

Key invariants implemented here:

* ``Reconciler.reconcile`` derives ``missing = reference - observed`` and
  recovers a missing work order **only** when a structured requery
  (``task-list`` requery or ``dispatch-show`` lookup) proves it.
  ``wake_hint`` is advisory: its return value is discarded and it can never
  contribute to ``recovered``.
* ``RetryPolicy.should_retry`` requires a prior reconcile result.  Any
  journal evidence that the same work order / idempotency key was already
  dispatched (``DISPATCH_DECISION`` / ``DISPATCH_OUTCOME`` /
  ``DISPATCH_DISPATCHED`` / ``DISPATCH_SUBMITTED`` or consumed idempotency)
  forbids retry forever; ``INDETERMINATE_MARKED`` routes to L1.  Retry is
  allowed only when reconcile explicitly proves ``NOT_APPLIED`` with no
  in-flight work and no consumed idempotency.
* ``build_compensation`` derives a compensation spec only from structured
  fields and mechanically verifies via ``compensation_not_wider`` that it
  never widens ``scopes``, ``paths``, ``bytes``, ``items``,
  ``side_effects``, ``tools`` or ``expiry``.  Nothing is applied here:
  compensation requires Owner approval (daemon is deny-only).
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import timedelta, timezone
from typing import Any

from .journal import Journal
from .util import canonical_json, object_digest, parse_utc

_JOURNAL_ID_RE = re.compile(r"^[A-Za-z0-9._:@/-]{1,160}$")
_IDEM_RE = re.compile(r"^idem_[0-9a-f]{32,64}$")

DISPATCH_DECISION_EVENT_TYPES = frozenset({
    "DISPATCH_DECISION", "DISPATCH_OUTCOME", "DISPATCH_DISPATCHED",
})
INDETERMINATE_EVENT_TYPES = frozenset({"INDETERMINATE_MARKED"})
IN_FLIGHT_EVENT_TYPES = frozenset({"DISPATCH_SUBMITTED"})
CONSUMED_REJECT_EVENT_TYPES = frozenset({"DISPATCH_REJECTED", "DISPATCH_DENIED"})
RECOVERY_PROOF_SOURCES = frozenset({"TASK_LIST_REQUERY", "DISPATCH_SHOW_LOOKUP"})

_KNOWN_APP_STATES = frozenset({
    "NOT_APPLIED", "APPLIED", "DISPATCHED", "UNKNOWN", "UNVERIFIED",
    "INDETERMINATE", "IN_FLIGHT", "PENDING", "SUBMITTED", "COMPLETED",
    "SUCCEEDED", "FAILED", "REJECTED", "NOT_FOUND", "DONE", "RUNNING",
})
_NON_APPLIED_STATES = frozenset({
    "NOT_APPLIED", "UNKNOWN", "UNVERIFIED", "INDETERMINATE", "NOT_FOUND",
    "REJECTED", "FAILED", "PENDING", "IN_FLIGHT", "SUBMITTED", "RUNNING",
})

_ABSENT = object()


def _clip(value: Any, limit: int = 256) -> str:
    text = str(value)
    return text if len(text) <= limit else text[:limit]


def _safe_work_order_id(value: str | None) -> str | None:
    if isinstance(value, str) and _JOURNAL_ID_RE.match(value):
        return value
    return None


def _safe_idempotency_key(value: str | None) -> str | None:
    if isinstance(value, str) and _IDEM_RE.match(value):
        return value
    return None


def _digest_any(value: Any) -> str:
    try:
        return object_digest(value)
    except (TypeError, ValueError):
        return object_digest({"unserializable": _clip(repr(value), 4096)})


# ---------------------------------------------------------------------------
# Reference/observed identity normalization
# ---------------------------------------------------------------------------

def _extract_ref_id(entry: Any) -> str | None:
    if isinstance(entry, str):
        return entry or None
    if isinstance(entry, Mapping):
        for key in ("work_order_id", "work_order", "task_id", "id"):
            value = entry.get(key)
            if isinstance(value, str) and value:
                return value
        return None
    for attr in ("work_order_id", "id", "task_id"):
        value = getattr(entry, attr, None)
        if isinstance(value, str) and value:
            return value
    return None


def _normalize_ids(values: Any) -> list[str]:
    if values is None:
        return []
    if isinstance(values, (str, bytes, Mapping)):
        seq: list[Any] = [values]
    else:
        try:
            seq = list(values)
        except TypeError:
            seq = [values]
    out: list[str] = []
    for entry in seq:
        wid = _extract_ref_id(entry)
        if wid:
            out.append(wid)
    return out


# ---------------------------------------------------------------------------
# Structured requery parsing (task-list requery + dispatch-show lookup)
# ---------------------------------------------------------------------------

def _source_ok(container: Any) -> bool:
    if not isinstance(container, Mapping):
        return True
    if container.get("ok") is False:
        return False
    if container.get("error"):
        return False
    if container.get("timed_out") is True or container.get("timeout") is True:
        return False
    if container.get("attempted") is False:
        return False
    if container.get("stale") is True:
        return False
    return True


def _extract_found_ids(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value] if value else []
    if isinstance(value, Mapping):
        if not _source_ok(value):
            return []
        if value.get("found") is False:
            return []
        out: list[str] = []
        for key in (
            "found_ids", "ids", "work_order_ids", "recovered_ids",
            "tasks", "items", "results", "present_ids",
        ):
            if key in value:
                out.extend(_extract_found_ids(value[key]))
        if not out:
            wid = _extract_ref_id(value)
            if wid and (
                value.get("found") is True
                or value.get("ok") is True
                or value.get("present") is True
            ):
                out.append(wid)
        return out
    if isinstance(value, (list, tuple, set, frozenset)):
        out = []
        for entry in value:
            if isinstance(entry, str):
                if entry:
                    out.append(entry)
                continue
            if isinstance(entry, Mapping):
                if entry.get("found") is False:
                    continue
                if not _source_ok(entry):
                    continue
                wid = _extract_ref_id(entry)
                if wid:
                    out.append(wid)
                continue
            wid = _extract_ref_id(entry)
            if wid:
                out.append(wid)
        return out
    return []


def _entry_application_state(entry: Mapping[str, Any]) -> str | None:
    for key in (
        "application_state", "dispatch_state", "reconcile_outcome",
        "outcome", "status", "state",
    ):
        value = entry.get(key)
        if isinstance(value, str):
            norm = value.strip().upper()
            if norm in _KNOWN_APP_STATES:
                return norm
    return None


def _entry_found(entry: Mapping[str, Any]) -> bool:
    if not _source_ok(entry):
        return False
    if "found" in entry:
        return entry.get("found") is True
    state = _entry_application_state(entry)
    if state in _NON_APPLIED_STATES:
        return False
    if state in {"APPLIED", "DISPATCHED", "COMPLETED", "SUCCEEDED", "DONE"}:
        return True
    for key in ("work_order_id", "work_order"):
        value = entry.get(key)
        if isinstance(value, str) and value:
            return True
    return False


def _entry_target(
    entry: Mapping[str, Any], key: str | None, missing_set: set[str]
) -> str | None:
    for name in ("work_order_id", "work_order"):
        value = entry.get(name)
        if isinstance(value, str) and value:
            # An explicit, different work order id is never remapped to the
            # lookup key or lookup value.
            return value if value in missing_set else None
    value = entry.get("id")
    if isinstance(value, str) and value in missing_set:
        return value
    value = entry.get("lookup_value")
    if isinstance(value, str) and value in missing_set:
        return value
    if isinstance(key, str) and key in missing_set:
        return key
    return None


def _dispatch_entries(section: Any) -> list[tuple[str | None, Mapping[str, Any]]]:
    if isinstance(section, Mapping):
        if not _source_ok(section):
            return []
        for key in ("lookups", "results", "entries", "items", "lookup_results"):
            value = section.get(key)
            if isinstance(value, (list, tuple)):
                return [(None, e) for e in value if isinstance(e, Mapping)]
        for key in ("result", "lookup"):
            value = section.get(key)
            if isinstance(value, Mapping):
                return [(None, value)]
        single_keys = {
            "found", "work_order_id", "work_order", "dispatch_id",
            "lookup_by", "lookup_value", "application_state",
            "dispatch_state", "reconcile_outcome", "outcome", "status", "state",
        }
        if any(k in section for k in single_keys):
            nested = [
                v for k, v in section.items()
                if k not in single_keys and isinstance(v, Mapping)
            ]
            if not nested:
                return [(section.get("lookup_value"), section)]
        out: list[tuple[str | None, Mapping[str, Any]]] = []
        for key, value in section.items():
            if isinstance(value, Mapping):
                out.append((key, value))
            elif isinstance(value, bool):
                out.append((key, {"found": value, "lookup_value": key}))
            elif isinstance(value, str) and value:
                out.append((
                    key,
                    {"found": True, "work_order_id": value, "lookup_value": key},
                ))
        return out
    if isinstance(section, (list, tuple)):
        return [(None, e) for e in section if isinstance(e, Mapping)]
    return []


def _add_dispatch_proof(
    target: str,
    entry: Mapping[str, Any],
    key: str | None,
    proofs: dict[str, list[dict[str, Any]]],
    app_states: dict[str, str],
) -> None:
    found = _entry_found(entry)
    raw_state = _entry_application_state(entry)
    if found:
        evidence: dict[str, Any] = {
            "proof_source": "DISPATCH_SHOW_LOOKUP",
            "work_order_id": target,
            "found": True,
        }
        dispatch_id = entry.get("dispatch_id")
        if isinstance(dispatch_id, str) and dispatch_id:
            evidence["dispatch_id"] = _clip(dispatch_id, 160)
        lookup_by = entry.get("lookup_by")
        if isinstance(lookup_by, str) and lookup_by:
            evidence["lookup_by"] = _clip(lookup_by, 60)
        lookup_value = entry.get("lookup_value")
        if isinstance(lookup_value, str) and lookup_value:
            evidence["lookup_value"] = _clip(lookup_value, 160)
        elif isinstance(key, str) and key:
            evidence["lookup_value"] = _clip(key, 160)
        proofs.setdefault(target, []).append(evidence)
        app_states[target] = raw_state or "APPLIED"
    elif raw_state is not None:
        # Only an explicit structured state can ever become NOT_APPLIED.
        # Missing fields / absent entries never prove NOT_APPLIED.
        app_states[target] = raw_state


def _parse_dispatch_section(
    section: Any,
    missing_set: set[str],
    proofs: dict[str, list[dict[str, Any]]],
    app_states: dict[str, str],
) -> None:
    if isinstance(section, Mapping) and not _source_ok(section):
        return
    for key, entry in _dispatch_entries(section):
        if not _source_ok(entry):
            continue
        target = _entry_target(entry, key, missing_set)
        if target is None:
            continue
        _add_dispatch_proof(target, entry, key, proofs, app_states)


def _parse_task_section(
    section: Any,
    missing_set: set[str],
    proofs: dict[str, list[dict[str, Any]]],
) -> None:
    if not _source_ok(section):
        return
    ids = _extract_found_ids(section)
    if isinstance(section, Mapping) and not ids:
        for key, value in section.items():
            if value is True or (
                isinstance(value, Mapping) and value.get("found") is True
            ):
                ids.append(key)
    for wid in ids:
        if wid in missing_set:
            proofs.setdefault(wid, []).append({
                "proof_source": "TASK_LIST_REQUERY",
                "work_order_id": wid,
                "found": True,
            })


def _parse_requery_results(
    requery_results: Any, missing_set: set[str]
) -> tuple[dict[str, list[dict[str, Any]]], dict[str, str]]:
    proofs: dict[str, list[dict[str, Any]]] = {}
    app_states: dict[str, str] = {}

    def handle_task(section: Any) -> None:
        _parse_task_section(section, missing_set, proofs)

    def handle_dispatch(section: Any) -> None:
        _parse_dispatch_section(section, missing_set, proofs, app_states)

    if requery_results is None:
        return {}, {}

    if isinstance(requery_results, Mapping):
        normalized = {
            str(k).lower().replace("-", "_"): v
            for k, v in requery_results.items()
        }
        handled = False
        for key in (
            "task_list", "task_list_requery", "tasklist",
            "task_list_results", "task_requery",
        ):
            if key in normalized:
                handle_task(normalized[key])
                handled = True
        for key in (
            "dispatch_show", "dispatch_show_lookup", "dispatchshow",
            "dispatch_lookup", "dispatch_lookups", "dispatch_show_results",
            "dispatch_show_requery",
        ):
            if key in normalized:
                handle_dispatch(normalized[key])
                handled = True
        for key in ("probes", "checks", "requeries", "probe_results"):
            value = normalized.get(key)
            if isinstance(value, (list, tuple)):
                handled = True
                for probe in value:
                    if not isinstance(probe, Mapping):
                        continue
                    src = str(
                        probe.get("source") or probe.get("kind")
                        or probe.get("type") or probe.get("probe") or ""
                    ).upper()
                    if "TASK" in src:
                        handle_task(probe)
                    elif "DISPATCH" in src:
                        handle_dispatch([probe])
        if not handled:
            probe_src = str(
                requery_results.get("source")
                or requery_results.get("kind")
                or requery_results.get("type")
                or ""
            ).upper()
            if "TASK" in probe_src:
                handle_task(requery_results)
            elif "DISPATCH" in probe_src:
                handle_dispatch([requery_results])
            else:
                # Fallback: treat top-level mapping as dispatch-show results
                # keyed by work_order_id / dispatch_id.
                handle_dispatch(requery_results)
    elif isinstance(requery_results, (list, tuple)):
        for probe in requery_results:
            if not isinstance(probe, Mapping):
                continue
            src = str(
                probe.get("source") or probe.get("kind")
                or probe.get("type") or probe.get("probe") or ""
            ).upper()
            if "TASK" in src:
                handle_task(probe)
            elif "DISPATCH" in src:
                handle_dispatch([probe])
            elif any(k in probe for k in ("found", "dispatch_id", "lookup_value")):
                handle_dispatch([probe])
    return proofs, app_states


def _dedupe_proofs(
    proofs: dict[str, list[dict[str, Any]]]
) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = {}
    for wid, entries in proofs.items():
        unique: dict[str, dict[str, Any]] = {}
        for entry in entries:
            unique.setdefault(canonical_json(entry), entry)
        out[wid] = sorted(
            unique.values(),
            key=lambda e: (
                str(e.get("proof_source", "")),
                str(e.get("lookup_by", "")),
                str(e.get("lookup_value", "")),
                str(e.get("dispatch_id", "")),
            ),
        )
    return out


# ---------------------------------------------------------------------------
# Reconciler
# ---------------------------------------------------------------------------

class Reconciler:
    """Reconciliation-authoritative drop recovery.

    ``reconcile`` accepts the reference (expected) ids, the observed ids from
    ``task-list``, and structured ``requery_results`` containing:

    * ``task_list`` / ``task_list_requery`` / ``task-list``: a list of found
      ids, or ``{"ok": true, "found_ids": [...]}``.
    * ``dispatch_show`` / ``dispatch-show`` / ``dispatch_show_lookup``: a list
      of lookup entries or mapping keyed by lookup value; each entry carries
      structured fields such as ``found``, ``work_order_id``, ``dispatch_id``,
      ``lookup_by``, ``lookup_value`` and optionally ``status`` /
      ``application_state``.

    A work order not observed in ``task-list`` may be recovered only from a
    valid requery proof.  ``wake_hint`` (callable or value) is advisory only.
    """

    def __init__(self, journal: Journal | None = None, *, source: str = "reconcile"):
        self.journal = journal
        self.source = source

    @staticmethod
    def _handle_wake_hint(wake_hint: Any) -> tuple[str, bool]:
        if wake_hint is None:
            return "none", False
        if callable(wake_hint):
            invoked = False
            try:
                # A wake callback is a notification hint only.  Its return
                # value is deliberately discarded and never read as evidence.
                wake_hint()
                invoked = True
            except Exception:
                invoked = False
            return "callable", invoked
        if isinstance(wake_hint, Mapping):
            return "mapping", False
        if isinstance(wake_hint, str):
            return "string", False
        return type(wake_hint).__name__, False

    def reconcile(
        self,
        reference_ids: Iterable[Any],
        observed_ids: Iterable[Any],
        requery_results: Any,
        wake_hint: Any = None,
    ) -> dict[str, Any]:
        refs = sorted(set(_normalize_ids(reference_ids)))
        observed = sorted(set(_normalize_ids(observed_ids)))
        observed_set = set(observed)
        missing = sorted(set(refs) - observed_set)
        missing_set = set(missing)

        raw_proofs, app_states_raw = _parse_requery_results(
            requery_results, missing_set
        )
        proofs = _dedupe_proofs(raw_proofs)
        recovered = sorted(wid for wid in proofs if wid in missing_set)
        remaining = sorted(missing_set - set(recovered))
        app_states = {
            wid: app_states_raw[wid] for wid in sorted(app_states_raw)
        }
        not_applied = sorted(
            wid for wid, state in app_states.items() if state == "NOT_APPLIED"
        )

        # Parse/requery evidence is already fixed in local variables before
        # the wake hint callback is invoked, so callback side effects cannot
        # alter recovery evidence.
        wake_kind, wake_invoked = self._handle_wake_hint(wake_hint)

        core = {
            "reference_ids": refs,
            "observed_ids": observed,
            "missing": missing,
            "recovered": recovered,
            "remaining": remaining,
            "not_applied": not_applied,
            "application_states": app_states,
            "wake_used_only_as_hint": True,
            "wake_as_evidence": False,
            "authority": "RECONCILIATION_REQUERY_ONLY",
        }
        result_digest = object_digest(core)
        complete = len(remaining) == 0

        reconcile_event_id: str | None = None
        recovery_events: list[dict[str, str]] = []
        event_ids: list[str] = []
        if self.journal is not None:
            payload = {
                "reference_count": len(refs),
                "observed_count": len(observed),
                "missing_count": len(missing),
                "recovered_count": len(recovered),
                "remaining_count": len(remaining),
                "missing": missing[:400],
                "recovered": recovered[:400],
                "remaining": remaining[:400],
                "not_applied": not_applied[:400],
                "wake_used_only_as_hint": True,
                "wake_as_evidence": False,
                "wake_hint_kind": wake_kind,
                "wake_callback_invoked": wake_invoked,
                "authority": "RECONCILIATION_REQUERY_ONLY",
                "complete": complete,
                "missing_digest": object_digest(missing),
                "recovered_digest": object_digest(recovered),
                "remaining_digest": object_digest(remaining),
                "result_digest": result_digest,
            }
            event = self.journal.append_event(
                "RECONCILE_RESULT",
                payload,
                state="COMPLETE" if complete else "OPEN_MISSING",
                source=self.source,
            )
            reconcile_event_id = event["event_id"]
            event_ids.append(reconcile_event_id)

            for wid in recovered:
                evidence = proofs[wid]
                sources = sorted({
                    str(e.get("proof_source", "UNKNOWN")) for e in evidence
                })
                recovery_payload = {
                    "work_order_id": _clip(wid, 256),
                    "proof_sources": sources,
                    "proof_count": len(evidence),
                    "evidence": evidence[:20],
                    "proof_digest": object_digest(evidence),
                    "wake_used": False,
                    "authority": "REQUERY_ONLY",
                }
                rec_event = self.journal.append_event(
                    "RECOVERY_BY_REQUERY",
                    recovery_payload,
                    state="RECOVERED",
                    work_order_id=_safe_work_order_id(wid),
                    source=self.source,
                )
                recovery_events.append({
                    "work_order_id": wid,
                    "event_id": rec_event["event_id"],
                })
                event_ids.append(rec_event["event_id"])

        return {
            "reference_ids": refs,
            "observed_ids": observed,
            "missing": missing,
            "recovered": recovered,
            "remaining": remaining,
            "open_missing": remaining,
            "not_applied": not_applied,
            "application_states": app_states,
            "wake_used_only_as_hint": True,
            "wake_as_evidence": False,
            "wake_hint_kind": wake_kind,
            "wake_callback_invoked": wake_invoked,
            "complete": complete,
            "authority": "RECONCILIATION_REQUERY_ONLY",
            "result_digest": result_digest,
            "reconcile_event_id": reconcile_event_id,
            "recovery_event_ids": recovery_events,
            "event_ids": event_ids,
        }


# ---------------------------------------------------------------------------
# Retry policy — reconcile first; never re-execute dispatched work
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class RetryDecision:
    allowed: bool
    code: str
    work_order_id: str | None = None
    idempotency_key: str | None = None
    requires_l1: bool = False
    reconcile_outcome: str | None = None
    journal_event_id: str | None = None
    evidence_types: tuple[str, ...] = ()
    detail: str = ""

    @property
    def retry(self) -> bool:
        return self.allowed

    @property
    def reason(self) -> str:
        return self.code

    def to_dict(self) -> dict[str, Any]:
        return {
            "allowed": self.allowed,
            "retry": self.allowed,
            "code": self.code,
            "reason": self.code,
            "work_order_id": self.work_order_id,
            "idempotency_key": self.idempotency_key,
            "requires_l1": self.requires_l1,
            "reconcile_outcome": self.reconcile_outcome,
            "journal_event_id": self.journal_event_id,
            "evidence_types": list(self.evidence_types),
            "detail": self.detail,
        }

    def __getitem__(self, key: str) -> Any:
        return self.to_dict()[key]

    def get(self, key: str, default: Any = None) -> Any:
        return self.to_dict().get(key, default)

    def __bool__(self) -> bool:
        return self.allowed


def _extract_reconcile_outcome(
    result: Mapping[str, Any], work_order_id: str | None
) -> str | None:
    if work_order_id:
        states = result.get("application_states")
        if isinstance(states, Mapping):
            value = states.get(work_order_id)
            if isinstance(value, str) and value.strip():
                return value.strip().upper()
        not_applied = result.get("not_applied")
        if isinstance(not_applied, (list, tuple, set, frozenset)):
            if work_order_id in not_applied:
                return "NOT_APPLIED"
    if result.get("not_applied") is True:
        # Explicit structured boolean proof, never inferred from absence.
        return "NOT_APPLIED"
    for key in (
        "application_state", "dispatch_state", "reconcile_outcome",
        "reconcile_status", "outcome", "status", "state",
    ):
        value = result.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip().upper()
        if isinstance(value, Mapping):
            for inner_key in (
                "application_state", "dispatch_state", "reconcile_outcome",
                "reconcile_status", "outcome", "status", "state",
            ):
                inner = value.get(inner_key)
                if isinstance(inner, str) and inner.strip():
                    return inner.strip().upper()
    return None


def _row_matches(
    row: Mapping[str, Any],
    payload: Mapping[str, Any],
    work_order_id: str | None,
    idempotency_key: str | None,
    action_id: str | None,
) -> bool:
    if work_order_id and (
        row.get("work_order_id") == work_order_id
        or payload.get("work_order_id") == work_order_id
    ):
        return True
    if idempotency_key and (
        row.get("idempotency_key") == idempotency_key
        or payload.get("idempotency_key") == idempotency_key
    ):
        return True
    if action_id and row.get("action_id") == action_id:
        return True
    return False


class RetryPolicy:
    """Fail-closed retry gate backed by the real journal."""

    def __init__(self, journal: Journal | None = None, *, source: str = "retry_policy"):
        self.journal = journal
        self.source = source

    def should_retry(
        self,
        work_order_id: str | None = None,
        idempotency_key: str | None = None,
        reconcile_result: Mapping[str, Any] | None = None,
        *,
        reconcile_outcome: str | None = None,
        action_id: str | None = None,
        in_flight: bool = False,
        journal: Journal | None = None,
    ) -> RetryDecision:
        j = journal if journal is not None else self.journal

        result: Mapping[str, Any] | None = (
            reconcile_result if isinstance(reconcile_result, Mapping) else None
        )
        if result is not None:
            if not work_order_id:
                value = result.get("work_order_id")
                if isinstance(value, str) and value:
                    work_order_id = value
            if not idempotency_key:
                value = result.get("idempotency_key")
                if isinstance(value, str) and value:
                    idempotency_key = value

        def block(
            code: str,
            *,
            requires_l1: bool = False,
            outcome: str | None = None,
            evidence_types: Iterable[str] = (),
            detail: str = "",
        ) -> RetryDecision:
            ev_types = tuple(sorted({str(t) for t in evidence_types if t}))
            event_id: str | None = None
            if j is not None:
                payload = {
                    "code": code,
                    "work_order_id": _clip(work_order_id, 256) if work_order_id else None,
                    "idempotency_key": (
                        _clip(idempotency_key, 256) if idempotency_key else None
                    ),
                    "reconcile_outcome": outcome,
                    "requires_l1": bool(requires_l1),
                    "retry": False,
                    "journal_dispatch_evidence": list(ev_types)[:50],
                    "detail": _clip(detail, 256),
                }
                event = j.append_event(
                    "RETRY_BLOCKED",
                    payload,
                    state="BLOCKED",
                    work_order_id=_safe_work_order_id(work_order_id),
                    idempotency_key=_safe_idempotency_key(idempotency_key),
                    source=self.source,
                )
                event_id = event["event_id"]
            return RetryDecision(
                allowed=False,
                code=code,
                work_order_id=work_order_id,
                idempotency_key=idempotency_key,
                requires_l1=requires_l1,
                reconcile_outcome=outcome,
                journal_event_id=event_id,
                evidence_types=ev_types,
                detail=detail,
            )

        if j is None:
            return block(
                "NO_RETRY_JOURNAL_REQUIRED",
                detail="journal is required to prove idempotency is unconsumed",
            )
        if not work_order_id and not idempotency_key and not action_id:
            return block(
                "NO_RETRY_IDENTITY_REQUIRED",
                detail="work_order_id or idempotency_key is required",
            )

        replay = j.replay()
        if replay.get("chain_ok") is not True:
            return block(
                "NO_RETRY_JOURNAL_CHAIN_INVALID",
                detail="journal digest chain is not valid",
            )

        if result is None or len(result) == 0:
            return block(
                "NO_RETRY_RECONCILE_REQUIRED",
                detail="reconcile_result is required before any retry decision",
            )

        # Journal-backed dispatch evidence.  Scan every row and match either
        # the indexed columns or structured payload fields.
        matched: list[tuple[Mapping[str, Any], Mapping[str, Any]]] = []
        for row in j.events():
            try:
                payload = json.loads(row.get("payload_json") or "{}")
            except (TypeError, ValueError):
                payload = {}
            if not isinstance(payload, dict):
                payload = {}
            if _row_matches(row, payload, work_order_id, idempotency_key, action_id):
                matched.append((row, payload))

        indeterminate_hits: set[str] = set()
        dispatch_hits: set[str] = set()
        inflight_hits: set[str] = set()
        consumed_hits: set[str] = set()
        inflight_actions = set(replay.get("inflight") or [])
        indeterminate_actions = set(replay.get("indeterminate") or [])

        for row, payload in matched:
            event_type = str(row.get("event_type") or "")
            if (
                event_type in INDETERMINATE_EVENT_TYPES
                or row.get("state") == "INDETERMINATE"
                or str(payload.get("outcome", "")).upper() == "INDETERMINATE"
                or str(payload.get("status", "")).upper() == "INDETERMINATE"
            ):
                indeterminate_hits.add(event_type or "INDETERMINATE")
            if event_type in DISPATCH_DECISION_EVENT_TYPES:
                dispatch_hits.add(event_type)
            if event_type in CONSUMED_REJECT_EVENT_TYPES:
                consumed_hits.add(event_type)
            if event_type in IN_FLIGHT_EVENT_TYPES:
                inflight_hits.add(event_type)
            if event_type == "DECISION_PENDING":
                if row.get("action_id") and row.get("action_id") in inflight_actions:
                    inflight_hits.add(event_type)
            if row.get("action_id") and row.get("action_id") in indeterminate_actions:
                indeterminate_hits.add("INDETERMINATE_MARKED")
            if row.get("action_id") and row.get("action_id") in inflight_actions:
                if event_type != "DECISION_PENDING":
                    inflight_hits.add(event_type)

        if action_id:
            if action_id in indeterminate_actions:
                indeterminate_hits.add("INDETERMINATE_MARKED")
            if action_id in inflight_actions:
                inflight_hits.add("IN_FLIGHT_ACTION")
        if idempotency_key and idempotency_key in set(
            replay.get("consumed_idempotency_keys") or []
        ):
            consumed_hits.add("CONSUMED_IDEMPOTENCY_KEY")

        # Precedence: indeterminate -> already dispatched -> rejected/consumed
        # -> in-flight.  Any of these permanently forbids retry.
        if indeterminate_hits:
            return block(
                "L1_INDETERMINATE",
                requires_l1=True,
                evidence_types=indeterminate_hits,
                detail="indeterminate dispatch must be isolated to L1, never retried",
            )
        if dispatch_hits:
            return block(
                "NO_RETRY_ALREADY_DISPATCHED",
                evidence_types=dispatch_hits,
                detail="journal shows prior dispatch decision/outcome for this identity",
            )
        if consumed_hits:
            return block(
                "NO_RETRY_IDEMPOTENCY_CONSUMED",
                evidence_types=consumed_hits,
                detail="idempotency key or dispatch attempt already consumed",
            )
        if in_flight or inflight_hits:
            return block(
                "NO_RETRY_IN_FLIGHT",
                evidence_types=inflight_hits,
                detail="dispatch is still in-flight; reconcile again before retry",
            )

        # Identity binding between caller and reconcile result.
        res_wid = result.get("work_order_id")
        if (
            isinstance(res_wid, str) and res_wid and work_order_id
            and res_wid != work_order_id
        ):
            return block(
                "NO_RETRY_RECONCILE_IDENTITY_MISMATCH",
                detail="reconcile_result work_order_id does not match",
            )
        res_idem = result.get("idempotency_key")
        if (
            isinstance(res_idem, str) and res_idem and idempotency_key
            and res_idem != idempotency_key
        ):
            return block(
                "NO_RETRY_RECONCILE_IDENTITY_MISMATCH",
                detail="reconcile_result idempotency_key does not match",
            )

        outcome = _extract_reconcile_outcome(result, work_order_id)
        if reconcile_outcome is not None:
            if not isinstance(reconcile_outcome, str) or not reconcile_outcome.strip():
                return block(
                    "NO_RETRY_RECONCILE_NOT_CONCLUSIVE",
                    outcome=outcome,
                    detail="reconcile_outcome must be a structured string",
                )
            explicit = reconcile_outcome.strip().upper()
            if outcome is not None and outcome != explicit:
                return block(
                    "NO_RETRY_RECONCILE_NOT_CONCLUSIVE",
                    outcome=outcome,
                    detail="conflicting reconcile outcome values",
                )
            if outcome is None:
                outcome = explicit

        def result_flag(*keys: str) -> bool:
            return any(result.get(k) is True for k in keys)

        if in_flight or result_flag("in_flight", "inflight", "pending", "pending_dispatch"):
            return block(
                "NO_RETRY_IN_FLIGHT",
                outcome=outcome,
                detail="reconcile result reports in-flight work",
            )
        if result_flag("indeterminate"):
            return block(
                "L1_INDETERMINATE",
                requires_l1=True,
                outcome=outcome,
                detail="reconcile result reports indeterminate state",
            )
        if result_flag("already_dispatched", "dispatched", "applied"):
            return block(
                "NO_RETRY_ALREADY_DISPATCHED",
                outcome=outcome,
                detail="reconcile result reports already applied/dispatched",
            )
        if result_flag("found", "present"):
            return block(
                "NO_RETRY_ALREADY_DISPATCHED",
                outcome=outcome,
                detail="reconcile result reports the work order present/found",
            )
        if result_flag("idempotency_consumed", "idempotency_key_consumed"):
            return block(
                "NO_RETRY_IDEMPOTENCY_CONSUMED",
                outcome=outcome,
                detail="reconcile result reports consumed idempotency",
            )
        if result_flag("unknown"):
            return block(
                "NO_RETRY_UNKNOWN_STATE",
                outcome=outcome,
                detail="reconcile result reports unknown state",
            )
        if result_flag("timed_out", "timeout"):
            return block(
                "NO_RETRY_RECONCILE_NOT_CONCLUSIVE",
                outcome=outcome,
                detail="reconcile result timed out",
            )
        if result_flag("stale", "evidence_stale"):
            return block(
                "NO_RETRY_RECONCILE_STALE",
                outcome=outcome,
                detail="reconcile evidence is stale",
            )
        if (
            result.get("reconciled") is False
            or result.get("ok") is False
            or result.get("chain_ok") is False
        ):
            return block(
                "NO_RETRY_RECONCILE_NOT_CONCLUSIVE",
                outcome=outcome,
                detail="reconcile result is not valid/conclusive",
            )

        if outcome is None:
            return block(
                "NO_RETRY_RECONCILE_NOT_CONCLUSIVE",
                detail="reconcile result has no structured NOT_APPLIED outcome",
            )
        if outcome == "NOT_APPLIED":
            return RetryDecision(
                allowed=True,
                code="RETRY_ALLOWED_NOT_APPLIED",
                work_order_id=work_order_id,
                idempotency_key=idempotency_key,
                requires_l1=False,
                reconcile_outcome=outcome,
                journal_event_id=None,
                evidence_types=(),
                detail="reconcile explicitly proved NOT_APPLIED; idempotency unconsumed",
            )
        if outcome.startswith("INDETERMINATE"):
            return block(
                "L1_INDETERMINATE",
                requires_l1=True,
                outcome=outcome,
                detail="indeterminate outcome is never retried; route to L1",
            )
        if outcome in {
            "UNKNOWN", "UNVERIFIED", "NOT_CONCLUSIVE", "NO_RESULT",
            "MISSING", "NOT_FOUND",
        }:
            return block(
                "NO_RETRY_UNKNOWN_STATE",
                outcome=outcome,
                detail="unknown/unverified reconcile outcome is never retried",
            )
        if outcome in {"IN_FLIGHT", "PENDING", "SUBMITTED", "RUNNING"}:
            return block(
                "NO_RETRY_IN_FLIGHT",
                outcome=outcome,
                detail="reconcile outcome is in-flight",
            )
        if outcome in {"APPLIED", "DISPATCHED", "COMPLETED", "SUCCEEDED", "DONE", "FAILED", "REJECTED"}:
            return block(
                "NO_RETRY_ALREADY_DISPATCHED",
                outcome=outcome,
                detail="reconcile outcome indicates prior dispatch attempt",
            )
        return block(
            "NO_RETRY_RECONCILE_NOT_CONCLUSIVE",
            outcome=outcome,
            detail="reconcile outcome is not NOT_APPLIED",
        )

    # Common alias.
    retry_allowed = should_retry


# ---------------------------------------------------------------------------
# Bounded compensation (structured fields only; mechanical not-wider check)
# ---------------------------------------------------------------------------

COMPENSATION_DIMENSIONS = (
    "scopes", "paths", "bytes", "items", "side_effects", "tools", "expiry",
)
_LIST_DIMENSIONS = frozenset({"scopes", "paths", "side_effects", "tools"})
_DIM_ALIASES: dict[str, tuple[str, ...]] = {
    "scopes": ("allowed_scopes",),
    "paths": ("allowed_paths",),
    "bytes": ("max_bytes",),
    "items": ("max_items",),
    "side_effects": ("allowed_side_effects", "side_effects_allowed"),
    "tools": ("allowed_tools",),
    "expiry": ("expires_at", "expiry_utc"),
}


class _FieldInvalid(Exception):
    def __init__(self, dim: str, reason: str):
        super().__init__(reason)
        self.dim = dim
        self.reason = reason


def _pick_key(spec: Mapping[str, Any], dim: str) -> str:
    if dim in spec:
        return dim
    for alias in _DIM_ALIASES.get(dim, ()):
        if alias in spec:
            return alias
    return dim


class _ComparisonResult(dict):
    """Dict comparison result whose truth value is ``ok``."""

    def __bool__(self) -> bool:
        return bool(self.get("ok"))


class _CompensationResult(dict):
    """Dict compensation plan whose truth value is ``accepted``."""

    def __bool__(self) -> bool:
        return bool(self.get("accepted"))


def _structured_sequence(value: Any) -> list[str] | None:
    if isinstance(value, (str, bytes, Mapping)):
        return None
    if not isinstance(value, (list, tuple, set, frozenset)):
        return None
    out: list[str] = []
    for entry in value:
        if not isinstance(entry, str) or not entry:
            return None
        out.append(entry)
    return out


def _expiry_parsed(value: Any) -> tuple[float, str] | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value), "number"
    if isinstance(value, str):
        dt = parse_utc(value)
        if dt is None:
            return None
        return dt.timestamp(), "timestamp"
    return None


def _dim_empty(dim: str, value: Any) -> bool:
    if dim in _LIST_DIMENSIONS:
        seq = _structured_sequence(value)
        return seq is not None and len(seq) == 0
    if dim == "bytes":
        return (
            not isinstance(value, bool)
            and isinstance(value, int)
            and value == 0
        )
    if dim == "items":
        if isinstance(value, bool):
            return False
        if isinstance(value, int):
            return value == 0
        seq = _structured_sequence(value)
        return seq is not None and len(seq) == 0
    if dim == "expiry":
        return value is None
    return False


def _compare_dimension(
    dim: str,
    original: Mapping[str, Any],
    compensation: Mapping[str, Any],
) -> tuple[bool, str]:
    orig_key = _pick_key(original, dim)
    comp_key = _pick_key(compensation, dim)
    orig_present = orig_key in original
    comp_present = comp_key in compensation
    if not comp_present:
        return True, "OMITTED"
    comp_value = compensation[comp_key]
    if not orig_present:
        if _dim_empty(dim, comp_value):
            return True, "EMPTY"
        return False, f"WIDENS_{dim.upper()}"
    orig_value = original[orig_key]

    if dim in _LIST_DIMENSIONS:
        orig_list = _structured_sequence(orig_value)
        comp_list = _structured_sequence(comp_value)
        if orig_list is None:
            return False, "ORIGINAL_INVALID"
        if comp_list is None:
            return False, "INVALID_TYPE"
        if set(comp_list) <= set(orig_list):
            return True, "OK"
        return False, f"WIDENS_{dim.upper()}"

    if dim == "bytes":
        if isinstance(orig_value, bool) or not isinstance(orig_value, int) or orig_value < 0:
            return False, "ORIGINAL_INVALID"
        if isinstance(comp_value, bool) or not isinstance(comp_value, int) or comp_value < 0:
            return False, "INVALID_TYPE"
        if comp_value <= orig_value:
            return True, "OK"
        return False, "WIDENS_BYTES"

    if dim == "items":
        if isinstance(orig_value, bool):
            return False, "ORIGINAL_INVALID"
        if isinstance(orig_value, int):
            if orig_value < 0:
                return False, "ORIGINAL_INVALID"
            if isinstance(comp_value, bool):
                return False, "INVALID_TYPE"
            if isinstance(comp_value, int):
                if comp_value < 0:
                    return False, "INVALID_TYPE"
                if comp_value <= orig_value:
                    return True, "OK"
                return False, "WIDENS_ITEMS"
            comp_list = _structured_sequence(comp_value)
            if comp_list is None:
                return False, "INVALID_TYPE"
            if len(set(comp_list)) <= orig_value:
                return True, "OK"
            return False, "WIDENS_ITEMS"
        orig_list = _structured_sequence(orig_value)
        if orig_list is None:
            return False, "ORIGINAL_INVALID"
        if isinstance(comp_value, int) and not isinstance(comp_value, bool):
            if comp_value == 0:
                return True, "OK"
            return False, "WIDENS_ITEMS"
        comp_list = _structured_sequence(comp_value)
        if comp_list is None:
            return False, "INVALID_TYPE"
        if set(comp_list) <= set(orig_list):
            return True, "OK"
        return False, "WIDENS_ITEMS"

    if dim == "expiry":
        orig_parsed = _expiry_parsed(orig_value)
        comp_parsed = _expiry_parsed(comp_value)
        if orig_parsed is None:
            return False, "ORIGINAL_INVALID"
        if comp_parsed is None:
            return False, "INVALID_TYPE"
        if orig_parsed[1] != comp_parsed[1]:
            return False, "EXPIRY_TYPE_MISMATCH"
        if comp_parsed[0] <= orig_parsed[0]:
            return True, "OK"
        return False, "WIDENS_EXPIRY"

    return False, "UNSUPPORTED_DIMENSION"


def compensation_not_wider(
    original_spec: Mapping[str, Any],
    compensation_spec: Mapping[str, Any],
) -> dict[str, Any]:
    """Mechanical comparator: compensation must never widen the original.

    Checks all seven dimensions (scopes, paths, bytes, items, side_effects,
    tools, expiry) using structured values only.  Fail-closed on wrong types,
    missing original fields combined with non-empty compensation, or a later
    expiry.
    """

    if not isinstance(original_spec, Mapping) or not isinstance(compensation_spec, Mapping):
        return _ComparisonResult({
            "ok": False,
            "not_wider": False,
            "code": "COMPENSATION_INPUT_INVALID",
            "violations": ["INPUT_NOT_MAPPING"],
            "dims": {},
            "original_spec_digest": _digest_any(original_spec),
            "compensation_spec_digest": _digest_any(compensation_spec),
            "structured_fields_only": True,
        })

    dims: dict[str, dict[str, Any]] = {}
    violations: list[str] = []
    for dim in COMPENSATION_DIMENSIONS:
        ok, status = _compare_dimension(dim, original_spec, compensation_spec)
        dims[dim] = {
            "ok": ok,
            "status": status,
            "original_key": _pick_key(original_spec, dim),
            "compensation_key": _pick_key(compensation_spec, dim),
        }
        if not ok:
            violations.append(dim)
    all_ok = len(violations) == 0
    return _ComparisonResult({
        "ok": all_ok,
        "not_wider": all_ok,
        "code": "COMPENSATION_NOT_WIDER" if all_ok else "COMPENSATION_WIDER_THAN_ORIGINAL",
        "violations": violations,
        "dims": dims,
        "original_spec_digest": _digest_any(original_spec),
        "compensation_spec_digest": _digest_any(compensation_spec),
        "structured_fields_only": True,
    })


def _find_field(observed: Mapping[str, Any], keys: Iterable[str]) -> Any:
    for key in keys:
        if key in observed:
            return observed[key]
    return _ABSENT


def _obs_list(observed: Mapping[str, Any], keys: Iterable[str], dim: str) -> Any:
    value = _find_field(observed, keys)
    if value is _ABSENT:
        return _ABSENT
    seq = _structured_sequence(value)
    if seq is None:
        raise _FieldInvalid(dim, "INVALID_STRUCTURED_LIST")
    return sorted(set(seq))


def _obs_int(observed: Mapping[str, Any], keys: Iterable[str], dim: str) -> Any:
    value = _find_field(observed, keys)
    if value is _ABSENT:
        return _ABSENT
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise _FieldInvalid(dim, "INVALID_STRUCTURED_INT")
    return value


def _coerce_observed_items(value: Any, orig_items_value: Any) -> Any:
    if orig_items_value is not _ABSENT:
        if isinstance(orig_items_value, bool):
            raise _FieldInvalid("items", "ORIGINAL_INVALID")
        if isinstance(orig_items_value, int):
            if orig_items_value < 0:
                raise _FieldInvalid("items", "ORIGINAL_INVALID")
            if isinstance(value, bool):
                raise _FieldInvalid("items", "INVALID_TYPE")
            if isinstance(value, int):
                if value < 0:
                    raise _FieldInvalid("items", "INVALID_TYPE")
                return value
            seq = _structured_sequence(value)
            if seq is None:
                raise _FieldInvalid("items", "INVALID_TYPE")
            return len(set(seq))
        orig_seq = _structured_sequence(orig_items_value)
        if orig_seq is None:
            raise _FieldInvalid("items", "ORIGINAL_INVALID")
        if isinstance(value, int) and not isinstance(value, bool):
            if value == 0:
                return []
            raise _FieldInvalid("items", "COUNT_WITHOUT_MEMBERS")
        seq = _structured_sequence(value)
        if seq is None:
            raise _FieldInvalid("items", "INVALID_TYPE")
        return sorted(set(seq))

    if isinstance(value, bool):
        raise _FieldInvalid("items", "INVALID_TYPE")
    if isinstance(value, int):
        if value < 0:
            raise _FieldInvalid("items", "INVALID_TYPE")
        return value
    seq = _structured_sequence(value)
    if seq is None:
        raise _FieldInvalid("items", "INVALID_TYPE")
    return sorted(set(seq))


def _obs_expiry(observed: Mapping[str, Any], orig_expiry_value: Any) -> Any:
    for key in ("compensation_expiry", "expiry"):
        if key in observed:
            value = observed[key]
            if _expiry_parsed(value) is None:
                raise _FieldInvalid("expiry", "INVALID_EXPIRY")
            return value
    if "compensation_ttl_seconds" in observed:
        ttl = observed["compensation_ttl_seconds"]
        if (
            isinstance(ttl, bool)
            or not isinstance(ttl, (int, float))
            or ttl < 0
        ):
            raise _FieldInvalid("expiry", "INVALID_TTL")
        observed_at = observed.get("observed_at")
        if not isinstance(observed_at, str):
            raise _FieldInvalid("expiry", "TTL_REQUIRES_OBSERVED_AT")
        dt = parse_utc(observed_at)
        if dt is None:
            raise _FieldInvalid("expiry", "INVALID_OBSERVED_AT")
        candidate_dt = dt + timedelta(seconds=float(ttl))
        kind = None
        if orig_expiry_value is not _ABSENT:
            parsed = _expiry_parsed(orig_expiry_value)
            if parsed is not None:
                kind = parsed[1]
        if kind == "number":
            return candidate_dt.timestamp()
        return (
            candidate_dt.astimezone(timezone.utc)
            .isoformat(timespec="milliseconds")
            .replace("+00:00", "Z")
        )
    return _ABSENT


def _compensation_result(
    *,
    accepted: bool,
    code: str,
    original_spec: Any,
    observed_failure: Any,
    compensation: dict[str, Any] | None,
    comparison: dict[str, Any] | None,
    violations: list[str],
    detail: str = "",
    journal: Journal | None = None,
    source: str = "reconcile_compensation",
    work_order_id: str | None = None,
) -> dict[str, Any]:
    orig_digest = _digest_any(original_spec)
    obs_digest = _digest_any(observed_failure)
    comp_digest = _digest_any(compensation) if compensation is not None else None
    event_id: str | None = None
    if journal is not None:
        event = journal.append_event(
            "COMPENSATION_DECISION",
            {
                "accepted": accepted,
                "code": code,
                "original_spec_digest": orig_digest,
                "observed_failure_digest": obs_digest,
                "compensation_spec_digest": comp_digest,
                "violations": violations[:50],
                "applied": False,
                "requires_approval": True,
                "structured_fields_only": True,
            },
            state="ACCEPTED" if accepted else "REJECTED",
            work_order_id=_safe_work_order_id(work_order_id),
            source=source,
        )
        event_id = event["event_id"]

    return _CompensationResult({
        "ok": accepted,
        "accepted": accepted,
        "bounded": accepted,
        "not_wider": accepted,
        "code": code,
        "compensation": compensation if accepted else None,
        "spec": compensation if accepted else None,
        "compensation_spec": compensation if accepted else None,
        "original_spec_digest": orig_digest,
        "observed_failure_digest": obs_digest,
        "compensation_spec_digest": comp_digest,
        "comparison": comparison,
        "violations": violations,
        "requires_approval": True,
        "approval_required_before_apply": True,
        "approval_owner": "OWNER",
        "approval_mode": "OWNER_ONLY_DAEMON_DENY_ONLY",
        "applied": False,
        "structured_fields_only": True,
        "free_text_ignored": True,
        "detail": detail,
        "journal_event_id": event_id,
    })


def build_compensation(
    original_spec: Mapping[str, Any],
    observed_failure: Mapping[str, Any] | None,
    *,
    journal: Journal | None = None,
    source: str = "reconcile_compensation",
) -> dict[str, Any]:
    """Build a bounded compensation spec from structured fields only.

    Free-text fields in ``observed_failure`` (note/body/comment/message/...)
    are never inspected.  The candidate compensation targets only observed
    structured effects and is mechanically checked with
    :func:`compensation_not_wider`.  If any dimension would widen the
    original spec, the build is rejected (no compensation spec is returned).
    Nothing is applied; Owner approval is always required.
    """

    if not isinstance(original_spec, Mapping):
        return _compensation_result(
            accepted=False,
            code="COMPENSATION_INPUT_INVALID",
            original_spec=original_spec,
            observed_failure=observed_failure,
            compensation=None,
            comparison=None,
            violations=["INPUT"],
            detail="original_spec must be a structured mapping",
            journal=journal,
            source=source,
        )
    if observed_failure is None:
        observed: Mapping[str, Any] = {}
    elif isinstance(observed_failure, Mapping):
        observed = observed_failure
    else:
        return _compensation_result(
            accepted=False,
            code="COMPENSATION_INPUT_INVALID",
            original_spec=original_spec,
            observed_failure=observed_failure,
            compensation=None,
            comparison=None,
            violations=["INPUT"],
            detail="observed_failure must be a structured mapping",
            journal=journal,
            source=source,
        )

    work_order_id = original_spec.get("work_order_id")
    if not isinstance(work_order_id, str):
        work_order_id = None

    try:
        candidate: dict[str, Any] = {}
        for identity_key in ("work_order_id", "dispatch_id"):
            value = original_spec.get(identity_key)
            if isinstance(value, str) and value:
                candidate[identity_key] = value

        # scopes
        obs_scopes = _obs_list(
            observed, ("affected_scopes", "scopes"), "scopes"
        )
        orig_key = _pick_key(original_spec, "scopes")
        if obs_scopes is not _ABSENT:
            candidate[orig_key if orig_key in original_spec else "scopes"] = obs_scopes
        elif orig_key in original_spec:
            seq = _structured_sequence(original_spec[orig_key])
            if seq is None:
                raise _FieldInvalid("scopes", "ORIGINAL_INVALID")
            candidate[orig_key] = sorted(set(seq))

        # paths
        obs_paths = _obs_list(
            observed, ("affected_paths", "paths"), "paths"
        )
        orig_key = _pick_key(original_spec, "paths")
        if obs_paths is not _ABSENT:
            candidate[orig_key if orig_key in original_spec else "paths"] = obs_paths
        elif orig_key in original_spec:
            seq = _structured_sequence(original_spec[orig_key])
            if seq is None:
                raise _FieldInvalid("paths", "ORIGINAL_INVALID")
            candidate[orig_key] = sorted(set(seq))

        # bytes
        obs_bytes = _obs_int(
            observed, ("bytes_written", "bytes_affected", "bytes"), "bytes"
        )
        orig_key = _pick_key(original_spec, "bytes")
        if obs_bytes is not _ABSENT:
            candidate[orig_key if orig_key in original_spec else "bytes"] = obs_bytes
        elif orig_key in original_spec:
            value = original_spec[orig_key]
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise _FieldInvalid("bytes", "ORIGINAL_INVALID")
            candidate[orig_key] = value

        # items
        orig_items_key = _pick_key(original_spec, "items")
        orig_items_present = orig_items_key in original_spec
        orig_items_value = (
            original_spec[orig_items_key] if orig_items_present else _ABSENT
        )
        obs_items = _find_field(
            observed, ("items_touched", "affected_items", "items")
        )
        out_items_key = orig_items_key if orig_items_present else "items"
        if obs_items is not _ABSENT:
            candidate[out_items_key] = _coerce_observed_items(
                obs_items, orig_items_value
            )
        elif orig_items_present:
            if isinstance(orig_items_value, bool):
                raise _FieldInvalid("items", "ORIGINAL_INVALID")
            if isinstance(orig_items_value, int):
                if orig_items_value < 0:
                    raise _FieldInvalid("items", "ORIGINAL_INVALID")
                candidate[orig_items_key] = orig_items_value
            else:
                seq = _structured_sequence(orig_items_value)
                if seq is None:
                    raise _FieldInvalid("items", "ORIGINAL_INVALID")
                candidate[orig_items_key] = sorted(set(seq))

        # side_effects
        obs_side_effects = _obs_list(
            observed,
            ("side_effects_observed", "observed_side_effects", "side_effects"),
            "side_effects",
        )
        orig_key = _pick_key(original_spec, "side_effects")
        if obs_side_effects is not _ABSENT:
            candidate[
                orig_key if orig_key in original_spec else "side_effects"
            ] = obs_side_effects
        elif orig_key in original_spec:
            seq = _structured_sequence(original_spec[orig_key])
            if seq is None:
                raise _FieldInvalid("side_effects", "ORIGINAL_INVALID")
            candidate[orig_key] = sorted(set(seq))

        # tools
        obs_tools = _obs_list(
            observed, ("tools_used", "observed_tools", "tools"), "tools"
        )
        orig_key = _pick_key(original_spec, "tools")
        if obs_tools is not _ABSENT:
            candidate[orig_key if orig_key in original_spec else "tools"] = obs_tools
        elif orig_key in original_spec:
            seq = _structured_sequence(original_spec[orig_key])
            if seq is None:
                raise _FieldInvalid("tools", "ORIGINAL_INVALID")
            candidate[orig_key] = sorted(set(seq))

        # expiry
        orig_exp_key = _pick_key(original_spec, "expiry")
        orig_exp_present = orig_exp_key in original_spec
        orig_exp_value = (
            original_spec[orig_exp_key] if orig_exp_present else _ABSENT
        )
        obs_expiry = _obs_expiry(observed, orig_exp_value)
        if obs_expiry is not _ABSENT:
            candidate[
                orig_exp_key if orig_exp_present else "expiry"
            ] = obs_expiry
        elif orig_exp_present:
            if _expiry_parsed(orig_exp_value) is None:
                raise _FieldInvalid("expiry", "ORIGINAL_INVALID")
            candidate[orig_exp_key] = orig_exp_value
    except _FieldInvalid as exc:
        return _compensation_result(
            accepted=False,
            code="COMPENSATION_FIELD_INVALID",
            original_spec=original_spec,
            observed_failure=observed,
            compensation=None,
            comparison=None,
            violations=[exc.dim],
            detail=exc.reason,
            journal=journal,
            source=source,
            work_order_id=work_order_id,
        )

    comparison = compensation_not_wider(original_spec, candidate)
    if not comparison["ok"]:
        return _compensation_result(
            accepted=False,
            code="COMPENSATION_WIDER_THAN_ORIGINAL_REJECTED",
            original_spec=original_spec,
            observed_failure=observed,
            compensation=None,
            comparison=comparison,
            violations=list(comparison["violations"]),
            detail="compensation spec would widen original spec",
            journal=journal,
            source=source,
            work_order_id=work_order_id,
        )

    return _compensation_result(
        accepted=True,
        code="COMPENSATION_BOUNDED",
        original_spec=original_spec,
        observed_failure=observed,
        compensation=candidate,
        comparison=comparison,
        violations=[],
        detail="compensation is mechanically bounded by original spec",
        journal=journal,
        source=source,
        work_order_id=work_order_id,
    )


def compensation_apply_gate(
    original_spec: Mapping[str, Any],
    compensation_spec: Mapping[str, Any],
    *,
    approval_decision: Mapping[str, Any] | None = None,
    journal: Any | None = None,
    work_order_id: str | None = None,
) -> dict[str, Any]:
    """Pre-apply gate: comparator must pass AND a durable Owner approval event exists.

    A caller-supplied ``approval_decision`` mapping is NEVER authority and is
    deliberately ignored. Only a hash-chained journal event
    ``OWNER_COMPENSATION_APPROVAL`` with source OWNER/L1, decision APPROVED,
    approver_type OWNER, matching compensation digest and original spec hash can
    authorize application. The daemon itself is deny-only and never writes such
    an event.
    """

    comparison = compensation_not_wider(original_spec, compensation_spec)
    approval_ok = False
    approval_reason = "APPROVAL_REQUIRED_OWNER_ONLY"
    del approval_decision  # Caller assertion is not authority.
    if journal is not None:
        try:
            replay = journal.replay()
            chain_ok = bool(replay.get("chain_ok"))
            rows = journal.events(event_type="OWNER_COMPENSATION_APPROVAL")
        except Exception:
            chain_ok = False
            rows = []
        if chain_ok:
            try:
                comp_digest = object_digest(compensation_spec)
            except Exception:
                comp_digest = None
            orig_hash = original_spec.get("spec_hash") if isinstance(original_spec, Mapping) else None
            for row in rows:
                try:
                    payload = json.loads(row.get("payload_json") or "{}")
                except Exception:
                    payload = {}
                source = str(row.get("source") or "").strip().lower()
                if source not in {"owner", "l1", "owner_verified", "l1_verified"}:
                    continue
                if payload.get("decision") != "APPROVED":
                    continue
                if payload.get("approver_type") != "OWNER":
                    continue
                if comp_digest is None or payload.get("compensation_digest") != comp_digest:
                    continue
                if orig_hash and payload.get("original_spec_hash") not in {None, orig_hash}:
                    continue
                if work_order_id and row.get("work_order_id") not in {None, work_order_id}:
                    continue
                approval_ok = True
                approval_reason = "OK"
                break
    if not comparison["ok"]:
        code = "COMPENSATION_WIDER_THAN_ORIGINAL_REJECTED"
    elif not approval_ok:
        code = "APPROVAL_REQUIRED_OWNER_ONLY"
    else:
        code = "COMPENSATION_APPLY_AUTHORIZED"
    allowed = comparison["ok"] and approval_ok
    return {
        "ok": allowed,
        "allowed_to_apply": allowed,
        "applied": False,
        "code": code,
        "requires_owner_approval": True,
        "owner_approval_verified_from_journal": bool(approval_ok),
        "owner_approval_reason": approval_reason,
        "caller_approval_mapping_ignored": True,
        "comparison": comparison,
    }


__all__ = [
    "COMPENSATION_DIMENSIONS",
    "DISPATCH_DECISION_EVENT_TYPES",
    "RECOVERY_PROOF_SOURCES",
    "Reconciler",
    "RetryDecision",
    "RetryPolicy",
    "build_compensation",
    "compensation_apply_gate",
    "compensation_not_wider",
]
