"""Shared paths and helpers for Track1 harness scripts."""

from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path

HARNESS = Path(__file__).resolve().parent
TICKET = HARNESS.parent
IMPL = TICKET / "IMPLEMENTATION"
if str(IMPL) not in sys.path:
    sys.path.insert(0, str(IMPL))

SWNF = TICKET.parent
E12 = SWNF.parent
AES = E12.parent / "AES_Workspace"

T3 = SWNF / "TRACK3-BASELINE-V1.1-2026-12-28"
T3_BASE = T3 / "baseline-v1.1"
T2 = E12 / "AES_CKRS_LOOP_E12_CRE_KAF_BLUEPRINT_2026-12-25" / "track2-closure-2026-12-29"
T2_FULL = E12 / "AES_CKRS_LOOP_E12_CRE_KAF_BLUEPRINT_2026-12-25" / "track2-full-2026-12-28"
G1 = SWNF / "SWNF GENIE_Workspace" / "gen1"
GM1 = SWNF / "GENIE MAKER_Workspace" / "gen1"
MEAS = G1 / "measurement" / "acc1-shadow-2026-12-28"
L13 = AES / "construction" / "SWNF-GENIE-L1L2-L3-FLEET-2026-12-28-01"
P1 = AES / "construction" / "AES-P1-UPGRADE-2026-12-28-01"
P2 = AES / "construction" / "AES-P2-UPGRADE-2026-12-29-01"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def canonical_json(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sha256_json(obj) -> str:
    return sha256_text(canonical_json(obj))


def write_json(path: Path, obj) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def write_text(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_subject_files() -> list[Path]:
    files = []
    for sub in ("IMPLEMENTATION", "tests", "harness", "AMBP"):
        d = TICKET / sub
        if d.exists():
            files += [p for p in d.rglob("*") if p.is_file() and "__pycache__" not in p.parts
                      # ACCEPTANCE-CASES.tsv carries post-run receipt verdicts; it is a results table, not spec subject
                      and p.name != "ACCEPTANCE-CASES.tsv"]
    return sorted(files, key=lambda p: p.relative_to(TICKET).as_posix())


def subject_digest() -> str:
    entries = [[p.relative_to(TICKET).as_posix(), sha256_file(p)] for p in test_subject_files()]
    return "sha256:" + sha256_json(entries)


if __name__ == "__main__":
    print("TICKET", TICKET)
    print("subject_digest", subject_digest())
