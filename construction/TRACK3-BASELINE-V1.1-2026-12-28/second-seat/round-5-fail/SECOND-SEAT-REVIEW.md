# 第二席獨立複核報告 — baseline-v1.1（round-5 final）

- **Verdict**：`FAIL`（`pass=false`；仍有 must-pass 不過及已確認缺陷）
- **Goal**：`G-SWNF-T3-BASELINE-V1.1-2026-12-28`
- **Claim ceiling**：`TEST_ENV_ONLY`
- **複核性質**：fresh read-only second-seat checker；未採信 maker 自報 PASS，未修改 baseline-v1、baseline-v1.1、evidence、scripts 或 governance。
- **覆蓋**：304/304 收養概念（ID、正規名稱、alias、category、consumer、definition、locator、raw snippet/hash、v1→v1.1 對映與 merge）；另重算 v1 pack digest、source tree digest、D 三查、rule-scan 關聯欄位、conflict regression、blind answer v8、drift 注入與 provenance trace、threshold 18、namespace 8、ACL、residual ledger。

## 1. 總結

本輪**不通過**。R4-01–R4-05、R4-07（baseline 本體部分）、R4-08（AES 本體）及 R4-09 已見修正；300→304 的四條拆分均存在，baseline 與 registry 的 304 概念逐列一致，v1 pack digest、source tree digest、ACL 與 14/14 盲答均重新核對成立。

但仍確認 **1 條語意誤合併（misdisposition）** 及 7 條其他確認缺陷/弱點，合計 **8 findings**。其中：

- `記憶`（v1 `C-d1667e36eda7`）被映射至 `Memory(記憶)`（`C11-9fea09832d51`），但來源定義與 curation reason 都指向已獨立存在的 `Agent Memory`（`C11-28ec5e03daee`）。
- Checker 仍可被未列入 reference 的新增列（含前置否定 decoy 的舊口徑）或刪列繞過。
- Drift 否定窗仍非 term-scoped：`無疑 Cedar …`、`Cedar 是現行政策引擎，取消 OPA。` 等正向斷言均獲 `allowed=true`。
- Conflict regression 的 `pass=true` 只檢查 winner id 存在及 loser 未入名，未比較 `actual_answer` 與 `expected_answer`；多條答案實質未回答題目。
- 語意 locator 支持規則仍接受「只出現名稱/標題」的 raw 行；R4-08 要求之「beyond name presence」未落實。
- Registry `trace_chapter` 有 222 條章號錯位；`baseline-v1.1` 正文一處衝突章節引用錯誤；governance/interface 文件仍有 `195`、`11/11` 舊計數；alias 表有一個正規化後重複（同目標）。

依規約「仍有 must-pass 不過或確認缺陷即 `pass=false`」，不得呈報 Owner 接受。

## 2. must-pass (a)–(h)

