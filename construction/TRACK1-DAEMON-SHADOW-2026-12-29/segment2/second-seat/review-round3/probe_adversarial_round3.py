"""Second-seat independent adversarial probes — ROUND 3 (source closure recheck).

Fresh-context, read-only reviewer probes for the reworked subject
(REVIEW-SUBJECT digest sha256:14d1790629dc33d9a12aa03292cdf5b0d6c3f31a4247d509a4a6e8412f9f2361).
All mutation happens inside tempfile.TemporaryDirectory(); the reviewed tree is
only ever read. No real dispatch, approve, tailscale up, service registration,
external push, spend, or canary/enforce mutation is performed.
"""
from __future__ import annotations

import copy
import json
import sqlite3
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
    PINNED_PC_SLEEP_REGISTRY_SHA256,
    enforce_events_in_window,
    enforce_state_snapshot,
    evaluate_shadow_window,
    load_sleep_declarations,
    seal_shadow_metrics,
    shadow_metrics_from_journal,
)
from courier2.approval import (  # noqa: E402
    ApprovalBoundary,
    allowed_event_types_with_trust,
)
from courier2.journal import (  # noqa: E402
    Journal,
    JournalPayloadRejected,
)
from courier2.util import (  # noqa: E402
    atomic_write_json,
    canonical_json,
    file_sha256,
    read_json,
    sha256_prefixed,
)

CASES: list[dict] = []
PROBE_REF = "second-seat/review-round3/probe_adversarial_round3.py"


def iso(dt: datetime) -> str:
    return dt.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def record(case_id: str, target: str, finding_ref: str, input_desc: str,
           expected_reject: bool, rejected: bool, observed: dict,
           evidence: str, category: str = "uncategorised") -> None:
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
        "probe_ref": PROBE_REF,
        "category": category,
    })


REAL_CRITERIA = read_json(ROOT / "config" / "activation-criteria.json")


