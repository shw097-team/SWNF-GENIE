# 卡M-19 線3 外部／SBB delta＋blueprint／CEE／fde-assure 驗收形狀（備票前研究）

日期：2027-01-01（（Owner 時區））。研究抬頭：備票前研究。承繼者：《Muse FGA設計師》。本線只研究、不施工、不呈請、不掛選項；產出供卡M-19 備票包承接。
主輸入核銷：卡M-18 AMBP（指紋卡M-18-20270101-v1）§2／§3／§4／§5／§8 原件實讀；~/workspace/card-m18-research/lane3-external-sbb.md（21,295 bytes）全讀；blueprint 四 PACK＋dag.tsv＋bundle.json 本線重算核銷（見 §2）；卡M-16（指紋卡M-16-20270101-v1）、卡M-17（指紋卡M-17-20270101-v1，純研究，呈請 P-20270101-001 已撤回照帳不用）承接不重跑；~/docs/ 原生文件與 pa-ases-blueprint-compile／comparative-evaluation／fde-assure 三 SKILL.md 實讀。
定界：Muse 內部專用、無向外延伸；Hermes 只信封接口（16 欄位族 19 格 E01–E19）；NATIVE FIRST 更正版；輕量私用、私人夠用五條件、零裁決、最快狗食；文字全名 SWNF_GENIE、GENIE_MAKER、SWNF_GENIE總設計師。
宣稱上限：已授權、狗食中、待探測（證據等級：落盤原件逐件核銷＋本線 digest 重算＋原生文件實讀；場景：有人陪跑研究）。
SBB原生查核：宿主=Muse Spark 1.3（Meta personal agent，~/docs/ 官方文件本機實讀）；官方來源=https://muse.ai（查核日期2026-12-31）；查詢詞="Agent Skills standard / SkillSpector v2.14.0 / Promptfoo 0.128.0 / Anthropic FDE playbook / Palantir Echo Delta / FDEOps / OpenSpec / spec-kit / gstack / handoff receipt witness evidence December 2026 / maker-checker proof-before-done December 2026 / context file 32KiB December 2026"；判定=部分解→票只做delta

## 總判決（本線，高信心度）

SBB delta 零形狀變更：五器官四件「原生＋薄建造」（原生有載體無帳務語意，票只做欄位形狀／模板／查項）、一件「須建造（薄）」（器官五無原生 eval，輕量探測收據＋Promptfoo 0.128.0 可選回歸）；載體層（AGENTS 常駐、custom-skills、子代理／房、看板 artifact、呈請匣房）全原生已解，備票包不得出現重建載體的任務。卡M-18 外部 delta（蒸餾凍結、背書三件、不採整包）逐件維持，UNVERIFIED 照帳不作承重依據。blueprint bundle 本線重算五檔 sha256＋content_digest＋bundle_digest 全符，scope_state=HOLD 照帳：備票包只能以「研究錨＋digest」引用，解 HOLD 必須走 Owner accept 後 revise 新 revision（不得原地改 HOLD 檔）。dag 與 AMBP TASK LIST 任務集完全對映（17 件同號），一處依賴縫須在備票包縫死：T3.1 只依賴 T2.5，T2.6 歸責對映不在段三啟動依賴內（見 §2）。CEE 只給描述性一行，不作資格／優越性／release gate。fde-assure 驗收形狀照器官五欄位落地：assure 判決解析 JSON、不看 exit code，maker-checker fresh context 分席，探測收據形狀寫死（見 §4）。

## §1 SBB delta 核銷（逐器官＋載體）

判定枚舉三級：原生已解（不建造）／原生＋薄建造（只做語意 delta）／須建造（薄）（原生無面，薄建造或成熟外部輪子）。本線不重跑全網搜尋；外部件以卡M-18 lane3 2027-01-01 重查為準逐件核銷維持與否。

