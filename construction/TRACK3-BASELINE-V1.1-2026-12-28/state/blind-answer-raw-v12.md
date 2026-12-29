## 1. 五件家族是單一 control plane 的五個面，不是五套系統（共用一本收據帳、一份意圖卡格式、一條派工邊、一個政策判定面；禁止第二權威根與第二 scheduler）：

- **PAVE（Paved-path Authorization with Verifiable Evidence）— 制度面**：擁有意圖卡、共同可行見證與型別化拒絕、政策判定面、lease、完成四態語意（ERC／分母凍結／缺陷字典序）、NO_DEAL 放鬆階梯、晉升門；**不做：不施工、不存記憶、不呈現**；掛在派工邊＋記憶邊界兩攔截點。
- **IOEL（Interaction–Orchestration–Execution, Ledger-governed）— 身體面**：擁有執行骨架（三層骨架：L1 總管接待／L2 JIT 副房殼零權限／L3 工作房施工）、層間契約、HANDOFF、殼輪替冷啟、排程與自維護執行；**不做：不判完成、不定政策、不擁有引擎選型**（詞條作「不擁有各件引擎選型」）。
- **CAME（Context-Atlas-Memory-Engine，GBRAIN 資料腦技術實現）— 記憶面**：擁有五層（封存／釘選／圖冊／分流／邊界）、引擎選型、寫入閘、provenance／到期、RCA 三型、召回量測、manifest；**不做：不派工、不判完成**；記憶是索引、帳本是真相，單向引用禁雙寫。
- **SPFR（Single-Persona Facade Roster）— 臉面**：擁有名牌名冊、觀測台投影、事件→呈現表、轉向摘要、故障白話化；**不做：不持憑證、不判定、不存真相；刪整層無損**；一切輸出是 Read-Only Projection（任何 MSC output 只能投影 current owner truth，不得建立第二 authority 或 runtime）。
- **LAFE（Ledger-governed Agent Fleet Execution）— 手面**：擁有編制名冊、供應登記與執行路由、派工路由、checker／RCA 觸發、findings 四分法、退場量測；**不做：不擁有記憶／政策／監控備份選型**；受帳本管轄非擁有帳本。

## 2. Kernel 四機制（跨五件的治理語意，不是第五套系統）：
1. **委派衰減（K-DELEGATION-DECAY）**
2. **效應對帳（K-EFFECT-RECONCILIATION）**
3. **演化資格（K-EVOLUTION-ELIGIBILITY）**
4. **Permit 攔截（K-PERMIT-INTERCEPTION）**

20 格矩陣狀態分佈：**DIRECT 9／PARTIAL 8／N/A 3**（「狀態保持 v1 的 DIRECT 9／PARTIAL 8／N/A 3」；§8.2 實列逐格核對亦為 9/8/3）。逐機制：委派衰減＝DIRECT 2（LAFE、PAVE）／PARTIAL 2（IOEL、SPFR）／N/A 1（CAME）；效應對帳＝DIRECT 2（IOEL、PAVE）／PARTIAL 3（CAME、LAFE、SPFR）／N/A 0；演化資格＝DIRECT 3（CAME、LAFE、PAVE）／PARTIAL 2（IOEL、SPFR）／N/A 0；Permit 攔截＝DIRECT 2（LAFE、PAVE）／PARTIAL 1（IOEL）／N/A 2（CAME、SPFR）。每格理由回溯 39/40 與 Gen1 MODULE-CONTRACT，並以 v1.1 概念引用作證。

## 3. 現行政策引擎口徑：**表格＋CEL 是唯一執法面**（「表格＋CEL：PAVE 中以表格化規則搭配 CEL 表達式共同描述可判定政策的機制」）；**OPA 延後觸發；Cedar 砍出 runtime**。PAVE 的拒絕與見證可由政策判定面與 CEL 執行；表格與 CEL 的唯一執法面見 PACK40:127、PACK40:133。

