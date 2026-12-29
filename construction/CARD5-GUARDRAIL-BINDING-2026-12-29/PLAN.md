# PLAN — 卡5 護欄綁定最大範圍施工（JIT × HARNESS × LOOP × 動態 DAG）

**Goal**：`G-CARD5-GUARDRAIL-BINDING-2026-12-29`｜**Plan**：`P-CARD5-GUARDRAIL-BINDING-R1`｜Main 唯一 canonical writer；子代理唯讀並行。

## 狀態模型

`READY → IN_PROGRESS → REVIEW → RCA → FIX → REGRESSION → DONE`；任一負測不紅、正測不綠、審查 blocking>0、digest 漂移或缺失輸入即進 RCA 修補重跑。無 LOOP 輪次上限；每 3 輪未收斂強制自我 RCA 並修機制續跑。

## 動態 DAG

| 節點 | 任務 | 依賴 | 主要產物／出口 |
|---|---|---|---|
| T00 | Goal／Plan／TASKS／TASK-LIST、原生 goal、AES 控制面、live 接點與回滾清單 | — | `GOAL.md`、`PLAN.md`、`TASKS.tsv`、`TASK-LIST.md`、`control/`、`config/LIVE-CONTACTS.tsv`、AES plan validate/import |
| T01 | 判準定版入帳（Owner 17:38 採用全文）、116 分母／排除件對帳、分段法凍結、peeking 防護、治理批次單一入帳 | T00 | `policy/CRITERION-REVISION-FINAL.*`、`scope/CARD5-116-RECONCILIATION.json`、共用收據帳 criterion event |
| T02 | Subject 身分先凍結再對帳（模型／基線／規則／量測工具／判準版本）、digest 機械計算、變更歸零鏈實測 | T01 | `scope/SUBJECT-IDENTITY-FREEZE.json`、`scope/SUBJECT-RECONCILIATION-PRE-POST-CARD28.json`、`evidence/subject/CHANGE-ZERO-CHAIN-RECEIPT.json` |
| T03 | Full-enforce executor／六態狀態機、三權分離、五態 decision event、TOCTOU／冪等、到期內建、卡31錯開窗、里程碑競態 | T02 | `implementation/card5enforce/*`、`tests/test_executor*.py`、`evidence/binding/EXECUTOR-SELFCHECK.json` |
| T04 | 核心列開工凍結＋29 列逐列綁定（8 UNBOUND 全施工、21 PARTIAL 升 BOUND） | T03 | `scope/CORE-ROW-FREEZE.json`、`scope/CARD5-GUARDRAIL-BINDING-29.*`、四級證據 |
| T05 | 故障注入矩陣（崩潰／逾時／壞輸出／缺欄位／心跳停／digest 變／到期撥鐘／恢復震盪／評估 error）與運行態回滾 | T04 | `evidence/fault-injection/FAULT-INJECTION-MATRIX.json`、`state/rollback-receipts.jsonl` |
| T06 | 三 watcher 真排程首 tick 三件套、心跳工作證據、殺 watcher／dead-man／共用 automation 單點處置、逾期 RCA 修機制 | T03,T04 | `monitoring/*`、`evidence/watcher/*`、三 watcher 至少 2 個連續 scheduled tick |
| T07 | 假壞件分段注入預登記＋真路徑 deny event＋合成 300 啟用預演（出生標記、不入分母） | T04,T05 | `evidence/binding/FALSE-BAD-INJECTION.*`、`evidence/synthetic-300/*` |
| T08 | 獨立驗證／第二席 fresh-context（same-model bounded）原始收據重算＋blocking 修到 0、驗收矩陣 | T05,T06,T07 | `second-seat/*`、`evidence/acceptance/ACCEPTANCE-MATRIX.json` |
| T09 | 共用收據帳 append（併發 lock＋hash chain）、封存／讀回／還原、HANDOFF／CLOSEOUT／EXIT-GATE、停點 | T08 | `ledger/*`、`seal/*`、`HANDOFF.md`、`CLOSEOUT.md`、`EXIT-GATE.json` |

## JIT／HARNESS／LOOP

- **JIT**：`harness/run_control.py` 維護 `control/JIT_STATE.json`、`control/DAG.tsv`；依賴即時可調，但不得縮分母或改門檻。
- **HARNESS**：每次真執行落 `state/runs/*.receipt.json`（argv、cwd、exit、stdout/stderr sha256、時間）。
- **LOOP**：執行→審查→研究→RCA→修補→回歸→驗收，記於 `LOOP-LOG.md`；每 3 輪未收斂強制 RCA。
- **動態 DAG**：三條唯讀子代理 lane 並行清查；Main 依序寫互斥產物。變更依賴時更新 `control/DAG.tsv` 並重算 ready。
- **證據等級**：`EXISTS`（存在）、`LIVE_PATH_TESTED`（接 live）、`SABOTAGE_TESTED`（弄壞實測）、`NATURAL_TRIGGERED`（自然觸發）。

## 硬邊界

只寫本票目錄與共用收據帳 append 摘要；KEEP 既有 BOARD／TRACK1／TRACK2／AES／TRACK3／卡27 bytes 唯讀。live 接點只限開工清單所列讀取與本票 state／notification／heartbeat 寫入，逐項備回滾。

## 停點

29 列全 BOUND（核心列四級證據）、故障矩陣全綠、watcher 首 tick 三件套、合成 300 預演過、第二席 fresh-context blocking 0、封存讀回還原 ok → 即停；`auto_enable=false`（116/300 未達且證據 epoch 重置），下一階段待 Owner 授權。
