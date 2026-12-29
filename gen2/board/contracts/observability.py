# -*- coding: utf-8 -*-
"""OBSERVABILITY/1 metrics derived ONLY from ledger events (AC-25).

No linear percentage, no ETA. Fields/formulas/writers/thresholds come from the
pinned policies/OBSERVABILITY-1.json (SHA-256 pinned in gates.py).
"""
from __future__ import annotations
from typing import Any
from .common import digest_obj, now_iso
from .. import gates


def _metric(name, value, spec):
    return {"name": name, "value": value, "formula": spec.get("formula"),
            "writer": spec.get("writer"), "aggregator": spec.get("aggregator"),
            "threshold": spec.get("threshold"), "automatic_action": spec.get("automatic_action")}


def compute_observability(events: list[dict], *, now_epoch: float | None = None,
                          checker_samples: dict | None = None) -> dict:
    obs = gates.load_observability_policy()
    policy = obs["policy"]
    specs = {m["name"]: m for m in policy["metrics"]}
    evs = sorted(events, key=lambda e: e.get("seq", 0))
    owner_events = [e for e in evs if e.get("actor_role") == "OWNER" or e.get("actor_ref") == "OWNER_PRINCIPAL"]
    # owner_touches_total (distinct owner events; same request de-duped by event_id)
    owner_unique = {e["event_id"]: e for e in owner_events}
    owner_touches_total = len(owner_unique)
    # owner_touches_per_board
    boards = {e.get("board_id") for e in owner_events}
    owner_touches_per_board = {b: len([e for e in owner_unique.values() if e.get("board_id") == b]) for b in sorted(boards)}
    # claim conflicts
    claimed_success = len([e for e in evs if e.get("event_type") == "CARD_CLAIMED"])
    claim_lost = len([e for e in evs if e.get("event_type") == "CLAIM_LOST"])
    claim_conflicts = {"successful_claims": claimed_success, "claim_lost": claim_lost,
                       "ratio": (claim_lost / (claimed_success + claim_lost)) if (claimed_success + claim_lost) else 0.0}
    # stale reclaims
    expired = len([e for e in evs if e.get("event_type") == "LEASE_EXPIRED"])
    stale_reclaims = {"lease_expired_events": expired,
                      "per_rolling_20_active_attempts": (expired / 20.0)}
    # unknown effects open
    unknown_ids = {}
    for e in evs:
        t = e.get("event_type")
        p = e.get("payload", {}) or {}
        if t == "EFFECT_UNKNOWN":
            unknown_ids[p.get("idempotency_key") or p.get("effect_id") or e.get("event_id")] = True
        elif t == "EFFECT_RECONCILED":
            key = p.get("idempotency_key") or p.get("effect_id")
            if key in unknown_ids and p.get("status") in ("APPLIED", "NOT_APPLIED"):
                unknown_ids[key] = False
    unknown_open = len([1 for v in unknown_ids.values() if v])
    # false accepts (accepted card later invalidated)
    accepted_cards = {e.get("card_id") for e in evs if e.get("event_type") == "RECONCILIATION_ACCEPTED"}
    invalidated_cards = {e.get("card_id") for e in evs if e.get("event_type") == "EVIDENCE_INVALIDATED"}
    false_accepts = 0  # invalidation is not automatically a false accept; external checker may set this
    if isinstance(checker_samples, dict):
        false_accepts = int(checker_samples.get("false_accepts", 0))
    # false blocks
    fb = {"evaluated": None, "blocks": None, "point": None, "wilson95_upper": None}
    if isinstance(checker_samples, dict) and checker_samples.get("false_block_evaluated"):
        from ..activation import wilson_upper
        n = int(checker_samples.get("false_block_evaluated", 0))
        k = int(checker_samples.get("false_block_count", 0))
        if n > 0:
            fb = {"evaluated": n, "blocks": k, "point": k / n, "wilson95_upper": wilson_upper(k, n)}
    # gate wait age
    gate_waits = []
    prepared = {}
    for e in evs:
        if e.get("event_type") == "GATE_PREPARED":
            prepared[e.get("card_id")] = e
        elif e.get("event_type") == "GATE_DECIDED" and e.get("card_id") in prepared:
            wait = e.get("payload", {}).get("wait_seconds")
            gate_waits.append({"gate_id": e.get("card_id"), "state": "closed", "wait_seconds": wait})
    for gid in prepared:
        if not any(g.get("gate_id") == gid for g in gate_waits):
            gate_waits.append({"gate_id": gid, "state": "open", "wait_seconds": None,
                               "note": "reminder only; never auto-approve; owner wait is not stagnation"})
    data = {
        "schema": "OBSERVABILITY/1-projection",
        "policy_id": policy.get("policy_id"),
        "policy_digest": obs["digest"],
        "linear_percentage_allowed": False,
        "source": "ledger_events_only",
        "event_root_digest": digest_obj([e.get("event_digest") for e in evs]),
        "derived_at": now_iso(),
        "metrics": {
            "owner_touches_total": _metric("owner_touches_total", owner_touches_total, specs["owner_touches_total"]),
            "owner_touches_per_board": _metric("owner_touches_per_board", owner_touches_per_board, specs["owner_touches_per_board"]),
            "claim_conflicts": _metric("claim_conflicts", claim_conflicts, specs["claim_conflicts"]),
            "stale_reclaims": _metric("stale_reclaims", stale_reclaims, specs["stale_reclaims"]),
            "unknown_effects_open": _metric("unknown_effects_open", unknown_open, specs["unknown_effects_open"]),
            "false_accepts": _metric("false_accepts", false_accepts, specs["false_accepts"]),
            "false_blocks": _metric("false_blocks", fb, specs["false_blocks"]),
            "gate_wait_age": _metric("gate_wait_age", gate_waits, specs["gate_wait_age"]),
        },
        "forbidden": list(policy.get("forbidden", [])),
    }
    return data
