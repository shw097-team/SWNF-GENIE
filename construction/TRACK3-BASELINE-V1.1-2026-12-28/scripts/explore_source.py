import csv, os, re, json, hashlib, collections
ROOT = r"C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\SWNF_Workspace\TRACK3-BASELINE-V1.1-2026-12-28"
V1 = r"C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\SWNF_Workspace\TRACK3-EXTRACTION-BASELINE-2026-12-28\baseline-v1"
SRC = r"C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\資料庫"
reg = list(csv.DictReader(open(os.path.join(V1,"registry-v1.tsv"),encoding="utf-8-sig",newline=""),delimiter="\t"))
can = [r for r in reg if r["kind"]=="file" and r["dedup_role"]=="CANONICAL" and r.get("extension","").lower() in {".md",".txt"}]
terms = ["勢場","位勢","勢能","梯度","吸引子","地形","動能","衰減","synaptic","attractor","gradient","potential","energy","landscape","ΔSynergy","扣分","閘門"]
hits = collections.Counter(); samples=[]
final_pat = re.compile(r"(Owner\s*更正|撤回|超[s]?sed|取代|不採用|拒絕|延後|唯一口徑|定案|裁決|凍結)")
fin_count=0
for r in can:
    p=os.path.join(SRC,r["path"])
    lp="\\\\?\\"+os.path.abspath(p)
    try:
        txt=open(lp,encoding="utf-8",errors="ignore").read()
    except Exception:
        continue
    lines=txt.splitlines()
    for i,line in enumerate(lines,1):
        low=line.lower()
        for t in terms:
            if t.lower() in low:
                hits[t]+=1
                if len(samples)<60 and ("梯度" in line or "吸引子" in line or "勢場" in line or "synaptic" in low or "attractor" in low):
                    samples.append({"path":r["path"],"line":i,"term":t,"text":line[:300]})
        if len(line)>20 and final_pat.search(line):
            fin_count+=1
print("CAN",len(can),"TERM_HITS",dict(hits),"FIN_COUNT",fin_count)
for s in samples[:30]: print(json.dumps(s,ensure_ascii=False))
