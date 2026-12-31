# STACK 依賴宣告（只宣告宿主原語需求，不做獨立產品；多宿主資格化不涵蓋）
必需原語（缺一降級宣告）：
- 常駐上下文注入（AGENTS.md 憲法檔，byte 封頂 32KiB 起步值，非官方上限）
- 按需載入 skill（Agent Skills 格式 SKILL.md，約100 tokens/skill 宣告面）
- 子代理／fresh context 分席（maker-checker；同模型 bounded 明標）
- 房間／聊天承接面（承接房、呈請匣、核准代按匣、工票執行追蹤為宿主載體，本包只給語意欄位）
- 看板 artifact（卡面記帳；派工執行狀態正本在宿主/Hermes Kanban，一事一正本不雙寫）
- 本地檔案系統＋Python 3 標準庫（唯讀檢查器與驗包腳本，無網路、無狀態）
加值原語（缺失不擋，降級照帳）：
- SkillSpector v2.14.0（外來 skill 進場掃描，非常駐；具名未接線：prompt-writing 掃描收據待補、baseline 例外照帳，非已掃）
- Promptfoo 0.128.0（改版回歸探測可選執行面，非常駐，禁用 latest；具名未接線：包內無設定件，探測人工判讀）
缺原語降級：無子代理→maker-checker 退化為同席自查，宣稱降格並照帳；無看板→卡面退化為檔案登記帳，差集一行照跑；
無常駐注入→憲法退化為按需讀取，行為探測重跑才可宣稱。
工作流主鏈（宿主資產非包內，缺件降級照帳，卡M-27 補宣告）：
- AES／CKRS／AMBP／SBB：憲法觸發前提；無此工具鏈時四比對與三線退文字版照跑、宣稱降格，不懸空停工。
- Codex（外部施工席）：AES 形狀正本在宿主技能；無 Codex 時外部施工停該分支、內部件照跑。
- Hermes（派工）：只信封 E01–E20 接口；無 Hermes 時信封照填、派工退人工貼票。
- prompt-writing 載入失敗：票面照 external_agent_handoff 續跑，只退該技能件宣稱。
