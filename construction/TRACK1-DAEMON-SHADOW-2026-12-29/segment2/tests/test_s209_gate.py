from __future__ import annotations

import copy
import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from courier2.activation_gate import (  # noqa: E402
    ActivationGate,
    COMPOSITE,
    NARROW,
    enforce_events_in_window,
    evaluate_shadow_window,
    guardrail_enforce_changed,
    run_reconciler_fault_injected,
    seal_shadow_metrics,
    verify_card_conditions,
    verify_criteria_immutability,
)
from courier2.util import (  # noqa: E402
    atomic_write_json,
    canonical_json,
    file_sha256,
    read_json,
    sha256_prefixed,
)

AES_WS = Path(r"C:\Projects\Agent_Workspace\AES_Workspace")
CARD20 = Path(
    r"C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\AES_CKRS_LOOP_E12_CRE_KAF_BLUEPRINT_2026-12-25"
    r"\track2-dual-promotion-amendment-2026-12-29"
)


def iso(dt: datetime) -> str:
    return dt.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def good_tailscale(now: datetime) -> dict:
    stamp = iso(now)
    dns = "muse.tail.ts.net"
    return {
        "checked_at_utc": stamp,
        "local_status": {
            "BackendState": "Running",
            "HaveNodeKey": True,
            "Self": {"Online": True, "DNSName": dns},
        },
        "serve": {
            "checked_at_utc": stamp,
            "config_present": True,
            "target": "http://127.0.0.1:18766",
            "cert_ready": True,
            "magicdns_name": dns,
            "funnel_enabled": False,
        },
        "muse_https": {
            "checked_at_utc": stamp,
            "checked_from": "MUSE",
            "url": f"https://{dns}/status",
            "tls_verified": True,
            "https_ok": True,
            "status_code": 200,
        },
        "auth_matrix": {
            "checked_at_utc": stamp,
            "serve_injected_header_used_only": True,
            "loopback_alone_rejected": True,
            "host_header_rejected": True,
            "positives": {
                "allowlisted_identity_and_valid_token": {"accepted": True},
            },
            "negatives": {
                "forged_header": {"rejected": True},
                "no_token": {"rejected": True},
                "wrong_token": {"rejected": True},
                "non_allowlist": {"rejected": True},
                "empty_allowlist": {"rejected": True},
            },
        },
        "owner_action_required": False,
        "owner_actions": [],
    }


def good_reconciler(now: datetime) -> dict:
    body = {
        "schema": "TRACK1-S2-RECONCILER-OUTPUT/1",
        "expected_count": 60,
        "observed_count": 60,
        "dropped_count": 0,
        "misclassification_count": 0,
        "generated_at_utc": iso(now),
    }
    body["output_digest"] = sha256_prefixed(canonical_json(body))
    return body


def good_shadow(start: datetime, now: datetime) -> dict:
    events = [
        {
            "work_order_id": f"WO-SHADOW-{i:03d}",
            "observed": True,
            "misclassified": False,
            "synthetic": False,
            "source": "ORCA_RECONCILIATION",
            "ts_utc": iso(now),
        }
        for i in range(60)
    ]
    # 5-minute heartbeat samples cover the full declared interval (<=300s cap).
    samples = []
    total_seconds = max(0, int((now - start).total_seconds()))
    for offset in range(0, total_seconds + 1, 300):
        ts = min(start + timedelta(seconds=offset), now)
        samples.append({"ts_utc": iso(ts), "interval_seconds": 300})
    return seal_shadow_metrics({
        "expected_events": events,
        "heartbeat_samples": samples,
        "declared_pc_sleep": [],
        "unresolved_escalations": [],
    }, event_ids=["test-metrics-projection"])


class ShadowWindowTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 29, 12, 0, 0, tzinfo=timezone.utc)
        self.criteria = read_json(ROOT / "config" / "activation-criteria.json")
        self.criteria = copy.deepcopy(self.criteria)
        self.criteria["shadow_window"]["start_utc"] = iso(self.now - timedelta(hours=72))

    def test_boundary_all_pass(self):
        res = evaluate_shadow_window(good_shadow(self.now - timedelta(hours=72), self.now),
                                     self.criteria, now=self.now)
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["denominator_n"], 60)
        self.assertEqual(res["dropped_count"], 0)
        self.assertGreaterEqual(res["window_hours"], 72.0)
        self.assertGreaterEqual(res["heartbeat_coverage"], 0.95)

    def test_n_59_fails_and_synthetic_excluded(self):
        metrics = good_shadow(self.now - timedelta(hours=72), self.now)
        metrics["expected_events"] = metrics["expected_events"][:59]
        metrics["expected_events"].append({
            "work_order_id": "SYN-001", "observed": True, "synthetic": True,
            "misclassified": False,
        })
        metrics = seal_shadow_metrics(metrics, event_ids=["test-metrics-projection"])
        res = evaluate_shadow_window(metrics, self.criteria, now=self.now)
        self.assertFalse(res["ok"])
        self.assertEqual(res["denominator_n"], 59)
        self.assertEqual(res["synthetic_excluded_count"], 1)
        self.assertIn("SHADOW_N_LT_60", res["remaining_conditions"])

    def test_dropped_and_misclassification_fail(self):
        metrics = good_shadow(self.now - timedelta(hours=72), self.now)
        metrics["expected_events"][0]["observed"] = False
        metrics["expected_events"][1]["misclassified"] = True
        metrics = seal_shadow_metrics(metrics, event_ids=["test-metrics-projection"])
        res = evaluate_shadow_window(metrics, self.criteria, now=self.now)
        self.assertFalse(res["ok"])
        self.assertIn("SHADOW_DROPPED_GT_0", res["remaining_conditions"])
        self.assertIn("SHADOW_MISCLASSIFICATION_GT_0", res["remaining_conditions"])

    def test_window_short_fails(self):
        short = copy.deepcopy(self.criteria)
        short["shadow_window"]["start_utc"] = iso(self.now - timedelta(hours=71))
        metrics = good_shadow(self.now - timedelta(hours=71), self.now)
        res = evaluate_shadow_window(metrics, short, now=self.now)
        self.assertFalse(res["ok"])
        self.assertIn("SHADOW_WINDOW_LT_72H", res["remaining_conditions"])

    def test_heartbeat_coverage_and_declared_sleep(self):
        metrics = good_shadow(self.now - timedelta(hours=72), self.now)
        # Drop half of the heartbeat coverage.
        half = len(metrics["heartbeat_samples"]) // 2
        metrics["heartbeat_samples"] = metrics["heartbeat_samples"][:half]
        metrics = seal_shadow_metrics(metrics, event_ids=["test-metrics-projection"])
        bad = evaluate_shadow_window(metrics, self.criteria, now=self.now)
        self.assertFalse(bad["ok"])
        self.assertIn("HEARTBEAT_COVERAGE_LT_0.95", bad["remaining_conditions"])
        # Declaring the uncovered second half as PC sleep restores coverage.
        cut = self.now - timedelta(hours=72) + timedelta(seconds=half * 300)
        metrics["declared_pc_sleep"] = [{
            "start_utc": iso(cut), "end_utc": iso(self.now),
            "declaration_ref": "OWNER-PC-SLEEP-DECL-001",
        }]
        sleep_registry = [{
            "declaration_ref": "OWNER-PC-SLEEP-DECL-001",
            "start_utc": iso(cut), "end_utc": iso(self.now),
            "recorded": True, "recorded_by": "OWNER",
            "source": "DECLARED_PC_SLEEP", "recorded_at_utc": iso(self.now),
        }]
        metrics = seal_shadow_metrics(metrics, event_ids=["test-metrics-projection"])
        good = evaluate_shadow_window(
            metrics, self.criteria, now=self.now,
            sleep_declarations=sleep_registry,
        )
        self.assertTrue(good["ok"], good)
        # Undeclared sleep is not excluded.
        metrics["declared_pc_sleep"][0]["declaration_ref"] = "NOT-RECORDED-ARBITRARY"
        metrics = seal_shadow_metrics(metrics, event_ids=["test-metrics-projection"])
        undeclared = evaluate_shadow_window(
            metrics, self.criteria, now=self.now,
            sleep_declarations=sleep_registry,
        )
        self.assertFalse(undeclared["ok"])
        self.assertEqual(undeclared["rejected_sleep_exclusions"], 1)

    def test_unresolved_escalation_aging(self):
        metrics = good_shadow(self.now - timedelta(hours=72), self.now)
        metrics["unresolved_escalations"] = [{
            "event_id": "esc_1", "ts_utc": iso(self.now - timedelta(hours=24, minutes=1))
        }]
        metrics = seal_shadow_metrics(metrics, event_ids=["test-metrics-projection"])
        res = evaluate_shadow_window(metrics, self.criteria, now=self.now)
        self.assertFalse(res["ok"])
        self.assertIn("UNRESOLVED_ESCALATION_AGING_GT_24H", res["remaining_conditions"])
        metrics["unresolved_escalations"][0]["ts_utc"] = iso(self.now - timedelta(hours=23))
        metrics = seal_shadow_metrics(metrics, event_ids=["test-metrics-projection"])
        self.assertTrue(evaluate_shadow_window(metrics, self.criteria, now=self.now)["ok"])


