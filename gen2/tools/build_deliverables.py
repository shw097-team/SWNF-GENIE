# -*- coding: utf-8 -*-
"""Build INTERFACE-MANIFEST.json, OWNERSHIP-RECONCILIATION.json, MANIFEST.json, MANIFEST.sha256."""
from __future__ import annotations
import datetime, hashlib, json, os
from pathlib import Path

GEN2 = Path(__file__).resolve().parents[1]
SWNF = GEN2.parents[1]
E12 = GEN2.parents[2]
RESEARCH = GEN2.parent / "research" / "2026-12-29_總管看板能力"
GEN1 = GEN2.parent / "gen1"


def sha(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def rel(p: Path) -> str:
    try:
        return str(p.relative_to(GEN2)).replace("\\", "/")
    except ValueError:
        return str(p).replace("\\", "/")


def now():
    return datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def build_interface_manifest() -> dict:
    files = [
        "board/compiler.py", "board/trigger.py", "board/events.py", "board/graph.py",
        "board/projection.py", "board/claim.py", "board/dispatch.py", "board/gates.py",
        "board/reconcile.py", "board/view.py", "board/shadow.py", "board/activation.py",
        "board/contracts/common.py", "board/contracts/models.py", "board/contracts/baseline.py",
        "board/contracts/observability.py", "board/contracts/schema_validate.py",
        "board/contracts/adapters/gen1_adapter.py", "board/contracts/adapters/aes_adapter.py",
        "board/schema/card_contract.schema.json", "board/schema/board_manifest.schema.json",
        "board/schema/board_event.schema.json", "board/schema/gate_decision.schema.json",
        "board/schema/gate_prepared.schema.json", "board/schema/evidence_binding.schema.json",
        "board/schema/reconciliation_receipt.schema.json", "board/schema/research_bundle.schema.json",
        "board/schema/activation_decision.schema.json", "board/schema/nine_dim_baseline.schema.json",
        "cli/board_cli.py", "policies/SHADOW-BOARD-1.json", "policies/OBSERVABILITY-1.json",
        "policies/domain-policy-core6-1.0.0.json", "policies/POLICY-DIGESTS.json",
    ]
    file_hashes = {f: sha(GEN2 / f) for f in files}
    boundaries = [
        {"id": "board_compiler_input_v1", "version": "1.0.0", "kind": "input_contract",
         "entry": "board.compiler:BoardCompiler.compile(request, facts, research_bundles, draft_spec) -> BoardDraft|STRUCTURED_RETURN|NO_BOARD|BLOCKED|UNKNOWN_RISK_BLOCKED",
         "inputs": ["request{request_id,raw_intent,non_goals}", "facts{BoardTriggerFacts}",
                    "research_bundles[ResearchBundle]", "draft_spec{board_id,cards,manifest,shadow_criteria,baseline_receipt}"],
         "outputs": ["board_digest", "status", "manifest", "cards", "audit", "dispatch_count=0"],
         "files": ["board/compiler.py", "board/contracts/models.py", "board/schema/card_contract.schema.json"]},
        {"id": "nine_dim_baseline_check_contract_v1", "version": "1.0.0", "kind": "gate_contract",
         "policy_source": "2026-12-29",
         "contract": "Nine-dimension baseline receipt (R1..R9) must be PASS with anchors/verdict before compile; missing -> STRUCTURED_RETURN, zero dispatch, only missing dimensions listed",
         "entry": "board.contracts.baseline:validate_baseline, structured_return_slip",
         "files": ["board/contracts/baseline.py", "board/schema/nine_dim_baseline.schema.json"]},
        {"id": "card_contract_v1", "version": "v1", "kind": "schema",
         "entry": "board.contracts.models:validate_card_contract, compute_contract_digest",
         "forbidden_fields": ["status"],
         "files": ["board/schema/card_contract.schema.json", "board/contracts/models.py"]},
        {"id": "board_event_v1", "version": "1.0.0", "kind": "event_envelope",
         "entry": "board.events:EventStore.append",
         "envelope": ["event_id", "board_id", "seq", "event_type", "occurred_at", "actor_role",
                      "actor_ref", "card_id?", "payload", "prev_event_digest", "event_digest", "scope"],
         "event_types_file": "board/contracts/models.py:EVENT_TYPES",
         "files": ["board/events.py", "board/schema/board_event.schema.json", "board/contracts/models.py"]},
        {"id": "gate_decision_v1", "version": "1.0.0", "kind": "auth_contract",
         "entry": "board.gates:GateService.prepare_gate / GateService.decide_gate / GateService.decide_addendum / GateService.decide_addendum_action",
         "fields": ["gate_id", "gate_version", "board_id", "action_digest", "decision", "decided_by",
                    "decided_at", "nonce", "auth_receipt"],
         "fail_closed": "Default FailClosedVerifier; synthetic principals TEST_ONLY only; payload-bound digest; single-use nonce",
         "files": ["board/gates.py", "board/schema/gate_decision.schema.json", "board/schema/gate_prepared.schema.json"]},
        {"id": "aes_reconcile_format_v1", "version": "AES-RECONCILE/1", "kind": "ledger_reconcile_format",
         "entry": "board.contracts.adapters.aes_adapter:aes_reconcile_record, aes_mapping, bdu_id",
         "fields": ["schema", "scope", "board_id", "card_id", "dispatch_unit_id", "lease_id",
                    "fencing_token", "epoch", "effect_id", "idempotency_key", "action_digest", "status", "receipt_ref"],
         "bdu_mapping": "dispatch_unit_id=BDU-<H(board_id|card_id|contract_digest|attempt_no)[:24]>; mission=dispatch_unit; plan=PLAN-<H>; activation=ACT-<H>; task_id=card_id; lane=LANE-<H>[:20]",
         "files": ["board/contracts/adapters/aes_adapter.py"]},
        {"id": "gen1_adapter_boundary_v1", "version": "1.0.0", "kind": "read_only_adapter_boundary",
         "entry": "board.contracts.adapters.gen1_adapter:gen1_available, pave_evaluate_erc, IoelJournal, validate_worker_payload, spfr_project_readonly",
         "read_only": True,
         "files": ["board/contracts/adapters/gen1_adapter.py"]},
        {"id": "maker_call_entry_v1", "version": "1.0.0", "kind": "call_entry",
         "entries": ["board.compiler:BoardCompiler.compile", "board.shadow:ShadowRunner.run_once",
                     "board.view:build_board_view", "cli.board_cli:main"],
         "files": ["board/compiler.py", "board/shadow.py", "board/view.py", "cli/board_cli.py"]},
        {"id": "reconciliation_receipt_v1", "version": "1.0.0", "kind": "acceptance_receipt",
         "entry": "board.reconcile:Reconciler.reconcile, trace_accepted_card",
         "files": ["board/reconcile.py", "board/schema/reconciliation_receipt.schema.json"]},
        {"id": "evidence_binding_v1", "version": "1.0.0", "kind": "evidence_contract",
         "entry": "board.gates:EvidenceService.bind_evidence / check_freshness / invalidate / watch_versions",
         "files": ["board/gates.py", "board/schema/evidence_binding.schema.json"]},
        {"id": "activation_decision_v1", "version": "1.0.0", "kind": "owner_policy_gate",
         "entry": "board.activation:StageController.request_activation, ActivationEvaluator",
         "pin": {"policy_id": "SHADOW-BOARD/1", "sha256": "9299043802c3637811d462027018b72c33f53d1bbc86b17fd685625cd991fdc6"},
         "files": ["board/activation.py", "board/schema/activation_decision.schema.json"]},
    ]
    pins = {
        "bundle_digest": "bf005deefac202dd11465494bd6524487bac6c0a4ffea5a2a0435f3f28335067",
        "content_digest": "c882ba9a5c2aa7f714434cbf5bf0b413ed260adba42e8b9f1f9538679af0b1f2",
        "SHADOW-BOARD-1.json": "9299043802c3637811d462027018b72c33f53d1bbc86b17fd685625cd991fdc6",
        "OBSERVABILITY-1.json": "3b8ed209784cd10b2291b67cd0a0633f893e99cf15f1418efb27d80cf8d57622",
        "TRACEABILITY-MATRIX.tsv": "3ee04a854e586bb67074cf0595b411d0a71e1f3943dd43b187fbf5ef601f2ab2",
        "ACCEPTANCE-MATRIX.tsv": "c4c12da0be00dbfeb84174496c5c08ef36f51b2552cd4ec442788b45d98e62bf",
    }
    manifest = {
        "manifest_type": "INTERFACE-CONTRACT-MANIFEST/1",
        "manifest_version": "1.0.0",
        "product": "GENIE family L2 slice - General Manager Board Kernel (AMBP v1.0)",
        "created_date": "2026-12-29",
        "claim_ceiling": "TEST_ENV_ONLY",
        "host_authenticity_verified": False,
        "frozen_boundary_rule": "Boundaries listed here are frozen for consumers (card54 MAKER expansion may consume or formally replace+migrate). Internal implementation may evolve without manifest version bump while schemas/entry signatures remain compatible; any breaking boundary change requires new manifest version + migration note.",
        "policy_source_date": "2026-12-29",
        "pins": pins,
        "frozen_boundaries": boundaries,
        "file_hashes": file_hashes,
    }
    out = GEN2 / "INTERFACE-MANIFEST.json"
    out.write_text(json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
    return manifest


def build_ownership_reconciliation(interface_manifest_path: Path) -> dict:
    entries = [
        ("ownership_and_truth", GEN2 / "OWNERSHIP-AND-TRUTH.md"),
        ("interface_contract_manifest", interface_manifest_path),
        ("merge_back_triggers", GEN2 / "MERGE-BACK-TRIGGERS.md"),
        ("exit_report", GEN2 / "EXIT-REPORT.md"),
        ("ambp_v1_0", RESEARCH / "02_總管看板能力_AMBP_v1.0.md"),
        ("bundle_json", RESEARCH / "bundle" / "bundle.json"),
        ("bundle_dag", RESEARCH / "bundle" / "dag.tsv"),
        ("shadow_policy", RESEARCH / "policies" / "SHADOW-BOARD-1.json"),
        ("observability_policy", RESEARCH / "policies" / "OBSERVABILITY-1.json"),
        ("traceability_matrix", RESEARCH / "TRACEABILITY-MATRIX.tsv"),
        ("acceptance_matrix", RESEARCH / "ACCEPTANCE-MATRIX.tsv"),
        ("gen1_handoff_readonly", GEN1 / "HANDOFF.md"),
        ("gen1_module_contract_readonly", GEN1 / "MODULE-CONTRACT.md"),
        ("local_domain_policy_pack", GEN2 / "policies" / "domain-policy-core6-1.0.0.json"),
    ]
    rows = []
    ok = True
    for role, p in entries:
        exists = p.exists()
        digest = sha(p) if exists else None
        rows.append({"role": role, "path": str(p), "exists": exists, "sha256": digest})
        if not exists:
            ok = False
    out = {
        "receipt_type": "OWNERSHIP-RECONCILIATION/1",
        "generated_at": now(),
        "claim_ceiling": "TEST_ENV_ONLY",
        "host_authenticity_verified": False,
        "declaration": "GENIE family L2 slice; ledger belongs to AES; gen2 is transitional residence not second truth; before S1 activation board event log is sole truth; shadow reconciles and reports disagreements only",
        "files": rows,
        "result": "PASS" if ok else "FAIL",
    }
    p = GEN2 / "evidence" / "board" / "manifest" / "OWNERSHIP-RECONCILIATION.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(out, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
    return out


def build_manifest() -> dict:
    files = []
    total = 0
    skip_names = {"MANIFEST.json", "MANIFEST.sha256"}
    for p in sorted(GEN2.rglob("*")):
        if not p.is_file():
            continue
        parts = set(p.parts)
        if "__pycache__" in parts or ".pytest_cache" in parts or p.suffix == ".pyc":
            continue
        if p.name in skip_names:
            continue
        size = p.stat().st_size
        total += size
        files.append({"path": rel(p), "bytes": size, "sha256": sha(p)})
    body = {
        "manifest_type": "GEN2-DELIVERY-MANIFEST/1",
        "generated_at": now(),
        "root": str(GEN2),
        "claim_ceiling": "TEST_ENV_ONLY",
        "host_authenticity_verified": False,
        "pins": {
            "bundle_digest": "bf005deefac202dd11465494bd6524487bac6c0a4ffea5a2a0435f3f28335067",
            "content_digest": "c882ba9a5c2aa7f714434cbf5bf0b413ed260adba42e8b9f1f9538679af0b1f2",
            "SHADOW-BOARD-1.json": "9299043802c3637811d462027018b72c33f53d1bbc86b17fd685625cd991fdc6",
            "OBSERVABILITY-1.json": "3b8ed209784cd10b2291b67cd0a0633f893e99cf15f1418efb27d80cf8d57622",
            "TRACEABILITY-MATRIX.tsv": "3ee04a854e586bb67074cf0595b411d0a71e1f3943dd43b187fbf5ef601f2ab2",
            "ACCEPTANCE-MATRIX.tsv": "c4c12da0be00dbfeb84174496c5c08ef36f51b2552cd4ec442788b45d98e62bf",
        },
        "file_count": len(files),
        "total_bytes": total,
        "files": files,
    }
    digest = sha(GEN2 / "INTERFACE-MANIFEST.json") if (GEN2 / "INTERFACE-MANIFEST.json").exists() else None
    body["interface_manifest_sha256"] = digest
    body["manifest_digest"] = hashlib.sha256(
        json.dumps(files, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
    out = GEN2 / "MANIFEST.json"
    out.write_text(json.dumps(body, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
    (GEN2 / "MANIFEST.sha256").write_text(sha(out) + "  MANIFEST.json\n", encoding="utf-8")
    return body


def main() -> int:
    im = build_interface_manifest()
    own = build_ownership_reconciliation(GEN2 / "INTERFACE-MANIFEST.json")
    mf = build_manifest()
    print(json.dumps({
        "interface_manifest_version": im["manifest_version"],
        "interface_manifest_sha256": sha(GEN2 / "INTERFACE-MANIFEST.json"),
        "ownership_reconciliation_result": own["result"],
        "manifest_file_count": mf["file_count"],
        "manifest_digest": mf["manifest_digest"],
    }, ensure_ascii=False))
    return 0 if own["result"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
