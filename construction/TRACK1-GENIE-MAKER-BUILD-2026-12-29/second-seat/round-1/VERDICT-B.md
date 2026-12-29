# Second-Seat Review — Seat B — Round 1 — VERDICT: FAIL

> reviewer: `seat2-reviewer-B`｜round: 1｜model_label: `SAME_MODEL_BOUNDED_DEEPSEEK_V4_1_FLASH_FRESH_CONTEXT`（同模型 fresh-context，非跨家族）
> 審查主體 subject_digest（本席以 `harness/lib.py::subject_digest()` 重算）: `sha256:e15db0d648f97032c0f415a4cafb6107465d055c6680344e721e2fff5eaa2de5`
> 宣稱上限：`TEST_ENV_ONLY`｜B 席焦點：軌三啟用驗證＋量測門＋S3 判定＋移動靶處理＋GBRAIN additive 一致性
> 計數：**blocking 3 ／ major 3 ／ minor 8**（blocking 或 major > 0 一律 FAIL）
> 寫入：只寫 `second-seat/round-1/VERDICT-B.{json,md}`、`CANDIDATE-VERDICT-B.json`；其餘唯讀（pytest 重跑用 `-B -p no:cacheprovider`、basetemp 在 `%TEMP%`）。

## 一、本席實際重算的正項（不是只信報告）

- 驗收：pytest 獨立重跑 `tests/test_full_acceptance.py` → **42 passed / exit 0**；42 張 `ACC-XX.json` 的 `receipt_digest` 以 canonical JSON 重算 **0 不符**；subject digest 與 `state/subject-digest.txt`、`SUMMARY.json` 相符。
- AMBP：`CLAUSES.tsv` 42 列、`ACCEPTANCE-CASES.tsv` 42 列全 TRUE/PASS、`TRACEABILITY-MATRIX.tsv` 42 列全 YES、clause→case 1:1、實作符號可解析、`AMBP-FULL.md` §1..§14（含 §14 GBRAIN C-37..C-42）＋ `ADDENDUM-01-GBRAIN-CAME.md`。
- GBRAIN/CAME additive：`nine_rules_selfcheck()` **9/9**；claim schema（來源/法位/有效時間/信心/狀態/支撐集）、多時態 `as_of(valid, known)`＋supersede 保留 SUPERSEDED＋同 epoch 雙 ACTIVE typed refusal、未驗收不寫入（`UNVERIFIED_WRITE_REFUSED`、store 0 筆）、外部輪子禁寫、`reconcile_internal_model` 無 silent merge、`inheritance_from_gen1_thin` 薄核 `full_inheritance=false`；`DELTA-REVALIDATION.json` 9 條受影響條款收據與 ACC-11/12/24/37..42 逐筆相符、PASS；現行 `baseline-v1.1` pack digest 重算 `sha256:80472a08…343a89` 相符、bytes 未改。**GBRAIN/CAME 承接判定＝PASS（完整形在自有目錄實作＋驗收；不以 Gen1 薄核冒充）**。
- 軌三消費支援包：`CONCEPT-CLASSIFICATION-INDEX.tsv` **306** = baseline 306（0 缺 0 多），分類和 306；`CONFLICT-REGISTER.tsv` **21**；loser **36** = baseline loser_terms；pack digest 重算相符。
- 盲答：答案卷先封（`ANSWER-KEY-SEALED.json` sha `418ce55c…`）、SCORE 18/18，本席重算 18/18、18 條答案摘錄逐字在 `BASELINE-V1.1.md`、引用 lint 0 違規（但見 m03）。
- 引用閘：真工單 2 個 **0/2** allowed（正確列 finding → RQ-03，不冒充 PASS）；真違規語料 **82/83**；clean 真語料 **3/344 = 0.87%**；漂移外部 0 事件 → `NOBODY_USING_BASELINE_YET`（不冒充沒漂移）。
- 假陰性第二批：120（4×30）、與首批 120 IDs 重疊 **0**、seed 20261229、missed 0、sample/results 一致。
- 衝突異法第二輪：方法確與 round-1 不同；`candidates_total 218`、TSV 218 列全 resolved（但見 M02）。
- S3 軌三格對帳包：`track3_cell_all_pass=true`、**`track3_cell_pass_does_not_imply_s3_pass=true`**、`s3_pass_from_this_pack=false`；`S3-DETERMINATION` = **HOLD / s3_pass=false**，blockers＝CG-19 授權缺＋Track2 closure 未最終結案。
- 量測門：shadow 事件 120 行 = 115 真供件＋1 真工單＋4 bad-control（另列不混分母）；n=116、誤擋 0、Wilson95 upper **3.2056%**（重算相符）、繞過 0、假完成 0；checker-blind 重算 30/30 bad、0/30 clean FP、RESEAL 4/4 sha 相符；MAKER n=20、returned 0、Wilson lower 0.8388698745（重算相符）；UNKNOWN 10／殘餘 30 不假關閉；C2 複驗 PASS（Seat2 MANIFEST sha 552eacdc… L33/L20 兩路徑存在）、R-FLEET-01 觸發 true 且 T08 未越界執行；ACC-2 演練 all_steps_ok、real_acc2_enabled=false；soak elapsed=0、soak_complete=false。
- 治理候選：additive／MINOR／delete_list=[]／baseline 未改；provenance 列（concept-map 5488，C-1868e7f11d02 `Durable Memory`，DOWNGRADE_TO_PROVENANCE_ONLY）與 `row_sha256 85bc66b0…` 可重算；候選 `C11-6de4bd11b2ff` 不在 306 內；`subject_digest 1c52247d…`、flywheel subject 可重算；狀態 PENDING_SECOND_SEAT、activated=false。→ **候選複核 PASS（0 blocking / 0 major）**，寫於 `CANDIDATE-VERDICT-B.json`（A 席已另寫 `second-seat/CANDIDATE-VERDICT.json`，同為 PASS）。

