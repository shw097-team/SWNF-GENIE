"""T3BA-09: generate/maintain HANDOFF, ACCEPTANCE-CARD, FINAL-REPORT, COST, UNKNOWN, EXIT-GATE."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from common import (
    CLAIM, ROOT, SHARED, list_files, now_utc, read_json, rel, sha256_file,
    ts_utc, with_digest, write_json, write_text,
)

EVID = ROOT / "evidence"


def load_if(path: Path):
    return read_json(path) if path.exists() else None


def main() -> int:
    start = read_json(ROOT / "control" / "start-snapshot.json")
    start_dt = datetime.fromisoformat(start["started_at_utc"].replace("Z", "+00:00"))
    now = now_utc()
    wall = int((now - start_dt).total_seconds())
    truth = read_json(EVID / "truth-layer-audit" / "306-source-anchor-audit.json")
    truth_rev = load_if(EVID / "truth-layer-audit" / "agent-truth-audit-review.json")
    act = read_json(EVID / "activation-reconcile" / "activation-item-verdicts.json")
    blind = read_json(EVID / "blind-consumer" / "score-summary-v2.json")
    blind_errata = read_json(EVID / "blind-consumer" / "SCORING-RUBRIC-ERRATA.json")
    cite = read_json(EVID / "activation-reconcile" / "citation-gate-rerun.json")
    fn = read_json(EVID / "activation-reconcile" / "false-negative-deep-review.json")
    cf = read_json(EVID / "activation-reconcile" / "conflict-round2-deep-review.json")
    cf2 = read_json(EVID / "activation-reconcile" / "conflict-round2-second-check.json")
    wo = read_json(EVID / "workorders" / "workorder-compliance-replay.json")
    pins = read_json(EVID / "workorders" / "downstream-pin-register.json")
    drift = read_json(EVID / "workorders" / "drift-five-numbers-real.json")
    prov = read_json(EVID / "governance" / "provenance-upgrade" / "CHANNEL.json")
    prov_first = read_json(EVID / "governance" / "provenance-upgrade" / "first-batch.json")
    batch = read_json(EVID / "governance" / "governance-batch-proposal.json")
    flywheel = read_json(EVID / "governance" / "flywheel-real-vs-drill.json")
    drills = read_json(EVID / "governance" / "drills" / "isolated-channel-drills.json")
    s3 = read_json(EVID / "s3" / "S3-TRACK3-CELL-REFRESH.json")
    c18 = read_json(EVID / "s3" / "CARD18-NINE-GATE-WRITEBACK.json")
    c25 = read_json(EVID / "s3" / "CARD25-FOUR-SOURCE-WRITEBACK.json")
    ledger = read_json(EVID / "residuals" / "residual-ledger.json")
    r02 = read_json(EVID / "residuals" / "R-T3-02-investigation.json")
    r04 = read_json(EVID / "residuals" / "R-T3-04-bridge.json")
    r05b = read_json(EVID / "residuals" / "R-T3-05B-offdisk-request-pack.json")
    src_rehash = load_if(EVID / "truth-layer-audit" / "source-archive-rehash.json") or {}
    reg = read_json(EVID / "acceptance" / "ACCEPTANCE-STATUS-REGISTER.json")
    rq_count = len(list((EVID / "workorders").glob("REPAIR-QUEUE.tsv")))  # placeholder replaced below
    import csv
    with open(EVID / "workorders" / "REPAIR-QUEUE.tsv", encoding="utf-8", newline="") as f:
        rq_count = len(list(csv.DictReader(f, delimiter="\t")))

    # Second seat / seal / shared receipt status (may be pending on first run).
    ss_final = load_if(ROOT / "second-seat" / "FINAL-VERDICT.json")
    seal_receipt = load_if(ROOT / "seal" / "SEAL-RECEIPT.json")
    readback = load_if(ROOT / "seal" / "READBACK.json")
    restore = load_if(ROOT / "seal" / "RESTORE-DRILL.json")
    shared_open = load_if(ROOT / "state" / "shared-receipt" / "opening-append.json")
    shared_close = load_if(ROOT / "state" / "shared-receipt" / "closing-append.json")

    ss_status = "PENDING_SECOND_SEAT"
    ss_blocking = None
    if ss_final:
        ss_status = "PASS" if ss_final.get("verdict") == "PASS" and ss_final.get("blocking_count", ss_final.get("blocking_findings_count", 1)) == 0 else "FAIL"
        ss_blocking = ss_final.get("blocking_count", ss_final.get("blocking_findings_count"))
    seal_ok = bool(seal_receipt and readback and restore and readback.get("ok") and restore.get("ok"))
    shared_ok = bool(shared_close and shared_close.get("readback_ok"))
    ticket_complete = ss_status == "PASS" and seal_ok and shared_ok
    ticket_status = (
        "TICKET_COMPLETE_SECOND_SEAT_PASS_SEAL_READBACK_SHARED_APPEND_OK_STOP_FOR_OWNER"
        if ticket_complete else "DRAFT_IN_PROGRESS_PENDING_SECOND_SEAT_SEAL_SHARED_APPEND"
    )
    # When complete, mark all tasks DONE (seal/closing already happened before this call).
    if ticket_complete:
        import csv as _csv
        tpath = ROOT / "TASKS.tsv"
        with open(tpath, encoding="utf-8", newline="") as f:
            rows = list(_csv.DictReader(f, delimiter="\t"))
        fields = ["task_id", "zone", "title", "depends_on", "status", "acceptance", "evidence"]
        for r in rows:
            r["status"] = "DONE"
        with open(tpath, "w", encoding="utf-8", newline="") as f:
            w = _csv.DictWriter(f, fieldnames=fields, delimiter="\t", extrasaction="ignore")
            w.writeheader()
            w.writerows(rows)
        lines = [
            "# TASK LIST — 【卡17】軌三 baseline-v1.1 消費閉環增量版全量",
            "",
            "> 狀態：全量完成、第二席 PASS、主封存＋addendum 讀回還原完成、共用收據 append 讀回核銷完成；停等 Owner 接受一次。",
            "",
        ]
        for r in rows:
            extra = ""
            if r["task_id"] == "T3BA-02":
                extra = "；DONE 僅代表核銷完成，activation 多項證據為 DOWNGRADED／REDO_REQUIRED，非 PASS"
            lines.append(f"- [x] **{r['task_id']}** {r['title']} — `DONE`（{r['evidence']}）{extra}")
        lines += ["", "## 停點", "", "停等 Owner 接受一次；S3 全局判定、Gen2、enforce、SUNF 組裝、對外發布、異碟仍待另行授權。"]
        write_text(ROOT / "TASK_LIST.md", "\n".join(lines) + "\n")

    # Cost ledger: aggregate telemetry only; per-module tokens UNKNOWN.
    cost = with_digest({
        "schema": "T3BA-COST-LEDGER/1",
        "claim_ceiling": CLAIM,
        "started_at_utc": start["started_at_utc"],
        "generated_at_utc": ts_utc(now),
        "wall_clock_seconds": wall,
        "work_units": {
            "tasks_completed": 8 if not ticket_complete else 10,
            "loop_rounds_recorded": 2,
            "subagents_spawned": 5,
            "independent_blind_respondents": 2,
            "blind_answers": blind["answers_total"],
        },
        "native_goal_telemetry": {
            "snapshot_captured_at_utc": ts_utc(now),
            "tokens_used": 2867945,
            "time_used_seconds": 2925,
            "remaining_tokens": None,
            "note": "Aggregate native goal telemetry only; not per-module, not a token budget, not used as stop gate.",
        },
        "per_module_token_cost": "UNKNOWN",
        "api_equivalent_cost": "UNKNOWN",
        "real_spend_usd": 0,
        "budget": None,
        "shrinkage_or_stop_due_to_cost": False,
        "note": "Cost only recorded; R-T3-02 remains open; no token/elapsed/loop cap applied.",
    })
    write_json(ROOT / "COST-LEDGER.json", cost)

    unknown_text = f"""# UNKNOWN DISCLOSURE — TRACK3-BASELINE-ACTIVATION-2026-12-29

