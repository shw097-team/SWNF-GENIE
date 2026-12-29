import os, json, hashlib, sqlite3, csv, time
from datetime import datetime, timezone

ROOT = r"C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\SWNF_Workspace\TRACK3-BASELINE-V1.1-2026-12-28"
VBASE = r"C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\SWNF_Workspace\TRACK3-EXTRACTION-BASELINE-2026-12-28"
VB1 = os.path.join(VBASE, "baseline-v1")
SRC = r"C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\資料庫"
EXPECT_PACK = "sha256:739405603b835538a87647b9bafab5b027e8522b59e428a4de769189879a12f5"
EXPECT_TREE = "sha256:9d5201473d62d5a556c7d5fe83b93d709e0b18437af8dd19203746febeec5adb"

def sha256_file(p):
    if os.name == "nt":
        p = "\\\\?\\" + os.path.abspath(p)
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1024 * 1024), b""):
            h.update(b)
    return h.hexdigest()

t0 = time.time()
manifest = json.load(open(os.path.join(VB1, "BASELINE-MANIFEST.json"), encoding="utf-8"))
packed = []
for name in sorted(os.listdir(VB1), key=str.casefold):
    p = os.path.join(VB1, name)
    if os.path.isfile(p) and name not in ("BASELINE-MANIFEST.json", "PACK-DIGEST.json"):
        packed.append((name, sha256_file(p), os.path.getsize(p)))
ph = hashlib.sha256()
for name, h, n in packed:
    ph.update(f"{name}\t{h}\t{n}\n".encode("utf-8"))
pack_digest = "sha256:" + ph.hexdigest()
manifest_files = {x["path"]: x for x in manifest["files"]}
file_checks = []
for name, h, n in packed:
    exp = manifest_files.get(name, {})
    file_checks.append({"path": name, "ok": exp.get("sha256") == h and int(exp.get("bytes", -1)) == n,
                        "sha256": h, "bytes": n})
manifest_sha = sha256_file(os.path.join(VB1, "BASELINE-MANIFEST.json"))
pack_file = json.load(open(os.path.join(VB1, "PACK-DIGEST.json"), encoding="utf-8"))

# Pins (all main + extra)
pins_doc = json.load(open(os.path.join(VBASE, "state", "pins.json"), encoding="utf-8"))
pin_checks = []
for k, v in pins_doc.get("pins", {}).items():
    p = v["path"]
    ok = os.path.isfile(p) and sha256_file(p) == v["sha256"]
    pin_checks.append({"key": k, "path": p, "ok": ok})
for k, v in pins_doc.get("extra_pins", {}).items():
    p = v["path"]
    ok = os.path.isfile(p) and sha256_file(p) == v["sha256"]
    pin_checks.append({"key": k, "path": p, "ok": ok})

# Registry counts
reg_path = os.path.join(VB1, "registry-v1.tsv")
reg_rows = 0
reg_disp = {}
reg_kind = {"file": 0, "dir": 0}
with open(reg_path, encoding="utf-8-sig", newline="") as f:
    rd = csv.DictReader(f, delimiter="\t")
    for r in rd:
        reg_rows += 1
        d = r.get("final_disposition") or r.get("registry_disposition")
        reg_disp[d] = reg_disp.get(d, 0) + 1
        reg_kind[r.get("kind", "")] = reg_kind.get(r.get("kind", ""), 0) + 1

db = os.path.join(VB1, "concepts-v1.sqlite")
con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
concept_rows = con.execute("select count(*) from concepts").fetchone()[0]
concept_disp = dict(con.execute("select disposition, count(*) from concepts group by 1").fetchall())
con.close()

# Source full rehash, derive expected item_id/path/bytes from archive manifest
src_manifest = json.load(open(os.path.join(VBASE, "source-archive", "SOURCE-ARCHIVE-MANIFEST.json"), encoding="utf-8"))
th = hashlib.sha256()
mismatch = []
total_bytes = 0
for i, x in enumerate(src_manifest["files"]):
    p = os.path.join(SRC, x["path"])
    try:
        got = sha256_file(p)
    except OSError:
        got = None
    if got != x["sha256"]:
        mismatch.append({"path": x["path"], "expected": x["sha256"], "got": got})
    th.update(f"{x['item_id']}\t{x['path']}\t{got}\t{x['bytes']}\n".encode("utf-8"))
    total_bytes += x["bytes"]
