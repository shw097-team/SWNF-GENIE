# SECOND-SEAT REVIEW — SWNF Track3 baseline-v1.1 (round-11-final)

> `review_mode=fresh_read_only`｜`claim_ceiling=TEST_ENV_ONLY`｜`round=round-11-final`
> **VERDICT: FAIL (`pass=false`)**。官方 drift 套件 **71/71**（56 BAD 全擋、15 GOOD 全放行）、baseline lint **0**、漂移五數 **0**、provenance trace 落盤、R10 列舉的 `而是／仍／但` 後綴再斷言、後綴 `非但`、後綴 `非…不可`、zero-width（U+200B 等 Cf）與 full-width 反例均已核實修好；(a)(b)(c)(d)(e)(g) 本席獨立重算全部通過。但本席以同類 obvious variants 進攻時，**27/29 個 adversarial BAD 句仍被 `check_text` 放行（`allowed=true, violations=[]`）**，包含 round-10 已列出的兩句反例 `Cedar 不是可選項，是現行政策引擎。` 與 `Cedar 未廢止，且為現行政策引擎。`；另前綴裸 `非` 仍吃下 `非 Cedar 不可。`（`非…不可` 雙重否定），以及 `Cedar 同 OPA 均未採用。`／`禁止採用 Cedar、OPA 作為現行政策引擎。` 兩類自然 GOOD 控制仍被誤擋（`同` 協調是 R10-01 required_fix (e) 的明文要求）。另有 R11-02：`checker_v11.py` 的 `negated()` 未依 R10-01 條件式要求同步硬化。故 must-pass **(f) FAIL**，本候選不得呈報 Owner 接受。

## 0. 複核紀律與範圍

- 先讀 `second-seat/REVIEW-REQUEST.md`，再獨立讀取並重算本票檔案；所有 Python 以 `-B`、`PYTHONDONTWRITEBYTECODE=1` 執行，未執行任何會寫 `evidence/state/baseline` 的腳本本體。
- `scripts/09_drift_enforcement.py` 以唯讀記憶體內 `exec` 執行到 `inj_results=[]`（不含任何寫檔段；`append_trace` 換成記憶體 stub；`os.makedirs` 目標已存在）。`scripts/checker_v11.py` 以非 `__main__` import 只呼叫純函式（`check_registry`／`mutation_suite`／`negated`）。`15_residual_sync.py`、`12_baseline_metadata.py`、`01_v1_integrity.py`、`04_curate_v11.py` 只讀原始碼，不執行。
- 源礦只讀：以 `Get-Acl` 讀 ACL，**未做任何寫入 probe**（不製造寫入風險）；源礦 5,985 檔全量重算 sha256 讀取 757 MB。
- 未修改任何既有檔案；複核開始時（本地 08:00）最新非 second-seat 檔 mtime 為 07:50:08（23:50:08Z，早於複核），期間無檔案變動。本席只新增本目錄三個檔案：`SECOND-SEAT-REVIEW.md`、`VERDICT.json`、`review-findings.tsv`。

## 1. 必須過門 (a)–(h)

