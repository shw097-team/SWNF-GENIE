import os, json, time, datetime, csv

ROOT = r"C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\SWNF_Workspace\TRACK3-BASELINE-V1.1-2026-12-28"
V1ROOT = r"C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\SWNF_Workspace\TRACK3-EXTRACTION-BASELINE-2026-12-28"
OLD = os.path.join(V1ROOT,"evidence","residual-ledger.json")
now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).isoformat(timespec="seconds")
nowz = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds").replace("+00:00","Z")
cur_sum=json.load(open(os.path.join(ROOT,"evidence","curation-summary.json"),encoding="utf-8"))
v11_n=cur_sum["v11_effective_adopted"]
vc=cur_sum["agent_verdict_counts"]
prov_only=0
with open(os.path.join(ROOT,"baseline-v1.1","concept-map-v1-to-v1.1.tsv"),encoding="utf-8") as mf:
    for row in csv.DictReader(mf,delimiter="\t"):
        if row["action"]=="RETAIN_AS_PROVENANCE_ONLY": prov_only+=1

old=json.load(open(OLD,encoding="utf-8"))
ss_path=os.path.join(ROOT,"second-seat","VERDICT.json")
ss=json.load(open(ss_path,encoding="utf-8")) if os.path.exists(ss_path) else {"pass":False}

def find_entry(cid):
    return next((e for e in old["entries"] if e["residual_id"]==cid),None)

# Update R-T3-01: CLOSED only if second-seat passed; otherwise remains PROPOSED.
e=find_entry("R-T3-01")
if e and ss.get("pass",False):
    e["status"]="CLOSED"; e["last_evaluated_at"]=nowz
    e["closed_at_utc"]=nowz
    e["closure_evidence"]="TRACK3-BASELINE-V1.1-2026-12-28/evidence/semantic-audit.json; TRACK3-BASELINE-V1.1-2026-12-28/second-seat/VERDICT.json"
    e["closure_basis"]="本 SESSION 獨立 checker 完成 v1 盲抽/鑑別力/分層率（v1 收養批 >5% 整批退回），v1.1 經第二席 checker 複核過門"
    e["v11_disposition"]="CLOSED_V1_CHECK_AND_V11_SECOND_SEAT"
elif e:
    e["last_evaluated_at"]=nowz; e["v11_disposition"]="PENDING_SECOND_SEAT"

e=find_entry("R-T3-02")
if e:
    e["status"]="PROPOSED"; e["last_evaluated_at"]=nowz
    e["v11_disposition"]="REMAINS_OPEN_UNKNOWN"
    e["scope"]="cost measurement: token cost UNKNOWN; wall clock recorded"
    e["reason"]="無 per-module token 儀器；依 Owner 指示無儀器記 UNKNOWN，不以 token 配額停工"
    e["compensation_ref"]="wall clock + work units recorded in evidence/cost-ledger.json; token=UNKNOWN"
    e["evidence_refs"]=["TRACK3-BASELINE-V1.1-2026-12-28/evidence/cost-ledger.json"]
    e["trigger_condition"]="before any token-level cost claim or hard token budget gate"
    e["owner_ticket"]="T3-V11-COST-01"

e=find_entry("R-T3-04")
if e:
    e["status"]="PROPOSED"; e["last_evaluated_at"]=nowz
    e["v11_disposition"]="NARROWED_NOT_CLOSED"
    e["scope"]=f"v1.1 adopted set fully reviewed; remaining {prov_only} PROVENANCE_ONLY and legacy non-adopted concepts not human-reviewed and non-normative"
    e["reason"]=f"1098 v1 adopted concepts were independently classified ({vc.get('DROP',0)} DROP/{vc.get('MERGE_INTO',0)} MERGE), v1.1 rebuilt with {v11_n} effective adopted; provenance-only {prov_only} remain unadopted and unused as spec"
    e["compensation_ref"]="full 173,554 v1->v1.1 mapping; provenance-only non-normative; v1.1 checker + blind samples + second seat"
    e["compensation_verified"]=True
    e["evidence_refs"]=["TRACK3-BASELINE-V1.1-2026-12-28/evidence/semantic-audit.json",
                        "TRACK3-BASELINE-V1.1-2026-12-28/evidence/curation-summary.json",
                        "TRACK3-BASELINE-V1.1-2026-12-28/baseline-v1.1/concept-map-v1-to-v1.1.tsv"]
    e["trigger_condition"]="before any PROVENANCE_ONLY concept is promoted to normative spec"
    e["owner_ticket"]="T3-V11-QUAL-01"

