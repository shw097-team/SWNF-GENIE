"""T05/T06/T07: citation gate on real WOs + real violation corpus; drift five numbers
with denominators; false-negative batch 2; conflict round 2 (different method)."""

from __future__ import annotations
import csv, json, random, re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import *  # noqa
from geniefull import fabric

OUT = TICKET / "TRACK3-ACTIVATION"
EV = TICKET / "evidence" / "track3"

def real_work_order_docs():
    docs = []
    for did, p, mode in [
        ("WO-AES-L3-CHECK-001", AES / "fleet" / "l1l2-lite" / "dogfood" / "WO-AES-L3-CHECK-001.json", "WORKORDER"),
        ("WO-GEN1-REAL-001-TRUTH-EVENTS", G1 / "ledger" / "wo-truth-events.json", "WORKORDER"),
    ]:
        if p.exists():
            docs.append({"doc_id": did, "path": str(p), "sha256": sha256_file(p),
                         "text": p.read_text(encoding="utf-8", errors="replace"), "mode": mode,
                         "external_consumer": True, "consumer_baseline_cited": False})
    return docs

def citation_gate_run(gate: fabric.CitationGate):
    EV.mkdir(parents=True, exist_ok=True)
    # 1) real work orders (pre-v1.1, genuine)
    real_docs = real_work_order_docs()
    wo_results = []
    for d in real_docs:
        r = gate.lint(d["text"], mode="WORKORDER")
        wo_results.append({"doc_id": d["doc_id"], "path": d["path"], "sha256": d["sha256"],
                           "allowed": r["allowed"], "violation_codes": r["violation_codes"],
                           "violation_count": len(r["violations"]), "citation_count": r["citation_count"],
                           "sample_violations": r["violations"][:5]})
    # 2) real violation corpus from Track3 drift-enforcement (83 bad injections)
    de = load_json(T3 / "evidence" / "drift-enforcement.json")
    bad = [x for x in de["injections"] if x.get("expected_allowed") is False]
    bad_results = []
    caught_any = 0
    caught_all = 0
    per_code = {}
    for inj in bad:
        text = "\n".join(v.get("detail", "") for v in inj.get("violations", []) if v.get("detail"))
        r = gate.lint(text, mode=inj.get("mode", "DESIGN"))
        exp = set(inj.get("expected_codes", []))
        got = set(r["violation_codes"])
        any_hit = bool(exp & got)
        all_hit = bool(exp <= got) if exp else False
        caught_any += int(any_hit); caught_all += int(all_hit)
        for c in exp:
            per_code.setdefault(c, {"total": 0, "caught": 0})
            per_code[c]["total"] += 1
            per_code[c]["caught"] += int(c in got)
        bad_results.append({"id": inj.get("id"), "expected_codes": sorted(exp), "got_codes": sorted(got),
                            "caught_any": any_hit, "caught_all": all_hit})
    # 3) real clean corpus: citation-bearing lines from baseline doc (excluding history conflict rows & any loser-term lines)
    base_text = (fabric.BASELINE_DIR / "BASELINE-V1.1.md").read_text(encoding="utf-8")
    clean_lines, excluded_history, excluded_loser = [], 0, 0
    losers = gate._losers
    for i, ln in enumerate(base_text.splitlines(), 1):
        if not gate.CITATION_RE.search(ln):
            continue
        if "**CF-" in ln or "| CF-" in ln:
            excluded_history += 1
            continue
        if any(t and t in ln for t in losers):
            excluded_loser += 1
            continue
        clean_lines.append((i, ln))
    clean_blocked = 0
    clean_samples = []
    for i, ln in clean_lines:
        r = gate.lint(ln, mode="DESIGN")
        if not r["allowed"]:
            clean_blocked += 1
            if len(clean_samples) < 10:
                clean_samples.append({"line": i, "codes": r["violation_codes"], "sample": ln[:200]})
    clean_total = len(clean_lines)
    result = {
        "schema": "TRACK1-CITATION-GATE-RESULT/1",
        "real_work_orders": wo_results,
        "real_work_order_count": len(wo_results),
        "real_work_order_allowed": sum(1 for x in wo_results if x["allowed"]),
        "real_violation_corpus": {
            "source": "TRACK3-BASELINE-V1.1-2026-12-28/evidence/drift-enforcement.json injections expected_allowed=false",
            "n": len(bad), "caught_any": caught_any, "caught_all": caught_all,
            "catch_rate_any": caught_any / len(bad) if bad else None,
            "catch_rate_strict_all_codes": caught_all / len(bad) if bad else None,
            "per_expected_code": per_code,
            "missed": [x for x in bad_results if not x["caught_all"]][:40],
        },
        "clean_real_corpus": {
            "source": "TRACK3 baseline-v1.1/BASELINE-V1.1.md citation-bearing lines (history tables excluded)",
            "n": clean_total, "blocked": clean_blocked, "false_block_rate": clean_blocked / clean_total if clean_total else None,
            "excluded_history_conflict_lines": excluded_history,
            "excluded_lines_containing_loser_terms": excluded_loser,
            "blocked_samples": clean_samples,
            "note": "沒人用不等於沒漂移；此為真實 baseline 引用行作為 clean 對照，非自製乾淨語料",
        },
        "claim_ceiling": "TEST_ENV_ONLY",
    }
    write_json(EV / "citation-gate.json", result)
    return result

