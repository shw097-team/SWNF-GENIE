# 第二席 checker 複核請求（round-8，最終候選）

你是獨立第二席 checker（fresh read-only）。maker session 不得自判過門；你的 verdict 決定 v1.1 是否可呈報 Owner 接受。請以目前檔案為唯一受測版本，自行重算／重跑關鍵檢查，不接受自報數字。複核期間 maker 不再改檔（除你寫入本目錄的產物）。

## 必讀
- `baseline-v1.1/BASELINE-V1.1.md`（306 收養概念本體）
- `baseline-v1.1/concept-registry-v1.1.tsv`、`concept-aliases-v1.1.tsv`、`concept-map-v1-to-v1.1.tsv`
- `baseline-v1.1/conflicts-v1.1.tsv`、`conflict-regression-v1.1.json`、`contract-matrix-v1.1.tsv`、`traceability-matrix-v1.1.tsv`
- `baseline-v1.1/threshold-table-v1.1.tsv`、`interface-contract-v1.1.json`、`ledger-semantics-v1.1.json`、`D-selfchecks-v1.1.json`、`provenance-v1.1.json`
- `evidence/semantic-audit.json`、`checker-v11.json`、`deep-extraction.json`、`name-dynamics.json`、`consumer-alignment.json`、`curation-summary.json`
- `evidence/drift-enforcement.json`、`rule-scan.json`、`locator-regression.json`、`source-acl.json`、`blind-answer.json`、`chapter-consistency.json`、`stale-number-scan.json`、`legacy-map-consistency.json`、`residual-ledger-v1.1.json`
- `state/blind-answer-raw-v13.md`、`state/consumer-alignment-independent-review.json`、`state/kernel-alignment-independent-review.json`、`state/matrix-alignment-independent-review.json`、`state/matrix-alignment-review-request.json`
- `governance/`、`interfaces/`、`drift/`

## Round-7 findings 已修補（R7-01..R7-06）
- **R7-01（drift contrastive negation）**：`09_drift_enforcement.py` 的 `negated()` 已把對比連接詞（而是／然而／但是／可是／不過／反而／改用／改為／改採／而／但／卻）視為 clause 邊界，suffix 加入 延後／延遲／推遲／砍出／砍／退役／廢止。新增 4 個 contrastive bad injections + 1 個 negated-good control。現況 **39/39**（36 bad 全擋、3 good 放行），baseline lint 0 違規，漂移五數全 0。
- **R7-02（false synonyms + KEEP→MERGE re-audit）**：
  - `Memory/RAG 污染`（C-653ed4e15ef2→C11-24707e13abe6）與 `唯讀投影`（C-8e521a637f4f→C11-948306bacc5e）已各自恢復為獨立收養概念；false TRUE_ALIAS_SEALED 列已移除；map/registry/BASELINE/traceability 已重建。有效收養由 304→**306**。
  - 其餘 4 個 KEEP→MERGE 皆屬大小寫／空格／底線／單複數真別名（audit sidecar→Audit Sidecars、owner / checker→Owner/Checker、idempotency_key→Idempotency Key、retry_policy→Retry Policy）。已把兩邊來源概念的**每一 material clause** 併入正本定義，並在 registry 的 `supporting_locators` 逐條加入來源行（Owner/Checker 1 行、Idempotency Key 1 行、Retry Policy 2 行、Audit Sidecars 1 行）；`08_name_dynamics.py` 以 primary + supporting_locators 聯合驗證每一 clause。`evidence/curation-summary.json` 的 `v11_keep_to_merge_overrides_reaudited` 已列完整 before/after 定義與支持定位。
- **R7-03（20 格矩陣語意證據）**：`07_contract_alignment.py` 不再以關鍵字 hits 當作矩陣理由；20 格改用人工策劃的 cited concepts + required semantic support terms + **20/20 獨立語意審查**（`state/matrix-alignment-independent-review.json`，reviewer 只看 rationale 與 cited definitions、不看 keyword/support terms）。原始 v1 詳細理由保留在 `contract-matrix-v1.1.tsv` 的 `source_rationale_v1` 欄作為 provenance；被審查的 `rationale` 已改寫為 cited concepts 可蘊含的對位理由。`reason_trace_ok` 需同時通過 support-term 與獨立 entailment 兩項。現況 matrix 20/20 true、consumer 184/184、kernel 58/58、`consumer-alignment.json ok=true`。
- **R7-04（locator 短定義 comma clause）**：`08_name_dynamics.py` 一律按 `；;。，,|而是|但是|然而|並且|而且` 切 clause，不再依長度跳過逗號；`施工控制投影` 重錨 `L0-000354:21492-21494`；`私有記憶` 定義縮回源文可支撐的「私有記憶不應預設共享」；新增 2 個短逗號 clause 負控制。現況 **306/306**、6 個 negative controls 全拒。
- **R7-05（provenance 過時）**：所有 scripts 已凍結並最後重跑 `12_baseline_metadata.py`；`provenance-v1.1.json` 的 26 個 script hash/bytes（含 `run_all.py`）與現行檔案一致。
- **R7-06（TH-07 過度宣稱）**：`threshold-table-v1.1.tsv` 的 TH-07 已改為 `PENDING_POST_SECOND_SEAT`（明文：封存讀回＋還原演練於第二席過門後執行，第二席前不宣稱完成）；`evidence/source-acl.json` 與 `evidence/residual-ledger-v1.1.json` 的補償文字同步改 PENDING。封存將在第二席 pass 後才執行並產生 receipt。

