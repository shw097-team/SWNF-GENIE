# 卡30｜卡5 護欄綁定最大範圍施工（票63 索引）

**宣稱上限**：`TEST_ENV_ONLY`；`host_authenticity_verified=false`；`qualification=false`；`production_release=false`；`owner_acceptance=PENDING_OWNER`。

## 做了什麼／沒做什麼

- 上推 258 個 manifest-verified 封存檔＋seal metadata（29/29 BOUND、第二席 PASS、SEALED-COPY.zip）。
- 7 個封存後持續被 live scheduler/heartbeat 更新的檔（shared receipt summary、4 heartbeat、2 scheduler log）原 manifest sha 不符，不推並列 UNVERIFIED。

- 未改結案內容、未升格宣稱、未打 tag、未 force-push、未刪遠端檔。
- 殘餘／承接：full_enforce 未啟用、等待里程碑呈請；8 UNBOUND＋21 PARTIAL；首次 scheduled heartbeat 未觀察；承接卡31／Owner。

## 證據 manifest 與重跑入口

- 原件 manifest SHA-256：`f064f874d13bd9a67b547ad85f09fdad54491ba768d4e9aa85d9f850ff487777`（原檔如在本包內，以原件為準；未改 bytes）。
- 本次上推全樹逐檔 sha256 見 repo 根 `TICKET63-PUSH-MANIFEST.json`；fresh clone 可用同一表逐檔重算。
- 重跑入口：以 `seal/SEAL-MANIFEST.json` 與 repo 根 manifest 重驗；重跑見 `harness/`、`tests/` 與 `HANDOFF.md`。

## 原始對照與例外

未推 7 檔：`ledger/SHARED-RECEIPT-APPEND-SUMMARY.json`、`monitoring/heartbeats/W-DEADMAN.jsonl`、`W-DEADMAN.latest.json`、`W-SOAK-C5-3H.jsonl`、`W-SOAK-C5-3H.latest.json`、`state/scheduler-runs/SWNF-CARD5-W-DEADMAN.log`、`SWNF-CARD5-W-SOAK-C5-3H.log`；逐檔 expected/actual sha 見 `audit/SWNF-GENIE-all-anchors.json` 對應紀錄與原 manifest。
