# 卡31（TRACK1-DAEMON-S2-2026-12-29）第二席獨立審查 — Round 6（fresh context）

- reviewer_id: `second-seat-fresh-context-round6`；maker_checker_separate=true；same_model_bounded=true
- reviewed_at_utc: `2026-12-29T15:33:09.006Z`；claim_ceiling `TEST_ENV_ONLY`；host_authenticity_verified=false
- **verdict: `PASS_WITH_FINDINGS`** — blocking 0 / major 1 / minor 5
- subject_digest（獨立重算）: `sha256:7a10b2b74e150d93c929ced3424d8daa36f9d028ec130f192c02f4cdc2721afa` ✓（143 files；逐檔 sha256+bytes 與磁碟一致；全樹 rescan 無缺無多）
- pytest（獨立重跑）: **250 passed, 112 subtests passed**（exit 0；`tests/test_s213_mvp.py` 收 22 案）
- 對抗 probe: 80 案 / 78 expectation_met / 2 unmet（R6-C02, R6-C18）；probe 自身前後樹快照相同
- source mutation: **無**（753 檔 sha256+size 前後完全相同；`state/journal.sqlite` sha256 `3ae41a45…` 不變）

## 判定依據

blocking=0, major=1, minor=5. R5-F-01 remains partial (empty-string --agent reaches Orca -> R6-F-01 major); the other ten round5 findings are closed (three with disclosed minor/historical residuals). Independent probe: 80 cases, 78 expectation_met, 2 unmet (mapped to R6-F-01 major and R6-F-02 minor). Pytest: 250 passed, 112 subtests passed (exit 0). Subject digest recomputed and identical; source tree byte-identical before/after review.

## Findings（新）

| ID | 嚴重度 | 摘要 | 對應 case |
|---|---|---|---|
| R6-F-01 | major | mvp_courier.py dispatch accepts --agent '' (empty string): truthiness guard lets a non-codex value reach Orca | R6-C02 |
| R6-F-02 | minor | mvp_courier.py approve rerun with identical 4 binding fields but a different --owner-directive-ref rewrites order file + approval evidence to a directive ref that contradicts the journal approval row | R6-C18, R6-C15, R6-C16, R6-C17 |
| R6-F-03 | minor | Live WO-MVP-2026-12-29-001/002 embedded spec.inputs[0].sha256 is the pre-fix double hash and no document explicitly discloses this live artifact | R6-V05, R6-P21 |
| R6-F-04 | minor | run_mvp_full_chain.finish drill path still emits reply/reconcile/schedule/UX/board events without owner provenance | R6-P20, R6-C26, R6-D06 |
| R6-F-05 | minor | dispatch --workdir accepts only absolute ROOT/mvp/work or relative 'mvp/work'; logical partition spelling 'segment2/mvp/work' is rejected | R6-C07, R6-C08, R6-C09 |
| R6-F-06 | minor | journal.replay()/service status still lists attempt-1 action as indeterminate after the DISPATCH_RECONCILED resolution | R6-L01, R6-L04, R6-L03 |

### R6-F-01 (major) — mvp_courier.py dispatch accepts --agent '' (empty string): truthiness guard lets a non-codex value reach Orca

- files: `tools/mvp_courier.py:364 (if args.agent and args.agent != "codex")`, `tools/mvp_courier.py:411 ("--agent", args.agent passed through to orchestration worker-start)`
- evidence: `{"command": "mvp_courier.py dispatch --agent '' (all other args default)", "dispatcher_calls": 1, "guard_condition": "args.agent and args.agent != 'codex' -> '' is falsy so the guard is skipped", "new_journal_events": ["DECISION_PENDING", "DISPATCH_DISPATCHED", "OUTCOME", "MVP_BOARD_CARD_UPDATED", "MVP_SEAT_STARTED"], "note": "Orca itself was faked in the probe; the defect is that the courier did not hard-reject the value before the dispatcher/Orca boundary. Non-empty non-codex values (e.g. 'claude') and all workdir/seat-spec/from-handle overrides are correctly rejected (R6-C01, R6-C03..C06).", "orca_agent_arg": "", "rc": 0}`
- impact: The R5-F-01 hard guard is 'allow only codex' in intent but implemented as a truthiness test. An empty --agent reaches orchestration worker-start instead of being rejected before any write-ahead; the broker then treats the returned outcome as a normal dispatch (DISPATCH_DISPATCHED in the faked-Orca run). Real Orca most likely rejects an empty agent (fails closed), but that cannot be assumed for a security guard. No arbitrary agent name, workdir escape or second seat is reachable.
- recommendation: Replace with an unconditional allowlist check: `if args.agent != "codex": reject MVP_AGENT_OVERRIDE_REJECTED` (argparse default already supplies 'codex'), and add a CLI regression test for --agent '' alongside the existing non-codex test.