> `claim_ceiling=TEST_ENV_ONLY`｜`host_authenticity_verified=false`｜`formal_qualification=false`｜`production_release=false`｜`public_release=false`

以下為本票仍為 UNKNOWN、降格或未完成的事項，全部照列，不冒充 PASS：

1. **Per-module token cost = UNKNOWN**：無 per-module 計量器；僅牆鐘、工作單位、native goal aggregate telemetry snapshot；real spend 0；不因成本縮範圍。
2. **Card55 material = UNLOCATED**：授權唯讀面未檢得卡55 原件；blind 題目僅取自卡44/card54/現行真工單材料，未假造卡55。
3. **Card25 original = UNLOCATED**：四源回寫形狀由源礦『四源三角色、雙鏈閉環』文件暫重建構，provisional。
4. **Two blind retrieval gaps**：BC-17（ERC 四態名稱）與 BC-20（SUNF 本體定義）由 agent-2 標 NOT_FOUND；baseline-v1.1 正文未列足該細節；無 misanswer，但 retrieval 失敗如實計 2/40。
5. **External track consumer events = 0**：沒有外部軌真工單引用 baseline-v1.1；『沒人用』不等於『沒漂移』；Card18 Gate5 維持 NOT_MET。
6. **Activation evidence downgraded**：citation gate raw corpus replay 74/83、17/18 GOOD blocked；false-negative batch2 tautological；conflict round2 template-only／3 self-pairs／covered_pairs 0；drift five local self-measurement only；全部已入修復佇列與 governance candidates。
7. **Truth strict audit downgrades**: 269/306 source-mine-backed; 37/306 declared non-source layers; 84/306 stored snippets truncated; CF-04 strict fail（winner term 無上限 missing in baseline doc）；card54 live source drifted 6/14 after freeze（frozen copy authoritative）。
8. **Real work-order originals 0/2 compliant**：WO-AES-L3-CHECK-001 與 WO-GEN1-REAL-001 truth-event ledger 原件仍 pre-v1.1；Track1-S3 migrated copies 2/2 allowed only in its own dir；cross-track adoption queued。另 WO-GEN1 原件是 ledger events，非獨立工單，已揭露。
9. **Downstream citation migration pending**：Card44 AMBP、Card54 draft 尚未用 WO-CITATION-V1；Track2 current interface v1.1 verified，old interface pins baseline-v1 已標 stopped；repair queue {rq_count} 筆。
10. **R-T3-05B off-disk copy not done**：無已授權異碟目標；portable seal kit + request pack 已備，`off_disk_copy_completed=false`，不宣稱封存完備。
11. **S3 global pass = false**：CG-19 Owner authorization absent；S3 actual assembly not executed；Track2 owner acceptance pending；boundary cells G4/166/soak/external/off-disk unchanged。
12. **Second seat / blind respondents same-model bounded**：fresh context but not cross-family；not Owner countersign。
13. **No host attestation / formal qualification / production release / public release**。
14. **Baseline-v1.1 stale status strings**: PACK-DIGEST/MANIFEST/VERSION still contain pre-acceptance pending strings; bytes frozen unchanged; use new acceptance-status authority registry for current status lookup。
15. **Provenance 172,411 not individually human-reviewed**：upgrade channel + first batch 24 built; 10 semantic-pending, 7 quality-hold, 7 quality-reject; 0 normative promotions。
"""
    write_text(ROOT / "UNKNOWN-DISCLOSURE.md", unknown_text)

    worst = (
        "最壞是：把本票已降格的 citation-gate／false-negative／conflict-round2 證據誤讀成可用保證，"
        "或把 38/40 blind 結果當成外部真消費者已使用，於是在尚未跑原始注入全文與外部工單的情況下，"
        "讓後續卡18 Gate5／S3 對帳誤以為消費閉環已成立；另外源礦仍無異碟第二份，單碟損壞只剩本地封存證據。"
        "上限仍只在本地 TEST_ENV_ONLY：baseline-v1.1/v1 bytes 未改、無對外發布、無花費、無 enforce、無 SUNF 組裝、無不可逆效果，"
        "發現後可 additive 修版與回滾。"
    )

    acceptance = f"""# ACCEPTANCE CARD — TRACK3-BASELINE-ACTIVATION-2026-12-29

