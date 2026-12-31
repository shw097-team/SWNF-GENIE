# 卡M-18 Lane3 外部／SBB線（純研究，AMBP編製輸入）

日期：2027-01-01（（Owner 時區））。研究抬頭：純研究（AMBP編製，Owner 2027-01-01 00:57更正）。承繼者：《Muse FGA設計師》。本線不走呈請、不備票、不掛選項、不施工、不改AGENTS.md／MEMORY.md常設；AMBP內呈請包形狀只作研究內容保留。卡M-17呈請包已撤回，本線不以其為授權依據。
主輸入：卡M-17報告（指紋卡M-17-20270101-v1）＋card-m17-research/lane3-external.md（蒸餾凍結為準）；卡M-16 lane3-external.md；卡126前版AMBP（【卡126】AMBP_FDE-GENIE_PROFILE_TEAM_2026-12-31.md）供CEE對照。
定界：Muse內部專用、無向外延伸、.zip僅內部匯出重裝；Hermes派工歸派工鏈、本包只信封16欄位接口；NATIVE FIRST更正版（不重造Muse原生能力、額外建造可以）；輕量個人私用、私人夠用五條件、零裁決、最快狗食、宣稱封頂「已授權、狗食中、待探測」；五件承重器官封頂。
SBB原生查核：宿主=Muse Spark 1.3（Meta personal agent，~/docs/官方文件本機實讀，2027-01-01）；官方來源=https://muse.ai（查核日期2027-01-01）；查詢詞="AI agent team profile maker checker handoff envelope receipt evidence December 2026 / Agent Skills standard AAIF SkillSpector Promptfoo latest version December 2026 January 2027 / forward deployed engineer FDE playbook Anthropic Palantir Echo Delta December 2026 / AGENTS.md context file research minimal instructions December 2026 spec kit OpenSpec version"；判定=部分解→票只做delta

## 總判決（本線，高信心度）

卡M-17 §6蒸餾凍結與SBB逐器官對映全數維持，2026-11-01後delta重查（本輪2027-01-01實查）無新證據推翻任何一件：直接整合三件（Agent Skills標準格式、SkillSpector v2.14.0、Promptfoo 0.128.0）維持非常駐；抽取改寫清單維持；整包外來技能不採維持。新增外部證據三件只作背書、不新增器官、不改形狀：(1)agent handoff receipt形狀2026-12月多源收斂（IETF draft＋實作文章），背書器官一回執三態加產物錨與信封欄位，不採簽章見證層（企業／跨方信任形狀，私人夠用不承重）；(2)maker-checker＋proof-before-done harness（AgentSmith，2026-12）背書器官五驗收形狀格與分席核銷，整包不採（宿主錯位：Claude Code／Codex編碼席）；(3)context file瘦身2026-12月多源綜述加強（<200行／≤300行／32KiB cap參照），背書段二byte預算封頂32KiB起步值。AMBP編製直接承接卡M-17 §6形狀，本線delta=零形狀變更、三件背書登記、版本釘版複核一致。

## 一、SBB native-first逐器官對映表（五件承重器官）

判定三級：原生已解（不建造）／原生+薄建造（只做語意欄位與查項）／須建造（原生無面，薄建造或成熟外部輪子）。證據錨：~/docs/官方文件本機實讀（muse.md、memory.md、goals.md、spaces.md、scheduling-and-watching.md、self_improvement.md、artifacts.md，2027-01-01）＋本地實查（chief-ticket-checks scripts/三支檢查器在盤、custom-skills SKILL.md格式在用）＋https://muse.ai。

