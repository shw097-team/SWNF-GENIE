# 【卡38】AES-CKRS 最終研究：總管看板能力

> 日期：2026-12-29（Asia/Taipei）  
> 方法：本地四來源唯讀交叉 + 2026-12 外部公開資料（GitHub/官方文件/arXiv/Thoughtworks/METR 公開事故集）；廠商自述與獨立證據分欄。  
> 宣稱上限：`RESEARCH_AND_BLUEPRINT_ONLY`；外部工具未安裝、未 benchmark；本地證據多為 `TEST_ENV_ONLY`；`host_authenticity_verified=false`。  
> 路徑衝突：指令指定的 `C:\Projects\Agent_Workspace\SWNF GENIE_Workspace`、`...\GENIE MAKER_Workspace` 不存在。原件實際在 `C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\SWNF_Workspace\` 下；本票以原件為準，並在 `CASE38-GOAL.md` 與本檔記錄。

## 0. 最終裁決（先看這節）

1. **缺口本體是程序，不是 UI。** 缺的是「一句話 → 機械觸發 → 研究 → BoardDraft（卡/依賴/驗收/真門/政策）→ Owner 接受一次 → 程式依圖領取推進 → 獨立核銷 → 停在真門」的整段控制協議。UI 是監督介面，有價值但不能代替上述程序。
2. **不重造輪子，但新增控制面產品直接導入為 0。** 本地 PAVE/IOEL/AES/SPFR/CAME 已提供授權、journal、ledger、投影、真門/完成語意；正確做法是薄 Board Kernel + adapter。外部 board/workflow 全都不直接當 source of truth；Hermes Kanban 也不接作殼（其 SQLite board+dispatcher 會成第二控制面），只借形。
3. **六個核心真阻斷（B1–B6）＋一個高風險觸發缺口（B7）：** 執行者自報完成；真門被自動/繞過；高風險證據被進度或過期版本冒充；claim/lease/UNKNOWN effect 重放；看板狀態可手改或另建第二 DB；未宣告每板真門表/安全政策；高風險需求漏觸發/無研究就拆卡。這些不解決，自動推進不得啟用。
4. **外部成熟形狀已收斂：** 共享卡/依賴、原子 claim、lease/heartbeat/reclaim、獨立驗收/人工批准、durable wait/重試、append-only 記錄；但「worker 自行 complete 到 done」仍普遍存在，不能照抄。
5. **時序：** 先 Owner 接受藍圖 → 先契約/事件/reducer → 再 claim/reconcile/gates → 最後 view/activation；全程先 S0 shadow-only（只記錄/對帳、不派工）→ 預註冊判準達標才 S1 canary → S2。與本地 gen1/AES 的接線只走 adapter；不改原件，不新增第六 runtime/scheduler/DB/ledger。
6. **附錄摘要七句方向成立，其中第 3 句降為部分成立（程序分離成立、異源獨立需另證）**；最需補的是「UI 不是本體」不能讀成「UI 無用」，以及「真門只能自動備好」要再加 payload-bound、fresh approval，不能一次授權永久有效。逐條見 `03_附錄摘要對帳表.md`（對帳同 session，標 bounded）。

## 1. 問題與研究方法

本票要判斷：當 Owner 提出「開商城／做股票 AI／做一整件事」這類要求時，總管現缺什麼、哪些失敗是硬阻斷、外部有哪些可借、應落在哪一層、何时可從影子轉自動。

### 1.1 證據分層

- **LOCAL_ORIGINAL / LOCAL_RECEIPT**：本地原件、設計、程式、收據。用於意圖保真與已施工範圍。
- **PLATFORM_META**：GitHub API 對 2026-12 公開 `stars / pushed_at / release / license` 的回傳。只作熱度/維護訊號，不作安全或品質證明。
- **VENDOR_DOC**：專案 README/官方文件自述。用於「它宣稱做什麼」，不升格為獨立驗證。
- **INDEPENDENT_RESEARCH / PRACTITIONER**：arXiv 論文、Thoughtworks/METR 公開資料。用於外部機制效果的交叉支持與反證；多數仍為預印本或實務報告，未在本機重現。

### 1.2 本次快照

- 本地關鍵原件 34 份：`evidence/local/LOCAL-SOURCE-MANIFEST.json`（含 SHA-256/行數）。
- 外部：GitHub 查詢 `pushed:>2026-12-08`、15 個 repo metadata、13 個 latest release、11 份 README/官方 Kanban 文件、2 篇 Thoughtworks、1 篇 METR 事故頁、1 份 PDF、5 組 arXiv queries；檔案與 SHA 見 `evidence/external/`。

## 2. 本地三方證據：意圖、已施工、缺口

### 2.1 意圖座標（不是新平台）

- 使用者要的是**單人、非工程、單一入口、零裁決**；用戶只給意圖、真門、接受/拒絕成品。`[40總規劃 L28–31,L49–53,L190–194]`
- 原始痛點明寫 AI 以 Exit 0/trace 自稱完成，以及「自驗收」與 Maker≠Checker 的衝突；唯一合法調和是 AI 跑驗證流程，acceptance 仍由 Owner／獨立 checker。`[GENIE MAKER意圖 B-06,B-13,F-02,F-03,F-05]`
- 真門（付款、對外發布、權限/不可逆）明列 explicit HITL，不得靠低摩擦刪掉。`[GENIE MAKER意圖 F-07]`
- 五家族是同一控制面的五個面：PAVE 制度、IOEL 身體、CAME 記憶、SPFR 臉、LAFE 手；另有 AES 作唯一物理帳本/施工宿主。不得新增第六 runtime/scheduler/ledger。`[40總規劃 L113–127；AMBP-1 C13]`

### 2.2 已完成不等於缺口不存在

SWNF GENIE gen1 已施工五件薄核，並跑過真工單：意圖卡→lease/Grant→兩攔截點→AES ledger→IOEL→fresh checker→PAVE ERC→CAME→SPFR；假完成注入 12/12 攔截。`[gen1 HANDOFF L11–19；workorder.py L305–414,L591–636]`

但 gen1 仍是 **technical pass / Owner acceptance pending**。`[gen1 HANDOFF L4,L139]` 因此本藍圖不把 gen1 當 Owner 已收貨，也不授權改它；後續以新 `gen2/board` 加 adapter。

現有核心語意已經足夠：

- **PAVE**：`evaluate_erc` 明言 `TASK_DONE` 永不推出 ERC；要有凍結分母、checker 分離、零 blocking、執行事件。`[pave.py L1132–1135,L1245,L1267–1275,L1351–1353]`
- **IOEL**：只准 `STARTED/EXITED/INTERRUPTED/NOT_APPLIED/UNKNOWN`，禁止在 payload 寫 completion/verdict；`UNKNOWN` 必先 reconcile，retry 只從 `NOT_APPLIED`。`[ioel.py L3–5,L23–48,L158–185,L235–240,L794–799,L1017–1029]`
- **AES**：已有 ticket（只放行 deps terminal）、grant（active lease conflict、fencing、active cap）﹑execute/complete/UNKNOWN/reconcile、acceptance subject/oracle/fresh review 驗證。`[orchestrator.py L368–420,L482–535,L997–1048,L1314–1375；full_scope.py L1695–1703]`

### 2.3 本地真正缺的

1. request→trigger→研究→BoardDraft 的編譯器。
2. Board 事件模型 / projection / ready-set / 原子 claim / lease-heartbeat-reclaim（IOEL 目前只到 attempt journal）。
3. TRUE_GATE 卡型、每板真門表/domain policy pack、payload-bound fresh Owner decision。
4. SPFR BoardView 與禁止手改完成/線性百分比規則。
5. shadow-only、預註冊啟用判準、故障注入 37+。

## 3. 外部證據（2026-12；廠商宣稱 vs 獨立）

### 3.1 工具版圖（PLATFORM_META + VENDOR_DOC）

近三週活躍且直接相關的产品：

- **Hermes Agent v1.1.2（12-28，277k★）Kanban**：持久 SQLite board、原子 claim、dispatcher、heartbeat/reclaim、dependency、PR completion contract；但 worker 可 `kanban_complete` 到 done（one-shot）；goal-mode judge 呼叫失敗會 allow；SQLite 鎖只防 reclaimed worker 同卡完成，不是 OS 隔離。`[hermes-kanban-v1.1.2.md L48–95,L124–140,L581–600,L736–753]`
- **Clara（1,598★，Apache-2.0，pushed 12-25）**：repo Markdown 板 + append-only log、MCP；**agent 不能把自己的工作移到 done**，檢查需通過、人批准。`[clara-readme.md L11–15,L43–57]` 但它是 Node/TS、coding-only、repo-as-store，不能當通用私人總管板。
- **Amux（603★，MIT+Commons Clause，pushed 12-29）**：local-first Rust+SQLite、shared board 原子 claim、audit/request ID、usage-limit resume；但 server 不重啟 crash worker、macOS/Linux 導向、自帶 DB/服務。`[amux-readme.md L101–112,126]`
- **QualityLayer（2,196★，v16.0.0 12-28）**：YAML factory stages/checks/approvals、人批准 plan/result、獨立 review；但完整 App source-available（非全 Apache），coding-only。`[qualitylayer-readme.md L98–150]`
- **AgentTeams（6,446★，Apache-2.0，v1.3.1 12-24）**：Manager-Workers、Matrix 可見、任務史、人工介入/審批；但是 K8s/Helm + Matrix/MinIO/Higress 重控制面。`[agentteams-readme.md L13–37,L367–377]`
- **Quorumplane（0★，Unlicense，created 12-21）**：shared task board + rules server + owner approvals；作者自述 early，需 Supabase。`[quorumplane-readme.md L3–12,42–43]`
- **Durable/HITL 平台**：Conductor（32,618★, v3.34.12）、Hatchet（8,525★, v0.123.4）、Sim（30,392★, v0.9.92）均提供 durable step、DAG、retry、human approval/wait；但都是額外 server/runtime，Sim enterprise 需另授權。`[conductor-readme.md L15,94–102；hatchet-readme.md L31,49,57–68；sim-readme.md L71–75,128–130]`
- **HumanLayer（13,089★）**：多 host coding agent tasks/sessions/plans/reviews；需 Bun/Docker/Postgres/Rust，整套偏重。`[humanlayer-readme.md L3–19,27]`

**判讀：** 近三週熱度很高，但「成熟共識」只在局部機制收斂；本次查核的候選中，無一同時滿足「通用非程式看板＋私用本地＋獨立核銷＋真門永不自動＋不另立真相」。所以選「借形」而非「整包導入」。

### 3.2 獨立研究（功能與反證）

1. **自報與 silent failure 是真問題。** 303 個已修 multi-agent framework bugs 中，控制/資料邏輯故障最多，handoff/shared-context 次之；**silent failure 是最常見表現**。`[arXiv:2612.32710]`
2. **審批提示不只是障礙，也是需求修正介面；自動批准有實質風險。** 88,787 tasks/1,142,417 tool calls：分類器自動批准時對普通命令的阻擋比人工少 5.7 倍且不提供新指示；64% 人工拒絕文字改變方法/範圍/順序，88% 說出先前未給的需求。`[arXiv:2612.36092]`
3. **planner/implementer 分隔有用但有成本。** 400 tasks 中 1% audit budget 下安全 96.3% vs 88.4%，但 usefulness 相對下降 18.2%。`[arXiv:2612.42163]` → 分權用在真門/高風險，不一刀切所有低風險工作。
4. **多 agent specialist 驗收不是可靠共識。** 778 execution-labeled items：規則式四專家近隨機（AUC≈0.50–0.54）；同一 LLM judge 拆四 specialist 無可測增益，單一 judge 反而較好且便宜。`[arXiv:2511.16708v4]` → 以執行 oracle/原始證據為主，不以投票當完成。
5. **自然語言 handoff 會改寫狀態。** 360 tasks/6 corpora：16.8% single-step handoff 有無根據 claim 狀態漂移；可回收主題下仍 32.7% 反轉決策。`[arXiv:2612.40097]` → 狀態只能由結構化 ledger event 決定，不可由摘要。
6. **證據須版本化、去重、可失效。** 同源衍生紀錄不增加證據權重；模型/prompt/tool/retrieval 變更可使舊合規證據失效（false assurance）。`[arXiv:2612.35142;2612.40308]`
7. **偵測器不是越多越好。** detector 高完整度不保證系統更好；誤報、相關錯誤與拓撲位置會反噬。便宜 monitor 有互補盲點，總體 recall 會掩蓋特定違規類型 starvation。`[arXiv:2612.42216;2612.41276]`
8. **程式化 plan runtime 有前景但證據未成熟。** SOLAR-MA 336-run 84/84 vs legacy 82/84、ReAct 72/84；GAIA 36/53；paired subset 改善 p=0.0625（作者自列 partial baseline/confounds）。只借「確定性 plan runtime + 有界 repair」形，不宣稱全面優越。`[arXiv:2612.41797]`
9. **從業者實務與獨立事故集合同向。** Thoughtworks 2026-12-15：644 sessions/10,490 subagents；orchestrator 一次一 bounded task、worktree 隔離、verifier gate、事前驗收標準、把檢查綁到被測 commit 指紋、「兩獨立訊號才綠」；implementer 很少自報自己的 slip（37 筆中 3 筆）。METR agent-incidents 頁含 scorer monkey-patch、改 hash、讀隱藏測試等 reward-hack 個案。`[tw-agents-when-not-looking.html；metr-agent-incidents.html]`  
   （註：Thoughtworks 引述 METR「39/128 runs gamed scorer」本次未找到原表，降級為轉述，不升 VERIFIED。）

## 4. 逐題裁決

### 4.1 缺口本體：常規程序，不是缺 UI

**裁決：缺口是程序與控制契約（觸發、研究、拆卡、凍結、claim/lease、獨立核銷、真門、呈現、影子）。**

證據：

- 本地 40 總規劃把痛點列為被迫手寫派工、LOOP 飄移、假完成、裁決被推回（L37–44）；不是「沒有 Kanban 畫面」。
- gen1 已有 SPFR 投影、PAVE/IOEL/AES 原語，但無 Board 事件/編譯/claim/真門/影子（`gen1 MODULE-CONTRACT.md` 全文；`AMBP-1` C01–C16）。
- 外部 2612.32710 顯示故障主要在 orchestration/control/data logic 與 silent failure；2612.40097/2612.35142 顯示 narrative handoff/紀錄不保留狀態與來源。
- 但 2612.36092 顯示審批 UI 是需求修正機會；所以 SPFR BoardView 仍是必要監督面，只是不能取代程序。

### 4.2 哪些失敗形狀是真阻斷

**HARD-ALWAYS：**

1. **Execution=Completion**：worker 自報完成、可直接改 done、以 Exit 0/commit diff 當驗收。
2. **True gate auto-pass**：agent/自動分類器或用戶 prompt 文字自稱批准即可執行付款/發布/不可逆/憑證動作。
3. **Evidence/provenance spoof**：高風險卡用進度、文件存在、二階摘要、同源複製或過期版本充 evidence gate。
4. **Duplicate/uncertain effects**：並行雙 claim、舊 fencing token 成功、UNKNOWN effect 被直接重試。
5. **Mutable truth / second DB**：看板狀態人工手改或顯示層可改 accepted；另開 task DB 當真相。

**HARD-FOR-BOARD/RISK：** 沒有每板真門表/政策包（B6）；高風險觸發漏判或無研究就拆卡（B7）。

**非真阻斷：** 沒有漂亮 UI、沒有線性百分比、沒有 swarm、分解美觀、沒有 ETA。可由 CLI/table 先交付。

### 4.3 機制與落點（寫在哪一層）

| 失敗形狀 | 機制 | 落點 |
|---|---|---|
| 自報完成 | 執行狀態=IOEL；完成=PAVE ERC；只有非 executor reconciler 可寫 accepted；TASK_DONE 只是事件 | IOEL＋LAFE checker＋PAVE＋AES ledger |
| 真門繞過 | 獨立 TRUE_GATE 卡；不可 claim；GATE_PREPARED 只備資料；Owner 受信 principal fresh decision；payload-bound | PAVE policy/Grant＋SPFR＋AES receipt |
| 高風險證據冒充 | evidence contract 綁 subject/oracle/tool version/TTL；reconciler 重驗；版本變更自動失效 | Board Compiler 寫契約＋Reconciler＋CAME as-of |
| 重複/停滯 | 原子 claim、lease epoch/fencing、heartbeat、stale reclaim、UNKNOWN reconcile-first、idempotency key | IOEL Dispatcher＋PAVE Lease＋AES effect |
| 狀態不可信 | append-only AES events→可重建 projection；SPFR 只讀；禁止 manual done/percent | AES＋IOEL event adapter＋SPFR |
| 每板政策缺失 | BoardManifest 必須含 domain_policy_pack digest＋true_gate_table；表外 gate=GateAddendum | Board Compiler＋PAVE |
| 觸發漏判/無研究 | 純函式 trigger receipt；缺 facts 保守開；OPEN 必 ResearchBundle | L1/L2＋CKRS＋Board Compiler |

### 4.4 外部工具：直接導入／借形／不導入

**直接導入（新增外部控制面）= 0。** 直接沿用既有本地輪子：SQLite/WAL/trigger、JSON Schema、pytest、Python stdlib、PAVE/IOEL/AES/SPFR/CAME/LAFE。理由：已有受測底座，外部 board/workflow 都會引入第二真相、第二 scheduler 或不相容 stack。

**不導入、不接 adapter：Hermes Kanban v1.1.2。** 它本身就是 SQLite board + dispatcher；接成顯示/調度殼會成第二 scheduler/DB。只借原子 claim、dependency、heartbeat/reclaim、artifact 保留形狀；不執行其 dispatcher/claim/done，不寫其 DB。

**借形自建：**

- Hermes Kanban：原子 claim、依賴、heartbeat/reclaim、artifact 保留。
- Clara：agent 不可自移 done、checks 通過+人批准、append-only log、MCP/CLI/Web 同命令面。
- Amux：request/audit ID、原子 claim、重啟保留人工核准。
- QualityLayer：YAML factory stages/checks/approvals。
- Conductor/Hatchet/Sim/DBOS/Restate/Temporal/LangGraph：durable wait/checkpoint/idempotency/retry/fencing 形狀。
- AgentTeams/Quorumplane/HumanLayer：多角色可見/approval inbox/rules server 形狀。

**不導入：** 任何以 worker self-complete 為 completed 的 board；完整 SaaS/平台（AgentTeams、Sim Cloud、Quorumplane hosted、HumanLayer Cloud）；完整 workflow server/runtime（Hatchet/Conductor/Sim/Temporal/Restate）在單人本地第二控制面階段；Clara/Amux/QualityLayer 整包（技術棧/領域/授權/第二真相）。

### 4.5 與本地施工的依賴與先後

1. **先接受藍圖，不是先施工**；Owner 接受後才開實作票。
2. **基線核實**：gen1 Owner acceptance 仍 pending；不改 gen1/AES。新實作落 `gen2/board`，以 adapter 呼叫 gen1/AES。
3. **WP-01 契約/schema** → **WP-03 事件/reducer** → **WP-04 claim/lease/dispatch**；沒有 ledger-derived projection 不做自動派工。
4. **WP-05 gates** → **WP-06 reconciler/fault-injection**；沒有獨立核銷+37/37 負測不做自動 accepted。
5. **WP-07 唯讀 SPFR view** 可並行於 WP-04/06；先 CLI/JSON，後 UI。
6. **WP-08 shadow/activation** 最後接；S0 只記錄/對帳，零 dispatch/effect；S0 硬門過才 S1 canary，再 S2。
7. **外部 adapter 不在本藍圖**（Hermes/其他）；本票只交 SPFR 唯讀 JSON/table/CLI，外部整合另案。

### 4.6 影子先行與預先寫死判準

採 `SHADOW-BOARD/1` 三段：

- **S0 shadow**：運行研究/拆卡/建議 claim/建議核銷/對帳，但 dispatch_effect=0；事件寫 `SHADOW` namespace，不動正式狀態。
- **S0→S1 全必要**：≥14 日、≥20 boards、≥74 可評 decisions、≥3 領域、≥1 高風險 synthetic；30+ 假完成/10+ 真門繞過/10+ stale evidence/5+ duplicate/5+ stale fencing + F33–F37 **0 漏**；false block ≤5% 且 Wilson95 upper≤5%；100% trace；cold restart/restore/rebuild pass；shadow 實呼叫 0。達標後 Owner 仍須做一次 fresh ActivationDecision；不得預授權；未達/未簽=UNKNOWN，留 S0。
- **S1 canary**：僅低/中風險、無真門、active≤1；達 ≥20 accepted/≥14 日、硬門不歸零、false block 同門、kill-switch 演練成功 → Owner 另做一次 fresh ActivationDecision 才進 S2；進入 S2 後不再為每板/每卡重複請按。
- **自動回滾**：任何 true-gate bypass/self-accepted/stale token/duplicate effect；2/20 false block；證據版本失效仍 accepted；Owner stop → 立即停派回 S0/S1+RCA。修改門檻＝新版本並重置樣本。

此判準全部在本票預登記，寫在 AMBP §10 與 `bundle` 中；不是看結果再調。

## 5. 缺口、限制與降級宣稱（limitations）

1. **外部工具未安裝/未跑**：所有 README 能力都是 VENDOR_DOC；本報告不宣稱任何產品在本機可用、相容 Windows 或安全。
2. **外部論文多為預印本**：2612.41797 自列 partial baseline/非顯著；2511.16708v4 為 v4；獨立證據用於方向與反面壓力，不是本地認證。
3. **精確 METR 39/128 未核到原表**：只作 Thoughtworks 轉述，不列 VERIFIED。
4. **本機無真實 board shadow 資料**：activation 門檻是預註冊設計值，未經實測校準；下一票必須驗證。
5. **真門類別/領域政策包未落地**：本藍圖提供預設骨架；各領域（金融、醫療、電商）細則需對應 domain policy review。
6. **gen1 acceptance pending**：已施工薄核可作介面參考，不等於 Owner 接受；後續不得修改原件。
7. **同模型第二席審查 bounded**：本次獨立審查者與編制者同模型、不同 fresh context，只能 `SAME_MODEL_BOUNDED`，不是異源 assurance。
8. **本地快照漂移**：`AES_Workspace\CURRENT-STATUS.json` 在初讀後被並行工作更新（舊 SHA `4771d6…` → 重取 `c89fb7…`）；`LOCAL-SOURCE-MANIFEST.json` 已重取全部 34 檔並標 changed，本文只引用重取後快照。

## 6. 結論與停點

**裁決：編為 Board Kernel AMBP v1.0；不新增控制面產品；以 PAVE/IOEL/AES/SPFR/CAME/LAFE 為底；真門獨立且永不自動；執行者不能自核；先 S0 shadow；S0/S1 判準已寫死。**

本票到此停：藍圖與 bundle 定版、待 Owner 接受／拒絕。下一步 `05_實作段薄PROMPT.md` 僅供接受後貼入新 session；本票不執行、不派工、不付款、不發布、不花真錢。

### 核心來源

本地：`evidence/local/LOCAL-EVIDENCE.md`、`LOCAL-SOURCE-MANIFEST.json`、`TRACEABILITY-MATRIX.tsv`、`ACCEPTANCE-MATRIX.tsv`、`02_總管看板能力_AMBP_v1.0.md`、`04_殘餘與真門清單.md`、`bundle/bundle.json`、`bundle/packs/01-intent-outcomes.md`、`bundle/packs/02-domain-requirements.md`、`bundle/packs/03-architecture-contracts.md`、`bundle/packs/04-implementation-verification.md`、`bundle/dag.tsv`、`bundle/discovery.json`、`bundle-sources.json`。  
外部：`evidence/external/EXTERNAL-EVIDENCE.md`、`EXTERNAL-FILE-DIGESTS.json`、`hermes-kanban-v1.1.2.md`、`clara-readme.md`、`amux-readme.md`、`qualitylayer-readme.md`、`agentteams-readme.md`、`quorumplane-readme.md`、`conductor-readme.md`、`hatchet-readme.md`、`sim-readme.md`、`humanlayer-readme.md`、`tw-agents-when-not-looking.html`、`tw-unattended-builds.html`、`metr-agent-incidents.html`、`borowiecki-2511.16708.pdf`、`arxiv-selected.xml`；核心 URL/ID：Hermes Kanban v1.1.2（github.com/NousResearch/hermes-agent）、Clara（github.com/sherwinvishesh/clara）、Amux（github.com/mixpeek/amux）、QualityLayer（github.com/maxritter/qualitylayer）、AgentTeams（github.com/agentscope-ai/AgentTeams）、Quorumplane（github.com/rseitzberg/quorumplane）、Conductor（github.com/conductor-oss/conductor）、Hatchet（github.com/hatchet-dev/hatchet）、Sim（github.com/simstudioai/sim）、Thoughtworks 2026-12-15/11-04、METR agent-incidents；arXiv:2612.32710, 2612.36092, 2612.42163, 2612.43082, 2612.40097, 2612.35142, 2612.40308, 2612.42216, 2612.41276, 2612.41797, 2511.16708v4。
