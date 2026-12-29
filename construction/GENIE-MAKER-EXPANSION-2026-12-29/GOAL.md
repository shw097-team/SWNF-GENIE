# GOAL｜GENIE MAKER 擴編第一段（研究＋AMBP 編制，不施工）

- **Goal ID**：`G-GENIE-MAKER-EXPANSION-2026-12-29`
- **Plan ID**：`P-GENIE-MAKER-EXPANSION-R1`
- **Ticket**：Owner 2026-12-29 擴編授權（四段授權；18:23/18:24 戰略更正後）
- **宣稱上限**：`TEST_ENV_ONLY`
- **宣稱封頂**：`host_authenticity_verified=false`；`formal_qualification=false`；`production_release=false`；`public_release=false`；`owner_acceptance=PENDING_OWNER`
- **工作模式**：JIT orchestration × HARNESS × LOOP × 動態 DAG；原生多子代理並行；無配額、無 LOOP 輪次上限；每輪未收斂先自我 RCA 再續跑。

## 任務

依 AES-CKRS 研究鏈唯讀抽取 GENIE MAKER 原礦，建立並定版九維基線 v1；完成衝突裁決、封存舊礦三態標記、AMBP-FULL 勘誤、66+VT5+2 分母凍結對帳、38/29 重判、相依圖、fix_shape 補實、分批序、時程重估與 delta AMBP；第二席審查 blocking=0 後呈 Owner 接受即停。

## 成功條件

1. 九維基線 v1 落盤：九維各含現況陳述／證據錨點／衝突與裁決／對 delta 含義／宣稱上限，條目帶 ID；每條意圖有落點（佇列列／AMBP 條款／明文捨棄附理由）。
2. 原礦三檔與研究三包切塊覆蓋 100% 核銷；連續兩批切塊無新主張類型飽和停抽；第二席抽核 5% 主張錨點全對。
3. 衝突裁決表、封存舊礦三態清單、AMBP-FULL 勘誤清單（定位／終態／驗收權與 C-19 配額矛盾）完成。
4. 分母凍結：66 活躍列＋VT-11..15 五項＋封閉生成/fuzz 兩件＝73；另列 1 列 withdrawn；逐列掛基線條目 ID、逐列對現行 subject 重判、孤兒清零、相依圖補建、29 列 fix_shape 補實、分批序與時程重估完成。
5. delta AMBP 僅寫 delta、僅引基線 ID，含勘誤承接、消費協議、單一帳本回寫點、能力標籤接縫、到期綁定、promotion 避窗、subject 重綁點與外部輪子選型。
6. 第二席審查 blocking=0；未決事項進殘餘帳掛觸發，不逐項呈請 Owner；輸出僅 `TEST_ENV_ONLY`。

## 停點

九維基線 v1 定版＋研究定版＋delta AMBP＋分母凍結對帳表落盤＋第二席 blocking=0，呈 Owner 接受後停。施工段待接受與另次授權觸發；本票不施工。

## 不做

不施工、不動 AES 凍結基線、不改 source/research 原件、不重編 AMBP-FULL 本體、不把反向缺口塞進本批施工、不併 AMBP-2、不 publish、不花真錢、不碰憑證、不刪檔、不代簽 owner_acceptance、approve 不下放。
