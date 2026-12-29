from __future__ import annotations

import copy
import re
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

from courier2.dispatch import (  # noqa: E402
    CLAIM_CEILING,
    EVIDENCE_KIND_BY_SEAT,
    SEAT_FAKE,
    SEAT_REAL,
    SEAT_REAL_ISOLATED,
    STATUS_DISPATCHED,
    STATUS_INDETERMINATE,
    STATUS_NOT_APPLIED,
    STATUS_REJECTED_ALREADY_CONSUMED,
    STATUS_REJECTED_WHITELIST,
    DispatchBroker,
    DispatchWhitelist,
    EvidenceCrossClaimError,
    SimulatedCrash,
    WhitelistViolation,
    assert_dispatch_evidence,
    compute_evidence_digest,
    compute_idempotency_key,
    is_real_dispatch_evidence,
    require_real_dispatch_evidence,
    validate_dispatch_evidence,
)
from courier2.journal import Journal  # noqa: E402
from courier2.util import canonical_json, sha256_hex  # noqa: E402

TICKET = "TRACK1-DAEMON-S2-2026-12-29"
VALID_HASH = "sha256:" + "a" * 64

DEFAULTS = {
    "FAKE_SEAT_LOGIC_DRILL": {
        "target_seat": "seat_fake_logic",
        "partition": "segment2/drills/fake-seat",
        "spec_kind": "FAKE_ACK_ONLY",
    },
    "CONTROLLED_ISOLATED_DRILL": {
        "target_seat": "seat_track1_s2_isolated",
        "partition": "segment2/drills/real-isolated-seat",
        "spec_kind": "ISOLATED_ACK_ONLY",
    },
    "LOW_RISK_READ_ONLY_CHECK": {
        "target_seat": "seat_track1_s2_narrow_01",
        "partition": "segment2/drills/narrow-slice",
        "spec_kind": "READ_ONLY_CHECK",
    },
}


def make_order(
    work_order_id: str,
    category: str = "FAKE_SEAT_LOGIC_DRILL",
    *,
    spec_hash: str = VALID_HASH,
    **overrides: object,
) -> dict[str, object]:
    defaults = DEFAULTS.get(category, DEFAULTS["FAKE_SEAT_LOGIC_DRILL"])
    base = {
        "ticket_id": TICKET,
        "work_order_id": work_order_id,
        "category": category,
        "target_seat": defaults["target_seat"],
        "partition": defaults["partition"],
        "spec_kind": defaults["spec_kind"],
        "spec_hash": spec_hash,
        "paths": [f"{defaults['partition']}/ack.txt"],
    }
    base.update(overrides)
    return base


class DispatchTestBase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="aes-s201-dispatch-")
        self.addCleanup(self._tmp.cleanup)
        self.db_path = Path(self._tmp.name) / "journal.sqlite"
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