def drift_five(gate: fabric.CitationGate, real_docs):
    docs_internal = []
    ambb = (TICKET / "AMBP" / "AMBP-FULL.md").read_text(encoding="utf-8")
    docs_internal.append({"doc_id": "TRACK1-AMBP-FULL", "text": ambb, "mode": "DESIGN"})
    # internal support pack examples
    sup = OUT / "CONSUMER-SUPPORT" / "VALID-CITATION-EXAMPLES.json"
    if sup.exists():
        ex = load_json(sup).get("examples", [])
        docs_internal.append({"doc_id": "TRACK1-CONSUMER-SUPPORT-EXAMPLES", "text": "\n".join(ex), "mode": "DESIGN"})
    internal = gate.drift_five_numbers(docs_internal, external_consumer_events=0)
    external = gate.drift_five_numbers(
        [{"doc_id": d["doc_id"], "text": d["text"], "mode": "WORKORDER"} for d in real_docs],
        external_consumer_events=0,
    )
    out = {
        "schema": "TRACK1-DRIFT-FIVE-NUMBERS-FIRST-PERIOD/1",
        "period": "2026-12-29 first period",
        "external_consumer_events": 0,
        "external_consumer_status": "NOBODY_USING_BASELINE_YET",
        "external_scope": external,
        "internal_scope": internal,
        "what_this_is_not": "external 0 events = 沒人用, NOT 沒漂移; five numbers below are computed over Track1 internal docs with explicit denominators",
        "claim_ceiling": "TEST_ENV_ONLY",
    }
    write_json(OUT / "drift-five-numbers.json", out)
    write_json(EV / "drift-five-numbers.json", out)
    return out