| 器官 | Muse原生面（證據錨） | 判定 | 薄建造delta（只做這段） | 重造禁區 |
|---|---|---|---|---|
| 1 回執三態加產物錨 | subagent spawn/send/list＋背景handoff自動回流、chat訊息、workspace檔案落盤、artifact讀回（~/docs/muse.md、spaces.md；本輪三線派工即活證據） | 原生+薄建造 | 原生有傳遞與落盤，無三態語意（已收件登記／已開工附施工房chat_id／已完工核銷附產物錨路徑加行號或讀回結果＋未做項一行＋下一觸發）。delta=回執欄位形狀＋判準句＋模板＋檢查器回執錨WARN，不建回執系統、不建狀態表 | 第二交接系統、簽章見證層（IETF witness形狀）、常駐核銷席 |
| 2 登記／舊名差集檢查器 | exec實跑、workspace檔案、chief-ticket-checks已狗食shadow（scripts/check_four_tables.py、check_board.py、check_aging.py本地實查在盤，spec 1.3.3） | 原生+薄建造 | 原生有執行面，無登記完整性／舊名殘留語意。delta=唯讀查項併chief-ticket-checks同一spec升版（登記差集、舊名掃描、基線錨掃描、指針存活、byte預算、manifest hash），report-only shadow起步，收據FORMAT_PASS_ONLY | 新檢查器本體、新排程／watcher、自動寫常設、自動改名、盤點常駐維護 |
| 3 跨面差集一行 | cron／hooks、Goals／tracking、Spaces投影、memory_search、chat房名（~/docs/scheduling-and-watching.md、goals.md、spaces.md） | 原生+薄建造 | 原生有觸發與投影，無跨面差集語意（組成計數：呈請匣待簽／代按匣待核准／執行中／假綠／缺登／斷指針＋正本版本日期引用＋點名指針）。delta=差集一行掛三既有觸發順跑（呈請匣登記／簽核、承接席計數變動、查房），不新排程 | watcher／daemon、跨板聚合層、三燈儀表擴張、自動封存／自動改房名 |
| 4 包絡／工程包欄位族 | permissions preapprove／approval card真門、create_options選項卡、Secure Vault憑證門（~/docs/privacy-and-credentials.md、payments-and-purchases.md） | 原生+薄建造 | 原生有審批卡與真門，無包絡欄位語意（工程包四欄、簽後動作枚舉、不含清單、波及半徑、回滾觸發、accept綁指紋、信封16欄位）。delta=欄位族模板＋檢查器欄位非空，簽核點零新增，門是欄位不是櫃台 | 第二簽核點、逐段回簽、審批引擎、代按擴權 |
| 5 驗收形狀格 | exec實跑、browser實測、artifact讀回；無原生eval框架（~/docs/全集無eval面，卡M-16 lane3同判定） | 須建造（薄） | delta=輕量行為探測收據形狀（預寫預期改版前凍結、舊版基線錨、探測場景、收據錨、宣稱措辭同句、殘餘照帳、回滾觸發）＋maker-checker分席fresh context核銷；外部Promptfoo 0.128.0作可選回歸執行面，非常駐、不進日常票 | 宣稱攔截器、平台型evals、雙重ACCEPT、企業證據門 |

包結構輔助面（非器官，SBB判定照卡M-17 §6維持）：憲法載體AGENTS／MEMORY／USER常駐注入加detail下沉=原生已解，delta只做byte預算與條目四格內容治理；蒸餾skill載體custom-skills SKILL.md=原生已解，直接用Agent Skills標準格式；模板載體workspace檔案=原生已解，delta只做模板內容；席位職能卡（side chats＋subagent原生有房與分席、無職能語意）=原生+薄建造，一席一頁按需叫來非常駐，同模型分席明標bounded；manifest＋STACK依賴宣告（原生有檔案與匯入面、無打包清單語意）=原生+薄建造，打包時重算不常駐維護，.zip只內部匯出重裝。
SBB總判定：部分解→票只做delta。五器官四件語意欄位delta、一件eval缺口薄建造加成熟外部輪子；額外建造合法範圍=帳務語意、信封欄位、打包清單、輕量探測收據。重建原生載體提案一律砍。

## 二、2026-11-01後外界delta重查（本輪實查，≥2獨立來源組才VERIFIED）

### 2.1 蒸餾凍結件版本複核（全數維持，VERIFIED）

