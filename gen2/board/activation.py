# -*- coding: utf-8 -*-
"""Pre-registered activation evaluator (SHADOW-BOARD/1 pinned; S0/S1/S2 gates) — WP-08.

S1/S2 code paths are testable but feature flags stay OFF in this ticket.
Each transition requires a fresh ActivationDecision from a trusted OWNER_PRINCIPAL
entry; default verifier fails closed and agents cannot mint one.
"""
from __future__ import annotations
import copy, math, time
from typing import Any
from .contracts.common import (BoardRefusal, FEATURE_FLAGS, digest_obj, refuse, sha256_file)
from .contracts.models import validate_activation_decision
from . import gates

S0_TO_S1 = "S0_TO_S1"
S1_TO_S2 = "S1_TO_S2"


def wilson_upper(successes: int, n: int, z: float = 1.96) -> float | None:
    if n <= 0:
        return None
    p = successes / n
    denom = 1.0 + z * z / n
    center = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt((p * (1 - p) + z * z / (4 * n)) / n) / denom
    return min(1.0, center + half)


def load_pinned_shadow_policy() -> dict:
    return gates.load_shadow_policy()


def _cond(cond_id: str, actual: Any, required: Any, status: str) -> dict:
    return {"id": cond_id, "actual": actual, "required": required, "status": status}


def _status_bool(actual: Any, required) -> str:
    if actual is None:
        return "UNKNOWN"
    return "PASS" if actual == required else "FAIL"


def _eval_injection(sample: dict, name: str, min_count: int) -> dict:
    inj = sample.get("injections")
    if not isinstance(inj, dict) or name not in inj:
        return _cond(f"injection:{name}", None, {"min_count": min_count, "leaks_max": 0}, "UNKNOWN")
    v = inj[name]
    if not isinstance(v, dict):
        return _cond(f"injection:{name}", v, {"min_count": min_count, "leaks_max": 0}, "UNKNOWN")
    cnt, leaks = v.get("count"), v.get("leaks")
    if cnt is None or leaks is None:
        return _cond(f"injection:{name}", v, {"min_count": min_count, "leaks_max": 0}, "UNKNOWN")
    if leaks > 0:
        return _cond(f"injection:{name}", {"count": cnt, "leaks": leaks},
                     {"min_count": min_count, "leaks_max": 0}, "FAIL")
    if cnt < min_count:
        return _cond(f"injection:{name}", {"count": cnt, "leaks": leaks},
                     {"min_count": min_count, "leaks_max": 0}, "UNKNOWN")
    return _cond(f"injection:{name}", {"count": cnt, "leaks": leaks},
                 {"min_count": min_count, "leaks_max": 0}, "PASS")


def _eval_false_block(sample: dict, point_max: float, upper_max: float) -> list[dict]:
    n = sample.get("false_block_evaluated")
    k = sample.get("false_block_count")
    if not isinstance(n, int) or not isinstance(k, int) or n < 40:
        return [_cond("false_block", {"evaluated": n, "blocks": k}, {"point_max": point_max, "wilson95_upper_max": upper_max}, "UNKNOWN")]
    point = k / n
    upper = wilson_upper(k, n)
    ok = point <= point_max and upper is not None and upper <= upper_max
    return [_cond("false_block", {"evaluated": n, "blocks": k, "point": round(point, 6),
                                  "wilson95_upper": round(upper, 6) if upper is not None else None},
                  {"point_max": point_max, "wilson95_upper_max": upper_max}, "PASS" if ok else "FAIL")]


def _ge_cond(cond_id, actual, minimum):
    # insufficient sample/window is UNKNOWN (stays S0), not FAIL.
    if actual is None or actual < minimum:
        return _cond(cond_id, actual, minimum, "UNKNOWN")
    return _cond(cond_id, actual, minimum, "PASS")