### R6-F-02 (minor) — mvp_courier.py approve rerun with identical 4 binding fields but a different --owner-directive-ref rewrites order file + approval evidence to a directive ref that contradicts the journal approval row

- files: `tools/mvp_courier.py:280-291 (conflict comparison uses only work_order_id/spec_hash/board_card_id/owner_approved_at)`, `tools/mvp_courier.py:321-335 (order file and mvp/approvals/<id>.json rewritten with the new directive ref)`
- evidence: `{"evidence_changed": true, "evidence_directive_ref": "OWNER-DIRECTIVE-2026-12-29T20:12-MVP-BASELINE-COMPARISON", "evidence_matches_journal": false, "journal_directive_ref": "OWNER-DIRECTIVE-2026-12-29T20:05-MVP", "rc": 0, "still_blocked": "conflicts on work_order_id/spec_hash/board_card_id/owner_approved_at are rejected with rc=2 OWNER_APPROVAL_ID_CONFLICT and leave order/evidence/journal untouched (R6-C15/C16)"}`
- impact: Approval evidence JSON and the work order can claim a different owner_directive_ref than the single MVP_OWNER_APPROVAL row they mirror. No approval bypass is possible because the journal row stays authoritative for verify_owner_approval; impact is audit inconsistency only.
- recommendation: Include owner_directive_ref (and source) in the conflict comparison, or do not rewrite the order/evidence on an idempotent rerun (return the stored binding).

### R6-F-03 (minor) — Live WO-MVP-2026-12-29-001/002 embedded spec.inputs[0].sha256 is the pre-fix double hash and no document explicitly discloses this live artifact

- files: `mvp/work-orders/WO-MVP-2026-12-29-001.json:41`, `mvp/work-orders/WO-MVP-2026-12-29-002.json:41`, `tools/run_mvp_full_chain.py:129 (fixed for future builds: "sha256:" + file_sha256(INPUT_BRIEF))`
- evidence: `{"brief_sha256_of_bytes": "638575c1a8fd9100899ad0c32c01bd9117abb139c0c61d560bc6766590c9c7ff", "docs_disclosure": "only the round5 finding title pasted in HANDOFF mentions the double-hash defect; no note states that the frozen live work-order files still carry the double-hashed input digest", "expected_single_hash": "sha256:638575c1a8fd9100899ad0c32c01bd9117abb139c0c61d560bc6766590c9c7ff", "future_build_spec_output": "sha256:638575c1... (single hash, R6-P21 met)", "live_digest_equals_sha256_of_hex_string": true, "live_wo_input_digest": "sha256:c6549f80b256774ebc0355e578ea5d23dd0c903e5947d8d5ba2c0170f41896a2"}`
- impact: An auditor cannot verify the live work-order input brief against its recorded digest (it is sha256 of the hex string, not of the file bytes). Deliverable digest and every approval/spec_hash binding are correct and unchanged; nothing is enforced on the input digest, so impact is verifiability/documentation only.
- recommendation: Disclose the frozen double-hashed input digest in governance (with the recomputed correct sha256), and regenerate a fresh work order for any future dispatch (never rewrite the historical ones).

### R6-F-04 (minor) — run_mvp_full_chain.finish drill path still emits reply/reconcile/schedule/UX/board events without owner provenance

- files: `tools/run_mvp_full_chain.py:611-617 (record_reply_received without owner_* args)`, `tools/run_mvp_full_chain.py:639-663 (reconcile/board-hold/schedule/UX without owner_* args)`
- evidence: `{"drill_tool": "code inspection: finish() calls the helpers without owner args, so a fresh full-chain drill run would again write provenance-less lifecycle events", "operational_cli": "mvp_courier.py dispatch/complete pass owner_approved/owner_approved_at/owner_approval_id; R6-P20 + R6-C26 confirm all six lifecycle event types now carry the three fields"}`
- impact: Only the secondary drill tool is affected; approval enforcement and mvp=true/board_card_id marking are unaffected. Residual of R5-F-09.
- recommendation: Pass latest_owner_approval()-derived provenance in finish(), or document that provenance is carried by DECISION_PENDING/DISPATCH_DISPATCHED and joined by work_order_id.

