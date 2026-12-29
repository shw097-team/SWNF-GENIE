# AMBP-FULL 勘誤清單（不重編本體）

> 對象：`TRACK1-GENIE-MAKER-BUILD-2026-12-29/AMBP/AMBP-FULL.md`（v1.0 本文＋§14 v1.1 additive；原檔唯讀）。
> 本清單只列勘誤與 delta 承接；**不修改 AMBP-FULL、不重編 42 條本體、不改測試與結案 bytes**。
> 宣稱上限：`TEST_ENV_ONLY`。

| 勘誤 ID | AMBP 定位 | 原文要點 | 衝突／問題 | 勘誤方向 | 級別 | delta 承接 |
|---|---|---|---|---|---|---|
| ERR-01 | §2.5 LAFE 第 2 點、AMBP-FULL.md:75-76；條款表 :153 | C-19 額度帳 daily 55／checker 20／trial 15／reserve 10；reserve 硬鎖、trial 僅離峰、超額 `QUOTA_EXHAUSTED_429` | 與 baseline-v1.1 CF-17／CF-18、TH-09／TH-16 及 Owner 無配額定案直接矛盾；把架構『按件預算』誤用成 token／daily 配額 | 懸置 C-19 額度帳與 ACC-19 配額部分；改為成本只記錄、無配額、無 429；保留 checker 席位安全與品質門 | STRUCTURAL（需 Owner 接受 delta） | D-03 |
| ERR-02 | §3 第 4-5 點、:85-87；條款表 :149-150 | C-15 `CANDIDATE_ONLY` 上限；C-16 `status=HANDED_OFF` | 與 Owner 18:24 全自動工廠／領域 GENIE 成品衝突；不得作外部終態或驗收上限 | C-15/16 降為內部 candidate／handoff 契約；外部驗收改為運作領域 GENIE＋真任務收據；保留 acceptance_authority=false 與真門 | STRUCTURAL（需 Owner 接受 delta） | D-04 |
| ERR-03 | §3 第 3-4 點、:85-86；C-14 | MAKER A 面僅 IntentCompiler／SBB／COMPOSE 候選 | 未涵蓋全工廠的必要階段（領域建模、能力組裝、施工／配置、營運包、真任務、activation seam） | 保留 C-14 作入口；delta 增補 full factory 階段與輸出，不刪 C-14 | SCOPE_EXTENSION | D-01/D-04 |
| ERR-04 | §3 第 6 點、:88；§8 第 3 點、:178；條款表 :151 | C-17 正式退回率 N≥20／Wilson lower≥0.80 作 PASS/UNKNOWN | 可保留為 AES 送審品質指標，但不得作 full factory 終態或唯一成功門檻 | 限制 C-17 範圍為內部品質指標；另以領域 GENIE 真任務成果與真門作外部判準 | SCOPE_LIMIT | D-05 |
| ERR-05 | §1.1 表、:25-32 | 軌一可寫本票目錄；AES／基線唯讀 | 與本票邊界一致；無語意衝突，但需明示 delta 只能落本次擴編工作區、不得回寫 AMBP-FULL | 補消費協議：delta 是加載層，非新 AMBP 本體；Owner 接受前只候選 | CLARIFY | D-02/D-16 |
| ERR-06 | §3 第 1 點、:82 | 「Owner 原話不得改寫成工程選項；每次 owner touch 計數，正式上限 1 次/件」 | 與「零裁決（Owner 只給意圖）」易混淆；可能被讀成每件仍要 Owner 裁決一次 | 明示 1 次僅指 Owner 原始意圖來源，不是逐項裁決；待決全入殘餘掛觸發 | CLARIFY | D-06 |
| ERR-07 | §3 第 7 點、:89；§4 | MAKER 與五件家族接口只覆蓋 candidate／handoff | full factory 仍需五件與 AES 控制面；不能新增第二 runtime/scheduler/ledger | delta 綁 capability label 接縫與單一帳本回寫點；五件不改名不合併 | CLARIFY | D-02/D-09/D-12 |
| ERR-08 | §5 第 4 點、:107；C-24 | 薄形遷移條款 lossless | 可保留為 Gen1 遷移；不得被引用作「MAKER 只做薄形」上限 | 加註 C-24 只談遷移相容，不定義目標形狀；full factory 另立 | CLARIFY | D-04 |
| ERR-09 | §2.5 第 1 點、:75；C-18 | `SEAT1_BUILDER/SEAT2_CHECKER/SEAT3_TAKEOVER` | 易被誤讀為真多人格；Owner 現行是單一 GENIE 總管＋ARTIFICIAL opt-in | 明示席位是執行角色，不是人格或真人數；checker 唯讀保留 | CLARIFY | D-13 |
| ERR-10 | 標題與 §13、:1,223-224 | 標題仍寫 AMBP-FULL v1.0，但內容有 §14 v1.1 additive | 版本標示不一致（patch-level） | 在 delta 標明「標題 v1.0／本文＋§14 v1.1 additive」；不改原檔 | PATCH | D-01 |
| ERR-11 | §7 第 1 行、:129 | 42 條＝36 原條款＋6 GBRAIN；每條有測試/收據 | 本票若改 C-15/16/19 會與現有測試/結案衝突 | 不重編 42 條；新增 delta 條款與新 ACC，舊 42 條保留其歷史有效範圍 | STRUCTURAL | D-16 |
| ERR-12 | §10 追溯矩陣、:197-199 | 要求 42/42＝100% | full factory 新需求無對應列；舊 100% 不代表新範圍 100% | delta 建新 traceability delta 表；舊 42/42 只作歷史基准 | CLARIFY | D-16 |
| ERR-13 | §14、:228-247 | C-37..42 GBRAIN/CAME 承接九條語意規則 | 與 18:24 無衝突；全數保留 | delta 只引用，不重編；GBRAIN 是記憶／語意底座，不是全工廠替代 | KEEP | D-02 |
| ERR-14 | §11、:203-209 | HOLD/UNVERIFIED 不冒充 PASS；殘餘需觸發 | 與本票一致；但需補 full factory 的反向缺口與真門殘餘 | delta 繼承殘餘 schema，加入反向缺口／promotion 避窗／subject 重綁 | EXTEND | D-10/D-11/D-15 |
| ERR-15 | §8 第 1-4 點、:174-179 | S3 enforce 真供件／退回率／量測 | 本票不施工、不啟用 enforce；這些仍 HOLD，不因擴編放鬆 | delta 明列 true gate 不變、S3 不因此 PASS | KEEP_TRUE_GATE | D-07/D-16 |
| ERR-16 | AMBP 卷首／能力條款缺口（Owner 21:06 補充） | 原文無 MAKER 九維基線查核門、四判準、五類結構化退回、總管看板回路、故障注入專項 AC | 屬新增常設政策能力，非原文錯誤；不得強行改寫原條款 | 以 delta D-17 新增能力條款；基線 ND-R7-007 錨定；不計 73 分母 | ADDITIVE_CLAUSE | D-17 |
| ERR-17 | AMBP 卷首權威序與卡44介面（Owner 21:03 補充） | 原文無卡44看板核心權威序、六項介面、interface manifest 引用 | 卡44為既有在建資產，重疊只做介面增補；gen2 INTERFACE-MANIFEST v1.0.0（sha256 2a8d…）已落盤 | 以 delta D-18 加權威序／六項介面／引用 manifest 版本＋hash；不等卡44結案、不阻塞停點 | ADDITIVE_INTERFACE | D-18 |

