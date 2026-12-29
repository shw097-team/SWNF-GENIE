# GOAL — 卡31｜傳令員段2最大範圍（S2-01..S2-05＋常設監督＋段3預建＋自動啟用閘）

- Ticket：`TRACK1-DAEMON-S2-2026-12-29`
- Parent ticket / own directory：`TRACK1-DAEMON-SHADOW-2026-12-29`
- Goal ID：`G-TRACK1-DAEMON-S2-2026-12-29`
- Plan：`track1-daemon-s2-plan-r1`
- 宣稱上限：`TEST_ENV_ONLY`；`host_authenticity_verified=false`；`formal_qualification=false`；`production_release=false`
- 模式：`COMPOSITE_SHADOW`（原啟用閘仍關、硬化後置）＋ Owner 2026-12-29 20:05/20:12 追加 `mvp_mode=enabled`（與啟用閘分開；單一 Codex 席位、一次一件、每件 Owner 當次核准；真派工以 MVP 窄範圍實測一件）
- 寫入面：只寫本 `segment2/**` 自有目錄；父目錄段0／段1封存 bytes 不改；共用收據帳只 append 摘要、前綴不改。
- 零裁決、無額度、無 LOOP 輪次上限；每 N 輪未結案強制自我 RCA 修機制續跑；UNVERIFIED/HOLD/列殘餘不是出口。

## 成功條件（全量）

1. S2-01：真 dispatch 白名單（工單類別、席位上限、目錄分區）；工單身分衍生確定性 idempotency key；崩潰中途 kill daemon 實測零重派；indeterminate 隔離佇列交 L1。假席位 drill 只標 daemon 邏輯驗證；真席位隔離工單為受控真派工，明列授權類別與目錄，兩者不得互充。approve 永遠 Owner；daemon 只 deny；approve 呼叫全拒絕入帳；權限模式釘版；spec hash 綁定；reply 批准類拒絕轉 L1；補償 spec 機械比對不得寬於原 spec；trust 升級只認 L1／第二席事件。
2. S2-02：Muse 控制面（status 查詢、派工請求信封、`trust=untrusted`、事件回傳）；決策只讀結構化欄位；信封身分 daemon 自產；journal schema 驗證；Claude custom connector 規格＋helper（token 只走 Secure Vault、只存 hash）；Hermes 冷啟動唯讀接管演練（只寫演練目錄、收據標非生產權威、不觸發遷移）。
3. S2-03：工單類別穩定分桶；同類不得同時 canary 真擋與傳令員真派；canary 對傳令員子集只記 would-block；116/300 分母唯一帳主；合成件排除分母；同類雙真負例拒。
4. S2-04：對帳為準、喚醒為提示（`task-list`／`dispatch-show` 撿掉件）；掉件撿回實測；重試前先對帳；永不重執行已派工單。
5. S2-05：Tailscale 三平面分開查與 RCA；serve 四層驗收（BackendState=Running＋Self.Online；serve＋憑證就緒＋Funnel 顯式關閉；Muse 端確切 MagicDNS HTTPS 實連；serve-injected header allowlist AND bearer 常數時間正負例）；token 輪替／分發只存 hash；需 Owner 動作先分類明列，不假裝上線。
6. 常設監督：Windows SCM 服務形狀（WinSW 或原生 serv 實測，不用 NSSM）、recovery actions、daemon 單例鎖＋啟動 replay 對帳後才接單、心跳過期由 L1 判讀告警、journal 只封存不刪（digest 鏈）、Orca 更新 fail-closed 重釘版 runbook 實跑。
7. 段3管線預建：`wait_events` 回件通道建好並 drill；明文預建不接管、手貼不退場。
8. 自動啟用閘：判準事前寫死；shadow 窗預登記；卡28／卡20 逐條件收據路徑＋欄位＋期望值＋digest＋新鮮度；Tailscale 四層；enforce 同期窗與啟用瞬間重查；護欄期 enforce 變更凍結新派工；全齊自動窄切片首啟；kill switch 秒級實測；核銷器故障注入維持合成模式並告警。
9. 驗收：drill 全綠；禁用面全集＋對抗負例（偽造收據／統計／header、雙真 canary、approve 繞過四面）第二席獨立設計至少一輪；第二席 blocking 0（same-model bounded 明標）；封存讀回還原 ok（含四處外部寫入回滾資料）；HANDOFF 明列啟用狀態／剩餘條件／護欄期數據。

## 不做

啟用前不對真席位派工（受控隔離工單除外且明列）；不 approve 下放；不擴段3接管生效；不組裝／宣稱 SUNF；不對外上推；不改 enforce 狀態；不改 canary 判準／護欄／分母；不代簽；不花真錢；不擴編艦隊；不碰 AES 安裝 cache；不碰軌二供件；不改段0／段1封存 bytes。

## 停點

施工＋drill＋啟用閘本體（含故障注入）驗收全綠、第二席 blocking 0、封存讀回還原 ok；**另依 Owner 2026-12-29 20:05/20:12 MVP 模式追加**：MVP 實測一件真工單全鏈閉環綠＋kill switch 實測＋使用說明落 HANDOFF 即停；原啟用閘與 shadow 窗列硬化後置，不再擋 MVP；真派工仍以 MVP 單席位逐件 Owner 核准為限，段3接管待 Owner 授權。

## Owner 2026-12-29 20:05/20:12 追加：MVP 模式（不重置原 goal/plan/停點/授權邊界）

1. 新增 `mvp_mode` 開關，與原 `enabled`／啟用閘分開，預設關；Owner 本指令即授權開啟。開啟後允許真派工，但每一件派工必須有 Owner 當次核准紀錄（信封／journal 含 `owner_approved`、`owner_approved_at`、`owner_approval_id`），無核准一律拒絕入帳；approve 永遠 Owner、不下放。
2. MVP 派工範圍（UX 驗證範圍，不是風險閘）：單一 Codex 席位 `seat_mvp_codex_01`、一次一件（上一件回件對帳／排程後才派下一件）、工單限研究／文件／隔離目錄小施工（`segment2/mvp/work`）；不公開發布、不花真錢、不碰憑證、不刪檔、不改 AES 安裝 cache。
3. 全鏈最小閉環實測一件真工單：用戶主聊天室／Muse 結構化請求 → 總管寫工單與看板卡 → Owner 按一次核准 → 傳令員派 Codex 席位（派工事件帶 `board_card_id`、總管同步看板 `IN_PROGRESS`）→ 席位執行 → 結構化回件 → journal 對帳（`task-list`/`dispatch-show` 撿掉件）→ 總管查核、更新看板排程（結案／待修／解鎖下一卡／續作開新卡）；kill switch 秒級停派實測一次。
4. 每件 MVP 派工全量入 journal（核准／派工／看板更新／回件／對帳／排程更新事件），標記 `mvp=true`、帶 `board_card_id`；這些真實事件之後直接供卡41 shadow 窗核銷，不另造分母。
5. UX 觀測欄位入帳：派工到席位開工延遲、回件延遲、Owner 核准等待、掉件／重派次數。
6. 不做：不因 MVP 宣稱啟用閘已過、不改 shadow 判準數字、不擴多席位／多件並行、不段3接管、不 enforce 變更；原啟用閘全齊後併入正式啟用是卡43 真門呈請。
7. 先對照段0＋段1 HANDOFF／contracts 原件與 Owner 20:05/20:12 定版；衝突處以 Owner 定版為準並登記（見 `governance/MVP-OWNER-DIRECTIVE-BASELINE-COMPARISON.json`），不以本房衍生文件互相背書。
