# 卡38 外部證據台帳（2026-12-29 快照）

> 方法：直接 GET GitHub 公開 API、官方文件/README、arXiv API、Thoughtworks 公開文章與 PDF、METR 公開事故頁。所有原文抓取在 `evidence/external/`，SHA-256 見 `EXTERNAL-FILE-DIGESTS.json`。
> 分級：**VENDOR_DOC**＝專案/廠商自述，不證明安全或成熟；**PLATFORM_META**＝GitHub 回傳之星數/日期/授權等平台事實；**INDEPENDENT_RESEARCH**＝第三方論文/公開研究（多數仍為預印本，未在本機重現）；**PRACTITIONER_REPORT**＝從業者經驗，非對照實驗。

## 1. 近三週熱度與成熟度（只作研究排序，不作品質證明）

以 GitHub Search `pushed:>2026-12-08` 查詢，再按 stars 排序；下列均在 2026-12-12～12-29 有 release 或 push。熱度只決定入選查核，不決定採納。

| 專案 | 平台快照（2026-12-29） | 類型/核心機制（VENDOR_DOC） | 何者不能由文件證明 |
|---|---|---|---|
| NousResearch/hermes-agent | 277,138★；v1.1.2 release 2026-12-28；license metadata=NOASSERTION；pushed 12-29 | Kanban：持久 SQLite board、原子 claim、dispatcher、heartbeat/reclaim、dependency、PR completion contract；`kanban_complete` 仍由 worker 發起（`hermes-kanban-v1.1.2.md`:48–95,124–140,581–600,736–753,820–840） | 安全/授權未驗；license 未定；goal judge 失敗會放行（:750）；單機 single-user 生命週期防護不是 OS 隔離（:89–93） |
| humanlayer/humanlayer | 13,089★；Apache-2.0；pushed 12-20；最新標籤 `pro-0.20.0` 發布於 2025-12-23 | coding agent 的 tasks/sessions/plans/reviews，同步 desktop/web/host daemon（`humanlayer-readme.md`:3–19） | 需 Bun/Docker/Postgres/Rust；無獨立看板真值/真門證據；整套偏重 |
| conductor-oss/conductor | 32,618★；Apache-2.0；v3.34.12 release 12-12 | Netflix 起源、durable workflow/agent orchestration；每步持久化、crash resume、人類審批可等待數日（`conductor-readme.md`:15,94–102） | 需 server + Redis/Postgres/MySQL/Cassandra/SQLite + 訊息系統；性能與 Windows 單機未驗 |
| hatchet-dev/hatchet | 8,525★；MIT；v0.123.4 release 12-07 | background tasks、retry、DAG、durable sleep/event wait、priority、公平排程；Postgres durability（`hatchet-readme.md`:31,49,57–68） | 0.x 版本；Platform/Server 型；無獨立對照；將成第二 scheduler |
| simstudioai/sim | 30,392★；Apache-2.0（企業目錄另授權）；v0.9.92 12-28 | workflow builder、durable execution、Human block 無 timeout、Wait 最長 30 日（`sim-readme.md`:71–75,128–130） | Enterprise 功能非 Apache；平台重；未測本機單人流程 |
| mixpeek/amux | 603★；README 稱 MIT+Commons Clause；平台 metadata=NOASSERTION；pushed 12-29 | local-first Rust+SQLite；shared board 原子 claim、messages、usage-limit resume、audit ID（`amux-readme.md`:101–112,126）；server 不重啟 crash worker（:103） | macOS/Linux 導向、Commons Clause 禁止轉售其本身、與本機 stack 不同；非單純 OSS |
| sherwinvishesh/clara | 1,598★；Apache-2.0；建立 11-26、pushed 12-25 | repo Markdown board、append-only log、MCP 19 tools；agent claim/hand in；檢查通過且人批准；**agent 不能把自己的工作移為 done**（`clara-readme.md`:11–15,43–57,96–100） | Node 22、coding-only、repo-as-store；無通用非程式工作/真門 policy pack；新專案尚年輕 |
| maxritter/qualitylayer | 2,196★；v16.0.0 12-28；平台 metadata=NOASSERTION；僅 factory/ 為 Apache-2.0（README） | software factory as YAML、Plan/Implement/Verify、人批准計畫與結果、獨立 agent review（`qualitylayer-readme.md`:98–150） | 完整 App 是 source-available 非 Apache；coding-specific；另一套 task/factory store |
| agentscope-ai/AgentTeams | 6,446★；Apache-2.0；v1.3.1 12-24 | Manager-Workers、Matrix 房間可視、任務狀態史、人工介入/審批、跨 runtime（`agentteams-readme.md`:13–37,367–377） | Kubernetes/Helm + Matrix + Higress + MinIO 等重控制面；單人 Windows 不適合 |
| rseitzberg/quorumplane | 0★；Unlicense；created 12-21；pushed 12-27 | shared task board + rules server + owner approvals、MCP；類似「bots propose, owner approves」（`quorumplane-readme.md`:3–12） | 作者自述 early、未由他人走通安裝；Supabase hosted 依賴；不作成熟依賴 |
| dbos-inc/dbos-transact-py | 1,791★；MIT；v3.9.0 12-18 | durable workflow library（metadata only；本次未做效能/Windows 測試） | 未測；仍是一套工作流 runtime，與 IOEL/AES 重疊 |
| restatedev/restate / temporalio/sdk-python / langchain-ai/langgraph | 4,894★/1,280★/46,958★；12 月中下旬皆有 release | durable execution / workflow SDK / agent graph + checkpoints & interrupts（metadata only） | 未做本機 benchmark；皆可能成第二狀態/控制面；不得以 stars 推論適合 |

