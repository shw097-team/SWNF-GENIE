from __future__ import annotations

import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ORCA = r"C:\Users\user\AppData\Local\Programs\orca\resources\bin\orca.exe"
TAILSCALE = r"C:\Program Files\Tailscale\tailscale.exe"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def run(args: list[str], timeout: int = 40) -> dict:
    try:
        p = subprocess.run(args, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=timeout)
        return {"args": args, "exit_code": p.returncode,
                "stdout": p.stdout, "stderr": p.stderr}
    except Exception as exc:  # noqa: BLE001
        return {"args": args, "exit_code": None, "stdout": "", "stderr": f"{type(exc).__name__}: {exc}"}


def parse_or_raw(obj: dict):
    try:
        return json.loads(obj["stdout"])
    except Exception:
        return None


def main() -> int:
    invocations = {}
    invocations["orca_version"] = run([ORCA, "--version"])
    invocations["orca_status"] = run([ORCA, "status", "--json"])
    invocations["orca_guide"] = run([ORCA, "skills", "get", "orchestration"])
    invocations["orca_run_list"] = run([ORCA, "orchestration", "run-list", "--environment", "local", "--json"])
    invocations["orca_worker_list"] = run([ORCA, "orchestration", "worker-list", "--environment", "local", "--json"])
    invocations["orca_terminal_list"] = run([ORCA, "terminal", "list", "--json"])
    run_list_obj = parse_or_raw(invocations["orca_run_list"]) or {}
    task_rows = {}
    for run_row in (run_list_obj.get("result", {}) or {}).get("runs", []):
        if run_row.get("legacy"):
            continue
        rid = run_row.get("id")
        if rid:
            task_rows[rid] = run([
                ORCA, "orchestration", "task-list", "--environment", "local",
                "--run", rid, "--json",
            ])
    invocations["orca_tasks"] = task_rows
    invocations["tailscale_version"] = run([TAILSCALE, "version"])
    invocations["tailscale_status"] = run([TAILSCALE, "status", "--json"])
    invocations["tailscale_serve_status"] = run([TAILSCALE, "serve", "status"])

    guide_text = invocations["orca_guide"].get("stdout", "")
    out = {
        "schema": "TRACK1-S2-LIVE-ENV-SNAPSHOT/1",
        "ticket_id": "TRACK1-DAEMON-S2-2026-12-29",
        "generated_at_utc": utc_now(),
        "claim_ceiling": "TEST_ENV_ONLY",
        "host_authenticity_verified": False,
        "mutations_performed": 0,
        "orca_version": invocations["orca_version"].get("stdout", "").strip(),
        "orca_guide_sha256": "sha256:" + hashlib.sha256(guide_text.encode("utf-8")).hexdigest()
        if guide_text else None,
        "orca_status": parse_or_raw(invocations["orca_status"]),
        "orca_run_list": parse_or_raw(invocations["orca_run_list"]),
        "orca_worker_list": parse_or_raw(invocations["orca_worker_list"]),
        "orca_terminal_list": parse_or_raw(invocations["orca_terminal_list"]),
        "orca_tasks": {k: parse_or_raw(v) for k, v in task_rows.items()},
        "tailscale_status": parse_or_raw(invocations["tailscale_status"]),
        "tailscale_status_exit": invocations["tailscale_status"].get("exit_code"),
        "tailscale_status_stderr": invocations["tailscale_status"].get("stderr"),
        "tailscale_serve_status_text": invocations["tailscale_serve_status"].get("stdout", ""),
        "tailscale_serve_status_exit": invocations["tailscale_serve_status"].get("exit_code"),
        "tailscale_serve_status_stderr": invocations["tailscale_serve_status"].get("stderr"),
    }
    p = ROOT / "evidence" / "05-LIVE-ENVIRONMENT-SNAPSHOT.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(out, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                 encoding="utf-8")
    print(json.dumps({
        "ok": True,
        "orca_version": out["orca_version"],
        "orca_guide_sha256": out["orca_guide_sha256"],
        "tailscale_backend_state": (out["tailscale_status"] or {}).get("BackendState")
        if isinstance(out["tailscale_status"], dict) else None,
        "tailscale_serve_text": out["tailscale_serve_status_text"].strip(),
        "path": str(p),
    }, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
