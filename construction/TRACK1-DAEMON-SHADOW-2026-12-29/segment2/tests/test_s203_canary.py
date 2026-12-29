"""Tests for S2-03 canary bucketing, ownership exclusion, and denominator."""

from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from courier2.canary import (  # noqa: E402
    DENOMINATOR_ACCOUNT_OWNER,
    DENOMINATOR_CURRENT,
    DENOMINATOR_TARGET,
    BucketOwner,
    BucketOwnershipRegistry,
    DenominatorMutationDenied,
    DenominatorRef,
    authoritative_denominator,
    bucket_descriptor,
    bucket_for_category,
    bucket_id_for_category,
    claim_denominator_account,
    compute_denominator,
    current_denominator,
    denominator_owner,
    evaluate_canary_on_courier_subset,
    is_synthetic,
    mutate_denominator,
    target_denominator,
)
from courier2.journal import Journal  # noqa: E402


def _payload(row):
    return json.loads(row["payload_json"])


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


class BucketTests(unittest.TestCase):
    def test_bucket_is_sha256_of_category_and_recomputable(self):
        category = "LOW_RISK_READ_ONLY_CHECK"
        expected_full = int(
            hashlib.sha256(category.encode("utf-8")).hexdigest(), 16
        ) % 16
        self.assertEqual(bucket_for_category(category), expected_full)
        self.assertEqual(bucket_for_category(category, 16), expected_full)
        for count in (1, 2, 4, 8, 16, 64):
            bucket = bucket_for_category(category, count)
            self.assertGreaterEqual(bucket, 0)
            self.assertLess(bucket, count)
            expected = int(
                hashlib.sha256(category.encode("utf-8")).hexdigest(), 16
            ) % count
            self.assertEqual(bucket, expected)

    def test_bucket_independent_of_order_and_repetition(self):
        categories = [
            "LOW_RISK_READ_ONLY_CHECK",
            "CONTROLLED_ISOLATED_DRILL",
            "FAKE_SEAT_LOGIC_DRILL",
            "OTHER_CATEGORY_A",
            "OTHER_CATEGORY_B",
        ]
        first = {c: bucket_for_category(c) for c in categories}
        second = {c: bucket_for_category(c) for c in reversed(categories)}
        self.assertEqual(first, second)
        for _ in range(5):
            for c in categories:
                self.assertEqual(bucket_for_category(c), first[c])
        # 8 categories always fit into 16 buckets.
        self.assertEqual(bucket_for_category(categories[0]), first[categories[0]])

    def test_bucket_descriptor_and_bucket_id(self):
        desc = bucket_descriptor("LOW_RISK_READ_ONLY_CHECK", 16)
        self.assertEqual(desc["bucket"], bucket_for_category("LOW_RISK_READ_ONLY_CHECK", 16))
        self.assertEqual(desc["category_sha256"], hashlib.sha256(b"LOW_RISK_READ_ONLY_CHECK").hexdigest())
        self.assertEqual(desc["bucket_id"], bucket_id_for_category("LOW_RISK_READ_ONLY_CHECK", 16))
        self.assertEqual(desc["bucket_id"], f"B{desc['bucket']:02d}/16")

    def test_invalid_bucket_inputs_raise(self):
        with self.assertRaises(ValueError):
            bucket_for_category("")
        with self.assertRaises(ValueError):
            bucket_for_category(None)  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            bucket_for_category("CAT", 0)
        with self.assertRaises(Exception):
            bucket_for_category("CAT", True)  # type: ignore[arg-type]


