# PACK01 · 原意、成果與非目標（card38-general-manager-board）

## 原意 ledger（逐輪，不升格推論）
- `O-01` [explicit] 用戶在開發一套私人自用的 AI 系統，目標是讓不懂工程的一般人只用一句話就能做出並運營一整件事。系統分三層：L1 是用戶唯一對話入口的總管；L2 負責把工作拆解、派工、對帳；L3 是實際執行工作的 agent 艦隊。
- `O-02` [explicit] 目前總管缺少一項基本能力：用戶提出上述這類要求時，總管應該（1）馬上做相關研究，（2）依研究列出一整塊工作看板（所有工作卡、依賴關係、每張卡的驗收方式、哪些是必須用戶按的真門），（3）用戶接受一次後，依看板自動推進各項工作到完成或真門為止。
- `O-03` [explicit] 用戶的核心要求是零裁決：用戶只給意圖，內部決策由系統依政策與證據自動解決，只有真錢支出、對外發布、不可逆動作、必須用戶本人按的權限門才停下來請用戶接受/拒絕。
- `O-04` [explicit] 本票是研究＋藍圖編制，只借 goal/PLAN/TASKS 紀律與帳本收據，不啟用 AES 全棧施工治理，不寫任何實作程式。
- `O-05` [explicit] 研究必須回答：缺口的本體是什麼（缺 UI 還是缺程序）；哪些失敗形狀是真阻斷；真門獨立成一種卡型、只能自動備好呈請等用戶按；每塊看板須宣告自己的真門表與領域政策；先影子運行、判準預登記。
- `O-06` [explicit] 做什麼：上列研究＋AMBP 編制＋獨立審查修補到 blocking 0。停在哪：藍圖定版、產出落盤後即停，呈用戶接受/拒絕。不做什麼：不寫實作程式、不改上列四個資料夾的任何原件（產出資料夾除外）、不對外發布、不花真錢、不啟用任何自動執行機制。
- `ENV-01` [conflict] 指令指定 C:\Projects\Agent_Workspace\SWNF GENIE_Workspace 與 GENIE MAKER_Workspace，實際不存在；原件在 C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\SWNF_Workspace\ 下。本藍圖以實際原件路徑為準並明列衝突。

## 已記錄衝突／取代

- `ENV-01` 取代 []: 指令指定 C:\Projects\Agent_Workspace\SWNF GENIE_Workspace 與 GENIE MAKER_Workspace，實際不存在；原件在 C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\SWNF_Workspace\ 下。本藍圖以實際原件路徑為準並明列衝突。

## 非目標

- 不做通用 Jira/Trello 或新 UI 平台
- 不做另一個 agent framework、scheduler、task DB、ledger 或 durable workflow runtime
- 不在本票寫任何實作程式、安裝外部工具、對外發布、花真錢或啟用自動執行
- 不把廠商 README、外部預印本或設計分當成本機已證明
