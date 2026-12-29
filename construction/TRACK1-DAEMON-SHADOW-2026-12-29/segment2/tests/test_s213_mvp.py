from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from courier2.dispatch import (  # noqa: E402
    SEAT_REAL_MVP,
    STATUS_DISPATCHED,
    STATUS_REJECTED_WHITELIST,
    DispatchBroker,
    DispatchWhitelist,
    WhitelistViolation,
    compute_evidence_digest,
    require_real_dispatch_evidence,
    validate_dispatch_evidence,
)
from courier2.journal import Journal, JournalPayloadRejected  # noqa: E402
from courier2.mvp import (  # noqa: E402
    MvpModeController,
    MvpValidationError,
    board_projection,
    compute_and_record_ux_metrics,
    mvp_journal_summary,
    open_mvp_work_orders,
    reconcile_mvp,
    record_board_card_created,
    record_board_update,
    record_owner_approval,
    record_reply_received,
    record_schedule_update,
    record_seat_started,
    verify_owner_approval,
)
from courier2.util import file_sha256, sha256_prefixed, utc_now  # noqa: E402

TICKET = "TRACK1-DAEMON-S2-2026-12-29"
VALID_SPEC = "sha256:" + "b" * 64
BOARD_CARD = "CARD-MVP-001"
WORK_ORDER = "WO-MVP-2026-12-29-001"
APPROVAL_ID = "OWNER-APPROVAL-2026-12-29-MVP-001"
PARTITION = "segment2/mvp/work"
SEAT = "seat_mvp_codex_01"
CATEGORY = "MVP_CODEX_RESEARCH_DOC"


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def mvp_order(
    work_order_id: str = WORK_ORDER,
    *,
    board_card_id: str = BOARD_CARD,
    approval_id: str = APPROVAL_ID,
    approved_at: str | None = None,
    **overrides: object,
) -> dict[str, object]:
    base: dict[str, object] = {
        "ticket_id": TICKET,
        "work_order_id": work_order_id,
        "category": CATEGORY,
        "target_seat": SEAT,
        "partition": PARTITION,
        "spec_kind": "MVP_DOC_DELIVERABLE",
        "spec_hash": VALID_SPEC,
        "paths": [f"{PARTITION}/deliverable.md"],
        "mvp": True,
        "board_card_id": board_card_id,
        "owner_approved": True,
        "owner_approved_at": approved_at or _iso(datetime.now(timezone.utc)),
        "owner_approval_id": approval_id,
    }
    base.update(overrides)
    return base


class MvpTestBase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="aes-s213-mvp-")
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.db_path = self.root / "journal.sqlite"
        self._journals: list[Journal] = []

    def tearDown(self) -> None:
        for journal in reversed(self._journals):
            try:
                journal.close()
            except Exception:  # noqa: BLE001
                pass
        self._journals.clear()

    def new_journal(self) -> Journal:
        journal = Journal(self.db_path)
        self._journals.append(journal)
        return journal

    def controller(self, journal: Journal, *, config: dict | None = None) -> MvpModeController:
        cfg = config if config is not None else {
            "schema": "TRACK1-S2-MVP-MODE-CONFIG/1",
            "separate_from_activation_gate": True,
            "owner_approval": {"required_per_dispatch": True, "max_age_seconds": 3600},
            "kill_switch": {"max_dispatch_rejection_delay_ms": 1000},
        }
        return MvpModeController(self.root, journal=journal, config=cfg)

    def prep(self, *, enable: bool = True) -> tuple[Journal, MvpModeController]:
        journal = self.new_journal()
        ctl = self.controller(journal)
        if enable:
            ctl.enable(owner_directive_ref="OWNER-DIRECTIVE-2026-12-29T20:05-MVP")
        return journal, ctl

    def approve(self, journal: Journal, order: dict[str, object], **overrides: object) -> dict:
        kwargs = {
            "work_order_id": order["work_order_id"],
            "spec_hash": order["spec_hash"],
            "board_card_id": order["board_card_id"],
            "owner_approval_id": order["owner_approval_id"],
            "owner_approved_at": order["owner_approved_at"],
            "owner_directive_ref": "OWNER-DIRECTIVE-2026-12-29T20:05-MVP",
            "source": "owner_directive",
        }
        kwargs.update(overrides)
        return record_owner_approval(journal, **kwargs)

    def receipts(self) -> dict[str, object]:
        return {"dispatched": [], "called": 0}


