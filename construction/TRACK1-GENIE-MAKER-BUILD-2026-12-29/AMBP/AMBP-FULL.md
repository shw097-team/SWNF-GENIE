# AMBP-FULL v1.0 — GENIE MAKER → SWNF GENIE 完整版建造藍圖

> AMBP-ID：`AMBP-FULL-TRACK1-2026-12-29`
> 上位：Owner 意圖錨點（軌一＝GENIE MAKER→SWNF GENIE 建造線）＋`PRIVATE-ENOUGH-STANDARD-v3`＋現行有效政策包。
> 宣稱上限：`TEST_ENV_ONLY`；`host_authenticity_verified=false`；`formal_qualification=false`；`production_release=false`；`public_release=false`；`owner_acceptance=PENDING_OWNER`。
> 規範基線：`baseline-v1.1`（pack digest `sha256:80472a081d961ea1f811ca2cc6c3e2aa1e59f8737e355a82b20b812dbc343a89`；306 收養概念；21 衝突全 RESOLVED；173,554 ID 全映射）。**本 AMBP 不直引源礦、不引討論稿作規範；`PROVENANCE_ONLY` 172,411 條禁用為規格。** 引用一律 `concept_id＋locator＋版本 digest`，格式依 `[C11-xxxx|locator|baseline-v1.1|v1:sha256:7394…]`。
> 本文件由 `TRACK1-GENIE-MAKER-BUILD-2026-12-29` 編制；只寫本票目錄與共用收據 append；軌二／軌三／基線／源礦／Gen1／AES 全程唯讀。

---

## 0. 閱讀方式與規範來源

1. 本 AMBP 承接已結案的 `SWNF GENIE_Workspace/gen1/AMBP-1.md`（薄四件）並擴至完整形；薄形是第一里程碑，不是範圍上限。
2. 五件家族名以 v1.1 正名：PAVE、IOEL、CAME、SPFR、LAFE [C11-749cbd945dd1|PACK40:119-123|baseline-v1.1|v1:sha256:739405603b835538a87647b9bafab5b027e8522b59e428a4de769189879a12f5]；單一 control plane 為 AES [C11-49b678d6cee2|PACK40:125|baseline-v1.1|v1:sha256:739405603b835538a87647b9bafab5b027e8522b59e428a4de769189879a12f5][C11-f8ed5c4e15ba|PACK40:125|baseline-v1.1|v1:sha256:739405603b835538a87647b9bafab5b027e8522b59e428a4de769189879a12f5]。
3. 已完成政策的現行口徑不得回退：政策引擎唯一執法面＝表格＋CEL [C11-6f09fdbc3749|PACK40:127|baseline-v1.1|v1:sha256:739405603b835538a87647b9bafab5b027e8522b59e428a4de769189879a12f5][C11-d822c6819c39|PACK40:133|baseline-v1.1|v1:sha256:739405603b835538a87647b9bafab5b027e8522b59e428a4de769189879a12f5]；記憶引擎一期＝CAME（FTS5）[C11-cdb87f897d9b|PACK40:119-123|baseline-v1.1|v1:sha256:739405603b835538a87647b9bafab5b027e8522b59e428a4de769189879a12f5]。衝突勝敗口徑以 `baseline-v1.1/conflicts-v1.1.tsv` 21 條為準。
4. 任何工單／設計正文引用須帶 `baseline_version`、`version_digest`、`concept_id`、`locator`、`claim_ceiling=TEST_ENV_ONLY`；缺者視為漂移（見 `TRACK3-BASELINE-V1.1-2026-12-28/drift/WORK-ORDER-CITATION-FORMAT.md`）。
5. 本 AMBP 的 42 條可執行條款編號 `C-01`..`C-42`（36 條原條款＋6 條 Owner additive GBRAIN/CAME 增補條款，見 §14 與 `AMBP/ADDENDUM-01-GBRAIN-CAME.md`）；每條在 `AMBP/CLAUSES.tsv`、`AMBP/ACCEPTANCE-CASES.tsv`、`AMBP/TRACEABILITY-MATRIX.tsv` 有 1:1 落點，對應 `tests/test_full_acceptance.py::test_acc_XX_*`。

---

## 1. 系統邊界、責任矩陣與防漂移

### 1.1 軌別歸屬（依 CKRS 三軌總執行方案升級版 2026-12-29，Owner 已接受定版）

