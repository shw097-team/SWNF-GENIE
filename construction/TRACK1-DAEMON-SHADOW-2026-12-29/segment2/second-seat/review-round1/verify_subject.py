from __future__ import annotations
import hashlib, json
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]

def excluded(rel: str) -> bool:
    rel = rel.replace("\\", "/")
    if rel.startswith(("tmp/", "seal/", "second-seat/")):
        return True
    if "/__pycache__/" in "/" + rel or rel.endswith((".pyc", ".pyo")):
        return True
    if rel.startswith(".pytest_cache/"):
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
        for chunk in iter(lambda: fh.read(1024*1024), b""):
            h.update(chunk)
    return h.hexdigest()

entries = []
for p in sorted(ROOT.rglob("*")):
    if not p.is_file():
        continue
    rel = p.relative_to(ROOT).as_posix()
    if excluded(rel):
        continue
    entries.append({"path": rel, "bytes": p.stat().st_size, "sha256": sha(p)})

digest = "sha256:" + hashlib.sha256(json.dumps(entries, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()
subject = json.loads((ROOT / "second-seat" / "REVIEW-SUBJECT.json").read_text(encoding="utf-8"))
recorded = {e["path"]: e for e in subject["entries"]}
current = {e["path"]: e for e in entries}
missing = sorted(set(recorded) - set(current))
extra = sorted(set(current) - set(recorded))
changed = sorted(p for p in set(recorded) & set(current) if recorded[p] != current[p])
print(json.dumps({
  "computed_file_count": len(entries),
  "recorded_file_count": subject["file_count"],
  "computed_digest": digest,
  "recorded_digest": subject["subject_digest"],
  "digest_match": digest == subject["subject_digest"],
  "missing_in_current": missing,
  "extra_not_in_subject": extra,
  "changed_entries": changed,
}, indent=2))