class MvpModeSwitchTests(MvpTestBase):
    def test_mvp_mode_defaults_off_and_handwritten_state_file_cannot_enable(self) -> None:
        journal = self.new_journal()
        ctl = self.controller(journal)
        self.assertFalse(ctl.dispatch_gate()["allowed"])
        self.assertEqual(ctl.dispatch_gate()["code"], "MVP_MODE_DISABLED")
        (self.root / "state").mkdir(parents=True, exist_ok=True)
        (self.root / "state" / "mvp-mode.json").write_text(json.dumps({
            "mvp_mode_enabled": True, "enabled": True, "kill_switch_latched": False,
        }), encoding="utf-8")
        self.assertFalse(ctl.dispatch_gate()["allowed"])
        self.assertEqual(ctl.dispatch_gate()["code"], "MVP_MODE_DISABLED")

    def test_owner_enable_and_disable_are_journal_projected(self) -> None:
        journal, ctl = self.prep(enable=False)
        state = ctl.enable(owner_directive_ref="OWNER-DIRECTIVE-2026-12-29T20:05-MVP")
        self.assertTrue(state["mvp_mode_enabled"])
        self.assertTrue(ctl.dispatch_gate()["allowed"])
        self.assertEqual(ctl.load_state()["source_projection"], "JOURNAL_PROJECTION")
        ctl.disable(reason_code="OWNER_PAUSE")
        self.assertFalse(ctl.dispatch_gate()["allowed"])
        self.assertEqual(ctl.dispatch_gate()["code"], "MVP_MODE_DISABLED")

    def test_daemon_cannot_self_enable_or_self_approve(self) -> None:
        journal = self.new_journal()
        with self.assertRaises(JournalPayloadRejected):
            journal.append_event(
                "MVP_MODE_ENABLED",
                {"mvp": True, "owner_directive_ref": "SELF"},
                state="ENABLED", source="daemon",
            )
        with self.assertRaises(JournalPayloadRejected):
            journal.append_event(
                "MVP_OWNER_APPROVAL",
                {
                    "mvp": True, "work_order_id": WORK_ORDER, "spec_hash": VALID_SPEC,
                    "board_card_id": BOARD_CARD, "owner_approved": True,
                    "owner_approved_at": utc_now(), "owner_approval_id": APPROVAL_ID,
                },
                state="APPROVED", source="daemon",
            )
        ctl = self.controller(journal)
        self.assertFalse(ctl.dispatch_gate()["allowed"])

    def test_kill_switch_is_fast_and_latched(self) -> None:
        journal, ctl = self.prep()
        self.assertTrue(ctl.dispatch_gate()["allowed"])
        t0 = time.perf_counter()
        ctl.kill_switch("OWNER_KILL_SWITCH_DRILL")
        gate = ctl.dispatch_gate()
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        self.assertFalse(gate["allowed"])
        self.assertEqual(gate["code"], "MVP_KILL_SWITCH_LATCHED")
        self.assertTrue(gate["state"]["kill_switch_latched"])
        self.assertLess(elapsed_ms, 1000.0)
        rows = journal.events(event_type="KILL_SWITCH_ACTIVATED")
        self.assertEqual(len(rows), 1)
        payload = json.loads(rows[0]["payload_json"])
        self.assertTrue(payload.get("mvp"))
        self.assertEqual(payload.get("scope"), "MVP_MODE")

    def test_mvp_does_not_modify_activation_criteria(self) -> None:
        from courier2.activation_gate import PINNED_CRITERIA_SHA256
        criteria = ROOT / "config" / "activation-criteria.json"
        self.assertEqual(file_sha256(criteria), PINNED_CRITERIA_SHA256)
        journal, ctl = self.prep()
        state = ctl.load_state()
        self.assertTrue(state["activation_gate_separate"])
        self.assertTrue(state["activation_gate_not_claimed_passed"])
        activation_events = [e for e in journal.events() if e["event_type"].startswith("ACTIVATION_")]
        self.assertEqual(activation_events, [])

    def test_journalless_controller_never_enables_from_handwritten_state_file(self) -> None:
        (self.root / "state").mkdir(parents=True, exist_ok=True)
        (self.root / "state" / "mvp-mode.json").write_text(json.dumps({
            "mvp_mode_enabled": True, "enabled": True, "kill_switch_latched": False,
        }), encoding="utf-8")
        ctl = MvpModeController(self.root, journal=None, config={
            "separate_from_activation_gate": True,
            "owner_approval": {"required_per_dispatch": True},
        })
        gate = ctl.dispatch_gate()
        self.assertFalse(gate["allowed"])
        self.assertEqual(gate["code"], "MVP_JOURNAL_REQUIRED")


