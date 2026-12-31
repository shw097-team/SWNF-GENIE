# Muse FGA PROFILE TEAM（內部打包骨架）

Muse FGA v1.2.0（卡M-27 十二面審查＋營運實測＋缺口修補，指紋卡M-27-20270101-v1，supersede 卡M-26-20270101-v1；施工正本卡M-25 AMBP，整合卡M-24 RCA）。
Muse 內部專用、無對外延伸、.zip 只作內部匯出重裝。五承重面四機制（回執三態、差集檢查器兩模式計一機制、
包絡欄位族、驗收形狀格）；容錯非防錯，單項不過只退該項；證據只封頂宣稱、不擋啟動。
宣稱上限：已授權、狗食中、待探測。文字全名：SWNF_GENIE、GENIE_MAKER、SWNF_GENIE總設計師、Muse FGA。無錨不推、無錨不擋（出口 token＋門出生證明）。
計數分母只認卡M-25 §0 計數凍結表（模板7件、信封E01–E20、歸責R01–R16、痛點16+delta、
查項8+6=14、探測六面12題v3、entries=manifest登記數、zip檔數=entries+manifest本體），報告只引用不自算。

三分類（卡M-25 §2）：正本（活的、單一，引用只准正本路徑：憲法 `~/AGENTS.md`、
detail 本目錄 `AGENTS-detail.md`、檢查器 `~/workspace/custom-skills/chief-ticket-checks/`、
蒸餾 skill `~/workspace/custom-skills/muse-fde-distill/`、寫票面 skill
`~/workspace/custom-skills/prompt-writing/`、邊界判準 skill
`~/workspace/custom-skills/external_agent_handoff/`）、歸檔副本（凍結＋hash＋日期＋非正本標、
永不回寫、遮蔽照帳）、匯出快照（.zip 內 collected/）。manifest 以路徑＋hash 指認。

## 包結構表（核心件全集，歸檔目錄見下方索引；新增檔先入本表升指紋才准進包，包目錄實檔對本表差集逐件點名）

| 檔 | 用途 |
|---|---|
| README.md | 本檔：定位、計數凍結引用、結構表全集 |
| AGENTS-detail.md | detail 正本（墓碑/精確參數/分家/執法總表/逐條四格索引） |
| REINSTALL.md | 重裝步驟（人工照步，無安裝引擎） |
| STACK.md | 宿主原語依賴宣告與缺原語降級 |
| DISTILLATION-FROZEN.md | 蒸餾清單凍結（八欄語意判準） |
| personal.example.md | 個人設定範本（只留參數名，預設填（填回）） |
| personal-mapping.md | 個人設定分家三格 |
| manifest.yaml | 打包門重算清單（指紋綁 entries hash 集） |
| seats/01-接洽.md … seats/06-呈現.md | 席位職能卡六席（逐席專屬產物錨與停點） |
| templates/工程包.md、呈請包.md、回執.md、HANDOFF.md、原意一頁.md、探測集.md、信封E01-E20.md | 模板 7 件 |
| probes/probe-set-frozen.json | 重裝探測集（五承重面逐面2/2） |
| scripts/verify_package.py | 唯讀驗包（hash差集/結構/個人真值掃描含collected） |
| collected/（僅匯出 .zip 內） | 憲法/checker（含tests）/distill/prompt-writing/external_agent_handoff 匯出快照，非第二正本 |

## 母資料夾歸檔索引（2027-01-01 Owner 定界：交付入母、全部資料歸檔）

- `research/`：卡M-16 九維鑑定、卡M-17 設計開發規劃、卡M-20 審查驗收、卡M-24 全部問題報告 RCA、實跑檢測＋lanes-m16／lanes-m17 三線附件。
- `ambp/`：卡M-25 AMBP 修補升級（現行施工正本）、卡M-21／卡M-18 AMBP（墓碑，已 supersede）＋lanes-m18 三線與 blueprint。
- `delivery/`：卡M-19 備票包、卡M-22 施工交付、卡M-26 施工交付（v1.1.0）、卡M-27 十二面審查修補交付（v1.2.0）、SkillSpector 收據三件、違規報告（卡M-17 誤標）＋lanes-m19、stage1／stage2／stage3 段交付。
- 原件保留於 your_files 與 card-m* 目錄；母內為歸檔副本，個人真值（姓名、時區、uuid、家目錄路徑）已遮蔽，遮蔽照帳。
- 指紋卡M-27-20270101-v1／版本 v1.2.0（十二面審查修補：重裝四技能齊裝、探測v3、檢查器假綠窄修、驗包全檔掃描）；宣稱上限已授權、狗食中、待探測。
- 母根【卡152歸檔索引指針】為歸檔指針件（PC 路徑明標例外），件數以 manifest 為準。