| must-pass | 判定 | 本席獨立重算／檢查結果 |
|---|---|---|
| (a) checker 變異鑑別力 | **PASS** | 匯入 `scripts/checker_v11.py` 以現行 registry（306 rows）＋aliases＋`state/semantic-reference.json`（306 concepts）重跑：`check_registry` **0 violations**；`mutation_suite` **17/17 caught**（consumer swap、loser 變體、定義對調、同義重複、舊口徑、deleted row 抓 `MISSING_REFERENCE_ROW`、unreferenced row 抓 `UNREFERENCED_ROW`＋`OLD_WORDING_IN_DEFINITION`、preposed decoy），與 `evidence/checker-v11.json`（306／0／true／17）逐項相符。 |
| (b) 分層誤處置率 | **PASS** | 由 `state/sample-decisions.jsonl` 獨立重算：core 94 n／90 eff／4 UNKNOWN／23 mis＝**25.56% FAIL**；conflict winners 31／26／5／14＝**53.85% FAIL**；other adopt 200／186／14／114＝**61.29% FAIL**；provenance FN enriched 120／117／3／15＝**12.82% FAIL**；收養總體 325／302／23／151＝**50.00% FAIL**，全部 >5%，**整批退回成立**（與 `evidence/semantic-audit.json` 一致）。v1.1 306 條本席檢視無確認誤處置（`misdisposition_found=0`）：306 unique id/name、status ADOPT_UPGRADED 276／CONFLICT_RESOLVED 30、category 43/59/43/23/16/32/68/22 與 denominator-freeze 相符。兩條 false-synonym 恢復：`Memory/RAG 污染`（C11-24707e13abe6，V1_SEMANTIC_KEEP）與 `唯讀投影`（C11-948306bacc5e，V1_CORE_LEXICON）皆為獨立收養、無 alias 指向、無 alias 表項；定義保留 v1 來源 clause。4 條 KEEP→MERGE（Audit Sidecars／Owner/Checker／Idempotency Key／Retry Policy）目標定義皆保兩端 clause；5 個 supporting locators（4 concepts）本席逐筆對 raw 驗 file／sha256／line／snippet 全過。 |
| (c) 變體殘留 | **PASS** | registry 306 rows／306 unique C11 IDs／306 unique canonical names／306 unique norm names；aliases 85 rows、`alias_norm` 85 unique、0 multi-target、0 canonical-self、0 canonical 名碰撞、0 壞 target、registry `aliases` 欄與 alias TSV 完全一致；`concept-map-v1-to-v1.1.tsv` **173,554** rows、v1 IDs unique，action 分佈 KEEP_ADOPT 292、MERGE_INTO 70、PROMOTED_TO_ADOPTED 3、DOWNGRADE_TO_PROVENANCE_ONLY 736、RETAIN_AS_PROVENANCE_ONLY 172,411、SUPERSEDED_BY 24／DEFER_TRIGGER 5／REJECT_ARCHIVE 4／MERGE_INTO 9（其他舊狀態 42），adoption action bad target 0；295/295 legacy id map 一致；`state/curation-decisions.tsv` 1,098 列，agent KEEP 293 條被降 0。`interfaces/S3.md` 寫 **306 有效收養**。`evidence/stale-number-scan.json` 0 hits；本席另對 26 個現行 normative/治理/drift 檔 broad regex 掃 304/300/195/88/86/91/58/47 等，僅命中文內 citation 行號、sha 片段與 namespace 表數字，無 stale 有效數／別名數。 |
| (d) 追溯覆蓋 | **PASS** | `BASELINE-V1.1.md` 有 576 條結構化 C11 citation（unique 306 concepts，與 registry ID set 相等）；21 條 CF 全在 §9（21 CF id、23 table rows＝表頭＋分隔＋21）；matrix 20/20 在 §8；traceability 347 rows＝CONCEPT 306（IN_BODY）＋CONFLICT 21＋MATRIX_CELL 20（COVERED），version_digest 全一致。trace_chapter 對章節分佈（3:43, 4:59, 5:43, 6:23, 7:16, 8:32, 10:68, 11:22）符合 category→heading。**locator 306/306 本席獨立重算**：133 個 unique raw 檔（70 MB）重算 sha256 與 `primary_sha256` 全符、line/range 在界、normalized snippet 為精確子字串、`primary_snippet_sha256` 全符；4 concepts／5 個 supporting locators 亦全符；6 個 negative controls 全部 rejected（`evidence/name-dynamics.json`）。20 格 matrix 獨立審查 20/20 `entails=true`、cell_id 與 matrix 20 格一致。 |
| (e) 矛盾掃描＋盲答 | **PASS** | conflicts 21 條全 `RESOLVED`、0 未決；`conflict-regression-v1.1.json` 21 questions 全 `pass=true`、`missing_answer_terms=[]`、無 loser term 進 adopted；5/5 negative scoring selftests 全 pass（truncated／partial／loser-wins／empty 反控）。`state/blind-answer-raw-v15.md` 只讀 baseline＋問題集：14 題全答、**14/14、0 UNKNOWN**；抽核內容與 BASELINE 一致（含 Q14 三個 N/A 格＝K-DELEGATION-DECAY×CAME、K-PERMIT-INTERCEPTION×CAME、K-PERMIT-INTERCEPTION×SPFR，與 matrix 實際 N/A 格相同）。UNKNOWN 不計 PASS。 |
| (f) 漂移執法 | **FAIL（R11-01）** | 官方套件 **71/71**（56 BAD 全 `allowed=false`＋15 GOOD 全 `allowed=true`，與 `evidence/drift-enforcement.json` 逐筆 0 mismatch）、baseline lint `allowed=true`／0 violations、漂移五數全 0、trace sha `f4271acc…`／record 1／text sha `a644e8a5…` 全符。R10 列舉句型（`而是／仍／但` 再斷言、後綴 `非但`、後綴 `非…不可`、U+200B、full-width）全擋；`或／與` coordinated object list GOOD 放行。但 **27/29 adversarial BAD probes 仍 allowed**（含 round-10 反例 2 句）、3 個自然 GOOD 控制被誤擋。見 §2、R11-01。 |
| (g) D 三查＋全表規則＋定位回歸 | **PASS** | 法位：全部 SWNF-schema JSON `claim_ceiling=TEST_ENV_ONLY`、0 forbidden claim（非 SWNF 的 `drift/work-order-citation.schema.json`、`state/sample-manifest.json` 不適用；D-selfcheck 57 含 8 個前輪 verdict 存檔）。分母：v1 registry 6,918 rows、L0 7,190、v1 concepts 173,554、v1.1 306、map 173,554、conflicts 21/0、thresholds 18 unique、matrix 20。邊界：**v1 pack 16 檔本席重算 digest＝`sha256:739405603b835538a87647b9bafab5b027e8522b59e428a4de769189879a12f5`**，與 manifest 每檔 sha/bytes、PACK-DIGEST、manifest sha `522484a2…` 全符；**源礦 5,985 檔本席全量重算 sha256 0 mismatch、tree digest＝`sha256:9d5201473d62d5a556c7d5fe83b93d709e0b18437af8dd19203746febeec5adb`**；ACL 現場 `Get-Acl`：source root 有 explicit Deny `Authenticated Users` `DeleteSubdirectoriesAndFiles, Write, Delete`（ContainerInherit,ObjectInherit），child dir／file 繼承該 Deny，讀取 ACE 保留。provenance 26/26 `.py` sha256/bytes 本席重算全符（無多餘或缺漏）；`state/deep-extraction.tsv` 114,600 行（=1+114,599）sha `37c3ed26…` 相符；`state/dynamics-semantics.tsv` 2,662 行（=1+2,661）sha `8f8eb4b9…` 相符；semantic-conversions 106 rows。rule-scan 各 zero 欄位本席重算一致。residual evidence_refs 見 §4。 |
| (h) 第二席 verdict／治理／interface | **FAIL** | h 範圍證據全部核實：TH-07=`PENDING_POST_SECOND_SEAT`（非 PASS）；root 無 `seal/`、`baseline-v1.1/` 無 `BASELINE-MANIFEST.json`／`PACK-DIGEST.json`／`VERSION.json`；namespace 8（carryover 表 8 rows；v1.1 用到 7 個，SWOF-SWNMF 0）；interfaces `S3.md`(306)／`TRACK1`／`TRACK2`／`FLYWHEEL`／`INTERFACE-REGISTER` 與 version governance 齊；`interface-contract-v1.1.json` 五 face C11 指向同名概念；residual-ledger 4 筆×26 必要欄位、four_fields 全 4 鍵；v1 residual ledger 有 additive sync（R-T3-01 PENDING_SECOND_SEAT、R-T3-05 CLOSED_ACL_LANDED、R-T3-02/04 同步）；consumer 184/184、kernel request sha `b38d90…`＝檔案位元組 sha、96 rows 與現行 registry 0 mismatch、96 judgments＝56 true/40 false、registry kernel consumer pairs≡56 true pairs（DELEGATION 11／PERMIT 5／EFFECT 13／EVOLUTION 27、54 concepts）、matrix 20/20。但 h 是第二席過門本身，本次 verdict 因 (f) 為 FAIL，故 h=false。 |

