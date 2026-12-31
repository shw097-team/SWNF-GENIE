# 卡M-16 Lane3 外部共識 + SBB native-first（2027-01-01）

研究抬頭：純研究。本線只讀，不施工、不改常設。範圍照定界：MUSE-FDE PROFILE TEAM 只在 Muse 內部使用；Hermes 派工不在本包，本包只定義信封欄位接口。判定三級：**直接整合**（原工具/原格式照用，不改寫其本體）、**抽取改寫**（只取方法/欄位/流程，寫成 Muse 內部輕量形）、**不採**（整包不進，理由明寫）。作者自述效能數字一律標「自述，不作宣稱依據」。

SBB原生查核：宿主=Muse（Meta personal agent，2026-09-08 上線，~/docs/muse.md）；官方來源=https://muse.ai（查核日期 2027-01-01）；查詢詞=Palantir Echo Delta FDE / OpenAI Anthropic FDE latest December 2026 / gstack / Matt Pocock skills / FDEOps / rpraharaj / pm-skills / Spec Kit / OpenSpec / Promptfoo / SkillSpector / Agent Skills standard / AGENTS.md context file research，皆含 November December 2026；判定=部分解→票只做delta（原生已解器官不重建，缺口才額外建造）

## 一、SBB 逐器官對映 Muse 原生面

證據：~/docs/ 官方文件本機實讀（memory.md、goals.md、spaces.md、scheduling-and-watching.md、self_improvement.md、muse.md、artifacts.md、feed.md，2027-01-01）。官方公開面 https://muse.ai 。

| 器官（FDE PROFILE TEAM 需要的） | Muse 原生面 | 判定 | delta（只做這段） |
|---|---|---|---|
| 長期記憶／用戶原意保存 | MEMORY.md/USER.md/AGENTS.md 注入、memory_search、每日 Memory job 維護 MEMORY/USER/topics、Import memory（ZIP 100MB） | 原生已解 | 不建第二記憶庫；只定「訂記憶前先問」等寫入紀律與蒸餾清單，屬文字紀律非新器官 |
| 自我演進／制度維護 | 七個 self-improvement jobs（Memory/Relationships/Goals/Shopping/Travel/Alignment/Skill improvement）每日跑、NOTES.md 留痕、MEMORY >40,000 字元自動下沉 detail files | 原生已解 | 不建 RSI 排程；輕量 RSI 只用既有 job 產物 + 第二次重複才升格的人工判定 |
| 目標／追蹤／分母 | Goals tab（active/completed、一層 subgoal、progress log）、tracking items、goal-owned cron | 原生已解 | 看板卡號/票號/分母正本是原生沒有的帳務語意，屬缺口加值（文字+Space 投影），不重建目標系統 |
| 排程／巡查／watch | cron 輪詢（非即時監看）、hooks 事件、run history 為真相、失敗兩次自動暫停 | 原生已解 | 不建 watcher/daemon；查房差集掛既有觸發順跑。原生限制照帳：輪詢非即時、watch 只能事後通知不能攔截 |
| 看板／儀表投影 | Spaces（web artifact，Library+sidebar、版本保存）、artifacts 三型（文件/頁/互動 app，資料在自家 VM） | 原生已解 | 看板只做投影與記帳面，不自建看板引擎；Fizzy 已退役不回頭 |
| 技能封裝／程序知識 | custom-skills SKILL.md（Agent Skills 格式）、skill_search、Skill improvement job 維護 | 原生已解 | 直接用 SKILL.md 標準格式（見下）；不發明私有 skill 格式 |
| 平行分工／三線研究 | subagent spawn/send/list、workflow、背景 handoff 自動回流 | 原生已解 | 三線是派工紀律（prompt 形狀），不是新排程器；Maker≠Checker 靠分席不靠新工具 |
| 房間／承接／呈請面 | side chats、chat 命名/封存、connection 分享、呈請選項卡（create_options）、permissions 審批卡 | 部分解 | 房名符號制、(N) 計數、呈請匣集中是原生沒有的治理語意，文字紀律+登記帳補；不建第二聊天系統 |
| 審批／真門 | permissions preapprove/list_pending、approval card、Secure Vault 憑證、wallet 付款門 | 原生已解 | 核准代按/真門親按是紀律層；不自建審批引擎、不碰憑證值 |
| 評估／驗收證據 | 無原生 eval 框架；有 exec 實跑、browser 實測、artifact 讀回 | **無原生（缺口）** | 可額外建造：輕量行為探測收據形狀；外部 Promptfoo/SkillSpector 作工具候選（見下），不常駐、不進每票必跑 |
| 規格→任務拆解 | Goals/subgoal、ExecPlan 慣例（AES 層）、備票 goal/PLAN/TASKS 形狀 | 部分解 | Spec Kit/OpenSpec 只抽欄位形狀（constitution/converge/delta），不裝第二套 SDD CLI 進 Muse 內部流程 |
| 匯出／重裝（.zip） | workspace 檔案、remote-storage 分享連結（會過期）、Import chats ZIP | 部分解 | .zip 只是內部匯出與重裝：打包清單+manifest 是缺口加值；不做發布門/多宿主資格化 |
| 對 Hermes 信封接口 | chat handoff、subagent 訊息、檔案投遞 | 部分解 | 本包只定義信封欄位（票號/指紋/授權邊界/停點/回執三態），派工本體不在本包 |
| 外部資料查證 | browser.search/open、connector_search、skill_search | 原生已解 | CKRS 是方法層疊加，不重建搜尋 |

