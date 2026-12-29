import sqlite3, json, csv, os, collections

V1 = r"C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\SWNF_Workspace\TRACK3-EXTRACTION-BASELINE-2026-12-28\baseline-v1"
DB = os.path.join(V1, "concepts-v1.sqlite")

con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
print("TABLES")
for row in con.execute("select name, sql from sqlite_master where type='table'"):
    print(row[0], row[1][:1000])
print("COUNTS")
for t in ["concepts"]:
    try:
        print(t, con.execute(f"select count(*) from {t}").fetchone()[0])
    except Exception as e:
        print(e)
print("INDEXES", con.execute("select name, sql from sqlite_master where type='index'").fetchall())
cols = [r[1] for r in con.execute("pragma table_info(concepts)").fetchall()]
print("COLS", cols)
for q in [
    "select disposition, count(*) from concepts group by 1 order by 2 desc",
    "select adopt_rule, count(*) from concepts where disposition in ('ADOPT_UPGRADED','CONFLICT_RESOLVED') group by 1 order by 2 desc",
    "select concept_type, count(*) from concepts where disposition in ('ADOPT_UPGRADED','CONFLICT_RESOLVED') group by 1 order by 2 desc",
    "select namespace, count(*) from concepts where disposition in ('ADOPT_UPGRADED','CONFLICT_RESOLVED') group by 1 order by 2 desc",
]:
    try:
        print("Q", q)
        print(con.execute(q).fetchall())
    except Exception as e:
        print("ERR", e)
print("ADOPTED SAMPLE")
for r in con.execute("select concept_id, canonical_name, concept_type, namespace, disposition, adopt_rule, consumer_refs, primary_item_id, primary_path, primary_line, primary_sha256, primary_snippet_sha256, definition from concepts where disposition in ('ADOPT_UPGRADED','CONFLICT_RESOLVED') order by canonical_name limit 40"):
    print(json.dumps(r, ensure_ascii=False))
print("CORE COUNT", con.execute("select count(*) from concepts where adopt_rule='CORE_LEXICON'").fetchone())
print("CORE DISPOSITIONS", con.execute("select disposition, count(*) from concepts where adopt_rule='CORE_LEXICON' group by 1").fetchall())
print("CORE NAMES", [r[0] for r in con.execute("select canonical_name from concepts where adopt_rule='CORE_LEXICON' order by canonical_name")])
print("LOSERS")
for r in con.execute("select concept_id, canonical_name, disposition, reason_code, superseded_by, definition from concepts where disposition='SUPERSEDED_BY' order by concept_id"):
    print(json.dumps(r, ensure_ascii=False)[:1200])