### R6-F-05 (minor) — dispatch --workdir accepts only absolute ROOT/mvp/work or relative 'mvp/work'; logical partition spelling 'segment2/mvp/work' is rejected

- files: `tools/mvp_courier.py:368-376 (candidate = Path(ROOT)/arg compared to ROOT-relative partition)`
- evidence: `{"absolute_partition": {"orca_worktree": "path:<ROOT>/mvp/work", "rc": 0}, "default_no_override": {"orca_worktree": "path:<ROOT>/mvp/work", "rc": 0}, "logical_alias": {"code": "MVP_WORKDIR_OVERRIDE_REJECTED", "orca_calls": 0, "rc": 2}}`
- impact: Fails closed (no foreign workdir is ever used). Usability/consistency only: an operator copying the partition string from the work order into --workdir gets a rejection.
- recommendation: Normalise a leading 'segment2/' via _partition_rel_to_root() for --workdir too (still requiring exact equality with the partition), or document the accepted spellings.

### R6-F-06 (minor) — journal.replay()/service status still lists attempt-1 action as indeterminate after the DISPATCH_RECONCILED resolution

- files: `src/courier2/journal.py:48-53 (TERMINAL_TYPES excludes DISPATCH_RECONCILED)`, `src/courier2/journal.py:415-480 (replay: indeterminate = actions containing INDETERMINATE_MARKED)`, `src/courier2/mvp.py:409-449 (open_mvp_work_orders correctly resolves via DISPATCH_RECONCILED)`
- evidence: `{"direction": "fail-closed: reconcile.py treats the action as indeterminate (no auto-retry), consistent with never-retry for WO-001", "open_mvp_work_orders": [], "replay_chain_ok": true, "replay_indeterminate": ["dispatch:WO-MVP-2026-12-29-001:a1"], "replay_inflight": []}`
- impact: Status/reporting projection only: an operator or dashboard still sees one indeterminate action although the hold was explicitly reconciled and the seat is free. No dispatch or retry is possible.
- recommendation: Document that replay().indeterminate is an audit projection, or subtract actions with an explicit DISPATCH_RECONCILED resolution in the status projection.

## Round5 findings 逐項處置

| Round5 | 原嚴重度 | 處置 | 殘留 | 證據 case |
|---|---|---|---|---|
| R5-F-01 | blocking | REMAINING_PARTIAL | R6-F-01 (major), R6-F-05 (minor) | R6-C01, R6-C02, R6-C03, R6-C04, R6-C05, R6-C06, R6-C07, R6-C08, R6-C09 |
| R5-F-02 | blocking | CLOSED | — | R6-P08, R6-P09, R6-P12, R6-P13, R6-P14, R6-C12, R6-L04 |
| R5-F-03 | blocking | CLOSED | — | R6-C20, R6-C21, R6-C22, R6-C23, R6-P19 |
| R5-F-04 | blocking | CLOSED | — | R6-C24, R6-C25, R6-C26, R6-C27 |
| R5-F-05 | blocking | CLOSED | — | R6-C13, R6-C14, R6-C19, R6-P17 |
| R5-F-06 | major | CLOSED | — | R6-P01, R6-P02 |
| R5-F-07 | blocking | CLOSED | — | R6-D02, R6-D03, R6-D04 |
| R5-F-08 | minor | CLOSED | — | R6-D05 |
| R5-F-09 | minor | CLOSED_WITH_RESIDUAL_MINOR | R6-F-04 (minor) | R6-P20, R6-C09, R6-C26, R6-L06, R6-L07, R6-D06 |
| R5-F-10 | major | CLOSED_WITH_RESIDUAL_MINOR | R6-F-02 (minor) | R6-C15, R6-C16, R6-C17, R6-C18 |
| R5-F-11 | major | CLOSED_WITH_HISTORICAL_MINOR | R6-F-03 (minor) | R6-C26, R6-C27, R6-P21, R6-V01, R6-V05 |

