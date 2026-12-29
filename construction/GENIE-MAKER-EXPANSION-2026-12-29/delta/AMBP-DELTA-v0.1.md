# AMBP-DELTA v0.1＋Supplement-01｜GENIE MAKER 擴編第一段

> 性質：**只寫 delta、只引用基線條目 ID，不重述基線、不重編 AMBP-FULL 本體**。
> 基線引用：`baseline_v1=NINE-DIM-BASELINE-v1`（50 條／9 維；candidate digest `sha256:6f96df472a1e6f3a62970711174c1def65782ee2f9f66ddff42784b622dd1240`）；宣稱上限：`TEST_ENV_ONLY`。
> 權威：Owner 2026-12-29 18:23/18:24 定案；本 delta 由 Owner 接受後才生效；未接受前為 CANDIDATE。
> 本 delta 不改 AMBP-FULL 原檔、不改 baseline-v1.1 bytes、不改 AES、不改原礦；所有修正以加載條款與勘誤指標表達。
> 本檔已於 delta 未定版時併入 Owner 2026-12-29 20:33／21:03／21:06 補充（時機分支 (a)）；D-01..D-16 原樣保留，只增 D-17／D-18。

## 0. 消費協議

### D-02｜消費協議與權威序（ND-R3-004、ND-R7-001~003、ND-R8-003/004、ND-R9-003）

1. 本 delta 的所有規範句只引用 `ND-Rx-xxx` 基線 ID；不直接引用源礦作規格；源礦只作 provenance／查證。對應 ND-R7-002、ND-R3-004。
2. 引用格式固定：`[ND-Rx-xxx|baseline-v1|sha256:6f96df47…|TEST_ENV_ONLY]`；缺基線 ID、digest、claim ceiling 者拒絕。
3. 任何 AMBP 後續條款不得繞過 delta 回到薄編譯腳手架、CANDIDATE_ONLY 上限、HANDED_OFF 外部終態、真多人格、資源配額或 Hermes-first。
4. delta 的消費順序：Baseline v1 定版 → 本 delta → Owner 接受 → 才可進施工段；本票不施工。

## 1. 勘誤承接條款

### D-01｜全工廠定位承接與成品輸出（ND-R1-003、ND-R2-001/002、ND-R3-001/002、ND-R6-001、ND-R8-001/002）

1. MAKER 現行定位為「製造領域 GENIE agent-OS 的全自動工廠」；不得回到薄編譯腳手架、CANDIDATE_ONLY 外部上限或 HANDED_OFF 外部終態。
2. GENIE 是用戶面對的總管＋領域 GENIE；工廠生產系統屬 MAKER 內部，不把內部編排細節丟回用戶。
3. 工廠外部目標輸出為可運作領域 GENIE（含營運責任，示例為一人公司網路商城）；外部 activation／enforce／SUNF／發布／真錢／憑證仍由真門另管。
4. AMBP 中不衝突的內部編譯、PAVE/IOEL/CAME/SPFR/LAFE、L1/L2/L3、GBRAIN/CAME 與記憶／政策條款全數保留；D-01 只承接被 18:24 擴張的定位與輸出，不重寫既有 48 條基線或既有 D-02..D-16 條款。
5. 本條的落地依賴 `AMBP-BASELINE-REFERENCE-TABLE.tsv` 中所有 MUST 條目與版本 hash；未達查核門或未驗收 MUST 非空時不得定版。

### D-03｜C-19 配額條款懸置（承接 ERR-01；ND-R5-004）

1. AMBP-FULL C-19 的 daily 55／checker 20／trial 15／reserve 10 與 `QUOTA_EXHAUSTED_429` 自本 delta 生效日起 **SUSPENDED**，不得作停工、排程、降級或拒絕依據。
2. 成本只記錄於收據；無 token／時間／工作單位配額，無百分比分配，無 elapsed 停工，無 LOOP 輪次上限；品質門（誤處置 >5%）與硬安全門保留。
3. C-19 的 checker 席位安全（唯讀、角色分離）保留；只移除「額度帳」與配額懲罰。
4. 因 C-19 涉及 AMBP 本體結構與 ACC-19，本條列入 Owner 接受呈請；不接受則 C-19 回 HOLD，施工方不得自行沿用或自創配額。

### D-04｜C-15／C-16 終態與上限修正（承接 ERR-02/03/08；ND-R3-003、ND-R8-005）

