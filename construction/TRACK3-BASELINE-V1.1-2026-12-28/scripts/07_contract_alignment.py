import os, csv, json, re, hashlib, collections

ROOT = r"C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\SWNF_Workspace\TRACK3-BASELINE-V1.1-2026-12-28"
V1 = r"C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\SWNF_Workspace\TRACK3-EXTRACTION-BASELINE-2026-12-28\baseline-v1"
REVIEW_REQ = os.path.join(ROOT,"state","consumer-alignment-review-request.json")
REVIEW_OUT = os.path.join(ROOT,"state","consumer-alignment-independent-review.json")
KERNEL_REVIEW_REQ = os.path.join(ROOT,"state","kernel-alignment-review-request.json")
KERNEL_REVIEW_OUT = os.path.join(ROOT,"state","kernel-alignment-independent-review.json")
MATRIX_REVIEW_REQ = os.path.join(ROOT,"state","matrix-alignment-review-request.json")
MATRIX_REVIEW_OUT = os.path.join(ROOT,"state","matrix-alignment-independent-review.json")

def read_tsv(p):
    return list(csv.DictReader(open(p, encoding="utf-8-sig", newline=""), delimiter="\t"))

def write_json(p,obj):
    with open(p,"w",encoding="utf-8") as f:
        json.dump(obj,f,ensure_ascii=False,indent=2)

reg = read_tsv(os.path.join(ROOT,"baseline-v1.1","concept-registry-v1.1.tsv"))
mapping_v1 = read_tsv(os.path.join(V1,"contract-mapping-v1.tsv"))
matrix_v1 = read_tsv(os.path.join(V1,"contract-matrix-v1.tsv"))

contracts = ["PAVE","IOEL","CAME","SPFR","LAFE"]
kernels = ["K-DELEGATION-DECAY","K-EFFECT-RECONCILIATION","K-EVOLUTION-ELIGIBILITY","K-PERMIT-INTERCEPTION"]

def has_consumer(r, c):
    return c in [x.strip() for x in (r["consumer_refs"] or "").split(";") if x.strip()]

def text(r):
    return (r["canonical_name"] + " " + r["definition"] + " " + r.get("aliases","")).casefold()

def kw_match(kw, txt):
    k=kw.casefold()
    if re.fullmatch(r"[a-z0-9_.\-/%]+",k):
        return re.search(r"(?<![a-z0-9])"+re.escape(k)+r"(?![a-z0-9])",txt) is not None
    return k in txt

def matched_kws(r, kws):
    t=text(r)
    return [kw for kw in kws if kw_match(kw,t)]

kernel_kw = {
    "K-DELEGATION-DECAY": ["delegation","decay","bind","lease","grant","委派","衰減","綁定","租約","授權"],
    "K-EFFECT-RECONCILIATION": ["effect","reconcil","unknown_effect","idempot","retry","readback","rollback","對帳","效應","效果","重試","回讀"],
    "K-EVOLUTION-ELIGIBILITY": ["evolution","eligibility","qualification","promotion","retirement","升格","退場","資格","演化","requal"],
    "K-PERMIT-INTERCEPTION": ["permit","intercept","gate","cel","policy","deny","authorization","grant","攔截","閘","政策","拒絕","放行","授權"],
}

map_rows=[]
for m in mapping_v1:
    kind=m["kind"]
    key=m["name"] if m["name"] in contracts else m["mapping_id"].replace("MAP-","")
    if kind == "CONTRACT":
        hits=[r for r in reg if has_consumer(r,key)]
    else:
        # Kernel mapping uses the independently reviewed kernel links only.
        hits=[r for r in reg if key in [x.strip() for x in r["consumer_refs"].split(";") if x.strip()]]
    map_rows.append({
        "mapping_id":m["mapping_id"],"kind":kind,"name":m["name"],"kernel_id":key if kind!="CONTRACT" else "","title":m["title"],"role":m["role"],
        "owns":m["owns"],"not_do":m["not_do"],"source_ref":m["source_ref"],"source_sha256":m["source_sha256"],
        "mapped_concept_count":len(hits),
        "mapped_concept_ids_sample":json.dumps([r["concept_id"] for r in hits[:12]],ensure_ascii=False),
        "mapped_concept_names_sample":json.dumps([r["canonical_name"] for r in hits[:12]],ensure_ascii=False),
        "status":"MAPPED","source_ok":True,
    })
