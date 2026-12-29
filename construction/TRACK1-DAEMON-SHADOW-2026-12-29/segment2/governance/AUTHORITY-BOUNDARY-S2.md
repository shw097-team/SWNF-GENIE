# 權威邊界 — Segment 2 增補

承繼段0／段1 `AUTHORITY-BOUNDARY.md`，不新增第二授權來源：

| 帳／面 | 唯一權威 | 本票限制 |
|---|---|---|
| 傳令員帳（`state/journal.sqlite`） | 傳輸事實、dispatch 決策、idempotency、indeterminate 隔離、回件信封（untrusted）、心跳／觀察 | 不是授權裁決，不是驗收；approve 永不在此放行 |
| AES 帳 | 施工、測試、drill、封存、讀回、驗收（`TEST_ENV_ONLY`） | 不改軌二供件、不碰 canary 分母 |
| GENIE 帳 | Owner 授權、canary 判準／護欄／enforce 狀態、常設規則 | 本票不改任何 GENIE/canary bytes；只讀收據 digest |
| Muse 投影 | 由權威帳重建的唯讀投影、控制面通知 | 只引用 event/action/idempotency/dispatch id；不可作原始真相 |
| Orca | 搬運、門鈴、task/worker/terminal 狀態 | 只作傳輸事實；控制面決策不讀席位自由文字 |

## 跨帳引用規則

1. 跨帳只引用不可變 ID／digest：`ticket_id`、`event_id`、`action_id`、`work_order_id`、`idempotency_key`、`dispatch_id`、`spec_hash`、receipt digest。
2. 回件信封固定 `trust=untrusted`；升級信任只接受 L1 或第二席事件（`L1_TRUST_UPGRADE`／`SECOND_SEAT_TRUST_UPGRADE`）。
3. 批准（approve）永遠 Owner；daemon 只有 deny，沒有 approve 介面；任何 approve 呼叫四種繞過面全部拒絕並入帳。
4. 真派工啟動權只屬事前寫死之自動啟用閘；啟用前僅 `CONTROLLED_ISOLATED_DRILL` 受控隔離工單可獲授權，且與 `FAKE` 邏輯 drill 分開標記。
5. 共用收據帳只 append 摘要；前綴及先前行位元組不改。
