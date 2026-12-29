from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from courier2 import wait_events as we  # noqa: E402
from courier2.journal import Journal  # noqa: E402


def _task(task_id: str, state: str) -> dict:
    return {
        "task_id": task_id,
        "state": state,
        "prompt": f"RAW_PROMPT_{task_id}_DO_NOT_LEAK",
        "token": f"RAW_TOKEN_{task_id}_DO_NOT_LEAK",
        "body": "free text body must not enter envelope",
    }


class ScriptedObserver:
    def __init__(self, responses):
        self.responses = list(responses)
        self.read_only_commands = ["task-list", "worker-list", "inbox"]
        self.calls: list[str] = []
        self.call_count = 0

    def read_events(self, timeout_seconds: float = 0):
        self.calls.append("read_events")
        idx = min(self.call_count, len(self.responses) - 1)
        self.call_count += 1
        return self.responses[idx]


class RaisingObserver:
    read_only_commands = ["task-list"]

    def __init__(self):
        self.calls: list[str] = []

    def read_events(self, timeout_seconds: float = 0):
        self.calls.append("read_events")
        raise RuntimeError("observer down")


class MutatingObserver:
    read_only_commands = ["task-list"]

    def __init__(self):
        self.calls: list[str] = []

    def read_events(self, timeout_seconds: float = 0):
        self.calls.append("read_events")
        self.calls.append("reply")
        return {"tasks": [], "workers": [], "messages": [], "digests": []}


class BadDeclaredObserver:
    read_only_commands = ["task-list", "reply"]

    def __init__(self):
        self.calls: list[str] = []

    def read_events(self, timeout_seconds: float = 0):
        self.calls.append("read_events")
        return {"tasks": [], "workers": [], "messages": [], "digests": []}


class BadOutputObserver:
    read_only_commands = ["task-list"]

    def __init__(self, payload):
        self.payload = payload
        self.calls: list[str] = []

    def read_events(self, timeout_seconds: float = 0):
        self.calls.append("read_events")
        return self.payload


def _assert_prebuilt_flags(obj: dict) -> None:
    assert obj["prebuilt"] is True
    assert obj["takeover_effective"] is False
    assert obj["manual_paste_retired"] is False
    assert obj["manual_paste_active"] is True
    assert obj["authority_scope"] == "SEGMENT3_PIPELINE_PREBUILT_ONLY"
    assert obj["segment3_requires_owner_authorization"] is True


def test_poll_dedupe_envelope_untrusted_and_journal(tmp_path):
    db = tmp_path / "journal.sqlite"
    journal = Journal(db)
    try:
        response = {
            "tasks": [_task("T-1", "RUNNING")],
            "workers": [{"worker_id": "W-1", "state": "IDLE", "prompt": "RAW_PROMPT_WORKER"}],
            "messages": [
                {
                    "message_id": "M-1",
                    "state": "UNREAD",
                    "body": "RAW_MESSAGE_BODY",
                    "token": "RAW_TOKEN_MESSAGE",
                }
            ],
            "digests": ["sha256:" + "a" * 64],
        }
        observer = ScriptedObserver([response, response])
        channel = we.WaitEventsChannel(observer, journal=journal)
        assert channel.cursor == 0

        first = channel.poll(timeout_seconds=0)
        assert first["ok"] is True
        assert first["new_count"] == 4
        assert first["duplicate_count"] == 0
        assert first["seen_count"] == 4
        assert first["cursor_before"] == 0
        assert first["cursor_after"] == 4
        assert first["trust"] == "untrusted"
        _assert_prebuilt_flags(first)
        assert first["observed_counts"] == {
            "tasks": 1, "workers": 1, "messages": 1, "digests": 1
        }
        assert first["read_only_commands"] == ["task-list", "worker-list", "inbox"]
        assert first["mutating_commands_called"] == []
        assert first["read_only_commands_only"] is True

        # Envelope only has event_id/digest/state/trust; no raw prompt/token/body.
        dumped = json.dumps(first)
        for forbidden in (
            "RAW_PROMPT_T-1_DO_NOT_LEAK",
            "RAW_TOKEN_T-1_DO_NOT_LEAK",
            "RAW_PROMPT_WORKER",
            "RAW_MESSAGE_BODY",
            "RAW_TOKEN_MESSAGE",
            "free text body must not enter envelope",
        ):
            assert forbidden not in dumped
        for env in first["new_events"]:
            assert set(env.keys()) == {"event_id", "digest", "state", "trust"}
            assert env["trust"] == "untrusted"
            assert env["event_id"]
            assert env["digest"].startswith("sha256:")
            assert isinstance(env["state"], str) and env["state"]

        # Second identical poll emits zero new events (structural digest dedupe).
        second = channel.poll(timeout_seconds=0)
        assert second["ok"] is True
        assert second["new_count"] == 0
        assert second["new_events"] == []
        assert second["duplicate_count"] == 4
        assert second["seen_count"] == 4
        assert second["cursor_after"] == first["cursor_after"]
        assert channel.seen_count == 4

        # Journal records WAIT_EVENTS_POLL / WAIT_EVENTS_RECEIPT, no raw leak.
        events = journal.events()
        types = [e["event_type"] for e in events]
        assert types.count("WAIT_EVENTS_POLL") == 2
        assert types.count("WAIT_EVENTS_RECEIPT") == 2
        assert journal.replay()["chain_ok"] is True
        for ev in events:
            payload_text = ev["payload_json"]
            assert "RAW_PROMPT" not in payload_text
            assert "RAW_TOKEN" not in payload_text
            assert "RAW_MESSAGE_BODY" not in payload_text
            payload = json.loads(payload_text)
            assert payload["trust"] == "untrusted"
            assert payload["prebuilt"] is True
            assert payload["takeover_effective"] is False
            assert payload["manual_paste_retired"] is False
            assert payload["authority_scope"] == "SEGMENT3_PIPELINE_PREBUILT_ONLY"
        assert first["journal_poll_event_id"]
        assert first["journal_receipt_event_id"]
        assert len(first["journal_event_ids"]) == 2

        # Only the read-only method was ever called.
        assert observer.calls == ["read_events", "read_events"]
        assert "reply" not in observer.calls
        assert "check" not in observer.calls
        assert "ack" not in observer.calls
        assert "consume" not in observer.calls
    finally:
        journal.close()


