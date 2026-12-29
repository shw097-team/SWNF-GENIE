import os, csv, json, hashlib, re, unicodedata, collections

ROOT = r"C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\SWNF_Workspace\TRACK3-BASELINE-V1.1-2026-12-28"
E12ROOT = r"C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace"
AESROOT = r"C:\Projects\Agent_Workspace\AES_Workspace"
SRCROOT = os.path.join(E12ROOT,"資料庫")

def lp(p): return "\\\\?\\"+os.path.abspath(p) if os.name=="nt" else p
def sha_file(p):
    h=hashlib.sha256()
    with open(lp(p),"rb") as f:
        for b in iter(lambda:f.read(1024*1024),b""): h.update(b)
    return h.hexdigest()
def read_tsv(p): return list(csv.DictReader(open(p,encoding="utf-8-sig",newline=""),delimiter="\t"))
def norm(s): return unicodedata.normalize("NFKC",s or "").strip()
def nospace(s): return re.sub(r"[\s\-_/\\.,;:!?()\[\]{}（）「」『』：，。；、＋+&|]+","",norm(s)).casefold()
def ascii_tokens(s): return set(re.findall(r"[a-z0-9]{3,}",norm(s).casefold()))
def cjk_bigrams(s):
    s=re.sub(r"[^\u4e00-\u9fff]","",norm(s))
    return {s[i:i+2] for i in range(max(0,len(s)-1))}
def cjk_ngrams(s,n):
    s=re.sub(r"[^\u4e00-\u9fff]","",norm(s))
    return {s[i:i+n] for i in range(max(0,len(s)-n+1))}

STOP_ASCII={"the","and","for","with","that","this","from","into","not","are","was","its","only","must","can","all","any","per","one","two","may","has","have","when","where","which","then","than","but","use","used","using","via","more","less","each","their","they","them","will","shall","should","would","could","also","such","other","same","different","new","old","does","did","been","being","had","were","out","you","your","our","who","what","how","why","whether","within","without","between","under","over","after","before","during","while","because","however"}
STOP_CJK={"的是","以及","一個","可以","必須","不得","用於","這個","其中","為一","或是","並且","作為","進行","具有","所有","任何","如果","進入","時必","系統","機制","概念","狀態","程序","方式","以下","上述","不是","而是","需要","要求","提供","包含","關於","對於","透過","讓你","使其","及其","或稱"}
def content_ascii(s):
    return {w for w in ascii_tokens(s) if w not in STOP_ASCII}
ZH_TRANS=str.maketrans(
    "应于实际执并冻结独关为与从这进发现问题开风险验证据资产义务权责标级线节点类项单双读写输录计划动变态转换错误复杂简体规则条约束势结构说选择级别",
    "應於實際執並凍結獨關為與從這進發現問題開風險驗證據資產義務權責標級線節點類項單雙讀寫輸錄計劃動變態轉換錯誤複雜簡體規則條約束勢結構說選擇級別")
def zh_fold(s):
    return norm(s).translate(ZH_TRANS)
def clause_overlap(clause, raw):
    c=zh_fold(clause); r=zh_fold(raw)
    ca=content_ascii(c); ra=content_ascii(r)
    c3=cjk_ngrams(c,3); r3=cjk_ngrams(r,3)
    c2={x for x in cjk_ngrams(c,2) if x not in STOP_CJK}
    r2={x for x in cjk_ngrams(r,2) if x not in STOP_CJK}
    return bool(ca & ra) or bool(c3 & r3) or len(c2 & r2)>=2

# Optional audited phrase overrides (norm -> list of raw substrings).  These
# would still be checked against the cited raw line/range; none are required
# after the R5-05 re-anchoring pass unless an independent reviewer finds a
# genuinely cross-language paraphrase that lexical overlap cannot see.
SUPPORT_OVERRIDES={}

