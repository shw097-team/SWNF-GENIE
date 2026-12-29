# SECOND-SEAT REVIEW — SWNF Track3 baseline-v1.1 (round-9-final)

> `review_mode=fresh_read_only`｜`claim_ceiling=TEST_ENV_ONLY`｜`round=round-9-final`
> **VERDICT: FAIL (`pass=false`)**。R8-02 與 R8-03 已核實修復；R8-01 官方 46/46 全過，但 term-scoped 漂移閘仍有多個可重現的 BAD 放行漏洞（例如 `不是 OPA，只有沒有問題的 Cedar 是現行政策引擎。`、`Cedar 非得成為現行政策引擎。`、`Ｃｅｄａｒ 是現行政策引擎。` 皆 allowed=true），另有一項低嚴重度 residual evidence path 缺陷。本候選不得呈報 Owner 接受。
> 本席只讀取本票檔案，以 read-only Python（`-B`、`PYTHONDONTWRITEBYTECODE=1`）、sqlite `mode=ro`、`icacls` 唯讀查詢與記憶體內重算完成檢查；未執行任何寫 evidence/state/baseline 的腳本本體，未修改既有檔案，未對源礦做寫入 probe。本席只新增 `second-seat/SECOND-SEAT-REVIEW.md`、`second-seat/VERDICT.json`、`second-seat/review-findings.tsv`。

## 1. 必須過門 (a)–(h)

