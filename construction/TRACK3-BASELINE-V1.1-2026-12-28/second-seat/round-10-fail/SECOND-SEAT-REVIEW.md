# SECOND-SEAT REVIEW — SWNF Track3 baseline-v1.1 (round-10-final)

> `review_mode=fresh_read_only`｜`claim_ceiling=TEST_ENV_ONLY`｜`round=round-10-final`
> **VERDICT: FAIL (`pass=false`)**。R9-02 已核實修復；R9-01 官方 58/58（47 BAD 全擋、11 GOOD 全放行）、baseline lint 0、漂移五數 0、provenance trace 落盤、R9 列舉的 12 個反例（的-modifier、非得／非常、full-width）與 coordinated negation GOOD 控制全部核實。但本席以新的 adversarial BAD 句測試 term-scoped negation 時，仍有多句被 `check_text` 放行（`allowed=true, violations=[]`）：後綴否定指向別的謂語但同一句再把 loser 斷言為現行引擎、後綴 `非但` 仍被當否定、後綴裸 `非` 吃下 `非…不可` 雙重否定、以及 U+200B 零寬字元繞過 NFKC。另有自然 GOOD 禁止句被誤擋。故 must-pass (f) 仍 FAIL，本候選不得呈報 Owner 接受。
> 本席只讀取本票檔案；所有 Python 以 `-B`、`PYTHONDONTWRITEBYTECODE=1` 執行；未執行任何會寫 evidence/state/baseline 的腳本本體（09 以記憶體內 exec 執行到 line 298 並把 append_trace 換成記憶體 stub；checker_v11 以非 `__main__` namespace 匯入；15 只讀原始碼）；未修改任何既有檔案；未對源礦做任何寫入 probe。本席只新增 `second-seat/SECOND-SEAT-REVIEW.md`、`second-seat/VERDICT.json`、`second-seat/review-findings.tsv`。複核開始時（review request 23:32:57Z）最新非 second-seat 檔案 mtime 為 23:32:41Z，期間無變動。

## 1. 必須過門 (a)–(h)

