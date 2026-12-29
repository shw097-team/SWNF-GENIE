# PRELIMINARY AUDIT｜GENIE MAKER 擴編第一段（第二席 preliminary）

> **Snapshot**：`2026-12-29T13:16:49Z`（只讀審查；之後檔案仍可能變動）
> **Verdict**：`BLOCKED`｜**blocking_count = 4**
> **宣稱上限**：`TEST_ENV_ONLY`；本審查不修改受審檔案，只寫本 MD 與同名 JSON。

## 白話結論

九維基線本體、抽取覆蓋、5% 錨點、66 列重判、73 分母、29 列 fix_shape、相依圖無環與 AMBP 勘誤主體都已成形；但仍有 **4 個 blocking** 必須修掉，不能宣告 PASS：

1. **BLK-01 `AMBP-DELTA-v0.1.md` 缺 D-01 條文**：D-01 只出現在對照表，實際只有 15 個 D 條款標題，與『共 16 條』矛盾；15 條基線 entry、29 列實質 queue row 的 landing 也掛在 D-01。
2. **BLK-02 `TASKS.tsv` 欄位錯位**：T01-T04 的狀態欄放的是依賴；T05-T14 變成 8 欄且 status 空白；15 列有 14 列不可用。
3. **BLK-03 跨批硬依賴倒置**：BATCH-1 的 C21-MK-001/005 需 BATCH-3 的 C21-MK-057；依現行窗口與 BATCH-1 出口條件無法收斂。
4. **BLK-04 分母提前宣稱 FROZEN**：`DENOMINATOR-FREEZE.json` 寫 FROZEN，但 baseline v1 仍是 `CANDIDATE_FOR_SECOND_SEAT_AND_OWNER_ACCEPTANCE`；基線定版前不得凍結分母。

## 獨立核算（不信任文字，Python 重算）

| 項目 | 重算結果 | 判定 |
|---|---|---|
| 九維覆蓋 | R1..R9 共 9/9，48 entries，五欄全非空，48/48 有 landing；MD/JSON 欄位一致 | PASS（但 15 條 landing 指到缺失 D-01） |
| 基線 digest | raw JSON SHA = `769e2343…a2232b`，與 delta 宣告一致 | PASS |
| queue 分母 | 原 queue 67＝66 active＋1 withdrawn；active 66＝29 實質＋37 核銷；加 VT 5＋CG/FZ 2＝73 | PASS |
| 分母表列數 | `QUEUE-ROW-ADJUDICATION.tsv` 74 列＝67 QUEUE＋7 extras；以 `source_kind=QUEUE` 篩選後才是 67/29/37/1 | 注意（NB-01） |
| baseline IDs | 所有 active/withdrawn row 的 baseline_ids 都存在，orphan=0 | PASS |
| 相依圖 | 73 nodes、51 edges、cycle=0、缺節點=0；7 個 VT/extra 均在圖中；但 BATCH-1→BATCH-3 硬依賴 2 條 | BLK-03 |
| fix_shape | 29/29 實質列，refined_fix_shape 全部非空、非 see classification_reason/空話 | PASS |
| AMBP 勘誤 | 15 列；C-19 配額、C-15/16 終態、C-17 退回率、結構級 Owner 接受均涵蓋；AMBP 本體 hash 與舊礦紀錄一致 | PASS |
| delta 主題 | 消費協議、單一帳本回寫、能力標籤、到期綁定、±72h 避窗、卡46/48 重綁、host/persona、外部輪子、反向缺口皆在；惟 D-01 缺失使勘誤承接不完整 | BLK-01 |
| 到期預登記 | 1/15 全部 12 列（9 批1＋3 批3）均預登記；active queue 到期 12/54 | PASS |
| 反向缺口 | RGP-01..18 共 18 列，baseline refs 全存在；不入 73 分母 | PASS |
| 舊礦封存 | 41 列＝3 ORE＋30 SUPERSEDED＋8 CURRENT；41/41 action NONE_READONLY；36 個檔案 hash 全對、0 缺失 | PASS |
| 衝突裁決 | 17 列＝15 RESOLVED＋2 UNRESOLVED_RESIDUAL；殘餘 R-01..R-06 共 6 列 | PASS（NB-03 計數口徑） |
| 主張抽取 | 1938 claims、10 lanes、39 chunks；3 檔 100% 覆蓋、無 gap/overlap；最後兩批新類型 0（saturation PASS） | PASS |
| 5% 錨點抽核 | SPOTCHECK 100 列（5.16%）：100/100 PASS；另自行對 1938/1938 claims 逐條做原文行段子字串重驗，全部 PASS、0 fail | PASS |

