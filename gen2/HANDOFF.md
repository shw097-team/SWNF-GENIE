# HANDOFF — GEN2 Board Kernel（AMBP v1.0 L2 切片）

> 日期：2026-12-29｜宣稱上限：`TEST_ENV_ONLY`｜`host_authenticity_verified=false`｜Owner acceptance：待 Owner 接受/拒絕（本票不代簽）

## 1. 交付摘要

- 依 AMBP v1.0 完成 WP-01..09＋S0 shadow runner；新程式全部在 `gen2/`，未改 gen1/AES/research 原件。
- 開工查核（寫入面前，PASS）：九維基線查核 9/9 對位（無整維缺失、錨點皆存在、無現況與藍圖矛盾 → 不開結構化退回單）；bundle/content digest、SHADOW-BOARD/1 與 OBSERVABILITY/1 SHA、兩矩陣 SHA 全符；gen2 原不存在→新建。
- 驗收：91 pytest 全過（exit 0）；AC-01..25 全量 25/25 PASS；F01..F37 全量 37/37 攔截 0 漏；負控（故意關 F01 guard、故意缺 AC-13）皆被 acceptance_runner 抓到 FAIL（exit 1、caught_as_fail=true）。
- S0 shadow：`dispatch_effect=0`、worker/effect calls=0、gate_auto_approval=false；stop/revoke 演練 PASS；projection 刪除重建同 digest；備份還原演練 PASS；手改投影無效。
- S1/S2：程式可實作可測，但全域 flag 全 false；S0→S1/S1→S2 需 fresh Owner `ActivationDecision`；本票不啟用。
- 本票下一真門：Owner 接受／拒絕本交付（見 `EXIT-REPORT.md`）；S1 啟用另行決定。

## 2. 關鍵檔案

- `README.md`、`EXIT-REPORT.md`、`OWNERSHIP-AND-TRUTH.md`、`INTERFACE-MANIFEST.json`、`MERGE-BACK-TRIGGERS.md`
- `MANIFEST.json`／`MANIFEST.sha256`（全檔 SHA-256 清單）
- `docs/board/ARCHITECTURE.md`
- `board/**`、`cli/**`、`policies/**`、`tests/**`（含 `fault_injection/` 與 `acceptance_runner.py`）
- `evidence/board/**`（prework/baseline/pytest/fault_injection/acceptance/negative_control/shadow/restore/checker/manifest）

## 3. 對 Owner 的介面承諾（凍結邊界）

依 `INTERFACE-MANIFEST.json`：BoardCompiler 輸入與九維基線契約、CardContract v1、BoardEvent v1、GateDecision v1、AES reconcile format（`AES-RECONCILE/1`）、gen1 read-only adapter 邊界、MAKER 呼叫入口。邊界凍結、內部實作可演進；破壞性變更需新 manifest 版本＋遷移紀錄。卡54 MAKER 擴編可消費或正式取代＋遷移，不得平行重造。

## 4. 殘餘與限制（不得默默升 PASS）

完整見 `RESIDUALS.tsv`（R-G2-01..12）。重點：
- 獨立 checker 為 fresh-process 同模型 `SAME_MODEL_BOUNDED`，非異源保證。
- 真門真實 OS 級受信入口/主體未建（只 fail-closed 預設＋TEST_ONLY synthetic 測試 principal）→ 真門目前只能拒收，不能由人正式批准。
- 只到 S0；S1/S2 未啟用；AES 正式 runtime 未對接（in-process equivalent 測試 port）；gen1 Owner acceptance 仍 PENDING；無 Web UI；核心六類外無領域政策包。

## 5. 停點

成品落盤後即停，呈 Owner 接受／拒絕；不啟用 S1/S2、不做真派工、不改 gen1/AES/research。下一階段待 Owner 授權。
