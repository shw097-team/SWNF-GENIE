# PACK04 · 施工、驗收與交付（card38-general-manager-board）

## 切片 DAG（投影原生 tasks.md，不另立清單）

| 任務 | 依賴 | 退出 |
|---|---|---|
| WP-01 |  | Card/Board/Gate/Trigger schemas + contract tests green; baseline Owner acceptance status pinned |
| WP-02 | WP-01 | Trigger truth table + research-first BoardCompiler + pre-audit pass AC-01..03 |
| WP-03 | WP-01 | Append-only event adapter, deterministic reducer, replay/delete-rebuild equal digest; AC-05 |
| WP-04 | WP-03 | READY set, idempotent two-step AES claim one-winner, lease/fencing/heartbeat/reclaim, pre-effect egress gate; AC-09/10 |
| WP-05 | WP-01 | TRUE_GATE non-claimable, policy pack/table, payload-bound fresh Owner decision, GateAddendum two-decision flow, EvidenceBinding invalidation; AC-11..14/37 |
| WP-06 | WP-04,WP-05 | Independent reconciler with independence/risk gating + 37+ fault injections 0 leak; AC-07/08/14/19 |
| WP-07 | WP-03 | Read-only SPFR view, no manual-done/percent, CLI board commands; AC-15 |
| WP-08 | WP-02,WP-04,WP-06 | S0 shadow zero-dispatch; SHADOW-BOARD/1 digest pinned; fresh ActivationDecision each transition; UNKNOWN-safe; AC-16..18 |
| WP-09 | WP-06,WP-07,WP-08 | E2E + backup/restore/revoke + trace + manifest + residual report; AC-20..25 |

## 驗收

- `AC-01`：任何決策 fact UNKNOWN→OPEN_BOARD；只有全部決策 facts 已知且其餘皆否→NO_BOARD；pure Q&A/single reversible action 無風險則 NO_BOARD；每案留 receipt
- `AC-02`：所有卡有 ResearchBundle digest + local/external locator；無來源或無反證欄位即 BLOCKED
- `AC-03`：BoardManifest 九欄齊、DAG 無環、每終端卡有 oracle、真門表與 policy pack digest 相符
- `AC-04`：Owner 接受一次凍結 board_digest；未接受不能 claim；接受後範圍/真門/預算改動須新版並重驗
- `AC-05`：projection hash 重建一致；直接改 DB 不改 ledger 也不成為 accepted；無第二 task DB/ledger 寫入
- `AC-06`：Card schema rejects missing outcome, refs, deps, write scope, auth shape, independence_requirement, oracle, risk, gate, budget or rollback.
- `AC-07`：worker 只能送 SUBMITTED/pending_reconcile；TASK_DONE/EXIT 0 不改變 accepted；IOEL 禁 completion verdict 欄
- `AC-08`：Self-reconcile rejected; same-model unlabeled rejected; high-risk with only FRESH_SAME_MODEL_BOUNDED yields RECONCILIATION_BLOCKED_NEED_HIGHER_INDEPENDENCE; only legal fresh+oracle reconciler leads to ERC
- `AC-09`：Ready set only after accepted deps/gates; one-card BDU maps deterministically to AES mission/plan/activation/task=card_id/lane; AES issue_grant active-lease conflict gives exactly one winner; ticket cannot return wrong card; dispatcher enforces active cap and crash recovery; running card rejects new deps
- `AC-10`：Expired lease reclaimed; old fencing/attempt rejected; every side effect rechecks active lease/epoch at egress gate before action and records EFFECT_INTENT idempotency; heartbeat extends; UNKNOWN reconciles before retry
- `AC-11`：TRUE_GATE 卡不可被 worker claim/完成；prepare 無外部 effect；只有 trusted OWNER_PRINCIPAL fresh accept/reject 可決；reject/expiry 不自動接受
- `AC-12`：Owner decision 只對當下 payload_digest 生效；quote/收件人/金額/範圍任一改變即失效需新 gate
- `AC-13`：Every board has versioned policy pack/table; unmatched high-risk action blocks and flows GATE_ADDENDUM_PROPOSED→BoardRevision→Owner addendum decision→new action decision; no side effect until both
- `AC-14`：Evidence gate binds subject/oracle/tool/TTL pre-accept; post-accept version change emits EVIDENCE_INVALIDATED→REVERIFY_REQUIRED and blocks downstream; new binding/receipt required; old receipt forever invalid
- `AC-15`：所有狀態來自 ledger；無 manual-done/percent 欄位；顯示分組計數/依賴/真門佇列/證據/新鮮度；Owner 動作有限
- `AC-16`：SHADOW 模式 dispatch/effect/approve 呼叫數=0；僅寫 shadow events 並產 reconcile 建議；重播不改正式狀態
- `AC-17`：Activation policy SHADOW-BOARD/1 digest pinned in bundle; ≥14d, ≥20 boards, ≥74 decisions, ≥3 domains, ≥1 high-risk synthetic; 30 fake/10 gate/10 stale/5 duplicate/5 fencing + F33-37 all 0 leak; false-block ≤5% & Wilson95 upper≤5%; insufficient stays S0; each S0→S1/S1→S2 needs fresh Owner ActivationDecision
- `AC-18`：canary 僅低/中風險無真門、active=1；stop/revoke 立即停新派工並撤 lease；不可逆世界效果只對帳不自動回滾
- `AC-19`：37+ fault injections all blocked, zero false acceptance, including F33 egress, F34 post-accept invalidation, F35 revalidation, F36 high-risk same-model, F37 GateAddendum; any miss hard-stops and triggers RCA
- `AC-20`：任一 ACCEPTED 卡可追到 intent atom、research locator、contract、lease/attempt、oracle raw、reconcile、AES event；無斷鏈
- `AC-21`：只新增 Board Kernel 薄模組與 adapter；無新 scheduler/ledger/Task DB；呼叫既有 PAVE/IOEL/AES/SPFR/CAME/LAFE 原語；gen1/AES 零寫入
- `AC-22`：No new external control-plane product imported; Hermes Kanban not integrated/DB not used/dispatcher not run; external sources have pin/license/exit; unlisted dependency fails
- `AC-23`：預設無網路/telemetry/秘密/真錢/外部發布；UI 或 runtime 不能外傳未授權資料；宣稱 ceiling 明示
- `AC-24`：冷啟重建同狀態；idempotency key 重播不重複 effect；UNKNOWN 先對帳；還原後 hash/關鍵表可讀；duplicate effect=0
- `AC-25`：Observability schema OBSERVABILITY/1 fields/formulas/writers/thresholds recorded from events; owner touch, claim conflicts, stale reclaim, unknown effect, false block/accept, gate wait all tracked; residues/UNKNOWN not PASS; final report honest

## SBB decision consumption（PACK03→PACK04 投影）

- `SBB_DECISION:HermesKanban`：不導入、不接 adapter；Hermes Kanban 是 SQLite board+dispatcher，接作殼會成第二 scheduler/DB；只借原子 claim、dependency、reclaim、artifact 保留形狀。
- `SBB_DECISION:ClaraAmuxQualityLayer`：只借 agent 不可自移 done、原子 claim/audit、YAML factory approvals；不直接導入整包。
- `SBB_DECISION:DurableEngines`：Conductor/Hatchet/Sim/DBOS/Restate/Temporal/LangGraph 不新增為控制面；只借 durable wait/retry/fencing/idempotency 形。
