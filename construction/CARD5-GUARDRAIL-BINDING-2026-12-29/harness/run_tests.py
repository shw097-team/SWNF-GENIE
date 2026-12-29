from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "implementation"))
from card5enforce.util import digest_obj, now_utc, write_json  # noqa: E402


def main() -> int:
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONUTF8"] = "1"
    cmd = [sys.executable, "-B", "-m", "unittest", "discover",
           "-s", str(ROOT / "tests"), "-p", "test_*.py", "-v"]
    res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                         errors="replace", env=env, cwd=str(ROOT), timeout=180)
    log = ROOT / "evidence" / "acceptance" / "UNIT-TESTS.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text(res.stdout + "\n--- STDERR ---\n" + res.stderr, encoding="utf-8")
    text = res.stdout + "\n" + res.stderr
    ran = None
    for line in text.splitlines():
        if line.startswith("Ran ") and " tests " in line:
            try:
                ran = int(line.split()[1])
            except Exception:
                pass
    out = {
        "schema": "CARD5_UNIT_TEST_RESULT/1",
        "command": cmd,
        "cwd": str(ROOT),
        "exit_code": res.returncode,
        "tests_run": ran,
        "ok": res.returncode == 0 and (ran or 0) >= 16,
        "claim_ceiling": "TEST_ENV_ONLY",
        "generated_at_utc": now_utc(),
        "log_ref": "evidence/acceptance/UNIT-TESTS.log",
    }
    out["digest"] = digest_obj(out)
    write_json(ROOT / "evidence" / "acceptance" / "UNIT-TEST-RESULT.json", out)
    print(json.dumps({"ok": out["ok"], "tests_run": ran, "exit_code": res.returncode}, ensure_ascii=False))
    return 0 if out["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
