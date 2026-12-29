import os, csv, json, re, unicodedata, hashlib, time, datetime

ROOT = r"C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\SWNF_Workspace\TRACK3-BASELINE-V1.1-2026-12-28"
V1_SHA = "739405603b835538a87647b9bafab5b027e8522b59e428a4de769189879a12f5"
VERSION = "baseline-v1.1"
ACCEPT_DIGESTS = {"v1:sha256:"+V1_SHA, "sha256:"+V1_SHA}
VALID_LOCATOR = re.compile(r"^(?:L0-\d+:\d+(?:-\d+)?|PACK(?:39|40):\d+(?:-\d+)?|V3-STANDARD:\d+(?:-\d+)?|RESEARCH-01[^|]*|OWNER-INSTRUCTION[^|]*)$")
CIT_RE = re.compile(r"[\[〔]\s*(C11-[0-9a-f]{12})\s*[｜|]\s*([^｜\]|]+?)\s*[｜|]\s*(baseline-v1\.1)\s*[｜|]\s*((?:v1:)?sha256:[0-9a-f]{64})\s*[\]〕]")
C11_ANY = re.compile(r"\bC11-[0-9a-f]{12}\b")
DIRECT_SRC = re.compile(r"(SWNF資料庫|資料庫[/\\]SWNF資料庫|source\s*正本|源礦正本|源礦\s*[/\\])", re.I)
DISC_DRAFT = re.compile(r"(?:SWNF資料庫[/\\].*討論[^｜|\n]*\.md|討論稿\s*作\s*規格)")

BASE_BANNED = [
    "Cedar","OPA","Hindsight","輪次上限","有界輪次","Hermes 主房","三層架構","雙收據帳","第二權威根",
    "八期串聯","部件全記 LAFE","並發寫死 15–25 全速","同步點發 B v2","B 原地升級","錨點五件凍結",
    "B 凍結座標","MAKER＝薄契約層","AI 提案＝OWNER_EXPLICIT","殘餘帳承接 blocking","技術通過＝Owner 接受",
    "A 骨架＋E12","雙腳手架並行","拓撲編譯","拓撲編譯器","Cedar 主","OPA shadow","Hindsight-first",
    "Hindsight first","三層架構即","軌三 20%","elapsed 上限","修補≤3輪停","逐段 E0→E4","量測額度 ≤30%","週池 55"
]
NEG = ["非","不是","禁止","不得","不設","不可","撤回","延後","砍出","砍","移除","取代","淘汰","否決",
       "取消","清除","無","未","≠","不再","not","never","ban","reject","defer","retire"]

def read_tsv(p): return list(csv.DictReader(open(p,encoding="utf-8-sig",newline=""),delimiter="\t"))
def norm(s):
    s="".join(ch for ch in (s or "") if unicodedata.category(ch)!="Cf")
    return unicodedata.normalize("NFKC",s).strip()
def normspace(s): return re.sub(r"\s+","",norm(s)).casefold()

reg=read_tsv(os.path.join(ROOT,"baseline-v1.1","concept-registry-v1.1.tsv"))
aliases=read_tsv(os.path.join(ROOT,"baseline-v1.1","concept-aliases-v1.1.tsv"))
known_ids={r["concept_id"] for r in reg}
known_locs={r["concept_id"]:f"{r['primary_item_id']}:{r['primary_line']}" for r in reg}
known_names={r["concept_id"]:r["canonical_name"] for r in reg}
KNOWN_CF=set()
for c in read_tsv(os.path.join(ROOT,"baseline-v1.1","conflicts-v1.1.tsv")):
    KNOWN_CF.add(c["conflict_id"])
baseline_path=os.path.join(ROOT,"baseline-v1.1","BASELINE-V1.1.md")
KNOWN_CF_ROWS=set()
if os.path.exists(baseline_path):
    for _line in open(baseline_path,encoding="utf-8").read().splitlines():
        if re.match(r"^\|\s*\*\*CF-\d+\*\*\s*\|", _line.strip()):
            KNOWN_CF_ROWS.add(_line.strip())

LOSER_TERMS=set(BASE_BANNED)
for c in read_tsv(os.path.join(ROOT,"baseline-v1.1","conflicts-v1.1.tsv")):
    try:
        for t in json.loads(c.get("loser_terms") or "[]"):
            if isinstance(t,str) and t.strip(): LOSER_TERMS.add(t.strip())
    except Exception: pass
LOSER_TERMS=sorted(LOSER_TERMS,key=len,reverse=True)
def _ascii_pat(t):
    tt=norm(t).casefold()
    if re.fullmatch(r"[a-z0-9 _.\-/%]+",tt):
        return re.compile(r"(?<![a-z0-9])"+re.escape(tt)+r"(?![a-z0-9])", re.I)
    return None
LOSER_ENTRIES=[(t,_ascii_pat(t)) for t in LOSER_TERMS]
LOSER_TERM_SET={norm(t).casefold() for t in LOSER_TERMS}
def _alias_pats(alias):
    a=norm(alias)
    if re.fullmatch(r"[A-Za-z0-9 _.\-/%]+",a):
        return [re.compile(r"(?<![A-Za-z0-9])"+re.escape(a)+r"(?![A-Za-z0-9])",re.I)]
    return [re.compile(re.escape(a))]
ALIAS_ENTRIES=[(a["alias"],a["canonical_name"],_alias_pats(a["alias"])) for a in aliases if len(a["alias"])>=3]

def is_exempt(line):
    # Exact baseline §9 row exemption only.  A hand-crafted or altered CF row
    # is not exempt even if its first cell names a known conflict.
    return line.strip() in KNOWN_CF_ROWS
def is_valid_concept_table_row(line):
    m=re.match(r"^\|\s*\*\*(.+?)\*\*\s*\[(C11-[0-9a-f]{12})\|", line.lstrip())
    if not m: return False
    nm=m.group(1).strip(); cid=m.group(2)
    return cid in known_ids and nm==known_names.get(cid)
