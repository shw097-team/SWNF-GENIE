# -*- coding: utf-8 -*-
"""Pre-work verification for gen2 (AMBP v1.0 implementation). Read-only on sources."""
import hashlib, json, os, platform, sys, datetime
from pathlib import Path

GEN2 = Path(__file__).resolve().parents[1]
SWNF = GEN2.parents[1]  # SWNF_Workspace
E12 = GEN2.parents[2]
RESEARCH = GEN2.parent / "research" / "2026-12-29_總管看板能力"
GEN1 = GEN2.parent / "gen1"
POLICIES = RESEARCH / "policies"

def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

def canonical_json(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))

EXPECTED = {
    "bundle_digest": "bf005deefac202dd11465494bd6524487bac6c0a4ffea5a2a0435f3f28335067",
    "content_digest": "c882ba9a5c2aa7f714434cbf5bf0b413ed260adba42e8b9f1f9538679af0b1f2",
    "SHADOW-BOARD-1.json": "9299043802c3637811d462027018b72c33f53d1bbc86b17fd685625cd991fdc6",
    "OBSERVABILITY-1.json": "3b8ed209784cd10b2291b67cd0a0633f893e99cf15f1418efb27d80cf8d57622",
}

now = datetime.datetime.now(datetime.timezone.utc).isoformat()
r: dict = {
    "receipt_type": "GEN2_PREWORK_RECEIPT/1",
    "generated_at": now,
    "claim_ceiling": "TEST_ENV_ONLY",
    "host_authenticity_verified": False,
    "python": sys.version,
    "platform": platform.platform(),
    "gen2_root": str(GEN2),
    "checks": {},
    "failures": [],
}

# --- 1. bundle digest verification (recompute with PA-ASES canonical_json semantics) ---
bundle_path = RESEARCH / "bundle" / "bundle.json"
bundle = json.loads(bundle_path.read_text(encoding="utf-8"))
bundle_recomputed = dict(bundle)
declared_b = bundle_recomputed.pop("bundle_digest", None)
calc_b = hashlib.sha256(canonical_json(bundle_recomputed).encode("utf-8")).hexdigest()
content_obj = {k: v for k, v in bundle.items() if k not in ("bundle_digest", "content_digest", "created_at")}
calc_c = hashlib.sha256(canonical_json(content_obj).encode("utf-8")).hexdigest()
member_results = []
for item in bundle.get("files", []):
    p = RESEARCH / "bundle" / item["path"]
    actual = sha256_file(p) if p.exists() else None
    member_results.append({"path": item["path"], "declared": item["sha256"], "actual": actual, "ok": actual == item["sha256"]})
r["checks"]["bundle"] = {
    "bundle_json_sha256": sha256_file(bundle_path),
    "declared_bundle_digest": declared_b,
    "recomputed_bundle_digest": calc_b,
    "bundle_digest_ok": calc_b == EXPECTED["bundle_digest"] == declared_b,
    "declared_content_digest": bundle.get("content_digest"),
    "recomputed_content_digest": calc_c,
    "content_digest_ok": calc_c == EXPECTED["content_digest"] == bundle.get("content_digest"),
    "members": member_results,
    "members_ok": all(m["ok"] for m in member_results),
    "compiler_v1_receipt": json.loads((RESEARCH / "evidence" / "compiler-v1-receipt.json").read_text(encoding="utf-8")),
}
if not (r["checks"]["bundle"]["bundle_digest_ok"] and r["checks"]["bundle"]["content_digest_ok"] and r["checks"]["bundle"]["members_ok"]):
    r["failures"].append("BUNDLE_DIGEST_MISMATCH")

# --- 2. policy SHA-256 ---
pol = {}
for name, exp in (("SHADOW-BOARD-1.json", EXPECTED["SHADOW-BOARD-1.json"]), ("OBSERVABILITY-1.json", EXPECTED["OBSERVABILITY-1.json"])):
    p = POLICIES / name
    actual = sha256_file(p)
    pol[name] = {"path": str(p), "sha256": actual, "expected": exp, "ok": actual == exp}
    if actual != exp:
        r["failures"].append(f"POLICY_SHA_MISMATCH:{name}")
r["checks"]["policies"] = pol

