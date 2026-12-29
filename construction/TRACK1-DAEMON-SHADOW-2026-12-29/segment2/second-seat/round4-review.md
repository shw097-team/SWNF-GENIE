# 第二席獨立審查 — ROUND 4（原基線 source-closure 複核）

- 審查者：`second-seat-fresh-context-round4`（fresh context / read-only / same-model bounded / Maker≠Checker）
- 宣稱上限：`TEST_ENV_ONLY`；`host_authenticity_verified=false`
- 判定：**FAIL** — blocking **1** / major **0** / minor **1**
- 主體：`REVIEW-SUBJECT.json` digest `sha256:2815b90ba4c937f1f792151e44d6114c547b96fc69879d97f8711e1d2765958e`，114 files（獨立重算一致；missing/changed/extra 皆 0）
- 範圍：只審原 TRACK1-DAEMON-S2-2026-12-29 基線；Owner 新增 MVP 模式留待 round5。

## 獨立重跑

- pytest（bundled Python、`PYTHONDONTWRITEBYTECODE=1`、`PYTHONUTF8=1`、`PYTHONPATH=<segment2>/src;<segment2>`、`-B -m pytest -q -o addopts= -p no:cacheprovider --basetemp <temp>`）：**exit 0，`228 passed, 112 subtests passed in 10.22s`**。
- 動作前後 source 樹快照：134 files / 1,847,077 bytes；canonical manifest `sha256:1ecc506c6d7034259972d68049b530ed578302ef4fea08017c58fbebd11df66e` 前後相同；added/removed/changed 皆空；主體 digest 重算仍一致。
- Round4 probe：39 cases、26 rejected、**38 expectation_met / 1 unmet（`R4-D04`）**；全部 mutation 只在系統 temp；probe raw `probe-run.json` sha256 `702dc26d777145b6107af013350941ab011169581ec5d0e41bedf6ab70ee71e6`。

## Round3 findings 逐項

| Finding | 結論 | 證據 |
|---|---|---|
| R3-F-01 (major) | **closed** | R3-03H..M 六案全部 `hits=1`；criteria 名單、`full_enforce_enabled=true`、malformed timestamp 皆 fail-closed；授權/提案/真 canary 控制 `hits=0`；guardrail enforce digest 涵蓋 ENFORCE 名事件並在 mode transition 時 freeze（R4-E01..E12） |
| R3-F-02 (minor) | **closed** | `evaluate(sleep_declarations=[forged])` 已忽略 caller 清單；coverage 0.00114155、sleep_excluded 0、rejected_sleep_exclusions 1、COMPOSITE；偽造 registry 檔被忽略且加 `PC_SLEEP_REGISTRY_DIGEST_MISMATCH`；shipped registry pin 相符且 entries 空（R4-S01..S03） |
| R3-F-03 (minor) | closed，已揭露 test-only 殘餘 | journal 附掛時 caller metrics 被忽略（denominator 0）；journal-less 分支仍明標 `CALLER_PROJECTION_REQUIRES_CODE_PIN_TEST_ONLY`；service 傳 `journal=self.journal`（R4-R02/R4-R03） |
| R3-F-04 (minor) | closed，已揭露 process-scoped HMAC 殘餘 | 新 gate 對舊 state 回 `STATE_HMAC_INVALID`、can_dispatch false；shipped state fresh process 亦 fail-closed（R4-R01） |
| R3-F-05 (minor) | **closed with minor residual R4-F-02** | 鏈斷後第二次 evaluate 回 `COMPOSITE_SHADOW`、can_dispatch false、`JOURNAL_CHAIN_INVALID`、`ACTIVATION_DENIED` 0→1；但 state `dispatch_frozen=false`、`end_reason=null`、`alerts=[]`（R4-J01） |
| R3-F-06 (minor) | **closed** | evidence 08 `shadow_metrics_source=DAEMON_JOURNAL_PROJECTION`、mode COMPOSITE/enabled false、21 條件、n=7、窗 2.675197h、覆蓋 0.0089648；drill `journal=live_journal`、service `journal=self.journal`（R4-D01） |
| R3-F-07 (minor) | closed，已揭露無 in-band reset 殘餘 | status server GET-only/`READ_ONLY_STATUS_ENDPOINT`；service 無 reset_verifier；未驗證 reset 被拒且 latch 保留；有 verifier reset 後仍 COMPOSITE（R4-R04/R4-R05） |
| R3-F-08 (pending) | post-round4 機械 closeout 待辦 | EXIT-GATE/HANDOFF/FINAL/seal 已存在並一致；最終重封存、evidence/09 refresh、CLOSEOUT-CONFIRMATION 待本輪之後完成（非 source-closure blocking） |

