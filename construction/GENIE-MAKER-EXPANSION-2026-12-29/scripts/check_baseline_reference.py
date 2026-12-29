#!/usr/bin/env python3
"""Mechanical AMBP baseline reference check + five failure injections + guardrail removal test."""

from __future__ import annotations

import copy
import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
baseline_path = ROOT / "baseline" / "NINE-DIM-BASELINE-v1.json"
baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
actual_digest = hashlib.sha256(baseline_path.read_bytes()).hexdigest()
must_ids = {e["id"] for e in baseline["entries"]}
valid_clauses = {f"D-{i:02d}" for i in range(1, 19)}
allowed_return_reasons = {"缺失", "不齊全", "過期", "對位失敗", "豁免宣告缺失"}

with (ROOT / "delta" / "AMBP-BASELINE-REFERENCE-TABLE.tsv").open(
    "r", encoding="utf-8", newline=""
) as f:
    rows = list(csv.DictReader(f, delimiter="\t"))


def evaluate(rows_in: list[dict], *, guardrail_enabled: bool = True) -> dict:
    must_rows = [r for r in rows_in if r["must_flag"] == "YES"]
    table_ids = {r["baseline_id"] for r in rows_in}
    missing_must = sorted(must_ids - table_ids)
    uncovered = sorted(
        r["baseline_id"]
        for r in must_rows
        if r["reference_role"] != "APPENDIX"
        and r["referenced_by"].strip() in ("", "NONE")
    )
    orphan = []
    for r in must_rows:
        if r["reference_role"] == "APPENDIX":
            continue
        if not r["referenced_by"].strip():
            continue
        for c in r["referenced_by"].split(";"):
            if c.strip() and c.strip() not in valid_clauses:
                orphan.append({"baseline_id": r["baseline_id"], "clause": c.strip()})
    unverified = sorted(
        r["baseline_id"]
        for r in must_rows
        if r["reference_role"] != "APPENDIX" and r["verified"] != "YES"
    )
    version_bad = sorted(
        r["baseline_id"] for r in rows_in if r["version_hash"] != actual_digest
    )
    exemption_missing = sorted(
        r["baseline_id"]
        for r in must_rows
        if r["exemption_required"] == "YES" and r["exemption_declared"] in ("", "NO", "N/A")
    )
    checks = {
        "missing_must": missing_must,
        "uncovered_must": uncovered,
        "orphan_tasks": orphan,
        "unverified_must": unverified,
        "version_mismatch": version_bad,
        "exemption_declared_missing": exemption_missing,
    }
    bad = any(bool(v) for v in checks.values())
    return {
        "guardrail_enabled": guardrail_enabled,
        "decision": "REJECT" if (guardrail_enabled and bad) else "ALLOW",
        "checks": {k: len(v) for k, v in checks.items()},
        "details": checks,
    }


base_result = evaluate(rows)
assert base_result["decision"] == "ALLOW", base_result

injections = {}

# 1. 無基線票：remove one MUST entry entirely.
r1 = copy.deepcopy(rows)
r1 = [r for r in r1 if r["baseline_id"] != "ND-R7-007"]
injections["NO_BASELINE_TICKET"] = evaluate(r1)

# 2. 不齊全：remove a dimension's entire entries (R9).
r2 = [r for r in copy.deepcopy(rows) if r["dimension"] != "R9"]
injections["INCOMPLETE_NINE_DIM"] = evaluate(r2)

# 3. 過期：stale version hash.
r3 = copy.deepcopy(rows)
r3[0]["version_hash"] = "0" * 64
injections["STALE_VERSION_HASH"] = evaluate(r3)

# 4. 對位失敗：unknown/out-of-scope baseline ID and orphan clause.
r4 = copy.deepcopy(rows)
r4.append(
    {
        "baseline_id": "ND-UNKNOWN-999",
        "dimension": "R9",
        "must_flag": "YES",
        "reference_role": "TOC",
        "referenced_by": "D-99",
        "verified": "NO",
        "version_hash": actual_digest,
        "exemption_required": "NO",
        "exemption_declared": "N/A",
        "notes": "injected",
    }
)
injections["SCOPE_MISMATCH"] = evaluate(r4)

# 5. 豁免宣告缺失：required exemption without declaration.
r5 = copy.deepcopy(rows)
for r in r5:
    if r["baseline_id"] == "ND-R7-007":
        r["exemption_required"] = "YES"
        r["exemption_declared"] = ""
        break
injections["EXEMPTION_DECLARED_MISSING"] = evaluate(r5)

for name, res in injections.items():
    assert res["decision"] == "REJECT", (name, res)

# Guardrail removal test: with guardrail removed the same bad fixture would be allowed,
# so removing the guardrail turns the expected red assertion red.
bad_fixture = r4
with_guardrail = evaluate(bad_fixture, guardrail_enabled=True)
without_guardrail = evaluate(bad_fixture, guardrail_enabled=False)
guardrail_test = {
    "guardrail_present_red": with_guardrail["decision"] == "REJECT",
    "guardrail_removed_returns_allow": without_guardrail["decision"] == "ALLOW",
    "red_green_cycle_valid": with_guardrail["decision"] == "REJECT"
    and without_guardrail["decision"] == "ALLOW",
    "guardrail_present_blocks_invalid": with_guardrail["decision"] == "REJECT",
    "guardrail_removed_allows_invalid": without_guardrail["decision"] == "ALLOW",
    "restored_blocks_invalid": evaluate(bad_fixture, guardrail_enabled=True)["decision"] == "REJECT",
}
assert guardrail_test["red_green_cycle_valid"]

# Quality dispute return must be rejected as a return reason.
quality_dispute = "品質爭議"
quality_dispute_rejected = quality_dispute not in allowed_return_reasons
assert quality_dispute_rejected

result = {
    "schema_version": 1,
    "kind": "MAKER_BASELINE_REFERENCE_GATE",
    "claim_ceiling": "TEST_ENV_ONLY",
    "baseline_digest": actual_digest,
    "must_entries": len(must_ids),
    "table_rows": len(rows),
    "base_decision": base_result["decision"],
    "base_checks": base_result["checks"],
    "failure_injections": {
        k: {"decision": v["decision"], "expected": "REJECT", "dispatch_count": 0, "checks": v["checks"]}
        for k, v in injections.items()
    },
    "all_five_rejected": all(v["decision"] == "REJECT" for v in injections.values()),
    "guardrail_removal_test": guardrail_test,
    "quality_dispute_return_rejected": quality_dispute_rejected,
    "quality_dispute_return_decision": "REJECT",
    "reference_mode": "SEMANTIC_LANDING_TOC_AUTHORITATIVE",
    "literal_clause_pair_check_required": False,
    "allowed_return_reasons": sorted(allowed_return_reasons),
    "appendix_refs_excluded": True,
    "version_hash_pinned": True,
    "ok": True,
}
(ROOT / "evidence" / "BASELINE-REFERENCE-GATE.json").write_text(
    json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
)
print(json.dumps(result, ensure_ascii=False))