| 件 | 凍結釘版（卡M-17） | 本輪重查結果 | 判定 |
|---|---|---|---|
| Agent Skills標準格式 | 無版號，釘規格查核日2026-12-09／23，版號UNVERIFIED | 2026-12-25再查核仍無release／tag、無spec version、allowed-tools仍experimental（ai-digest查核紀錄）；AAIF治理2026-10-22捐贈、70+平台支援（Anthropic計數，自述） | 維持；版號UNVERIFIED照帳 |
| SkillSpector | v2.14.0（2026-12-15，Apache-2.0） | stackscape 2026-12查核latest v2.14.0、last push 2026-12-29；spellwarden 2026-12-29測試日確認2.14.0為最新；ithub 2026-12-15發布一致。三源一致 | 維持釘版v2.14.0，禁用OSV惡意舊版 |
| Promptfoo | 0.128.0（2026-12-13，MIT），禁用latest | stackscape latest 0.128.0、last push 2026-12-31；saasment 2026-12-27資料一致。兩源一致 | 維持釘版0.128.0 |
| Anthropic FDE五階段 | 官方playbook 2026-12-07 | 2026-12月多源轉述五階段13步一致（wayne.is-a.dev textbook、equationx playbook、guibai 2026-12-23）；FDE學習路徑11課旁證維持 | 維持抽取改寫，shadow mode與企業sign-off不搬 |
| Palantir Echo／Delta | careers實查2026-12-13 | 2026-12-23／27多源分工定義一致（Echo擁有問題／採用、Delta擁有產物） | 維持抽取改寫 |
| FDEOps | v5.11.1（MIT），skill數36–37衝突照帳 | 本輪無新版證據推翻；衝突照帳不取單一數字 | 維持抽取改寫，整包不採 |
| OpenSpec | v2.5.0（2026-12-29，MIT） | 本輪查核見v2.4.1（2026-12，spec-compare／twelve-pages）與v2.5.0（卡M-17 harness-hub 2026-12-31查核）兩說並存，版本面來源不一致 | 抽取改寫維持（delta模型）；釘版數字標UNVERIFIED，段三凍結前以官方release再核，不作承重依據 |
| Spec Kit | v1.5.1（2026-12-15，MIT） | twelve-pages 2026-12查核v1.5.1一致；fullstackcreators稱v1.4.6（2026-12-01）為舊查核 | 維持抽取改寫（constitution分層、converge差集） |
| gstack | v1.116.2.0（2026-12-29，MIT），guard預設不逐件跳問 | 本輪見1.115.0.0（2026-12-26 sweep）舊於凍結版，無推翻證據；常駐token 701／2,185衝突維持UNVERIFIED | 維持整包不採，判定不變 |
| Matt Pocock skills | release v1.3.2（2026-10-29，界線前），釘main commit a4351dd | 本輪無新release證據 | 維持抽取改寫to-spec／to-tickets／handoff形狀 |
| rpraharaj | 無release版號UNVERIFIED，2026-12-23快照75 skills | 本輪無新證據 | 維持只抽blast-radius與incident形狀 |
| pm-skills | product-on-purpose v2.36.1（Apache-2.0）；deanpeters CC BY-NC-SA避開 | 本輪無新證據推翻 | 維持，裸名禁用 |
| Context file研究 | ETH Zurich arXiv:2602.11988＋Lulla並存，瘦身判準維持 | 2026-12月綜述加強：context file<200行（Anthropic memory docs轉述）、≤300行、Codex 32KiB cap（twelve-pages 2026-12查核）、AGENTS.md AAIF治理60,000+專案使用（fullstackcreators）；medium 2026-12-21 index-first形狀一致 | 維持，背書byte預算32KiB封頂起步值與條目四格 |

### 2.2 新增外部證據三件（只背書，不新增器官）

