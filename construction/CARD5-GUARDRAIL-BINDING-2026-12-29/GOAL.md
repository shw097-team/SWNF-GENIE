# GOAL — 【卡30】卡5 護欄綁定最大範圍施工

- **Goal ID**：`G-CARD5-GUARDRAIL-BINDING-2026-12-29`
- **Ticket**：`CARD5-GUARDRAIL-BINDING-2026-12-29-01`
- **Owner authority**：本次使用者直接指示（2026-12-29）；Owner 已於 2026-12-29 17:38（Asia/Taipei）採用卡5 最終判準。
- **Owner 採用全文**：
  > clean真件≥300零誤擋＋每段n≥73零誤擋（Wilson雙側95%上界<5%，z=1.96公式凍結，n=73上界4.999%）＋soak 72h期間clean≥30/護欄零觸發/到期重判＋假壞件分段注入漏放0＋啟用前第二席原始重算
- **治理生效路徑**：共用收據帳 `SHARED-RECEIPT-ACCOUNT.jsonl` 單一入帳點；判準修訂事件 append 後，經 readback 與 hash-chain 驗證生效。
- **宣稱上限**：`TEST_ENV_ONLY`；`host_authenticity_verified=false`；`formal_qualification=false`；`production_release=false`；`public_release=false`。
- **目前不做**：不提前啟用全量 enforce（116/300 未達且判準 epoch 已重置）；不組裝／宣稱 SUNF；不開 ACC-2/Gen2；不對外上推；不改 canary 判準或現行狀態語意；不改卡27封存 bytes；不代簽；不花真錢；不與卡31併票。

## 必須完成

1. 判準定版入帳：Owner 採用全文、追溯適用口徑、116 分母／排除件對帳、分段分類法凍結、新來源自動建段、誤擋標定者與排除件逐件入帳、peeking 防護。
2. Subject 身分先凍結再對帳：模型／基線／規則／量測工具／判準版本逐項對 Card28 刷新 p2 前後；116 成員、evidence hash、量測工具未變才沿用；任一變或刷新前快照不存在，寫死執行歸零或降級標記，禁推定未變；機械 digest 與「改一項→證據歸零回 SHADOW」實測。
3. Full-enforce executor／狀態機：`SHADOW/CANARY/FULL/ROLLED_BACK/LAPSED/PETITION`；判準即碼消費分母、分段、digest、心跳、護欄表；三權分離（append-only hash chain、判定綁輸入快照 digest、啟用令 TOCTOU 失效、冪等）；每次評估產生決策事件（`decision_id/guardrail_id/input_snapshot_hash/criterion_revision/status(pass|skip|warn|error|fail)/timestamp`）；skip/error 不計 BOUND 與 clean 分母、缺輸入即擋啟用；啟用決策／執行收據／首件判定三段對帳；到期失效內建於啟用檢查；卡31真派工錯開窗綁入；里程碑施工期間達標競態寫死。
4. 29 列逐列綁定：核心列開工前凍結（`C5-A04/A09/A12/A13`＋監看 fail-closed＋digest 歸零），核心列達「存在／接 live／弄壞實測／自然觸發」四級證據；8 UNBOUND 全施工、21 PARTIAL 全升 BOUND；核心列任一綁不進即只能宣告綁定未完成、auto_enable=false、維持降級呈請。
5. 故障注入矩陣實跑：gate 崩潰／逾時／壞輸出／缺欄位、心跳停、digest 變、到期撥鐘、恢復震盪、評估 error（分母讀不到）；啟用門 fail-closed、運行態回滾 fail-safe 逐路徑驗證；drill／假壞件出生標記機械排除出分母與 soak。
6. Watcher 實證：三 watcher 首 tick 三件套（排程器註冊證據＋`trigger_source=scheduled` 連續 tick＋重啟持久性）；心跳帶工作證據（本輪檢查／分母現值／digest）；殺 watcher drill（grace 到期→擋啟用／退 shadow＋門鈴）；peer dead-man 與共用 automation 單點（W-CARD18/W-EXPIRY 同 id）處置明列；逾期未跳 RCA 修機制續跑。
7. 驗收：綁定表 29 列逐列證據與等級、drill／注入矩陣全綠、合成 300 啟用預演（出生標記、明標非真件、不入分母）、第二席 fresh-context blocking 0（same-model bounded 明標）、封存讀回還原、HANDOFF。

## 停點

29 列全 BOUND（核心列負向實測過）、故障矩陣全綠、第二席 blocking 0、封存讀回還原 ok → 即停。下一階段待 Owner 授權；里程碑全驗後自動啟用依卡5 常設授權運行，不屬下一階段。
