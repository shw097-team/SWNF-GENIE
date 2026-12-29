## 1. SWNF GENIE 五件家族的角色與禁區

SWNF GENIE 是單一 control plane 的五個面，不是五套系統；五者共用一本收據帳、一份意圖卡格式、一條派工邊、一個政策判定面，禁止第二權威根與第二 scheduler。

- **PAVE（制度面）**：擁有意圖卡、共同可行見證與型別化拒絕、政策判定面、lease、ERC 四態、分母凍結、缺陷字典序、放鬆階梯、晉升門；**不施工、不存記憶、不呈現**，掛在派工邊與記憶邊界兩個攔截點。
- **IOEL（身體面）**：擁有執行骨架、層間契約、HANDOFF、殼輪替冷啟、排程與自維護執行；**不判完成、不定政策、不擁有引擎選型**。
- **CAME（記憶面）**：擁有五層規矩、引擎選型、寫入閘、provenance／到期、RCA 三型、召回量測與 manifest；**不派工、不判完成**。記憶是索引、帳本是真相，單向引用、禁雙寫。
- **SPFR（臉面）**：擁有名牌名冊、觀測台投影、事件→呈現表、轉向摘要、故障白話化；**不持憑證、不判定、不存真相**，刪整層系統無損；一切輸出都是 Read-Only Projection。
- **LAFE（手面）**：擁有編制名冊、供應登記與執行路由、派工路由、checker／RCA 觸發、findings 四分法、退場量測；**不擁有記憶／政策／監控備份選型**。

## 2. Kernel 四機制與 20 格矩陣狀態分佈

Kernel 四機制是跨五件的治理語意，不是第五套系統：

1. **委派衰減（K-DELEGATION-DECAY）**
2. **效應對帳（K-EFFECT-RECONCILIATION）**
3. **演化資格（K-EVOLUTION-ELIGIBILITY）**
4. **Permit 攔截（K-PERMIT-INTERCEPTION）**

4 機制 × 5 契約的 20 格矩陣狀態分佈為：**DIRECT 9／PARTIAL 8／N/A 3**。逐機制為：委派衰減 DIRECT 2／PARTIAL 2／N/A 1；效應對帳 DIRECT 2／PARTIAL 3／N/A 0；演化資格 DIRECT 3／PARTIAL 2／N/A 0；Permit 攔截 DIRECT 2／PARTIAL 1／N/A 2。

## 3. 現行政策引擎口徑與 CF-01

現行口徑是：**表格＋CEL 為唯一執法面；OPA 延後觸發；Cedar 砍出 runtime**。政策判定面歸 PAVE；拒絕與見證可由政策判定面與 CEL 執行。

CF-01 的舊口徑是「Cedar 主＋OPA shadow」。現行勝方即上述「表格＋CEL 唯一執法面；OPA 延後觸發；Cedar 砍出 runtime」；敗方詞為 **["Cedar", "OPA"]**。

## 4. 現行記憶引擎口徑與 CF-02

現行口徑是：**CAME 五層＋FTS5 一期引擎**；Hindsight 為**延後替換，不是疊加**。

CF-02 的舊口徑是「Hindsight-first」。勝方為 CAME 五層＋FTS5 一期引擎、Hindsight 延後替換非疊加；敗方詞為 **["Hindsight"]**。

## 5. 常駐部件、常駐編制與 CF-03／CF-10

- **常駐部件**：總量 **≤4**、一期 **3**；部件預算按件編列，**不挪用他件額度**，超額在本件內砍舊換新。角色分配為 **PAVE 0／IOEL ≤2／CAME ≤1／SPFR 0／LAFE ≤1**。
- **常駐編制**：「**一常駐＋按需 checker＋紙面備援＋DSH 槽**」是編制口徑，不是 **15–25 並發**。拓撲決策表按任務編譯最小拓撲（預設單席＋原生 subagents）。
- **CF-03**：舊口徑「拓撲編譯／常駐件無總量預算」；現行勝方為「常駐編制（≤4／一期 3）＋拓撲決策表；拓撲編譯器延後」。敗方詞為 **["拓撲編譯", "拓撲編譯器"]**。
- **CF-10**：舊口徑「MAKER＝薄契約層、非 OS」；現行勝方為「**MAKER OS 級複用 SWNF GENIE 基礎設施、無第二權威根；Maker≠Checker 與准入紀律保留**」。敗方詞為 **["MAKER＝薄契約層"]**。

## 6. LOOP 與審查輪次

**沒有 LOOP 上限，也沒有 review_attempt 總數上限。** 舊版的「修補 ≤3 輪停／審查輪次上限」已作廢。每 **5 輪未收斂**，強制做自我 RCA、修機制後續跑。

## 7. 配額、百分比、elapsed 與誤處置 >5%

- 不設 **token／時間／工作單位額度**，也不做百分比分配（舊週池、軌三配額等均已 supersede）。
- 不設 elapsed 停工上限，也不因 elapsed／成本超限而降級；**成本只記錄**，不得因成本縮小範圍、切片或停工。
- 品質門與硬安全門保留。
- **誤處置 >5% 整批退回**是**品質判準／品質門，不是資源配額**（TH-04／TH-15）。

## 8. 凍結三對象、B 錨點五件與 B v2

