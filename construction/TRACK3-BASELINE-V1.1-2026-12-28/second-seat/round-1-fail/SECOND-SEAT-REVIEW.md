# 第二席獨立複核報告 — baseline-v1.1

- **Verdict**：`FAIL`（`pass=false`；第二席未過門）
- **Goal**：`G-SWNF-T3-BASELINE-V1.1-2026-12-28`
- **Claim ceiling**：`TEST_ENV_ONLY`
- **複核性質**：independent fresh read-only second-seat checker；不採信 maker 自報 PASS。
- **覆蓋**：195/195 收養概念逐條複核（consumer、category、definition、locator、alias/merge、v1→v1.1 對映），另核 v1 盲抽資料、checker 變異、追蹤矩陣、衝突回歸、盲答、漂移注入、D 自檢、pack digest、ACL/殘餘/版本治理。

## 1. 總結

本輪**不通過**。v1 盲抽的高誤處置率與整批退回規則本身成立；結構覆蓋（195 概念入文、21 衝突列、20 矩陣格、14/14 盲答、v1 pack digest 不變、threshold 18 條齊備、8 個 namespace 名稱齊備）大致成立。但 v1.1 的「重建」仍保留明確語意缺陷：

- **195 概念中已確認誤處置/缺陷 16 條（8.21%）**：9 條為把不同概念硬合併、3 條為錯誤的 provenance false-negative 升格、1 條 locator 指錯行、1 條 definition 非規範定義、2 條 category/consumer 自相矛盾。已超過本票自己保留的 **>5% 整批退回**品質門檻。
- 另有 **27/195** 使用 `PACK39/40:0`（line 0、合成 snippet），無法對 raw source 逐行驗證；其中 1 條已計入上述 16，另有 26 條屬 locator 未證風險。**確認缺陷或 locator 未證**至少 **42/195（21.54%）**。
- 另有 **12 條 v1 agent verdict=KEEP** 被 maker 的硬編碼 `DROP_NAMES` 直接降成 `PROVENANCE_ONLY`，沒有逐概念排除理由；這些不在 195 中，但屬重大處置漂移。
- Checker 的「5 類變異全抓」只在 5 個特定例子上成立；本席獨立注入時，5 類都各有代表變異逃逸。
- 21/21 衝突回歸中，CF-01..CF-16 的 `question` 是 `True`/`False`，不是真實題目；21/21 PASS 無獨立答題/評分依據。
- Drift checker 存在多個可繞過點；provenance 通道只回傳布林值，沒有 append-only 留痕。

## 2. must-pass (a)–(h) 逐項結果