- **R5-F-01** → `REMAINING_PARTIAL`：Before Orca: non-codex non-empty --agent rejected (MVP_AGENT_OVERRIDE_REJECTED); --workdir outside ROOT/<partition> rejected (only absolute ROOT/mvp/work or relative 'mvp/work' accepted); --seat-spec-file outside mvp/seat-specs (incl. ../ traversal) rejected; foreign --from-handle rejected; all with dispatcher_calls=0 and no journal events. Normal path still works. Remaining: --agent '' slips the truthiness guard and Orca is called (R6-F-01 major); logical 'segment2/mvp/work' alias for --workdir is rejected fail-safe (R6-F-05 minor).
- **R5-F-02** → `CLOSED`：INDETERMINATE_MARKED / DECISION_PENDING(dispatch) now hold the seat; second MVP work order rejected MVP_ONE_AT_A_TIME_ACTIVE_WORK_ORDER without dispatcher; release only on explicit DISPATCH_RECONCILED resolution (REFUSED_BEFORE_START_CONFIRMED / release_seat / not_dispatched_confirmed), NOT_APPLIED outcome or terminal MVP_SCHEDULE_UPDATED. Live WO-001 reconciled read-only at seq 68, card BLOCKED, never re-dispatched, open=[].
- **R5-F-03** → `CLOSED`：complete with dropped=true/recovered=false returns rc=2 MVP_RECONCILE_UNRECOVERED_HOLD, writes BLOCKED board update only, no CLOSE_CARD/DONE, no reconcile/schedule events; seat stays held and the next dispatch is rejected; recovered (dispatch-show) schedules; reconcile_mvp API refuses dropped&&!recovered; run_mvp_full_chain has the same hold branch.
- **R5-F-04** → `CLOSED`：Out-of-partition --deliverable rejected with zero journal writes; undeclared in-partition file rejected (DELIVERABLE_PATH_NOT_DECLARED); declared file recorded with logical path segment2/mvp/work/... and digest == sha256(file bytes).
- **R5-F-05** → `CLOSED`：Strict SAFE_WORK_ORDER_RE + resolved-envelope-parent check before any write; six malicious ids rejected with no envelope/board events/new files; mvp._safe_id rejects path characters; approve_id traversal also rejected.
- **R5-F-06** → `CLOSED`：journal=None now fails closed: dispatch_gate returns allowed=false MVP_JOURNAL_REQUIRED and load_state reports JOURNAL_REQUIRED_FAIL_CLOSED; handwritten state file never enables.
- **R5-F-07** → `CLOSED`：EXIT-GATE labels the 12:49 145-file archive PRE_FINAL_RESEAL_PENDING_HISTORICAL_NOT_FINAL (is_final=false, pre_final_reseal_pending=true, seal/readback/restore acceptance false, rollback-in-seal conditions false, historical hashes match disk, archive has no mvp/evidence11/test_s213, EW list EW-01..05); HANDOFF/FINAL disclose. Final reseal legitimately remains pending until the maker performs it after round6 (not claimed).
- **R5-F-08** → `CLOSED`：MVP-USAGE.md (剩 25 條件) and LOOP-LOG.md (25 條件, 原 21＋4) updated; no stale '21 conditions' claim remains.
- **R5-F-09** → `CLOSED_WITH_RESIDUAL_MINOR`：Helpers + operational CLI now propagate owner provenance to board/seat/reply/reconcile/schedule/UX events and OUTCOME carries owner_approved_at; live historical events unchanged and truthfully disclosed in governance/MVP-APPROVAL-PROVENANCE-NOTE.json. Residual: run_mvp_full_chain.finish drill path still omits the owner args (R6-F-04, code inspection).
- **R5-F-10** → `CLOSED_WITH_RESIDUAL_MINOR`：approval_id reuse with different work_order/card/spec/time now returns rc=2 OWNER_APPROVAL_ID_CONFLICT and does not rewrite order/evidence/journal; identical rerun is idempotent. Residual: rerun with same 4 fields but a different --owner-directive-ref rewrites evidence/order to a ref that differs from the journal row (R6-F-02 minor).
- **R5-F-11** → `CLOSED_WITH_HISTORICAL_MINOR`：Code fixed: mvp_courier complete records sha256(file bytes); run_mvp_full_chain.build_spec single-hashes the input brief; live deliverable digest matches file bytes. Historical artifact: frozen WO-001/002 embedded input-brief digest remains the pre-fix double hash and is not explicitly disclosed (R6-F-03 minor).

## 獨立驗證（節錄）