def semantic_support(raw, names, definition, concept_id=""):
    """Return (ok, basis, metrics).

    A bare title, a name-only label, and an incidental mention do not count.
    The cited single line or declared range must either overlap the definition
    semantically, be a short table description of a labelled concept, or be a
    complete self-defining normative statement (e.g. 'X ≠ Y', '禁止 X').
    """
    raw_norm=norm(raw)
    residual=zh_fold(raw)
    names_z=[zh_fold(x) for x in names if x]
    for n in sorted(names_z,key=len,reverse=True):
        residual=re.sub(re.escape(n)," ",residual,flags=re.I)
    residual=re.sub(r"^\s*\d+\s*[\.、)]\s*","",residual)
    residual_plain=re.sub(r"[`*#>|_\-–—:：,，.。;；!！?？()（）\[\]「」『』/\\]+"," ",residual)
    residual_plain=re.sub(r"\s+"," ",residual_plain).strip()
    res_ns=nospace(residual_plain)
    name_in=any(nospace(n) and nospace(n) in nospace(zh_fold(raw)) for n in names)
    heading_only=bool(re.match(r"^\s*#{1,6}\s+",raw_norm.strip())) and raw_norm.count("\n")==0
    self_modal=bool(re.search(r"(?:≠|!=|禁止|不得|不建立|不自行|必須|must|reject|fail-closed|應於|应在)",raw_norm,re.I))
    self_statement=name_in and self_modal and len(nospace(raw_norm))>=8
    is_table=raw_norm.lstrip().startswith("|") and name_in
    def_z=zh_fold(definition)
    d_ascii=content_ascii(def_z); r_ascii=content_ascii(residual_plain)
    d3=cjk_ngrams(def_z,3); r3=cjk_ngrams(residual_plain,3)
    d2={x for x in cjk_ngrams(def_z,2) if x not in STOP_CJK}
    r2={x for x in cjk_ngrams(residual_plain,2) if x not in STOP_CJK}
    overlap_ascii=sorted(d_ascii & r_ascii)
    overlap_c3=sorted(d3 & r3)
    overlap_c2=sorted(d2 & r2)
    # Clause-level coverage: every material clause (after removing the
    # concept's own names/aliases from raw and clause) must be grounded by
    # some semantic overlap in the cited line/range.
    def_z_no_name=def_z
    for n in sorted(names_z,key=len,reverse=True):
        def_z_no_name=re.sub(re.escape(n)," ",def_z_no_name,flags=re.I)
    clauses=[x.strip() for x in re.split(r"[；;。，,]|而是|但是|然而|並且|而且",def_z_no_name) if len(nospace(x))>=3]
    clause_ok=sum(1 for cl in clauses if clause_overlap(cl,residual_plain))
    clause_total=len(clauses)
    full_clause_support=(clause_total>0 and clause_ok==clause_total)
    metrics={"residual_nonempty":res_ns!="","ascii_overlap":len(overlap_ascii),
             "cjk3_overlap":len(overlap_c3),"cjk2_overlap":len(overlap_c2),
             "clause_total":clause_total,"clause_supported":clause_ok,
             "full_clause_support":full_clause_support,
             "table_row":is_table,"self_defining_statement":self_statement}
    if heading_only and not self_statement:
        return False,"HEADING_ONLY",metrics
    if not res_ns:
        if self_statement:
            return True,"SELF_DEFINING_STATEMENT",metrics
        return False,"NAME_ONLY",metrics
    if full_clause_support and (overlap_ascii or overlap_c3 or len(overlap_c2)>=1):
        return True,"DEFINITION_OVERLAP_ALL_CLAUSES",metrics
    if is_table and clause_total<=1 and (overlap_ascii or overlap_c3 or len(overlap_c2)>=1):
        return True,"TABLE_DESCRIPTION_OVERLAP",metrics
    if self_statement:
        return True,"SELF_DEFINING_STATEMENT",metrics
    if concept_id in SUPPORT_OVERRIDES:
        for phrase in SUPPORT_OVERRIDES[concept_id]:
            if nospace(phrase) in nospace(raw_norm):
                return True,"SUPPORT_OVERRIDE",metrics
    return False,"NO_DEFINITIONAL_SUPPORT",metrics

reg=read_tsv(os.path.join(ROOT,"baseline-v1.1","concept-registry-v1.1.tsv"))
decisions={r["v1_concept_id"]:r for r in read_tsv(os.path.join(ROOT,"state","curation-decisions.tsv"))}

def resolve_file(item, path):
    if item.startswith("L0-"): return os.path.join(SRCROOT,path)
    if item in ("PACK40","PACK39"): return os.path.join(E12ROOT,path)
    if item.startswith("RESEARCH-01"): return os.path.join(E12ROOT,path)
    if item=="V3-STANDARD": return os.path.join(AESROOT,path)
    if item=="OWNER-INSTRUCTION-2026-12-28": return os.path.join(ROOT,path)
    return None

