## 1. 五件家族的角色與「不做」事項

- **PAVE — 制度面**：擁有 intent card、共同可行見證與型別化拒絕、政策判定面、lease、erc 四態、分母凍結、缺陷字典序、放鬆階梯與晉升門；掛在派工邊與記憶邊界兩個攔截點。**不做**：不施工、不存記憶、不呈現。
- **IOEL — 身體面**：擁有執行骨架、層間契約、HANDOFF、殼輪替冷啟、排程與自維護執行。**不做**：不判完成、不定政策、不擁有引擎選型。
- **CAME — 記憶面**：擁有五層規矩（封存／釘選／圖冊／分流／邊界）、引擎選型、寫入閘、provenance／到期、RCA 三型、召回量測與 manifest；記憶是索引、帳本是真相，單向引用、禁止雙寫。**不做**：不派工、不判完成。
- **SPFR — 臉面**：擁有名牌名冊、觀測台投影、事件→呈現表、轉向摘要、故障白話化；一切輸出皆為 Read-Only Projection。**不做**：不持憑證、不判定、不存真相；整個圖層刪除也無損。
- **LAFE — 手面**：擁有編制名冊、供應登記與執行路由、派工路由、checker／RCA 觸發、findings 四分法與退場量測。**不做**：不擁有記憶／政策／監控備份選型。

## 2. Kernel 四機制與 20 格狀態分佈

Kernel 四機制不是第五套系統，而是跨五件家族的治理語意：

1. 委派衰減（`K-DELEGATION-DECAY`）
2. 效應對帳（`K-EFFECT-RECONCILIATION`）
3. 演化資格（`K-EVOLUTION-ELIGIBILITY`）
4. Permit 攔截（`K-PERMIT-INTERCEPTION`）

四機制 × 五契約共 20 格，狀態分佈維持 v1：**DIRECT 9／PARTIAL 8／N/A 3**。

## 3. 現行政策引擎口徑與 CF-01

現行口徑：**表格＋CEL 是唯一執法面；OPA 延後觸發；Cedar 砍出 runtime**。

CF-01 的勝方即上述口徑；敗方詞為 `Cedar`、`OPA`。舊口徑「Cedar 主 + OPA shadow」已被取代。

## 4. 現行記憶引擎口徑與 CF-02

現行口徑：**CAME 五層＋FTS5 一期引擎；Hindsight 延後替換、非疊加**。CAME 五層為封存／釘選／圖冊／分流／邊界，一期引擎口徑為 FTS5。

CF-02 的勝方為上述口徑；敗方詞為 `Hindsight`。舊口徑「Hindsight-first」已被取代。

## 5. 常駐部件、常駐編制與 CF-03／CF-10

- **常駐部件**：總量 **≤4、第一期 3**；按件預算、不挪用他件額度，超額在本件內砍舊換新。部件分配為 **PAVE 0／IOEL ≤2／CAME ≤1／SPFR 0／LAFE ≤1**。
- **常駐編制**：**「一常駐＋按需 checker＋紙面備援＋DSH 槽」**是編制口徑，不是 15–25 並發；每任務另由拓撲決策表編譯最小拓撲（預設單席＋原生 subagents）。
- **CF-03 現行口徑**：常駐編制（≤4／一期 3）＋拓撲決策表；拓撲編譯器延後。敗方詞為 `拓撲編譯`、`拓撲編譯器`。
- **CF-10 現行口徑**：MAKER OS 級複用 SWNF GENIE 基礎設施、無第二權威根；Maker≠Checker 與准入紀律保留。敗方詞為 `MAKER＝薄契約層`。

## 6. LOOP 與審查輪次

**沒有上限**：無 LOOP 上限，`review_attempt` 也不設總數上限；舊版「修補 ≤3 輪停／審查輪次上限／有界輪次」均已作廢，且輪次不升級。

**每 5 輪未收斂（CF-04 亦作未結案）時，強制自我 RCA，修理機制後繼續跑。**

## 7. 資源配額、百分比、elapsed 與誤處置 >5%

- 不設 token／時間／工作單位額度，也不設百分比分配；**成本只記錄**，不因成本或 elapsed 縮小範圍、切片或停工。放鬆階梯的預算增加也改為記錄口徑。
- elapsed 超限不再降級或停工；CF-17 的週池／百分比配額（如週池 55/20/15/10、軌三 20%、量測 ≤30%）與 CF-18 的 elapsed 上限／超限降級均被 Owner supersede。品質門與硬安全門仍保留。
- **誤處置 >5% 是品質判準，不是配額**：屬品質門（TH-04／TH-15）。TH-04 維持 ≤5%，樣本不足記 UNKNOWN，分母與 effective n 分開報；TH-15 規定 **>5% 整批退回**。成本只記錄於 receipt，不作為停工配額。

## 8. 三個凍結對象、B 錨點五件與 B v2

三個凍結對象是：**源礦封存、提取升級基線、SUNF 本體**。源礦提取完封存唯讀，只作來源查證；提取升級基線是完整提取、處置、語意升級而成的凍結版本，是日常唯一引用面。