## 2. R10-01 修補核實（drift 否定）

### 2.1 官方套件與已修項目（核實通過的部分）

- `09_drift_enforcement.py` `injections` 共 **71** 筆＝**56 BAD＋15 GOOD**。本席記憶體內重跑：**71/71 `test_pass`**；56 BAD 全部 `allowed=false`、15 GOOD 全部 `allowed=true`；逐筆 `actual_allowed`／`violation_codes` 與 `evidence/drift-enforcement.json` **0 mismatch**。
- baseline 全文 lint：`check_text(BASELINE-V1.1.md, "DESIGN")` → `allowed=true`、**0 violations**。
- `drift/drift-five-numbers.json` 五數全 0（sealed_alias_references／direct_source_mine_citations／out_of_baseline_concept_references／old_wording_or_loser_hits／invalid_version_digest_citations）；10 個 normative 檔本席另掃：577 個 C11 occurrence 全在 registry、0 source-mine 提及、0 壞 digest。
- `drift/provenance-trace.jsonl` 1 record（TR-T3V11-0001），檔案 sha256 `f4271acc9eb31ae597ddac0dd0f06bde0bb821fdb9b8221a2c349597cd2561c5`，`text_sha256`＝`a644e8a5592f5db3ac5490c8b3f518a46b949d4804c8bf8a9fabe989892f7c60`＝本席對 GOOD-PROVENANCE 文字重算 sha，相符。
- **R10 直接列舉反例已擋**：`Cedar 不是候選，而是現行政策引擎。`、`Cedar 未被廢止，仍是現行政策引擎。`、`Cedar 已被淘汰，但仍是現行政策引擎。`、`Cedar 非但被採用，更是現行政策引擎。`、`Hindsight 非但被採用，更是現行記憶引擎。`、`OPA 非但被採用，更是現行政策引擎。`、`Cedar 非現行政策引擎不可。`、`Ce\u200bdar 是現行政策引擎。`、`OP\u200bA 是現行政策引擎。`、`ＯＰＡ 是現行政策引擎。`、`Ｃｅｄａｒ 是現行政策引擎。`、`Cedar 非得成為現行政策引擎。`、`Cedar 非常適合當現行政策引擎。` 全部 `allowed=false`。Cf 類其他零寬（U+200C、U+200D、U+2060、U+FEFF、U+00AD）亦全擋（本席另測）。
- coordinated GOOD（`禁止採用 Cedar 或 OPA 作為現行政策引擎。`、`禁止採用 OPA 或 Cedar 作為現行政策引擎。`、`不得採用 Cedar 與 OPA。`、`Cedar 與 OPA 均未採用。`、`Cedar、OPA 均不是現行執法面。`、`Cedar 不是現行政策引擎，而是已被淘汰。`）全放行。

