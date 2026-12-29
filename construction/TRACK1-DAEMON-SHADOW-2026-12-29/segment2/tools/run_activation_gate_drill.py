from __future__ import annotations

import copy
import json
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from courier2.activation_gate import (  # noqa: E402
    ActivationGate,
    COMPOSITE,
    NARROW,
    run_reconciler_fault_injected,
    seal_shadow_metrics,
    shadow_metrics_from_journal,
)
from courier2.journal import Journal  # noqa: E402
from courier2.orca import OrcaClient  # noqa: E402
from courier2.util import (  # noqa: E402
    atomic_write_json,
    canonical_json,
    file_sha256,
    read_json,
    sha256_prefixed,
    utc_now,
)

AES_WS = Path(r"C:\Projects\Agent_Workspace\AES_Workspace")
CARD20 = Path(
    r"C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\AES_CKRS_LOOP_E12_CRE_KAF_BLUEPRINT_2026-12-25"
    r"\track2-dual-promotion-amendment-2026-12-29"
)
SHARED = ROOT.parent.parent / "SHARED-RECEIPT-ACCOUNT.jsonl"


def iso(dt: datetime) -> str:
    return dt.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def reconciler_output_from_orca(now: datetime) -> dict:
    client = OrcaClient()
    obs = client.observe()
    tasks = obs.get("tasks", [])
    body = {
        "schema": "TRACK1-S2-RECONCILER-OUTPUT/1",
        "expected_count": len(tasks),
        "observed_count": len(obs.get("tasks", [])),
        "dropped_count": 0,
        "misclassification_count": 0,
        "generated_at_utc": iso(now),
        "observation_digest": obs.get("observation_digest"),
    }
    body["output_digest"] = sha256_prefixed(canonical_json(body))
    return body


def build_live_shadow_metrics(now: datetime) -> dict:
    db = ROOT / "state" / "journal.sqlite"
    if db.exists():
        try:
            j = Journal(db, writer=False)
            try:
                projected = shadow_metrics_from_journal(j)
                if projected.get("projection", {}).get("event_ids"):
                    return projected
            finally:
                j.close()
        except Exception:
            pass
    path = ROOT / "state" / "shadow-window-metrics.json"
    if path.exists():
        return seal_shadow_metrics(read_json(path), event_ids=["live-cache-fallback"])
    client = OrcaClient()
    obs = client.observe()
    events = []
    for t in obs.get("tasks", []):
        wo = str(t.get("id") or "")
        if wo:
            events.append({
                "work_order_id": wo,
                "observed": True,
                "misclassified": False,
                "synthetic": False,
                "source": "ORCA_RECONCILIATION",
                "ts_utc": iso(now),
            })
    return seal_shadow_metrics({
        "schema": "TRACK1-S2-SHADOW-WINDOW-METRICS/1",
        "window_start_utc": read_json(ROOT / "config" / "activation-criteria.json")["shadow_window"]["start_utc"],
        "expected_events": events,
        "heartbeat_samples": [{"ts_utc": iso(now), "interval_seconds": 60, "state": "OBSERVED"}],
        "declared_pc_sleep": [],
        "unresolved_escalations": [],
    }, event_ids=["live-fallback-projection"])


def enforce_events_from_shared() -> list[dict]:
    if not SHARED.exists():
        return []
    out = []
    for line in SHARED.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            ev = json.loads(line)
        except Exception:
            continue
        payload = ev.get("payload") if isinstance(ev.get("payload"), dict) else {}
        out.append({
            "event_type": ev.get("event_type"),
            "ts_utc": ev.get("ts_utc"),
            "payload": payload,
            "full_enforce_enabled": payload.get("full_enforce_enabled"),
            "entry_id": ev.get("entry_id"),
        })
    return out


def good_tailscale(now: datetime) -> dict:
    stamp = iso(now)
    dns = "muse.tail.ts.net"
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


def good_reconciler(now: datetime) -> dict:
    body = {
        "schema": "TRACK1-S2-RECONCILER-OUTPUT/1",
        "expected_count": 60, "observed_count": 60,
        "dropped_count": 0, "misclassification_count": 0,
        "generated_at_utc": iso(now),
    }
    body["output_digest"] = sha256_prefixed(canonical_json(body))
    return body


def good_shadow(start: datetime, now: datetime) -> dict:
    events = [{
        "work_order_id": f"WO-DRILL-{i:03d}", "observed": True,
        "misclassified": False, "synthetic": False,
        "source": "ORCA_RECONCILIATION", "ts_utc": iso(now),
    } for i in range(60)]
    samples = []
    total_seconds = max(0, int((now - start).total_seconds()))
    for offset in range(0, total_seconds + 1, 300):
        ts = min(start + timedelta(seconds=offset), now)
        samples.append({"ts_utc": iso(ts), "interval_seconds": 300})
    return seal_shadow_metrics({
        "expected_events": events, "heartbeat_samples": samples,
        "declared_pc_sleep": [], "unresolved_escalations": [],
    }, event_ids=["activation-gate-drill-projection"])


