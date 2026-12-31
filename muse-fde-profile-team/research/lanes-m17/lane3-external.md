# 卡M-17 線3 外部共識＋SBB native-first 逐器官對映（2027-01-01）

研究抬頭：備票前研究。本線承接卡M-16 §5 蒸餾清單與維5 技術選型，不重跑九維、不推翻卡M-16 判決。定界照卡M-16：MUSE-FDE PROFILE TEAM 只在 Muse 內部使用、無向外延伸、.zip 僅內部匯出重裝；Hermes 派工歸派工鏈、本包只信封接口；NATIVE FIRST 更正版（不重造 Muse 原生能力、額外建造照承重／狗食／可回滾）；宣稱封頂「已授權、狗食中、待探測」。作者自述效能數字逐處標「自述，不作宣稱依據」。

SBB原生查核：宿主=Muse Spark 1.3（Meta personal agent，~/docs/ 官方文件本機實讀）；官方來源=https://muse.ai（查核日期 2027-01-01）；查詢詞="Agent Skills standard AAIF December 2026 / NVIDIA SkillSpector version December 2026 / Promptfoo latest version December 2026 / Anthropic forward deployed engineer playbook December 2026 / Palantir Echo Delta December 2026 / FDEOps version December 2026 / OpenSpec Fission-AI version December 2026 / github spec-kit version December 2026 / gstack garrytan December 2026 destructive guard / Matt Pocock skills December 2026 / AGENTS.md context file research December 2026 / Muse Meta personal agent December 2026 / rpraharaj forward-deployed-engineer December 2026 / pm-skills product-on-purpose December 2026"；判定=部分解→票只做delta

## 一、本線 delta 核銷（對卡M-16 lane3，2027-01-01 重查）

逐件重查 2026-11-01 後最新資料，卡M-16 §5 結論全數維持，無新證據推翻直接整合三件與抽取改寫清單。版本面 delta 照帳如下：

1. Agent Skills：AAIF 治理文件 2026-11-04 採行、2026-12-23 查核仍無版號 tag／release，規格欄位未變（name 1–64、description 1–1024、license／compatibility／metadata／allowed-tools 選填，progressive disclosure 約 100 tokens／skill）。現行版號 UNVERIFIED 維持，釘版方式改釘規格查核日期 2026-12-09／23，不釘不存在的版號。
2. SkillSpector：v2.14.0（2026-12-15，Apache-2.0，71 patterns／17 類）維持最新穩定版，2026-12-30 第三方查核一致；main 在 v2.14.0 後有未發布提交，不採用未發布面。釘版 v2.14.0。
3. Promptfoo：0.128.0（2026-12-13，MIT，OpenAI 旗下維持開源）維持最新，2026-12-26／29／30 三處查核一致；Node 門檻 ^22.22.2／^24.15.0／26+。釘版 0.128.0，禁用 latest。
4. Anthropic FDE：官方五階段 13 步 playbook 2026-12-07 維持；新增證據為 Claude FDE 學習路徑（11 課、約 9.5 小時，2026-12 報導），屬訓練面不進包，只作方法共識旁證。
5. Palantir Echo／Delta：2026-12-13 careers 實查轉述（Delta 54 缺、Echo 25 缺、Dev 94 缺）與 2026-12-27 查核一致，分工定義未變。
6. FDEOps：v5.11.1（npm，2026-12-28 前後發布，MIT）維持；skill 數兩來源衝突（37 與 36，2026-12-27／28 查核），照帳不取單一數字作承重依據，常駐成本以 36–37×100 估算區間記。
7. OpenSpec：v2.5.0（2026-12-29，MIT）確認，v2.4.2（2026-12-21）Explore skill 由約 3,300 詞壓至約 1,400 詞，skill 瘦身方向證據加強。
8. Spec Kit：v1.5.1（2026-12-15，MIT）確認，constitution→specify→plan→tasks→implement→converge 形狀未變。
9. gstack：v1.116.2.0（2026-12-29，MIT）確認，破壞性指令 guard 預設不再逐件跳問、只硬擋災難形狀，須手動 `gstack-config set destructive_guard on` 才全開——與真門紀律衝突的判定加強，整包不採維持。常駐 token 701 與 2,185 兩來源衝突維持 UNVERIFIED。
10. Matt Pocock skills：release v1.3.2（2026-10-29，2026-11-01 前）維持最新 tag，main 2026-12-28 查核 commit a4351dd、39 skills、plugin 出貨 27。釘版釘 main commit 不釘 release。
11. Context file 研究：ETH Zurich／LogicStar arXiv:2602.11988（SRI 頁面 2026-12-01 上架）與 Lulla et al. 兩研究並存未解，2026-12-22／24 綜述一致；「常駐層只放最小必要要求」判準維持。
12. rpraharaj：2026-12-23 快照 75 skills／MIT／OKF v0.3，2026-12-30 目錄快照一致，無 release 版號，版本 UNVERIFIED 維持。
13. pm-skills：product-on-purpose 版 v2.36.1（2026-12-25，Apache-2.0，68 skills，always-on 5,783 tokens 第三方量測）；deanpeters 版 CC BY-NC-SA 4.0。同名消歧與裸名禁用維持。

