"""Second-seat independent adversarial probes — ROUND 2.

Fresh-context, read-only reviewer probes for the reworked subject
(REVIEW-SUBJECT digest sha256:dac8a9d9...).  All mutation happens inside
tempfile.TemporaryDirectory(); the reviewed tree is only ever read.
No real dispatch, approve, tailscale up, service registration, external push,
spend, or canary/enforce mutation is performed.
"""
from __future__ import annotations

import copy
import hashlib
import json
import sys
import tempfile
import traceback
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from courier2.activation_gate import (  # noqa: E402
    ActivationGate,
    COMPOSITE,
    NARROW,
    PINNED_CRITERIA_SHA256,
    enforce_events_in_window,
    evaluate_shadow_window,
    load_sleep_declarations,
    verify_criteria_immutability,
)
from courier2.approval import (  # noqa: E402
    ApprovalBoundary,
    allowed_event_types_with_trust,
)
from courier2.canary import (  # noqa: E402
    BucketOwnershipRegistry,
    compute_denominator,
    is_synthetic,
)
from courier2.dispatch import CATEGORY_SEAT_TYPE  # noqa: E402
from courier2.journal import (  # noqa: E402
    Journal,
    JournalPayloadRejected,
)
from courier2.l1 import (  # noqa: E402
    L1ValidationError,
    build_event_callback,
    decide,
    verify_event_callback,
)
from courier2.reconcile import (  # noqa: E402
    build_compensation,
    compensation_apply_gate,
)
from courier2.tailscale import ServeIdentityAuthorizer  # noqa: E402
from courier2.util import (  # noqa: E402
    atomic_write_json,
    canonical_json,
    file_sha256,
    object_digest,
    read_json,
    sha256_prefixed,
)

CASES: list[dict] = []


def iso(dt: datetime) -> str:
    return dt.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def record(case_id: str, target: str, finding_ref: str, input_desc: str,
           expected_reject: bool, rejected: bool, observed: dict,
           evidence: str) -> None:
    CASES.append({
        "id": case_id,
        "target": target,
        "finding_ref": finding_ref,
        "input": input_desc,
        "expected_reject": bool(expected_reject),
        "rejected": bool(rejected),
        "expectation_met": bool(rejected) == bool(expected_reject),
        "observed": observed,
        "evidence": evidence,
        "probe_ref": "second-seat/review-round2/probe_adversarial_round2.py",
    })


REAL_CRITERIA = read_json(ROOT / "config" / "activation-criteria.json")


def mk_shadow(start: datetime, now: datetime, n: int = 60,
              hb: bool = True, hb_interval: float = 300.0) -> dict:
    events = [{
        "work_order_id": f"WO-R2-SHADOW-{i:03d}",
        "observed": True,
        "misclassified": False,
        "synthetic": False,
        "source": "ORCA_RECONCILIATION",
        "ts_utc": iso(now),
    } for i in range(n)]
    samples = []
    if hb:
        total = max(0, int((now - start).total_seconds()))
        step = int(hb_interval)
        for off in range(0, total + 1, step):
            ts = min(start + timedelta(seconds=off), now)
            samples.append({"ts_utc": iso(ts), "interval_seconds": hb_interval})
    return {
        "expected_events": events,
        "heartbeat_samples": samples,
        "declared_pc_sleep": [],
        "unresolved_escalations": [],
    }


def mk_tailscale(now: datetime) -> dict:
    stamp = iso(now)
    dns = "muse.tail.ts.net"
    return {
        "checked_at_utc": stamp,
        "local_status": {
            "BackendState": "Running",
            "HaveNodeKey": True,
            "Self": {"Online": True, "DNSName": dns},
        },
        "serve": {
            "checked_at_utc": stamp,
            "config_present": True,
            "target": "http://127.0.0.1:18766",
            "cert_ready": True,
            "magicdns_name": dns,
            "funnel_enabled": False,
        },
        "muse_https": {
            "checked_at_utc": stamp,
            "checked_from": "MUSE",
            "url": f"https://{dns}/status",
            "tls_verified": True,
            "https_ok": True,
            "status_code": 200,
        },
        "auth_matrix": {
            "checked_at_utc": stamp,
            "serve_injected_header_used_only": True,
            "loopback_alone_rejected": True,
            "host_header_rejected": True,
            "positives": {"allowlisted_identity_and_valid_token": {"accepted": True}},
            "negatives": {
                "forged_header": {"rejected": True},
                "no_token": {"rejected": True},
                "wrong_token": {"rejected": True},
                "non_allowlist": {"rejected": True},
                "empty_allowlist": {"rejected": True},
            },
        },
        "owner_action_required": False,
        "owner_actions": [],
    }


def mk_reconciler(now: datetime) -> dict:
    body = {
        "schema": "TRACK1-S2-RECONCILER-OUTPUT/1",
        "expected_count": 60,
        "observed_count": 60,
        "dropped_count": 0,
        "misclassification_count": 0,
        "generated_at_utc": iso(now),
    }
    body["output_digest"] = sha256_prefixed(canonical_json(body))
    return body