| 項 | 結果 | 說明 |
|---|---|---|
| (a) checker 變異鑑別力 | **FAIL** | 5 類 cherry-picked mutant 被自測通過，但獨立測試均找到逃逸案例：consumer swap `Memory Gate CAME→PAVE`、loser variant `軌三 20%`/`elapsed 上限`、definition swap `Release Gate↔Release Decision`、synonym duplicate `工作記憶`、old wording `Cedar 作為 policy engine`/`修補≤3輪停`。 |
| (b) 分層誤處置率 | **FAIL** | v1 盲抽分層數據內部一致且 >5%，整批退回成立（core 23/90=25.56%、winners 14/26=53.85%、other 114/186=61.29%、overall 151/302=50.00%）。但 v1.1 195 條中已確認 16 條缺陷（8.21%），另 12 條 v1 KEEP 被直接降級；不能視為通過。 |
| (c) 變體殘留 | **FAIL** | 機械面 `norm` 名稱重複 0、alias 多目標 0、精確 alias/canonical 碰撞 0；但語意面有明顯衝突：`Memory/RAG 污染` 被掛到 Agent Memory 而正本已有 Memory Poisoning、`狀態投影` 被掛到 Read-Only Projection 而正本已有 State 投影、`Blind Retry` 被掛到 Retry Policy 而正本已有「禁止 blind retry」、`Automatic self-promotion` 被掛到 No Auto-Promotion（極性相反）。 |
| (d) 追溯覆蓋 | **FAIL** | 結構覆蓋成立：195/195 入文、21/21 衝突、20/20 矩陣格、452 個格式正確引用且 digest 一致。但 **27/195 PACK39/40 locator 是 line 0 合成列**，4 條 locator 與定義不相符（elapsed 指 header、REAPPROVAL_REQUIRED 指黑天鵝 example、Trace State 指 case row、JIT Source Freshness 指 SWNF Ontology row），1 條 definition 被寫成表格碎片且在正文被破壞。 |
| (e) 矛盾掃描＋盲答 | **FAIL** | 盲答 14/14 有真實答案、無 UNKNOWN 漏呈（此部分通過）。但 `conflict-regression-v1.1.json` 的 CF-01..CF-16 `question` 值為 `True`/`False`，非真實題目，21/21 `pass=true` 沒有可執行題答依據；矛盾回歸不合格。 |
| (f) 漂移執法 | **FAIL** | 既有 11 個注入（8 bad、3 good）本身通過且正文窄義 lint 為 0；但獨立測試顯示 `Cedar`/`OPA`/`Hindsight` 單詞、`舊口徑：Hindsight-first...`（豁免繞過）、DESIGN 模式的 sealed alias、`source 正本` 均可放行；provenance 模式沒有持久 trace 收據。 |
| (g) D 三查＋規則掃描＋定位回歸 | **FAIL** | v1 pack digest 獨立重算=`sha256:739405...a12f5` 與記錄一致；denominator 7190/6918/173554 由 v1 SQLite/TSV 重算一致；D legal marker 範圍內 28 個 schema JSON 未見錯誤。可是 `locator-regression.json` 是 `failed=0/ok=true` 硬編碼、`name_continuity` 僅檢查名稱長度≥2、PACK 分支硬設 `line_ok=match_ok=True`；`rule-scan` 也未覆蓋語意 overmerge、alias 極性、category-consumer 一致性與 dropped KEEP。定位回歸不成立。 |
| (h) 第二席過門 | **FAIL** | 本席獨立複核未過；未取得可呈報 Owner 接受的 verdict。 |

## 3. v1 盲抽分層核對（成立部分）

| 分層 | n | effective n | UNKNOWN | 誤處置 | 比率 | 判定 |
|---|---:|---:|---:|---:|---:|---|
| core lexicon full | 94 | 90 | 4 | 23 | 25.56% | FAIL |
| conflict winners full | 31 | 26 | 5 | 14 | 53.85% | FAIL |
| other adopt stratified | 200 | 186 | 14 | 114 | 61.29% | FAIL |
| provenance false-negative | 120 | 117 | 3 | 15 | 12.82% | FAIL |
| file disposition | 110 | 110 | 0 | 0 | 0.00% | PASS |
| loser negative tests | 40 | 40 | 0 | 0 | 0.00% | PASS |
| adoption overall | 325 | 302 | 23 | 151 | 50.00% | FAIL |

> 註：上表按 maker 提供的 blind verdict 檔重算，n/effective n/分子與 `evidence/semantic-audit.json` 一致；整批退回的門檻判定成立。v1.1 卻沒有把重建品質拉到 5% 以下。

## 4. 已確認誤處置/缺陷：16/195（8.21%）

以下按「consumer/category/definition/locator/語意合併」任一確認缺陷計；16/195 = 8.21%，高於 5%。