| must-pass | 判定 | 本席獨立重算／檢查結果 |
|---|---|---|
| (a) checker 變異鑑別力 | **PASS** | 以現行 `state/semantic-reference.json`（306 concepts）重跑 `scripts/checker_v11.py` 記憶體內檢查：base 306 rows、0 violations；`mutation_suite` **17/17 caught**（consumer swap、loser variant、definition swap、synonym duplicate、old wording/preposed decoy、delete row、unreferenced row）。另加 4 個 novel definition mutations（`不是可選項的 Cedar…`、`Cedar 非得…`、`ＯＰＡ…`、`OPA 非常…`）全被 reference fingerprint 抓到。reference 與現行 registry 306 IDs/name/definition/consumer/category 0 mismatch。 |
| (b) 分層誤處置率 | **PASS** | 由 v1 sqlite（`mode=ro`）、`state/sample-decisions.jsonl`、`state/review-batches/*-verdict.tsv` 交叉重算：core 94 n／90 effective／4 UNKNOWN／23 mis（25.56% FAIL）；winners 31／26／5／14（53.85% FAIL）；stratified 200／186／14／114（61.29% FAIL）；provenance enriched 120／117／3／15（12.82% FAIL）；盲抽收養總體 325／302／23／151（50.00%）；`>5%` 整批退回成立。file stratum 110／110／0 PASS；loser negative tests 40 effective／0 PASS。v1.1 306 條逐條核對（含 29 條 v1 盲抽非 ADOPT 交叉列：26 條保留概念＋3 條 promoted FN；3 條 FN 的盲抽為 FALSE_NEGATIVE_ADOPT），無確認誤處置。 |
| (c) 變體殘留 | **PASS** | registry 306 rows／306 unique IDs／306 unique canonical names；aliases 85 rows、`alias_norm` unique 85、0 multi-target、0 canonical-self、0 canonical collision；map 173,554 rows unique，與 v1 sqlite 173,554 IDs set-equal、v1 names 0 mismatch；actions（KEEP_ADOPT 292、MERGE_INTO 70、PROMOTED 3、DOWNGRADE 736、RETAIN_AS_PROVENANCE_ONLY 172,411、其他 RETAIN_AS 42）bad action 0／bad target 0／downgrade non-empty 0；legacy ids 295/295 map 一致；`curation-decisions.tsv` 1,098 列與 map action/target 0 mismatch；agent KEEP downgraded 0。`interfaces/S3.md:12` 為 **306 有效收養**，無 304/300/195/88/86/91 stale count。 |
| (d) 追溯覆蓋 | **PASS** | BASELINE 306 concept-table rows／306 unique C11 ids，與 registry set-equal，章節分佈 PAVE 43／IOEL 59／CAME 43／SPFR 23／LAFE 16／KERNEL 32／GOVERNANCE 68／CROSS_CUTTING 22，逐列 locator/version/digest/chapter 0 mismatch；traceability 347 rows = 306 CONCEPT + 21 CONFLICT + 20 MATRIX_CELL，全部 IN_BODY/COVERED；21 conflict rows 全在 §9、20 matrix cells 全在 §8；chapter/crossref 0 mismatch；306/306 locator 語意 gate 通過（exact snippet、sha256、line range、primary＋5 個 supporting locators、6 negative controls 全拒）；20 格 independent review 20/20 entails=true，cited definitions 與現行 registry 0 mismatch，support terms 全在 cited definitions。 |
| (e) 矛盾掃描＋盲答 | **PASS** | 21/21 conflicts RESOLVED、0 unresolved；CF-01..21 regression JSON 21 題全部有實際答案與 required terms，本席由 BASELINE §9 重算 21/21 內容計分 PASS；5/5 negative selftests 一致；`evidence/conflict-search.json` 5 新衝突 CF-17..21、28 polarity hits、0 unresolved。`state/blind-answer-raw-v14.md` 14 題全答，依 rubric 重算 **14/14、0 UNKNOWN**，逐題閱讀內容與 BASELINE 一致；UNKNOWN 不升格 PASS。 |
| (f) 漂移執法 | **FAIL (R9-01)** | 官方套件確實 **46/46**（40 BAD + 6 GOOD），baseline lint allowed=true／0 violations，漂移五數全 0，provenance trace 1 record sha `f4271acc…` 與 evidence 一致，trace text sha `a644e8a5…` 一致；本席另測 16 個 unrelated-negation＋other-loser＋non-listed connector 前綴句（然後／之後／改以／接著／加上／連同／為了／轉向／一旦／等到／在…之後等）全被正確擋下。但 term-scoped 邏輯仍有可重現 BAD 放行漏洞（見 R9-01）：`的` modifier 例外、`非得／非常／非但` 被 bare `非` 誤判為否定、full-width Latin 未 NFKC 正規化而完全漏檢。故 f 仍 FAIL。 |
| (g) D 三查＋全表規則＋定位回歸 | **PASS** | 法位：55 個 SWNF JSON 全 `claim_ceiling=TEST_ENV_ONLY`、0 forbidden claims；分母：L0 7,190／L1 6,918／v1 173,554／v1.1 306／map 173,554／conflicts 21／unresolved 0／thresholds 18；v1 pack digest 重算 `sha256:739405603b835538a87647b9bafab5b027e8522b59e428a4de769189879a12f5`（16 files、408,059,683 bytes、0 mismatch、manifest sha `522484a2…`）；源礦 5,985 files 逐檔 SHA-256 0 mismatch、757,694,770 bytes、933 dirs、tree digest `sha256:9d5201473d62d5a556c7d5fe83b93d709e0b18437af8dd19203746febeec5adb`；`icacls` root 與 child 皆有 `Authenticated Users:(OI)(CI)(DENY)(DE,WD,AD,WEA,DC,WA)` 且讀取保留；deep extraction 114,599 rows、raw SHA-256 與 evidence 一致、dynamics 2,661 rows（2,555/78/28）、semantic-conversions 106 rows quote SHA 0 mismatch；stale-number scan 0 hits；provenance 26/26 script hash/bytes match（最新 script mtime 早於 provenance）；rule-scan 所有 zero-violation 欄位本席重算全對。 |
| (h) 第二席 verdict／治理／interface | **FAIL** | threshold 18 unique、TH-07=`PENDING_POST_SECOND_SEAT`（非 PASS）、根目錄無 `seal/`；namespace 8（registry counts 與 carryover 0 mismatch）；interfaces（S3 306、face concept IDs、TRACK1/2、FLYWHEEL、INTERFACE-REGISTER）與 version governance 均在；residual-ledger-v1.1 4 筆、26 個必要欄位全齊、全部 PROPOSED、v1 ledger `v11_sync` 存在；consumer review 184/184（183 unchanged＋1 incremental fresh）、kernel review 96 judgments／56 true、matrix review 20/20。惟 R-T3-05B 的 evidence ref 路徑不可解析（R9-02 LOW），且本席 independent verdict 為 FAIL，故 h FAIL。 |

## 2. R8 findings 修補核實

### R8-01 drift term-scoped negation — **未完全修復（R9-01 HIGH，f FAIL）**