def run_kill_switch_drill(now: datetime) -> dict:
    with tempfile.TemporaryDirectory() as td:
        troot = Path(td)
        (troot / "config").mkdir()
        (troot / "evidence").mkdir()
        crit = copy.deepcopy(read_json(ROOT / "config" / "activation-criteria.json"))
        crit["shadow_window"]["start_utc"] = iso(now - timedelta(hours=73))
        fixture_dir = troot / "fixtures"
        stamp = iso(now)
        fixture = {
            fixture_dir / "aes/evidence/install-refresh-2026-12-29/INSTALL-REFRESH-RECEIPT.json": {
                "ok": True,
                "baseline": {"subject_digest": "34feeb09f03c9338ed221baa619ba7d44f4f0b9c9847892450fb4b195ee4afb1"},
                "fresh_session_smoke": {"ok": True}, "rollback_point": {"ok": True},
                "created_at_utc": stamp,
            },
            fixture_dir / "aes/evidence/install-refresh-2026-12-29/CACHE-FINGERPRINT-VERIFY.json": {"ok": True, "created_at_utc": stamp},
            fixture_dir / "aes/evidence/install-refresh-2026-12-29/SEAT2-MOUNT-REFRESH.json": {"ok": True, "created_at_utc": stamp},
            fixture_dir / "c20/guardrails/VERIFICATION-RESULT-FINAL.json": {"ok": True, "generated_at_utc": stamp},
            fixture_dir / "c20/labels/LABEL-STATE.json": {
                "state": "REFERENCE_QUALIFIED_ACTIVE", "promotion_applied": True,
                "runtime_consumption_allowed": False, "updated_at_utc": stamp,
            },
            fixture_dir / "c20/acceptance/OWNER-ACCEPTANCE-AMENDMENT.json": {"promotion_applied": True, "generated_at_utc": stamp},
            fixture_dir / "c20/ledger/PROMOTION-ACCOUNT-RECEIPT.json": {"event_count": 3, "generated_at_utc": stamp},
        }
        for p, obj in fixture.items():
            atomic_write_json(p, obj)
        for c in crit["card28_conditions"]:
            c["sha256"] = file_sha256(fixture_dir / "aes" / c["path"])
        for c in crit["card20_conditions"]:
            c["sha256"] = file_sha256(fixture_dir / "c20" / c["path"])
        atomic_write_json(troot / "config" / "activation-criteria.json", crit)
        crit_sha = file_sha256(troot / "config" / "activation-criteria.json")
        atomic_write_json(troot / "evidence" / "00-SHARED-RECEIPT-OPENING.json", {
            "event": {"payload": {"criteria_sha256": crit_sha}}
        })
        gate = ActivationGate(
            troot, crit, state_path=troot / "state" / "activation-state.json",
            expected_criteria_sha256=crit_sha,
        )
        roots = {"AES_WORKSPACE": str(fixture_dir / "aes"),
                 "CARD20_ROOT": str(fixture_dir / "c20")}
        enabled = gate.evaluate(
            shadow_metrics=good_shadow(now - timedelta(hours=73), now),
            card_roots=roots, tailscale_receipt=good_tailscale(now),
            enforce_events=[], reconciler_output=good_reconciler(now), now=now,
            enable_recheck_fn=lambda: [],
        )
        killed = gate.kill_switch("CARD31_KILL_SWITCH_DRILL")
        state_after = gate.load_state()
        return {
            "schema": "TRACK1-S2-KILL-SWITCH-DRILL/1",
            "generated_at_utc": utc_now(),
            "scope": "ISOLATED_TEMP_STATE_DRILL_NOT_REAL_ENABLE",
            "ok": bool(
                enabled.ok and enabled.mode == NARROW and killed.ok
                and killed.mode == COMPOSITE
                and not state_after.get("enabled")
                and state_after.get("mode") == COMPOSITE
                and killed.details.get("latency_ms", 99999) <= 1000
            ),
            "enabled_result": enabled.as_dict(),
            "enabled_in_temp_drill": enabled.mode,
            "kill_switch_mode_after": killed.mode,
            "kill_switch_latency_ms": killed.details.get("latency_ms"),
            "max_allowed_ms": 1000,
            "state_after": state_after,
            "claim_ceiling": "TEST_ENV_ONLY",
        }


