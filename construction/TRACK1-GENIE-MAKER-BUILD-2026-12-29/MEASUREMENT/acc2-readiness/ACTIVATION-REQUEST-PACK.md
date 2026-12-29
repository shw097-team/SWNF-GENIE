# ACC-2 enforce 啟用呈請包（呈請 Owner 決定，本票不啟用）

- shadow 判準（真件 n=116）：誤擋 0/116 = 0.0000%（≤5%）；繞過穿透 0；假完成 0；shadow 判準 PASS
- 演練：canary 注入 → 告警 → 沙箱 enforce 攔截 → rollback 回 SHADOW；`real_acc2_enabled=false`
- 尚未滿足／待 Owner 決定：Owner 授權 ACC-2 enforce 啟用（本票唯一合法停等之一）
- 建議：待 Owner 檢視 shadow/soak 與本呈請包後決定；本票不代啟用、不自簽。
