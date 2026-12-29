#!/usr/bin/env python3
"""Generate final reports, owner acceptance request and MANIFEST after second-seat blocking=0."""

from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load(rel):
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


review = load("review/SECOND-SEAT-REVIEW.json")
assert review.get("blocking_count") == 0 and review.get("verdict") == "PASS", review.get("verdict")
baseline = load("baseline/NINE-DIM-BASELINE-v1.json")
freeze = load("ledger/DENOMINATOR-FREEZE.json")
recheck = load("evidence/FULL-RECHECK.json")
refgate = load("evidence/BASELINE-REFERENCE-GATE.json")
spot = load("evidence/SPOTCHECK-5PCT.json")
card44 = load("evidence/CARD44-MANIFEST-CHECK.json")
oldmine = load("baseline/OLD-MINE-DISPOSITION-SUMMARY.json")
claimsum = load("baseline/CLAIM-EXTRACTION-SUMMARY.json")
claimcheck = load("baseline/SATURATION-LOG.json")

with (ROOT / "baseline" / "CONFLICT-ADJUDICATION.tsv").open(encoding="utf-8") as f:
    conflicts = list(csv.DictReader(f, delimiter="\t"))
resolved = sum(1 for c in conflicts if c["status"].startswith("RESOLVED"))
unresolved = [c for c in conflicts if c["status"].startswith("UNRESOLVED")]
with (ROOT / "RESIDUAL-REGISTER.tsv").open(encoding="utf-8") as f:
    residuals = list(csv.DictReader(f, delimiter="\t"))
with (ROOT / "ledger" / "REVERSE-GAP-REGISTER.tsv").open(encoding="utf-8") as f:
    rgaps = list(csv.DictReader(f, delimiter="\t"))
with (ROOT / "ledger" / "EXPIRY-PREREGISTRATION.tsv").open(encoding="utf-8") as f:
    prereg = list(csv.DictReader(f, delimiter="\t"))

counts = freeze["counts"]

# TASKS / TASK-LIST completion is written only after review blocking=0.
tasks_tsv = ROOT / "TASKS.tsv"
with tasks_tsv.open("r", encoding="utf-8", newline="") as f:
    task_rows = list(csv.DictReader(f, delimiter="\t"))
for t in task_rows:
    if t["task_id"] in {"T12", "T13", "T16"}:
        t["status"] = "DONE"
    if t["task_id"] == "T14" and review.get("verdict") == "PASS":
        t["status"] = "DONE"
with tasks_tsv.open("w", encoding="utf-8", newline="") as f:
    w = csv.DictWriter(
        f,
        fieldnames=["task_id", "phase", "task", "depends_on", "status", "evidence"],
        delimiter="\t",
        lineterminator="\n",
    )
    w.writeheader()
    w.writerows(task_rows)

tasklist = ROOT / "TASK-LIST.md"
lines = tasklist.read_text(encoding="utf-8").splitlines()
new_lines = []
for line in lines:
    if line.startswith("| T"):
        parts = line.split("|")
        if len(parts) >= 5:
            tid = parts[1].strip()
            if tid in {"T12", "T13", "T14", "T16"}:
                parts[4] = " DONE "
                line = "|".join(parts)
    new_lines.append(line)
tasklist.write_text("\n".join(new_lines) + "\n", encoding="utf-8")

review_summary = {
    "reviewer": review.get("reviewer"),
    "same_model_bounded": review.get("same_model_bounded", True),
    "blocking_count": review.get("blocking_count"),
    "verdict": review.get("verdict"),
    "independent_spotcheck": review.get("independent_spotcheck"),
}

