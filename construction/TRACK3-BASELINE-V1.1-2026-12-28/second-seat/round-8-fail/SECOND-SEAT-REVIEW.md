# SECOND-SEAT REVIEW — SWNF Track3 baseline-v1.1 (round-8-final)

> `review_mode=fresh_read_only`｜`claim_ceiling=TEST_ENV_ONLY`｜`round=round-8-final`  
> **VERDICT: FAIL (`pass=false`)**。本候選不得呈報 Owner 接受。  
> 本席只讀取檔案並在記憶體內重算；未執行任何會寫 evidence/state/baseline 的腳本，未修改既有檔案。本席只新增 `second-seat/SECOND-SEAT-REVIEW.md`、`second-seat/VERDICT.json`、`second-seat/review-findings.tsv`。

## 1. 必須過門 (a)–(h) 結論

| must-pass | 判定 | 本席獨立重算／檢查結果 |
|---|---|---|
| (a) checker 變異鑑別力 | **PASS** | 以現行 `state/semantic-reference.json`（306 concepts）重跑 `checker_v11` 記憶體內檢查：base 306 rows、0 violations；`mutation_suite` **17/17 caught**（consumer swap、loser variant、definition swap、synonym duplicate、old wording/preposed decoy、delete row、unreferenced row）；另加 pure unreferenced row、delete row、preposed decoy、contrastive definition 測試均被抓。 |
| (b) 分層誤處置率 | **PASS** | 由 `state/sample-decisions.jsonl` 與 `state/review-batches/*-verdict.tsv` 交叉重算：core 94 n／90 effective／23 mis（25.56%），winners 31／26／14（53.85%），stratified 200／186／114（61.29%），provenance enriched 120／117／15（12.82%）；盲抽收養總體 325／302／151（50.00%），>`5%` 整批退回成立。file disposition 110／110／0，loser negative tests 40 effective／0。v1.1 306 條逐條檢視，無確認誤處置。 |
| (c) 變體殘留 | **FAIL (R8-02)** | aliases table 85 data rows（+header），`alias_norm` 重複 0、canonical-self 0、多目標 0；map 173,554 rows、bad actions 0、bad targets 0、legacy mismatch 0；agent KEEP dropped 0；但 `interfaces/S3.md:12` 仍寫 **304 有效收養**，與現行 306 不一致。 |
| (d) 追溯覆蓋 | **PASS** | BASELINE 306 concept-table rows／306 unique C11 ids，章節分佈 43/59/43/23/16/32/68/22；347 traceability rows（306 CONCEPT + 21 CONFLICT + 20 MATRIX_CELL），全部 IN_BODY/COVERED，locator/version digest 正確；21 conflict rows 全在 §9；20 matrix rows 全在 §8.2；`chapter-consistency` 0 mismatch；306/306 locator 語意 gate 通過（6 個 negative controls 全拒，含短逗號 clause）。20 格獨立語意審查 20/20 且本席逐格核對 cited definitions 皆蘊含 rationale。 |
| (e) 矛盾掃描＋盲答 | **PASS** | 21 conflicts 全 RESOLVED、0 unresolved；由 BASELINE §9 渲染表格重算 required-term 內容評分 **21/21**、winner IDs 全映射至 adopted concepts、no loser hits；5/5 negative selftests 一致。`state/blind-answer-raw-v13.md` 解析得 14 題全答、**14/14 PASS、0 UNKNOWN**，本席逐題閱讀內容亦與 BASELINE 一致。 |
| (f) 漂移執法 | **FAIL (R8-01)** | 官方注入套件實際為 **39/39**（evidence: 35 BAD + 4 GOOD；非請求文字所寫 36 BAD/3 GOOD）、baseline lint 0、五數 0、provenance trace 落盤且 digest 相符。但 `negated()` 仍未把否定綁到被匹配的 loser term；本席另測 5 個同類對比／例外句型被錯誤放行（見 R8-01）。 |
| (g) D 三查＋全表規則＋定位回歸 | **PASS** | 法位標記 54 個 SWNF JSON 全有 `TEST_ENV_ONLY`、0 forbidden claims；denominator L0 7,190／L1 6,918／v1 173,554／v1.1 306／conflicts 21／thresholds 18；v1 pack digest 重算 `sha256:739405603b835538a87647b9bafab5b027e8522b59e428a4de769189879a12f5` 完全不變，16 files manifest 全 match；source tree 5,985 files 逐檔 SHA-256 0 mismatch、757,694,770 bytes、933 dirs 全存在、tree digest `sha256:9d5201473d62d5a556c7d5fe83b93d709e0b18437af8dd19203746febeec5adb`；deep-extraction 114,599 rows 與兩 raw-file SHA-256 全 match；locator 306/306；provenance 26/26 script hash/bytes match 且 script mtime 早於 provenance；stale-number-scan 對其已列 pattern 為 0（但 S3 的 304 未被 pattern 捕捉，列於 R8-02）。 |
| (h) 第二席 verdict／治理／interface | **FAIL (R8-02, R8-03)** | threshold 18、TH-07 PENDING_POST_SECOND_SEAT、namespace 8（registry count 與 carryover 完全一致）、residual 4 筆必要欄位齊、version governance／interfaces／drift 均在；v1 bytes／source／ACL 未變。但 (1) `interfaces/S3.md` 有效收養數仍是 304；(2) kernel independent-alignment request 有 4 列與現行 registry definition/category 不一致，卻被 `07` 信任並報 58/58；(3) 本席 verdict 為 FAIL。 |