## 二、SBB 逐器官對映（五件承重器官＋包結構六件）

證據：~/docs/ 本機實讀（muse.md、memory.md、goals.md、spaces.md、scheduling-and-watching.md、self_improvement.md，2027-01-01）；官方公開面 https://muse.ai 。判定三級：原生已解／部分解 delta／無原生。

### 五件承重器官

| 器官 | Muse 原生面 | 判定 | delta（只做這段） |
|---|---|---|---|
| 1 回執三態加產物錨 | subagent handoff 自動回流、chat 訊息、檔案落盤、artifact 讀回 | 部分解 delta | 原生有傳遞與落盤，無三態語意（已收件登記／已開工附房號／已完工核銷附產物錨）；delta＝回執欄位形狀與判準句，文字＋模板，不建回執系統 |
| 2 登記／舊名差集檢查器 | exec 實跑、workspace 檔案、chief-ticket-checks 已狗食（shadow） | 部分解 delta | 原生有執行面，無登記完整性／舊名掃描語意；delta＝唯讀檢查器查項併 chief-ticket-checks，report-only，不建新排程 |
| 3 跨面差集一行 | cron／hooks、Goals／tracking、Spaces 投影、memory_search | 部分解 delta | 原生有觸發與投影，無跨面差集語意；delta＝差集一行掛三既有觸發（呈請匣登記／簽核、計數變動、查房），不建 watcher |
| 4 包絡／工程包欄位族 | permissions preapprove／approval card、create_options 選項卡 | 部分解 delta | 原生有審批卡與真門，無包絡欄位語意（涵蓋／不涵蓋／紅燈／回滾觸發／波及半徑）；delta＝欄位族模板，簽核點不新增 |
| 5 驗收形狀格 | exec 實跑、browser 實測、artifact 讀回；無原生 eval 框架 | 無原生 | delta＝輕量行為探測收據形狀（預寫預期、探測集凍結、舊版基線）；外部 Promptfoo 作可選回歸工具，非常駐 |

### 包結構六件

| 包件 | Muse 原生面 | 判定 | delta（只做這段） |
|---|---|---|---|
| 憲法判準（AGENTS vNext） | AGENTS.md／MEMORY.md／USER.md 常駐注入、detail files 下沉 | 原生已解 | 不建第二常駐層；delta＝byte 預算封頂起步 32 KiB、條目四格、最小必要判準，屬內容治理非新器官 |
| 席位職能卡 | side chats、subagent spawn／send／list、單人格按需分席 | 部分解 delta | 原生有房與子代理，無席位職能語意；delta＝一席一頁職能卡（接洽／規劃／架構審視／缺口獵殺／核銷／呈現），按需叫來非常駐，不建常駐人格 |
| 蒸餾 skill | custom-skills SKILL.md、skill_search、Skill improvement job | 原生已解 | 直接用 Agent Skills 標準格式；delta＝蒸餾清單凍結與進場掃描紀律 |
| 模板 | workspace 檔案、artifact 文件型 | 原生已解 | delta＝模板內容（工程包四欄／呈請包／回執／HANDOFF），不建模板引擎 |
| 唯讀檢查器 | exec、chief-ticket-checks shadow 已狗食 | 部分解 delta | delta＝新查項併既有檢查器（登記差集／舊名掃描／基線錨掃描），唯讀 report-only |
| manifest＋STACK 依賴宣告 | workspace 檔案、.zip 匯出、Import memory ZIP | 部分解 delta | 原生有檔案與匯入面，無打包清單語意；delta＝manifest 清單＋依賴宣告欄位，.zip 只作內部匯出重裝，不做發布門 |