## 目前候選事實（請自行核實）
- v1 pack digest 不變：`sha256:739405603b835538a87647b9bafab5b027e8522b59e428a4de769189879a12f5`；source tree digest 不變，5,985 檔 0 mismatch；源礦 ACL DENY 寫入／刪除、讀取保留。
- v1.1：**306** 有效收養、**85** 真別名、0 alias_norm 重複、0 canonical-self alias；全 173,554 v1 ID 映射（KEEP_ADOPT 292、MERGE_INTO 70、DOWNGRADE_TO_PROVENANCE_ONLY 736、PROMOTED_TO_ADOPTED 3、RETAIN_AS_PROVENANCE_ONLY 172,411、其他舊狀態 42）；agent KEEP 被降 0。
- 衝突 21 條全 RESOLVED、未決 0；20 格矩陣 DIRECT 9／PARTIAL 8／N/A 3；threshold 18（TH-07 PENDING）；namespace 8 沿用。
- checker：full semantic reference baseline 0 violations；**17** mutations 全抓（含 deleted row、unreferenced row、preposed decoy）。
- conflict regression：21/21 PASS；5/5 negative selftests pass。
- drift：**39/39**；provenance trace 落盤；baseline lint 0；五數 0。
- locator：306/306，含 6 個 negative controls 全拒；chapter-consistency 0 mismatch；stale-number-scan 0 hits；rule-scan `all_zero_violations=true`；D-selfchecks `all_pass=true`。
- blind answer：`state/blind-answer-raw-v13.md`，fresh read-only 讀最終正文（只讀 baseline-v1.1/BASELINE-V1.1.md 與問題集），**14/14、0 UNKNOWN**。
- 深提取：2,309 正本＋76 near-dup；114,599 列；dynamics 2,555 preserved／78 flagged／28 guardrail；raw digest 與 state TSV 一致。

## 必核 must-pass (a)–(h)
- (a) checker 變異鑑別力：獨立重跑 baseline 與 mutation；確認 5 類語意錯誤、unreferenced row、deletion、preposed decoy 全抓；full reference 0 violations。
- (b) 分層誤處置率：v1 盲抽各層 n/effective n/率與 >5% 整批退回成立；v1.1 306 條有無確認誤處置；兩條 false-synonym 恢復與其餘 4 條 KEEP→MERGE 的 clause 保全。
- (c) 變體殘留：alias norm 去重、canonical-self alias、多目標、正本衝突、漏合併、升格 map 一致性。
- (d) 追溯覆蓋：306 全入文；21 衝突與 20 格全覆蓋；每主張 concept_id＋locator＋digest；20 格獨立語意審查 20/20；locator 語意 clause support（含 supporting_locators）；章節 cross-ref。
- (e) 矛盾掃描＋盲答：21/21 答案內容計分；盲答 v13 14/14、0 UNKNOWN；UNKNOWN 不升格 PASS。
- (f) 漂移執法：bad injections 全擋（39/39，含 contrastive negation、重複 occurrence、known-CF、preposed decoy）、good controls 放行、baseline lint 0、provenance trace 落盤。
- (g) D 三查、全表規則掃描、locator 回歸、source ACL、v1 pack digest 未變、deep-extraction raw digest、stale-number scan、provenance hash 對齊。
- (h) 你的獨立 verdict；另核 threshold 18（TH-07 PENDING 不冒充 PASS）、namespace 8、殘餘逐筆處置、接口、版本治理、consumer/kernel/matrix 獨立審查證據、residual-ledger 同步。

## 只可寫
- `second-seat/SECOND-SEAT-REVIEW.md`
- `second-seat/VERDICT.json`（schema `SWNF-T3-V11-SECOND-SEAT-VERDICT/1`，含 `pass`、`must_pass` a–h boolean、`concepts_reviewed`、`misdisposition_found`、`findings`、`conditions`、`claim_ceiling=TEST_ENV_ONLY`）
- `second-seat/review-findings.tsv`（如發現問題）

不得修改 baseline-v1、v1.1、evidence、scripts、state 或其他檔案；不得對外發布；不得讀取本票以外的 secret/憑證。請獨立複核，仍不得放水；若仍有 must-pass 不過，`pass=false` 並列 findings。
