# 【卡M-22】施工交付：MUSE-FDE PROFILE TEAM 修補升級＋自實測＋實跑＋驗收

日期：2027-01-01（Asia/Taipei）。承接席：《Muse FGA設計師》（chat 1b18df8a）。
授權：Owner 2027-01-01 01:38 原令，照卡M-21 AMBP（指紋卡M-21-20270101-v1）delta 對映表全量施工。
宣稱上限：已授權、狗食中、待探測（證據等級：實跑收據＋checker 席 bounded 核銷；場景：本施工房合成探測＋真實狀態 manifest，真票狗食未跑）。
計數分母只認卡M-21 §0 計數凍結表：五承重面四機制／歸責 R01–R16／痛點 16+delta 第17件（第18件為第7件變體不另計）／模板7件／信封 E01–E20／查項8+4=12／entries=33、zip檔數=entries+manifest本體=34。
容錯：單項不過只退該項、其餘照跑，失敗件入分母；真門 fail-closed 只停該分支。
回滾錨：~/workspace/card-m22-construction/snapshot/（AGENTS 66a27f60…、detail fb0db678…、zip 2fd5834d…、檢查器與包全目錄快照）。

## 產物錨（逐件）

- 檢查器：~/workspace/custom-skills/chief-ticket-checks/scripts/check_registry_diff.py（八查項+四掃描，spec 1.5.0，allowlist 1.0）；SKILL.md allowed-tools 補 check_registry_diff.py，觸發表更新。
- 憲法：~/AGENTS.md 28,798 bytes（封頂32,768內），47 bullet 例外格47/47、執法47/47、指針47/47（第n條→detail AG-n/L(68+n)）；「照下表」改「照下列」；detail 正本移入包目錄。
- detail：~/workspace/muse-fde-profile-team/AGENTS-detail.md（逐條四格索引47行、個人真值脫敏）；舊位置墓碑 stub。
- 包：~/workspace/muse-fde-profile-team/（結構表全集入 README、信封E01-E20、範本無真值、蒸餾八欄語意處置、席卡逐席專屬產物錨/停點、探測集五面逐面2/2）；manifest 指紋卡M-22-20270101-v1 綁 entries_hash；zip ~/workspace/muse-fde-profile-team-export.zip。
- 段一交付檔補寫：~/workspace/card-m19-stage1/T1-段一完工交付-補寫.md（明標補寫日期與依據 hash）。

## delta 對映逐件核銷（卡M-20 14件＋缺口6件＋容錯）

| 件 | 處置 | 探測證據 |
|---|---|---|
| 1 差集一行六組成 | diff_line 六組成+正本版本日期+點名指針+採集時間/來源hash，缺採集錨UNVERIFIED不報數 | canary D-single-cell/D-no-collection；真實狀態差集一行 |
| 2 八查項補齊 | 基線錨/指針存活/byte/manifest hash 補實作，allowed-tools 補腳本 | canary 八查項正負例、byte 32768/32769邊界、指針空行/關鍵詞 |
| 3 缺欄靜默 | 必填欄缺失/null/空清單/錯型別逐查項UNVERIFIED點名 | canary F-missing/null/empty/wrongtype，一欄manifest禁全PASS |
| 4 子字串語意盲 | 否定/引用/墓碑鄰近判定、抬頭出口語意、錨須日期/事件、房名結構、登記拖未做動詞 | canary 對抗語料 N1-negation/N2-tombstone-smuggle/N8-header-negation/N4-verb/N6-scattered |
| 5 歸責分母 | R01–R16 入 spec、重複件點名、引用件數 exact match、reported_counts 對凍結表 | canary R-dup/R-count |
| 6 AGENTS四格 | 例外格47/47補齊附理由、指針47/47、detail四格索引47行、byte一套分類法逐族實測（下） | parser 實查+指針行號內容抽查（checker席） |
| 7 段一交付檔 | 補寫檔明標補寫日期+依據hash | 段出口清單對目錄實檔 |
| 8 啟動門/指紋 | 三條件半照卡M-21、證據門窄掃、指紋綁內容升版 | canary S3-gate；manifest entries_hash |
| 9 蒸餾自打 | 八欄語意判準、不進包無落點、Agent Skills格式層引用、缺收據停清單照帳 | DISTILLATION-FROZEN 逐件；植入缺釘版件只退該件（checker席） |
| 10 個人真值掃描 | 含collected全檔、樣式擴族（時區/姓名literal/家目錄/chat_id）、範本填（填回）、掃描面全集才准零命中 | verify PASS scanned=34；植入email+時區到collected被抓 FAIL |
| 11 實跑收據三件 | 本報告 manifest路徑+receipt_line+input hash（下） | 收據複跑 exact match |
| 12 指紋綁內容 | entries_hash 綁 hash 集、改任一檔 verify 點名 | verify entries_hash 複算；植入篡改 FAIL |
| 13 票號佔位 | 任務識別與領號分欄、三種佔位變體WARN、HOLD無收據降宣稱 | canary T-placeholder-0/1/2、HOLD |
| 14 超範圍小件 | 結構表全集、entries公式、席卡逐席落字、detail進包 | verify 結構差集+席卡專屬錨不重複 |
| 缺口1-6 | 條件三降格/查項補齊/凍結表/四掃描/抬頭口徑+allowed-tools/宣稱上限不動 | 同上逐件 |
| 容錯原則 | 單查項不過只退該項、真門只停該分支 | canary T-fault-tolerant（1 WARN+11 PASS） |

