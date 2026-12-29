# -*- coding: utf-8 -*-
"""Read-only adapter boundary to gen1 five-family primitives (PAVE/IOEL/SPFR).

gen1 Owner acceptance remains PENDING; gen1 sources are read-only references.
This adapter never writes into gen1; it imports functions from gen1 src when present.
"""
from __future__ import annotations
import os, sys, tempfile
from pathlib import Path
from typing import Any

from ..common import BoardRefusal, CLAIM_CEILING, refuse

# __file__ = gen2/board/contracts/adapters/gen1_adapter.py -> parents[4] = SWNF GENIE_Workspace
GEN1_SRC = Path(__file__).resolve().parents[4] / "gen1" / "src"
GEN1_ROOT = GEN1_SRC.parent

def gen1_available() -> bool:
    return (GEN1_SRC / "swngenie" / "pave.py").exists()

def _ensure_path() -> None:
    if not gen1_available():
        refuse("GEN1_UNAVAILABLE", "gen1_adapter", str(GEN1_SRC), "gen1 src not found (read-only boundary)")
    p = str(GEN1_SRC)
    if p not in sys.path:
        sys.path.insert(0, p)

FORBIDDEN_IOEL_PAYLOAD_KEYS = {
    "completion", "verdict", "completed", "accepted", "accepted_by", "task_done",
    "done", "status", "erc", "release", "evolution_accepted",
}

def validate_worker_payload(payload: Any) -> list[str]:
    """IOEL payload guard: worker cannot submit completion/verdict (replicates gen1 rule)."""
    errs: list[str] = []
    if not isinstance(payload, dict):
        return ["worker payload must be object"]
    for k in payload.keys():
        if str(k).lower() in FORBIDDEN_IOEL_PAYLOAD_KEYS:
            errs.append(f"FORBIDDEN_WORKER_PAYLOAD_KEY:{k}")
    return errs

def check_worker_payload(payload: Any) -> None:
    errs = validate_worker_payload(payload)
    if errs:
        refuse("IOEL_COMPLETION_FORBIDDEN", "ioel_guard", "payload", ";".join(errs))

def pave_evaluate_erc(basis: dict) -> dict:
    """Call gen1 PAVE.evaluate_erc (read-only import). Returns dict; on refusal returns typed dict."""
    _ensure_path()
    try:
        from swngenie import pave  # type: ignore
        return pave.evaluate_erc(basis, p0_closed=True)
    except Exception as exc:  # typed refusal from PAVE (TypedRefusal) or other
        if hasattr(exc, "to_dict"):
            return {"ok": False, "refusal": exc.to_dict()}
        return {"ok": False, "refusal": {"code": "PAVE_ADAPTER_ERROR", "reason": str(exc)}}

class IoelJournal:
    """Thin read/write wrapper around gen1 IOEL ExecutionJournal inside gen2 data path only."""
    def __init__(self, db_path: os.PathLike[str] | str):
        _ensure_path()
        from swngenie.ioel import ExecutionJournal  # type: ignore
        self._impl = ExecutionJournal(db_path)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._impl, name)

    def close(self) -> None:
        self._impl.close()

def spfr_project_readonly(truth_events: list[dict], out_dir: os.PathLike[str] | str) -> dict:
    """Call gen1 SPFR project (read-only projection prototype) into a gen2-controlled dir."""
    _ensure_path()
    from swngenie.spfr import project, projection_digest  # type: ignore
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    res = project(truth_events, str(out))
    return {"project_result": res, "projection_digest": projection_digest(str(out))}


