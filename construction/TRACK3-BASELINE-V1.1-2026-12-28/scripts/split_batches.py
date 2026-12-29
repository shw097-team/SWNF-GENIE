import csv, os, math
ROOT = r"C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\SWNF_Workspace\TRACK3-BASELINE-V1.1-2026-12-28"
src = os.path.join(ROOT, "state", "adopted-v1-inspect.tsv")
out = os.path.join(ROOT, "state", "review-batches")
os.makedirs(out, exist_ok=True)
cols = ["concept_id","canonical_name","disposition","adopt_rule","concept_type","namespace","consumer_refs","occurrence_count","primary_item_id","definition"]
rows = []
with open(src, encoding="utf-8-sig") as f:
    for line in f:
        if line.strip():
            rows.append(line.rstrip("\n"))
n = 6
size = math.ceil(len(rows)/n)
for i in range(n):
    chunk = rows[i*size:(i+1)*size]
    p = os.path.join(out, f"batch-{i+1}.tsv")
    with open(p, "w", encoding="utf-8", newline="") as f:
        f.write("\t".join(cols) + "\n")
        for r in chunk:
            f.write(r + "\n")
    print(p, len(chunk))