SBB 總判定：部分解→票只做delta。原生已解 3 件（憲法載體、蒸餾 skill 載體、模板載體）不重建；部分解 7 件只做語意欄位與查項；無原生 1 件（驗收 eval 證據）用成熟外部輪子補。額外建造合法範圍照卡M-16：帳務語意、信封欄位、打包清單、輕量探測收據。

## 三、蒸餾清單凍結表

凍結格式照卡M-16 §5：來源／授權／釘版／抽什麼／落點／上下文成本／拔除成本／狗食驗證票。狗食驗證票以包絡三段序標段別，票號由備票領號後回填，不預編號。

### 直接整合三件（皆非常駐）

| 件 | 來源 | 授權 | 釘版 | 抽什麼（直接整合範圍） | 落點 | 上下文成本 | 拔除成本 | 狗食驗證票 |
|---|---|---|---|---|---|---|---|---|
| Agent Skills 標準格式 | agentskills.io（AAIF 治理，2026-11-04 治理文件） | 開放標準 | 無版號，釘規格查核日 2026-12-09／23；版號 UNVERIFIED | SKILL.md 格式層全件：frontmatter 必填 name／description、progressive disclosure 三段、references 按需 | 包內全部 skill 與 .zip 重裝格式保證 | 約 100 tokens／skill 常駐（規格設計值） | 低：格式即檔案，拔除＝改私有格式，禁止 | 段三打包骨架票：重裝探測讀回 skill 清單 |
| SkillSpector | NVIDIA/SkillSpector | Apache-2.0 | v2.14.0（2026-12-15）；禁用 OSV 惡意舊版 0.0.1–0.0.4、2.3.7–2.3.10 | 外來 skill 進場前掃描工具本體，--no-llm 預設形；分數只作風險可見化 | 蒸餾進包前置查項，自家 skill 不逐版掃 | 0 常駐（外部 CLI，Python 3.12／3.13） | 低：移除 CLI 與查項一行 | 段三蒸餾凍結票：外來件掃描收據入包 |
| Promptfoo | promptfoo/promptfoo（OpenAI 旗下） | MIT | 0.128.0（2026-12-13），禁用 latest；Node ^22.22.2／^24.15.0／26+ | 改版回歸探測工具本體，YAML eval matrix＋assertions | 驗收形狀格的可選執行面，不進日常票流程 | 0 常駐；成本在 eval 執行 token | 低：移除 CLI，探測集案例保留 | 段二憲法瘦身票：探測集改版前後對照收據 |

### 抽取改寫逐件