class DispatchWhitelistAndPartitionTests(DispatchTestBase):
    def test_whitelist_accepts_fake_and_controlled_isolated_before_activation(self) -> None:
        whitelist = DispatchWhitelist.load()
        fake = whitelist.validate_order(
            make_order("WO-FAKE-OK"), activation_allowed=False
        )
        isolated = whitelist.validate_order(
            make_order("WO-ISO-OK", "CONTROLLED_ISOLATED_DRILL"),
            activation_allowed=False,
        )
        self.assertEqual(fake.seat_type, SEAT_FAKE)
        self.assertEqual(fake.evidence_kind, EVIDENCE_KIND_BY_SEAT[SEAT_FAKE])
        self.assertEqual(isolated.seat_type, SEAT_REAL_ISOLATED)
        self.assertEqual(
            isolated.evidence_kind, EVIDENCE_KIND_BY_SEAT[SEAT_REAL_ISOLATED]
        )
        self.assertEqual(fake.normalized_paths, ("segment2/drills/fake-seat/ack.txt",))

    def test_real_seat_requires_activation_gate_and_is_allowed_after_activation(self) -> None:
        whitelist = DispatchWhitelist.load()
        order = make_order("WO-REAL-GATE", "LOW_RISK_READ_ONLY_CHECK")
        with self.assertRaises(WhitelistViolation) as ctx:
            whitelist.validate_order(order, activation_allowed=False)
        self.assertEqual(ctx.exception.code, "ACTIVATION_GATE_REQUIRED_BEFORE_REAL_DISPATCH")
        validated = whitelist.validate_order(order, activation_allowed=True)
        self.assertEqual(validated.seat_type, SEAT_REAL)
        self.assertTrue(validated.activation_allowed)

    def test_all_whitelist_negative_cases_reject_without_calling_dispatcher(self) -> None:
        journal = self.new_journal()
        broker = DispatchBroker(journal)
        cases: list[tuple[str, dict[str, object], str]] = [
            ("unknown_category", make_order("WO-NEG-01", category="NO_SUCH_CAT"), "UNKNOWN_CATEGORY"),
            (
                "bad_target_seat",
                make_order("WO-NEG-02", target_seat="seat_not_allowed"),
                "TARGET_SEAT_NOT_ALLOWED",
            ),
            (
                "partition_outside",
                make_order("WO-NEG-03", partition="segment2/drills/other"),
                "PARTITION_OUTSIDE_ALLOWED",
            ),
            (
                "partition_prefix_sibling",
                make_order("WO-NEG-04", partition="segment2/drills/fake-seat-evil"),
                "PARTITION_OUTSIDE_ALLOWED",
            ),
            (
                "partition_dotdot",
                make_order("WO-NEG-05", partition="segment2/drills/fake-seat/../real-isolated-seat"),
                "PARTITION_TRAVERSAL",
            ),
            (
                "partition_absolute_unix",
                make_order("WO-NEG-06", partition="/segment2/drills/fake-seat"),
                "PARTITION_ABSOLUTE",
            ),
            (
                "partition_absolute_windows",
                make_order("WO-NEG-07", partition="C:\\segment2\\drills\\fake-seat"),
                "PARTITION_ABSOLUTE",
            ),
            (
                "path_dotdot",
                make_order("WO-NEG-08", paths=["../escape.txt"]),
                "PATH_TRAVERSAL",
            ),
            (
                "path_absolute_unix",
                make_order("WO-NEG-09", paths=["/etc/passwd"]),
                "PATH_ABSOLUTE",
            ),
            (
                "path_absolute_windows",
                make_order("WO-NEG-10", paths=["C:\\Windows\\System32\\x"]),
                "PATH_ABSOLUTE",
            ),
            (
                "path_unc",
                make_order("WO-NEG-11", paths=["\\\\server\\share\\x"]),
                "PATH_ABSOLUTE",
            ),
            (
                "spec_kind_not_allowed",
                make_order("WO-NEG-12", spec_kind="READ_ONLY_CHECK"),
                "SPEC_KIND_NOT_ALLOWED",
            ),
            (
                "spec_kind_missing",
                make_order("WO-NEG-13", spec_kind=None),
                "SPEC_KIND_REQUIRED",
            ),
            (
                "spec_kind_nested_conflict",
                make_order(
                    "WO-NEG-14",
                    spec={"kind": "FAKE_ACK_ONLY"},
                    spec_kind="ISOLATED_ACK_ONLY",
                ),
                "SPEC_KIND_CONFLICT",
            ),
            (
                "spec_hash_bad_format",
                make_order("WO-NEG-15", spec_hash="not-a-sha256"),
                "SPEC_HASH_INVALID",
            ),
            (
                "ticket_mismatch",
                make_order("WO-NEG-16", ticket_id="OTHER-TICKET"),
                "TICKET_ID_MISMATCH",
            ),
            (
                "forbidden_action_approve",
                make_order("WO-NEG-17", verb="approve"),
                "FORBIDDEN_ACTION",
            ),
            (
                "seat_type_cross_claim",
                make_order("WO-NEG-18", seat_type=SEAT_REAL_ISOLATED),
                "SEAT_TYPE_MISMATCH",
            ),
            (
                "evidence_kind_forgery",
                make_order(
                    "WO-NEG-19",
                    evidence_kind=EVIDENCE_KIND_BY_SEAT[SEAT_REAL_ISOLATED],
                ),
                "EVIDENCE_FIELD_FORGERY",
            ),
            (
                "real_dispatch_flag_forgery",
                make_order("WO-NEG-20", real_dispatch_evidence=True),
                "EVIDENCE_FIELD_FORGERY",
            ),
            (
                "real_seat_before_activation",
                make_order("WO-NEG-21", "LOW_RISK_READ_ONLY_CHECK"),
                "ACTIVATION_GATE_REQUIRED_BEFORE_REAL_DISPATCH",
            ),
        ]
        for name, order, expected_code in cases:
            with self.subTest(case=name):
                calls: list[object] = []
                result = broker.submit(order, lambda o: calls.append(o) or {"status": "DISPATCHED"})
                self.assertEqual(result.status, STATUS_REJECTED_WHITELIST)
                self.assertEqual(result.code, expected_code)
                self.assertTrue(result.rejected)
                self.assertFalse(result.dispatcher_called)
                self.assertEqual(calls, [])

    def test_complete_identity_required_for_whitelist_validation(self) -> None:
        whitelist = DispatchWhitelist.load()
        for missing in (
            "ticket_id",
            "work_order_id",
            "category",
            "target_seat",
            "partition",
            "spec_hash",
        ):
            order = make_order(f"WO-MISSING-{missing}")
            order.pop(missing)
            with self.subTest(missing=missing):
                with self.assertRaises(WhitelistViolation):
                    whitelist.validate_order(order)


