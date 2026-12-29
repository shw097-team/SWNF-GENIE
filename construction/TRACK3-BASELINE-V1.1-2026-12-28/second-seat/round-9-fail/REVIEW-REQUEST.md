# 第二席 checker 複核請求（round-9，最終候選）

你是獨立第二席 checker（fresh read-only）。maker session 不得自判過門；你的 verdict 決定 v1.1 是否可呈報 Owner 接受。請以目前檔案為唯一受測版本，自行重算／重跑關鍵檢查，不接受自報數字。複核期間 maker 不再改檔（除你寫入本目錄的產物）。

## 必讀
- `baseline-v1.1/BASELINE-V1.1.md`（306 收養概念本體）
- `baseline-v1.1/concept-registry-v1.1.tsv`、`concept-aliases-v1.1.tsv`、`concept-map-v1-to-v1.1.tsv`
- `baseline-v1.1/conflicts-v1.1.tsv`、`conflict-regression-v1.1.json`、`contract-matrix-v1.1.tsv`、`traceability-matrix-v1.1.tsv`
- `baseline-v1.1/threshold-table-v1.1.tsv`、`interface-contract-v1.1.json`、`ledger-semantics-v1.1.json`、`D-selfchecks-v1.1.json`、`provenance-v1.1.json`
- `evidence/semantic-audit.json`、`checker-v11.json`、`deep-extraction.json`、`name-dynamics.json`、`consumer-alignment.json`、`curation-summary.json`
- `evidence/drift-enforcement.json`、`rule-scan.json`、`locator-regression.json`、`source-acl.json`、`blind-answer.json`、`chapter-consistency.json`、`stale-number-scan.json`、`legacy-map-consistency.json`、`residual-ledger-v1.1.json`
- `state/blind-answer-raw-v14.md`、`state/consumer-alignment-independent-review.json`、`state/kernel-alignment-independent-review.json`、`state/kernel-alignment-review-request.json`、`state/matrix-alignment-independent-review.json`、`state/matrix-alignment-review-request.json`
- `governance/`、`interfaces/`（含 `interfaces/S3.md`）、`drift/`

## Round-8 findings 已修補（R8-01..R8-03）
- **R8-01（drift term-scoped negation）**：`09_drift_enforcement.py` 的 `negated()` 不再把任何前 30 字內的否定詞當成對後面 term 的否定：
  - prefix 否定必須直接綁到 term（中間只容許空白、標點、限定詞與 `的` 修飾語；不得夾帶其他 loser term 或 只有／除非／除了／僅／隨後／是… 等 scope breaker）。
  - suffix 支援 `都/均/皆` 與 coordinated negation（`Cedar 與 OPA 都不是…`、`Cedar、OPA 均不是…`）。
  - 新增 reviewer 指出的 5 個 BAD injections：不是 OPA 只有 Cedar／不採用 OPA 除非 Cedar／禁止 OPA 除了 Cedar／不採用 OPA 僅 Cedar／撤回 OPA 隨後 Cedar；新增 2 個 GOOD coordinated-negation controls。
  - 現況 **46/46**（40 BAD 全擋、6 GOOD 全放行；之前請求誤寫 36 BAD/3 GOOD 已更正），baseline lint 0 違規，漂移五數全 0，provenance trace 落盤。
- **R8-02（S3 stale 304）**：`interfaces/S3.md` 已改為 306 有效收養；`12_baseline_metadata.py` 的 stale-number scan 已擴充，會抓 stale effective-adoption（304/300/195）、stale alias（88/86/91）與舊 195/11 數字。現況 `stale_number_hits=0`、`rule-scan all_zero_violations=true`。
- **R8-03（kernel review request stale）**：
  - `07_contract_alignment.py` 每次由**現行 registry** 重新產生 `state/kernel-alignment-review-request.json`（保留 96 個 sample_id→target_kernel frame），並要求 review output 的 `request_sha256` 與當次 request 檔案 bytes sha256 相符；不相符即不採用任何 kernel judgment。
  - 已取得 fresh independent read-only 對 96 列的完整重審：`state/kernel-alignment-independent-review.json` 含 `request_sha256=b38d90da9531423438432313c2f5ba9f7f8c6d345b0478224a507e733d0218dd`、96/96 judgments、**56 true / 40 false**。
  - 依 fresh review 更新 `04_curate_v11.py` 的 `KERNEL_REF_APPROVED`（移除 6 條不再 true 的連結、加入 4 條 fresh true 連結），重建 registry consumer_refs；現況 four_kernels：K-DELEGATION-DECAY 11／K-PERMIT-INTERCEPTION 5／K-EFFECT-RECONCILIATION 13／K-EVOLUTION-ELIGIBILITY 27，合計 56；kernel mapping sample **56/56**，`kernel_review_request_sha_match=true`。