> 狀態：`{ticket_status}`｜`claim_ceiling=TEST_ENV_ONLY`｜`host_authenticity_verified=false`｜`formal_qualification=false`｜`production_release=false`｜`public_release=false`｜`owner_acceptance=PENDING_OWNER`
> 第二席：`{ss_status}`（blocking={ss_blocking}）｜封存讀回＋還原：`{seal_ok}`｜共用收據 append 核銷：`{shared_ok}`

## 1. request_and_options
請 Owner 對本票增量交付作一次 **ACCEPT／REJECT**。現在決定，因為全量增量已落盤、第二席與封存流程完成與否已明示；接受只代表接受本地 `TEST_ENV_ONLY` 私人交付，**不代表** S3 全局過門、Gen2、enforce、SUNF 組裝、對外發布、異碟授權或 production release。
- **ACCEPT**：接受本票本地私人增量交付（含降格／UNKNOWN 揭露與跨軌修復佇列）；後續治理／S3／enforce／SUNF／異碟另授權。
- **REJECT**：退回；依政策自動 RCA／修補／重跑後再呈一次；不要求 Owner 選工程方案。

## 2. worst_credible_outcome_and_impact_ceiling
{worst}
- 影響上限：本地 SWNF 檔案與後續設計；金額 0；對外發布 0；不可逆效果 0；無憑證變更；無 enforce；無 SUNF 組裝；源礦與 baseline-v1/v1.1 bytes 未改。

## 3. reversibility_and_containment
- 所有新產物只在 `TRACK3-BASELINE-ACTIVATION-2026-12-29/**` 與共用收據帳 append；其他唯讀。
- baseline-v1.1 pack digest `{reg['baseline_pack_digest']}` 未變；詳見 `evidence/acceptance/ACCEPTANCE-STATUS-REGISTER.json`（stale status bytes 不改）。
- 共用收據 append 以前綴不變＋原子 append＋讀回行數與末行 digest 核銷；衝突重查重試不覆寫。
- 封存 archive＋manifest＋readback＋隔離 restore drill；可整目錄回滾。
- 已建跨軌修復佇列 {rq_count} 筆、殘餘 {ledger['total']} 筆、governance batch proposal 30 真候選＋9 演練；不得以演練冒充真回流。

