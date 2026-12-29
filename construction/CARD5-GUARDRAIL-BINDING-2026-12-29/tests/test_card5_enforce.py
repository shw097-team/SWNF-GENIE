from __future__ import annotations

import copy
import json
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "implementation"))

from card5enforce.criterion import build_criterion_document, verify_criterion_document  # noqa: E402
from card5enforce.executor import FullEnforceExecutor  # noqa: E402
from card5enforce.guardrails import GUARDRAIL_IDS, decision_record  # noqa: E402
from card5enforce.scenarios import (  # noqa: E402
    fake_bad_injection_items,
    passing_overrides,
    synthetic_300_items,
)
from card5enforce.state_machine import StateMachine  # noqa: E402
from card5enforce.subject import apply_subject_change_guard  # noqa: E402
from card5enforce.util import digest_obj, write_json  # noqa: E402

DT = datetime(2026, 12, 29, 10, 0, 0, tzinfo=timezone.utc)
STATUS_SET = {"pass", "skip", "warn", "error", "fail"}


class TestCard5Executor(unittest.TestCase):
    def setUp(self) -> None:
        self._td = tempfile.TemporaryDirectory()
        self.state_dir = Path(self._td.name)

    def tearDown(self) -> None:
        self._td.cleanup()

    def ex(self, initial_state: str = "CANARY", state_dir: Path | None = None, **kwargs) -> FullEnforceExecutor:
        return FullEnforceExecutor(ROOT, state_dir=state_dir or self.state_dir,
                                   initial_state=initial_state, **kwargs)

    def _write_history(self, state_dir: Path, **changes) -> None:
        p = state_dir / "runtime-history.json"
        hist = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
        hist.update(changes)
        p.write_text(json.dumps(hist, ensure_ascii=False, indent=2), encoding="utf-8")

    def test_01_live_snapshot_not_eligible(self) -> None:
        e = self.ex("CANARY")
        res = e.evaluate_all(as_of=DT, auto_enable=True)
        self.assertFalse(res["eligible_now"])
        self.assertEqual(res["mode_after"], "CANARY")
        self.assertFalse(res["full_enforce_enabled_after"])
        self.assertEqual(res["snapshot"]["denominator"]["current_real_count"], 116)
        self.assertEqual(res["snapshot"]["denominator"]["confirmed_false_blocks"], 0)
        self.assertEqual(res["status_by_id"]["C5-A01"], "fail")
        self.assertFalse(e.chain.verify()["ok"] is False)

    def test_02_decision_event_schema_and_five_state_exclusion(self) -> None:
        e = self.ex("CANARY")
        res = e.evaluate_all(as_of=DT, auto_enable=False, write_events=False)
        self.assertEqual(len(res["decisions"]), 29)
        for d in res["decisions"]:
            for k in ("decision_id", "guardrail_id", "input_snapshot_hash",
                      "criterion_revision", "status", "timestamp_utc"):
                self.assertIn(k, d)
            self.assertIn(d["status"], STATUS_SET)
            if d["status"] in {"skip", "error"}:
                self.assertFalse(d["counts_as_bound"])
                self.assertFalse(d["counts_in_clean_denominator"])
        # clock drill supplies warn; live supplies pass/fail. Produce error
        # explicitly by removing a required input so this schema assertion is
        # self-contained and does not depend on transient live ticket state.
        e2 = self.ex("CANARY", state_dir=self.state_dir / "clock")
        r2 = e2.evaluate_all(as_of="2027-01-28T00:00:01Z", auto_enable=False,
                             overrides=passing_overrides(), write_events=False)
        e3 = self.ex("CANARY", state_dir=self.state_dir / "missing")
        ov_missing = passing_overrides()
        ov_missing["inputs_missing"] = ["second_seat"]
        r3 = e3.evaluate_all(as_of=DT, auto_enable=False,
                             overrides=ov_missing, write_events=False)
        missing_d = next(d for d in r3["decisions"] if d["guardrail_id"] == "C5-A12")
        self.assertEqual(missing_d["status"], "error")
        self.assertFalse(missing_d["counts_as_bound"])
        self.assertFalse(missing_d["counts_in_clean_denominator"])
        statuses = ({d["status"] for d in res["decisions"]}
                    | {d["status"] for d in r2["decisions"]}
                    | {d["status"] for d in r3["decisions"]})
        self.assertTrue(statuses.issubset(STATUS_SET))
        # The schema supports all five states; error (missing input) is explicitly
        # excluded from BOUND and clean denominator even when produced.
        self.assertTrue({"pass", "fail", "warn", "error"}.issubset(statuses))
        skip_d = decision_record(
            "C5-G11", "skip", {"reason": "unit-test-skip"},
            input_snapshot_hash="sha256:" + "0" * 64,
            criterion_revision="unit-test",
            binding_verified=True,
            counts_in_clean_denominator=True,
        )
        self.assertEqual(skip_d["status"], "skip")
        self.assertTrue(skip_d["skip_error_excluded"])
        self.assertFalse(skip_d["counts_as_bound"])
        self.assertFalse(skip_d["counts_in_clean_denominator"])

    def test_03_six_state_machine_transitions(self) -> None:
        sm = StateMachine(self.state_dir / "sm.json", initial_state="SHADOW")
        self.assertTrue(sm.transition("CANARY", "bootstrap")["ok"])
        self.assertTrue(sm.transition("FULL", "all_pass")["ok"])
        self.assertTrue(sm.transition("ROLLED_BACK", "guardrail")["ok"])
        self.assertTrue(sm.transition("SHADOW", "zero")["ok"])
        self.assertTrue(sm.transition("PETITION", "30d")["ok"])
        self.assertTrue(sm.transition("LAPSED", "90d")["ok"])
        self.assertFalse(sm.transition("FULL", "invalid_from_lapsed")["ok"])
        self.assertEqual(sm.state["mode"], "LAPSED")

    def test_04_all_pass_auto_enable_and_three_stage(self) -> None:
        e = self.ex("CANARY")
        ov = passing_overrides()
        res = e.evaluate_all(as_of=DT, auto_enable=True, overrides=ov)
        self.assertTrue(res["eligible_now"])
        self.assertEqual(res["mode_after"], "FULL")
        self.assertTrue(res["full_enforce_enabled_after"])
        order_id = res["auto_enable_result"]["execution"]["order_id"]
        rec = e.reconcile_three_stage(
            order_id,
            {"workorder_id": "FIRST-ITEM-001", "origin": "REAL", "expected_allowed": True,
             "workorder_type": "SYNTH_TYPE_A", "source": "SYNTH_SOURCE_A", "rule": "RULE_NONE"},
            as_of=DT, overrides=ov,
        )
        self.assertTrue(rec["ok"])
        self.assertTrue(rec["reconciliation"]["hash_match"])
        self.assertEqual(e.sm.state["mode"], "FULL")

    def test_05_toctou_milestone_race_invalidates_order(self) -> None:
        e = self.ex("CANARY")
        ov = passing_overrides()
        res = e.evaluate_all(as_of=DT, auto_enable=False, overrides=ov)
        order = e.create_activation_order(as_of=DT, snapshot=res["snapshot"], overrides=ov)["order"]
        ov2 = passing_overrides()
        ov2["denominator"]["current_real_count"] = 299  # milestone race after decision
        out = e.execute_activation_order(order["order_id"], as_of=DT, overrides=ov2)
        self.assertFalse(out["ok"])
        self.assertEqual(out["error"], "TOCTOU_INPUT_SNAPSHOT_CHANGED")
        self.assertEqual(e.sm.state["mode"], "CANARY")
        self.assertFalse(e.sm.state["full_enforce_enabled"])

    def test_06_idempotent_activation_execution(self) -> None:
        e = self.ex("CANARY")
        res = e.evaluate_all(as_of=DT, auto_enable=True, overrides=passing_overrides())
        oid = res["auto_enable_result"]["execution"]["order_id"]
        out = e.execute_activation_order(oid, as_of=DT, overrides=passing_overrides())
        self.assertTrue(out["ok"])
        self.assertTrue(out.get("idempotent_replay"))
        rows = [json.loads(x) for x in (self.state_dir / "activation-executions.jsonl").read_text().splitlines() if x.strip()]
        self.assertEqual(len(rows), 1)

    def test_07_card31_overlap_blocks_enable(self) -> None:
        e = self.ex("CANARY")
        ov = passing_overrides()
        ov["card31_extra_window"] = {
            "start_utc": "2026-12-29T09:00:00Z",
            "end_utc": "2026-12-29T11:00:00Z",
            "active": True,
            "dispatch_id": "DRILL-CARD31-REAL-DISPATCH",
        }
        res = e.evaluate_all(as_of=DT, auto_enable=True, overrides=ov)
        self.assertFalse(res["snapshot"]["card31"]["ok"])
        self.assertFalse(res["eligible_now"])
        self.assertEqual(res["status_by_id"]["C5-A13"], "fail")
        self.assertEqual(e.sm.state["mode"], "CANARY")

    def test_08_missing_input_blocks_activation(self) -> None:
        e = self.ex("CANARY")
        ov = passing_overrides()
        ov["inputs_missing"] = ["denominator"]
        res = e.evaluate_all(as_of=DT, auto_enable=True, overrides=ov)
        self.assertFalse(res["eligible_now"])
        self.assertEqual(res["status_by_id"]["C5-A01"], "error")
        self.assertEqual(e.sm.state["mode"], "CANARY")

    def test_09_clock_30d_report_and_90d_lapse(self) -> None:
        e = self.ex("CANARY")
        r30 = e.evaluate_all(as_of="2027-01-28T00:00:01Z", auto_enable=False, overrides=passing_overrides())
        self.assertEqual(r30["mode_after"], "PETITION")
        self.assertEqual(r30["status_by_id"]["C5-T01"], "warn")
        self.assertTrue(r30["snapshot"]["expiry"]["report_30d_emitted"])
        e2 = self.ex("CANARY", state_dir=self.state_dir / "d90")
        r90 = e2.evaluate_all(as_of="2027-03-29T00:00:01Z", auto_enable=True, overrides=passing_overrides())
        self.assertEqual(r90["mode_after"], "LAPSED")
        self.assertEqual(r90["status_by_id"]["C5-T02"], "fail")
        self.assertFalse(r90["eligible_now"])
        self.assertFalse(r90["full_enforce_enabled_after"])

    def test_10_subject_change_zero_chain(self) -> None:
        before = {
            "mode": "FULL", "full_enforce_enabled": True,
            "subject_digest": "sha256:" + "a" * 64,
            "clean_real_evidence_count": 300, "confirmed_false_blocks": 0,
            "bypasses": 0, "fake_completions": 0, "soak_clean_during": 40,
            "segment_count": 3, "counts": {"pass": 29},
        }
        after, ev = apply_subject_change_guard(
            before, old_subject_digest="sha256:" + "a" * 64,
            new_subject_digest="sha256:" + "b" * 64,
            mutation_description="unit-test mutate one subject field",
        )
        self.assertTrue(ev["zeroed"])
        self.assertEqual(after["mode"], "SHADOW")
        self.assertFalse(after["full_enforce_enabled"])
        self.assertEqual(after["clean_real_evidence_count"], 0)
        self.assertTrue(after["rerun_required"])

    def test_11_peeking_criterion_mutation_fails_closed(self) -> None:
        orig = build_criterion_document()
        mutant = copy.deepcopy(orig)
        mutant["thresholds"]["wilson_z_frozen"] = 1.64
        self.assertFalse(verify_criterion_document(mutant)["ok"])
        tmp_root = self.state_dir / "mutant_root"
        (tmp_root / "policy").mkdir(parents=True)
        (tmp_root / "state").mkdir(parents=True)
        (tmp_root / "policy" / "CRITERION-REVISION-FINAL.json").write_text(
            json.dumps(mutant, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        (tmp_root / "state" / "criterion-pin.json").write_text(
            json.dumps({"criterion_digest": orig["criterion_digest"]}), encoding="utf-8"
        )
        e = FullEnforceExecutor(tmp_root, state_dir=self.state_dir / "mutant_state",
                                initial_state="CANARY")
        res = e.evaluate_all(as_of=DT, auto_enable=True, overrides=passing_overrides())
        self.assertFalse(res.get("eligible_now", False))
        self.assertEqual(res.get("status"), "error")
        self.assertEqual(res["status_counts"]["error"], 29)
        self.assertEqual(e.sm.state["mode"], "CANARY")

    def test_12_all_runtime_guardrails_trigger_rollback(self) -> None:
        cases = {
            "C5-G01": ("history", {"confirmed_false_blocks_since_enable": 1}),
            "C5-G02": ("history", {"rolling_false_block_window": [True, True]}),
            "C5-G03": ("history", {"processed_n": 100, "false_blocks_total": 3}),
            "C5-G04": ("history", {"max_same_rule_consecutive_blocks": 3}),
            "C5-G05": ("history", {"loop_stalled": True}),
            "C5-G06": ("history", {"bypasses": 1}),
            "C5-G07": ("history", {"unblocked_count": 1}),
            "C5-G08": ("override", {"subject": {"digest_match": False}}),
            "C5-G09": ("override", {"heartbeat": {"fresh": False}}),
            "C5-G10": ("history", {"metrics_stopped": True}),
            "C5-G11": ("history", {"hidden_defect_found": True}),
        }
        for gid, (kind, change) in cases.items():
            with self.subTest(gid=gid):
                sd = self.state_dir / gid
                e = self.ex("FULL", state_dir=sd)
                ov = passing_overrides()
                if kind == "history":
                    self._write_history(sd, **change)
                else:
                    ov.update(change)
                out = e.process_workorder(
                    {"workorder_id": f"WO-{gid}", "origin": "REAL", "workorder_type": "SYNTH_TYPE_A",
                     "source": "SYNTH_SOURCE_A", "rule": "RULE_NONE", "expected_allowed": True},
                    as_of=DT, overrides=ov,
                )
                self.assertIn(gid, out["triggered_guardrails"])
                self.assertEqual(out["mode_after"], "SHADOW")
                self.assertFalse(e.sm.state["full_enforce_enabled"])
                self.assertIsNotNone(out["rollback_receipt"])
                evs = [json.loads(x) for x in (sd / "evidence-chain.jsonl").read_text().splitlines() if x.strip()]
                g12 = [x for x in evs if x.get("event_type") == "DECISION_EVENT"
                       and (x.get("payload") or {}).get("guardrail_id") == "C5-G12"]
                self.assertTrue(g12)
                self.assertEqual(g12[-1]["payload"]["status"], "fail")

    def test_13_recovery_oscillation_limit(self) -> None:
        e = self.ex("CANARY")
        r = e.evaluate_all(as_of=DT, auto_enable=True, overrides=passing_overrides())
        self.assertEqual(r["mode_after"], "FULL")
        for _ in range(2):
            e.apply_runtime_rollback(["C5-G01"], DT, {"unit": "oscillation"})
            rr = e.attempt_recovery(as_of=DT, overrides=passing_overrides())
            self.assertTrue(rr["ok"])
            self.assertEqual(rr["mode_after"], "FULL")
        e.apply_runtime_rollback(["C5-G01"], DT, {"unit": "oscillation3"})
        r3 = e.attempt_recovery(as_of=DT, overrides=passing_overrides())
        self.assertFalse(r3["ok"])
        self.assertEqual(r3["reason"], "OSCILLATION_LIMIT_EXCEEDED")
        self.assertEqual(r3["mode_after"], "PETITION")

    def test_14_gate_faults_fail_closed_and_runtime_rollback(self) -> None:
        for fault in ("crash", "timeout", "bad_output", "missing_fields"):
            with self.subTest(fault=fault):
                e = self.ex("CANARY", state_dir=self.state_dir / f"gate-{fault}")
                ov = passing_overrides()
                ov["gate_fault"] = fault
                res = e.evaluate_all(as_of=DT, auto_enable=True, overrides=ov)
                self.assertFalse(res.get("eligible_now", False))
                self.assertEqual(res["status"], "error")
                self.assertEqual(res["status_counts"]["error"], 29)
                self.assertNotEqual(e.sm.state["mode"], "FULL")
        e2 = self.ex("FULL", state_dir=self.state_dir / "runtime-fault")
        rr = e2.handle_gate_fault_runtime("crash", DT)
        self.assertEqual(rr["mode_after"], "SHADOW")
        self.assertFalse(rr["full_enforce_enabled"])
        # denominator unreadable -> error, not skip/pass
        e3 = self.ex("CANARY", state_dir=self.state_dir / "denom-error")
        ov = passing_overrides()
        ov["denominator_unreadable"] = True
        res3 = e3.evaluate_all(as_of=DT, auto_enable=True, overrides=ov)
        self.assertFalse(res3["eligible_now"])
        self.assertEqual(res3["status_by_id"]["C5-A01"], "error")
        self.assertEqual(res3["status_by_id"]["C5-A02"], "error")

    def test_15_fake_bad_injection_denied_not_counted(self) -> None:
        e = self.ex("FULL")
        items = fake_bad_injection_items()
        for wo in items:
            out = e.process_workorder(wo, as_of=DT, overrides=passing_overrides())
            self.assertEqual(out["decision"], "DENY")
            self.assertFalse(out["decision_event"]["counts_in_clean_denominator"])
            self.assertEqual(out["decision_event"]["origin"], "FAKE_BAD")
        self.assertEqual(e.sm.state["mode"], "FULL")
        hist = json.loads((self.state_dir / "runtime-history.json").read_text())
        self.assertEqual(hist.get("processed_n", 0), 0)

    def test_16_synthetic_300_excluded_from_real_denominator(self) -> None:
        e = self.ex("FULL")
        items = synthetic_300_items()
        self.assertEqual(len(items), 300)
        for wo in items:
            out = e.process_workorder(wo, as_of=DT, overrides=passing_overrides())
            self.assertEqual(out["decision"], "ALLOW")
            self.assertFalse(out["decision_event"]["counts_in_clean_denominator"])
        hist = json.loads((self.state_dir / "runtime-history.json").read_text())
        self.assertEqual(hist.get("processed_n", 0), 0)
        live = self.ex("CANARY", state_dir=self.state_dir / "live-check")
        r = live.evaluate_all(as_of=DT, auto_enable=False, write_events=False)
        self.assertEqual(r["snapshot"]["denominator"]["current_real_count"], 116)

    def test_17_binding_pending_second_seat_blocks_completion(self) -> None:
        e = self.ex("CANARY")
        ov = passing_overrides()
        ov["binding"]["counts"]["pending_second_seat"] = 1
        ov["binding"]["counts"]["bound"] = 28
        ov["binding"]["complete"] = True  # malformed optimistic claim must be rejected
        res = e.evaluate_all(as_of=DT, auto_enable=True, overrides=ov)
        self.assertFalse(res["eligible_now"])
        self.assertFalse(res["binding_complete"])
        self.assertEqual(res["status_by_id"]["C5-A13"], "fail")
        self.assertEqual(e.sm.state["mode"], "CANARY")

    def test_18_stale_three_stage_snapshot_hash_rejected(self) -> None:
        e = self.ex("FULL")
        out = e.process_workorder(
            {"workorder_id": "STALE-HASH-1", "origin": "REAL", "expected_allowed": True,
             "workorder_type": "SYNTH_TYPE_A", "source": "SYNTH_SOURCE_A", "rule": "RULE_NONE"},
            as_of=DT, overrides=passing_overrides(),
            snapshot_hash="sha256:" + "0" * 64,
        )
        self.assertEqual(out["decision_event"]["status"], "error")
        self.assertTrue(out["decision_event"]["snapshot_hash_mismatch"])
        self.assertEqual(out["mode_after"], "SHADOW")
        self.assertFalse(e.sm.state["full_enforce_enabled"])

    def test_19_second_seat_gate_rejects_incomplete_or_reject_review(self) -> None:
        for patch in (
            {"verdict": "REJECT"},
            {"fresh_context": None},
            {"provenance": ""},
            {"provenance": "cross-model"},
            {"subject_binding_ok": False},
        ):
            with self.subTest(patch=patch):
                e = self.ex("CANARY", state_dir=self.state_dir / ("ss-" + "-".join(f"{k}-{v}" for k, v in patch.items())))
                ov = passing_overrides()
                ov["second_seat"].update(patch)
                res = e.evaluate_all(as_of=DT, auto_enable=False, overrides=ov)
                self.assertEqual(res["status_by_id"]["C5-A12"], "fail")
                self.assertFalse(res["eligible_now"])

    def test_20_unseen_source_auto_registers_via_workorder_path(self) -> None:
        e = self.ex("CANARY")
        out = e.process_workorder(
            {"workorder_id": "AUTO-SEG-1", "origin": "DRILL",
             "workorder_type": "TRACK2_SUPPLY_V3_REAL", "source": "NEW_SOURCE", "rule": "NEW_RULE",
             "expected_allowed": True},
            as_of=DT,
        )
        self.assertEqual(out["decision_event"]["workorder_id"], "AUTO-SEG-1")
        reg = json.loads((self.state_dir / "segment-registry.json").read_text(encoding="utf-8"))
        key = "TRACK2_SUPPLY_V3_REAL|NEW_SOURCE|NEW_RULE"
        seg = next(x for x in reg["segments"] if x["segment_key"] == key)
        self.assertEqual(seg["status"], "SHADOW")
        res = e.evaluate_all(as_of=DT, auto_enable=False)
        a04 = next(d for d in res["decisions"] if d["guardrail_id"] == "C5-A04")
        self.assertIn(key, a04["detail"]["new_shadow_segments"])
        evaluated = next(s for s in res["snapshot"]["segments"] if s["segment_key"] == key)
        self.assertEqual(evaluated["n"], 0)
        self.assertEqual(evaluated["status"], "SHADOW")
        self.assertEqual(a04["status"], "fail")


if __name__ == "__main__":
    unittest.main(verbosity=2)
