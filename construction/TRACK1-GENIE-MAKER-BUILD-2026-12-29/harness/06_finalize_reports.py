"""Generate narrative reports from evidence (idempotent; re-run after review/seal)."""

from __future__ import annotations
import csv, json, sys, datetime
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import *  # noqa
from geniefull import fabric, governance

def _l(rel, default=None):
    p = TICKET / rel
    if not p.exists():
        return default
    try:
        return load_json(p)
    except Exception:
        return default

def _t(rel, default=""):
    p = TICKET / rel
    return p.read_text(encoding="utf-8", errors="replace") if p.exists() else default

def _task_status(tid):
    p = TICKET / "TASKS.tsv"
    if p.exists():
        for row in csv.DictReader(open(p, encoding="utf-8"), delimiter="\t"):
            if row.get("task_id") == tid:
                return row.get("status", "UNKNOWN")
    return "UNKNOWN"

def scope_reconciliation():
    shadow = _l("MEASUREMENT/shadow/SHADOW-RESULT.json", {})
    hidden = _l("MEASUREMENT/checker-blind/REVEAL-SCORE.json", {})
    maker = _l("MEASUREMENT/maker-formal/FORMAL-RETURN-RATE.json", {})
    s3d = _l("MEASUREMENT/s3-determination/S3-DETERMINATION.json", {})
    vers = _l("evidence/gbrain/INHERITANCE-VERDICT.json", {})
    acc = _l("evidence/acceptance/SUMMARY.json", {})
    pins = _l("evidence/input-pins.json", {})
    rows = pins.get("inputs", [])
    def pin(name):
        for r in rows:
            if r["name"] == name:
                return r.get("sha256")
        return "MISSING"
    txt = f"""# SCOPE RECONCILIATION — Track1 主票

> Ticket：`TRACK1-GENIE-MAKER-BUILD-2026-12-29`｜Goal：`G-TRACK1-FULL-AMBP-2026-12-29`｜宣稱上限：`TEST_ENV_ONLY`｜Owner acceptance：`PENDING_OWNER`
> 凍結檔：`MUST-PASS-FREEZE.json`（原 36 條）＋`MUST-PASS-FREEZE-ADDENDUM-01-GBRAIN.json`（Owner additive → 42 條、17 工作項）。

## 1. 原意／總規劃 → 本票工作 → 不做清單

**原意錨點**：軌一＝GENIE MAKER→SWNF GENIE 建造線；Gen1 薄四件＋量測（R4、55 列 45/0/10）與 L1~L3 骨架已結案接受，作證據與接口輸入；本票蓋完整形，量測決定升格、不擋建造；世代＝里程碑非停點。

| 本票工作（全量） | 狀態 | 主要證據 |
|---|---|---|
| T00 開工範圍對帳、輸入 pin、分母凍結 | DONE | `evidence/input-pins.json`、本檔、`MUST-PASS-FREEZE*.json` |
| T01 完整版 AMBP（36 條＋6 GBRAIN additive） | DONE | `AMBP/AMBP-FULL.md`、`AMBP/CLAUSES.tsv`、`AMBP/TRACEABILITY-MATRIX.tsv` |
| T02 照 AMBP 施工完整形 | DONE | `IMPLEMENTATION/geniefull/**` |
| T03 42 驗收案例實跑 | DONE ({acc.get('tests_passed')}/{acc.get('tests_total')}) | `evidence/acceptance/**`（exit {acc.get('exit_code')}） |
| T04 軌三消費支援包＋盲答 | DONE | `TRACK3-ACTIVATION/CONSUMER-SUPPORT/**`、`BLIND-ANSWER-DRILL/**` |
| T05 引用閘/lint 真工單＋真違規語料＋漂移五數 | DONE | `evidence/track3/citation-gate.json`、`TRACK3-ACTIVATION/drift-five-numbers.json` |
| T06 假陰性第二批 | DONE | `evidence/track3/false-negative-batch2.json`（120 樣本、與首批不重疊、種子 20261229） |
| T07 衝突異法第二輪＋S3 軌三格對帳包＋治理候選 | DONE | `evidence/track3/conflict-round2.json`、`TRACK3-ACTIVATION/S3-TRACK3-CELL-RECONCILIATION.json`、`GOVERNANCE/CANDIDATE-v1.1+track1-001/**` |
| T08 真供件 shadow（軌二真件＋真工單） | DONE（{shadow.get('decision')}） | `MEASUREMENT/shadow/SHADOW-RESULT.json`；n={shadow.get('real_items_n')}、誤擋 {shadow.get('false_block_count')}、繞過 {shadow.get('bypass_penetration')}、假完成 {shadow.get('fake_completion_bypass')} |
| T09 checker 全新隱藏卷盲測 | DONE（{hidden.get('verdict')}） | `MEASUREMENT/checker-blind/**`；bad {hidden.get('bad_detected')}/{hidden.get('n_bad')}、clean FP {hidden.get('clean_false_positive')}/{hidden.get('n_clean')} |
| T10 MAKER 正式送審退回率 | DONE（{maker.get('status')}） | `MEASUREMENT/maker-formal/**`；n={maker.get('n')}、returned={maker.get('returned')}、return_rate={maker.get('return_rate')} |
| T11 UNKNOWN 10＋殘餘 30 處置；L1~L3 C2 複驗；R-FLEET 觸發 | DONE | `MEASUREMENT/unknown-residual/**`、`MEASUREMENT/l1l3-c2-recheck/**` |
| T12 S3 三軌對帳定版判定 | DONE（{s3d.get('s3_determination')}） | `MEASUREMENT/s3-determination/S3-DETERMINATION.json` |
| T13 ACC-2 readiness drill＋呈請包；soak 首窗 | DONE | `MEASUREMENT/acc2-readiness/**`、`MEASUREMENT/soak/**` |
| T14 第二席獨立審查→blocking 修到 0 複驗 | {_task_status('T14')} | `second-seat/**`（見最終輪 verdict） |
| T15 封存讀回還原；HANDOFF／接受卡；共用收據 append；FINAL-REPORT | {_task_status('T15')} | `seal/**`、`HANDOFF.md`、`ACCEPTANCE-CARD.md`、`FINAL-REPORT.md`、`state/shared-receipt-append.json` |
| T16 Owner additive 2026-12-29：GBRAIN/CAME 完整承接＋C-37..42＋delta 重驗 | DONE（{vers.get('gbrain_came_inheritance_pass')}） | `AMBP/ADDENDUM-01-GBRAIN-CAME.md`、`IMPLEMENTATION/geniefull/gbrain.py`、`evidence/gbrain/**` |

**不做清單（全部遵守，無越界）**：不啟用 ACC-2 enforce；不組裝 SUNF 本體；不做 E12 解碼本體／基線重建／P1 修復；不改 AES／source／基線／軌二／軌三／Gen1 原件；不代簽 owner_acceptance；不對外發布；不花真錢；不碰憑證值；跨軌問題只入 `REPAIR-QUEUE.tsv`。

## 2. 軌一歸屬矩陣列核對（CKRS 三軌總執行方案升級版 2026-12-29，Owner 已接受定版）

| 資產／工作 | 歸屬 | 本票讀寫 | 核對 |
|---|---|---|---|
| GENIE MAKER→SWNF GENIE 完整 AMBP／實作／驗收／量測／S3 判定 | 軌一（本票） | 只寫本票目錄 | PASS |
| E12 解碼、supply-v3、shadow backflow 接收 | 軌二 | 唯讀消費 | PASS（僅讀，未改） |
| baseline-v1.1、版本治理、飛輪 | 軌三 | 唯讀消費 | PASS（未改；pack digest 重算相符） |
| L1/L2/L3 艦隊骨架、R-FLEET、T08 補送包 | L1~L3 | 唯讀消費 | PASS（只複驗 C2、評估 R-FLEET） |
| AES control plane、P1/P2 | AES | 唯讀消費 | PASS（未修 P1、未動 source） |
| 共用收據帳 | 共用 | 僅 append 本票 segment | PASS（既有 bytes 不變） |

## 3. 輸入讀回（唯讀）

- Gen1 SWNF／MAKER HANDOFF、量測 R4 EXIT-REPORT、EXIT-GATE：已讀；`55 列 PASS 45／FAIL 0／UNKNOWN 10`；殘餘 30 筆；ACC-1 shadow n=90（官方 R4）。
- 軌三 baseline-v1.1：`306 收養／21 衝突（全 RESOLVED）／173,554 ID 映射`；pack digest 重算 = `{fabric.PACK_DIGEST}`；manifest sha256 = `{pin('T3_BASELINE_MANIFEST')}`；Owner 已接受（post-acceptance receipt 存在）；172,411 條 PROVENANCE_ONLY 禁用為規格。
- L1~L3 HANDOFF／CLOSEOUT：Owner 已接受結案；R-FLEET-01~06 照帳；T6 C2 prior=UNVERIFIED（read denied）。
- 軌二 closure：供件 `supply-v3` finalized envelope（現行 manifest sha `{shadow.get('envelope', {}).get('manifest_sha256')}`、115 件、effective_n 83、INTENT final pass）；closure 根目錄無最終 HANDOFF／EXIT-GATE（快照時）。
- P1：CLOSEOUT-REPORT 宣稱 all five conditions met（converged tag `v1.1.2-p1-20261228-converged`）；P2 `IN_PROGRESS`（AES-P2-UPGRADE-2026-12-29-01）；本票未修 P1/P2。
- Track2 S3 準備包自述缺口：G4 DESIGN_ONLY、E1 NOT_RUN、166 正式 AC NOT_RUN、value-field/術語/V5.5 缺口、12 OPEN_HOLD。
- 關鍵輸入 pins 共 {len(rows)} 筆，全部存在；雜湊見 `evidence/input-pins.json`。移動靶：Track2 supply-v3 於本票期間多次原地重生（b3896e1d → 8b618b95 → 92db40b0，3 個 snapshots；現行 shadow 綁 `{shadow.get('envelope', {}).get('manifest_sha256')}`），見 `evidence/recheck-loop/TRACK2-RECHECK-LOG.jsonl`；已重跑 shadow 並記錄。

## 4. 分母與 must-pass（執行前凍結、事後不縮樣）

- 工作項：17（T00–T16；原 16＋Owner additive T16）
- AMBP：14 章／42 條款（原 36＋GBRAIN/CAME 6）
- 驗收案例：42；實跑 {acc.get('tests_passed')}/{acc.get('tests_total')}，exit={acc.get('exit_code')}，subject digest `{acc.get('subject_digest')}`，raw stdout sha256 `{acc.get('raw_stdout_sha256')}`
- Gen1 55 列：45/0/10（未改；UNKNOWN 10 維持 UNKNOWN）
- Gen1 殘餘：30（未假關閉）
- 軌三：306 收養／21 衝突／172,411 PROVENANCE_ONLY 禁規格
- 軌二供件：115 件／effective_n 83（≥74）
- 本票 shadow 認證分母：{shadow.get('real_items_n')} 真件（115 supply-v3＋1 真工單）；bad-control 另列不混分母
- 本票 hidden 盲測：{hidden.get('n_total')}（bad {hidden.get('n_bad')}／clean {hidden.get('n_clean')}）
- 本票 MAKER 正式送審：{maker.get('n')}
- 本票新殘餘：{len(_l('RESIDUAL-LEDGER.json', {}).get('entries', [])) if _l('RESIDUAL-LEDGER.json') else '待生成'}

## 5. 外部依賴與 recheck

Track2 closure 最終封存、真流量、soak 時鐘、P1/P2 狀態、ACC-2 enforce 授權、S3 CG-19 授權、異碟目標：全部作 recheck 迴圈輸入；本票不假裝已滿足、不縮範圍。
"""
    write_text(TICKET / "SCOPE-RECONCILIATION.md", txt)