class OwnershipRegistryTests(_JournalCase):
    def test_single_owner_and_conflict_rejected_in_memory(self):
        registry = BucketOwnershipRegistry()
        cat = "LOW_RISK_READ_ONLY_CHECK"
        first = registry.claim(cat, BucketOwner.COURIER_DISPATCH)
        self.assertTrue(first.accepted)
        self.assertEqual(first.owner, "COURIER_DISPATCH")
        self.assertEqual(first.reason, "OK")

        again = registry.claim(cat, "COURIER_DISPATCH")
        self.assertTrue(again.accepted)
        self.assertEqual(again.reason, "ALREADY_OWNED_SAME_OWNER")
        self.assertEqual(registry.owner_of(cat), BucketOwner.COURIER_DISPATCH)
        self.assertTrue(registry.owner_of(cat) == "COURIER_DISPATCH")
        self.assertTrue(registry.is_owned_by(cat, "COURIER_DISPATCH"))

        conflict = registry.claim(cat, BucketOwner.CANARY_ENFORCE)
        self.assertFalse(conflict.accepted)
        self.assertEqual(conflict.reason, "REJECTED_CATEGORY_ALREADY_OWNED")
        self.assertEqual(conflict.owner, "COURIER_DISPATCH")
        self.assertEqual(registry.owner_of(cat), BucketOwner.COURIER_DISPATCH)

        conflict2 = registry.claim(cat, "COMPOSITE_ONLY")
        self.assertFalse(conflict2.accepted)
        self.assertEqual(conflict2.reason, "REJECTED_CATEGORY_ALREADY_OWNED")
        self.assertEqual(registry.owners_snapshot(), {cat: "COURIER_DISPATCH"})

        other = registry.claim("OTHER_CATEGORY", BucketOwner.COMPOSITE_ONLY)
        self.assertTrue(other.accepted)
        self.assertEqual(registry.owner_of("OTHER_CATEGORY"), BucketOwner.COMPOSITE_ONLY)

    def test_dual_true_sequential_both_orders_rejected_and_journalled(self):
        journal = self.new_journal()
        cat = "LOW_RISK_READ_ONLY_CHECK"

        # Order 1: canary enforce first, then courier dispatch.
        reg1 = BucketOwnershipRegistry(journal)
        c1 = reg1.claim(cat, "CANARY_ENFORCE")
        self.assertTrue(c1.accepted)
        c2 = reg1.claim(cat, "COURIER_DISPATCH")
        self.assertFalse(c2.accepted)
        self.assertEqual(c2.reason, "REJECTED_CATEGORY_ALREADY_OWNED")
        self.assertEqual(reg1.owner_of(cat), BucketOwner.CANARY_ENFORCE)

        # Order 2 (new category): courier dispatch first, then canary enforce.
        cat2 = "CONTROLLED_ISOLATED_DRILL"
        c3 = reg1.claim(cat2, "COURIER_DISPATCH")
        self.assertTrue(c3.accepted)
        c4 = reg1.claim(cat2, "CANARY_ENFORCE")
        self.assertFalse(c4.accepted)
        self.assertEqual(c4.reason, "REJECTED_CATEGORY_ALREADY_OWNED")
        self.assertEqual(reg1.owner_of(cat2), BucketOwner.COURIER_DISPATCH)

        rejected_events = journal.events(event_type="CANARY_DUAL_TRUE_REJECTED")
        self.assertEqual(len(rejected_events), 2)
        self.assertTrue(all(_payload(e)["dual_true"] is True for e in rejected_events))
        self.assertTrue(all(
            _payload(e)["reason"] == "REJECTED_CATEGORY_ALREADY_OWNED"
            for e in rejected_events
        ))
        assigned = journal.events(event_type="CANARY_BUCKET_ASSIGNED")
        self.assertEqual(len(assigned), 2)
        self.assertEqual(len({_payload(e)["category"] for e in assigned}), 2)
        self.assertTrue(journal.replay()["chain_ok"])

    def test_dual_true_concurrent_claim_allows_exactly_one_owner(self):
        journal = self.new_journal()
        registry = BucketOwnershipRegistry(journal)
        cat = "LOW_RISK_READ_ONLY_CHECK"
        barrier = threading.Barrier(2)

        def worker(owner):
            barrier.wait(timeout=10)
            return registry.claim(cat, owner)

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [
                pool.submit(worker, BucketOwner.CANARY_ENFORCE),
                pool.submit(worker, BucketOwner.COURIER_DISPATCH),
            ]
            results = [f.result(timeout=10) for f in futures]

        accepted = [r for r in results if r.accepted]
        rejected = [r for r in results if not r.accepted]
        self.assertEqual(len(accepted), 1)
        self.assertEqual(len(rejected), 1)
        self.assertEqual(rejected[0].reason, "REJECTED_CATEGORY_ALREADY_OWNED")
        self.assertEqual(registry.owner_of(cat), accepted[0].owner)
        self.assertEqual(len(registry.owners_snapshot()), 1)

        self.assertEqual(len(journal.events(event_type="CANARY_BUCKET_ASSIGNED")), 1)
        self.assertEqual(len(journal.events(event_type="CANARY_DUAL_TRUE_REJECTED")), 1)
        self.assertTrue(journal.replay()["chain_ok"])

    def test_registry_persists_and_rehydrates_from_real_journal(self):
        journal = self.new_journal()
        cat = "LOW_RISK_READ_ONLY_CHECK"
        reg1 = BucketOwnershipRegistry(journal)
        self.assertTrue(reg1.claim(cat, "CANARY_ENFORCE").accepted)

        reg2 = BucketOwnershipRegistry(journal)
        self.assertEqual(reg2.owner_of(cat), BucketOwner.CANARY_ENFORCE)
        rejected = reg2.claim(cat, "COURIER_DISPATCH")
        self.assertFalse(rejected.accepted)
        self.assertEqual(rejected.reason, "REJECTED_CATEGORY_ALREADY_OWNED")

        path = journal.path
        self.close_journal(journal)
        reopened = Journal(path)
        self._journals.append(reopened)
        reg3 = BucketOwnershipRegistry(reopened)
        self.assertEqual(reg3.owner_of(cat), BucketOwner.CANARY_ENFORCE)
        self.assertTrue(reopened.replay()["chain_ok"])
        assigned = reopened.events(event_type="CANARY_BUCKET_ASSIGNED")
        self.assertEqual(len(assigned), 1)
        payload = _payload(assigned[0])
        self.assertEqual(payload["owner"], "CANARY_ENFORCE")
        self.assertEqual(payload["bucket"], bucket_for_category(cat))
        self.assertTrue(payload["accepted"])

    def test_invalid_owner_and_category_rejected(self):
        registry = BucketOwnershipRegistry()
        with self.assertRaises(ValueError):
            registry.claim("CAT", "OWNER_NOT_ALLOWED")
        with self.assertRaises(ValueError):
            registry.claim("", "COURIER_DISPATCH")
        with self.assertRaises(ValueError):
            registry.owner_of("")
        self.assertEqual(registry.owners_snapshot(), {})