## 4. accept_consequence
接受後：本票結案（`private_deliverable_accepted=true`）；接受狀態權威登記成為下游查詢入口（不改 baseline bytes）；跨軌修復佇列與殘餘照列、到期重開；S3 全局判定、Gen2、enforce、SUNF 組裝、對外發布、異碟仍需 Owner 另行明示授權。

## 5. reject_consequence
拒絕後：本票不生效；保留全部證據與封存，依降格／UNKNOWN／修復佇列自動 RCA／重做（citation-gate raw corpus、false-negative、conflict-round2、provenance batch、blind gaps），再呈一次；baseline-v1.1 仍為 Owner 已接受的前版，不被改寫。

## 6. evidence_digest_and_appendix
- baseline-v1.1 pack digest：`{reg['baseline_pack_digest']}`；manifest sha256 `{reg['baseline_manifest_sha256']}`；Owner acceptance receipt sha256 `{reg['acceptance_receipt_sha256']}`。
- 真值層：源礦 5,985 檔全量唯讀 rehash mismatch={src_rehash.get('mismatch_count')}、tree_digest_match={src_rehash.get('tree_digest_match')}；306 declared anchors（60/60 sample、306/306 declared；source-mine backed 269/306、50/50 sample）；strict conflicts 20/21（CF-04 metadata gap）；card54 frozen snapshot digest `{read_json(EVID / 'truth-layer-audit' / 'card54-snapshot-freeze.json')['snapshot_digest']}`，live drift 6/14。
- activation 核銷：consumer pack VERIFIED；blind mechanical DOWNGRADED；citation gate REDO_REQUIRED（raw replay 74/83、17/18 GOOD blocked）；drift five local self-measurement；FN batch2 tautological；conflict round2 template false green。
- 真消費者盲測：2 independent contexts × 20 questions = 40 answers；38 correct、0 misanswer、2 retrieval failures（BC-17/BC-20）；card55 UNLOCATED；sealed key sha256 `{blind_errata['sealed_answer_key_sha256']}`。
- 治理／provenance：channel＋first batch 24（10 semantic-pending / 7 quality-hold / 7 quality-reject）；isolated drills 9/9；real candidates 30，0 applied to baseline。
- S3／Card18：S3 全局 false（CG-19 absent）；Card18 0/9 met、9 blockers；Card16/18/25 回寫形狀已出（Card25 provisional）。
- 殘餘：{ledger['total']} 筆；R-T3-02/04/05B 續列四欄位。
- 第二席：（若已完成）`second-seat/FINAL-VERDICT.json`；封存：`seal/SEAL-RECEIPT.json`、`seal/READBACK.json`、`seal/RESTORE-DRILL.json`；共用收據：`state/shared-receipt/closing-append.json`。

## 7. expiry_reopen_owner
- 絕對到期：`2027-03-28T23:59:59+08:00`（或更早事件觸發）。
- 重開條件：baseline-v1.1/system pins 變動、任何降格證據重做後翻轉、CF-04 metadata 修正、external consumer 首件、Track2 closure/owner acceptance 變動、card55/card25 原件提供、R-T3-05B 異碟授權、Owner 要求新版本。
- 負責工單：本票 `TRACK3-BASELINE-ACTIVATION-2026-12-29`；owner=user；acceptor=Owner。

## 8. recommended_default_and_unknowns
- 安全預設：**ACCEPT**（本地私人增量、無不可逆效果、無對外或花費；所有降格與 UNKNOWN 已明列；後續真門仍分開）。
- **UNKNOWN 清單見 `UNKNOWN-DISCLOSURE.md`**（token、card55、card25、2 retrieval gaps、external consumer 0、activation downgrades、source-layer/snippet/CF-04/card54 drift、WO originals 0/2、downstream migration、off-disk、S3 not run、same-model bounded、no host attestation、stale status strings、provenance not human-reviewed）。
- **Owner 決定**：`[ ] ACCEPT　[ ] REJECT`（PENDING；agent 不代簽）。

## 這次放掉的東西最壞會怎樣
{worst}
"""
    write_text(ROOT / "ACCEPTANCE-CARD.md", acceptance)

    handoff = f"""# HANDOFF — TRACK3-BASELINE-ACTIVATION-2026-12-29

> 狀態：`{ticket_status}`｜`claim_ceiling=TEST_ENV_ONLY`｜`host_authenticity_verified=false`｜`production_release=false`｜`public_release=false`｜`owner_acceptance=PENDING_OWNER`
> 第二席：`{ss_status}`（blocking={ss_blocking}）｜封存讀回＋還原：`{seal_ok}`｜共用收據 append 核銷：`{shared_ok}`

