# AMBP Addendum 01 — GBRAIN 資料腦 / CAME 完整承接（Owner additive 2026-12-29）

> 併入現行 `AMBP-FULL`（條款 C-37..C-42）；additive strengthen，不刪不改原 C-01..C-36。
> 來源：Owner 2026-12-29 增補指令；`research/2026-12-27_五SESSION_SUNF-VNMCE整合研究包/07_SWNF-GENIE_GENIE-MAKER工程整合方案CKRS/CAME_正式規格_v0.1_2026-12-27.md`（Owner 2026-12-27 定版命名銜接）；`.../CKRS_SWNDF-DB資料腦_應用於三層單一入口主房記憶_2026-12-27.md`（SWNDF 九條語意規則）。研究文件於本票只作需求來源，不當 baseline-v1.1 規範引用；兩者 sha256 入 `evidence/gbrain/SOURCE-LOCATORS.json`。
> 宣稱上限：`TEST_ENV_ONLY`。本增補更改的是本票自有目錄的 AMBP/實作/驗收，不動現行 baseline-v1.1 bytes。

## 1. 命名鏈（三名一體、法位分明）

**SWNDF 語意世界資料場（概念母體）→ GBRAIN 資料腦（GENIE 產品面）→ CAME — Context Atlas Memory Engine（可落地技術實現）**

- 概念不施工；產品不定義真相；引擎不冒充概念。三者 `authority_over_engine=false`。
- CAME 是 SWNF GENIE 治理面之下的資料腦服務：服務 L1 主房與 L2 副房共享記憶，L3 工作房只收 CAME 打包的記憶包；CAME 不是控制面、不是 MAKER、不是驗收者。

## 2. SWNDF 九條語意規則 → CAME 強制落點（全數在本票 `geniefull.gbrain` 實作）

| 規則 | 語意 | CAME 實作落點 | 驗收 |
|---|---|---|---|
| SWNDF-R1 | Context＝derived projection；Memory＝durable state | `GBrainStore.project_as_view()` 唯讀；durable claims 不被投影覆寫 | ACC-37 selfcheck |
| SWNDF-R2 | Checkpoint→Dehydrate→Rehydrate→Revalidate；不還原舊對話當 canonical | `checkpoint()` / `rehydrate()` 標 canonical=false＋強制 revalidate | ACC-37 |
| SWNDF-R3 | Current-state/supersession；舊定案不復活；禁 silent LWW；同 epoch 雙 ACTIVE 明示衝突 | `supersede()` 保留歷史；`as_of()`；`detect_conflicts()`；`strict_conflict` typeded refusal | ACC-39 |
| SWNDF-R4 | Semantic Interest/AOI＋token_budget；不收全世界 | `query_budget()` 依 token_budget 截取、`world_not_injected=true` | ACC-37 |
| SWNDF-R5 | WIKI 編譯層＋RAG 檢索層分工 | `wiki_projection()` 標 compiled=true/truth=false；查詢走 claims | ACC-37 |
| SWNDF-R6 | 檢索複雜度階梯 R0–R9＋升級量測閘 | `retrieval_ladder()` 預設只啟 EXACT/FTS5_BM25；VECTOR/GRAPH 需 gate | ACC-37 |
| SWNDF-R7 | Candidate writeback＋owner admission＋雙寫禁令 | `write_claim()` 無 accepted ERC 拒寫；`stage_candidate/admit_candidate`；`write_from_external_wheel()` 永久拒絕 | ACC-40 |
| SWNDF-R8 | Steward 維護面分離；提議者不得自驗 | `steward_propose()` 無 canonical authority；`steward_self_verify()` 拒絕 | ACC-37 |
| SWNDF-R9 | SourceRoot 最小握手；原文留原地 | `source_root_handshake()` original_stays_in_place=true/canonical_text_moved=false | ACC-37 |

## 3. 主張（claim）schema（C-38）

