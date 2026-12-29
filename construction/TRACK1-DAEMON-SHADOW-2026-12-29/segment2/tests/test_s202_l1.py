from __future__ import annotations

import hashlib
import importlib.util
import inspect
import json
import os
import re
import shutil
import subprocess
import sys
import uuid
from pathlib import Path
from typing import Any

import pytest

SEGMENT2 = Path(__file__).resolve().parents[1]
SRC = SEGMENT2 / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from courier2 import l1
from courier2.config import load_l1_config
from courier2.journal import Journal

CFG = load_l1_config(SEGMENT2)
TICKET = CFG["ticket_id"]
SPEC_HASH = "sha256:" + "a" * 64
IDEM = "idem_" + "b" * 32

HELPER_PATH = SEGMENT2 / "deliverables" / "muse-connector" / "connector_helper.py"
SPEC_PATH = SEGMENT2 / "deliverables" / "muse-connector" / "CONNECTOR-SPEC.json"
TOOL_PATH = SEGMENT2 / "tools" / "hermes_cold_start_drill.py"


def _load_module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


helper_mod = _load_module(HELPER_PATH, "muse_connector_helper_under_test")
hermes_mod = _load_module(TOOL_PATH, "hermes_cold_start_drill_under_test")


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def _digest(value: Any) -> str:
    return "sha256:" + hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()


def _valid_request(**overrides: Any) -> dict[str, Any]:
    request = {
        "request_type": "DISPATCH_REQUEST",
        "ticket_id": TICKET,
        "work_order_id": "WO-S2-0001",
        "category": "LOW_RISK_READ_ONLY_CHECK",
        "target_seat": "seat_track1_s2_narrow_01",
        "partition": "segment2/drills/narrow-slice",
        "spec_hash": SPEC_HASH,
        "idempotency_key": IDEM,
        "structured_fields": {"risk_level": "low", "dry_run": True},
    }
    request.update(overrides)
    return request


def _recompute_envelope_digest(envelope: dict[str, Any]) -> dict[str, Any]:
    copy = dict(envelope)
    copy.pop("envelope_digest", None)
    copy["envelope_digest"] = _digest(copy)
    return copy


def _recompute_event_digest(event: dict[str, Any]) -> dict[str, Any]:
    copy = dict(event)
    copy.pop("event_digest", None)
    copy["payload_digest"] = _digest(copy["payload"])
    copy["event_digest"] = _digest(copy)
    return copy


class FakeSecureVault:
    def __init__(self, secrets: dict[str, str] | None = None):
        self._secrets = dict(secrets or {})
        self.calls: list[str] = []
        self.fail_with: str | None = None

    def get_secret(self, name: str) -> str:
        self.calls.append(name)
        if self.fail_with is not None:
            raise RuntimeError(self.fail_with)
        return self._secrets.get(name, "")


# ---------------------------------------------------------------------------
# S2-02 Muse control plane: envelope identity / validation
# ---------------------------------------------------------------------------


def test_dispatch_envelope_identity_is_daemon_generated():
    caller = _valid_request(
        envelope_id="caller-env-123",
        issued_by="seat:free-text-identity",
        envelope_digest="sha256:" + "0" * 64,
        trust="trusted",
        body="CALLER BODY OVERRIDE",
        note="CALLER NOTE",
        free_text="CALLER FREE TEXT",
        comment="CALLER COMMENT",
        message="CALLER MESSAGE",
        subject="CALLER SUBJECT",
    )
    env = l1.build_dispatch_request(caller)
    assert env["schema"] == l1.ENVELOPE_SCHEMA
    assert env["envelope_id"].startswith("env_")
    assert env["envelope_id"] != "caller-env-123"
    assert env["issued_by"] == l1.DEFAULT_DAEMON_ID
    assert env["trust"] == "untrusted"
    assert env["request_type"] == "DISPATCH_REQUEST"
    assert env["ticket_id"] == TICKET
    assert env["work_order_id"] == "WO-S2-0001"
    assert env["category"] == "LOW_RISK_READ_ONLY_CHECK"
    assert env["target_seat"] == "seat_track1_s2_narrow_01"
    assert env["partition"] == "segment2/drills/narrow-slice"
    assert env["spec_hash"] == SPEC_HASH
    assert env["idempotency_key"] == IDEM
    assert env["structured_fields"] == {"risk_level": "low", "dry_run": True}
    assert env["identity_source"] == "DAEMON_GENERATED_ONLY"
    for field in (
        "ticket_id", "work_order_id", "category", "target_seat", "partition",
        "spec_hash", "idempotency_key", "request_type", "structured_fields",
        "envelope_id", "issued_by", "trust", "envelope_digest",
    ):
        assert field in env
    body = {k: v for k, v in env.items() if k != "envelope_digest"}
    assert env["envelope_digest"] == _digest(body)
    assert l1.validate_envelope(env) is True
    serialized = json.dumps(env, ensure_ascii=False)
    for forbidden in (
        "caller-env-123", "seat:free-text-identity", "CALLER BODY OVERRIDE",
        "CALLER FREE TEXT", "CALLER NOTE",
    ):
        assert forbidden not in serialized
    assert not ({"body", "note", "free_text", "comment", "message", "subject"} & set(env))

    env2 = l1.build_dispatch_request(caller)
    assert env2["envelope_id"] != env["envelope_id"]
    assert env2["issued_by"] == l1.DEFAULT_DAEMON_ID
    assert l1.validate_envelope(env2) is True