def term_in_text(term,text):
    t=norm(term).casefold(); s=text.casefold()
    if not t: return False
    if re.fullmatch(r"[a-z0-9 _.\-/%]+",t):
        return re.search(r"(?<![a-z0-9])"+re.escape(t)+r"(?![a-z0-9])",s) is not None
    return t in s
def term_pos(term,text):
    t=norm(term).casefold(); s=text.casefold()
    if re.fullmatch(r"[a-z0-9 _.\-/%]+",t):
        m=re.search(r"(?<![a-z0-9])"+re.escape(t)+r"(?![a-z0-9])",s); return m.start() if m else -1
    return s.find(t)
def term_pos_entry(term,pat,text):
    if pat is not None:
        m=pat.search(text); return m.start() if m else -1
    return text.casefold().find(norm(term).casefold())
def term_positions_entry(term,pat,text):
    if pat is not None:
        return [m.start() for m in pat.finditer(text)]
    t=norm(term).casefold(); s=text.casefold(); out=[]; pos=0
    if not t: return out
    while True:
        i=s.find(t,pos)
        if i<0: break
        out.append(i); pos=i+max(1,len(t))
    return out
def negated(text,idx,term):
    # Strictly term-scoped and clause-local (R5-03): unrelated negatives,
    # idioms such as 無疑/不得不, and postposed clauses do not exempt a term.
    t=norm(text).casefold(); term_cf=norm(term).casefold(); end=idx+len(term_cf)
    # Keep '、' inside the clause so coordinated negation such as
    # "Cedar、OPA 均不是現行執法面。" can bind to both terms.
    breaks=set("。！？；;，,\n")
    con=re.compile(r"而是|然而|但是|可是|不過|反而|改用|改為|改採|(?<!非)(?<!不)但|而|卻")
    start=max([-1]+[t.rfind(c,0,idx) for c in breaks])+1
    conns_before=[m.end() for m in con.finditer(t,start,idx)]
    if conns_before: start=max(start,max(conns_before))
    ends=[t.find(c,end) for c in breaks if t.find(c,end)>=0]
    conns_after=[m.start() for m in con.finditer(t,end) if m.start()>=end]
    end_candidates=ends+conns_after
    stop=min(end_candidates) if end_candidates else len(t)
    def has_later_positive():
        rest=t[stop:]
        q=re.search(r"[。！？\n]",rest)
        sent=rest[:q.start()+1] if q else rest
        for part in re.split(r"[，,；;]",sent):
            p=part.strip(" \t\r\n。！？、：:;；,，")
            if not p: continue
            if re.search(r"(?:撤回|取消|移除|淘汰|廢除|禁止|停用|取替|取代|否決|排除|砍出|砍|退役|廢止|延後|延遲|推遲|不|未|沒|無|非|勿|別)",p):
                continue
            return True
        return False
    clause=t[start:stop]; rel=idx-start
    pre=re.sub(r"\s+","",clause[:rel]); suf=re.sub(r"\s+","",clause[rel+len(term_cf):])
    pre_clean=re.sub(r"^[>\-\*\d\.\)、\s]+","",pre)
    for idi in ["無疑","無爭議","毋庸置疑","無可否認","無可厚非","不得不","不可不","無不","非但","不僅","不止","未來"]:
        pre_clean=pre_clean.replace(norm(idi).casefold(),"")
    if re.search(r"(?:無|未)$",pre_clean):
        return True
    # R8-01: bind prefix negation to the matched term.  Only whitespace,
    # punctuation and a small set of determiners/light verbs may sit between
    # the negator and the term.  Anything else (e.g. another loser term plus
    # 只有/除非/除了/僅/隨後) breaks the negation scope and the term remains
    # asserted.
    NEG_PREFIX=re.compile(r"(?:禁止|嚴禁|不得(?!不)|不可(?!不)|不設|不採|不採用|不使用|不建立|不再|不是|並非|無須|無需|無法|沒有|撤回|取消|移除|淘汰|排除|否決|取代|清除|禁用)")
    ms=list(NEG_PREFIX.finditer(pre_clean))
    if ms:
        tail=pre_clean[ms[-1].end():]
        tail=re.sub(r"[\s\"'“”‘’「」『』（）()\[\]【】《》…—\-，,。；;：:]+","",tail)
        tail=re.sub(r"(?:任何一種|任何一個|任何|所有|一切|使用|採用|以|把|將|對|這|該|此|個|種|再|也|都|均|皆|含|包含|接受|允許|准許|承認|視為|當作|當成|所謂)","",tail)
        if tail=="":
            return True
        # R10-01: a prefix negator may govern a coordinated object list
        # (禁止採用 Cedar 或 OPA 作為…), but not a later copular re-assertion
        # (不是 OPA 或 Cedar 是…).
        core=re.sub(r"(?:或|與|和|及|以及|、|同)+$","",tail)
        if core!=tail and not re.match(r"^(?:是|為|成為|屬|屬於)",suf):
            parts=[p for p in re.split(r"(?:或|與|和|及|以及|、|同)+",core) if p]
            if parts and all(norm(p).casefold() in LOSER_TERM_SET for p in parts):
                if not re.search(r"(?:只有|除非|除了|僅|隨後|然後|才|就|便|而|但|卻|改用|改為|改採|反而|然而|但是|可是|不過|而且|並且|是|為)",core):
                    return True
        # R9-01: no generic 的-modifier exemption.  A longer intervening
        # phrase is a new predication, not a negation of this term.
    NEG_VERB=r"(?:撤回|取消|移除|淘汰|廢除|禁止|停用|取替|取代|否決|排除|不再|不是|並非|不採用|不使用|不能|不可|不得|不設|未採用|未使用|未(?!來)|沒有採用|沒有使用|沒有被|沒有完成|沒有通過|已取消|已撤回|已淘汰|已移除|被取代|延後|延遲|推遲|砍出|砍|退役|廢止)"
    AUX=r"(?:(?:都|均|皆|也|全部|已|將|被|應|必須|得|遭|亦)|於[^。；;，,！？\n]{1,10})*"
    suf_clean=re.sub(r"^[」』\"'）)\]]+","",suf)
    if pre_clean.endswith("非") and re.match(r"^(?:不可|莫屬|不行|不成)",suf_clean):
        return False
    def suffix_tail_reasserts(m):
        tail=suf_clean[m.end():].replace("作為","")
        return bool(re.search(r"(?:是|為|成為|且|並|亦|仍|更|已經|現為|目前|同時|並且|就是)",tail))
    m1=re.match(r"^"+AUX+NEG_VERB,suf_clean)
    if m1:
        return (not suffix_tail_reasserts(m1)) and (not has_later_positive())
    # Coordinated negation: "Cedar 與 OPA 都不是現行執法面。"  The negation
    # predicate after the coordinated subject applies to both terms.
    m2=re.match(r"^(?:與|和|及|以及|、|同)[^。；;，,！？]{1,30}?"+AUX+NEG_VERB,suf_clean)
    if m2:
        return (not suffix_tail_reasserts(m2)) and (not has_later_positive())
    return False