結論（SBB）：原生已解 9 器官、部分解 5、無原生 1（eval 證據框架）。額外建造合法範圍＝帳務語意（卡/票/分母/呈請計數）、信封欄位、打包清單、輕量探測收據；其餘重建皆違 NATIVE FIRST。

## 二、外部逐件判定（2026-11-01 後證據）

上下文成本口徑：常駐成本＝每 session 自動載入 token；觸發成本＝skill 觸發才載入。Agent Skills 標準：metadata 約 100 tokens/skill 常駐、body 建議 <5,000 tokens/500 行（agentskills.io 規格，2026-12-09/11 查核）。未實測者以 skill 數×100 估常駐並標估算。

### 1. FDE 方法論：Palantir Echo/Delta
- 最新證據：2026-12-13 Palantir careers 實查轉述（Delta 54 缺、Echo 25 缺、Dev 94 缺）；FDEOps 角色頁 2026-12 更新。Delta＝為單一客戶端到端交付 working software；Echo＝擁有問題/利害關係人/採用；Dev＝平台。迴路價值：多客戶重複問題回流產品。
- 出處：https://mohitgoyal.in/blog/forward-deployed-engineer-palantir ；https://www.fdeops.io/palantir-forward-deployed-engineer
- 授權：專有組織方法，無授權可整合；版本：不適用。上下文成本：0（只抽概念）。
- **判定：抽取改寫。** 抽 Echo/Delta 分工＝承接 FDE（擁有問題與採用）vs 施工席（擁有產物）＋「重複問題回流制度」一條；不採職稱通膨、不採駐點/差旅/薪資面。對映本包：FDE 房＝Echo 面、施工房＝Delta 面、Muse 原生平台＝Dev 面，三面已存在，缺的只是回流紀律明寫。

