# 第二席獨立複核報告 — baseline-v1.1（round-4 final）

- **Verdict**：`FAIL`（`pass=false`；第二席未過門）
- **Goal**：`G-SWNF-T3-BASELINE-V1.1-2026-12-28`
- **Claim ceiling**：`TEST_ENV_ONLY`
- **複核性質**：fresh read-only second-seat checker；未採信 maker 自報 PASS。
- **覆蓋**：300/300 收養概念（ID、名稱、category、consumer_refs、definition、alias、locator、v1→v1.1 對映與合併）；另重跑 checker 全參考基線、300 筆 raw locator/hash/snippet 驗證、alias 機械查核、namespace/category/consumer 檢查，並核對 conflict regression、blind answer、drift 與 rule-scan 實作。

## 1. 總結

本輪**不通過**。最終 300 概念在結構覆蓋、raw locator 與 14/14 盲答上大致成立，但仍有 **4 條已確認的語意誤合併**，以及 alias/正本衝突、checker 全參考基線不為 0、drift 負向 decoy 可繞過、baseline 正文殘留 `195/195` 舊計數與一條不支撐定義的 locator。依「仍有 must-pass 不過或確認缺陷，`pass=false`」規則，不能放行。

已確認誤處置：**4/300（1.33%）**；另有 **5 條非誤處置但明確的缺陷/弱點**，合計 **9 findings**。四條誤合併使相異概念被吸收，已超出「只做真同義合併」的宣稱。

## 2. must-pass (a)–(h)

| 項 | 結果 | 說明 |
|---|---|---|
| (a) checker 變異鑑別力 | **PASS** | 5 類變異均由 reference fingerprint 加規則覆蓋；consumer swap、loser variant、definition swap、synonym duplicate、old wording 均會被拒。惟全參考基線有 1 條既有 alias collision，見 R4-05；`checker-v11.json` 的 `violations_count=0` 是以空 reference 跑出，不能當作全參考乾淨證明。 |
| (b) 分層誤處置率 | **FAIL** | v1 分層數值與 `semantic-audit.json` 一致，整批退回成立；但 v1.1 仍有 4 條已確認語意誤合併（R4-01–R4-04），不能宣稱 300 條全數明示正確。 |
| (c) 變體殘留 | **FAIL** | true-alias 表 94 列無多目標、無 exact canonical collision；但 registry `aliases` 欄仍有 `Memory` 與 `Data Brain / Memory` 的 name-key 衝突，亦保留 `protocol`、`6. Local Requalification`、`自動投影`、`安全協議`、`append-only` 等泛用別名；另有 4 條誤合併。 |
| (d) 追溯覆蓋 | **FAIL** | 300 條均由 raw 驗證：300/300 file sha、line、snippet sha、exact raw substring 通過；追蹤矩陣宣稱 300＋21＋20 全覆蓋。但 `AES` 的 locator 只指向一段偶然提及 `AES P0` 的整合來源列，不支撐其定義；正文 §12/§14 仍寫 `195/195`，與 300 概念自相矛盾。 |
| (e) 矛盾掃描＋盲答 | **PASS** | `conflict-regression-v1.1.json` 21/21 有真實 question/expected/actual/evidence 且全 PASS；盲答最終稿 `blind-answer-raw-v7.md` 14/14、0 UNKNOWN、無漏呈。`conflicts-v1.1.tsv` 的 `regression_question` 欄仍有 CF-01..16 的 `True`/`False` 殘留，列為 R4-09 警告但不推翻回歸 JSON 與盲答結果。 |
| (f) 漂移執法 | **FAIL** | 24 個 maker 注入案例本身全過、正文 lint 0；但 `negated()` 以 term 前 16 字內任意「無/未/非」視為否定，`無爭議的 Cedar 是現行政策引擎。` 可在加有效引用後通過；alias 掃描對 `| **` 開頭表格列整列豁免，亦可用封存別名繞過。 |
| (g) D 三查＋規則掃描＋定位回歸 | **FAIL** | v1 pack/digest 與 D-selfcheck 證據在案；獨立 300 筆 raw locator 檢查 0 失敗。然全參考 `check_registry` 實跑回傳 1 條違規；rule-scan 仍報 0，未覆蓋 registry alias collision、誤合併與 locator 語意支持（僅名稱/token 檢核）。 |
| (h) 第二席複核 | **FAIL** | 本席 final read-only 複核未過門，不得呈報 Owner 接受。 |

## 3. 已確認誤處置（4/300）

1. **Rights / Provenance → License / Provenance**（`C-c4072953fcd1` → `C11-f7925fbc668d`）
   - 源義：D07 authoritative；D08 只消費 IF-006，不能自我核准（責任／權威分離）。
   - 目標義：unresolved license blocks adoption（授權未解阻擋採用）。
   - 不同義，合併丟失 D07/D08 權威界線，且列入 alias `Rights / Provenance`。
2. **狀態投影 → State 投影(State Projection)**（`C-d59679f443ab` → `C11-022800e65ecc`）
   - 源義：Manager Status 的 Planning/Running/Hold/Unknown/Verified 狀態投影。
   - 目標義：L1/L2 native state 投影到 L0 semantic contract，不得反向定義 L0。
   - 屬不同管理狀態與架構契約，僅因中文名稱相同而誤併。
3. **產品只投影 → 產品投影**（`C-d18b8a5fa203` → `C11-cb537b561dbf`）
   - 源義：「產品只投影 shared infrastructure」，且原 consumer 為 LAFE;SPFR;K-EVOLUTION-ELIGIBILITY。
   - 目標義：GENIE.md 是產品投影而非產品本體，真正產品身份由 GENIEArtifact 承載，consumer 僅 SPFR。
   - 主詞與範圍不同，不能當同義詞合併。
