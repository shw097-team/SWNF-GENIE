# PLAN — baseline-v1 獨立驗證與 baseline-v1.1 additive 升級

**Goal**：`G-SWNF-T3-BASELINE-V1.1-2026-12-28`｜**Plan**：`P-T3-BASELINE-V1.1-R1`｜**模式**：JIT × HARNESS × LOOP × dynamic DAG

## 動態 DAG（依賴驅動，不按時間切段、不設配額）

| 節點 | 目的 | 依賴 | 主要產物 |
|---|---|---|---|
| N00 | 開工核實、範圍對帳、must-pass 凍結 | — | `SCOPE-RECONCILIATION.md`、`MUST-PASS-FREEZE.json`、`state/start.json` |
| N01 | v1 唯讀核實與 pins/digest 重算 | N00 | `evidence/v1-integrity.json` |
| N02 | checker 變異鑑別力先行 | N01 | `scripts/checker_v11.py`、`evidence/checker-mutation.json` |
| N03 | 分層語意盲抽、殘留抽查、敗者負測 | N02 | `evidence/semantic-audit.json`、`evidence/sample-decisions.jsonl` |
| N04 | 深度分級補提取（正本／舊版／討論稿） | N01 | `evidence/deep-extraction.json`、`state/deep-extraction.tsv` |
| N05 | 變體聚簇合併、別名回正、ID 映射、消費者對位 | N03,N04 | `baseline-v1.1/concept-map-v1-to-v1.1.tsv`、`concept-aliases.tsv`、`consumer-alignment.json` |
| N06 | 衝突完整性搜尋＋回歸題集 | N04,N05 | `baseline-v1.1/conflicts-v1.1.tsv`、`conflict-search.json` |
| N07 | 可讀設計基線 v1.1＋追溯／矛盾／盲答 | N05,N06 | `baseline-v1.1/BASELINE-V1.1.md`、追溯矩陣、盲答測驗 |
| N08 | 漂移執法面＋注入測試 | N07 | `drift/*`、`evidence/drift-enforcement.json` |
| N09 | 版本治理、門檻 18 條、ACL／封印、namespace 沿用 | N07 | `governance/*`、`evidence/threshold-review.*`、`evidence/source-acl.json` |
| N10 | 接口清單、殘餘處置、回歸 | N08,N09 | `interfaces/*`、`evidence/regression.json` |
| N11 | 第二席 checker 複核 | N03–N10 | `second-seat/*`、`evidence/second-seat-verdict.json` |
| N12 | 封存推送讀回＋還原演練、共用收據 append、HANDOFF、接受卡 | N11 | `seal/*`、`HANDOFF.md`、`ACCEPTANCE-CARD.md` |

## LOOP / HARNESS

- 每輪：執行→機器檢查→獨立語意審查→研究補證→RCA→修補→回歸→驗收。
- 若 must-pass 失敗：同批退回，不做局部美化；RCA 找規則／檢查器缺口，修機制後重抽。
- 每 5 輪未收斂：強制自我 RCA，寫 `evidence/loop-log.jsonl`；不因輪數停工。
- Harness 以單一入口 `scripts/run_all.py` 串起可重算檢查，所有結論源自 receipt／digest。

## 不變量

1. baseline-v1 bytes、源礦內容、source 正本、AES 本體唯讀；新目錄 additive。
2. 所有新主張引 concept_id＋定位＋版本 digest；源礦只作 provenance，不作現行規格。
3. 樣本不足記 `UNKNOWN`，不得記 PASS；分層分母分開報。
4. 宣稱天花板 `TEST_ENV_ONLY`；`private_deliverable_accepted` 只能由 Owner 接受後成立。
