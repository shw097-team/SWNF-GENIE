## 1. 五件家族的角色與「不做」

SWNF GENIE 是單一 control plane 的五個面：PAVE 是制度面，擁有意圖卡、共同可行見證與型別化拒絕、政策判定面、lease、ERC 四態、分母凍結、缺陷字典序、NO_DEAL 放鬆階梯與晉升門；不施工、不存記憶、不呈現，掛在派工邊與記憶邊界兩個攔截點。IOEL 是身體面，擁有執行骨架、層間契約、HANDOFF、殼輪替冷啟、排程與自維護執行；不判完成、不定政策、不擁有引擎選型。CAME 是記憶面，擁有五層規矩、引擎選型、寫入閘、provenance／到期、RCA 三型、召回量測與 manifest；不派工、不判完成；記憶是索引、帳本是真相，只能單向引用、禁止雙寫。SPFR 是臉面，擁有名牌名冊、觀測台投影、事件→呈現表、轉向摘要與故障白話化；不持憑證、不判定、不存真相，且刪掉整層系統無損；一切輸出都是 Read-Only Projection。LAFE 是手面，擁有編制名冊、供應登記與執行路由、派工路由、checker／RCA 觸發、findings 四分法與退場量測；不擁有記憶／政策／監控備份選型。

## 2. Kernel 四機制與 20 格矩陣狀態分佈

Kernel 四機制不是第五套系統，而是跨五件的治理語意：委派衰減（K-DELEGATION-DECAY）、效應對帳（K-EFFECT-RECONCILIATION）、演化資格（K-EVOLUTION-ELIGIBILITY）、Permit 攔截（K-PERMIT-INTERCEPTION）。四機制×五契約共 20 格，狀態分佈維持 v1：DIRECT 9 格、PARTIAL 8 格、N/A 3 格（合計 20 格）。

## 3. 政策引擎現行口徑與 CF-01

現行口徑是「表格＋CEL 唯一執法面」：表格規則與 CEL 共同構成 PAVE 唯一的可判定政策與執法面；OPA 延後觸發，Cedar 砍出 runtime。CF-01 的勝方是「表格＋CEL 唯一執法面」（OPA 延後觸發、Cedar 砍出 runtime）；敗方詞為 `Cedar`、`OPA`。舊口徑「Cedar 主＋OPA shadow」已被取代。

## 4. 記憶引擎現行口徑與 CF-02

現行口徑是 CAME 五層規矩與引擎選型，一期引擎為 FTS5。CF-02 的勝方是「CAME 五層＋FTS5 一期引擎」，Hindsight 延後替換而非疊加；敗方詞為 `Hindsight`。舊口徑「Hindsight-first」已被取代。

## 5. 常駐部件／常駐編制、CF-03 與 CF-10

常駐部件總量 ≤4、第一期 3；按件預算不挪用，超額在本件內砍舊換新；分配為 PAVE 0／IOEL ≤2／CAME ≤1／SPFR 0／LAFE ≤1。常駐編制口徑是「一常駐＋按需 checker＋紙面備援＋DSH 槽」，任務時編譯最小拓撲（預設單席＋原生 subagents）；這是編制口徑，不是 15–25 並發。

CF-03 現行口徑：常駐編制（≤4／一期 3）＋拓撲決策表；拓撲編譯器延後，舊「拓撲編譯／常駐件無總量預算」被取代，敗方詞為「拓撲編譯」、「拓撲編譯器」。

CF-10 現行口徑：MAKER 是 OS 級，複用 SWNF GENIE 基礎設施，無第二權威根；Maker≠Checker 與准入紀律保留。舊「MAKER＝薄契約層、非 OS」被取代，敗方詞為「MAKER＝薄契約層」。

## 6. LOOP 與審查輪次上限

沒有 LOOP 上限；`review_attempt`／審查輪次也不設總數上限；舊「修補 ≤3 輪停」與「有界輪次／輪次上限」已作廢。每 5 輪未收斂或未結案，強制做自我 RCA、修機制後繼續跑，且輪次不升級。此口徑見 CF-04、CF-19 與 TH-14。

## 7. 配額、百分比分配、elapsed 超限與 >5% 誤處置

不設 token／時間／工作單位額度，也不做百分比分配（週池、額度池、量測額度 ≤30%、軌三 20% 等均被 supersede）；成本只記錄、只回報，不因成本或 elapsed 縮小範圍、切片或停工；舊 elapsed 上限與超限降級作廢。品質門與硬安全門仍保留。

誤處置 >5% 不是資源配額，而是品質判準／品質門：超過 5% 整批退回；TH-04 維持 ≤5%，樣本不足記 UNKNOWN，分母與 effective n 分開報；TH-15 並加強為 CORE 94＋勝者 31 全查、其餘分層抽、假陰性／檔案／敗者分開、5 類變異注入，>5% 整批退回。

## 8. 三個凍結對象、B 錨點五件與 B v2

