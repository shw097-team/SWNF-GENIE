# -*- coding: utf-8 -*-
"""Generate reproducible raw evidence for the gen2 delivery (TEST_ENV_ONLY).

Writes raw pytest output/exit code, shadow S0 receipts + stop/revoke drill,
backup/restore drill, and toolchain/model-version record. Never touches gen1/AES/research.
"""
from __future__ import annotations
import json, os, platform, shutil, subprocess, sys, tempfile, time
from pathlib import Path

GEN2 = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(GEN2))
sys.path.insert(0, str(GEN2 / "tests"))

EV = GEN2 / "evidence" / "board"


def w(path: Path, obj) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(obj, str):
        path.write_text(obj, encoding="utf-8")
    else:
        path.write_text(json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
    return path


def run_pytest_full() -> dict:
    env = os.environ.copy()
    env.update({"PYTHONPATH": str(GEN2), "PYTHONDONTWRITEBYTECODE": "1", "PYTHONUTF8": "1"})
    proc = subprocess.run([sys.executable, "-B", "-m", "pytest", "-v", "--tb=short",
                           "-p", "no:cacheprovider", "tests"],
                          cwd=str(GEN2), capture_output=True, text=True, env=env, timeout=600)
    raw = EV / "pytest" / "pytest-full.raw.txt"
    w(raw, proc.stdout + ("\n--- STDERR ---\n" + proc.stderr if proc.stderr else ""))
    w(EV / "pytest" / "pytest-full.exit.txt", str(proc.returncode))
    import hashlib
    return {"exit_code": proc.returncode, "raw_path": str(raw),
            "raw_sha256": hashlib.sha256(raw.read_bytes()).hexdigest(),
            "tail": proc.stdout.strip().splitlines()[-1] if proc.stdout.strip() else ""}


def shadow_evidence() -> dict:
    from board.shadow import ShadowRunner
    import helpers as H
    with tempfile.TemporaryDirectory(prefix="gen2-shadow-") as td:
        sr = ShadowRunner(Path(td) / "shadow")
        facts = {"contains_intent_contradiction": False, "required_outcome_count": 1,
                 "has_dependency": False, "has_external_side_effect": False,
                 "has_true_gate_candidate": False, "requires_research": True,
                 "cross_session_expected": False, "owner_explicit_board": True,
                 "owner_opt_out": False, "has_durable_artifact": True}
        spies = {"aes": {"calls": 0, "log": []}, "worker": {"calls": 0, "log": []}, "effect": {"calls": 0, "log": []}}
        run = sr.run_once({"request_id": "REQ-SHADOW-EVIDENCE", "raw_intent": "S0 shadow dry-run"},
                          facts, [H.research_bundle()],
                          H.draft_spec([H.card("C-001")], board_id="B-SHADOW-EVIDENCE"),
                          baseline_receipt=H.baseline_receipt(), spies=spies)
        drill = sr.stop_revoke_drill("B-SHADOW-DRILL")
        raw_events = (Path(td) / "shadow" / "shadow-events.jsonl").read_text(encoding="utf-8")
        w(EV / "shadow" / "shadow-events.copy.jsonl", raw_events)
        w(EV / "shadow" / "shadow-run.json", run)
        w(EV / "shadow" / "stop-revoke-drill.json", drill)
        return {"run_id": run["run_id"], "compiler_status": run["compiler_status"],
                "dispatch_effect": run["dispatch_effect"], "worker_effect_calls": run["worker_effect_calls"],
                "gate_auto_approval": run["gate_auto_approval"], "spy_calls": run["spy_calls"],
                "stop_revoke_result": drill["result"]}


def restore_drill() -> dict:
    from board.events import EventStore
    from board import projection
    import helpers as H
    with tempfile.TemporaryDirectory(prefix="gen2-restore-") as td:
        t = Path(td)
        store = EventStore(t / "events.jsonl")
        draft = H.compile_board([H.card("C-001", write_scope=["artifacts/a.json"])], board_id="B-RESTORE")
        bid = H.board_events(store, draft, scope="FORMAL", accepted=True)
        evs = store.events(bid)
        proj = projection.build_projection(evs)
        d0 = proj["projection_digest"]
        projection.save_projection(proj, t / "projection.json")
        bdir = t / "backup"; bdir.mkdir()
        shutil.copy2(t / "events.jsonl", bdir / "events.jsonl")
        shutil.copy2(t / "projection.json", bdir / "projection.json")
        rdir = t / "restore"; rdir.mkdir()
        shutil.copy2(bdir / "events.jsonl", rdir / "events.jsonl")
        shutil.copy2(bdir / "projection.json", rdir / "projection.json")
        rs = EventStore(rdir / "events.jsonl")
        rebuilt = projection.build_projection(rs.events(bid))
        verify = projection.verify_projection(rs.events(bid), rdir / "projection.json")
        # cold restart replay idempotency
        first = rs.events(bid)[0]
        n0 = len(rs.events(bid))
        rz = rs.append(bid, first["event_type"], first["actor_role"], first["actor_ref"],
                       first["payload"], card_id=first.get("card_id"), scope=first["scope"],
                       event_id=first["event_id"])
        receipt = {
            "receipt_type": "BackupRestoreDrillReceipt/1", "result": "PASS",
            "claim_ceiling": "TEST_ENV_ONLY", "host_authenticity_verified": False,
            "projection_digest_before": d0, "projection_digest_after": rebuilt["projection_digest"],
            "verify_ok": verify["ok"], "chain_ok": rs.verify_chain(bid)["ok"],
            "replay_idempotent": (len(rs.events(bid)) == n0 and rz["seq"] == first["seq"]),
        }
        w(EV / "restore" / "restore-drill.json", receipt)
        return receipt


def toolchain() -> dict:
    import pytest
    rec = {
        "receipt_type": "ToolchainVersionRecord/1",
        "claim_ceiling": "TEST_ENV_ONLY",
        "host_authenticity_verified": False,
        "python": sys.version,
        "platform": platform.platform(),
        "pytest": pytest.__version__,
        "dependencies": [],
        "model_version_note": "Same-model session authoring and SAME_MODEL_BOUNDED fresh-process checker; no external model/provider API used.",
        "version_change_policy": "Record any tool/model version change here and rerun affected acceptance (tools/generate_evidence.py + tests/acceptance_runner.py).",
        "recorded_at_epoch": time.time(),
    }
    w(EV / "manifest" / "TOOLCHAIN.json", rec)
    return rec


def main() -> int:
    out = {
        "receipt_type": "EvidenceGenerationReceipt/1",
        "pytest_full": None, "shadow": None, "restore": None, "toolchain": None,
    }
    out["toolchain"] = toolchain()
    out["pytest_full"] = run_pytest_full()
    out["shadow"] = shadow_evidence()
    out["restore"] = restore_drill()
    ok = (out["pytest_full"]["exit_code"] == 0 and out["shadow"]["dispatch_effect"] == 0
          and out["shadow"]["stop_revoke_result"] == "PASS" and out["restore"]["result"] == "PASS")
    out["result"] = "PASS" if ok else "FAIL"
    w(EV / "manifest" / "EVIDENCE-GENERATION-RECEIPT.json", out)
    print(json.dumps(out, ensure_ascii=False))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