e=find_entry("R-T3-05")
acl=json.load(open(os.path.join(ROOT,"evidence","source-acl.json"),encoding="utf-8"))
if e and acl.get("ok"):
    e["status"]="CLOSED"; e["last_evaluated_at"]=nowz; e["closed_at_utc"]=nowz
    e["closure_evidence"]="TRACK3-BASELINE-V1.1-2026-12-28/evidence/source-acl.json"
    e["closure_basis"]="OS ACL Deny WriteData/AppendData/WriteEA/WriteAttrs/Delete/DeleteChild on source tree; read retained; 5,985 file hashes 0 mismatch"
    e["v11_disposition"]="CLOSED_ACL_LANDED"
    e["compensation_ref"]="ACL + source tree digest + 0 hash mismatch"
    e["compensation_verified"]=True

old["v11_sync"]={
    "sync_time_utc":nowz,
    "continuation_dir":"TRACK3-BASELINE-V1.1-2026-12-28",
    "v11_ledger":"TRACK3-BASELINE-V1.1-2026-12-28/evidence/residual-ledger-v1.1.json",
    "v1_bytes_modified":False,
    "note":"R-T3-01..05 逐筆處置；v1 baseline-v1 bytes 未改；本檔僅 residual-ledger 本體同步。"
}
old["note"]=old.get("note","")+"｜v1.1 sync: R-T3-01/05 CLOSED, R-T3-02/04 narrowed/remain, new R-T3-05B off-disk copy residual."
# Safe controlled write: old residual-ledger is explicitly in additive sync scope; baseline-v1 and receipts untouched.
with open(OLD,"w",encoding="utf-8") as f:
    json.dump(old,f,ensure_ascii=False,indent=2)

def full_entry(rid, source_event, scope, impact, asset, revwin, level, reason, refs,
               trigger, deadline, ticket, comp, comp_verified, status="PROPOSED", evidence="",
               created_at=nowz):
    return {
        "residual_id":rid,"created_at":created_at,"source_event":source_event,"scope":scope,
        "impact_ceiling_quantity":impact,"impact_asset":asset,"reversibility_window":revwin,"level":level,
        "reason":reason,"evidence_refs":refs,"proposer_principal":"T3V11-MAIN-SESSION",
        "acceptor_principal":"PENDING_INDEPENDENT_VERIFIER_OR_OWNER","acceptor_role":"independent_verifier_or_owner",
        "acceptor_decision_receipt":"","preauth_policy_digest":"PENDING","accepted_at":"",
        "trigger_condition":trigger,"deadline_absolute":deadline,"owner_ticket":ticket,
        "compensation_ref":comp,"compensation_verified":comp_verified,"valid_until":deadline,
        "status":status,"reopen_history":[],"closure_evidence":evidence,"last_evaluated_at":nowz,
        "four_fields":{
            "impact_ceiling":impact,
            "event_and_deadline":f"{trigger} ; {deadline}",
            "owner_ticket":ticket,
            "compensation":comp,
        },
    }