1. C-15 `CANDIDATE_ONLY` 不再是 MAKER 的外部產品上限；保留 candidate envelope 作內部中間物；其 `acceptance_authority=false` 與欄位不變量保留。
2. C-16 `HANDED_OFF` 只保留為內部 A→B handoff 狀態；不得再作為 MAKER 完工／外部交付終態。
3. MAKER 工廠的外部目標輸出為 **可運作領域 GENIE 成品**（ND-R3-001、ND-R8-001/002、ND-R6-001）；外部 activation／enforce／SUNF／發布／真錢／憑證仍由真門另管，不在本 delta 放寬。
4. C-14 入口與 C-24 薄形 lossless 遷移保留，但其範圍不得被解讀為 MAKER 僅做薄形（ERR-08）。
5. 本條涉及 AMBP C-15/16 與舊 ACC，列入 Owner 接受呈請；不接受即回 HOLD。

### D-05｜C-17 退回率降為內部品質指標（承接 ERR-04；ND-R8-005、ND-R6-003）

1. C-17 的 formal_return_rate、N≥20、one-pass Wilson95 下界≥0.80 保留作 AES 送審品質指標與 UNKNOWN 判準，但不得作 full factory 唯一成功門檻或外部終態。
2. 領域 GENIE 全工廠驗收改由 D-07 呼叫面＋真任務收據＋operating outcome 承擔；C-17 未達只記品質缺口，不升格全工廠 PASS。

### D-06｜零裁決與 Owner 意圖觸點（承接 ERR-06；ND-R4-005、ND-R7-001）

1. Owner 只給意圖，不逐項裁決、不逐段停等；所有待決衝突進殘餘登記掛事件／日期 trigger，除真門外不呈請。
2. AMBP C-14 的「owner touch 1 次／件」解讀為 Owner 原始意圖來源一次，不是工程選項裁決；不得改寫 Owner 原話。

### D-16｜本體結構級勘誤與 Owner 接受閘（ND-R6-004、ND-R7-006）

1. ERR-01/02/11/12 屬結構級：本票保留 AMBP-FULL 原 bytes，以 delta 加載；列 Owner 接受要點；未接受前不施工、不宣稱生效。
2. ERR-03/04/05/06/07/08/09/10/12/14 以本 delta 承接；ERR-13 GBRAIN/CAME 不衝突保留；ERR-15 真門不變。
3. `owner_acceptance` 只能由 Owner 簽；本票不自簽、不代簽、不下放 approve。

## 2. 能力標籤接縫與 promotion 避窗

### D-09｜能力標籤接縫＋promotion 避窗（ND-R8-003、ND-R7-005、ND-R5-005）

1. **能力標籤接縫**：工廠／領域 GENIE 能力只用下列受限標籤接入既有五件與 AES 控制面，不自立第二 ontology：
   - `CAP-FACTORY-INTENT` → ND-R2/R3 意圖與 PAVE 意圖卡
   - `CAP-FACTORY-COMPOSE` → ND-R8-001/002 領域 GENIE 組合
   - `CAP-FACTORY-BUILD` → ND-R8-001 工程／能力施工
   - `CAP-FACTORY-OPS` → ND-R8-002 自動營運責任（RGP-03 下一批）
   - `CAP-FACTORY-VERIFY` → ND-R7-004/005 與 VT 驗收形狀
   - `CAP-GENIE-USERFACE` → ND-R1-003、ND-R3-002 用戶總管＋領域 GENIE 面
   - `CAP-TRUE-GATE` → ND-R5-005 真門（僅標記，不因標籤放寬）
2. 標籤是接口鍵，不是新權限、新 ledger 或新 runtime；未知標籤 fail-closed；標籤不得附帶高於其基線 ID 的宣稱等級。
3. **promotion 避窗**：卡 42 首啟／enforce 的前後 **±72 小時窗**內，禁止任何 MAKER／delta／能力候選 promotion、升級、subject 重綁或排程切換；窗內只允許 fail-closed 觀察與緊急停機。
4. 若窗內確需緊急 hotfix，必須 Owner 明示授權、列 blocker 與 rollback；否則一律順延至窗後，重算 subject 與 delta 重驗後才可 promotion。

## 3. 到期綁定、帳本回寫、subject 重綁

### D-10｜到期綁定與預登記（ND-R7-005、ND-R4-005）

