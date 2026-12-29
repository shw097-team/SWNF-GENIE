"""SPFR full form — read-only projection / zero-permission nameplates."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from .common import canonical_json, now_utc, sha256_json, sha256_text


def _nameplate(event: dict) -> dict:
    return {
        "label": event.get("label") or event.get("seat_id") or event.get("actor") or "unknown",
        "role": event.get("role") or "viewer",
        "lease_digest": event.get("lease_digest"),
        "permissions": [],
        "token": None,
        "authoritative": False,
        "source_event_digest": event.get("digest") or sha256_json(event),
    }


def project(truth_events: list[dict], out_dir: str | Path) -> dict:
    """Deterministic read-only projection. Owner accept/reject only from truth events."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    events = sorted(truth_events, key=lambda e: canonical_json(e))
    nameplates = [_nameplate(e) for e in events]
    owner_decision = None
    for e in events:
        if str(e.get("type", "")).upper() in ("OWNER_ACCEPT", "OWNER_REJECT"):
            owner_decision = {"type": str(e["type"]).upper(), "actor": e.get("actor"), "event_digest": e.get("digest") or sha256_json(e)}
    body = {
        "schema": "GENIEFULL-SPFR-PROJECTION/1",
        "generated_from_events": len(events),
        "truth_events_digest": sha256_json(events),
        "nameplates": nameplates,
        "owner_decision": owner_decision,
        "authoritative": False,
        "claim_ceiling": "TEST_ENV_ONLY",
    }
    body["projection_digest"] = "sha256:" + sha256_json(body)
    (out / "projection.json").write_text(json.dumps(body, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (out / "nameplates.json").write_text(json.dumps(nameplates, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return body


def projection_digest(out_dir: str | Path) -> str:
    p = Path(out_dir) / "projection.json"
    data = json.loads(p.read_text(encoding="utf-8"))
    return data["projection_digest"]


def verify_projection(out_dir: str | Path) -> dict:
    out = Path(out_dir)
    p = out / "projection.json"
    if not p.exists():
        return {"ok": False, "reason": "MISSING_PROJECTION"}
    data = json.loads(p.read_text(encoding="utf-8"))
    body = {k: v for k, v in data.items() if k != "projection_digest"}
    ok_digest = data.get("projection_digest") == "sha256:" + sha256_json(body)
    np = out / "nameplates.json"
    ok_np = np.exists() and json.loads(np.read_text(encoding="utf-8")) == data.get("nameplates")
    zero_perms = all(n.get("permissions") == [] and n.get("token") is None and n.get("authoritative") is False for n in data.get("nameplates", []))
    return {"ok": bool(ok_digest and ok_np and zero_perms), "digest_ok": ok_digest, "nameplates_ok": ok_np, "zero_permission_ok": zero_perms}


def delete_projection(out_dir: str | Path) -> None:
    out = Path(out_dir)
    if out.exists():
        for child in out.iterdir():
            if child.is_dir():
                shutil.rmtree(child)
            else:
                child.unlink()


def rebuild(truth_events: list[dict], out_dir: str | Path) -> dict:
    delete_projection(out_dir)
    return project(truth_events, out_dir)
