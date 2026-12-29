from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AES_WS = Path(r"C:\Projects\Agent_Workspace\AES_Workspace")
CACHE = Path(r"C:\Users\user\.codex\plugins\cache\aes-fullstack-v112-20261226")
STAGE = AES_WS / "codex-local-plugins" / "fullstack-v112-20261226"
AES_CLI = Path(r"C:\Users\user\.codex\plugins\cache\aes-fullstack-v112-20261226\aes\1.1.2\scripts\aes_cli.py")
AES_RUNTIME = Path(r"C:\Users\user\.codex\plugins\cache\aes-fullstack-v112-20261226\aes\1.1.2\runtime")
CKRS = Path(r"C:\Users\user\.codex\plugins\cache\aes-fullstack-v112-20261226\ckrs\0.9.0")

PINS = [
    ("aes", "1.1.2", "p2-20261229", 901,
     "99b3255015e1de47f113c4da814b4fefbdad720c64a69305f021732ea980c74f",
     "d567b3df1005f94605835da2d12ad78102a8d96e3121ac80de40c034ade5d883"),
    ("ckrs", "0.9.0", "p1-20261228", 59,
     "656278032f96737084e482d6beb7125b9865e663371d252d5a2c99f9d0c32ed3",
     "a9f208eeece0cf5dd06f19081c8c202fa92bfc0ce55b538649d5aea20ee63fca"),
    ("pa-ases-blueprint-compiler", "0.6.1", "r23-20261227", 62,
     "dee0b7609436f6887766d2b2b3a7d5e567bc8727538a425a3d9803bb6d4d726a",
     "d5b94f2544d91d169b973a659813732a068042f6e0bffc98fdc4c222f90086fc"),
    ("pa-ases-fde-stack", "0.5.1", "r23-20261227", 64,
     "4ad4f9ba3ad3786e88e442e8511a7a02373ddb5df4f3532f170c5a6ec6022594",
     "43b7d012765d0e5ff984a841d7a7a5f9efb672579d93ef66d4bea2b4f2216c9f"),
]


def file_map(root: Path) -> dict[str, str]:
    out = {}
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        if any(part in ("__pycache__", ".pytest_cache", ".git") for part in p.parts):
            continue
        if p.suffix in (".pyc", ".pyo"):
            continue
        out[p.relative_to(root).as_posix()] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


def tree_digest(mapping: dict[str, str]) -> str:
    h = hashlib.sha256()
    for rel in sorted(mapping):
        h.update(rel.encode("utf-8"))
        h.update(b"\0")
        h.update(mapping[rel].encode("ascii"))
        h.update(b"\n")
    return h.hexdigest()


def canonical_tree(mapping: dict[str, str]) -> str:
    return hashlib.sha256(
        json.dumps(mapping, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def main() -> int:
    rows = []
    errors = []
    for name, ver, rev, count, td_pin, cth_pin in PINS:
        comp = CACHE / name / ver
        m = file_map(comp) if comp.is_dir() else {}
        stage_m = file_map(STAGE / name) if (STAGE / name).is_dir() else {}
        pj = {}
        pj_path = comp / "plugin.json"
        if pj_path.is_file():
            pj = json.loads(pj_path.read_text(encoding="utf-8-sig"))
        td = tree_digest(m)
        cth = canonical_tree(m)
        checks = {
            "files": len(m) == count,
            "tree_digest": td == td_pin,
            "canonical_tree": cth == cth_pin,
            "build_revision": pj.get("buildRevision") == rev,
            "version": str(pj.get("version")) == ver,
            "name": pj.get("name") == name,
            "cache_equals_staging": m == stage_m,
        }
        ok = all(checks.values())
        if not ok:
            errors.append(f"DELTA_PIN_MISMATCH:{name}:{sorted(k for k, v in checks.items() if not v)}")
        rows.append({
            "name": name, "version": ver, "expected_build_revision": rev,
            "observed_build_revision": pj.get("buildRevision"),
            "files": len(m), "expected_files": count,
            "tree_digest_files": td, "expected_tree_digest_files": td_pin,
            "canonical_tree_hash": cth, "expected_canonical_tree_hash": cth_pin,
            "checks": checks, "ok": ok,
        })
    version_proc = subprocess.run(
        [sys.executable, "-B", str(AES_CLI), "version"],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60,
    )
    doctor_proc = subprocess.run(
        [sys.executable, "-B", str(AES_CLI), "doctor", "--root", str(AES_RUNTIME),
         "--ckrs-root", str(CKRS), "--skip-reviewer-gate"],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120,
    )
    out = {
        "schema": "TRACK1-S2-CARD28-DELTA-REVALIDATE/1",
        "ticket_id": "TRACK1-DAEMON-S2-2026-12-29",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
        "card28_refresh_ticket": "AES-INSTALL-REFRESH-2026-12-29-01",
        "claim_ceiling": "TEST_ENV_ONLY",
        "host_authenticity_verified": False,
        "components": rows,
        "aes_version_exit": version_proc.returncode,
        "aes_doctor_exit": doctor_proc.returncode,
        "errors": errors,
        "ok": (not errors and version_proc.returncode == 0 and doctor_proc.returncode == 0),
    }
    path = ROOT / "evidence" / "01-CARD28-DELTA-REVALIDATE.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8")
    print(json.dumps({"ok": out["ok"], "errors": errors,
                      "components": [{"name": r["name"], "ok": r["ok"], "files": r["files"]}
                                     for r in rows]}, ensure_ascii=False))
    return 0 if out["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
