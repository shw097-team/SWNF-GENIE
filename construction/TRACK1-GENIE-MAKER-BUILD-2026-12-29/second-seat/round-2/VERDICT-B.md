# Second-Seat Review — Seat B — Round 2 — VERDICT: FAIL

> reviewer: `seat2-reviewer-B`｜round: 2｜model_label: `SAME_MODEL_BOUNDED_DEEPSEEK_V4_1_FLASH_FRESH_CONTEXT`（同模型 fresh-context，非跨家族）
> subject_digest（本席以 `harness/lib.py::subject_digest()` 重算）: `sha256:e32ebf78ee8e039f2db3a306250e34afb4d364e6064477979429ba38d5c3fbbf`
> 計數：**blocking 0 ／ major 4 ／ minor 6** → **verdict = FAIL**
> 寫入：只寫 `second-seat/round-2/VERDICT-B.{json,md}`；其餘唯讀（pytest `-B -p no:cacheprovider`、basetemp 與解壓在 `%TEMP%`）。

## 一、round-1 blocking/major 逐項重驗（本席重算，全部實質已修）

| round-1 | 修補重驗 |
|---|---|
| B01 seal 不存在 | `seal/` 已產：zip sha `0609d481…a804a`（==ARCHIVE.sha256==SEAL-RECEIPT）、170 檔 == CONTENT-MANIFEST（zip↔manifest 0 不符）、manifest sha `e8d3eb14…`、seal_digest `sha256:2375ac8e…13c6` 重算相符；READBACK ok（170/0）、RESTORE-DRILL exit 0「42 passed in 0.96s」 |
| B02 共用收據未 append | 帳本 130001 bytes / 109 行 = 97 舊 + 12 本票事件（98–109 行）；prefix sha256 = pre_sha256 `b890d4b9…`；line 98 起於 byte 119057（舊 97 行原長）；12/12 event_digest 可重算、prev 鏈正確、anchor == last `sha256:fc0a6e8b…` |
| B03 二席被預先宣稱過 | 不再渲染 None（docs 改 PENDING）；round-1 VERDICT-A/B 在盤（皆 FAIL 3/3/8）；T14=IN_REVIEW_ROUND2_PENDING、T15=IN_PROGRESS…；EXIT-GATE 16/17（MP-T14=false）誠實 |
| M01 Track2 移動靶 | 現行 manifest `92db40b0…`、envelope `2a0a0e34…`；SHADOW-RESULT（02:14:07Z）綁 `92db40b0…`/`2a0a0e34…` == 現行；n=116、誤擋 0、Wilson upper 3.2056%、bypass 0、fake 0、PASS；本席對現行 115 件重跑 decide → 115 PASS/0 INTERCEPT；recheck log 3 快照（b3896e1d→8b618b95→92db40b0）；S3 輸入同步；pins 4 變動（含 T2_S3_HANDOFF） |
| M02 衝突第二輪 | JSON 218 筆（truncated=false）== TSV 218 唯一列；adjudication_log 218；每筆 disposition/adjudicator/adjudication_basis/resolved_by；dispositions 214+4；method 仍異於 round-1 |
| M03 raw stdout 雜湊 | `raw_stdout_sha256=016e93fd…4895` == sha256(PYTEST-RAW.stdout.txt bytes)；command 無 `-k`；42 張 ACC 收據重生（receipt_digest 0 不符、exit 0、verdict PASS、subject 皆 `e32ebf78…`）；本席重跑 pytest **42 passed / exit 0** |

其他重算正項：AMBP 42/42/42、TASKS 18 列皆 8 欄（T05 修好）、`evidence/implementation-receipt.json`、`state/LOOP-LOG.jsonl`、`EXIT-GATE.json` 均在；GBRAIN 9/9、DELTA-REVALIDATION 綁 `e32ebf78…` 且 9 條收據與 ACC 檔逐筆相符；治理候選已依 A 席 PASS 激活於 `TRACK1_OWN_LEDGER_ONLY`（baseline `80472a08…` 未改、MANIFEST 補列）；blind `respondent_type=DETERMINISTIC_SCRIPT_RETRIEVAL_HARNESS`；citation-gate clean 0/344（原 3/344）、bad 82/83；S3 HOLD、ACC-2 OFF、soak elapsed 0；無超標字樣。

