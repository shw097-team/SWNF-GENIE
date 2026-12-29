# GOAL — Owner 收尾定案（接受入帳＋公開 repo 上推＋fresh-clone 讀回）

> 授權：Owner 2026-12-29 10:46（local）：「收尾定案（Owner 已 ACCEPT 本票交付，含 Gen1 待接受一次呈請；Owner 2026-12-29 10:46 授權上推公開 repo）」
> 範圍：只做接受入帳、上推 `shw097-team/SWNF-GENIE`（additive 新增本票目錄，不覆寫 L1~L3 既有內容）、fresh-clone 讀回、closeout 收據；**不做新施工／修補／驗證**（上推前必要安全掃描與讀回除外）。
> 邊界：不改封存包與既有證據 bytes；不開新 repo、不改 repo 可見性；憑證值不入帳／不入 repo／不入任何產物與回報；不啟用 ACC-2 enforce、不組裝 SUNF、不花真錢；S3 HOLD、soak 未經時、殘餘照實保留。
> 宣稱上限：`TEST_ENV_ONLY`。

## 出口

1. 接受入帳（本票＋Gen1）收據落盤；narrative 狀態同步 `OWNER_ACCEPTED`／`private_deliverable_accepted=true`；封存 bytes 不變證明落盤。
2. 公開 repo additive 新目錄 + README 索引 + 公開 manifest；上推前全量 secret scan 0 命中；commit/push 完成。
3. fresh-clone 讀回：commit/tree 相符、公開 manifest 0 差、secret scan 0 命中、README 連結可達；closeout 收據；共用收據帳 append closeout segment。
4. 完成即停；本 SESSION 不再接受新工作。
