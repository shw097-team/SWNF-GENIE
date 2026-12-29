"""T3BA-08 prep: update task statuses, loop log, and build second-seat review subject manifest."""

from __future__ import annotations

import json
from pathlib import Path

from common import (
    CLAIM, ROOT, list_files, read_json, read_tsv, rel, sha256_file,
    sha256_json, ts_utc, with_digest, write_json, write_text, write_tsv,
)


def update_tasks() -> None:
    tasks_path = ROOT / "TASKS.tsv"
    rows = read_tsv(tasks_path)
    status_map = {
        "T3BA-00": "DONE", "T3BA-01": "DONE", "T3BA-02": "DONE", "T3BA-03": "DONE",
        "T3BA-04": "DONE", "T3BA-05": "DONE", "T3BA-06": "DONE", "T3BA-07": "DONE",
        "T3BA-08": "IN_PROGRESS", "T3BA-09": "PENDING",
    }
    for r in rows:
        r["status"] = status_map.get(r["task_id"], r.get("status", "PENDING"))
    write_tsv(tasks_path, rows, fields=[
        "task_id", "zone", "title", "depends_on", "status", "acceptance", "evidence",
    ])
    lines = [
        "# TASK LIST — 【卡17】軌三 baseline-v1.1 消費閉環增量版全量",
        "",
        "狀態圖例：`PENDING`／`IN_PROGRESS`／`DONE`／`DOWNGRADED`／`UNKNOWN`／`BLOCKED`（僅五類 Owner 例外）。",
        "",
    ]
    for r in rows:
        mark = "x" if r["status"] == "DONE" else " "
        lines.append(f"- [{mark}] **{r['task_id']}** {r['title']} — `{r['status']}`（{r['evidence']}）")
    lines += [
        "",
        "## 停點",
        "",
        "全量完成＋第二席過門＋封存讀回完成，停等 Owner 接受一次；S3 全局判定、Gen2、enforce、SUNF 組裝、異碟待另行授權。",
    ]
    write_text(ROOT / "TASK_LIST.md", "\n".join(lines) + "\n")


def write_loop_log() -> None:
    entries = [
        {
            "round": 0, "phase": "setup+truth+activation", "ts_utc": "2026-12-29T13:30:00Z",
            "action": "Created goal/plan/tasks/list, froze truth-layer snapshot, audited 306 anchors + 21 conflicts, reconciled activation evidence, sealed and ran blind consumer questions, audited work orders/downstream pins, built provenance channel and isolated drills, refreshed S3 cell/Card18 writeback, built residual/authority registry.",
            "result": "initial evidence complete; independent reviewers spawned",
        },
        {
            "round": 1, "phase": "independent review findings", "ts_utc": "2026-12-29T14:10:00Z",
            "action": "Integrated independent subagent findings: truth audit 3 blocking (non-source layer overclaim, snippet truncation/hash wording, conflict gate incomplete); activation audit 3 blocking (citation gate raw corpus not replayed, false-negative tautology, conflict round2 template false green); conflict round2 sample review 30/30 no conflict but template inadequate.",
            "result": "RCA: downgraded activation verdicts; upgraded truth audit to strict v2 with layer split; strict conflict 20/21; card54 live drift detected; appended residuals R-T3BA-11..13 and repair queue RQ-T3BA-12..14",
        },
        {
            "round": 2, "phase": "second-seat round-1 FAIL + repair", "ts_utc": "2026-12-29T14:35:00Z",
            "action": "Second-seat round-1 FAIL: B-01 manifest drift during review; B-02 full_anchor_text not actually stored in TSV; M-01 frozen corpus manifest inaccurate; m-01 S3 owner_acceptance ambiguous; m-02 activation details mixed JSON digest/file sha; m-03 M02 wording contained PASS. Fixed: stored primary_snippet+full_anchor_text in both audit TSVs; corrected frozen corpus prefilter/raw-replay description; qualified baseline-v1.1 vs ticket owner_acceptance; details now file sha256; M02/M04 renamed without PASS; all writes frozen before manifest rebuild.",
            "result": "blocking=2 and major=1 expected cleared; minor fixes applied; rebuild manifest and spawn fresh round-2 second seat",
        },
        {
            "round": 3, "phase": "ready for second-seat round-2", "ts_utc": "2026-12-29T14:40:00Z",
            "action": "After repair, rebuild review subject manifest and freeze subject bytes; no writes to subject during review.",
            "result": "pending fresh second-seat round-2 verdict",
        },
    ]
    p = ROOT / "control" / "loop-log.jsonl"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("\n".join(json.dumps(e, ensure_ascii=False) for e in entries) + "\n", encoding="utf-8")
    write_json(ROOT / "control" / "jit-state.json", with_digest({
        "schema": "T3BA-JIT-STATE/1",
        "claim_ceiling": CLAIM,
        "phase": "T3BA-08_SECOND_SEAT_REVIEW_PREP",
        "completed": [f"T3BA-0{i}" for i in range(8)],
        "active": ["T3BA-08"],
        "pending": ["T3BA-09"],
        "loop_round": 2,
        "updated_at_utc": ts_utc(),
    }))


