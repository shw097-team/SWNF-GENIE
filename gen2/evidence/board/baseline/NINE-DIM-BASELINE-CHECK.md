# 九維基線查核（MAKER 收件端）— 開工前對照表

> 產生時間：2026-12-29T13:23:10.212961+00:00｜宣稱上限：`TEST_ENV_ONLY`｜`host_authenticity_verified=false`
> 方法：交付（01/02/04/TRACEABILITY/ACCEPTANCE/bundle/policies）對照 SWNF_Workspace 原件唯讀核銷；不以交付自證。

| 維 | 維度 | 對位結論 | 錨點（檔案＋章節/行） | 備註 |
|---|---|---|---|---|
| R1 | 用戶現況 | ALIGNED | 01_GENIE_MAKER_意圖原意需求_總表.md L40-52 (B-01/B-02/B-03/B-11/B-12/B-13), L28 (A-10) + 40總規劃 L28-31,L192-194 + gen1/HANDOFF.md (PENDING_OWNER) + AMBP §0 §1.1 | 交付對用戶現況與原件一致；gen1 接受狀態交付自陳 pending 亦與 HANDOFF 原件相符（R-C38-06 保留）。 |
| R2 | 原始意圖 | ALIGNED | 意圖總表 L20-31 (A-01..A-04), L45 (B-06), L52 (B-13), L134-140 (F-02/F-03/F-05/F-07), L177 (H-01); 40總規劃 L190-194; 01研究 §1,§2.1 | 交付 02 §1.1/§8 與原件意圖一致，未見超譯；真門核心六類對應封閉五類例外。 |
| R3 | 設計/升級原意 | ALIGNED_WITH_RECORDED_CONFLICT | 意圖總表 A-02/A-04/A-08/A-10/A-11, D-08; 40總規劃 L113-127,L125-127; PAVE 正式規格 §四; gen1 MODULE-CONTRACT.md; AMBP §0 §13 §14 | 交付採五面＋AES 單一控制面，與 40 總規劃原件一致；與 MAKER 擴編卡的薄/工廠定位差異屬他卡（記錄不執行），不影響本卡看板切片。 |
| R4 | 需求/痛點 | ALIGNED | 意圖總表 L41-51 (B-02..B-09), B-13; 07方案 L24-27, L33-34, L50; 40總規劃 L37-44,L51; AMBP §2 | 交付 01 §0/§4.1 與原件痛點清單互證；B1-B7 阻斷均可回指原件語意。 |
| R5 | 技術選型 | ALIGNED | 40總規劃 L113-127,L141; 01研究 §3-4.4; AMBP §13 §14; TRACEABILITY BR-20/21; 外部證據 evidence/external/* 存在 | 交付「新增外部控制面=0」與原件不變量一致；外部工具未安裝已列 R-C38-02，不冒充已驗。 |
| R6 | 目標 | ALIGNED | 意圖總表 H-01 (L177), E-06; 40總規劃 L186-188; AMBP §1.2 §4.1 §10; 04殘餘 R-C38-01/07 | 交付目標與原件北極星及 shadow→canary→enforce 序一致；S0 判準已預登記於 policies/SHADOW-BOARD-1.json（SHA 已驗）。 |
| R7 | 要求 | ALIGNED | 意圖總表 F-02/F-03/F-05/F-07 (L134-140), G-01/G-07; 40總規劃 L49-53,L190-194; PAVE 規格 §二段4; AMBP §6-§12; ACCEPTANCE-MATRIX AC-01..25 | 交付要求逐條可回原件；AC 矩陣 25 條與 TRACEABILITY 25 條一一對應（BR-01..25→AC-01..25）。 |
| R8 | 功能 | ALIGNED_GAP_TO_BUILD | AMBP §3-§10 §14; TRACEABILITY-MATRIX.tsv 25 行; bundle/dag.tsv WP-01..09; gen1/src/swngenie (既有薄核) ; 01研究 §2.3 (缺口) | 交付列出的功能即本票 WP-01..09 施工面；gen1 既有薄核可作唯讀 adapter 參考，缺的 board kernel 由 gen2 新建。 |
| R9 | 能力四判準（存在/齊全/新鮮/對位） | ALIGNED_PENDING_IMPLEMENTATION | 本收據 checks（bundle/content digest、policy SHA、matrix SHA）+ anchors + 01研究 §5/§6; 04殘餘 | 四判準對研究交付成立（存在/齊全/新鮮/對位）；實作能力（gen2 程式）當前不存在=本票施工目標，非基線退回條件。 |

## 結構化退回判定

九維皆存在、錨點皆存在且交付主張對得上原件；無整維缺失、無錨點不存在、無現況與藍圖矛盾 → **不開結構化退回單，准予進入施工**。
弱維（R3 記錄到薄/工廠定位口徑差、R9 實作面尚未存在）以實查附錄與本票 WP 範圍承接；品質爭議列殘餘照常施工。