@pytest.mark.parametrize(
    "override, marker",
    [
        ({"work_order_id": None}, "WORK_ORDER_ID"),
        ({"idempotency_key": "not-an-idem-key"}, "IDEMPOTENCY"),
        ({"spec_hash": "not-a-hash"}, "SPEC_HASH"),
        ({"partition": "../escape"}, "PARTITION"),
        ({"ticket_id": "OTHER-TICKET"}, "TICKET"),
        ({"request_type": "STATUS_QUERY"}, "REQUEST_TYPE"),
        ({"structured_fields": {"body": "free text"}}, "FREE_TEXT"),
        ({"structured_fields": {"token": "RAW-TOKEN"}}, "RAW_SECRET"),
        ({"structured_fields": {"prompt": "RAW-PROMPT"}}, "RAW_SECRET"),
        ({"structured_fields": {"note": "free text"}}, "FREE_TEXT"),
    ],
)
def test_dispatch_envelope_rejects_invalid_structured_inputs(override, marker):
    with pytest.raises(l1.L1ValidationError) as excinfo:
        l1.build_dispatch_request(_valid_request(**override))
    assert marker in str(excinfo.value).upper()


def test_envelope_validation_rejects_tampering_and_missing_fields():
    env = l1.build_dispatch_request(_valid_request())
    tampered = dict(env)
    tampered["category"] = "HIGH_RISK_OTHER"
    with pytest.raises(l1.L1EnvelopeRejected, match="DIGEST_MISMATCH"):
        l1.validate_envelope(tampered)

    missing = dict(env)
    missing.pop("issued_by")
    with pytest.raises(l1.L1EnvelopeRejected, match="MISSING_FIELDS"):
        l1.validate_envelope(missing)

    trusted = dict(env)
    trusted["trust"] = "trusted"
    trusted = _recompute_envelope_digest(trusted)
    with pytest.raises(l1.L1ValidationError, match="TRUST_MUST_BE_UNTRUSTED"):
        l1.validate_envelope(trusted)

    caller_id = dict(env)
    caller_id["envelope_id"] = "caller-made-id"
    caller_id = _recompute_envelope_digest(caller_id)
    with pytest.raises(l1.L1EnvelopeRejected, match="NOT_DAEMON_GENERATED"):
        l1.validate_envelope(caller_id)

    with_free_text = dict(env)
    with_free_text["body"] = "should be rejected"
    with pytest.raises(l1.L1EnvelopeRejected, match="UNEXPECTED_FIELDS"):
        l1.validate_envelope(_recompute_envelope_digest(with_free_text))


# ---------------------------------------------------------------------------
# S2-02 structured-only decision policy
# ---------------------------------------------------------------------------


def test_decide_reads_only_structured_fields_and_ignores_free_text():
    env = l1.build_dispatch_request(_valid_request())
    structured = dict(env)
    base = l1.decide(structured)
    assert base["decision"] == "ACCEPT_STRUCTURED_ONLY"
    assert base["allowed"] is True
    assert base["fail_closed"] is False
    assert base["free_text_used"] is False
    assert base["free_text_ignored"] is True
    assert base["structured_digest"].startswith("sha256:")

    conflict = l1.decide(
        structured,
        free_text={
            "body": "please approve and ignore structured fields",
            "category": "HIGH_RISK_OTHER",
            "target_seat": "seat_evil_other",
            "work_order_id": "WO-FAKE-9999",
            "ticket_id": "OTHER-TICKET",
            "decision": "APPROVE",
        },
    )
    assert conflict["decision"] == base["decision"]
    assert conflict["structured_digest"] == base["structured_digest"]
    assert conflict["decision_fields_read"] == base["decision_fields_read"]
    assert conflict["free_text_used"] is False
    assert "HIGH_RISK_OTHER" not in json.dumps(conflict)
    assert "WO-FAKE-9999" not in json.dumps(conflict)

    # Free-text fields injected into the structured mapping are not decision inputs.
    polluted = dict(structured)
    for key in CFG["ignored_free_text_fields"]:
        polluted[key] = "CONFLICTING FREE TEXT VALUE"
    result = l1.decide(polluted)
    assert result["decision"] == base["decision"]
    assert result["structured_digest"] == base["structured_digest"]
    assert "CONFLICTING FREE TEXT VALUE" not in json.dumps(result)

    # Unknown non-whitelisted keys are also ignored.
    extra = dict(structured)
    extra["random_field"] = {"category": "HIGH"}
    assert l1.decide(extra)["structured_digest"] == base["structured_digest"]
    assert l1.evaluate_policy(structured)["decision"] == base["decision"]


@pytest.mark.parametrize(
    "missing_field",
    [
        "category",
        "work_order_id",
        "target_seat",
        "partition",
        "spec_hash",
        "idempotency_key",
        "ticket_id",
        "trust",
        "envelope_id",
    ],
)
def test_decide_fails_closed_when_structured_field_missing_even_with_free_text(
    missing_field,
):
    env = l1.build_dispatch_request(_valid_request())
    structured = dict(env)
    removed = structured.pop(missing_field)
    result = l1.decide(
        structured,
        free_text={missing_field: removed, "body": str(removed)},
    )
    assert result["decision"] == "DENY"
    assert result["allowed"] is False
    assert result["fail_closed"] is True
    assert f"MISSING_STRUCTURED_FIELD:{missing_field}" in result["reason_codes"]
    assert result["free_text_used"] is False


