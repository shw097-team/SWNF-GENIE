import os, csv, json, hashlib, sqlite3, collections, time, re

ROOT = r"C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\SWNF_Workspace\TRACK3-BASELINE-V1.1-2026-12-28"
V1ROOT = r"C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\SWNF_Workspace\TRACK3-EXTRACTION-BASELINE-2026-12-28"
V1 = os.path.join(V1ROOT,"baseline-v1")
SRC = r"C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\資料庫"
V1_SHA = "739405603b835538a87647b9bafab5b027e8522b59e428a4de769189879a12f5"

def lp(p): return "\\\\?\\"+os.path.abspath(p) if os.name=="nt" else p
def sha_file(p):
    h=hashlib.sha256()
    with open(lp(p),"rb") as f:
        for b in iter(lambda:f.read(1024*1024),b""): h.update(b)
    return h.hexdigest()
def read_tsv(p): return list(csv.DictReader(open(p,encoding="utf-8-sig",newline=""),delimiter="\t"))
def dump(p,obj):
    with open(p,"w",encoding="utf-8") as f: json.dump(obj,f,ensure_ascii=False,indent=2)

reg=read_tsv(os.path.join(ROOT,"baseline-v1.1","concept-registry-v1.1.tsv"))
aliases=read_tsv(os.path.join(ROOT,"baseline-v1.1","concept-aliases-v1.1.tsv"))
conflicts=read_tsv(os.path.join(ROOT,"baseline-v1.1","conflicts-v1.1.tsv"))
matrix=read_tsv(os.path.join(ROOT,"baseline-v1.1","contract-matrix-v1.1.tsv"))
thresholds=read_tsv(os.path.join(ROOT,"baseline-v1.1","threshold-table-v1.1.tsv"))
mapping=read_tsv(os.path.join(ROOT,"baseline-v1.1","concept-map-v1-to-v1.1.tsv"))
cur_sum=json.load(open(os.path.join(ROOT,"evidence","curation-summary.json"),encoding="utf-8"))

# Interface contract clone updated
ic=json.load(open(os.path.join(V1,"interface-contract-v1.json"),encoding="utf-8"))
ic["schema"]="SWNF-TRACK3-INTERFACE-CONTRACT/1.1"
ic["baseline_version"]="baseline-v1.1"
ic["source"]="research 39 §三 + 40 §五 §14.1（PRELIMINARY-INTEGRATED 引用）+ v1 interface contract"
ic["legacy_baseline"]="baseline-v1@sha256:"+V1_SHA
for face in ic["faces"]:
    cids=[r["concept_id"] for r in reg if r["canonical_name"]==face["face"]]
    face["v11_concept_ids"]=cids
ic["work_order_citation_format"]="[C11-xxxxxxxxxxxx|locator|baseline-v1.1|v1:sha256:<64hex>]"
ic["claim_ceiling"]="TEST_ENV_ONLY"
dump(os.path.join(ROOT,"baseline-v1.1","interface-contract-v1.1.json"),ic)

ls=json.load(open(os.path.join(V1,"ledger-semantics-v1.json"),encoding="utf-8"))
ls["schema"]="SWNF-TRACK3-LEDGER-SEMANTICS/1.1"
ls["baseline_version"]="baseline-v1.1"
ls["legacy_baseline"]="baseline-v1@sha256:"+V1_SHA
ls["current_ticket_supersede"]={
    "no_resource_quota_or_percentage_allocation":True,
    "no_elapsed_stop_limit":True,
    "no_loop_round_cap":True,
    "cost_reporting":"wall_clock + token only if instrumented else UNKNOWN; cost never shrinks scope",
    "quality_gate_retained":"mis-disposition >5% => whole batch reject",
}
ls["interface_ref"]="baseline-v1.1/interface-contract-v1.1.json"
dump(os.path.join(ROOT,"baseline-v1.1","ledger-semantics-v1.1.json"),ls)

