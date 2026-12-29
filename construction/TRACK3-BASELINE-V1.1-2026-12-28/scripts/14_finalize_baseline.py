import os, json, hashlib, time, csv

ROOT = r"C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\SWNF_Workspace\TRACK3-BASELINE-V1.1-2026-12-28"
B11 = os.path.join(ROOT,"baseline-v1.1")
V1_DIGEST = "sha256:739405603b835538a87647b9bafab5b027e8522b59e428a4de769189879a12f5"

def sha_file(p):
    h=hashlib.sha256()
    with open(p,"rb") as f:
        for b in iter(lambda:f.read(1024*1024),b""): h.update(b)
    return h.hexdigest()

exclude={"BASELINE-MANIFEST.json","PACK-DIGEST.json","VERSION.json"}
files=[]
for name in sorted(os.listdir(B11), key=str.casefold):
    p=os.path.join(B11,name)
    if os.path.isfile(p) and name not in exclude:
        files.append({"path":name,"sha256":sha_file(p),"bytes":os.path.getsize(p)})
ph=hashlib.sha256()
for x in files:
    ph.update(f"{x['path']}\t{x['sha256']}\t{x['bytes']}\n".encode())
pack_digest="sha256:"+ph.hexdigest()

# Status may be supplied by second-seat review result if available.
status="CANDIDATE_FOR_SECOND_SEAT_REVIEW"
ss_path=os.path.join(ROOT,"second-seat","VERDICT.json")
if os.path.exists(ss_path):
    ss=json.load(open(ss_path,encoding="utf-8"))
    if ss.get("pass",False):
        status="TECHNICAL_PASS_AWAITING_OWNER_ACCEPTANCE"
    else:
        status="BLOCKED_SECOND_SEAT_REJECTED"

manifest={
    "schema":"SWNF-TRACK3-BASELINE-MANIFEST/1.1",
    "claim_ceiling":"TEST_ENV_ONLY",
    "baseline_version":"baseline-v1.1",
    "version_tag":"2026-12-28.v1.1-r1",
    "status":status,
    "candidate":False,
    "freeze_state":"FROZEN_PENDING_OWNER_ACCEPTANCE",
    "owner_acceptance":"PENDING_OWNER",
    "generated_at_utc":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),
    "legacy_baseline":"baseline-v1",
    "legacy_pack_digest":V1_DIGEST,
    "pack_digest":pack_digest,
    "file_count":len(files),
    "bytes_total":sum(x["bytes"] for x in files),
    "files":files,
    "digest_scope":"all files in baseline-v1.1 except BASELINE-MANIFEST.json, PACK-DIGEST.json, VERSION.json",
    "immutability":"additive only; old baseline-v1 bytes unchanged",
}
with open(os.path.join(B11,"BASELINE-MANIFEST.json"),"w",encoding="utf-8") as f:
    json.dump(manifest,f,ensure_ascii=False,indent=2)
manifest_sha=sha_file(os.path.join(B11,"BASELINE-MANIFEST.json"))
pack_rec={
    "schema":"SWNF-TRACK3-PACK-DIGEST/1.1",
    "claim_ceiling":"TEST_ENV_ONLY",
    "baseline_version":"baseline-v1.1",
    "status":status,
    "pack_digest":pack_digest,
    "manifest_sha256":manifest_sha,
    "file_count":len(files),
    "bytes_total":sum(x["bytes"] for x in files),
    "generated_at_utc":manifest["generated_at_utc"],
}
with open(os.path.join(B11,"PACK-DIGEST.json"),"w",encoding="utf-8") as f:
    json.dump(pack_rec,f,ensure_ascii=False,indent=2)
version={
    "schema":"SWNF-TRACK3-VERSION/1.1",
    "claim_ceiling":"TEST_ENV_ONLY",
    "baseline_version":"baseline-v1.1",
    "version_digest":pack_digest,
    "source_version_digest":"v1:"+V1_DIGEST,
    "manifest_sha256":manifest_sha,
    "owner_acceptance":"PENDING_OWNER",
    "technical_status":status,
    "second_seat_review":"second-seat/VERDICT.json" if os.path.exists(ss_path) else "PENDING",
    "legacy_bytes_modified":False,
}
with open(os.path.join(B11,"VERSION.json"),"w",encoding="utf-8") as f:
    json.dump(version,f,ensure_ascii=False,indent=2)
with open(os.path.join(ROOT,"state","baseline-finalize.json"),"w",encoding="utf-8") as f:
    json.dump({"pack_digest":pack_digest,"manifest_sha256":manifest_sha,"file_count":len(files),
               "bytes_total":manifest["bytes_total"],"status":status},f,ensure_ascii=False,indent=2)
print(json.dumps({"pack_digest":pack_digest,"manifest_sha256":manifest_sha,"file_count":len(files),
                  "bytes_total":manifest["bytes_total"],"status":status},ensure_ascii=False,indent=2))
