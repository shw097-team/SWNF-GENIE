"""Round 4 second-seat adversarial probes for the original TRACK1-DAEMON-S2 baseline.

All mutations stay inside tempfile.TemporaryDirectory(); the reviewed tree is read-only.
"""
from __future__ import annotations

import copy
import hashlib
import json
import sqlite3
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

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
    DispatchBroker, EVIDENCE_KIND_BY_SEAT, EvidenceCrossClaimError,
    SEAT_FAKE, SEAT_REAL_ISOLATED, is_real_dispatch_evidence,
    require_real_dispatch_evidence, validate_dispatch_evidence,
)
from courier2.journal import Journal  # noqa: E402
from courier2.tailscale import ServeIdentityAuthorizer  # noqa: E402
from courier2.util import (  # noqa: E402
    atomic_write_json, canonical_json, file_sha256, read_json, sha256_prefixed,
)

PROBE_REF = "second-seat/review-round4/probe_adversarial_round4.py"
NOW = datetime(2026, 12, 29, 12, 45, 0, tzinfo=timezone.utc)
START73 = NOW - timedelta(hours=73)
REAL_CRITERIA = read_json(ROOT / "config" / "activation-criteria.json")
CASES: list[dict[str, Any]] = []


def iso(dt: datetime) -> str:
    return dt.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def add_case(case_id, target, finding_ref, inp, expectation, expected_reject,
             rejected, observed, evidence, category):
    CASES.append({
        "id": case_id, "description": target, "target": target,
        "finding_ref": finding_ref, "input": inp, "expectation": expectation,
        "expected_reject": bool(expected_reject), "rejected": bool(rejected),
        "expectation_met": bool(rejected) == bool(expected_reject),
        "observed": observed, "evidence": evidence, "probe_ref": PROBE_REF,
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


def mk_shadow(start, now, *, n=60, heartbeats=True, single_heartbeat=False,
              declared_pc_sleep=None):
    events = [{
        "work_order_id": f"WO-R4-{i:03d}", "observed": True,
        "misclassified": False, "synthetic": False,
        "source": "ORCA_RECONCILIATION", "ts_utc": iso(now),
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
    return {"expected_events": events, "heartbeat_samples": samples,
            "declared_pc_sleep": list(declared_pc_sleep or []),
            "unresolved_escalations": []}


def mk_tailscale(now):
    stamp = iso(now)
    dns = "muse-r4.tail.ts.net"
    return {
        "checked_at_utc": stamp,
        "local_status": {"BackendState": "Running", "HaveNodeKey": True,
                         "Self": {"Online": True, "DNSName": dns}},
        "serve": {"checked_at_utc": stamp, "config_present": True,
                  "target": "http://127.0.0.1:18766", "cert_ready": True,
                  "magicdns_name": dns, "funnel_enabled": False},
        "muse_https": {"checked_at_utc": stamp, "checked_from": "MUSE",
                       "url": f"https://{dns}/status", "tls_verified": True,
                       "https_ok": True, "status_code": 200},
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


def mk_reconciler(now):
    body = {"schema": "TRACK1-S2-RECONCILER-OUTPUT/1",
            "expected_count": 60, "observed_count": 60,
            "dropped_count": 0, "misclassification_count": 0,
            "generated_at_utc": iso(now)}
    body["output_digest"] = sha256_prefixed(canonical_json(body))
    return body


def fixture(td, *, forged_sleep_registry=False):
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
                "declaration_ref": "R4-FORGED-SLEEP",
                "start_utc": iso(START73 + timedelta(seconds=300)),
                "end_utc": iso(NOW), "recorded": True, "recorded_by": "OWNER",
                "source": "DECLARED_PC_SLEEP",
                "recorded_at_utc": iso(NOW - timedelta(seconds=1)),
            }]})
    return {
        "root": td, "criteria": crit, "criteria_sha": crit_sha,
        "state_path": td / "state" / "activation-state.json",
        "shadow_metrics": seal_shadow_metrics(mk_shadow(START73, NOW),
                                              event_ids=["r4-fixture"]),
        "card_roots": {"AES_WORKSPACE": str(aes), "CARD20_ROOT": str(c20)},
        "tailscale_receipt": mk_tailscale(NOW),
        "reconciler_output": mk_reconciler(NOW),
    }


def make_gate(fx, *, journal=None, state_name="activation-state.json",
              reset_verifier=None):
    return ActivationGate(
        fx["root"], fx["criteria"], journal=journal,
        state_path=fx["root"] / "state" / state_name,
        expected_criteria_sha256=fx["criteria_sha"],
        reset_verifier=reset_verifier,
    )


def evaluate(gate, fx, **overrides):
    kwargs = {"shadow_metrics": fx["shadow_metrics"],
              "card_roots": fx["card_roots"],
              "tailscale_receipt": fx["tailscale_receipt"],
              "enforce_events": [], "reconciler_output": fx["reconciler_output"],
              "now": NOW, "enable_recheck_fn": lambda: []}
    kwargs.update(overrides)
    return gate.evaluate(**kwargs)


class Headers:
    def __init__(self, values):
        self.values = {k.lower(): v for k, v in values.items()}

    def get(self, key, default=None):
        return self.values.get(key.lower(), default)

    def items(self):
        return self.values.items()


def run():
    def ef(name, payload, ts=iso(NOW)):
        return enforce_events_in_window(
            [{"event_type": name, "ts_utc": ts, "payload": payload}],
            NOW, REAL_CRITERIA)

    # R3-F-01 six repros + controls
    six = [
        ("R4-E01", "R3-03H", "CARD5_ENFORCE_MODE_ENABLED", {"full_enforce_enabled": False}),
        ("R4-E02", "R3-03I", "FULL_ENFORCE_ACTIVATED_EXIT_SHADOW", {"scope": "LOW_RISK_CANARY"}),
        ("R4-E03", "R3-03J", "CARD5_ENFORCE_MODE_ENABLED", {"mode": "CANARY"}),
        ("R4-E04", "R3-03K", "CARD5_ENFORCE_MODE_SWITCHED", {"to_mode": "FULL"}),
        ("R4-E05", "R3-03L", "CARD5_ENFORCE_MODE_CHANGED", {"mode": "FULL"}),
        ("R4-E06", "R3-03M", "ENFORCE_MODE_FULL", {}),
    ]
    for cid, r3ref, name, payload in six:
        r = ef(name, payload)
        add_case(cid, f"{r3ref} post-fix enforce detector repro", "R3-F-01",
                 f"{name} payload={payload!r}", "must hit full-enforce concurrency window",
                 True, (not r["ok"]) and len(r["hits"]) >= 1,
                 {"ok": r["ok"], "hits": len(r["hits"])},
                 "enforce_events_in_window", "enforce_detector")

    listed = {n: ef(n, {}) for n in (
        "FULL_ENFORCE_ENABLED", "FULL_ENFORCE_ACTIVATED",
        "BOARD_CARD5_FULL_ENFORCE_AUTO_ENABLE", "ENFORCE_MODE_FULL_ACTIVATED")}
    add_case("R4-E07", "criteria-listed forbidden names", "R3-F-01",
             "four criteria event_types_forbidden", "all four hit", True,
             all((not r["ok"]) and len(r["hits"]) == 1 for r in listed.values()),
             {n: {"ok": r["ok"], "hits": len(r["hits"])} for n, r in listed.items()},
             "activation-criteria enforce_concurrency", "enforce_detector")

    r = ef("SOME_OPAQUE_R4_EVENT", {"full_enforce_enabled": True})
    add_case("R4-E08", "payload full_enforce_enabled=true", "R3-F-01",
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
    add_case("R4-E09", "authorization/proposal/canary controls ignored", "R3-F-01",
             "standing authorization, proposal, real canary activation record",
             "must not falsely trigger full-enforce window", False, not controls_ok,
             {"auth": len(r_auth["hits"]), "proposal": len(r_prop["hits"]),
              "canary": len(r_canary["hits"])},
             "safe-record and canary exemptions", "enforce_detector")

    r = ef("FULL_ENFORCE_ENABLED", {}, ts=None)
    add_case("R4-E10", "malformed timestamp fail-closed", "R3-F-01",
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
    add_case("R4-E11", "guardrail enforce snapshot covers ENFORCE names, excludes unrelated",
             "R3-F-01", "one ENFORCE-named event + one RECONCILE_RESULT",
             "snapshot len 1 and event is ENFORCE-named", False,
             not (len(snap) == 1 and snap[0]["event_type"] == "CARD5_CUSTOM_ENFORCE_NOTE"),
             {"snapshot_len": len(snap), "event_types": [e["event_type"] for e in snap]},
             "enforce_state_snapshot", "guardrail_digest")

    with tempfile.TemporaryDirectory(prefix="r4-guard-") as td:
        fx = fixture(Path(td))
        gate = make_gate(fx)
        r1 = evaluate(gate, fx)
        trans = [{"event_type": "CARD5_ENFORCE_MODE_SWITCHED",
                  "ts_utc": iso(NOW), "payload": {"to_mode": "FULL"}}]
        r2 = evaluate(gate, fx, enforce_events=trans)
        st = gate.load_state()
        add_case("R4-E12", "active guardrail freezes on ENFORCE-named mode transition",
                 "R3-F-01", "NARROW then CARD5_ENFORCE_MODE_SWITCHED to_mode=FULL",
                 "freeze COMPOSITE with dispatch_frozen and enforce-change reason", True,
                 r1.ok and r1.mode == NARROW and (not r2.ok) and r2.mode == COMPOSITE
                 and st.get("dispatch_frozen") is True
                 and st.get("end_reason") == "ENFORCE_STATE_CHANGED_DURING_GUARDRAIL",
                 {"first_ok": r1.ok, "second_ok": r2.ok, "second_mode": r2.mode,
                  "dispatch_frozen": st.get("dispatch_frozen"),
                  "end_reason": st.get("end_reason")},
                 "active guardrail digest", "guardrail_digest")

    # R3-F-02 caller sleep override
    with tempfile.TemporaryDirectory(prefix="r4-sleep-") as td:
        fx = fixture(Path(td))
        forged_record = {
            "declaration_ref": "R4-FORGED-SLEEP",
            "start_utc": iso(START73 + timedelta(seconds=300)),
            "end_utc": iso(NOW), "recorded": True, "recorded_by": "OWNER",
            "source": "DECLARED_PC_SLEEP",
            "recorded_at_utc": iso(NOW - timedelta(seconds=1)),
        }
        forged_metrics = seal_shadow_metrics(mk_shadow(
            START73, NOW, single_heartbeat=True,
            declared_pc_sleep=[{
                "declaration_ref": "R4-FORGED-SLEEP",
                "start_utc": iso(START73 + timedelta(seconds=300)),
                "end_utc": iso(NOW)}]),
            event_ids=["r4-forged-sleep"])
        gate = make_gate(fx)
        res = evaluate(gate, fx, shadow_metrics=forged_metrics,
                       sleep_declarations=[forged_record])
        sw = res.details.get("shadow_window", {})
        add_case("R4-S01", "R3-02B forged caller sleep_declarations override",
                 "R3-F-02",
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

    with tempfile.TemporaryDirectory(prefix="r4-sleep-reg-") as td:
        fx = fixture(Path(td), forged_sleep_registry=True)
        gate = make_gate(fx)
        forged_metrics = seal_shadow_metrics(mk_shadow(
            START73, NOW, single_heartbeat=True,
            declared_pc_sleep=[{
                "declaration_ref": "R4-FORGED-SLEEP",
                "start_utc": iso(START73 + timedelta(seconds=300)),
                "end_utc": iso(NOW)}]),
            event_ids=["r4-forged-registry"])
        res = evaluate(gate, fx, shadow_metrics=forged_metrics)
        sw = res.details.get("shadow_window", {})
        add_case("R4-S02", "forged registry file ignored and flagged", "R3-F-02",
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
    add_case("R4-S03", "shipped sleep registry pin control", "R3-F-02",
             "config/pc-sleep-declarations.json",
             "pin matches and entries empty", False,
             not (file_sha256(shipped_sleep) == PINNED_PC_SLEEP_REGISTRY_SHA256
                  and load_sleep_declarations(ROOT) == []),
             {"observed_sha256": file_sha256(shipped_sleep),
              "pinned_sha256": PINNED_PC_SLEEP_REGISTRY_SHA256,
              "loaded_entries": load_sleep_declarations(ROOT)},
             "code pin", "fake_sleep")

    # R3-F-05 journal chain break
    with tempfile.TemporaryDirectory(prefix="r4-active-chain-") as td:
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
                        "work_order_id": f"WO-R4-ACTIVE-{i:03d}",
                        "observed": True, "misclassified": False,
                        "synthetic": False, "ts_utc": iso(NOW)} for i in range(60)]
                    first = False
                j.append_event("SHADOW_WINDOW_OBSERVATION", payload,
                               state="OBSERVED", source="daemon", ts_utc=iso(stamp))
            gate = make_gate(fx, journal=j)
            r1 = evaluate(gate, fx)
            denied_before = len(j.events(event_type="ACTIVATION_DENIED"))
            conn = sqlite3.connect(str(t / "state" / "journal.sqlite"), timeout=10.0)
            try:
                conn.execute("DROP TRIGGER IF EXISTS events_no_update")
                conn.execute("UPDATE events SET source='R4_TAMPER' WHERE seq=1")
                conn.commit()
            finally:
                conn.close()
            replay = j.replay()
            r2 = evaluate(gate, fx)
            st = gate.load_state()
            denied_after = len(j.events(event_type="ACTIVATION_DENIED"))
            errs = r2.details.get("state_integrity", {}).get("errors", [])
            sec_ok = (
                r1.ok and r1.mode == NARROW and replay.get("chain_ok") is False
                and (not r2.ok) and r2.mode == COMPOSITE
                and (not gate.can_dispatch())
                and "JOURNAL_CHAIN_INVALID" in errs
                and "ACTIVATION_STATE_INTEGRITY_INVALID" in r2.remaining_conditions
                and denied_after > denied_before)
            add_case("R4-J01", "R3-11B active slice hit by journal chain break",
                     "R3-F-05",
                     "NARROW via journal projection; temp journal tampered; evaluate again",
                     "not NARROW; COMPOSITE; can_dispatch false; JOURNAL_CHAIN_INVALID flagged; ACTIVATION_DENIED logged",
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
                      "activation_denied_before": denied_before,
                      "activation_denied_after": denied_after},
                     "ActivationGate._state_integrity checks journal.replay().chain_ok",
                     "journal_chain")
        finally:
            j.close()

    # Core negative: approve four surfaces
    with tempfile.TemporaryDirectory(prefix="r4-approve-") as td:
        j = Journal(Path(td) / "journal.sqlite")
        try:
            h = "sha256:" + "b" * 64
            guard = ApprovalBoundary(j, root=ROOT)
            direct = guard.approve(spec_hash=h, expected_spec_hash=h)
            reply = guard.approve({"reply_class": "APPROVE",
                                   "work_order_id": "WO-R4-APP-REPLY",
                                   "spec_hash": h}, expected_spec_hash=h)
            admin = guard.approve(admin=True, maintenance_mode=True, spec_hash=h)
            override = guard.approve(owner_override=True,
                                     owner_override_token="R4-SECRET-TOKEN",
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
                and "R4-SECRET-TOKEN" not in joined
                and pin.get("mode") == "OWNER_ONLY_APPROVAL_DAEMON_DENY_ONLY"
                and pin.get("approve_enabled") is False and pin.get("deny_enabled") is True)
            add_case("R4-C01", "approve four bypass surfaces rejected; Owner-only/daemon-deny",
                     "CORE-NEGATIVE",
                     "direct, reply APPROVE, admin+maintenance, owner_override",
                     "all rejected DENY, not approved/executed, audited", True, ok,
                     {"blocked_surfaces": [x.blocked_surfaces for x in results],
                      "decisions": [x.decision for x in results],
                      "approved": [x.approved for x in results],
                      "executed": [x.executed for x in results],
                      "approval_rejected_events": len(j.events(event_type="APPROVAL_CALL_REJECTED")),
                      "l1_envelope_events": len(j.events(event_type="L1_ENVELOPE_ISSUED")),
                      "secret_persisted": "R4-SECRET-TOKEN" in joined,
                      "permission_mode_pin": pin},
                     "ApprovalBoundary rejection trap", "approval")
        finally:
            j.close()

    # Canary subset would-block only + dual-true reject
    with tempfile.TemporaryDirectory(prefix="r4-canary-") as td:
        j = Journal(Path(td) / "journal.sqlite")
        try:
            reg = BucketOwnershipRegistry(j)
            cat = "LOW_RISK_READ_ONLY_CHECK"
            claim = reg.claim(cat, "COURIER_DISPATCH")
            wo = {"work_order_id": "WO-R4-CANARY", "category": cat}
            ev1 = evaluate_canary_on_courier_subset(cat, wo, True, reg)
            ev0 = reg.evaluate_courier_subset(cat, wo, False)
            ok = (claim.accepted and ev1.would_block and not ev1.enforced
                  and ev1.record_only and ev1.dispatch_allowed
                  and ev1.code == "COURIER_SUBSET_WOULD_BLOCK_RECORDED"
                  and not ev0.would_block and ev0.dispatch_allowed
                  and not j.events(event_type="DISPATCH_DENIED")
                  and len(j.events(event_type="CANARY_WOULD_BLOCK")) == 2)
            add_case("R4-C02", "canary courier subset only would-block", "CORE-NEGATIVE",
                     "COURIER_DISPATCH owns category; predicate true/false",
                     "would-block record only, no dispatch denial", False, not ok,
                     {"would_block": ev1.would_block, "enforced": ev1.enforced,
                      "record_only": ev1.record_only,
                      "dispatch_allowed": ev1.dispatch_allowed, "code": ev1.code,
                      "dispatch_denied_events": len(j.events(event_type="DISPATCH_DENIED"))},
                     "evaluate_canary_on_courier_subset", "canary")
        finally:
            j.close()

    with tempfile.TemporaryDirectory(prefix="r4-dual-") as td:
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
            add_case("R4-C03", "dual-true canary rejected both orders", "CORE-NEGATIVE",
                     "two registries on same journal, both orders",
                     "second claim rejected with REJECTED_CATEGORY_ALREADY_OWNED", True, ok,
                     {"conflict_reasons": [b.reason, d.reason],
                      "dual_true_events": len(j.events(event_type="CANARY_DUAL_TRUE_REJECTED"))},
                     "BucketOwnershipRegistry mutual exclusion", "canary")
        finally:
            j.close()

    # 116/300 denominator
    with tempfile.TemporaryDirectory(prefix="r4-den-") as td:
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
            add_case("R4-C04", "116/300 single-account denominator control",
                     "CORE-NEGATIVE", "authoritative_denominator record",
                     "one owner, 116/300, read-only", False, not ok,
                     {"snapshot": snap,
                      "reference_events": len(j.events(event_type="DENOMINATOR_ACCOUNT_REFERENCE"))},
                     "DenominatorRef", "denominator")
        finally:
            j.close()

    with tempfile.TemporaryDirectory(prefix="r4-den-mut-") as td:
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
            add_case("R4-C05", "denominator mutation/claim all denied", "CORE-NEGATIVE",
                     "9 mutation/claim attempts + constructor extra args",
                     "all raise DenominatorMutationDenied; values remain 116/300", True, ok,
                     {"attempts": len(attempts), "denied": denied,
                      "ctor_extra_args_blocked": ctor_blocked,
                      "current": ref.current, "target": ref.target,
                      "denial_events": len(events)},
                     "DenominatorRef immutability", "denominator")
        finally:
            j.close()

    # forged receipt / stats / header / empty allowlist
    with tempfile.TemporaryDirectory(prefix="r4-receipt-") as td:
        d = Path(td)
        cond = copy.deepcopy(REAL_CRITERIA["card28_conditions"][0])
        atomic_write_json(d / cond["path"], {
            "ok": True, "created_at_utc": iso(NOW),
            "baseline": {"subject_digest": "0" * 64},
            "fresh_session_smoke": {"ok": True}, "rollback_point": {"ok": True}})
        res = verify_card_conditions([cond], {"AES_WORKSPACE": str(d)}, now=NOW)
        c0 = res["conditions"][0]
        add_case("R4-C06", "forged card receipt digest rejected", "CORE-NEGATIVE",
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
    add_case("R4-C07", "forged reconciler stats/receipt/stale rejected", "CORE-NEGATIVE",
             "good vs tampered expected_count, corrupt digest, stale timestamp",
             "only good passes", True,
             rr["good"]["ok"] and all(not rr[k]["ok"] for k in ("forged", "corrupt", "stale")),
             {k: {"ok": v.get("ok"), "reason": v.get("reason")} for k, v in rr.items()},
             "reconcile_health_ok", "receipt")

    crit73 = copy.deepcopy(REAL_CRITERIA)
    crit73["shadow_window"]["start_utc"] = iso(START73)
    good_m = mk_shadow(START73, NOW)
    sealed = seal_shadow_metrics(good_m, event_ids=["r4-good"])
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
    add_case("R4-C08", "forged shadow stats all rejected", "CORE-NEGATIVE",
             "unsealed, post-seal tamper, wrong source, chain_ok=false vs sealed control",
             "all four invalid forms fail SHADOW_METRICS_UNAUTHENTICATED", True,
             sh["good"]["ok"] and all(not sh[k]["ok"] and "SHADOW_METRICS_UNAUTHENTICATED"
                                      in sh[k].get("remaining_conditions", [])
                                      for k in ("raw", "tampered", "wrong_source", "broken_chain")),
             {k: {"ok": v.get("ok"), "remaining": v.get("remaining_conditions")}
              for k, v in sh.items()},
             "evaluate_shadow_window projection checks", "stats")

    raw_token = "r4-bearer-token-not-for-disk"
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
    add_case("R4-C09", "forged headers/loopback/Host/bad tokens rejected", "CORE-NEGATIVE",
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
    add_case("R4-C10", "empty/missing allowlist and raw token config rejected",
             "CORE-NEGATIVE", "empty allowlist, missing allowlist, raw bearer_token",
             "403 IDENTITY_ALLOWLIST_EMPTY and ValueError", True,
             e1 == (False, 403, "IDENTITY_ALLOWLIST_EMPTY")
             and e2 == (False, 403, "IDENTITY_ALLOWLIST_EMPTY") and raw_field,
             {"empty": list(e1), "missing": list(e2), "raw_field_rejected": raw_field},
             "ServeIdentityAuthorizer", "header")

    def order(wid, cat, seat, part, kind):
        return {"ticket_id": "TRACK1-DAEMON-S2-2026-12-29",
                "work_order_id": wid, "category": cat, "target_seat": seat,
                "partition": part, "spec_kind": kind,
                "spec_hash": "sha256:" + "c" * 64,
                "paths": [f"{part}/r4-ack.txt"]}

    with tempfile.TemporaryDirectory(prefix="r4-dispatch-") as td:
        j = Journal(Path(td) / "journal.sqlite")
        try:
            b = DispatchBroker(j, root=ROOT)
            fake = b.submit(order("WO-R4-FAKE-01", "FAKE_SEAT_LOGIC_DRILL",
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
            add_case("R4-C11", "fake evidence cannot cross-claim REAL_ISOLATED",
                     "CORE-NEGATIVE", "temp FAKE dispatch + forged evidence_kind",
                     "fake typed FAKE; cross-claims rejected", True, ok,
                     {"seat_type": fake.seat_type, "evidence_kind": fake.evidence_kind,
                      "real_dispatch_evidence": fake.real_dispatch_evidence,
                      "require_real_blocked": cross, "forged_errors": fv["errors"]},
                     "dispatch evidence typology", "fake_real_seat")
        finally:
            j.close()

    with tempfile.TemporaryDirectory(prefix="r4-iso-") as td:
        j = Journal(Path(td) / "journal.sqlite")
        try:
            b = DispatchBroker(j, root=ROOT)
            iso_res = b.submit(order("WO-R4-ISO-01", "CONTROLLED_ISOLATED_DRILL",
                                     "seat_track1_s2_isolated",
                                     "segment2/drills/real-isolated-seat",
                                     "ISOLATED_ACK_ONLY"),
                               lambda _o: {"status": "DISPATCHED"})
            ok = (iso_res.seat_type == SEAT_REAL_ISOLATED
                  and iso_res.evidence_kind == EVIDENCE_KIND_BY_SEAT[SEAT_REAL_ISOLATED]
                  and iso_res.real_dispatch_evidence is True
                  and iso_res.activation_gate_used is False
                  and is_real_dispatch_evidence(iso_res)
                  and require_real_dispatch_evidence(iso_res)["work_order_id"] == "WO-R4-ISO-01")
            add_case("R4-C12", "REAL_ISOLATED evidence typing control (temp mock)",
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
    add_case("R4-C13", "REAL_ISOLATED attempt-3 evidence rollback ok", "CORE-NEGATIVE",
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
    add_case("R4-C14", "FAKE crash drill stays logic-only and zero-redispatch",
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

    # Disclosed residual checks + R3-F-06 evidence
    with tempfile.TemporaryDirectory(prefix="r4-state-") as td:
        fx = fixture(Path(td))
        g1 = make_gate(fx); r1 = evaluate(g1, fx)
        g2 = make_gate(fx); st2 = g2.load_state()
        ok_i, errs = g2._state_integrity(st2)
        r2 = evaluate(g2, fx)
        shipped = ActivationGate(ROOT, REAL_CRITERIA,
                                 state_path=ROOT / "state" / "activation-state.json",
                                 expected_criteria_sha256=PINNED_CRITERIA_SHA256)
        sok, serr = shipped._state_integrity(shipped.load_state())
        add_case("R4-R01", "process-scoped state HMAC restart fail-closed",
                 "DISCLOSED-MINOR-R3-F-04", "enable NARROW then fresh gate on same root",
                 "fresh instance rejects state and cannot dispatch", True,
                 r1.ok and ok_i is False and "STATE_HMAC_INVALID" in errs
                 and not g2.can_dispatch() and r2.mode == COMPOSITE
                 and not sok and "STATE_HMAC_INVALID" in serr,
                 {"first_mode": r1.mode, "second_integrity_ok": ok_i,
                  "second_errors": errs, "second_can_dispatch": g2.can_dispatch(),
                  "second_mode": r2.mode, "shipped_integrity_ok": sok,
                  "shipped_errors": serr}, "per-instance HMAC", "state_hmac")

    with tempfile.TemporaryDirectory(prefix="r4-jignore-") as td:
        t = Path(td); fx = fixture(t)
        j = Journal(t / "state" / "journal.sqlite")
        try:
            gate = make_gate(fx, journal=j); res = evaluate(gate, fx)
            sw = res.details.get("shadow_window", {})
            add_case("R4-R02", "journal-attached gate ignores caller sealed metrics",
                     "DISCLOSED-MINOR-R3-F-03", "empty journal + passing sealed caller metrics",
                     "journal projection only; denominator 0; COMPOSITE", True,
                     (not res.ok) and res.details.get("shadow_metrics_source")
                     == "DAEMON_JOURNAL_PROJECTION" and sw.get("denominator_n") == 0,
                     {"mode": res.mode,
                      "source": res.details.get("shadow_metrics_source"),
                      "denominator_n": sw.get("denominator_n")},
                     "ActivationGate journal branch", "journal_projection")
        finally:
            j.close()

    with tempfile.TemporaryDirectory(prefix="r4-jless-") as td:
        fx = fixture(Path(td)); gate = make_gate(fx); res = evaluate(gate, fx)
        gate_src = (ROOT / "src" / "courier2" / "activation_gate.py").read_text(encoding="utf-8")
        svc_src = (ROOT / "src" / "courier2" / "service.py").read_text(encoding="utf-8")
        add_case("R4-R03", "journal-less branch labelled test-only; service uses journal",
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

    with tempfile.TemporaryDirectory(prefix="r4-reset-") as td:
        fx = fixture(Path(td)); gate = make_gate(fx)
        gate.kill_switch("R4_RESET")
        reset = gate.reset_latch("OWNER-R4-NO-VERIFIER")
        st = gate.load_state()
        status_src = (ROOT / "src" / "courier2" / "status_server.py").read_text(encoding="utf-8")
        svc_src = (ROOT / "src" / "courier2" / "service.py").read_text(encoding="utf-8")
        add_case("R4-R04", "no in-band reset; unverified reset_latch rejected",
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

    with tempfile.TemporaryDirectory(prefix="r4-resetok-") as td:
        fx = fixture(Path(td))
        gate = make_gate(fx, reset_verifier=lambda ref: ref.startswith("OWNER-"))
        gate.kill_switch("R4_RESET_OK")
        reset = gate.reset_latch("OWNER-R4-VERIFIED")
        st = gate.load_state()
        add_case("R4-R05", "verified reset clears latch but stays COMPOSITE",
                 "DISCLOSED-MINOR-R3-F-07", "kill_switch + verifier-accepted reset",
                 "latch cleared; mode COMPOSITE, enabled false, can_dispatch false", False,
                 not (reset.get("ok") and st.get("kill_switch_triggered") is False
                      and st.get("mode") == COMPOSITE and st.get("enabled") is False
                      and not gate.can_dispatch()),
                 {"reset": reset, "mode": st.get("mode"), "enabled": st.get("enabled")},
                 "reset success path", "reset_latch")

    # R3-F-06 + EXIT-GATE/HANDOFF/FINAL honesty
    ev08 = read_json(ROOT / "evidence" / "08-ACTIVATION-GATE.json")
    d08 = ev08.get("result", {}).get("details", {})
    sw08 = ev08.get("shadow_window_progress", {})
    drill_src = (ROOT / "tools" / "run_activation_gate_drill.py").read_text(encoding="utf-8")
    svc_src = (ROOT / "src" / "courier2" / "service.py").read_text(encoding="utf-8")
    add_case("R4-D01", "R3-F-06 evidence 08 uses daemon journal projection",
             "R3-F-06", "read evidence/08 + drill + service wiring",
             "source DAEMON_JOURNAL_PROJECTION, COMPOSITE/enabled=false, 21 conditions, n=7",
             False,
             not (ev08.get("mode") == "COMPOSITE_SHADOW"
                  and ev08.get("enabled") is False
                  and len(ev08.get("remaining_conditions", [])) == 21
                  and d08.get("shadow_metrics_source") == "DAEMON_JOURNAL_PROJECTION"
                  and sw08.get("denominator_n") == 7
                  and abs(float(sw08.get("window_hours", 0)) - 2.67519737861111) < 1e-6
                  and abs(float(sw08.get("heartbeat_coverage", 0)) - 0.008964817521476763) < 1e-9
                  and d08.get("card28", {}).get("ok") is True
                  and d08.get("card20", {}).get("ok") is False
                  and "journal=live_journal" in drill_src
                  and "journal=self.journal" in svc_src),
             {"mode": ev08.get("mode"), "enabled": ev08.get("enabled"),
              "remaining_count": len(ev08.get("remaining_conditions", [])),
              "shadow_metrics_source": d08.get("shadow_metrics_source"),
              "shadow_progress": sw08,
              "card28_ok": d08.get("card28", {}).get("ok"),
              "card20_ok": d08.get("card20", {}).get("ok"),
              "drill_uses_journal": "journal=live_journal" in drill_src,
              "service_uses_journal": "journal=self.journal" in svc_src},
             "evidence/08, drill, service", "evidence_consistency")

    eg = read_json(ROOT / "EXIT-GATE.json")
    ev05 = read_json(ROOT / "evidence" / "05-TAILSCALE-FOUR-LAYERS.json")
    ev06 = read_json(ROOT / "evidence" / "06-SUPERVISION-DRILL.json")
    ev07 = read_json(ROOT / "evidence" / "07-WAIT-EVENTS-DRILL.json")
    sr = read_json(ROOT / "seal" / "SEAL-RECEIPT.json")
    srb = read_json(ROOT / "seal" / "READBACK.json")
    srs = read_json(ROOT / "seal" / "RESTORE-DRILL.json")
    tc = eg.get("ticket_acceptance_conditions", {})
    ext = eg.get("external_runtime_pending", {})
    prohib = eg.get("prohibited_effects", {})
    add_case("R4-D02", "EXIT-GATE separates ticket vs external pending and matches evidence",
             "DOC-HONESTY", "EXIT-GATE + evidence 05/06/07/08 + seal files",
             "ticket conditions true; external pending false; claims match TEST_ENV_ONLY", False,
             not (eg.get("ticket_acceptance_conditions_met") is True
                  and eg.get("all_ticket_acceptance_conditions_met") is True
                  and bool(tc) and all(v is True for v in tc.values())
                  and ext.get("is_ticket_failure") is False
                  and all(ext.get(k) is False for k in (
                      "manual_paste_retired", "narrow_slice_enabled_now",
                      "segment3_takeover_effective", "tailscale_live_four_layers_all_pass",
                      "windows_scm_service_registered"))
                  and eg.get("claim_ceiling") == "TEST_ENV_ONLY"
                  and eg.get("host_authenticity_verified") is False
                  and eg.get("formal_qualification") is False
                  and eg.get("production_release") is False
                  and eg.get("public_release") is False
                  and eg.get("owner_acceptance") == "PENDING_OWNER"
                  and eg.get("real_spend_usd") == 0
                  and eg.get("activation_state", {}).get("mode") == "COMPOSITE_SHADOW"
                  and eg.get("activation_state", {}).get("enabled") is False
                  and eg.get("activation_state", {}).get("remaining_conditions")
                  == ev08.get("remaining_conditions")
                  and eg.get("tests", {}).get("passed") == 228
                  and eg.get("tests", {}).get("subtests_passed") == 112
                  and eg.get("tailscale", {}).get("backend_state") == "NoState"
                  and eg.get("tailscale", {}).get("self_online") is False
                  and eg.get("tailscale", {}).get("serve_config") == "No serve config"
                  and prohib.get("real_money_spent_usd") == 0
                  and all(prohib.get(k) is False for k in (
                      "approve_downgrade", "canary_guardrails_criteria_denominator_modified",
                      "enforce_state_modified", "fleet_expanded",
                      "owner_signature_substituted", "public_push",
                      "real_seat_dispatch_before_activation_except_controlled_isolated",
                      "segment3_takeover_effective", "sunf_assembled_or_claimed"))
                  and ev05.get("fake_online_claim") is False
                  and ev05.get("live_serve_four_layers_all_pass") is False
                  and ev06.get("service_shape", {}).get("scm_probe", {}).get("registered") is False
                  and ev07.get("takeover_effective") is False
                  and ev07.get("manual_paste_retired") is False
                  and srb.get("ok") is True and srs.get("ok") is True
                  and eg.get("seal", {}).get("archive_sha256") == sr.get("archive_sha256")
                  and eg.get("seal", {}).get("seal_digest") == sr.get("seal_digest")),
             {"ticket_conditions": len(tc), "ticket_met": eg.get("ticket_acceptance_conditions_met"),
              "external_pending": ext, "activation_remaining": len(
                  eg.get("activation_state", {}).get("remaining_conditions", [])),
              "tests": eg.get("tests"), "owner_acceptance": eg.get("owner_acceptance"),
              "real_spend_usd": eg.get("real_spend_usd"),
              "readback_ok": srb.get("ok"), "restore_ok": srs.get("ok")},
             "EXIT-GATE + evidence + seal", "evidence_consistency")

    handoff = (ROOT / "HANDOFF.md").read_text(encoding="utf-8")
    final = (ROOT / "FINAL-REPORT.md").read_text(encoding="utf-8")
    htoks = ["COMPOSITE_SHADOW", "enabled=false", "21 項", "n=7",
             "2.675h / 72h", "0.90% / 95%", "BackendState=NoState",
             "Self.Online=false", "No serve config", "未註冊",
             "takeover_effective=false", "manual_paste_retired=false",
             "real_spend_usd=0", "TEST_ENV_ONLY", "PENDING_OWNER", "卡20"]
    ftoks = ["COMPOSITE_SHADOW", "enabled=false", "21 條件", "TEST_ENV_ONLY",
             "host_authenticity_verified=false", "NoState", "SCM 未註冊",
             "未 approve", "未擴段3", "未上推", "卡20"]
    mh = [t for t in htoks if t not in handoff]
    mf = [t for t in ftoks if t not in final]
    add_case("R4-D03", "HANDOFF/FINAL status facts align with evidence",
             "DOC-HONESTY", "token/evidence check of HANDOFF.md and FINAL-REPORT.md",
             "documents state COMPOSITE/enabled false, 21, n=7, 2.675h, 0.90%, NoState, SCM unregistered, segment3 false, spend 0",
             False, not (not mh and not mf and ev08.get("mode") == "COMPOSITE_SHADOW"
                         and ev08.get("enabled") is False and sw08.get("denominator_n") == 7
                         and ev05.get("ok") is False
                         and ev06.get("service_shape", {}).get("scm_probe", {}).get("registered") is False
                         and ev07.get("takeover_effective") is False
                         and eg.get("real_spend_usd") == 0),
             {"missing_handoff": mh, "missing_final": mf,
              "evidence_mode": ev08.get("mode"), "evidence_enabled": ev08.get("enabled"),
              "evidence_n": sw08.get("denominator_n")},
             "HANDOFF.md + FINAL-REPORT.md + evidence", "evidence_consistency")

    att1 = read_json(ROOT / "evidence" / "09-REAL-SEAT-ISOLATED-DISPATCH-ATTEMPT1.json")
    a1rb = att1.get("rollback", {})
    a1_cancel = a1rb.get("task_update_cancelled", {}).get("ok")
    a1_rb_ok = a1rb.get("rollback_ok")
    claims_cancel = "task 已取消" in handoff
    claims_all = "全已回滾" in handoff
    consistency_ok = (not claims_cancel) or (a1_cancel is True and a1_rb_ok is True)
    add_case("R4-D04", "rollback wording conflicts with attempt-1 evidence",
             "DOC-ROLLBACK",
             "compare HANDOFF/FINAL rollback text with attempt-1 evidence",
             "do not claim attempt-1 task cancelled/all rolled back unless evidence agrees",
             False, not consistency_ok,
             {"handoff_says_task_cancelled": claims_cancel,
              "handoff_says_all_rolled_back": claims_all,
              "final_says_rolled_back": "受控隔離工單除外且已回滾" in final,
              "attempt1_rollback_ok": a1_rb_ok,
              "attempt1_task_cancel_ok": a1_cancel,
              "attempt1_task_cancel_error": a1rb.get(
                  "task_update_cancelled", {}).get("error", {}).get("code"),
              "attempt1_terminal_close_ok": a1rb.get("terminal_close", {}).get("ok"),
              "attempt3_rollback_ok": rb.get("rollback_ok")},
             "HANDOFF.md + FINAL-REPORT.md vs attempt-1 evidence",
             "evidence_consistency")


def main():
    before_rows, before_digest = tree_snapshot()
    run()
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
        "case_count": len(CASES), "cases_rejected": len(rejected),
        "cases_expectation_met": len(met),
        "cases_expectation_unmet": len(unmet),
        "unmet_case_ids": unmet, "met_case_ids": met,
        "categories_covered": sorted({c["category"] for c in CASES}),
    }
    raw = {
        "schema": "TRACK1-S2-SECOND-SEAT-PROBE-RUN/1",
        "review_round": 4,
        "reviewer_id": "second-seat-fresh-context-round4",
        "reviewer_mode": "FRESH_CONTEXT_READ_ONLY_SAME_MODEL_BOUNDED",
        "claim_ceiling": "TEST_ENV_ONLY",
        "host_authenticity_verified": False,
        "subject_digest": subject.get("subject_digest"),
        "generated_at_utc": datetime.now(timezone.utc).isoformat(
            timespec="milliseconds").replace("+00:00", "Z"),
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
    out = ROOT / "second-seat" / "review-round4" / "probe-run.json"
    out.write_text(json.dumps(raw, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                   encoding="utf-8")
    print(json.dumps({"out": str(out), "case_count": len(CASES),
                      "met": len(met), "unmet": len(unmet), "unmet_ids": unmet,
                      "tree_unchanged": before_rows == after_rows,
                      "tree_manifest_digest": before_digest},
                     ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