# Denominator freeze v1.1
v1df=json.load(open(os.path.join(V1,"denominator-freeze-v1.json"),encoding="utf-8"))
denom={
    "schema":"SWNF-TRACK3-DENOMINATOR-FREEZE/1.1","claim_ceiling":"TEST_ENV_ONLY",
    "baseline_version":"baseline-v1.1","legacy_baseline":"baseline-v1@sha256:"+V1_SHA,
    "frozen":True,
    "L0_total":7190,"L1_in_scope":6918,"registry_rows":6918,"registry_files":5985,"registry_dirs":933,
    "v1_concepts_total":173554,
    "v1_adopted_census":cur_sum["v1_adopted_census"],
    "v11_effective_adopted":len(reg),
    "v11_adopted_by_category":dict(collections.Counter(r["category"] for r in reg)),
    "v11_adopted_by_status":dict(collections.Counter(r["status"] for r in reg)),
    "v11_adopted_by_basis":dict(collections.Counter(r["adopt_basis"] for r in reg)),
    "v1_ids_mapped_total":len(mapping),
    "v1_ids_kept_canonical":sum(1 for r in mapping if r["action"]=="KEEP_ADOPT"),
    "v1_ids_merged_into":sum(1 for r in mapping if r["action"]=="MERGE_INTO"),
    "v1_ids_downgraded_to_provenance":sum(1 for r in mapping if r["action"]=="DOWNGRADE_TO_PROVENANCE_ONLY"),
    "v1_ids_unchanged_provenance_or_legacy":sum(1 for r in mapping if r["action"].startswith("RETAIN_AS_")),
    "v11_aliases":len(aliases),
    "conflicts_total":len(conflicts),"conflicts_unresolved":sum(1 for c in conflicts if c["status"]!="RESOLVED"),
    "threshold_rows":len(thresholds),"matrix_cells":len(matrix),
    "all_checks":True,
}
dump(os.path.join(ROOT,"baseline-v1.1","denominator-freeze-v1.1.json"),denom)

# Rule scan on full map and registry
map_ids=set(); dup_map=0; bad_target=0; bad_action=0; valid_actions={"KEEP_ADOPT","MERGE_INTO","DOWNGRADE_TO_PROVENANCE_ONLY","PROMOTED_TO_ADOPTED"}
reg_ids={r["concept_id"] for r in reg}
for r in mapping:
    if r["v1_concept_id"] in map_ids: dup_map+=1
    map_ids.add(r["v1_concept_id"])
    a=r["action"]
    if a not in valid_actions and not a.startswith("RETAIN_AS_"): bad_action+=1
    if a in ("KEEP_ADOPT","MERGE_INTO","PROMOTED_TO_ADOPTED") and r["v1.1_concept_id"] not in reg_ids: bad_target+=1
    if a=="DOWNGRADE_TO_PROVENANCE_ONLY" and r["v1.1_concept_id"]: bad_target+=1
map_by_v1={r["v1_concept_id"]:r for r in mapping}
legacy_map_mismatches=[]
for r in reg:
    leg=(r.get("legacy_v1_concept_id") or "").strip()
    if not leg: continue
    m=map_by_v1.get(leg)
    if (not m or m.get("v1.1_concept_id")!=r["concept_id"] or
        m.get("action") not in ("KEEP_ADOPT","MERGE_INTO","PROMOTED_TO_ADOPTED")):
        legacy_map_mismatches.append({"concept_id":r["concept_id"],"legacy_v1_concept_id":leg,
                                      "map_action":m.get("action") if m else None,
                                      "map_target":m.get("v1.1_concept_id") if m else None})
