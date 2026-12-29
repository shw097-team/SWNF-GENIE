# Lane RI｜GENIE MAKER 擴編研究索引（索引與對帳基準）

- lane_id：RI｜日期：2026-12-29｜宣稱上限：**TEST_ENV_ONLY**
- 來源（唯讀）：`GENIE MAKER_Workspace\research` 三包 12-12 交付；未讀鏡像、未改原礦／AMBP／baseline／AES。
- 定位：**只作索引與對帳基準，不逐字重抽**；三包不是現行共享前提，18:23/18:24 更正與佇列帳本以外部為準。

## 1. 白話結論

三包（意圖／全域技術整合／原生復用）是一套**高品質但已過期**的 12-12 研究索引：意圖與治理邊界大多可回收，但它的『MAKER＝產品／工程編譯工廠＋薄 core』主調、CANDIDATE_ONLY 上限、HANDED_OFF 終態、Hermes-first 宿主序，全部落在 Owner 12-29 superseded 清單內，列 LEGACY。真正貼近 18:24『全自動工廠』的原礦錨點是 **GMK-13-001 一人公司網路商城**（vol-13 L6530）與 GMK-14-005 OPC 最高價值場景；三包完全沒有『全自動工廠／領域 GENIE／真門／配額』字樣。

本次對帳 **25 筆**：其中 **8 筆 SUPERSEDED_LEGACY／包內無明文**（6 直接命中＋2 包內 0 命中：腳手架過驗拆除、資源配額分工）、**13 筆保留**（6 對齊＋2 未裁張力＋2 候選＋1 條件＋1 強錨＋1 索引基準）、**1 筆作為宣稱天花板**、**1 筆成本候選**、**2 筆待帳本裁決**（WinUI3／Temporal 舊選型、AgentOS 字面碰撞）。

## 2. 清點：25 檔＝23 唯一內容（去重）

| # | 檔案（相對 research） | 類型 | 行數 | 角色 |
|---:|---|---|---:|---|
| 1 | `01_GENIE_MAKER_意圖原意需求_總表.md` | md | 277 | 同 pack1 01 之頂層重複複本（byte-identical；去重，不另計） |
| 2 | `02_GENIE_MAKER_研究報告.md` | md | 911 | 同 pack1 02 之頂層重複複本（byte-identical；去重，不另計） |
| 3 | `GENIE MAKER 意圖／原意／需求總表 & 全域研究_CODEX鑑定報告/00_README_交付索引.md` | md | 139 | 意圖包交付索引：閱讀順序、一句話結論、三階段、五個不可讓渡原始意圖、限制 |
| 4 | `GENIE MAKER 意圖／原意／需求總表 & 全域研究_CODEX鑑定報告/01_GENIE_MAKER_意圖原意需求_總表.md` | md | 277 | 意圖／原意／需求總表：A–L 軸 146 條（定位/使用者/意圖/功能/UX/治理/要求/目標/演進/衝突/雙編譯面/補充） |
| 5 | `GENIE MAKER 意圖／原意／需求總表 & 全域研究_CODEX鑑定報告/02_GENIE_MAKER_研究報告.md` | md | 911 | 意圖包研究報告：方法 HARNESS＋LOOP、V0–V3 分期、十軸交叉比對、鑑定、衝突 C-01～C-14、缺口、六 Loop |
| 6 | `GENIE MAKER 意圖／原意／需求總表 & 全域研究_CODEX鑑定報告/03_四項審查報告.md` | md | 347 | 四項反向審查（破壞性缺漏/來源反向/語意飄移/需求覆蓋）＋18 處修補＋自驗收 |
| 7 | `GENIE MAKER 意圖／原意／需求總表 & 全域研究_CODEX鑑定報告/04_需求覆蓋矩陣.csv` | csv | 41 | 需求覆蓋矩陣 CSV：40 條需求（R01–R40）之設計/實作/驗證三層覆蓋 |
| 8 | `GENIE MAKER 意圖／原意／需求總表 & 全域研究_CODEX鑑定報告/05_證據索引_全量帳本.md` | md | 382 | 證據索引全量帳本：宣稱 14 本帳合併、實際 9 區段 297 列；含 GMK-13-001 等原礦錨點 |
| 9 | `GENIE MAKER 意圖／原意／需求總表 & 全域研究_CODEX鑑定報告/06_來源清單.csv` | csv | 97 | 意圖包來源清單 CSV：96 份核心語料路徑/大小/時間 |
| 10 | `GENIE MAKER_全域技術整合_v1.0/00_README_交付索引.md` | md | 128 | 技術整合包交付索引：核心發現、72 項外部技術狀態統計、版本一句話 |
| 11 | `GENIE MAKER_全域技術整合_v1.0/01_GENIE_MAKER_全域產品技術功能能力域_總表.md` | md | 466 | 全域產品/功能/能力/外部技術總表：P-01～P-12、43 CAP、18 Platforms、30 Runtime Units、D.1–D.7 72 列外部技術、版本矩陣、衝突 X-01～ |
| 12 | `GENIE MAKER_全域技術整合_v1.0/02_GENIE_MAKER_全域技術整合_研究報告.md` | md | 777 | 全域技術整合研究報告：三層技術敘事、四域分析、外部技術 deep dive、架構選項、八條硬覆寫 |
| 13 | `GENIE MAKER_全域技術整合_v1.0/03_三項反向審查與能力覆蓋報告.md` | md | 256 | 三項反向審查＋72/43/11/5 能力覆蓋＝0 實作、16 處修補、自驗收 |
| 14 | `GENIE MAKER_全域技術整合_v1.0/04_外部技術狀態矩陣.csv` | csv | 73 | 外部技術狀態矩陣 CSV：72 列（E-01～E-72）stage/status/role/exit（外部輪子 72 列矩陣） |
| 15 | `GENIE MAKER_全域技術整合_v1.0/05_證據索引_技術帳本.md` | md | 379 | 技術帳本證據索引：T01–T08 共 8 本帳、317 列 |
| 16 | `GENIE MAKER_全域技術整合_v1.0/06_來源清單.csv` | csv | 105 | 技術包來源清單 CSV：96 份語料＋8 份代理帳本＝104 列 |
| 17 | `GENIE MAKER_全域技術整合_v1.0/07_能力域對帳表.csv` | csv | 44 | 能力域對帳表 CSV：43 條 CAP（CAP-ARCH…CAP-IMPL）群組/MVP/realization（全 UNBOUND） |
| 18 | `GENIE MAKER_原生能力復用與最小自建_v1.0/00_README_交付索引.md` | md | 134 | 原生復用包交付索引：一句話結論（Hermes plugin＋Codex Builder＋薄 core）、五發現、M1–M8、限制 |
| 19 | `GENIE MAKER_原生能力復用與最小自建_v1.0/01_GENIE_MAKER_原生能力復用與最小自建_總表.md` | md | 468 | 原生能力復用與最小自建總表：R0–R5 五級、63 條責任復用矩陣、M1–M8、架構、覆蓋三分母、風險 X/H |
| 20 | `GENIE MAKER_原生能力復用與最小自建_v1.0/02_GENIE_MAKER_原生能力復用與最小自建_研究報告.md` | md | 513 | 復用研究報告：Hermes/Codex/DSH/外部生態盤點、三分母、最小自建、整合順序 |
| 21 | `GENIE MAKER_原生能力復用與最小自建_v1.0/03_三項反向審查與自驗收報告.md` | md | 263 | 三項反向審查＋復用覆蓋一致性（三分母）＋5 致命空洞 H-01～H-05＋18 處修補 |
| 22 | `GENIE MAKER_原生能力復用與最小自建_v1.0/04_責任復用矩陣.csv` | csv | 64 | 責任復用矩陣 CSV：63 列（R-001～R-063）責任→原生→級別→自建 delta |
| 23 | `GENIE MAKER_原生能力復用與最小自建_v1.0/05_證據索引_復用帳本.md` | md | 165 | 復用帳本證據索引：R01–R04 共 4 本帳、129 列 |
| 24 | `GENIE MAKER_原生能力復用與最小自建_v1.0/06_來源清單.csv` | csv | 101 | 復用包來源清單 CSV：96 份語料＋4 份代理帳本＝100 列 |
| 25 | `GENIE MAKER_原生能力復用與最小自建_v1.0/07_網路證據清單.csv` | csv | 13 | 網路證據清單 CSV：W-01～W-12 共 12 列（2026-11-01 後） |

