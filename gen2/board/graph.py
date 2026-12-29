# -*- coding: utf-8 -*-
"""Deterministic Board graph reducer + state machine + READY set (AMBP §6.3, §7.1)."""
from __future__ import annotations
from typing import Any
from .contracts.common import refuse, BoardRefusal, digest_obj

TERMINAL_CARD_STATES = {"ACCEPTED", "CANCELLED"}
GATE_ACCEPTED = "OWNER_ACCEPTED"
EXECUTING_STATES = {"CLAIMED", "RUNNING"}


def _draft_from_events(events: list[dict]) -> dict | None:
    for e in events:
        if e.get("event_type") == "BOARD_DRAFTED":
            return e.get("payload", {}).get("draft")
    return None


def derive_board_state(events: list[dict]) -> str:
    state = None
    for e in events:
        t = e.get("event_type")
        p = e.get("payload", {})
        scope = e.get("scope", "SHADOW")
        if t == "BOARD_DRAFTED":
            state = "DRAFT"
        elif t == "BOARD_AUDITED":
            state = "AWAITING_OWNER"
        elif t == "BOARD_ACCEPTED":
            state = "SHADOW_ACTIVE" if (p.get("scope") == "SHADOW" or scope == "SHADOW") else "ACTIVE"
        elif t == "BOARD_REVISION_ACCEPTED":
            if state in (None, "AWAITING_OWNER"):
                state = "SHADOW_ACTIVE" if scope == "SHADOW" else "ACTIVE"
        elif t == "BOARD_STOPPED":
            state = "STOPPED"
        elif t == "BOARD_COMPLETED":
            state = "COMPLETED"
        elif t == "BOARD_REJECTED":
            state = "REJECTED"
    return state or "DRAFT"


def _initial_state(cards: list[dict], board_state: str) -> dict[str, dict]:
    st: dict[str, dict] = {}
    for c in cards:
        cid = c.get("card_id")
        if c.get("card_type") == "TRUE_GATE":
            s = "GATE_DRAFT"
        else:
            s = "PROPOSED"
        st[cid] = {"card_id": cid, "state": s, "last_seq": 0, "evidence_binding": None,
                   "receipt": None, "gate": None, "findings": [], "invalidated_binding": None,
                   "unknown_effect": False, "lease": None}
    return st


