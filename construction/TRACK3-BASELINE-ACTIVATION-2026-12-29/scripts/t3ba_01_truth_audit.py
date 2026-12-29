"""T3BA-01: truth-layer original comparison for 306 adopted concepts and 21 conflicts."""

from __future__ import annotations

import datetime
import json
import math
import random
import re
from collections import Counter, defaultdict
from pathlib import Path

from common import (
    AES, CLAIM, E12, ROOT, SOURCE_MINE, SWNF, T3V11, now_utc,
    read_json, read_tsv, sha256_file, sha256_text, ts_utc, with_digest, write_json, write_tsv,
)

REG = T3V11 / "baseline-v1.1" / "concept-registry-v1.1.tsv"
CMAP = T3V11 / "baseline-v1.1" / "concept-map-v1-to-v1.1.tsv"
CONF = T3V11 / "baseline-v1.1" / "conflicts-v1.1.tsv"
BASE_DOC = T3V11 / "baseline-v1.1" / "BASELINE-V1.1.md"
ALIASES = T3V11 / "baseline-v1.1" / "concept-aliases-v1.1.tsv"
OUT = ROOT / "evidence" / "truth-layer-audit"

SEED = 20261229
N_SAMPLE = 60


def norm_name(s: str) -> str:
    return re.sub(r"[\s\-_/\\.,;:!?()\[\]{}（）「」『』：，。；、＋+&|→]+", "", str(s).casefold())


def win_path(p: Path) -> str:
    s = str(p.resolve())
    if s.startswith("\\\\?\\"):
        return s
    return "\\\\?\\" + s


def read_lines(p: Path) -> list[str]:
    return Path(win_path(p)).read_text(encoding="utf-8", errors="ignore").splitlines()


def exists_ext(p: Path) -> bool:
    try:
        return Path(win_path(p)).exists()
    except Exception:
        return False


