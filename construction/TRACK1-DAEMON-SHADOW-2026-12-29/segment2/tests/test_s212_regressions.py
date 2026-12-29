from __future__ import annotations

import copy
import hashlib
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
    PINNED_CRITERIA_SHA256,
    enforce_events_in_window,
    evaluate_shadow_window,
    load_sleep_declarations,
    seal_shadow_metrics,
    verify_criteria_immutability,
)
from courier2.approval import (  # noqa: E402
    ApprovalBoundary,
    allowed_event_types_with_trust,
)
from courier2.canary import (  # noqa: E402
    BucketOwnershipRegistry,
    compute_denominator,
    is_synthetic,
)
from courier2.dispatch import CATEGORY_SEAT_TYPE  # noqa: E402
from courier2.journal import Journal, JournalPayloadRejected  # noqa: E402
from courier2.l1 import (  # noqa: E402
    L1ValidationError,
    decide,
    verify_event_callback,
)
from courier2.reconcile import compensation_apply_gate  # noqa: E402
from courier2.supervision import (  # noqa: E402
    build_winsw_xml,
    validate_winsw_xml,
)
from courier2.tailscale import ServeIdentityAuthorizer  # noqa: E402
from courier2.util import (  # noqa: E402
    atomic_write_json,
    canonical_json,
    file_sha256,
    read_json,
    sha256_prefixed,
)
from tests.test_s204_reconcile import (  # noqa: E402
    _bounded_observed,
    _original_spec,
)
from tests.test_s209_gate import (  # noqa: E402
    good_reconciler,
    good_shadow,
    good_tailscale,
    iso,
)


class Headers:
    def __init__(self, values):
        self.values = {k.lower(): v for k, v in values.items()}

    def get(self, key, default=None):
        return self.values.get(key.lower(), default)

    def items(self):
        return self.values.items()


