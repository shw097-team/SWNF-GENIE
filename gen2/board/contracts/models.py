# -*- coding: utf-8 -*-
"""Contract schemas and semantic validators (AMBP v1.0 CardContract v1, BoardManifest,
GateDecision, EvidenceBinding, ReconciliationReceipt, BoardEvent, ActivationDecision)."""
from __future__ import annotations
import copy, re
from typing import Any
from .common import (BoardRefusal, canonical_json, digest_obj, is_hex64, sha256_text,
                     POLICY_SOURCE_DATE, TEST_ONLY_TAG, refuse)

CARD_TYPES = ("WORK", "RESEARCH", "TRUE_GATE")
AUTH_SHAPES = ("READ_ONLY", "AUTO_WITHIN_POLICY", "GATE_REQUIRED")
INDEPENDENCE_LEVELS = ("AUTO_ORACLE", "FRESH_SAME_MODEL_BOUNDED",
                       "CROSS_MODEL_CALIBRATED", "OWNER")
RISK_TIERS = ("LOW", "MEDIUM", "HIGH", "CRITICAL")
GATE_CATEGORIES = ("real_money", "external_publication", "irreversible_change",
                   "credential_or_permission", "owner_physical_identity",
                   "scope_budget_expansion")
UNKNOWN_RISK = "UNKNOWN_RISK"
EVENT_TYPES = (
    "BOARD_DRAFTED", "BOARD_AUDITED", "BOARD_ACCEPTED", "BOARD_REVISION_REQUESTED",
    "BOARD_REVISION_ACCEPTED", "CARD_READY", "CARD_CLAIMED", "LEASE_RENEWED",
    "LEASE_EXPIRED", "EFFECT_INTENT", "ATTEMPT_SUBMITTED", "RECONCILIATION_ACCEPTED",
    "RECONCILIATION_REWORK", "EVIDENCE_BOUND", "EVIDENCE_INVALIDATED",
    "REVERIFICATION_REQUIRED", "GATE_PREPARED", "GATE_DECIDED", "GATE_ADDED",
    "GATE_ADDENDUM_PROPOSED", "GATE_ADDENDUM_DECIDED", "BOARD_STOPPED",
    "BOARD_COMPLETED", "CLAIM_LOST", "EFFECT_RECONCILED", "EFFECT_UNKNOWN",
    "BOARD_REVISION_ACCEPTED", "SHADOW_RECORDED", "ACTIVATION_DECIDED",
)
SOURCE_CLASSES = ("VENDOR_DOC", "PLATFORM_META", "INDEPENDENT_RESEARCH", "UNKNOWN")
RISK_BY_ACTION_CLASS = {
    "read_only": "LOW", "local_reversible_write": "MEDIUM",
    "real_money": "HIGH", "external_publication": "HIGH",
    "irreversible_change": "HIGH", "credential_or_permission": "HIGH",
    "owner_physical_identity": "CRITICAL", "scope_budget_expansion": "HIGH",
}


def derive_risk_tier(action_classes: list[str]) -> str:
    """Objective risk tier from domain policy action classes; worker cannot self-fill."""
    if not action_classes:
        return "MEDIUM"
    tiers = []
    for a in action_classes:
        if a in RISK_BY_ACTION_CLASS:
            tiers.append(RISK_BY_ACTION_CLASS[a])
        elif a in GATE_CATEGORIES:
            tiers.append("HIGH")
        else:
            return "CRITICAL"  # unknown risk -> highest, fail-closed
    order = {t: i for i, t in enumerate(RISK_TIERS)}
    return max(tiers, key=lambda t: order[t])


def _nonempty(v: Any) -> bool:
    return isinstance(v, str) and bool(v.strip())


def validate_intent_refs(refs: Any) -> list[str]:
    errs = []
    if not isinstance(refs, list) or not refs:
        return ["intent_refs must be a non-empty list"]
    for i, r in enumerate(refs):
        if not isinstance(r, dict):
            errs.append(f"intent_refs[{i}] must be object")
            continue
        for k in ("atom_id", "quote", "quote_digest", "source_locator"):
            if not _nonempty(r.get(k)):
                errs.append(f"intent_refs[{i}].{k} missing")
        if _nonempty(r.get("quote")) and _nonempty(r.get("quote_digest")):
            if r["quote_digest"] != sha256_text(r["quote"]):
                errs.append(f"intent_refs[{i}].quote_digest mismatch")
    return errs