| 資產／工作 | 擁有者 | 本票權限 | 防漂移規則 |
|---|---|---|---|
| GENIE MAKER→SWNF GENIE 完整 AMBP、完整形實作、驗收、量測、S3 判定 | 軌一（本票） | 可寫本票目錄 | 不寫他人目錄；不直改基線；跨軌問題只入修復佇列 |
| E12 解碼、供件 `supply-v3`、shadow backflow 接收器 | 軌二 | 唯讀消費 | 不重跑解碼、不改供件；envelope 未 finalized／placeholder 殘留即拒收 |
| baseline-v1.1、版本治理、飛輪接口 | 軌三 | 唯讀消費 | 不直改現行基線 bytes；additive 候選只落本票目錄，經二席複核後只在本票帳生效 |
| L1/L2/L3 艦隊骨架、R-FLEET 殘餘、T08 補送包 | L1~L3 施工線 | 唯讀消費 | 不改 fleet；只做 T6 C2 複驗與補送觸發評估 |
| AES control plane、P1/P2、policy/gate | AES 施工線 | 唯讀消費 | 不修 P1、不動 source、不碰憑證 |
| 共用收據帳 | 共用 | 僅 append 本票 segment | 既有 bytes 不變；hash chain 連續 |

### 1.2 不變量

1. 宣稱不超標：本票所有輸出一律 `TEST_ENV_ONLY`；`host_authenticity_verified=false`；`formal_qualification=false`；`production_release=false`；`public_release=false`。
2. 不假完成：任何完成宣稱需 `requirement_id→acceptance_id→real_entrypoint→executed_receipt→observed_outcome→verifier_verdict`；`UNVERIFIED/NOT_RUN/TIMEOUT/UNKNOWN` 保留原狀 [C11-5d2720ce52e3|L0-004979:350|baseline-v1.1|v1:sha256:739405603b835538a87647b9bafab5b027e8522b59e428a4de769189879a12f5]。
3. 不自簽：Owner acceptance 只由 Owner 決定；Gen1 `owner_acceptance=PENDING_OWNER` 併入本票接受卡一次呈請，不代簽。
4. 不改歷史：所有修正 additive；舊版、舊證據、舊封存只留不改。
5. 門檻不因樣本不足或成本下降；`UNKNOWN` 不記 PASS；執行者不自訂及格線。

---

## 2. GENIE 升級版四件＋LAFE（完整形）

### 2.1 PAVE（制度面）

1. **意圖卡**：`compile_intent_card` 必須綁 Owner 原話、in/out scope、可驗收標準、預算；缺原話／scope／acceptance 即 typed refusal。`C-03`
2. **決策見證**：`make_decision_record` 綁意圖卡 digest；支援顯式 `NO_DEAL`（不得偷選項）。決策記錄之 memory manifest 只作見證，不派生權限。
3. **Lease 單調不增**：budget／expiry／delegation_depth 任一放大即整張拒絕 `LEASE_AMPLIFICATION_REFUSED`；委派子 lease 深度嚴格遞減，耗盡拒絕 [C11-989b94c725c5|L0-000275:15742|baseline-v1.1|v1:sha256:739405603b835538a87647b9bafab5b027e8522b59e428a4de769189879a12f5]。`C-04`
4. **Grant 五路交集**：intent_scope、policy_ceiling、unit_contract、capability、budget 五路全 allow 才放行；任何 explicit deny 最高；未判定（UNKNOWN）不視為 allow [C11-9b877883840a|L0-000387:13941|baseline-v1.1|v1:sha256:739405603b835538a87647b9bafab5b027e8522b59e428a4de769189879a12f5]。`C-05`
5. **兩攔截點**：表格規則＋CEL 表達式兩點各自可 deny；任一 deny 即 deny；CEL 只允許安全子集，不 eval 任意碼 [C11-6f09fdbc3749|PACK40:127|baseline-v1.1|v1:sha256:739405603b835538a87647b9bafab5b027e8522b59e428a4de769189879a12f5]。`C-06`
6. **ERC 四態**：`ACCEPTED／REJECTED／PENDING／UNKNOWN` 不可互推；`TASK_DONE` 單獨永不接受；P0 未關為 PENDING；需 checker ACCEPT＋獨立 acceptor＋fake-completion scan PASS 才 ACCEPTED。`C-07`

### 2.2 IOEL（身體面）