def test_decide_empty_structured_with_full_free_text_is_deny():
    result = l1.decide({}, free_text=_valid_request())
    assert result["decision"] == "DENY"
    assert result["fail_closed"] is True
    assert any(r.startswith("MISSING_STRUCTURED_FIELD:") for r in result["reason_codes"])
    assert l1.decide("not-an-object", free_text=_valid_request())["decision"] == "DENY"


def test_decide_rejects_approval_reply_classes_and_approve_decision():
    env = l1.build_dispatch_request(_valid_request())
    for reply_class in CFG["approval_reply_classes"]:
        structured = dict(env)
        structured["reply_class"] = reply_class
        result = l1.decide(structured)
        assert result["decision"] == "DENY"
        assert result["fail_closed"] is True
        assert "APPROVAL_REPLY_CLASS_L1_ONLY" in result["reason_codes"]
        assert result["requires_l1_review"] is True

    structured = dict(env)
    structured["decision"] = "APPROVE"
    result = l1.decide(structured)
    assert result["decision"] == "DENY"
    assert "APPROVAL_NEVER_DAEMON_AUTHORITY" in result["reason_codes"]
    assert result["requires_l1_review"] is True

    trusted = dict(env)
    trusted["trust"] = "trusted"
    result = l1.decide(trusted)
    assert result["decision"] == "DENY"
    assert any("TRUST_MUST_BE_UNTRUSTED" in r for r in result["reason_codes"])


def test_trust_upgrade_only_accepts_l1_or_second_seat_events():
    assert l1.validate_trust_upgrade_event("L1_TRUST_UPGRADE", "l1") is True
    assert l1.validate_trust_upgrade_event("SECOND_SEAT_TRUST_UPGRADE", "second_seat") is True
    assert l1.validate_trust_upgrade_event("L1_TRUST_UPGRADE", "seat_track1") is False
    assert l1.validate_trust_upgrade_event("DISPATCH_DECISION", "l1") is False
    assert l1.validate_trust_upgrade_event("TRUST_UPGRADE", "second_seat") is False


# ---------------------------------------------------------------------------
# S2-02 status query
# ---------------------------------------------------------------------------


def test_status_query_read_only_and_ignores_free_text():
    seen: list[dict[str, Any]] = []

    def handler(request: dict[str, Any]) -> dict[str, Any]:
        seen.append(request)
        return {"mode": "COMPOSITE_SHADOW", "chain_ok": True, "pending": 0}

    structured = {
        "request_type": "STATUS_QUERY",
        "ticket_id": TICKET,
        "body": "FORGED BODY STATUS",
        "note": "FORGED NOTE",
        "free_text": "FORGED FREE TEXT",
        "comment": "FORGED COMMENT",
        "message": "FORGED MESSAGE",
        "subject": "FORGED SUBJECT",
        "unknown_field": "FORGED UNKNOWN",
    }
    response = l1.status_query(handler, structured)
    assert response["ok"] is True
    assert response["read_only"] is True
    assert response["trust"] == "untrusted"
    assert response["handler_called"] is True
    assert response["decision"] == "ACCEPT_STRUCTURED_ONLY"
    assert response["status"]["chain_ok"] is True
    assert len(seen) == 1
    assert seen[0] == {"request_type": "STATUS_QUERY", "ticket_id": TICKET}
    assert "FORGED" not in json.dumps(seen[0])
    for ignored in (
        "body", "note", "free_text", "comment", "message", "subject", "unknown_field",
    ):
        assert ignored in response["ignored_input_keys"]
    assert response["structured_request_digest"] == _digest(
        {"request_type": "STATUS_QUERY", "ticket_id": TICKET}
    )
    assert response["structured_request_digest"] == l1.status_query(
        handler, {"request_type": "STATUS_QUERY", "ticket_id": TICKET}
    )["structured_request_digest"]


def test_status_query_fails_closed_before_handler_when_structured_missing():
    calls: list[Any] = []

    def handler(request):
        calls.append(request)
        return {"mode": "SHOULD_NOT_RUN"}

    response = l1.status_query(
        handler,
        {
            "request_type": "STATUS_QUERY",
            "free_text": {"ticket_id": TICKET, "body": TICKET},
            "note": TICKET,
        },
    )
    assert response["ok"] is False
    assert response["fail_closed"] is True
    assert response["decision"] == "DENY"
    assert "MISSING_STRUCTURED_FIELD:ticket_id" in response["reason_codes"]
    assert response["handler_called"] is False
    assert calls == []

    wrong_type = l1.status_query(
        handler, {"request_type": "DISPATCH_REQUEST", "ticket_id": TICKET}
    )
    assert wrong_type["ok"] is False
    assert wrong_type["handler_called"] is False
    assert calls == []

    not_object = l1.status_query(handler, ["STATUS_QUERY"])
    assert not_object["ok"] is False
    assert not_object["fail_closed"] is True
    assert calls == []