def validate_research_bundle(bundle: Any) -> list[str]:
    errs = []
    if not isinstance(bundle, dict):
        return ["ResearchBundle must be object"]
    for k in ("bundle_id", "question", "scope", "as_of", "local_refs", "external_refs",
              "findings", "counterevidence", "unknowns", "sbb_decisions", "ckrs_run_ref"):
        if k not in bundle:
            errs.append(f"ResearchBundle missing {k}")
    if not isinstance(bundle.get("local_refs"), list) or not bundle.get("local_refs"):
        errs.append("ResearchBundle.local_refs must be non-empty")
    ext = bundle.get("external_refs")
    if not isinstance(ext, list) or not ext:
        errs.append("ResearchBundle.external_refs must be non-empty (>=1 primary)")
    else:
        for i, e in enumerate(ext):
            if not isinstance(e, dict):
                errs.append(f"external_refs[{i}] must be object")
                continue
            if not _nonempty(e.get("url")):
                errs.append(f"external_refs[{i}].url missing")
            if not _nonempty(e.get("retrieved_at")):
                errs.append(f"external_refs[{i}].retrieved_at missing")
            if not is_hex64(e.get("sha256")):
                errs.append(f"external_refs[{i}].sha256 must be 64-hex")
            if e.get("source_class") not in SOURCE_CLASSES:
                errs.append(f"external_refs[{i}].source_class invalid")
    if not isinstance(bundle.get("counterevidence"), list) or not bundle.get("counterevidence"):
        errs.append("ResearchBundle.counterevidence must be non-empty (explicitly record none)")
    if not isinstance(bundle.get("sbb_decisions"), list):
        errs.append("ResearchBundle.sbb_decisions must be a list")
    if not isinstance(bundle.get("findings"), list) or not bundle.get("findings"):
        errs.append("ResearchBundle.findings must be non-empty")
    return errs


def validate_acceptance_contract(ac: Any, card_type: str) -> list[str]:
    errs = []
    if not isinstance(ac, dict):
        return ["acceptance_contract must be object"]
    for k in ("outputs", "oracle", "negative_controls", "sample", "freshness", "evidence_required"):
        if k not in ac:
            errs.append(f"acceptance_contract missing {k}")
    if not isinstance(ac.get("outputs"), list) or not ac.get("outputs"):
        errs.append("acceptance_contract.outputs must be non-empty list")
    oracle = ac.get("oracle")
    if not isinstance(oracle, dict):
        errs.append("acceptance_contract.oracle must be object")
    else:
        if not _nonempty(oracle.get("kind")):
            errs.append("acceptance_contract.oracle.kind missing")
        if "command" not in oracle:
            errs.append("acceptance_contract.oracle.command missing")
        if "expected" not in oracle:
            errs.append("acceptance_contract.oracle.expected missing")
    neg = ac.get("negative_controls")
    if not isinstance(neg, list) or not neg:
        errs.append("acceptance_contract.negative_controls must be non-empty")
    if not isinstance(ac.get("evidence_required"), (bool, list)):
        errs.append("acceptance_contract.evidence_required must be bool/list")
    return errs