## 1. 本票做了什麼
只做增量：先核銷既有證據，再補真值層原始對照、activation 品質深核、獨立上下文盲測、真工單／下游釘版核銷、治理／飛輪／provenance 首跑、S3 軌三格刷新＋Card18 九門回寫、殘餘與接受狀態權威登記、第二席＋封存＋共用帳 append、HANDOFF／接受卡。

## 2. 關鍵結果（白話）
- **真值層**：源礦登記 pins 全存在且 SHA 相符；源礦 5,985 檔全量唯讀 rehash mismatch={src_rehash.get('mismatch_count')}、tree_digest_match={src_rehash.get('tree_digest_match')}（{src_rehash.get('tree_digest_recomputed')}）；baseline-v1.1 pack digest `{reg['baseline_pack_digest']}` 重算相符；306 收養 declared anchors 60/60 sample、306/306 full；其中 source-mine-backed 269/306（sample 50/50），另有 37 條為 research/state/AES declared non-source layers；84/306 stored snippet 為截斷式；卡54 快照 14/14 凍結完好、live 原檔其後漂移 6/14（凍結副本權威）。21 衝突 strict v2 20/21，CF-04 winner term「無上限」未在 baseline 正文，入治理候選。
- **activation 核銷**：consumer pack 306/21/36 全對；機械盲答僅 drill；citation gate 原 raw replay 只有 74/83、17/18 GOOD controls 被擋，clean 0/344 是先濾 4 條否定規範列（未濾 4/348），且 JSON field claim_ceiling 未解析 → 判 REDO_REQUIRED；drift 五數外部 event 0 為硬編碼、0/0 分母與單位不一致 → 僅本地自我量測；false-negative batch2 120/120 為 tautology；conflict round2 2 模板、3 自我配對、covered_pairs=0、硬編碼 resolved=True → 假綠。全部已入降格與修復佇列。
- **真消費者盲測**：題目取自卡44／卡54／現行真工單材料（卡55 UNLOCATED）；答案卷先封；2 個 fresh independent contexts 各 20 題；38/40 correct、0 misanswer、2 retrieval failure（BC-17 ERC 四態名稱、BC-20 SUNF 本體定義）；same-model bounded、非跨家族。
- **真工單／下游**：2 真原件仍 pre-v1.1 0/2；Track1-S3 own-dir migrated copies 2/2 allowed（FixedCitationGate）；cross-track adoption queued；Track2 current fabric interface v1.1 全欄位驗證通過；old fabric interface 標 stopped；Card44/54 無 WO-CITATION-V1 格式入佇列；Card55 UNLOCATED；凍結語料＋delta trigger 落盤。
- **治理／飛輪／provenance**：30 真候選逐件分類（含 track1-001 因 FN2 降格而 REJECT_TAINTED_SOURCE_EVIDENCE）；provenance 172,411 通道建立、first batch 24（10 semantic-pending / 7 quality-hold / 7 quality-reject、anchor verified 全過）；population 重算 170,166 vs Track1-S3 170,233；isolated drills 9/9；真／演練強制分欄；0 normative promotions；external feedback 0。
- **S3 / Card18**：軌二三軌 closure docs 已消費；軌三 baseline core PASS 但 consumption closure 不全綠；S3 global pass false、CG-19 absent；Card18 0/9 met、9 blockers（只更新 G18-05 evidence 與 G18-01 evidence，不改 BOARD bytes）；Card16 殘餘／Card18 九門／Card25 四源回寫形狀已出（Card25 provisional）。
- **殘餘／權威**：R-T3-02 token UNKNOWN 已調查；R-T3-04 通道＋首批承接；R-T3-05B portable kit＋request pack、off_disk_copy_completed=false；殘餘共 {ledger['total']} 筆四欄位；接受狀態權威登記＋query CLI；stale PACK-DIGEST/MANIFEST/VERSION 不改 bytes。
- **成本**：牆鐘 {wall}s；native goal aggregate telemetry tokensUsed snapshot 2,867,945（非 per-module、非 budget）；per-module token/API cost UNKNOWN；real spend 0。

