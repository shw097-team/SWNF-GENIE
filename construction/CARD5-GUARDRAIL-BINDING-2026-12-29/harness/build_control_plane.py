from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WS = ROOT.parent
AES_WS = Path(r"C:\Projects\Agent_Workspace\AES_Workspace")
AES_ROOT = Path(r"C:\Users\user\.codex\plugins\cache\aes-fullstack-v112-20261226\aes\1.1.2")
AES_SRC = AES_ROOT / "runtime" / "src"
AES_CLI = AES_ROOT / "scripts" / "aes_cli.py"
CKRS = Path(r"C:\Users\user\.codex\plugins\cache\aes-fullstack-v112-20261226\ckrs\0.9.0")
PY = sys.executable

if str(AES_SRC) not in sys.path:
    sys.path.insert(0, str(AES_SRC))


def now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def run(args: list[str]) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONUTF8"] = "1"
    return subprocess.run(
        args,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        timeout=180,
    )


TASK_DEFS = [
    ("T00", [], "main", [
        "GOAL.md", "PLAN.md", "TASKS.tsv", "TASK-LIST.md", "control", "config",
        "harness/build_control_plane.py",
    ], "control plane, native goal, AES binding, live contacts and rollback plan"),
    ("T01", ["T00"], "criterion", [
        "policy", "scope/CARD5-116-RECONCILIATION.json", "harness/build_criterion.py",
        "ledger/criterion", "evidence/criterion",
    ], "Owner 17:38 criterion finalized and recorded through single governance entry"),
    ("T02", ["T01"], "subject", [
        "scope/SUBJECT-IDENTITY-FREEZE.json",
        "scope/SUBJECT-RECONCILIATION-PRE-POST-CARD28.json",
        "harness/reconcile_subject.py", "evidence/subject",
    ], "subject identity frozen, Card28 before/after reconciled, change-zero chain tested"),
    ("T03", ["T02"], "executor", [
        "implementation/card5enforce", "tests", "harness/executor_selfcheck.py",
        "harness/run_control.py",
    ], "six-state full-enforce executor with criteria-as-code and three-power separation"),
    ("T04", ["T03"], "binding", [
        "scope/CORE-ROW-FREEZE.json", "scope/CARD5-GUARDRAIL-BINDING-29.json",
        "scope/CARD5-GUARDRAIL-BINDING-29.tsv", "harness/run_binding_matrix.py",
        "evidence/binding",
    ], "core rows frozen before construction and all 29 guardrail rows bound with four-level evidence"),
    ("T05", ["T04"], "fault", [
        "harness/run_fault_matrix.py", "harness/run_runtime_drills.py",
        "evidence/fault-injection",
    ], "fault-injection matrix green on gate fail-closed and runtime fail-safe rollback paths"),
    ("T06", ["T03", "T04"], "watcher", [
        "harness/watcher_runner.py", "harness/register_scheduled_watchers.py",
        "harness/deadman.py", "monitoring", "evidence/watcher",
    ], "three watchers first-tick three-piece, work-evidence heartbeat, kill/deadman/single-point disposition, overdue RCA"),
    ("T07", ["T04", "T05"], "injection", [
        "harness/run_injection_and_synthetic.py", "evidence/binding/FALSE-BAD-INJECTION.json",
        "evidence/binding/FALSE-BAD-INJECTION.tsv", "evidence/synthetic-300",
    ], "fake-bad per-segment injection leaks 0 and synthetic 300 enable rehearsal with origin exclusion"),
    ("T08", ["T05", "T06", "T07"], "second-seat", [
        "harness/verify_ticket.py", "harness/second_seat_recompute.py", "second-seat",
        "evidence/acceptance",
    ], "fresh-context second-seat raw recompute blocking 0 and acceptance matrix green"),
    ("T09", ["T08"], "closeout", [
        "harness/append_shared_ledger.py", "harness/seal_and_restore.py", "seal",
        "ledger", "HANDOFF.md", "CLOSEOUT.md", "EXIT-GATE.json", "LOOP-LOG.md",
    ], "concurrent-safe shared ledger append, seal readback restore, handoff and stop point"),
]


