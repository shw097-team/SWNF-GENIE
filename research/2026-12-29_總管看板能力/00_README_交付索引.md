# 卡38 交付索引：總管看板能力

> 狀態：`CANDIDATE_FOR_OWNER_ACCEPTANCE`（研究＋藍圖；無實作、無啟用）  
> 路徑衝突：指令寫 `C:\Projects\Agent_Workspace\SWNF GENIE_Workspace\...`，實際原件與交付在 `C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\SWNF_Workspace\SWNF GENIE_Workspace\research\2026-12-29_總管看板能力\`。

## 給 Owner 先讀

1. `01_AES-CKRS_最終研究.md` — 白話裁決：缺口是程序不是 UI；六個核心真阻斷＋一個高風險觸發缺口；外部工具 0 直接導入、借形；與本地施工時序；shadow 判準。
2. `02_總管看板能力_AMBP_v1.0.md` — 可施工藍圖：25 需求、CardContract、事件/狀態、claim/lease/egress、獨立核銷、真門/政策包、SPFR 規則、shadow、37 故障注入、驗收、WP 切分。
3. `03_附錄摘要對帳表.md` — 7 句摘要對帳：0 推翻、第 3 句部分成立（同模型 bounded）、3 個必要限定。
4. `04_殘餘與真門清單.md` — 現在要 Owner 按的 `G-C38-01/02`、未來真門類別、16 條殘餘。
5. `05_實作段薄PROMPT.md` — 待 Owner 接受後，貼入新 session 的薄提示；本票未執行。
6. `06_獨立審查報告.md` — fresh 第二席三輪審查；v3 ACCEPT、blocking 0；`SAME_MODEL_BOUNDED`。
7. `07_RCA與修補紀錄.md` — 每條 reviewer finding 的根因/修補/回歸。

## 編制與驗證檔案

- `TRACEABILITY-MATRIX.tsv` — 25 條需求×版號/落點/所有權/來源/AC。
- `ACCEPTANCE-MATRIX.tsv` — 25 條驗收案例與負控。
- `bundle/` — 官方 PA-ASES compiler 產生：`bundle.json`、4 PACK、`dag.tsv`、`discovery.json`。
  - bundle_digest：`bf005deefac202dd11465494bd6524487bac6c0a4ffea5a2a0435f3f28335067`
  - content_digest：`c882ba9a5c2aa7f714434cbf5bf0b413ed260adba42e8b9f1f9538679af0b1f2`
- `bundle-sources.json` — 官方 compile 的輸入來源。
- `policies/SHADOW-BOARD-1.json`、`policies/OBSERVABILITY-1.json` — 預註冊門檻與可觀測契約（SHA 見 AMBP）。
- `evidence/compiler-v1-receipt.json` — strict compiler 驗證收據（`intent_status=UNVERIFIED_LEGACY` 已列殘餘）。
- `evidence/local/`、`evidence/external/` — 本地/外部證據、SHA manifest 與原始抓取。
- `ckrs-run/` — CKRS brief/JIT/report-audit 收據。
- `CASE38-GOAL.md`、`CASE38-PLAN.md`、`CASE38-TASKS.md`、`CASE38-LOOP-LOG.md` — 本票紀律與 LOOP/RCA 帳。
- `DELIVERY-MANIFEST.json` — 最終檔案 SHA 清單。

## 停點

藍圖定版後即停，待 Owner `G-C38-01` 接受/拒絕；即使接受藍圖，也僅在另行 `G-C38-02` 授權後才可貼 `05` 進新 session 實作。本票未改任何來源原件、未寫實作程式、未對外發布、未花真錢、未啟用自動執行。
