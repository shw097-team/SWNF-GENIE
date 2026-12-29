from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from courier2.activation_gate import PINNED_CRITERIA_SHA256  # noqa: E402
from courier2.journal import Journal  # noqa: E402
from courier2.util import (  # noqa: E402
    atomic_write_json,
    canonical_json,
    file_sha256,
    read_json,
    sha256_prefixed,
    utc_now,
)

SEAL_DIR = ROOT / "seal"
ARCHIVE = SEAL_DIR / "TRACK1-DAEMON-S2-2026-12-29.zip"
MANIFEST = SEAL_DIR / "CONTENT-MANIFEST.json"
RECEIPT = SEAL_DIR / "SEAL-RECEIPT.json"


def excluded(rel: str) -> bool:
    rel = rel.replace("\\", "/")
    if rel.startswith(("seal/", "tmp/")):
        return True
    if rel in {
        "HANDOFF.md", "FINAL-REPORT.md", "EXIT-GATE.json",
        "evidence/10-SHARED-RECEIPT-CLOSING.json",
    }:
        return True
    if "/__pycache__/" in "/" + rel or rel.endswith((".pyc", ".pyo")):
        return True
    if rel.startswith(".pytest_cache/"):
        return True
    if rel in {
        "state/journal.sqlite", "state/journal.sqlite-wal", "state/journal.sqlite-shm",
        "state/real-isolated-dispatch.sqlite",
        "state/real-isolated-dispatch.sqlite-wal",
        "state/real-isolated-dispatch.sqlite-shm",
        "state/heartbeat.json", "state/shadow-window-metrics.json",
        "state/daemon.pid", "state/daemon.lock", "state/courier2.lock",
    }:
        return True
    if rel.endswith((".writer.lock", ".lock")):
        return True
    return False


def snapshot_live_state() -> dict:
    S = ROOT / "state"
    S.mkdir(parents=True, exist_ok=True)
    copied = {}
    for src_name, dst_name in (
        ("journal.sqlite", "journal-snapshot.sqlite"),
        ("real-isolated-dispatch.sqlite", "real-isolated-dispatch-snapshot.sqlite"),
    ):
        src = S / src_name
        dst = S / dst_name
        if dst.exists():
            dst.unlink()
        if src.exists():
            sc = sqlite3.connect(f"file:{src.as_posix()}?mode=ro", uri=True, timeout=10)
            dc = sqlite3.connect(str(dst))
            try:
                sc.backup(dc)
            finally:
                dc.close()
                sc.close()
            copied[dst_name] = {"bytes": dst.stat().st_size, "sha256": file_sha256(dst)}
    for src_name, dst_name in (
        ("heartbeat.json", "heartbeat-snapshot.json"),
        ("shadow-window-metrics.json", "shadow-window-metrics-snapshot.json"),
        ("activation-state.json", "activation-state-snapshot.json"),
    ):
        src = S / src_name
        dst = S / dst_name
        if src.exists():
            shutil.copy2(src, dst)
            copied[dst_name] = {"bytes": dst.stat().st_size, "sha256": file_sha256(dst)}
    return copied