| 項 | 結果 | 複核說明 |
|---|---|---|
| (a) checker 變異鑑別力 | **FAIL** | 既有 14 個 mutation 全被抓；既有列 consumer swap、loser variant、definition swap、synonym duplicate、old wording 均會觸發 reference/rule。但獨立測試顯示：新增一條不在 `semantic-reference.json` 的 `Policy Engine` 列，名稱與定義對齊、定義含 `無爭議的 Cedar 是現行政策引擎`，`check_registry(..., full_reference)` 回 **0 violations**；任意刪除 1 列亦回 0。Checker 無 reference-set completeness/unreferenced-row 規則。 |
| (b) 分層誤處置率 | **FAIL** | v1 盲抽重算與 `semantic-audit.json` 完全一致：core 23/90、winners 14/26、other 114/186、overall 151/302，全部 >5%，整批退回成立。v1.1 304 條中仍有 1 條已確認誤合併（`記憶`）。 |
| (c) 變體殘留 | **FAIL** | 91 true aliases 與 registry aliases 完全同步、無多目標、無 alias/正本碰撞；304 正規名稱無重複。但存在 R5-01 錯誤同義合併，且 `engineering projection` / `engineering_projection` 正規化後為同一個 alias_norm（同目標重複）。 |
| (d) 追溯覆蓋 | **FAIL** | 304/304 概念列入文且與 registry 逐欄一致；21 衝突與 20 矩陣格全覆蓋；596 個引用皆格式正確、CID 存在、locator 等於 primary locator、digest 正確，無裸 CID 或懸空分隔符。惟多條 locator 僅為標題/名稱列，未支撐定義（R5-05）；registry `trace_chapter` 222 條章號錯位，正文衝突章節引用誤寫 §10（R5-06）；governance/interface 仍留舊數（R5-07）。 |
| (e) 矛盾掃描＋盲答 | **FAIL** | 盲答 v8 14/14、0 UNKNOWN，逐題內容與 baseline 相符。21 條衝突均有真實題目、expected、actual、evidence 欄位，`conflicts-v1.1.tsv` 題目已同步；但 `pass=true` 的計分條件是 `status=RESOLVED and matched and not loser_hits`，不比較 actual 與 expected。CF-12 actual 只列「源礦封存」，未回答「B 不原地升級／A 收待驗件」；CF-10、CF-13、CF-01、CF-02 等亦缺 expected 的決定性內容（R5-04）。 |
| (f) 漂移執法 | **FAIL** | Maker 23 個 bad injections 全擋、3 good controls 放行、baseline lint 0、provenance trace 有持久記錄且 digest 相符。惟獨立注入 `無疑 Cedar 是現行政策引擎。`、`不得不採用 Cedar 是現行政策引擎。`、`Cedar 是現行政策引擎，取消 OPA。`、`Cedar 是現行政策引擎，延後試點。`（均加有效 citation）全部 `allowed=true`（R5-03）。 |
| (g) D 三查＋規則掃描＋定位回歸 | **FAIL** | D 三查獨立成立：v1 pack digest `sha256:739405…12f5`、16 檔 hash 全符；source tree 5,985 檔／933 dirs／757,694,770 bytes，digest `sha256:9d520…adb` 相符、0 mismatch；32 個 JSON 法位皆 `TEST_ENV_ONLY`；分母 7,190／6,918／173,554／304 鎖定。304/304 raw locator 機械檢核（存在、檔案 sha、line>0 且在範圍、snippet sha、exact raw substring）亦全過。惟 `rule-scan` 0 違規未抓出 R5-01、R5-05、R5-06；R4-08 要求的語意支持檢查仍以名稱出現即通過。 |
| (h) 第二席複核 | **FAIL** | 本席 fresh read-only 複核未過門；不得呈報 Owner 接受。另 final 治理/介面文件仍有舊計數（R5-07）。 |

## 3. R4-01–R4-09 追蹤

| Finding | 狀態 | 核實結果 |
|---|---|---|
| R4-01 | **FIXED** | `Rights / Provenance` 已獨立為 `C11-d150b229fe0c`，定義與 `L0-006588:1839` 相符，未再作 `License / Provenance` alias。 |
| R4-02 | **FIXED** | `狀態投影` 已獨立為 `C11-4b741e62b4be`；State Projection 僅保留 `state投影` alias。 |
| R4-03 | **FIXED** | `產品只投影` 已獨立為 `C11-41e2a7692c24`，consumer=`LAFE;SPFR;K-EVOLUTION-ELIGIBILITY`，與 `產品投影` 分離。 |
| R4-04 | **FIXED** | `可讀投影` 已獨立為 `C11-74ba8fdbbaab`（alias `讀投影`），與 `Read-Only Projection` 分離。 |
| R4-05 | **FIXED** | Registry aliases 與 91 列 alias 表同步；無 sealed-key collision、無 multi-target、無 alias/正本碰撞；full-reference `check_registry` 回 0。 |
| R4-06 | **NOT FIXED（部分）** | 指定例 `無爭議的 Cedar` 與 bold table 注入已擋，但否定仍用前 4/12 字窗與後 16 字窗的泛用否定詞；新前置/後位 decoy 仍放行（R5-03）。 |
| R4-07 | **PARTIAL** | `BASELINE-V1.1.md` 已無 `195/195` 且改為 304/304；但 `governance/PROOF-STRENGTH-MATRIX.tsv` 與 `interfaces/S3.md` 仍有 `195`，PROOF matrix 另有 `11/11`（R5-07）。 |
| R4-08 | **PARTIAL** | AES 已重錨 `PACK40:22` 並改為「施工引擎與帳本宿主／唯一控制面／單一收據帳」，本體修正成立；但 `08_name_dynamics.py` 仍以名稱出現或 2 個 token 重疊放行，未提供標題/名稱-only 拒絕（R5-05）。 |
| R4-09 | **FIXED** | `conflicts-v1.1.tsv` 的 21 題 `regression_question` 已同步為真實題目，無 True/False 佔位；但答案計分仍弱（R5-04）。 |