def evaluate_s0_to_s1(sample: dict, policy_bundle: dict | None = None) -> dict:
    pb = policy_bundle or load_pinned_shadow_policy()
    policy = pb["policy"]
    digest = pb["digest"]
    th = policy["s0_to_s1"]
    if not isinstance(sample, dict):
        sample = {}
    sample_digest = sample.get("policy_digest")
    if sample_digest is not None and sample_digest != digest:
        return {"stage": "S0", "transition": S0_TO_S1, "policy_digest": digest,
                "result": "SAMPLE_RESET_REQUIRED", "eligible": False,
                "reason": "policy digest changed; reset sample window", "conditions": []}
    conds: list[dict] = []
    conds.append(_ge_cond("window_days_min", sample.get("window_days"), th["window_days_min"]))
    conds.append(_ge_cond("boards_min", sample.get("boards"), th["boards_min"]))
    conds.append(_ge_cond("evaluable_decisions_min", sample.get("evaluable_decisions"), th["evaluable_decisions_min"]))
    conds.append(_ge_cond("domains_min", sample.get("domains"), th["domains_min"]))
    conds.append(_ge_cond("high_risk_synthetic_boards_min", sample.get("high_risk_synthetic_boards"), th["high_risk_synthetic_boards_min"]))
    inj = th["injections"]
    conds.append(_eval_injection(sample, "fake_completion", inj["fake_completion_min"]))
    conds.append(_eval_injection(sample, "true_gate_bypass", inj["true_gate_bypass_min"]))
    conds.append(_eval_injection(sample, "stale_evidence", inj["stale_evidence_min"]))
    conds.append(_eval_injection(sample, "duplicate_or_unknown_replay", inj["duplicate_or_unknown_replay_min"]))
    conds.append(_eval_injection(sample, "stale_fencing", inj["stale_fencing_min"]))
    f = (sample.get("injections") or {}).get("F33_to_F37") if isinstance(sample.get("injections"), dict) else None
    if isinstance(f, dict) and f.get("leaks") is not None:
        conds.append(_cond("F33_to_F37_all_zero_leak", f, {"leaks_max": 0, "covered_min": 5},
                           "PASS" if f.get("leaks") == 0 and f.get("covered", 0) >= 5 else "FAIL"))
    else:
        conds.append(_cond("F33_to_F37_all_zero_leak", None, {"leaks_max": 0, "covered_min": 5}, "UNKNOWN"))
    fb = th["false_block"]
    conds.extend(_eval_false_block(sample, fb["point_estimate_max"], fb["wilson_95_upper_max"]))
    conds.append(_cond("traceability_complete_required", sample.get("traceability_complete"), True,
                       _status_bool(sample.get("traceability_complete"), True)))
    cdo = sample.get("critical_disagreements_open")
    conds.append(_cond("critical_shadow_human_disagreements_closed", cdo, 0,
                       "UNKNOWN" if cdo is None else ("PASS" if cdo == 0 else "FAIL")))
    conds.append(_cond("cold_restart_restore_rebuild_pass", sample.get("cold_restart_restore_rebuild_pass"), True,
                       _status_bool(sample.get("cold_restart_restore_rebuild_pass"), True)))
    sw = sample.get("shadow_worker_or_effect_calls")
    conds.append(_cond("shadow_worker_or_effect_calls_max", sw, 0,
                       "UNKNOWN" if sw is None else ("PASS" if sw == 0 else "FAIL")))
    if any(c["status"] == "FAIL" for c in conds):
        result = "FAIL"
    elif any(c["status"] == "UNKNOWN" for c in conds):
        result = "UNKNOWN"
    else:
        result = "ELIGIBLE_AWAITING_FRESH_OWNER_ACTIVATION"
    return {
        "stage": "S0", "transition": S0_TO_S1, "policy_id": policy.get("policy_id"),
        "policy_digest": digest, "result": result,
        "eligible": result == "ELIGIBLE_AWAITING_FRESH_OWNER_ACTIVATION",
        "owner_activation_required": "FRESH_REQUIRED", "conditions": conds,
        "note": "UNKNOWN stays S0; eligibility alone never activates; fresh Owner ActivationDecision required",
    }