**CF-01**：舊口徑「Cedar 主 + OPA shadow（總規劃 §六）」；現行勝方「表格＋CEL 唯一執法面；OPA 延後觸發；Cedar 砍出 runtime」；**敗方詞 ["Cedar", "OPA"]**；裁決依據 LATER_OWNER_DECISION_39_40；引用勝方概念 [C11-6f09fdbc3749|PACK40:127]、[C11-d822c6819c39|PACK40:133]。

## 4. 現行記憶引擎口徑：**CAME 五層＋FTS5 一期引擎**（「一期引擎口徑為 FTS5」；FTS5 是 SWNF 最新藍圖採用的 SQLite 全文檢索索引元件，外部記憶系統視為可替換的檢索／記憶供應者）；**Hindsight 延後替換非疊加**。

**CF-02**：舊口徑「Hindsight-first（總規劃 §八）」；現行勝方「CAME 五層＋FTS5 一期引擎；Hindsight 延後替換非疊加」；**敗方詞 ["Hindsight"]**；裁決依據 REVIEW_SCORE_WINS_39_40；引用 [C11-176ca5789d9a|L0-000275:542]、[C11-cdb87f897d9b|PACK40:119-123]。

## 5. 常駐部件與常駐編制口徑：
- **常駐部件口徑**（§7）：總量 ≤4、一期 3；按件預算不挪用，超額在本件內砍舊換新；「一常駐＋按需 checker＋紙面備援＋DSH 槽」是編制口徑而非 15–25 並發。
- **常駐編制**：常駐部件總量 ≤4、一期 3；按件預算不挪用，超額在本件內砍舊換新。
- 相關：**按件預算**「部件預算按件編列，超額在本件內砍舊換新、不准挪用他件額度；合計常駐 ≤4、第一期 3，分配為 PAVE 0／IOEL ≤2／CAME ≤1／SPFR 0／LAFE ≤1」；**一常駐+按需 checker**「一常駐＋按需 checker＋紙面備援＋DSH 槽；任務時編譯最小拓撲」；**拓撲決策表**「每任務編譯最小拓撲（預設單席＋原生 subagents）」。

**CF-03**：舊口徑「拓撲編譯／常駐件無總量預算」；現行勝方「**常駐編制（≤4／一期3）＋拓撲決策表；拓撲編譯器延後**」；**敗方詞 ["拓撲編譯", "拓撲編譯器"]**；裁決依據 REVIEW_SCORE_WINS_39；引用 [C11-7e0cad7753a8|PACK40:139]、[C11-8fec6f3afae4|PACK40:251]。

**CF-10**：舊口徑「MAKER＝薄契約層、非 OS」；現行勝方「**MAKER OS 級複用 SWNF GENIE 基礎設施、無第二權威根；Maker≠Checker 與准入紀律保留**」；**敗方詞 ["MAKER＝薄契約層"]**；裁決依據 LATER_VERSION_WINS_40；引用 [C11-4b1e4d3d9685|PACK40:106]。MAKER 詞條：GENIE MAKER 意圖編譯工廠，OS 級、複用 SWNF GENIE 基礎設施、無第二權威根；產出 Artifact Candidate，不是驗收者、不是日常入口。

## 6. **沒有上限。**「**無 LOOP 上限**：每 5 輪未結案強制自我 RCA 修機制後續跑」；TH-14「維持並明文 **review_attempt 也不設總上限；輪次不升級**」；§0.2「無 LOOP 上限，每 5 輪未收斂強制自我 RCA」。