### 2. FDE 方法論：OpenAI / Anthropic
- 最新證據：Anthropic 官方 FDE playbook 2026-12-07（五階段 13 步：Prioritize→Discover/design→Build/evaluate/prove→Go live→Sustain；agent-shaped 檢查、ARD、acceptance criteria 先寫、shadow mode、go/no-go 近機械化、named owner sustain）。OpenAI FDE 職缺面 2026-12-09/27 實查（prototype to production、5+ 年、travel 50%）；2026-12-30 三家 FDE 缺額計數（OpenAI 105/Palantir 65/Anthropic 24，第三方 ATS 計數）。
- 出處：https://claude.com/resources/articles/how-anthropics-engineers-turn-ideas-into-ai-agents ；https://explainx.ai/blog/anthropic-openai-google-forward-deployed-engineer-roles-compared-2026 ；https://joinplank.com/research/fde-openings
- 授權：Anthropic 文章為公開方法論（無開源授權，抽取改寫不整段複製）；版本：2026-12-07 版。上下文成本：0。
- **判定：抽取改寫（Anthropic 五階段為主）。** 與本包對映幾乎同構：Prioritize＝四比對/agent-shaped 檢查（原生已有，先問「原生/單次呼叫/現成工具解不解」正是 NATIVE FIRST 的外部共識背書）；Discover＝備票前研究+九維；Build/evaluate＝施工+行為探測；Go live＝呈請 accept；Sustain＝承接 FDE+殘餘照帳。差異照帳：Anthropic shadow mode 與企業 sign-off 是企業級形狀，本包以狗食真票+宣稱封頂替代，不搬。OpenAI 面只取「prototype→production 同一人擁有」與垂直領域 FDE 分工，不採組織編制。作者自述：Anthropic 明言無 benchmark/客戶名/時程數字——無效能宣稱可引，方法本身是證據。

### 3. gstack（garrytan/gstack）
- 最新證據：v1.116.2.0，2026-12-29；MIT；預設 9 skills+updater 常駐 701 tokens（README，2026-12-28 查核；另一來源稱 Core-10 約 2,185 tokens，2026-12-02 版，數字衝突照帳以新版 README 為準但未實測）；全目錄 63-64 skills 多數 opt-in。2026-12-30 警示：v1.116.2.0 預設不再對 rm -rf/hard reset/force-push 跳問，須手動開 destructive_guard。
- 出處：https://www.xerj.org/science/gstack-coding-agent-review-skills ；https://openspace.so/news/2026-12-30/gstack-1-116-2-0-no-longer-asks-before-your-agent-runs-rm-rf-a-hard-re ；https://openpick.ing/r/gstack
- 授權 MIT；版本 v1.116.2.0（2026-12-29）。上下文成本：常駐約 701 tokens（自述未實測）+觸發 body。
- **判定：抽取改寫，不直接整合整包。** 理由：(a) 宿主是 Claude Code/Codex 編碼席，Muse 內部已有 subagent/review/檢查器器官，整包進來是第二套治理；(b) 破壞性指令 guard 預設關閉與本包真門紀律衝突；(c) 可抽者：plan 質疑（office-hours/autoplan 的提問形狀）、review panel 分工、careful/freeze 的範圍凍結語意——寫成既有三線/檢查器的欄位，不新增 skill 席位。自述效能（254,322 指令 replay、抓 bug 倍率、78.9%）皆作者自述，不作宣稱依據。

### 4. Matt Pocock skills（mattpocock/skills）
- 最新證據：main commit a4351dd（2026-12-28 查核），39 skills（engineering 20/productivity 7/in-progress 9/misc 3），plugin 出貨 27；最新 release v1.3.2 為 2026-10-29（**2026-11-01 前**，release 面 UNVERIFIED 新版；main 持續更新有 2026-12 證據）。MIT。安裝雙路：plugin 自更新 vs npx skills 複製可編輯檔；npx -y 會裝全部 39（含 in-progress）而非 plugin 的 27。
- 出處：https://spec-coding.dev/blog/matt-pocock-skills-install-and-skill-list ；https://scrollainow.com/blog/mattpocock-skills-review/
- 授權 MIT；版本 v1.3.2（2026-10-29）/ main 2026-12-28。上下文成本：27 skills 常駐估約 2,700 tokens（27×100 估算，未實測）。
- **判定：抽取改寫（且本包已有部分落地）。** Owner 已定 Pocock 子集只取 to-spec/to-tickets/handoff 給 Hermes；Muse 內部面同理只抽：to-spec/to-tickets 的拆解形狀、handoff 欄位、grill 的提問紀律（但零裁決下 grill 對象是材料不是 Owner，禁把裁決丟回 Owner）。不整包安裝：27 skills 與既有 AES/CKRS/chief-ticket-checks 大量重疊，常駐成本不承重。

