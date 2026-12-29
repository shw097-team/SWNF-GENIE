"""Shared helpers: canonical JSON, sha256, typed refusals, manifest checks."""

from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
from pathlib import Path
from typing import Any

CLAIM_CEILING = "TEST_ENV_ONLY"


class TypedRefusal(Exception):
    """Structured refusal carrying a stable machine code."""

    def __init__(self, code: str, detail: str = "", **extra: Any):
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail
        self.extra = extra

    def as_dict(self) -> dict:
        d = {"refused": True, "code": self.code, "detail": self.detail}
        d.update(self.extra)
        return d


def now_utc() -> str:
    return _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def now_local() -> str:
    tz = _dt.timezone(_dt.timedelta(hours=8))
    return _dt.datetime.now(tz).isoformat(timespec="seconds")


def canonical_json(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_text(text: str) -> str:
    return sha256_bytes(text.encode("utf-8"))


def sha256_json(obj: Any) -> str:
    return sha256_text(canonical_json(obj))


def sha256_file(path: os.PathLike | str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_file_prefixed(path: os.PathLike | str) -> str:
    return "sha256:" + sha256_file(path)


def load_json(path: os.PathLike | str) -> Any:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def write_json(path: os.PathLike | str, obj: Any) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return p


def write_text(path: os.PathLike | str, text: str) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return p


def verify_manifest(root: os.PathLike | str, manifest_path: os.PathLike | str) -> dict:
    """Verify every file listed in a manifest of {'path','sha256'} entries."""
    root = Path(root)
    m = load_json(manifest_path)
    files = m.get("files") or m.get("entries") or []
    mismatches, missing = [], []
    for entry in files:
        rel = entry.get("path") or entry.get("relpath") or entry.get("file")
        want = entry.get("sha256")
        fp = root / rel
        if not fp.exists():
            missing.append(rel)
            continue
        got = sha256_file(fp)
        if got != want:
            mismatches.append({"path": rel, "want": want, "got": got})
    return {
        "ok": not mismatches and not missing,
        "file_count": len(files),
        "missing": missing,
        "mismatches": mismatches,
    }


def build_file_manifest(root: os.PathLike | str, exclude_dirs: tuple[str, ...] = ()) -> dict:
    root = Path(root)
    files = []
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(root).as_posix()
        if any(rel == d or rel.startswith(d.rstrip("/") + "/") for d in exclude_dirs):
            continue
        files.append({"path": rel, "sha256": sha256_file(p), "bytes": p.stat().st_size})
    return {
        "schema": "TRACK1-FILE-MANIFEST/1",
        "generated_at_utc": now_utc(),
        "file_count": len(files),
        "bytes_total": sum(f["bytes"] for f in files),
        "files": files,
    }


def wilson_interval(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """Wilson score 95% interval for k successes out of n."""
    if n <= 0:
        return (0.0, 1.0)
    p = k / n
    denom = 1.0 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = (z * ((p * (1 - p) + z * z / (4 * n)) / n) ** 0.5) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))
