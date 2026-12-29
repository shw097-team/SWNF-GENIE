"""Round7 reviewer: compare two snapshot_tree_r7.py snapshots."""
import hashlib
import json
import sys


def digest(entries):
    blob = json.dumps(entries, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(blob).hexdigest()


def main():
    before = json.loads(open(sys.argv[1], encoding="utf-8").read())
    after = json.loads(open(sys.argv[2], encoding="utf-8").read())
    out = sys.argv[3]
    b = {e["path"]: e for e in before["entries"]}
    a = {e["path"]: e for e in after["entries"]}
    changed = [p for p in sorted(set(b) & set(a)) if b[p] != a[p]]
    added = sorted(set(a) - set(b))
    removed = sorted(set(b) - set(a))
    doc = {
        "schema": "second-seat.review-round7.source-snapshot-comparison.v1",
        "before_ref": "second-seat/review-round7/source-snapshot-before.json",
        "after_ref": "second-seat/review-round7/source-snapshot-after.json",
        "before_file_count": before["file_count"],
        "after_file_count": after["file_count"],
        "before_digest": digest(before["entries"]),
        "after_digest": digest(after["entries"]),
        "identical": before["entries"] == after["entries"],
        "changed": changed,
        "added": added,
        "removed": removed,
        "state_journal_sha256_before": (b.get("state/journal.sqlite") or {}).get("sha256"),
        "state_journal_sha256_after": (a.get("state/journal.sqlite") or {}).get("sha256"),
        "journal_sidecars_in_snapshot_after": sorted(
            p for p in a if p.startswith("state/journal.sqlite-")),
        "exclusions": {
            "excluded_top": after.get("excluded_top"),
            "excluded_any": after.get("excluded_any"),
            "note": "second-seat/** (reviewer-owned), tmp/**, .pytest_cache/**, __pycache__/**",
        },
    }
    with open(out, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(doc, fh, ensure_ascii=False, indent=2, sort_keys=True)
        fh.write("\n")
    print(json.dumps({"identical": doc["identical"], "changed": changed,
                      "added": added, "removed": removed,
                      "journal_sha_before": doc["state_journal_sha256_before"],
                      "journal_sha_after": doc["state_journal_sha256_after"]}))


if __name__ == "__main__":
    main()