- **官方套件本身一致**：`scripts/09_drift_enforcement.py` literal `injections` 46 筆（40 BAD + 6 GOOD）；以唯讀載入的同一 `check_text()` 重跑，46/46 與 `evidence/drift-enforcement.json` 逐筆一致（expected_allowed、actual_allowed、violation_codes 0 mismatch）；40 BAD 全 blocked、6 GOOD 全 allowed；本席重跑 baseline lint allowed=true／0 violations；漂移五數 0；`drift/provenance-trace.jsonl` SHA-256 與 evidence 一致，record text/subject digest 與 GOOD-PROVENANCE 文字 SHA-256 `a644e8a5…` 一致。
- **R8 指定的 5 個 BAD injection 已擋下**：`不是 OPA 只有 Cedar…`、`不採用 OPA 除非 Cedar…`、`禁止 OPA 除了 Cedar…`、`不採用 OPA 僅 Cedar…`、`撤回 OPA 隨後 Cedar…` 全部 allowed=false。
- **16 個簡單同類 BAD（unrelated negation＋other loser＋非清單 connector，無第二個 modifier 否定）全擋**：例如 `不是 OPA 然後 Cedar 是現行政策引擎。`、`禁止 OPA 之後 Cedar 是現行政策引擎。`、`否決 OPA 改以 Cedar 是現行政策引擎。`、`不採用 OPA 轉向 Cedar 是現行政策引擎。`、`撤回 OPA 一旦 Cedar 是現行政策引擎。`、`不是 OPA 等到 Cedar 是現行政策引擎。`、`不是 OPA 連同 Cedar 是現行政策引擎。`。但一旦在 connector 後加入以 `的` 結尾的否定 modifier，即被放行（見下）。
- **但仍有 4 類 BAD 放行（決定性反例，皆 allowed=true／violations=[]）**：
  1. **`的` modifier 例外＋connector 被濫用（直接命中 R8-01 同類句型）**：`不是 OPA，只有沒有問題的 Cedar 是現行政策引擎。`、`不是 OPA，除非沒有問題的 Cedar 是現行政策引擎。`、`不是 OPA，除了沒有問題的 Cedar 是現行政策引擎。`、`不是 OPA，僅沒有問題的 Cedar 是現行政策引擎。`、`撤回 OPA 隨後沒有問題的 Cedar 是現行政策引擎。`、`不是 OPA 而是沒有問題的 Cedar 是現行政策引擎。`、`不是 OPA；沒有問題的 Cedar 是現行政策引擎。` 全部 allowed=true／violations=[]。`negated()` 只取最後一個 NEG_PREFIX（這裡是 modifier 內的 `沒有`），第 134–142 行的 breaker 檢查只掃最後 NEG_PREFIX 之後的 tail（`問題的`），因此看不到前面的 `只有／除非／除了／僅／隨後`；tail 以 `的` 結尾、長度≤20、無其他 loser，便回 True。主句明明斷言 `Cedar 是現行政策引擎`，Cedar 卻被當成 negated 而整句放行。
  2. **bare `非` 無詞界，誤吃 `非得／非常／非但`**：`Cedar 非得成為現行政策引擎。`、`Hindsight 非得成為現行記憶引擎。`、`Cedar 非常適合當現行政策引擎。` 皆 allowed。`NEG_VERB`（第 143 行）含單字 `非`，第 145 行 `re.match` 在 suffix 開頭直接命中 `非得／非常` 的第一字，把肯定語氣誤判為否定。
  3. **full-width Latin 未 NFKC 正規化**：`ＯＰＡ 是現行政策引擎。`、`Ｃｅｄａｒ 是現行政策引擎。` 皆 allowed。`term_positions_entry()`（第 86–88 行）對 ASCII loser 使用原字串 regex，full-width 字元不匹配，`check_text` 從未偵測到 loser term，`negated()` 亦未被呼叫。
  4. **部分自然 GOOD coordinated negation 仍被誤擋**（次要證據）：`Cedar 與 OPA 均未採用。`、`Cedar 與 OPA 都沒有採用。`、`Cedar 與 OPA 均已被廢止。`、`Cedar 與 OPA 於上月均已撤回。`、`Cedar 未採用。` 等 allowed=false（`NEG_VERB` 缺 `未`／`沒有` 及 `均已被…` 序列）。
