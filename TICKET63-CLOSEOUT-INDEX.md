# Ticket 63｜SWNF-GENIE 結案 delta 索引（additive-only）

**宣稱上限**：`TEST_ENV_ONLY`；`host_authenticity_verified=false`；`formal_qualification=false`；`production_release=false`；`public_release=false`。未改既有封存 bytes、未打 tag、未 force-push。

## 已推包

| 路徑 | 卡／包 | 原件 manifest SHA-256 | 說明 |
|---|---|---|---|
| `construction/TRACK3-BASELINE-V1.1-2026-12-28/` | 軌三 baseline-v1.1 本體 | `d12b7f79c61cc31170dabdb82b8f0ca416bd7de6432141f4de06ff99bd013f65` | 197 檔封存內容＋seal metadata；E12 卡13 只作外部參照，本體歸本 repo |
| `construction/TRACK3-BASELINE-ACTIVATION-2026-12-29/` | 卡17 | `83853623f67ff7cd3e590900ef29e2c5a28d1b7db89b9bcb3375554e6eedb1c1` | 123/124 manifest 驗過；1 檔 seal 後 drift（原 manifest 不符）不推並列 UNVERIFIED |
| `construction/CARD5-GUARDRAIL-BINDING-2026-12-29/` | 卡30 | `f064f874d13bd9a67b547ad85f09fdad54491ba768d4e9aa85d9f850ff487777` | 258/265 manifest 驗過；7 檔 heartbeats／shared summary／scheduler log drift 不推並列 UNVERIFIED |
| `construction/TRACK1-DAEMON-SHADOW-2026-12-29/segment2/` | 卡31 | `9e144476ad45a4ea570bd9135eb40368c27aa1727bfd0ffcb7e8060d6fd90eb3` | 234/234 manifest 驗過；MVP 模式與 drills 證據；owner_acceptance 依原件 PENDING |
| `research/2026-12-29_總管看板能力/` | 卡38 AMBP v1.0 | `6523c4efb1c9d864285aab48ebea963c1e5e7ed74cf8a1b5c74fa8232c256612` | 104/104 manifest 驗過；AMBP v1.0 研究／bundle／evidence |
| `gen2/` | 卡44 | `05ef4bf633f2ad06526b93908011b7225321b9f5e91b7a8464447cc8bef9bedd` | 248/248 manifest 驗過；Board Kernel L2 薄切片，S1/S2 未啟用 |
| `construction/GENIE-MAKER-EXPANSION-2026-12-29/` | 卡54 | `988b1ed084ea579e90aabf3d5c6c7c364d2426447c9fe664ae45db9537cd3567` | 108/108 manifest 驗過；九維基線 v1＋delta AMBP，owner_acceptance=PENDING |

## 未推／UNVERIFIED

- **卡19、卡27、卡42、卡55**：在授權磁碟找不到以該卡號具名且可對應 manifest 的正本（卡42 另見 TICKET61 自載 `MATERIAL_NOT_FOUND`；卡55 見卡17 `UNLOCATED`），依 Owner 規則登記 `UNVERIFIED` 停該包，不猜路徑不造內容。
- **卡2/4**：remote fresh clone 已含 `construction/SWNF-GENIE-L1L2-L3-FLEET-2026-12-28-01`、`construction/TRACK1-GENIE-MAKER-BUILD-2026-12-29` 與 fleet 基線，無新增 delta，不重推。
- 禁推：票61/62（進行中）、票8+5、SQS、卡53、卡56、憑證、商業課程原文、casting names、個資。

## 對照／secret scan

- 對照不上不推：卡17 1 檔、卡30 7 檔（皆為封存後會被 live heartbeat/scheduler 更新的檔）按原件 manifest hash 比對不符，未上推；名稱與原／實 SHA 見各包 README。
- Secret scan（新增路徑）：真命中 0；候選均為 `tailnet.local`／`example`／`evil.tailnet` 測試 fixture、外部公開文件中的角色型聯絡字串或 bot/noreply 地址、與 `apiKey: local-test-key-not-a-secret` 測試字串。
- **不宣稱**跨家族獨立、正式 qualification、SUNF 組裝、production release 或任何 Owner 未給的授權。

## 重跑入口

每個 package 均有 `TICKET63-README.md` 指向原件 manifest／重跑腳本；root `TICKET63-PUSH-MANIFEST.json` 可逐檔重算。
