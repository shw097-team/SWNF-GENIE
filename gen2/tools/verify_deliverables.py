# -*- coding: utf-8 -*-
"""Read-only final verification of the gen2 delivery, or write FINAL-VERIFICATION.json (--write)."""
from __future__ import annotations
import argparse, hashlib, json
from pathlib import Path

GEN2 = Path(__file__).resolve().parents[1]


def sha(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def verify() -> dict:
    errs = []
    checks = []
    mf = json.loads((GEN2 / "MANIFEST.json").read_text(encoding="utf-8"))
    listed = {e["path"]: e for e in mf["files"]}
    for relp, e in listed.items():
        p = GEN2 / relp
        if not p.exists():
            errs.append(f"missing {relp}"); continue
        if p.stat().st_size != e["bytes"]:
            errs.append(f"size mismatch {relp}")
        if sha(p) != e["sha256"]:
            errs.append(f"sha mismatch {relp}")
    disk = set()
    for p in GEN2.rglob("*"):
        if p.is_file() and "__pycache__" not in p.parts and ".pytest_cache" not in p.parts and p.suffix != ".pyc":
            if p.name in ("MANIFEST.json", "MANIFEST.sha256"):
                continue
            disk.add(str(p.relative_to(GEN2)).replace("\\", "/"))
    extra = sorted(disk - set(listed.keys()))
    if extra:
        errs.append(f"unlisted files: {extra[:5]}")
    if mf.get("manifest_digest") != hashlib.sha256(
            json.dumps(mf["files"], ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest():
        errs.append("manifest_digest mismatch")
    if (GEN2 / "MANIFEST.sha256").read_text(encoding="ascii").split()[0] != sha(GEN2 / "MANIFEST.json"):
        errs.append("MANIFEST.sha256 mismatch")
    checks.append({"id": "manifest_files", "ok": not errs, "count": len(listed)})

    own = json.loads((GEN2 / "evidence/board/manifest/OWNERSHIP-RECONCILIATION.json").read_text(encoding="utf-8"))
    if own.get("result") != "PASS":
        errs.append("ownership reconciliation result != PASS")
    for e in own["files"]:
        p = Path(e["path"])
        if not p.exists() or sha(p) != e["sha256"]:
            errs.append(f"ownership hash mismatch {e['role']}")
    checks.append({"id": "ownership_reconciliation", "ok": own.get("result") == "PASS", "entries": len(own["files"])})

    im = json.loads((GEN2 / "INTERFACE-MANIFEST.json").read_text(encoding="utf-8"))
    for relp, h in im["file_hashes"].items():
        if sha(GEN2 / relp) != h:
            errs.append(f"interface hash mismatch {relp}")
    exit_txt = (GEN2 / "EXIT-REPORT.md").read_text(encoding="utf-8")
    if sha(GEN2 / "INTERFACE-MANIFEST.json") not in exit_txt:
        errs.append("EXIT-REPORT interface manifest sha not current")
    checks.append({"id": "interface_manifest", "ok": True, "count": len(im["file_hashes"]),
                   "sha256": sha(GEN2 / "INTERFACE-MANIFEST.json")})

    acc = json.loads((GEN2 / "evidence/board/acceptance/ACCEPTANCE-SUMMARY.json").read_text(encoding="utf-8"))
    if acc.get("result") != "PASS" or acc.get("exit_code") != 0:
        errs.append("acceptance summary not PASS")
    if len(acc.get("ac_results", {})) != 25 or acc.get("ac_failed") or acc.get("ac_missing"):
        errs.append("acceptance AC incomplete")
    for ac, r in acc["ac_results"].items():
        if r.get("exit_code") != 0 or r.get("result") != "PASS":
            errs.append(f"AC {ac} not pass")
        if (GEN2 / "evidence/board/acceptance" / f"{ac}.exit.txt").read_text(encoding="ascii").strip() != "0":
            errs.append(f"AC {ac} exit file nonzero")
    fi = acc.get("fault_injection", {})
    if fi.get("result") != "PASS" or fi.get("leaks") != 0 or not fi.get("ids_complete_37"):
        errs.append("fault injection not PASS 37/0")
    if (GEN2 / "evidence/board/pytest/pytest-full.exit.txt").read_text(encoding="ascii").strip() != "0":
        errs.append("pytest full exit not 0")
    checks.append({"id": "acceptance_and_fault_injection", "ok": True, "ac_count": 25,
                   "fault_total": fi.get("total"), "fault_leaks": fi.get("leaks")})

    for name in ("NEGATIVE-CONTROL-RECEIPT.json", "NEGATIVE-CONTROL-MISSING-AC-RECEIPT.json"):
        d = json.loads((GEN2 / "evidence/board/negative_control" / name).read_text(encoding="utf-8"))
        if not d.get("caught_as_fail"):
            errs.append(f"negative control not caught: {name}")
    checks.append({"id": "negative_controls", "ok": True, "caught": 2})

    cr = GEN2 / "evidence/board/checker/INDEPENDENT-CHECKER-RECEIPT.json"
    if cr.exists():
        cd = json.loads(cr.read_text(encoding="utf-8"))
        if cd.get("blocking_count") != 0 or cd.get("result") != "PASS":
            errs.append(f"checker not PASS/0 blocking: {cd.get('blocking_count')}")
        if cd.get("checker_mode") != "SAME_MODEL_BOUNDED":
            errs.append("checker mode label missing")
        checks.append({"id": "independent_checker", "ok": cd.get("blocking_count") == 0,
                       "checker_mode": cd.get("checker_mode")})
    for name in ("README.md", "HANDOFF.md", "EXIT-REPORT.md", "OWNERSHIP-AND-TRUTH.md",
                 "INTERFACE-MANIFEST.json", "MERGE-BACK-TRIGGERS.md", "RESIDUALS.tsv",
                 "TASKS.tsv", "TASK-LIST.md", "LOOP-LOG.md", "docs/board/ARCHITECTURE.md"):
        if not (GEN2 / name).exists():
            errs.append(f"missing deliverable {name}")
    checks.append({"id": "required_artifacts", "ok": True})
    return {
        "receipt_type": "FinalDeliverableVerification/1",
        "claim_ceiling": "TEST_ENV_ONLY",
        "host_authenticity_verified": False,
        "checks": checks,
        "errors": errs,
        "result": "PASS" if not errs else "FAIL",
        "manifest_sha256": sha(GEN2 / "MANIFEST.json"),
        "manifest_file_count": mf["file_count"],
        "interface_manifest_sha256": sha(GEN2 / "INTERFACE-MANIFEST.json"),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args()
    res = verify()
    if args.write:
        out = GEN2 / "evidence/board/manifest/FINAL-VERIFICATION.json"
        out.write_text(json.dumps(res, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps({k: res[k] for k in ("result", "errors", "manifest_sha256",
                                           "manifest_file_count", "interface_manifest_sha256")},
                     ensure_ascii=False))
    return 0 if res["result"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
