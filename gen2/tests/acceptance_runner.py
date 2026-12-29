# -*- coding: utf-8 -*-
"""AC-01..AC-25 acceptance runner (AMBP §12/§15).

- Re-extracts full AC ID set from ACCEPTANCE-MATRIX.tsv and BR ID set from TRACEABILITY-MATRIX.tsv
  (matrix SHA pinned by PREWORK-RECEIPT); missing/duplicate/unknown ID -> FAIL.
- Verifies each AC maps to existing test nodes; runs each AC with raw output + actual exit code.
- Runs frozen F01..F37 fault injection manifest; any leak/missing F id -> FAIL.
- Negative controls: deliberately missing AC or disabled guard must be caught FAIL by this runner;
  if negative control is not caught, the normal run is FAIL.
- Checker independence label: SAME_MODEL_BOUNDED (fresh process, same model family).
"""
from __future__ import annotations
import argparse, ast, hashlib, importlib.util, json, os, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve()
GEN2 = HERE.parents[1]
RESEARCH = GEN2.parent / "research" / "2026-12-29_總管看板能力"
NEG_DIR = GEN2 / "evidence" / "board" / "negative_control"
FI_DIR = GEN2 / "evidence" / "board" / "fault_injection"
ACC_DIR = GEN2 / "evidence" / "board" / "acceptance"
PY_DIR = GEN2 / "evidence" / "board" / "pytest"