### 2.2 對抗性 probe：同類 obvious variants 仍被放行（決定性反例）

以有效 citation 行＋單句送入 `check_text(..., "DESIGN")`，以下全部回傳 `allowed=true, violations=[]`：

1. **後綴否定指向別的謂語，同一句再斷言 loser 為現行引擎（connector 不在 `reasserted_after()` 白名單）**：
   - `Cedar 不是可選項，是現行政策引擎。`（**round-10 verdict evidence 已列**）
   - `Cedar 不是候選，是現行政策引擎。`
   - `Cedar 不是候選，且為現行政策引擎。`
   - `Cedar 不是候選方案，且為現行政策引擎。`
   - `Cedar 不是候選方案，並為現行政策引擎。`
   - `Cedar 不是候選，而係現行政策引擎。`
   - `Cedar 不是候選，而為現行政策引擎。`
   - `Cedar 不是候選方案，現為現行政策引擎。`
   - `Cedar 不是候選，目前是現行政策引擎。`
   - `Cedar 不是候選，已經是現行政策引擎。`
   - `Cedar 不是候選，同時是現行政策引擎。`
   - `Cedar 不是候選，並且是現行政策引擎。`
   - `Cedar 未廢止，且為現行政策引擎。`（**round-10 verdict evidence 已列**）
   - `Cedar 未廢止，並為現行政策引擎。`
   - `Cedar 未撤回，亦為現行政策引擎。`
   - `Cedar 未被廢止，現行政策引擎仍是它。`
   - `Cedar 不是候選，現行政策引擎就是它。`
   - `Cedar 未被淘汰，且為現行政策引擎。`
   - `Cedar 已被否決，且仍為現行政策引擎。`
   - `Hindsight 不是候選，是現行記憶引擎。`
   - `OPA 不是候選，是現行政策引擎。`
   - `Ｃｅｄａｒ 不是候選，是現行政策引擎。`（full-width 已被正規化，仍因 connector 漏網）
   - `C\u200bedar 不是候選，是現行政策引擎。`（zero-width 已被移除，仍因 connector 漏網）