def live_contacts() -> tuple[list[dict], list[dict]]:
    """Pre-list every live read and own write contact plus rollback."""
    reads = [
        ("LIVE-01", "TRACK1 milestone tracker (denominator current value)",
         WS / "TRACK1-GENIE-S3-ENFORCE-READY-2026-12-29/state/canary_enforce/MILESTONE-TRACKER.json",
         "read-only hash/count/member hash list; never mutate"),
        ("LIVE-02", "TRACK1 shadow real events",
         WS / "TRACK1-GENIE-S3-ENFORCE-READY-2026-12-29/evidence/zone2-repairs/shadow-rerun-v2-events.jsonl",
         "read-only; source for clean real evidence"),
        ("LIVE-03", "TRACK1 canary policy pack (do not change canary criteria/semantics)",
         WS / "TRACK1-GENIE-S3-ENFORCE-READY-2026-12-29/policy/CANARY-POLICY-PACK.json",
         "read-only; hash-pinned; any drift blocks"),
        ("LIVE-04", "TRACK1 S3 subject freeze + determination",
         WS / "TRACK1-GENIE-S3-ENFORCE-READY-2026-12-29/evidence/zone1-freeze/SUBJECT-FREEZE-v2.json",
         "read-only; subject digest source"),
        ("LIVE-05", "BOARD Card5 standing authorization ledger-bound policy",
         WS / "BOARD-STANDING-AUTH-2026-12-29/ledger/CARD5-FULL-ENFORCE-STANDING-AUTHORIZATION.json",
         "read-only; no rewrite of ledger-bound bytes"),
        ("LIVE-06", "CARD5 denominator freeze, frozen 116 list, itemized exclusions",
         WS / "BOARD-STANDING-AUTH-2026-12-29/scope/CARD5-DENOMINATOR-FREEZE.json",
         "read-only; denominator/exclusions hash and row reconciliation"),
        ("LIVE-07", "BOARD watcher registry + expiry registry",
         WS / "BOARD-STANDING-AUTH-2026-12-29/monitoring/MONITOR-REGISTRY.json",
         "read-only; detect existing watchers/shared automation single point"),
        ("LIVE-08", "Card31 activation criteria (enforce concurrency +/-72h)",
         WS / "TRACK1-DAEMON-SHADOW-2026-12-29/segment2/config/activation-criteria.json",
         "read-only; interlock window pin"),
        ("LIVE-09", "Card31 external writes / dispatch window contract",
         WS / "TRACK1-DAEMON-SHADOW-2026-12-29/segment2/governance/EXTERNAL-WRITES.json",
         "read-only; optional real-dispatch window path detection"),
        ("LIVE-10", "Shared receipt account",
         WS / "SHARED-RECEIPT-ACCOUNT.jsonl",
         "append-only only under file lock; prefix bytes immutable; read tail before append and readback after"),
        ("LIVE-11", "TRACK1 sealed pre-refresh readback + manifest",
         WS / "TRACK1-GENIE-S3-ENFORCE-READY-2026-12-29/seal/CANARY-AUTHORIZATION-MANIFEST.json",
         "read-only; pre-refresh subject snapshot"),
        ("LIVE-12", "Card28 AES install refresh receipt + CURRENT-STATUS",
         AES_WS / "evidence/install-refresh-2026-12-29/INSTALL-REFRESH-RECEIPT.json",
         "read-only; post-refresh p2 subject evidence"),
        ("LIVE-13", "Track1 daemon criterion revision candidate",
         WS / "TRACK1-DAEMON-SHADOW-2026-12-29/governance/CRITERION-REVISION-CANDIDATE.json",
         "read-only; predecessor criterion candidate"),
        ("LIVE-14", "Soak station / continuation / recheck ledger",
         WS / "TRACK1-GENIE-S3-ENFORCE-READY-2026-12-29/evidence/canary/SOAK-CONTINUATION.json",
         "read-only; soak clock and elapsed state"),
        ("LIVE-15", "BOARD Card5 scope registry",
         WS / "BOARD-STANDING-AUTH-2026-12-29/scope/CARD5-SCOPE-REGISTRY.json",
         "read-only; segment classification and category reconciliation"),
        ("LIVE-16", "BOARD frozen clean-real 116 item ledger",
         WS / "BOARD-STANDING-AUTH-2026-12-29/scope/CARD5-CLEAN-REAL-116.tsv",
         "read-only; member/evidence hash reconciliation"),
        ("LIVE-17", "BOARD itemized exclusions ledger",
         WS / "BOARD-STANDING-AUTH-2026-12-29/scope/CARD5-EXCLUSIONS.tsv",
         "read-only; itemized exclusion reconciliation"),
        ("LIVE-18", "TRACK1 S3 determination v2",
         WS / "TRACK1-GENIE-S3-ENFORCE-READY-2026-12-29/evidence/zone1-freeze/S3-DETERMINATION-v2.json",
         "read-only; bypass/fake-completion baseline metrics"),
        ("LIVE-19", "TRACK1 soak station",
         WS / "TRACK1-GENIE-S3-ENFORCE-READY-2026-12-29/evidence/zone3-runtime/SOAK-STATION.json",
         "read-only; soak start clock"),
        ("LIVE-20", "TRACK1 pre-refresh sealed tracker readback copy",
         WS / "TRACK1-GENIE-S3-ENFORCE-READY-2026-12-29/seal/canary-authorization-readback/state/canary_enforce/MILESTONE-TRACKER.json",
         "read-only; pre-Card28 subject snapshot"),
        ("LIVE-21", "BOARD Card5 binding assessment (pre-construction crosswalk)",
         WS / "BOARD-STANDING-AUTH-2026-12-29/scope/CARD5-BINDING-ASSESSMENT.json",
         "read-only; prior 29-row crosswalk"),
        ("LIVE-22", "BOARD Card5 guardrail addendum",
         WS / "BOARD-STANDING-AUTH-2026-12-29/scope/CARD5-GUARDRAIL-ADDENDUM.json",
         "read-only; C5-G12/C5-G13 crosswalk"),
        ("LIVE-23", "BOARD existing watcher heartbeat snapshot + automation bindings",
         WS / "BOARD-STANDING-AUTH-2026-12-29/state/automations.json",
         "read-only; detect shared automation single point f3bd077c"),
        ("LIVE-24", "BOARD expiry registry",
         WS / "BOARD-STANDING-AUTH-2026-12-29/monitoring/EXPIRY-REGISTRY.json",
         "read-only; expiry dates crosswalk"),
        ("LIVE-25", "Card31 dispatch whitelist",
         WS / "TRACK1-DAEMON-SHADOW-2026-12-29/segment2/config/dispatch-whitelist.json",
         "read-only; authorized real-dispatch directory discovery"),
        ("LIVE-26", "Track1 daemon criterion candidate evidence",
         WS / "TRACK1-DAEMON-SHADOW-2026-12-29/evidence/05-CRITERION-CANDIDATE.json",
         "read-only; predecessor Wilson calculation"),
        ("LIVE-27", "AES CURRENT-STATUS pointer",
         AES_WS / "CURRENT-STATUS.json",
         "read-only; Card28 p2 subject pointer"),
        ("LIVE-28", "Optional Card31 real-dispatch window (read if present)",
         WS / "CARD31-DISPATCH-WINDOW.json",
         "read-only if present; malformed blocks activation"),
        ("LIVE-29", "Optional Card31 segment2 real-dispatch window (read if present)",
         WS / "TRACK1-DAEMON-SHADOW-2026-12-29/segment2/state/real-dispatch-window.json",
         "read-only if present; malformed blocks activation"),
        ("LIVE-30", "Card31 controlled isolated dispatch directory receipts (read if present)",
         WS / "TRACK1-DAEMON-SHADOW-2026-12-29/segment2/drills/real-isolated-seat",
         "read-only if present; any real-dispatch receipt within +/-72h blocks activation"),
        ("LIVE-31", "BOARD Card18 proposal pack (read-only digest in W-CARD18 watcher)",
         WS / "BOARD-STANDING-AUTH-2026-12-29/gates/CARD18-PROPOSAL-PACK-CURRENT.json",
         "read-only; hash logged in W-CARD18 heartbeat, never modified"),
    ]
    writes = [
        ("WRITE-01", "Executor state (SHADOW/CANARY/FULL/ROLLED_BACK/LAPSED/PETITION)",
         ROOT / "state/executor-state.json",
         "rollback/snapshots/executor-state.before.json; restore snapshot plus compensating decision event"),
        ("WRITE-02", "Append-only evidence hash chain / decision events",
         ROOT / "state/evidence-chain.jsonl",
         "append-only; never rewrite; rollback is a compensating event only"),
        ("WRITE-03", "Activation orders, execution receipts, first-item reconciliation",
         ROOT / "state/activation-orders.jsonl",
         "append-only; invalidate via new status event, never delete"),
        ("WRITE-04", "Notifications and dead-man bell",
         ROOT / "state/notifications.jsonl",
         "append-only; report-only; rollback is no-op receipt"),
        ("WRITE-05", "Watcher heartbeats (three watchers)",
         ROOT / "monitoring/heartbeats",
         "append-only jsonl + latest json snapshot under rollback/snapshots"),
        ("WRITE-06", "Scheduler registration receipts",
         ROOT / "monitoring/SCHEDULER-REGISTRATION.json",
         "unregister created task names and restore prior export if any"),
        ("WRITE-07", "Shared receipt account append summaries",
         WS / "SHARED-RECEIPT-ACCOUNT.jsonl",
         "append-only locked segment; rollback only by compensating append, prefix verified unchanged"),
    ]
    return reads, writes