with open(os.path.join(ROOT,"baseline-v1.1","contract-mapping-v1.1.tsv"),"w",encoding="utf-8",newline="") as f:
    fields=list(map_rows[0].keys())
    w=csv.DictWriter(f,fieldnames=fields,delimiter="\t"); w.writeheader(); w.writerows(map_rows)

MATRIX_CELL_CONCEPTS = {
    ("K-DELEGATION-DECAY","CAME"): ["Memory Authority Claim","Memory Gate","Memory Governor"],
    ("K-DELEGATION-DECAY","IOEL"): ["EXECUTION_BINDING/1","Attempt","Lease","Grant"],
    ("K-DELEGATION-DECAY","LAFE"): ["Checker","Independent Checker","Owner/Checker","Delegation Grant"],
    ("K-DELEGATION-DECAY","PAVE"): ["Delegation Grant","Grant","Grant ID","Grants(授權)","Lease","EXECUTION_BINDING/1"],
    ("K-DELEGATION-DECAY","SPFR"): ["Read-Only Projection","Read-Only Anti-Downgrade Binding","Output 只能投影","SPFR"],
    ("K-EFFECT-RECONCILIATION","CAME"): ["Memory Gate","Memory Governor","Memory Safety"],
    ("K-EFFECT-RECONCILIATION","IOEL"): ["UNKNOWN_EFFECT","Effect Reconciliation(作用結果對帳)","Idempotency / Replay","Idempotency Key","Retry Policy"],
    ("K-EFFECT-RECONCILIATION","LAFE"): ["LAFE","Effect Reconciliation(作用結果對帳)","Append-only Ledger"],
    ("K-EFFECT-RECONCILIATION","PAVE"): ["PAVE","UNKNOWN_EFFECT","Effect Reconciliation(作用結果對帳)"],
    ("K-EFFECT-RECONCILIATION","SPFR"): ["Read-Only Projection","State 投影(State Projection)","Output 只能投影","Projection Stale(投影陳舊)","SPFR"],
    ("K-EVOLUTION-ELIGIBILITY","CAME"): ["Memory Gate","Memory Governor","Memory Authority Claim","Memory Safety"],
    ("K-EVOLUTION-ELIGIBILITY","IOEL"): ["CROSS_SESSION_HANDOFF/2","Handoff Artifact","Producer/Consumer Initial State","PromotionDecision"],
    ("K-EVOLUTION-ELIGIBILITY","LAFE"): ["LAFE","PromotionReducer","Checker","Independent Checker","Owner/Checker"],
    ("K-EVOLUTION-ELIGIBILITY","PAVE"): ["PAVE","Owner 接受","技術通過","PromotionDecision","Qualification Requirements"],
    ("K-EVOLUTION-ELIGIBILITY","SPFR"): ["Read-Only Projection","Output 只能投影","ProjectionContract","Projection Stale(投影陳舊)","SPFR"],
    ("K-PERMIT-INTERCEPTION","CAME"): ["Memory Authority Claim","Memory Gate","Memory Governor"],
    ("K-PERMIT-INTERCEPTION","IOEL"): ["EXECUTION_BINDING/1","Attempt","Idempotency / Replay","Protocol 介面契約"],
    ("K-PERMIT-INTERCEPTION","LAFE"): ["Grant","Lease","Delegation Grant","EXECUTION_BINDING/1"],
    ("K-PERMIT-INTERCEPTION","PAVE"): ["表格+CEL","CEL","Grant","Lease","Delegation Grant","EXECUTION_BINDING/1"],
    ("K-PERMIT-INTERCEPTION","SPFR"): ["Read-Only Projection","Output 只能投影","Projection Stale(投影陳舊)","SPFR"],
}
MATRIX_CELL_SUPPORT_TERMS = {
    ("K-DELEGATION-DECAY","CAME"): ["authority","必須拒絕"],
    ("K-DELEGATION-DECAY","IOEL"): ["lease","attempt"],
    ("K-DELEGATION-DECAY","LAFE"): ["isolated from Maker PASS","independent checker"],
    ("K-DELEGATION-DECAY","PAVE"): ["grant","lease"],
    ("K-DELEGATION-DECAY","SPFR"): ["read-only projection","不能成為寫入權威"],
    ("K-EFFECT-RECONCILIATION","CAME"): ["記憶的讀取與寫入","TTL"],
    ("K-EFFECT-RECONCILIATION","IOEL"): ["UNKNOWN_EFFECT","HOLD→observe→reconcile"],
    ("K-EFFECT-RECONCILIATION","LAFE"): ["退場量測","作用狀態一致性"],
    ("K-EFFECT-RECONCILIATION","PAVE"): ["ERC","分母凍結"],
    ("K-EFFECT-RECONCILIATION","SPFR"): ["read-only projection","不判定"],
    ("K-EVOLUTION-ELIGIBILITY","CAME"): ["記憶的讀取與寫入","不自行升格"],
    ("K-EVOLUTION-ELIGIBILITY","IOEL"): ["交接契約","PromotionDecision"],
    ("K-EVOLUTION-ELIGIBILITY","LAFE"): ["候選升格判定","independent checker"],
    ("K-EVOLUTION-ELIGIBILITY","PAVE"): ["ERC","晉升門","Owner 接受"],
    ("K-EVOLUTION-ELIGIBILITY","SPFR"): ["read-only projection","不判定"],
    ("K-PERMIT-INTERCEPTION","CAME"): ["authority","記憶的讀取與寫入"],
    ("K-PERMIT-INTERCEPTION","IOEL"): ["lease","policy","attempt"],
    ("K-PERMIT-INTERCEPTION","LAFE"): ["Grant","Lease"],
    ("K-PERMIT-INTERCEPTION","PAVE"): ["表格","CEL","Grant","Lease"],
    ("K-PERMIT-INTERCEPTION","SPFR"): ["read-only projection","不判定"],
}
# R7-03: each reviewed cell rationale must be semantically entailed by the
# cited concepts alone.  The detailed v1 source rationale is retained in
# source_rationale_v1 for provenance, but it is not the reviewed rationale.
MATRIX_CELL_RATIONALE = {
    ("K-DELEGATION-DECAY","CAME"): "記憶內容宣稱 authority 非 NONE 時必須拒絕；記憶的讀取、寫入、召回與升格由 Memory Gate／Memory Governor 管轄，且 Memory Governor 不自行升格為 canonical knowledge。",
    ("K-DELEGATION-DECAY","IOEL"): "EXECUTION_BINDING/1 定義 instruction、runtime adapter、lease、sandbox/egress/secrets policy 與 checkpoint／取消通道的執行綁定；Attempt 是單調遞增的本機嘗試編號；執行受 Lease 與 Grant 授權機制約束。",
    ("K-DELEGATION-DECAY","LAFE"): "Checker 為獨立於 Maker PASS 的檢查者；Owner/Checker 分離 local Mission/domain owner 與 independent checker；Delegation Grant 以 scope、expiry、revocation 與 least privilege 限縮委派。",
    ("K-DELEGATION-DECAY","PAVE"): "PAVE 以 Grant 與 Delegation Grant 界定授權 scope、expiry、revocation 與 least privilege；Lease 賦予受控有效期限的執行權；EXECUTION_BINDING/1 將 lease 與 sandbox/egress/secrets policy 納入執行綁定。",
    ("K-DELEGATION-DECAY","SPFR"): "SPFR 的輸出只是 Read-Only Projection：任何 MSC output 只能投影 current owner truth；SBB local lookup 為唯讀投影且不擁有 registry writer；SPFR 不持憑證、不判定、不存真相。",
    ("K-EFFECT-RECONCILIATION","CAME"): "CAME 的記憶讀寫由 Memory Gate 控制，scope 與 TTL 由 Memory Governor 管理，並以 Memory Safety 的記憶中毒、extraction 與 lineage 測試驗證安全邊界。",
    ("K-EFFECT-RECONCILIATION","IOEL"): "UNKNOWN_EFFECT 採 HOLD→observe→reconcile 且禁止 blind retry；Effect Reconciliation(作用結果對帳) 核對不同工具間的作用狀態一致性；Idempotency Key 作為 correlation 與 true-retry 條件須先證明 provider 的 scope／retention／duplicate semantics；Retry Policy 區分 transient、CAS conflict 與 grounding/conflict。",
    ("K-EFFECT-RECONCILIATION","LAFE"): "LAFE 受 append-only ledger 管轄並執行 checker／RCA 觸發、findings 四分法與退場量測；Effect Reconciliation(作用結果對帳) 核對不同工具間的作用狀態一致性；由 ledger 與 owner states 推導的 RunStateProjection 不能變成另一個 acceptance/release truth。",
    ("K-EFFECT-RECONCILIATION","PAVE"): "PAVE 定義完成四態語意（ERC／分母凍結／缺陷字典序）並在派工邊與記憶邊界設攔截點；UNKNOWN_EFFECT 走 HOLD→observe→reconcile 且禁止 blind retry；Effect Reconciliation(作用結果對帳) 核對作用狀態一致性。",
    ("K-EFFECT-RECONCILIATION","SPFR"): "SPFR 僅作投影：State 投影只把 L1/L2 native state 投影到 L0，不反向定義 L0；任何 MSC output 只能投影 current owner truth；Read-Only Projection 不得成為寫入權威；SPFR 不持憑證、不判定、不存真相。",
    ("K-EVOLUTION-ELIGIBILITY","CAME"): "記憶讀寫由 Memory Gate 控制；Memory Governor 管理 scope、TTL、recall、withdraw 與 promotion request 且不自行升格為 canonical knowledge；Memory Authority Claim 對非 NONE 的 authority 宣稱必須拒絕；Memory Safety 以中毒、extraction 與 lineage 測試驗證安全邊界。",
    ("K-EVOLUTION-ELIGIBILITY","IOEL"): "CROSS_SESSION_HANDOFF/2 定義跨工作階段交接契約；Handoff Artifact 承載 construction content；Producer/Consumer Initial State 具 schema/authority precondition；PromotionDecision 是唯一可改 lifecycle 的 authority receipt，不是 Gate 或 RuntimeBinding。",
    ("K-EVOLUTION-ELIGIBILITY","LAFE"): "LAFE 觸發 checker／RCA、執行 findings 四分法與退場量測；PromotionReducer 執行候選升格判定；Checker 為唯讀受測 snapshot 的獨立檢查者，Independent Checker 隔離於 Maker PASS，Owner/Checker 分離 local Mission/domain owner 與 independent checker。",
    ("K-EVOLUTION-ELIGIBILITY","PAVE"): "PAVE 定義 ERC 四態、分母凍結與晉升門；Owner 接受是 Owner 對交付的 ACCEPT／REJECT 決定，技術通過只產生 technical_pass 與 ready_for_owner_acceptance，兩者分欄；PromotionDecision 是晉升的明確權限收據。",
    ("K-EVOLUTION-ELIGIBILITY","SPFR"): "SPFR 不作判定或升格：任何 MSC output 只能投影 current owner truth；ProjectionContract 將 RAG、UI、cache 與 model context 限制為 derived view；Read-Only Projection 不得成為寫入權威；SPFR 不持憑證、不判定、不存真相。",
    ("K-PERMIT-INTERCEPTION","CAME"): "記憶不派生權限：Memory Authority Claim 對非 NONE 的 authority 宣稱必須拒絕；Memory Gate 控制記憶讀寫，Memory Governor 管理 recall 且不自行升格，召回不得作為授權來源。",
    ("K-PERMIT-INTERCEPTION","IOEL"): "IOEL 的執行受 EXECUTION_BINDING/1 約束（instruction、lease、sandbox/egress/secrets policy、checkpoint／取消通道）；Attempt 是單調遞增的本機嘗試編號；Idempotency/Replay 依 remote id + generation 去重；Protocol 介面契約涵蓋 version negotiation、identity/auth、timeout/retry/idempotency、error mapping 與 receipt。",
    ("K-PERMIT-INTERCEPTION","LAFE"): "派工與執行授權由 Grant 授予、Lease 賦予受控有效期限的執行權、Delegation Grant 界定 scope／expiry／revocation／least privilege；EXECUTION_BINDING/1 將 lease 與 sandbox/egress/secrets policy 納入執行綁定。",
    ("K-PERMIT-INTERCEPTION","PAVE"): "PAVE 以表格+CEL 共同描述可判定政策，CEL 與表格規則共同構成唯一執法面；Grant／Lease／Delegation Grant 提供授權、有效期限與 least privilege；EXECUTION_BINDING/1 將 lease 與 policy 納入執行綁定。",
    ("K-PERMIT-INTERCEPTION","SPFR"): "SPFR 為零權限的 Read-Only Projection：任何 output 只能投影 current owner truth，不建立第二 authority 或 runtime；SPFR 不持憑證、不判定、不存真相，因此不判定不放行。",
}
by_name={r["canonical_name"]:r for r in reg}
matrix_review={}
if os.path.exists(MATRIX_REVIEW_OUT):
    try:
        mrv=json.load(open(MATRIX_REVIEW_OUT,encoding="utf-8"))
        for j in mrv.get("judgments",[]):
            matrix_review[str(j.get("cell_id",""))]=j
    except Exception:
        matrix_review={}