### 5. FDEOps（suboss87/FDEOps）
- 最新證據：v5.11.1，2026-12-28；MIT；37 skills（35 task+1 coordinator fde）；本地 Markdown 客戶紀錄 ~/fde-engagements/<customer>/.fde/；CLI 不連網；v5.11.1 新增 debug「兩次修復失敗先命名共同假設再第三次」與 what-breaks「記錄使變更安全的那個事實與證明，無證明標 unproven 帶入風險」。
- 出處：https://npm.io/package/fdeops ；https://codexstacks.com/p/fdeops/ ；https://olud.ai/project/suboss87-fdeops.html
- 授權 MIT；版本 v5.11.1（2026-12-28）。上下文成本：全裝常駐估約 3,700 tokens（37×100 估算）；單 coordinator 入口可降至約 100+觸發。
- **判定：抽取改寫（本批最對口的方法來源之一）。** 可抽：discover 量測先行（現況數字+誰驗收）、who-decides（誰能核准/阻擋/驗收＝呈請邊界欄位）、audit 繼承主張核銷、debrief→sourced decisions、handoff 帶 open questions、debug 兩敗命名共同假設（與輕量 RCA「同族兩次凍結」同構，外部背書）、what-breaks 證據欄（與宣稱封頂同構）。不直接整合：其客戶紀錄檔形狀與 Muse memory/看板帳重疊，整包進來雙帳；coordinator 選法邏輯與既有三線重疊。

### 6. rpraharaj/forward-deployed-engineer
- 最新證據：2026-12-23 repo 快照，MIT，75 skills/八 packs/13 playbooks，OKF v0.3 workspace bundles；core 34 skills；另有 sdlc-agent-skills 38 skills（2026-12-25 建立）。無 release 版本號證據——版本 UNVERIFIED。星數低（約 50），成熟度證據薄。
- 出處：https://github.com/rpraharaj/forward-deployed-engineer ；https://hotskills.dev/creators/rpraharaj/
- 授權 MIT；版本 UNVERIFIED（無 tag 證據，2026-12-23 快照）。上下文成本：75 skills 常駐估約 7,500 tokens（估算），本批最高。
- **判定：不採整包；僅抽取改寫兩個程序形狀。** blast-radius 六環影響走查（呼叫者→型別/序列化→API/schema→跨 repo 消費者→DB→行為耦合）可併入備票影響面欄位；incident-triage/post-incident-review 形狀可併 RCA 模板。其餘 73 skills 與既有器官重疊且常駐成本不承重；OKF bundle 形狀與本包 .zip 內部匯出目的不同，不採。

### 7. pm-skills（兩同名專案，須先消歧）
- 證據：(a) product-on-purpose/pm-skills：v2.36.1，2026-12-25，Apache-2.0，68 skills，always-on 5,783 tokens（第三方量測）；(b) deanpeters/Product-Manager-Skills：v0.87，2026-12-10，**CC BY-NC-SA 4.0（非商業+相同方式分享）**，97 skills。兩者皆活躍，名稱衝突本身是供應鏈風險。
- 出處：https://agent2l.com/skills/product-on-purpose/pm-skills ；https://ainiche.net/en/tools/product-manager-skills
- 上下文成本：(a) 常駐 5,783 tokens（量測值）；(b) 97×100 估約 9,700 tokens。
- **判定：不採整包；抽取改寫限 Apache-2.0 的 (a) 之概念欄位。** PM 框架（PRD/JTBD/優先序）對本包只有「需求/痛點」一維的欄位價值，68-97 skills 常駐成本嚴重不承重；(b) 的 NC-SA 授權與內部匯出再散布形狀衝突，連抽取改寫都避開其文字，只可取公開方法論概念（如 story mapping 拆分）並自行表述。消歧結論：呈請/報告引用 pm-skills 必須帶 owner 前綴，裸名禁用。