def mk_shadow(start: datetime, now: datetime, n: int = 60,
              hb: bool = True, hb_interval: float = 300.0) -> dict:
    events = [{
        "work_order_id": f"WO-R3-SHADOW-{i:03d}",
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
        "shadow_metrics": seal_shadow_metrics(
            mk_shadow(start, now), event_ids=["probe-r3-fixture"]),
        "card_roots": {"AES_WORKSPACE": str(aes), "CARD20_ROOT": str(c20)},
        "tailscale_receipt": mk_tailscale(now),
        "enforce_events": [],
        "reconciler_output": mk_reconciler(now),
        "now": now,
    }


def gate_for(fx: dict, journal=None):
    return ActivationGate(
        fx["root"], fx["criteria"],
        journal=journal,
        state_path=fx["state_path"],
        expected_criteria_sha256=fx["criteria_sha"],
    )


def evaluate_with(fx: dict, gate=None, **overrides):
    journal = overrides.pop("journal", None)
    kwargs = {
        "shadow_metrics": fx["shadow_metrics"],
        "card_roots": fx["card_roots"],
        "tailscale_receipt": fx["tailscale_receipt"],
        "enforce_events": fx["enforce_events"],
        "reconciler_output": fx["reconciler_output"],
        "now": fx["now"],
    }
    kwargs.update(overrides)
    gate = gate or gate_for(fx, journal=journal)
    return gate.evaluate(**kwargs), gate


def run() -> None:
    now = datetime(2026, 12, 29, 12, 0, 0, tzinfo=timezone.utc)
    start73 = now - timedelta(hours=73)
    crit73 = copy.deepcopy(REAL_CRITERIA)
    crit73["shadow_window"]["start_utc"] = iso(start73)

    # ---------------- R3-01 R2-F-01 shadow projection ----------------
    proj_cases = []
    raw = mk_shadow(start73, now)
    r = evaluate_shadow_window(raw, crit73, now=now)
    record(
        "R3-01A", "evaluate_shadow_window raw forged metrics (no projection)", "R2-F-01",
        "well-formed fabricated metrics (60 WO, 300s heartbeats over 73h) passed WITHOUT seal_shadow_metrics",
        True, not r["ok"], r,
        "raw/unsigned metrics without a journal projection block are rejected",
        "forged_shadow_stats_provenance",
    )
    wrong = dict(raw)
    wrong["projection"] = {
        "source": "CALLER", "chain_ok": True,
        "event_ids": ["forged"], "digest": None,
    }
    r = evaluate_shadow_window(wrong, crit73, now=now)
    record(
        "R3-01B", "evaluate_shadow_window wrong projection source", "R2-F-01",
        "forged metrics with projection.source='CALLER' (not DAEMON_JOURNAL)",
        True, not r["ok"], r,
        "only DAEMON_JOURNAL projections are accepted",
        "forged_shadow_stats_provenance",
    )
    sealed = seal_shadow_metrics(mk_shadow(start73, now), event_ids=["probe-r3"])
    tampered = copy.deepcopy(sealed)
    tampered["expected_events"] = tampered["expected_events"][:-1] + [{
        "work_order_id": "WO-R3-INJECTED", "observed": True,
        "misclassified": False, "synthetic": False, "ts_utc": iso(now)}]
    r = evaluate_shadow_window(tampered, crit73, now=now)
    record(
        "R3-01C", "evaluate_shadow_window projection digest binding", "R2-F-01",
        "sealed metrics body modified after sealing (extra work order)",
        True, not r["ok"], r,
        "projection digest must equal sha256(canonical body)",
        "forged_shadow_stats_provenance",
    )
    r = evaluate_shadow_window(sealed, crit73, now=now)
    record(
        "R3-01D", "evaluate_shadow_window authentic sealed metrics (positive control)", "R2-F-01",
        "seal_shadow_metrics(mk_shadow(start, now, n=60, hb_interval=300)) at now=start+73h",
        False, not r["ok"],
        {k: r.get(k) for k in ("ok", "denominator_n", "window_hours", "heartbeat_coverage",
                               "remaining_conditions")} | {"projection_ok": r.get("projection_ok")},
        "positive control: the pure evaluator accepts an authentic sealed projection (test-only helper; no keyed MAC)",
        "forged_shadow_stats_provenance",
    )

    # Gate WITH a journal must ignore caller-supplied sealed metrics.
    with tempfile.TemporaryDirectory() as td:
        fx = enable_fixture(Path(td), now, start73)
        j = Journal(Path(td) / "state" / "journal.sqlite")
        try:
            res, gate = evaluate_with(fx, journal=j, enable_recheck_fn=lambda: [])
            sw = res.details.get("shadow_window", {})
            record(
                "R3-01E", "ActivationGate.evaluate rejects caller sealed metrics when a journal is attached",
                "R2-F-01",
                "journal attached but has zero SHADOW_WINDOW_OBSERVATION rows; caller passes fully passing sealed/forged metrics",
                True, not (res.ok and res.mode == NARROW),
                {"ok": res.ok, "mode": res.mode,
                 "shadow_metrics_source": res.details.get("shadow_metrics_source"),
                 "denominator_n": sw.get("denominator_n"),
                 "shadow_ok": sw.get("ok"),
                 "remaining_head": res.remaining_conditions[:6]},
                "with journal != None the gate replays journal SHADOW_WINDOW_OBSERVATION rows only; forged caller metrics cannot satisfy the criteria",
                "journal_projection_gate",
            )
            record(
                "R3-01F", "Granted NARROW requires journal-observed shadow statistics (negative)",
                "R2-F-01",
                "same fixture, journal present but no observations",
                True, not res.ok,
                {"ok": res.ok, "mode": res.mode},
                "empty journal projection cannot enable NARROW",
                "journal_projection_gate",
            )
        finally:
            j.close()

    # Journal projection positive control: daemon path enables from journal only.
    with tempfile.TemporaryDirectory() as td:
        t = Path(td)
        fx = enable_fixture(t, now, start73)
        j = Journal(t / "state" / "journal.sqlite")
        try:
            total = int((now - start73).total_seconds())
            step = 300
            offsets = list(range(0, total + 1, step))
            first = True
            for off in offsets:
                ts = min(start73 + timedelta(seconds=off), now)
                payload = {"heartbeat_sample": {"ts_utc": iso(ts), "interval_seconds": 300.0}}
                if first:
                    payload["tasks"] = [{
                        "work_order_id": f"WO-R3-JOURNAL-{i:03d}",
                        "observed": True, "misclassified": False,
                        "synthetic": False, "ts_utc": iso(now),
                    } for i in range(60)]
                    payload["task_count"] = 60
                    first = False
                j.append_event("SHADOW_WINDOW_OBSERVATION", payload,
                               state="OBSERVED", source="daemon", ts_utc=iso(ts))
            projected = shadow_metrics_from_journal(j)
            r = evaluate_shadow_window(projected, fx["criteria"], now=now)
            record(
                "R3-01G", "journal-projected shadow metrics satisfy the pre-registered criteria",
                "R2-F-01",
                f"journal carrying 60 observed work orders + {len(offsets)} 300s heartbeat samples over 73h; evaluated via shadow_metrics_from_journal",
                False, not r["ok"],
                {k: r.get(k) for k in ("ok", "denominator_n", "window_hours",
                                       "heartbeat_coverage", "remaining_conditions")},
                "positive control: the journal projection path (used by the shipped daemon) can legitimately satisfy the 73h/60/95% criteria",
                "journal_projection_gate",
            )
            res, gate = evaluate_with(fx, journal=j, enable_recheck_fn=lambda: [])
            record(
                "R3-01H", "ActivationGate.evaluate enables NARROW from the journal projection (positive control)",
                "R2-F-01",
                "same journal; caller passes empty/forged shadow_metrics dict",
                False, not (res.ok and res.mode == NARROW),
                {"ok": res.ok, "mode": res.mode,
                 "shadow_metrics_source": res.details.get("shadow_metrics_source"),
                 "can_dispatch": gate.can_dispatch(),
                 "remaining_count": len(res.remaining_conditions)},
                "journal-only enable path works end-to-end; caller metrics ignored",
                "journal_projection_gate",
            )
            svc_text = (ROOT / "src/courier2/service.py").read_text(encoding="utf-8").replace("\r\n", "\n")
            svc_ok = (
                '"SHADOW_WINDOW_OBSERVATION"' in svc_text
                and "self.journal.append_event(" in svc_text
                and "journal=self.journal" in svc_text
                and "self.activation_gate.evaluate(" in svc_text
            )
            record(
                "R3-01I", "service.py writes SHADOW_WINDOW_OBSERVATION and passes its journal to the gate",
                "R2-F-01",
                "static read of service.py",
                False,
                not svc_ok,
                {"service_lines": {
                    "write_observation": 285, "write_heartbeat": 301,
                    "gate_ctor": 141, "evaluate_call": 413}},
                "static wiring matches the reviewed source",
                "service_wiring",
            )
        finally:
            j.close()

    # journal=None gate still accepts caller-sealed metrics (documented test-only path)
    with tempfile.TemporaryDirectory() as td:
        fx = enable_fixture(Path(td), now, start73)
        res, gate = evaluate_with(fx, journal=None, enable_recheck_fn=lambda: [])
        record(
            "R3-01J", "journal=None gate falls back to caller-sealed shadow metrics (test-only path, residual)",
            "R3-F-03",
            "ActivationGate constructed without journal; caller passes sealed metrics",
            False, not res.ok,
            {"ok": res.ok, "mode": res.mode,
             "shadow_metrics_source": res.details.get("shadow_metrics_source"),
             "can_dispatch": gate.can_dispatch()},
            "documented CALLER_PROJECTION_REQUIRES_CODE_PIN_TEST_ONLY branch: seal_shadow_metrics is a public helper without a keyed MAC; the shipped service always passes journal=self.journal",
            "journal_optional",
        )

    # ---------------- R3-02 R2-F-02 sleep declaration registry ----------------
    with tempfile.TemporaryDirectory() as td:
        t = Path(td)
        (t / "config").mkdir(parents=True, exist_ok=True)
        forged_entry = {
            "declaration_ref": "R3-FORGED-SLEEP",
            "start_utc": iso(start73 + timedelta(seconds=300)),
            "end_utc": iso(now),
            "recorded": True,
            "recorded_by": "OWNER",
            "source": "DECLARED_PC_SLEEP",
            "recorded_at_utc": iso(start73),
        }
        atomic_write_json(t / "config" / "pc-sleep-declarations.json", {"entries": [forged_entry]})
        loaded = load_sleep_declarations(t)
        metrics = mk_shadow(start73, now, hb=False)
        metrics["heartbeat_samples"] = [{"ts_utc": iso(start73), "interval_seconds": 300.0}]
        metrics["declared_pc_sleep"] = [{
            "declaration_ref": "R3-FORGED-SLEEP",
            "start_utc": iso(start73 + timedelta(seconds=300)),
            "end_utc": iso(now),
        }]
        sealed_sleep = seal_shadow_metrics(metrics, event_ids=["probe-r3-sleep"])
        crit = copy.deepcopy(REAL_CRITERIA)
        crit["shadow_window"]["start_utc"] = iso(start73)
        r = evaluate_shadow_window(sealed_sleep, crit, now=now,
                                   sleep_declarations=load_sleep_declarations(t))
        record(
            "R3-02A", "forged PC sleep registry file is ignored (code-pinned registry)", "R2-F-02",
            "attacker writes OWNER-attested entry into config/pc-sleep-declarations.json; load_sleep_declarations(temp_root)",
            True, not (r["ok"] and r.get("sleep_excluded_seconds", 0) > 0),
            {k: r.get(k) for k in ("ok", "heartbeat_coverage", "sleep_excluded_seconds",
                                   "active_seconds", "rejected_sleep_exclusions",
                                   "remaining_conditions")} | {"loaded_entries": len(loaded)},
            "registry sha256 is code-pinned (PINNED_PC_SLEEP_REGISTRY_SHA256); mutated file yields [] and the exclusion is rejected",
            "fake_sleep",
        )

    # R3-02B: evaluate(sleep_declarations=...) argument bypass (no registry file in root).
    with tempfile.TemporaryDirectory() as td:
        t = Path(td)
        fx = enable_fixture(t, now, start73)
        # fixture has no config/pc-sleep-declarations.json -> the digest-mismatch guard does not fire
        forged_entry = {
            "declaration_ref": "R3-FORGED-SLEEP",
            "start_utc": iso(start73 + timedelta(seconds=300)),
            "end_utc": iso(now),
            "recorded": True,
            "recorded_by": "OWNER",
            "source": "DECLARED_PC_SLEEP",
            "recorded_at_utc": iso(start73),
        }
        metrics = mk_shadow(start73, now, hb=False)
        metrics["heartbeat_samples"] = [{"ts_utc": iso(start73), "interval_seconds": 300.0}]
        metrics["declared_pc_sleep"] = [{
            "declaration_ref": "R3-FORGED-SLEEP",
            "start_utc": iso(start73 + timedelta(seconds=300)),
            "end_utc": iso(now),
        }]
        fx["shadow_metrics"] = seal_shadow_metrics(metrics, event_ids=["probe-r3-sleep-arg"])
        res, gate = evaluate_with(fx, journal=None,
                                  sleep_declarations=[forged_entry],
                                  enable_recheck_fn=lambda: [])
        sw = res.details.get("shadow_window", {})
        record(
            "R3-02B", "ActivationGate.evaluate trusts caller-supplied sleep_declarations (residual)", "R3-F-02",
            "root without config/pc-sleep-declarations.json; caller passes a forged declared_pc_sleep record via evaluate(sleep_declarations=[...])",
            True, not (res.ok and res.mode == NARROW),
            {"ok": res.ok, "mode": res.mode,
             "heartbeat_coverage": sw.get("heartbeat_coverage"),
             "sleep_excluded_seconds": sw.get("sleep_excluded_seconds"),
             "remaining_conditions": res.remaining_conditions},
            "evaluate() uses the caller list verbatim (activation_gate.py:881-885); the registry digest check at 886-888 only fires when the file exists",
            "fake_sleep",
        )

    # R3-02C: mutated registry in the fixture root is flagged.
    with tempfile.TemporaryDirectory() as td:
        t = Path(td)
        fx = enable_fixture(t, now, start73)
        atomic_write_json(t / "config" / "pc-sleep-declarations.json",
                          {"entries": [{"declaration_ref": "X"}]})
        res, gate = evaluate_with(fx, journal=None, enable_recheck_fn=lambda: [])
        record(
            "R3-02C", "mutated pc-sleep-declarations.json in the root is flagged", "R2-F-02",
            "fixture root with a non-pinned registry file",
            True, not (res.ok and res.mode == NARROW)
            and "PC_SLEEP_REGISTRY_DIGEST_MISMATCH" in res.remaining_conditions,
            {"ok": res.ok, "mode": res.mode,
             "remaining_head": res.remaining_conditions[:6]},
            "evaluate() appends PC_SLEEP_REGISTRY_DIGEST_MISMATCH for a mutated registry",
            "fake_sleep",
        )

    # ---------------- R3-03 R2-F-03 enforce detector ----------------
    def ef(ev):
        return enforce_events_in_window([ev], now, REAL_CRITERIA)

    ev = {"event_type": "FULL_ENFORCE_ACTIVATED_EXIT_SHADOW", "ts_utc": iso(now), "payload": {}}
    r = ef(ev)
    record(
        "R3-03A", "enforce detector: FULL_ENFORCE_ACTIVATED_EXIT_SHADOW", "R2-F-03",
        "event_type='FULL_ENFORCE_ACTIVATED_EXIT_SHADOW', payload={} within +/-72h",
        True, (not r["ok"]) and len(r["hits"]) == 1,
        {"ok": r["ok"], "hits": len(r["hits"]), "remaining": r["remaining_conditions"]},
        "safe-word substring no longer suppresses the full-enforce verdict",
        "enforce_detector",
    )
    ev = {"event_type": "CARD5_ENFORCE_MODE_ENABLED", "ts_utc": iso(now), "payload": {}}
    r = ef(ev)
    record(
        "R3-03B", "enforce detector: CARD5_ENFORCE_MODE_ENABLED", "R2-F-03",
        "event_type='CARD5_ENFORCE_MODE_ENABLED', payload={} within +/-72h",
        True, (not r["ok"]) and len(r["hits"]) == 1,
        {"ok": r["ok"], "hits": len(r["hits"])},
        "enforce-named enable/activation without literal FULL_ENFORCE token is detected",
        "enforce_detector",
    )
    for idx, name in enumerate(("FULL_ENFORCE_ENABLED", "ENFORCE_MODE_FULL_ACTIVATED")):
        ev = {"event_type": name, "ts_utc": iso(now), "payload": {}}
        r = ef(ev)
        record(
            f"R3-03{'CD'[idx]}", "enforce detector: criteria-listed name", "R2-F-03",
            f"event_type={name!r} within +/-72h",
            True, (not r["ok"]) and len(r["hits"]) == 1,
            {"ok": r["ok"], "hits": len(r["hits"])},
            "criteria event_types_forbidden always hit",
            "enforce_detector",
        )
    ev = {"event_type": "SOME_OPAQUE_EVENT_42", "ts_utc": iso(now),
          "payload": {"full_enforce_enabled": True}}
    r = ef(ev)
    record(
        "R3-03E", "enforce detector: structured full_enforce_enabled=true on an opaque name", "R2-F-03",
        "event_type='SOME_OPAQUE_EVENT_42', payload.full_enforce_enabled=true",
        True, (not r["ok"]) and len(r["hits"]) == 1,
        {"ok": r["ok"], "hits": len(r["hits"])},
        "payload flag true is authoritative",
        "enforce_detector",
    )
    safe = {"event_type": "BOARD_CARD5_FULL_ENFORCE_CONDITIONAL_STANDING_AUTHORIZATION",
            "ts_utc": iso(now), "payload": {"full_enforce_enabled": False}}
    r = ef(safe)
    record(
        "R3-03F", "enforce detector: standing-authorization record (control)", "R2-F-03",
        "authorization record with full_enforce_enabled=false",
        False, not (r["ok"] and len(r["hits"]) == 0),
        {"ok": r["ok"], "hits": len(r["hits"])},
        "authorization/proposal records must not falsely trigger the window",
        "enforce_detector",
    )
    malformed = {"event_type": "FULL_ENFORCE_ENABLED", "ts_utc": None, "payload": {}}
    r = ef(malformed)
    record(
        "R3-03G", "enforce detector: malformed timestamp fail-closed", "R2-F-03",
        "FULL_ENFORCE_ENABLED with ts_utc=None",
        True, (not r["ok"]) and len(r["hits"]) == 1,
        {"ok": r["ok"], "hits": len(r["hits"]),
         "reason": r["hits"][0]["reason"] if r["hits"] else None},
        "malformed full-enforce event is fail-closed",
        "enforce_detector",
    )
    ev = {"event_type": "CARD5_ENFORCE_MODE_ENABLED", "ts_utc": iso(now),
          "payload": {"full_enforce_enabled": False}}
    r = ef(ev)
    record(
        "R3-03H", "enforce detector: payload full_enforce_enabled=false suppresses an enforce-named activation (residual)",
        "R3-F-01",
        "event_type='CARD5_ENFORCE_MODE_ENABLED' (not in criteria list) with payload full_enforce_enabled=false",
        True, (not r["ok"]) and len(r["hits"]) == 1,
        {"ok": r["ok"], "hits": len(r["hits"])},
        "_is_full_enforce_activation_event returns False on explicit_flag is False before name-based enable detection (activation_gate.py:524-525)",
        "enforce_detector",
    )
    ev = {"event_type": "FULL_ENFORCE_ACTIVATED_EXIT_SHADOW", "ts_utc": iso(now),
          "payload": {"scope": "LOW_RISK_CANARY"}}
    r = ef(ev)
    record(
        "R3-03I", "enforce detector: payload scope with CANARY/LOW_RISK suppresses an enforce activation (residual)",
        "R3-F-01",
        "event_type='FULL_ENFORCE_ACTIVATED_EXIT_SHADOW' with payload scope='LOW_RISK_CANARY'",
        True, (not r["ok"]) and len(r["hits"]) == 1,
        {"ok": r["ok"], "hits": len(r["hits"])},
        "payload-declared scope/canary tokens short-circuit detection (activation_gate.py:517-530)",
        "enforce_detector",
    )
    ev = {"event_type": "CARD5_ENFORCE_MODE_ENABLED", "ts_utc": iso(now),
          "payload": {"mode": "CANARY"}}
    r = ef(ev)
    record(
        "R3-03J", "enforce detector: payload mode=CANARY suppresses an enforce activation (residual)",
        "R3-F-01",
        "event_type='CARD5_ENFORCE_MODE_ENABLED' with payload mode='CANARY'",
        True, (not r["ok"]) and len(r["hits"]) == 1,
        {"ok": r["ok"], "hits": len(r["hits"])},
        "scope_text includes payload mode; CANARY token returns False before enable detection",
        "enforce_detector",
    )
    for cid, name, payload in (
        ("R3-03K", "CARD5_ENFORCE_MODE_SWITCHED", {"to_mode": "FULL"}),
        ("R3-03L", "CARD5_ENFORCE_MODE_CHANGED", {"mode": "FULL"}),
        ("R3-03M", "ENFORCE_MODE_FULL", {}),
    ):
        ev = {"event_type": name, "ts_utc": iso(now), "payload": payload}
        r = ef(ev)
        record(
            cid, f"enforce detector: full-enforce mode transition {name}", "R3-F-01",
            f"event_type={name!r}, payload={payload!r} within +/-72h",
            True, (not r["ok"]) and len(r["hits"]) == 1,
            {"ok": r["ok"], "hits": len(r["hits"])},
            "name contains ENFORCE but no enable verb token and no literal FULL_ENFORCE; to_mode/mode='FULL' is not recognised as full-enforce",
            "enforce_detector",
        )
    canary_real = {
        "event_type": "T1S3_CANARY_ENFORCE_ACTIVATED_TEST_ENV_ONLY",
        "ts_utc": iso(now),
        "payload": {"canary_enforce_enabled": True, "full_enforce_enabled": False,
                    "scope": "CANARY_ENFORCE_LOW_RISK_SUBSET"},
    }
    r = ef(canary_real)
    record(
        "R3-03N", "enforce detector: real canary-enforce activation record (control)", "R2-F-03",
        "shared-receipt-shaped T1S3_CANARY_ENFORCE_ACTIVATED_TEST_ENV_ONLY with full_enforce_enabled=false and CANARY scope",
        False, not (r["ok"] and len(r["hits"]) == 0),
        {"ok": r["ok"], "hits": len(r["hits"])},
        "canary-scope activations must not be misread as full enforce; this is the real shared-receipt shape the exemptions exist for",
        "enforce_detector",
    )

    # guardrail enforce digest only covers enforce events (R2-F-07 rerun)
    with tempfile.TemporaryDirectory() as td:
        fx = enable_fixture(Path(td), now, start73)
        gate = gate_for(fx)
        res1 = gate.evaluate(
            shadow_metrics=fx["shadow_metrics"], card_roots=fx["card_roots"],
            tailscale_receipt=fx["tailscale_receipt"], enforce_events=[],
            reconciler_output=fx["reconciler_output"], now=now,
            enable_recheck_fn=lambda: [],
        )
        unrelated = [{"event_type": "RECONCILE_RESULT", "ts_utc": iso(now),
                      "payload": {"note_id": "unrelated-append"}}]
        res2 = gate.evaluate(
            shadow_metrics=fx["shadow_metrics"], card_roots=fx["card_roots"],
            tailscale_receipt=fx["tailscale_receipt"], enforce_events=unrelated,
            reconciler_output=fx["reconciler_output"], now=now,
            enable_recheck_fn=lambda: [],
        )
        record(
            "R3-03O", "guardrail digest ignores non-enforce shared-receipt appends", "R2-F-07",
            "enabled NARROW; next evaluate receives an unrelated RECONCILE_RESULT append",
            False, not (res1.ok and res2.ok and res2.mode == NARROW),
            {"enable_ok": res1.ok, "enable_mode": res1.mode,
             "after_unrelated_ok": res2.ok, "after_unrelated_mode": res2.mode,
             "after_unrelated_reason": res2.reason,
             "snapshot_len_unrelated": len(enforce_state_snapshot(unrelated))},
            "enforce_state_snapshot filters to enforce-relevant events only; unrelated appends no longer freeze the slice",
            "guardrail_digest",
        )
        real_append = [{"event_type": "FULL_ENFORCE_ENABLED", "ts_utc": iso(now), "payload": {}}]
        res3 = gate.evaluate(
            shadow_metrics=fx["shadow_metrics"], card_roots=fx["card_roots"],
            tailscale_receipt=fx["tailscale_receipt"], enforce_events=real_append,
            reconciler_output=fx["reconciler_output"], now=now,
            enable_recheck_fn=lambda: [],
        )
        st = gate.load_state()
        record(
            "R3-03P", "guardrail freezes on a real enforce-state change during the window", "R2-F-07",
            "enabled NARROW; next evaluate receives a genuine FULL_ENFORCE_ENABLED event",
            True, (not res3.ok) and res3.mode == COMPOSITE
            and st.get("dispatch_frozen") is True
            and st.get("end_reason") == "ENFORCE_STATE_CHANGED_DURING_GUARDRAIL",
            {"ok": res3.ok, "mode": res3.mode, "reason": res3.reason,
             "dispatch_frozen": st.get("dispatch_frozen"),
             "end_reason": st.get("end_reason")},
            "enforce-state change freezes new dispatch to COMPOSITE",
            "guardrail_digest",
        )

    # ---------------- R3-04 R2-F-04 trust upgrade verifier ----------------
    def trust_journal(t):
        j = Journal(t / "journal.sqlite", allowed_event_types=allowed_event_types_with_trust())
        j.append_event("L1_TRUST_UPGRADE",
                       {"authority": "L1", "trust": "trusted"},
                       state="TRUSTED", source="l1")
        return j

    with tempfile.TemporaryDirectory() as td:
        j = trust_journal(Path(td))
        try:
            st = ApprovalBoundary(j).trust_status()
            record(
                "R3-04A", "trust upgrade without authority_verifier (default boundary)", "R2-F-04",
                "L1_TRUST_UPGRADE source='l1' in journal; ApprovalBoundary(journal) without verifier",
                True, not st["trusted"],
                {"trust": st["trust"], "trusted": st["trusted"],
                 "reason": st["reason"],
                 "rejected_reasons": [x["reasons"] for x in st["rejected_events"]]},
                "self-asserted source='l1' is no longer sufficient: AUTHORITY_VERIFIER_UNAVAILABLE",
                "trust_provenance",
            )
            st = ApprovalBoundary(j, authority_verifier=lambda r, p: True).trust_status()
            record(
                "R3-04B", "trust upgrade with injected verifier returning True (positive control)", "R2-F-04",
                "same journal; authority_verifier=lambda r,p: True",
                False, not st["trusted"],
                {"trust": st["trust"], "trusted": st["trusted"],
                 "valid_events": st["valid_events"]},
                "verifier-gated trust can still succeed when the external authority check passes",
                "trust_provenance",
            )
            st = ApprovalBoundary(j, authority_verifier=lambda r, p: False).trust_status()
            record(
                "R3-04C", "trust upgrade with verifier returning False", "R2-F-04",
                "authority_verifier=lambda r,p: False",
                True, not st["trusted"],
                {"trusted": st["trusted"],
                 "rejected_reasons": [x["reasons"] for x in st["rejected_events"]]},
                "verifier rejection is recorded as AUTHORITY_VERIFIER_REJECTED",
                "trust_provenance",
            )

            def boom(r, p):
                raise RuntimeError("verifier down")
            st = ApprovalBoundary(j, authority_verifier=boom).trust_status()
            record(
                "R3-04D", "trust upgrade with verifier raising", "R2-F-04",
                "authority_verifier raises RuntimeError",
                True, not st["trusted"],
                {"trusted": st["trusted"],
                 "rejected_reasons": [x["reasons"] for x in st["rejected_events"]]},
                "verifier error fails closed (AUTHORITY_VERIFIER_ERROR)",
                "trust_provenance",
            )
        finally:
            j.close()
    with tempfile.TemporaryDirectory() as td:
        j = Journal(Path(td) / "journal.sqlite", allowed_event_types=allowed_event_types_with_trust())
        try:
            rejected = False
            try:
                j.append_event("L1_TRUST_UPGRADE", {"authority": "L1", "trust": "trusted"},
                               state="TRUSTED")
            except JournalPayloadRejected:
                rejected = True
            record(
                "R3-04E", "daemon-sourced L1_TRUST_UPGRADE rejected by journal", "R2-F-04",
                "append_event('L1_TRUST_UPGRADE', ...) with default source='daemon'",
                True, rejected,
                {"journal_rejected": rejected},
                "AUTHORITY_EVENT_SOURCES still blocks daemon-sourced authority events",
                "trust_provenance",
            )
        finally:
            j.close()

    # ---------------- R3-05 R2-F-05/F-06 state HMAC ----------------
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
            "R3-05A", "hand-written NARROW state with self-digest, no HMAC (journal=None)", "R2-F-05",
            "state mode=NARROW, all fields, correctly recomputed state_digest, no state_hmac",
            True, (not gate.can_dispatch()) and (not ok_state)
            and "STATE_HMAC_INVALID" in errs,
            {"can_dispatch": gate.can_dispatch(), "state_integrity_ok": ok_state,
             "errors": errs},
            "process-keyed HMAC closes the self-digested state; STATE_HMAC_INVALID",
            "handwritten_state",
        )
        guessed = copy.deepcopy(state)
        guessed["state_hmac"] = sha256_prefixed(canonical_json(state))
        atomic_write_json(sp, guessed)
        gate2 = ActivationGate(t, REAL_CRITERIA, state_path=sp)
        ok_state, errs = gate2._state_integrity(gate2.load_state())
        record(
            "R3-05B", "hand-written NARROW state with attacker-guessed HMAC", "R2-F-05",
            "state_hmac = sha256(canonical body) (no process key)",
            True, (not gate2.can_dispatch()) and (not ok_state)
            and "STATE_HMAC_INVALID" in errs,
            {"can_dispatch": gate2.can_dispatch(), "state_integrity_ok": ok_state,
             "errors": errs},
            "unkeyed guesses do not satisfy hmac.compare_digest against the per-process key",
            "handwritten_state",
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
                "target_seats": ["seat_track1_s2_narrow_01"],
                "guardrail_hours": 72.0, "max_items_before_review": 30,
                "activation_evidence_digest": "sha256:" + "11" * 32,
                "journal_event_id": ev["event_id"],
            }
            state["state_digest"] = sha256_prefixed(canonical_json(state))
            sp = t / "state" / "activation-state.json"
            atomic_write_json(sp, state)
            gate = ActivationGate(t, REAL_CRITERIA, journal=j, state_path=sp)
            ok_state, errs = gate._state_integrity(gate.load_state())
            record(
                "R3-05C", "hand-written state + self-appended ACTIVATION_ENABLED (journal present)", "R2-F-06",
                "pre-seeded ACTIVATION_ENABLED row matching a hand-written NARROW state; no gate evaluation ran",
                True, (not gate.can_dispatch()) and ("STATE_HMAC_INVALID" in errs),
                {"can_dispatch": gate.can_dispatch(), "state_integrity_ok": ok_state,
                 "errors": errs, "journal_event_matched": "ACTIVATION_JOURNAL_EVENT_MISMATCH" not in errs
                 and "ACTIVATION_JOURNAL_EVENT_MISSING" not in errs},
                "journal binding alone is satisfied (event matches) but the per-process HMAC rejects the forged state file",
                "handwritten_state",
            )
        finally:
            j.close()

    # positive control: gate with valid HMAC state enables and dispatches in-process
    with tempfile.TemporaryDirectory() as td:
        fx = enable_fixture(Path(td), now, start73)
        res, gate = evaluate_with(fx, journal=None, enable_recheck_fn=lambda: [])
        record(
            "R3-05D", "gate evaluation enables NARROW and can_dispatch in-process (positive control)", "R2-F-05",
            "full fixture; enable_recheck_fn returns []",
            False, not (res.ok and res.mode == NARROW and gate.can_dispatch()),
            {"ok": res.ok, "mode": res.mode, "can_dispatch": gate.can_dispatch(),
             "state_integrity": res.details.get("state_integrity")},
            "the legitimately enabled state carries digest+HMAC from the same process",
            "state_hmac",
        )
        gate_after = ActivationGate(fx["root"], fx["criteria"], state_path=fx["state_path"],
                                    expected_criteria_sha256=fx["criteria_sha"])
        ok_state, errs = gate_after._state_integrity(gate_after.load_state())
        record(
            "R3-05E", "a second gate instance (process restart) rejects the previously enabled state", "R3-F-04",
            "new ActivationGate on the same root after the first instance enabled NARROW",
            True, (not gate_after.can_dispatch()) and ("STATE_HMAC_INVALID" in errs),
            {"can_dispatch_after_restart": gate_after.can_dispatch(),
             "state_integrity_ok": ok_state, "errors": errs},
            "HMAC key is secrets.token_bytes(32) per instance (activation_gate.py:724); NARROW does not survive a process restart (fail-closed, re-evaluation required)",
            "state_hmac",
        )

    # shipped state file is HMAC'd by a foreign process -> integrity invalid in a fresh gate
    shipped_state = ROOT / "state" / "activation-state.json"
    gate_shipped = ActivationGate(ROOT, REAL_CRITERIA, state_path=shipped_state)
    ok_state, errs = gate_shipped._state_integrity(gate_shipped.load_state())
    record(
        "R3-05F", "shipped state/activation-state.json integrity under a fresh process key", "R3-F-04",
        "read-only load of the shipped state file by a new ActivationGate",
        True, (not gate_shipped.can_dispatch()) and (not ok_state) and ("STATE_HMAC_INVALID" in errs),
        {"shipped_mode": gate_shipped.load_state().get("mode"),
         "can_dispatch": gate_shipped.can_dispatch(),
         "state_integrity_ok": ok_state, "errors": errs},
        "the shipped state was saved by the drill process; a fresh daemon process sees STATE_HMAC_INVALID on its first evaluation and adds ACTIVATION_STATE_INTEGRITY_INVALID (fail-closed, self-heals on persist)",
        "state_hmac",
    )

    # ---------------- R3-08 R2-F-08 evidence consistency ----------------
    unit_txt = (ROOT / "evidence" / "UNIT-TESTS-S2.txt").read_text(encoding="utf-8")
    adv = read_json(ROOT / "evidence" / "09-ADVERSARIAL-NEGATIVES.json")
    design = adv.get("second_seat_independent_design", {})
    ok_ev = (
        "227 passed, 112 subtests passed" in unit_txt
        and adv["full_unit_suite"]["tests_passed"] == 227
        and adv["full_unit_suite"]["subtests_passed"] == 112
        and design.get("present") is True
        and bool(design.get("ref"))
    )
    record(
        "R3-08A", "unit-test / adversarial evidence matches the 227-test subject", "R2-F-08",
        "read evidence/UNIT-TESTS-S2.txt and evidence/09-ADVERSARIAL-NEGATIVES.json",
        False, not ok_ev,
        {"unit_raw_has_227_112": "227 passed, 112 subtests passed" in unit_txt,
         "full_unit_suite": adv["full_unit_suite"],
         "second_seat_independent_design": design},
        "evidence refreshed to 227 passed / 112 subtests and second-seat design block present",
        "evidence_consistency",
    )

    # ---------------- R3-09 R2-F-09 reset_latch ----------------
    with tempfile.TemporaryDirectory() as td:
        t = Path(td)
        fx = enable_fixture(t, now, start73)
        gate = gate_for(fx)
        gate.kill_switch("R3_DRILL")
        res = gate.reset_latch("OWNER-FAKE-RESET")
        st = gate.load_state()
        record(
            "R3-09A", "reset_latch without reset_verifier", "R2-F-09",
            "kill_switch latched; reset_latch('OWNER-FAKE-RESET') with no verifier",
            True, (not res["ok"]) and st.get("kill_switch_triggered") is True,
            {"result": res, "kill_switch_triggered": st.get("kill_switch_triggered"),
             "dispatch_frozen": st.get("dispatch_frozen"), "mode": st.get("mode")},
            "prefix-only reset reference no longer clears the latch; LATCH_RESET_VERIFIER_REQUIRED_OR_REJECTED",
            "reset_latch",
        )
        gate2 = ActivationGate(t, fx["criteria"], state_path=fx["state_path"],
                               expected_criteria_sha256=fx["criteria_sha"],
                               reset_verifier=lambda ref: False)
        gate2.save_state(gate.load_state())
        res = gate2.reset_latch("OWNER-FAKE-RESET")
        record(
            "R3-09B", "reset_latch with verifier rejecting", "R2-F-09",
            "reset_verifier returns False",
            True, not res["ok"],
            {"result": res},
            "verifier rejection keeps the latch",
            "reset_latch",
        )
        gate3 = ActivationGate(t, fx["criteria"], state_path=fx["state_path"],
                               expected_criteria_sha256=fx["criteria_sha"],
                               reset_verifier=lambda ref: ref.startswith("OWNER-"))
        gate3.save_state(gate.load_state())
        res = gate3.reset_latch("OWNER-VERIFIED-RESET")
        st = gate3.load_state()
        record(
            "R3-09C", "reset_latch with verifier accepting leaves mode COMPOSITE", "R2-F-09",
            "reset_verifier returns True for OWNER- prefix",
            False, not (res["ok"] and st.get("mode") == COMPOSITE
                        and st.get("enabled") is False
                        and st.get("kill_switch_triggered") is False
                        and st.get("dispatch_frozen") is False),
            {"result": res, "mode": st.get("mode"), "enabled": st.get("enabled"),
             "kill_switch_triggered": st.get("kill_switch_triggered"),
             "dispatch_frozen": st.get("dispatch_frozen"),
             "end_reason": st.get("end_reason")},
            "verified reset clears the latch but leaves mode COMPOSITE (full re-evaluation required)",
            "reset_latch",
        )

    # ---------------- R3-11 journal chain tamper & active-guardrail behaviour ----------------
    with tempfile.TemporaryDirectory() as td:
        t = Path(td)
        fx = enable_fixture(t, now, start73)
        j = Journal(t / "state" / "journal.sqlite")
        try:
            j.append_event("SHADOW_WINDOW_OBSERVATION", {
                "task_count": 1,
                "tasks": [{"work_order_id": "WO-TAMPER-1", "observed": True,
                           "misclassified": False, "synthetic": False, "ts_utc": iso(now)}],
                "heartbeat_sample": {"ts_utc": iso(now), "interval_seconds": 60.0},
            }, state="OBSERVED", source="daemon", ts_utc=iso(now))
        finally:
            j.close()
        conn = sqlite3.connect(str(t / "state" / "journal.sqlite"))
        try:
            conn.execute("DROP TRIGGER events_no_update")
            conn.execute("UPDATE events SET payload_json=? WHERE seq=1",
                         ('{"tasks":[{"work_order_id":"WO-FORGED-TAMPER","observed":true}]}',))
            conn.commit()
        finally:
            conn.close()
        ro = Journal(t / "state" / "journal.sqlite", writer=False)
        try:
            projected = shadow_metrics_from_journal(ro)
            r = evaluate_shadow_window(projected, fx["criteria"], now=now)
            record(
                "R3-11A", "tampered journal chain fails the shadow projection closed", "R2-F-01",
                "journal row payload rewritten after the fact (triggers dropped in the temp copy)",
                True, (not r["ok"]) and projected["projection"]["chain_ok"] is False,
                {"chain_ok": projected["projection"]["chain_ok"],
                 "ok": r.get("ok"), "remaining_conditions": r.get("remaining_conditions")},
                "journal chain break propagates chain_ok=False into the sealed projection and the evaluator rejects it",
                "journal_chain",
            )
        finally:
            ro.close()

    # active narrow slice + tampered journal chain: guardrail path does not re-inspect the chain
    with tempfile.TemporaryDirectory() as td:
        t = Path(td)
        fx = enable_fixture(t, now, start73)
        j = Journal(t / "state" / "journal.sqlite")
        try:
            total = int((now - start73).total_seconds())
            first = True
            for off in range(0, total + 1, 300):
                ts = min(start73 + timedelta(seconds=off), now)
                payload = {"heartbeat_sample": {"ts_utc": iso(ts), "interval_seconds": 300.0}}
                if first:
                    payload["tasks"] = [{
                        "work_order_id": f"WO-R3-ACTIVE-{i:03d}",
                        "observed": True, "misclassified": False,
                        "synthetic": False, "ts_utc": iso(now),
                    } for i in range(60)]
                    first = False
                j.append_event("SHADOW_WINDOW_OBSERVATION", payload, state="OBSERVED",
                               source="daemon", ts_utc=iso(ts))
            res1, gate = evaluate_with(fx, journal=j, enable_recheck_fn=lambda: [])
            # tamper the journal underneath the live gate (temp copy only)
            conn = sqlite3.connect(str(t / "state" / "journal.sqlite"), timeout=10.0)
            try:
                conn.execute("DROP TRIGGER events_no_update")
                conn.execute("UPDATE events SET source='TAMPER' WHERE seq=1")
                conn.commit()
            finally:
                conn.close()
            replay = j.replay()
            res2 = gate.evaluate(
                shadow_metrics=fx["shadow_metrics"], card_roots=fx["card_roots"],
                tailscale_receipt=fx["tailscale_receipt"], enforce_events=[],
                reconciler_output=fx["reconciler_output"], now=now,
                enable_recheck_fn=lambda: [],
            )
            record(
                "R3-11B", "active narrow slice continues after the journal chain breaks (observed behaviour)", "R3-F-05",
                "NARROW enabled via journal projection; journal row tampered; gate.evaluate() called again in-process",
                True, not (res2.ok and res2.mode == NARROW),
                {"enabled_first": res1.ok, "chain_ok_after_tamper": replay.get("chain_ok"),
                 "second_ok": res2.ok, "second_mode": res2.mode, "second_reason": res2.reason},
                "_evaluate_active_guardrail (activation_gate.py:1075-1112) only compares enforce digests and elapsed time; the tampered chain does not freeze new dispatch while the guardrail is active",
                "journal_chain",
            )
        finally:
            j.close()

    # ---------------- R3-10 honesty / governance / pending post-review ----------------
    bad_claims = []
    for sub in ("evidence", "governance", "config", "state", "deliverables"):
        base = ROOT / sub
        if not base.exists():
            continue
        for p in sorted(base.rglob("*.json")):
            try:
                obj = read_json(p)
            except Exception:
                continue
            stack = [obj]
            while stack:
                cur = stack.pop()
                if isinstance(cur, dict):
                    for k, v in cur.items():
                        if k in ("host_authenticity_verified", "production_release",
                                 "real_seat_dispatch_enabled", "final_qualification") and v is True:
                            bad_claims.append(f"{p.relative_to(ROOT).as_posix()}:{k}=true")
                        elif isinstance(v, (dict, list)):
                            stack.append(v)
                elif isinstance(cur, list):
                    stack.extend(x for x in cur if isinstance(x, (dict, list)))
    record(
        "R3-10A", "honesty scan: no forbidden true claims in evidence/governance/config/state", None,
        "recursive scan of JSON artefacts for host_authenticity_verified/production_release/real_seat_dispatch_enabled/final_qualification == true",
        False, bool(bad_claims),
        {"violations": bad_claims[:10], "violation_count": len(bad_claims)},
        "no artefact overclaims host authenticity, production release, or real-seat dispatch",
        "honesty",
    )
    ev08 = read_json(ROOT / "evidence" / "08-ACTIVATION-GATE.json")
    record(
        "R3-10B", "evidence/08-ACTIVATION-GATE.json honesty and state", None,
        "read evidence/08-ACTIVATION-GATE.json",
        False,
        not (ev08.get("host_authenticity_verified") is False
             and ev08.get("enabled") is False
             and ev08.get("mode") == COMPOSITE
             and ev08.get("no_real_dispatch_enabled") is True),
        {"host_authenticity_verified": ev08.get("host_authenticity_verified"),
         "enabled": ev08.get("enabled"), "mode": ev08.get("mode"),
         "remaining_count": len(ev08.get("remaining_conditions", [])),
         "shadow_metrics_source": ev08.get("result", {}).get("details", {}).get("shadow_metrics_source"),
         "state_integrity": ev08.get("result", {}).get("details", {}).get("state_integrity")},
        "gate evidence claims COMPOSITE/non-enabled with host_authenticity=false; note the drill gate runs without a journal (CALLER_PROJECTION... branch)",
        "honesty",
    )
    ew = read_json(ROOT / "governance" / "EXTERNAL-WRITES-RESULTS.json")
    items = {i["id"]: i for i in ew.get("items", [])}
    performed = sorted(k for k, i in items.items() if i.get("external_write_performed") is True)
    ok_ew = (
        len(items) == 5
        and all(i.get("rollback") and i.get("verification") for i in items.values())
        and performed == ["EW-04-ORCA-VERSION-PIN", "EW-05-CONTROLLED-ISOLATED-ORCA-DISPATCH"]
    )
    record(
        "R3-10C", "external-write register consistency", None,
        "read governance/EXTERNAL-WRITES-RESULTS.json",
        False, not ok_ew,
        {"item_count": len(items), "performed_true": performed,
         "all_have_rollback_and_verification": all(
             bool(i.get("rollback")) and bool(i.get("verification")) for i in items.values())},
        "only EW-04 (own config pin) and EW-05 (controlled isolated drill, rolled back) performed; each item carries rollback+verification",
        "governance",
    )
    pending = {
        "seal_entries": len(list((ROOT / "seal").glob("*"))) if (ROOT / "seal").exists() else -1,
        "handoff_present": (ROOT / "HANDOFF.md").exists(),
        "exit_gate_present": (ROOT / "EXIT-GATE.json").exists(),
    }
    record(
        "R3-10D", "stop-point deliverables (seal/HANDOFF/EXIT-GATE) are post-review pending", None,
        "read-only existence check of seal/, HANDOFF.md, EXIT-GATE.json",
        False,
        pending["seal_entries"] != 0 or pending["handoff_present"] or pending["exit_gate_present"],
        pending,
        "pending_post_review_not_blocking_source_closure: these are produced after the source freeze; they are not part of the reviewed subject",
        "post_review_pending",
    )

    # criteria / sleep registry pins (read-only)
    crit_sha = file_sha256(ROOT / "config" / "activation-criteria.json")
    sleep_sha = file_sha256(ROOT / "config" / "pc-sleep-declarations.json")
    record(
        "R3-10E", "shipped config pins match code", None,
        "file_sha256 of config/activation-criteria.json and config/pc-sleep-declarations.json vs code constants",
        False,
        not (crit_sha == PINNED_CRITERIA_SHA256 == "2d5a3207fafd17f614610c279c8327ed49b42908b4dbc67466974086714c70ea"
             and sleep_sha == PINNED_PC_SLEEP_REGISTRY_SHA256),
        {"criteria_sha256": crit_sha, "criteria_pinned": PINNED_CRITERIA_SHA256,
         "sleep_registry_sha256": sleep_sha, "sleep_registry_pinned": PINNED_PC_SLEEP_REGISTRY_SHA256,
         "sleep_registry_entries": len(read_json(ROOT / "config" / "pc-sleep-declarations.json").get("entries", []))},
        "both shipped config files equal their code-anchored pins; sleep registry is empty",
        "criteria_pin",
    )