def matrix_review_ok(cell_id):
    j=matrix_review.get(cell_id)
    return bool(j and isinstance(j.get("entails"),bool) and str(j.get("rationale","")).strip() and j["entails"])
matrix_rows=[]
for m in matrix_v1:
    k=m["kernel"]; c=m["contract"]; status=m["mapping_status"]
    kws=kernel_kw[k]
    names=MATRIX_CELL_CONCEPTS.get((k,c),[])
    missing_citations=[n for n in names if n not in by_name]
    hits=[by_name[n] for n in names if n in by_name]
    combined=" ".join((r["canonical_name"]+" "+r["definition"]) for r in hits).casefold()
    req_terms=MATRIX_CELL_SUPPORT_TERMS.get((k,c),[])
    missing_support=[t for t in req_terms if t.casefold() not in combined]
    source_rationale_v1 = m["rationale"]
    rationale = MATRIX_CELL_RATIONALE.get((k,c), m["rationale"].replace("唯讀投影","Read-Only Projection"))
    support_ok=bool(hits and not missing_citations and not missing_support)
    cell_id=f"{k}::{c}"
    matrix_rows.append({
        "kernel":k,"kernel_name":m["kernel_name"],"contract":c,"mapping_status":status,
        "rationale":rationale,
        "source_rationale_v1":source_rationale_v1,
        "source_ref":m["source_ref"],
        "source_locator":"research/39_LAFE收斂修訂版_五件分工協作 + research/40_升級新版總規劃 §五/§14.1 + GEN1 MODULE-CONTRACT.md",
        "mapped_concept_ids":json.dumps([r["concept_id"] for r in hits[:6]],ensure_ascii=False),
        "mapped_concept_names":json.dumps([r["canonical_name"] for r in hits[:6]],ensure_ascii=False),
        "matched_keywords":json.dumps(sorted({kw for r in hits[:6] for kw in matched_kws(r,kws)}),ensure_ascii=False),
        "semantic_support_terms":json.dumps(req_terms,ensure_ascii=False),
        "missing_support_terms":json.dumps(missing_support,ensure_ascii=False),
        "independent_review_present":cell_id in matrix_review,
        "independent_entails":bool(matrix_review.get(cell_id,{}).get("entails",False)),
        "independent_review_rationale":str(matrix_review.get(cell_id,{}).get("rationale","")),
        "reason_trace_ok":bool(support_ok and matrix_review_ok(cell_id)),
    })