| # | concept_id | canonical_name | 已確認缺陷 | 修正要求 |
|---:|---|---|---|---|
| 1 | C11-28ec5e03daee | Agent Memory | 把 distinct KEEP `Memory/RAG 污染` 誤掛成 alias；與正本 Memory Poisoning 衝突 | 拆回或正確併入 Memory Poisoning；移除 false alias |
| 2 | C11-f9480ff32d1b | LAFE | 把 distinct KEEP `Cardinality` 與 `驗收條件與派工契約` 誤併進 LAFE | 還原獨立概念或逐條裁決，不能以契約名吸收 |
| 3 | C11-60cf407d0594 | 共同契約 | 把 distinct KEEP `Rule`（JIT 模組可見性投影邊界）誤併進共同契約 | 拆出獨立規則；移除 `Rule`/JIT-boundary alias |
| 4 | C11-807cde4f6787 | Read-Only Projection | 40 個 v1 members 過度合併；alias `狀態投影` 與正本 State 投影衝突 | 逐族拆分；移除與 State Projection 衝突的 alias |
| 5 | C11-2be6a789060c | Release Gate | 把 Release State/Release ID/Release Curator/ReleaseReducer 等不同角色/狀態/識別誤併 | 保留真正 synonym，拆出狀態/識別/角色/降階器 |
| 6 | C11-8bea3e8330d9 | Failure Recovery | Recovery Fixture/Recovery Assertion 等不同機制/夾具被壓成 alias | 拆分或保留可區分的 artifact/機制 |
| 7 | C11-f0bf6476e8e6 | Handoff Artifact | S6 Handoff Accepted/狀態轉移/Owner handoff/協議版本被壓成交接 artifact | 分開 artifact、狀態轉移、角色與協議 |
| 8 | C11-29b0f7442000 | Retry Policy | Blind Retry/Retryability/Retry-Idempotency 等不同概念被硬併 | 拆分；尤其 Blind Retry 與「禁止 blind retry」衝突 |
| 9 | C11-ebaef6367682 | Binding | ProviderBindingState/ProviderBindingRef/Old host binding 等被硬併 | 拆分 state/ref/runtime binding；保留真正 synonym |
| 10 | C11-18bf8c4d5d65 | REAPPROVAL_REQUIRED | provenance false-negative 升格自 generic `example` cluster；primary locator 指向黑天鵝 example 表格，與重批定義無關 | 若無真實 raw 依據應撤回；有依據則重錨至真實條款 |
| 11 | C11-f47ffd2e19cb | Trace State（ROUTED／PROSE_LANDED） | provenance FN 升格自 generic `Case` cluster；locator 指向 `case ｜ micro encounters...` 表格，與 ROUTED/PROSE_LANDED 無關 | 撤回或重錨；alias `Case` 必須移除 |
| 12 | C11-1d7d00153e21 | JIT Source Freshness | provenance FN 升格自 generic `JIT` cluster；locator 指向 `｜ SWNF Ontology ｜ JIT 建模 ｜`，未支撐 source currentness 定義 | 撤回或重錨至真正的 JIT source freshness 條款 |
| 13 | C11-2a8afa51777a | 無 elapsed 停工上限（成本只記錄） | primary locator 是 OWNER file line 1 標題，實際規則在 line 3；locator 指錯行 | 改指 line 3 並重跑來源引用檢核 |
| 14 | C11-643da3ce338f | ComputationalCapabilityManifest | definition 是 raw table row `｜ DomainModelManifest ｜ ComputationalCapabilityManifest ｜`；正文 line 113 被寫壞成 `／ ... ／` | 補真實定義、修正 markdown escape、assert registry=doc |
| 15 | C11-8e146f4be426 | Effect Reconciliation(作用結果對帳) | category=IOEL，但 consumer_refs 只有 K-EFFECT-RECONCILIATION（無 IOEL） | 修正 category/consumer，保持自洽 |
| 16 | C11-0fe9d8911ac2 | Unknown Effect Fixture | category=LAFE，但 consumer_refs 只有 K-EFFECT-RECONCILIATION（無 LAFE） | 修正 category/consumer，保持自洽 |

### 另外 12 條 v1 KEEP 被 maker 直接降級（不在 195 中）

`C-2783978a6816 Shared/Fleet`、`C-39062ac90510 Semantic World Sidecar`、`C-8362ac073c3a 人格核引擎`、`C-85a24bf14d79 PUAF Product Projection`、`C-85ec09fe2a2c Semantic Cartographer`、`C-988dca122c91 T2 Projection`、`C-9911aeb70ac9 研究／路由進化引擎`、`C-9d44413adcd5 語意愛飛輪`、`C-ceb249b0276c PatternClusterCandidate`、`C-d33710277f26 ResearchCard`、`C-d7553f3c39e4 六維語意傳輸記憶協議`、`C-e2c14b856f5c T3 Memory`。`state/curation-decisions.tsv` 顯示 agent verdict=KEEP 但 decision=DOWNGRADE_TO_PROVENANCE_ONLY；需逐條恢復或給明示、可追溯的排除理由。

## 5. 主要系統性 findings（18 條，明細見 review-findings.tsv）