class CardConditionTests(unittest.TestCase):
    def test_real_card28_card20_pass_current_pins(self):
        criteria = read_json(ROOT / "config" / "activation-criteria.json")
        now = datetime.now(timezone.utc)
        roots = {"AES_WORKSPACE": AES_WS, "CARD20_ROOT": CARD20}
        c28 = verify_card_conditions(criteria["card28_conditions"], roots, now=now)
        c20 = verify_card_conditions(criteria["card20_conditions"], roots, now=now)
        self.assertTrue(c28["ok"], c28)
        # Card20 is a parallel workstream. Its current bytes may have moved past
        # the opening pin; in that case the gate MUST report digest mismatch.
        if not c20["ok"]:
            self.assertTrue(all(
                not cond["sha256_ok"] for cond in c20["conditions"]
                if not cond["ok"]
            ), c20)
        else:
            self.assertTrue(c20["ok"])

    def test_missing_tampered_stale_fail(self):
        crit = {"conditions": [{
            "id": "X1", "root": "R", "path": "receipt.json", "field": "ok",
            "op": "eq", "expected": True, "sha256": "0" * 64,
            "timestamp_field": "created_at_utc", "max_age_hours": 1,
        }]}
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            atomic_write_json(d / "receipt.json", {
                "ok": True, "created_at_utc": iso(datetime.now(timezone.utc)),
            })
            missing = verify_card_conditions(crit["conditions"],
                                             {"R": d / "nope"})
            self.assertFalse(missing["ok"])
            # Wrong sha.
            wrong = verify_card_conditions(crit["conditions"], {"R": d})
            self.assertFalse(wrong["ok"])
            crit["conditions"][0]["sha256"] = file_sha256(d / "receipt.json")
            # Stale.
            atomic_write_json(d / "receipt.json", {
                "ok": True,
                "created_at_utc": iso(datetime.now(timezone.utc) - timedelta(hours=2)),
            })
            crit["conditions"][0]["sha256"] = file_sha256(d / "receipt.json")
            stale = verify_card_conditions(crit["conditions"], {"R": d})
            self.assertFalse(stale["ok"])
            # Field mismatch.
            atomic_write_json(d / "receipt.json", {
                "ok": False, "created_at_utc": iso(datetime.now(timezone.utc)),
            })
            crit["conditions"][0]["sha256"] = file_sha256(d / "receipt.json")
            mismatch = verify_card_conditions(crit["conditions"], {"R": d})
            self.assertFalse(mismatch["ok"])

    def test_criteria_immutability_against_opening_receipt(self):
        res = verify_criteria_immutability(ROOT, None)
        self.assertTrue(res["ok"], res)