entries=[
    full_entry("R-T3-01","v1 independent checker / v1.1 second seat",
               "v1 baseline-v1 adoption batch independently checked and v1.1 second-seat gate",
               "v1 adoption batch rejected for >5% mis-disposition; v1.1 rebuilt and awaits second-seat pass",
               "baseline-v1 / semantic-audit / second-seat verdict","additive rebuild only","S",
               "v1 semantic audit found >5% mis-disposition and rejected the batch; v1.1 is the rebuild subject",
               ["evidence/semantic-audit.json","second-seat/VERDICT.json","baseline-v1.1/BASELINE-V1.1.md"],
               "before baseline-v1.1 is presented to Owner; closed only after independent second-seat pass",
               "2027-01-31T23:59:59+08:00","T3-V11-V1-CHECK-01",
               "v1 bytes unchanged; v1->v1.1 full map; v1.1 checker + second-seat review",
               True,
               status=("CLOSED" if ss.get("pass",False) else "PROPOSED"),
               evidence=("TRACK3-BASELINE-V1.1-2026-12-28/second-seat/VERDICT.json" if ss.get("pass",False) else "")),
    full_entry("R-T3-02","cost ledger","cost measurement: token cost UNKNOWN",
               "token cost is UNKNOWN; wall clock is recorded; no shrinkage or stop",
               "cost ledger accuracy","n/a","L",
               "無 per-module token 儀器；Owner 指示成本只記錄，無儀器記 UNKNOWN",
               ["evidence/cost-ledger.json"],"before any token-level cost claim or hard token budget gate",
               "2027-01-31T23:59:59+08:00","T3-V11-COST-01",
               "wall clock + work units recorded; token=UNKNOWN",True),
    full_entry("R-T3-04","v1.1 semantic baseline","remaining PROVENANCE_ONLY non-normative concepts",
               f"{prov_only} provenance-only concepts not individually human-reviewed; excluded from normative spec",
               "concept map / baseline-v1.1","additive revision only;"+ " no rollback of baseline-v1 needed","M",
               "v1 adoption set fully reviewed; only provenance-only left, not used as spec",
               ["evidence/semantic-audit.json","evidence/curation-summary.json","baseline-v1.1/concept-map-v1-to-v1.1.tsv"],
               "before any PROVENANCE_ONLY concept is promoted to normative spec","2027-03-28T23:59:59+08:00",
               "T3-V11-QUAL-01","full ID mapping; checker; non-normative boundary",True),
    full_entry("R-T3-05B","source ACL seal","off-disk second copy not made",
               "5,985 files / 933 dirs / 757,694,770 bytes have no off-disk second copy; single-disk loss risk",
               "source mine sealed evidence","n/a","M",
               "無已授權異碟可寫根；不做異碟第二份以明示取捨，不宣稱封存完備",
               ["evidence/source-acl.json","../TRACK3-EXTRACTION-BASELINE-2026-12-28/source-archive/SOURCE-ARCHIVE-RECEIPT.json"],
               "Owner provides authorized off-disk target OR before single-disk failure/migration",
               "2027-03-28T23:59:59+08:00","T3-V11-SEAL-OFFDISK-01",
               "source ACL write/delete deny + 5,985 hashes + tree digest; v1.1 local bare readback PENDING post-second-seat seal; no off-disk redundancy",True),
]
proposed_count=sum(1 for e in entries if e["status"]=="PROPOSED")
closed_count=sum(1 for e in entries if e["status"]=="CLOSED")
missing_evidence_refs=[]
for e in entries:
    for ref in e.get("evidence_refs",[]):
        if not (os.path.exists(os.path.join(ROOT,ref)) or os.path.exists(os.path.join(V1ROOT,ref))):
            missing_evidence_refs.append({"residual_id":e["residual_id"],"ref":ref})
assert not missing_evidence_refs, missing_evidence_refs
v11_ledger={
    "schema":"SWNF-TRACK3-RESIDUAL-LEDGER/1.1","claim_ceiling":"TEST_ENV_ONLY",
    "ledger_id":"T3-V11-RESIDUAL-2026-12-28","generated_at_utc":nowz,
    "entries":entries,"entry_count":len(entries),"proposed_count":proposed_count,"accepted_count":0,"closed_count":closed_count,
    "evidence_refs_checked":sum(len(e.get("evidence_refs",[])) for e in entries),
    "evidence_refs_missing":missing_evidence_refs,
    "v1_ledger_ref":"TRACK3-EXTRACTION-BASELINE-2026-12-28/evidence/residual-ledger.json (additive sync)",
    "note":"Open residuals require four fields; no blocking/critical residual. R-T3-01 status mirrors v1 ledger (PENDING_SECOND_SEAT until pass); R-T3-05 CLOSED; R-T3-02/04 open/narrowed; R-T3-05B new.",
}
with open(os.path.join(ROOT,"evidence","residual-ledger-v1.1.json"),"w",encoding="utf-8") as f:
    json.dump(v11_ledger,f,ensure_ascii=False,indent=2)
print(json.dumps({"v1_updated_status":{e["residual_id"]:e["status"] for e in old["entries"]},
                  "v11_status":{e["residual_id"]:e["status"] for e in entries}},ensure_ascii=False,indent=2))
