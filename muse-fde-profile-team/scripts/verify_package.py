#!/usr/bin/env python3
"""唯讀驗包（卡M-22）：manifest hash 差集、結構表全集差集、席位/模板/
信封 E01-E20、個人真值掃描（含 collected 全檔）。
只讀不寫、無網路。用法: python3 verify_package.py [包根目錄]
[--personal-literals 檔]（姓名等真值字面由核銷席在包外供給，不落包；
未帶參數輸出 literals=0，姓名面未掃明標）[--no-host-fallback]
（乾淨解壓驗包必帶：collected 缺件不靠宿主正本補位，卡M-27）。
exit 0=PASS, 1=FAIL（只擋匯出宣稱不擋使用）, 2=輸入錯誤。
掃描樣式集版號 PATTERN_SET_VERSION；「零命中」只在掃描面全集等於
包內容全集時成立，輸出明標掃描檔數與樣式集版號。排除清單：無
（manifest.yaml 本體亦掃；__pycache__ 非包內容，出現即 extra 點名）。
宿主相對指針（~/…）是結構指針非家目錄真值，不掃；絕對家目錄路徑掃。
"""
import hashlib
import pathlib
import re
import sys

PATTERN_SET_VERSION = "2.0"
args = [a for a in sys.argv[1:] if not a.startswith("--")]
literals = []
if "--personal-literals" in sys.argv:
    lf = pathlib.Path(sys.argv[sys.argv.index("--personal-literals") + 1])
    literals = [l.strip() for l in lf.read_text(encoding="utf-8").splitlines()
                if l.strip()]
root = pathlib.Path(args[0] if args else
                    pathlib.Path(__file__).resolve().parent.parent)
manifest = root / "manifest.yaml"
if not manifest.is_file():
    print("FAIL manifest.yaml missing")
    sys.exit(2)
text = manifest.read_text(encoding="utf-8")
entries = re.findall(r"- path: (.+)\n  export_path: (.+)\n"
                     r"  sha256: ([0-9a-f]{64})\n  bytes: (\d+)", text)
if not entries:
    print("FAIL manifest no entries")
    sys.exit(2)
fails, seen = [], set()
for path, export_path, sha, nbytes in entries:
    rel = export_path if export_path != "-" else path
    seen.add(rel)
    f = root / rel
    if not f.is_file():
        src = pathlib.Path(path.replace("~/", str(pathlib.Path.home()) + "/"))
        if export_path != "-" and src.is_file() \
                and "--no-host-fallback" not in sys.argv:
            f = src
        else:
            fails.append(f"missing {rel}")
            continue
    data = f.read_bytes()
    if hashlib.sha256(data).hexdigest() != sha or len(data) != int(nbytes):
        fails.append(f"hash/bytes mismatch {rel}:指紋不符擋匯出宣稱")
# 指紋綁 entries hash 集
m = re.search(r"^entries_hash: ([0-9a-f]{64})", text, re.M)
computed = hashlib.sha256("\n".join(
    f"{e[1] if e[1] != '-' else e[0]}:{e[2]}" for e in entries
).encode()).hexdigest()
if not m:
    fails.append("manifest missing entries_hash（指紋未綁內容）")
elif m.group(1) != computed:
    fails.append("entries_hash mismatch:指紋不符擋匯出宣稱")
# 結構表全集差集：包目錄實檔 vs manifest 登記（collected 為匯出快照面）
extra = []
for f in root.rglob("*"):
    if f.is_file():
        rel = str(f.relative_to(root))
        if rel not in seen and rel != "manifest.yaml":
            extra.append(rel)
if extra:
    fails.append("extra files not in manifest: " + ",".join(sorted(extra)))
seats = sorted((root / "seats").glob("*.md"))
if len(seats) != 6:
    fails.append(f"seats count {len(seats)} != 6")
anchors = []
for s in seats:
    t = s.read_text(encoding="utf-8")
    for field in ["席名", "一句職責", "輸入正本", "產物錨", "停點",
                  "不做清單", "歸責行", "檢視錨", "專屬產物錨", "專屬停點"]:
        if field not in t:
            fails.append(f"{s.name} missing field {field}")
    mm = re.search(r"專屬產物錨：(.+)", t)
    anchors.append(mm.group(1).strip() if mm else "")
if len(set(anchors)) != len(anchors):
    fails.append("seats 專屬產物錨重複（六席同文複製）")
templates = sorted((root / "templates").glob("*.md"))
if len(templates) != 7:
    fails.append(f"templates count {len(templates)} != 7")
env = root / "templates/信封E01-E20.md"
if env.is_file():
    t = env.read_text(encoding="utf-8")
    for i in range(1, 21):
        if f"E{i:02d}" not in t:
            fails.append(f"envelope missing E{i:02d}")
else:
    fails.append("envelope templates/信封E01-E20.md missing")
# 個人真值掃描：全檔含 collected，樣式擴族
tz = r"(?:Asia|America|Europe|Africa|Australia|Pacific|Atlantic|Indian)/[A-Z][A-Za-z_]+(?:/[A-Z][A-Za-z_]+)?"
patterns = [
    ("email", r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
    ("token", r"(?i)(api[_-]?key|secret|token|password)\s*[:=]\s*[A-Za-z0-9_\-]{16,}"),
    ("uuid", r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b"),
    ("chat_id", r"\bchat[ _][0-9a-f]{8}\b"),
    ("timezone_default", tz),
    ("home_path", r"/home/[a-z][a-z0-9_-]*/|C:\\\\Users\\\\(?!<user>)[^\\\\\s]+\\\\"),
]
all_files = [f for f in root.rglob("*") if f.is_file()]
# 未匯出狀態：collected 正本在宿主路徑，一併納入掃描面
scan_files = list(all_files)
for path, export_path, sha, nbytes in entries:
    if export_path != "-" and not (root / export_path).is_file() \
            and "--no-host-fallback" not in sys.argv:
        src = pathlib.Path(path.replace("~/", str(pathlib.Path.home()) + "/"))
        if src.is_file():
            scan_files.append(src)
scanned = 0
for f in scan_files:  # 全檔掃描，副檔名白名單已除（卡M-27，.tsv 不漏）
    scanned += 1
    t = f.read_text(encoding="utf-8", errors="ignore")
    label = str(f.relative_to(root)) if str(f).startswith(str(root)) else str(f)
    for name, pat in patterns:
        if re.search(pat, t):
            fails.append(f"personal-value[{name}] in {label}")
    for lit in literals:
        if lit in t:
            fails.append(f"personal-value[literal] in {label}")
if fails:
    print("FAIL（擋匯出宣稱，不擋使用）")
    [print(" -", x) for x in fails]
    sys.exit(1)
print(f"PASS entries={len(entries)} zip_files={len(entries) + 1} "
      f"(entries+manifest) seats=6 templates=7 envelope=E01-E20 "
      f"personal_scan=clean scanned_files={scanned}/{len(scan_files)} "
      f"literals={len(literals)} "
      f"pattern_set={PATTERN_SET_VERSION} label=FORMAT_PASS_ONLY")
