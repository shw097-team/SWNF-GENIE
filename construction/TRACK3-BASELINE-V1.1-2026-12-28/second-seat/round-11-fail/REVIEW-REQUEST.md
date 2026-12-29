# 第二席 checker 複核請求（round-11）

你是獨立第二席 checker（fresh read-only）。maker session 不得自判過門；你的 verdict 決定 v1.1 是否可呈報 Owner 接受。請以目前檔案為唯一受測版本，自行重算／重跑關鍵檢查，不接受自報數字。複核期間 maker 不再改檔（除你寫入本目錄的產物）。

## 必讀
- `baseline-v1.1/BASELINE-V1.1.md`（306 收養概念本體）
- `baseline-v1.1/concept-registry-v1.1.tsv`、`concept-aliases-v1.1.tsv`、`concept-map-v1-to-v1.1.tsv`
- `baseline-v1.1/conflicts-v1.1.tsv`、`conflict-regression-v1.1.json`、`contract-matrix-v1.1.tsv`、`traceability-matrix-v1.1.tsv`
- `baseline-v1.1/threshold-table-v1.1.tsv`、`interface-contract-v1.1.json`、`ledger-semantics-v1.1.json`、`D-selfchecks-v1.1.json`、`provenance-v1.1.json`
- `evidence/semantic-audit.json`、`checker-v11.json`、`deep-extraction.json`、`name-dynamics.json`、`consumer-alignment.json`、`curation-summary.json`
- `evidence/drift-enforcement.json`、`rule-scan.json`、`locator-regression.json`、`source-acl.json`、`blind-answer.json`、`chapter-consistency.json`、`stale-number-scan.json`、`legacy-map-consistency.json`、`residual-ledger-v1.1.json`
- `state/blind-answer-raw-v15.md`、`state/consumer-alignment-independent-review.json`、`state/kernel-alignment-independent-review.json`、`state/kernel-alignment-review-request.json`、`state/matrix-alignment-independent-review.json`、`state/matrix-alignment-review-request.json`
- `governance/`、`interfaces/`（含 `interfaces/S3.md`）、`drift/`

## Round-10 finding 已修補（R10-01）
- **R10-01（drift suffix term-scoped / sound negation）**：
  - `09_drift_enforcement.py` 的 suffix 判斷加入「後續再斷言」偵測：若否定子句後同一句有 `而是／但／仍／更／卻…` 等再接肯定述語（且非否定），該 loser term 不算被否定。這擋住 `Cedar 不是候選，而是現行政策引擎`、`Cedar 未被廢止，仍是現行政策引擎`、`Cedar 已被淘汰，但仍是現行政策引擎`。
  - `con` 的 `但` 加 negative lookbehind `(?<!非)(?<!不)`，`非但／不但` 不再被切成 `非`+`但`；`NEG_VERB` 移除裸 `非`（不再接受 `非…不可`、`非得`、`非常`）。
  - `norm()` 移除 Unicode Cf（U+200B 等 zero-width）後再做 NFKC；full-width 與 zero-width 變體都會被掃到（`ＯＰＡ`、`Ｃｅｄａｒ`、`Ce\u200bdar`、`OP\u200bA`）。
  - prefix 否定支援 coordinated object list（`禁止採用 Cedar 或 OPA 作為…`、`不得採用 Cedar 與 OPA`），但不跨越 copular re-assertion（`不是 OPA 或 Cedar 是…` 仍擋）。
  - 新增 10 個 BAD injections + 4 個 GOOD controls（含 R10 全部反例與 coordinated 例外）。現況 **71/71（56 BAD 全擋、15 GOOD 全放行）**；baseline lint 0；漂移五數 0；provenance trace 落盤。

## 先前 rounds 已保留的修補
- R9-02：R-T3-05B evidence_ref 改為可解析的 `../TRACK3-EXTRACTION-BASELINE-2026-12-28/source-archive/SOURCE-ARCHIVE-RECEIPT.json`；residual 9/9 evidence_refs 全部可解析。
- R8-02/R8-03：S3 306、stale scan 擴充（304/300/195、88/86/91）0 hits；kernel request 由現行 registry 生成並以 `request_sha256` 綁定 review；96 列 fresh review = 56 true/40 false；registry kernel consumer_refs 與 fresh true 56 條完全一致（11/5/13/27）。
- 306 有效收養、85 真別名；兩條 false synonym 已恢復；4 個 KEEP→MERGE 真別名已保全雙方 clause + supporting_locators；20 格矩陣 20/20 獨立語意審查；locator 306/306 + 6 negative controls；短 comma clause 切分；TH-07 仍為 `PENDING_POST_SECOND_SEAT`。
- `12_baseline_metadata.py` 最後重跑，provenance 26 個 script hash/bytes 全對齊；D selfchecks pass；baseline-v1 bytes/pack digest 與 source tree digest 未變。