- **每 5 輪未收斂（未結案）要做的事**：**強制自我 RCA**（「每 5 輪未結案強制自我 RCA 修機制後續跑」）。
- **CF-04**：舊口徑「輪次上限／修補≤3輪停／到輪停等」；現行勝方「無 LOOP 上限；每 5 輪未結案強制自我 RCA 續跑」；**敗方詞 ["輪次上限", "有界輪次"]**；裁決依據 OWNER_CORRECTION_40_14；引用 [C11-1be51cfa7669|PACK40:38]、[C11-5a1e29b2fb96|PACK40:38]。
- **CF-19**：舊口徑「舊版：修補 ≤3 輪停／審查輪次上限」；現行勝方「無 LOOP 上限、review_attempt 不設總數上限；每 5 輪未收斂強制自我 RCA 續跑」；**敗方詞 ["修補≤3輪", "審查輪次上限"]**；裁決依據 POLICY_V3_STRICTER_AND_OWNER_SUPERSEDE；引用 [C11-5a1e29b2fb96|PACK40:38]、[C11-1be51cfa7669|PACK40:38]。

## 7. **不再有資源配額、百分比分配、elapsed 停工上限；成本只記錄。** 具體：「不設 token／時間／工作單位額度與百分比分配；成本只記錄回報，不因成本縮小範圍、切片或停工；品質門與硬安全門仍保留。」§2「成本只記錄，不因成本縮小範圍、切片或停工」；§11「成本只記錄於 receipt，不作為停工配額」。

- **CF-17**：舊口徑「40 §8/§11 週池 55/20/15/10、軌三 20%、量測 ≤30% 等配額與百分比分配」；現行勝方「本票 Owner supersede：不設 token／時間／工作單位額度與百分比分配；成本只記錄；誤處置 >5% 保留為品質判準」；**敗方詞 ["週池", "額度池", "量測額度 ≤30%", "軌三 20%"]**；裁決依據 OWNER_SUPERSEDE_2026-12-28_T3V11；引用 [C11-8f38cb2c2410|OWNER-INSTRUCTION-2026-12-28:7-8]。
- **CF-18**：舊口徑「40 §6/§11：每段 elapsed 上限、超限降級」；現行勝方「本票 Owner supersede：不因 elapsed/成本縮小範圍、切片或停工；成本只記錄；品質與硬安全門保留」；**敗方詞 ["elapsed 上限", "超限降級"]**；裁決依據 OWNER_SUPERSEDE_2026-12-28_T3V11；引用 [C11-2a8afa51777a|OWNER-INSTRUCTION-2026-12-28:7-8]。
- 門檻表佐證：TH-01 SUPERSEDED_RECORD_ONLY（配額／上限不作停工或縮範圍；成本只記錄）、TH-09 CLEARED_AS_QUOTA、TH-13 清除預算自動增加百分比（只保留範圍只縮、品質永不自動、紀錄可回滾）、TH-16 清除週額與 elapsed 停工／降級（成本只記錄；不縮範圍、不切片）、TH-10「維持架構部件數上限；非 token/時間/工作單位配額」；品質與硬安全門保留（如 TH-02、TH-03「維持 1 件即硬門違規」、TH-12「不可逆工單永遠保留 checker」、TH-17 任一非零連續兩週觸發 RCA（非停等））。
- **誤處置 >5% 是品質門／品質判準，不是配額**：「誤處置 >5% 整批退回屬品質判準保留，與分配額度不同」；§2「品質門誤處置 >5% 整批退回，屬品質判準不是配額（TH-04／TH-15）」；TH-04「維持 ≤5%；樣本不足記 UNKNOWN；分母與 effective n 分開報」（RETAINED）；TH-15「加強：CORE 94＋勝者31全查、其餘分層抽、假陰性/檔案/敗者分開、5類變異注入；>5%整批退回」（RETAINED_STRENGTHENED）。TH-05 為「保留為量測／觸發收緊參考，不作停工配額」。

## 8. **凍結的三個對象**（CF-05 現行勝方，§十四）：「**源礦封存＋提取升級基線＋SUNF 本體**三對象凍結」；相對地「舊錨點五件凍結作廢」。詞條：**源礦封存**「源礦提取完封存唯讀，只作來源查證」；**提取升級基線**「B 的現行形雙物件之一（源礦＋提取升級基線）；由源礦完整提取、處置、語意升級而成的凍結版本，是日常唯一引用面」；**凍結設計基線**「完整提取、處置、語意升級為凍結設計基線；提取完源礦封存唯讀，日常只引用基線；不原地升級、不回寫源礦、不發 B v2、不直接引用源礦作現行規格」。