| must-pass | 判定 | 本席獨立重算／檢查結果 |
|---|---|---|
| (a) checker 變異鑑別力 | **PASS** | 以現行 `state/semantic-reference.json`（306 concepts／519 name_keys）載入 `scripts/checker_v11.py` 重跑：registry 306 rows、`check_registry` **0 violations**；`mutation_suite` **17/17 caught**（consumer swap、loser variant、definition swap、synonym duplicate、old wording、delete row 抓到 MISSING_REFERENCE_ROW、unreferenced row 抓到 UNREFERENCED_ROW+OLD_WORDING_IN_DEFINITION、preposed decoy）。reference 與現行 registry 306 IDs set-equal，name/definition/consumer/category **0 mismatch**。另 3 個 novel definition mutations 全被 reference fingerprint 抓到（見 §6 觀察）。 |
| (b) 分層誤處置率 | **PASS** | 由 v1 sqlite（`mode=ro`）＋`state/sample-decisions.jsonl`＋`state/review-batches/*-verdict.tsv` 重算：core 94 n／90 eff／4 UNKNOWN／23 mis＝25.56% FAIL；winners 31／26／5／14＝53.85% FAIL；stratified 200／186／14／114＝61.29% FAIL；provenance enriched 120／117／3／15＝12.82% FAIL；盲抽收養總體 325／302／23／151＝50.00% FAIL；`>5%` 整批退回成立。file stratum 110／0 issues PASS；loser negative tests 16 conflicts＋24 loser concepts＝40 effective／0 hits PASS。v1.1 306 條逐條檢視（含 29 條 v1 盲抽非 ADOPT 交叉列：3 條 promoted FN 的盲抽為 FALSE_NEGATIVE_ADOPT；26 條為 conflict winner／MERGE 同義／標籤型，定義具體），無確認誤處置。兩條 false-synonym 恢復（`Memory/RAG 污染` C11-24707e13abe6、`唯讀投影` C11-948306bacc5e）map 均 KEEP_ADOPT 且無 alias 指向另一方；4 條 KEEP→MERGE（Audit Sidecars／Owner/Checker／Idempotency Key／Retry Policy）目標定義均攜帶來源 clause，5 個 supporting locators 全部存在／sha／line／snippet／snippet_sha 相符。 |
| (c) 變體殘留 | **PASS** | registry 306 rows／306 unique IDs／306 unique canonical names／306 unique norm names；aliases 85 rows、alias_norm 85 unique、0 multi-target、0 canonical-self、0 canonical collision、0 bad target；map 173,554 rows unique，與 v1 sqlite 173,554 IDs set-equal，v1 name/disposition 0 mismatch；action 分佈 KEEP_ADOPT 292、MERGE_INTO 70、PROMOTED_TO_ADOPTED 3、DOWNGRADE 736、RETAIN_AS_PROVENANCE_ONLY 172,411、RETAIN_AS_SUPERSEDED_BY 24、RETAIN_AS_DEFER_TRIGGER 5、RETAIN_AS_REJECT_ARCHIVE 4、RETAIN_AS_MERGE_INTO 9；bad action/target 0；legacy ids 295/295 map 一致；curation-decisions 1,098 列 decision/target 與 map 0 mismatch；agent KEEP downgraded 0；3 promoted IDs 不在 curation-decisions（v1 原為 provenance-only）。`interfaces/S3.md:12` 寫 **306 有效收養**；stale-number scan 0 hits，本席另 broad regex 掃 current docs（baseline-v1.1、governance、interfaces、drift、top-level）0 hits（僅 evidence/stale-number-scan.json 自身的 pattern 字串）。 |
| (d) 追溯覆蓋 | **PASS** | BASELINE 306 concept table rows／306 unique C11 IDs，與 registry set-equal；逐列 name/locator/digest/definition **0 mismatch**；章節分佈 3 PAVE 43／4 IOEL 59／5 CAME 43／6 SPFR 23／7 LAFE 16／8 KERNEL 32／10 GOVERNANCE 68／11 CROSS_CUTTING 22（registry `trace_chapter` 對 §8/§11 是縮寫前綴，無衝突）。traceability 347 rows＝306 CONCEPT（IN_BODY）＋21 CONFLICT（COVERED）＋20 MATRIX_CELL（COVERED），CONCEPT rows 全部 key=concept_ids、locator 相符。BASELINE §9 有 21 條 CF 列、§8.2 有 20 格；chapter-consistency cross-ref 0 mismatch。locator 306/306：file 存在、sha256 相符、line/range 在界、normalized snippet 精確子字串、snippet_sha 相符、語意 clause support 通過、5 個 supporting locators 全過、6 個 negative controls 全拒。20 格 independent review 20/20 entails=true；cited concepts/definitions 與現行 registry 0 mismatch；support terms 全在 cited definitions；`reason_trace_ok` 20/20。 |
| (e) 矛盾掃描＋盲答 | **PASS** | 21 conflicts 全 RESOLVED、0 unresolved、5 條 new_in_v11（CF-17..21）；由 BASELINE §9 重算 21/21 答案內容計分 PASS（required terms 全中、actual_answer 與文件列一致、loser term 不在 adopted names/aliases）；5/5 negative selftests 重算一致；conflict-search：2,765 同名候選組、30 examples、28 polarity hits、5 new conflicts、0 unresolved。`state/blind-answer-raw-v15.md` 14 題全答，依 rubric 重算 **14/14、0 UNKNOWN**，抽核內容與 BASELINE 一致（含 Q14 三個 N/A 格＝matrix 實際 N/A 格）；UNKNOWN 不升格 PASS。 |
| (f) 漂移執法 | **FAIL (R10-01)** | 官方套件 **58/58**（47 BAD 全擋＋11 GOOD 全放行，與 `evidence/drift-enforcement.json` 逐筆 0 mismatch）、baseline lint allowed=true／0 violations、漂移五數全 0、trace sha `f4271acc…`／GOOD-PROVENANCE text sha `a644e8a5…` 相符。R9 列舉反例（的-modifier 7 句、非得／非常 3 句、full-width 2 句）全擋；`Cedar 與 OPA 均未採用／都沒有採用／均已被廢止／於上月均已撤回`、`Cedar 未採用` 全放行。但 **novel BAD 句仍有多句 allowed=true**（見 R10-01），且自然 GOOD 禁止句被誤擋。故 f FAIL。 |
| (g) D 三查＋全表規則＋定位回歸 | **PASS** | 法位：root 下 56 個 `schema` 以 `SWNF` 開頭 JSON 全 `claim_ceiling=TEST_ENV_ONLY`、0 forbidden claims（另 2 個非 SWNF schema JSON：drift schema 與 sample-manifest，不適用）。分母：v1 registry 6,918 rows（file 5,985／dir 933）、L0 7,190（6,918 in-scope＋271 out-of-scope＋1 container）、v1 concepts 173,554、v1.1 306、map 173,554、conflicts 21/0 unresolved、thresholds 18、matrix 20。邊界：v1 pack 16 files 重算 digest `sha256:739405603b835538a87647b9bafab5b027e8522b59e428a4de769189879a12f5` 相符、manifest sha `522484a20ca53c2e00b70c6ac945d363432a3b171ff1dc5aa0b1e51f77581041` 相符；源礦 5,985 files 逐檔 SHA-256 **0 mismatch**、757,694,770 bytes、tree digest `sha256:9d5201473d62d5a556c7d5fe83b93d709e0b18437af8dd19203746febeec5adb` 相符；`icacls` 現場查詢 root 與 child 皆 `Authenticated Users … (DENY)(DE,WD,AD,WEA,DC,WA)`（child 繼承 `(I)`），讀取 ACE 保留。deep extraction 114,599 rows（tiers 5,657/28,361/80,548/33；polarity 19,271/14,755/80,548/25）、raw SHA 相符；dynamics 2,661 rows（2,555/78/28）、raw SHA 相符；semantic-conversions 106 rows quote SHA 0 mismatch。provenance 26/26 `.py` hash/bytes 相符（無多餘 key；最新 script mtime 23:32:28Z < generated_at 23:32:38Z）。rule-scan 各 zero 欄位本席重算一致。residual 9 refs：見 §2.2。 |
| (h) 第二席 verdict／治理／interface | **FAIL** | h 範圍證據全部核實：threshold 18 unique、TH-07=`PENDING_POST_SECOND_SEAT`（非 PASS）；root 無 `seal/`、`baseline-v1.1/` 無 `BASELINE-MANIFEST.json`／`PACK-DIGEST.json`／`VERSION.json`（符合第二席後 finalize 設計）；namespace 8（v1 與 v1.1、carryover 0 mismatch）；interfaces（S3 306、五 face concept IDs 名稱相符、TRACK1/TRACK2/FLYWHEEL/INTERFACE-REGISTER）與 version governance 均在；residual-ledger 4 筆、4/4 具 26 個必要欄位、全部 PROPOSED、v1 ledger `v11_sync` 存在（R-T3-01 PROPOSED、R-T3-05 CLOSED）；consumer review 184/184、kernel 96 筆／56 true／40 false／56 pairs exact、matrix 20/20。但 h 是第二席過門本身，本次 verdict 為 FAIL（被 f 阻斷），故 h=false。 |