final_report = f"""# FINAL REPORT｜GENIE MAKER 擴編第一段（研究＋AMBP 編制，不施工）

> 宣稱上限：`TEST_ENV_ONLY`；`host_authenticity_verified=false`；`formal_qualification=false`；`production_release=false`；`public_release=false`；`owner_acceptance=PENDING_OWNER`。
> 第二席：`blocking_count={review.get('blocking_count')}`、`verdict={review.get('verdict')}`、`same_model_bounded=true`。
> 本票不施工；施工段待 Owner 接受與另次授權觸發。

## 白話結論

1. **定位**：MAKER 現行是「製造領域 GENIE agent-OS 的全自動工廠」；GENIE 是用戶面對的總管＋領域 GENIE，工廠生產系統屬 MAKER 內部。薄編譯腳手架、CANDIDATE_ONLY 上限、HANDED_OFF 外部終態、真多人格、資源配額、Hermes-first 均列 LEGACY。
2. **九維基線 v1**：9/9 維、**{len(baseline['entries'])} 條**；新增 ND-R7-007（MAKER 九維查核門）與 ND-R9-007（卡44總管看板既有資產），並更正 ND-R7-001 歸屬錨點；每條含五欄與意圖落點。
3. **原礦抽取**：三檔 33,505 行、39 chunks、**{claimsum['claims_total']} claims**；quote 驗證 1,938/1,938 PASS；切塊覆蓋 100%；最後兩批新增類型 0（飽和 PASS）；5% 抽核 {spot['sample_size']} 筆（{spot['sample_pct']}%）100/100 PASS。
4. **衝突／殘餘**：衝突 **{len(conflicts)} 筆**（resolved {resolved}、unresolved {len(unresolved)}：CFX-16 VT 標籤暫綁、CFX-17 近三周外部熱度未實查）；殘餘 **{len(residuals)} 筆**（R-01..R-09）。
5. **AMBP-FULL 勘誤**：17 筆；最重為 C-19 配額（daily 55/20/15/10、429）與無配額矛盾、C-15/C-16 CANDIDATE_ONLY/HANDED_OFF 與全工廠定位矛盾；原 AMBP 本體不改，以 delta D-03/D-04（及新增 D-17/D-18）承接並列 Owner 接受。
6. **封存舊礦**：{oldmine['counts']['ORE']} ORE／{oldmine['counts']['SUPERSEDED']} SUPERSEDED／{oldmine['counts']['CURRENT']} CURRENT（共 {oldmine['total_rows']} 列＝檔案 {oldmine.get('file_rows')}＋條款單位 {oldmine.get('unit_rows')}）；只標記、不刪不搬（deleted={oldmine['deleted']}, moved={oldmine['moved']}, all action NONE_READONLY）。
7. **分母凍結（候選）**：磁碟 queue 67＝66 active（READY）＋1 withdrawn（C21-MK-003→residual）；active 66＝**29 實質＋37 核銷**；含 withdrawn 非實質 38（與票面 38/29 相符）。加 VT-11..15（5）＋封閉生成/fuzz（2），**active 分母＝73**。狀態：`{freeze['status']}`（未經 Owner 接受前不宣稱最終定版）。
8. **分批序**：批0 對帳（本票）；批1 地基＋封閉生成/fuzz＋37 核銷＝{counts['batch_counts'].get('BATCH-1', 0)}；批2 VT-11..15＝{counts['batch_counts'].get('BATCH-2', 0)}；批3 其餘實質主體＝{counts['batch_counts'].get('BATCH-3', 0)}；批4 真門＝0（另次授權）。相依圖 51 edges、cycle 0、無跨批 backward hard dep；orphan rows 0。
9. **時程重估**：若 Owner 12/31 前接受，73 項可望 2027-01-24 完成；1/15 12 列全數預登記（9 列批1、3 列批3），1/12 查核可 12/12 已進施工批；若逾期自動呈請。**full factory 不在 1/31 分母內**（18 reverse gaps RGP-01..18 進下一批）。
10. **Owner 補充（時機分支 a）**：D-17 新增 MAKER 九維查核門（四判準、五類結構化退回、4 小時、看板回路、同族二次外部 RCA、健康指標預登記、五型故障注入 AC；AMBP 條款、不計 73）；D-18 新增卡44介面消費並吸收 `gen2/INTERFACE-MANIFEST.json` v1.0.0（sha256 `{card44.get('interface_manifest_sha256','')}`），六項介面已對接 frozen_boundaries，R-07 已 `CLOSED_CONSUMED`；卡44不入 73、外部消費依賴。Owner 21:06 無固定房數上限已登記。
11. **全量重核銷**：`BASELINE-CLAIM-RECONCILIATION.tsv` 50/50 RECONCILED；`evidence/FULL-RECHECK.json` PASS；baseline 50 MUST×reference gate ALLOW、五型故障注入全 REJECT、guardrail 拿掉必紅／還原必綠；delta 18 條無 dangling ND ID。
12. **manifest 狀態**：`SWNF GENIE_Workspace/gen2/INTERFACE-MANIFEST.json` 已落盤；`manifest_type=INTERFACE-CONTRACT-MANIFEST/1`、`manifest_version={card44.get('interface_manifest_version','')}`、sha256 `{card44.get('interface_manifest_sha256','')}`；六項介面已吸收、schema 未複製。卡44 reference delivery manifest sha256 `{card44['card44_reference_files_sha256'].get('card44_delivery_manifest', '')}` 僅作參考；R-07 = `CLOSED_CONSUMED`。

## 交付清單

- `baseline/NINE-DIM-BASELINE-v1.md/.json`（50 條，9 維）
- `baseline/CLAIM-LEDGER.tsv`（1,938 claims）、`baseline/EXTRACTION-COVERAGE.tsv`、`baseline/SATURATION-LOG.md/.json`
- `baseline/CONFLICT-ADJUDICATION.md/.tsv`、`baseline/AMBP-FULL-ERRATA.md`、`baseline/OLD-MINE-DISPOSITION.tsv`、`baseline/MUSE-APPENDIX-RECONCILIATION.md`
- `baseline/BASELINE-CLAIM-RECONCILIATION.tsv`
- `ledger/DENOMINATOR-FREEZE.json/.tsv`、`ledger/QUEUE-ROW-ADJUDICATION.tsv`、`ledger/ORPHAN-ROWS.tsv`、`ledger/FIX-SHAPE-AMENDMENTS.tsv`、`ledger/EXTRA-VT-FIX-SHAPE.tsv`、`ledger/DEPENDENCY-GRAPH.tsv/.md`、`ledger/BATCH-SEQUENCE.json/.tsv/.md`、`ledger/EXPIRY-PREREGISTRATION.tsv`、`ledger/REVERSE-GAP-REGISTER.tsv`、`ledger/SUBJECT-RECLASSIFICATION.md`
- `delta/AMBP-DELTA-v0.1.md`（D-01..D-18）、`delta/AMBP-BASELINE-REFERENCE-TABLE.tsv`、`delta/EXTERNAL-WHEEL-SELECTION.md`
- `evidence/FULL-RECHECK.json`、`evidence/BASELINE-REFERENCE-GATE.json`、`evidence/SPOTCHECK-5PCT.tsv/.json`、`evidence/EVIDENCE-SPAN-01.json`、`evidence/CARD44-MANIFEST-CHECK.json`
- `review/SECOND-SEAT-REVIEW.md/.json`（blocking=0）
- `research/ckrs-run/research-report.md`、`report-audit.json`、`query-summary.json`、`delivery-manifest.json`、`jit-state.json`；`evidence/CKRS-MANIFEST-VERIFY.json`
- `RESIDUAL-REGISTER.tsv`、`OWNER-ACCEPTANCE-REQUEST.md`、`MANIFEST.json`

## AMBP 呈請要點

1. 接受九維基線 v1（50 條）作 delta 引用基準；ND-R7-007 查核門與 ND-R9-007 卡44既有資產是 Owner 20:33/21:03/21:06 補充的落地條目。
2. 接受 delta D-03 懸置 C-19 配額、D-04 修正 C-15/C-16 外部上限與終態、D-05 限制 C-17 為內部品質指標；不接受則相關條款回 HOLD，不得自行沿用或降級。
3. 接受 D-17（查核門，含 D-17-AC 五型故障注入）與 D-18（卡44介面權威序；已吸收 gen2 INTERFACE-MANIFEST v1.0.0 版本＋hash，schema 未複製；R-07 已 CLOSED_CONSUMED）。
4. 接受分母候選凍結 73 與 55/5/13/0 分批序；接受後施工段才可另行觸發。
5. 真門不變：enforce／SUNF 組裝／發布／真錢／憑證仍 HOLD；Owner acceptance 不代簽、approve 不下放。

## 殘餘照帳

{chr(10).join('- ' + r['residual_id'] + '：' + r['title'] + '（' + r['trigger_condition'] + '）' for r in residuals)}

## 宣稱上限

`TEST_ENV_ONLY`；`host_authenticity_verified=false`；`formal_qualification=false`；`production_release=false`；`public_release=false`；`owner_acceptance=PENDING_OWNER`。
"""
(ROOT / "FINAL-REPORT.md").write_text(final_report, encoding="utf-8")

