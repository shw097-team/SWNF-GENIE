# 接口清單（軌一／軌二／S3／飛輪）

> `claim_ceiling=TEST_ENV_ONLY`｜本票不執行軌一量測、不解碼 E12、不進 S3 對帳、不組裝 SUNF 本體。以下只定引用口徑與觸發。

| 接口 | 消費者 | 生產者 | 引用口徑 | 禁用／未過門前 |
|---|---|---|---|---|
| **T1-GENIE** | 軌一 SWNF GENIE／五件 AMBP、契約釘版 | 本條 baseline-v1.1 | `baseline_version=baseline-v1.1`＋`version_digest`＋`C11` concept_id＋locator；契約釘版用五契約概念 ID | 不得直引源礦、討論稿或 alpha 口徑作規格 |
| **T2-E12** | 軌二 E12 解碼／後續 SUNF 組裝前置 | 本條 baseline-v1.1 | 概念 ID＋digest；引用敗者詞彙清單作負測 oracle | 抽查未過門概念不得寫成規格；不得把 baseline-v1.1 當 SUNF 本體 |
| **S3-RECON** | S3 對帳與 Owner 接受 | 本條 v1.1 包 | 見 `interfaces/S3.md` 欄位；只對帳，不代簽 Owner | 本票不執行 S3 對帳；不得稱 S3 完成 |
| **FLYWHEEL** | 概念升降級／殘餘回流／版本提案 | 所有已入帳事件 | `source_event_id`＋`subject_digest`＋`proposed_change`＋`consumer`＋`rollback_ref` | 不得自改基線、門檻或 claim ceiling |