1. CARD21 queue 的 12 列 2027-01-15 到期全部預登記（9 列批1；3 列 C21-MK-035/036/037 批3）。
2. 2027-01-12 查核：任一 1/15 列未進施工批，自動產生 Owner 呈請並升 `HALF_SET_MASQUERADING` blocker；不逐項等 Owner 指示。
3. 其他 54 active 列 2027-01-31 到期；逾期後果沿用 CARD21 載體：自動呈報並升級 blocker。
4. VT 與封閉生成/fuzz 的 gate 日期為批內里程碑（1/05、1/07），不混入 queue 到期數字。

### D-11｜subject 重綁點（卡 46／48 hotfix）（ND-R7-005、ND-R7-002）

1. 下列事件後必重算 subject digest 並產 rebind receipt：卡 42 ±72h 窗結束、卡 46 hotfix 合併、卡 48 hotfix 合併、Owner 接受 delta、AES baseline 變更、任何 sealed artifact 變更。
2. rebind receipt 必含：old_subject、new_subject、changed_files、受影響 baseline IDs、受影響 delta 條款、重驗結果、claim ceiling。
3. 舊 subject 的 PASS／receipt 不沿用；未完成 rebind 與 delta 重驗前 fail-closed。

### D-12｜單一帳本回寫點（ND-R5-001、ND-R7-002）

1. 唯一回寫點：AES 共用收據帳 `AES/evidence/p2/U1-FETCH-RECEIPTS.jsonl`（append-only、line_hash／prev_hash chain）；不得另建第二 ledger／mirror／summary 當真相。
2. 所有 expansion／施工 receipts 以既有 append 契約、idempotency key、subject digest 追加；不得改既有 prefix bytes；重跑同 key 回 duplicate。
3. 任何由 MAKER delta 產生的判定，寫入前必先有 accepted ERC 或相應 receipt；記憶／投影不得派生權限。

## 4. 宿主、人格、外部輪子

### D-13｜宿主序與單一總管（ND-R3-005、ND-R5-002、ND-R6-002）

1. 現行宿主序為 Muse 初期 L1、Hermes 後續軌；舊 Hermes-first 及 Hermes 主房入口作 LEGACY，不作為現行規格。
2. 單一 GENIE 總管＋ARTIFICIAL opt-in；真多人格為舊說，不得恢復；SAM／SEAT 是執行角色，不是真人數。
3. 領域 GENIE 成品面向用戶；MAKER 工廠生產系統屬內部；宿主 adapter 不得把內部編譯細節丟回用戶。

### D-14｜外部輪子對帳（ND-R5-003、ND-R5-006）

1. 依附檔 `EXTERNAL-WHEEL-SELECTION.md` 逐槽對帳；12-12 舊選型不得直接繼承。
2. 成熟共識優先、近三周訊號次之、不重造輪子；無 U1 實查時所有熱度標 `UNVERIFIED_WEB_HEAT`，不得聲稱排名。
3. 外部模型／provider 只作候選，保留 provider-pin、adapter seam、退出路徑；不得成 canonical runtime 或未授權切 active routing。
4. 外部 wheel 不得寫 truth；memory/retrieval 須經 CAME 寫入閘與 accepted ERC。

## 5. 補充能力項與卡44介面消費

### D-17｜MAKER 九維基線查核門能力條款（ND-R7-007、ND-R7-001；Owner 21:06 接受）

1. **定位**：MAKER 於編制 AMBP 前／施工前查九維基線四判準：存在、九維齊全、版本新鮮、範圍對位；四者任一不過即不得編制／施工。
2. **卷首參閱**：AMBP 卷首只列本票 `AMBP-BASELINE-REFERENCE-TABLE.tsv` 的條目 ID 與版本 hash；附錄引用不計入機械覆蓋；機械驗收只檢查條目 ID 引用集合差：未覆蓋 MUST、孤兒任務、未驗收 MUST 全空，版本 hash 必須等於本檔所引基線 digest。
3. **結構化退回**：不合格只能以結構化退回單撤回總管，理由限五類：缺失、不齊全、過期、對位失敗、豁免宣告缺失；必須附失敗證據、已搜尋證明、所需基線產物規格、席位轉工指令；自由文字退回不受理；查核時限 4 小時。
4. **總管看板回路**：原卡改為等基線不刪除；新增基線研究卡；依賴重綁；時程重估；基線驗收後重派只重查失敗項；不得把待基線卡默默取消或當完成。
5. **阻斷與升級**：品質爭議不得退回（登記殘餘或走裁決通道）；同族理由第二次退回觸發艦隊副手外部 RCA 機制裁決、不停工；誤退率／退回延遲只作預登記門健康指標，待首月校準，不得寫死為已驗證數字。
6. **合卡判準表邊界**：硬否決 V1–V8／軟性 S1–S7 合卡判準表屬總管派工端，明文不入 AMBP；AMBP 只引用其存在與『豁免宣告』查核形，豁免宣告缺失仍是 MAKER 退回理由類。本票不吸收、不複製其本體。
7. **驗收故障注入專項 AC（D-17-AC）**：五型（無基線票／不齊全／過期／對位失敗／豁免宣告缺失）必須被退回且零 dispatch；拿掉查核門必紅、還原必綠；品質爭議退回必被拒；附 receipt 與負測。
8. **分母與施工邊界**：本能力項標 AMBP 條款、非佇列列，不計入 73 分母；若第二席判屬實質新施工能力，只登記下一批呈請，不塞本批、不施工查核門。