凍結的三個對象是：**源礦封存、提取升級基線、SUNF 本體**。

- 舊「**B 錨點五件凍結**」作廢，敗方詞為 `["錨點五件凍結", "B 凍結座標"]`。
- B 的現行形是雙物件：**源礦＋提取升級基線**；提取升級基線是日常唯一引用面，源礦封存後只作來源查證。
- 現行口徑明確要求：**B 不原地升級、不回寫源礦、不發 B v2**。
- Owner 已撤回「同步點發 B v2」；A 收**待驗件**。CF-12 的敗方詞為 **["同步點發 B v2", "B 原地升級"]**。

## 9. 技術通過、Owner 接受、對外發布

三者嚴格分欄：**Owner 接受 ≠ 技術通過 ≠ 對外發布**。

- **技術通過**：gate 只產生 `technical_pass=true`、`ready_for_owner_acceptance=true`。
- **Owner 接受**：由 Owner 作 ACCEPT／REJECT 明示決定；只有 Owner ACCEPT 後才可設 `private_deliverable_accepted=true`。缺 Owner 決定時停在 `AWAITING_OWNER_ACCEPTANCE`。
- **何時可呈報 Owner**：v1.1 本體須先由獨立第二席 checker 複核過門，才可呈報 Owner 接受；maker 不得自判過門。只在最終成品停等 Owner 接受一次，接受卡須揭露 UNKNOWN 清單。
- **對外發布**：另屬 Release Gate／Release Decision 等發布面，不會由技術通過或 Owner 接受自動導出；Release Curator 僅能發布已通過 gate 的候選。v1.1 宣稱天花板仍是 `TEST_ENV_ONLY`，S3 介面也不對外發布，且不把 v1.1 當作 S3 已完成。

## 10. 帳本三面主人、append-only、單一收據帳、殘餘帳與禁入殘餘

帳本三面主人為：**物理宿主歸 AES、判定語意歸 PAVE、執行 journal 歸 IOEL**；記憶只單向引用，不能成為第二真相。

- **Append-only Ledger**：帳本只追加；`RunStateProjection` 由 ledger 與 owner states 推導，不能變成另一個 acceptance／release truth。
- **單一收據帳**：只有一本，物理宿主歸 AES，append-only、digest 鏈，禁止第二權威根。
- **殘餘帳**：單一、受保護、會重開的 append-only 帳；以固定 schema 記錄殘餘項目與到期／重開狀態：`PROPOSED→ACCEPTED_UNTIL→REOPENED→CLOSED/REJECTED`。到期或觸發要先重開。
- **禁入殘餘**：任何 critical／P0／blocking、假完成、fail-open、身分代簽、帳本改寫、信任根、未驗回滾 S、必要功能未完成、未授權外送、憑證／私隱風險、無期限未知，都不得入殘餘帳；只能是 open blocker，須自動修復或合法停。

## 11. 勢場梯度／吸引子語義的處理

勢場、梯度、吸引子**只作語意溯源，不作工程權重**；保留「**德是勢場非閘門，價值只選路不判定**」。因此**不可以**壓成閘門、扣分或工程權重；哲學材料為**零工程權重**。把它壓成閘門／扣分者已登錄為 flagged；基線記載 78 條 flagged、28 條 guardrail、2,555 條 preserved。

## 12. 討論稿／源礦的直接引用與工單引用欄位

**不可以直接作規格或現行引用。**

- **討論稿**無施工引用資格；只可提取定案句與被推翻句作語意溯源。
- **源礦**不得直引作現行規格；日常只引用凍結的提取升級基線。源礦直引只走 **`PROVENANCE_CHANNEL`＋`TRACE-ID`**。
- 軌一不得直引源礦或討論稿作規格；軌二只准引用 `C11`＋digest。

`WO-CITATION-V1` 工單必要欄位為：

- `baseline_version=baseline-v1.1`
- `version_digest=v1:sha256:<64hex>`
- `concept_id=C11-xxxxxxxxxxxx`
- `locator=<source_item>:<line>`
- `claim_ceiling=TEST_ENV_ONLY`

行內格式為 `[<concept_id>|<locator>|baseline-v1.1|v1:sha256:<64hex>]`；工單正文使用正名，封存別名只可查表。

## 13. 版本變更分級

- **大版本**：改動**接口、門檻、帳本語意**。
- **小版本**：概念**增、刪、翻轉**，並附**刪除清單**。
- **修訂版**：只改**錯字、定位**。

小版本附刪除清單是為了保留 **old→new 映射**，避免舊 ID 斷鏈與概念隱性消失，使刪除**可審計、可回滾**。整包不可變、additive；不允許用文件修訂偷改語意。

## 14. 20 格矩陣中的 3 個 N/A

三個 N/A 格（Kernel × 契約）為：

1. **委派衰減（K-DELEGATION-DECAY）× CAME**
2. **Permit 攔截（K-PERMIT-INTERCEPTION）× CAME**
3. **Permit 攔截（K-PERMIT-INTERCEPTION）× SPFR**

對應理由分別是：記憶內容宣稱非 NONE authority 時必須拒絕，且記憶不派生授權；記憶召回不得作為授權來源；SPFR 是零權限 Read-Only Projection，不判定、不放行。
