from __future__ import annotations

import hashlib
import json
import math
import os
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

CLAIM_CEILING = "TEST_ENV_ONLY"
TICKET_ROOT = Path(__file__).resolve().parents[2]
WORKSPACE_ROOT = TICKET_ROOT.parent
AES_WORKSPACE_ROOT = Path(r"C:\Projects\Agent_Workspace\AES_Workspace")


def now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_dt(value: Any) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    text = str(value).strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def canonical_json(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path | str) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_json(obj: Any) -> str:
    return sha256_bytes(canonical_json(obj).encode("utf-8"))


def digest_prefixed(value: str) -> str:
    return value if value.startswith("sha256:") else "sha256:" + value


def digest_obj(obj: Any) -> str:
    return "sha256:" + sha256_json(obj)


def with_digest(obj: dict[str, Any], field: str = "digest") -> dict[str, Any]:
    out = {k: v for k, v in obj.items() if k != field}
    out[field] = digest_obj(out)
    return out


def read_json(path: Path | str, default: Any = None) -> Any:
    p = Path(path)
    if not p.exists():
        return default
    return json.loads(p.read_text(encoding="utf-8"))


def write_json(path: Path | str, obj: Any) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + f".tmp.{os.getpid()}")
    tmp.write_text(
        json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    os.replace(tmp, p)


def write_text(path: Path | str, text: str) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8", newline="\n")


def read_jsonl(path: Path | str) -> list[dict[str, Any]]:
    p = Path(path)
    if not p.exists():
        return []
    return [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]


def read_tsv(path: Path | str) -> list[dict[str, str]]:
    p = Path(path)
    if not p.exists():
        return []
    lines = [line for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]
    if not lines:
        return []
    header = lines[0].split("\t")
    out: list[dict[str, str]] = []
    for line in lines[1:]:
        parts = line.split("\t")
        parts += [""] * (len(header) - len(parts))
        out.append({header[i]: parts[i] for i in range(len(header))})
    return out


def write_tsv(path: Path | str, rows: list[dict[str, Any]], columns: list[str]) -> None:
    lines = ["\t".join(columns)]
    for row in rows:
        vals = []
        for col in columns:
            v = row.get(col, "")
            if isinstance(v, (list, dict)):
                v = json.dumps(v, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            elif isinstance(v, bool):
                v = "true" if v else "false"
            elif v is None:
                v = ""
            vals.append(str(v).replace("\t", " ").replace("\n", " "))
        lines.append("\t".join(vals))
    write_text(path, "\n".join(lines) + "\n")


@contextmanager
def file_lock(lock_path: Path | str, retries: int = 100, sleep: float = 0.02) -> Iterator[None]:
    """Cross-process lock using msvcrt on a dedicated lock file (Windows)."""
    p = Path(lock_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    if not p.exists() or p.stat().st_size == 0:
        p.write_bytes(b"\0")
    f = p.open("r+b")
    locked = False
    try:
        for _ in range(retries):
            try:
                f.seek(0)
                if os.name == "nt":
                    import msvcrt
                    msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                locked = True
                break
            except OSError:
                time.sleep(sleep)
        if not locked:
            raise TimeoutError(f"LOCK_TIMEOUT:{p}")
        yield
    finally:
        if locked:
            try:
                f.seek(0)
                if os.name == "nt":
                    import msvcrt
                    msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(f.fileno(), fcntl.LOCK_UN)
            except OSError:
                pass
        f.close()


def append_jsonl_locked(path: Path | str, obj: dict[str, Any], lock_path: Path | str | None = None) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    lp = Path(lock_path) if lock_path else p.with_name(p.name + ".lock")
    with file_lock(lp):
        line = canonical_json(obj) + "\n"
        with p.open("ab") as f:
            f.write(line.encode("utf-8"))
            f.flush()
            os.fsync(f.fileno())


def wilson_interval(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n <= 0:
        return 0.0, 1.0
    p = k / n
    denom = 1.0 + z * z / n
    center = (p + z * z / (2.0 * n)) / denom
    half = z * math.sqrt((p * (1.0 - p) + z * z / (4.0 * n)) / n) / denom
    return max(0.0, center - half), min(1.0, center + half)


def wilson_upper(k: int, n: int, z: float = 1.96) -> float:
    return wilson_interval(k, n, z)[1]


def max_age_seconds(now: datetime, ts: datetime) -> float:
    return (now - ts).total_seconds()