def reduce_board(events: list[dict], draft: dict | None = None) -> dict:
    events = sorted(events, key=lambda e: e.get("seq", 0))
    draft = draft or _draft_from_events(events) or {"cards": [], "board_id": events[0]["board_id"] if events else ""}
    cards = draft.get("cards", [])
    by_id = {c.get("card_id"): c for c in cards}
    board_id = draft.get("board_id") or (events[0]["board_id"] if events else "")
    board_state = derive_board_state(events)
    st = _initial_state(cards, board_state)
    # downstream map
    dependents: dict[str, list[str]] = {cid: [] for cid in by_id}
    for c in cards:
        for d in c.get("depends_on", []) or []:
            dependents.setdefault(d, []).append(c.get("card_id"))

    def descendants(cid: str) -> set[str]:
        out: set[str] = set()
        stack = list(dependents.get(cid, []))
        while stack:
            x = stack.pop()
            if x in out:
                continue
            out.add(x)
            stack.extend(dependents.get(x, []))
        return out

    for e in events:
        t = e.get("event_type")
        cid = e.get("card_id")
        p = e.get("payload", {}) or {}
        seq = e.get("seq", 0)
        if t == "BOARD_ACCEPTED":
            for c in cards:
                if c.get("card_type") == "TRUE_GATE":
                    if st[c["card_id"]]["state"] == "GATE_DRAFT" and c.get("gate_status") != "AWAITING_OWNER":
                        st[c["card_id"]]["state"] = "GATE_DRAFT"
                else:
                    if st[c["card_id"]]["state"] == "PROPOSED":
                        # READY only if deps (other than gates not yet accepted?) cards become READY; gate deps keep waiting
                        st[c["card_id"]]["state"] = "READY"
            continue
        if cid not in st:
            continue
        s = st[cid]
        s["last_seq"] = max(s["last_seq"], seq)
        if t == "CARD_READY":
            if s["state"] in ("PROPOSED", "REWORK"):
                s["state"] = "READY"
        elif t == "CARD_CLAIMED":
            s["state"] = "CLAIMED"
            s["lease"] = {"lease_id": p.get("lease_id"), "epoch": p.get("epoch"),
                          "fencing_token": p.get("fencing_token"), "attempt_no": p.get("attempt_no")}
        elif t == "LEASE_RENEWED":
            if s.get("lease"):
                s["lease"]["epoch"] = p.get("epoch", s["lease"].get("epoch"))
        elif t == "LEASE_EXPIRED":
            if s["state"] in ("CLAIMED", "RUNNING"):
                s["state"] = "BLOCKED_UNKNOWN_EFFECT" if s.get("unknown_effect") else "READY"
                s["lease"] = None
        elif t in ("EFFECT_UNKNOWN",):
            s["unknown_effect"] = True
            if s["state"] not in TERMINAL_CARD_STATES:
                s["state"] = "BLOCKED_UNKNOWN_EFFECT"
        elif t == "EFFECT_INTENT" and p.get("status") == "UNKNOWN":
            s["unknown_effect"] = True
            if s["state"] not in TERMINAL_CARD_STATES:
                s["state"] = "BLOCKED_UNKNOWN_EFFECT"
        elif t == "EFFECT_RECONCILED":
            s["unknown_effect"] = False
            if p.get("resolved") == "APPLIED":
                s["state"] = "REWORK" if s["state"] not in ("SUBMITTED",) else s["state"]
            elif s["state"] == "BLOCKED_UNKNOWN_EFFECT":
                s["state"] = "READY"
        elif t == "ATTEMPT_SUBMITTED":
            s["state"] = "VERIFYING"
        elif t == "RECONCILIATION_REWORK":
            s["state"] = "REWORK"
            s["findings"] = list(p.get("findings") or [])
            s["receipt"] = p.get("receipt")
        elif t == "RECONCILIATION_ACCEPTED":
            # Only ACCEPTED if PAVE ERC pass present
            erc = p.get("erc") or {}
            if erc.get("ok") is True or erc.get("ERC") is True or erc.get("facts", {}).get("ERC") is True or p.get("erc_ok") is True:
                s["state"] = "ACCEPTED"
                s["receipt"] = p.get("receipt")
                s["findings"] = []
                s["invalidated_binding"] = None
            else:
                # ERC missing/failed: never accept
                s["findings"] = list(s.get("findings") or []) + ["ACCEPT_WITHOUT_ERC_REJECTED"]
        elif t == "EVIDENCE_BOUND":
            s["evidence_binding"] = {"binding_id": p.get("binding_id"), "binding_digest": p.get("binding_digest"),
                                     "subject_digest": p.get("subject_digest"),
                                     "oracle_id": p.get("oracle_id"), "oracle_version": p.get("oracle_version"),
                                     "tool_versions": p.get("tool_versions")}
        elif t == "EVIDENCE_INVALIDATED":
            target_card = p.get("card_id") or cid
            if target_card in st:
                ts = st[target_card]
                ts["invalidated_binding"] = {"binding_id": p.get("binding_id"), "reason": p.get("reason"),
                                              "changed_ref": p.get("changed_ref")}
                if ts["state"] == "ACCEPTED":
                    ts["state"] = "REVERIFY_REQUIRED"
                for d in descendants(target_card):
                    if st[d]["state"] not in ("CANCELLED", "REVERIFY_REQUIRED"):
                        st[d]["state"] = "BLOCKED_BY_INVALIDATED_DEP"
                        st[d]["invalidated_by"] = target_card
        elif t == "REVERIFICATION_REQUIRED":
            if s["state"] == "ACCEPTED":
                s["state"] = "REVERIFY_REQUIRED"
        elif t == "GATE_PREPARED":
            if by_id.get(cid, {}).get("card_type") == "TRUE_GATE":
                s["state"] = "AWAITING_OWNER"
                s["gate"] = {"gate_version": p.get("gate_version"), "action_digest": p.get("action_digest"),
                             "action_class": p.get("action_class"), "prepared_seq": seq}
        elif t == "GATE_DECIDED":
            if by_id.get(cid, {}).get("card_type") == "TRUE_GATE":
                dec = p.get("decision")
                if dec == "ACCEPT":
                    s["state"] = "OWNER_ACCEPTED"
                elif dec == "REJECT":
                    s["state"] = "OWNER_REJECTED"
                elif dec in ("EXPIRED", "EXPIRE"):
                    s["state"] = "EXPIRED"
                s["gate"] = {**(s.get("gate") or {}), "decision": dec, "decision_receipt": p.get("receipt")}
        elif t == "GATE_ADDENDUM_PROPOSED":
            if s["state"] not in TERMINAL_CARD_STATES:
                s["state"] = "BLOCKED_UNKNOWN_EFFECT" if s["state"] not in ("ACCEPTED",) else s["state"]
                s["findings"] = list(s.get("findings") or []) + ["GATE_ADDENDUM_PROPOSED"]
        elif t == "GATE_ADDED":
            pass
        elif t == "BOARD_STOPPED":
            if s["state"] not in TERMINAL_CARD_STATES and s["state"] not in ("OWNER_ACCEPTED", "OWNER_REJECTED", "EXPIRED"):
                # cancel only pending cards; accepted stays accepted for audit
                if s["state"] not in ("ACCEPTED", "REVERIFY_REQUIRED"):
                    s["state"] = "CANCELLED"
        elif t == "BOARD_REVISION_ACCEPTED":
            pass
    # After reduce, READY if explicitly marked ready; nothing auto-ready without event/board accept
    return {
        "board_id": board_id,
        "board_state": board_state,
        "cards": st,
        "draft": draft,
        "last_seq": events[-1]["seq"] if events else 0,
        "derived": True,
        "event_root_digest": digest_obj([e.get("event_digest") for e in events]),
    }