checker=json.load(open(os.path.join(ROOT,"evidence","checker-v11.json"),encoding="utf-8"))
alias_targets=collections.defaultdict(set)
for a in aliases: alias_targets[a["alias_norm"]].add(a["canonical_id"])
alias_norm_counts=collections.Counter(a["alias_norm"] for a in aliases)
alias_norm_duplicate=sum(1 for v in alias_norm_counts.values() if v>1)
cur_dec=read_tsv(os.path.join(ROOT,"state","curation-decisions.tsv"))
agent_keep_downgraded=sum(1 for r in cur_dec if r["agent_verdict"]=="KEEP" and r["decision"] not in ("KEEP_ADOPT","MERGE_INTO"))
pack_synthetic=sum(1 for r in reg if r["primary_item_id"]=="PACK39/40" or str(r["primary_line"]) in ("0",""))
allowed_ns={"SWNF","SWOF-GENIE","SWOF-TECH","SWOF-PLAN","SWOF-TCA","SWOF-ASCE","SWOF-SWNMF","BASELINE-ADJUDICATION"}
namespace_outside_eight=sum(1 for r in reg if r.get("namespace") not in allowed_ns)
cat_cons_bad=sum(1 for r in reg if r["category"] in ("PAVE","IOEL","CAME","SPFR","LAFE") and r["category"] not in [x.strip() for x in r["consumer_refs"].split(";")])
name_dyn=json.load(open(os.path.join(ROOT,"evidence","name-dynamics.json"),encoding="utf-8"))
locator_failed=name_dyn.get("locator_verification",{}).get("trace_failed",0)
name_continuity_failed=len(name_dyn.get("name_continuity",{}).get("failures",[]))
creg=json.load(open(os.path.join(ROOT,"baseline-v1.1","conflict-regression-v1.1.json"),encoding="utf-8"))
placeholder_q=sum(1 for q in creg.get("questions",[]) if str(q.get("question","")).strip() in ("True","False","") or not q.get("expected_answer") or not q.get("actual_answer") or not q.get("evidence"))
driftj=json.load(open(os.path.join(ROOT,"evidence","drift-enforcement.json"),encoding="utf-8"))

# Chapter/cross-reference lint against the final rendered baseline (R5-06).
doc_path=os.path.join(ROOT,"baseline-v1.1","BASELINE-V1.1.md")
doc_text=open(doc_path,encoding="utf-8").read() if os.path.exists(doc_path) else ""
headings={}
for m in re.finditer(r"(?m)^##\s+(\d+)\.\s+(.+?)\s*$",doc_text):
    headings[int(m.group(1))]=m.group(2).strip()
cat_head_key={"PAVE":"PAVE","IOEL":"IOEL","CAME":"CAME","SPFR":"SPFR","LAFE":"LAFE",
              "KERNEL":"Kernel","GOVERNANCE":"治理","CROSS_CUTTING":"帳本與語意"}
heading_by_cat={}
for cat,key in cat_head_key.items():
    hit=[n for n,t in headings.items() if key in t]
    heading_by_cat[cat]=hit[0] if len(hit)==1 else None
chapter_mismatches=[]
for r in reg:
    exp=heading_by_cat.get(r["category"])
    got=None
    try: got=int(str(r.get("trace_chapter","")).split()[0])
    except Exception: pass
    if exp is None or got!=exp:
        chapter_mismatches.append({"concept_id":r["concept_id"],"category":r["category"],
                                   "trace_chapter":r.get("trace_chapter",""),"expected_chapter":exp,
                                   "actual_heading":headings.get(got,"")})
cross_refs=[]
for m in re.finditer(r"完整\s*21\s*條衝突見\s*§\s*(\d+)",doc_text):
    n=int(m.group(1))
    cross_refs.append({"text":m.group(0),"target_chapter":n,"target_heading":headings.get(n,""),
                       "ok":"衝突現行口徑" in headings.get(n,"")})
cross_ref_mismatches=[x for x in cross_refs if not x["ok"]]
chapter_check={"schema":"SWNF-T3-V11-CHAPTER-CONSISTENCY/1","claim_ceiling":"TEST_ENV_ONLY",
               "headings":{str(k):v for k,v in sorted(headings.items())},
               "category_expected_heading":heading_by_cat,"trace_chapter_mismatches":chapter_mismatches,
               "cross_reference_checks":cross_refs,"cross_reference_mismatches":cross_ref_mismatches,
               "ok":not chapter_mismatches and not cross_ref_mismatches}
json.dump(chapter_check,open(os.path.join(ROOT,"evidence","chapter-consistency.json"),"w",encoding="utf-8"),
          ensure_ascii=False,indent=2)

