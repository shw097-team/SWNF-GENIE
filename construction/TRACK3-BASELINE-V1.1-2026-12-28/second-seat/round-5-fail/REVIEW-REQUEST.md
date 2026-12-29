# 第二席 checker 複核請求（v1.1）

你是獨立第二席 checker（fresh read-only）。本目錄的 maker session 不得自判過門；你的 verdict 決定 v1.1 是否可呈報 Owner 接受。

## 必讀
- `baseline-v1.1/BASELINE-V1.1.md`（本體；195 收養概念）
- `baseline-v1.1/concept-registry-v1.1.tsv`、`concept-aliases-v1.1.tsv`、`concept-map-v1-to-v1.1.tsv`
- `baseline-v1.1/conflicts-v1.1.tsv`、`conflict-regression-v1.1.json`、`contract-matrix-v1.1.tsv`、`traceability-matrix-v1.1.tsv`
- `baseline-v1.1/threshold-table-v1.1.tsv`、`interface-contract-v1.1.json`、`ledger-semantics-v1.1.json`
- `evidence/semantic-audit.json`、`checker-v11.json`、`deep-extraction.json`、`name-dynamics.json`、`consumer-alignment.json`
- `evidence/drift-enforcement.json`、`rule-scan.json`、`d-selfchecks-v11.json`、`locator-regression.json`、`source-acl.json`
- `evidence/blind-answer.json` + `state/blind-answer-raw-v2.md`
- `governance/`、`interfaces/`、`drift/`、`evidence/residual-ledger-v1.1.json`

## 必核 must-pass (a)–(h)
- (a) checker 變異鑑別力：5 類語意錯誤全抓（consumer swap、loser variant、definition mismatch、synonym duplicate、old wording）。
- (b) 分層誤處置率：v1 盲抽分層 n/effective n/率與 >5% 整批退回是否成立；v1.1 195 收養概念有無明示誤處置（請逐條抽查/全查 consumer、category、definition、locator）。
- (c) 變體殘留：norm 名稱重複、alias 多目標、alias/正本衝突、同義漏合併。
- (d) 追溯覆蓋：195 概念全入文；21 衝突與 20 格全覆蓋；每主張有 concept_id＋locator＋版本 digest。
- (e) 矛盾掃描＋盲答：21/21 回歸；14/14 盲答、無 UNKNOWN 漏呈。
- (f) 漂移執法：bad injections 全擋、good controls 放行、baseline 正文 lint 0、provenance 通道留痕。
- (g) D 三查、全表規則掃描、定位驗證回歸、v1 pack digest 未變。
- (h) 你的獨立 verdict；另核 threshold 18、namespace 8、ACL 證據、殘餘與版本治理。

## 只可寫
- `second-seat/SECOND-SEAT-REVIEW.md`
- `second-seat/VERDICT.json`（schema `SWNF-T3-V11-SECOND-SEAT-VERDICT/1`，含 `pass`、`must_pass` a–h boolean、`concepts_reviewed`、`misdisposition_found`、`findings`、`conditions`、`claim_ceiling=TEST_ENV_ONLY`）
- `second-seat/review-findings.tsv`（如發現問題）

不得修改 baseline-v1、v1.1 或其他檔案；不得對外發布；不得讀取本票以外的 secret/憑證。

## 第二輪複核（round-2）

第一輪已於 `second-seat/round-1-fail/` 留檔：`pass=false`、18 findings（F-01–F-18），含 checker 變異逃逸、過度合併、12 KEEP 被 dropped、27 synthetic locator、衝突回歸佔位、drift 繞過、provenance 未落帳、空引用、硬編碼定位回歸等。maker 已依 RCA 重建：

- 所有 agent KEEP 保留（0 KEEP 被降）；只做 explicit MERGE + 少量真同義合併；`agent_keep_downgraded=0`。
- 300 有效收養概念；0 合成 locator（PACK39/40 line 0）；L0/PACK/V3/owner/research locator 皆由 raw 驗證；4 個 defective 概念已修正／重錨。
- checker 現有 10 個獨立 mutation cases（覆蓋 5 類各多變體）並以 semantic reference fingerprint 加獨立規則；須自行再測，不只看自報。
- 21 條 regression 均有真實 question/expected/actual/evidence；非 True/False。
- drift 注入 17 例（14 bad、3 good）＋provenance trace append；baseline lint 0。
- 盲答最終稿 `state/blind-answer-raw-v4.md`（若存在）或 `v2/v3`；需至少 14/14 無未知或明確列未知。
- D 三查、rule-scan、locator-regression 均需獨立重算，不接受硬編碼。

