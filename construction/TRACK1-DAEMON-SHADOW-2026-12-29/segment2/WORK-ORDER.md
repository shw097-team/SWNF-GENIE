# WORK ORDER — 卡31｜傳令員段2最大範圍（Owner 原文）

使用 AES，執行【卡31】傳令員段2最大範圍一口氣 LOOP 到結案。先設置可用的 goal、plan、TASKS、TASK LIST（原生 goal token budget 清除/無上限）；啟用原生多子代理併行與工具鏈；JIT+HARNESS+LOOP+動態 DAG 循環執行→審查→研究→RCA→修補→回歸→驗收至結案條件全達。零裁決、無額度、無 LOOP 輪次上限（每 N 輪未結案強制自我 RCA 修機制續跑），出口修到過，UNVERIFIED/HOLD/列殘餘不是出口；宣稱上限 TEST_ENV_ONLY，合成證據不得宣稱為真派工證據，預建≠接管生效、手貼未退場。

對象：SWNF_Workspace\TRACK1-DAEMON-SHADOW-2026-12-29（段0+段1 HANDOFF/contracts六動詞/state journal+heartbeat/governance權威邊界；三帳分工：傳輸事實歸傳令員帳、完成判定歸AES帳、授權政策歸GENIE帳，跨帳只引用id）。與卡28安裝刷新、卡20雙升格平行：開工凍結AES/介面subject digest入帳，卡28刷新完成後做delta重驗；寫入只進自有目錄＋共用收據帳append摘要（前綴不改）；外部寫入逐項列清單＋回滾法（Muse側connector helper、Windows監督註冊、Tailscale serve設定、Orca釘版），未列不做，封存還原含此四處；不碰AES安裝cache、不碰軌二供件、不改canary護欄/判準/分母。

## 做（全量）

1. **S2-01分區派工**：真dispatch白名單（工單類別/席位上限/目錄分區）、確定性idempotency key（工單身分衍生）永不重執行、崩潰注入（派工中途kill daemon）實測零重派、indeterminate隔離佇列交L1。席位分型明文：假席位drill只標daemon邏輯驗證；真席位隔離工單屬受控真派工，明列授權類別與目錄，兩者不得互充。approval永遠Owner：daemon只deny、approve呼叫全拒絕入帳、權限模式釘版、spec hash綁定、reply批准類拒絕轉L1、補償spec機械比對不得寬於原spec、trust升級只認L1/第二席事件。
2. **S2-02 L1介面**：Muse控制面（status查詢/派工請求信封/trust=untrusted標記/事件回傳，控制面決策只讀結構化欄位不讀席位自由文字、信封身分daemon自產、journal schema驗證），產出Claude側custom connector規格與helper（token只走Secure Vault、只存hash）；Hermes冷啟動唯讀接管演練（寫入只進演練目錄、收據標非生產權威、不觸發遷移）。
3. **S2-03 canary分桶歸因**：工單類別穩定分桶、同類不得同時canary真擋又傳令員真派、canary對傳令員子集只記would-block、116/300分母唯一帳主、合成件標記排除分母、同類雙真負例被拒實測。
4. **S2-04回件/重試/補償**：對帳為準喚醒為提示（task-list/dispatch-show撿掉件）、掉件撿回實測、重試前先對帳、永不重執行已派工單。
5. **S2-05 Tailscale**：先對帳RCA（MagicDNS註冊≠在線、BackendState=NoState≠未登入、connector pending是VM側狀態，三平面分開查）；serve上線四層驗收全過才算完成：BackendState=Running且Self.Online、serve+憑證就緒且Funnel顯式關閉入帳、Muse側對確切MagicDNS名HTTPS實連成功、身分allowlist（只認serve注入header，loopback/Host不信任）AND bearer常數時間比對正負例全過（偽造header/無token/錯token/非allowlist/allowlist空全拒）；token輪替/分發只存hash；需Owner動作先分類（PC登入/GUI重開/VM批准）明列呈報、不假裝上線，其餘先行。
6. **常設監督**：Windows SCM service形狀（WinSW/serv二選一實測，NSSM不用）、recovery actions、daemon單例鎖+啟動replay對帳後才接單、心跳過期由L1側判讀告警、journal保留只封存不刪（digest鏈）、Orca更新fail-closed重釘版runbook實跑（啟動自檢印當版指南、不猜旗標）。
7. **段3管線預建**：wait_events回件通道建好並drill，明文標預建不接管、手貼不退場。
8. **自動啟用閘**（判準事前寫死，daemon只執行不詮釋）：開工預登記shadow窗入帳——分母=Orca對帳期望事件、n≥60件零掉件零誤判、窗長≥72h、心跳覆蓋率≥95%（PC睡眠宣告時段排除並記錄）、未解escalation aging≤24h，事後不改門檻；卡28/卡20逐條件收據路徑+欄位+期望值+digest+新鮮度寫死，缺失/stale/不符=不啟用不推論；Tailscale四層全過；enforce同期窗=啟用時刻前後72h內無全量enforce啟用事件、啟用瞬間重查、護欄期內enforce變更自動凍結新派工。全齊自動窄切片首啟（低風險類別+單席位，護欄期72h或首30件先到者，異常自動回合成模式），啟用收據落共用帳+通知L1只報不問，擴大靠運行數據再核銷；kill switch回合成模式秒級實測。驗收含故障注入：核銷器崩潰/逾時/壞輸出/收據損壞/證據過期時維持合成模式且告警（核銷器壞掉不啟用）。
9. **驗收**：drill全綠、禁用面全集+對抗負例（偽造收據/統計/header、雙真canary、approve繞過四面）由第二席獨立設計至少一輪、第二席blocking 0（same-model bounded明標）、封存讀回還原ok、HANDOFF明文啟用狀態/剩餘條件/護欄期數據。

## 不做

啟用前不對真席位派工（受控隔離工單除外且明列）、不approve下放、不擴段3接管生效、不組裝/宣稱SUNF、不對外上推、不改enforce狀態、不代簽、不花真錢、不擴編艦隊。

## 停點

施工+drill+啟用閘（含故障注入）驗收全綠、封存讀回還原ok即停（真派工待判準全齊自動窄切片首啟，不佔席位等）；完成後即停，下一階段（段3接管）待 Owner 授權。

回報白話：Muse控制Codex全鏈drill結果、Tailscale四層狀態、啟用閘剩餘條件與shadow窗進度；結尾一句「這次放掉的東西最壞會怎樣」。
