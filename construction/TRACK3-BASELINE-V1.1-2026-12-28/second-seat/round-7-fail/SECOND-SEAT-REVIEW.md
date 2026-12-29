# 第二席 checker 複核報告 — baseline-v1.1（round-7 final candidate）

> **角色**：獨立第二席 checker（fresh read-only；maker 不得自判過門）  
> **受測版本**：目前 `baseline-v1.1` 全部檔案（round-7 最終候選）  
> **宣稱天花板**：`TEST_ENV_ONLY`｜`host_authenticity_verified=false`｜`production_release=false`  
> **最終 verdict**：**FAIL（pass=false）** — 不得呈報 Owner 接受

## 1. 結論摘要

本輪多數 R5/R6 具體修正已落實，且多項機械計數、digest、ACL、304 入文、21 衝突回歸與盲答 14/14 可獨立重算。但在獨立重跑／重算後仍確認 **6 個 finding**（3 HIGH、3 MEDIUM），必須退回：

1. **R7-01（must-pass f）**：漂移閘門否定判定仍可被對比句式繞過；`不是 OPA 而是 Cedar 是現行政策引擎。`、`禁止 OPA 改用 Cedar ...` 等均 `allowed=true`。
2. **R7-02（must-pass b/c）**：`Memory/RAG 污染` 與 `唯讀投影` 兩個 KEEP 概念被 false-synonym 合併，來源專屬語意（external text/instruction/truth + taint/direct source fallback；並行邊界 + Source Binding/施工資格限制）在 304 條中完全消失。
3. **R7-03（must-pass d/h）**：20 格 kernel×contract 矩陣仍以 keyword hit 充當語意舉證；多格 citation 與該格理由無關或矛盾，`reason_trace_ok` 只檢查非空命中。
4. **R7-04（must-pass d/g）**：locator 語意閘門對短定義的逗號分隔 clauses 未逐條檢查（只在整段 >35 字才 comma split）；`施工控制投影` 與 `私有記憶` 有 cited line 以外的 material clauses 仍判 304/304。
5. **R7-05（must-pass g/h）**：`provenance-v1.1.json` 25 個 script hash 有 2 個與現行腳本不符（`14b_grade_blind_answer.py`、`19_reports.py` 在 provenance 產生後被修改）。
6. **R7-06（must-pass h/g）**：TH-07 宣稱本地 bare 讀回＋還原演練已完成，但 `seal/readback-receipt.json`、`seal/restore-drill-receipt.json` 不存在；PLAN 的 N12 封存在 N11 本席複核之後。

`pass=false`；`must_pass`：**a=true, b=false, c=false, d=false, e=true, f=false, g=false, h=false**。

| must-pass | 結果 | 獨立理由 |
|---|---|---|
| a checker 變異鑑別力 | PASS | full reference 0 violations；17/17 mutations caught；自加 delete/unreferenced/preposed/definition-swap/consumer-swap/alias-self 全抓 |
| b 分層誤處置率與 v1.1 304 | FAIL | v1 三 adoption strata 率與 >5% 整批退回重算正確；但 v1.1 有 2 個確認 false-synonym merge |
| c 變體／alias／map | FAIL | 88 alias 0 norm-dup／0 self／0 multi-target；173,554 map 完整、legacy 0 mismatch；但兩 alias/merge 非真同義 |
| d 追溯覆蓋 | FAIL | 304 全入文、21 衝突與 20 格列存在、CF-12 正確；但 20 格 citation 語意不成立、locator clause support 有漏洞 |
| e 矛盾掃描＋盲答 | PASS | 21/21 rendered §9 answer-content score；5/5 selftests；盲答 v11 14/14、0 UNKNOWN 答案 |
| f 漂移執法 | FAIL | 官方 34/34、baseline lint 0、trace 落盤成立；但對比否定注入 allowed=true |
| g D 三查／規則掃描／locator／ACL／digest | FAIL | D 三查、v1 pack、5,985 檔 source digest、ACL Deny、deep raw SHA、stale/chapter scan 均通過；但 locator 規則漏洞與 2 個 provenance script hash 過期 |
| h 第二席 verdict／threshold／namespace／residual／interface | FAIL | threshold 18、namespace 8、residual 4 四欄、interface/version governance 均在；但 TH-07 證據缺失、matrix 對位不實，且本席 verdict 為 fail |