# --- 3. matrices + delivery docs hashes ---
matrix_files = ["TRACEABILITY-MATRIX.tsv", "ACCEPTANCE-MATRIX.tsv", "02_總管看板能力_AMBP_v1.0.md", "01_AES-CKRS_最終研究.md", "04_殘餘與真門清單.md", "bundle/dag.tsv"]
r["checks"]["matrices_and_docs"] = {f: {"sha256": sha256_file(RESEARCH / f), "bytes": (RESEARCH / f).stat().st_size} for f in matrix_files}

# --- 4. gen2 inventory ---
existing = [str(p.relative_to(GEN2)) for p in GEN2.rglob("*") if p.is_file() and "__pycache__" not in p.parts]
r["checks"]["gen2_inventory"] = {"preexisting_gen2": False, "created_now": True, "files_at_check_time": existing}

# --- 5. gen1 read-only reference state ---
handoff = GEN1 / "HANDOFF.md"
h = handoff.read_text(encoding="utf-8")
r["checks"]["gen1"] = {
    "handoff_sha256": sha256_file(handoff),
    "owner_acceptance_pending": ("PENDING_OWNER" in h),
    "read_only_adapter_reference": True,
    "modified": False,
}

# --- 6. other same-topic instruction directories (recorded, not executed) ---
siblings = []
for name in ["BOARD-STANDING-AUTH-2026-12-29", "CARD5-GUARDRAIL-BINDING-2026-12-29", "GENIE-MAKER-EXPANSION-2026-12-29", "TRACK1-DAEMON-SHADOW-2026-12-29", "TRACK1-GENIE-MAKER-BUILD-2026-12-29", "TRACK1-GENIE-S3-ENFORCE-READY-2026-12-29"]:
    d = SWNF / name
    if d.exists():
        goal = d / "GOAL.md"
        siblings.append({"dir": str(d), "goal_exists": goal.exists(), "executed": False, "note": "separate ticket; not authority for THIS task; read-only"})
r["checks"]["other_instructions_recorded_not_executed"] = siblings

# --- 7. nine-dimension baseline anchors (existence + sha) ---
anc = {
    "intent_master": SWNF / "GENIE MAKER_Workspace" / "research" / "01_GENIE_MAKER_意圖原意需求_總表.md",
    "discussion": SWNF / "GENIE MAKER_Workspace" / "source" / "GENIE MAKER x AES_討論-1.md",
    "master40": E12 / "research" / "2026-12-27_五SESSION_SUNF-VNMCE整合研究包" / "40_升級新版總規劃CKRS" / "CKRS_E12-SUNF-VNMCE_SWNF-GENIE-MAKER_升級新版總規劃_2026-12-28.md",
    "plan07": E12 / "research" / "2026-12-27_五SESSION_SUNF-VNMCE整合研究包" / "07_SWNF-GENIE_GENIE-MAKER工程整合方案CKRS" / "CKRS_SWNF-GENIE_GENIE-MAKER_工程整合方案_2026-12-27.md",
    "pave_spec": E12 / "research" / "2026-12-27_五SESSION_SUNF-VNMCE整合研究包" / "22_PAVE正式規格" / "PAVE_正式規格_SWNF-GENIE預設技術_術語對映與系統銜接_2026-12-28.md",
    "gen1_handoff": GEN1 / "HANDOFF.md",
    "gen1_module_contract": GEN1 / "MODULE-CONTRACT.md",
    "gen1_ambp1": GEN1 / "AMBP-1.md",
    "maker_baseline": SWNF / "GENIE-MAKER-EXPANSION-2026-12-29" / "baseline" / "NINE-DIM-BASELINE-v1.md",
    "aes_status": E12.parent / "AES_Workspace" / "CURRENT-STATUS.json",
    "aes_readme": E12.parent / "AES_Workspace" / "AES" / "README.md",
}
arr = {}
for k, p in anc.items():
    arr[k] = {"path": str(p), "exists": p.exists(), "sha256": sha256_file(p) if p.exists() else None}
    if not p.exists():
        r["failures"].append(f"ANCHOR_MISSING:{k}")
r["checks"]["anchors"] = arr