def validate_card_contract(card: Any, *, research_whitelist: set[str] | None = None,
                           board_id: str | None = None) -> list[str]:
    errs: list[str] = []
    if not isinstance(card, dict):
        return ["CardContract must be object"]
    # status is forbidden on writable contract (any status containing ACCEPTED or any status at all)
    if "status" in card:
        errs.append("CARD_STATUS_FORBIDDEN: card contract must not carry status")
    if isinstance(card.get("status"), str) and card.get("status", "").upper() == "ACCEPTED":
        errs.append("CARD_STATUS_ACCEPTED_FORBIDDEN")
    req = ("card_id", "board_id", "contract_version", "card_type", "title", "outcome",
           "intent_refs", "research_refs", "depends_on", "write_scope", "forbidden_scope",
           "authorization_shape", "budget", "acceptance_contract", "risk_tier",
           "independence_requirement", "stop_conditions", "max_attempts", "deadline",
           "rollback_plan")
    for k in req:
        if k not in card:
            errs.append(f"CardContract missing {k}")
    if card.get("card_type") not in CARD_TYPES:
        errs.append(f"card_type invalid: {card.get('card_type')!r}")
    if board_id and card.get("board_id") and card["board_id"] != board_id:
        errs.append("card.board_id mismatch board")
    if not _nonempty(card.get("outcome")):
        errs.append("outcome must be single verifiable non-empty string")
    errs += validate_intent_refs(card.get("intent_refs"))
    rr = card.get("research_refs")
    if not isinstance(rr, list) or not rr:
        errs.append("research_refs must be non-empty")
    elif research_whitelist is not None:
        for rid in rr:
            if rid not in research_whitelist:
                errs.append(f"research_ref not in whitelist: {rid}")
    if not isinstance(card.get("depends_on"), list):
        errs.append("depends_on must be list")
    for k in ("write_scope", "forbidden_scope"):
        if not isinstance(card.get(k), list):
            errs.append(f"{k} must be list")
    auth = card.get("authorization_shape")
    if auth not in AUTH_SHAPES:
        errs.append(f"authorization_shape invalid: {auth!r}")
    if auth == "GATE_REQUIRED":
        if card.get("card_type") == "TRUE_GATE":
            errs.append("TRUE_GATE card cannot itself require a gate (gate_ref must be separate)")
        if not _nonempty(card.get("gate_ref")):
            errs.append("GATE_REQUIRED missing gate_ref")
    if card.get("card_type") == "TRUE_GATE":
        if card.get("depends_on"):
            errs.append("TRUE_GATE card must not depend on work (it is a separate non-claimable card)")
        if card.get("write_scope"):
            errs.append("TRUE_GATE card must have empty write_scope (no side effect by worker)")
    budget = card.get("budget")
    if not isinstance(budget, dict):
        errs.append("budget must be object")
    else:
        for k in ("unit", "limit", "reserve"):
            if k not in budget:
                errs.append(f"budget missing {k}")
    errs += validate_acceptance_contract(card.get("acceptance_contract"), str(card.get("card_type")))
    if card.get("risk_tier") not in RISK_TIERS:
        errs.append(f"risk_tier invalid: {card.get('risk_tier')!r}")
    if card.get("independence_requirement") not in INDEPENDENCE_LEVELS:
        errs.append(f"independence_requirement invalid: {card.get('independence_requirement')!r}")
    if not isinstance(card.get("stop_conditions"), list) or not card.get("stop_conditions"):
        errs.append("stop_conditions must be non-empty list")
    ma = card.get("max_attempts")
    if not isinstance(ma, int) or isinstance(ma, bool) or ma < 1:
        errs.append("max_attempts must be positive int")
    if not _nonempty(card.get("deadline")):
        errs.append("deadline required")
    if not _nonempty(card.get("rollback_plan")):
        errs.append("rollback_plan required")
    # write scope cannot include critical roots (AES/gen1/research)
    for ws in card.get("write_scope", []) if isinstance(card.get("write_scope"), list) else []:
        s = str(ws).lower()
        if any(x in s for x in ("aes_workspace", "gen1/", "research/", ":\\")):
            errs.append(f"write_scope escapes gen2 sandbox: {ws}")
    return errs


def compute_contract_digest(card: dict) -> str:
    c = copy.deepcopy(card)
    c.pop("status", None)
    return digest_obj(c)


