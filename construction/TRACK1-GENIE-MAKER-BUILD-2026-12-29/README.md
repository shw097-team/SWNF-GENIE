# TRACK1 — GENIE MAKER → SWNF GENIE 完整形交付（公開去識別參照）

> **宣稱上限：`TEST_ENV_ONLY`**｜`host_authenticity_verified=false`｜`formal_qualification=false`｜`production_release=false`｜`public_release=false`
> **Owner 已於 2026-12-29 10:46 ACCEPT 本票交付（含 Gen1 待接受一次呈請）**；接受不等於 ACC-2 enforce 啟用、S3 組裝或對外發布授權。
> 本目錄是 `TRACK1-GENIE-MAKER-BUILD-2026-12-29` 的去識別衍生匯出；raw private bytes 只留本地。本目錄的 `PUBLIC-MANIFEST.json` 是公開檔權威；歷史收據內的 sha256 指向本地原始檔。

## 內容地圖（接手開發入口）

- 意圖與範圍：[GOAL.md](GOAL.md)、[SCOPE-RECONCILIATION.md](SCOPE-RECONCILIATION.md)、[MUST-PASS-FREEZE.json](MUST-PASS-FREEZE.json)、[MUST-PASS-FREEZE-ADDENDUM-01-GBRAIN.json](MUST-PASS-FREEZE-ADDENDUM-01-GBRAIN.json)
- 藍圖（完整版 AMBP）：[AMBP-FULL.md](AMBP/AMBP-FULL.md)（14 章 42 條款）、[CLAUSES.tsv](AMBP/CLAUSES.tsv)、[TRACEABILITY-MATRIX.tsv](AMBP/TRACEABILITY-MATRIX.tsv)、GBRAIN/CAME 增補 [ADDENDUM-01-GBRAIN-CAME.md](AMBP/ADDENDUM-01-GBRAIN-CAME.md)
- 施工產物：`IMPLEMENTATION/geniefull/`（純 Python 3.12 stdlib）：[pave.py](IMPLEMENTATION/geniefull/pave.py)、[ioel.py](IMPLEMENTATION/geniefull/ioel.py)、[came.py](IMPLEMENTATION/geniefull/came.py)、[spfr.py](IMPLEMENTATION/geniefull/spfr.py)、[lafe.py](IMPLEMENTATION/geniefull/lafe.py)、[maker.py](IMPLEMENTATION/geniefull/maker.py)、[l1l2l3.py](IMPLEMENTATION/geniefull/l1l2l3.py)、[fabric.py](IMPLEMENTATION/geniefull/fabric.py)、[gbrain.py](IMPLEMENTATION/geniefull/gbrain.py)、[governance.py](IMPLEMENTATION/geniefull/governance.py)、[s3.py](IMPLEMENTATION/geniefull/s3.py)、[receipts.py](IMPLEMENTATION/geniefull/receipts.py)
- 驗收：42 條款↔42 案例↔42 測試，實跑 [SUMMARY.json](evidence/acceptance/SUMMARY.json)（42/42 PASS，exit 0，subject `sha256:140655d7…`）；測試 [test_full_acceptance.py](tests/test_full_acceptance.py)
- GBRAIN/CAME 承接：[INHERITANCE-VERDICT.json](evidence/gbrain/INHERITANCE-VERDICT.json)（9/9 語意規則、claim schema、多時態、未驗收不寫入、內部語意模型對帳、Gen1 薄核不得冒充完整承接）；[NINE-RULES-MATRIX.tsv](evidence/gbrain/NINE-RULES-MATRIX.tsv)、[CLAIM-SCHEMA.json](evidence/gbrain/CLAIM-SCHEMA.json)、[THIN-CAME-BOUNDARY.json](evidence/gbrain/THIN-CAME-BOUNDARY.json)
- 軌三啟用驗證：[S3-TRACK3-CELL-RECONCILIATION.json](TRACK3-ACTIVATION/S3-TRACK3-CELL-RECONCILIATION.json)、[drift-five-numbers.json](TRACK3-ACTIVATION/drift-five-numbers.json)、[citation-gate.json](evidence/track3/citation-gate.json)、[false-negative-batch2.json](evidence/track3/false-negative-batch2.json)、[conflict-round2.json](evidence/track3/conflict-round2.json)、[BLIND-ANSWER-DRILL/SCORE.json](TRACK3-ACTIVATION/BLIND-ANSWER-DRILL/SCORE.json)
- 量測門：[SHADOW-RESULT.json](MEASUREMENT/shadow/SHADOW-RESULT.json)、[REVEAL-SCORE.json](MEASUREMENT/checker-blind/REVEAL-SCORE.json)、[FORMAL-RETURN-RATE.json](MEASUREMENT/maker-formal/FORMAL-RETURN-RATE.json)、[S3-DETERMINATION.json](MEASUREMENT/s3-determination/S3-DETERMINATION.json)、[DRILL-RECEIPT.json](MEASUREMENT/acc2-readiness/DRILL-RECEIPT.json)、[FIRST-WINDOW-RECEIPT.json](MEASUREMENT/soak/FIRST-WINDOW-RECEIPT.json)
- 獨立審查：[VERDICT-A.json](second-seat/round-3/VERDICT-A.json)、[VERDICT-B.json](second-seat/round-3/VERDICT-B.json)（round-3 兩席 PASS，blocking 0／major 0；同模型 bounded）
- 治理候選：[CANDIDATE.json](GOVERNANCE/CANDIDATE-v1.1+track1-001/CANDIDATE.json)、[ACTIVATION-RECORD.json](GOVERNANCE/CANDIDATE-v1.1+track1-001/ACTIVATION-RECORD.json)（只在本票帳生效，現行基線未改）
- 封存 manifest：[SEAL-RECEIPT.json](seal/SEAL-RECEIPT.json)、[CONTENT-MANIFEST.json](seal/CONTENT-MANIFEST.json)、[READBACK.json](seal/READBACK.json)、[RESTORE-DRILL.json](seal/RESTORE-DRILL.json)、[SEAL-SCOPE.json](seal/SEAL-SCOPE.json)
- 交接與接受：[HANDOFF.md](HANDOFF.md)、[FINAL-REPORT.md](FINAL-REPORT.md)、[ACCEPTANCE-CARD.md](ACCEPTANCE-CARD.md)、[CLOSEOUT.md](CLOSEOUT.md)、[OWNER-ACCEPTANCE-RECEIPT.json](CLOSEOUT-OWNER-ACCEPT-2026-12-29/OWNER-ACCEPTANCE-RECEIPT.json)、[GEN1-OWNER-ACCEPTANCE-RECEIPT.json](CLOSEOUT-OWNER-ACCEPT-2026-12-29/GEN1-OWNER-ACCEPTANCE-RECEIPT.json)
- 殘餘與 UNKNOWN：[RESIDUAL-LEDGER.json](RESIDUAL-LEDGER.json)（17 筆新殘餘，未自簽接受）、[REPAIR-QUEUE.tsv](REPAIR-QUEUE.tsv)（9 筆）、[UNKNOWN-DISCLOSURE.md](UNKNOWN-DISCLOSURE.md)、[EXIT-GATE.json](EXIT-GATE.json)（17/17 工作項）
- 流程與工具：[harness](harness) 目錄（00–09 執行腳本）、[evidence/input-pins.json](evidence/input-pins.json)、[evidence/recheck-loop/RECHECK-SUMMARY.json](evidence/recheck-loop/RECHECK-SUMMARY.json)