### D-18｜卡44介面消費與 manifest v1.0.0 吸收（ND-R9-007；Owner 21:03 接受）

1. **看板核心權威**：卡44／卡38 `總管看板能力 AMBP v1.0` 為既有在建資產（GENIE 家族 L2 切片，歸屬五家族＋AES 帳本；gen2 是過渡住所非第二真相）；本票不得把看板寫成 MAKER 待新建，不得平行重造任務圖／卡契約／真門／帳本對帳。
2. **權威序**：看板核心以卡44／卡38 AMBP v1.0 為準；MAKER 流程／九維查核退回／驗收以本 delta 為準；重疊只做介面增補。
3. **schema 不複製**：介面 schema 正本在卡44 manifest；AMBP 只寫 MAKER 行為、退回流程與驗收，並引用 manifest 版本＋hash，不複製第二份 schema。
4. **定版前待消費介面六項（本票已知清單）**：
   - `IF-01` BoardCompiler 輸入／九維查核契約（CardContract 的 intent_refs、research_refs、depends_on、write_scope、authorization_shape、acceptance_contract 等欄位與 BoardDraft 輸入形）
   - `IF-02` 卡契約與事件 schema（CardContract v1；Board events envelope 與事件列；狀態機）
   - `IF-03` GateDecision 型別（gate_id、gate_version、board_id、action_digest、decision、decided_by=OWNER_PRINCIPAL、decided_at、nonce、auth_receipt；payload 變更即失效）
   - `IF-04` AES 帳本對帳格式（AES append-only canonical events；BoardProjection 可重建且非權威；BDU mission/plan/activation 單卡映射與 B7 對帳）
   - `IF-05` gen1 adapter 邊界（gen1 與 AES 唯讀不改；gen2 只作 read-only adapter／過渡；不得成為第二 DB／scheduler／truth）
   - `IF-06` MAKER 呼叫入口（總管派工端→MAKER 查核門／退回單／重派入口的契約接縫；具體 endpoint/schema 待 manifest）
