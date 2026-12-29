# MVP-001 工單輸入簡報（唯讀）

你是卡31 MVP 模式的單一 Codex 席位（seat_mvp_codex_01）。這是一件真正的
小型研究／文件工單，只能寫入本目錄（`segment2/mvp/work`）內的
`MVP-001-DELIVERABLE.md`，不得讀寫其他目錄、不得連網、不得刪檔、不得
碰憑證、不得公開發布、不得花錢。

## 任務

請根據下面兩段材料，撰寫 `MVP-001-DELIVERABLE.md`（Markdown，繁體中文），
長度約 350–600 字，必須包含以下四個小節，標題固定：

1. `## 六動詞對照`
   用表格列出六個邏輯動詞（dispatch、wait_events、status、reply、
   deny_prompt、stop）各自對應的 Orca 1.4.324 呼叫面，以及一句話說明。
2. `## MVP 使用三步`
   用編號 1–3 說明：Muse 如何發派工請求、Owner 如何核准、Owner 如何停派。
3. `## 真門與限制`
   列 5 點：逐件 Owner 核准不下放、單一 Codex 席位一次一件、工單限研究/
   文件/隔離目錄小施工、不公開發布/不花真錢/不碰憑證/不刪檔/不改 AES
   安裝 cache、啟用閘與 shadow 判準不因 MVP 改動。
4. `## 白話摘要`
   用不超過 120 字向非工程讀者說明這個 MVP 模式是什麼。

最後在檔案最後一行加上：
`MVP-001-DELIVERABLE-SEAL: <你完成時的 UTC ISO 時間>`

## 材料 A：Orca 六動詞契約（節錄）

| 邏輯動詞 | Orca 1.4.324 呼叫面 |
|---|---|
| dispatch | `orca orchestration dispatch --task <task_id> --to <handle> [--run <run_id>] --json` |
| wait_events | 唯讀輪詢 `orca orchestration task-list` + `worker-list` + `inbox` |
| status | `orca status --json` |
| reply | `orca orchestration reply --id <msg_id> --body-file <path> --json` |
| deny_prompt | `orca orchestration deny --dispatch <dispatch_id> --prompt <approval_id> --reason <text> --json` |
| stop | `orca orchestration worker-stop --dispatch <dispatch_id> --json` |

## 材料 B：MVP 模式摘要

- `mvp_mode` 是與原啟用閘分開的 Owner 開關，預設關；Owner 2026-12-29 20:05
  指令授權開啟。開啟後允許真派工到單一 Codex 席位，但每一件都必須有當次
  Owner 核准紀錄（派工信封含 `owner_approved` 與 `owner_approved_at`），
  無核准一律拒絕並入帳。
- 一次只能有一件未結案工單：上一件回件經 journal 對帳並更新看板排程後，
  才能派下一件。
- Muse 以結構化派工請求信封送出（不靠自由文字猜狀態）；總管寫工單與看板卡；
  Owner 只按一次核准；傳令員派 Codex 席位；席位回結構化回件；總管對帳、
  白話回報、更新看板（結案／待修／解鎖下一卡／續作開新卡）。
- 停派：Owner 執行 kill switch，daemon 立即且閂鎖式拒絕新派工（秒級），
  已派工單不自動重派。
- MVP 不宣稱啟用閘已過、不改 shadow 判準數字、不擴多席位、不接管段3、
  不改 enforce。
