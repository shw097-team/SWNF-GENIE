from __future__ import annotations
import hashlib, json, sys
from pathlib import Path

root = Path(sys.argv[1])
subject_path = root / "second-seat" / "REVIEW-SUBJECT.json"
subject = json.loads(subject_path.read_text(encoding="utf-8"))

def excluded(rel: str) -> bool:
    rel = rel.replace("\\", "/")
    if rel.startswith(("tmp/", "seal/", "second-seat/")):
        return True
    if rel in {"HANDOFF.md", "FINAL-REPORT.md", "EXIT-GATE.json"}:
        return True
    if rel.startswith("evidence/10-"):
        return True
    if "/__pycache__/" in "/" + rel or rel.endswith((".pyc", ".pyo")):
        return True
    if rel.startswith(".pytest_cache/"):
        return True
    if rel.startswith("state/") and (
        rel.endswith((".sqlite", ".sqlite-wal", ".sqlite-shm", ".lock"))
        or "snapshot" in rel
        or rel in {
            "state/heartbeat.json", "state/shadow-window-metrics.json",
            "state/daemon.pid", "state/daemon.lock",
        }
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

actual = []
for p in sorted(root.rglob("*")):
    if not p.is_file():
        continue
    rel = p.relative_to(root).as_posix()
    if excluded(rel):
        continue
    actual.append({"path": rel, "bytes": p.stat().st_size, "sha256": sha(p)})

actual_digest = "sha256:" + hashlib.sha256(
    json.dumps(actual, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
).hexdigest()

recorded_entries = subject.get("entries", [])
rec_digest = "sha256:" + hashlib.sha256(
    json.dumps(recorded_entries, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
).hexdigest()
rec_by = {e["path"]: e for e in recorded_entries}
act_by = {e["path"]: e for e in actual}
missing = sorted(set(rec_by) - set(act_by))
extra = sorted(set(act_by) - set(rec_by))
changed = []
for p in sorted(set(rec_by) & set(act_by)):
    if rec_by[p] != act_by[p]:
        changed.append({"path": p, "recorded": rec_by[p], "actual": act_by[p]})

# Exclusion audit: verify protected subject areas are not wrongly excluded.
protected = []
for p in sorted(root.rglob("*")):
    if not p.is_file():
        continue
    rel = p.relative_to(root).as_posix()
    if rel.startswith(("src/", "tests/", "config/", "tools/", "mvp/", "governance/", "deliverables/")):
        if excluded(rel):
            protected.append(rel)
    elif rel.startswith("evidence/"):
        if excluded(rel) and not rel.startswith("evidence/10-"):
            protected.append(rel)
    elif rel.startswith("contracts/") or rel.startswith("drills/"):
        if excluded(rel):
            protected.append(rel)

result = {
    "subject_path": subject_path.as_posix(),
    "recorded_file_count": subject.get("file_count"),
    "recorded_subject_digest": subject.get("subject_digest"),
    "recorded_entries_canonical_digest": rec_digest,
    "recomputed_file_count": len(actual),
    "recomputed_subject_digest": actual_digest,
    "digests_match": rec_digest == actual_digest == subject.get("subject_digest"),
    "entry_count_matches": len(recorded_entries) == len(actual) == subject.get("file_count"),
    "missing": missing,
    "extra": extra,
    "changed": changed,
    "protected_wrongly_excluded": protected,
    "excluded_list": subject.get("excluded"),
}
print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
(root / "second-seat" / "review-round5" / "subject-verification.json").write_text(
    json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8"
)