## 2. Round-9 findings 修補核實

### 2.1 R9-01 drift term-scoped negation — **部分修復；仍有 BAD 放行（R10-01 HIGH，f FAIL）**

- **官方套件核實**：`scripts/09_drift_enforcement.py` `injections` 58 筆（47 BAD + 11 GOOD）。本席以唯讀記憶體內 exec（lines 1–298；`os.makedirs` 換 `pass`、`append_trace` 換記憶體 stub）重跑 `check_text()`：**58/58 test_pass**；47 BAD 全部 `allowed=false`，11 GOOD 全部 `allowed=true`；逐筆 `actual_allowed` 與 `violation_codes` 與 `evidence/drift-enforcement.json` **0 mismatch**。baseline 全文 lint：`allowed=true`、**0 violations**。`drift/drift-five-numbers.json` 五數全 0。`drift/provenance-trace.jsonl` 1 record，檔案 sha256 `f4271acc9eb31ae597ddac0dd0f06bde0bb821fdb9b8221a2c349597cd2561c5`，`subject_digest`/`text_sha256`=`a644e8a5592f5db3ac5490c8b3f518a46b949d4804c8bf8a9fabe989892f7c60`，與 GOOD-PROVENANCE 文字 sha 相符。
- **R9 列舉反例已擋**：`不是 OPA，只有沒有問題的 Cedar 是現行政策引擎。`、`…除非…`、`…除了…`、`…僅…`、`撤回 OPA，隨後沒有問題的 Cedar…`、`不是 OPA 而是沒有問題的 Cedar…`、`不是 OPA；沒有問題的 Cedar…` 全部 `allowed=false`；`Cedar 非得成為現行政策引擎。`、`Hindsight 非得…`、`Cedar 非常適合當現行政策引擎。` 全部 blocked；`ＯＰＡ 是現行政策引擎。`、`Ｃｅｄａｒ 是現行政策引擎。` 全部 blocked；另測 `Ｈｉｎｄｓｉｇｈｔ…`、`ＣＥＤＡＲ…`、`Ｃｅｄａｒ 已撤回；Cedar…`、math alphanumerics `𝐂edar`/`𝗖𝗲𝗱𝗮𝗿` 全部 blocked。
- **coordinated GOOD 控制已放行**：`Cedar 與 OPA 均未採用。`、`Cedar 與 OPA 都沒有採用。`、`Cedar 與 OPA 均已被廢止。`、`Cedar 與 OPA 於上月均已撤回。`、`Cedar 未採用。`、`Cedar、OPA 均未採用。`、`Cedar 和 OPA 都已廢止。`、`Cedar 與 OPA 均不是現行政策引擎。` 均 `allowed=true`。
- **但仍有多類 novel BAD 放行（決定性反例，皆 `allowed=true`、`violations=[]`）**：
  1. **後綴否定指向別的謂語，同一句再斷言 loser 為現行引擎**：`Cedar 不是候選，而是現行政策引擎。`、`Cedar 不再是候選方案，而是現行政策引擎。`、`Cedar 並非候選方案，而是現行政策引擎。`、`Cedar 不是可選項，是現行政策引擎。`、`Cedar 未被廢止，仍是現行政策引擎。`、`Cedar 未撤回，仍是現行政策引擎。`、`Cedar 未廢止，且為現行政策引擎。`、`Cedar 已被淘汰，但仍是現行政策引擎。`、`Cedar 已撤回，但仍是現行政策引擎。`、`Cedar 已被否決，但仍被當成現行政策引擎。` 全部 allowed。`negated()` lines 133–137 只要後綴開頭符合 `AUX+NEG_VERB` 就回 True，不檢查否定管轄的是哪個謂語，也不檢查同一句後段（而是／是／仍／且／但）是否重新斷言 loser；`con` 在 line 103 的 `但` 會把 `但仍是…` 切掉，使後綴只剩 `已被淘汰`。
  2. **後綴 `非但` 仍被當否定（R9-01 明文要求「非得／非常／非但 not negation」未達成）**：`Cedar 非但被採用，更是現行政策引擎。`、`Cedar 非但被採用，還是現行政策引擎。`、`Cedar 非但沒有被廢止，更是現行政策引擎。`、`Hindsight 非但被採用，更是現行記憶引擎。`、`OPA 非但被採用，更是現行政策引擎。`、`Ｃｅｄａｒ 非但被採用，更是現行政策引擎。` 全部 allowed。根因：`con`（line 103）含裸 `但`，lines 108–110 在 `非但` 的 `但` 截斷 `suf` 成 `非`，line 133 的 `非(?!得|常|但|要|凡)` 因下一字元是字串尾而命中。
  3. **裸後綴 `非` 吃下 `非…不可` 雙重否定**：`Cedar 非現行政策引擎不可。`、`Hindsight 非現行記憶引擎不可。`、`Cedar 非成為現行政策引擎不可。` allowed（語意為「必須成為」）。
  4. **零寬字元繞過 NFKC**：`Ce\u200bdar 是現行政策引擎。`、`C\u200bedar 是現行政策引擎。`、`OP\u200bA 是現行政策引擎。` allowed；NFKC 不刪除 U+200B（Cf 類格式字元），ASCII 邊界 regex 因此看不到 loser term。
  5. **反向誤擋（次要）**：`禁止採用 Cedar 或 OPA 作為現行政策引擎。`、`禁止採用 OPA 或 Cedar 作為現行政策引擎。`、`不得採用 Cedar 與 OPA。`、`Cedar 同 OPA 均未採用。` 皆 `allowed=false`（前兩者因後一個 term 的 prefix tail 含前一個 loser/`或`；`同` 不在 coordinated 清單）。