tree_digest = "sha256:" + th.hexdigest()
dir_manifest = json.load(open(os.path.join(VB1, "denominator-freeze-v1.json"), encoding="utf-8"))
dirs_exist = None
try:
    with open(os.path.join(VBASE, "source-archive", "SOURCE-ARCHIVE-MANIFEST.json"), encoding="utf-8") as f:
        sm = json.load(f)
    dirs_exist = sm.get("dirs_exist")
except Exception:
    pass

out = {
    "schema": "SWNF-T3-V11-V1-INTEGRITY/1",
    "claim_ceiling": "TEST_ENV_ONLY",
    "generated_at_utc": datetime.now(timezone.utc).isoformat(),
    "wall_seconds": round(time.time() - t0, 3),
    "role": "THIS_SESSION_IS_V1_INDEPENDENT_CHECKER_AND_V11_MAKER",
    "v1_session_separate": True,
    "baseline_version": manifest.get("baseline_version"),
    "baseline_status": manifest.get("status"),
    "expected_pack_digest": EXPECT_PACK,
    "recomputed_pack_digest": pack_digest,
    "pack_digest_ok": pack_digest == EXPECT_PACK and pack_file.get("pack_digest") == EXPECT_PACK,
    "manifest_sha256": manifest_sha,
    "manifest_sha256_matches_pack_record": manifest_sha == pack_file.get("manifest_sha256"),
    "file_count": len(packed),
    "file_checks_all_ok": all(x["ok"] for x in file_checks) and len(packed) == 16,
    "files": file_checks,
    "pins_checked": len(pin_checks),
    "pins_all_ok": all(x["ok"] for x in pin_checks),
    "pin_failures": [x for x in pin_checks if not x["ok"]],
    "registry_rows": reg_rows,
    "registry_kinds": reg_kind,
    "registry_disposition_counts": reg_disp,
    "concept_rows": concept_rows,
    "concept_disposition_counts": concept_disp,
    "source_files_rehashed": len(src_manifest["files"]),
    "source_hash_mismatches": mismatch,
    "source_mismatch_count": len(mismatch),
    "source_bytes_total": total_bytes,
    "source_tree_digest_expected": EXPECT_TREE,
    "source_tree_digest_recomputed": tree_digest,
    "source_tree_digest_ok": tree_digest == EXPECT_TREE,
    "source_dirs_count": src_manifest.get("dirs_count"),
    "source_dirs_exist_claim": dirs_exist,
    "v1_bytes_modified_by_this_run": False,
    "source_mutated_by_this_run": False,
}
out["ok"] = all([
    out["pack_digest_ok"], out["manifest_sha256_matches_pack_record"], out["file_checks_all_ok"],
    out["pins_all_ok"], out["registry_rows"] == 6918, out["concept_rows"] == 173554,
    out["source_mismatch_count"] == 0, out["source_tree_digest_ok"],
])
with open(os.path.join(ROOT, "evidence", "v1-integrity.json"), "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=2)
with open(os.path.join(ROOT, "state", "start.json"), "w", encoding="utf-8") as f:
    json.dump({
        "schema": "SWNF-T3-V11-START/1",
        "started_at_local_approx": "2026-12-28T23:44:15+08:00",
        "claim_ceiling": "TEST_ENV_ONLY",
        "goal_id": "G-SWNF-T3-BASELINE-V1.1-2026-12-28",
        "plan_id": "P-T3-BASELINE-V1.1-R1",
        "role": "v1 checker + v1.1 maker; second-seat checker separate",
    }, f, ensure_ascii=False, indent=2)
print(json.dumps({k: out[k] for k in ["ok","recomputed_pack_digest","file_count","pins_checked","pins_all_ok","registry_rows","concept_rows","source_mismatch_count","source_tree_digest_ok","wall_seconds"]}, ensure_ascii=False))
