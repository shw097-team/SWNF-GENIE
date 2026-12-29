from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "harness"))
sys.path.insert(0, str(ROOT / "implementation"))

from build_control_plane import live_contacts, now_utc, sha256_file, write_json, write_text  # noqa: E402


def main() -> int:
    reads, writes = live_contacts()
    baseline = {
        "captured_at_utc": now_utc(),
        "ticket_id": "CARD5-GUARDRAIL-BINDING-2026-12-29-01",
        "claim_ceiling": "TEST_ENV_ONLY",
        "note": "Additive pre-effect live-contact inventory refresh: all executor/reconciler read paths are listed before first live executor run.",
        "reads": [],
        "writes": [],
    }
    tsv = ["contact_id\tdirection\tpurpose\tpath\texists\tsha256\tbytes\trollback_or_mutation_rule"]
    for cid, purpose, path, rule in reads:
        exists = path.exists()
        sha = sha256_file(path) if exists and path.is_file() else None
        size = path.stat().st_size if exists and path.is_file() else None
        baseline["reads"].append({
            "id": cid, "direction": "READ_ONLY", "purpose": purpose,
            "path": str(path), "exists": exists, "sha256": sha, "bytes": size,
            "rollback": rule,
        })
        tsv.append(f"{cid}\tREAD_ONLY\t{purpose}\t{path}\t{exists}\t{sha or ''}\t{size if size is not None else ''}\t{rule}")
    for cid, purpose, path, rule in writes:
        baseline["writes"].append({
            "id": cid, "direction": "OWN_WRITE_OR_APPEND", "purpose": purpose,
            "path": str(path), "rollback": rule,
        })
        tsv.append(f"{cid}\tOWN_WRITE_OR_APPEND\t{purpose}\t{path}\t{path.exists()}\t\t\t{rule}")
    write_json(ROOT / "state" / "live-contacts-baseline.json", baseline)
    write_text(ROOT / "config" / "LIVE-CONTACTS.tsv", "\n".join(tsv) + "\n")
    write_json(ROOT / "config" / "ROLLBACK-PLAN.json", {
        "schema_version": 1,
        "kind": "CARD5_LIVE_CONTACT_ROLLBACK_PLAN",
        "ticket_id": "CARD5-GUARDRAIL-BINDING-2026-12-29-01",
        "pre_listed_before_effects": True,
        "additive_refresh_before_first_live_executor_run": True,
        "prior_state_is_read_only_except_explicit_append": True,
        "rows": baseline["reads"] + baseline["writes"],
        "shared_receipt_rule": "never rewrite prefix; verify prefix sha before/after; rollback only by compensating append",
        "generated_at_utc": now_utc(),
    })
    print(json.dumps({
        "ok": True,
        "reads": len(baseline["reads"]),
        "writes": len(baseline["writes"]),
        "missing_required_reads": [
            r["id"] for r in baseline["reads"]
            if not r["exists"] and r["id"] not in {"LIVE-28", "LIVE-29", "LIVE-30"}
        ],
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
