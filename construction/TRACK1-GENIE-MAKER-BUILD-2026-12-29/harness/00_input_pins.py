"""T00: pin read-only inputs (before/after hash snapshot) and write input-pins.json."""

from __future__ import annotations
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import *  # noqa

KEY_INPUTS = [
    ("AES_CURRENT_STATUS", AES / "CURRENT-STATUS.json"),
    ("GEN1_SWNF_HANDOFF", G1 / "HANDOFF.md"),
    ("GEN1_SWNF_EXIT_REPORT", G1 / "EXIT-REPORT.md"),
    ("GEN1_MAKER_HANDOFF", GM1 / "HANDOFF.md"),
    ("GEN1_MEAS_HANDOFF_S3", MEAS / "HANDOFF-S3.md"),
    ("GEN1_MEAS_EXIT_REPORT", MEAS / "EXIT-REPORT.md"),
    ("GEN1_MEAS_EXIT_GATE", MEAS / "receipts" / "EXIT-GATE.json"),
    ("GEN1_MEAS_RESIDUAL_LEDGER", MEAS / "receipts" / "RESIDUAL-LEDGER.json"),
    ("GEN1_MEAS_THRESHOLD_ADJ_TSV", MEAS / "rounds" / "r4" / "re-adjudication" / "threshold-adjudication-track1.tsv"),
    ("GEN1_MEAS_MAKER_ACCUM", MEAS / "maker" / "accumulation.json"),
    ("T3_ACCEPTANCE_CARD", T3 / "ACCEPTANCE-CARD.md"),
    ("T3_HANDOFF", T3 / "HANDOFF.md"),
    ("T3_PACK_DIGEST", T3_BASE / "PACK-DIGEST.json"),
    ("T3_BASELINE_MANIFEST", T3_BASE / "BASELINE-MANIFEST.json"),
    ("T3_VERSION", T3_BASE / "VERSION.json"),
    ("T3_CONCEPT_REGISTRY", T3_BASE / "concept-registry-v1.1.tsv"),
    ("T3_CONFLICTS", T3_BASE / "conflicts-v1.1.tsv"),
    ("T3_ALIASES", T3_BASE / "concept-aliases-v1.1.tsv"),
    ("T3_DRIFT_POLICY", T3 / "drift" / "drift-policy.json"),
    ("T3_DRIFT_FIVE_NUMBERS", T3 / "drift" / "drift-five-numbers.json"),
    ("T3_DRIFT_ENFORCEMENT", T3 / "evidence" / "drift-enforcement.json"),
    ("T3_INTERFACE_TRACK1", T3 / "interfaces" / "TRACK1.md"),
    ("T3_INTERFACE_S3", T3 / "interfaces" / "S3.md"),
    ("T2_SUPPLY_MANIFEST", T2 / "supply-v3" / "SUPPLY-MANIFEST.json"),
    ("T2_SUPPLY_RECEIPT", T2 / "supply-v3" / "SUPPLY-RECEIPT.json"),
    ("T2_ENVELOPE_V3", T2 / "shadow" / "TRACK1-HANDOFF-ENVELOPE-V3.json"),
    ("T2_BACKFLOW_SPEC", T2 / "shadow" / "BACKFLOW-RECEIVER-SPEC.json"),
    ("T2_S3_HANDOFF", T2 / "s3-prep" / "S3-HANDOFF.md"),
    ("T2_CLOSURE_GOAL", T2 / "GOAL.md"),
    ("L13_HANDOFF", L13 / "HANDOFF.md"),
    ("L13_CLOSEOUT", L13 / "CLOSEOUT.md"),
    ("L13_T06_RECEIPT", L13 / "evidence" / "T06" / "T06-TASK-RECEIPT.json"),
    ("L13_T07_RECEIPT", L13 / "evidence" / "T07" / "T07-TASK-RECEIPT.json"),
    ("L13_T6_DECISION", L13 / "evidence" / "T01" / "t6-takeover" / "decision.json"),
    ("L13_T6_TAKEOVER_RECEIPT", L13 / "evidence" / "T01" / "t6-takeover" / "T6-TAKEOVER-RECEIPT.json"),
    ("L13_RESIDUALS_FOUR_COLS", L13 / "evidence" / "T06" / "RESIDUALS-FOUR-COLUMNS.md"),
    ("P1_CLOSEOUT_REPORT", P1 / "CLOSEOUT-REPORT.md"),
    ("P2_GOAL", P2 / "GOAL.md"),
    ("P2_HANDOFF", P2 / "HANDOFF.md"),
    ("SEAT2_MANIFEST", AES / "fleet" / "seat2-claude-code" / "MANIFEST.sha256"),
    ("WO_L3_CHECK", AES / "fleet" / "l1l2-lite" / "dogfood" / "WO-AES-L3-CHECK-001.json"),
    ("GEN1_WO_TRUTH_EVENTS", G1 / "ledger" / "wo-truth-events.json"),
]

def main():
    rows = []
    for name, p in KEY_INPUTS:
        rows.append({
            "name": name, "path": str(p), "exists": p.exists(),
            "bytes": p.stat().st_size if p.exists() else None,
            "sha256": sha256_file(p) if p.exists() else None,
        })
    out = {"schema": "TRACK1-INPUT-PINS/1", "generated_at_utc": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(),
           "claim_ceiling": "TEST_ENV_ONLY", "inputs": rows}
    write_json(TICKET / "evidence" / "input-pins.json", out)
    write_json(TICKET / "evidence" / "read-only-inputs-before.json", out)
    missing = [r["name"] for r in rows if not r["exists"]]
    print(json.dumps({"inputs": len(rows), "missing": missing,
                      "baseline_manifest_sha256": next(r["sha256"] for r in rows if r["name"] == "T3_BASELINE_MANIFEST")}, ensure_ascii=False))

if __name__ == "__main__":
    main()
