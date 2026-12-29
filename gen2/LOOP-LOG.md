# LOOP LOG（JIT × HARNESS × LOOP × 動態 DAG）

> 無輪次上限、無配額；每輪未收斂即自我 RCA 再續跑。以下為實際 LOOP/RCA 紀錄。

| 輪 | 動作 | 結果 | RCA（若未收斂）／處置 |
|---|---|---|---|
| R0 | 開工查核（寫入面前）：讀藍圖／研究／原件錨點、算 digest/policy/matrix SHA、九維對照表、gen2 盤點 | PASS（bundle/content digest、兩政策 SHA、兩矩陣 SHA 全符；九維皆對位） | 無（若 FAIL 即停；未觸發） |
| R1 | 建立 Goal/Plan/TASKS/TASK-LIST；建 WP-01 契約/schema/adapters；平行派 WP-07 子代理 | WP-01 11 tests 綠；WP-07 子代理回報 33 tests 綠 | 修正測試 assertion（`.startswith` 回傳 bool 誤比較）；RCA：assert 寫法錯，非產品缺陷，修測試重跑 |
| R2 | WP-02/03/05 實作＋回歸 | trigger/compiler/graph/gates 綠 | 修正：① gate 卡 hard-dep 使 work 在 gate 接受後仍因要求 state=ACCEPTED 而卡住 → 修 compute_ready_set 將 TRUE_GATE 的 OWNER_ACCEPTED 視為滿足；② EVIDENCE_INVALIDATED 未封已 accepted 下游 → 修 reducer 封所有遞移下游；③ projection tamper stale_or_tampered 判定誤 → 修 verify_projection 以 self-consistent AND same 為準；④ add_dep 測試未真正造環 → 改測例。全部回歸綠 |
| R3 | WP-04/06 實作＋回歸 | claim/dispatch/reconcile 綠 | 修正：① 併發 claim 老二誤回 idempotent replay 而非 CLAIM_LOST → 移除 `_claim_keys` 早退，一律由 AES grant 單一勝負；② heartbeat 展期基準錯（max(expiry,now)+ttl）導致過期測試不觸發 → 改 now+ttl；③ epoch 因 lane 每 attempt 不同未遞增 → 改 card 級 epoch 單調；④ PAVE ERC checker_verdict 需 `PASS` 非 `ACCEPT` → 修 basis；⑤ receipt 在加 erc 前算 digest 導致 RECEIPT_INVALID → 加 erc 後重算；⑥ 高風險缺 binding 在 oracle 前誤擋 → 改由 reconciler 成功後綁定。全部回歸綠 |
| R4 | WP-08 shadow/activation 實作＋回歸 | shadow/activation 綠 | 修正：① activation 樣本不足回 FAIL 而非 UNKNOWN（違反門檻語意）→ 改 `_ge_cond`/injection/false_block 樣本不足=UNKNOWN、洩漏=FAIL；② S1→S2 缺 sample 判定亦改 UNKNOWN；③ 負控 disable-guard 執行本身仍回 PASS → 修 runner 讓負控注入必須呈現 FAIL（exit 1）且 caught_as_fail=true |
| R5 | WP-09 E2E／acceptance_runner／fault injection 全跑 | E2E 6 tests 綠；fault 37/37 0 漏；負控兩式 caught=true；AC 25/25 PASS | 修正：① trace 對空 receipt 未判缺失 → 修 trace_accepted_card 要求 receipt_digest/subject_digest；② observability 測試誤把政策欄位 `linear_percentage_allowed` 子字串當 percent → 改結構化鍵檢查；③ runner 子行程 env 覆蓋過度找不到 pytest → 改以 os.environ.copy() 再覆寫；④ disable-guard 負控回傳 PASS → 改負控模式 any_fail=True。全部回歸綠 |
| R6 | 產出 evidence/docs/interface manifest/ownership reconciliation/MANIFEST；獨立 checker（SAME_MODEL_BOUNDED）複核 | checker 首輪 blocking=2：MANIFEST/OWNERSHIP-RECONCILIATION 對 EXIT-REPORT.md、TASKS.tsv 仍為舊雜湊（文件在 builder 後又改） | RCA：交付順序錯（應最後重跑 builder）；修補：文件定稿後重跑 `tools/build_deliverables.py`，再請 checker 重核 C-15/C-16；回歸後 blocking=0 |

## 結論

- 未出現「同號 blocking 連 3 輪未降或根因再犯」情形；所有 RCA 皆為一次性根因修正並回歸。
- 每輪重點：不改宣稱上限、不以 PASS 代 UNKNOWN、真門保持 fail-closed、S1/S2 永未啟用。
