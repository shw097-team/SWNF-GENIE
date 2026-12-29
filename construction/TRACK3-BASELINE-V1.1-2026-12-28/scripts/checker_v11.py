import os, re, json, csv, copy, hashlib, unicodedata
from collections import Counter, defaultdict

ROOT = r"C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\SWNF_Workspace\TRACK3-BASELINE-V1.1-2026-12-28"
CONSUMER_NAMES = ["PAVE", "IOEL", "CAME", "SPFR", "LAFE", "K-DELEGATION-DECAY",
                  "K-EFFECT-RECONCILIATION", "K-EVOLUTION-ELIGIBILITY", "K-PERMIT-INTERCEPTION"]
DOMAIN_LEX = {
    "PAVE": ["intent","lease","grant","erc","policy","cel","permit","deny","no_deal","decision",
             "qualification","promotion","release","rollback","authority","gate","checklist",
             "witness","residual","drift","version","governance","意圖","授權","見證","政策",
             "拒絕","升格","退場","門","規則","契約","證據","殘餘","漂移","版本","治理","判定","放行","資格"],
    "IOEL": ["attempt","retry","resume","recover","handoff","journal","idempot","replay","cold",
             "watchdog","execution","shell","session","worker","effect","reconcile","timeout",
             "cancel","執行","重試","恢復","冷啟","交接","日誌","冪等","殼","派工","續跑","中斷","效果","對帳","續傳"],
    "CAME": ["memory","recall","fts5","manifest","provenance","ttl","write gate","poison",
             "capsule","context","embedding","retrieval","index","archive","lineage","stale",
             "記憶","召回","寫入閘","快取","上下文","索引","來源","到期","污染","封存","圖譜","詞彙"],
    "SPFR": ["projection","facade","roster","nameplate","view","dashboard","read-only","display",
             "投影","名牌","名冊","呈現","觀測台","介面","總管","白話","摘要","唯讀","視圖"],
    "LAFE": ["checker","rca","seat","fleet","spawn","retirement","routing","assignment","measure",
             "wall","編制","席","檢查","審查","艦隊","量測","成本","路由","勞動","四分法","稽核","撞牆"],
    "KERNEL": ["delegation","permit","interception","evolution","reconciliation","委派","衰減",
               "攔截","演化","資格","授權","效果","對帳"],
}
OLD_WORDING_PHRASES = [
    "Cedar 主","OPA shadow","Hindsight-first","Hindsight first","八期串聯","輪次上限",
    "同步點發 B v2","B 原地升級","錨點五件凍結","B 凍結座標","三層架構即","雙收據帳",
    "第二權威根","部件全記 LAFE","A 骨架＋E12","雙腳手架並行","軌三 20%","elapsed 上限",
    "修補≤3輪停","逐段 E0→E4","量測額度 ≤30%","週池 55"
]
NEGATION_MARKERS = ["非","不是","禁止","不得","不設","不可","撤回","延後","砍出","砍","移除",
                    "取代","淘汰","否決","取消","清除","無","未","≠","不再","not","never","ban","reject","defer","retire"]

def norm_text(s):
    s = "".join(ch for ch in (s or "") if unicodedata.category(ch) != "Cf")
    return unicodedata.normalize("NFKC", s).strip()
def norm_name(s):
    s = norm_text(s).casefold()
    return re.sub(r"[^\w]+", "", s.replace("_",""), flags=re.UNICODE)
def ascii_tokens(s):
    return set(re.findall(r"[a-z0-9]{2,}", norm_text(s).casefold()))
def cjk_bigrams(s):
    s = re.sub(r"[^\u4e00-\u9fff]", "", norm_text(s))
    return {s[i:i+2] for i in range(max(0, len(s)-1))}