## 二、Blocking

1. **S2B-B01 封存／讀回／還原無產物卻記 DONE（MP-T15）**：票內無 `seal/` 目錄，但 TASKS T15=DONE、HANDOFF/ACCEPTANCE-CARD 引用 `seal/SEAL-RECEIPT.json`、`seal/READBACK.json`、`seal/RESTORE-DRILL.json`、`seal/ARCHIVE.sha256`、`seal/TRACK1-…zip`；FINAL-REPORT 仍寫 `PENDING_SEAL`。
2. **S2B-B02 共用收據帳未 append**：`SWNF_Workspace/SHARED-RECEIPT-ACCOUNT.jsonl` 97 行、對 `TRACK1-GENIE-MAKER-BUILD-2026-12-29` **0 命中**（mtime 00:53:42Z 早於開工）；`state/shared-receipt-append.json` 不存在；SCOPE/TASKS 卻以它為證據記 DONE。
3. **S2B-B03 第二席審查被預先宣稱通過（MP-T14）**：審查開始時 `second-seat/` 僅 `REVIEW-BRIEF.md`，但 HANDOFF/FINAL-REPORT/ACCEPTANCE-CARD 已寫「round-1 blocking None → round-2 blocking None／major None」、TASKS T14=DONE。成因：`06_finalize_reports.py` 對缺失 verdict dict 取 `.get('blocking_count')`→`None` 直接渲染成白話。

## 三、Major

1. **S2B-M01 移動靶再動：Track2 supply-v3 於 01:58:55Z 再原地重生**。現行 `SUPPLY-MANIFEST.json` sha `92db40b0…81ed53`、envelope sha `2a0a0e34…`（manifest_sha `92db40b0…`）；但 `SHADOW-RESULT`（01:53:50Z）仍綁 `8b618b95…` / envelope `896e885e…`，`RECHECK-SUMMARY` 仍 `RECHECK_OK_FINALIZED` 於 `8b618b95…`，`S3-DETERMINATION.inputs.track2_manifest_sha256` 亦同，`TRACK2-RECHECK-LOG` 只 2 筆。故「現行 manifest sha 相符」在審查時為假，RQ-01 觸發條件（manifest 再變→重跑 shadow）未執行。本席對現行 115 件重跑 `decide()`：115 PASS / 0 INTERCEPT（實質應仍潔），但證據須以現行 envelope 重跑重綁。
2. **S2B-M02 衝突第二輪「218／0 未決」為結構性結果**：`03b` 的 `unresolved=[]` 從未 append、每列硬寫 `resolved=True`，4 個 definition-negation 候選被自動標 `CONTEXT_DIFFERENCE_ADJUDICATED_BY_DEFINITION_SCOPE`（碼內註解原意是留給人工／二席裁決）；`conflict-round2.json` 只列前 200/218（CF2-201..218 僅存在 TSV）。MP-T07「未決候選逐項裁決」無真實裁決可核。
3. **S2B-M03 驗收 raw stdout 雜湊與落盤檔不符**：`raw_stdout_sha256=eeaf66af…`，但 `sha256(PYTEST-RAW.stdout.txt bytes)=fc4ec5df…`（檔內 49 個 `\r\r\n`；`eeaf66af…` 只在 `\r\r\n→\r\n` 正規化後才成立）；且各 ACC 收據 command 含 `-k test_acc_NN`，raw stdout 卻是全量 42 測試輸出（`02_acceptance_run.py` 註解自認）。