## 二、Major（4）— 需再修

1. **S2B2-M01 共用收據帳 segment 仍是舊 payload，且無更正事件**
   - `segment_seq 10 T1-SEAL-READBACK-RESTORE`：`archive_sha256=552dd300…`、`file_count=168`、**`restore_ok=false`**、`seal_digest=sha256:364a1036…` → 與最終 `seal/SEAL-RECEIPT.json`（`0609d481…`、170 檔、`2375ac8e…`）、`RESTORE-DRILL.json`（`restore_ok=true`）矛盾。
   - `segment_seq 9 T1-SECOND-SEAT`：`round1_verdict/blocking/major/sha` 全 **null**（round-1 VERDICT-A/B 早於 append 就在盤：FAIL 3/3/8）。
   - `segment_seq 11 T1-CLOSEOUT`：`candidate_activation=null`（已激活 `TRACK1_OWN_LEDGER_ONLY`）。
   - 僅 `seq 12 T1-AMBP-FULL-FINAL` 重綁 subject（原 `seq 2` 綁 `3700d6a5…`）；seal/二席/closeout 無對應 rebind。成因：`08` 依 entry_id 跳過已存在事件。
2. **S2B2-M02 seal 清單與現行票 2/170 檔不符；SEAL-SCOPE 宣稱的 post-seal 敘事憑證不存在**
   - 封存後被改：`state/shared-receipt-append.json`（封存版 11 events/anchor `87ff127b…`/post 128985 → 現行 12 events/anchor `fc0a6e8b…`/post 130001）、`GOVERNANCE/CANDIDATE-v1.1+track1-001/ACTIVATION-RECORD.json`（`recorded_at_utc` 02:15:08→02:16:05Z）。
   - `seal/SEAL-SCOPE.json` 寫「attested post-seal by `seal/POST-SEAL-NARRATIVE-MANIFEST.json`」→ 該檔不存在（無 harness 產生）；被排除的 10 個敘事/報告檔（HANDOFF、FINAL-REPORT、ACCEPTANCE-CARD、EXIT-GATE、SCOPE、RESIDUAL-LEDGER、REPAIR-QUEUE、UNKNOWN-DISCLOSURE、COST-LEDGER、CLOSEOUT）無任何 post-seal 雜湊；excluded 清單另含不存在的 README.md。
3. **S2B2-M03 隔離還原不具可搬移性**
   - 本席把封存 zip 解到乾淨暫存目錄（路徑不含票名）重跑 42 測試 → **1 failed, 41 passed（exit 1）**：`test_acc_02_write_boundary_paths_inside_ticket` 的 `assert "TRACK1-GENIE-MAKER-BUILD-2026-12-29" in TICKET.as_posix()`。
   - 票內 `RESTORE-DRILL` 42/42 只因還原目錄 `seal/restore-drill` 的絕對路徑含票名；封存包還原到任何其他位置即不過自己驗收（該斷言對「寫入邊界」也無實質檢查力）。
4. **S2B2-M04 對 Owner 的敘事把 round-1 寫成 PENDING（實為 FAIL 3/3/8）**
   - `HANDOFF.md:36`、`FINAL-REPORT.md:42`、`ACCEPTANCE-CARD.md:32`：「round-1 blocking PENDING／major PENDING」；但 round-1 `VERDICT-A.json`/`VERDICT-B.json` 皆 `verdict=FAIL, blocking 3, major 3, minor 8`，`state/LOOP-LOG.jsonl` 也記 FAIL。
   - 成因：`06`/`08`/`09` 讀 `second-seat/round-1/VERDICT.json` 與 `round-2/VERDICT.json`（Brief 產物是 `VERDICT-A.json`／`VERDICT-B.json`）→ r1 被判缺失、r1 verdict 從未入報告；亦與「docs 現寫 round-1 FAIL」的修補說明不符。**本席 round-2 產物同為 `VERDICT-B.json`，harness 需聚合或改路徑才吃得到**。