class DispatchSeatCapTests(DispatchTestBase):
    def test_category_cap_global_cap_release_and_max_items(self) -> None:
        journal = self.new_journal()
        broker = DispatchBroker(journal)
        fake_calls: list[dict[str, object]] = []
        ok = broker.submit(
            make_order("WO-CAP-FAKE-1"),
            lambda o: fake_calls.append(o) or {"status": "DISPATCHED", "dispatch_id": "d-fake-1"},
        )
        self.assertEqual(ok.status, STATUS_DISPATCHED)
        self.assertEqual(ok.dispatch_id, "d-fake-1")

        second_fake_calls: list[object] = []
        rejected_cat = broker.submit(
            make_order("WO-CAP-FAKE-2"),
            lambda o: second_fake_calls.append(o),
        )
        self.assertEqual(rejected_cat.status, STATUS_REJECTED_WHITELIST)
        self.assertEqual(rejected_cat.code, "CATEGORY_SEAT_CAP_EXCEEDED")
        self.assertEqual(second_fake_calls, [])

        isolated_calls: list[object] = []
        rejected_global = broker.submit(
            make_order("WO-CAP-ISO-1", "CONTROLLED_ISOLATED_DRILL"),
            lambda o: isolated_calls.append(o),
        )
        self.assertEqual(rejected_global.status, STATUS_REJECTED_WHITELIST)
        self.assertEqual(rejected_global.code, "GLOBAL_SEAT_CAP_EXCEEDED")
        self.assertEqual(isolated_calls, [])

        released = broker.release_seat("WO-CAP-FAKE-1")
        self.assertTrue(released.ok)
        iso_ok = broker.submit(
            make_order("WO-CAP-ISO-2", "CONTROLLED_ISOLATED_DRILL"),
            lambda o: isolated_calls.append(o) or {"status": "DISPATCHED"},
        )
        self.assertEqual(iso_ok.status, STATUS_DISPATCHED)
        self.assertEqual(len(isolated_calls), 1)
        broker.release_seat("WO-CAP-ISO-2")
        over_items = broker.submit(
            make_order("WO-CAP-ISO-3", "CONTROLLED_ISOLATED_DRILL"),
            lambda o: isolated_calls.append(o),
        )
        self.assertEqual(over_items.status, STATUS_REJECTED_WHITELIST)
        self.assertEqual(over_items.code, "CATEGORY_MAX_ITEMS_EXCEEDED")
        self.assertEqual(len(isolated_calls), 1)