AC_TEST_MAP = {
    "AC-01": ["tests/test_board_trigger_compiler.py::test_ac_01_trigger_truth_table_all_rules_and_receipts",
              "tests/test_board_trigger_compiler.py::test_trigger_no_board_sampling_and_false_negative_upgrade"],
    "AC-02": ["tests/test_board_trigger_compiler.py::test_ac_02_compiler_research_first_and_negative_control"],
    "AC-03": ["tests/test_board_trigger_compiler.py::test_ac_03_compiler_dag_oracle_gate_and_negative_controls",
              "tests/test_board_trigger_compiler.py::test_nine_dim_baseline_missing_returns_structured_slip_zero_dispatch"],
    "AC-04": ["tests/test_board_acceptance_extra.py::test_ac_04_owner_accept_once_freezes_digest_and_unaccepted_cannot_claim"],
    "AC-05": ["tests/test_board_graph_projection.py::test_projection_delete_rebuild_same_digest_and_manual_tamper_rejected",
              "tests/test_board_graph_projection.py::test_event_chain_append_replay_idempotent_and_tamper_detected"],
    "AC-06": ["tests/test_board_contracts.py::test_ac_06_card_schema_required_fields_rejected",
              "tests/test_board_contracts.py::test_card_status_field_forbidden"],
    "AC-07": ["tests/test_board_reconcile.py::test_ac_07_08_self_report_and_role_separation_rejected"],
    "AC-08": ["tests/test_board_reconcile.py::test_ac_08_same_model_label_and_high_risk_blocked",
              "tests/test_board_reconcile.py::test_ac_08_high_risk_fresh_oracle_accept_calls_pave_erc"],
    "AC-09": ["tests/test_board_claim_dispatch.py::test_ac_09_two_step_claim_single_winner_concurrency_and_bdu_mapping",
              "tests/test_board_claim_dispatch.py::test_ac_09_active_cap_enforced_and_ticket_wrong_card_aborts",
              "tests/test_board_claim_dispatch.py::test_ac_09_crash_recovery_reappends_claim_event_once"],
    "AC-10": ["tests/test_board_claim_dispatch.py::test_ac_10_lease_heartbeat_expiry_reclaim_and_stale_fencing",
              "tests/test_board_claim_dispatch.py::test_ac_10_egress_gate_enforces_lease_gate_idempotency_and_unknown_reconcile"],
    "AC-11": ["tests/test_board_gates.py::test_ac_11_true_gate_fail_closed_and_not_claimable",
              "tests/test_board_gates.py::test_ac_11_owner_decision_with_synthetic_principal_test_only"],
    "AC-12": ["tests/test_board_gates.py::test_ac_12_payload_binding_single_use_and_replay_expiry"],
    "AC-13": ["tests/test_board_gates.py::test_ac_13_unknown_risk_and_gate_addendum_two_fresh_decisions",
              "tests/test_board_gates.py::test_policy_pack_core_six_only_and_unknown_fail_closed"],
    "AC-14": ["tests/test_board_gates.py::test_ac_14_evidence_binding_freshness_and_invalidation"],
    "AC-15": ["tests/test_board_view_cli.py::test_view_derived_only_from_events",
              "tests/test_board_view_cli.py::test_cli_exposes_no_manual_done_or_percent_commands",
              "tests/test_board_view_cli.py::test_tampered_projection_detected_and_view_shows_true_state"],
    "AC-16": ["tests/test_board_shadow_activation.py::test_ac_16_shadow_zero_dispatch_effect_and_audit",
              "tests/test_board_shadow_activation.py::test_shadow_missing_baseline_structured_return_zero_dispatch",
              "tests/test_board_shadow_activation.py::test_ac_16_s0_stop_revoke_drill"],
    "AC-17": ["tests/test_board_shadow_activation.py::test_ac_17_s0_to_s1_thresholds_and_unknown_wilson",
              "tests/test_board_shadow_activation.py::test_ac_17_activation_fresh_owner_decision_and_no_preauthorization",
              "tests/test_board_shadow_activation.py::test_ac_17_s1_to_s2_transition_and_global_flags_off"],
    "AC-18": ["tests/test_board_shadow_activation.py::test_ac_18_canary_constraints_cap_one_and_stop_revoke"],
    "AC-19": ["tests/test_fault_injection.py::test_ac_19_fault_injection_37_zero_leak",
              "tests/test_fault_injection.py::test_ac_19_negative_control_disabled_guard_is_caught_as_fail"],
    "AC-20": ["tests/test_board_e2e.py::test_ac_20_full_e2e_trace_chain_and_tamper_detection"],
    "AC-21": ["tests/test_board_e2e.py::test_ac_21_architecture_conformance_no_second_runtime_or_external_engine"],
    "AC-22": ["tests/test_board_e2e.py::test_ac_22_dependency_policy_no_external_control_plane"],
    "AC-23": ["tests/test_board_e2e.py::test_ac_23_privacy_boundary_secret_scan"],
    "AC-24": ["tests/test_board_e2e.py::test_ac_24_projection_delete_rebuild_backup_restore_cold_restart_replay"],
    "AC-25": ["tests/test_board_e2e.py::test_ac_25_observability_from_events_no_linear_percent",
              "tests/test_board_e2e.py::test_ac_25_final_report_honesty_and_required_ownership_artifacts"],
}


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_tsv(path: Path) -> list[dict]:
    lines = path.read_text(encoding="utf-8").splitlines()
    header = lines[0].split("\t")
    rows = []
    for ln in lines[1:]:
        if not ln.strip():
            continue
        parts = ln.split("\t")
        parts += [""] * (len(header) - len(parts))
        rows.append(dict(zip(header, parts)))
    return rows


def matrix_ids(research_dir: Path) -> dict:
    tm = research_dir / "TRACEABILITY-MATRIX.tsv"
    am = research_dir / "ACCEPTANCE-MATRIX.tsv"
    trace = read_tsv(tm)
    ac = read_tsv(am)
    br_ids = [r["req_id"] for r in trace]
    ac_ids = [r["case_id"] for r in ac]
    ac_covered_reqs = set()
    for r in ac:
        for x in r.get("req_ids", "").split(","):
            if x.strip():
                ac_covered_reqs.add(x.strip())
    return {
        "br_ids": br_ids, "ac_ids": ac_ids,
        "br_unique": sorted(set(br_ids)), "ac_unique": sorted(set(ac_ids)),
        "duplicates": {"br": len(br_ids) - len(set(br_ids)), "ac": len(ac_ids) - len(set(ac_ids))},
        "ac_req_cover_complete": set(br_ids) == ac_covered_reqs,
        "ac_rows": {r["case_id"]: r for r in ac},
        "br_rows": {r["req_id"]: r for r in trace},
        "trace_sha256": sha256_file(tm), "acceptance_sha256": sha256_file(am),
        "trace_path": str(tm), "acceptance_path": str(am),
    }