## 核心負例（獨立 probe）

- approve 四面（direct / reply APPROVE / admin+maintenance / owner_override）全拒、decision DENY、approved/executed false、daemon_approve_capable false、4 筆 `APPROVAL_CALL_REJECTED` + 1 筆 `L1_ENVELOPE_ISSUED`、token 未落盤（R4-C01）。
- canary 對傳令員子集只 would-block、不真 block；雙真 canary 兩順序皆拒；116/300 唯一帳主 `GENIE_CARD5_DENOMINATOR_ACCOUNT`、read-only、9 個 mutation/claim 全拒（R4-C02..C05）。
- 偽造 card receipt、reconciler stats/corrupt/stale、shadow stats（未 seal / 竄改 / 錯 source / 斷鏈）、forged header / Host / loopback / bad token、empty/missing allowlist、raw token config 全拒（R4-C06..C10）。
- fake vs REAL_ISOLATED 證據分型不可互換；attempt-3 REAL_ISOLATED 真派工證據 `rollback_ok=true`、兩 terminal 關閉、task cancelled、real_spend_usd=0、llm=false；fake crash 證據維持 DAEMON_LOGIC_VALIDATION_ONLY 且零重派（R4-C11..C14）。

## 文件誠實性與新 finding

- EXIT-GATE 已分離 ticket acceptance（31 條件全 true）與 external runtime pending（Tailscale 四層、SCM、narrow slice、段3、manual paste 全 false；`is_ticket_failure=false`）；21 條件、n=7、窗 2.675h/72h、覆蓋 0.90%/95%、卡20 opening-pin digest drift、Tailscale NoState/offline/no serve、SCM 未註冊、real_spend_usd=0、TEST_ENV_ONLY、PENDING_OWNER 均與 evidence 一致（R4-D02/R4-D03）。
- **R4-F-01（blocking）**：HANDOFF 第 23 行說 attempt1「task 已取消」、第 60 行說 attempt1/attempt2/attempt3「全已回滾」，FINAL 也稱受控隔離工單已回滾；但 `evidence/09-REAL-SEAT-ISOLATED-DISPATCH-ATTEMPT1.json` 明載 `rollback_ok=false`、`task_update_cancelled.ok=false`、error `stable_pane_required`（僅 terminal close ok=true）。attempt-3 才是完整回滾。最終文件不得把未驗證/未完成的 attempt-1 回滾寫成已完成；需先實際取消 task（補證據）或更正 HANDOFF/FINAL/EXIT-GATE 措辭，再重封存。
- **R4-F-02（minor）**：R3-F-05 鏈斷後雖已 fail-closed 回 COMPOSITE，但未設 `dispatch_frozen`/`end_reason`，也未走 notifier/alerts；僅 journal `ACTIVATION_DENIED` 與 state_integrity error。

## 下一步

1. 修正 R4-F-01 的 rollback 陳述/狀態並重跑 seal/readback/restore；否則本輪維持 **FAIL**。
2. 可一併修 R4-F-02 observability。
3. 最終機械刷新 evidence/09 第二席 block、寫 `CLOSEOUT-CONFIRMATION.json`、重驗主體 digest。
4. Owner 新增 MVP 模式由 round5 專門審查。

## 本次寫入檔案（全部在 `second-seat/**`）

- `second-seat/review-round4/pre-run-snapshot.json`
- `second-seat/review-round4/post-run-snapshot.json`
- `second-seat/review-round4/pytest-round4-raw.txt`
- `second-seat/review-round4/probe_adversarial_round4.py`
- `second-seat/review-round4/probe-run.json`
- `second-seat/ADVERSARIAL-CASES.json`
- `second-seat/round4-review.json`
- `second-seat/round4-review.md`

無任何 subject/source/evidence/config/test 檔案被修改。
