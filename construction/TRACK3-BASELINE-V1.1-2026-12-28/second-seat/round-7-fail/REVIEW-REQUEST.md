# 第二席 checker 複核請求（round-7，最終候選）

你是獨立第二席 checker（fresh read-only）。maker session 不得自判過門；你的 verdict 決定 v1.1 是否可呈報 Owner 接受。請以目前檔案為唯一受測版本，自行重算／重跑關鍵檢查，不接受自報數字。複核期間 maker 不再改檔（除你寫入本目錄的產物）。

## 必讀
- `baseline-v1.1/BASELINE-V1.1.md`（304 收養概念本體）
- `baseline-v1.1/concept-registry-v1.1.tsv`、`concept-aliases-v1.1.tsv`、`concept-map-v1-to-v1.1.tsv`
- `baseline-v1.1/conflicts-v1.1.tsv`、`conflict-regression-v1.1.json`、`contract-matrix-v1.1.tsv`、`traceability-matrix-v1.1.tsv`
- `baseline-v1.1/threshold-table-v1.1.tsv`、`interface-contract-v1.1.json`、`ledger-semantics-v1.1.json`、`D-selfchecks-v1.1.json`
- `evidence/semantic-audit.json`、`checker-v11.json`、`deep-extraction.json`、`name-dynamics.json`、`consumer-alignment.json`
- `evidence/drift-enforcement.json`、`rule-scan.json`、`locator-regression.json`、`source-acl.json`、`blind-answer.json`、`conflict-answer-scoring-selftest.json`、`chapter-consistency.json`、`stale-number-scan.json`、`legacy-map-consistency.json`
- `state/blind-answer-raw-v11.md`、`state/consumer-alignment-independent-review.json`、`state/kernel-alignment-independent-review.json`
- `governance/`、`interfaces/`、`drift/`、`evidence/residual-ledger-v1.1.json`

## Round-6 findings 已修補（R6-01..R6-12）
- **R6-01**：`提取升級基線` 定義改為源礦完整提取、處置、語意升級而成的**凍結版本／B 現行雙物件之一／日常唯一引用面**；anchor 重錨 `PACK40:61-64`。不再寫成治理規則。
- **R6-02**：`人格核引擎` 定義保留「目前十二角融核引擎未明確實作 L 軸；L 軸由 ASCE-7A 負責；AURORA 若要成為認知引擎應補充 L 軸記錄」的條件式缺口，不再寫成要求實作。
- **R6-03**：`CF-12` 的 `winner_terms`/`winner_concept_ids` 改綁 `凍結設計基線` `C11-7d50c20a9ff0`（`PACK40:61`）；`conflicts-v1.1.tsv`、`conflict-regression-v1.1.json`、BASELINE §9 與 traceability 已同步；答案內容計分保留。
- **R6-04**：三條 provenance false-negative 升格（`C-29678de7e25e`→`C11-c07c0bce095d`、`C-d7b2be7bd6ee`→`C11-a533718fc45f`、`C-d11eb709ffee`→`C11-05f11665cd43`）在 concept-map 改為 `PROMOTED_TO_ADOPTED`；`legacy-map-consistency.json` 0 mismatch，rule-scan 加入 legacy ID 一致性檢查。
- **R6-05**：alias 以 symbol-aware normalization 對 canonical 自身去重；`Ordered mechanism` 與 `Failure → recovery` 已移除；alias 88 列／88 distinct norm；checker 新增 `ALIAS_EQUALS_CANONICAL`，baseline 0 違規。
- **R6-06**：BASELINE §2 品質門句改引 `無配額分配（成本只記錄）`（並標 TH-04／TH-15）；版本治理句移除無關的提取／封存引用；重建正文。
- **R6-07**：drift 對每個 loser term 檢查**所有 occurrence**，不再只看第一個；CF 豁免改為只豁免與 `BASELINE-V1.1.md §9` 官方衝突表列**完全相同**的行；新增重複 occurrence、known-CF malicious row 四型 bad injections。目前 34/34（31 bad＋3 good），baseline lint 0，漂移五數 0。
- **R6-08**：`C-0dd29cfabb0c`/`C-402ee73d9e35` 的 reason 修正為 `duplicate of 禁止 blind retry`；reason-target guard 改對照**最終 canonical target**，0 failures；curation-decisions 已同步。
- **R6-09**：kernel 關鍵字改 word-boundary（`lease` 不再命中 `release`）；kernel 對位獨立審查 96 條既存連結，只保留 58 條 true；consumer 對位由 fresh read-only reviewer 在**隱藏 declared consumers**下審查 182 條角色所屬 mapped concepts（全部 true，0 false）；`consumer-alignment.json` ok=true、matrix 20 格 reason trace 全 true。
- **R6-10**：`residual-ledger-v1.1.json` 已納入 `R-T3-01`（PROPOSED、四欄位齊），note 不再誤稱已關；第二席過門後 `15_residual_sync.py` 才會同步 CLOSED。
- **R6-11**：`03_deep_extract.py` 改 hash 原始 bytes；`deep-extraction.json` 的兩個 digest 與 raw file sha256 一致並標 `hash_algorithm=raw-file-bytes-sha256`；TH-15 evidence 改指存在之 `evidence/checker-v11.json`。
- **R6-12**：locator 規則改要求 cited line/range **支持每一 material definition clause**（去 name/alias 後比對）；另外重錨 AES→`PACK40:125`、修補投影→`L0-001495:783-788`、PAVE/IOEL/CAME/SPFR/LAFE→`PACK40:119-123`；並對 40+ 定義逐條移除無來源支撐的 clause 或改列來源英文詞。`08_name_dynamics.py` 304/304 pass，4 個 title/name-only/pain-point negative controls 全拒。

