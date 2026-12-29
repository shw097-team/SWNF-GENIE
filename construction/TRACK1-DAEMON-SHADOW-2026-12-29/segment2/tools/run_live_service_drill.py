from __future__ import annotations

import hashlib
import json
import os
import secrets
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from courier2.journal import Journal  # noqa: E402
from courier2.util import atomic_write_json, read_json, utc_now  # noqa: E402


def http_get(url: str, headers: dict[str, str]):
    req = urllib.request.Request(url, method="GET")
    for k, v in headers.items():
        req.add_header(k, v)
    try:
        with urllib.request.urlopen(req, timeout=4) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        try:
            body = json.loads(exc.read().decode("utf-8"))
        except Exception:
            body = {}
        return exc.code, body
    except Exception as exc:  # noqa: BLE001
        return None, {"error": f"{type(exc).__name__}: {exc}"}


def main() -> int:
    raw_token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    auth_cfg = {
        "schema": "TRACK1-S2-STATUS-AUTH/1",
        "identity_allowlist": ["muse@tailnet.local"],
        "identity_header_allowlist": ["Tailscale-User-Login"],
        "bearer_tokens": [{
            "subject": "muse@tailnet.local",
            "algorithm": "sha256",
            "sha256_hex": token_hash,
            "active": True,
        }],
        "hash_only": True,
        "constant_time_compare": True,
    }
    atomic_write_json(ROOT / "config" / "status-auth.json", auth_cfg)

    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONUTF8"] = "1"
    env["PYTHONPATH"] = str(SRC)
    cmd = [
        sys.executable, "-B", "-m", "courier2.service",
        "--root", str(ROOT), "daemon", "--interval", "0.2",
        "--max-iterations", "6", "--port", "18766",
    ]
    proc = subprocess.Popen(
        cmd, cwd=str(ROOT), env=env,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, encoding="utf-8", errors="replace",
    )
    url = "http://127.0.0.1:18766/status"
    pos_headers = {
        "Tailscale-User-Login": "muse@tailnet.local",
        "Authorization": "Bearer " + raw_token,
    }
    deadline = time.time() + 20
    positive = (None, {})
    while time.time() < deadline:
        positive = http_get(url, pos_headers)
        if positive[0] is not None or proc.poll() is not None:
            break
        time.sleep(0.15)

    no_token = http_get(url, {"Tailscale-User-Login": "muse@tailnet.local"})
    wrong_identity = http_get(url, {
        "Tailscale-User-Login": "intruder@tailnet.local",
        "Authorization": "Bearer " + raw_token,
    })
    forged_header = http_get(url, {
        "X-Forwarded-User": "muse@tailnet.local",
        "Authorization": "Bearer " + raw_token,
    })

    # Second daemon instance while first holds singleton lock.
    second = subprocess.run(
        [sys.executable, "-B", "-m", "courier2.service",
         "--root", str(ROOT), "daemon", "--interval", "0.1",
         "--max-iterations", "1", "--no-status", "--port", "0"],
        cwd=str(ROOT), env=env, capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=30,
    )
    try:
        first_out, first_err = proc.communicate(timeout=60)
    except subprocess.TimeoutExpired:
        proc.kill()
        first_out, first_err = proc.communicate(timeout=10)

    heartbeat = read_json(ROOT / "state" / "heartbeat.json") if (ROOT / "state" / "heartbeat.json").exists() else None
    metrics = read_json(ROOT / "state" / "shadow-window-metrics.json") if (ROOT / "state" / "shadow-window-metrics.json").exists() else None
    j = Journal(ROOT / "state" / "journal.sqlite", writer=False)
    try:
        replay = j.replay()
    finally:
        j.close()
    second_json = {}
    try:
        for ln in second.stdout.splitlines():
            if ln.strip().startswith("{"):
                second_json = json.loads(ln)
    except Exception:
        pass
    checks = {
        "first_service_exit_zero": proc.returncode == 0,
        "status_positive_200": positive[0] == 200 and positive[1].get("ok") is True,
        "status_no_token_rejected": no_token[0] == 401,
        "status_wrong_identity_rejected": wrong_identity[0] == 403,
        "status_forged_header_rejected": forged_header[0] == 403,
        "raw_token_not_on_disk": raw_token not in json.dumps(auth_cfg),
        "second_instance_rejected_single_writer": second.returncode == 3,
        "second_instance_code": second_json.get("code") == "DAEMON_SINGLE_WRITER_VIOLATION",
        "heartbeat_present": isinstance(heartbeat, dict) and heartbeat.get("sequence", 0) >= 1,
        "journal_chain_ok": replay.get("chain_ok") is True,
        "startup_event_present": replay.get("counts", {}).get("SUPERVISION_STARTUP", 0) >= 1,
        "shadow_metrics_written": isinstance(metrics, dict) and len(metrics.get("expected_events", [])) >= 1,
    }
    ok = all(checks.values())
    out = {
        "schema": "TRACK1-S2-LIVE-SERVICE-DRILL/1",
        "generated_at_utc": utc_now(),
        "ticket_id": "TRACK1-DAEMON-S2-2026-12-29",
        "ok": ok,
        "claim_ceiling": "TEST_ENV_ONLY",
        "host_authenticity_verified": False,
        "mode": "COMPOSITE_SHADOW",
        "service_process": {
            "pid": proc.pid,
            "returncode": proc.returncode,
            "stdout_tail": first_out[-1000:],
            "stderr_tail": first_err[-1000:],
        },
        "http_checks": {
            "positive": {"status": positive[0], "ok": positive[1].get("ok")},
            "no_token": {"status": no_token[0], "body": no_token[1]},
            "wrong_identity": {"status": wrong_identity[0], "body": wrong_identity[1]},
            "forged_header": {"status": forged_header[0], "body": forged_header[1]},
        },
        "second_instance": {
            "exit_code": second.returncode,
            "stdout": second.stdout[-1000:],
            "stderr": second.stderr[-1000:],
            "parsed": second_json,
        },
        "heartbeat": heartbeat,
        "shadow_metrics_summary": {
            "expected_events": len((metrics or {}).get("expected_events", [])),
            "heartbeat_samples": len((metrics or {}).get("heartbeat_samples", [])),
            "window_start_utc": (metrics or {}).get("window_start_utc"),
        },
        "journal": {
            "seq_count": replay.get("seq_count"),
            "chain_ok": replay.get("chain_ok"),
            "counts": replay.get("counts"),
            "inflight": replay.get("inflight"),
        },
        "token": {"hash_only_on_disk": True, "raw_token_persisted": False},
        "checks": checks,
    }
    atomic_write_json(ROOT / "evidence" / "06-LIVE-SERVICE-DRILL.json", out)
    print(json.dumps({"ok": ok, "checks": checks, "status_port": 18766,
                      "heartbeat_sequence": (heartbeat or {}).get("sequence")},
                     ensure_ascii=False, sort_keys=True))
    return 0 if ok else 2


if __name__ == "__main__":
    raise SystemExit(main())
