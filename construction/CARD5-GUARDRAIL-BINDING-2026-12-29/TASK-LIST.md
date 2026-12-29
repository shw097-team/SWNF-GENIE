# TASK LIST — 【卡30】卡5 護欄綁定最大範圍施工

狀態：[ ] READY、[~] IN_PROGRESS、[R] REVIEW、[!] BLOCKED、[x] DONE。同步 `TASKS.tsv`。

- [x] **T00** Goal／Plan／TASKS／TASK-LIST、原生 goal、AES 控制面、live 接點＋回滾清單
- [x] **T01** 判準定版入帳、116／排除件對帳、分段法凍結、新來源自動建段、peeking 防護、共用帳治理批次
- [x] **T02** Subject 身分先凍結再對帳、digest 機械計算、變更歸零鏈實測
- [x] **T03** Full-enforce executor／六態狀態機、三權分離、五態 decision event、TOCTOU／冪等／到期／卡31錯開窗／競態
- [x] **T04** 核心列開工前凍結＋29 列逐列綁定（全 BOUND、四級證據）
- [x] **T05** 故障注入矩陣實跑、啟用門 fail-closed、運行態回滾 fail-safe
- [x] **T06** 三 watcher 首 tick 三件套、心跳工作證據、殺 watcher／dead-man／共用 automation 單點處置、逾期 RCA
- [x] **T07** 假壞件分段注入漏放 0＋合成 300 啟用預演（非真件、不入分母）
- [x] **T08** 第二席 fresh-context blocking 0（same-model bounded）＋驗收矩陣
- [x] **T09** 共用帳 append／封存讀回還原／HANDOFF／CLOSEOUT／EXIT-GATE／停點

## 停點

29 列全 BOUND（核心列四級證據）、故障矩陣全綠、watcher 首 tick 三件套、合成 300 預演過、第二席 blocking 0、封存讀回還原 ok → 即停；`full_enforce_enabled=false`、`auto_enable=false`；下一階段待 Owner 授權。