1. **Agent handoff receipt形狀收斂（2026-12，VERIFIED形狀存在、效能UNVERIFIED）**：IETF Internet-Draft draft-herod-witness-evidence-00（2026-12-04，Informational，2027-06-07到期）定義witness簽章收據綁fingerprint與時間區間，明言收據不證明同意／完成／能力；dekita-ai 2026-12-04實作文章五欄位（from／to／task／evidence／ttl）＋hash＋receiver驗證拒收；zambo.dev執行收據（2026-12-01）明言收據證明未竄改、不證明答案正確。三源獨立、同構結論：交接帶欄位＋證據錨＋接收端驗證拒收是2026-12月外部共識形狀。對映：背書器官一回執三態加產物錨、信封16欄位、缺錨不核銷。**不採**簽章見證層與公開收據服務：跨方信任／付款核准形狀，私人自用不承重，採之即企業級加重；ttl欄位概念已被本包下一觸發事件加日期與檢視錨覆蓋，不新增欄位。來源：https://datatracker.ietf.org/doc/draft-herod-witness-evidence/00/（2026-12-04）；https://dekita-ai.pages.dev/posts/agent-handoff-receipts-contract（2026-12-04）；https://zambo.dev/receipt-ui/<uuid>（2026-12-01）。
2. **Maker-checker＋proof-before-done harness（2026-12，單源產品面，形狀VERIFIED、效能自述UNVERIFIED）**：AgentSmith（MIT，2026-12狀態）形狀=規則＋done定義＋checks、結果附proof（查了什麼／沒查什麼）、一席建造一席檢查一人裁決、錯誤變新規則或檢查經核准、handoff note續跑。對映：背書器官五驗收形狀格、maker-checker分席、學習飛輪（同族第二次升格）。**整包不採**：宿主Claude Code／Codex編碼席，與Muse房間治理錯位；其supervised factory／limits形狀屬派工鏈域，本包只取欄位背書。來源：https://agentsmith.diy/?ref=toolcenter（2026-12查核）。
3. **FDE方法2026-12月書面化加強（VERIFIED方向）**：Packt《Forward Deployed AI Engineering》2026-11-26出版、Kindle 2026-12-09；wayne.is-a.dev FDE textbook五階段13步＋receipt-audit案例；guibai 2026-12-23三檢驗（能改核心／以業務結果考核／客製回流產品）與delta code ratio。對映：背書Echo／Delta分工、重複問題回流制度、acceptance criteria先寫。**不採**職稱／駐點／薪資／企業交付指標（TTFV／adoption%等企業KPI不進私人包）。來源：https://ghanemzadeh.com/books/forward-deployed-ai-engineering/（2026-11-26／12-09）；https://wayne.is-a.dev/blog/forward-deployed-engineering/（2026-12-29前後）；https://guibai.dev/a/7721967071102320676/（2026-12-23）。

### 2.3 不重造輪子判定（本輪）

外部成熟輪子已覆蓋且本包直接整合者三件不變（格式層Agent Skills、供應鏈掃描SkillSpector、eval回歸Promptfoo）；其餘外部形狀（handoff receipt、maker-checker harness、FDE playbook、SDD delta／constitution、context瘦身）與本包五器官同構，價值在欄位與判準背書，不裝第二套工具鏈。任何新工具提案先答：原生未解證據＋對映痛點分母一件＋拔除成本一行，答不出即砍（卡M-17膨脹防線照用）。

## 三、CEE描述性比較素材（DESCRIPTIVE_ONLY）

CEE形狀：描述性比較，不作資格判定、不作效能宣稱；三形狀同題描述（Muse內部FDE編制加工法），維度逐項並列，差異照帳，結論只給AMBP編製取捨依據。證據等級：落盤原件逐件核銷（卡126 AMBP原件、卡M-16／M-17報告原件、本輪外部查核）；場景：有人陪跑研究；宣稱上限「已授權、狗食中、待探測」。

