"""T3BA-12: verify read-only inputs unchanged and shared-ledger append prefix preserved."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

from common import CLAIM, ROOT, SHARED, read_json, sha256_file, ts_utc, with_digest, write_json


def main() -> int:
    label = sys.argv[1] if len(sys.argv) > 1 else "pre"
    start = read_json(ROOT / "control" / "start-snapshot.json")
    checks = []
    changed = []
    for f in start.get("key_files", []):
        p = Path(f["path"])
        exists = p.exists() and p.is_file()
        actual = sha256_file(p) if exists else None
        match = actual == f.get("sha256")
        row = {
            "name": f.get("name"), "path": str(p),
            "before_sha256": f.get("sha256"), "after_sha256": actual,
            "before_bytes": f.get("bytes"), "after_bytes": p.stat().st_size if exists else None,
            "match": match,
        }
        checks.append(row)
        if not match:
            changed.append(row)
    # Shared receipt append prefix checks.
    shared_bytes = SHARED.read_bytes()
    prefix_checks = []
    for name in ("opening-append.json", "closing-append.json"):
        p = ROOT / "state" / "shared-receipt" / name
        if p.exists():
            rec = read_json(p)
            n = int(rec.get("prefix_bytes", 0))
            actual = hashlib.sha256(shared_bytes[:n]).hexdigest() if n and len(shared_bytes) >= n else None
            prefix_checks.append({
                "receipt": name,
                "prefix_bytes": n,
                "expected_prefix_sha256": rec.get("prefix_sha256"),
                "current_prefix_sha256": actual,
                "prefix_unchanged": actual == rec.get("prefix_sha256"),
                "recorded_readback_ok": rec.get("readback_ok"),
                "event_digest": rec.get("event_digest"),
            })
    # Expected allowed changes: shared receipt account itself.
    allowed_names = {"shared_receipt_account"}
    unexpected_changes = [c for c in changed if c["name"] not in allowed_names]
    out = with_digest({
        "schema": f"T3BA-READ-ONLY-BOUNDARY-CHECK/{label.upper()}/1",
        "claim_ceiling": CLAIM,
        "generated_at_utc": ts_utc(),
        "label": label,
        "key_files_checked": len(checks),
        "key_files_matched": sum(1 for c in checks if c["match"]),
        "changed_files": changed,
        "unexpected_changes": unexpected_changes,
        "shared_receipt_prefix_checks": prefix_checks,
        "all_shared_prefixes_unchanged": all(x["prefix_unchanged"] for x in prefix_checks) if prefix_checks else None,
        "baseline_v11_pack_digest": read_json(ROOT.parent / "TRACK3-BASELINE-V1.1-2026-12-28" / "baseline-v1.1" / "BASELINE-MANIFEST.json").get("pack_digest"),
        "source_archive_rehash_ok": read_json(ROOT / "evidence" / "truth-layer-audit" / "source-archive-rehash.json").get("ok"),
        "ok": len(unexpected_changes) == 0 and (all(x["prefix_unchanged"] for x in prefix_checks) if prefix_checks else True),
    })
    out_path = (ROOT / "control" / "read-only-boundary-check-pre-seal.json") if label == "pre" else (ROOT / "READ-ONLY-BOUNDARY-CHECK.json")
    write_json(out_path, out)
    print(json.dumps({
        "label": label,
        "ok": out["ok"],
        "key_files_checked": out["key_files_checked"],
        "unexpected_changes": len(unexpected_changes),
        "prefix_checks": prefix_checks,
        "digest": out["digest"],
    }, ensure_ascii=False, indent=2))
    return 0 if out["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
