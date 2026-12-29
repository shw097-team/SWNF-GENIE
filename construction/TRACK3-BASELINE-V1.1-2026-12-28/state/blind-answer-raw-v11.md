## 1. SWNF GENIE 是單一 control plane 的五個面，不是五套系統；五者共用一本收據帳、一份意圖卡格式、一條派工邊與一個政策判定面，禁止第二權威根與第二 scheduler。

- **PAVE（Paved-path Authorization with Verifiable Evidence，制度面）**：擁有意圖卡、共同可行見證與型別化拒絕、政策判定面、lease、完成四態語意（ERC／分母凍結／缺陷字典序）、NO_DEAL 放鬆階梯、晉升門；**不施工、不存記憶、不呈現**；掛在派工邊與記憶邊界兩個攔截點。
- **IOEL（Interaction–Orchestration–Execution, Ledger-governed，身體面）**：擁有執行骨架、三層骨架（L1 總管接待／L2 JIT 副房殼零權限／L3 工作房施工）、層間契約、HANDOFF、殼輪替冷啟、排程與自維護執行；**不判完成、不定政策、不擁有各件引擎選型**。
- **CAME（Context-Atlas-Memory-Engine，GBRAIN 資料腦技術實現，記憶面）**：擁有五層規矩（封存／釘選／圖冊／分流／邊界）、引擎選型、寫入閘、provenance／到期、RCA 三型、召回量測與 manifest；**不派工、不判完成**；記憶是索引、帳本是真相，單向引用禁雙寫。
- **SPFR（Single-Persona Facade Roster，臉面）**：擁有名牌名冊、觀測台投影、事件→呈現表、轉向摘要、故障白話化；**不持憑證、不判定、不存真相**；刪整層系統無損；一切輸出是 Read-Only Projection。
- **LAFE（Ledger-governed Agent Fleet Execution，手面）**：擁有編制名冊、供應登記與執行路由、派工路由、checker／RCA 觸發、findings 四分法、退場量測；**不擁有記憶／政策／監控備份選型**；受帳本管轄、非擁有帳本。

## 2. Kernel 四機制不是第五套系統，而是跨五件的治理語意，分別是：

- **委派衰減（K-DELEGATION-DECAY）**
- **效應對帳（K-EFFECT-RECONCILIATION）**
- **演化資格（K-EVOLUTION-ELIGIBILITY）**
- **Permit 攔截（K-PERMIT-INTERCEPTION）**

20 格矩陣狀態分佈保持 v1 的 **DIRECT 9／PARTIAL 8／N/A 3**。逐列為：

- 委派衰減：CAME N/A、IOEL PARTIAL、LAFE DIRECT、PAVE DIRECT、SPFR PARTIAL。
- 效應對帳：CAME PARTIAL、IOEL DIRECT、LAFE PARTIAL、PAVE DIRECT、SPFR PARTIAL。
- 演化資格：CAME DIRECT、IOEL PARTIAL、LAFE DIRECT、PAVE DIRECT、SPFR PARTIAL。
- Permit 攔截：CAME N/A、IOEL PARTIAL、LAFE DIRECT、PAVE DIRECT、SPFR N/A。

## 3. 現行政策引擎口徑是：**表格＋CEL 為唯一執法面；OPA 延後觸發；Cedar 砍出 runtime**。CEL 與表格規則共同構成 PAVE 唯一執法面，是政策表達式能力。

**CF-01**：

- 舊口徑：Cedar 主＋OPA shadow。
- 現行勝方：**表格＋CEL 唯一執法面；OPA 延後觸發；Cedar 砍出 runtime。**
- 敗方詞：**`["Cedar", "OPA"]`**。
- 裁決依據：`LATER_OWNER_DECISION_39_40`。

## 4. 現行記憶引擎口徑是：**CAME 五層＋FTS5 一期引擎**。CAME 五層為封存／釘選／圖冊／分流／邊界；FTS5 是 SQLite 全文檢索索引元件，與 SQLite、Git、受控檔案及按需 Ontology 同列，外部記憶系統視為可替換的檢索／記憶供應者。

**CF-02**：

- 舊口徑：Hindsight-first。
- 現行勝方：**CAME 五層＋FTS5 一期引擎；Hindsight 延後替換、非疊加。**
- 敗方詞：**`["Hindsight"]`**。
- 裁決依據：`REVIEW_SCORE_WINS_39_40`。

