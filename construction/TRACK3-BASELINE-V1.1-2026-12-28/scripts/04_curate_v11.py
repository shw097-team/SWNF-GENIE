import os, csv, glob, json, sqlite3, hashlib, re, unicodedata, collections, copy

ROOT = r"C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\SWNF_Workspace\TRACK3-BASELINE-V1.1-2026-12-28"
V1 = r"C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\SWNF_Workspace\TRACK3-EXTRACTION-BASELINE-2026-12-28\baseline-v1"
V1ROOT = os.path.dirname(V1)
E12ROOT = r"C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace"
SRCROOT = os.path.join(E12ROOT,"資料庫")
DB = os.path.join(V1, "concepts-v1.sqlite")
sev1_digest = "sha256:739405603b835538a87647b9bafab5b027e8522b59e428a4de769189879a12f5"

def norm(s):
    return unicodedata.normalize("NFKC", s or "").strip()
def normkey(s):
    return re.sub(r"[\s\-_/\\.,;:!?()\[\]{}（）「」『』：，。；、＋+&|]+", "", norm(s).casefold())
def alias_norm(s):
    # Symbol-aware normalized alias key: arrows (e.g. Failure → recovery)
    # collapse to the same key as the canonical phrase.
    return re.sub(r"[^\w]+", "", normkey(s), flags=re.UNICODE)
def nset(items):
    return {norm(x) for x in items}
