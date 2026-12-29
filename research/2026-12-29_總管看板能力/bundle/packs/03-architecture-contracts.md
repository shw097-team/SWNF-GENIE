# PACK03 · 架構、契約與宿主（card38-general-manager-board）

## 組件

- **L1 Orchestrator**：單一入口，占位/收 intent，不自行拆正式看板；呈 Owner 一次接受。
- **L2 Board Compiler**：BoardTrigger、CKRS 研究、SBB 決策、拆卡、真門抽取、BoardDraft/Manifest 編譯、pre-acceptance audit。
- **PAVE**：制度：intent/DecisionRecord、Card/Gate schema、lease/Grant、GatePolicy、ERC 四態。
- **IOEL**：身體：Board events adapter、READY set、原子 claim、heartbeat/reclaim、fencing、attempt journal、shadow runner。
- **CAME**：記憶：ResearchBundle、evidence manifest、as-of/TTL、provenance；不派生權限。
- **SPFR**：臉：只讀 BoardView 投影；事件→呈現；Owner 只做 gate decision/accept/stop。
- **LAFE**：手：席位、額度、checker/RCA、非施工者核銷；不判完成。
- **AES**：唯一物理帳本與施工宿主：append-only board/effect/receipt、ticket/grant/acceptance。

## 契約

- `BoardTriggerFacts/1`：純函式 BT/1；任一決策 fact UNKNOWN 一律 OPEN_BOARD；僅全部決策 facts 已知為否才可 NO_BOARD；每案寫 receipt；NO_BOARD 抽核。
- `CardContract/1`：單一 outcome；intent/research refs、deps、scope、auth、independence_requirement、oracle、risk、gate、budget、rollback 必填；status 禁止寫入。
- `BoardEventEnvelope/1`：event_id, board_id, seq, type, actor, card, payload, prev_digest, digest；重播 idempotent。
- `ClaimLease/1`：IOEL Dispatcher sole ticket issuer; one-card BDU maps deterministic mission/plan/activation/task=card_id/unique lane; AES issue_grant active-lease conflict = sole winner; ticket must equal card_id else abort; dispatcher single-writer enforces board active cap; idempotent two-step ticket→grant; missing event never dispatches/recovery appends; lease/fencing/heartbeat/expiry; egress gate rechecks active lease before side effect.
- `ReconciliationReceipt/1`：reconciler != executor；fresh context；必填 executor_model/reconciler_model/same_model/calibration_id/calibration_status/independence_level/allowed_risk_ceiling；高風險 FRESH_SAME_MODEL_BOUNDED 單獨不得放行；ACCEPT 才交 PAVE ERC。
- `TrueGatePolicyPack/1`：版號/digest；true_gate_table；real_money/external_publication/irreversible/credential/owner_physical/scope_budget；未知 fail-closed；表外動作 GateAddendum 需 Owner addendum decision + fresh action decision。
- `GateDecision/1`：只有 OWNER_PRINCIPAL；action_digest/nonce/expiry；payload 變更即失效；prepare 無 side effect。
- `BoardView/1`：SPFR 只讀；由 ledger replay；無 manual-done/percent；顯示分組計數/依賴/gate/evidence/freshness。
- `ShadowActivation/1`：政策原檔 policies/SHADOW-BOARD-1.json（sha256:9299043802c3637811d462027018b72c33f53d1bbc86b17fd685625cd991fdc6）：S0 零 dispatch/effect；>=14d/20 boards/74 decisions/3 domains/1 high-risk synthetic；30 fake/10 gate/10 stale/5 dup/5 fencing + F33-37 0 leak；false-block <=5% & Wilson95 upper<=5%；未達 UNKNOWN 留 S0；S0→S1、S1→S2 各需 fresh Owner ActivationDecision，不得預授權。
- `SBB_DECISION:HermesKanban`：不導入、不接 adapter；Hermes Kanban 是 SQLite board+dispatcher，接作殼會成第二 scheduler/DB；只借原子 claim、dependency、reclaim、artifact 保留形狀。
- `SBB_DECISION:ClaraAmuxQualityLayer`：只借 agent 不可自移 done、原子 claim/audit、YAML factory approvals；不直接導入整包。
- `SBB_DECISION:DurableEngines`：Conductor/Hatchet/Sim/DBOS/Restate/Temporal/LangGraph 不新增為控制面；只借 durable wait/retry/fencing/idempotency 形。
- `Observability/1`：policies/OBSERVABILITY-1.json（sha256:3b8ed209784cd10b2291b67cd0a0633f893e99cf15f1418efb27d80cf8d57622）：owner_touches_total/per_board、claim_conflicts、stale_reclaims、unknown_effects_open、false_accepts、false_blocks、gate_wait_age；欄位/公式/寫入者/超門動作固定；無 linear %/ETA。

## 宿主角色

- L1 Orchestrator：單一入口與 Owner acceptance 呈請（DESIGN_ONLY）
- L2/CKRS + Board Compiler：研究與 BoardDraft 編譯（DESIGN_ONLY）
- SWNF GENIE gen1 PAVE/IOEL/CAME/SPFR/LAFE：既有薄核；唯讀介面參考（LOCAL_TESTED_OWNER_PENDING）
- AES 1.1.2 p2：append-only ledger、ticket/grant/effect/acceptance（LOCAL_PRIVATE_ACCEPTED_TEST_ENV_ONLY）
- Hermes Kanban v1.1.2：研究對象；不導入、不接、不跑 dispatcher/DB（NOT_IMPORTED_STUDY_ONLY）