## 目前候選事實（請自行核實）
- v1 pack digest 不變：`sha256:739405603b835538a87647b9bafab5b027e8522b59e428a4de769189879a12f5`；source tree digest 不變，5,985 檔 0 mismatch；源礦 ACL DENY 寫入／刪除、讀取保留。
- v1.1：**306** 有效收養、**85** 真別名、0 alias_norm 重複、0 canonical-self alias；全 173,554 v1 ID 映射（KEEP_ADOPT 292、MERGE_INTO 70、DOWNGRADE_TO_PROVENANCE_ONLY 736、PROMOTED_TO_ADOPTED 3、RETAIN_AS_PROVENANCE_ONLY 172,411、其他舊狀態 42）；agent KEEP 被降 0。
- 衝突 21 條全 RESOLVED、未決 0；20 格矩陣 DIRECT 9／PARTIAL 8／N/A 3；threshold 18（TH-07 PENDING）；namespace 8 沿用。
- checker：full semantic reference baseline 0 violations；**17** mutations 全抓（含 deleted row、unreferenced row、preposed decoy）。
- conflict regression：21/21 PASS；5/5 negative selftests pass。
- drift：**71/71（56 BAD／15 GOOD）**；baseline lint 0；漂移五數 0；provenance trace 落盤。
- locator：306/306，6 negatives 全拒；chapter-consistency 0 mismatch；stale-number-scan 0 hits；rule-scan all-zero；D-selfchecks pass。
- blind answer：`state/blind-answer-raw-v15.md`，fresh read-only 只讀 BASELINE-V1.1.md 與問題集，**14/14、0 UNKNOWN**。
- 深提取：2,309 正本＋76 near-dup；114,599 列；dynamics 2,555 preserved／78 flagged／28 guardrail；raw digest 與 state TSV 一致。

## 必核 must-pass (a)–(h)
- (a) checker 變異鑑別力：獨立重跑 baseline 與 mutation；確認 5 類語意錯誤、unreferenced row、deletion、preposed decoy 全抓；full reference 0 violations。
- (b) 分層誤處置率：v1 盲抽各層 n/effective n/率與 >5% 整批退回成立；v1.1 306 條有無確認誤處置；兩條 false-synonym 恢復與其餘 4 條 KEEP→MERGE 的 clause 保全。
- (c) 變體殘留：alias norm 去重、canonical-self alias、多目標、正本衝突、漏合併、升格 map 一致性；S3 與其他現行文件無 stale 304/88/86/91 數字。
- (d) 追溯覆蓋：306 全入文；21 衝突與 20 格全覆蓋；每主張 concept_id＋locator＋digest；20 格獨立語意審查 20/20；locator 語意 clause support（含 supporting_locators）；章節 cross-ref。
- (e) 矛盾掃描＋盲答：21/21 答案內容計分；盲答 v15 14/14、0 UNKNOWN；UNKNOWN 不升格 PASS。
- (f) 漂移執法：bad injections 全擋（71/71，含 term-scoped、suffix re-assertion、非但、非得、非常、非…不可、zero-width、full-width、重複 occurrence、known-CF、preposed decoy）、good controls 全放行（含 coordinated negation 與 coordinated object list）、baseline lint 0、provenance trace 落盤。
- (g) D 三查、全表規則掃描、locator 回歸、source ACL、v1 pack digest 未變、deep-extraction raw digest、stale-number scan、provenance hash 對齊、residual evidence_refs 全部可解析。
- (h) 你的獨立 verdict；另核 threshold 18（TH-07 PENDING 不冒充 PASS）、namespace 8、殘餘逐筆處置、接口、版本治理、consumer/kernel/matrix 獨立審查證據（kernel request sha、96 judgments、56 retained）與 residual-ledger 同步。

## 只可寫
- `second-seat/SECOND-SEAT-REVIEW.md`
- `second-seat/VERDICT.json`（schema `SWNF-T3-V11-SECOND-SEAT-VERDICT/1`，含 `pass`、`must_pass` a–h boolean、`concepts_reviewed`、`misdisposition_found`、`findings`、`conditions`、`claim_ceiling=TEST_ENV_ONLY`）
- `second-seat/review-findings.tsv`（如發現問題）

不得修改 baseline-v1、v1.1、evidence、scripts、state 或其他檔案；不得對外發布；不得讀取本票以外的 secret/憑證。請獨立複核，仍不得放水；若仍有 must-pass 不過，`pass=false` 並列 findings。
