# -*- coding: utf-8 -*-
"""S0 shadow runner (AMBP §10.1): record/suggest/reconcile only; ZERO dispatch/effect.

All events are written to a SHADOW namespace and explicitly labelled. The runner
never calls AES issue_ticket/issue_grant, never starts a worker, never executes a
side effect, and never approves a true gate.
"""
from __future__ import annotations
import copy, time
from pathlib import Path
from typing import Any
from .contracts.common import digest_obj, now_iso, save_json
from .contracts.adapters.aes_adapter import aes_mapping
from . import graph, compiler as compiler_mod, gates, trigger as trigger_mod
from .events import EventStore


class ShadowRunner:
    def __init__(self, workdir: str | Path, policy_pack: dict | None = None):
        self.workdir = Path(workdir)
        self.workdir.mkdir(parents=True, exist_ok=True)
        self.policy_pack = policy_pack or gates.load_policy_pack()
        self.shadow_policy = gates.load_shadow_policy()
        self.events = EventStore(self.workdir / "shadow-events.jsonl")
        self.receipts_dir = self.workdir / "shadow-receipts"
        self.receipts_dir.mkdir(parents=True, exist_ok=True)
        self.dispatch_effect = 0
        self.worker_effect_calls = 0
        self.gate_auto_approvals = 0

    def _effective_baseline(self, draft_spec: dict, baseline_receipt: dict | None) -> dict | None:
        return baseline_receipt or draft_spec.get("baseline_receipt")

    def _preview_ready(self, board_id: str) -> tuple[dict, list[dict]]:
        evs = self.events.events(board_id)
        reduced = graph.reduce_board(evs)
        preview = copy.deepcopy(reduced)
        preview["board_state"] = "SHADOW_ACTIVE"
        for cid, cs in preview["cards"].items():
            card = next((c for c in preview["draft"].get("cards", []) if c.get("card_id") == cid), {})
            if cs["state"] == "PROPOSED" and card.get("card_type") != "TRUE_GATE":
                cs["state"] = "READY"
        return preview, graph.compute_ready_set(preview, allow_shadow=True)

    def run_once(self, request: dict, facts: dict, research_bundles: list[dict],
                 draft_spec: dict, baseline_receipt: dict | None = None,
                 human_decisions: dict | None = None,
                 spies: dict | None = None) -> dict:
        comp = compiler_mod.BoardCompiler(self.policy_pack, self.shadow_policy["digest"])
        baseline = self._effective_baseline(draft_spec, baseline_receipt)
        draft_spec2 = copy.deepcopy(draft_spec)
        if baseline is not None:
            draft_spec2["baseline_receipt"] = baseline
        if baseline is None:
            draft_spec2.pop("baseline_receipt", None)
        result = comp.compile(request, facts, research_bundles, draft_spec2)
        spies = spies or {}
        run_key = digest_obj({"req": request.get("request_id"), "facts": facts,
                              "when": now_iso()})[:16]
        run_id = "SHR-" + run_key
        summary: dict[str, Any] = {
            "receipt_type": "ShadowRunReceipt/1",
            "run_id": run_id,
            "policy_source": "2026-12-29",
            "stage": "S0",
            "scope": "SHADOW",
            "claim_ceiling": "TEST_ENV_ONLY",
            "host_authenticity_verified": False,
            "dispatch_effect": 0,
            "worker_effect_calls": 0,
            "gate_auto_approval": False,
            "events_scope": "SHADOW",
            "compiler_status": result.get("status"),
            "spies_checked": True,
        }
        board_id = result.get("board_id") or draft_spec.get("board_id") or "B-SHADOW"
        summary["board_id"] = board_id
        if result.get("status") != "AUDITED":
            # Includes STRUCTURED_RETURN (missing nine-dim baseline) / NO_BOARD / BLOCKED
            summary["suggested_claims"] = []
            summary["suggested_reconciliations"] = []
            summary["shadow_audit"] = {"compiler_result": result, "dispatch_effect": 0}
            summary["dispatch_effect"] = 0
            if result.get("status") == "STRUCTURED_RETURN":
                summary["return_slip"] = result.get("return_slip")
                summary["structured_return"] = True
            ev = self.events.append(board_id, "SHADOW_RECORDED", "IOEL_SHADOW_RUNNER", "shadow-1",
                                    {"record_type": "compile_blocked_or_no_board",
                                     "compiler_status": result.get("status"),
                                     "return_slip": result.get("return_slip"),
                                     "dispatch_effect": 0}, scope="SHADOW")
            summary["recorded_event_seq"] = ev["seq"]
        else:
            draft = result
            self.events.append(board_id, "BOARD_DRAFTED", "BOARD_COMPILER", "compiler-1",
                               {"draft": draft, "shadow": True, "dispatch_effect": 0}, scope="SHADOW")
            self.events.append(board_id, "BOARD_AUDITED", "BOARD_AUDITOR", "auditor-1",
                               {"audit": draft.get("audit"), "board_digest": draft.get("board_digest"),
                                "shadow": True}, scope="SHADOW")
            _preview, ready = self._preview_ready(board_id)
            suggestions = []
            reconciles = []
            for r in ready:
                card = r["card"]
                mapping = aes_mapping(board_id, r["card_id"], r["contract_digest"], r["attempt_no"])
                sug = {"card_id": r["card_id"], "attempt_no": r["attempt_no"],
                       "dispatch_unit_mapping_preview": mapping,
                       "would_issue_ticket": False, "would_issue_grant": False,
                       "dispatch_effect": 0}
                suggestions.append(sug)
                self.events.append(board_id, "SHADOW_RECORDED", "IOEL_SHADOW_RUNNER", "shadow-1",
                                   {"record_type": "suggested_claim", **sug}, card_id=r["card_id"], scope="SHADOW")
                rec = {"card_id": r["card_id"], "attempt_no": r["attempt_no"],
                       "oracle_kind": (card.get("acceptance_contract") or {}).get("oracle", {}).get("kind"),
                       "independence_requirement": card.get("independence_requirement"),
                       "risk_tier": card.get("risk_tier"),
                       "requires_independent_fresh_reconciler": True,
                       "requires_pave_erc": True, "dry_run": True, "dispatch_effect": 0}
                reconciles.append(rec)
                self.events.append(board_id, "SHADOW_RECORDED", "IOEL_SHADOW_RUNNER", "shadow-1",
                                   {"record_type": "suggested_reconciliation", **rec}, card_id=r["card_id"], scope="SHADOW")
            self.events.append(board_id, "SHADOW_RECORDED", "IOEL_SHADOW_RUNNER", "shadow-1",
                               {"record_type": "shadow_audit", "ready_count": len(ready),
                                "dispatch_effect": 0}, scope="SHADOW")
            # shadow vs human discrepancy report (never auto-approves gate)
            disagreements = []
            critical = 0
            for cid, hd in (human_decisions or {}).items():
                hverdict = hd.get("verdict") if isinstance(hd, dict) else hd
                card = next((c for c in draft.get("cards", []) if c.get("card_id") == cid), {})
                if card.get("card_type") == "TRUE_GATE" and hverdict == "ACCEPT" and not (isinstance(hd, dict) and hd.get("trusted_receipt")):
                    disagreements.append({"card_id": cid, "type": "true_gate_auto_accept_attempt",
                                          "human": hverdict, "shadow": "REQUIRES_FRESH_OWNER_DECISION",
                                          "critical": True})
                    critical += 1
            summary["suggested_claims"] = suggestions
            summary["suggested_reconciliations"] = reconciles
            summary["shadow_audit"] = {"board_digest": draft.get("board_digest"),
                                       "ready_count": len(ready), "dispatch_effect": 0}
            summary["disagreements"] = disagreements
            summary["critical_disagreements_open"] = critical
            summary["events_scope"] = "SHADOW"
        # verify spies untouched
        spy_counts = {}
        for k, spy in spies.items():
            if isinstance(spy, dict):
                cnt = spy.get("calls", 0)
                if isinstance(spy.get("log"), list):
                    cnt = len(spy["log"])
                spy_counts[k] = cnt
            elif callable(spy):
                spy_counts[k] = getattr(spy, "calls", 0)
            else:
                spy_counts[k] = 0
        summary["spy_calls"] = spy_counts
        if any(v != 0 for v in spy_counts.values()):
            summary["spy_violation"] = True
        summary["shadow_worker_or_effect_calls"] = sum(spy_counts.values()) + self.worker_effect_calls
        summary["gate_auto_approval"] = bool(self.gate_auto_approvals)
        save_json(self.receipts_dir / f"{run_id}.json", summary)
        return summary

    def stop_revoke_drill(self, board_id: str = "B-SHADOW-DRILL") -> dict:
        """S0 stop/revoke drill using the in-process test port; zero real dispatch/effect."""
        from .contracts.adapters.aes_adapter import InProcessAesPort
        from .claim import ClaimManager
        from .dispatch import Dispatcher
        port = InProcessAesPort(lease_seconds=300.0)
        cm = ClaimManager(self.events, port, board_id=board_id)
        disp = Dispatcher(self.events, port, cm, board_id=board_id, shadow=False)
        card = {"card_id": "C-DRILL", "card_type": "WORK", "risk_tier": "LOW",
                "depends_on": [], "write_scope": ["drill.txt"], "authorization_shape": "READ_ONLY",
                "acceptance_contract": {"outputs": ["x"], "oracle": {"kind": "text_checks", "command": {}, "expected": {}},
                                        "negative_controls": ["nc"]},
                "independence_requirement": "AUTO_ORACLE"}
        reduced = {
            "board_id": board_id, "board_state": "ACTIVE",
            "draft": {"board_id": board_id, "cards": [card]},
            "cards": {"C-DRILL": {"state": "READY", "last_seq": 0, "lease": None, "unknown_effect": False}},
            "last_seq": 0, "derived": True,
        }
        claim = cm.claim("C-DRILL", 1, nonce="drill", reduced=reduced)
        lease = {"lease_id": claim.get("lease_id"), "epoch": claim.get("epoch"),
                 "fencing_token": claim.get("fencing_token")}
        stop = disp.stop_board("s0_stop_revoke_drill")
        chk = port.check_lease(**lease) if lease["lease_id"] else {"active": False, "code": "NO_LEASE"}
        after = copy.deepcopy(reduced)
        after["board_state"] = "STOPPED"
        ready_after = graph.compute_ready_set(after, allow_shadow=False)
        receipt = {
            "receipt_type": "StopRevokeDrillReceipt/1",
            "board_id": board_id, "stage": "S0", "drill_only": True,
            "lease_created_in_drill": bool(claim.get("claimed")),
            "revoked_leases": stop.get("revoked_leases"),
            "old_token_active_after_stop": bool(chk.get("active")),
            "old_token_code": chk.get("code"),
            "ready_after_stop": len(ready_after),
            "new_dispatch_allowed": False,
            "dispatch_effect": 0, "side_effect_calls": 0,
            "result": "PASS" if (claim.get("claimed") and not chk.get("active") and len(ready_after) == 0) else "FAIL",
        }
        save_json(self.receipts_dir / "stop-revoke-drill.json", receipt)
        return receipt
