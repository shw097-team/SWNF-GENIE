## 1. 五件家族的角色與各自「不做」什麼

- **PAVE（制度面）**：擁有意圖卡、共同可行見證與型別化拒絕、政策判定面、lease、ERC 四態、分母凍結、缺陷字典序、放鬆階梯與晉升門；**不施工、不存記憶、不呈現**，掛在派工邊與記憶邊界兩個攔截點。
- **IOEL（身體面）**：擁有 L1 總管接待／L2 JIT 副房殼零權限／L3 工作房施工的三層骨架、層間契約、HANDOFF、殼輪替冷啟、排程與自維護執行；**不判完成、不定政策、不擁有各件引擎選型**。
- **CAME（記憶面）**：擁有五層（封存／釘選／圖冊／分流／邊界）、引擎選型、寫入閘、provenance／到期、RCA 三型、召回量測與 manifest；**不派工、不判完成**。記憶是索引、帳本是真相；只單向引用帳本，禁止雙寫。
- **SPFR（臉面）**：擁有名牌名冊、觀測台投影、事件→呈現表、轉向摘要與故障白話化；**不持憑證、不判定、不存真相**，刪除整層系統無損；一切輸出都是 Read-Only Projection。
- **LAFE（手面）**：擁有編制名冊、供應登記與執行路由、派工路由、checker／RCA 觸發、findings 四分法與退場量測；**不擁有記憶／政策／監控備份選型**；受帳本管轄，但不擁有帳本。

## 2. Kernel 四機制與 20 格狀態分佈

Kernel 四機制是跨五件的治理語意，不是第五套系統：

1. 委派衰減（`K-DELEGATION-DECAY`）
2. 效應對帳（`K-EFFECT-RECONCILIATION`）
3. 演化資格（`K-EVOLUTION-ELIGIBILITY`）
4. Permit 攔截（`K-PERMIT-INTERCEPTION`）

4 機制 × 5 契約的 20 格狀態分佈為：**DIRECT 9、PARTIAL 8、N/A 3**。

## 3. 現行政策引擎口徑與 CF-01

現行口徑是：**表格＋CEL 構成唯一執法面；OPA 延後觸發；Cedar 砍出 runtime**。

- CF-01 舊口徑：Cedar 主 + OPA shadow。
- CF-01 現行勝方口徑：表格＋CEL 唯一執法面；OPA 延後觸發；Cedar 砍出 runtime。
- CF-01 敗方詞清單：`["Cedar", "OPA"]`。

## 4. 現行記憶引擎口徑與 CF-02

現行口徑是：**CAME 五層＋FTS5 一期引擎；Hindsight 延後替換，非疊加**。

- CF-02 舊口徑：Hindsight-first。
- CF-02 現行勝方口徑：CAME 五層＋FTS5 一期引擎；Hindsight 延後替換非疊加。
- CF-02 敗方詞清單：`["Hindsight"]`。

## 5. 常駐部件、常駐編制與 CF-03／CF-10

- **常駐部件口徑**：常駐部件總量 **≤4**、一期 **3**；部件預算按件編列，超額在本件內砍舊換新，不准挪用他件額度。按件分配為 **PAVE 0／IOEL ≤2／CAME ≤1／SPFR 0／LAFE ≤1**。
- **常駐編制口徑**：**「一常駐＋按需 checker＋紙面備援＋DSH 槽」**；這是編制口徑，不是 15–25 並發。每任務由拓撲決策表編譯最小拓撲，預設單席＋原生 subagents。
- **CF-03 現行口徑**：常駐編制（≤4／一期 3）＋拓撲決策表；拓撲編譯器延後。敗方詞為 `["拓撲編譯", "拓撲編譯器"]`。
- **CF-10 現行口徑**：MAKER 為 OS 級，複用 SWNF GENIE 基礎設施、無第二權威根；Maker≠Checker 與准入紀律保留。舊的「MAKER＝薄契約層、非 OS」口徑之敗方詞為 `["MAKER＝薄契約層"]`。

## 6. LOOP 與審查輪次上限

**沒有 LOOP 上限，`review_attempt` 也不設總數上限。** 每 5 輪未結案，強制自我 RCA、修機制後續跑。舊「修補≤3輪停」「審查輪次上限」「輪次上限」「有界輪次」均非現行口徑。

## 7. 資源配額、百分比分配、elapsed 超限與誤處置 >5%

不再設 token／時間／工作單位額度與百分比分配，也沒有 elapsed 停工上限。**成本只記錄、只回報，不因成本或 elapsed 縮小範圍、切片或停工**；品質門與硬安全門仍保留。

**誤處置 >5% 不是配額，而是品質判準**：屬 TH-04／TH-15，超過即整批退回（TH-04 維持 ≤5%；樣本不足記 UNKNOWN，分母與 effective n 分開報）。

## 8. 凍結的三個對象與 B 錨點五件凍結／B v2

現行凍結的三個對象是：**源礦封存、提取升級基線、SUNF 本體**。其中源礦提取完封存唯讀，只作來源查證；提取升級基線是由源礦完整提取、處置、語意升級而成的凍結版本，是日常唯一引用面。