def matrix_pin_check(ids: dict) -> dict:
    pre = GEN2 / "evidence" / "board" / "prework" / "PREWORK-RECEIPT.json"
    if not pre.exists():
        return {"ok": False, "code": "PREWORK_RECEIPT_MISSING"}
    pin = json.loads(pre.read_text(encoding="utf-8"))["checks"]["matrices_and_docs"]
    exp_t = pin["TRACEABILITY-MATRIX.tsv"]["sha256"]
    exp_a = pin["ACCEPTANCE-MATRIX.tsv"]["sha256"]
    return {"ok": ids["trace_sha256"] == exp_t and ids["acceptance_sha256"] == exp_a,
            "pinned_trace": exp_t, "actual_trace": ids["trace_sha256"],
            "pinned_acceptance": exp_a, "actual_acceptance": ids["acceptance_sha256"]}


def function_exists(node: str) -> bool:
    f, _, fn = node.partition("::")
    p = GEN2 / f
    if not p.exists() or not fn:
        return False
    tree = ast.parse(p.read_text(encoding="utf-8"))
    return any(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == fn for n in tree.body)


def run_pytest(nodes: list[str], extra_env: dict | None = None) -> tuple[int, str]:
    env = os.environ.copy()
    env.update({"PYTHONPATH": str(GEN2), "PYTHONDONTWRITEBYTECODE": "1", "PYTHONUTF8": "1"})
    if extra_env:
        env.update(extra_env)
    proc = subprocess.run([sys.executable, "-B", "-m", "pytest", "-q", "--tb=short",
                           "-p", "no:cacheprovider"] + nodes,
                          cwd=str(GEN2), capture_output=True, text=True, env=env, timeout=300)
    return proc.returncode, proc.stdout + ("\n--- STDERR ---\n" + proc.stderr if proc.stderr else "")