## 2. 實際獨立重跑／重算結果

### 2.1 v1 pack／源礦 digest／ACL
- v1 16 檔 pack digest 重算 = `sha256:739405603b835538a87647b9bafab5b027e8522b59e428a4de769189879a12f5`，與 manifest/PACK-DIGEST/引用一致；16/16 檔 sha/bytes 對 manifest 全 match；25 pins 全 match。
- v1 SQLite 173,554 concepts；registry 6,918 rows（5,985 file＋933 dir），與 denominator 相同。
- 源礦 5,985 檔逐檔 raw-byte SHA-256 重算 0 mismatch、757,694,770 bytes；tree digest 重算 `sha256:9d5201473d62d5a556c7d5fe83b93d709e0b18437af8dd19203746febeec5adb` 與 manifest 一致。
- 以 `Get-Acl`/`icacls` 唯讀檢視：`NT AUTHORITY\Authenticated Users` Deny ACE（mask 65,878 = Write/Delete/DeleteSubdirectoriesAndFiles，ContainerInherit+ObjectInherit），子檔樣本繼承 Deny；全程成功讀取 5,985 檔、未嘗試寫入。與 `evidence/source-acl.json` 相符。

### 2.2 checker 變異鑑別力（a）
- 直接載入 `scripts/checker_v11.py`，以 304 rows／88 aliases／304-concept sealed semantic reference 重跑 `check_registry`：**0 violations**。
- `mutation_suite`：**17/17 caught**（consumer swap、loser variant、definition swap、synonym duplicate、old wording/preposed decoy、deleted row、unreferenced row）。
- 自加測試（consumer swap、第二句 loser、canonical-self alias、unreferenced decoy、Grant↔Lease definition swap、delete Grant）全部被抓；a PASS。

### 2.3 v1 分層率與 v1.1 304 條（b/c）
- 由 `state/review-batches/*-verdict.tsv`、blind sample 檔與 v1 SQLite 重算：
  - core_lexicon_full：n=94，UNKNOWN=4，effective=90，mis=23，rate=25.56% → FAIL
  - conflict_winners_full：n=31，UNKNOWN=5，effective=26，mis=14，rate=53.85% → FAIL
  - other_adopt_upgraded_stratified：n=200，UNKNOWN=14，effective=186，mis=114，rate=61.29% → FAIL
  - provenance_false_negative_enriched：n=120，UNKNOWN=3，effective=117，mis=15，rate=12.82% → FAIL
  - overall adoption blind：n=325，effective=302，UNKNOWN=23，mis=151，rate=50%；v1 整批退回成立。
  - file_disposition：n=110，effective=110，mis=0；loser negative：effective 40，mis=0。
- agent full census：1,098（KEEP 293／MERGE_INTO 78／DROP 727）；agent KEEP 被降為 provenance = 0。
- v1.1 304：304 rows 的 locator/sha/snippet/definition 全檢；但 R7-02 的 2 個 KEEP→MERGE_INTO 是 false synonym／語意流失，`misdisposition_found=2`（2/304=0.66%），b/c FAIL。

### 2.4 alias／map／legacy
- `concept-aliases-v1.1.tsv` 88 rows；symbol-aware `alias_norm` 0 duplicate、0 canonical-self、0 multi-target、0 與他 canonical 碰撞；registry aliases 欄位與 alias 表一致；`Ordered mechanism`、`Failure → recovery`、`工程投影` 重複已移除。
- `concept-map-v1-to-v1.1.tsv`：173,554 data rows = v1 SQLite 全部 concept_id，無缺/重/多；KEEP_ADOPT 290、MERGE_INTO 72、DOWNGRADE 736、PROMOTED 3、RETAIN_AS_PROVENANCE_ONLY 172,411、其他 RETAIN_AS_* 42；bad target 0。
- 293 個 registry legacy_v1_concept_id 全部在 map 指向自身 C11 且 action 為 KEEP/MERGE/PROMOTED；3 個 promoted（C-29678de7e25e→C11-c07c0bce095d、C-d7b2be7bd6ee→C11-a533718fc45f、C-d11eb709ffee→C11-05f11665cd43）均 `PROMOTED_TO_ADOPTED`。
- 但 alias 表第 18/75 列把 R7-02 的兩個非純同義來源封為 `TRUE_ALIAS_SEALED`，map 亦丟失來源語意；c FAIL。

