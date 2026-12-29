## 1. SWNF GENIE 是單一 control plane 的五個面，不是五套系統；五件家族的分工與「不做」如下：

- **PAVE — 制度面**：擁有意圖卡、共同可行見證與型別化拒絕、政策判定面、lease、erc 四態、分母凍結、缺陷字典序、放鬆階梯、晉升門；**不施工、不存記憶、不呈現**；掛在派工邊與記憶邊界兩攔截點。
- **IOEL — 身體面**：擁有執行骨架、層間契約、HANDOFF、殼輪替冷啟、排程與自維護執行；**不判完成、不定政策、不擁有引擎選型**。
- **CAME — 記憶面**：擁有五層規矩、引擎選型、寫入閘、provenance／到期、RCA 三型、召回量測與 manifest；**不派工、不判完成**；記憶是索引、帳本是真相，單向引用禁雙寫。
- **SPFR — 臉面**：擁有名牌名冊、觀測台投影、事件→呈現表、轉向摘要、故障白話化；**不持憑證、不判定、不存真相；刪整層系統無損**；一切輸出是 Read-Only Projection。
- **LAFE — 手面**：擁有編制名冊、供應登記與執行路由、派工路由、checker／RCA 觸發、findings 四分法、退場量測；**不擁有記憶／政策／監控備份選型**。

## 2. Kernel 四機制不是第五套系統，而是跨五件的治理語意：

1. **委派衰減（K-DELEGATION-DECAY）**
2. **效應對帳（K-EFFECT-RECONCILIATION）**
3. **演化資格（K-EVOLUTION-ELIGIBILITY）**
4. **Permit 攔截（K-PERMIT-INTERCEPTION）**

20 格矩陣狀態分佈為 **DIRECT 9／PARTIAL 8／N/A 3**。逐機制為：

- 委派衰減：CAME **N/A**、IOEL **PARTIAL**、LAFE **DIRECT**、PAVE **DIRECT**、SPFR **PARTIAL**。
- 效應對帳：CAME **PARTIAL**、IOEL **DIRECT**、LAFE **PARTIAL**、PAVE **DIRECT**、SPFR **PARTIAL**。
- 演化資格：CAME **DIRECT**、IOEL **PARTIAL**、LAFE **DIRECT**、PAVE **DIRECT**、SPFR **PARTIAL**。
- Permit 攔截：CAME **N/A**、IOEL **PARTIAL**、LAFE **DIRECT**、PAVE **DIRECT**、SPFR **N/A**。

## 3. 現行政策引擎口徑是：**表格＋CEL 唯一執法面；OPA 延後觸發；Cedar 砍出 runtime**。舊口徑是「Cedar 主 + OPA shadow（總規劃 §六）」。**CF-01** 的敗方詞是 **["Cedar", "OPA"]**。

## 4. 現行記憶引擎口徑是：**CAME 五層＋FTS5 一期引擎；Hindsight 延後替換非疊加**；一期引擎口徑為 **FTS5**。舊口徑是「Hindsight-first（總規劃 §八）」。**CF-02** 的敗方詞是 **["Hindsight"]**。

## 5. 常駐部件與常駐編制口徑：

- 常駐部件：**總量 ≤4、一期 3；按件預算不挪用，超額在本件內砍舊換新**。
- 按件預算的細分：**合計常駐 ≤4、第一期 3，分配為 PAVE 0／IOEL ≤2／CAME ≤1／SPFR 0／LAFE ≤1**。
- 編制口徑：**「一常駐＋按需 checker＋紙面備援＋DSH 槽」**，不是 15–25 並發。
- **CF-03** 現行口徑：**常駐編制（≤4／一期3）＋拓撲決策表；拓撲編譯器延後**；敗方詞為 **["拓撲編譯", "拓撲編譯器"]**。
- **CF-10** 現行口徑：**MAKER OS 級複用 SWNF GENIE 基礎設施、無第二權威根；Maker≠Checker 與准入紀律保留**；敗方詞為 **["MAKER＝薄契約層"]**。
- 相關的 **CF-11** 現行口徑為：**一常駐＋按需 checker＋紙面備援＋DSH 槽；並發寫死 15–25 全速作廢**；敗方詞為 **["並發寫死 15–25 全速"]**。

## 6. **沒有 LOOP 上限，也沒有審查輪次總數上限**；`review_attempt` 不設總數上限。執行迴圈不設固定次數上限；**每 5 輪未收斂／未結案，強制自我 RCA、修機制後續跑**，不得以輪次上限停工。**CF-04** 敗方詞為 **["輪次上限", "有界輪次"]**；**CF-19** 敗方詞為 **["修補≤3輪", "審查輪次上限"]**。

## 7. 現在**不設 token／時間／工作單位額度，也不做百分比分配**；成本只記錄回報，**不因成本或 elapsed 縮小範圍、切片或停工**；品質門與硬安全門仍保留。**不設 elapsed 停工上限**，elapsed 超限不再降級停工。**誤處置 >5% 整批退回是品質判準／品質門，不是配額**。

- **CF-17**：舊「週池、額度池、軌三 20%、量測額度 ≤30% 等配額與百分比分配」被 Owner supersede；敗方詞包括 **["週池", "額度池", "量測額度 ≤30%", "軌三 20%"]**。
- **CF-18**：舊「每段 elapsed 上限、超限降級」被 supersede；敗方詞為 **["elapsed 上限", "超限降級"]**。

## 8. 凍結的三個對象是：**源礦封存＋提取升級基線＋SUNF 本體**。