1. 執行日誌 append-only：attempt 事件表以 SQLite trigger 禁止 UPDATE／DELETE；attempt 狀態限 `STARTED／EXITED／INTERRUPTED／NOT_APPLIED／UNKNOWN`。
2. 同 idempotency key 重播不重扣（cost_units 不重複），回傳既有 attempt [C11-eae8f8414719|L0-006220:890|baseline-v1.1|v1:sha256:739405603b835538a87647b9bafab5b027e8522b59e428a4de769189879a12f5]。`C-08`
3. `UNKNOWN` 必須先 `reconcile` 才可完成／重試；冷啟動 `recover(mission_id)` 回傳未結 attempts；禁止 blind retry [C11-dde050467218|L0-000350:448-461|baseline-v1.1|v1:sha256:739405603b835538a87647b9bafab5b027e8522b59e428a4de769189879a12f5]。`C-09`
4. Handoff 帶 canonical digest 可驗；IOEL 不持有 ERC／完成判定；handoff 不得帶權限授權欄 [C11-c1d68db55e7c|L0-004949:167|baseline-v1.1|v1:sha256:739405603b835538a87647b9bafab5b027e8522b59e428a4de769189879a12f5]。`C-10`

### 2.3 CAME（記憶面）

1. 寫入閘：未帶可用 accepted ERC 或欄位不全（provenance/source/source_as_of/ttl_days）→ `QUARANTINE`、`shared=false`；已接受且欄位齊 → `SHARED_ACCEPTED` [C11-b133245876ae|L0-000985:265|baseline-v1.1|v1:sha256:739405603b835538a87647b9bafab5b027e8522b59e428a4de769189879a12f5]。`C-11`
2. 查詢只召回 shared＋accepted＋未過期＋未 superseded；as-of 以 `source_as_of + ttl_days` 判定 [C11-a15aeefb240b|L0-000366:9267|baseline-v1.1|v1:sha256:739405603b835538a87647b9bafab5b027e8522b59e428a4de769189879a12f5]。
3. 記憶不得派生權限：`authorize_from_memory()` 永遠 typed refusal `MEMORY_CANNOT_AUTHORIZE` [C11-8b5a49fb631f|L0-000359:14734|baseline-v1.1|v1:sha256:739405603b835538a87647b9bafab5b027e8522b59e428a4de769189879a12f5]；manifest 可重算驗證。`C-12`

### 2.4 SPFR（臉面）

1. 唯讀投影：名牌只存 label／role／lease_digest／source_event_digest；`permissions=[]`、`token=None`、`authoritative=false` [C11-807cde4f6787|L0-000355:7282-7294|baseline-v1.1|v1:sha256:739405603b835538a87647b9bafab5b027e8522b59e428a4de769189879a12f5]。`C-13`
2. 刪除投影再重建：`projection_digest` 不變；Owner 接受／拒絕只從 truth ledger 的 OWNER 事件投影；SPFR 不改真相、不簽收。

### 2.5 LAFE（手面）

1. 席位名冊：`SEAT1_BUILDER`（resident builder）、`SEAT2_CHECKER`（按需、唯讀）、`SEAT3_TAKEOVER`（故障接手、唯讀）；checker 席位非唯讀即拒絕 [C11-42825cb273e4|L0-000309:344|baseline-v1.1|v1:sha256:739405603b835538a87647b9bafab5b027e8522b59e428a4de769189879a12f5]。`C-18`
2. 額度帳：daily 55／checker 20／trial 15／reserve 10；reserve 硬鎖不可借，trial 僅離峰，超額 typed `QUOTA_EXHAUSTED_429` [C11-50403b96a2f3|PACK40:129-137|baseline-v1.1|v1:sha256:739405603b835538a87647b9bafab5b027e8522b59e428a4de769189879a12f5]。`C-19`
3. 量測四數只准 `CAR／spawn_load_fee／checker_handling_minutes／wall_hits`；升格門 n≥20、攔真缺陷≥3、CAR≤1.15、處置中位≤15 分鐘，未達一律 `UNKNOWN`。`C-20`

---

## 3. MAKER 完整形

1. **A 意圖面**：`IntentCompiler` 直接落 PAVE 意圖卡；Owner 原話不得改寫成工程選項；每次 owner touch 計數，正式上限 1 次/件。`C-14`
2. **准入來源**：`AdmissionSourceRegistry` 只允許 `ADMITTED` 來源；未註冊／未准入拒絕；來源帶 locator＋digest。
3. **SBB 候選信封**：逐 block 綁來源 digest、locator、text sha256、concept_ids；空 block 拒絕。`C-15`
4. **COMPOSE 候選**：由意圖卡＋SBB 組出 `CANDIDATE_ONLY`，不宣稱接受；`touches=1`；相同輸入得相同 `candidate_identity`；必含 in/out scope、acceptance、claim ceiling。`C-15`
5. **A→B handoff**：信封綁 `candidate_identity`＋`content_sha256`，`acceptance_authority=false`、`status=HANDED_OFF`；AES 正式送審閘檢查必要欄位、狀態、handoff 綁定、scope 與 claim ceiling；不符回 `RETURNED` 並列理由 [C11-4b1e4d3d9685|PACK40:106|baseline-v1.1|v1:sha256:739405603b835538a87647b9bafab5b027e8522b59e428a4de769189879a12f5]。`C-16`
6. **正式退回率**：`formal_return_summary` 以真送審 N 計 returned／rate／one-pass Wilson95；N≥20 且 one-pass 下界≥0.80 才 PASS，否則 `UNKNOWN`；標 `SAME_MODEL_BOUNDED`，不宣稱 OS 級 ARTIFICIAL。`C-17`
7. **五件家族擴張接口**：MAKER 產出的 candidate 可被 PAVE 建卡、IOEL 記 attempt、CAME 召回、SPFR 投影、LAFE 派 checker；MAKER 不替代任何一件。