| 器官／載體 | Muse 原生面（證據錨） | 判定 | 票只做 delta | 重造禁區 |
|---|---|---|---|---|
| 器官一 回執三態加產物錨 | 子代理 spawn／send／list＋背景 handoff 自動回流、chat 訊息、workspace 落盤、artifact 讀回（~/docs/muse.md；本輪三線派工即活證據） | 原生＋薄建造 | 三態枚舉欄位形狀（已收件登記／已開工附施工房 chat_id／已完工核銷附產物錨路徑加行號或讀回＋未做項一行＋下一觸發事件加日期）＋模板＋檢查器回執錨 WARN | 第二交接系統、狀態表、簽章見證層、常駐核銷席 |
| 器官二 登記／舊名差集檢查器 | exec 實跑、workspace 檔案、chief-ticket-checks 已狗食 shadow（scripts 三支本線實查在盤，spec 1.3.3） | 原生＋薄建造 | 唯讀八查項併 chief-ticket-checks 同一 spec 升版（含研究抬頭一致性），shadow WARN、收據 FORMAT_PASS_ONLY，不宣稱機械攔截 | 新檢查器本體、新排程／watcher、自動寫常設、自動改名、盤點常駐維護 |
| 器官三 跨面差集一行 | cron／hooks、Goals／tracking、Spaces 投影、memory_search、房名計數（~/docs/scheduling-and-watching.md、goals.md、spaces.md） | 原生＋薄建造 | 差集一行格式（組成計數＋正本版本日期引用＋點名指針）掛三既有觸發順跑，report-only | watcher／daemon、跨板聚合層、三燈儀表擴張、自動封存／改房名 |
| 器官四 包絡／工程包欄位族 | permissions preapprove／approval card 真門、選項卡、Secure Vault（~/docs/privacy-and-credentials.md） | 原生＋薄建造 | 工程包四欄＋簽後動作枚舉＋不含清單＋波及半徑＋回滾觸發＋accept 綁指紋＋信封 E01–E19 欄位模板與欄位非空查項；零新簽核點 | 第二簽核點、逐段回簽、審批引擎、代按擴權 |
| 器官五 驗收形狀格 | exec 實跑、artifact 讀回；~/docs/ 全集無原生 eval 面 | 須建造（薄） | 輕量探測收據形狀（預寫預期改版前凍結／舊版基線錨／場景／收據錨／宣稱措辭同句／殘餘照帳／回滾觸發）＋maker-checker fresh context；Promptfoo 0.128.0 可選回歸、非常駐、不進日常票 | 宣稱攔截器、平台型 evals、雙重 ACCEPT、企業證據門 |
| 載體：AGENTS 常駐注入 | AGENTS.md／MEMORY.md／USER.md 常駐＋detail 下沉（本體 73 行、34,763 bytes 照 AMBP 實查） | 原生已解 | 只做 byte 預算（32 KiB 封頂起步）與條目四格內容治理 | 第二份憲法副本、包內憲法檔 |
| 載體：custom-skills | SKILL.md 格式在用，Agent Skills 標準格式落點 | 原生已解 | 蒸餾 skill 內容（五步程序＋凍結八欄） | 新 skill runtime、整包外來技能 |
| 載體：子代理／房 | side chats＋subagent 分席派工、房名計數 | 原生已解 | 席位職能卡六頁語意（一席一頁、按需叫來、maker 與 checker 永不同席、同模型 bounded 明標） | 常駐多席人格、調度引擎 |
| 載體：看板 artifact | Muse Space 看板記帳／發號／核銷（過渡形狀照帳） | 原生已解 | 卡面欄位與差集消費，不建新看板 | 跨板聚合層、新帳本 |
| 載體：呈請匣房 | 呈請匣唯一簽核面＋登記帳現況消費 | 原生已解 | 呈請包欄位形狀（白話／簽後動作／不含／指紋綁定） | 新簽核系統／櫃台載體變更 |
| 載體：manifest／打包 | workspace 檔案＋.zip 匯出面 | 原生＋薄建造 | manifest.yaml 路徑加 hash 指認、打包時重算、STACK 只宣告依賴；包目錄段三建立（本線實查 ~/workspace/muse-fde-profile-team/ 不存在，照帳） | 安裝引擎、manifest 常駐維護、雙寫副本 |

SBB 總判定：部分解→票只做delta。額外建造合法範圍＝帳務語意、信封欄位、打包清單、輕量探測收據；重建原生載體的任務一律砍，提案者負承重證明（對映痛點分母一件＋原生未解證據＋拔除成本一行）。

### 外部 delta 逐件核銷（維持／UNVERIFIED）

| 件 | 處置 | 核銷 |
|---|---|---|
| Agent Skills 標準格式（直接整合、非常駐） | 維持 | 版號 UNVERIFIED 照帳（無 release／tag，allowed-tools experimental）；只作格式層 |
| SkillSpector v2.14.0（Apache-2.0） | 維持釘版 | 三源一致（卡M-18 lane3）；外來 skill 進場掃描，分數不作安全宣稱，禁用 OSV 惡意舊版 |
| Promptfoo 0.128.0（MIT） | 維持釘版 | 兩源一致；可選回歸執行面，禁用 latest，不進日常票 |
| Anthropic FDE 五階段／Palantir Echo-Delta | 維持抽取改寫 | shadow mode、企業 sign-off、職稱／駐點／企業 KPI 不搬 |
| FDEOps v5.11.1／gstack v1.116.2.0／Matt Pocock（釘 commit a4351dd）／rpraharaj／pm-skills v2.36.1 | 維持抽取改寫、整包不採 | FDEOps skill 數 36–37 衝突、gstack 常駐 token 701／2,185 衝突、rpraharaj 無版號、Matt Pocock 新版未查——全 UNVERIFIED 照帳，不作承重依據 |
| OpenSpec（delta 模型抽取） | 維持抽取、釘版 UNVERIFIED | v2.5.0 與 v2.4.1 兩說並存；段三凍結前官方 release 再核，核銷動作寫入 T3.1 驗收探測，不作承重依據 |
| Spec Kit v1.5.1 | 維持抽取改寫 | constitution 分層、converge 差集 |
| context file 瘦身研究 | 維持背書 | <200 行／32 KiB cap 參照背書 byte 預算；Muse 注入上限無官方文件，32 KiB 是起步封頂非官方上限，照帳 |
| 背書三件（handoff receipt 多源收斂／AgentSmith maker-checker＋proof-before-done／context 瘦身綜述） | 維持只背書 | 不新增器官、不採簽章見證層、不整包 AgentSmith（宿主錯位）；效能數字作者自述 UNVERIFIED |
| 不採整包五件（gstack／Matt Pocock／FDEOps／rpraharaj／pm-skills） | 維持不採 | 常駐成本 701 至約 9,700 tokens 換重疊器官、雙帳、宿主錯位 |