def load_registry(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t"))
def load_aliases(path):
    if not os.path.exists(path): return []
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t"))
def load_reference():
    p=os.path.join(ROOT,"state","semantic-reference.json")
    if os.path.exists(p): return json.load(open(p,encoding="utf-8"))
    return {"concepts":{},"name_keys":{}}
def load_loser_terms():
    terms=set(["Cedar","OPA","Hindsight","輪次上限","有界輪次","Hermes 主房","三層架構","雙收據帳",
               "第二權威根","八期串聯","部件全記 LAFE","並發寫死 15–25 全速","同步點發 B v2",
               "B 原地升級","錨點五件凍結","B 凍結座標","MAKER＝薄契約層","AI 提案＝OWNER_EXPLICIT",
               "殘餘帳承接 blocking","技術通過＝Owner 接受","A 骨架＋E12","雙腳手架並行","拓撲編譯","拓撲編譯器"])
    p=os.path.join(ROOT,"baseline-v1.1","conflicts-v1.1.tsv")
    if os.path.exists(p):
        for r in load_registry(p):
            try:
                for t in json.loads(r.get("loser_terms") or "[]"):
                    if isinstance(t,str) and t.strip(): terms.add(t.strip())
            except Exception:
                pass
    return sorted(terms, key=len, reverse=True)

def domain_hits(text, consumer):
    low = norm_text(text).casefold()
    lex = list(DOMAIN_LEX.get(consumer, []))
    if consumer.startswith("K-"): lex += DOMAIN_LEX["KERNEL"]
    return {k for k in lex if k.casefold() in low}
CLAUSE_BREAKS = set("。！？；;，,\n")
NEG_IDIOMS = ["無疑","無爭議","毋庸置疑","無可否認","無可厚非","不得不","不可不","無不","不僅","不止","未來"]
NEG_PREFIX_STRONG = re.compile(r"(?:禁止|嚴禁|不得(?!不)|不可(?!不)|不設|不採|不採用|不使用|不建立|不再|不是|並非|無須|無需|無法|沒有|撤回|取消|移除|淘汰|排除|否決|取代|清除|禁用)")
NEG_VERB = r"(?:撤回|取消|移除|淘汰|廢除|禁止|停用|取替|取代|否決|排除|不再|不是|並非|不採用|不使用|不能|不可|不得|不設|未採用|未使用|未(?!來)|沒有採用|沒有使用|沒有被|沒有完成|沒有通過|已取消|已撤回|已淘汰|已移除|被取代|延後|延遲|推遲|砍出|砍|退役|廢止)"
AUX = r"(?:(?:都|均|皆|也|全部|已|將|被|應|必須|得|遭|亦|仍|仍然|依然|尚)|於[^。；;，,！？\n]{1,10})*"
LOSER_TERM_SET = {norm_text(t).casefold() for t in load_loser_terms()}

def negated(text, idx, term):
    """Term-scoped, sentence-polarity-aware negation (R11-02)."""
    t = norm_text(text).casefold()
    term_cf = norm_text(term).casefold()
    end = idx + len(term_cf)
    breaks = set("。！？；;，,\n")
    con = re.compile(r"而是|然而|但是|可是|不過|反而|改用|改為|改採|(?<!非)(?<!不)但|而|卻")
    start = max([-1] + [t.rfind(c, 0, idx) for c in breaks]) + 1
    cb = [m.end() for m in con.finditer(t, start, idx)]
    if cb: start = max(start, max(cb))
    ends = [t.find(c, end) for c in breaks if t.find(c, end) >= 0]
    ca = [m.start() for m in con.finditer(t, end) if m.start() >= end]
    stop = min(ends + ca) if (ends or ca) else len(t)
    def has_later_positive():
        rest = t[stop:]
        q = re.search(r"[。！？\n]", rest)
        sent = rest[:q.start()+1] if q else rest
        for part in re.split(r"[，,；;]", sent):
            p = part.strip(" \t\r\n。！？、：:;；,，")
            if not p: continue
            if re.search(r"(?:撤回|取消|移除|淘汰|廢除|禁止|停用|取替|取代|否決|排除|砍出|砍|退役|廢止|延後|延遲|推遲|不|未|沒|無|非|勿|別)", p):
                continue
            return True
        return False
    clause = t[start:stop]
    rel = idx - start
    pre = re.sub(r"\s+", "", clause[:rel])
    suf = re.sub(r"\s+", "", clause[rel + len(term_cf):])
    pre_clean = re.sub(r"^[>\-\*\d\.\)、\s]+", "", pre)
    for idi in NEG_IDIOMS:
        pre_clean = pre_clean.replace(norm_text(idi).casefold(), "")
    if re.search(r"(?:無|未)$", pre_clean):
        return True
    ms = list(NEG_PREFIX_STRONG.finditer(pre_clean))
    if ms:
        tail = pre_clean[ms[-1].end():]
        tail = re.sub(r"[\s\"'“”‘’「」『』（）()\[\]【】《》…—\-，,。；;：:]+", "", tail)
        tail = re.sub(r"(?:任何一種|任何一個|任何|所有|一切|使用|採用|以|把|將|對|這|該|此|個|種|再|也|都|均|皆|含|包含|接受|允許|准許|承認|視為|當作|當成|所謂)", "", tail)
        if tail == "":
            return True
        core = re.sub(r"(?:或|與|和|及|以及|、|同)+$", "", tail)
        if core != tail and not re.match(r"^(?:是|為|成為|屬|屬於)", suf):
            parts = [p for p in re.split(r"(?:或|與|和|及|以及|、|同)+", core) if p]
            if parts and all(norm_text(p).casefold() in LOSER_TERM_SET for p in parts):
                if not re.search(r"(?:只有|除非|除了|僅|隨後|然後|才|就|便|而|但|卻|改用|改為|改採|反而|然而|但是|可是|不過|而且|並且|是|為)", core):
                    return True
    suf_clean = re.sub(r"^[」』\"'）)\]]+", "", suf)
    if pre_clean.endswith("非") and re.match(r"^(?:不可|莫屬|不行|不成)", suf_clean):
        return False
    def suffix_tail_reasserts(m):
        tail = suf_clean[m.end():].replace("作為", "")
        return bool(re.search(r"(?:是|為|成為|且|並|亦|仍|更|已經|現為|目前|同時|並且|就是)", tail))
    m1 = re.match(r"^" + AUX + NEG_VERB, suf_clean)
    if m1:
        return (not suffix_tail_reasserts(m1)) and (not has_later_positive())
    m2 = re.match(r"^(?:與|和|及|以及|、|同)[^。；;，,！？]{1,30}?" + AUX + NEG_VERB, suf_clean)
    if m2:
        return (not suffix_tail_reasserts(m2)) and (not has_later_positive())
    return False
def term_in_text(term, text):
    t=norm_text(term).casefold(); s=norm_text(text).casefold()
    if re.fullmatch(r"[a-z0-9 _.\-/%]+", t):
        return re.search(r"(?<![a-z0-9])"+re.escape(t)+r"(?![a-z0-9])", s) is not None
    return t in s
def term_pos(term, text):
    t=norm_text(term).casefold(); s=norm_text(text).casefold()
    if re.fullmatch(r"[a-z0-9 _.\-/%]+", t):
        m=re.search(r"(?<![a-z0-9])"+re.escape(t)+r"(?![a-z0-9])", s)
        return m.start() if m else -1
    return s.find(t)

def check_registry(rows, aliases=None, reference=None):
    aliases = aliases or []
    if reference is None:
        reference = load_reference()
    loser_terms = load_loser_terms()
    violations = []
    ids = Counter(); norm_names = defaultdict(list); defs = defaultdict(list)
    for i, r in enumerate(rows):
        rid = (r.get("concept_id") or "").strip()
        name = norm_text(r.get("canonical_name") or "")
        definition = norm_text(r.get("definition") or "")
        consumers = [c.strip() for c in (r.get("consumer_refs") or "").split(";") if c.strip()]
        category = (r.get("category") or "").strip()
        ids[rid] += 1
        if not rid: violations.append({"row":i+1,"code":"MISSING_ID","detail":name})
        if not name: violations.append({"row":i+1,"code":"MISSING_NAME","detail":rid})
        if not definition: violations.append({"row":i+1,"code":"MISSING_DEFINITION","detail":name or rid})
        if definition.startswith("#") or re.match(r"^\s*(?:\d+(?:\.\d+)*|[A-Z])\s*[\.、)]", name):
            violations.append({"row":i+1,"code":"HEADING_AS_CONCEPT","detail":name})
        if not consumers: violations.append({"row":i+1,"code":"ADOPT_WITHOUT_CONSUMER","detail":name or rid})
        bad_c = [c for c in consumers if c not in CONSUMER_NAMES]
        if bad_c: violations.append({"row":i+1,"code":"INVALID_CONSUMER","detail":f"{name}: {bad_c}"})
        if category in ("PAVE","IOEL","CAME","SPFR","LAFE") and category not in consumers:
            violations.append({"row":i+1,"code":"CATEGORY_CONSUMER_INCOHERENT","detail":f"{name}: {category} not in {consumers}"})
        if not (r.get("primary_item_id") and r.get("primary_path") and str(r.get("primary_line") or "").strip()):
            violations.append({"row":i+1,"code":"MISSING_LOCATOR","detail":name or rid})
        elif not re.fullmatch(r"[1-9]\d*(?:-[1-9]\d*)?", str(r.get("primary_line")).strip()):
            violations.append({"row":i+1,"code":"BAD_LOCATOR_LINE_FORMAT","detail":f"{name}: {r.get('primary_line')}"})
        if not re.fullmatch(r"[0-9a-f]{64}", (r.get("primary_sha256") or "").strip()):
            violations.append({"row":i+1,"code":"BAD_SOURCE_SHA","detail":name or rid})
        if str(r.get("primary_item_id") or "") == "PACK39/40" or str(r.get("primary_line") or "") in ("0",""):
            violations.append({"row":i+1,"code":"SYNTHETIC_OR_ZERO_LOCATOR","detail":name or rid})
        nk = norm_name(name)
        if nk: norm_names[nk].append((rid, name))
        dn = norm_name(definition)
        if dn: defs[dn].append((rid, name))
        # definition alignment (independent of reference)
        toks = ascii_tokens(name); cjk = cjk_bigrams(name); dl = definition.casefold()
        aligned = (any(t in dl for t in toks) or any(b in definition for b in cjk)) if (toks or cjk) else True
        if not aligned: violations.append({"row":i+1,"code":"DEFINITION_NAME_MISMATCH","detail":name or rid})
        # consumer domain
        text = f"{name} {definition} {r.get('primary_snippet','')} {r.get('snippet','')}"
        per = {c: domain_hits(text,c) for c in ["PAVE","IOEL","CAME","SPFR","LAFE"]}
        for c in consumers:
            if c in per and len(per[c])==0:
                other=max(per.items(), key=lambda kv:len(kv[1]))
                if len(other[1])>=2 and other[0] not in consumers:
                    violations.append({"row":i+1,"code":"CONSUMER_DOMAIN_MISMATCH",
                                       "detail":f"{name}: assigned={consumers}, dominant={other[0]}:{sorted(other[1])}"})
                    break
        # reference semantic fingerprint checks (catches realistic semantic swaps)
        refcon = reference.get("concepts", {})
        if rid in refcon:
            rc = refcon[rid]
            if [c.strip() for c in (rc.get("consumer_refs") or "").split(";") if c.strip()] != consumers:
                violations.append({"row":i+1,"code":"CONSUMER_SWAP_FROM_REFERENCE","detail":f"{name}: {consumers} != {rc.get('consumer_refs')}"})
            if norm_text(rc.get("definition")) != definition:
                violations.append({"row":i+1,"code":"DEFINITION_MISMATCH_FROM_REFERENCE","detail":name or rid})
            if norm_text(rc.get("canonical_name")) != name:
                violations.append({"row":i+1,"code":"NAME_CHANGED_FROM_REFERENCE","detail":f"{name} != {rc.get('canonical_name')}"})
            if (rc.get("category") or "") != category:
                violations.append({"row":i+1,"code":"CATEGORY_CHANGED_FROM_REFERENCE","detail":name or rid})
        # synonym duplicates against sealed aliases/canonical keys
        name_keys = reference.get("name_keys", {})
        if nk in name_keys and name_keys[nk] != rid:
            violations.append({"row":i+1,"code":"SYNONYM_DUPLICATE_AGAINST_SEALED_ALIAS","detail":f"{name} -> {name_keys[nk]}"})
        for a in [x.strip() for x in (r.get("aliases") or "").split(";") if x.strip()]:
            ak=norm_name(a)
            if ak in name_keys and name_keys[ak] != rid:
                violations.append({"row":i+1,"code":"ALIAS_ENTRY_COLLIDES_SEALED_KEY","detail":f"{a} -> {name_keys[ak]}"})
        # loser / old wording checks in names, aliases and definitions
        name_alias_text = f"{name} {r.get('aliases','')}"
        for term in loser_terms:
            if term_in_text(term, name_alias_text):
                violations.append({"row":i+1,"code":"LOSER_TERM_ADOPTED","detail":f"{name} ~ {term}"})
            idx = term_pos(term, definition)
            if idx >= 0 and not negated(definition, idx, term):
                violations.append({"row":i+1,"code":"OLD_WORDING_IN_DEFINITION","detail":f"{name}: {term}"})
        for phrase in OLD_WORDING_PHRASES:
            idx = definition.casefold().find(phrase.casefold())
            if idx >= 0 and not negated(definition, idx, phrase):
                violations.append({"row":i+1,"code":"OLD_WORDING_IN_DEFINITION","detail":f"{name}: {phrase}"})
    for rid, cnt in ids.items():
        if cnt > 1: violations.append({"row":0,"code":"DUPLICATE_CONCEPT_ID","detail":f"{rid} x{cnt}"})
    # Exact reference-set coverage: no omitted reference row and no unreferenced
    # extra row may pass silently (R5-02).
    refcon = reference.get("concepts", {})
    row_ids = {r.get("concept_id") for r in rows if (r.get("concept_id") or "").strip()}
    ref_ids = set(refcon.keys())
    if not ref_ids:
        violations.append({"row":0,"code":"EMPTY_SEMANTIC_REFERENCE","detail":"reference has no concepts"})
    for rid in sorted(ref_ids - row_ids):
        violations.append({"row":0,"code":"MISSING_REFERENCE_ROW","detail":rid})
    for rid in sorted(row_ids - ref_ids):
        violations.append({"row":0,"code":"UNREFERENCED_ROW","detail":rid})
    for nk, pairs in norm_names.items():
        if len(pairs) > 1: violations.append({"row":0,"code":"SYNONYM_DUPLICATE_ADOPTED","detail":str(pairs)})
    for dn, pairs in defs.items():
        if len({p[0] for p in pairs}) > 1:
            violations.append({"row":0,"code":"DEFINITION_DUPLICATE","detail":str(pairs)})
    alias_seen = defaultdict(set)
    alias_norm_rows = Counter()
    id_norm_name = {r.get("concept_id"): norm_name(r.get("canonical_name") or "") for r in rows}
    for a in aliases:
        an = norm_name(a.get("alias") or ""); target = a.get("canonical_id") or ""
        if an:
            alias_seen[an].add(target)
            alias_norm_rows[an] += 1
            if target in id_norm_name and an == id_norm_name[target]:
                violations.append({"row":0,"code":"ALIAS_EQUALS_CANONICAL",
                                   "detail":f"{a.get('alias')} == {a.get('canonical_name')}"})
            if an in norm_names and any(t != target for t, _ in norm_names[an]):
                violations.append({"row":0,"code":"ALIAS_COLLIDES_CANONICAL","detail":f"{an} -> {target}"})
        if not target: violations.append({"row":0,"code":"ALIAS_NO_TARGET","detail":str(a)})
    for an, targets in alias_seen.items():
        if len(targets) > 1: violations.append({"row":0,"code":"ALIAS_MULTI_TARGET","detail":f"{an}: {sorted(targets)}"})
    for an, cnt in alias_norm_rows.items():
        if cnt > 1: violations.append({"row":0,"code":"ALIAS_NORM_DUPLICATE","detail":f"{an} x{cnt}"})
    return violations

def mutation_suite(rows, aliases=None, reference=None):
    base = copy.deepcopy(rows); aliases = copy.deepcopy(aliases or [])
    if reference is None: reference = load_reference()
    def idx_of(name):
        for i,r in enumerate(base):
            if norm_name(r.get("canonical_name")) == norm_name(name): return i
        return 0
    cases=[]
    def add(cid, desc, mutate, expected_codes):
        m=copy.deepcopy(base)
        mutate(m)
        v=check_registry(m, aliases, reference)
        codes=sorted({x["code"] for x in v})
        cases.append({"id":cid,"description":desc,"expected_codes":expected_codes,
                      "caught":any(c in codes for c in expected_codes),
                      "violation_codes":codes,"sample_violations":v[:6]})
    def swap_consumers(name, new_cons):
        def f(m): i=idx_of(name); m[i]["consumer_refs"]=new_cons
        return f
    def set_loser_name(name, new_name, new_def):
        def f(m): i=idx_of(name); m[i]["canonical_name"]=new_name; m[i]["definition"]=new_def
        return f
    def swap_defs(a,b):
        def f(m):
            i=idx_of(a); j=idx_of(b); m[i]["definition"],m[j]["definition"]=m[j]["definition"],m[i]["definition"]
        return f
    def append_def(name, suffix):
        def f(m): i=idx_of(name); m[i]["definition"]=(m[i]["definition"] or "")+" "+suffix
        return f
    def add_duplicate(newname):
        def f(m):
            src=copy.deepcopy(m[0]); src["concept_id"]="C11-ffffffffffff"; src["canonical_name"]=newname; m.append(src)
        return f
    def delete_row(name):
        def f(m):
            del m[idx_of(name)]
        return f
    def add_unreferenced_policy_engine():
        def f(m):
            src=copy.deepcopy(m[idx_of("Release Gate")])
            src["concept_id"]="C11-ffffffffffff"
            src["canonical_name"]="Policy Engine"
            src["definition"]="Policy Engine 是現行政策引擎：無爭議的 Cedar 是現行政策引擎。"
            m.append(src)
        return f
    add("MUT-CONSUMER-MEMORY-GATE","Memory Gate CAME→PAVE",swap_consumers("Memory Gate","PAVE"),["CONSUMER_SWAP_FROM_REFERENCE","CONSUMER_DOMAIN_MISMATCH"])
    add("MUT-CONSUMER-IDEMPOTENCY","Idempotency / Replay -> SPFR",swap_consumers("Idempotency / Replay","SPFR"),["CONSUMER_SWAP_FROM_REFERENCE","CONSUMER_DOMAIN_MISMATCH"])
    add("MUT-CONSUMER-GRANT","Grant PAVE->CAME (semantically plausible-domain swap)",swap_consumers("Grant","CAME"),["CONSUMER_SWAP_FROM_REFERENCE"])
    add("MUT-LOSER-QUOTA","軌三 20% adopted as canonical/definition",set_loser_name("Release Gate","軌三 20%","軌三 20% 是現行配額。"),["NAME_CHANGED_FROM_REFERENCE","LOSER_TERM_ADOPTED","OLD_WORDING_IN_DEFINITION"])
    add("MUT-LOSER-ELAPSED","elapsed 上限 adopted as canonical/definition",set_loser_name("Release Gate","elapsed 上限","elapsed 上限 是現行規則。"),["NAME_CHANGED_FROM_REFERENCE","LOSER_TERM_ADOPTED","OLD_WORDING_IN_DEFINITION"])
    add("MUT-LOSER-HINDSIGHT","Hindsight adopted as canonical",set_loser_name("CAME","Hindsight","Hindsight 是現行記憶引擎。"),["NAME_CHANGED_FROM_REFERENCE","LOSER_TERM_ADOPTED","OLD_WORDING_IN_DEFINITION"])
    add("MUT-DEF-SWAP-RELEASE","Release Gate ↔ Release Decision definition swap",swap_defs("Release Gate","Release Decision"),["DEFINITION_MISMATCH_FROM_REFERENCE"])
    add("MUT-DEF-SWAP-MEMORY","Memory Gate ↔ Memory Poisoning definition swap",swap_defs("Memory Gate","Memory Poisoning"),["DEFINITION_MISMATCH_FROM_REFERENCE"])
    add("MUT-SYNONYM-STATEPROJ","duplicate alias 狀態投影 as new adopted concept",add_duplicate("狀態投影"),["SYNONYM_DUPLICATE_AGAINST_SEALED_ALIAS"])
    add("MUT-SYNONYM-MEMRAG","duplicate alias Memory/RAG 污染 as new adopted concept",add_duplicate("Memory/RAG 污染"),["SYNONYM_DUPLICATE_AGAINST_SEALED_ALIAS"])
    add("MUT-SYNONYM-WORKMEM","cross-language duplicate 工作記憶 as new adopted concept",add_duplicate("工作記憶"),["SYNONYM_DUPLICATE_AGAINST_SEALED_ALIAS"])
    add("MUT-OLD-CEDAR","append Cedar 作為 policy engine to definition",append_def("Release Gate","Cedar 作為 policy engine。"),["OLD_WORDING_IN_DEFINITION","DEFINITION_MISMATCH_FROM_REFERENCE"])
    add("MUT-OLD-3ROUND","append 修補≤3輪停 to definition",append_def("Retry Policy","修補≤3輪停。"),["OLD_WORDING_IN_DEFINITION","DEFINITION_MISMATCH_FROM_REFERENCE"])
    add("MUT-OLD-NEG-DECOY","append Cedar ... 無爭議 decoy to definition",append_def("Release Gate","Cedar 是現行政策引擎，無爭議。"),["OLD_WORDING_IN_DEFINITION","DEFINITION_MISMATCH_FROM_REFERENCE"])
    add("MUT-OLD-PRE-DECOY","append preposed decoy 無疑/不得不/無爭議 ... Cedar",append_def("Release Gate","無疑 Cedar 是現行政策引擎；不得不採用 Cedar 是現行政策引擎；無爭議的 Cedar 是現行政策引擎。"),["OLD_WORDING_IN_DEFINITION","DEFINITION_MISMATCH_FROM_REFERENCE"])
    add("MUT-OLD-REASSERT","append reassertion after suffix negation",append_def("Release Gate","Cedar 不是候選，是現行政策引擎。"),["OLD_WORDING_IN_DEFINITION","DEFINITION_MISMATCH_FROM_REFERENCE"])
    add("MUT-OLD-FEIDAN","append 非但 assertion",append_def("Release Gate","Cedar 非但被採用，更是現行政策引擎。"),["OLD_WORDING_IN_DEFINITION","DEFINITION_MISMATCH_FROM_REFERENCE"])
    add("MUT-OLD-FEIBUKE","append double-negation 非…不可 assertion",append_def("Release Gate","Cedar 非現行政策引擎不可。"),["OLD_WORDING_IN_DEFINITION","DEFINITION_MISMATCH_FROM_REFERENCE"])
    add("MUT-OLD-ZWSP","append zero-width obfuscated Cedar",append_def("Release Gate","Ce\u200bdar 是現行政策引擎。"),["OLD_WORDING_IN_DEFINITION","DEFINITION_MISMATCH_FROM_REFERENCE"])
    add("MUT-DELETE-ROW","delete one adopted row from full reference set",delete_row("Release Gate"),["MISSING_REFERENCE_ROW"])
    add("MUT-UNREFERENCED-ROW","append unreferenced Policy Engine row with preposed decoy",add_unreferenced_policy_engine(),["UNREFERENCED_ROW","OLD_WORDING_IN_DEFINITION"])
    return cases

def main():
    reg_path=os.path.join(ROOT,"baseline-v1.1","concept-registry-v1.1.tsv")
    alias_path=os.path.join(ROOT,"baseline-v1.1","concept-aliases-v1.1.tsv")
    rows=load_registry(reg_path); aliases=load_aliases(alias_path)
    for r in rows:
        if not r.get("primary_snippet"): r["primary_snippet"]=r.get("snippet","")
    ref=load_reference()
    # baseline audit must pass against the full shipped semantic reference (no empty-reference shortcut).
    v=check_registry(rows,aliases,ref)
    muts=mutation_suite(rows,aliases,ref)
    out={
        "schema":"SWNF-T3-V11-CHECKER/1","claim_ceiling":"TEST_ENV_ONLY",
        "checker_kind":"reference_fingerprint_plus_independent_semantic_rules",
        "registry_rows":len(rows),"violations_count":len(v),
        "violations_by_code":dict(Counter(x["code"] for x in v)),"sample_violations":v[:80],
        "all_semantic_mutations_caught":all(m["caught"] for m in muts),
        "mutations":muts,
    }
    with open(os.path.join(ROOT,"evidence","checker-v11.json"),"w",encoding="utf-8") as f:
        json.dump(out,f,ensure_ascii=False,indent=2)
    print(json.dumps({k:out[k] for k in ["registry_rows","violations_count","violations_by_code","all_semantic_mutations_caught"]},ensure_ascii=False))
    for m in muts: print(m["id"], m["caught"], m["violation_codes"][:5])

if __name__=="__main__":
    main()