## 四、Minor（8）

m01 漂移五數 external：`invalid_version_digest_citations 2 / 分母 0`、all_zero=false（status 標示正確）｜m02 真違規語料由 Track3 injection `violations[].detail` 字串重建，3 個 WORKORDER 注入的 detail 是診斷字、唯一 strict miss 正是 detail 含 `claim_ceiling=TEST_ENV_ONLY` 造成，「註解文字 artifact」說法不精確｜m03 盲答是 harness 關鍵字重疊自檢索（答案卷先封＋18/18 可重算，但非獨立消費者／模型盲答）｜m04 checker-blind 封存→預測→揭曉同進程（30/30、0/30、重封皆可重算）｜m05 MAKER「正式 AES 送審」實為本機 FullMakerAESGate 重審 20 案例（evidence 已自標 local／not external AES runtime，但報告標題仍稱正式送審）｜m06 GBrainStore 為 in-memory dict、未接 `came.MemoryStore` SQLite/FTS5、無重啟持久測試；`inheritance_from_gen1_thin` 對完整 claim 仍恆回 `gen1_thin_core_is_not_full_inheritance=true`｜m07 TASKS.tsv T05 列僅 7 欄（欄位位移）、T02 引用不存在的 `evidence/implementation-receipt.json`、PLAN 引用不存在的 `state/LOOP-LOG.jsonl`、`EXIT-GATE.json` 未生、COST-LEDGER 183 檔數不可重現｜m08 S3 軌三格包的 `seal_readback_restore`／`second_seat_checker` 沿用 Track3 自身舊收據，Track1 未重算（旗標本身正確）。

## 五、边界與宣告

- 未見越界寫入：42 輸入 pins 重算 39 不變、3 變動全為 Track2 上游檔（manifest/receipt/envelope）；共用收據帳 mtime 未動。缺失屬漏做（seal／append／review）非越界。
- 無超標字樣（production/formal/host verified/public true 掃描 0 命中）；S3=HOLD、ACC-2 OFF、soak 未完成、UNKNOWN/殘餘未改判；未把 Track3 格 PASS 當 S3 PASS。
- 候選複核：PASS（`CANDIDATE-VERDICT-B.json`；review_digest `sha256:522c72269f53dc2227ea663a0c72037c4a756cffa15c7b0716f9e7341ae5e79d`）。
- 同模型 bounded（`SAME_MODEL_BOUNDED_DEEPSEEK_V4_1_FLASH_FRESH_CONTEXT`），非跨家族獨立。

## 六、給修補的可行動項（供下一輪複驗）

1. 以現行 Track2 envelope（92db40b0…）重跑 shadow、更新 RECHECK-SUMMARY / S3-DETERMINATION 輸入 / RQ-01，再乾跑一次 pin 比對。
2. 執行 `07_seal_and_readback.py`（seal/＋readback＋restore drill）、`08_shared_receipt_append.py`（append＋既有 bytes 不變證明）、`09_final_audit.py`（EXIT-GATE.json）。
3. 在取得本輪 verdict 與修補後**重新執行** `06_finalize_reports.py` 生成 HANDOFF/FINAL-REPORT/ACCEPTANCE-CARD/TASKS，使「round-1/round-2」「seal」「shared receipt」文字來自存在檔案（不得把缺失 dict 的 `.get()` 渲染成 None/0）。
4. 修正驗收 raw stdout 落盤（以二進位寫入或記雜湊於正規化後位元組），並讓每張 ACC 收據的 command 與 raw stdout 一致（或改記全量 run 之 nodeid outcome 綁定）。
5. 衝突第二輪：把 `unresolved` 真正分流、保留未決候選並列裁決紀錄、JSON 存全 218 列。
6. 其餘 minor 一併修或明文論證。