## §2 blueprint bundle 承接（HOLD 引用與解 HOLD）

本線重算核銷（2027-01-01）：四 PACK＋dag.tsv 五檔 sha256 與 bundle.json files 逐一相符；content_digest 相符；bundle_digest 相符。bundle 欄位：mission_id=card-m18-muse-fde-profile-team、revision=2027.01.01-m18-1（字串，合約）、base_ref=aes-agents-md-upgrade-20261231/bundle-v1-superseded、acceptance_ref=ambp:card-m18-20270101-v1、scope_ref=muse-internal-only/1、scope_state=HOLD。目錄成員恰六檔（bundle.json＋四 PACK＋dag.tsv），無 UNEXPECTED_MEMBER。四 PACK 為薄投影（240–459 bytes），正本是卡M-18 AMBP；投影與 AMBP 衝突時以 AMBP 為準，備票包引用 PACK 只作索引不作規格來源（blueprint-compile 合約：只投影、不另創第二份行為規格）。

備票包引用方式（寫死）：引用句帶 bundle 路徑＋revision＋bundle_digest（db7dbff8…）＋scope_state=HOLD＋acceptance_ref；HOLD 期間 bundle 只作研究錨，任何施工任務不得以 HOLD bundle 為授權依據，執行閘門會擋（blueprint-compile SKILL：HOLD 會被執行閘門擋下）。

解 HOLD 條件（accept 後施工房執行，缺一不解）：
1. Owner accept 卡M-19 呈請包（新編號新指紋，accept 綁指紋含三段範圍表＋領號回填後票號欄）；已撤回 P-20270101-001 不得援引。
2. 票號領號回填完成（承接席建卡領號、票號＝卡號、同輪回填、重算呈請指紋），佔位號清零。
3. 以 revise 產新 revision bundle（scope_state=OPEN、base_ref=舊 bundle_digest 全文、acceptance_ref 更新為卡M-19 指紋），舊 HOLD bundle 原檔保留不動；新 bundle 先算 content_digest 再算 bundle_digest，五檔 sha256 重算逐一比對，目錄成員仍恰六檔。
4. 施工房開工前跑 fde-assure readiness（bundle／Oracle／exact set／write scope 一致），任一缺→HOLD、禁止該切片新效果。
5. 段間實質改形狀（器官增刪、正本移位、範圍擴出、憲法判準實質改義）→指紋失效停呈重簽，bundle 同步 revise 新 revision，不原地改。

dag 與 AMBP TASK LIST 對映：任務集 17 件同號全對映（T1.1–T1.5／T2.1–T2.6／T3.1–T3.6），無多無少；depends_on 全存在於表內、無依賴留空（合約）；段內序與 AMBP §5 一致（段一 T1.1→T1.2→T1.3／T1.4／T1.5 平行；段二 T2.4 依 T2.2＋T2.3 保證基線先於寫入；段三 T3.6 依 T3.4＋T3.5）。一處縫：T3.1 只依賴 T2.5，T2.6（歸責條目對映）不在段三啟動依賴內，dag 形狀允許 T2.6 未完先進段三，與 AMBP「段二出口」語意有落差。備票包縫法（二選一寫死，建議前者）：段二出口閘明寫 T2.1–T2.6 全完＋行為探測不低於基線＋段三啟動門三數（3 件真內部施工回執三態齊＋連續三差集窗假綠 0＋同窗 Owner 先發現缺口 0）全過，段三才啟動；或 revise dag 使 T3.1 depends_on=T2.5,T2.6。段三啟動門三數是狗食證據門、不在 dag 內，備票包必須以文字閘寫死，不得只靠 dag 依賴宣稱段序成立。dag 無 write_scope／expected 欄（合約選填），波及半徑與預期由票面工程包欄位承載，不另補欄。