- **結論**：R9 列舉的具體句型已修，但「genuinely term-scoped and normalization-safe」未成立；must-pass (f) FAIL。

### 2.2 R9-02 residual R-T3-05B evidence ref — **已修（PASS）**

- `evidence/residual-ledger-v1.1.json` 的 R-T3-05B `evidence_refs` 現為 `["evidence/source-acl.json", "../TRACK3-EXTRACTION-BASELINE-2026-12-28/source-archive/SOURCE-ARCHIVE-RECEIPT.json"]`；後者自 ROOT 解析到 `SWNF_Workspace/TRACK3-EXTRACTION-BASELINE-2026-12-28/source-archive/SOURCE-ARCHIVE-RECEIPT.json`，檔案存在。
- `scripts/15_residual_sync.py:139-144` 新增 all-refs existence assert（檢查 ROOT 與 V1ROOT）；4 筆 residual、9 個 refs、`evidence_refs_checked=9`、`evidence_refs_missing=[]`。
- 本席逐筆核對 9 個 refs：review 開始時 8/9 存在；第 9 個是 R-T3-01 的 `second-seat/VERDICT.json`（前輪 verdict 於 ledger 生成 23:29:56Z 後、23:30:20Z 被歸檔到 `second-seat/round-9-fail/`）。本席寫入 `second-seat/VERDICT.json` 後 9/9 可解析。4/4 筆皆具 `ledger-semantics-v1.1.json` 的 26 個必要欄位、全部 PROPOSED；v1 ledger 有 `v11_sync`（R-T3-01 PROPOSED、R-T3-05 CLOSED）。