class EnforceAndFaultTests(unittest.TestCase):
    def setUp(self):
        self.criteria = read_json(ROOT / "config" / "activation-criteria.json")

    def test_enforce_concurrency_window(self):
        now = datetime(2026, 12, 29, 12, 0, 0, tzinfo=timezone.utc)
        e = {"event_type": "FULL_ENFORCE_ENABLED", "ts_utc": iso(now + timedelta(hours=71))}
        self.assertFalse(enforce_events_in_window([e], now, self.criteria)["ok"])
        e2 = {"event_type": "FULL_ENFORCE_ENABLED", "ts_utc": iso(now - timedelta(hours=71))}
        self.assertFalse(enforce_events_in_window([e2], now, self.criteria)["ok"])
        e3 = {"event_type": "FULL_ENFORCE_ENABLED", "ts_utc": iso(now + timedelta(hours=73))}
        self.assertTrue(enforce_events_in_window([e3], now, self.criteria)["ok"])
        bad_time = {"event_type": "FULL_ENFORCE_ENABLED", "ts_utc": "not-a-time"}
        self.assertFalse(enforce_events_in_window([bad_time], now, self.criteria)["ok"])

    def test_guardrail_change_detection(self):
        self.assertFalse(guardrail_enforce_changed(None, "x"))
        self.assertFalse(guardrail_enforce_changed("a", "a"))
        self.assertTrue(guardrail_enforce_changed("a", "b"))

    def test_reconciler_fault_injection_all_cases_stay_composite(self):
        now = datetime(2026, 12, 29, 12, 0, 0, tzinfo=timezone.utc)
        good = good_reconciler(now)
        probe = lambda _state: copy.deepcopy(good)  # noqa: E731
        for case in ["crash", "timeout", "bad_output", "receipt_corrupt", "evidence_stale"]:
            with self.subTest(case=case):
                res = run_reconciler_fault_injected(probe, case, now=now)
                self.assertFalse(res["ok"])
                self.assertEqual(res["mode"], COMPOSITE)
                self.assertTrue(res["alert_required"])
                self.assertFalse(res["enabled"])
        ok = run_reconciler_fault_injected(probe, None, now=now)
        self.assertTrue(ok["ok"])


class EndToEndGateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "config").mkdir(parents=True)
        (self.root / "evidence").mkdir(parents=True)
        self.now = datetime.now(timezone.utc)
        crit = read_json(ROOT / "config" / "activation-criteria.json")
        crit = copy.deepcopy(crit)
        # Unit fixture moves the pre-registered start earlier only in this
        # temporary test criteria file, and records its digest as opening pin.
        crit["shadow_window"]["start_utc"] = iso(self.now - timedelta(hours=73))
        # Deterministic card28/card20 fixture receipts for unit-level end-to-end
        # enable/rollback tests. Real activation always uses the pinned criteria
        # against the real card roots.
        self.aes_root = self.root / "fixture-aes"
        self.card20_root = self.root / "fixture-card20"
        stamp = iso(self.now)
        fixture_files = {
            self.aes_root / "evidence/install-refresh-2026-12-29/INSTALL-REFRESH-RECEIPT.json": {
                "ok": True,
                "baseline": {"subject_digest": "34feeb09f03c9338ed221baa619ba7d44f4f0b9c9847892450fb4b195ee4afb1"},
                "fresh_session_smoke": {"ok": True},
                "rollback_point": {"ok": True},
                "created_at_utc": stamp,
            },
            self.aes_root / "evidence/install-refresh-2026-12-29/CACHE-FINGERPRINT-VERIFY.json": {
                "ok": True, "created_at_utc": stamp,
            },
            self.aes_root / "evidence/install-refresh-2026-12-29/SEAT2-MOUNT-REFRESH.json": {
                "ok": True, "created_at_utc": stamp,
            },
            self.card20_root / "guardrails/VERIFICATION-RESULT-FINAL.json": {
                "ok": True, "generated_at_utc": stamp,
            },
            self.card20_root / "labels/LABEL-STATE.json": {
                "state": "REFERENCE_QUALIFIED_ACTIVE", "promotion_applied": True,
                "runtime_consumption_allowed": False, "updated_at_utc": stamp,
            },
            self.card20_root / "acceptance/OWNER-ACCEPTANCE-AMENDMENT.json": {
                "promotion_applied": True, "generated_at_utc": stamp,
            },
            self.card20_root / "ledger/PROMOTION-ACCOUNT-RECEIPT.json": {
                "event_count": 3, "generated_at_utc": stamp,
            },
        }
        for path, obj in fixture_files.items():
            atomic_write_json(path, obj)
        for cond in crit["card28_conditions"]:
            root = self.aes_root
            cond["sha256"] = file_sha256(root / cond["path"])
        for cond in crit["card20_conditions"]:
            root = self.card20_root
            cond["sha256"] = file_sha256(root / cond["path"])
        atomic_write_json(self.root / "config" / "activation-criteria.json", crit)
        self.criteria = crit
        self.crit_sha = file_sha256(self.root / "config" / "activation-criteria.json")
        atomic_write_json(self.root / "evidence" / "00-SHARED-RECEIPT-OPENING.json", {
            "event": {"payload": {"criteria_sha256": self.crit_sha}}
        })
        self.card_roots = {
            "AES_WORKSPACE": str(self.aes_root),
            "CARD20_ROOT": str(self.card20_root),
        }

    def tearDown(self):
        self.tmp.cleanup()

    def _gate(self) -> ActivationGate:
        return ActivationGate(
            self.root, self.criteria,
            state_path=self.root / "state" / "activation-state.json",
            expected_criteria_sha256=self.crit_sha,
            reset_verifier=lambda ref: ref.startswith("OWNER-"),
        )

    def _metrics(self):
        return good_shadow(self.now - timedelta(hours=73), self.now)

    def test_all_ready_enables_only_narrow_slice_and_kill_switch(self):
        gate = self._gate()
        res = gate.evaluate(
            shadow_metrics=self._metrics(),
            card_roots=self.card_roots,
            tailscale_receipt=good_tailscale(self.now),
            enforce_events=[],
            reconciler_output=good_reconciler(self.now),
            now=self.now,
            enable_recheck_fn=lambda: [],
        )
        self.assertTrue(res.ok, res.as_dict())
        self.assertEqual(res.mode, NARROW)
        st = gate.load_state()
        self.assertEqual(st["mode"], NARROW)
        self.assertEqual(st["category"], "LOW_RISK_READ_ONLY_CHECK")
        self.assertEqual(st["seat_cap"], 1)
        self.assertTrue(gate.can_dispatch())
        killed = gate.kill_switch("UNIT_KILL")
        self.assertTrue(killed.ok)
        self.assertEqual(killed.mode, COMPOSITE)
        self.assertLessEqual(killed.details["latency_ms"], 1000)
        self.assertFalse(gate.can_dispatch())
        # The kill switch latch must survive the next scheduled evaluation.
        after = gate.evaluate(
            shadow_metrics=self._metrics(), card_roots=self.card_roots,
            tailscale_receipt=good_tailscale(self.now), enforce_events=[],
            reconciler_output=good_reconciler(self.now), now=self.now,
            enable_recheck_fn=lambda: [],
        )
        self.assertFalse(after.ok)
        self.assertEqual(after.mode, COMPOSITE)
        self.assertFalse(gate.can_dispatch())
        reset = gate.reset_latch("OWNER-UNIT-RESET-001")
        self.assertTrue(reset["ok"])

    def test_guardrail_anomaly_rolls_back_and_30_items_ends(self):
        gate = self._gate()
        gate.evaluate(
            shadow_metrics=self._metrics(), card_roots=self.card_roots,
            tailscale_receipt=good_tailscale(self.now), enforce_events=[],
            reconciler_output=good_reconciler(self.now), now=self.now,
            enable_recheck_fn=lambda: [],
        )
        for _ in range(29):
            r = gate.record_item()
            self.assertTrue(r.ok)
        r30 = gate.record_item()
        self.assertFalse(r30.ok)
        self.assertEqual(r30.mode, COMPOSITE)
        self.assertEqual(r30.reason, "FIRST_30_ITEMS_GUARDRAIL_REVIEW")

        gate2 = ActivationGate(
            self.root, self.criteria,
            state_path=self.root / "state" / "activation-state-2.json",
            expected_criteria_sha256=self.crit_sha,
        )
        gate2.evaluate(
            shadow_metrics=self._metrics(), card_roots=self.card_roots,
            tailscale_receipt=good_tailscale(self.now), enforce_events=[],
            reconciler_output=good_reconciler(self.now), now=self.now,
            enable_recheck_fn=lambda: [],
        )
        anomaly = gate2.record_item(bypass=True)
        self.assertFalse(anomaly.ok)
        self.assertEqual(anomaly.mode, COMPOSITE)
        self.assertEqual(anomaly.reason, "GUARDRAIL_ANOMALY_AUTO_ROLLBACK")

    def test_enforce_change_freezes_new_dispatch_during_guardrail(self):
        gate = self._gate()
        gate.evaluate(
            shadow_metrics=self._metrics(), card_roots=self.card_roots,
            tailscale_receipt=good_tailscale(self.now), enforce_events=[],
            reconciler_output=good_reconciler(self.now), now=self.now,
            enable_recheck_fn=lambda: [],
        )
        changed = [{"event_type": "ENFORCE_STATE_CHANGED", "ts_utc": iso(self.now)}]
        res = gate.evaluate(
            shadow_metrics=self._metrics(), card_roots=self.card_roots,
            tailscale_receipt=good_tailscale(self.now), enforce_events=changed,
            reconciler_output=good_reconciler(self.now), now=self.now,
            enable_recheck_fn=lambda: changed,
        )
        self.assertFalse(res.ok)
        self.assertTrue(res.details.get("dispatch_frozen"))
        self.assertFalse(gate.can_dispatch())

    def test_any_missing_condition_keeps_composite(self):
        gate = self._gate()
        bad_ts = good_tailscale(self.now)
        bad_ts["serve"]["funnel_enabled"] = None
        res = gate.evaluate(
            shadow_metrics=self._metrics(), card_roots=self.card_roots,
            tailscale_receipt=bad_ts, enforce_events=[],
            reconciler_output=good_reconciler(self.now), now=self.now,
            enable_recheck_fn=lambda: [],
        )
        self.assertFalse(res.ok)
        self.assertEqual(res.mode, COMPOSITE)
        self.assertFalse(res.details.get("tailscale", {}).get("ok"))

    def test_bad_reconciler_never_enables_and_alerts(self):
        gate = self._gate()
        bad = copy.deepcopy(good_reconciler(self.now))
        bad["output_digest"] = "sha256:" + "0" * 64
        res = gate.evaluate(
            shadow_metrics=self._metrics(), card_roots=self.card_roots,
            tailscale_receipt=good_tailscale(self.now), enforce_events=[],
            reconciler_output=bad, now=self.now,
            enable_recheck_fn=lambda: [],
        )
        self.assertFalse(res.ok)
        self.assertEqual(res.mode, COMPOSITE)
        self.assertTrue(res.alerts)
        self.assertIn("RECEIPT_CORRUPT_DIGEST_MISMATCH", res.remaining_conditions)

    def test_tampered_criteria_digest_stays_composite(self):
        gate = ActivationGate(
            self.root, self.criteria,
            state_path=self.root / "state" / "activation-state-3.json",
            expected_criteria_sha256="0" * 64,
        )
        res = gate.evaluate(
            shadow_metrics=self._metrics(), card_roots=self.card_roots,
            tailscale_receipt=good_tailscale(self.now), enforce_events=[],
            reconciler_output=good_reconciler(self.now), now=self.now,
            enable_recheck_fn=lambda: [],
        )
        self.assertFalse(res.ok)
        self.assertEqual(res.mode, COMPOSITE)
        self.assertIn("CRITERIA_DIGEST_MISMATCH", res.remaining_conditions)

    def test_expansion_requires_operational_data_and_new_attestation(self):
        gate = self._gate()
        self.assertFalse(gate.request_expansion({})["ok"])
        self.assertFalse(gate.request_expansion({
            "reverified_from_operational_data": True
        })["ok"])


if __name__ == "__main__":
    unittest.main()