### 2.5 衝突回歸與 CF-12（d/e）
- `conflicts-v1.1.tsv` 21 rows 全 RESOLVED、未決 0；winner ids 全部解析至 registry。
- 以 `scripts/06_conflict_search.py` rendered-§9 計分邏輯重算：**21/21 answer_content_score PASS**；5 個 selftests 全符合期望（full CF12 過；truncated/partial/loser-wins CF01/empty CF10 不過）。
- CF-12：conflicts winner_terms=`["凍結設計基線"]`、winner_concept_ids=`["C11-7d50c20a9ff0"]`；regression winner_def_supplement 為凍結設計基線定義；BASELINE line 348 與 traceability line 317 皆綁 `C11-7d50c20a9ff0|PACK40:61`。R6-03 已修好。

### 2.6 可讀本體、traceability、章節（d）
- BASELINE-V1.1.md：517 lines；304 concept-table rows、304 distinct C11 ids；587 個 bracket citations 全部 id 存在、locator 與 registry 完全一致、digest 全為 `v1:sha256:7394...12f5`；304 ids 全出現於正文。
- 章節：304/304 在對應 category 章；trace_chapter 0 mismatch；`完整 21 條衝突見 §9` cross-ref 正確。
- traceability-matrix：345 rows（CONCEPT 304／CONFLICT 21／MATRIX_CELL 20）；304 concepts distinct、全 IN_BODY、location 與章一致；21 conflict keys 全 COVERED；20 matrix combos 全 COVERED。
- **但** matrix citation 語意不實（R7-03），且 locator clause support 漏洞（R7-04），故 d FAIL。

### 2.7 漂移執法（f）
- 官方 `evidence/drift-enforcement.json` 重跑：34/34 PASS（31 bad 全 blocked、3 good 全 allowed）；baseline lint allowed=true/violations=0；provenance trace 檔案存在且 sha 與 evidence 一致；five numbers 全 0（重算 10 個 norm 文件）。
- R6-07 指定的 breakdown：重複 occurrence（`Cedar 已撤回；Cedar 是現行政策引擎。`）與 known-CF malicious rows（`| CF-01 |...| Hindsight...|`、`| CF-02 |...|`）均 blocked。
- **但** 四個對比否定注入 allowed=true（R7-01）；且 `Cedar 已砍出、OPA 延後，兩者都不是現行執法面。` 被誤擋（false positive）。f FAIL。

### 2.8 locator／D 三查／stale／deep raw digest（g）
- `08_name_dynamics.py` 原名規則重跑：304/304 trace_ok、304/304 name continuity；raw file exists/sha/line/snippet 重算 304/304；4 個 negative controls（TITLE-ONLY／NAME-ONLY／INCIDENTAL／PAIN-POINT）全 rejected。
- 獨立「所有逗號/分號 material clause」重算發現 R7-04 兩例：`施工控制投影` 的「二者須分離」在 cited line（21492）之外、實際在 line 21494；`私有記憶` 的「屬個體範圍／進入公共記憶池」不在 cited line 4787。
- 章節 cross-ref 0 mismatch；stale-number scan（4 patterns、11 files）0 hits。
- D 三查：候選交付的 47 個 SWNF JSON objects（本席寫入前；本席 verdict 另具 claim_ceiling）全有 `claim_ceiling=TEST_ENV_ONLY`、無 forbidden claim；denominator（L0 7,190／L1 6,918／v1 173,554／v1.1 304／conflicts 21／threshold 18）與 boundary hash（v1 pack＋source tree）均成立。
- deep raw SHA-256：`state/deep-extraction.tsv` = `37c3ed...6f24`（114,599 rows，tier/polarity counts 全 match）；`state/dynamics-semantics.tsv` = `8f8eb4...b725`（2,661 rows，2,555/78/28）；`hash_algorithm=raw-file-bytes-sha256`；TH-15 已改指存在之 `evidence/checker-v11.json`（R6-11 修好）。
- `provenance-v1.1.json` 2/25 script hash/bytes 過期（R7-05）。g FAIL。