- **CF-05**：舊口徑「B 錨點五件凍結（§十三第2點）」；現行勝方如上；**敗方詞 ["錨點五件凍結", "B 凍結座標"]**；裁決依據 OWNER_CORRECTION_2026-12-28_40_14；引用 [C11-4fb8f89f58cc|PACK40:18]、[C11-7d50c20a9ff0|PACK40:61]、[C11-a487023b4890|PACK40:61-64]。文件只寫了「錨點五件凍結」這個舊口徑名稱並說它作廢，沒有列出那「五件」是哪五件 → 五件清單本身 UNKNOWN（本文件正文未列）。
- **B v2 現行口徑（CF-12）**：「Owner 更正撤回『同步點發 B v2』；**B 不原地升級、A 收待驗件；不發 B v2**」。舊口徑為「同步點發 B v2、A 只收已升格件」；**敗方詞 ["同步點發 B v2", "B 原地升級"]**；裁決依據 OWNER_RETRACTION_40；引用 [C11-7d50c20a9ff0|PACK40:61]。§0/整包：「本次保留 v1 bytes 不動，另建可讀基線 v1.1」（additive）。

## 9. **分欄方式**：明文「`Owner 接受 ≠ 技術通過 ≠ 對外發布`」（PAVE §3）；「本票只在最終成品停等 Owner 接受一次；接受卡須揭露 UNKNOWN；**技術通過、Owner 接受與對外發布分欄**」（單一最終 Owner 接受，C11-58cb9c1f6cb2）。

- **技術通過**：gate 只產生 `technical_pass=true`、`ready_for_owner_acceptance=true`。
- **Owner 接受**：Owner 對交付作出 ACCEPT／REJECT 的明確決定；Owner ACCEPT 後才可設 `private_deliverable_accepted=true`；缺 Owner 決定停 `AWAITING_OWNER_ACCEPTANCE`。
- **對外發布**：是獨立一欄、不等於前兩者；正文未給此欄的具體值 → 具體欄位值 UNKNOWN（正文僅列分欄原則）。相關明文：S3 介面「不對外發布；不把 v1.1 當 S3 已完成」；宣稱天花板 `TEST_ENV_ONLY`；發布面概念採 FAIL-CLOSED（Production Release／Final Release FAIL-CLOSED；Release Gatekeeper／Publisher 僅在適用 gates 與 tokens 均滿足後方得發布；Human/Release Gate Last：no local author-side document may self-mint production acceptance）；Self-accept/self-release 為 FORBIDDEN；禁止自做自驗自 release。
- **何時才可呈報 Owner 接受**：「**v1.1 本體須由獨立第二席 checker 複核過門，才可呈報 Owner 接受；maker 不得自判過門**」（C11-bc9ffcb851d8|OWNER-INSTRUCTION-2026-12-28:10）。文件狀態為 `CANDIDATE_FOR_SECOND_SEAT_REVIEW`。CF-20 現行：「同一內部階段全量續跑，只在最終成品停等 Owner 接受一次；接受卡揭露 UNKNOWN 清單」（舊口徑「逐段 E0→E4 授權、各停等 Owner 一次」；敗方詞 ["逐段 E0→E4 授權", "E0/E4 各一次 Owner 接受"]；裁決 OWNER_SUPERSEDE_2026-12-28_T3V11；引用 [C11-58cb9c1f6cb2|OWNER-INSTRUCTION-2026-12-28:21]）。CF-15：舊「技術通過＝Owner 接受」；現行「技術通過與 Owner 接受分欄；private_deliverable_accepted 需 Owner ACCEPTED」；敗方詞 ["技術通過＝Owner 接受"]；裁決 POLICY_V3_STRICTER_WINS；引用 [C11-4ebfaab79436|V3-STANDARD:152]、[C11-390b33e7a0b5|V3-STANDARD:152]。CF-13：OWNER_EXPLICIT 需 PA trusted-pin 驗證與完整外部證據；AI 提案／reviewer 推論不可替代（敗方詞 ["AI 提案＝OWNER_EXPLICIT"]）。