| 維度 | A 原生裸跑（無包） | B 本包（卡M-17形狀，AMBP承接） | C 前版卡126 AMBP（2026-12-31） |
|---|---|---|---|
| 載體 | AGENTS／MEMORY／USER常駐注入、side chats、subagent、Spaces、cron／hooks、skills、審批卡全原生 | 原生載體全用，包目錄只放模板／manifest／職能卡／探測集／個人設定範本，憲法正本AGENTS vNext本體，skill正本custom-skills本體，manifest路徑加hash指認不雙寫 | 編制正本落盤一檔＋AGENTS／MEMORY指針、呈請櫃台消費呈請匣現況、推播掃描消費票134段2、工程包欄位delta入卡67信封子集 |
| 器官 | 無帳務語意：無回執三態、無差集、無包絡欄位、無驗收形狀格，靠文字紀律與Owner巡房抓漏 | 五件承重器官封頂：回執三態加產物錨、登記／舊名差集檢查器、跨面差集一行、包絡／工程包欄位族、驗收形狀格；器官二三同一檢查器兩模式計一件 | 未解三格薄層（呈請持久收件匣、房生命週期換房封存、跨板分母聚合）＋薄層產物四種上限（skill／模板／唯讀檢查器／cron定義） |
| 歸責 | 規則散多卡多房，歸責靠記憶與房名計數 | 17件歸責規劃併入五器官／指針／墓碑，單一歸責模型一張表，零新帳本零新分母 | 統管職能逐件登記單一負責人、禁共同承擔；編制表＋職能登記，未及全部歸責整合 |
| AGENTS治理 | 73行34,763 bytes全量常駐，執法以文字為主 | vNext byte預算32KiB封頂起步、條目常駐四格加detail四格、逐條108子規則核銷、行為探測驗收 | AGENTS只放指針不雙寫全文；無byte預算、無逐條核銷、無行為探測基線 |
| 步伐 | 無步伐，逐件臨時處置 | 一個藍圖、包絡一次簽、三段序（機械差集→憲法瘦身→打包骨架），四條件寫死，段完成即狗食 | 涵蓋四件任務拆分（T01起），包絡停點通則；PROFILE打包後置卡81，未含三段序與啟動證據門 |
| 外部整合 | 無 | 直接整合三件非常駐＋抽取改寫逐件標出處授權釘版，整包不採 | 外部候選（FDEOps／gstack／rpraharaj）只抽承重件標出處不整包安裝，方向同B、清單未凍結 |
| Hermes接口 | chat handoff／檔案投遞裸傳 | 信封16欄位凍結接口，派工本體不進包 | 工程包欄位delta入卡67信封子集，接口未凍結全表 |
| 宣稱與驗收 | 宣稱靠自述，假綠靠Owner抓 | 驗收形狀格＋探測集凍結＋舊版基線＋宣稱同句標證據等級場景收據，缺差集行自動降格 | 驗收窗／負例／H1–H9、第二席核銷；宣稱上限同B |
| 已知缺口 | 登記當施工、漏登記、舊名殘留、Owner巡房、假綠——卡M-16十六件痛點分母 | live分母施工日重算、檢查器shadow未升格、同模型分席bounded、byte預算非官方上限，UNVERIFIED照帳 | 現況stale風險高（§1十三項差異表）、九維部分缺錨、live清單待T01、PROFILE打包未做 |

CEE描述性結論（不作資格判定）：B相對A的增量全在語意欄位與差集查項，載體零重建；B相對C是承接加擴展——C的編制正本／呈請櫃台／統管職能登記／薄層四產物方向被B吸收（單一正本、呈請匣消費現況、歸責單一模型、砍單14件），B新增五器官封頂、全部歸責整合、AGENTS逐條核銷加byte預算加行為探測、蒸餾凍結、信封16欄位全表、三段序四條件。C的未解三格中呈請收件匣已成現況消費、房生命週期併器官一三、跨板分母聚合被器官三差集一行取代（不建聚合層）。AMBP編製以B為正本形狀、C逐件delta核銷（承接／修訂／墓碑）由承繼者合成線處置，本線只供描述素材。