def test_prebuilt_flags_takeover_and_manual_paste_cannot_be_overridden(tmp_path):
    observer = ScriptedObserver([
        {"tasks": [], "workers": [], "messages": [], "digests": []}
    ])
    channel = we.WaitEventsChannel(observer)
    status = channel.status()
    assert status["ok"] is True
    assert status["prebuilt_only"] is True
    _assert_prebuilt_flags(status)
    assert status["trust"] == "untrusted"

    # Attempts to set takeover effective or retire manual paste stay false.
    channel.takeover_effective = True
    channel.manual_paste_retired = True
    assert channel.takeover_effective is False
    assert channel.manual_paste_retired is False

    refused_takeover = channel.enable_takeover()
    assert refused_takeover["ok"] is False
    assert refused_takeover["refused"] is True
    assert refused_takeover["takeover_effective"] is False
    assert refused_takeover["manual_paste_retired"] is False
    assert refused_takeover["authority_scope"] == "SEGMENT3_PIPELINE_PREBUILT_ONLY"

    refused_paste = channel.retire_manual_paste()
    assert refused_paste["ok"] is False
    assert refused_paste["refused"] is True
    assert refused_paste["manual_paste_retired"] is False
    assert refused_paste["manual_paste_active"] is True

    receipt = channel.poll(
        timeout_seconds=0, takeover_effective=True, manual_paste_retired=True
    )
    assert receipt["ok"] is True
    _assert_prebuilt_flags(receipt)
    assert len(receipt["refused_overrides"]) >= 4
    attempted_fields = {r["field"] for r in receipt["refused_overrides"]}
    assert "takeover_effective" in attempted_fields
    assert "manual_paste_retired" in attempted_fields

    after = channel.status()
    _assert_prebuilt_flags(after)
    assert after["prebuilt_only"] is True


