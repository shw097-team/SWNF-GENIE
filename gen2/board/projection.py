# -*- coding: utf-8 -*-
"""BoardProjection: rebuildable derived query model (AMBP §6.1). No authority; delete/rebuild."""
from __future__ import annotations
import json
from pathlib import Path
from typing import Any
from .contracts.common import digest_obj, save_json, refuse
from . import graph

FORBIDDEN_PROJECTION_KEYS = {"percent", "percentage", "progress_percent", "eta", "manual_done", "set_done", "accepted_by_human"}
GROUP_LABELS = ("ACCEPTED", "EXECUTING", "VERIFYING", "READY", "WAITING_DEP",
                "WAITING_OWNER_GATE", "REWORK", "UNKNOWN")


def _find_forbidden(obj: Any, path: str = "$") -> list[str]:
    hits = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if str(k).lower() in FORBIDDEN_PROJECTION_KEYS:
                hits.append(f"{path}.{k}")
            hits.extend(_find_forbidden(v, f"{path}.{k}"))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            hits.extend(_find_forbidden(v, f"{path}[{i}]"))
    return hits


def classify_card(card: dict, cstate: dict, reduced: dict, ready_ids: set[str]) -> str:
    s = cstate.get("state", "PROPOSED")
    cid = card.get("card_id")
    ctype = card.get("card_type")
    if ctype == "TRUE_GATE":
        if s == "AWAITING_OWNER":
            return "WAITING_OWNER_GATE"
        if s == "OWNER_ACCEPTED":
            return "ACCEPTED"
        return "WAITING_OWNER_GATE" if s in ("GATE_DRAFT", "PREPARING") else "UNKNOWN"
    if s == "ACCEPTED":
        return "ACCEPTED"
    if s == "REVERIFY_REQUIRED":
        return "REWORK"
    if s == "BLOCKED_BY_INVALIDATED_DEP":
        return "WAITING_DEP"
    if s in ("CLAIMED", "RUNNING"):
        return "EXECUTING"
    if s in ("SUBMITTED", "VERIFYING"):
        return "VERIFYING"
    if s == "REWORK":
        return "REWORK"
    if s == "BLOCKED_UNKNOWN_EFFECT":
        return "UNKNOWN"
    if s == "CANCELLED":
        return "UNKNOWN"
    if cid in ready_ids:
        return "READY"
    if s == "READY":
        # ready state but unmet dependency/gate
        deps = card.get("depends_on") or []
        gate_ref = card.get("gate_ref")
        if gate_ref and reduced["cards"].get(gate_ref, {}).get("state") != "OWNER_ACCEPTED":
            return "WAITING_OWNER_GATE"
        if any(reduced["cards"].get(d, {}).get("state") != "ACCEPTED" for d in deps):
            return "WAITING_DEP"
        return "READY"
    return "WAITING_DEP"


def build_projection(events: list[dict], draft: dict | None = None) -> dict:
    events = sorted(events, key=lambda e: e.get("seq", 0))
    reduced = graph.reduce_board(events, draft=draft)
    ready = graph.compute_ready_set(reduced)
    ready_ids = {r["card_id"] for r in ready}
    cards_meta = reduced["draft"].get("cards", [])
    by_id = {c.get("card_id"): c for c in cards_meta}
    cards_out: dict[str, dict] = {}
    groups = {g: 0 for g in GROUP_LABELS}
    for cid, cs in reduced["cards"].items():
        c = by_id.get(cid, {})
        grp = classify_card(c, cs, reduced, ready_ids) if c else "UNKNOWN"
        groups[grp] = groups.get(grp, 0) + 1
        cards_out[cid] = {
            "card_id": cid,
            "card_type": c.get("card_type"),
            "title": c.get("title"),
            "outcome": c.get("outcome"),
            "state": cs.get("state"),
            "group": grp,
            "depends_on": list(c.get("depends_on") or []),
            "write_scope": list(c.get("write_scope") or []),
            "authorization_shape": c.get("authorization_shape"),
            "risk_tier": c.get("risk_tier"),
            "independence_requirement": c.get("independence_requirement"),
            "acceptance_contract": c.get("acceptance_contract"),
            "gate_ref": c.get("gate_ref"),
            "last_seq": cs.get("last_seq", 0),
            "evidence_binding": cs.get("evidence_binding"),
            "gate": cs.get("gate"),
            "reconciler": (cs.get("receipt") or {}).get("independence_level") if isinstance(cs.get("receipt"), dict) else None,
            "findings": cs.get("findings", []),
            "unknown_effect": bool(cs.get("unknown_effect")),
        }
    gate_queue = [cid for cid, c in cards_out.items()
                  if c.get("card_type") == "TRUE_GATE" and c.get("state") in ("GATE_DRAFT", "PREPARING", "AWAITING_OWNER")]
    proj = {
        "projection_version": "board-projection/1",
        "derived": True,
        "authoritative": False,
        "board_id": reduced["board_id"],
        "board_state": reduced["board_state"],
        "board_digest": reduced["draft"].get("board_digest"),
        "last_seq": reduced["last_seq"],
        "event_root_digest": reduced["event_root_digest"],
        "group_counts": groups,
        "ready_set": [{"card_id": r["card_id"], "priority": r["priority"],
                       "deadline": r["deadline"], "attempt_no": r["attempt_no"],
                       "contract_digest": r["contract_digest"]} for r in ready],
        "gate_queue": gate_queue,
        "cards": cards_out,
        "claim_ceiling": "TEST_ENV_ONLY",
    }
    bad = _find_forbidden(proj)
    if bad:
        refuse("PROJECTION_FORBIDDEN_FIELD", "projection", str(proj.get("board_id")), ",".join(bad))
    proj["projection_digest"] = digest_obj({k: v for k, v in proj.items() if k != "projection_digest"})
    return proj


rebuild_projection = build_projection


def projection_digest(proj: dict) -> str:
    return digest_obj({k: v for k, v in proj.items() if k != "projection_digest"})


def save_projection(proj: dict, path: str | Path) -> None:
    save_json(path, proj)


def load_projection(path: str | Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def delete_projection(path: str | Path) -> bool:
    p = Path(path)
    if p.exists():
        p.unlink()
        return True
    return False


def verify_projection(events: list[dict], path: str | Path) -> dict:
    """Compare stored projection digest with rebuild; tampered/stale projection is rejected."""
    p = Path(path)
    if not p.exists():
        return {"ok": False, "code": "PROJECTION_MISSING"}
    stored = load_projection(p)
    rebuilt = build_projection(events)
    stored_ok = stored.get("projection_digest") == projection_digest(stored)
    same = stored.get("projection_digest") == rebuilt.get("projection_digest")
    return {"ok": bool(stored_ok and same), "stored_digest": stored.get("projection_digest"),
            "rebuilt_digest": rebuilt.get("projection_digest"), "stored_self_consistent": stored_ok,
            "same_as_rebuild": same, "stale_or_tampered": not (stored_ok and same)}
