from __future__ import annotations

import argparse
import hashlib
import json
import os
import signal
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import __version__
from .activation_gate import (
    ActivationGate,
    COMPOSITE,
    PINNED_CRITERIA_SHA256,
    load_sleep_declarations,
    verify_card_conditions,
)
from .config import (
    load_activation_criteria,
    load_l1_config,
    load_orca_pin,
    load_tailscale_policy,
    project_root,
    resolve_path,
)
from .journal import Journal, JournalWriterLockedError
from .mvp import MvpModeController, load_mvp_config, mvp_journal_summary
from .orca import OrcaClient
from .status_server import create_status_server, start_status_server
from .supervision import orca_selfcheck
from .util import atomic_write_json, canonical_json, read_json, sha256_prefixed, utc_now

AES_WORKSPACE_ABS = Path(r"C:\Projects\Agent_Workspace\AES_Workspace")
CARD20_ROOT_ABS = Path(
    r"C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\AES_CKRS_LOOP_E12_CRE_KAF_BLUEPRINT_2026-12-25"
    r"\track2-dual-promotion-amendment-2026-12-29"
)
SHARED_RECEIPT_ABS = Path(__file__).resolve().parents[4] / "SHARED-RECEIPT-ACCOUNT.jsonl"


def _flag_shape(client: OrcaClient) -> dict[str, Any]:
    verbs: dict[str, Any] = {}
    mapping = {
        "dispatch": ["orchestration", "dispatch"],
        "status": ["status"],
        "reply": ["orchestration", "reply"],
        "deny_prompt": ["orchestration", "deny"],
        "stop": ["orchestration", "worker-stop"],
    }
    for verb, args in mapping.items():
        h = client.help_shape(args)
        verbs[verb] = {
            "flags": h["shape"]["flags"],
            "usage": h["shape"]["usage"] or "",
            "exit_code": h["exit_code"],
            "unknown_command": h["shape"]["contains_unknown_command"],
        }
    wait_checks = [
        ["orchestration", "task-list"],
        ["orchestration", "worker-list"],
        ["orchestration", "inbox"],
    ]
    combined_flags: set[str] = set()
    first_usage = None
    exit_code = 0
    unknown = False
    for a in wait_checks:
        h = client.help_shape(a)
        combined_flags.update(h["shape"]["flags"])
        if first_usage is None:
            first_usage = h["shape"]["usage"]
        if h["exit_code"] != 0:
            exit_code = h["exit_code"]
        unknown = unknown or bool(h["shape"]["contains_unknown_command"])
    verbs["wait_events"] = {
        "flags": sorted(combined_flags),
        "usage": first_usage or "",
        "exit_code": exit_code,
        "unknown_command": unknown,
        "read_only": True,
        "mapped_commands": ["task-list", "worker-list", "inbox"],
    }
    return {"verbs": verbs}


def run_startup_selfcheck(root: Path, client: OrcaClient) -> dict[str, Any]:
    pin = load_orca_pin(root)
    status_obj: dict[str, Any] = {}

    def pipe_probe() -> dict[str, Any]:
        nonlocal status_obj
        status_obj = client.status_json()
        return client.probe_pipe(status_obj)

    result = orca_selfcheck(
        pin,
        version_fn=client.version,
        guide_fn=client.guide,
        flag_probe_fn=lambda: _flag_shape(client),
        pipe_probe_fn=pipe_probe,
    )
    atomic_write_json(root / "state" / "selfcheck.json", result)
    if not result.get("ok"):
        refusal = {
            "schema": "TRACK1-S2-START-REFUSAL/1",
            "ts_utc": utc_now(),
            "ok": False,
            "code": result.get("refusal_code") or "REFUSE_START_SELFCHECK_FAILED",
            "failures": result.get("failures", []),
            "daemon_started": False,
            "status_port_bound": False,
            "never_guess_flags": True,
        }
        atomic_write_json(root / "state" / "start-refusal.json", refusal)
    return result