| 件 | 來源 | 授權 | 釘版 | 抽什麼 | 落點 | 上下文成本 | 拔除成本 | 狗食驗證票 |
|---|---|---|---|---|---|---|---|---|
| Anthropic FDE 五階段 | claude.com 官方 playbook（2026-12-07） | 公開方法論，無開源授權，抽取改寫不整段複製 | 2026-12-07 版 | Prioritize agent-shaped 檢查（背書 NATIVE FIRST）、acceptance criteria 先寫、named owner sustain；shadow mode 與企業 sign-off 不搬 | 意圖門／驗收宣稱門欄位 | 0（概念抽取） | 低：刪欄位判準句 | 段一差集止血票：呈請包欄位狗食 |
| Palantir Echo／Delta 分工 | Palantir careers 實查轉述（2026-12-13） | 專有組織方法，無授權可整合 | 不適用 | Echo 擁有問題／採用、Delta 擁有產物、重複問題回流制度一條 | 席位職能卡分工與學習飛輪 | 0 | 低：刪分工判準句 | 段三席位職能卡票 |
| FDEOps | suboss87/FDEOps | MIT | v5.11.1（2026-12-28 前後）；skill 數 36–37 兩來源衝突照帳 | who-decides（核准／阻擋／驗收）、audit 繼承主張核銷、debug 兩敗命名共同假設、what-breaks 證據欄 | 包絡欄位族／回執三態／輕量 RCA | 0（不裝整包；整包常駐估 3,600–3,700 tokens 估算） | 低：刪欄位 | 段一差集止血票 |
| OpenSpec | Fission-AI/OpenSpec | MIT | v2.5.0（2026-12-29） | delta 模型（propose→apply→archive）、skill 本體瘦身＋reference 按需（v2.4.2 Explore 約 3,300→1,400 詞） | 存量制度逐票 delta 形狀、憲法瘦身判準 | 0（不裝 CLI；文件 context 量 UNVERIFIED） | 低：刪形狀判準 | 段二憲法瘦身票 |
| Spec Kit | github/spec-kit | MIT | v1.5.1（2026-12-15） | constitution 分層（不可變規則與 feature spec 分離）、converge 差集回讀 | AGENTS vNext 憲法分層、結案對帳差集 | 0（不裝 CLI；skill token 量測 2,251／3,180 為 1.4.7 版第三方量測） | 低：刪分層判準 | 段二憲法瘦身票 |
| gstack | garrytan/gstack | MIT | v1.116.2.0（2026-12-29）；guard 預設不逐件跳問，整包不採 | office-hours／autoplan 提問形狀、review panel 分工、careful／freeze 範圍凍結語意 | 三線研究提問欄位、包絡波及半徑格 | 0（整包常駐 701 與 2,185 tokens 兩來源衝突 UNVERIFIED） | 低：刪欄位 | 段一差集止血票 |
| Matt Pocock skills | mattpocock/skills | MIT | release v1.3.2（2026-10-29，界線前）；釘 main commit a4351dd（2026-12-28 查核） | to-spec／to-tickets 拆解形狀、handoff 欄位、grill 提問紀律（對象是材料不是 Owner） | 備票 goal／PLAN／TASKS 形狀、HANDOFF 模板 | 0（整包 27 skills 常駐估約 2,700 tokens 估算） | 低：刪欄位 | 段三模板票 |
| rpraharaj | rpraharaj/forward-deployed-engineer | MIT | 無 release 版號，版本 UNVERIFIED；2026-12-23 快照 75 skills | blast-radius 六環影響走查、incident-triage／post-incident-review 形狀 | 包絡波及半徑格、RCA 模板 | 0（整包常駐估約 7,500 tokens 估算） | 低：刪欄位 | 段一差集止血票 |
| pm-skills（product-on-purpose） | product-on-purpose/pm-skills | Apache-2.0 | v2.36.1（2026-12-25） | 需求／痛點一維概念欄位（PRD／JTBD 形狀） | 九維需求欄位 | 0（整包 always-on 5,783 tokens 第三方量測） | 低：刪欄位 | 段三模板票 |
| pm-skills（deanpeters） | deanpeters/Product-Manager-Skills | CC BY-NC-SA 4.0 | v0.87（2026-12-10，卡M-16 查核） | 不抽文字；公開方法論概念自行表述 | 無落點，僅消歧登記 | 0 | 無 | 無，裸名禁用登記 |
| Context file 研究 | ETH Zurich／LogicStar arXiv:2602.11988；Lulla et al. | 學術公開 | 論文 2026-09 修訂、SRI 頁面 2026-12-01；界線前證據已標 | 常駐層只放模型推不出的最小必要要求；刪了不改變行為的條目下沉 | AGENTS vNext byte 預算與條目留存判準 | 負成本方向：瘦身降常駐 | 低：判準句刪除 | 段二憲法瘦身票：行為探測不低於基線 |

不採整包維持：gstack、Matt Pocock、FDEOps、rpraharaj、pm-skills——常駐上下文成本 701 至約 9,700 tokens 換重疊器官、雙帳、宿主錯位（編碼席對 Muse 房間）。效能數字照帳：gstack guard replay 98.2% 與 review 數字為作者自述，不作宣稱依據；SkillSpector 26.1% 漏洞／5.2% 惡意為 NVIDIA 自家研究數字，自述不作宣稱依據；Promptfoo 免費 red-team 額度為廠商自述，不作宣稱依據；Anthropic playbook 無 benchmark 數字，方法本身是證據；context file 成本 +20% 為研究情境數字（Python／SWE-bench 為主），不外推為本包宣稱。

## 四、交叉比對裁決（本線）

1. 直接整合三件維持，皆非常駐、不建新治理層，符合輕量私用與 NATIVE FIRST：格式層用標準、供應鏈缺口用 SkillSpector、eval 缺口用 Promptfoo。
2. 抽取改寫主流維持：外部方法與本包既有器官高度同構，價值在欄位與判準背書，不在新工具；OpenSpec delta 與 Spec Kit constitution／converge 分工抽取，不雙裝 CLI。
3. SBB 判定維持部分解→票只做delta：五件承重器官中四件是語意欄位 delta、一件是 eval 缺口補成熟輪子；包結構六件中三件原生載體已解、三件語意 delta。重建原生載體的提案一律砍。
4. 步伐外部背書維持：段一機械差集有 Spec Kit converge 同構形、段二憲法瘦身有 context file 研究與 OpenSpec skill 瘦身雙背書、段三打包以 Agent Skills 標準為骨架加 SkillSpector 掃外來件。
5. UNVERIFIED 照帳：Agent Skills 現行版號、rpraharaj 版本號、Matt Pocock release 新版（v1.3.2 為 2026-10-29）、gstack 常駐 token 兩來源衝突、FDEOps skill 數 36／37 衝突、Spec Kit／OpenSpec 文件 context 量、allowed-tools 在 Muse 支援度、Muse 個人代理注入上限與截斷行為。以上皆不作承重依據，宣稱上限：已授權、狗食中、待探測。