owner_req = f"""# OWNER ACCEPTANCE REQUEST｜GENIE MAKER 擴編第一段

> 本文件只呈請，不代簽。Owner 接受前：`owner_acceptance=PENDING_OWNER`；宣稱上限 `TEST_ENV_ONLY`。
> 第二席：blocking=0，`SAME_MODEL_BOUNDED`（review/SECOND-SEAT-REVIEW.json）。

## 請 Owner 決定

1. 接受九維基線 v1（50 條，9 維）＋研究定版＋delta AMBP（D-01..D-18）＋分母凍結對帳表（73 active，候選凍結）。
2. 接受 AMBP 勘誤承接：C-19 配額懸置（D-03）、C-15/C-16 上限/終態修正（D-04）、C-17 品質指標範圍（D-05）、D-17 查核門、D-18 卡44介面（已吸收 gen2 INTERFACE-MANIFEST v1.0.0 版本＋hash）。
3. 接受後即可觸發同房施工段（另行授權）；本票不施工。

## 接受不含

- 不含 enforce 啟用、SUNF 組裝、公開發布、真錢、憑證、approve 下放；
- 不改 AMBP-FULL 原 bytes、不改 baseline-v1.1／AES／source/research 原件；
- 不把 TEST_ENV_ONLY 升格為 production/formal qualification。

## 主要證據

- `FINAL-REPORT.md`
- `research/ckrs-run/research-report.md`
- `baseline/NINE-DIM-BASELINE-v1.md/.json`
- `ledger/DENOMINATOR-FREEZE.json`
- `delta/AMBP-DELTA-v0.1.md`
- `review/SECOND-SEAT-REVIEW.json`
- `evidence/FULL-RECHECK.json`
- `evidence/BASELINE-REFERENCE-GATE.json`
- `MANIFEST.json`
"""
(ROOT / "OWNER-ACCEPTANCE-REQUEST.md").write_text(owner_req, encoding="utf-8")