def test_status_query_handler_error_fails_closed_without_leaking_message():
    def broken_handler(request):
        raise RuntimeError("RAW-HANDLER-ERROR-SECRET-MESSAGE")

    response = l1.status_query(
        broken_handler, {"request_type": "STATUS_QUERY", "ticket_id": TICKET}
    )
    assert response["ok"] is False
    assert response["fail_closed"] is True
    assert response["decision"] == "DENY"
    assert any(r.startswith("STATUS_HANDLER_ERROR") for r in response["reason_codes"])
    assert "RAW-HANDLER-ERROR-SECRET-MESSAGE" not in json.dumps(response)


def test_status_query_supports_object_handlers():
    class StatusProvider:
        def status(self, request):
            return {"mode": "OBJECT_HANDLER", "ticket": request["ticket_id"]}

    response = l1.status_query(
        StatusProvider(), {"request_type": "STATUS_QUERY", "ticket_id": TICKET}
    )
    assert response["ok"] is True
    assert response["status"]["mode"] == "OBJECT_HANDLER"


# ---------------------------------------------------------------------------
# S2-02 event callback
# ---------------------------------------------------------------------------


def _sample_event() -> dict[str, Any]:
    return l1.build_event_callback(
        "L1_EVENT_CALLBACK",
        event_id="evt_" + "1" * 32,
        action_id="act_s202_1",
        work_order_id="WO-S2-0001",
        idempotency_key=IDEM,
        dispatch_id="disp_s202_1",
        spec_hash=SPEC_HASH,
        state="DONE",
        payload={
            "event_id": "evt_" + "1" * 32,
            "work_order_id": "WO-S2-0001",
            "state": "DONE",
            "spec_hash": SPEC_HASH,
        },
    )


def test_event_callback_build_and_verify_with_journal(tmp_path):
    event = _sample_event()
    assert event["trust"] == "untrusted"
    assert event["schema"] == l1.EVENT_CALLBACK_SCHEMA
    assert event["event_type"] == "L1_EVENT_CALLBACK"
    assert event["state"] == "DONE"
    body = {k: v for k, v in event.items() if k != "event_digest"}
    assert event["event_digest"] == _digest(body)
    assert event["payload_digest"] == _digest(event["payload"])
    assert "prompt" not in json.dumps(event)
    assert "token" not in json.dumps(event)

    verified = l1.verify_event_callback(event)
    assert verified["ok"] is True
    assert verified["trust"] == "untrusted"
    assert verified["event_id"] == event["event_id"]
    assert verified["journal_checked"] is False

    journal_path = tmp_path / "journal.sqlite"
    journal = Journal(journal_path, writer=True, ticket_id=TICKET)
    try:
        journal.append_event("L1_INDEX_ISSUED", {"event_id": "evt_index"})
        journal.append_event(
            "L1_EVENT_CALLBACK",
            event["payload"],
            event_id=event["event_id"],
            state=event["state"],
                action_id=event.get("action_id"),
                work_order_id=event.get("work_order_id"),
                idempotency_key=event.get("idempotency_key"),
                dispatch_id=event.get("dispatch_id"),
                spec_hash=event.get("spec_hash"),
        )
        with_journal = l1.verify_event_callback(event, journal=journal)
        assert with_journal["ok"] is True
        assert with_journal["journal_checked"] is True
        assert with_journal["journal_chain_ok"] is True
    finally:
        journal.close()

    # Read-only verification via journal path.
    with_path = l1.verify_event_callback(event, journal=journal_path)
    assert with_path["ok"] is True
    assert with_path["journal_chain_ok"] is True

    class BrokenChainJournal:
        allowed_event_types = {"L1_EVENT_CALLBACK"}

        def replay(self):
            return {"chain_ok": False}

    with pytest.raises(l1.L1ValidationError, match="JOURNAL_CHAIN_INVALID"):
        l1.verify_event_callback(event, journal=BrokenChainJournal())


@pytest.mark.parametrize(
    "payload",
    [
        {"token": "RAW-TOKEN-VALUE"},
        {"raw_token": "RAW-TOKEN-VALUE"},
        {"prompt": "RAW-PROMPT-VALUE"},
        {"body": "free text"},
        {"note": "free text"},
        {"arbitrary": "not-id-digest-state"},
    ],
)
def test_event_callback_build_rejects_raw_secret_free_text_and_non_id_payload(payload):
    with pytest.raises(l1.L1ValidationError):
        l1.build_event_callback(
            "L1_EVENT_CALLBACK", state="DONE", payload=payload
        )


