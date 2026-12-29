# 第二席獨立審查 — ROUND 5（原卡31基線＋Owner 20:05/20:12 MVP 模式）

- 審查者：`second-seat-fresh-context-round5`（fresh context / read-only / same-model bounded / Maker≠Checker）
- 宣稱上限：`TEST_ENV_ONLY`；`host_authenticity_verified=false`
- 判定：**FAIL** — blocking **6** / major **3** / minor **2**
- 主體：`REVIEW-SUBJECT.json` digest `sha256:7bc86d984c7f20f3905e857365b725c3e06615b8164de10350c15e3f4bbebd8d`，141 files（獨立重算一致；missing/changed/extra 全 0）
- 範圍：原基線＋Owner 2026-12-29 20:05/20:12 追加 MVP 模式。

## 獨立重跑

- pytest（bundled Python、`PYTHONDONTWRITEBYTECODE=1`、`PYTHONUTF8=1`、`PYTHONPATH=<segment2>/src;<segment2>`、`-B -m pytest -q -o addopts= -p no:cacheprovider --basetemp <temp>`）：exit **0**，tail：`247 passed, 112 subtests passed in 12.66s`（raw `second-seat/review-round5/pytest-round5-raw.txt`）。
- 動作前後 source 樹快照（排除 `second-seat/**`）：1061 files / 15,278,952 bytes；canonical manifest `sha256:103c71986de9eea75ba15021b0c5c688850c0e8353eb181516a7200b3ebaf096` 前後相同；added/removed/changed 皆空；subject digest 重算仍一致。
- Round5 probe：77 cases、expectation_met **66** / unmet **11**；unmet：`R5-D04, R5-D05, R5-A02, R5-MC06, R5-MC07, R5-MC08, R5-MC09, R5-MC10, R5-MC11, R5-MC14, R5-V04`。全部 mutation 只在系統 temp；raw `second-seat/review-round5/probe-run.json`。

## R4-F-01 / R4-F-02 收尾

| Finding | 結論 | 證據 |
|---|---|---|
| R4-F-01 (blocking) | **closed** | `R5-D02`：HANDOFF/FINAL 已無未更正的 attempt-1 task cancelled／all rolled back 宣稱；明寫 terminal close ok、task cancel 失敗 `stable_pane_required`、`rollback_ok=false`、task/audit retained、未重派；attempt3 才是 `rollback_ok=true`。 |
| R4-F-02 (minor) | **closed** | `R5-J01`：鏈斷後 `mode=COMPOSITE_SHADOW`、`dispatch_frozen=true`、`end_reason=JOURNAL_CHAIN_INVALID`、alerts 含 `JOURNAL_CHAIN_INVALID`、notifier 有 `JOURNAL_CHAIN_INVALID_FREEZE`、can_dispatch=false、ACTIVATION_DENIED 入帳；R3-F-05 已一併關閉。 |

## 關鍵結論

- **原基線安全負例仍過**：R3-F-01 enforce transition／payload detector、R3-F-02 caller sleep override／偽造 registry、R4-F-02 鏈斷硬 freeze、R3-F-06 evidence 08 journal projection（25 條件、n=7、MVP 事件未進分母）全部維持；approve 四面、雙真 canary、116/300 分母、偽造收據／統計／header、fake vs real crossclaim 全拒。
- **MVP 正常路徑與 journal/evidence 一致**：mode 預設關、Owner source 可開、daemon source 被拒、逐件核准（缺失／自稱／過期／不符／重用）與正常單席派工核心測試過；live journal 67 events chain ok，CARD-MVP-002 全鏈 mvp=true+board_card_id、reply COMPLETED、dropped=false、redispatch=0、CLOSE_CARD、board DONE，evidence 11 dispatch `ctx_2de0700b0b3f`／task `task_203ed905e444`／deliverable `sha256:15264c9f...c37c88d` 一致；WO-001 只有 pending+indeterminate、BLOCKED、無 DISPATCH_DISPATCHED、未重派，總共僅一件 MVP 真 dispatch；UX 數字與事件時間一致；kill switch 閂鎖／3.7ms 拒／dispatcher 0 與 live evidence 相符；activation criteria sha 未改。
- **但 MVP 操作介面／狀態機有 6 個 blocking**（詳下）；另有 3 個 major、2 個 minor。這些是未驗證完成的邊界或會導致未核准／並行／越界派工或治理失真的問題，依判定規則為 **FAIL**。

## Findings

### R5-F-01 — BLOCKING