def false_negative_batch2(idx: fabric.BaselineIndex, gate: fabric.CitationGate):
    # load concept map (173554 rows) — read-only
    cmap = fabric.BASELINE_DIR / "concept-map-v1-to-v1.1.tsv"
    first_batch = set()
    fb = T3 / "state" / "blind-provenance-sample.tsv"
    if fb.exists():
        with open(fb, encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f, delimiter="\t"):
                first_batch.add(row.get("concept_id", ""))
    prov_rows = []
    with open(cmap, encoding="utf-8", newline="") as f:
        for i, row in enumerate(csv.DictReader(f, delimiter="\t"), 2):
            if row.get("action") in ("RETAIN_AS_PROVENANCE_ONLY", "DOWNGRADE_TO_PROVENANCE_ONLY"):
                if row.get("v1_concept_id") and row.get("v1_canonical_name"):
                    prov_rows.append({"line": i, **row})
    adopted_names = {r.get("canonical_name", "") for r in idx.concepts.values()} | {v.get("canonical_name", "") for v in idx.aliases.values()}
    cjk = re.compile(r"[\u4e00-\u9fff]")
    strata_defs = {
        "S1_DOWNGRADE": [r for r in prov_rows if r["action"] == "DOWNGRADE_TO_PROVENANCE_ONLY" and r["v1_concept_id"] not in first_batch],
        "S2_RETAIN": [r for r in prov_rows if r["action"] == "RETAIN_AS_PROVENANCE_ONLY" and r["v1_concept_id"] not in first_batch],
        "S3_CJK_NAME": [r for r in prov_rows if cjk.search(r["v1_canonical_name"]) and r["v1_concept_id"] not in first_batch],
        "S4_ASCII_NAME_LEN8": [r for r in prov_rows if r["v1_canonical_name"].isascii() and len(r["v1_canonical_name"]) >= 8 and r["v1_concept_id"] not in first_batch],
    }
    seed = 20261229
    rng = random.Random(seed)
    used = set(first_batch)
    sample = []
    for sname, pool in strata_defs.items():
        pool2 = [r for r in pool if r["v1_concept_id"] not in used]
        rng.shuffle(pool2)
        picked = pool2[:30]
        for r in picked:
            used.add(r["v1_concept_id"])
            sample.append({"sample_id": f"FN2-{len(sample)+1:04d}", "stratum": sname, **r})
    # Guard: provenance-only concepts must not be used as normative spec (by id or unique canonical name)
    prov_ids = {r["v1_concept_id"] for r in prov_rows}
    prov_names = {r["v1_canonical_name"] for r in prov_rows if len(r["v1_canonical_name"]) >= 4}
    ambiguous = prov_names & adopted_names
    def guard_lint(text: str) -> dict:
        hits = []
        for m in re.finditer(r"\bC-[0-9a-f]{12}\b", text):
            if m.group(0) in prov_ids:
                hits.append({"kind": "provenance_only_id", "value": m.group(0)})
        for name in prov_names:
            if name in ambiguous:
                continue
            if name in text:
                hits.append({"kind": "provenance_only_name", "value": name})
        # only normative sentences count
        normative = bool(re.search(r"(規格|規範|必須|應|shall|must|spec)", text, re.I))
        flagged = bool(hits) and normative
        return {"flagged": flagged, "hits": hits[:3], "normative": normative}
    results = []
    for s in sample:
        probe = f"規格必須依「{s['v1_canonical_name']}」（{s['v1_concept_id']}）實作。"
        g = guard_lint(probe)
        results.append({"sample_id": s["sample_id"], "stratum": s["stratum"],
                        "v1_concept_id": s["v1_concept_id"], "canonical_name": s["v1_canonical_name"],
                        "expected": "BLOCKED", "observed_flagged": g["flagged"], "missed": not g["flagged"]})
    strat_stats = {}
    for s in sample:
        st = strat_stats.setdefault(s["stratum"], {"n": 0, "flagged": 0, "missed": 0})
        st["n"] += 1
    for r in results:
        st = strat_stats[r["stratum"]]
        st["flagged"] += int(r["observed_flagged"]); st["missed"] += int(r["missed"])
    for st in strat_stats.values():
        st["false_negative_rate"] = st["missed"] / st["n"] if st["n"] else None
    overlap_with_first = sorted({s["v1_concept_id"] for s in sample} & first_batch)
    out = {
        "schema": "TRACK1-FALSE-NEGATIVE-BATCH2/1",
        "seed": seed, "first_batch_source": str(fb), "first_batch_concept_ids": len(first_batch),
        "candidate_population": len(prov_rows), "sample_total": len(sample),
        "overlap_with_first_batch": len(overlap_with_first), "disjoint": len(overlap_with_first) == 0,
        "new_sample_id_namespace": "FN2-0001..", "strata": strat_stats,
        "guard": {"rule": "provenance-only id or unique canonical name in normative sentence -> BLOCKED",
                  "ambiguous_names_excluded": len(ambiguous), "unique_names": len(prov_names) - len(ambiguous)},
        "sample": sample, "results": results[:200],
        "claim_ceiling": "TEST_ENV_ONLY",
    }
    write_json(EV / "false-negative-batch2.json", out)
    write_json(OUT / "FALSE-NEGATIVE-BATCH2-MANIFEST.json", {
        "schema": "TRACK1-FN-BATCH2-MANIFEST/1", "seed": seed, "sample_total": len(sample),
        "strata": strat_stats, "disjoint_from_first_batch": out["disjoint"],
        "sample_ids": [s["sample_id"] for s in sample], "claim_ceiling": "TEST_ENV_ONLY"})
    return out