**B 錨點五件凍結已作廢**（敗方詞：`錨點五件凍結`、`B 凍結座標`）。

**B v2 不發**：Owner 更正撤回「同步點發 B v2」；B 不原地升級、不回寫源礦，A 收待驗件而非只收已升格件；亦不發 B v2。

## 9. 技術通過、Owner 接受、對外發布的分欄與呈報時機

三者嚴格分欄：**Owner 接受 ≠ 技術通過 ≠ 對外發布**。

- **技術通過**：gate 只產生 `technical_pass=true`、`ready_for_owner_acceptance=true`，不代表 Owner 已接受，也不代表可對外發布。
- **Owner 接受**：Owner 對交付作出明確的 ACCEPT／REJECT；Owner ACCEPT 後才可設 `private_deliverable_accepted=true`，缺 Owner 決定則停 `AWAITING_OWNER_ACCEPTANCE`。AI 提案／reviewer 推論不可替代 OWNER_EXPLICIT；OWNER_EXPLICIT 需 PA trusted-pin 驗證與完整外部證據。
- **對外發布**：發布與可宣稱面嚴格分離，另有 Release Gate／發布權責與閘門；不得由 local author-side document 自行鑄造 production acceptance，且 S3 不對外發布、不得把 v1.1 當 S3 已完成。

**呈報 Owner 接受的時機**：v1.1 本體須先由獨立第二席 checker 複核過門，maker 不得自判過門；且同一內部階段全量續跑，只在**最終成品停等 Owner 接受一次**，接受卡必須揭露 UNKNOWN 清單。

## 10. 帳本三面主人與帳本語意

帳本只有一本、append-only、digest 鏈。三面主人是：**物理宿主歸 AES；判定語意歸 PAVE；執行 journal 歸 IOEL**。記憶只單向引用帳本，禁止雙寫與第二權威根。

- **Append-only Ledger**：帳本 append-only；`RunStateProjection` 由 ledger 與 owner states 推導，不能變成另一個 acceptance／release truth。
- **單一收據帳**：帳本物理宿主歸 AES，採單一收據帳、append-only、digest，禁止第二權威根。
- **殘餘帳**：全域殘餘帳 V3-04，是單一、受保護、會重開的 append-only 帳；以固定 schema 記錄殘餘項目與到期／重開狀態：`PROPOSED→ACCEPTED_UNTIL→REOPENED→CLOSED/REJECTED`。殘餘不得承接 blocking／critical，到期或觸發要先重開。
- **禁入殘餘**：任何 critical／P0／blocking、假完成、fail-open、身分代簽、帳本改寫、信任根、未驗回滾 S、必要功能未完成、未授權外送、憑證／私隱風險、無期限未知，皆不得入殘餘帳；只能是 open blocker，並自動修復或合法停。

成本只記錄於 receipt，不作為停工配額。

## 11. 勢場梯度／吸引子語義的處理

勢場／梯度／吸引子**只作語意溯源，不作工程權重**；保留「勢場非閘門、價值只選路不判定」。因此**不可以**壓成閘門、扣分或工程權重。已把內容壓成閘門／扣分者登錄於 `semantic-conversions-v1.1.tsv`（78 條 flagged、28 條 guardrail、2,555 條 preserved）；哲學材料為零工程權重。

## 12. 討論稿／源礦的引用資格與工單引用格式

討論稿與源礦都**不可直接作規格引用**：

- 討論稿無施工引用資格，只提取定案句與被推翻句作語意溯源；軌一亦不得直引源礦或討論稿作規格。
- 源礦提取完封存唯讀，只作來源查證；不得直接引用源礦作現行規格。源礦直引只走 `PROVENANCE_CHANNEL`＋`TRACE-ID`。

`WO-CITATION-V1` 必要欄位為：

- `baseline_version=baseline-v1.1`
- `version_digest=v1:sha256:<64hex>`
- `concept_id=C11-xxxxxxxxxxxx`
- `locator=<source_item>:<line>`
- `claim_ceiling=TEST_ENV_ONLY`

行內格式為 `[<concept_id>|<locator>|baseline-v1.1|v1:sha256:<64hex>]`。工單正文使用正名；封存別名只可查表；源礦直引只走 `PROVENANCE_CHANNEL`＋`TRACE-ID`。

## 13. 大版本、小版本、修訂版與小版本刪除清單

整包不可變且 additive；不允許用文件修訂偷改語意。

- **大版本**：改接口、門檻或帳本語意。
- **小版本**：改概念增、刪、翻轉，並附刪除清單。
- **修訂版**：只改錯字與定位。

小版本要附刪除清單，是為了保留 old→new 映射、避免舊 ID 斷鏈與概念隱性消失，並使刪除可審計、可回滾。

## 14. 20 格矩陣中的 3 個 N/A

三個 N/A（Kernel×契約）為：

1. **委派衰減（K-DELEGATION-DECAY）× CAME**
2. **Permit 攔截（K-PERMIT-INTERCEPTION）× CAME**
3. **Permit 攔截（K-PERMIT-INTERCEPTION）× SPFR**
