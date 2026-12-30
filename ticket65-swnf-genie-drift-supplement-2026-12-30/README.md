# Ticket 65｜SWNF-GENIE drift 8 檔 dated 增補包（additive supplement）

**宣稱上限**：`TEST_ENV_ONLY`；`host_authenticity_verified=false`；`formal_qualification=false`；`production_release=false`；`public_release=false`。未改任何封存 bytes、未改既有遠端檔、未打 tag、未 force-push。

## 這是什麼

- 票63 結案收據列 SWNF-GENIE 卡17（1 檔）＋卡30（7 檔）封存後漂移共 **8 檔**，當時依 manifest 對照不符排除未推。
- 票65 子件 3 逐檔三方對照（共同祖先＝封存 manifest 期望 bytes／遠端 anchor `6bb657c`／本地捕獲 bytes）：
  - 遠端 anchor 上 **8 檔皆無 loose 檔**（`remote_presence=ABSENT_LOOSE`）；遠端封存 ZIP（卡17 `seal/TRACK3-BASELINE-ACTIVATION-2026-12-29.zip`、卡30 `seal/SEALED-COPY.zip`）內已含共同祖先 bytes（sha256 與 seal manifest 期望值相符）。
  - 正規化比對（strip BOM → decode → CRLF→LF → SHA-256）**8 檔皆不相等**：無「僅換行編碼差」、無「遠端較新」、無「無法判定」；8 檔全部為 **LOCAL_INCREMENT**（封存後本地狀態前進：append-only 心跳／scheduler 記錄、累計摘要、latest 指標、timestamp-only 刷新）。
  - 逐檔分類與去向：**8/8 全部以本 dated 增補包 additive 上推**（`ADDITIVE_SUPPLEMENT_PUSH`），零無主；未對任一方向 bulk 覆寫。
- 本包為 **additive supplement**：不改、不取代、不刪除任何 seal manifest／receipt／封存 ZIP member／共同祖先 bytes；**封存祖先仍是封存狀態正本**，本包只記錄 `capture_utc` 當時觀察到的較後本地狀態。

## 逐檔三方對照（full sha256 見 `SUPPLEMENT-MANIFEST.json`）

| # | 卡 | 檔（repo 相對路徑，位於 `payload/` 下鏡像） | 祖先 bytes | 本地 bytes | 祖先 sha256（12） | 本地 sha256（12） | 分類／子型 | 去向 |
|---|---|---|---:|---:|---|---|---|---|
| 1 | 17 | `construction/TRACK3-BASELINE-ACTIVATION-2026-12-29/evidence/residuals/CARD16-RESIDUAL-WRITEBACK.json` | 17936 | 17936 | `758c544a40f1` | `84d9a92b9d94` | LOCAL_INCREMENT／TIMESTAMP_ONLY_REFRESH | ADDITIVE_SUPPLEMENT_PUSH |
| 2 | 30 | `construction/CARD5-GUARDRAIL-BINDING-2026-12-29/ledger/SHARED-RECEIPT-APPEND-SUMMARY.json` | 2374 | 2844 | `fdd57359ce73` | `56902818b140` | LOCAL_INCREMENT／CUMULATIVE_SUMMARY_UPDATE | ADDITIVE_SUPPLEMENT_PUSH |
| 3 | 30 | `construction/CARD5-GUARDRAIL-BINDING-2026-12-29/monitoring/heartbeats/W-DEADMAN.jsonl` | 11444 | 37247 | `d9baa128fa63` | `c9ecacbb0f59` | LOCAL_INCREMENT／APPEND_ONLY_EXTENSION | ADDITIVE_SUPPLEMENT_PUSH |
| 4 | 30 | `construction/CARD5-GUARDRAIL-BINDING-2026-12-29/monitoring/heartbeats/W-DEADMAN.latest.json` | 1932 | 1932 | `bec8095159aa` | `1d9376fd1c8a` | LOCAL_INCREMENT／LATEST_SNAPSHOT_UPDATE | ADDITIVE_SUPPLEMENT_PUSH |
| 5 | 30 | `construction/CARD5-GUARDRAIL-BINDING-2026-12-29/monitoring/heartbeats/W-SOAK-C5-3H.jsonl` | 21800 | 30900 | `39b23415b0fb` | `80c16dcb2c99` | LOCAL_INCREMENT／APPEND_ONLY_EXTENSION | ADDITIVE_SUPPLEMENT_PUSH |
| 6 | 30 | `construction/CARD5-GUARDRAIL-BINDING-2026-12-29/monitoring/heartbeats/W-SOAK-C5-3H.latest.json` | 2234 | 2240 | `32f5ef19a4f2` | `3af27ee7872a` | LOCAL_INCREMENT／LATEST_SNAPSHOT_UPDATE | ADDITIVE_SUPPLEMENT_PUSH |
| 7 | 30 | `construction/CARD5-GUARDRAIL-BINDING-2026-12-29/state/scheduler-runs/SWNF-CARD5-W-DEADMAN.log` | 3076 | 11172 | `710d8e5d7948` | `9c31b1fd078a` | LOCAL_INCREMENT／APPEND_ONLY_EXTENSION | ADDITIVE_SUPPLEMENT_PUSH |
| 8 | 30 | `construction/CARD5-GUARDRAIL-BINDING-2026-12-29/state/scheduler-runs/SWNF-CARD5-W-SOAK-C5-3H.log` | 4322 | 6722 | `0a4386218819` | `24ae62c209c0` | LOCAL_INCREMENT／APPEND_ONLY_EXTENSION | ADDITIVE_SUPPLEMENT_PUSH |

