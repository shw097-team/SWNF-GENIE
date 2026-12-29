# 自動啟用閘判準預登記（事前寫死）

- Criteria ID：`CARD31-ACT-GATE-v1`
- 檔案：`config/activation-criteria.json`
- 預登記時刻：`2026-12-29T10:04:42Z`
- 原則：daemon 只執行、不詮釋；事後不改門檻；缺件／stale／digest 不符／欄位不符一律不啟用。

## 事前門檻（摘要）

1. **Shadow 窗**：分母＝Orca 對帳期望事件（依 `work_order_id` 去重）；`n >= 60`；掉件 `0`；誤判 `0`；窗長 `>= 72h`；心跳覆蓋率 `>= 95%`（PC 睡眠僅限已宣告且記錄時段可排除）；未解 escalation aging `<= 24h`；合成件排除分母。
2. **卡28 安裝刷新**：6 條件逐一綁 receipt 路徑、欄位、期望值、sha256、timestamp、max age 24h；包含 `ok=true`、p2 subject `34fe…`、cache fingerprint `ok=true`、fresh smoke `ok=true`、seat2 mount `ok=true`、rollback `ok=true`。
3. **卡20 雙升格**：6 條件逐一綁 `CARD20_ROOT` 路徑、欄位、期望值、sha256、max age 24h；包含 final verification `ok=true`、label state `REFERENCE_QUALIFIED_ACTIVE`、`promotion_applied=true`、`runtime_consumption_allowed=false`、Owner amended acceptance、promotion receipt event_count 3。
4. **Tailscale 四層**：`TS-L1` BackendState=Running 且 Self.Online；`TS-L2` serve 精確 target＋憑證就緒＋Funnel 顯式關閉；`TS-L3` Muse 端對確切 MagicDNS HTTPS 實連；`TS-L4` 只認 serve-injected header identity + bearer constant-time，正負例全過。Owner 動作不得標 pass。
5. **Enforce 同期窗**：啟用時刻前後 72h 無全量 enforce 啟用事件；啟用瞬間重查；護欄期 enforce 狀態改變自動凍結新派工。
6. **窄切片首啟**：僅低風險類別＋單席位；護欄期 72h 或首 30 件先到者；異常自動回合成模式；啟用收據落共用帳＋通知 L1 只報不問；擴大需運行數據再核銷。
7. **故障注入**：核銷器 crash／timeout／壞輸出／收據損壞／證據過期 → 維持合成模式並告警；核銷器壞掉不啟用。
8. **Kill switch**：回 `COMPOSITE_SHADOW` ≤ 1000ms，留事件與通知。

## 不可變性

開工共用收據會記錄本檔 sha256；後續 gate 執行器先驗 digest，執行中若與開工 digest 不符即 fail-closed。