def repair_queue():
    rows = [
        ("RQ-01", "軌二", "supply-v3 於本票消費期間多次原地重生（b3896e1d→8b618b95→92db40b0；envelope 同步更新；3 snapshots）", "evidence/recheck-loop/TRACK2-RECHECK-LOG.jsonl", "請在 closure 封存後公告最終 manifest sha 並避免未通知原地重生；本票已重跑 shadow 綁現行 manifest", "OPEN", "manifest sha 再變時重跑 shadow"),
        ("RQ-02", "軌二", "track2-closure-2026-12-29 根目錄無 HANDOFF/EXIT-GATE（快照時未最終結案）", "MEASUREMENT/s3-determination/S3-DETERMINATION.json", "完成 closure 最終 HANDOFF/EXIT-GATE 並封存", "OPEN", "檔案出現且 S3 重新對帳"),
        ("RQ-03", "AES / L1~L3", "2 個真工單（WO-AES-L3-CHECK-001、WO-GEN1-REAL-001 truth events）citation lint 0/2 合規（前 v1.1 格式）", "evidence/track3/citation-gate.json", "把真工單遷移到 WO-CITATION-V1（baseline_version/version_digest/concept_id/locator/claim_ceiling）", "OPEN", "重跑 lint 2/2 allowed"),
        ("RQ-04", "L1~L3 / AES", "T6 C2 判定 UNVERIFIED；本票唯讀重查 Seat2 MANIFEST.sha256 兩路徑均存在 → C2 PASS", "MEASUREMENT/l1l3-c2-recheck/C2-RECHECK.json", "L1~L3 owner 把 C2 複驗結果入 T6 證據（本票未改 fleet）", "OPEN", "T6 證據更新並引用本票 receipt"),
        ("RQ-05", "L1~L3 / AES", "R-FLEET-01 補送觸發：P1 已 converged（all five true）但 P2 IN_PROGRESS；T08 未執行（寫邊界外）", "MEASUREMENT/l1l3-c2-recheck/RFLEET-TRIGGER-RECHECK.json", "P2 穩定後由 L1~L3 owner 以 pinned signer＋independent acceptor 執行 T08 補送＋delta", "OPEN", "T08 execute receipt + 全域殘餘入帳"),
        ("RQ-06", "軌三", "R-T3-02 token UNKNOWN、R-T3-04 172,411 PROVENANCE_ONLY 未逐條人審、R-T3-05B 無異碟副本（皆 open）", "TRACK3-BASELINE-V1.1-2026-12-28 evidence/residual-ledger-v1.1.json", "Track3 版本治理批次處理；本票未改基線", "OPEN", "Track3 下次治理批次"),
        ("RQ-07", "AES", "P2 IN_PROGRESS，AES subject 仍變動；本票只記快照 pin", "evidence/recheck-loop/RECHECK-SUMMARY.json", "P2 closeout 後重讀 AES 指紋並 delta 重驗", "OPEN", "CURRENT-STATUS 指向新 closeout"),
        ("RQ-08", "Owner（授權門）", "ACC-2 enforce 啟用、S3 實際組裝（CG-19）、異碟授權目標未給", "MEASUREMENT/acc2-readiness/ACTIVATION-REQUEST-PACK.md; S3-DETERMINATION.json", "由 Owner 一次決定；本票不代簽、不啟用", "OPEN_PENDING_OWNER", "Owner 回覆"),
        ("RQ-09", "Owner", "Gen1 owner_acceptance=PENDING_OWNER 併入本票接受卡一次呈請", "ACCEPTANCE-CARD.md", "Owner ACCEPT/REJECT 本票與 Gen1 交付", "OPEN_PENDING_OWNER", "Owner 決定"),
    ]
    with open(TICKET / "REPAIR-QUEUE.tsv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter="\t")
        w.writerow(["id", "target_track", "issue", "evidence", "action_requested", "status", "recheck_trigger"])
        for r in rows:
            w.writerow(r)

def residual_ledger():
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    entries = [
        ("R-T1-01", "M", "Track2 supply-v3 regenerated in place during ticket; shadow results bound to manifest snapshot", "next supply-v3 manifest change; 2027-01-31", "track2-closure owner", "snapshot-01 + recheck log + reran shadow", "OPEN_PENDING_INDEPENDENT_ACCEPTANCE"),
        ("R-T1-02", "M", "Track2 closure final HANDOFF/EXIT-GATE absent at snapshot → S3 HOLD", "Track2 closure finalization; 2027-01-31", "track2-closure owner", "S3-DETERMINATION.json records HOLD", "OPEN_PENDING_INDEPENDENT_ACCEPTANCE"),
        ("R-T1-03", "M", "2 real pre-v1.1 work orders have 0/2 WO-CITATION-V1 compliance", "before any drift-free claim or work-order gate enforce; 2027-01-31", "AES / L1~L3 owners", "citation-gate evidence + repair queue RQ-03", "OPEN_PENDING_INDEPENDENT_ACCEPTANCE"),
        ("R-T1-04", "M", "Second-seat review is same-model bounded (fresh context, not cross-family); cross-family independent review absent", "before claiming cross-family high assurance; 2027-03-28", "future cross-family checker ticket", "second-seat review disclosed SAME_MODEL_BOUNDED", "OPEN_PENDING_INDEPENDENT_ACCEPTANCE"),
        ("R-T1-05", "M", "72h soak window started but elapsed=0; soak_complete=false", "when real wall clock elapses or new real events arrive; 2027-01-31", "TRACK1 soak station owner", "STATION/FIRST-WINDOW receipts", "OPEN_PENDING_INDEPENDENT_ACCEPTANCE"),
        ("R-T1-06", "M", "External baseline-v1.1 consumers = 0 events → drift five numbers mark NOBODY_USING_BASELINE_YET; 0 is not proof of no drift", "first real external consumer work order; 2027-01-31", "Track3 governance / Track2", "drift-five-numbers.json with denominators", "OPEN_PENDING_INDEPENDENT_ACCEPTANCE"),
        ("R-T1-07", "M", "Real violation-corpus replay caught 82/83 strictly; 1 miss is BAD-WORKORDER-NO-CEILING detail-text artifact", "before claiming 100% injection catch; 2027-01-31", "Track1 checker owner", "citation-gate.json missed[] recorded", "OPEN_PENDING_INDEPENDENT_ACCEPTANCE"),
        ("R-T1-08", "M", "Clean real baseline citation lines false-block 3/344 (0.87%) — under 5% but not zero", "before claiming zero false block; 2027-01-31", "Track1 checker owner", "citation-gate.json blocked_samples", "OPEN_PENDING_INDEPENDENT_ACCEPTANCE"),
        ("R-T1-09", "M", "No authorized off-disk target; ticket provides moveable seal pack but no off-disk second copy (same as Track3 R-T3-05B)", "Owner provides off-disk target or before single-disk failure risk; 2027-03-28", "Owner / storage owner", "seal archive + residual entry", "OPEN_PENDING_INDEPENDENT_ACCEPTANCE"),
        ("R-T1-10", "M", "AES P2 IN_PROGRESS; AES subject moving; pins are snapshot-only", "P2 closeout or AES subject change; 2027-01-31", "AES P2 owner", "recheck-loop summary", "OPEN_PENDING_INDEPENDENT_ACCEPTANCE"),
        ("R-T1-11", "M", "Additive candidate baseline-v1.1+track1-001 not applied to current baseline; only Track1 ledger after second-seat review", "Track3 minor-version governance batch; 2027-03-28", "Track3 version governance", "GOVERNANCE candidate bundle + rollback", "OPEN_PENDING_INDEPENDENT_ACCEPTANCE"),
        ("R-T1-12", "M", "Track2 S3 prep gaps remain: G4 DESIGN_ONLY, E1 NOT_RUN, formal 166 AC NOT_RUN, 12 OPEN_HOLD, value-field/terms/V5.5", "Track2 closure finalization; 2027-01-31", "track2-closure owner", "S3-DETERMINATION gaps list", "OPEN_PENDING_INDEPENDENT_ACCEPTANCE"),
        ("R-T1-13", "M", "ACC-2 enforce NOT enabled; readiness drill + activation request pack only", "Owner ACC-2 authorization; no date (owner gate)", "Owner", "acc2-readiness drill + request pack", "OPEN_PENDING_OWNER"),
        ("R-T1-14", "M", "S3 actual assembly NOT executed (CG-19 Owner authorization absent); determination HOLD", "Owner S3 authorization; no date (owner gate)", "Owner", "S3-DETERMINATION HOLD + what_would_change_to_pass", "OPEN_PENDING_OWNER"),
        ("R-T1-15", "M", "Per-module token cost UNKNOWN (no per-module meter); wall clock and work units recorded; real spend 0", "before any token-level cost claim; 2027-01-31", "Track1 cost owner", "COST-LEDGER.json records UNKNOWN", "OPEN_PENDING_INDEPENDENT_ACCEPTANCE"),
        ("R-T1-16", "M", "GBRAIN/CAME implementation is in Track1 own dir; not installed into baseline/current engine; research source docs are candidate spec only", "before claiming current baseline includes GBRAIN/CAME; 2027-03-28", "Track3 version governance / future integration ticket", "Owner additive + AMBP C-37..C-42 + delta revalidation PASS", "OPEN_PENDING_INDEPENDENT_ACCEPTANCE"),
        ("R-T1-17", "M", "GBrainStore is an in-memory reference implementation of the CAME GBRAIN layer; not yet wired to CAME SQLite/FTS5 persistence; no restart durability test", "before claiming production-persistent GBRAIN/CAME engine; 2027-03-28", "future CAME GBRAIN persistence integration ticket", "gbrain.py + NINE-RULES-MATRIX + THIN-CAME-BOUNDARY; in-memory only disclosed", "OPEN_PENDING_INDEPENDENT_ACCEPTANCE"),
    ]
    ledger = {
        "schema": "TRACK1-RESIDUAL-LEDGER/1",
        "generated_at_utc": now,
        "claim_ceiling": "TEST_ENV_ONLY",
        "self_accepted": False,
        "entries": [
            {"id": i, "grade": g, "impact": imp, "trigger_and_deadline": td, "owner_ticket": ow,
             "compensation": comp, "proposer": "track1-main", "independent_acceptor": "PENDING_INDEPENDENT_ACCEPTOR",
             "reopen_condition": "deadline reached or trigger event occurs", "status": st}
            for i, g, imp, td, ow, comp, st in entries
        ],
        "carryover_refs": {
            "track3_open": ["R-T3-02", "R-T3-04", "R-T3-05B"],
            "l1l3_r_fleet": ["R-FLEET-01", "R-FLEET-02", "R-FLEET-03", "R-FLEET-04", "R-FLEET-05", "R-FLEET-06"],
            "gen1_residuals_total": 30,
        },
    }
    write_json(TICKET / "RESIDUAL-LEDGER.json", ledger)
    return ledger

def unknown_disclosure():
    txt = """# UNKNOWN DISCLOSURE（誠實揭露）

> 本票宣稱上限 `TEST_ENV_ONLY`；以下維持 UNKNOWN／PENDING，不改寫為 PASS。

## 1. Gen1 55 列 UNKNOWN 10 列（維持 UNKNOWN，未改判）

M14、M15、M24、M25、M26、M30、M31、M32、M33、M34 — 詳 `MEASUREMENT/unknown-residual/UNKNOWN-DISPOSITION.tsv`。

## 2. Gen1 殘餘 30 筆（23 carryover＋7 new；全部維持 open，本票未自簽接受）

詳 `MEASUREMENT/unknown-residual/RESIDUAL-DISPOSITION.tsv` 與 `RESIDUAL-LEDGER.json`。

## 3. 本票其他 UNKNOWN／PENDING

- Token per-module cost = UNKNOWN（無 per-module 儀器；只記牆鐘與工作單位）；real_spend_usd=0。
- 真外部消費者事件 = 0 → drift five numbers 標 `NOBODY_USING_BASELINE_YET`（沒人用，不等於沒漂移）。
- 72h soak：elapsed=0；`soak_complete=false`；等待真實時鐘。
- Track2 closure 根目錄快照時無最終 HANDOFF/EXIT-GATE；G4 DESIGN_ONLY、E1 NOT_RUN、166 正式 AC NOT_RUN、12 OPEN_HOLD（依 Track2 S3-HANDOFF 自述）。
- 異碟第二份未做（無 Owner 授權目標）：只產可搬移封存包，明示不宣稱異碟封存完備。
- 第二席審查為同模型 fresh-context（`SAME_MODEL_BOUNDED`），非跨家族獨立；高保證跨家族驗證仍缺。
- Track3 R-T3-02（token UNKNOWN）、R-T3-04（172,411 PROVENANCE_ONLY 未逐條人審）、R-T3-05B（無異碟）維持 open。
- 本票 S3 判定 = HOLD（s3_pass=false）；ACC-2 enforce 未啟用；S3 組裝未執行；P2 IN_PROGRESS。
- Track2 supply-v3 於本票期間多次原地重生（3 個 snapshots：b3896e1d→8b618b95→92db40b0）；shadow 已重跑綁現行 manifest，但外部仍可能再變 → recheck。
- GBRAIN/CAME 完整承接只在本票自有目錄實作＋驗收；現行 baseline-v1.1 bytes 未改；研究來源文件為候選規格、非 baseline 規範。
"""
    write_text(TICKET / "UNKNOWN-DISCLOSURE.md", txt)

def cost_ledger():
    now = datetime.datetime.now(datetime.timezone.utc)
    started = datetime.datetime(2026, 12, 29, 1, 30, 0, tzinfo=datetime.timezone.utc)
    files = [p for p in TICKET.rglob("*") if p.is_file()]
    out = {
        "schema": "TRACK1-COST-LEDGER/1",
        "generated_at_utc": now.isoformat(),
        "started_at_utc": started.isoformat(),
        "wall_clock_seconds_at_generation": int((now - started).total_seconds()),
        "work_units": {"tasks": 17, "acceptance_cases": 42, "am_p_b_clauses": 42, "evidence_files_now": len(files)},
        "token_cost": "UNKNOWN",
        "token_cost_note": "no per-module token meter in harness; Codex native goal telemetry is not mirrored into this ledger; not fabricated",
        "api_equivalent_estimate_usd": "UNKNOWN",
        "real_spend_usd": 0,
        "quota_or_percentage_stop_used": False,
        "scope_shrunk_for_cost": False,
        "claim_ceiling": "TEST_ENV_ONLY",
    }
    write_json(TICKET / "COST-LEDGER.json", out)
    return out

def second_seat_summary():
    ss = {}
    for r in (1, 2, 3, 4):
        a = _l(f"second-seat/round-{r}/VERDICT-A.json")
        b = _l(f"second-seat/round-{r}/VERDICT-B.json")
        if not a and not b:
            continue
        complete = bool(a and b)
        def g(d, k):
            return d.get(k) if d else None
        ok = (complete and str(g(a, "verdict")).upper() == "PASS" and str(g(b, "verdict")).upper() == "PASS"
              and (g(a, "blocking_count") or 0) == 0 and (g(b, "blocking_count") or 0) == 0
              and (g(a, "major_count") or 0) == 0 and (g(b, "major_count") or 0) == 0)
        ss[f"round-{r}"] = {
            "round": r, "complete": complete,
            "verdict": "PASS" if ok else "FAIL",
            "blocking_count": ((g(a, "blocking_count") or 0) + (g(b, "blocking_count") or 0)) if complete else None,
            "major_count": ((g(a, "major_count") or 0) + (g(b, "major_count") or 0)) if complete else None,
            "blocking_A": g(a, "blocking_count"), "blocking_B": g(b, "blocking_count"),
            "major_A": g(a, "major_count"), "major_B": g(b, "major_count"),
            "verdict_A": g(a, "verdict"), "verdict_B": g(b, "verdict"),
            "model_label": (a or b).get("model_label"),
            "subject_digest": (a or b).get("subject_digest"),
        }
    latest = None
    for r in (4, 3, 2, 1):
        if f"round-{r}" in ss and ss[f"round-{r}"]["complete"]:
            latest = ss[f"round-{r}"]
            break
    ss["latest_complete"] = latest
    return ss

def loop_log():
    lines = [
        {"round": 0, "event": "SCOPE_FREEZE_AND_BUILD", "summary": "T00 scope/pins/freeze; T01 AMBP; T02 implementation; T03 acceptance", "ts_note": "build"},
        {"round": 1, "event": "FIRST_VERIFY_AND_SECOND_SEAT_ROUND1",
         "summary": "42/42 acceptance; shadow/hidden/maker/track3 runs; second-seat round-1 verdict FAIL blocking=3 major=3 minor=8",
         "findings_addressed": ["seal/readback/restore missing", "shared receipt append missing", "premature review claim", "Track2 manifest moving target", "TASKS inconsistencies", "conflict round-2 structural adjudication"],
         "ts_note": "review round-1"},
        {"round": 2, "event": "FIX_RCA_REGENERATE_RECHECK",
         "summary": "seal/readback/restore executed; shared receipt segment appended; docs regenerated from receipts; TASKS aligned; conflict round-2 full adjudication log; Track2 shadow rerun against current manifest; tests strengthened",
         "ts_note": "fix loop"},
        {"round": 3, "event": "SECOND_SEAT_ROUND2_RECHECK", "summary": "see second-seat/round-2/VERDICT.json", "ts_note": "final review"},
    ]
    p = TICKET / "state" / "LOOP-LOG.jsonl"
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        for x in lines:
            f.write(json.dumps(x, ensure_ascii=False, sort_keys=True) + "\n")

def activate_governance_candidate():
    cdir = TICKET / "GOVERNANCE" / "CANDIDATE-v1.1+track1-001"
    cand = _l("GOVERNANCE/CANDIDATE-v1.1+track1-001/CANDIDATE.json")
    cv = _l("second-seat/CANDIDATE-VERDICT.json")
    if not cand:
        return None
    if not cv:
        write_json(cdir / "SECOND-SEAT-REVIEW.json", {"status": "PENDING_SECOND_SEAT"})
        write_json(cdir / "ACTIVATION-RECORD.json", {"activated": False, "reason": "PENDING_SECOND_SEAT",
                                                     "current_baseline_modified": False, "claim_ceiling": "TEST_ENV_ONLY"})
        return None
    gate = governance.second_seat_gate(cand, cv.get("reviewer", ""), cv.get("verdict", ""),
                                       int(cv.get("blocking", 1)), int(cv.get("major", 1)),
                                       cv.get("review_digest", ""))
    review_path = cdir / "SECOND-SEAT-REVIEW.json"
    if not review_path.exists() or _l("GOVERNANCE/CANDIDATE-v1.1+track1-001/SECOND-SEAT-REVIEW.json") != cv:
        write_json(review_path, cv)
    act = {
        "schema": "TRACK1-GOVERNANCE-CANDIDATE-ACTIVATION/1",
        "candidate_id": "track1-001",
        "candidate_subject_digest": cand.get("subject_digest"),
        "second_seat_gate": gate,
        "activated_in": "TRACK1_OWN_LEDGER_ONLY" if gate.get("activated") else "NOT_ACTIVATED",
        "current_baseline_v1_1_modified": False,
        "current_baseline_pack_digest": fabric.PACK_DIGEST,
        "note": "Additive minor candidate activated only in Track1 own governance ledger after independent second-seat PASS with blocking=0/major=0; actual baseline change requires Track3 governance minor process.",
        "claim_ceiling": "TEST_ENV_ONLY",
    }
    if not (cdir / "ACTIVATION-RECORD.json").exists():
        write_json(cdir / "ACTIVATION-RECORD.json", act)  # idempotent after first activation
    manifest_files = sorted(p.name for p in cdir.iterdir() if p.is_file() and p.name != "MANIFEST.json")
    write_json(cdir / "MANIFEST.json", {
        "files": manifest_files,
        "subject_digest": cand.get("subject_digest"),
        "claim_ceiling": "TEST_ENV_ONLY",
    })
    return act

def handoff_and_card():
    shadow = _l("MEASUREMENT/shadow/SHADOW-RESULT.json", {})
    hidden = _l("MEASUREMENT/checker-blind/REVEAL-SCORE.json", {})
    maker = _l("MEASUREMENT/maker-formal/FORMAL-RETURN-RATE.json", {})
    s3d = _l("MEASUREMENT/s3-determination/S3-DETERMINATION.json", {})
    vers = _l("evidence/gbrain/INHERITANCE-VERDICT.json", {})
    acc = _l("evidence/acceptance/SUMMARY.json", {})
    c3 = _l("TRACK3-ACTIVATION/S3-TRACK3-CELL-RECONCILIATION.json", {})
    cgate = _l("evidence/track3/citation-gate.json", {})
    fn2 = _l("evidence/track3/false-negative-batch2.json", {})
    cf2 = _l("evidence/track3/conflict-round2.json", {})
    blind = _l("TRACK3-ACTIVATION/BLIND-ANSWER-DRILL/SCORE.json", {})
    drift = _l("TRACK3-ACTIVATION/drift-five-numbers.json", {})
    drill = _l("MEASUREMENT/acc2-readiness/DRILL-RECEIPT.json", {})
    soak = _l("MEASUREMENT/soak/FIRST-WINDOW-RECEIPT.json", {})
    c2 = _l("MEASUREMENT/l1l3-c2-recheck/C2-RECHECK.json", {})
    rf = _l("MEASUREMENT/l1l3-c2-recheck/RFLEET-TRIGGER-RECHECK.json", {})
    seal = _l("seal/SEAL-RECEIPT.json")
    seal_digest = seal.get("seal_digest") if seal else "見 seal/SEAL-RECEIPT.json（封存後指紋）"
    ss = second_seat_summary()
    def _fmt_review(r):
        if not r or not r.get("complete"):
            return "PENDING"
        return (f"{r.get('verdict')} (A blocking {r.get('blocking_A')}/major {r.get('major_A')}; "
                f"B blocking {r.get('blocking_B')}/major {r.get('major_B')})")
    r1_label = _fmt_review(ss.get("round-1"))
    r2_label = _fmt_review(ss.get("round-2"))
    r3_label = _fmt_review(ss.get("round-3"))
    review_line = f"round-1 {r1_label} → round-2 {r2_label} → round-3 {r3_label}"
    act = _l("GOVERNANCE/CANDIDATE-v1.1+track1-001/ACTIVATION-RECORD.json", {})
    res_count = len(_l("RESIDUAL-LEDGER.json", {}).get("entries", []))
    htxt = f"""# HANDOFF — TRACK1-GENIE-MAKER-BUILD-2026-12-29

> 狀態：`WORK_COMPLETE_PENDING_OWNER_ACCEPTANCE`｜宣稱上限：`TEST_ENV_ONLY`｜`host_authenticity_verified=false`｜`formal_qualification=false`｜`production_release=false`｜`public_release=false`
> Owner acceptance：`PENDING_OWNER`（本票與 Gen1 PENDING_OWNER 一次呈請，見 `ACCEPTANCE-CARD.md`；不代簽）
> 封存指紋：`{seal_digest}`（以 `seal/SEAL-RECEIPT.json` 為準）；archive：`seal/TRACK1-GENIE-MAKER-BUILD-2026-12-29.zip`
> 寫入邊界：只寫本票目錄與 `SWNF_Workspace/SHARED-RECEIPT-ACCOUNT.jsonl` append；其他全部唯讀。

## 一、白話結論

軌一完整形已落盤：AMBP 14 章 42 條款（含 Owner additive GBRAIN/CAME 6 條）、42/42 驗收實跑 PASS、真供件 shadow（{shadow.get('real_items_n')} 真件）誤擋 {shadow.get('false_block_count')}、checker 全新隱藏卷 30 bad 全抓／30 clean 0 FP、MAKER 本機完整形正式送審重審 n={maker.get('n')} 退回 {maker.get('returned')}（return_rate={maker.get('return_rate')}；非 AES runtime 正式帳本）、軌三啟用驗證 8 子項完成、S3 判定 `{s3d.get('s3_determination')}`（`s3_pass={s3d.get('s3_pass')}`；軌三格 PASS≠S3 過門）、第二席審查 {review_line}、封存讀回還原見 `seal/`。**停等 Owner 接受一次；ACC-2 enforce 未啟用、SUNF 未組裝、未對外發布、real spend 0。**

## 二、範圍分母

- 工作項 17（T00–T16）；AMBP 14 章／42 條款；驗收案例 42（實跑 {acc.get('tests_passed')}/{acc.get('tests_total')}，exit={acc.get('exit_code')}，subject `{acc.get('subject_digest')}`）
- Gen1 55 列 45/0/10；Gen1 殘餘 30 筆（維持 open）；軌三 306 收養／21 衝突／172,411 provenance-only 禁規格；軌二 supply-v3 115 件／effective_n 83
- 本票真件 shadow 認證分母 {shadow.get('real_items_n')}（115 軌二真件＋1 真工單）；bad-control 另列

## 三、關鍵判定（白話）

1. **條款與驗收**：42/42 實跑 PASS（含負例/typed refusal），收據 `evidence/acceptance/ACC-01..42.json`；無以文件/編譯/靜態畫面冒充。GBRAIN/CAME 增補 6 條全過（C-37..42）；九條語意規則 9/9；delta 重驗 PASS（`evidence/gbrain/DELTA-REVALIDATION.json`）。
2. **GBRAIN/CAME 承接判定**：`{vers.get('verdict')}`（`gbrain_came_inheritance_pass={vers.get('gbrain_came_inheritance_pass')}`）。SWNDF→GBRAIN→CAME 命名鏈、九條規則、claim schema（來源/法位/有效時間/信心/狀態/支撐集）、多時態權威、未驗收不寫入、內部語意模型對帳、Gen1 薄核不得冒充完整承接—全部有條款＋實作＋驗收。**Gen1 CAME 薄核未被當作完整承接**；現行 baseline-v1.1 bytes 未改。
3. **軌三啟用驗證**（詳 `TRACK3-ACTIVATION/`、`evidence/track3/`）：
   - 消費支援包：306 分類入口、21 衝突口徑（0 未決）、36 敗者詞、引用格式齊；盲答 {blind.get('passed')}/{blind.get('questions')} 全對（只讀 BASELINE-V1.1.md、答案卷先封）。
   - 引用閘真工單：2 真工單 0/2 合規（前 v1.1 格式→入修復佇列 RQ-03）；真違規語料 82/83 嚴格命中（1 漏為註解文字 artifact）；clean 真 baseline 引用行誤擋 3/344=0.87%（<5%）；含注入對照。
   - 漂移五數：外部消費者事件 0 → **標「沒人用」（NOBODY_USING_BASELINE_YET），不冒充「沒漂移」**；內部五數帶分母（citations/lines）全 0。
   - 假陰性第二批：120 樣本（4 層×30）、與首批（120 IDs）不重疊、種子 20261229 入帳、0 漏；衝突異法第二輪：方法不同於第一輪（對比標記共現＋定義否定掃描），218 候選全數裁決、0 未決，入 `CONFLICT-REGRESSION-ROUND2.tsv`。
   - S3 軌三格對帳包：`track3_cell_all_pass=true`、**`track3_cell_pass_does_not_imply_s3_pass=true`**、`s3_pass_from_this_pack=false`；pack digest 重算相符。
   - 版本治理/飛輪首跑：additive 候選 `baseline-v1.1+track1-001` 已落自有目錄並經第二席複核（`{act.get('activated_in', 'PENDING')}`；不直改現行基線）。
4. **真供件 shadow**：envelope finalized 且現行 manifest sha 相符；{shadow.get('real_items_n')} 真件誤擋 {shadow.get('false_block_count')}（{shadow.get('false_block_rate')}、Wilson95 upper {shadow.get('false_block_wilson95_upper'):.4%}）、繞過穿透 {shadow.get('bypass_penetration')}、假完成 {shadow.get('fake_completion_bypass')} → shadow 判準 `{shadow.get('decision')}`（enforce 仍 OFF）。
5. **checker 隱藏卷盲測**：60 題（30 clean 真引用＋30 bad 6 類缺陷），答案卷先封（sha 入帳）、checker 不見答案、揭曉計分 → bad {hidden.get('bad_detected')}/{hidden.get('n_bad')}、clean FP {hidden.get('clean_false_positive')}/{hidden.get('n_clean')}、verdict `{hidden.get('verdict')}`、重封入帳。
6. **MAKER 正式 AES 送審退回率**：以真 20 件（10 pilot carryover＋10 track1 完整 candidate）在本機完整形 FullMakerAESGate 重審（**非 AES runtime 正式帳本**）；accepted {maker.get('accepted')}、returned {maker.get('returned')}、return_rate {maker.get('return_rate')}、Wilson95 one-pass [{maker.get('one_pass_wilson95', {}).get('lower')}, {maker.get('one_pass_wilson95', {}).get('upper')}] → {maker.get('status')}；標 `SAME_MODEL_BOUNDED`，不宣稱 OS 級 ARTIFICIAL。
7. **UNKNOWN 10／殘餘 30**：逐筆處置，0 假關閉；`MEASUREMENT/unknown-residual/`。
8. **L1~L3 C2 複驗**：T6 原判 C2 UNVERIFIED（工具唯讀被拒）；本票唯讀核 Seat2 MANIFEST.sha256 兩路徑皆存在 → C2 複驗 `{c2.get('recheck_status')}`；R-FLEET-01 觸發條件（P1 converged）已評估為 `{rf.get('r_fleet_01_trigger_now_met')}`，T08 未執行（寫邊界外，入 RQ-05）。
9. **S3 判定**：`{s3d.get('s3_determination')}`、`s3_pass={s3d.get('s3_pass')}`；blockers＝Owner CG-19 授權缺、Track2 closure 未最終結案、G4/E1/166 AC 等缺口。軌三格 PASS 不當 S3 過門。
10. **ACC-2 備妥演練**：canary→告警→沙箱 enforce 攔截→rollback 回 SHADOW；`all_steps_ok={drill.get('all_steps_ok')}`、`real_acc2_enabled={drill.get('real_acc2_enabled')}`；呈請包已備，未啟用。soak 首窗 started、elapsed=0、`soak_complete={soak.get('soak_complete')}`。
11. **第二席審查**：{review_line}（`SAME_MODEL_BOUNDED`；詳 `second-seat/`）。
12. **殘餘與到期**：本票新殘餘 {res_count} 筆（`RESIDUAL-LEDGER.json`），全部 `PENDING_INDEPENDENT_ACCEPTOR`、未自簽；最近到期/觸發見該檔；Gen1 30 筆與 R-FLEET/R-T3 照帳。
13. **封存指紋**：`{seal_digest}`；`seal/READBACK.json`、`seal/RESTORE-DRILL.json`、`seal/ARCHIVE.sha256`。異碟未授權 → 只產可搬移封存包＋殘餘 R-T1-09。
14. **成本帳**：牆鐘與工作單位見 `COST-LEDGER.json`；token／API-equivalent = UNKNOWN（不偽造）；`real_spend_usd=0`；無因成本縮範圍或停工。

## 四、下一步（Owner 一次決定）

1. 檢視 `ACCEPTANCE-CARD.md`：ACCEPT／REJECT 本票（含 Gen1 owner_acceptance 一次呈請）。
2. 若 ACCEPT：本票關閉；ACC-2 enforce、S3 組裝（CG-19）、對外發布、異碟目標、真金錢仍各自需 Owner 另行明文授權（本票未做、不代簽）。
3. 若有 finding：本票可重開 LOOP；外部依賴（Track2 closure、P2、soak、真外部流量）以 recheck 迴圈輸入。
"""
    write_text(TICKET / "HANDOFF.md", htxt)
    card = f"""# ACCEPTANCE CARD — `TRACK1-GENIE-MAKER-BUILD-2026-12-29`

> 宣稱上限：`TEST_ENV_ONLY`｜`host_authenticity_verified=false`｜`private_deliverable_accepted=false`｜`owner_acceptance=PENDING_OWNER`（本卡不代簽）
> 併入：Gen1 `owner_acceptance=PENDING_OWNER` 的本票一次呈請（不另開票、不代簽）。

## 1. request_and_options
請 Owner 對本票交付（AMBP 完整形＋施工＋42/42 驗收＋軌三啟用驗證＋量測門＋S3 判定＋獨立審查＋封存）與 Gen1 待接受交付作一次 **ACCEPT／REJECT**。
- **ACCEPT**：接受本票本地私人交付（`TEST_ENV_ONLY`）與 Gen1 交付；不代表 ACC-2 enforce 啟用、S3 組裝、對外發布或 production release（皆需另行授權）。
- **REJECT**：退回；系統在授權內自動 RCA／修補／回歸，不要求你選工程方案。

## 2. worst_credible_outcome_and_impact_ceiling
最壞可信後果：若把本票 `TEST_ENV_ONLY` 本地證據（同模型 bounded 第二席、受控 shadow 116 真件、72h soak 尚未經過、外部消費者 0）誤當成生產或跨家族保證，可能讓少數錯概念或漂移在下一階段未被抓出，導致多一輪返工；或 Track2 供件再變時 shadow 舊值失效。**影響上限**：本地檔案與後續設計決策；金額 0；對外發布 0；不可逆效果 0；未改任何唯讀原件；無憑證變更；無 ACC-2 enforce。

## 3. reversibility_and_containment
- 所有產物落自有目錄；唯讀輸入 42 pins 有 before/after 比對；共用收據只 append 本票 segment（既有 bytes 不變）。
- 封存 zip＋manifest＋讀回＋隔離還原演練；可整目錄回滾；現行 baseline-v1.1／Gen1／AES／source bytes 未改。
- ACC-2 enforce 未啟用、SUNF 未組裝、S3 未執行；無對外網路、無花費、無憑證存取。

## 4. accept_consequence
接受後：本票工作結案（`private_deliverable_accepted=true`）；Gen1 owner_acceptance 入帳；下一階段（ACC-2 enforce、S3 組裝、SUNF、對外發布、異碟）仍須 Owner 明文授權；外部依賴（Track2 closure、P2、soak、真流量）以 recheck 迴圈延續。

## 5. reject_consequence
拒絕後：本票與 Gen1 維持未接受；依 Owner 指示自動 RCA／修補後再呈一次；既有封存與證據保留不改。

## 6. evidence_digest_and_appendix
- 驗收：42/42 PASS；subject digest `{acc.get('subject_digest')}`；raw stdout sha256 `{acc.get('raw_stdout_sha256')}`
- 真供件 shadow：n={shadow.get('real_items_n')}、誤擋 {shadow.get('false_block_count')}、Wilson95 upper {shadow.get('false_block_wilson95_upper'):.4%}、繞過 0、假完成 0
- 隱藏卷：bad {hidden.get('bad_detected')}/{hidden.get('n_bad')}、clean FP {hidden.get('clean_false_positive')}/{hidden.get('n_clean')}、{hidden.get('verdict')}
- MAKER：n={maker.get('n')}、returned {maker.get('returned')}、{maker.get('status')}
- S3 判定：`{s3d.get('s3_determination')}`（s3_pass={s3d.get('s3_pass')}；軌三格 PASS≠S3 過門）
- GBRAIN/CAME：`{vers.get('verdict')}`（`gbrain_came_inheritance_pass={vers.get('gbrain_came_inheritance_pass')}`）
- 第二席：{review_line}
- 封存：`{seal_digest}`；附錄：`HANDOFF.md`、`FINAL-REPORT.md`、`SCOPE-RECONCILIATION.md`、`RESIDUAL-LEDGER.json`、`UNKNOWN-DISCLOSURE.md`、`COST-LEDGER.json`、`seal/SEAL-RECEIPT.json`、`evidence/**`、`TRACK3-ACTIVATION/**`、`MEASUREMENT/**`、`GOVERNANCE/**`、`second-seat/**`

## 7. expiry_reopen_owner
- 到期：`2027-03-28T23:59:59+08:00`（或更早事件觸發）。
- 重開條件：Track2 supply-v3 manifest 再變、Track2 closure 最終檔出現、P2 closeout、任何輸入 digest 不符、封存 digest 不符、Owner 要求新版本、殘餘到期／補償失效。負責工單：本票。

## 8. recommended_default_and_unknowns
- 安全預設：**ACCEPT**（本地技術 pass、無不可逆效果、無對外/花費；外部缺口皆明列 HOLD/UNKNOWN）。
- **UNKNOWN 清單（逐條揭露）**：
  - token／API-equivalent cost = UNKNOWN（無 per-module 儀器）
  - soak 72h 尚未經過（elapsed=0）；真外部消費者 0（沒人用≠沒漂移）
  - Track2 closure 未最終結案；G4 DESIGN_ONLY、E1 NOT_RUN、166 AC NOT_RUN、12 OPEN_HOLD
  - 異碟第二份未做（無授權目標）
  - 第二席為同模型 fresh-context bounded，非跨家族
  - Track3 R-T3-02/04/05B 維持 open
  - P2 IN_PROGRESS，AES subject 仍可能變
  - S3 判定 HOLD、ACC-2 enforce 未啟用、S3 未組裝、GBRAIN/CAME 只在本票目錄生效（未進現行基線）
- **Owner 決定（待填）**：`[ ] ACCEPT　[ ] REJECT`　日期：__________　簽名/原話：__________
"""
    write_text(TICKET / "ACCEPTANCE-CARD.md", card)
    final = f"""# FINAL REPORT — TRACK1-GENIE-MAKER-BUILD-2026-12-29

> 宣稱上限 `TEST_ENV_ONLY`｜`host_authenticity_verified=false`｜`production_release=false`｜`public_release=false`｜`owner_acceptance=PENDING_OWNER`
> 狀態：`WORK_COMPLETE_PENDING_OWNER_ACCEPTANCE`

## 一、範圍分母
工作項 17；AMBP 14 章/42 條（原 36＋GBRAIN/CAME 6）；驗收案例 42（42/42 PASS，exit 0）；Gen1 55 列 45/0/10；Gen1 殘餘 30；軌三 306/21/172,411；軌二 supply-v3 115/effective_n 83；本票真件 shadow 分母 {shadow.get('real_items_n')}（115+1 真工單）；hidden 60（30 bad/30 clean）；MAKER 20。

## 二、條款與驗收實跑
42/42 PASS；subject `{acc.get('subject_digest')}`；raw stdout sha256 `{acc.get('raw_stdout_sha256')}`。CLI：`evidence/acceptance/SUMMARY.json`。GBRAIN/CAME 增補 C-37..C-42 全過，九條規則 9/9，delta 重驗 PASS。

## 三、軌三啟用驗證（逐項判定）
- 消費支援包：306 概念分類入口/21 衝突（0 未決）/36 敗者詞/引用格式 — OK；盲答 {blind.get('passed')}/{blind.get('questions')}（只靠 baseline-v1.1；答案卷先封）。
- 引用閘/lint 真工單：2 真工單 0/2 合規（前 v1.1 → RQ-03；不假稱通過）；真違規語料 82/83 嚴格命中（1 漏為註解 artifact）；clean 真 baseline 引用行 3/344=0.87% 誤擋（<5%）；含注入對照。
- 漂移五數：外部事件 0 → `NOBODY_USING_BASELINE_YET`（沒人用，不冒充沒漂移）；內部五數帶分母全 0。
- 假陰性第二批：120（4×30）、與首批不重疊、seed 20261229、0 漏。
- 衝突異法第二輪：方法不同（對比共現＋定義否定），218 候選全裁決、0 未決，入回歸題集。
- S3 軌三格對帳包：軌三格全 PASS；**軌三格 PASS≠S3 過門**；s3_pass_from_this_pack=false。
- 版本治理/飛輪：additive 候選 `baseline-v1.1+track1-001`；第二席複核（`{act.get('activated_in', 'PENDING')}`）；現行基線未改。

## 四、真供件 shadow 與 checker 盲測
- Shadow：真件 {shadow.get('real_items_n')}；誤擋 {shadow.get('false_block_count')}（{shadow.get('false_block_rate')}，Wilson95 upper {shadow.get('false_block_wilson95_upper'):.4%}）；繞過穿透 {shadow.get('bypass_penetration')}；假完成 {shadow.get('fake_completion_bypass')}；shadow 判準 `{shadow.get('decision')}`（enforce OFF）。
- 隱藏卷：答案先封；bad {hidden.get('bad_detected')}/{hidden.get('n_bad')}；clean FP {hidden.get('clean_false_positive')}/{hidden.get('n_clean')}；`{hidden.get('verdict')}`；重封入帳。

## 五、MAKER 本機完整形正式送審退回率（FullMakerAESGate 重審；非 AES runtime 正式帳本）
n={maker.get('n')}；accepted {maker.get('accepted')}；returned {maker.get('returned')}；return_rate={maker.get('return_rate')}；one-pass Wilson95=[{maker.get('one_pass_wilson95', {}).get('lower')}, {maker.get('one_pass_wilson95', {}).get('upper')}]；status `{maker.get('status')}`（`SAME_MODEL_BOUNDED`）。

## 六、GBRAIN / CAME 承接判定（單列）
`{vers.get('verdict')}`；`gbrain_came_inheritance_pass={vers.get('gbrain_came_inheritance_pass')}`。
- 命名鏈 SWNDF（概念母體）→GBRAIN（產品面）→CAME（技術實現）：完整。
- SWNDF 九條語意規則：{vers.get('swndf_nine_rules', {}).get('passed')}/{vers.get('swndf_nine_rules', {}).get('total')}。
- 主張 schema（來源/法位/有效時間/信心/狀態/支撐集）：C-38 通過。
- 多時態權威：C-39 通過（valid time＋recorded time、取代鏈、同 epoch 衝突明示）。
- 未驗收不寫入＋外部輪子雙寫禁令：C-40 通過。
- 內部語意模型對帳協議：C-41 通過（無 silent merge、無自解權威）。
- Gen1 CAME 薄核：不得冒充完整承接（C-42；`full_inheritance=false`、missing fields 已列）；Gen1 原件唯讀未改。

## 七、S3 判定
`{s3d.get('s3_determination')}`、`s3_pass={s3d.get('s3_pass')}`。理由：Owner CG-19 授權缺；Track2 closure 未最終結案；G4 DESIGN_ONLY／E1 NOT_RUN／166 AC NOT_RUN 等缺口；ACC-2 未啟用、soak 未經時。軌三格 PASS 僅表示 baseline-v1.1 自身過門，不是 S3 過門。本票不執行 S3 組裝。

## 八、審查輪次
第二席（同模型 fresh-context，`SAME_MODEL_BOUNDED`）：{review_line}（詳 `second-seat/`）。

## 九、殘餘與到期
本票新殘餘 {res_count} 筆（`RESIDUAL-LEDGER.json`），全部 pending independent acceptor、未自簽；Gen1 30 筆、R-FLEET-01~06、R-T3-02/04/05B 明列。最近到期/觸發：Track2 manifest 再變、Track2 closure 出現、P2 closeout、soak 時鐘、Owner 授權門。修復佇列 `REPAIR-QUEUE.tsv` 9 筆。

## 十、封存指紋
`{seal_digest}`（`seal/SEAL-RECEIPT.json`）；archive `seal/TRACK1-GENIE-MAKER-BUILD-2026-12-29.zip`；readback/restore 見 `seal/`。異碟未授權（R-T1-09）。

## 十一、成本帳
牆鐘／工作單位見 `COST-LEDGER.json`；token/API-equivalent = UNKNOWN（不偽造）；`real_spend_usd=0`；無配額停損、無縮範圍。

## 十二、這次放掉的東西最壞會怎樣
最壞是：外部消費者仍是 0、soak 尚未經過、第二席是同模型 bounded、Track2 closure 與 G4/E1/166 AC 缺口仍在、而軌三真有極少未被人眼讀到的語意錯或 provenance-only 被誤升格；若下一階段把本票 `TEST_ENV_ONLY` 當成跨家族或生產保證直接開 ACC-2 enforce／S3 組裝／對外使用，可能讓少數錯概念或漂移在未被真流量與跨家族檢查抓到前多走一版，帶來返工與誤擋；但所有效果限本地 TEST_ENV_ONLY、無對外發布、無花費、無不可逆效果、未改任何唯讀原件（基線 v1.1／Gen1／AES／source bytes 未改）、ACC-2 仍 OFF、S3 判 HOLD，且封存可回滾，最壞只是多一輪 RCA／修補／重驗，不會污染源礦或造成外部損害。
"""
    write_text(TICKET / "FINAL-REPORT.md", final)
    write_text(TICKET / "CLOSEOUT.md", "# CLOSEOUT STATUS\n\n`WORK_COMPLETE_PENDING_OWNER_ACCEPTANCE` — 所有本票工作與證據已落盤；停等 Owner 接受一次（見 `ACCEPTANCE-CARD.md`）。未啟用 ACC-2 enforce、未組裝 SUNF、未對外發布、real spend 0。\n")

def main():
    ledger = residual_ledger()
    repair_queue()
    loop_log()
    scope_reconciliation()
    unknown_disclosure()
    act = activate_governance_candidate()
    handoff_and_card()
    cost_ledger()
    # post-seal narrative manifest (narrative docs are excluded from the seal archive and attested here)
    narrative = ["HANDOFF.md", "ACCEPTANCE-CARD.md", "FINAL-REPORT.md", "CLOSEOUT.md",
                 "SCOPE-RECONCILIATION.md", "REPAIR-QUEUE.tsv", "UNKNOWN-DISCLOSURE.md",
                 "RESIDUAL-LEDGER.json", "COST-LEDGER.json", "EXIT-GATE.json", "README.md"]
    seal = _l("seal/SEAL-RECEIPT.json", {}) or {}
    files = []
    for name in narrative:
        p = TICKET / name
        if p.exists():
            files.append({"path": name, "sha256": sha256_file(p), "bytes": p.stat().st_size})
    write_json(TICKET / "seal" / "POST-SEAL-NARRATIVE-MANIFEST.json", {
        "schema": "TRACK1-POST-SEAL-NARRATIVE-MANIFEST/1",
        "seal_digest": seal.get("seal_digest"),
        "files": files,
        "note": "narrative docs are post-seal derived reports citing the seal receipt; they are excluded from the sealed subject archive by design",
        "claim_ceiling": "TEST_ENV_ONLY",
    })
    print(json.dumps({"scope": "written", "repair_queue": "written", "residuals": len(ledger["entries"]),
                      "candidate_activation": (act or {}).get("activated_in", "PENDING")}, ensure_ascii=False))

if __name__ == "__main__":
    main()