---

## 4. 五件家族擴張（完整形）

1. 五件家族＝PAVE、IOEL、CAME、SPFR、LAFE；各有獨立責任面，不得合併成單一 daemon 或第二 runtime；不新增第四 runtime、第二 scheduler、第二 intent ledger。
2. 家族間只透過帶 digest 的契約交接：PAVE grant／lease digest → IOEL attempt；IOEL handoff → LAFE checker；checker verdict → PAVE ERC；ERC → CAME write gate；truth events → SPFR projection。
3. 任何跨件呼叫不得繞過 OWNER 意圖與 claim ceiling；每件皆保留 typed refusal 與 receipt digest。
4. 五件家族與 kernel 的 20 格契約矩陣以 baseline-v1.1 `contract-matrix-v1.1.tsv` 為規範對位；本票實作以之為驗收依據（DIRECT 9／PARTIAL 8／N/A 3）。

---

## 5. L1／L2／L3 本體與薄形遷移

1. **L1 單一入口**：append-only 事件；投影非真相（`authoritative=false`）；投影 digest 可重算；刪投影不改真相。`C-21`
2. **L2 派工**：只拆票級／席位級，不指揮 AES 內部 lane（`L2_CANNOT_DISPATCH_AES_INTERNALS`）；L2 不判完成（`can_judge_completion=false`）。`C-22`
3. **L3 檢查席**：四態正規化 `PASS／FAIL／UNKNOWN／NOT_RUN`；不得把 UNVERIFIED 改 PASS；C2 事實主張需 first-show＋countersign＋manifest digest 全覆蓋才 PASS；T6/Seat3 接手後 C2 重驗需 takeover 與 trigger 留痕，否則 UNKNOWN。`C-23`
4. **薄形遷移條款**：Gen1 薄形五類（INTENT_CARD／SBB／HANDOFF／CONTRACT／MEASUREMENT_ROW）→ 完整形 schema，原 payload 完整保留（lossless），未知 kind 拒收；Gen1 證據只讀、不改寫。`C-24`
5. L1/L2/L3 骨架已結案（Owner 2026-12-29 接受）作輸入；本條只補完整形規則，不重開骨架。

---

## 6. Fabric／入籍／E12／Track3 接口契約

1. **軌二入籍（E12）**：軌二供件只經 finalized envelope 進入；`intake_ready!=true`、任何 `__PENDING`/`{{...}}` 殘留、`sha256(SUPPLY-MANIFEST.json) != envelope.manifest_sha256`、adapter digest 不符、counts 不符 → 拒收。`C-25`
2. **供件逐件驗證**：每件比對 `item_sha256`、`gate_result_sha256`、`gate_final_verdict=FINAL_PASS`、`quote_sha256`、concept_alignment 的 `baseline_version=baseline-v1.1` 與 pack digest、concept_ids 均在 306 收養內、claim ceiling；任一不符 → 記 finding 回修復佇列（不改軌二原件）。`C-26`
3. **軌三引用契約**：引用格式 `[C11-…|locator|baseline-v1.1|digest]`；`baseline_version=baseline-v1.1`；`version_digest` 接受 v1 釘版 `v1:sha256:7394…` 或 v1.1 pack digest `sha256:80472a…`；locator 必須符概念 primary locator；不得引用 OUT_OF_BASELINE concept、封存別名、敗者詞、源礦路徑、討論稿；源礦查證只走 `PROVENANCE_CHANNEL＋TRACE-ID` [C11-5d2720ce52e3|L0-004979:350|baseline-v1.1|v1:sha256:739405603b835538a87647b9bafab5b027e8522b59e428a4de769189879a12f5]。`C-27` `C-28`
4. **漂移五數**：sealed_alias_references、direct_source_mine_citations、out_of_baseline_concept_references、old_wording_or_loser_hits、invalid_version_digest_citations；每個數字必帶分子／分母／母體；外部消費者事件=0 時必須標「沒人用（NOBODY_USING_BASELINE_YET）」，不得把 0 冒充「沒漂移」。`C-29`
5. **基線改版 delta 重驗明文條款**（觸發任一即重驗，見 `TRACK3…/interfaces/TRACK1.md`）：
   - (a) 大版本：接口／門檻表／帳本語意／claim ceiling 變動；
   - (b) 小版本：與受影響概念相關之新增、刪除、翻轉、consumer 對位變動（附刪除清單必重驗）；
   - (c) 回歸：21 條衝突題任一失敗或新增衝突；
   - (d) 漂移五數任一非零且連續兩週，或引用閘注入失敗；
   - (e) 殘餘到期／補償失效／REOPENED 觸及該契約 scope。
   觸發後輸出 `delta_revalidation_required=true/false＋reason＋affected_scope＋subject_digest`；受影響 AMBP 條款／驗收案例／供件 GATE／接口須全部重驗，未重驗不得沿用舊 PASS。`C-30`