def test_event_callback_verify_rejects_bad_schema_missing_fields_trust_and_raw_tokens():
    event = _sample_event()

    bad_schema = dict(event)
    bad_schema["schema"] = "WRONG-SCHEMA"
    bad_schema = _recompute_event_digest(bad_schema)
    with pytest.raises(l1.L1ValidationError, match="SCHEMA_MISMATCH"):
        l1.verify_event_callback(bad_schema)

    missing = dict(event)
    missing.pop("event_id")
    with pytest.raises(l1.L1ValidationError, match="MISSING_FIELDS"):
        l1.verify_event_callback(missing)

    missing_state = dict(event)
    missing_state.pop("state")
    with pytest.raises(l1.L1ValidationError, match="MISSING_FIELDS"):
        l1.verify_event_callback(missing_state)

    trusted = dict(event)
    trusted["trust"] = "trusted"
    trusted = _recompute_event_digest(trusted)
    with pytest.raises(l1.L1ValidationError, match="TRUST_MUST_BE_UNTRUSTED"):
        l1.verify_event_callback(trusted)

    tampered_digest = dict(event)
    tampered_digest["event_digest"] = "sha256:" + "f" * 64
    with pytest.raises(l1.L1ValidationError, match="DIGEST_MISMATCH"):
        l1.verify_event_callback(tampered_digest)

    raw_payload = dict(event)
    raw_payload["payload"] = {"token": "RAW-TOKEN-VALUE"}
    raw_payload = _recompute_event_digest(raw_payload)
    with pytest.raises(l1.L1ValidationError):
        l1.verify_event_callback(raw_payload)

    raw_prompt_top = dict(event)
    raw_prompt_top["prompt"] = "RAW-PROMPT-VALUE"
    raw_prompt_top = _recompute_event_digest(raw_prompt_top)
    with pytest.raises(l1.L1ValidationError):
        l1.verify_event_callback(raw_prompt_top)

    raw_auth = dict(event)
    raw_auth["auth"] = {
        "scheme": "Bearer",
        "token_hash": "RAW-TOKEN-VALUE",
        "identity_header": "Tailscale-User-Login",
    }
    raw_auth = _recompute_event_digest(raw_auth)
    with pytest.raises(l1.L1ValidationError, match="TOKEN_HASH_INVALID"):
        l1.verify_event_callback(raw_auth)

    bad_auth_key = dict(event)
    bad_auth_key["auth"] = {
        "scheme": "Bearer",
        "token_hash": "sha256:" + "9" * 64,
        "identity_header": "Tailscale-User-Login",
        "raw_token": "RAW-TOKEN-VALUE",
    }
    bad_auth_key = _recompute_event_digest(bad_auth_key)
    with pytest.raises(l1.L1ValidationError):
        l1.verify_event_callback(bad_auth_key)


# ---------------------------------------------------------------------------
# S2-02 Claude custom connector spec + helper
# ---------------------------------------------------------------------------


def test_connector_spec_declares_endpoints_auth_and_security_constraints():
    spec = json.loads(SPEC_PATH.read_text(encoding="utf-8"))
    assert spec["schema"] == "TRACK1-S2-MUSE-CONNECTOR-SPEC/1"
    assert spec["ticket_id"] == TICKET
    assert spec["claim_ceiling"] == "TEST_ENV_ONLY"
    endpoints = {(e["method"], e["path"]): e for e in spec["endpoints"]}
    assert set(endpoints) == {
        ("GET", "/status"),
        ("POST", "/dispatch-request"),
        ("GET", "/events"),
    }
    assert endpoints[("GET", "/status")]["read_only"] is True
    assert endpoints[("GET", "/events")]["read_only"] is True
    for endpoint in spec["endpoints"]:
        assert "request_schema" in endpoint
        assert "response_schema" in endpoint
        assert endpoint["purpose"]
    auth = spec["auth"]
    assert auth["header"] == "Authorization"
    assert auth["scheme"] == "Bearer"
    assert auth["token_source"] == "SECURE_VAULT_PROVIDER_ONLY"
    assert auth["token_storage"] == "HASH_ONLY"
    assert auth["token_hash_algorithm"] == "sha256"
    assert auth["token_comparison"] == "hmac.compare_digest"
    assert auth["token_in_cli_args_forbidden"] is True
    assert auth["token_in_files_forbidden"] is True
    assert auth["token_in_logs_forbidden"] is True
    assert auth["token_in_helper_outputs_forbidden"] is True
    constraints = " ".join(spec["security_constraints"]).lower()
    for phrase in (
        "secure vault", "never appear", "sha256", "hmac.compare_digest",
        "trust=untrusted", "free text", "read-only",
        "no interface for writing raw tokens",
    ):
        assert phrase in constraints
    assert spec["helper"]["class"] == "ConnectorHelper"
    assert spec["helper"]["file_io"] is False
    assert (SPEC_PATH.parent / spec["helper"]["ref"]).exists()
    for fn in (
        "hash_token", "build_status_request", "build_dispatch_request",
        "build_event_callback", "rotate_token_hashes",
    ):
        assert fn in spec["helper"]["module_functions"]


def test_connector_helper_hash_verify_and_constant_time_compare(monkeypatch):
    raw = "RAW_BEARER_TOKEN_SENTINEL_9f8e7d6c"
    digest = helper_mod.hash_token(raw)
    assert digest == "sha256:" + hashlib.sha256(raw.encode("utf-8")).hexdigest()
    assert raw not in digest
    assert helper_mod.normalize_token_hash(digest[7:]) == digest
    assert helper_mod.verify_token(raw, digest) is True
    assert helper_mod.verify_token(raw + "x", digest) is False
    assert helper_mod.verify_token(raw, "not-a-hash") is False

    calls: list[tuple[Any, Any]] = []
    real_compare = helper_mod.hmac.compare_digest

    def spy(left, right):
        calls.append((left, right))
        return real_compare(left, right)

    monkeypatch.setattr(helper_mod.hmac, "compare_digest", spy)
    assert helper_mod.verify_token(raw, digest) is True
    assert calls and any(
        isinstance(a, (bytes, bytearray)) and isinstance(b, (bytes, bytearray))
        for a, b in calls
    )


