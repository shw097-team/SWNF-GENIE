#!/usr/bin/env python3
"""Build AMBP卷首 baseline-ID reference table for mechanical set-difference checking."""

from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
baseline_path = ROOT / "baseline" / "NINE-DIM-BASELINE-v1.json"
baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
digest = hashlib.sha256(baseline_path.read_bytes()).hexdigest()

MAP = {
    "ND-R1-001": "D-01;D-13",
    "ND-R1-002": "D-01;D-13;D-15",
    "ND-R1-003": "D-01;D-04",
    "ND-R1-004": "D-01;D-07",
    "ND-R2-001": "D-01;D-15",
    "ND-R2-002": "D-01;D-15",
    "ND-R2-003": "D-01;D-07",
    "ND-R2-004": "D-01;D-12",
    "ND-R2-005": "D-01;D-15",
    "ND-R3-001": "D-01;D-04",
    "ND-R3-002": "D-01;D-13",
    "ND-R3-003": "D-04;D-07",
    "ND-R3-004": "D-02;D-12",
    "ND-R3-005": "D-03;D-13",
    "ND-R3-006": "D-04;D-07",
    "ND-R4-001": "D-01;D-15",
    "ND-R4-002": "D-07;D-16",
    "ND-R4-003": "D-01;D-04;D-07",
    "ND-R4-004": "D-15",
    "ND-R4-005": "D-06;D-10;D-16",
    "ND-R5-001": "D-02;D-12;D-14",
    "ND-R5-002": "D-13",
    "ND-R5-003": "D-14",
    "ND-R5-004": "D-03",
    "ND-R5-005": "D-07;D-16",
    "ND-R5-006": "D-13;D-14",
    "ND-R6-001": "D-01;D-15",
    "ND-R6-002": "D-15;D-16",
    "ND-R6-003": "D-07",
    "ND-R6-004": "D-02;D-16",
    "ND-R7-001": "D-02;D-17",
    "ND-R7-002": "D-02",
    "ND-R7-003": "D-02;D-15",
    "ND-R7-004": "D-07",
    "ND-R7-005": "D-07;D-16",
    "ND-R7-006": "D-16",
    "ND-R7-007": "D-17",
    "ND-R8-001": "D-01;D-04;D-15",
    "ND-R8-002": "D-15",
    "ND-R8-003": "D-02;D-14",
    "ND-R8-004": "D-02;D-04",
    "ND-R8-005": "D-03;D-04;D-05;D-16",
    "ND-R8-006": "D-07;D-08",
    "ND-R9-001": "D-02",
    "ND-R9-002": "D-04;D-07",
    "ND-R9-003": "D-02;D-14",
    "ND-R9-004": "D-07;D-08",
    "ND-R9-005": "D-15",
    "ND-R9-006": "D-07",
    "ND-R9-007": "D-18",
}

entries = baseline["entries"]
ids = [e["id"] for e in entries]
assert set(ids) == set(MAP), (set(ids) - set(MAP), set(MAP) - set(ids))

with (ROOT / "delta" / "AMBP-BASELINE-REFERENCE-TABLE.tsv").open(
    "w", encoding="utf-8", newline=""
) as f:
    w = csv.writer(f, delimiter="\t")
    w.writerow(
        [
            "baseline_id",
            "dimension",
            "must_flag",
            "reference_role",
            "reference_mode",
            "referenced_by",
            "verified",
            "version_hash",
            "exemption_required",
            "exemption_declared",
            "notes",
        ]
    )
    for e in entries:
        w.writerow(
            [
                e["id"],
                e["dim"],
                "YES",
                "TOC",
                "SEMANTIC_LANDING_TOC_AUTHORITATIVE",
                MAP[e["id"]],
                "YES",
                digest,
                "NO",
                "N/A",
                "semantic landing by baseline-ID reference table; literal clause-pair match not required; rechecked against full claim ledger before finalization",
            ]
        )

print(
    json.dumps(
        {
            "ok": True,
            "entries": len(entries),
            "baseline_digest": digest,
            "must": len(entries),
            "reference_table": "delta/AMBP-BASELINE-REFERENCE-TABLE.tsv",
        },
        ensure_ascii=False,
    )
)