## 五、來源 URL 清單（2026-11-01 後證據為主，例外已標）

- https://aaif.io/blog/agent-skills-as-a-bridge-we-can-ship-while-agent-standards-mature （AAIF 官方，2026-12）
- https://kipt.me/guides/agent-skills （2026-12-09 查核）
- https://vorec.ai/blog/agent-skills-agentic-ai-foundation （2026-12-23 查核，治理 2026-11-04）
- https://claudeskillshunt.com/guides/agent-skills-open-standard （2026-12-18 查核）
- https://agentradar.cc/blog/laya-guard-vs-skillspector （2026-12-30 查核，v2.14.0）
- https://aiwiki.ai/wiki/nvidia_skillspector （2026-12-26 更新）
- https://www.promptquorum.com/power-local-llm/skillspector-review （2026-12-25）
- https://rigindex.dev/t/promptfoo/ （2026-12-26 查核，0.128.0）
- https://axorail.com/tools/promptfoo/ （2026-12-17 編纂）
- https://aitestingguide.com/free-ai-testing-tools/ （2026-12-29 查核）
- https://www.ferres.tech/en/blog/anthropic-playbook-agentes-prototipo-rapido-producao-lenta （2026-12-09，playbook 2026-12-07）
- https://nowucca.com/research/the-build-is-rarely-the-long-pole/ （2026-12，官方 2026-12-07）
- https://medium.com/@slakhyani20/the-claude-forward-deployed-engineer-path-explained-cdc8f73cf434 （2026-12，FDE 學習路徑）
- https://fde.beauty/articles/42427/ （2026-12-13，Palantir careers 實查轉述）
- https://forwarddeployedengineer.com.mx/en/blog/palantir-forward-deployed-engineer/ （2026-12-27 查核）
- https://npm.io/package/fdeops （v5.11.1）
- https://tooluck.org/skills/suboss87/fdeops （2026-12-28 查核，37 skills）
- https://stackscape.org/en/skills/r/suboss87/fdeops/ （2026-12-27 查核，36 skills）
- https://www.harness-hub.org/projects/openspec （v2.5.0，2026-12-29；2026-12-31 查核）
- https://codemyspec.com/blog/openspec-vs-spec-kit （2026-12-13 查核）
- https://www.llms.blog/posts/spec-driven-development-tools-compared-spec-kit-kiro-openspec-and-bmad （2026-12-24 查核，Spec Kit v1.5.1）
- https://www.adamscott.info/spec-kit-getting-started （2026-12-29／30 查核）
- https://skilld.dev/gh/garrytan/gstack/gstack/-/CHANGELOG.md （1.116.2.0，2026-12-29）
- https://www.xerj.org/science/gstack-coding-agent-review-skills （2026-12-28 查核）
- https://github.com/garrytan/gstack-evals （2026-12-27，guard replay 自述）
- https://spec-coding.dev/blog/matt-pocock-skills-install-and-skill-list （2026-12-28 查核，commit a4351dd）
- https://www.sri.inf.ethz.ch/publications/gloaguen2026agentsmd （論文 2026-09 修訂，頁面 2026-12-01；2026-11-01 前證據，已標）
- https://www.koalafix.com/docs/research/do-agents-md-files-help （2026-12 綜述）
- https://github.com/rpraharaj/forward-deployed-engineer （2026-12-23 快照）
- https://hotskills.dev/creators/rpraharaj/ （2026-12-30 目錄快照）
- https://agent2l.com/skills/product-on-purpose/pm-skills （v2.36.1，2026-12-25；always-on 5,783 tokens）
- https://www.prodmgmt.world/tools/compare/ai-pm-os-vs-free-pm-skill-packs （2026-11-28 更新，授權消歧）
- Muse 原生面：~/docs/muse.md、memory.md、goals.md、spaces.md、scheduling-and-watching.md、self_improvement.md（2027-01-01 本機實讀）；https://muse.ai