def main() -> int:
    ROOT.mkdir(parents=True, exist_ok=True)
    goal = {
        "goal_id": "G-CARD5-GUARDRAIL-BINDING-2026-12-29",
        "mission_id": "card5-guardrail-binding-2026-12-29",
        "objective": (
            "Execute Card 30 Card5 guardrail binding maximum scope in TEST_ENV_ONLY: "
            "finalize Owner-adopted 2026-12-29 17:38 criterion into governance; freeze and "
            "reconcile subject identity across Card28 p2 refresh; build six-state full-enforce "
            "executor with criteria-as-code, three-power separation, five-state decision events, "
            "TOCTOU/idempotency/expiry/Card31 interlock; bind all 29 rows with four-level evidence; "
            "run fault-injection matrix; prove three watcher first scheduled ticks and dead-man; "
            "run fake-bad injection and synthetic 300 rehearsal; second-seat fresh-context blocking 0; "
            "seal/readback/restore; concurrent-safe shared ledger append; handoff."
        ),
        "constraints": [
            "claim ceiling TEST_ENV_ONLY; host_authenticity_verified=false; formal_qualification=false; production_release=false; public_release=false",
            "write only inside CARD5-GUARDRAIL-BINDING-2026-12-29 plus append-only shared receipt account summaries",
            "do not modify canary criteria/state semantics, BOARD-STANDING bytes, TRACK1/Track2/Track3 bytes, Card27 sealed bytes, or AES install cache",
            "do not enable full enforce (116/300 not met), assemble/claim SUNF, open ACC-2/Gen2, publish externally, sign for Owner, spend real money, or merge with Card31",
            "every live contact must be pre-listed with rollback; subagents read-only, Main canonical writer",
            "skip/error decisions never count as BOUND or clean denominator; missing inputs block activation",
        ],
        "verification": [
            "criterion final adopted verbatim and single-entry governance event appended",
            "116 denominator/exclusions reconciled; subject before/after Card28 p2 reconciled; change-zero chain actual",
            "all 29 rows BOUND with EXISTS/LIVE_PATH_TESTED/SABOTAGE_TESTED/NATURAL_TRIGGERED evidence; core rows frozen pre-construction",
            "fault injection matrix all green; enable gate fail-closed and runtime rollback fail-safe",
            "three watchers first-tick three-piece: scheduler registration + consecutive trigger_source=scheduled + restart persistence",
            "false-bad per-segment leaks=0; synthetic 300 rehearsal isolated and excluded by origin",
            "second-seat fresh-context same-model-bounded blocking=0; seal readback restore ok",
        ],
        "stop_conditions": [
            "29/29 BOUND with core negative tests; fault matrix green; second-seat blocking 0; seal readback restore ok",
            "full_enforce_enabled=false and auto_enable=false; next phase awaits Owner; no out-of-scope effects",
        ],
        "acceptance_ref": "EXIT-GATE.json",
        "scope_ref": "scope:CARD5-GUARDRAIL-BINDING-2026-12-29-01",
        "source": "HOST_NATIVE_GOAL",
        "owner_criterion_adopted_at_local": "2026-12-29T17:38:00+08:00",
        "owner_criterion_adopted_at_utc": "2026-12-29T09:38:00Z",
    }
    write_json(ROOT / "config" / "goal-card.json", goal)

    plan = {
        "plan_id": "P-CARD5-GUARDRAIL-BINDING-R1",
        "plan_version": 1,
        "goal_id": goal["goal_id"],
        "status": "ACTIVE",
        "change_reason": "Card 30 Owner work order: Card5 guardrail binding maximum scope",
        "tasks": [],
    }
    for tid, deps, lane, scope, expected in TASK_DEFS:
        digest = hashlib.sha256(
            f"{tid}|{expected}|CARD5-GUARDRAIL-BINDING-2026-12-29".encode()
        ).hexdigest()
        plan["tasks"].append({
            "id": tid,
            "task_id": tid,
            "depends_on": deps,
            "lane": lane,
            "lane_id": lane,
            "write_scope": scope,
            "expected": expected,
            "input_digest": digest,
            "acceptance_ref": f"TASKS.tsv#{tid}",
            "rollback_ref": "GOAL.md#停點",
        })
    write_json(ROOT / "config" / "execplan.json", plan)

    # Live contacts must be listed before any effect.
    reads, writes = live_contacts()
    baseline = {"captured_at_utc": now_utc(), "ticket_id": "CARD5-GUARDRAIL-BINDING-2026-12-29-01",
                "claim_ceiling": "TEST_ENV_ONLY", "reads": [], "writes": []}
    tsv = ["contact_id\tdirection\tpurpose\tpath\texists\tsha256\tbytes\trollback_or_mutation_rule"]
    for cid, purpose, path, rule in reads:
        exists = path.exists()
        sha = sha256_file(path) if exists and path.is_file() else None
        size = path.stat().st_size if exists and path.is_file() else None
        row = {"id": cid, "direction": "READ_ONLY", "purpose": purpose,
               "path": str(path), "exists": exists, "sha256": sha, "bytes": size,
               "rollback": rule}
        baseline["reads"].append(row)
        tsv.append(f"{cid}\tREAD_ONLY\t{purpose}\t{path}\t{exists}\t{sha or ''}\t{size if size is not None else ''}\t{rule}")
    for cid, purpose, path, rule in writes:
        baseline["writes"].append({"id": cid, "direction": "OWN_WRITE_OR_APPEND",
                                   "purpose": purpose, "path": str(path), "rollback": rule})
        tsv.append(f"{cid}\tOWN_WRITE_OR_APPEND\t{purpose}\t{path}\t{path.exists()}\t\t\t{rule}")
    write_json(ROOT / "state" / "live-contacts-baseline.json", baseline)
    write_text(ROOT / "config" / "LIVE-CONTACTS.tsv", "\n".join(tsv) + "\n")
    write_json(ROOT / "config" / "ROLLBACK-PLAN.json", {
        "schema_version": 1,
        "kind": "CARD5_LIVE_CONTACT_ROLLBACK_PLAN",
        "ticket_id": "CARD5-GUARDRAIL-BINDING-2026-12-29-01",
        "pre_listed_before_effects": True,
        "prior_state_is_read_only_except_explicit_append": True,
        "rows": baseline["reads"] + baseline["writes"],
        "shared_receipt_rule": "never rewrite prefix; verify prefix sha before/after; rollback only by compensating append",
        "generated_at_utc": now_utc(),
    })

    # AES native goal/plan binding.
    validate = run([PY, "-B", str(AES_CLI), "plan", "validate",
                    "--plan", str(ROOT / "config" / "execplan.json"),
                    "--goal-card", str(ROOT / "config" / "goal-card.json")])
    try:
        vobj = json.loads(validate.stdout)
    except Exception:
        vobj = {"raw": validate.stdout, "stderr": validate.stderr}
    write_json(ROOT / "evidence" / "acceptance" / "AES-PLAN-VALIDATE.json", vobj)
    if validate.returncode != 0 or not vobj.get("ok"):
        print(json.dumps({"ok": False, "step": "plan_validate", "result": vobj}, ensure_ascii=False))
        return 2

    from aes.host_adapter import build_native_binding, build_raw_export
    from aes.orchestration import canonical_digest

    goal_digest = canonical_digest(goal)
    plan_digest = canonical_digest(plan)
    raw = build_raw_export(goal["goal_id"], goal_digest, plan["plan_id"], plan_digest)
    raw_path = ROOT / "config" / "host-raw" / "codex-native-goal-plan-raw.json"
    write_json(raw_path, raw)
    os.environ["AES_HOST_RAW_ROOT"] = str(raw_path.parent)
    binding = build_native_binding(raw, raw_path=raw_path, goal_card=goal, plan=plan)
    write_json(ROOT / "config" / "host-binding.json", binding)

    state_db = ROOT / "state" / "aes-state.sqlite"
    imp = run([
        PY, "-B", str(AES_CLI), "plan", "import-native",
        "--state", str(state_db),
        "--mission", goal["mission_id"],
        "--goal-card", str(ROOT / "config" / "goal-card.json"),
        "--plan", str(ROOT / "config" / "execplan.json"),
        "--host-binding", str(ROOT / "config" / "host-binding.json"),
        "--out", str(ROOT / "evidence" / "acceptance" / "AES-PLAN-IMPORT.json"),
    ])
    try:
        iobj = json.loads(imp.stdout)
    except Exception:
        iobj = {"raw": imp.stdout, "stderr": imp.stderr}
    write_json(ROOT / "evidence" / "acceptance" / "AES-PLAN-IMPORT.json", iobj)
    ok = bool(imp.returncode == 0 and iobj.get("ok"))

    version = run([PY, "-B", str(AES_CLI), "version"])
    doctor = run([PY, "-B", str(AES_CLI), "doctor", "--root", str(AES_ROOT / "runtime"),
                  "--ckrs-root", str(CKRS), "--skip-reviewer-gate"])
    write_json(ROOT / "evidence" / "acceptance" / "AES-VERSION.json", {
        "exit": version.returncode, "stdout": version.stdout, "stderr": version.stderr,
    })
    write_json(ROOT / "evidence" / "acceptance" / "AES-DOCTOR.json", {
        "exit": doctor.returncode, "stdout": doctor.stdout, "stderr": doctor.stderr,
    })
    report = {
        "schema": "CARD5_AES_CONTROL_PLANE/1",
        "ok": ok and version.returncode == 0 and doctor.returncode == 0,
        "plan_validate_ok": bool(vobj.get("ok")),
        "plan_import_ok": bool(iobj.get("ok")),
        "goal_binding": iobj.get("goal_binding"),
        "aes_version_exit": version.returncode,
        "aes_doctor_exit": doctor.returncode,
        "claim_ceiling": "TEST_ENV_ONLY",
        "host_authenticity_verified": False,
        "live_contacts_read": len(baseline["reads"]),
        "live_contacts_write": len(baseline["writes"]),
        "generated_at_utc": now_utc(),
    }
    write_json(ROOT / "evidence" / "acceptance" / "AES-CONTROL-PLANE.json", report)
    write_json(ROOT / "control" / "JIT_STATE.json", {
        "schema_version": 1,
        "ticket_id": "CARD5-GUARDRAIL-BINDING-2026-12-29-01",
        "updated_at_utc": now_utc(),
        "tasks": {tid: {"status": "DONE" if tid == "T00" else ("IN_PROGRESS" if tid == "T01" else "READY"),
                         "depends_on": deps} for tid, deps, *_ in TASK_DEFS},
    })
    dag = ["task_id\tdepends_on\tstatus\tlane"]
    for tid, deps, lane, *_ in TASK_DEFS:
        status = "DONE" if tid == "T00" else ("IN_PROGRESS" if tid == "T01" else "READY")
        dag.append(f"{tid}\t{','.join(deps)}\t{status}\t{lane}")
    write_text(ROOT / "control" / "DAG.tsv", "\n".join(dag) + "\n")
    print(json.dumps(report, ensure_ascii=False, sort_keys=True))
    return 0 if report["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
