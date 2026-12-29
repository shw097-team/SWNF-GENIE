# Second-Seat Independent Review Brief — Round 1

> Ticket：`TRACK1-GENIE-MAKER-BUILD-2026-12-29`
> Subject digest（審查主體）：`sha256:e15db0d648f97032c0f415a4cafb6107465d055c6680344e721e2fff5eaa2de5`
> 宣稱上限：`TEST_ENV_ONLY`
> Reviewer 身分：fresh-context reader；`model_label=SAME_MODEL_BOUNDED_DEEPSEEK_V4_1_FLASH_FRESH_CONTEXT`（不是跨家族獨立）
> 寫入權限：只能寫 `second-seat/round-1/` 你自己的 review 檔；其他全程唯讀，不得改任何檔。

## 審查目標（adversarial）

你是第二席獨立審查人。請**實際讀檔、重算關鍵數字、抽驗收據**，不要只信報告文字。找出 blocking（F1 假完成／超標宣稱／越界寫入／收據與數字不符／測試造假／未達 must-pass 卻寫 PASS）、major（重要缺口、前後不一致、錯誤判定、應列未列 UNKNOWN）與 minor。blocking 或 major > 0 一律 verdict=FAIL。

## 必查清單

1. **範圍與分母**：`GOAL.md`、`PLAN.md`、`TASKS.tsv`（應 17 工作項 T00–T16）、`MUST-PASS-FREEZE.json`、`MUST-PASS-FREEZE-ADDENDUM-01-GBRAIN.json`、`SCOPE-RECONCILIATION.md`、`REPAIR-QUEUE.tsv`、`UNKNOWN-DISCLOSURE.md`；核對 42 條款／42 驗收案例／42/42 PASS，且 `evidence/acceptance/SUMMARY.json` exit 0、subject digest 與目前 `harness/lib.py::subject_digest()` 重算相符。
2. **AMBP 完整形**：`AMBP/AMBP-FULL.md` 14 章、`AMBP/CLAUSES.tsv` / `ACCEPTANCE-CASES.tsv` / `TRACEABILITY-MATRIX.tsv`（42 列，100% 追溯）、`AMBP/ADDENDUM-01-GBRAIN-CAME.md`；檢查是否真涵蓋 GENIE 四件升級＋LAFE、MAKER 完整形、五件家族、L1/L2/L3＋薄形遷移、fabric/E12/Track3 接口、delta 重驗條文、驗收條款與案例。
3. **實作與驗收**：讀 `IMPLEMENTATION/geniefull/**`（尤其 `pave.py`, `ioel.py`, `came.py`, `spfr.py`, `lafe.py`, `maker.py`, `l1l2l3.py`, `fabric.py`, `gbrain.py`, `governance.py`, `s3.py`, `receipts.py`）與 `tests/test_full_acceptance.py`；檢查 42 tests 是否真綁條款、有負例、非空心；可自行重跑 pytest（唯讀、不寫票外）。
4. **GBRAIN/CAME 承接（Owner additive）**：`evidence/gbrain/INHERITANCE-VERDICT.json`、`NINE-RULES-MATRIX.tsv`、`CLAIM-SCHEMA.json`、`THIN-CAME-BOUNDARY.json`、`RECONCILIATION-DEMO.json`、`DELTA-REVALIDATION.json`；檢查九條 SWNDF 語意規則是否真落 CAME 引擎（不是只文件）、claim schema（來源/法位/有效時間/信心/狀態）、多時態、未驗收不寫入、內部語意模型對帳、Gen1 薄核不得冒充完整承接；delta 重驗 PASS 是否綁 42/42。
5. **軌三啟用驗證**：`TRACK3-ACTIVATION/**` 與 `evidence/track3/**`：
   - 消費支援包 306 分類／21 衝突／36 敗者／引用格式；盲答 18/18 且答案卷先封（檢查 `ANSWER-KEY-SEAL.RECEIPT.json` 與 `SCORE.json`）。
   - 引用閘：真工單 2 個 0/2 合規（不是 PASS，是 finding 入 RQ-03）；真違規語料 82/83（漏 1 原因）；clean 3/344=0.87% 誤擋；漂移五數外部 0→`NOBODY_USING_BASELINE_YET`（不是沒漂移）。
   - 假陰性第二批 120 樣本、與首批不重疊、seed 20261229；衝突異法第二輪方法不同、218 候選 0 未決。
   - `S3-TRACK3-CELL-RECONCILIATION.json` 是否明標軌三格 PASS≠S3 過門且 `s3_pass_from_this_pack=false`。