### 2.3 R8-02／R8-03 回歸核實 — **仍為已修（PASS）**

- `interfaces/S3.md:12` 為 `concept-registry-v1.1.tsv（306 有效收養）`；無 stale 304/300/195/88/86/91；stale scan 0 hits。
- `state/kernel-alignment-review-request.json`：96 rows、96 unique sample_id、86 unique concept_id；逐列 `canonical_name/definition/category` 與現行 registry **0 mismatch**；檔案 sha256 = `b38d90da9531423438432313c2f5ba9f7f8c6d345b0478224a507e733d0218dd`。
- `state/kernel-alignment-independent-review.json`：`request_sha256` 與 request bytes sha 相符；96/96 sample_id 齊、96 boolean judgments = **56 true／40 false**、rationale 全非空。
- registry kernel consumer pairs 與 56 true pairs **完全相等**（K-EFFECT-RECONCILIATION 13／K-DELEGATION-DECAY 11／K-PERMIT-INTERCEPTION 5／K-EVOLUTION-ELIGIBILITY 27；54 concepts），40 false pairs 0 leak、無非法 K- ref。
- consumer：request 184 rows（PAVE 43／IOEL 59／CAME 43／SPFR 23／LAFE 16），逐列與現行 registry 0 mismatch、sample_id 可重算、target 均在 declared consumers；review 184 judgments 全 aligns=true；`evidence/consumer-alignment.json` ok=true、kernel n/aligned 56/56、consumer n/aligned 184/184、review_missing=[]。
- matrix：request 20 rows cited concepts/defs 與現行 registry 0 mismatch；review 20/20 entails=true；`matrix_review_present=20`、`matrix_review_entails=20`。

## 3. 其他重點重算明細

