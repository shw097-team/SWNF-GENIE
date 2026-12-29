"""T3BA-10: seal evidence subject + readback + isolated restore drill, plus final addendum."""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
import time
import zipfile
from pathlib import Path

from common import (
    CLAIM, ROOT, list_files, rel, sha256_file, sha256_json, ts_utc,
    with_digest, write_json, write_text,
)

SEAL = ROOT / "seal"

MAIN_EXCLUDE_TOP = {
    "HANDOFF.md", "ACCEPTANCE-CARD.md", "FINAL-REPORT.md", "UNKNOWN-DISCLOSURE.md",
    "COST-LEDGER.json", "EXIT-GATE.json", "README.md", "TASKS.tsv", "TASK_LIST.md",
    "READ-ONLY-BOUNDARY-CHECK.json",
}


def collect_subject(mode: str) -> list[Path]:
    files = []
    for p in list_files(ROOT):
        r = rel(p, ROOT)
        if r.startswith("seal/"):
            continue
        if p.name.endswith(".lock"):
            continue
        if mode == "main":
            if r.startswith("state/shared-receipt/"):
                continue
            if r in MAIN_EXCLUDE_TOP:
                continue
            if r.startswith("state/restore") or "/restore" in r:
                continue
            files.append(p)
        else:
            if r in MAIN_EXCLUDE_TOP or r.startswith("state/shared-receipt/") or r in {
                "GOAL.md", "PLAN.md", "SCOPE-RECONCILIATION.md", "MUST-PASS-FREEZE.json",
            }:
                files.append(p)
    files.sort(key=lambda p: rel(p, ROOT))
    return files


def manifest_and_archive(mode: str) -> dict:
    SEAL.mkdir(parents=True, exist_ok=True)
    files = collect_subject(mode)
    entries = []
    for p in files:
        entries.append({"path": rel(p, ROOT), "sha256": sha256_file(p), "bytes": p.stat().st_size})
    manifest = with_digest({
        "schema": f"T3BA-SEAL-CONTENT-MANIFEST/{mode.upper()}/1",
        "claim_ceiling": CLAIM,
        "generated_at_utc": ts_utc(),
        "seal_mode": mode,
        "file_count": len(entries),
        "bytes_total": sum(e["bytes"] for e in entries),
        "files": entries,
        "excluded": (
            ["seal/**", "state/shared-receipt/**", "top-level handoff/acceptance/final/readme/exit/cost/tasks docs"]
            if mode == "main"
            else ["seal/**"]
        ),
    })
    mpath = SEAL / ("CONTENT-MANIFEST.json" if mode == "main" else "ADDENDUM-MANIFEST.json")
    write_json(mpath, manifest)
    zpath = SEAL / ("TRACK3-BASELINE-ACTIVATION-2026-12-29.zip" if mode == "main" else "FINAL-ADDENDUM.zip")
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for p in files:
            z.write(p, rel(p, ROOT))
    return {
        "manifest_path": mpath,
        "manifest": manifest,
        "archive_path": zpath,
        "archive_sha256": sha256_file(zpath),
        "archive_bytes": zpath.stat().st_size,
    }