class CanarySubsetTests(_JournalCase):
    def test_courier_owned_category_records_would_block_only(self):
        journal = self.new_journal()
        registry = BucketOwnershipRegistry(journal)
        cat = "LOW_RISK_READ_ONLY_CHECK"
        registry.claim(cat, "COURIER_DISPATCH")
        workorder = {"work_order_id": "wo_courier_1", "category": cat}

        ev = evaluate_canary_on_courier_subset(cat, workorder, True, registry)
        self.assertTrue(ev.would_block)
        self.assertFalse(ev.enforced)
        self.assertTrue(ev.record_only)
        self.assertTrue(ev.dispatch_allowed)
        self.assertEqual(ev.owner, "COURIER_DISPATCH")
        self.assertEqual(ev.code, "COURIER_SUBSET_WOULD_BLOCK_RECORDED")
        self.assertEqual(ev.event_type, "CANARY_WOULD_BLOCK")
        self.assertTrue(ev["would_block"])
        self.assertFalse(ev["enforced"])

        ev2 = registry.evaluate_courier_subset(cat, workorder, False)
        self.assertFalse(ev2.would_block)
        self.assertFalse(ev2.enforced)
        self.assertTrue(ev2.record_only)
        self.assertTrue(ev2.dispatch_allowed)
        self.assertEqual(ev2.code, "COURIER_SUBSET_CLEAR")

        # Never a true block for a courier-owned category.
        self.assertEqual(journal.events(event_type="DISPATCH_DENIED"), [])
        wb_events = journal.events(event_type="CANARY_WOULD_BLOCK")
        self.assertEqual(len(wb_events), 2)
        p1 = _payload(wb_events[0])
        p2 = _payload(wb_events[1])
        self.assertTrue(p1["would_block"])
        self.assertFalse(p1["enforced"])
        self.assertTrue(p1["record_only"])
        self.assertTrue(p1["dispatch_allowed"])
        self.assertFalse(p2["would_block"])
        self.assertTrue(journal.replay()["chain_ok"])

    def test_canary_enforce_owner_rejects_courier_dispatch(self):
        journal = self.new_journal()
        registry = BucketOwnershipRegistry(journal)
        cat = "CONTROLLED_ISOLATED_DRILL"
        registry.claim(cat, "CANARY_ENFORCE")
        workorder = {"work_order_id": "wo_canary_1", "category": cat}
        for predicate in (True, False):
            ev = evaluate_canary_on_courier_subset(cat, workorder, predicate, registry)
            self.assertFalse(ev.dispatch_allowed)
            self.assertTrue(ev.enforced)
            self.assertFalse(ev.record_only)
            self.assertEqual(ev.code, "COURIER_DISPATCH_BLOCKED_BY_CANARY_OWNER")
            self.assertEqual(ev.event_type, "DISPATCH_DENIED")
        denied = journal.events(event_type="DISPATCH_DENIED")
        self.assertEqual(len(denied), 2)
        for row in denied:
            payload = _payload(row)
            self.assertEqual(payload["code"], "COURIER_DISPATCH_BLOCKED_BY_CANARY_OWNER")
            self.assertFalse(payload["dispatch_allowed"])
        self.assertEqual(journal.events(event_type="CANARY_WOULD_BLOCK"), [])

    def test_composite_and_unowned_categories_fail_closed(self):
        journal = self.new_journal()
        registry = BucketOwnershipRegistry(journal)
        cat = "FAKE_SEAT_LOGIC_DRILL"
        registry.claim(cat, "COMPOSITE_ONLY")
        ev = evaluate_canary_on_courier_subset(
            cat, {"work_order_id": "wo_comp", "category": cat}, True, registry
        )
        self.assertFalse(ev.dispatch_allowed)
        self.assertFalse(ev.enforced)
        self.assertTrue(ev.record_only)
        self.assertEqual(ev.code, "COMPOSITE_ONLY_NO_TRUE_DISPATCH")
        self.assertEqual(ev.event_type, "CANARY_WOULD_BLOCK")

        unowned = evaluate_canary_on_courier_subset(
            "OTHER_UNOWNED", {"work_order_id": "wo_unowned"}, True, registry
        )
        self.assertFalse(unowned.dispatch_allowed)
        self.assertFalse(unowned.enforced)
        self.assertEqual(unowned.code, "CATEGORY_UNOWNED_NO_DISPATCH")
        self.assertIsNone(unowned.owner)
        self.assertEqual(journal.events(event_type="DISPATCH_DENIED"), [])

    def test_workorder_category_mismatch_and_structured_predicate(self):
        journal = self.new_journal()
        registry = BucketOwnershipRegistry(journal)
        cat = "LOW_RISK_READ_ONLY_CHECK"
        registry.claim(cat, "COURIER_DISPATCH")

        mismatch = evaluate_canary_on_courier_subset(
            cat,
            {"work_order_id": "wo_mismatch", "category": "DIFFERENT_CATEGORY"},
            True,
            registry,
        )
        self.assertFalse(mismatch.dispatch_allowed)
        self.assertEqual(mismatch.code, "WORKORDER_CATEGORY_MISMATCH")
        self.assertEqual(mismatch.event_type, "DISPATCH_DENIED")
        self.assertEqual(
            len(journal.events(event_type="DISPATCH_DENIED")), 1
        )

        # Structured mapping predicate is accepted only with a real boolean.
        ok = evaluate_canary_on_courier_subset(
            cat,
            {"work_order_id": "wo_structured", "category": cat},
            {"would_block": True},
            registry,
        )
        self.assertTrue(ok.would_block)
        self.assertTrue(ok.dispatch_allowed)
        self.assertFalse(ok.enforced)
        # Free-text/non-boolean predicates are rejected outright.
        for bad in ("true", "false", 1, 0, None, {"would_block": "true"}):
            with self.assertRaises(ValueError):
                evaluate_canary_on_courier_subset(
                    cat,
                    {"work_order_id": "wo_bad", "category": cat},
                    bad,
                    registry,
                )

    def test_journal_only_evaluation_rehydrates_single_owner(self):
        journal = self.new_journal()
        registry = BucketOwnershipRegistry(journal)
        cat = "LOW_RISK_READ_ONLY_CHECK"
        registry.claim(cat, "COURIER_DISPATCH")
        ev = evaluate_canary_on_courier_subset(
            cat, {"work_order_id": "wo_journal_only"}, True, journal=journal
        )
        self.assertEqual(ev.owner, "COURIER_DISPATCH")
        self.assertTrue(ev.would_block)
        self.assertFalse(ev.enforced)
        self.assertTrue(ev.record_only)
        self.assertTrue(ev.dispatch_allowed)
        self.assertEqual(ev.event_type, "CANARY_WOULD_BLOCK")