- **V6-01 [VERIFIED]**：REVIEW-SUBJECT.json independently recomputed: 143 files, subject_digest sha256:7a10b2b7...; every entry sha256+bytes match disk; full-tree rescan yields the identical set (no missing/extra files).
- **V6-02 [VERIFIED_AS_DECLARED]**：Subject coverage: src/ 17, evidence/ 29 (00-09,11), mvp/ 12, governance/ 9, tests/ 13, tools/ 17, config/ 13, state/ 8 (non-snapshot); HANDOFF/FINAL-REPORT/EXIT-GATE/evidence/10/seal/second-seat/state snapshots excluded as before.
- **V6-03 [VERIFIED]**：Full pytest independently re-run: 250 passed, 112 subtests passed (exit 0); tests/test_s213_mvp.py collects 22 cases.
- **V6-04 [VERIFIED]**：No source mutation by this review: 753-file sha256+size snapshot identical before/after (state/journal.sqlite sha256 3ae41a45... unchanged); probe's own snapshot also identical. Read-only WAL opens materialised two excluded SQLite sidecars (state/journal.sqlite-wal 0 bytes, state/journal.sqlite-shm 32KiB) which were removed after verifying the 0-byte WAL and unchanged main DB; the final tree is byte-identical to the pre-review snapshot.
- **V6-05 [VERIFIED]**：Live journal chain: 68 events, replay chain_ok=true, 0 hash errors; raw sqlite prev_hash linkage continuous 1..68; open_mvp_work_orders=[]; CARD-MVP-001 BLOCKED (no schedule), CARD-MVP-002 DONE/CLOSE_CARD.
- **V6-06 [VERIFIED]**：Exactly one real MVP dispatch in the live journal: WO-MVP-2026-12-29-002 / CARD-MVP-002 / dispatch ctx_2de0700b0b3f / task task_203ed905e444; attempt-1 WO-001 has no DISPATCH_DISPATCHED or DISPATCHED OUTCOME and no later re-dispatch; deliverable 1400 chars with digest == sha256(file bytes).
- **V6-07 [VERIFIED]**：Live attempt-1 resolved by a single read-only L1 reconciliation event seq 68 DISPATCH_RECONCILED (mvp=true, resolution REFUSED_BEFORE_START_CONFIRMED, release_seat=true, not_dispatched_confirmed=true, redispatch_count=0, source reconcile_l1); card remains BLOCKED; evidence/11-MVP-ATTEMPT1-L1-RESOLUTION matches.
- **V6-08 [VERIFIED]**：Activation gate untouched: config/activation-criteria.json sha256 == 2d5a3207... (== pinned in evidence/08 and EXIT-GATE); evidence/08 mode COMPOSITE_SHADOW enabled=false remaining 25 = 21 original + 4 TS-L* stale; EXIT-GATE agrees; MVP makes no activation-gate-passed claim.
- **V6-09 [VERIFIED]**：EXIT-GATE pre-final state is honest: seal.status PRE_FINAL_RESEAL_PENDING_HISTORICAL_NOT_FINAL, is_final=false, pre_final_reseal_pending=true, readback/restore/seal_digest/manifest null/false, seal_readback_restore_ok=false, external_write_rollback_records_in_seal_restore_ok=false, external_writes.rollback_records_in_seal_restore_ok=false; historical archive sha256 a1f97be6... matches disk = 145 files with no mvp/, no evidence/11, no test_s213; EW list EW-01..05; HANDOFF/FINAL disclose.
- **V6-10 [VERIFIED]**：MVP-USAGE.md and LOOP-LOG.md now quote 25 remaining conditions (21 original criteria + 4 TS evidence-stale); no stale '21 conditions' claim remains in any doc/JSON in the subject.
- **V6-11 [VERIFIED]**：Governance: EW-01..07 all list rollback+verification (EXTERNAL-WRITES + RESULTS), EW-06 references coordinator terminal term_ae8de0c3..., EW-07 references ctx_2de0700b0b3f; MVP baseline comparison registers 6 conflicts and all 7 parent originals match recorded sha256+bytes on disk; Tailscale owner actions PC_LOGIN/VM_APPROVAL/GUI_RESTART with live_four_layers=false; claim ceiling TEST_ENV_ONLY and host_authenticity_verified=false throughout.
- **V6-12 [VERIFIED]**：R5-F-02 fix probes: indeterminate (unknown/ambiguous/exception), DECISION_PENDING write-ahead crash and crash-after-pending all hold the single seat (open=[WO]); second approved MVP order rejected MVP_ONE_AT_A_TIME_ACTIVE_WORK_ORDER with dispatcher not called; explicit DISPATCH_RECONCILED resolution, NOT_APPLIED outcome and MVP_SCHEDULE_UPDATED all release; CLI-level ambiguous dispatch behaves the same (rc=2, Orca called once for first order only).
- **V6-13 [VERIFIED]**：R5-F-03 fix: CLI complete with no task-list/dispatch-show writes only reply + BLOCKED board update ('MVP_RECONCILE_UNRECOVERED_HOLD'), rc=2, zero schedule/reconcile events, card stays BLOCKED, seat stays held and a second dispatch is rejected without Orca; recovered (dispatch-show) and task-only observations are allowed to reconcile and CLOSE_CARD; reconcile_mvp API refuses dropped=true/recovered=false.
- **V6-14 [VERIFIED]**：R5-F-04/11 fixes: CLI complete rejects out-of-partition --deliverable (rc=2, zero journal events) and undeclared in-partition files (DELIVERABLE_PATH_NOT_DECLARED); declared file records logical path segment2/mvp/work/MVP-001-DELIVERABLE.md with digest == 'sha256:'+sha256(file bytes) (not the double hash); missing declared deliverable fails closed (DELIVERABLE_MISSING, no COMPLETED/DONE); run_mvp_full_chain.build_spec now emits the single-hash input-brief digest.
- **V6-15 [VERIFIED]**：R5-F-05 fixes: six traversal/absolute/control work_order_id values rejected by CLI request with no envelope file, no board events and no new files; valid request writes mvp/envelopes/<WO>-ENVELOPE.json and is idempotent; path-shaped --owner-approval-id rejected with no files/journal rows; mvp._safe_id rejects '/', '\\', '..', NUL.
- **V6-16 [VERIFIED]**：R5-F-06 fix: MvpModeController(root, journal=None) with a handwritten enabled state file returns allowed=false code MVP_JOURNAL_REQUIRED (state source JOURNAL_REQUIRED_FAIL_CLOSED); enable() raises without a journal; journal-attached default remains MVP_MODE_DISABLED and handwritten state is ignored; journal refuses daemon/service/l1 sources for MVP_MODE_ENABLED and MVP_OWNER_APPROVAL.
- **V6-17 [VERIFIED_WITH_RESIDUAL_MINOR]**：R5-F-09 fix: record_board_update/record_seat_started/record_reply_received/reconcile_mvp/record_schedule_update/compute_and_record_ux_metrics emit owner_approved/owner_approved_at/owner_approval_id when provided; CLI dispatch and complete pass them; new dispatch OUTCOME carries owner_approved_at; live historical card-002 events are unchanged (append-only) and the governance provenance note truthfully discloses the join by work_order_id/board_card_id. Residual: R6-F-04 (minor).
- **V6-18 [VERIFIED_WITH_RESIDUAL_MINOR]**：R5-F-10 fix: approve rejects approval_id reuse with different work_order_id/spec_hash/board_card_id/owner_approved_at (rc=2 OWNER_APPROVAL_ID_CONFLICT, order file + evidence bytes unchanged, one approval row), identical rerun is idempotent (still one row). Residual: R6-F-02 (directive-ref drift).
- **V6-19 [VERIFIED]**：Baseline negatives re-probed independently: full-enforce detector + concurrency-window + guardrail digest + snapshot filter; denominator pinned 116/300 and mutation denied; ApprovalBoundary approve/request_approval are rejection traps with audit; sleep-declarations loader takes only root; MVP kill switch latches and rejects <1000ms with dispatcher_calls=0; MVP scope negatives and non-MVP REAL activation gate unchanged.
- **V6-20 [VERIFIED_WITH_INFORMATIONAL_NOTE]**：No new regression in live artifacts: evidence/11 full-chain + UX metrics + kill-switch evidence match journal; evidence/08 unchanged at 25 conditions; activation criteria sha unchanged; replay().indeterminate retains the reconciled attempt-1 action id (fail-closed projection, noted as R6-F-06 minor).

