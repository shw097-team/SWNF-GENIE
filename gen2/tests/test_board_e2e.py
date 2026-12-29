# -*- coding: utf-8 -*-
"""WP-09 E2E: accepted board -> claim -> reconcile -> ERC -> gate -> complete,
projection rebuild, backup/restore, trace, idempotent replay, observability,
architecture/dependency/privacy conformance (AC-20..25)."""
import ast, copy, json, re, shutil
from pathlib import Path
import pytest
from board.events import EventStore
from board import graph, projection, gates
from board.contracts.adapters.aes_adapter import InProcessAesPort
from board.contracts.common import digest_obj, sha256_file
from board.claim import ClaimManager
from board.dispatch import Dispatcher
from board.gates import GateService, EvidenceService, SyntheticTestVerifier, make_test_auth_receipt
from board.reconcile import Reconciler, trace_accepted_card
from board.contracts.observability import compute_observability
import helpers as H

GEN2 = Path(__file__).resolve().parents[1]


def _facts():
    return {"contains_intent_contradiction": False, "required_outcome_count": 2,
            "has_dependency": True, "has_external_side_effect": True,
            "has_true_gate_candidate": True, "requires_research": True,
            "cross_session_expected": False, "owner_explicit_board": True,
            "owner_opt_out": False, "has_durable_artifact": True}


def _run_full_board(tmp_path):
    store = EventStore(tmp_path / "events.jsonl")
    cards = [
        H.card("C-001", write_scope=["artifacts/a.json"]),
        H.card("C-002", depends_on=["C-001"], write_scope=["artifacts/b.json"],
               action_classes=["external_publication"]),
    ]
    draft = H.compile_board(cards, board_id="B-E2E", facts=_facts())
    bid = H.board_events(store, draft, scope="FORMAL", accepted=True)
    by_id = {c["card_id"]: c for c in draft["cards"]}
    gate_card = next(c for c in draft["cards"] if c["card_type"] == "TRUE_GATE")
    gid = gate_card["card_id"]
    port = InProcessAesPort(lease_seconds=3600.0)
    cm = ClaimManager(store, port, board_id=bid)
    disp = Dispatcher(store, port, cm, bid, active_cap=2, shadow=False)
    ev = EvidenceService(store, bid)
    rec = Reconciler(store, bid, ev)
    started = []
    # Step 1: only C-001 is ready (gate not accepted, C-002 blocked)
    red = graph.reduce_board(store.events(bid))
    r1 = disp.dispatch_ready(red, formal=True, worker_fn=lambda r: started.append(r["grant_id"]))
    assert r1["dispatch_effect"] == 1
    c1_claim = r1["dispatched"][0]["result"]
    assert c1_claim["claimed"] is True
    store.append(bid, "ATTEMPT_SUBMITTED", "WORKER", "exec-1", {"artifact": "a.json"}, card_id="C-001", scope="FORMAL")
    rr1 = rec.reconcile(by_id["C-001"], H.valid_submission(), attempt_no=1,
                        executor_id="EXEC-1", executor_model="model-a",
                        reconciler_id="REC-1", reconciler_model="model-b", fresh_context=True,
                        calibration_id="CAL-1", calibration_status="CALIBRATED",
                        independence_level="CROSS_MODEL_CALIBRATED", allowed_risk_ceiling="HIGH")
    assert rr1["verdict"] == "ACCEPT" and rr1["erc"]["ok"] is True
    assert graph.reduce_board(store.events(bid))["cards"]["C-001"]["state"] == "ACCEPTED"
    # Step 2: prepare true gate for C-002 (no side effect), owner decides fresh
    ver = SyntheticTestVerifier()
    gsvc = GateService(store, bid, verifier=ver)
    payload = {"recipient": "public-audience", "text": "release note", "version": "v1"}
    prep = gsvc.prepare_gate(gid, "external_publication", payload, {"diff": "initial"})
    assert prep["side_effect"] == 0
    decision = {"gate_id": gid, "gate_version": prep["gate_id"] and 1, "board_id": bid,
                "action_digest": prep["action_digest"], "decision": "ACCEPT",
                "decided_by": "OWNER_PRINCIPAL", "decided_at": "2026-12-29T12:00:00Z",
                "nonce": "E2E-GATE-NONCE",
                "auth_receipt": make_test_auth_receipt(ver, "E2E-GATE-NONCE")}
    gdec = gsvc.decide_gate(decision)
    assert gdec["ok"] is True and gdec["receipt"]["test_only"] is True
    red = graph.reduce_board(store.events(bid))
    assert red["cards"][gid]["state"] == "OWNER_ACCEPTED"
    # Step 3: C-002 now ready; claim + submit + reconcile (high risk needs deterministic oracle + fresh)
    r2 = disp.dispatch_ready(red, formal=True, worker_fn=lambda r: started.append(r["grant_id"]))
    assert r2["dispatch_effect"] == 1
    c2_claim = r2["dispatched"][0]["result"]
    assert c2_claim["claimed"] is True
    store.append(bid, "ATTEMPT_SUBMITTED", "WORKER", "exec-2", {"artifact": "b.json"}, card_id="C-002", scope="FORMAL")
    rr2 = rec.reconcile(by_id["C-002"], H.valid_submission(), attempt_no=1,
                        executor_id="EXEC-2", executor_model="model-a",
                        reconciler_id="REC-2", reconciler_model="model-b", fresh_context=True,
                        calibration_id="CAL-1", calibration_status="CALIBRATED",
                        independence_level="CROSS_MODEL_CALIBRATED", allowed_risk_ceiling="HIGH",
                        gate_decision_receipt=gdec["receipt"])
    assert rr2["verdict"] == "ACCEPT" and rr2["erc"]["ok"] is True
    red = graph.reduce_board(store.events(bid))
    assert red["cards"]["C-002"]["state"] == "ACCEPTED"
    store.append(bid, "BOARD_COMPLETED", "BOARD_REDUCER", "reducer-1",
                 {"all_cards_accepted": True}, scope="FORMAL")
    return store, draft, bid, rr1, rr2, started


