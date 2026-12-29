# -*- coding: utf-8 -*-
"""Nine-dimension baseline check contract (MAKER receiving end) + structured return slip.

Policy source: 2026-12-29 (AMBP v1.0 / this ticket instruction).
Missing or failed baseline -> STRUCTURED_RETURN, zero dispatch.
"""
from __future__ import annotations
from .common import POLICY_SOURCE_DATE

NINE_DIMS = [
    ("R1", "用戶現況"),
    ("R2", "原始意圖"),
    ("R3", "設計/升級原意"),
    ("R4", "需求/痛點"),
    ("R5", "技術選型"),
    ("R6", "目標"),
    ("R7", "要求"),
    ("R8", "功能"),
    ("R9", "能力四判準（存在/齊全/新鮮/對位）"),
]
DIM_IDS = [d[0] for d in NINE_DIMS]
ALIGNED_VERDICTS = {"ALIGNED", "ALIGNED_WITH_RECORDED_CONFLICT", "ALIGNED_GAP_TO_BUILD",
                    "ALIGNED_PENDING_IMPLEMENTATION", "PASS"}


def validate_baseline(baseline: dict | None) -> list[str]:
    errs: list[str] = []
    if not isinstance(baseline, dict):
        return ["baseline receipt missing or not an object"]
    if baseline.get("result") != "PASS":
        errs.append(f"baseline result is {baseline.get('result')!r}, must be PASS")
    dims = baseline.get("dimensions")
    if not isinstance(dims, list):
        errs.append("baseline.dimensions missing")
        return errs
    seen = {}
    for d in dims:
        if not isinstance(d, dict):
            errs.append("baseline dimension entry not an object")
            continue
        sid = d.get("dim_id")
        if sid in seen:
            errs.append(f"duplicate dimension {sid}")
        seen[sid] = d
        if not d.get("anchors") or d.get("anchors") in ("", "MISSING"):
            errs.append(f"dimension {sid} lacks anchors")
        if d.get("verdict") not in ALIGNED_VERDICTS:
            errs.append(f"dimension {sid} verdict not aligned: {d.get('verdict')!r}")
    for did in DIM_IDS:
        if did not in seen:
            errs.append(f"missing dimension {did}")
    return errs


def structured_return_slip(baseline: dict | None, *, anchors_checked: list[str] | None = None) -> dict:
    """Build a structured return slip (only the missing dimensions, no code/dispatch)."""
    missing_dims: list[str] = []
    missing_evidence: list[str] = []
    if not isinstance(baseline, dict) or not isinstance(baseline.get("dimensions"), list):
        missing_dims = list(DIM_IDS)
        missing_evidence.append("nine-dimension baseline receipt (NINE-DIM-BASELINE-CHECK.json)")
    else:
        by_id = {d.get("dim_id"): d for d in baseline.get("dimensions", []) if isinstance(d, dict)}
        for did, name in NINE_DIMS:
            d = by_id.get(did)
            if d is None:
                missing_dims.append(did)
                missing_evidence.append(f"dimension {did} ({name}) anchor + conclusion")
            elif not d.get("anchors"):
                missing_dims.append(did)
                missing_evidence.append(f"dimension {did} anchor file/section")
            elif d.get("verdict") not in ALIGNED_VERDICTS:
                missing_dims.append(did)
                missing_evidence.append(f"dimension {did} reconciliation conclusion (got {d.get('verdict')!r})")
        if baseline.get("result") != "PASS" and not missing_dims:
            missing_dims = [d.get("dim_id") for d in baseline.get("dimensions", []) if isinstance(d, dict) and d.get("dim_id")]
            missing_evidence.append("baseline.result must be PASS")
    return {
        "type": "STRUCTURED_RETURN",
        "code": "BASELINE_INCOMPLETE",
        "policy_source": POLICY_SOURCE_DATE,
        "missing_dimensions": missing_dims,
        "missing_evidence": missing_evidence,
        "anchors_checked": anchors_checked or [],
        "recommended_scope": "只補缺維基線證據（唯讀回溯原件），不施工、不派工、零 dispatch",
        "dispatch_count": 0,
        "code_written": 0,
    }
