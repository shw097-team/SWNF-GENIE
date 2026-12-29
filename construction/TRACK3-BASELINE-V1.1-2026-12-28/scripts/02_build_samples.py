import os, sqlite3, json, csv, hashlib, random, collections

ROOT = r"C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\SWNF_Workspace\TRACK3-BASELINE-V1.1-2026-12-28"
V1 = r"C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\SWNF_Workspace\TRACK3-EXTRACTION-BASELINE-2026-12-28\baseline-v1"
DB = os.path.join(V1, "concepts-v1.sqlite")
SEED = "SWNF-T3-V11-BLIND-2026-12-28|sha256:739405603b835538a87647b9bafab5b027e8522b59e428a4de769189879a12f5"

con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
con.row_factory = sqlite3.Row

def rowdict(r):
    d = dict(r)
    try:
        loc = json.loads(d.get("locators") or "[]")
    except Exception:
        loc = []
    d["snippet"] = loc[0].get("snippet", "") if loc and isinstance(loc[0], dict) else ""
    return d

all_rows = [rowdict(r) for r in con.execute("select * from concepts")]
adopted = [r for r in all_rows if r["disposition"] in ("ADOPT_UPGRADED", "CONFLICT_RESOLVED")]
core = [r for r in adopted if r["adopt_rule"] == "CORE_LEXICON"]
winners = [r for r in adopted if r["disposition"] == "CONFLICT_RESOLVED"]
special_ids = {r["concept_id"] for r in core + winners}
others = [r for r in adopted if r["concept_id"] not in special_ids]

def hkey(r):
    return hashlib.sha256((SEED + "|" + r["concept_id"]).encode("utf-8")).hexdigest()

# 200 stratified from other ADOPT_UPGRADED by concept_type (largest remainder)
target_n = 200
by_type = collections.defaultdict(list)
for r in others:
    by_type[r["concept_type"]].append(r)
for v in by_type.values():
    v.sort(key=hkey)
alloc = {}
remaining = target_n
fracs = []
for t, rows in sorted(by_type.items()):
    q = target_n * len(rows) / len(others)
    base = min(len(rows), int(q))
    alloc[t] = base
    remaining -= base
    fracs.append((q - base, t))
fracs.sort(reverse=True)
for _, t in fracs[:remaining]:
    if alloc[t] < len(by_type[t]):
        alloc[t] += 1
strat = []
for t, rows in sorted(by_type.items()):
    strat.extend(rows[:alloc[t]])

sample_adopt = core + winners + strat
# anonymized deterministic order, no v1 disposition label
random.Random(20261228).shuffle(sample_adopt)
fields = ["sample_id","concept_id","canonical_name","concept_type","namespace","consumer_refs",
          "definition","snippet","primary_item_id","primary_path","primary_line","primary_sha256"]
with open(os.path.join(ROOT, "state", "blind-adopt-sample.tsv"), "w", encoding="utf-8", newline="") as f:
    w = csv.DictWriter(f, fieldnames=fields, delimiter="\t", extrasaction="ignore")
    w.writeheader()
    for i, r in enumerate(sample_adopt, 1):
        r["sample_id"] = f"BA-{i:04d}"
        w.writerow(r)
special_sample = [r for r in sample_adopt if r["concept_id"] in special_ids]
strat_sample = [r for r in sample_adopt if r["concept_id"] not in special_ids]
for fname, rows in [("blind-adopt-core-winners.tsv", special_sample), ("blind-adopt-stratified.tsv", strat_sample)]:
    with open(os.path.join(ROOT, "state", fname), "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, delimiter="\t", extrasaction="ignore")
        w.writeheader()
        for i, r in enumerate(rows, 1):
            rr = dict(r); rr["sample_id"] = f"{'BC' if fname.endswith('core-winners.tsv') else 'BS'}-{i:04d}"
            w.writerow(rr)

# PROVENANCE_ONLY false-negative sample: 120, enriched non-TERM + high-occ TERM + random
prov = [r for r in all_rows if r["disposition"] == "PROVENANCE_ONLY"]
nonterm = [r for r in prov if r["concept_type"] != "TERM"]
term = [r for r in prov if r["concept_type"] == "TERM"]
for v in (nonterm, term):
    v.sort(key=hkey)
# 48 non-TERM stratified by type
by_pt = collections.defaultdict(list)
for r in nonterm:
    by_pt[r["concept_type"]].append(r)
prov_sample = []
for t, rows in sorted(by_pt.items()):
    take = max(1, round(48 * len(rows) / max(1, len(nonterm))))
    prov_sample.extend(rows[:take])
prov_sample = prov_sample[:48]
# 36 high-occurrence TERM + 36 hash-random TERM
term_hi = sorted(term, key=lambda r: (-int(r["occurrence_count"] or 0), hkey(r)))
term_rand = sorted(term, key=hkey)
seen = {r["concept_id"] for r in prov_sample}
for r in term_hi + term_rand:
    if len(prov_sample) >= 120:
        break
    if r["concept_id"] not in seen:
        prov_sample.append(r); seen.add(r["concept_id"])
random.Random(20261229).shuffle(prov_sample)
with open(os.path.join(ROOT, "state", "blind-provenance-sample.tsv"), "w", encoding="utf-8", newline="") as f:
    w = csv.DictWriter(f, fieldnames=fields, delimiter="\t", extrasaction="ignore")
    w.writeheader()
    for i, r in enumerate(prov_sample, 1):
        r["sample_id"] = f"BP-{i:04d}"
        w.writerow(r)

# File disposition stratified sample 120: 24 per final disposition
reg_path = os.path.join(V1, "registry-v1.tsv")
reg = [r for r in csv.DictReader(open(reg_path, encoding="utf-8-sig", newline=""), delimiter="\t") if r.get("kind") == "file"]
by_disp = collections.defaultdict(list)
for r in reg:
    by_disp[r["final_disposition"]].append(r)
file_sample = []
for disp, rows in sorted(by_disp.items()):
    rows.sort(key=lambda r: hashlib.sha256((SEED + "|FILE|" + r["item_id"]).encode()).hexdigest())
    for r in rows[:24]:
        r = dict(r); r["sample_stratum"] = disp; file_sample.append(r)
with open(os.path.join(ROOT, "state", "file-disposition-sample.tsv"), "w", encoding="utf-8", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(file_sample[0].keys()), delimiter="\t", extrasaction="ignore")
    w.writeheader(); w.writerows(file_sample)

summary = {
    "seed": SEED,
    "adoption_population": {"total": len(adopted), "core_lexicon": len(core), "conflict_winners": len(winners),
                            "other_adopt_upgraded": len(others)},
    "adoption_sample": {"n": len(sample_adopt), "core_full": len(core), "winners_full": len(winners),
                        "stratified_other_n": len(strat), "other_alloc_by_type": alloc},
    "provenance_false_negative_sample": {"n": len(prov_sample), "population": len(prov)},
    "file_disposition_sample": {"n": len(file_sample), "by_stratum": {k: min(24, len(v)) for k, v in sorted(by_disp.items())}},
}
with open(os.path.join(ROOT, "state", "sample-manifest.json"), "w", encoding="utf-8") as f:
    json.dump(summary, f, ensure_ascii=False, indent=2)
print(json.dumps(summary, ensure_ascii=False))
