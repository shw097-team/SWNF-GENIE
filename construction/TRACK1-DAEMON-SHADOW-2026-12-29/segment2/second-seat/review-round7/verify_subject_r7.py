"""Round7 independent verification of second-seat/REVIEW-SUBJECT.json.

Independently:
  * recomputes the subject digest from the declared entry list using the
    canonical serialization json.dumps(entries, sort_keys=True,
    ensure_ascii=False, separators=(",", ":"))
  * recomputes sha256 + size of every declared entry from disk
  * re-scans the tree under the published exclusion rules and reports
    missing / extra / changed files
Writes only the output file given in argv[2].
"""
import datetime
import hashlib
import json
import sys
from pathlib import Path

EXPECTED_DIGEST = "sha256:b08d9f3cde8d64f0f1d03c3900464e7f7c44c4a157c178f7d981dd2273fb9587"
EXPECTED_FILES = 143


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def canonical_digest(entries):
    blob = json.dumps(entries, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return "sha256:" + hashlib.sha256(blob).hexdigest()


def is_excluded(rel):
    if rel.startswith(("tmp/", "seal/", "second-seat/", ".pytest_cache/")):
        return True
    if rel in {"HANDOFF.md", "FINAL-REPORT.md", "EXIT-GATE.json"}:
        return True
    if rel.startswith("evidence/10-"):
        return True
    parts = rel.split("/")
    if "__pycache__" in parts or rel.endswith((".pyc", ".pyo")):
        return True
    if rel.startswith("state/") and (
        rel.endswith((".sqlite", ".sqlite-wal", ".sqlite-shm", ".lock"))
        or "snapshot" in rel
        or rel in {
            "state/heartbeat.json",
            "state/shadow-window-metrics.json",
            "state/daemon.pid",
            "state/daemon.lock",
        }
    ):
        return True
    if rel.endswith(".writer.lock"):
        return True
    return False


def main():
    root = Path(sys.argv[1])
    out = Path(sys.argv[2])
    expected_digest = sys.argv[3] if len(sys.argv) > 3 else EXPECTED_DIGEST
    subj_path = root / "second-seat" / "REVIEW-SUBJECT.json"
    raw = subj_path.read_bytes()
    subj = json.loads(raw.decode("utf-8"))
    entries = subj["entries"]

    recomputed = canonical_digest(entries)
    declared = subj.get("subject_digest")

    missing = []
    changed = []
    for e in entries:
        p = root / e["path"]
        if not p.is_file():
            missing.append(e["path"])
            continue
        disk_sha = sha256_file(p)
        disk_bytes = p.stat().st_size
        if disk_sha != e["sha256"] or disk_bytes != e["bytes"]:
            changed.append(
                {
                    "path": e["path"],
                    "declared_sha256": e["sha256"],
                    "disk_sha256": disk_sha,
                    "declared_bytes": e["bytes"],
                    "disk_bytes": disk_bytes,
                }
            )

    disk_entries = []
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(root).as_posix()
        if is_excluded(rel):
            continue
        disk_entries.append({"path": rel, "bytes": p.stat().st_size, "sha256": sha256_file(p)})
    disk_digest = canonical_digest(disk_entries)

    declared_paths = {e["path"] for e in entries}
    disk_paths = {e["path"] for e in disk_entries}
    extra_on_disk = sorted(disk_paths - declared_paths)
    absent_on_disk = sorted(declared_paths - disk_paths)

    by_prefix = {}
    for e in entries:
        top = e["path"].split("/", 1)[0] if "/" in e["path"] else "(root)"
        by_prefix.setdefault(top, []).append(e["path"])
    prefix_counts = {k: len(v) for k, v in sorted(by_prefix.items())}

    doc = {
        "schema": "second-seat.review-round7.subject-verification.v1",
        "subject_path": "second-seat/REVIEW-SUBJECT.json",
        "subject_file_bytes": len(raw),
        "subject_file_sha256": hashlib.sha256(raw).hexdigest(),
        "subject_schema": subj.get("schema"),
        "ticket_id": subj.get("ticket_id"),
        "generated_at_utc_declared": subj.get("generated_at_utc"),
        "claim_ceiling_declared": subj.get("claim_ceiling"),
        "host_authenticity_verified_declared": subj.get("host_authenticity_verified"),
        "declared_subject_digest": declared,
        "recomputed_subject_digest": recomputed,
        "expected_subject_digest": expected_digest,
        "digest_matches_declared": recomputed == declared,
        "digest_matches_expected": recomputed == expected_digest,
        "declared_file_count": subj.get("file_count"),
        "actual_entry_count": len(entries),
        "expected_file_count": EXPECTED_FILES,
        "count_matches_declared": len(entries) == subj.get("file_count"),
        "count_matches_expected": len(entries) == EXPECTED_FILES,
        "entries_missing_on_disk": missing,
        "entries_changed_on_disk": changed,
        "independent_disk_rescan": {
            "disk_file_count": len(disk_entries),
            "disk_digest": disk_digest,
            "disk_digest_equals_declared": disk_digest == declared,
            "extra_on_disk_not_in_subject": extra_on_disk,
            "in_subject_not_on_disk": absent_on_disk,
        },
        "coverage": {
            "prefix_counts": prefix_counts,
            "evidence_files": sorted(by_prefix.get("evidence", [])),
            "mvp_files": sorted(by_prefix.get("mvp", [])),
            "governance_files": sorted(by_prefix.get("governance", [])),
            "state_files_included": sorted(by_prefix.get("state", [])),
        },
        "exclusions_confirmed": {
            "HANDOFF_absent": not any(e["path"] == "HANDOFF.md" for e in entries),
            "FINAL_REPORT_absent": not any(e["path"] == "FINAL-REPORT.md" for e in entries),
            "EXIT_GATE_absent": not any(e["path"] == "EXIT-GATE.json" for e in entries),
            "evidence_10_absent": not any(e["path"].startswith("evidence/10-") for e in entries),
            "seal_absent": not any(e["path"].startswith("seal/") for e in entries),
            "second_seat_absent": not any(e["path"].startswith("second-seat/") for e in entries),
            "tmp_absent": not any(e["path"].startswith("tmp/") for e in entries),
        },
        "generated_at_utc": datetime.datetime.now(datetime.timezone.utc)
        .isoformat(timespec="milliseconds").replace("+00:00", "Z"),
    }
    out.write_text(json.dumps(doc, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                "digest_matches_expected": doc["digest_matches_expected"],
                "digest_matches_declared": doc["digest_matches_declared"],
                "entry_count": doc["actual_entry_count"],
                "missing": len(missing),
                "changed": len(changed),
                "extra_on_disk": extra_on_disk,
                "absent_on_disk": absent_on_disk,
                "disk_digest_equals_declared": disk_digest == declared,
                "prefix_counts": prefix_counts,
            },
            ensure_ascii=False,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