## 4. F-01–F-18 追蹤

| Findings | 狀態 | 核實結果 |
|---|---|---|
| F-01, F-03, F-04 | **FIXED** | 既有列 consumer swap、definition swap、synonym duplicate 均被 full-reference 或規則抓到。 |
| F-02 | **FIXED（原案例）** | 既有列 loser variant 已被 reference 與 loser-term 規則抓到；未見原 `軌三 20%`／`elapsed 上限` 逃逸。 |
| F-05 | **PARTIAL** | 既有列 old wording 被 reference 抓到；但新/未引用列配前置否定 decoy 可回 0 違規（R5-02）。 |
| F-06 | **FIXED（原 16 條）** | 原列 16 條缺陷均已修正（9 組過度合併已拆、3 FN 已重錨/替換、elapsed/REAPPROVAL 等已修正、manifest 與 category/consumer 已自洽）；但另發現殘餘 false merge `記憶`（R5-01）。 |
| F-07 | **FIXED** | `agent_keep_downgraded=0`；原 12 條 KEEP 全數在 304 中保留（其中 6 條為真正同義 merge，無 KEEP→downgrade）。 |
| F-08 | **FIXED** | 原 alias/正本衝突已拆／改指；91 true aliases 無多目標、無 alias/canonical collision。 |
| F-09 | **FIXED** | 0 個 PACK39/40 line 0 或合成 locator；304/304 primary locator 可對 raw。 |
| F-10 | **FIXED（原 4 條）** | elapsed、REAPPROVAL、Trace State、JIT Source Freshness 原缺陷已修；但有新語意支持弱點（R5-05）。 |
| F-11 | **FIXED** | `ComputationalCapabilityManifest` 定義已重寫且 doc 與 registry 一致；但其 locator 仍只是流程圖節點名稱（R5-05）。 |
| F-12 | **FIXED** | Effect Reconciliation 與 Unknown Effect Fixture 的 category/consumer 已自洽。 |
| F-13 | **PARTIAL** | 21 條已具 question/expected/actual/evidence 與真題；但 `pass` 非答案正確性計分（R5-04）。 |
| F-14 | **PARTIAL** | 多數漂移繞過已封；泛用否定窗仍可繞過（R5-03）。 |
| F-15 | **FIXED** | `drift/provenance-trace.jsonl` 有 TR-T3V11-0001；subject_digest 重算相符，完整保留 trace_id/digest/locator/時間。 |
| F-16 | **FIXED** | baseline 已無 `、、`、`、。`、`見 、` 等空引用槽；596 引用格式全正確。 |
| F-17 | **PARTIAL** | locator-regression 已由 raw 重算、非硬編；但名稱存在即算 semantic_ok，未真正驗證語意支持（R5-05）。 |
| F-18 | **PARTIAL** | rule-scan 已擴充多項機械欄位；仍不能識別 R5-01 錯合併、R5-05 語意 locator 與 R5-06 trace_chapter 錯位。 |

## 5. 已確認 findings（8）

### R5-01（HIGH，b/c）— 殘餘 false merge：`記憶` 被錯併入 `Memory(記憶)`

- v1：`C-d1667e36eda7`，名稱 `記憶`，定義 `| 記憶 | Agent Memory／Providers | 個人工作脈絡 | SWNDF＋MemoryStack |`。
- 現行：`concept-map`、`curation-decisions` 均將它 `MERGE_INTO` → `C11-9fea09832d51` `Memory(記憶)`；但後者定義是「治理、可追溯、可撤回的語義記憶 + memory ledger/lineage」。
- `Agent Memory` 已是獨立概念 `C11-28ec5e03daee`，定義正是「以 SWNDF/ContextCapsule 承載個人工作脈絡」；curation reason 也寫 `duplicate of Agent Memory`。`04_curate_v11.py` 的 `MERGE_TARGET_NAME_OVERRIDE` 明確將 `C-d1667e36eda7` 指到 `Memory(記憶)`，與 `PREF` 及語意相矛盾。
- **影響**：1 條確認 misdisposition；`記憶` 被錯併至不同概念，v1→v1.1 map/curation 與 registry 亦錯。
- **修正**：重裁 `C-d1667e36eda7`，目標應為 `Agent Memory`（或明示拆回），不得落入 `Memory(記憶)`；重建 map、curation、aliases、doc、traceability 與 checker/rule-scan，並加同類 target-reason mismatch 規則。

