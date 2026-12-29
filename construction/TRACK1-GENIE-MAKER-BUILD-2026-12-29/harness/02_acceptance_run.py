"""Run 36 acceptance tests via real pytest entry and write executed receipts."""

from __future__ import annotations
import csv, os, re, subprocess, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import *  # noqa
from geniefull.receipts import build_executed_receipt

def main():
    env = dict(os.environ)
    env["PYTHONPATH"] = str(IMPL)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONUTF8"] = "1"
    cmd = [sys.executable, "-B", "-m", "pytest", "-v", "-o", "addopts=", "-p", "no:cacheprovider", "tests/test_full_acceptance.py"]
    cp = subprocess.run(cmd, cwd=str(TICKET), env=env, capture_output=True)
    raw_out = cp.stdout.decode("utf-8", errors="replace")
    raw_err = cp.stderr.decode("utf-8", errors="replace")
    out_dir = TICKET / "evidence" / "acceptance"
    out_dir.mkdir(parents=True, exist_ok=True)
    # write exact bytes so the recorded sha256 equals a direct file hash (no newline translation)
    (out_dir / "PYTEST-RAW.stdout.txt").write_bytes(cp.stdout)
    (out_dir / "PYTEST-RAW.stderr.txt").write_bytes(cp.stderr)
    outcomes = {}
    for m in re.finditer(r"(tests/test_full_acceptance\.py::test_acc_(\d+)_[a-z0-9_]+)\s+(PASSED|FAILED|ERROR|SKIPPED)", raw_out):
        outcomes[int(m.group(2))] = (m.group(1), m.group(3))
    subj = subject_digest()
    write_text(TICKET / "state" / "subject-digest.txt", subj + "\n")
    passed = 0
    rows_pre = list(csv.DictReader((TICKET / "AMBP" / "ACCEPTANCE-CASES.tsv").open(encoding="utf-8"), delimiter="\t"))
    total_cases = len(rows_pre)
    for n in range(1, total_cases + 1):
        nodeid, outcome = outcomes.get(n, ("tests/test_full_acceptance.py::test_acc_%02d_UNKNOWN" % n, "NOT_RUN"))
        ok = outcome == "PASSED"
        passed += int(ok)
        # each receipt binds the full raw stdout hash + this test's outcome
        rec = build_executed_receipt(
            case_id=f"ACC-{n:02d}",
            command=cmd,
            cwd=str(TICKET),
            exit_code=0 if ok else 1,
            raw_stdout=raw_out,
            raw_stderr=raw_err,
            observed_outcome={"ok": ok, "outcome": outcome, "test_nodeid": nodeid},
            verifier="track1-harness/02_acceptance_run",
            subject_digest=subj,
        )
        write_json(out_dir / f"ACC-{n:02d}.json", rec)
    # update ACCEPTANCE-CASES.tsv
    p = TICKET / "AMBP" / "ACCEPTANCE-CASES.tsv"
    rows = list(csv.DictReader(p.open(encoding="utf-8"), delimiter="\t"))
    for r in rows:
        n = int(r["acceptance_id"].split("-")[1])
        nodeid, outcome = outcomes.get(n, ("", "NOT_RUN"))
        r["executed"] = "TRUE"
        r["verdict"] = "PASS" if outcome == "PASSED" else outcome
        r["subject_digest"] = subj
    with p.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()), delimiter="\t")
        w.writeheader(); w.writerows(rows)
    summary = {
        "schema": "TRACK1-ACCEPTANCE-SUMMARY/1",
        "command": cmd, "cwd": str(TICKET), "exit_code": cp.returncode,
        "tests_total": total_cases, "tests_passed": passed, "tests_failed": total_cases - passed,
        "raw_stdout_sha256": sha256_text(raw_out), "raw_stderr_sha256": sha256_text(raw_err),
        "subject_digest": subj, "claim_ceiling": "TEST_ENV_ONLY",
    }
    write_json(out_dir / "SUMMARY.json", summary)
    print(json.dumps(summary, ensure_ascii=False))
    if passed != total_cases or cp.returncode != 0:
        print(raw_out[-3000:])
        sys.exit(1)

if __name__ == "__main__":
    main()
