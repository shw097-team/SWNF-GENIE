# T3.5 個人設定分家三格（逐件有格，爭議預設不進包）
| 件 | 格 | 落點 |
|---|---|---|
| AGENTS vNext 憲法判準 | 進包（指針＋hash，正本在宿主） | manifest collected/AGENTS.md（匯出快照） |
| AGENTS-detail（墓碑/精確參數/執法總表） | 進包（包根正本） | 包目錄 AGENTS-detail.md（正本，無 collected 副本） |
| prompt-writing 寫票面技能 | 進包（指針＋hash） | manifest collected/prompt-writing/ |
| external_agent_handoff 邊界判準技能 | 進包（指針＋hash，卡M-27 補入） | manifest collected/external_agent_handoff/ |
| chief-ticket-checks 檢查器 | 進包（指針＋hash，唯讀 shadow） | manifest collected/chief-ticket-checks/ |
| muse-fde-distill skill | 進包（指針＋hash） | manifest collected/muse-fde-distill/ |
| 席位職能卡六頁、模板7件（含信封E01-E20）、蒸餾凍結清單、探測集、manifest、STACK、驗包腳本 | 進包（本目錄正本） | seats/ templates/ probes/ scripts/ |
| 個人設定範本（參數名） | 進包 | personal.example.md |
| 使用者姓名/時區真值、助理名/頭像、專案狀態與供應帳、個人史實 | 個人設定（真值不進包） | USER.md／MEMORY.md／IDENTITY.md／memory/ |
| 憑證值 | 個人設定（永不落檔） | Secure Vault |
| PC 背景排程無窗、查 Codex 房 log、Hermes 路由、SQS 順序、三池止血 | 他域指針（憲法一行＋detail 正本） | AGENTS.md 第六段指針表 |
| Hermes 派工本體 | 他域指針（只信封 E01–E20 接口） | templates/信封E01-E20.md |
打包前掃個人真值樣式含 collected 全檔（scripts/verify_package.py），掃描面全集等於包全集才准零命中宣稱；命中只退該件匯出宣稱。