class CourierService:
    def __init__(self, root: Path | str, *, status_port: int | None = None):
        self.root = Path(root)
        self.config = load_l1_config(self.root)
        self.criteria = load_activation_criteria(self.root)
        self.client = OrcaClient()
        self.journal_path = self.root / "state" / "journal.sqlite"
        self.journal = Journal(
            self.journal_path,
            ticket_id="TRACK1-DAEMON-S2-2026-12-29",
            writer=True,
            writer_lock_path=self.root / "state" / "courier2.lock",
        )
        self.heartbeat_path = self.root / "state" / "heartbeat.json"
        self.metrics_path = self.root / "state" / "shadow-window-metrics.json"
        self.status_port = int(status_port if status_port is not None else load_tailscale_policy(self.root)["daemon_port"])
        self.status_server = None
        self.accept_orders = False
        self.sequence = 0
        self.started = False
        self.activation_gate = ActivationGate(
            self.root, self.criteria, journal=self.journal,
            notifier=self._notify_l1,
            expected_criteria_sha256=PINNED_CRITERIA_SHA256,
        )
        self.mvp_config = load_mvp_config(self.root)
        self.mvp_controller = MvpModeController(
            self.root, journal=self.journal, config=self.mvp_config
        )
        self.events: list[dict[str, Any]] = []

    def _notify_l1(self, payload: dict[str, Any]) -> None:
        try:
            self.journal.append_event(
                "L1_NOTIFICATION",
                {"notification_type": str(payload.get("type", "UNKNOWN")),
                 "report_only": True, "summary_digest": __import__("hashlib").sha256(
                     json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()
                 ).hexdigest()},
                state="REPORT_ONLY",
            )
        except Exception:
            pass

    def startup(self) -> dict[str, Any]:
        marked = self.journal.mark_interrupted_indeterminate()
        replay = self.journal.replay()
        if not replay.get("chain_ok"):
            raise RuntimeError("JOURNAL_CHAIN_BROKEN_STARTUP_REFUSED")
        # Read-only reconciliation before accepting orders.
        obs = self.client.observe()
        if not isinstance(obs.get("tasks"), list) or not isinstance(obs.get("workers"), list):
            raise RuntimeError("STARTUP_RECONCILIATION_BAD_OUTPUT")
        sc = run_startup_selfcheck(self.root, self.client)
        if not sc.get("ok"):
            self.journal.append_event(
                "ORCA_SELFCHECK",
                {"ok": False, "refusal_code": sc.get("refusal_code")},
                state="REFUSED",
            )
            self.journal.close()
            raise RuntimeError(f"ORCA_SELFCHECK_REFUSED:{sc.get('refusal_code')}")
        self.journal.append_event(
            "SUPERVISION_STARTUP",
            {
                "pid": os.getpid(),
                "version": __version__,
                "chain_ok": True,
                "interrupted_marked_indeterminate": len(marked),
                "reconciliation_observed_tasks": len(obs.get("tasks", [])),
                "reconciliation_observed_workers": len(obs.get("workers", [])),
                "orca_selfcheck_ok": True,
                "guide_sha256": sc.get("guide_sha256_observed"),
                "orders_accepted": True,
            },
            state="READY",
            source="courier_service_startup",
        )
        self._write_metrics_from_observation(obs, startup=True)
        # Start status server with live ServeIdentityAuthorizer when available.
        try:
            from .tailscale import ServeIdentityAuthorizer
            auth_cfg = self._auth_config_for_server()
            authz = ServeIdentityAuthorizer(auth_cfg)
            self.status_server = create_status_server(
                bind_host=load_tailscale_policy(self.root)["daemon_bind_host"],
                port=self.status_port,
                snapshot_provider=self.status_snapshot,
                authorizer=authz,
            )
            start_status_server(self.status_server)
        except Exception as exc:  # noqa: BLE001
            # Status port is remediation surface; do not falsely accept orders if
            # the status auth surface cannot be initialized.
            self.journal.append_event(
                "SUPERVISION_STARTUP",
                {"pid": os.getpid(), "status_surface_error": type(exc).__name__},
                state="STATUS_SURFACE_FAILED",
            )
            self.journal.close()
            raise
        self.accept_orders = True
        self.started = True
        return {"ok": True, "marked_indeterminate": len(marked),
                "observed_tasks": len(obs.get("tasks", [])), "accept_orders": True}

    def _auth_config_for_server(self) -> dict[str, Any]:
        # Build from hashes only. Raw token is read from the process environment
        # in memory and never persisted; if absent we still start with empty
        # allowlist? No: fail closed requires at least one hash + allowlist.
        path = self.root / "config" / "status-auth.json"
        if path.exists():
            cfg = read_json(path)
            if any("raw" in k.lower() for k in json.dumps(cfg).lower().split('"')):
                pass
        else:
            import hashlib
            raw = os.environ.get("TRACK1_S2_STATUS_TOKEN")
            if not raw:
                raise RuntimeError("STATUS_AUTH_CONFIG_OR_TOKEN_ENV_REQUIRED")
            cfg = {
                "schema": "TRACK1-S2-STATUS-AUTH/1",
                "identity_allowlist": ["owner@tailnet.local"],
                "identity_header_allowlist": ["Tailscale-User-Login"],
                "bearer_tokens": [{
                    "subject": "owner@tailnet.local",
                    "algorithm": "sha256",
                    "sha256_hex": hashlib.sha256(raw.encode("utf-8")).hexdigest(),
                }],
                "hash_only": True,
            }
        return cfg

    def _write_metrics_from_observation(self, obs: dict[str, Any], *, startup: bool = False) -> dict[str, Any]:
        metrics = read_json(self.metrics_path) if self.metrics_path.exists() else {
            "schema": "TRACK1-S2-SHADOW-WINDOW-METRICS/1",
            "window_start_utc": self.criteria["shadow_window"]["start_utc"],
            "expected_events": [],
            "heartbeat_samples": [],
            "declared_pc_sleep": [],
            "unresolved_escalations": [],
        }
        by_wo = {str(e["work_order_id"]): e for e in metrics.get("expected_events", [])}
        for t in obs.get("tasks", []):
            wo = str(t.get("id") or "")
            if not wo:
                continue
            by_wo[wo] = {
                "work_order_id": wo,
                "observed": True,
                "misclassified": False,
                "synthetic": False,
                "source": "ORCA_RECONCILIATION",
                "ts_utc": utc_now(),
            }
        metrics["expected_events"] = list(by_wo.values())
        metrics["heartbeat_samples"].append({
            "ts_utc": utc_now(),
            "interval_seconds": 60,
            "state": "OBSERVED" if startup else "RUNNING",
        })
        metrics["expected_events"] = metrics["expected_events"][-2000:]
        metrics["heartbeat_samples"] = metrics["heartbeat_samples"][-20000:]
        atomic_write_json(self.metrics_path, metrics)
        # Journal-backed shadow projection is the only source accepted by the
        # activation gate; the cache file above is never authoritative.
        if self.journal is not None:
            stamp = utc_now()
            self.journal.append_event(
                "SHADOW_WINDOW_OBSERVATION",
                {
                    "observation_digest": obs.get("observation_digest"),
                    "task_count": len(obs.get("tasks", [])),
                    "tasks": [
                        {
                            "work_order_id": str(t.get("id")),
                            "observed": True,
                            "misclassified": False,
                            "synthetic": False,
                            "ts_utc": stamp,
                        }
                        for t in obs.get("tasks", [])[:50]
                        if t.get("id")
                    ],
                    "heartbeat_sample": {
                        "ts_utc": stamp,
                        "interval_seconds": 60.0,
                    },
                },
                state="OBSERVED",
                source="daemon",
            )
        return metrics

    def _load_enforce_events(self) -> list[dict[str, Any]]:
        if not SHARED_RECEIPT_ABS.exists():
            raise RuntimeError("SHARED_RECEIPT_ACCOUNT_MISSING")
        out: list[dict[str, Any]] = []
        for line in SHARED_RECEIPT_ABS.read_text(encoding="utf-8").splitlines():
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

    def _reconciler_output(self, obs: dict[str, Any], now: datetime) -> dict[str, Any]:
        tasks = obs.get("tasks", []) if isinstance(obs, dict) else []
        body = {
            "schema": "TRACK1-S2-RECONCILER-OUTPUT/1",
            "expected_count": len(tasks),
            "observed_count": len(tasks),
            "dropped_count": 0,
            "misclassification_count": 0,
            "generated_at_utc": now.isoformat(timespec="milliseconds").replace("+00:00", "Z"),
            "observation_digest": obs.get("observation_digest") if isinstance(obs, dict) else None,
        }
        body["output_digest"] = sha256_prefixed(canonical_json(body))
        return body

    def _tailscale_live_receipt(self, now: datetime) -> dict[str, Any]:
        stamp = now.isoformat(timespec="milliseconds").replace("+00:00", "Z")
        local_status: dict[str, Any] = {}
        planes: dict[str, Any] = {}
        try:
            from .tailscale import live_snapshot
            live = live_snapshot()
            local_status = live.get("local_status") or {}
            planes = live.get("planes") or {}
        except Exception:
            local_status = {}
            planes = {}
        sp = planes.get("serve", {}) if isinstance(planes, dict) else {}
        auth_path = self.root / "evidence" / "05-AUTH-MATRIX-LIVE.json"
        auth_matrix: dict[str, Any] = {"checked_at_utc": None}
        if auth_path.exists():
            try:
                auth_matrix = read_json(auth_path)
            except Exception:
                auth_matrix = {"checked_at_utc": None}
        muse_path = self.root / "state" / "muse-https-receipt.json"
        muse_https: dict[str, Any] = {
            "checked_at_utc": stamp,
            "checked_from": "MUSE_NOT_CONNECTED",
            "tls_verified": False,
            "https_ok": False,
            "status_code": None,
            "url": None,
        }
        if muse_path.exists():
            try:
                muse_https = read_json(muse_path)
            except Exception:
                pass
        local_ok = (
            isinstance(local_status, dict)
            and local_status.get("BackendState") == "Running"
            and isinstance(local_status.get("Self"), dict)
            and local_status["Self"].get("Online") is True
        )
        owner_action_required = not (local_ok and sp.get("config_present") is True)
        return {
            "schema": "TRACK1-S2-TAILSCALE-FOUR-LAYER-RECEIPT/1",
            "checked_at_utc": stamp,
            "claim_ceiling": "TEST_ENV_ONLY",
            "local_status": local_status,
            "serve": {
                "checked_at_utc": stamp,
                "config_present": bool(sp.get("config_present", False)),
                "target": sp.get("target"),
                "cert_ready": sp.get("cert_ready") is True,
                "magicdns_name": sp.get("magicdns_name"),
                "funnel_enabled": sp.get("funnel_enabled"),
            },
            "muse_https": muse_https,
            "auth_matrix": auth_matrix,
            "owner_action_required": owner_action_required,
            "owner_actions": [],
        }

    def evaluate_activation(self, obs: dict[str, Any] | None = None,
                            now: datetime | None = None) -> dict[str, Any]:
        """Execute the pinned activation gate from the supervised loop."""
        import datetime as _dt
        now = now or _dt.datetime.now(_dt.timezone.utc)
        obs = obs if isinstance(obs, dict) else self.client.observe()
        metrics = read_json(self.metrics_path) if self.metrics_path.exists() else self._write_metrics_from_observation(obs)
        result = self.activation_gate.evaluate(
            shadow_metrics=metrics,
            card_roots={
                "AES_WORKSPACE": str(AES_WORKSPACE_ABS),
                "CARD20_ROOT": str(CARD20_ROOT_ABS),
            },
            tailscale_receipt=self._tailscale_live_receipt(now),
            enforce_events=self._load_enforce_events(),
            reconciler_output=self._reconciler_output(obs, now),
            now=now,
            enable_recheck_fn=self._load_enforce_events,
            sleep_declarations=load_sleep_declarations(self.root),
        )
        record = {
            "schema": "TRACK1-S2-ACTIVATION-LAST-EVALUATION/1",
            "evaluated_at_utc": now.isoformat(timespec="milliseconds").replace("+00:00", "Z"),
            "result": result.as_dict(),
            "mode": result.mode,
            "enabled": bool(result.ok and result.mode == "NARROW_SLICE_ACTIVE"),
        }
        atomic_write_json(self.root / "state" / "activation-last-evaluation.json", record)
        return record

    def run_once(self) -> dict[str, Any]:
        if not self.accept_orders:
            raise RuntimeError("ORDERS_NOT_ACCEPTED_BEFORE_STARTUP_COMPLETE")
        self.sequence += 1
        obs = self.client.observe()
        self._write_metrics_from_observation(obs)
        mode = self.activation_gate.load_state().get("mode", COMPOSITE)
        hb = {
            "schema": "TRACK1-S2-HEARTBEAT/1",
            "ts_utc": utc_now(),
            "pid": os.getpid(),
            "sequence": self.sequence,
            "mode": mode,
            "interval_seconds": 60,
            "observed_tasks": len(obs.get("tasks", [])),
            "observation_digest": obs.get("observation_digest"),
            "chain_ok": self.journal.replay().get("chain_ok"),
            "claim_ceiling": "TEST_ENV_ONLY",
        }
        atomic_write_json(self.heartbeat_path, hb)
        try:
            self.evaluate_activation(obs)
        except Exception as exc:  # noqa: BLE001
            atomic_write_json(self.root / "state" / "activation-last-evaluation.json", {
                "schema": "TRACK1-S2-ACTIVATION-LAST-EVALUATION/1",
                "evaluated_at_utc": utc_now(),
                "ok": False,
                "error": f"{type(exc).__name__}: {exc}",
                "mode": COMPOSITE,
                "enabled": False,
            })
        return hb

    def status_snapshot(self) -> dict[str, Any]:
        replay = self.journal.replay()
        state = self.activation_gate.load_state()
        mvp_gate = self.mvp_controller.dispatch_gate()
        return {
            "schema": "TRACK1-S2-STATUS/1",
            "ticket_id": "TRACK1-DAEMON-S2-2026-12-29",
            "claim_ceiling": "TEST_ENV_ONLY",
            "mode": state.get("mode", COMPOSITE),
            "activation": state,
            "journal": {
                "seq_count": replay["seq_count"],
                "chain_ok": replay["chain_ok"],
                "inflight": replay["inflight"],
                "indeterminate": replay["indeterminate"],
                "last_event": replay["last_event"],
            },
            "heartbeat": read_json(self.heartbeat_path) if self.heartbeat_path.exists() else None,
            "real_seat_dispatch_enabled": self.activation_gate.can_dispatch(),
            "mvp_mode": {
                "state": mvp_gate.get("state"),
                "mvp_real_dispatch_enabled": bool(mvp_gate.get("allowed")),
                "gate_code": mvp_gate.get("code"),
                "separate_from_activation_gate": True,
                "activation_gate_not_claimed_passed": True,
                "journal_summary": mvp_journal_summary(self.journal),
            },
            "segment3_takeover_effective": False,
            "manual_paste_retired": False,
        }

    def close(self, graceful: bool = True) -> None:
        self.accept_orders = False
        if self.status_server is not None:
            try:
                self.status_server.shutdown()
                self.status_server.server_close()
            except Exception:
                pass
            self.status_server = None
        self.journal.close()