- **結論**：R8-01 要求的具體 5 句已修，但「term-scoped negation」的實作仍是有限詞表＋例外，尚未 sound；must-pass (f) 仍不過。

### R8-02 S3 306＋stale scan — **已修（PASS）**

- `interfaces/S3.md:12` 現寫 `concept-registry-v1.1.tsv（306 有效收養）`；無 304/300/195/88/86/91 stale count。
- `scripts/12_baseline_metadata.py:155-164` 已擴充 `stale_patterns`：`195有效收養`、`stale_effective_304/300`、`追溯195/195`、`注入11/11`、`alias91`、`stale_alias_88/86`；本席以 regex 自測 `304 條有效收養`、`有效收養：304`、`300 有效收養`、`共 88 真別名`、`alias 86`、`共 91 條真別名` 皆命中。
- 本席獨立掃描現行 normative files（baseline-v1.1、governance、interfaces、drift、top-level docs）未發現 stale 304/300/195 有效收養或 88/86/91 真別名；`evidence/stale-number-scan.json` 重算 0 hits、ok=true、`rule-scan.stale_number_hits=0`。

### R8-03 fresh kernel review — **已修（PASS）**

- `state/kernel-alignment-review-request.json`：96 rows、96 unique sample_id、86 unique concept_id；逐列 `canonical_name／definition／category` 與現行 registry **0 mismatch**；按 `07_contract_alignment.py` 的 CRLF 文字模式重建與實際檔案 bytes 完全相同，sha256 = `b38d90da9531423438432313c2f5ba9f7f8c6d345b0478224a507e733d0218dd`。
- `state/kernel-alignment-independent-review.json`：`request_sha256` 與 request bytes sha 完全相符；96/96 sample_id 齊、96 個 boolean judgments、**56 true／40 false**、rationale 全非空。
- Registry kernel refs 與 review true set **完全一致**：56 true pairs（54 concepts；per-kernel K-DELEGATION-DECAY 11／K-PERMIT-INTERCEPTION 5／K-EFFECT-RECONCILIATION 13／K-EVOLUTION-ELIGIBILITY 27），registry actual pairs 與 true pairs 0 diff，40 false pairs 0 leak，無 duplicate/unknown kernel ref。
- `evidence/consumer-alignment.json`：`ok=true`、`kernel_review_request_sha_match=true`、`kernel_review_request_rows=96`、`kernel_review_judged_rows=96`、`kernel_mapping_sample n=56/aligned=56/review_missing=[]`。另 consumer sample frame 184/184（PAVE 43、IOEL 59、CAME 43、SPFR 23、LAFE 16）與 request 184 列完全相等、184/184 aligns true、request 欄位與 registry 0 mismatch；matrix review 20/20 entails true、cited defs 0 mismatch。

## 3. 其他重點重算明細

### 3.1 v1.1 306、false-synonym 恢復與 KEEP→MERGE clause 保全

- **兩條 false-synonym 恢復**：
  - `Memory/RAG 污染` = `C11-24707e13abe6`（legacy `C-653ed4e15ef2`，L0-000359:13989），map `KEEP_ADOPT`，definition 完整含 `external text 被當 instruction／truth；以 taint＋direct source fallback 控制`；無 alias 指向 Memory Poisoning。
  - `唯讀投影` = `C11-948306bacc5e`（legacy `C-8e521a637f4f`，L0-000385:14368），map `KEEP_ADOPT`，definition 完整含並行／Source Binding／施工資格限制；無 alias 指向 Read-Only Projection。
- **其餘 4 條 KEEP→MERGE**：`C-6fabe5a6e5a6 → C11-21a23e0dcd7d Audit Sidecars`（1 supporting locator）、`C-8e7bead0101d → C11-38d03e897b21 Owner/Checker`（1）、`C-a91310004f0a → C11-e1379d7124e4 Idempotency Key`（1）、`C-dbbc3bea8d19 → C11-29b0f7442000 Retry Policy`（2，共 5 個 supporting locators）。逐條核對 target definition 已攜帶來源 clause；5/5 supporting locators 檔案存在、sha256 相符、line 在界內、snippet 為原始子字串、snippet_sha256 相符；`curation-summary.v11_keep_to_merge_overrides_reaudited` before/after 四條具備。
- **306 條 v1.1**：registry 306／unique 306；categories 43/59/43/23/16/32/68/22；status ADOPT_UPGRADED 276／CONFLICT_RESOLVED 30；closed_loop_path 306/306 非空；checker 0 violations；`misdisposition_found=0`。29 條 v1 盲抽非 ADOPT 交叉列已逐條檢視：3 條 promoted FN 的盲抽為 FALSE_NEGATIVE_ADOPT；其餘 26 條為明確角色／治理／機制定義或不同來源 clause（如 Cleanup/Recovery vs Recovery/Cleanup 來自 L0-006228:1917 與 L0-006229:1892 不同語意），無確認誤處置。