def sha256_ext(p: Path) -> str:
    import hashlib
    h = hashlib.sha256()
    with open(win_path(p), "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def resolve_anchor_path(row: dict) -> tuple[Path | None, str]:
    p = row.get("primary_path", "")
    if p.startswith("SWNF資料庫/"):
        return SOURCE_MINE / p[len("SWNF資料庫/"):], "source_mine"
    if p.startswith("research/"):
        return E12 / p, "research_pack"
    if p.startswith("state/"):
        return T3V11 / p, "t3_state"
    if p.startswith("AES/"):
        return AES / p, "aes_policy"
    if p.startswith("SWNF GENIE_Workspace/"):
        return SWNF / p, "swngenie"
    return None, "unresolved_prefix"


def actual_anchor_text(row: dict, lines: list[str]) -> tuple[str | None, str]:
    spec = str(row.get("primary_line", "")).strip()
    try:
        if "-" in spec:
            a, b = [int(x) for x in spec.split("-", 1)]
            if a < 1 or b < a or b > len(lines):
                return None, f"range_out_of_bounds:{spec}/{len(lines)}"
            excerpt = [x.strip() for x in lines[a - 1:b] if x.strip()]
            return " ".join(excerpt), "range_join"
        ln = int(spec)
        if ln < 1 or ln > len(lines):
            return None, f"line_out_of_bounds:{ln}/{len(lines)}"
        return lines[ln - 1].strip(), "single"
    except Exception as e:
        return None, f"parse_error:{e}"


def allocate_strata(pop: Counter, n_total: int) -> dict:
    total = sum(pop.values())
    raw = {k: n_total * v / total for k, v in pop.items()}
    alloc = {k: int(math.floor(v)) for k, v in raw.items()}
    for k, v in pop.items():
        if v > 0 and alloc[k] == 0:
            alloc[k] = 1
    while sum(alloc.values()) < n_total:
        k = max((k for k in pop if alloc[k] < pop[k]), key=lambda x: (raw[x] - alloc[x], pop[x], x))
        alloc[k] += 1
    while sum(alloc.values()) > n_total:
        k = max((k for k in pop if alloc[k] > 1), key=lambda x: (alloc[x] - raw[x], alloc[x], x))
        alloc[k] -= 1
    return alloc


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    started = now_utc()
    rows = read_tsv(REG)
    by_id = {r["concept_id"]: r for r in rows}
    assert len(rows) == 306, f"expected 306 registry rows, got {len(rows)}"

    # Stratified sample n=60 over category x status.
    pop = Counter((r["category"], r["status"]) for r in rows)
    alloc = allocate_strata(pop, N_SAMPLE)
    rng = random.Random(SEED)
    by_stratum = defaultdict(list)
    for r in rows:
        by_stratum[(r["category"], r["status"])].append(r)
    selected = []
    for key in sorted(by_stratum):
        pool = sorted(by_stratum[key], key=lambda x: x["concept_id"])
        rng.shuffle(pool)
        selected.extend(pool[:alloc[key]])
    assert len(selected) == N_SAMPLE, len(selected)
    sample_ids = {r["concept_id"] for r in selected}

    # Full 306 anchor audit + mark sample rows.
    sha_cache: dict[str, str] = {}
    line_cache: dict[str, list[str]] = {}
    anchor_results = []
    for r in rows:
        cid = r["concept_id"]
        path, layer = resolve_anchor_path(r)
        result = {
            "concept_id": cid,
            "canonical_name": r["canonical_name"],
            "category": r["category"],
            "status": r["status"],
            "adopt_basis": r["adopt_basis"],
            "primary_item_id": r["primary_item_id"],
            "primary_line": r["primary_line"],
            "primary_path": r["primary_path"],
            "anchor_layer": layer,
            "in_n60_sample": cid in sample_ids,
            "source_mine_backed": layer == "source_mine",
            "path_exists": False,
            "file_sha256_match": False,
            "snippet_sha256_match": False,
            "line_in_bounds": False,
            "status_verdict": "DOWNGRADED",
            "reason": "",
        }
        if path is None:
            result["reason"] = "unresolved_path_prefix"
            anchor_results.append(result)
            continue
        result["resolved_path"] = str(path)
        result["path_exists"] = exists_ext(path)
        if not result["path_exists"]:
            result["reason"] = "path_missing"
            anchor_results.append(result)
            continue
        ps = str(path)
        if ps not in sha_cache:
            sha_cache[ps] = sha256_ext(path)
        actual_sha = sha_cache[ps]
        result["actual_sha256"] = actual_sha
        result["file_sha256_match"] = actual_sha == r.get("primary_sha256")
        if ps not in line_cache:
            try:
                line_cache[ps] = read_lines(path)
            except Exception as e:
                line_cache[ps] = []
                result["reason"] = f"read_error:{e}"
                anchor_results.append(result)
                continue
        lines = line_cache[ps]
        anchor_text, sn_mode = actual_anchor_text(r, lines)
        result["snippet_mode"] = sn_mode
        if anchor_text is None:
            result["reason"] = sn_mode
            anchor_results.append(result)
            continue
        result["line_in_bounds"] = True
        recorded_snippet = r.get("primary_snippet") or ""
        result["recorded_snippet"] = recorded_snippet
        result["full_anchor_text"] = anchor_text
        result["recorded_snippet_length"] = len(recorded_snippet)
        result["anchor_text_length"] = len(anchor_text)
        result["stored_snippet_truncated"] = len(recorded_snippet) < len(anchor_text)
        result["stored_snippet_equals_full_anchor_text"] = recorded_snippet == anchor_text
        result["recorded_snippet_is_exact_substring"] = (
            bool(recorded_snippet) and recorded_snippet in anchor_text
        )
        result["recorded_snippet_is_exact_prefix"] = (
            bool(recorded_snippet) and anchor_text.startswith(recorded_snippet)
        )
        result["recorded_snippet_sha256"] = r.get("primary_snippet_sha256")
        result["snippet_sha256_match"] = (
            bool(recorded_snippet)
            and sha256_text(recorded_snippet) == r.get("primary_snippet_sha256")
        )
        result["full_anchor_text_sha256"] = sha256_text(anchor_text)
        # A concept is verified only if both file bytes and anchor snippet match.
        if (
            result["file_sha256_match"]
            and result["snippet_sha256_match"]
            and result["recorded_snippet_is_exact_substring"]
        ):
            result["status_verdict"] = "VERIFIED_DECLARED_ANCHOR"
            result["reason"] = "file_sha256_and_stored_snippet_substring_verified"
        else:
            reasons = []
            if not result["file_sha256_match"]:
                reasons.append("file_sha256_mismatch")
            if not result["snippet_sha256_match"]:
                reasons.append("anchor_snippet_mismatch")
            if not result["recorded_snippet_is_exact_substring"]:
                reasons.append("recorded_snippet_not_in_anchor_text")
            result["reason"] = ",".join(reasons)
        anchor_results.append(result)

    # Baseline document contains each adopted C11 id?
    base_text = BASE_DOC.read_text(encoding="utf-8")
    for r in anchor_results:
        r["in_baseline_v11_doc"] = r["concept_id"] in base_text
        if not r["in_baseline_v11_doc"] and r["status_verdict"] == "VERIFIED_DECLARED_ANCHOR":
            r["status_verdict"] = "DOWNGRADED"
            r["reason"] += ",missing_from_baseline_doc"

    # Aliases: no duplicate targets collisions or target missing.
    alias_rows = read_tsv(ALIASES)
    canonical_names = Counter(r["canonical_name"] for r in rows)
    alias_issues = []
    seen_alias = set()
    for a in alias_rows:
        key = a.get("alias_norm", "")
        if key in seen_alias:
            alias_issues.append({"issue": "duplicate_alias_norm", "alias": a.get("alias")})
        seen_alias.add(key)
        if a.get("canonical_id") not in by_id:
            alias_issues.append({"issue": "missing_target", "alias": a.get("alias"), "target": a.get("canonical_id")})
        if a.get("alias") in canonical_names:
            alias_issues.append({"issue": "alias_equals_canonical", "alias": a.get("alias")})

    # Concept map: all v1 IDs map, and no missing target.
    cmap_rows = read_tsv(CMAP)
    map_issues = []
    concept_map_v1_ids = set()
    for m in cmap_rows:
        concept_map_v1_ids.add(m.get("v1_concept_id", ""))
        target = m.get("v1.1_concept_id", "")
        if target.startswith("C11-") and target not in by_id:
            map_issues.append({"issue": "missing_v11_target", "v1": m.get("v1_concept_id"), "target": target})
            if len(map_issues) > 20:
                break

    # All 21 conflicts: strict v2 verification (winner anchors + winner terms in doc,
    # loser mapping targets, regression answer row, normalized loser-term collision).
    conflicts = read_tsv(CONF)
    reg_rows = read_tsv(T3V11 / "baseline-v1.1" / "conflict-regression-v1.1.tsv")
    reg_by_conf = {r["conflict_id"]: r for r in reg_rows}
    cmap_by_v1 = {m["v1_concept_id"]: m for m in cmap_rows}
    v1_to_v11 = {}
    for m in cmap_rows:
        if m.get("v1.1_concept_id", "").startswith("C11-"):
            v1_to_v11[m["v1_concept_id"]] = m["v1.1_concept_id"]
    loser_terms_all = set()
    conflict_results = []
    for c in conflicts:
        def arr(field):
            try:
                return json.loads(c.get(field) or "[]")
            except Exception:
                return []
        winners, losers = arr("winner_concept_ids"), arr("loser_concept_ids")
        wterms, lterms = arr("winner_terms"), arr("loser_terms")
        loser_terms_all.update(lterms)
        winner_checks = []
        for wid in winners:
            cid = wid if wid in by_id else v1_to_v11.get(wid)
            ar = next((x for x in anchor_results if x["concept_id"] == cid), None)
            winner_checks.append({
                "ref": wid,
                "resolved_concept_id": cid,
                "exists_in_registry": cid in by_id,
                "anchor_verified": bool(ar and ar["status_verdict"] == "VERIFIED_DECLARED_ANCHOR"),
                "anchor_layer": ar["anchor_layer"] if ar else None,
                "anchor_reason": ar["reason"] if ar else "not_found",
                "primary_item_id": ar["primary_item_id"] if ar else None,
                "primary_line": ar["primary_line"] if ar else None,
                "primary_path": ar["primary_path"] if ar else None,
                "primary_sha256": ar.get("actual_sha256") if ar else None,
                "stored_snippet_truncated": ar.get("stored_snippet_truncated") if ar else None,
            })
        loser_refs = []
        for lid in losers:
            row = cmap_by_v1.get(lid)
            target = v1_to_v11.get(lid) if lid not in by_id else lid
            if target and str(target).startswith("C11-"):
                target_ok = target in by_id
            else:
                target_ok = bool(row and row.get("action") in (
                    "RETAIN_AS_SUPERSEDED_BY", "RETAIN_AS_PROVENANCE_ONLY",
                    "DOWNGRADE_TO_PROVENANCE_ONLY", "RETAIN_AS_REJECT_ARCHIVE",
                ))
            loser_refs.append({
                "ref": lid,
                "resolved_concept_id": target,
                "maps_in_v1_to_v11": row is not None,
                "map_action": row.get("action") if row else None,
                "target_ok": target_ok,
            })
        canonical_set = set(canonical_names)
        canonical_norm = {norm_name(x) for x in canonical_set}
        loser_term_collisions = sorted(t for t in lterms if t in canonical_set or norm_name(t) in canonical_norm)
        winner_terms_present = sorted(t for t in wterms if t in base_text)
        winner_terms_missing = sorted(t for t in wterms if t not in base_text)
        q = c.get("regression_question", "")
        reg = reg_by_conf.get(c["conflict_id"])
        reg_expected_present = bool(reg and reg.get("expected_answer", "").strip())
        reg_pass_flag = bool(reg and str(reg.get("pass", "")).strip().lower() == "true")
        winner_targets = [x["resolved_concept_id"] for x in winner_checks if x["resolved_concept_id"]]
        duplicate_winners = sorted({x for x in winner_targets if winner_targets.count(x) > 1})
        loser_mapping_ok = all(x["target_ok"] for x in loser_refs)
        anchor_ok = bool(winner_checks) and all(x["exists_in_registry"] and x["anchor_verified"] for x in winner_checks)
        verified = (
            c.get("status") == "RESOLVED"
            and anchor_ok
            and len(winner_terms_missing) == 0
            and len(loser_term_collisions) == 0
            and loser_mapping_ok
            and bool(q.strip())
            and reg_expected_present
            and reg_pass_flag
        )
        conflict_results.append({
            "conflict_id": c["conflict_id"],
            "topic": c["topic"],
            "status": c["status"],
            "new_in_v11": c.get("new_in_v11"),
            "adjudication_basis": c.get("adjudication_basis"),
            "winner_count": len(winners),
            "winner_checks": winner_checks,
            "all_winners_verified": anchor_ok,
            "loser_concept_count": len(losers),
            "loser_concept_refs": loser_refs,
            "loser_mapping_ok": loser_mapping_ok,
            "loser_terms": lterms,
            "loser_term_canonical_collisions": loser_term_collisions,
            "winner_terms_present_in_baseline_doc": winner_terms_present,
            "winner_terms_missing_from_baseline_doc": winner_terms_missing,
            "winner_terms_all_present_in_doc": len(winner_terms_missing) == 0,
            "loser_terms_absent_from_canonical_names": len(loser_term_collisions) == 0,
            "regression_question_present": bool(q.strip()),
            "regression_expected_answer_present": reg_expected_present,
            "regression_pass_flag_true": reg_pass_flag,
            "duplicate_resolved_winners_after_map": duplicate_winners,
            "verified": verified,
            "verification_scope": "RESOLVED + winner_anchor + winner_terms_in_doc + loser_mapping + normalized loser-term collision + regression answer row",
            "full_semantic_adjudication_verified": False,
        })

    # Sample summary and audit verdicts.
    sample_rows = [r for r in anchor_results if r["in_n60_sample"]]
    sample_verified = sum(1 for r in sample_rows if r["status_verdict"] == "VERIFIED_DECLARED_ANCHOR")
    full_verified = sum(1 for r in anchor_results if r["status_verdict"] == "VERIFIED_DECLARED_ANCHOR")
    mismatches = [r for r in anchor_results if r["status_verdict"] != "VERIFIED_DECLARED_ANCHOR"]
    conflict_failed = [r for r in conflict_results if not r["verified"]]
    misd_rate_n60 = (len(sample_rows) - sample_verified) / len(sample_rows) if sample_rows else None
    misd_rate_full = (len(anchor_results) - full_verified) / len(anchor_results) if anchor_results else None
    layer_counts_all = Counter(r["anchor_layer"] for r in anchor_results)
    layer_counts_sample = Counter(r["anchor_layer"] for r in sample_rows)
    layer_verified_all = Counter(r["anchor_layer"] for r in anchor_results if r["status_verdict"] == "VERIFIED_DECLARED_ANCHOR")
    layer_verified_sample = Counter(r["anchor_layer"] for r in sample_rows if r["status_verdict"] == "VERIFIED_DECLARED_ANCHOR")
    source_mine_all = [r for r in anchor_results if r["anchor_layer"] == "source_mine"]
    source_mine_sample = [r for r in sample_rows if r["anchor_layer"] == "source_mine"]
    non_source_all = [r for r in anchor_results if r["anchor_layer"] != "source_mine"]
    non_source_sample = [r for r in sample_rows if r["anchor_layer"] != "source_mine"]
    source_mine_sample_verified = sum(1 for r in source_mine_sample if r["status_verdict"] == "VERIFIED_DECLARED_ANCHOR")
    source_mine_all_verified = sum(1 for r in source_mine_all if r["status_verdict"] == "VERIFIED_DECLARED_ANCHOR")
    non_source_sample_verified = sum(1 for r in non_source_sample if r["status_verdict"] == "VERIFIED_DECLARED_ANCHOR")
    non_source_all_verified = sum(1 for r in non_source_all if r["status_verdict"] == "VERIFIED_DECLARED_ANCHOR")
    snippet_truncated_n = sum(1 for r in anchor_results if r.get("stored_snippet_truncated"))
    snippet_full_n = sum(1 for r in anchor_results if r.get("stored_snippet_equals_full_anchor_text"))
    snippet_truncated_sample = sum(1 for r in sample_rows if r.get("stored_snippet_truncated"))
    stored_snippet_sha_matches_n = sum(1 for r in anchor_results if r.get("snippet_sha256_match"))

    sample_out = []
    for r in sample_rows:
        sample_out.append({
            "concept_id": r["concept_id"],
            "canonical_name": r["canonical_name"],
            "category": r["category"],
            "status": r["status"],
            "primary_item_id": r["primary_item_id"],
            "primary_line": r["primary_line"],
            "primary_path": r["primary_path"],
            "resolved_path": r.get("resolved_path"),
            "primary_sha256": r.get("actual_sha256"),
            "primary_snippet": r.get("recorded_snippet"),
            "full_anchor_text": r.get("full_anchor_text"),
            "primary_snippet_sha256": r.get("recorded_snippet_sha256"),
            "stored_snippet_length": r.get("recorded_snippet_length"),
            "anchor_text_length": r.get("anchor_text_length"),
            "snippet_truncated": r.get("stored_snippet_truncated"),
            "anchor_layer": r["anchor_layer"],
            "source_mine_backed": r.get("source_mine_backed"),
            "file_sha256_match": r["file_sha256_match"],
            "snippet_sha256_match": r["snippet_sha256_match"],
            "in_baseline_v11_doc": r["in_baseline_v11_doc"],
            "verdict": r["status_verdict"],
            "reason": r["reason"],
        })
    write_tsv(OUT / "306-sample-n60.tsv", sample_out)
    write_tsv(OUT / "306-full-anchor-audit.tsv", [{
        "concept_id": r["concept_id"], "canonical_name": r["canonical_name"],
        "category": r["category"], "status": r["status"], "adopt_basis": r["adopt_basis"],
        "primary_item_id": r["primary_item_id"], "primary_line": r["primary_line"],
        "primary_path": r["primary_path"], "resolved_path": r.get("resolved_path"),
        "primary_sha256": r.get("actual_sha256"), "actual_sha256": r.get("actual_sha256"),
        "primary_snippet": r.get("recorded_snippet"), "primary_snippet_sha256": r.get("recorded_snippet_sha256"),
        "full_anchor_text": r.get("full_anchor_text"),
        "stored_snippet_length": r.get("recorded_snippet_length"), "anchor_text_length": r.get("anchor_text_length"),
        "snippet_truncated": r.get("stored_snippet_truncated"),
        "anchor_layer": r["anchor_layer"], "source_mine_backed": r.get("source_mine_backed"),
        "in_n60_sample": r["in_n60_sample"],
        "path_exists": r["path_exists"], "file_sha256_match": r["file_sha256_match"],
        "snippet_sha256_match": r["snippet_sha256_match"], "in_baseline_v11_doc": r.get("in_baseline_v11_doc"),
        "verdict": r["status_verdict"], "reason": r["reason"],
    } for r in anchor_results])
    write_tsv(OUT / "21-conflicts-audit.tsv", [{
        "conflict_id": c["conflict_id"], "topic": c["topic"], "status": c["status"],
        "new_in_v11": c["new_in_v11"], "adjudication_basis": c["adjudication_basis"],
        "winner_count": c["winner_count"], "all_winners_verified": c["all_winners_verified"],
        "loser_concept_count": c["loser_concept_count"],
        "loser_term_canonical_collisions": ",".join(c["loser_term_canonical_collisions"]),
        "loser_terms_absent_from_canonical_names": c["loser_terms_absent_from_canonical_names"],
        "loser_mapping_ok": c["loser_mapping_ok"],
        "winner_terms_missing_from_baseline_doc": ",".join(c["winner_terms_missing_from_baseline_doc"]),
        "winner_terms_all_present_in_doc": c["winner_terms_all_present_in_doc"],
        "regression_question_present": c["regression_question_present"],
        "regression_expected_answer_present": c["regression_expected_answer_present"],
        "regression_pass_flag_true": c["regression_pass_flag_true"],
        "duplicate_resolved_winners_after_map": ",".join(c["duplicate_resolved_winners_after_map"]),
        "verified": c["verified"],
    } for c in conflict_results])

    governance_candidates = []
    for r in mismatches:
        governance_candidates.append({
            "candidate_id": f"GOV-T3BA-ANCHOR-{r['concept_id']}",
            "source": "truth_layer_anchor_audit",
            "proposed_change": "DOWNGRADE_OR_FIX_ANCHOR",
            "concept_id": r["concept_id"],
            "reason": r["reason"],
            "current_verdict": r["status_verdict"],
            "requires_baseline_mutation": True,
            "applied_to_baseline": False,
        })
    for c in conflict_failed:
        governance_candidates.append({
            "candidate_id": f"GOV-T3BA-CONFLICT-{c['conflict_id']}",
            "source": "truth_layer_conflict_audit",
            "proposed_change": "REOPEN_CONFLICT_AUDIT",
            "conflict_id": c["conflict_id"],
            "reason": "strict conflict v2 gate failed: " + (
                "winner_terms_missing_in_doc=" + ",".join(c["winner_terms_missing_from_baseline_doc"])
                if c["winner_terms_missing_from_baseline_doc"]
                else "anchor/loser/regression check failed"
            ),
            "requires_baseline_mutation": True,
            "applied_to_baseline": False,
        })
    if non_source_all:
        governance_candidates.append({
            "candidate_id": "GOV-T3BA-ANCHOR-LAYER-POLICY-01",
            "source": "truth_layer_anchor_audit",
            "proposed_change": "CLARIFY_NON_SOURCE_ANCHOR_LAYER_POLICY",
            "reason": f"{len(non_source_all)}/306 concepts are anchored to declared non-source layers (research_pack/t3_state/aes_policy), not the source mine; policy must state layer explicitly.",
            "all_anchor_layer_counts": dict(layer_counts_all),
            "non_source_count": len(non_source_all),
            "requires_baseline_mutation": False,
            "applied_to_baseline": False,
        })
    write_json(OUT / "governance-batch-candidates.json", with_digest({
        "schema": "T3BA-TRUTH-AUDIT-GOVERNANCE-CANDIDATES/1",
        "claim_ceiling": CLAIM,
        "generated_at_utc": ts_utc(),
        "candidates": governance_candidates,
        "count": len(governance_candidates),
        "applied_to_baseline": False,
        "note": "Candidates only; baseline-v1.1 bytes remain untouched.",
    }))

    # Card54 snapshot vs live source drift (frozen copy is authoritative for this audit).
    freeze_path = OUT / "card54-snapshot-freeze.json"
    card54_drift = None
    if freeze_path.exists():
        freeze = read_json(freeze_path)
        live_dir = Path(freeze["source_dir"])
        drift_rows = []
        for e in freeze.get("entries", []):
            live = live_dir / e["relative_path"]
            frozen = OUT / "card54-frozen-snapshot" / e["relative_path"]
            live_sha = sha256_file(live) if live.exists() else None
            frozen_sha = sha256_file(frozen) if frozen.exists() else None
            drift_rows.append({
                "relative_path": e["relative_path"],
                "frozen_sha256": frozen_sha,
                "recorded_sha256": e["sha256"],
                "live_sha256": live_sha,
                "frozen_copy_matches_recorded": frozen_sha == e["sha256"],
                "live_matches_frozen": live_sha == frozen_sha,
                "live_bytes": live.stat().st_size if live.exists() else None,
                "live_mtime_utc": datetime.datetime.fromtimestamp(
                    live.stat().st_mtime, tz=datetime.timezone.utc
                ).strftime("%Y-%m-%dT%H:%M:%SZ") if live.exists() else None,
            })
        card54_drift = with_digest({
            "schema": "T3BA-CARD54-LIVE-DRIFT/1",
            "claim_ceiling": CLAIM,
            "generated_at_utc": ts_utc(),
            "frozen_at_utc": freeze.get("frozen_at_utc"),
            "frozen_snapshot_digest": freeze.get("snapshot_digest"),
            "entries": drift_rows,
            "entry_count": len(drift_rows),
            "frozen_copy_matches_recorded": sum(1 for x in drift_rows if x["frozen_copy_matches_recorded"]),
            "live_still_matches_frozen": sum(1 for x in drift_rows if x["live_matches_frozen"]),
            "drifted_live_count": sum(1 for x in drift_rows if not x["live_matches_frozen"]),
            "drift_detected": any(not x["live_matches_frozen"] for x in drift_rows),
            "note": "Original source drifted during/after freeze; frozen copy remains authoritative and original was read-only. This proves why snapshot freeze was required.",
        })
        write_json(OUT / "card54-live-drift.json", card54_drift)

    audit = with_digest({
        "schema": "T3BA-TRUTH-LAYER-ORIGINAL-AUDIT/1",
        "claim_ceiling": CLAIM,
        "generated_at_utc": ts_utc(started),
        "registered_population": len(rows),
        "sample_protocol": {
            "seed": SEED,
            "n": len(sample_rows),
            "strata": "category x status proportional with min 1 per populated stratum",
            "stratum_population": {f"{k[0]}::{k[1]}": v for k, v in sorted(pop.items())},
            "stratum_alloc": {f"{k[0]}::{k[1]}": v for k, v in sorted(alloc.items())},
            "replacement": False,
        },
        "sample_n": len(sample_rows),
        "sample_verified": sample_verified,
        "sample_declared_anchor_verified": sample_verified,
        "sample_source_mine_backed_n": len(source_mine_sample),
        "sample_source_mine_backed_verified": source_mine_sample_verified,
        "sample_non_source_backed_n": len(non_source_sample),
        "sample_non_source_backed_verified": non_source_sample_verified,
        "sample_downgraded": len(sample_rows) - sample_verified,
        "sample_misdisposition_rate": misd_rate_n60,
        "sample_gate_le_5pct": misd_rate_n60 is not None and misd_rate_n60 <= 0.05,
        "full_census_n": len(anchor_results),
        "full_census_verified": full_verified,
        "full_census_source_mine_backed_n": len(source_mine_all),
        "full_census_source_mine_backed_verified": source_mine_all_verified,
        "full_census_non_source_backed_n": len(non_source_all),
        "full_census_non_source_backed_verified": non_source_all_verified,
        "full_census_downgraded": len(mismatches),
        "full_census_misdisposition_rate": misd_rate_full,
        "full_census_gate_le_5pct": misd_rate_full is not None and misd_rate_full <= 0.05,
        "anchor_mismatches": mismatches,
        "anchor_layer_counts_all": dict(layer_counts_all),
        "anchor_layer_counts_sample": dict(layer_counts_sample),
        "anchor_layer_verified_all": dict(layer_verified_all),
        "anchor_layer_verified_sample": dict(layer_verified_sample),
        "claim_scope": "Only source_mine layer supports 'back to source-mine originals'; non-source layers (research_pack/t3_state/aes_policy) are verified against their declared anchors, not claimed as source-mine.",
        "snippet_verification": {
            "stored_snippet_truncated_n": snippet_truncated_n,
            "stored_snippet_full_anchor_n": snippet_full_n,
            "stored_snippet_truncated_sample_n": snippet_truncated_sample,
            "stored_snippet_sha_matches_stored_n": stored_snippet_sha_matches_n,
            "note": "snippet_sha256 matches the stored (possibly truncated) primary_snippet; it is NOT a hash of the full anchor text. Both primary_snippet (may be truncated) and full_anchor_text (full extracted line/range) are stored in the audit TSVs; code does not claim full-anchor SHA equality.",
        },
        "baseline_doc_missing_concepts": [r["concept_id"] for r in anchor_results if not r.get("in_baseline_v11_doc")],
        "alias_count": len(alias_rows),
        "alias_issues": alias_issues,
        "concept_map_rows": len(cmap_rows),
        "concept_map_issues": map_issues[:50],
        "conflicts_total": len(conflicts),
        "conflicts_verified": sum(1 for c in conflict_results if c["verified"]),
        "conflicts_failed": len(conflict_failed),
        "conflict_gate_version": "STRICT_V2_WINNER_TERMS_LOSER_MAPPING_REGRESSION",
        "conflict_failed_ids": [c["conflict_id"] for c in conflict_failed],
        "conflict_details": conflict_results,
        "loser_terms_unique_from_conflicts": len(loser_terms_all),
        "governance_candidate_count": len(governance_candidates),
        "source_mine_root": str(SOURCE_MINE),
        "source_mine_exists": SOURCE_MINE.exists(),
        "card54_snapshot_live_drift": {
            "drift_detected": card54_drift["drift_detected"] if card54_drift else None,
            "drifted_live_count": card54_drift["drifted_live_count"] if card54_drift else None,
            "frozen_copy_matches_recorded": card54_drift["frozen_copy_matches_recorded"] if card54_drift else None,
            "frozen_copy_authoritative": True,
        },
        "declared_anchor_audit_pass": (
            len(sample_rows) == N_SAMPLE and len(mismatches) == 0
            and not alias_issues and not map_issues
        ),
        "source_mine_original_audit_pass": (
            len(source_mine_sample) > 0
            and source_mine_sample_verified == len(source_mine_sample)
            and source_mine_all_verified == len(source_mine_all)
        ),
        "all_pass": (
            len(sample_rows) == N_SAMPLE
            and len(mismatches) == 0
            and not alias_issues
            and not map_issues
            and len(conflict_failed) == 0
        ),
    })
    write_json(OUT / "306-source-anchor-audit.json", audit)
    write_json(OUT / "21-conflicts-audit.json", with_digest({
        "schema": "T3BA-21-CONFLICTS-AUDIT/1",
        "claim_ceiling": CLAIM,
        "generated_at_utc": ts_utc(started),
        "total": len(conflicts),
        "verified": sum(1 for c in conflict_results if c["verified"]),
        "gate_version": "STRICT_V2_WINNER_TERMS_LOSER_MAPPING_REGRESSION",
        "failed": len(conflict_failed),
        "failed_ids": [c["conflict_id"] for c in conflict_failed],
        "results": conflict_results,
        "all_pass": len(conflict_failed) == 0,
    }))

    print(json.dumps({
        "sample_n": len(sample_rows),
        "sample_verified": sample_verified,
        "sample_misdisposition_rate": misd_rate_n60,
        "full_census_verified": full_verified,
        "full_census_downgraded": len(mismatches),
        "conflicts_verified": audit["conflicts_verified"],
        "conflicts_failed": audit["conflicts_failed"],
        "alias_issues": len(alias_issues),
        "map_issues": len(map_issues),
        "all_pass": audit["all_pass"],
        "audit_digest": audit["digest"],
    }, ensure_ascii=False, indent=2))
    return 0 if audit["all_pass"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
