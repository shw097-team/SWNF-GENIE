# PLAN — `P-TRACK1-FULL-AMBP-R1`

> Goal：`G-TRACK1-FULL-AMBP-2026-12-29`｜模式：JIT orchestration＋HARNESS＋LOOP＋動態 DAG｜無 token／時間／輪次上限；成本只記帳。
> 所有階段為內部里程碑，不是停點。每 N 輪未結案強制自我 RCA（見 `state/LOOP-LOG.jsonl`）。

## 0. 執行原則

1. **唯讀消費**：輸入目錄只讀；所有產出寫本票目錄；共用收據帳只 append 本票 segment。
2. **F1–F5 五條件**：不假完成／真實測試綠（綁 subject digest）／可追溯可回滾／殘餘誠實／宣稱不超標。
3. **檢查器與被測物分離**：checker 先驗、隱藏卷先封存再直跑、答案卷不進 checker 輸入。
4. **政策包預設自動決策**：所有工程取捨依 Owner 意圖＋政策包＋證據預設解決，不把技術決策包成 Owner 待決清單。
5. **外部依賴**：記為 recheck 迴圈輸入，不阻擋其他工作；不同時假裝已滿足。

## 1. 動態 DAG（依賴 ⇢ 產物）

| 節點 | 內容 | 前置 | 主要產物 |
|---|---|---|---|
| A00 | 開工讀回、輸入 pin、範圍對帳、分母凍結 | — | `SCOPE-RECONCILIATION.md`、`MUST-PASS-FREEZE.json`、`evidence/input-pins.json` |
| A01 | 完整版 AMBP 編制 | A00 | `AMBP/AMBP-FULL.md`、`AMBP/CLAUSES.tsv`、`AMBP/TRACEABILITY-MATRIX.tsv` |
| A02 | 完整形實作（GENIE 四件升級＋LAFE、MAKER 完整形、L1/L2/L3、fabric/E12/Track3 接口） | A01 | `IMPLEMENTATION/geniefull/**`、`state/subject-digest.txt` |
| A03 | 驗收案例逐條實跑（pytest + 真實入口 receipts） | A02 | `evidence/acceptance/**`、`ACCEPTANCE-CASES.tsv` |
| A04 | 軌三消費支援包＋盲答演練 | A01, A02 | `TRACK3-ACTIVATION/CONSUMER-SUPPORT/**`、`evidence/track3/blind-answer.json` |
| A05 | 引用閘/lint 真工單＋真違規語料；漂移五數帶分母 | A04 | `evidence/track3/citation-gate.json`、`drift-five-numbers.json` |
| A06 | 假陰性第二批（不重疊、種子入帳） | A04 | `evidence/track3/false-negative-batch2.json` |
| A07 | 衝突異法第二輪（不同方法） | A04 | `evidence/track3/conflict-round2.json`、`conflict-regression-round2.tsv` |
| A08 | 版本治理／provenance 升格／飛輪回流首跑 additive 候選＋二席複核 | A06, A07 | `GOVERNANCE/CANDIDATE-v1.1+track1-001/**` |
| A09 | 真供件 shadow（軌二 supply-v3 真件＋真工單） | A02 | `MEASUREMENT/shadow/**` |
| A10 | checker 全新隱藏卷盲測（重封入帳） | A02 | `MEASUREMENT/checker-blind/**` |
| A11 | MAKER 正式 AES 送審真退回率 | A02 | `MEASUREMENT/maker-formal/**` |
| A12 | UNKNOWN 10＋殘餘 30 處置；L1~L3 T6 C2 複驗；R-FLEET 補送觸發 | A00 | `MEASUREMENT/unknown-residual/**`、`MEASUREMENT/l1l3-c2-recheck/**` |
| A13 | S3 三軌對帳定版判定 | A09–A12 | `MEASUREMENT/s3-determination/**` |
| A14 | ACC-2 enforce 備妥演練＋呈請包；soak 首窗 | A13 | `MEASUREMENT/acc2-readiness/**`、`MEASUREMENT/soak/**` |
| A15 | 第二席獨立審查→blocking 修到 0→複驗 | A03–A14 | `second-seat/**` |
| A16 | 封存、讀回、還原演練；HANDOFF／接受卡；共用收據 append；FINAL-REPORT | A15 | `seal/**`、`HANDOFF.md`、`ACCEPTANCE-CARD.md`、`FINAL-REPORT.md` |
| A17 | Owner additive 2026-12-29：GBRAIN/CAME 完整承接（C-37..C-42、ACC-37..ACC-42）＋delta 重驗 | A03 | `AMBP/ADDENDUM-01-GBRAIN-CAME.md`、`IMPLEMENTATION/geniefull/gbrain.py`、`evidence/gbrain/**` |

## 2. LOOP／RCA 規則

- 每輪：執行→審查/檢查→（必要時）研究→RCA→修補→回歸→驗收；每 3 輪未結案強制書面自我 RCA。
- 第二席 finding 依嚴重度分流：blocking 必修至 0；major 修或論證並記錄；minor 記錄。
- 隱藏卷、答案卷、subject digest 任一變更 → 舊證據失效，重跑對應 gate。
- 禁：改門檻救樣本、縮分母、把 UNKNOWN 改 PASS、用文件/編譯/靜態畫面冒充實跑。

## 3. 成本

token 無 per-module 儀器時記 `UNKNOWN`，只記牆鐘與工作單位；API-equivalent 若可得則記帳，`real_spend_usd=0`。不因成本縮範圍。