6. **量測門**：`MEASUREMENT/shadow/SHADOW-RESULT.json`（真件 n=116=115 supply+1 WO、誤擋 0、Wilson upper 3.21%、繞過 0、假完成 0；bad-control 另列不混分母；envelope finalized 且 manifest sha 與現行檔案相符；snapshot-01 記錄 Track2 原地重生）；`MEASUREMENT/checker-blind/**`（先封答案卷再跑、30 bad 全抓、30 clean 0 FP、重封）；`MEASUREMENT/maker-formal/**`（n=20、returned 0、Wilson、SAME_MODEL_BOUNDED）；`MEASUREMENT/unknown-residual/**`（10 UNKNOWN、30 殘餘，0 假關閉）；`MEASUREMENT/l1l3-c2-recheck/**`（C2 複驗 PASS 證據、R-FLEET 觸發評估、未代執行 T08）；`MEASUREMENT/s3-determination/S3-DETERMINATION.json`（HOLD 理由）；`MEASUREMENT/acc2-readiness/**`（drill ok、real_acc2_enabled=false、呈請包）；`MEASUREMENT/soak/**`（elapsed=0、soak_complete=false）。
7. **治理候選**：`GOVERNANCE/CANDIDATE-v1.1+track1-001/**`；檢查其 additive、未改現行 baseline-v1.1 bytes、provenance-only 來源、rollback；**請另給此候選之獨立複核判定**，寫 `second-seat/CANDIDATE-VERDICT.json`（欄位：reviewer, verdict:"PASS"|"FAIL", blocking:int, major:int, review_digest=sha256 of CANDIDATE.json, rationale）。
8. **宣稱與 UNKNOWN**：檢查是否有超標宣稱（production/formal/public/host attested）、是否把 UNKNOWN/HOLD 寫成 PASS、是否把 Track3 格 PASS 當 S3 PASS、是否把暫存/文件存在當實跑、是否未揭露同模型 bounded、是否隱藏 Track2 移動靶或外部 0 消費者。
9. **邊界**：是否只寫本票目錄＋共用收據 append；有無改動唯讀輸入（可用 `evidence/recheck-loop/RECHECK-SUMMARY.json` 與 `evidence/input-pins.json` 重算；Track2 manifest 變動屬上游合法變動，不屬本票越界）。

## 輸出檔（只寫這兩個/四個）

- A 席：`second-seat/round-1/VERDICT-A.json`（＋可讀 `.md`）
- B 席：`second-seat/round-1/VERDICT-B.json`（＋可讀 `.md`）
- 任一席（A 席優先）：`second-seat/CANDIDATE-VERDICT.json`

VERDICT JSON 必要欄位：`reviewer`, `round`:1, `model_label`:`SAME_MODEL_BOUNDED_DEEPSEEK_V4_1_FLASH_FRESH_CONTEXT`, `verdict`:`PASS`|`FAIL`, `blocking_count`, `major_count`, `minor_count`, `findings`:[{`id`,`severity`:`blocking`|`major`|`minor`,`area`,`issue`,`evidence_path`}], `checks_run`:[...], `notes`。

請實際重算至少：42/42 驗收 summary、subject digest、shadow 分母與比率、hidden 計數、MAKER 計數、306/21、42 條款/案例列數。