4. **讀投影 → Read-Only Projection**（`C-b6b1b1878dc6` → `C11-807cde4f6787`）
   - 源義原文是區分「可讀投影」與「可啟動成品」。
   - 目標義是 SBB local lookup 的「唯讀投影」，不得成為寫入權威。
   - 「可讀」被譯併成「唯讀」，語意不同。

## 4. 其他已確認缺陷／弱點

- **R4-05（a/c/g，HIGH）**：`check_registry(rows, aliases, full_reference)` 獨立實跑回傳 1 條 `ALIAS_ENTRY_COLLIDES_SEALED_KEY: Memory -> C11-26a58fd93b79`。來源是 registry `C11-9fea09832d51 Memory(記憶)` 的 `aliases=Memory;記憶`，而 `semantic-reference.json` 的 `memory` key 指向 `Data Brain / Memory`。`checker_v11.py main()` 對 baseline 改用空 reference，才得到 `violations_count=0`；mutation suite 也每次夾帶此既有違規。registry 亦仍含 `protocol`、`6. Local Requalification`、`自動投影`、`安全協議`、`append-only`、`勢場語意`、`勢場梯度`、`吸引子` 等 true-alias 表已移除的泛用別名。
- **R4-06（f，HIGH）**：`09_drift_enforcement.py` 的 `negated()` 在 term 前 16 字看到 `無` 即認定否定，前位 decoy `無爭議的 Cedar 是現行政策引擎。` 可放行；且 alias 檢查以 `if not line.lstrip().startswith("| **")` 整列豁免，bold 表格列可夾帶封存別名。round-3「負向 decoy 不再放行」只覆蓋後位 `Cedar ...，無爭議`，未覆蓋前位形式。
- **R4-07（d/h，MEDIUM）**：`BASELINE-V1.1.md` 第 489、507 行仍寫 `195/195`（名稱承接、追溯矩陣），與本檔第 6 行 `300`、registry 300 列、traceability 300 列、`name-dynamics.json` checked=300 矛盾。
- **R4-08（d/g，MEDIUM）**：`C11-49b678d6cee2 AES` 的定義是泛化句「經 baseline 衝突裁決保留的 AES 核心術語…」，primary locator `PACK40:6` 是整合來源清單，僅末段偶然出現「AES P0 進行中狀態」；同檔第 22 行明定「AES 是施工引擎與帳本宿主」、第 125 行明定帳本物理宿主。現 locator 不支撐定義，屬定位語意失配。
- **R4-09（e/d，MEDIUM/WARN）**：`conflicts-v1.1.tsv` 的 `regression_question` 欄 CF-01..CF-16 仍為 `True`/`False`；實際 21 條真題在 `conflict-regression-v1.1.json` 與 `.tsv`。屬產物不同步。

## 5. 已獨立驗證為成立的部分

- **Registry 結構**：300 列、300 唯一 ID、300 唯一 normalized canonical name；category/consumer 欄位無缺 consumer、category 為 PAVE/IOEL/CAME/SPFR/LAFE 時均在 consumer_refs；7 個實際 namespace 全落在沿用 8 個內。
- **Raw locator**：自行解析 129 個 raw 檔，300/300 檔案存在、檔案 sha 相符、line>0 且在範圍、`primary_snippet_sha256` 與 snippet 相符、snippet 為該行 exact substring；0 機械失配。惟 `AES` 的語意支持不足（R4-08）。
- **True alias table**：94 列均 `TRUE_ALIAS_SEALED`、alias_norm 無多目標、無與 canonical normalized name 的 exact collision；問題在 registry `aliases` 欄與語意誤合併（R4-01–R4-05）。
- **衝突回歸與盲答**：21/21 有真實題目與證據；盲答 v7 14/14、0 UNKNOWN。
- **v1 分層與整批退回**：`semantic-audit.json` 的層別 n/effective n/率與整批退回結論一致（core 23/90、winners 14/26、other 114/186、overall 151/302）；v1 盲抽問題本身成立。
- **v1 不可變**：先前已獨立重算 pack digest `sha256:739405…12f5`；本輪未見 v1 bytes 變更證據，D/ACL 證據仍列相同 digest。

## 6. 過門條件

1. 不接受目前 v1.1 為第二席通過版；不得呈報 Owner 接受。
2. 逐條重裁 R4-01–R4-04 四條誤合併；必要時拆回獨立概念，重建 registry、aliases、concept map、traceability、BASELINE 正文。
3. 清除 registry `aliases` 欄的衝突／泛用別名（至少 `Memory`、`protocol`、`6. Local Requalification`、`自動投影`、`安全協議`、`append-only`）；checker 以 full reference 做 baseline 且達到真正 0 違規，不得再以空 reference 製造 0。
4. 修 drift 否定窗與 `| **` 表格別名豁免，加入前位 decoy 與 bold 表格注入回歸。
5. 修正 `195/195` 為 `300/300`、重錨 AES locator 至真正定義行、同步 `conflicts-v1.1.tsv` 的 `regression_question`。
6. 全部修正後重建證據並重跑 fresh read-only 第二席複核；在此之前 `claim_ceiling` 維持 `TEST_ENV_ONLY`。

## 7. 本輪產物

- `second-seat/SECOND-SEAT-REVIEW.md`
- `second-seat/VERDICT.json`
- `second-seat/review-findings.tsv`