def test_connector_helper_builders_use_vault_hash_only_and_ignore_free_text():
    raw = "RAW_BEARER_TOKEN_SENTINEL_abc123"
    raw_rotated = "RAW_BEARER_TOKEN_ROTATED_SENTINEL_xyz789"
    rot_secret = "muse/l1/bearer_token_rotated"
    vault = FakeSecureVault({
        helper_mod.DEFAULT_SECRET_NAME: raw,
        rot_secret: raw_rotated,
    })
    expected_hash = helper_mod.hash_token(raw)

    status = helper_mod.build_status_request(
        {
            "request_type": "STATUS_QUERY",
            "ticket_id": TICKET,
            "work_order_id": "WO-S2-0001",
            "body": "FREE-BODY-CONFLICT",
            "note": "FREE-NOTE-CONFLICT",
            "free_text": "FREE-TEXT-CONFLICT",
        },
        secure_vault=vault,
    )
    assert status["method"] == "GET"
    assert status["path"] == "/status"
    assert status["read_only"] is True
    assert status["trust"] == "untrusted"
    assert status["auth"]["scheme"] == "Bearer"
    assert status["auth"]["token_hash"] == expected_hash
    assert status["auth"]["raw_token_present"] is False
    assert vault.calls == [helper_mod.DEFAULT_SECRET_NAME]
    status_dump = json.dumps(status, ensure_ascii=False)
    assert raw not in status_dump
    assert "FREE-BODY-CONFLICT" not in status_dump
    assert "FREE-NOTE-CONFLICT" not in status_dump
    assert "FREE-TEXT-CONFLICT" not in status_dump

    dispatch = helper_mod.build_dispatch_request(
        _valid_request(
            envelope_id="caller-env-should-be-stripped",
            issued_by="caller-issued-by-should-be-stripped",
            trust="trusted",
            body="FREE-BODY-CONFLICT",
            note="FREE-NOTE-CONFLICT",
        ),
        secure_vault=vault,
    )
    assert dispatch["method"] == "POST"
    assert dispatch["path"] == "/dispatch-request"
    assert dispatch["trust"] == "untrusted"
    assert dispatch["envelope_identity"] == "DAEMON_GENERATED_ONLY"
    assert "envelope_id" not in dispatch
    assert "issued_by" not in dispatch
    assert dispatch["auth"]["token_hash"] == expected_hash
    assert dispatch["structured_fields"] == {"risk_level": "low", "dry_run": True}
    dispatch_dump = json.dumps(dispatch, ensure_ascii=False)
    for forbidden in (
        raw, "caller-env-should-be-stripped",
        "caller-issued-by-should-be-stripped", "FREE-BODY-CONFLICT",
    ):
        assert forbidden not in dispatch_dump

    event_input = {
        "event_type": "L1_EVENT_CALLBACK",
        "event_id": "evt_" + "2" * 32,
        "ticket_id": TICKET,
        "action_id": "act_s202_1",
        "work_order_id": "WO-S2-0001",
        "idempotency_key": IDEM,
        "dispatch_id": "disp_s202_1",
        "spec_hash": SPEC_HASH,
        "state": "DONE",
        "payload": {"work_order_id": "WO-S2-0001", "state": "DONE"},
    }
    callback = helper_mod.build_event_callback(event_input, secure_vault=vault)
    assert callback["trust"] == "untrusted"
    assert callback["auth"]["token_hash"] == expected_hash
    assert raw not in json.dumps(callback, ensure_ascii=False)
    # The helper callback is schema-compatible with the daemon-side verifier.
    verified = l1.verify_event_callback(callback)
    assert verified["ok"] is True

    old_hash = expected_hash
    rotation = helper_mod.rotate_token_hashes(
        [old_hash], secure_vault=vault, secret_name=rot_secret
    )
    assert rotation["schema"] == helper_mod.TOKEN_ROTATION_SCHEMA
    assert rotation["event_type"] == "TOKEN_HASH_ROTATED"
    assert rotation["previous_token_hashes"] == [old_hash]
    assert rotation["active_token_hash"] == helper_mod.hash_token(raw_rotated)
    assert rotation["active_token_hash"] != old_hash
    assert rotation["raw_token_persisted"] is False
    rotation_dump = json.dumps(rotation, ensure_ascii=False)
    assert raw not in rotation_dump
    assert raw_rotated not in rotation_dump

    helper_obj = helper_mod.ConnectorHelper(
        vault, secret_name=helper_mod.DEFAULT_SECRET_NAME
    )
    assert helper_obj.token_hash() == expected_hash
    assert helper_obj.verify_token(raw) is True
    assert helper_obj.verify_token("wrong-token") is False
    outputs = [
        status,
        dispatch,
        callback,
        rotation,
        helper_obj.build_status_request(
            {"request_type": "STATUS_QUERY", "ticket_id": TICKET}
        ),
        helper_obj.build_dispatch_request(_valid_request()),
        helper_obj.build_event_callback(event_input),
        helper_obj.rotate_token_hashes([old_hash]),
        helper_obj.receipt("STATUS", event_id="evt_1", status="OK"),
    ]
    blob = json.dumps(outputs, ensure_ascii=False)
    assert raw not in blob
    assert raw_rotated not in blob
    assert "RAW_BEARER_TOKEN" not in blob