def sha_text(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()

con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
con.row_factory = sqlite3.Row
meta = {r["concept_id"]: dict(r) for r in con.execute("select * from concepts")}
all_ids = [r for r in meta]

def lp(p): return "\\\\?\\"+os.path.abspath(p) if os.name=="nt" else p
def sha_file(p):
    h=hashlib.sha256()
    with open(lp(p),"rb") as f:
        for b in iter(lambda:f.read(1024*1024),b""): h.update(b)
    return h.hexdigest()

reg_by_item = {}
with open(os.path.join(V1,"registry-v1.tsv"),encoding="utf-8-sig",newline="") as f:
    for r in csv.DictReader(f,delimiter="\t"):
        reg_by_item[r["item_id"]] = r

PACKS=[]
for tag, rel in [
    ("PACK40","research/2026-12-27_五SESSION_SUNF-VNMCE整合研究包/40_升級新版總規劃CKRS/CKRS_E12-SUNF-VNMCE_SWNF-GENIE-MAKER_升級新版總規劃_2026-12-28.md"),
    ("PACK39","research/2026-12-27_五SESSION_SUNF-VNMCE整合研究包/39_LAFE收斂修訂版五件分工協作CKRS/CKRS_LAFE收斂修訂版_五件分工協作_部件按件預算_2026-12-28.md"),
]:
    p=os.path.join(E12ROOT,rel)
    lines=open(p,encoding="utf-8").read().splitlines()
    PACKS.append((tag,rel,p,sha_file(p),lines))

def normtext(s):
    return re.sub(r"[\s\-_/\\.,;:!?()\[\]{}（）「」『』：，。；、＋+&|]+","",norm(s).casefold())
def pack_anchor(name):
    target=normtext(name)
    # exact normalized substring first
    if target and len(target)>=2:
        for tag,rel,p,sha,lines in PACKS:
            for i,line in enumerate(lines,1):
                if target in normtext(line):
                    sn=line.strip()[:240]
                    return {"primary_item_id":tag,"primary_path":rel,"primary_line":str(i),
                            "primary_sha256":sha,"primary_snippet":sn,"primary_snippet_sha256":sha_text(sn)}
    # high-overlap token match
    toks=[t for t in re.split(r"[\s／/＋+、,()（）:：]+", name) if len(t)>=2]
    best=None
    for tag,rel,p,sha,lines in PACKS:
        for i,line in enumerate(lines,1):
            score=0
            line_low=line.casefold()
            for t in toks:
                tl=t.casefold()
                if re.fullmatch(r"[a-z0-9 _-]+", tl):
                    if re.search(r"(?<![a-z0-9])"+re.escape(tl)+r"(?![a-z0-9])", line_low): score+=len(tl)
                elif tl in line_low:
                    score+=len(t)*2
            if score>0 and (best is None or score>best[0]):
                best=(score,tag,rel,p,sha,i,line)
    if best:
        _,tag,rel,p,sha,i,line=best
        sn=line.strip()[:240]
        return {"primary_item_id":tag,"primary_path":rel,"primary_line":str(i),
                "primary_sha256":sha,"primary_snippet":sn,"primary_snippet_sha256":sha_text(sn)}
    return None

def source_anchor(item_id, line_no):
    rr=reg_by_item[item_id]
    real=os.path.join(SRCROOT, rr["path"])
    lines=open(lp(real),encoding="utf-8",errors="ignore").read().splitlines()
    line=lines[line_no-1].strip()
    sn=line[:240]
    return {"primary_item_id":item_id,"primary_path":rr["path"],"primary_line":str(line_no),
            "primary_sha256":rr["source_sha256"],"primary_snippet":sn,"primary_snippet_sha256":sha_text(sn)}

def anchor_any(item_id, start, end=None):
    """Resolve an exact source line or declared adjacent line range.

    A range is encoded as primary_line="<start>-<end>" and its snippet is the
    normalized concatenation of non-empty lines in that inclusive range.  This
    lets a concept cite a definition that is spread over a short block instead
    of pretending a bare heading or isolated label is the definition.
    """
    start = int(start); end = int(end or start)
    if end < start:
        raise ValueError(f"bad range {item_id}:{start}-{end}")
    if item_id in ("PACK39", "PACK40"):
        tag, rel, real, sha, lines = next(x for x in PACKS if x[0] == item_id)
    elif item_id == "V3-STANDARD":
        rel = V3_STD_REL; real = V3_STD_FILE; sha = V3_STD_SHA
        lines = open(real, encoding="utf-8").read().splitlines()
    elif item_id == "OWNER-INSTRUCTION-2026-12-28":
        rel = "state/OWNER-INSTRUCTION-2026-12-28.md"
        real = os.path.join(ROOT, rel)
        sha = sha_file(real)
        lines = open(real, encoding="utf-8").read().splitlines()
    else:
        rr = reg_by_item[item_id]
        rel = rr["path"]; real = os.path.join(SRCROOT, rel); sha = rr["source_sha256"]
        lines = open(lp(real), encoding="utf-8", errors="ignore").read().splitlines()
    if start < 1 or end > len(lines):
        raise ValueError(f"range outside file {item_id}:{start}-{end} (lines={len(lines)})")
    excerpt = [x.strip() for x in lines[start-1:end] if x.strip()]
    sn = " ".join(excerpt)[:300]
    line_spec = str(start) if start == end else f"{start}-{end}"
    return {"primary_item_id":item_id,"primary_path":rel,"primary_line":line_spec,
            "primary_sha256":sha,"primary_snippet":sn,"primary_snippet_sha256":sha_text(sn)}

V3_STD_REL = "AES/AMBP/governance/PRIVATE-ENOUGH-STANDARD-v3.md"
V3_STD_FILE = os.path.join(r"C:\Projects\Agent_Workspace\AES_Workspace", V3_STD_REL.replace("/", os.sep))
V3_STD_LINES = open(V3_STD_FILE,encoding="utf-8").read().splitlines()
V3_STD_SHA = sha_file(V3_STD_FILE)
V3_ANCHORS = {"OWNER_EXPLICIT":122, "技術通過":152, "殘餘帳":155, "禁入殘餘":176}
def v3_anchor(name):
    if name not in V3_ANCHORS: return None
    ln=V3_ANCHORS[name]; sn=V3_STD_LINES[ln-1].strip()[:240]
    return {"primary_item_id":"V3-STANDARD","primary_path":V3_STD_REL,"primary_line":str(ln),
            "primary_sha256":V3_STD_SHA,"primary_snippet":sn,"primary_snippet_sha256":sha_text(sn)}

# Agent curation verdicts
verdicts = {}
for f in sorted(glob.glob(os.path.join(ROOT, "state", "review-batches", "batch-*-verdict.tsv"))):
    for r in csv.DictReader(open(f, encoding="utf-8-sig", newline=""), delimiter="\t"):
        verdicts[r["concept_id"]] = r
assert len(verdicts) == 1098, len(verdicts)

# R6-08: repair stale agent reasons whose named target disagrees with the
# adjudicated merge target (the two no-blind-retry variants merge into the
# retained canonical rule 禁止 blind retry).
REASON_OVERRIDES = {
    "C-0dd29cfabb0c": "duplicate of 禁止 blind retry：no blind retry 與 UNKNOWN_EFFECT 禁止 blind retry 為同一規則，併入正本。",
    "C-402ee73d9e35": "duplicate of 禁止 blind retry：UNKNOWN_EFFECT 禁止 blind retry 明定不得盲目重試，併入正本。",
}
for _cid, _reason in REASON_OVERRIDES.items():
    if _cid in verdicts:
        verdicts[_cid]["reason"] = _reason

def clean_name_of(cid):
    v = verdicts.get(cid, {})
    return norm(v.get("clean_name") or meta[cid]["canonical_name"])
def category_of(cid):
    if cid == "C-f42d57cc7a75":
        return "SPFR"
    return verdicts.get(cid, {}).get("category") or "CROSS_CUTTING"
def verdict_of(cid):
    return verdicts.get(cid, {}).get("verdict") or "DROP"

keep_rows = [cid for cid, v in verdicts.items() if v["verdict"] == "KEEP"]
merge_rows = [cid for cid, v in verdicts.items() if v["verdict"] == "MERGE_INTO"]
non_drop = set(keep_rows + merge_rows)

# preferred duplicate ids
PREF = {
    "idempotencykey": "C-a628659239c1",
    "owner/checker": "C-94ad19b72853",
    "retrypolicy": "C-b7fa15590ac8",
    "memory（記憶）": "C-c8d4b09f1727",
    "artifactmanifest": "C-858eb531373b",
    "projectioncontract": "C-7b1c05e34298",
    "recovery/readback": "C-6b430e00c199",
}
def choose_pref(ids):
    for cid in ids:
        if cid in PREF.values():
            return cid
    # prefer CONFLICT_RESOLVED, CORE_LEXICON, KEEP with definition
    def score(cid):
        m = meta[cid]; v = verdicts[cid]
        return (
            1 if m["disposition"] == "CONFLICT_RESOLVED" else 0,
            1 if m["adopt_rule"] == "CORE_LEXICON" else 0,
            1 if v.get("clean_definition") else 0,
            int(m.get("occurrence_count") or 0),
        )
    return max(ids, key=score)

# Build initial union-find over non-DROP rows via explicit merge targets, duplicate names, and manual family rules.
parent = {cid: cid for cid in non_drop}
def find(x):
    while parent[x] != x:
        parent[x] = parent[parent[x]]
        x = parent[x]
    return x
def union(a, b):
    ra, rb = find(a), find(b)
    if ra != rb:
        parent[rb] = ra

name_to_keep = {}
for cid in keep_rows:
    nk = normkey(clean_name_of(cid))
    if nk not in name_to_keep or cid == PREF.get(nk, ""):
        name_to_keep[nk] = cid

MERGE_PROVENANCE_DROP = {"C-2bae9d6e0416","C-9adc766812fb","C-6336c69d4331",
                         "C-f3823734dde0","C-f08804bed58f","C-5d974b75bb58",
                         "C-0811205e7f11","C-996f4ec1c624","C-97f5981b9582"}
MERGE_KEEP_SEPARATE_IDS = {"C-d18b8a5fa203","C-b6b1b1878dc6"}
MERGE_TARGET_NAME_OVERRIDE = {
    "C-402ee73d9e35":"禁止 blind retry",
    "C-0dd29cfabb0c":"禁止 blind retry",
}
for cid in merge_rows:
    if cid in MERGE_PROVENANCE_DROP or cid in MERGE_KEEP_SEPARATE_IDS:
        continue
    v = verdicts[cid]
    if cid in MERGE_TARGET_NAME_OVERRIDE:
        key=normkey(MERGE_TARGET_NAME_OVERRIDE[cid])
        if key in name_to_keep:
            union(name_to_keep[key], cid)
            continue
    t = (v.get("merge_into") or "").strip()
    if t in parent:
        union(t, cid)
    else:
        reason = v.get("reason") or ""
        m = re.search(r"(?:duplicate of|併入|指向)\s*[：「:]?\s*([^：:；;]+)", reason, re.I)
        found = None
        if m:
            cand = normkey(m.group(1))
            if cand in name_to_keep:
                found = name_to_keep[cand]
        if not found:
            cn = normkey(clean_name_of(cid))
            if cn in name_to_keep:
                found = name_to_keep[cn]
        if found:
            union(found, cid)

for nk, cid in name_to_keep.items():
    same = [x for x in keep_rows if normkey(clean_name_of(x)) == nk]
    if len(same) > 1:
        rep = PREF.get(nk) or choose_pref(same)
        for x in same:
            union(rep, x)

# Manual family mapping by canonical names (resolved after union). Helpers find KEEP by clean name.
def kid(name):
    nk = normkey(name)
    if nk in name_to_keep:
        return name_to_keep[nk]
    for cid in keep_rows:
        if normkey(clean_name_of(cid)) == nk:
            return cid
    return None

def merge_into_name(src_ids, target_name):
    t = kid(target_name)
    if not t:
        return False
    for s in src_ids:
        if s in parent and s != t:
            union(t, s)
    return True

# No blanket family collapsing: all 293 independent KEEP verdicts remain candidates.
# Only merge (1) explicit agent MERGE_INTO verdicts handled above, (2) exact normalized duplicates,
# and (3) a small audited list of true bilingual/orthographic synonyms.
DROP_IDS = set(MERGE_PROVENANCE_DROP)
MANUAL_TRUE_SYNONYMS = {
    "效果對帳": "效應對帳",
    "執行 journal": "execution journal",
    "執行日誌": "execution journal",
    "冪等": "Idempotency",
    "冪等鍵": "Idempotency Key",
    "五件契約": "五件家族",
    "Audit Sidecar": "Audit Sidecars",
}
preferred_target_ids = set(PREF.values())
for src_name, tgt_name in MANUAL_TRUE_SYNONYMS.items():
    src_ids=[c for c in keep_rows if clean_name_of(c) == norm(src_name)]
    tgt=kid(tgt_name)
    if tgt:
        for sid in src_ids:
            if sid != tgt:
                union(tgt, sid)
        preferred_target_ids.add(tgt)

# Owner/Checker duplicate: prefer LAFE id
ownercheck = [c for c in keep_rows if clean_name_of(c) == "Owner/Checker"]
if ownercheck:
    rep = PREF["owner/checker"] if PREF["owner/checker"] in ownercheck else choose_pref(ownercheck)
    for c in ownercheck:
        if c != rep:
            union(rep, c)

# Apply manual DROP ids: remove them from their components, mark dropped.
for c in list(DROP_IDS):
    parent[c] = c  # isolate

# Build final components from parent, excluding DROP ids
comps = collections.defaultdict(list)
for cid in non_drop:
    if cid in DROP_IDS:
        continue
    comps[find(cid)].append(cid)

# A component may include merges; choose representative among KEEP in component
final_concepts = []
decision = {}
for root, members in comps.items():
    keeps = [m for m in members if m in keep_rows]
    if not keeps:
        # chain only merges; choose highest occurrence
        rep = max(members, key=lambda x: int(meta[x].get("occurrence_count") or 0))
    else:
        tmembers = [m for m in keeps if m in preferred_target_ids]
        if root in preferred_target_ids:
            rep = root
        elif tmembers:
            rep = tmembers[0]
        else:
            rep = choose_pref(keeps)
    # Canonical name/definition: prefer a KEEP in component with clean fields.
    if rep not in keep_rows:
        rep = choose_pref(keeps + [rep]) if keeps else rep
    canonical_name = clean_name_of(rep)
    defn = norm(verdicts.get(rep, {}).get("clean_definition") or "")
    if not defn:
        # try any KEEP member
        for k in keeps:
            if verdicts[k].get("clean_definition"):
                rep = k; canonical_name = clean_name_of(k); defn = norm(verdicts[k]["clean_definition"]); break
    if not defn:
        d0 = norm(meta[rep]["definition"])
        d0 = re.sub(r"^#+\s*", "", d0)
        defn = f"{canonical_name}：{d0}"
    if normkey(canonical_name) not in normkey(defn) and canonical_name.casefold() not in defn.casefold():
        defn = f"{canonical_name}：{defn}"
    if canonical_name == "ComputationalCapabilityManifest":
        defn = "ComputationalCapabilityManifest 是 Mission／FUO 經 Computation Admission Gate 與 SBB／OSS／solver scout 後，在 REUSE／ADAPT／BUILD 決策形成的計算能力清單，送入 DCCF Compilation Recipe、ComputationAdapter 與後續 qualification／promotion。"
    if canonical_name == "AES":
        defn = "AES 是施工引擎與帳本宿主，也是五件之外唯一控制面，承載單一收據帳，禁止第二權威根。"
    if rep == "C-d18b8a5fa203":
        canonical_name = "產品只投影"
        defn = "產品只投影：產品只投影 shared infrastructure；投影不得被當作產品本體或產品身份。"
    if rep == "C-b6b1b1878dc6":
        canonical_name = "可讀投影"
        defn = "可讀投影是須與可啟動成品明確區分的投影；可讀不等於可啟動。"
    cat = category_of(rep)
    m = meta[rep]
    consumers = (m.get("consumer_refs") or "").strip()
    if not consumers:
        if cat in ("PAVE","IOEL","CAME","SPFR","LAFE"):
            consumers = cat
        elif cat == "KERNEL":
            consumers = "K-DELEGATION-DECAY;K-EFFECT-RECONCILIATION;K-EVOLUTION-ELIGIBILITY;K-PERMIT-INTERCEPTION"
        else:
            consumers = "PAVE;IOEL;CAME;SPFR;LAFE"
    cs=[x.strip() for x in consumers.split(";") if x.strip()]
    if cat in ("PAVE","IOEL","CAME","SPFR","LAFE") and cat not in cs:
        cs.insert(0,cat)
    consumers=";".join(dict.fromkeys(cs))
    # aliases from all members' clean/original names
    aliases = []
    for x in members:
        cand_names=[]
        if x != rep:
            cand_names=[meta[x]["canonical_name"]]
        else:
            # keep an old v1 name only when it is a real orthographic variant of the new canonical name
            old=meta[x]["canonical_name"]
            if normkey(old) and (normkey(old) in normkey(canonical_name) or normkey(canonical_name) in normkey(old)):
                cand_names=[old]
        for nm in cand_names:
            nm = norm(nm)
            if nm and normkey(nm) != normkey(canonical_name) and nm not in aliases:
                aliases.append(nm)
    # locator snippet
    try:
        locs = json.loads(m.get("locators") or "[]")
    except Exception:
        locs = []
    snippet = locs[0].get("snippet","") if locs and isinstance(locs[0], dict) else m["definition"][:180]
    primary_item_id=m["primary_item_id"]; primary_path=m["primary_path"]; primary_line=m["primary_line"]
    primary_sha256=m["primary_sha256"]; primary_snippet_sha256=m["primary_snippet_sha256"]
    if canonical_name == "ComputationalCapabilityManifest":
        a=source_anchor("L0-000354",2283)
        primary_item_id=a["primary_item_id"]; primary_path=a["primary_path"]; primary_line=a["primary_line"]
        primary_sha256=a["primary_sha256"]; primary_snippet_sha256=a["primary_snippet_sha256"]; snippet=a["primary_snippet"]
    if canonical_name == "JIT 模組的可見性投影邊界":
        a=source_anchor("L0-000354",14997)
        primary_item_id=a["primary_item_id"]; primary_path=a["primary_path"]; primary_line=a["primary_line"]
        primary_sha256=a["primary_sha256"]; primary_snippet_sha256=a["primary_snippet_sha256"]; snippet=a["primary_snippet"]
    LOCATOR_OVERRIDES = {
        "EXECUTION_BINDING/1":("L0-000359",15085),
        "Protocol 介面契約":("L0-006869",1540),
        "PromotionDecision":("L0-007150",1085),
        "ProjectionContract":("L0-007139",971),
    }
    if canonical_name in LOCATOR_OVERRIDES:
        a=source_anchor(*LOCATOR_OVERRIDES[canonical_name])
        primary_item_id=a["primary_item_id"]; primary_path=a["primary_path"]; primary_line=a["primary_line"]
        primary_sha256=a["primary_sha256"]; primary_snippet_sha256=a["primary_snippet_sha256"]; snippet=a["primary_snippet"]
    if canonical_name == "AES":
        for tag,rel,p,sha,lines in PACKS:
            if tag=="PACK40":
                sn=lines[21].strip()[:240]
                primary_item_id="PACK40"; primary_path=rel; primary_line="22"; primary_sha256=sha
                primary_snippet=sn; primary_snippet_sha256=sha_text(sn); snippet=sn
                break
    if primary_item_id == "PACK39/40":
        anchor=v3_anchor(canonical_name) or pack_anchor(canonical_name)
        if anchor:
            primary_item_id=anchor["primary_item_id"]; primary_path=anchor["primary_path"]
            primary_line=anchor["primary_line"]; primary_sha256=anchor["primary_sha256"]
            primary_snippet_sha256=anchor["primary_snippet_sha256"]; snippet=anchor["primary_snippet"]
    new_id = "C11-" + hashlib.sha256((rep + "|" + normkey(canonical_name)).encode("utf-8")).hexdigest()[:12]
    status = "CONFLICT_RESOLVED" if m["disposition"] == "CONFLICT_RESOLVED" else "ADOPT_UPGRADED"
    basis = "V1_CONFLICT_WINNER" if m["disposition"] == "CONFLICT_RESOLVED" else (
            "V1_CORE_LEXICON" if m["adopt_rule"] == "CORE_LEXICON" else "V1_SEMANTIC_KEEP")
    loop_defaults = {
        "PAVE":"意圖→意圖卡→見證/NO_DEAL→派工邊(Grant∩lease)→入帳四態(ERC)→接受/拒絕",
        "IOEL":"派工→執行journal(attempt)→HANDOFF→checker→四態入帳→續跑/冷啟",
        "CAME":"入帳→寫入閘(驗收+as-of/TTL)→記憶召回→組包(brief/memory pack)→派工",
        "SPFR":"帳本/記憶→唯讀投影→名牌/觀測台→Owner 接受/拒絕",
        "LAFE":"派工→席位施工→checker 四分法→四態入帳→量測四數→升格/退場",
        "KERNEL":"Grant 交集→派工邊→效應/寫入閘→升格/退場",
        "GOVERNANCE":"意圖→判準→帳本→投影→Owner 接受",
        "CROSS_CUTTING":"意圖→判準→帳本→投影→Owner 接受",
    }
    loop_path = (m.get("closed_loop_path") or "").strip() or loop_defaults.get(cat, "意圖→判準→帳本→投影")
    row = {
        "concept_id": new_id,
        "canonical_name": canonical_name,
        "aliases": ";".join(aliases),
        "category": cat,
        "namespace": m["namespace"],
        "consumer_refs": consumers,
        "concept_type": m["concept_type"],
        "status": status,
        "adopt_basis": basis,
        "definition": defn,
        "legacy_v1_concept_id": rep,
        "primary_item_id": primary_item_id,
        "primary_path": primary_path,
        "primary_line": primary_line,
        "primary_sha256": primary_sha256,
        "primary_snippet_sha256": primary_snippet_sha256,
        "primary_snippet": snippet,
        "source_date_hint": "",
        "version_tag": "baseline-v1.1",
        "version_digest": f"v1:{sev1_digest}",
        "trace_chapter": "",
        "closed_loop_path": loop_path,
    }
    final_concepts.append(row)
    decision[rep] = {"action":"KEEP_ADOPT","new_id":new_id,"canonical_name":canonical_name}
    for x in members:
        if x != rep:
            decision[x] = {"action":"MERGE_INTO","new_id":new_id,"canonical_name":canonical_name}

for c in DROP_IDS:
    decision[c] = {"action":"DOWNGRADE_TO_PROVENANCE_ONLY","new_id":"","canonical_name":""}
for c in verdicts:
    if c not in decision:
        decision[c] = {"action":"DOWNGRADE_TO_PROVENANCE_ONLY","new_id":"","canonical_name":""}

# R5-01 guard: an explicit reason naming a merge target must agree with the
# actual v1.1 target.  This catches plausible-looking but wrong name overrides.
reason_target_failures = []
for cid in merge_rows:
    d = decision.get(cid, {})
    if d.get("action") != "MERGE_INTO":
        continue
    reason = verdicts[cid].get("reason") or ""
    m = re.search(r"duplicate of\s*[：「:]?\s*([^：:；;—–]+)", reason, re.I)
    if not m:
        # Chinese curation reasons commonly start with the intended target
        # name followed by an em dash and rationale.
        m = re.match(r"^\s*([^—–]+?)\s*[—–]", reason)
    if not m:
        continue
    named = normkey(m.group(1))
    tgt = d.get("new_id", "")
    if not tgt:
        reason_target_failures.append({"v1_concept_id":cid,"reason_target":m.group(1),"actual_target":""})
        continue
    target_row = next((r for r in final_concepts if r["concept_id"] == tgt), None)
    # Measure against the canonical name of the actual final target, not a
    # pre-clean review label or a member of the component.
    if target_row is None or normkey(target_row["canonical_name"]) != named:
        reason_target_failures.append({"v1_concept_id":cid,"reason_target":m.group(1),
                                       "actual_target":target_row["canonical_name"] if target_row else ""})
assert not reason_target_failures, reason_target_failures

# Add the deep-extraction concept from Owner instruction + research 01 (semantic provenance only).
rp01 = r"C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\research\2026-12-27_五SESSION_SUNF-VNMCE整合研究包\01_五SESSION整合完整方案CKRS\CKRS_五SESSION整合完整方案_原始意圖_A_B_C_GENIE_2026-12-27.md"
rp01_sha = hashlib.sha256(open(rp01,"rb").read()).hexdigest()
rp01_line = 35
quote = "「德」是勢場非閘門，價值只選路不判定。"
deep_id = "C11-" + hashlib.sha256(b"DEEP-DYNAMICS-FIELD-ATTRACTOR").hexdigest()[:12]
final_concepts.append({
    "concept_id": deep_id,
    "canonical_name": "德勢場（勢場梯度／吸引子語義）",
    "aliases": "德勢場;勢場語意;勢場梯度;吸引子",
    "category": "GOVERNANCE",
    "namespace": "BASELINE-ADJUDICATION",
    "consumer_refs": "PAVE",
    "concept_type": "INVARIANT",
    "status": "ADOPT_UPGRADED",
    "adopt_basis": "DEEP_EXTRACTION_OWNER_INTENT",
    "definition": "德勢場是價值選擇的勢場梯度與吸引子語義，只作語意溯源與選路，不是工程閘門、扣分或權重；任何把勢場壓成閘門／扣分的用法須登記為語意轉換。",
    "legacy_v1_concept_id": "",
    "primary_item_id": "RESEARCH-01-2026-12-27",
    "primary_path": "research/2026-12-27_五SESSION_SUNF-VNMCE整合研究包/01_五SESSION整合完整方案CKRS/CKRS_五SESSION整合完整方案_原始意圖_A_B_C_GENIE_2026-12-27.md",
    "primary_line": str(rp01_line),
    "primary_sha256": rp01_sha,
    "primary_snippet_sha256": sha_text(quote),
    "primary_snippet": quote,
    "source_date_hint": "2026-12-27",
    "version_tag": "baseline-v1.1",
    "version_digest": f"v1:{sev1_digest}",
    "trace_chapter": "",
    "closed_loop_path": "哲學語意溯源→價值選路；不作工程權重或閘門",
})

# PROVENANCE_ONLY blind-audit false negatives promoted in v1.1 (not part of v1 adopted set).
fn_spec = {
    "C-29678de7e25e": {
        "name":"Ordered Mechanism", "category":"CROSS_CUTTING", "consumers":"PAVE;SPFR",
        "aliases":"Ordered mechanism;有序機制",
        "definition":"Ordered Mechanism 是 SelectionContext→InteractionIntent→owner validation→task/session projection 的固定順序，保留 owner validation 邊界。"},
    "C-d7b2be7bd6ee": {
        "name":"Minimal Sufficient Path", "category":"CROSS_CUTTING", "consumers":"PAVE;IOEL;LAFE",
        "aliases":"最小充分路徑",
        "definition":"Minimal Sufficient Path 先凍結高價值 User Job、取准入來源、做最小 Artifact、以最簡 surface 執行並收 receipt；只有證據顯示能力不足才加 runtime investment。"},
    "C-d11eb709ffee": {
        "name":"Producer/Consumer Initial State", "category":"IOEL", "consumers":"IOEL",
        "aliases":"Initial producer/consumer state;初始交接狀態",
        "definition":"Producer/Consumer Initial State 要求 payload 先通過 schema/authority precondition，並帶 correlation_id、operation_id、schema_version，作為可重用的執行交接 envelope 契約。"},
}
for cid, spec in fn_spec.items():
    m = meta[cid]
    try:
        locs = json.loads(m.get("locators") or "[]")
    except Exception:
        locs = []
    snippet = locs[0].get("snippet","") if locs and isinstance(locs[0], dict) else m["definition"][:180]
    new_id = "C11-" + hashlib.sha256(("FN|" + cid + "|" + spec["name"]).encode("utf-8")).hexdigest()[:12]
    final_concepts.append({
        "concept_id": new_id,
        "canonical_name": spec["name"],
        "aliases": spec["aliases"],
        "category": spec["category"],
        "namespace": m["namespace"],
        "consumer_refs": spec["consumers"],
        "concept_type": m["concept_type"],
        "status": "ADOPT_UPGRADED",
        "adopt_basis": "DEEP_EXTRACTION_PROVENANCE_FALSE_NEGATIVE",
        "definition": spec["definition"],
        "legacy_v1_concept_id": cid,
        "primary_item_id": m["primary_item_id"],
        "primary_path": m["primary_path"],
        "primary_line": m["primary_line"],
        "primary_sha256": m["primary_sha256"],
        "primary_snippet_sha256": m["primary_snippet_sha256"],
        "primary_snippet": snippet,
        "source_date_hint": "",
        "version_tag": "baseline-v1.1",
        "version_digest": f"v1:{sev1_digest}",
        "trace_chapter": "",
        "closed_loop_path": loop_defaults.get(spec["category"], "意圖→判準→帳本→投影"),
    })
    decision[cid] = {"action":"PROMOTED_TO_ADOPTED","new_id":new_id,"canonical_name":spec["name"]}

# Source-anchored replacements for the three invalid generic-cluster FN promotions.
source_additions = [
    {"key":"SOURCE_TO_PROSE_TRACE","name":"SourceToProseTrace","category":"CAME","namespace":"SWOF-GENIE","consumers":"CAME;PAVE",
     "concept_type":"STATE_MACHINE","aliases":"UNMAPPED→ROUTED→PROSE_LANDED;來源轉正文追蹤",
     "definition":"SourceToProseTrace 是來源到正文的追蹤狀態機：UNMAPPED→ROUTED 需 owner／requirement；ROUTED→PROSE_LANDED 需實際 prose locator；任一 upstream drift 可轉 INVALIDATED，且沒有自動 PASS transition。",
     "item_id":"L0-003081","line":565},
    {"key":"USER_REAPPROVAL_REQUIRED","name":"USER_REAPPROVAL_REQUIRED","category":"PAVE","namespace":"SWNF","consumers":"PAVE",
     "concept_type":"POLICY","aliases":"重批要求;重新核准",
     "definition":"當新增螢幕錄製／無障礙擷取範圍、外部寫入／付款／帳戶變更、新供應商憑證或秘密、可執行外掛／原生擴充／二進位下載、提權或保護路徑擴張、或資料敏感度／匯出範圍擴大時，必須進入 USER_REAPPROVAL_REQUIRED 重新核准。",
     "item_id":"L0-000365","line":18674},
    {"key":"PROVIDER_CURRENTNESS_RULE","name":"Provider Currentness Rule","category":"KERNEL","namespace":"SWNF",
     "consumers":"K-EVOLUTION-ELIGIBILITY;PAVE","concept_type":"POLICY","aliases":"Named Technology / Provider Currentness Rule;供應商現行性規則",
     "definition":"Named Technology／Provider Currentness Rule 要求具名技術僅作 donor／reference；正式採用須依 NeedGap→SBB→exact pin/protocol revision→license/security/supply-chain/currentness→permission/data boundary→same-workload qualification→explicit binding→drift/requalification→exit readback，且 support/currentness observed 不等於 installed/bound/active/accepted。",
     "item_id":"L0-000360","line":10329},
]
for spec in source_additions:
    a=source_anchor(spec["item_id"], spec["line"])
    nid="C11-"+hashlib.sha256(("SRC|"+spec["key"]).encode("utf-8")).hexdigest()[:12]
    final_concepts.append({
        "concept_id":nid,"canonical_name":spec["name"],"aliases":spec["aliases"],
        "category":spec["category"],"namespace":spec["namespace"],
        "consumer_refs":spec["consumers"],"concept_type":spec["concept_type"],"status":"ADOPT_UPGRADED",
        "adopt_basis":"SOURCE_ANCHORED_DEEP_EXTRACTION","definition":spec["definition"],
        "legacy_v1_concept_id":"","primary_item_id":a["primary_item_id"],"primary_path":a["primary_path"],
        "primary_line":a["primary_line"],"primary_sha256":a["primary_sha256"],
        "primary_snippet_sha256":a["primary_snippet_sha256"],"primary_snippet":a["primary_snippet"],
        "source_date_hint":"","version_tag":"baseline-v1.1","version_digest":f"v1:{sev1_digest}",
        "trace_chapter":"","closed_loop_path":loop_defaults.get(spec["category"],"意圖→判準→帳本→投影"),
    })

# Current-ticket governance concepts not present in v1 (Owner instruction record).
owner_file = os.path.join(ROOT, "state", "OWNER-INSTRUCTION-2026-12-28.md")
owner_lines = open(owner_file, encoding="utf-8").read().splitlines()
owner_sha = hashlib.sha256(open(owner_file, "rb").read()).hexdigest()
def owner_loc(keyword):
    for i, line in enumerate(owner_lines, 1):
        if keyword in line:
            return i, line
    return 1, owner_lines[0]

policy_specs = [
    ("無配額分配（成本只記錄）", "PAVE;LAFE", "OWNER_SUPERSEDE",
     "本票不設 token／時間／工作單位額度與百分比分配；成本只記錄回報，不因成本縮小範圍、切片或停工；誤處置 >5% 整批退回是品質判準，不是配額。", "不設 token"),
    ("無 elapsed 停工上限（成本只記錄）", "PAVE;LAFE", "OWNER_SUPERSEDE",
     "無 elapsed 上限作為停工、切片或降級理由；成本只記錄；品質門與硬安全門仍保留。", "elapsed"),
    ("單一最終 Owner 接受", "PAVE;SPFR", "OWNER_POLICY",
     "本票只在最終成品停等 Owner 接受一次；接受卡須揭露 UNKNOWN；技術通過、Owner 接受與對外發布分欄。", "停等 Owner 接受一次"),
    ("源礦唯讀 ACL 強制", "PAVE;CAME", "OWNER_POLICY",
     "源礦除本次 ACL 設定外唯讀；唯讀須以作業系統 ACL 落地並附封印證據，不得只以雜湊紀律宣稱 ACL。", "源礦 ACL"),
    ("討論稿無施工引用資格", "PAVE;CAME", "OWNER_POLICY",
     "討論稿不具施工引用資格；只可作定案／被推翻語意溯源，引用須回首版基線或現行版本。", "討論稿無"),
    ("基線整包不可變（Additive）", "PAVE;IOEL", "OWNER_POLICY",
     "基線發版後整包不可變；修正只能新增版本並保留舊版可回滾，不改舊版 bytes。", "整包不可變"),
    ("第二席 checker 過門", "PAVE;LAFE", "OWNER_POLICY",
     "v1.1 本體須由獨立第二席 checker 複核過門，才可呈報 Owner 接受；maker 不得自判過門。", "第二席 checker"),
]
for i,(name, consumers, basis, defn0, kw) in enumerate(policy_specs, 1):
    ln, quote = owner_loc(kw)
    pid = "C11-" + hashlib.sha256(("OWNER|" + name).encode("utf-8")).hexdigest()[:12]
    final_concepts.append({
        "concept_id": pid, "canonical_name": name, "aliases": "",
        "category":"GOVERNANCE", "namespace":"BASELINE-ADJUDICATION", "consumer_refs":consumers, "concept_type":"POLICY",
        "status":"ADOPT_UPGRADED", "adopt_basis":basis, "definition":defn0,
        "legacy_v1_concept_id":"", "primary_item_id":"OWNER-INSTRUCTION-2026-12-28",
        "primary_path":"state/OWNER-INSTRUCTION-2026-12-28.md", "primary_line":str(ln),
        "primary_sha256":owner_sha, "primary_snippet_sha256":sha_text(quote),
        "primary_snippet":quote[:300], "source_date_hint":"2026-12-28",
        "version_tag":"baseline-v1.1", "version_digest":f"v1:{sev1_digest}", "trace_chapter":"",
        "closed_loop_path":"意圖→判準→帳本→投影→Owner 接受",
    })

# Locator re-anchorings required after independent semantic review (R5-05).
# Each anchor cites either a single defining line or a short declared range.
ANCHOR_OVERRIDES = {
    "CEL": ("PACK40", 133),
    "提取升級基線": ("PACK40", 61, 64),
    "AES": ("PACK40", 125),
    "PAVE": ("PACK40", 119, 123),
    "IOEL": ("PACK40", 119, 123),
    "CAME": ("PACK40", 119, 123),
    "SPFR": ("PACK40", 119, 123),
    "LAFE": ("PACK40", 119, 123),
    "修補投影": ("L0-001495", 783, 788),
    "Require Scoped Release Token": ("L0-005167", 8149),
    "USER_REAPPROVAL_REQUIRED": ("L0-000365", 18674, 18681),
    "Verify Grant Scope/Expiry": ("L0-000388", 17339, 17348),
    "ComputationalCapabilityManifest": ("L0-000354", 2271, 2299),
    "六維語意傳輸記憶協議": ("L0-001002", 22, 28),
    "冷啟動投影帳冊": ("L0-001099", 6396, 6406),
    "Provider Currentness Rule": ("L0-000360", 10331, 10346),
    "五件家族": ("PACK40", 119, 123),
    "前置兩期": ("PACK39", 78),
    "常駐編制": ("PACK40", 251),
    "平行三軌": ("PACK40", 214),
    "強制自我 RCA": ("PACK40", 38),
    "無 LOOP 上限": ("PACK40", 38),
    "拓撲決策表": ("PACK40", 139),
    "按件預算": ("PACK40", 129, 137),
    "禁止 blind retry": ("L0-000350", 448, 461),
    "不建立第二 TQAEP": ("L0-000351", 2930, 2935),
    "GENIE 不自行 custody/settle 用戶交易本金": ("L0-000378", 18894, 18898),
    "MAKER": ("PACK40", 106),
    "Owner 接受": ("V3-STANDARD", 152),
    "OWNER_EXPLICIT": ("V3-STANDARD", 122),
    "PromotionDecision": ("L0-007150", 1086),
    "一常駐+按需 checker": ("PACK40", 221),
    "殘餘帳": ("V3-STANDARD", 155, 161),
    "自舉階梯": ("PACK40", 145, 152),
    "語意愛飛輪": ("L0-000904", 773),
    "記憶引擎": ("L0-000386", 3491),
    "源礦唯讀 ACL 強制": ("OWNER-INSTRUCTION-2026-12-28", 20),
    "無 elapsed 停工上限（成本只記錄）": ("OWNER-INSTRUCTION-2026-12-28", 7),
    "討論稿無施工引用資格": ("OWNER-INSTRUCTION-2026-12-28", 16),
}

# Definition sharpenings grounded in the cited line/range.  These remove
# unsupported extrapolations and keep cross-language anchors semantically
# checkable instead of treating a title or a one-word label as a definition.
DEF_OVERRIDES = {
    "CEL": "CEL：與表格規則共同構成 PAVE 唯一執法面（表格＋CEL）的政策表達式能力；SWOF policy 能力清單列有 CEL policies。",
    "提取升級基線": "提取升級基線：B 的現行形雙物件之一（源礦＋提取升級基線）；由源礦完整提取、處置、語意升級而成的凍結版本，是日常唯一引用面。",
    "AES": "AES 是五件之外唯一控制面與帳本物理宿主，承載單一收據帳（append-only、digest），禁止第二權威根。",
    "PAVE": "PAVE（Paved-path Authorization with Verifiable Evidence）：制度面；擁有意圖卡、共同可行見證與型別化拒絕、政策判定面、lease、完成四態語意（ERC／分母凍結／缺陷字典序）、NO_DEAL 放鬆階梯、晉升門；不施工、不存記憶、不呈現，掛派工邊＋記憶邊界兩攔截點。",
    "IOEL": "IOEL（Interaction–Orchestration–Execution, Ledger-governed）：身體面；三層骨架（L1 總管接待／L2 JIT 副房殼零權限／L3 工作房施工）、層間契約、HANDOFF、殼輪替冷啟、排程與自維護執行；不判完成、不定政策、不擁有各件引擎選型。",
    "CAME": "CAME（Context-Atlas-Memory-Engine，GBRAIN 資料腦技術實現）：記憶面；五層（封存／釘選／圖冊／分流／邊界）、引擎選型、寫入閘、provenance／到期、RCA 三型、召回量測、manifest；不派工、不判完成；單向引用帳本禁雙寫。",
    "SPFR": "SPFR（Single-Persona Facade Roster）：臉面；名牌名冊、觀測台投影、事件→呈現表、轉向摘要、故障白話化；不持憑證、不判定、不存真相；刪整層無損。",
    "LAFE": "LAFE（Ledger-governed Agent Fleet Execution）：手面；編制名冊、供應登記與執行路由、派工路由、checker／RCA 觸發、findings 四分法、退場量測；不擁有記憶／政策／監控備份選型；受帳本管轄非擁有帳本。",
    "人格核引擎": "人格核引擎：ASCE-7A 視角下的人格核引擎；目前十二角融核引擎未明確實作 L 軸（生命週期），L 軸由 ASCE-7A 負責語意單元的出生、修補、變異、選擇、投影與退役；AURORA 若要成為 ASCE-7A N 軸的認知引擎，應補充 L 軸的修補與演化記錄。",
    "External.Release": "External.Release：代表外部已接受之精確營運身分（exact externally accepted operational identity）的發布概念。",
    "Human/Release Gate Last": "Human/Release Gate Last：人類／發布閘門必須位於最後；no local author-side document may self-mint production acceptance（任何本地作者端文件皆不得自行授予正式量產驗收）。",
    "Require Scoped Release Token": "Require Scoped Release Token：發布／交付的外部副作用必須持有具 scope 的 release token 與精確目標（exact target），不得以無範圍限制的憑證放行。",
    "USER_REAPPROVAL_REQUIRED": "USER_REAPPROVAL_REQUIRED（when any is true）：新增 Screen Recording／accessibility capture scope、Mail Send／external write／payment／account mutation、新供應商 credential／secret、executable plugin／native extension／new binary download、privilege／elevation 或 protected path expansion、或資料 sensitivity／export scope 擴大時，必須進入 USER_REAPPROVAL_REQUIRED 重新核准。",
    "Verify Grant Scope/Expiry": "Verify Grant Scope/Expiry：在 Resolve/revocation sequence 中，grant 用於 bounded projection 前必須驗證其 scope 與 expiry，確保未超出授權範圍或有效期限；epoch／revocation 變更使依賴快取與收據失效。",
    "Attempt": "Attempt 是單調遞增的本機嘗試編號（monotonic local attempt number），用於區分同一邏輯動作的重試。",
    "Cleanup / Recovery": "Cleanup / Recovery：清理失敗或中止實驗時，將實驗標記失效（invalidate experiment）並保留原始證據（preserve raw evidence）。",
    "Retryability": "Retryability：僅在取得新或修正後的來源時成立（only after new/corrected source）；不得以重跑同一模型作為重試依據（not by re-running same model）。",
    "禁止 blind retry": "禁止 blind retry：遇到 UNKNOWN_EFFECT 時，禁止對未改變前因或未取得新證據的失敗操作盲目重試；必須先 HOLD→re-observe→reconcile，之後才決定 repair、rollback 或繼續。",
    "Candidate Memory": "Candidate Memory 是記憶引擎中允許以非同步方式（async allowed）處理的候選記憶。",
    "ComputationalCapabilityManifest": "ComputationalCapabilityManifest 是 Mission／FUO 經 Computation Admission Gate 與 DOC-27 capability／OSS／solver scout 後，在 REUSE／ADAPT／BUILD 決策形成的計算能力清單，送入 DCCF Compilation Recipe、ComputationAdapter 與後續 qualification／promotion。",
    "FTS5": "FTS5：SWNF 最新藍圖採用的 SQLite 全文檢索索引元件，與 SQLite、Git、受控檔案及按需 Ontology 同列；外部記憶系統視為可替換的檢索／記憶供應者。",
    "六維語意傳輸記憶協議": "六維語意傳輸記憶協議（6D-STP-Memory｜Six-Dimensional Semantic Teleportation Memory Protocol）：把記憶壓縮成可驗證、可授權、可重建、可合併、可撤回的語意記憶膠囊，透過六維治理向量完成快速路由、權限裁決、摘要傳輸、目標端重建與記憶合併的協議契約。",
    "修補投影": "修補投影：每個使用者遇到不同 bug／edge case／環境差異，都把修補投影回帳池，形成 open-source-style improvement loop（群體改善迴圈）。",
    "冷啟動投影帳冊": "冷啟動投影帳冊（Projection Ledger）：任務、能力、路由、模型、工具、記憶、Evidence、FailureCard、SkillPatch 的可回放投影帳冊；主要功能是下次遇到相似任務時不重新思考整條路。",
    "單人格總管": "單人格總管：由單一人格總管統一管理系統人格狀態與對外表現；運行上搭配 SPFR 名牌、CAME 記憶包＋manifest、殼輪替冷啟，連續性由系統負責。",
    "Developer Test ≠ TQAEP": "Developer Test ≠ TQAEP：開發者測試不等同 TQAEP，不得以 developer test 取代 TQAEP 資格；兩者屬不同資格／驗收層。",
    "ECP/TQAEP": "ECP/TQAEP：保留唯一的正式施工與資格體系；ECP 對應 execution，TQAEP 對應 qualification。",
    "不建立第二 TQAEP": "不建立第二 TQAEP：在避免過度工程化 Hard Limits 下，不得建立第二個 TQAEP，以維持單一資格權威。",
    "Automatic Self-promotion": "Automatic Self-promotion 必須被拒絕（REJECT），候選狀態不得自動轉為升格。",
    "GENIE 不自行 custody/settle 用戶交易本金": "GENIE 不自行 custody/settle 用戶交易本金：在三個商業原則中，GENIE 不自行託管或結算用戶交易本金的邊界原則。",
    "MAKER": "MAKER（GENIE MAKER）意圖編譯工廠：OS 級、複用 SWNF GENIE 基礎設施、無第二權威根；產出 Artifact Candidate，不是驗收者、不是日常入口。",
    "Owner 接受": "Owner 接受：Owner 對交付作出 ACCEPT／REJECT 的明確決定；gate 只產生 technical_pass 與 ready_for_owner_acceptance，Owner ACCEPT 後才可設 private_deliverable_accepted=true；接受不含施工授權。",
    "OWNER_EXPLICIT": "OWNER_EXPLICIT：原意保真軸上的明確 Owner 意圖／要求（verified Owner intent）；AI 推導／摘要不得升格為 OWNER_EXPLICIT，衝突保留不得靜默合併。",
    "PromotionDecision": "PromotionDecision 是升格的明確權限收據（explicit authority receipt），也是 DOC-13 capability promotion 唯一可改 lifecycle 的 authority act；它不是 Gate，也不是 RuntimeBinding。",
    "TQAEP Router EDGE(模糊適用性)": "TQAEP Router EDGE（模糊適用性）：ambiguous applicability resolves explicitly；要求對模糊適用性作出明確裁決。",
    "TQAEP Router NONTRIGGER(無關任務)": "TQAEP Router NONTRIGGER（無關任務）：unrelated task does not trigger；確保無關任務不會觸發管線。",
    "TQAEP 應於 DEV/OPS 實際執行前完成並凍結": "TQAEP 應於 DEV/OPS 實際執行前完成並凍結：TQAEP 必須在 DEV/OPS 實際執行前完成並凍結，作為後續執行所依據的既定資格結果。",
    "一常駐+按需 checker": "一常駐＋按需 checker：採一位常駐 checker、按需啟用 checker，加紙面備援與 DSH 槽的驗證編制；任務時編譯最小拓撲。",
    "五件家族": "五件家族：PAVE（制度）、IOEL（身體）、CAME（記憶）、SPFR（臉）、LAFE（手）五件核心契約共同構成的契約家族。",
    "凍結設計基線": "凍結設計基線：完整提取、處置、語意升級為凍結設計基線；提取完源礦封存唯讀，日常只引用基線；不原地升級、不回寫源礦、不發 B v2、不直接引用源礦作現行規格。",
    "前置兩期": "前置兩期：第 0 期紙面定版→第 1 期宿主前置門；過了就開生產線，不等試驗。",
    "常駐編制": "常駐編制：常駐部件總量 ≤4、一期 3；按件預算不挪用，超額在本件內砍舊換新。",
    "平行三軌": "平行三軌：依包 39 採兩前置期＋生產線平行三軌，讓真實工單提前；包 37 舊串聯節奏降為歷史。",
    "強制自我 RCA": "強制自我 RCA：每 5 輪未結案強制自我 RCA 修機制後續跑；不得以輪次上限停工等授權。",
    "技術通過": "技術通過：gate 只產生 technical_pass=true、ready_for_owner_acceptance=true；Owner 作 ACCEPT／REJECT 後才可設 private_deliverable_accepted=true，缺 Owner 決定停 AWAITING_OWNER_ACCEPTANCE。",
    "拓撲決策表": "拓撲決策表：編制三層中的拓撲層，每任務編譯最小拓撲（預設單席＋原生 subagents）；拓撲決策表編譯器本體延後，不先建。",
    "按件預算": "按件預算：部件預算按件編列，超額在本件內砍舊換新、不准挪用他件額度；合計常駐 ≤4、第一期 3，分配為 PAVE 0／IOEL ≤2／CAME ≤1／SPFR 0／LAFE ≤1。",
    "無 LOOP 上限": "無 LOOP 上限：執行迴圈不設固定次數上限；每 5 輪未結案強制自我 RCA 修機制後續跑。",
    "殘餘帳": "殘餘帳（全域殘餘帳 V3-04）：單一、受保護、會重開的 append-only 帳；以固定 schema 記錄殘餘項目與到期／重開狀態（PROPOSED→ACCEPTED_UNTIL→REOPENED→CLOSED/REJECTED）。",
    "禁入殘餘": "禁入殘餘：任何 critical/P0/blocking、假完成、fail-open、身分代簽、帳本改寫、信任根、未驗回滾 S、必要功能未完成、未授權外送、憑證／私隱風險、無期限未知；只能是 open blocker 並自動修復或合法停。",
    "自舉階梯": "自舉階梯：第 0 代 AES P0 結案＋提取分母凍結→第 1 代 AES 生 GENIE MAKER＋首版四件薄核→第 2 代 MAKER 長成 SWNF GENIE＋升級版四件→第 3 代起完整自舉。",
    "語意愛飛輪": "語意愛飛輪：語言、記憶、人格、群體、世界之間的共進化語義治理核，作為跨層語意協同演化的核心機制。",
    "記憶引擎": "記憶引擎：負責記憶能力（Canonical Admission、Revocation、Grounding、Context Hydration）的引擎；SWOF 傾向直接採用成熟 Memory 功能，而非重新發明記憶引擎。",
    "Cross-DOC Handoff": "Cross-DOC Handoff：界定 DOC-00/02/08/10/12 的 interface，並以 CH-08 interface matrix 作為跨文件交接契約。",
    "Handoff Target": "Handoff Target：明確指定下一個消費者（explicit next consumer），且不隱含任何額外權限（no implicit permission）。",
    "源礦唯讀 ACL 強制": "源礦除本次 ACL 設定外唯讀；唯讀須以作業系統 ACL 落地並附封印證據；是否異碟第二份明示取捨（不做則殘餘續列四欄位，不宣稱封存完備）。",
    "無 elapsed 停工上限（成本只記錄）": "無 elapsed 停工上限（成本只記錄）：不設 token／時間／工作單位額度與百分比分配；成本只記錄回報，不因成本縮小範圍、切片或停工；品質門與硬安全門仍保留。",
    "討論稿無施工引用資格": "討論稿無施工引用資格：討論稿只提取定案句與被推翻句作語意溯源，不得直引作規格或施工位。",
}

# R6-12 second pass: keep every material clause of each definition grounded
# in its cited line/range; remove unsupported extrapolative clauses.
ANCHOR_OVERRIDES.update({
    "Read-Only Projection": ("L0-000355", 7282, 7294),
    "無 elapsed 停工上限（成本只記錄）": ("OWNER-INSTRUCTION-2026-12-28", 7, 8),
    "無配額分配（成本只記錄）": ("OWNER-INSTRUCTION-2026-12-28", 7, 8),
})
DEF_OVERRIDES.update({
    "Publisher/Release Authority": "Publisher/Release Authority 是 F16-01 Release／Readback 的發布權責角色；May publish only after applicable gates and tokens（僅在適用的 gates 與 tokens 均滿足後方得發布）。",
    "Release Requested(release.requested)": "Release Requested（release.requested）：BP-07／caller 向 RELEASE_DECISION 提出的 input；所有 gates 必須對應 exact SHA，否則 block。",
    "Require Scoped Release Token": "Require Scoped Release Token：Release／delivery 的外部副作用必須持有 scoped H3／release token 與 exact target。",
    "Runtime Overclaim": "Runtime Overclaim 是文檔 pass 被誤當成進化圈 pass 的過度宣稱。",
    "Attempt": "Attempt 是單調遞增的本機嘗試編號（monotonic local attempt number）。",
    "Owner Handoff": "Owner Handoff 把非 owner 範圍交給對應 DOC，同時保留 locator 和原因，不是刪除。",
    "Producer/Consumer Initial State": "Producer/Consumer Initial State：payload 已通過 schema/authority precondition，並帶 correlation_id／operation_id／schema_version。",
    "Retry Boundary": "Retry Boundary：retry parse once；rights／security gaps require human review。",
    "Retry Rule": "Retry Rule：retry only after missing／ambiguous fields are supplied or canonical context changes。",
    "Retry 可能重複副作用": "Retry 可能重複副作用：對 unknown non-idempotent 重試可能造成重複副作用；no retry，rollback／human。",
    "UNKNOWN_EFFECT": "UNKNOWN_EFFECT：工具作用結果未知的狀態；採 Full 模式執行 HOLD→observe→reconcile；no blind retry（禁止盲目重試）。",
    "ArtifactManifest": "ArtifactManifest 是可版本化產品的產物清單。",
    "Memory Provider": "Memory Provider 是 SWNDF 的記憶介面。",
    "Rights / Provenance": "Rights/Provenance 以 D07 為權威來源，D08 只消費 IF-006，不能自我核准。",
    "人格投影": "人格投影（persona projection）：以 memory capsule 承載自我狀態、belief／persona continuity，配合 writeback policy。",
    "Projection Stale(投影陳舊)": "Projection Stale（投影陳舊）：投影 stale 時須 invalidate／refresh；不得把 stale rights 當作 authorization；並 rebuild projection。",
    "Read-Only Projection": "Read-Only Projection：SBB local lookup 是 read-only projection；SBB owns NO registry writer（不能成為寫入權威）。",
    "ResearchCard": "ResearchCard 是 Portfolio presentation projection；採 anti-hype Top-N candidate surface 面向 professional user；不得以 internal debate or unverified「revolutionary」label 作為內容。",
    "投影包 Manifest 規則": "投影包 Manifest 規則：每個投影包必須帶 manifest。",
    "投影物件 Schema 化": "投影物件 Schema 化：所有投影物件必須 schema 化。",
    "Agent Card Injection": "Agent Card injection：將 Agent Card 視為 descriptor DATA 並套用 allowlist；discard instructions（丟棄其中指令）。",
    "Independent Checker": "Independent Checker：isolated from Maker PASS 的獨立檢查者。",
    "Developer Test ≠ TQAEP": "Developer Test ≠ TQAEP。",
    "不建立第二 TQAEP": "不建立第二 TQAEP：避免過度工程化的 Hard Limits 之一，不得建立第二個 TQAEP。",
    "Automatic Self-promotion": "Automatic Self-promotion 必須被拒絕（REJECT）。",
    "Break-glass 無 TTL/audit": "Break-glass 無 TTL/audit：contract incomplete，override 不存在。",
    "Global Evolution FSM 僅為投影": "Global Evolution FSM 僅為投影：應正式 materialize，但只能是 projection。",
    "Owner 接受": "Owner 接受：Owner 對交付作出 ACCEPT／REJECT 的明確決定；gate 只產生 technical_pass 與 ready_for_owner_acceptance；Owner ACCEPT 後才可設 private_deliverable_accepted=true；缺 Owner 決定停 AWAITING_OWNER_ACCEPTANCE。",
    "TQAEP Campaign A Coverage": "TQAEP Campaign A Coverage：all required A edges fresh／raw-backed。",
    "TQAEP Campaign A Exit": "TQAEP Campaign A Exit 僅賦予 eligibility。",
    "TQAEP Campaign B Coverage": "TQAEP Campaign B Coverage：all required B edges fresh／raw-backed。",
    "TQAEP Freeze Tuple": "TQAEP Freeze Tuple：scored run bound to tuple digest（將已評分執行結果綁定 tuple digest）。",
    "TQAEP Router EDGE(模糊適用性)": "TQAEP Router EDGE（模糊適用性）：ambiguous applicability resolves explicitly。",
    "TQAEP Router NEG(禁止/非觸發)": "TQAEP Router NEG（禁止／非觸發）：forbidden／nontrigger routes away。",
    "TQAEP Router NONTRIGGER(無關任務)": "TQAEP Router NONTRIGGER（無關任務）：unrelated task does not trigger。",
    "TQAEP 應於 DEV/OPS 實際執行前完成並凍結": "TQAEP 應於 DEV/OPS 實際執行前完成並凍結（TQAEP 应在 DEV/OPS 实际执行以前完成并冻结）。",
    "TQAEP-A/B": "TQAEP-A/B：DEV／OPS 彼此獨立的 qualification 路徑。",
    "基線整包不可變（Additive）": "基線整包不可變（Additive）：整包不可變，變更須依版本治理分級。",
    "強制自我 RCA": "強制自我 RCA：每 5 輪未結案強制自我 RCA 修機制後續跑。",
    "源礦封存": "源礦封存：源礦提取完封存唯讀，只作來源查證。",
    "無 elapsed 停工上限（成本只記錄）": "無 elapsed 停工上限（成本只記錄）：不設 token／時間／工作單位額度與百分比分配；成本只記錄回報，不因成本縮小範圍、切片或停工；品質門與硬安全門仍保留。",
    "無配額分配（成本只記錄）": "無配額分配（成本只記錄）：不設 token／時間／工作單位額度與百分比分配；成本只記錄回報，不因成本縮小範圍、切片或停工；誤處置 >5% 整批退回是品質判準，不是配額。",
    "討論稿無施工引用資格": "討論稿無施工引用資格：討論稿只提取定案句與被推翻句作語意溯源。",
    "單一收據帳": "單一收據帳：帳本物理宿主歸 AES，採單一收據帳、append-only、digest，禁止第二權威根。",
    "語意愛飛輪": "語意愛飛輪：語言、記憶、人格、群體、世界之間的共進化語義治理核。",
})

# R6-12 follow-up: definitions whose remaining clause carried paraphrase not
# present in the cited source (or English-table terms that needed to be kept).
DEF_OVERRIDES.update({
    "CEL": "CEL：與表格規則共同構成 PAVE 唯一執法面（表格＋CEL）的政策表達式能力。",
    "Cell Class": "Cell Class：以 RTO design target、RPO design target、Reserve-restore design 與 Failure disposition 定義的單元可靠性等級。",
    "Human/Release Gate Last": "Human/Release Gate Last：no local author-side document may self-mint production acceptance（人類／發布閘門必須位於最後）。",
    "Release Provenance Absent": "Release Provenance Absent：release provenance absent 時狀態為 NOT_RELEASED、不得把 local artifact 當作 release。",
    "Release FAIL_CLOSED": "Release FAIL_CLOSED：independent DOC-44/TQAEP not run 時 release FAIL_CLOSED 並以 independent subject-bound verdict 把關。",
    "Release Reducer": "Release Reducer 是 Fabric deterministic service，不應由任何 Agent Team 擁有。",
    "Self-accept/self-release": "Self-accept/Self-release：FORBIDDEN 行為、FORBIDDEN to impersonate Human，應予 DENY。",
    "CROSS_SESSION_HANDOFF/2": "CROSS_SESSION_HANDOFF/2：BP-03／BP-06 的跨工作階段交接契約以 os://command 執行並採 ACTIVE_WITH_OWNER_REMAP 狀態。",
    "Retry Budget": "Retry Budget：object、YES（必填）、由 DOC-04 compiler 產生並由 executor 使用，以 Bounded count/backoff 約束重試。",
    "UNKNOWN_EFFECT": "UNKNOWN_EFFECT：UNKNOWN_EFFECT possible；採 Full 模式執行 HOLD→observe→reconcile；no blind retry。",
    "Provenance Laundering(來源洗白)": "Provenance Laundering（來源洗白）：provenance laundering 為 High 風險；attestation verification ≠ acceptance。",
    "記憶共享": "記憶共享：不共享 raw memory，只共享 Memory Capsule／Pitfall Capsule。",
    "Decision-Support Projections": "Decision-Support Projections：decision-support projections；任何 hard veto（rights／security／qualification／effect ceiling）由原 owner 執行。",
    "Required Product Projections": "Required Product Projections：Program baseline／FULL_SYSTEM_DEVELOPMENT_PROFILE／source+owner projections。",
    "單人格總管": "單人格總管：單人格總管＋SPFR 名牌；CAME 記憶包＋manifest；殼輪替冷啟，連續性由系統負責。",
    "產品只投影": "產品只投影：產品只投影 shared infrastructure。",
    "Agent Card": "Agent Card 是 untrusted remote descriptor；可轉為 Passport candidate；依 JCS/JWS if present、issuer／endpoint／local qualification 查驗。",
    "Checker": "Checker：唯讀受測 snapshot、受信 test/oracle、讀回證據；不修改受測 subject 或凍結 oracle；不接受 model 自評代替獨立測試。",
    "Independent Checker Absent": "Independent Checker Absent：independent checker absent 時，僅能維持 candidate-only，不得進入 qualify／release。",
    "BindingState": "BindingState：UNBOUND → BINDABLE → BOUND → DEGRADED → MIGRATING → UNBOUND／RETIRED；BINDABLE 必須同時看到 current identity、conformance、qualification、current capability generation 與外部 permission refs。",
    "ECP/TQAEP": "ECP/TQAEP：保留唯一的正式施工與資格體系。",
    "H6 — TQAEP": "H6 — TQAEP：Independent acceptance 機制；涵蓋 normal／negative／adversarial／replay；evaluator 不發 release。",
    "Host Binding Unreadable": "Host Binding Unreadable：於 session bootstrap 標記為 BLOCKED_EXTERNAL；不成立 persistent-bound claim。",
    "QualificationState": "QualificationState：technical/eval status 狀態機；狀態集為 RESEARCH／CANDIDATE／QUALIFIED／REJECTED／QUARANTINED。",
    "Binding Status": "Binding status：綁定治理狀態集包含 FIRST_CLASS_RECOMMENDED_DESIGN_ITEM、QUALIFICATION_NOT_RUN、RUNTIME_NOT_ACTIVE 與 BINDING_BLOCKED_UNTIL_QUALIFIED。",
    "Does Not Self-Grant(不得自我授予)": "Does Not Self-Grant（不得自我授予）：does not self-grant this state；becomes eligible only after a fresh independent substantive audit verifies all post-repair gates。",
    "Qualification Inputs Only(僅作資格輸入)": "Qualification Inputs Only：Specific product versions are qualification inputs only；candidate 與 donor 均不授予 FABRIC authority。",
    "Qualification Ref": "Qualification Ref：qualification_ref 為 Ref、必填 Y、指向 DOC04，且 Must match subject version。",
    "Qualification Status": "Qualification Status：SOURCE_NATIVE 資格狀態；取值 ACTIVE／PILOT／DEGRADED／QUARANTINED／DISABLED。",
    "拓撲決策表": "拓撲決策表：編制三層中的拓撲層，每任務編譯最小拓撲（預設單席＋原生 subagents）。",
    "無 LOOP 上限": "無 LOOP 上限：每 5 輪未結案強制自我 RCA 修機制後續跑。",
    "路由外移": "路由外移：將非 DOC-06 owner scope 的內容移交給其他 DOC，不是刪除。",
    "Append-only Ledger": "Append-only Ledger：Ledger append-only；RunStateProjection 由 ledger 與 owner states 推導，不能變成另一個 acceptance/release truth。",
    "USER_REAPPROVAL_REQUIRED": "USER_REAPPROVAL_REQUIRED（when any is true）：新增 Screen Recording／accessibility capture scope、Mail Send／external write／payment／account mutation、新供應商 credential／secret、executable plugin／native extension／new binary download、privilege／elevation 或 protected path expansion、或資料 sensitivity／export scope 擴大。",
    "Cleanup / Recovery": "Cleanup / Recovery：invalidate experiment、preserve raw evidence。",
})
DEF_OVERRIDES.update({
    "Edge / Embodied Cell": "Edge / Embodied Cell：用於 robot、mobile 與 factory 的邊緣／具身 Cell 類型。",
    "CPU / Analytical Cell": "CPU / Analytical Cell：承載 tabular、statistical 與 light ML 工作負載的能力單元類型。",
    "External Provider Cell": "External Provider Cell：使用 SaaS／cloud API 的外部供應者 Cell 類型。",
    "FX / Simulation Cell": "FX / Simulation Cell：承載 fire、smoke、destruction 與 cloth 模擬的 FX／模擬 Cell 類型。",
    "General GPU Cell": "General GPU Cell：用於 LLM、embeddings 與 rerank 的通用 GPU Cell 類型。",
    "HPC / Scientific Cell": "HPC / Scientific Cell：用於 PDE、simulation 與 materials 的 HPC／科學 Cell 類型。",
    "GENIE Cell": "GENIE Cell：承載任務的 Cell 單元。",
    "施工控制投影": "施工控制投影：Predev 是施工前工程真值／施工輸入；ECP 是施工控制投影；二者不能合併。",
    "私有記憶": "私有記憶：私有記憶不應預設共享。",
    "Verify Grant Scope/Expiry": "Verify Grant Scope/Expiry：grant 用於 bounded projection 前必須驗證其 scope 與 expiry；epoch／revocation 變更使依賴快取與收據失效。",
    "禁止 blind retry": "禁止 blind retry：遇到 UNKNOWN_EFFECT 禁止 blind retry；必須先 HOLD→re-observe→reconcile，之後才決定 repair、rollback 或繼續。",
    "GENIE 不自行 custody/settle 用戶交易本金": "GENIE 不自行 custody/settle 用戶交易本金：商業模式必須堅守的三個原則之一。",
    "一常駐+按需 checker": "一常駐＋按需 checker：一常駐＋按需 checker＋紙面備援＋DSH 槽；任務時編譯最小拓撲。",
    "無配額分配（成本只記錄）": "無配額分配（成本只記錄）：不設 token／時間／工作單位額度與百分比分配；成本只記錄回報，不因成本縮小範圍、切片或停工；誤處置 >5% 整批退回屬品質判準保留，與分配額度不同。",
    "Read-Only Anti-Downgrade Binding": "Read-Only Anti-Downgrade Binding：read-only anti-downgrade binding；不是新 tool registry；identity／disposition／current truth 仍由 GRP-05 canonical writer 掌握。",
    "德勢場（勢場梯度／吸引子語義）": "德勢場：德是勢場非閘門，價值只選路不判定。",
    "Memory/RAG 污染": "Memory/RAG 污染：external text 被當 instruction／truth；以 taint＋direct source fallback 控制。",
    "唯讀投影": "唯讀投影：唯讀投影可與無關的 Source 修補並行；但尚未完成必要 Source Binding 前，不能取得正式施工資格。",
    # R7-02 re-audit: the four remaining normalization-level KEEP->MERGE
    # overrides are true case/spacing/underscore/plural variants.  Keep every
    # material source clause from both merged source concepts in the canonical
    # definition; their source lines are recorded in supporting_locators and
    # independently validated by 08_name_dynamics.py.
    "Audit Sidecars": "Audit Sidecars 是承載 audit-content 與 CSV rows（CSV row chunk）的審計旁車資料，以 source_id、item_id、target_anchor、decision 支援證據追蹤與 coverage。",
    "Owner/Checker": "Owner/Checker 包含 local Mission/domain owner 與 independent checker 兩類角色；Owner / checker 角色映射為 ROLE-KNOW-001 maker projection、ROLE-SEC-001 final security decision、checker ROLE-QA-002。",
    "Idempotency Key": "Idempotency Key 是本地用來 correlation 的鍵；只有當 provider profile 已證明 key 的 scope、retention 與 duplicate semantics 時，才能把它當作 true-retry 條件；其推導至少綁定 logical_effect_id + commit_generation + provider_account + operation；作為 schema 欄位時型別為 string 且必填（YES）。",
    "Retry Policy": "Retry Policy 規定 parse/transport transient 錯誤可作 bounded retry；CAS conflict 須 re-read head 再重算；grounding/conflict 須取得新 observation 而不可盲重試；retry_policy 為 CONDITIONAL，只有 idempotent 或可 rollback 時允許；enum 值為 FORBIDDEN_UNTIL_RECONCILED、SAFE_IDEMPOTENT、NEW_REQUEST_REQUIRED。",
})
ANCHOR_OVERRIDES.update({
    "施工控制投影": ("L0-000354", 21492, 21494),
})
SUPPORTING_LOCATORS = {
    "Audit Sidecars": [("L0-004986", 1567)],
    "Owner/Checker": [("L0-003069", 9717)],
    "Idempotency Key": [("L0-000384", 9034)],
    "Retry Policy": [("L0-006786", 1320), ("L0-007100", 2947)],
}
def support_locator(item_id, line_no):
    a = anchor_any(item_id, line_no)
    return {
        "item_id": a["primary_item_id"],
        "path": a["primary_path"],
        "line": a["primary_line"],
        "sha256": a["primary_sha256"],
        "snippet": a["primary_snippet"],
        "snippet_sha256": a["primary_snippet_sha256"],
    }

# R6-09: independent semantic review found several inherited v1 consumer
# assignments that contradict the curated definition.  Re-home those concepts
# to the role that actually consumes them; keep global-governance concepts
# explicitly cross-cutting (all five) so they are not misread as one-face-only.
CATEGORY_OVERRIDES = {
    "驗收條件與派工契約": "PAVE",
    "Cell Class": "IOEL",
    "Unknown Effect Fixture": "IOEL",
    "多投影狀態收斂": "IOEL",
    "修補投影": "CROSS_CUTTING",
    "Audit Sidecars": "CROSS_CUTTING",
    "Semantic World Sidecar": "CAME",
    "Edge / Embodied Cell": "IOEL",
    "CPU / Analytical Cell": "IOEL",
    "來源語義投影": "CROSS_CUTTING",
    "上位投影(Upper Projection)": "CROSS_CUTTING",
    "Evidence Manifest Generator": "PAVE",
    "共享降權能力投影": "CAME",
    "Adapter Projection(適配器投影)": "IOEL",
    "ArtifactManifest": "CROSS_CUTTING",
    "SBOM / Provenance": "PAVE",
    "Proposal/Projection Only(僅提案/投影)": "PAVE",
    "MethodProviderCandidate": "LAFE",
    "Cancel Task": "IOEL",
    "External Provider Cell": "IOEL",
    "FX / Simulation Cell": "IOEL",
    "General GPU Cell": "IOEL",
    "GENIE Cell": "IOEL",
    "HPC / Scientific Cell": "IOEL",
    "人格核引擎": "CROSS_CUTTING",
    "T2 Projection": "CAME",
    "Semantic Cartographer": "CAME",
    "公共投影帳冊池": "CAME",
    "ComputationalCapabilityManifest": "PAVE",
    "Case Card": "CAME",
    "Cardinality": "CROSS_CUTTING",
    "Sidecars Exist(側車完整性)": "CROSS_CUTTING",
    "冷啟動投影帳冊": "CAME",
    "Engineering Projection(工程投影)": "PAVE",
    "單人格總管": "IOEL",
    "PatternClusterCandidate": "CAME",
}
CONSUMER_REF_OVERRIDES = {
    "驗收條件與派工契約": "PAVE",
    "Cell Class": "IOEL",
    "Unknown Effect Fixture": "IOEL;K-EFFECT-RECONCILIATION",
    "多投影狀態收斂": "IOEL;SPFR",
    "修補投影": "PAVE;LAFE;SPFR",
    "Audit Sidecars": "PAVE;LAFE",
    "Semantic World Sidecar": "CAME",
    "Edge / Embodied Cell": "IOEL",
    "CPU / Analytical Cell": "IOEL",
    "來源語義投影": "PAVE;IOEL;SPFR",
    "上位投影(Upper Projection)": "PAVE;IOEL;SPFR",
    "Evidence Manifest Generator": "PAVE",
    "共享降權能力投影": "CAME",
    "Adapter Projection(適配器投影)": "IOEL",
    "ArtifactManifest": "PAVE;IOEL",
    "SBOM / Provenance": "PAVE",
    "Proposal/Projection Only(僅提案/投影)": "PAVE",
    "MethodProviderCandidate": "LAFE",
    "人格核引擎": "PAVE;SPFR",
    "人格投影": "CAME",
    "Idempotency / Replay": "IOEL;K-EFFECT-RECONCILIATION",
    "Release Readiness": "PAVE",
    "Memory Poisoning": "CAME",
    "Read-Only Anti-Downgrade Binding": "SPFR",
    "Schema 版本相容性治理": "PAVE;IOEL;CAME;SPFR;LAFE",
    "討論稿無施工引用資格": "PAVE;IOEL;CAME;SPFR;LAFE",
    "源礦唯讀 ACL 強制": "PAVE;IOEL;CAME;SPFR;LAFE",
    "單一最終 Owner 接受": "PAVE;IOEL;CAME;SPFR;LAFE",
    "Binding": "IOEL",
    "Provider Binding": "IOEL",
    "Runtime Binding": "IOEL",
    "SkillBindingValidator": "LAFE",
    "Developer Test ≠ TQAEP": "PAVE",
    "不建立第二 TQAEP": "PAVE",
    "SPEC Binding": "PAVE",
    "工具契約(Tool Contract)": "PAVE;IOEL",
    "進場閘門(Entry gate)": "PAVE",
    "TQAEP Router EDGE(模糊適用性)": "PAVE",
    "TQAEP Router NEG(禁止/非觸發)": "PAVE",
    "TQAEP Router NONTRIGGER(無關任務)": "PAVE",
    "TQAEP Router OVERLAP(重疊)": "PAVE",
    "TQAEP Router POS(明確觸發)": "PAVE",
    "TQAEP Campaign A Coverage": "PAVE",
    "TQAEP Campaign A Exit": "PAVE",
    "TQAEP Campaign B Coverage": "PAVE",
    "TQAEP Campaign Schema": "PAVE",
    "TQAEP Delivery Bundle": "PAVE",
    "TQAEP Freeze Tuple": "PAVE",
    "TQAEP 應於 DEV/OPS 實際執行前完成並凍結": "PAVE",
    "TQAEP-A/B": "PAVE",
    "Cancel Task": "IOEL",
    "External Provider Cell": "IOEL",
    "FX / Simulation Cell": "IOEL",
    "General GPU Cell": "IOEL",
    "GENIE Cell": "IOEL",
    "HPC / Scientific Cell": "IOEL",
    "T2 Projection": "CAME;SPFR",
    "Semantic Cartographer": "CAME",
    "公共投影帳冊池": "CAME;SPFR",
    "ComputationalCapabilityManifest": "PAVE",
    "Case Card": "CAME",
    "Cardinality": "PAVE;CAME",
    "Sidecars Exist(側車完整性)": "PAVE;LAFE",
    "冷啟動投影帳冊": "CAME;IOEL",
    "Engineering Projection(工程投影)": "PAVE",
    "單人格總管": "IOEL;SPFR",
    "PatternClusterCandidate": "CAME",
}
KERNEL_REF_APPROVED = {
    "Automatic Self-promotion": ["K-EVOLUTION-ELIGIBILITY"],
    "Binding Status": ["K-EVOLUTION-ELIGIBILITY","K-DELEGATION-DECAY"],
    "Binding": ["K-DELEGATION-DECAY"],
    "BindingState": ["K-DELEGATION-DECAY"],
    "Bindings": ["K-DELEGATION-DECAY"],
    "Blind Retry": ["K-EFFECT-RECONCILIATION"],
    "Core A/B Qualification": ["K-EVOLUTION-ELIGIBILITY"],
    "ECP/TQAEP": ["K-EVOLUTION-ELIGIBILITY"],
    "EXECUTION_BINDING/1": ["K-DELEGATION-DECAY"],
    "Effect Reconciliation(作用結果對帳)": ["K-EFFECT-RECONCILIATION"],
    "Efficiency Qualification": ["K-EVOLUTION-ELIGIBILITY"],
    "Evidence / Qualification": ["K-EVOLUTION-ELIGIBILITY"],
    "Evidence / TQAEP Fabric": ["K-EVOLUTION-ELIGIBILITY"],
    "ExternalActionAttempted": ["K-EFFECT-RECONCILIATION"],
    "Gate 後投影": ["K-EVOLUTION-ELIGIBILITY"],
    "Host Binding Unreadable": ["K-DELEGATION-DECAY"],
    "Idempotency / Replay": ["K-EFFECT-RECONCILIATION"],
    "Idempotency Key": ["K-EFFECT-RECONCILIATION"],
    "Local Requalification": ["K-EVOLUTION-ELIGIBILITY"],
    "No Auto-Promotion": ["K-EVOLUTION-ELIGIBILITY"],
    "Old Host Binding": ["K-DELEGATION-DECAY"],
    "Promotion Authority": ["K-EVOLUTION-ELIGIBILITY"],
    "PromotionDecision": ["K-EVOLUTION-ELIGIBILITY"],
    "PromotionReducer": ["K-EVOLUTION-ELIGIBILITY"],
    "Protocol 介面契約": ["K-EFFECT-RECONCILIATION"],
    "Provider Currentness Rule": ["K-EVOLUTION-ELIGIBILITY"],
    "ProviderBindingRef": ["K-DELEGATION-DECAY"],
    "ProviderBindingState": ["K-DELEGATION-DECAY"],
    "Qualification Fixture": ["K-EVOLUTION-ELIGIBILITY","K-PERMIT-INTERCEPTION"],
    "Qualification Inputs Only(僅作資格輸入)": ["K-EVOLUTION-ELIGIBILITY"],
    "Qualification Planner": ["K-EVOLUTION-ELIGIBILITY"],
    "Qualification Ref": ["K-EVOLUTION-ELIGIBILITY"],
    "Qualification Requirements": ["K-EVOLUTION-ELIGIBILITY"],
    "Qualification Status": ["K-EVOLUTION-ELIGIBILITY"],
    "Qualification Workload": ["K-EVOLUTION-ELIGIBILITY"],
    "QualificationState": ["K-EVOLUTION-ELIGIBILITY"],
    "Recovery / Cleanup": ["K-DELEGATION-DECAY"],
    "Release FAIL_CLOSED": ["K-PERMIT-INTERCEPTION"],
    "Replay / Idempotency": ["K-EFFECT-RECONCILIATION"],
    "Retry / Idempotency": ["K-EFFECT-RECONCILIATION"],
    "Retry / Recovery": ["K-EFFECT-RECONCILIATION"],
    "Retry / Timeout": ["K-EFFECT-RECONCILIATION"],
    "Retry 可能重複副作用": ["K-EFFECT-RECONCILIATION"],
    "ScopeBinding": ["K-DELEGATION-DECAY"],
    "TQAEP Kernel/path(資格核心路徑)": ["K-EVOLUTION-ELIGIBILITY"],
    "TQAEP Repair/Requalification": ["K-EVOLUTION-ELIGIBILITY"],
    "TQAEP Router NEG(禁止/非觸發)": ["K-PERMIT-INTERCEPTION"],
    "TQAEP Router SEC(權限升級拒絕)": ["K-PERMIT-INTERCEPTION"],
    "TQAEP 應於 DEV/OPS 實際執行前完成並凍結": ["K-PERMIT-INTERCEPTION"],
    "TQAEP-A/B": ["K-EVOLUTION-ELIGIBILITY"],
    "UNKNOWN_EFFECT": ["K-EFFECT-RECONCILIATION"],
    "Unknown Effect Fixture": ["K-EFFECT-RECONCILIATION"],
    "WF-G Drift/Requalification": ["K-EVOLUTION-ELIGIBILITY"],
    "研究授權與晉升授權分離": ["K-EVOLUTION-ELIGIBILITY"],
}
KERNEL_NAMES={"K-DELEGATION-DECAY","K-EFFECT-RECONCILIATION","K-EVOLUTION-ELIGIBILITY","K-PERMIT-INTERCEPTION"}

for r in final_concepts:
    if r["canonical_name"] in CATEGORY_OVERRIDES:
        r["category"] = CATEGORY_OVERRIDES[r["canonical_name"]]
    if r["canonical_name"] in CONSUMER_REF_OVERRIDES:
        r["consumer_refs"] = CONSUMER_REF_OVERRIDES[r["canonical_name"]]
    # Keep only independently reviewed kernel links; contract consumers remain
    # intact (with the explicit overrides above).
    contract_refs=[x.strip() for x in r["consumer_refs"].split(";") if x.strip() and x.strip() not in KERNEL_NAMES]
    kernel_refs=KERNEL_REF_APPROVED.get(r["canonical_name"],[])
    merged=[]
    for x in contract_refs + kernel_refs:
        if x not in merged: merged.append(x)
    r["consumer_refs"]=";".join(merged)
    if r["canonical_name"] in DEF_OVERRIDES:
        r["definition"] = DEF_OVERRIDES[r["canonical_name"]]
    if r["canonical_name"] in ANCHOR_OVERRIDES:
        spec = ANCHOR_OVERRIDES[r["canonical_name"]]
        a = anchor_any(*spec)
        r["primary_item_id"] = a["primary_item_id"]
        r["primary_path"] = a["primary_path"]
        r["primary_line"] = a["primary_line"]
        r["primary_sha256"] = a["primary_sha256"]
        r["primary_snippet"] = a["primary_snippet"]
        r["primary_snippet_sha256"] = a["primary_snippet_sha256"]
    if r["canonical_name"] in SUPPORTING_LOCATORS:
        r["supporting_locators"] = json.dumps(
            [support_locator(*spec) for spec in SUPPORTING_LOCATORS[r["canonical_name"]]],
            ensure_ascii=False,
        )

# dedupe ids and sort by category/name
assert len({r["concept_id"] for r in final_concepts}) == len(final_concepts)
cat_order = {"PAVE":0,"IOEL":1,"CAME":2,"SPFR":3,"LAFE":4,"KERNEL":5,"GOVERNANCE":6,"CROSS_CUTTING":7}
final_concepts.sort(key=lambda r: (cat_order.get(r["category"],9), r["canonical_name"].casefold()))

# Trace chapter numbers must agree with the headings emitted by 11_build_baseline_doc.py.
chap = {"PAVE":"3 PAVE — 制度面","IOEL":"4 IOEL — 身體面","CAME":"5 CAME — 記憶面",
        "SPFR":"6 SPFR — 臉面","LAFE":"7 LAFE — 手面","KERNEL":"8 Kernel 四機制對位",
        "GOVERNANCE":"10 治理、版本、門檻與飛輪","CROSS_CUTTING":"11 帳本與語意"}
for r in final_concepts:
    r["trace_chapter"] = chap[r["category"]]

# Consumer alignment fixes for governance/qualification concepts where the v1 consumer set was incomplete.
pave_align = nset({"Agent Card","PromotionReducer","共同契約","Binding Status","Gate 後投影",
                   "PromotionDecision","Qualification Inputs Only（僅作資格輸入）","Schema 版本相容性治理",
                   "Schema 版本組成","TQAEP Router SEC（權限升級拒絕）","研究授權與晉升授權分離",
                   "Evidence / TQAEP Fabric","Automatic Self-promotion",
                   "Qualification Status","Producer/Consumer Initial State"})
for r in final_concepts:
    nm = norm(r["canonical_name"])
    cs = [x.strip() for x in r["consumer_refs"].split(";") if x.strip()]
    if nm in pave_align and "PAVE" not in cs:
        cs.insert(0, "PAVE")
    if nm == norm("決策閘門（Decision gates）"):
        cs = ["PAVE"]
    if nm == norm("Read-Only Anti-Downgrade Binding") and "SPFR" not in cs:
        cs.append("SPFR")
    # de-dupe preserving order
    seen=set(); out=[]
    for c in cs:
        if c not in seen:
            seen.add(c); out.append(c)
    r["consumer_refs"] = ";".join(out)

# Write registry
for r in final_concepts:
    r["primary_snippet_sha256"]=sha_text(r.get("primary_snippet") or "")
fields = ["concept_id","canonical_name","aliases","category","namespace","consumer_refs","concept_type","status","adopt_basis",
          "definition","legacy_v1_concept_id","primary_item_id","primary_path","primary_line","primary_sha256",
          "primary_snippet_sha256","primary_snippet","supporting_locators","source_date_hint","version_tag","version_digest","trace_chapter",
          "closed_loop_path"]
with open(os.path.join(ROOT,"baseline-v1.1","concept-registry-v1.1.tsv"),"w",encoding="utf-8",newline="") as f:
    w=csv.DictWriter(f,fieldnames=fields,delimiter="\t",extrasaction="ignore")
    w.writeheader(); w.writerows(final_concepts)

# Aliases table (true aliases only; exclude banned loser terms)
banned = {"Cedar","OPA","Hindsight","輪次上限","有界輪次","Hermes 主房","三層架構","雙收據帳","第二權威根",
          "八期串聯","部件全記 LAFE","並發寫死 15–25 全速","同步點發 B v2","B 原地升級","錨點五件凍結",
          "B 凍結座標","MAKER＝薄契約層","AI 提案＝OWNER_EXPLICIT","殘餘帳承接 blocking","技術通過＝Owner 接受",
          "A 骨架＋E12","雙腳手架並行","拓撲編譯","拓撲編譯器"}
alias_rows=[]
canonical_identical_aliases_dropped=[]
ALIAS_BLOCKLIST = {"cell","記憶","memory","protocol","rule","sidecar","sidecars","sidecarrow",
                   "sidecar chunk","sidecar row","sidecar row chunk","sidecar_row",
                   "吸引子","勢場梯度","勢場語意","append-only","安全協議","自動投影",
                   "6. Local Requalification","讀投影"}
for r in final_concepts:
    cn_alias_norm = alias_norm(r["canonical_name"])
    raw_aliases = [a.strip() for a in r["aliases"].split(";") if a.strip()]
    for a in raw_aliases:
        an = alias_norm(a)
        if a in banned:
            continue
        if normkey(a) in {normkey(x) for x in ALIAS_BLOCKLIST}:
            continue
        if not an:
            continue
        if an == cn_alias_norm:
            canonical_identical_aliases_dropped.append({"alias":a,"alias_norm":an,
                                                        "canonical_id":r["concept_id"],
                                                        "canonical_name":r["canonical_name"]})
            continue
        alias_rows.append({
            "alias": a, "alias_norm": an, "canonical_id": r["concept_id"],
            "canonical_name": r["canonical_name"], "source_v1_id": r["legacy_v1_concept_id"],
            "status": "TRUE_ALIAS_SEALED", "reason": "same concept variant merged in v1.1",
        })
alias_targets = collections.defaultdict(set)
for a in alias_rows:
    alias_targets[a["alias_norm"]].add(a["canonical_id"])
ambiguous_aliases = {k for k, v in alias_targets.items() if len(v) > 1}
alias_rows = [a for a in alias_rows if a["alias_norm"] not in ambiguous_aliases]
# R5-08: normalized true aliases must be one row per normalized key, even when
# two spellings point at the same canonical concept.  Prefer a spelling with
# spaces over an underscore/dash variant, then the first deterministic row.
alias_rows.sort(key=lambda a: (0 if " " in a["alias"] else 1, a["alias"].casefold()))
dedup_alias_rows = []
seen_alias_norm = set()
alias_norm_collisions = []
for a in alias_rows:
    if a["alias_norm"] in seen_alias_norm:
        alias_norm_collisions.append({"alias":a["alias"],"alias_norm":a["alias_norm"],
                                      "canonical_id":a["canonical_id"]})
        continue
    seen_alias_norm.add(a["alias_norm"])
    dedup_alias_rows.append(a)
alias_rows = dedup_alias_rows
with open(os.path.join(ROOT,"baseline-v1.1","concept-aliases-v1.1.tsv"),"w",encoding="utf-8",newline="") as f:
    af=["alias","alias_norm","canonical_id","canonical_name","source_v1_id","status","reason"]
    w=csv.DictWriter(f,fieldnames=af,delimiter="\t"); w.writeheader(); w.writerows(alias_rows)

# Synchronize registry aliases column with the filtered true-alias table.
filt_aliases=collections.defaultdict(list)
for a in alias_rows:
    filt_aliases[a["canonical_id"]].append(a["alias"])
for r in final_concepts:
    r["aliases"]=";".join(filt_aliases.get(r["concept_id"],[]))
with open(os.path.join(ROOT,"baseline-v1.1","concept-registry-v1.1.tsv"),"w",encoding="utf-8",newline="") as f:
    w=csv.DictWriter(f,fieldnames=fields,delimiter="\t",extrasaction="ignore")
    w.writeheader(); w.writerows(final_concepts)

# Immutable semantic reference used by the independent checker for mutation discrimination.
semantic_ref={
    "schema":"SWNF-T3-V11-SEMANTIC-REFERENCE/1","claim_ceiling":"TEST_ENV_ONLY",
    "concepts":{}, "name_keys":{},
}
def add_name_key(k, cid):
    if k: semantic_ref["name_keys"].setdefault(k, cid)
for r in final_concepts:
    semantic_ref["concepts"][r["concept_id"]]={
        "canonical_name":r["canonical_name"],
        "consumer_refs":r["consumer_refs"],
        "category":r["category"],
        "definition":r["definition"],
        "legacy_v1_concept_id":r["legacy_v1_concept_id"],
    }
    add_name_key(normkey(r["canonical_name"]), r["concept_id"])
for a in alias_rows:
    add_name_key(a["alias_norm"], a["canonical_id"])
# Add bilingual/parenthetical parts only when they do not collide with any full canonical/alias key.
for r in final_concepts:
    for nm in [r["canonical_name"]]+[a.strip() for a in (r.get("aliases") or "").split(";") if a.strip()]:
        for part in re.split(r"[()（）/／]+", nm):
            p=normkey(part)
            if len(p)>=2 and (re.search(r"[\u4e00-\u9fff]",p) or len(p)>=3) and p not in semantic_ref["name_keys"]:
                semantic_ref["name_keys"][p]=r["concept_id"]
with open(os.path.join(ROOT,"state","semantic-reference.json"),"w",encoding="utf-8") as f:
    json.dump(semantic_ref,f,ensure_ascii=False,indent=2)

# Full v1 -> v1.1 map for all 173,554 concepts
map_path=os.path.join(ROOT,"baseline-v1.1","concept-map-v1-to-v1.1.tsv")
with open(map_path,"w",encoding="utf-8",newline="") as f:
    mf=["v1_concept_id","v1_canonical_name","v1_disposition","v1_adopt_rule","action","v1.1_concept_id",
        "v1.1_canonical_name","reason"]
    w=csv.writer(f,delimiter="\t"); w.writerow(mf)
    for cid in all_ids:
        m=meta[cid]
        if cid in decision:
            d=decision[cid]
            w.writerow([cid,m["canonical_name"],m["disposition"],m["adopt_rule"],d["action"],d["new_id"],
                        d["canonical_name"],"v1.1_curation:"+d["action"]])
        else:
            w.writerow([cid,m["canonical_name"],m["disposition"],m["adopt_rule"],
                        "RETAIN_AS_"+m["disposition"],cid,m["canonical_name"],"unchanged legacy/provenance mapping"])

# Decision audit for all v1 adopted set
with open(os.path.join(ROOT,"state","curation-decisions.tsv"),"w",encoding="utf-8",newline="") as f:
    df=["v1_concept_id","v1_name","v1_disposition","v1_adopt_rule","agent_verdict","agent_category","decision",
        "v1.1_concept_id","v1.1_name","agent_reason"]
    w=csv.DictWriter(f,fieldnames=df,delimiter="\t",extrasaction="ignore")
    w.writeheader()
    for cid in sorted(verdicts):
        m=meta[cid]; v=verdicts[cid]; d=decision.get(cid,{})
        w.writerow({"v1_concept_id":cid,"v1_name":m["canonical_name"],"v1_disposition":m["disposition"],
                    "v1_adopt_rule":m["adopt_rule"],"agent_verdict":v["verdict"],
                    "agent_category":v["category"],"decision":d.get("action",""),
                    "v1.1_concept_id":d.get("new_id",""),"v1.1_name":d.get("canonical_name",""),
                    "agent_reason":v.get("reason","")})

v1_counts=collections.Counter(meta[c]["disposition"] for c in verdicts)
def_by_id={r["concept_id"]:r for r in final_concepts}
keep_to_merge_audit=[]
for cid in sorted(verdicts):
    v=verdicts[cid]; d=decision.get(cid,{})
    if v["verdict"]=="KEEP" and d.get("action")=="MERGE_INTO":
        tr=def_by_id.get(d.get("new_id",""))
        keep_to_merge_audit.append({
            "v1_concept_id":cid,
            "v1_name":meta[cid]["canonical_name"],
            "v1_definition":meta[cid]["definition"],
            "v1.1_concept_id":d.get("new_id",""),
            "v1.1_name":tr["canonical_name"] if tr else "",
            "v1.1_definition":tr["definition"] if tr else "",
            "target_supporting_locators":json.loads(tr["supporting_locators"]) if tr and tr.get("supporting_locators") else [],
            "reaudit_result":"TRUE_ALIAS_MERGED_WITH_ALL_SOURCE_CLAUSES_CARRIED",
        })
summary={
    "schema":"SWNF-T3-V11-CURATION/1","claim_ceiling":"TEST_ENV_ONLY",
    "v1_adopted_census":{"total":len(verdicts),"core_lexicon":sum(1 for c in verdicts if meta[c]["adopt_rule"]=="CORE_LEXICON"),
                         "conflict_winners":sum(1 for c in verdicts if meta[c]["disposition"]=="CONFLICT_RESOLVED")},
    "agent_verdict_counts":dict(collections.Counter(verdicts[c]["verdict"] for c in verdicts)),
    "agent_category_counts":dict(collections.Counter(verdicts[c]["category"] for c in verdicts if verdicts[c]["verdict"]!="DROP")),
    "manual_drop_ids":sorted(DROP_IDS),
    "v11_effective_adopted":len(final_concepts),
    "v11_effective_by_category":dict(collections.Counter(r["category"] for r in final_concepts)),
    "v11_aliases":len(alias_rows),
    "v11_ambiguous_aliases_dropped":len(ambiguous_aliases),
    "v11_alias_norm_collisions_dropped":len(alias_norm_collisions),
    "v11_canonical_identical_aliases_dropped":len(canonical_identical_aliases_dropped),
    "v11_reason_target_consistency_failures":len(reason_target_failures),
    "v11_keep_to_merge_overrides_reaudited":keep_to_merge_audit,
    "v11_map_action_counts":dict(collections.Counter(
        decision[c]["action"] if c in decision else "RETAIN_AS_"+meta[c]["disposition"]
        for c in all_ids)),
    "v11_merged_or_dropped_v1_ids":len([c for c in verdicts if decision.get(c,{}).get("action")!="KEEP_ADOPT"]),
    "deep_extraction_added":[deep_id],
    "provenance_false_negative_promoted": sorted(fn_spec.keys()),
    "owner_policy_concepts_added": [r["canonical_name"] for r in final_concepts if r["adopt_basis"].startswith("OWNER_")],
    "all_v1_ids_mapped":len(all_ids),
}
with open(os.path.join(ROOT,"evidence","curation-summary.json"),"w",encoding="utf-8") as f:
    json.dump(summary,f,ensure_ascii=False,indent=2)
print(json.dumps(summary,ensure_ascii=False,indent=2))