## 2. Round-7 findings 修補核實

- **R7-01（drift contrastive negation）— 部分修補，未完全關閉。** 原本四個例子（`而是`／`改用`／`而是`／`而是`）與 `Cedar 已砍出、OPA 延後，兩者都不是現行執法面。` 現在通過官方 39/39；但 `negated()` 仍以「同 clause 前 30 字內出現否定詞」判定，且只對有限 connector 清單切界，沒有 term-scope binding。本席 read-only 執行 `09_drift_enforcement.py` 的 `check_text` 得到 5 個 asserted-Cedar 句子被 allowed（詳 R8-01）。另有 coordinated negation 好句被誤擋，證明不是完整作用域修正。官方 evidence 實際是 35 BAD + 4 GOOD，非請求書寫的 36 BAD + 3 GOOD。
- **R7-02（false synonyms + KEEP→MERGE clause preservation）— 已修。** `Memory/RAG 污染`（C11-24707e13abe6，L0-000359:13989）與 `唯讀投影`（C11-948306bacc5e，L0-000385:14368）恢復為獨立 `KEEP_ADOPT`，原 false alias 已移除；兩者定義完整保留 v1 來源語意（external text/instruction/truth、taint/direct source fallback；並行、Source Binding、施工資格限制）。其餘 4 個 KEEP→MERGE（audit sidecar→Audit Sidecars、owner / checker→Owner/Checker、idempotency_key→Idempotency Key、retry_policy→Retry Policy）逐 clause 對 raw source 核對，target definition 與 supporting_locators（1/1/2/1 行，全部 hash/snippet 通過）已保留來源 clause。`curation-decisions.tsv` 1098 列與 map action/target 100% 一致。
- **R7-03（20-cell matrix semantic evidence）— 已修。** 20 格全部使用人工 curated `MATRIX_CELL_CONCEPTS`；`MATRIX_CELL_RATIONALE` 均改寫為 cited concepts 可蘊含的內容，v1 rationale 保留在 `source_rationale_v1`（與 v1 matrix 20/20 完全一致）。`reason_trace_ok` 同時檢查 support terms 與 `state/matrix-alignment-independent-review.json` 的 20/20 entailment。本席逐格核對 84 個 cited definitions 與 20 條 rationale，未發現 keyword-hit 假對位；status 分佈 DIRECT 9／PARTIAL 8／N/A 3。
- **R7-04（locator short comma clauses）— 已修。** `08_name_dynamics.py` 已一律按 `；;。，,|而是|但是|然而|並且|而且` 切 clause，並聯合 primary + supporting_locators 驗證。本席獨立重算 **306/306**；6 個 negative controls 全拒。`C11-bc76d56260f9` 施工控制投影已重錨 `L0-000354:21492-21494`（含「二者不能合併」）；`C11-9e30a8d88a03` 私有記憶已縮回 `L0-000275:4787` 可支持的「私有記憶不應預設共享」。
- **R7-05（provenance 過時）— 已修。** 現行 `baseline-v1.1/provenance-v1.1.json` 對 scripts/ 全部 26 個 `.py` 逐檔重算 sha256/bytes，26/26 完全一致；最新 script mtime 2026-12-28T22:34:33Z 早於 provenance 2026-12-28T22:34:54Z。`run_all.py` 與其他 scripts 均列入。
- **R7-06（TH-07 過度宣稱）— 已修。** `threshold-table-v1.1.tsv` TH-07 為 `PENDING_POST_SECOND_SEAT`，final_rule 明示第二席過門後才執行、不宣稱完成；`evidence/threshold-review.json` PENDING count=1；`evidence/source-acl.json` 與 `evidence/residual-ledger-v1.1.json` 的 R-T3-05B compensation 均寫 PENDING；根目錄無 `seal/`，不存在偽造 receipt。

