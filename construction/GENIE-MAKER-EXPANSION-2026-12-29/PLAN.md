# PLAN｜GENIE MAKER 擴編第一段

**Goal**：`G-GENIE-MAKER-EXPANSION-2026-12-29`｜**Plan**：`P-GENIE-MAKER-EXPANSION-R1`

> 動態 DAG 由 CKRS `brief → jit-init → jit-advance` 管理；本表為本票工作分解，不替代 JIT 狀態。

| 階段 | 工作 | 依賴 | 退出證據 |
|---|---|---|---|
| P00 | 設置 Goal/Plan/TASKS/TASK-LIST、授權範圍、CKRS brief/JIT、寫入邊界 | 無 | `GOAL.md`、`PLAN.md`、`TASKS.tsv`、`control/`、`research/ckrs-run/brief.json`、`jit-state.json` |
| P01 | 原礦三檔切塊；原生多子代理並行抽取主張表（類型／錨點／日期／法位）；研究三包只做索引對帳 | P00 | `lanes/claims/**`、`baseline/EXTRACTION-COVERAGE.tsv`、`LOOP-LOG.md` |
| P02 | 四方對帳（意圖總表／AMBP-FULL／baseline-v1.1／18:23 後定案）；裁決衝突；列未裁決 | P01 | `baseline/CLAIM-LEDGER.tsv`、`baseline/CONFLICT-ADJUDICATION.tsv`、`RESIDUAL-REGISTER.tsv` |
| P03 | 九維基線 v1（九維×五欄、ID、意圖落點三選一）；封存舊礦三態；AMBP-FULL 勘誤；Muse 附錄對帳 | P02 | `baseline/NINE-DIM-BASELINE-v1.md/.json`、`OLD-MINE-DISPOSITION.tsv`、`AMBP-FULL-ERRATA.md` |
| P04 | 佇列分母對帳凍結（基線門住）：66+VT5+2、withdrawn 外計、逐列主體重判、孤兒、相依圖、fix_shape、分批序、時程 | P03 | `ledger/DENOMINATOR-FREEZE.*`、`QUEUE-ROW-ADJUDICATION.tsv`、`DEPENDENCY-GRAPH.*`、`FIX-SHAPE-AMENDMENTS.tsv`、`BATCH-SEQUENCE.tsv` |
| P05 | 反向缺口登記、1/15 預登記、delta AMBP、外部輪子選型 | P04 | `ledger/REVERSE-GAP-REGISTER.tsv`、`ledger/EXPIRY-PREREGISTRATION.tsv`、`delta/AMBP-DELTA-v0.1.md`、`delta/EXTERNAL-WHEEL-SELECTION.md` |
| P06 | 第二席獨立審查、5% 錨點抽核、JIT/report-audit/manifest 驗證、blocking 修補與回歸 | P05 | `review/SECOND-SEAT-REVIEW.*`、`evidence/SPOTCHECK-5PCT.*`、`research/ckrs-run/*` |
| P07 | 最終打包、殘餘照帳、Owner 接受呈請（不代簽） | P06 | `OWNER-ACCEPTANCE-REQUEST.md`、`FINAL-REPORT.md`、`MANIFEST.json` |
| P08 | Owner Supplemental：查核門 D-17、卡44介面 D-18、基線 2 條、殘餘 3 行、全量重核銷 | P06 | baseline 50 條、delta 18 條、`evidence/FULL-RECHECK.json`、第二席複審 blocking=0 |