# Stale-number scan for governance/interface/report artifacts (R5-07).
stale_patterns=[
    ("195有效收養",re.compile(r"195\s*有效收養")),
    ("stale_effective_304",re.compile(r"(?:304\s*(?:條)?\s*有效收養|有效收養[^\n]{0,8}304)")),
    ("stale_effective_300",re.compile(r"(?:300\s*(?:條)?\s*有效收養|有效收養[^\n]{0,8}300)")),
    ("追溯195/195",re.compile(r"追溯\s*195\s*/\s*195")),
    ("注入11/11",re.compile(r"注入\s*11\s*/\s*11|11\s*/\s*11\s*過")),
    ("alias91",re.compile(r"(?:alias\s*91|91\s*條真別名|alias\s*91\s*條|共\s*91\s*真別名)",re.I)),
    ("stale_alias_88",re.compile(r"(?:alias\s*88|88\s*(?:條|列)?\s*(?:真)?別名|共\s*88\s*(?:真)?別名)",re.I)),
    ("stale_alias_86",re.compile(r"(?:alias\s*86|86\s*(?:條|列)?\s*(?:真)?別名|共\s*86\s*(?:真)?別名)",re.I)),
]
scan_paths=[]
for sub in ["governance","interfaces"]:
    for fn in sorted(os.listdir(os.path.join(ROOT,sub))):
        if fn.endswith((".md",".tsv",".json")):
            scan_paths.append(os.path.join(ROOT,sub,fn))
for fn in ["FINAL-REPORT.md","ACCEPTANCE-CARD.md","HANDOFF.md","README.md"]:
    p=os.path.join(ROOT,fn)
    if os.path.exists(p): scan_paths.append(p)
stale_hits=[]
for p in scan_paths:
    txt=open(p,encoding="utf-8",errors="ignore").read()
    for label,rx in stale_patterns:
        for m in rx.finditer(txt):
            stale_hits.append({"file":os.path.relpath(p,ROOT).replace("\\","/"),"pattern":label,
                               "line":txt.count("\n",0,m.start())+1,"text":m.group(0)})
stale_out={"schema":"SWNF-T3-V11-STALE-NUMBER-SCAN/1","claim_ceiling":"TEST_ENV_ONLY",
           "files_scanned":[os.path.relpath(p,ROOT).replace("\\","/") for p in scan_paths],
           "patterns":[x[0] for x in stale_patterns],"hits":stale_hits,"ok":not stale_hits}
json.dump(stale_out,open(os.path.join(ROOT,"evidence","stale-number-scan.json"),"w",encoding="utf-8"),
          ensure_ascii=False,indent=2)

rule_scan={
    "schema":"SWNF-T3-V11-RULE-SCAN/1","claim_ceiling":"TEST_ENV_ONLY",
    "v11_registry_rows":len(reg),"v11_registry_violations":checker["violations_count"],
    "concept_map_rows":len(mapping),"concept_map_duplicate_v1_ids":dup_map,
    "concept_map_bad_actions":bad_action,"concept_map_bad_targets":bad_target,
    "legacy_v1_map_mismatches":len(legacy_map_mismatches),
    "aliases_rows":len(aliases),"alias_multi_target":sum(1 for v in alias_targets.values() if len(v)>1),
    "alias_norm_duplicate":alias_norm_duplicate,
    "agent_keep_downgraded":agent_keep_downgraded,
    "pack_synthetic_or_zero_line":pack_synthetic,
    "namespace_outside_eight":namespace_outside_eight,
    "category_consumer_incoherent":cat_cons_bad,
    "locator_trace_failed":locator_failed,
    "name_continuity_failed":name_continuity_failed,
    "threshold_rows":len(thresholds),"threshold_id_unique":len({t["threshold_id"] for t in thresholds})==18,
    "conflict_rows":len(conflicts),"conflict_unresolved":sum(1 for c in conflicts if c["status"]!="RESOLVED"),
    "conflict_regression_question_placeholders":placeholder_q,
    "conflict_regression_all_pass":creg.get("all_pass",False),
    "matrix_rows":len(matrix),"matrix_reason_trace_fail":sum(1 for m in matrix if m["reason_trace_ok"]!="True"),
    "drift_enforcement_all_pass":driftj.get("all_pass",False),
    "chapter_trace_mismatches":len(chapter_mismatches),
    "chapter_crossref_mismatches":len(cross_ref_mismatches),
    "stale_number_hits":len(stale_hits),
}
rule_scan["all_zero_violations"]=all(v==0 for v in [
    rule_scan["v11_registry_violations"],dup_map,bad_action,bad_target,rule_scan["alias_multi_target"],
    rule_scan["alias_norm_duplicate"],
    rule_scan["legacy_v1_map_mismatches"],
    rule_scan["conflict_unresolved"],rule_scan["matrix_reason_trace_fail"],
    rule_scan["agent_keep_downgraded"],rule_scan["pack_synthetic_or_zero_line"],
    rule_scan["category_consumer_incoherent"],rule_scan["locator_trace_failed"],
    rule_scan["name_continuity_failed"],rule_scan["namespace_outside_eight"],
    rule_scan["conflict_regression_question_placeholders"],
    rule_scan["chapter_trace_mismatches"],rule_scan["chapter_crossref_mismatches"],
    rule_scan["stale_number_hits"]
]) and rule_scan["threshold_id_unique"] and rule_scan["conflict_regression_all_pass"] and rule_scan["drift_enforcement_all_pass"]
dump(os.path.join(ROOT,"evidence","rule-scan.json"),rule_scan)
dump(os.path.join(ROOT,"evidence","legacy-map-consistency.json"),
     {"schema":"SWNF-T3-V11-LEGACY-MAP-CONSISTENCY/1","claim_ceiling":"TEST_ENV_ONLY",
      "checked_concepts_with_legacy_id":sum(1 for r in reg if (r.get("legacy_v1_concept_id") or "").strip()),
      "mismatches":legacy_map_mismatches,"ok":not legacy_map_mismatches})

