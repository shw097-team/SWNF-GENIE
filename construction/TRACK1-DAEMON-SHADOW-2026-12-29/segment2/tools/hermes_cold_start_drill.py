#!/usr/bin/env python3
"""Hermes cold-start read-only takeover drill (non-production, synthetic only).

This tool NEVER invokes, configures or modifies Hermes or any other external
process.  It only reads the reserved-field schema in the parent governance
directory and writes two JSON artifacts inside
``segment2/drills/hermes-cold-start/``:

* ``envelope.json`` — a synthetic cold-start envelope using IDs/digests only.
* ``receipt.json``  — non-production drill receipt with explicit authority
  flags (``production_authority=false``, ``migration_triggered=false``,
  ``takeover_effective=false``, ``claim_ceiling=TEST_ENV_ONLY``).

The synthetic resume token is hashed in memory and never written or printed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import secrets
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SEGMENT2_ROOT = Path(__file__).resolve().parents[1]
TRACK_ROOT = SEGMENT2_ROOT.parent
_RESERVED_PRIMARY = TRACK_ROOT / "governance" / "HERMES-COLD-START-FIELDS.json"
_RESERVED_SNAPSHOT = SEGMENT2_ROOT / "governance" / "HERMES-COLD-START-FIELDS-SNAPSHOT.json"
RESERVED_FIELDS_PATH = _RESERVED_PRIMARY if _RESERVED_PRIMARY.exists() else _RESERVED_SNAPSHOT
L1_CONFIG_PATH = SEGMENT2_ROOT / "config" / "l1-interface.json"
DRILL_ROOT = (SEGMENT2_ROOT / "drills" / "hermes-cold-start").resolve()
TICKET_ID_DEFAULT = "TRACK1-DAEMON-S2-2026-12-29"

CLAIM_CEILING = "TEST_ENV_ONLY"
AUTHORITY_SCOPE = "NON_PRODUCTION_READ_ONLY_DRILL_ONLY"
MODE = "READ_ONLY_COLD_START_DRILL"


class HermesDrillError(RuntimeError):
    pass


class HermesDrillWriteScopeError(HermesDrillError):
    pass


def _canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def _sha256_prefixed(data: bytes | str) -> str:
    if isinstance(data, str):
        data = data.encode("utf-8")
    return "sha256:" + hashlib.sha256(data).hexdigest()


def _object_digest(value: Any) -> str:
    return _sha256_prefixed(_canonical_json(value))


def _file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return "sha256:" + h.hexdigest()


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _read_json(path: Path) -> dict[str, Any]:
    with open(path, "r", encoding="utf-8") as fh:
        value = json.load(fh)
    if not isinstance(value, dict):
        raise HermesDrillError("JSON_SOURCE_MUST_BE_OBJECT")
    return value


def _ticket_id() -> str:
    if L1_CONFIG_PATH.exists():
        try:
            cfg = _read_json(L1_CONFIG_PATH)
            value = cfg.get("ticket_id")
            if isinstance(value, str) and value.strip():
                return value
        except (OSError, ValueError, HermesDrillError):
            pass
    return TICKET_ID_DEFAULT


def _write_json(path: Path, value: dict[str, Any]) -> None:
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def _ensure_drill_scope(out_dir: Path) -> Path:
    resolved = out_dir.resolve()
    if (
        os.environ.get("HERMES_DRILL_TEST_MODE") == "1"
        and (
            resolved.is_relative_to(Path(tempfile.gettempdir()).resolve())
            or resolved.is_relative_to((SEGMENT2_ROOT / "tmp").resolve())
        )
    ):
        return resolved
    if not resolved.is_relative_to(DRILL_ROOT):
        raise HermesDrillWriteScopeError(
            "WRITE_SCOPE_VIOLATION: output must stay under drills/hermes-cold-start"
        )
    return resolved


def _synthetic_resume_token() -> str:
    return secrets.token_hex(32)


def build_envelope(
    source_fields: dict[str, Any],
    *,
    source_digest: str,
    ticket_id: str,
    drill_id: str,
    resume_token_digest: str,
    created_at_utc: str,
) -> dict[str, Any]:
    reserved = source_fields.get("reserved_fields")
    if not isinstance(reserved, dict):
        raise HermesDrillError("RESERVED_FIELDS_MISSING")
    expected_names = (
        "host_kind", "host_instance_id", "session_origin", "resume_token_digest",
        "memory_projection_ref", "chat_lineage_ref", "carry_over_ref",
    )
    missing = [name for name in expected_names if name not in reserved]
    if missing:
        raise HermesDrillError("RESERVED_FIELDS_INCOMPLETE:" + ",".join(missing))

    ref_seed = f"{ticket_id}|{drill_id}"
    memory_ref = "memoryproj:hermes-coldstart-drill:" + hashlib.sha256(
        ("memory|" + ref_seed).encode("utf-8")
    ).hexdigest()[:32]
    chat_ref = "chatlineage:hermes-coldstart-drill:" + hashlib.sha256(
        ("chat|" + ref_seed).encode("utf-8")
    ).hexdigest()[:32]
    carry_ref = "carryref:hermes-coldstart-drill:" + hashlib.sha256(
        ("carry|" + ref_seed).encode("utf-8")
    ).hexdigest()[:32]

    envelope: dict[str, Any] = {
        "schema": "TRACK1-HERMES-COLD-START-ENVELOPE/1",
        "ticket_id": ticket_id,
        "drill_id": drill_id,
        "created_at_utc": created_at_utc,
        "mode": MODE,
        "read_only": True,
        "host_kind": "hermes",
        "host_kind_context": "SYNTHETIC_COLD_START_DRILL_ONLY",
        "host_instance_id": "hermes-drill-instance:" + drill_id.split(":")[-1][:16],
        "session_origin": "SYNTHETIC_COLD_START_DRILL_SESSION",
        "resume_token_digest": resume_token_digest,
        "resume_token_storage": "SHA256_DIGEST_ONLY",
        "memory_projection_ref": memory_ref,
        "chat_lineage_ref": chat_ref,
        "carry_over_ref": carry_ref,
        "reserved_field_names": sorted(expected_names),
        "reserved_fields_source": {
            "path": "../governance/HERMES-COLD-START-FIELDS.json",
            "schema": source_fields.get("schema"),
            "source_ticket_id": source_fields.get("ticket_id"),
            "sha256": source_digest,
            "read_only_source": True,
        },
        "production_authority": False,
        "migration_triggered": False,
        "takeover_effective": False,
        "claim_ceiling": CLAIM_CEILING,
        "authority_scope": AUTHORITY_SCOPE,
        "host_authenticity_verified": False,
        "hermes_track_touched": False,
        "external_process_invoked": False,
        "write_root": "drills/hermes-cold-start",
    }
    envelope["envelope_digest"] = _object_digest(envelope)
    return envelope


def run_drill(
    out_dir: Path | str | None = None,
    *,
    source_path: Path | str | None = None,
    resume_token: str | None = None,
    now_utc: str | None = None,
) -> dict[str, Any]:
    """Run the read-only Hermes cold-start drill and write artifacts.

    ``resume_token`` is only an in-memory synthetic input for deterministic
    testing; it is hashed immediately and never emitted.  No raw token is
    accepted from CLI arguments, files or environment variables.
    """

    target_dir = _ensure_drill_scope(
        Path(out_dir) if out_dir is not None else DRILL_ROOT
    )
    src_path = Path(source_path) if source_path is not None else RESERVED_FIELDS_PATH
    if not src_path.is_absolute():
        src_path = (SEGMENT2_ROOT / src_path).resolve()
    if not src_path.exists():
        raise HermesDrillError("RESERVED_FIELDS_SOURCE_MISSING")
    source_fields = _read_json(src_path)
    source_digest = _sha256_prefixed(src_path.read_bytes())
    ticket_id = _ticket_id()
    drill_id = "hermes-coldstart-drill:" + uuid.uuid4().hex
    created_at = now_utc or _utc_now()

    raw_resume = resume_token if resume_token is not None else _synthetic_resume_token()
    resume_token_digest = _sha256_prefixed(raw_resume)
    raw_resume = ""  # drop raw synthetic token before building any artifact

    envelope = build_envelope(
        source_fields,
        source_digest=source_digest,
        ticket_id=ticket_id,
        drill_id=drill_id,
        resume_token_digest=resume_token_digest,
        created_at_utc=created_at,
    )

    target_dir.mkdir(parents=True, exist_ok=True)
    envelope_path = target_dir / "envelope.json"
    receipt_path = target_dir / "receipt.json"
    _write_json(envelope_path, envelope)

    envelope_readback = _read_json(envelope_path)
    envelope_digest_ok = (
        {
            k: v for k, v in envelope_readback.items() if k != "envelope_digest"
        }
        and envelope_readback.get("envelope_digest")
        == _object_digest(
            {k: v for k, v in envelope_readback.items() if k != "envelope_digest"}
        )
    )

    envelope_file_sha = _file_sha256(envelope_path)
    receipt: dict[str, Any] = {
        "schema": "TRACK1-HERMES-COLD-START-DRILL-RECEIPT/1",
        "ok": bool(envelope_digest_ok),
        "ticket_id": ticket_id,
        "drill_id": drill_id,
        "mode": MODE,
        "read_only": True,
        "production_authority": False,
        "migration_triggered": False,
        "takeover_effective": False,
        "claim_ceiling": CLAIM_CEILING,
        "authority_scope": AUTHORITY_SCOPE,
        "host_authenticity_verified": False,
        "hermes_track_touched": False,
        "external_process_invoked": False,
        "raw_token_persisted": False,
        "resume_token_digest": resume_token_digest,
        "reserved_fields_source": {
            "path": "../governance/HERMES-COLD-START-FIELDS.json",
            "schema": source_fields.get("schema"),
            "source_ticket_id": source_fields.get("ticket_id"),
            "sha256": source_digest,
        },
        "write_scope": {
            "root": "drills/hermes-cold-start",
            "files_written": ["envelope.json", "receipt.json"],
        },
        "envelope_digest": envelope["envelope_digest"],
        "envelope_readback_ok": bool(envelope_digest_ok),
        "files": [
            {
                "path": "envelope.json",
                "sha256": envelope_file_sha,
                "bytes": envelope_path.stat().st_size,
            }
        ],
        "ts_utc": created_at,
    }
    _write_json(receipt_path, receipt)
    return receipt


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", default=None)
    args = ap.parse_args()
    target = Path(args.out_dir).resolve() if args.out_dir else DRILL_ROOT
    receipt = run_drill(out_dir=target)
    print(json.dumps({
        "ok": receipt.get("ok"),
        "drill_id": receipt.get("drill_id"),
        "receipt_path": str((target / "receipt.json")),
        "envelope_path": str((target / "envelope.json")),
        "mode": receipt.get("mode"),
        "read_only": receipt.get("read_only"),
        "production_authority": receipt.get("production_authority"),
        "migration_triggered": receipt.get("migration_triggered"),
        "takeover_effective": receipt.get("takeover_effective"),
        "claim_ceiling": receipt.get("claim_ceiling"),
        "authority_scope": receipt.get("authority_scope"),
    }, ensure_ascii=False, sort_keys=True))
    return 0 if receipt.get("ok") else 2


if __name__ == "__main__":
    raise SystemExit(main())