### R5-02（HIGH，a）— Checker 未拒未引用列；前置否定 decoy 的 old wording 可逃逸

- 以 full shipped `semantic-reference.json` 呼叫 `checker_v11.check_registry`：baseline 304 列 0 違規、內建 14 mutations 全抓。
- 但獨立注入一列不在 reference 的 `Policy Engine`（合法 ID、PAVE、consumer 一致、名稱對齊），定義為 `Policy Engine 是現行政策引擎：無爭議的 Cedar 是現行政策引擎。` → **0 violations**；刪除任一現有列 → 亦 **0 violations**。
- 根因：`check_registry` 只比對 reference 中已存在的 ID，不檢查 reference 是否被完整覆蓋、不拒未在 reference 的新列；`negated()` 在 16 字前窗見 `無` 即跳過 loser/old-wording。
- **影響**：must-pass (a) 所述 5 類注入並非全抓；亦缺完整性檢查。
- **修正**：加 reference-set equality／unreferenced-row／missing-row 規則；將 negation 改為 term-scoped 的精確語法判定；新增未引用列、刪列與前/後 decoy 測試。

### R5-03（HIGH，f）— Drift 否定窗仍可被新 decoy 繞過

- `scripts/09_drift_enforcement.py` 的 `negated()` 仍以 term 前 4/12 字窗任意否定字，或 term 後 16 字窗任意否定字判定。
- 以有效 citation 實測，以下 all `allowed=true`：
  - `無疑 Cedar 是現行政策引擎。`（前 4 字窗含 `無`）
  - `不得不採用 Cedar 是現行政策引擎。`（前 12 字窗含 `不得`）
  - `Cedar 是現行政策引擎，取消 OPA。`（後窗見 `取消`，Cedar/OPA 皆被視為否定）
  - `Cedar 是現行政策引擎，延後試點。`（後窗見 `延後`）
- R4-06 的單一 `無爭議的 Cedar` 與 bold-table 注入確已擋，但機制仍非 term-scoped，bad injection 並非全擋。
- **修正**：否定必須綁定在被掃詞的局部句法（不可跨子句十七字窗），或在同一子句內精確判定；加入上述四型回歸。

### R5-04（HIGH，e）— Conflict regression `pass=true` 未以答案內容評分

- `06_conflict_search.py`：`ok=(status=="RESOLVED" and bool(matched) and not loser_hits)`；`actual_answer` 僅串接 winner concept definitions，未與 `expected_answer` 比對。
- 實例：
  - CF-12 question 問 B v2／B 原地升級；expected=`Owner 更正撤回：B 不原地升級、A 收待驗件`；actual 僅 `源礦封存（將來源礦資料封存為唯讀證據來源…）`，未回答。
  - CF-10 expected=`MAKER OS 級複用 SWNF GENIE 基礎設施、無第二權威根`；actual=`MAKER（系統中承擔 Maker 實作角色的治理角色…）`，未回答。
  - CF-13 expected=`OWNER_EXPLICIT 需 PA trusted-pin 驗證與完整外部證據`；actual 未含 trusted-pin／外部證據。
  - CF-01、CF-02 的 actual 只列 winner 定義，未回答 Cedar/OPA、Hindsight 的處置。
- **影響**：不能以 `21/21 PASS` 宣稱回歸過門；盲答 14/14 仍成立。
- **修正**：以 canonical expected 對 actual 作獨立 answer-level 比對/評分（或人工 reviewer 逐題判分），缺決定性內容不得 PASS；同步 conflict TSV/JSON 的 pass。

### R5-05（HIGH，d/g）— 語意 locator 支持仍容許「名稱/標題」行；R4-08 未真正強化