## AMBP 呈請要點（供 Owner 接受）

1. **ERR-01（C-19 配額）**與 **ERR-02（C-15/16 CANDIDATE_ONLY／HANDED_OFF）**為結構級衝突；本票不偷改 AMBP-FULL，以 delta `D-03`／`D-04` 懸置並要求 Owner 接受。若 Owner 不接受，兩條回 HOLD，不得由施工方自行降級或沿用配額。
2. **ERR-04（C-17 退回率）**保留為內部品質指標，不作全工廠終態；若 Owner 要求更嚴格，另立門檻不改原數。
3. **ERR-11/12（42 條與追溯）**：既有 42/42 綠只對舊薄形有效，full factory 需新增 delta 條款與真任務驗收；不得以舊 42 條綠冒充新範圍完成。
4. **真門不變**：enforce／SUNF 組裝／發布／真錢／憑證仍 HOLD；本票不代簽 `owner_acceptance`。
5. **Owner 21:03／21:06 補充**：D-17（查核門）與 D-18（卡44介面）已於 delta 未定版時併入；D-01..D-16 原樣保留，僅新增條款與基線兩條；gen2 INTERFACE-MANIFEST v1.0.0（sha256 2a8d…）落盤後已吸收，R-07 結案為 CLOSED_CONSUMED。