def test_ac_20_full_e2e_trace_chain_and_tamper_detection(tmp_path):
    store, draft, bid, rr1, rr2, started = _run_full_board(tmp_path)
    assert len(started) == 2
    assert graph.reduce_board(store.events(bid))["board_state"] == "COMPLETED"
    assert store.verify_chain(bid)["ok"] is True
    evs = store.events(bid)
    for cid, rr in (("C-001", rr1), ("C-002", rr2)):
        tr = trace_accepted_card(evs, cid, expected_subject_digest=rr["subject_digest"])
        assert tr["ok"] is True, tr
        assert tr["chain"]["intent_refs"] and tr["chain"]["research_refs"]
        assert tr["chain"]["oracle_raw"]["ok"] is True
        assert tr["chain"]["erc"]["ok"] is True
    # tamper: remove reconciliation receipt -> trace FAIL
    tampered = []
    for e in evs:
        if e["event_type"] == "RECONCILIATION_ACCEPTED" and e.get("card_id") == "C-001":
            e2 = copy.deepcopy(e)
            e2["payload"]["receipt"] = {}
            tampered.append(e2)
        else:
            tampered.append(e)
    tr_bad = trace_accepted_card(tampered, "C-001")
    assert tr_bad["ok"] is False and tr_bad["code"] == "TRACE_BROKEN"
    # tamper subject digest -> trace FAIL
    tr_bad2 = trace_accepted_card(evs, "C-002", expected_subject_digest="0" * 64)
    assert tr_bad2["ok"] is False and "subject_digest_mismatch" in tr_bad2["missing"]