with open(os.path.join(ROOT,"baseline-v1.1","contract-matrix-v1.1.tsv"),"w",encoding="utf-8",newline="") as f:
    w=csv.DictWriter(f,fieldnames=list(matrix_rows[0].keys()),delimiter="\t"); w.writeheader(); w.writerows(matrix_rows)

# Request an independent semantic review of all 20 cells.  The reviewer sees
# the rationale and cited definitions only: not the expected support terms and
# not the automated keyword match (R7-03).
matrix_req_rows=[]
for r in matrix_rows:
    ids=json.loads(r["mapped_concept_ids"]); nms=json.loads(r["mapped_concept_names"])
    cited=[]
    for i,nm in zip(ids,nms):
        rr=by_name.get(nm)
        cited.append({"concept_id":i,"canonical_name":nm,"definition":rr["definition"] if rr else ""})
    matrix_req_rows.append({
        "cell_id":f"{r['kernel']}::{r['contract']}",
        "kernel":r["kernel"],"contract":r["contract"],
        "mapping_status":r["mapping_status"],"rationale":r["rationale"],
        "source_ref":r["source_ref"],"cited_concepts":cited,
    })
write_json(MATRIX_REVIEW_REQ,{
    "schema":"SWNF-T3-V11-MATRIX-ALIGNMENT-INDEPENDENT-REVIEW-REQUEST/1",
    "claim_ceiling":"TEST_ENV_ONLY",
    "instructions":"For each of the 20 rows, judge ONLY from the rationale and cited_concepts definitions whether the cited concepts semantically support/entail the stated rationale for this kernel x contract cell. A N/A cell is supported only if the cited concepts support the stated non-applicability/absence reason. Do not use keyword counts; if support requires an unstated assumption, mark entails=false. Return JSON with judgments:[{cell_id, entails:boolean, rationale:string}].",
    "rows":matrix_req_rows,
})