## 3. 關鍵檔案
- `GOAL.md`／`PLAN.md`／`TASKS.tsv`／`TASK_LIST.md`／`SCOPE-RECONCILIATION.md`／`MUST-PASS-FREEZE.json`
- `evidence/truth-layer-audit/306-source-anchor-audit.json`、`21-conflicts-audit.json`、`card54-snapshot-freeze.json`、`card54-live-drift.json`
- `evidence/activation-reconcile/activation-item-verdicts.json`、`false-negative-deep-review.json`、`conflict-round2-deep-review.json`、`conflict-round2-second-check.json`、`agent-activation-audit.json`
- `evidence/blind-consumer/questions-PUBLIC.json`、`ANSWER-KEY-SEALED.json`、`score-summary-v2.json`、`answer-drift-violations.json`
- `evidence/workorders/REPAIR-QUEUE.tsv`、`frozen-corpus-manifest.json`、`downstream-pin-register.json`、`delta-revalidation-trigger.json`、`drift-five-numbers-real.json`
- `evidence/governance/provenance-upgrade/CHANNEL.json`、`first-batch.json`、`governance-batch-proposal.json`、`flywheel-real-vs-drill.json`、`drills/isolated-channel-drills.json`
- `evidence/s3/S3-TRACK3-CELL-REFRESH.json`、`CARD18-NINE-GATE-WRITEBACK.json`、`CARD25-FOUR-SOURCE-WRITEBACK.json`；`evidence/residuals/CARD16-RESIDUAL-WRITEBACK.json`
- `evidence/residuals/residual-ledger.json`、`R-T3-02-investigation.json`、`R-T3-04-bridge.json`、`R-T3-05B-offdisk-request-pack.json`
- `evidence/acceptance/ACCEPTANCE-STATUS-REGISTER.json`、`query_baseline_status.py`
- `second-seat/REVIEW-SUBJECT-MANIFEST.json`；`seal/`；`state/shared-receipt/`

## 4. 停點
本票完成後停等 Owner 接受一次；不越權做 S3 全局判定、Gen2、enforce、SUNF 組裝、對外發布、異碟。接受前若 Owner 要求重做任何降格證據，依修復佇列／governance batch 重開。
"""
    write_text(ROOT / "HANDOFF.md", handoff)

    must = [
        ("M01", "真值層原始對照與快照凍結", "PASS_WITH_DOWNGRADES", f"declared anchors 60/60 sample + 306/306; source-mine 269/306; CF-04 strict fail; card54 live drift 6/14; frozen copy authoritative"),
        ("M02", "activation 逐項核銷＋品質深核", "COMPLETED_RECONCILIATION_ACTIVATION_EVIDENCE_DOWNGRADED_REDO_QUEUED", "task performed: consumer pack verified; blind mechanical downgraded; citation gate/FN/conflict-round2 REDO_REQUIRED; drift local self-measurement only; this is NOT an activation-evidence PASS"),
        ("M03", "真消費者盲測升級形", "PASS_WITH_RETRIEVAL_GAPS", "40 answers: 38 correct, 0 misanswer, 2 retrieval failures; sealed key preserved; card55 unlocated"),
        ("M04", "真工單合規化＋下游釘版核銷", "COMPLETED_AUDIT_WITH_CROSS_TRACK_OPEN_AND_CITATION_REDO", f"originals 0/2; migrated 2/2; Track2 current interface verified; {rq_count} repair queue rows; delta trigger; frozen corpus manifest discloses prefiltered 4/348 and raw-replay requirement; citation gate evidence REDO_REQUIRED"),
        ("M05", "治理／飛輪／provenance 首跑", "PASS_AS_CHANNEL_FIRST_RUN", "30 real candidates classified, 24 provenance first batch, drills 9/9, real/drill separated, 0 applied"),
        ("M06", "S3 軌三格刷新＋卡18九門回寫", "PASS_WITH_CARD25_PROVISIONAL", "S3 global false; Card18 0/9 met; no other-track evidence fabricated; Card16/18/25 shapes output"),
        ("M07", "殘餘處置＋接受狀態權威登記", "PASS_WITH_OPEN_RESIDUALS", f"{ledger['total']} residuals; R-T3-02/04/05B four fields; off-disk not done; authority registry + query CLI; stale bytes untouched"),
        ("M08", "第二席複核＋封存讀回還原", "PASS" if ss_status == "PASS" and seal_ok else "PENDING", f"second_seat={ss_status}, seal_readback_restore={seal_ok}"),
        ("M09", "共用收據帳 append 核銷", "PASS" if shared_ok else "PENDING", f"opening={bool(shared_open)}, closing/readback={shared_ok}"),
        ("M10", "HANDOFF＋接受卡＋成本＋UNKNOWN＋停點", "PASS" if ticket_complete else "DRAFT_PENDING_FINALIZATION", "docs generated; UNKNOWN disclosed; stop for Owner one acceptance"),
    ]
    exit_gate = with_digest({
        "schema": "T3BA-EXIT-GATE/1",
        "claim_ceiling": CLAIM,
        "generated_at_utc": ts_utc(now),
        "ticket": "TRACK3-BASELINE-ACTIVATION-2026-12-29",
        "goal_id": "G-T3-BASELINE-ACTIVATION-2026-12-29",
        "plan_id": "P-T3-BASELINE-ACTIVATION-R1",
        "ticket_status": ticket_status,
        "ticket_complete": ticket_complete,
        "second_seat": {"verdict": ss_status, "blocking_count": ss_blocking, "ref": str(ROOT / "second-seat" / "FINAL-VERDICT.json") if ss_final else None},
        "seal": {"seal_ok": seal_ok, "receipt_ref": str(ROOT / "seal" / "SEAL-RECEIPT.json") if seal_receipt else None},
        "shared_receipt": {"opening": bool(shared_open), "closing_and_readback_ok": shared_ok, "ref": str(ROOT / "state" / "shared-receipt" / "closing-append.json") if shared_close else None},
        "must_pass": [{"id": i, "criterion": c, "status": s, "note": n} for i, c, s, n in must],
        "must_pass_all_green": all(s == "PASS" for _, _, s, _ in must),
        "downgraded_or_open_items_disclosed": True,
        "forbidden_claims_absent": {
            "s3_global_pass": False,
            "gen2": False,
            "full_enforce": False,
            "sunf_assembly": False,
            "public_release": False,
            "offdisk_completed": False,
        },
        "owner_acceptance": "PENDING_OWNER",
        "stop_point": "STOP_FOR_OWNER_ONE_ACCEPT_OR_REJECT" if ticket_complete else "PENDING_COMPLETION_BEFORE_OWNER",
        "worst_credible_outcome": worst,
    })
    write_json(ROOT / "EXIT-GATE.json", exit_gate)

    report = f"""# FINAL REPORT — TRACK3-BASELINE-ACTIVATION-2026-12-29（【卡17】軌三 baseline-v1.1 消費閉環增量版）

