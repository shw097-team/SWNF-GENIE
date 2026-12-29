# PLAN — AMBP v1.0 總管看板能力 L2 切片（gen2）

## 控制面

- Main 為唯一整合 writer；子代理只寫 disjoint scope 或唯讀審查。
- 動態 DAG 依 `bundle/dag.tsv`：WP-01 → {WP-02, WP-03, WP-05} → WP-04 → WP-06 → WP-08；WP-07 ∥ WP-03；WP-09 收尾。
- 每 WP 以 pytest 節點＋AC 對應＋raw evidence／exit code 驗收；未綠即 RCA→修補→回歸。
- LOOP：每 5 輪未結案強制自我 RCA，寫入 LOOP-LOG.md。

## 階段

### P0 開工查核（寫入面前，已 PASS）
1. 九維基線查核（MAKER 收件端）→ `evidence/board/baseline/NINE-DIM-BASELINE-CHECK.{tsv,md,json}`。
2. 指紋釘死：bundle/content digest、SHADOW-BOARD/1、OBSERVABILITY/1、兩矩陣 SHA → `evidence/board/prework/PREWORK-RECEIPT.json`。
3. gen2 盤點：不存在→新建；他票同題指令登記不執行。

### P1 契約與核心（WP-01）
- `board/contracts/**`：BoardTriggerFacts／ResearchBundle／CardContract v1／BoardManifest／BoardEvent envelope／GateDecision／EvidenceBinding／ReconciliationReceipt／ActivationDecision schema + 語意驗證 + gen1/AES read-only adapter 邊界 + 九維基線契約。
- `board/schema/*.json` + `tests/test_board_contracts.py`。

### P2 觸發／編譯／事件（WP-02、WP-03、WP-05、WP-07）
- trigger.py（BT/1 十條純函式＋receipt＋NO_BOARD 抽核）；compiler.py（研究先行、R0–R7、真門抽取、九維基線退回契約）。
- events.py／graph.py／projection.py（append-only、reducer、ready set、刪除重建同 digest）。
- gates.py（TRUE_GATE 不可 claim、payload-bound fresh decision、單次消費、GateAddendum、EvidenceBinding 失效）。
- view.py／cli／pyproject（唯讀投影、分組計數、無百分比、Owner 動作限）。

### P3 領取／派工／核銷（WP-04、WP-06）
- claim.py／dispatch.py（兩步 claim 單一勝負、BDU 映射、lease epoch/fencing、heartbeat/reclaim、egress gate、UNKNOWN reconcile-first、active cap）。
- reconcile.py（非施工者 fresh reconciler、independence/risk gating、PAVE ERC、同源去重、版本失效）；fault_injection F01–F37。

### P4 S0 shadow／activation（WP-08）
- shadow.py（只記錄、零 dispatch/effect、stop/revoke 演練、對帳分歧報告）。
- activation.py（SHADOW-BOARD/1 digest 釘死、Wilson CI、UNKNOWN 留 S0、fresh ActivationDecision、S1/S2 flag 預設 off）。

### P5 驗收與出口（WP-09）
- acceptance_runner（矩陣萃取 ID 全集＋raw evidence＋exit code＋負控）。
- E2E／backup-restore／trace／AC-20；獨立 checker（SAME_MODEL_BOUNDED）。
- 歸屬／真相聲明、介面 manifest、併回觸發清單、README/HANDOFF/EXIT-REPORT/MANIFEST。