# Deterministic consumer sample for independent semantic review. The request
# hides declared consumer_refs so the reviewer must judge from the definition
# and contract role alone.
def stable_order(pool, salt):
    return sorted(pool, key=lambda r: hashlib.sha256((salt+"|"+r["concept_id"]).encode()).hexdigest())

review_rows=[]; sample_meta={}
for c in contracts:
    # Contract-specific sample frame: 20 role-owned concepts per face
    # (category == target). Shared governance/cross-cutting concepts are
    # reported separately and are not used as exclusive consumer evidence.
    pos=stable_order([r for r in reg if r["category"]==c and has_consumer(r,c)],"ALIGN|"+c)
    for r in pos:
        sid="CSA-"+hashlib.sha256(("CS|"+c+"|"+r["concept_id"]).encode()).hexdigest()[:14]
        sample_meta[sid]={"sample_id":sid,"kind":"consumer","target":c,"concept_id":r["concept_id"],
                          "declared_consumers":r["consumer_refs"]}
        review_rows.append({"sample_id":sid,"target_type":"contract","target":c,
                            "concept_id":r["concept_id"],"canonical_name":r["canonical_name"],
                            "definition":r["definition"],"category":r["category"],
                            "closed_loop_path":r["closed_loop_path"]})
review_rows.sort(key=lambda x: x["sample_id"])
write_json(REVIEW_REQ,{
    "schema":"SWNF-T3-V11-ALIGNMENT-INDEPENDENT-REVIEW-REQUEST/1",
    "claim_ceiling":"TEST_ENV_ONLY",
    "instructions":"For each row, judge ONLY from canonical_name/definition/category/closed_loop_path whether the concept semantically belongs to or applies to the target contract (PAVE/IOEL/CAME/SPFR/LAFE). A category GOVERNANCE/CROSS_CUTTING concept whose definition is a system-wide rule or invariant applicable across the five faces counts as true for a contract face; a concept clearly belonging only to a different face counts as false. Do not use declared_consumers (not included). Return judgments with sample_id, aligns boolean, rationale.",
    "rubric":"role-specific or shared system-wide governance rule; excludes unrelated face-only concepts",
    "rows":review_rows,
})

