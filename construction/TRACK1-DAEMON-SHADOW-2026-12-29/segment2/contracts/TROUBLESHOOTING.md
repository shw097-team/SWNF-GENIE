# 快速排障（卡31）

- 所有 gate 判斷先看 `evidence/08-ACTIVATION-GATE.json`；`composite_shadow` 代表未啟用窄切片，不代表施工失敗。
- Tailscale `BackendState=NoState` 只代表 tailscaled 尚無 backend state；不可直接等同「未登入」，需另查 `HaveNodeKey`、`AuthURL`、MagicDNS、serve、connector 三平面。
- `MagicDNS` 名稱存在／註冊不等於在線；`Self.Online` 與 `BackendState=Running` 才算 L1。
- Connector `pending` 是 VM 側狀態，不在本機 tailscale status。
- Orca 自檢 fail-closed：版本、指南、旗標、pipe 任一不符即拒絕啟動，不猜旗標。
- 真／假席位證據分開：`FAKE` 只證明 daemon 邏輯；`REAL_ISOLATED` 才是受控真派工。
