# -*- coding: utf-8 -*-
"""WP-07 tests: read-only SPFR BoardView + stdlib CLI (AMBP v1.0 §9, AC-15, F26/F27).

Run from gen2 root with PYTHONPATH=gen2 (imports `from board...` / `from cli...`).
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from board.contracts.common import BoardRefusal, save_json, sha256_text
from board.contracts.models import validate_board_draft
from board.events import EventStore
from board.projection import (
    GROUP_LABELS,
    build_projection,
    delete_projection,
    load_projection,
    projection_digest,
    save_projection,
    verify_projection,
)
from board.view import (
    FORBIDDEN_API_METHODS,
    FORBIDDEN_VIEW_KEYS,
    OWNER_ACTIONS,
    BoardViewAPI,
    build_board_view,
    validate_view_contract,
)
from cli.board_cli import build_parser, main

GEN2_ROOT = Path(__file__).resolve().parents[1]
BOARD_ID = "BOARD-WP07-TEST"
HEX64_A = "a" * 64
HEX64_B = "b" * 64
HEX64_C = "c" * 64


def _card(
    card_id: str,
    *,
    card_type: str = "WORK",
    title: str | None = None,
    outcome: str | None = None,
    depends_on: list[str] | None = None,
    write_scope: list[str] | None = None,
    authorization_shape: str = "AUTO_WITHIN_POLICY",
    risk_tier: str = "LOW",
    independence_requirement: str = "AUTO_ORACLE",
    gate_ref: str | None = None,
    oracle_kind: str = "pytest",
    oracle_command: str | None = None,
    oracle_expected: str = "exit 0",
) -> dict:
    quote = f"owner intent for {card_id}"
    card = {
        "card_id": card_id,
        "board_id": BOARD_ID,
        "contract_version": "1.0.0",
        "card_type": card_type,
        "title": title or f"Card {card_id}",
        "outcome": outcome or f"verifiable outcome for {card_id}",
        "intent_refs": [{
            "atom_id": "A-1",
            "quote": quote,
            "quote_digest": sha256_text(quote),
            "source_locator": "owner-directive-2026-12-29",
        }],
        "research_refs": ["RB-001"],
        "depends_on": list(depends_on or []),
        "write_scope": list(write_scope or []),
        "forbidden_scope": ["outside-gen2"],
        "authorization_shape": authorization_shape,
        "budget": {"unit": "attempts", "limit": 2, "reserve": 1},
        "acceptance_contract": {
            "outputs": [f"evidence-{card_id}"],
            "oracle": {
                "kind": oracle_kind,
                "command": oracle_command or f"pytest -q tests/{card_id}",
                "expected": oracle_expected,
            },
            "negative_controls": ["tampered_artifact_must_fail"],
            "sample": 1,
            "freshness": "run-local",
            "evidence_required": True,
        },
        "risk_tier": risk_tier,
        "independence_requirement": independence_requirement,
        "stop_conditions": ["owner_stop"],
        "max_attempts": 2,
        "deadline": "2027-01-01T00:00:00Z",
        "rollback_plan": "revert derived files only",
        "priority": 1,
    }
    if gate_ref is not None:
        card["gate_ref"] = gate_ref
    return card


def _manifest() -> dict:
    return {
        "board_id": BOARD_ID,
        "owner_acceptance": "PAVE-DECISION-RECORD/1",
        "domain_policy_pack": {
            "id": "domain-policy-core6/1",
            "version": "1.0.0",
            "digest": HEX64_A,
        },
        "true_gate_table": [{
            "gate_id": "G-1",
            "action_class": "credential_or_permission",
            "scope": "gen2/tests",
            "owner_action": "accept_or_reject_gate_fresh",
        }],
        "shadow_exit_policy": {"policy_id": "SHADOW-BOARD/1", "digest": HEX64_B},
    }


def _draft() -> dict:
    gate = _card(
        "G-1",
        card_type="TRUE_GATE",
        title="Gate: credential change",
        outcome="fresh owner gate decision recorded",
        write_scope=[],
        authorization_shape="READ_ONLY",
        risk_tier="HIGH",
        independence_requirement="OWNER",
        oracle_kind="gate_receipt_check",
        oracle_command="check_gate_receipt G-1",
        oracle_expected="OWNER_PRINCIPAL fresh ACCEPT",
    )
    c1 = _card(
        "C-1",
        title="Research note",
        outcome="research note exists in gen2",
        write_scope=["gen2/tests/c1/**"],
        risk_tier="LOW",
        independence_requirement="AUTO_ORACLE",
    )
    c2 = _card(
        "C-2",
        title="Apply gated change",
        outcome="change applied only after fresh gate",
        depends_on=["C-1"],
        write_scope=["gen2/tests/c2/**"],
        authorization_shape="GATE_REQUIRED",
        risk_tier="HIGH",
        independence_requirement="FRESH_SAME_MODEL_BOUNDED",
        gate_ref="G-1",
    )
    return {
        "board_id": BOARD_ID,
        "cards": [c1, c2, gate],
        "manifest": _manifest(),
        "shadow_criteria": {"min_samples": 30, "max_unknown_rate": 0.0},
    }


def _seed_store(tmp_path: Path, name: str = "events.jsonl") -> EventStore:
    store = EventStore(tmp_path / name)
    store.append(
        BOARD_ID, "BOARD_DRAFTED", "COMPILER", "compiler-1",
        {"draft": _draft()}, scope="FORMAL",
    )
    store.append(
        BOARD_ID, "BOARD_AUDITED", "AUDITOR", "auditor-1",
        {"audit_version": "board.audit@v1", "ok": True}, scope="FORMAL",
    )
    store.append(
        BOARD_ID, "BOARD_ACCEPTED", "OWNER_PRINCIPAL", "owner-1",
        {"scope": "FORMAL", "decision": "ACCEPT"}, scope="FORMAL",
    )
    return store


def _walk_keys(obj, path: str = "$"):
    if isinstance(obj, dict):
        for key, value in obj.items():
            child = f"{path}.{key}"
            yield str(key).strip().lower(), child
            yield from _walk_keys(value, child)
    elif isinstance(obj, list):
        for index, value in enumerate(obj):
            yield from _walk_keys(value, f"{path}[{index}]")


def _forbidden_paths(obj) -> list[str]:
    return [path for key, path in _walk_keys(obj) if key in FORBIDDEN_VIEW_KEYS]


def _run(argv: list[str], capsys) -> tuple[int, str, str]:
    code = main(argv)
    captured = capsys.readouterr()
    return code, captured.out, captured.err


@pytest.fixture
def seeded(tmp_path: Path):
    store = _seed_store(tmp_path)
    return store, store.events(BOARD_ID), store.path


# ---------------------------------------------------------------------------
# Sample validity
# ---------------------------------------------------------------------------

def test_sample_draft_passes_board_draft_validation():
    assert validate_board_draft(_draft()) == []


# ---------------------------------------------------------------------------
# View: derived solely from events
# ---------------------------------------------------------------------------

def test_view_derived_only_from_events(seeded):
    store, events, _events_path = seeded
    view = build_board_view(events)
    proj = build_projection(events)

    assert view["derived"] is True
    assert view["authoritative"] is False
    assert view["board_id"] == BOARD_ID
    assert view["board_state"] == "ACTIVE"
    assert view["last_seq"] == len(events) == 3
    assert view["claim_ceiling"] == "TEST_ENV_ONLY"
    assert view["event_root_digest"] == store.event_root_digest(BOARD_ID)
    assert view["projection_digest"] == proj["projection_digest"] == projection_digest(proj)

    assert set(view["group_counts"]) == set(GROUP_LABELS)
    assert sum(view["group_counts"].values()) == len(view["cards"]) == 3
    assert view["group_counts"]["READY"] == 1
    assert view["group_counts"]["WAITING_OWNER_GATE"] == 2
    assert all(v == 0 for g, v in view["group_counts"].items()
               if g not in ("READY", "WAITING_OWNER_GATE"))

    assert [r["card_id"] for r in view["ready_set"]] == ["C-1"]
    assert view["gate_queue"] == ["G-1"]
    assert view["owner_actions"] == list(OWNER_ACTIONS)
    assert view["owner_actions"] == [
        "accept_or_reject_board_draft",
        "accept_or_reject_gate_fresh",
        "stop_board",
        "accept_or_reject_revision",
    ]

    cards = {c["card_id"]: c for c in view["cards"]}
    assert set(cards) == {"C-1", "C-2", "G-1"}
    required_card_keys = {
        "card_id", "card_type", "title", "outcome", "state", "group", "depends_on",
        "write_scope", "authorization_shape", "risk_tier", "independence_requirement",
        "oracle_status", "evidence", "freshness", "last_seq", "gate", "reconciler",
        "independence_label", "findings",
    }
    for card in cards.values():
        assert required_card_keys <= set(card)

    c1 = cards["C-1"]
    assert c1["state"] == "READY"
    assert c1["group"] == "READY"
    assert c1["write_scope"] == ["gen2/tests/c1/**"]
    assert c1["risk_tier"] == "LOW"
    assert c1["independence_requirement"] == "AUTO_ORACLE"
    assert c1["independence_label"] == "AUTO_ORACLE"
    assert c1["reconciler"] is None
    assert c1["oracle_status"] == {
        "declared": True,
        "kind": "pytest",
        "command": "pytest -q tests/C-1",
        "expected": "exit 0",
    }
    assert c1["evidence"] is None
    assert c1["freshness"] is None
    assert c1["findings"] == []
    assert c1["gate"] is None

    g1 = cards["G-1"]
    assert g1["card_type"] == "TRUE_GATE"
    assert g1["group"] == "WAITING_OWNER_GATE"
    assert g1["oracle_status"]["kind"] == "gate_receipt_check"
    assert g1["write_scope"] == []
    assert g1["authorization_shape"] == "READ_ONLY"

    c2 = cards["C-2"]
    assert c2["depends_on"] == ["C-1"]
    assert c2["group"] == "WAITING_OWNER_GATE"
    assert c2["authorization_shape"] == "GATE_REQUIRED"
    assert c2["risk_tier"] == "HIGH"

    # Valid explicit projection (same events) yields the exact same view.
    assert build_board_view(events, proj) == view

    assert validate_view_contract(view) == []
    assert _forbidden_paths(view) == []


# ---------------------------------------------------------------------------
# Delete / rebuild projection: same digest, view unchanged
# ---------------------------------------------------------------------------

def test_delete_rebuild_projection_digest_equal_and_view_unchanged(seeded, tmp_path: Path):
    _store, events, _events_path = seeded
    proj_path = tmp_path / "derived" / "board-projection.json"

    proj1 = build_projection(events)
    save_projection(proj1, proj_path)
    view1 = build_board_view(events, proj1)
    assert proj_path.exists()

    assert delete_projection(proj_path) is True
    assert not proj_path.exists()
    assert delete_projection(proj_path) is False

    proj2 = build_projection(events)
    assert proj2["projection_digest"] == proj1["projection_digest"]
    save_projection(proj2, proj_path)
    stored = load_projection(proj_path)
    assert stored["projection_digest"] == proj1["projection_digest"]
    assert verify_projection(events, proj_path)["ok"] is True

    view2 = build_board_view(events, stored)
    assert view2 == view1
    assert view2["projection_digest"] == view1["projection_digest"]
    assert view2 == build_board_view(events)


# ---------------------------------------------------------------------------
# Tampered projection detected; view still shows true state
# ---------------------------------------------------------------------------

def test_tampered_projection_detected_and_view_shows_true_state(seeded, tmp_path: Path):
    _store, events, _events_path = seeded
    true_view = build_board_view(events)
    proj_path = tmp_path / "board-projection.json"
    save_projection(build_projection(events), proj_path)

    # (a) naive tamper: edit card state without recomputing the digest.
    tampered = load_projection(proj_path)
    tampered["cards"]["C-1"]["state"] = "ACCEPTED"
    tampered["cards"]["C-1"]["group"] = "ACCEPTED"
    save_json(proj_path, tampered)

    res = verify_projection(events, proj_path)
    assert res["ok"] is False
    assert res["stored_self_consistent"] is False

    view = build_board_view(events, tampered)
    assert view == true_view
    c1 = {c["card_id"]: c for c in view["cards"]}["C-1"]
    assert c1["state"] == "READY"
    assert c1["group"] == "READY"
    assert view["group_counts"]["ACCEPTED"] == 0
    assert validate_view_contract(view) == []

    # The API also refuses to adopt a tampered projection.
    api = BoardViewAPI(events, projection=tampered)
    assert api.card("C-1")["state"] == "READY"
    assert api.get_view() == true_view

    # (b) forged tamper: attacker also recomputes the digest to look consistent.
    forged = copy.deepcopy(tampered)
    forged["projection_digest"] = projection_digest(forged)
    save_json(proj_path, forged)
    res2 = verify_projection(events, proj_path)
    assert res2["ok"] is False
    assert res2["stored_self_consistent"] is True
    assert res2["same_as_rebuild"] is False
    assert res2["stale_or_tampered"] is True

    view_forged = build_board_view(events, forged)
    assert view_forged == true_view
    assert {c["card_id"]: c for c in view_forged["cards"]}["C-1"]["state"] == "READY"


# ---------------------------------------------------------------------------
# Forbidden field / owner-action injection refused
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("key", [
    "percent", "percentage", "progress_percent", "eta",
    "manual_done", "set_done", "accepted_by_human",
])
def test_forbidden_top_level_field_injection_flagged(seeded, key):
    _store, events, _events_path = seeded
    view = build_board_view(events)
    bad = copy.deepcopy(view)
    bad[key] = 1
    violations = validate_view_contract(bad)
    assert violations
    assert any(key in v for v in violations)


def test_forbidden_nested_field_injection_flagged(seeded):
    _store, events, _events_path = seeded
    view = build_board_view(events)

    bad_card = copy.deepcopy(view)
    bad_card["cards"][0]["percent"] = 50
    violations = validate_view_contract(bad_card)
    assert any("percent" in v for v in violations)

    bad_oracle = copy.deepcopy(view)
    bad_oracle["cards"][0]["oracle_status"]["eta"] = "soon"
    assert any("eta" in v for v in validate_view_contract(bad_oracle))

    bad_deep = copy.deepcopy(view)
    bad_deep["cards"][0]["extra"] = {"nested": {"progress_percent": 10}}
    assert any("progress_percent" in v for v in validate_view_contract(bad_deep))

    bad_ready = copy.deepcopy(view)
    bad_ready["ready_set"][0]["manual_done"] = True
    assert any("manual_done" in v for v in validate_view_contract(bad_ready))

    assert validate_view_contract(view) == []


@pytest.mark.parametrize("action", ["mark_done", "set_accepted", "set_done", "manual_complete", "set_percent"])
def test_forbidden_owner_action_injection_flagged(seeded, action):
    _store, events, _events_path = seeded
    view = build_board_view(events)
    bad = copy.deepcopy(view)
    bad["owner_actions"].append(action)
    violations = validate_view_contract(bad)
    assert any(action in v for v in violations)
    bad_only = copy.deepcopy(view)
    bad_only["owner_actions"] = [action]
    assert any(action in v for v in validate_view_contract(bad_only))


def test_poisoned_projection_cannot_inject_fields_into_view(seeded):
    _store, events, _events_path = seeded
    true_view = build_board_view(events)
    poisoned = copy.deepcopy(build_projection(events))
    poisoned["percent"] = 100
    poisoned["cards"]["C-1"]["progress_percent"] = 90
    poisoned["projection_digest"] = projection_digest(poisoned)
    view = build_board_view(events, poisoned)
    assert view == true_view
    assert validate_view_contract(view) == []
    assert _forbidden_paths(view) == []


# ---------------------------------------------------------------------------
# Evidence binding summary + freshness
# ---------------------------------------------------------------------------

def test_view_evidence_binding_summary_and_freshness(tmp_path: Path):
    store = _seed_store(tmp_path)
    store.append(
        BOARD_ID, "EVIDENCE_BOUND", "PAVE", "evidence-service",
        {
            "binding_id": "EB-0001-deadbeef",
            "binding_digest": "d" * 64,
            "card_id": "C-1",
            "subject_digest": "e" * 64,
            "oracle_id": "oracle-pytest",
            "oracle_version": "1.0.0",
            "tool_versions": {"pytest": "8.0.0"},
            "source_as_of": "2026-12-29T00:00:00Z",
            "ttl_seconds": 3600,
        },
        card_id="C-1", scope="SHADOW",
    )
    events = store.events(BOARD_ID)
    view = build_board_view(events)
    cards = {c["card_id"]: c for c in view["cards"]}
    c1 = cards["C-1"]
    assert c1["evidence"]["binding_id"] == "EB-0001-deadbeef"
    assert c1["evidence"]["binding_digest"] == "d" * 64
    assert c1["evidence"]["subject_digest"] == "e" * 64
    assert c1["evidence"]["oracle_id"] == "oracle-pytest"
    assert c1["evidence"]["oracle_version"] == "1.0.0"
    assert c1["evidence"]["tool_versions"] == {"pytest": "8.0.0"}
    assert c1["freshness"] == {
        "source_as_of": "2026-12-29T00:00:00Z",
        "ttl_seconds": 3600,
    }
    assert cards["C-2"]["evidence"] is None
    assert cards["C-2"]["freshness"] is None
    assert validate_view_contract(view) == []
    assert _forbidden_paths(view) == []


# ---------------------------------------------------------------------------
# BoardViewAPI read-only contract
# ---------------------------------------------------------------------------

def test_board_view_api_read_only_methods_and_forbidden_mutators(seeded):
    store, events, events_path = seeded
    before_bytes = events_path.read_bytes()
    api = BoardViewAPI(store)
    view = api.get_view()

    assert view == build_board_view(events)
    assert api.card("C-1")["card_id"] == "C-1"
    assert api.card("C-1")["title"] == "Research note"
    assert api.ready() == view["ready_set"]
    assert api.gate_queue() == ["G-1"]
    assert api.owner_actions() == list(OWNER_ACTIONS)

    with pytest.raises(BoardRefusal) as excinfo:
        api.card("NO-SUCH-CARD")
    assert excinfo.value.code == "CARD_NOT_FOUND"

    # Returned structures are copies: mutating them cannot alter the read-only view.
    mutated = api.get_view()
    mutated["cards"].clear()
    mutated["owner_actions"].append("mark_done")
    assert api.get_view() == build_board_view(events)
    card_copy = api.card("C-1")
    card_copy["state"] = "ACCEPTED"
    assert api.card("C-1")["state"] == "READY"

    for method in FORBIDDEN_API_METHODS:
        with pytest.raises(BoardRefusal) as excinfo:
            getattr(api, method)("C-1")
        assert excinfo.value.code == "VIEW_READ_ONLY_FORBIDDEN"
        assert excinfo.value.phase == "view"

    for method in ("set_done", "mark_accepted", "set_percent", "manual_complete"):
        with pytest.raises(BoardRefusal) as excinfo:
            getattr(api, method)()
        assert excinfo.value.code == "VIEW_READ_ONLY_FORBIDDEN"

    # The API never writes events.
    assert events_path.read_bytes() == before_bytes
    assert store.verify_chain(BOARD_ID)["ok"] is True
    assert len(store.events(BOARD_ID)) == len(events)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def test_cli_view_table_and_json(seeded, capsys):
    _store, events, events_path = seeded
    before = events_path.read_bytes()

    code, out, err = _run(["view", "--events", str(events_path)], capsys)
    assert code == 0
    assert err == ""
    assert BOARD_ID in out
    assert "C-1" in out and "C-2" in out and "G-1" in out
    assert "READY" in out and "WAITING_OWNER_GATE" in out
    assert "TEST_ENV_ONLY" in out
    assert "%" not in out

    code, out, err = _run(["view", "--events", str(events_path), "--json"], capsys)
    assert code == 0
    data = json.loads(out)
    assert data == build_board_view(events)
    assert validate_view_contract(data) == []
    assert _forbidden_paths(data) == []
    assert "%" not in out
    assert events_path.read_bytes() == before


def test_cli_ready(seeded, capsys):
    _store, events, events_path = seeded
    code, out, err = _run(["ready", "--events", str(events_path)], capsys)
    assert code == 0
    assert "C-1" in out
    assert "%" not in out

    code, out, err = _run(["ready", "--events", str(events_path), "--json"], capsys)
    assert code == 0
    ready = json.loads(out)
    assert [r["card_id"] for r in ready] == ["C-1"]
    assert ready == build_board_view(events)["ready_set"]
    assert _forbidden_paths(ready) == []


def test_cli_project_and_verify(seeded, tmp_path: Path, capsys):
    _store, events, events_path = seeded
    before = events_path.read_bytes()
    out_path = tmp_path / "out" / "projection.json"

    code, out, err = _run(
        ["project", "--events", str(events_path), "--out", str(out_path)], capsys)
    assert code == 0
    summary = json.loads(out)
    assert summary["ok"] is True
    assert summary["board_id"] == BOARD_ID
    assert out_path.exists()
    stored = load_projection(out_path)
    assert stored["projection_digest"] == build_projection(events)["projection_digest"]

    code, out, err = _run(
        ["verify", "--events", str(events_path), "--projection", str(out_path)], capsys)
    assert code == 0
    result = json.loads(out)
    assert result["ok"] is True
    assert result["same_as_rebuild"] is True
    assert result["stale_or_tampered"] is False

    # Tamper stored projection on disk -> verify exits nonzero and reports it.
    tampered = load_projection(out_path)
    tampered["cards"]["C-1"]["state"] = "ACCEPTED"
    save_json(out_path, tampered)
    code, out, err = _run(
        ["verify", "--events", str(events_path), "--projection", str(out_path)], capsys)
    assert code != 0
    result = json.loads(out)
    assert result["ok"] is False
    assert result["stored_self_consistent"] is False

    # Missing projection file -> nonzero, fail-closed.
    code, out, err = _run(
        ["verify", "--events", str(events_path), "--projection", str(tmp_path / "missing.json")],
        capsys)
    assert code != 0
    assert json.loads(out)["ok"] is False

    # Corrupt projection file -> nonzero, fail-closed (no traceback).
    corrupt = tmp_path / "corrupt.json"
    corrupt.write_text("{not valid json", encoding="utf-8")
    code, out, err = _run(
        ["verify", "--events", str(events_path), "--projection", str(corrupt)], capsys)
    assert code != 0
    assert out == ""
    assert "error:" in err

    # CLI never modifies the events log.
    assert events_path.read_bytes() == before


def test_cli_exposes_no_manual_done_or_percent_commands():
    parser = build_parser()
    sub_actions = [a for a in parser._actions if isinstance(a, argparse._SubParsersAction)]
    assert len(sub_actions) == 1
    choices = set(sub_actions[0].choices)
    assert choices == {"view", "ready", "project", "verify"}
    for forbidden in ("mark-done", "manual-complete", "set-accepted", "set-percent",
                      "percent", "complete", "done", "accept"):
        assert forbidden not in choices


@pytest.mark.parametrize("argv", [
    ["mark-done", "--events", "EVENTS"],
    ["manual-complete", "--events", "EVENTS"],
    ["set-accepted", "--events", "EVENTS"],
    ["set-percent", "--events", "EVENTS", "--percent", "50"],
    ["complete", "--events", "EVENTS"],
    ["frobnicate"],
    [],
])
def test_cli_unknown_and_manual_commands_return_nonzero(argv, seeded, capsys):
    _store, _events, events_path = seeded
    args = [str(events_path) if a == "EVENTS" else a for a in argv]
    code, out, err = _run(args, capsys)
    assert code != 0
    assert out == ""
    assert err.strip() != ""


def test_cli_unknown_flag_and_missing_events_file_return_nonzero(seeded, tmp_path: Path, capsys):
    _store, _events, events_path = seeded
    code, out, err = _run(
        ["view", "--events", str(events_path), "--percent", "50"], capsys)
    assert code != 0
    assert out == ""

    code, out, err = _run(
        ["view", "--events", str(tmp_path / "does-not-exist.jsonl")], capsys)
    assert code != 0
    assert out == ""
    assert "not found" in err

    code, out, err = _run(["project", "--events", str(events_path)], capsys)
    assert code != 0


def test_cli_subprocess_view_json_and_unknown_command(seeded):
    _store, events, events_path = seeded
    env = dict(os.environ)
    env["PYTHONPATH"] = str(GEN2_ROOT)
    env["PYTHONDONTWRITEBYTECODE"] = "1"

    proc = subprocess.run(
        [sys.executable, "-B", "-m", "cli.board_cli",
         "view", "--events", str(events_path), "--json"],
        capture_output=True, text=True, cwd=str(GEN2_ROOT), env=env, timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    data = json.loads(proc.stdout)
    assert data == build_board_view(events)
    assert _forbidden_paths(data) == []

    bad = subprocess.run(
        [sys.executable, "-B", "-m", "cli.board_cli",
         "mark-done", "--events", str(events_path)],
        capture_output=True, text=True, cwd=str(GEN2_ROOT), env=env, timeout=60,
    )
    assert bad.returncode != 0
    assert bad.stdout == ""