### 8. Spec Kit（github/spec-kit）
- 最新證據：v1.5.1，2026-12-15，MIT，41-43 agent integrations；constitution→specify→plan→tasks→implement→converge（converge＝讀回程式碼對 spec 差集補任務）；Python 3.11+/uv。
- 出處：https://agentscamp.com/guides/comparisons/best-spec-driven-development-tools-2026 ；https://www.llms.blog/posts/spec-driven-development-tools-compared-spec-kit-kiro-openspec-and-bmad
- 上下文成本：CLI 本體 0 常駐；每 feature spec/plan/tasks 文件進 context，量級 UNVERIFIED（未實測）。
- **判定：抽取改寫，不直接整合。** 可抽：constitution（不可變專案規則與 feature spec 分層＝AGENTS 憲法瘦身的外部形狀背書）、converge 差集回讀（＝結案對帳/差集一行的同構外部形）、clarify/analyze/checklist 閘門欄位。不裝 CLI：Muse 內部已有備票 goal/PLAN/TASKS 形狀（Owner 2027-01-01 新規），第二套 SDD 流程是重複層；其宿主是編碼 agent repo，不是 Muse 房間治理。

### 9. OpenSpec（Fission-AI/OpenSpec）
- 最新證據：v2.5.0，2026-12-29，MIT；brownfield change-delta 模型（propose→apply→archive，delta spec 而非全量重寫）；v2.4.2 Explore skill 由約 3,300 詞壓至約 1,400 詞、v2.5.0 多 skill 瘦身移 reference 按需載入（上下文成本治理的實證方向）；Node 22.20+。
- 出處：https://www.harness-hub.org/projects/openspec ；https://deployopen.com/formal-verification/agents/spec-driven-development/openspec-vs-spec-kit
- 上下文成本：skill 瘦身方向有版本證據；絕對 token 量 UNVERIFIED。
- **判定：抽取改寫，與 Spec Kit 二選一抽、不可雙抽成兩套。** OpenSpec 的 delta 模型比 Spec Kit 的 greenfield 全量更貼本包（存量制度逐票 delta、supersede+墓碑）；可抽：change 資料夾形狀（proposal/design/tasks/delta）、archive 即核銷、skill 本體瘦身+reference 按需（直接支持 AGENTS 憲法瘦身段）。不裝 CLI 理由同 Spec Kit。裁決：delta 形狀取 OpenSpec，constitution 分層+converge 取 Spec Kit，兩者都只進欄位不進工具鏈。

### 10. Promptfoo
- 最新證據：0.128.0，2026-12-13，MIT（2026-03 被 OpenAI 收購後維持開源）；YAML eval matrix+assertions+red team；CI 失敗 exit 100；Node 版本門檻提高（^22.22.2/^24.15.0/26+）。
- 出處：https://www.harness-hub.org/projects/promptfoo ；https://enrai.web.id/blog/promptfoo-llm-eval-red-teaming
- 上下文成本：0 常駐（外部 CLI）；成本在 eval 執行 token，非 context。
- **判定：直接整合為可選外部工具（非常駐、非每票必跑），或等值輕量探測替代——二者擇一由狗食決定。** 這是 SBB 缺口器官（eval 證據框架）的成熟現成解，符合 native-first 的「原生無→用成熟輪子不自建」。邊界：只用於 skill/呈請模板改版的回歸探測（固定案例集跑前後對照），不進日常票流程；版本釘死不用 latest（0.127→0.128 十一天兩版含 breaking）。免費層 red-team 10,000 probes/月為廠商自述，不作宣稱依據。

### 11. SkillSpector（NVIDIA/SkillSpector）
- 最新證據：v2.14.0，2026-12-15，Apache-2.0；71 patterns/17 類；靜態+可選 LLM 語意；arXiv:2612.38115（2026-12-23）明言不宣稱 precision/recall；第三方實測（2026-12-28，v2.14.0）顯示純靜態有盲點（JS/Bash 竊 token 判 SAFE、直白 injection 判 20 分 SAFE），LLM 段開啟後三案例皆 100。
- 出處：https://arxiv.org/abs/2612.38115 ；https://www.harness-hub.org/projects/skillspector ；https://emrebener.com/blogs/data-and-ai/ai-and-ml/how-nvidia-skillspector-scans-ai-agent-skills
- 上下文成本：0 常駐（外部 CLI，Python 3.12/3.13，YARA 依賴）；LLM 段開啟才有 token 成本且送出 skill 內容（隱私邊界照帳，--no-llm 為預設形）。
- **判定：直接整合為外部 skill 進場前掃描工具（只掃外來 skill，自家 skill 不必每版掃）。** 理由：本包會持續抽取外部 skill 形狀，進場掃描是供應鏈缺口的成熟解；但分數只作風險可見化，不作安全宣稱（作者自限+第三方盲點實測雙證據）。注意 OSV 列出的惡意 PyPI 版本（0.0.1-0.0.4、2.3.7-2.3.10）禁用，釘 >=2.13.7。26.1% 漏洞/5.2% 惡意為 NVIDIA 自家研究數字，標自述不作宣稱依據，但方向支持「外來 skill 不裸裝」。

