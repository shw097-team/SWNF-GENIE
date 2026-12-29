from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AES_ROOT = Path(r"C:\Users\user\.codex\plugins\cache\aes-fullstack-v112-20261226\aes\1.1.2")
AES_SRC = AES_ROOT / "runtime" / "src"
AES_CLI = AES_ROOT / "scripts" / "aes_cli.py"
CKRS = Path(r"C:\Users\user\.codex\plugins\cache\aes-fullstack-v112-20261226\ckrs\0.9.0")
PY = sys.executable

if str(AES_SRC) not in sys.path:
    sys.path.insert(0, str(AES_SRC))

TASK_DEFS = [
    ("S00", [], "main", ["GOAL.md", "PLAN.md", "TASKS.tsv", "TASK-LIST.md",
                          "config/goal-card.json", "config/execplan.json",
                          "config/host-binding.json", "evidence/00-PREFLIGHT-FREEZE.json",
                          "evidence/NATIVE-GOAL-RECEIPT.json", "evidence/AES-PLAN-VALIDATE.json",
                          "evidence/AES-PLAN-IMPORT.json"], "control plane and host binding"),
    ("S01", [], "gate-prereg", ["config/activation-criteria.json",
                                 "governance/EXTERNAL-WRITES.json",
                                 "evidence/00-SHARED-RECEIPT-OPENING.json",
                                 "state/opening-payload.json"],
     "activation criteria pre-registered and opening receipt recorded"),
    ("S02", ["S00"], "s201-dispatch",
     ["src/courier2/dispatch.py", "src/courier2/approval.py", "tests/test_s201_dispatch.py",
      "tests/test_s201_approval.py", "config/dispatch-whitelist.json",
      "evidence/09-FAKE-SEAT-CRASH-ZERO-REDISPATCH.json"],
     "S2-01 partition dispatch, idempotency, crash zero redispatch, approval boundary"),
    ("S03", ["S00"], "s202-l1",
     ["src/courier2/l1.py", "tests/test_s202_l1.py", "deliverables/muse-connector",
      "drills/hermes-cold-start", "evidence/09-HERMES-COLD-START-DRILL.json"],
     "S2-02 L1 interface, connector helper, Hermes cold-start drill"),
    ("S04", ["S00"], "s203-canary",
     ["src/courier2/canary.py", "tests/test_s203_canary.py"],
     "S2-03 stable buckets, mutual exclusion, single denominator account"),
    ("S05", ["S02"], "s204-reconcile",
     ["src/courier2/reconcile.py", "tests/test_s204_reconcile.py"],
     "S2-04 reconciliation-first recovery and no re-execution"),
    ("S06", ["S00"], "s205-tailscale",
     ["src/courier2/tailscale.py", "tests/test_s205_tailscale.py",
      "evidence/05-TAILSCALE-RCA.json", "evidence/05-TAILSCALE-FOUR-LAYERS.json"],
     "S2-05 Tailscale plane RCA, four-layer acceptance, auth negatives, token hashes"),
    ("S07", ["S02", "S05"], "supervision",
     ["src/courier2/supervision.py", "tests/test_s207_supervision.py",
      "deliverables/winsw/AES-Track1-CourierDaemon-S2.xml",
      "evidence/06-SUPERVISION-DRILL.json"],
     "standing supervision service shape, singleton replay, heartbeat alert, retention, Orca repin"),
    ("S08", ["S05"], "s3-wait-events",
     ["src/courier2/wait_events.py", "tests/test_s208_wait_events.py",
      "evidence/07-WAIT-EVENTS-DRILL.json"],
     "segment 3 wait_events prebuild and drill without takeover"),
    ("S09", ["S02", "S03", "S04", "S05", "S06", "S07", "S08"], "activation-gate",
     ["src/courier2/activation_gate.py", "tests/test_s209_gate.py",
      "evidence/08-ACTIVATION-GATE.json", "evidence/08-FAULT-INJECTION.json",
      "evidence/08-KILL-SWITCH.json"],
     "automatic activation gate, shadow window, fault injection, kill switch"),
    ("S10", ["S02", "S09"], "real-seat-drill",
     ["drills/real-isolated-seat", "evidence/09-REAL-SEAT-ISOLATED-DISPATCH.json",
      "evidence/09-FAKE-SEAT-CRASH-ZERO-REDISPATCH.json"],
     "separated fake logic drill and controlled isolated real dispatch"),
    ("S11", ["S10"], "adversarial",
     ["tests/test_s211_adversarial.py", "evidence/09-ADVERSARIAL-NEGATIVES.json"],
     "prohibited surface and adversarial negatives all rejected"),
    ("S12", ["S11"], "second-seat",
     ["second-seat", "evidence/09-SECOND-SEAT.json"],
     "independent second-seat review blocking zero with same-model bounded marker"),
    ("S13", ["S12"], "closeout",
     ["seal", "HANDOFF.md", "FINAL-REPORT.md", "EXIT-GATE.json", "LOOP-LOG.md",
      "evidence/10-SHARED-RECEIPT-CLOSING.json"],
     "seal readback restore, handoff, exit gate, shared receipt close, stop point"),
]