（capture 時間：`2026-12-30T05:51:29Z`–`05:51:31Z`；live 檔於捕獲時前後讀取確認穩定，逐檔 `capture_utc` 見 manifest。祖先期望值取自各包 seal manifest；本機祖先副本位於 `seal/readback`／`seal/restore-drill`，已核 sha 相符。）

## supersede／補充關係（逐檔）

1. `CARD16-RESIDUAL-WRITEBACK.json`：**補充**封存 readback；僅 `generated_at_utc` 由 `2026-12-29T14:38:59Z`→`2026-12-29T14:49:54Z`，其餘 JSON leaf 全同。封存祖先仍為封存狀態正本。
2. `SHARED-RECEIPT-APPEND-SUMMARY.json`：**累計摘要之後繼**；加入 closing event `CARD5-GUARDRAIL-BINDING-CLOSED-2026-12-29`（seq 4、account line 152），`own_event_count 3→4`、`after_line_count 146→152`；封存祖先在其 146 行時點仍有效。
3. `W-DEADMAN.jsonl`：**append-only 補充**；祖先 8 行 bytes 為本檔精確前綴，新增 16 條 hourly heartbeat（`2026-12-29T13:46:05Z`..`2026-12-30T05:46:06Z`），全 `OK`、`bell=false`。
4. `W-DEADMAN.latest.json`：**latest 指標快照補充**（僅取代封存時指標快照）；與本地 jsonl/log 尾端一致。
5. `W-SOAK-C5-3H.jsonl`：**append-only 補充**；祖先 12 行 bytes 為精確前綴，新增 5 條（`2026-12-29T14:56:02Z`..`2026-12-30T02:56:02Z`）；`soak_elapsed_hours 12.4628→24.4631`、`denominator 116/300`、`soak_complete=false`。
6. `W-SOAK-C5-3H.latest.json`：**latest 指標快照補充**；與本地 soak jsonl 尾端一致。
7. `SWNF-CARD5-W-DEADMAN.log`：**append-only 補充**（UTF-16LE+BOM+CRLF）；祖先 7 行為精確前綴，新增 16 行 scheduler run records，heartbeat id/digest 對應新增 jsonl。
8. `SWNF-CARD5-W-SOAK-C5-3H.log`：**append-only 補充**（UTF-16LE+BOM+CRLF）；祖先 9 行為精確前綴，新增 5 行對應新增 soak heartbeats。

## 掃描與邊界

- 掃描（本包 8 檔＋manifest）：ticket65 全層掃描器（原始 bytes strings／utf-16／解碼文字／編碼還原／base64／archive）→ 憑證、email、手機、身分證規則候選 **0**，真命中 **0**。
- 未含真 KEY、商業課程原文、casting names、個資、憑證；未改任何結案原文；未升級宣稱。
- 本包僅新增；原封存套件（`construction/CARD5-GUARDRAIL-BINDING-2026-12-29/`、`construction/TRACK3-BASELINE-ACTIVATION-2026-12-29/`）內既有檔案與 manifest 一位元組未動。