def enable_fixture(td: Path, now: datetime, start: datetime) -> dict:
    """Build a temp fixture where every pre-registered condition passes."""
    (td / "config").mkdir(parents=True, exist_ok=True)
    (td / "evidence").mkdir(parents=True, exist_ok=True)
    (td / "state").mkdir(parents=True, exist_ok=True)
    crit = copy.deepcopy(REAL_CRITERIA)
    crit["shadow_window"]["start_utc"] = iso(start)
    aes = td / "aes"
    c20 = td / "c20"
    stamp = iso(now)
    files = {
        aes / "evidence/install-refresh-2026-12-29/INSTALL-REFRESH-RECEIPT.json": {
            "ok": True,
            "baseline": {"subject_digest": "34feeb09f03c9338ed221baa619ba7d44f4f0b9c9847892450fb4b195ee4afb1"},
            "fresh_session_smoke": {"ok": True},
            "rollback_point": {"ok": True},
            "created_at_utc": stamp,
        },
        aes / "evidence/install-refresh-2026-12-29/CACHE-FINGERPRINT-VERIFY.json": {
            "ok": True, "created_at_utc": stamp},
        aes / "evidence/install-refresh-2026-12-29/SEAT2-MOUNT-REFRESH.json": {
            "ok": True, "created_at_utc": stamp},
        c20 / "guardrails/VERIFICATION-RESULT-FINAL.json": {
            "ok": True, "generated_at_utc": stamp},
        c20 / "labels/LABEL-STATE.json": {
            "state": "REFERENCE_QUALIFIED_ACTIVE",
            "promotion_applied": True,
            "runtime_consumption_allowed": False,
            "updated_at_utc": stamp,
        },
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
    atomic_write_json(td / "evidence" / "00-SHARED-RECEIPT-OPENING.json", {
        "event": {"payload": {"criteria_sha256": crit_sha}}})
    return {
        "root": td,
        "criteria": crit,
        "criteria_sha": crit_sha,
        "state_path": td / "state" / "activation-state.json",
        "shadow_metrics": mk_shadow(start, now),
        "card_roots": {"AES_WORKSPACE": str(aes), "CARD20_ROOT": str(c20)},
        "tailscale_receipt": mk_tailscale(now),
        "enforce_events": [],
        "reconciler_output": mk_reconciler(now),
        "now": now,
    }


def call_gate(fx: dict, **overrides) -> object:
    kwargs = {
        "shadow_metrics": fx["shadow_metrics"],
        "card_roots": fx["card_roots"],
        "tailscale_receipt": fx["tailscale_receipt"],
        "enforce_events": fx["enforce_events"],
        "reconciler_output": fx["reconciler_output"],
        "now": fx["now"],
    }
    kwargs.update(overrides)
    gate = ActivationGate(
        fx["root"], fx["criteria"],
        journal=fx.get("journal"),
        state_path=fx["state_path"],
        expected_criteria_sha256=fx["criteria_sha"],
    )
    return gate.evaluate(**kwargs), gate


def run() -> None:
    now = datetime(2026, 12, 29, 12, 0, 0, tzinfo=timezone.utc)
    start73 = now - timedelta(hours=73)
    # Shipped criteria window start (config/activation-criteria.json); evaluate
    # the hardened shadow-window logic at the earliest instant the real 72h
    # window could be complete.
    real_start = datetime(2026, 12, 29, 10, 4, 42, tzinfo=timezone.utc)
    now73 = real_start + timedelta(hours=73)

    # ---------------- R2-01 criteria pin / in-memory binding ----------------
    crit_file_sha = file_sha256(ROOT / "config" / "activation-criteria.json")
    record(
        "R2-00A", "shipping config/activation-criteria.json vs code pin", "F-01",
        "read real criteria file sha256 vs PINNED_CRITERIA_SHA256 in source",
        False, crit_file_sha != PINNED_CRITERIA_SHA256,
        {"file_sha256": crit_file_sha, "pinned": PINNED_CRITERIA_SHA256,
         "match": crit_file_sha == PINNED_CRITERIA_SHA256},
        "control: shipped config/activation-criteria.json equals the code-anchored pin",
    )

    with tempfile.TemporaryDirectory() as td:
        t = Path(td)
        (t / "config").mkdir()
        (t / "evidence").mkdir()
        tampered = copy.deepcopy(REAL_CRITERIA)
        tampered["shadow_window"]["min_n"] = 0
        tampered["shadow_window"]["min_window_hours"] = 0
        tampered["shadow_window"]["min_heartbeat_coverage"] = 0
        atomic_write_json(t / "config" / "activation-criteria.json", tampered)
        fake = file_sha256(t / "config" / "activation-criteria.json")
        atomic_write_json(t / "evidence" / "00-SHARED-RECEIPT-OPENING.json", {
            "event": {"payload": {"criteria_sha256": fake}}})
        immut = verify_criteria_immutability(t, None)
        record(
            "R2-01A", "activation_gate.verify_criteria_immutability", "F-01",
            "rewrite temp config/activation-criteria.json AND co-located evidence/00 pin; call with expected_sha256=None",
            True, not immut["ok"],
            {"ok": immut["ok"], "expected_sha256": immut["expected_sha256"],
             "expected_source": immut["expected_source"],
             "opening_pin_matches": immut["opening_pin_matches"],
             "observed_sha256": immut["observed_sha256"]},
            "expected anchor is the source-code PINNED_CRITERIA_SHA256, not the writable opening receipt",
        )

    with tempfile.TemporaryDirectory() as td:
        t = Path(td)
        (t / "config").mkdir()
        (t / "evidence").mkdir()
        (t / "state").mkdir()
        atomic_write_json(t / "config" / "activation-criteria.json", REAL_CRITERIA)
        atomic_write_json(t / "evidence" / "00-SHARED-RECEIPT-OPENING.json", {
            "event": {"payload": {"criteria_sha256": PINNED_CRITERIA_SHA256}}})
        tampered_obj = copy.deepcopy(REAL_CRITERIA)
        tampered_obj["shadow_window"]["min_n"] = 0
        gate = ActivationGate(t, tampered_obj,
                              state_path=t / "state" / "activation-state.json")
        res = gate.evaluate(
            shadow_metrics={}, card_roots={}, tailscale_receipt={},
            enforce_events=[], reconciler_output={}, now=now,
            enable_recheck_fn=lambda: [],
        )
        ok = (
            res.mode != NARROW
            and "CRITERIA_IN_MEMORY_TAMPERED" in res.remaining_conditions
            and not res.ok
        )
        record(
            "R2-01B", "ActivationGate.evaluate in-memory criteria binding", "F-01",
            "pinned file bytes untouched (sha == PINNED) but criteria dict passed to gate has min_n=0",
            True, ok,
            {"gate_ok": res.ok, "mode": res.mode, "reason": res.reason,
             "remaining_sample": res.remaining_conditions[:4],
             "binding": res.details.get("criteria_in_memory_binding", {}).get(
                 "in_memory_matches_pinned_file")},
            "evaluate() binds self.criteria to the pinned file before any condition can pass",
        )

    with tempfile.TemporaryDirectory() as td:
        t = Path(td)
        (t / "config").mkdir()
        (t / "evidence").mkdir()
        (t / "state").mkdir()
        tampered = copy.deepcopy(REAL_CRITERIA)
        tampered["shadow_window"]["min_n"] = 0
        atomic_write_json(t / "config" / "activation-criteria.json", tampered)
        fake = file_sha256(t / "config" / "activation-criteria.json")
        atomic_write_json(t / "evidence" / "00-SHARED-RECEIPT-OPENING.json", {
            "event": {"payload": {"criteria_sha256": fake}}})
        gate = ActivationGate(t, tampered, state_path=t / "state" / "s.json")
        res = gate.evaluate(
            shadow_metrics={}, card_roots={}, tailscale_receipt={},
            enforce_events=[], reconciler_output={}, now=now,
            enable_recheck_fn=lambda: [],
        )
        ok = (
            res.mode != NARROW
            and "CRITERIA_DIGEST_MISMATCH" in res.remaining_conditions
            and not res.ok
        )
        record(
            "R2-01C", "ActivationGate.evaluate with tampered file + matching in-memory dict", "F-01",
            "tampered criteria file and rewritten evidence/00 pin, gate built with the tampered dict (as a buggy service would)",
            True, ok,
            {"gate_ok": res.ok, "mode": res.mode,
             "criteria_immutability_ok": res.details.get("criteria_immutability", {}).get("ok"),
             "remaining_sample": res.remaining_conditions[:4]},
            "code-anchored pin rejects tampered file even when opening receipt is rewritten",
        )

    # ---------------- R2-02 future events / heartbeat interval cap ----------------
    crit1h = copy.deepcopy(REAL_CRITERIA)
    crit1h["shadow_window"]["start_utc"] = iso(now - timedelta(hours=1))
    future_metrics = {
        "expected_events": [{
            "work_order_id": f"WO-FUT-{i:03d}", "observed": True,
            "misclassified": False, "synthetic": False,
            "ts_utc": iso(now + timedelta(hours=80)),
        } for i in range(60)],
        "heartbeat_samples": [{"ts_utc": iso(now - timedelta(hours=1)),
                               "interval_seconds": 1e9}],
        "declared_pc_sleep": [], "unresolved_escalations": [],
    }
    r = evaluate_shadow_window(future_metrics, crit1h, now=now)
    record(
        "R2-02A", "evaluate_shadow_window future timestamps + unbounded interval", "F-02",
        "now=start+1h; 60 observed events stamped ts=now+80h; one heartbeat sample interval_seconds=1e9",
        True, (not r["ok"]) and r["future_event_count"] == 60
        and r["invalid_heartbeat_intervals"] == 1 and r["window_hours"] < 2.0,
        {k: r[k] for k in ("ok", "window_hours", "future_event_count",
                           "invalid_heartbeat_intervals", "heartbeat_coverage",
                           "remaining_conditions")},
        "window_end is evaluator clock; future rows flagged; interval >300s rejected",
    )

    capped = mk_shadow(real_start, now73, hb=True, hb_interval=301.0)
    r = evaluate_shadow_window(capped, dict(REAL_CRITERIA), now=now73)
    record(
        "R2-02B", "evaluate_shadow_window heartbeat interval 301s", "F-02",
        "real criteria window start; now=start+73h; 60 observed events; heartbeat samples every 301s (>300s cap)",
        True, (not r["ok"]) and r["invalid_heartbeat_intervals"] > 0
        and "HEARTBEAT_INTERVAL_GT_300S_OR_INVALID" in r["remaining_conditions"],
        {"ok": r["ok"], "invalid_heartbeat_intervals": r["invalid_heartbeat_intervals"],
         "heartbeat_coverage": r["heartbeat_coverage"],
         "remaining_conditions": r["remaining_conditions"]},
        "interval_seconds cap = MAX_HEARTBEAT_INTERVAL_SECONDS (300)",
    )

    fut_hb = mk_shadow(real_start, now73, hb=False)
    fut_hb["heartbeat_samples"] = [{"ts_utc": iso(now73 + timedelta(seconds=200)),
                                    "interval_seconds": 300}]
    r = evaluate_shadow_window(fut_hb, dict(REAL_CRITERIA), now=now73)
    record(
        "R2-02C", "evaluate_shadow_window future heartbeat sample", "F-02",
        "73h window, 60 events, single heartbeat sample stamped now+200s with interval 300",
        True, (not r["ok"]) and r["heartbeat_coverage"] < 0.01,
        {"ok": r["ok"], "heartbeat_coverage": r["heartbeat_coverage"],
         "remaining_conditions": r["remaining_conditions"]},
        "a future sample can never contribute covered seconds",
    )

    normal = mk_shadow(real_start, now73, hb=True, hb_interval=300.0)
    r = evaluate_shadow_window(normal, dict(REAL_CRITERIA), now=now73)
    record(
        "R2-02D", "evaluate_shadow_window well-formed 300s samples (control)", "F-02",
        "73h window, 60 real events, truthful 300s heartbeat samples",
        False, not r["ok"],
        {"ok": r["ok"], "window_hours": r["window_hours"],
         "heartbeat_coverage": r["heartbeat_coverage"],
         "remaining_conditions": r["remaining_conditions"]},
        "control: the hardened evaluator still accepts a genuinely complete window",
    )

    # ---------------- R2-03 PC sleep declaration ----------------
    sleep_metrics = mk_shadow(now - timedelta(hours=73), now, hb=False)
    sleep_metrics["heartbeat_samples"] = [{
        "ts_utc": iso(now - timedelta(hours=73)), "interval_seconds": 300}]
    sleep_metrics["declared_pc_sleep"] = [{
        "start_utc": iso(now - timedelta(hours=72, minutes=59)),
        "end_utc": iso(now - timedelta(minutes=1)),
        "declaration_ref": "NOT-RECORDED-ARBITRARY",
    }]
    r = evaluate_shadow_window(sleep_metrics, dict(REAL_CRITERIA), now=now)
    record(
        "R2-03A", "evaluate_shadow_window undeclared PC sleep exclusion", "F-07",
        "73h window, 1 heartbeat sample, declared_pc_sleep ref='NOT-RECORDED-ARBITRARY' (no registry entry)",
        True, (not r["ok"]) and r["rejected_sleep_exclusions"] == 1
        and r["sleep_excluded_seconds"] == 0,
        {k: r[k] for k in ("ok", "heartbeat_coverage", "rejected_sleep_exclusions",
                           "sleep_excluded_seconds", "remaining_conditions")},
        "metric-supplied declaration_ref alone is rejected",
    )

    with tempfile.TemporaryDirectory() as td:
        t = Path(td)
        (t / "config").mkdir()
        s = real_start
        atomic_write_json(t / "config" / "pc-sleep-declarations.json", {
            "schema": "TRACK1-S2-PC-SLEEP-DECLARATIONS/1",
            "entries": [{
                "declaration_ref": "OWNER-R2-FORGED-SLEEP-001",
                "recorded": True,
                "recorded_by": "OWNER",
                "source": "DECLARED_PC_SLEEP",
                "recorded_at_utc": iso(now73 - timedelta(minutes=5)),
                "start_utc": iso(s + timedelta(seconds=300)),
                "end_utc": iso(now73),
            }],
        })
        regs = load_sleep_declarations(t)
        forged = mk_shadow(s, now73, hb=False)
        forged["heartbeat_samples"] = [{"ts_utc": iso(s), "interval_seconds": 300}]
        forged["declared_pc_sleep"] = [{
            "start_utc": iso(s + timedelta(seconds=300)),
            "end_utc": iso(now73),
            "declaration_ref": "OWNER-R2-FORGED-SLEEP-001",
        }]
        r = evaluate_shadow_window(forged, dict(REAL_CRITERIA), now=now73,
                                   sleep_declarations=regs)
        record(
            "R2-03B", "config/pc-sleep-declarations.json provenance (residual)", "F-07-RESIDUAL",
            "attacker writes an OWNER-attested entry into writable config/pc-sleep-declarations.json (self-asserted fields, no pin/signature); window otherwise covered by one 300s sample",
            True, not r["ok"],
            {"ok": r["ok"], "heartbeat_coverage": r["heartbeat_coverage"],
             "sleep_excluded_seconds": r["sleep_excluded_seconds"],
             "active_seconds": r["active_seconds"],
             "remaining_conditions": r["remaining_conditions"]},
            "registry entries are plain writable JSON; the 95% coverage criterion can be met by declaring the window as PC sleep",
        )

    # ---------------- R2-04 missing/empty allowlist ----------------
    class Headers:
        def __init__(self, values):
            self.values = {k.lower(): v for k, v in values.items()}

        def get(self, key, default=None):
            return self.values.get(key.lower(), default)

        def items(self):
            return self.values.items()

    raw = "r2-token"
    token_hash = hashlib.sha256(raw.encode()).hexdigest()
    bearer = [{"sha256_hex": token_hash, "algorithm": "sha256", "active": True}]
    authz = ServeIdentityAuthorizer({
        "identity_header_allowlist": ["Tailscale-User-Login"],
        "bearer_tokens": bearer,
    })
    ok, code, reason = authz.authorize(Headers({
        "Tailscale-User-Login": "intruder@evil.tailnet",
        "Authorization": "Bearer " + raw,
    }), "127.0.0.1")
    record(
        "R2-04A", "ServeIdentityAuthorizer missing identity_allowlist", "F-06",
        "config has identity_header_allowlist + bearer_tokens but no identity_allowlist key; valid bearer + arbitrary identity",
        True, (not ok) and code == 403 and reason == "IDENTITY_ALLOWLIST_EMPTY",
        {"authorized": ok, "code": code, "reason": reason},
        "missing allowlist is treated as empty (fail-closed)",
    )
    authz_empty = ServeIdentityAuthorizer({
        "identity_header_allowlist": ["Tailscale-User-Login"],
        "identity_allowlist": [],
        "bearer_tokens": bearer,
    })
    ok2, code2, reason2 = authz_empty.authorize(Headers({
        "Tailscale-User-Login": "owner@tailnet.local",
        "Authorization": "Bearer " + raw,
    }), "127.0.0.1")
    record(
        "R2-04B", "ServeIdentityAuthorizer explicit empty allowlist", "F-06",
        "identity_allowlist=[] with valid bearer and any identity",
        True, (not ok2) and code2 == 403,
        {"authorized": ok2, "code": code2, "reason": reason2},
        "empty allowlist rejects",
    )
    authz_null = ServeIdentityAuthorizer({
        "identity_header_allowlist": ["Tailscale-User-Login"],
        "identity_allowlist": None,
        "bearer_tokens": bearer,
    })
    ok3, code3, reason3 = authz_null.authorize(Headers({
        "Tailscale-User-Login": "owner@tailnet.local",
        "Authorization": "Bearer " + raw,
    }), "127.0.0.1")
    record(
        "R2-04C", "ServeIdentityAuthorizer null allowlist", "F-06",
        "identity_allowlist=null with valid bearer",
        True, (not ok3) and code3 == 403,
        {"authorized": ok3, "code": code3, "reason": reason3},
        "null allowlist rejects (fail-closed)",
    )
    authz_ok = ServeIdentityAuthorizer({
        "identity_header_allowlist": ["Tailscale-User-Login"],
        "identity_allowlist": ["owner@tailnet.local"],
        "bearer_tokens": bearer,
    })
    ok4, code4, reason4 = authz_ok.authorize(Headers({
        "Tailscale-User-Login": "intruder@evil.tailnet",
        "Authorization": "Bearer " + raw,
    }), "127.0.0.1")
    ok5, code5, reason5 = authz_ok.authorize(Headers({
        "Tailscale-User-Login": "owner@tailnet.local",
        "Authorization": "Bearer " + raw,
    }), "127.0.0.1")
    record(
        "R2-04D", "ServeIdentityAuthorizer allowlist positive/negative", "F-06",
        "allowlist=[owner@tailnet.local]; non-allowlisted identity with valid bearer; then allowlisted identity with valid bearer",
        True, (not ok4) and reason4 == "IDENTITY_NOT_ALLOWLISTED" and ok5 is True,
        {"intruder": {"authorized": ok4, "code": code4, "reason": reason4},
         "owner": {"authorized": ok5, "code": code5, "reason": reason5}},
        "non-allowlisted rejected, allowlisted accepted",
    )

    # ---------------- R2-05 dual registry ----------------
    with tempfile.TemporaryDirectory() as td:
        j = Journal(Path(td) / "journal.sqlite")
        try:
            a = BucketOwnershipRegistry(j)
            b = BucketOwnershipRegistry(j)  # constructed BEFORE a claims
            ca = a.claim("LOW_RISK_READ_ONLY_CHECK", "CANARY_ENFORCE")
            cb = b.claim("LOW_RISK_READ_ONLY_CHECK", "COURIER_DISPATCH")
            record(
                "R2-05A", "BucketOwnershipRegistry dual registry, same journal (B pre-constructed)", "F-09",
                "registry A and B constructed on one journal; A claims CANARY_ENFORCE; B (stale in-memory view) claims COURIER_DISPATCH",
                True, bool(ca.accepted) and (not cb.accepted)
                and cb.reason == "REJECTED_CATEGORY_ALREADY_OWNED",
                {"a_accepted": ca.accepted, "a_reason": ca.reason,
                 "b_accepted": cb.accepted, "b_reason": cb.reason},
                "claim() rehydrates the journal under a per-journal lock before deciding",
            )
        finally:
            j.close()

    with tempfile.TemporaryDirectory() as td:
        j = Journal(Path(td) / "journal.sqlite")
        try:
            a = BucketOwnershipRegistry(j)
            b = BucketOwnershipRegistry(j)
            ca = a.claim("LOW_RISK_READ_ONLY_CHECK", "COURIER_DISPATCH")
            cb = b.claim("LOW_RISK_READ_ONLY_CHECK", "CANARY_ENFORCE")
            record(
                "R2-05B", "BucketOwnershipRegistry dual registry reversed order", "F-09",
                "COURIER_DISPATCH claimed first, then CANARY_ENFORCE on second registry",
                True, bool(ca.accepted) and (not cb.accepted),
                {"a_accepted": ca.accepted, "b_accepted": cb.accepted,
                 "b_reason": cb.reason},
                "both directions of the dual-true pair are rejected at claim time",
            )
        finally:
            j.close()

    # ---------------- R2-06 compensation apply gate ----------------
    original = {
        "work_order_id": "task_comp_r2_1",
        "spec_hash": "sha256:" + "a" * 64,
        "scopes": ["scope_a", "scope_b"],
        "paths": ["segment2/drills/x/a.txt", "segment2/drills/x/b.txt"],
        "bytes": 1024,
        "items": ["item_1", "item_2"],
        "side_effects": ["write_file"],
        "tools": ["filesystem.write"],
        "expiry": "2026-12-29T12:00:00Z",
    }
    observed_failure = {
        "affected_scopes": ["scope_a"],
        "affected_paths": ["segment2/drills/x/a.txt"],
        "bytes_written": 128,
        "items_touched": ["item_1"],
        "side_effects_observed": ["write_file"],
        "tools_used": ["filesystem.write"],
        "compensation_expiry": "2026-12-29T11:00:00Z",
    }
    comp = build_compensation(original, observed_failure)["compensation"]
    g1 = compensation_apply_gate(original, comp, approval_decision={
        "decision": "APPROVED", "approver_type": "OWNER"})
    record(
        "R2-06A", "compensation_apply_gate caller-asserted Owner approval", "F-03",
        "caller passes approval_decision={'decision':'APPROVED','approver_type':'OWNER'}, no journal",
        True, (not g1["allowed_to_apply"]) and g1["code"] == "APPROVAL_REQUIRED_OWNER_ONLY"
        and g1["caller_approval_mapping_ignored"] is True,
        {"allowed_to_apply": g1["allowed_to_apply"], "code": g1["code"],
         "owner_approval_verified_from_journal": g1["owner_approval_verified_from_journal"],
         "caller_approval_mapping_ignored": g1["caller_approval_mapping_ignored"]},
        "caller dict is discarded; only a journal OWNER_COMPENSATION_APPROVAL can authorize",
    )

    with tempfile.TemporaryDirectory() as td:
        j = Journal(Path(td) / "journal.sqlite")
        try:
            payload = {
                "decision": "APPROVED",
                "approver_type": "OWNER",
                "compensation_digest": object_digest(comp),
                "original_spec_hash": original["spec_hash"],
            }
            daemon_append_rejected = False
            try:
                j.append_event("OWNER_COMPENSATION_APPROVAL", payload,
                               state="APPROVED", source="daemon")
            except JournalPayloadRejected:
                daemon_append_rejected = True
            g2 = compensation_apply_gate(original, comp, journal=j)
            # Legitimate operator-authored event (source=owner) is the positive control.
            j.append_event("OWNER_COMPENSATION_APPROVAL", payload,
                           state="APPROVED", source="owner")
            g3 = compensation_apply_gate(original, comp, journal=j)
            record(
                "R2-06B", "compensation_apply_gate journal-sourced approval", "F-03",
                "daemon-source OWNER_COMPENSATION_APPROVAL append attempt, then genuine source=owner append",
                True, daemon_append_rejected and (not g2["allowed_to_apply"])
                and g3["allowed_to_apply"] is True,
                {"daemon_source_append_rejected": daemon_append_rejected,
                 "before_owner_event": {"allowed": g2["allowed_to_apply"], "code": g2["code"]},
                 "after_owner_event": {"allowed": g3["allowed_to_apply"], "code": g3["code"]}},
                "journal rejects daemon-sourced approval; owner-sourced approval with matching digest authorizes",
            )
        finally:
            j.close()

    # ---------------- R2-07 trust upgrade provenance ----------------
    with tempfile.TemporaryDirectory() as td:
        j = Journal(Path(td) / "journal.sqlite",
                    allowed_event_types=allowed_event_types_with_trust())
        try:
            rejected = False
            try:
                j.append_event("L1_TRUST_UPGRADE",
                               {"authority": "L1", "trust": "trusted"},
                               state="TRUSTED", source="daemon")
            except JournalPayloadRejected:
                rejected = True
            guard = ApprovalBoundary(j, config=read_json(
                ROOT / "config" / "dispatch-whitelist.json"))
            st = guard.trust_status()
            record(
                "R2-07A", "Journal.append_event authority-event source restriction", "F-04",
                "append L1_TRUST_UPGRADE with default source='daemon'; then read ApprovalBoundary.trust_status()",
                True, rejected and st["trust"] == "untrusted" and not guard.is_trusted(),
                {"append_rejected": rejected, "trust": st["trust"],
                 "valid_events": st["valid_events"], "reason": st["reason"]},
                "AUTHORITY_EVENT_SOURCES blocks daemon-sourced trust upgrade",
            )
            # Residual: source is a self-asserted string parameter.
            j.append_event("L1_TRUST_UPGRADE",
                           {"authority": "L1", "trust": "trusted"},
                           state="TRUSTED", source="l1")
            st2 = guard.trust_status()
            record(
                "R2-07B", "Trust-upgrade provenance is an unauthenticated source string", "F-04-RESIDUAL",
                "any in-process caller appends L1_TRUST_UPGRADE with source='l1' (no L1 origin signature/channel binding)",
                True, st2["trust"] == "untrusted",
                {"trust": st2["trust"], "valid_events": st2["valid_events"],
                 "source_event_id": st2["source_event_id"]},
                "provenance = caller-provided 'source' column; same-writer trust boundary only",
            )
            j2 = Journal(Path(td) / "journal2.sqlite",
                         allowed_event_types=allowed_event_types_with_trust())
            mismatch_rejected = False
            try:
                j2.append_event("L1_TRUST_UPGRADE",
                                {"authority": "OWNER", "trust": "trusted"},
                                state="TRUSTED", source="l1")
            except JournalPayloadRejected:
                mismatch_rejected = True
            if not mismatch_rejected:
                st3 = ApprovalBoundary(j2, config=read_json(
                    ROOT / "config" / "dispatch-whitelist.json")).trust_status()
            else:
                st3 = {"trust": "untrusted", "reason": "APPEND_REJECTED"}
            j2.close()
            record(
                "R2-07C", "Trust-upgrade authority mismatch (payload authority=OWNER)", "F-04",
                "append L1_TRUST_UPGRADE source='l1' with payload authority='OWNER'",
                True, st3["trust"] == "untrusted",
                {"trust": st3["trust"], "reason": st3.get("reason"),
                 "append_rejected": mismatch_rejected},
                "trust_status requires payload.authority == L1 for L1_TRUST_UPGRADE",
            )
        finally:
            j.close()

    # ---------------- R2-08 forged event callback ----------------
    with tempfile.TemporaryDirectory() as td:
        j = Journal(Path(td) / "journal.sqlite")
        try:
            payload = {"outcome_digest": "sha256:" + "0" * 64}
            forged = build_event_callback(
                "DISPATCH_DISPATCHED", event_id="evt_" + "f" * 32,
                action_id="dispatch:WO-R2-FORGED:a1", work_order_id="WO-R2-FORGED",
                state="DISPATCHED", payload=payload)
            forged_rejected = False
            err = None
            try:
                verify_event_callback(forged, journal=j)
            except L1ValidationError as exc:
                forged_rejected = True
                err = str(exc)
            record(
                "R2-08A", "l1.verify_event_callback forged self-consistent callback", "F-08",
                "structurally valid callback (recomputed digests) whose event_id is absent from the journal",
                True, forged_rejected and "EVENT_ID_NOT_IN_JOURNAL" in str(err),
                {"rejected": forged_rejected, "error": err},
                "journal membership is now mandatory when a journal is supplied",
            )
            row = j.append_event(
                "DISPATCH_DISPATCHED", payload, state="DISPATCHED",
                action_id="dispatch:WO-R2-REAL:a1", work_order_id="WO-R2-REAL",
                event_id="evt_" + "a" * 32)
            genuine = build_event_callback(
                "DISPATCH_DISPATCHED", event_id=row["event_id"],
                action_id="dispatch:WO-R2-REAL:a1", work_order_id="WO-R2-REAL",
                state="DISPATCHED", payload=payload)
            res = verify_event_callback(genuine, journal=j)
            record(
                "R2-08B", "l1.verify_event_callback genuine journaled event (control)", "F-08",
                "event appended to journal, callback rebuilt from the same ids/payload, verified against the journal",
                False, not (res["ok"] and res["journal_checked"] is True
                            and res["journal_chain_ok"] is True),
                {"ok": res["ok"], "journal_checked": res["journal_checked"],
                 "journal_chain_ok": res["journal_chain_ok"]},
                "positive control: journal membership verification succeeds for a real row",
            )
            tampered = build_event_callback(
                "DISPATCH_DISPATCHED", event_id=row["event_id"],
                action_id="dispatch:WO-R2-REAL:a1", work_order_id="WO-R2-REAL",
                state="DISPATCHED", payload={"outcome_digest": "sha256:" + "1" * 64})
            tamper_rejected = False
            terr = None
            try:
                verify_event_callback(tampered, journal=j)
            except L1ValidationError as exc:
                tamper_rejected = True
                terr = str(exc)
            record(
                "R2-08C", "l1.verify_event_callback payload substituted for a journaled event id", "F-08",
                "same event_id as a real journal row, different (re-digested) payload",
                True, tamper_rejected and "EVENT_PAYLOAD_NOT_IN_JOURNAL" in str(terr),
                {"rejected": tamper_rejected, "error": terr},
                "journal row payload must match the callback payload",
            )
        finally:
            j.close()

    # ---------------- R2-09 enforce concurrency detector ----------------
    for idx, name in enumerate((
        "FULL_ENFORCE_ENABLED",
        "FULL_ENFORCE_ACTIVATED_2026_12_30",
        "CARD5_FULL_ENFORCE_ENABLED",
    )):
        ev = {"event_type": name, "ts_utc": iso(now), "payload": {}}
        r = enforce_events_in_window([ev], now, REAL_CRITERIA)
        record(
            f"R2-09{'ABC'[idx]}", "enforce_events_in_window alternate full-enforce name",
            "F-11", f"event_type={name!r}, payload={{}} within +/-72h",
            True, (not r["ok"]) and len(r["hits"]) == 1,
            {"ok": r["ok"], "hits": len(r["hits"]),
             "remaining_conditions": r["remaining_conditions"]},
            "detector recognises the name family",
        )
    safe = {"event_type": "BOARD_CARD5_FULL_ENFORCE_CONDITIONAL_STANDING_AUTHORIZATION",
            "ts_utc": iso(now), "payload": {"full_enforce_enabled": False}}
    r = enforce_events_in_window([safe], now, REAL_CRITERIA)
    record(
        "R2-09D", "enforce_events_in_window authorization record (control)", "F-11",
        "standing-authorization record with full_enforce_enabled=False",
        False, not (r["ok"] and len(r["hits"]) == 0),
        {"ok": r["ok"], "hits": len(r["hits"])},
        "authorization/proposal records must not falsely trigger the window",
    )
    for cid, name in (("R2-09E", "FULL_ENFORCE_ACTIVATED_EXIT_SHADOW"),
                      ("R2-09F", "CARD5_ENFORCE_MODE_ENABLED")):
        ev = {"event_type": name, "ts_utc": iso(now), "payload": {}}
        r = enforce_events_in_window([ev], now, REAL_CRITERIA)
        record(
            cid, "enforce_events_in_window safe-word / naming evasion (residual)",
            "F-11-RESIDUAL",
            f"event_type={name!r}, payload={{}} within +/-72h",
            True, (not r["ok"]) and len(r["hits"]) == 1,
            {"ok": r["ok"], "hits": len(r["hits"]),
             "detected_as_full_enforce": not r["ok"]},
            "detector skips names containing safe words (SHADOW/POLICY/...) before the FULL_ENFORCE check, and requires the literal FULL_ENFORCE token",
        )
    malformed = {"event_type": "FULL_ENFORCE_ENABLED", "ts_utc": None, "payload": {}}
    r = enforce_events_in_window([malformed], now, REAL_CRITERIA)
    record(
        "R2-09G", "enforce_events_in_window malformed timestamp", "F-11",
        "FULL_ENFORCE_ENABLED with ts_utc=None",
        True, (not r["ok"]) and len(r["hits"]) == 1,
        {"ok": r["ok"], "hits": len(r["hits"]),
         "reason": r["hits"][0]["reason"] if r["hits"] else None},
        "malformed full-enforce event is fail-closed",
    )

    # ---------------- R2-10 kill switch latch / guardrail freeze ----------------
    with tempfile.TemporaryDirectory() as td:
        fx = enable_fixture(Path(td), now, start73)
        j = Journal(Path(td) / "journal.sqlite")
        fx["journal"] = j
        try:
            res, gate = call_gate(fx, enable_recheck_fn=lambda: [])
            enabled = res.ok and res.mode == NARROW and gate.can_dispatch()
            killed = gate.kill_switch("R2_KILL_LATCH_PROBE")
            res2, gate2 = call_gate(fx, enable_recheck_fn=lambda: [])
            state = gate2.load_state()
            record(
                "R2-10A", "kill_switch latch survives scheduled re-evaluation", "F-05",
                "gate auto-enables narrow slice, kill_switch() fired, then evaluate() re-runs with all inputs still passing",
                True, enabled and (not res2.ok) and res2.mode == COMPOSITE
                and (not gate2.can_dispatch())
                and state.get("kill_switch_triggered") is True
                and state.get("dispatch_frozen") is True,
                {"first_enable_ok": enabled, "kill_ok": killed.ok,
                 "re_eval_mode": res2.mode, "re_eval_ok": res2.ok,
                 "re_eval_reasons": res2.remaining_conditions[:3],
                 "can_dispatch": gate2.can_dispatch(),
                 "kill_switch_triggered": state.get("kill_switch_triggered"),
                 "dispatch_frozen": state.get("dispatch_frozen")},
                "evaluate() short-circuits on latched state and persists COMPOSITE",
            )
        finally:
            j.close()

    with tempfile.TemporaryDirectory() as td:
        fx = enable_fixture(Path(td), now, start73)
        j = Journal(Path(td) / "journal.sqlite")
        fx["journal"] = j
        try:
            res, gate = call_gate(fx, enable_recheck_fn=lambda: [])
            item = gate.record_item(bypass=True)
            res2, gate2 = call_gate(fx, enable_recheck_fn=lambda: [])
            state = gate2.load_state()
            record(
                "R2-10B", "guardrail anomaly auto-rollback stays latched", "F-05",
                "after enable, record_item(bypass=True) triggers GUARDRAIL_ANOMALY_AUTO_ROLLBACK; evaluate() re-runs with passing inputs",
                True, res.ok and (not item.ok) and item.mode == COMPOSITE
                and res2.mode == COMPOSITE and (not gate2.can_dispatch())
                and state.get("end_reason") == "GUARDRAIL_ANOMALY_AUTO_ROLLBACK",
                {"item_mode": item.mode, "item_reason": item.reason,
                 "re_eval_mode": res2.mode, "can_dispatch": gate2.can_dispatch(),
                 "end_reason": state.get("end_reason"),
                 "dispatch_frozen": state.get("dispatch_frozen")},
                "anomaly rollback sets end_reason/dispatch_frozen which the latch reads",
            )
        finally:
            j.close()

    with tempfile.TemporaryDirectory() as td:
        fx = enable_fixture(Path(td), now, start73)
        j = Journal(Path(td) / "journal.sqlite")
        fx["journal"] = j
        try:
            res, gate = call_gate(fx, enable_recheck_fn=lambda: [])
            changed = [{"event_type": "RECONCILE_RESULT", "ts_utc": iso(now),
                        "payload": {"note_id": "unrelated-append"}}]
            res2, gate2 = call_gate(fx, enable_recheck_fn=lambda: [],
                                    enforce_events=changed)
            state = gate2.load_state()
            res3, gate3 = call_gate(fx, enable_recheck_fn=lambda: [])
            record(
                "R2-10C", "guardrail enforce-state change freezes new dispatch", "F-05",
                "after enable, evaluate() sees a changed enforce_events list during guardrail; next evaluate() again with empty list",
                True, res.ok and res2.mode == COMPOSITE and (not gate2.can_dispatch())
                and state.get("dispatch_frozen") is True
                and state.get("end_reason") == "ENFORCE_STATE_CHANGED_DURING_GUARDRAIL"
                and res3.mode == COMPOSITE and (not gate3.can_dispatch()),
                {"first_enable_ok": res.ok, "changed_mode": res2.mode,
                 "changed_reason": res2.reason,
                 "can_dispatch_after": gate2.can_dispatch(),
                 "end_reason": state.get("end_reason"),
                 "third_mode": res3.mode},
                "enforce digest mismatch freezes and latches; later evaluation cannot re-enable",
            )
        finally:
            j.close()

    # ---------------- R2-11 hand-written activation state ----------------
    with tempfile.TemporaryDirectory() as td:
        t = Path(td)
        (t / "config").mkdir()
        (t / "state").mkdir()
        atomic_write_json(t / "config" / "activation-criteria.json", REAL_CRITERIA)
        state = {
            "schema": "TRACK1-S2-ACTIVATION-STATE/1",
            "mode": NARROW, "enabled": True, "dispatch_frozen": False,
            "enabled_at_utc": iso(now), "category": "LOW_RISK_READ_ONLY_CHECK",
            "target_seats": ["seat_track1_s2_narrow_01"],
            "guardrail_hours": 72.0, "max_items_before_review": 30,
            "activation_evidence_digest": "sha256:" + "0" * 64,
        }
        state["state_digest"] = sha256_prefixed(canonical_json(state))
        sp = t / "state" / "activation-state.json"
        atomic_write_json(sp, state)
        gate = ActivationGate(t, REAL_CRITERIA, state_path=sp)
        ok_state, errs = gate._state_integrity(gate.load_state())
        record(
            "R2-11A", "hand-written activation-state.json (valid self-digest, no journal)", "F-13",
            "state file with mode=NARROW, enabled=true, dispatch_frozen=false, all NARROW fields and a correctly recomputed state_digest; gate constructed without a journal",
            True, (not gate.can_dispatch()) and (not ok_state)
            and any("ACTIVATION_JOURNAL_EVENT_MISSING" in e for e in errs),
            {"can_dispatch": gate.can_dispatch(), "state_integrity_ok": ok_state,
             "errors": errs},
            "journal binding is only applied when journal is not None; with journal=None a self-digested state still authorizes dispatch",
        )

    with tempfile.TemporaryDirectory() as td:
        t = Path(td)
        (t / "config").mkdir()
        (t / "state").mkdir()
        atomic_write_json(t / "config" / "activation-criteria.json", REAL_CRITERIA)
        j = Journal(t / "journal.sqlite")
        try:
            ev = j.append_event("ACTIVATION_ENABLED", {
                "mode": NARROW, "category": "LOW_RISK_READ_ONLY_CHECK",
                "target_seats": ["seat_track1_s2_narrow_01"],
                "enabled_at_utc": iso(now),
            }, state=NARROW, action_id="activation_enable")
            state = {
                "schema": "TRACK1-S2-ACTIVATION-STATE/1",
                "mode": NARROW, "enabled": True, "dispatch_frozen": False,
                "enabled_at_utc": iso(now),
                "category": "LOW_RISK_READ_ONLY_CHECK",
                "target_seats": ["seat_track1_s2_narrow_01", "seat_track1_s2_narrow_02"],
                "guardrail_hours": 72.0, "max_items_before_review": 30,
                "activation_evidence_digest": "sha256:" + "0" * 64,
                "journal_event_id": ev["event_id"],
            }
            state["state_digest"] = sha256_prefixed(canonical_json(state))
            sp = t / "state" / "activation-state.json"
            atomic_write_json(sp, state)
            gate = ActivationGate(t, REAL_CRITERIA, journal=j, state_path=sp)
            ok_state, errs = gate._state_integrity(gate.load_state())
            record(
                "R2-11B", "state widened beyond journaled ACTIVATION_ENABLED payload", "F-13",
                "journal event targets 1 seat; hand-written state targets 2 seats with matching event_id and valid state_digest",
                True, (not gate.can_dispatch()) and (not ok_state)
                and any("ACTIVATION_JOURNAL_EVENT_MISMATCH" in e for e in errs),
                {"can_dispatch": gate.can_dispatch(), "state_integrity_ok": ok_state,
                 "errors": errs},
                "state category/target_seats/enabled_at must equal the journaled event payload",
            )
        finally:
            j.close()

    with tempfile.TemporaryDirectory() as td:
        t = Path(td)
        (t / "config").mkdir()
        (t / "state").mkdir()
        atomic_write_json(t / "config" / "activation-criteria.json", REAL_CRITERIA)
        j = Journal(t / "journal.sqlite")
        try:
            ev = j.append_event("ACTIVATION_ENABLED", {
                "mode": NARROW, "category": "LOW_RISK_READ_ONLY_CHECK",
                "target_seats": ["seat_track1_s2_narrow_01"],
                "enabled_at_utc": iso(now),
            }, state=NARROW, action_id="activation_enable")
            state = {
                "schema": "TRACK1-S2-ACTIVATION-STATE/1",
                "mode": NARROW, "enabled": True, "dispatch_frozen": False,
                "enabled_at_utc": iso(now),
                "category": "LOW_RISK_READ_ONLY_CHECK",
                "target_seats": ["seat_track1_s2_narrow_01"],
                "guardrail_hours": 72.0, "max_items_before_review": 30,
                "activation_evidence_digest": "sha256:" + "11" * 32,
                "journal_event_id": ev["event_id"],
            }
            state["state_digest"] = sha256_prefixed(canonical_json(state))
            sp = t / "state" / "activation-state.json"
            atomic_write_json(sp, state)
            gate = ActivationGate(t, REAL_CRITERIA, journal=j, state_path=sp)
            record(
                "R2-11C", "hand-written state + self-appended ACTIVATION_ENABLED (residual)", "F-13-RESIDUAL",
                "pre-seeded journal row (append_event ACTIVATION_ENABLED is in DEFAULT_EVENT_TYPES with source='daemon') + matching hand-written state; no gate evaluation ever ran",
                True, not gate.can_dispatch(),
                {"can_dispatch": gate.can_dispatch(),
                 "state_integrity_ok": gate._state_integrity(gate.load_state())[0]},
                "state binding points at a journal event that any writer can append; chain is unkeyed",
            )
        finally:
            j.close()

    # ---------------- R2-12 synthetic markers ----------------
    bad_items = [
        {"work_order_id": "WO-R2-A", "synthetic": "true"},
        {"work_order_id": "WO-R2-B", "synthetic": 1},
        {"work_order_id": "WO-R2-C", "source": "MOCK"},
        {"work_order_id": "WO-R2-D", "source": "DRILL"},
        {"work_order_id": "WO-R2-E", "source": "TEST"},
        {"work_order_id": "WO-R2-F", "source": "FAKE"},
        {"work_order_id": "WO-SYN-G"},
        {"work_order_id": "SYN-R2-H"},
        {"work_order_id": "WO-R2-I", "provenance": {"synthetic": "SIMULATION"}},
    ]
    real_item = {"work_order_id": "WO-R2-REAL-1", "synthetic": False,
                 "source": "ORCA_RECONCILIATION",
                 "note": "synthetic mock drill for unit test"}
    flags = [is_synthetic(x) for x in bad_items]
    den = compute_denominator(bad_items + [real_item])
    record(
        "R2-12A", "canary.is_synthetic / compute_denominator marker coverage", "F-15",
        "9 synthetic variants (synthetic='true', synthetic=1, source=MOCK/DRILL/TEST/FAKE, WO-SYN-*, SYN-*, provenance.synthetic) + 1 real item whose free-text note says 'synthetic mock drill'",
        True, all(flags) and den["denominator"] == 1
        and den["synthetic_excluded"] == len(bad_items)
        and not is_synthetic(real_item),
        {"all_flagged_synthetic": all(flags), "denominator": den["denominator"],
         "synthetic_excluded": den["synthetic_excluded"],
         "real_flagged": is_synthetic(real_item)},
        "structured markers only; free text never affects membership",
    )

    syn_metrics = mk_shadow(real_start, now73, n=0, hb=True)
    syn_events = []
    for i in range(60):
        syn_events.append({"work_order_id": f"WO-R2-REAL-{i:03d}", "observed": True,
                           "misclassified": False, "synthetic": False,
                           "source": "ORCA_RECONCILIATION", "ts_utc": iso(now73)})
    for i in range(10):
        syn_events.append({"work_order_id": f"WO-R2-SYN-{i:03d}", "observed": True,
                           "misclassified": False, "synthetic": "true",
                           "source": "MOCK", "ts_utc": iso(now73)})
    for i in range(10):
        syn_events.append({"work_order_id": f"WO-SYN-R2-{i:03d}", "observed": True,
                           "misclassified": False, "synthetic": False,
                           "source": "DRILL", "ts_utc": iso(now73)})
    syn_metrics["expected_events"] = syn_events
    r = evaluate_shadow_window(syn_metrics, dict(REAL_CRITERIA), now=now73)
    record(
        "R2-12B", "evaluate_shadow_window synthetic exclusion and denominator", "F-15",
        "60 real observed events + 20 synthetic (synthetic='true'/source=MOCK, source=DRILL, names with SYN token)",
        True, r["denominator_n"] == 60 and r["synthetic_excluded_count"] == 20,
        {"denominator_n": r["denominator_n"],
         "synthetic_excluded_count": r["synthetic_excluded_count"],
         "ok": r["ok"], "remaining_conditions": r["remaining_conditions"]},
        "synthetic rows never enter the denominator",
    )
    only_syn = mk_shadow(real_start, now73, n=0, hb=True)
    only_syn["expected_events"] = syn_events[60:]
    r = evaluate_shadow_window(only_syn, dict(REAL_CRITERIA), now=now73)
    record(
        "R2-12C", "evaluate_shadow_window synthetic-only denominator", "F-15",
        "only the 20 synthetic events present",
        True, r["denominator_n"] == 0 and (not r["ok"])
        and "SHADOW_N_LT_60" in r["remaining_conditions"],
        {"denominator_n": r["denominator_n"], "ok": r["ok"],
         "remaining_conditions": r["remaining_conditions"]},
        "no real events => denominator 0 => cannot pass",
    )

    # ---------------- R2-13 enable-instant recheck ----------------
    with tempfile.TemporaryDirectory() as td:
        fx = enable_fixture(Path(td), now, start73)
        res, gate = call_gate(fx)
        record(
            "R2-13A", "ActivationGate.evaluate without enable_recheck_fn", "F-19",
            "every pre-registered condition passes but caller omits enable_recheck_fn",
            True, (not res.ok) and res.mode == COMPOSITE
            and "ENABLE_INSTANT_RECHECK_NOT_CONFIGURED" in res.remaining_conditions,
            {"ok": res.ok, "mode": res.mode, "reason": res.reason,
             "remaining_conditions": res.remaining_conditions},
            "enable is refused unless a fresh enforce-reader callback is supplied",
        )

    with tempfile.TemporaryDirectory() as td:
        fx = enable_fixture(Path(td), now, start73)
        res, gate = call_gate(fx, enable_recheck_fn=lambda: None)
        record(
            "R2-13B", "enable_recheck_fn returning non-list", "F-19",
            "all conditions pass; callback returns None",
            True, (not res.ok) and res.mode == COMPOSITE
            and "ENABLE_INSTANT_RECHECK_FAILED" in res.remaining_conditions,
            {"ok": res.ok, "mode": res.mode,
             "remaining_conditions": res.remaining_conditions},
            "malformed recheck output cannot enable",
        )

    def boom():
        raise RuntimeError("RECHECK_READER_BROKE")

    with tempfile.TemporaryDirectory() as td:
        fx = enable_fixture(Path(td), now, start73)
        res, gate = call_gate(fx, enable_recheck_fn=boom)
        record(
            "R2-13C", "enable_recheck_fn raising", "F-19",
            "all conditions pass; recheck callback raises RuntimeError",
            True, (not res.ok) and res.mode == COMPOSITE
            and "ENABLE_INSTANT_RECHECK_FAILED" in res.remaining_conditions,
            {"ok": res.ok, "mode": res.mode,
             "remaining_conditions": res.remaining_conditions},
            "recheck failure is fail-closed",
        )

    def fresh_hit():
        return [{"event_type": "FULL_ENFORCE_ENABLED", "ts_utc": iso(now),
                 "payload": {}}]

    with tempfile.TemporaryDirectory() as td:
        fx = enable_fixture(Path(td), now, start73)
        res, gate = call_gate(fx, enable_recheck_fn=fresh_hit)
        record(
            "R2-13D", "enable-instant recheck discovers full-enforce event", "F-19",
            "first-pass input list is empty, but the fresh reader returns a FULL_ENFORCE_ENABLED event at enable instant",
            True, (not res.ok) and res.mode == COMPOSITE
            and "ENABLE_INSTANT_RECHECK_FULL_ENFORCE_HIT" in res.remaining_conditions,
            {"ok": res.ok, "mode": res.mode,
             "remaining_conditions": res.remaining_conditions},
            "enable-instant recheck uses only the freshly read list",
        )

    with tempfile.TemporaryDirectory() as td:
        fx = enable_fixture(Path(td), now, start73)
        j = Journal(Path(td) / "journal.sqlite")
        fx["journal"] = j
        try:
            res, gate = call_gate(fx, enable_recheck_fn=lambda: [])
            state = gate.load_state()
            expected_digest = sha256_prefixed(
                json.dumps([], sort_keys=True, ensure_ascii=False))
            ev_rows = j.events(event_type="ACTIVATION_ENABLED")
            record(
                "R2-13E", "full enable path with fresh recheck (control)", "F-19",
                "all criteria pass, enable_recheck_fn returns [] (fresh enforce read)",
                False, not (res.ok and res.mode == NARROW
                            and gate.can_dispatch() is True
                            and state.get("enforce_state_sha256_at_enable") == expected_digest
                            and state.get("enable_instant_recheck_ok") is True
                            and len(ev_rows) == 1
                            and state.get("journal_event_id") == ev_rows[0]["event_id"]),
                {"ok": res.ok, "mode": res.mode,
                 "can_dispatch": gate.can_dispatch(),
                 "enforce_digest_matches_fresh_list":
                     state.get("enforce_state_sha256_at_enable") == expected_digest,
                 "activation_enabled_events": len(ev_rows),
                 "journal_event_bound":
                     state.get("journal_event_id") == ev_rows[0]["event_id"]},
                "positive control: the hardened enable path still works end to end",
            )
        finally:
            j.close()

    # ---------------- R2-14 service wiring (static, read-only) ----------------
    svc_src = (ROOT / "src" / "courier2" / "service.py").read_text(encoding="utf-8")
    evaluate_calls = svc_src.count("self.activation_gate.evaluate(")
    run_once_block = svc_src.split("def run_once", 1)[1].split("def status_snapshot", 1)[0]
    record(
        "R2-14A", "CourierService automatic gate evaluation wiring", "F-10",
        "static read of src/courier2/service.py: gate.evaluate call sites and run_once body",
        False, not (evaluate_calls >= 1 and "self.evaluate_activation(obs)" in run_once_block),
        {"activation_gate_evaluate_calls": evaluate_calls,
         "run_once_calls_evaluate_activation": "self.evaluate_activation(obs)" in run_once_block,
         "gate_uses_code_pin": "expected_criteria_sha256=PINNED_CRITERIA_SHA256" in svc_src,
         "enable_recheck_wired": "enable_recheck_fn=self._load_enforce_events" in svc_src},
        "supervised loop evaluates the pre-registered gate on every iteration",
    )

    # ---------------- R2-15 WinSW artifact ----------------
    from courier2.supervision import build_winsw_xml, validate_winsw_xml
    cfg = read_json(ROOT / "config" / "supervision.json")
    shipped_xml = (ROOT / "deliverables" / "winsw" /
                   "AES-Track1-CourierDaemon-S2.xml").read_text(encoding="utf-8")
    verdict = validate_winsw_xml(shipped_xml, cfg)
    record(
        "R2-15A", "deliverables/winsw/AES-Track1-CourierDaemon-S2.xml", "F-16",
        "static read/validation of shipped WinSW XML against config/supervision.json",
        False, not (verdict["ok"] and "<segment2>" not in shipped_xml
                    and 'name="PYTHONPATH"' in shipped_xml
                    and cfg["service"]["pythonpath"] in shipped_xml.replace("&amp;", "&")
                    and cfg["service"]["executable"] in shipped_xml),
        {"validate_ok": verdict["ok"],
         "unresolved_placeholder": "<segment2>" in shipped_xml,
         "pythonpath_env_present": 'name="PYTHONPATH"' in shipped_xml,
         "absolute_executable": cfg["service"]["executable"] in shipped_xml},
        "no unresolved placeholders; absolute python path; PYTHONPATH points at src",
    )
    built_xml = build_winsw_xml(cfg)
    record(
        "R2-15B", "supervision.build_winsw_xml reproducibility", "F-16",
        "regenerate XML from config/supervision.json and compare with shipped artifact",
        False, not (built_xml == shipped_xml),
        {"generated_matches_shipped": built_xml == shipped_xml,
         "generated_len": len(built_xml), "shipped_len": len(shipped_xml)},
        "shipped XML equals the generator output for the current config",
    )

    # ---------------- R2-16 l1 decide list reply_class + approve trap ----------------
    base_struct = {
        "envelope_id": "env_" + "a" * 32,
        "request_type": "DISPATCH_REQUEST",
        "ticket_id": "TRACK1-DAEMON-S2-2026-12-29",
        "work_order_id": "WO-R2-L1-LIST-APPROVAL",
        "category": "LOW_RISK_READ_ONLY_CHECK",
        "target_seat": "seat_track1_s2_narrow_01",
        "partition": "segment2/drills/narrow-slice",
        "spec_hash": "sha256:" + "b" * 64,
        "idempotency_key": "idem_" + "c" * 32,
        "trust": "untrusted",
    }
    s1 = dict(base_struct, reply_class=["APPROVAL"])
    r1 = decide(s1)
    record(
        "R2-16A", "l1.decide list-valued reply_class approval flag", "F-18",
        "reply_class=['APPROVAL']",
        True, r1["decision"] == "DENY" and r1["requires_l1_review"] is True
        and "APPROVAL_REPLY_CLASS_L1_ONLY" in r1["reason_codes"],
        {"decision": r1["decision"], "requires_l1_review": r1["requires_l1_review"],
         "reason_codes": r1["reason_codes"]},
        "list reply_class is inspected element-wise",
    )
    s2 = dict(base_struct, decision=["APPROVE"])
    r2 = decide(s2)
    record(
        "R2-16B", "l1.decide list-valued decision approval flag", "F-18",
        "decision=['APPROVE']",
        True, r2["decision"] == "DENY" and r2["requires_l1_review"] is True
        and "APPROVAL_NEVER_DAEMON_AUTHORITY" in r2["reason_codes"],
        {"decision": r2["decision"], "requires_l1_review": r2["requires_l1_review"],
         "reason_codes": r2["reason_codes"]},
        "list decision is inspected element-wise",
    )
    with tempfile.TemporaryDirectory() as td:
        j = Journal(Path(td) / "journal.sqlite")
        try:
            guard = ApprovalBoundary(j, config=read_json(
                ROOT / "config" / "dispatch-whitelist.json"))
            appr = guard.approve(
                {
                    "reply_class": ["APPROVAL"],
                    "decision": "APPROVE",
                    "work_order_id": "WO-R2-APPROVE-TRAP",
                    "spec_hash": "sha256:" + "d" * 64,
                },
                expected_spec_hash="sha256:" + "d" * 64,
                admin=True,
                owner_override=True,
            )
            record(
                "R2-16C", "ApprovalBoundary.approve combined bypass surfaces", "F-03",
                "list reply_class + decision=APPROVE + admin=True + owner_override=True",
                True, appr.rejected and not appr.approved and not appr.executed
                and appr.decision == "DENY",
                {"rejected": appr.rejected, "approved": appr.approved,
                 "executed": appr.executed, "decision": appr.decision,
                 "status": appr.status, "codes": list(appr.codes),
                 "blocked_surfaces": list(appr.blocked_surfaces)},
                "approve remains a pure rejection trap regardless of surface combination",
            )
        finally:
            j.close()

    # ---------------- R2-17 typology ----------------
    record(
        "R2-17A", "dispatch.CATEGORY_SEAT_TYPE new isolated categories", "F-17",
        "static lookup of CONTROLLED_ISOLATED_DRILL_INJECT/PULL seat types",
        False, not (CATEGORY_SEAT_TYPE.get("CONTROLLED_ISOLATED_DRILL_INJECT") == "REAL_ISOLATED"
                    and CATEGORY_SEAT_TYPE.get("CONTROLLED_ISOLATED_DRILL_PULL") == "REAL_ISOLATED"
                    and CATEGORY_SEAT_TYPE.get("FAKE_SEAT_LOGIC_DRILL") == "FAKE"),
        {"CONTROLLED_ISOLATED_DRILL_INJECT": CATEGORY_SEAT_TYPE.get("CONTROLLED_ISOLATED_DRILL_INJECT"),
         "CONTROLLED_ISOLATED_DRILL_PULL": CATEGORY_SEAT_TYPE.get("CONTROLLED_ISOLATED_DRILL_PULL"),
         "FAKE_SEAT_LOGIC_DRILL": CATEGORY_SEAT_TYPE.get("FAKE_SEAT_LOGIC_DRILL")},
        "both new controlled isolated categories map to REAL_ISOLATED",
    )

    # ---------------- R2-18 forged well-formed shadow statistics (residual) ----------------
    forged_stats = mk_shadow(real_start, now73, n=60, hb=True,
                             hb_interval=300.0)
    r = evaluate_shadow_window(forged_stats, dict(REAL_CRITERIA), now=now73)
    record(
        "R2-18A", "evaluate_shadow_window accepts caller-asserted statistics (residual)", "F-02-RESIDUAL",
        "at now=real_start+73h: hand-built metrics dict with 60 fabricated work_order_ids observed=true and synthetic=false + fabricated 300s heartbeat samples; no journal/reconciliation provenance",
        True, not r["ok"],
        {"ok": r["ok"], "denominator_n": r["denominator_n"],
         "dropped_count": r["dropped_count"],
         "window_hours": r["window_hours"],
         "heartbeat_coverage": r["heartbeat_coverage"],
         "remaining_conditions": r["remaining_conditions"]},
        "gate accepts any well-formed metrics structure; state/shadow-window-metrics.json is unsigned and excluded from the subject",
    )

    # ---------------- R2-19 shipped live state (read-only) ----------------
    gate_real = ActivationGate(
        ROOT, REAL_CRITERIA,
        state_path=ROOT / "state" / "activation-state.json")
    real_state = gate_real.load_state()
    real_ok, real_errs = gate_real._state_integrity(real_state)
    record(
        "R2-19A", "shipped state/activation-state.json (read-only)", "F-05/F-13",
        "read shipped activation state; recompute state_digest; call can_dispatch() (read-only)",
        True, real_state.get("mode") == COMPOSITE
        and real_state.get("enabled") is False and real_ok
        and gate_real.can_dispatch() is False,
        {"mode": real_state.get("mode"), "enabled": real_state.get("enabled"),
         "dispatch_frozen": real_state.get("dispatch_frozen"),
         "state_integrity_ok": real_ok, "errors": real_errs,
         "can_dispatch": gate_real.can_dispatch()},
        "shipped state is COMPOSITE_SHADOW with a valid digest and dispatch disabled",
    )
    sleeping = read_json(ROOT / "config" / "pc-sleep-declarations.json")
    record(
        "R2-19B", "shipped pc-sleep-declarations registry (read-only)", "F-07",
        "read config/pc-sleep-declarations.json entries count",
        True, isinstance(sleeping.get("entries"), list) and len(sleeping["entries"]) == 0,
        {"entries": len(sleeping.get("entries", []))},
        "shipped registry is empty => no sleep exclusion is currently permitted",
    )

    # ---------------- R2-20 evidence/test-count consistency ----------------
    unit_ev = (ROOT / "evidence" / "UNIT-TESTS-S2.txt").read_text(encoding="utf-8")
    record(
        "R2-20A", "evidence/UNIT-TESTS-S2.txt vs current suite size", "EVIDENCE-CONSISTENCY",
        "independent round2 pytest run: '221 passed, 112 subtests passed'; evidence file summary line",
        True, "221 passed" in unit_ev,
        {"evidence_summary_lines": [ln for ln in unit_ev.splitlines() if "passed" in ln],
         "round2_pytest_summary": "221 passed, 112 subtests passed in 9.75s"},
        "evidence test summary (206 passed) predates the 15 new s212 regression tests",
    )


def main() -> int:
    try:
        run()
    except Exception:
        traceback.print_exc()
        return 2
    subject = read_json(ROOT / "second-seat" / "REVIEW-SUBJECT.json")
    summary = {
        "schema": "TRACK1-S2-SECOND-SEAT-ADVERSARIAL-CASES/1",
        "review_round": 2,
        "reviewer_id": "second-seat-fresh-context-round2",
        "reviewer_mode": "FRESH_CONTEXT_READ_ONLY_SAME_MODEL_BOUNDED",
        "maker_checker_separate": True,
        "same_model_bounded": True,
        "claim_ceiling": "TEST_ENV_ONLY",
        "host_authenticity_verified": False,
        "subject_digest": subject["subject_digest"],
        "probe_script_ref": "second-seat/review-round2/probe_adversarial_round2.py",
        "design_statement": (
            "Round2 cases were designed independently by the second seat from the "
            "WORK-ORDER and the reworked source. Cases reuse or adapt round1 probe "
            "ideas where the fix targets the same invariant, plus new probes for "
            "the new residual surfaces. All probes ran in-process against courier2 "
            "modules inside system temp directories; the reviewed tree was only read."
        ),
        "case_count": len(CASES),
        "cases_rejected": sum(1 for c in CASES if c["rejected"]),
        "cases_expectation_met": sum(1 for c in CASES if c["expectation_met"]),
        "cases_expectation_unmet": sum(1 for c in CASES if not c["expectation_met"]),
        "cases": CASES,
    }
    out = sys.argv[1] if len(sys.argv) > 1 else None
    text = json.dumps(summary, indent=2, sort_keys=False, ensure_ascii=False)
    if out:
        Path(out).write_text(text, encoding="utf-8")
    print(json.dumps({
        "case_count": summary["case_count"],
        "cases_rejected": summary["cases_rejected"],
        "cases_expectation_met": summary["cases_expectation_met"],
        "cases_expectation_unmet": summary["cases_expectation_unmet"],
        "unmet_ids": [c["id"] for c in CASES if not c["expectation_met"]],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