規模實測：需求覆蓋矩陣 40 列；外部技術矩陣 **72 列**（E-01～E-72）；能力域對帳 43 列；責任復用矩陣 63 列；網路證據 12 列；證據帳本 297／317／129 列。

## 3. 對帳表（舊 → 現行）

| # | 主題 | 舊狀態（12-12） | 現行判定 | 錨點 | 行 | 原文短 quote |
|---:|---|---|---|---|---|---|
| 1 | MAKER 定位：產品／工程編譯工廠（薄編譯定位） | 12-12 研究定調：Source/Intent→Artifact Candidate 的產品／工程編譯工廠 | **SUPERSEDED_LEGACY** | `01_GENIE_MAKER_意圖原意需求_總表.md` | L10–10 | 它是把 Owner 的意圖與已准入來源，編譯成可攜、可重建、可審查、可交接的 GENIE Artifact Candidate 的產品／工程編譯工廠。 |
| 2 | 定位：Hermes plugin＋Codex Builder＋薄 core；只自建八層薄模組 | 12-12 復用包一句話結論：薄 core＋M1–M8 八個薄層，約 8–15k LOC（EST） | **SUPERSEDED_LEGACY** | `00_README_交付索引.md` | L29–29 | GENIE MAKER 應該是「Hermes plugin＋Codex Builder＋薄 core」，不是另一個平台。 |
| 3 | 可宣稱上限：ceiling＝CANDIDATE_ONLY、runtime＝UNBOUND | V1/V2 registry：狀態 CURRENT_CANONICAL，但 ceiling=CANDIDATE_ONLY、runtime=UNBOUND（A-05） | **SUPERSEDED_LEGACY** | `01_GENIE_MAKER_意圖原意需求_總表.md` | L24–24 | ceiling＝CANDIDATE_ONLY、runtime＝UNBOUND。 |
| 4 | 成功終態：HANDED_OFF | DOC-FF-05 編譯面 A 成功終態 HANDED_OFF，不是 ACCEPTED／EXECUTED／RELEASED（D-10，全期不得升格） | **SUPERSEDED_LEGACY** | `01_GENIE_MAKER_意圖原意需求_總表.md` | L91–91 | 成功終態 HANDED_OFF，不是 ACCEPTED／EXECUTED／RELEASED。 |
| 5 | 腳手架過驗拆除 | 三包 0 命中（無『拆除／腳手架／過驗』語；最鄰近為 ≤5k LOC 薄層護欄，方向相反） | **SUPERSEDED_LEGACY_ABSENT_IN_PACKS** | `01_GENIE_MAKER_原生能力復用與最小自建_總表.md` | L14–14 | 自建應壓在約 8–15k LOC 的薄層，而不是重造平台。 |
| 6 | 真多人格／多分身團隊聯動 | V0 垂直用例 Owner 原話：『多代理系統…個人專業分身、第二大腦、多分身專業團隊聯動』；研究判為 MAKER 原始野心 | **SUPERSEDED_LEGACY** | `02_GENIE_MAKER_研究報告.md` | L163–163 | 跑通『個人專業分身』、『第二大腦』、『多分身專業團隊聯動』 |
| 7 | 資源配額分工／預算上限 | 三包 0 命中『配額／預算／quota／輪數上限』；僅有成本可見性與反過度治理候選 | **SUPERSEDED_LEGACY_ABSENT_IN_PACKS** | `01_GENIE_MAKER_原生能力復用與最小自建_總表.md` | L269–269 | 只做純函式，不做 retry／timer／持久化 |
| 8 | 宿主序：Hermes-first | V3 DESIGN：Hermes-first × Host-neutral × DSH-compatible；Hermes 僅 CONDITIONAL，從未 ADOPT | **SUPERSEDED_LEGACY** | `01_GENIE_MAKER_意圖原意需求_總表.md` | L158–158 | Hermes-first：以 Hermes 原生 APP、Skills、Profile、工具能力快速建立最小可用 MAKER，但需最小原生驗證。 |
| 9 | DSH-compatible（隔離 probe） | V3 DESIGN：DSH-compatible，早期隔離 probe，alpha 不得作正式依賴（CONDITIONAL probe only） | **PRESERVED_CONDITIONAL** | `01_GENIE_MAKER_意圖原意需求_總表.md` | L159–159 | DSH-compatible：從 Seed 保留接線，早期做隔離 probe；DSH 真實優於 Hermes 才切換，不預先全面遷移。 |
| 10 | 版本技術矩陣：WinUI3 primary→RETIRED-AS-REQUIRED、Electron/Tauri 默認 REJECT、Temporal DEFER、Codex Builder | 12-12 文件級裁決（V2→V3 八條硬覆寫之一；全部 UNVERIFIED） | **OPEN_TO_LEDGER_ADJUDICATION** | `01_GENIE_MAKER_全域產品技術功能能力域_總表.md` | L295–295 | Hermes-first；WinUI3 RETIRED-AS-REQUIRED |
| 11 | 外部輪子 72 列矩陣（外部技術狀態矩陣） | 72 列：ADOPT 7／CONDITIONAL 23／CANDIDATE 27／DEFER 7／REFERENCE 3／LEGACY 3／REJECT 2；實作 0/72、驗證 0/72；全部 UNVERIFIED | **PRESERVED_AS_INDEX_BASELINE** | `01_GENIE_MAKER_全域產品技術功能能力域_總表.md` | L277–285 | \| 主表列數 \| 72 \| 去重後的具名技術／工具／方法 \| |
| 12 | 五個不可讓渡原意 | 非工程者可啟動／原意不被編譯吃掉／成品可攜可重建／候選不得自我驗收／使用回頭強化 MAKER（README §5 L52–58；01 L12；02 §7.3） | **PRESERVED_ALIGNED** | `00_README_交付索引.md` | L52–58 | ## 5. 五個不可讓渡的原始意圖 |
| 13 | OPC 一人公司網路商城（GMK-13-001） | V0 SWOF設計原意_vol-13 L6530：使用者一句話下單『一人公司網路商城 GENIE』；法位 DESIGN；研究註為日後『不要第一版就做完整商城』收斂來源 | **PRESERVED_STRONG_ANCHOR** | `05_證據索引_全量帳本.md` | L229–229 | 做一個一人公司網路商城 GENIE，能幫我選品、建站、上架、行銷、客服、分析營運。 |
| 14 | OPC（一人公司）GENIE 最高價值場景（GMK-14-005） | V0 vol-14 L10167：以 OPC GENIE 為最高價值場景；一份展開成 CEO/研究/行銷/業務/客服/會計/工程/驗收團隊；DESIGN | **PRESERVED_ALIGNED** | `05_證據索引_全量帳本.md` | L235–235 | OPC（一人公司）GENIE 尤其有高價值 |
| 15 | 自驗收衝突（Owner 要 AI 自驗收 vs 候選不得自我驗收） | CONFLICT／致命：調和為 AI 執行驗證工作流與產出 evidence，acceptance 簽署仍由 Owner／獨立 checker 持有 | **PRESERVED_OPEN** | `01_GENIE_MAKER_意圖原意需求_總表.md` | L258–258 | Owner 要 AI「自驗收、自交付」，但所有正式契約禁止 maker 自我 acceptance。 |
| 16 | 治理邊界：Maker ≠ Checker ≠ Acceptor ≠ Release | NORMATIVE 全期要求（F-02）；單人下僅 role-separated／same-model bounded review（F-03、F-13） | **PRESERVED_ALIGNED** | `01_GENIE_MAKER_意圖原意需求_總表.md` | L134–134 | Maker ≠ Checker ≠ Acceptor ≠ Release |
| 17 | 邊界：低摩擦只限建立端，驗收／發佈不低摩擦 | NORMATIVE 邊界：沒有任何原始文件授權低摩擦驗收或低摩擦發佈（README L54；J-10；03 報告 L153） | **PRESERVED_ALIGNED** | `01_GENIE_MAKER_意圖原意需求_總表.md` | L54–54 | 沒有任何原始文件授權「低摩擦驗收」或「低摩擦發佈」。 |
| 18 | 結構缺口：雙編譯面 A/B 未串接 | CONFLICT／致命：A 面 Intent→Candidate→HANDED_OFF vs B 面 ProductTruth→Graph/Profile/Bundle→PROJECTION_RECORDED；無正式 orchestration contract | **PRESERVED_OPEN** | `01_GENIE_MAKER_意圖原意需求_總表.md` | L245–245 | 不能用一個「MAKER」字面把兩者合併。 |
| 19 | 自舉四層 L1–L4 | DESIGN：L1 產品自舉／L2 能力自舉／L3 工程自舉／L4 系統自舉；初期只證明 L1、L2 與有限 L3 | **PRESERVED_AS_CANDIDATE** | `02_GENIE_MAKER_研究報告.md` | L392–395 | \| L1 產品自舉 \| MAKER 製作新的 GENIE \| 先證明 \| |
| 20 | 五模式 COMPOSE／BUILD／IMPORT／EXTRACT／EVOLVE | DESIGN：MAKER 工作分類五模式，非五個產品（D-13～D-17、藍圖 §5.6） | **PRESERVED_AS_CANDIDATE** | `02_GENIE_MAKER_研究報告.md` | L366–370 | \| COMPOSE \| 需求→能力搜尋→組合→Artifact→native 啟動 \| |
| 21 | 使用者邊界：單人、Windows、非工程背景 Owner | NORMATIVE Owner 原話（vol-36/37 L2258）：MVP 單人、Windows、非工程背景，不需多人／社群／跨平台 | **PRESERVED_ALIGNED** | `01_GENIE_MAKER_意圖原意需求_總表.md` | L50–50 | Owner 明確要求 MVP 只針對「單人、Windows、非工程背景」，不納入多人、社群、跨平台協作。 |
| 22 | 成本／資源可見性候選（UI-34 系統健康、成本與成果價值） | CANDIDATE 設計視圖（UI-011）：資源、費用、錯誤、Recovery、價值指標；無 baseline 卻顯示成本／價值數字→TT／UNKNOWN | **CANDIDATE_KEEP_AS_EVIDENCE** | `05_證據索引_技術帳本.md` | L307–307 | UI-34 系統健康、成本與成果價值 |
| 23 | Owner 反過度治理原話 | NORMATIVE Owner 原話（vol-36/37 L2520）：檢查是否過度治理、不適合單人／單機／單 OWNER／非工程用戶與無人值守 | **PRESERVED_ALIGNED** | `05_證據索引_全量帳本.md` | L291–291 | Owner 要求檢查方案是否過度治理，是否不適合單人、單機、單 OWNER、非工程用戶與無人值守。 |
| 24 | 研究證據天花板：實作 0／驗證近零 | 設計覆蓋 97.5%（24 FULL/15 PARTIAL/1 NONE）、實作 0%、驗證 2.5%；43 CAP 全 UNBOUND；72 技術 0/72；無 repo／測試 | **PRESERVED_AS_CEILING** | `03_四項審查報告.md` | L222–226 | \| 設計 \| 24 \| 15 \| 1 \| 97.5% 有部分以上覆蓋 \| |
| 25 | AgentOS／Domain AgentOS 舊語與 18:24「GENIE agent-OS」字面碰撞 | V0：Maker=AgentOS=GENIE 列反例、OS 僅 alias/legacy；DOC-FF-08 L56 另提 persistence 成立才升格 Domain AgentOS | **OPEN_TO_LEDGER_ADJUDICATION** | `05_證據索引_全量帳本.md` | L90–90 | 一般使用者不應被迫理解或自行組裝 AgentOS；只有 persistence 等必要條件成立才升格 Domain AgentOS。 |