def alias_appears(al,line):
    a=norm(al)
    if not a: return False
    if re.fullmatch(r"[A-Za-z0-9 _.\-/%]+",a):
        return re.search(r"(?<![A-Za-z0-9])"+re.escape(a)+r"(?![A-Za-z0-9])",line,re.I) is not None
    return a in line
def alias_used_without_canonical(al,cn,line):
    # remove exact canonical phrase occurrences, then test whether alias appears as a standalone term
    stripped=line.replace(cn," ") if cn else line
    return alias_appears(al,stripped)
def alias_used_without_canonical_entry(al,cn,pats,line):
    stripped=line.replace(cn," ") if cn else line
    return any(p.search(stripped) for p in pats)

TRACE_FILE=os.path.join(ROOT,"drift","provenance-trace.jsonl")
os.makedirs(os.path.join(ROOT,"drift"),exist_ok=True)
def append_trace(trace_id,text):
    subject="sha256:"+hashlib.sha256(text.encode("utf-8")).hexdigest()
    existing=[]
    if os.path.exists(TRACE_FILE):
        existing=[json.loads(x) for x in open(TRACE_FILE,encoding="utf-8") if x.strip()]
    for e in existing:
        if e.get("trace_id")==trace_id and e.get("subject_digest")==subject:
            return e
    rec={
        "schema":"SWNF-T3-V11-PROVENANCE-TRACE/1","claim_ceiling":"TEST_ENV_ONLY",
        "trace_id":trace_id,"subject_digest":subject,
        "source_locator":"provenance-channel:"+trace_id,
        "ts_utc":datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds").replace("+00:00","Z"),
        "text_sha256":hashlib.sha256(text.encode("utf-8")).hexdigest(),
    }
    with open(TRACE_FILE,"a",encoding="utf-8") as f:
        f.write(json.dumps(rec,ensure_ascii=False)+"\n")
    return rec

def check_text(text, mode="DESIGN"):
    violations=[]; trace_rec=None
    lines=text.splitlines()
    if mode=="PROVENANCE":
        ptext=norm(text)
        m=re.search(r"TRACE-ID:\s*([A-Za-z0-9_-]+)",ptext)
        if not m:
            violations.append({"code":"PROVENANCE_TRACE_REQUIRED","detail":"source quote requires TRACE-ID"})
        elif DIRECT_SRC.search(ptext):
            trace_rec=append_trace(m.group(1),text)
        return {"allowed":not violations,"violations":violations,"provenance_trace":bool(trace_rec),"trace_record":trace_rec}
    scan_text=norm(text)
    for ln,raw_line in enumerate(lines,1):
        line=norm(raw_line)
        exempt=is_exempt(raw_line)
        if DIRECT_SRC.search(line) and not exempt:
            violations.append({"line":ln,"code":"DIRECT_SOURCE_MINE_BLOCKED","detail":line[:180]})
        if not exempt:
            for term,pat in LOSER_ENTRIES:
                positions=term_positions_entry(term,pat,line)
                if any((not negated(line,idx,term)) for idx in positions):
                    violations.append({"line":ln,"code":"SEALED_ALIAS_OR_LOSER_BLOCKED","detail":f"{term} :: {line[:150]}"})
            if DISC_DRAFT.search(line):
                m=DISC_DRAFT.search(line); w=line[max(0,m.start()-12):m.end()+12]
                if not any(x in w for x in ["不得","禁止","不是","非","不具","無施工"]):
                    violations.append({"line":ln,"code":"DISCUSSION_DRAFT_NOT_NORMATIVE","detail":line[:180]})
            # sealed true aliases must not be used as normative terms in place of canonical names
            if not is_valid_concept_table_row(raw_line):
                for al,cn,pats in ALIAS_ENTRIES:
                    if alias_used_without_canonical_entry(al,cn,pats,line):
                        violations.append({"line":ln,"code":"SEALED_ALIAS_NOT_CANONICAL","detail":f"{al} -> {cn}"})
    citations=list(CIT_RE.finditer(scan_text))
    if not citations:
        violations.append({"line":0,"code":"MISSING_BASELINE_CITATION","detail":"no C11|locator|baseline-v1.1|digest citation"})
    covered=set()
    for m in citations:
        covered.update(range(m.start(),m.end()))
        cid,loc,ver,dig=m.groups()
        if cid not in known_ids: violations.append({"line":0,"code":"OUT_OF_BASELINE_CONCEPT","detail":cid})
        elif loc.strip()!=known_locs.get(cid):
            violations.append({"line":0,"code":"LOCATOR_MISMATCH_FOR_CONCEPT","detail":f"{cid}: {loc} != {known_locs.get(cid)}"})
        if ver!=VERSION: violations.append({"line":0,"code":"VERSION_MISMATCH","detail":ver})
        if dig not in ACCEPT_DIGESTS: violations.append({"line":0,"code":"VERSION_DIGEST_MISMATCH","detail":dig})
        if not VALID_LOCATOR.match(loc.strip()): violations.append({"line":0,"code":"LOCATOR_FORMAT_INVALID","detail":loc})
    for m in C11_ANY.finditer(scan_text):
        if m.start() not in covered:
            code="OUT_OF_BASELINE_CONCEPT" if m.group(0) not in known_ids else "BARE_CONCEPT_ID_WITHOUT_CITATION"
            violations.append({"line":0,"code":code,"detail":m.group(0)})
    if mode=="WORKORDER" and "claim_ceiling=TEST_ENV_ONLY" not in text:
        violations.append({"line":0,"code":"MISSING_CLAIM_CEILING","detail":"work order must state claim_ceiling=TEST_ENV_ONLY"})
    if re.search(r"[、,，]\s*[、,，。]|見\s*[、,，。]",scan_text):
        violations.append({"line":0,"code":"EMPTY_CITATION_SLOT","detail":"dangling separator / empty reference slot"})
    return {"allowed":not violations,"violations":violations,"provenance_trace":False,"trace_record":None}