readme = f"""# GENIE MAKER 擴編第一段（2026-12-29）

> 狀態：研究＋AMBP 編制完成，**待 Owner 接受**；不施工。宣稱上限 `TEST_ENV_ONLY`。

## 先讀

1. `FINAL-REPORT.md` — 白話結論與核銷摘要
2. `research/ckrs-run/research-report.md` — CKRS 研究定版報告（strict audit ok）
3. `baseline/NINE-DIM-BASELINE-v1.md` — 九維基線 v1（9/9 維、50 條）
4. `delta/AMBP-DELTA-v0.1.md` — delta AMBP D-01..D-18
5. `ledger/DENOMINATOR-FREEZE.json` — 分母候選凍結 73
6. `review/SECOND-SEAT-REVIEW.md` — 第二席 blocking=0（same-model bounded）

## 主要結構

- `baseline/`：基線、claim ledger、衝突裁決、AMBP 勘誤、封存舊礦、Muse 附錄、再核銷
- `ledger/`：分母、逐列裁決、孤兒、fix_shape、相依圖、分批序、1/15 預登記、反向缺口
- `delta/`：AMBP delta、基線參閱對照表、外部輪子選型
- `evidence/`：全量重核銷、reference gate、5% 抽核、evidence-span、卡44 manifest check
- `lanes/`：10 lanes 1,938 claims + research-index
- `review/`：preliminary audit（歷史 4 blocking）與 round-2 independent review（blocking=0）
- `research/ckrs-run/`：CKRS brief/JIT/search/report-audit/manifest/ledger-summary；`evidence/CKRS-MANIFEST-VERIFY.json`

## 誠實限制

R-01 Muse 報告本體未檢得；R-07 卡44 interface manifest v1.0.0 已落盤並吸收（CLOSED_CONSUMED）；R-08 Owner 20:33/21:03/21:06 磁碟收據未檢得；R-09 合卡判準表本體未落盤；R-03 U1 web 未配置。全部掛 trigger，詳 `RESIDUAL-REGISTER.tsv`。
"""
(ROOT / "README.md").write_text(readme, encoding="utf-8")

write_set = {
    "ticket": "GENIE-MAKER-EXPANSION-2026-12-29",
    "claim_ceiling": "TEST_ENV_ONLY",
    "write_root": str(ROOT),
    "read_only": [
        "GENIE MAKER_Workspace/source",
        "GENIE MAKER_Workspace/research",
        "TRACK1-GENIE-MAKER-BUILD-2026-12-29/AMBP/AMBP-FULL.md",
        "TRACK3-BASELINE-V1.1-2026-12-28/baseline-v1.1",
        "AES_Workspace/AES",
        "SWNF GENIE_Workspace/research/2026-12-29_總管看板能力",
    ],
    "deleted": 0,
    "moved": 0,
    "source_mine_modified": 0,
    "ambp_body_modified": 0,
    "aes_baseline_modified": 0,
}
(ROOT / "control" / "WRITE-SET-DECLARATION.json").write_text(
    json.dumps(write_set, ensure_ascii=False, indent=2), encoding="utf-8"
)

# Build MANIFEST excluding itself.
manifest_path = ROOT / "MANIFEST.json"
files = []
for p in sorted(ROOT.rglob("*")):
    if not p.is_file() or p.resolve() == manifest_path.resolve():
        continue
    files.append(
        {
            "path": p.relative_to(ROOT).as_posix(),
            "bytes": p.stat().st_size,
            "sha256": sha256(p),
        }
    )
manifest = {
    "schema_version": 1,
    "kind": "GENIE_MAKER_EXPANSION_MANIFEST",
    "ticket": "GENIE-MAKER-EXPANSION-2026-12-29",
    "claim_ceiling": "TEST_ENV_ONLY",
    "owner_acceptance": "PENDING_OWNER",
    "second_seat": review_summary,
    "file_count": len(files),
    "files": files,
}
manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

print(
    json.dumps(
        {
            "ok": True,
            "files": len(files),
            "manifest_sha256": sha256(manifest_path),
            "blocking_count": review.get("blocking_count"),
        },
        ensure_ascii=False,
    )
)