- **mvp_courier.py dispatch honors unvalidated --workdir/--agent/--from-handle overrides, bypassing MVP partition and single-Codex scope**
- 案例：`R5-MC07`
- 影響：The delivered operational dispatch command can launch a REAL_MVP Orca worker outside the isolated segment2/mvp/work partition and/or with an arbitrary --agent, even though DispatchWhitelist accepted the order because order fields are in scope. This defeats the explicit single-Codex-seat and partition confinement.
- 修正：Remove or hard-validate all dispatch overrides before any write-ahead/dispatcher call: resolve --workdir and require it to be inside ROOT/order['partition']; allow only agent='codex'; require --from to equal the recorded coordinator terminal handle; restrict --seat-spec-file to mvp/seat-specs; add adversarial tests.

### R5-F-02 — BLOCKING

- **Indeterminate first MVP dispatch does not hold the single seat; a second work order dispatches**
- 案例：`R5-MC06`
- 影響：max_inflight=1 and one-at-a-time are enforced only after a successful DISPATCH_DISPATCHED event. An ambiguous dispatch that may have started a real worker is marked INDETERMINATE/requires L1 review but is treated as inactive, so a second REAL_MVP work order can be dispatched in parallel.
- 修正：Treat unresolved DECISION_PENDING / INDETERMINATE_MARKED for MVP work orders as active holds until an explicit terminal resolution event exists (or a separately validated NOT_APPLIED/refused closure). Ensure a second work order is rejected with MVP_ONE_AT_A_TIME_ACTIVE_WORK_ORDER; test unknown/exception outcomes.

### R5-F-03 — BLOCKING

- **mvp_courier.py complete marks board DONE and frees seat when reconciliation reports dropped=true/recovered=false**
- 案例：`R5-MC09`
- 影響：When read-only requery cannot observe task-list or dispatch-show, reconciliation is intentionally skipped, yet the CLI still emits CLOSE_CARD/DONE and marks the UX drop count as 0. This frees the single seat and permits the next MVP work order while the prior order is unresolved/dropped, violating one-at-a-time/reconcile-before-next.
- 修正：Only emit schedule/CLOSE_CARD when reconcile_row exists and dropped=false (or recovered=true). Otherwise leave card IN_PROGRESS/BLOCKED, record dropped_count=1, return nonzero, and keep the seat held. Ensure a second work order is rejected until an explicit resolution. Add tests for dropped/unrecovered and missing probe outputs.

### R5-F-04 — BLOCKING

- **mvp_courier.py complete accepts an out-of-partition --deliverable and records COMPLETED under an in-partition path**
- 案例：`R5-MC10`
- 影響：A file outside segment2/mvp/work can satisfy completion and its digest is recorded as if it were the in-partition deliverable; combined with the double-hash defect (R5-F-11) the recorded digest does not even match the external bytes. This defeats deliverable containment and can forge a COMPLETED/DONE result from an unrelated existing file.
- 修正：Resolve --deliverable and require it to remain within ROOT/segment2/mvp/work and to match the declared order paths before hashing; reject outside paths/nonexistent files; record the canonical contained path and correct sha256.

### R5-F-05 — BLOCKING

- **mvp_courier.py request work_order_id path traversal writes envelope outside mvp/envelopes and segment2 root**
- 案例：`R5-MC08`
- 影響：An untrusted structured work-order JSON can make the request command write an envelope outside the intended envelopes directory and even outside the segment2 root, while the journal also accepts the traversal-shaped work-order id. This is a filesystem write-boundary escape from the MVP request intake.
- 修正：Validate work_order_id with a strict path-free regex before any filesystem use (reject '/', '\\', '..', absolute/drive paths, control chars), resolve the envelope path and assert it is relative to ROOT/mvp/envelopes before atomic_write_json, and validate target/partition/spec scope before any write.

### R5-F-06 — MAJOR

- **MvpModeController with journal=None trusts a handwritten state/mvp-mode.json and returns dispatch allowed**
- 案例：`R5-A02, R5-A01`
- 影響：The class-level invariant 'journal authoritative; handwritten state file alone can never enable' is violated when the public default constructor is used without a journal. Shipped CLI/service callers attach a journal, so this is not reachable through the documented commands, but it is an unsafe default/API contract and could be reached by future code or tests.
- 修正：When journal is None, return base disabled state / MVP_MODE_DISABLED or refuse dispatch_gate outright; never promote UNVERIFIED_STATE_FILE_READ_ONLY to allowed. Add a regression test constructing MvpModeController(root, journal=None) with a handwritten enabled file.