### 3.1 逐筆註記

1. **MAKER 定位：產品／工程編譯工廠（薄編譯定位）** — Owner 2026-12-29 18:23/18:24 更正：MAKER＝製造領域 GENIE agent-OS 的全自動工廠，不得壓扁成薄編譯腳手架。舊定位僅留置為 V0–V3 lineage，不得作 delta 規格；三包無『全自動工廠／領域 GENIE』字樣。
2. **定位：Hermes plugin＋Codex Builder＋薄 core；只自建八層薄模組** — 直接命中 superseded『薄編譯腳手架定位』；M1–M8 與 LOC 估算只能降為候選素材，須放回『MAKER 工廠生產系統屬 MAKER 內部』重新分層。
3. **可宣稱上限：ceiling＝CANDIDATE_ONLY、runtime＝UNBOUND** — superseded 清單明列 CANDIDATE_ONLY 上限；此條仍可作 registry 史實，不得作現行可宣稱上限。證據列 E04-001（pack1 05 L114）同旨。
4. **成功終態：HANDED_OFF** — superseded 清單明列終態 HANDED_OFF；終態改由現行 AMBP 條款承接（本 lane 不重編）。證據列 DOC05-001（pack1 05 L56）同旨。
5. **腳手架過驗拆除** — 無法從三包取錨；僅能以外部 superseded 清單套用。此鄰近句屬舊薄定位，同樣 LEGACY。
6. **真多人格／多分身團隊聯動** — 現行：單一 GENIE 總管＋ARTIFICIAL opt-in。三包另有 Agent GENIEMAKER＝多代理 orchestration receiver（pack1 05 L131），屬同名異義，不可合併為現行多人格規格。
7. **資源配額分工／預算上限** — 現行無配額無輪數上限。M2 禁 retry/timer/queue/persistence 是『不得成為第二控制面』禁令（pack3 00 L70、pack3 02 L285），不是資源配額，禁止誤讀為配額承接條款。
8. **宿主序：Hermes-first** — 現行：Muse 初期 L1、Hermes 後續軌。Hermes-first 只可留作歷史技術裁決與 FIT/GAP 素材（pack2 01 L175、pack2 02 L457、pack3 01 L110）。
9. **DSH-compatible（隔離 probe）** — 不在 superseded 清單；保留為候選宿主但須依現行 Muse/L1 宿主序重對帳，狀態仍 CONDITIONAL（pack2 01 L177）。
10. **版本技術矩陣：WinUI3 primary→RETIRED-AS-REQUIRED、Electron/Tauri 默認 REJECT、Temporal DEFER、Codex Builder** — 現行政策：12-12 舊選型不得直接繼承，外部輪子須以近 3 週熱門＋成熟共識重新對帳（對照件 04 CSV 73 行、03 報告 L146）。
11. **外部輪子 72 列矩陣（外部技術狀態矩陣）** — 可作索引與對帳分母（04_外部技術狀態矩陣.csv 資料列 72 列已實測）；狀態裁決與選型須依現行共識重判，禁止直接繼承。
12. **五個不可讓渡原意** — 五條逐列於 L54–L58，與 18:23/18:24 全自動工廠不衝突，可作九維『原始意圖』維主錨；第 4 條與『自驗收』衝突之調和見另列。
13. **OPC 一人公司網路商城（GMK-13-001）** — 與 18:24『60 歲阿伯語音說我要開網路商城→MAKER 造出全自動運營一人公司的領域 GENIE』一致且更早。研究當時的 MVP 收斂不得再用來壓扁全自動工廠定位。原礦錨點經帳本轉引，原礦行號待源礦抽核。
14. **OPC（一人公司）GENIE 最高價值場景（GMK-14-005）** — 與現行『一人公司全自動運營領域 GENIE』同向；同冊另要求保留 capability contract 與可換 provider（GMK-14-005 note），可作能力標籤接縫素材。
15. **自驗收衝突（Owner 要 AI 自驗收 vs 候選不得自我驗收）** — 現行零裁決、真門不放寬、不代簽 owner_acceptance；調和句可保留，但不得解讀為 acceptance 簽署下放。
16. **治理邊界：Maker ≠ Checker ≠ Acceptor ≠ Release** — 與現行真門（enforce/SUNF 組裝/發布/真錢/憑證）不因本票放寬一致；獨立性 claim 必須降級，不得把角色隔離冒充獨立驗收。
17. **邊界：低摩擦只限建立端，驗收／發佈不低摩擦** — 對應 18:24 非工程使用者（60 歲阿伯語音）入口：入口零摩擦，真門不放寬。需求矩陣 R40 明列『非工程者自行驗收／發佈＝未授權，不應做』（pack1 04 L41）。
18. **結構缺口：雙編譯面 A/B 未串接** — 三包自認最大結構缺口（K-03/K-04，L243–246）。delta AMBP 須在現行全自動工廠分層下重解 A/B 面，不可硬套舊 HANDED_OFF 終態。
19. **自舉四層 L1–L4** — 與現行 Muse 初期 L1 相容；L3/L4 仍須現行政策界定，不因本票放寬（亦見 G-09、F-12、H-10）。
20. **五模式 COMPOSE／BUILD／IMPORT／EXTRACT／EVOLVE** — 可保留為能力標籤接縫候選；『COMPOSE 不寫程式』不得被讀成 MAKER 只做薄組合（BUILD 才是真施工，但全自動工廠定位大於五模式）。
21. **使用者邊界：單人、Windows、非工程背景 Owner** — 單人／非工程與 18:24 一致；Windows 為主屬 V2 宿主陳述，宿主序以現行 Muse 初期 L1 為準。
22. **成本／資源可見性候選（UI-34 系統健康、成本與成果價值）** — 僅可作成本可見性候選；現行無配額，禁止回寫成配額或預算分工。『無 baseline 就顯示 UNKNOWN』與 honest status 一致。
23. **Owner 反過度治理原話** — 支撐零裁決、MVP 最小可用先行；治理重量≠資源配額，兩者不可互推。
24. **研究證據天花板：實作 0／驗證近零** — 宣稱上限：三包僅研究索引，不可作已施工、已驗收、已整合或採購證據；對應 TEST_ENV_ONLY 與 FAIL-CLOSED。
25. **AgentOS／Domain AgentOS 舊語與 18:24「GENIE agent-OS」字面碰撞** — 術語警訊：現行 18:24『製造領域 GENIE agent-OS 的全自動工廠』與 12-12 被否決的『MAKER OS／AgentOS』字面相近但指涉不同。三包無領域 GENIE/agent-OS 明文，須由九維基線重判，禁以舊否決句反推現行定位。