### 12. Agent Skills 標準（agentskills.io）
- 最新證據：Anthropic 原創，2025-12-18 開源標準化，2026-10-22 捐贈 Agentic AI Foundation（Linux Foundation）；2026-11-04 AAIF 治理文件；2026-12-09/11/18 規格查核：name（1-64、與資料夾同名）+description（1-1024）必填，license/compatibility/metadata/allowed-tools 選填；progressive disclosure 三段（約 100 tokens metadata→body <5,000 tokens/500 行→references 按需）；skills-ref validate 參考驗證器；40+ 工具支援。
- 出處：https://kipt.me/guides/agent-skills ；https://claudeskillshunt.com/guides/agent-skills-open-standard ；https://youraiskill.com/guides/agent-skills
- 授權：開放標準（規格本身）；版本：無版號證據，治理轉移後 roadmap 含 versioned releases——現行版號 UNVERIFIED。上下文成本：約 100 tokens/skill 常駐為規格設計值。
- **判定：直接整合（格式層，本包已在用）。** PROFILE TEAM 所有 skill 一律 SKILL.md 標準格式+progressive disclosure 紀律（body 瘦、references 按需），這同時是 .zip 內部匯出可重裝的格式保證；不發明私有格式。allowed-tools 為 experimental，Muse 支援度 UNVERIFIED，不寫入承重設計。

### 13. Context file 研究（AGENTS.md 實證）
- 證據：ETH Zurich/LogicStar《Evaluating AGENTS.md》arXiv:2602.11988v3（2026-09 修訂，**2026-11-01 前**；SRI 頁面 2026-12-01 上架）：context file 不顯著提升成功率、成本 +20% 以上；developer 寫的比 LLM 生成的好（p=0.038）但對無檔案不顯著（+2.4%，p=0.21）；指令確實被遵守，成本來自更廣探索。對照 Lulla et al.（2026-03，ICSE JAWs）：小任務 median 時間 -28.6%/output tokens -16.6%（未測正確性）。2026-12-22/27 綜述確認兩研究並存未解。
- 出處：https://www.sri.inf.ethz.ch/publications/gloaguen2026agentsmd ；https://theowf.org/viewtopic.php?t=7715 ；https://www.koalafix.com/docs/research/do-agents-md-files-help
- **判定：抽取改寫為憲法瘦身判準。** 外部共識方向一致：context file 只放「模型自己推不出來的最小必要要求」（非顯而易見規則、工具選擇、真門），百科式堆疊付 +20% 成本買不到成功率；人寫/Owner 定版文字優於模型生成堆疊。對本包：AGENTS.md 憲法瘦身段有外部實證背書——常駐層只留承重條款，細節下沉 detail files 按需讀（與 Muse 原生 40,000 字元下沉機制同向）；蒸餾清單凍結時以「刪了會不會改變行為」為留存判準。數字皆研究自述情境（Python/SWE-bench 為主），不外推為本包宣稱。

## 三、交叉比對總裁決

