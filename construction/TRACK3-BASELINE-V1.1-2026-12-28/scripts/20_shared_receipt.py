import os, json, hashlib, datetime, time

ROOT=r"C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\SWNF_Workspace\TRACK3-BASELINE-V1.1-2026-12-28"
LEDGER=r"C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\SWNF_Workspace\SHARED-RECEIPT-ACCOUNT.jsonl"
SEG="TRACK3-BASELINE-V1.1-2026-12-28"

def load(rel): return json.load(open(os.path.join(ROOT,rel),encoding="utf-8"))
def sha_file(p):
    h=hashlib.sha256(); h.update(open(p,"rb").read()); return h.hexdigest()
def evdigest(e):
    d={k:v for k,v in e.items() if k!="event_digest"}
    s=json.dumps(d,ensure_ascii=False,sort_keys=True,separators=(",",":"))
    return "sha256:"+hashlib.sha256(s.encode("utf-8")).hexdigest()

ss=load("second-seat/VERDICT.json")
if not ss.get("pass",False): raise SystemExit("second seat not passed; refuse ledger final anchor")
seal=load("seal/seal-receipt.json")
if not (seal.get("readback_ok") and seal.get("restore_ok")): raise SystemExit("seal/readback/restore not ok")
ver=load("baseline-v1.1/VERSION.json")
sem=load("evidence/semantic-audit.json")
cur=load("evidence/curation-summary.json")
drift=load("evidence/drift-enforcement.json")
acl=load("evidence/source-acl.json")
res=load("evidence/residual-ledger-v1.1.json")
blind=load("evidence/blind-answer.json")
cost=load("evidence/cost-ledger.json")
mapc=cur.get("v11_map_action_counts",{})

raw=open(LEDGER,"rb").read()
pre_size=len(raw); pre_sha=hashlib.sha256(raw).hexdigest()
lines=[ln for ln in raw.decode("utf-8").splitlines() if ln.strip()]
last=json.loads(lines[-1])
prev=last.get("event_digest") or ("sha256:"+hashlib.sha256(lines[-1].encode("utf-8")).hexdigest())
nowz=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds").replace("+00:00","Z")
nowl=datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).isoformat(timespec="seconds")

