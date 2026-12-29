# MVP-001：卡31 MVP 模式交付

## 六動詞對照

| 邏輯動詞 | Orca 1.4.324 呼叫面 | 一句話說明 |
|---|---|---|
| `dispatch` | `orca orchestration dispatch --task <task_id> --to <handle> [--run <run_id>] --json` | 將指定工單正式派給目標席位。 |
| `wait_events` | 唯讀輪詢 `orca orchestration task-list`、`worker-list`、`inbox` | 以唯讀輪詢掌握任務、席位與信箱事件。 |
| `status` | `orca status --json` | 取得目前的系統狀態快照。 |
| `reply` | `orca orchestration reply --id <msg_id> --body-file <path> --json` | 依訊息編號從檔案送出正式回覆。 |
| `deny_prompt` | `orca orchestration deny --dispatch <dispatch_id> --prompt <approval_id> --reason <text> --json` | 拒絕指定派工的核准提示並載明理由。 |
| `stop` | `orca orchestration worker-stop --dispatch <dispatch_id> --json` | 停止指定派工所對應的 worker。 |

## MVP 使用三步

1. 在 Owner 開啟 `mvp_mode` 後，Muse 以結構化派工請求信封提出需求，不靠自由文字猜測狀態；總管據此撰寫工單與看板卡。
2. 每一件工單都須取得 Owner 當次核准，派工信封必須包含 `owner_approved` 與 `owner_approved_at`，且 Owner 只按一次核准；沒有核准紀錄一律拒絕並入帳。
3. Owner 需要停派時執行 kill switch，daemon 會立即且以閂鎖方式拒絕新派工（秒級），已派出的工單不自動重派。

## 真門與限制

1. 逐件 Owner 核准不得下放，且缺少當次核准紀錄的派工一律拒絕並入帳。
2. 只開放單一 Codex 席位，同一時間最多一件未結案工單；上一件回件須經 journal 對帳並更新看板排程後，才能派下一件。
3. 工單僅限研究、文件與隔離目錄內的小型施工，不擴及多席位、段3接管或 enforce 修改。
4. 不得公開發布、花真錢、碰憑證、刪檔，也不得修改 AES 安裝 cache。
5. 原啟用閘與 shadow 判準不因 MVP 模式改動，MVP 不宣稱啟用閘已通過，也不更動判準數字。

## 白話摘要

MVP 模式是 Owner 可控的單一席位試行：Muse 提出需求，Owner 每件逐一核准後才派給一個 Codex 席位，一次只做一件。Owner 可隨時停派；工單僅限研究、文件或隔離小施工，不公開發布、不花錢、不碰憑證或刪檔，也不改變既有啟用與 shadow 判準。

MVP-001-DELIVERABLE-SEAL: 2026-12-29T13:49:09Z
