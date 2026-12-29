import os, json, hashlib, subprocess, ctypes, ctypes.wintypes as wt, time

ROOT = r"C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\SWNF_Workspace\TRACK3-BASELINE-V1.1-2026-12-28"
V1ROOT = r"C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\SWNF_Workspace\TRACK3-EXTRACTION-BASELINE-2026-12-28"
SRC_ROOT = r"C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\資料庫\SWNF資料庫"

def lp(p): return "\\\\?\\"+os.path.abspath(p) if os.name=="nt" else p
def sha_file(p):
    h=hashlib.sha256()
    with open(lp(p),"rb") as f:
        for b in iter(lambda:f.read(1024*1024),b""): h.update(b)
    return h.hexdigest()

# Capture ACL text after enforcement.
raw = subprocess.run(["icacls.exe", SRC_ROOT], capture_output=True)
try:
    acl_text = raw.stdout.decode("mbcs", errors="replace")
except Exception:
    acl_text = raw.stdout.decode("utf-8", errors="replace")
with open(os.path.join(ROOT,"evidence","source-acl-after.txt"),"w",encoding="utf-8") as f:
    f.write(acl_text)
has_deny = ("DENY" in acl_text and "Authenticated Users" in acl_text)

# Child inheritance/propagation check
child = os.path.join(SRC_ROOT,"SWNF")
raw_child = subprocess.run(["icacls.exe", child], capture_output=True)
try: child_text=raw_child.stdout.decode("mbcs",errors="replace")
except Exception: child_text=raw_child.stdout.decode("utf-8",errors="replace")
child_inherits_deny = ("DENY" in child_text and "Authenticated Users" in child_text)

# Non-destructive write probe via CreateFileW(OPEN_EXISTING, GENERIC_WRITE).
GENERIC_WRITE=0x40000000; OPEN_EXISTING=3; FILE_FLAG_BACKUP_SEMANTICS=0x02000000
k32=ctypes.WinDLL("kernel32",use_last_error=True)
k32.CreateFileW.restype=wt.HANDLE
k32.CreateFileW.argtypes=[wt.LPCWSTR,wt.DWORD,wt.DWORD,wt.LPVOID,wt.DWORD,wt.DWORD,wt.HANDLE]
INVALID=wt.HANDLE(-1).value
manifest=json.load(open(os.path.join(V1ROOT,"source-archive","SOURCE-ARCHIVE-MANIFEST.json"),encoding="utf-8"))
sample_file=os.path.join(r"C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\資料庫", manifest["files"][0]["path"])
probes=[]
for label,p,flags in [("SOURCE_ROOT_DIR",SRC_ROOT,FILE_FLAG_BACKUP_SEMANTICS),("SAMPLE_FILE",sample_file,0)]:
    h=k32.CreateFileW(p,GENERIC_WRITE,0x3,None,OPEN_EXISTING,flags,None)
    err=ctypes.get_last_error() if h==INVALID else 0
    if h!=INVALID and h is not None:
        k32.CloseHandle(h)
    probes.append({"label":label,"path":p,"opened_for_write":h!=INVALID and h is not None,
                   "last_error":err,"write_denied":(h==INVALID or h is None) and err==5})

# Rehash source tree after ACL to prove no content mutation.
th=hashlib.sha256(); mism=0; bytes_total=0
for x in manifest["files"]:
    p=os.path.join(r"C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\資料庫",x["path"])
    try: got=sha_file(p)
    except OSError: got=None
    if got!=x["sha256"]: mism+=1
    th.update(f"{x['item_id']}\t{x['path']}\t{got}\t{x['bytes']}\n".encode())
    bytes_total += x["bytes"]
tree_digest="sha256:"+th.hexdigest()

out={
    "schema":"SWNF-T3-V11-SOURCE-ACL/1","claim_ceiling":"TEST_ENV_ONLY",
    "generated_at_utc":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),
    "source_root":SRC_ROOT,
    "acl_method":"PowerShell/.NET FileSystemAccessRule: Deny S-1-5-11 WriteData+AppendData+WriteExtendedAttributes+WriteAttributes+Delete+DeleteSubdirectoriesAndFiles, ContainerInherit+ObjectInherit (read retained)",
    "acl_after_contains_deny":has_deny,
    "child_inherits_deny":child_inherits_deny,
    "write_probes":probes,
    "write_denied_all":all(p["write_denied"] for p in probes),
    "source_files_rehashed":len(manifest["files"]),
    "source_hash_mismatches":mism,
    "bytes_total":bytes_total,
    "tree_digest_expected":manifest["tree_digest"],
    "tree_digest_recomputed":tree_digest,
    "source_mutated":mism!=0,
    "off_disk_second_copy":{
        "decision":"NOT_DONE_EXPLICIT_TRADEOFF",
        "reason":"無已授權的異碟可寫根；寫入 D:/G: 會越出本票 workspace 邊界並新增 custody 面；依 Owner 指示不做則以殘餘四欄位續列，不宣稱封存完備。",
        "residual_id":"R-T3-05B",
        "impact_ceiling":"5,985 files / 933 dirs / 757,694,770 bytes；單碟受損時無異地副本",
        "trigger":"Owner 提供授權異碟目標或單碟故障/遷移前",
        "owner_ticket":"T3V11-SEAL-OFFDISK-01",
        "compensation":"源礦已做 ACL Write/Delete Deny＋逐檔 sha256＋tree_digest；v1.1 本地 bare 封存讀回列為第二席過門後執行（PENDING，不在本檔宣稱完成）；不含異碟冗餘",
    },
}
out["ok"]=bool(has_deny and child_inherits_deny and out["write_denied_all"] and mism==0 and tree_digest==manifest["tree_digest"])
with open(os.path.join(ROOT,"evidence","source-acl.json"),"w",encoding="utf-8") as f:
    json.dump(out,f,ensure_ascii=False,indent=2)
print(json.dumps({k:out[k] for k in ["acl_after_contains_deny","child_inherits_deny","write_denied_all","source_hash_mismatches","tree_digest_recomputed","ok"]},ensure_ascii=False,indent=2))
