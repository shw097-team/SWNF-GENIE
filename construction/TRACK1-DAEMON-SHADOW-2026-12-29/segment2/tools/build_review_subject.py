from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def excluded(rel: str) -> bool:
    rel = rel.replace("\\", "/")
    if rel.startswith(("tmp/", "seal/", "second-seat/")):
        return True
    if rel in {"HANDOFF.md", "FINAL-REPORT.md", "EXIT-GATE.json"}:
        return True
    if rel.startswith("evidence/10-"):
        return True
    if "/__pycache__/" in "/" + rel or rel.endswith((".pyc", ".pyo")):
        return True
    if rel.startswith(".pytest_cache/"):
        return True
    if rel.startswith("state/") and (
        rel.endswith((".sqlite", ".sqlite-wal", ".sqlite-shm", ".lock"))
        or "snapshot" in rel
        or rel in {
            "state/heartbeat.json", "state/shadow-window-metrics.json",
            "state/daemon.pid", "state/daemon.lock",
        }
    ):
        return True
    if rel.endswith(".writer.lock"):
        return True
    return False


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    entries = []
    for p in sorted(ROOT.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(ROOT).as_posix()
        if excluded(rel):
            continue
        entries.append({
            "path": rel,
            "bytes": p.stat().st_size,
            "sha256": sha(p),
        })
    digest = "sha256:" + hashlib.sha256(
        json.dumps(entries, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    ).hexdigest()
    doc = {
        "schema": "TRACK1-S2-REVIEW-SUBJECT/1",
        "ticket_id": "TRACK1-DAEMON-S2-2026-12-29",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
        "claim_ceiling": "TEST_ENV_ONLY",
        "host_authenticity_verified": False,
        "subject_digest": digest,
        "file_count": len(entries),
        "entries": entries,
        "excluded": [
            "tmp/**", "seal/**", "second-seat/**", "__pycache__/**",
            "state/*.sqlite*", "state/*.lock", "state/heartbeat.json",
            "state/shadow-window-metrics.json", "state/*snapshot*",
            "state/daemon.pid", "state/daemon.lock", "*.writer.lock",
            "HANDOFF.md", "FINAL-REPORT.md", "EXIT-GATE.json",
            "evidence/10-*",
        ],
    }
    out = ROOT / "second-seat" / "REVIEW-SUBJECT.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                   encoding="utf-8")
    print(json.dumps({"ok": True, "subject_digest": digest,
                      "file_count": len(entries), "path": str(out)},
                     ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