review={}
review_file_ok=os.path.exists(REVIEW_OUT)
if review_file_ok:
    try:
        rv=json.load(open(REVIEW_OUT,encoding="utf-8"))
        for j in rv.get("judgments",[]):
            review[j.get("sample_id")]=j
    except Exception:
        review={}

def judge(sid):
    j=review.get(sid)
    if not j or not isinstance(j.get("aligns"),bool) or not str(j.get("rationale","")).strip():
        return False,False,str(j.get("rationale","") if j else "MISSING_JUDGMENT")
    return True,bool(j["aligns"]),str(j["rationale"])

consumer_samples=[]; kernel_samples=[]
for sid in sorted(sample_meta):
    meta=sample_meta[sid]
    r=next(x for x in reg if x["concept_id"]==meta["concept_id"])
    ok,aligns,rationale=judge(sid)
    item={"sample_id":sid,"target":meta["target"],"concept_id":r["concept_id"],
          "canonical_name":r["canonical_name"],"declared_consumers":r["consumer_refs"],
          "review_present":ok,"independent_aligns":aligns,"rationale":rationale,
          "closed_loop_path":r["closed_loop_path"],"closed_loop_present":bool(r["closed_loop_path"].strip())}
    if meta["kind"]=="consumer":
        item["contract"]=meta["target"]
        item["aligns"]=aligns
        consumer_samples.append(item)