class MvpWhitelistTests(MvpTestBase):
    def test_mvp_order_requires_mvp_mode_and_owner_approval_fields(self) -> None:
        wl = DispatchWhitelist.load()
        with self.assertRaises(WhitelistViolation) as ctx:
            wl.validate_order(mvp_order(), mvp_allowed=False)
        self.assertEqual(ctx.exception.code, "MVP_MODE_REQUIRED_BEFORE_REAL_DISPATCH")
        with self.assertRaises(WhitelistViolation) as ctx2:
            wl.validate_order(mvp_order(mvp=False), mvp_allowed=True)
        self.assertEqual(ctx2.exception.code, "MVP_FLAG_REQUIRED")
        with self.assertRaises(WhitelistViolation) as ctx3:
            wl.validate_order(mvp_order(owner_approved=False), mvp_allowed=True)
        self.assertEqual(ctx3.exception.code, "OWNER_APPROVAL_REQUIRED")
        with self.assertRaises(WhitelistViolation) as ctx4:
            wl.validate_order(mvp_order(owner_approved_at="not-a-time"), mvp_allowed=True)
        self.assertEqual(ctx4.exception.code, "OWNER_APPROVAL_TIME_INVALID")
        with self.assertRaises(WhitelistViolation) as ctx5:
            wl.validate_order(mvp_order(owner_approval_id="BAD-ID"), mvp_allowed=True)
        self.assertEqual(ctx5.exception.code, "OWNER_APPROVAL_ID_REQUIRED")
        with self.assertRaises(WhitelistViolation) as ctx6:
            wl.validate_order(mvp_order(board_card_id="NOPE"), mvp_allowed=True)
        self.assertEqual(ctx6.exception.code, "BOARD_CARD_ID_REQUIRED")

    def test_mvp_scope_single_seat_and_partition_enforced(self) -> None:
        wl = DispatchWhitelist.load()
        good = wl.validate_order(mvp_order(), mvp_allowed=True)
        self.assertEqual(good.seat_type, SEAT_REAL_MVP)
        self.assertTrue(good.mvp)
        self.assertFalse(good.activation_allowed)
        with self.assertRaises(WhitelistViolation) as ctx:
            wl.validate_order(mvp_order(target_seat="seat_other"), mvp_allowed=True)
        self.assertEqual(ctx.exception.code, "TARGET_SEAT_NOT_ALLOWED")
        with self.assertRaises(WhitelistViolation) as ctx2:
            wl.validate_order(mvp_order(partition="segment2/other"), mvp_allowed=True)
        self.assertEqual(ctx2.exception.code, "PARTITION_OUTSIDE_ALLOWED")
        with self.assertRaises(WhitelistViolation) as ctx3:
            wl.validate_order(mvp_order(spec_kind="MVP_ISOLATED_SMALL_BUILD"), mvp_allowed=True)
        self.assertEqual(ctx3.exception.code, "SPEC_KIND_NOT_ALLOWED")

    def test_mvp_forbidden_effects_rejected(self) -> None:
        wl = DispatchWhitelist.load()
        for verb in ("public_push", "real_spend", "credential_access", "file_delete", "aes_cache_modify"):
            with self.assertRaises(WhitelistViolation) as ctx:
                wl.validate_order(mvp_order(verb=verb), mvp_allowed=True)
            self.assertEqual(ctx.exception.code, "FORBIDDEN_ACTION")

    def test_activation_gate_path_unchanged_for_non_mvp_real_seat(self) -> None:
        wl = DispatchWhitelist.load()
        order = {
            "ticket_id": TICKET,
            "work_order_id": "WO-REAL-GATE-CHECK",
            "category": "LOW_RISK_READ_ONLY_CHECK",
            "target_seat": "seat_track1_s2_narrow_01",
            "partition": "segment2/drills/narrow-slice",
            "spec_kind": "READ_ONLY_CHECK",
            "spec_hash": VALID_SPEC,
            "paths": ["segment2/drills/narrow-slice/check.txt"],
        }
        with self.assertRaises(WhitelistViolation) as ctx:
            wl.validate_order(order, activation_allowed=False, mvp_allowed=True)
        self.assertEqual(ctx.exception.code, "ACTIVATION_GATE_REQUIRED_BEFORE_REAL_DISPATCH")