## 4. 可保留條目（preserved_claims，25 筆）

| 主張 | 錨點 | 行 | 短 quote |
|---|---|---:|---|
| 原始意圖 1：非工程者可啟動 | `00_README_交付索引.md` | L54 | **非工程者可啟動**：不需要先學 framework、runtime、MCP、Skill manager。 |
| 原始意圖 2：原意不被編譯吃掉 | `00_README_交付索引.md` | L55 | **原意不被編譯吃掉**：raw intent、must-preserve、must-not-infer 必須可追溯。 |
| 原始意圖 3：成品可攜可重建 | `00_README_交付索引.md` | L56 | **成品可攜可重建**：GENIEArtifact 是 canonical；GENIE.md 只是投影。 |
| 原始意圖 4：候選不得自我驗收 | `00_README_交付索引.md` | L57 | **候選不得自我驗收**：Maker ≠ Checker ≠ Acceptor ≠ Release。 |
| 原始意圖 5：使用會回頭強化 MAKER | `00_README_交付索引.md` | L58 | **使用會回頭強化 MAKER**：飛輪押在使用資料、修補圖譜、相容性，不押在檔案格式。 |
| OPC 一人公司網路商城一句話樣本 GMK-13-001 | `05_證據索引_全量帳本.md` | L229 | 做一個一人公司網路商城 GENIE，能幫我選品、建站、上架、行銷、客服、分析營運。 |
| OPC（一人公司）GENIE 最高價值場景 GMK-14-005 | `05_證據索引_全量帳本.md` | L235 | OPC（一人公司）GENIE 尤其有高價值 |
| 五個不可讓渡原意總表條目 | `01_GENIE_MAKER_意圖原意需求_總表.md` | L12 | 其不可讓渡的原始意圖有五個： |
| 單人／Windows／非工程背景 Owner 原話 | `01_GENIE_MAKER_意圖原意需求_總表.md` | L50 | Owner 明確要求 MVP 只針對「單人、Windows、非工程背景」，不納入多人、社群、跨平台協作。 |
| Maker ≠ Checker ≠ Acceptor ≠ Release | `01_GENIE_MAKER_意圖原意需求_總表.md` | L134 | Maker ≠ Checker ≠ Acceptor ≠ Release |
| Use-point 權限重判＋高風險 explicit HITL | `01_GENIE_MAKER_意圖原意需求_總表.md` | L139 | external write、publish、payment、production promotion 需 explicit HITL |
| 自舉不得自我改 trust root／policy／oracle | `01_GENIE_MAKER_意圖原意需求_總表.md` | L144 | 自舉不得自我改 oracle／policy／branch／trust root |
| 邊界：低摩擦只授權建立端 | `03_四項審查報告.md` | L153 | 所有文件都證明非工程者可以「建立／安裝」，但沒有一份授權他們「自行驗收／自行發佈」。 |
| 雙編譯面不得字面合併 | `01_GENIE_MAKER_意圖原意需求_總表.md` | L245 | 不能用一個「MAKER」字面把兩者合併。 |
| 自驗收衝突原句 | `01_GENIE_MAKER_意圖原意需求_總表.md` | L258 | Owner 要 AI「自驗收、自交付」，但所有正式契約禁止 maker 自我 acceptance。 |
| V3 五模式 | `02_GENIE_MAKER_研究報告.md` | L366 | \| COMPOSE \| 需求→能力搜尋→組合→Artifact→native 啟動 \| |
| V3 自舉四層 L1–L4 | `02_GENIE_MAKER_研究報告.md` | L392 | \| L1 產品自舉 \| MAKER 製作新的 GENIE \| 先證明 \| |
| Owner 要求 AI 自驗收自交付（Owner 明示原話列） | `02_GENIE_MAKER_研究報告.md` | L408 | \| AI 自實作、自排錯、自檢測、自研究、自修補、自迭代、自驗收、自交付 \| Owner 明示，但與憲法衝突 \| |
| 外部輪子 72 列矩陣主表列數 | `01_GENIE_MAKER_全域產品技術功能能力域_總表.md` | L277 | \| 主表列數 \| 72 \| 去重後的具名技術／工具／方法 \| |
| 實作覆蓋 0／72、驗證 0／72 | `03_三項反向審查與能力覆蓋報告.md` | L146 | **實作覆蓋：0／72。驗證覆蓋：0／72。** |
| 43 CAP 全 UNBOUND | `03_三項反向審查與能力覆蓋報告.md` | L155 | \| **合計** \| **43** \| **43/43 UNBOUND** \| **0** \| **0** \| |
| 需求矩陣實作 0%／驗證 2.5% | `03_四項審查報告.md` | L224 | \| 設計 \| 24 \| 15 \| 1 \| 97.5% 有部分以上覆蓋 \| |
| 三分母不可單寫 65–75% | `02_GENIE_MAKER_原生能力復用與最小自建_研究報告.md` | L261 | 本報告禁用單一的 65–75%。 |
| 第二控制面禁令：M2 純函式不做 retry | `03_三項反向審查與自驗收報告.md` | L51 | **M2** 若含 retry／timer／persistence，就是第二控制面（藍圖明文禁止）。 |
| Owner 反過度治理原話 | `05_證據索引_全量帳本.md` | L291 | Owner 要求檢查方案是否過度治理，是否不適合單人、單機、單 OWNER、非工程用戶與無人值守。 |

