# 卡44｜GEN2 Board Kernel（AMBP v1.0 L2 切片）（票63 索引）

**宣稱上限**：`TEST_ENV_ONLY`；`host_authenticity_verified=false`；`production_release=false`；`NO_AUTOMATION_ENABLED`。

## 做了什麼／沒做什麼

- 上推 248/248 manifest-verified Board Kernel（board／cli／policies／tests／evidence）＋`INTERFACE-MANIFEST.json`。
- S0 shadow 可跑；S1/S2 仍關閉；真門 fail-closed。

- 未改結案內容、未升格宣稱、未打 tag、未 force-push、未刪遠端檔。
- 殘餘／承接：R-G2-01..12：同模型 bounded、真門未建、S1/S2 未啟用、AES 正式 runtime 未對接、Owner acceptance PENDING。

## 證據 manifest 與重跑入口

- 原件 manifest SHA-256：`05ef4bf633f2ad06526b93908011b7225321b9f5e91b7a8464447cc8bef9bedd`（原檔如在本包內，以原件為準；未改 bytes）。
- 本次上推全樹逐檔 sha256 見 repo 根 `TICKET63-PUSH-MANIFEST.json`；fresh clone 可用同一表逐檔重算。
- 重跑入口：以 `MANIFEST.json`／`MANIFEST.sha256` 與 repo 根 manifest 重驗；重跑見 `README.md` 的 pytest／fault_injection／acceptance_runner 指令。