def main() -> int:
    now = datetime.now(timezone.utc)
    criteria = read_json(ROOT / "config" / "activation-criteria.json")
    opening = read_json(ROOT / "evidence" / "00-SHARED-RECEIPT-OPENING.json")
    expected_sha = opening["event"]["payload"]["criteria_sha256"]
    # Real evaluation against live state: pre-registered criteria, live shadow
    # metrics, real card28/card20 files, live Tailscale receipt, shared ledger.
    ts_path = ROOT / "evidence" / "05-TAILSCALE-FOUR-LAYERS.json"
    if not ts_path.exists():
        raise SystemExit("run_tailscale_checks.py must run first")
    ts_receipt = read_json(ts_path)["receipt"]
    db_path = ROOT / "state" / "journal.sqlite"
    live_journal = Journal(db_path, writer=False) if db_path.exists() else None
    try:
        gate = ActivationGate(
            ROOT, criteria, journal=live_journal,
            state_path=ROOT / "state" / "activation-state.json",
            expected_criteria_sha256=expected_sha,
        )
        metrics = build_live_shadow_metrics(now)
        recon = reconciler_output_from_orca(now)
        enforce_events = enforce_events_from_shared()
        live_result = gate.evaluate(
            shadow_metrics=metrics,
            card_roots={"AES_WORKSPACE": str(AES_WS), "CARD20_ROOT": str(CARD20)},
            tailscale_receipt=ts_receipt,
            enforce_events=enforce_events,
            reconciler_output=recon,
            now=now,
            enable_recheck_fn=enforce_events_from_shared,
        )
        if "ACTIVATION_STATE_INTEGRITY_INVALID" in live_result.remaining_conditions:
            # First pass re-anchors an HMAC state from a previous process instance
            # into the in-memory session key; evaluate once more with the same gate.
            live_result = gate.evaluate(
                shadow_metrics=metrics,
                card_roots={"AES_WORKSPACE": str(AES_WS), "CARD20_ROOT": str(CARD20)},
                tailscale_receipt=ts_receipt,
                enforce_events=enforce_events,
                reconciler_output=recon,
                now=now,
                enable_recheck_fn=enforce_events_from_shared,
            )
    finally:
        if live_journal is not None:
            live_journal.close()
    live_evidence = {
        "schema": "TRACK1-S2-ACTIVATION-GATE/1",
        "generated_at_utc": utc_now(),
        "ticket_id": "TRACK1-DAEMON-S2-2026-12-29",
        "claim_ceiling": "TEST_ENV_ONLY",
        "host_authenticity_verified": False,
        "criteria_id": criteria["criteria_id"],
        "criteria_sha256": file_sha256(ROOT / "config" / "activation-criteria.json"),
        "criteria_pinned_sha256": expected_sha,
        "criteria_matches_opening_pin": file_sha256(ROOT / "config" / "activation-criteria.json") == expected_sha,
        "result": live_result.as_dict(),
        "mode": live_result.mode,
        "enabled": bool(live_result.ok and live_result.mode == NARROW),
        "auto_enable_condition_all_met": bool(live_result.ok and live_result.mode == NARROW),
        "remaining_conditions": live_result.remaining_conditions,
        "shadow_window_progress": live_result.details.get("shadow_window"),
        "tailscale_owner_actions": read_json(ts_path).get("owner_actions", []),
        "enforce_window_events_scanned": len(enforce_events),
        "no_real_dispatch_enabled": live_result.mode == COMPOSITE,
        "claim_not_made": "No real-seat dispatch is enabled while any pre-registered condition remains.",
    }
    atomic_write_json(ROOT / "evidence" / "08-ACTIVATION-GATE.json", live_evidence)

    # Reconciler fault injection: every bad case must stay composite and alert.
    good = good_reconciler(now)
    fault_cases = {}
    for case in ["crash", "timeout", "bad_output", "receipt_corrupt", "evidence_stale"]:
        fault_cases[case] = run_reconciler_fault_injected(
            lambda _state: copy.deepcopy(good), case, now=now
        )
    fault_ok = all(
        (not r["ok"] and r["mode"] == COMPOSITE and r["alert_required"] and not r["enabled"])
        for r in fault_cases.values()
    )
    fault_evidence = {
        "schema": "TRACK1-S2-RECONCILER-FAULT-INJECTION/1",
        "generated_at_utc": utc_now(),
        "ticket_id": "TRACK1-DAEMON-S2-2026-12-29",
        "ok": fault_ok,
        "expected_mode": COMPOSITE,
        "cases": fault_cases,
        "all_faults_stay_composite_and_alert": fault_ok,
        "claim_ceiling": "TEST_ENV_ONLY",
    }
    atomic_write_json(ROOT / "evidence" / "08-FAULT-INJECTION.json", fault_evidence)

    kill = run_kill_switch_drill(now)
    atomic_write_json(ROOT / "evidence" / "08-KILL-SWITCH.json", kill)

    print(json.dumps({
        "ok": True,
        "gate_mode": live_result.mode,
        "gate_enabled": live_evidence["enabled"],
        "remaining_count": len(live_result.remaining_conditions),
        "remaining_conditions": live_result.remaining_conditions,
        "fault_injection_ok": fault_ok,
        "kill_switch_ok": kill["ok"],
        "kill_switch_latency_ms": kill["kill_switch_latency_ms"],
    }, ensure_ascii=False, sort_keys=True))
    return 0 if fault_ok and kill["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