def build_manifest() -> dict:
    entries = []
    for p in sorted(ROOT.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(ROOT).as_posix()
        if excluded(rel):
            continue
        entries.append({
            "path": rel,
            "bytes": p.stat().st_size,
            "sha256": file_sha256(p),
        })
    manifest = {
        "schema": "TRACK1-S2-CONTENT-MANIFEST/1",
        "ticket_id": "TRACK1-DAEMON-S2-2026-12-29",
        "generated_at_utc": utc_now(),
        "claim_ceiling": "TEST_ENV_ONLY",
        "file_count": len(entries),
        "excluded": [
            "seal/**", "tmp/**", "__pycache__/**", ".pytest_cache/**",
            "state/journal.sqlite*", "state/real-isolated-dispatch.sqlite*",
            "state/heartbeat.json", "state/shadow-window-metrics.json",
            "state/daemon.pid", "state/*.lock", "*.writer.lock",
            "HANDOFF.md", "FINAL-REPORT.md", "EXIT-GATE.json",
            "evidence/10-SHARED-RECEIPT-CLOSING.json",
        ],
        "entries": entries,
    }
    atomic_write_json(MANIFEST, manifest)
    return manifest


def write_archive(entries: list[dict]) -> dict:
    SEAL_DIR.mkdir(parents=True, exist_ok=True)
    if ARCHIVE.exists():
        ARCHIVE.unlink()
    fixed_dt = (2026, 12, 29, 0, 0, 0)
    with zipfile.ZipFile(ARCHIVE, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for e in entries:
            zi = zipfile.ZipInfo(e["path"], date_time=fixed_dt)
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = 0o100644 << 16
            zf.writestr(zi, (ROOT / e["path"]).read_bytes())
    return {"archive_bytes": ARCHIVE.stat().st_size, "archive_sha256": file_sha256(ARCHIVE)}


def extract_to(dest: Path) -> None:
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(ARCHIVE, "r") as zf:
        zf.extractall(dest)


def verify_extracted(base: Path, manifest: dict) -> dict:
    missing, mismatched = [], []
    paths = set()
    for e in manifest["entries"]:
        paths.add(e["path"])
        p = base / e["path"]
        if not p.exists():
            missing.append(e["path"])
        elif file_sha256(p) != e["sha256"]:
            mismatched.append(e["path"])
    extras = sorted(
        p.relative_to(base).as_posix() for p in base.rglob("*")
        if p.is_file() and p.relative_to(base).as_posix() not in paths
    )
    digest_ok = sha256_prefixed(canonical_json(manifest["entries"])) == sha256_prefixed(
        canonical_json([
            {"path": e["path"], "bytes": (base / e["path"]).stat().st_size,
             "sha256": file_sha256(base / e["path"])}
            for e in manifest["entries"] if (base / e["path"]).exists()
        ])
    )
    return {
        "missing": missing, "mismatched": mismatched, "extra": extras,
        "manifest_digest_ok": digest_ok,
        "ok": not missing and not mismatched and not extras and digest_ok,
    }


def verify_current_tree(manifest: dict) -> dict:
    missing, mismatched = [], []
    for e in manifest["entries"]:
        p = ROOT / e["path"]
        if not p.exists():
            missing.append(e["path"])
        elif file_sha256(p) != e["sha256"]:
            mismatched.append(e["path"])
    return {"missing": missing, "mismatched": mismatched,
            "checked": len(manifest["entries"]),
            "ok": not missing and not mismatched}


def verify_snapshot_journals(restored: Path) -> dict:
    out = {}
    for name in ("journal-snapshot.sqlite", "real-isolated-dispatch-snapshot.sqlite"):
        path = restored / "state" / name
        if not path.exists():
            out[name] = {"exists": False, "ok": False}
            continue
        copy_db = restored / "state" / (name + ".check.sqlite")
        shutil.copy2(path, copy_db)
        jr = Journal(copy_db, writer=False)
        try:
            replay = jr.replay()
        finally:
            jr.close()
        jw = Journal(copy_db, writer=True,
                     writer_lock_path=restored / "state" / (name + ".check.lock"))
        try:
            trig = jw.verify_append_only_triggers()
        finally:
            jw.close()
        out[name] = {
            "exists": True,
            "chain_ok": replay.get("chain_ok") is True,
            "seq_count": replay.get("seq_count"),
            "counts": replay.get("counts"),
            "append_only_trigger_ok": trig.get("ok") is True,
            "ok": replay.get("chain_ok") is True and trig.get("ok") is True,
        }
    return out


def main() -> int:
    SEAL_DIR.mkdir(parents=True, exist_ok=True)
    snapshot = snapshot_live_state()
    manifest = build_manifest()
    arch = write_archive(manifest["entries"])
    current_tree = verify_current_tree(manifest)
    manifest_digest = sha256_prefixed(canonical_json(manifest["entries"]))
    seal_digest = sha256_prefixed(canonical_json({
        "archive_sha256": arch["archive_sha256"],
        "manifest_digest": manifest_digest,
        "file_count": manifest["file_count"],
    }))
    receipt = {
        "schema": "TRACK1-S2-SEAL-RECEIPT/1",
        "ticket_id": "TRACK1-DAEMON-S2-2026-12-29",
        "claim_ceiling": "TEST_ENV_ONLY",
        "host_authenticity_verified": False,
        "generated_at_utc": utc_now(),
        "archive_path": str(ARCHIVE),
        "archive_sha256": arch["archive_sha256"],
        "archive_bytes": arch["archive_bytes"],
        "manifest_path": str(MANIFEST),
        "manifest_sha256": file_sha256(MANIFEST),
        "manifest_digest": manifest_digest,
        "file_count": manifest["file_count"],
        "seal_algorithm": "seal_digest = sha256:sha256(canonical_json({archive_sha256,manifest_digest,file_count}))",
        "seal_digest": seal_digest,
        "no_secret_key_signature_claim": True,
        "snapshots": snapshot,
        "excluded_final_docs_and_closing_receipt": [
            "HANDOFF.md", "FINAL-REPORT.md", "EXIT-GATE.json",
            "evidence/10-SHARED-RECEIPT-CLOSING.json", "seal/**",
        ],
    }
    atomic_write_json(RECEIPT, receipt)

    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    readback_dir = SEAL_DIR / f"readback-{ts}"
    extract_to(readback_dir)
    rb = verify_extracted(readback_dir, manifest)
    readback = {
        "schema": "TRACK1-S2-SEAL-READBACK/1",
        "generated_at_utc": utc_now(),
        "archive_sha256_recomputed": file_sha256(ARCHIVE),
        "archive_sha256_matches": file_sha256(ARCHIVE) == receipt["archive_sha256"],
        "readback_dir": str(readback_dir),
        "current_tree_verification": current_tree,
        **rb,
    }
    readback["ok"] = bool(readback["archive_sha256_matches"] and rb["ok"] and current_tree["ok"])
    atomic_write_json(SEAL_DIR / "READBACK.json", readback)

    restore_dir = SEAL_DIR / f"restore-drill-{ts}" / "restored"
    extract_to(restore_dir)
    rv = verify_extracted(restore_dir, manifest)
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONUTF8"] = "1"
    env["PYTHONPATH"] = str(restore_dir / "src") + ";" + str(restore_dir)
    bt = Path(tempfile.gettempdir()) / f"track1_s2_restore_{ts}"
    proc = subprocess.run(
        [sys.executable, "-B", "-m", "pytest", "-q", "-o", "addopts=",
         "-p", "no:cacheprovider", "--basetemp", str(bt),
         str(restore_dir / "tests")],
        cwd=str(restore_dir), env=env, capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=180,
    )
    test_tail = "\n".join((proc.stdout + "\n" + proc.stderr).splitlines()[-8:])
    journals = verify_snapshot_journals(restore_dir)
    ext = read_json(restore_dir / "governance" / "EXTERNAL-WRITES-RESULTS.json")
    ew_ok = (
        isinstance(ext, dict)
        and {i.get("id") for i in ext.get("items", [])}
        >= {
            "EW-01-MUSE-CONNECTOR-HELPER",
            "EW-02-WINDOWS-SUPERVISION-REGISTRATION",
            "EW-03-TAILSCALE-SERVE-CONFIG",
            "EW-04-ORCA-VERSION-PIN",
            "EW-05-CONTROLLED-ISOLATED-ORCA-DISPATCH",
        }
        and all(i.get("rollback") and i.get("verification") for i in ext.get("items", []))
    )
    criteria_pin_ok = (
        file_sha256(restore_dir / "config" / "activation-criteria.json")
        == PINNED_CRITERIA_SHA256
    )
    real_dispatch = read_json(restore_dir / "evidence" / "09-REAL-SEAT-ISOLATED-DISPATCH.json")
    real_dispatch_ok = bool(
        real_dispatch.get("ok") is True
        and real_dispatch.get("seat_type") == "REAL_ISOLATED"
        and real_dispatch.get("dispatch_id")
        and real_dispatch.get("rollback", {}).get("rollback_ok") is True
    )
    restore = {
        "schema": "TRACK1-S2-RESTORE-DRILL/1",
        "generated_at_utc": utc_now(),
        "restore_dir": str(restore_dir),
        "extract_verify": rv,
        "unit_tests_exit_code": proc.returncode,
        "unit_tests_ok": proc.returncode == 0 and "passed" in test_tail,
        "unit_tests_tail": test_tail,
        "journal_snapshots": journals,
        "external_write_rollback_records_ok": ew_ok,
        "criteria_pin_matches_restored_code": criteria_pin_ok,
        "real_isolated_dispatch_evidence_ok": real_dispatch_ok,
        "ok": bool(
            rv["ok"] and proc.returncode == 0
            and all(v.get("ok") for v in journals.values())
            and ew_ok and criteria_pin_ok and real_dispatch_ok
        ),
    }
    atomic_write_json(SEAL_DIR / "RESTORE-DRILL.json", restore)
    summary = {
        "ok": bool(readback["ok"] and restore["ok"]),
        "seal_digest": seal_digest,
        "archive_sha256": arch["archive_sha256"],
        "manifest_digest": manifest_digest,
        "file_count": manifest["file_count"],
        "readback_ok": readback["ok"],
        "restore_ok": restore["ok"],
        "external_write_rollback_records_ok": ew_ok,
        "criteria_pin_matches_restored_code": criteria_pin_ok,
        "receipt": str(RECEIPT),
        "readback": str(SEAL_DIR / "READBACK.json"),
        "restore": str(SEAL_DIR / "RESTORE-DRILL.json"),
    }
    atomic_write_json(SEAL_DIR / "SEAL-SUMMARY.json", summary)
    print(json.dumps(summary, ensure_ascii=False, sort_keys=True, indent=2))
    return 0 if summary["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
