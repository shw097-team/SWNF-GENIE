"""PAVE full form — intent, decision, lease, grant, two-point intercept, ERC."""

from __future__ import annotations

import ast
import copy
from typing import Any

from .common import TypedRefusal, canonical_json, now_utc, sha256_json

ERC_STATES = ("ACCEPTED", "REJECTED", "PENDING", "UNKNOWN")
LEASE_DIMS = ("budget_paper_units", "expiry_steps", "delegation_depth")


def _require(cond: bool, code: str, detail: str = "") -> None:
    if not cond:
        raise TypedRefusal(code, detail)


def compile_intent_card(
    card_id: str,
    intent_binding_id: str,
    intent_verbatim: str,
    scope: dict,
    acceptance_definition: dict,
    budget: dict,
) -> dict:
    """Compile an Owner intent card. Refuses empty/ambiguous intent inputs."""
    _require(isinstance(card_id, str) and bool(card_id.strip()), "INTENT_CARD_ID_REQUIRED")
    _require(isinstance(intent_verbatim, str) and len(intent_verbatim.strip()) >= 4, "INTENT_VERBATIM_REQUIRED")
    _require(isinstance(scope, dict) and bool(scope.get("in_scope")), "INTENT_SCOPE_REQUIRED")
    _require(isinstance(scope.get("out_of_scope"), list), "INTENT_OUT_OF_SCOPE_REQUIRED")
    crit = acceptance_definition.get("criteria") if isinstance(acceptance_definition, dict) else None
    _require(isinstance(crit, list) and len(crit) > 0, "ACCEPTANCE_CRITERIA_REQUIRED")
    _require(isinstance(budget, dict) and "unit_limit" in budget, "BUDGET_UNIT_LIMIT_REQUIRED")
    for k in ("real_cost", "real_spend"):
        if k in budget:
            _require(budget[k] == 0, "REAL_SPEND_FORBIDDEN", f"{k}={budget[k]}")
    card = {
        "schema": "GENIEFULL-PAVE-INTENT-CARD/1",
        "card_id": card_id,
        "intent_binding_id": intent_binding_id,
        "intent_verbatim": intent_verbatim,
        "scope": scope,
        "acceptance_definition": acceptance_definition,
        "budget": budget,
        "claim_ceiling": "TEST_ENV_ONLY",
        "created_at_utc": now_utc(),
    }
    card["digest"] = "sha256:" + sha256_json({k: v for k, v in card.items() if k != "digest"})
    return card


def make_decision_record(
    decision_id: str,
    card: dict,
    chosen_option: str | None,
    rationale: str,
    memory_manifest: dict | None = None,
    no_deal: bool = False,
) -> dict:
    """Record a decision against an intent card; supports explicit NO_DEAL."""
    _require(isinstance(card, dict) and card.get("digest"), "INTENT_CARD_DIGEST_REQUIRED")
    _require(bool(decision_id), "DECISION_ID_REQUIRED")
    if no_deal:
        _require(chosen_option is None, "NO_DEAL_MUST_NOT_CHOOSE_OPTION")
    else:
        _require(isinstance(chosen_option, str) and bool(chosen_option.strip()), "CHOSEN_OPTION_REQUIRED")
    rec = {
        "schema": "GENIEFULL-PAVE-DECISION/1",
        "decision_id": decision_id,
        "card_id": card.get("card_id"),
        "card_digest": card["digest"],
        "chosen_option": chosen_option,
        "no_deal": bool(no_deal),
        "rationale": rationale,
        "memory_manifest_digest": (memory_manifest or {}).get("digest"),
        "claim_ceiling": "TEST_ENV_ONLY",
        "created_at_utc": now_utc(),
    }
    rec["digest"] = "sha256:" + sha256_json({k: v for k, v in rec.items() if k != "digest"})
    return rec


