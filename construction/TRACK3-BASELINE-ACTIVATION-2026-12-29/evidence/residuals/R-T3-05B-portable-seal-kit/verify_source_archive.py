import hashlib,json,sys
from pathlib import Path
manifest=json.load(open(Path(__file__).parent/'SOURCE-ARCHIVE-MANIFEST.json',encoding='utf-8'))
root=Path(sys.argv[1]) if len(sys.argv)>1 else None
if root is None: raise SystemExit('usage: verify_source_archive.py <offdisk_source_mine_root>')
bad=[]; n=0
for it in manifest.get('items', manifest.get('entries', [])):
    if not isinstance(it,dict) or it.get('kind')!='file': continue
    p=root/it.get('path','')
    if not p.exists(): bad.append(('missing',str(p))); continue
    h=hashlib.sha256(); f=open(p,'rb')
    for b in iter(lambda:f.read(1<<20),b''): h.update(b)
    f.close(); n+=1
    if h.hexdigest()!=it.get('sha256'): bad.append(('sha',str(p)))
print(json.dumps({'checked_files':n,'bad':bad[:20],'bad_count':len(bad),'ok':len(bad)==0}))
