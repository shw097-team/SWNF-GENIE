# 卡38 PLAN｜JIT × HARNESS × LOOP × 動態 DAG

> 本票只借 goal/PLAN/TASKS 紀律與帳本收據；不啟用 AES 全棧施工治理，不寫實作程式。

## 階段

| 階段 | 任務 | 依賴 | 出口 |
|---|---|---|---|
| P0 | 掛載／盤點四來源、記錄路徑衝突、建立 Goal/PLAN/TASKS | 無 | `CASE38-GOAL.md`、`CASE38-PLAN.md`、`CASE38-TASKS.md`、來源清單 |
| P1 | 本地意圖與施工現況抽取（唯讀） | P0 | `evidence/local/LOCAL-EVIDENCE.md`、`LOCAL-SOURCE-MANIFEST.json` |
| P2 | 外部 2026-12 證據查核（GitHub/arXiv/官方文件/獨立評測；熱度與成熟度分欄） | P0 | `evidence/external/EXTERNAL-EVIDENCE.md`、原始 JSON/HTML 收據 |
| P3 | 三方交叉裁決＋附錄摘要獨立對帳 | P1,P2 | `01_AES-CKRS_最終研究.md` |
| P4 | AMBP 編制（需求/架構/確認/施工四 PACK、DAG、bundle） | P3 | `02_總管看板能力_AMBP_v1.0.md`、`bundle/` |
| P5 | 殘餘／真門清單、對帳表、實作段薄 PROMPT | P4 | `03_附錄摘要對帳表.md`、`04_殘餘與真門清單.md`、`05_實作段薄PROMPT.md` |
| P6 | 獨立第二席審查（非編制者；same-model bounded）→ RCA → 修補 → 回歸 | P5 | `06_獨立審查報告.md`、`07_RCA與修補紀錄.md`；blocking=0 |
| P7 | 最終自檢、manifest、停止並呈 Owner | P6 | `DELIVERY-MANIFEST.json`、最終回報 |

## JIT 規則

- 子代理並行：本地證據、外部工具版圖、外部規劃／HITL 實測、獨立審查；Main 為唯一 canonical writer。
- 每輪檢查未解 finding；連續 5 輪未結案強制自我 RCA 後續跑。
- 任何未執行／未取得證據一律記 `NOT_RUN`／`GAP`／`UNKNOWN`，不以推論補造。
