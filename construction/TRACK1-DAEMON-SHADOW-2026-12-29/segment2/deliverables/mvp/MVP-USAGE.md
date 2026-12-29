# MVP 模式使用說明（Muse 發派工請求／Owner 核准與停派）

> 宣稱上限 `TEST_ENV_ONLY`；`host_authenticity_verified=false`。這是卡31 的
> MVP 模式操作介面，不是正式啟用、不是段3接管、不是 SUNF 組裝。
> `mvp_mode` 與原啟用閘分開；目前 `mvp_mode=enabled`（Owner 2026-12-29 20:05
> 指令授權），原啟用閘仍 `COMPOSITE_SHADOW` / `enabled=false` / 剩 25 條件
> （原 21 項判準未增刪；另 4 項為 Tailscale 證據過期 `TS-L*_EVIDENCE_STALE_OR_INVALID`，見 `evidence/08-ACTIVATION-GATE.json`）
> （硬化後置，不擋 MVP）。

## 0. 目前狀態（白話）

- MVP 現在可用：`mvp_mode` 已開，單一 Codex 席位 `seat_mvp_codex_01`、一次
  一件、每件仍需 Owner 當次核准。
- 第一件真工單已跑完整條鏈並結案：`WO-MVP-2026-12-29-002` / `CARD-MVP-002`
  → Orca 真 Codex 席位（`ctx_2de0700b0b3f` / `task_203ed905e444`）→ 產出
  `mvp/work/MVP-001-DELIVERABLE.md`（1400 字、四節齊全）→ 回件、journal
  對帳、看板 `DONE`、UX 欄位入帳。
- 第一次嘗試 `WO-MVP-2026-12-29-001` 被 Orca 在開席位前就以
  `no_active_sender_terminal` 拒絕（沒有任何 worker 真的啟動）；broker 因
  已寫入 `DECISION_PENDING` 而 fail-closed 標 `INDETERMINATE`，該工單永不
  重派；看板 `CARD-MVP-001` 標 `BLOCKED` 保留審計。第二次用新的工單
  `...-002`、新看板卡與新核准紀錄才真派工。
- Kill switch 實測：閂鎖延遲 15ms、拒絕新派工 3.7ms、dispatcher 0 次呼叫；
  演練後依 Owner 20:05 授權恢復 `mvp_mode=enabled`（有獨立 journal 事件）。

## 1. Muse 如何發派工請求（結構化，不用自由文字猜）

Muse 側不再直接叫 Orca；它把結構化派工請求交给總管／傳令員。欄位規格見
`deliverables/mvp/MVP-ENVELOPE-SPEC.json`：

- 必要：`ticket_id`、`work_order_id`、`category`（限
  `MVP_CODEX_RESEARCH_DOC` 或 `MVP_CODEX_ISOLATED_SMALL_BUILD`）、
  `target_seat=seat_mvp_codex_01`、`partition=segment2/mvp/work`、
  `spec_kind`、`spec_hash`、`paths`、`mvp=true`、`board_card_id`。
- 請求階段**不要**填 `owner_approved`（Owner 還沒核准）；先由總管寫工單
  JSON，再執行：

```powershell
python tools/mvp_courier.py request --work-order-file mvp/work-orders/<WO>.json
```

這會：以 daemon 自產身分建立 `DISPATCH_REQUEST` 信封（寫
`mvp/envelopes/<WO>-ENVELOPE.json`）、journal 記 `MVP_BOARD_CARD_CREATED`
（看板 `TODO`）與 `MVP_DISPATCH_REQUESTED`（`mvp=true`、
`board_card_id`）。目前 Muse 遠端（Tailscale）未上線，Muse 端只能以結構化
信封檔／connector helper 交件，不能直接打本機 HTTP；status HTTP 仍唯讀。

## 2. Owner 如何核准（每件按一次，approve 永遠 Owner）

Owner 在 PC 上看到工單與看板卡後，執行（`--source owner`；若以 Owner 指令
轉錄則用 `owner_directive`，並保留指令編號）：