results=[]; loc_ok=0; name_ok=0
for r in reg:
    item=r["primary_item_id"]; path=r["primary_path"]; ph=r["primary_sha256"]
    mline=re.fullmatch(r"(\d+)(?:-(\d+))?",str(r.get("primary_line") or "").strip())
    line=int(mline.group(1)) if mline else 0
    line_end=int(mline.group(2) or line) if mline else 0
    snippet=norm(r.get("primary_snippet") or "")
    snippet_sha_ok=hashlib.sha256((r.get("primary_snippet") or "").encode("utf-8")).hexdigest()==r.get("primary_snippet_sha256")
    real=resolve_file(item,path)
    exists=bool(real and os.path.exists(lp(real)))
    hash_ok=exists and sha_file(real)==ph
    line_ok=False; snippet_ok=False; semantic_ok=False; text=""; basis=""; sem_metrics={}
    sup_texts=[]; sup_ok=True; sup_count=0; sup_failures=[]
    if exists and line>0:
        lines=open(lp(real),encoding="utf-8",errors="ignore").read().splitlines()
        line_ok=(line_end>=line and line_end<=len(lines))
        if line_ok:
            text="\n".join(lines[line-1:line_end])
            snippet_ok=bool(snippet) and nospace(snippet) in nospace(text)
            names=[r["canonical_name"]]+[a.strip() for a in (r.get("aliases") or "").split(";") if a.strip()]
            # R7-02: merged concepts may cite additional source lines so every
            # material clause of the canonical definition is grounded in an
            # exact raw source locator, not merely in the primary line.
            sup_raw = (r.get("supporting_locators") or "").strip()
            if sup_raw:
                try:
                    sups = json.loads(sup_raw)
                except Exception:
                    sups = []
                    sup_ok = False
                    sup_failures.append("BAD_SUPPORTING_LOCATORS_JSON")
                for s in sups:
                    sup_count += 1
                    sitem = str(s.get("item_id") or ""); spath = str(s.get("path") or "")
                    sline = str(s.get("line") or "").strip()
                    m2 = re.fullmatch(r"(\d+)(?:-(\d+))?", sline)
                    sl = int(m2.group(1)) if m2 else 0
                    se = int(m2.group(2) or sl) if m2 else 0
                    ssnippet = norm(s.get("snippet") or "")
                    sreal = resolve_file(sitem, spath)
                    sok = bool(sreal and os.path.exists(lp(sreal)) and sl > 0)
                    if sok:
                        sok = (sha_file(sreal) == s.get("sha256"))
                    if sok:
                        slines = open(lp(sreal), encoding="utf-8", errors="ignore").read().splitlines()
                        sok = (1 <= sl <= se <= len(slines))
                        if sok:
                            stext = "\n".join(slines[sl-1:se])
                            sok = bool(ssnippet) and nospace(ssnippet) in nospace(stext)
                            sok = sok and hashlib.sha256((s.get("snippet") or "").encode("utf-8")).hexdigest() == s.get("snippet_sha256")
                            if sok:
                                sup_texts.append(stext)
                    if not sok:
                        sup_ok = False
                        sup_failures.append(f"{sitem}:{sline}")
            combined = "\n".join([text] + sup_texts)
            semantic_ok,basis,sem_metrics=semantic_support(combined,names,r["definition"],r["concept_id"])
    ok=exists and hash_ok and line_ok and snippet_ok and semantic_ok and snippet_sha_ok and sup_ok
    loc_ok += 1 if ok else 0
    # name continuity: legacy concepts must map KEEP_ADOPT; new concepts must have explicit basis
    leg=r.get("legacy_v1_concept_id","")
    if r["adopt_basis"].startswith(("DEEP_EXTRACTION","OWNER_","SOURCE_ANCHORED")):
        cont=bool(r["canonical_name"])
    elif leg:
        d=decisions.get(leg,{})
        cont=(d.get("decision")=="KEEP_ADOPT" and d.get("v1.1_concept_id")==r["concept_id"] and bool(r["canonical_name"]))
    else:
        cont=False
    name_ok += 1 if cont else 0
    results.append({
        "concept_id":r["concept_id"],"canonical_name":r["canonical_name"],"locator_type":item,
        "exists":exists,"hash_ok":hash_ok,"line":line,"line_end":line_end,"line_ok":line_ok,"snippet_ok":snippet_ok,
        "semantic_ok":semantic_ok,"semantic_basis":basis,"semantic_metrics":sem_metrics,
        "snippet_sha_ok":snippet_sha_ok,"supporting_locators_count":sup_count,
        "supporting_locators_ok":sup_ok,"supporting_locator_failures":sup_failures,
        "trace_ok":ok,"name_continuity_ok":cont,
    })

# Dynamics semantic conversion register
dyn=read_tsv(os.path.join(ROOT,"state","dynamics-semantics.tsv"))
dyn_concept=next((r["concept_id"] for r in reg if r["canonical_name"]=="德勢場（勢場梯度／吸引子語義）"),"")
conv=[]; guard=[]; preserved=0
for d in dyn:
    cls=d["classification"]
    if cls=="SEMANTIC_CONVERSION_FLAGGED":
        e=dict(d); e["nav_concept_id"]=dyn_concept; e["disposition"]="FLAGGED_NOT_ENGINEERING_WEIGHT"; conv.append(e)
    elif cls=="CONVERSION_GUARDRAIL":
        e=dict(d); e["nav_concept_id"]=dyn_concept; e["disposition"]="GUARDRAIL_PRESERVED"; guard.append(e)
    else:
        preserved+=1
