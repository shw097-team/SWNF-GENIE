import os, json, datetime, time

ROOT=r"C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\SWNF_Workspace\TRACK3-BASELINE-V1.1-2026-12-28"
start_local=datetime.datetime.fromisoformat("2026-12-28T23:44:15+08:00")
now_local=datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8)))
wall=max(0, int((now_local-start_local).total_seconds()))
now_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds").replace("+00:00","Z")
cost={
    "schema":"SWNF-T3-V11-COST-LEDGER/1","claim_ceiling":"TEST_ENV_ONLY",
    "started_at_local":"2026-12-28T23:44:15+08:00","generated_at_local":now_local.isoformat(timespec="seconds"),
    "generated_at_utc":now_utc,"wall_clock_seconds":wall,
    "wall_clock_human":f"{wall//3600}h {(wall%3600)//60}m {wall%60}s",
    "token_cost":"UNKNOWN","token_meter_instrumented":False,
    "work_units":None,"work_units_note":"Owner superseded work-unit quotas; no unit allocation used",
    "quota_allocated":0,"reserve_consumed":0,"actual_money_spent":0,
    "cost_policy":"cost recorded only; no shrink/slice/stop; no token/time/percent allocation",
}
with open(os.path.join(ROOT,"evidence","cost-ledger.json"),"w",encoding="utf-8") as f:
    json.dump(cost,f,ensure_ascii=False,indent=2)

logs=[
 {"round":1,"action":"scope reconciliation + v1 integrity","finding":"v1 pack digest matches; 25 pins ok; source 5,985 hashes 0 mismatch","rca":"none","fix":"none","status":"PASS"},
 {"round":2,"action":"checker mutation + v1 blind semantic audit","finding":"checker 5/5 mutation classes caught; v1 adoption blind sample misdisposition 151/302 effective (50.0%) >5%","rca":"v1 adoption gate relied on noisy name-frequency consumer matches; poisoned adoption set with headings/off-topic/duplicates; provenance false negative 15/117 in enriched sample","fix":"whole v1 adoption batch rejected; full census of 1,098, rebuild v1.1 from semantic KEEP/MERGE/DROP; promote 6 false-negative concepts; add 7 Owner-policy concepts; preserve 173,554 ID mapping","status":"RCA_LOOP"},
 {"round":3,"action":"deep extraction + curation + rule scan","finding":"2,309 canonical files / 76 near-dup scanned; 114,599 extraction rows; dynamics 2,555 preserved / 78 conversion flags / 28 guardrails; 195 effective adopted with 0 rule violations","rca":"none","fix":"none","status":"PASS"},
 {"round":4,"action":"drift injection + blind answer usability","finding":"drift injections 11/11 pass; blind answer first pass 13/14 (Q5 常駐部件 UNKNOWN)","rca":"baseline narrative lacked explicit 常駐部件 ≤4/一期3 sentence","fix":"added explicit sentence in §7 with citations; fresh reader answered 14/14 with no UNKNOWN","status":"PASS"},
 {"round":5,"action":"threshold/threshold review + source ACL","finding":"18 thresholds classified (quota/percentage/elapsed cleared; quality gates retained); first ACL attempt denied reads due generic W, second attempt used precise .NET deny; read retained, write denied, 5,985 hashes unchanged","rca":"icacls W includes SYNCHRONIZE; replace with narrow FileSystemRights deny","fix":"ACL set with WD/AD/WEA/WA/D/DC only; read/write probes verified","status":"PASS"},
]
with open(os.path.join(ROOT,"evidence","loop-log.jsonl"),"w",encoding="utf-8") as f:
    for x in logs:
        f.write(json.dumps(x,ensure_ascii=False)+"\n")
print(json.dumps({"wall_clock_seconds":wall,"token_cost":"UNKNOWN","loop_rounds":len(logs)},ensure_ascii=False))
