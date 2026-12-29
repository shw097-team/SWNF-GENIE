# PLAN — 軌三 baseline-v1.1 消費閉環增量版全量

**Goal**：`G-T3-BASELINE-ACTIVATION-2026-12-29`｜**Plan**：`P-T3-BASELINE-ACTIVATION-R1`｜**模式**：JIT × HARNESS × LOOP × dynamic DAG

## 範圍與不變量

- 先核銷既有證據，再只做增量；不重做已完成提取、不重編基線、不改 v1/v1.1 bytes。
- 真值層（源礦正本、Owner 接受收據、兩件真工單、卡54 九維草稿快照）優先於衍生層；衍生文件不得自證。
- 取樣分層、分母分開、n/effective n 分列；樣本不足或無法核對記 `UNKNOWN`／降格，不是停工理由。
- 誤處置 >5% 整批退回；無配額、無 LOOP 上限；未收斂先自我 RCA 再續跑。

## 動態 DAG

| 節點 | 任務 | 依賴 | 主要產物 | 出口 |
|---|---|---|---|---|
| N00 | T3BA-00 開工控制面、範圍對帳、must-pass 凍結、真值層快照 | — | `GOAL.md`、`PLAN.md`、`TASKS.tsv`、`TASK_LIST.md`、`SCOPE-RECONCILIATION.md`、`MUST-PASS-FREEZE.json`、`control/start-snapshot.json` | 可重算 snapshot；原生 goal 無 budget |
| N01 | T3BA-01 真值層原始對照：306 分層抽 n=60＋21 衝突全查＋源礦登記 digest/路徑 | N00 | `evidence/truth-layer-audit/**` | 對照結果逐筆入帳；不符降格＋治理候選 |
| N02 | T3BA-02 軌一 activation 逐項核銷＋品質兩項深核 | N01 | `evidence/activation-reconcile/**` | 成立／降標／重做；FN 與衝突二輪實質判定 |
| N03 | T3BA-03 真消費者盲測升級形 | N01 | `evidence/blind-consumer/**` | 卡44/54/55 問卷先封答案；獨立上下文盲答；抓取/誤答分開 |
| N04 | T3BA-04 真工單合規化＋下游釘版核銷 | N01 | `evidence/workorders/**` | 修復佇列、凍結語料、漂移五數真事件版、釘版／delta trigger |
| N05 | T3BA-05 治理／飛輪／provenance 升格首跑 | N02,N04 | `evidence/governance/**` | 真件／演練分欄；provenance 通道＋首批；不升格現行基線 |
| N06 | T3BA-06 S3 軌三格刷新＋卡18 九門回寫 | N04,N05 | `evidence/s3/**` | 格 PASS≠S3 過門；不替其他軌補證據；卡16/18/25 回寫形狀 |
| N07 | T3BA-07 殘餘處置＋接受狀態權威登記 | N02,N04,N05 | `evidence/residuals/**`、`evidence/acceptance/**` | R-T3-02/04/05B 逐筆；四欄位；下游查詢入口 |
| N08 | T3BA-08 第二席複核＋封存讀回還原 | N00–N07 | `second-seat/**`、`seal/**` | blocking→0；archive 讀回＋隔離還原 byte-identical |
| N09 | T3BA-09 共用帳 append 核銷＋HANDOFF／接受卡／成本／UNKNOWN | N08 | `state/shared-receipt/**`、`HANDOFF.md`、`ACCEPTANCE-CARD.md`、`FINAL-REPORT.md`、`EXIT-GATE.json` | append 後讀回行數與 digest、末行核銷；停等 Owner 一次 |

## LOOP / HARNESS

每輪：盤點核銷→機器檢查／原始對照→獨立審查→研究補證→RCA→修補→回歸→驗收。
任何 must-pass 失敗：同批退回，找規則／檢查器缺口，修機制後重抽；每 5 輪未收斂寫入 `control/loop-log.jsonl` 並自我 RCA，不因輪數停工。
Harness 以單一入口 `scripts/run_all.py` 串起可重算檢查；所有結論源自 receipt／digest。

## 真門與升級

- 異碟授權、大版本治理、跨軌寫入：統一出呈請包＋殘餘四欄位，不卡本票。
- 只在意圖矛盾、不可逆、真錢、對外發布、Owner 權限門五類升級；本次不觸發，停點只等最終一次接受。
- S3 全局判定、Gen2、enforce、SUNF 組裝、異碟仍非同票授權。
