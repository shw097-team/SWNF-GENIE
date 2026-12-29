# 卡38 實作段薄 PROMPT（待 Owner 接受藍圖後，貼入新 SESSION）

> 使用前：Owner 必須已接受 `02_總管看板能力_AMBP_v1.0.md` 與 `bundle/`，並明確授權實作。本檔不是本票授權。

```text
【任務】依已接受的卡38 AMBP v1.0，實作「總管看板能力」Board Kernel 薄模組與測試；完成後即停，不啟用正式自動推進、不對外發布、不花真錢。

【先讀（實際路徑）】
1. C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\SWNF_Workspace\SWNF GENIE_Workspace\research\2026-12-29_總管看板能力\02_總管看板能力_AMBP_v1.0.md
2. 同目錄 TRACEABILITY-MATRIX.tsv、ACCEPTANCE-MATRIX.tsv、04_殘餘與真門清單.md、bundle\bundle.json
3. 唯讀參考：SWNF GENIE_Workspace\gen1（PAVE/IOEL/SPFR/CAME/LAFE 介面與 MODULE-CONTRACT.md）、AES_Workspace\AES\src\aes（orchestrator/policy_runtime/effects/ledger 原語）
4. 路徑衝突已知：不要建立或依賴 C:\Projects\Agent_Workspace\SWNF GENIE_Workspace；一律用上面的 E12 巢狀實際路徑。

【必須重用的既有事實/邊界】
- 五面＋AES 唯一控制面；不建第六 runtime/scheduler/Task DB/ledger/telemetry 平台。
- 不修改 gen1、AES_Workspace 或任何來源原件；新程式只寫 SWNF GENIE_Workspace\gen2，且各子代理只准寫 bundle\dag.tsv 對應 WP 的精確 write_scope（WP-07 專寫 gen2\pyproject.toml 與 gen2\cli；WP-05 寫 gen2\policies；其餘只讀）。
- IOEL 只記 execution；TASK_DONE/EXIT 0 不是 accepted。只有非 executor reconciler + PAVE evaluate_erc + AES event 才能 accepted。
- TRUE_GATE 卡不可被 worker claim/完成；只能自動 prepare；只有 trusted OWNER_PRINCIPAL fresh accept/reject 可關，decision 綁 payload digest。
- 看板狀態由 AES append-only events 投影；projection 可重建；SPFR 只讀，禁 manual-done、禁線性百分比。
- 不直接導入任何外部 board/workflow 產品；也不接 Hermes Kanban（其 SQLite board/dispatcher 是第二控制面）；只借形自建。
- 全部測試用本地 sandbox、無網路 secrets、無真實付款/對外發送；宣稱 TEST_ENV_ONLY。

【工作方式】
- 建 Goal/PLAN/TASKS/dynamic DAG/HARNESS/LOOP；每 5 輪未結案自 RCA；Main 唯一 canonical writer。
- 依 bundle\dag.tsv 的 depends_on 分波，只平行互不依賴且 write_scope 互斥的 WP；不得提前越波或互改；fresh checker 獨立審查（同模型標 SAME_MODEL_BOUNDED）。
- 先把 TRACEABILITY-MATRIX.tsv 轉成 acceptance_runner 可讀 case 清單；AC-01..25 全量驗收，缺一 FAIL。
- 必須實作並跑 §11 37+ 故障注入/假完成負測；任一漏放即硬停 RCA，不得以 36/37 放行。
- 預設只完成 S0 shadow-only runner（只記錄/對帳、零 dispatch/effect）；S1/S2 activation code 可實作並測試，但不得在本票啟用。
- 測試需覆蓋：trigger truth table、研究包/卡契約、event replay/delete-rebuild、claim race、lease/fencing/reclaim、UNKNOWN reconcile-first、gate payload binding/agent bypass、evidence version invalidation、no-manual-done/no-%、shadow zero-dispatch、backup/restore/revoke。

【交付與停點】
- 產出程式、policies、tests、evidence raw receipts、MANIFEST、README/HANDOFF/EXIT-REPORT，內含實際 test exit code 與 SHA-256。
- 最終需 0 個 blocking finding；所有未跑/未知/殘餘照實列，不升格 PASS。
- 完成後停止於「待 Owner 接受實作成品／另行決定是否啟用 S1 canary」；不得自行啟用真門、自動派工、外網/花錢/發布。
```