**五個不可讓渡原意**：非工程者可啟動／原意不被編譯吃掉／成品可攜可重建／候選不得自我驗收／使用回頭強化 MAKER（pack1 README L54–58；總表 L12）。五條皆與 18:24 不衝突，列為九維『原始意圖』維主錨。

## 5. 已推翻（superseded_claims，21 筆）

| # | 被推翻主張 | 舊狀態 | 錨點 | 行 | 短 quote | 取代者 |
|---:|---|---|---|---:|---|---|
| 1 | 薄編譯定位：產品／工程編譯工廠 | 產品／工程編譯工廠 | `01_GENIE_MAKER_意圖原意需求_總表.md` | L10 | 不是「又一個會寫程式的 Agent」，也不是 GENIE 本體或第二個 OS | Owner 18:23/18:24：MAKER＝製造領域 GENIE agent-OS 的全自動工廠 |
| 2 | 薄編譯定位：一句話鑑定同句 | 產品／工程編譯工廠 | `00_README_交付索引.md` | L38 | GENIE MAKER 是一個「意圖成熟、契約成熟、實作未開始」的產品／工程編譯工廠。 | 同上；README 與 01 重複定調 |
| 3 | 薄 core＝Hermes plugin＋Codex Builder | Hermes plugin＋Codex Builder＋薄 core | `00_README_交付索引.md` | L29 | GENIE MAKER 應該是「Hermes plugin＋Codex Builder＋薄 core」，不是另一個平台。 | 不得壓扁成薄編譯腳手架 |
| 4 | 薄層上限：只自建八層薄模組 8–15k LOC | 八層薄模組、8–15k LOC（EST） | `01_GENIE_MAKER_原生能力復用與最小自建_總表.md` | L14 | 自建應壓在約 8–15k LOC 的薄層，而不是重造平台。 | 工廠生產系統屬 MAKER 內部；M1–M8 僅候選素材 |
| 5 | 薄工作頁：MAKER 只是 Hermes 上的一個工作頁 | MAKER＝Hermes 工作頁＋薄資料綁定 | `00_README_交付索引.md` | L35 | MAKER 只是一個工作頁＋薄資料綁定。 | 全自動工廠定位 superseded |
| 6 | CANDIDATE_ONLY 上限（總表 A-05） | CURRENT_CANONICAL／ceiling=CANDIDATE_ONLY／UNBOUND | `01_GENIE_MAKER_意圖原意需求_總表.md` | L24 | ceiling＝CANDIDATE_ONLY、runtime＝UNBOUND。 | superseded：CANDIDATE_ONLY 上限 |
| 7 | CANDIDATE_ONLY 上限（registry 證據列 E04-001） | PI-00 L1778：PRODUCT_COMPILER｜CURRENT_CANONICAL｜OWN-DOC-11｜CANDIDATE_ONLY | `05_證據索引_全量帳本.md` | L114 | GENIE MAKER Compiler \| LIFECYCLE \| PRODUCT_COMPILER \| CURRENT_CANONICAL \| OWN-DOC-11 \| CANDIDATE_ONLY | superseded：CANDIDATE_ONLY 上限；僅為 V1 registry 史實 |
| 8 | 終態 HANDED_OFF（總表 D-10） | 成功終態 HANDED_OFF，不是 ACCEPTED／EXECUTED／RELEASED | `01_GENIE_MAKER_意圖原意需求_總表.md` | L91 | 成功終態 HANDED_OFF，不是 ACCEPTED／EXECUTED／RELEASED。 | superseded：終態 HANDED_OFF |
| 9 | 終態 HANDED_OFF（證據列 DOC05-001） | DOC-FF-05 L54 成功終態 HANDED_OFF | `05_證據索引_全量帳本.md` | L56 | Maker 的成功終態是 `HANDED_OFF` | superseded：終態 HANDED_OFF |
| 10 | 多分身專業團隊聯動 | Owner 垂直用例：多代理系統／個人專業分身／第二大腦／多分身專業團隊聯動 | `02_GENIE_MAKER_研究報告.md` | L163 | 跑通『個人專業分身』、『第二大腦』、『多分身專業團隊聯動』 | 現行：單一 GENIE 總管＋ARTIFICIAL opt-in |
| 11 | 真多人格相鄰概念：Agent GENIEMAKER multi-agent receiver | PI-06 L21079：Agent GENIEMAKER＝multi-agent orchestration receiver（同名異義） | `05_證據索引_全量帳本.md` | L131 | Agent GENIEMAKER` is the multi-agent orchestration receiver. | 不得合併為 LIFE-GENIE-MAKER；現行無真多人格 |
| 12 | Hermes-first 宿主序（總表 G-03） | V3 DESIGN：Hermes-first | `01_GENIE_MAKER_意圖原意需求_總表.md` | L158 | Hermes-first：以 Hermes 原生 APP、Skills、Profile、工具能力快速建立最小可用 MAKER，但需最小原生驗證。 | 現行：Muse 初期 L1、Hermes 後續軌 |
| 13 | Hermes-first 宿主序（總表技術小結） | V3 技術選擇＝Hermes-first、Host-neutral、DSH-compatible；皆設計裁決非事實 | `01_GENIE_MAKER_意圖原意需求_總表.md` | L169 | V3 的技術選擇是「Hermes-first、Host-neutral、DSH-compatible」，但這三者目前都只是設計裁決，不是已驗證事實。 | Hermes-first 段 superseded；Host-neutral 仍可留 |
| 14 | Hermes-first 宿主序（A05 式舊裁決 I-07） | PD-11 Hermes=fallback → V3 Hermes-first | `01_GENIE_MAKER_意圖原意需求_總表.md` | L204 | V3 改為 Hermes-first、DSH-compatible。 | 宿主序改依現行 Muse 初期 L1／Hermes 後續軌 |
| 15 | Hermes-first 宿主序（技術包 72 列矩陣 E-01） | Hermes Agent：V3 Hermes-first、目前裁決 CONDITIONAL | `01_GENIE_MAKER_全域產品技術功能能力域_總表.md` | L175 | FALLBACK harness＋Agent OS donor | Hermes-first 裁決 superseded；Hermes 僅 CONDITIONAL 候選 |
| 16 | Hermes-first 宿主序（V2→V3 硬覆寫第 2 條） | 八條硬覆寫：Hermes fallback→Hermes-first | `02_GENIE_MAKER_全域技術整合_研究報告.md` | L457 | \| 2 \| Hermes fallback \| Hermes-first \| | 此硬覆寫本身已被 12-29 宿主序取代 |
| 17 | Hermes-first 宿主序（復用包 V3 列） | V3：Hermes-first／Codex Builder／DSH probe | `01_GENIE_MAKER_原生能力復用與最小自建_總表.md` | L110 | \| V3 \| Hermes-first \| Codex Builder \| DSH compatible（probe） \| APM／Agent Plugins conditional \| SQLite＋MCP \| 復用比例最高 \| | 同上；復用比例最高亦僅 EST |
| 18 | 薄定位鄰近句：Maker 工程成本／薄 adapter 為賣點 | V3 推薦組合：Hermes 為第一個 Host、宿主薄 adapter（M2 薄 core） | `02_GENIE_MAKER_全域技術整合_研究報告.md` | L502 | 以 Hermes 為第一個 Host，核心一次實作，宿主薄 adapter | 宿主序 superseded；薄核心定位 superseded |
| 19 | 配額式治理：M2 不做 retry（僅治理候選，非配額條款） | NOT_FOUND as quota；M2 純函式不做 retry／timer／queue／persistence | `00_README_交付索引.md` | L70 | **M2 不做 retry／timer／queue／persistence。** | 現行無配額；此句是第二控制面禁令，不承接配額分工 |
| 20 | 預算上限候選（成本上限，非配額） | C-07 過度宣稱：Coding 90% 未含成本上限 | `05_證據索引_復用帳本.md` | L140 | 未含 WorkOrder 凍結、oracle、rollback、成本上限 | 僅成本治理候選；不得升格為預算／配額規格 |
| 21 | 舊 V2 技術基線：WinUI3 SELECTED_PRIMARY | V2 WinUI3 primary（後 V3 RETIRED-AS-REQUIRED） | `04_外部技術狀態矩陣.csv` | L6 | SELECTED_PRIMARY | 現行無 Windows-first／WinUI3 主線裁決；須與 Muse L1 共識對帳 |

**特別點名**：薄定位（產品／工程編譯工廠、薄 core、八層薄模組、工作頁）／CANDIDATE_ONLY 上限／終態 HANDED_OFF／真多人格（多分身團隊）／Hermes-first 宿主序，均在表中；**資源配額分工**在三包 0 明文，只能外部標 superseded（最近鄰 M2 禁 retry 是第二控制面禁令，不是配額）。

## 6. 缺口清單（gaps，12 筆）

- **G-01 18:23/18:24 現行定位文字不在三包**：三包對『全自動工廠／領域 GENIE／60 歲阿伯／語音／一人公司運營／agent-OS／真門／SUNF／enforce／真錢／憑證』全部 0 命中；『腳手架／拆除』亦 0 命中。僅有相鄰種子（Domain AgentOS、OPC、multi-agent、HITL）。 → 現行定位與真門只能由 source 原礦＋Owner 12-29 定案補，三包僅作索引與對帳基準。
- **G-02 配額／預算條款無明文**：『配額／預算／quota／資源配額／輪數上限』在三包 0 命中；最近鄰為 M2 禁 retry（第二控制面）、Owner 反過度治理原話、UI-011 成本視圖與 C-07 成本上限候選。 → 無配額定案不可由三包推導；『資源配額分工』只能外部標 superseded，包內無現行可承接條款。
- **G-03 三包零實作證據**：自陳 PASSABLE_AS_RESEARCH_DELIVERABLE、不可作實作／驗收／上線／採購依據；實作覆蓋 0/40、驗證 2.5%、0/72 技術、43 CAP 全 UNBOUND；無 repo／程式／測試／使用者 cohort／TTFUO／成本 baseline。 → 所有 runtime／production claim FAIL-CLOSED；宣稱上限 TEST_ENV_ONLY。
- **G-04 頂層重複檔（雙源計數風險）**：頂層 01_GENIE_MAKER_意圖原意需求_總表.md（sha a40281193fbe）與 02_GENIE_MAKER_研究報告.md（sha e3fef8fc167f）與 pack1 內同名檔 byte-identical。25 檔＝23 唯一內容。 → 索引、分母、統計一律去重；禁止以頂層複本另計。
- **G-05 pack1 證據帳本 14 合併宣稱與實際 9 區段不符**：pack1 05 標題與統計自稱 14 份帳本合併、297 列；實際僅 9 個 ledger 區段（E01,E02,E04,E06,E07,E09,E11,E12,E14）。E03/E05/E08/E10/E13 僅列於『帳本來源』表（L11,13,16,18,21；合計 98,045 bytes），無任何合併列。 → PI_09-17、DOC_14-19、vol_01-10、vol_21-30、V0_origin 五帳內容缺口；引用時須回原礦，不能宣稱 05 已覆蓋全量 14 帳。
- **G-06 pack2/pack3 總表行內嵌字面 \n，行號錨點不穩**：pack2 01 L419 將 X-12～X-15 併入一實體行（X-15 截斷）；L436 將 G-12～G-16 併入一行。表格列數與文字可能被截斷。 → 引用該兩處時改用 pack2 04 CSV 或 03 報告錨點，或回原礦核對。
- **G-07 時效斷點：三包只到 2026-12-12（語料至 12-09）**：Owner 18:23/18:24 更正、卡21 帳本、VT-11~15、封閉生成/fuzz、AMBP-FULL C-19 LAFE 額度帳均不在三包。 → 三包只能當索引與對帳基準，不作現行共享前提；delta 全數外部對帳。
- **G-08 外部輪子 72 列矩陣僅文件級、全部 UNVERIFIED**：72 列（E-01～E-72）狀態為 12-12 文件裁決；無實機、license／SBOM、Windows FIT／GAP、第三方 benchmark；Hermes 從未 ADOPT、DSH alpha、Codex Windows 未驗。 → 不符合現行『近 3 週熱門＋成熟共識』要求；12-12 舊選型（Hermes-first、WinUI3、Temporal DEFER 等）不得直接繼承，須重新取證對帳。
- **G-09 三包自身標示的紅旗與不可斷言**：Hermes hooks fail-open 不可當授權 gate；單人 SoD 非獨立驗收；GENIE.md 不可無損還原；M2 加 retry 即第二控制面；8–15k LOC 與三分母皆 EST、13–23 週非承諾排程；供應鏈 V3 倒退（Gitleaks／CycloneDX 未提及）。 → 全部列為基線宣稱上限與殘餘；不得作為施工或採購依據。
- **G-10 需求 R40 與入口定位的邊界需標明**：pack1 04 需求矩陣 R40＝『非工程者自行驗收／發佈』為 NONE／未授權不應做（L41）；三包同時記載 Owner 要『一句話直接安裝』與安全 gate 的衝突（E-05、J-12）。 → 18:24 非工程入口與真門不放寬相容，但須在九維基線明文區分『入口零摩擦』與『驗收／發布真門』。
- **G-11 文件級瑕疵**：pack2 01 L296 出現『ORCHI』拼寫（應為 OROCHI）；Hermes 版本多值（v0.21.0～v1.0.0）；Codex GO vs CONDITIONAL 自相矛盾（X-04）；Packaging 五方案未裁決。 → 引用時註明版本與原文瑕疵，不自行修字後當原文。
- **G-12 三包無九維基線、無 AMBP delta、無 AMBP-FULL 對帳**：三包維度為十軸／四域／責任矩陣，非本次九維（用戶現況／原始意圖／設計升級原意／需求痛點／技術選型／目標／要求／功能／能力）；亦無 66 列佇列、VT-11~15、封閉生成/fuzz、C-19。 → 本 lane 僅交付索引與對帳基準 RI；九維基線 v1 與 delta 由主線另建。

## 7. 對主線的用法建議

- 三包當**索引／對帳基準**：查 12-12 之前意圖與治理主張用 pack1（01 總表＋05 證據帳本）；查外部技術分母用 pack2 04（72 列）；查復用假設用 pack3（63 列）。
- **不逐字重抽**：凡三包已列的 source 主張，只補 delta 與定位重判；但 pack1 05 缺 5 本帳（E03/E05/E08/E10/E13），引用該五題材須回原礦。
- **不得引用為現行規格**：上表 SUPERSEDED 全部；三包自陳不可作實作／驗收／採購依據，全部 runtime claim FAIL-CLOSED。
- **必須外部補**：18:23/18:24 全自動工廠文字、真門清單、無配額、Muse 初期 L1／Hermes 後續軌、ARTIFICIAL opt-in、封閉生成/fuzz、VT-11~15、66 列帳本與 AMBP-FULL C-19 對帳；皆不在三包。

（本檔僅寫入 `lanes/research-index/RI.json` 與 `RI.md`；所有 quote 均以 Python 對指定檔行段驗證為真實子字串。）
