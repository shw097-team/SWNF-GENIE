from __future__ import annotations

import argparse
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--interval", type=float, default=0.25)
    args = ap.parse_args()
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    while True:
        ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        rec = {
            "watcher_id": "W-DRILL-KILL-TEST",
            "heartbeat_at_utc": ts,
            "pid": os.getpid(),
            "status": "OK",
            "work_performed": True,
            "denominator_current": 116,
            "subject_digest": "sha256:" + "d" * 64,
            "criterion_digest": "sha256:" + "c" * 64,
        }
        out.write_text(json.dumps(rec, ensure_ascii=False, sort_keys=True), encoding="utf-8")
        time.sleep(args.interval)


if __name__ == "__main__":
    raise SystemExit(main())
