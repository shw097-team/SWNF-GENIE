# 歸屬登記與真相聲明（GENIE 家族 L2 切片）

> 版本：1.0.0｜日期：2026-12-29｜宣稱上限：`TEST_ENV_ONLY`｜`host_authenticity_verified=false`

## 1. 定性

本產物（`SWNF GENIE_Workspace\gen2`）為 **GENIE 家族 L2 切片**：總管看板能力 Board Kernel 的過渡住所與實作切片，依 AMBP v1.0（card 38）施工。它不是新 UI、不是新 agent framework、不是第二 scheduler/task DB/ledger。

## 2. 歸屬（各件歸屬照藍圖 §0）

| 件 | 歸屬／owner | 本票角色 |
|---|---|---|
| 看板核心契約、事件、reducer、projection、claim/dispatch、gates、reconciler、view、shadow/activation | AMBP v1.0（此卡38） | gen2 實作 |
| PAVE（意圖卡/決策/ERC/lease/Grant/兩攔截點） | gen1 `swngenie.pave`／AES 家族 | 唯讀 adapter 呼叫（evaluate_erc） |
| IOEL（execution journal） | gen1 `swngenie.ioel`／AES 家族 | 唯讀 adapter 邊界；payload guard |
| AES（唯一物理帳本／派工授權宿主） | `AES_Workspace`（唯讀） | BDU 映射與 reconcile 格式邊界；S0 不正式派工 |
| SPFR | gen1 `swngenie.spfr`／AES 家族 | 唯讀投影規則；本票另交 CLI/table/JSON |
| CAME / LAFE | gen1／AES 家族 | 僅介面邊界（manifest/version watcher、席位/active cap 語意） |
| 帳本 | **AES**（唯一物理帳本） | Board 事件在 S0 只寫 gen2 shadow namespace，不作正式 effect |

## 3. 真相聲明

1. **帳本歸 AES**：gen2 是過渡住所，不是第二真相；`BoardProjection` 永遠 `derived=true, authoritative=false`。
2. **S1 啟用前看板為唯一真相**：在 Owner 另簽 fresh ActivationDecision 啟用 S1 前，看板事件（shadow namespace）是看板狀態的唯一真相，投影只讀且可重建。
3. **shadow 只對帳出分歧報告**：S0 shadow 不派工、不執行 effect、不自動關真門；shadow 建議與 human 決策不一致只產出分歧報告，不覆寫真相。
4. **權威順序**：看板核心以 AMBP v1.0 為準；MAKER 製造流程以卡54 AMBP 為準；重疊只做介面增補，不平行重造。
5. **併回**：本體併回 gen1/AES 由 `MERGE-BACK-TRIGGERS.md` 三個觸發控制；本票只備妥觸發清單，不併回。

## 4. 檔案存在與雜湊對帳

對帳清單（路徑＋SHA-256）由 `evidence/board/manifest/OWNERSHIP-RECONCILIATION.json` 產出，包含：
- 本檔 `OWNERSHIP-AND-TRUTH.md`；
- `INTERFACE-MANIFEST.json`（版本化介面契約 manifest）；
- `MERGE-BACK-TRIGGERS.md`；
- AMBP v1.0 `02_總管看板能力_AMBP_v1.0.md`、`bundle/bundle.json`、policies 原檔、兩矩陣；
- gen1 唯讀參考檔（HANDOFF/MODULE-CONTRACT）；
- `EXIT-REPORT.md`（產出後回填雜湊）。

雜湊不符或檔案缺失即對帳 FAIL，不得結案。
