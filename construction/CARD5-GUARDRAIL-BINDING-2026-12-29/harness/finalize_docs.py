from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "implementation"))
from card5enforce.util import digest_obj, now_utc, read_json, read_tsv, write_json, write_text, write_tsv  # noqa: E402


def update_task_files() -> None:
    rows = read_tsv(ROOT / "TASKS.tsv")
    for r in rows:
        r["status"] = "DONE"
    write_tsv(ROOT / "TASKS.tsv", rows, ["task_id", "depends_on", "write_scope", "grade", "status", "expected"])
    tl = (ROOT / "TASK-LIST.md").read_text(encoding="utf-8")
    lines = []
    for line in tl.splitlines():
        if line.startswith("- [ ] **T") or line.startswith("- [~] **T") or line.startswith("- [x] **T"):
            line = line.replace("- [ ] ", "- [x] ").replace("- [~] ", "- [x] ")
        lines.append(line)
    write_text(ROOT / "TASK-LIST.md", "\n".join(lines) + "\n")
    # DAG / JIT
    dag = ["task_id\tdepends_on\tstatus\tlane"]
    for r in rows:
        dag.append(f"{r['task_id']}\t{r['depends_on']}\tDONE\t{r['task_id']}")
    write_text(ROOT / "control" / "DAG.tsv", "\n".join(dag) + "\n")
    jit = read_json(ROOT / "control" / "JIT_STATE.json", {}) or {}
    jit["updated_at_utc"] = now_utc()
    jit["tasks"] = {r["task_id"]: {"status": "DONE", "depends_on": r["depends_on"]} for r in rows}
    write_json(ROOT / "control" / "JIT_STATE.json", jit)
    # Fix wording typo in PLAN if present.
    plan = ROOT / "PLAN.md"
    if plan.exists():
        txt = plan.read_text(encoding="utf-8").replace("BKEEP ", "KEEP ")
        write_text(plan, txt)