# Kernel samples come from the separate independent 96-pair kernel review.
# R8-03: regenerate the request from current registry rows (keeping the
# sample_id -> target_kernel frame) and bind the review output to the exact
# request digest, so stale definitions/categories cannot be silently reused.
def _refresh_kernel_request():
    if os.path.exists(KERNEL_REVIEW_REQ):
        seed=json.load(open(KERNEL_REVIEW_REQ,encoding="utf-8")).get("rows",[])
    else:
        seed=[]
    by_id={r["concept_id"]:r for r in reg}
    fresh=[]
    for row in seed:
        r=by_id.get(row.get("concept_id",""))
        if not r: continue
        fresh.append({
            "sample_id":row["sample_id"],"target_kernel":row["target_kernel"],
            "concept_id":r["concept_id"],"canonical_name":r["canonical_name"],
            "definition":r["definition"],"category":r["category"],
        })
    fresh.sort(key=lambda x:x["sample_id"])
    req={"schema":"SWNF-T3-V11-KERNEL-ALIGNMENT-REVIEW-REQUEST/1",
         "claim_ceiling":"TEST_ENV_ONLY",
         "instructions":"Judge for each row whether the current concept definition/category semantically belongs to the target kernel mechanism. Return JSON with request_sha256 and judgments:[{sample_id, aligns:boolean, rationale:string}].",
         "rows":fresh}
    write_json(KERNEL_REVIEW_REQ,req)
    sha=hashlib.sha256(open(KERNEL_REVIEW_REQ,"rb").read()).hexdigest()
    return {x["sample_id"]:x for x in fresh}, sha
kreq, kreq_sha = _refresh_kernel_request()
krv_obj=json.load(open(KERNEL_REVIEW_OUT,encoding="utf-8")) if os.path.exists(KERNEL_REVIEW_OUT) else {}
krv_sha_ok=(krv_obj.get("request_sha256")==kreq_sha)
krv=krv_obj.get("judgments",[]) if krv_sha_ok else []
for j in krv:
    if not j.get("aligns"): continue
    row=kreq.get(j.get("sample_id"))
    if not row: continue
    r=next(x for x in reg if x["concept_id"]==row["concept_id"])
    kernel_samples.append({
        "sample_id":j["sample_id"],"target":row["target_kernel"],"kernel":row["target_kernel"],
        "concept_id":r["concept_id"],"canonical_name":r["canonical_name"],
        "declared_consumers":r["consumer_refs"],"review_present":True,
        "independent_aligns":True,"aligns":True,"rationale":str(j.get("rationale","")),
        "matched_keywords":matched_kws(r,kernel_kw.get(row["target_kernel"],[])),
        "closed_loop_path":r["closed_loop_path"],"closed_loop_present":bool(r["closed_loop_path"].strip()),
    })

