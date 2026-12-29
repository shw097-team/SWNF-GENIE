# 併回觸發清單（AMBP v1.0 L2 切片 → gen1/AES/MAKER）

> 版本：1.0.0｜日期：2026-12-29｜狀態：本票不執行併回，只落觸發清單。

## 觸發 1：介面門全綠 → 消費門（卡54 MAKER 擴編引用）

- 條件：`INTERFACE-MANIFEST.json` 所列凍結邊界（BoardCompiler 輸入/九維基線契約、CardContract v1、BoardEvent v1、GateDecision v1、AES reconcile format、gen1 adapter 邊界、MAKER 呼叫入口）版本化且附雜湊；AC-01..25 全綠、F01..37 0 漏、負控被抓到。
- 動作：卡54 MAKER 擴編只能**消費**此 manifest，或**正式取代＋遷移**（新版本 manifest＋遷移紀錄），不得平行重造同一介面。
- 現況：本票已達（見 `EXIT-REPORT.md` 與 `evidence/board/acceptance/ACCEPTANCE-SUMMARY.json`）。

## 觸發 2：本體門（gen1 驗收或 MAKER 正式施工）

- 條件：gen1 Owner acceptance 由 `PENDING_OWNER` 轉為接受（或 MAKER 正式施工票啟動），且另開整合工單。
- 動作：逐模組併回（board contracts/events/graph/projection/claim/dispatch/gates/reconcile/view/shadow/activation），以 adapter 對接正式 AES ledger；併回前不得改 gen1/AES 原件。
- 備註：gen1 目前仍 `PENDING_OWNER`（R-G2-05 殘餘），故本票不併回、以唯讀 adapter 參考。

## 觸發 3：S1 啟用門（真派工前）

- 條件：Owner 對 `SHADOW-BOARD/1` S0→S1 簽發 fresh `ActivationDecision`（agent 無法產生之收據型別）＋AES 正式 `issue_ticket`/`issue_grant` 接線驗證。
- 動作：啟用 S1 canary（active≤1、低/中風險、無真門）；將正式事件由 shadow namespace 切至 AES append-only ledger；補做 AES 真 runtime 對接驗收與 stop/revoke 演練。
- 本票狀態：未觸發；`FEATURE_FLAGS` 全 false，S1/S2 不啟用、不真派工。

