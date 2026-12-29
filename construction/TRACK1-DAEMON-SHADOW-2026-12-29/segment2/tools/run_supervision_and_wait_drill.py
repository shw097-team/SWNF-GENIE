from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from courier2.journal import Journal  # noqa: E402
from courier2.service import run_startup_selfcheck  # noqa: E402
from courier2.supervision import (  # noqa: E402
    SupervisorStartup,
    archive_journal_segment,
    build_winsw_xml,
    evaluate_l1_heartbeat,
    probe_scm_shape,
    service_shape_selftest,
    validate_winsw_xml,
    verify_journal_archive,
)
from courier2.util import atomic_write_json, read_json, utc_now  # noqa: E402
from courier2.wait_events import run_prebuilt_drill  # noqa: E402


class ScriptedObserver:
    read_only_commands = ["task-list", "worker-list", "inbox"]

    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = 0

    def read_events(self, timeout_seconds=0):
        idx = min(self.calls, len(self.responses) - 1)
        self.calls += 1
        return self.responses[idx]


def task(tid: str, state: str) -> dict:
    return {
        "task_id": tid, "id": tid, "state": state, "status": state,
        "work_order_id": f"WO-{tid}", "dispatch_id": f"ctx-{tid}",
    }


def wait_events_drill() -> dict:
    with tempfile.TemporaryDirectory() as td:
        j = Journal(Path(td) / "journal.sqlite")
        try:
            first = [task("T-1", "RUNNING"), task("T-2", "QUEUED")]
            second = first + [task("T-3", "RUNNING")]
            obs = ScriptedObserver([
                {"tasks": first, "workers": [], "messages": [], "digests": []},
                {"tasks": second, "workers": [], "messages": [], "digests": []},
            ])
            drill = run_prebuilt_drill(obs, j)
            replay = j.replay()
            return {
                **drill,
                "observer_mode": "SCRIPTED_PREBUILT_DRILL",
                "truthful_scope_note": "Channel/dedupe/cursor read-only drill only; segment3 takeover is not effective and manual paste remains active.",
                "journal_chain_ok": replay.get("chain_ok"),
                "journal_counts": replay.get("counts"),
            }
        finally:
            j.close()


