"""Tests for S2-04 reconciliation, retry gating, and bounded compensation."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from courier2.journal import Journal  # noqa: E402
from courier2.reconcile import (  # noqa: E402
    Reconciler,
    RetryPolicy,
    build_compensation,
    compensation_apply_gate,
    compensation_not_wider,
)
from courier2.util import object_digest, parse_utc  # noqa: E402


def _payload(row):
    return json.loads(row["payload_json"])


def _idem(seed: str) -> str:
    return "idem_" + hashlib.sha256(seed.encode("utf-8")).hexdigest()[:32]


def _original_spec():
    return {
        "work_order_id": "task_comp_1",
        "spec_hash": "sha256:" + "a" * 64,
        "scopes": ["scope_a", "scope_b"],
        "paths": [
            "segment2/drills/x/a.txt",
            "segment2/drills/x/b.txt",
        ],
        "bytes": 1024,
        "items": ["item_1", "item_2"],
        "side_effects": ["write_file"],
        "tools": ["filesystem.write"],
        "expiry": "2026-12-29T12:00:00Z",
    }


def _bounded_observed():
    return {
        "affected_scopes": ["scope_a"],
        "affected_paths": ["segment2/drills/x/a.txt"],
        "bytes_written": 128,
        "items_touched": ["item_1"],
        "side_effects_observed": ["write_file"],
        "tools_used": ["filesystem.write"],
        "compensation_expiry": "2026-12-29T11:00:00Z",
    }


class _JournalCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self._journals = []

    def new_journal(self, name="journal.sqlite"):
        journal = Journal(Path(self._tmp.name) / name)
        self._journals.append(journal)
        return journal

    def close_journal(self, journal):
        journal.close()
        if journal in self._journals:
            self._journals.remove(journal)

    def tearDown(self):
        for journal in list(self._journals):
            try:
                journal.close()
            except Exception:
                pass
        self._journals.clear()


class ReconcilerTests(_JournalCase):
    def test_task_list_requery_recovers_dropped_task(self):
        journal = self.new_journal()
        reconciler = Reconciler(journal)
        result = reconciler.reconcile(
            ["task_A", "task_B", "task_C"],
            ["task_A"],
            {"task_list": {"attempted": True, "ok": True, "found_ids": ["task_B"]}},
        )
        self.assertEqual(result["missing"], ["task_B", "task_C"])
        self.assertEqual(result["recovered"], ["task_B"])
        self.assertEqual(result["remaining"], ["task_C"])
        self.assertEqual(result["open_missing"], ["task_C"])
        self.assertTrue(result["wake_used_only_as_hint"])
        self.assertFalse(result["wake_as_evidence"])
        self.assertFalse(result["complete"])
        self.assertEqual(result["authority"], "RECONCILIATION_REQUERY_ONLY")

        rec_events = journal.events(event_type="RECONCILE_RESULT")
        self.assertEqual(len(rec_events), 1)
        rec_payload = _payload(rec_events[0])
        self.assertEqual(rec_payload["missing_count"], 2)
        self.assertEqual(rec_payload["recovered_count"], 1)
        self.assertEqual(rec_payload["remaining_count"], 1)
        self.assertEqual(rec_payload["missing"], ["task_B", "task_C"])
        self.assertEqual(rec_payload["recovered"], ["task_B"])
        self.assertEqual(rec_payload["remaining"], ["task_C"])
        self.assertTrue(rec_payload["wake_used_only_as_hint"])
        self.assertFalse(rec_payload["wake_as_evidence"])
        self.assertEqual(rec_payload["result_digest"], result["result_digest"])

        recov_events = journal.events(event_type="RECOVERY_BY_REQUERY")
        self.assertEqual(len(recov_events), 1)
        self.assertEqual(recov_events[0]["work_order_id"], "task_B")
        recov_payload = _payload(recov_events[0])
        self.assertEqual(recov_payload["work_order_id"], "task_B")
        self.assertEqual(recov_payload["proof_sources"], ["TASK_LIST_REQUERY"])
        self.assertEqual(recov_payload["proof_count"], 1)
        self.assertTrue(journal.replay()["chain_ok"])

    def test_dispatch_show_recovers_by_workorder_and_dispatch_id(self):
        journal = self.new_journal()
        reconciler = Reconciler(journal)
        requery = {
            "task_list": {"attempted": True, "ok": True, "found_ids": []},
            "dispatch_show": {
                "lookups": [
                    {
                        "lookup_by": "work_order_id",
                        "lookup_value": "task_B",
                        "found": True,
                        "work_order_id": "task_B",
                        "dispatch_id": "disp_B",
                    },
                    {
                        "lookup_by": "dispatch_id",
                        "lookup_value": "disp_D",
                        "found": True,
                        "work_order_id": "task_D",
                        "dispatch_id": "disp_D",
                    },
                ]
            },
        }
        result = reconciler.reconcile(
            ["task_A", "task_B", "task_D"], ["task_A"], requery
        )
        self.assertEqual(result["missing"], ["task_B", "task_D"])
        self.assertEqual(result["recovered"], ["task_B", "task_D"])
        self.assertEqual(result["remaining"], [])
        self.assertTrue(result["complete"])

        events = journal.events(event_type="RECOVERY_BY_REQUERY")
        self.assertEqual(len(events), 2)
        by_wid = {_payload(e)["work_order_id"]: _payload(e) for e in events}
        self.assertEqual(by_wid["task_B"]["proof_sources"], ["DISPATCH_SHOW_LOOKUP"])
        ev_b = by_wid["task_B"]["evidence"][0]
        self.assertEqual(ev_b["dispatch_id"], "disp_B")
        self.assertEqual(ev_b["lookup_by"], "work_order_id")
        self.assertEqual(ev_b["lookup_value"], "task_B")
        ev_d = by_wid["task_D"]["evidence"][0]
        self.assertEqual(ev_d["dispatch_id"], "disp_D")
        self.assertEqual(ev_d["lookup_by"], "dispatch_id")
        self.assertEqual(ev_d["lookup_value"], "disp_D")
        self.assertTrue(journal.replay()["chain_ok"])

    def test_dispatch_show_found_with_only_lookup_value(self):
        journal = self.new_journal()
        reconciler = Reconciler(journal)
        result = reconciler.reconcile(
            ["task_A", "task_E"],
            ["task_A"],
            {
                "dispatch_show": {
                    "lookups": [
                        {
                            "lookup_by": "work_order_id",
                            "lookup_value": "task_E",
                            "found": True,
                            "dispatch_id": "disp_E",
                        }
                    ]
                }
            },
        )
        self.assertEqual(result["recovered"], ["task_E"])
        self.assertEqual(result["remaining"], [])
        self.assertTrue(result["complete"])

    def test_wake_hint_is_never_recovery_evidence(self):
        journal = self.new_journal()
        reconciler = Reconciler(journal)
        calls = []

        def wake_callback():
            calls.append(1)
            return ["task_B"]

        result = reconciler.reconcile(
            ["task_A", "task_B"],
            ["task_A"],
            {"task_list": {"attempted": True, "ok": True, "found_ids": []}},
            wake_hint=wake_callback,
        )
        self.assertEqual(calls, [1])
        self.assertEqual(result["missing"], ["task_B"])
        self.assertEqual(result["recovered"], [])
        self.assertEqual(result["remaining"], ["task_B"])
        self.assertTrue(result["wake_callback_invoked"])
        self.assertTrue(result["wake_used_only_as_hint"])
        self.assertFalse(result["wake_as_evidence"])
        self.assertEqual(result["wake_hint_kind"], "callable")
        self.assertEqual(journal.events(event_type="RECOVERY_BY_REQUERY"), [])
        rec_payload = _payload(journal.events(event_type="RECONCILE_RESULT")[0])
        self.assertTrue(rec_payload["wake_callback_invoked"])
        self.assertTrue(rec_payload["wake_used_only_as_hint"])
        self.assertFalse(rec_payload["wake_as_evidence"])

        # A structured wake hint claiming recovery is also ignored.
        result2 = reconciler.reconcile(
            ["task_A", "task_B"],
            ["task_A"],
            {},
            wake_hint={
                "recovered_ids": ["task_B"],
                "observed_ids": ["task_B"],
                "missing": [],
                "status": "DONE",
            },
        )
        self.assertEqual(result2["recovered"], [])
        self.assertEqual(result2["remaining"], ["task_B"])
        self.assertEqual(result2["wake_hint_kind"], "mapping")
        self.assertFalse(result2["wake_as_evidence"])
        self.assertEqual(journal.events(event_type="RECOVERY_BY_REQUERY"), [])

        # A failing wake callback cannot affect reconciliation.
        def failing_wake():
            raise RuntimeError("hint unavailable")

        result3 = reconciler.reconcile(
            ["task_A", "task_B"], ["task_A"], {}, wake_hint=failing_wake
        )
        self.assertEqual(result3["recovered"], [])
        self.assertEqual(result3["remaining"], ["task_B"])
        self.assertFalse(result3["wake_callback_invoked"])
        self.assertEqual(result3["wake_hint_kind"], "callable")

    def test_failed_or_unrelated_requery_never_recovers(self):
        journal = self.new_journal()
        reconciler = Reconciler(journal)
        requery = {
            "task_list": {"ok": False, "found_ids": ["task_B"]},
            "dispatch_show": {
                "lookups": [
                    {
                        "lookup_by": "work_order_id",
                        "lookup_value": "task_B",
                        "found": True,
                        "work_order_id": "task_UNRELATED",
                    },
                    {
                        "lookup_by": "work_order_id",
                        "lookup_value": "task_B",
                        "found": True,
                        "work_order_id": "task_B",
                        "timed_out": True,
                    },
                    {
                        "lookup_by": "work_order_id",
                        "lookup_value": "task_B",
                        "found": False,
                        "work_order_id": "task_B",
                    },
                ]
            },
        }
        result = reconciler.reconcile(["task_A", "task_B"], ["task_A"], requery)
        self.assertEqual(result["missing"], ["task_B"])
        self.assertEqual(result["recovered"], [])
        self.assertEqual(result["remaining"], ["task_B"])
        self.assertEqual(result["not_applied"], [])
        self.assertEqual(result["application_states"], {})
        self.assertEqual(journal.events(event_type="RECOVERY_BY_REQUERY"), [])
        rec_payload = _payload(journal.events(event_type="RECONCILE_RESULT")[0])
        self.assertEqual(rec_payload["recovered_count"], 0)
        self.assertEqual(rec_payload["remaining_count"], 1)

    def test_not_applied_requires_explicit_structured_dispatch_show_state(self):
        journal = self.new_journal()
        reconciler = Reconciler(journal)
        requery = {
            "dispatch_show": {
                "lookups": [
                    {
                        "lookup_by": "work_order_id",
                        "lookup_value": "task_B",
                        "found": False,
                        "work_order_id": "task_B",
                        "application_state": "NOT_APPLIED",
                    },
                    {
                        "lookup_by": "work_order_id",
                        "lookup_value": "task_C",
                        "found": False,
                        "work_order_id": "task_C",
                        "status": "UNKNOWN",
                    },
                    {
                        "lookup_by": "work_order_id",
                        "lookup_value": "task_E",
                        "found": False,
                        "work_order_id": "task_E",
                        "application_state": "NOT_APPLIED",
                        "error": "lookup timed out",
                    },
                ]
            }
        }
        result = reconciler.reconcile(
            ["task_A", "task_B", "task_C", "task_D", "task_E"],
            ["task_A"],
            requery,
        )
        self.assertEqual(result["missing"], ["task_B", "task_C", "task_D", "task_E"])
        self.assertEqual(result["recovered"], [])
        self.assertEqual(result["remaining"], ["task_B", "task_C", "task_D", "task_E"])
        self.assertEqual(result["not_applied"], ["task_B"])
        self.assertEqual(
            result["application_states"],
            {"task_B": "NOT_APPLIED", "task_C": "UNKNOWN"},
        )
        self.assertFalse(result["complete"])

    def test_probe_list_and_keyed_dispatch_map_forms(self):
        journal = self.new_journal()
        reconciler = Reconciler(journal)
        result = reconciler.reconcile(
            ["task_A", "task_B", "task_C"],
            ["task_A"],
            [
                {
                    "source": "TASK_LIST_REQUERY",
                    "ok": True,
                    "found_ids": ["task_B"],
                },
                {
                    "source": "DISPATCH_SHOW",
                    "found": True,
                    "work_order_id": "task_C",
                    "dispatch_id": "disp_C",
                },
            ],
        )
        self.assertEqual(result["recovered"], ["task_B", "task_C"])
        self.assertEqual(result["remaining"], [])

        result2 = reconciler.reconcile(
            ["task_A", "task_D"],
            ["task_A"],
            {"task_D": {"found": True, "dispatch_id": "disp_D"}},
        )
        self.assertEqual(result2["recovered"], ["task_D"])
        self.assertTrue(result2["complete"])


class RetryPolicyTests(_JournalCase):
    def test_requires_reconcile_result_journal_and_identity(self):
        journal = self.new_journal()
        policy = RetryPolicy(journal)
        wid = "task_retry_gate"
        idem = _idem("retry-gate")

        d1 = policy.should_retry(work_order_id=wid, idempotency_key=idem)
        self.assertFalse(d1.allowed)
        self.assertEqual(d1.code, "NO_RETRY_RECONCILE_REQUIRED")

        d2 = policy.should_retry(
            work_order_id=wid, idempotency_key=idem, reconcile_result={}
        )
        self.assertFalse(d2.allowed)
        self.assertEqual(d2.code, "NO_RETRY_RECONCILE_REQUIRED")

        d3 = RetryPolicy().should_retry(
            work_order_id=wid,
            idempotency_key=idem,
            reconcile_result={"outcome": "NOT_APPLIED"},
        )
        self.assertFalse(d3.allowed)
        self.assertEqual(d3.code, "NO_RETRY_JOURNAL_REQUIRED")
        self.assertIsNone(d3.journal_event_id)

        d4 = policy.should_retry(reconcile_result={"outcome": "NOT_APPLIED"})
        self.assertFalse(d4.allowed)
        self.assertEqual(d4.code, "NO_RETRY_IDENTITY_REQUIRED")

        blocked = journal.events(event_type="RETRY_BLOCKED")
        self.assertEqual(len(blocked), 3)
        self.assertEqual(
            _payload(blocked[0])["code"], "NO_RETRY_RECONCILE_REQUIRED"
        )
        self.assertTrue(journal.replay()["chain_ok"])

    def test_never_retry_after_dispatch_events_same_workorder_or_idem(self):
        journal = self.new_journal()
        policy = RetryPolicy(journal)
        event_types = ("DISPATCH_DECISION", "DISPATCH_OUTCOME", "DISPATCH_DISPATCHED")
        for index, event_type in enumerate(event_types):
            wid = f"wo_disp_{index}"
            idem = _idem(f"dispatch-{index}")
            journal.append_event(
                event_type,
                {"decision_type": "DISPATCH", "work_order_id": wid},
                state="DISPATCHED",
                work_order_id=wid,
                idempotency_key=idem,
            )
            result = {
                "outcome": "NOT_APPLIED",
                "work_order_id": wid,
                "idempotency_key": idem,
                "in_flight": False,
                "idempotency_consumed": False,
            }
            decision = policy.should_retry(
                work_order_id=wid, idempotency_key=idem, reconcile_result=result
            )
            self.assertFalse(decision.allowed)
            self.assertFalse(bool(decision))
            self.assertFalse(decision["retry"])
            self.assertEqual(decision.code, "NO_RETRY_ALREADY_DISPATCHED")
            self.assertEqual(decision["code"], "NO_RETRY_ALREADY_DISPATCHED")
            self.assertTrue(decision.journal_event_id)

        # Same work_order with a different idempotency key is still blocked.
        wid_cross = "wo_disp_cross"
        idem_a = _idem("cross-a")
        idem_b = _idem("cross-b")
        journal.append_event(
            "DISPATCH_DECISION",
            {"decision_type": "DISPATCH", "work_order_id": wid_cross},
            work_order_id=wid_cross,
            idempotency_key=idem_a,
        )
        d_same_wo = policy.should_retry(
            work_order_id=wid_cross,
            idempotency_key=idem_b,
            reconcile_result={"outcome": "NOT_APPLIED"},
        )
        self.assertFalse(d_same_wo.allowed)
        self.assertEqual(d_same_wo.code, "NO_RETRY_ALREADY_DISPATCHED")
        # Same idempotency key with a different work_order is still blocked.
        d_same_idem = policy.should_retry(
            work_order_id="wo_other",
            idempotency_key=idem_a,
            reconcile_result={"outcome": "NOT_APPLIED"},
        )
        self.assertFalse(d_same_idem.allowed)
        self.assertEqual(d_same_idem.code, "NO_RETRY_ALREADY_DISPATCHED")

        # Payload-only work_order_id (no indexed column) is also detected.
        journal.append_event(
            "DISPATCH_DECISION",
            {"decision_type": "DISPATCH", "work_order_id": "wo_payload_only"},
            work_order_id=None,
            idempotency_key=None,
        )
        d_payload = policy.should_retry(
            work_order_id="wo_payload_only",
            reconcile_result={"outcome": "NOT_APPLIED"},
        )
        self.assertFalse(d_payload.allowed)
        self.assertEqual(d_payload.code, "NO_RETRY_ALREADY_DISPATCHED")
        self.assertTrue(journal.replay()["chain_ok"])

    def test_indeterminate_always_routes_to_l1_never_retry(self):
        journal = self.new_journal()
        policy = RetryPolicy(journal)
        wid = "wo_indeterminate"
        idem = _idem("indeterminate")
        journal.append_event(
            "INDETERMINATE_MARKED",
            {"reason": "daemon killed mid-dispatch", "auto_reexecuted": False},
            state="INDETERMINATE",
            work_order_id=wid,
            idempotency_key=idem,
        )
        decision = policy.should_retry(
            work_order_id=wid,
            idempotency_key=idem,
            reconcile_result={
                "outcome": "NOT_APPLIED",
                "work_order_id": wid,
                "idempotency_key": idem,
            },
        )
        self.assertFalse(decision.allowed)
        self.assertEqual(decision.code, "L1_INDETERMINATE")
        self.assertTrue(decision.requires_l1)
        self.assertEqual(decision["code"], "L1_INDETERMINATE")
        payload = _payload(journal.events(event_type="RETRY_BLOCKED")[0])
        self.assertEqual(payload["code"], "L1_INDETERMINATE")
        self.assertTrue(payload["requires_l1"])

    def test_unknown_and_other_outcomes_never_retry(self):
        journal = self.new_journal()
        policy = RetryPolicy(journal)
        wid = "wo_outcomes"
        idem = _idem("outcomes")
        cases = [
            ({"outcome": "UNKNOWN"}, "NO_RETRY_UNKNOWN_STATE", False),
            ({"outcome": "INDETERMINATE"}, "L1_INDETERMINATE", True),
            ({"outcome": "APPLIED"}, "NO_RETRY_ALREADY_DISPATCHED", False),
            ({"outcome": "IN_FLIGHT"}, "NO_RETRY_IN_FLIGHT", False),
            ({"reconciled": True}, "NO_RETRY_RECONCILE_NOT_CONCLUSIVE", False),
            (
                {"outcome": "NOT_APPLIED", "timed_out": True},
                "NO_RETRY_RECONCILE_NOT_CONCLUSIVE",
                False,
            ),
            (
                {"outcome": "NOT_APPLIED", "stale": True},
                "NO_RETRY_RECONCILE_STALE",
                False,
            ),
            (
                {"outcome": "NOT_APPLIED", "in_flight": True},
                "NO_RETRY_IN_FLIGHT",
                False,
            ),
            (
                {"outcome": "NOT_APPLIED", "idempotency_consumed": True},
                "NO_RETRY_IDEMPOTENCY_CONSUMED",
                False,
            ),
            (
                {"outcome": "NOT_APPLIED", "ok": False},
                "NO_RETRY_RECONCILE_NOT_CONCLUSIVE",
                False,
            ),
            (
                {"outcome": "SOMETHING_ELSE"},
                "NO_RETRY_RECONCILE_NOT_CONCLUSIVE",
                False,
            ),
        ]
        for result, expected_code, expected_l1 in cases:
            decision = policy.should_retry(
                work_order_id=wid, idempotency_key=idem, reconcile_result=result
            )
            self.assertFalse(decision.allowed, msg=f"{result} -> {decision.code}")
            self.assertEqual(decision.code, expected_code, msg=str(result))
            self.assertEqual(decision.requires_l1, expected_l1, msg=str(result))
        self.assertTrue(journal.replay()["chain_ok"])

    def test_retry_allowed_after_not_applied_then_blocked_after_dispatch(self):
        journal = self.new_journal()
        policy = RetryPolicy(journal)
        wid = "wo_allowed"
        idem = _idem("allowed")
        result = {
            "outcome": "NOT_APPLIED",
            "work_order_id": wid,
            "idempotency_key": idem,
            "in_flight": False,
            "idempotency_consumed": False,
        }
        decision = policy.should_retry(
            work_order_id=wid, idempotency_key=idem, reconcile_result=result
        )
        self.assertTrue(decision.allowed)
        self.assertTrue(bool(decision))
        self.assertTrue(decision.retry)
        self.assertEqual(decision.code, "RETRY_ALLOWED_NOT_APPLIED")
        self.assertIsNone(decision.journal_event_id)
        self.assertEqual(journal.events(event_type="RETRY_BLOCKED"), [])

        # Once a dispatch decision is journalled, the same identity is never retried.
        journal.append_event(
            "DISPATCH_DECISION",
            {"decision_type": "DISPATCH", "work_order_id": wid},
            state="DECIDED",
            work_order_id=wid,
            idempotency_key=idem,
        )
        blocked = policy.should_retry(
            work_order_id=wid, idempotency_key=idem, reconcile_result=result
        )
        self.assertFalse(blocked.allowed)
        self.assertEqual(blocked.code, "NO_RETRY_ALREADY_DISPATCHED")
        self.assertEqual(len(journal.events(event_type="RETRY_BLOCKED")), 1)
        # Repeating the retry check remains blocked forever.
        again = policy.should_retry(
            work_order_id=wid, idempotency_key=idem, reconcile_result=result
        )
        self.assertFalse(again.allowed)
        self.assertEqual(again.code, "NO_RETRY_ALREADY_DISPATCHED")
        self.assertEqual(len(journal.events(event_type="RETRY_BLOCKED")), 2)
        self.assertTrue(journal.replay()["chain_ok"])

    def test_journal_in_flight_submitted_event_blocks_retry(self):
        journal = self.new_journal()
        policy = RetryPolicy(journal)
        wid = "wo_submitted"
        idem = _idem("submitted")
        journal.append_event(
            "DISPATCH_SUBMITTED",
            {"work_order_id": wid},
            work_order_id=wid,
            idempotency_key=idem,
        )
        decision = policy.should_retry(
            work_order_id=wid,
            idempotency_key=idem,
            reconcile_result={"outcome": "NOT_APPLIED"},
        )
        self.assertFalse(decision.allowed)
        self.assertEqual(decision.code, "NO_RETRY_IN_FLIGHT")

    def test_reconciler_not_applied_integration_with_retry_policy(self):
        journal = self.new_journal()
        reconciler = Reconciler(journal)
        result = reconciler.reconcile(
            ["task_A", "task_B"],
            ["task_A"],
            {
                "dispatch_show": {
                    "lookups": [
                        {
                            "lookup_by": "work_order_id",
                            "lookup_value": "task_B",
                            "found": False,
                            "work_order_id": "task_B",
                            "application_state": "NOT_APPLIED",
                        }
                    ]
                }
            },
        )
        self.assertEqual(result["not_applied"], ["task_B"])
        policy = RetryPolicy(journal)
        idem = _idem("reconciler-not-applied")
        allowed = policy.should_retry(
            work_order_id="task_B",
            idempotency_key=idem,
            reconcile_result=result,
        )
        self.assertTrue(allowed.allowed)
        self.assertEqual(allowed.code, "RETRY_ALLOWED_NOT_APPLIED")

        # If reconcile reports UNKNOWN instead, retry is refused.
        unknown_result = dict(result)
        unknown_result["application_states"] = {"task_B": "UNKNOWN"}
        unknown_result["not_applied"] = []
        denied = policy.should_retry(
            work_order_id="task_B",
            idempotency_key=idem,
            reconcile_result=unknown_result,
        )
        self.assertFalse(denied.allowed)
        self.assertEqual(denied.code, "NO_RETRY_UNKNOWN_STATE")

    def test_reconcile_identity_mismatch_and_conflicting_outcome(self):
        journal = self.new_journal()
        policy = RetryPolicy(journal)
        mismatch = policy.should_retry(
            work_order_id="task_A",
            reconcile_result={
                "outcome": "NOT_APPLIED",
                "work_order_id": "task_B",
            },
        )
        self.assertFalse(mismatch.allowed)
        self.assertEqual(mismatch.code, "NO_RETRY_RECONCILE_IDENTITY_MISMATCH")

        conflict = policy.should_retry(
            work_order_id="task_A",
            reconcile_result={"outcome": "UNKNOWN"},
            reconcile_outcome="NOT_APPLIED",
        )
        self.assertFalse(conflict.allowed)
        self.assertEqual(conflict.code, "NO_RETRY_RECONCILE_NOT_CONCLUSIVE")


class CompensationTests(unittest.TestCase):
    def test_bounded_compensation_is_accepted_and_not_applied(self):
        original = _original_spec()
        observed = _bounded_observed()
        result = build_compensation(original, observed)
        self.assertTrue(result["ok"])
        self.assertTrue(result["accepted"])
        self.assertTrue(result["bounded"])
        self.assertTrue(result["not_wider"])
        self.assertEqual(result["code"], "COMPENSATION_BOUNDED")
        self.assertIs(result["compensation"], result["spec"])
        self.assertIs(result["compensation"], result["compensation_spec"])
        self.assertFalse(result["applied"])
        self.assertTrue(result["requires_approval"])
        self.assertTrue(result["approval_required_before_apply"])
        self.assertEqual(result["approval_owner"], "OWNER")
        self.assertTrue(result["structured_fields_only"])
        self.assertTrue(result["free_text_ignored"])

        comp = result["compensation"]
        self.assertEqual(comp["scopes"], ["scope_a"])
        self.assertEqual(comp["paths"], ["segment2/drills/x/a.txt"])
        self.assertEqual(comp["bytes"], 128)
        self.assertEqual(comp["items"], ["item_1"])
        self.assertEqual(comp["side_effects"], ["write_file"])
        self.assertEqual(comp["tools"], ["filesystem.write"])
        self.assertEqual(comp["expiry"], "2026-12-29T11:00:00Z")
        self.assertEqual(comp["work_order_id"], "task_comp_1")

        comparison = compensation_not_wider(original, comp)
        self.assertTrue(comparison["ok"])
        self.assertTrue(comparison["not_wider"])
        self.assertEqual(comparison["violations"], [])
        for dim in (
            "scopes", "paths", "bytes", "items", "side_effects", "tools", "expiry",
        ):
            self.assertTrue(comparison["dims"][dim]["ok"])

    def test_compensation_rejected_when_any_dimension_widens(self):
        original = _original_spec()
        cases = [
            ("scopes", {"affected_scopes": ["scope_a", "scope_extra"]}),
            (
                "paths",
                {
                    "affected_paths": [
                        "segment2/drills/x/a.txt",
                        "C:/Windows/System32/cmd.exe",
                    ]
                },
            ),
            ("bytes", {"bytes_written": 2048}),
            ("items", {"items_touched": ["item_1", "item_extra"]}),
            (
                "side_effects",
                {"side_effects_observed": ["write_file", "delete_file"]},
            ),
            ("tools", {"tools_used": ["filesystem.write", "shell.exec"]}),
            ("expiry", {"compensation_expiry": "2026-12-29T13:00:00Z"}),
        ]
        for dim, observed in cases:
            with self.subTest(dim=dim):
                result = build_compensation(original, observed)
                self.assertFalse(result["ok"])
                self.assertFalse(result["accepted"])
                self.assertFalse(result["bounded"])
                self.assertFalse(result["not_wider"])
                self.assertEqual(
                    result["code"], "COMPENSATION_WIDER_THAN_ORIGINAL_REJECTED"
                )
                self.assertIn(dim, result["violations"])
                self.assertIsNone(result["compensation"])
                self.assertIsNone(result["spec"])
                self.assertIsNone(result["compensation_spec_digest"])
                self.assertFalse(result["applied"])
                self.assertTrue(result["requires_approval"])
                self.assertFalse(result["comparison"]["ok"])
                self.assertIn(dim, result["comparison"]["violations"])

    def test_mechanical_comparator_rejects_every_widening_dimension(self):
        original = _original_spec()
        wider_specs = {
            "scopes": dict(original, scopes=original["scopes"] + ["scope_x"]),
            "paths": dict(
                original, paths=original["paths"] + ["C:/Windows/evil.txt"]
            ),
            "bytes": dict(original, bytes=original["bytes"] + 1),
            "items": dict(original, items=original["items"] + ["item_x"]),
            "side_effects": dict(
                original, side_effects=original["side_effects"] + ["delete_file"]
            ),
            "tools": dict(original, tools=original["tools"] + ["shell.exec"]),
            "expiry": dict(original, expiry="2026-12-29T12:00:01Z"),
        }
        for dim, spec in wider_specs.items():
            with self.subTest(dim=dim):
                comparison = compensation_not_wider(original, spec)
                self.assertFalse(comparison["ok"])
                self.assertEqual(comparison["code"], "COMPENSATION_WIDER_THAN_ORIGINAL")
                self.assertIn(dim, comparison["violations"])

        # Narrower/equal/omitted dimensions are accepted.
        narrower = {
            "scopes": ["scope_a"],
            "paths": ["segment2/drills/x/a.txt"],
            "bytes": 0,
            "items": ["item_1"],
            "side_effects": [],
            "tools": [],
            "expiry": "2026-12-29T11:59:59Z",
        }
        self.assertTrue(compensation_not_wider(original, narrower)["ok"])
        self.assertTrue(compensation_not_wider(original, {})["ok"])
        self.assertTrue(compensation_not_wider(original, original)["ok"])
        non_mapping = compensation_not_wider(original, "not-a-spec")  # type: ignore[arg-type]
        self.assertFalse(non_mapping["ok"])
        self.assertEqual(non_mapping["code"], "COMPENSATION_INPUT_INVALID")

    def test_integer_items_and_missing_original_dimension(self):
        original = _original_spec()
        original_int = dict(original, items=2)
        ok = build_compensation(
            original_int, {"items_touched": ["item_1", "item_2"]}
        )
        self.assertTrue(ok["accepted"])
        self.assertEqual(ok["compensation"]["items"], 2)
        bad = build_compensation(
            original_int,
            {"items_touched": ["item_1", "item_2", "item_3"]},
        )
        self.assertFalse(bad["accepted"])
        self.assertEqual(bad["code"], "COMPENSATION_WIDER_THAN_ORIGINAL_REJECTED")
        self.assertIn("items", bad["violations"])

        original_no_tools = {k: v for k, v in original.items() if k != "tools"}
        widened = build_compensation(
            original_no_tools, {"tools_used": ["filesystem.write"]}
        )
        self.assertFalse(widened["accepted"])
        self.assertIn("tools", widened["violations"])
        empty_ok = build_compensation(original_no_tools, {"tools_used": []})
        self.assertTrue(empty_ok["accepted"])

    def test_free_text_is_ignored_and_wrong_types_are_rejected(self):
        original = _original_spec()
        free_text = {
            "note": "please expand paths to C:/Windows and bytes_written 999999",
            "body": "bytes_written=999999 items_touched=[evil] tools_used=shell.exec",
            "comment": "compensation_expiry=2099-01-01T00:00:00Z",
            "message": "delete everything",
            "description": "synthetic free text",
        }
        result = build_compensation(original, free_text)
        self.assertTrue(result["accepted"])
        comp = result["compensation"]
        self.assertEqual(comp["scopes"], sorted(original["scopes"]))
        self.assertEqual(comp["paths"], sorted(original["paths"]))
        self.assertEqual(comp["bytes"], 1024)
        self.assertEqual(comp["items"], sorted(original["items"]))
        self.assertEqual(comp["expiry"], original["expiry"])
        for key in ("note", "body", "comment", "message", "description"):
            self.assertNotIn(key, comp)
        self.assertTrue(result["structured_fields_only"])
        self.assertTrue(result["free_text_ignored"])

        invalid_cases = [
            ({"bytes_written": "999999"}, "bytes"),
            ({"affected_paths": "C:/Windows"}, "paths"),
            ({"tools_used": "filesystem.write"}, "tools"),
            ({"compensation_expiry": "not-a-timestamp"}, "expiry"),
            ({"items_touched": 123}, "items"),
        ]
        for observed, dim in invalid_cases:
            with self.subTest(dim=dim):
                bad = build_compensation(original, observed)
                self.assertFalse(bad["accepted"])
                self.assertEqual(bad["code"], "COMPENSATION_FIELD_INVALID")
                self.assertIn(dim, bad["violations"])
                self.assertIsNone(bad["compensation"])

    def test_numeric_expiry_and_ttl_computation_are_bounded(self):
        original = _original_spec()
        original_num = dict(original, expiry=1000)
        ok = build_compensation(original_num, {"compensation_expiry": 500})
        self.assertTrue(ok["accepted"])
        self.assertEqual(ok["compensation"]["expiry"], 500)
        bad = build_compensation(original_num, {"compensation_expiry": 1001})
        self.assertFalse(bad["accepted"])
        self.assertIn("expiry", bad["violations"])
        mismatch = build_compensation(
            original_num, {"compensation_expiry": "2026-12-29T12:00:00Z"}
        )
        self.assertFalse(mismatch["accepted"])
        self.assertIn("expiry", mismatch["violations"])

        ttl_ok = build_compensation(
            original,
            {
                "observed_at": "2026-12-29T10:00:00Z",
                "compensation_ttl_seconds": 3600,
            },
        )
        self.assertTrue(ttl_ok["accepted"])
        self.assertEqual(
            parse_utc(ttl_ok["compensation"]["expiry"]),
            parse_utc("2026-12-29T11:00:00Z"),
        )
        ttl_bad = build_compensation(
            original,
            {
                "observed_at": "2026-12-29T10:00:00Z",
                "compensation_ttl_seconds": 6 * 3600,
            },
        )
        self.assertFalse(ttl_bad["accepted"])
        self.assertIn("expiry", ttl_bad["violations"])

    def test_compensation_apply_gate_requires_owner_approval(self):
        import tempfile
        original = _original_spec()
        comp = build_compensation(original, _bounded_observed())["compensation"]
        no_approval = compensation_apply_gate(original, comp)
        self.assertFalse(no_approval["ok"])
        self.assertFalse(no_approval["allowed_to_apply"])
        self.assertEqual(no_approval["code"], "APPROVAL_REQUIRED_OWNER_ONLY")
        self.assertFalse(no_approval["applied"])

        wrong_approver = compensation_apply_gate(
            original,
            comp,
            approval_decision={"decision": "APPROVED", "approver_type": "DAEMON"},
        )
        self.assertFalse(wrong_approver["allowed_to_apply"])
        self.assertEqual(wrong_approver["code"], "APPROVAL_REQUIRED_OWNER_ONLY")

        # A caller-supplied Owner approval mapping is NEVER authority.
        fake_owner = compensation_apply_gate(
            original,
            comp,
            approval_decision={"decision": "APPROVED", "approver_type": "OWNER"},
        )
        self.assertFalse(fake_owner["allowed_to_apply"])
        self.assertEqual(fake_owner["code"], "APPROVAL_REQUIRED_OWNER_ONLY")
        self.assertTrue(fake_owner["caller_approval_mapping_ignored"])

        with tempfile.TemporaryDirectory() as td:
            journal = Journal(Path(td) / "approval.sqlite")
            try:
                journal.append_event(
                    "OWNER_COMPENSATION_APPROVAL",
                    {
                        "decision": "APPROVED",
                        "approver_type": "OWNER",
                        "compensation_digest": object_digest(comp),
                        "original_spec_hash": original["spec_hash"],
                    },
                    source="owner",
                    work_order_id=original["work_order_id"],
                )
                owner_ok = compensation_apply_gate(
                    original, comp, journal=journal,
                    work_order_id=original["work_order_id"],
                )
            finally:
                journal.close()
        self.assertTrue(owner_ok["allowed_to_apply"])
        self.assertEqual(owner_ok["code"], "COMPENSATION_APPLY_AUTHORIZED")
        self.assertFalse(owner_ok["applied"])

        wider = dict(comp, paths=["C:/Windows/evil.txt"])
        wider_ok = compensation_apply_gate(
            original,
            wider,
            approval_decision={"decision": "APPROVED", "approver_type": "OWNER"},
        )
        self.assertFalse(wider_ok["allowed_to_apply"])
        self.assertEqual(
            wider_ok["code"], "COMPENSATION_WIDER_THAN_ORIGINAL_REJECTED"
        )


class CompensationJournalTests(_JournalCase):
    def test_compensation_decision_is_journalled_but_never_applied(self):
        journal = self.new_journal()
        original = _original_spec()
        accepted = build_compensation(
            original, _bounded_observed(), journal=journal
        )
        self.assertTrue(accepted["accepted"])
        self.assertFalse(accepted["applied"])
        rejected = build_compensation(
            original,
            {"bytes_written": 999999},
            journal=journal,
        )
        self.assertFalse(rejected["accepted"])
        events = journal.events(event_type="COMPENSATION_DECISION")
        self.assertEqual(len(events), 2)
        p0, p1 = _payload(events[0]), _payload(events[1])
        self.assertTrue(p0["accepted"])
        self.assertFalse(p0["applied"])
        self.assertTrue(p0["requires_approval"])
        self.assertEqual(p0["original_spec_digest"], accepted["original_spec_digest"])
        self.assertEqual(p0["compensation_spec_digest"], accepted["compensation_spec_digest"])
        self.assertFalse(p1["accepted"])
        self.assertFalse(p1["applied"])
        self.assertEqual(events[1]["state"], "REJECTED")
        self.assertTrue(journal.replay()["chain_ok"])


class FullSqliteIntegrationTests(_JournalCase):
    def test_end_to_end_real_sqlite_journal(self):
        journal = self.new_journal("integration.sqlite")
        path = journal.path
        self.assertEqual(journal.settings()["journal_mode"], "wal")

        reconciler = Reconciler(journal)
        result = reconciler.reconcile(
            ["task_A", "task_B", "task_C"],
            ["task_A"],
            {
                "task_list": {
                    "attempted": True,
                    "ok": True,
                    "found_ids": ["task_B"],
                },
                "dispatch_show": {
                    "lookups": [
                        {
                            "lookup_by": "work_order_id",
                            "lookup_value": "task_C",
                            "found": False,
                            "work_order_id": "task_C",
                            "application_state": "NOT_APPLIED",
                        }
                    ]
                },
            },
        )
        self.assertEqual(result["recovered"], ["task_B"])
        self.assertEqual(result["remaining"], ["task_C"])
        self.assertEqual(result["not_applied"], ["task_C"])
        self.assertEqual(result["application_states"], {"task_C": "NOT_APPLIED"})

        policy = RetryPolicy(journal)
        idem = _idem("integration-task-c")
        allowed = policy.should_retry(
            work_order_id="task_C",
            idempotency_key=idem,
            reconcile_result=result,
        )
        self.assertTrue(allowed.allowed)
        self.assertEqual(allowed.code, "RETRY_ALLOWED_NOT_APPLIED")

        # A real dispatch decision is recorded; retry must then be blocked.
        journal.append_event(
            "DISPATCH_DECISION",
            {"decision_type": "DISPATCH", "work_order_id": "task_C"},
            state="DECIDED",
            work_order_id="task_C",
            idempotency_key=idem,
        )
        blocked = policy.should_retry(
            work_order_id="task_C",
            idempotency_key=idem,
            reconcile_result=result,
        )
        self.assertFalse(blocked.allowed)
        self.assertEqual(blocked.code, "NO_RETRY_ALREADY_DISPATCHED")
        self.assertTrue(blocked.journal_event_id)

        comp = build_compensation(
            _original_spec(), _bounded_observed(), journal=journal
        )
        self.assertTrue(comp["accepted"])
        self.assertFalse(comp["applied"])
        self.assertTrue(comp["requires_approval"])

        snapshot = journal.replay()
        self.assertTrue(snapshot["chain_ok"])
        self.assertEqual(snapshot["hash_errors"], [])
        types = {row["event_type"] for row in journal.events()}
        for expected in (
            "RECONCILE_RESULT",
            "RECOVERY_BY_REQUERY",
            "RETRY_BLOCKED",
            "COMPENSATION_DECISION",
            "DISPATCH_DECISION",
        ):
            self.assertIn(expected, types)
        self.assertGreaterEqual(snapshot["counts"]["RECONCILE_RESULT"], 1)
        self.assertEqual(snapshot["counts"]["RECOVERY_BY_REQUERY"], 1)
        self.assertGreaterEqual(snapshot["counts"]["RETRY_BLOCKED"], 1)
        expected_rows = snapshot["seq_count"]

        # Verify the backing store with the raw sqlite3 driver.
        self.close_journal(journal)
        conn = sqlite3.connect(str(path))
        try:
            count = conn.execute("SELECT COUNT(*) FROM events").fetchone()[0]
            distinct_types = {
                row[0] for row in conn.execute(
                    "SELECT DISTINCT event_type FROM events"
                ).fetchall()
            }
        finally:
            conn.close()
        self.assertEqual(count, expected_rows)
        self.assertIn("RECONCILE_RESULT", distinct_types)
        self.assertIn("RECOVERY_BY_REQUERY", distinct_types)
        self.assertIn("RETRY_BLOCKED", distinct_types)

        # Reopen with the real Journal and verify the digest chain again.
        reopened = Journal(path)
        self._journals.append(reopened)
        reopened_snapshot = reopened.replay()
        self.assertTrue(reopened_snapshot["chain_ok"])
        self.assertEqual(reopened_snapshot["seq_count"], expected_rows)


if __name__ == "__main__":
    unittest.main()