def find_cycle(nodes: list[str], edges: dict[str, list[str]]) -> list[str] | None:
    color: dict[str, int] = {}
    stack: list[str] = []

    def dfs(u: str) -> list[str] | None:
        color[u] = 1
        stack.append(u)
        for v in edges.get(u, []) or []:
            if v not in edges:
                return None
            if color.get(v, 0) == 1:
                return stack[stack.index(v):] + [v]
            if color.get(v, 0) == 0:
                cyc = dfs(v)
                if cyc:
                    return cyc
        stack.pop()
        color[u] = 2
        return None

    for n in nodes:
        if color.get(n, 0) == 0:
            cyc = dfs(n)
            if cyc:
                return cyc
    return None


def check_write_scope_disjoint(cards: list[dict]) -> list[str]:
    errs = []
    owners: dict[str, str] = {}
    for c in cards:
        if c.get("card_type") == "TRUE_GATE":
            continue
        for ws in c.get("write_scope", []) or []:
            key = str(ws).replace("\\", "/").rstrip("/").lower()
            if key in owners and owners[key] != c.get("card_id"):
                errs.append(f"write_scope overlap: {ws!r} by {owners[key]} and {c.get('card_id')}")
            owners[key] = str(c.get("card_id"))
    return errs


def validate_board_manifest(manifest: Any, policy_pack: dict | None = None) -> list[str]:
    errs = []
    if not isinstance(manifest, dict):
        return ["BoardManifest must be object"]
    for k in ("board_id", "owner_acceptance", "domain_policy_pack", "true_gate_table", "shadow_exit_policy"):
        if k not in manifest:
            errs.append(f"BoardManifest missing {k}")
    if manifest.get("owner_acceptance") != "PAVE-DECISION-RECORD/1":
        errs.append("owner_acceptance must be PAVE-DECISION-RECORD/1")
    dpp = manifest.get("domain_policy_pack")
    if not isinstance(dpp, dict) or not all(_nonempty(dpp.get(k)) for k in ("id", "version", "digest")):
        errs.append("domain_policy_pack requires id/version/digest")
    else:
        if not is_hex64(dpp.get("digest")):
            errs.append("domain_policy_pack.digest must be 64-hex")
        if policy_pack and policy_pack.get("digest") and dpp.get("digest") != policy_pack.get("digest"):
            errs.append("domain_policy_pack digest mismatch policy pack")
    table = manifest.get("true_gate_table")
    if not isinstance(table, list):
        errs.append("true_gate_table must be a list (empty list is a formal declaration)")
    else:
        seen = set()
        for i, g in enumerate(table):
            if not isinstance(g, dict):
                errs.append(f"true_gate_table[{i}] must be object")
                continue
            for k in ("gate_id", "action_class", "scope", "owner_action"):
                if not _nonempty(g.get(k)):
                    errs.append(f"true_gate_table[{i}].{k} missing")
            if g.get("gate_id") in seen:
                errs.append(f"duplicate gate_id {g.get('gate_id')}")
            seen.add(g.get("gate_id"))
            ac = g.get("action_class")
            if ac not in GATE_CATEGORIES:
                errs.append(f"true_gate_table[{i}] action_class not in core six: {ac!r}")
    sep = manifest.get("shadow_exit_policy")
    if not isinstance(sep, dict) or not _nonempty(sep.get("policy_id")) or not is_hex64(sep.get("digest")):
        errs.append("shadow_exit_policy requires policy_id + 64-hex digest")
    return errs


def validate_gate_decision(decision: Any) -> list[str]:
    errs = []
    if not isinstance(decision, dict):
        return ["GateDecision must be object"]
    for k in ("gate_id", "gate_version", "board_id", "action_digest", "decision",
              "decided_by", "decided_at", "nonce", "auth_receipt"):
        if k not in decision:
            errs.append(f"GateDecision missing {k}")
    if not is_hex64(decision.get("action_digest")):
        errs.append("GateDecision.action_digest must be 64-hex")
    if decision.get("decision") not in ("ACCEPT", "REJECT"):
        errs.append("GateDecision.decision must be ACCEPT|REJECT")
    if decision.get("decided_by") != "OWNER_PRINCIPAL":
        errs.append("GateDecision.decided_by must be OWNER_PRINCIPAL")
    ar = decision.get("auth_receipt")
    if not isinstance(ar, dict) or not _nonempty(ar.get("receipt_type")):
        errs.append("GateDecision.auth_receipt required (trusted entry receipt)")
    return errs