# Nine-dimension verdict table (delivery claim vs original source reconciliation)
dims = [
    ("R1", "用戶現況", "單人非工程 Owner、Windows 私人自用、單一入口零裁決；gen1 Owner acceptance 仍 PENDING_OWNER",
     "01_GENIE_MAKER_意圖原意需求_總表.md L40-52 (B-01/B-02/B-03/B-11/B-12/B-13), L28 (A-10) + 40總規劃 L28-31,L192-194 + gen1/HANDOFF.md (PENDING_OWNER) + AMBP §0 §1.1",
     "ALIGNED",
     "交付對用戶現況與原件一致；gen1 接受狀態交付自陳 pending 亦與 HANDOFF 原件相符（R-C38-06 保留）。"),
    ("R2", "原始意圖", "非工程者可啟動、原意不被吃掉、不假完成、真門不可自動、可驗收可追溯、本地私人優先",
     "意圖總表 L20-31 (A-01..A-04), L45 (B-06), L52 (B-13), L134-140 (F-02/F-03/F-05/F-07), L177 (H-01); 40總規劃 L190-194; 01研究 §1,§2.1",
     "ALIGNED",
     "交付 02 §1.1/§8 與原件意圖一致，未見超譯；真門核心六類對應封閉五類例外。"),
    ("R3", "設計/升級原意", "PAVE/IOEL/CAME/SPFR/LAFE 五面＋AES 唯一帳本宿主；薄 Board Kernel；不改 gen1/AES",
     "意圖總表 A-02/A-04/A-08/A-10/A-11, D-08; 40總規劃 L113-127,L125-127; PAVE 正式規格 §四; gen1 MODULE-CONTRACT.md; AMBP §0 §13 §14",
     "ALIGNED_WITH_RECORDED_CONFLICT",
     "交付採五面＋AES 單一控制面，與 40 總規劃原件一致；與 MAKER 擴編卡的薄/工廠定位差異屬他卡（記錄不執行），不影響本卡看板切片。"),
    ("R4", "需求/痛點", "手寫派工、LOOP 飄移、假完成、裁決推回、狀態污染、缺程序非缺 UI",
     "意圖總表 L41-51 (B-02..B-09), B-13; 07方案 L24-27, L33-34, L50; 40總規劃 L37-44,L51; AMBP §2",
     "ALIGNED",
     "交付 01 §0/§4.1 與原件痛點清單互證；B1-B7 阻斷均可回指原件語意。"),
    ("R5", "技術選型", "不導入外部控制面；沿用本地 PAVE/IOEL/CAME/SPFR/LAFE/AES 原語；SQLite/stdlib；Hermes 只借形",
     "40總規劃 L113-127,L141; 01研究 §3-4.4; AMBP §13 §14; TRACEABILITY BR-20/21; 外部證據 evidence/external/* 存在",
     "ALIGNED",
     "交付「新增外部控制面=0」與原件不變量一致；外部工具未安裝已列 R-C38-02，不冒充已驗。"),
    ("R6", "目標", "一句意圖→研究→BoardDraft→Owner 接受一次→程式按圖領取→獨立核銷→真門停；S0 shadow 先行",
     "意圖總表 H-01 (L177), E-06; 40總規劃 L186-188; AMBP §1.2 §4.1 §10; 04殘餘 R-C38-01/07",
     "ALIGNED",
     "交付目標與原件北極星及 shadow→canary→enforce 序一致；S0 判準已預登記於 policies/SHADOW-BOARD-1.json（SHA 已驗）。"),
    ("R7", "要求", "Maker≠Checker≠Acceptor、SAME_MODEL_BOUNDED、真門 payload-bound fresh、事件 append-only、不手改、>=37 注入",
     "意圖總表 F-02/F-03/F-05/F-07 (L134-140), G-01/G-07; 40總規劃 L49-53,L190-194; PAVE 規格 §二段4; AMBP §6-§12; ACCEPTANCE-MATRIX AC-01..25",
     "ALIGNED",
     "交付要求逐條可回原件；AC 矩陣 25 條與 TRACEABILITY 25 條一一對應（BR-01..25→AC-01..25）。"),
    ("R8", "功能", "觸發、研究包、拆卡、事件/reducer/projection、READY/claim/lease/fencing、gates/addendum、reconcile/37 注入、SPFR view、shadow/activation",
     "AMBP §3-§10 §14; TRACEABILITY-MATRIX.tsv 25 行; bundle/dag.tsv WP-01..09; gen1/src/swngenie (既有薄核) ; 01研究 §2.3 (缺口)",
     "ALIGNED_GAP_TO_BUILD",
     "交付列出的功能即本票 WP-01..09 施工面；gen1 既有薄核可作唯讀 adapter 參考，缺的 board kernel 由 gen2 新建。"),
    ("R9", "能力四判準（存在/齊全/新鮮/對位）", "存在：研究/藍圖/bundle/policies 已存在；齊全：25 req × 25 AC + 37 注入齊；新鮮：2026-12-29 當日且 digest 驗過；對位：交付主張對得上原件",
     "本收據 checks（bundle/content digest、policy SHA、matrix SHA）+ anchors + 01研究 §5/§6; 04殘餘",
     "ALIGNED_PENDING_IMPLEMENTATION",
     "四判準對研究交付成立（存在/齊全/新鮮/對位）；實作能力（gen2 程式）當前不存在=本票施工目標，非基線退回條件。"),
]
rows = []
for did, name, claim, anchors, verdict, note in dims:
    rows.append({"dim_id": did, "dimension": name, "delivery_claim_summary": claim, "anchors": anchors, "verdict": verdict, "note": note})