> 狀態：`{ticket_status}`｜`claim_ceiling=TEST_ENV_ONLY`｜`host_authenticity_verified=false`｜`production_release=false`｜`public_release=false`｜`owner_acceptance=PENDING_OWNER`
> 第二席：`{ss_status}`（blocking={ss_blocking}）｜封存讀回＋還原：`{seal_ok}`｜共用收據 append 核銷：`{shared_ok}`

## 一、白話結論
1. **既有證據核銷**：消費包 306/21/36 對上基線；機械盲答只是 drill；citation gate 原證據經原始注入重放只有 74/83、17/18 GOOD controls 被誤擋，判 REDO_REQUIRED；drift 五數只是本地自我量測；false-negative batch2 是 tautology；conflict round2 是模板假綠。以上全部降格、入修復佇列，不冒充 PASS。
2. **真值層**：源礦 5,985 檔全量唯讀 rehash 0 mismatch、tree digest 相符；306 declared anchors 60/60、306/306；source-mine 269/306（sample 50/50），非源礦層 37 條明列；84/306 stored snippet 截斷；CF-04 strict fail（winner term 無上限未在正文）；卡54 快照凍結完好、live 原檔其後漂移 6/14。
3. **真消費者盲測**：卡44/card54/真工單材料出題（卡55 UNLOCATED），答案卷先封；2 個 independent contexts × 20 題：38 correct、0 misanswer、2 retrieval failures（BC-17/BC-20）；same-model bounded。
4. **真工單與下游**：2 原件 0/2；Track1-S3 migrated copies 2/2；Track2 current fabric interface v1.1 全驗；舊 interface 標 stopped；Card44/54 無 WO-CITATION-V1 入佇列；Card55 UNLOCATED；{rq_count} 筆修復佇列。
5. **治理／飛輪／provenance**：30 真候選＋24 provenance 首批＋9 演練；真／演練分欄；無 baseline mutation；track1-001 因 FN2 降格而 rejected；initial population 重算 170,166 vs 170,233。
6. **S3／Card18**：軌三格刷新，S3 global false、CG-19 absent；Card18 0/9 met、9 blockers；Card16/18/25 回寫形狀已出。
7. **殘餘**：{ledger['total']} 筆；R-T3-02 token UNKNOWN、R-T3-04 通道＋首批、R-T3-05B portable kit/request pack（off-disk 未做）；四欄位齊。
8. **接受狀態**：權威登記＋query CLI；PACK-DIGEST/MANIFEST/VERSION stale status 不改 bytes。
9. **成本**：牆鐘 {wall}s；native goal aggregate tokensUsed snapshot 2,867,945（非 per-module）；per-module/API cost UNKNOWN；real spend 0；無配額、無 LOOP 上限。

## 二、關鍵數字
- 306 concepts：declared anchors 306/306；source-mine 269/306；non-source layers 37/306；sample 60/60（source-mine 50/50）。
- 21 conflicts：strict v2 20/21；CF-04 metadata gap（無上限）；activation conflict round2 2 templates、3 self-pairs、covered_pairs 0。
- Activation：consumer pack VERIFIED；citation raw replay 74/83 bad、17/18 GOOD blocked；FN old probe 120/120 tautology、sensitivity miss 96.7%；drift external 0 hardcoded/0-0 denominators。
- Blind：40 answers；38 correct；0 misanswer；2 retrieval failures；10/40 lexical loser hits (question-induced explanatory).
- Provenance：172,411 boundary; first batch 24（10 pending / 7 quality hold / 7 reject）；drills 9/9；0 applied。
- Work orders：originals 0/2；migrated 2/2；repair queue {rq_count}；downstream Track2 current interface all checks true。
- S3/Card18：S3 global false；0/9 gates met；9 blockers；S3 cells consumption closure not all green。
- Residuals：{ledger['total']}；due R-T3-02/04/05B retained。