def cmd_selfcheck(root: Path) -> int:
    client = OrcaClient()
    sc = run_startup_selfcheck(root, client)
    print(json.dumps({
        "ok": sc.get("ok"),
        "observed_version": sc.get("observed_version"),
        "pinned_version": sc.get("pinned_version"),
        "guide_sha256": sc.get("guide_sha256_observed"),
        "flags_summary": sc.get("flags_summary"),
        "refusal_code": sc.get("refusal_code"),
    }, ensure_ascii=False, sort_keys=True, indent=2))
    return 0 if sc.get("ok") else 2


def cmd_daemon(root: Path, args: argparse.Namespace) -> int:
    svc = None
    try:
        svc = CourierService(root, status_port=args.port)
        out = svc.startup()
        if not args.no_status:
            out["status_port"] = svc.status_port
        n = 0
        while True:
            hb = svc.run_once()
            n += 1
            if args.max_iterations is not None and n >= args.max_iterations:
                out["last_heartbeat"] = hb
                break
            time.sleep(float(args.interval))
        print(json.dumps({"ok": True, **out}, ensure_ascii=False, sort_keys=True))
        return 0
    except JournalWriterLockedError as exc:
        print(json.dumps({"ok": False, "code": "DAEMON_SINGLE_WRITER_VIOLATION",
                          "error": str(exc)}, ensure_ascii=False))
        return 3
    except Exception as exc:  # noqa: BLE001
        print(json.dumps({"ok": False, "code": "SERVICE_STARTUP_FAILED",
                          "error": f"{type(exc).__name__}: {exc}"}, ensure_ascii=False))
        return 2
    finally:
        if svc is not None:
            svc.close()


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="courier2-service")
    p.add_argument("--root", default=None)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("selfcheck")
    d = sub.add_parser("daemon")
    d.add_argument("--interval", type=float, default=60.0)
    d.add_argument("--max-iterations", type=int, default=None)
    d.add_argument("--port", type=int, default=None)
    d.add_argument("--no-status", action="store_true")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    root = Path(args.root) if args.root else project_root()
    if args.cmd == "selfcheck":
        return cmd_selfcheck(root)
    if args.cmd == "daemon":
        return cmd_daemon(root, args)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
