# 第二席 checker 複核報告 — round-6 final candidate

> **受測版本**：`baseline-v1.1`（`CANDIDATE_FOR_SECOND_SEAT_REVIEW`）｜**宣稱天花板**：`TEST_ENV_ONLY`
> **角色**：fresh read-only 第二席 checker（maker 不得自判過門）
> **結論**：**`pass = false`**。確認 2 條概念語意誤處置（`C11-a487023b4890`、`C11-afcfa97ebb85`），另有 conflict 綁定、map、alias、漂移閘、殘餘帳與證據完整性 findings。不得呈報 Owner 接受。

## 0. 執行邊界與方法

- 本席只讀取本票檔案與唯讀來源；未修改 `baseline-v1`、`baseline-v1.1`、`evidence`、`scripts`、`state` 或其他檔案。寫入僅限本目錄三個指定產物（本報告、`VERDICT.json`、`review-findings.tsv`）。
- 來源 ACL 只做權限檢查與唯讀 open probe；未寫入來源礦，未對外發布，未花費，未讀取本票以外 secret/憑證。
- 實際重算/重跑：v1 pack digest、source tree digest、304 locator file/hash/line/snippet、v1 sample audit rates、checker baseline + mutations、conflict answer content scoring、alias/map invariants、drift 官方 30 injections + 額外 bad bypasses、D/legal/stale/rule scan、ACL 與寫入 probe、deep-extraction 計數與 hash。

## 1. Must-pass (a)–(h) 判定

| Gate | 結論 | 獨立核實摘要 |
|---|---|---|
| **(a)** checker 變異鑑別力 | **PASS** | 以 shipped full `semantic-reference.json` 重跑 `check_registry`：baseline 304 → **0 violations**；17 個 mutation 全抓（5 類語意錯誤、unreferenced row、deletion、preposed-decoy 均在內）。附註：`MUT-CONSUMER-MEMORY-GATE` 實際未觸發 `CONSUMER_DOMAIN_MISMATCH`（由 reference/category 規則抓到），不影響「全抓」判定，但 domain heuristic 仍有盲點。 |
| **(b)** 分層誤處置率 | **FAIL** | v1 盲抽分層數字重算全對（CORE 94/90/23=25.56% FAIL；winners 31/26/14=53.85% FAIL；other 200/186/114=61.29% FAIL；overall 325/302/151=50.00% FAIL；檔案層 110/110/0 PASS），>5% 整批退回成立。但 v1.1 304 條中確認 **2 條 semantic misdisposition**（R6-01、R6-02）；另有 reason-target 假陽性（R6-08）與 consumer/kernel alignment 證據無效（R6-09）。 |
| **(c)** 變體殘留 | **FAIL** | canonical norm 名稱重複 0、definition 重複 0、`alias_norm` 重複 0、alias 多目標 0；但存在 **alias/正本碰撞**：`Ordered mechanism`（`orderedmechanism`）等於 `Ordered Mechanism` 的 canonical norm，仍以 `TRUE_ALIAS_SEALED` 計入 90 條真別名（R6-05）。另有 3 條 provenance 升格未反映在 v1→v1.1 map（R6-04）。 |
| **(d)** 追溯覆蓋 | **FAIL** | 304/304 概念均在文、601 個 inline citation 的 id/locator/digest 全部可解析（0 mismatch）、21 衝突/20 格/18 門檻/章節 cross-ref 均在文。但：CF-12 winner 綁到 `源礦封存`（R6-03）；3 條 provenance 升格 map 未更新（R6-04）；baseline §2 5% 品質門引用兩個不支持該主張的概念（R6-06）；consumer/kernel mapping 有 `lease`⊂`release` 假陽性（R6-09）；部分 locator 只部分支持定義（R6-12）。 |
| **(e)** 矛盾掃描＋盲答 | **PASS（僅限內容計分與盲答）** | 以實際 §9 渲染答案重算 21/21 required-term 內容分全部 PASS；`conflict-answer-scoring-selftest.json` 5/5（含截斷、半答、loser-wins、empty 皆 FAIL）；`state/blind-answer-raw-v10.md` 14/14 有作答，內容逐題對照本體無實質錯答，無 UNKNOWN。**注意**：CF-12 的 `winner_concept_ids`/winner_terms 仍錯（列 R6-03，屬 d 追溯缺陷；不改變本 gate 的答案內容計分判定）。 |
| **(f)** 漂移執法 | **FAIL** | 官方 30/30（27 bad 全擋、3 good 全放行）、baseline lint 0、漂移五數 0、provenance trace 1 筆且 sha 與 evidence 一致（`f4271acc...`）。但 `check_text` 仍可被新 bad injections 繞過：同一行第一 occurrence 被否定、第二 occurrence 再斷言（`Cedar 已撤回；Cedar 是現行政策引擎。`）與已知 `| CF-01 |` 前綴的 forbidden loser/source line 均 allowed=true（R6-07）。 |
| **(g)** D 三查／規則／locator／ACL／digest／stale | **FAIL** | 個別機械檢查多數通過：法位 36 個 SWNF JSON 全部 `TEST_ENV_ONLY` 且無 forbidden claim；denominator 7,190/6,918/173,554/304 一致；v1 pack digest `sha256:739405603b835538a87647b9bafab5b027e8522b59e428a4de769189879a12f5` 與 16 檔 manifest 一致；source tree 5,985 檔 0 mismatch、757,694,770 bytes、tree digest `sha256:9d5201473d62d5a556c7d5fe83b93d709e0b18437af8dd19203746febeec5adb` 一致；ACL DENY (DE,WD,AD,WEA,DC,WA) 且唯讀 write probe 兩路皆 Permission denied、mtime/size 未變；stale-number scan 0。惟「全表規則掃描 0 違規」不成立：scan 未涵蓋 alias/正本碰撞、3 條 stale map、consumer/kernel 假陽性，且 locator 語意支持仍過寬（R6-05/R6-04/R6-09/R6-12）；deep-extraction digest 標示亦不實（R6-11）。 |
| **(h)** 第二席獨立 verdict | **FAIL** | 本報告判定 `pass=false`；候選不得呈報 Owner 接受。 |

