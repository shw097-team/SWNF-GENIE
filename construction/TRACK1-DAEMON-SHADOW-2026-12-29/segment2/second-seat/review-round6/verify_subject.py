"""Round6 independent verification of second-seat/REVIEW-SUBJECT.json.

Recomputes the subject digest from the declared entry list (same canonical
serialization: json.dumps(entries, sort_keys=True, ensure_ascii=False,
separators=(",",":"))), recomputes every file sha256/size from disk, and
audits coverage of source/evidence/mvp/governance and exclusions.
Writes only the file given as argv[2].
"""
import hashlib
import json
import os
import sys
from pathlib import Path

EXPECTED_DIGEST = "sha256:7a10b2b74e150d93c929ced3424d8daa36f9d028ec130f192c02f4cdc2721afa"
EXPECTED_FILES = 143


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    root = Path(sys.argv[1])
    out = Path(sys.argv[2])
    subj_path = root / "second-seat" / "REVIEW-SUBJECT.json"
    subj = json.loads(subj_path.read_text(encoding="utf-8"))
    entries = subj["entries"]

    recomputed = "sha256:" + hashlib.sha256(
        json.dumps(entries, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    declared = subj.get("subject_digest")

    mismatches = []
    missing = []
    for e in entries:
        p = root / e["path"]
        if not p.is_file():
            missing.append(e["path"])
            continue
        got = sha(p)
        size = p.stat().st_size
        if got != e["sha256"] or size != e["bytes"]:
            mismatches.append({"path": e["path"], "declared_sha256": e["sha256"], "disk_sha256": got,
                               "declared_bytes": e["bytes"], "disk_bytes": size})

    # independent recomputation of what the subject set should be, using the
    # same published exclusion rules, to catch silently dropped coverage
    def excluded(rel):
        if rel.startswith(("tmp/", "seal/", "second-seat/")):
            return True
        if rel in {"HANDOFF.md", "FINAL-REPORT.md", "EXIT-GATE.json"}:
            return True
        if rel.startswith("evidence/10-"):
            return True
        parts = rel.split("/")
        if "__pycache__" in parts or rel.endswith((".pyc", ".pyo")):
            return True
        if rel.startswith(".pytest_cache/"):
            return True
        if rel.startswith("state/") and (
            rel.endswith((".sqlite", ".sqlite-wal", ".sqlite-shm", ".lock"))
            or "snapshot" in rel
            or rel in {"state/heartbeat.json", "state/shadow-window-metrics.json",
                       "state/daemon.pid", "state/daemon.lock"}
        ):
            return True
        if rel.endswith(".writer.lock"):
            return True
        return False

    on_disk_all = []
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(root).as_posix()
        if excluded(rel):
            continue
        on_disk_all.append({"path": rel, "bytes": p.stat().st_size, "sha256": sha(p)})
    disk_digest = "sha256:" + hashlib.sha256(
        json.dumps(on_disk_all, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    ).hexdigest()

    declared_set = {e["path"] for e in entries}
    disk_set = {e["path"] for e in on_disk_all}

    prefixes = ("src/", "evidence/", "mvp/", "governance/", "tests/", "tools/", "config/",
                "contracts/", "deliverables/", "drills/", "state/")
    coverage = {pre: sorted(e["path"] for e in entries if e["path"].startswith(pre)) for pre in prefixes}
    coverage_counts = {k: len(v) for k, v in coverage.items()}

    ev10 = sorted(e["path"] for e in entries if e["path"].startswith("evidence/10"))
    state_entries = sorted(e["path"] for e in entries if e["path"].startswith("state/"))
    top_excluded_absent = {
        name: not any(e["path"] == name for e in entries)
        for name in ("HANDOFF.md", "FINAL-REPORT.md", "EXIT-GATE.json")
    }
    seal_absent = not any(e["path"].startswith("seal/") for e in entries)
    second_seat_absent = not any(e["path"].startswith("second-seat/") for e in entries)
    tmp_absent = not any(e["path"].startswith("tmp/") for e in entries)

    doc = {
        "schema": "second-seat.review-round6.subject-verification.v1",
        "subject_path": "second-seat/REVIEW-SUBJECT.json",
        "declared_subject_digest": declared,
        "recomputed_subject_digest": recomputed,
        "expected_subject_digest": EXPECTED_DIGEST,
        "digest_matches_declared": recomputed == declared,
        "digest_matches_expected": recomputed == EXPECTED_DIGEST,
        "declared_file_count": subj.get("file_count"),
        "actual_entry_count": len(entries),
        "expected_file_count": EXPECTED_FILES,
        "count_matches_expected": len(entries) == EXPECTED_FILES,
        "entry_digest_mismatches": mismatches,
        "entries_missing_on_disk": missing,
        "independent_disk_rescan": {
            "exclusion_rules_applied": True,
            "disk_file_count": len(on_disk_all),
            "disk_digest": disk_digest,
            "disk_digest_equals_declared": disk_digest == declared,
            "paths_on_disk_not_in_subject": sorted(disk_set - declared_set),
            "paths_in_subject_not_on_disk": sorted(declared_set - disk_set),
        },
        "coverage": {
            "prefix_counts": coverage_counts,
            "src_files": coverage["src/"],
            "evidence_files": coverage["evidence/"],
            "mvp_files": coverage["mvp/"],
            "governance_files": coverage["governance/"],
            "state_files_included": state_entries,
            "evidence_10_present": ev10,
            "evidence_11_present": [p for p in coverage["evidence/"] if p.startswith("evidence/11")],
            "evidence_08_present": [p for p in coverage["evidence/"] if p.startswith("evidence/08")],
            "evidence_00_through_09_11_present": any(p.startswith("evidence/00") for p in coverage["evidence/"]) and
                                                 any(p.startswith("evidence/09") for p in coverage["evidence/"]) and
                                                 any(p.startswith("evidence/11") for p in coverage["evidence/"]),
        },
        "exclusions_confirmed": {
            "HANDOFF_absent": top_excluded_absent["HANDOFF.md"],
            "FINAL_REPORT_absent": top_excluded_absent["FINAL-REPORT.md"],
            "EXIT_GATE_absent": top_excluded_absent["EXIT-GATE.json"],
            "evidence_10_absent": not ev10,
            "seal_absent": seal_absent,
            "second_seat_absent": second_seat_absent,
            "tmp_absent": tmp_absent,
        },
        "claim_ceiling": subj.get("claim_ceiling"),
        "host_authenticity_verified": subj.get("host_authenticity_verified"),
        "generated_at_utc": __import__("datetime").datetime.now(__import__("datetime").timezone.utc)
        .isoformat(timespec="milliseconds").replace("+00:00", "Z"),
    }
    out.write_text(json.dumps(doc, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({
        "digest_matches_expected": doc["digest_matches_expected"],
        "digest_matches_declared": doc["digest_matches_declared"],
        "entry_count": doc["actual_entry_count"],
        "entry_digest_mismatches": len(mismatches),
        "entries_missing_on_disk": len(missing),
        "disk_digest_equals_declared": doc["independent_disk_rescan"]["disk_digest_equals_declared"],
        "only_disk": doc["independent_disk_rescan"]["paths_on_disk_not_in_subject"],
        "only_subject": doc["independent_disk_rescan"]["paths_in_subject_not_on_disk"],
        "coverage_counts": coverage_counts,
    }, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
