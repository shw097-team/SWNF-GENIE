# 第二席 checker 複核請求（round-12）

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

## Round-11 findings 已修補（R11-01..R11-02）
- **R11-01（drift sentence polarity / coordination / bare 非）**：
  - suffix 否定改為**整句極性**檢查：`has_later_positive()` 掃同一句在目前子句之後的每個逗號/分號子句；若任一後續子句不含任何否定線索，即視為正面再斷言，不豁免該 loser term。這覆蓋 `是/且/並/而係/而為/現為/目前是/已經/同時/並且/亦/仍/依然/現行政策引擎仍是它/就是它` 等全部 R11 反例。
  - 另加 `suffix_tail_reasserts()`：即使否定片語後同子句接 `是/為/且/並/亦/仍/更/已經/現為/目前/同時/並且/就是` 也拒絕豁免（遮住無逗號的 run-on 反例）。
  - 移除 prefix 裸 `非`（`(?:無|未)$` only）；另加 double-negation guard：`pre_clean.endswith("非")` 且 suffix 以 `不可/莫屬/不行/不成` 開頭時直接視為 assertion，擋住 `非 X 不可`、`非 X 莫屬`。
  - `同` 加入 coordination（`Cedar 同 OPA 均未採用`、`Cedar 同 OPA 都不是…`）；prefix coordinated object list 保留 `、` 並支援 `或/與/和/及/以及/、/同`（`禁止採用 Cedar、OPA 作為…`）；copular 再斷言仍擋（`不是 OPA 或 Cedar 是…`）。
  - R11 全部 27 個 BAD probes + 3 個 GOOD probes 已加入官方 injections。現況 **101/101（83 BAD 全擋、18 GOOD 全放行）**；baseline lint 0；漂移五數 0；provenance trace 落盤。
- **R11-02（checker_v11 同步硬化）**：`checker_v11.py` 的 `norm_text()` 加 Cf zero-width 移除 + NFKC；`negated()` 同步移植 term-scoped prefix、suffix 整句極性、非但/非得/非常、double-negation、coordination、fullwidth/zero-width；mutation_suite 新增 4 個 negative mutations（reassertion、非但、非…不可、zero-width）。現況 checker baseline 0 violations、**21/21** mutations caught。

## 先前 rounds 已保留的修補
- R9-02：R-T3-05B evidence_ref 可解析；residual 9/9 refs resolve。
- R8-02/R8-03：S3 306、stale scan 擴充 0 hits；kernel request sha 綁定 + 96 fresh judgments 56 true/40 false + registry kernel pairs exact 56（11/5/13/27）。
- 306 有效收養、85 真別名；2 false synonym 恢復；4 KEEP→MERGE 真別名 clause 保全 + supporting_locators；20 格矩陣 20/20 獨立審查；locator 306/306 + 6 negative controls；短 comma clause 切分；TH-07 `PENDING_POST_SECOND_SEAT`。
- `12_baseline_metadata.py` 最後重跑，provenance 26 個 script hash/bytes 全對齊；D selfchecks pass；v1 bytes/pack digest 與 source tree digest 未變；baseline doc 自 blind v15 後未改（hash 不變）。

## 目前候選事實（請自行核實）
- v1 pack digest 不變：`sha256:739405603b835538a87647b9bafab5b027e8522b59e428a4de769189879a12f5`；source tree digest 不變，5,985 檔 0 mismatch；源礦 ACL DENY 寫入／刪除、讀取保留。
- v1.1：**306** 有效收養、**85** 真別名、0 alias_norm 重複、0 canonical-self alias；全 173,554 v1 ID 映射（KEEP_ADOPT 292、MERGE_INTO 70、DOWNGRADE_TO_PROVENANCE_ONLY 736、PROMOTED_TO_ADOPTED 3、RETAIN_AS_PROVENANCE_ONLY 172,411、其他舊狀態 42）；agent KEEP 被降 0。
- 衝突 21 條全 RESOLVED、未決 0；20 格矩陣 DIRECT 9／PARTIAL 8／N/A 3；threshold 18（TH-07 PENDING）；namespace 8 沿用。
- checker：full semantic reference baseline 0 violations；**21** mutations 全抓（含 5 類語意錯誤、unreferenced row、deletion、preposed decoy、R11 negation mutants）。
- conflict regression：21/21 PASS；5/5 negative selftests pass。
- drift：**101/101（83 BAD／18 GOOD）**；baseline lint 0；漂移五數 0；provenance trace 落盤。
- locator：306/306，6 negatives 全拒；chapter-consistency 0 mismatch；stale-number-scan 0 hits；rule-scan all-zero；D-selfchecks pass。
- blind answer：`state/blind-answer-raw-v15.md`，fresh read-only 只讀 BASELINE-V1.1.md 與問題集，**14/14、0 UNKNOWN**。
- 深提取：2,309 正本＋76 near-dup；114,599 列；dynamics 2,555 preserved／78 flagged／28 guardrail；raw digest 與 state TSV 一致。

## 必核 must-pass (a)–(h)
- (a) checker 變異鑑別力：獨立重跑 baseline 與 mutation；確認語意錯誤、unreferenced row、deletion、preposed decoy、negation mutants 全抓；full reference 0 violations。
- (b) 分層誤處置率：v1 盲抽各層 n/effective n/率與 >5% 整批退回成立；v1.1 306 條有無確認誤處置；兩條 false-synonym 恢復與其餘 4 條 KEEP→MERGE 的 clause 保全。
- (c) 變體殘留：alias norm 去重、canonical-self alias、多目標、正本衝突、漏合併、升格 map 一致性；S3 與其他現行文件無 stale 304/88/86/91 數字。
- (d) 追溯覆蓋：306 全入文；21 衝突與 20 格全覆蓋；每主張 concept_id＋locator＋digest；20 格獨立語意審查 20/20；locator 語意 clause support（含 supporting_locators）；章節 cross-ref。
- (e) 矛盾掃描＋盲答：21/21 答案內容計分；盲答 v15 14/14、0 UNKNOWN；UNKNOWN 不升格 PASS。
- (f) 漂移執法：bad injections 全擋（101/101，含整句極性再斷言、非但、非…不可、zero-width、full-width、term-scoped、重複 occurrence、known-CF、preposed decoy）、good controls 全放行（含 同/、/或 coordination 與 coordinated negation）、baseline lint 0、provenance trace 落盤。
- (g) D 三查、全表規則掃描、locator 回歸、source ACL、v1 pack digest 未變、deep-extraction raw digest、stale-number scan、provenance hash 對齊、residual evidence_refs 全部可解析。
- (h) 你的獨立 verdict；另核 threshold 18（TH-07 PENDING 不冒充 PASS）、namespace 8、殘餘逐筆處置、接口、版本治理、consumer/kernel/matrix 獨立審查證據（kernel request sha、96 judgments、56 retained）與 residual-ledger 同步。

## 只可寫
- `second-seat/SECOND-SEAT-REVIEW.md`
- `second-seat/VERDICT.json`（schema `SWNF-T3-V11-SECOND-SEAT-VERDICT/1`，含 `pass`、`must_pass` a–h boolean、`concepts_reviewed`、`misdisposition_found`、`findings`、`conditions`、`claim_ceiling=TEST_ENV_ONLY`）
- `second-seat/review-findings.tsv`（如發現問題）

不得修改 baseline-v1、v1.1、evidence、scripts、state 或其他檔案；不得對外發布；不得讀取本票以外的 secret/憑證。請獨立複核，仍不得放水；若仍有 must-pass 不過，`pass=false` 並列 findings。