def readback_restore(mode: str, mapath: Path, zapath: Path, prefix: str) -> tuple[dict, dict]:
    manifest = __import__("json").loads(mapath.read_text(encoding="utf-8"))
    expected = {e["path"]: e for e in manifest["files"]}
    rdir = SEAL / (prefix + "readback")
    ddir = SEAL / (prefix + "restore-drill") / "restored"
    for d in (rdir, ddir):
        if d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zapath) as z:
        z.extractall(rdir)
    mismatches = []
    for path, e in expected.items():
        p = rdir / path
        if not p.exists():
            mismatches.append({"path": path, "error": "missing"})
        elif sha256_file(p) != e["sha256"]:
            mismatches.append({"path": path, "error": "sha_mismatch", "expected": e["sha256"], "actual": sha256_file(p)})
    rb = with_digest({
        "schema": f"T3BA-SEAL-READBACK/{mode.upper()}/1",
        "claim_ceiling": CLAIM,
        "generated_at_utc": ts_utc(),
        "archive": str(zapath),
        "archive_sha256": sha256_file(zapath),
        "manifest_sha256": sha256_file(mapath),
        "files_checked": len(expected),
        "mismatches": mismatches[:20],
        "mismatch_count": len(mismatches),
        "ok": len(mismatches) == 0,
        "readback_dir": str(rdir),
    })
    write_json(SEAL / (prefix + "READBACK.json"), rb)
    t0 = time.time()
    with zipfile.ZipFile(zapath) as z:
        z.extractall(ddir)
    mism2 = []
    for path, e in expected.items():
        p = ddir / path
        if not p.exists():
            mism2.append({"path": path, "error": "missing"})
        elif sha256_file(p) != e["sha256"]:
            mism2.append({"path": path, "error": "sha_mismatch"})
    rto = time.time() - t0
    rd = with_digest({
        "schema": f"T3BA-SEAL-RESTORE-DRILL/{mode.upper()}/1",
        "claim_ceiling": CLAIM,
        "generated_at_utc": ts_utc(),
        "archive": str(zapath),
        "restored_dir": str(ddir),
        "files_checked": len(expected),
        "mismatch_count": len(mism2),
        "mismatches": mism2[:20],
        "rto_seconds": round(rto, 4),
        "ok": len(mism2) == 0,
        "isolation": "extracted to a separate restore directory; original archive and readback preserved",
    })
    write_json(SEAL / (prefix + "RESTORE-DRILL.json"), rd)
    return rb, rd


def main() -> int:
    mode = sys.argv[1] if len(sys.argv) > 1 else "main"
    collected = manifest_and_archive(mode)
    prefix = "" if mode == "main" else "ADDENDUM-"
    rb, rd = readback_restore(mode, collected["manifest_path"], collected["archive_path"], prefix)
    content_digest = collected["manifest"]["digest"]
    seal_digest = "sha256:" + sha256_json({
        "mode": mode,
        "content_digest": content_digest,
        "archive_sha256": collected["archive_sha256"],
        "manifest_sha256": sha256_file(collected["manifest_path"]),
    })
    receipt = with_digest({
        "schema": f"T3BA-SEAL-RECEIPT/{mode.upper()}/1",
        "claim_ceiling": CLAIM,
        "generated_at_utc": ts_utc(),
        "seal_mode": mode,
        "content_manifest_path": str(collected["manifest_path"]),
        "content_manifest_sha256": sha256_file(collected["manifest_path"]),
        "content_digest": content_digest,
        "archive_path": str(collected["archive_path"]),
        "archive_sha256": collected["archive_sha256"],
        "archive_bytes": collected["archive_bytes"],
        "file_count": collected["manifest"]["file_count"],
        "seal_digest": seal_digest,
        "readback_ok": rb["ok"],
        "restore_ok": rd["ok"],
        "readback_ref": str(SEAL / (prefix + "READBACK.json")),
        "restore_ref": str(SEAL / (prefix + "RESTORE-DRILL.json")),
        "reporting_only_external_publication": False,
    })
    rpath = SEAL / ("SEAL-RECEIPT.json" if mode == "main" else "ADDENDUM-RECEIPT.json")
    write_json(rpath, receipt)
    print(json.dumps({
        "mode": mode,
        "file_count": receipt["file_count"],
        "archive_bytes": receipt["archive_bytes"],
        "archive_sha256": receipt["archive_sha256"],
        "seal_digest": seal_digest,
        "readback_ok": rb["ok"],
        "restore_ok": rd["ok"],
        "receipt": str(rpath),
    }, ensure_ascii=False, indent=2))
    return 0 if rb["ok"] and rd["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