def supervision_drill() -> dict:
    cfg = read_json(ROOT / "config" / "supervision.json")
    shape = service_shape_selftest(cfg)
    xml_path = ROOT / "deliverables" / "winsw" / "AES-Track1-CourierDaemon-S2.xml"
    xml_text = xml_path.read_text(encoding="utf-8") if xml_path.exists() else ""
    xml_validation = validate_winsw_xml(xml_text, cfg) if xml_text else {"ok": False}
    same_xml = bool(xml_text and xml_text.strip() == build_winsw_xml(cfg).strip())
    scm = probe_scm_shape(cfg["service"]["id"])
    # Orca live selfcheck (real, read-only; prints current guide hash).
    from courier2.orca import OrcaClient
    sc = run_startup_selfcheck(ROOT, OrcaClient())

    with tempfile.TemporaryDirectory() as td:
        td_p = Path(td)
        db = td_p / "journal.sqlite"
        # Put a pending decision in place to prove startup marks it indeterminate.
        setup = Journal(db, writer=True, writer_lock_path=td_p / "setup.lock")
        setup.begin_decision(
            "pending:startup-replay", "DISPATCH",
            spec_hash="a" * 64, work_order_id="WO-STARTUP-PENDING",
            idempotency_key="idem_" + "1" * 32,
            payload={"work_order_id": "WO-STARTUP-PENDING"},
        )
        setup.close()

        lock_path = td_p / "daemon.lock"
        order_acceptance_before = SupervisorStartup(
            journal_factory=lambda: (_ for _ in ()).throw(RuntimeError("must not open")),
            lock_path=td_p / "unused.lock",
            reconcile_fn=lambda _j: {"ok": True, "accepted": True},
        ).submit_order({"work_order_id": "WO-PRE-STARTUP"})

        sup = SupervisorStartup(
            journal_factory=lambda: Journal(
                db, writer=True, writer_lock_path=td_p / "journal-writer.lock"
            ),
            lock_path=lock_path,
            reconcile_fn=lambda _j: {"ok": True, "accepted": True},
            selfcheck_fn=lambda _j: {"ok": True, "reason": "DRILL_SELFCHECK"},
        )
        started = sup.startup()
        # Second instance while first holds singleton lock must fail closed.
        second = SupervisorStartup(
            journal_factory=lambda: Journal(
                db, writer=True, writer_lock_path=td_p / "journal-writer.lock"
            ),
            lock_path=lock_path,
            reconcile_fn=lambda _j: {"ok": True, "accepted": True},
            selfcheck_fn=lambda _j: {"ok": True},
        ).startup()
        accepted_after = sup.submit_order({"work_order_id": "WO-POST-STARTUP"})
        replay = sup.journal.replay()
        archive_result = archive_journal_segment(
            sup.journal, td_p / "archives", "startup-drill-archive"
        )
        archive_verify = verify_journal_archive(
            td_p / "archives" / "startup-drill-archive.json",
            td_p / "archives" / "startup-drill-archive.jsonl",
        )
        seq_before_close = sup.journal.replay()["seq_count"]
        sup.shutdown()
        archive_no_delete = archive_result.get("delete_performed") is False and archive_result.get("update_performed") is False

    # L1 heartbeat fresh/stale alerting.
    with tempfile.TemporaryDirectory() as td:
        hb_path = Path(td) / "heartbeat.json"
        now = datetime.now(timezone.utc)
        atomic_write_json(hb_path, {
            "schema": "TRACK1-S2-HEARTBEAT/1",
            "ts_utc": now.isoformat().replace("+00:00", "Z"),
            "pid": 99999, "state": "RUNNING", "sequence": 1,
        })
        notified = []
        fresh = evaluate_l1_heartbeat(
            hb_path, now + timedelta(seconds=10), 180,
            lambda payload: notified.append(payload),
        )
        stale = evaluate_l1_heartbeat(
            hb_path, now + timedelta(seconds=500), 180,
            lambda payload: notified.append(payload),
        )
        atomic_write_json(hb_path, {"broken": True})
        malformed = evaluate_l1_heartbeat(
            hb_path, now, 180, lambda payload: notified.append(payload)
        )

    shape_ok = bool(
        shape.get("ok") and xml_validation.get("ok") and same_xml
        and not shape.get("registered_claim", False)
    )
    startup_ok = bool(
        order_acceptance_before.get("ok") is False
        and started.get("ok") is True
        and started.get("accept_orders") is True
        and started.get("steps") == [
            "acquire_single_instance_lock",
            "open_journal_writer",
            "mark_interrupted_indeterminate_to_L1_queue",
            "replay_and_reconcile_before_accepting_orders",
            "orca_selfcheck_pin_and_guide",
            "accept_orders",
        ]
        and started.get("marked_indeterminate_count") == 1
        and second.get("accepted") is False
        and second.get("reason") == "SINGLETON_LOCK_HELD"
        and accepted_after.get("accepted") is True
        and replay.get("chain_ok") is True
    )
    archive_ok = bool(
        archive_result.get("ok") and archive_verify.get("ok")
        and archive_no_delete and seq_before_close >= 3
    )
    heartbeat_ok = bool(
        fresh.get("alert_required") is False
        and stale.get("alert_required") is True
        and stale.get("state") == "DAEMON_CRASHED_OR_HOST_ASLEEP"
        and malformed.get("alert_required") is True
        and len(notified) >= 2
    )
    return {
        "schema": "TRACK1-S2-SUPERVISION-DRILL/1",
        "generated_at_utc": utc_now(),
        "claim_ceiling": "TEST_ENV_ONLY",
        "host_authenticity_verified": False,
        "ok": bool(shape_ok and startup_ok and archive_ok and heartbeat_ok and sc.get("ok")),
        "service_shape": {
            "ok": shape_ok,
            "wrapper_choice": cfg["service_wrapper_choice"],
            "nssm_forbidden": cfg["nssm_forbidden"],
            "recovery_delays_ms": [5000, 15000, 30000],
            "reset_failure_seconds": 86400,
            "xml_path": str(xml_path),
            "xml_ok": xml_validation.get("ok"),
            "xml_matches_builder": same_xml,
            "shape_selftest": shape,
            "scm_probe": scm,
            "scm_registration_performed": False,
            "scm_registration_owner_action_required": True,
            "note": "WinSW XML/recovery shape verified. Real SCM service registration requires an elevated administrator step and is listed as an external-write Owner action; not falsely claimed registered.",
        },
        "singleton_and_startup": {
            "ok": startup_ok,
            "order_rejected_before_startup": order_acceptance_before,
            "startup": started,
            "second_instance": second,
            "order_accepted_after_startup": accepted_after,
            "marked_indeterminate_count": started.get("marked_indeterminate_count"),
            "journal_chain_ok": replay.get("chain_ok"),
        },
        "heartbeat_l1_alerting": {
            "ok": heartbeat_ok,
            "fresh": fresh,
            "stale": stale,
            "malformed": malformed,
            "notify_count": len(notified),
        },
        "journal_archive_only": {
            "ok": archive_ok,
            "archive_result": archive_result,
            "archive_verify": archive_verify,
            "delete_performed": archive_result.get("delete_performed"),
            "update_performed": archive_result.get("update_performed"),
            "seq_count_unchanged": (
                archive_result.get("journal_seq_count_after")
                == archive_result.get("journal_seq_count_before")
            ),
        },
        "orca_update_fail_closed_selfcheck": {
            "ok": bool(sc.get("ok")),
            "observed_version": sc.get("observed_version"),
            "pinned_version": sc.get("pinned_version"),
            "guide_sha256": sc.get("guide_sha256_observed"),
            "refusal_code": sc.get("refusal_code"),
            "never_guess_flags": sc.get("never_guess_flags"),
            "flags_summary": sc.get("flags_summary"),
            "mutation_commands_executed": sc.get("mutation_commands_executed"),
        },
    }