class DenominatorTests(_JournalCase):
    def test_single_account_owner_and_reference_values(self):
        self.assertEqual(DENOMINATOR_ACCOUNT_OWNER, "GENIE_CARD5_DENOMINATOR_ACCOUNT")
        self.assertEqual(DENOMINATOR_CURRENT, 116)
        self.assertEqual(DENOMINATOR_TARGET, 300)
        self.assertEqual(denominator_owner(), DENOMINATOR_ACCOUNT_OWNER)
        self.assertEqual(current_denominator(), 116)
        self.assertEqual(target_denominator(), 300)

        journal = self.new_journal()
        ref = authoritative_denominator(journal, record=True)
        self.assertEqual(ref.owner_id, DENOMINATOR_ACCOUNT_OWNER)
        self.assertEqual(ref.account_owner, DENOMINATOR_ACCOUNT_OWNER)
        self.assertEqual(ref.current, 116)
        self.assertEqual(ref.target, 300)
        self.assertTrue(ref.read_only)
        self.assertFalse(ref.second_account_permitted)
        snap = ref.snapshot()
        self.assertEqual(snap["current"], 116)
        self.assertEqual(snap["target"], 300)
        self.assertEqual(snap["account_owner"], DENOMINATOR_ACCOUNT_OWNER)
        self.assertTrue(snap["single_account_owner"])
        self.assertFalse(snap["second_account_permitted"])

        ref_events = journal.events(event_type="DENOMINATOR_ACCOUNT_REFERENCE")
        self.assertEqual(len(ref_events), 1)
        payload = _payload(ref_events[0])
        self.assertEqual(payload["account_owner"], DENOMINATOR_ACCOUNT_OWNER)
        self.assertEqual(payload["current"], 116)
        self.assertEqual(payload["target"], 300)
        self.assertTrue(payload["read_only"])
        self.assertFalse(payload["second_account_permitted"])

    def test_mutation_and_claim_attempts_are_denied_and_journalled(self):
        journal = self.new_journal()
        ref = DenominatorRef(journal)
        attempts = [
            lambda: ref.mutate({"current": 999}),
            lambda: ref.set_current(200),
            lambda: ref.set_target(400),
            lambda: ref.claim_owner("OTHER_ACCOUNT"),
            lambda: ref.claim("OTHER_ACCOUNT"),
            lambda: ref.claim_denominator("OTHER_ACCOUNT"),
            lambda: mutate_denominator(journal, current=999, target=999),
            lambda: claim_denominator_account("OTHER_ACCOUNT", journal=journal),
            lambda: setattr(ref, "current", 999),
        ]
        for attempt in attempts:
            with self.assertRaises(DenominatorMutationDenied) as ctx:
                attempt()
            self.assertEqual(ctx.exception.code, "DENOMINATOR_MUTATION_DENIED")
            self.assertIn("DENOMINATOR_MUTATION_DENIED", str(ctx.exception))

        # Values remain the single authoritative 116/300.
        self.assertEqual(ref.current, 116)
        self.assertEqual(ref.target, 300)
        self.assertEqual(DenominatorRef(journal).current, 116)
        self.assertEqual(DenominatorRef(journal).target, 300)

        denied = journal.events(event_type="DENOMINATOR_MUTATION_DENIED")
        self.assertEqual(len(denied), len(attempts))
        for row in denied:
            payload = _payload(row)
            self.assertTrue(payload["denied"])
            self.assertEqual(payload["code"], "DENOMINATOR_MUTATION_DENIED")
            self.assertEqual(payload["account_owner"], DENOMINATOR_ACCOUNT_OWNER)
            self.assertEqual(payload["current_denominator"], 116)
            self.assertEqual(payload["target_denominator"], 300)
            self.assertFalse(payload["second_account_permitted"])
        self.assertTrue(journal.replay()["chain_ok"])

    def test_no_second_denominator_constructible(self):
        journal = self.new_journal()
        with self.assertRaises(TypeError):
            DenominatorRef(journal, owner_id="SECOND_ACCOUNT")  # type: ignore[call-arg]
        with self.assertRaises(TypeError):
            DenominatorRef(journal, current=1, target=2)  # type: ignore[call-arg]
        r1 = DenominatorRef(journal)
        r2 = DenominatorRef(journal)
        self.assertEqual(r1.snapshot(), r2.snapshot())
        self.assertEqual(r1.snapshot()["account_owner"], DENOMINATOR_ACCOUNT_OWNER)
        with self.assertRaises(ValueError):
            DenominatorRef().record_reference()
        # Direct attribute write is denied and audited.
        with self.assertRaises(DenominatorMutationDenied):
            r1.target = 301  # type: ignore[misc]
        self.assertEqual(r1.target, 300)
        self.assertEqual(len(journal.events(event_type="DENOMINATOR_MUTATION_DENIED")), 1)


