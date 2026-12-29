# 軌三 baseline-v1.1 本體（票63 索引）

**宣稱上限**：`TEST_ENV_ONLY`；`host_authenticity_verified=false`；`formal_qualification=false`；`production_release=false`；Owner acceptance 見原件 `OWNER-ACCEPTANCE` 收據（`OWNER_ACCEPTED`）。

## 做了什麼／沒做什麼

- 上推 sealed manifest 197 檔本體＋seal receipts（不含 local bare remote／restore 重複樹）。
- 本體是軌三設計基線，E12 repo 卡13 只保留釘版參照登記；本檔不在 E12 重複混編。

- 未改結案內容、未升格宣稱、未打 tag、未 force-push、未刪遠端檔。
- 殘餘／承接：R-T3-02/04/05B 等原件殘餘；172,411 條 PROVENANCE_ONLY 禁作規格；無 host attestation／formal qualification。

## 證據 manifest 與重跑入口

- 原件 manifest SHA-256：`d12b7f79c61cc31170dabdb82b8f0ca416bd7de6432141f4de06ff99bd013f65`（原檔如在本包內，以原件為準；未改 bytes）。
- 本次上推全樹逐檔 sha256 見 repo 根 `TICKET63-PUSH-MANIFEST.json`；fresh clone 可用同一表逐檔重算。
- 重跑入口：核 `seal/staging/SEAL-MANIFEST.json`（已複製至 `seal/SEAL-MANIFEST.json`）與 repo 根 manifest；重跑腳本見原件 `scripts/00..60`（本包保留 scripts）。
