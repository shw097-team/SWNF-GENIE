# -*- coding: utf-8 -*-
"""Research-first BoardCompiler (board.compile@v1): R0-R7 pre-acceptance compile.

Includes the nine-dimension baseline contract: missing/failed baseline yields a
STRUCTURED_RETURN with zero dispatch (policy source 2026-12-29).
"""
from __future__ import annotations
import copy
from typing import Any
from . import trigger as trigger_mod
from .contracts.common import (BoardRefusal, POLICY_SOURCE_DATE, digest_obj, sha256_text, refuse)
from .contracts.models import (validate_research_bundle, validate_board_draft, derive_risk_tier,
                               validate_board_manifest, GATE_CATEGORIES, UNKNOWN_RISK)
from .contracts.baseline import validate_baseline, structured_return_slip

FINDING_SINGLE_SOURCE = "SUPPORTED_SINGLE_SOURCE"


def _mk_true_gate_card(board_id: str, gate_id: str, action_class: str, scope: str,
                       research_refs: list[str], intent_refs: list[dict], rubric: dict) -> dict:
    return {
        "card_id": gate_id, "board_id": board_id, "contract_version": "v1",
        "card_type": "TRUE_GATE", "title": f"TRUE_GATE: {action_class}",
        "outcome": f"Owner fresh decision on {action_class} action within scope: {scope}",
        "intent_refs": intent_refs, "research_refs": research_refs,
        "depends_on": [], "write_scope": [], "forbidden_scope": ["external_effect", "payment", "publication"],
        "authorization_shape": "READ_ONLY", "budget": {"unit": "owner_decision", "limit": 1, "reserve": 0},
        "acceptance_contract": {
            "outputs": ["gate-evidence-payload", "gate-decision-receipt"],
            "oracle": {"kind": "gate_receipt_check", "command": "check_gate_receipt", "expected": "OWNER_PRINCIPAL fresh ACCEPT"},
            "negative_controls": ["missing_decision_must_not_accept", "replayed_receipt_must_reject"],
            "sample": 1, "freshness": "payload-bound, single-use", "evidence_required": True,
        },
        "risk_tier": "HIGH", "independence_requirement": "OWNER",
        "stop_conditions": ["gate_rejected", "gate_expired", "owner_stop"],
        "max_attempts": 1, "deadline": "owner_decided", "rollback_plan": "no side effect; request new payload version",
        "gate_action_class": action_class, "gate_scope": scope, "priority": rubric.get("priority", 0),
    }