```powershell
python tools/mvp_courier.py approve `
  --work-order-file mvp/work-orders/<WO>.json `
  --owner-approval-id OWNER-APPROVAL-<date>-<seq> `
  --owner-directive-ref <Owner 這次核准的編號或訊息時間> `
  --source owner
```

效果：journal 追加 `MVP_OWNER_APPROVAL`（綁 `work_order_id`、`spec_hash`、
`board_card_id`，單次使用、6 小時內有效），工單檔寫入 `owner_approved:
true`、`owner_approved_at`、`owner_approval_id`，另存核准證據到
`mvp/approvals/`。**沒有這個紀錄，派工一定被拒並寫 `DISPATCH_REJECTED` 入
帳**；daemon 不可自己 enable、也不可自己 approve（journal 只收 Owner 來源）。

## 3. 傳令員如何派工與收尾

Owner 核准後，傳令員（單一 Codex 席位）執行：

```powershell
python tools/mvp_courier.py dispatch `
  --work-order-file mvp/work-orders/<WO>.json `
  --seat-spec-file mvp/seat-specs/<WO>-SEAT-SPEC.md
```

- `dispatch` 先檢查 `mvp_mode`、Owner 核准紀錄、是否已有未結案工單；全部
  通過才叫 `orca orchestration worker-start --agent codex`，把派工事件
  （`mvp=true`、`board_card_id`、`owner_approved`、`owner_approved_at`）與
  看板 `IN_PROGRESS`、席位開始事件寫入 journal。
- 同一個 `work_order_id` 重送永遠 `ALREADY_CONSUMED`，不會重派。
- 完成後收尾（等席位交付檔、記錄結構化回件、journal 對帳、更新看板排程、
  記 UX 欄位）：

```powershell
python tools/mvp_courier.py complete `
  --work-order-file mvp/work-orders/<WO>.json `
  --deliverable mvp/work/<交付檔>.md
```

`complete` 會產生 `MVP_REPLY_RECEIVED`（`reply_status` 只能是
`COMPLETED/NEEDS_FIX/FAILED/BLOCKED`，路徑限 `segment2/mvp/work`）、
`MVP_RECONCILED`（唯讀重查 `task-list`/`dispatch-show` 撿掉件，永不重派）、
`MVP_SCHEDULE_UPDATED`（`CLOSE_CARD`／`NEEDS_FIX`／`UNLOCK_NEXT_CARD`／
`OPEN_FOLLOWUP_CARD`）與 `MVP_UX_METRICS`。看板卡機械投影為 `DONE`／
`NEEDS_FIX` 等，不靠自由文字猜狀態。

## 4. Owner 如何停派（kill switch）

```powershell
python tools/mvp_courier.py kill --reason-code OWNER_KILL_SWITCH
```

- 立即把 `mvp_mode` 關掉並閂鎖（journal `KILL_SWITCH_ACTIVATED`，`mvp=true`）；
  之後任何新派工在 gate 就被拒（`MVP_KILL_SWITCH_LATCHED`），不呼叫
  dispatcher、不碰 Orca，實測毫秒級（<1000ms）。
- 已派出的工單不會自動重派、不會自動補償。
- 閂鎖後要恢復，必須 Owner 明確執行
  `python tools/mvp_courier.py enable --owner-directive-ref <新 Owner 指令>`；
  daemon 不會自己解除。

## 5. 查狀態

```powershell
python tools/mvp_courier.py status
```

輸出 `mvp_mode` 狀態、gate、board projection、journal MVP event counts。
原 `activation` 狀態仍是 `COMPOSITE_SHADOW`，不因 MVP 改變。

## 6. 還缺什麼才不用逐件核准

現在**每件都要 Owner 按一次核准**（這是 Owner 定版，不下放）。要改成常設
授權類別（不用逐件按），需另走卡43 的真門呈請：原啟用閘判準全齊（shadow
窗 n≥60 / 72h / 心跳覆蓋 ≥95% / 卡20 fresh re-pin / Tailscale 四層 /
enforce 同期窗）＋卡39/40/41 硬化與運行數據核銷，再由 Owner 批准把
`mvp_mode` 併入正式啟用。本票不宣稱那些條件已過，也不改任何 shadow 判準。