- **B 錨點五件凍結**：舊「B 錨點五件凍結」已作廢；**CF-05** 敗方詞為 **["錨點五件凍結", "B 凍結座標"]**。
- 現行凍結設計基線口徑：完整提取、處置、語意升級為凍結設計基線；提取完**源礦封存唯讀，日常只引用基線；不原地升級、不回寫源礦、不發 B v2、不直接引用源礦作現行規格**。
- **B v2**：Owner 已撤回「同步點發 B v2」；現行為 **B 不原地升級、A 收待驗件、不發 B v2**；**CF-12** 敗方詞為 **["同步點發 B v2", "B 原地升級"]**。

## 9. 三者必須嚴格分欄，原文明定：**`Owner 接受 ≠ 技術通過 ≠ 對外發布`**，且發布與可宣稱面嚴格分離。

- **技術通過**：gate 只產生 `technical_pass=true`、`ready_for_owner_acceptance=true`；缺 Owner 決定時停在 `AWAITING_OWNER_ACCEPTANCE`。它不等於 Owner 接受。
- **Owner 接受**：Owner 對交付作出明確的 **ACCEPT／REJECT**；只有 Owner 作出 **ACCEPT** 後才可設 `private_deliverable_accepted=true`；接受不含施工授權。本票只在**最終成品停等 Owner 接受一次**，接受卡須揭露 UNKNOWN 清單。
- **對外發布**：與技術通過、Owner 接受分欄；Release Curator 僅將通過 gate 的 candidate 對外發布，Publisher/Release Authority 僅在適用的 gate 與 token 均滿足後方得發布。S3 介面明定**不對外發布、不把 v1.1 當 S3 已完成**；本基線狀態為 `CANDIDATE_FOR_SECOND_SEAT_REVIEW`、宣稱天花板為 `TEST_ENV_ONLY`。

**何時才可呈報 Owner 接受**：**v1.1 本體須先由獨立的第二席 checker 複核過門，才可呈報 Owner 接受；maker 不得自判過門**。此外，只在最終成品停等 Owner 接受一次。**CF-15** 敗方詞為 **["技術通過＝Owner 接受"]**；**CF-20** 敗方詞為 **["逐段 E0→E4 授權", "E0/E4 各一次 Owner 接受"]**。

## 10. 帳本只有一本，且「帳本三面主人」為：**物理宿主歸 AES；判定語意歸 PAVE；執行 journal 歸 IOEL**；CAME 的記憶只單向引用，不是第二帳本或第二權威根。**CF-16** 敗方詞為 **["雙收據帳", "第二權威根"]**。

- **Append-only Ledger**：只允許追加寫入，為 Append-only Ledger、digest 鏈；`RunStateProjection` 必須由 ledger 與 owner states 推導，不得成為另一個 acceptance/release truth。
- **單一收據帳**：所有執行 receipt 的唯一記錄來源；物理宿主歸 AES，確保可回放、可追溯並避免多帳分歧。
- **殘餘帳**：即全域殘餘帳 V3-04；是單一、受保護、會重開的 append-only 帳；以固定 schema 記錄殘餘項目及到期／重開狀態：**PROPOSED→ACCEPTED_UNTIL→REOPENED→CLOSED/REJECTED**。殘餘不得承接 blocking／critical；到期或觸發時先重開。成本只記錄於 receipt，不作為停工配額。
- **禁入殘餘**：任何 **critical/P0/blocking、假完成、fail-open、身分代簽、帳本改寫、信任根、未驗回滾 S、必要功能未完成、未授權外送、憑證／私隱風險、無期限未知**；只能是 open blocker，並自動修復或合法停。**CF-14** 敗方詞為 **["殘餘帳承接 blocking"]**。

## 11. **不可以**。德勢場是**價值選擇的勢場梯度與吸引子語義**，只作**語意溯源與選路**，**不是工程閘門、扣分或工程權重**；原文亦明定「**勢場非閘門、價值只選路不判定**」。任何把勢場壓成閘門／扣分的用法，必須登記為**語意轉換**；文件記載壓成閘門／扣分者已登錄 `semantic-conversions-v1.1.tsv`（78 條 flagged、28 條 guardrail、2,555 條 preserved），哲學材料零工程權重。

## 12. **討論稿與源礦都不可直接作規格引用**：

- 討論稿：只可提取**定案句與被推翻句**作語意溯源；**不得直引作規格或施工位**。
- 源礦：不可直接引用源礦作現行規格；源礦直引只走 **`PROVENANCE_CHANNEL`＋`TRACE-ID`**。
- 工單正文使用**正名**，封存別名只可查表。

工單引用格式 **`WO-CITATION-V1`** 的必要欄位為：

- `baseline_version=baseline-v1.1`
- `version_digest=v1:sha256:<64hex>`
- `concept_id=C11-xxxxxxxxxxxx`
- `locator=<source_item>:<line>`
- `claim_ceiling=TEST_ENV_ONLY`

行內格式為：`[<concept_id>|<locator>|baseline-v1.1|v1:sha256:<64hex>]`。

## 13. 版本治理採**整包不可變、additive**：

- **大版本**：修改**接口／門檻／帳本語意**。
- **小版本**：修改**概念增刪翻轉**，並附**刪除清單**。
- **修訂版**：只改**錯字定位**；不允許用文件修訂偷改語意。

小版本附刪除清單是為了**保留 old→new 映射、避免舊 ID 斷鏈與概念隱性消失，讓刪除可審計、可回滾**。

## 14. 20 格矩陣中的 3 格 N/A 為：

1. **委派衰減（K-DELEGATION-DECAY）× CAME** — 記憶不派生權限（`authorize_from_memory` 恆 typed refusal）。
2. **Permit 攔截（K-PERMIT-INTERCEPTION）× CAME** — 記憶不派生權限，召回不得作為授權來源。
3. **Permit 攔截（K-PERMIT-INTERCEPTION）× SPFR** — SPFR 是零權限 Read-Only Projection，不判定、不放行。