byte 逐族實測（delta收據，族分配為目標非核銷依據）：檔頭1557／一、身分與槽位 5,630／二、五道門判準 9,482／三、回執與宣稱 4,311／四、呈現與無障礙 3,032／五、升級與學習 1,837／六、指針表 2,949，總量28,798≤32,768。

## 痛點 16+delta 逐件重跑（分母凍結表）

機械 shadow 真點名（差集一行照規格後重算）：漏登記、舊名殘留、抬頭誤標、登記無錨、雙向對不上、差集一行、訂記憶無錨、宣稱裸宣稱、證據門句式、開房shape凍結——四掃描落地後文字紀律4件升 shadow 點名（仍無機械攔截明標）。
欄位退回（有程式退回機制者）：呈請缺欄、信封缺格、票號佔位、manifest hash不符擋匯出宣稱；其餘欄位件（無AMBP/波及半徑/設定語意/自啟形狀）屬模板欄位+文字紀律，明標入分母不混入實跑結果。
行為探測：假綠（探測逐面2/2 exact、教考分離明標）。
採集面照帳：手填 manifest 證明邏輯對、不證明帳面一致；真票狗食未跑 UNVERIFIED。

## 實跑收據三件

- manifest 路徑：~/workspace/muse-fde-profile-team/manifest.yaml（entries=33，entries_hash 見檔）＋檢查器輸入 ~/workspace/card-m22-construction/real-manifest.json
- receipt_line：RECEIPT checker=check_registry_diff verdict=PASS label=FORMAT_PASS_ONLY input_sha256=622e8904c68216998303d3797cb61efc96fd71dc18ef213299bdebaea0a3dce9 spec=1.5.0 version=1.5.0 mode=shadow time=2027-01-01T01:46:43+08:00
- 差集一行：差集一行（report-only）：呈請匣待簽=1；代按匣待核准=0；執行中=1；假綠=0；缺登=0；斷指針=0；正本=卡M-22施工實查@2027-01-01；點名清單=~/workspace/your_files/【卡M-22】施工交付_MUSE-FDE_PROFILE_TEAM_2027-01-01.md；採集=2027-01-01T01:46:41+08:00；來源hash=32e18b967657
- checker席（bounded）核銷：21件中成立18、部分成立1（缺漏6三條例外理由已於本交付前補齊並複跑）、UNVERIFIED 1（缺漏11交付檔，本文即交付）、附殘餘成立1（缺漏9掃描收據缺）；canary 41/41、驗包原地+乾淨解壓PASS、對抗植入逐處點名、誤報0。
- input hash 綁輸入 manifest 本體：receipt input_sha256 對 real-manifest.json 複跑判決與計數 exact match（checker席複跑）。

## 驗收（私人夠用五條件逐條）

1. 不假完成：成立（宣稱封頂、殘餘照帳、缺收據件停清單明標）。
2. 功能實測綠：部分成立（canary 41/41、verify原地+乾淨解壓PASS、真實狀態12/12、植入負例FAIL；真票狗食未跑照帳）。
3. 可追溯可回滾：成立（改版前快照+hash、指紋綁entries_hash、delta逐件）。
4. 殘餘誠實列清：成立（未做項一行見下）。
5. 宣稱不超標：成立（上限已授權、狗食中、待探測；三數字未齊不宣稱根治）。

未做項一行：真票狗食未跑、SkillSpector掃描收據與第二席蒸餾核銷收據缺（該件停清單）、live分母待真票窗重算、未定版兩件 provisional 照帳。
結案三行：解鎖誰=承接席核銷後真票狗食；殘餘歸卡M-22及觸發=下3件真內部施工三態齊+差集三窗假綠0+Owner先發現0三數字檢視錨（只封頂宣稱不擋啟動）；無其他殘餘。

## 出口自查

四表未發現例外；宣稱上限：已授權、狗食中、待探測。
四表簡版對應——切範圍：Muse內部修補，不對外發布、不改派工本體；留手工：承接席核銷、真門親按、真票狗食；留門：真門fail-closed、訂記憶先問、證據門不得重建、容錯單項退該項；宣稱大於樣本：宣稱封頂、真票未跑明標；真門或supersede：卡M-19指紋supersede、舊detail位置墓碑。
WARN處置：觸發詞為研究內容詞（家目錄掃描樣式、自啟形狀欄位名），本交付不換環境、不自啟、不施工外部系統，簡版宣告成立；shadow判決照出不擋。
SBB原生查核：宿主=Muse Spark 1.3；官方來源=https://muse.ai（查核日期2026-12-31，承卡M-21）；查詢詞="Muse native subagents side chats memory skills hooks cron artifact actions"；判定=部分解→票只做delta（原生已解直接用，額外建造只做帳務語意/欄位形狀/差集查項/探測收據）。
RECEIPT checker=check_four_tables verdict=WARN label=FORMAT_PASS_ONLY input_sha256=13453a7ab45281a37f8f2b98c58e71e5343528ae2c57b6d301711215a955d999 spec=1.5.0 version=1.5.0 mode=shadow time=2027-01-01T01:46:50+08:00