## 3. 獨立重算明細（摘要）

### 3.1 Immutable baseline-v1 與源礦

- `baseline-v1`：16 檔逐檔 SHA-256／bytes 全 match manifest；重算 pack digest = `sha256:739405603b835538a87647b9bafab5b027e8522b59e428a4de769189879a12f5`（與 expected 相同）；manifest sha = `522484a20ca53c2e00b70c6ac945d363432a3b171ff1dc5aa0b1e51f77581041`。
- 源礦：`SOURCE-ARCHIVE-MANIFEST.json` 5,985 files 全部可讀並重算，0 mismatch、總 bytes 757,694,770；933 dirs 全存在；tree digest = `sha256:9d5201473d62d5a556c7d5fe83b93d709e0b18437af8dd19203746febeec5adb`。`icacls` root 與 child 皆有 `Authenticated Users:(OI)(CI)(DENY)(DE,WD,AD,WEA,DC,WA)` 且保留 read ACE；本席未做任何寫入 probe，以免觸碰源礦。

### 3.2 306 收養／85 別名／173,554 map

- registry：306 rows／306 unique IDs／306 unique canonical names；category PAVE 43、IOEL 59、CAME 43、SPFR 23、LAFE 16、KERNEL 32、GOVERNANCE 68、CROSS_CUTTING 22；status ADOPT_UPGRADED 276／CONFLICT_RESOLVED 30。
- alias：85 rows；canonical target 全部存在；`alias_norm` 重複 0；canonical-self 0；multi-target 0；78 個有 `source_v1_id` 的 alias 全部對應 target 的 legacy v1 id，7 個新概念 alias 的 source_v1 空白。
- map：173,554 rows，與 v1 `concepts-v1.tsv` 173,554 IDs 完全 set-equal、v1 name 0 mismatch；actions：KEEP_ADOPT 292、MERGE_INTO 70、DOWNGRADE_TO_PROVENANCE_ONLY 736、PROMOTED_TO_ADOPTED 3、RETAIN_AS_PROVENANCE_ONLY 172,411、其他 RETAIN_AS_* 42（SUPERSEDED_BY 24、DEFER_TRIGGER 5、REJECT_ARCHIVE 4、MERGE_INTO 9）；bad action 0、bad target 0、downgrade non-empty target 0、legacy mismatch 0；curation-decisions 1098 列與 map action/target 0 mismatch。
- 306 條 v1.1 定義逐條閱讀（由 PAVE/IOEL/CAME/SPFR/LAFE/KERNEL/GOVERNANCE/CROSS_CUTTING 全列印檢查），無確認誤處置；`misdisposition_found=0`。

