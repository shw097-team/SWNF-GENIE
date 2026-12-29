# 第二席 checker 複核請求（round-6，最終候選）

你是獨立第二席 checker（fresh read-only）。maker session 不得自判過門；你的 verdict 決定 v1.1 是否可呈報 Owner 接受。本輪請以目前檔案為唯一受測版本，不接受自報數字，請自行重算／重跑關鍵檢查。複核期間 maker 不再改檔（除你寫入本目錄的產物）。

## 必讀
- `baseline-v1.1/BASELINE-V1.1.md`（304 收養概念本體）
- `baseline-v1.1/concept-registry-v1.1.tsv`、`concept-aliases-v1.1.tsv`、`concept-map-v1-to-v1.1.tsv`
- `baseline-v1.1/conflicts-v1.1.tsv`、`conflict-regression-v1.1.json`、`contract-matrix-v1.1.tsv`、`traceability-matrix-v1.1.tsv`
- `baseline-v1.1/threshold-table-v1.1.tsv`、`interface-contract-v1.1.json`、`ledger-semantics-v1.1.json`、`D-selfchecks-v1.1.json`
- `evidence/semantic-audit.json`、`checker-v11.json`、`deep-extraction.json`、`name-dynamics.json`、`consumer-alignment.json`
- `evidence/drift-enforcement.json`、`rule-scan.json`、`locator-regression.json`、`source-acl.json`、`blind-answer.json`、`conflict-answer-scoring-selftest.json`、`chapter-consistency.json`、`stale-number-scan.json`
- `state/blind-answer-raw-v10.md`
- `governance/`、`interfaces/`、`drift/`、`evidence/residual-ledger-v1.1.json`

## Round-5 findings 已修補（R5-01..R5-08）
- **R5-01**：`C-d1667e36eda7 記憶` 已重裁為 `MERGE_INTO C11-28ec5e03daee Agent Memory`；`MERGE_TARGET_NAME_OVERRIDE` 不再指 `Memory(記憶)`；新增 reason-versus-target 一致性檢查（0 failures）。`C11-9fea09832d51 Memory(記憶)` 仍保留自身語意。
- **R5-02**：checker 要求 reference-set exact completeness（missing row、unreferenced row 皆違規），並改用 term-scoped/clause-local negation；mutation suite 現 17 案，含 delete row、unreferenced Policy Engine row、preposed negated decoy。baseline 以 full shipped `semantic-reference.json` 重跑 0 violations。
- **R5-03**：drift `negated()` 改為同子句、term-scoped；`無疑`、`不得不`、逗號後 `取消/延後` 不再豁免 loser term。新增四個 bypass 為 bad injection；現 30/30（27 bad + 3 good）全數符合預期，baseline lint 0，漂移五數 0，provenance trace 持久落盤。
- **R5-04**：conflict regression 改以 `BASELINE-V1.1.md §9` 實際渲染答案對 canonical answer key 的 required terms 逐項計分；`conflict-answer-scoring-selftest.json` 有 5 個正／負控制（截斷 CF-12、只答一半、loser-wins 等必 FAIL），21/21 PASS。CF-12 已明列撤回「同步點發 B v2」、B 不原地升級、A 收待驗件、不發 B v2。
- **R5-05**：locator 支援單行或明示相鄰 range（`item:start-end`）；`08_name_dynamics.py` 拒收純標題、純名稱、incidental mention，要求 cited line/range 有 definition overlap／table description／self-defining normative statement；負控制 4 案全拒。五個被點名例子已重錨：CCM→`L0-000354:2271-2299`；六維→`L0-001002:22-28`；記憶引擎→`L0-000386:3491`；冷啟動投影帳冊→`L0-001099:6396-6406`；Provider Currentness→`L0-000360:10331-10346`。304/304 pass。
- **R5-06**：registry `trace_chapter` 六類錯位（PAVE/IOEL/CAME/SPFR/LAFE/KERNEL）已改為 §3–§8，222 列同步；BASELINE §2 cross-ref 改為 §9；`chapter-consistency.json` 0 mismatch。
- **R5-07**：`10_governance_tables.py`、`19_reports.py`、`20_shared_receipt.py` 改動態取 registry/evidence 計數；PROOF-STRENGTH T05/T07/T08 現為 304、304/304、30/30；`interfaces/S3.md` 304；`stale-number-scan.json` 0 hits。
- **R5-08**：alias 以 alias_norm 去重，91→90 列；`alias_norm_duplicate=0`、無多目標／撞正本。

## 目前候選事實（請自行核實）
- v1 pack digest 不變：`sha256:739405603b835538a87647b9bafab5b027e8522b59e428a4de769189879a12f5`；source tree digest 不變，5,985 檔 0 mismatch。
- v1.1：304 有效收養、90 真別名；v1→v1.1 全 173,554 映射（KEEP_ADOPT 290、MERGE_INTO 72、DOWNGRADE_TO_PROVENANCE_ONLY 736、RETAIN_AS_PROVENANCE_ONLY 172,414、其餘舊狀態 42）；agent KEEP 被降 0。
- 衝突 21 條全 RESOLVED、未決 0；20 格矩陣 DIRECT 9／PARTIAL 8／N/A 3；threshold 18；namespace 8 沿用；源礦 ACL 落地且寫入 probe 全拒。
- 最新盲答：`state/blind-answer-raw-v10.md`，fresh read-only 讀本體，14/14、0 UNKNOWN。

## 必核 must-pass (a)–(h)
- (a) checker 變異鑑別力：請獨立呼叫 checker 邏輯或重跑 mutation，確認 5 類語意錯誤、unreferenced row、deletion、preposed decoy 全抓；baseline full reference 0 violations。
- (b) 分層誤處置率：v1 盲抽各層 n/effective n/率與 >5% 整批退回成立；v1.1 304 條有無確認誤處置（逐條或足夠抽查 consumer/category/definition/locator/reason-target）。
- (c) 變體殘留：norm 名稱重複、alias_norm 重複、alias 多目標、alias/正本衝突、同義漏合併。
- (d) 追溯覆蓋：304 概念全入文；21 衝突與 20 格全覆蓋；每主張 concept_id＋locator＋digest；locator range／章節 cross-ref 一致。
- (e) 矛盾掃描＋盲答：21/21 回歸為答案內容計分而非 structural；14/14 盲答、無未揭露 UNKNOWN。
- (f) 漂移執法：bad injections 全擋、good controls 放行、baseline lint 0、term-scoped negation 不被四個 bypass 繞過、provenance trace 落盤。
- (g) D 三查、全表規則掃描、locator 回歸、source ACL、v1 pack digest 未變、stale-number scan 0。
- (h) 你的獨立 verdict；另核 threshold 18、namespace 8、殘餘逐筆處置、接口與版本治理。

## 只可寫
- `second-seat/SECOND-SEAT-REVIEW.md`
- `second-seat/VERDICT.json`（schema `SWNF-T3-V11-SECOND-SEAT-VERDICT/1`，含 `pass`、`must_pass` a–h boolean、`concepts_reviewed`、`misdisposition_found`、`findings`、`conditions`、`claim_ceiling=TEST_ENV_ONLY`）
- `second-seat/review-findings.tsv`（如發現問題）

不得修改 baseline-v1、v1.1、evidence、scripts 或其他檔案；不得對外發布；不得讀取本票以外的 secret/憑證。請獨立複核，仍不得放水；若仍有 must-pass 不過，`pass=false` 並列 findings。