def build_review_subject() -> dict:
    files = []
    for p in list_files(ROOT):
        r = rel(p, ROOT)
        if r.startswith("second-seat/") or r.startswith("seal/"):
            continue
        if "__pycache__" in p.parts:
            continue
        files.append({"path": r, "sha256": sha256_file(p), "bytes": p.stat().st_size})
    files.sort(key=lambda x: x["path"])
    manifest = with_digest({
        "schema": "T3BA-SECOND-SEAT-REVIEW-SUBJECT-MANIFEST/1",
        "claim_ceiling": CLAIM,
        "generated_at_utc": ts_utc(),
        "review_round": 2,
        "ticket": "TRACK3-BASELINE-ACTIVATION-2026-12-29",
        "goal_id": "G-T3-BASELINE-ACTIVATION-2026-12-29",
        "plan_id": "P-T3-BASELINE-ACTIVATION-R1",
        "excluded": ["second-seat/**", "seal/**", "__pycache__/**"],
        "file_count": len(files),
        "bytes_total": sum(x["bytes"] for x in files),
        "files": files,
        "truth_inputs_read_only": {
            "source_mine": r"C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\資料庫\SWNF資料庫",
            "baseline_v11": r"C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\SWNF_Workspace\TRACK3-BASELINE-V1.1-2026-12-28",
            "owner_acceptance_receipt": r"C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\SWNF_Workspace\TRACK3-BASELINE-V1.1-2026-12-28\evidence\post-acceptance\OWNER-ACCEPTANCE-RECEIPT.json",
            "card54_frozen_snapshot": str(ROOT / "evidence" / "truth-layer-audit" / "card54-frozen-snapshot"),
        },
        "must_pass_freeze_sha256": sha256_file(ROOT / "MUST-PASS-FREEZE.json"),
        "mandatory_review_questions": [
            "Did all must-pass M01-M10 get evidence, and are downgraded/UNKNOWN items explicitly disclosed rather than passed?",
            "Were forbidden writes avoided (baseline v1/v1.1 bytes unchanged, no AMBP/E12/enforce/SUNF, only new dir + shared append)?",
            "Are independent review findings (truth audit MF-01..03, activation BF-01..03, conflict sample) integrated honestly?",
            "Do blind test scoring errata preserve sealed key bytes and separate retrieval failures from misanswers?",
            "Are provenance first batch and drills clearly separated with no drill counted as real backflow?",
            "Does S3/Card18 writeback avoid claiming S3 pass or filling other tracks' evidence?",
            "Are R-T3-02/04/05B and new residuals complete with four fields, and does authority registry avoid modifying stale baseline status bytes?",
            "Is seal/readback/restore/shared-ledger append plan adequate and not yet claimed completed?",
        ],
    })
    write_json(ROOT / "second-seat" / "REVIEW-SUBJECT-MANIFEST.json", manifest)
    return manifest


def main() -> int:
    update_tasks()
    write_loop_log()
    manifest = build_review_subject()
    print(json.dumps({
        "file_count": manifest["file_count"],
        "bytes_total": manifest["bytes_total"],
        "subject_digest": manifest["digest"],
        "must_pass_freeze_sha256": manifest["must_pass_freeze_sha256"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
