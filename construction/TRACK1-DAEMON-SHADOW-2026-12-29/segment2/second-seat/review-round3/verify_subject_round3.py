"""Round3 read-only verification of REVIEW-SUBJECT.json digests.

Independent re-implementation (does not import maker code). Writes nothing.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def excluded(rel: str) -> bool:
    rel = rel.replace("\\", "/")
    if rel.startswith(("tmp/", "seal/", "second-seat/")):
        return True
    if "/__pycache__/" in "/" + rel or rel.endswith((".pyc", ".pyo")):
        return True
    if rel.startswith(".pytest_cache/") or rel == ".pytest_cache":
        return True
    if rel.startswith("state/") and (
        rel.endswith((".sqlite", ".sqlite-wal", ".sqlite-shm", ".lock"))
        or rel in {"state/heartbeat.json", "state/shadow-window-metrics.json"}
    ):
        return True
    if rel.endswith(".writer.lock"):
        return True
    return False


def sha(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def compute(root: Path) -> list[dict]:
    entries = []
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(root).as_posix()
        if excluded(rel):
            continue
        entries.append({"path": rel, "bytes": p.stat().st_size, "sha256": sha(p)})
    return entries


def digest_of(entries: list[dict]) -> str:
    body = json.dumps(entries, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    return "sha256:" + hashlib.sha256(body).hexdigest()


def compare(root: Path) -> dict:
    subject = json.loads((root / "second-seat" / "REVIEW-SUBJECT.json").read_text(encoding="utf-8"))
    entries = compute(root)
    digest = digest_of(entries)
    recorded = {e["path"]: e for e in subject["entries"]}
    current = {e["path"]: e for e in entries}
    missing = sorted(set(recorded) - set(current))
    extra = sorted(set(current) - set(recorded))
    changed = sorted(p for p in set(recorded) & set(current) if recorded[p] != current[p])
    recorded_digest_recomputed = digest_of(subject["entries"])
    return {
        "computed_file_count": len(entries),
        "recorded_file_count": subject["file_count"],
        "computed_digest": digest,
        "recorded_digest": subject["subject_digest"],
        "recorded_digest_recomputed_from_entries": recorded_digest_recomputed,
        "recorded_entries_self_consistent": recorded_digest_recomputed == subject["subject_digest"],
        "digest_match": digest == subject["subject_digest"],
        "missing_in_current": missing,
        "extra_not_in_subject": extra,
        "changed_entries": changed,
        "claim_ceiling": subject.get("claim_ceiling"),
        "host_authenticity_verified": subject.get("host_authenticity_verified"),
        "generated_at_utc": subject.get("generated_at_utc"),
    }


if __name__ == "__main__":
    root = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT
    print(json.dumps(compare(root), indent=2, sort_keys=True))