def main() -> int:
    hermes_proc = subprocess.run(
        [sys.executable, "-B", str(ROOT / "tools" / "hermes_cold_start_drill.py")],
        cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8",
        errors="replace", timeout=60,
    )
    hermes_receipt = read_json(ROOT / "drills" / "hermes-cold-start" / "receipt.json")
    hermes_ok = bool(
        hermes_proc.returncode == 0
        and hermes_receipt.get("ok")
        and hermes_receipt.get("production_authority") is False
        and hermes_receipt.get("migration_triggered") is False
        and hermes_receipt.get("takeover_effective") is False
        and hermes_receipt.get("claim_ceiling") == "TEST_ENV_ONLY"
    )
    atomic_write_json(ROOT / "evidence" / "09-HERMES-COLD-START-DRILL.json", {
        "schema": "TRACK1-S2-HERMES-COLD-START-DRILL/1",
        "generated_at_utc": utc_now(),
        "ok": hermes_ok,
        "claim_ceiling": "TEST_ENV_ONLY",
        "authority_scope": "NON_PRODUCTION_READ_ONLY_DRILL_ONLY",
        "receipt": hermes_receipt,
        "tool_exit_code": hermes_proc.returncode,
    })

    wait = wait_events_drill()
    atomic_write_json(ROOT / "evidence" / "07-WAIT-EVENTS-DRILL.json", wait)

    sup = supervision_drill()
    atomic_write_json(ROOT / "evidence" / "06-SUPERVISION-DRILL.json", sup)
    print(json.dumps({
        "ok": bool(hermes_ok and wait.get("ok") and sup.get("ok")),
        "hermes_cold_start_ok": hermes_ok,
        "wait_events_prebuilt_ok": wait.get("ok"),
        "wait_events_takeover_effective": wait.get("takeover_effective"),
        "supervision_ok": sup.get("ok"),
        "scm_registered": sup["service_shape"]["scm_probe"].get("registered"),
        "orca_selfcheck_ok": sup["orca_update_fail_closed_selfcheck"]["ok"],
    }, ensure_ascii=False, sort_keys=True))
    return 0 if (hermes_ok and wait.get("ok") and sup.get("ok")) else 2


if __name__ == "__main__":
    raise SystemExit(main())