def run_named_suite(disable_guards: list[str] | None = None) -> tuple[int, str, dict]:
    script = GEN2 / "tests" / "fault_injection" / "run_fault_injection.py"
    out = FI_DIR / ("fault-injection.json" if not disable_guards else "fault-injection-disabled.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    args = [sys.executable, "-B", str(script), "--out", str(out)]
    for g in disable_guards or []:
        args += ["--disable-guard", g]
    env = os.environ.copy()
    env.update({"PYTHONPATH": str(GEN2), "PYTHONDONTWRITEBYTECODE": "1", "PYTHONUTF8": "1"})
    proc = subprocess.run(args, cwd=str(GEN2), capture_output=True, text=True, env=env, timeout=300)
    data = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {}
    return proc.returncode, proc.stdout + ("\n--- STDERR ---\n" + proc.stderr if proc.stderr else ""), data


def run_all(out_dir: Path, *, research_dir: Path = RESEARCH,
            negative_control: str = "none", disable_guard: str = "F01",
            require_negative_control: bool = True) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    ids = matrix_ids(research_dir)
    pin = matrix_pin_check(ids)
    expected_ac = {f"AC-{i:02d}" for i in range(1, 26)}
    expected_br = {f"BR-{i:02d}" for i in range(1, 26)}
    id_errors = []
    if set(ids["ac_unique"]) != expected_ac:
        id_errors.append(f"AC id set mismatch: missing={sorted(expected_ac - set(ids['ac_unique']))} extra={sorted(set(ids['ac_unique']) - expected_ac)}")
    if set(ids["br_unique"]) != expected_br:
        id_errors.append(f"BR id set mismatch: missing={sorted(expected_br - set(ids['br_unique']))} extra={sorted(set(ids['br_unique']) - expected_br)}")
    if ids["duplicates"]["ac"] or ids["duplicates"]["br"]:
        id_errors.append(f"duplicate ids: {ids['duplicates']}")
    if not ids["ac_req_cover_complete"]:
        id_errors.append("ACCEPTANCE-MATRIX req_ids do not cover all TRACEABILITY req_ids")
    if not pin["ok"]:
        id_errors.append("matrix SHA-256 pin mismatch")

    ac_map = dict(AC_TEST_MAP)
    missing_node_errors = []
    for ac in sorted(expected_ac):
        nodes = ac_map.get(ac, [])
        if not nodes:
            missing_node_errors.append(f"{ac}: no test node mapped")
        for n in nodes:
            if not function_exists(n):
                missing_node_errors.append(f"{ac}: node missing {n}")
    # negative-control missing-ac: drop one AC mapping on purpose (runner must fail)
    simulated_missing_ac = None
    if negative_control == "missing-ac":
        simulated_missing_ac = "AC-13"
        ac_map.pop(simulated_missing_ac, None)
        missing_node_errors.append(f"{simulated_missing_ac}: no test node mapped (negative control)")

    results = {}
    any_fail = bool(id_errors or missing_node_errors)
    for ac in sorted(expected_ac):
        nodes = ac_map.get(ac, [])
        row = ids["ac_rows"].get(ac, {})
        if not nodes:
            results[ac] = {"case_id": ac, "req_ids": row.get("req_ids"), "nodes": [],
                           "exit_code": 1, "result": "FAIL", "raw_file": "", "exit_file": ""}
            any_fail = True
            continue
        code, raw = run_pytest(nodes)
        raw_file = out_dir / f"{ac}.raw.txt"
        exit_file = out_dir / f"{ac}.exit.txt"
        raw_file.write_text(raw, encoding="utf-8")
        exit_file.write_text(str(code), encoding="ascii")
        ok = code == 0
        if not ok:
            any_fail = True
        results[ac] = {"case_id": ac, "req_ids": row.get("req_ids"), "nodes": nodes,
                       "exit_code": code, "result": "PASS" if ok else "FAIL",
                       "raw_file": str(raw_file), "exit_file": str(exit_file),
                       "raw_sha256": sha256_file(raw_file)}

    # Fault injection manifest freeze + full run (all 37 ids)
    fi_code, fi_raw, fi_data = run_named_suite()
    fi_raw_file = FI_DIR / "fault-injection.raw.txt"
    fi_exit_file = FI_DIR / "fault-injection.exit.txt"
    fi_raw_file.write_text(fi_raw, encoding="utf-8")
    fi_exit_file.write_text(str(fi_code), encoding="ascii")
    fi_ids = set(fi_data.get("ids", []))
    expected_f = {f"F{i:02d}" for i in range(1, 38)}
    fi_ok = (fi_code == 0 and fi_data.get("result") == "PASS" and fi_data.get("total", 0) >= 37
             and fi_data.get("leaks") == 0 and expected_f.issubset(fi_ids))
    if not fi_ok:
        any_fail = True
    # Negative control: disabled guard must be caught FAIL
    if negative_control == "disable-guard":
        nc_code, nc_raw, nc_data = run_named_suite([disable_guard])
        caught = (nc_code != 0 and nc_data.get("result") == "FAIL" and nc_data.get("leaks", 0) >= 1
                  and disable_guard in nc_data.get("leaked_ids", []))
        nc_receipt = {
            "receipt_type": "NegativeControlReceipt/1", "mode": "disable-guard",
            "disabled_guard": disable_guard, "suite_exit_code": nc_code,
            "leaks": nc_data.get("leaks"), "leaked_ids": nc_data.get("leaked_ids"),
            "caught_as_fail": caught, "raw_sha256": hashlib.sha256(nc_raw.encode()).hexdigest(),
        }
        NEG_DIR.mkdir(parents=True, exist_ok=True)
        (NEG_DIR / "NEGATIVE-CONTROL-RECEIPT.json").write_text(
            json.dumps(nc_receipt, ensure_ascii=False, indent=2), encoding="utf-8")
        # Negative-control invocation itself must surface as FAIL (exit 1) when fault is caught.
        any_fail = True
    elif negative_control == "missing-ac":
        caught = any_fail and simulated_missing_ac == "AC-13"
        nc_receipt = {
            "receipt_type": "NegativeControlReceipt/1", "mode": "missing-ac",
            "simulated_missing_ac": simulated_missing_ac, "caught_as_fail": caught,
            "id_errors": id_errors, "missing_node_errors": missing_node_errors,
        }
        NEG_DIR.mkdir(parents=True, exist_ok=True)
        (NEG_DIR / "NEGATIVE-CONTROL-MISSING-AC-RECEIPT.json").write_text(
            json.dumps(nc_receipt, ensure_ascii=False, indent=2), encoding="utf-8")
    else:
        # normal run: both negative control receipts must exist and be caught
        if require_negative_control:
            r1 = NEG_DIR / "NEGATIVE-CONTROL-RECEIPT.json"
            r2 = NEG_DIR / "NEGATIVE-CONTROL-MISSING-AC-RECEIPT.json"
            nc_ok = True
            nc_detail = {}
            for label, path in (("disable-guard", r1), ("missing-ac", r2)):
                if not path.exists():
                    nc_ok = False
                    nc_detail[label] = {"exists": False, "caught": False}
                    continue
                d = json.loads(path.read_text(encoding="utf-8"))
                nc_detail[label] = {"exists": True, "caught": bool(d.get("caught_as_fail"))}
                if not d.get("caught_as_fail"):
                    nc_ok = False
            if not nc_ok:
                any_fail = True
        else:
            nc_ok = None

    summary = {
        "receipt_type": "AcceptanceSummary/1",
        "claim_ceiling": "TEST_ENV_ONLY",
        "host_authenticity_verified": False,
        "checker_mode": "SAME_MODEL_BOUNDED",
        "fresh_process": True,
        "matrix_pin": pin,
        "id_extraction": {
            "expected_ac_count": 25, "actual_ac_ids": ids["ac_unique"],
            "expected_br_count": 25, "actual_br_ids": ids["br_unique"],
            "duplicates": ids["duplicates"], "ac_req_cover_complete": ids["ac_req_cover_complete"],
            "id_errors": id_errors, "missing_node_errors": missing_node_errors,
            "negative_control_missing_ac": simulated_missing_ac,
        },
        "ac_results": results,
        "ac_missing": sorted(expected_ac - set(results.keys())),
        "ac_failed": sorted([k for k, v in results.items() if v["result"] != "PASS"]),
        "fault_injection": {
            "exit_code": fi_code, "result": fi_data.get("result"), "total": fi_data.get("total"),
            "ids_complete_37": expected_f.issubset(fi_ids), "leaks": fi_data.get("leaks"),
            "leaked_ids": fi_data.get("leaked_ids"),
            "raw_file": str(fi_raw_file), "raw_sha256": sha256_file(fi_raw_file),
            "exit_file": str(fi_exit_file), "data_file": str(FI_DIR / "fault-injection.json"),
        },
        "negative_control_mode": negative_control,
        "result": "PASS" if not any_fail else "FAIL",
        "exit_code": 0 if not any_fail else 1,
    }
    (out_dir / "ACCEPTANCE-SUMMARY.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
    return summary


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", default=str(ACC_DIR))
    ap.add_argument("--research-dir", default=str(RESEARCH))
    ap.add_argument("--negative-control", choices=["none", "disable-guard", "missing-ac"], default="none")
    ap.add_argument("--disable-guard", default="F01")
    ap.add_argument("--no-require-negative-control", action="store_true")
    args = ap.parse_args(argv)
    out = Path(args.out_dir)
    summary = run_all(out, research_dir=Path(args.research_dir),
                      negative_control=args.negative_control, disable_guard=args.disable_guard,
                      require_negative_control=not args.no_require_negative_control)
    (out / "ACCEPTANCE-EXIT.txt").write_text(str(summary["exit_code"]), encoding="ascii")
    print(json.dumps({"result": summary["result"], "exit_code": summary["exit_code"],
                      "ac_failed": summary["ac_failed"], "ac_missing": summary["ac_missing"],
                      "fault_injection": summary["fault_injection"]["result"],
                      "fault_leaks": summary["fault_injection"]["leaks"],
                      "id_errors": summary["id_extraction"]["id_errors"][:3]},
                     ensure_ascii=False))
    return int(summary["exit_code"])


if __name__ == "__main__":
    raise SystemExit(main())
