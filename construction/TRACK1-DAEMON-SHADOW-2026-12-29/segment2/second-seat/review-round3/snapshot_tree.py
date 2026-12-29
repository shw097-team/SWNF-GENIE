"""Read-only snapshot of every file in segment2 (excluding tmp/.pytest_cache/second-seat).

Writes the JSON snapshot to the path given as argv[1] (outside the reviewed
tree, e.g. system temp) so the reviewed tree stays byte-identical.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKIP_DIRS = {"tmp", ".pytest_cache", "__pycache__", ".git"}


def walk(root: Path) -> dict:
    out = {}
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(root).as_posix()
        parts = rel.split("/")
        if any(part in SKIP_DIRS for part in parts[:-1]):
            continue
        if rel.startswith("second-seat/"):
            continue
        h = hashlib.sha256()
        with open(p, "rb") as fh:
            for chunk in iter(lambda: fh.read(1024 * 1024), b""):
                h.update(chunk)
        st = p.stat()
        out[rel] = {"bytes": st.st_size, "mtime_ns": st.st_mtime_ns, "sha256": h.hexdigest()}
    return out


if __name__ == "__main__":
    snap = walk(ROOT)
    target = Path(sys.argv[1])
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(snap, indent=1, sort_keys=True), encoding="utf-8")
    print(json.dumps({"files": len(snap), "snapshot_path": str(target)}))