def test_run_prebuilt_drill_two_polls_first_two_then_third(tmp_path):
    db = tmp_path / "journal.sqlite"
    journal = Journal(db)
    try:
        first_tasks = [_task("T-1", "RUNNING"), _task("T-2", "QUEUED")]
        second_tasks = [_task("T-1", "RUNNING"), _task("T-2", "QUEUED"), _task("T-3", "RUNNING")]
        observer = ScriptedObserver([
            {"tasks": first_tasks, "workers": [], "messages": [], "digests": []},
            {"tasks": second_tasks, "workers": [], "messages": [], "digests": []},
        ])
        drill = we.run_prebuilt_drill(observer, journal)

        assert drill["ok"] is True, drill["failures"]
        assert drill["failures"] == []
        assert drill["manual_paste_active"] is True
        assert drill["prebuilt_only"] is True
        assert drill["prebuilt"] is True
        assert drill["takeover_effective"] is False
        assert drill["manual_paste_retired"] is False
        assert drill["authority_scope"] == "SEGMENT3_PIPELINE_PREBUILT_ONLY"
        assert drill["segment3_requires_owner_authorization"] is True
        assert drill["trust"] == "untrusted"
        assert drill["dedupe_ok"] is True
        assert drill["cursor_advanced"] is True
        assert drill["first_new_count"] == 2
        assert drill["second_new_count"] == 1
        assert drill["total_unique_events"] == 3
        assert len(drill["events"]) == 3
        assert drill["poll_count"] == 2
        assert drill["read_only_commands_only"] is True
        assert drill["mutating_commands_called"] == []
        assert set(drill["read_only_commands"]) <= {
            "task-list", "worker-list", "inbox"
        }
        assert all(
            c.lower() not in we.MUTATING_COMMANDS for c in drill["read_only_commands"]
        )

        # Second poll only emitted the third event, never the first two again.
        poll1 = drill["polls"][0]
        poll2 = drill["polls"][1]
        assert poll1["new_count"] == 2
        assert poll2["new_count"] == 1
        assert poll2["duplicate_count"] == 2
        first_digests = {e["digest"] for e in poll1["new_events"]}
        second_digests = {e["digest"] for e in poll2["new_events"]}
        assert first_digests.isdisjoint(second_digests)
        assert poll2["cursor_after"] > poll1["cursor_after"]
        assert [e["event_id"] for e in poll2["new_events"]] == ["task:T-3"]

        # Raw prompt/token never leaked into drill output or journal.
        dumped = json.dumps(drill)
        assert "RAW_PROMPT" not in dumped
        assert "RAW_TOKEN" not in dumped
        assert "free text body" not in dumped
        assert observer.calls == ["read_events", "read_events"]

        # Real SQLite journal contains both polls plus receipts, chain intact.
        events = journal.events()
        types = [e["event_type"] for e in events]
        assert types.count("WAIT_EVENTS_POLL") == 2
        assert types.count("WAIT_EVENTS_RECEIPT") == 2
        assert journal.replay()["chain_ok"] is True
        assert len(drill["journal_event_ids"]) == 4
        assert len(set(drill["journal_event_ids"])) == 4
    finally:
        journal.close()


def test_cursor_initial_and_monotonic_with_remote_cursor():
    observer = ScriptedObserver([
        {"tasks": [_task("T-1", "RUNNING")], "workers": [], "messages": [], "digests": []},
        {"tasks": [_task("T-1", "RUNNING")], "workers": [], "messages": [], "digests": []},
        {
            "tasks": [_task("T-1", "RUNNING"), _task("T-2", "DONE")],
            "workers": [], "messages": [], "digests": [], "cursor": 10,
        },
    ])
    channel = we.WaitEventsChannel(observer, cursor=5)
    r1 = channel.poll()
    assert r1["cursor_before"] == 5 and r1["cursor_after"] == 6
    r2 = channel.poll()
    assert r2["new_count"] == 0
    assert r2["cursor_after"] == 6
    r3 = channel.poll()
    assert r3["new_count"] == 1
    assert r3["cursor_after"] == 10
    assert r3["cursor_after"] >= r2["cursor_after"] >= r1["cursor_after"]