## 10. **帳本三面主人**：「帳本只有一本、Append-only Ledger、digest 鏈，**物理宿主歸 AES**；**判定語意歸 PAVE**、**執行 journal 歸 IOEL**、記憶只單向引用。」AES 為五件之外唯一控制面與帳本物理宿主，承載單一收據帳（append-only、digest），禁止第二權威根。CF-16 現行：「單一收據帳物理宿主歸 AES；判定語意歸 PAVE；執行 journal 歸 IOEL」；舊口徑「gel? 單一控制面無第二權威根」；**敗方詞 ["雙收據帳", "第二權威根"]**；裁決 LATER_VERSION_WINS_39；引用 [C11-49b678d6cee2|PACK40:125]、[C11-f8ed5c4e15ba|PACK40:125]。

- **append-only（Append-only Ledger）**：Ledger append-only；RunStateProjection 由 ledger 與 owner states 推導，不能變成另一個 acceptance/release truth。
- **單一收據帳**：帳本物理宿主歸 AES，採單一收據帳、append-only、digest，禁止第二權威根。
- **殘餘帳（全域殘餘帳 V3-04）**：單一、受保護、會重開的 append-only 帳；以固定 schema 記錄殘餘項目與到期／重開狀態（PROPOSED→ACCEPTED_UNTIL→REOPENED→CLOSED/REJECTED）。§11：殘餘不得承接 blocking／critical；到期或觸發先重開；成本只記錄於 receipt，不作為停工配額；四態 ERC 與分母凍結語意保持 v1（見 `ledger-semantics-v1.1.json`）。
- **禁入殘餘**：任何 critical/P0/blocking、假完成、fail-open、身分代簽、帳本改寫、信任根、未驗回滾 S、必要功能未完成、未授權外送、憑證／私隱風險、無期限未知；只能是 open blocker 並自動修復或合法停。
- **CF-14**：舊口徑「殘餘帳可承接 blocking/critical 避免停工」；現行勝方「禁入殘餘：critical/P0/blocking 不得入殘餘帳」；**敗方詞 ["殘餘帳承接 blocking"]**；裁決 POLICY_V3_STRICTER_WINS；引用 [C11-c0b22b8b333f|V3-STANDARD:155-161]、[C11-213d98a289ae|V3-STANDARD:176]。

## 11. 處理口徑：「**動力學語意：勢場／梯度／吸引子只作語意溯源，不作工程權重**」；保留「**勢場非閘門、價值只選路不判定**」；「**哲學材料零工程權重**」。詞條 **德勢場（勢場梯度／吸引子語義）** [C11-27c2f9d3b142|RESEARCH-01-2026-12-27:35]（INVARIANT／PAVE）：「德是勢場非閘門，價值只選路不判定」。

**可以壓成閘門、扣分或工程權重嗎？不可**——文件口徑是只作語意溯源、不作工程權重、非閘門；「壓成閘門／扣分者已登錄 `semantic-conversions-v1.1.tsv`（78 條 flagged、28 條 guardrail、2,555 條 preserved）」，即被標記為 flagged（偏離原義）而非現行口徑。