class MvpBrokerTests(MvpTestBase):
    def _broker(self, journal: Journal, ctl: MvpModeController) -> DispatchBroker:
        return DispatchBroker(journal, mvp_controller=ctl)

    def test_dispatch_without_owner_approval_is_rejected_and_audited(self) -> None:
        journal, ctl = self.prep()
        broker = self._broker(journal, ctl)
        called = {"n": 0}

        def dispatcher(order: dict) -> dict:
            called["n"] += 1
            return {"ok": True, "dispatch_id": "disp_should_not_exist"}

        res = broker.submit(mvp_order(), dispatcher, mvp_mode_allowed=True)
        self.assertEqual(res.status, STATUS_REJECTED_WHITELIST)
        self.assertEqual(res.code, "OWNER_APPROVAL_REQUIRED")
        self.assertEqual(called["n"], 0)
        rejects = [e for e in journal.events(event_type="DISPATCH_REJECTED")]
        self.assertGreaterEqual(len(rejects), 1)
        payload = json.loads(rejects[-1]["payload_json"])
        self.assertEqual(payload.get("code"), "OWNER_APPROVAL_REQUIRED")
        self.assertTrue(payload.get("mvp"))

    def test_dispatch_with_self_asserted_approval_but_no_journal_record_rejected(self) -> None:
        journal, ctl = self.prep()
        broker = self._broker(journal, ctl)
        called = {"n": 0}

        def dispatcher(order: dict) -> dict:
            called["n"] += 1
            return {"ok": True}

        res = broker.submit(mvp_order(), dispatcher, mvp_mode_allowed=True)
        self.assertFalse(res.ok)
        self.assertEqual(called["n"], 0)
        self.assertIn(res.code, {"OWNER_APPROVAL_REQUIRED", "OWNER_APPROVAL_MISMATCH"})

    def test_dispatch_disabled_when_mvp_mode_off(self) -> None:
        journal = self.new_journal()
        ctl = self.controller(journal)
        self.approve(journal, mvp_order())
        broker = self._broker(journal, ctl)
        called = {"n": 0}
        res = broker.submit(mvp_order(), lambda order: called.__setitem__("n", called["n"] + 1),
                            mvp_mode_allowed=True)
        self.assertFalse(res.ok)
        self.assertEqual(res.code, "MVP_MODE_DISABLED")
        self.assertEqual(called["n"], 0)

    def test_kill_switch_rejects_dispatch_quickly(self) -> None:
        journal, ctl = self.prep()
        self.approve(journal, mvp_order())
        broker = self._broker(journal, ctl)
        ctl.kill_switch("OWNER_KILL_SWITCH_DRILL")
        called = {"n": 0}
        t0 = time.perf_counter()
        res = broker.submit(mvp_order(), lambda order: called.__setitem__("n", called["n"] + 1),
                            mvp_mode_allowed=True)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        self.assertFalse(res.ok)
        self.assertEqual(res.code, "MVP_KILL_SWITCH_LATCHED")
        self.assertEqual(called["n"], 0)
        self.assertLess(elapsed_ms, 1000.0)

    def test_mvp_dispatch_with_owner_approval_dispatches_once_and_evidence_valid(self) -> None:
        journal, ctl = self.prep()
        order = mvp_order()
        self.approve(journal, order)
        broker = self._broker(journal, ctl)
        called: list[dict] = []

        def dispatcher(o: dict) -> dict:
            called.append(dict(o))
            return {"ok": True, "dispatch_id": "disp_mvp_001"}

        res = broker.submit(order, dispatcher, mvp_mode_allowed=True)
        self.assertEqual(res.status, STATUS_DISPATCHED)
        self.assertTrue(res.ok)
        self.assertEqual(len(called), 1)
        self.assertTrue(res.mvp)
        self.assertTrue(res.mvp_mode_used)
        self.assertTrue(res.real_dispatch_evidence)
        self.assertEqual(res.seat_type, SEAT_REAL_MVP)
        self.assertIs(res.activation_gate_used, False)
        self.assertEqual(res.board_card_id, BOARD_CARD)
        self.assertTrue(res.owner_approved)
        self.assertEqual(res.owner_approval_id, APPROVAL_ID)
        verdict = validate_dispatch_evidence(res, strict_digest=True, require_real=True)
        self.assertTrue(verdict["ok"], verdict)
        require_real_dispatch_evidence(res)
        self.assertEqual(res.evidence_digest, compute_evidence_digest(res))

        dispatched = journal.events(event_type="DISPATCH_DISPATCHED")
        self.assertEqual(len(dispatched), 1)
        dp = json.loads(dispatched[0]["payload_json"])
        self.assertTrue(dp.get("mvp"))
        self.assertEqual(dp.get("board_card_id"), BOARD_CARD)
        self.assertTrue(dp.get("owner_approved"))
        self.assertEqual(dp.get("activation_gate_used"), False)
        pending = journal.events(event_type="DECISION_PENDING")
        pp = json.loads(pending[0]["payload_json"])
        self.assertTrue(pp.get("mvp"))
        self.assertTrue(pp.get("owner_approved"))
        self.assertEqual(pp.get("owner_approval_id"), APPROVAL_ID)

        # Same identity never re-dispatches.
        res2 = broker.submit(order, dispatcher, mvp_mode_allowed=True)
        self.assertFalse(res2.ok)
        self.assertEqual(res2.code, "ALREADY_CONSUMED")
        self.assertEqual(len(called), 1)

    def test_expired_and_mismatched_approval_rejected(self) -> None:
        journal, ctl = self.prep()
        old_iso = _iso(datetime.now(timezone.utc) - timedelta(hours=2))
        order = mvp_order(approved_at=old_iso)
        self.approve(journal, order)
        broker = self._broker(journal, ctl)
        called = {"n": 0}
        res = broker.submit(order, lambda o: called.__setitem__("n", called["n"] + 1),
                            mvp_mode_allowed=True)
        self.assertEqual(res.code, "OWNER_APPROVAL_EXPIRED")
        self.assertEqual(called["n"], 0)

        journal2 = Journal(self.root / "journal2.sqlite")
        self._journals.append(journal2)
        ctl2 = self.controller(journal2)
        ctl2.enable(owner_directive_ref="OWNER-DIRECTIVE-2026-12-29T20:05-MVP")
        order2 = mvp_order()
        record_owner_approval(
            journal2,
            work_order_id=order2["work_order_id"], spec_hash=order2["spec_hash"],
            board_card_id=order2["board_card_id"],
            owner_approval_id=order2["owner_approval_id"],
            owner_approved_at=order2["owner_approved_at"],
            owner_directive_ref="OWNER-DIRECTIVE-2026-12-29T20:05-MVP",
            source="owner_directive",
        )
        order_bad = dict(order2)
        order_bad["spec_hash"] = "sha256:" + "c" * 64
        res2 = self._broker(journal2, ctl2).submit(
            order_bad, lambda o: called.__setitem__("n", called["n"] + 1),
            mvp_mode_allowed=True,
        )
        self.assertIn(res2.code, {"OWNER_APPROVAL_MISMATCH", "OWNER_APPROVAL_REQUIRED"})
        self.assertEqual(called["n"], 0)

    def test_one_at_a_time_and_second_dispatch_after_reply_reconciled(self) -> None:
        journal, ctl = self.prep()
        broker = self._broker(journal, ctl)
        order1 = mvp_order("WO-MVP-2026-12-29-001")
        self.approve(journal, order1)
        called: list[str] = []
        res1 = broker.submit(order1, lambda o: (called.append(str(o["work_order_id"])),
                                                {"ok": True, "dispatch_id": "disp_mvp_001"})[1],
                             mvp_mode_allowed=True)
        self.assertTrue(res1.ok)
        self.assertEqual(open_mvp_work_orders(journal), [order1["work_order_id"]])

        order2 = mvp_order("WO-MVP-2026-12-29-002", board_card_id="CARD-MVP-002",
                           approval_id="OWNER-APPROVAL-2026-12-29-MVP-002")
        self.approve(journal, order2)
        res2 = broker.submit(order2, lambda o: (called.append(str(o["work_order_id"])),
                                                {"ok": True, "dispatch_id": "disp_mvp_002"})[1],
                             mvp_mode_allowed=True)
        self.assertFalse(res2.ok)
        self.assertEqual(res2.code, "MVP_ONE_AT_A_TIME_ACTIVE_WORK_ORDER")
        self.assertEqual(called, [order1["work_order_id"]])

        now = _iso(datetime.now(timezone.utc))
        record_reply_received(
            journal, board_card_id=BOARD_CARD, work_order_id=order1["work_order_id"],
            dispatch_id=res1.dispatch_id, reply_envelope_id="mvpreply_" + "a" * 20,
            reply_status="COMPLETED",
            deliverable_paths=[f"{PARTITION}/deliverable.md"],
            deliverable_digest=VALID_SPEC, result_code="MVP_DELIVERABLE_WRITTEN",
            seat_started_at_utc=now, seat_completed_at_utc=now,
        )
        reconcile_mvp(
            journal, board_card_id=BOARD_CARD, work_order_id=order1["work_order_id"],
            dispatch_id=res1.dispatch_id, task_list_observed=True,
            dispatch_show_observed=True, dropped=False, recovered=False,
            requery_source="TASK_LIST_AND_DISPATCH_SHOW",
        )
        record_schedule_update(
            journal, board_card_id=BOARD_CARD,
            work_order_id=order1["work_order_id"], schedule_action="CLOSE_CARD",
        )
        self.assertEqual(open_mvp_work_orders(journal), [])
        res3 = broker.submit(order2, lambda o: (called.append(str(o["work_order_id"])),
                                                {"ok": True, "dispatch_id": "disp_mvp_002"})[1],
                             mvp_mode_allowed=True)
        self.assertTrue(res3.ok, res3)
        self.assertEqual(called, [order1["work_order_id"], order2["work_order_id"]])

    def test_approval_single_use_detected(self) -> None:
        journal, ctl = self.prep()
        order = mvp_order()
        self.approve(journal, order)
        broker = self._broker(journal, ctl)
        res = broker.submit(order, lambda o: {"ok": True, "dispatch_id": "disp_mvp_001"},
                            mvp_mode_allowed=True)
        self.assertTrue(res.ok)
        verdict = verify_owner_approval(
            journal,
            work_order_id=order["work_order_id"],
            spec_hash=order["spec_hash"],
            board_card_id=order["board_card_id"],
            owner_approval_id=order["owner_approval_id"],
            owner_approved_at=order["owner_approved_at"],
        )
        self.assertFalse(verdict["ok"])
        self.assertEqual(verdict["code"], "OWNER_APPROVAL_ALREADY_USED")

    def test_indeterminate_mvp_dispatch_holds_single_seat_until_resolved(self) -> None:
        journal, ctl = self.prep()
        broker = self._broker(journal, ctl)
        order1 = mvp_order("WO-MVP-2026-12-29-901")
        self.approve(journal, order1)

        def exploding(o: dict) -> dict:
            raise RuntimeError("simulated_ambiguous_dispatch")

        res1 = broker.submit(order1, exploding, mvp_mode_allowed=True)
        self.assertEqual(res1.status, "INDETERMINATE")
        self.assertEqual(open_mvp_work_orders(journal), [order1["work_order_id"]])
        order2 = mvp_order(
            "WO-MVP-2026-12-29-902", board_card_id="CARD-MVP-902",
            approval_id="OWNER-APPROVAL-2026-12-29-MVP-902",
        )
        self.approve(journal, order2)
        called = {"n": 0}
        res2 = broker.submit(order2, lambda o: called.__setitem__("n", called["n"] + 1) or {"ok": True},
                             mvp_mode_allowed=True)
        self.assertFalse(res2.ok)
        self.assertEqual(res2.code, "MVP_ONE_AT_A_TIME_ACTIVE_WORK_ORDER")
        self.assertEqual(called["n"], 0)
        # Explicit L1/read-only resolution that nothing was dispatched releases the hold.
        journal.append_event(
            "DISPATCH_RECONCILED",
            {
                "mvp": True, "board_card_id": order1["board_card_id"],
                "work_order_id": order1["work_order_id"],
                "resolution": "REFUSED_BEFORE_START_CONFIRMED",
                "not_dispatched_confirmed": True, "release_seat": True,
                "claim_ceiling": "TEST_ENV_ONLY",
            },
            state="NOT_DISPATCHED_CONFIRMED",
            work_order_id=order1["work_order_id"],
        )
        self.assertEqual(open_mvp_work_orders(journal), [])
        res3 = broker.submit(order2, lambda o: called.__setitem__("n", called["n"] + 1) or {"ok": True, "dispatch_id": "disp_902"},
                             mvp_mode_allowed=True)
        self.assertTrue(res3.ok, res3)
        self.assertEqual(called["n"], 1)

    def test_path_traversal_ids_rejected_by_mvp_records(self) -> None:
        journal, _ctl = self.prep()
        with self.assertRaises(MvpValidationError):
            record_board_card_created(
                journal, board_card_id=BOARD_CARD, work_order_id="../../../escaped",
                category=CATEGORY, spec_hash=VALID_SPEC,
                title_digest=sha256_prefixed("title"),
            )
        with self.assertRaises(MvpValidationError):
            record_owner_approval(
                journal, work_order_id=WORK_ORDER, spec_hash=VALID_SPEC,
                board_card_id="../CARD-X", owner_approval_id=APPROVAL_ID,
                owner_approved_at="2026-12-29T20:05:00+08:00",
                owner_directive_ref="OWNER-DIRECTIVE-2026-12-29T20:05-MVP",
                source="owner_directive",
            )