### R5-F-07 — BLOCKING

- **EXIT-GATE claims round5 final reseal and EW-06/07 rollback records in seal/restore while the current 145-file archive predates MVP**
- 案例：`R5-D04`
- 影響：The authoritative EXIT-GATE falsely states that post-round5 final reseal values/records are already present and marks seal/rollback acceptance true, while the only archive is the pre-MVP 12:49 seal. This is an unverified completion claim; Owner could believe EW-06/07 and MVP artifacts were sealed/restored when they were not.
- 修正：Label the current 12:49 145-file archive explicitly PRE_FINAL_RESEAL_PENDING (keep old hashes/file count clearly historical) and set seal/rollback-in-seal conditions false until an actual final reseal. After the post-round5 fixes, reseal/readback/restore, verify the new manifest includes MVP files and EW-01..07, then update EXIT-GATE.

### R5-F-08 — MINOR

- **MVP-USAGE.md and LOOP-LOG.md still quote 21 remaining activation conditions instead of 25**
- 案例：`R5-D05`
- 影響：Two user-facing documents understate four stale Tailscale evidence conditions, contradicting evidence 08 and HANDOFF/FINAL/EXIT-GATE (25).
- 修正：Update MVP-USAGE.md and LOOP-LOG.md to state 25 remaining conditions (21 + 4 TS-L* evidence-stale) and align explanations.

### R5-F-09 — MINOR

- **Owner approval provenance is not propagated to most post-approval MVP lifecycle events**
- 案例：`R5-V04`
- 影響：All card-002 events carry mvp=true and board_card_id and dispatch is approval-gated, but the literal requirement that dispatch/board/reply/reconcile/schedule events carry owner_approved/owner_approved_at is only met for the decision/dispatch pair. Audit provenance must follow links rather than each event.
- 修正：Propagate owner_approval_id, owner_approved and owner_approved_at into all post-approval MVP board/reply/reconcile/schedule/seat/UX events (and OUTCOME), or explicitly amend the contract and tests to state where approval provenance is carried.

### R5-F-10 — MAJOR

- **mvp_courier.py approve silently reuses an existing approval_id bound to another order and emits false approval evidence**
- 案例：`R5-MC11`
- 影響：Dispatch still fails closed on binding mismatch (verify_owner_approval compares journal row), but the CLI reports success, rewrites a different work order as owner-approved, and overwrites the approval evidence JSON with false bound fields. Operational/audit integrity is compromised and an Owner could be misled.
- 修正：If an approval_id already exists, require every bound field (work_order_id, spec_hash, board_card_id, owner_approved_at, source) to match; reject mismatch with nonzero exit and do not rewrite work order/evidence. Add idempotent re-approve test and mismatch test.

### R5-F-11 — MAJOR

- **mvp_courier.py complete double-hashes deliverable bytes, recording sha256(hex) instead of sha256(file)**
- 案例：`R5-MC14, R5-MC10`
- 影響：Any completion through the documented mvp_courier.py complete command records a digest that cannot be verified against the deliverable file, contrary to evidence/11's correct sha256 convention and the structured reply contract.
- 修正：Use 'sha256:' + file_sha256(path) (or sha256_prefixed(Path.read_bytes())) and add a test asserting recorded digest == hashlib.sha256(file bytes). Also correct the input-brief digest generation if its contract is raw file bytes.

## 本次寫入檔案（全部在 `second-seat/**`）

- `second-seat/review-round5/source-snapshot-before.json`
- `second-seat/review-round5/source-snapshot-after.json`
- `second-seat/review-round5/source-snapshot-comparison.json`
- `second-seat/review-round5/subject-verification.json`
- `second-seat/review-round5/verify_subject.py`
- `second-seat/review-round5/pytest-round5-raw.txt`
- `second-seat/review-round5/pytest-round5-exit.txt`
- `second-seat/review-round5/probe_adversarial_round5.py`
- `second-seat/review-round5/probe-run.json`
- `second-seat/review-round5/probe-run-stdout.txt`
- `second-seat/review-round5/build_round5_review.py`
- `second-seat/ADVERSARIAL-CASES.json`
- `second-seat/round5-review.json`
- `second-seat/round5-review.md`

無任何 subject/source/evidence/config/test/state 檔案被修改；未寫 `CLOSEOUT-CONFIRMATION.json`（依指示留待最終封存讀回後）。