必要欄位：`claim_id`、`claim`、`source`（來源）、`legal_position`（法位：定案／紅線／目標／偏好）、`valid_from`（有效時間起）、`valid_until`（可空）、`confidence`（0–1 信心）、`status`（CANDIDATE/ACTIVE/STALE/SUPERSEDED/WITHDRAWN/TOMBSTONED）、`scope`、`generation`、`recorded_at`（記錄時間）、`support_set`（≥1 指向封存原文）、`intent_binding_id`；可選 `supersedes_ref`、`concept_id`。
缺任一必要欄位、法位不明、信心越界、support_set 空 → `CLAIM_SCHEMA_INVALID`（typed refusal），不寫入。

## 4. 多時態權威（C-39）

- 每個 claim 同時保有有效時間（valid_from/valid_until）與記錄時間（recorded_at，transaction time）；`as_of(valid_time, known_at)` 只回傳在該有效時間成立、且於 known_at 前已記錄的現行 claim。
- 取代鏈：`supersede(old, new)` 舊 claim 保留為 `SUPERSEDED`（不刪）；在 new 的 recorded_at 之前查 known_at 仍看得到舊 claim；新 claim 的有效時間起點後才取代。
- 同 scope/generation 且有重疊有效區間的兩個未互相取代 ACTIVE claim → `SAME_EPOCH_DOUBLE_ACTIVE_CONFLICT`；不 silent last-write-wins、不偷選。

## 5. 未驗收不寫入＋雙寫禁令（C-40）

- `write_claim(claim, acceptance)` 無 `acceptance.state=ACCEPTED`＋digest → `UNVERIFIED_WRITE_REFUSED`，store 不新增任何 claim（未驗收不寫入）。
- `stage_candidate` 只進 CANDIDATE 暫存，不可被 `as_of` 查到；`admit_candidate` 仍須 accepted ERC 才進 ACTIVE。
- 外部記憶輪子（Hindsight 等）只能回候選／投影；`write_from_external_wheel()` 永遠 `EXTERNAL_WHEEL_CANNOT_WRITE_TRUTH`。

## 6. 內部語意模型對帳協議（C-41）

`reconcile_internal_model(claims, concepts, engine_model_version)` 產出對帳收據：
- `matched`、`definition_mismatch`、`missing_concept_binding`、`unreferenced_concepts_count`、`conflicts`；
- `status` ∈ `CONSISTENT / DIVERGENT / UNKNOWN`；`auto_merged=false`、`authority_self_resolved=false`；
- 有分歧 → `requires_independent_adjudication=true`，不自行合併、不自行裁決權威；
- 每次對帳必帶 canonical digest；可重算。

## 7. Gen1 薄核邊界（C-42）

- Gen1 CAME 薄核（無 `legal_position`／`confidence`／`valid_from`／`recorded_at`／支撐集／多時態）**不得冒充完整 GBRAIN 承接**。
- `inheritance_from_gen1_thin(record)` 對薄核一律回 `full_inheritance=false`、列 `missing_fields`、`claim_created=false`、`gen1_thin_core_is_not_full_inheritance=true`。
- 完整形只在本票 `IMPLEMENTATION/geniefull/gbrain.py` 被視為 GBRAIN/CAME 實作；Gen1 檔全程唯讀，不以此冒充已完成。

## 8. 併入與 delta 重驗紀錄

- 併入方式：AMBP 尚未經 Owner 接受凍結；本票以 additive 增補條款 C-37..C-42 入 `AMBP/CLAUSES.tsv`、`AMBP/ACCEPTANCE-CASES.tsv`、`AMBP/TRACEABILITY-MATRIX.tsv`，並產出 `MUST-PASS-FREEZE-ADDENDUM-01-GBRAIN.json`。
- 受影響範圍：C-11/C-12（CAME 完整形）、C-24（薄形遷移）、C-37..C-42（新增）；delta 重驗=重跑全量 42 驗收案例＋`evidence/gbrain/DELTA-REVALIDATION.json`。結果見該檔。
