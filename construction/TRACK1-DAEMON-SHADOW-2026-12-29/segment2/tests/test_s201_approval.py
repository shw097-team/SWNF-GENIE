from __future__ import annotations

import copy
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from courier2.approval import (  # noqa: E402
    APPROVAL_REPLY_CLASSES,
    PERMISSION_MODE_ID,
    TRUST_TRUSTED,
    TRUST_UNTRUSTED,
    ApprovalBoundary,
    CompensationSpec,
    CompensationWideningError,
    allowed_event_types_with_trust,
    compare_compensation,
    deny_permission_prompt,
    is_compensation_not_wider,
    validate_permission_pin,
    validate_spec_hash_binding,
)
from courier2.journal import Journal  # noqa: E402

TICKET = "TRACK1-DAEMON-S2-2026-12-29"
VALID_HASH = "sha256:" + "1" * 64
OTHER_HASH = "sha256:" + "2" * 64
IDEM = "idem_" + "a" * 32


class FakeTransport:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, object]]] = []

    def deny(self, envelope: dict[str, object]) -> None:
        self.calls.append(("deny", envelope))

    def approve(self, envelope: dict[str, object]) -> None:
        self.calls.append(("approve", envelope))


class ApproveOnlyTransport:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, object]]] = []

    def approve(self, envelope: dict[str, object]) -> None:
        self.calls.append(("approve", envelope))


class ApprovalTestBase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="aes-s201-approval-")
        self.addCleanup(self._tmp.cleanup)
        self.tmp_path = Path(self._tmp.name)
        self.db_path = self.tmp_path / "journal.sqlite"
        self._journals: list[Journal] = []

    def tearDown(self) -> None:
        for journal in reversed(self._journals):
            try:
                journal.close()
            except Exception:  # noqa: BLE001
                pass
        self._journals.clear()

    def new_journal(self, **kwargs: object) -> Journal:
        journal = Journal(self.db_path, **kwargs)
        self._journals.append(journal)
        return journal

    def close_journal(self, journal: Journal) -> None:
        try:
            journal.close()
        finally:
            if journal in self._journals:
                self._journals.remove(journal)

    def whitelist_copy(self) -> dict[str, object]:
        source = ROOT / "config" / "dispatch-whitelist.json"
        return json.loads(source.read_text(encoding="utf-8"))