def run(args: list[str]) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONUTF8"] = "1"
    return subprocess.run(args, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env=env, timeout=120)


def write_json(path: Path, obj: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8")


def main() -> int:
    goal = json.loads((ROOT / "config" / "goal-card.json").read_text(encoding="utf-8"))
    plan = {
        "plan_id": "track1-daemon-s2-plan-r1",
        "plan_version": 1,
        "goal_id": goal["goal_id"],
        "status": "ACTIVE",
        "change_reason": "Card31 Owner work order TRACK1-DAEMON-S2-2026-12-29: segment 2 maximum scope",
        "tasks": [],
    }
    # Fix typo if any in deps and validate every dep exists.
    for tid, deps, lane, scope, expected in TASK_DEFS:
        digest = hashlib.sha256(
            f"{tid}|{expected}|TRACK1-DAEMON-S2-2026-12-29".encode()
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
            "rollback_ref": "GOAL.md#不做",
        })
    write_json(ROOT / "config" / "execplan.json", plan)

    validate = run([PY, "-B", str(AES_CLI), "plan", "validate",
                    "--plan", str(ROOT / "config" / "execplan.json"),
                    "--goal-card", str(ROOT / "config" / "goal-card.json")])
    try:
        vobj = json.loads(validate.stdout)
    except Exception:
        vobj = {"raw": validate.stdout, "stderr": validate.stderr}
    write_json(ROOT / "evidence" / "AES-PLAN-VALIDATE.json", vobj)
    if validate.returncode != 0 or not vobj.get("ok"):
        print(json.dumps({"ok": False, "step": "plan_validate", "result": vobj}, ensure_ascii=False))
        return 2

    from aes.host_adapter import build_native_binding, build_raw_export
    from aes.orchestration import canonical_digest

    goal_digest = canonical_digest(goal)
    plan_digest = canonical_digest(plan)
    raw = build_raw_export(goal["goal_id"], goal_digest, plan["plan_id"], plan_digest)
    raw_dir = ROOT / "config" / "host-raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    raw_path = raw_dir / "codex-native-goal-plan-raw.json"
    write_json(raw_path, raw)
    os.environ["AES_HOST_RAW_ROOT"] = str(raw_dir)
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
        "--out", str(ROOT / "evidence" / "AES-PLAN-IMPORT.json"),
    ])
    try:
        iobj = json.loads(imp.stdout)
    except Exception:
        iobj = {"raw": imp.stdout, "stderr": imp.stderr}
    write_json(ROOT / "evidence" / "AES-PLAN-IMPORT.json", iobj)
    ok = bool(imp.returncode == 0 and iobj.get("ok"))

    version = run([PY, "-B", str(AES_CLI), "version"])
    doctor = run([PY, "-B", str(AES_CLI), "doctor", "--root", str(AES_ROOT / "runtime"),
                  "--ckrs-root", str(CKRS), "--skip-reviewer-gate"])
    report = {
        "schema": "TRACK1-S2-AES-CONTROL-PLANE/1",
        "ok": ok and version.returncode == 0 and doctor.returncode == 0,
        "plan_validate_ok": bool(vobj.get("ok")),
        "plan_import_ok": bool(iobj.get("ok")),
        "goal_binding": iobj.get("goal_binding"),
        "aes_version_exit": version.returncode,
        "aes_doctor_exit": doctor.returncode,
        "claim_ceiling": "TEST_ENV_ONLY",
        "host_authenticity_verified": False,
    }
    write_json(ROOT / "evidence" / "AES-CONTROL-PLANE-S2.json", report)
    print(json.dumps(report, ensure_ascii=False, sort_keys=True))
    return 0 if report["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
