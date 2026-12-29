# 受控隔離真派工工單（Card31 S2-01）

- Ticket：`TRACK1-DAEMON-S2-2026-12-29`
- Work order：`WO-S2-ISOLATED-2026-12-29-001`
- 授權類別：`CONTROLLED_ISOLATED_DRILL`（受控隔離工單；非自動啟用閘真席位）
- 席位型：`REAL_ISOLATED`
- 席位：`seat_track1_s2_isolated`
- 目錄分區：`segment2/drills/real-isolated-seat`
- 規格種類：`ISOLATED_ACK_ONLY`
- 效果：只把 Orca dispatch 收到的文字行做 SHA-256 記錄並回 `ISOLATED_SEAT_ACK <digest>`；不執行輸入、不改外部目錄、不呼叫網路、不花錢。
- 驗收標記：`TRACK1_S2_ISOLATED_ACK_2026_12_29`
- 回滾：關閉隔離 terminal；把 Orca task 標 cancelled/done；保留不可變審計列。