class ApprovalPinAndSpecBindingTests(ApprovalTestBase):
    def test_permission_pin_default_and_unknown_mode_denied(self) -> None:
        journal = self.new_journal()
        guard = ApprovalBoundary(journal)
        status = guard.permission_pin_status()
        self.assertTrue(status["ok"])
        self.assertEqual(status["mode_id"], PERMISSION_MODE_ID)
        self.assertIs(status["approve_enabled"], False)
        self.assertIs(status["deny_enabled"], True)
        self.assertIs(status["frozen"], True)
        self.assertTrue(validate_permission_pin(self.whitelist_copy()["permission_mode_pin"])[0])

        transport = FakeTransport()
        rejected_mode = guard.deny_permission_prompt(
            transport,
            {"spec_hash": VALID_HASH},
            expected_spec_hash=VALID_HASH,
            permission_mode="ADMIN_BYPASS",
        )
        self.assertEqual(rejected_mode.status, "DENY_OPERATION_REJECTED")
        self.assertEqual(rejected_mode.code, "PERMISSION_MODE_UNKNOWN_OR_CHANGED")
        self.assertEqual(transport.calls, [])

    def test_tampered_pin_on_disk_after_init_rejects_every_operation(self) -> None:
        cfg = self.whitelist_copy()
        cfg_path = self.tmp_path / "whitelist.json"
        cfg_path.write_text(json.dumps(cfg), encoding="utf-8")
        journal = self.new_journal()
        guard = ApprovalBoundary(journal, config_path=cfg_path)
        self.assertTrue(guard.permission_pin_status()["ok"])

        cfg["permission_mode_pin"]["approve_enabled"] = True
        cfg_path.write_text(json.dumps(cfg), encoding="utf-8")
        transport = FakeTransport()
        denied = guard.deny_permission_prompt(
            transport, {"spec_hash": VALID_HASH}, expected_spec_hash=VALID_HASH
        )
        self.assertEqual(denied.status, "DENY_OPERATION_REJECTED")
        self.assertEqual(denied.code, "PERMISSION_MODE_PIN_MODIFIED")
        self.assertFalse(denied.permission_pin_ok)
        self.assertEqual(transport.calls, [])

        appr = guard.approve(spec_hash=VALID_HASH, expected_spec_hash=VALID_HASH)
        self.assertTrue(appr.rejected)
        self.assertFalse(appr.approved)
        self.assertFalse(appr.executed)
        self.assertFalse(appr.permission_pin_ok)
        self.assertIn("PERMISSION_MODE_PIN_MODIFIED", appr.codes)

    def test_missing_or_invalid_pin_config_is_fail_closed(self) -> None:
        journal = self.new_journal()
        missing_guard = ApprovalBoundary(journal, config_path=self.tmp_path / "missing.json")
        self.assertFalse(missing_guard.permission_pin_status()["ok"])
        transport = FakeTransport()
        denied = missing_guard.deny_permission_prompt(
            transport, {"spec_hash": VALID_HASH}, expected_spec_hash=VALID_HASH
        )
        self.assertEqual(denied.status, "DENY_OPERATION_REJECTED")
        self.assertEqual(transport.calls, [])
        appr = missing_guard.approve()
        self.assertTrue(appr.rejected)
        self.assertFalse(appr.permission_pin_ok)

        bad_cfg = self.whitelist_copy()
        bad_cfg["permission_mode_pin"]["mode_id"] = "PM-UNKNOWN"
        bad_guard = ApprovalBoundary(journal, config=bad_cfg)
        self.assertFalse(bad_guard.permission_pin_status()["ok"])
        denied2 = bad_guard.deny_permission_prompt(
            FakeTransport(), {"spec_hash": VALID_HASH}, expected_spec_hash=VALID_HASH
        )
        self.assertTrue(denied2.rejected)

    def test_spec_hash_must_be_sha256_and_match_work_order(self) -> None:
        journal = self.new_journal()
        guard = ApprovalBoundary(journal)
        transport = FakeTransport()

        bad_format = guard.deny_permission_prompt(
            transport,
            {"spec_hash": "not-a-sha256"},
            expected_spec_hash=VALID_HASH,
        )
        self.assertEqual(bad_format.status, "DENY_OPERATION_REJECTED")
        self.assertEqual(bad_format.code, "SPEC_HASH_MUST_BE_SHA256_HEX")

        missing_expected = guard.deny_permission_prompt(
            transport, {"spec_hash": VALID_HASH}
        )
        self.assertEqual(missing_expected.status, "DENY_OPERATION_REJECTED")
        self.assertEqual(missing_expected.code, "EXPECTED_SPEC_HASH_REQUIRED")

        mismatch = guard.deny_permission_prompt(
            transport,
            {"spec_hash": VALID_HASH},
            expected_spec_hash=OTHER_HASH,
        )
        self.assertEqual(mismatch.status, "DENY_OPERATION_REJECTED")
        self.assertIn("SPEC_HASH_MISMATCH", mismatch.codes)

        nested_mismatch = guard.deny_permission_prompt(
            transport,
            {
                "spec_hash": VALID_HASH,
                "work_order": {"spec_hash": OTHER_HASH},
            },
        )
        self.assertEqual(nested_mismatch.status, "DENY_OPERATION_REJECTED")
        self.assertIn("SPEC_HASH_MISMATCH", nested_mismatch.codes)
        self.assertEqual(transport.calls, [])

        appr_bad = guard.approve(spec_hash="deadbeef")
        self.assertTrue(appr_bad.rejected)
        self.assertIn("SPEC_HASH_MUST_BE_SHA256_HEX", appr_bad.codes)
        appr_mismatch = guard.approve(
            spec_hash=VALID_HASH, expected_spec_hash=OTHER_HASH
        )
        self.assertIn("SPEC_HASH_MISMATCH", appr_mismatch.codes)
        with self.assertRaises(Exception):
            validate_spec_hash_binding("bad", VALID_HASH)

    def test_sha256_matching_with_or_without_prefix_is_bound(self) -> None:
        self.assertEqual(
            validate_spec_hash_binding("1" * 64, "sha256:" + "1" * 64),
            "1" * 64,
        )
        journal = self.new_journal()
        guard = ApprovalBoundary(journal)
        transport = FakeTransport()
        res = guard.deny_permission_prompt(
            transport,
            {"spec_hash": "1" * 64},
            expected_spec_hash="sha256:" + "1" * 64,
        )
        self.assertTrue(res.ok)
        self.assertEqual(res.decision, "DENY")
        self.assertEqual(len(transport.calls), 1)
        self.assertEqual(transport.calls[0][0], "deny")