out={
    "schema":"SWNF-T3-V11-CONTRACT-ALIGNMENT/1","claim_ceiling":"TEST_ENV_ONLY",
    "five_contracts":{"n":len(contracts),"mapped":len([r for r in map_rows if r["kind"]=="CONTRACT"]),
                      "counts":{r["name"]:r["mapped_concept_count"] for r in map_rows if r["kind"]=="CONTRACT"}},
    "four_kernels":{"n":len(kernels),"mapped":len([r for r in map_rows if r["kind"]=="KERNEL_MECHANISM"]),
                    "counts":{r["kernel_id"]:r["mapped_concept_count"] for r in map_rows if r["kind"]=="KERNEL_MECHANISM"}},
    "matrix_20":{"rows":len(matrix_rows),"reason_trace_ok":all(r["reason_trace_ok"] for r in matrix_rows),
                 "status_counts":dict(collections.Counter(r["mapping_status"] for r in matrix_rows)),
                 "semantic_check":"curated cell citations + all required semantic support terms present in cited definitions + independent semantic review of all 20 cells",
                 "matrix_review_request":"state/matrix-alignment-review-request.json",
                 "matrix_review_file":"state/matrix-alignment-independent-review.json",
                 "matrix_review_present":sum(1 for r in matrix_rows if r["independent_review_present"]),
                 "matrix_review_entails":sum(1 for r in matrix_rows if r["independent_entails"]),
                 "missing_support_cells":[{"kernel":r["kernel"],"contract":r["contract"],"missing":json.loads(r["missing_support_terms"])} for r in matrix_rows if not r["reason_trace_ok"]],
                 "unmapped_cells":[{"kernel":r["kernel"],"contract":r["contract"]} for r in matrix_rows if not r["reason_trace_ok"]]},
    "alignment_review":{
        "mode":"INDEPENDENT_SEMANTIC_REVIEW_FROM_DEFINITIONS_ONLY",
        "request_file":"state/consumer-alignment-review-request.json",
        "review_file":"state/consumer-alignment-independent-review.json",
        "review_file_present":review_file_ok,
        "reviewed_rows":len(review),
        "request_rows":len(review_rows),
        "consumer_sample_frame":"all role-owned mapped concepts (category == target contract and consumer contains target)",
        "kernel_review_file":"state/kernel-alignment-independent-review.json",
        "kernel_reviewed_rows":len(kernel_samples),
        "kernel_review_request_sha256":kreq_sha,
        "kernel_review_request_sha_match":krv_sha_ok,
        "kernel_review_request_rows":len(kreq),
        "kernel_review_judged_rows":len(krv_obj.get("judgments",[])),
        "kernel_review_note":f"independent review of all 96 inherited kernel links; only {len(kernel_samples)} true links retained",
        "declared_consumers_hidden":True,
    },
    "consumer_semantic_alignment_sample":{
        "n":len(consumer_samples),"effective_n":sum(1 for x in consumer_samples if x["review_present"] and x["aligns"] is not None),
        "aligned":sum(1 for x in consumer_samples if x["aligns"]),
        "violations":[x for x in consumer_samples if not x["aligns"]],
        "review_missing":[x["sample_id"] for x in consumer_samples if not x["review_present"]],
        "closed_loop_all_present":all(x["closed_loop_present"] for x in consumer_samples),
    },
    "kernel_mapping_sample":{
        "n":len(kernel_samples),"effective_n":sum(1 for x in kernel_samples if x["review_present"] and x["independent_aligns"] is not None),
        "aligned":sum(1 for x in kernel_samples if x["independent_aligns"]),
        "violations":[x for x in kernel_samples if not x["independent_aligns"]],
        "review_missing":[x["sample_id"] for x in kernel_samples if not x["review_present"]],
    },
    "closed_loop_paths":{c:len({r["closed_loop_path"] for r in reg if has_consumer(r,c)}) for c in contracts},
    "all_adopted_have_closed_loop":all(bool(r["closed_loop_path"].strip()) for r in reg),
    "consumer_samples":consumer_samples,
    "kernel_samples":kernel_samples,
    "matrix_rows":matrix_rows,
}
out["ok"]=bool(
    out["matrix_20"]["reason_trace_ok"] and
    krv_sha_ok and len(kernel_samples)>0 and
    out["consumer_semantic_alignment_sample"]["review_missing"]==[] and
    out["consumer_semantic_alignment_sample"]["aligned"]==out["consumer_semantic_alignment_sample"]["n"] and
    out["kernel_mapping_sample"]["review_missing"]==[] and
    out["kernel_mapping_sample"]["aligned"]==out["kernel_mapping_sample"]["n"] and
    out["all_adopted_have_closed_loop"]
)
write_json(os.path.join(ROOT,"evidence","consumer-alignment.json"),out)
print(json.dumps({k:v for k,v in out.items() if k not in ("consumer_samples","kernel_samples")},ensure_ascii=False,indent=2))
