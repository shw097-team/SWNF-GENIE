# 飛輪回流接口

> 本檔是版本治理的飛輪子介面；不新增 scheduler／daemon，不自行升格。

| 回流事件 | 生產者 | 消費者 | 載荷必要欄位 | 去向 |
|---|---|---|---|---|
| 工單執行回饋 | 軌一／LAFE 執行面 | PAVE、CAME | `event_id, work_order_id, baseline_digest, concept_ids[], outcome, evidence_ref` | 概念升降級候選／RCA 輸入 |
| checker finding | 第二席／checker | PAVE、LAFE | `finding_id, subject_digest, finding_class, concept_ids[], severity, disposition` | 小版本概念修正或大版本門檻檢討 |
| RCA 三型 | CAME 写入闸 | PAVE、IOEL | `rca_id, family, root_cause, fix, recurrence_evidence, residual_ref` | 負知識入封存；機制修正 |
| 新概念提案 | 軌一／軌二／S3 對帳 | PAVE、CAME | `proposal_id, canonical_name, definition, consumers[], locator, source_digest` | 小版本流程（不得直改） |
| 概念退役／翻轉 | checker／Owner 接受 | PAVE、CAME | `change_id, old_id, new_id_or_status, delete_list_required=true, impact_map` | 小版本＋刪除清單 |
| 殘餘到期／補償失效 | residual ledger | PAVE、LAFE | `residual_id, trigger, scope, reopen_event` | 既有入口自動 REOPENED；擋 terminal acceptance |
| 門檻／接口檢討 | 量測四數／漂移五數 | PAVE | `metric_id, value, window, sample_n, digest` | 大版本 AMBP 流程；不得自改 |

**關閉條件**：每次回流都有 append-only 收據、`subject_digest`、獨立 acceptor（非 proposer）、可回滾參照；未過門不得寫入現行基線。宣稱上限一律 `TEST_ENV_ONLY`。