## 目前候選事實（請自行核實）
- v1 pack digest 不變：`sha256:739405603b835538a87647b9bafab5b027e8522b59e428a4de769189879a12f5`；source tree digest 不變，5,985 檔 0 mismatch；源礦 ACL DENY 寫入／刪除、讀取保留。
- v1.1：304 有效收養、88 真別名、0 alias_norm 重複、0 canonical-self alias；全 173,554 v1 ID 映射（KEEP_ADOPT 290、MERGE_INTO 72、DOWNGRADE 736、PROMOTED_TO_ADOPTED 3、RETAIN_AS_PROVENANCE_ONLY 172,411、其他舊狀態 42）；agent KEEP 被降 0。
- 衝突 21 條全 RESOLVED、未決 0；20 格矩陣 DIRECT 9／PARTIAL 8／N/A 3；threshold 18；namespace 8 沿用。
- checker：full semantic reference baseline 0 violations；17 mutations 全抓（含 deleted row、unreferenced row、preposed decoy）。
- conflict regression：21/21 PASS 以 rendered §9 內容計分；5/5 negative selftests pass。
- drift：34/34；provenance trace 落盤；baseline lint 0；五數 0。
- locator：304/304，含 4 個 negative controls 全拒；chapter-consistency 0 mismatch；stale-number-scan 0 hits。
- 最新盲答：`state/blind-answer-raw-v11.md`，fresh read-only 讀最終正文，14/14、0 UNKNOWN。

## 必核 must-pass (a)–(h)
- (a) checker 變異鑑別力：獨立重跑 baseline 與 mutation；確認 5 類語意錯誤、unreferenced row、deletion、preposed decoy 全抓；full reference 0 violations。
- (b) 分層誤處置率：v1 盲抽各層 n/effective n/率與 >5% 整批退回成立；v1.1 304 條有無確認誤處置；素材更正（R6-01/02）與升格映射一致。
- (c) 變體殘留：alias norm 去重、canonical-self alias、多目標、正本衝突、漏合併、升格 map 一致性。
- (d) 追溯覆蓋：304 全入文；21 衝突與 20 格全覆蓋；每主張 concept_id＋locator＋digest；CF-12 winner 綁定、locator 語意 clause support、章節 cross-ref。
- (e) 矛盾掃描＋盲答：21/21 答案內容計分；盲答 v11 14/14、0 UNKNOWN；UNKNOWN 不升格 PASS。
- (f) 漂移執法：bad injections 34/34 全擋（含重複 occurrence、known-CF、preposed decoy）、good controls 放行、baseline lint 0、provenance trace 落盤。
- (g) D 三查、全表規則掃描、locator 回歸、source ACL、v1 pack digest 未變、deep-extraction raw digest、stale-number scan。
- (h) 你的獨立 verdict；另核 threshold 18、namespace 8、殘餘逐筆處置、接口、版本治理、consumer/kernel 對位獨立審查證據。

## 只可寫
- `second-seat/SECOND-SEAT-REVIEW.md`
- `second-seat/VERDICT.json`（schema `SWNF-T3-V11-SECOND-SEAT-VERDICT/1`，含 `pass`、`must_pass` a–h boolean、`concepts_reviewed`、`misdisposition_found`、`findings`、`conditions`、`claim_ceiling=TEST_ENV_ONLY`）
- `second-seat/review-findings.tsv`（如發現問題）

不得修改 baseline-v1、v1.1、evidence、scripts、state 或其他檔案；不得對外發布；不得讀取本票以外的 secret/憑證。請獨立複核，仍不得放水；若仍有 must-pass 不過，`pass=false` 並列 findings。