6. **本票不編 E12 解碼 AMBP**：軌二解碼本體／基線重建／P1 修復不在本票；只消費軌二供件與介面。

---

## 7. 驗收條款與案例（36 條原條款；另加 §14 之 6 條 GBRAIN/CAME 增補條款，共 42 條）

> 每條：條款（本 AMBP 章節）→ 驗收案例（`ACC-01..ACC-36`）→ 自動化測試（`tests/test_full_acceptance.py::test_acc_XX_*`）→ 實跑收據（`evidence/acceptance/ACC-XX.json`）。所有案例以真實入口執行、記 exit code 與 raw stdout sha256；負例（typed refusal／tamper／bad citation）必紅。

| Clause | 條款摘要 | 驗收案例 | 測試 | 章節 |
|---|---|---|---|---|
| C-01 | 宣稱上限 TEST_ENV_ONLY、不得超標 | ACC-01 | test_acc_01_claim_ceiling_and_no_overclaim | §1 |
| C-02 | 寫入邊界只在票內；輸入唯讀 | ACC-02 | test_acc_02_write_boundary_paths_inside_ticket | §1 |
| C-03 | PAVE 意圖卡必要欄位與 refusal | ACC-03 | test_acc_03_pave_intent_card_requires_verbatim_scope_acceptance | §2.1 |
| C-04 | Lease 單調不增、委派遞減 | ACC-04 | test_acc_04_pave_lease_monotonic_and_delegation_decay | §2.1 |
| C-05 | Grant 五路交集 explicit deny 最高 | ACC-05 | test_acc_05_pave_grant_intersection_explicit_deny_wins | §2.1 |
| C-06 | 表格＋CEL 兩攔截點任一 deny 即 deny | ACC-06 | test_acc_06_pave_two_point_intercept_any_deny_denies | §2.1 |
| C-07 | ERC 四態；TASK_DONE 單獨不接受 | ACC-07 | test_acc_07_pave_erc_task_done_alone_never_accepted | §2.1 |
| C-08 | IOEL append-only＋idempotent 不重扣 | ACC-08 | test_acc_08_ioel_append_only_and_idempotent | §2.2 |
| C-09 | IOEL UNKNOWN 需 reconcile；recover | ACC-09 | test_acc_09_ioel_unknown_requires_reconcile_and_recover | §2.2 |
| C-10 | IOEL handoff 可驗且無 ERC 權威 | ACC-10 | test_acc_10_ioel_handoff_verify_and_no_erc_authority | §2.2 |
| C-11 | CAME 寫入閘 quarantine 與 TTL/as-of | ACC-11 | test_acc_11_came_write_gate_quarantine_and_ttl | §2.3 |
| C-12 | CAME 不得派生權限；manifest 可驗 | ACC-12 | test_acc_12_came_no_authority_and_manifest_verify | §2.3 |
| C-13 | SPFR 名牌零權限；刪除重建不變 | ACC-13 | test_acc_13_spfr_zero_permission_and_rebuild_invariant | §2.4 |
| C-14 | MAKER 准入來源與意圖 | ACC-14 | test_acc_14_maker_admission_and_intent | §3 |
| C-15 | SBB＋COMPOSE 只產 CANDIDATE_ONLY、deterministic | ACC-15 | test_acc_15_maker_compose_candidate_only_and_deterministic | §3 |
| C-16 | A→B handoff＋AES 送審閘 accept/return | ACC-16 | test_acc_16_maker_handoff_and_aes_gate_accept_return | §3 |
| C-17 | 正式退回率與 Wilson；未達 UNKNOWN | ACC-17 | test_acc_17_maker_formal_return_summary_wilson | §3 |
| C-18 | LAFE 席位角色；checker 必唯讀 | ACC-18 | test_acc_18_lafe_seat_roles_read_only_enforced | §2.5 |
| C-19 | LAFE quota：reserve 硬鎖、trial 離峰、429 | ACC-19 | test_acc_19_lafe_quota_reserve_locked_trial_offpeak | §2.5 |
| C-20 | LAFE 量測四數與升格門 UNKNOWN | ACC-20 | test_acc_20_lafe_measure_four_and_promotion_gate | §2.5 |
| C-21 | L1 投影確定性、非權威 | ACC-21 | test_acc_21_l1_projection_deterministic_and_not_truth | §5 |
| C-22 | L2 不派 AES 內部、不判完成 | ACC-22 | test_acc_22_l2_cannot_dispatch_aes_internals_or_judge | §5 |
| C-23 | L3 四態、C2 覆蓋、T6 接手複驗 | ACC-23 | test_acc_23_l3_four_way_c2_and_takeover_recheck | §5 |
| C-24 | 薄形→完整形遷移 lossless；未知拒收 | ACC-24 | test_acc_24_thin_to_full_migration_lossless | §5 |
| C-25 | 軌二 envelope finalized、sha、adapter、counts | ACC-25 | test_acc_25_track2_envelope_finalized_real_data | §6 |
| C-26 | 軌二供件逐件 hash/gate/quote 不變量 | ACC-26 | test_acc_26_track2_supply_items_hash_gate_invariants | §6 |
| C-27 | 軌三 index 306／21／pack digest／loser terms | ACC-27 | test_acc_27_track3_index_306_21_and_pack_digest | §6 |
| C-28 | 引用閘接受真引用、拒源礦／敗者／超界／錯 digest／別名 | ACC-28 | test_acc_28_citation_gate_accepts_real_and_rejects_bad | §6 |
| C-29 | 漂移五數帶分母；外部 0 事件標「沒人用」 | ACC-29 | test_acc_29_drift_five_numbers_with_denominators_and_nobody_flag | §6 |
| C-30 | 基線 digest 變動觸發 delta 重驗 | ACC-30 | test_acc_30_delta_revalidation_trigger | §6 |
| C-31 | 版本分級、飛輪事件、additive 候選、二席過門 | ACC-31 | test_acc_31_governance_classify_flywheel_candidate_second_seat | §9 |
| C-32 | S3 三軌格對帳；軌三格 PASS≠S3 PASS | ACC-32 | test_acc_32_s3_cells_track3_pass_not_s3_pass | §8 |
| C-33 | ACC-2 enforce canary/告警/回滾演練，實際仍 OFF | ACC-33 | test_acc_33_acc2_enforce_readiness_drill_and_rollback | §8 |
| C-34 | soak 首窗 elapsed=0 不得假完成 | ACC-34 | test_acc_34_soak_station_first_window_not_complete | §8 |
| C-35 | executed receipt 必綁 command/exit/raw hash/subject | ACC-35 | test_acc_35_executed_receipt_requires_real_command_and_exit | §7 |
| C-36 | 無 receipt 的完成宣稱被掃出 | ACC-36 | test_acc_36_fake_completion_scanner | §7 |