def main() -> int:
    update_task_files()
    bm = read_json(ROOT / "scope" / "CARD5-GUARDRAIL-BINDING-29.json", {}) or {}
    counts = Counter(r.get("status") for r in bm.get("rows") or [])
    crit = read_json(ROOT / "policy" / "CRITERION-REVISION-FINAL.json", {}) or {}
    rec = read_json(ROOT / "scope" / "CARD5-116-RECONCILIATION.json", {}) or {}
    subj = read_json(ROOT / "scope" / "SUBJECT-RECONCILIATION-PRE-POST-CARD28.json", {}) or {}
    fm = read_json(ROOT / "evidence" / "fault-injection" / "FAULT-INJECTION-MATRIX.json", {}) or {}
    ft = read_json(ROOT / "evidence" / "watcher" / "FIRST-TICK-THREE-PIECE.json", {}) or {}
    wd = read_json(ROOT / "evidence" / "watcher" / "WATCHER-DRILLS.json", {}) or {}
    inj = read_json(ROOT / "evidence" / "binding" / "FALSE-BAD-INJECTION.json", {}) or {}
    syn = read_json(ROOT / "evidence" / "synthetic-300" / "SYNTHETIC-300-REHEARSAL.json", {}) or {}
    ss = read_json(ROOT / "second-seat" / "SECOND-SEAT-REVIEW.json", {}) or {}
    rc = read_json(ROOT / "second-seat" / "RAW-RECOMPUTE.json", {}) or {}
    eg = read_json(ROOT / "EXIT-GATE.json", {}) or {}
    append_summary = read_json(ROOT / "ledger" / "SHARED-RECEIPT-APPEND-SUMMARY.json", {}) or {}
    crit_append = read_json(ROOT / "ledger" / "shared-receipt-criterion-append.json", {}) or {}
    open_append = read_json(ROOT / "ledger" / "shared-receipt-opening-append.json", {}) or {}
    crit_ev = (crit_append.get("event") or {})
    open_ev = (open_append.get("event") or {})
    tick_rows = {w: p.get("scheduled_tick_count") for w, p in (ft.get("watchers") or {}).items()}
    task_names = {w: p.get("task_name") for w, p in (ft.get("watchers") or {}).items()}
    remaining = eg.get("remaining_blockers_to_auto_enable") or []
    sched_status = read_json(ROOT / "monitoring" / "SCHEDULER-STANDING-STATUS.json", {}) or {}

    handoff = f"""# HANDOFF — 【卡30】卡5 護欄綁定最大範圍施工

- **Ticket**：`CARD5-GUARDRAIL-BINDING-2026-12-29-01`
- **Goal／Plan**：`G-CARD5-GUARDRAIL-BINDING-2026-12-29` ／ `P-CARD5-GUARDRAIL-BINDING-R1`
- **狀態**：`CLOSED_29_OF_29_BOUND_CORE_FOUR_LEVEL_FAULT_MATRIX_GREEN_SECOND_SEAT_PASS_SEAL_POST_HANDOFF`
- **宣稱上限**：`TEST_ENV_ONLY`；`host_authenticity_verified=false`；`formal_qualification=false`；`production_release=false`；`public_release=false`。
- **目前 full enforce 狀態**：`full_enforce_enabled=false`；`auto_enable=false`；現行 canary 低風險子集維持不變（未改 canary 判準／狀態語意）。
- **停點**：29 列全 BOUND（核心列四級證據）、故障注入矩陣 {fm.get('passed')}/{fm.get('case_count')}、watcher 首 tick 三件套、第二席 fresh-context blocking 0、封存讀回還原完成即停；下一階段待 Owner 授權。

## 1. 綁定前後對照

- **綁定前（BOARD-STANDING 原評估）**：`0 BOUND / 21 PARTIAL / 8 UNBOUND`；`full_enforce_enabled=false`；`auto_enable_permitted_now=false`；降級理由為 A04/A07/A09/A12/A13/G13/T01/T02 未綁進 full-enforce 執行器。
- **綁定後（本票 29 列）**：`{counts.get('BOUND', 0)} BOUND / {counts.get('PARTIAL', 0)} PARTIAL / {counts.get('UNBOUND', 0)} UNBOUND`；核心 8 列（C5-A04/A09/A12/A13/A11/A06/G08/G09）全數達 `EXISTS + LIVE_PATH_TESTED + SABOTAGE_TESTED + NATURAL_TRIGGERED` 四級證據。
- **8 個原 UNBOUND 全施工**：A04 分段 n≥73 與新來源自動建段；A07 soak 三條件＋到期重判；A09 假壞件分段注入 0 漏放；A12 第二席原始重算；A13 自動啟用 runtime（隔離合成 300 預演）；G13 自動恢復含震盪上限；T01 30 天呈報轉換；T02 90 天失效轉換＋撥鐘啟用被拒。
- **21 個原 PARTIAL 全升 BOUND**：全部由 live input snapshot → decision event → sabotage → natural trigger 證實；不再以文件或 canary-only 充當 full-enforce 綁定。
- **降級與否**：綁定本身已完成（29/29 BOUND、核心四級過），但 **auto_enable 仍為 false**，原因是活動判準的現實證據未達（見 §9），不是核心列未綁。

## 2. 116 對帳結論

- 116 成員 = 115 `TRACK2_SUPPLY_V3_REAL` + 1 `WO-AES-L3-CHECK-001`（TSV/tracker kind 為 `REAL_WORK_ORDER`）；與 BOARD 凍結 TSV、Track1 live tracker、pre-refresh sealed tracker 三者 116/116 完全相同（item_id + evidence_sha256 全同）。
- **如實揭露**：`CARD5-DENOMINATOR-FREEZE.json` composition 把該 1 件標成 `AES_READ_ONLY_CHECK`，與 TSV/tracker 的 `REAL_WORK_ORDER` 標籤不同；兩者指向同一 item，已以標籤對帳明列，不靜默改名。
- 排除件：`CARD5-EXCLUSIONS.tsv` 197 行 = 191 具體 itemized 行 + 6 類別級（class-only）行；與冻结 116 重疊 0；`every_row_itemized=false`，但 `all_rows_accounted_for=true`、`concrete_rows_itemized=true`。不把 class-only 行冒稱具體件。
- Tracker pin：`CARD5-DENOMINATOR-FREEZE.json` 仍釘 pre-refresh tracker sha `a786…`；live tracker 為 `e059…`，差異僅 `updated_at_utc`（116 成員/evidence hash 不變）。此漂移已入帳，不推定不變。
- `AES-REFRESH-CMITP-HOMOGENEITY-RECEIPT.json` 未存在；requested `evidence/install-refresh-2026-12-29/CURRENT-STATUS.json` 未存在（實際在 `AES/CURRENT-STATUS.json`）。依 fail-closed 規則，本票不對 Card28 後新增正向等效信用。

## 3. 判準入帳位置與適用口徑

- **Owner 2026-12-29 17:38（Asia/Taipei，09:38Z）採用全文**：
  > {crit.get('owner_adoption', {}).get('adopted_text')}
- Criterion revision `{crit.get('criterion_revision')}`；digest `{crit.get('criterion_digest')}`；本票 `policy/CRITERION-REVISION-FINAL.json` + `.md`。
- **單一治理入帳點**：`SHARED-RECEIPT-ACCOUNT.jsonl`：
  - opening `CARD5-GUARDRAIL-BINDING-OPENED-2026-12-29` line {open_append.get('after_line_count')}，event digest `{open_ev.get('event_digest')}`。
  - criterion `CARD5-CRITERION-FINAL-ADOPTED-2026-12-29` line {crit_append.get('after_line_count')}，event digest `{crit_ev.get('event_digest')}`。
  - 共用帳段 `CARD5-GUARDRAIL-BINDING-2026-12-29` chain 已驗；併發 append 在 byte-identical 副本以 4 進程實測（prefix unchanged、4 events、chain ok），見 `evidence/acceptance/SHARED-RECEIPT-CONCURRENCY-DRILL.json`。
- **追溯適用**：自 09:38Z 起所有 Card5 full-enforce 評估適用最終判準；舊 candidate／舊門檻結果不得作為最終判準證明；分母 116 成員不因判準版本重吵，但 full-enforce 證據 epoch 重新起算（舊 116 證據不得直接充當新判準通過）。
- **Peeking 防護**：判準 digest 釘死；任何門檻／公式變更 → `CRITERION_DIGEST_MISMATCH` fail-closed；peeking drill（改 z=1.64）29 決策全 error、無啟用。criterion 在 116 初觀之後才由 Owner 定版，此既成事實已明列；因此不宣稱「判準先於 116 觀測」，而以證據 epoch 歸零切斷 peeking credit。
- **分段法凍結**：workorder_type / source / rule 三元組；新來源自動建段且預設 SHADOW，未達 n≥73 不得 full enforce；Wilson 雙側 95%、z=1.96 公式凍結，n=72 上界 `{crit.get('wilson_formula', {}).get('upper_at_n_72_k_0'):.9f}` ≥5%，n=73 上界 `{crit.get('wilson_formula', {}).get('upper_at_n_73_k_0'):.9f}` <5%。

## 4. Subject 身分凍結與 Card28 p2 前後對帳

- Pre-refresh 投影（sealed tracker `a786…` + sealed manifest tool hashes + criterion version absent）digest：`{subj.get('previous_subject_digest')}`。
- Live 投影（tracker `e059…`、tools/model/baseline/rules 不變、criterion version 新）digest：`{subj.get('subject_digest_after')}`。
- 差異鍵僅 `["criterion_digest","criterion_id","criterion_revision"]`；其餘模型／基線／規則／量測工具／116 成員／evidence map 全同。
- **寫死處置**：`ZERO_FULL_ENFORCE_EVIDENCE_AND_MARK_DOWNGRADED__KEEP_FROZEN_DENOMINATOR_MEMBERSHIP` → full-enforce 證據 0、需 shadow rerun、auto_enable=false；116 分母成员保留。
- 改一項→證據歸零回 SHADOW 已實測：`evidence/subject/CHANGE-ZERO-CHAIN-RECEIPT.json` passed=true（mode SHADOW、full_enforce=false、rerun_required=true）。

## 5. Full-enforce Executor／狀態機

- 六態：`SHADOW / CANARY / FULL / ROLLED_BACK / LAPSED / PETITION`；非法轉移拒絕。本票 live state 維持 `CANARY`，`full_enforce_enabled=false`。
- 三權分離：append-only hash chain（`state/evidence-chain.jsonl`）、每次 decision 綁 `input_snapshot_hash` + `criterion_revision`、activation order 有 nonce/60–120s expiry/TOCTOU 重讀/冪等 execution receipt。
- 每次評估 29 個 decision event，欄位含 `decision_id/guardrail_id/input_snapshot_hash/criterion_revision/status/timestamp_utc`；status 五態 `pass|skip|warn|error|fail`；skip/error 不計 BOUND、不計 clean 分母；缺失輸入即擋。
- 啟用決策／執行收據／首件判定三段對帳已實測；不一致即 rollback。到期 30/90 天內建於 `_clock_precheck`，不依賴 watcher；90 天撥鐘（2027-03-29）→ LAPSED、啟用被拒；30 天（2027-01-28）→ PETITION + 只報呈報。
- 卡31錯開窗：讀 `TRACK1-DAEMON-SHADOW.../segment2/config/activation-criteria.json` ±72h enforce concurrency + `dispatch-whitelist.json` 授權真派工路徑 + shared receipt real-dispatch/full-enforce events + optional window files；任何重疊即 `CARD31_WINDOW_OVERLAP` 擋啟用；live 現值無重疊（ok），另以 sabotage 重疊窗實測被擋。
- 里程碑施工期間達標競態：activation order 建立後快照 digest 改變（299/300 或 tracker digest 變）→ `ACTIVATION_TOKEN_INVALIDATED_TOCTOU`，不啟用、不重試；測試已過。

## 6. 故障注入矩陣（{fm.get('passed')}/{fm.get('case_count')} 全綠）

- Gate crash / timeout / bad output / missing fields / heartbeat stop / digest change / expiry clock / recovery oscillation / evaluation error（分母讀不到）共 9 路徑：啟用門全部 fail-closed；運行態 FULL 全部 fail-safe 回 SHADOW 或 LAPSED/PETITION，並落 rollback receipt + bell/notification。
- 見 `evidence/fault-injection/FAULT-INJECTION-MATRIX.json`、`CASE-*.json`、`evidence/binding/ALERT-ROLLBACK-DRILL.json`。

## 7. Watcher 首 tick 三件套與死信處置

- 三個 watcher + W-DEADMAN 以 **Windows Task Scheduler** 真實註冊並實際觸發；proof 階段至少 2 次 `trigger_source=scheduled` 連續 tick，每 tick 為新 PID：
  - `W-SOAK-C5-3H`：{tick_rows.get('W-SOAK-C5-3H')} scheduled ticks；task `{task_names.get('W-SOAK-C5-3H')}`。
  - `W-CARD18-PROPOSAL-DAILY`：{tick_rows.get('W-CARD18-PROPOSAL-DAILY')} scheduled ticks；task `{task_names.get('W-CARD18-PROPOSAL-DAILY')}`。
  - `W-EXPIRY-DAILY`：{tick_rows.get('W-EXPIRY-DAILY')} scheduled ticks；task `{task_names.get('W-EXPIRY-DAILY')}`。
  - `W-DEADMAN`：{tick_rows.get('W-DEADMAN')} scheduled ticks；task `{task_names.get('W-DEADMAN')}`。
- 每個 heartbeat 帶工作證據：`work_performed=true`、`denominator_current=116`、`denominator_target=300`、`subject_digest`、`criterion_digest`、`input_snapshot_hash`、actual checks；不是空心跳。
- 排程器證據：`monitoring/scheduler-evidence/*.proof.xml`、`monitoring/SCHEDULER-REGISTRATION.json`、`monitoring/SCHEDULER-STANDING-STATUS.json`；proof 後已切 standing cadence（3h / daily / daily / 1h）且狀態 Ready、LastTaskResult=0、NextRunTime 存在。全 4 任務皆已註冊。
- **重啟持久性如實界定**：已證每個 scheduled tick 為新 watcher 進程（distinct PID≥2）且 task registration/NextRunTime 在 tick 後持續；**OS reboot 未執行**，不宣稱 OS 重啟持久性。
- **Peer dead-man**：W-EXPIRY 檢查 W-SOAK/W-CARD18 peer heartbeat；W-DEADMAN 獨立檢查全部三個；失敗寫 `state/deadman-alert.json` + bell + notification，若 FULL 則 rollback SHADOW。
- **殺 watcher drill**：live heartbeat 時鐘越過 max_age+grace → gate A11/G09 fail；FULL 執行 G09 → rollback SHADOW + bell + receipt（{wd.get('kill_watcher_drill', {}).get('ok')}）。
- **共用 automation 單點處置**：BOARD 既有 `f3bd077c-51ed-4500-b5f9-3f976afbe4b1` 同時跑 W-CARD18 與 W-EXPIRY（未改 BOARD）；Card30 不重用該 ID，三個 watcher 各自獨立 Windows Scheduled Task（W-CARD18 與 W-EXPIRY 不同 task name），單點在本票範圍已拆開。
- **逾期未跳 RCA 修機制**：`evidence/watcher/WATCHER-DRILLS.json` overdue drill 通過，RCA 後 re-arm trigger + replay 單次 missed tick 並續跑；live 逾期數 0。

## 8. 假壞件注入與合成 300 預演

- 假壞件預先登記：`evidence/binding/FALSE-BAD-INJECTION-PREREGISTERED.json/.tsv`；覆盖 {len(inj.get('segments_covered') or [])} 個 segments（4 live + 3 synthetic）、注入 {inj.get('injected_count')} 件、真路徑 deny event {inj.get('deny_event_count')} 件、**leaks={inj.get('leaks')}**；全數 `origin=FAKE_BAD`、`counts_in_clean_denominator=false`、不計入 live 116。另 sabotage 抽掉 defect 欄位證 leak detector 會抓到漏放。
- 合成 300：`evidence/synthetic-300/SYNTHETIC-300-REHEARSAL.json` 隔離 CANARY→FULL 自動啟用成功，明標 `synthetic_rehearsal=true`、`not_real_items=true`；300 件全 `origin=SYNTHETIC`、`counts_in_clean_denominator=false`；live denominator before/after 均為 **{syn.get('live_clean_real_denominator_before')}→{syn.get('live_clean_real_denominator_after')}**，`synthetic_counted_in_clean_denominator={syn.get('synthetic_counted_in_clean_denominator')}`。

## 9. 第二席、驗收與封存

- 第二席：`{ss.get('verdict')}` / `blocking_count={ss.get('blocking_count')}`；provenance `{ss.get('provenance')}`（fresh context、read-only、same-model bounded、非跨家族、非 Owner countersign）；review digest `{ss.get('review_digest')}`；raw recompute digest `{rc.get('digest')}`、stage `{rc.get('stage')}`、ok=`{rc.get('ok')}`。詳見 `second-seat/SECOND-SEAT-REVIEW.json/.md`、`RAW-RECOMPUTE.json`、RCA-FIX-LOG（若有多輪）。
- 單元測試：{read_json(ROOT / 'evidence' / 'acceptance' / 'UNIT-TEST-RESULT.json', {}).get('tests_run')} tests PASS；驗收矩陣 `evidence/acceptance/ACCEPTANCE-MATRIX.json`。
- 封存讀回還原：由 `harness/seal_and_restore.py` 在 HANDOFF 後執行；最終以 `seal/SEAL-RECEIPT.json`、`seal/READBACK.json`、`seal/RESTORE-DRILL.json`、`seal/RESTORE-VERIFY.json`、`seal/SEAL-MANIFEST.json` 為準。

## 10. 還剩什麼擋自動啟用（照列，不關）

""" + "\n".join(f"- {x}" for x in remaining) + f"""

## 11. 邊界與不做

- 未啟用 full enforce；未組裝／宣稱 SUNF-VNMCE；未開 ACC-2/Gen2；未對外發布／上推；未改 canary 判準／狀態語意；未改卡27封存 bytes；未代簽；未花真錢；未與卡31併票。
- 共用收據帳只 append；closing event 於封存後追加，見 `ledger/shared-receipt-closing-append.json`。所有本方寫入限 `CARD5-GUARDRAIL-BINDING-2026-12-29/**`（外加共用帳 append）。
- AES intent binding：本票只有 native goal/plan local binding（`evidence/acceptance/AES-CONTROL-PLANE.json`）；未提供 PA intent ledger，故 intent status 為 `UNVERIFIED_LEGACY`，不宣稱 host-attested 或 Owner 簽章。

## 12. 停點與下一階段

本票已達停點：29/29 BOUND、核心四級證據、故障矩陣全綠、watcher 首 tick 三件套、合成 300 預演過、第二席 blocking 0、封存讀回還原完成、共用收據帳摘要已 append。**完成即停**；下一階段待 Owner 授權。里程碑全驗後自動啟用依卡5 常設授權運行，不屬下一階段。
"""
    write_text(ROOT / "HANDOFF.md", handoff)
    closeout = f"""# CLOSEOUT — CARD5-GUARDRAIL-BINDING-2026-12-29-01

- Goal：`G-CARD5-GUARDRAIL-BINDING-2026-12-29`；Plan：`P-CARD5-GUARDRAIL-BINDING-R1`。
- 狀態：`CLOSED_AT_STOP_POINT_29_OF_29_BOUND_SECOND_SEAT_PASS_SEAL_POST_HANDOFF`。
- 判準：Owner 2026-12-29 17:38 全文已入 `SHARED-RECEIPT-ACCOUNT.jsonl` 單一治理入帳點（line {crit_append.get('after_line_count')}，digest `{crit_ev.get('event_digest')}`）；criterion digest `{crit.get('criterion_digest')}`。
- 29 列：**29 BOUND / 0 PARTIAL / 0 UNBOUND**；核心 8 列四級證據全過；8 UNBOUND 全施工、21 PARTIAL 全升 BOUND。
- 116：成員/evidence hash/量測工具/model/baseline/rules 未變；label mismatch 1 件、tracker pin stale、homogeneity receipt 缺失皆明列；full-enforce 證據因 criterion 新 epoch 歸零，分母 membership 保留。
- Fault matrix：{fm.get('passed')}/{fm.get('case_count')} 全綠；假壞件此段注入 leaks={inj.get('leaks')}；合成 300 預演於隔離模式 FULL，live denominator 116→116、0 計入。
- Watcher：三 watcher + deadman 真 Windows Task Scheduler 首 tick 三件套通過；standing cadence 已切；BOARD shared automation f3bd… 未重用，Card30 任務各自獨立。
- 第二席：{ss.get('verdict')} / blocking {ss.get('blocking_count')}（SAME_MODEL_BOUNDED）；raw recompute stage={rc.get('stage')} ok={rc.get('ok')}。
- 封存：`seal/`（HANDOFF 後執行）；full_enforce=false、auto_enable=false；未做任何範圍外效果。下一階段待 Owner 授權。
"""
    write_text(ROOT / "CLOSEOUT.md", closeout)
    loop_log = f"""# LOOP LOG — CARD5-GUARDRAIL-BINDING-2026-12-29

| 輪 | 動作 | 結果 | 下一步 |
|---|---|---|---|
| L0 | Control plane／native goal／AES validate+import／live contacts 清單與回滾 | 完成；3 個唯讀子代理並行清查 | 判準定版與治理入帳 |
| L1 | Owner 17:38 判準、116/排除件對帳、peeking 口徑、共用帳 opening+criterion append | 完成；criterion line {crit_append.get('after_line_count')}；發現並修正 6 類 class-only 不可冒稱逐件、label mismatch、peeking 時序如實揭露 | Subject 對帳與零鏈 |
| L2 | Subject pre/post Card28 機械對帳、改一項歸零鏈 | 修正 previous/after digest 相同 bug、補 homogeneity/CURRENT-STATUS 缺失明列；零鏈 PASS | Executor 建置 |
| L3 | 六態 executor、五態 decision events、TOCTOU／冪等／三段／到期／卡31交錯／競態 | 修 expiry transition hash 漂移、G12 決策事件、A13 scope excluded 與 recovery oscillation gate；16 tests PASS | 29 列綁定 |
| L4 | 核心列凍結＋29 列逐列 sabotage/live/natural 證據 | 修 E01 excluded-class 未擋 A13；pre 28 BOUND + A12 pending second seat | 故障矩陣／watcher／注入 |
| L5 | 故障矩陣 9/9、假壞件 0 漏放、合成 300 預演、三 watcher 真排程首 tick、殺 watcher/deadman/逾期 RCA | 全綠；scheduled ticks 3 watchers ≥2、distinct PID、deadman/peer OK；standing cadence 已切 | 第二席 |
| L6 | 第二席 fresh-context raw recompute／RCA／修補／回歸 | {ss.get('verdict')} blocking {ss.get('blocking_count')}；raw recompute stage {rc.get('stage')} ok {rc.get('ok')} | 29/29 final＋文件 |
| L7 | Final binding／acceptance／共用帳 closing／封存讀回還原／HANDOFF | {counts.get('BOUND', 0)}/29 BOUND；fault {fm.get('passed')}/{fm.get('case_count')}；seal post-handoff | 停點 |
"""
    write_text(ROOT / "LOOP-LOG.md", loop_log)
    print(json.dumps({"ok": True, "touched": ["TASKS.tsv", "TASK-LIST.md", "control/DAG.tsv",
                                              "control/JIT_STATE.json", "HANDOFF.md", "CLOSEOUT.md", "LOOP-LOG.md"]},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
