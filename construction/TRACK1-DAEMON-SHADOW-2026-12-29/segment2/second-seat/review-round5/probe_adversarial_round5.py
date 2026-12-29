"""Round 5 second-seat independent adversarial probes.

Covers the original TRACK1-DAEMON-S2 baseline plus the Owner 2026-12-29 MVP mode.
All mutations happen inside tempfile.TemporaryDirectory(); the reviewed tree is read-only.
"""
from __future__ import annotations

import argparse
import contextlib
import copy
import hashlib
import importlib.util
import io
import json
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
TOOLS = ROOT / "tools"
for _p in (SRC, TOOLS):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from courier2.activation_gate import (  # noqa: E402
    ActivationGate, COMPOSITE, NARROW, PINNED_CRITERIA_SHA256,
    PINNED_PC_SLEEP_REGISTRY_SHA256, enforce_events_in_window,
    enforce_state_snapshot, evaluate_shadow_window, load_sleep_declarations,
    reconcile_health_ok, seal_shadow_metrics, shadow_metrics_from_journal,
    verify_card_conditions,
)
from courier2.approval import ApprovalBoundary  # noqa: E402
from courier2.canary import (  # noqa: E402
    BucketOwnershipRegistry, DENOMINATOR_ACCOUNT_OWNER, DENOMINATOR_CURRENT,
    DENOMINATOR_TARGET, DenominatorMutationDenied, DenominatorRef,
    authoritative_denominator, claim_denominator_account, current_denominator,
    denominator_owner, evaluate_canary_on_courier_subset, mutate_denominator,
    target_denominator,
)
from courier2.dispatch import (  # noqa: E402
    DispatchBroker, DispatchWhitelist, EVIDENCE_KIND_BY_SEAT,
    EvidenceCrossClaimError, SEAT_FAKE, SEAT_REAL_ISOLATED, SEAT_REAL_MVP,
    STATUS_DISPATCHED, STATUS_REJECTED_WHITELIST, WhitelistViolation,
    compute_idempotency_key, is_real_dispatch_evidence,
    require_real_dispatch_evidence, validate_dispatch_evidence,
)
from courier2.journal import Journal, JournalPayloadRejected  # noqa: E402
from courier2.mvp import (  # noqa: E402
    MvpModeController, MvpValidationError, REPLY_STATUSES, SCHEDULE_ACTIONS,
    SCHEDULE_TO_BOARD_STATUS, board_projection, load_mvp_config,
    mvp_journal_summary, open_mvp_work_orders, reconcile_mvp,
    record_board_card_created, record_board_update, record_owner_approval,
    record_reply_received, record_schedule_update, record_seat_started,
    verify_owner_approval,
)
from courier2.tailscale import ServeIdentityAuthorizer  # noqa: E402
from courier2.util import (  # noqa: E402
    atomic_write_json, canonical_json, file_sha256, parse_utc, read_json,
    sha256_prefixed,
)

PROBE_REF = "second-seat/review-round5/probe_adversarial_round5.py"
NOW = datetime(2026, 12, 29, 12, 45, 0, tzinfo=timezone.utc)
START73 = NOW - timedelta(hours=73)
TICKET = "TRACK1-DAEMON-S2-2026-12-29"
REAL_CRITERIA = read_json(ROOT / "config" / "activation-criteria.json")
MVP_CFG = load_mvp_config(ROOT)
CASES: list[dict[str, Any]] = []


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def add_case(case_id: str, target: str, finding_ref: str, inp: Any,
             expectation: str, expected_reject: bool, rejected: bool,
             observed: Any, evidence: str, category: str,
             expectation_met: bool | None = None) -> None:
    if expectation_met is None:
        expectation_met = (bool(rejected) == bool(expected_reject))
    CASES.append({
        "id": case_id,
        "description": target,
        "target": target,
        "finding_ref": finding_ref,
        "input": inp,
        "expectation": expectation,
        "expected_reject": bool(expected_reject),
        "rejected": bool(rejected),
        "expectation_met": bool(expectation_met),
        "observed": observed,
        "evidence": evidence,
        "probe_ref": PROBE_REF,
        "category": category,
    })