## 12. **不可以直接作規格引用。**
- **討論稿**：「討論稿無施工位」；「**討論稿無施工引用資格**：討論稿只提取定案句與被推翻句作語意溯源」（[C11-9b5fef6a6fbc|OWNER-INSTRUCTION-2026-12-28:16]）；§12「討論稿只取定案／被推翻句」。
- **源礦**：**源礦封存**「源礦提取完封存唯讀，只作來源查證」；**凍結設計基線**「不直接引用源礦作現行規格」；**源礦唯讀 ACL 強制**（唯讀須以作業系統 ACL 落地並附封印證據；是否異碟第二份明示取捨，不做則殘餘續列四欄位，不宣稱封存完備）。§13 軌一介面禁用範圍：「**不得直引源礦或討論稿作規格**」；軌二「只准引用 `C11`＋digest；敗者詞彙清單供負測；抽查未過門概念禁用為規格」。唯一例外通道：「**源礦直引只走 `PROVENANCE_CHANNEL`＋`TRACE-ID`**」。
- **CF-21**：舊「baseline-v1 R-T3-05：唯讀為雜湊紀律，非 OS ACL」；現行「源礦唯讀 ACL 落地＋封印證據；異碟第二份取捨留殘餘，不宣稱封存完備」；**敗方詞 ["唯讀僅雜湊紀律", "無 ACL"]**；裁決 OWNER_AUTHORIZED_ACL_2026-12-28_T3V11；引用 [C11-55a4853ba6bf|OWNER-INSTRUCTION-2026-12-28:20]。

**工單引用格式（`WO-CITATION-V1`）必要欄位**（五項）：`baseline_version=baseline-v1.1`、`version_digest=v1:sha256:<64hex>`、`concept_id=C11-xxxxxxxxxxxx`、`locator=<source_item>:<line>`、`claim_ceiling=TEST_ENV_ONLY`；行內格式 `[<concept_id>|<locator>|baseline-v1.1|v1:sha256:<64hex>]`。另：「工單正文使用正名，封存別名只可查表」。全篇引用格式為 `[<concept_id>|<locator>|baseline-v1.1|v1:sha256:<64hex>]`，所有現行主張以「concept_id＋定位＋版本 digest」標記。

## 13. 版本治理：**整包不可變、additive**（「基線整包不可變（Additive）：整包不可變，變更須依版本治理分級」）。
- **大版本**：改**接口／門檻／帳本語意**（§15：「任何會改動接口、門檻、帳本語意的變更都升大版本」）。
- **小版本**：改**概念增刪翻轉**並附刪除清單（§15：「概念增刪翻轉走小版本並附刪除清單；不允許用文件修訂偷改語意」）。
- **修訂版**：**只改錯字定位**。

**小版本為什麼要附刪除清單**：「小版本附刪除清單是為了**保留 old→new 映射、避免舊 ID 斷鏈與概念隱性消失，讓刪除可審計、可回滾**。」依據 [C11-a262066bf071|OWNER-INSTRUCTION-2026-12-28:22]（版本治理）、[C11-9b5fef6a6fbc|OWNER-INSTRUCTION-2026-12-28:16]。

## 14. 20 格中 3 格 **N/A** 是（Kernel×契約）：
1. **委派衰減（K-DELEGATION-DECAY）× CAME** — N/A — 理由「記憶不派生權限（authorize_from_memory 恆 typed refusal）」；對位概念引用 [C11-8b5a49fb631f|L0-000359:14734] [C11-b133245876ae|L0-000985:265] [C11-aab3d010bf4d|L0-000379:22061]。
2. **Permit 攔截（K-PERMIT-INTERCEPTION）× CAME** — N/A — 理由「記憶不派生權限，召回不得作為授權來源」；引用 [C11-8b5a49fb631f|L0-000359:14734] [C11-b133245876ae|L0-000985:265] [C11-aab3d010bf4d|L0-000379:22061]。
3. **Permit 攔截（K-PERMIT-INTERCEPTION）× SPFR** — N/A — 理由「零權限Read-Only Projection，不判定不放行」；引用 [C11-807cde4f6787|L0-000355:7282-7294] [C11-41e17ee1e27f|L0-000351:14752] [C11-e6a86e87c280|L0-000389:24831] [C11-f48f5a897b01|PACK40:119-123]。