---

## 8. 量測升格門與 S3 判定

1. **真供件 shadow（S3 enforce 判準）**：以軌二 supply-v3 finalized envelope 的 115 件真件＋真工單為認證母體（只計真件）；誤擋 ≤5%、樣本 ≥40、繞過穿透 0、假完成 0。bad-control 注入另列對照，不混入認證分母。
2. **checker 全新隱藏卷盲測**：新卷先封存（答案卷 sha256 先入帳）、checker 只見題目直跑、揭曉後計分；known-bad 全抓、clean 誤放 ≤5%；卷與答案重封入帳。
3. **MAKER 正式 AES 送審真退回率**：以 n≥20 真送審計 returned／rate／Wilson95；未達 Wilson lower≥0.80 記 UNKNOWN，不冒充。
4. **UNKNOWN 與殘餘**：Gen1 55 列 `45/0/10`：10 列 UNKNOWN 逐列處置；30 筆殘餘逐筆處置；不得改 PASS 或假關閉。
5. **L1~L3 T6 接手 C2 複驗**：重讀 T6 decision 的 C2 `UNVERIFIED`，以本票可讀範圍重做 C2 事實查核（Seat2 MANIFEST.sha256 是否含 first-show 與 countersign 兩路徑），更新 C2 判定；R-FLEET-01..06 補送觸發依 P1 clean 現況重算（P1 converged 後 delta 重驗入 recheck，不代執行 T08）。
6. **S3 三軌對帳定版判定**：輸入軌二供件 receipt／envelope＋軌三格對帳包＋本票量測結果。判定輸出必須是 `PASS／FAIL／HOLD` 之一＋理由＋缺口＋授權狀態；**軌三格 PASS ≠ S3 過門**；S3 實際組裝需 Owner 授權（CG-19），本票不執行組裝。
7. **ACC-2 enforce 備妥演練**：本地沙箱 canary 注入、告警、sandbox enforce、rollback；產出 receipt 並明示 `real_acc2_enabled=false`；另產啟用呈請包（不啟用）。
8. **soak 量測站**：建立站台設定＋首窗收據；未經時長如實 `elapsed=0`、`soak_complete=false`、status 標「等待時鐘」。