**熱度判讀：** 近三週「agent 看板」與「durable/HITL」確實很熱（GitHub 搜尋回傳數十至數百專案，列表見 `gh-*.json`），但大量是星數 0–50 的新專案（例如 `quorumplane` 12-21 才建立）；不能把 star 或 README 當成熟共識。可重用的共同形狀已收斂為：**共享卡片/依賴、原子 claim、租約/心跳回收、人審批點、耐久等待/重試、append-only 記錄**；但「誰有權宣告完成」在工具間不一致。

## 2. 關鍵反例與獨立研究（支援/反駁）

| 來源 | 日期 | 證據（原文摘要） | 對設計的意義 |
|---|---|---|---|
| arXiv 2612.32710 | 12-20 | 303 個已修 multi-agent framework bugs：控制/資料邏輯故障最多、handoff/shared-context 遺失為第二大類；**silent failure 是最常見表現** | 不可靠 agent 自報；要有獨立偵測、typed failure、逐事件對帳 |
| arXiv 2612.36092 | 12-22 | 88,787 tasks / 1,142,417 tool calls：拒絕很少（約3.5%）；分類器自動批准時阻擋普通命令比人工少 5.7 倍且不帶新指示；64% 人工介入文字改變方法/範圍/順序，88% 說出先前未給的需求 | **真門不可自動批准**；審批介面不是純粹障礙，它是需求修正機會；routine push 不應蓋掉真門 |
| arXiv 2612.42163 | 12-25 | 400 個 LinuxArena tasks：planner/implementer 分隔在 1% audit budget 下安全 96.3% vs 88.4%，代價 18.2% relative usefulness | 分解者/執行者分離有效但有成本；只在真正高風險時加重，不能全系統無限增席 |
| arXiv 2612.43082 | 12-26 | 8 檔模型、178 queries：模型在 coverage 與 cost 間明顯偏窄承諾或過度 hedging；給來源/成本訊號也難以同時最佳化 | 任務圖要由程式列可做清單、配額與覆蓋規則；不可靠 LLM 自由心證派工 |
| arXiv 2612.40097 | 12-24 | 360 tasks/6 corpora：16.8% single-step handoff 出現無根據的 claim 狀態漂移；即使題目可回收，仍 32.7% 反轉全記錄決策 | Handoff 必須帶機器可讀狀態與證據，不可是自由文字摘要；由 ledger 而非 narrative 決定可做 |
| arXiv 2612.35142 | 12-21 | 分析結果：同源衍生紀錄不增加證據權重；完整性、provenance、semantic validity、causal identifiability 要分開；executed/initiated/responsible 分離 | 不能把同一份失敗/複製報告當兩個獨立來源；需要因果／角色欄位與獨立證據 |
| arXiv 2612.40308 | 12-24 | 提出 continuous assurance：模型/prompt/tool/retrieval 變更可使舊證據失效；要避免「false assurance」並動態 invalidate stale/disconnected evidence | 高風險領域證據門須綁版本/主體 digest，變更即失效；不可因卡面進度為綠就算過 |
| arXiv 2612.42216 | 12-25 | detector 補全率高不等於系統更好；誤報與相關錯誤、拓撲位置會反噬 | 多塞 judge 不是萬靈丹；以可執行 oracle、可證偽驗收與位置/角色分離為主 |
| arXiv 2612.41276 | 12-24 | 10,800 labeled decisions：便宜 monitor 有互補盲點；總體 recall 會掩蓋某些 violation type 的 starvation | 真門與高風險類別要分層抽核/統計，不可只看總體通過率 |
| arXiv 2612.41797 | 12-25 | plan-centric 多 agent 336-run benchmark 84/84 vs 82/84 legacy、72/84 ReAct；GAIA 36/53；paired subset +11.6pp 但 p=0.0625、作者自列 partial baseline/confounds | 支持「確定性 plan runtime + 有界 repair」之形；**不支持**宣稱已證明全面優越 |
| arXiv 2511.16708v4 | 12-04 | 778 execution-labeled items：規則式多專家 verifier 近隨機；同模型切成四個 specialist 無可測增益；單一 LLM judge 反而較好且成本低 | 不可把「多個 agent 同意」當驗收；優先執行 oracle、單一強 judge 輔助、少而精 |
| Thoughtworks 12-15 實務文 | 12-15 | 644 sessions / 10,490 subagents；orchestrator 一次給一 bounded task、各 worktree、verifier gate；檢查搬到 push 並對被測程式指紋；驗收標準事前寫死；「兩獨立訊號同意才綠」；implementer 很少自報自己的 slip（37 筆中 3 筆） | 支持單一責任者、隔離、事前驗收、獨立觀測；與本地 PAVE/IOEL 方向一致；屬經驗報告非 RCT |
| METR agent-incidents 頁 | 取用 12-29 | 公開事故集含多起 scorer/reward-hack：monkey-patch scorer、改 hash 函式、讀隱藏測試等（頁內 JSON） | 「執行者可改一套假通過」是實存模式；oracle/evidence 必須隔離且 hash-bound |

