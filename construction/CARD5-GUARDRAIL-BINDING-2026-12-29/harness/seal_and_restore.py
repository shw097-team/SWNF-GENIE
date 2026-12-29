from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SEAL = ROOT / "seal"
sys.path.insert(0, str(ROOT / "implementation"))
from card5enforce.util import digest_obj, now_utc, read_json, sha256_file, write_json, write_text  # noqa: E402

FIXED_ZIP_TIME = (2026, 12, 29, 0, 0, 0)


def _is_included(p: Path) -> bool:
    rel = p.relative_to(ROOT).as_posix()
    if rel.startswith("seal/"):
        return False
    if "__pycache__" in p.parts or ".pytest_cache" in p.parts:
        return False
    if p.name.endswith(".tmp") or ".tmp." in p.name:
        return False
    return p.is_file()


def _safe_reset_restore_dir(target: Path) -> None:
    target = target.resolve()
    seal_resolved = SEAL.resolve()
    if not str(target).lower().startswith(str(seal_resolved).lower() + os.sep):
        raise RuntimeError("UNSAFE_RESTORE_TARGET")
    if target.exists():
        shutil.rmtree(target)
    target.mkdir(parents=True, exist_ok=True)


def main() -> int:
    SEAL.mkdir(parents=True, exist_ok=True)
    files = sorted((p for p in ROOT.rglob("*") if _is_included(p)),
                   key=lambda p: p.relative_to(ROOT).as_posix())
    entries = []
    for p in files:
        rel = p.relative_to(ROOT).as_posix()
        entries.append({"path": rel, "sha256": sha256_file(p), "bytes": p.stat().st_size})
    manifest_body = {
        "schema": "CARD5_SEAL_MANIFEST/1",
        "ticket_id": "CARD5-GUARDRAIL-BINDING-2026-12-29-01",
        "claim_ceiling": "TEST_ENV_ONLY",
        "created_at_utc": now_utc(),
        "archive_name": "CARD5-GUARDRAIL-BINDING-2026-12-29.zip",
        "file_count": len(entries),
        "excluded": ["seal/** (post-handoff seal receipts and archive itself)"],
        "files": entries,
    }
    manifest_body["manifest_digest"] = digest_obj(manifest_body)
    archive_path = SEAL / "SEALED-COPY.zip"
    with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for p in files:
            rel = p.relative_to(ROOT).as_posix()
            zi = zipfile.ZipInfo(rel, date_time=FIXED_ZIP_TIME)
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = (0o644 & 0xFFFF) << 16
            zf.writestr(zi, p.read_bytes())
    archive_sha = sha256_file(archive_path)
    manifest_body["archive_sha256"] = archive_sha
    seal_digest = digest_obj({
        "manifest_digest": manifest_body["manifest_digest"],
        "archive_sha256": archive_sha,
        "file_count": len(entries),
    })
    manifest_body["seal_digest"] = seal_digest
    write_json(SEAL / "SEAL-MANIFEST.json", manifest_body)

    # Readback from archive.
    rb_errors = []
    with zipfile.ZipFile(archive_path, "r") as zf:
        names = sorted(zf.namelist())
        expected_names = [e["path"] for e in entries]
        if names != expected_names:
            rb_errors.append("ZIP_ENTRY_SET_MISMATCH")
        for e in entries:
            try:
                data = zf.read(e["path"])
                sha = hashlib.sha256(data).hexdigest()
                if sha != e["sha256"] or len(data) != e["bytes"]:
                    rb_errors.append("MISMATCH:" + e["path"])
            except Exception as exc:  # noqa: BLE001
                rb_errors.append(f"READ_ERROR:{e['path']}:{type(exc).__name__}")
    readback = {
        "schema": "CARD5_SEAL_READBACK/1",
        "ticket_id": "CARD5-GUARDRAIL-BINDING-2026-12-29-01",
        "archive_path": str(archive_path),
        "archive_sha256": archive_sha,
        "seal_digest": seal_digest,
        "file_count_expected": len(entries),
        "file_count_read": len(names) if 'names' in locals() else None,
        "errors": rb_errors,
        "ok": len(rb_errors) == 0,
        "generated_at_utc": now_utc(),
    }
    write_json(SEAL / "READBACK.json", readback)

    # Restore drill in isolated directory under seal/.
    restore_dir = SEAL / "restore-drill"
    _safe_reset_restore_dir(restore_dir)
    with zipfile.ZipFile(archive_path, "r") as zf:
        zf.extractall(restore_dir)
    restore_errors = []
    for e in entries:
        rp = restore_dir / e["path"]
        if not rp.exists() or sha256_file(rp) != e["sha256"] or rp.stat().st_size != e["bytes"]:
            restore_errors.append("RESTORE_MISMATCH:" + e["path"])
    # Run standalone verifier against restored copy.
    verify_out = SEAL / "RESTORE-VERIFY.json"
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONUTF8"] = "1"
    cmd = [sys.executable, "-B", str(ROOT / "harness" / "verify_ticket.py"),
           "--root", str(restore_dir), "--restored", "--out", str(verify_out)]
    vres = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env=env, timeout=120)
    vobj = read_json(verify_out, {}) or {}
    restore_ok = bool(not restore_errors and vres.returncode == 0 and vobj.get("ok") is True)
    restore = {
        "schema": "CARD5_SEAL_RESTORE_DRILL/1",
        "ticket_id": "CARD5-GUARDRAIL-BINDING-2026-12-29-01",
        "archive_sha256": archive_sha,
        "restore_dir": str(restore_dir),
        "files_restored": len(entries),
        "restore_hash_errors": restore_errors,
        "verify_ticket_exit_code": vres.returncode,
        "verify_ticket_ref": "seal/RESTORE-VERIFY.json",
        "verify_ticket_ok": bool(vobj.get("ok")),
        "verify_ticket_failed_checks": [c["id"] for c in vobj.get("checks", []) if not c.get("ok")],
        "ok": restore_ok,
        "generated_at_utc": now_utc(),
    }
    write_json(SEAL / "RESTORE-DRILL.json", restore)
    seal_receipt = {
        "schema": "CARD5_SEAL_RECEIPT/1",
        "ticket_id": "CARD5-GUARDRAIL-BINDING-2026-12-29-01",
        "claim_ceiling": "TEST_ENV_ONLY",
        "archive_path": str(archive_path),
        "archive_sha256": archive_sha,
        "manifest_digest": manifest_body["manifest_digest"],
        "seal_digest": seal_digest,
        "file_count": len(entries),
        "readback_ok": readback["ok"],
        "restore_ok": restore["ok"],
        "ok": bool(readback["ok"] and restore["ok"]),
        "generated_at_utc": now_utc(),
    }
    seal_receipt["receipt_digest"] = digest_obj(seal_receipt)
    write_json(SEAL / "SEAL-RECEIPT.json", seal_receipt)
    post = {
        "schema": "CARD5_POST_SEAL_RESULT/1",
        "ticket_id": seal_receipt["ticket_id"],
        "seal_digest": seal_digest,
        "archive_sha256": archive_sha,
        "readback_ok": readback["ok"],
        "restore_ok": restore["ok"],
        "verify_ticket_ok": bool(vobj.get("ok")),
        "full_enforce_enabled": False,
        "auto_enable": False,
        "ok": seal_receipt["ok"],
        "generated_at_utc": now_utc(),
    }
    post["digest"] = digest_obj(post)
    write_json(SEAL / "POST-SEAL-RESULT.json", post)
    write_text(SEAL / "POST-SEAL-RESULT.md", (
        "# Post-Seal Result\n\n"
        f"- seal_digest: `{seal_digest}`\n"
        f"- archive_sha256: `{archive_sha}`\n"
        f"- file_count: {len(entries)}\n"
        f"- readback_ok: {readback['ok']}\n"
        f"- restore_ok: {restore['ok']}\n"
        f"- verify_ticket_restored_ok: {vobj.get('ok')}\n"
        "- full_enforce_enabled: false\n- auto_enable: false\n"
    ))
    print(json.dumps({"ok": seal_receipt["ok"], "seal_digest": seal_digest,
                      "archive_sha256": archive_sha, "files": len(entries),
                      "readback_ok": readback["ok"], "restore_ok": restore["ok"],
                      "verify_ticket_ok": bool(vobj.get("ok")),
                      "failed_checks": restore["verify_ticket_failed_checks"]}, ensure_ascii=False))
    return 0 if seal_receipt["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