### 2.9 盲答與衝突答案計分（e）
- `state/blind-answer-raw-v11.md` 14 題全答、0 表態 UNKNOWN、0 missing keyword；無 C11/evidence/state 痕跡，答案可由 BASELINE 正文找到依據（表格+CEL、FTS5、無 LOOP 上限、三對象、第二席 checker、WO 欄位等）。
- 衝突 21/21 內容計分 PASS、selftests 5/5 PASS。e PASS。

### 2.10 consumer／kernel alignment（h 的一部分）
- consumer review request 182 rows；response 182 judgments 全 true 且有 bespoke rationale；request 無 declared_consumers；evidence 182/182 一致；frame 為 category==target 且 consumer 含 target 的角色所有概念。
- kernel review request 96 rows；response 58 true／38 false；registry 最終 58 個 K-* consumer links 與 58 個 true judgments 逐對完全一致（無多無少）。
- 但這 182/96 的 review 未覆蓋 `contract-mapping`/`contract-matrix` 以 keyword 命中的 28/54/41/41 concepts；`reason_trace_ok` 無語意驗證，故 R7-03 仍成立。

### 2.11 threshold 18／namespace 8／residual／interface／governance
- threshold 18 rows、id unique、dispositions 合計 18；配額/百分比（TH-01/09/13/16 等）已 supersede/record-only，品質門保留；**TH-07 缺證據**（R7-06）。
- namespace：v1 8 個 namespace（SWOF-SWNMF 3 rows）與 v1.1 304 分佈核對 DB；v1.1 實際 7 個（SWOF-SWNMF 0 adopted），無第九個；namespace_outside_eight=0。
- residual：4 entries（R-T3-01/02/04/05B）全 PROPOSED、required fields 與 four_fields 完整；R-T3-01 已帶四欄未關閉；R-T3-05 CLOSED；R6-10 已修好。
- interfaces（T1/T2/S3/FLYWHEEL）與 governance（VERSION-GOVERNANCE、CHANGE-CLASSIFICATION、FLYWHEEL-INTERFACE、DISCUSSION-DRAFT-NO-STANDING）存在且內容齊；interface face IDs 全可解析。

## 3. R5／R6 先前 finding 回歸

| 先前 finding | 本席重核 |
|---|---|
| R5-01 記憶→Agent Memory | 已修：map C-d1667e36eda7→C11-28ec5e03daee |
| R5-02 checker unreferenced/deletion/preposed | 已修：17/17＋自加變異全抓，full 0 violations |
| R5-03 drift 前後置 decoy | 原案例已擋；但對比否定新 bypass（R7-01）→ f 仍 FAIL |
| R5-04 conflict content scoring | 已修：21/21＋5/5 selftests |
| R5-05 locator name-only/incidental | 五個指定 row 已修；general gate 仍有短逗號 clause 漏洞（R7-04） |
| R5-06 trace_chapter／§9 cross-ref | 已修：0 mismatch |
| R5-07 stale 195/11/91 | 已修：stale scan 0 hits |
| R5-08 alias norm duplicate | 已修：88 rows、0 norm duplicate、0 canonical-self |
| R6-01 提取升級基線 | 已修：凍結版本/雙物件之一，PACK40:61-64 支持 |
| R6-02 人格核引擎 | 已修：保留十二角未實作 L 軸、ASCE-7A 負責、AURORA 條件式 |
| R6-03 CF-12 winner | 已修：conflicts/regression/BASELINE §9/traceability 全綁 C11-7d50c20a9ff0 PACK40:61 |
| R6-04 promoted map／legacy scan | 已修：3 rows PROMOTED、293 legacy 0 mismatch、rule-scan 有 check |
| R6-05 canonical-self alias | 已修機械面：88 真別名、0 canonical-self；但 R7-02 alias 語意 false |
| R6-06 §2／version governance citation | 已修：§2 改引 C11-8f38；version governance 引 Owner line22，line16 對應討論稿無位 |
| R6-07 repeat/known-CF drift | 機制主體修好（重複/known-CF 全 blocked、34/34）；但 R7-01 bypass → f 未過 |
| R6-08 reason-target guard | 已修：兩列 reason 改為禁止 blind retry，final target guard 0 failures |
| R6-09 consumer/kernel alignment | 部分修：word-boundary 與 182/58 review 已補；matrix keyword 假對位仍在（R7-03）→ h 未過 |
| R6-10 R-T3-01 residual | 已修：v1.1 ledger 帶 PROPOSED＋四欄，note 不誤稱關閉 |
| R6-11 deep raw digest／TH-15 | 已修：deep raw SHA 全 match、TH-15 指向存在之 checker-v11.json |
| R6-12 locator all-clause support | 五個指定 row 已修；短逗號 clause 仍未逐條驗（R7-04）→ d/g 未過 |