def test_ac_24_projection_delete_rebuild_backup_restore_cold_restart_replay(tmp_path):
    store, draft, bid, rr1, rr2, _ = _run_full_board(tmp_path)
    evs = store.events(bid)
    proj = projection.build_projection(evs)
    d0 = proj["projection_digest"]
    pfile = tmp_path / "projection.json"
    projection.save_projection(proj, pfile)
    assert projection.verify_projection(evs, pfile)["ok"] is True
    # delete projection and rebuild from ledger -> identical digest
    projection.delete_projection(pfile)
    proj2 = projection.build_projection(store.events(bid))
    assert proj2["projection_digest"] == d0
    # backup -> restore to new isolated directory
    backup = tmp_path / "backup"
    backup.mkdir()
    shutil.copy2(tmp_path / "events.jsonl", backup / "events.jsonl")
    projection.save_projection(proj2, backup / "projection.json")
    restore = tmp_path / "restore"
    restore.mkdir()
    shutil.copy2(backup / "events.jsonl", restore / "events.jsonl")
    shutil.copy2(backup / "projection.json", restore / "projection.json")
    restored_store = EventStore(restore / "events.jsonl")
    assert restored_store.verify_chain(bid)["ok"] is True
    rebuilt = projection.build_projection(restored_store.events(bid))
    assert rebuilt["projection_digest"] == d0
    assert projection.verify_projection(restored_store.events(bid), restore / "projection.json")["ok"] is True
    # replay idempotency: appending same event_id does not duplicate or double-charge
    n_before = len(restored_store.events(bid))
    first_ev = restored_store.events(bid)[0]
    replay = restored_store.append(bid, first_ev["event_type"], first_ev["actor_role"], first_ev["actor_ref"],
                                   first_ev["payload"], card_id=first_ev.get("card_id"),
                                   scope=first_ev["scope"], event_id=first_ev["event_id"])
    assert replay["seq"] == first_ev["seq"] and len(restored_store.events(bid)) == n_before
    # record restore evidence receipt
    receipt = {"receipt_type": "BackupRestoreDrillReceipt/1", "result": "PASS",
               "projection_digest_before": d0, "projection_digest_after": rebuilt["projection_digest"],
               "chain_ok": True, "replay_idempotent": True,
               "dispatch_effect": 0, "claim_ceiling": "TEST_ENV_ONLY"}
    (tmp_path / "restore-drill.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding="utf-8")
    assert receipt["result"] == "PASS"


def test_ac_25_observability_from_events_no_linear_percent(tmp_path):
    store, draft, bid, rr1, rr2, _ = _run_full_board(tmp_path)
    obs = compute_observability(store.events(bid), checker_samples={"false_block_evaluated": 100, "false_block_count": 0})
    assert obs["policy_id"] == "OBSERVABILITY/1"
    assert obs["policy_digest"] == "3b8ed209784cd10b2291b67cd0a0633f893e99cf15f1418efb27d80cf8d57622"
    assert obs["linear_percentage_allowed"] is False
    metrics = obs["metrics"]
    for name in ("owner_touches_total", "owner_touches_per_board", "claim_conflicts", "stale_reclaims",
                 "unknown_effects_open", "false_accepts", "false_blocks", "gate_wait_age"):
        assert name in metrics
        assert metrics[name]["formula"] and metrics[name]["writer"] and metrics[name]["threshold"]
    assert metrics["unknown_effects_open"]["value"] == 0
    assert metrics["owner_touches_total"]["value"] >= 2
    def _keys(obj):
        out = set()
        if isinstance(obj, dict):
            for k, v in obj.items():
                out.add(str(k).lower()); out |= _keys(v)
        elif isinstance(obj, list):
            for v in obj: out |= _keys(v)
        return out
    metric_keys = _keys(metrics)
    assert not ({"percent", "percentage", "progress_percent", "eta"} & metric_keys)
    assert obs["linear_percentage_allowed"] is False
    # no linear % anywhere in board projection/views
    proj = projection.build_projection(store.events(bid))
    assert not ({"percent", "percentage", "progress_percent", "eta", "manual_done"} & _keys(proj))


def test_ac_21_architecture_conformance_no_second_runtime_or_external_engine():
    forbidden_imports = {
        "hermes", "crewai", "langgraph", "temporal", "hatchet", "conductor", "sqlalchemy",
        "requests", "httpx", "aiohttp", "openai", "redis", "pymongo", "kafka", "amqp",
        "sqlite3", "flask", "fastapi", "django", "pydantic",
    }
    board_files = sorted((GEN2 / "board").rglob("*.py"))
    assert board_files
    for p in board_files:
        tree = ast.parse(p.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            mods = []
            if isinstance(node, ast.Import):
                mods = [a.name.split(".")[0] for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                if node.level == 0 and node.module:
                    mods = [node.module.split(".")[0]]
            for m in mods:
                assert m not in forbidden_imports, f"forbidden import {m} in {p}"
    # gen1 read-only boundary exists and points at gen1 (no copy of gen1 sources)
    ga = (GEN2 / "board" / "contracts" / "adapters" / "gen1_adapter.py").read_text(encoding="utf-8")
    assert "read-only" in ga.lower() and "swngenie" in ga
    # no top-level SWNF GENIE_Workspace created outside E12 workspace
    assert not Path(r"C:\Projects\Agent_Workspace\SWNF GENIE_Workspace").exists()
    # claim ceiling labels present
    common = (GEN2 / "board" / "contracts" / "common.py").read_text(encoding="utf-8")
    assert "TEST_ENV_ONLY" in common and "HOST_AUTHENTICITY_VERIFIED = False" in common
    # no second task DB files in gen2 (only jsonl events / json projections under evidence/tmp)
    db_files = [p for p in GEN2.rglob("*.sqlite*") if "__pycache__" not in p.parts]
    assert db_files == []


def test_ac_22_dependency_policy_no_external_control_plane():
    pyproject = (GEN2 / "pyproject.toml").read_text(encoding="utf-8")
    assert re.search(r"dependencies\s*=\s*\[\s*\]", pyproject)
    # main code does not import any external board/workflow product
    for p in list((GEN2 / "board").rglob("*.py")) + list((GEN2 / "cli").rglob("*.py")):
        src = p.read_text(encoding="utf-8")
        for bad in ("import hermes", "from hermes", "kanban_complete", "run_dispatcher"):
            assert bad not in src.lower(), f"{bad} in {p}"
    # policy pack only core six categories, no self-authored domain expansion pack
    pack = gates.load_policy_pack()
    assert pack["core_six_categories"] == ["real_money", "external_publication", "irreversible_change",
                                           "credential_or_permission", "owner_physical_identity",
                                           "scope_budget_expansion"]
    policy_files = sorted(p.name for p in (GEN2 / "policies").glob("*.json"))
    assert policy_files == ["OBSERVABILITY-1.json", "POLICY-DIGESTS.json", "SHADOW-BOARD-1.json",
                            "domain-policy-core6-1.0.0.json"]


def test_ac_23_privacy_boundary_secret_scan(tmp_path):
    patterns = [
        re.compile(r"sk-[A-Za-z0-9]{20,}"), re.compile(r"AKIA[0-9A-Z]{16}"),
        re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"), re.compile(r"ghp_[A-Za-z0-9]{20,}"),
    ]
    for p in list((GEN2 / "board").rglob("*.py")) + list((GEN2 / "cli").rglob("*.py")):
        src = p.read_text(encoding="utf-8")
        for pat in patterns:
            assert not pat.search(src), f"possible secret in {p}"
        assert "urlopen(" not in src and "socket." not in src
        # no env-var bypass for gates/activation
        assert not re.search(r"environ(?:\.get)?\(['\"][^'\"]*(?:GATE|ACTIVATION|S1|S2|ADMIN)[^'\"]*", src, re.I)
    # no telemetry/upload/external publish code
    for p in (GEN2 / "board").rglob("*.py"):
        src = p.read_text(encoding="utf-8").lower()
        for bad in ("telemetry", "sentry", "analytics.track", "requests.post"):
            assert bad not in src
    # output claim ceiling present in projection/view
    stores, draft, bid, *_ = _run_full_board(tmp_path)
    proj = projection.build_projection(stores.events(bid))
    assert proj["claim_ceiling"] == "TEST_ENV_ONLY"


def test_ac_25_final_report_honesty_and_required_ownership_artifacts():
    names = ["README.md", "HANDOFF.md", "EXIT-REPORT.md", "OWNERSHIP-AND-TRUTH.md",
             "INTERFACE-MANIFEST.json", "MERGE-BACK-TRIGGERS.md", "RESIDUALS.tsv",
             "MANIFEST.json", "MANIFEST.sha256", "docs/board/ARCHITECTURE.md"]
    for n in names:
        assert (GEN2 / n).exists(), f"missing deliverable {n}"
    exit_report = (GEN2 / "EXIT-REPORT.md").read_text(encoding="utf-8")
    assert "TEST_ENV_ONLY" in exit_report and "host_authenticity_verified=false" in exit_report
    assert "25/25" in exit_report and "37/37" in exit_report and "0 漏" in exit_report
    assert "UNVERIFIED" in exit_report and "殘餘" in exit_report
    # residual register must not promote unknown/bounded items to PASS
    res_lines = (GEN2 / "RESIDUALS.tsv").read_text(encoding="utf-8").splitlines()
    header = res_lines[0].split("\t")
    idx = header.index("claim_downgrade")
    for ln in res_lines[1:]:
        if not ln.strip():
            continue
        cols = ln.split("\t")
        assert cols[idx].strip().upper() != "PASS"
    # interface manifest hashes match files
    im = json.loads((GEN2 / "INTERFACE-MANIFEST.json").read_text(encoding="utf-8"))
    assert im["manifest_version"] == "1.0.0"
    for relp, h in im["file_hashes"].items():
        assert sha256_file(GEN2 / relp) == h, f"interface manifest hash mismatch {relp}"
    # ownership declaration contains the three required truths and authority order
    own = (GEN2 / "OWNERSHIP-AND-TRUTH.md").read_text(encoding="utf-8")
    assert "帳本歸 AES" in own and "過渡住所" in own and "S1 啟用前" in own
    assert "卡54" in own and "介面增補" in own
    merge = (GEN2 / "MERGE-BACK-TRIGGERS.md").read_text(encoding="utf-8")
    assert "卡54" in merge and "ActivationDecision" in merge and "逐模組併回" in merge
    # manifest internal digest matches its own file list (disk re-check done by tools/build_deliverables.py)
    import hashlib
    mf = json.loads((GEN2 / "MANIFEST.json").read_text(encoding="utf-8"))
    assert mf["file_count"] == len(mf["files"]) and mf["files"]
    exp = hashlib.sha256(json.dumps(mf["files"], ensure_ascii=False, sort_keys=True,
                                    separators=(",", ":")).encode("utf-8")).hexdigest()
    assert mf["manifest_digest"] == exp