1. **直接整合只有三件，且皆非常駐**：Agent Skills 格式（已在用）、SkillSpector（外來 skill 進場掃描）、Promptfoo（改版回歸探測可選）。三者都不進每 session context、不建新治理層——符合輕量私用與 native-first（缺口才補、補成熟輪子）。
2. **抽取改寫是主流**：Anthropic 五階段、Palantir Echo/Delta 分工、FDEOps 的 who-decides/audit/debug 兩敗、OpenSpec delta+skill 瘦身、Spec Kit constitution/converge、gstack/Pocock 的提問與拆解形狀、context file 最小必要判準。共同點：外部方法與本包既有器官高度同構，價值在欄位與判準背書，不在新工具。
3. **不採整包**：gstack、Pocock、FDEOps、rpraharaj、pm-skills 全部——理由同族：常駐上下文成本（701 至約 9,700 tokens）換重疊器官、雙帳/雙治理、宿主錯位（編碼席 vs Muse 房間）。rpraharaj 與 pm-skills 另有成熟度/授權/同名風險。
4. **外部共識對本包步伐的背書**：段二 AGENTS 憲法瘦身有 context file 研究+OpenSpec skill 瘦身雙背書；段一機械差集有 Spec Kit converge 同構形；段三 PROFILE 打包以 Agent Skills 標準格式為骨架、SkillSpector 掃外來件。步伐本身成立與否屬綜合線裁決，本線只給外部對映證據。
5. **UNVERIFIED 照帳**：Pocock release 新版（v1.3.2 為 2026-10-29）、rpraharaj 版本號、Agent Skills 現行版號、Spec Kit/OpenSpec 文件 context 量、gstack 常駐 token 兩來源衝突（701 vs 2,185）、allowed-tools 在 Muse 支援度。以上皆不作承重依據。

## 四、來源 URL 清單（2026-11-01 後證據為主，例外已標）

- https://mohitgoyal.in/blog/forward-deployed-engineer-palantir （2026-12-13）
- https://www.fdeops.io/palantir-forward-deployed-engineer （2026-12 更新）
- https://claude.com/resources/articles/how-anthropics-engineers-turn-ideas-into-ai-agents （2026-12-07，官方）
- https://explainx.ai/blog/anthropic-openai-google-forward-deployed-engineer-roles-compared-2026 （2026-12-09 查核）
- https://joinplank.com/research/fde-openings （2026-12-30 更新）
- https://www.xerj.org/science/gstack-coding-agent-review-skills （2026-12-28 查核，v1.116.0.0）
- https://openspace.so/news/2026-12-30/gstack-1-116-2-0-no-longer-asks-before-your-agent-runs-rm-rf-a-hard-re （2026-12-30）
- https://spec-coding.dev/blog/matt-pocock-skills-install-and-skill-list （2026-12-28 查核）
- https://npm.io/package/fdeops （v5.11.1）
- https://codexstacks.com/p/fdeops/ （2026-12-28 查核）
- https://github.com/rpraharaj/forward-deployed-engineer （2026-12-23 快照）
- https://agent2l.com/skills/product-on-purpose/pm-skills （2026-12-26 push）
- https://ainiche.net/en/tools/product-manager-skills （v0.87，2026-12-10）
- https://agentscamp.com/guides/comparisons/best-spec-driven-development-tools-2026 （2026-12-30 查核）
- https://www.harness-hub.org/projects/openspec （v2.5.0，2026-12-29）
- https://www.harness-hub.org/projects/promptfoo （0.128.0，2026-12-13）
- https://arxiv.org/abs/2612.38115 （2026-12-23）
- https://www.harness-hub.org/projects/skillspector （v2.14.0，2026-12-15）
- https://emrebener.com/blogs/data-and-ai/ai-and-ml/how-nvidia-skillspector-scans-ai-agent-skills （2026-12-28 實測）
- https://kipt.me/guides/agent-skills （2026-12-09 查核）
- https://claudeskillshunt.com/guides/agent-skills-open-standard （2026-12-18 查核）
- https://www.sri.inf.ethz.ch/publications/gloaguen2026agentsmd （論文 2026-09 修訂，頁面 2026-12-01；2026-11-01 前證據，已標）
- https://theowf.org/viewtopic.php?t=7715 （2026-12 綜述）
- Muse 原生面：~/docs/memory.md、goals.md、spaces.md、scheduling-and-watching.md、self_improvement.md、muse.md、artifacts.md、feed.md（2027-01-01 本機實讀）；https://muse.ai