class SyntheticDenominatorTests(unittest.TestCase):
    def test_is_synthetic_uses_structured_fields_only(self):
        self.assertTrue(is_synthetic({"work_order_id": "wo_1", "synthetic": True}))
        self.assertTrue(is_synthetic({"work_order_id": "wo_2", "source": "SIMULATION"}))
        self.assertTrue(is_synthetic({"work_order_id": "wo_3", "source": "synthetic"}))
        self.assertTrue(is_synthetic({"work_order_id": "SYN-0001"}))
        self.assertTrue(is_synthetic({"id": "SYN-0002"}))
        self.assertTrue(is_synthetic("SYN-0003"))
        self.assertTrue(is_synthetic({"provenance": {"source": "SYNTHETIC"}}))
        self.assertTrue(is_synthetic({"provenance": {"synthetic": True}}))

        # String/number synthetic markers and MOCK/DRILL sources are excluded.
        self.assertTrue(is_synthetic({"work_order_id": "wo_4", "synthetic": "true"}))
        self.assertTrue(is_synthetic({"work_order_id": "wo_5", "synthetic": 1}))
        self.assertTrue(is_synthetic({"work_order_id": "WO-SYN-INT"}))
        self.assertTrue(is_synthetic({"work_order_id": "wo_x", "source": "MOCK"}))
        self.assertTrue(is_synthetic({"work_order_id": "wo_y", "source": "DRILL"}))
        # Free-text fields never control synthetic classification.
        self.assertFalse(is_synthetic({
            "work_order_id": "wo_6",
            "note": "synthetic SIMULATION SYN-999",
            "description": "SYNTHETIC",
            "body": "source=SIMULATION",
            "comment": "id SYN-123",
            "message": "SYN-456",
        }))
        self.assertFalse(is_synthetic({"work_order_id": "wo_7", "source": "PRODUCTION"}))
        self.assertFalse(is_synthetic({"work_order_id": "wo_8", "source": "SIMULATION_LIKE"}))

        class Item:
            def __init__(self, work_order_id, synthetic=False, source=None):
                self.work_order_id = work_order_id
                self.synthetic = synthetic
                self.source = source

        self.assertTrue(is_synthetic(Item("wo_9", synthetic=True)))
        self.assertTrue(is_synthetic(Item("wo_10", source="SIMULATION")))
        self.assertFalse(is_synthetic(Item("wo_11")))

    def test_compute_denominator_dedupes_and_excludes_synthetic(self):
        items = [
            {"work_order_id": "wo_real_1", "note": "synthetic"},
            {"work_order_id": "wo_real_2", "source": "ORCA"},
            {"work_order_id": "wo_real_1", "source": "ORCA"},  # duplicate
            {"work_order_id": "wo_real_3"},
            {"work_order_id": "wo_syn_bool", "synthetic": True},
            {"work_order_id": "wo_syn_sim", "source": "SIMULATION"},
            {"work_order_id": "wo_syn_syn", "source": "SYNTHETIC"},
            {"work_order_id": "SYN-9001"},
            {"work_order_id": "wo_free_text", "synthetic": "true", "note": "SYN-777"},
            {"note": "no identity"},  # invalid -> excluded, not counted
        ]
        result = compute_denominator(items)
        self.assertEqual(result["account_owner"], DENOMINATOR_ACCOUNT_OWNER)
        self.assertEqual(result["denominator"], 3)
        self.assertEqual(result["count"], 3)
        self.assertEqual(result["n"], 3)
        self.assertEqual(
            result["unique_work_order_ids"],
            ["wo_real_1", "wo_real_2", "wo_real_3"],
        )
        self.assertEqual(result["synthetic_excluded"], 5)
        self.assertEqual(result["duplicates_excluded"], 1)
        self.assertEqual(result["invalid_excluded"], 1)
        self.assertTrue(result["synthetic_items_excluded"])
        self.assertTrue(result["single_account_owner"])
        self.assertFalse(result["second_account_permitted"])
        self.assertEqual(result["reference_current"], 116)
        self.assertEqual(result["reference_target"], 300)

        # Order-independent and free-text-independent digest.
        reversed_result = compute_denominator(list(reversed(items)))
        self.assertEqual(result["count"], reversed_result["count"])
        self.assertEqual(result["unique_work_order_ids"], reversed_result["unique_work_order_ids"])
        self.assertEqual(result["digest"], reversed_result["digest"])

        altered_free_text = [
            dict(item, note="completely different free text") if isinstance(item, dict) else item
            for item in items
        ]
        self.assertEqual(
            compute_denominator(altered_free_text)["digest"], result["digest"]
        )

    def test_empty_and_all_synthetic_denominator_is_zero(self):
        self.assertEqual(compute_denominator([])["count"], 0)
        result = compute_denominator([
            {"work_order_id": "SYN-1"},
            {"work_order_id": "SYN-2", "synthetic": True},
        ])
        self.assertEqual(result["count"], 0)
        self.assertEqual(result["unique_work_order_ids"], [])
        self.assertEqual(result["synthetic_excluded"], 2)


if __name__ == "__main__":
    unittest.main()