## 判準／證據摘要

- 啟用閘判準 sha256 `2d5a3207…` 未改；live `evidence/08` 仍 `COMPOSITE_SHADOW` / `enabled=false` / 25 條件（21 原判準＋4 TS 證據過期）；EXIT-GATE 同步。
- live journal：seq 68、`chain_ok=true`、`open_mvp_work_orders=[]`；`CARD-MVP-001` BLOCKED（無排程）、`CARD-MVP-002` DONE/CLOSE_CARD。
- 唯一真派工：`ctx_2de0700b0b3f` / `task_203ed905e444` / `CARD-MVP-002`；attempt-1 `WO-001` 無 `DISPATCH_DISPATCHED`、seq 68 以 `DISPATCH_RECONCILED`（mvp=true、`REFUSED_BEFORE_START_CONFIRMED`、release_seat/not_dispatched_confirmed、redispatch_count=0）收束、未重派。
- EXIT-GATE 目前 pre-final 狀態誠實：`seal.status=PRE_FINAL_RESEAL_PENDING_HISTORICAL_NOT_FINAL`、`is_final=false`、`seal_readback_restore_ok=false`、rollback-in-seal 條件 false、12:49 145-file archive sha `a1f97be6…` 且不含 mvp/evidence/11/test_s213；HANDOFF/FINAL 明示待最終封存。
- 治理：EW-01..07 皆列 rollback＋verification；baseline comparison 6 衝突＋7 原件 sha256 對磁碟一致；Tailscale owner actions 列 PC_LOGIN/VM_APPROVAL/GUI_RESTART 且 live_four_layers=false。