---

## 9. 版本治理、provenance 升格、飛輪回流

1. 變更分級：Major＝接口／門檻／帳本語意／claim ceiling；Minor＝概念新增／刪除／翻轉／consumer／conflict；Patch＝錯字／定位／無語意變更；未知一律升級 Major [C11-6d917bd9162c|L0-000276:217|baseline-v1.1|v1:sha256:739405603b835538a87647b9bafab5b027e8522b59e428a4de769189879a12f5]。`C-31`
2. 飛輪回流事件必要欄位：`source_event_id、subject_digest、proposed_change、consumer、rollback_ref`；缺者拒絕。
3. Additive 小版本候選：`baseline-v1.1+track1-001` 落本票 `GOVERNANCE/CANDIDATE-v1.1+track1-001/`，不改現行基線；候選需獨立第二席 PASS 且 blocking=0、major=0 才入本票帳生效（`scope=TRACK1_OWN_LEDGER_ONLY_NOT_CURRENT_BASELINE`），現行 baseline-v1.1 bytes 不變。
4. provenance 升格：任何 PROVENANCE_ONLY（172,411 條）不得直接當規格；升格只可提案走小版本流程＋獨立審查＋刪除清單／舊 ID 映射，不在本票直改。
5. 飛輪首跑：以本次假陰性第二批／衝突第二輪發現為輸入，產出 1 件 additive 候選＋事件收據＋二席複核，証明日後可重複。

---

## 10. 追溯矩陣

完整機讀表見 `AMBP/TRACEABILITY-MATRIX.tsv`：每列 `clause_id → source_requirement_locator → ambp_section → implementation_symbol → test_nodeid → acceptance_case → evidence_path`。追溯覆蓋要求 42/42＝100%。

---

## 11. 殘餘與 UNKNOWN 政策

1. Gen1 55 列 UNKNOWN 10 列與殘餘 30 筆全部逐筆列於 `MEASUREMENT/unknown-residual/UNKNOWN-DISPOSITION.tsv`／`RESIDUAL-DISPOSITION.tsv`；不假關閉、不改判。
2. 本票新增殘餘（外部依賴、未授權異碟、soak 未經時、S3 授權未到、P2 並行、second-seat 同模型 bounded 等）記入 `RESIDUAL-LEDGER.json`，每筆含影響上限、事件＋日期、負責工單、補償、提出者、獨立接受者、重開條件。
3. `HOLD/UNVERIFIED` 不冒充 PASS；唯一合法停等為 ACC-2 啟用／SUNF 組裝／對外發布／真金錢／UAC／異碟授權目標。

---

## 12. 停點與不做

- 做完：範圍對帳、AMBP 完整形、施工完整形、36 驗收實跑、軌三啟用驗證（8 子項）、量測升格門（8 子項）、S3 判定、第二席審查 blocking→0、封存讀回還原、HANDOFF／接受卡／共用收據 append。
- 不做：不啟用 ACC-2 enforce、不組裝 SUNF 本體、不做 E12 解碼本體／基線重建／P1 修復、不改任何唯讀目錄 bytes、不代簽 owner_acceptance、不對外發布、不花真錢、不碰憑證值。
- 停點：全部落盤後停等 Owner 接受一次；下一階段待 Owner 授權。

---

## 13. 變更紀錄

| 版本 | 日期 | 變更 | 依據 |
|---|---|---|---|
| AMBP-FULL v1.0 | 2026-12-29 | 由 AMBP-1 擴至完整形：GENIE 升級四件＋LAFE、MAKER 完整形、五件家族、L1/L2/L3＋薄形遷移、fabric/E12/Track3 接口與 delta 重驗、36 驗收條款、量測升規門、S3 判定、治理／飛輪 | 本票 T01 |
| AMBP-FULL v1.1 | 2026-12-29 | Owner additive：加 §14 GBRAIN/CAME 完整承接（C-37..C-42；九條語意規則、claim schema、多時態權威、未驗收不寫入、內部語意模型對帳、Gen1 薄核邊界）；additive，原條款不減 | Owner 2026-12-29 增補指令；CAME 正式規格 v0.1（2026-12-27）；SWNDF 資料腦（2026-12-27） |