### 3.3 衝突、盲答、matrix、locator、D/rule-scan

- 衝突：21 unique，全部 RESOLVED；regression JSON/TSV 21/21 PASS；本席直接從 BASELINE §9 渲染表格抽取 21 個 actual answer，按 `conflict-regression-v1.1.json` 的 required terms 重算 21/21，winner concept IDs 全存在於 registry，loser hits 0；`conflict-answer-scoring-selftest.json` 5/5。搜尋方法：10 個 topic queries、164,851 normalized groups、2,765 candidate groups、28 polarity hits、5 新 conflicts（CF-17..21），未宣稱找全。
- 盲答：raw v13 解析 14 題，逐題內容與 rubric 核對，14/14、0 UNKNOWN。
- matrix：20 rows；9 DIRECT／8 PARTIAL／3 N/A；20/20 `independent_review_present=true`、`independent_entails=true`、`reason_trace_ok=True`；matrix review request 20 rows 且 definitions 全等於現行 registry；本席人工檢查 20 格 rationale entailment 皆可接受。
- locator：306/306 check（exists、raw sha256、line range、snippet sha/exact、primary+supporting clause overlap）；支持 locator 4 rows（Audit Sidecars 1、Idempotency Key 1、Owner/Checker 1、Retry Policy 2）全 match；6 negative controls 全拒。
- D/rule：54 個 SWNF JSON 全有唯一 `claim_ceiling=TEST_ENV_ONLY`、0 forbidden claims；`D-selfchecks-v1.1.json` 與 evidence 檔案一致；rule-scan 上述所有 0 違規／唯一 threshold 18／21 衝突全解決／20 matrix reason-trace 全過／chapter 0 mismatch／crossref 0 mismatch；stale-number-scan 已列 patterns 0 hits（但見 R8-02）。

### 3.4 漂移證據本身

- `evidence/drift-enforcement.json`：39 injections（**35 BAD + 4 GOOD**）、39/39 pass、all_bad_blocked=true、good_controls_allowed=true、baseline_lint allowed=true (0 violations)、five numbers 全 0、provenance trace 1 record 且 SHA-256 與 evidence 一致；trace record 的 text digest 與 GOOD-PROVENANCE 測試文字重算相符。官方證據本身一致，唯一問題是 gate 的語意覆蓋仍不完整（R8-01）。

### 3.5 Deep extraction / provenance / ACL / residual / governance

- deep extraction：canonical 2,309 + near-dup 76 = 2,385 檔、bytes 352,165,025；`state/deep-extraction.tsv` 114,599 rows，tier 5,657/28,361/80,548/33，raw SHA-256 `37c3...6f24` 與 evidence 一致；`dynamics-semantics.tsv` 2,661 rows（preserved 2,555／flagged 78／guardrail 28），raw SHA-256 `8f8e...b725` 與 evidence 一致；`semantic-conversions-v1.1.tsv` 106 rows（78+28），quote SHA 0 mismatch。
- provenance：`provenance-v1.1.json` 26 script hashes/bytes 全 match；v1/source digests 一致；D 三查全 pass。
- ACL/residual：現場 `icacls` 與 `evidence/source-acl.json` 相符；residual-ledger-v1.1 4 entries 均有全部 26 required fields，全部 PROPOSED、compensation_verified true 但補償文字明示 v1.1 seal PENDING；舊 v1 ledger additive `v11_sync` 存在，R-T3-01 仍 PENDING_SECOND_SEAT，R-T3-05 CLOSED_ACL_LANDED。
- threshold/governance：18 unique thresholds；TH-07 PENDING；namespace carryover 8 且 registry counts 與之完全一致（SWNF 186、SWOF-GENIE 40、SWOF-TECH 27、SWOF-PLAN 6、SWOF-TCA 4、SWOF-ASCE 8、SWOF-SWNMF 0、BASELINE-ADJUDICATION 35）；version governance 與 interface register 均在。

## 4. Findings（詳見 `review-findings.tsv` 與 `VERDICT.json`）