請以 fresh read-only 方式複核最終 300 概念、全部 must-pass (a)–(h) 與上述修正是否真的成立。仍不得放水；若仍有 must-pass 不過，`pass=false` 並列 findings。

## 第三輪複核（round-3，最新）

round-2 進行中發現的追加風險已再修補並重建全部證據：

- alias 表清除泛用／衝突別名（`Cell`、`記憶`、`sidecar*`、`protocol`、`Rule`、`Memory`、`6. Local Requalification`、`安全協議`、`自動投影` 等）；映射仍保留但不再列真別名。
- `primary_snippet_sha256` 已改為對實際 stored `primary_snippet` 重算，300/300 一致；`08_name_dynamics.py` 明列 snippet hash 檢查。
- checker negation 改為 term 前後近窗精準判定，負向 decoy（如「無爭議」「非可選」）不再放行；mutation suite 現 14 案（5 類多變體）。
- drift 引用閘加嚴：已知 CF 表列才豁免；`PROVENANCE_CHANNEL` 不再豁免 DESIGN；`SWNF資料庫` 任意出現皆擋；alias 在任何非表格規範句出現即擋；citation locator 必須等於 concept 的 primary locator。
- 最終盲答：`state/blind-answer-raw-v6.md` 14/14、無 UNKNOWN（只讀最終正文）。

請獨立重跑你認為必要的 mutation／drift／rule／locator 檢查，確認是否全部 must-pass 通過。

## 第四輪複核（round-4，最終定稿）

round-3 進行中發現的追加問題已修正並重建證據：

- namespace：修正 `SourceToProseTrace` 的 namespace 為 `SWOF-GENIE`；300 收養全部落在沿用八個 namespace 內，rule-scan 明列 `namespace_outside_eight=0`。
- locator 重錨：`EXECUTION_BINDING/1`→L0-000359:15085；`Protocol 介面契約`→L0-006869:1540；`PromotionDecision`→L0-007150:1085；`ProjectionContract`→L0-007139:971；`ComputationalCapabilityManifest`→L0-000354:2283；`JIT 模組的可見性投影邊界`→L0-000354:14997。
- `08_name_dynamics.py` 已強化：line>0、raw snippet exact substring、snippet sha 一致、name/alias in raw line 或至少 2 個 definition token 支持；300/300 PASS。
- alias 表已清掉泛用／衝突別名；300 收養、94 真別名；agent KEEP 降級 0。
- 盲答最終 `state/blind-answer-raw-v7.md`：14/14、0 UNKNOWN（只讀本定稿正文）。
- 請以 fresh read-only 方式做最終 round-4 verdict；此次檔案在複核期間不再改動（除你寫入 second-seat 產物外）。

## 第五輪複核（round-5，最新定稿）

round-4 留檔在 `second-seat/round-4-fail/`（pass=false、9 findings R4-01..R4-09）。已逐條修補：

- R4-01..R4-04：拆回 4 條誤合併：`Rights / Provenance`、`狀態投影`、`產品只投影`、`可讀投影` 各自成獨立概念；對應 alias 移除；現有 **304** 有效收養概念、91 真別名、290 v1 canonical keep、72 merge、736 downgrade。
- R4-05：registry `aliases` 欄已同步為過濾後真別名（不再殘留 `Memory`、`protocol`、`append-only` 等泛用別名）；checker baseline 改用 full shipped reference 實跑，0 違規（不再用空 reference）。
- R4-06：drift negation 改為 term-scoped 短窗前位＋長窗否定；前位 decoy (`無爭議的 Cedar`) 會擋；`| **` 豁免收窄為經查證的 canonical concept table row；新增前位 decoy、bold table alias 注入。
- R4-07：正文 `195/195` 全改動態 304/304。
- R4-08：`AES` 重錨 PACK40:22 並依該行改定義（施工引擎與帳本宿主）。
- R4-09：`conflicts-v1.1.tsv` 的 regression_question 已同步為 21 條真實題目（無 True/False）。
- 最終盲答：`state/blind-answer-raw-v8.md`，14/14、0 UNKNOWN，只讀 304 概念正文。

請以 fresh read-only 做 round-5 final verdict；複核期間不再改動任何檔（除你寫 second-seat 產物）。
