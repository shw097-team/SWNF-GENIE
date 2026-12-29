import sqlite3, os, csv
V1 = r"C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\SWNF_Workspace\TRACK3-EXTRACTION-BASELINE-2026-12-28\baseline-v1"
DB = os.path.join(V1, "concepts-v1.sqlite")
con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
con.row_factory = sqlite3.Row
rows = con.execute("""select concept_id, canonical_name, concept_type, namespace, disposition, adopt_rule,
consumer_refs, consumer_refs, primary_item_id, primary_path, primary_line, definition, semantic_diff,
occurrence_count, file_count, closed_loop_path, conflict_id
from concepts where disposition in ('ADOPT_UPGRADED','CONFLICT_RESOLVED')
order by disposition, adopt_rule, canonical_name""").fetchall()
for r in rows:
    print("\t".join(str(r[k]).replace("\t"," ").replace("\n"," ")[:180] for k in
        ["concept_id","canonical_name","disposition","adopt_rule","concept_type","namespace","consumer_refs","occurrence_count","primary_item_id","definition"]))
