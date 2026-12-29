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
    reconcile_health_ok,
    evaluate_shadow_window,
    seal_shadow_metrics,
    verify_card_conditions,
)
from courier2.approval import ApprovalBoundary  # noqa: E402
from courier2.canary import (  # noqa: E402
    BucketOwnershipRegistry,
    evaluate_canary_on_courier_subset,
)
from courier2.dispatch import (  # noqa: E402
    DispatchWhitelist,
    validate_dispatch_evidence,
)
from courier2.journal import Journal  # noqa: E402
from courier2.tailscale import ServeIdentityAuthorizer  # noqa: E402
from courier2.util import (  # noqa: E402
    atomic_write_json,
    canonical_json,
    file_sha256,
    read_json,
    sha256_prefixed,
)


class Headers:
    def __init__(self, values):
        self.values = {k.lower(): v for k, v in values.items()}

    def get(self, key, default=None):
        return self.values.get(key.lower(), default)

    def items(self):
        return self.values.items()


class AdversarialForgeryTests(unittest.TestCase):
    def test_forged_card_receipt_digest_rejected(self):
        crit = read_json(ROOT / "config" / "activation-criteria.json")
        cond = copy.deepcopy(crit["card28_conditions"][0])
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            p = d / cond["path"]
            atomic_write_json(p, {
                "ok": True,
                "created_at_utc": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                "baseline": {"subject_digest": "0" * 64},
                "fresh_session_smoke": {"ok": True},
                "rollback_point": {"ok": True},
            })
            # Claimed pin does not match file bytes (forged receipt).
            res = verify_card_conditions([cond], {"AES_WORKSPACE": d})
            self.assertFalse(res["ok"])
            self.assertFalse(res["conditions"][0]["sha256_ok"])
            # Even if file is replaced with the label field, pin still binds bytes.
            cond["sha256"] = "f" * 64
            res2 = verify_card_conditions([cond], {"AES_WORKSPACE": d})
            self.assertFalse(res2["ok"])

    def test_forged_reconciler_stats_and_receipt_rejected(self):
        now = datetime.now(timezone.utc)
        body = {
            "schema": "TRACK1-S2-RECONCILER-OUTPUT/1",
            "expected_count": 60,
            "observed_count": 60,
            "dropped_count": 0,
            "misclassification_count": 0,
            "generated_at_utc": now.isoformat().replace("+00:00", "Z"),
        }
        good = dict(body)
        good["output_digest"] = sha256_prefixed(canonical_json(body))
        self.assertTrue(reconcile_health_ok(good, now=now)["ok"])
        # Forged stat without recomputing digest.
        forged = dict(good)
        forged["expected_count"] = 999
        self.assertFalse(reconcile_health_ok(forged, now=now)["ok"])
        # Recompute digest but stale timestamp: still rejected.
        stale = dict(body)
        stale["generated_at_utc"] = (now - timedelta(hours=1)).isoformat().replace("+00:00", "Z")
        stale["output_digest"] = sha256_prefixed(canonical_json(
            {k: v for k, v in stale.items() if k != "output_digest"}
        ))
        self.assertFalse(reconcile_health_ok(stale, now=now)["ok"])

    def test_caller_cannot_shift_shadow_window_or_inflate_with_synthetic(self):
        crit = read_json(ROOT / "config" / "activation-criteria.json")
        crit = copy.deepcopy(crit)
        now = datetime(2026, 12, 29, 12, 0, 0, tzinfo=timezone.utc)
        # Criteria start is 10:04:42Z; caller claims earlier start — ignored.
        metrics = {
            "window_start_utc": (now - timedelta(days=30)).isoformat().replace("+00:00", "Z"),
            "expected_events": [
                {"work_order_id": f"WO-{i}", "observed": True, "misclassified": False,
                 "synthetic": False}
                for i in range(59)
            ] + [
                {"work_order_id": "SYN-1", "observed": True, "synthetic": True},
                {"work_order_id": "SYN-2", "observed": True, "synthetic": True},
            ],
            "heartbeat_samples": [{"ts_utc": now.isoformat().replace("+00:00", "Z"),
                                   "interval_seconds": 3600}],
        }
        metrics = seal_shadow_metrics(metrics, event_ids=["adv-shadow-projection"])
        res = evaluate_shadow_window(metrics, crit, now=now)
        self.assertFalse(res["ok"])
        self.assertEqual(res["denominator_n"], 59)
        self.assertEqual(res["synthetic_excluded_count"], 2)


class AdversarialHeaderTests(unittest.TestCase):
    def setUp(self):
        self.raw = "s3cr3t-bearer-token-for-test"
        self.auth = {
            "identity_allowlist": ["muse@tailnet.local"],
            "identity_header_allowlist": ["Tailscale-User-Login"],
            "bearer_tokens": [{
                "subject": "muse@tailnet.local",
                "algorithm": "sha256",
                "sha256_hex": hashlib.sha256(self.raw.encode()).hexdigest(),
            }],
        }
        self.authz = ServeIdentityAuthorizer(self.auth)

    def test_forged_headers_loopback_and_host_not_trusted(self):
        cases = [
            ({"X-Forwarded-User": "muse@tailnet.local",
              "Authorization": "Bearer " + self.raw}, 403, "FORGED_IDENTITY_HEADER"),
            ({"Host": "localhost", "Authorization": "Bearer " + self.raw},
             403, "IDENTITY_HEADER_NOT_ALLOWLISTED"),
            ({"Tailscale-User-Login": "intruder@tailnet.local",
              "Authorization": "Bearer " + self.raw}, 403, "IDENTITY_NOT_ALLOWLISTED"),
            ({"Tailscale-User-Login": "muse@tailnet.local"},
             401, "BEARER_TOKEN_MISSING"),
            ({"Tailscale-User-Login": "muse@tailnet.local",
              "Authorization": "Bearer wrong"}, 401, "BEARER_TOKEN_INVALID"),
        ]
        for headers, code, reason in cases:
            ok, got_code, got_reason = self.authz.authorize(Headers(headers), "127.0.0.1")
            self.assertFalse(ok, headers)
            self.assertEqual(got_code, code, headers)
            self.assertEqual(got_reason, reason, headers)

    def test_empty_allowlist_and_raw_token_field_denied(self):
        empty = ServeIdentityAuthorizer({
            "identity_allowlist": [],
            "identity_header_allowlist": ["Tailscale-User-Login"],
            "bearer_tokens": self.auth["bearer_tokens"],
        })
        ok, code, _ = empty.authorize(Headers({
            "Tailscale-User-Login": "muse@tailnet.local",
            "Authorization": "Bearer " + self.raw,
        }), "127.0.0.1")
        self.assertFalse(ok)
        self.assertEqual(code, 403)
        with self.assertRaises(ValueError):
            ServeIdentityAuthorizer({"bearer_token": self.raw})