## 5. **常駐部件口徑**：常駐部件總量 **≤4、一期 3**；按件預算不挪用，超額在本件內砍舊換新。按件分配為 **PAVE 0／IOEL ≤2／CAME ≤1／SPFR 0／LAFE ≤1**，不准挪用他件額度。**常駐編制口徑**：**一位常駐 checker＋按需 checker＋紙面備援＋DSH 槽**，任務時編譯最小拓撲（拓撲決策表）；這是編制口徑，**不是 15–25 並發**。

- **CF-03**：現行勝方為**常駐編制（≤4／一期 3）＋拓撲決策表；拓撲編譯器延後**。敗方詞：**`["拓撲編譯", "拓撲編譯器"]`**。舊口徑是「拓撲編譯／常駐件無總量預算」。
- **CF-10**：現行勝方為**MAKER OS 級複用 SWNF GENIE 基礎設施、無第二權威根；Maker≠Checker 與准入紀律保留**。敗方詞：**`["MAKER＝薄契約層"]`**。舊口徑是「MAKER＝薄契約層、非 OS」。

## 6. **沒有上限**：無 LOOP 上限；`review_attempt` 也不設總數上限。**每 5 輪未收斂／未結案，強制自我 RCA、修機制後續跑**，不是停工。

- **CF-04**：舊口徑「輪次上限／修補≤3輪停／到輪停等」，現行勝方為**無 LOOP 上限；每 5 輪未結案強制自我 RCA 續跑**；敗方詞 **`["輪次上限", "有界輪次"]`**。
- **CF-19**：現行勝方為**無 LOOP 上限、review_attempt 不設總數上限；每 5 輪未收斂強制自我 RCA 續跑**；敗方詞 **`["修補≤3輪", "審查輪次上限"]`**。

## 7. **不再有資源配額、百分比分配或 elapsed 停工上限**：不設 token／時間／工作單位額度與百分比分配；**成本只記錄、只回報**，不因成本或 elapsed 縮小範圍、切片、降級或停工；成本只記錄於 receipt，不作為停工配額。品質門與硬安全門仍保留。

- **CF-17**：舊「週池、額度池、量測額度 ≤30%、軌三 20%」等被 supersede；現行不設額度與百分比分配，成本只記錄；敗方詞 **`["週池", "額度池", "量測額度 ≤30%", "軌三 20%"]`**。
- **CF-18**：舊每段 elapsed 上限、超限降級被 supersede；現行不因 elapsed／成本縮小範圍、切片或停工，品質與硬安全門保留；敗方詞 **`["elapsed 上限", "超限降級"]`**。
- **誤處置 >5%** 是**品質判準／品質門**，不是配額：**>5% 整批退回**（TH-04／TH-15）。TH-04 維持 ≤5%，樣本不足記 UNKNOWN，分母與 effective n 分開報；TH-15 並要求 CORE 94＋勝者 31 全查、其餘分層抽、假陰性／檔案／敗者分開、5 類變異注入。

## 8. 凍結的三個對象是：**源礦封存＋提取升級基線＋SUNF 本體**。

- **CF-05**：舊「B 錨點五件凍結／B 凍結座標」作廢；現行勝方為上述**三對象凍結**。敗方詞：**`["錨點五件凍結", "B 凍結座標"]`**。
- **B v2／B 原地升級**：**CF-12** 指出 Owner 已撤回「同步點發 B v2」；現行口徑是 **B 不原地升級、A 收待驗件、不發 B v2**。敗方詞：**`["同步點發 B v2", "B 原地升級"]`**。凍結設計基線另明定「不原地升級、不回寫源礦、不發 B v2、不直接引用源礦作現行規格」。

## 9. 三欄嚴格分離：**Owner 接受 ≠ 技術通過 ≠ 對外發布**，不得混同。技術 gate 只產生 `technical_pass=true`、`ready_for_owner_acceptance=true`；Owner 作出明確 `ACCEPT／REJECT` 後，才可設 `private_deliverable_accepted=true`；缺 Owner 決定則停在 `AWAITING_OWNER_ACCEPTANCE`。Owner 接受也只是私人交付接受，不等於對外發布。

何時可呈報 Owner 接受：

