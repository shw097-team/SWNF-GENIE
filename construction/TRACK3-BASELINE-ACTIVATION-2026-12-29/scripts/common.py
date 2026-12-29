"""Shared paths, hashing, and receipt helpers for T3BA (baseline-v1.1 activation)."""

from __future__ import annotations

import csv
import hashlib
import json
import os
import shutil
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable

ROOT = Path(__file__).resolve().parents[1]
SWNF = ROOT.parent
E12 = SWNF.parent
AES = E12.parent / "AES_Workspace"

T3V11 = SWNF / "TRACK3-BASELINE-V1.1-2026-12-28"
T3V1 = SWNF / "TRACK3-EXTRACTION-BASELINE-2026-12-28"
T1BUILD = SWNF / "TRACK1-GENIE-MAKER-BUILD-2026-12-29"
T1S3 = SWNF / "TRACK1-GENIE-S3-ENFORCE-READY-2026-12-29"
GENEXP = SWNF / "GENIE-MAKER-EXPANSION-2026-12-29"
BOARD = SWNF / "BOARD-STANDING-AUTH-2026-12-29"
CARD5 = SWNF / "CARD5-GUARDRAIL-BINDING-2026-12-29"
CARD44 = SWNF / "SWNF GENIE_Workspace" / "research" / "2026-12-29_總管看板能力"
T2ROOT = E12 / "AES_CKRS_LOOP_E12_CRE_KAF_BLUEPRINT_2026-12-25"
T2CLOSURE = T2ROOT / "track2-closure-2026-12-29"
T2FULL = T2ROOT / "track2-full-2026-12-28"
SOURCE_MINE = E12 / "資料庫" / "SWNF資料庫"
SHARED = SWNF / "SHARED-RECEIPT-ACCOUNT.jsonl"

WO_AES = AES / "fleet" / "l1l2-lite" / "dogfood" / "WO-AES-L3-CHECK-001.json"
WO_GEN1 = SWNF / "SWNF GENIE_Workspace" / "gen1" / "ledger" / "wo-truth-events.json"

CLAIM = "TEST_ENV_ONLY"


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def ts_utc(dt: datetime | None = None) -> str:
    dt = dt or now_utc()
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def ts_local(dt: datetime | None = None) -> str:
    dt = dt or now_utc()
    return dt.astimezone(timezone(timedelta(hours=8))).strftime("%Y-%m-%dT%H:%M:%S+08:00")


def canonical_json(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_json(obj: Any) -> str:
    return sha256_text(canonical_json(obj))


def with_digest(obj: dict, field: str = "digest") -> dict:
    out = dict(obj)
    out[field] = "sha256:" + sha256_json(obj)
    return out


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, obj: Any) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return path


def write_text(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def write_tsv(path: Path, rows: Iterable[dict], fields: list[str] | None = None) -> Path:
    rows = list(rows)
    if fields is None:
        fields = list(rows[0].keys()) if rows else []
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, delimiter="\t", extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in fields})
    return path


def read_tsv(path: Path) -> list[dict]:
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def list_files(base: Path, exclude_parts: tuple[str, ...] = ("__pycache__", ".git")) -> list[Path]:
    if not base.exists():
        return []
    out = []
    for p in base.rglob("*"):
        if p.is_file() and not any(part in exclude_parts for part in p.parts):
            out.append(p)
    return sorted(out, key=lambda p: p.relative_to(base).as_posix())


def rel(path: Path, base: Path | None = None) -> str:
    base = base or ROOT
    try:
        return path.resolve().relative_to(base.resolve()).as_posix()
    except ValueError:
        return str(path)


def sleep_ms(ms: int) -> None:
    time.sleep(ms / 1000.0)


def copy_file(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dst)