## 2. Round-5 R5-01..R5-08 修補核實

| R5 | 核實結果 | 實測 |
|---|---|---|
| R5-01 | **部分修好，仍有漏洞** | `C-d1667e36eda7 記憶` 現在 map → `C11-28ec5e03daee Agent Memory`；`C11-9fea09832d51 Memory(記憶)` 保留。但新增 reason-versus-target 檢查對 `C-0dd29cfabb0c`/`C-402ee73d9e35`（reason `duplicate of UNKNOWN_EFFECT`，實際 target `禁止 blind retry`）假通過，0 failures 不成立（R6-08）。 |
| R5-02 | **PASS** | full reference baseline 304→0 violations；17 mutations 全抓，含 delete row、unreferenced Policy Engine row、preposed decoy。 |
| R5-03 | **FAIL（官方案例通過但閘仍可繞）** | 30/30（27 bad+3 good）全對，baseline lint 0，provenance trace 落盤；4 個明示 bypass 被擋。但重複 occurrence 與 known-CF 豁免新 bypass 仍 allowed（R6-07）。 |
| R5-04 | **部分修好** | §9 實際渲染答案內容計分 21/21，5/5 selftest 正確；但 CF-12 `winner_terms`/`winner_concept_ids` 仍是 `源礦封存`，baseline §9、regression supplement、traceability 同步錯誤（R6-03）。 |
| R5-05 | **指定五例 PASS；規則仍偏寬** | `ComputationalCapabilityManifest`→L0-000354:2271-2299、六維協議→L0-001002:22-28、記憶引擎→L0-000386:3491、冷啟動投影帳冊→L0-001099:6396-6406、Provider Currentness→L0-000360:10331-10346 均確實含定義語意；4 個負控制全拒。惟其他列仍有 partial-support（R6-12）。 |
| R5-06 | **PASS** | 304 列 `trace_chapter` 全對（PAVE=§3 等六類 222 列已修）；BASELINE §2 cross-ref 為 §9；chapter-consistency 0 mismatch。 |
| R5-07 | **PASS** | `PROOF-STRENGTH-MATRIX` T05=304、T07=304/304、T08=30/30；`interfaces/S3.md`=304；stale-number scan 0；腳本不再硬編舊數字。 |
| R5-08 | **部分修好，仍有 alias/正本碰撞** | 90 列、90 個 alias_norm、0 多目標/0 alias_norm 重複；但 `Ordered mechanism`→`Ordered Mechanism` 自己就是 canonical norm 相同（R6-05）。 |

## 3. 獨立重算的關鍵數字

- v1 pack：16 檔，recomputed pack digest = `sha256:739405603b835538a87647b9bafab5b027e8522b59e428a4de769189879a12f5`（與 manifest/PACK-DIGEST 一致）。
- 來源礦：5,985 檔、933 dirs、757,694,770 bytes，0 hash mismatch，tree digest = `sha256:9d5201473d62d5a556c7d5fe83b93d709e0b18437af8dd19203746febeec5adb`。
- v1.1：304 有效收養（unique 304）；v1 concepts 173,554；map 173,554（unique 173,554；KEEP_ADOPT 290、MERGE_INTO 72、DOWNGRADE 736、RETAIN_AS_PROVENANCE_ONLY 172,414、RETAIN_AS_SUPERSEDED_BY 24、RETAIN_AS_DEFER_TRIGGER 5、RETAIN_AS_REJECT_ARCHIVE 4、RETAIN_AS_MERGE_INTO 9）。
- aliases：90 列，90 distinct alias_norm；0 multi-target；**1 canonical-norm collision**（`orderedmechanism`）。
- conflicts：21 列全 RESOLVED、0 unresolved；matrix：20 列（DIRECT 9 / PARTIAL 8 / N/A 3）；threshold 18；namespace 沿用 8 labels（7 個有 adopted rows，`SWOF-SWNMF` 為 v1 沿用 0 adopted）。
- baseline：601 citations、304 個 distinct cited concept_id、0 bare C11、0 locator/digest mismatch；304 concepts / 21 CF / 20 matrix / 18 thresholds 均出現。
- drift：官方 injections 30/30（27 bad+3 good）；baseline lint allowed=true；provenance trace 1 record，sha `f4271acc9eb31ae597ddac0dd0f06bde0bb821fdb9b8221a2c349597cd2561c5`，record 的 subject_digest 與 text_sha256 一致。
- D legal marker：36 個 schema SWNF JSON 全 `TEST_ENV_ONLY`，無 `formal_qualification=true` 等 forbidden claim。
- v1 盲抽：CORE 94（eff 90, unknown 4, mis 23, 25.56%）；conflict winners 31（eff 26, unknown 5, mis 14, 53.85%）；other 200（eff 186, unknown 14, mis 114, 61.29%）；overall 325（eff 302, unknown 23, mis 151, 50%）；file stratum 110（mis 0, PASS）。

