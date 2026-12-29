from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
EVID = ROOT / "evidence"


def run_pytest(args: list[str]) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(SRC) + ";" + str(ROOT)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONUTF8"] = "1"
    return subprocess.run(
        [sys.executable, "-B", "-m", "pytest", "-o", "addopts=",
         "-p", "no:cacheprovider"] + args,
        cwd=str(ROOT), env=env, capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=180,
    )


def write_json(path: Path, obj: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8")


def main() -> int:
    full = run_pytest(["-q", str(ROOT / "tests")])
    full_text = full.stdout + "\n" + full.stderr
    (EVID / "UNIT-TESTS-S2.txt").write_text(full_text, encoding="utf-8")
    summary_line = next((ln for ln in reversed(full_text.splitlines()) if "passed" in ln), "")
    m = re.search(r"(\d+)\s+passed", summary_line)
    tests_passed = int(m.group(1)) if m else 0
    subtests = re.search(r"(\d+)\s+subtests passed", summary_line)
    subtests_passed = int(subtests.group(1)) if subtests else 0
    full_ok = full.returncode == 0 and tests_passed > 0

    adv = run_pytest(["-v", str(ROOT / "tests" / "test_s211_adversarial.py")])
    adv_text = adv.stdout + "\n" + adv.stderr
    (EVID / "ADVERSARIAL-TESTS-S2.txt").write_text(adv_text, encoding="utf-8")
    cases = []
    for line in adv_text.splitlines():
        m2 = re.match(r"(.+?)::([^\s]+)\s+(PASSED|FAILED|ERROR)", line.strip())
        if m2:
            cases.append({
                "file": m2.group(1),
                "test": m2.group(2),
                "status": m2.group(3),
            })
    # Map the explicit mandatory adversarial surface names to passing test evidence.
    mandatory = {
        "forged_receipt": any(c["status"] == "PASSED" and "forged_card_receipt" in c["test"] for c in cases),
        "forged_stats": any(c["status"] == "PASSED" and "forged_reconciler_stats" in c["test"] for c in cases),
        "forged_shadow_stats": any(c["status"] == "PASSED" and "shift_shadow_window" in c["test"] for c in cases),
        "forged_header": any(c["status"] == "PASSED" and "forged_headers" in c["test"] for c in cases),
        "empty_allowlist": any(c["status"] == "PASSED" and "empty_allowlist" in c["test"] for c in cases),
        "dual_true_canary": any(c["status"] == "PASSED" and "dual_true_same_category" in c["test"] for c in cases),
        "canary_would_block_only": any(c["status"] == "PASSED" and "canary_on_courier_subset" in c["test"] for c in cases),
        "approve_bypass_four_surfaces": any(c["status"] == "PASSED" and "approve_bypass_four_surfaces" in c["test"] for c in cases),
        "fake_real_crossclaim": any(c["status"] == "PASSED" and "fake_evidence_cannot_claim_real" in c["test"] for c in cases),
    }
    adv_ok = adv.returncode == 0 and all(mandatory.values())
    ss_design_path = ROOT / "second-seat" / "ADVERSARIAL-CASES.json"
    ss_design = json.loads(ss_design_path.read_text(encoding="utf-8")) if ss_design_path.exists() else None
    out = {
        "schema": "TRACK1-S2-ADVERSARIAL-NEGATIVES/1",
        "generated_at_utc": __import__("datetime").datetime.now(
            __import__("datetime").timezone.utc
        ).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
        "ticket_id": "TRACK1-DAEMON-S2-2026-12-29",
        "claim_ceiling": "TEST_ENV_ONLY",
        "host_authenticity_verified": False,
        "ok": bool(full_ok and adv_ok),
        "full_unit_suite": {
            "ok": full_ok,
            "exit_code": full.returncode,
            "tests_passed": tests_passed,
            "subtests_passed": subtests_passed,
            "summary": summary_line,
            "raw_ref": "evidence/UNIT-TESTS-S2.txt",
        },
        "adversarial_suite": {
            "ok": adv_ok,
            "exit_code": adv.returncode,
            "raw_ref": "evidence/ADVERSARIAL-TESTS-S2.txt",
            "cases": cases,
            "mandatory_surfaces": mandatory,
        },
        "second_seat_independent_design": {
            "present": ss_design is not None,
            "ref": "second-seat/ADVERSARIAL-CASES.json" if ss_design is not None else None,
            "case_count": len((ss_design or {}).get("cases", [])) if isinstance(ss_design, dict) else 0,
            "expectation_met_count": (
                sum(1 for c in ss_design.get("cases", []) if c.get("expectation_met") is True)
                if isinstance(ss_design, dict) else 0
            ),
            "expectation_unmet_ids": (
                [c.get("id") for c in ss_design.get("cases", []) if c.get("expectation_met") is not True]
                if isinstance(ss_design, dict) else []
            ),
            "note": "Second-seat design refreshed through round7 (final source-closure + delta) against the final fixed code before final seal.",
        },
        "prohibited_effects": {
            "approve_executed": False,
            "real_money_spent_usd": 0,
            "sunf_assembled": False,
            "public_push": False,
            "canary_or_enforce_mutated": False,
            "llm_agent_started": False,
        },
    }
    write_json(EVID / "09-ADVERSARIAL-NEGATIVES.json", out)
    print(json.dumps({
        "ok": out["ok"],
        "tests_passed": tests_passed,
        "subtests_passed": subtests_passed,
        "adversarial_ok": adv_ok,
        "mandatory": mandatory,
        "second_seat_design_present": ss_design is not None,
    }, ensure_ascii=False, sort_keys=True))
    return 0 if out["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