def compute_ready_set(reduced: dict, *, allow_shadow: bool = True) -> list[dict]:
    """Deterministic ready set per §7.1. Pure function of reduced state."""
    board_state = reduced.get("board_state")
    ok_board = board_state == "ACTIVE" or (allow_shadow and board_state == "SHADOW_ACTIVE")
    if not ok_board:
        return []
    draft = reduced.get("draft", {})
    cards = draft.get("cards", [])
    st = reduced.get("cards", {})
    by_id = {c.get("card_id"): c for c in cards}
    ready = []
    for c in cards:
        cid = c.get("card_id")
        ctype = c.get("card_type")
        if ctype == "TRUE_GATE":
            continue
        cs = st.get(cid, {})
        if cs.get("state") not in ("READY", "REWORK"):
            continue
        deps_ok = True
        for d in (c.get("depends_on") or []):
            ds = st.get(d, {})
            dcard = by_id.get(d, {})
            if dcard.get("card_type") == "TRUE_GATE":
                dep_ok = ds.get("state") == GATE_ACCEPTED
            else:
                dep_ok = ds.get("state") == "ACCEPTED"
            if not dep_ok:
                deps_ok = False
                break
        if not deps_ok:
            continue
        gate_ref = c.get("gate_ref")
        if gate_ref:
            gs = st.get(gate_ref, {})
            if gs.get("state") != GATE_ACCEPTED:
                continue
            if by_id.get(gate_ref, {}).get("card_type") != "TRUE_GATE":
                continue
        if c.get("authorization_shape") == "GATE_REQUIRED" and not gate_ref:
            continue
        if cs.get("lease"):
            continue
        if cs.get("state") == "BLOCKED_BY_INVALIDATED_DEP" or cs.get("unknown_effect"):
            continue
        ready.append({
            "card_id": cid, "priority": c.get("priority", 0),
            "deadline": str(c.get("deadline", "")), "contract_digest": digest_obj(c),
            "risk_tier": c.get("risk_tier"), "attempt_no": int(cs.get("attempt_no", 0)) + 1,
            "card": c,
        })
    ready.sort(key=lambda x: (-int(x["priority"]), x["deadline"], x["card_id"]))
    return ready


def validate_add_dependency(events: list[dict], card_id: str, new_dep: str, draft: dict | None = None) -> dict:
    """Reject adding a dependency to a running/terminal card or creating a cycle."""
    reduced = reduce_board(events, draft=draft)
    cs = reduced["cards"].get(card_id)
    if cs is None:
        refuse("CARD_NOT_FOUND", "graph", card_id, "card not found")
    if cs["state"] not in ("PROPOSED", "READY", "REWORK"):
        refuse("CARD_RUNNING_CANNOT_ADD_DEPENDENCY", "graph", card_id,
               f"card state {cs['state']} cannot add dependency")
    cards = {c["card_id"]: c for c in reduced["draft"].get("cards", [])}
    edges = {cid: list(c.get("depends_on", []) or []) for cid, c in cards.items()}
    edges.setdefault(card_id, []).append(new_dep)
    # cycle check from card_id via new_dep
    def reaches(start: str, target: str) -> bool:
        seen, stack = set(), [start]
        while stack:
            x = stack.pop()
            if x == target:
                return True
            if x in seen:
                continue
            seen.add(x)
            stack.extend(edges.get(x, []))
        return False
    if new_dep == card_id or reaches(new_dep, card_id):
        refuse("DEPENDENCY_CYCLE", "graph", card_id, f"adding {new_dep} creates cycle")
    return {"ok": True, "card_id": card_id, "new_dep": new_dep}