- 舊「B 錨點五件凍結」與「B 凍結座標」已作廢，敗方詞為 `["錨點五件凍結", "B 凍結座標"]`。
- B 的現行口徑：不原地升級、不回寫源礦、**不發 B v2**、不直接引用源礦作現行規格。Owner 已撤回「同步點發 B v2」；A 收待驗件，B 不原地升級。敗方詞為 `["同步點發 B v2", "B 原地升級"]`。

## 9. 「技術通過」「Owner 接受」「對外發布」的分欄與呈報時機

三者嚴格分欄：

- **技術通過**：gate 只產生 `technical_pass=true`、`ready_for_owner_acceptance=true`，不等於 Owner 已接受。
- **Owner 接受**：Owner 對交付作出明確 `ACCEPT`／`REJECT`；只有 Owner `ACCEPT` 後才可設 `private_deliverable_accepted=true`；缺 Owner 決定時停在 `AWAITING_OWNER_ACCEPTANCE`。
- **對外發布**：與前兩者分離，維持「**Owner 接受 ≠ 技術通過 ≠ 對外發布**」。不得由本地作者側文件自行產生 production acceptance；發布須於適用的 gates 與 tokens 都滿足後方可進行，且採 FAIL-CLOSED。本基線狀態為 `TECHNICAL_PASS_AWAITING_OWNER_ACCEPTANCE`，宣稱天花板為 `TEST_ENV_ONLY`；S3 不對外發布，也不把 v1.1 當 S3 已完成。

**何時可呈報 Owner 接受**：v1.1 本體須先由**獨立第二席 checker 複核過門**，才可呈報 Owner 接受；maker 不得自判過門。同一內部階段全量續跑，只在最終成品停等 Owner 接受一次；接受卡須揭露 UNKNOWN 清單。

## 10. 帳本三面主人、append-only、單一收據帳、殘餘帳與禁入殘餘

帳本只有一本：**物理宿主歸 AES；判定語意歸 PAVE；執行 journal 歸 IOEL**；CAME 記憶只單向引用帳本，禁雙寫。帳本為 append-only、digest 鏈，禁止第二權威根。

- **Append-only Ledger**：Ledger 只能 append；`RunStateProjection` 由 ledger 與 owner states 推導，不能變成另一個 acceptance/release truth。
- **單一收據帳**：帳本物理宿主歸 AES，採單一收據帳、append-only、digest，禁止第二權威根。
- **殘餘帳**：單一、受保護、會重開的 append-only 帳；以固定 schema 記錄殘餘項目與到期／重開狀態：`PROPOSED → ACCEPTED_UNTIL → REOPENED → CLOSED/REJECTED`。到期或觸發時先重開；殘餘不得承接 blocking／critical。
- **禁入殘餘**：任何 critical/P0/blocking、假完成、fail-open、身分代簽、帳本改寫、信任根、未驗回滾 S、必要功能未完成、未授權外送、憑證／私隱風險、無期限未知，都不得進入殘餘帳；只能是 open blocker，並自動修復或合法停。成本只記錄於 receipt，不作為停工配額。

## 11. 勢場梯度／吸引子語義的處理

勢場／梯度／吸引子**只作語意溯源，不作工程權重**；保留「**勢場非閘門、價值只選路不判定**」。因此不可壓成閘門、扣分或工程權重。壓成閘門／扣分者已登錄於 `semantic-conversions-v1.1.tsv`，其中 78 條 flagged、28 條 guardrail、2,555 條 preserved；哲學材料零工程權重。

## 12. 討論稿／源礦的規格引用與 `WO-CITATION-V1` 必要欄位

討論稿與源礦**不得直接作規格引用**：

- 討論稿無施工引用資格，只提取定案句與被推翻句作語意溯源。
- 源礦封存後只作來源查證；不得直引源礦作現行規格，源礦直引只走 `PROVENANCE_CHANNEL`＋`TRACE-ID`。
- 軌一不得直引源礦或討論稿作規格；軌二只准引用 `C11`＋digest，抽查未過門概念禁用為規格，敗者詞彙清單僅供負測。

`WO-CITATION-V1` 必要欄位為：

- `baseline_version=baseline-v1.1`
- `version_digest=v1:sha256:<64hex>`
- `concept_id=C11-xxxxxxxxxxxx`
- `locator=<source_item>:<line>`
- `claim_ceiling=TEST_ENV_ONLY`

行內格式為 `[<concept_id>|<locator>|baseline-v1.1|v1:sha256:<64hex>]`。工單正文使用正名；封存別名只可查表。

## 13. 大版本／小版本／修訂版各改什麼，及小版本附刪除清單的原因

版本治理採整包不可變、additive：

- **大版本**：改接口／門檻／帳本語意。
- **小版本**：改概念增刪翻轉，並附刪除清單。
- **修訂版**：只改錯字與定位；不得用文件修訂偷改語意。

小版本附刪除清單是為了保留 old→new 映射、避免舊 ID 斷鏈與概念隱性消失，讓刪除可審計、可回滾。

## 14. 20 格矩陣中的 3 個 N/A 格

三個 N/A 格（Kernel × 契約）為：

1. 委派衰減（`K-DELEGATION-DECAY`） × CAME
2. Permit 攔截（`K-PERMIT-INTERCEPTION`） × CAME
3. Permit 攔截（`K-PERMIT-INTERCEPTION`） × SPFR
