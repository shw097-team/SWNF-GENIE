from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from courier2 import supervision as sup  # noqa: E402
from courier2.journal import Journal  # noqa: E402
from courier2.util import sha256_prefixed, utc_now  # noqa: E402


def load_supervision_config() -> dict:
    return json.loads((ROOT / "config" / "supervision.json").read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# WinSW XML / recovery / startup sequence / SCM probe
# ---------------------------------------------------------------------------

def test_winsw_xml_build_validate_and_recovery():
    cfg = load_supervision_config()
    xml_text = sup.build_winsw_xml(cfg)
    result = sup.validate_winsw_xml(xml_text, cfg)
    assert result["ok"] is True
    assert result["errors"] == []
    assert bool(result) is True

    # Structural tags required by the ticket.
    assert "<id>AES-Track1-CourierDaemon-S2</id>" in xml_text
    assert "<startmode>Automatic</startmode>" in xml_text
    assert "<stoptimeout>20sec</stoptimeout>" in xml_text
    assert xml_text.count('<onfailure action="restart"') == 3
    assert 'delay="5sec"' in xml_text
    assert 'delay="15sec"' in xml_text
    assert 'delay="30sec"' in xml_text
    assert "<resetfailure>86400sec</resetfailure>" in xml_text
    assert '<log mode="roll-by-size">' in xml_text
    assert 'name="COURIER2_SINGLETON_LOCK" value="state/courier2.lock"' in xml_text
    assert "nssm" not in xml_text.lower()

    shape = sup.service_shape_selftest(cfg)
    assert shape["ok"] is True
    assert shape["wrapper"] == "WINSW"
    assert shape["nssm_used"] is False
    assert shape["registered_claim"] is False

    # Removing any recovery action must fail validation.
    mutated_xml = xml_text.replace('  <onfailure action="restart" delay="15sec"/>\n', "")
    bad = sup.validate_winsw_xml(mutated_xml, cfg)
    assert not bad["ok"]
    assert any("recovery_actions_match_all" in e for e in bad["errors"])

    # Any NSSM mention fails.
    nssm_xml = xml_text.replace("</service>", "  <!-- NSSM would be wrong -->\n</service>")
    bad_nssm = sup.validate_winsw_xml(nssm_xml, cfg)
    assert not bad_nssm["ok"]
    assert any("no_nssm_in_xml" in e for e in bad_nssm["errors"])

    # Config recovery drift fails recovery + selftest.
    cfg_missing_action = json.loads(json.dumps(cfg))
    cfg_missing_action["service"]["recovery_actions"] = cfg["service"]["recovery_actions"][:2]
    rec = sup.validate_recovery_config(cfg_missing_action)
    assert not rec["ok"]
    assert any("restart_delays_5_15_30_seconds" in e for e in rec["errors"])
    assert sup.service_shape_selftest(cfg_missing_action)["ok"] is False

    cfg_bad_reset = json.loads(json.dumps(cfg))
    cfg_bad_reset["service"]["reset_failure_time_seconds"] = 1
    assert sup.validate_recovery_config(cfg_bad_reset)["ok"] is False

    cfg_no_noncrash = json.loads(json.dumps(cfg))
    cfg_no_noncrash["service"]["recovery_action_on_non_crash_failure"] = False
    assert sup.validate_recovery_config(cfg_no_noncrash)["ok"] is False

    # Startup sequence ordering drift fails shape selftest.
    cfg_bad_seq = json.loads(json.dumps(cfg))
    cfg_bad_seq["singleton"]["startup_sequence"] = list(
        reversed(cfg["singleton"]["startup_sequence"])
    )
    assert sup.validate_startup_sequence(cfg_bad_seq)["ok"] is False
    assert sup.service_shape_selftest(cfg_bad_seq)["ok"] is False


def test_winsw_deliverable_matches_builder_and_validates():
    cfg = load_supervision_config()
    deliverable = ROOT / "deliverables" / "winsw" / "AES-Track1-CourierDaemon-S2.xml"
    assert deliverable.exists()
    text = deliverable.read_text(encoding="utf-8")
    assert text == sup.build_winsw_xml(cfg)
    assert sup.validate_winsw_xml(text, cfg)["ok"] is True
    assert "nssm" not in text.lower()


def test_scm_probe_reports_structured_shape_without_faking_registration(monkeypatch):
    # Registered shape is recognized only when sc.exe returns success markers.
    def fake_registered(*args, **kwargs):
        return SimpleNamespace(
            returncode=0,
            stdout="SERVICE_NAME: AES-Track1-CourierDaemon-S2\n        STATE              : 4  RUNNING\n",
            stderr="",
        )

    monkeypatch.setattr(sup.subprocess, "run", fake_registered)
    ok = sup.probe_scm_shape("AES-Track1-CourierDaemon-S2")
    assert ok["registered"] is True
    assert ok["reason"] == "REGISTERED"
    assert ok["owner_action_required"] is False
    assert ok["state"] == "RUNNING"
    assert ok["mutation_performed"] is False

    # Access denied / not registered -> structured owner action required.
    def fake_denied(*args, **kwargs):
        return SimpleNamespace(returncode=5, stdout="", stderr="[SC] OpenService FAILED 5:\nAccess is denied.\n")

    monkeypatch.setattr(sup.subprocess, "run", fake_denied)
    denied = sup.probe_scm_shape("AES-Track1-CourierDaemon-S2")
    assert denied["registered"] is False
    assert denied["reason"] == "ACCESS_DENIED_OR_NOT_REGISTERED"
    assert denied["owner_action_required"] is True
    assert denied["mutation_performed"] is False

    # Missing sc tool also fails closed without claiming registration.
    missing = sup.probe_scm_shape(
        "AES-Track1-CourierDaemon-S2", sc_exe=str(ROOT / "no-such-sc.exe")
    )
    assert missing["registered"] is False
    assert missing["reason"] == "ACCESS_DENIED_OR_NOT_REGISTERED"
    assert missing["owner_action_required"] is True


# ---------------------------------------------------------------------------
# SupervisorStartup: singleton lock + replay reconciliation before accept
# ---------------------------------------------------------------------------

def test_supervisor_startup_order_gate_and_replay(tmp_path):
    db = tmp_path / "journal.sqlite"
    lock_path = tmp_path / "courier2.lock"

    j = Journal(db)
    try:
        pending = j.begin_decision("act_pending_1", "ARCHIVE_PENDING_TEST")
    finally:
        j.close()
    assert pending["event_type"] == "DECISION_PENDING"

    observed: dict[str, object] = {}
    holder: dict[str, sup.SupervisorStartup] = {}

    def reconcile(journal):
        inst = holder["inst"]
        observed["accept_orders_during_reconcile"] = inst.accept_orders
        observed["submit_during_reconcile"] = inst.submit_order({"work_order_id": "WO-1"})
        observed["accept_during_reconcile"] = inst.accept_order({"work_order_id": "WO-1"})
        observed["journal_is_open"] = journal is inst.journal
        observed["chain_ok_during_reconcile"] = journal.replay()["chain_ok"]
        return {"accepted": True, "ok": True, "replayed": 1}

    def selfcheck(journal):
        snap = journal.replay()
        return {"ok": snap["chain_ok"] and not snap["inflight"], "seq_count": snap["seq_count"]}

    instance = sup.SupervisorStartup(
        lambda: Journal(db), lock_path, reconcile, selfcheck
    )
    holder["inst"] = instance
    receipt = instance.startup()

    assert receipt["ok"] is True
    assert receipt["accepted"] is True
    assert receipt["accept_orders"] is True
    assert receipt["singleton_lock_held"] is True
    assert receipt["steps"] == sup.EXPECTED_STARTUP_SEQUENCE
    assert receipt["marked_indeterminate_count"] == 1
    assert observed["accept_orders_during_reconcile"] is False
    assert observed["submit_during_reconcile"]["accepted"] is False
    assert observed["submit_during_reconcile"]["reason"] == "STARTUP_RECONCILE_NOT_COMPLETE"
    assert observed["accept_during_reconcile"]["accepted"] is False
    assert observed["journal_is_open"] is True
    assert observed["chain_ok_during_reconcile"] is True

    # Orders only accepted after the full sequence.
    after = instance.submit_order({"work_order_id": "WO-2"})
    assert after["accepted"] is True
    assert after["ok"] is True
    assert instance.accept_order()["accepted"] is True

    journal = instance.journal
    event_types = [e["event_type"] for e in journal.events()]
    assert "INDETERMINATE_MARKED" in event_types
    assert "SUPERVISION_STARTUP" in event_types
    snap = journal.replay()
    assert snap["chain_ok"] is True
    assert snap["inflight"] == []
    startup_event = journal.events(event_type="SUPERVISION_STARTUP")[-1]
    assert startup_event["payload_json"].find("accept_orders") >= 0
    assert receipt["journal_event_id"] == startup_event["event_id"]

    shutdown = instance.shutdown()
    assert shutdown["ok"] is True
    assert instance.accept_orders is False
    assert instance.submit_order()["accepted"] is False


def test_supervisor_startup_fail_closed_releases_lock(tmp_path):
    db = tmp_path / "journal.sqlite"
    lock_path = tmp_path / "courier2.lock"

    bad_reconcile = sup.SupervisorStartup(
        lambda: Journal(db),
        lock_path,
        lambda: {"accepted": False, "ok": False},
        lambda: {"ok": True},
    )
    receipt = bad_reconcile.startup()
    assert receipt["ok"] is False
    assert receipt["accepted"] is False
    assert receipt["accept_orders"] is False
    assert receipt["reason"] == "RECONCILE_NOT_ACCEPTED"
    assert bad_reconcile.submit_order({"x": 1})["accepted"] is False

    # Reconcile raising also fails closed.
    raising = sup.SupervisorStartup(
        lambda: Journal(db),
        lock_path,
        lambda: (_ for _ in ()).throw(RuntimeError("boom")),
        lambda: {"ok": True},
    )
    r2 = raising.startup()
    assert r2["accepted"] is False
    assert r2["reason"] == "RECONCILE_EXCEPTION"

    # Selfcheck failure fails closed.
    bad_self = sup.SupervisorStartup(
        lambda: Journal(db),
        lock_path,
        lambda: {"accepted": True, "ok": True},
        lambda: {"ok": False, "reason": "ORCA_DRIFT"},
    )
    r3 = bad_self.startup()
    assert r3["accepted"] is False
    assert r3["reason"] == "SELFCHECK_FAILED"
    assert r3["accept_orders"] is False

    # Lock was released after each failure: a good instance can now start.
    good = sup.SupervisorStartup(
        lambda: Journal(db),
        lock_path,
        lambda: {"accepted": True, "ok": True},
        lambda: {"ok": True},
    )
    r4 = good.startup()
    assert r4["ok"] is True and r4["accepted"] is True
    good.shutdown()


def test_supervisor_second_instance_rejected_and_cross_process_lock(tmp_path):
    db = tmp_path / "journal.sqlite"
    lock_path = tmp_path / "courier2.lock"
    first = sup.SupervisorStartup(
        lambda: Journal(db),
        lock_path,
        lambda: {"accepted": True, "ok": True},
        lambda: {"ok": True},
    )
    assert first.startup()["accepted"] is True

    opened = {"count": 0}

    def forbidden_factory():
        opened["count"] += 1
        raise AssertionError("second instance must not open the journal")

    second = sup.SupervisorStartup(
        forbidden_factory,
        lock_path,
        lambda: {"accepted": True, "ok": True},
        lambda: {"ok": True},
    )
    r2 = second.startup()
    assert r2["ok"] is False
    assert r2["accepted"] is False
    assert r2["reason"] == "SINGLETON_LOCK_HELD"
    assert r2["steps"] == []
    assert opened["count"] == 0
    assert second.submit_order()["accepted"] is False

    # Cross-process contention: another process trying the same lock is rejected.
    child_code = (
        "import sys\n"
        "from courier2.journal import WriterLock\n"
        "lock = WriterLock(sys.argv[1])\n"
        "try:\n"
        "    lock.acquire()\n"
        "    print('ACQUIRED')\n"
        "    lock.release()\n"
        "except Exception as exc:\n"
        "    print('REJECTED:' + type(exc).__name__)\n"
    )
    env = dict(os.environ)
    env["PYTHONPATH"] = str(SRC)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    proc = subprocess.run(
        [sys.executable, "-B", "-c", child_code, str(lock_path)],
        capture_output=True,
        text=True,
        timeout=30,
        env=env,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert "REJECTED:JournalWriterLockedError" in proc.stdout, proc.stdout + proc.stderr

    first.shutdown()

    # After release a new instance can start and accept orders.
    third = sup.SupervisorStartup(
        lambda: Journal(db),
        lock_path,
        lambda: {"accepted": True, "ok": True},
        lambda: {"ok": True},
    )
    r3 = third.startup()
    assert r3["ok"] is True and r3["accepted"] is True
    third.shutdown()


# ---------------------------------------------------------------------------
# L1-side heartbeat alert
# ---------------------------------------------------------------------------

def _write_heartbeat(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data), encoding="utf-8")


def _heartbeat(ts: datetime, **extra) -> dict:
    data = {
        "schema": "TRACK1-DAEMON-HEARTBEAT/1",
        "pid": 4242,
        "state": "RUNNING",
        "sequence": 7,
        "ts_utc": ts.isoformat().replace("+00:00", "Z"),
    }
    data.update(extra)
    return data


def test_l1_heartbeat_fresh_no_alert(tmp_path):
    now = datetime(2026, 12, 29, 12, 0, 0, tzinfo=timezone.utc)
    hb = tmp_path / "heartbeat.json"
    _write_heartbeat(hb, _heartbeat(now - timedelta(seconds=10)))
    notifications = []
    result = sup.evaluate_l1_heartbeat(hb, now, 180, notifications.append)
    assert result["ok"] is True
    assert result["alert_required"] is False
    assert result["state"] == "HEARTBEAT_FRESH"
    assert result["age_seconds"] == pytest.approx(10.0)
    assert result["detected_by"] == "L1_SIDE"
    assert result["daemon_self_report_trusted"] is False
    assert notifications == []


def test_l1_heartbeat_stale_alerts_even_with_self_report_and_loopback(tmp_path):
    now = datetime(2026, 12, 29, 12, 0, 0, tzinfo=timezone.utc)
    hb = tmp_path / "heartbeat.json"
    _write_heartbeat(
        hb,
        _heartbeat(
            now - timedelta(seconds=181),
            alive=True,
            loopback_ok=True,
            channel_connected=True,
            daemon_self_certified=True,
        ),
    )
    notifications = []
    result = sup.evaluate_l1_heartbeat(hb, now, 180, notifications.append)
    assert result["ok"] is False
    assert result["alert_required"] is True
    assert result["state"] == "DAEMON_CRASHED_OR_HOST_ASLEEP"
    assert result["reason"] == "HEARTBEAT_STALE"
    assert result["observed_daemon_state"] == "RUNNING"
    assert result["notified"] is True
    assert len(notifications) == 1
    payload = notifications[0]
    assert payload["detected_by"] == "L1_SIDE"
    assert payload["daemon_self_report_trusted"] is False
    assert payload["loopback_trusted"] is False
    assert payload["state"] == "DAEMON_CRASHED_OR_HOST_ASLEEP"


def test_l1_heartbeat_missing_bad_json_missing_fields_and_notify_failure(tmp_path):
    now = datetime(2026, 12, 29, 12, 0, 0, tzinfo=timezone.utc)
    notifications = []
    missing = tmp_path / "missing.json"
    r_missing = sup.evaluate_l1_heartbeat(missing, now, 180, notifications.append)
    assert r_missing["alert_required"] is True
    assert r_missing["reason"] == "HEARTBEAT_MISSING"
    assert r_missing["state"] == "DAEMON_CRASHED_OR_HOST_ASLEEP"
    assert len(notifications) == 1

    bad = tmp_path / "bad.json"
    bad.write_text("{not-json", encoding="utf-8")
    r_bad = sup.evaluate_l1_heartbeat(bad, now, 180, notifications.append)
    assert r_bad["alert_required"] is True
    assert r_bad["reason"] == "HEARTBEAT_MALFORMED_JSON"
    assert len(notifications) == 2

    incomplete = tmp_path / "incomplete.json"
    incomplete.write_text(json.dumps({"state": "RUNNING"}), encoding="utf-8")
    r_inc = sup.evaluate_l1_heartbeat(incomplete, now, 180, notifications.append)
    assert r_inc["alert_required"] is True
    assert r_inc["reason"] == "HEARTBEAT_MISSING_REQUIRED_FIELDS"
    assert "pid" in r_inc["detail"] and "ts_utc" in r_inc["detail"]
    assert len(notifications) == 3

    # A failing notifier never suppresses the L1 alert.
    def broken_notify(_payload):
        raise RuntimeError("notify down")

    fresh = tmp_path / "fresh.json"
    _write_heartbeat(fresh, _heartbeat(now - timedelta(seconds=190)))
    r_fail = sup.evaluate_l1_heartbeat(fresh, now, 180, broken_notify)
    assert r_fail["alert_required"] is True
    assert r_fail["state"] == "DAEMON_CRASHED_OR_HOST_ASLEEP"
    assert r_fail["notified"] is False
    assert "NOTIFY_ERROR" in r_fail["notify_error"]


# ---------------------------------------------------------------------------
# Journal archive-only retention (digest chain)
# ---------------------------------------------------------------------------

def _seed_journal(db: Path) -> Journal:
    j = Journal(db)
    j.begin_decision("act_archive_1", "ARCHIVE_TEST")
    j.record_outcome("act_archive_1", "DONE", payload={"result": "ok"})
    j.append_event("SUPERVISION_STARTUP", {"steps": ["x"]}, state="STARTUP_ACCEPTED")
    j.append_event("WAIT_EVENTS_POLL", {"new_count": 0}, state="PREBUILT_ONLY")
    return j


def test_archive_journal_segment_archive_only_digest_chain(tmp_path):
    db = tmp_path / "journal.sqlite"
    j = _seed_journal(db)
    try:
        triggers_before = j.verify_append_only_triggers()
        assert triggers_before["ok"] is True
        before = j.replay()
        rows_before = j.events()
        assert before["seq_count"] == len(rows_before) == 4

        archive_dir = tmp_path / "archives"
        res = sup.archive_journal_segment(j, archive_dir, "segment-test")

        assert res["ok"] is True
        assert res["errors"] == []
        assert res["delete_performed"] is False
        assert res["update_performed"] is False
        assert res["archive_only"] is True
        assert res["seq_count"] == 4
        assert res["seq_range"] == {"first": 1, "last": 4}
        assert res["seq_first"] == 1 and res["seq_last"] == 4
        assert res["first_hash"] == rows_before[0]["event_hash"]
        assert res["last_hash"] == rows_before[-1]["event_hash"]
        assert res["counts"] == {
            "DECISION_PENDING": 1,
            "OUTCOME": 1,
            "SUPERVISION_STARTUP": 1,
            "WAIT_EVENTS_POLL": 1,
        }
        assert res["digest"].startswith("sha256:")
        assert res["digest"] == res["archive_digest"]

        json_path = Path(res["archive_json_path"])
        jsonl_path = Path(res["archive_jsonl_path"])
        assert json_path.exists() and jsonl_path.exists()
        manifest = json.loads(json_path.read_text(encoding="utf-8"))
        assert manifest["archive_digest"] == res["digest"]
        assert manifest["seq_range"] == {"first": 1, "last": 4}
        assert manifest["counts"] == res["counts"]
        assert manifest["delete_performed"] is False
        assert manifest["update_performed"] is False

        # Archive digest can be recomputed from readback.
        verify = sup.verify_journal_archive(json_path, jsonl_path)
        assert verify["ok"] is True
        assert verify["archive_digest"] == res["digest"]
        assert verify["events_digest"] == res["events_digest"]

        # Never deleted/updated: journal rows, seq_count, chain and tail unchanged.
        after = j.replay()
        assert after["seq_count"] == before["seq_count"]
        assert after["chain_ok"] is True
        assert after["last_event"]["event_hash"] == before["last_event"]["event_hash"]
        assert len(j.events()) == len(rows_before)
        assert j.events() == rows_before

        # Append-only triggers still block DELETE/UPDATE.
        with pytest.raises(sqlite3.IntegrityError) as exc_delete:
            j._conn.execute("DELETE FROM events WHERE seq=1")
        assert "APPEND_ONLY_DELETE_FORBIDDEN" in str(exc_delete.value)
        with pytest.raises(sqlite3.IntegrityError) as exc_update:
            j._conn.execute("UPDATE events SET state='TAMPER' WHERE seq=1")
        assert "APPEND_ONLY_UPDATE_FORBIDDEN" in str(exc_update.value)
        assert j.verify_append_only_triggers()["ok"] is True

        # Existing archive target is never overwritten.
        again = sup.archive_journal_segment(j, archive_dir, "segment-test")
        assert again["ok"] is False
        assert "ARCHIVE_TARGET_EXISTS" in again["errors"]
        assert len(j.events()) == len(rows_before)
    finally:
        j.close()


def test_archive_tamper_is_detected(tmp_path):
    db = tmp_path / "journal.sqlite"
    j = _seed_journal(db)
    try:
        res = sup.archive_journal_segment(j, tmp_path / "archives", "tamper-check")
        assert res["ok"] is True
        jsonl_path = Path(res["archive_jsonl_path"])
        json_path = Path(res["archive_json_path"])
        lines = jsonl_path.read_text(encoding="utf-8").splitlines()
        first = json.loads(lines[0])
        first["state"] = "TAMPERED"
        lines[0] = json.dumps(first, sort_keys=True, separators=(",", ":"))
        jsonl_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        # Even if manifest events_digest is updated, the archived chain check fails.
        verify = sup.verify_journal_archive(json_path, jsonl_path)
        assert verify["ok"] is False
        assert any("events_digest" in e or "event_hash" in e for e in verify["errors"])
    finally:
        j.close()


# ---------------------------------------------------------------------------
# Orca fail-closed repin selfcheck
# ---------------------------------------------------------------------------

def _valid_flags() -> dict:
    return {
        "dispatch": {
            "flags": ["--task", "--worker", "--json"],
            "usage": "Usage: orca orchestration dispatch --task <id> --worker <id> --json",
            "exit_code": 0,
        },
        "wait_events": {
            "flags": ["--json"],
            "usage": "Usage: orca task-list --json | worker-list --json | inbox --json",
            "read_only": True,
            "mapped_commands": ["task-list", "worker-list", "inbox"],
            "exit_code": 0,
        },
        "status": {
            "flags": ["--json"],
            "usage": "Usage: orca status --json",
            "exit_code": 0,
        },
        "reply": {
            "flags": ["--task", "--body"],
            "usage": "Usage: orca orchestration reply --task <id> --body <text>",
            "exit_code": 0,
        },
        "deny_prompt": {
            "flags": ["--task"],
            "usage": "Usage: orca orchestration deny --task <id>",
            "exit_code": 0,
        },
        "stop": {
            "flags": ["--worker", "--force"],
            "usage": "Usage: orca orchestration worker-stop --worker <id> --force",
            "exit_code": 0,
        },
    }


def _pin_for(guide_text: str) -> dict:
    return {
        "schema": "TRACK1-S2-ORCA-PIN/1",
        "pinned_version": "1.4.324",
        "guide_sha256": sha256_prefixed(guide_text.encode("utf-8")),
        "never_guess_flags": True,
        "global_orca_settings_modified": False,
    }


def _ok_pipe():
    return {"connected": True, "pipe": r"\\.\pipe\orca-34744-5c25"}


def test_orca_selfcheck_all_green_and_receipt_contents():
    guide = "Orca 1.4.324 orchestration guide\nsix verbs: dispatch wait_events status reply deny_prompt stop\n"
    pin = _pin_for(guide)
    result = sup.orca_selfcheck(
        pin,
        lambda: "1.4.324",
        lambda: guide,
        _valid_flags,
        _ok_pipe,
    )
    assert result["ok"] is True
    assert result["refusal_code"] is None
    assert result["never_guess_flags"] is True
    assert result["mutation_commands_executed"] is False
    assert result["global_orca_settings_modified"] is False
    assert result["observed_version"] == "1.4.324"
    assert result["guide_sha256_observed"] == pin["guide_sha256"]
    assert result["pipe"]["connected"] is True
    receipt = result["startup_receipt"]
    assert receipt["ok"] is True
    assert receipt["observed_version"] == "1.4.324"
    assert receipt["pinned_version"] == "1.4.324"
    assert receipt["guide_sha256_observed"] == pin["guide_sha256"]
    assert receipt["guide_sha256_pinned"] == pin["guide_sha256"]
    assert receipt["never_guess_flags"] is True
    assert receipt["mutation_commands_executed"] is False
    assert set(receipt["flags_summary"]) == set(sup.EXPECTED_ORCA_VERBS)
    assert receipt["flags_summary"]["dispatch"]["flags"] == ["--task", "--worker", "--json"]
    assert receipt["flags_summary"]["wait_events"]["read_only"] is True
    assert receipt["flags_summary"]["wait_events"]["mapped_commands"] == [
        "task-list", "worker-list", "inbox"
    ]
    assert receipt["flags_summary"]["status"]["usage_present"] is True


@pytest.mark.parametrize(
    "case, expected_code",
    [
        ("version_drift", "REFUSE_START_VERSION_DRIFT"),
        ("guide_drift", "REFUSE_START_GUIDE_DRIFT"),
        ("missing_verb", "REFUSE_START_FLAG_OR_USAGE_DRIFT"),
        ("empty_flags", "REFUSE_START_FLAG_OR_USAGE_DRIFT"),
        ("missing_usage", "REFUSE_START_FLAG_OR_USAGE_DRIFT"),
        ("unknown_command", "REFUSE_START_FLAG_OR_USAGE_DRIFT"),
        ("wait_not_readonly", "REFUSE_START_WAIT_EVENTS_MAPPING_DRIFT"),
        ("wait_bad_mapping", "REFUSE_START_WAIT_EVENTS_MAPPING_DRIFT"),
        ("pipe_disconnected", "REFUSE_START_PIPE_DISCONNECTED"),
        ("pipe_bad_name", "REFUSE_START_PIPE_DISCONNECTED"),
        ("probe_raises", "REFUSE_START_PROBE_ERROR"),
    ],
)
def test_orca_selfcheck_drift_fails_closed(case, expected_code):
    guide = "pinned guide bytes for drift tests"
    pin = _pin_for(guide)
    flags = _valid_flags()
    version_fn = lambda: "1.4.324"
    guide_fn = lambda: guide
    flag_fn = lambda: flags
    pipe_fn = _ok_pipe

    if case == "version_drift":
        version_fn = lambda: "1.4.325"
    elif case == "guide_drift":
        guide_fn = lambda: guide + " changed"
    elif case == "missing_verb":
        flags.pop("stop")
    elif case == "empty_flags":
        flags["dispatch"]["flags"] = []
    elif case == "missing_usage":
        flags["status"]["usage"] = ""
    elif case == "unknown_command":
        flags["reply"]["unknown_command"] = True
    elif case == "wait_not_readonly":
        flags["wait_events"]["read_only"] = False
    elif case == "wait_bad_mapping":
        flags["wait_events"]["mapped_commands"] = ["task-list", "reply"]
    elif case == "pipe_disconnected":
        pipe_fn = lambda: {"connected": False, "pipe": r"\\.\pipe\orca-34744-5c25"}
    elif case == "pipe_bad_name":
        pipe_fn = lambda: {"connected": True, "pipe": r"\\.\pipe\orca-9999-zzzz-extra"}
    elif case == "probe_raises":
        flag_fn = lambda: (_ for _ in ()).throw(RuntimeError("help probe failed"))

    result = sup.orca_selfcheck(pin, version_fn, guide_fn, flag_fn, pipe_fn)
    assert result["ok"] is False
    assert result["never_guess_flags"] is True
    assert result["refusal_code"] == expected_code
    assert result["startup_receipt"]["ok"] is False
    assert result["startup_receipt"]["refusal_code"] == expected_code
    assert result["startup_receipt"]["never_guess_flags"] is True
    assert result["startup_receipt"]["mutation_commands_executed"] is False
    assert result["startup_receipt"]["flags_summary"]


def test_orca_selfcheck_real_pin_shape_and_guide_dict_form():
    real_pin = json.loads((ROOT / "config" / "orca-pin.json").read_text(encoding="utf-8"))
    guide = "guide text for dict form"
    pin = {
        "pinned_version": real_pin["pinned_version"],
        "guide_sha256": sha256_prefixed(guide.encode("utf-8")),
        "never_guess_flags": True,
    }
    result = sup.orca_selfcheck(
        pin,
        lambda: {"version": real_pin["pinned_version"]},
        lambda: {"text": guide, "sha256": sha256_prefixed(guide.encode("utf-8"))},
        _valid_flags,
        _ok_pipe,
    )
    assert result["ok"] is True
    assert real_pin["guide_sha256"].startswith("sha256:")
    assert real_pin["global_orca_settings_modified"] is False