---

## 14. GBRAIN 資料腦 / CAME 完整承接（Owner additive 2026-12-29；C-37..C-42）

> 規範來源：Owner 增補指令（2026-12-29）＋Owner 2026-12-27 定版命名銜接（`research/.../CAME_正式規格_v0.1_2026-12-27.md`）＋SWNDF 九條語意規則（`.../CKRS_SWNDF-DB資料腦_應用於三層單一入口主房記憶_2026-12-27.md`）。研究文件只作需求來源，不冒充 baseline-v1.1。

1. **命名鏈**：SWNDF 語意世界資料場（概念母體）→ GBRAIN 資料腦（GENIE 產品面）→ CAME — Context Atlas Memory Engine（可落地技術實現）；三名一體、法位分明；概念不施工、產品不定義真相、引擎不冒充概念。
2. **九條語意規則全部以 CAME 引擎實作**：R1 Context＝derived projection／Memory＝durable state；R2 Checkpoint→Dehydrate→Rehydrate→Revalidate；R3 current-state／supersession 與同 epoch 雙 ACTIVE 明示衝突；R4 AOI＋token_budget 局部召回；R5 WIKI 編譯層與 RAG 檢索層分工；R6 檢索階梯 R0–R9＋量測閘（向量/圖未過閘不啟用）；R7 candidate writeback＋owner admission＋雙寫禁令；R8 steward 維護面分離、提議者不得自驗；R9 SourceRoot 最小握手（原文留原地）。
3. **主張 schema**：`claim_id, claim, source, legal_position, valid_from, valid_until, confidence, status, scope, generation, recorded_at, support_set, intent_binding_id`（＋可選 `supersedes_ref, concept_id`）；缺欄位／法位不明／信心越界／支撐集空 → `CLAIM_SCHEMA_INVALID`。
4. **多時態權威**：有效時間＋記錄時間雙軸；`as_of(valid_time, known_at)`；取代鏈保留舊 claim 為 SUPERSEDED 不刪；同 epoch 重疊 ACTIVE 衝突 → `SAME_EPOCH_DOUBLE_ACTIVE_CONFLICT`，不 silent LWW、不偷選。
5. **未驗收不寫入**：無 accepted ERC → `UNVERIFIED_WRITE_REFUSED` 且 store 不新增；candidate 只暫存且 `as_of` 不可見；外部記憶輪子寫真相 → `EXTERNAL_WHEEL_CANNOT_WRITE_TRUTH`。
6. **內部語意模型對帳協議**：`reconcile_internal_model()` 產 matched／definition_mismatch／missing_concept_binding／unreferenced_concepts／conflicts 報告；`CONSISTENT/DIVERGENT/UNKNOWN`；`auto_merged=false`、`authority_self_resolved=false`、分歧時 `requires_independent_adjudication=true`。
7. **Gen1 薄核邊界**：Gen1 CAME 薄核不得冒充完整承接；`inheritance_from_gen1_thin()` 一律回 `full_inheritance=false`＋missing_fields＋`gen1_thin_core_is_not_full_inheritance=true`；完整形只認本票 `IMPLEMENTATION/geniefull/gbrain.py`。
8. **delta 重驗**：受影響條款 C-11、C-12、C-24、C-37..C-42；重跑全量 42 驗收案例＋`evidence/gbrain/DELTA-REVALIDATION.json`。

| Clause | 條款摘要 | 驗收案例 | 測試 | 章節 |
|---|---|---|---|---|
| C-37 | GBRAIN/CAME 命名鏈＋九條語意規則完整承接（非薄核修補） | ACC-37 | test_acc_37_gbrain_naming_chain_and_nine_rules_not_thin_patch | §14 |
| C-38 | 主張 schema：來源/法位/有效時間/信心/狀態/支撐集 | ACC-38 | test_acc_38_gbrain_claim_schema_fields | §14 |
| C-39 | 多時態權威：雙時間、取代鏈、同 epoch 衝突 | ACC-39 | test_acc_39_gbrain_multi_temporal_authority | §14 |
| C-40 | 未驗收不寫入；外部輪子雙寫禁令 | ACC-40 | test_acc_40_gbrain_unverified_not_written_and_external_wheel_ban | §14 |
| C-41 | 內部語意模型對帳協議 | ACC-41 | test_acc_41_gbrain_internal_semantic_model_reconciliation | §14 |
| C-42 | Gen1 CAME 薄核不得冒充完整承接 | ACC-42 | test_acc_42_gen1_thin_came_is_not_full_gbrain_inheritance | §14 |