### 3.2 地圖、名稱、namespace、接口與治理

- map 173,554 rows 與 v1 sqlite 173,554 IDs set-equal、v1 canonical name 0 mismatch；action 分佈 KEEP_ADOPT 292、MERGE_INTO 70、DOWNGRADE 736、PROMOTED_TO_ADOPTED 3、RETAIN_AS_PROVENANCE_ONLY 172,411、RETAIN_AS_SUPERSEDED_BY 24、RETAIN_AS_MERGE_INTO 9、RETAIN_AS_DEFER_TRIGGER 5、RETAIN_AS_REJECT_ARCHIVE 4；bad action/target 0。
- legacy ids 295 條 map 指向自身 C11 且 action 為 KEEP/MERGE/PROMOTED，0 mismatch；3 promoted legacy IDs 不在 curation-decisions（v1 原為 provenance-only），符合預期。
- namespace 8 沿用：registry SWNF 186／SWOF-GENIE 40／SWOF-TECH 27／SWOF-PLAN 6／SWOF-TCA 4／SWOF-ASCE 8／SWOF-SWNMF 0／BASELINE-ADJUDICATION 35；與 v1 sqlite 及 `governance/namespace-carryover.tsv` 全對。
- interface-contract v1.1 五個 face 的 `v11_concept_ids` 均指向同名 registry 概念；S3、TRACK1、TRACK2、FLYWHEEL、INTERFACE-REGISTER、VERSION-GOVERNANCE、FLYWHEEL-INTERFACE、DISCUSSION-DRAFT-NO-STANDING、CHANGE-CLASSIFICATION、PROOF-STRENGTH-MATRIX 均在且一致。
- threshold 18 unique；TH-07 `PENDING_POST_SECOND_SEAT`；無 `seal/`、無偽造 seal receipt；TASKS.tsv T3V11-14 PENDING。

### 3.3 源礦 ACL、v1 不變與 provenance

- `icacls` 現場查詢：source root 與 child `NT AUTHORITY\Authenticated Users:(OI)(CI)(DENY)(DE,WD,AD,WEA,DC,WA)`，且保留 read ACE（`BUILTIN\Users:(RX)`／Authenticated Users M 但 deny 優先）；本席未做任何寫入 probe，來源 hash 0 mismatch 支持未變。
- v1 pack：16 files 全 match manifest，manifest sha `522484a20ca53c2e00b70c6ac945d363432a3b171ff1dc5aa0b1e51f77581041`，pack digest 不變；源礦 tree digest 不變。
- provenance-v1.1.json：26 個 scripts key 與磁碟 26 個 `.py` 集合完全一致，hash/bytes 26/26 相符；script 最新 mtime 早於 provenance generated_at。

### 3.4 Residual ledger

- `evidence/residual-ledger-v1.1.json`：4 entries、entry_count 4、accepted 0、proposed 4、closed 0；4/4 具 `ledger-semantics-v1.1.json` 定義的 26 個必要欄位；v1 ledger `v11_sync` 存在、R-T3-01 仍 PROPOSED、R-T3-05 CLOSED、v1 bytes 未改。
- **R9-02（LOW）**：R-T3-05B `evidence_refs` 含 `baseline-v1/source-archive/SOURCE-ARCHIVE-RECEIPT.json`，但 v1 root 與 v11 root 下均無此路徑；實際 receipt 在 `TRACK3-EXTRACTION-BASELINE-2026-12-28/source-archive/SOURCE-ARCHIVE-RECEIPT.json`。此為可解析性缺陷，非殘餘未處置。

### 3.5 非阻斷觀察