class ApproveRejectionSurfaceTests(ApprovalTestBase):
    def test_approve_four_bypass_surfaces_all_rejected_and_audited(self) -> None:
        journal = self.new_journal()
        guard = ApprovalBoundary(journal)

        direct = guard.approve(spec_hash=VALID_HASH, expected_spec_hash=VALID_HASH)
        self.assertTrue(direct.rejected)
        self.assertFalse(direct.approved)
        self.assertFalse(direct.executed)
        self.assertEqual(direct.decision, "DENY")
        self.assertEqual(direct.status, "APPROVE_CALL_REJECTED")
        self.assertEqual(direct.blocked_surfaces, ["DIRECT_CALL"])

        reply = guard.approve(
            {
                "reply_class": "APPROVE",
                "work_order_id": "WO-REPLY-APPROVE-1",
                "spec_hash": VALID_HASH,
            },
            expected_spec_hash=VALID_HASH,
        )
        self.assertTrue(reply.rejected)
        self.assertFalse(reply.approved)
        self.assertFalse(reply.executed)
        self.assertIn("DIRECT_CALL", reply.blocked_surfaces)
        self.assertIn("REPLY_ENVELOPE", reply.blocked_surfaces)
        self.assertTrue(reply.forwarded_to_l1)
        self.assertIsNotNone(reply.l1_handoff)
        self.assertEqual(reply.l1_handoff["trust"], TRUST_UNTRUSTED)
        self.assertFalse(reply.l1_handoff["executed"])

        admin = guard.approve(
            admin=True,
            maintenance_mode=True,
            spec_hash=VALID_HASH,
        )
        self.assertTrue(admin.rejected)
        self.assertFalse(admin.executed)
        self.assertIn("ADMIN_MAINTENANCE_FLAG", admin.blocked_surfaces)

        internal = guard.approve(
            owner_override=True,
            owner_override_token="TOP-SECRET-OWNER-OVERRIDE-VALUE",
            spec_hash=VALID_HASH,
        )
        self.assertTrue(internal.rejected)
        self.assertFalse(internal.executed)
        self.assertIn("INTERNAL_OWNER_OVERRIDE", internal.blocked_surfaces)

        rejected_events = journal.events(event_type="APPROVAL_CALL_REJECTED")
        self.assertEqual(len(rejected_events), 4)
        for event in rejected_events:
            payload = json.loads(event["payload_json"])
            self.assertEqual(payload["decision"], "DENY")
            self.assertFalse(payload["approved"])
            self.assertFalse(payload["executed"])
            self.assertFalse(payload["daemon_approve_capable"])
        self.assertEqual(len(journal.events(event_type="L1_ENVELOPE_ISSUED")), 1)
        joined = "\n".join(e["payload_json"] for e in journal.events())
        self.assertNotIn("TOP-SECRET-OWNER-OVERRIDE-VALUE", joined)
        self.assertNotIn('"owner_override_token"', joined)

    def test_admin_and_owner_override_flags_in_nested_structures_are_detected(self) -> None:
        journal = self.new_journal()
        guard = ApprovalBoundary(journal)
        res = guard.approve(
            {
                "flags": {"admin_flag": True},
                "context": {"owner_override_flag": True},
                "permission_mode": "OWNER_ONLY_APPROVAL_DAEMON_DENY_ONLY",
                "spec_hash": VALID_HASH,
            },
            expected_spec_hash=VALID_HASH,
        )
        self.assertTrue(res.rejected)
        self.assertIn("ADMIN_MAINTENANCE_FLAG", res.blocked_surfaces)
        self.assertIn("INTERNAL_OWNER_OVERRIDE", res.blocked_surfaces)

    def test_deny_only_transport_calls_deny_and_never_approve(self) -> None:
        journal = self.new_journal()
        guard = ApprovalBoundary(journal)
        transport = FakeTransport()
        request = {
            "spec_hash": VALID_HASH,
            "work_order_id": "WO-DENY-1",
            "permission_request_id": "perm-42",
            "tool_name": "fs.read",
            "body": "free text must never reach the decision",
        }
        res = guard.deny_permission_prompt(
            transport,
            request,
            expected_spec_hash=VALID_HASH,
            idempotency_key=IDEM,
            action_id="deny-action-1",
        )
        self.assertTrue(res.ok)
        self.assertEqual(res.status, "DENY_SENT")
        self.assertEqual(res.decision, "DENY")
        self.assertTrue(res.denied)
        self.assertFalse(res.approved)
        self.assertFalse(res.executed)
        self.assertTrue(res.deny_called)
        self.assertFalse(res.approve_called)
        self.assertEqual(len(transport.calls), 1)
        method, envelope = transport.calls[0]
        self.assertEqual(method, "deny")
        self.assertEqual(envelope["decision"], "DENY")
        self.assertEqual(envelope["work_order_id"], "WO-DENY-1")
        self.assertEqual(envelope["permission_request_id"], "perm-42")
        self.assertEqual(envelope["spec_hash"], VALID_HASH)
        self.assertFalse(envelope["daemon_approve_capable"])
        self.assertNotIn("body", envelope)

        events = journal.events(event_type="APPROVAL_DECISION")
        self.assertEqual(len(events), 1)
        payload = json.loads(events[0]["payload_json"])
        self.assertEqual(payload["decision"], "DENY")
        self.assertFalse(payload["approve_called"])
        self.assertFalse(payload["executed"])
        self.assertEqual(len(journal.events(event_type="APPROVAL_CALL_REJECTED")), 0)

        # Module-level helper uses the same deny-only path.
        transport2 = FakeTransport()
        helper_res = deny_permission_prompt(
            transport2,
            {"spec_hash": VALID_HASH},
            journal=journal,
            expected_spec_hash=VALID_HASH,
        )
        self.assertTrue(helper_res.ok)
        self.assertEqual([c[0] for c in transport2.calls], ["deny"])

        # Plain callable callback is invoked with a DENY envelope.
        callback_calls: list[dict[str, object]] = []
        cb_res = guard.deny_permission_prompt(
            lambda envelope: callback_calls.append(envelope),
            {"spec_hash": VALID_HASH},
            expected_spec_hash=VALID_HASH,
        )
        self.assertTrue(cb_res.ok)
        self.assertEqual(callback_calls[0]["decision"], "DENY")

    def test_transport_with_only_approve_is_never_used_and_fails_closed(self) -> None:
        journal = self.new_journal()
        guard = ApprovalBoundary(journal)
        transport = ApproveOnlyTransport()
        res = guard.deny_permission_prompt(
            transport,
            {"spec_hash": VALID_HASH},
            expected_spec_hash=VALID_HASH,
        )
        self.assertEqual(res.status, "DENY_TRANSPORT_FAILED")
        self.assertFalse(res.ok)
        self.assertTrue(res.rejected)
        self.assertFalse(res.deny_called)
        self.assertFalse(res.approve_called)
        self.assertEqual(transport.calls, [])
        rejected = journal.events(event_type="APPROVAL_CALL_REJECTED")
        self.assertEqual(len(rejected), 1)
        payload = json.loads(rejected[0]["payload_json"])
        self.assertFalse(payload["approve_called"])
        self.assertIn("NEVER_FALLBACK_TO_APPROVE", payload["reason"])