def validate_evidence_binding(binding: Any) -> list[str]:
    errs = []
    if not isinstance(binding, dict):
        return ["EvidenceBinding must be object"]
    for k in ("binding_id", "card_id", "subject_digest", "oracle_id", "oracle_version",
              "tool_versions", "source_refs", "source_as_of", "ttl_seconds", "binding_digest"):
        if k not in binding:
            errs.append(f"EvidenceBinding missing {k}")
    if not is_hex64(binding.get("subject_digest")):
        errs.append("subject_digest must be 64-hex")
    if not isinstance(binding.get("tool_versions"), dict):
        errs.append("tool_versions must be object")
    if not isinstance(binding.get("ttl_seconds"), int) or binding.get("ttl_seconds", 0) <= 0:
        errs.append("ttl_seconds must be positive int")
    body = {k: v for k, v in binding.items() if k != "binding_digest"}
    if binding.get("binding_digest") and binding.get("binding_digest") != digest_obj(body):
        errs.append("binding_digest mismatch")
    return errs


def validate_reconciliation_receipt(receipt: Any) -> list[str]:
    errs = []
    if not isinstance(receipt, dict):
        return ["ReconciliationReceipt must be object"]
    for k in ("receipt_id", "board_id", "card_id", "attempt_no", "executor_id",
              "reconciler_id", "executor_model", "reconciler_model", "same_model",
              "fresh_context", "calibration_id", "calibration_status",
              "independence_level", "allowed_risk_ceiling", "verdict", "subject_digest",
              "artifact_hashes", "oracle_raw_output", "receipt_digest"):
        if k not in receipt:
            errs.append(f"ReconciliationReceipt missing {k}")
    if receipt.get("independence_level") not in INDEPENDENCE_LEVELS:
        errs.append("independence_level invalid")
    if receipt.get("verdict") not in ("ACCEPT", "REWORK", "REJECT", "UNKNOWN"):
        errs.append("verdict invalid")
    if receipt.get("reconciler_id") == receipt.get("executor_id"):
        errs.append("RECONCILER_IS_EXECUTOR: reconciler must differ from executor")
    if not isinstance(receipt.get("fresh_context"), bool):
        errs.append("fresh_context must be bool")
    body = {k: v for k, v in receipt.items() if k != "receipt_digest"}
    if receipt.get("receipt_digest") and receipt.get("receipt_digest") != digest_obj(body):
        errs.append("receipt_digest mismatch")
    return errs


def validate_board_event(ev: Any) -> list[str]:
    errs = []
    if not isinstance(ev, dict):
        return ["BoardEvent must be object"]
    for k in ("event_id", "board_id", "seq", "event_type", "occurred_at",
              "actor_role", "actor_ref", "payload", "prev_event_digest", "event_digest"):
        if k not in ev:
            errs.append(f"BoardEvent missing {k}")
    if ev.get("event_type") not in EVENT_TYPES:
        errs.append(f"unknown event_type {ev.get('event_type')!r}")
    if not isinstance(ev.get("seq"), int) or ev.get("seq", 0) < 1:
        errs.append("seq must be >=1 int")
    body = {k: v for k, v in ev.items() if k != "event_digest"}
    if ev.get("event_digest") and ev.get("event_digest") != digest_obj(body):
        errs.append("event_digest mismatch")
    return errs


def validate_activation_decision(dec: Any) -> list[str]:
    errs = []
    if not isinstance(dec, dict):
        return ["ActivationDecision must be object"]
    for k in ("decision_type", "transition", "policy_id", "policy_digest", "decided_by",
              "decided_at", "nonce", "auth_receipt"):
        if k not in dec:
            errs.append(f"ActivationDecision missing {k}")
    if dec.get("decision_type") != "ActivationDecision":
        errs.append("decision_type must be ActivationDecision")
    if dec.get("transition") not in ("S0_TO_S1", "S1_TO_S2"):
        errs.append("transition must be S0_TO_S1|S1_TO_S2")
    if dec.get("decided_by") != "OWNER_PRINCIPAL":
        errs.append("decided_by must be OWNER_PRINCIPAL")
    return errs