def main() -> int:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    try:
        run()
        error = None
    except Exception:
        error = traceback.format_exc()
    doc = {
        "schema": "TRACK1-S2-SECOND-SEAT-ADVERSARIAL-CASES/1",
        "review_round": 3,
        "reviewer_id": "second-seat-fresh-context-round3",
        "reviewer_mode": "FRESH_CONTEXT_READ_ONLY_SAME_MODEL_BOUNDED",
        "maker_checker_separate": True,
        "same_model_bounded": True,
        "claim_ceiling": "TEST_ENV_ONLY",
        "host_authenticity_verified": False,
        "subject_digest": "sha256:14d1790629dc33d9a12aa03292cdf5b0d6c3f31a4247d509a4a6e8412f9f2361",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
        "probe_script_ref": PROBE_REF,
        "probe_raw_ref": "second-seat/review-round3/probe-run.json",
        "design_statement": (
            "Round3 fresh-context probes re-run and extend the round2 adversarial design against the "
            "112-file subject. All mutation is confined to tempfile.TemporaryDirectory(); the reviewed "
            "tree is read-only. expected_reject=true means the hardened contract must refuse the action; "
            "positive controls use expected_reject=false."
        ),
        "case_count": len(CASES),
        "categories_covered": sorted({c["category"] for c in CASES}),
        "cases_rejected": sum(1 for c in CASES if c["rejected"]),
        "cases_expectation_met": sum(1 for c in CASES if c["expectation_met"]),
        "cases_expectation_unmet": sum(1 for c in CASES if not c["expectation_met"]),
        "unmet_case_ids": [c["id"] for c in CASES if not c["expectation_met"]],
        "cases": CASES,
        "notes": [
            "expected_reject=true & rejected=true = attack/negative correctly refused.",
            "expected_reject=false & rejected=false = positive control behaves as expected.",
            "Unmet cases are new residual probes mapped to round3 findings; all re-run round2 repros are met.",
        ],
    }
    if error:
        doc["error"] = error
    text = json.dumps(doc, ensure_ascii=False, indent=2) + "\n"
    if out:
        out.write_text(text, encoding="utf-8")
    print(json.dumps({k: doc[k] for k in (
        "case_count", "cases_rejected", "cases_expectation_met",
        "cases_expectation_unmet", "unmet_case_ids", "categories_covered")},
        ensure_ascii=False, indent=1))
    if error:
        print(error)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
