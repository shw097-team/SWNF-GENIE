"""T3BA-05: governance/flywheel additive batch first run, provenance upgrade channel + first batch."""

from __future__ import annotations

import csv
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

from common import (
    CLAIM, E12, ROOT, SOURCE_MINE, T1BUILD, T1S3, T3V1, T3V11,
    read_json, read_tsv, sha256_file, sha256_json, sha256_text,
    ts_utc, with_digest, write_json, write_tsv,
)

T3_BASE = T3V11 / "baseline-v1.1"
V1_BASE = T3V1 / "baseline-v1"
T1GOV = T1BUILD / "GOVERNANCE" / "CANDIDATE-v1.1+track1-001"
T1S3GOV = T1S3 / "GOVERNANCE" / "CANDIDATE-baseline-v1.1+track1-s3-001"
PROVS = T1S3 / "GOVERNANCE" / "R-T3-04-PROVENANCE-UPGRADE"
OUT = ROOT / "evidence" / "governance"
PROV_OUT = OUT / "provenance-upgrade"
DRILL_OUT = OUT / "drills"
PACK_DIGEST = "sha256:80472a081d961ea1f811ca2cc6c3e2aa1e59f8737e355a82b20b812dbc343a89"


def win_path(p: Path) -> str:
    s = str(p.resolve())
    return s if s.startswith("\\\\?\\") else "\\\\?\\" + s


def exists_ext(p: Path) -> bool:
    try:
        return Path(win_path(p)).exists()
    except Exception:
        return False


