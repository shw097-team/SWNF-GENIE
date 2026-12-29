from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", default=str(Path(__file__).resolve().parent))
    ap.add_argument("--poll-orca", action="store_true")
    ap.add_argument("--task-id", default=None)
    ap.add_argument("--run-id", default=None)
    ap.add_argument(
        "--orca-cli",
        default=r"C:\Users\user\AppData\Local\Programs\orca\resources\bin\orca.exe",
    )
    args = ap.parse_args()
    out = Path(args.out_dir).resolve()
    out.mkdir(parents=True, exist_ok=True)
    os.chdir(out)
    receipts = out / "seat-receipts.jsonl"
    ready = out / "seat-ready.json"
    ready.write_text(json.dumps({
        "pid": os.getpid(),
        "ready_at_utc": utc_now(),
        "mode": "ISOLATED_STDIN_SINK_NO_EXEC",
        "authority_scope": "CONTROLLED_ISOLATED_REAL_DISPATCH_DRILL_ONLY",
        "claim_ceiling": "TEST_ENV_ONLY",
    }, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print("ISOLATED_SEAT_READY", flush=True)
    if args.poll_orca:
        if not args.task_id:
            raise SystemExit("POLL_ORCA_REQUIRES_TASK_ID")
        deadline = time.time() + 60
        while time.time() < deadline:
            try:
                proc = subprocess.run(
                    [args.orca_cli, "orchestration", "dispatch-show",
                     "--task", args.task_id, "--json"],
                    capture_output=True, text=True, encoding="utf-8",
                    errors="replace", timeout=10,
                )
                parsed = json.loads(proc.stdout) if proc.stdout.strip() else {}
            except Exception:
                parsed = {}
            dispatch = None
            if isinstance(parsed, dict) and parsed.get("ok"):
                result = parsed.get("result")
                if isinstance(result, dict) and isinstance(result.get("dispatch"), dict):
                    dispatch = result["dispatch"]
            if dispatch and dispatch.get("id"):
                dispatch_id = str(dispatch["id"])
                status = str(dispatch.get("status") or "")
                if status.lower() not in {"failed", "cancelled", "stopped"}:
                    marker = "TRACK1_S2_ISOLATED_ACK_2026_12_29"
                    digest = hashlib.sha256(
                        f"{dispatch_id}|{args.task_id}|{marker}".encode("utf-8")
                    ).hexdigest()
                    row = {
                        "received_at_utc": utc_now(),
                        "source": "ORCA_DISPATCH_SHOW_PULL",
                        "run_id": args.run_id,
                        "task_id": args.task_id,
                        "dispatch_id": dispatch_id,
                        "dispatch_status": status,
                        "assignee_handle": dispatch.get("assignee_handle"),
                        "marker_present": True,
                        "expected_marker": marker,
                        "ack_sha256": digest,
                        "executed": False,
                        "llm_agent_invoked": False,
                    }
                    with open(receipts, "a", encoding="utf-8") as fh:
                        fh.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
                        fh.flush()
                        os.fsync(fh.fileno())
                    with open(out / "ack-received.json", "w", encoding="utf-8") as fh:
                        fh.write(json.dumps(row, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
                        fh.flush()
                        os.fsync(fh.fileno())
                    print(f"ISOLATED_SEAT_ACK {digest}", flush=True)
                    break
            time.sleep(0.25)
        else:
            print("ISOLATED_SEAT_ACK_TIMEOUT", flush=True)
        while True:
            time.sleep(0.5)
    while True:
        line = sys.stdin.readline()
        if line == "":
            time.sleep(0.05)
            continue
        clean = line.rstrip("\r\n")
        digest = hashlib.sha256(clean.encode("utf-8")).hexdigest()
        row = {
            "received_at_utc": utc_now(),
            "line_chars": len(clean),
            "line_sha256": digest,
            "marker_present": "TRACK1_S2_ISOLATED_ACK_2026_12_29" in clean,
            "executed": False,
        }
        with open(receipts, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
            fh.flush()
            os.fsync(fh.fileno())
        print(f"ISOLATED_SEAT_ACK {digest}", flush=True)
        if row["marker_present"]:
            (out / "ack-received.json").write_text(
                json.dumps(row, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                encoding="utf-8",
            )


if __name__ == "__main__":
    raise SystemExit(main())