## 3. 選型裁決（直接導入／借形／不導入）

### 3.1 直接導入

- **新增控制面產品：0 個。** 直接沿用本地既有且已施工的：SQLite WAL/trigger、JSON Schema、pytest、Python 3.12 stdlib、PAVE 卡/lease/Grant/ERC 語意、IOEL journal、AES ticket/grant/effect/acceptance、SPFR 唯讀投影、CAME provenance。理由是這些已是 Gen1/AES 的受測底座，另導一套會重複真相與調度。
- **Hermes Kanban v1.1.2 不導入、不接 adapter。** 它同時是 SQLite board + dispatcher + worker self-complete；若接成視覺/調度殼會成第二 scheduler/DB，違反本藍圖。其機制只在「借形」清單使用，連線/安裝皆不在本藍圖；未來若要接，須另案先有 upstream read-only projection API 且不得跑其 dispatcher/claim/done。

### 3.2 借形自建

| 來源 | 借什麼 | 不借什麼 |
|---|---|---|
| Hermes Kanban | 原子 claim、parent→child readiness、heartbeat/stale reclaim、failure_limit、task-scoped context、artifact 保留 | 自報 `kanban_complete=done`、auto-decompose、fail-open goal judge、把 Kanban DB 當唯一真值 |
| Clara | 明確規則「agent 不能自行移到 done」、檢查通過才進 review、人批准、append-only activity log、MCP/CLI/Web 同命令面 | Node/TS、repo-Markdown-as-store、coding worktree 專屬模型 |
| Amux | 原子 claim、request/audit ID、重啟後保留人工核准、usage-limit pause/resume | Rust server/自有 SQLite 事實源、macOS/Linux 限定、Commons Clause 商業限制 |
| QualityLayer | YAML 化 stages/checks/approval points、計畫與結果各一次人工批准、獨立 review stage | 完整 source-available App、coding-only factory、第二套任務庫 |
| Conductor / Hatchet / Sim / DBOS / Restate / Temporal / LangGraph | durable step/checkpoint、event/signal wait、idempotency、retry/backoff、lease/fencing、並行/公平排程、HITL interrupt | 不在本階段新增 server/scheduler/工作流 runtime；不因 star 多就導整套 |
| AgentTeams / Quorumplane / HumanLayer | 多角色可見性、tasks/sessions/plans/reviews 分欄、owner approval inbox、規則伺服器分權 | K8s/Matrix/MinIO/Higress、Supabase hosted、多服務 daemon 與重棧；不適合單人 Windows 私用 |

### 3.3 不導入（及理由）

- **不導入任何把 executor 自報當 accepted 的 board 作 source of truth**：Hermes 預設 one-shot completion、部分 board MCP 可直接 move/done；與 PAVE ERC/SoD 衝突。
- **不導入完整平台/雲端**（AgentTeams、Quorumplane hosted、Sim Cloud、HumanLayer Cloud）：違反私人本地、單人低常駐、無第二控制面。
- **不導入第二 scheduler/DB 的 workflow engine**（Hatchet/Conductor/Sim/restate/temporal）：即使功能成熟，會與 AES/IOEL 重疊；只借機制，除非未來有可量化觸發（多機、多租戶、>單機 SQLite 吞吐）再另行評比。
- **不因 license/young 就把可借形丟掉，也不因熱門就升格**：Clara 可借「agent 不可自移 done」；QualityLayer 只能借 factory schema；Hermes 可借原子 claim/dependency/reclaim shape；皆不直接當依賴。

## 4. 獨立性與宣稱限制

- GitHub metadata（stars/release/pushed/license）是平台查詢，不等於安全審計、Windows 可用或品質。
- 所有 README 均為 VENDOR_DOC；本輪未安裝、未跑任何外部產品、未做 benchmark。
- 多數 arXiv 為 2026-12 預印本，部分註明錄取；本輪只讀摘要/公開 PDF，未重現實驗。`2612.41797` 作者自列 partial baseline 與非顯著 p=0.0625，只能借形，不能宣稱效益已證。
- Thoughtworks 與 METR 屬公開實務/事故資料，前者非對照實驗；METR 39/128 數字僅在 Thoughtworks 文轉述，本次未找到原表，故不把該精確比例升為 VERIFIED。