1. **F-01–F-05（a）**：checker 只抓 maker 的 5 個特製注入；獨立 consumer swap、loser variant、definition swap、synonym duplicate、old wording 均有逃逸案例。
2. **F-06（b）**：v1.1 195 條中 16 條已確認缺陷 = 8.21% > 5%；不得呈報過門。
3. **F-07（b）**：12 條 v1 KEEP 被硬編碼 DROP_NAMES 降級，無逐條理由。
4. **F-08（c）**：alias 與正本語意衝突（Memory/RAG 污染、狀態投影、Blind Retry、Automatic self-promotion）。
5. **F-09–F-11（d/g）**：27 條 PACK39/40 locator 為 line 0 合成列；另有 4 條指錯/不支持；ComputationalCapabilityManifest definition 破損。
6. **F-12（b/d）**：2 條 category/consumer 自相矛盾。
7. **F-13（e）**：CF-01..CF-16 的 regression `question` 是 `True/False`，21/21 PASS 無真實題答依據。
8. **F-14–F-15（f）**：drift checker 多個繞過（單詞 Cedar/OPA/Hindsight、舊口徑豁免、DESIGN alias、source 正本）；provenance 沒有持久 trace。
9. **F-16（f/d）**：BASELINE-V1.1.md 多行有懸空引用分隔符（空引用槽）。
10. **F-17–F-18（g）**：locator-regression 是硬編碼 PASS、name continuity 檢查過弱；rule-scan/checker 的 0 違規未覆蓋上述語意問題。

## 6. 已驗證為成立 / 不據以放行的部分

- **v1 pack bytes/digest**：16 檔獨立重算 pack digest = `sha256:739405603b835538a87647b9bafab5b027e8522b59e428a4de769189879a12f5`，manifest sha=`522484a20ca53c2e00b70c6ac945d363432a3b171ff1dc5aa0b1e51f77581041`，與 v1 PACK-DIGEST 一致。
- **分母**：v1 SQLite 173,554 concepts、disposition 合計一致；v1 registry 6,918 = 5,985 files + 933 dirs；L0=7,190、L1 in-scope=6,918。
- **結構覆蓋**：195/195 收養概念全入文；traceability 236 rows = 195 CONCEPT + 21 CONFLICT + 20 MATRIX_CELL，key 無重複；452 個引用格式正確且 digest 一致。
- **盲答**：`state/blind-answer-raw-v2.md` 14/14 有實質答案，無 UNKNOWN 漏呈。
- **threshold / namespace / ACL / residual**：threshold 表 18 條齊備；namespace carryover 明列 8 個且無新增第九；`Get-Acl` 在 source root 確認 `NT AUTHORITY\Authenticated Users` 的 Deny（Write/Delete/DeleteSubdirectoriesAndFiles，ContainerInherit+ObjectInherit）；off-disk 第二份明示不做並列 R-T3-05B。以上結構面成立，但不能抵消語意/追溯/回歸/漂移面的 FAIL。
- **限制**：完整 5,985 檔 source tree rehash 在本次被要求立即落盤前未跑完；本報告只宣稱已獨立重算 v1 pack digest、160 條 L0 來源檔的檔案/snippet 驗證與 root ACL，不宣稱未完成的 source tree 全量重算。

## 7. 修正後重審條件

1. 不接受 currently generated v1.1；先做 whole-batch rejection、RCA curation 規則。
2. 修正 checker 5 類變異測試，加入獨立/多樣變體；確保本報告 F-01–F-05 全部可抓。
3. 重裁 16 條缺陷概念及 12 條被降級的 KEEP；重建 registry、aliases、v1→v1.1 map、traceability 與 BASELINE 正文。
4. 27 條 PACK39/40 locator 需真 raw locator 或獨立裁決收據；4 條錯置 locator 改正；停止宣稱 raw 195/195 全驗。
5. 為 21 衝突建真實 Q/A/評分（不是 True/False 欄位）；保留 14/14 盲答作為另一項證據。
6. drift checker 補全 loser 詞表、去除豁免繞過、DESIGN 模式封存 alias 一律擋、provenance 寫入 append-only trace。
7. 清掉正文空引用分隔符；assert 正文由最終 registry 重生成。
8. 重跑 D 三查、規則掃描、定位回歸與全量第二席複核；在此之前不得呈報 Owner 接受、不得對外發布、不得改變 `claim_ceiling=TEST_ENV_ONLY`。

## 8. 複核產物

- `second-seat/SECOND-SEAT-REVIEW.md`（本檔）
- `second-seat/VERDICT.json`（schema `SWNF-T3-V11-SECOND-SEAT-VERDICT/1`）
- `second-seat/review-findings.tsv`（18 findings）