1. **R8-01 — HIGH — must_pass f — FAIL**：`scripts/09_drift_enforcement.py` 的 `negated()` (lines 96-120) 仍會讓同 clause 的前置否定越權豁免後面的 asserted loser，當中間出現未列入 con regex 的對比／例外詞（只有／除非／除了／僅／隨後）時，`不是 OPA 只有 Cedar 是現行政策引擎。` 等 5 句被 allowed=true。需把否定綁定到 matched term，加入 bad injections，並補 coordinated-negation good control。
2. **R8-02 — MEDIUM — must_pass c/h — FAIL**：`interfaces/S3.md:12` 仍寫 `concept-registry-v1.1.tsv（304 有效收養）`，現行是 306；`stale-number-scan` 未涵蓋 304，因此 0-hit 未能阻止此 stale count。
3. **R8-03 — MEDIUM — must_pass h — FAIL**：`state/kernel-alignment-review-request.json` 有 4 列不是現行 registry 快照（2 個 definition、2 個 category；其中 3 列在獨立 review 中為 true link），`scripts/07_contract_alignment.py:266-280` 直接信任舊 request/output 而 reports 58/58。需重建 request、重取 independent judgments 並重跑 consumer-alignment。

## 5. 非阻斷觀察（已核實，未單獨列為 finding）

- REVIEW-REQUEST 寫「36 bad 全擋、3 good 放行」，但 `evidence/drift-enforcement.json` 與實際 injection list 為 **35 BAD + 4 GOOD**（總數仍 39/39）；請修正敘述。
- `baseline-v1.1/BASELINE-MANIFEST.json`、`PACK-DIGEST.json`、`VERSION.json` 目前不存在，`provenance-v1.1.json` 的 L4 與 `interfaces/S3.md:8-9` 指向該未來 manifest；依 `run_all.py` 與 PLAN，這是 N12 post-second-seat finalize 的 forward artifact。本席不把它另列為 fail，但任何未來 pass 後都必須真正生成並重驗 L4/接口引用；現階段不得把它當成已存在證據。
- `evidence/cost-ledger.json` 是早期 round snapshot（wall clock 2,787s）；cost 不是 must-pass (a)–(h)，本席僅記錄其非最終值，不以此單獨退回。

## 6. 條件

1. 以 `pass=false` 退回 round-8；不得呈報 Owner 接受；`claim_ceiling=TEST_ENV_ONLY`、`host_authenticity_verified=false`、`production_release=false`。
2. 修 R8-01：把 negated() 改為 term-scope 判定（或等價 parser），補 BAD：`不是 OPA 只有 Cedar…`、`不採用 OPA 除非 Cedar…`、`禁止 OPA 除了 Cedar…`、`不採用 OPA 僅 Cedar…`、`撤回 OPA 隨後 Cedar…`，補 GOOD：`Cedar 與 OPA 都不是現行執法面。`；重跑 39+ injections、baseline lint、五數、provenance trace、rule-scan。
3. 修 R8-02：將 `interfaces/S3.md:12` 的 304 改為 306；擴充 stale-number/consistency scan 至現行有效收養與 alias 數字；重跑 stale-number-scan、rule-scan、D selfchecks。
4. 修 R8-03：由現行 registry 重建 `state/kernel-alignment-review-request.json`，至少重審 4 個變更列（建議全 96），更新 `state/kernel-alignment-independent-review.json`，重跑 `07_contract_alignment.py` 對應的 read-only 重算並確認 58 條 kernel links 與現行 definitions/categories 一致。
5. 所有 script 凍結後重跑受影響 evidence，最後重生 `baseline-v1.1/provenance-v1.1.json` 並確認 26 script hashes/bytes 全 match；重跑 D 三查，確認 baseline-v1 bytes/pack digest 與源礦 tree digest 不變。
6. 修補後請 fresh read-only 第二席重審；TH-07 在通過前保持 PENDING_POST_SECOND_SEAT，不得先宣稱封存讀回／還原完成。