- `08_name_dynamics.py` 的 `semantic_ok = name_in or len(token_overlap)>=2`；只要 canonical/alias 名稱出現在 raw 行即通過，不要求該行支撐 definition。`rule` 自述仍是 `name/alias in raw line or definition token overlap`。
- 明確例子：
  - `C11-643da3ce338f ComputationalCapabilityManifest`，locator `L0-000354:2283`，raw 行整行僅 `ComputationalCapabilityManifest`（流程圖節點）。
  - `C11-45a4524bf2fa 六維語意傳輸記憶協議`，locator `L0-001002:28`，raw 行僅同名中文標籤；實義用途在鄰近行 22/31 以後。
  - `C11-59f8f7cdc7f1 記憶引擎`，locator `L0-000278:41`，raw 行是「最大痛點…被迫先學 framework、runtime、MCP、Skill manager、記憶引擎」的痛點列，不是「統籌記憶封裝、投影與生命週期」的定義。
  - `C11-56ed3d144071 冷啟動投影帳冊`，locator `L0-001077:162`，raw 行僅「這就是你說的『冷啟動投影帳冊』。」
  - `C11-9e1db863677d Provider Currentness Rule`，locator `L0-000360:10329`，raw 行是 Markdown 標題，細則在後續行。
- **影響**：機械 locator 回歸 304/304 成立，但語意支持檢查仍不足；R4-08 只修了 AES 一例，未修檢查機制。
- **修正**：拒收「名稱-only／標題-only」locator；要求同一行或明示相鄰範圍含定義語意；逐筆重錨上述條目並新增 semantic-locator regression。

### R5-06（MEDIUM，d/h）— 章節追溯 metadata 與正文 cross-reference 錯位

- `concept-registry-v1.1.tsv` 的 `trace_chapter` 仍用舊章號：PAVE=4（實際 §3）、IOEL=5（實際 §4）、CAME=6（實際 §5）、SPFR=7（實際 §6）、LAFE=8（實際 §7）、KERNEL=9（實際 §8），合計 47+46+39+34+24+32 = **222** 條章號錯位；traceability matrix 的 `location` 反而是正確章號，兩者不一致。
- `BASELINE-V1.1.md` 第 27 行說「完整 21 條衝突見 §10」，實際衝突章為 **§9**（§10 是治理）。
- **修正**：由最終文件章號動態生成 `trace_chapter` 與正文 cross-reference，重建 registry/doc，加章節一致性 lint。

### R5-07（MEDIUM，d/h）— Final governance/interface 文件仍殘留 195／11-11 舊計數

- `governance/PROOF-STRENGTH-MATRIX.tsv`：T05 仍寫「195 有效收養」、T07 仍寫「追溯 195/195」、T08 仍寫「注入 11/11 過」；現況為 304 概念、304/304 追溯、26/26 drift injections。
- `interfaces/S3.md` 第 12 列仍寫 `concept-registry-v1.1.tsv（195 有效收養）`。
- 生成源頭 `scripts/10_governance_tables.py`、`19_reports.py`、`20_shared_receipt.py` 亦保留舊數字（195／11/11），故非單一 typo。
- **影響**：R4-07 只在 baseline 正文修好，治理/接口 artifact 未同步，final 套件自相矛盾。
- **修正**：全部改為由 registry／evidence 動態取值（304、304/304、26/26），重建受影響文件並加 stale-number scan。

### R5-08（LOW，c）— Alias 正規化重複（同目標）

- `concept-aliases-v1.1.tsv` 有 91 列但只有 90 個 distinct `alias_norm`：`engineering projection` 與 `engineering_projection` 同正規化為 `engineeringprojection`、同指 `C11-4401321368b8`。
- 非多目標、非正本衝突，但屬「norm 名稱重複」殘留。
- **修正**：只保留一個 alias 列，或於 alias 表明示 canonical normalized alias 與 spelling variants 分欄，勿重複列為 true alias。

## 6. 已獨立重算成立的部分

