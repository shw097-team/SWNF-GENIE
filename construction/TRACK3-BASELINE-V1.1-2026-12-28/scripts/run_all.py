"""Harness entry point for recomputable reconciliation checks.

The ordering is deliberate: curation/build steps produce the evidence that
later gates consume, and 12_baseline_metadata.py runs last so provenance hashes
are snapshots of the frozen scripts.  Finalize/seal/receipt/report steps are
post-second-seat and are intentionally not run by this harness.
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ORDER = [
    "04_curate_v11.py",
    "checker_v11.py",
    "08_name_dynamics.py",
    "06_conflict_search.py",
    "07_contract_alignment.py",
    "10_governance_tables.py",
    "11_build_baseline_doc.py",
    "09_drift_enforcement.py",
    "10_governance_tables.py",
    "11_build_baseline_doc.py",
    "15_residual_sync.py",
    "13_source_acl.py",
    "12_baseline_metadata.py",
]

def main():
    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    for name in ORDER:
        path = os.path.join(ROOT, "scripts", name)
        print(f"[run_all] {name}", flush=True)
        subprocess.run([sys.executable, "-B", path], check=True, env=env)
    print("[run_all] OK", flush=True)

if __name__ == "__main__":
    main()