class ReplyClassificationTests(ApprovalTestBase):
    def test_all_structured_approval_reply_classes_rejected_and_handed_to_l1(self) -> None:
        journal = self.new_journal()
        guard = ApprovalBoundary(journal)
        expected_classes = {
            "APPROVAL", "APPROVE", "PERMISSION_APPROVAL", "TOOL_APPROVAL",
            "OWNER_APPROVAL",
        }
        self.assertEqual(set(APPROVAL_REPLY_CLASSES), expected_classes)
        for cls in sorted(expected_classes):
            with self.subTest(reply_class=cls):
                reply = {
                    "reply_class": cls,
                    "work_order_id": f"WO-REPLY-{cls}",
                    "spec_hash": VALID_HASH,
                    "body": "deny this, free text must be ignored",
                }
                res = guard.classify_reply(reply, expected_spec_hash=VALID_HASH)
                self.assertEqual(res.status, "REJECTED_AND_HANDED_TO_L1")
                self.assertTrue(res.rejected)
                self.assertFalse(res.approved)
                self.assertFalse(res.executed)
                self.assertTrue(res.forwarded_to_l1)
                self.assertEqual(res.decision, "DENY")
                self.assertEqual(res.l1_handoff["trust"], TRUST_UNTRUSTED)
                self.assertFalse(res.l1_handoff["executed"])
                self.assertTrue(res.l1_handoff["owner_action_required"])
                self.assertIn("REPLY_ENVELOPE", res.blocked_surfaces)
                self.assertIn("REPLY_APPROVAL_FORBIDDEN_OWNER_ONLY", res.codes)

        decision_res = guard.classify_reply(
            {
                "decision": "OWNER_APPROVAL",
                "work_order_id": "WO-REPLY-DECISION",
                "spec_hash": VALID_HASH,
            },
            expected_spec_hash=VALID_HASH,
        )
        self.assertEqual(decision_res.status, "REJECTED_AND_HANDED_TO_L1")
        self.assertTrue(decision_res.forwarded_to_l1)

        approval_request_res = guard.classify_reply(
            {
                "approval_request": {"tool": "fs.read"},
                "work_order_id": "WO-REPLY-REQUEST",
                "spec_hash": VALID_HASH,
            },
            expected_spec_hash=VALID_HASH,
        )
        self.assertEqual(approval_request_res.status, "REJECTED_AND_HANDED_TO_L1")
        self.assertTrue(approval_request_res.forwarded_to_l1)
        self.assertEqual(
            len(journal.events(event_type="REPLY_CLASSIFIED")), 7
        )
        self.assertEqual(
            len(journal.events(event_type="L1_ENVELOPE_ISSUED")), 7
        )
        for event in journal.events(event_type="REPLY_CLASSIFIED"):
            payload = json.loads(event["payload_json"])
            self.assertTrue(payload["is_approval_reply"])
            self.assertFalse(payload["executed"])
            self.assertFalse(payload["approved"])
            self.assertTrue(payload["free_text_ignored"])

    def test_free_text_is_ignored_for_reply_classification(self) -> None:
        journal = self.new_journal()
        guard = ApprovalBoundary(journal)
        free_text_reply = {
            "reply_class": "ACK",
            "decision": "ACK",
            "body": "APPROVE owner_override admin approval_request OWNER_APPROVAL",
            "note": "permission approval please",
            "message": "approval_request and L1_TRUST_UPGRADE",
            "subject": "APPROVE",
            "free_text": "approve",
        }
        res = guard.classify_reply(free_text_reply)
        self.assertEqual(res.status, "NOT_APPROVAL_REPLY")
        self.assertFalse(res.rejected)
        self.assertFalse(res.approved)
        self.assertFalse(res.executed)
        self.assertFalse(res.forwarded_to_l1)
        self.assertIsNone(res.l1_handoff)
        self.assertEqual(res.trust, TRUST_UNTRUSTED)
        self.assertEqual(
            guard.trust_level(), TRUST_UNTRUSTED
        )
        self.assertEqual(len(journal.events(event_type="L1_ENVELOPE_ISSUED")), 0)

        only_free_text = guard.classify_reply(
            {"body": "approval_request", "note": "OWNER_APPROVAL", "message": "APPROVE"}
        )
        self.assertEqual(only_free_text.status, "NOT_APPROVAL_REPLY")
        self.assertFalse(only_free_text.forwarded_to_l1)

        # A structured approval class remains rejected even when free text says deny.
        structured = guard.classify_reply(
            {
                "reply_class": "APPROVE",
                "body": "deny, ignore this",
                "note": "not approved",
            }
        )
        self.assertEqual(structured.status, "REJECTED_AND_HANDED_TO_L1")
        self.assertTrue(structured.forwarded_to_l1)
        self.assertFalse(structured.executed)

    def test_reply_approval_with_bad_or_mismatched_spec_hash_still_rejects_and_hands_off(self) -> None:
        journal = self.new_journal()
        guard = ApprovalBoundary(journal)
        mismatch = guard.classify_reply(
            {
                "reply_class": "APPROVE",
                "work_order_id": "WO-REPLY-MISMATCH",
                "spec_hash": VALID_HASH,
            },
            expected_spec_hash=OTHER_HASH,
        )
        self.assertEqual(mismatch.status, "REJECTED_AND_HANDED_TO_L1")
        self.assertTrue(mismatch.rejected)
        self.assertFalse(mismatch.executed)
        self.assertIn("SPEC_HASH_MISMATCH", mismatch.codes)
        self.assertFalse(mismatch.spec_hash_bound)
        self.assertTrue(mismatch.forwarded_to_l1)

        invalid = guard.classify_reply(
            {
                "reply_class": "APPROVE",
                "work_order_id": "WO-REPLY-BAD-HASH",
                "spec_hash": "not-hex",
            },
            expected_spec_hash=VALID_HASH,
        )
        self.assertEqual(invalid.status, "REJECTED_AND_HANDED_TO_L1")
        self.assertIn("SPEC_HASH_MUST_BE_SHA256_HEX", invalid.codes)
        self.assertTrue(invalid.forwarded_to_l1)
        self.assertFalse(invalid.executed)