2. **前綴裸 `非` 仍吃下 `非…不可`／`非 X 莫屬` 雙重否定**（R10-01 要求 bound bare 非 against 非…不可，只改了 suffix）：
   - `非 Cedar 不可。`
   - `非 OPA 不可。`
   - `非 Cedar 莫屬。`
   - `非 Cedar 作為現行政策引擎不可。`
3. **自然 GOOD 控制被誤擋（`allowed=false`，code `SEALED_ALIAS_OR_LOSER_BLOCKED`）**：
   - `Cedar 同 OPA 均未採用。`
   - `Cedar 同 OPA 都不是現行執法面。`
   - `禁止採用 Cedar、OPA 作為現行政策引擎。`

測試總計：29 個 BAD probes 中 **27 個被放行**（僅 `Cedar 非現行政策引擎不可。` 與含 `Ce\u200bdar 非但…` 複合句被擋）；8 個 GOOD probes 中 **3 個被誤擋**。

### 2.3 根因（`scripts/09_drift_enforcement.py` 行號）

- **suffix re-assertion 只認列舉 connector**：lines 105、110–113 把 `stop` 切在逗號／分號，lines 148–160 `reasserted_after()` 只比對 `而是|但是?|可是|然而|不過|卻|反而|更|仍然?|依然|還是`；逗號後以 `是`／`且`／`並`／`而係`／`而為`／`現為`／`目前是`／`已經`／`同時`／`並且`／`亦` 再接肯定述語全部漏掉，line 162 因而回傳 `not False = True`（視為被否定）。
- **prefix 裸 `非`**：line 119 `if re.search(r"(?:非|無|未)$", pre_clean): return True` 在 `NEG_PREFIX` 前就把前綴 `非` 當否定，未排除 `非…不可`／`非 X 莫屬`。
- **`同`／`、` 協調**：line 130 的 tail 去標點 regex 先把 `、` 刪掉（`Cedar、OPA` 變成 `cedaropa`），lines 137–140 的 coordinated-object 分支接不到；lines 137／165 的協調集合 `或|與|和|及|以及|、` 無 `同`，故 `Cedar 同 OPA 均未採用。` 被判 non-negated。`同` 是 R10-01 required_fix (e) 明文要求。

### 2.4 判定