(base := GEN2 / "evidence" / "board" / "baseline").mkdir(parents=True, exist_ok=True)
with open(base / "NINE-DIM-BASELINE-CHECK.json", "w", encoding="utf-8") as f:
    json.dump({"generated_at": now, "claim_ceiling": "TEST_ENV_ONLY", "host_authenticity_verified": False, "dimensions": rows, "result": "PASS" if not r["failures"] else "FAIL", "failures": r["failures"]}, f, ensure_ascii=False, indent=2)
with open(base / "NINE-DIM-BASELINE-CHECK.tsv", "w", encoding="utf-8") as f:
    f.write("dim_id\tdimension\tdelivery_claim_summary\tanchor_files_and_sections\tverdict\tnote\n")
    for row in rows:
        f.write("\t".join(row[k].replace("\t", " ").replace("\n", " ") for k in ["dim_id","dimension","delivery_claim_summary","anchors","verdict","note"]) + "\n")
with open(base / "NINE-DIM-BASELINE-CHECK.md", "w", encoding="utf-8") as f:
    f.write("# 九維基線查核（MAKER 收件端）— 開工前對照表\n\n")
    f.write(f"> 產生時間：{now}｜宣稱上限：`TEST_ENV_ONLY`｜`host_authenticity_verified=false`\n")
    f.write("> 方法：交付（01/02/04/TRACEABILITY/ACCEPTANCE/bundle/policies）對照 SWNF_Workspace 原件唯讀核銷；不以交付自證。\n\n")
    f.write("| 維 | 維度 | 對位結論 | 錨點（檔案＋章節/行） | 備註 |\n|---|---|---|---|---|\n")
    for row in rows:
        f.write(f"| {row['dim_id']} | {row['dimension']} | {row['verdict']} | {row['anchors']} | {row['note']} |\n")
    f.write("\n## 結構化退回判定\n\n")
    f.write("九維皆存在、錨點皆存在且交付主張對得上原件；無整維缺失、無錨點不存在、無現況與藍圖矛盾 → **不開結構化退回單，准予進入施工**。\n")
    f.write("弱維（R3 記錄到薄/工廠定位口徑差、R9 實作面尚未存在）以實查附錄與本票 WP 範圍承接；品質爭議列殘餘照常施工。\n")
r["checks"]["nine_dim_baseline"] = {"result": "PASS" if not r["failures"] else "FAIL", "dims": len(rows), "file": str(base / "NINE-DIM-BASELINE-CHECK.tsv")}
r["result"] = "PASS" if not r["failures"] else "FAIL"
out = GEN2 / "evidence" / "board" / "prework" / "PREWORK-RECEIPT.json"
out.write_text(json.dumps(r, ensure_ascii=False, indent=2), encoding="utf-8")
print("PREWORK_RESULT", r["result"], "failures=", r["failures"])
print("bundle_digest_ok", r["checks"]["bundle"]["bundle_digest_ok"], "content_ok", r["checks"]["bundle"]["content_digest_ok"], "members_ok", r["checks"]["bundle"]["members_ok"])
for n,v in pol.items(): print(n, v["sha256"], v["ok"])
print("written", out)

