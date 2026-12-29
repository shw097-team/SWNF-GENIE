# PLAN — C-PLAN-OWNER-CLOSEOUT-2026-12-29

| 節點 | 內容 | 產物 |
|---|---|---|
| C01 | 接受入帳（本票 Owner ACCEPTED；引用原話/時間/收據 digest） | `OWNER-ACCEPTANCE-RECEIPT.json` |
| C02 | Gen1 待接受一次呈請入帳 | `GEN1-OWNER-ACCEPTANCE-RECEIPT.json` |
| C03 | 封存 bytes 未變重驗（驗 archive/manifest 177 檔） | `ACCEPTANCE-RESEAL-READBACK.json` |
| C04 | narrative 狀態同步 OWNER_ACCEPTED / private_deliverable_accepted=true | `ACCEPTANCE-STATUS-SYNC.json`、HANDOFF/FINAL-REPORT/ACCEPTANCE-CARD/CLOSEOUT/EXIT-GATE |
| C05 | 去識別公開匯出（additive 目錄 `construction/TRACK1-GENIE-MAKER-BUILD-2026-12-29/`）＋README 索引＋public manifest | `public-export/**`、`PUBLIC-EXPORT-SCAN.json` |
| C06 | 上推前全量 secret scan（含實際 token 比對）零命中 | `SECRET-SCAN-PRE-PUSH.json` |
| C07 | clone 既有公開 repo（不覆寫 L1~L3）→ additive 新目錄 → commit → non-force push main | `PUBLIC-PUSH-RECEIPT.json` |
| C08 | fresh-clone 讀回（commit/tree/manifest/secret scan/README links/L1~L3 unchanged） | `FRESH-CLONE-READBACK.json` |
| C09 | 共用收據帳 append closeout segment；CLOSEOUT 收據＋報告；最終驗證 | `state/closeout-shared-receipt-append.json`、`CLOSEOUT-RECEIPT.json`、`CLOSEOUT-REPORT.md`、`FINAL-CLOSEOUT-VERIFICATION.json` |

JIT／LOOP：逐步執行→檢查；任何 secret scan 命中即停並修匯出器（不改封存／證據 bytes）；任何 readback 差異即修到 0 才 closeout。