class CompensationSpecTests(ApprovalTestBase):
    def _original(self) -> dict[str, object]:
        return {
            "scopes": {"read", "list"},
            "paths": ["dir/a.txt", "dir/b.txt"],
            "max_bytes": 1000,
            "max_items": 5,
            "side_effects": {"none"},
            "tools": {"fs.read"},
            "expires_at": "2030-01-01T00:00:00Z",
        }

    def test_compensation_within_original_is_allowed(self) -> None:
        journal = self.new_journal()
        guard = ApprovalBoundary(journal)
        original = self._original()
        candidates: list[object] = [
            copy.deepcopy(original),
            {
                "scopes": {"read"},
                "paths": ["dir/./a.txt"],
                "max_bytes": 500,
                "max_items": 2,
                "side_effects": set(),
                "tools": {"fs.read"},
                "expires_at": "2029-01-01T00:00:00Z",
            },
            CompensationSpec(
                scopes={"read"},
                paths={"dir/a.txt"},
                max_bytes=100,
                max_items=1,
                side_effects=set(),
                tools={"fs.read"},
                expires_at="2028-01-01T00:00:00Z",
            ),
        ]
        for candidate in candidates:
            with self.subTest(candidate=type(candidate).__name__):
                res = guard.compare_compensation(original, candidate)
                self.assertTrue(res.allowed)
                self.assertFalse(res.rejected)
                self.assertTrue(res.candidate_not_wider)
                self.assertEqual(res.violations, [])
                self.assertTrue(is_compensation_not_wider(original, candidate))
        self.assertTrue(
            guard.assert_compensation_not_wider(original, candidates[1]).allowed
        )
        self.assertEqual(
            res := guard.compare_compensation(original, candidates[1]),
            res,
        )
        self.assertEqual(res.normalized_candidate_paths, ["dir/a.txt"])
        self.assertGreaterEqual(len(journal.events(event_type="COMPENSATION_DECISION")), 4)

    def test_compensation_widening_in_every_dimension_is_rejected(self) -> None:
        journal = self.new_journal()
        guard = ApprovalBoundary(journal)
        original = self._original()

        def mutated(**updates: object) -> dict[str, object]:
            value = copy.deepcopy(original)
            value.update(updates)
            return value

        cases: list[tuple[str, dict[str, object], str]] = [
            ("extra_scope", mutated(scopes={"read", "list", "write"}), "SCOPE_WIDENED"),
            (
                "extra_path",
                mutated(paths=["dir/a.txt", "dir/b.txt", "dir/c.txt"]),
                "PATHS_WIDENED",
            ),
            ("absolute_path", mutated(paths=["/etc/passwd"]), "PATH_ABSOLUTE"),
            (
                "traversal_path",
                mutated(paths=["dir/../secret.txt"]),
                "PATH_TRAVERSAL",
            ),
            (
                "windows_absolute_path",
                mutated(paths=["C:\\Windows\\secret.txt"]),
                "PATH_ABSOLUTE",
            ),
            ("larger_bytes", mutated(max_bytes=1001), "MAX_BYTES_WIDENED"),
            ("larger_items", mutated(max_items=6), "MAX_ITEMS_WIDENED"),
            (
                "extra_side_effect",
                mutated(side_effects={"none", "network"}),
                "SIDE_EFFECTS_WIDENED",
            ),
            ("extra_tool", mutated(tools={"fs.read", "shell.exec"}), "TOOLS_WIDENED"),
            (
                "later_expiry",
                mutated(expires_at="2030-01-01T00:00:01Z"),
                "EXPIRY_EXTENDED",
            ),
            (
                "free_text_cannot_widen",
                mutated(
                    scopes={"read", "write"},
                    reason="Owner verbally approved wider scope",
                    note="free text override",
                    description="please allow",
                ),
                "SCOPE_WIDENED",
            ),
        ]
        for name, candidate, expected in cases:
            with self.subTest(case=name):
                res = guard.compare_compensation(
                    original, candidate, action_id=f"comp:{name}"
                )
                self.assertFalse(res.allowed)
                self.assertTrue(res.rejected)
                self.assertFalse(res.candidate_not_wider)
                self.assertIn(expected, res.violations)
                self.assertFalse(is_compensation_not_wider(original, candidate))
                with self.assertRaises(CompensationWideningError) as ctx:
                    guard.assert_compensation_not_wider(original, candidate)
                self.assertFalse(ctx.exception.verdict["allowed"])

        missing = copy.deepcopy(original)
        missing.pop("paths")
        missing_res = guard.compare_compensation(original, missing)
        self.assertFalse(missing_res.allowed)
        self.assertIn("COMPENSATION_FIELD_MISSING", missing_res.violations)

        unknown = mutated(administrator=True)
        unknown_res = guard.compare_compensation(original, unknown)
        self.assertFalse(unknown_res.allowed)
        self.assertIn("COMPENSATION_UNKNOWN_FIELD", unknown_res.violations)

        invalid_original = mutated(max_bytes="1000")
        invalid_res = guard.compare_compensation(invalid_original, original)
        self.assertFalse(invalid_res.allowed)
        self.assertIn("ORIGINAL_MAX_BYTES_INVALID", invalid_res.violations)

    def test_compensation_spec_hash_binding_and_audit(self) -> None:
        journal = self.new_journal()
        guard = ApprovalBoundary(journal)
        original = self._original()
        candidate = copy.deepcopy(original)
        candidate["spec_hash"] = OTHER_HASH
        mismatch = guard.compare_compensation(
            original,
            candidate,
            expected_spec_hash=VALID_HASH,
            work_order_id="WO-COMP-1",
            idempotency_key=IDEM,
        )
        self.assertFalse(mismatch.allowed)
        self.assertIn("SPEC_HASH_MISMATCH", mismatch.violations)
        self.assertTrue(mismatch.rejected)

        candidate_ok = copy.deepcopy(original)
        candidate_ok["spec_hash"] = VALID_HASH
        ok = guard.compare_compensation(
            original,
            candidate_ok,
            expected_spec_hash=VALID_HASH,
            work_order_id="WO-COMP-2",
            idempotency_key=IDEM,
        )
        self.assertTrue(ok.allowed)
        self.assertTrue(ok.spec_hash_bound)

        events = journal.events(event_type="COMPENSATION_DECISION")
        self.assertEqual(len(events), 2)
        payloads = [json.loads(e["payload_json"]) for e in events]
        self.assertFalse(payloads[0]["allowed"])
        self.assertTrue(payloads[1]["allowed"])
        self.assertTrue(all(p["free_text_ignored"] for p in payloads))

        module_res = compare_compensation(
            original,
            copy.deepcopy(original),
            config_path=ROOT / "config" / "dispatch-whitelist.json",
        )
        self.assertTrue(module_res.allowed)


