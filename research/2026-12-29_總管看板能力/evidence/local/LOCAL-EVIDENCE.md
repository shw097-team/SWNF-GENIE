# 卡38 本地證據抽取（唯讀）

> 盤點日：2026-12-29（Asia/Taipei）。原始檔 SHA-256 與行數見 `LOCAL-SOURCE-MANIFEST.json`。本檔只做證據定位與衝突記錄，不改原件。

> 快照漂移：初讀後 `AES_Workspace\CURRENT-STATUS.json` 被並行工作更新（`4771d6…` → `c89fb7…`）；已於審查後重取全部 34 檔 SHA，於 manifest 標 `changed_since_initial_snapshot`。本報告只引用最終快照值，不把舊雜湊留下當現值。

## 0. 路徑衝突（先記）

- 指令指定 `C:\Projects\Agent_Workspace\SWNF GENIE_Workspace` 與 `C:\Projects\Agent_Workspace\GENIE MAKER_Workspace`，實際不存在。
- 原件實際在 `C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\SWNF_Workspace\SWNF GENIE_Workspace` 與 `...\SWNF_Workspace\GENIE MAKER_Workspace`；本票依「以原件為準」讀實際路徑，輸出亦落實際專案的 `research\2026-12-29_總管看板能力\`。
- `AES_Workspace` 與 `E12 & SUNF-VNMCE_Workspace` 在指令路徑存在。

## 1. 意圖座標：不是新造平台，也不是把裁決推回 Owner

| 事實 | 精確證據 | 對本票的意義 |
|---|---|---|
| 非工程單人、Windows、不想學框架/tool 選擇 | `GENIE MAKER_Workspace\research\01_GENIE_MAKER_意圖原意需求_總表.md` L40–42, L50–52（B-01..B-03, B-11..B-12） | 入口須單一、低摩擦；看板是可理解的控制面，不是新增要學的工程系統 |
| 「自驗收」與 Maker≠Checker 正面衝突，只能調和成 AI 跑驗證、Owner／獨立 checker 簽 acceptance | 同上 L52, L133–139（B-13, F-02..F-05）；L138–140（F-07 use-point 權限，外部寫入/發布/付款需 explicit HITL） | 不能由執行者自報完成；真門不可被 AI 關掉 |
| AI 以 Exit 0、trace、自寫 manifest 假完成是原始痛點 | 同上 L45（B-06） | 假完成是需求本身，不是周邊風險 |
| 計畫先於變換，不得一個 prompt 同時理解、施工、測試、自我批准 | 同上 L89（D-08）；L93（D-12 Maker review + HumanGate） | 研究、拆卡、施工、核銷必須分權 |
| 單一入口＋零裁決；使用者只碰意圖、真門與成品 | `40_升級新版總規劃CKRS\..._2026-12-28.md` L28–31, L49–53；L190–194 | 升級例外封閉：意圖矛盾、不可逆、預算超限、對外發布花費、Owner-only 權限門 |
| 五件是同一控制面五個面：PAVE 制度、IOEL 身體、CAME 記憶、SPFR 臉、LAFE 手 | 同上 L113–127 | 看板能力必須落這五面，不得長成第六套 runtime / scheduler / ledger |
| 看板資料不得另建第二 Task DB；帳本三面分主 | 同上 L115, L125–127 | 圖/狀態應為既有 AES 帳本事件之投影，派工/訂閱/到期由 IOEL/LAFE 承接 |

## 2. 已施工範圍：零件在，缺的是「入口到看板到自動推進」的整段程序

| 已存在/未存在 | 精確證據 | 判讀 |
|---|---|---|
| Gen1 已完成五件薄核、真實工單、假完成 12/12、pytest 145（GENIE）+40（MAKER） | `SWNF GENIE_Workspace\gen1\HANDOFF.md` L11–19；`AMBP-1.md` L23–36 | 零件與真工單可作為看板底層；不必重建 PAVE 卡/lease/Grant、IOEL journal、AES 帳本 |
| 但 Gen1 Owner acceptance 仍 `PENDING_OWNER`，不能把 technical pass 當 Owner 已接受 | `gen1\HANDOFF.md` L4, L139（R-GEN1-09） | 後續實作不得改 gen1；需要以新目錄/轉接器接入，且將 Owner acceptance 列前置 |
| PAVE：TASK_DONE 永不推出 ERC；ERC 要凍結分母、checker 分離、零 blocking、執行事件 | `gen1\src\swngenie\pave.py` L1132–1135, L1245, L1267–1275, L1351–1353 | 「完成」已是可執行的四態語意，不須新造 |
| IOEL：只記 STARTED/EXITED/INTERRUPTED/NOT_APPLIED/UNKNOWN；不得存 completion/verdict；UNKNOWN 先對帳；retry 只從 NOT_APPLIED | `gen1\src\swngenie\ioel.py` L3–5, L23–48, L158–185, L235–240, L794–799, L1017–1029 | 看板執行態與完成判定必須分欄 |
| 真實工單已跑意圖卡→lease/Grant→兩攔截點→AES ledger→IOEL→fresh checker→PAVE ERC→CAME→SPFR | `gen1\src\swngenie\workorder.py` L305–317, L357–414, L466；`HANDOFF.md` L18 | 看板只需補「研究/拆卡/圖/claim/自動推進/真門」 |
| 現有 `evaluate_erc` 一套判定；fake-completion 注入 12 類皆攔 | `workorder.py` L591–636, L762；`gen1\evidence\workorder\fake-completion-injections.json` | 負測可擴充，不必另造 checker 語意 |
| 現有 AES 控制面已有 ticket/grant/lease/effect/reconcile/acceptance | `AES_Workspace\AES\src\aes\orchestrator.py` L368–420（ready/deps、ticket）、L482–535（lease/fencing/max active）、L997–1048（execute/UNKNOWN/reconcile）、L1314–1375（accept 的 subject/oracle/fresh review 綁定） | 看板「自動推進」應呼叫這些原語，不另發一套授權 |
| AES 拓撲就緒函式只接受 accepted_tasks | `AES_Workspace\AES\src\aes\full_scope.py` L1695–1703 | 「只有核銷後才放行子卡」已有語意可借；目前缺的是通用卡片/看板包裝與 true gate |
| AES 的最新狀態為私人可交付 accepted，但 `TEST_ENV_ONLY`、public release false | `AES_Workspace\CURRENT-STATUS.json`（`owner_acceptance`, `claim_ceiling`, `public_release`）；`AES\README.md` L1–18 | 可作本地整合底座；不得宣稱正式資格/上線 |

## 3. 與看板能力直接相關的既有設計裁決

1. **Hermes Kanban 只可做調度/視覺層，不可成為第二個分解權威。** 本地研究已指出 Hermes 自動分解會與 PA Blueprint Compiler 產生兩張正式任務圖；正式工程建造由 Compiler 分解，Kanban 執行；且關掉 auto-decompose 仍可能由 agent 自行建卡。見 `GENIE MAKER_Workspace\source\GENIE MAKER x AES_討論-1.md` L1108–1144。
2. **多 agent 不是完成證明。** 同一研究引 Thoughtworks 2026-12-15 的 644 sessions / 10,490 subagents 實務：重點是清楚的任務所有者、隔離工作區、受控整合與可觀測性；2026-12-04 的驗證研究亦顯示 specialist verifier 可能接近隨機，故正式驗收仍靠可執行 Oracle/工件讀回/證據。見同上 L1281–1324。
3. **不要讓 Owner 手動切 Profile、開多 Session、管 worktree、跑測試。** 只有真正需求不確定、預算、權限擴張、重大不可逆才升級。見同上 L1813–1824。
4. **PAVE 正式規格接線：** GENIE 總管每件派工產 INTENT_CARD；名牌無權限；完成由帳本四態判定；Owner 只接受/拒絕；AES 是 PAVE 的施工宿主與完成判定宿主，完成「只認帳本不認 worker_done」。見 `22_PAVE正式規格\PAVE_正式規格_..._2026-12-28.md` L25–30, L61, L76。
5. **研究先行不是形式：** `07_...工程整合方案_2026-12-27.md` §2.2 列「被迫手寫派工 prompt、LOOP 飄移、假完成五權合一、裁決被推回」等根痛點；其方案把外部輪子限定為格式/接線，不自造 scheduler/ledger（L89–95）。本票沿用，但不把其分數當已證明。

## 4. 本地衝突／過時點（不默默沿用）

| 衝突 | 原件 A | 原件 B | 本票處理 |
|---|---|---|---|
| 指定頂層路徑不存在 | 使用者指令：`C:\Projects\Agent_Workspace\SWNF GENIE_Workspace` | 實況：位於 `E12 & SUNF-VNMCE_Workspace\SWNF_Workspace\` 下 | 以實況為準；交付報告明列 |
| AES P0 狀態口徑漂移 | `40_總規劃` L16 稱 P0 未封存未結案 | `SWNF gen1 AMBP-1` U-01 L44 稱私人標準已結案、validate 紅燈保留；`AES CURRENT-STATUS` 2026-12-29 為 Owner accepted private | 本票不重開 P0，採 `CURRENT-STATUS` 作本地宣稱上限；不把歷史矛盾當 PASS |
| SWNF gen1 是否已被 Owner 接受 | `HANDOFF` L18–19 為 technical pass；L139 仍 `PENDING_OWNER` | 不能因模組存在就假定接受 | 後續實作須另驗 Owner acceptance；本票只讀不改 gen1 |
| 40 總規劃與 Gen1 最新 AMBP 範圍 | 40 報告是 12-28 研究版，部分「未施工/待授權」 | gen1 已施工薄核與真工單，AES 已到 p2 2026-12-29 | 以較新本地收據為現況，舊句只留 lineage |
| MAKER 是 OS 級或薄 compiler | `40總規劃` L106,L219 稱 GENIE MAKER 為 OS 級／可複用基礎設施 | `gen1 AMBP-1` C02 L24 明定預設薄 compiler（A 意圖面＋COMPOSE），非 OS 級 ARTIFICIAL；`MAKER-ID` 門檻 | 本票只把 MAKER/Board Compiler 作薄編譯能力，不外推 OS 級資格或第二 runtime |
| 研究分數非實證 | 07/40 自標「設計分/已證明分開」 | 無 runtime 看板實測 | 本票宣稱上限 `RESEARCH_AND_BLUEPRINT_ONLY` |

## 5. 本地缺口（本票要解的）

1. 無「request→機械 trigger→研究→BoardDraft（卡片/依賴/驗收/真門）」的編譯程序。
2. 無真正可重播的 Board 事件模型/可做清單/原子 claim/lease reclaim（IOEL 只有 attempt journal）。
3. 真門沒有獨立卡型、無 policy pack、無 payload-bound Owner decision。
4. SPFR 只有通用投影，無看板唯讀狀態投影、無禁止線性百分比/手動完成規則。
5. 無先影子只記錄對帳、再啟用自動推進的預註冊判準與故障注入套件。
6. 無研究證據→需求→卡片→驗收的逐條 trace，亦無全量需求版號/落點/所有權矩陣。

## 6. 判讀

本地證據支持「缺口本體＝程序與控制協議，不是缺一個看板 UI」。同時，已存在的 PAVE/IOEL/AES/SPFR 零件足以承接；正確做法是薄薄補上 Board Kernel 契約與轉接，而不是另造 runtime、Task DB 或任務引擎。
