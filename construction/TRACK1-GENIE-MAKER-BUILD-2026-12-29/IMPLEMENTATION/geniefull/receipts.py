"""Executed-receipt builder and fake-completion scanner."""

from __future__ import annotations

import re
from pathlib import Path

from .common import TypedRefusal, now_utc, sha256_json, sha256_text

COMPLETION_WORDS = re.compile(r"\b(PASS|PASSED|DONE|COMPLETE|COMPLETED|ACCEPTED|QUALIFIED|PRODUCTION)\b", re.I)


def build_executed_receipt(
    case_id: str,
    command: list[str],
    cwd: str,
    exit_code: int,
    raw_stdout: str,
    raw_stderr: str,
    observed_outcome: dict,
    verifier: str,
    subject_digest: str,
) -> dict:
    """A receipt is valid only if it binds a real command, exit code and raw output hash."""
    if not command or not cwd or not subject_digest or not verifier:
        raise TypedRefusal("RECEIPT_REQUIRED_FIELDS_MISSING")
    if exit_code is None:
        raise TypedRefusal("RECEIPT_EXIT_CODE_REQUIRED")
    if raw_stdout is None:
        raise TypedRefusal("RECEIPT_RAW_STDOUT_REQUIRED")
    rec = {
        "schema": "GENIEFULL-EXECUTED-RECEIPT/1",
        "case_id": case_id,
        "command": list(command),
        "cwd": cwd,
        "exit_code": int(exit_code),
        "raw_stdout_sha256": sha256_text(raw_stdout),
        "raw_stderr_sha256": sha256_text(raw_stderr or ""),
        "observed_outcome": observed_outcome,
        "verifier": verifier,
        "verifier_verdict": "PASS" if exit_code == 0 and observed_outcome.get("ok") is True else "FAIL",
        "subject_digest": subject_digest,
        "claim_ceiling": "TEST_ENV_ONLY",
        "created_at_utc": now_utc(),
    }
    rec["receipt_digest"] = "sha256:" + sha256_json({k: v for k, v in rec.items() if k != "receipt_digest"})
    return rec


def fake_completion_scan(claim_text: str, has_receipt: bool, receipt_digest: str | None = None) -> dict:
    """Flag completion words that lack an executed receipt digest."""
    has_word = bool(COMPLETION_WORDS.search(claim_text or ""))
    ok = True
    findings = []
    if has_word and not (has_receipt and receipt_digest):
        ok = False
        findings.append({"code": "COMPLETION_CLAIM_WITHOUT_RECEIPT", "claim_excerpt": (claim_text or "")[:200]})
    if receipt_digest and not re.fullmatch(r"sha256:[0-9a-f]{64}", receipt_digest):
        ok = False
        findings.append({"code": "INVALID_RECEIPT_DIGEST"})
    return {"ok": ok, "has_completion_word": has_word, "has_receipt": bool(has_receipt),
            "findings": findings, "claim_ceiling": "TEST_ENV_ONLY"}


def scan_tree_for_fake_completion(root: str | Path, receipt_index: dict[str, str] | None = None) -> dict:
    """Scan markdown docs for completion claims lacking a referenced sha256 receipt."""
    root = Path(root)
    receipt_index = receipt_index or {}
    findings = []
    for p in sorted(root.rglob("*.md")):
        text = p.read_text(encoding="utf-8", errors="ignore")
        for m in COMPLETION_WORDS.finditer(text):
            line_start = text.rfind("\n", 0, m.start()) + 1
            line_end = text.find("\n", m.end())
            line = text[line_start: line_end if line_end != -1 else len(text)]
            if "sha256:" in line or "receipt" in line.lower():
                continue
            rel = p.relative_to(root).as_posix()
            findings.append({"file": rel, "word": m.group(0), "line": line.strip()[:180]})
    return {"ok": True, "note": "scanner is advisory; formal claims bind via receipts", "findings_count": len(findings),
            "findings_sample": findings[:30]}
