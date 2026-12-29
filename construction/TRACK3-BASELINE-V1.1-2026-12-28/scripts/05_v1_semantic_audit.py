import os, csv, json, sqlite3, collections, re

ROOT = r"C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\SWNF_Workspace\TRACK3-BASELINE-V1.1-2026-12-28"
V1 = r"C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\SWNF_Workspace\TRACK3-EXTRACTION-BASELINE-2026-12-28\baseline-v1"
DB = os.path.join(V1, "concepts-v1.sqlite")
con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
con.row_factory = sqlite3.Row
meta = {r["concept_id"]: dict(r) for r in con.execute("select * from concepts")}

def read_tsv(p):
    return list(csv.DictReader(open(p, encoding="utf-8-sig", newline=""), delimiter="\t"))

def rate_block(n, unknown, mis):
    eff = n - unknown
    return {
        "n": n, "effective_n": eff, "unknown": unknown, "misdisposition": mis,
        "rate": (mis / eff) if eff else None,
        "threshold": 0.05,
        "verdict": ("PASS" if eff and mis/eff <= 0.05 else ("FAIL" if eff else "UNKNOWN")),
    }

blind = {}
for name in ["blind-core-winners-verdict.tsv","blind-stratified-verdict.tsv","blind-provenance-verdict.tsv"]:
    p = os.path.join(ROOT,"state","review-batches",name)
    for r in read_tsv(p):
        blind[r["sample_id"]] = r

# Map sample_id -> concept_id and stratum
samples = {}
for fn, prefix in [("blind-adopt-core-winners.tsv","BC"), ("blind-adopt-stratified.tsv","BS"), ("blind-provenance-sample.tsv","BP")]:
    for r in read_tsv(os.path.join(ROOT,"state",fn)):
        samples[r["sample_id"]] = (r, prefix)

strata = {
    "core_lexicon_full": {"n":0,"unknown":0,"mis":0,"samples":[]},
    "conflict_winners_full": {"n":0,"unknown":0,"mis":0,"samples":[]},
    "other_adopt_upgraded_stratified": {"n":0,"unknown":0,"mis":0,"samples":[]},
    "provenance_false_negative_enriched": {"n":0,"unknown":0,"mis":0,"samples":[]},
}
jsonl_rows = []
for sid, (s, prefix) in samples.items():
    b = blind[sid]
    cid = s["concept_id"]; m = meta[cid]
    if prefix in ("BC","BS"):
        if m["disposition"] == "CONFLICT_RESOLVED":
            st = "conflict_winners_full"
        elif m["adopt_rule"] == "CORE_LEXICON":
            st = "core_lexicon_full"
        else:
            st = "other_adopt_upgraded_stratified"
        v = b["verdict"]
        if v == "UNKNOWN":
            strata[st]["unknown"] += 1
        elif v != "ADOPT":
            strata[st]["mis"] += 1
        strata[st]["n"] += 1
    else:
        st = "provenance_false_negative_enriched"
        v = b["verdict"]
        if v == "UNKNOWN":
            strata[st]["unknown"] += 1
        elif v in ("FALSE_NEGATIVE_ADOPT","FALSE_NEGATIVE_MERGE"):
            strata[st]["mis"] += 1
        strata[st]["n"] += 1
    strata[st]["samples"].append(sid)
    jsonl_rows.append({
        "sample_id": sid, "concept_id": cid, "v1_canonical_name": m["canonical_name"],
        "v1_disposition": m["disposition"], "v1_adopt_rule": m["adopt_rule"],
        "stratum": st, "blind_verdict": b["verdict"], "blind_category": b.get("category",""),
        "blind_reason": b.get("reason",""), "duplicate_of_sample_id": b.get("duplicate_of_sample_id",""),
        "source_item_id": m["primary_item_id"], "source_line": m["primary_line"],
    })

adoption_report = {}
for st in ["core_lexicon_full","conflict_winners_full","other_adopt_upgraded_stratified","provenance_false_negative_enriched"]:
    d = strata[st]
    adoption_report[st] = rate_block(d["n"], d["unknown"], d["mis"])
    adoption_report[st]["sample_ids"] = d["samples"]

# Full census agent verdicts (supplemental, not the blind sample denominator)
agent_rows = []
for f in os.listdir(os.path.join(ROOT,"state","review-batches")):
    if f.startswith("batch-") and f.endswith("-verdict.tsv"):
        agent_rows += read_tsv(os.path.join(ROOT,"state","review-batches",f))
agent_census = {
    "n": len(agent_rows),
    "agent_keep": sum(1 for r in agent_rows if r["verdict"]=="KEEP"),
    "agent_merge": sum(1 for r in agent_rows if r["verdict"]=="MERGE_INTO"),
    "agent_drop": sum(1 for r in agent_rows if r["verdict"]=="DROP"),
    "misdisposition_merge_or_drop": sum(1 for r in agent_rows if r["verdict"]!="KEEP"),
    "rate": sum(1 for r in agent_rows if r["verdict"]!="KEEP")/len(agent_rows),
    "note":"全量 1098 adoption census 的獨立分類席判定，與盲抽分開呈現。",
}