class SecondSeatRegressionTests(unittest.TestCase):
    def test_f01_criteria_pin_cannot_be_rewritten_locally(self):
        crit = read_json(ROOT / "config" / "activation-criteria.json")
        self.assertEqual(file_sha256(ROOT / "config" / "activation-criteria.json"),
                         PINNED_CRITERIA_SHA256)
        with tempfile.TemporaryDirectory() as td:
            t = Path(td)
            (t / "config").mkdir()
            (t / "evidence").mkdir()
            tampered = copy.deepcopy(crit)
            tampered["shadow_window"]["min_n"] = 0
            atomic_write_json(t / "config" / "activation-criteria.json", tampered)
            # Even if attacker rewrites the co-located opening receipt pin...
            fake_sha = file_sha256(t / "config" / "activation-criteria.json")
            atomic_write_json(t / "evidence" / "00-SHARED-RECEIPT-OPENING.json", {
                "event": {"payload": {"criteria_sha256": fake_sha}}
            })
            immut = verify_criteria_immutability(t, None)
            self.assertFalse(immut["ok"])
            self.assertEqual(immut["expected_sha256"], PINNED_CRITERIA_SHA256)
        # In-memory tampering with pinned file untouched is also rejected.
        now = datetime.now(timezone.utc)
        with tempfile.TemporaryDirectory() as td:
            t = Path(td)
            (t / "config").mkdir()
            (t / "evidence").mkdir()
            atomic_write_json(t / "config" / "activation-criteria.json", crit)
            atomic_write_json(t / "evidence" / "00-SHARED-RECEIPT-OPENING.json", {
                "event": {"payload": {"criteria_sha256": PINNED_CRITERIA_SHA256}}
            })
            tampered = copy.deepcopy(crit)
            tampered["shadow_window"]["min_n"] = 0
            gate = ActivationGate(t, tampered, state_path=t / "state" / "s.json")
            res = gate.evaluate(
                shadow_metrics={}, card_roots={}, tailscale_receipt={},
                enforce_events=[], reconciler_output={}, now=now,
                enable_recheck_fn=lambda: [],
            )
            self.assertEqual(res.mode, COMPOSITE)
            self.assertIn("CRITERIA_IN_MEMORY_TAMPERED", res.remaining_conditions)

    def test_f02_future_events_and_unbounded_heartbeat_interval_rejected(self):
        now = datetime(2026, 12, 29, 12, 0, 0, tzinfo=timezone.utc)
        crit = copy.deepcopy(read_json(ROOT / "config" / "activation-criteria.json"))
        crit["shadow_window"]["start_utc"] = iso(now - timedelta(hours=1))
        metrics = {
            "expected_events": [{
                "work_order_id": f"WO-{i}", "observed": True,
                "misclassified": False, "synthetic": False,
                "ts_utc": iso(now + timedelta(hours=80)),
            } for i in range(60)],
            "heartbeat_samples": [{
                "ts_utc": iso(now - timedelta(hours=1)), "interval_seconds": 1e9,
            }],
            "declared_pc_sleep": [], "unresolved_escalations": [],
        }
        metrics = seal_shadow_metrics(metrics, event_ids=["regression-f02"])
        res = evaluate_shadow_window(metrics, crit, now=now)
        self.assertFalse(res["ok"])
        self.assertIn("SHADOW_EVENT_TIMESTAMP_IN_FUTURE", res["remaining_conditions"])
        self.assertIn("HEARTBEAT_INTERVAL_GT_300S_OR_INVALID", res["remaining_conditions"])
        self.assertLess(res["window_hours"], 2.0)

    def test_f07_arbitrary_pc_sleep_declaration_never_excluded(self):
        now = datetime(2026, 12, 29, 12, 0, 0, tzinfo=timezone.utc)
        crit = copy.deepcopy(read_json(ROOT / "config" / "activation-criteria.json"))
        start = now - timedelta(hours=73)
        crit["shadow_window"]["start_utc"] = iso(start)
        metrics = good_shadow(start, now)
        metrics["heartbeat_samples"] = metrics["heartbeat_samples"][:1]
        metrics["declared_pc_sleep"] = [{
            "start_utc": iso(start + timedelta(minutes=1)),
            "end_utc": iso(now), "declaration_ref": "ARBITRARY",
        }]
        metrics = seal_shadow_metrics(metrics, event_ids=["regression-f07"])
        res = evaluate_shadow_window(metrics, crit, now=now)
        self.assertFalse(res["ok"])
        self.assertEqual(res["rejected_sleep_exclusions"], 1)
        self.assertIn("UNDECLARED_OR_INVALID_PC_SLEEP_EXCLUSION_REJECTED_NOT_COUNTED",
                      res["remaining_conditions"])

    def test_f06_missing_identity_allowlist_fails_closed(self):
        raw = "token"
        authz = ServeIdentityAuthorizer({
            "identity_header_allowlist": ["Tailscale-User-Login"],
            "bearer_tokens": [{
                "sha256_hex": hashlib.sha256(raw.encode()).hexdigest(),
                "algorithm": "sha256", "active": True,
            }],
        })
        ok, code, reason = authz.authorize(Headers({
            "Tailscale-User-Login": "intruder@evil.tailnet",
            "Authorization": "Bearer " + raw,
        }), "127.0.0.1")
        self.assertFalse(ok)
        self.assertEqual(code, 403)
        self.assertEqual(reason, "IDENTITY_ALLOWLIST_EMPTY")

    def test_f09_two_registries_same_journal_reject_dual_true_at_claim(self):
        with tempfile.TemporaryDirectory() as td:
            j = Journal(Path(td) / "journal.sqlite")
            try:
                a = BucketOwnershipRegistry(j)
                b = BucketOwnershipRegistry(j)
                self.assertTrue(a.claim("LOW_RISK_READ_ONLY_CHECK", "CANARY_ENFORCE").accepted)
                rejected = b.claim("LOW_RISK_READ_ONLY_CHECK", "COURIER_DISPATCH")
                self.assertFalse(rejected.accepted)
                self.assertEqual(rejected.reason, "REJECTED_CATEGORY_ALREADY_OWNED")
            finally:
                j.close()

    def test_f03_compensation_apply_gate_ignores_caller_owner_dict(self):
        original = _original_spec()
        from courier2.reconcile import build_compensation
        comp = build_compensation(original, _bounded_observed())["compensation"]
        res = compensation_apply_gate(
            original, comp,
            approval_decision={"decision": "APPROVED", "approver_type": "OWNER"},
        )
        self.assertFalse(res["allowed_to_apply"])
        self.assertEqual(res["code"], "APPROVAL_REQUIRED_OWNER_ONLY")
        self.assertTrue(res["caller_approval_mapping_ignored"])

    def test_f04_daemon_sourced_trust_upgrade_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            j = Journal(Path(td) / "journal.sqlite",
                        allowed_event_types=allowed_event_types_with_trust())
            try:
                with self.assertRaises(JournalPayloadRejected):
                    j.append_event(
                        "L1_TRUST_UPGRADE",
                        {"authority": "L1", "trust": "trusted"},
                        state="TRUSTED", source="daemon",
                    )
                j.append_event(
                    "L1_TRUST_UPGRADE",
                    {"authority": "L1", "trust": "trusted"},
                    state="TRUSTED", source="l1",
                )
                guard = ApprovalBoundary(j, authority_verifier=lambda r, p: True)
                self.assertTrue(guard.is_trusted())
            finally:
                j.close()

    def test_f08_callback_event_must_exist_in_journal(self):
        from tests.test_s202_l1 import _sample_event
        event = _sample_event()
        with tempfile.TemporaryDirectory() as td:
            j = Journal(Path(td) / "journal.sqlite")
            try:
                with self.assertRaises(L1ValidationError) as ctx:
                    verify_event_callback(event, journal=j)
                self.assertIn("EVENT_ID_NOT_IN_JOURNAL", str(ctx.exception))
            finally:
                j.close()

    def test_f11_enforce_alternate_event_names_detected(self):
        crit = read_json(ROOT / "config" / "activation-criteria.json")
        now = datetime(2026, 12, 29, 12, 0, 0, tzinfo=timezone.utc)
        for name in ("FULL_ENFORCE_ACTIVATED_2026_12_29", "CARD5_FULL_ENFORCE_ENABLED"):
            ev = {"event_type": name, "ts_utc": iso(now), "payload": {}}
            self.assertFalse(enforce_events_in_window([ev], now, crit)["ok"], name)
        # Authorization/proposal records do not falsely trigger activation.
        auth = {"event_type": "BOARD_CARD5_FULL_ENFORCE_CONDITIONAL_STANDING_AUTHORIZATION",
                "ts_utc": iso(now), "payload": {"full_enforce_enabled": False}}
        self.assertTrue(enforce_events_in_window([auth], now, crit)["ok"])

    def test_f13_handwritten_narrow_state_cannot_dispatch(self):
        with tempfile.TemporaryDirectory() as td:
            t = Path(td)
            crit = read_json(ROOT / "config" / "activation-criteria.json")
            (t / "config").mkdir()
            atomic_write_json(t / "config" / "activation-criteria.json", crit)
            state_path = t / "state" / "activation-state.json"
            atomic_write_json(state_path, {
                "mode": NARROW, "enabled": True, "dispatch_frozen": False,
            })
            gate = ActivationGate(t, crit, state_path=state_path,
                                  expected_criteria_sha256=PINNED_CRITERIA_SHA256)
            self.assertFalse(gate.can_dispatch())

    def test_f15_synthetic_markers_broad_and_free_text_ignored(self):
        bad = [
            {"work_order_id": "WO-A", "synthetic": "true"},
            {"work_order_id": "WO-B", "synthetic": 1},
            {"work_order_id": "WO-C", "source": "MOCK"},
            {"work_order_id": "WO-D", "source": "DRILL"},
            {"work_order_id": "WO-SYN-E"},
        ]
        for item in bad:
            self.assertTrue(is_synthetic(item), item)
        real = {
            "work_order_id": "WO-REAL-1", "synthetic": False,
            "source": "ORCA_RECONCILIATION", "note": "synthetic mock drill",
        }
        self.assertFalse(is_synthetic(real))
        res = compute_denominator(bad + [real])
        self.assertEqual(res["denominator"], 1)

    def test_f16_winsw_artifact_has_no_placeholders_and_has_pythonpath(self):
        cfg = read_json(ROOT / "config" / "supervision.json")
        xml = build_winsw_xml(cfg)
        verdict = validate_winsw_xml(xml, cfg)
        self.assertTrue(verdict["ok"], verdict)
        self.assertNotIn("<segment2>", xml)
        self.assertIn('name="PYTHONPATH"', xml)

    def test_f17_category_typology_includes_new_isolated_categories(self):
        self.assertEqual(CATEGORY_SEAT_TYPE.get("CONTROLLED_ISOLATED_DRILL_INJECT"), "REAL_ISOLATED")
        self.assertEqual(CATEGORY_SEAT_TYPE.get("CONTROLLED_ISOLATED_DRILL_PULL"), "REAL_ISOLATED")

    def test_f18_l1_decide_list_reply_class_approval_flags_l1(self):
        res = decide({
            "envelope_id": "env_" + "a" * 32,
            "request_type": "DISPATCH_REQUEST",
            "ticket_id": "TRACK1-DAEMON-S2-2026-12-29",
            "work_order_id": "WO-L1-LIST-APPROVAL",
            "category": "LOW_RISK_READ_ONLY_CHECK",
            "target_seat": "seat_track1_s2_narrow_01",
            "partition": "segment2/drills/narrow-slice",
            "spec_hash": "sha256:" + "a" * 64,
            "idempotency_key": "idem_" + "b" * 32,
            "trust": "untrusted",
            "reply_class": ["APPROVAL"],
        })
        self.assertEqual(res["decision"], "DENY")
        self.assertTrue(res["requires_l1_review"])
        self.assertIn("APPROVAL_REPLY_CLASS_L1_ONLY", res["reason_codes"])

    def test_f19_enable_requires_fresh_enforce_recheck(self):
        with tempfile.TemporaryDirectory() as td:
            t = Path(td)
            (t / "config").mkdir()
            (t / "evidence").mkdir()
            crit = copy.deepcopy(read_json(ROOT / "config" / "activation-criteria.json"))
            now = datetime.now(timezone.utc)
            crit["shadow_window"]["start_utc"] = iso(now - timedelta(hours=73))
            # Build a fully passing fixture using the existing helper style.
            aes = t / "aes"
            c20 = t / "c20"
            stamp = iso(now)
            files = {
                aes / "evidence/install-refresh-2026-12-29/INSTALL-REFRESH-RECEIPT.json": {
                    "ok": True,
                    "baseline": {"subject_digest": "34feeb09f03c9338ed221baa619ba7d44f4f0b9c9847892450fb4b195ee4afb1"},
                    "fresh_session_smoke": {"ok": True}, "rollback_point": {"ok": True},
                    "created_at_utc": stamp,
                },
                aes / "evidence/install-refresh-2026-12-29/CACHE-FINGERPRINT-VERIFY.json": {"ok": True, "created_at_utc": stamp},
                aes / "evidence/install-refresh-2026-12-29/SEAT2-MOUNT-REFRESH.json": {"ok": True, "created_at_utc": stamp},
                c20 / "guardrails/VERIFICATION-RESULT-FINAL.json": {"ok": True, "generated_at_utc": stamp},
                c20 / "labels/LABEL-STATE.json": {
                    "state": "REFERENCE_QUALIFIED_ACTIVE", "promotion_applied": True,
                    "runtime_consumption_allowed": False, "updated_at_utc": stamp,
                },
                c20 / "acceptance/OWNER-ACCEPTANCE-AMENDMENT.json": {"promotion_applied": True, "generated_at_utc": stamp},
                c20 / "ledger/PROMOTION-ACCOUNT-RECEIPT.json": {"event_count": 3, "generated_at_utc": stamp},
            }
            for p, obj in files.items():
                atomic_write_json(p, obj)
            for c in crit["card28_conditions"]:
                c["sha256"] = file_sha256(aes / c["path"])
            for c in crit["card20_conditions"]:
                c["sha256"] = file_sha256(c20 / c["path"])
            atomic_write_json(t / "config" / "activation-criteria.json", crit)
            crit_sha = file_sha256(t / "config" / "activation-criteria.json")
            atomic_write_json(t / "evidence" / "00-SHARED-RECEIPT-OPENING.json", {
                "event": {"payload": {"criteria_sha256": crit_sha}}
            })
            gate = ActivationGate(
                t, crit, state_path=t / "state" / "activation-state.json",
                expected_criteria_sha256=crit_sha,
            )
            # Missing fresh recheck callback cannot enable.
            res = gate.evaluate(
                shadow_metrics=good_shadow(now - timedelta(hours=73), now),
                card_roots={"AES_WORKSPACE": str(aes), "CARD20_ROOT": str(c20)},
                tailscale_receipt=good_tailscale(now), enforce_events=[],
                reconciler_output=good_reconciler(now), now=now,
            )
            self.assertFalse(res.ok)
            self.assertIn("ENABLE_INSTANT_RECHECK_NOT_CONFIGURED", res.remaining_conditions)
            self.assertEqual(res.mode, COMPOSITE)

    def test_r2_shadow_metrics_without_journal_projection_rejected(self):
        now = datetime(2026, 12, 29, 12, 0, 0, tzinfo=timezone.utc)
        crit = copy.deepcopy(read_json(ROOT / "config" / "activation-criteria.json"))
        crit["shadow_window"]["start_utc"] = iso(now - timedelta(hours=73))
        raw = {
            "expected_events": [
                {"work_order_id": f"WO-{i}", "observed": True, "misclassified": False,
                 "synthetic": False, "ts_utc": iso(now)}
                for i in range(60)
            ],
            "heartbeat_samples": [
                {"ts_utc": iso(now - timedelta(seconds=300 * i)), "interval_seconds": 300}
                for i in range(0, 877)
            ],
            "declared_pc_sleep": [], "unresolved_escalations": [],
        }
        res = evaluate_shadow_window(raw, crit, now=now)
        self.assertFalse(res["ok"])
        self.assertIn("SHADOW_METRICS_UNAUTHENTICATED", res["remaining_conditions"])

    def test_r2_sleep_registry_is_code_pinned(self):
        with tempfile.TemporaryDirectory() as td:
            t = Path(td)
            (t / "config").mkdir()
            atomic_write_json(t / "config" / "pc-sleep-declarations.json", {
                "entries": [{
                    "declaration_ref": "FORGED",
                    "start_utc": iso(datetime.now(timezone.utc)),
                    "end_utc": iso(datetime.now(timezone.utc) + timedelta(hours=1)),
                    "recorded": True, "recorded_by": "OWNER",
                    "source": "DECLARED_PC_SLEEP",
                    "recorded_at_utc": iso(datetime.now(timezone.utc)),
                }]
            })
            self.assertEqual(load_sleep_declarations(t), [])

    def test_r2_default_boundary_rejects_unverified_trust_upgrade(self):
        with tempfile.TemporaryDirectory() as td:
            j = Journal(Path(td) / "journal.sqlite",
                        allowed_event_types=allowed_event_types_with_trust())
            try:
                j.append_event(
                    "L1_TRUST_UPGRADE",
                    {"authority": "L1", "trust": "trusted"},
                    state="TRUSTED", source="l1",
                )
                status = ApprovalBoundary(j).trust_status()
                self.assertFalse(status["trusted"])
                self.assertTrue(any(
                    "AUTHORITY_VERIFIER_UNAVAILABLE" in item["reasons"]
                    for item in status["rejected_events"]
                ))
            finally:
                j.close()

    def test_r2_self_digested_state_without_hmac_cannot_dispatch(self):
        with tempfile.TemporaryDirectory() as td:
            t = Path(td)
            crit = read_json(ROOT / "config" / "activation-criteria.json")
            (t / "config").mkdir()
            atomic_write_json(t / "config" / "activation-criteria.json", crit)
            state = {
                "schema": "TRACK1-S2-ACTIVATION-STATE/1",
                "mode": NARROW, "enabled": True, "dispatch_frozen": False,
                "kill_switch_triggered": False,
                "enabled_at_utc": iso(datetime.now(timezone.utc)),
                "category": "LOW_RISK_READ_ONLY_CHECK",
                "target_seats": ["seat_track1_s2_narrow_01"],
                "guardrail_hours": 72, "max_items_before_review": 30,
                "activation_evidence_digest": "sha256:" + "a" * 64,
            }
            state["state_digest"] = sha256_prefixed(canonical_json(state))
            sp = t / "state" / "activation-state.json"
            atomic_write_json(sp, state)
            gate = ActivationGate(
                t, crit, state_path=sp,
                expected_criteria_sha256=PINNED_CRITERIA_SHA256,
            )
            self.assertFalse(gate.can_dispatch())

    def test_r2_enforce_safe_word_evasion_events_detected(self):
        crit = read_json(ROOT / "config" / "activation-criteria.json")
        now = datetime(2026, 12, 29, 12, 0, 0, tzinfo=timezone.utc)
        for name in (
            "FULL_ENFORCE_ACTIVATED_EXIT_SHADOW",
            "CARD5_ENFORCE_MODE_ENABLED",
        ):
            ev = {"event_type": name, "ts_utc": iso(now), "payload": {}}
            self.assertFalse(enforce_events_in_window([ev], now, crit)["ok"], name)

    def test_r3_enforce_mode_transitions_and_payload_suppression_detected(self):
        crit = read_json(ROOT / "config" / "activation-criteria.json")
        now = datetime(2026, 12, 29, 12, 0, 0, tzinfo=timezone.utc)
        cases = [
            ("CARD5_ENFORCE_MODE_SWITCHED", {"to_mode": "FULL"}),
            ("CARD5_ENFORCE_MODE_CHANGED", {"mode": "FULL"}),
            ("ENFORCE_MODE_FULL", {}),
            ("CARD5_ENFORCE_MODE_ENABLED", {"full_enforce_enabled": False}),
            ("FULL_ENFORCE_ACTIVATED_EXIT_SHADOW", {"scope": "LOW_RISK_CANARY"}),
            ("CARD5_ENFORCE_MODE_ENABLED", {"mode": "CANARY"}),
        ]
        for name, payload in cases:
            ev = {"event_type": name, "ts_utc": iso(now), "payload": payload}
            self.assertFalse(enforce_events_in_window([ev], now, crit)["ok"], (name, payload))

    def test_r2_reset_latch_requires_injected_verifier(self):
        with tempfile.TemporaryDirectory() as td:
            t = Path(td)
            crit = read_json(ROOT / "config" / "activation-criteria.json")
            (t / "config").mkdir()
            atomic_write_json(t / "config" / "activation-criteria.json", crit)
            gate = ActivationGate(
                t, crit, state_path=t / "state" / "s.json",
                expected_criteria_sha256=PINNED_CRITERIA_SHA256,
            )
            res = gate.reset_latch("OWNER-FAKE-RESET")
            self.assertFalse(res["ok"])
            self.assertEqual(res["code"], "LATCH_RESET_VERIFIER_REQUIRED_OR_REJECTED")


if __name__ == "__main__":
    unittest.main()