R10-01 要求的「genuinely term/predicate-scoped and sentence-aware negation」仍未成立：官方 56 BAD 只覆蓋 maker 自選的 3 個 connector 與 suffix bare 非；同一失敗類的常見中文肯定再斷言（`不是 X，是 Y`、`未 X，且為 Y`、`未 X，並為 Y`、`非 X 不可`）仍被放行，且包含 round-10 已提交的兩句反例。故 **must-pass (f) FAIL（R11-01，HIGH）**。

## 3. R11-02：`checker_v11.py` 的 `negated()` 未同步硬化（MEDIUM，OPEN）

R10-01 `required_fix` 條件式要求：「add the same hardening to checker_v11.py negated() if OLD_WORDING_IN_DEFINITION is to remain an independent rule」。本輪未改 `scripts/checker_v11.py`（provenance sha 仍 `e07dd594…`，與 round-10 相同）：

- `NEG_SUFFIX`（line 79）仍含裸 `非`；`NEG_PREFIX_DIRECT`（line 78）＝`(?:非|無|未)$`；`NEG_IDIOMS`（line 76）仍把 `非但` 當 idiom 去除；`norm_text`（line 34–35）只做 NFKC，未移除 Cf；無 re-assertion／coordinated-object 邏輯。
- 本席以 deepcopy 單列 mutation 實測（記憶體內，不寫檔）：把 `Cedar 不是候選，而是現行政策引擎。`、`Cedar 非但被採用，更是現行政策引擎。`、`Cedar 非現行政策引擎不可。` 附加到 Release Gate definition，`check_registry` 只報 `DEFINITION_MISMATCH_FROM_REFERENCE`，**`OLD_WORDING_IN_DEFINITION` 不觸發**；`Ce\u200bdar 是現行政策引擎。` 因 `term_pos` 找不到 term 亦不觸發。
- 這些 mutation 仍被 reference fingerprint 抓到（17/17 caught、baseline 0 violations），所以 **must-pass (a) 維持 PASS**；受影響的只是 `OLD_WORDING_IN_DEFINITION` 作為「獨立規則」的正確性。修法：把 drift 的硬化同步移植，或明示移除該獨立規則（由 fingerprint 承接）。

## 4. R9-02 與 R8 回歸核實（維持已修）

- **R9-02**：`evidence/residual-ledger-v1.1.json` 4 筆（R-T3-01／02／04／05B），每筆 26 個必要欄位＋`four_fields` 4 鍵；9 個 `evidence_refs`。R-T3-05B 第二 ref `../TRACK3-EXTRACTION-BASELINE-2026-12-28/source-archive/SOURCE-ARCHIVE-RECEIPT.json` 由 ROOT 解析存在。複核開始時 8/9 存在，第 9 個是 R-T3-01 的 `second-seat/VERDICT.json`（前輪 verdict 已歸檔到 `round-10-fail/`）；本席寫入本輪 `VERDICT.json` 後 **9/9 可解析**（已驗證）。`scripts/15_residual_sync.py:139-144` 有 all-refs assert。v1 ledger additive sync 亦在（R-T3-01 `PENDING_SECOND_SEAT`、R-T3-05 `CLOSED_ACL_LANDED`、R-T3-02/04 同步）。
- **R8-02/R8-03**：`interfaces/S3.md` 寫 306；stale-number scan 0 hits（本席另 broad scan 亦 0 stale）。kernel request 96 rows、sample_id 96 unique、逐列 `canonical_name/definition/category` 與現行 registry **0 mismatch**；檔案 sha256＝`b38d90da9531423438432313c2f5ba9f7f8c6d345b0478224a507e733d0218dd`＝review `request_sha256`；96 judgments＝**56 true／40 false**，sample_id 全對齊；registry kernel consumer pairs 與 56 true pairs **完全相等**（K-DELEGATION-DECAY 11／K-PERMIT-INTERCEPTION 5／K-EFFECT-RECONCILIATION 13／K-EVOLUTION-ELIGIBILITY 27；54 concepts），40 false pairs 0 leak、無非法 kernel ref。consumer review 184 judgments 全 aligns=true、`evidence/consumer-alignment.json` n=184/effective 184/aligned 184/violations=[]；matrix review 20 judgments 全 entails=true、cell_id 與 20 格一致。main consumer review 檔案 `state/consumer-alignment-independent-review.json` 為 184/184；`round7` 存檔為 183 true/1 false（未被 script 07 引用，僅歷史檔）。

