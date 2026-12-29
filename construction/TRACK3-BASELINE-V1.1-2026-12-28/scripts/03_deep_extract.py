import os, csv, re, json, hashlib, time, collections

ROOT = r"C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\SWNF_Workspace\TRACK3-BASELINE-V1.1-2026-12-28"
V1 = r"C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\SWNF_Workspace\TRACK3-EXTRACTION-BASELINE-2026-12-28\baseline-v1"
SRC = r"C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\資料庫"
SEED = "SWNF-T3-V11-DEEP-2026-12-28"

def lp(p):
    return "\\\\?\\" + os.path.abspath(p) if os.name == "nt" else p

def read_text(p):
    try:
        return open(lp(p), encoding="utf-8", errors="ignore").read()
    except Exception:
        return ""

def h(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()
def hf(p):
    hh=hashlib.sha256()
    with open(lp(p),"rb") as f:
        for b in iter(lambda:f.read(1024*1024),b""):
            hh.update(b)
    return hh.hexdigest()

def date_from_path(path):
    m = re.search(r"(20\d\d[-_]\d\d[-_]\d\d)", path)
    return m.group(1).replace("_", "-") if m else ""

reg = list(csv.DictReader(open(os.path.join(V1, "registry-v1.tsv"), encoding="utf-8-sig", newline=""), delimiter="\t"))
canon_text = [r for r in reg if r["kind"] == "file" and r["dedup_role"] == "CANONICAL" and r.get("extension", "").lower() in {".md", ".txt"}]
near_dups = [r for r in reg if r["kind"] == "file" and r["dedup_role"] == "NEAR_DUP" and r.get("extension", "").lower() in {".md", ".txt"}]
item_map = {r["item_id"]: r for r in reg}

final_pat = re.compile(r"(Owner\s*更正|撤回|supersed|取代|不採用|拒絕|延後|唯一口徑|定案|裁決|凍結|凍結設計|現行口徑|最終|已決|推翻)")
norm_pat = re.compile(r"(不得|必須|禁止|硬門|必須附|不可|永不|只能|一律|必須先|唯一|supersede|supersession)")
disc_pat = re.compile(r"(Owner\s*更正|撤回|不採用|拒絕|延後|推翻|取代|supersede|唯一口徑|定案|裁決|最終口徑)")
polarity_neg = re.compile(r"(撤回|不採用|拒絕|延後|推翻|取代|砍出|砍掉|淘汰|禁止|不得|舊口徑|過時|錯誤)")
dyn_pat = re.compile(r"(勢場|勢能|位勢|梯度|吸引子|動態地形|價值地形|CostTerrain|ΔSynergy|Synaptic|Attractor|Gradient|Potential|衰減)", re.I)
conv_pat = re.compile(r"(閘門|扣分|扣點|扣減|權重|score\s+(?:treated|becomes|became)|score\s+直接|直接變\s*permission|permission/ACTIVE|penalty|deduct|gate)", re.I)
guard_pat = re.compile(r"(FAIL|禁止|不得|不可|拒絕|不准|永不|不是|\bNO\b|禁止直接|不得當)", re.I)

extract_rows = []
tier_counts = collections.Counter()
polarity_counts = collections.Counter()
scan_stats = {"canonical_files_scanned": 0, "near_dup_files_scanned": 0, "bytes_scanned": 0}

def emit(tier, r, lineno, quote, polarity):
    quote = re.sub(r"\s+", " ", quote).strip()
    if len(quote) > 420:
        quote = quote[:417] + "..."
    extract_rows.append({
        "extract_id": f"DEX-{len(extract_rows)+1:06d}",
        "tier": tier,
        "item_id": r["item_id"],
        "path": r["path"],
        "line": lineno,
        "quote": quote,
        "quote_sha256": h(quote),
        "polarity": polarity,
        "source_date_hint": date_from_path(r["path"]),
        "nav_concept_id": "",
    })
    tier_counts[tier] += 1
    polarity_counts[polarity] += 1

for r in canon_text:
    p = os.path.join(SRC, r["path"])
    txt = read_text(p)
    scan_stats["canonical_files_scanned"] += 1
    scan_stats["bytes_scanned"] += len(txt.encode("utf-8", errors="ignore"))
    is_disc = ("討論" in r["path"]) or ("討論" in os.path.basename(r["path"]))
    lines = txt.splitlines()
    for i, line in enumerate(lines, 1):
        s = line.strip()
        if len(s) < 24 or len(s) > 600:
            continue
        if is_disc:
            if disc_pat.search(s):
                pol = "OVERTURNED" if polarity_neg.search(s) else "FINALIZED"
                emit("DISCUSSION_FINAL_OR_OVERTURNED", r, i, s, pol)
        else:
            if final_pat.search(s):
                pol = "OVERTURNED" if polarity_neg.search(s) else "FINALIZED"
                emit("CANONICAL_DEEP_FINALIZATION", r, i, s, pol)
            elif norm_pat.search(s):
                emit("CANONICAL_DEEP_NORMATIVE", r, i, s, "NORMATIVE")

# Old versions: NEAR_DUP only; EXACT_DUP has zero semantic diff by definition.
for r in near_dups:
    canon_id = r.get("canonical_item_id") or ""
    cr = item_map.get(canon_id)
    if not cr:
        continue
    old_txt = read_text(os.path.join(SRC, r["path"]))
    new_txt = read_text(os.path.join(SRC, cr["path"]))
    scan_stats["near_dup_files_scanned"] += 1
    scan_stats["bytes_scanned"] += len(old_txt.encode("utf-8", errors="ignore"))
    newset = {re.sub(r"\s+", " ", x.strip()) for x in new_txt.splitlines() if x.strip()}
    for i, line in enumerate(old_txt.splitlines(), 1):
        s = re.sub(r"\s+", " ", line.strip())
        if 24 <= len(s) <= 600 and s not in newset and (final_pat.search(s) or norm_pat.search(s)):
            pol = "OVERTURNED" if polarity_neg.search(s) else "OLD_VERSION_DIFF"
            emit("OLD_SEMANTIC_DIFF", r, i, s, pol)

# Dynamics semantic scan on all canonical files
dy_rows = []
dyn_counts = collections.Counter()
for r in canon_text:
    txt = read_text(os.path.join(SRC, r["path"]))
    for i, line in enumerate(txt.splitlines(), 1):
        s = re.sub(r"\s+", " ", line.strip())
        if len(s) < 12 or len(s) > 600 or not dyn_pat.search(s):
            continue
        # skip URL-only lines / plain link refs unless they carry semantics
        if s.startswith("http") or ("http" in s and len(re.sub(r"https?://\S+", "", s)) < 15):
            continue
        if conv_pat.search(s):
            cls = "CONVERSION_GUARDRAIL" if guard_pat.search(s) else "SEMANTIC_CONVERSION_FLAGGED"
        else:
            cls = "SEMANTIC_PRESERVED"
        dyn_counts[cls] += 1
        if len(dy_rows) < 20000:
            dy_rows.append({
                "semantic_id": f"DYN-{len(dy_rows)+1:05d}",
                "item_id": r["item_id"], "path": r["path"], "line": i,
                "quote": s[:420], "quote_sha256": h(s[:420]), "classification": cls,
                "terms": sorted(set(m.group(0) for m in dyn_pat.finditer(s))),
                "source_date_hint": date_from_path(r["path"]),
                "nav_concept_id": "",
            })

with open(os.path.join(ROOT, "state", "deep-extraction.tsv"), "w", encoding="utf-8", newline="") as f:
    fields = ["extract_id","tier","item_id","path","line","quote","quote_sha256","polarity","source_date_hint","nav_concept_id"]
    w = csv.DictWriter(f, fieldnames=fields, delimiter="\t")
    w.writeheader(); w.writerows(extract_rows)
with open(os.path.join(ROOT, "state", "dynamics-semantics.tsv"), "w", encoding="utf-8", newline="") as f:
    fields = ["semantic_id","item_id","path","line","quote","quote_sha256","classification","terms","source_date_hint","nav_concept_id"]
    w = csv.DictWriter(f, fieldnames=fields, delimiter="\t")
    w.writeheader()
    for x in dy_rows:
        x = dict(x); x["terms"] = "|".join(x["terms"])
        w.writerow(x)

out = {
    "schema": "SWNF-T3-V11-DEEP-EXTRACTION/1",
    "claim_ceiling": "TEST_ENV_ONLY",
    "generated_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    "scope": {
        "depth_policy": "CANONICAL_DEEP / OLD_SEMANTIC_DIFF / DISCUSSION_FINAL_OR_OVERTURNED",
        "canonical_text_md_txt": len(canon_text),
        "near_dup_text_md_txt": len(near_dups),
        "exact_dup_policy": "ZERO_SEMANTIC_DIFF_BY_SHA256",
    },
    "scan_stats": scan_stats,
    "extracted_rows": len(extract_rows),
    "by_tier": dict(tier_counts),
    "by_polarity": dict(polarity_counts),
    "dynamics": {
        "rows": len(dy_rows),
        "counts": dict(dyn_counts),
        "preserve_rule": "gradient/attractor/field semantics preserved; gate/penalty conversion flagged; philosophical provenance carries zero engineering weight",
    },
    "outputs": {
        "deep_extraction": "state/deep-extraction.tsv",
        "deep_extraction_sha256": hf(os.path.join(ROOT, "state", "deep-extraction.tsv")),
        "dynamics_semantics": "state/dynamics-semantics.tsv",
        "dynamics_semantics_sha256": hf(os.path.join(ROOT, "state", "dynamics-semantics.tsv")),
        "hash_algorithm": "raw-file-bytes-sha256",
    },
    "note": "此檔是補提取與定案/被推翻對映；不是規格本體。工程基線引用仍以 concept_id＋locator＋version digest 為準。",
}
with open(os.path.join(ROOT, "evidence", "deep-extraction.json"), "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=2)
print(json.dumps({"scan_stats":scan_stats,"extracted_rows":len(extract_rows),"by_tier":dict(tier_counts),
                  "by_polarity":dict(polarity_counts),"dynamics":dict(dyn_counts)}, ensure_ascii=False))