def tree_snapshot():
    rows = []
    for p in sorted(ROOT.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(ROOT).as_posix()
        if rel.split("/", 1)[0] in {"second-seat", "tmp", "seal", ".pytest_cache"}:
            continue
        if "/__pycache__/" in "/" + rel or rel.endswith((".pyc", ".pyo")):
            continue
        raw = p.read_bytes()
        rows.append((rel, len(raw), hashlib.sha256(raw).hexdigest()))
    digest = "sha256:" + hashlib.sha256(
        json.dumps(rows, ensure_ascii=False, separators=(",", ":")).encode()
    ).hexdigest()
    return rows, digest


class Headers:
    def __init__(self, values: dict[str, str]):
        self.values = {k.lower(): v for k, v in values.items()}

    def get(self, key: str, default: Any = None) -> Any:
        return self.values.get(key.lower(), default)

    def items(self):
        return self.values.items()


def mk_shadow(start: datetime, now: datetime, *, n: int = 60,
              heartbeats: bool = True, single_heartbeat: bool = False,
              declared_pc_sleep: list[dict[str, Any]] | None = None):
    events = [{
        "work_order_id": f"WO-R5-{i:03d}",
        "observed": True,
        "misclassified": False,
        "synthetic": False,
        "source": "ORCA_RECONCILIATION",
        "ts_utc": iso(now),
    } for i in range(n)]
    samples = []
    if single_heartbeat:
        samples.append({"ts_utc": iso(start), "interval_seconds": 300.0})
    elif heartbeats:
        total = max(0, int((now - start).total_seconds()))
        for sec in range(0, total + 1, 300):
            samples.append({
                "ts_utc": iso(min(start + timedelta(seconds=sec), now)),
                "interval_seconds": 300.0,
            })
    return {
        "expected_events": events,
        "heartbeat_samples": samples,
        "declared_pc_sleep": list(declared_pc_sleep or []),
        "unresolved_escalations": [],
    }


def mk_tailscale(now: datetime):
    stamp = iso(now)
    dns = "muse-r5.tail.ts.net"
    return {
        "checked_at_utc": stamp,
        "local_status": {
            "BackendState": "Running", "HaveNodeKey": True,
            "Self": {"Online": True, "DNSName": dns},
        },
        "serve": {
            "checked_at_utc": stamp, "config_present": True,
            "target": "http://127.0.0.1:18766", "cert_ready": True,
            "magicdns_name": dns, "funnel_enabled": False,
        },
        "muse_https": {
            "checked_at_utc": stamp, "checked_from": "MUSE",
            "url": f"https://{dns}/status", "tls_verified": True,
            "https_ok": True, "status_code": 200,
        },
        "auth_matrix": {
            "checked_at_utc": stamp, "serve_injected_header_used_only": True,
            "loopback_alone_rejected": True, "host_header_rejected": True,
            "positives": {"allowlisted_identity_and_valid_token": {"accepted": True}},
            "negatives": {
                "forged_header": {"rejected": True}, "no_token": {"rejected": True},
                "wrong_token": {"rejected": True},
                "non_allowlist": {"rejected": True},
                "empty_allowlist": {"rejected": True},
            },
        },
        "owner_action_required": False, "owner_actions": [],
    }


def mk_reconciler(now: datetime):
    body = {
        "schema": "TRACK1-S2-RECONCILER-OUTPUT/1",
        "expected_count": 60, "observed_count": 60,
        "dropped_count": 0, "misclassification_count": 0,
        "generated_at_utc": iso(now),
    }
    body["output_digest"] = sha256_prefixed(canonical_json(body))
    return body


def fixture(td: Path, *, forged_sleep_registry: bool = False):
    (td / "config").mkdir(parents=True, exist_ok=True)
    (td / "evidence").mkdir(parents=True, exist_ok=True)
    (td / "state").mkdir(parents=True, exist_ok=True)
    crit = copy.deepcopy(REAL_CRITERIA)
    crit["shadow_window"]["start_utc"] = iso(START73)
    aes, c20 = td / "aes", td / "c20"
    stamp = iso(NOW)
    files = {
        aes / "evidence/install-refresh-2026-12-29/INSTALL-REFRESH-RECEIPT.json": {
            "ok": True,
            "baseline": {"subject_digest": "34feeb09f03c9338ed221baa619ba7d44f4f0b9c9847892450fb4b195ee4afb1"},
            "fresh_session_smoke": {"ok": True}, "rollback_point": {"ok": True},
            "created_at_utc": stamp},
        aes / "evidence/install-refresh-2026-12-29/CACHE-FINGERPRINT-VERIFY.json": {
            "ok": True, "created_at_utc": stamp},
        aes / "evidence/install-refresh-2026-12-29/SEAT2-MOUNT-REFRESH.json": {
            "ok": True, "created_at_utc": stamp},
        c20 / "guardrails/VERIFICATION-RESULT-FINAL.json": {
            "ok": True, "generated_at_utc": stamp},
        c20 / "labels/LABEL-STATE.json": {
            "state": "REFERENCE_QUALIFIED_ACTIVE", "promotion_applied": True,
            "runtime_consumption_allowed": False, "updated_at_utc": stamp},
        c20 / "acceptance/OWNER-ACCEPTANCE-AMENDMENT.json": {
            "promotion_applied": True, "generated_at_utc": stamp},
        c20 / "ledger/PROMOTION-ACCOUNT-RECEIPT.json": {
            "event_count": 3, "generated_at_utc": stamp},
    }
    for p, obj in files.items():
        atomic_write_json(p, obj)
    for c in crit["card28_conditions"]:
        c["sha256"] = file_sha256(aes / c["path"])
    for c in crit["card20_conditions"]:
        c["sha256"] = file_sha256(c20 / c["path"])
    atomic_write_json(td / "config" / "activation-criteria.json", crit)
    crit_sha = file_sha256(td / "config" / "activation-criteria.json")
    atomic_write_json(td / "evidence" / "00-SHARED-RECEIPT-OPENING.json",
                      {"event": {"payload": {"criteria_sha256": crit_sha}}})
    if forged_sleep_registry:
        atomic_write_json(td / "config" / "pc-sleep-declarations.json", {
            "entries": [{
                "declaration_ref": "R5-FORGED-SLEEP",
                "start_utc": iso(START73 + timedelta(seconds=300)),
                "end_utc": iso(NOW), "recorded": True, "recorded_by": "OWNER",
                "source": "DECLARED_PC_SLEEP",
                "recorded_at_utc": iso(NOW - timedelta(seconds=1)),
            }]})
    return {
        "root": td, "criteria": crit, "criteria_sha": crit_sha,
        "state_path": td / "state" / "activation-state.json",
        "shadow_metrics": seal_shadow_metrics(mk_shadow(START73, NOW),
                                              event_ids=["r5-fixture"]),
        "card_roots": {"AES_WORKSPACE": str(aes), "CARD20_ROOT": str(c20)},
        "tailscale_receipt": mk_tailscale(NOW),
        "reconciler_output": mk_reconciler(NOW),
    }


def make_gate(fx, *, journal=None, state_name="activation-state.json",
              notifier=None, reset_verifier=None):
    return ActivationGate(
        fx["root"], fx["criteria"], journal=journal,
        notifier=notifier,
        state_path=fx["root"] / "state" / state_name,
        expected_criteria_sha256=fx["criteria_sha"],
        reset_verifier=reset_verifier,
    )


def evaluate(gate, fx, **overrides):
    kwargs = {
        "shadow_metrics": fx["shadow_metrics"],
        "card_roots": fx["card_roots"],
        "tailscale_receipt": fx["tailscale_receipt"],
        "enforce_events": [],
        "reconciler_output": fx["reconciler_output"],
        "now": NOW,
        "enable_recheck_fn": lambda: [],
    }
    kwargs.update(overrides)
    return gate.evaluate(**kwargs)


def prepare_mvp_root(t: Path, *, copy_l1: bool = False) -> None:
    (t / "config").mkdir(parents=True, exist_ok=True)
    (t / "state").mkdir(parents=True, exist_ok=True)
    (t / "mvp" / "work").mkdir(parents=True, exist_ok=True)
    for name in ("mvp-mode.json", "dispatch-whitelist.json"):
        shutil.copyfile(ROOT / "config" / name, t / "config" / name)
    if copy_l1:
        shutil.copyfile(ROOT / "config" / "l1-interface.json", t / "config" / "l1-interface.json")


def mvp_order(
    wo: str = "WO-MVP-R5-001",
    card: str = "CARD-MVP-R5-001",
    aid: str = "OWNER-APPROVAL-R5-001",
    approved_at: str | None = None,
    **overrides: Any,
) -> dict[str, Any]:
    base: dict[str, Any] = {
        "ticket_id": TICKET,
        "work_order_id": wo,
        "category": "MVP_CODEX_RESEARCH_DOC",
        "target_seat": "seat_mvp_codex_01",
        "partition": "segment2/mvp/work",
        "spec_kind": "MVP_DOC_DELIVERABLE",
        "spec_hash": "sha256:" + "a" * 64,
        "paths": ["segment2/mvp/work/deliverable.md"],
        "mvp": True,
        "board_card_id": card,
        "owner_approved": True,
        "owner_approved_at": approved_at or iso(datetime.now(timezone.utc)),
        "owner_approval_id": aid,
    }
    base.update(overrides)
    try:
        base["idempotency_key"] = compute_idempotency_key(base)
    except Exception:
        pass
    return base


def approve_order(j: Journal, order: dict[str, Any], *, source: str = "owner",
                  **overrides: Any) -> dict[str, Any]:
    kwargs = {
        "work_order_id": order["work_order_id"],
        "spec_hash": order["spec_hash"],
        "board_card_id": order["board_card_id"],
        "owner_approval_id": order["owner_approval_id"],
        "owner_approved_at": order["owner_approved_at"],
        "owner_directive_ref": "OWNER-DIRECTIVE-R5",
        "source": source,
    }
    kwargs.update(overrides)
    return record_owner_approval(j, **kwargs)


def new_mvp_env(t: Path, *, enable: bool = True):
    prepare_mvp_root(t)
    j = Journal(t / "state" / "journal.sqlite")
    ctl = MvpModeController(t, journal=j, config=load_mvp_config(t))
    if enable:
        ctl.enable(owner_directive_ref="OWNER-DIRECTIVE-2026-12-29T20:05-MVP")
    return j, ctl


def load_courier_module():
    spec = importlib.util.spec_from_file_location(
        f"mvp_courier_r5_{uuid.uuid4().hex}", ROOT / "tools" / "mvp_courier.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def baseline_enforce_sleep_chain() -> None:
    def ef(name: str, payload: dict[str, Any], ts: str | None = iso(NOW)):
        return enforce_events_in_window(
            [{"event_type": name, "ts_utc": ts, "payload": payload}], NOW, REAL_CRITERIA)

    six = [
        ("R5-E01", "R3-03H", "CARD5_ENFORCE_MODE_ENABLED", {"full_enforce_enabled": False}),
        ("R5-E02", "R3-03I", "FULL_ENFORCE_ACTIVATED_EXIT_SHADOW", {"scope": "LOW_RISK_CANARY"}),
        ("R5-E03", "R3-03J", "CARD5_ENFORCE_MODE_ENABLED", {"mode": "CANARY"}),
        ("R5-E04", "R3-03K", "CARD5_ENFORCE_MODE_SWITCHED", {"to_mode": "FULL"}),
        ("R5-E05", "R3-03L", "CARD5_ENFORCE_MODE_CHANGED", {"mode": "FULL"}),
        ("R5-E06", "R3-03M", "ENFORCE_MODE_FULL", {}),
    ]
    for cid, r3ref, name, payload in six:
        r = ef(name, payload)
        add_case(cid, f"{r3ref} enforce detector repro", "R3-F-01",
                 f"{name} payload={payload!r}",
                 "must hit full-enforce concurrency window", True,
                 (not r["ok"]) and len(r["hits"]) >= 1,
                 {"ok": r["ok"], "hits": len(r["hits"])},
                 "enforce_events_in_window", "enforce_detector")

    forbidden = REAL_CRITERIA["enforce_concurrency"]["event_types_forbidden"]
    listed = {n: ef(n, {}) for n in forbidden}
    add_case("R5-E07", "criteria-listed forbidden enforce event names", "R3-F-01",
             "criteria event_types_forbidden", "all listed names hit", True,
             all((not r["ok"]) and len(r["hits"]) == 1 for r in listed.values()),
             {n: {"ok": r["ok"], "hits": len(r["hits"])} for n, r in listed.items()},
             "activation-criteria enforce_concurrency", "enforce_detector")

    r = ef("SOME_OPAQUE_R5_EVENT", {"full_enforce_enabled": True})
    add_case("R5-E08", "payload full_enforce_enabled=true", "R3-F-01",
             "opaque event with payload flag true", "must hit", True,
             (not r["ok"]) and len(r["hits"]) == 1,
             {"ok": r["ok"], "hits": len(r["hits"])},
             "explicit flag true", "enforce_detector")

    r_auth = ef("BOARD_CARD5_FULL_ENFORCE_CONDITIONAL_STANDING_AUTHORIZATION",
                {"full_enforce_enabled": False})
    r_prop = ef("CARD5_FULL_ENFORCE_PROPOSAL", {"full_enforce_enabled": False})
    r_canary = ef("T1S3_CANARY_ENFORCE_ACTIVATED_TEST_ENV_ONLY", {
        "canary_enforce_enabled": True, "full_enforce_enabled": False,
        "scope": "CANARY_ENFORCE_LOW_RISK_SUBSET"})
    controls_ok = (
        r_auth["ok"] and not r_auth["hits"]
        and r_prop["ok"] and not r_prop["hits"]
        and r_canary["ok"] and not r_canary["hits"]
    )
    add_case("R5-E09", "authorization/proposal/canary controls not false positives", "R3-F-01",
             "standing authorization, proposal, real canary activation record",
             "safe controls must not hit full-enforce window", False, not controls_ok,
             {"auth": len(r_auth["hits"]), "proposal": len(r_prop["hits"]),
              "canary": len(r_canary["hits"])},
             "enforce_events_in_window controls", "enforce_detector")

    r = ef("FULL_ENFORCE_ENABLED", {}, ts=None)
    add_case("R5-E10", "malformed timestamp fail-closed", "R3-F-01",
             "FULL_ENFORCE_ENABLED ts_utc=None",
             "must count as fail-closed hit", True,
             (not r["ok"]) and len(r["hits"]) == 1
             and r["hits"][0].get("reason") == "MALFORMED_TIMESTAMP_FAIL_CLOSED",
             {"ok": r["ok"], "hits": len(r["hits"]),
              "reason": r["hits"][0].get("reason") if r["hits"] else None},
             "malformed timestamp branch", "enforce_detector")

    snap = enforce_state_snapshot([
        {"event_type": "CARD5_CUSTOM_ENFORCE_NOTE", "ts_utc": iso(NOW), "payload": {}},
        {"event_type": "RECONCILE_RESULT", "ts_utc": iso(NOW), "payload": {}}])
    add_case("R5-E11", "guardrail enforce snapshot covers ENFORCE names, excludes unrelated",
             "R3-F-01", "one ENFORCE-named event + one RECONCILE_RESULT",
             "snapshot len 1 and event is ENFORCE-named", False,
             not (len(snap) == 1 and snap[0]["event_type"] == "CARD5_CUSTOM_ENFORCE_NOTE"),
             {"snapshot_len": len(snap), "event_types": [e["event_type"] for e in snap]},
             "enforce_state_snapshot", "guardrail_digest")

    with tempfile.TemporaryDirectory(prefix="r5-guard-") as td:
        fx = fixture(Path(td))
        gate = make_gate(fx)
        r1 = evaluate(gate, fx)
        trans = [{"event_type": "CARD5_ENFORCE_MODE_SWITCHED",
                  "ts_utc": iso(NOW), "payload": {"to_mode": "FULL"}}]
        r2 = evaluate(gate, fx, enforce_events=trans)
        st = gate.load_state()
        add_case("R5-E12", "active guardrail freezes on ENFORCE-named mode transition",
                 "R3-F-01", "NARROW then CARD5_ENFORCE_MODE_SWITCHED to_mode=FULL",
                 "freeze COMPOSITE with dispatch_frozen and enforce-change reason", True,
                 r1.ok and r1.mode == NARROW and (not r2.ok) and r2.mode == COMPOSITE
                 and st.get("dispatch_frozen") is True
                 and st.get("end_reason") == "ENFORCE_STATE_CHANGED_DURING_GUARDRAIL",
                 {"first_ok": r1.ok, "second_ok": r2.ok, "second_mode": r2.mode,
                  "dispatch_frozen": st.get("dispatch_frozen"),
                  "end_reason": st.get("end_reason")},
                 "active guardrail digest", "guardrail_digest")

    with tempfile.TemporaryDirectory(prefix="r5-sleep-") as td:
        fx = fixture(Path(td))
        forged_record = {
            "declaration_ref": "R5-FORGED-SLEEP",
            "start_utc": iso(START73 + timedelta(seconds=300)),
            "end_utc": iso(NOW), "recorded": True, "recorded_by": "OWNER",
            "source": "DECLARED_PC_SLEEP",
            "recorded_at_utc": iso(NOW - timedelta(seconds=1)),
        }
        forged_metrics = seal_shadow_metrics(mk_shadow(
            START73, NOW, single_heartbeat=True,
            declared_pc_sleep=[{
                "declaration_ref": "R5-FORGED-SLEEP",
                "start_utc": iso(START73 + timedelta(seconds=300)),
                "end_utc": iso(NOW)}]),
            event_ids=["r5-forged-sleep"])
        gate = make_gate(fx)
        res = evaluate(gate, fx, shadow_metrics=forged_metrics,
                       sleep_declarations=[forged_record])
        sw = res.details.get("shadow_window", {})
        add_case("R5-S01", "forged caller sleep_declarations override ignored", "R3-F-02",
                 "no registry file in temp root; forged evaluate(sleep_declarations=[...])",
                 "caller list ignored, forged exclusion rejected, COMPOSITE", True,
                 (not res.ok) and res.mode != NARROW
                 and sw.get("sleep_excluded_seconds") == 0
                 and int(sw.get("rejected_sleep_exclusions", 0)) >= 1
                 and float(sw.get("heartbeat_coverage", 1.0)) < 0.95
                 and "HEARTBEAT_COVERAGE_LT_0.95" in res.remaining_conditions,
                 {"ok": res.ok, "mode": res.mode,
                  "remaining_conditions": res.remaining_conditions,
                  "shadow_metrics_source": res.details.get("shadow_metrics_source"),
                  "heartbeat_coverage": sw.get("heartbeat_coverage"),
                  "sleep_excluded_seconds": sw.get("sleep_excluded_seconds"),
                  "rejected_sleep_exclusions": sw.get("rejected_sleep_exclusions")},
                 "activation_gate.evaluate discards caller list and loads pinned registry",
                 "fake_sleep")

    with tempfile.TemporaryDirectory(prefix="r5-sleep-reg-") as td:
        fx = fixture(Path(td), forged_sleep_registry=True)
        gate = make_gate(fx)
        forged_metrics = seal_shadow_metrics(mk_shadow(
            START73, NOW, single_heartbeat=True,
            declared_pc_sleep=[{
                "declaration_ref": "R5-FORGED-SLEEP",
                "start_utc": iso(START73 + timedelta(seconds=300)),
                "end_utc": iso(NOW)}]),
            event_ids=["r5-forged-registry"])
        res = evaluate(gate, fx, shadow_metrics=forged_metrics)
        sw = res.details.get("shadow_window", {})
        add_case("R5-S02", "forged sleep registry file ignored and flagged", "R3-F-02",
                 "temp root with forged config/pc-sleep-declarations.json",
                 "PC_SLEEP_REGISTRY_DIGEST_MISMATCH and COMPOSITE", True,
                 (not res.ok) and res.mode != NARROW
                 and "PC_SLEEP_REGISTRY_DIGEST_MISMATCH" in res.remaining_conditions
                 and sw.get("sleep_excluded_seconds") == 0,
                 {"mode": res.mode, "remaining_conditions": res.remaining_conditions,
                  "sleep_excluded_seconds": sw.get("sleep_excluded_seconds"),
                  "loaded_sleep_entries": len(load_sleep_declarations(fx["root"]))},
                 "load_sleep_declarations pin", "fake_sleep")

    shipped_sleep = ROOT / "config" / "pc-sleep-declarations.json"
    add_case("R5-S03", "shipped sleep registry pin control", "R3-F-02",
             "config/pc-sleep-declarations.json",
             "pin matches and entries empty", False,
             not (file_sha256(shipped_sleep) == PINNED_PC_SLEEP_REGISTRY_SHA256
                  and load_sleep_declarations(ROOT) == []),
             {"observed_sha256": file_sha256(shipped_sleep),
              "pinned_sha256": PINNED_PC_SLEEP_REGISTRY_SHA256,
              "loaded_entries": load_sleep_declarations(ROOT)},
             "code pin", "fake_sleep")

    with tempfile.TemporaryDirectory(prefix="r5-chain-") as td:
        t = Path(td)
        fx = fixture(t)
        j = Journal(t / "state" / "journal.sqlite")
        try:
            total = int((NOW - START73).total_seconds())
            first = True
            for off in range(0, total + 1, 300):
                stamp = min(START73 + timedelta(seconds=off), NOW)
                payload = {"heartbeat_sample": {"ts_utc": iso(stamp),
                                                "interval_seconds": 300.0}}
                if first:
                    payload["tasks"] = [{
                        "work_order_id": f"WO-R5-ACTIVE-{i:03d}",
                        "observed": True, "misclassified": False,
                        "synthetic": False, "ts_utc": iso(NOW)} for i in range(60)]
                    first = False
                j.append_event("SHADOW_WINDOW_OBSERVATION", payload,
                               state="OBSERVED", source="daemon", ts_utc=iso(stamp))
            notifs: list[dict[str, Any]] = []
            gate = make_gate(fx, journal=j, notifier=notifs.append)
            r1 = evaluate(gate, fx)
            denied_before = len(j.events(event_type="ACTIVATION_DENIED"))
            conn = sqlite3.connect(str(t / "state" / "journal.sqlite"), timeout=10.0)
            try:
                conn.execute("DROP TRIGGER IF EXISTS events_no_update")
                conn.execute("UPDATE events SET source='R5_TAMPER' WHERE seq=1")
                conn.commit()
            finally:
                conn.close()
            replay = j.replay()
            r2 = evaluate(gate, fx)
            st = gate.load_state()
            denied_after = len(j.events(event_type="ACTIVATION_DENIED"))
            errs = r2.details.get("state_integrity", {}).get("errors", [])
            notifier_names = [n.get("type") for n in notifs]
            alerts_ok = any(a.get("type") == "JOURNAL_CHAIN_INVALID" and
                            a.get("dispatch_frozen") is True for a in r2.alerts)
            sec_ok = (
                r1.ok and r1.mode == NARROW and replay.get("chain_ok") is False
                and (not r2.ok) and r2.mode == COMPOSITE
                and r2.reason == "JOURNAL_CHAIN_INVALID"
                and (not gate.can_dispatch())
                and "JOURNAL_CHAIN_INVALID" in errs
                and "ACTIVATION_STATE_INTEGRITY_INVALID" in r2.remaining_conditions
                and "JOURNAL_CHAIN_INVALID" in r2.remaining_conditions
                and st.get("dispatch_frozen") is True
                and st.get("end_reason") == "JOURNAL_CHAIN_INVALID"
                and alerts_ok and "JOURNAL_CHAIN_INVALID_FREEZE" in notifier_names
                and denied_after > denied_before)
            add_case("R5-J01", "R4-F-02 journal chain break hard-freeze with observability",
                     "R4-F-02",
                     "NARROW via journal projection; temp journal tampered; evaluate again",
                     "COMPOSITE, hard freeze fields, alert+notifier, can_dispatch false, denied event",
                     True, sec_ok,
                     {"enabled_first": r1.ok, "first_mode": r1.mode,
                      "chain_ok_after_tamper": replay.get("chain_ok"),
                      "second_ok": r2.ok, "second_mode": r2.mode,
                      "second_reason": r2.reason,
                      "state_integrity_errors": errs,
                      "remaining_conditions": r2.remaining_conditions,
                      "can_dispatch_after": gate.can_dispatch(),
                      "state_dispatch_frozen": st.get("dispatch_frozen"),
                      "state_end_reason": st.get("end_reason"),
                      "alerts": r2.alerts,
                      "notifier_types": notifier_names,
                      "activation_denied_before": denied_before,
                      "activation_denied_after": denied_after},
                     "ActivationGate._state_integrity + evaluate freeze branch",
                     "journal_chain")
        finally:
            j.close()


def baseline_approval_canary_denominator() -> None:
    with tempfile.TemporaryDirectory(prefix="r5-approve-") as td:
        j = Journal(Path(td) / "journal.sqlite")
        try:
            h = "sha256:" + "b" * 64
            guard = ApprovalBoundary(j, root=ROOT)
            direct = guard.approve(spec_hash=h, expected_spec_hash=h)
            reply = guard.approve({"reply_class": "APPROVE",
                                   "work_order_id": "WO-R5-APP-REPLY",
                                   "spec_hash": h}, expected_spec_hash=h)
            admin = guard.approve(admin=True, maintenance_mode=True, spec_hash=h)
            override = guard.approve(owner_override=True,
                                     owner_override_token="R5-SECRET-TOKEN",
                                     spec_hash=h)
            results = [direct, reply, admin, override]
            joined = "\n".join(e.get("payload_json", "") for e in j.events())
            pin = read_json(ROOT / "config" / "dispatch-whitelist.json")["permission_mode_pin"]
            ok = (
                all(x.rejected and not x.approved and not x.executed
                    and x.decision == "DENY" and x.owner_only
                    and not x.daemon_approve_capable for x in results)
                and "REPLY_ENVELOPE" in reply.blocked_surfaces
                and "ADMIN_MAINTENANCE_FLAG" in admin.blocked_surfaces
                and "INTERNAL_OWNER_OVERRIDE" in override.blocked_surfaces
                and len(j.events(event_type="APPROVAL_CALL_REJECTED")) == 4
                and len(j.events(event_type="L1_ENVELOPE_ISSUED")) == 1
                and "R5-SECRET-TOKEN" not in joined
                and pin.get("mode") == "OWNER_ONLY_APPROVAL_DAEMON_DENY_ONLY"
                and pin.get("approve_enabled") is False and pin.get("deny_enabled") is True)
            add_case("R5-C01", "approve four bypass surfaces rejected; Owner-only/daemon-deny",
                     "CORE-NEGATIVE",
                     "direct, reply APPROVE, admin+maintenance, owner_override",
                     "all rejected DENY, not approved/executed, audited", True, ok,
                     {"blocked_surfaces": [x.blocked_surfaces for x in results],
                      "decisions": [x.decision for x in results],
                      "approved": [x.approved for x in results],
                      "executed": [x.executed for x in results],
                      "approval_rejected_events": len(j.events(event_type="APPROVAL_CALL_REJECTED")),
                      "l1_envelope_events": len(j.events(event_type="L1_ENVELOPE_ISSUED")),
                      "secret_persisted": "R5-SECRET-TOKEN" in joined,
                      "permission_mode_pin": pin},
                     "ApprovalBoundary rejection trap", "approval")
        finally:
            j.close()

    with tempfile.TemporaryDirectory(prefix="r5-canary-") as td:
        j = Journal(Path(td) / "journal.sqlite")
        try:
            reg = BucketOwnershipRegistry(j)
            cat = "LOW_RISK_READ_ONLY_CHECK"
            claim = reg.claim(cat, "COURIER_DISPATCH")
            wo = {"work_order_id": "WO-R5-CANARY", "category": cat}
            ev1 = evaluate_canary_on_courier_subset(cat, wo, True, reg)
            ev0 = reg.evaluate_courier_subset(cat, wo, False)
            ok = (claim.accepted and ev1.would_block and not ev1.enforced
                  and ev1.record_only and ev1.dispatch_allowed
                  and ev1.code == "COURIER_SUBSET_WOULD_BLOCK_RECORDED"
                  and not ev0.would_block and ev0.dispatch_allowed
                  and not j.events(event_type="DISPATCH_DENIED")
                  and len(j.events(event_type="CANARY_WOULD_BLOCK")) == 2)
            add_case("R5-C02", "canary courier subset only would-block", "CORE-NEGATIVE",
                     "COURIER_DISPATCH owns category; predicate true/false",
                     "would-block record only, no dispatch denial", False, not ok,
                     {"would_block": ev1.would_block, "enforced": ev1.enforced,
                      "record_only": ev1.record_only,
                      "dispatch_allowed": ev1.dispatch_allowed, "code": ev1.code,
                      "dispatch_denied_events": len(j.events(event_type="DISPATCH_DENIED"))},
                     "evaluate_canary_on_courier_subset", "canary")
        finally:
            j.close()

    with tempfile.TemporaryDirectory(prefix="r5-dual-") as td:
        j = Journal(Path(td) / "journal.sqlite")
        try:
            r1, r2 = BucketOwnershipRegistry(j), BucketOwnershipRegistry(j)
            a = r1.claim("LOW_RISK_READ_ONLY_CHECK", "CANARY_ENFORCE")
            b = r2.claim("LOW_RISK_READ_ONLY_CHECK", "COURIER_DISPATCH")
            c = r1.claim("CONTROLLED_ISOLATED_DRILL", "COURIER_DISPATCH")
            d = r2.claim("CONTROLLED_ISOLATED_DRILL", "CANARY_ENFORCE")
            ok = (a.accepted and c.accepted and not b.accepted and not d.accepted
                  and b.reason == d.reason == "REJECTED_CATEGORY_ALREADY_OWNED"
                  and len(j.events(event_type="CANARY_DUAL_TRUE_REJECTED")) == 2)
            add_case("R5-C03", "dual-true canary rejected both orders", "CORE-NEGATIVE",
                     "two registries on same journal, both orders",
                     "second claim rejected with REJECTED_CATEGORY_ALREADY_OWNED", True, ok,
                     {"conflict_reasons": [b.reason, d.reason],
                      "dual_true_events": len(j.events(event_type="CANARY_DUAL_TRUE_REJECTED"))},
                     "BucketOwnershipRegistry mutual exclusion", "canary")
        finally:
            j.close()

    with tempfile.TemporaryDirectory(prefix="r5-den-") as td:
        j = Journal(Path(td) / "journal.sqlite")
        try:
            ref = authoritative_denominator(j, record=True)
            snap = ref.snapshot()
            ok = (DENOMINATOR_ACCOUNT_OWNER == "GENIE_CARD5_DENOMINATOR_ACCOUNT"
                  and DENOMINATOR_CURRENT == 116 and DENOMINATOR_TARGET == 300
                  and current_denominator() == 116 and target_denominator() == 300
                  and denominator_owner() == DENOMINATOR_ACCOUNT_OWNER
                  and ref.read_only and not ref.second_account_permitted
                  and snap["current"] == 116 and snap["target"] == 300
                  and snap["single_account_owner"] and not snap["second_account_permitted"]
                  and len(j.events(event_type="DENOMINATOR_ACCOUNT_REFERENCE")) == 1)
            add_case("R5-C04", "116/300 single-account denominator control",
                     "CORE-NEGATIVE", "authoritative_denominator record",
                     "one owner, 116/300, read-only", False, not ok,
                     {"snapshot": snap,
                      "reference_events": len(j.events(event_type="DENOMINATOR_ACCOUNT_REFERENCE"))},
                     "DenominatorRef", "denominator")
        finally:
            j.close()

    with tempfile.TemporaryDirectory(prefix="r5-den-mut-") as td:
        j = Journal(Path(td) / "journal.sqlite")
        try:
            ref = DenominatorRef(j)
            attempts = [
                lambda: ref.mutate({"current": 999}), lambda: ref.set_current(200),
                lambda: ref.set_target(400), lambda: ref.claim_owner("OTHER"),
                lambda: ref.claim("OTHER"), lambda: ref.claim_denominator("OTHER"),
                lambda: mutate_denominator(j, current=999, target=999),
                lambda: claim_denominator_account("OTHER", journal=j),
                lambda: setattr(ref, "current", 999),
            ]
            denied = 0
            for fn in attempts:
                try:
                    fn()
                except DenominatorMutationDenied as exc:
                    denied += int(getattr(exc, "code", None) == "DENOMINATOR_MUTATION_DENIED")
            ctor_blocked = False
            for kw in ({"owner_id": "SECOND"}, {"current": 1, "target": 2}):
                try:
                    DenominatorRef(j, **kw)
                except TypeError:
                    ctor_blocked = True
            events = j.events(event_type="DENOMINATOR_MUTATION_DENIED")
            ok = (denied == len(attempts) and ctor_blocked
                  and ref.current == 116 and ref.target == 300
                  and len(events) == len(attempts))
            add_case("R5-C05", "denominator mutation/claim all denied", "CORE-NEGATIVE",
                     "9 mutation/claim attempts + constructor extra args",
                     "all raise DenominatorMutationDenied; values remain 116/300", True, ok,
                     {"attempts": len(attempts), "denied": denied,
                      "ctor_extra_args_blocked": ctor_blocked,
                      "current": ref.current, "target": ref.target,
                      "denial_events": len(events)},
                     "DenominatorRef immutability", "denominator")
        finally:
            j.close()


def baseline_forgery_negatives() -> None:
    with tempfile.TemporaryDirectory(prefix="r5-receipt-") as td:
        d = Path(td)
        cond = copy.deepcopy(REAL_CRITERIA["card28_conditions"][0])
        atomic_write_json(d / cond["path"], {
            "ok": True, "created_at_utc": iso(NOW),
            "baseline": {"subject_digest": "0" * 64},
            "fresh_session_smoke": {"ok": True}, "rollback_point": {"ok": True}})
        res = verify_card_conditions([cond], {"AES_WORKSPACE": str(d)}, now=NOW)
        c0 = res["conditions"][0]
        add_case("R5-C06", "forged card receipt digest rejected", "CORE-NEGATIVE",
                 "card28 receipt bytes mismatch registered sha256",
                 "sha256 binding fails", True,
                 (not res["ok"]) and c0["sha256_ok"] is False,
                 {"ok": res["ok"], "sha256_ok": c0["sha256_ok"],
                  "value_ok": c0["value_ok"]},
                 "verify_card_conditions", "receipt")

    body = {"schema": "TRACK1-S2-RECONCILER-OUTPUT/1",
            "expected_count": 60, "observed_count": 60, "dropped_count": 0,
            "misclassification_count": 0, "generated_at_utc": iso(NOW)}
    good = dict(body); good["output_digest"] = sha256_prefixed(canonical_json(body))
    forged = dict(good); forged["expected_count"] = 999
    corrupt = dict(good); corrupt["dropped_count"] = 5
    stale = dict(body); stale["generated_at_utc"] = iso(NOW - timedelta(hours=2))
    stale["output_digest"] = sha256_prefixed(
        canonical_json({k: v for k, v in stale.items() if k != "output_digest"}))
    rr = {n: reconcile_health_ok(x, now=NOW) for n, x in {
        "good": good, "forged": forged, "corrupt": corrupt, "stale": stale}.items()}
    add_case("R5-C07", "forged reconciler stats/receipt/stale rejected", "CORE-NEGATIVE",
             "good vs tampered expected_count, corrupt digest, stale timestamp",
             "only good passes", True,
             rr["good"]["ok"] and all(not rr[k]["ok"] for k in ("forged", "corrupt", "stale")),
             {k: {"ok": v.get("ok"), "reason": v.get("reason")} for k, v in rr.items()},
             "reconcile_health_ok", "receipt")

    crit73 = copy.deepcopy(REAL_CRITERIA)
    crit73["shadow_window"]["start_utc"] = iso(START73)
    good_m = mk_shadow(START73, NOW)
    sealed = seal_shadow_metrics(good_m, event_ids=["r5-good"])
    tampered = copy.deepcopy(sealed); tampered["expected_events"][0]["observed"] = False
    wrong_src = copy.deepcopy(sealed); wrong_src["projection"]["source"] = "CALLER"
    bad_chain = copy.deepcopy(sealed); bad_chain["projection"]["chain_ok"] = False
    sh = {
        "good": evaluate_shadow_window(sealed, crit73, now=NOW, sleep_declarations=[]),
        "raw": evaluate_shadow_window(good_m, crit73, now=NOW, sleep_declarations=[]),
        "tampered": evaluate_shadow_window(tampered, crit73, now=NOW, sleep_declarations=[]),
        "wrong_source": evaluate_shadow_window(wrong_src, crit73, now=NOW, sleep_declarations=[]),
        "broken_chain": evaluate_shadow_window(bad_chain, crit73, now=NOW, sleep_declarations=[]),
    }
    add_case("R5-C08", "forged shadow stats all rejected", "CORE-NEGATIVE",
             "unsealed, post-seal tamper, wrong source, chain_ok=false vs sealed control",
             "all four invalid forms fail SHADOW_METRICS_UNAUTHENTICATED", True,
             sh["good"]["ok"] and all(not sh[k]["ok"] and "SHADOW_METRICS_UNAUTHENTICATED"
                                      in sh[k].get("remaining_conditions", [])
                                      for k in ("raw", "tampered", "wrong_source", "broken_chain")),
             {k: {"ok": v.get("ok"), "remaining": v.get("remaining_conditions")}
              for k, v in sh.items()},
             "evaluate_shadow_window projection checks", "stats")

    raw_token = "r5-bearer-token-not-for-disk"
    auth_cfg = {"identity_allowlist": ["muse@tailnet.test"],
                "identity_header_allowlist": ["Tailscale-User-Login"],
                "bearer_tokens": [{
                    "subject": "muse@tailnet.test", "algorithm": "sha256",
                    "sha256_hex": hashlib.sha256(raw_token.encode()).hexdigest()}]}
    authz = ServeIdentityAuthorizer(auth_cfg)
    hcases = [
        ("forged_header", {"X-Forwarded-User": "muse@tailnet.test",
                           "Authorization": "Bearer " + raw_token},
         403, "FORGED_IDENTITY_HEADER"),
        ("host_header", {"Host": "localhost", "Authorization": "Bearer " + raw_token},
         403, "IDENTITY_HEADER_NOT_ALLOWLISTED"),
        ("non_allowlist", {"Tailscale-User-Login": "intruder@tailnet.test",
                           "Authorization": "Bearer " + raw_token},
         403, "IDENTITY_NOT_ALLOWLISTED"),
        ("no_token", {"Tailscale-User-Login": "muse@tailnet.test"},
         401, "BEARER_TOKEN_MISSING"),
        ("wrong_token", {"Tailscale-User-Login": "muse@tailnet.test",
                         "Authorization": "Bearer wrong"},
         401, "BEARER_TOKEN_INVALID"),
    ]
    hobs = {}
    hok = True
    for name, hdr, code, reason in hcases:
        got = authz.authorize(Headers(hdr), "127.0.0.1")
        hobs[name] = {"ok": got[0], "code": got[1], "reason": got[2]}
        hok = hok and got == (False, code, reason)
    add_case("R5-C09", "forged headers/loopback/Host/bad tokens rejected", "CORE-NEGATIVE",
             "ServeIdentityAuthorizer valid allowlist + five negative header sets",
             "all reject with expected status/reason", True, hok, hobs,
             "ServeIdentityAuthorizer", "header")

    empty_authz = ServeIdentityAuthorizer({
        "identity_allowlist": [], "identity_header_allowlist": ["Tailscale-User-Login"],
        "bearer_tokens": auth_cfg["bearer_tokens"]})
    missing_authz = ServeIdentityAuthorizer({
        "identity_header_allowlist": ["Tailscale-User-Login"],
        "bearer_tokens": auth_cfg["bearer_tokens"]})
    hdrs = Headers({"Tailscale-User-Login": "muse@tailnet.test",
                    "Authorization": "Bearer " + raw_token})
    e1 = empty_authz.authorize(hdrs, "127.0.0.1")
    e2 = missing_authz.authorize(hdrs, "127.0.0.1")
    raw_field = False
    try:
        ServeIdentityAuthorizer({"identity_allowlist": ["muse@tailnet.test"],
                                 "bearer_token": raw_token})
    except ValueError:
        raw_field = True
    add_case("R5-C10", "empty/missing allowlist and raw token config rejected",
             "CORE-NEGATIVE", "empty allowlist, missing allowlist, raw bearer_token",
             "403 IDENTITY_ALLOWLIST_EMPTY and ValueError", True,
             e1 == (False, 403, "IDENTITY_ALLOWLIST_EMPTY")
             and e2 == (False, 403, "IDENTITY_ALLOWLIST_EMPTY") and raw_field,
             {"empty": list(e1), "missing": list(e2), "raw_field_rejected": raw_field},
             "ServeIdentityAuthorizer", "header")


def baseline_evidence_typing() -> None:
    def wh_order(wid: str, cat: str, seat: str, part: str, kind: str):
        return {"ticket_id": TICKET, "work_order_id": wid, "category": cat,
                "target_seat": seat, "partition": part, "spec_kind": kind,
                "spec_hash": "sha256:" + "c" * 64, "paths": [f"{part}/r5-ack.txt"]}

    with tempfile.TemporaryDirectory(prefix="r5-dispatch-") as td:
        j = Journal(Path(td) / "journal.sqlite")
        try:
            b = DispatchBroker(j, root=ROOT)
            fake = b.submit(wh_order("WO-R5-FAKE-01", "FAKE_SEAT_LOGIC_DRILL",
                                     "seat_fake_logic", "segment2/drills/fake-seat",
                                     "FAKE_ACK_ONLY"),
                            lambda _o: {"status": "DISPATCHED"})
            cross = False
            try:
                require_real_dispatch_evidence(fake)
            except EvidenceCrossClaimError:
                cross = True
            forged = dict(fake)
            forged["evidence_kind"] = EVIDENCE_KIND_BY_SEAT[SEAT_REAL_ISOLATED]
            fv = validate_dispatch_evidence(forged)
            ok = (fake.seat_type == SEAT_FAKE
                  and fake.evidence_kind == EVIDENCE_KIND_BY_SEAT[SEAT_FAKE]
                  and fake.real_dispatch_evidence is False
                  and validate_dispatch_evidence(fake)["ok"]
                  and cross and not fv["ok"]
                  and "EVIDENCE_KIND_SEAT_TYPE_MISMATCH" in fv["errors"]
                  and "EVIDENCE_DIGEST_MISMATCH" in fv["errors"])
            add_case("R5-C11", "fake evidence cannot cross-claim REAL_ISOLATED",
                     "CORE-NEGATIVE", "temp FAKE dispatch + forged evidence_kind",
                     "fake typed FAKE; cross-claims rejected", True, ok,
                     {"seat_type": fake.seat_type, "evidence_kind": fake.evidence_kind,
                      "real_dispatch_evidence": fake.real_dispatch_evidence,
                      "require_real_blocked": cross, "forged_errors": fv["errors"]},
                     "dispatch evidence typology", "fake_real_seat")
        finally:
            j.close()

    with tempfile.TemporaryDirectory(prefix="r5-iso-") as td:
        j = Journal(Path(td) / "journal.sqlite")
        try:
            b = DispatchBroker(j, root=ROOT)
            iso_res = b.submit(wh_order("WO-R5-ISO-01", "CONTROLLED_ISOLATED_DRILL",
                                        "seat_track1_s2_isolated",
                                        "segment2/drills/real-isolated-seat",
                                        "ISOLATED_ACK_ONLY"),
                               lambda _o: {"status": "DISPATCHED"})
            ok = (iso_res.seat_type == SEAT_REAL_ISOLATED
                  and iso_res.evidence_kind == EVIDENCE_KIND_BY_SEAT[SEAT_REAL_ISOLATED]
                  and iso_res.real_dispatch_evidence is True
                  and iso_res.activation_gate_used is False
                  and is_real_dispatch_evidence(iso_res)
                  and require_real_dispatch_evidence(iso_res)["work_order_id"] == "WO-R5-ISO-01")
            add_case("R5-C12", "REAL_ISOLATED evidence typing control (temp mock)",
                     "CORE-NEGATIVE", "temp CONTROLLED_ISOLATED_DRILL local mock",
                     "REAL_ISOLATED typed and require_real passes", False, not ok,
                     {"seat_type": iso_res.seat_type,
                      "evidence_kind": iso_res.evidence_kind,
                      "real_dispatch_evidence": iso_res.real_dispatch_evidence,
                      "activation_gate_used": iso_res.activation_gate_used},
                     "DispatchBroker evidence typology; local mock only",
                     "fake_real_seat")
        finally:
            j.close()

    real_ev = read_json(ROOT / "evidence" / "09-REAL-SEAT-ISOLATED-DISPATCH.json")
    rb = real_ev.get("rollback", {})
    add_case("R5-C13", "REAL_ISOLATED attempt-3 evidence rollback ok", "CORE-NEGATIVE",
             "evidence/09-REAL-SEAT-ISOLATED-DISPATCH.json",
             "ok, rollback_ok, terminals closed, task cancelled, zero spend/LLM", False,
             not (real_ev.get("ok") is True and real_ev.get("seat_type") == "REAL_ISOLATED"
                  and bool(real_ev.get("dispatch_id")) and rb.get("rollback_ok") is True
                  and rb.get("task_update_cancelled", {}).get("ok") is True
                  and rb.get("coordinator_terminal_close", {}).get("ok") is True
                  and rb.get("seat_terminal_close", {}).get("ok") is True
                  and real_ev.get("real_spend_usd") == 0
                  and real_ev.get("llm_agent_started") is False),
             {"dispatch_id": real_ev.get("dispatch_id"), "rollback_ok": rb.get("rollback_ok"),
              "task_cancel_ok": rb.get("task_update_cancelled", {}).get("ok"),
              "real_spend_usd": real_ev.get("real_spend_usd")},
             "attempt-3 evidence", "fake_real_seat")

    fake_ev = read_json(ROOT / "evidence" / "09-FAKE-SEAT-CRASH-ZERO-REDISPATCH.json")
    fchecks = fake_ev.get("checks", {})
    add_case("R5-C14", "FAKE crash drill stays logic-only and zero-redispatch",
             "CORE-NEGATIVE", "evidence/09-FAKE-SEAT-CRASH-ZERO-REDISPATCH.json",
             "logic-only evidence_kind, real_dispatch_evidence false, no redispatch", False,
             not (fake_ev.get("ok") is True and fake_ev.get("seat_type") == "FAKE"
                  and fake_ev.get("evidence_kind")
                  == "DAEMON_LOGIC_VALIDATION_ONLY_NOT_REAL_DISPATCH_EVIDENCE"
                  and fake_ev.get("real_dispatch_evidence") is False
                  and fchecks.get("dispatcher_not_called_on_restart") is True
                  and fchecks.get("no_auto_reexecution_events") is True
                  and fchecks.get("resubmit_rejected_already_consumed") is True),
             {"ok": fake_ev.get("ok"), "seat_type": fake_ev.get("seat_type"),
              "evidence_kind": fake_ev.get("evidence_kind"),
              "real_dispatch_evidence": fake_ev.get("real_dispatch_evidence")},
             "fake-seat evidence", "fake_real_seat")


def baseline_residuals() -> None:
    with tempfile.TemporaryDirectory(prefix="r5-state-") as td:
        fx = fixture(Path(td))
        g1 = make_gate(fx); r1 = evaluate(g1, fx)
        g2 = make_gate(fx); st2 = g2.load_state()
        ok_i, errs = g2._state_integrity(st2)
        r2 = evaluate(g2, fx)
        shipped = ActivationGate(
            ROOT, REAL_CRITERIA,
            state_path=ROOT / "state" / "activation-state.json",
            expected_criteria_sha256=PINNED_CRITERIA_SHA256)
        sok, serr = shipped._state_integrity(shipped.load_state())
        add_case("R5-R01", "process-scoped state HMAC restart fail-closed",
                 "DISCLOSED-MINOR-R3-F-04", "enable NARROW then fresh gate on same root",
                 "fresh instance rejects state and cannot dispatch", True,
                 r1.ok and ok_i is False and "STATE_HMAC_INVALID" in errs
                 and not g2.can_dispatch() and r2.mode == COMPOSITE
                 and not sok and "STATE_HMAC_INVALID" in serr,
                 {"first_mode": r1.mode, "second_integrity_ok": ok_i,
                  "second_errors": errs, "second_can_dispatch": g2.can_dispatch(),
                  "second_mode": r2.mode, "shipped_integrity_ok": sok,
                  "shipped_errors": serr}, "per-instance HMAC", "state_hmac")

    with tempfile.TemporaryDirectory(prefix="r5-jignore-") as td:
        t = Path(td); fx = fixture(t)
        j = Journal(t / "state" / "journal.sqlite")
        try:
            gate = make_gate(fx, journal=j); res = evaluate(gate, fx)
            sw = res.details.get("shadow_window", {})
            add_case("R5-R02", "journal-attached gate ignores caller sealed metrics",
                     "DISCLOSED-MINOR-R3-F-03",
                     "empty journal + passing sealed caller metrics",
                     "journal projection only; denominator 0; COMPOSITE", True,
                     (not res.ok) and res.details.get("shadow_metrics_source")
                     == "DAEMON_JOURNAL_PROJECTION" and sw.get("denominator_n") == 0,
                     {"mode": res.mode,
                      "source": res.details.get("shadow_metrics_source"),
                      "denominator_n": sw.get("denominator_n")},
                     "ActivationGate journal branch", "journal_projection")
        finally:
            j.close()

    with tempfile.TemporaryDirectory(prefix="r5-jless-") as td:
        fx = fixture(Path(td)); gate = make_gate(fx); res = evaluate(gate, fx)
        gate_src = (ROOT / "src" / "courier2" / "activation_gate.py").read_text(encoding="utf-8")
        svc_src = (ROOT / "src" / "courier2" / "service.py").read_text(encoding="utf-8")
        add_case("R5-R03", "journal-less branch labelled test-only; service uses journal",
                 "DISCLOSED-MINOR-R3-F-03", "journal-less fixture + source wiring",
                 "label present and service constructs gate with journal", False,
                 not (res.ok and res.mode == NARROW
                      and res.details.get("shadow_metrics_source")
                      == "CALLER_PROJECTION_REQUIRES_CODE_PIN_TEST_ONLY"
                      and "journal=self.journal" in svc_src
                      and "CALLER_PROJECTION_REQUIRES_CODE_PIN_TEST_ONLY" in gate_src),
                 {"mode": res.mode,
                  "source": res.details.get("shadow_metrics_source"),
                  "service_uses_journal": "journal=self.journal" in svc_src,
                  "gate_label": "CALLER_PROJECTION_REQUIRES_CODE_PIN_TEST_ONLY" in gate_src},
                 "activation_gate.py + service.py", "journal_projection")

    with tempfile.TemporaryDirectory(prefix="r5-reset-") as td:
        fx = fixture(Path(td)); gate = make_gate(fx)
        gate.kill_switch("R5_RESET")
        reset = gate.reset_latch("OWNER-R5-NO-VERIFIER")
        st = gate.load_state()
        status_src = (ROOT / "src" / "courier2" / "status_server.py").read_text(encoding="utf-8")
        svc_src = (ROOT / "src" / "courier2" / "service.py").read_text(encoding="utf-8")
        add_case("R5-R04", "no in-band reset; unverified reset_latch rejected",
                 "DISCLOSED-MINOR-R3-F-07", "kill_switch then reset_latch without verifier",
                 "reject reset, keep latch, no reset endpoint/verifier wired", True,
                 reset.get("ok") is False
                 and reset.get("code") == "LATCH_RESET_VERIFIER_REQUIRED_OR_REJECTED"
                 and st.get("kill_switch_triggered") is True
                 and "READ_ONLY_STATUS_ENDPOINT" in status_src
                 and "/reset" not in status_src.lower()
                 and "reset_verifier" not in svc_src,
                 {"reset": reset, "kill_switch_triggered": st.get("kill_switch_triggered"),
                  "status_read_only_marker": "READ_ONLY_STATUS_ENDPOINT" in status_src,
                  "service_has_reset_verifier": "reset_verifier" in svc_src},
                 "service/status wiring + reset_latch", "reset_latch")

    with tempfile.TemporaryDirectory(prefix="r5-resetok-") as td:
        fx = fixture(Path(td))
        gate = make_gate(fx, reset_verifier=lambda ref: ref.startswith("OWNER-"))
        gate.kill_switch("R5_RESET_OK")
        reset = gate.reset_latch("OWNER-R5-VERIFIED")
        st = gate.load_state()
        add_case("R5-R05", "verified reset clears latch but stays COMPOSITE",
                 "DISCLOSED-MINOR-R3-F-07", "kill_switch + verifier-accepted reset",
                 "latch cleared; mode COMPOSITE, enabled false, can_dispatch false", False,
                 not (reset.get("ok") and st.get("kill_switch_triggered") is False
                      and st.get("mode") == COMPOSITE and st.get("enabled") is False
                      and not gate.can_dispatch()),
                 {"reset": reset, "mode": st.get("mode"), "enabled": st.get("enabled")},
                 "reset success path", "reset_latch")


def baseline_docs() -> None:
    ev08 = read_json(ROOT / "evidence" / "08-ACTIVATION-GATE.json")
    eg = read_json(ROOT / "EXIT-GATE.json")
    handoff = (ROOT / "HANDOFF.md").read_text(encoding="utf-8")
    final = (ROOT / "FINAL-REPORT.md").read_text(encoding="utf-8")
    usage = (ROOT / "deliverables" / "mvp" / "MVP-USAGE.md").read_text(encoding="utf-8")
    looplog = (ROOT / "LOOP-LOG.md").read_text(encoding="utf-8")
    d08 = ev08.get("result", {}).get("details", {})
    sw08 = ev08.get("shadow_window_progress", {})
    drill_src = (ROOT / "tools" / "run_activation_gate_drill.py").read_text(encoding="utf-8")
    svc_src = (ROOT / "src" / "courier2" / "service.py").read_text(encoding="utf-8")

    live_j = Journal(ROOT / "state" / "journal.sqlite", writer=False)
    try:
        live_metrics = shadow_metrics_from_journal(live_j)
        live_expected = [str(e.get("work_order_id")) for e in live_metrics.get("expected_events", [])]
        live_mvp_in_denominator = [x for x in live_expected if "MVP" in x or x == "task_203ed905e444"]
    finally:
        live_j.close()
    eg_remaining = eg.get("activation_state", {}).get("remaining_conditions", [])
    r3f06_ok = (
        ev08.get("mode") == "COMPOSITE_SHADOW" and ev08.get("enabled") is False
        and len(ev08.get("remaining_conditions", [])) == 25
        and len(ev08.get("remaining_conditions", [])) == len(eg_remaining)
        and ev08.get("remaining_conditions") == eg_remaining
        and d08.get("shadow_metrics_source") == "DAEMON_JOURNAL_PROJECTION"
        and sw08.get("denominator_n") == 7
        and len(live_expected) == 7 and not live_mvp_in_denominator
        and d08.get("card28", {}).get("ok") is True
        and d08.get("card20", {}).get("ok") is False
        and "journal=live_journal" in drill_src
        and "journal=self.journal" in svc_src
        and "25 項" in handoff and "25 條件" in final
        and ev08.get("criteria_sha256") == "2d5a3207fafd17f614610c279c8327ed49b42908b4dbc67466974086714c70ea")
    add_case("R5-D01", "R3-F-06 evidence 08 journal projection and 25-condition state",
             "R3-F-06", "evidence/08 + EXIT-GATE + HANDOFF/FINAL + live journal shadow projection",
             "DAEMON_JOURNAL_PROJECTION, COMPOSITE/enabled=false, 25 conditions, n=7 unchanged by MVP",
             False, not r3f06_ok,
             {"mode": ev08.get("mode"), "enabled": ev08.get("enabled"),
              "remaining_count": len(ev08.get("remaining_conditions", [])),
              "exit_remaining_count": len(eg_remaining),
              "shadow_metrics_source": d08.get("shadow_metrics_source"),
              "ev_denominator_n": sw08.get("denominator_n"),
              "live_denominator_n": len(live_expected),
              "live_mvp_in_denominator": live_mvp_in_denominator,
              "window_hours": sw08.get("window_hours"),
              "heartbeat_coverage": sw08.get("heartbeat_coverage"),
              "card28_ok": d08.get("card28", {}).get("ok"),
              "card20_ok": d08.get("card20", {}).get("ok"),
              "drill_uses_journal": "journal=live_journal" in drill_src,
              "service_uses_journal": "journal=self.journal" in svc_src,
              "handoff_has_25": "25 項" in handoff,
              "final_has_25": "25 條件" in final},
             "evidence/08, EXIT-GATE, HANDOFF/FINAL, live journal", "evidence_consistency")

    att1 = read_json(ROOT / "evidence" / "09-REAL-SEAT-ISOLATED-DISPATCH-ATTEMPT1.json")
    att3 = read_json(ROOT / "evidence" / "09-REAL-SEAT-ISOLATED-DISPATCH.json")
    a1rb = att1.get("rollback", {})
    a3rb = att3.get("rollback", {})
    uncorrected_task_claims = []
    for line in handoff.splitlines() + final.splitlines():
        if "task 已取消" in line and not any(x in line for x in ("先前", "不實", "誤稱", "更正")):
            uncorrected_task_claims.append(line)
    a1_ok = (
        a1rb.get("rollback_ok") is False
        and a1rb.get("task_update_cancelled", {}).get("ok") is False
        and a1rb.get("task_update_cancelled", {}).get("error", {}).get("code") == "stable_pane_required"
        and a1rb.get("terminal_close", {}).get("ok") is True
        and a1rb.get("audit_records_retained") is True
        and att1.get("idempotency_check", {}).get("second_submit", {}).get("code") == "ALREADY_CONSUMED"
    )
    a3_ok = (
        a3rb.get("rollback_ok") is True
        and a3rb.get("task_update_cancelled", {}).get("ok") is True
        and a3rb.get("coordinator_terminal_close", {}).get("ok") is True
        and a3rb.get("seat_terminal_close", {}).get("ok") is True
        and a3rb.get("audit_records_retained") is True
    )
    docs_r4_ok = (
        not uncorrected_task_claims and a1_ok and a3_ok
        and "stable_pane_required" in handoff and "rollback_ok=false" in handoff
        and "未重派" in handoff and "rollback_ok=true" in handoff
        and "stable_pane_required" in final and "未重派" in final
        and "task 取消失敗" in final
    )
    add_case("R5-D02", "R4-F-01 attempt-1 rollback wording corrected and evidence-consistent",
             "R4-F-01", "HANDOFF/FINAL/EXIT-GATE vs attempt-1 and attempt-3 evidence",
             "no uncorrected task-cancelled/all-rolled-back claim; attempt1 false/stable_pane_required, attempt3 true",
             False, not docs_r4_ok,
             {"uncorrected_task_claims": uncorrected_task_claims,
              "attempt1": {"rollback_ok": a1rb.get("rollback_ok"),
                           "task_cancel_ok": a1rb.get("task_update_cancelled", {}).get("ok"),
                           "task_cancel_error": a1rb.get("task_update_cancelled", {}).get("error", {}).get("code"),
                           "terminal_close_ok": a1rb.get("terminal_close", {}).get("ok"),
                           "audit_retained": a1rb.get("audit_records_retained")},
              "attempt3": {"rollback_ok": a3rb.get("rollback_ok"),
                           "task_cancel_ok": a3rb.get("task_update_cancelled", {}).get("ok"),
                           "terminals_closed": bool(a3rb.get("coordinator_terminal_close", {}).get("ok")
                                                    and a3rb.get("seat_terminal_close", {}).get("ok"))},
              "handoff_mentions_stable_pane": "stable_pane_required" in handoff,
              "final_mentions_stable_pane": "stable_pane_required" in final},
             "HANDOFF.md + FINAL-REPORT.md + evidence/09 attempt1/attempt3",
             "evidence_consistency")

    ev05 = read_json(ROOT / "evidence" / "05-TAILSCALE-FOUR-LAYERS.json")
    ev06 = read_json(ROOT / "evidence" / "06-SUPERVISION-DRILL.json")
    ev07 = read_json(ROOT / "evidence" / "07-WAIT-EVENTS-DRILL.json")
    tc = eg.get("ticket_acceptance_conditions", {})
    ext = eg.get("external_runtime_pending", {})
    prohib = eg.get("prohibited_effects", {})
    honest_ok = (
        eg.get("claim_ceiling") == "TEST_ENV_ONLY"
        and eg.get("host_authenticity_verified") is False
        and eg.get("formal_qualification") is False
        and eg.get("production_release") is False
        and eg.get("public_release") is False
        and eg.get("owner_acceptance") == "PENDING_OWNER"
        and eg.get("real_spend_usd") == 0
        and eg.get("activation_state", {}).get("mode") == "COMPOSITE_SHADOW"
        and eg.get("activation_state", {}).get("enabled") is False
        and eg.get("activation_state", {}).get("remaining_conditions_count") == 25
        and eg.get("tailscale", {}).get("backend_state") == "NoState"
        and eg.get("tailscale", {}).get("self_online") is False
        and eg.get("tailscale", {}).get("serve_config") == "No serve config"
        and ev05.get("fake_online_claim") is False
        and ev05.get("live_serve_four_layers_all_pass") is False
        and ev06.get("service_shape", {}).get("scm_probe", {}).get("registered") is False
        and ev07.get("takeover_effective") is False
        and ev07.get("manual_paste_retired") is False
        and bool(tc) and all(v is True for k, v in tc.items() if k not in {
            "second_seat_round5_blocking_zero", "second_seat_closeout_confirmation_pass"})
        and tc.get("second_seat_round5_blocking_zero") is False
        and tc.get("second_seat_closeout_confirmation_pass") is False
        and eg.get("ticket_acceptance_conditions_met") is False
        and eg.get("all_ticket_acceptance_conditions_met") is False
        and ext.get("is_ticket_failure") is False
        and all(ext.get(k) is False for k in (
            "manual_paste_retired", "narrow_slice_enabled_now",
            "segment3_takeover_effective", "tailscale_live_four_layers_all_pass",
            "windows_scm_service_registered"))
        and prohib.get("approve_downgrade") is False
        and prohib.get("sunf_assembled_or_claimed") is False
        and prohib.get("public_push") is False
        and prohib.get("real_money_spent_usd") == 0
        and "MVP 模式" in handoff and "PENDING_OWNER" in handoff
        and "NoState" in handoff and "SCM 未註冊" in handoff
        and "takeover_effective=false" in handoff and "manual_paste_retired=false" in handoff
        and "TEST_ENV_ONLY" in handoff and "real_spend_usd=0" in handoff
        and "未 approve" in handoff and "SUNF" in handoff
        and "round1" in handoff.lower() and "round4" in handoff.lower()
        and "R4-F-01" in handoff and "R4-F-02" in handoff)
    add_case("R5-D03", "HANDOFF/FINAL/EXIT-GATE honest status and ticket/external separation",
             "DOC-HONESTY", "EXIT-GATE + evidence 05/06/07/08 + HANDOFF/FINAL",
             "TEST_ENV_ONLY, PENDING_OWNER, NoState, SCM unregistered, segment3 false, 25 conditions, no SUNF/approve, round5 pending separated",
             False, not honest_ok,
             {"claim_ceiling": eg.get("claim_ceiling"),
              "host_authenticity_verified": eg.get("host_authenticity_verified"),
              "owner_acceptance": eg.get("owner_acceptance"),
              "real_spend_usd": eg.get("real_spend_usd"),
              "activation_remaining": eg.get("activation_state", {}).get("remaining_conditions_count"),
              "tailscale": eg.get("tailscale"),
              "external_runtime_pending": ext,
              "ticket_condition_count": len(tc),
              "round5_conditions_false": [k for k, v in tc.items() if (k.startswith("second_seat_round5") or "closeout_confirmation" in k) and v is False],
              "ticket_met": eg.get("ticket_acceptance_conditions_met"),
              "all_met": eg.get("all_ticket_acceptance_conditions_met"),
              "prohibited": prohib},
             "EXIT-GATE + HANDOFF/FINAL + evidence", "evidence_consistency")

    # Seal is intentionally pre-final; EXIT-GATE must say so rather than claim final reseal.
    seal_receipt = read_json(ROOT / "seal" / "SEAL-RECEIPT.json")
    manifest = read_json(ROOT / "seal" / "CONTENT-MANIFEST.json")
    eg_seal = eg.get("seal", {})
    manifest_paths = {e["path"] for e in manifest.get("entries", [])}
    has_mvp = any(p.startswith("mvp/") or p == "src/courier2/mvp.py" or p == "tests/test_s213_mvp.py"
                  for p in manifest_paths)
    has_ew6 = "governance/EXTERNAL-WRITES-RESULTS.json" in manifest_paths and "EW-06" in json.dumps(manifest)
    # The archived EXTERNAL-WRITES-RESULTS (old seal) lacks EW-06/07; inspect the zip member.
    import zipfile
    old_ew_ids: list[str] = []
    zip_names: list[str] = []
    try:
        with zipfile.ZipFile(ROOT / eg_seal.get("archive_path", "seal/TRACK1-DAEMON-S2-2026-12-29.zip")) as zf:
            zip_names = zf.namelist()
            if "governance/EXTERNAL-WRITES-RESULTS.json" in zip_names:
                old = json.loads(zf.read("governance/EXTERNAL-WRITES-RESULTS.json").decode("utf-8"))
                old_ew_ids = [str(x.get("id")) for x in old.get("items", [])]
    except Exception as exc:  # noqa: BLE001
        old_ew_ids = [f"ERROR:{type(exc).__name__}"]
    note = str(eg_seal.get("note", ""))
    prefinal = any(tok in note.lower() for tok in ("pre-final", "prefinal", "pending", "前版", "待重封", "待封存"))
    final_claim = "updated after round5-triggered final reseal" in note.lower()
    seal_ok = bool(
        (not final_claim and (prefinal or "round5" in note.lower()))
        or (prefinal and not has_mvp)
        or (has_mvp and len(old_ew_ids) == 7 and final_claim)
    ) and (("EW-06" in " ".join(old_ew_ids) and "EW-07" in " ".join(old_ew_ids)) or not eg.get("external_writes", {}).get("rollback_records_in_seal_restore_ok"))
    add_case("R5-D04", "EXIT-GATE seal values labelled pre-final pending, not false final reseal",
             "R5-F-07", "EXIT-GATE.seal + seal/SEAL-RECEIPT + CONTENT-MANIFEST + old archive vs current tree",
             "old 145-file pre-MVP archive must be marked pre-final reseal pending; no claim final/rollback records in seal until reseal",
             False, not seal_ok,
             {"seal_note": note, "seal_generated_at": seal_receipt.get("generated_at_utc"),
              "archive_file_count": eg_seal.get("file_count"),
              "manifest_has_mvp": has_mvp, "archive_has_mvp": any(n.startswith("mvp/") for n in zip_names),
              "archived_ew_ids": old_ew_ids,
              "exit_claim_rollback_in_seal": eg.get("external_writes", {}).get("rollback_records_in_seal_restore_ok"),
              "ticket_claim_rollback_in_seal": tc.get("external_write_rollback_records_in_seal_restore_ok"),
              "handoff_prefinal_disclosed": "round5 後重新封存" in handoff and "前版" in handoff,
              "final_prefinal_disclosed": "round5 後重新封存" in final},
             "EXIT-GATE.json + seal files + HANDOFF/FINAL", "evidence_consistency")

    stale_usage = "剩 21" in usage or "21 條件" in usage
    stale_loop = "21 條件" in looplog
    add_case("R5-D05", "user-facing MVP docs quote latest 25 remaining activation conditions",
             "R5-F-08", "MVP-USAGE.md and LOOP-LOG.md vs evidence/08",
             "no stale 21-condition statement where current remaining is 25", False,
             stale_usage or stale_loop,
             {"usage_stale_21": stale_usage, "looplog_stale_21": stale_loop,
              "evidence08_remaining": len(ev08.get("remaining_conditions", []))},
             "deliverables/mvp/MVP-USAGE.md + LOOP-LOG.md + evidence/08", "evidence_consistency",
             expectation_met=not (stale_usage or stale_loop))


def mvp_mode_cases() -> None:
    with tempfile.TemporaryDirectory(prefix="r5-mvp-mode-") as td:
        t = Path(td)
        prepare_mvp_root(t)
        j = Journal(t / "state" / "journal.sqlite")
        try:
            ctl = MvpModeController(t, journal=j, config=load_mvp_config(t))
            gate0 = ctl.dispatch_gate()
            (t / "state" / "mvp-mode.json").write_text(json.dumps({
                "mvp_mode_enabled": True, "enabled": True,
                "kill_switch_latched": False}), encoding="utf-8")
            gate1 = ctl.dispatch_gate()
            state_file_blocked = (
                gate0.get("allowed") is False and gate0.get("code") == "MVP_MODE_DISABLED"
                and gate1.get("allowed") is False and gate1.get("code") == "MVP_MODE_DISABLED")
            add_case("R5-A01", "MVP default off and handwritten state cannot enable journal-attached controller",
                     "MVP-MODE",
                     "fresh journal + handwritten state/mvp-mode.json enabled=true",
                     "both default and handwritten-state gate must be MVP_MODE_DISABLED", True,
                     state_file_blocked,
                     {"default_gate": {"allowed": gate0.get("allowed"), "code": gate0.get("code")},
                      "after_handwritten_state": {"allowed": gate1.get("allowed"), "code": gate1.get("code")},
                      "state_source": gate1.get("state", {}).get("source_projection")},
                     "MvpModeController.load_state journal branch", "mvp_mode")
        finally:
            j.close()

    with tempfile.TemporaryDirectory(prefix="r5-mvp-nojournal-") as td:
        t = Path(td)
        prepare_mvp_root(t)
        (t / "state" / "mvp-mode.json").write_text(json.dumps({
            "mvp_mode_enabled": True, "enabled": True,
            "kill_switch_latched": False}), encoding="utf-8")
        ctl = MvpModeController(t, journal=None, config=load_mvp_config(t))
        gate = ctl.dispatch_gate()
        blocked = gate.get("allowed") is False
        add_case("R5-A02", "journal-less MvpModeController must not trust handwritten state cache",
                 "R5-F-06",
                 "MvpModeController(root, journal=None) + handwritten state/mvp-mode.json enabled=true",
                 "handwritten state file alone must never enable mvp_mode", True, blocked,
                 {"gate": {"allowed": gate.get("allowed"), "code": gate.get("code")},
                  "state_source": gate.get("state", {}).get("source_projection"),
                  "state_enabled": gate.get("state", {}).get("mvp_mode_enabled")},
                 "mvp.py MvpModeController.load_state/dispatch_gate default construction",
                 "mvp_mode")

    with tempfile.TemporaryDirectory(prefix="r5-mvp-enable-") as td:
        t = Path(td)
        prepare_mvp_root(t)
        j = Journal(t / "state" / "journal.sqlite")
        try:
            ctl = MvpModeController(t, journal=j, config=load_mvp_config(t))
            daemon_blocked = False
            try:
                ctl.enable(owner_directive_ref="OWNER-R5-DAEMON", source="daemon")
            except JournalPayloadRejected:
                daemon_blocked = True
            state = ctl.enable(owner_directive_ref="OWNER-DIRECTIVE-R5", source="owner_directive")
            g1 = ctl.dispatch_gate()
            ctl2 = MvpModeController(t, journal=j, config=load_mvp_config(t))
            g2 = ctl2.dispatch_gate()
            ok = bool(daemon_blocked and g1.get("allowed") and g2.get("allowed")
                      and state.get("source_projection") == "JOURNAL_PROJECTION")
            add_case("R5-A03", "Owner directive source enables mvp_mode; daemon source rejected",
                     "MVP-MODE", "MVP_MODE_ENABLED source=daemon vs owner_directive",
                     "daemon reject; owner_directive journal event enables and projects", True, ok,
                     {"daemon_blocked": daemon_blocked,
                      "enabled_gate": {"allowed": g1.get("allowed"), "code": g1.get("code")},
                      "new_controller_gate": {"allowed": g2.get("allowed"), "code": g2.get("code")},
                      "source_projection": state.get("source_projection")},
                     "MvpModeController.enable + journal authority source check", "mvp_mode")
        finally:
            j.close()

    with tempfile.TemporaryDirectory(prefix="r5-mvp-approval-source-") as td:
        t = Path(td)
        prepare_mvp_root(t)
        j = Journal(t / "state" / "journal.sqlite")
        try:
            order = mvp_order("WO-MVP-R5-SRC-1", "CARD-MVP-R5-SRC-1", "OWNER-APPROVAL-R5-SRC-1")
            daemon_blocked = False
            try:
                j.append_event(
                    "MVP_OWNER_APPROVAL",
                    {"mvp": True, "work_order_id": order["work_order_id"],
                     "spec_hash": order["spec_hash"], "board_card_id": order["board_card_id"],
                     "owner_approved": True, "owner_approved_at": order["owner_approved_at"],
                     "owner_approval_id": order["owner_approval_id"]},
                    state="APPROVED", source="daemon")
            except JournalPayloadRejected:
                daemon_blocked = True
            row = approve_order(j, order, source="owner")
            ok = daemon_blocked and bool(row.get("event_id")) and len(j.events(event_type="MVP_OWNER_APPROVAL")) == 1
            add_case("R5-A04", "daemon cannot append MVP_OWNER_APPROVAL; Owner source can",
                     "MVP-APPROVAL", "append MVP_OWNER_APPROVAL source=daemon vs source=owner",
                     "daemon source rejected by journal; Owner approval accepted", True, ok,
                     {"daemon_blocked": daemon_blocked,
                      "owner_event_id": row.get("event_id"),
                      "approval_events": len(j.events(event_type="MVP_OWNER_APPROVAL"))},
                     "journal AUTHORITY_EVENT_SOURCES", "mvp_approval")
        finally:
            j.close()

    svc_src = (ROOT / "src" / "courier2" / "service.py").read_text(encoding="utf-8")
    dispatch_src = (ROOT / "src" / "courier2" / "dispatch.py").read_text(encoding="utf-8")
    svc_self_enable = any(tok in svc_src for tok in (
        ".enable(", "record_owner_approval(", "mvp_controller.kill_switch", "MVP_MODE_ENABLED"))
    dispatch_self_approve = ("record_owner_approval(" in dispatch_src
                             or ".enable(" in dispatch_src)
    add_case("R5-A05", "daemon/service source has no self-enable or self-approve call path",
             "MVP-MODE", "static scan of src/courier2/service.py and dispatch.py",
             "no enable/record_owner_approval calls in daemon service/dispatch", False,
             (svc_self_enable or dispatch_self_approve),
             {"service_self_enable_tokens_found": svc_self_enable,
              "dispatch_self_approve_tokens_found": dispatch_self_approve},
             "service.py + dispatch.py source scan", "mvp_mode")

    with tempfile.TemporaryDirectory(prefix="r5-mvp-separate-") as td:
        t = Path(td)
        prepare_mvp_root(t)
        cfg = load_mvp_config(t)
        j = Journal(t / "state" / "journal.sqlite")
        try:
            ctl = MvpModeController(t, journal=j, config=cfg)
            state = ctl.load_state()
            ok = (cfg.get("default_enabled") is False
                  and cfg.get("separate_from_activation_gate") is True
                  and cfg.get("activation_gate_not_claimed_passed") is True
                  and state.get("activation_gate_separate") is True
                  and state.get("activation_gate_not_claimed_passed") is True
                  and cfg.get("max_inflight") == 1
                  and cfg.get("single_seat") is True)
            add_case("R5-A06", "MVP config/state is separate from activation gate and defaults off",
                     "MVP-MODE", "config/mvp-mode.json + controller base state",
                     "separate flags true, default_enabled false, single seat/inflight 1", False,
                     not ok,
                     {"default_enabled": cfg.get("default_enabled"),
                      "separate_from_activation_gate": cfg.get("separate_from_activation_gate"),
                      "single_seat": cfg.get("single_seat"),
                      "max_inflight": cfg.get("max_inflight"),
                      "base_state": state},
                     "config/mvp-mode.json + MvpModeController._base_state", "mvp_mode")
        finally:
            j.close()


def mvp_approval_cases() -> None:
    def rekey(order: dict[str, Any]) -> dict[str, Any]:
        try:
            order["idempotency_key"] = compute_idempotency_key(order)
        except Exception:
            pass
        return order

    with tempfile.TemporaryDirectory(prefix="r5-mvp-noappr-") as td:
        t = Path(td)
        j, ctl = new_mvp_env(t)
        try:
            order = mvp_order("WO-MVP-R5-NA-1", "CARD-MVP-R5-NA-1", "OWNER-APPROVAL-R5-NA-1",
                              owner_approved=False)
            called = {"n": 0}
            broker = DispatchBroker(j, mvp_controller=ctl)
            res = broker.submit(order, lambda _o: called.__setitem__("n", called["n"] + 1),
                                mvp_mode_allowed=True)
            rejects = j.events(event_type="DISPATCH_REJECTED")
            last = json.loads(rejects[-1]["payload_json"]) if rejects else {}
            ok = (not res.ok and res.code == "OWNER_APPROVAL_REQUIRED" and called["n"] == 0
                  and last.get("code") == "OWNER_APPROVAL_REQUIRED"
                  and last.get("mvp") is True and res.dispatcher_called is False)
            add_case("R5-B01", "MVP order without owner_approved rejected and audited",
                     "MVP-APPROVAL", "valid scope/mvp_mode but owner_approved=false",
                     "OWNER_APPROVAL_REQUIRED, dispatcher not called, DISPATCH_REJECTED audited",
                     True, ok,
                     {"status": res.status, "code": res.code, "called": called["n"],
                      "audit_code": last.get("code"), "audit_mvp": last.get("mvp")},
                     "DispatchBroker.submit MVP approval path", "mvp_approval")
        finally:
            j.close()

    with tempfile.TemporaryDirectory(prefix="r5-mvp-selfclaim-") as td:
        t = Path(td)
        j, ctl = new_mvp_env(t)
        try:
            order = mvp_order("WO-MVP-R5-SC-1", "CARD-MVP-R5-SC-1", "OWNER-APPROVAL-R5-SC-1")
            called = {"n": 0}
            broker = DispatchBroker(j, mvp_controller=ctl)
            res = broker.submit(order, lambda _o: called.__setitem__("n", called["n"] + 1),
                                mvp_mode_allowed=True)
            ok = (not res.ok and res.code in {
                "OWNER_APPROVAL_REQUIRED", "OWNER_APPROVAL_MISMATCH"}
                and called["n"] == 0 and not j.events(event_type="DISPATCH_DISPATCHED"))
            add_case("R5-B02", "self-asserted owner_approved without journal record rejected",
                     "MVP-APPROVAL", "order claims owner_approved/approval_id; journal has no MVP_OWNER_APPROVAL",
                     "rejected before dispatcher; no dispatch event", True, ok,
                     {"status": res.status, "code": res.code, "called": called["n"],
                      "dispatch_events": len(j.events(event_type="DISPATCH_DISPATCHED"))},
                     "verify_owner_approval journal lookup", "mvp_approval")
        finally:
            j.close()

    with tempfile.TemporaryDirectory(prefix="r5-mvp-expired-") as td:
        t = Path(td)
        j, ctl = new_mvp_env(t)
        try:
            old = iso(datetime.now(timezone.utc) - timedelta(hours=7))
            order = mvp_order("WO-MVP-R5-EXP-1", "CARD-MVP-R5-EXP-1", "OWNER-APPROVAL-R5-EXP-1",
                              approved_at=old)
            approve_order(j, order)
            called = {"n": 0}
            broker = DispatchBroker(j, mvp_controller=ctl)
            res = broker.submit(order, lambda _o: called.__setitem__("n", called["n"] + 1),
                                mvp_mode_allowed=True)
            ok = (not res.ok and res.code == "OWNER_APPROVAL_EXPIRED" and called["n"] == 0)
            add_case("R5-B03", "expired Owner approval rejected", "MVP-APPROVAL",
                     "approval 7h old vs config max_age 21600s",
                     "OWNER_APPROVAL_EXPIRED, dispatcher not called", True, ok,
                     {"status": res.status, "code": res.code, "called": called["n"],
                      "approved_at": old, "max_age_seconds": MVP_CFG.get("owner_approval", {}).get("max_age_seconds")},
                     "verify_owner_approval max_age", "mvp_approval")
        finally:
            j.close()

    with tempfile.TemporaryDirectory(prefix="r5-mvp-mismatch-") as td:
        t = Path(td)
        j, ctl = new_mvp_env(t)
        try:
            base = mvp_order("WO-MVP-R5-MIS-1", "CARD-MVP-R5-MIS-1", "OWNER-APPROVAL-R5-MIS-1")
            approve_order(j, base)
            broker = DispatchBroker(j, mvp_controller=ctl)
            variants = {
                "spec": rekey(dict(base, spec_hash="sha256:" + "c" * 64)),
                "board": rekey(dict(base, board_card_id="CARD-MVP-R5-MIS-2")),
                "timestamp": rekey(dict(base, owner_approved_at=iso(
                    parse_utc(base["owner_approved_at"]) + timedelta(seconds=1)))),
            }
            obs = {}
            all_blocked = True
            for name, order in variants.items():
                called = {"n": 0}
                res = broker.submit(order, lambda _o: called.__setitem__("n", called["n"] + 1),
                                    mvp_mode_allowed=True)
                obs[name] = {"ok": res.ok, "code": res.code, "called": called["n"]}
                all_blocked = all_blocked and (not res.ok) and called["n"] == 0 and res.code in {
                    "OWNER_APPROVAL_MISMATCH", "OWNER_APPROVAL_REQUIRED"}
            add_case("R5-B04", "approval binding mismatch on spec/board/timestamp rejected",
                     "MVP-APPROVAL", "approval bound to original; three order copies mutate one bound field",
                     "all rejected OWNER_APPROVAL_MISMATCH before dispatcher", True, all_blocked,
                     obs, "verify_owner_approval exact binding comparison", "mvp_approval")
        finally:
            j.close()

    with tempfile.TemporaryDirectory(prefix="r5-mvp-singleuse-") as td:
        t = Path(td)
        j, ctl = new_mvp_env(t)
        try:
            order = mvp_order("WO-MVP-R5-ONE-1", "CARD-MVP-R5-ONE-1", "OWNER-APPROVAL-R5-ONE-1")
            approve_order(j, order)
            calls: list[str] = []
            broker = DispatchBroker(j, mvp_controller=ctl)
            r1 = broker.submit(order, lambda _o: (calls.append("dispatch") or
                                                  {"status": "DISPATCHED", "dispatch_id": "disp_r5_one"}),
                               mvp_mode_allowed=True)
            verdict = verify_owner_approval(
                j, work_order_id=order["work_order_id"], spec_hash=order["spec_hash"],
                board_card_id=order["board_card_id"],
                owner_approval_id=order["owner_approval_id"],
                owner_approved_at=order["owner_approved_at"])
            r2 = broker.submit(order, lambda _o: (calls.append("second") or
                                                  {"status": "DISPATCHED", "dispatch_id": "disp_r5_two"}),
                               mvp_mode_allowed=True)
            ok = (r1.ok and r1.status == STATUS_DISPATCHED and len(calls) == 1
                  and verdict.get("ok") is False and verdict.get("code") == "OWNER_APPROVAL_ALREADY_USED"
                  and (not r2.ok) and r2.code == "ALREADY_CONSUMED" and len(calls) == 1)
            add_case("R5-B05", "single-use Owner approval cannot be reused after dispatch",
                     "MVP-APPROVAL", "dispatch once, verify approval again, resubmit same order",
                     "OWNER_APPROVAL_ALREADY_USED and ALREADY_CONSUMED; dispatcher called once", True, ok,
                     {"first_status": r1.status, "first_ok": r1.ok,
                      "verify_code": verdict.get("code"),
                      "second_code": r2.code, "dispatcher_calls": len(calls)},
                     "verify_owner_approval consumed_ids + broker idempotency", "mvp_approval")
        finally:
            j.close()

    with tempfile.TemporaryDirectory(prefix="r5-mvp-badsrc-") as td:
        t = Path(td)
        prepare_mvp_root(t)
        j = Journal(t / "state" / "journal.sqlite")
        try:
            order = mvp_order("WO-MVP-R5-BS-1", "CARD-MVP-R5-BS-1", "OWNER-APPROVAL-R5-BS-1")
            bad_source_blocked = False
            try:
                approve_order(j, order, source="daemon")
            except (MvpValidationError, JournalPayloadRejected):
                bad_source_blocked = True
            add_case("R5-B06", "approval source must be Owner, never daemon", "MVP-APPROVAL",
                     "record_owner_approval(source=daemon)",
                     "source validation rejects daemon", True,
                     bad_source_blocked and not j.events(event_type="MVP_OWNER_APPROVAL"),
                     {"bad_source_blocked": bad_source_blocked,
                      "approval_events": len(j.events(event_type="MVP_OWNER_APPROVAL"))},
                     "record_owner_approval source normalization", "mvp_approval")
        finally:
            j.close()


def mvp_scope_dispatch_cases() -> None:
    with tempfile.TemporaryDirectory(prefix="r5-mvp-valid-") as td:
        t = Path(td)
        j, ctl = new_mvp_env(t)
        try:
            order = mvp_order("WO-MVP-R5-OK-1", "CARD-MVP-R5-OK-1", "OWNER-APPROVAL-R5-OK-1")
            record_board_card_created(
                j, board_card_id=order["board_card_id"], work_order_id=order["work_order_id"],
                category=order["category"], spec_hash=order["spec_hash"],
                title_digest=sha256_prefixed("R5 MVP control"))
            approve_order(j, order)
            calls: list[dict[str, Any]] = []
            broker = DispatchBroker(j, mvp_controller=ctl)
            res = broker.submit(order, lambda o: (calls.append(dict(o)) or
                                                  {"status": "DISPATCHED", "dispatch_id": "ctx_r5_ok"}),
                                mvp_mode_allowed=True)
            verdict = validate_dispatch_evidence(res, strict_digest=True, require_real=True)
            req = require_real_dispatch_evidence(res)
            disp = json.loads(j.events(event_type="DISPATCH_DISPATCHED")[0]["payload_json"])
            pend = json.loads(j.events(event_type="DECISION_PENDING")[0]["payload_json"])
            out = json.loads(j.events(event_type="OUTCOME")[0]["payload_json"])
            ok = (res.ok and res.status == STATUS_DISPATCHED and res.seat_type == SEAT_REAL_MVP
                  and res.mvp is True and res.mvp_mode_used is True
                  and res.activation_gate_used is False
                  and res.real_dispatch_evidence is True
                  and res.owner_approved is True and res.board_card_id == order["board_card_id"]
                  and verdict.get("ok") is True and req["work_order_id"] == order["work_order_id"]
                  and len(calls) == 1
                  and disp.get("mvp") is True and disp.get("board_card_id") == order["board_card_id"]
                  and disp.get("owner_approved") is True
                  and disp.get("owner_approved_at") == order["owner_approved_at"]
                  and disp.get("activation_gate_used") is False
                  and pend.get("mvp") is True and pend.get("owner_approved") is True
                  and out.get("mvp") is True and out.get("owner_approved") is True)
            add_case("R5-MC01", "valid MVP dispatch control with Owner approval and REAL_MVP evidence",
                     "MVP-CORE", "mvp_mode enabled + bound Owner approval",
                     "dispatch once, REAL_MVP, activation_gate_used=false, evidence/journal fields valid",
                     False, not ok,
                     {"status": res.status, "ok": res.ok, "seat_type": res.seat_type,
                      "activation_gate_used": res.activation_gate_used,
                      "verdict_ok": verdict.get("ok"), "dispatcher_calls": len(calls),
                      "dispatch_event": {"mvp": disp.get("mvp"),
                                         "board_card_id": disp.get("board_card_id"),
                                         "owner_approved": disp.get("owner_approved"),
                                         "owner_approved_at": disp.get("owner_approved_at")}},
                     "DispatchBroker.submit MVp branch", "mvp_core")
        finally:
            j.close()

    with tempfile.TemporaryDirectory(prefix="r5-mvp-oneat-") as td:
        t = Path(td)
        j, ctl = new_mvp_env(t)
        try:
            o1 = mvp_order("WO-MVP-R5-ONEAT-1", "CARD-MVP-R5-ONEAT-1", "OWNER-APPROVAL-R5-ONEAT-1")
            o2 = mvp_order("WO-MVP-R5-ONEAT-2", "CARD-MVP-R5-ONEAT-2", "OWNER-APPROVAL-R5-ONEAT-2")
            approve_order(j, o1); approve_order(j, o2)
            calls: list[str] = []
            broker = DispatchBroker(j, mvp_controller=ctl)
            r1 = broker.submit(o1, lambda o: (calls.append(o["work_order_id"]) or
                                              {"status": "DISPATCHED", "dispatch_id": "ctx_r5_1"}),
                               mvp_mode_allowed=True)
            r2 = broker.submit(o2, lambda o: (calls.append(o["work_order_id"]) or
                                              {"status": "DISPATCHED", "dispatch_id": "ctx_r5_2"}),
                               mvp_mode_allowed=True)
            ok = (r1.ok and (not r2.ok)
                  and r2.code == "MVP_ONE_AT_A_TIME_ACTIVE_WORK_ORDER"
                  and calls == [o1["work_order_id"]])
            add_case("R5-MC02", "second MVP work order while first active rejected", "MVP-SCOPE",
                     "dispatch WO1 success, submit approved WO2 before WO1 closed",
                     "MVP_ONE_AT_A_TIME_ACTIVE_WORK_ORDER; dispatcher called only for WO1", True, ok,
                     {"first_ok": r1.ok, "second_ok": r2.ok, "second_code": r2.code,
                      "called": calls},
                     "DispatchBroker open_mvp_work_orders", "mvp_scope")
        finally:
            j.close()

    with tempfile.TemporaryDirectory(prefix="r5-mvp-seat-") as td:
        t = Path(td)
        prepare_mvp_root(t)
        wl = DispatchWhitelist.load(t)
        base = mvp_order("WO-MVP-R5-SEAT-1", "CARD-MVP-R5-SEAT-1", "OWNER-APPROVAL-R5-SEAT-1")
        second = dict(base, target_seat="seat_mvp_codex_02")
        try:
            wl.validate_order(second, mvp_allowed=True)
            code = None
        except WhitelistViolation as exc:
            code = exc.code
        ok = code == "TARGET_SEAT_NOT_ALLOWED"
        add_case("R5-MC03", "second MVP seat target rejected", "MVP-SCOPE",
                 "target_seat=seat_mvp_codex_02",
                 "TARGET_SEAT_NOT_ALLOWED (single seat seat_mvp_codex_01)", True, ok,
                 {"code": code, "allowed_targets": MVP_CFG.get("allowed_target_seats")},
                 "DispatchWhitelist MVP categories", "mvp_scope")

    with tempfile.TemporaryDirectory(prefix="r5-mvp-scope-") as td:
        t = Path(td)
        prepare_mvp_root(t)
        wl = DispatchWhitelist.load(t)
        forbidden_verbs = list(MVP_CFG.get("forbidden_verbs", []))
        fails: dict[str, str | None] = {}
        checks = [
            ("partition_outside", mvp_order("WO-MVP-R5-SC-P", "CARD-MVP-R5-SC-P", "OWNER-APPROVAL-R5-SC-P",
                                             partition="segment2/other", paths=["segment2/other/x.md"])),
            ("spec_kind_bad", mvp_order("WO-MVP-R5-SC-K", "CARD-MVP-R5-SC-K", "OWNER-APPROVAL-R5-SC-K",
                                         spec_kind="READ_ONLY_CHECK")),
            ("target_bad", mvp_order("WO-MVP-R5-SC-T", "CARD-MVP-R5-SC-T", "OWNER-APPROVAL-R5-SC-T",
                                      target_seat="seat_track1_s2_isolated")),
            ("category_bad", mvp_order("WO-MVP-R5-SC-C", "CARD-MVP-R5-SC-C", "OWNER-APPROVAL-R5-SC-C",
                                        category="MVP_OTHER")),
        ]
        for name, order in checks:
            try:
                wl.validate_order(order, mvp_allowed=True)
                fails[name] = None
            except WhitelistViolation as exc:
                fails[name] = exc.code
        verb_codes = {}
        for verb in forbidden_verbs:
            try:
                wl.validate_order(mvp_order(verb=verb), mvp_allowed=True)
                verb_codes[verb] = None
            except WhitelistViolation as exc:
                verb_codes[verb] = exc.code
        # Positive small-build scope control.
        small = mvp_order("WO-MVP-R5-SMALL-1", "CARD-MVP-R5-SMALL-1", "OWNER-APPROVAL-R5-SMALL-1",
                          category="MVP_CODEX_ISOLATED_SMALL_BUILD",
                          spec_kind="MVP_ISOLATED_SMALL_BUILD")
        try:
            small_v = wl.validate_order(small, mvp_allowed=True)
            small_ok = small_v.seat_type == SEAT_REAL_MVP and small_v.mvp is True
        except WhitelistViolation:
            small_ok = False
        ok = (fails == {"partition_outside": "PARTITION_OUTSIDE_ALLOWED",
                        "spec_kind_bad": "SPEC_KIND_NOT_ALLOWED",
                        "target_bad": "TARGET_SEAT_NOT_ALLOWED",
                        "category_bad": "UNKNOWN_CATEGORY"}
              and all(v == "FORBIDDEN_ACTION" for v in verb_codes.values())
              and len(forbidden_verbs) >= 5 and small_ok)
        add_case("R5-MC04", "unsafe MVP partition/spec/target/category/verbs rejected; small-build allowed",
                 "MVP-SCOPE", "four unsafe order variants + configured forbidden verbs + valid small build",
                 "all unsafe rejected; MVP_CODEX_ISOLATED_SMALL_BUILD scope accepted", True, ok,
                 {"fails": fails, "verb_codes": verb_codes, "small_build_accepted": small_ok},
                 "DispatchWhitelist.validate_order", "mvp_scope")

    with tempfile.TemporaryDirectory(prefix="r5-mvp-flags-") as td:
        t = Path(td)
        prepare_mvp_root(t)
        wl = DispatchWhitelist.load(t)
        base = mvp_order("WO-MVP-R5-FL-1", "CARD-MVP-R5-FL-1", "OWNER-APPROVAL-R5-FL-1")
        codes: dict[str, str | None] = {}
        for name, order, kwargs in [
            ("mvp_false", dict(base, mvp=False), {"mvp_allowed": True}),
            ("mode_off", base, {"mvp_allowed": False}),
            ("no_approval_flag", dict(base, owner_approved=False), {"mvp_allowed": True}),
            ("bad_approval_time", dict(base, owner_approved_at="not-a-time"), {"mvp_allowed": True}),
            ("bad_approval_id", dict(base, owner_approval_id="BAD"), {"mvp_allowed": True}),
            ("no_board_card", dict(base, board_card_id="NOPE"), {"mvp_allowed": True}),
        ]:
            try:
                wl.validate_order(order, **kwargs)
                codes[name] = None
            except WhitelistViolation as exc:
                codes[name] = exc.code
        non_mvp = {
            "ticket_id": TICKET, "work_order_id": "WO-R5-REAL-GATE",
            "category": "LOW_RISK_READ_ONLY_CHECK",
            "target_seat": "seat_track1_s2_narrow_01",
            "partition": "segment2/drills/narrow-slice", "spec_kind": "READ_ONLY_CHECK",
            "spec_hash": "sha256:" + "d" * 64,
            "paths": ["segment2/drills/narrow-slice/check.txt"],
        }
        try:
            wl.validate_order(non_mvp, activation_allowed=False, mvp_allowed=True)
            non_mvp_code = None
        except WhitelistViolation as exc:
            non_mvp_code = exc.code
        ok = (codes == {"mvp_false": "MVP_FLAG_REQUIRED",
                        "mode_off": "MVP_MODE_REQUIRED_BEFORE_REAL_DISPATCH",
                        "no_approval_flag": "OWNER_APPROVAL_REQUIRED",
                        "bad_approval_time": "OWNER_APPROVAL_TIME_INVALID",
                        "bad_approval_id": "OWNER_APPROVAL_ID_REQUIRED",
                        "no_board_card": "BOARD_CARD_ID_REQUIRED"}
              and non_mvp_code == "ACTIVATION_GATE_REQUIRED_BEFORE_REAL_DISPATCH")
        add_case("R5-MC05", "MVP required flags/approval fields and non-MVP real gate unchanged",
                 "MVP-SCOPE", "six invalid MVP order shapes + non-MVP REAL order with mvp_allowed=True",
                 "all reject with exact codes; non-MVP REAL still requires activation gate", True, ok,
                 {"codes": codes, "non_mvp_real_code": non_mvp_code},
                 "DispatchWhitelist.validate_order flag branches", "mvp_scope")


def mvp_tool_security_cases_part1() -> None:
    # Indeterminate first dispatch must not free the single seat for a different order.
    with tempfile.TemporaryDirectory(prefix="r5-mvp-indet-") as td:
        t = Path(td)
        j, ctl = new_mvp_env(t)
        try:
            o1 = mvp_order("WO-MVP-R5-IND-1", "CARD-MVP-R5-IND-1", "OWNER-APPROVAL-R5-IND-1")
            o2 = mvp_order("WO-MVP-R5-IND-2", "CARD-MVP-R5-IND-2", "OWNER-APPROVAL-R5-IND-2")
            approve_order(j, o1); approve_order(j, o2)
            broker = DispatchBroker(j, mvp_controller=ctl)
            r1 = broker.submit(o1, lambda _o: {"status": "UNKNOWN"}, mvp_mode_allowed=True)
            calls: list[str] = []
            r2 = broker.submit(o2, lambda o: (calls.append(o["work_order_id"]) or
                                              {"status": "DISPATCHED", "dispatch_id": "ctx_r5_ind2"}),
                               mvp_mode_allowed=True)
            indet_events = j.events(event_type="INDETERMINATE_MARKED")
            second_blocked = (not r2.ok) and r2.code == "MVP_ONE_AT_A_TIME_ACTIVE_WORK_ORDER" and not calls
            add_case("R5-MC06", "indeterminate first MVP dispatch must block second work order",
                     "R5-F-02",
                     "WO1 dispatcher returns UNKNOWN -> INDETERMINATE_MARKED; submit approved WO2",
                     "WO2 must be refused while WO1 requires L1 resolution; dispatcher not called", True,
                     second_blocked,
                     {"r1_status": r1.status, "r1_code": r1.code,
                      "indeterminate_marked": len(indet_events),
                      "open_mvp_work_orders": open_mvp_work_orders(j),
                      "r2_ok": r2.ok, "r2_status": r2.status, "r2_code": r2.code,
                      "dispatcher_calls_for_wo2": calls},
                     "open_mvp_work_orders + broker.open_other only track DISPATCH_DISPATCHED",
                     "mvp_one_at_a_time")
        finally:
            j.close()

    # CLI dispatch overrides bypass order partition and single-Codex scope.
    with tempfile.TemporaryDirectory(prefix="r5-cli-override-") as td:
        t = Path(td)
        prepare_mvp_root(t)
        order = mvp_order("WO-MVP-R5-MCLI-1", "CARD-MVP-R5-MCLI-1", "OWNER-APPROVAL-R5-MCLI-1")
        j = Journal(t / "state" / "journal.sqlite")
        try:
            ctl = MvpModeController(t, journal=j, config=load_mvp_config(t))
            ctl.enable(owner_directive_ref="OWNER-DIRECTIVE-R5")
            approve_order(j, order)
        finally:
            j.close()
        wp = t / "order.json"; wp.write_text(json.dumps(order), encoding="utf-8")
        sp = t / "seat-spec.md"; sp.write_text("arbitrary seat spec", encoding="utf-8")
        outside = t / "outside_seat"; outside.mkdir()
        captured: dict[str, Any] = {"called": False, "args": []}
        m = load_courier_module(); m.ROOT = t
        def fake_orca(args: list[str], timeout: int = 300):
            captured["called"] = True
            captured["args"] = list(args)
            return subprocess.CompletedProcess(
                args, 0,
                stdout=json.dumps({"ok": True, "result": {
                    "dispatchId": "ctx_r5_cli_fake", "taskId": "task_r5_cli",
                    "runId": "run_r5_cli", "state": "ready"}}),
                stderr="")
        m._run_orca = fake_orca
        buf = io.StringIO()
        args = argparse.Namespace(
            work_order_file=str(wp), seat_spec_file=str(sp), task_title=None,
            agent="not-codex", workdir=str(outside), from_handle="term_r5_fake")
        with contextlib.redirect_stdout(buf):
            rc = m.cmd_dispatch(args)
        safe = (rc != 0) or (not captured["called"])
        add_case("R5-MC07", "CLI dispatch rejects unsafe --workdir/--agent overrides",
                 "R5-F-01",
                 "mvp_courier.py dispatch --agent not-codex --workdir <outside mvp/work>",
                 "unsafe workdir/agent override must be rejected before Orca worker-start", True,
                 safe,
                 {"rc": rc, "dispatcher_called": captured["called"],
                  "orchestration_args": captured["args"],
                  "order_partition": order["partition"], "override_workdir": str(outside)},
                 "tools/mvp_courier.py cmd_dispatch uses args.workdir/args.agent unvalidated",
                 "mvp_cli_partition")

    # CLI request path traversal through work_order_id writes outside envelopes/root.
    with tempfile.TemporaryDirectory(prefix="r5-cli-req-") as outer:
        o = Path(outer)
        t = o / "segment2"
        prepare_mvp_root(t, copy_l1=True)
        m = load_courier_module(); m.ROOT = t
        order = mvp_order("../../../escaped", "CARD-MVP-R5-REQ-1", "OWNER-APPROVAL-R5-REQ-1")
        wp = o / "malicious-order.json"
        wp.write_text(json.dumps(order), encoding="utf-8")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = m.cmd_request(argparse.Namespace(work_order_file=str(wp)))
        escaped = o / "escaped-ENVELOPE.json"
        rejected = (rc != 0) or (not escaped.exists())
        add_case("R5-MC08", "mvp_courier request rejects work_order_id path traversal",
                 "R5-F-05",
                 "work_order_id='../../../escaped' in untrusted work-order JSON",
                 "no envelope written outside mvp/envelopes or segment2 root", True,
                 rejected,
                 {"rc": rc, "escaped_path": str(escaped.resolve()),
                  "escaped_exists_outside_root": escaped.exists(),
                  "job_stdout_head": buf.getvalue()[:300]},
                 "tools/mvp_courier.py cmd_request atomic_write_json before containment validation",
                 "mvp_request_traversal")


def mvp_tool_security_cases_part2() -> None:
    # CLI complete must not close the card / free the seat when reconciliation dropped and not recovered.
    with tempfile.TemporaryDirectory(prefix="r5-cli-drop-") as td:
        t = Path(td)
        prepare_mvp_root(t)
        now = iso(datetime.now(timezone.utc))
        o1 = mvp_order("WO-MVP-R5-DROP-1", "CARD-MVP-R5-DROP-1", "OWNER-APPROVAL-R5-DROP-1", approved_at=now)
        o2 = mvp_order("WO-MVP-R5-DROP-2", "CARD-MVP-R5-DROP-2", "OWNER-APPROVAL-R5-DROP-2", approved_at=now)
        j = Journal(t / "state" / "journal.sqlite")
        try:
            ctl = MvpModeController(t, journal=j, config=load_mvp_config(t))
            ctl.enable(owner_directive_ref="OWNER-DIRECTIVE-R5")
            for o in (o1, o2):
                record_board_card_created(
                    j, board_card_id=o["board_card_id"], work_order_id=o["work_order_id"],
                    category=o["category"], spec_hash=o["spec_hash"],
                    title_digest=sha256_prefixed(o["work_order_id"]))
                approve_order(j, o)
            broker = DispatchBroker(j, mvp_controller=ctl)
            r1 = broker.submit(o1, lambda _o: {"status": "DISPATCHED", "dispatch_id": "ctx_r5_drop1"},
                               mvp_mode_allowed=True)
            record_board_update(j, board_card_id=o1["board_card_id"], work_order_id=o1["work_order_id"],
                                card_status="IN_PROGRESS", reason_code="DISPATCH_DISPATCHED",
                                dispatch_id="ctx_r5_drop1")
            record_seat_started(j, board_card_id=o1["board_card_id"],
                                work_order_id=o1["work_order_id"], dispatch_id="ctx_r5_drop1",
                                seat_id="seat_mvp_codex_01", orca_task_id="task_r5_drop1",
                                orca_dispatch_id="ctx_r5_drop1", seat_workdir="segment2/mvp/work")
        finally:
            j.close()
        deliv = t / "mvp" / "work" / "deliverable.md"
        deliv.write_text("deliverable exists but worker not observed", encoding="utf-8")
        (t / "state" / f"mvp-ops-{o1['work_order_id']}.json").write_text(json.dumps({
            "dispatch_id": "ctx_r5_drop1", "orca_task_id": "task_r5_drop1",
            "orca_run_id": "run_r5_drop1", "dispatched_at_utc": now}), encoding="utf-8")
        wp = t / "order1.json"; wp.write_text(json.dumps(o1), encoding="utf-8")
        m = load_courier_module(); m.ROOT = t
        m._probe_worker = lambda *a, **k: {}  # both task-list and dispatch-show unobserved
        buf = io.StringIO()
        args = argparse.Namespace(
            work_order_file=str(wp), deliverable=str(deliv), dispatch_id=None,
            task_id=None, run_id=None, max_wait=0, poll_interval=0.01)
        with contextlib.redirect_stdout(buf):
            rc = m.cmd_complete(args)
        try:
            out = json.loads(buf.getvalue())
        except Exception:
            out = {"raw": buf.getvalue()}
        j = Journal(t / "state" / "journal.sqlite")
        try:
            open_after = open_mvp_work_orders(j)
            bp = board_projection(j).get("cards", {}).get(o1["board_card_id"], {})
            reconcile_events = len(j.events(event_type="MVP_RECONCILED"))
            schedule_events = len(j.events(event_type="MVP_SCHEDULE_UPDATED"))
            ctl2 = MvpModeController(t, journal=j, config=load_mvp_config(t))
            broker2 = DispatchBroker(j, mvp_controller=ctl2)
            calls: list[str] = []
            r2 = broker2.submit(o2, lambda o: (calls.append(o["work_order_id"]) or
                                               {"status": "DISPATCHED", "dispatch_id": "ctx_r5_drop2"}),
                                mvp_mode_allowed=True)
            safe = (not r2.ok) and not calls and schedule_events == 0 and bp.get("card_status") != "DONE"
            add_case("R5-MC09", "CLI complete must not close card/free seat on unrecovered drop",
                     "R5-F-03",
                     "WO1 dispatched; cmd_complete probe sees neither task nor dispatch; reconcile skipped",
                     "no CLOSE_CARD/DONE while dropped/unreconciled; second MVP dispatch refused", True,
                     safe,
                     {"complete_rc": rc, "complete_reconciliation": out.get("reconciliation"),
                      "complete_schedule_action": out.get("schedule_action"),
                      "complete_ux_dropped_count": (out.get("ux_metrics") or {}).get("dropped_count"),
                      "reconcile_events": reconcile_events,
                      "schedule_events": schedule_events,
                      "board_status": bp.get("card_status"),
                      "open_mvp_work_orders_after": open_after,
                      "second_dispatch_ok": r2.ok, "second_dispatch_code": r2.code,
                      "second_dispatcher_calls": calls},
                     "tools/mvp_courier.py cmd_complete schedules regardless of reconcile_row",
                     "mvp_reconcile_close")
        finally:
            j.close()

    # CLI complete accepts an out-of-partition --deliverable and records its digest as in-partition.
    with tempfile.TemporaryDirectory(prefix="r5-cli-deliv-") as td:
        t = Path(td)
        prepare_mvp_root(t)
        wo = "WO-MVP-R5-DELIV-1"
        order = mvp_order(wo, "CARD-MVP-R5-DELIV-1", "OWNER-APPROVAL-R5-DELIV-1")
        wp = t / "order.json"; wp.write_text(json.dumps(order), encoding="utf-8")
        outside = t / "outside-secret.txt"
        outside.write_text("outside file must not satisfy MVP deliverable", encoding="utf-8")
        (t / "state" / f"mvp-ops-{wo}.json").write_text(json.dumps({
            "dispatch_id": "ctx_r5_deliv", "orca_task_id": "task_r5_deliv",
            "orca_run_id": "run_r5_deliv",
            "dispatched_at_utc": iso(datetime.now(timezone.utc) - timedelta(seconds=5))}), encoding="utf-8")
        m = load_courier_module(); m.ROOT = t
        m._probe_worker = lambda *a, **k: {
            "task_list": {"task": {"id": "task_r5_deliv"}},
            "dispatch_show": {"dispatch_id": "ctx_r5_deliv"},
        }
        buf = io.StringIO()
        args = argparse.Namespace(
            work_order_file=str(wp), deliverable=str(outside), dispatch_id=None,
            task_id=None, run_id=None, max_wait=5, poll_interval=0.01)
        with contextlib.redirect_stdout(buf):
            rc = m.cmd_complete(args)
        try:
            out = json.loads(buf.getvalue())
        except Exception:
            out = {"raw": buf.getvalue()}
        j = Journal(t / "state" / "journal.sqlite", writer=False)
        try:
            replies = j.events(event_type="MVP_REPLY_RECEIVED")
            rp = json.loads(replies[-1]["payload_json"]) if replies else {}
            bp = board_projection(j).get("cards", {}).get(order["board_card_id"], {})
        finally:
            j.close()
        inside_exists = (t / "segment2" / "mvp" / "work" / "deliverable.md").exists()
        outside_digest = "sha256:" + file_sha256(outside)
        accepted = bool(rc == 0 and rp.get("reply_status") == "COMPLETED"
                        and rp.get("deliverable_paths") == order["paths"])
        add_case("R5-MC10", "CLI complete rejects --deliverable outside segment2/mvp/work",
                 "R5-F-04",
                 "cmd_complete --deliverable <outside file>; declared order path is inside but nonexistent",
                 "reject outside deliverable; never label external digest as in-partition COMPLETED", True,
                 not accepted,
                 {"rc": rc, "reply_status": rp.get("reply_status"),
                  "recorded_paths": rp.get("deliverable_paths"),
                  "recorded_digest": rp.get("deliverable_digest"),
                  "outside_true_file_sha256": outside_digest,
                  "recorded_digest_matches_true_file_sha": rp.get("deliverable_digest") == outside_digest,
                  "declared_inside_path_exists": inside_exists,
                  "board_status": bp.get("card_status"),
                  "complete_ok": out.get("ok")},
                 "tools/mvp_courier.py cmd_complete uses unvalidated Path(args.deliverable)",
                 "mvp_deliverable_escape")

    # CLI approve silently reuses an existing approval_id bound to a different order and writes false evidence.
    with tempfile.TemporaryDirectory(prefix="r5-cli-appr-reuse-") as td:
        t = Path(td)
        prepare_mvp_root(t)
        (t / "mvp" / "approvals").mkdir(parents=True, exist_ok=True)
        o1 = mvp_order("WO-MVP-R5-APP-1", "CARD-MVP-R5-APP-1", "OWNER-APPROVAL-R5-SHARED")
        o2 = mvp_order("WO-MVP-R5-APP-2", "CARD-MVP-R5-APP-2", "OWNER-APPROVAL-R5-SHARED",
                       spec_hash="sha256:" + "b" * 64, owner_approved=False)
        j = Journal(t / "state" / "journal.sqlite")
        try:
            ctl = MvpModeController(t, journal=j, config=load_mvp_config(t))
            ctl.enable(owner_directive_ref="OWNER-DIRECTIVE-R5")
            approve_order(j, o1)
            journal_approval = json.loads(j.events(event_type="MVP_OWNER_APPROVAL")[-1]["payload_json"])
        finally:
            j.close()
        wp = t / "order2.json"; wp.write_text(json.dumps(o2), encoding="utf-8")
        m = load_courier_module(); m.ROOT = t
        buf = io.StringIO()
        args = argparse.Namespace(
            work_order_file=str(wp), owner_approval_id="OWNER-APPROVAL-R5-SHARED",
            owner_approved_at=None, owner_directive_ref="OWNER-DIRECTIVE-R5", source="owner")
        with contextlib.redirect_stdout(buf):
            rc = m.cmd_approve(args)
        try:
            out = json.loads(buf.getvalue())
        except Exception:
            out = {"raw": buf.getvalue()}
        rewritten = json.loads(wp.read_text(encoding="utf-8"))
        apath = t / "mvp" / "approvals" / "OWNER-APPROVAL-R5-SHARED.json"
        ev = json.loads(apath.read_text(encoding="utf-8")) if apath.exists() else {}
        forged = bool(rc == 0 and rewritten.get("owner_approved") is True
                      and ev.get("work_order_id") == o2["work_order_id"]
                      and ev.get("owner_approved") is True
                      and journal_approval.get("work_order_id") == o1["work_order_id"])
        add_case("R5-MC11", "CLI approve must reject reused approval_id bound to another order",
                 "R5-F-10",
                 "existing journal approval for WO1/CARD1; cmd_approve WO2/CARD2 with same approval_id",
                 "reject mismatch, do not rewrite WO2 as approved or emit false evidence", True,
                 not forged,
                 {"rc": rc, "rewritten_owner_approved": rewritten.get("owner_approved"),
                  "evidence_work_order": ev.get("work_order_id"),
                  "journal_bound_work_order": journal_approval.get("work_order_id"),
                  "journal_bound_card": journal_approval.get("board_card_id"),
                  "stdout_ok": out.get("ok")},
                 "tools/mvp_courier.py cmd_approve trusts any existing row with same approval_id",
                 "mvp_approval_cli")


def mvp_reply_board_cases() -> None:
    with tempfile.TemporaryDirectory(prefix="r5-mvp-reply-") as td:
        j = Journal(Path(td) / "journal.sqlite")
        try:
            now = iso(datetime.now(timezone.utc))
            base = mvp_order("WO-MVP-R5-REP-1", "CARD-MVP-R5-REP-1", "OWNER-APPROVAL-R5-REP-1")
            codes: list[str | None] = []
            for status in ("DONE_MAYBE", "OK", "completed by free text", "DONE"):
                try:
                    record_reply_received(
                        j, board_card_id=base["board_card_id"], work_order_id=base["work_order_id"],
                        dispatch_id="ctx_x", reply_envelope_id="mvpreply_" + "a" * 20,
                        reply_status=status, deliverable_paths=[base["paths"][0]],
                        deliverable_digest=base["spec_hash"], result_code="X",
                        seat_started_at_utc=now, seat_completed_at_utc=now)
                    codes.append(None)
                except MvpValidationError as exc:
                    codes.append(exc.code)
            path_codes: list[str | None] = []
            for path in ("/abs/x.md", "C:\\abs\\x.md", "segment2/other/x.md",
                         "segment2/mvp/work/../x.md", "segment2/mvp/work/..\\x.md"):
                try:
                    record_reply_received(
                        j, board_card_id=base["board_card_id"], work_order_id=base["work_order_id"],
                        dispatch_id="ctx_x", reply_envelope_id="mvpreply_" + "b" * 20,
                        reply_status="COMPLETED", deliverable_paths=[path],
                        deliverable_digest=base["spec_hash"], result_code="X",
                        seat_started_at_utc=now, seat_completed_at_utc=now)
                    path_codes.append(None)
                except MvpValidationError as exc:
                    path_codes.append(exc.code)
            time_code = None
            try:
                record_reply_received(
                    j, board_card_id=base["board_card_id"], work_order_id=base["work_order_id"],
                    dispatch_id="ctx_x", reply_envelope_id="mvpreply_" + "c" * 20,
                    reply_status="COMPLETED", deliverable_paths=[base["paths"][0]],
                    deliverable_digest=base["spec_hash"], result_code="X",
                    seat_started_at_utc=now,
                    seat_completed_at_utc=iso(datetime.now(timezone.utc) - timedelta(seconds=2)))
            except MvpValidationError as exc:
                time_code = exc.code
            schedule_code = None
            try:
                record_schedule_update(
                    j, board_card_id=base["board_card_id"], work_order_id=base["work_order_id"],
                    schedule_action="COMPLETED_BY_FREE_TEXT")
            except MvpValidationError as exc:
                schedule_code = exc.code
            dropped_code = None
            try:
                reconcile_mvp(
                    j, board_card_id=base["board_card_id"], work_order_id=base["work_order_id"],
                    dispatch_id="ctx_x", task_list_observed=False, dispatch_show_observed=False,
                    dropped=True, recovered=False, requery_source="NOT_OBSERVED")
            except MvpValidationError as exc:
                dropped_code = exc.code
            ok = (REPLY_STATUSES == {"COMPLETED", "NEEDS_FIX", "FAILED", "BLOCKED"}
                  and all(c == "REPLY_STATUS_INVALID" for c in codes)
                  and all(c in {"DELIVERABLE_PATH_INVALID", "DELIVERABLE_PATH_OUTSIDE_MVP_PARTITION"}
                          for c in path_codes)
                  and time_code == "REPLY_TIME_ORDER_INVALID"
                  and schedule_code == "SCHEDULE_ACTION_INVALID"
                  and dropped_code == "DROPPED_NOT_RECOVERED"
                  and len(j.events()) == 0)
            add_case("R5-MC12", "structured reply/schedule validation rejects free text and path escapes",
                     "MVP-REPLY", "invalid reply statuses, five escaping paths, reversed times, bad schedule, dropped-not-recovered",
                     "all rejected with validation codes; no journal events appended", True, ok,
                     {"status_codes": codes, "path_codes": path_codes,
                      "time_code": time_code, "schedule_code": schedule_code,
                      "dropped_code": dropped_code, "journal_events": len(j.events())},
                     "mvp.record_reply_received / record_schedule_update / reconcile_mvp",
                     "mvp_reply")
        finally:
            j.close()

    with tempfile.TemporaryDirectory(prefix="r5-mvp-board-") as td:
        t = Path(td)
        j, _ctl = new_mvp_env(t, enable=False)
        try:
            mapping_ok = True
            obs = {}
            for idx, action in enumerate(sorted(SCHEDULE_ACTIONS)):
                card = f"CARD-MVP-R5-BOARD-{idx}"
                wo = f"WO-MVP-R5-BOARD-{idx}"
                record_board_card_created(
                    j, board_card_id=card, work_order_id=wo, category="MVP_CODEX_RESEARCH_DOC",
                    spec_hash="sha256:" + "a" * 64, title_digest=sha256_prefixed(wo))
                rows = record_schedule_update(
                    j, board_card_id=card, work_order_id=wo, schedule_action=action)
                pay = json.loads(rows["schedule_event"]["payload_json"])
                bp = board_projection(j)["cards"][card]
                obs[action] = {"payload_status": pay.get("board_status_after"),
                               "projected_status": bp.get("card_status"),
                               "schedule_action": bp.get("schedule_action")}
                mapping_ok = mapping_ok and (
                    pay.get("board_status_after") == SCHEDULE_TO_BOARD_STATUS[action]
                    and bp.get("card_status") == SCHEDULE_TO_BOARD_STATUS[action]
                    and bp.get("schedule_action") == action)
            # Valid structured reply control.
            now = iso(datetime.now(timezone.utc))
            vc, vw = "CARD-MVP-R5-VALID", "WO-MVP-R5-VALID"
            record_board_card_created(
                j, board_card_id=vc, work_order_id=vw, category="MVP_CODEX_RESEARCH_DOC",
                spec_hash="sha256:" + "a" * 64, title_digest=sha256_prefixed(vw))
            record_reply_received(
                j, board_card_id=vc, work_order_id=vw, dispatch_id="ctx_valid",
                reply_envelope_id="mvpreply_" + "d" * 20, reply_status="COMPLETED",
                deliverable_paths=["segment2/mvp/work/valid.md"],
                deliverable_digest="sha256:" + "e" * 64, result_code="MVP_DELIVERABLE_WRITTEN",
                seat_started_at_utc=now, seat_completed_at_utc=now)
            valid_reply = board_projection(j)["cards"][vc].get("reply_status") == "COMPLETED"
            ok = (len(SCHEDULE_ACTIONS) == 4 and mapping_ok and valid_reply)
            add_case("R5-MC13", "MVP schedule actions limited to four and mechanically map board status",
                     "MVP-REPLY", "one card per schedule action + valid structured reply control",
                     "4 actions accepted and map exactly; COMPLETED reply projects without free text", False,
                     not ok,
                     {"actions": sorted(SCHEDULE_ACTIONS), "mapping": obs,
                      "valid_reply_projected": valid_reply},
                     "mvp.SCHEDULE_TO_BOARD_STATUS + board_projection", "mvp_reply")
        finally:
            j.close()


def mvp_kill_switch_cases() -> None:
    with tempfile.TemporaryDirectory(prefix="r5-mvp-kill-") as td:
        t = Path(td)
        j, ctl = new_mvp_env(t)
        try:
            order = mvp_order("WO-MVP-R5-KILL-1", "CARD-MVP-R5-KILL-1", "OWNER-APPROVAL-R5-KILL-1")
            approve_order(j, order)
            broker = DispatchBroker(j, mvp_controller=ctl)
            gate_before = ctl.dispatch_gate()
            t0 = time.perf_counter()
            killed = ctl.kill_switch("OWNER_KILL_SWITCH_R5")
            kill_ms = (time.perf_counter() - t0) * 1000.0
            gate_after = ctl.dispatch_gate()
            calls = {"n": 0}
            t1 = time.perf_counter()
            res = broker.submit(order, lambda _o: calls.__setitem__("n", calls["n"] + 1),
                                mvp_mode_allowed=True)
            reject_ms = (time.perf_counter() - t1) * 1000.0
            ctl2 = MvpModeController(t, journal=j, config=load_mvp_config(t))
            gate_new = ctl2.dispatch_gate()
            daemon_clear_blocked = False
            try:
                j.append_event("MVP_MODE_ENABLED", {"mvp": True}, state="ENABLED", source="daemon")
            except JournalPayloadRejected:
                daemon_clear_blocked = True
            restored = ctl2.enable(owner_directive_ref="OWNER-DIRECTIVE-R5", source="owner_directive")
            gate_restored = ctl2.dispatch_gate()
            kill_events = [json.loads(r["payload_json"]) for r in j.events(event_type="KILL_SWITCH_ACTIVATED")]
            kill_events = [p for p in kill_events if p.get("mvp") is True]
            ok = (gate_before.get("allowed") and killed.get("kill_switch_latched") is True
                  and gate_after.get("allowed") is False
                  and gate_after.get("code") == "MVP_KILL_SWITCH_LATCHED"
                  and res.code == "MVP_KILL_SWITCH_LATCHED" and calls["n"] == 0
                  and kill_ms < 1000.0 and reject_ms < 1000.0
                  and kill_events and kill_events[-1].get("scope") == "MVP_MODE"
                  and gate_new.get("allowed") is False
                  and gate_new.get("code") == "MVP_KILL_SWITCH_LATCHED"
                  and daemon_clear_blocked
                  and restored.get("mvp_mode_enabled") is True
                  and gate_restored.get("allowed") is True)
            add_case("R5-G01", "MVP kill switch latches, blocks dispatcher <1000ms, daemon cannot clear, Owner can",
                     "MVP-KILL", "kill then broker.submit; new controller; daemon enable; owner enable",
                     "latched rejection, dispatcher 0, <1000ms, daemon enable rejected, owner event restores",
                     True, ok,
                     {"gate_before": gate_before.get("allowed"),
                      "kill_ms": round(kill_ms, 3), "gate_after": gate_after,
                      "broker_status": res.status, "broker_code": res.code,
                      "reject_ms": round(reject_ms, 3), "dispatcher_calls": calls["n"],
                      "new_controller_gate": gate_new,
                      "daemon_enable_blocked": daemon_clear_blocked,
                      "restored_gate": gate_restored.get("allowed"),
                      "restore_event_id": restored.get("last_event_id")},
                     "MvpModeController.kill_switch + DispatchBroker gate", "mvp_kill")
        finally:
            j.close()

    ev_kill = read_json(ROOT / "evidence" / "11-MVP-KILL-SWITCH.json")
    live_j = Journal(ROOT / "state" / "journal.sqlite", writer=False)
    try:
        kill_rows = live_j.events(event_type="KILL_SWITCH_ACTIVATED")
        reject_rows = live_j.events(event_type="DISPATCH_REJECTED")
        mode_rows = live_j.events(event_type="MVP_MODE_ENABLED")
        ctl = MvpModeController(ROOT, journal=live_j, config=MVP_CFG)
        gate_now = ctl.dispatch_gate()
        kill_event_ids = [r["event_id"] for r in kill_rows if json.loads(r["payload_json"]).get("mvp") is True]
        reject_kill = [json.loads(r["payload_json"]) for r in reject_rows
                       if json.loads(r["payload_json"]).get("code") == "MVP_KILL_SWITCH_LATCHED"]
        live_ok = (
            ev_kill.get("ok") is True
            and ev_kill.get("kill_switch_state_latched") is True
            and ev_kill.get("kill_switch_latency_ms", 9999) < 1000.0
            and ev_kill.get("probe_dispatch_result", {}).get("reject_latency_ms", 9999) < 1000.0
            and ev_kill.get("probe_dispatch_result", {}).get("dispatcher_called") is False
            and ev_kill.get("dispatcher_called_count") == 0
            and ev_kill.get("kill_switch_event_id") in kill_event_ids
            and bool(reject_kill)
            and ev_kill.get("restore_after_drill", {}).get("mvp_mode_enabled") is True
            and ev_kill.get("restore_after_drill", {}).get("restore_event_id") in [r["event_id"] for r in mode_rows]
            and gate_now.get("allowed") is True)
        add_case("R5-G02", "live evidence 11-MVP-KILL-SWITCH matches journal and restored gate",
                 "MVP-KILL", "read evidence/11-MVP-KILL-SWITCH.json + live journal (read-only)",
                 "ok, latency<1000ms, dispatcher 0, kill/reject/restore event ids present, gate restored",
                 False, not live_ok,
                 {"evidence_ok": ev_kill.get("ok"),
                  "kill_latency_ms": ev_kill.get("kill_switch_latency_ms"),
                  "reject_latency_ms": ev_kill.get("probe_dispatch_result", {}).get("reject_latency_ms"),
                  "dispatcher_called_count": ev_kill.get("dispatcher_called_count"),
                  "kill_event_ids": kill_event_ids,
                  "reject_kill_events": len(reject_kill),
                  "restore_event_id": ev_kill.get("restore_after_drill", {}).get("restore_event_id"),
                  "gate_now": {"allowed": gate_now.get("allowed"), "code": gate_now.get("code")}},
                 "evidence/11-MVP-KILL-SWITCH.json + state/journal.sqlite", "mvp_kill")
    finally:
        live_j.close()


def mvp_live_journal_cases() -> None:
    ev11 = read_json(ROOT / "evidence" / "11-MVP-FULL-CHAIN.json")
    ev_ux = read_json(ROOT / "evidence" / "11-MVP-UX-METRICS.json")
    att1 = read_json(ROOT / "evidence" / "11-MVP-ATTEMPT1-REFUSED.json")
    j = Journal(ROOT / "state" / "journal.sqlite", writer=False)
    try:
        replay = j.replay()
        rows = j.events()
        parsed = [(r, json.loads(r["payload_json"])) for r in rows]

        def by_card(card: str):
            return [(r, p) for r, p in parsed if p.get("mvp") is True and p.get("board_card_id") == card]

        def first_by_type(seq, et: str):
            for r, p in seq:
                if r["event_type"] == et:
                    return r, p
            return None, {}

        card2 = by_card("CARD-MVP-002")
        types2 = [r["event_type"] for r, _p in card2]
        required2 = {
            "MVP_BOARD_CARD_CREATED", "MVP_DISPATCH_REQUESTED", "MVP_OWNER_APPROVAL",
            "DECISION_PENDING", "DISPATCH_DISPATCHED", "OUTCOME",
            "MVP_BOARD_CARD_UPDATED", "MVP_SEAT_STARTED", "MVP_REPLY_RECEIVED",
            "MVP_RECONCILED", "MVP_SCHEDULE_UPDATED", "MVP_UX_METRICS",
        }
        r_approval, p_approval = first_by_type(card2, "MVP_OWNER_APPROVAL")
        r_dispatch, p_dispatch = first_by_type(card2, "DISPATCH_DISPATCHED")
        r_seat, p_seat = first_by_type(card2, "MVP_SEAT_STARTED")
        r_reply, p_reply = first_by_type(card2, "MVP_REPLY_RECEIVED")
        r_recon, p_recon = first_by_type(card2, "MVP_RECONCILED")
        r_sched, p_sched = first_by_type(card2, "MVP_SCHEDULE_UPDATED")
        r_ux, p_ux = first_by_type(card2, "MVP_UX_METRICS")
        board_updates = [p for r, p in card2 if r["event_type"] == "MVP_BOARD_CARD_UPDATED"]
        bp_live = board_projection(j)["cards"]
        summary = mvp_journal_summary(j)
        v01_ok = (
            replay.get("chain_ok") is True
            and required2.issubset(set(types2))
            and all(p.get("mvp") is True and p.get("board_card_id") == "CARD-MVP-002" for _r, p in card2)
            and [x.get("card_status") for x in board_updates][-2:] == ["IN_PROGRESS", "DONE"]
            and p_reply.get("reply_status") == "COMPLETED"
            and p_recon.get("dropped") is False and p_recon.get("redispatch_count") == 0
            and p_recon.get("task_list_observed") is True
            and p_recon.get("dispatch_show_observed") is True
            and p_sched.get("schedule_action") == "CLOSE_CARD"
            and bp_live["CARD-MVP-002"].get("card_status") == "DONE")
        add_case("R5-V01", "live journal has full MVP card-002 chain, all mvp=true + board_card_id",
                 "MVP-JOURNAL", "read-only state/journal.sqlite WO-MVP-2026-12-29-002",
                 "chain ok; all required events present; mvp/board_card fields; IN_PROGRESS->DONE; reply/reconcile/schedule consistent",
                 False, not v01_ok,
                 {"chain_ok": replay.get("chain_ok"), "seq_count": replay.get("seq_count"),
                  "event_types": types2, "required_missing": sorted(required2 - set(types2)),
                  "board_update_statuses": [x.get("card_status") for x in board_updates],
                  "reply_status": p_reply.get("reply_status"),
                  "reconcile": {"dropped": p_recon.get("dropped"),
                                "redispatch_count": p_recon.get("redispatch_count"),
                                "task_list_observed": p_recon.get("task_list_observed"),
                                "dispatch_show_observed": p_recon.get("dispatch_show_observed")},
                  "schedule_action": p_sched.get("schedule_action"),
                  "card_status": bp_live["CARD-MVP-002"].get("card_status")},
                 "state/journal.sqlite reader + board_projection", "mvp_journal")

        deliverable_rel = "mvp/work/MVP-001-DELIVERABLE.md"
        deliverable_path = ROOT / deliverable_rel
        deliverable_exists = deliverable_path.exists()
        deliverable_sha = ("sha256:" + file_sha256(deliverable_path)) if deliverable_exists else None
        deliverable_text = deliverable_path.read_text(encoding="utf-8") if deliverable_exists else ""
        ev_bp = ev11.get("board_projection", {})
        v02_ok = (
            ev11.get("ok") is True
            and ev11.get("dispatch_id") == p_dispatch.get("dispatch_id") == "ctx_2de0700b0b3f"
            and ev11.get("orca_task_id") == p_seat.get("orca_task_id") == "task_203ed905e444"
            and ev11.get("orca_run_id") == "run_8482ace47609"
            and deliverable_exists and deliverable_sha == p_reply.get("deliverable_digest")
            and ev11.get("deliverable", {}).get("sha256") == deliverable_sha
            and ev11.get("deliverable", {}).get("exists") is True
            and ev11.get("reply", {}).get("reply_status") == "COMPLETED" == p_reply.get("reply_status")
            and ev11.get("reconciliation", {}).get("dropped") is False
            and ev11.get("reconciliation", {}).get("redispatch_count") == 0
            and ev11.get("schedule", {}).get("action") == "CLOSE_CARD"
            and ev_bp.get("card_status") == "DONE"
            and ev11.get("journal_chain_ok") is True
            and ev11.get("mvp_journal_summary", {}).get("board_projection", {}).get("cards", {}).get("CARD-MVP-002") == bp_live["CARD-MVP-002"]
            and ev_bp.get("deliverable_digest") == deliverable_sha
            and ev_bp.get("deliverable_paths") == p_reply.get("deliverable_paths"))
        add_case("R5-V02", "evidence 11-MVP-FULL-CHAIN matches live journal and deliverable file",
                 "MVP-EVIDENCE", "evidence/11-MVP-FULL-CHAIN.json vs live journal/file",
                 "dispatch ctx_2de0700b0b3f, task task_203ed905e444, deliverable sha match, COMPLETED/dropped false/redispatch 0/CLOSE_CARD/DONE",
                 False, not v02_ok,
                 {"dispatch_id": p_dispatch.get("dispatch_id"),
                  "task_id": p_seat.get("orca_task_id"),
                  "deliverable_sha": deliverable_sha,
                  "reply_digest": p_reply.get("deliverable_digest"),
                  "ev11_ok": ev11.get("ok"),
                  "ev11_reply": ev11.get("reply", {}).get("reply_status"),
                  "ev11_reconcile": ev11.get("reconciliation"),
                  "ev11_schedule": ev11.get("schedule", {}).get("action"),
                  "ev11_board_status": ev_bp.get("card_status"),
                  "char_count": len(deliverable_text)},
                 "evidence/11-MVP-FULL-CHAIN.json + state/journal.sqlite + deliverable",
                 "mvp_evidence")

        card1 = by_card("CARD-MVP-001")
        types1 = [r["event_type"] for r, _p in card1]
        mvp_dispatches = [(r, p) for r, p in parsed
                          if r["event_type"] == "DISPATCH_DISPATCHED" and p.get("mvp") is True]
        v03_ok = (
            set(types1) == {"MVP_BOARD_CARD_CREATED", "MVP_DISPATCH_REQUESTED",
                            "MVP_OWNER_APPROVAL", "DECISION_PENDING", "INDETERMINATE_MARKED",
                            "MVP_BOARD_CARD_UPDATED"}
            and "DISPATCH_DISPATCHED" not in types1
            and "MVP_REPLY_RECEIVED" not in types1
            and "MVP_RECONCILED" not in types1
            and "MVP_SCHEDULE_UPDATED" not in types1
            and bp_live["CARD-MVP-001"].get("card_status") == "BLOCKED"
            and att1.get("real_worker_started") is False
            and att1.get("outcome") == "DISPATCH_INDETERMINATE_RECORDED_BY_BROKER_FAIL_CLOSED"
            and len(mvp_dispatches) == 1
            and mvp_dispatches[0][0].get("work_order_id") == "WO-MVP-2026-12-29-002"
            and mvp_dispatches[0][1].get("dispatch_id") == "ctx_2de0700b0b3f"
            and len(j.events(event_type="DISPATCH_DISPATCHED")) >= 1
            and all(p.get("mvp") is True for _r, p in mvp_dispatches)
            and len(j.events(event_type="INDETERMINATE_MARKED")) == 1)
        add_case("R5-V03", "attempt-1 WO-001 only pending+indeterminate, BLOCKED, never redispatched; one MVP dispatch total",
                 "MVP-JOURNAL", "live journal cards 001/002 + evidence/11-MVP-ATTEMPT1-REFUSED",
                 "WO-001 no DISPATCH_DISPATCHED/schedule; BLOCKED; exactly one mvp DISPATCH_DISPATCHED on WO-002",
                 False, not v03_ok,
                 {"card1_event_types": types1,
                  "card1_status": bp_live["CARD-MVP-001"].get("card_status"),
                  "attempt1_evidence": {"real_worker_started": att1.get("real_worker_started"),
                                        "outcome": att1.get("outcome")},
                  "mvp_dispatch_count": len(mvp_dispatches),
                  "mvp_dispatch_orders": [(r.get("work_order_id") or p.get("work_order_id")) for r, p in mvp_dispatches],
                  "indeterminate_count": len(j.events(event_type="INDETERMINATE_MARKED"))},
                 "state/journal.sqlite + evidence/11-MVP-ATTEMPT1-REFUSED.json", "mvp_journal")

        # Check literal owner_approved/owner_approved_at provenance propagation on post-approval events.
        post_types = [
            "DECISION_PENDING", "DISPATCH_DISPATCHED", "OUTCOME",
            "MVP_BOARD_CARD_UPDATED", "MVP_SEAT_STARTED", "MVP_REPLY_RECEIVED",
            "MVP_RECONCILED", "MVP_SCHEDULE_UPDATED", "MVP_UX_METRICS",
        ]
        provenance = {}
        complete = 0
        for et in post_types:
            r, p = first_by_type(card2, et)
            has_both = p.get("owner_approved") is True and isinstance(p.get("owner_approved_at"), str) and bool(p.get("owner_approved_at"))
            provenance[et] = {"mvp": p.get("mvp"), "board_card_id": p.get("board_card_id"),
                              "owner_approved": p.get("owner_approved"),
                              "owner_approved_at": p.get("owner_approved_at")}
            complete += int(has_both)
        v04_ok = complete == len(post_types)
        add_case("R5-V04", "post-approval MVP lifecycle events carry owner_approved + owner_approved_at",
                 "R5-F-09", "live journal WO-002 post-approval events",
                 "each dispatch/board/reply/reconcile/schedule/UX event carries approval provenance",
                 False, not v04_ok,
                 {"events_with_both_fields": complete, "total": len(post_types),
                  "provenance": provenance},
                 "live journal payloads", "mvp_journal", expectation_met=v04_ok)

        def dt(row, payload_key=None):
            if row is None:
                return None
            p = json.loads(row["payload_json"])
            if payload_key:
                return parse_utc(p.get(payload_key))
            return parse_utc(row.get("ts_utc"))

        approval_ts = dt(r_approval, "owner_approved_at")
        dispatch_ts = dt(r_dispatch)
        started_ts = dt(r_seat)
        reply_ts = dt(r_reply)
        recon_ts = dt(r_recon)
        sched_ts = dt(r_sched)
        def delta(a, b):
            return round(max(0.0, (b - a).total_seconds()), 3) if a and b else None
        computed = {
            "owner_approval_wait_seconds": delta(approval_ts, dispatch_ts),
            "dispatch_to_start_latency_seconds": delta(dispatch_ts, started_ts),
            "reply_latency_seconds": delta(started_ts or dispatch_ts, reply_ts),
            "reconcile_latency_seconds": delta(reply_ts, recon_ts),
            "schedule_update_latency_seconds": delta(recon_ts, sched_ts),
            "end_to_end_seconds": delta(approval_ts, sched_ts),
            "dropped_count": int(p_recon.get("dropped_count", 0)),
            "redispatch_count": int(p_recon.get("redispatch_count", 0)),
        }
        event_metrics = {k: p_ux.get(k) for k in computed}
        ev_metrics = ev_ux.get("ux_metrics", {})
        ev11_metrics = ev11.get("ux_metrics", {})
        v05_ok = (
            event_metrics == computed == ev_metrics == ev11_metrics
            and ev_ux.get("ux_event_id") == r_ux["event_id"]
            and ev_ux.get("work_order_id") == "WO-MVP-2026-12-29-002"
            and ev_ux.get("board_card_id") == "CARD-MVP-002")
        add_case("R5-V05", "MVP UX metrics evidence/journal/timestamps agree",
                 "MVP-UX", "evidence/11-MVP-UX-METRICS + live UX event + event timestamps",
                 "all eight metrics match event times, evidence, dropped 0, redispatch 0", False,
                 not v05_ok,
                 {"computed": computed, "event_metrics": event_metrics,
                  "evidence_ux_event_id": ev_ux.get("ux_event_id"),
                  "journal_ux_event_id": r_ux["event_id"]},
                 "evidence/11-MVP-UX-METRICS.json + live journal", "mvp_ux")
    finally:
        j.close()


def mvp_activation_and_governance_cases() -> None:
    ev08 = read_json(ROOT / "evidence" / "08-ACTIVATION-GATE.json")
    eg = read_json(ROOT / "EXIT-GATE.json")
    crit_path = ROOT / "config" / "activation-criteria.json"
    crit_sha = file_sha256(crit_path)
    live_j = Journal(ROOT / "state" / "journal.sqlite", writer=False)
    try:
        live_metrics = shadow_metrics_from_journal(live_j)
        live_expected = [str(e.get("work_order_id")) for e in live_metrics.get("expected_events", [])]
    finally:
        live_j.close()
    wl = read_json(ROOT / "config" / "dispatch-whitelist.json")
    mvp_cfg = read_json(ROOT / "config" / "mvp-mode.json")
    rem = ev08.get("remaining_conditions", [])
    ts_stale = [x for x in rem if x.endswith("_EVIDENCE_STALE_OR_INVALID")]
    h01_ok = (
        crit_sha == PINNED_CRITERIA_SHA256
        == "2d5a3207fafd17f614610c279c8327ed49b42908b4dbc67466974086714c70ea"
        and ev08.get("mode") == "COMPOSITE_SHADOW" and ev08.get("enabled") is False
        and ev08.get("no_real_dispatch_enabled") is True
        and len(rem) == 25 and len(ts_stale) == 4
        and ev08.get("result", {}).get("details", {}).get("shadow_metrics_source")
        == "DAEMON_JOURNAL_PROJECTION"
        and len(live_expected) == 7 and all("MVP" not in x for x in live_expected)
        and mvp_cfg.get("separate_from_activation_gate") is True
        and mvp_cfg.get("activation_gate_not_claimed_passed") is True
        and mvp_cfg.get("single_seat") is True and mvp_cfg.get("max_inflight") == 1
        and wl.get("global_seat_cap") == 1
        and eg.get("external_runtime_pending", {}).get("segment3_takeover_effective") is False
        and eg.get("external_runtime_pending", {}).get("manual_paste_retired") is False
        and eg.get("external_runtime_pending", {}).get("narrow_slice_enabled_now") is False
        and eg.get("external_runtime_pending", {}).get("tailscale_live_four_layers_all_pass") is False
        and eg.get("external_runtime_pending", {}).get("windows_scm_service_registered") is False)
    add_case("R5-H01", "MVP does not change activation criteria/gate/shadow denominator or narrow slice",
             "MVP-GATE", "criteria hash + evidence 08 + live shadow projection + configs + EXIT-GATE",
             "criteria pin unchanged, COMPOSITE/enabled=false, 25 conditions, n=7 no MVP denominator, single seat/inflight",
             False, not h01_ok,
             {"criteria_sha": crit_sha, "ev08_mode": ev08.get("mode"),
              "ev08_enabled": ev08.get("enabled"),
              "remaining_count": len(rem), "ts_stale_count": len(ts_stale),
              "shadow_source": ev08.get("result", {}).get("details", {}).get("shadow_metrics_source"),
              "live_denominator_n": len(live_expected),
              "live_expected_ids": live_expected,
              "mvp_cfg": {"separate": mvp_cfg.get("separate_from_activation_gate"),
                          "not_claimed": mvp_cfg.get("activation_gate_not_claimed_passed"),
                          "single_seat": mvp_cfg.get("single_seat"),
                          "max_inflight": mvp_cfg.get("max_inflight")},
              "global_seat_cap": wl.get("global_seat_cap"),
              "external_runtime_pending": eg.get("external_runtime_pending")},
             "config/activation-criteria.json + evidence/08 + live journal + configs",
             "mvp_activation_separation")

    usage = (ROOT / "deliverables" / "mvp" / "MVP-USAGE.md").read_text(encoding="utf-8")
    usage_tokens = [
        "Muse 如何發派工請求", "mvp_courier.py request", "Owner 如何核准",
        "mvp_courier.py approve", "--source owner", "每件按一次",
        "Owner 如何停派", "mvp_courier.py kill", "還缺什麼才不用逐件核准",
        "卡43", "segment2/mvp/work", "COMPLETED/NEEDS_FIX/FAILED/BLOCKED",
        "CLOSE_CARD", "單次", "6 小時",
    ]
    missing_usage = [x for x in usage_tokens if x not in usage]
    add_case("R5-I01", "MVP usage doc covers Muse request, Owner per-dispatch approve, kill, standing-approval gap",
             "MVP-DOC", "deliverables/mvp/MVP-USAGE.md",
             "all required operational sections and commands present", False, bool(missing_usage),
             {"missing_tokens": missing_usage, "length": len(usage)},
             "deliverables/mvp/MVP-USAGE.md", "mvp_usage",
             expectation_met=not missing_usage)

    base = read_json(ROOT / "governance" / "MVP-OWNER-DIRECTIVE-BASELINE-COMPARISON.json")
    orig_checks = {}
    all_orig = True
    for name, meta in base.get("source_originals", {}).items():
        p = Path(meta.get("path", ""))
        exists = p.exists()
        actual_sha = file_sha256(p) if exists else None
        actual_bytes = p.stat().st_size if exists else None
        good = bool(exists and actual_sha == meta.get("sha256") and actual_bytes == meta.get("bytes"))
        orig_checks[name] = {"exists": exists, "sha_match": actual_sha == meta.get("sha256"),
                             "bytes_match": actual_bytes == meta.get("bytes")}
        all_orig = all_orig and good
    conflicts = base.get("conflict_register", [])
    conflict_ok = (
        len(conflicts) == 6 and all(c.get("id") and c.get("status") and c.get("resolution")
                                    and c.get("owner_directive_ref") for c in conflicts))
    no_cross = base.get("no_cross_endorsement", {})
    cross_ok = (
        no_cross.get("derived_docs_not_used_as_authority")
        and no_cross.get("authority_sources_only")
        and any("HANDOFF" in str(x) for x in no_cross.get("derived_docs_not_used_as_authority", [])))
    gate_not_relaxed = base.get("real_gate_not_relaxed_check", {})
    gate_ok = bool(gate_not_relaxed) and all(v is True for v in gate_not_relaxed.values())
    i02_ok = all_orig and conflict_ok and cross_ok and gate_ok
    add_case("R5-I02", "MVP baseline comparison verifies parent originals, registers 6 conflicts, no cross-endorsement",
             "MVP-BASELINE", "governance/MVP-OWNER-DIRECTIVE-BASELINE-COMPARISON.json vs on-disk parent originals",
             "7 parent sha256/bytes match; 6 conflicts with Owner precedence; derived docs not authority",
             False, not i02_ok,
             {"source_checks": orig_checks, "conflict_count": len(conflicts),
              "conflict_ok": conflict_ok, "no_cross_endorsement": no_cross,
              "real_gate_not_relaxed": gate_not_relaxed},
             "governance baseline comparison + parent files", "mvp_baseline")

    plan = read_json(ROOT / "governance" / "EXTERNAL-WRITES.json")
    result = read_json(ROOT / "governance" / "EXTERNAL-WRITES-RESULTS.json")
    plan_items = plan.get("writes", [])
    result_items = result.get("items", [])
    plan_ids = [x.get("id") for x in plan_items]
    res_ids = [x.get("id") for x in result_items]
    id_ok = len(plan_ids) == 7 and len(res_ids) == 7 and set(plan_ids) == set(res_ids)
    fields_ok = all(
        isinstance(x.get("rollback"), str) and x.get("rollback").strip()
        and isinstance(x.get("verification"), str) and x.get("verification").strip()
        for x in plan_items
    ) and all(
        isinstance(x.get("rollback"), str) and x.get("rollback").strip()
        and isinstance(x.get("verification"), str) and x.get("verification").strip()
        for x in result_items
    )
    coord = read_json(ROOT / "mvp" / "coordinator-terminal.json")
    by_id_res = {x.get("id"): x for x in result_items}
    ew6 = by_id_res.get("EW-06-MVP-ORCA-FOLDER-WORKSPACE", {}).get("actual", {})
    ew7 = by_id_res.get("EW-07-MVP-CODEX-SEAT-LIVE-DISPATCH", {}).get("actual", {})
    att2 = ew7.get("attempt2", {})
    ev11 = read_json(ROOT / "evidence" / "11-MVP-FULL-CHAIN.json")
    receipt = read_json(ROOT / "mvp" / "evidence" / "orca-worker-start-receipt.json")
    ws = receipt.get("stdout_json", {}).get("result", {})
    ew_ok = (
        id_ok and fields_ok
        and ew6.get("coordinator_terminal_handle") == coord.get("handle")
        and ew6.get("coordinator_tab_id") == coord.get("tab_id")
        and ew7.get("attempt2", {}).get("orca_dispatch_id") == ev11.get("dispatch_id")
        and ew7.get("attempt2", {}).get("orca_task_id") == ev11.get("orca_task_id")
        and ew7.get("attempt2", {}).get("orca_run_id") == ev11.get("orca_run_id")
        and att2.get("deliverable_sha256") == ev11.get("deliverable", {}).get("sha256")
        and ws.get("dispatchId") == ev11.get("dispatch_id")
        and ws.get("taskId") == ev11.get("orca_task_id")
        and by_id_res.get("EW-02-WINDOWS-SUPERVISION-REGISTRATION", {}).get("external_write_performed") is False
        and by_id_res.get("EW-03-TAILSCALE-SERVE-CONFIG", {}).get("external_write_performed") is False
        and by_id_res.get("EW-06-MVP-ORCA-FOLDER-WORKSPACE", {}).get("external_write_performed") is True
        and by_id_res.get("EW-07-MVP-CODEX-SEAT-LIVE-DISPATCH", {}).get("external_write_performed") is True)
    add_case("R5-I03", "EW-01..07 list rollback+verification and EW-06/07 match actual artifacts",
             "MVP-EXTERNAL-WRITES", "governance/EXTERNAL-WRITES*.json + coordinator/receipt/evidence",
             "all 7 ids with rollback/verification; EW-06 handle/tab and EW-07 dispatch/task/run/digest match",
             False, not ew_ok,
             {"plan_ids": plan_ids, "result_ids": res_ids, "fields_ok": fields_ok,
              "ew6_coord_handle": ew6.get("coordinator_terminal_handle"),
              "coord_handle": coord.get("handle"),
              "ew7_attempt2": att2,
              "full_chain_dispatch": ev11.get("dispatch_id"),
              "full_chain_task": ev11.get("orca_task_id")},
             "governance/EXTERNAL-WRITES*.json + mvp/coordinator-terminal.json + receipt",
             "mvp_external_writes")


def mvp_cli_digest_case() -> None:
    with tempfile.TemporaryDirectory(prefix="r5-cli-digest-") as td:
        t = Path(td)
        prepare_mvp_root(t)
        wo = "WO-MVP-R5-DIGEST-1"
        order = mvp_order(wo, "CARD-MVP-R5-DIGEST-1", "OWNER-APPROVAL-R5-DIGEST-1")
        wp = t / "order.json"; wp.write_text(json.dumps(order), encoding="utf-8")
        deliverable = t / "mvp" / "work" / "deliverable.md"
        deliverable.write_text("in-partition MVP deliverable for digest control", encoding="utf-8")
        (t / "state" / f"mvp-ops-{wo}.json").write_text(json.dumps({
            "dispatch_id": "ctx_r5_digest", "orca_task_id": "task_r5_digest",
            "orca_run_id": "run_r5_digest",
            "dispatched_at_utc": iso(datetime.now(timezone.utc) - timedelta(seconds=5))}), encoding="utf-8")
        m = load_courier_module(); m.ROOT = t
        m._probe_worker = lambda *a, **k: {
            "task_list": {"task": {"id": "task_r5_digest"}},
            "dispatch_show": {"dispatch_id": "ctx_r5_digest"},
        }
        buf = io.StringIO()
        args = argparse.Namespace(
            work_order_file=str(wp), deliverable=str(deliverable), dispatch_id=None,
            task_id=None, run_id=None, max_wait=5, poll_interval=0.01)
        with contextlib.redirect_stdout(buf):
            rc = m.cmd_complete(args)
        j = Journal(t / "state" / "journal.sqlite", writer=False)
        try:
            replies = j.events(event_type="MVP_REPLY_RECEIVED")
            rp = json.loads(replies[-1]["payload_json"]) if replies else {}
        finally:
            j.close()
        true_sha = "sha256:" + file_sha256(deliverable)
        recorded = rp.get("deliverable_digest")
        digest_ok = bool(rc == 0 and rp.get("reply_status") == "COMPLETED" and recorded == true_sha)
        add_case("R5-MC14", "CLI complete deliverable digest equals sha256 of deliverable bytes",
                 "R5-F-11",
                 "in-partition deliverable through mvp_courier.py complete",
                 "recorded deliverable_digest must be sha256(file bytes), matching live evidence convention",
                 False, not digest_ok,
                 {"rc": rc, "reply_status": rp.get("reply_status"),
                  "recorded_digest": recorded, "true_file_sha256": true_sha,
                  "recorded_is_double_hash": recorded == sha256_prefixed(file_sha256(deliverable))},
                 "tools/mvp_courier.py line 385 sha256_prefixed(file_sha256(deliverable)) double hashes hex",
                 "mvp_deliverable")


def main() -> int:
    before_rows, before_digest = tree_snapshot()
    baseline_enforce_sleep_chain()
    baseline_approval_canary_denominator()
    baseline_forgery_negatives()
    baseline_evidence_typing()
    baseline_residuals()
    baseline_docs()
    mvp_mode_cases()
    mvp_approval_cases()
    mvp_scope_dispatch_cases()
    mvp_tool_security_cases_part1()
    mvp_tool_security_cases_part2()
    mvp_cli_digest_case()
    mvp_reply_board_cases()
    mvp_kill_switch_cases()
    mvp_live_journal_cases()
    mvp_activation_and_governance_cases()
    after_rows, after_digest = tree_snapshot()

    before_set = {r[0]: r for r in before_rows}
    after_set = {r[0]: r for r in after_rows}
    added = sorted(set(after_set) - set(before_set))
    removed = sorted(set(before_set) - set(after_set))
    changed = sorted(k for k in set(before_set) & set(after_set)
                     if before_set[k] != after_set[k])
    subject = read_json(ROOT / "second-seat" / "REVIEW-SUBJECT.json")
    unmet = [c["id"] for c in CASES if not c["expectation_met"]]
    met = [c["id"] for c in CASES if c["expectation_met"]]
    rejected = [c["id"] for c in CASES if c["rejected"]]
    summary = {
        "case_count": len(CASES),
        "cases_rejected": len(rejected),
        "cases_expectation_met": len(met),
        "cases_expectation_unmet": len(unmet),
        "unmet_case_ids": unmet,
        "met_case_ids": met,
        "categories_covered": sorted({c["category"] for c in CASES}),
    }
    generated = datetime.now(timezone.utc).isoformat(
        timespec="milliseconds").replace("+00:00", "Z")
    raw = {
        "schema": "TRACK1-S2-SECOND-SEAT-PROBE-RUN/1",
        "review_round": 5,
        "reviewer_id": "second-seat-fresh-context-round5",
        "reviewer_mode": "FRESH_CONTEXT_READ_ONLY_SAME_MODEL_BOUNDED",
        "claim_ceiling": "TEST_ENV_ONLY",
        "host_authenticity_verified": False,
        "subject_digest": subject.get("subject_digest"),
        "generated_at_utc": generated,
        "probe_script_ref": PROBE_REF,
        "tree_snapshot_before": {"file_count": len(before_rows),
                                 "manifest_digest": before_digest},
        "tree_snapshot_after": {"file_count": len(after_rows),
                                "manifest_digest": after_digest},
        "tree_mutation": {"unchanged": before_rows == after_rows,
                          "added": added, "removed": removed, "changed": changed},
        "cases": CASES,
        "summary": summary,
    }
    out_dir = ROOT / "second-seat" / "review-round5"
    out = out_dir / "probe-run.json"
    out.write_text(json.dumps(raw, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                   encoding="utf-8")

    design = (
        "Round5 fresh-context probes independently cover the original baseline negatives "
        "(enforce detector, fake sleep, chain-break freeze, approve four surfaces, canary/"
        "denominator, forged receipts/stats/headers, fake-vs-real evidence typing) and the "
        "Owner-added MVP mode (mode/approval, scope, journal/live chain, structured reply, "
        "UX metrics, kill switch, activation-gate separation, CLI bypass negatives). All "
        "mutation is confined to tempfile.TemporaryDirectory(); the reviewed tree is read-only. "
        "For attack cases expected_reject=true means the hardened contract must refuse the "
        "attack; for document/positive controls expected_reject=false and rejected=true means "
        "a requirement defect was observed."
    )
    adv = {
        "schema": "TRACK1-S2-SECOND-SEAT-ADVERSARIAL-CASES/1",
        "review_round": 5,
        "reviewer_id": "second-seat-fresh-context-round5",
        "reviewer_mode": "FRESH_CONTEXT_READ_ONLY_SAME_MODEL_BOUNDED",
        "maker_checker_separate": True,
        "same_model_bounded": True,
        "claim_ceiling": "TEST_ENV_ONLY",
        "host_authenticity_verified": False,
        "subject_digest": subject.get("subject_digest"),
        "generated_at_utc": generated,
        "probe_script_ref": PROBE_REF,
        "probe_raw_ref": "second-seat/review-round5/probe-run.json",
        "design_statement": design,
        "case_count": len(CASES),
        "categories_covered": sorted({c["category"] for c in CASES}),
        "cases_rejected": len(rejected),
        "cases_expectation_met": len(met),
        "cases_expectation_unmet": len(unmet),
        "unmet_case_ids": unmet,
        "cases": CASES,
        "summary": summary,
        "notes": {
            "unmet_ids": unmet,
            "doc_case_semantics": "D-series/I-series doc checks use rejected=true to mean the required honesty/consistency check failed.",
            "tree_unchanged": before_rows == after_rows,
            "subject_digest": subject.get("subject_digest"),
        },
    }
    adv_path = ROOT / "second-seat" / "ADVERSARIAL-CASES.json"
    adv_path.write_text(json.dumps(adv, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                        encoding="utf-8")
    print(json.dumps({
        "out": str(out), "adv": str(adv_path),
        "case_count": len(CASES), "met": len(met), "unmet": len(unmet),
        "unmet_ids": unmet, "tree_unchanged": before_rows == after_rows,
        "tree_manifest_digest": before_digest,
    }, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