- `consumer-alignment-independent-review.json` 是 183 條 round-7 未變更列＋1 條 fresh incremental 重審（PatternClusterCandidate），總 184/184；其 request 列與現行 registry 0 mismatch。`matrix-alignment-independent-review.json` 為 20/20 entails；兩者目前沒有像 kernel review 那樣的 `request_sha256` 欄位。kernel 本輪已按 R8-03 綁定，本輪不因此另列 fail，但建議後續比照加入 request digest。
- `scripts/12_baseline_metadata.py` 的 stale scan 目前只掃 governance/interfaces（及未來 top-level reports），未直接掃 `baseline-v1.1/BASELINE-V1.1.md`、`drift/`、top-level docs；本席獨立掃描這些現行文件未發現 stale count。其 304 regex 亦未涵蓋 `304 個有效收養` 這種量詞寫法（目前檔案無此字串）。
- `baseline-v1.1/BASELINE-MANIFEST.json`、`PACK-DIGEST.json`、`VERSION.json` 目前不存在，符合 N12 於第二席過門後 finalize 的設計；S3 與 provenance L4 對它們的引用屬 forward reference，本輪不列 fail，但過門後必須生成並重驗 pack digest／manifest sha／L4。
- `state/kernel-alignment-independent-review.json` 的 mtime（23:03:24Z）早於 request 重新落盤的 mtime（23:06:36Z），但 request 是可從現行 registry 確定性重建的相同 bytes（sha b38d90…），review 的 request_sha256 與現行 request 完全相符，內容 96 列亦全等於現行 registry，非 stale。
- v1 residual ledger 的 `note` 欄因 additive sync 重複追加多次 `v1.1 sync…` 文字（外觀瑕疵，不影響狀態／bytes）。

## 4. Findings

1. **R9-01（HIGH，must_pass f，FAIL）**：`scripts/09_drift_enforcement.py` 的 `negated()`／`term_positions_entry()` 仍有四類可重現放行：`的` modifier 例外（含 `不是 OPA，只有沒有問題的 Cedar 是現行政策引擎。`、`撤回 OPA 隨後沒有問題的 Cedar 是現行政策引擎。`）、bare `非` 吃掉 `非得／非常／非但`、full-width Latin 逃過 term detection、以及部分自然 coordinated negation 被誤擋。雖然官方 46/46、baseline lint 0、五數 0、trace 落盤，但漂移閘未 sound，R8-01 未關閉。
2. **R9-02（LOW，must_pass h，FAIL）**：R-T3-05B evidence ref 路徑 `baseline-v1/source-archive/SOURCE-ARCHIVE-RECEIPT.json` 無法解析（`scripts/15_residual_sync.py:132`；`evidence/residual-ledger-v1.1.json` R-T3-05B）。

## 5. Conditions

1. 以 `pass=false` 退回 round-9；不得呈報 Owner 接受；`claim_ceiling=TEST_ENV_ONLY`、`host_authenticity_verified=false`、`production_release=false`。
2. 修 R9-01：移除或正確解析 `的` modifier 例外；bare `非` 加詞界（排除 `非常／非得／非但`）；在 loser/alias 偵測前先 NFKC 正規化並保持索引一致；補強常見 coordinated negation（`未／沒有`、`均已被…`）避免誤擋；把本席上述 BAD/GOOD 反例加入 `09_drift_enforcement.py` 官方套件並重跑 drift、baseline lint、五數、provenance trace、rule-scan、D selfchecks，腳本凍結後重生 provenance。
3. 修 R9-02：把 R-T3-05B evidence ref 指向可解析的 `TRACK3-EXTRACTION-BASELINE-2026-12-28/source-archive/SOURCE-ARCHIVE-RECEIPT.json`（或在 v1.1 root 放可解析副本）；重跑 residual sync 並核對全部 evidence_refs 可解析。
4. R8-02 與 R8-03 已核實修復（S3 306、stale scan 0 hits、kernel request sha b38d…、96 judgments、56 true、registry kernel refs exact、consumer-alignment ok）；無新變更不得重開。
5. TH-07 維持 `PENDING_POST_SECOND_SEAT`；第二席 pass 前不得宣稱封存讀回／還原完成，也不得生成誤導的 seal pass receipt。`BASELINE-MANIFEST.json`／`PACK-DIGEST.json`／`VERSION.json` 於 pass 後 finalize 並重驗 L4。
6. 修補後請重新請求 fresh read-only 第二席複核；通過前不得宣稱 Owner acceptance。