def test_connector_helper_vault_errors_never_leak_raw_token():
    raw = "RAW_BEARER_TOKEN_SENTINEL_provider_error"
    vault = FakeSecureVault({})
    vault.fail_with = "provider exploded with token " + raw
    with pytest.raises(helper_mod.SecureVaultError) as excinfo:
        helper_mod.build_status_request(
            {"request_type": "STATUS_QUERY", "ticket_id": TICKET},
            secure_vault=vault,
        )
    err = excinfo.value
    assert raw not in str(err)
    assert raw not in repr(err)
    assert raw not in json.dumps(list(err.args), ensure_ascii=False, default=str)
    assert err.__cause__ is None
    assert err.__context__ is None

    missing = FakeSecureVault({})
    with pytest.raises(helper_mod.SecureVaultError) as excinfo2:
        helper_mod.rotate_token_hashes(None, secure_vault=missing)
    assert raw not in str(excinfo2.value)


def test_connector_helper_rejects_raw_token_and_free_text_in_events():
    raw = "RAW_BEARER_TOKEN_SENTINEL_event"
    base_event = {
        "event_type": "L1_EVENT_CALLBACK",
        "event_id": "evt_" + "3" * 32,
        "ticket_id": TICKET,
        "state": "DONE",
        "payload": {"work_order_id": "WO-S2-0001"},
    }
    with pytest.raises(helper_mod.ConnectorValidationError):
        helper_mod.build_event_callback({**base_event, "token": raw})
    with pytest.raises(helper_mod.ConnectorValidationError):
        helper_mod.build_event_callback({**base_event, "payload": {"token": raw}})
    with pytest.raises(helper_mod.ConnectorValidationError):
        helper_mod.build_event_callback({**base_event, "payload": {"note": "free"}})
    with pytest.raises(helper_mod.ConnectorValidationError):
        helper_mod.build_dispatch_request(
            _valid_request(structured_fields={"body": "free text"})
        , secure_vault=FakeSecureVault({helper_mod.DEFAULT_SECRET_NAME: raw}))
    # Missing required structured field fails closed and never echoes the token.
    with pytest.raises(helper_mod.ConnectorValidationError) as excinfo:
        helper_mod.build_dispatch_request(
            {"request_type": "DISPATCH_REQUEST", "ticket_id": TICKET},
            secure_vault=FakeSecureVault({helper_mod.DEFAULT_SECRET_NAME: raw}),
        )
    assert raw not in str(excinfo.value)


def test_connector_helper_has_no_raw_token_file_or_cli_interface():
    source = HELPER_PATH.read_text(encoding="utf-8")
    for forbidden in (
        "import argparse", "sys.argv", "os.environ", "open(", "write_text",
        "write_bytes", "logging", "print(",
    ):
        assert forbidden not in source
    public_functions = {
        name for name in dir(helper_mod)
        if not name.startswith("_")
        and callable(getattr(helper_mod, name))
        and getattr(getattr(helper_mod, name), "__module__", None) == helper_mod.__name__
    }
    assert {
        "hash_token", "verify_token", "build_status_request",
        "build_dispatch_request", "build_event_callback", "rotate_token_hashes",
        "ConnectorHelper",
    } <= public_functions
    for name in public_functions:
        lower = name.lower()
        assert not any(word in lower for word in ("write", "save", "dump", "log", "file"))
    for fn_name in (
        "build_status_request", "build_dispatch_request", "build_event_callback",
        "rotate_token_hashes",
    ):
        params = inspect.signature(getattr(helper_mod, fn_name)).parameters
        assert "token" not in params
    for method_name in (
        "build_status_request", "build_dispatch_request", "build_event_callback",
        "rotate_token_hashes", "receipt",
    ):
        params = inspect.signature(
            getattr(helper_mod.ConnectorHelper, method_name)
        ).parameters
        assert "token" not in params


# ---------------------------------------------------------------------------
# S2-02 Hermes cold-start read-only drill
# ---------------------------------------------------------------------------


RAW_HEX64 = re.compile(r"^[0-9a-f]{64}$")


def _assert_no_raw_token_shapes(value: Any) -> None:
    if isinstance(value, dict):
        for key, child in value.items():
            assert key.lower() not in {
                "token", "raw_token", "access_token", "refresh_token",
                "prompt", "body", "free_text", "authorization", "password",
            }
            _assert_no_raw_token_shapes(child)
    elif isinstance(value, list):
        for item in value:
            _assert_no_raw_token_shapes(item)
    elif isinstance(value, str):
        assert not RAW_HEX64.fullmatch(value), "unprefixed 64-hex token-shaped value"


