# -*- coding: utf-8 -*-
"""Shared utilities for Board Kernel contracts. TEST_ENV_ONLY / host_authenticity_verified=False."""
from __future__ import annotations
import copy, datetime, hashlib, json, os, re
from pathlib import Path
from typing import Any

VERSION = "1.0.0"
CLAIM_CEILING = "TEST_ENV_ONLY"
HOST_AUTHENTICITY_VERIFIED = False
FORMAL_QUALIFICATION = False
PRODUCTION_RELEASE = False
PUBLIC_RELEASE = False
TEST_ONLY_TAG = "TEST_ONLY"
POLICY_SOURCE_DATE = "2026-12-29"

# S1/S2 must remain OFF in this ticket. Agent has no credential to enable them.
FEATURE_FLAGS = {
    "S1_CANARY_ENABLED": False,
    "S2_FULL_AUTO_ENABLED": False,
    "FORMAL_DISPATCH_ENABLED": False,
    "REAL_GATE_AUTO_APPROVE": False,
}

HEX64 = re.compile(r"^[0-9a-f]{64}$")

class BoardRefusal(Exception):
    """Typed refusal envelope (fail-closed)."""
    def __init__(self, code: str, phase: str, subject_ref: str, reason: str,
                 evidence_ref: str = "", retryable: bool = False, extra: dict | None = None):
        super().__init__(f"{code}: {reason}")
        self.code = code
        self.phase = phase
        self.subject_ref = subject_ref
        self.reason = reason
        self.evidence_ref = evidence_ref
        self.retryable = retryable
        self.extra = extra or {}

    def to_dict(self) -> dict:
        d = {"code": self.code, "phase": self.phase, "subject_ref": self.subject_ref,
             "reason": self.reason, "evidence_ref": self.evidence_ref,
             "retryable": self.retryable, "claim_ceiling": CLAIM_CEILING,
             "host_authenticity_verified": HOST_AUTHENTICITY_VERIFIED}
        d.update(self.extra)
        return d


def refuse(code: str, phase: str, subject_ref: str, reason: str, **kw) -> BoardRefusal:
    raise BoardRefusal(code, phase, subject_ref, reason, **kw)


def canonical_json(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: os.PathLike[str] | str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def digest_obj(obj: Any) -> str:
    return sha256_text(canonical_json(obj))


def short_hash(text: str, n: int) -> str:
    return sha256_text(text)[:n]


def now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def parse_iso(ts: str) -> datetime.datetime:
    if ts.endswith("Z"):
        ts = ts[:-1] + "+00:00"
    dt = datetime.datetime.fromisoformat(ts)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=datetime.timezone.utc)
    return dt


def is_hex64(v: Any) -> bool:
    return isinstance(v, str) and bool(HEX64.match(v))


def load_json(path: os.PathLike[str] | str) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def save_json(path: os.PathLike[str] | str, obj: Any) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
    os.replace(tmp, p)


def ensure_within(path: os.PathLike[str] | str, root: os.PathLike[str] | str) -> Path:
    p = Path(path).resolve()
    r = Path(root).resolve()
    try:
        p.relative_to(r)
    except ValueError:
        refuse("PATH_OUTSIDE_WRITE_ROOT", "path", str(path), f"path outside allowed root {r}")
    return p


def deep_copy(obj: Any) -> Any:
    return copy.deepcopy(obj)