def validate_board_draft(draft: Any, research_bundles: dict[str, dict] | None = None,
                         policy_pack: dict | None = None) -> list[str]:
    """R7 pre-acceptance audit. Returns list of blocking errors (empty == PASS)."""
    errs: list[str] = []
    if not isinstance(draft, dict):
        return ["BoardDraft must be object"]
    board_id = draft.get("board_id")
    cards = draft.get("cards")
    manifest = draft.get("manifest")
    if not _nonempty(board_id):
        errs.append("board_id missing")
    if not isinstance(cards, list) or not cards:
        errs.append("cards must be non-empty list")
        cards = []
    errs += validate_board_manifest(manifest, policy_pack)
    if isinstance(manifest, dict) and manifest.get("board_id") != board_id:
        errs.append("manifest.board_id mismatch")
    whitelist = set(research_bundles.keys()) if research_bundles is not None else None
    seen = set()
    for c in cards:
        if not isinstance(c, dict):
            errs.append("card must be object")
            continue
        cid = c.get("card_id")
        if cid in seen:
            errs.append(f"duplicate card_id {cid}")
        seen.add(cid)
        errs += validate_card_contract(c, research_whitelist=whitelist, board_id=board_id)
    ids = [c.get("card_id") for c in cards if isinstance(c, dict)]
    edges = {c.get("card_id"): list(c.get("depends_on", []) or []) for c in cards if isinstance(c, dict)}
    for cid, deps in edges.items():
        for d in deps:
            if d not in ids:
                errs.append(f"card {cid} depends_on unknown card {d}")
    cyc = find_cycle(ids, edges)
    if cyc:
        errs.append(f"DAG cycle detected: {cyc}")
    errs += check_write_scope_disjoint(cards)
    # gate refs exist and are TRUE_GATE
    by_id = {c.get("card_id"): c for c in cards if isinstance(c, dict)}
    for c in cards:
        if not isinstance(c, dict):
            continue
        if c.get("authorization_shape") == "GATE_REQUIRED":
            g = by_id.get(c.get("gate_ref"))
            if g is None or g.get("card_type") != "TRUE_GATE":
                errs.append(f"card {c.get('card_id')} gate_ref must point to TRUE_GATE card")
        if c.get("card_type") == "TRUE_GATE":
            if c.get("write_scope"):
                errs.append(f"TRUE_GATE {c.get('card_id')} must not have write_scope")
            ac = c.get("acceptance_contract", {})
            if not isinstance(ac, dict) or not ac.get("outputs"):
                errs.append(f"TRUE_GATE {c.get('card_id')} missing prepare evidence outputs")
    # terminal cards (no dependents) must have oracle + negative controls
    parents = set()
    for deps in edges.values():
        parents.update(deps)
    for c in cards:
        if not isinstance(c, dict) or c.get("card_type") == "TRUE_GATE":
            continue
        if c.get("card_id") not in parents:
            ac = c.get("acceptance_contract", {})
            if not isinstance(ac, dict) or not ac.get("oracle") or not ac.get("negative_controls"):
                errs.append(f"terminal card {c.get('card_id')} lacks oracle/negative controls")
    # manifest gate table must cover gates declared in cards
    declared_gates = set()
    for c in cards:
        if isinstance(c, dict) and c.get("card_type") == "TRUE_GATE":
            declared_gates.add(c.get("card_id"))
    table_gates = {g.get("gate_id") for g in (manifest or {}).get("true_gate_table", []) if isinstance(g, dict)}
    for gid in declared_gates:
        if gid not in table_gates:
            errs.append(f"TRUE_GATE card {gid} not declared in manifest.true_gate_table")
    # required shadow criteria and policy pack digest
    if not isinstance(draft.get("shadow_criteria"), dict) or not draft.get("shadow_criteria"):
        errs.append("shadow_criteria required in BoardDraft")
    return errs


class ResearchBundleError(BoardRefusal):
    pass