specs=[
 ("T3V11-SCOPE-FREEZE","T3V11_SCOPE_FREEZE",{"must_pass":["a","b","c","d","e","f","g","h"],
  "superseded":["staged E0-E4 authorization","quota/percentage allocations","elapsed stop","LOOP cap","review-round cap"],
  "quality_gate_retained":">5% misdisposition => whole batch reject","scope_full":True}),
 ("T3V11-V1-CHECK","T3V11_V1_CHECK_RESULT",{"v1_pack_digest":"sha256:739405603b835538a87647b9bafab5b027e8522b59e428a4de769189879a12f5",
  "v1_bytes_modified":False,"blind_overall":{"n":325,"effective_n":302,"misdisposition":151,"rate":0.5,"verdict":"FAIL"},
  "verdict":"FAIL_WHOLE_BATCH_REJECTED","rebuild":"baseline-v1.1"}),
 ("T3V11-CURATION-PASS","T3V11_CURATION_RESULT",{"v1_ids_mapped":cur.get("all_v1_ids_mapped"),
  "v11_effective_adopted":cur.get("v11_effective_adopted"),"aliases":cur.get("v11_aliases"),
  "kept_v1":mapc.get("KEEP_ADOPT"),"merged":mapc.get("MERGE_INTO"),
  "downgraded":mapc.get("DOWNGRADE_TO_PROVENANCE_ONLY")}),
 ("T3V11-DRIFT-PASS","T3V11_DRIFT_RESULT",{"injections":drift.get("injections_total"),
  "injections_passed":drift.get("injections_passed"),
  "all_bad_blocked":drift.get("all_bad_blocked"),"good_controls_allowed":drift.get("good_controls_allowed"),
  "drift_five_numbers":drift.get("drift_five_numbers")}),
 ("T3V11-ACL","T3V11_SOURCE_ACL",{"acl_ok":acl.get("ok"),"write_denied_all":acl.get("write_denied_all"),
  "source_hash_mismatches":acl.get("source_hash_mismatches"),"off_disk_second_copy":"NOT_DONE_EXPLICIT_TRADEOFF"}),
 ("T3V11-SECOND-SEAT","T3V11_SECOND_SEAT_PASS",{"pass":ss.get("pass"),
  "verdict_sha256":sha_file(os.path.join(ROOT,"second-seat","VERDICT.json")),
  "concepts_reviewed":ss.get("concepts_reviewed"),"misdisposition_found":ss.get("misdisposition_found")}),
 ("T3V11-SEAL-READBACK","T3V11_SEAL_READBACK_RESTORE",{"seal_digest":seal.get("seal_digest"),
  "commit":seal.get("commit"),"tag":seal.get("tag"),"readback_ok":seal.get("readback_ok"),
  "restore_ok":seal.get("restore_ok"),"external_publication":False}),
 ("T3V11-SEMANTIC-BASELINE-ANCHOR","T3V11_SEMANTIC_BASELINE_ANCHOR",{
  "baseline_version":"baseline-v1.1","pack_digest":ver.get("version_digest"),"manifest_sha256":ver.get("manifest_sha256"),
  "status":ver.get("technical_status"),"owner_acceptance":"PENDING_OWNER","blind_answer_pass":blind.get("all_pass"),
  "open_residuals":[e["residual_id"] for e in res["entries"]],
  "cost":{"wall_clock_seconds":cost.get("wall_clock_seconds"),"token_cost":"UNKNOWN"},
  "claim_ceiling":"TEST_ENV_ONLY"}),
]

events=[]
for i,(entry,etype,payload) in enumerate(specs,1):
    e={
        "schema":"SWNF_SHARED_RECEIPT_EVENT_V1","claim_ceiling":"TEST_ENV_ONLY",
        "host_authenticity_verified":False,"actor":"codex-main-t3v11",
        "track":"T3","track_id":"track3-baseline-v1.1",
        "segment_id":SEG,"segment_seq":i,"segment_prev_digest":prev,
        "entry_id":entry,"event_type":etype,"payload":payload,
        "ts_utc":nowz,"ts_local":nowl,"task_id":"T3V11",
    }
    e["event_digest"]=evdigest(e)
    events.append(e); prev=e["event_digest"]

# append only; preserve existing bytes exactly
with open(LEDGER,"ab") as f:
    if not raw.endswith(b"\n"): f.write(b"\n")
    for e in events:
        f.write((json.dumps(e,ensure_ascii=False,sort_keys=True,separators=(",",":"))+"\n").encode("utf-8"))
raw2=open(LEDGER,"rb").read()
append_bytes=len(raw2)-pre_size
summary={
    "schema":"SWNF-T3-V11-SHARED-RECEIPT-APPEND/1","claim_ceiling":"TEST_ENV_ONLY",
    "generated_at_utc":nowz,"ledger":LEDGER,"segment_id":SEG,
    "pre_size":pre_size,"pre_sha256":pre_sha,"post_size":len(raw2),"append_bytes":append_bytes,
    "existing_bytes_unchanged":raw2[:pre_size]==raw,
    "events":len(events),"segment_anchor_digest":prev,
    "event_entry_ids":[e["entry_id"] for e in events],
    "digest_method":"sha256(canonical JSON without event_digest; utf-8; sort_keys; compact separators)",
}
with open(os.path.join(ROOT,"state","shared-receipt-append.json"),"w",encoding="utf-8") as f:
    json.dump(summary,f,ensure_ascii=False,indent=2)
print(json.dumps({k:summary[k] for k in ["events","segment_anchor_digest","pre_size","post_size","existing_bytes_unchanged"]},ensure_ascii=False,indent=2))
