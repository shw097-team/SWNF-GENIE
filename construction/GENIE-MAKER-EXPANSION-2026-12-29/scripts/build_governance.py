#!/usr/bin/env python3
"""Build old-mine disposition and machine-readable conflict/errata ledgers."""

from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SWNF = Path(r"C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\SWNF_Workspace")
GM = SWNF / "GENIE MAKER_Workspace"
BASE = ROOT / "baseline"
BASE.mkdir(parents=True, exist_ok=True)


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


rows = []
for p in sorted((GM / "source").glob("*")):
    if p.is_file():
        rows.append(
            {
                "disposition_id": f"OLD-ORE-{len(rows)+1:03d}",
                "path": str(p),
                "unit": "file",
                "disposition": "ORE",
                "bytes": p.stat().st_size,
                "sha256": sha256(p),
                "action": "NONE_READONLY",
                "basis": "原礦正本，只作來源查證；非正式規格；資料庫鏡像排除",
            }
        )

for p in sorted(q for q in (GM / "research").rglob("*") if q.is_file()):
    rows.append(
        {
            "disposition_id": f"OLD-SUP-{len(rows)+1:03d}",
            "path": str(p),
            "unit": "file",
            "disposition": "SUPERSEDED",
            "bytes": p.stat().st_size,
            "sha256": sha256(p),
            "action": "NONE_READONLY",
            "basis": "12-12 研究三包；只作索引與對帳基準，薄定位不直接繼承為規格",
        }
    )

current_files = [
    (
        SWNF / "TRACK1-GENIE-MAKER-BUILD-2026-12-29" / "AMBP" / "AMBP-FULL.md",
        "AMBP 本體現行但含 ERR-01..15 勘誤；不重編，只由 delta 承接",
    ),
    (
        SWNF / "TRACK3-BASELINE-V1.1-2026-12-28" / "baseline-v1.1" / "BASELINE-V1.1.md",
        "設計基線本體現行；MAKER 範圍上限由 Owner 18:24 擴編，bytes 不改",
    ),
    (
        SWNF / "TRACK3-BASELINE-V1.1-2026-12-28" / "baseline-v1.1" / "conflicts-v1.1.tsv",
        "21 衝突現行口徑；CF-17/18 無配額直接支撐本票",
    ),
    (
        SWNF / "TRACK3-BASELINE-V1.1-2026-12-28" / "baseline-v1.1" / "threshold-table-v1.1.tsv",
        "品質門保留、配額清除；TH-14/TH-17 現行",
    ),
    (
        SWNF / "TRACK3-BASELINE-V1.1-2026-12-28" / "baseline-v1.1" / "ledger-semantics-v1.1.json",
        "單一收據帳、ERC 四態、無配額／無 elapsed／無 loop 上限語意",
    ),
    (
        SWNF / "TRACK3-BASELINE-V1.1-2026-12-28" / "baseline-v1.1" / "contract-matrix-v1.1.tsv",
        "五件家族 20 格契約矩陣現行",
    ),
    (
        Path(r"C:\Projects\Agent_Workspace\AES_Workspace\CARD21-B-LEDGER-2026-12-29\queues\MAKER-INPUT-QUEUE.tsv"),
        "MAKER 輸入佇列載體（67 資料列＝66 active＋1 withdrawn）；本票逐列重判",
    ),
    (
        Path(r"C:\Projects\Agent_Workspace\AES_Workspace\CARD21-B-LEDGER-2026-12-29\CLOSEOUT-REPORT.md"),
        "卡21 結案與佇列簽收現行證據",
    ),
]

for p, basis in current_files:
    rows.append(
        {
            "disposition_id": f"OLD-CUR-{len(rows)+1:03d}",
            "path": str(p),
            "unit": "file",
            "disposition": "CURRENT",
            "bytes": p.stat().st_size,
            "sha256": sha256(p),
            "action": "NONE_READONLY",
            "basis": basis,
        }
    )

superseded_units = [
    (
        SWNF / "TRACK1-GENIE-MAKER-BUILD-2026-12-29" / "AMBP" / "AMBP-FULL.md",
        "C-15 (lines 85-86,149)",
        "CANDIDATE_ONLY 上限；本票由 delta D-04 取代，原文保留",
    ),
    (
        SWNF / "TRACK1-GENIE-MAKER-BUILD-2026-12-29" / "AMBP" / "AMBP-FULL.md",
        "C-16 (lines 87,150)",
        "HANDED_OFF 舊外部終態；保留內部 handoff，不再作終態",
    ),
    (
        SWNF / "TRACK1-GENIE-MAKER-BUILD-2026-12-29" / "AMBP" / "AMBP-FULL.md",
        "C-17 (lines 88,151,178)",
        "正式退回率作終態／單一成功門檻；降為內部品質指標",
    ),
    (
        SWNF / "TRACK1-GENIE-MAKER-BUILD-2026-12-29" / "AMBP" / "AMBP-FULL.md",
        "C-19 (lines 75-76,153)",
        "LAFE daily 55/20/15/10 配額與 429；與無配額衝突，delta D-03 懸置",
    ),
    (
        Path(r"C:\Projects\Agent_Workspace\AES_Workspace\CARD21-B-LEDGER-2026-12-29\queues\MAKER-INPUT-QUEUE.tsv"),
        "C21-MK-003 / HCS-S1-007 row",
        "WITHDRAWN_TO_RESIDUAL_BY_C21_R_TIE；不列入 66 active 分母",
    ),
]
for p, unit, basis in superseded_units:
    rows.append(
        {
            "disposition_id": f"OLD-SUP-{len(rows)+1:03d}",
            "path": str(p),
            "unit": unit,
            "disposition": "SUPERSEDED",
            "bytes": "",
            "sha256": "",
            "action": "NONE_READONLY",
            "basis": basis,
        }
    )

with (BASE / "OLD-MINE-DISPOSITION.tsv").open("w", encoding="utf-8", newline="") as f:
    w = csv.DictWriter(
        f,
        fieldnames=[
            "disposition_id",
            "path",
            "unit",
            "disposition",
            "bytes",
            "sha256",
            "action",
            "basis",
        ],
        delimiter="\t",
    )
    w.writeheader()
    w.writerows(rows)

counts = {}
for r in rows:
    counts[r["disposition"]] = counts.get(r["disposition"], 0) + 1
(BASE / "OLD-MINE-DISPOSITION-SUMMARY.json").write_text(
    json.dumps(
        {
            "schema_version": 1,
            "claim_ceiling": "TEST_ENV_ONLY",
            "counts": counts,
            "total_rows": len(rows),
            "file_rows": sum(1 for r in rows if r["bytes"] != ""),
            "unit_rows": sum(1 for r in rows if r["bytes"] == ""),
            "actions": {"NONE_READONLY": len(rows)},
            "deleted": 0,
            "moved": 0,
            "mirror_excluded": True,
        },
        ensure_ascii=False,
        indent=2,
    ),
    encoding="utf-8",
)
print(json.dumps({"ok": True, "counts": counts, "total": len(rows)}, ensure_ascii=False))