## 4. Findings 摘要（完整機器可讀版見 review-findings.tsv / VERDICT.json）

### R7-01 HIGH — f — drift 對比否定 bypass
- 實測 `scripts/09_drift_enforcement.py` check_text（lines 96-115），有效 citation 下：
  `不是 OPA 而是 Cedar 是現行政策引擎。`／`禁止 OPA 改用 Cedar 是現行政策引擎。`／`不採用 OPA 而是 Cedar 是現行政策引擎。`／`無須理會 OPA 而是 Cedar 是現行政策引擎。` 全為 `allowed=true, violations=[]`。
- 根因：`negated()` 把同一 punctuation clause 中 term 前 30 字內任何否定 regex 當成對後面 loser term 的否定，未在 `而是/而/改用` 切斷、未綁定修飾對象；`CLAUSE_BREAKS` 無對比連接詞。官方 suite 缺此類。另 `Cedar 已砍出、OPA 延後，兩者都不是現行執法面。` 被誤擋（砍出/延後未入 negation regex）。
- 必要修補：term-scoped negation、contrastive boundaries、新增 bad injections 與 negated-good controls，重跑全套。

### R7-02 HIGH — b/c — 兩個 KEEP 概念被 false-synonym merge
- `state/curation-decisions.tsv:443`：C-653ed4e15ef2 `Memory/RAG 污染`，agent **KEEP**（`CORE_MEMORY_SECURITY — 定義外部文本被當 instruction／truth 的污染風險與 taint／fallback 控制`）→ `MERGE_INTO` C11-82f065a1d302 `Memory Poisoning`。v1 source `L0-000359:13989`：`external text 被當 instruction/truth | taint + direct source fallback`。map line 7602、alias line 18 `TRUE_ALIAS_SEALED`；target definition（registry line 115）只有 generic memory pollution / provenance / ACL / candidate promotion。304 全表檢索不到 external-text／instruction/truth／taint＋fallback。
- `state/curation-decisions.tsv:635`：C-8e521a637f4f `唯讀投影`，agent **KEEP**（`CORE_CONCEPT：給出唯讀投影的並行邊界與施工資格限制`）→ `MERGE_INTO` C11-807cde4f6787 `Read-Only Projection`。v1 source `L0-000385:14368`：可與無關 Source 修補並行；未完成 Source Binding 不得取得正式施工資格。map line 2213、alias line 75 `TRUE_ALIAS_SEALED`；target definition（line 152）只有 SBB local lookup is read-only projection / NO registry writer。304 全表檢索不到 並行／parallel／Source Binding／施工資格。
- `scripts/04_curate_v11.py:277-296` 把這些列為 `MANUAL_TRUE_SYNONYMS`。這不是拼寫變體，而是不同設計語意被當別名封存；`misdisposition_found=2`。
- 同型待審：`C-dbbc3bea8d19 retry_policy`（KEEP，only idempotent/rollback）→ C11-29b0f7442000 `Retry Policy`（map line 5078）；以及其餘 KEEP→MERGE overrides。

### R7-03 HIGH — d/h — 20 格 matrix 仍非語意對位
- `scripts/07_contract_alignment.py:77-99`：matrix hits 只由 `matched_kws(r,kws)` 與 `has_consumer(r,c)` 產生；`reason_trace_ok=bool(rationale and source_ref and hits and not fallback_used)`，不看語意。
- 實例（contract-matrix-v1.1.tsv / BASELINE §8.2）：
  - K-EFFECT-RECONCILIATION::PAVE DIRECT：ERC 四態／TASK_DONE≠ERC／UNKNOWN／分母凍結 → 六個 citation 全是 Release/readback/rollback 類（Artifact Overclaim、Publisher/Release Authority、Release Decision、Release Gate、Release Readiness、Provider Currentness Rule），無一提及 ERC／TASK_DONE／分母凍結／缺陷字典序。
  - K-PERMIT-INTERCEPTION::LAFE DIRECT：lease/Grant 驗證／無 ExecutionGrant 不得施工 → citations 是 LAFE、Shared/Fleet、Automatic Self-promotion、Gate 後投影、Owner 接受、PromotionDecision；無一提及 lease/Grant，真正 Grant/Delegation Grant 不在列。
  - K-DELEGATION-DECAY::CAME N/A：「記憶不派生權限」→ 第一 citation `六維語意傳輸記憶協議` 定義明載「權限裁決」，反而矛盾；其餘由中文 `授權`（License）、lease violation、未授權外送誤觸。
  - K-DELEGATION-DECAY::SPFR PARTIAL：`記憶投影` 因「技能綁定」、`禁入殘餘` 因「未授權」進入，與 lease_digest 無關。
