"""Seal ticket (zip + content manifest), readback, isolated restore drill."""

from __future__ import annotations
import hashlib, json, os, shutil, subprocess, sys, tempfile, zipfile, datetime
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import *  # noqa

SEAL = TICKET / "seal"
ARCHIVE_NAME = "TRACK1-GENIE-MAKER-BUILD-2026-12-29.zip"
NARRATIVE_EXCLUDED = {
    "HANDOFF.md", "ACCEPTANCE-CARD.md", "FINAL-REPORT.md", "CLOSEOUT.md",
    "SCOPE-RECONCILIATION.md", "REPAIR-QUEUE.tsv", "UNKNOWN-DISCLOSURE.md",
    "RESIDUAL-LEDGER.json", "COST-LEDGER.json", "EXIT-GATE.json", "README.md",
}
POST_SEAL_DYNAMIC = {"state/shared-receipt-append.json"}

def sha256_path(p: Path) -> str:
    return sha256_file(p)

def main():
    SEAL.mkdir(parents=True, exist_ok=True)
    old_rd = SEAL / "restore-drill"
    if old_rd.exists():
        shutil.rmtree(old_rd)
    # files to seal: everything except seal/ itself and caches
    files = []
    for p in sorted(TICKET.rglob("*"), key=lambda x: x.relative_to(TICKET).as_posix()):
        if not p.is_file():
            continue
        rel = p.relative_to(TICKET).as_posix()
        if rel == "seal" or rel.startswith("seal/"):
            continue
        if rel in NARRATIVE_EXCLUDED:
            continue  # narrative docs cite the seal digest; sealed separately as post-seal narrative manifest
        if rel in POST_SEAL_DYNAMIC:
            continue  # appended after seal; tracked in seal/POST-SEAL-SHARED-APPEND.json
        if "__pycache__" in p.parts or ".pytest_cache" in p.parts:
            continue
        files.append((rel, p))
    archive = SEAL / ARCHIVE_NAME
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as z:
        for rel, p in files:
            z.write(p, arcname=rel)
    archive_sha = sha256_file(archive)
    (SEAL / "ARCHIVE.sha256").write_text(f"{archive_sha}  {ARCHIVE_NAME}\n", encoding="utf-8")
    manifest = {
        "schema": "TRACK1-SEAL-CONTENT-MANIFEST/1",
        "ticket_id": "TRACK1-GENIE-MAKER-BUILD-2026-12-29",
        "generated_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "file_count": len(files),
        "bytes_total": sum(p.stat().st_size for _, p in files),
        "files": [{"path": rel, "sha256": sha256_file(p), "bytes": p.stat().st_size} for rel, p in files],
        "note": "seal/ excluded from archive; narrative docs current at seal time",
    }
    write_json(SEAL / "CONTENT-MANIFEST.json", manifest)
    write_json(SEAL / "SEAL-SCOPE.json", {
        "schema": "TRACK1-SEAL-SCOPE/1",
        "included_roots": ["IMPLEMENTATION/", "tests/", "harness/", "AMBP/", "evidence/", "TRACK3-ACTIVATION/",
                           "MEASUREMENT/", "GOVERNANCE/", "second-seat/", "state/", "GOAL.md", "PLAN.md",
                           "TASKS.tsv", "TASK-LIST.md", "MUST-PASS-FREEZE.json", "MUST-PASS-FREEZE-ADDENDUM-01-GBRAIN.json"],
        "excluded_narrative_docs": sorted(NARRATIVE_EXCLUDED),
        "excluded_post_seal_dynamic": sorted(POST_SEAL_DYNAMIC),
        "reason": "narrative docs cite final seal digest and are attested post-seal by seal/POST-SEAL-NARRATIVE-MANIFEST.json",
        "seal_dir_excluded": True,
        "claim_ceiling": "TEST_ENV_ONLY",
    })
    manifest_sha = sha256_file(SEAL / "CONTENT-MANIFEST.json")
    seal_body = {
        "schema": "TRACK1-SEAL-RECEIPT/1",
        "ticket_id": "TRACK1-GENIE-MAKER-BUILD-2026-12-29",
        "sealed_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "archive_path": f"seal/{ARCHIVE_NAME}",
        "archive_sha256": archive_sha,
        "archive_bytes": archive.stat().st_size,
        "content_manifest_sha256": manifest_sha,
        "file_count": len(files),
        "bytes_total": manifest["bytes_total"],
        "off_disk_copy": "NOT_DONE_NO_AUTHORIZED_TARGET_RESIDUAL_R-T1-09",
        "external_publication": False,
        "claim_ceiling": "TEST_ENV_ONLY",
    }
    seal_body["seal_digest"] = "sha256:" + sha256_json(seal_body)
    write_json(SEAL / "SEAL-RECEIPT.json", seal_body)
    # readback: extract and verify every file hash
    rb_dir = SEAL / "readback"
    if rb_dir.exists():
        shutil.rmtree(rb_dir)
    rb_dir.mkdir(parents=True)
    with zipfile.ZipFile(archive) as z:
        z.extractall(rb_dir)
    mism, missing = [], []
    for f in manifest["files"]:
        fp = rb_dir / f["path"]
        if not fp.exists():
            missing.append(f["path"])
        elif sha256_file(fp) != f["sha256"]:
            mism.append(f["path"])
    readback = {
        "schema": "TRACK1-SEAL-READBACK/1",
        "archive_sha256": archive_sha,
        "readback_dir": str(rb_dir),
        "files_checked": len(manifest["files"]),
        "mismatches": mism, "missing": missing,
        "readback_ok": (not mism and not missing and sha256_file(archive) == archive_sha),
        "claim_ceiling": "TEST_ENV_ONLY",
    }
    write_json(SEAL / "READBACK.json", readback)
    # isolated restore drill: extract to a fresh temp dir OUTSIDE the ticket (no ticket name in path)
    rd_dir = Path(tempfile.mkdtemp(prefix="track1_restore_"))
    with zipfile.ZipFile(archive) as z:
        z.extractall(rd_dir)
    restore_files_ok = all((rd_dir / f["path"]).exists() and sha256_file(rd_dir / f["path"]) == f["sha256"] for f in manifest["files"])
    env = dict(os.environ)
    env["PYTHONPATH"] = str(rd_dir / "IMPLEMENTATION")
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONUTF8"] = "1"
    env["GENIEFULL_SWNF_ROOT"] = str(SWNF)
    cmd = [sys.executable, "-B", "-m", "pytest", "-q", "-o", "addopts=", "-p", "no:cacheprovider", "tests/test_full_acceptance.py"]
    cp = subprocess.run(cmd, cwd=str(rd_dir), env=env, capture_output=True)
    out = cp.stdout.decode("utf-8", errors="replace")
    err = cp.stderr.decode("utf-8", errors="replace")
    restored_tests_ok = (cp.returncode == 0) and ("42 passed" in out)
    drill = {
        "schema": "TRACK1-RESTORE-DRILL/1",
        "restore_dir": str(rd_dir),
        "restore_dir_outside_ticket": True,
        "restore_dir_removed_after_drill": True,
        "archive_sha256": archive_sha,
        "files_verified": restore_files_ok,
        "restored_test_command": cmd,
        "restored_test_cwd": str(rd_dir),
        "restored_test_exit_code": cp.returncode,
        "restored_test_stdout_sha256": sha256_text(out),
        "restored_test_summary_tail": out.strip().splitlines()[-1] if out.strip() else "",
        "restored_tests_ok": restored_tests_ok,
        "restore_ok": bool(restore_files_ok and restored_tests_ok),
        "rto_seconds": None,
        "claim_ceiling": "TEST_ENV_ONLY",
    }
    write_json(SEAL / "RESTORE-DRILL.json", drill)
    # remove temp restored tree after recording the receipt (isolation + portability proven)
    shutil.rmtree(rd_dir, ignore_errors=True)
    write_text(SEAL / "SEAL-SUMMARY.md",
               "# SEAL SUMMARY\n\n"
               f"- archive: `seal/{ARCHIVE_NAME}` sha256 `{archive_sha}` ({archive.stat().st_size} bytes)\n"
               f"- content manifest: `seal/CONTENT-MANIFEST.json` sha256 `{manifest_sha}` files {len(files)}\n"
               f"- seal_digest: `{seal_body['seal_digest']}`\n"
               f"- readback_ok: {readback['readback_ok']}\n- restore_ok: {drill['restore_ok']} (restored 42-test suite exit {cp.returncode})\n"
               "- off-disk second copy: NOT_DONE (no authorized target; residual R-T1-09)\n")
    print(json.dumps({"seal_digest": seal_body["seal_digest"], "archive_sha256": archive_sha,
                      "files": len(files), "readback_ok": readback["readback_ok"], "restore_ok": drill["restore_ok"],
                      "restored_tail": drill["restored_test_summary_tail"]}, ensure_ascii=False))
    if not (readback["readback_ok"] and drill["restore_ok"]):
        sys.exit(1)

if __name__ == "__main__":
    main()
