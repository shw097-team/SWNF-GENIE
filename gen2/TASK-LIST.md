# TASK LIST — AMBP v1.0 總管看板能力 L2 切片（gen2）

> 狀態以 `TASKS.tsv` 為準；每項完成須有 machine receipt。`UNKNOWN` 不冒充 PASS。

## P0 開工查核（寫入面前，全數完成）
- [x] G2-00 九維基線查核（MAKER 收件端）、指紋釘死（bundle/content digest、兩政策 SHA、兩矩陣 SHA）、gen2 盤點、他票指令登記不執行 → `evidence/board/prework/PREWORK-RECEIPT.json`、`evidence/board/baseline/NINE-DIM-BASELINE-CHECK.{tsv,md,json}`

## P1-WP 施工（依 bundle/dag.tsv）
- [x] WP-01 契約/schema/trigger receipt/九維基線契約/adapters/單測 → `board/contracts/**`, `board/schema/**`, `tests/test_board_contracts.py`（AC-06）
- [x] WP-02 trigger BT/1＋research-first BoardCompiler＋九維退回負測 → `board/trigger.py`, `board/compiler.py`, `tests/test_board_trigger_compiler.py`（AC-01..03）
- [x] WP-03 event store／graph reducer／projection replay → `board/events.py`, `board/graph.py`, `board/projection.py`, `tests/test_board_graph_projection.py`（AC-05）
- [x] WP-04 READY/claim/lease/fencing/dispatch/egress → `board/claim.py`, `board/dispatch.py`, `tests/test_board_claim_dispatch.py`（AC-09/10）
- [x] WP-05 TRUE_GATE/GateDecision/core6 policy/GateAddendum/EvidenceBinding → `board/gates.py`, `policies/**`, `tests/test_board_gates.py`（AC-11..14）
- [x] WP-06 independent reconciler＋37+ fault injection → `board/reconcile.py`, `tests/test_board_reconcile.py`, `tests/fault_injection/**`（AC-07/08/14/19）
- [x] WP-07 SPFR 唯讀 BoardView／CLI／pyproject → `board/view.py`, `cli/**`, `pyproject.toml`, `tests/test_board_view_cli.py`（AC-15）
- [x] WP-08 S0 shadow runner／activation evaluator → `board/shadow.py`, `board/activation.py`, `tests/test_board_shadow_activation.py`（AC-16..18）
- [x] WP-09 E2E／restore／revoke／trace／acceptance runner／docs／evidence／manifest → `tests/test_board_e2e.py`, `tests/acceptance_runner.py`, `docs/board/**`, `evidence/board/**`, `MANIFEST.json`（AC-20..25）

## 全量驗收與結案
- [x] AC-01..25 全量 25/25 PASS（`evidence/board/acceptance/ACCEPTANCE-SUMMARY.json`，exit 0）
- [x] F01..F37 全量 37/37 攔截、0 漏（`evidence/board/fault_injection/fault-injection.json`，exit 0）
- [x] 負控：故意漏放（disable F01 guard）與缺 AC（AC-13）皆被 acceptance_runner 抓到 FAIL（exit 1，`caught_as_fail=true`）
- [x] 91 pytest 全過（`evidence/board/pytest/pytest-full.raw.txt`，exit 0）
- [x] S0 shadow 零 dispatch/effect＋stop/revoke 演練（`evidence/board/shadow/*`）
- [x] projection 刪除重建同 digest、手改投影無效、備份還原演練（`evidence/board/restore/restore-drill.json`）
- [x] 歸屬登記／真相聲明、介面契約 manifest、併回觸發清單落 gen2 並入 EXIT-REPORT
- [x] 殘餘誠實列 `RESIDUALS.tsv`；宣稱上限 `TEST_ENV_ONLY`／`host_authenticity_verified=false`

## 停點
- 成品落盤後即停，呈 Owner 接受／拒絕；S1 啟用另行 fresh ActivationDecision；本票不啟用 S1/S2、不做真派工。
