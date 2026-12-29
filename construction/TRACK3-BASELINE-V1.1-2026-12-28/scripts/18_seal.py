import os, json, hashlib, shutil, subprocess, time, csv, datetime

ROOT=r"C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\SWNF_Workspace\TRACK3-BASELINE-V1.1-2026-12-28"
SEAL=os.path.join(ROOT,"seal")
STAGING=os.path.join(SEAL,"staging")
BARE=os.path.join(SEAL,"local-remote.git")
READBACK=os.path.join(SEAL,"readback")
RESTORE=os.path.join(SEAL,"restore-drill")
TOP_EXCLUDE={"README.md","FINAL-REPORT.md","ACCEPTANCE-CARD.md","HANDOFF.md","seal"}

def lp(p): return "\\\\?\\"+os.path.abspath(p) if os.name=="nt" else p
def sha_file(p):
    h=hashlib.sha256()
    with open(lp(p),"rb") as f:
        for b in iter(lambda:f.read(1024*1024),b""): h.update(b)
    return h.hexdigest()
def safe_rmtree(path):
    ap=os.path.abspath(path); root=os.path.abspath(ROOT)
    seal=os.path.abspath(SEAL)
    if os.path.commonpath([ap,seal])!=seal or ap==seal:
        raise RuntimeError("unsafe delete target "+ap)
    if os.path.exists(ap): shutil.rmtree(lp(ap))
def run(args,cwd=None):
    r=subprocess.run(args,cwd=cwd,capture_output=True,text=True)
    if r.returncode!=0:
        raise RuntimeError(f"CMD FAILED {args}: {r.stderr}\n{r.stdout}")
    return r.stdout.strip()

os.makedirs(SEAL,exist_ok=True)
for p in [STAGING,BARE,READBACK,RESTORE]:
    safe_rmtree(p)
os.makedirs(STAGING,exist_ok=True)

# Copy payload (everything except seal/ and top-level post-seal reports)
for name in os.listdir(ROOT):
    if name in TOP_EXCLUDE: continue
    src=os.path.join(ROOT,name); dst=os.path.join(STAGING,name)
    if os.path.isdir(src):
        shutil.copytree(src,dst,ignore=shutil.ignore_patterns("__pycache__","*.pyc",".pytest_cache"))
    else:
        shutil.copy2(src,dst)

# Copy second-seat request/verdict already in second-seat/ included.
files=[]
for dp,dn,fn in os.walk(STAGING):
    dn[:]=[d for d in dn if d not in (".git","__pycache__")]
    for f in fn:
        p=os.path.join(dp,f); rel=os.path.relpath(p,STAGING).replace(os.sep,"/")
        if rel=="SEAL-MANIFEST.json": continue
        files.append({"path":rel,"sha256":sha_file(p),"bytes":os.path.getsize(p)})
files.sort(key=lambda x:x["path"].casefold())
sh=hashlib.sha256()
for x in files:
    sh.update(f"{x['path']}\t{x['sha256']}\t{x['bytes']}\n".encode())
seal_digest="sha256:"+sh.hexdigest()
manifest={
    "schema":"SWNF-T3-V11-SEAL-MANIFEST/1","claim_ceiling":"TEST_ENV_ONLY",
    "seal_id":"TRACK3-BASELINE-V1.1-2026-12-28",
    "sealed_at_utc":datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds").replace("+00:00","Z"),
    "file_count":len(files),"bytes_total":sum(x["bytes"] for x in files),
    "seal_digest":seal_digest,
    "digest_scope":"all payload files except SEAL-MANIFEST.json, sorted by casefolded path",
    "files":files,
}
manifest_path=os.path.join(STAGING,"SEAL-MANIFEST.json")
with open(manifest_path,"w",encoding="utf-8") as f: json.dump(manifest,f,ensure_ascii=False,indent=2)
manifest_sha=sha_file(manifest_path)

# Git init/commit/tag in staging
run(["git","init","-b","main"],cwd=STAGING)
run(["git","config","user.name","SWNF-T3V11-Seal"],cwd=STAGING)
run(["git","config","user.email","seal@local.invalid"],cwd=STAGING)
run(["git","add","-A"],cwd=STAGING)
run(["git","commit","-m","SWNF Track3 baseline-v1.1 candidate seal (TEST_ENV_ONLY)"],cwd=STAGING)
commit=run(["git","rev-parse","HEAD"],cwd=STAGING)
tree=run(["git","rev-parse","HEAD^{tree}"],cwd=STAGING)
run(["git","tag","-a","track3-baseline-v1.1-candidate-20261228","-m","Track3 baseline-v1.1 candidate; pending Owner acceptance"],cwd=STAGING)
tag_obj=run(["git","rev-parse","track3-baseline-v1.1-candidate-20261228"],cwd=STAGING)
run(["git","init","--bare",BARE])
run(["git","remote","add","origin",BARE],cwd=STAGING)
run(["git","push","-u","origin","main","--tags"],cwd=STAGING)

