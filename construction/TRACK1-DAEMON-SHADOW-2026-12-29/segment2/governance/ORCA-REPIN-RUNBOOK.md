# Orca 更新 fail-closed 重釘版 Runbook

## 自動啟動自檢（不猜旗標）

1. 讀 `config/orca-pin.json` 的 `pinned_version`、`guide_sha256`。
2. 實跑 `orca --version`；不等於 pin → `REFUSE_START`，寫 `state/start-refusal.json` 並告警 L1，不綁 port、不接單。
3. 實跑 `orca skills get orchestration`；guide sha256 不等於 pin → `REFUSE_START`。
4. 以當版 `--help` 逐一驗六動詞旗標（dispatch／wait_events→read-only polling／status／reply／deny_prompt／stop）；任何缺旗標、unknown command、usage 缺失 → `REFUSE_START`。
5. 實測 named pipe 精確 `orca-<app-pid>-<runtimeId[:4]>`；不符 → `REFUSE_START`。
6. 自檢輸出必須包含當版指南 sha256、觀察版本、六動詞旗標摘要、pipe 結果、failures；不得以舊快取或猜測值代替。

## 重釘版程序（Orca 更新後）

1. 保留舊 pin 與自檢失敗收據（不覆寫歷史）。
2. 人工確認更新來源與版本，重抓 `--version`、指南、六動詞 help、`status --json`、pipe。
3. 以新實測值建立新 pin 檔與六動詞契約（只改本票 config；不改 Owner Orca 全域設定）。
4. 跑契約／selfcheck／負例測試；任何 drift 仍 fail-closed。
5. 第二席獨立審查新 pin digest；通過後才可切換新 pin；切換前後留共用收據摘要。
6. 未完成以上步驟前維持拒絕啟動／合成模式；不猜旗標、不降級檢查。