class MvpFullJournalFlowTests(MvpTestBase):
    def test_board_reply_reconcile_schedule_and_ux_fields_are_journaled(self) -> None:
        journal, ctl = self.prep()
        order = mvp_order()
        record_board_card_created(
            journal, board_card_id=BOARD_CARD, work_order_id=order["work_order_id"],
            category=CATEGORY, spec_hash=VALID_SPEC,
            title_digest=sha256_prefixed("MVP work order title"),
        )
        self.approve(journal, order)
        record_board_update(
            journal, board_card_id=BOARD_CARD, work_order_id=order["work_order_id"],
            card_status="IN_PROGRESS", reason_code="DISPATCH_ACCEPTED",
        )
        broker = DispatchBroker(journal, mvp_controller=ctl)
        res = broker.submit(order, lambda o: {"ok": True, "dispatch_id": "disp_mvp_full_001"},
                            mvp_mode_allowed=True)
        self.assertTrue(res.ok)
        record_seat_started(
            journal, board_card_id=BOARD_CARD, work_order_id=order["work_order_id"],
            dispatch_id=res.dispatch_id, seat_id=SEAT, orca_task_id="task_mvp_001",
            orca_dispatch_id="ctx_mvp_001", seat_workdir="segment2/mvp/work",
        )
        started = _iso(datetime.now(timezone.utc))
        completed = _iso(datetime.now(timezone.utc) + timedelta(seconds=2))
        record_reply_received(
            journal, board_card_id=BOARD_CARD, work_order_id=order["work_order_id"],
            dispatch_id=res.dispatch_id, reply_envelope_id="mvpreply_" + "b" * 20,
            reply_status="COMPLETED",
            deliverable_paths=[f"{PARTITION}/deliverable.md"],
            deliverable_digest=VALID_SPEC, result_code="MVP_DELIVERABLE_WRITTEN",
            seat_started_at_utc=started, seat_completed_at_utc=completed,
        )
        reconcile_mvp(
            journal, board_card_id=BOARD_CARD, work_order_id=order["work_order_id"],
            dispatch_id=res.dispatch_id, task_list_observed=True,
            dispatch_show_observed=True, dropped=True, recovered=True,
            requery_source="TASK_LIST_AND_DISPATCH_SHOW",
        )
        record_schedule_update(
            journal, board_card_id=BOARD_CARD, work_order_id=order["work_order_id"],
            schedule_action="CLOSE_CARD",
        )
        ux = compute_and_record_ux_metrics(
            journal, board_card_id=BOARD_CARD, work_order_id=order["work_order_id"],
        )
        metrics = ux["metrics"]
        for key in (
            "owner_approval_wait_seconds", "dispatch_to_start_latency_seconds",
            "reply_latency_seconds", "dropped_count", "redispatch_count",
        ):
            self.assertIn(key, metrics)
        self.assertIsNotNone(metrics["owner_approval_wait_seconds"])
        self.assertIsNotNone(metrics["dispatch_to_start_latency_seconds"])
        self.assertIsNotNone(metrics["reply_latency_seconds"])
        self.assertEqual(metrics["dropped_count"], 1)
        self.assertEqual(metrics["redispatch_count"], 0)

        summary = mvp_journal_summary(journal)
        self.assertGreaterEqual(summary["mvp_event_count"], 10)
        self.assertEqual(summary["open_mvp_work_orders"], [])
        card = board_projection(journal)["cards"][BOARD_CARD]
        self.assertTrue(card["owner_approved"])
        self.assertEqual(card["reply_status"], "COMPLETED")
        self.assertEqual(card["schedule_action"], "CLOSE_CARD")
        self.assertEqual(card["card_status"], "DONE")
        self.assertTrue(card["reconciled"])

        mode_events = {"MVP_MODE_ENABLED", "MVP_MODE_DISABLED", "KILL_SWITCH_ACTIVATED"}
        mvp_rows = [
            e for e in journal.events()
            if json.loads(e["payload_json"]).get("mvp") is True
            and e["event_type"] not in mode_events
        ]
        self.assertGreaterEqual(len(mvp_rows), 10)
        for row in mvp_rows:
            payload = json.loads(row["payload_json"])
            self.assertTrue(payload.get("mvp"))
            self.assertTrue(payload.get("board_card_id"))
        self.assertTrue(journal.replay()["chain_ok"])

    def test_reply_schema_rejects_freeform_or_escaping_deliverables(self) -> None:
        journal, _ctl = self.prep()
        now = _iso(datetime.now(timezone.utc))
        with self.assertRaises(MvpValidationError) as ctx:
            record_reply_received(
                journal, board_card_id=BOARD_CARD, work_order_id=WORK_ORDER,
                dispatch_id="disp_x", reply_envelope_id="mvpreply_" + "c" * 20,
                reply_status="DONE_MAYBE", deliverable_paths=[f"{PARTITION}/x.md"],
                deliverable_digest=VALID_SPEC, result_code="X",
                seat_started_at_utc=now, seat_completed_at_utc=now,
            )
        self.assertEqual(ctx.exception.code, "REPLY_STATUS_INVALID")
        with self.assertRaises(MvpValidationError) as ctx2:
            record_reply_received(
                journal, board_card_id=BOARD_CARD, work_order_id=WORK_ORDER,
                dispatch_id="disp_x", reply_envelope_id="mvpreply_" + "c" * 20,
                reply_status="COMPLETED", deliverable_paths=["segment2/other/x.md"],
                deliverable_digest=VALID_SPEC, result_code="X",
                seat_started_at_utc=now, seat_completed_at_utc=now,
            )
        self.assertEqual(ctx2.exception.code, "DELIVERABLE_PATH_OUTSIDE_MVP_PARTITION")
        with self.assertRaises(MvpValidationError) as ctx3:
            reconcile_mvp(
                journal, board_card_id=BOARD_CARD, work_order_id=WORK_ORDER,
                dispatch_id="disp_x", task_list_observed=False,
                dispatch_show_observed=False, dropped=True, recovered=False,
                requery_source="TASK_LIST",
            )
        self.assertEqual(ctx3.exception.code, "DROPPED_NOT_RECOVERED")


if __name__ == "__main__":
    unittest.main()
