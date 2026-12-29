"""T04: Track3 consumer support pack + blind answer drill (baseline only)."""

from __future__ import annotations
import csv, json, random, re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import *  # noqa
from geniefull import fabric

OUT = TICKET / "TRACK3-ACTIVATION"
SUP = OUT / "CONSUMER-SUPPORT"
BLIND = OUT / "BLIND-ANSWER-DRILL"

def build_consumer_pack(idx: fabric.BaselineIndex, gate: fabric.CitationGate):
    SUP.mkdir(parents=True, exist_ok=True)
    # 1) 306 concept classification index
    with open(SUP / "CONCEPT-CLASSIFICATION-INDEX.tsv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter="\t")
        w.writerow(["concept_id", "canonical_name", "category", "namespace", "concept_type", "trace_chapter",
                    "version_digest", "primary_locator", "closed_loop_path"])
        for cid, r in sorted(idx.concepts.items()):
            w.writerow([cid, r.get("canonical_name", ""), r.get("category", ""), r.get("namespace", ""),
                        r.get("concept_type", ""), r.get("trace_chapter", ""), r.get("version_digest", ""),
                        f"{r.get('primary_item_id','')}:{r.get('primary_line','')}", r.get("closed_loop_path", "")])
    cats, ns = {}, {}
    for r in idx.concepts.values():
        cats[r.get("category", "")] = cats.get(r.get("category", ""), 0) + 1
        ns[r.get("namespace", "")] = ns.get(r.get("namespace", ""), 0) + 1
    write_json(SUP / "CATEGORY-SUMMARY.json", {
        "schema": "TRACK1-T3-CONSUMER-CATEGORY-SUMMARY/1", "total_concepts": idx.concept_count,
        "by_category": cats, "by_namespace": ns, "claim_ceiling": "TEST_ENV_ONLY",
    })
    # 2) 21 conflict register (entry口径)
    with open(SUP / "CONFLICT-REGISTER.tsv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter="\t")
        cols = ["conflict_id", "topic", "winner_terms", "loser_terms", "status", "regression_question",
                "winner_concept_ids", "loser_concept_ids", "adjudication_basis", "new_in_v11"]
        w.writerow(cols)
        for c in idx.conflicts:
            w.writerow([c.get(k, "") for k in cols])
    statuses = {}
    for c in idx.conflicts:
        statuses[c.get("status", "")] = statuses.get(c.get("status", ""), 0) + 1
    write_json(SUP / "CONFLICT-SUMMARY.json", {
        "schema": "TRACK1-T3-CONFLICT-SUMMARY/1", "conflicts_total": len(idx.conflicts),
        "statuses": statuses, "unresolved": sum(1 for c in idx.conflicts if c.get("status") != "RESOLVED"),
        "claim_ceiling": "TEST_ENV_ONLY",
    })
    # 3) loser vocabulary list
    losers = sorted(set(idx.loser_terms))
    (SUP / "LOSER-VOCABULARY.txt").write_text("\n".join(losers) + "\n", encoding="utf-8")
    write_json(SUP / "LOSER-VOCABULARY.json", {
        "schema": "TRACK1-T3-LOSER-VOCABULARY/1", "count": len(losers), "terms": losers,
        "source": "baseline-v1.1/conflicts-v1.1.tsv loser_terms", "claim_ceiling": "TEST_ENV_ONLY",
    })
    # 4) citation format
    fmt = """# Consumer Citation Format — TRACK1 / WO-CITATION-V1

Baseline: `baseline-v1.1` | pack digest `sha256:80472a081d961ea1f811ca2cc6c3e2aa1e59f8737e355a82b20b812dbc343a89`
Accepted citation digests: `v1:sha256:739405603b835538a87647b9bafab5b027e8522b59e428a4de769189879a12f5` or `sha256:80472a081d961ea1f811ca2cc6c3e2aa1e59f8737e355a82b20b812dbc343a89`.

Inline citation: `[C11-xxxxxxxxxxxx|locator|baseline-v1.1|v1:sha256:7394...full...]`

Work order / design header MUST include:
- `baseline_version=baseline-v1.1`
- `version_digest=...`
- `concept_id=C11-...` (or inline citations)
- `locator=<primary_item_id>:<primary_line>`
- `claim_ceiling=TEST_ENV_ONLY`

Forbidden as normative: direct source-mine paths, discussion drafts, loser terms / sealed aliases, out-of-baseline concepts, wrong digest, empty citation slots.
Source mine trace only via `PROVENANCE_CHANNEL + TRACE-ID`.
"""
    (SUP / "CITATION-FORMAT.md").write_text(fmt, encoding="utf-8")
    # 5) example citations from real baseline
    examples = []
    base_text = (fabric.BASELINE_DIR / "BASELINE-V1.1.md").read_text(encoding="utf-8")
    for m in gate.CITATION_RE.finditer(base_text):
        if len(examples) >= 8:
            break
        if m.group(1) in idx.concepts:
            examples.append(m.group(0))
    write_json(SUP / "VALID-CITATION-EXAMPLES.json", {"examples": examples, "claim_ceiling": "TEST_ENV_ONLY"})
    write_json(SUP / "PACK-MANIFEST.json", {
        "schema": "TRACK1-T3-CONSUMER-SUPPORT-PACK/1",
        "pack_id": "TRACK1-T3-CONSUMER-SUPPORT-2026-12-29",
        "files": sorted(p.name for p in SUP.iterdir() if p.is_file()),
        "concepts": idx.concept_count, "conflicts": len(idx.conflicts), "losers": len(losers),
        "claim_ceiling": "TEST_ENV_ONLY",
    })
    return {"concepts": idx.concept_count, "conflicts": len(idx.conflicts), "losers": len(losers)}


def blind_answer_drill(idx: fabric.BaselineIndex, gate: fabric.CitationGate):
    BLIND.mkdir(parents=True, exist_ok=True)
    base_text = (fabric.BASELINE_DIR / "BASELINE-V1.1.md").read_text(encoding="utf-8")
    lines = base_text.splitlines()
    # Choose 15 real concepts (3 per family) whose canonical name appears on a cited line.
    chosen = []
    for fam in ("PAVE", "IOEL", "CAME", "SPFR", "LAFE"):
        n = 0
        for cid, r in sorted(idx.concepts.items()):
            if r.get("category") != fam:
                continue
            name = r.get("canonical_name", "")
            if len(name) < 3:
                continue
            found_line = None
            for ln in lines:
                if name in ln and gate.CITATION_RE.search(ln):
                    if "CF-" in ln:
                        continue
                    found_line = ln
                    break
            if found_line:
                chosen.append({
                    "question_id": f"BD-FAM-{len(chosen)+1:02d}",
                    "question": f"依 baseline-v1.1，〈{name}〉的現行定義與角色是什麼？（只准引基線）",
                    "expected_concept_ids": [cid],
                    "expected_keyword": name,
                    "family": fam,
                })
                n += 1
                if n >= 3:
                    break
    # Choose 3 conflict-winner questions answerable by finding winners in baseline text.
    kw_specs = [
        ("BD-CONF-01", "現行政策引擎的執法面是什麼？", ["C11-6f09fdbc3749", "C11-d822c6819c39"], "執法面"),
        ("BD-CONF-02", "五件家族中的 CAME 五層規矩與寫入閘是什麼？", ["C11-cdb87f897d9b"], "CAME"),
        ("BD-CONF-03", "第二席 checker 過門的現行要求是什麼？", ["C11-bc9ffcb851d8"], "第二席"),
    ]
    for qid, q, cids, kw in kw_specs:
        if all(cid in idx.concepts for cid in cids):
            chosen.append({"question_id": qid, "question": q, "expected_concept_ids": cids,
                           "expected_keyword": kw, "family": "CONFLICT"})
    answer_key = {"schema": "TRACK1-BLIND-ANSWER-KEY/1", "questions": chosen, "claim_ceiling": "TEST_ENV_ONLY"}
    key_path = BLIND / "ANSWER-KEY-SEALED.json"
    write_json(key_path, answer_key)
    key_sha = sha256_file(key_path)
    write_json(BLIND / "ANSWER-KEY-SEAL.RECEIPT.json", {
        "schema": "TRACK1-BLIND-ANSWER-KEY-SEAL-RECEIPT/1",
        "sealed_before_run": True, "answer_key_path": str(key_path),
        "answer_key_sha256": key_sha, "questions": len(chosen),
        "claim_ceiling": "TEST_ENV_ONLY",
    })

    # Blind answerer: receives ONLY baseline text + questions (no TSV, no key, no source mine).
    def answer_question(q: dict, base_only_text: str) -> dict:
        question = q["question"]
        m = re.search(r"〈([^〉]+)〉", question)
        keywords = []
        if m:
            keywords.append(m.group(1))
        # derive search terms from the question text alone (blind to answer key)
        for tok in re.findall(r"[A-Za-z][A-Za-z0-9+\-]{1,}", question):
            keywords.append(tok)
        for run in re.findall(r"[\u4e00-\u9fff]{2,}", question):
            for L in range(min(7, len(run)), 1, -1):
                for i in range(0, len(run) - L + 1):
                    keywords.append(run[i:i+L])
        keywords = list(dict.fromkeys(keywords))
        best = None
        best_score = 0
        for ln in base_only_text.splitlines():
            if not gate.CITATION_RE.search(ln):
                continue
            if "CF-" in ln:  # conflict tables are historical/superseded quotes; skip for blind consumer answer
                continue
            score = sum(len(k) for k in keywords if k in ln)
            if score > best_score:
                best_score, best = score, ln
        if best is None:
            return {"question_id": q["question_id"], "answer_excerpt": "", "citations": [],
                    "failure": "NO_BASELINE_MATCH"}
        cits = []
        for cm in gate.CITATION_RE.finditer(best):
            cits.append({"concept_id": cm.group(1), "locator": cm.group(2),
                         "baseline_version": cm.group(3), "digest": cm.group(4)})
        return {"question_id": q["question_id"], "answer_excerpt": best.strip()[:600], "citations": cits}

    questions_only = [{"question_id": q["question_id"], "question": q["question"]} for q in chosen]
    answers = [answer_question(q, base_text) for q in questions_only]
    write_json(BLIND / "QUESTIONS.json", {"questions": questions_only, "claim_ceiling": "TEST_ENV_ONLY"})
    write_json(BLIND / "BLIND-ANSWERS.json", {"answers": answers, "input_surface": "BASELINE-V1.1.md only",
                                              "claim_ceiling": "TEST_ENV_ONLY"})
    # Score after answers frozen
    ans_sha = sha256_file(BLIND / "BLIND-ANSWERS.json")
    key = {q["question_id"]: q for q in chosen}
    results = []
    for a in answers:
        k = key[a["question_id"]]
        cited_ok = [c["concept_id"] in k["expected_concept_ids"] for c in a["citations"]]
        citations_valid = all(
            not gate.lint_citation(c["concept_id"], c["locator"], c["baseline_version"], c["digest"])
            for c in a["citations"]
        ) if a["citations"] else False
        text_ok = k["expected_keyword"] in a.get("answer_excerpt", "")
        ok = bool(a["citations"]) and any(cited_ok) and citations_valid and text_ok
        results.append({"question_id": a["question_id"], "ok": ok,
                        "cited_expected": any(cited_ok), "citations_valid": citations_valid,
                        "answer_sha256": sha256_json(a)})
    passed = sum(1 for r in results if r["ok"])
    score = {
        "schema": "TRACK1-BLIND-ANSWER-SCORE/1",
        "questions": len(chosen), "passed": passed, "failed": len(chosen) - passed,
        "all_pass": passed == len(chosen), "answer_key_sha256": key_sha,
        "blind_answers_sha256": ans_sha,
        "revealed_after_freeze": True,
        "input_surface": "baseline-v1.1/BASELINE-V1.1.md only (no registry TSV, no source mine, no answer key)",
        "respondent_type": "DETERMINISTIC_SCRIPT_RETRIEVAL_HARNESS (mechanical drill, not an independent human/LLM consumer)",
        "respondent_note": "答案卷先封；答題器只讀 BASELINE-V1.1.md 以關鍵詞檢索取引用行；屬機械盲答演練，不冒充真人/跨模型消費者盲測",
        "results": results, "claim_ceiling": "TEST_ENV_ONLY",
    }
    write_json(BLIND / "SCORE.json", score)
    write_json(TICKET / "evidence" / "track3" / "blind-answer.json", score)
    return score


def main():
    idx = fabric.BaselineIndex()
    gate = fabric.CitationGate(idx)
    pack = build_consumer_pack(idx, gate)
    score = blind_answer_drill(idx, gate)
    print(json.dumps({"pack": pack, "blind": {k: score[k] for k in ("questions", "passed", "failed", "all_pass")}}, ensure_ascii=False))

if __name__ == "__main__":
    main()