## 三、Minor（6）

m01 drift external 仍 `invalid_version_digest_citations 2/0`、all_zero=false（internal 已 all_zero=true、195 行/30 引用）；m02 conflict `unresolved` 迴圈仍對恆 True 的 `resolved` 檢查（結構性空集合）、adjudicator 全為 `track1-main/conflict-round2-rule2`（已欄位明示）；m03 TASKS T15 標 `IN_PROGRESS_UNTIL_SEAL_AND_SHARED` 但 seal/append 已完成且 EXIT-GATE MP-T15 ok=true；m04 FINAL-REPORT §五仍稱「MAKER 正式 AES 送審退回率」未註本機 gate／非 AES runtime（HANDOFF/TASKS 已改）；m05 GBRAIN persistence 只有 R-T1-16（未含 in-memory dict／未接 came SQLite／無重啟持久測試）之缺口未進 INHERITANCE-VERDICT caveats 或 UNKNOWN-DISCLOSURE；m06 SCOPE §3 寫 Track2 重生「一次」實為兩次／3 快照、SEAL-SCOPE excluded 含不存在 README.md。

## 四、可行動修補（給下一輪）

1. 對共用收據帳 **append 更正事件**（append-only，不改舊）：`T1-SEAL-READBACK-RESTORE-FINAL`（最新 archive 0609d481…/170/readback true/restore true/seal_digest 2375ac8e…、註明 supersedes seq10）、`T1-SECOND-SEAT-RECHECK`（讀 round-1/round-2 真實 verdict 檔）、`T1-CLOSEOUT-FINAL`（候選已激活）；並讓 `08` 的 payload 讀實際 `VERDICT-A/B.json` 或聚合 `VERDICT.json`。
2. 重封一次（或在 `08` 之後才封）使 CONTENT-MANIFEST == 現行 170 檔；若保留 post-seal 敘事，真的產生 `seal/POST-SEAL-NARRATIVE-MANIFEST.json` 記 10 個 docs 的 sha256；或把敘事清單與 SEAL-SCOPE 對齊（移除不存在的 README.md）。
3. 讓 `test_acc_02` 不綁目錄名（例如以 `fabric.TICKET_ROOT == TICKET` 與路徑相對關係驗證即可），使封存包可在任意乾淨路徑還原並 42/42 通過；重跑 restore drill 並更新 RESTORE-DRILL.json。
4. 修 `06`/`08`/`09` 的 verdict 檔名（讀 `round-N/VERDICT-A.json`+`VERDICT-B.json`，或要求聚合 `VERDICT.json`），重生 HANDOFF/FINAL-REPORT/ACCEPTANCE-CARD，使 round-1 明寫 FAIL 3/3/8、round-2 實值。
5. 其餘 minor 順手修或明文論證。

## 五、邊界與宣告

- 本席唯讀：只寫 `second-seat/round-2/VERDICT-B.{json,md}`；pytest 與 zip 解壓在 `%TEMP%`，`PYTHONDONTWRITEBYTECODE=1`、`-p no:cacheprovider`。
- 無越界寫入證據（pins 39 不變 + 4 變動皆 Track2 上游檔：manifest/receipt/envelope/T2_S3_HANDOFF）。
- 無超標字樣；S3=HOLD、ACC-2 OFF、soak 未完成、UNKNOWN/殘餘未改判；未把 Track3 格 PASS 當 S3 PASS。
- 同模型 bounded（`SAME_MODEL_BOUNDED_DEEPSEEK_V4_1_FLASH_FRESH_CONTEXT`），非跨家族獨立。