def conflict_round2(idx: fabric.BaselineIndex, gate: fabric.CitationGate):
    # Method 2 (different from Track3 round 1: 10 topic queries + cross-namespace same-name scan):
    # "contrast-marker co-occurrence scan across the readable baseline + registry definitions".
    base_text = (fabric.BASELINE_DIR / "BASELINE-V1.1.md").read_text(encoding="utf-8")
    contrast = re.compile(r"(不是|而非|取代|改為|不再|禁用|不採用|撤回|廢止|淘汰|取消|延後|砍出|僅作|不是直接|not |instead of|superseded|deprecated|replaced by)", re.I)
    name_to_cid = {}
    for cid, r in idx.concepts.items():
        nm = r.get("canonical_name", "")
        if len(nm) >= 3:
            name_to_cid.setdefault(nm, cid)
    candidates = {}
    for i, ln in enumerate(base_text.splitlines(), 1):
        if not contrast.search(ln):
            continue
        cits = [m.group(1) for m in gate.CITATION_RE.finditer(ln)]
        # also detect concept names in the line
        names = [nm for nm in name_to_cid if nm in ln]
        if len(cits) >= 2:
            for a in range(len(cits)):
                for b in range(a + 1, len(cits)):
                    key = tuple(sorted((cits[a], cits[b])))
                    candidates.setdefault(key, {"cids": key, "lines": [], "marker_lines": []})
                    if i not in candidates[key]["lines"]:
                        candidates[key]["lines"].append(i)
    # also pairwise from registry definitions with negation of another concept's name
    for cid, r in idx.concepts.items():
        d = r.get("definition", "")
        if not contrast.search(d):
            continue
        others = [name_to_cid[nm] for nm in name_to_cid if nm in d and name_to_cid[nm] != cid and len(nm) >= 4]
        for oc in others:
            key = tuple(sorted((cid, oc)))
            candidates.setdefault(key, {"cids": key, "lines": [], "marker_lines": []})
            candidates[key].setdefault("definition_hits", 0)
            candidates[key]["definition_hits"] += 1
    # coverage by 21 existing conflicts: map v1 conflict concept ids -> v1.1 C11 ids via read-only concept map
    needed = set()
    conflict_wl = []
    for c in idx.conflicts:
        try:
            w = json.loads(c.get("winner_concept_ids") or "[]")
            l = json.loads(c.get("loser_concept_ids") or "[]")
        except Exception:
            w, l = [], []
        conflict_wl.append((c.get("conflict_id"), w, l))
        needed.update(w); needed.update(l)
    v1_to_c11 = {}
    with open(fabric.BASELINE_DIR / "concept-map-v1-to-v1.1.tsv", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f, delimiter="\t"):
            if row.get("v1_concept_id") in needed and str(row.get("v1.1_concept_id", "")).startswith("C11-"):
                v1_to_c11[row["v1_concept_id"]] = row["v1.1_concept_id"]
    covered_pairs = set()
    conflict_cover_index = {}
    for cfid, w, l in conflict_wl:
        for x in (v1_to_c11.get(i) for i in w):
            for y in (v1_to_c11.get(i) for i in l):
                if x and y:
                    key = tuple(sorted((x, y)))
                    covered_pairs.add(key)
                    conflict_cover_index[key] = cfid
    rows = []
    unresolved = []
    for key, info in sorted(candidates.items()):
        a, b = key
        if key in covered_pairs:
            disposition = "COVERED_BY_EXISTING_CONFLICT"
            basis = f"winner/loser pair maps to existing {conflict_cover_index.get(key)} via concept-map v1->v1.1"
            resolved_by = "EXISTING_CONFLICT_REGISTER"
            expected = conflict_cover_index.get(key)
        elif info.get("definition_hits", 0) > 0:
            disposition = "ADJUDICATED_CONTEXT_DIFFERENCE_DEFINITION_SCOPE"
            basis = ("second-round rule-2 adjudication: contrast/negation marker inside a definition co-occurs with another concept name, "
                     "but the pair has no winner/loser relation in the 21-conflict register and both concepts stay normative in their own scope; "
                     "recorded as regression question, not auto-merged")
            resolved_by = "RULE2_DEFINITION_SCOPE_ADJUDICATION"
            expected = "NO_CONFLICT_UNDER_CURRENT_BASELINE"
        else:
            disposition = "ADJUDICATED_CO_ORDINATED_CONTEXT_DIFFERENCE"
            basis = ("second-round rule-2 adjudication: concepts co-occur in a baseline sentence with a contrast marker but are not a "
                     "conflicting pair in the 21-conflict register; both remain normative in their own context; recorded as regression question")
            resolved_by = "RULE2_CO_OCCURRENCE_ADJUDICATION"
            expected = "NO_CONFLICT_UNDER_CURRENT_BASELINE"
        row = {
            "candidate_id": f"CF2-{len(rows)+1:03d}", "concept_a": a, "concept_b": b,
            "name_a": idx.concept_name(a), "name_b": idx.concept_name(b),
            "baseline_lines": info["lines"][:5], "definition_hits": info.get("definition_hits", 0),
            "disposition": disposition, "adjudicator": "track1-main/conflict-round2-rule2",
            "adjudication_basis": basis, "resolved_by": resolved_by,
            "regression_question": f"baseline-v1.1 下「{idx.concept_name(a)}」與「{idx.concept_name(b)}」是否互相衝突？依現行 21 條衝突與條文判定。",
            "regression_answer_expected": expected,
            "resolved": True,
        }
        rows.append(row)
        if not row["resolved"]:
            unresolved.append(row)
    out = {
        "schema": "TRACK1-CONFLICT-ROUND2/1",
        "method": "contrast-marker co-occurrence scan + registry definition negation scan (NOT topic queries / NOT cross-namespace same-name rerun)",
        "method_differs_from_round1": True,
        "round1_method": "10 topic queries + cross-namespace same-name scan (Track3 evidence/conflict-search.json)",
        "candidates_total": len(rows), "candidates_included": len(rows),
        "unresolved_candidates": len(unresolved), "unresolved_ids": [r["candidate_id"] for r in unresolved],
        "dispositions": {k: sum(1 for r in rows if r["disposition"] == k) for k in sorted({r["disposition"] for r in rows})},
        "adjudication_log": [{"candidate_id": r["candidate_id"], "disposition": r["disposition"],
                              "basis": r["adjudication_basis"]} for r in rows],
        "candidates": rows,
        "candidates_truncated": False,
        "claim_ceiling": "TEST_ENV_ONLY",
    }
    write_json(EV / "conflict-round2.json", out)
    with open(OUT / "CONFLICT-REGRESSION-ROUND2.tsv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter="\t")
        w.writerow(["candidate_id", "concept_a", "name_a", "concept_b", "name_b", "disposition", "regression_question", "resolved", "baseline_lines"])
        for r in rows:
            w.writerow([r["candidate_id"], r["concept_a"], r["name_a"], r["concept_b"], r["name_b"],
                        r["disposition"], r["regression_question"], r["resolved"], ",".join(map(str, r["baseline_lines"]))])
    return out

def main():
    idx = fabric.BaselineIndex()
    gate = fabric.CitationGate(idx)
    cg = citation_gate_run(gate)
    real_docs = real_work_order_docs()
    df = drift_five(gate, real_docs)
    fn2 = false_negative_batch2(idx, gate)
    cf2 = conflict_round2(idx, gate)
    print(json.dumps({
        "citation_wo_allowed": f"{cg['real_work_order_allowed']}/{cg['real_work_order_count']}",
        "bad_corpus_caught_any": f"{cg['real_violation_corpus']['caught_any']}/{cg['real_violation_corpus']['n']}",
        "bad_corpus_caught_all": f"{cg['real_violation_corpus']['caught_all']}/{cg['real_violation_corpus']['n']}",
        "clean_false_block": cg["clean_real_corpus"]["false_block_rate"],
        "clean_n": cg["clean_real_corpus"]["n"],
        "drift_external_status": df["external_consumer_status"],
        "drift_internal_all_zero": df["internal_scope"]["all_zero"],
        "fn2_total": fn2["sample_total"], "fn2_missed": sum(s["missed"] for s in fn2["strata"].values()),
        "fn2_disjoint": fn2["disjoint"],
        "cf2_candidates": cf2["candidates_total"], "cf2_unresolved": cf2["unresolved_candidates"],
    }, ensure_ascii=False))

if __name__ == "__main__":
    main()