class DispatchIdempotencyTests(DispatchTestBase):
    def test_idempotency_key_is_deterministic_from_identity_only(self) -> None:
        order = make_order("WO-IDEM-01")
        key1 = compute_idempotency_key(order)
        key2 = compute_idempotency_key(order)
        self.assertEqual(key1, key2)
        self.assertRegex(key1, r"^idem_[0-9a-f]{32}$")
        reordered = {k: order[k] for k in reversed(list(order.keys()))}
        reordered["ignored_extra_payload"] = {"anything": True}
        self.assertEqual(compute_idempotency_key(reordered), key1)
        identity = {
            "ticket_id": order["ticket_id"],
            "work_order_id": order["work_order_id"],
            "category": order["category"],
            "target_seat": order["target_seat"],
            "partition": order["partition"],
            "spec_hash": order["spec_hash"],
        }
        expected = "idem_" + sha256_hex(canonical_json(identity))[:32]
        self.assertEqual(key1, expected)
        changed_wo = make_order("WO-IDEM-02")
        changed_hash = make_order("WO-IDEM-01", spec_hash="sha256:" + "b" * 64)
        self.assertNotEqual(compute_idempotency_key(changed_wo), key1)
        self.assertNotEqual(compute_idempotency_key(changed_hash), key1)

    def test_dispatched_order_never_reexecutes_even_with_new_identity_hash(self) -> None:
        journal = self.new_journal()
        broker = DispatchBroker(journal)
        order = make_order("WO-NOREPLAY-01")
        calls: list[object] = []
        first = broker.submit(order, lambda o: calls.append(o) or {"status": "DISPATCHED"})
        self.assertEqual(first.status, STATUS_DISPATCHED)
        self.assertEqual(len(calls), 1)
        self.assertEqual(len(journal.events(event_type="DECISION_PENDING")), 1)
        self.assertEqual(len(journal.events(event_type="DISPATCH_DISPATCHED")), 1)

        second = broker.submit(order, lambda o: calls.append(o) or {"status": "DISPATCHED"})
        self.assertEqual(second.status, STATUS_REJECTED_ALREADY_CONSUMED)
        self.assertTrue(second.consumed_idempotency_key)
        self.assertFalse(second.dispatcher_called)
        self.assertEqual(len(calls), 1)

        new_key_order = make_order(
            "WO-NOREPLAY-01", spec_hash="sha256:" + "c" * 64
        )
        third = broker.submit(new_key_order, lambda o: calls.append(o))
        self.assertEqual(third.status, STATUS_REJECTED_ALREADY_CONSUMED)
        self.assertEqual(third.code, "ALREADY_CONSUMED")
        self.assertEqual(len(calls), 1)

    def test_real_sqlite_crash_restart_marks_indeterminate_and_zero_redispatch(self) -> None:
        journal = self.new_journal()
        broker = DispatchBroker(journal)
        order = make_order("WO-CRASH-REAL-SQLITE")
        calls: list[object] = []

        def crash_hook(context: dict[str, object]) -> None:
            self.assertEqual(context["phase"], "AFTER_DECISION_PENDING_BEFORE_DISPATCHER")
            pending = journal.events(event_type="DECISION_PENDING")
            self.assertEqual(len(pending), 1)
            self.assertEqual(pending[0]["work_order_id"], "WO-CRASH-REAL-SQLITE")
            raise SimulatedCrash("killed between write-ahead and dispatcher")

        with self.assertRaises(SimulatedCrash):
            broker.submit(
                order,
                lambda o: calls.append(o),
                crash_hook=crash_hook,
            )
        self.assertEqual(calls, [])
        self.assertEqual(journal.events(event_type="DISPATCH_DISPATCHED"), [])

        # Close the real SQLite writer (simulating process death), then reopen from disk.
        self.close_journal(journal)
        self.assertTrue(self.db_path.exists())
        self.assertGreater(self.db_path.stat().st_size, 0)

        journal2 = self.new_journal()
        before = journal2.replay()
        self.assertTrue(before["chain_ok"])
        self.assertEqual(len(before["inflight"]), 1)
        marked = journal2.mark_interrupted_indeterminate()
        self.assertEqual(len(marked), 1)

        broker2 = DispatchBroker(journal2)
        queue = broker2.list_indeterminate_queue()
        self.assertEqual(len(queue), 1)
        entry = queue[0]
        self.assertEqual(entry["work_order_id"], "WO-CRASH-REAL-SQLITE")
        self.assertEqual(entry["work_order"], "WO-CRASH-REAL-SQLITE")
        self.assertEqual(entry["idempotency_key"], compute_idempotency_key(order))
        self.assertEqual(entry["idempotency"], compute_idempotency_key(order))
        self.assertEqual(entry["action"], "DISPATCH")
        self.assertIn("DAEMON_RESTART_WITH_PENDING_DECISION", entry["reason"])
        self.assertIs(entry["auto_reexecuted"], False)
        self.assertIs(entry["requires_l1_review"], True)
        self.assertIs(entry["isolated_to_l1_queue"], True)
        self.assertTrue(entry["action_id"])

        replay_calls: list[object] = []
        retry = broker2.submit(order, lambda o: replay_calls.append(o) or {"status": "DISPATCHED"})
        self.assertEqual(retry.status, STATUS_REJECTED_ALREADY_CONSUMED)
        self.assertEqual(retry.code, "ALREADY_CONSUMED")
        self.assertEqual(replay_calls, [])
        self.assertEqual(journal2.events(event_type="DISPATCH_DISPATCHED"), [])
        self.assertEqual(len(statuses := [e["event_type"] for e in journal2.events()]), 2)
        self.assertIn("DECISION_PENDING", statuses)
        self.assertIn("INDETERMINATE_MARKED", statuses)

    def test_post_restart_replay_is_visible_from_a_fresh_sqlite_connection(self) -> None:
        journal = self.new_journal()
        broker = DispatchBroker(journal)
        order = make_order("WO-CRASH-FRESH-CONN")
        with self.assertRaises(SimulatedCrash):
            broker.submit(
                order,
                lambda o: None,
                crash_hook=lambda: (_ for _ in ()).throw(SimulatedCrash("boom")),
            )
        self.close_journal(journal)
        # Raw SQLite read confirms the write-ahead event really reached disk.
        conn = sqlite3.connect(str(self.db_path))
        try:
            rows = conn.execute(
                "SELECT event_type, work_order_id FROM events ORDER BY seq"
            ).fetchall()
        finally:
            conn.close()
        self.assertEqual(rows, [("DECISION_PENDING", "WO-CRASH-FRESH-CONN")])