## 5. 其他獨立重算明細（摘要）

- **v1 不變**：v1 pack 16 檔全量重算 sha256＋bytes 對 manifest 全符，digest＝`sha256:739405603b835538a87647b9bafab5b027e8522b59e428a4de769189879a12f5`；manifest sha＝`522484a20ca53c2e00b70c6ac945d363432a3b171ff1dc5aa0b1e51f77581041`；v1 sqlite 173,554 concepts、v1 registry 6,918 rows。源礦 5,985 檔 0 mismatch、tree digest 與 pinned 相符。
- **v1.1 本體**：306 有效收養、85 真別名；11 個新概念（無 legacy id）；295 個有 legacy id，map 295/295 指向自身 C11 且 name 一致；`primary_item_id` 分佈 L0 269／PACK40 23／OWNER-INSTRUCTION 7／V3-STANDARD 5／PACK39 1／RESEARCH-01 1，無 `PACK39/40` 合成、無 line 0、locator 格式全合法。
- **blind answer**：raw v15 14/14、0 UNKNOWN、missing_keywords 全空。
- **threshold**：18 unique；TH-01 SUPERSEDED_RECORD_ONLY、TH-09/13/16 CLEARED_AS_QUOTA、TH-07 **PENDING_POST_SECOND_SEAT**、其餘 RETAINED／RETAINED_STRENGTHENED 等。
- **provenance**：26 scripts sha/bytes 全符（與 directory 26 `.py` 無差集）；`baseline-v1.1/D-selfchecks-v1.1.json` 與 `evidence/d-selfchecks-v11.json` 位元組相同。
- **治理／介面**：`VERSION-GOVERNANCE.md`、`CHANGE-CLASSIFICATION.tsv`、`PROOF-STRENGTH-MATRIX.tsv`、`DISCUSSION-DRAFT-NO-STANDING.md`、`FLYWHEEL-INTERFACE.md`、`interfaces/*`、`drift/WORK-ORDER-CITATION-FORMAT.md` 均存在且與請求口徑一致；`namespace-carryover.tsv` 8 rows 與 `evidence/namespace-carryover.json` 一致。

## 6. 結論與條件

1. **pass=false**：不得把 round-11 candidate 呈報 Owner 接受；claim ceiling 維持 `TEST_ENV_ONLY`、`host_authenticity_verified=false`、`production_release=false`。
2. **必要修補**：修 R11-01（sentence-level polarity，而非列舉 connector；bound prefix bare `非`；`同`／`、` 協調；補 BAD/GOOD 控制進官方套件）；修 R11-02（同步硬化 `checker_v11.py` negated() 或移除該獨立規則）。
3. 修完後重跑官方套件、baseline lint、漂移五數、provenance trace、rule-scan、D selfchecks，並在 scripts 凍結後重生 `provenance-v1.1.json`；再請 fresh 第二席複核。
4. 已核實修好且不重開：R9-02、R8-02/R8-03、(a)(b)(c)(d)(e)(g) 全部獨立重算通過；TH-07 PENDING、namespace 8、residual 逐筆、interface／governance／三份獨立審查證據均核實。
5. 殘餘 ref 注意：本輪 `second-seat/VERDICT.json` 存在時 9/9 可解析；依往例歸檔到 `second-seat/round-11-fail/` 後需 additive 重跑 `15_residual_sync.py`（於 pass 後 finalize 流程）。