## 5% 錨點獨立重驗

- `evidence/SPOTCHECK-5PCT.tsv`：100 個 claim，10 個 lane 均有取樣（3–28 個），每列 `source_file`、`line_start`、`line_end`、`quote_sha256`、`quote_len` 與 `CLAIM-LEDGER.tsv` 一致。
- 直接回讀原礦三檔（`source/GENIE MAKER x AES_討論-1.md` 12,759 行；`source/SWNF／GENIE MAKER_自舉開發_藍圖.md` 2,011 行；`source/SWNF／GENIE MAKER_討論.md` 18,735 行）：SPOTCHECK 100/100 的 quote 均為指定行段原文子字串。
- 加碼全量重驗：CLAIM-LEDGER 1,938/1,938 的 quote 都在各自 `line_start..line_end` 行段內精確命中；0 長度超限（最長 180 字）、0 空欄。
- 覆蓋：3 檔各 100%，39 chunks 無缺口、無重疊；chunk claims_count 合計 1,938 與 ledger 一致。
- 飽和：BATCH-D（A05,A06，97 claims）與 BATCH-E（B12，109 claims）皆無新類型，最後兩批新增 0。

## Blocking 清單（前 10 條；本次共 4 條）

| ID | 檔案 | 問題 | 必要修正 |
|---|---|---|---|
| BLK-01 | `delta/AMBP-DELTA-v0.1.md` | D-01 只有對照表，無規範條文；實際 15 條，宣稱 16 條；15 基線條目與 29 實質 queue rows landing dangling | 補 D-01（含 ERR-03/10 承接）或改寫所有 D-01 refs；條數與表一致 |
| BLK-02 | `TASKS.tsv` | T01-T04 依賴跑到 status；T05-T14 8 欄且 status 空白；14/15 列不可用 | 重寫成一致 6 欄；depends_on/status 正確；同步 TASK-LIST |
| BLK-03 | `QUEUE-ROW-ADJUDICATION.tsv` / `DEPENDENCY-GRAPH.tsv` / `BATCH-SEQUENCE.md` | BATCH-1 的 MK-001/005 HARD_DEP 到 BATCH-3 的 MK-057；BATCH-1 不可能先收斂 | 移 MK-057 到 BATCH-1 或移 MK-001/005 到 BATCH-3，重算全部 count/表 |
| BLK-04 | `ledger/DENOMINATOR-FREEZE.json` | baseline 仍 CANDIDATE、第二席未完，freeze 卻標 FROZEN_AFTER…，違反基線門 | 先標 PROPOSED/CANDIDATE；基線定版且阻塞清零後再凍結、更新 digest |

## Non-blocking 摘要

- **NB-01** queue 表 74 列（67 QUEUE＋7 extras）與 67 列口徑易被誤算成 36 實質；建議加註或在表頭分離 extras。
- **NB-02** graph 箭頭是 dependent→prerequisite，但「重點鏈」是 prerequisite→dependent；建議加圖例或統一方向。
- **NB-03** 衝突表『未裁決/待外部條件 2』與殘餘列 3 筆口徑不同；CFX-11 TSV `residual_ref=D-02/R-01` 欄位錯置。
- **NB-04** ERR-07 承接欄漏列 D-09（能力標籤接縫）。
- **NB-05** 文字瑕疵：`対象`、`当前`、`C-21-MK-006`；BATCH-1 括号『含 1 withdrawn 已外計』易誤讀。
- **NB-06** CLAIM-LEDGER 的 landing 只有類型層級，1,501 筆 AMBP_CLAUSE 未在 notes/claim 指出具體 D-/C- target；baseline 48 條則有具體 landing。
- **NB-07** OLD-MINE 的 41 rows 混合 36 檔＋5 個條款級列；建議加註 file_rows=36、unit_rows=5。
- **NB-08** PLAN P02 寫 `baseline/RESIDUAL-REGISTER.tsv`，實際在根目錄；EXTRACTION-COVERAGE 的 DONE/COMPLETE 詞彙未統一。

## 未修改聲明

本次僅寫入 `review/PRELIMINARY-AUDIT.md` 與 `review/PRELIMINARY-AUDIT.json`；未修改 baseline/ledger/delta/evidence/source/research/AMBP-FULL 或任何其他檔案。