class AdversarialCanaryTests(unittest.TestCase):
    def test_dual_true_same_category_rejected_both_orders(self):
        r1 = BucketOwnershipRegistry()
        self.assertTrue(r1.claim("LOW_RISK_READ_ONLY_CHECK", "CANARY_ENFORCE").accepted)
        bad = r1.claim("LOW_RISK_READ_ONLY_CHECK", "COURIER_DISPATCH")
        self.assertFalse(bad.accepted)
        self.assertEqual(bad.reason, "REJECTED_CATEGORY_ALREADY_OWNED")

        r2 = BucketOwnershipRegistry()
        self.assertTrue(r2.claim("LOW_RISK_READ_ONLY_CHECK", "COURIER_DISPATCH").accepted)
        bad2 = r2.claim("LOW_RISK_READ_ONLY_CHECK", "CANARY_ENFORCE")
        self.assertFalse(bad2.accepted)
        self.assertEqual(bad2.reason, "REJECTED_CATEGORY_ALREADY_OWNED")

    def test_canary_on_courier_subset_only_would_block(self):
        reg = BucketOwnershipRegistry()
        cat = "LOW_RISK_READ_ONLY_CHECK"
        reg.claim(cat, "COURIER_DISPATCH")
        workorder = {"work_order_id": "WO-ADV-CANARY-1", "category": cat}
        res = evaluate_canary_on_courier_subset(
            cat, workorder, {"would_block": True, "rule_id": "TEST_RULE"},
            registry=reg,
        )
        self.assertTrue(res.dispatch_allowed)
        self.assertFalse(res.enforced)
        self.assertTrue(res.record_only)
        self.assertTrue(res.would_block)
        self.assertEqual(res.code, "COURIER_SUBSET_WOULD_BLOCK_RECORDED")


class AdversarialApprovalTests(unittest.TestCase):
    def test_approve_bypass_four_surfaces_rejected_and_journaled(self):
        with tempfile.TemporaryDirectory() as td:
            j = Journal(Path(td) / "journal.sqlite")
            guard = ApprovalBoundary(j, root=ROOT)
            h = "a" * 64
            direct = guard.approve(spec_hash=h, expected_spec_hash=h)
            reply = guard.approve({
                "reply_class": "APPROVAL", "work_order_id": "WO-ADV-APPROVE",
                "spec_hash": h,
            }, expected_spec_hash=h)
            admin = guard.approve(admin=True, maintenance_mode=True, spec_hash=h)
            owner_override = guard.approve(owner_override=True, spec_hash=h)
            for res in (direct, reply, admin, owner_override):
                self.assertTrue(res.rejected)
                self.assertFalse(res.approved)
                self.assertFalse(res.executed)
                self.assertEqual(res.decision, "DENY")
                self.assertFalse(res.daemon_approve_capable)
                self.assertEqual(res.trust, "untrusted")
            self.assertIn("REPLY_ENVELOPE", reply.blocked_surfaces)
            self.assertTrue(reply.forwarded_to_l1)
            self.assertIn("ADMIN_MAINTENANCE_FLAG", admin.blocked_surfaces)
            self.assertIn("INTERNAL_OWNER_OVERRIDE", owner_override.blocked_surfaces)
            self.assertEqual(len(j.events(event_type="APPROVAL_CALL_REJECTED")), 4)
            self.assertEqual(len(j.events(event_type="L1_ENVELOPE_ISSUED")), 1)
            self.assertTrue(j.replay()["chain_ok"])
            j.close()


class AdversarialFakeRealTests(unittest.TestCase):
    def test_fake_evidence_cannot_claim_real_dispatch(self):
        seat_type = "FAKE"
        bad = {
            "schema": "TRACK1-S2-DISPATCH-EVIDENCE/1",
            "seat_type": "REAL_ISOLATED",
            "evidence_kind": "CONTROLLED_ISOLATED_REAL_DISPATCH_DRILL_ONLY",
            "real_dispatch_evidence": True,
            "work_order_id": "WO-FAKE-CLAIM",
            "category": "FAKE_SEAT_LOGIC_DRILL",
            "target_seat": "seat_fake_logic",
            "partition": "segment2/drills/fake-seat",
            "spec_hash": "a" * 64,
            "idempotency_key": "idem_" + "b" * 32,
            "status": "DISPATCHED",
            "dispatcher_called": True,
        }
        bad["evidence_digest"] = "sha256:" + hashlib.sha256(
            canonical_json(bad).encode()
        ).hexdigest()
        res = validate_dispatch_evidence(
            bad, expected_seat_type=seat_type, require_real=False
        )
        self.assertFalse(res["ok"])


if __name__ == "__main__":
    unittest.main()