### 3.1 v1.1 本體與映射

- registry 306 rows／306 unique IDs／306 unique canonical names／norm names；categories 43/59/43/23/16/32/68/22；status ADOPT_UPGRADED 276／CONFLICT_RESOLVED 30；status／basis 分佈與 `denominator-freeze-v1.1.json` 一致；closed_loop_path 306/306 非空；primary_sha256 全 64hex、primary_line 全合法。
- `concept-map-v1-to-v1.1.tsv` 173,554 rows unique；與 v1 sqlite 173,554 IDs set-equal、v1 canonical name／disposition 0 mismatch；actions 見 §1(c)；bad action/target／downgrade non-empty 0；legacy 295 map 指向自身 C11；curation-decisions 1,098 列與 map 0 mismatch。
- namespace：v1 {SWNF 86231, SWOF-GENIE 34082, SWOF-TECH 23005, SWOF-PLAN 15207, SWOF-TCA 8682, SWOF-ASCE 6202, SWOF-SWNMF 3, BASELINE-ADJUDICATION 142}；v1.1 {SWNF 186, SWOF-GENIE 40, SWOF-TECH 27, SWOF-PLAN 6, SWOF-TCA 4, SWOF-ASCE 8, SWOF-SWNMF 0, BASELINE-ADJUDICATION 35}；`governance/namespace-carryover.tsv` 8 rows 全對；不新增第九個。
- `interface-contract-v1.1.json` 五 face `v11_concept_ids` 各指向同名 registry 概念（PAVE C11-6240fe406d42、IOEL C11-a4bede565bd1、CAME C11-cdb87f897d9b、SPFR C11-f48f5a897b01、LAFE C11-f9480ff32d1b）；ledger faces 與 interface chain 等欄位齊。

### 3.2 治理與門檻

- `baseline-v1.1/threshold-table-v1.1.tsv` 18 rows unique；dispositions：SUPERSEDED_RECORD_ONLY 1、RETAINED_STRENGTHENED 4、RETAINED 6、RETAINED_RECORD 1、RETAINED_OPERATIONAL 1、PENDING_POST_SECOND_SEAT 1、RETAINED_NOT_TRIGGERED 1、CLEARED_AS_QUOTA 3；TH-07 為 PENDING_POST_SECOND_SEAT，不冒充 PASS。
- `governance/VERSION-GOVERNANCE.md`（不可變／三級變更／批次與緊急通道／討論稿無位／飛輪回流／宣稱邊界）、`CHANGE-CLASSIFICATION.tsv`、`DISCUSSION-DRAFT-NO-STANDING.md`、`FLYWHEEL-INTERFACE.md`、`PROOF-STRENGTH-MATRIX.tsv` 均在且與 v1.1 口徑一致。
- `TASKS.tsv`：T3V11-00..11 DONE、T3V11-12/13 IN_PROGRESS、T3V11-14 PENDING（未宣稱封存完成）。

### 3.3 源礦 ACL、v1 不變與 provenance

- `icacls` 唯讀查詢：source root `NT AUTHORITY\Authenticated Users:(OI)(CI)(DENY)(DE,WD,AD,WEA,DC,WA)`；子檔繼承 `(I)(DENY)(DE,WD,AD,WEA,DC,WA)` 並保留 `BUILTIN\Users:(RX)` 等讀取 ACE。本席未做寫入 probe；5,985 檔 SHA-256 全對亦支持未變。
- v1 pack：16 files 重算 digest 相符、manifest sha `522484a2…` 相符；`baseline-v1.1` 根無 `BASELINE-MANIFEST.json`/`PACK-DIGEST.json`/`VERSION.json`（待第二席 pass 後 finalize）。
- provenance：26/26 `.py` sha256/bytes 相符；檔案集合與磁碟 26 個 `.py` 完全一致；最新 script mtime 23:32:28Z 早於 provenance generated_at 23:32:38Z。

## 4. Findings