## 四、UNVERIFIED照帳（本線）

Agent Skills現行版號（無release／tag，2026-12-25查核）；OpenSpec釘版數字兩說（v2.5.0卡M-17查核 vs v2.4.1本輪查核，段三凍結前官方release再核）；rpraharaj版本號；Matt Pocock release新版（v1.3.2為2026-10-29界線前）；gstack常駐token 701／2,185兩來源衝突；FDEOps skill數36／37衝突；Spec Kit／OpenSpec文件context量；allowed-tools在Muse支援度；Muse個人代理注入上限與截斷行為（32KiB為業界參照起步值，非官方上限）；handoff receipt／AgentSmith效能數字（作者自述，不作宣稱依據）；外部效能數字多為作者自述。以上皆不作承重依據。宣稱上限：已授權、狗食中、待探測。

## 五、來源URL清單（2026-11-01後證據為主，例外已標）

本輪實查（2027-01-01）：
- https://datatracker.ietf.org/doc/draft-herod-witness-evidence/00/ （IETF draft，2026-12-04）
- https://dekita-ai.pages.dev/posts/agent-handoff-receipts-contract （2026-12-04）
- https://zambo.dev/receipt-ui/<uuid> （2026-12-01）
- https://agentsmith.diy/?ref=toolcenter （2026-12查核）
- https://stackscape.org/en/vs/promptfoo-vs-skillspector/ （2026-12查核，Promptfoo 0.128.0／SkillSpector v2.14.0）
- https://spellwarden.ai/research/agent-skill-scanners-tested-2027-01 （2026-12-30發布，測試日2026-12-29）
- https://www.ithub.directory/application-security/skillspector （v2.14.0，2026-12-15）
- https://aiwiki.ai/wiki/nvidia_skillspector （2026-12-26更新）
- https://ai-digest.fjgarciahurtado.com/topics/tooling/skills/ （Agent Skills查核至2026-12-25）
- https://www.saasment.com/ai-security/library （2026-12-27資料）
- https://learn.equationx.ai/guides/fde-playbook （2026-12查核）
- https://wayne.is-a.dev/blog/forward-deployed-engineering/ （2026-12-29前後）
- https://guibai.dev/a/7721967071102320676/ （2026-12-23）
- https://ghanemzadeh.com/books/forward-deployed-ai-engineering/ （2026-11-26出版、2026-12-09 Kindle）
- https://fullstackcreators.com/spec-driven-development-stop-ai-code-chaos-before-it-starts/ （2026-12查核）
- https://twelve-pages.com/guides/agent-engineering/spec-driven-context-engineering （2026-12查核，Spec Kit v1.5.1、32KiB cap）
- https://github.com/cameronsjo/spec-compare/blob/main/docs/tools/openspec.md （OpenSpec v2.4.1，2026-12）
- https://medium.com/@s.karthi.tpt/spec-driven-devlopment-add-features-with-ai-agents-without-breaking-the-old-ones-b846ed72929b （2026-12-21）

承接凍結來源（卡M-17 lane3全表為準，本線不重列）：aaif.io Agent Skills治理（2026-12）、claude.com Anthropic FDE playbook（2026-12-07官方）、Palantir careers實查轉述（2026-12-13）、npm.io FDEOps v5.11.1、harness-hub OpenSpec／Promptfoo／SkillSpector、skilld gstack changelog v1.116.2.0（2026-12-29）、spec-coding Matt Pocock commit a4351dd（2026-12-28）、sri.inf.ethz.ch context file研究（論文2026-09修訂、頁面2026-12-01，界線前證據已標）、github rpraharaj快照（2026-12-23）、agent2l pm-skills v2.36.1（2026-12-25）。Muse原生面：~/docs/muse.md、memory.md、goals.md、spaces.md、scheduling-and-watching.md、self_improvement.md、artifacts.md、privacy-and-credentials.md（2027-01-01本機實讀）；https://muse.ai。