def issue_lease(
    lease_id: str,
    seat_id: str,
    capabilities: list[str],
    allowed_paper_actions: list[str],
    parent_dimensions: dict | None,
    budget_paper_units: int,
    expiry_steps: int,
    delegation_depth: int,
    parent_digest: str | None = None,
) -> dict:
    """Issue a lease; dimensions may only shrink relative to parent."""
    _require(isinstance(lease_id, str) and bool(lease_id), "LEASE_ID_REQUIRED")
    _require(isinstance(seat_id, str) and bool(seat_id), "SEAT_ID_REQUIRED")
    _require(isinstance(budget_paper_units, int) and budget_paper_units >= 0, "LEASE_BUDGET_INVALID")
    _require(isinstance(expiry_steps, int) and expiry_steps > 0, "LEASE_EXPIRY_INVALID")
    _require(isinstance(delegation_depth, int) and delegation_depth >= 0, "LEASE_DEPTH_INVALID")
    if parent_dimensions is not None:
        for dim, val in (
            ("budget_paper_units", budget_paper_units),
            ("expiry_steps", expiry_steps),
            ("delegation_depth", delegation_depth),
        ):
            pv = parent_dimensions.get(dim)
            if pv is not None and val > pv:
                raise TypedRefusal("LEASE_AMPLIFICATION_REFUSED", f"{dim} child={val} parent={pv}")
    lease = {
        "schema": "GENIEFULL-PAVE-LEASE/1",
        "lease_id": lease_id,
        "seat_id": seat_id,
        "capabilities": list(capabilities),
        "allowed_paper_actions": list(allowed_paper_actions),
        "parent_dimensions": copy.deepcopy(parent_dimensions),
        "parent_digest": parent_digest,
        "budget_paper_units": budget_paper_units,
        "expiry_steps": expiry_steps,
        "delegation_depth": delegation_depth,
        "claim_ceiling": "TEST_ENV_ONLY",
        "created_at_utc": now_utc(),
    }
    lease["digest"] = "sha256:" + sha256_json({k: v for k, v in lease.items() if k != "digest"})
    return lease


def delegate_lease(parent: dict, lease_id: str, seat_id: str, requested: dict) -> dict:
    """Delegate a child lease. Depth strictly decreases; dimensions may not grow."""
    depth = int(parent.get("delegation_depth", 0))
    if depth <= 0:
        raise TypedRefusal("DELEGATION_DEPTH_EXHAUSTED", f"parent lease {parent.get('lease_id')}")
    dims = {k: parent[k] for k in LEASE_DIMS if k in parent}
    child = dict(requested)
    child["delegation_depth"] = depth - 1
    for k in ("budget_paper_units", "expiry_steps"):
        if k in child and child[k] > dims.get(k, 0):
            raise TypedRefusal("LEASE_AMPLIFICATION_REFUSED", f"{k} child={child[k]} parent={dims.get(k)}")
    return issue_lease(
        lease_id=lease_id,
        seat_id=seat_id,
        capabilities=child.get("capabilities", parent.get("capabilities", [])),
        allowed_paper_actions=child.get("allowed_paper_actions", parent.get("allowed_paper_actions", [])),
        parent_dimensions=dims,
        budget_paper_units=child.get("budget_paper_units", dims.get("budget_paper_units", 0)),
        expiry_steps=child.get("expiry_steps", dims.get("expiry_steps", 1)),
        delegation_depth=child["delegation_depth"],
        parent_digest=parent.get("digest"),
    )