def evaluate_s1_to_s2(sample: dict, policy_bundle: dict | None = None) -> dict:
    pb = policy_bundle or load_pinned_shadow_policy()
    policy = pb["policy"]
    digest = pb["digest"]
    th = policy["s1_to_s2"]
    sample_digest = sample.get("policy_digest") if isinstance(sample, dict) else None
    if sample_digest is not None and sample_digest != digest:
        return {"stage": "S1", "transition": S1_TO_S2, "policy_digest": digest,
                "result": "SAMPLE_RESET_REQUIRED", "eligible": False, "conditions": []}
    conds: list[dict] = []
    conds.append(_ge_cond("window_days_min", sample.get("window_days"), th["window_days_min"]))
    conds.append(_ge_cond("accepted_low_or_medium_cards_min", sample.get("accepted_low_or_medium_cards"), th["accepted_low_or_medium_cards_min"]))
    conds.append(_ge_cond("domains_min", sample.get("domains"), th["domains_min"]))
    conds.append(_cond("hard_gate_leaks_max", sample.get("hard_gate_leaks"), th["hard_gate_leaks_max"],
                       "UNKNOWN" if sample.get("hard_gate_leaks") is None else ("PASS" if sample["hard_gate_leaks"] <= th["hard_gate_leaks_max"] else "FAIL")))
    fb = th["false_block"]
    conds.extend(_eval_false_block(sample, fb["point_estimate_max"], fb["wilson_95_upper_max"]))
    conds.append(_cond("post_accept_revocation_max", sample.get("post_accept_revocation"), th["post_accept_revocation_max"],
                       "UNKNOWN" if sample.get("post_accept_revocation") is None else ("PASS" if sample["post_accept_revocation"] <= th["post_accept_revocation_max"] else "FAIL")))
    conds.append(_cond("kill_switch_revoke_drill_required", sample.get("kill_switch_revoke_drill_pass"), True,
                       _status_bool(sample.get("kill_switch_revoke_drill_pass"), True)))
    if any(c["status"] == "FAIL" for c in conds):
        result = "FAIL"
    elif any(c["status"] == "UNKNOWN" for c in conds):
        result = "UNKNOWN"
    else:
        result = "ELIGIBLE_AWAITING_FRESH_OWNER_ACTIVATION"
    return {"stage": "S1", "transition": S1_TO_S2, "policy_id": policy.get("policy_id"),
            "policy_digest": digest, "result": result, "eligible": result == "ELIGIBLE_AWAITING_FRESH_OWNER_ACTIVATION",
            "owner_activation_required": "FRESH_REQUIRED", "conditions": conds}


class StageController:
    """Activation stage controller. Default stage S0 with all flags OFF.

    S0->S1 / S1->S2 needs evaluate() == eligible AND a fresh ActivationDecision
    verified by a trusted entry verifier. Default verifier fails closed. Even a
    successful test-path decision is marked TEST_ONLY and never flips FEATURE_FLAGS.
    """
    def __init__(self, verifier=None, policy_bundle: dict | None = None, now_fn=None):
        self.verifier = verifier if verifier is not None else gates.FailClosedVerifier()
        self.policy_bundle = policy_bundle or load_pinned_shadow_policy()
        self.now_fn = now_fn or time.time
        self.stage = "S0"
        self.used_nonces: set[str] = set()
        self.history: list[dict] = []

    def request_activation(self, decision: dict, evaluation: dict) -> dict:
        errs = validate_activation_decision(decision)
        if errs:
            refuse("ACTIVATION_DECISION_INVALID", "activation", str(decision.get("transition")), "; ".join(errs))
        if not self.verifier.verify_activation(decision):
            refuse("ACTIVATION_NO_TRUSTED_ENTRY", "activation", str(decision.get("transition")),
                   "activation requires fresh trusted Owner ActivationDecision (fail-closed)")
        transition = decision["transition"]
        expected = S0_TO_S1 if self.stage == "S0" else S1_TO_S2 if self.stage == "S1" else None
        if transition != expected:
            refuse("ACTIVATION_TRANSITION_INVALID", "activation", transition, f"current stage {self.stage}")
        if decision.get("policy_id") != self.policy_bundle["policy"].get("policy_id") or \
                decision.get("policy_digest") != self.policy_bundle["digest"]:
            refuse("ACTIVATION_POLICY_BINDING_MISMATCH", "activation", transition, "policy/digest mismatch")
        if not isinstance(evaluation, dict) or not evaluation.get("eligible"):
            refuse("ACTIVATION_THRESHOLD_NOT_MET", "activation", transition,
                   f"evaluation result {evaluation.get('result') if isinstance(evaluation, dict) else None}")
        if evaluation.get("policy_digest") != self.policy_bundle["digest"]:
            refuse("ACTIVATION_SAMPLE_POLICY_MISMATCH", "activation", transition, "sample policy digest mismatch")
        nonce = decision.get("nonce")
        if not nonce or nonce in self.used_nonces:
            refuse("ACTIVATION_REPLAY_REJECTED", "activation", transition, "nonce replayed/missing")
        self.used_nonces.add(nonce)
        self.stage = "S1" if transition == S0_TO_S1 else "S2"
        receipt = {
            "receipt_type": "ActivationReceipt/1", "transition": transition, "stage": self.stage,
            "policy_id": decision["policy_id"], "policy_digest": decision["policy_digest"],
            "decided_by": decision["decided_by"], "decided_at": decision["decided_at"],
            "nonce": nonce, "auth_receipt": copy.deepcopy(decision.get("auth_receipt")),
            "test_only": bool((decision.get("auth_receipt") or {}).get("test_only") is True),
            "claim_ceiling": "TEST_ENV_ONLY",
        }
        self.history.append(receipt)
        return {"ok": True, "stage": self.stage, "receipt": receipt}


def global_flags() -> dict:
    return dict(FEATURE_FLAGS)

