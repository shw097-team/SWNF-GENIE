# 飛輪接口

依 `governance/FLYWHEEL-INTERFACE.md` 與 `governance/VERSION-GOVERNANCE.md`：

- 消費者：CAME（負知識／RCA 沉澱）、PAVE（校準與版本閘）、LAFE（執行證據回流）、SPFR（呈現）。
- 引用口徑：事件收據 `event_id + subject_digest + baseline_version + concept_ids[] + rollback_ref`。
- 概念升降級只走小版本；接口／門檻／帳本只走大版本；錯字走修訂版。
- 殘餘到期／補償失效走既有入口 REOPENED，不直接改版；不得自改 claim ceiling。