def grant_intersection(
    action: str,
    card: dict,
    lease: dict,
    policy_ceiling: Any = "ALLOW",
    unit_contract: Any = "ALLOW",
    capability: Any = "ALLOW",
    budget: Any = "ALLOW",
    intent_scope: Any = "ALLOW",
) -> dict:
    """Five-gate intersection; explicit DENY wins; anything not ALLOW is denied."""
    gates = {
        "intent_scope": intent_scope,
        "policy_ceiling": policy_ceiling,
        "unit_contract": unit_contract,
        "capability": capability,
        "budget": budget,
    }
    norm = {}
    for k, v in gates.items():
        if isinstance(v, bool):
            norm[k] = "ALLOW" if v else "DENY"
        else:
            norm[k] = str(v).upper()
    denies = [k for k, v in norm.items() if v == "DENY"]
    not_allow = [k for k, v in norm.items() if v != "ALLOW"]
    allowed = not denies and not not_allow
    reasons = []
    if denies:
        reasons.append("EXPLICIT_DENY:" + ",".join(sorted(denies)))
    reasons += [f"NOT_ALLOW:{k}={norm[k]}" for k in not_allow if k not in denies]
    if allowed and action not in (lease.get("allowed_paper_actions") or []):
        allowed = False
        reasons.append("ACTION_NOT_IN_LEASE")
    if allowed and lease.get("expiry_steps", 0) <= 0:
        allowed = False
        reasons.append("LEASE_EXPIRED")
    if allowed and not card.get("digest"):
        allowed = False
        reasons.append("INTENT_CARD_UNBOUND")
    out = {
        "schema": "GENIEFULL-PAVE-GRANT/1",
        "action": action,
        "decision": "ALLOW" if allowed else "DENY",
        "reasons": reasons,
        "gates": norm,
        "card_digest": card.get("digest"),
        "lease_digest": lease.get("digest"),
        "claim_ceiling": "TEST_ENV_ONLY",
        "created_at_utc": now_utc(),
    }
    out["digest"] = "sha256:" + sha256_json({k: v for k, v in out.items() if k != "digest"})
    return out


def _safe_cel(expr: str, context: dict) -> bool:
    """Evaluate a small CEL-like boolean expression without eval()."""
    tree = ast.parse(expr, mode="eval")
    allowed = (
        ast.Expression, ast.BoolOp, ast.And, ast.Or, ast.UnaryOp, ast.Not,
        ast.Compare, ast.Eq, ast.NotEq, ast.In, ast.NotIn, ast.Name, ast.Load,
        ast.Constant, ast.List, ast.Tuple, ast.Attribute,
    )
    for node in ast.walk(tree):
        if not isinstance(node, allowed):
            raise TypedRefusal("CEL_UNSUPPORTED_EXPRESSION", type(node).__name__)

    def ev(n: ast.AST) -> Any:
        if isinstance(n, ast.Expression):
            return ev(n.body)
        if isinstance(n, ast.Constant):
            return n.value
        if isinstance(n, ast.Name):
            if n.id in ("true", "True"):
                return True
            if n.id in ("false", "False"):
                return False
            return context.get(n.id)
        if isinstance(n, ast.Attribute):
            base = ev(n.value)
            return base.get(n.attr) if isinstance(base, dict) else getattr(base, n.attr)
        if isinstance(n, ast.List):
            return [ev(e) for e in n.elts]
        if isinstance(n, ast.Tuple):
            return tuple(ev(e) for e in n.elts)
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.Not):
            return not bool(ev(n.operand))
        if isinstance(n, ast.BoolOp):
            vals = [ev(v) for v in n.values]
            return all(vals) if isinstance(n.op, ast.And) else any(vals)
        if isinstance(n, ast.Compare):
            left = ev(n.left)
            emit = True
            for op, comp in zip(n.ops, n.comparators):
                right = ev(comp)
                if isinstance(op, ast.Eq):
                    emit = left == right
                elif isinstance(op, ast.NotEq):
                    emit = left != right
                elif isinstance(op, ast.In):
                    emit = left in right
                elif isinstance(op, ast.NotIn):
                    emit = left not in right
                else:
                    raise TypedRefusal("CEL_UNSUPPORTED_OPERATOR", type(op).__name__)
                if not emit:
                    return False
                left = right
            return emit
        raise TypedRefusal("CEL_UNSUPPORTED_EXPRESSION", type(n).__name__)

    return bool(ev(tree))