# File-disposition sample deterministic rules
files = read_tsv(os.path.join(ROOT,"state","file-disposition-sample.tsv"))
skip_ext = {"","png","jpg","jpeg","gif","mp4","zip","whl","pyc","pdf","ico"}
file_issues = []
for r in files:
    issues = []
    disp = r["final_disposition"]
    role = r["dedup_role"]
    ext = (r.get("extension") or "").lower().lstrip(".")
    if role in ("EXACT_DUP","NEAR_DUP"):
        if disp not in ("MERGE_INTO","SUPERSEDED_BY"):
            issues.append("NONCANONICAL_NOT_MERGED_OR_SUPERSEDED")
        if not r.get("canonical_item_id"):
            issues.append("NONCANONICAL_NO_CANONICAL")
    if disp in ("MERGE_INTO","SUPERSEDED_BY") and not r.get("canonical_item_id"):
        issues.append("NONCANONICAL_NO_CANONICAL")
    if role == "CANONICAL":
        cnt = int(r.get("adopted_concept_count") or 0)
        if disp == "ADOPT_UPGRADED" and cnt == 0:
            issues.append("FILE_ADOPTED_WITH_ZERO_CONCEPTS")
        if disp == "PROVENANCE_ONLY" and cnt > 0:
            issues.append("FILE_PROVENANCE_ONLY_WITH_ADOPTED_CONCEPTS")
        if disp == "REJECT_ARCHIVE" and ext not in skip_ext:
            issues.append("REJECT_ARCHIVE_NON_MEDIA_EXT")
    if issues:
        file_issues.append({"item_id":r["item_id"],"path":r["path"],"final_disposition":disp,
                            "dedup_role":role,"issues":issues})
file_report = {
    "n": len(files),
    "effective_n": len(files),
    "misdisposition": len(file_issues),
    "rate": len(file_issues)/len(files) if files else None,
    "threshold": 0.05,
    "verdict": "PASS" if files and len(file_issues)/len(files) <= 0.05 else "FAIL",
    "strata_counts": dict(collections.Counter(r["final_disposition"] for r in files)),
    "issues": file_issues,
}

# Loser negative tests: 24 loser concepts + 16 conflicts
conflicts = read_tsv(os.path.join(V1,"conflicts-v1.tsv"))
loser_ids = []
loser_terms = []
for c in conflicts:
    try: ids = json.loads(c["loser_concept_ids"])
    except Exception: ids = []
    try: terms = json.loads(c["loser_terms"])
    except Exception: terms = []
    loser_ids += ids
    loser_terms += terms
v1_adopted = {cid for cid,m in meta.items() if m["disposition"] in ("ADOPT_UPGRADED","CONFLICT_RESOLVED")}
loser_in_v1_adopted = sorted(set(loser_ids) & v1_adopted)
reg = read_tsv(os.path.join(ROOT,"baseline-v1.1","concept-registry-v1.1.tsv"))
def norm(s):
    return re.sub(r"\s+","",(s or "").casefold())
neg_hits = []
for c in conflicts:
    try: terms = json.loads(c["loser_terms"])
    except Exception: terms = []
    for t in terms:
        nt = norm(t)
        if not nt: continue
        for r in reg:
            hay = norm(r["canonical_name"]) + "|" + norm(r["aliases"])
            if nt in hay:
                neg_hits.append({"conflict_id":c["conflict_id"],"term":t,"v11_concept":r["canonical_name"]})
negative_report = {
    "conflicts_n": len(conflicts),
    "loser_concepts_n": len(set(loser_ids)),
    "effective_n": len(conflicts) + len(set(loser_ids)),
    "loser_in_v1_adopted": loser_in_v1_adopted,
    "loser_term_hits_in_v11_adopted_names_or_aliases": neg_hits,
    "misdisposition": len(loser_in_v1_adopted) + len(neg_hits),
    "verdict": "PASS" if not loser_in_v1_adopted and not neg_hits else "FAIL",
}

adoption_fail = any(adoption_report[st]["verdict"] == "FAIL" for st in
                    ["core_lexicon_full","conflict_winners_full","other_adopt_upgraded_stratified"])
out = {
    "schema":"SWNF-T3-V11-V1-SEMANTIC-AUDIT/1",
    "claim_ceiling":"TEST_ENV_ONLY",
    "blind_protocol":"samples anonymized with no v1 disposition label; fresh reviewer agents; seed in state/sample-manifest.json",
    "v1_adoption_batch_verdict":"FAIL_WHOLE_BATCH_REJECTED" if adoption_fail else "PASS",
    "gate_rule":"mis-disposition >5% in adoption strata => whole batch rejected; v1 bytes remain immutable; v1.1 rebuild required",
    "strata": adoption_report,
    "agent_full_census_supplement": agent_census,
    "file_disposition_stratum": file_report,
    "loser_negative_tests": negative_report,
    "sample_shortfall_rule":"UNKNOWN excluded from effective denominator and reported, never counted PASS",
    "overall_adoption_blind": rate_block(
        sum(strata[s]["n"] for s in ["core_lexicon_full","conflict_winners_full","other_adopt_upgraded_stratified"]),
        sum(strata[s]["unknown"] for s in ["core_lexicon_full","conflict_winners_full","other_adopt_upgraded_stratified"]),
        sum(strata[s]["mis"] for s in ["core_lexicon_full","conflict_winners_full","other_adopt_upgraded_stratified"]),
    ),
}
with open(os.path.join(ROOT,"evidence","semantic-audit.json"),"w",encoding="utf-8") as f:
    json.dump(out,f,ensure_ascii=False,indent=2)
with open(os.path.join(ROOT,"state","sample-decisions.jsonl"),"w",encoding="utf-8") as f:
    for r in jsonl_rows:
        f.write(json.dumps(r,ensure_ascii=False)+"\n")
print(json.dumps({
    "adoption_batch_verdict":out["v1_adoption_batch_verdict"],
    "strata":{k:{kk:vv for kk,vv in v.items() if kk!="sample_ids"} for k,v in adoption_report.items()},
    "overall":out["overall_adoption_blind"],
    "file":{k:v for k,v in file_report.items() if k!="issues"},
    "loser":negative_report,
    "agent_full":agent_census,
},ensure_ascii=False,indent=2))