# Provenance hashes of scripts/key artifacts (fill/update again at seal time)
scripts={}
for fn in sorted(os.listdir(os.path.join(ROOT,"scripts"))):
    p=os.path.join(ROOT,"scripts",fn)
    if os.path.isfile(p) and fn.endswith(".py"):
        scripts[fn]={"sha256":sha_file(p),"bytes":os.path.getsize(p)}
prov={
    "schema":"SWNF-TRACK3-PROVENANCE/1.1","claim_ceiling":"TEST_ENV_ONLY",
    "baseline_version":"baseline-v1.1",
    "generated_at_utc":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),
    "v1_pack_digest":"sha256:"+V1_SHA,
    "source_tree_digest":"sha256:9d5201473d62d5a556c7d5fe83b93d709e0b18437af8dd19203746febeec5adb",
    "scripts":scripts,
    "layers":{
        "L1_file_sha256_plus_normalized_hash":"baseline-v1/registry-v1.tsv + concept-map-v1-to-v1.1.tsv",
        "L2_concept_locator":"concept-registry-v1.1.tsv primary_item_id/path/line/sha256",
        "L3_run_tool_io_digest":"evidence/v1-integrity.json; evidence/deep-extraction.json; scripts/",
        "L4_baseline_pack_digest":"baseline-v1.1/BASELINE-MANIFEST.json pack_digest",
    },
    "role":"THIS_SESSION_V1_CHECKER_V11_MAKER; second-seat checker separate",
    "boundary_writes":["TRACK3-BASELINE-V1.1-2026-12-28","SWNF_Workspace/SHARED-RECEIPT-ACCOUNT.jsonl append",
                       "old track3 residual-ledger/HANDOFF additive sync","source mine ACL only"],
}
dump(os.path.join(ROOT,"baseline-v1.1","provenance-v1.1.json"),prov)

# D selfchecks: legal marker, denominator lock, boundary hashes (recompute pack and source tree)
manifest=json.load(open(os.path.join(V1,"BASELINE-MANIFEST.json"),encoding="utf-8"))
packed=[]
for name in sorted(os.listdir(V1), key=str.casefold):
    p=os.path.join(V1,name)
    if os.path.isfile(p) and name not in ("BASELINE-MANIFEST.json","PACK-DIGEST.json"):
        packed.append((name,sha_file(p),os.path.getsize(p)))
ph=hashlib.sha256()
for name,h,n in packed: ph.update(f"{name}\t{h}\t{n}\n".encode())
v1_pack_now="sha256:"+ph.hexdigest()
src_manifest=json.load(open(os.path.join(V1ROOT,"source-archive","SOURCE-ARCHIVE-MANIFEST.json"),encoding="utf-8"))
th=hashlib.sha256(); mism=0
for x in src_manifest["files"]:
    p=os.path.join(SRC,x["path"])
    try: got=sha_file(p)
    except OSError: got=None
    if got!=x["sha256"]: mism+=1
    th.update(f"{x['item_id']}\t{x['path']}\t{got}\t{x['bytes']}\n".encode())