def test_fail_closed_observer_errors_and_mutating_commands(tmp_path):
    db = tmp_path / "journal.sqlite"
    journal = Journal(db)
    try:
        # Observer raising -> fail-closed receipt, no cursor movement.
        raising = RaisingObserver()
        ch_raise = we.WaitEventsChannel(raising, journal=journal)
        r_raise = ch_raise.poll()
        assert r_raise["ok"] is False
        assert r_raise["reason"] == "OBSERVER_ERROR:RuntimeError"
        assert r_raise["new_count"] == 0
        assert r_raise["cursor_before"] == 0 and r_raise["cursor_after"] == 0
        assert r_raise["seen_count"] == 0
        _assert_prebuilt_flags(r_raise)

        # A mutating command in observer calls is detected and rejected.
        mutating = MutatingObserver()
        ch_mut = we.WaitEventsChannel(mutating, journal=journal)
        r_mut = ch_mut.poll()
        assert r_mut["ok"] is False
        assert r_mut["reason"] == "MUTATING_COMMAND_DETECTED"
        assert r_mut["mutating_commands_called"] == ["reply"]
        assert r_mut["read_only_commands_only"] is False
        assert r_mut["new_count"] == 0
        _assert_prebuilt_flags(r_mut)

        # Declaring a mutating command on the observer is rejected.
        bad_decl = BadDeclaredObserver()
        ch_decl = we.WaitEventsChannel(bad_decl)
        r_decl = ch_decl.poll()
        assert r_decl["ok"] is False
        assert r_decl["reason"] == "NON_READ_ONLY_COMMAND_DECLARED"
        assert "reply" in r_decl["bad_declared_commands"]

        # Non-object / bad section observer output fails closed.
        bad_out = BadOutputObserver(["not-a-dict"])
        r_out = we.WaitEventsChannel(bad_out).poll()
        assert r_out["ok"] is False
        assert r_out["reason"].startswith("OBSERVER_OUTPUT_INVALID")
        bad_section = BadOutputObserver({"tasks": "not-a-list"})
        r_sec = we.WaitEventsChannel(bad_section).poll()
        assert r_sec["ok"] is False
        assert r_sec["reason"] == "OBSERVER_OUTPUT_INVALID:tasks_not_list"

        # Negative timeout never calls the observer.
        untouched = ScriptedObserver([
            {"tasks": [], "workers": [], "messages": [], "digests": []}
        ])
        ch_timeout = we.WaitEventsChannel(untouched)
        r_timeout = ch_timeout.poll(timeout_seconds=-1)
        assert r_timeout["ok"] is False
        assert r_timeout["reason"] == "INVALID_TIMEOUT"
        assert untouched.calls == []
        _assert_prebuilt_flags(r_timeout)

        # Even failure polls append an auditable journal chain.
        assert journal.replay()["chain_ok"] is True
        assert len(journal.events()) >= 2
    finally:
        journal.close()


def test_failed_drill_is_not_ok_when_first_poll_wrong_count():
    observer = ScriptedObserver([
        {"tasks": [_task("T-1", "RUNNING")], "workers": [], "messages": [], "digests": []},
        {
            "tasks": [_task("T-1", "RUNNING"), _task("T-2", "RUNNING")],
            "workers": [], "messages": [], "digests": [],
        },
    ])
    drill = we.run_prebuilt_drill(observer, journal=None)
    assert drill["ok"] is False
    assert "FIRST_POLL_EXPECTED_2_GOT_1" in drill["failures"]
    assert drill["first_new_count"] == 1
    assert drill["second_new_count"] == 1
    _assert_prebuilt_flags(drill)


def test_structural_digest_ignores_free_text_but_tracks_state_change():
    def response(state: str, prompt: str, token: str) -> dict:
        return {
            "tasks": [{
                "task_id": "T-1",
                "state": state,
                "prompt": prompt,
                "token": token,
                "body": f"free note: {prompt}",
            }],
            "workers": [], "messages": [], "digests": [],
        }

    observer = ScriptedObserver([
        response("RUNNING", "raw prompt one", "raw-token-one"),
        response("RUNNING", "raw prompt two COMPLETELY DIFFERENT", "raw-token-two"),
        response("DONE", "raw prompt two COMPLETELY DIFFERENT", "raw-token-two"),
    ])
    channel = we.WaitEventsChannel(observer)
    r1 = channel.poll()
    assert r1["ok"] is True and r1["new_count"] == 1
    r2 = channel.poll()
    assert r2["ok"] is True and r2["new_count"] == 0
    assert r2["duplicate_count"] == 1
    r3 = channel.poll()
    assert r3["ok"] is True and r3["new_count"] == 1
    assert r3["new_events"][0]["state"] == "DONE"
    assert r3["new_events"][0]["digest"] != r1["new_events"][0]["digest"]
    dumped = json.dumps([r1, r2, r3])
    assert "raw prompt" not in dumped
    assert "raw-token" not in dumped


def test_plain_callable_observer_supported():
    seen_timeouts: list[float] = []

    def observer(timeout_seconds: float = 0):
        seen_timeouts.append(timeout_seconds)
        return {
            "tasks": [_task("T-CALL", "RUNNING")],
            "workers": [], "messages": [], "digests": [],
        }

    channel = we.WaitEventsChannel(observer)
    receipt = channel.poll(timeout_seconds=0)
    assert receipt["ok"] is True
    assert receipt["new_count"] == 1
    assert seen_timeouts == [0.0]
    _assert_prebuilt_flags(receipt)