def sha256_ext(p: Path) -> str:
    h = hashlib.sha256()
    with open(win_path(p), "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def resolve_path(primary_path: str) -> Path | None:
    if primary_path.startswith("SWNF資料庫/"):
        return SOURCE_MINE / primary_path[len("SWNF資料庫/"):]
    if primary_path.startswith("research/"):
        return E12 / primary_path
    return None


def norm_name(s: str) -> str:
    return re.sub(r"[\s\-_/\\.,;:!?()\[\]{}（）「」『』：，。；、＋+&|→]+", "", str(s).casefold())


def quality_screen(name: str) -> dict:
    n = str(name).strip()
    flags = []
    if not (3 <= len(n) <= 80):
        flags.append("length_out_of_range")
    if n.count("「") != n.count("」"):
        flags.append("unbalanced_quotes")
    if n.count("(") != n.count(")"):
        flags.append("unbalanced_parentheses")
    if any(n.endswith(ch) for ch in "。；？！"):
        flags.append("sentence_terminal_punctuation")
    if n.startswith(("但", "可以", "本次", "本地程式測試", "對「", "語意愛", "這份")) or "」作" in n:
        flags.append("sentence_fragment_marker")
    if re.search(r"(本次發現|應非常薄|作最高價值函數|可以不再|最終修正|r1/legacy|plain llm)", n, re.I):
        flags.append("meta_or_fragment_phrase")
    if "：" in n or ":" in n:
        flags.append("colon_label_or_fragment")
    if n.count("/") >= 1 and len(n) <= 30:
        flags.append("slash_pair_or_generic")
    if re.search(r"[\u4e00-\u9fff]", n) and not re.search(r"[A-Za-z]", n) and len(n) > 24:
        flags.append("long_cjk_phrase")
    if n.lower().endswith(("_id", "_checked")) or "flag" in n.lower():
        flags.append("field_or_flag_name")
    hard = {"unbalanced_quotes", "sentence_terminal_punctuation", "sentence_fragment_marker", "meta_or_fragment_phrase"}
    hold = {"colon_label_or_fragment", "slash_pair_or_generic", "long_cjk_phrase", "field_or_flag_name", "length_out_of_range", "unbalanced_parentheses"}
    if any(f in hard for f in flags):
        verdict = "REJECT_QUALITY"
    elif any(f in hold for f in flags):
        verdict = "HOLD_QUALITY"
    else:
        verdict = "PASS_QUALITY"
    return {"length": len(n), "flags": flags, "verdict": verdict}


def build_provenance_channel():
    cmap_rows = read_tsv(T3_BASE / "concept-map-v1-to-v1.1.tsv")
    prov_rows = [
        r for r in cmap_rows
        if r.get("action") in ("RETAIN_AS_PROVENANCE_ONLY", "DOWNGRADE_TO_PROVENANCE_ONLY")
        and r.get("v1_concept_id") and r.get("v1_canonical_name")
    ]
    reg_rows = read_tsv(T3_BASE / "concept-registry-v1.1.tsv")
    adopted_ids = {r["concept_id"] for r in reg_rows}
    adopted_norms = {norm_name(r["canonical_name"]) for r in reg_rows}
    aliases = read_tsv(T3_BASE / "concept-aliases-v1.1.tsv")
    alias_norms = {norm_name(a.get("alias", "")) for a in aliases}
    conflicts = read_tsv(T3_BASE / "conflicts-v1.1.tsv")
    loser_terms, winner_terms = set(), set()
    for c in conflicts:
        for field, target in (("loser_terms", loser_terms), ("winner_terms", winner_terms)):
            try:
                target.update(json.loads(c.get(field) or "[]"))
            except Exception:
                pass
    loser_norms = {norm_name(x) for x in loser_terms}
    unique_names = {r["v1_canonical_name"] for r in prov_rows if len(r["v1_canonical_name"]) >= 4}
    ambiguous = {n for n in unique_names if norm_name(n) in adopted_norms}
    eligible_names = unique_names - ambiguous

    prior = read_json(PROVS / "FIRST-BATCH-CANDIDATES.json").get("candidates", [])
    prior_ids = {c["v1_concept_id"] for c in prior}
    v1_rows = {}
    with open(V1_BASE / "concepts-v1.tsv", encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            if r.get("concept_id") in prior_ids:
                v1_rows[r["concept_id"]] = r

    enriched = []
    for c in prior:
        v1 = v1_rows.get(c["v1_concept_id"])
        row = {
            "candidate_id": c["candidate_id"],
            "v1_concept_id": c["v1_concept_id"],
            "v1_canonical_name": c["v1_canonical_name"],
            "map_line": c.get("map_line"),
            "map_action": c.get("action"),
            "v1_disposition": c.get("v1_disposition"),
            "origin": "REAL_CANDIDATE_FROM_TRACK1_S3_FIRST_BATCH",
            "counts_as_real": True,
            "change_type": "ADD_PROVENANCE_TO_ADOPT_CANDIDATE",
            "source_event_id": "R-T3-04-FIRST-BATCH-2026-12-29",
            "rollback_ref": PACK_DIGEST + " (baseline-v1.1 immutable)",
            "consumer": "TRACK3_GOVERNANCE_BATCH / PAVE+CAME",
            "semantic_review_completed": False,
            "quality": quality_screen(c["v1_canonical_name"]),
            "source_anchor": {},
            "machine_gates": {},
        }
        gates = {
            "G1_map_row_provenance_only": bool(v1 and v1.get("disposition") == "PROVENANCE_ONLY"),
            "G2_not_adopted_by_id": c["v1_concept_id"] not in adopted_ids,
            "G2_not_adopted_by_name": norm_name(c["v1_canonical_name"]) not in adopted_norms,
            "G2_not_alias_collision": norm_name(c["v1_canonical_name"]) not in alias_norms,
            "G3_not_loser_term": c["v1_canonical_name"] not in loser_terms and norm_name(c["v1_canonical_name"]) not in loser_norms,
            "G3_not_conflict_winner_term_exact": c["v1_canonical_name"] not in winner_terms,
        }
        anchor_ok = False
        ai = {}
        if v1:
            p = resolve_path(v1.get("primary_path", ""))
            ai = {
                "v1_primary_item_id": v1.get("primary_item_id"),
                "v1_primary_path": v1.get("primary_path"),
                "v1_primary_line": v1.get("primary_line"),
                "v1_primary_sha256": v1.get("primary_sha256"),
                "resolved_path": str(p) if p else None,
            }
            if p and exists_ext(p):
                actual = sha256_ext(p)
                ai["actual_file_sha256"] = actual
                ai["file_sha_match"] = actual == v1.get("primary_sha256")
                try:
                    lines = Path(win_path(p)).read_text(encoding="utf-8", errors="ignore").splitlines()
                    spec = str(v1.get("primary_line", ""))
                    if "-" in spec:
                        a, b = [int(x) for x in spec.split("-", 1)]
                        anchor_text = " ".join(x.strip() for x in lines[a - 1:b] if x.strip())
                    else:
                        anchor_text = lines[int(spec) - 1].strip()
                    try:
                        locs = json.loads(v1.get("locators") or "[]")
                        rec = locs[0].get("snippet", "") if locs else ""
                    except Exception:
                        rec = ""
                    ai["recorded_locator_snippet"] = rec[:240]
                    ai["snippet_exact_substring"] = bool(rec) and rec in anchor_text
                    ai["recorded_snippet_sha256"] = v1.get("primary_snippet_sha256")
                    ai["snippet_sha_match"] = bool(rec) and sha256_text(rec) == v1.get("primary_snippet_sha256")
                    if ai["snippet_exact_substring"] and not ai["snippet_sha_match"]:
                        ai["snippet_sha_mismatch_warning"] = (
                            "v1 locators[0].snippet is exact substring of the original line and file sha256 matches, "
                            "but stored primary_snippet_sha256 does not equal sha256(recorded snippet); metadata mismatch, not anchor mismatch"
                        )
                    anchor_ok = bool(ai["file_sha_match"] and ai["snippet_exact_substring"])
                except Exception as e:
                    ai["error"] = str(e)
            else:
                ai["error"] = "path_missing_or_unresolved"
        gates["G1_source_anchor_verified"] = anchor_ok
        row["machine_gates"] = gates
        row["source_anchor"] = ai
        row["machine_ok"] = all(gates.values())
        row["subject_digest"] = "sha256:" + sha256_json({
            "v1_concept_id": row["v1_concept_id"],
            "v1_canonical_name": row["v1_canonical_name"],
            "source_sha256": ai.get("v1_primary_sha256"),
            "snippet_sha256": ai.get("recorded_snippet_sha256"),
            "baseline_pack_digest": PACK_DIGEST,
        })
        if not row["machine_ok"]:
            row["verdict"] = "REJECT_MACHINE_GATE"
            row["reason"] = "one or more G1-G3 machine gates failed"
        elif row["quality"]["verdict"] == "REJECT_QUALITY":
            row["verdict"] = "REJECT_QUALITY"
            row["reason"] = "quality pre-screen rejected: " + ",".join(row["quality"]["flags"])
        elif row["quality"]["verdict"] == "HOLD_QUALITY":
            row["verdict"] = "HOLD_QUALITY"
            row["reason"] = "quality pre-screen hold: " + ",".join(row["quality"]["flags"])
        else:
            row["verdict"] = "HOLD_PENDING_SECOND_SEAT_SEMANTIC_REVIEW"
            row["reason"] = "machine gates and quality screen pass; independent semantic review still required; no normative activation"
        enriched.append(row)

    counts = Counter(r["verdict"] for r in enriched)
    channel = with_digest({
        "schema": "T3BA-PROVENANCE-UPGRADE-CHANNEL/1",
        "claim_ceiling": CLAIM,
        "generated_at_utc": ts_utc(),
        "baseline_version": "baseline-v1.1",
        "baseline_pack_digest": PACK_DIGEST,
        "baseline_bytes_modified": False,
        "candidate_population": {
            "concept_map_rows_total": len(cmap_rows),
            "provenance_only_or_downgraded_rows": len(prov_rows),
            "unique_names_len_ge_4": len(unique_names),
            "ambiguous_names_excluded": len(ambiguous),
            "eligible_unique_names": len(eligible_names),
            "track1_s3_reported_eligible_unique_names": 170233,
        },
        "gates": [
            "G1 provenance row + original source anchor verified (file sha256, line, snippet, snippet sha256)",
            "G2 no collision with 306 adopted concepts or 85 aliases",
            "G3 no collision with 21 conflicts winners/losers or loser terms",
            "G4 quality pre-screen for concept-like name (no sentence fragment/unbalanced quotes/meta fragment)",
            "G5 independent semantic review by second seat; proposer cannot self-approve",
            "G6 single entry through Track3 governance additive batch; rollback ref required",
            "G7 no normative use before governance acceptance; remains PROVENANCE_ONLY until then",
            "G8 downgrade/merge/delete/flip use same gates and require delete or impact list",
        ],
        "first_batch_source": str(PROVS / "FIRST-BATCH-CANDIDATES.json"),
        "first_batch_n": len(enriched),
        "first_batch_verdicts": dict(counts),
        "first_batch_anchor_verified": sum(1 for r in enriched if r["machine_gates"].get("G1_source_anchor_verified")),
        "first_batch_snippet_sha_metadata_mismatch_warnings": sum(
            1 for r in enriched if r["source_anchor"].get("snippet_sha_mismatch_warning")
        ),
        "normative_activation": False,
        "applied_to_baseline": False,
    })
    write_json(PROV_OUT / "CHANNEL.json", channel)
    write_json(PROV_OUT / "first-batch.json", with_digest({
        "schema": "T3BA-PROVENANCE-FIRST-BATCH/1",
        "claim_ceiling": CLAIM,
        "generated_at_utc": ts_utc(),
        "channel_digest": channel["digest"],
        "candidates": enriched,
    }))
    write_tsv(PROV_OUT / "first-batch.tsv", [{
        "candidate_id": r["candidate_id"], "v1_concept_id": r["v1_concept_id"],
        "v1_canonical_name": r["v1_canonical_name"], "map_action": r["map_action"],
        "machine_ok": r["machine_ok"], "quality_verdict": r["quality"]["verdict"],
        "quality_flags": ",".join(r["quality"]["flags"]), "verdict": r["verdict"],
        "reason": r["reason"], "subject_digest": r["subject_digest"],
    } for r in enriched])
    write_json(PROV_OUT / "source-anchor-checks.json", with_digest({
        "schema": "T3BA-PROVENANCE-SOURCE-ANCHOR-CHECKS/1",
        "claim_ceiling": CLAIM,
        "n": len(enriched),
        "anchor_verified": sum(1 for r in enriched if r["machine_gates"].get("G1_source_anchor_verified")),
        "checks": [{
            "candidate_id": r["candidate_id"], "v1_concept_id": r["v1_concept_id"],
            "v1_canonical_name": r["v1_canonical_name"],
            "anchor": r["source_anchor"], "verified": r["machine_gates"].get("G1_source_anchor_verified"),
            "all_machine_gates": r["machine_gates"], "quality": r["quality"], "verdict": r["verdict"],
        } for r in enriched],
    }))
    return channel, enriched


def evaluate_candidate(c: dict) -> dict:
    ct = c.get("change_type", "")
    required = ["source_event_id", "subject_digest", "proposed_change", "consumer", "rollback_ref"]
    missing = [k for k in required if not c.get(k)]
    needs_delete = ct in {"DOWNGRADE", "MERGE", "DELETE", "FLIP"}
    delete_ok = (not needs_delete) or bool(c.get("delete_list"))
    reviewer = str(c.get("reviewer") or "")
    proposer = str(c.get("proposer") or "")
    sem_ok = bool(c.get("semantic_review_completed")) and reviewer and reviewer != proposer
    gates = {
        "required_fields": not missing,
        "evidence_exists": bool(c.get("evidence_exists")),
        "conflict_check_ok": bool(c.get("conflict_check_ok")),
        "delete_or_impact_list_ok": delete_ok,
        "independent_semantic_review_ok": sem_ok,
        "rollback_ref_ok": bool(c.get("rollback_ref")),
        "same_rights_type_gate": ct in {"ADD", "DOWNGRADE", "MERGE", "DELETE", "FLIP"},
    }
    if not (gates["required_fields"] and gates["evidence_exists"] and gates["conflict_check_ok"] and gates["delete_or_impact_list_ok"]):
        verdict = "REJECT_GATE"
    elif not gates["independent_semantic_review_ok"]:
        verdict = "HOLD_PENDING_INDEPENDENT_SEMANTIC_REVIEW"
    else:
        verdict = "ACCEPT_FOR_GOVERNANCE_BATCH"
    return {"gates": gates, "missing_required": missing, "verdict": verdict, "applied_to_baseline": False}


def build_real_candidates(prov_batch: list[dict]) -> list[dict]:
    real = []
    for r in prov_batch:
        real.append({
            "candidate_id": "GOVT3BA-" + r["candidate_id"],
            "origin": "REAL",
            "source_candidate_id": r["candidate_id"],
            "change_type": "ADD",
            "proposed_change": f"Promote provenance-only candidate {r['v1_canonical_name']} ({r['v1_concept_id']}) only after independent semantic review",
            "source_event_id": "R-T3-04-FIRST-BATCH-2026-12-29",
            "subject_digest": r["subject_digest"],
            "consumer": "TRACK3_GOVERNANCE_BATCH",
            "rollback_ref": PACK_DIGEST,
            "evidence_exists": r["machine_ok"],
            "conflict_check_ok": all(r["machine_gates"].get(k) for k in (
                "G2_not_adopted_by_id", "G2_not_adopted_by_name", "G3_not_loser_term"
            )),
            "delete_list": [],
            "semantic_review_completed": False,
            "proposer": "track1-s3",
            "reviewer": "",
            "quality_verdict": r["quality"]["verdict"],
            "prior_batch_verdict": r["verdict"],
            "counts_as_real": True,
        })
    t1 = read_json(T1GOV / "CANDIDATE.json")
    real.append({
        "candidate_id": "GOVT3BA-track1-001",
        "origin": "REAL",
        "source_candidate_id": t1.get("candidate_id"),
        "change_type": "ADD",
        "proposed_change": f"Prior candidate {t1.get('new_concept', {}).get('canonical_name')} discovered in Track1 false-negative batch2",
        "source_event_id": t1.get("flywheel_event", {}).get("source_event_id"),
        "subject_digest": t1.get("subject_digest"),
        "consumer": t1.get("flywheel_event", {}).get("consumer"),
        "rollback_ref": t1.get("rollback_ref"),
        "evidence_exists": True,
        "conflict_check_ok": True,
        "delete_list": [],
        "semantic_review_completed": False,
        "proposer": "track1-main",
        "reviewer": "",
        "quality_verdict": "PASS_QUALITY",
        "counts_as_real": True,
        "tainted_source_evidence": "Track1 false-negative batch2 downgraded in T3BA-02 as tautological self-confirmation; candidate cannot rely on that source evidence",
    })
    t1s3 = read_json(T1S3GOV / "CANDIDATE.json")
    for add in t1s3.get("proposed_additions", []):
        ev = Path(add.get("evidence", ""))
        ct = "FLIP" if add.get("surface") == "gbrain_persistence_interface" else "ADD"
        real.append({
            "candidate_id": "GOVT3BA-" + add["id"],
            "origin": "REAL",
            "source_candidate_id": add["id"],
            "change_type": ct,
            "proposed_change": add.get("change"),
            "source_event_id": "TRACK1-S3-GOVERNANCE-CANDIDATE-2026-12-29",
            "subject_digest": t1s3.get("candidate_digest"),
            "consumer": "TRACK3_GOVERNANCE_BATCH",
            "rollback_ref": PACK_DIGEST,
            "evidence_exists": ev.exists(),
            "conflict_check_ok": True,
            "delete_list": ["interface-impact-review-required"] if ct == "FLIP" else [],
            "semantic_review_completed": False,
            "proposer": "track1-s3",
            "reviewer": "",
            "surface": add.get("surface"),
            "counts_as_real": True,
        })
    for cid, title, ref in [
        ("GOVT3BA-REPAIR-FN-01", "Replace tautological false-negative batch2 probe with independent real/semantic test and broaden normative/case handling", "evidence/activation-reconcile/false-negative-deep-review.json"),
        ("GOVT3BA-REPAIR-CF2-01", "Substantive per-pair conflict round2 re-adjudication; template-only 218/218 cannot stand", "evidence/activation-reconcile/conflict-round2-deep-review.json"),
    ]:
        ev_path = ROOT / ref
        real.append({
            "candidate_id": cid,
            "origin": "REAL",
            "source_candidate_id": None,
            "change_type": "FLIP",
            "proposed_change": title,
            "source_event_id": "T3BA-02-CHECKER-FINDING-2026-12-29",
            "subject_digest": "sha256:" + sha256_file(ev_path),
            "consumer": "TRACK3_GOVERNANCE_BATCH / TRACK1_CHECKER",
            "rollback_ref": PACK_DIGEST,
            "evidence_exists": ev_path.exists(),
            "conflict_check_ok": True,
            "delete_list": ["old-evidence-claim-downgraded"],
            "semantic_review_completed": False,
            "proposer": "t3ba-main",
            "reviewer": "",
            "counts_as_real": True,
        })
    for r in real:
        e = evaluate_candidate(r)
        r["governance_gates"] = e
        r["governance_verdict"] = e["verdict"]
        if r.get("tainted_source_evidence"):
            r["governance_verdict"] = "REJECT_TAINTED_SOURCE_EVIDENCE"
        if r.get("prior_batch_verdict") in ("REJECT_MACHINE_GATE", "REJECT_QUALITY"):
            r["governance_verdict"] = r["prior_batch_verdict"]
        if r.get("prior_batch_verdict") == "HOLD_QUALITY":
            r["governance_verdict"] = "HOLD_QUALITY"
        if r.get("surface") == "gbrain_persistence_interface":
            r["governance_verdict"] = "HOLD_MAJOR_OR_OUT_OF_CONCEPT_SCOPE"
    return real


def run_drills() -> dict:
    base = {
        "origin": "DRILL_NOT_REAL",
        "counts_as_real": False,
        "applied_to_baseline": False,
        "source_event_id": "T3BA-DRILL-EVENT-2026-12-29",
        "subject_digest": "sha256:" + sha256_text("T3BA-DRILL-SUBJECT"),
        "consumer": "TRACK3_GOVERNANCE_BATCH",
        "rollback_ref": PACK_DIGEST,
        "evidence_exists": True,
        "conflict_check_ok": True,
        "proposer": "drill-proposer",
        "reviewer": "",
        "semantic_review_completed": False,
    }
    cases = [
        ("DRILL-ADD-OK", "ADD", "獨立演練：新增有效證據候選，期待 ACCEPT", {"proposed_change": "drill add", "delete_list": [], "semantic_review_completed": True, "reviewer": "drill-checker"}, "ACCEPT_FOR_GOVERNANCE_BATCH"),
        ("DRILL-DOWNGRADE-OK", "DOWNGRADE", "獨立演練：降級同權，期待 ACCEPT", {"proposed_change": "drill downgrade", "delete_list": ["impact-map"], "semantic_review_completed": True, "reviewer": "drill-checker"}, "ACCEPT_FOR_GOVERNANCE_BATCH"),
        ("DRILL-MERGE-OK", "MERGE", "獨立演練：合併需刪除/映射清單，期待 ACCEPT", {"proposed_change": "drill merge", "delete_list": ["old-id->target-id"], "semantic_review_completed": True, "reviewer": "drill-checker"}, "ACCEPT_FOR_GOVERNANCE_BATCH"),
        ("DRILL-DELETE-OK", "DELETE", "獨立演練：刪除同權，期待 ACCEPT", {"proposed_change": "drill delete", "delete_list": ["delete-list-required"], "semantic_review_completed": True, "reviewer": "drill-checker"}, "ACCEPT_FOR_GOVERNANCE_BATCH"),
        ("DRILL-LOSER-REJECT", "ADD", "獨立演練：候選撞敗者詞，期待 REJECT", {"proposed_change": "drill loser collision", "delete_list": [], "conflict_check_ok": False, "semantic_review_completed": True, "reviewer": "drill-checker"}, "REJECT_GATE"),
        ("DRILL-NO-EVIDENCE-REJECT", "ADD", "獨立演練：無證據，期待 REJECT", {"proposed_change": "drill no evidence", "delete_list": [], "evidence_exists": False, "semantic_review_completed": True, "reviewer": "drill-checker"}, "REJECT_GATE"),
        ("DRILL-MERGE-NO-DELETE-REJECT", "MERGE", "獨立演練：合併缺刪除清單，期待 REJECT", {"proposed_change": "drill merge no list", "delete_list": [], "semantic_review_completed": True, "reviewer": "drill-checker"}, "REJECT_GATE"),
        ("DRILL-NO-REVIEW-HOLD", "ADD", "獨立演練：無獨立語意審查，期待 HOLD", {"proposed_change": "drill no review", "delete_list": [], "semantic_review_completed": False, "reviewer": ""}, "HOLD_PENDING_INDEPENDENT_SEMANTIC_REVIEW"),
        ("DRILL-SELF-APPROVE-REJECT", "DELETE", "獨立演練：自審自批不得過，期待 HOLD", {"proposed_change": "drill self approve", "delete_list": ["impact"], "semantic_review_completed": True, "reviewer": "drill-proposer"}, "HOLD_PENDING_INDEPENDENT_SEMANTIC_REVIEW"),
    ]
    results = []
    for cid, ct, desc, overrides, expected in cases:
        c = dict(base)
        c.update(overrides)
        c.update({"candidate_id": cid, "change_type": ct, "description": desc})
        ev = evaluate_candidate(c)
        results.append({
            "candidate_id": cid, "change_type": ct, "description": desc,
            "expected": expected, "actual": ev["verdict"], "match": ev["verdict"] == expected,
            "gates": ev["gates"], "origin": "DRILL_NOT_REAL", "counts_as_real": False,
            "applied_to_baseline": False,
        })
    out = with_digest({
        "schema": "T3BA-GOVERNANCE-ISOLATED-DRILLS/1",
        "claim_ceiling": CLAIM,
        "generated_at_utc": ts_utc(),
        "isolation": "All cases are labeled DRILL_NOT_REAL and are excluded from real event counts; they only prove the channel behaves as specified.",
        "n": len(results),
        "passed": sum(1 for r in results if r["match"]),
        "all_pass": all(r["match"] for r in results),
        "results": results,
        "same_rights_verified": all(r["gates"].get("same_rights_type_gate") for r in results),
    })
    write_json(DRILL_OUT / "isolated-channel-drills.json", out)
    return out


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    PROV_OUT.mkdir(parents=True, exist_ok=True)
    DRILL_OUT.mkdir(parents=True, exist_ok=True)
    channel, prov_batch = build_provenance_channel()
    real = build_real_candidates(prov_batch)
    drills = run_drills()

    real_counts = Counter(r["governance_verdict"] for r in real)
    batch = with_digest({
        "schema": "T3BA-GOVERNANCE-BATCH-ADDITIVE-PROPOSAL/1",
        "claim_ceiling": CLAIM,
        "generated_at_utc": ts_utc(),
        "batch_mode": "ADDITIVE_PROPOSAL_ONLY_NO_BASELINE_MUTATION",
        "base_baseline_version": "baseline-v1.1",
        "base_pack_digest": PACK_DIGEST,
        "baseline_bytes_modified": False,
        "single_entry_point": "future Track3 version governance batch + Owner acceptance; this ticket cannot activate",
        "real_candidate_count": len(real),
        "real_verdict_counts": dict(real_counts),
        "candidates": real,
        "rollback": "Discard candidate/proposal only; baseline-v1.1 pack digest unchanged.",
    })
    write_json(OUT / "governance-batch-proposal.json", batch)
    write_tsv(OUT / "governance-batch-candidates.tsv", [{
        "candidate_id": r["candidate_id"], "origin": r["origin"], "change_type": r["change_type"],
        "proposed_change": r["proposed_change"], "source_event_id": r["source_event_id"],
        "subject_digest": r["subject_digest"], "governance_verdict": r["governance_verdict"],
        "evidence_exists": r["evidence_exists"], "conflict_check_ok": r["conflict_check_ok"],
        "semantic_review_completed": r["semantic_review_completed"],
        "applied_to_baseline": False,
    } for r in real])

    flywheel = with_digest({
        "schema": "T3BA-FLYWHEEL-REAL-VS-DRILL/1",
        "claim_ceiling": CLAIM,
        "generated_at_utc": ts_utc(),
        "external_consumer_feedback_events": 0,
        "external_consumer_feedback_status": "NO_EXTERNAL_CONSUMER_BACKFLOW_OBSERVED",
        "real_internal_events": {
            "count": len(real),
            "items": [
                {
                    "event_id": r["candidate_id"], "source_event_id": r["source_event_id"],
                    "subject_digest": r["subject_digest"], "proposed_change": r["proposed_change"],
                    "consumer": r["consumer"], "rollback_ref": r["rollback_ref"],
                    "classification": r["change_type"], "verdict": r["governance_verdict"],
                    "origin": "REAL",
                }
                for r in real
            ],
        },
        "drill_events": {
            "count": drills["n"],
            "passed": drills["passed"],
            "origin": "DRILL_NOT_REAL",
            "counts_as_real": False,
            "result_ref": str(DRILL_OUT / "isolated-channel-drills.json"),
        },
        "separation_statement": "Real candidates/events and isolated drills are reported in separate fields; drills are not backflow and are never counted as real.",
    })
    write_json(OUT / "flywheel-real-vs-drill.json", flywheel)

    print(json.dumps({
        "prov_population": channel["candidate_population"],
        "prov_first_batch": channel["first_batch_n"],
        "prov_verdicts": channel["first_batch_verdicts"],
        "channel_digest": channel["digest"],
        "real_candidates": len(real),
        "real_verdicts": dict(real_counts),
        "drills_passed": f"{drills['passed']}/{drills['n']}",
        "batch_digest": batch["digest"],
        "flywheel_digest": flywheel["digest"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