def two_point_intercept(action: str, table_rules: list[dict], expression: str, context: dict) -> dict:
    """Table + CEL two-point intercept; any deny denies."""
    table_deny, table_allow = [], []
    for rule in table_rules or []:
        field = rule.get("field")
        actual = context.get(field)
        want = rule.get("value")
        op = rule.get("op", "==")
        match = {
            "==": actual == want, "!=": actual != want,
            "in": actual in want if isinstance(want, (list, tuple, set)) else False,
            "not_in": actual not in want if isinstance(want, (list, tuple, set)) else False,
        }.get(op, False)
        if match:
            (table_deny if rule.get("decision", "deny").lower() == "deny" else table_allow).append(rule.get("id", "rule"))
    cel_ok = _safe_cel(expression, context) if expression else True
    reasons = []
    if table_deny:
        reasons.append("TABLE_DENY:" + ",".join(table_deny))
    if not cel_ok:
        reasons.append("CEL_DENY")
    decision = "DENY" if reasons else ("ALLOW" if table_allow or cel_ok else "DENY")
    if not reasons and not table_allow and not expression:
        decision = "DENY"
        reasons.append("NO_POINT_ALLOWED")
    out = {
        "schema": "GENIEFULL-PAVE-INTERCEPT/1",
        "action": action,
        "table_deny": table_deny,
        "table_allow": table_allow,
        "cel_allow": cel_ok,
        "decision": decision,
        "reasons": reasons,
        "claim_ceiling": "TEST_ENV_ONLY",
        "created_at_utc": now_utc(),
    }
    out["digest"] = "sha256:" + sha256_json({k: v for k, v in out.items() if k != "digest"})
    return out


def evaluate_erc(erc_basis: dict, p0_closed: bool) -> dict:
    """Evaluate Evidence-based Result Confirmation.

    TASK_DONE alone is never ACCEPTED; P0 closed is required; the four states
    are not mutually derivable.
    """
    task_done = bool(erc_basis.get("task_done"))
    verdict = str(erc_basis.get("checker_verdict", "NOT_RUN")).upper()
    acceptor = bool(erc_basis.get("independent_acceptor"))
    fake_scan = str(erc_basis.get("fake_completion_scan", "NOT_RUN")).upper()
    reasons = []
    if p0_closed is not True:
        state = "PENDING"
        reasons.append("P0_NOT_CLOSED")
    elif verdict in ("UNKNOWN", "NOT_RUN", ""):
        state = "UNKNOWN"
        reasons.append(f"CHECKER_{verdict or 'NOT_RUN'}")
    elif verdict == "REJECT":
        state = "REJECTED"
        reasons.append("CHECKER_REJECT")
    elif verdict == "ACCEPT" and fake_scan == "PASS" and acceptor:
        state = "ACCEPTED"
        reasons.append("CHECKER_ACCEPT+INDEPENDENT_ACCEPTOR+FAKE_SCAN_PASS")
    elif verdict == "ACCEPT" and fake_scan == "PASS" and task_done:
        state = "PENDING"
        reasons.append("TASK_DONE_WITHOUT_INDEPENDENT_ACCEPTOR")
    else:
        state = "PENDING"
        reasons.append(f"INSUFFICIENT_BASIS:verdict={verdict},fake_scan={fake_scan},acceptor={acceptor}")
    out = {
        "schema": "GENIEFULL-PAVE-ERC/1",
        "state": state,
        "state_valid": state in ERC_STATES,
        "task_done_alone_is_not_erc": not (task_done and state == "ACCEPTED" and not (verdict == "ACCEPT" and fake_scan == "PASS" and acceptor)),
        "reasons": reasons,
        "evidence_digest": erc_basis.get("evidence_digest"),
        "claim_ceiling": "TEST_ENV_ONLY",
        "created_at_utc": now_utc(),
    }
    out["digest"] = "sha256:" + sha256_json({k: v for k, v in out.items() if k != "digest"})
    return out


def erc_is_accepted(erc: dict) -> bool:
    return bool(isinstance(erc, dict) and erc.get("state") == "ACCEPTED" and erc.get("digest"))