- `contract-mapping` 仍把 `License / Provenance` 因中文 `授權` 放入 K-DELEGATION-DECAY；word-boundary 只解英文 lease/release，未解中文多義與 generic keyword。
- `evidence/consumer-alignment.json:25-30` 報 `reason_trace_ok=true`、traceability 20 格全 COVERED，但 182/58 independent review 未覆蓋這些 keyword hits。

### R7-04 MEDIUM — d/g — 短逗號 clause locator 漏洞
- `scripts/08_name_dynamics.py:84-89`：先以 `[；;。]` split，只有去名後整段 >35 字才 comma split；短定義被視為單一 clause，任何 token 重疊即 full support。
- C11-bc76d56260f9 `施工控制投影` 引 `L0-000354:21492`；raw line 只說 Predev 是施工前工程真值／輸入、ECP 是施工控制投影；definition 的「二者須分離」在 line 21494（未引）。去名後 29 字不切 comma，回報 `DEFINITION_OVERLAP_ALL_CLAUSES`。
- C11-9e30a8d88a03 `私有記憶` 引 `L0-000275:4787`；raw line 僅「不應預設共享」；definition 多「屬個體範圍」與「或進入公共記憶池」，只因「共享」重複而過。
- `evidence/name-dynamics.json` 304/304 與 `locator-regression.json` 0 failed 對 R6-12「every material clause」過度宣稱。

### R7-05 MEDIUM — g/h — provenance script hash 過期
- `provenance-v1.1.json` generated_at_utc `2026-12-28T21:07:32Z`：
  - lines 65-68 `14b_grade_blind_answer.py` 記 sha `4ad59cbe...`／3,676 bytes；實際 `c5efd07f...`／3,791 bytes。
  - lines 81-84 `19_reports.py` 記 sha `e1e08fcf...`／21,921 bytes；實際 `82a24339...`／22,275 bytes。
- 23/25 match、2/25 mismatch；兩檔在 provenance 後才被改（05:11 vs 05:07 本地）。需凍結 script 後重產 provenance。

### R7-06 MEDIUM — h/g — TH-07 seal 收據不存在
- `threshold-table-v1.1.tsv:8` TH-07 final_rule「本票已做一次本地 bare 讀回＋還原演練」，evidence `seal/readback-receipt.json; seal/restore-drill-receipt.json`；本票目錄無 `seal/`，兩檔皆不存在（只有前一 baseline-v1/seal）。
- `evidence/source-acl.json:39` 與 `residual-ledger-v1.1.json:142` 也寫已做 v1.1 local bare readback。PLAN 的 N12 封存／讀回／還原在 N11 本席複核之後；現階段應 PENDING/UNKNOWN，不應寫成已完成。

## 5. 產物與邊界
- 本席只覆寫本目錄三個檔案：`SECOND-SEAT-REVIEW.md`、`VERDICT.json`、`review-findings.tsv`。
- 未修改 baseline-v1、baseline-v1.1、evidence、scripts、state、governance、interfaces、drift 或任何其他檔案；未對外發布、未花費、未觸碰憑證。
- `claim_ceiling=TEST_ENV_ONLY`；`host_authenticity_verified=false`；`production_release=false`。

## 6. 放行前必要條件
見 `VERDICT.json` 的 `conditions`：先修 R7-01～R7-06（尤其 drift 對比否定、false-synonym merge、20 格 matrix 語意引用、locator comma clause gate、provenance hash、TH-07 seal 狀態），重建所有受影響證據，再請 fresh 唯讀第二席複核；在此之前不得呈報 Owner 接受或宣稱過門。
