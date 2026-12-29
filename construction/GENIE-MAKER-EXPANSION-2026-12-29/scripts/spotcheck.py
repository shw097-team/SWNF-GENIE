#!/usr/bin/env python3
"""Deterministic stratified 5% anchor spotcheck for the claim ledger."""

from __future__ import annotations

import csv
import json
import math
import random
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CLAIM = ROOT / "baseline" / "CLAIM-LEDGER.tsv"
OUT = ROOT / "evidence"
OUT.mkdir(parents=True, exist_ok=True)
SRC_ROOT = Path(
    r"C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\SWNF_Workspace\GENIE MAKER_Workspace\source"
)

with CLAIM.open("r", encoding="utf-8", newline="") as f:
    rows = list(csv.DictReader(f, delimiter="\t"))

by_lane = defaultdict(list)
for r in rows:
    by_lane[r["lane_id"]].append(r)

rng = random.Random(20261229)
sample = []
for lane in sorted(by_lane):
    lane_rows = by_lane[lane]
    k = max(1, math.ceil(0.05 * len(lane_rows)))
    sample.extend(rng.sample(lane_rows, k))

line_cache = {}
def source_lines(name: str):
    if name not in line_cache:
        line_cache[name] = (SRC_ROOT / name).read_text(encoding="utf-8").splitlines()
    return line_cache[name]

checked = passed = 0
out_rows = []
for r in sorted(sample, key=lambda x: (x["lane_id"], x["claim_id"])):
    checked += 1
    lines = source_lines(r["source_file"])
    s, e = int(r["line_start"]), int(r["line_end"])
    text = "\n".join(lines[s - 1 : e]) if 1 <= s <= e <= len(lines) else ""
    ok = bool(text) and r["quote"] in text and len(r["quote"]) <= 180
    if ok:
        passed += 1
    out_rows.append(
        {
            "lane_id": r["lane_id"],
            "claim_id": r["claim_id"],
            "source_file": r["source_file"],
            "line_start": s,
            "line_end": e,
            "quote_sha256": __import__("hashlib").sha256(
                r["quote"].encode("utf-8")
            ).hexdigest(),
            "quote_len": len(r["quote"]),
            "anchor_valid": "PASS" if ok else "FAIL",
            "claim_excerpt": r["claim"][:120],
        }
    )

with (OUT / "SPOTCHECK-5PCT.tsv").open("w", encoding="utf-8", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(out_rows[0].keys()), delimiter="\t")
    w.writeheader()
    w.writerows(out_rows)

summary = {
    "schema_version": 1,
    "kind": "CLAIM_ANCHOR_SPOTCHECK_5PCT",
    "claim_ceiling": "TEST_ENV_ONLY",
    "seed": 20261229,
    "method": "deterministic-stratified-by-lane-5pct",
    "total_claims": len(rows),
    "sample_size": len(sample),
    "sample_pct": round(100 * len(sample) / len(rows), 2),
    "checked": checked,
    "passed": passed,
    "failed": checked - passed,
    "all_pass": checked == passed,
    "output": "evidence/SPOTCHECK-5PCT.tsv",
}
(OUT / "SPOTCHECK-5PCT.json").write_text(
    json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
)
print(json.dumps(summary, ensure_ascii=False))