## 如實狀態（不可超標）

- 驗收 42/42 PASS；真供件 shadow：真件 116（115 Track2 supply-v3＋1 真工單）、誤擋 0、Wilson95 upper 3.2056%、繞過 0、假完成 0（enforce 仍 OFF）。
- checker 隱藏卷盲測：bad 30/30、clean 0/30；MAKER 正式送審重審 n=20、returned 0（本機完整形 gate，非 AES runtime 帳本）。
- **S3 判定：HOLD（`s3_pass=false`）**。軌三格 PASS 只表示 baseline-v1.1 自身過門，不是 S3 過門；Owner CG-19 授權、Track2 closure 最終 HANDOFF/EXIT-GATE、G4/E1/166 AC 等缺口仍在。
- **ACC-2 enforce 未啟用**、SUNF 未組裝、S3 未組裝、soak 72h 未經時（elapsed=0）、外部消費者事件 0（「沒人用」不是「沒漂移」）、異碟第二副本未做。
- Track2 supply-v3 在本票期間多次原地重生（3 snapshots：`b3896e1d→8b618b95→92db40b0`），shadow 綁最後一次；若再變需重驗。
- 真工單 citation lint 0/2 合規（前 v1.1 格式，列修復佇列 RQ-03）；真違規語料 82/83 嚴格命中（1 漏為診斷文字 artifact）；clean 真 baseline 引用行 0/344 誤擋。
- 第二席為同模型 fresh-context bounded，非跨家族獨立；GBRAIN `GBrainStore` 為 in-memory 參考實作、未接 CAME SQLite/FTS5（殘餘 R-T1-17）。
- 殘餘照列不關：本票 17 筆、Gen1 30 筆、R-FLEET-01~06、R-T3-02/04/05B、RQ 9 筆。接受與上推不改變上述任何狀態。

## 怎麼跑（僅供參照，不是獨立可執行環境）

此公開目錄是**去識別參照匯出**，不是完整可重現實驗室。原始 42 測試中部分案例綁定本機唯讀外部輸入（Track2 supply-v3、Track3 baseline-v1.1、Gen1 量測），這些輸入未包含在公開 repo；`fabric.py` 以 `GENIEFULL_SWNF_ROOT` 指向私有 SWNF_Workspace 才可重跑全量 42 測試。純函式單元（PAVE/IOEL/CAME/SPFR/LAFE/MAKER/GBRAIN/L1–L3/S3 等）可直接以 Python 3.12 stdlib 匯入 `IMPLEMENTATION/geniefull/` 閱讀與移植。

## 去識別與雜湊

本目錄去掉本機絕對路徑、使用者目錄、暫存路徑、runtime IDs 與任何憑證；`node_modules`、DB、session/state、raw zip archive、seal readback/restore 副本、closure 上推腳本與憑證路徑均不匯出。詳 [EXPORT-NOTE.md](EXPORT-NOTE.md)、[EXCLUDED-MANIFEST.json](EXCLUDED-MANIFEST.json)、[PUBLIC-MANIFEST.json](PUBLIC-MANIFEST.json)、[PUBLIC-MANIFEST.sha256](PUBLIC-MANIFEST.sha256)、[PUBLIC-SECRET-SCAN.json](PUBLIC-SECRET-SCAN.json)。

Repo：`https://github.com/shw097-team/SWNF-GENIE`