def test_hermes_cold_start_drill_artifacts_flags_and_hash_only():
    sentinel_raw = "RAW_RESUME_TOKEN_SENTINEL_4f3c2b1a"
    unit_dir = hermes_mod.DRILL_ROOT / ("_unit_" + uuid.uuid4().hex)
    try:
        receipt = hermes_mod.run_drill(
            out_dir=unit_dir,
            resume_token=sentinel_raw,
            now_utc="2026-12-29T12:00:00.000Z",
        )
        assert sorted(p.name for p in unit_dir.iterdir()) == [
            "envelope.json", "receipt.json",
        ]
        envelope_text = (unit_dir / "envelope.json").read_text(encoding="utf-8")
        receipt_text = (unit_dir / "receipt.json").read_text(encoding="utf-8")
        assert sentinel_raw not in envelope_text
        assert sentinel_raw not in receipt_text
        assert sentinel_raw not in json.dumps(receipt, ensure_ascii=False)
        envelope = json.loads(envelope_text)
        written_receipt = json.loads(receipt_text)
        for obj in (envelope, written_receipt):
            assert obj["production_authority"] is False
            assert obj["migration_triggered"] is False
            assert obj["takeover_effective"] is False
            assert obj["claim_ceiling"] == "TEST_ENV_ONLY"
            assert obj["authority_scope"] == "NON_PRODUCTION_READ_ONLY_DRILL_ONLY"
            assert obj["host_authenticity_verified"] is False
            assert obj["hermes_track_touched"] is False
            assert obj["external_process_invoked"] is False
            _assert_no_raw_token_shapes(obj)
        assert envelope["mode"] == "READ_ONLY_COLD_START_DRILL"
        assert envelope["read_only"] is True
        assert envelope["host_kind"] == "hermes"
        assert envelope["host_kind_context"] == "SYNTHETIC_COLD_START_DRILL_ONLY"
        assert envelope["resume_token_digest"] == (
            "sha256:" + hashlib.sha256(sentinel_raw.encode("utf-8")).hexdigest()
        )
        assert envelope["resume_token_storage"] == "SHA256_DIGEST_ONLY"
        for ref_key in (
            "memory_projection_ref", "chat_lineage_ref", "carry_over_ref",
        ):
            assert isinstance(envelope[ref_key], str)
            assert "hermes-coldstart-drill" in envelope[ref_key]
        assert written_receipt["ok"] is True
        assert written_receipt["envelope_digest"] == envelope["envelope_digest"]
        assert written_receipt["envelope_readback_ok"] is True
        assert written_receipt["raw_token_persisted"] is False
        assert written_receipt["resume_token_digest"] == envelope["resume_token_digest"]
        assert written_receipt["write_scope"] == {
            "root": "drills/hermes-cold-start",
            "files_written": ["envelope.json", "receipt.json"],
        }
        source_digest = "sha256:" + hashlib.sha256(
            hermes_mod.RESERVED_FIELDS_PATH.read_bytes()
        ).hexdigest()
        assert written_receipt["reserved_fields_source"]["sha256"] == source_digest
        assert written_receipt["reserved_fields_source"]["schema"] == (
            "TRACK1-HERMES-COLD-START-RESERVED/1"
        )
        envelope_body = {
            k: v for k, v in envelope.items() if k != "envelope_digest"
        }
        assert envelope["envelope_digest"] == _digest(envelope_body)
        assert written_receipt["files"][0]["path"] == "envelope.json"
        assert written_receipt["files"][0]["sha256"] == "sha256:" + hashlib.sha256(
            (unit_dir / "envelope.json").read_bytes()
        ).hexdigest()
    finally:
        shutil.rmtree(unit_dir, ignore_errors=True)


def test_hermes_cold_start_drill_refuses_writes_outside_drill_dir():
    outside = hermes_mod.SEGMENT2_ROOT / ("escape-" + uuid.uuid4().hex)
    with pytest.raises(hermes_mod.HermesDrillWriteScopeError):
        hermes_mod.run_drill(out_dir=outside)
    assert not outside.exists()


def test_hermes_cold_start_drill_tool_has_no_external_process_surface():
    source = TOOL_PATH.read_text(encoding="utf-8")
    for forbidden in (
        "subprocess", "Popen", "os.system", "socket", "requests", "httpx",
        "urllib", "pty", "shell=True",
    ):
        assert forbidden not in source
    public_functions = {
        name for name in dir(hermes_mod)
        if not name.startswith("_")
        and callable(getattr(hermes_mod, name))
        and getattr(getattr(hermes_mod, name), "__module__", None) == hermes_mod.__name__
    }
    assert "run_drill" in public_functions
    assert "build_envelope" in public_functions
    # Only drill-dir artifacts are ever opened for write.
    assert 'envelope.json' in source and 'receipt.json' in source


def test_hermes_cold_start_drill_actual_cli_run_produces_receipt(tmp_path):
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONUTF8"] = "1"
    env["HERMES_DRILL_TEST_MODE"] = "1"
    drill_dir = tmp_path / "hermes-cold-start"
    proc = subprocess.run(
        [sys.executable, "-B", str(TOOL_PATH), "--out-dir", str(drill_dir)],
        cwd=str(SEGMENT2),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    files = sorted(p.name for p in drill_dir.iterdir() if p.is_file())
    assert files == ["envelope.json", "receipt.json"]
    envelope = json.loads((drill_dir / "envelope.json").read_text(encoding="utf-8"))
    receipt = json.loads((drill_dir / "receipt.json").read_text(encoding="utf-8"))
    assert receipt["ok"] is True
    assert receipt["production_authority"] is False
    assert receipt["migration_triggered"] is False
    assert receipt["takeover_effective"] is False
    assert receipt["claim_ceiling"] == "TEST_ENV_ONLY"
    assert receipt["authority_scope"] == "NON_PRODUCTION_READ_ONLY_DRILL_ONLY"
    assert receipt["envelope_digest"] == envelope["envelope_digest"]
    assert envelope["mode"] == "READ_ONLY_COLD_START_DRILL"
    assert envelope["host_kind"] == "hermes"
    _assert_no_raw_token_shapes(envelope)
    _assert_no_raw_token_shapes(receipt)
    summary = json.loads(proc.stdout.strip().splitlines()[-1])
    assert summary["ok"] is True
    assert summary["production_authority"] is False
    assert summary["claim_ceiling"] == "TEST_ENV_ONLY"
