# PLAN — TRACK1-DAEMON-S2-2026-12-29

**Goal**：`G-TRACK1-DAEMON-S2-2026-12-29`｜**Plan**：`track1-daemon-s2-plan-r1`｜JIT × HARNESS × LOOP × 動態 DAG

| 階段 | 任務 | 依賴 | 退出／證據 |
|---|---|---|---|
| P0 控制面與凍結 | Goal/Plan/TASKS/TASK LIST；原生 goal／AES 綁定；AES p2／介面／卡28／卡20 digest 凍結；外部寫入清單＋回滾；閘門判準預登記；共用收據開工 | 無 | `GOAL.md`、`PLAN.md`、`TASKS.tsv`、`config/*`、`evidence/00-*` |
| P1 S2-01 分區派工 | 白名單、分區、idempotency、崩潰零重派、indeterminate 佇列、approval 四面、補償比對、trust 升級 | P0 | `src/courier2/dispatch.py`、`approval.py`、`tests/test_s201*`、drill receipts |
| P2 S2-02 L1 介面 | Muse 控制面、結構化決策、信封自產、journal schema；Claude connector spec/helper；Hermes 冷啟動演練 | P0 | `l1.py`、`deliverables/muse-connector/*`、`drills/hermes-cold-start/*` |
| P3 S2-03 分桶 | 穩定分桶、同類互斥、would-block、分母唯一帳主、合成排除、雙真負例 | P0 | `canary.py`、`tests/test_s203*` |
| P4 S2-04 回件 | 對帳為準、喚醒提示、掉件撿回、重試前對帳、永不重執行、補償 | P1 | `reconcile.py`、`tests/test_s204*` |
| P5 S2-05 Tailscale | 三平面 RCA、四層驗收、serve-header identity＋bearer 正負例、hash-only token 輪替、Owner 動作分類 | P0 | `tailscale.py`、`evidence/05-*` |
| P6 常設監督 | WinSW SCM 形狀、recovery actions、單例鎖、啟動 replay、L1 心跳告警、journal 只封存、Orca 重釘版實跑 | P1,P4 | `supervision.py`、`tools/*`、`evidence/06-*` |
| P7 段3預建 | `wait_events` 回件通道＋drill；預建不接管、手貼不退場 | P4 | `wait_events.py`、`evidence/07-*` |
| P8 自動啟用閘 | 事前判準執行器、shadow 窗、卡28/卡20逐條件、Tailscale 四層、enforce 同期窗、窄切片、kill switch、故障注入 | P1-P7 | `activation_gate.py`、`evidence/08-*`、故障注入 receipts |
| P9 驗收與審查 | 真／假席位分型 drill、禁用面全集、對抗負例、第二席獨立設計至少一輪、RCA/修補/回歸至 blocking 0 | P1-P8 | `evidence/09-*`、`second-seat/*`、`tests/*` |
| P10 封存交接 | 封存 readback/restore（含四處外部寫入回滾資料）、HANDOFF、EXIT-GATE、共用收據結案、停點 | P9 | `seal/*`、`HANDOFF.md`、`EXIT-GATE.json` |
| P11 MVP 模式（Owner 2026-12-29 20:05/20:12 追加） | `mvp_mode` 開關（與啟用閘分開、Owner 授權開）；逐件 Owner 核准紀錄；單一 Codex 席位一次一件；結構化請求／回件／看板排程事件全部入 journal（`mvp=true`、`board_card_id`）；UX 觀測欄位；實測一件真工單全鏈閉環；kill switch 秒級停派；Muse 發請求／Owner 核准停派使用說明；段0+1 原件對照與衝突登記 | P1-P10 | `src/courier2/mvp.py`、`tests/test_s213_mvp.py`、`tools/mvp_courier.py`、`tools/run_mvp_full_chain.py`、`deliverables/mvp/*`、`evidence/11-*`、`governance/MVP-OWNER-DIRECTIVE-BASELINE-COMPARISON.json` |

## 動態 DAG

`P0 → {P1,P2,P3,P5}`；`P1 → P4`；`{P1,P4} → P6`；`P4 → P7`；`{P1..P7} → P8 → P9 → P10`；`P10（或平行）→ P11 MVP 模式 → 最終封存/closeout`。
任何紅燈：RCA → 修補 → 回歸；不把 UNVERIFIED／HOLD／殘餘當出口。

## 硬邊界

- 只寫 `segment2/**`；共用收據帳只 append 摘要、前綴不改；不碰父層段0/1封存 bytes、AES cache、軌二供件、canary 護欄/判準/分母、enforce 狀態。
- 外部寫入只限 `governance/EXTERNAL-WRITES.json` 明列項目；未列不做。
- 真席位派工僅限受控隔離工單（本票明列類別／目錄）、啟用閘全齊自動窄切片（硬化後置，目前未啟用）、或 Owner 2026-12-29 20:05/20:12 授權之 MVP 單一 Codex 席位逐件 Owner 核准派工；其餘一律複合/shadow。MVP 不宣稱啟用閘已過、不改 shadow 判準/分母/enforce/canary。
- 憑證只在記憶體或 Secure Vault provider，不落檔、不進 log、不進 journal；只存 hash。