class DispatchOutcomeTests(DispatchTestBase):
    def test_explicit_not_applied_is_the_only_retryable_failure(self) -> None:
        journal = self.new_journal()
        broker = DispatchBroker(journal)
        order = make_order("WO-NOT-APPLIED-01")
        calls: list[str] = []

        def not_applied(o: dict[str, object]) -> dict[str, str]:
            calls.append("attempt-1")
            return {"status": "NOT_APPLIED", "reason": "transport refused"}

        first = broker.submit(order, not_applied)
        self.assertEqual(first.status, STATUS_NOT_APPLIED)
        self.assertTrue(first.retryable)
        self.assertFalse(first.indeterminate)
        self.assertEqual(calls, ["attempt-1"])
        self.assertEqual(
            len(journal.events(event_type="INDETERMINATE_MARKED")), 0
        )

        def succeeds(o: dict[str, object]) -> dict[str, str]:
            calls.append("attempt-2")
            return {"status": "DISPATCHED", "dispatch_id": "orca-dispatch-42"}

        second = broker.submit(order, succeeds)
        self.assertEqual(second.status, STATUS_DISPATCHED)
        self.assertEqual(second.dispatch_id, "orca-dispatch-42")
        self.assertEqual(calls, ["attempt-1", "attempt-2"])
        pending_actions = {
            e["action_id"] for e in journal.events(event_type="DECISION_PENDING")
        }
        self.assertEqual(len(pending_actions), 2)

        third = broker.submit(order, lambda o: calls.append("attempt-3"))
        self.assertEqual(third.status, STATUS_REJECTED_ALREADY_CONSUMED)
        self.assertEqual(calls, ["attempt-1", "attempt-2"])

    def test_unknown_ambiguous_and_exception_outcomes_are_indeterminate_l1_queue(self) -> None:
        journal = self.new_journal()
        broker = DispatchBroker(journal)

        ambiguous_order = make_order("WO-UNKNOWN-01")
        calls: list[object] = []
        first = broker.submit(
            ambiguous_order,
            lambda o: calls.append(o) or {"status": "UNKNOWN", "dispatch_id": "maybe-1"},
        )
        self.assertEqual(first.status, STATUS_INDETERMINATE)
        self.assertTrue(first.indeterminate)
        self.assertTrue(first.requires_l1_review)
        self.assertFalse(first.retryable)
        self.assertFalse(first.auto_reexecuted)
        self.assertEqual(len(calls), 1)

        retry_calls: list[object] = []
        retried = broker.submit(
            ambiguous_order,
            lambda o: retry_calls.append(o) or {"status": "DISPATCHED"},
        )
        self.assertEqual(retried.status, STATUS_REJECTED_ALREADY_CONSUMED)
        self.assertEqual(retry_calls, [])

        exception_order = make_order("WO-UNKNOWN-EXC-01")

        def raises(o: dict[str, object]) -> None:
            calls.append(o)
            raise TimeoutError("ambiguous after transport timeout")

        second = broker.submit(exception_order, raises)
        self.assertEqual(second.status, STATUS_INDETERMINATE)
        self.assertEqual(second.code, "DISPATCH_INDETERMINATE")
        self.assertIn("TimeoutError", second.reason)

        queue = broker.list_indeterminate_queue()
        self.assertEqual(len(queue), 2)
        by_wo = {entry["work_order_id"]: entry for entry in queue}
        self.assertIn("WO-UNKNOWN-01", by_wo)
        self.assertIn("WO-UNKNOWN-EXC-01", by_wo)
        for entry in queue:
            self.assertEqual(entry["action"], "DISPATCH")
            self.assertIs(entry["auto_reexecuted"], False)
            self.assertIs(entry["requires_l1_review"], True)
            self.assertTrue(entry["reason"])
        self.assertEqual(
            len(journal.events(event_type="INDETERMINATE_MARKED")), 2
        )

    def test_ok_false_without_explicit_not_applied_is_never_retried(self) -> None:
        journal = self.new_journal()
        broker = DispatchBroker(journal)
        order = make_order("WO-AMBIGUOUS-FALSE")
        calls: list[object] = []
        result = broker.submit(
            order,
            lambda o: calls.append(o) or {"ok": False, "error": "socket closed"},
        )
        self.assertEqual(result.status, STATUS_INDETERMINATE)
        retry_calls: list[object] = []
        again = broker.submit(order, lambda o: retry_calls.append(o))
        self.assertEqual(again.status, STATUS_REJECTED_ALREADY_CONSUMED)
        self.assertEqual(retry_calls, [])


