# L1 / Muse 控制面契約（S2-02）

## 查詢面

- `GET /status`：唯讀 snapshot（mode、activation state、journal chain、budget、remaining conditions）。
- 需要 `Tailscale-User-Login`（serve 注入）在 allowlist，且 `Authorization: Bearer <token>` hash 常數時間相符。
- `Host`、loopback、`X-Forwarded-User` 均不作身分依據。

## 派工請求信封

```json
{
  "envelope_id": "daemon-generated",
  "request_type": "DISPATCH_REQUEST",
  "ticket_id": "TRACK1-DAEMON-S2-2026-12-29",
  "work_order_id": "WO-...",
  "category": "LOW_RISK_READ_ONLY_CHECK",
  "target_seat": "seat_track1_s2_narrow_01",
  "partition": "segment2/drills/narrow-slice",
  "spec_hash": "sha256:...",
  "idempotency_key": "idem_...",
  "trust": "untrusted",
  "structured_fields": {}
}
```

- 身分欄位由 daemon 自產；外部提供之 `envelope_id`／`issued_by` 不接受覆寫。
- 控制面決策只讀結構化欄位；自由文字（body/note/comment/message）忽略且不得作為決策依據。
- 回件恆 `trust=untrusted`；升級只接受 L1／第二席事件。

## 事件回傳

- 事件以 `event_type`、`event_id`、`action_id`、`work_order_id`、`idempotency_key`、`dispatch_id`、`spec_hash`、`state` 等結構欄位回傳。
- 呼叫端需驗 journal schema 與 digest 鏈；不收自由文字作為狀態。