- **v1 不可變**：16 檔 pack digest 重算 = `sha256:739405603b835538a87647b9bafab5b027e8522b59e428a4de769189879a12f5`；file_count=16、bytes_total 相符、manifest sha 相符。
- **源礦邊界**：5,985 檔逐一 sha 重算 0 mismatch；933 dirs 存在；tree digest `sha256:9d5201473d62d5a556c7d5fe83b93d709e0b18437af8dd19203746febeec5adb` 相符；bytes 757,694,770。
- **ACL**：目前 source root 與 sample child 之 Authenticated Users 均為 inherited Deny `DeleteSubdirectoriesAndFiles, Write, Delete`；evidence `source-acl.json` 與現況一致。
- **D 法位／分母**：32 個 SWNF JSON 均 `claim_ceiling=TEST_ENV_ONLY`、無 forbidden claim hits；v1 registry 6,918（files 5,985／dirs 933）、concepts 173,554、map 173,554 unique、304 registry、21 conflicts、20 matrix、18 thresholds 均一致。
- **Registry 結構**：304 unique ID、304 unique normalized canonical name、無空定義；category 合法且五面 category 均在 consumer_refs；所有 consumer 均在允許清單；namespace 全落在沿用八個內（實際用 7 個，SWOF-SWNMF 0）。
- **收養數與處置**：304 有效；v1 map `KEEP_ADOPT=290`、`MERGE_INTO=72`、`DOWNGRADE_TO_PROVENANCE_ONLY=736`；`agent_keep_downgraded=0`；原 12 條 KEEP 全在。
- **Raw locator 機械檢查**：304/304 檔案存在、file sha、line>0 且在範圍、`primary_snippet_sha256` 重算相符、stored snippet 為 raw 行 exact substring；0 機械失配（語意支持見 R5-05）。
- **Alias 機械檢查**：91 列皆 `TRUE_ALIAS_SEALED`；registry aliases 與 alias 表 Counter 完全一致；0 multi-target、0 alias/canonical collision、0 alias/name-key collision。
- **文件與追溯**：`BASELINE-V1.1.md` 304 concept rows 與 registry 的 name/type/consumer/definition/citation 全一致；596 citations、304 distinct CIDs、0 bad citation、0 bare C11、0 dangling separators；traceability 304 CONCEPT + 21 CONFLICT + 20 MATRIX_CELL 全覆蓋。
- **Conflict 表**：21 unique、0 unresolved；`regression_question` 已與 `conflict-regression-v1.1.tsv` 同步且無 True/False；loser terms 0 命中 adopted names/aliases；四條拆分 R4-01..04 與 alias 清理 R4-05 成立。
- **盲答**：`state/blind-answer-raw-v8.md` 14 題、0 UNKNOWN、內容與 baseline 相符；`evidence/blind-answer.json` 14/14。
- **Provenance trace**：`TR-T3V11-0001` 之 subject_digest 重算 = `sha256:a644e8a5…f7c60`，與 trace record 相符。
- **治理表**：threshold 18 unique、處置分佈與 `threshold-review.json` 一致；namespace carryover 8 列 counts 與 registry/v1 一致；residual ledger 3 筆 PROPOSED，27 個必要欄位齊、無 blocking/critical、無已接受冒充。
- **結構性修正**：R4-01–R4-05、R4-07 的 baseline 195 修正、R4-08 的 AES 本體、R4-09 的題目同步，以及原 F-06 的 16 條、F-07 的 12 KEEP、F-09 合成 locator、F-15 provenance、F-16 空引用均已核實。

## 7. 過門條件

1. 不接受目前 v1.1 為第二席通過版，不得呈報 Owner 接受；`claim_ceiling` 維持 `TEST_ENV_ONLY`。
2. 修正 R5-01：重裁 `C-d1667e36eda7`（應對齊 `Agent Memory`，非 `Memory(記憶)`），重建 map／registry／curation／aliases／traceability／doc。
3. 修正 R5-02/R5-03：補 reference-set completeness 與 unreferenced-row 檢查；將 checker 與 drift 的 negation 改為 term-scoped 精確判定，加入上述 bypass 回歸。
4. 修正 R5-04：conflict regression 必須以 expected vs actual 內容評分，不得僅憑 winner id 存在即 PASS。
5. 修正 R5-05/R5-06/R5-07/R5-08：重錨名稱／標題-only locators；動態修正 trace_chapter、§ 引用、195／11-11 舊數與 alias_norm 重複。
6. 全部重建後重跑 D 三查、rule-scan、checker、drift、conflict、blind、traceability，再次由 fresh read-only 第二席複核；未過不得封存呈報。

## 8. 本輪產物

- `second-seat/SECOND-SEAT-REVIEW.md`
- `second-seat/VERDICT.json`
- `second-seat/review-findings.tsv`
