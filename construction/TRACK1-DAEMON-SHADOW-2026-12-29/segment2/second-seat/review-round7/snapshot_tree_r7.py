"""Round7 second-seat reviewer: deterministic source-tree snapshot (sha256 + size).

Excluded (reviewer-owned / scratch / cache):
  second-seat/**, tmp/**, .pytest_cache/**, __pycache__/**
Usage: python snapshot_tree_r7.py <segment2_root> <out.json>
"""
import datetime
import hashlib
import json
import os
import sys

EXCLUDE_TOP = {"second-seat", "tmp", ".pytest_cache"}
EXCLUDE_ANY = {"__pycache__"}


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def snapshot(root):
    root = os.path.abspath(root)
    entries = []
    for dirpath, dirnames, filenames in os.walk(root):
        rel_dir = os.path.relpath(dirpath, root)
        parts = [] if rel_dir == "." else rel_dir.replace("\\", "/").split("/")
        if parts and parts[0] in EXCLUDE_TOP:
            dirnames[:] = []
            continue
        dirnames[:] = sorted(
            d for d in dirnames
            if d not in EXCLUDE_ANY and not (not parts and d in EXCLUDE_TOP)
        )
        for name in sorted(filenames):
            full = os.path.join(dirpath, name)
            rel = os.path.relpath(full, root).replace("\\", "/")
            st = os.stat(full)
            entries.append({"path": rel, "bytes": st.st_size, "sha256": sha256_file(full)})
    entries.sort(key=lambda e: e["path"])
    return entries


def main():
    root, out = sys.argv[1], sys.argv[2]
    entries = snapshot(root)
    doc = {
        "schema": "second-seat.review-round7.source-snapshot.v1",
        "root": os.path.basename(os.path.abspath(root)),
        "excluded_top": sorted(EXCLUDE_TOP),
        "excluded_any": sorted(EXCLUDE_ANY),
        "captured_at_utc": datetime.datetime.now(datetime.timezone.utc)
        .isoformat(timespec="milliseconds").replace("+00:00", "Z"),
        "file_count": len(entries),
        "total_bytes": sum(e["bytes"] for e in entries),
        "entries": entries,
    }
    with open(out, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(doc, fh, indent=1, sort_keys=True)
        fh.write("\n")
    print(json.dumps({"file_count": doc["file_count"], "total_bytes": doc["total_bytes"]}))


if __name__ == "__main__":
    main()
