# -*- coding: utf-8 -*-
"""SPFR read-only BoardView (AMBP v1.0 §9, AC-15, F26/F27). TEST_ENV_ONLY.

The view is a derived-only, read-only projection of the append-only event log. There is
no write path here: no manual-done, no percent/progress/ETA, no set-accepted. Owner
actions are limited to governance decisions only. A projection handed in by a caller is
only trusted when its digest matches a fresh rebuild from the events, so a stale or
tampered projection can never change what the view shows.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

from . import projection as projection_mod
from .contracts.common import CLAIM_CEILING, refuse

VIEW_VERSION = "board-view/1"

GROUP_LABELS = tuple(projection_mod.GROUP_LABELS)

# Any of these keys anywhere in a view (or nested inside it) is a contract violation:
# the board kernel must never present linear progress/completion shortcuts.
FORBIDDEN_VIEW_KEYS = frozenset({
    "percent", "percentage", "progress_percent", "progress", "eta",
    "manual_done", "set_done", "accepted_by_human",
})

# Owner actions are limited to accepting/rejecting drafts, gates and revisions and
# stopping the board. Anything resembling direct completion/acceptance is forbidden.
OWNER_ACTIONS = (
    "accept_or_reject_board_draft",
    "accept_or_reject_gate_fresh",
    "stop_board",
    "accept_or_reject_revision",
)

FORBIDDEN_OWNER_ACTIONS = frozenset({
    "mark_done", "set_done", "set_accepted", "mark_accepted", "set_percent",
    "set_percentage", "manual_complete", "manual_done", "force_accept",
    "accept_card", "mark_complete", "set_progress", "progress_update",
})

FORBIDDEN_API_METHODS = ("set_done", "mark_accepted", "set_percent", "manual_complete")

FORBIDDEN_API_CODE = "VIEW_READ_ONLY_FORBIDDEN"


def _find_forbidden_keys(obj: Any, path: str = "$") -> list[str]:
    hits: list[str] = []
    if isinstance(obj, dict):
        for key, value in obj.items():
            child = f"{path}.{key}"
            if str(key).strip().lower() in FORBIDDEN_VIEW_KEYS:
                hits.append(child)
            hits.extend(_find_forbidden_keys(value, child))
    elif isinstance(obj, (list, tuple)):
        for index, value in enumerate(obj):
            hits.extend(_find_forbidden_keys(value, f"{path}[{index}]"))
    return hits


def validate_view_contract(view: Any) -> list[str]:
    """Return a list of SPFR view contract violations (empty list == valid).

    Checks (recursively, nested structures included):
      * forbidden linear-progress/completion keys (percent/percentage/progress_percent/
        progress/eta/manual_done/set_done/accepted_by_human);
      * owner actions outside the limited governance allow-list, including forbidden
        shortcuts such as mark_done / set_accepted;
      * claim ceiling must stay TEST_ENV_ONLY.
    """
    violations: list[str] = []
    if not isinstance(view, dict):
        return ["VIEW_MUST_BE_OBJECT"]
    for path in _find_forbidden_keys(view):
        key = path.rsplit(".", 1)[-1].lower()
        violations.append(f"FORBIDDEN_VIEW_FIELD:{key}:{path}")
    actions = view.get("owner_actions")
    if actions is not None:
        if not isinstance(actions, list):
            violations.append("OWNER_ACTIONS_MUST_BE_LIST")
        else:
            for index, action in enumerate(actions):
                name = action.get("action") if isinstance(action, dict) else action
                token = str(name).strip().lower() if isinstance(name, str) else ""
                if token in FORBIDDEN_OWNER_ACTIONS:
                    violations.append(f"FORBIDDEN_OWNER_ACTION:{name}:$.owner_actions[{index}]")
                elif name not in OWNER_ACTIONS:
                    violations.append(f"OWNER_ACTION_NOT_ALLOWED:{name}:$.owner_actions[{index}]")
    if "claim_ceiling" in view and view.get("claim_ceiling") != CLAIM_CEILING:
        violations.append("CLAIM_CEILING_MUST_BE_TEST_ENV_ONLY")
    return violations


def _coerce_events(events: Any, board_id: str | None = None) -> list[dict]:
    """Snapshot events from a list, an EventStore-like object, or a JSONL path."""
    if events is None:
        return []
    if isinstance(events, (str, Path)):
        path = Path(events)
        if not path.exists():
            return []
        raw: list[dict] = []
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                raw.append(json.loads(line))
    else:
        ev_fn = getattr(events, "events", None)
        if callable(ev_fn):
            try:
                raw = list(ev_fn(board_id)) if board_id is not None else list(ev_fn())
            except TypeError:
                raw = list(ev_fn())
        else:
            raw = list(events)
    return [copy.deepcopy(e) for e in raw if isinstance(e, dict)]


def _trusted_projection(events: list[dict], projection: dict | None) -> dict:
    """Return a projection that is provably derived from these events.

    A caller-supplied projection is accepted only when it is self-consistent AND its
    digest equals a fresh rebuild from the events. Anything stale, tampered or
    inconsistent is ignored and the rebuilt projection is used instead.
    """
    rebuilt = projection_mod.build_projection(events)
    if projection is None or not isinstance(projection, dict):
        return rebuilt
    try:
        self_consistent = projection.get("projection_digest") == projection_mod.projection_digest(projection)
    except Exception:
        self_consistent = False
    if self_consistent and projection.get("projection_digest") == rebuilt.get("projection_digest"):
        return projection
    return rebuilt


def _evidence_enrichment(events: list[dict]) -> dict[str, dict]:
    """Collect binding freshness fields that the graph reducer does not retain."""
    out: dict[str, dict] = {}
    ordered = sorted(events, key=lambda e: int(e.get("seq", 0) or 0))
    for ev in ordered:
        if ev.get("event_type") != "EVIDENCE_BOUND":
            continue
        payload = ev.get("payload") or {}
        card_id = ev.get("card_id") or payload.get("card_id")
        if not card_id:
            continue
        extra: dict[str, Any] = {}
        for key in ("source_as_of", "ttl_seconds", "source_refs"):
            if payload.get(key) is not None:
                extra[key] = copy.deepcopy(payload[key])
        if extra:
            out.setdefault(card_id, {}).update(extra)
    return out


def _evidence_summary(binding: Any, extra: dict | None) -> dict | None:
    if not isinstance(binding, dict):
        return None
    summary: dict[str, Any] = {}
    for key in ("binding_id", "binding_digest", "subject_digest", "oracle_id",
                "oracle_version", "tool_versions"):
        summary[key] = copy.deepcopy(binding.get(key))
    for key in ("source_refs", "source_as_of", "ttl_seconds"):
        if binding.get(key) is not None:
            summary[key] = copy.deepcopy(binding[key])
        elif extra and extra.get(key) is not None:
            summary[key] = copy.deepcopy(extra[key])
    return summary


def _freshness(evidence: dict | None) -> dict | None:
    if not evidence:
        return None
    ttl = evidence.get("ttl_seconds")
    if ttl is None:
        ttl = evidence.get("ttl")
    return {"source_as_of": evidence.get("source_as_of"), "ttl_seconds": ttl}


def _oracle_status(acceptance_contract: Any) -> dict:
    oracle = acceptance_contract.get("oracle") if isinstance(acceptance_contract, dict) else None
    if not isinstance(oracle, dict):
        return {"declared": False, "kind": None, "command": None, "expected": None}
    return {
        "declared": True,
        "kind": oracle.get("kind"),
        "command": oracle.get("command"),
        "expected": oracle.get("expected"),
    }


def _card_view(pcard: dict, enrichment: dict[str, dict]) -> dict:
    card_id = pcard.get("card_id")
    evidence = _evidence_summary(pcard.get("evidence_binding"), enrichment.get(card_id))
    reconciler = pcard.get("reconciler")
    independence_requirement = pcard.get("independence_requirement")
    return {
        "card_id": card_id,
        "card_type": pcard.get("card_type"),
        "title": pcard.get("title"),
        "outcome": pcard.get("outcome"),
        "state": pcard.get("state"),
        "group": pcard.get("group"),
        "depends_on": list(pcard.get("depends_on") or []),
        "write_scope": list(pcard.get("write_scope") or []),
        "authorization_shape": pcard.get("authorization_shape"),
        "risk_tier": pcard.get("risk_tier"),
        "independence_requirement": independence_requirement,
        "oracle_status": _oracle_status(pcard.get("acceptance_contract")),
        "evidence": evidence,
        "freshness": _freshness(evidence),
        "last_seq": pcard.get("last_seq", 0),
        "gate": copy.deepcopy(pcard.get("gate")),
        "gate_ref": pcard.get("gate_ref"),
        "reconciler": reconciler,
        "independence_label": reconciler or independence_requirement,
        "unknown_effect": bool(pcard.get("unknown_effect")),
        "findings": copy.deepcopy(list(pcard.get("findings") or [])),
    }


def build_board_view(events: Any, projection: dict | None = None) -> dict:
    """Build the read-only SPFR BoardView for a board, derived solely from events."""
    evs = _coerce_events(events)
    proj = _trusted_projection(evs, projection)
    enrichment = _evidence_enrichment(evs)

    raw_counts = proj.get("group_counts") or {}
    group_counts = {label: int(raw_counts.get(label, 0)) for label in GROUP_LABELS}

    proj_cards = proj.get("cards") or {}
    if isinstance(proj_cards, dict):
        pcards = [proj_cards[cid] for cid in sorted(proj_cards)]
    else:  # defensive: tolerate a list-shaped projection input
        pcards = sorted(list(proj_cards), key=lambda c: str(c.get("card_id")))
    cards = [_card_view(pcard, enrichment) for pcard in pcards]

    ready_set = [
        {
            "card_id": r.get("card_id"),
            "priority": r.get("priority"),
            "deadline": r.get("deadline"),
            "attempt_no": r.get("attempt_no"),
            "contract_digest": r.get("contract_digest"),
        }
        for r in (proj.get("ready_set") or [])
    ]
    gate_queue = list(proj.get("gate_queue") or [])

    digest = proj.get("projection_digest")
    if not digest:
        digest = projection_mod.projection_digest(proj)

    view = {
        "view_version": VIEW_VERSION,
        "board_id": proj.get("board_id"),
        "board_state": proj.get("board_state"),
        "derived": True,
        "authoritative": False,
        "last_seq": proj.get("last_seq", 0),
        "event_root_digest": proj.get("event_root_digest"),
        "projection_digest": digest,
        "group_counts": group_counts,
        "ready_set": ready_set,
        "gate_queue": gate_queue,
        "cards": cards,
        "owner_actions": list(OWNER_ACTIONS),
        "claim_ceiling": CLAIM_CEILING,
    }
    violations = validate_view_contract(view)
    if violations:
        refuse("VIEW_CONTRACT_VIOLATION", "view", str(view.get("board_id")),
               "; ".join(violations))
    return view


class BoardViewAPI:
    """Read-only SPFR BoardView API. Snapshots events; never writes events.

    Forbidden completion/acceptance/percent mutators raise BoardRefusal with code
    VIEW_READ_ONLY_FORBIDDEN.
    """

    def __init__(self, events: Any = None, projection: dict | None = None,
                 board_id: str | None = None):
        self._events = _coerce_events(events, board_id=board_id)
        self._projection = copy.deepcopy(projection) if isinstance(projection, dict) else None

    def _subject(self) -> str:
        if self._events:
            return str(self._events[0].get("board_id") or "board")
        return "board"

    def _build(self) -> dict:
        return build_board_view(self._events, self._projection)

    def get_view(self) -> dict:
        return copy.deepcopy(self._build())

    def card(self, card_id: str) -> dict:
        view = self._build()
        for card in view["cards"]:
            if card.get("card_id") == card_id:
                return copy.deepcopy(card)
        refuse("CARD_NOT_FOUND", "view", str(card_id), f"card {card_id!r} not present in board view")

    def ready(self) -> list[dict]:
        return copy.deepcopy(self._build()["ready_set"])

    def gate_queue(self) -> list[str]:
        return list(self._build()["gate_queue"])

    def owner_actions(self) -> list[str]:
        return list(OWNER_ACTIONS)

    def _forbid(self, method: str, *args: Any, **kwargs: Any) -> None:
        refuse(FORBIDDEN_API_CODE, "view", self._subject(),
               f"{method} is forbidden on read-only SPFR BoardView; "
               "completion/acceptance/percent cannot be set directly")

    def set_done(self, *args: Any, **kwargs: Any) -> None:
        self._forbid("set_done", *args, **kwargs)

    def mark_accepted(self, *args: Any, **kwargs: Any) -> None:
        self._forbid("mark_accepted", *args, **kwargs)

    def set_percent(self, *args: Any, **kwargs: Any) -> None:
        self._forbid("set_percent", *args, **kwargs)

    def manual_complete(self, *args: Any, **kwargs: Any) -> None:
        self._forbid("manual_complete", *args, **kwargs)