fields=["semantic_id","item_id","path","line","quote","quote_sha256","classification","terms","source_date_hint","nav_concept_id","disposition"]
with open(os.path.join(ROOT,"baseline-v1.1","semantic-conversions-v1.1.tsv"),"w",encoding="utf-8",newline="") as f:
    w=csv.DictWriter(f,fieldnames=fields,delimiter="\t",extrasaction="ignore")
    w.writeheader(); w.writerows(conv); w.writerows(guard)

fails=[r for r in results if not r["trace_ok"]]
name_fails=[r for r in results if not r["name_continuity_ok"]]
neg_controls=[]
for cid,desc,raw,nm,dfn in [
    ("NEG-TITLE-ONLY","heading-only locator","## Provider Currentness Rule","Provider Currentness Rule","Named Technology／Provider Currentness Rule 要求具名技術僅作 donor／reference；正式採用須依順序 qualification。"),
    ("NEG-NAME-ONLY","bare label locator","ComputationalCapabilityManifest","ComputationalCapabilityManifest","ComputationalCapabilityManifest 是 Mission／FUO 經 Computation Admission Gate 後的計算能力清單。"),
    ("NEG-INCIDENTAL","incidental mention","這就是你說的「冷啟動投影帳冊」。","冷啟動投影帳冊","冷啟動投影帳冊是承載冷啟動初始投影及帳冊紀錄的可回放投影帳冊。"),
    ("NEG-PAIN-POINT","pain-point mention","最大痛點是使用者被迫先學 framework、runtime、MCP、Skill manager、記憶引擎。","記憶引擎","記憶引擎負責記憶封裝、投影與生命週期。"),
    ("NEG-SHORT-COMMA-OVERCLAIM","short comma definition adds unsupported claim","Predev 是施工前工程真值與施工輸入；ECP 是施工控制投影。","施工控制投影","施工控制投影：Predev 是施工前工程真值與施工輸入，ECP 是施工控制投影，二者須分離。"),
    ("NEG-PRIVATE-MEMORY-OVERCLAIM","short definition overstates private memory","| 私有記憶 | 不應預設共享 |","私有記憶","私有記憶：屬個體範圍，不應預設共享，或進入公共記憶池。"),
]:
    ok,basis,metrics=semantic_support(raw,[nm],dfn)
    neg_controls.append({"id":cid,"description":desc,"raw":raw,"expected_semantic_ok":False,
                         "actual_semantic_ok":ok,"basis":basis,"test_pass":not ok})
out={
    "schema":"SWNF-T3-V11-NAME-DYNAMICS/1","claim_ceiling":"TEST_ENV_ONLY",
    "name_continuity":{"checked":len(reg),"ok":name_ok,"failures":name_fails[:50],
                       "rule":"legacy concepts must be KEEP_ADOPT with exact mapping; new concepts must carry explicit source/owner/deep basis"},
    "locator_verification":{
        "checked":len(reg),"trace_ok":loc_ok,"trace_failed":len(fails),
        "by_locator_type":dict(collections.Counter(r["locator_type"] for r in results)),
        "by_semantic_basis":dict(collections.Counter(r["semantic_basis"] for r in results)),
        "rule":"file exists; sha matches; line or declared range in bounds; snippet is exact raw substring (normalized); primary line/range plus validated supporting_locators must jointly support every material definition clause after removing name/alias (or be a short table description or complete self-defining normative statement); bare headings/labels/incidental mentions rejected",
        "negative_controls":neg_controls,
        "negative_controls_all_rejected":all(x["test_pass"] for x in neg_controls),
        "failures":fails[:80],
    },
    "dynamics_semantics":{
        "checked_rows":len(dyn),"semantic_preserved":preserved,
        "semantic_conversion_flagged":len(conv),"conversion_guardrail":len(guard),
        "conversion_register":"baseline-v1.1/semantic-conversions-v1.1.tsv","nav_concept_id":dyn_concept,
        "rule":"gradient/attractor/field semantics preserved as provenance; gate/penalty/weight conversions flagged; philosophical material carries zero engineering weight",
    },
    "ok": loc_ok==len(reg) and name_ok==len(reg) and bool(dyn_concept) and all(x["test_pass"] for x in neg_controls),
}
with open(os.path.join(ROOT,"evidence","name-dynamics.json"),"w",encoding="utf-8") as f:
    json.dump(out,f,ensure_ascii=False,indent=2)
print(json.dumps({"checked":len(reg),"trace_ok":loc_ok,"trace_failed":len(fails),
                  "name_ok":name_ok,"by_type":out["locator_verification"]["by_locator_type"],"ok":out["ok"]},ensure_ascii=False,indent=2))
for x in fails[:20]: print("FAIL",x)
