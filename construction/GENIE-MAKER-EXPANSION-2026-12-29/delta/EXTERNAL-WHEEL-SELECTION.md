# 外部輪子選型對帳｜GENIE MAKER 擴編第一段

> 規則：成熟共識優先、近 3 周有熱門／活躍訊號優先、不重造現有輪子；**12-12 舊選型不得直接繼承**，逐槽與現行共識對帳。
> 宣稱上限：`TEST_ENV_ONLY`。查核日：2026-12-29；近 3 周窗：2026-12-08～2026-12-29。
> 重要限制：本票 CKRS web/U1 channel 為 `NOT_CONFIGURED`，無法取當前 Stars/Forks/下載量；以下「近期訊號」只引本地 2026-12-26/27 原礦記錄與 2026-12-29 AES 現況，**不編造熱度排名**；所有外部流行度標 `UNVERIFIED_WEB_HEAT`。

| 槽位 | 候選 | 12-12 舊裁決 | 2026-12-26/29 近期訊號（本地可核） | 成熟共識／反證 | 本票裁決 | 對帳理由 | 基線 ID |
|---|---|---|---|---|---|---|---|
| 控制面／工程底座 | AES 1.1.2-p2＋CKRS 0.9.0＋PA Compiler 0.6.1＋FDE 0.5.1 | 前回合建議推廣 AES 作工程 Provider | CARD21 結案：AES 989 passed、CKRS 0.9.0 全插件載入；本票已真實使用 | 本地實作／收據最高；仍 `TEST_ENV_ONLY` | **ADOPT 控制面／重用面** | 不建立第二 runtime/scheduler/ledger；不以其成熟反推 MAKER 薄化 | ND-R5-001, ND-R9-003 |
| 初期 L1 宿主 | Muse | 12-12 未定；12-26 舊稿 Hermes-first | Owner 2026-12-29 明確改 Muse 初期 L1 | 本地尚無現行 L1 host receipt；VM remote 未驗 | **ADOPT_INITIAL_L1_BY_OWNER（條件：真 receipt）** | 宿主序以 Owner 為準；remote/channel 未驗列 RGP-14 | ND-R5-002, ND-R3-005 |
| 後續宿主 | Hermes Agent v1.0.0／v1.1.1 Canary | Hermes-first（V3／12-26） | 12-26 本地資料列 Hermes Agent/Desktop 能力；社群訊號有 Hermes+1214 | 成熟度中高；舊宿主序已被 Owner superseded | **DEFER_TO_LATER_TRACK** | 保留 adapter seam，不當本期 L1；舊 Hermes-first 不繼承 | ND-R5-002 |
| 可組合宿主候選 | DeepSeek Harness（DSH）v0.2.3-alpha.4 | DSH-compatible／probe only | 12-26 本地討論與 Thoughtworks Radar 曾列 Assess | alpha、resume experimental、快速破壞性演進；不得正式依賴 | **CONDITIONAL_PROBE_ONLY** | 隔離 probe，不進正式 runtime；需 pinned qualification | ND-R5-006 |
| 專業 Builder | OpenAI Codex（本地 pin 0.154.0；現行宿主版本另讀） | Codex 專業 Builder／CONDITIONAL | 本票與 CARD21 皆用 Codex/CKRS；真實工作流可核 | 成熟共識高；但不能取代產品宿主／驗收 | **ADOPT_AS_BUILDER（條件：受限 worktree、不放寬真門）** | 重用，不重造 coding harness | ND-R5-001, ND-R9-003 |
| 模型／provider | DeepSeek V4.1 Flash 1214 | 12-26 Owner 訊息曾指定 | 12-26 本地社群正負訊號（成本、回合、穩定性並存）；provider-pin 已列 queue | 有近期訊號但缺完整熱度統計與正式 qualification；不得作 canonical runtime | **CONDITIONAL_PROVIDER_CANDIDATE** | 保留 provider-pin/validator；不切 active routing | ND-R5-006, ND-R9-004 |
| 模型訂閱／host 工具 | OpenCode Go | 12-26 研究曾提配額最佳化 | 12-26 本地文件有 rate-limit/配額分析 | 舊『配額最佳化』不等於 MAKER 資源配額；上游 archived/drift 需另核 | **DEFER（非 canon）** | 不繼承舊配額語意；只作外部 provider 候選 | ND-R5-004, ND-R5-006 |
| 規格／SDD | OpenSpec v1.13.0 | CONDITIONAL | 12-12 研究與 12-26 AES 均有引用 | 成熟方法；內部 artifact 仍是 truth | **CONDITIONAL_ADAPTER** | 只在正式工程流程用，不把 markdown 當 canonical | ND-R5-001, ND-R7-002 |
| Agent protocol | MCP spec 2026-07-28 | ADOPT（設計） | 12-12 研究；12-26 討論 | 成熟介面標準；描述≠授權 | **ADOPT（設計）** | server 邊界仍由 PAVE/Policy 授權 | ND-R5-001, ND-R8-003 |
| Schema | JSON Schema 2020-12 | ADOPT（設計） | 12-12 研究；AES 封閉 schema 工作有採用 | 成熟共識高 | **ADOPT** | 搭配封閉生成/FZ-01，未知欄位拒絕 | ND-R8-006 |
| 記憶／資料 | SQLite＋FTS5 3.53.4 | ADOPT（設計） | AMBP CAME 一期 FTS5；baseline 保留 | 本地單人 Windows 足夠；成熟 | **ADOPT（CAME 一期）** | 不先加外部服務；符合無第二真相 | ND-R5-001, ND-R8-003 |
| 記憶／資料 | PostgreSQL＋pgvector 18.6／0.8.6 | DEFER | 12-12 研究列候選 | 成熟但對單人 Windows 過重 | **DEFER** | 只有量測顯示不足才評估 | ND-R5-003 |
| 圖／記憶 | Neo4j／Graphiti／RDFLib／SHACL | CANDIDATE | 12-12 研究列候選 | 缺同 corpus 評估；避免先建大型 graph | **DEFER / CONDITIONAL_BY_EVAL** | 先 CAME/FTS5＋EvidenceSpan；要 graph 先過 retrieval eval | ND-R5-003 |
| 工作流／durable | Temporal／DBOS／LangGraph／Restate | 多為 DEFER/REJECT | 12-12 研究列候選；AES 單一控制面現行 | 會造成第二 scheduler／authority 風險 | **DEFER；Restate REJECT；不新增 orchestrator** | 全工廠編排接 AES/host，不另起 workflow 引擎 | ND-R5-001, ND-R8-003 |
| 外部記憶輪子 | Hindsight／Mem0／Honcho／OpenViking | CANDIDATE／部分 REJECT | 12-12 研究列候選；12-26 討論有 Hindsight 提及 | 不得寫 truth；外部 wheel 禁雙寫 | **CONDITIONAL_NOT_TRUTH** | C-40 邊界沿用；需獨立 eval 與 adapter | ND-R8-003, ND-R8-004 |
| 文件解析 | pdfplumber／pypdfium2／python-docx／openpyxl／python-pptx／OCR（CKRS parse-mature）；Docling／Tika／Unstructured 候選 | 12-12 列 Docling/Tika/Unstructured 候選 | CKRS parse-mature 已有配置但未真跑 queue C21-MK-006 | 不自造 parser；依檔案型態選 | **ADOPT CKRS parse-mature first；其他 DEFER_BY_FILE_TYPE** | 先真 PDF/OOXML receipt，再評估 Docling 等 | ND-R5-003, ND-R9-004 |
| UI 驗收 | Playwright | CONDITIONAL | 12-12 研究列候選 | 不用 mock 代替 gate；需真 UI 任務 | **CONDITIONAL_UI_VERIFY** | 接 VT/呼叫面真任務，不升格 semantic truth | ND-R8-006 |
| 測試 | pytest（repo pin） | ADOPT（設計） | AES/CKRS/本票皆實際跑 pytest | 成熟共識高 | **ADOPT** | 真實 repo 才 bind；negative 必付 | ND-R9-004 |
| 可觀測 | OpenTelemetry spec 1.60/1.61；OTLP 1.11 | CONDITIONAL | 12-12 研究；AES 收據帳為 truth | telemetry≠truth；不得取代 append-only ledger | **CONDITIONAL_OBSERVABILITY** | 只作訊號，不作接受憑證 | ND-R5-001, ND-R9-003 |
| 供應鏈安全 | Gitleaks／CycloneDX／Cosign＋SLSA／zizmor | CONDITIONAL／V3 有退化 | 12-12 研究指出 V3 退步需補回 | 成熟共識；高安全門價值 | **CONDITIONAL；優先補回 Gitleaks＋CycloneDX** | 真門／release gate 準備，不在本票施工 | ND-R5-005, ND-R7-005 |
| Policy engine | OPA／Cedar | 12-12 曾列；baseline CF-01 已裁決 | baseline v1.1：表格＋CEL 唯一執法面；OPA 延後、Cedar 砍出 runtime | 避免第二政策 runtime | **REJECT_RUNTIME（table＋CEL 勝出）** | 依 baseline CF-01；加 dependency-free guard | ND-R5-001, ND-R7-005 |

## 12-12 舊選型不直接繼承的顯式清單

1. **Hermes-first**：改為 Muse L1／Hermes 後續軌（Owner 18:24）。
2. **薄型語意產品建造面**：改為 full factory，AES 重用只作控制面邊界。
3. **Temporal 等預設 workflow controller**：不新增第二 scheduler。
4. **Docling／Hindsight／Mem0 等直接採用**：全部降為條件候選，不得寫 truth 或未 eval 即入 runtime。
5. **舊配額／資源上限式選型**：與無配額定案衝突，不繼承。

## 熱度資料缺口（照帳）

- 本票 CKRS search 對 external web `NOT_CONFIGURED`；`source/GENIE MAKER x AES_討論-1.md:4462` 自述未取得完整 Stars/Forks/下載量，不能作完整熱度排名。
- 因此「近三周熱門」只作 evidence-limited signal，不作排名或採購理由；Owner 給 U1 allowlist 後再補。