## §3 CEE 描述性比較（一行版）

CEE（DESCRIPTIVE_ONLY，不作資格判定／優越性宣稱／release gate，缺 telemetry 記 null 不補 0）：原生裸跑的增量缺口＝載體全有、帳務語意全無（靠 Owner 巡房抓漏）；本包增量全在語意欄位與差集查項、載體零重建（五器官封頂＋歸責整合＋AGENTS 逐條核銷加 byte 預算加行為探測＋蒸餾凍結＋信封 E01–E19＋三段序四條件）；卡126 前版方向（單一正本、呈請匣消費現況、歸責單一模型）已被本包吸收，其未解三格中跨板分母聚合由器官三差集一行取代、不建聚合層，前版形狀逐件墓碑照 AMBP §10。

## §4 fde-assure 驗收設計（照器官五欄位）

形狀總則：每段 maker 施工、checker fresh context 逐條核銷（不承接 maker 結論、施工席不自驗、同模型分席明標 bounded）；探測集由非施工席改版前凍結、舊版基線先量；assure 判決解析 JSON 欄位、不看 exit code（HOLD 可 exit 0，exit 只作輔助 raw 記錄）；本地結果標 TEST_ENV_ONLY，不自簽正式 verdict、不宣稱 J5／正式資格；失敗 raw 與未解 finding 原樣保留，不用新 PASS 掩蓋；證據不跨宿主、不跨版本借用。

開工前 readiness（每段開工、段三解 HOLD 後首跑）：expected／fixture／Oracle 與 write scope 一致才開工；機械化時跑 `python -m pa_ases assure-readiness --bundle <bundle> --oracle <oracle.json> --exact <ids> --subject <subject>`，exact set＝該段 TASK LIST 任務號全集（段一 T1.1–T1.5、段二 T2.1–T2.6、段三 T3.1–T3.6）；任一必要項缺→判決 HOLD、禁止該切片新效果，停該分支照帳、不逐件問裁決。

完成後判定（合取，缺一不過）：exact set 與要求完全相等；每案自有 raw 且 exit==0（raw 記錄，非判決依據）；subject tree digest 與本次同件；expected 與凍結 Oracle 相同；skipped／expected_echo_only／tamper／stale／foreign 一律拒。機械化時跑 assure-run＋assure-consume，判決讀 receipt JSON 的 verdict／findings 欄位解析，不以 exit code 判過。段驗收探測照 AMBP §5：段一負例八類各至少一件抓取率 100%＋真件差集三窗假綠 0；段二六族探測（歸責／呈請／宣稱／真門／訂記憶／開房凍結）新鮮上下文不低於舊版基線、byte 只報成本；段三乾淨實例重裝五器官行為不低於基線＋manifest 差集零＋信封真件走通。探測低於基線→回滾該段＋RCA，不拖其他段；宣稱無收據自動降「已授權、狗食中、待探測」。

探測收據形狀（逐件必填，缺欄不核銷）：任務號（領號回填後真號）／段別／探測集版本＋基線錨／預寫預期（凍結時點）／場景（有人陪跑／乾淨實例／fresh context）／maker 席＋checker 席（bounded 明標）／assure receipt JSON 路徑＋verdict 欄位值／raw 路徑（stdout／stderr hash）／產物錨（路徑加行號或讀回結果）／未做項一行／殘餘照帳行／回滾觸發命中與否／宣稱措辭（證據等級＋場景＋收據同句）。回執三態連動：收據齊且 verdict 過才發已完工核銷附產物錨，缺錨不核銷不封存、末端計數不減。

## UNVERIFIED 照帳（本線）

OpenSpec 釘版 v2.5.0／v2.4.1 兩說（段三 T3.1 凍結前官方 release 再核）；Agent Skills 版號與 allowed-tools 支援度；rpraharaj 版號；Matt Pocock 新版；gstack 常駐 token 701／2,185 衝突；FDEOps skill 數 36／37 衝突；Muse 注入上限與截斷行為（32 KiB 起步封頂非官方上限）；外部效能數字作者自述；檢查器 shadow 未升格（WARN／FORMAT_PASS_ONLY，禁機械攔截措辭）；同模型分席 bounded；AES 宿主缺陷照帳（doctor OPERATIONAL_WITH_KNOWN_AES_DEFECT、host probe BLOCKED_HOST_CAPABILITY、TEST_ENV_ONLY）；live 分母施工日重算。宣稱上限：已授權、狗食中、待探測。

## 出口自查

四表未發現例外；宣稱上限：已授權、狗食中、待探測。本線不施工不呈請，SBB 判定部分解→票只做delta，blueprint HOLD 照帳引用，CEE 描述性不作門，assure 判決解析 JSON 不看 exit code。
