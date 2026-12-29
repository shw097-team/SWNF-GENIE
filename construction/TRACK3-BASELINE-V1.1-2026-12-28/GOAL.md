# GOAL — SWNF GENIE 軌三續推：baseline-v1 獨立語意驗證 → 可讀設計基線 v1.1

- **Goal ID**：`G-SWNF-T3-BASELINE-V1.1-2026-12-28`
- **Plan ID**：`P-T3-BASELINE-V1.1-R1`
- **Mission**：`swngenie-track3-baseline-v11-additive`
- **Owner authority**：本次使用者直接指示；同一票內部階段，非逐段停點。
- **本 SESSION 角色分離**：baseline-v1 的 indie checker；baseline-v1.1 的 maker。v1.1 本體須第二席 checker 複核過門，才可呈報 Owner 接受。
- **成功條件**：完成工作 1–10 全量；must-pass (a)–(h) 全過或明示 UNKNOWN 且列入接受卡；v1.1 可讀設計基線成形；漂移執法面注入全擋；版本治理落盤；threshold 18 條裁對；源礦唯讀 ACL 與封印證據；接口清單；residual-ledger、共用收據帳、回歸、第二席複核、本地 bare 封存推送讀回＋還原演練、HANDOFF S3 分欄更新；停等 Owner 接受一次。
- **不做**：不改 baseline-v1 bytes；不改源礦內容；不改 source 正本／AES 本體／39/40 原件；不编 AMBP；不解碼 E12；不跑軌一量測；不組裝 SUNF 本體；不開 ACC-2／Gen2；不進 S3 對帳；不發 B v2；不直引源礦作規格；不對外發布；不花費；不碰憑證。
- **執行迴圈**：JIT 編排＋HARNESS＋LOOP＋動態 DAG；無 LOOP 輪次上限、無 token／時間／工作單位額度與百分比分配；成本只記錄回報。未收斂先自我 RCA 修機制續跑。
- **決策規則**：技術、證據、方案、RCA、修補、重跑由政策包／證據／預設自動解決；只在意圖矛盾、不可逆、真錢花費、對外發布、Owner 權限門（UAC）升級。
- **決策與品質分離**：誤處置 >5% 整批退回是品質判準，不是資源分配額度。
- **證據分級**：私人夠用標準 v3 機械分級 S/M/L；unknown→S；證明強度依 S/M/L；宣稱天花板 `TEST_ENV_ONLY`；`host_authenticity_verified=false`；`production_release=false`。
- **停點**：v1.1 完成＋第二席複核過門＋封存讀回完成；停等 Owner 接受一次（接受卡揭露全部 UNKNOWN）。