## 4. Findings（詳見 `review-findings.tsv`）

- **R6-01 HIGH b/d** `C11-a487023b4890 提取升級基線` 定義錯成「治理規則」，來源 PACK40:61/64 明定其為 B 的凍結基線第二物件（三對象凍結之一）。**確認語意誤處置 #1**。
- **R6-02 HIGH b** `C11-afcfa97ebb85 人格核引擎` 定義把「十二角融核引擎未實作 L 軸、ASCE-7A L 軸負責生命週期、AURORA 若成為認知引擎應補充」錯寫成「人格核引擎須明確實作 L 軸生命週期」。**確認語意誤處置 #2**。
- **R6-03 HIGH d** CF-12 仍把 winning concept/term 綁到 `源礦封存`（C11-4fb8...，PACK40:18），與 B v2 現行口徑無關；`凍結設計基線`（C11-7d50...，PACK40:61）才是含「不原地升級…不發 B v2」的支持概念。regression supplement、baseline §9 與 traceability 同步錯。
- **R6-04 HIGH c/d** 三條 `DEEP_EXTRACTION_PROVENANCE_FALSE_NEGATIVE` 已在 registry 收養，但 v1→v1.1 map 三列仍 `RETAIN_AS_PROVENANCE_ONLY` 指回舊 v1 id，name-dynamics 只因特殊分支而未報錯。
- **R6-05 HIGH c** alias `Ordered mechanism` 等於 canonical `Ordered Mechanism` 的 norm（`orderedmechanism`），屬 alias/正本碰撞；90 真別名計數與 R5-08 聲明不實。
- **R6-06 HIGH d** baseline §2 line 30 的 5% 品質門主張引用 `提取升級基線`/`凍結設計基線`（PACK40:61），兩者與 5% 品質門無關；應引 `無配額分配（成本只記錄）` 或 TH-04。來源是 `11_build_baseline_doc.py:126` 硬編。
- **R6-07 HIGH f** drift `check_text` 只查每行第一個 loser occurrence，且任何已知 `| CF-xx |` 行全豁免；重複 negation→assertion 與 known-CF malicious line 均可通過。
- **R6-08 HIGH b** reason-target guard 的 0 failures 為假陽性：`C-0dd29...`/`C-402ee...` 的 reason 為 `duplicate of UNKNOWN_EFFECT`，實際 target 為 `禁止 blind retry`。
- **R6-09 MEDIUM b/d/h** consumer/kernel alignment 證據是 tautology（sample pool 已按 consumer 篩選，再比對 consumer_refs；kernel aligns 硬編 True），且 substring `lease` 命中 `release` 造成 K-DELEGATION-DECAY 的假陽性引用。
- **R6-10 MEDIUM h** `residual-ledger-v1.1.json` 漏掉 v1 ledger 中仍 `PROPOSED` / `PENDING_SECOND_SEAT` 的 R-T3-01，note 卻稱 R-T3-01/05 closed。
- **R6-11 MEDIUM g/h** `deep-extraction.json` 的 `*_sha256` 是 LF-normalized text hash 而非檔案 bytes SHA（與 state/*.tsv raw SHA 不符）；TH-15 evidence 指向不存在的 `evidence/checker-mutation.json`。
- **R6-12 MEDIUM d/g** locator regression 規則仍過寬：AES PACK40:22 缺定義中後段「五件外唯一控制面/單一收據帳」條款（只存在 PACK40:125）、`修補投影` L0-001495:785 僅片段（定義其餘細節在 783-788）、五契約核心列只引 PACK40:6 整合來源列。

## 5. 處置條件

1. 不得呈報 Owner 接受；`claim_ceiling=TEST_ENV_ONLY` 不變。
2. 先修 R6-01/R6-02（語意本體）、R6-03/R6-06（conflict/正文引用）、R6-04/R6-05（map/alias）、R6-07/R6-08（閘門）、R6-09/R6-10/R6-11/R6-12（證據/殘餘/對位）。
3. 修後重建 registry、doc、map、aliases、conflicts、regression、traceability、semantic-reference、governance/interfaces、all evidence，並重跑 checker/drift/conflict/blind/locator/rule/D/digest/ACL，再請 fresh read-only 第二席複核；未過不得進 Owner 接受。
