"""CAME full form — write gate, quarantine, as-of/TTL, shared-only retrieval, manifest."""

from __future__ import annotations

import datetime as _dt
import json
import sqlite3
from pathlib import Path
from typing import Any

from .common import TypedRefusal, canonical_json, now_utc, sha256_json


class MemoryStore:
    def __init__(self, db_path: str | Path):
        self.db_path = str(db_path)
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row
        self._init()

    def _init(self) -> None:
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS memories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                content TEXT NOT NULL,
                provenance TEXT,
                source TEXT,
                source_as_of TEXT,
                ttl_days INTEGER,
                shared INTEGER NOT NULL DEFAULT 0,
                state TEXT NOT NULL,
                acceptance_digest TEXT,
                superseded_by INTEGER,
                created_at TEXT NOT NULL
            );
            """
        )
        try:
            self.conn.execute(
                "CREATE VIRTUAL TABLE IF NOT EXISTS memories_fts USING fts5(title, content, content='memories', content_rowid='id')"
            )
            self.conn.executescript(
                """
                CREATE TRIGGER IF NOT EXISTS memories_ai AFTER INSERT ON memories BEGIN
                  INSERT INTO memories_fts(rowid, title, content) VALUES (new.id, new.title, new.content);
                END;
                CREATE TRIGGER IF NOT EXISTS memories_ad AFTER DELETE ON memories BEGIN
                  INSERT INTO memories_fts(memories_fts, rowid, title, content) VALUES('delete', old.id, old.title, old.content);
                END;
                CREATE TRIGGER IF NOT EXISTS memories_au AFTER UPDATE ON memories BEGIN
                  INSERT INTO memories_fts(memories_fts, rowid, title, content) VALUES('delete', old.id, old.title, old.content);
                  INSERT INTO memories_fts(rowid, title, content) VALUES (new.id, new.title, new.content);
                END;
                """
            )
            self._fts = True
        except sqlite3.OperationalError:
            self._fts = False
        self.conn.commit()

    def write_gate(self, record: dict, acceptance: dict | None, now: str | None = None) -> dict:
        """Acceptance-gated write. Unaccepted or unverifiable data quarantines shared=False."""
        now = now or now_utc()
        title = str(record.get("title", "")).strip()
        content = str(record.get("content", "")).strip()
        if not title or not content:
            raise TypedRefusal("MEMORY_TITLE_CONTENT_REQUIRED")
        accepted = isinstance(acceptance, dict) and acceptance.get("state") == "ACCEPTED" and bool(acceptance.get("digest"))
        if accepted:
            missing = [k for k in ("provenance", "source", "source_as_of", "ttl_days") if record.get(k) in (None, "")]
            if missing:
                accepted = False
                state = "QUARANTINE"
            else:
                state = "SHARED_ACCEPTED"
        else:
            state = "QUARANTINE"
        shared = 1 if state == "SHARED_ACCEPTED" and bool(record.get("shared", True)) else 0
        ttl_days = int(record.get("ttl_days") or 30)
        cur = self.conn.execute(
            "INSERT INTO memories(title,content,provenance,source,source_as_of,ttl_days,shared,state,acceptance_digest,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (
                title, content, record.get("provenance"), record.get("source"),
                record.get("source_as_of"), ttl_days, shared, state,
                acceptance.get("digest") if isinstance(acceptance, dict) else None, now,
            ),
        )
        self.conn.commit()
        return {"id": cur.lastrowid, "state": state, "shared": bool(shared)}

    def supersede(self, old_id: int, new_id: int) -> None:
        self.conn.execute("UPDATE memories SET superseded_by=? WHERE id=?", (new_id, old_id))
        self.conn.commit()

    def query(self, text: str, as_of: str | None = None, limit: int = 50) -> list[dict]:
        """Only shared + accepted + not expired + not superseded."""
        as_of_dt = _parse_dt(as_of or now_utc())
        if not text.strip():
            return []
        if self._fts:
            try:
                rows = self.conn.execute(
                    "SELECT m.* FROM memories m JOIN memories_fts f ON m.id=f.rowid WHERE memories_fts MATCH ? AND m.shared=1 AND m.state='SHARED_ACCEPTED' AND m.superseded_by IS NULL LIMIT ?",
                    (text, limit),
                ).fetchall()
            except sqlite3.OperationalError:
                rows = self._like_query(text, limit)
        else:
            rows = self._like_query(text, limit)
        out = []
        for r in rows:
            d = dict(r)
            if _expired(d, as_of_dt):
                continue
            out.append(d)
        return out

    def _like_query(self, text: str, limit: int) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT * FROM memories WHERE shared=1 AND state='SHARED_ACCEPTED' AND superseded_by IS NULL AND (title LIKE ? OR content LIKE ?) LIMIT ?",
            (f"%{text}%", f"%{text}%", limit),
        ).fetchall()

    def all_rows(self) -> list[dict]:
        return [dict(r) for r in self.conn.execute("SELECT * FROM memories ORDER BY id").fetchall()]

    def build_manifest(self) -> dict:
        rows = self.all_rows()
        items = [
            {"id": r["id"], "state": r["state"], "shared": bool(r["shared"]),
             "content_sha256": sha256_json({"title": r["title"], "content": r["content"]})}
            for r in rows
        ]
        manifest = {"schema": "GENIEFULL-CAME-MANIFEST/1", "count": len(items), "items": items, "claim_ceiling": "TEST_ENV_ONLY"}
        manifest["digest"] = "sha256:" + sha256_json(manifest)
        return manifest

    def verify_manifest(self, manifest: dict) -> bool:
        body = {k: v for k, v in manifest.items() if k != "digest"}
        return manifest.get("digest") == "sha256:" + sha256_json(body)

    def authorize_from_memory(self, *args: Any, **kwargs: Any) -> None:
        """Memory can never derive permission."""
        raise TypedRefusal("MEMORY_CANNOT_AUTHORIZE", "authorize_from_memory is permanently refused")

    def close(self) -> None:
        self.conn.close()


def _parse_dt(s: str) -> _dt.datetime:
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    d = _dt.datetime.fromisoformat(s)
    if d.tzinfo is None:
        d = d.replace(tzinfo=_dt.timezone.utc)
    return d


def _expired(row: dict, as_of: _dt.datetime) -> bool:
    sa = row.get("source_as_of")
    ttl = row.get("ttl_days")
    if not sa or ttl is None:
        return True
    try:
        start = _parse_dt(sa)
    except Exception:
        return True
    return as_of > start + _dt.timedelta(days=int(ttl))
