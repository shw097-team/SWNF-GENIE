"""T3BA-02b: integrate independent review findings into activation verdict v2 and residual/queue ledgers."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from common import (
    CLAIM, ROOT, read_json, read_tsv, sha256_file, ts_utc,
    with_digest, write_json, write_text, write_tsv,
)

ACT = ROOT / "evidence" / "activation-reconcile"
RES = ROOT / "evidence" / "residuals"
WO = ROOT / "evidence" / "workorders"


def digest_or_none(p: Path):
    return sha256_file(p) if p.exists() else None


def file_sha(p: Path) -> str | None:
    return ("sha256:" + sha256_file(p)) if p.exists() else None


def main() -> int:
    v1_path = ACT / "activation-item-verdicts.json"
    v1_copy = ACT / "activation-item-verdicts-v1.json"
    if not v1_copy.exists():
        shutil.copyfile(v1_path, v1_copy)
    v1 = read_json(v1_copy)
    agent = read_json(ACT / "agent-activation-audit.json")
    second = read_json(ACT / "conflict-round2-second-check.json")
    fn = read_json(ACT / "false-negative-deep-review.json")
    cf = read_json(ACT / "conflict-round2-deep-review.json")
    cite = read_json(ACT / "citation-gate-rerun.json")
    drift = read_json(ACT / "drift-five-recompute.json")
    truth = read_json(ROOT / "evidence" / "truth-layer-audit" / "306-source-anchor-audit.json")

    # Summarize independent reviewer findings.
    bf = agent.get("blocking_findings", [])
    second_summary = {
        "n": second.get("n"),
        "conflict_count": second.get("conflict_count"),
        "no_conflict_count": second.get("no_conflict_count"),
        "template_only_adequate": (second.get("template_only_assessment") or {}).get("adequate"),
        "blocking_findings_count": len(second.get("blocking_findings", [])),
        "blocking_findings": second.get("blocking_findings", []),
    }
    # Extract specific reviewer numbers from agent activation audit evidence strings.
    agent_item_by_key = {str(it.get("item", "")): it for it in agent.get("items", [])}
    verdicts_v2 = {
        "consumer_support_pack": "VERIFIED",
        "blind_answer": "DOWNGRADED_TO_MECHANICAL_DRILL_ONLY",
        "citation_gate": "DOWNGRADED_REDO_REQUIRED_SOURCE_CORPUS",
        "drift_five_numbers": "DOWNGRADED_LOCAL_SELF_MEASUREMENT_ONLY",
        "false_negative_batch2": "DOWNGRADED_TAUTOLOGICAL_SELF_CONFIRMATION_REDO_REQUIRED",
        "conflict_round2": "DOWNGRADED_TEMPLATE_ONLY_FALSE_GREEN_REDO_REQUIRED",
        "s3_track3_cell": "VERIFIED_AS_SNAPSHOT_ONLY_REFRESHED_IN_T3BA_06",
    }
    revisions = [
        {
            "id": "BF-01", "item": "citation_gate", "from": "VERIFIED_WITH_ONE_MISS_FIXED_LATER",
            "to": verdicts_v2["citation_gate"],
            "reason": "Independent reviewer reconstructed the original 101 injections from Track3 09_drift_enforcement.py: raw replay caught only 74/83 bad injections (9 misses: fullwidth/ZWSP 6, alias 3), while 17/18 original GOOD controls were blocked; 0/344 clean came after filtering 4 negation normative lines that the gate would block (4/348 unfiltered). Also WO-AES claim_ceiling exists as JSON field but raw-string gate reports MISSING_CLAIM_CEILING; wo-truth-events.json is a ledger event record, not a standalone work order.",
        },
        {
            "id": "BF-02", "item": "false_negative_batch2", "from": v1["verdicts"]["false_negative_batch2"],
            "to": verdicts_v2["false_negative_batch2"],
            "reason": "Independent reviewer confirmed tautology: every probe embeds exact provenance ID, exact name, and normative keywords, so 120/120 flagged and 0.0 rate are guaranteed by construction; our independent sensitivity retest also finds ~96.7% miss when normative phrasing lacks the narrow regex trigger.",
        },
        {
            "id": "BF-03", "item": "conflict_round2", "from": v1["verdicts"]["conflict_round2"],
            "to": verdicts_v2["conflict_round2"],
            "reason": "Independent reviewer confirmed hardcoded resolved=True, only 2 templates, 3 self-pairs (CF2-127/144/179), covered_pairs=0 because loser IDs were not mapped to C11; our independent 30-sample says 0 conflicts but confirms template-only insufficient.",
        },
        {
            "id": "DRIFT-01", "item": "drift_five_numbers", "from": "VERIFIED_AS_REPORTED_LIMITED_SCOPE",
            "to": verdicts_v2["drift_five_numbers"],
            "reason": "Independent reviewer found external_consumer_events=0 is hardcoded, many external denominators are 0/0, and unit mismatch exists (sealed_alias counted per line while denominator is citations; invalid digest can double-count per citation). It is only a local self-measurement, not an external zero-drift proof.",
        },
    ]
    v2 = with_digest({
        "schema": "T3BA-ACTIVATION-ITEM-VERDICTS/2",
        "claim_ceiling": CLAIM,
        "generated_at_utc": ts_utc(),
        "supersedes": "activation-item-verdicts-v1.json (preserved)",
        "verdicts": verdicts_v2,
        "overall": "PARTIAL_TWO_VERIFIED_FOUR_DOWNGRADED_ONE_SNAPSHOT_ONLY",
        "overall_reason": (
            "Consumer support pack and S3 cell snapshot reconcile. Mechanical blind answer is downgraded. "
            "Citation gate is REDO_REQUIRED on original injection corpus and unfiltered clean corpus. "
            "Drift five numbers are local self-measurement only. False-negative batch2 and conflict round2 are "
            "downgraded as tautological/template false green and require redo. Truth-layer strict v2 audit finds "
            "269/306 source-mine-backed, 37/306 declared non-source layers; 20/21 conflicts strict pass, CF-04 metadata gap."
        ),
        "revisions_from_v1": revisions,
        "independent_review_sources": {
            "agent_activation_audit": {"path": str(ACT / "agent-activation-audit.json"), "file_sha256": file_sha(ACT / "agent-activation-audit.json"), "blocking_findings": len(bf)},
            "conflict_second_check": {"path": str(ACT / "conflict-round2-second-check.json"), "file_sha256": file_sha(ACT / "conflict-round2-second-check.json"), "summary": second_summary},
            "false_negative_deep_review": {"path": str(ACT / "false-negative-deep-review.json"), "file_sha256": file_sha(ACT / "false-negative-deep-review.json")},
            "conflict_round2_deep_review": {"path": str(ACT / "conflict-round2-deep-review.json"), "file_sha256": file_sha(ACT / "conflict-round2-deep-review.json")},
            "citation_gate_rerun": {"path": str(ACT / "citation-gate-rerun.json"), "file_sha256": file_sha(ACT / "citation-gate-rerun.json")},
            "drift_five_recompute": {"path": str(ACT / "drift-five-recompute.json"), "file_sha256": file_sha(ACT / "drift-five-recompute.json")},
            "truth_audit": {"path": str(ROOT / "evidence" / "truth-layer-audit" / "306-source-anchor-audit.json"), "file_sha256": file_sha(ROOT / "evidence" / "truth-layer-audit" / "306-source-anchor-audit.json")},
        },
        "key_findings": {
            "citation_gate_raw_replay": {
                "original_injection_replay": "reviewer: 74/83 bad caught (9 missed: fullwidth/ZWSP 6, alias 3)",
                "good_controls_blocked": "reviewer: 17/18 original GOOD controls blocked",
                "clean_unfiltered": "reviewer: 4/348 blocked; 0/344 was after filtering the 4 negation normative lines",
                "wo_aes_json_field_claim_ceiling": "JSON field claim_ceiling=TEST_ENV_ONLY not recognized by raw-string gate",
                "wo_gen1_type": "wo-truth-events.json is SWNF-GEN1-WO-TRUTH/1 ledger events, not a standalone work order",
                "migrated_copies_fixed_gate": f"{cite.get('migrated_allowed')}/{cite.get('migrated_count')} allowed under FixedCitationGate",
            },
            "false_negative": {
                "old_probe_flagged": f"{fn['original_probe']['all_samples_rechecked_flagged']}/{fn['original_probe']['n']}",
                "sensitivity_miss_zh_no_keyword": fn["independent_sensitivity_retest"]["variant_stats"]["B_zh_normative_no_keyword"]["miss_rate"],
                "sensitivity_miss_en_no_keyword": fn["independent_sensitivity_retest"]["variant_stats"]["C_en_normative_no_keyword"]["miss_rate"],
            },
            "conflict_round2": {
                "unique_templates": cf["template_reuse_analysis"]["unique_adjudication_basis_strings"],
                "dominant_line_candidate_count": cf["template_reuse_analysis"]["dominant_line_candidate_count"],
                "self_pairs": second_summary.get("self_pairs") or ["CF2-127", "CF2-144", "CF2-179"],
                "covered_pairs": 0,
                "hardcoded_resolved_true": cf["template_reuse_analysis"]["all_resolved_true"],
                "independent_30_sample_conflicts": second.get("conflict_count"),
            },
            "truth_audit": {
                "source_mine_backed_n": truth.get("full_census_source_mine_backed_n"),
                "non_source_backed_n": truth.get("full_census_non_source_backed_n"),
                "sample_source_mine_backed_verified": f"{truth.get('sample_source_mine_backed_verified')}/{truth.get('sample_source_mine_backed_n')}",
                "sample_non_source_backed_verified": f"{truth.get('sample_non_source_backed_verified')}/{truth.get('sample_non_source_backed_n')}",
                "conflicts_strict_verified": f"{truth.get('conflicts_verified')}/{truth.get('conflicts_total')}",
                "conflict_failed_ids": truth.get("conflict_failed_ids"),
                "stored_snippet_truncated_n": truth.get("snippet_verification", {}).get("stored_snippet_truncated_n"),
                "card54_live_drift_detected": truth.get("card54_snapshot_live_drift", {}).get("drift_detected"),
            },
        },
        "details": {
            "consumer_pack": file_sha(ACT / "consumer-pack-reconcile.json"),
            "blind_answer": file_sha(ACT / "blind-answer-reconcile.json"),
            "citation_gate": file_sha(ACT / "citation-gate-rerun.json"),
            "drift_five": file_sha(ACT / "drift-five-recompute.json"),
            "false_negative_deep_review": file_sha(ACT / "false-negative-deep-review.json"),
            "conflict_round2_deep_review": file_sha(ACT / "conflict-round2-deep-review.json"),
            "agent_activation_audit": file_sha(ACT / "agent-activation-audit.json"),
            "conflict_second_check": file_sha(ACT / "conflict-round2-second-check.json"),
        },
    })
    write_json(v1_path, v2)

    # Append residual & repair queue items for review findings.
    ledger_path = RES / "residual-ledger.json"
    ledger = read_json(ledger_path)
    ledger.pop("digest", None)
    existing_ids = {e["residual_id"] for e in ledger["entries"]}
    additions = [
        {
            "residual_id": "R-T3BA-11", "level": "M", "status": "OPEN_REDO_REQUIRED",
            "impact_ceiling": "Citation gate activation evidence is not trustworthy for bad-catch/clean controls: raw original injection replay caught 74/83 (not 82/83), 17/18 original GOOD controls blocked; clean 0/344 was prefiltered and unfiltered 4/348; JSON claim_ceiling field not parsed",
            "event_and_deadline": "before claiming Track3 activation citation-gate quality or Card18 Gate5 ; 2027-01-31T23:59:59+08:00",
            "owner_ticket": "T3BA-GATE-01",
            "compensation": "downgrade + independent reviewer evidence + repair queue RQ-T3BA-12; no baseline mutation",
            "owner": "Track1 checker / Track3 governance owner",
            "evidence_ref": str(ACT / "agent-activation-audit.json"),
            "reopen_condition": "raw original injection and unfiltered clean corpus rerun pass",
        },
        {
            "residual_id": "R-T3BA-12", "level": "M", "status": "OPEN_REDO_REQUIRED",
            "impact_ceiling": "Drift five numbers are local self-measurement only: external events hardcoded 0, denominators 0/0 for three external counts, numerator/denominator units inconsistent; not proof of external zero drift",
            "event_and_deadline": "before claiming external zero drift or using five numbers as activation pass proof ; 2027-01-31T23:59:59+08:00",
            "owner_ticket": "T3BA-DRIFT-01",
            "compensation": "downgrade + in-ticket consumer run with denominators + explicit nobody-using status; repair queue RQ-T3BA-13",
            "owner": "Track3 drift checker owner",
            "evidence_ref": str(ACT / "drift-five-recompute.json"),
            "reopen_condition": "drift five implementation uses measured events and consistent citation-based denominators",
        },
        {
            "residual_id": "R-T3BA-13", "level": "M", "status": "OPEN_GOVERNANCE_CANDIDATE",
            "impact_ceiling": "Truth-layer strict audit: 37/306 concepts anchored to declared non-source layers (research/state/AES), 84/306 stored snippets truncated, CF-04 strict fail due winner term 無上限 absent in baseline doc, card54 live source drifted 6/14 after freeze",
            "event_and_deadline": "before claiming all 306 concepts/21 conflicts return to source-mine originals or before next baseline version ; 2027-03-28T23:59:59+08:00",
            "owner_ticket": "T3BA-TRUTH-01",
            "compensation": "strict v2 audit + layer/snippet disclosure + CF-04 governance candidate + frozen snapshot/live drift record",
            "owner": "Track3 baseline / governance owner",
            "evidence_ref": str(ROOT / "evidence" / "truth-layer-audit" / "306-source-anchor-audit.json"),
            "reopen_condition": "next baseline governance batch or anchor policy clarification",
        },
    ]
    for e in additions:
        if e["residual_id"] not in existing_ids:
            e["four_fields"] = {
                "impact_ceiling": e["impact_ceiling"],
                "event_and_deadline": e["event_and_deadline"],
                "owner_ticket": e["owner_ticket"],
                "compensation": e["compensation"],
            }
            e["last_evaluated_at_utc"] = ts_utc()
            e["claim_ceiling"] = CLAIM
            ledger["entries"].append(e)
    ledger["total"] = len(ledger["entries"])
    ledger["status_summary"] = {
        s: sum(1 for e in ledger["entries"] if e["status"] == s)
        for s in sorted({e["status"] for e in ledger["entries"]})
    }
    ledger["generated_at_utc"] = ts_utc()
    ledger = with_digest(ledger)
    write_json(ledger_path, ledger)

    rq_path = WO / "REPAIR-QUEUE.tsv"
    rows = read_tsv(rq_path) if rq_path.exists() else []
    have = {r["id"] for r in rows}
    rq_add = [
        {
            "id": "RQ-T3BA-12", "target_track": "Track1 checker / Track3 governance",
            "issue": "Citation gate activation evidence re-linted diagnostic detail strings (82/83), not original 101 injection controls; raw replay is 74/83 with 17/18 GOOD controls blocked; clean 0/344 prefiltered 4 negation lines; JSON claim_ceiling field not parsed; wo-truth-events.json is ledger events not standalone WO.",
            "evidence": str(ACT / "agent-activation-audit.json"),
            "action_requested": "Rebuild citation-gate evidence from original injection definitions/full documents and unfiltered real clean corpus; parse JSON header field claim_ceiling; define WO vs ledger-event handling; rerun with FixedCitationGate.",
            "status": "OPEN_REDO_REQUIRED", "recheck_trigger": "new raw corpus replay receipt + unfiltered clean result", "owner": "Track1 checker owner",
        },
        {
            "id": "RQ-T3BA-13", "target_track": "Track3 drift checker",
            "issue": "Drift five implementation hardcodes external_consumer_events=0, uses 0/0 external denominators, and mixes line numerator with citation denominator; not valid external zero-drift proof.",
            "evidence": str(ACT / "drift-five-recompute.json"),
            "action_requested": "Measure external events from actual consumer receipts; fix denominators to same unit; retain NOBODY_USING status when zero events.",
            "status": "OPEN_REDO_REQUIRED", "recheck_trigger": "updated drift-five implementation + test vectors", "owner": "Track3 drift checker owner",
        },
        {
            "id": "RQ-T3BA-14", "target_track": "Track3 governance",
            "issue": "Truth audit strict v2: CF-04 winner term 無上限 missing in baseline doc; 37 non-source anchors need explicit layer policy; 84 stored snippets truncated; card54 live source drifted 6/14 after freeze.",
            "evidence": str(ROOT / "evidence" / "truth-layer-audit" / "306-source-anchor-audit.json"),
            "action_requested": "Next governance batch: clarify anchor-layer policy, conflict metadata CF-04, snippet hash wording; continue using frozen card54 snapshot, not drifted live source.",
            "status": "OPEN_GOVERNANCE_CANDIDATE", "recheck_trigger": "Track3 governance batch", "owner": "Track3 governance owner",
        },
    ]
    for r in rq_add:
        if r["id"] not in have:
            rows.append(r)
    write_tsv(rq_path, rows, fields=["id", "target_track", "issue", "evidence", "action_requested", "status", "recheck_trigger", "owner"])
    print(json.dumps({
        "verdicts_v2": verdicts_v2,
        "v2_digest": v2["digest"],
        "residuals_total": ledger["total"],
        "repair_queue_total": len(rows),
        "second_check_conflicts": second_summary["conflict_count"],
        "second_check_no_conflict": second_summary["no_conflict_count"],
        "agent_blocking_findings": len(bf),
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