## 先前 rounds 已保留的修補
- 306 有效收養；`Memory/RAG 污染` 與 `唯讀投影` 獨立；其餘 4 個 KEEP→MERGE 真別名已把雙方來源 clause 併入正本並加 `supporting_locators`；`v11_keep_to_merge_overrides_reaudited` 有 before/after。
- 20 格矩陣 cited concepts + required semantic terms + 20/20 獨立語意審查（`state/matrix-alignment-independent-review.json`）；`reason_trace_ok` 需 support-term 與獨立 entailment 都真。
- locator 306/306、6 個 negative controls 全拒；短 comma clause 一律切分；`施工控制投影` 重錨 `L0-000354:21492-21494`；`私有記憶` 定義縮回可支撐內容。
- TH-07 仍為 `PENDING_POST_SECOND_SEAT`（第二席 pass 後才執行封存讀回/還原並產生 receipt；本輪不宣稱完成）。
- `12_baseline_metadata.py` 最後重跑，provenance 26 個 script hash/bytes 全對齊；D selfchecks pass。

## 目前候選事實（請自行核實）
- v1 pack digest 不變：`sha256:739405603b835538a87647b9bafab5b027e8522b59e428a4de769189879a12f5`；source tree digest 不變，5,985 檔 0 mismatch；源礦 ACL DENY 寫入／刪除、讀取保留。
- v1.1：**306** 有效收養、**85** 真別名、0 alias_norm 重複、0 canonical-self alias；全 173,554 v1 ID 映射（KEEP_ADOPT 292、MERGE_INTO 70、DOWNGRADE_TO_PROVENANCE_ONLY 736、PROMOTED_TO_ADOPTED 3、RETAIN_AS_PROVENANCE_ONLY 172,411、其他舊狀態 42）；agent KEEP 被降 0。
- 衝突 21 條全 RESOLVED、未決 0；20 格矩陣 DIRECT 9／PARTIAL 8／N/A 3；threshold 18（TH-07 PENDING）；namespace 8 沿用。
- checker：full semantic reference baseline 0 violations；**17** mutations 全抓（含 deleted row、unreferenced row、preposed decoy）。
- conflict regression：21/21 PASS；5/5 negative selftests pass。
- drift：**46/46**（40 BAD／6 GOOD）；baseline lint 0；漂移五數 0；provenance trace 落盤。
- locator：306/306，6 negatives 全拒；chapter-consistency 0 mismatch；stale-number-scan 0 hits；rule-scan all-zero；D-selfchecks pass。
- blind answer：`state/blind-answer-raw-v14.md`，fresh read-only 只讀 BASELINE-V1.1.md 與問題集，**14/14、0 UNKNOWN**。
- 深提取：2,309 正本＋76 near-dup；114,599 列；dynamics 2,555 preserved／78 flagged／28 guardrail；raw digest 與 state TSV 一致。

## 必核 must-pass (a)–(h)
- (a) checker 變異鑑別力：獨立重跑 baseline 與 mutation；確認 5 類語意錯誤、unreferenced row、deletion、preposed decoy 全抓；full reference 0 violations。
- (b) 分層誤處置率：v1 盲抽各層 n/effective n/率與 >5% 整批退回成立；v1.1 306 條有無確認誤處置；兩條 false-synonym 恢復與其餘 4 條 KEEP→MERGE 的 clause 保全。
- (c) 變體殘留：alias norm 去重、canonical-self alias、多目標、正本衝突、漏合併、升格 map 一致性；S3 與其他現行文件無 stale 304/88/86/91 數字。
- (d) 追溯覆蓋：306 全入文；21 衝突與 20 格全覆蓋；每主張 concept_id＋locator＋digest；20 格獨立語意審查 20/20；locator 語意 clause support（含 supporting_locators）；章節 cross-ref。
- (e) 矛盾掃描＋盲答：21/21 答案內容計分；盲答 v14 14/14、0 UNKNOWN；UNKNOWN 不升格 PASS。
- (f) 漂移執法：bad injections 全擋（46/46，含 contrastive negation、term-scoped prefix、重複 occurrence、known-CF、preposed decoy）、good controls 全放行（含 coordinated negation）、baseline lint 0、provenance trace 落盤。
- (g) D 三查、全表規則掃描、locator 回歸、source ACL、v1 pack digest 未變、deep-extraction raw digest、stale-number scan、provenance hash 對齊。
- (h) 你的獨立 verdict；另核 threshold 18（TH-07 PENDING 不冒充 PASS）、namespace 8、殘餘逐筆處置、接口、版本治理、consumer/kernel/matrix 獨立審查證據（kernel request sha、96 judgments、56 retained）與 residual-ledger 同步。

## 只可寫
- `second-seat/SECOND-SEAT-REVIEW.md`
- `second-seat/VERDICT.json`（schema `SWNF-T3-V11-SECOND-SEAT-VERDICT/1`，含 `pass`、`must_pass` a–h boolean、`concepts_reviewed`、`misdisposition_found`、`findings`、`conditions`、`claim_ceiling=TEST_ENV_ONLY`）
- `second-seat/review-findings.tsv`（如發現問題）

不得修改 baseline-v1、v1.1、evidence、scripts、state 或其他檔案；不得對外發布；不得讀取本票以外的 secret/憑證。請獨立複核，仍不得放水；若仍有 must-pass 不過，`pass=false` 並列 findings。