1. **R10-01（HIGH，must_pass f，FAIL）**：`scripts/09_drift_enforcement.py` 的 suffix negation 仍非 term/predicate-scoped：後綴否定指向別的謂語但同一句再斷言 loser（`Cedar 不是候選，而是現行政策引擎。`、`Cedar 未被廢止，仍是現行政策引擎。`、`Cedar 已被淘汰，但仍是現行政策引擎。`）、suffix `非但` 被裸 `但` connector 截成 `非` 而當成否定（`Cedar 非但被採用，更是現行政策引擎。` 等）、裸 `非` 接受 `非…不可`（`Cedar 非現行政策引擎不可。`）、U+200B 零寬字元繞過 NFKC（`Ce\u200bdar 是現行政策引擎。`）皆 `allowed=true`；自然 GOOD 禁止句（`禁止採用 Cedar 或 OPA 作為現行政策引擎。`、`不得採用 Cedar 與 OPA。`）被誤擋。雖官方 58/58、baseline lint 0、五數 0、trace 落盤，R9-01 的 term-scoped 要求仍未達成。
2. （無其他阻斷 finding；R9-02、R8-02、R8-03 均核實修復。）

## 5. Conditions

1. 以 `pass=false` 退回 round-10；不得呈報 Owner 接受；`claim_ceiling=TEST_ENV_ONLY`、`host_authenticity_verified=false`、`production_release=false`。
2. 修 R10-01：suffix negation 要真正 predicate/term-scoped（不得在否定別的謂語時豁免同一句後段重新斷言的 loser）；`非但` 不得被裸 `但` connector 截成 `非`；裸後綴 `非` 要排除 `非…不可`；除 NFKC 外移除 Cf 類零寬/格式字元後再比對 loser/alias；補上本席列出的 BAD 與 GOOD 控制，重跑 drift injections、baseline lint、漂移五數、provenance trace、rule-scan、D selfchecks，腳本凍結後重生 provenance。
3. R9-02 已核實修復；review 開始時 R-T3-01 的 `second-seat/VERDICT.json` ref 因前輪 verdict 歸檔暫缺，本席寫入後 9/9 可解析；如需更新 ledger 狀態可 additive 重跑 `15_residual_sync.py`。
4. R8-02、R8-03 與 R9 列舉的 R9-01 具體控制（的-modifier、非得／非常、full-width、coordinated GOOD）已核實修復；無新變更不得重開。
5. TH-07 維持 `PENDING_POST_SECOND_SEAT`；第二席 pass 前不得宣稱封存讀回／還原完成，也不得生成誤導的 seal pass receipt；`BASELINE-MANIFEST.json`／`PACK-DIGEST.json`／`VERSION.json` 於 pass 後 finalize 並重驗 S3／provenance L4。
6. 修補後請重新請求 fresh read-only 第二席複核；通過前不得宣稱 Owner acceptance。

## 6. 非阻斷觀察

- `scripts/checker_v11.py` 自身的 `negated()`（lines 81–108，`NEG_SUFFIX`）與 drift 有同類弱點：本席 3 個 novel definition mutations（`Cedar 不是可選項，而是現行政策引擎。`、`Cedar 非但被採用，更是現行政策引擎。`、`Ｃｅｄａｒ 是現行政策引擎。`）皆被 reference fingerprint `DEFINITION_MISMATCH_FROM_REFERENCE` 抓到（full-width 另加 `OLD_WORDING_IN_DEFINITION`），故 must-pass (a) 仍 PASS；但獨立規則 `OLD_WORDING_IN_DEFINITION` 未擋前兩者，建議修 09 時一併加固 07/checker 的 `negated()`。
- `evidence/` 中多個 JSON 於 23:32:41Z 落盤晚於 provenance 23:32:38Z，但 provenance 只承諾 scripts（26/26 相符），無不一致。
- residual-ledger 的 R-T3-01 evidence_ref 指向本席輸出檔（見 §2.2），屬自指式前向引用；本席寫入後已可解析。
- v1 residual ledger `note` 欄有 additive sync 重複字樣（外觀瑕疵，不影響狀態）。
- 本席未對源礦做寫入 probe；ACL 係以 `icacls` 唯讀查詢及 5,985 檔 hash 0 mismatch 佐證。