class BoardCompiler:
    def __init__(self, policy_pack: dict, shadow_policy_digest: str):
        self.policy_pack = policy_pack
        self.shadow_policy_digest = shadow_policy_digest

    def _baseline_gate(self, baseline_receipt: dict | None) -> tuple[bool, list[str], dict | None]:
        errs = validate_baseline(baseline_receipt)
        if not errs:
            return True, [], {"digest": digest_obj(baseline_receipt), "result": baseline_receipt.get("result"),
                              "dim_count": len(baseline_receipt.get("dimensions", []))}
        return False, errs, None

    def compile(self, request: dict, facts: dict, research_bundles: list[dict],
                draft_spec: dict) -> dict:
        request_id = str(request.get("request_id") or draft_spec.get("request_id") or "REQ-UNKNOWN")
        # 1. Trigger (mechanical receipt; no receipt no NO_BOARD)
        trig = trigger_mod.evaluate(facts, request_id, request.get("evidence_refs"))
        if trig["outcome"] == "BLOCKED_INTENT_CONFLICT":
            return {"status": "BLOCKED_INTENT_CONFLICT", "trigger": trig, "dispatch_count": 0}
        if trig["outcome"] == "NO_BOARD":
            return {"status": "NO_BOARD", "trigger": trig, "dispatch_count": 0}

        # 2. Nine-dimension baseline gate: missing -> STRUCTURED_RETURN, zero dispatch
        baseline = draft_spec.get("baseline_receipt") or request.get("baseline_receipt")
        ok, berrs, binfo = self._baseline_gate(baseline)
        if not ok:
            return {
                "status": "STRUCTURED_RETURN",
                "code": "BASELINE_INCOMPLETE",
                "policy_source": POLICY_SOURCE_DATE,
                "return_slip": structured_return_slip(baseline),
                "baseline_errors": berrs,
                "trigger": trig,
                "dispatch_count": 0,
                "code_written": 0,
            }

        # 3. Research-first R1: validate bundles, build whitelist
        if not isinstance(research_bundles, list) or not research_bundles:
            return {"status": "COMPILE_BLOCKED", "code": "RESEARCH_REQUIRED",
                    "reason": "OPEN_BOARD requires at least one ResearchBundle",
                    "policy_source": POLICY_SOURCE_DATE, "trigger": trig, "dispatch_count": 0}
        bundle_errors: list[str] = []
        whitelist: dict[str, dict] = {}
        for rb in research_bundles:
            if not isinstance(rb, dict):
                bundle_errors.append("ResearchBundle must be object")
                continue
            errs = validate_research_bundle(rb)
            if errs:
                bundle_errors.extend([f"{rb.get('bundle_id', '?')}: {e}" for e in errs])
            bid = rb.get("bundle_id")
            if bid in whitelist:
                bundle_errors.append(f"duplicate ResearchBundle id {bid}")
            whitelist[bid] = rb
            # label findings single-source when evidence insufficient
        if bundle_errors:
            return {"status": "COMPILE_BLOCKED", "code": "RESEARCH_BUNDLE_INVALID",
                    "errors": bundle_errors, "policy_source": POLICY_SOURCE_DATE,
                    "trigger": trig, "dispatch_count": 0}
        for rb in whitelist.values():
            has_primary = any(e.get("source_class") in ("VENDOR_DOC", "INDEPENDENT_RESEARCH", "PLATFORM_META")
                              for e in rb.get("external_refs", []))
            has_independent = any(e.get("source_class") == "INDEPENDENT_RESEARCH" for e in rb.get("external_refs", []))
            if not (has_primary and has_independent and rb.get("counterevidence")):
                for fnd in rb.get("findings", []):
                    if isinstance(fnd, dict):
                        fnd.setdefault("evidence_strength", FINDING_SINGLE_SOURCE)

        # 4. Build cards + compiler-owned risk tier and true-gate extraction
        board_id = str(draft_spec.get("board_id") or ("B-" + sha256_text(request_id)[:8]))
        cards = copy.deepcopy(draft_spec.get("cards") or [])
        if not cards:
            return {"status": "COMPILE_BLOCKED", "code": "NO_CARDS", "trigger": trig,
                    "policy_source": POLICY_SOURCE_DATE, "dispatch_count": 0}
        manifest = copy.deepcopy(draft_spec.get("manifest") or {})
        manifest.setdefault("board_id", board_id)
        manifest["owner_acceptance"] = "PAVE-DECISION-RECORD/1"
        manifest["domain_policy_pack"] = {
            "id": self.policy_pack.get("policy_id", "domain-policy-core6/1"),
            "version": self.policy_pack.get("version", "1.0.0"),
            "digest": self.policy_pack["digest"],
        }
        manifest["shadow_exit_policy"] = {"policy_id": "SHADOW-BOARD/1", "digest": self.shadow_policy_digest}
        manifest.setdefault("true_gate_table", [])
        manifest["nine_dim_baseline_digest"] = binfo["digest"]
        gate_table = manifest["true_gate_table"]
        known_gate_classes = set(self.policy_pack.get("known_action_classes", GATE_CATEGORIES)) | set(GATE_CATEGORIES)

        by_id = {c.get("card_id"): c for c in cards if isinstance(c, dict)}
        auto_n = 0
        # Detect unknown-risk action classes anywhere -> fail-closed
        for c in cards:
            if not isinstance(c, dict):
                continue
            c["board_id"] = board_id
            acs = c.pop("action_classes", None)
            single_ac = c.pop("action_class", None)
            if acs is None and single_ac:
                acs = [single_ac]
            if acs is None:
                # infer from auth shape
                if c.get("card_type") == "TRUE_GATE":
                    acs = [c.get("gate_action_class")] if c.get("gate_action_class") else []
                elif c.get("authorization_shape") == "READ_ONLY":
                    acs = ["read_only"]
                elif c.get("authorization_shape") == "GATE_REQUIRED":
                    acs = [c.get("gate_action_class") or "scope_budget_expansion"]
                else:
                    acs = ["local_reversible_write"]
            for ac in acs:
                if ac not in known_gate_classes and ac not in ("read_only", "local_reversible_write"):
                    return {"status": "UNKNOWN_RISK_BLOCKED", "code": "UNKNOWN_RISK",
                            "action_class": ac, "card_id": c.get("card_id"),
                            "fail_closed": True, "gate_addendum_required": True,
                            "dispatch_count": 0, "trigger": trig,
                            "policy_source": POLICY_SOURCE_DATE}
            # Compiler owns risk tier (worker cannot self-fill low)
            c["risk_tier"] = derive_risk_tier([a for a in acs if a])
            c["_compiler_action_classes"] = [a for a in acs if a]
            # R5 true gate extraction for any action hitting core six policy
            for ac in acs:
                if ac in GATE_CATEGORIES:
                    gate_id = c.get("gate_ref")
                    if c.get("card_type") == "TRUE_GATE":
                        continue  # the gate itself
                    if not gate_id or gate_id not in by_id or by_id[gate_id].get("card_type") != "TRUE_GATE":
                        auto_n += 1
                        gate_id = f"G-{board_id}-{auto_n:02d}"
                        gcard = _mk_true_gate_card(board_id, gate_id, ac, f"card {c.get('card_id')} scope",
                                                   list(c.get("research_refs") or []),
                                                   copy.deepcopy(c.get("intent_refs") or []),
                                                   {"priority": c.get("priority", 0)})
                        cards.append(gcard)
                        by_id[gate_id] = gcard
                    c["authorization_shape"] = "GATE_REQUIRED"
                    c["gate_ref"] = gate_id
                    c["gate_action_class"] = ac
                    deps = list(c.get("depends_on") or [])
                    if gate_id not in deps:
                        deps.append(gate_id)
                    c["depends_on"] = deps
        # Clean compiler internal audit keys before contract validation/digest
        for c in cards:
            c.pop("_compiler_action_classes", None)

        # Auto-fill true_gate_table from TRUE_GATE cards if declarations carry action class/scope
        table_ids = {g.get("gate_id") for g in gate_table if isinstance(g, dict)}
        for c in cards:
            if c.get("card_type") == "TRUE_GATE" and c.get("card_id") not in table_ids:
                ac = c.get("gate_action_class")
                if ac in GATE_CATEGORIES:
                    gate_table.append({"gate_id": c["card_id"], "action_class": ac,
                                       "scope": c.get("gate_scope", "defined by card contract"),
                                       "owner_action": "accept_or_reject"})
                    table_ids.add(c["card_id"])
        manifest["true_gate_table"] = gate_table

        # 5. Research refs whitelist check + R7 pre-acceptance audit
        for c in cards:
            for rid in c.get("research_refs", []) or []:
                if rid not in whitelist:
                    return {"status": "COMPILE_BLOCKED", "code": "RESEARCH_REF_NOT_WHITELISTED",
                            "card_id": c.get("card_id"), "research_ref": rid,
                            "policy_source": POLICY_SOURCE_DATE, "trigger": trig, "dispatch_count": 0}

        draft = {
            "board_id": board_id,
            "state": "DRAFT",
            "manifest": manifest,
            "cards": cards,
            "research_bundles": {k: v for k, v in whitelist.items()},
            "shadow_criteria": copy.deepcopy(draft_spec.get("shadow_criteria") or {
                "stage": "S0", "dispatch_effect": 0, "stop_condition": "owner_stop_or_revoke",
                "pre_registered_policy": "SHADOW-BOARD/1",
            }),
            "policy_pack_digest": self.policy_pack["digest"],
            "nine_dim_baseline_digest": binfo["digest"],
            "baseline": baseline,
            "trigger": trig,
            "request": {"request_id": request_id,
                        "raw_intent": request.get("raw_intent", ""),
                        "non_goals": list(request.get("non_goals") or [])},
            "policy_source": POLICY_SOURCE_DATE,
        }
        # board_digest covers all semantic draft content (before audit metadata)
        draft["board_digest"] = digest_obj({k: draft[k] for k in (
            "board_id", "manifest", "cards", "shadow_criteria", "policy_pack_digest",
            "nine_dim_baseline_digest", "request", "trigger")})
        errors = validate_board_draft(draft, whitelist, self.policy_pack)
        if errors:
            return {"status": "AUDIT_FAILED", "code": "PRE_ACCEPTANCE_AUDIT_FAILED",
                    "blocking_errors": errors, "board_id": board_id, "trigger": trig,
                    "policy_source": POLICY_SOURCE_DATE, "dispatch_count": 0}
        draft["state"] = "AUDITED"
        draft["status"] = "AUDITED"
        draft["audit"] = {
            "passed": True, "blocking_count": 0,
            "checks": ["acyclic_dag", "card_contracts", "write_scope_disjoint",
                       "terminal_oracle", "gate_table_complete", "research_whitelist",
                       "nine_dim_baseline_pinned", "shadow_criteria"],
            "audit_version": "board.audit@v1",
        }
        draft["dispatch_count"] = 0
        return draft