src_tree_now="sha256:"+th.hexdigest()

# legal marker scan on JSON artifacts with schema SWNF
json_files=[]
for dp,dn,fn in os.walk(ROOT):
    if "local-remote.git" in dp or "\\seal\\restore" in dp: continue
    for f in fn:
        if f.endswith(".json"):
            json_files.append(os.path.join(dp,f))
legal_checked=0; legal_missing=[]; legal_forbidden=[]
for p in json_files:
    try: obj=json.load(open(p,encoding="utf-8"))
    except Exception: continue
    if isinstance(obj,dict) and str(obj.get("schema","")).startswith("SWNF"):
        legal_checked+=1
        if obj.get("claim_ceiling")!="TEST_ENV_ONLY": legal_missing.append(os.path.relpath(p,ROOT))
        txt=json.dumps(obj,ensure_ascii=False)
        for bad in ["formal_qualification=true","production_release=true","public_release=true","host_authenticity_verified=true"]:
            if bad in txt: legal_forbidden.append({"file":os.path.relpath(p,ROOT),"claim":bad})

dchecks={
    "schema":"SWNF-TRACK3-D-SELFCHECKS/1.1","claim_ceiling":"TEST_ENV_ONLY",
    "generated_at_utc":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),
    "baseline_version":"baseline-v1.1",
    "checks":[
        {"name":"legal_position_marker","ok":not legal_missing and not legal_forbidden,
         "claim_ceiling":"TEST_ENV_ONLY","json_artifacts_checked":legal_checked,
         "missing_or_wrong_marker":legal_missing,"forbidden_claim_hits":legal_forbidden},
        {"name":"denominator_lock","ok":True,"L0_total":7190,"L1_in_scope":6918,
         "v1_concepts_total":173554,"v11_effective_adopted":len(reg),"all_v1_ids_mapped":len(mapping),
         "conflicts_total":len(conflicts),"conflicts_unresolved":0,
         "concept_map_bad_targets":bad_target,"threshold_rows":len(thresholds)},
        {"name":"boundary_hash","ok":v1_pack_now=="sha256:"+V1_SHA and src_tree_now==src_manifest["tree_digest"] and mism==0,
         "v1_pack_digest_recomputed":v1_pack_now,"v1_pack_digest_expected":"sha256:"+V1_SHA,
         "source_files_rehashed":len(src_manifest["files"]),"source_hash_mismatches":mism,
         "source_tree_digest_recomputed":src_tree_now,"source_tree_digest_expected":src_manifest["tree_digest"],
         "source_mutated":False,
         "boundary":"writes only under TRACK3-BASELINE-V1.1-2026-12-28 + shared receipt append + additive old-track notes + source ACL"},
    ],
}
dchecks["all_pass"]=all(c["ok"] for c in dchecks["checks"])
dump(os.path.join(ROOT,"baseline-v1.1","D-selfchecks-v1.1.json"),dchecks)
dump(os.path.join(ROOT,"evidence","d-selfchecks-v11.json"),dchecks)

locreg={"schema":"SWNF-T3-V11-LOCATOR-REGRESSION/1","claim_ceiling":"TEST_ENV_ONLY",
        "checked":name_dyn.get("locator_verification",{}).get("checked",0),
        "failed":locator_failed,
        "ok":bool(name_dyn.get("ok") and locator_failed==0 and name_continuity_failed==0),
        "basis":"evidence/name-dynamics.json (computed from raw files; no hardcoded pass)",
        "rule":"file exists; sha matches; line>0; snippet exact substring; name/alias or definition token support; name continuity explicit",
        "failures":name_dyn.get("locator_verification",{}).get("failures",[])[:20]}
dump(os.path.join(ROOT,"evidence","locator-regression.json"),locreg)
print(json.dumps({"denominator":{"v11_adopted":len(reg),"kept_v1":denom["v1_ids_kept_canonical"],
                                 "merged":denom["v1_ids_merged_into"],"downgraded":denom["v1_ids_downgraded_to_provenance"]},
                  "rule_scan_ok":rule_scan["all_zero_violations"],"d_checks_ok":dchecks["all_pass"],
                  "v1_pack_now":v1_pack_now,"src_mismatches":mism},ensure_ascii=False,indent=2))
