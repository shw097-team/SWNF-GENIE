# GOAL — AMBP v1.0 總管看板能力 L2 切片（gen2）

- **Goal ID**：`G-GEN2-BOARD-AMBP-2026-12-29`
- **Ticket**：Owner 2026-12-29 接受 AMBP v1.0 並授權實作（本指令唯一權威）
- **權威藍圖**：`research/2026-12-29_總管看板能力/02_總管看板能力_AMBP_v1.0.md`（bundle_digest `bf005deefac202dd11465494bd6524487bac6c0a4ffea5a2a0435f3f28335067`；content_digest `c882ba9a5c2aa7f714434cbf5bf0b413ed260adba42e8b9f1f9538679af0b1f2`）
- **寫入面**：只寫 `SWNF GENIE_Workspace/gen2/**`；gen1／AES／research 原件唯讀。
- **宣稱上限**：`TEST_ENV_ONLY`；`host_authenticity_verified=false`；`formal_qualification=false`；`production_release=false`；`public_release=false`；`NO_AUTOMATION_ENABLED`（S1/S2 不啟用）。
- **模式**：JIT 編排＋HARNESS＋LOOP＋動態 DAG；原生多子代理平行協作；無輪次上限、無配額；每 N 輪未結案自我 RCA 後續跑。

## 執行目標

1. 開工查核（寫入面前）：九維基線查核、兩 digest／兩政策 SHA／兩矩陣雜湊釘死、gen2 盤點。
2. 依 `bundle/dag.tsv` 完成 WP-01..09 與 S0 shadow runner；所有新程式落 gen2。
3. AC-01..25 全量通過、缺一 FAIL；F01..F37 全量注入 0 漏；負控故意漏放一條必被 acceptance_runner 抓到 FAIL。
4. 真門 fail-closed（無受信入口 GateDecision 一律拒收；payload digest 綁定、單次消費、重放拒絕；synthetic principal 標 TEST_ONLY）；S1/S2 程式可實作可測但 flag 預設 off、agent 無憑證可開。
5. S0 驗收含 stop/revoke 演練、projection 刪除重建同 digest、備份還原演練、shadow 零 dispatch/effect。
6. 歸屬登記與真相聲明、介面契約 manifest（版本化附雜湊）、併回觸發清單落 gen2 並入 EXIT-REPORT。
7. 產出 raw receipts、MANIFEST、README/HANDOFF/EXIT-REPORT（含實際 exit code 與 SHA-256）；呈 Owner 接受後即停；S1 啟用另次 fresh ActivationDecision。