- 對本 **baseline-v1.1**，必須先由**獨立第二席 checker 複核過門**，才可呈報 Owner 接受；**maker 不得自判過門**。
- 流程上須先到 `ready_for_owner_acceptance=true`；只在**最終成品停等 Owner 接受一次**，且接受卡須揭露 UNKNOWN 清單。
- **CF-15**：敗方詞 **`["技術通過＝Owner 接受"]`**。
- **CF-20**：舊「逐段 E0→E4 授權、E0/E4 各一次 Owner 接受」被取代，現行只在最終成品停等一次；敗方詞 **`["逐段 E0→E4 授權", "E0/E4 各一次 Owner 接受"]`**。
- Owner 的 `OWNER_EXPLICIT` 需 PA trusted-pin 驗證與完整外部證據；AI 提案／reviewer 推論不可替代（CF-13 敗方詞 **`["AI 提案＝OWNER_EXPLICIT"]`**）。

## 10. 帳本三面歸屬：**物理宿主歸 AES；判定語意歸 PAVE；執行 journal 歸 IOEL**；記憶只單向引用，禁止第二權威根、禁止雙寫。

- **Append-only Ledger**：Ledger 只能 append-only，並為 digest 鏈；`RunStateProjection` 由 ledger 與 owner states 推導，不能變成另一個 acceptance/release truth。
- **單一收據帳**：帳本物理宿主歸 AES，採單一收據帳、append-only、digest，禁止第二權威根（CF-16 敗方詞 **`["雙收據帳", "第二權威根"]`**）。
- **殘餘帳（全域殘餘帳 V3-04）**：單一、受保護、會重開的 append-only 帳；固定 schema 記錄殘餘項目與到期／重開狀態：`PROPOSED→ACCEPTED_UNTIL→REOPENED→CLOSED/REJECTED`；到期或觸發先重開。
- **禁入殘餘**：任何 `critical/P0/blocking`、假完成、fail-open、身分代簽、帳本改寫、信任根、未驗回滾 S、必要功能未完成、未授權外送、憑證／私隱風險、無期限未知，都不得入殘餘帳；只能是 open blocker 並自動修復或合法停。CF-14 敗方詞為 **`["殘餘帳承接 blocking"]`**。

## 11. 勢場梯度／吸引子只作**語意溯源與選路**，**不是工程閘門、扣分或權重**；文件保留口徑為「**勢場非閘門、價值只選路不判定**」。任何把勢場壓成閘門／扣分的用法，必須登記為語意轉換；動力學語意只作語意溯源，不作工程權重，哲學材料零工程權重。已登錄 `semantic-conversions-v1.1.tsv`：78 條 flagged、28 條 guardrail、2,555 條 preserved。

## 12. **不可以直接作規格引用**。討論稿無施工引用資格／施工位，只提取定案句與被推翻句作語意溯源；源礦提取完封存唯讀，只作來源查證；軌一明定「不得直引源礦或討論稿作規格」。源礦若要直引，只能走 **`PROVENANCE_CHANNEL`＋`TRACE-ID`**，工單正文使用正名，封存別名只可查表。另 CF-21 要求源礦唯讀以 **OS ACL** 落地並附封印證據；異碟第二份取捨留殘餘，不作封存完備宣稱；敗方詞 **`["唯讀僅雜湊紀律", "無 ACL"]`**。

工單引用格式 `WO-CITATION-V1` 必要欄位：

- `baseline_version=baseline-v1.1`
- `version_digest=v1:sha256:<64hex>`
- `concept_id=C11-xxxxxxxxxxxx`
- `locator=<source_item>:<line>`
- `claim_ceiling=TEST_ENV_ONLY`

行內格式：`[<concept_id>|<locator>|baseline-v1.1|v1:sha256:<64hex>]`。

## 13. 版本治理採**整包不可變、additive**：

- **大版本**：改**接口／門檻／帳本語意**。
- **小版本**：改**概念增刪翻轉**，並附刪除清單。
- **修訂版**：只改**錯字、定位**；不允許用文件修訂偷改語意。

小版本附刪除清單是為了保留 **old→new 映射**、避免**舊 ID 斷鏈**與**概念隱性消失**，使刪除**可審計、可回滾**。

## 14. 3 個 N/A 格是：

1. **委派衰減（K-DELEGATION-DECAY）× CAME**：記憶不派生權限，`authorize_from_memory` 恆為 typed refusal；以「六維語意傳輸記憶協議」佐證不派生／不判定邊界。
2. **Permit 攔截（K-PERMIT-INTERCEPTION）× CAME**：記憶不派生權限，召回不得作為授權來源；以「Release Gate」佐證不派生／不判定邊界。
3. **Permit 攔截（K-PERMIT-INTERCEPTION）× SPFR**：零權限 Read-Only Projection，不判定、不放行；以「Projection Stale（投影陳舊）」佐證不派生／不判定邊界。