class DispatchEvidenceTypologyTests(DispatchTestBase):
    def test_fake_and_real_isolated_evidence_are_disjoint_and_not_interchangeable(self) -> None:
        journal = self.new_journal()
        broker = DispatchBroker(journal)
        fake_calls: list[object] = []
        fake_result = broker.submit(
            make_order("WO-FAKE-EVIDENCE"),
            lambda o: fake_calls.append(o) or {"status": "DISPATCHED"},
        )
        self.assertEqual(fake_result.status, STATUS_DISPATCHED)
        self.assertEqual(fake_result.seat_type, SEAT_FAKE)
        self.assertEqual(fake_result.evidence_kind, EVIDENCE_KIND_BY_SEAT[SEAT_FAKE])
        self.assertEqual(fake_result.evidence_label, EVIDENCE_KIND_BY_SEAT[SEAT_FAKE])
        self.assertIs(fake_result.real_dispatch_evidence, False)
        self.assertEqual(fake_result.claim_ceiling, CLAIM_CEILING)
        self.assertTrue(validate_dispatch_evidence(fake_result)["ok"])
        self.assertFalse(is_real_dispatch_evidence(fake_result))
        with self.assertRaises(EvidenceCrossClaimError):
            require_real_dispatch_evidence(fake_result)

        # Mutating evidence_kind alone is rejected (mismatch + digest).
        forged_kind = dict(fake_result)
        forged_kind["evidence_kind"] = EVIDENCE_KIND_BY_SEAT[SEAT_REAL_ISOLATED]
        verdict = validate_dispatch_evidence(forged_kind)
        self.assertFalse(verdict["ok"])
        self.assertIn("EVIDENCE_KIND_SEAT_TYPE_MISMATCH", verdict["errors"])
        self.assertIn("EVIDENCE_DIGEST_MISMATCH", verdict["errors"])
        with self.assertRaises(EvidenceCrossClaimError):
            assert_dispatch_evidence(forged_kind)

        # Mutating seat_type + evidence_kind + flag still fails digest and category binding.
        forged_all = dict(fake_result)
        forged_all.update({
            "seat_type": SEAT_REAL_ISOLATED,
            "evidence_kind": EVIDENCE_KIND_BY_SEAT[SEAT_REAL_ISOLATED],
            "evidence_label": EVIDENCE_KIND_BY_SEAT[SEAT_REAL_ISOLATED],
            "real_dispatch_evidence": True,
        })
        forged_verdict = validate_dispatch_evidence(forged_all)
        self.assertFalse(forged_verdict["ok"])
        self.assertIn("EVIDENCE_DIGEST_MISMATCH", forged_verdict["errors"])
        self.assertIn("CATEGORY_SEAT_TYPE_MISMATCH", forged_verdict["errors"])
        with self.assertRaises(EvidenceCrossClaimError):
            require_real_dispatch_evidence(forged_all)

        # Fake result can never be accepted under an expected real seat type.
        self.assertFalse(
            validate_dispatch_evidence(fake_result, expected_seat_type=SEAT_REAL_ISOLATED)["ok"]
        )

        broker.release_seat("WO-FAKE-EVIDENCE")
        iso_calls: list[object] = []
        real_result = broker.submit(
            make_order("WO-ISO-EVIDENCE", "CONTROLLED_ISOLATED_DRILL"),
            lambda o: iso_calls.append(o) or {"status": "DISPATCHED"},
        )
        self.assertEqual(real_result.status, STATUS_DISPATCHED)
        self.assertEqual(real_result.seat_type, SEAT_REAL_ISOLATED)
        self.assertEqual(
            real_result.evidence_kind, EVIDENCE_KIND_BY_SEAT[SEAT_REAL_ISOLATED]
        )
        self.assertIs(real_result.real_dispatch_evidence, True)
        self.assertIs(real_result.activation_gate_used, False)
        self.assertEqual(real_result.claim_ceiling, CLAIM_CEILING)
        self.assertTrue(is_real_dispatch_evidence(real_result))
        accepted = require_real_dispatch_evidence(real_result)
        self.assertEqual(accepted["work_order_id"], "WO-ISO-EVIDENCE")
        self.assertEqual(
            real_result.evidence_digest, compute_evidence_digest(real_result)
        )

    def test_real_seat_result_is_gated_and_marked_real_evidence(self) -> None:
        journal = self.new_journal()
        broker = DispatchBroker(journal)
        order = make_order("WO-REAL-EVIDENCE", "LOW_RISK_READ_ONLY_CHECK")
        calls: list[object] = []
        rejected = broker.submit(order, lambda o: calls.append(o))
        self.assertEqual(rejected.status, STATUS_REJECTED_WHITELIST)
        self.assertEqual(calls, [])

        accepted_calls: list[object] = []
        result = broker.submit(
            order,
            lambda o: accepted_calls.append(o) or {"status": "DISPATCHED"},
            activation_allowed=True,
        )
        self.assertEqual(result.status, STATUS_DISPATCHED)
        self.assertEqual(result.seat_type, SEAT_REAL)
        self.assertIs(result.real_dispatch_evidence, True)
        self.assertIs(result.activation_gate_used, True)
        self.assertEqual(result.evidence_kind, EVIDENCE_KIND_BY_SEAT[SEAT_REAL])
        self.assertTrue(require_real_dispatch_evidence(result))

        # A REAL evidence record with activation flag stripped must fail validation.
        stripped = dict(result)
        stripped["activation_gate_used"] = False
        self.assertFalse(validate_dispatch_evidence(stripped)["ok"])
        self.assertIn(
            "REAL_SEAT_WITHOUT_ACTIVATION_GATE",
            validate_dispatch_evidence(stripped)["errors"],
        )


if __name__ == "__main__":
    unittest.main()
