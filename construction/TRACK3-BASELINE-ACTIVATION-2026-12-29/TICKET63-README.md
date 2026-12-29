# 卡17｜軌三 baseline-v1.1 消費閉環（票63 索引）

**宣稱上限**：`TEST_ENV_ONLY`；`host_authenticity_verified=false`；`formal_qualification=false`；`production_release=false`；原件 `owner_acceptance=PENDING_OWNER`。

## 做了什麼／沒做什麼

- 上推 123 個 manifest-verified 封存檔＋seal metadata；封存 ZIP 與 ADDENDUM 收據一併保留。
- 1 個 seal 後 drift 檔 `evidence/residuals/CARD16-RESIDUAL-WRITEBACK.json` 未上推（原 manifest sha 與實檔不符，依規則降格 UNVERIFIED）。

- 未改結案內容、未升格宣稱、未打 tag、未 force-push、未刪遠端檔。
- 殘餘／承接：卡55 原件 UNLOCATED；2 retrieval failures、14 筆修復佇列、卡44/54 citation migration pending；same-model bounded。

## 證據 manifest 與重跑入口

- 原件 manifest SHA-256：`83853623f67ff7cd3e590900ef29e2c5a28d1b7db89b9bcb3375554e6eedb1c1`（原檔如在本包內，以原件為準；未改 bytes）。
- 本次上推全樹逐檔 sha256 見 repo 根 `TICKET63-PUSH-MANIFEST.json`；fresh clone 可用同一表逐檔重算。
- 重跑入口：以 `seal/CONTENT-MANIFEST.json` 與 repo 根 manifest 重驗；原重跑見 `ACCEPTANCE-CARD.md`／`HANDOFF.md`。

## 原始對照與例外

未推檔：`evidence/residuals/CARD16-RESIDUAL-WRITEBACK.json`（預期 `758c544a...`，實檔 `84d9a92b...`）。
