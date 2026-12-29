"""Query baseline-v1.1 acceptance status, concepts, and conflicts (read-only)."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
T3_BASE = ROOT.parent / "TRACK3-BASELINE-V1.1-2026-12-28" / "baseline-v1.1"
STATUS = HERE / "ACCEPTANCE-STATUS-REGISTER.json"

def rows(path):
    import csv
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t"))

def main():
    args = sys.argv[1:]
    status = json.loads(STATUS.read_text(encoding="utf-8"))
    if not args or args[0] == "status":
        print(json.dumps({k: status[k] for k in (
            "baseline_version", "current_acceptance_status", "accepted_at_local",
            "baseline_pack_digest", "baseline_manifest_sha256", "stale_status_warning",
            "current_citation_surface", "downstream_query_entry")}, ensure_ascii=False, indent=2))
        return 0
    if args[0] == "concept" and len(args) > 1:
        key = args[1].strip().casefold()
        for r in rows(T3_BASE / "concept-registry-v1.1.tsv"):
            blob = "\t".join(str(v) for v in r.values()).casefold()
            if key in blob:
                print(json.dumps({k: r[k] for k in (
                    "concept_id", "canonical_name", "status", "category", "definition",
                    "primary_item_id", "primary_line", "version_digest")}, ensure_ascii=False, indent=2))
                return 0
        print("NOT_FOUND")
        return 2
    if args[0] == "conflict" and len(args) > 1:
        key = args[1].strip().casefold()
        for r in rows(T3_BASE / "conflicts-v1.1.tsv"):
            blob = "\t".join(str(v) for v in r.values()).casefold()
            if key in blob:
                print(json.dumps(r, ensure_ascii=False, indent=2))
                return 0
        print("NOT_FOUND")
        return 2
    print("usage: query_baseline_status.py status | concept <id-or-name> | conflict <id-or-topic>")
    return 2

if __name__ == "__main__":
    raise SystemExit(main())