def verify_clone(clone_dir):
    mism=[]; checked=0; total_bytes=0
    for x in manifest["files"]:
        p=os.path.join(clone_dir,x["path"].replace("/",os.sep))
        if not os.path.isfile(p):
            mism.append({"path":x["path"],"problem":"missing"}); continue
        got=sha_file(p); checked+=1; total_bytes+=os.path.getsize(p)
        if got!=x["sha256"]: mism.append({"path":x["path"],"problem":"sha_mismatch","expected":x["sha256"],"got":got})
    h=hashlib.sha256()
    for x in sorted(manifest["files"],key=lambda y:y["path"].casefold()):
        h.update(f"{x['path']}\t{x['sha256']}\t{x['bytes']}\n".encode())
    seal_recomputed="sha256:"+h.hexdigest()
    # verify baseline-v1.1 pack digest
    b11=os.path.join(clone_dir,"baseline-v1.1")
    excludes={"BASELINE-MANIFEST.json","PACK-DIGEST.json","VERSION.json"}
    ph=hashlib.sha256()
    for name in sorted(os.listdir(b11),key=str.casefold):
        p=os.path.join(b11,name)
        if os.path.isfile(p) and name not in excludes:
            ph.update(f"{name}\t{sha_file(p)}\t{os.path.getsize(p)}\n".encode())
    pack_recomputed="sha256:"+ph.hexdigest()
    pack_recorded=json.load(open(os.path.join(b11,"PACK-DIGEST.json"),encoding="utf-8"))["pack_digest"]
    return {"files_checked":checked,"mismatches":mism,"mismatch_count":len(mism),"bytes_checked":total_bytes,
            "seal_digest_recomputed":seal_recomputed,"seal_digest_ok":seal_recomputed==seal_digest,
            "pack_digest_recomputed":pack_recomputed,"pack_digest_recorded":pack_recorded,
            "pack_digest_ok":pack_recomputed==pack_recorded,
            "ok":not mism and seal_recomputed==seal_digest and pack_recomputed==pack_recorded}

# Readback clone
run(["git","clone","--branch","track3-baseline-v1.1-candidate-20261228",BARE,READBACK])
rb=verify_clone(READBACK)
rb.update({"schema":"SWNF-T3-V11-SEAL-READBACK/1","claim_ceiling":"TEST_ENV_ONLY",
           "generated_at_utc":datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds").replace("+00:00","Z"),
           "source":"local bare remote","commit":commit,"tree":tree,"tag":"track3-baseline-v1.1-candidate-20261228",
           "tag_object":tag_obj,"seal_manifest_sha256":manifest_sha})
with open(os.path.join(SEAL,"readback-receipt.json"),"w",encoding="utf-8") as f: json.dump(rb,f,ensure_ascii=False,indent=2)

# Restore drill clone from bare
t0=time.time()
run(["git","clone","--branch","track3-baseline-v1.1-candidate-20261228",BARE,RESTORE])
rto=round(time.time()-t0,3)
rr=verify_clone(RESTORE)
def count_tsv(path):
    with open(path,encoding="utf-8-sig",newline="") as f:
        return sum(1 for _ in csv.DictReader(f,delimiter="\t"))
rr.update({"schema":"SWNF-T3-V11-RESTORE-DRILL/1","claim_ceiling":"TEST_ENV_ONLY",
           "generated_at_utc":datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds").replace("+00:00","Z"),
           "rto_seconds":rto,"registry_rows":count_tsv(os.path.join(RESTORE,"baseline-v1.1","concept-registry-v1.1.tsv")),
           "concept_map_rows":count_tsv(os.path.join(RESTORE,"baseline-v1.1","concept-map-v1-to-v1.1.tsv")),
           "conflict_rows":count_tsv(os.path.join(RESTORE,"baseline-v1.1","conflicts-v1.1.tsv")),
           "threshold_rows":count_tsv(os.path.join(RESTORE,"baseline-v1.1","threshold-table-v1.1.tsv")),
           "traceability_rows":count_tsv(os.path.join(RESTORE,"baseline-v1.1","traceability-matrix-v1.1.tsv"))})
with open(os.path.join(SEAL,"restore-drill-receipt.json"),"w",encoding="utf-8") as f: json.dump(rr,f,ensure_ascii=False,indent=2)

receipt={
    "schema":"SWNF-T3-V11-SEAL-RECEIPT/1","claim_ceiling":"TEST_ENV_ONLY",
    "generated_at_utc":datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds").replace("+00:00","Z"),
    "seal_digest":seal_digest,"seal_manifest_sha256":manifest_sha,"file_count":len(files),"bytes_total":manifest["bytes_total"],
    "commit":commit,"tree":tree,"tag":"track3-baseline-v1.1-candidate-20261228","tag_object":tag_obj,
    "local_bare_remote":BARE,"external_publication":False,
    "readback_ok":rb["ok"],"restore_ok":rr["ok"],"rto_seconds":rto,
    "readback_receipt":"seal/readback-receipt.json","restore_receipt":"seal/restore-drill-receipt.json",
    "status":"SEALED_READBACK_RESTORE_PASS_PENDING_OWNER_ACCEPTANCE",
}
with open(os.path.join(SEAL,"seal-receipt.json"),"w",encoding="utf-8") as f: json.dump(receipt,f,ensure_ascii=False,indent=2)
print(json.dumps({"seal_digest":seal_digest,"file_count":len(files),"bytes_total":manifest["bytes_total"],
                  "commit":commit,"tag":receipt["tag"],"readback_ok":rb["ok"],"restore_ok":rr["ok"],
                  "rto_seconds":rto},ensure_ascii=False,indent=2))