現行凍結的三個對象是：源礦封存、提取升級基線、SUNF 本體。舊「B 錨點五件凍結／B 凍結座標」作廢；CF-05 的敗方詞為「錨點五件凍結」、「B 凍結座標」。

B v2 的現行口徑（CF-12）：Owner 已撤回「同步點發 B v2」；B 不原地升級，A 收待驗件；不發 B v2。敗方詞為「同步點發 B v2」、「B 原地升級」。另原則是不原地升級、不回寫源礦、不發 B v2，也不直接引用源礦作現行規格；提取升級基線才是日常唯一引用面。

## 9. 技術通過、Owner 接受與對外發布

三者嚴格分欄且不得混同：`Owner 接受 ≠ 技術通過 ≠ 對外發布`。Gate 只產生 `technical_pass=true` 與 `ready_for_owner_acceptance=true`；Owner 必須作出明確 ACCEPT／REJECT，Owner ACCEPT 後才可設 `private_deliverable_accepted=true`；缺 Owner 決定時停在 `AWAITING_OWNER_ACCEPTANCE`。發布面獨立於上述兩欄，不能因 technical pass 或 Owner accept 就視為對外發布；本地作者側文件不得自行製造 production acceptance（Human/Release Gate Last），Release Curator 只發布通過 gate 的 candidate。S3 不對外發布，也不把 v1.1 當 S3 已完成。

何時才可呈報 Owner 接受：v1.1 本體必須先由獨立第二席 checker 複核過門，才可呈報 Owner 接受；maker 不得自判過門。本票只在最終成品停等 Owner 接受一次，接受卡須揭露 UNKNOWN 清單。

## 10. 帳本三面主人與帳本語意

帳本三面主人：物理宿主歸 AES；判定語意歸 PAVE；執行 journal 歸 IOEL；記憶只單向引用、禁雙寫。帳本只有一本。

Append-only Ledger／單一收據帳：帳本為單一收據帳、append-only、digest 鏈，物理宿主歸 AES，禁止第二權威根；`RunStateProjection` 由 ledger 與 owner states 推導，不能變成另一個 acceptance/release truth。

殘餘帳：單一、受保護、會重開的 append-only 帳，以固定 schema 記錄殘餘項目與到期／重開狀態：`PROPOSED→ACCEPTED_UNTIL→REOPENED→CLOSED/REJECTED`；到期或觸發先重開；成本只記錄於 receipt，不作停工配額；殘餘不得承接 blocking／critical。

禁入殘餘：任何 critical／P0／blocking、假完成、fail-open、身分代簽、帳本改寫、信任根、未驗回滾 S、必要功能未完成、未授權外送、憑證／私隱風險、無期限未知，都不得放入殘餘帳；只能是 open blocker，並自動修復或合法停。

## 11. 勢場梯度／吸引子語義

勢場、梯度、吸引子只作語意溯源，不作工程權重；保留「德是勢場非閘門，價值只選路不判定」。不得壓成閘門、扣分或工程權重。壓成閘門／扣分的轉換已登錄為 `semantic-conversions-v1.1.tsv`（78 條 flagged、28 條 guardrail、2,555 條 preserved）；哲學材料零工程權重。

## 12. 討論稿／源礦引用與工單引用格式

討論稿與源礦都不得直接作規格引用。討論稿無施工引用資格，只提取定案句與被推翻句作語意溯源；源礦提取完封存唯讀，只作來源查證，不得直接引用源礦作現行規格。源礦直引只准走 `PROVENANCE_CHANNEL`＋`TRACE-ID`。現行規格須引用 `baseline-v1.1`、digest、`C11` concept_id 與 locator；工單正文使用正名，封存別名只可查表。

`WO-CITATION-V1` 必要欄位為：
- `baseline_version=baseline-v1.1`
- `version_digest=v1:sha256:<64hex>`
- `concept_id=C11-xxxxxxxxxxxx`
- `locator=<source_item>:<line>`
- `claim_ceiling=TEST_ENV_ONLY`

行內格式為 `[<concept_id>|<locator>|baseline-v1.1|v1:sha256:<64hex>]`。

## 13. 版本治理：大版本、小版本、修訂版與刪除清單

版本治理為整包不可變、additive：大版本改接口／門檻／帳本語意；小版本改概念增刪翻轉，並附刪除清單；修訂版只改錯字與定位。任何會改動接口、門檻、帳本語意的變更都升大版本；概念增刪翻轉走小版本並附刪除清單；不允許以文件修訂偷改語意。

小版本附刪除清單的理由：保留 old→new 映射、避免舊 ID 斷鏈與概念隱性消失，讓刪除可審計、可回滾。

## 14. 20 格矩陣中的 3 個 N/A

三個 N/A 格為：
- `K-DELEGATION-DECAY` × CAME（委派衰減 × CAME）
- `K-PERMIT-INTERCEPTION` × CAME（Permit 攔截 × CAME）
- `K-PERMIT-INTERCEPTION` × SPFR（Permit 攔截 × SPFR）
