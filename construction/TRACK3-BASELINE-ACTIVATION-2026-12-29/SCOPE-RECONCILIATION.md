# 範圍對帳（開工凍結）

> `claim_ceiling=TEST_ENV_ONLY`｜Goal `G-T3-BASELINE-ACTIVATION-2026-12-29`｜Plan `P-T3-BASELINE-ACTIVATION-R1`

## A. Owner 指示 → 本票工作

| Owner 指示 | 本票工作 | 任務 | 鐵證 |
|---|---|---|---|
| 先讀真值層＋衍生層，既有證據先盤點核銷、只做增量 | 真值層快照、登記核對、activation 逐項核銷 | T3BA-00..02 | `control/start-snapshot.json`、`evidence/truth-layer-audit/**`、`evidence/activation-reconcile/**` |
| 306 收養分層抽 n=60＋21 衝突全查、回源礦原件錨點、不符降格 | 真值層原始對照 | T3BA-01 | `evidence/truth-layer-audit/306-source-anchor-audit.json`、`21-conflicts-audit.*` |
| 獨立真消費者盲測升級形 | 卡44/54/55 現行材料出題＋獨立上下文盲答 | T3BA-03 | `evidence/blind-consumer/**` |
| 真工單合規化、下游釘版核銷、漂移五數真事件版 | 修復佇列、凍結語料、複驗、pin register、delta trigger | T3BA-04 | `evidence/workorders/**` |
| 治理／飛輪／provenance 首跑 | 真件／演練分欄、additive 批次、172,411 通道＋首批 | T3BA-05 | `evidence/governance/**` |
| S3 軌三格刷新＋卡18 九門回寫包 | Track2 closure 消費、格判定、九門回寫、卡16/25 形狀 | T3BA-06 | `evidence/s3/**` |
| 殘餘與接受狀態權威登記 | R-T3-02/04/05B 四欄位、stale status 查詢權威 | T3BA-07 | `evidence/residuals/**`、`evidence/acceptance/**` |
| 第二席＋封存＋共用帳＋HANDOFF／接受卡 | 複核至 blocking 0、seal/readback/restore、append 核銷 | T3BA-08..09 | `second-seat/**`、`seal/**`、`state/shared-receipt/**` |

## B. 明示不做／不 supersede

- 不改 `TRACK3-BASELINE-V1.1-2026-12-28\baseline-v1.1` 或 `TRACK3-EXTRACTION-BASELINE-2026-12-28\baseline-v1` 任何 bytes；不重寫既有收據／封存。
- 不編 AMBP、不解碼 E12、不啟用 enforce、不組裝 SUNF、不開 ACC-2／Gen2、不做 S3 全局判定。
- 不宣稱 `baseline-v1.1` 已成為跨軌規格權威；只提供已接受的引用面與下游查詢入口。
- 不替其他軌補證據；跨軌問題只入修復佇列與複驗。
- 不改他人目錄；不外發布；不花真錢；不碰憑證；不異碟寫入；不把演練冒充真回流。
- 保留「誤處置 >5% 整批退回」品質門；無額度、無 elapsed 停工、無 LOOP 輪次上限；成本只記錄。

## C. 真門與殘餘

- **真門（不卡本票）**：異碟授權（R-T3-05B）、大版本治理（跨軌／ version major 提案）、跨軌寫入（僅修復佇列）。
- **Owner 一次決定**：本票接受／拒絕；不包含 S3 全局判定、Gen2、enforce、SUNF 組裝、對外發布、異碟。
- **UNKNOWN 規則**：樣本不足、無儀器成本、無法回源錨點一律記 `UNKNOWN` 或降格，入接受卡與殘餘，不冒充 PASS。

## D. 範圍結論

本票覆蓋 Owner 工作 1–9 全量與 `MUST-PASS-FREEZE.json` M01–M10；無切片、無配額縮減；只增量，不重做已完成基線提取。