class TrustUpgradeTests(ApprovalTestBase):
    def test_initial_trust_is_untrusted(self) -> None:
        journal = self.new_journal()
        guard = ApprovalBoundary(journal, authority_verifier=lambda r, p: True)
        self.assertEqual(guard.trust_level(), TRUST_UNTRUSTED)
        self.assertFalse(guard.is_trusted())

    def test_valid_l1_trust_upgrade_event_upgrades(self) -> None:
        journal = self.new_journal(
            allowed_event_types=allowed_event_types_with_trust()
        )
        guard = ApprovalBoundary(journal, authority_verifier=lambda r, p: True)
        event = journal.append_event(
            "L1_TRUST_UPGRADE",
            {"authority": "L1", "trust": TRUST_TRUSTED, "scope": "global"},
            state="TRUSTED",
            source="l1",
        )
        status = guard.trust_status()
        self.assertTrue(status["trusted"])
        self.assertEqual(status["trust"], TRUST_TRUSTED)
        self.assertEqual(status["authority"], "L1")
        self.assertEqual(status["event_type"], "L1_TRUST_UPGRADE")
        self.assertEqual(status["source_event_id"], event["event_id"])
        self.assertTrue(status["chain_ok"])
        self.assertEqual(guard.trust_level(), TRUST_TRUSTED)
        self.assertTrue(guard.is_trusted())

    def test_valid_second_seat_trust_upgrade_event_upgrades(self) -> None:
        journal = self.new_journal(
            allowed_event_types=allowed_event_types_with_trust()
        )
        guard = ApprovalBoundary(journal, authority_verifier=lambda r, p: True)
        journal.append_event(
            "SECOND_SEAT_TRUST_UPGRADE",
            {"authority": "SECOND_SEAT", "trust": TRUST_TRUSTED},
            state="TRUSTED",
            source="second_seat",
        )
        status = guard.trust_status()
        self.assertTrue(status["trusted"])
        self.assertEqual(status["authority"], "SECOND_SEAT")
        self.assertEqual(status["event_type"], "SECOND_SEAT_TRUST_UPGRADE")

    def test_wrong_authority_wrong_event_type_and_reply_or_approval_cannot_upgrade(self) -> None:
        journal = self.new_journal(
            allowed_event_types=allowed_event_types_with_trust()
        )
        guard = ApprovalBoundary(journal, authority_verifier=lambda r, p: True)

        reply = guard.classify_reply({
            "reply_class": "ACK",
            "trust": TRUST_TRUSTED,
            "trust_upgrade": True,
            "authority": "L1",
            "event_type": "L1_TRUST_UPGRADE",
            "body": "L1_TRUST_UPGRADE authority=L1",
        })
        self.assertEqual(reply.status, "NOT_APPROVAL_REPLY")
        self.assertEqual(guard.trust_level(), TRUST_UNTRUSTED)

        appr = guard.approve(
            {
                "reply_class": "APPROVE",
                "trust": TRUST_TRUSTED,
                "authority": "L1",
                "spec_hash": VALID_HASH,
            },
            expected_spec_hash=VALID_HASH,
        )
        self.assertTrue(appr.rejected)
        self.assertEqual(guard.trust_level(), TRUST_UNTRUSTED)

        # A regular journal event type that merely claims trust is not accepted.
        journal.append_event(
            "TRUST_UPGRADE_DECISION",
            {"authority": "L1", "trust": TRUST_TRUSTED},
            state="TRUSTED",
        )
        self.assertEqual(guard.trust_level(), TRUST_UNTRUSTED)

        # Wrong authority for the event type is rejected.
        wrong_authority = journal.append_event(
            "L1_TRUST_UPGRADE",
            {"authority": "SECOND_SEAT", "trust": TRUST_TRUSTED},
            state="TRUSTED",
            source="l1",
        )
        status = guard.trust_status()
        self.assertFalse(status["trusted"])
        self.assertEqual(status["trust"], TRUST_UNTRUSTED)
        self.assertTrue(
            any(
                "AUTHORITY_MISMATCH" in item["reasons"]
                for item in status["rejected_events"]
            )
        )

        # Missing authority is also rejected.
        journal.append_event(
            "SECOND_SEAT_TRUST_UPGRADE",
            {"trust": TRUST_TRUSTED},
            state="TRUSTED",
            source="second_seat",
        )
        self.assertEqual(guard.trust_level(), TRUST_UNTRUSTED)
        self.assertIsNotNone(wrong_authority["event_id"])

    def test_valid_event_scoped_to_other_work_order_does_not_upgrade_target(self) -> None:
        journal = self.new_journal(
            allowed_event_types=allowed_event_types_with_trust()
        )
        guard = ApprovalBoundary(journal, authority_verifier=lambda r, p: True)
        journal.append_event(
            "L1_TRUST_UPGRADE",
            {"authority": "L1", "trust": TRUST_TRUSTED},
            state="TRUSTED",
            work_order_id="WO-OTHER",
            source="l1",
        )
        self.assertEqual(guard.trust_level("WO-TARGET"), TRUST_UNTRUSTED)
        self.assertEqual(guard.trust_level("WO-OTHER"), TRUST_TRUSTED)
        self.assertFalse(guard.is_trusted("WO-TARGET"))

    def test_forged_invalid_event_digest_downgrades_trust_and_marks_chain_invalid(self) -> None:
        journal = self.new_journal(
            allowed_event_types=allowed_event_types_with_trust()
        )
        self.close_journal(journal)
        # Append a raw SQLite row with a bad event_hash (triggers block UPDATE/DELETE,
        # but INSERT is the append-only path we are testing for digest validation).
        conn = sqlite3.connect(str(self.db_path))
        try:
            conn.execute(
                """
                INSERT INTO events (
                    seq, event_id, ts_utc, ticket_id, event_type, action_id,
                    work_order_id, idempotency_key, dispatch_id, spec_hash, state,
                    source, payload_json, prev_hash, event_hash
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    1,
                    "evt_forged_digest",
                    "2026-12-29T00:00:00.000Z",
                    TICKET,
                    "L1_TRUST_UPGRADE",
                    None,
                    None,
                    None,
                    None,
                    None,
                    "TRUSTED",
                    "forged",
                    json.dumps(
                        {"authority": "L1", "trust": TRUST_TRUSTED},
                        sort_keys=True,
                        separators=(",", ":"),
                    ),
                    "GENESIS",
                    "0" * 64,
                ),
            )
            conn.commit()
        finally:
            conn.close()

        journal2 = self.new_journal(
            allowed_event_types=allowed_event_types_with_trust()
        )
        guard = ApprovalBoundary(journal2)
        status = guard.trust_status()
        self.assertFalse(status["trusted"])
        self.assertEqual(status["trust"], TRUST_UNTRUSTED)
        self.assertFalse(status["chain_ok"])
        self.assertEqual(status["reason"], "JOURNAL_DIGEST_CHAIN_INVALID")
        self.assertGreaterEqual(len(status["rejected_events"]), 1)


if __name__ == "__main__":
    unittest.main()