5. **manifest 子分支結果（已吸收）**：本票定版前檢查 `C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\SWNF_Workspace\SWNF GENIE_Workspace\gen2\` → `gen2` 存在，且檢得 **`gen2/INTERFACE-MANIFEST.json`**：`manifest_type=INTERFACE-CONTRACT-MANIFEST/1`、`manifest_version=1.0.0`、sha256 `2a8d3bcc7d049e71c56af6c4899bcdd3cd3d898b64cf7fefc42e420cf09ccb9d`。六項對接如下（只引用 manifest 條目 ID，不複製第二份 schema）：
   - `IF-01` → `board_compiler_input_v1`、`nine_dim_baseline_check_contract_v1`
   - `IF-02` → `card_contract_v1`、`board_event_v1`
   - `IF-03` → `gate_decision_v1`
   - `IF-04` → `aes_reconcile_format_v1`
   - `IF-05` → `gen1_adapter_boundary_v1`
   - `IF-06` → `maker_call_entry_v1`
   後續僅介面與 AMBP 假設衝突且屬假完成級才重開；其餘只開增補工單、不推翻 AMBP。
6. **分母與結案邊界**：卡44不入 73 分母，標外部消費依賴；不等卡44結案、不阻塞本票停點、不改 gen2／卡44產物。

## 6. 反向缺口與本票停點

### D-15｜反向缺口只登下一批（ND-R4-004、ND-R9-005、ND-R6-002）

1. 本票 `RGP-01..18` 反向缺口不入 73 分母、不塞入本批施工；Owner 接受後另建下一批佇列。
2. 不因反向缺口存在而擴張本票停點；本票只交研究／AMBP delta／對帳表。

### D-07｜驗收形狀凍結（ND-R7-004、ND-R7-005、ND-R9-006）

1. **呼叫面查核**：每能力須列 caller、entrypoint、real task receipt；缺 caller 或 receipt 不通過。
2. **護欄故障注入**：移除／停用 guardrail 必使目標測試轉紅；還原轉綠；附 red→green receipts；不轉紅＝未接線。
3. **宣稱五級**（本票凍結，候選待 Owner 接受）：`L0 DESIGN_ONLY`、`L1 FIXTURE_ONLY`、`L2 LOCAL_TESTED`、`L3 REAL_TASK_RECEIPT`、`L4 OWNER_ACCEPTED_PRIVATE_USE`；五級均受 `TEST_ENV_ONLY`，禁止越級、禁止以 L2 fixture 冒充 L3/L4、禁止以 L4 冒充 public release。
4. **逐項三態結案**：只准 `CLOSED_PASS`／`CLOSED_FAIL`／`CLOSED_NOT_APPLICABLE`；`HOLD`／`UNKNOWN`／`UNVERIFIED` 不是結案；每項附 receipt 與基線 ID。
5. **分級表凍結**：Startup 後不得降級接線類、護欄類或真門類；任何降級重評必紅；驗收形狀不得由施工方自行修改。
6. **無配額／無 LOOP 上限**：成本只記錄；每未收斂輪先自我 RCA 再續跑，不設輪次上限；但不得把 UNKNOWN 變 PASS。

### D-08｜封閉生成與 fuzz 兩件（ND-R8-006、ND-R9-004）

1. 封閉生成 `C21-EXTRA-CG-01`：artifact schema 封閉，未知欄位／錯型別／缺必填拒絕；附正負收據。
2. property/fuzz `C21-EXTRA-FZ-01`：seeded 可重現；findings 先 PROPOSED，curated 後才升 deterministic regression；不可 auto-block；附 seeded mutant 抓取收據。
3. 兩件進批1；VT 設計不重研，只凍結驗收。

## 7. Delta 對照表

| delta clause | 主題 | 主要基線 IDs | 是否需 Owner 接受 |
|---|---|---|---|
| D-01 | 全工廠定位承接 | ND-R1-003, ND-R2-001/002, ND-R3-001/002, ND-R6-001, ND-R8-001/002 | 是（含於整包） |
| D-02 | 消費協議 | ND-R3-004, ND-R7-001/002/003, ND-R8-003/004, ND-R9-003 | 是 |
| D-03 | C-19 配額懸置 | ND-R5-004, ND-R8-005 | 是（結構級） |
| D-04 | C-15/16 終態修正 | ND-R3-003, ND-R8-005 | 是（結構級） |
| D-05 | C-17 品質指標 | ND-R8-005, ND-R6-003 | 是 |
| D-06 | 零裁決 | ND-R4-005, ND-R7-001 | 是 |
| D-07 | 驗收形狀凍結 | ND-R7-004/005, ND-R9-006 | 是 |
| D-08 | 封閉生成／fuzz | ND-R8-006, ND-R9-004 | 是 |
| D-09 | 能力標籤／promotion 避窗 | ND-R5-005, ND-R7-005, ND-R8-003 | 是 |
| D-10 | 到期預登記 | ND-R4-005, ND-R7-005 | 是 |
| D-11 | subject 重綁 | ND-R7-002/005 | 是 |
| D-12 | 單一帳本回寫點 | ND-R5-001, ND-R7-002 | 是 |
| D-13 | 宿主序／單一總管 | ND-R3-005, ND-R5-002 | 是 |
| D-14 | 外部輪子對帳 | ND-R5-003/006 | 是 |
| D-15 | 反向缺口下一批 | ND-R4-004, ND-R6-002, ND-R9-005 | 是 |
| D-16 | 結構勘誤與 Owner 接受閘 | ND-R6-004, ND-R7-006 | 是 |
| D-17 | MAKER 九維基線查核門能力 | ND-R7-007, ND-R7-001 | 是 |
| D-18 | 卡44介面消費與 manifest v1.0.0 吸收 | ND-R9-007 | 是 |

> 本 delta 共 18 條；均只加載、不重編 AMBP-FULL；基線條目引用為 `ND-Rx-xxx`，不複述基線全文。`TEST_ENV_ONLY`。