## 下一步（maker）

1. Fix R6-F-01 (major): make tools/mvp_courier.py cmd_dispatch agent check an unconditional allowlist (if args.agent != 'codex': reject MVP_AGENT_OVERRIDE_REJECTED) and add a CLI regression test for --agent ''.
2. Optional minors before final seal: R6-F-02 (include owner_directive_ref/source in approve conflict check or stop rewriting on idempotent rerun); R6-F-05 (accept logical 'segment2/mvp/work' alias for --workdir or document); R6-F-04 (pass owner provenance in run_mvp_full_chain.finish); R6-F-03 (disclose frozen double-hashed input-brief digest in governance); R6-F-06 (annotate replay().indeterminate projection).
3. Then perform the final seal/readback/restore (must include mvp/, tests/test_s213_mvp.py, evidence/11, EW-01..07 rollback records), append the shared-receipt closeout entry, update EXIT-GATE.json / HANDOFF.md / FINAL-REPORT.md, and request the second-seat CLOSEOUT-CONFIRMATION (deliberately NOT written in round6).

## Scope note

Round6 fresh-context read-only second-seat review; Maker != Checker, same-model bounded (not cross-family, not an Owner countersign). Written only under second-seat/ (review-round6/ artifacts, ADVERSARIAL-CASES.json, round6-review.json/.md); CLOSEOUT-CONFIRMATION deliberately not written. Orca itself was never invoked: CLI probes fake _run_orca/_probe_worker inside temp sandboxes, so any statement about real Orca behaviour (e.g. how Orca treats --agent '') is inference, not observation. Live journal was read through a byte-identical temp copy. One procedural note: early read-only (mode=ro) opens of the WAL-mode state/journal.sqlite materialised two SQLite sidecars (state/journal.sqlite-wal 0 bytes, state/journal.sqlite-shm 32 KiB). They are excluded from REVIEW-SUBJECT, state/journal.sqlite bytes never changed (sha256 3ae41a45...), the 0-byte WAL was verified and both sidecars were removed; the final 753-file sha256+size snapshot is byte-identical to the pre-review snapshot. All later live-journal reads used a temp copy. Claim ceiling TEST_ENV_ONLY, host_authenticity_verified=false; no host attestation, production release, formal qualification, SUNF assembly or approve downgrade is claimed or implied. Final seal/closeout remain pending on the maker side.

## 產出檔案（全在 second-seat/）

- `second-seat/round6-review.json`、`second-seat/round6-review.md`、`second-seat/ADVERSARIAL-CASES.json`
- `second-seat/review-round6/`：`probe_adversarial_round6.py`、`probe-run.json`、`verify_subject.py`、`subject-verification.json`、`snapshot_tree.py`、`source-snapshot-before.json`、`source-snapshot-after.json`、`source-snapshot-comparison.json`、`inspect_journal.py`、`live-journal-dump.json`、`pytest-round6-raw.txt`、`pytest-round6-exit.txt`、`build_round6_outputs.py`

