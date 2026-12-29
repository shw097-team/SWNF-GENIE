"""T3BA-01b: read-only full rehash of source archive manifest (5,985 files) + tree digest."""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path

from common import CLAIM, E12, ROOT, T3V1, sha256_file, ts_utc, with_digest, write_json

OUT = ROOT / "evidence" / "truth-layer-audit"


def win_path(p: Path) -> str:
    s = str(p.resolve())
    return s if s.startswith("\\\\?\\") else "\\\\?\\" + s


def sha256_ext(p: Path) -> str:
    h = hashlib.sha256()
    with open(win_path(p), "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def main() -> int:
    t0 = time.time()
    manifest_path = T3V1 / "source-archive" / "SOURCE-ARCHIVE-MANIFEST.json"
    receipt_path = T3V1 / "source-archive" / "SOURCE-ARCHIVE-RECEIPT.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    base = E12 / "資料庫"
    h = hashlib.sha256()
    mismatches = []
    bytes_total = 0
    for it in manifest.get("files", []):
        p = base / it["path"]
        actual = sha256_ext(p)
        bytes_total += int(it.get("bytes", p.stat().st_size if p.exists() else 0))
        if actual != it.get("sha256"):
            mismatches.append({"item_id": it.get("item_id"), "path": it["path"], "expected": it.get("sha256"), "actual": actual})
        h.update(f"{it['item_id']}\t{it['path']}\t{actual}\t{it['bytes']}\n".encode("utf-8"))
    tree = "sha256:" + h.hexdigest()
    out = with_digest({
        "schema": "T3BA-SOURCE-ARCHIVE-REHASH/1",
        "claim_ceiling": CLAIM,
        "generated_at_utc": ts_utc(),
        "manifest_sha256": sha256_file(manifest_path),
        "receipt_sha256": sha256_file(receipt_path),
        "files_checked": len(manifest.get("files", [])),
        "expected_files_count": manifest.get("files_count"),
        "bytes_total": bytes_total,
        "expected_bytes_total": manifest.get("bytes_total"),
        "tree_digest_recomputed": tree,
        "tree_digest_expected": manifest.get("tree_digest"),
        "tree_digest_match": tree == manifest.get("tree_digest"),
        "mismatch_count": len(mismatches),
        "mismatches": mismatches[:20],
        "source_mutated": False,
        "write_operations_on_source": 0,
        "elapsed_seconds": round(time.time() - t0, 3),
        "ok": len(mismatches) == 0 and tree == manifest.get("tree_digest"),
        "note": "Read-only full rehash for truth-layer confirmation; no source write.",
    })
    write_json(OUT / "source-archive-rehash.json", out)
    print(json.dumps({
        "files_checked": out["files_checked"],
        "mismatch_count": out["mismatch_count"],
        "tree_digest_match": out["tree_digest_match"],
        "ok": out["ok"],
        "elapsed_seconds": out["elapsed_seconds"],
        "digest": out["digest"],
    }, ensure_ascii=False, indent=2))
    return 0 if out["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