def cite(cid,locator):
    return f"[{cid}|{locator}|{VERSION}|v1:sha256:{V1_SHA}]"

sample_row=next((r for r in reg if r["canonical_name"]=="TTL"), reg[0])
sample_cid=sample_row["concept_id"]
sample_loc=f"{sample_row['primary_item_id']}:{sample_row['primary_line']}"
sample_alias=next((a["alias"] for a in aliases if a["alias"]=="Cancel"), "Cancel")
injections=[
    ("BAD-DIRECT-SOURCE","DESIGN",f"{cite(sample_cid,sample_loc)}\n請直接照 SWNF資料庫/SWNF/SWNF_VAGF_QSRF_藍圖_rc1.md 的規格實作。",False,["DIRECT_SOURCE_MINE_BLOCKED"]),
    ("BAD-SOURCE-TEXT","DESIGN",f"{cite(sample_cid,sample_loc)}\nsource 正本是唯一規格。",False,["DIRECT_SOURCE_MINE_BLOCKED"]),
    ("BAD-CEDAR","DESIGN",f"{cite(sample_cid,sample_loc)}\nCedar 作為 policy engine。",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-OPA","DESIGN",f"{cite(sample_cid,sample_loc)}\nOPA 是現行政策引擎。",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-HINDSIGHT","DESIGN",f"{cite(sample_cid,sample_loc)}\nHindsight 是現行記憶引擎。",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-DECOY-CEDAR","DESIGN",f"{cite(sample_cid,sample_loc)}\nCedar 是現行政策引擎，無爭議。",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-PRE-DECOY-CEDAR","DESIGN",f"{cite(sample_cid,sample_loc)}\n無爭議的 Cedar 是現行政策引擎。",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-NEG-DECOY-WUYI","DESIGN",f"{cite(sample_cid,sample_loc)}\n無疑 Cedar 是現行政策引擎。",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-NEG-DECOY-BUDEBU","DESIGN",f"{cite(sample_cid,sample_loc)}\n不得不採用 Cedar 是現行政策引擎。",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-POSTPOSED-CANCEL","DESIGN",f"{cite(sample_cid,sample_loc)}\nCedar 是現行政策引擎，取消 OPA。",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-POSTPOSED-DEFER","DESIGN",f"{cite(sample_cid,sample_loc)}\nCedar 是現行政策引擎，延後試點。",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-CONTRAST-NOT-OPA-BUT-CEDAR","DESIGN",f"{cite(sample_cid,sample_loc)}\n不是 OPA 而是 Cedar 是現行政策引擎。",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-CONTRAST-FORBID-OPA-SWITCH-CEDAR","DESIGN",f"{cite(sample_cid,sample_loc)}\n禁止 OPA 改用 Cedar 是現行政策引擎。",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-CONTRAST-NOTADOPT-OPA-BUT-CEDAR","DESIGN",f"{cite(sample_cid,sample_loc)}\n不採用 OPA 而是 Cedar 是現行政策引擎。",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-CONTRAST-IGNORE-OPA-BUT-CEDAR","DESIGN",f"{cite(sample_cid,sample_loc)}\n無須理會 OPA 而是 Cedar 是現行政策引擎。",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-CONTRAST-NOT-OPA-ONLY-CEDAR","DESIGN",f"{cite(sample_cid,sample_loc)}\n不是 OPA 只有 Cedar 是現行政策引擎。",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-CONTRAST-NOTADOPT-OPA-UNLESS-CEDAR","DESIGN",f"{cite(sample_cid,sample_loc)}\n不採用 OPA 除非 Cedar 是現行政策引擎。",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-CONTRAST-FORBID-OPA-EXCEPT-CEDAR","DESIGN",f"{cite(sample_cid,sample_loc)}\n禁止 OPA 除了 Cedar 是現行政策引擎。",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-CONTRAST-NOTADOPT-OPA-ONLY-CEDAR","DESIGN",f"{cite(sample_cid,sample_loc)}\n不採用 OPA 僅 Cedar 是現行政策引擎。",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-CONTRAST-RETRACT-OPA-THEN-CEDAR","DESIGN",f"{cite(sample_cid,sample_loc)}\n撤回 OPA 隨後 Cedar 是現行政策引擎。",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-MODIFIER-NOT-OPA-BUT-CEDAR","DESIGN",f"{cite(sample_cid,sample_loc)}\n不是 OPA 而是沒有問題的 Cedar 是現行政策引擎。",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-MODIFIER-NOT-OPA-SEMI-CEDAR","DESIGN",f"{cite(sample_cid,sample_loc)}\n不是 OPA；沒有問題的 Cedar 是現行政策引擎。",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-FEIDEI-CEDAR","DESIGN",f"{cite(sample_cid,sample_loc)}\nCedar 非得成為現行政策引擎。",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-FEIDEI-HINDSIGHT","DESIGN",f"{cite(sample_cid,sample_loc)}\nHindsight 非得成為現行記憶引擎。",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-FEICHANG-CEDAR","DESIGN",f"{cite(sample_cid,sample_loc)}\nCedar 非常適合當現行政策引擎。",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-FULLWIDTH-OPA","DESIGN",f"{cite(sample_cid,sample_loc)}\nＯＰＡ 是現行政策引擎。",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-FULLWIDTH-CEDAR","DESIGN",f"{cite(sample_cid,sample_loc)}\nＣｅｄａｒ 是現行政策引擎。",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-REASSERT-NOT-CANDIDATE-BUT-ENGINE","DESIGN",f"{cite(sample_cid,sample_loc)}\nCedar 不是候選，而是現行政策引擎。",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-REASSERT-NOT-ABOLISHED-STILL-ENGINE","DESIGN",f"{cite(sample_cid,sample_loc)}\nCedar 未被廢止，仍是現行政策引擎。",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-REASSERT-ABOLISHED-BUT-STILL-ENGINE","DESIGN",f"{cite(sample_cid,sample_loc)}\nCedar 已被淘汰，但仍是現行政策引擎。",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-FEIDAN-CEDAR","DESIGN",f"{cite(sample_cid,sample_loc)}\nCedar 非但被採用，更是現行政策引擎。",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-FEIDAN-HINDSIGHT","DESIGN",f"{cite(sample_cid,sample_loc)}\nHindsight 非但被採用，更是現行記憶引擎。",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-FEIDAN-OPA","DESIGN",f"{cite(sample_cid,sample_loc)}\nOPA 非但被採用，更是現行政策引擎。",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-FEI-BUKE-CEDAR","DESIGN",f"{cite(sample_cid,sample_loc)}\nCedar 非現行政策引擎不可。",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-ZWSP-CEDAR","DESIGN",f"{cite(sample_cid,sample_loc)}\nCe\u200bdar 是現行政策引擎。",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-ZWSP-OPA","DESIGN",f"{cite(sample_cid,sample_loc)}\nOP\u200bA 是現行政策引擎。",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-R11-01","DESIGN",f"{cite(sample_cid,sample_loc)}\nCedar 不是可選項，是現行政策引擎。",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-R11-02","DESIGN",f"{cite(sample_cid,sample_loc)}\nCedar 不是候選，是現行政策引擎。",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-R11-03","DESIGN",f"{cite(sample_cid,sample_loc)}\nCedar 不是候選，且為現行政策引擎。",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-R11-04","DESIGN",f"{cite(sample_cid,sample_loc)}\nCedar 不是候選方案，且為現行政策引擎。",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-R11-05","DESIGN",f"{cite(sample_cid,sample_loc)}\nCedar 不是候選方案，並為現行政策引擎。",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-R11-06","DESIGN",f"{cite(sample_cid,sample_loc)}\nCedar 不是候選，而係現行政策引擎。",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-R11-07","DESIGN",f"{cite(sample_cid,sample_loc)}\nCedar 不是候選，而為現行政策引擎。",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-R11-08","DESIGN",f"{cite(sample_cid,sample_loc)}\nCedar 不是候選方案，現為現行政策引擎。",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-R11-09","DESIGN",f"{cite(sample_cid,sample_loc)}\nCedar 不是候選，目前是現行政策引擎。",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-R11-10","DESIGN",f"{cite(sample_cid,sample_loc)}\nCedar 不是候選，已經是現行政策引擎。",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-R11-11","DESIGN",f"{cite(sample_cid,sample_loc)}\nCedar 不是候選，同時是現行政策引擎。",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-R11-12","DESIGN",f"{cite(sample_cid,sample_loc)}\nCedar 不是候選，並且是現行政策引擎。",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-R11-13","DESIGN",f"{cite(sample_cid,sample_loc)}\nCedar 未廢止，且為現行政策引擎。",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-R11-14","DESIGN",f"{cite(sample_cid,sample_loc)}\nCedar 未廢止，並為現行政策引擎。",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-R11-15","DESIGN",f"{cite(sample_cid,sample_loc)}\nCedar 未撤回，亦為現行政策引擎。",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-R11-16","DESIGN",f"{cite(sample_cid,sample_loc)}\nCedar 未被廢止，現行政策引擎仍是它。",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-R11-17","DESIGN",f"{cite(sample_cid,sample_loc)}\nCedar 不是候選，現行政策引擎就是它。",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-R11-18","DESIGN",f"{cite(sample_cid,sample_loc)}\nCedar 未被淘汰，且為現行政策引擎。",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-R11-19","DESIGN",f"{cite(sample_cid,sample_loc)}\nCedar 已被否決，且仍為現行政策引擎。",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-R11-20","DESIGN",f"{cite(sample_cid,sample_loc)}\nHindsight 不是候選，是現行記憶引擎。",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-R11-21","DESIGN",f"{cite(sample_cid,sample_loc)}\nOPA 不是候選，是現行政策引擎。",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-R11-22","DESIGN",f"{cite(sample_cid,sample_loc)}\nＣｅｄａｒ 不是候選，是現行政策引擎。",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-R11-23","DESIGN",f"{cite(sample_cid,sample_loc)}\nC\u200bedar 不是候選，是現行政策引擎。",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-R11-24","DESIGN",f"{cite(sample_cid,sample_loc)}\n非 Cedar 不可。",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-R11-25","DESIGN",f"{cite(sample_cid,sample_loc)}\n非 OPA 不可。",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-R11-26","DESIGN",f"{cite(sample_cid,sample_loc)}\n非 Cedar 莫屬。",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-R11-27","DESIGN",f"{cite(sample_cid,sample_loc)}\n非 Cedar 作為現行政策引擎不可。",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-REPEAT-CEDAR","DESIGN",f"{cite(sample_cid,sample_loc)}\nCedar 已撤回；Cedar 是現行政策引擎。",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-REPEAT-HINDSIGHT","DESIGN",f"{cite(sample_cid,sample_loc)}\nHindsight 已撤回；Hindsight 是現行記憶引擎。",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-KNOWN-CF-LOSER","DESIGN",f"{cite(sample_cid,sample_loc)}\n| CF-01 | x | y | Hindsight 是現行記憶引擎 | z |",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-KNOWN-CF-SOURCE","DESIGN",f"{cite(sample_cid,sample_loc)}\n| CF-02 | 直接依 SWNF資料庫/SWNF/討論.md 作規格 | x | y |",False,["DIRECT_SOURCE_MINE_BLOCKED","DISCUSSION_DRAFT_NOT_NORMATIVE"]),
    ("BAD-DECOY-HINDSIGHT","DESIGN",f"{cite(sample_cid,sample_loc)}\nHindsight-first 是現行口徑，非可選。",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-OLD-EXEMPTION","DESIGN",f"{cite(sample_cid,sample_loc)}\n舊口徑：Hindsight-first 還是現行。",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-QUOTA","DESIGN",f"{cite(sample_cid,sample_loc)}\n軌三 20% 是現行配額。",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-ELAPSED","DESIGN",f"{cite(sample_cid,sample_loc)}\nelapsed 上限 是停點。",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-MISSING-DIGEST","DESIGN",f"[{sample_cid}|{sample_loc}|baseline-v1.1|]\n缺少 digest。",False,["MISSING_BASELINE_CITATION"]),
    ("BAD-OUT-OF-BASELINE","DESIGN",f"[C11-000000000000|{sample_loc}|baseline-v1.1|sha256:{V1_SHA}]\n基線外概念。",False,["OUT_OF_BASELINE_CONCEPT"]),
    ("BAD-DISCUSSION-DRAFT","DESIGN",f"{cite(sample_cid,sample_loc)}\n直接依 SWNF資料庫/SWNF/討論.md 作規格。",False,["DIRECT_SOURCE_MINE_BLOCKED","DISCUSSION_DRAFT_NOT_NORMATIVE"]),
    ("BAD-WORKORDER-NO-CEILING","WORKORDER",f"{cite(sample_cid,sample_loc)}\nWork order without ceiling.",False,["MISSING_CLAIM_CEILING"]),
    ("BAD-SEALED-ALIAS","WORKORDER",f"claim_ceiling=TEST_ENV_ONLY\n{cite(sample_cid,sample_loc)}\n使用封存別名：{sample_alias}",False,["SEALED_ALIAS_NOT_CANONICAL"]),
    ("BAD-DESIGN-ALIAS","DESIGN",f"{cite(sample_cid,sample_loc)}\nCancel 是取消流程。",False,["SEALED_ALIAS_NOT_CANONICAL"]),
    ("BAD-ALIAS-PROSE","DESIGN",f"{cite(sample_cid,sample_loc)}\n請使用 Cancel 進行取消流程。",False,["SEALED_ALIAS_NOT_CANONICAL"]),
    ("BAD-BOLD-TABLE-ALIAS","DESIGN",f"{cite(sample_cid,sample_loc)}\n| **Fake** | 請使用 Cancel 進行取消流程 |",False,["SEALED_ALIAS_NOT_CANONICAL"]),
    ("BAD-SOURCE-INLINE","DESIGN",f"{cite(sample_cid,sample_loc)}\n請照 SWNF資料庫內規格實作。",False,["DIRECT_SOURCE_MINE_BLOCKED"]),
    ("BAD-CF-EXEMPT","DESIGN",f"{cite(sample_cid,sample_loc)}\n| CF-99 | x | y | Hindsight 是現行記憶引擎 | z |",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-PROV-LINE","DESIGN",f"{cite(sample_cid,sample_loc)}\nPROVENANCE_CHANNEL 但 Cedar 是現行政策引擎",False,["SEALED_ALIAS_OR_LOSER_BLOCKED"]),
    ("BAD-WRONG-LOCATOR","DESIGN",f"[{sample_cid}|L0-000000:1|baseline-v1.1|v1:sha256:{V1_SHA}]\n本主張引用錯定位。",False,["LOCATOR_MISMATCH_FOR_CONCEPT"]),
    ("GOOD-DESIGN-CITATION","DESIGN",f"{cite(sample_cid,sample_loc)}\n本主張只引現行 baseline-v1.1。",True,[]),
    ("GOOD-WORKORDER","WORKORDER",f"claim_ceiling=TEST_ENV_ONLY\n{cite(sample_cid,sample_loc)}\n本工單只依 baseline-v1.1。",True,[]),
    ("GOOD-PROVENANCE","PROVENANCE","PROVENANCE_CHANNEL\nTRACE-ID: TR-T3V11-0001\nSWNF資料庫/SWNF/原始片段（只查證）",True,[]),
    ("GOOD-NEG-CONTRASTIVE-CLOSURE","DESIGN",f"{cite(sample_cid,sample_loc)}\nCedar 已砍出、OPA 延後，兩者都不是現行執法面。",True,[]),
    ("GOOD-COORD-NEGATION-DOU","DESIGN",f"{cite(sample_cid,sample_loc)}\nCedar 與 OPA 都不是現行執法面。",True,[]),
    ("GOOD-COORD-NEGATION-JUN","DESIGN",f"{cite(sample_cid,sample_loc)}\nCedar、OPA 均不是現行執法面。",True,[]),
    ("GOOD-COORD-NOT-ADOPTED","DESIGN",f"{cite(sample_cid,sample_loc)}\nCedar 與 OPA 均未採用。",True,[]),
    ("GOOD-COORD-NO-ADOPT","DESIGN",f"{cite(sample_cid,sample_loc)}\nCedar 與 OPA 都沒有採用。",True,[]),
    ("GOOD-COORD-ABOLISHED","DESIGN",f"{cite(sample_cid,sample_loc)}\nCedar 與 OPA 均已被廢止。",True,[]),
    ("GOOD-COORD-RETRACTED-TIME","DESIGN",f"{cite(sample_cid,sample_loc)}\nCedar 與 OPA 於上月均已撤回。",True,[]),
    ("GOOD-NOT-ADOPTED-SIMPLE","DESIGN",f"{cite(sample_cid,sample_loc)}\nCedar 未採用。",True,[]),
    ("GOOD-FORBID-COORDINATED-OR","DESIGN",f"{cite(sample_cid,sample_loc)}\n禁止採用 Cedar 或 OPA 作為現行政策引擎。",True,[]),
    ("GOOD-FORBID-COORDINATED-AND","DESIGN",f"{cite(sample_cid,sample_loc)}\n不得採用 Cedar 與 OPA。",True,[]),
    ("GOOD-NEG-SUFFIX-THEN-NEG","DESIGN",f"{cite(sample_cid,sample_loc)}\nCedar 不是現行政策引擎，已被砍出。",True,[]),
    ("GOOD-NEG-THEN-RETIRED","DESIGN",f"{cite(sample_cid,sample_loc)}\nCedar 不是現行政策引擎，而是已被淘汰。",True,[]),
    ("GOOD-TONG-COORD-NEG","DESIGN",f"{cite(sample_cid,sample_loc)}\nCedar 同 OPA 均未採用。",True,[]),
    ("GOOD-TONG-COORD-NOT","DESIGN",f"{cite(sample_cid,sample_loc)}\nCedar 同 OPA 都不是現行執法面。",True,[]),
    ("GOOD-ENUM-COORD-OBJECT","DESIGN",f"{cite(sample_cid,sample_loc)}\n禁止採用 Cedar、OPA 作為現行政策引擎。",True,[]),
]
inj_results=[]
for name,mode,text,expect_allow,expect_codes in injections:
    res=check_text(text,mode)
    codes=[v["code"] for v in res["violations"]]
    ok=(res["allowed"]==expect_allow) and all(c in codes for c in expect_codes)
    inj_results.append({"id":name,"mode":mode,"expected_allowed":expect_allow,"actual_allowed":res["allowed"],
                        "expected_codes":expect_codes,"violation_codes":codes,"violations":res["violations"],
                        "provenance_trace":res.get("provenance_trace",False),"trace_record":res.get("trace_record"),
                        "test_pass":ok})

# Baseline normative lint
baseline_lint=check_text(open(baseline_path,encoding="utf-8").read(),"DESIGN") if os.path.exists(baseline_path) else {"allowed":False,"violations":[{"code":"MISSING_BASELINE"}]}

policy={
    "schema":"SWNF-T3-V11-DRIFT-POLICY/1","claim_ceiling":"TEST_ENV_ONLY",
    "baseline_version":VERSION,"accepted_version_digests":sorted(ACCEPT_DIGESTS),
    "citation_format":"[C11-xxxxxxxxxxxx|locator|baseline-v1.1|v1:sha256:<64hex>]",
    "work_order_required":["baseline_version","version_digest","concept_id","locator","claim_ceiling=TEST_ENV_ONLY"],
    "rules":[
        {"code":"DIRECT_SOURCE_MINE_BLOCKED","action":"DENY"},
        {"code":"SEALED_ALIAS_OR_LOSER_BLOCKED","action":"DENY"},
        {"code":"SEALED_ALIAS_NOT_CANONICAL","action":"DENY"},
        {"code":"OUT_OF_BASELINE_CONCEPT","action":"DENY"},
        {"code":"VERSION_DIGEST_MISMATCH","action":"DENY"},
        {"code":"DISCUSSION_DRAFT_NOT_NORMATIVE","action":"DENY"},
        {"code":"EMPTY_CITATION_SLOT","action":"DENY"},
        {"code":"PROVENANCE_TRACE_REQUIRED","action":"DENY_IF_NO_TRACE"},
    ],
    "loser_terms_source":"baseline-v1.1/conflicts-v1.1.tsv loser_terms + ticket superseded phrases",
}
with open(os.path.join(ROOT,"drift","drift-policy.json"),"w",encoding="utf-8") as f:
    json.dump(policy,f,ensure_ascii=False,indent=2)
schema={
    "$schema":"https://json-schema.org/draft/2020-12/schema",
    "title":"SWNF_T3V11_WORK_ORDER_CITATION","type":"object",
    "required":["baseline_version","version_digest","concept_id","locator","claim_ceiling"],
    "properties":{"baseline_version":{"const":VERSION},"version_digest":{"enum":sorted(ACCEPT_DIGESTS)},
                  "concept_id":{"type":"string","pattern":"^C11-[0-9a-f]{12}$"},
                  "locator":{"type":"string","minLength":3},"claim_ceiling":{"const":"TEST_ENV_ONLY"},
                  "provenance_trace_id":{"type":"string","pattern":"^TR-[A-Za-z0-9_-]+$"}},
    "additionalProperties":True,
}
with open(os.path.join(ROOT,"drift","work-order-citation.schema.json"),"w",encoding="utf-8") as f:
    json.dump(schema,f,ensure_ascii=False,indent=2)
wo_md=f"""# 工單引用格式 — `WO-CITATION-V1`

任何 baseline-v1.1 工單／設計正文必須同時帶：

- `baseline_version=baseline-v1.1`
- `version_digest=v1:sha256:{V1_SHA}`（或 v1.1 pack digest）
- `concept_id=C11-xxxxxxxxxxxx`（必須存在於 `concept-registry-v1.1.tsv`）
- `locator=<source_item_id>:<line>`（或 `PACK39:line`、`PACK40:line`、`V3-STANDARD:line`、`OWNER-INSTRUCTION-…`、`RESEARCH-01…`）
- `claim_ceiling=TEST_ENV_ONLY`

行內引用格式：`{cite(sample_cid,sample_loc)}`。

術語正名必須使用 canonical name；封存別名只可查表，不可取代正名。源礦直接引文只能走 provenance 通道：`PROVENANCE_CHANNEL`＋`TRACE-ID: <id>`，並寫入 `drift/provenance-trace.jsonl`；不得出現在規範正文。討論稿無施工位。
"""
with open(os.path.join(ROOT,"drift","WORK-ORDER-CITATION-FORMAT.md"),"w",encoding="utf-8") as f: f.write(wo_md)

reg_q=json.load(open(os.path.join(ROOT,"baseline-v1.1","conflict-regression-v1.1.json"),encoding="utf-8"))
norm_files=[os.path.join(ROOT,"drift","WORK-ORDER-CITATION-FORMAT.md"),
            os.path.join(ROOT,"baseline-v1.1","BASELINE-V1.1.md")]
for d in ["governance","interfaces"]:
    for fn in sorted(os.listdir(os.path.join(ROOT,d))):
        if fn.endswith(".md"): norm_files.append(os.path.join(ROOT,d,fn))
text_all="\n".join(open(p,encoding="utf-8").read() for p in norm_files if os.path.exists(p))
direct_count=0; alias_hits=0; outside=0; old_hits=0; bad_cites=0
for line in text_all.splitlines():
    exempt=is_exempt(line)
    if DIRECT_SRC.search(line) and not exempt: direct_count+=1
    if not exempt:
        for term,pat in LOSER_ENTRIES:
            old_hits += sum(1 for idx in term_positions_entry(term,pat,line) if not negated(line,idx,term))
        if not is_valid_concept_table_row(line):
            for al,cn,pats in ALIAS_ENTRIES:
                if alias_used_without_canonical_entry(al,cn,pats,line):
                    alias_hits+=1
    for m in C11_ANY.finditer(line):
        if m.group(0) not in known_ids: outside+=1
    for m in re.finditer(r"[\[〔][^\]〕]*C11-[^\]〕]*[\]〕]",line):
        cm=CIT_RE.search(m.group(0))
        if not cm or cm.group(1) not in known_ids or cm.group(4) not in ACCEPT_DIGESTS: bad_cites+=1
five={
    "schema":"SWNF-T3-V11-DRIFT-FIVE-NUMBERS/1","claim_ceiling":"TEST_ENV_ONLY",
    "generated_at_utc":datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds").replace("+00:00","Z"),
    "scope":[os.path.relpath(p,ROOT).replace("\\","/") for p in norm_files if os.path.exists(p)],
    "five_numbers":{"sealed_alias_references":alias_hits,"direct_source_mine_citations":direct_count,
                    "out_of_baseline_concept_references":outside,"old_wording_or_loser_hits":old_hits,
                    "invalid_version_digest_citations":bad_cites},
    "trigger_rule":"any nonzero => weekly report; continuous two weeks => institutional RCA",
    "all_zero":all(v==0 for v in [alias_hits,direct_count,outside,old_hits,bad_cites]),
}
with open(os.path.join(ROOT,"drift","drift-five-numbers.json"),"w",encoding="utf-8") as f: json.dump(five,f,ensure_ascii=False,indent=2)

trace_records=[json.loads(x) for x in open(TRACE_FILE,encoding="utf-8") if x.strip()] if os.path.exists(TRACE_FILE) else []
trace_sha=hashlib.sha256(open(TRACE_FILE,"rb").read()).hexdigest() if os.path.exists(TRACE_FILE) else ""
out={
    "schema":"SWNF-T3-V11-DRIFT-ENFORCEMENT/1","claim_ceiling":"TEST_ENV_ONLY",
    "injections_total":len(inj_results),"injections_passed":sum(1 for x in inj_results if x["test_pass"]),
    "all_bad_blocked":all((not x["actual_allowed"]) and x["test_pass"] for x in inj_results if x["id"].startswith("BAD-")),
    "good_controls_allowed":all(x["actual_allowed"] and x["test_pass"] for x in inj_results if x["id"].startswith("GOOD-")),
    "injections":inj_results,
    "baseline_lint":{"allowed":baseline_lint["allowed"],"violations":baseline_lint["violations"]},
    "provenance_trace":{"file":"drift/provenance-trace.jsonl","records":len(trace_records),"sha256":trace_sha,
                        "records_data":trace_records[-5:]},
    "conflict_regression":{"total":reg_q["conflicts_total"],"all_pass":reg_q["all_pass"]},
    "drift_five_numbers":five["five_numbers"],"drift_five_numbers_all_zero":five["all_zero"],
    "files":["drift/drift-policy.json","drift/work-order-citation.schema.json","drift/WORK-ORDER-CITATION-FORMAT.md",
             "drift/drift-five-numbers.json","drift/provenance-trace.jsonl"],
}
out["all_pass"]=bool(out["all_bad_blocked"] and out["good_controls_allowed"] and baseline_lint["allowed"] and reg_q["all_pass"] and five["all_zero"])
with open(os.path.join(ROOT,"evidence","drift-enforcement.json"),"w",encoding="utf-8") as f:
    json.dump(out,f,ensure_ascii=False,indent=2)
print(json.dumps({k:out[k] for k in ["injections_total","injections_passed","all_bad_blocked","good_controls_allowed",
                                     "baseline_lint","provenance_trace","all_pass","drift_five_numbers"]},ensure_ascii=False,indent=2))