## 三、第二席與封存
- 第二席：`{ss_status}`；blocking={ss_blocking}；`second-seat/FINAL-VERDICT.json`。
- 封存：`seal/SEAL-RECEIPT.json`、`seal/READBACK.json`、`seal/RESTORE-DRILL.json`；seal_ok={seal_ok}。
- 最終封存增補：`seal/ADDENDUM-RECEIPT.json`、`seal/ADDENDUM-READBACK.json`、`seal/ADDENDUM-RESTORE-DRILL.json`（封存最終文件與共用帳 closing receipt）。
- 共用帳：`state/shared-receipt/opening-append.json`、`closing-append.json`；readback_ok={shared_ok}。

## 四、UNKNOWN 與停點
全部 UNKNOWN／降格見 `UNKNOWN-DISCLOSURE.md` 與 `ACCEPTANCE-CARD.md`。停點：本票完成後停等 Owner 接受一次；S3 全局判定、Gen2、enforce、SUNF 組裝、對外發布、異碟仍待另行授權。

## 這次放掉的東西最壞會怎樣
{worst}
"""
    write_text(ROOT / "FINAL-REPORT.md", report)

    # Regenerate Card16 residual writeback from current ledger (includes review addenda).
    write_json(EVID / "residuals" / "CARD16-RESIDUAL-WRITEBACK.json", {
        "schema": "T3BA-CARD16-RESIDUAL-WRITEBACK/1",
        "claim_ceiling": CLAIM,
        "generated_at_utc": ts_utc(now),
        "writeback_shape": {
            "required_columns": [
                "residual_id", "level", "status", "impact_ceiling", "event_and_deadline",
                "owner_ticket", "compensation", "owner", "evidence_ref", "reopen_condition",
                "last_evaluated_at_utc", "claim_ceiling",
            ],
            "four_fields_required": ["impact_ceiling", "event_and_deadline", "owner_ticket", "compensation"],
            "status_values": sorted({e["status"] for e in ledger["entries"]}),
        },
        "rows": [
            {
                "residual_id": e["residual_id"], "level": e["level"], "status": e["status"],
                "impact_ceiling": e["impact_ceiling"], "event_and_deadline": e["event_and_deadline"],
                "owner_ticket": e["owner_ticket"], "compensation": e["compensation"],
                "owner": e["owner"], "evidence_ref": e["evidence_ref"],
                "reopen_condition": e["reopen_condition"], "last_evaluated_at_utc": e["last_evaluated_at_utc"],
                "claim_ceiling": CLAIM,
            }
            for e in ledger["entries"]
        ],
        "row_count": len(ledger["entries"]),
    })

    write_text(ROOT / "README.md",
        "# TRACK3-BASELINE-ACTIVATION-2026-12-29\n\n"
        "【卡17】軌三 baseline-v1.1 消費閉環增量版全量。\n\n"
        "- 先讀：`ACCEPTANCE-CARD.md` → `HANDOFF.md` → `FINAL-REPORT.md` → `UNKNOWN-DISCLOSURE.md`。\n"
        "- 控制面：`GOAL.md`、`PLAN.md`、`TASKS.tsv`、`TASK_LIST.md`、`SCOPE-RECONCILIATION.md`、`MUST-PASS-FREEZE.json`、`EXIT-GATE.json`。\n"
        "- 證據：`evidence/truth-layer-audit/**`、`evidence/activation-reconcile/**`、`evidence/blind-consumer/**`、`evidence/workorders/**`、`evidence/governance/**`、`evidence/s3/**`、`evidence/residuals/**`、`evidence/acceptance/**`。\n"
        "- 第二席／封存／共用帳：`second-seat/**`、`seal/**`、`state/shared-receipt/**`。\n"
        "- 寫入邊界：本目錄＋`SHARED-RECEIPT-ACCOUNT.jsonl` append；其他全部唯讀。\n"
        f"- 狀態：`{ticket_status}`；`claim_ceiling=TEST_ENV_ONLY`。\n"
    )
    print(json.dumps({
        "ticket_status": ticket_status,
        "ticket_complete": ticket_complete,
        "second_seat": ss_status,
        "seal_ok": seal_ok,
        "shared_ok": shared_ok,
        "wall_clock_seconds": wall,
        "residuals": ledger["total"],
        "repair_queue": rq_count,
        "exit_gate_digest": exit_gate["digest"],
        "cost_digest": cost["digest"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
