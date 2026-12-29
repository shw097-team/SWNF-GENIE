# TASK LIST — TRACK1-DAEMON-S2-2026-12-29（卡31）

狀態：[ ] READY、[~] IN_PROGRESS、[R] REVIEW、[!] BLOCKED、[x] DONE。同步 `TASKS.tsv`。

- [x] **S00** Goal／Plan／TASKS／TASK-LIST、AES host binding、工具鏈與現場凍結
- [x] **S01** 自動啟用閘判準事前預登記、shadow 窗、卡28／卡20條件、外部寫入清單＋回滾、共用收據開工
- [x] **S02** S2-01 分區派工、idempotency、崩潰零重派、indeterminate 佇列、approval 四面、補償、trust
- [x] **S03** S2-02 Muse 控制面、結構化決策、信封自產、journal schema、connector helper、Hermes 演練
- [x] **S04** S2-03 類別分桶、同類互斥、would-block、116/300 單一帳主、合成排除、雙真負例
- [x] **S05** S2-04 對帳為準、喚醒提示、掉件撿回、重試前對帳、永不重執行
- [x] **S06** S2-05 Tailscale 三平面 RCA、四層驗收、serve-header auth、hash-only token、Owner 動作分類
- [x] **S07** 常設監督：SCM 服務形狀＋recovery、單例鎖＋啟動 replay、L1 心跳告警、journal 只封存、Orca 重釘版
- [x] **S08** 段3 `wait_events` 回件通道預建與 drill（不接管、手貼不退場）
- [x] **S09** 自動啟用閘執行器＋shadow 窗＋卡28/卡20＋enforce 同期窗＋窄切片＋kill switch＋故障注入
- [x] **S10** 受控真席位隔離工單／假席位邏輯 drill 分型
- [x] **S11** 禁用面全集＋對抗負例（偽造收據/統計/header、雙真 canary、approve 繞過四面）
- [x] **S12** 第二席獨立審查、RCA／修補／回歸至 blocking 0
- [x] **S13** 封存 readback/restore、HANDOFF／EXIT-GATE、共用收據結案、停點
- [x] **S14** Owner 20:05 MVP 追加：`mvp_mode` 開關（與啟用閘分開）、逐件 Owner 核准、單一 `REAL_MVP` Codex 席位／一次一件／研究文件或隔離小施工範圍
- [x] **S15** MVP journal 全量事件（核准／派工／看板／回件／對帳／排程）、`mvp=true`＋`board_card_id`、結構化回件欄位、UX 觀測欄位
- [x] **S16** 全鏈最小閉環實測一件真工單（Muse 結構化請求→總管工單／看板→Owner 核准→Orca 真 Codex 席位→交付→回件→journal 對帳→看板結案；attempt1 無 worker 被拒且永不重派、attempt2 成功）
- [x] **S17** MVP kill switch 秒級停派實測＋Owner 授權狀態恢復
- [x] **S18** MVP 使用說明（Muse 發請求／Owner 核准停派）＋段0+1 HANDOFF/contracts 原件對照與衝突登記
- [x] **S19** MVP＋原基線第二席獨立審查（含 R4-F-01 文件更正）、最終封存讀回還原、共用收據、HANDOFF／EXIT-GATE

## 停點

施工＋drill＋啟用閘本體（含故障注入）驗收全綠、第二席 blocking 0、封存讀回還原 ok；另依 Owner 2026-12-29 20:05/20:12 MVP 追加：MVP 實測一件真工單全鏈閉環綠＋kill switch 實測＋使用說明落 HANDOFF 即停。原啟用閘與 shadow 窗列硬化後置，不再擋 MVP；真派工仍只限 MVP 單席位逐件 Owner 核准；段3接管待 Owner 授權。
