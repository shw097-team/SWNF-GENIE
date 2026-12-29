# GOAL — 【卡17】軌三 baseline-v1.1 消費閉環增量版全量

- **Goal ID**：`G-T3-BASELINE-ACTIVATION-2026-12-29`
- **Plan ID**：`P-T3-BASELINE-ACTIVATION-R1`
- **Mission**：`t3-baseline-v11-consumption-closure-full`
- **Owner authority**：本次使用者直接指示；同一票內部階段，非逐段停點。
- **根路徑**：`C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\SWNF_Workspace`（SWNF 根）。
- **寫入邊界**：只寫本目錄 `TRACK3-BASELINE-ACTIVATION-2026-12-29\**` 與共用收據帳 `SHARED-RECEIPT-ACCOUNT.jsonl` 的 append；其他全部唯讀。
- **宣稱上限**：`TEST_ENV_ONLY`；`host_authenticity_verified=false`；`formal_qualification=false`；`production_release=false`；`public_release=false`；`private_deliverable_accepted=false`（待 Owner 接受一次）。
- **成功條件**：完成工作 1–9 全量；must-pass 全過或明示 UNKNOWN 並揭露；所有既有證據先核銷、只做增量；第二席 fresh-context 複核 blocking 修到 0；封存讀回＋還原；共用帳 append 後讀回核銷；HANDOFF＋接受卡（含 UNKNOWN 與最壞後果）；停等 Owner 接受一次。
- **模式**：JIT 編排 × HARNESS × LOOP × 動態 DAG；原生多子代理並行；無 LOOP 輪次上限、無 token／時間／工作單位額度與百分比分配；成本只記錄；未收斂強制自我 RCA 修機制續跑。
- **品質門**：誤處置 >5% 整批退回保留；屬品質判準，不是額度。
- **決策規則**：內部技術／證據／RCA／修補由政策包、證據與預設自動解決；只在意圖矛盾、不可逆、真錢、對外發布、Owner 權限門五類升級；真門統一產呈請包＋殘餘四欄位，不卡全票。
- **不做**：不改 baseline-v1/v1.1 bytes；不編 AMBP；不解碼 E12；不啟用 enforce；不組裝 SUNF；不宣稱 S3 過門或基線成規格權威；不替其他軌補證據；不改他人目錄；不對外發布；不花費；不碰憑證；不異碟寫入。

## 白話出口

這是把已接受的 baseline-v1.1 從「有基線」推進到「真的有人照它消費、錯了能回流、版本能治理」的增量票。完成後停一次，等 Owner 決定 ACCEPT／REJECT；S3 全局判定、Gen2、enforce、SUNF 組裝、異碟仍待另行授權。

## 最壞可信後果

見 `ACCEPTANCE-CARD.md` §2；在 `TEST_ENV_ONLY` 內最壞是多一輪返工與重審，不會改寫源礦、基線 bytes、既有收據或對外發布。
