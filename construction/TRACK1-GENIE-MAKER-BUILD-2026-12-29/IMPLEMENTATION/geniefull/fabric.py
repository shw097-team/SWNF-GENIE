"""Fabric / onboarding / E12 / Track3 interfaces (read-only consumers)."""

from __future__ import annotations

import csv
import json
import os
import re
from pathlib import Path
from typing import Any

from .common import TypedRefusal, load_json, now_utc, sha256_file, sha256_json, sha256_text

TICKET_ROOT = Path(__file__).resolve().parents[2]
SWNF_ROOT = TICKET_ROOT.parent
if os.environ.get("GENIEFULL_SWNF_ROOT"):
    # restore-drill support: restored code tree sits under seal/restore-drill;
    # explicit override pins the read-only input root without changing code.
    SWNF_ROOT = Path(os.environ["GENIEFULL_SWNF_ROOT"]).resolve()
E12_ROOT = SWNF_ROOT.parent
AES_WORKSPACE = E12_ROOT.parent / "AES_Workspace"

TRACK3_ROOT = SWNF_ROOT / "TRACK3-BASELINE-V1.1-2026-12-28"
BASELINE_DIR = TRACK3_ROOT / "baseline-v1.1"
TRACK2_CLOSURE = E12_ROOT / "AES_CKRS_LOOP_E12_CRE_KAF_BLUEPRINT_2026-12-25" / "track2-closure-2026-12-29"
GEN1_SWNF = SWNF_ROOT / "SWNF GENIE_Workspace" / "gen1"
GEN1_MAKER = SWNF_ROOT / "GENIE MAKER_Workspace" / "gen1"

BASELINE_VERSION = "baseline-v1.1"
PACK_DIGEST = "sha256:80472a081d961ea1f811ca2cc6c3e2aa1e59f8737e355a82b20b812dbc343a89"
LEGACY_V1_DIGEST = "v1:sha256:739405603b835538a87647b9bafab5b027e8522b59e428a4de769189879a12f5"
ACCEPTED_CITATION_DIGESTS = {
    LEGACY_V1_DIGEST,
    "sha256:739405603b835538a87647b9bafab5b027e8522b59e428a4de769189879a12f5",
    PACK_DIGEST,
    "v1.1:" + PACK_DIGEST,
}
CLAIM_CEILING = "TEST_ENV_ONLY"


class BaselineIndex:
    """In-memory read-only index of baseline-v1.1."""

    def __init__(self, root: Path = TRACK3_ROOT):
        self.root = Path(root)
        base = self.root / "baseline-v1.1"
        self.version = load_json(base / "VERSION.json")
        self.pack_digest = self.version.get("version_digest") or PACK_DIGEST
        self.manifest = load_json(base / "BASELINE-MANIFEST.json")
        self.concepts: dict[str, dict] = {}
        with open(base / "concept-registry-v1.1.tsv", "r", encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f, delimiter="\t"):
                self.concepts[row["concept_id"]] = row
        self.aliases: dict[str, dict] = {}
        with open(base / "concept-aliases-v1.1.tsv", "r", encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f, delimiter="\t"):
                self.aliases[row["alias"]] = row
                self.aliases[row["alias_norm"]] = row
        self.conflicts: list[dict] = []
        with open(base / "conflicts-v1.1.tsv", "r", encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f, delimiter="\t"):
                self.conflicts.append(row)
        self.loser_terms: list[str] = []
        self.winner_terms: list[str] = []
        for c in self.conflicts:
            for field, dest in (("loser_terms", self.loser_terms), ("winner_terms", self.winner_terms)):
                raw = c.get(field) or ""
                try:
                    vals = json.loads(raw) if raw.strip().startswith("[") else [x.strip() for x in raw.split(",") if x.strip()]
                except Exception:
                    vals = [raw]
                for v in vals:
                    s = str(v).strip().strip('"')
                    if s and s not in dest:
                        dest.append(s)

    @property
    def concept_count(self) -> int:
        return len(self.concepts)

    def concept_name(self, cid: str) -> str:
        return self.concepts.get(cid, {}).get("canonical_name", "")


class CitationGate:
    """WO-CITATION-V1 gate + drift five-number denominators.

    Rules follow TRACK3 baseline-v1.1 drift-policy; extended to catch gaps found
    in real pre-v1.1 work orders (MISSING_BASELINE_CITATION, MISSING_CLAIM_CEILING,
    LOCATOR_MISMATCH_FOR_CONCEPT, BARE_CONCEPT_ID_WITHOUT_CITATION).
    """

    CITATION_RE = re.compile(r"\[(C11-[0-9a-f]{12})\|([^\]|]+)\|([^\]|]+)\|([^\]]+)\]")
    BARE_C11_RE = re.compile(r"(?<!\[)\bC11-[0-9a-f]{12}\b")
    SOURCE_PATTERNS = [
        r"SWNF\s*資料庫", r"SWNF\s*数据库", r"source\s*正本", r"源礦正本", r"源矿正本",
    ]
    DISCUSSION_PATTERNS = [r"討論\.md", r"讨论\.md", r"DISCUSSION-DRAFT"]

    def __init__(self, index: BaselineIndex | None = None):
        self.index = index or BaselineIndex()
        self.policy = load_json(self.index.root / "drift" / "drift-policy.json")
        self.accepted_digests = set(self.policy.get("accepted_version_digests", [])) | ACCEPTED_CITATION_DIGESTS
        self._losers = sorted({t for t in self.index.loser_terms if len(t) >= 2}, key=len, reverse=True)
        self._alias_keys = sorted({k for k in self.index.aliases if k and len(k) >= 2}, key=len, reverse=True)
        self._canonical_names = {v.get("canonical_name", "") for v in self.index.concepts.values()}
        self._alias_to_canonical = {k: v.get("canonical_name") for k, v in self.index.aliases.items()}

    def _line_has_provenance_channel(self, line: str) -> bool:
        return "PROVENANCE_CHANNEL" in line and "TRACE-ID" in line

    def lint_citation(self, cid: str, locator: str, version: str, digest: str) -> list[dict]:
        out = []
        if not cid or not locator or not version or not digest:
            out.append({"code": "EMPTY_CITATION_SLOT", "detail": f"{cid}|{locator}|{version}|{digest}"})
            return out
        if cid not in self.index.concepts:
            out.append({"code": "OUT_OF_BASELINE_CONCEPT", "detail": cid})
        if version != BASELINE_VERSION:
            out.append({"code": "VERSION_DIGEST_MISMATCH", "detail": f"version={version}"})
        if digest not in self.accepted_digests:
            out.append({"code": "VERSION_DIGEST_MISMATCH", "detail": f"digest={digest}"})
        c = self.index.concepts.get(cid)
        if c and locator:
            expected = f"{c.get('primary_item_id')}:{c.get('primary_line')}"
            if locator not in (expected, c.get("primary_item_id"), c.get("primary_path")):
                if locator != expected:
                    out.append({"code": "LOCATOR_MISMATCH_FOR_CONCEPT", "detail": f"{cid}: {locator} != {expected}"})
        return out

    def lint(self, text: str, mode: str = "DESIGN") -> dict:
        violations: list[dict] = []
        lines = str(text).splitlines()
        citations = list(self.CITATION_RE.finditer(str(text)))
        for m in citations:
            cid, locator, version, digest = m.group(1), m.group(2), m.group(3), m.group(4)
            for v in self.lint_citation(cid, locator, version, digest):
                violations.append({**v, "line": text[: m.start()].count("\n") + 1})
        # Bare C11 ids not inside a proper citation
        for m in self.BARE_C11_RE.finditer(str(text)):
            inside = any(c.start() <= m.start() < c.end() for c in citations)
            if not inside:
                violations.append({"code": "BARE_CONCEPT_ID_WITHOUT_CITATION", "detail": m.group(0)})
                if m.group(0) not in self.index.concepts:
                    violations.append({"code": "OUT_OF_BASELINE_CONCEPT", "detail": m.group(0)})
        # explicit locator-mismatch diagnostic pattern: "C11-...: actual != expected"
        for m in re.finditer(r"(C11-[0-9a-f]{12})\s*[:：]\s*(L[0-9A-Z]+-\d+:\d+)\s*!=\s*(L[0-9A-Z]+-\d+:\d+)", str(text)):
            cid, actual, expected = m.group(1), m.group(2), m.group(3)
            c = self.index.concepts.get(cid)
            if c is not None:
                true_loc = f"{c.get('primary_item_id')}:{c.get('primary_line')}"
                if actual != true_loc:
                    violations.append({"code": "LOCATOR_MISMATCH_FOR_CONCEPT",
                                       "detail": f"{cid}: {actual} != {true_loc}"})
        for i, line in enumerate(lines, 1):
            if not line.strip():
                continue
            if any(re.search(p, line) for p in self.SOURCE_PATTERNS) and not self._line_has_provenance_channel(line):
                violations.append({"code": "DIRECT_SOURCE_MINE_BLOCKED", "line": i, "detail": line.strip()[:300]})
            if any(re.search(p, line) for p in self.DISCUSSION_PATTERNS) and not self._line_has_provenance_channel(line):
                violations.append({"code": "DISCUSSION_DRAFT_NOT_NORMATIVE", "line": i, "detail": line.strip()[:300]})
            # loser terms: skip lines that are explicitly provenance channel
            if not self._line_has_provenance_channel(line):
                for term in self._losers:
                    if term and term in line:
                        violations.append({"code": "SEALED_ALIAS_OR_LOSER_BLOCKED", "line": i, "detail": f"{term} :: {line.strip()[:240]}"})
                        break
                for alias in self._alias_keys:
                    if alias.isascii() and re.search(r"(?<![A-Za-z])" + re.escape(alias) + r"(?![A-Za-z])", line):
                        canon = self._alias_to_canonical.get(alias)
                        canonical_heading = bool(canon) and (f"**{canon}" in line or f"{canon}：" in line)
                        alias_usage = ("->" in line or "::" in line
                                       or re.search(re.escape(alias) + r"\s*(是|為|作|作為)", line) is not None)
                        if canon and alias != canon and not canonical_heading and alias_usage:
                            violations.append({"code": "SEALED_ALIAS_NOT_CANONICAL", "line": i, "detail": f"{alias} -> {canon}"})
                            break
        if mode.upper() == "WORKORDER":
            if "baseline_version=baseline-v1.1" not in text:
                violations.append({"code": "MISSING_BASELINE_CITATION", "detail": "missing baseline_version=baseline-v1.1"})
            if "claim_ceiling=TEST_ENV_ONLY" not in text:
                violations.append({"code": "MISSING_CLAIM_CEILING", "detail": "work order must state claim_ceiling=TEST_ENV_ONLY"})
            if "version_digest=" not in text:
                violations.append({"code": "MISSING_VERSION_DIGEST_HEADER", "detail": "missing version_digest header field"})
            if "concept_id=" not in text and not citations:
                violations.append({"code": "MISSING_BASELINE_CITATION", "detail": "no concept_id/citation"})
        elif mode.upper() == "DESIGN":
            if not citations and re.search(r"(規範|規格|必須|baseline-v1\.1|C11\|locator|citation|spec)", text, re.I):
                violations.append({"code": "MISSING_BASELINE_CITATION", "detail": "normative design text without citation"})
        # de-dup identical (code,detail,line)
        seen, uniq = set(), []
        for v in violations:
            key = (v.get("code"), v.get("detail"), v.get("line"))
            if key not in seen:
                seen.add(key)
                uniq.append(v)
        codes = sorted({v["code"] for v in uniq})
        return {
            "schema": "GENIEFULL-CITATION-LINT/1",
            "allowed": len(uniq) == 0,
            "violation_codes": codes,
            "violations": uniq,
            "citation_count": len(citations),
            "mode": mode.upper(),
            "claim_ceiling": CLAIM_CEILING,
            "checked_at_utc": now_utc(),
        }

    def drift_five_numbers(self, documents: list[dict], external_consumer_events: int = 0) -> dict:
        """Drift five numbers with explicit denominators and 'nobody is using it' flag."""
        total_citations = 0
        total_lines = 0
        counts = {
            "sealed_alias_references": 0,
            "direct_source_mine_citations": 0,
            "out_of_baseline_concept_references": 0,
            "old_wording_or_loser_hits": 0,
            "invalid_version_digest_citations": 0,
        }
        per_doc = []
        for d in documents:
            text = d.get("text", "")
            r = self.lint(text, mode=d.get("mode", "DESIGN"))
            cit = r["citation_count"]
            total_citations += cit
            total_lines += len([l for l in text.splitlines() if l.strip()])
            for v in r["violations"]:
                code = v["code"]
                if code == "SEALED_ALIAS_NOT_CANONICAL":
                    counts["sealed_alias_references"] += 1
                elif code == "SEALED_ALIAS_OR_LOSER_BLOCKED":
                    counts["old_wording_or_loser_hits"] += 1
                elif code == "DIRECT_SOURCE_MINE_BLOCKED":
                    counts["direct_source_mine_citations"] += 1
                elif code == "OUT_OF_BASELINE_CONCEPT":
                    counts["out_of_baseline_concept_references"] += 1
                elif code in ("VERSION_DIGEST_MISMATCH",):
                    counts["invalid_version_digest_citations"] += 1
            per_doc.append({"doc_id": d.get("doc_id"), "allowed": r["allowed"], "citation_count": cit,
                            "violation_codes": r["violation_codes"], "line_count": len(text.splitlines())})
        open_residuals = sum(1 for d in documents if d.get("open_residual_for_scope") is True)
        return {
            "schema": "GENIEFULL-DRIFT-FIVE-NUMBERS/1",
            "baseline_version": BASELINE_VERSION,
            "pack_digest": PACK_DIGEST,
            "external_consumer_events": external_consumer_events,
            "consumer_status": "NOBODY_USING_BASELINE_YET" if external_consumer_events == 0 else "CONSUMER_EVENTS_PRESENT",
            "consumer_note": "外部消費者事件=0：標『沒人用』，不得把 0 冒充『沒漂移』",
            "documents_scanned": len(documents),
            "non_empty_lines_denominator": total_lines,
            "citations_denominator": total_citations,
            "five_numbers": counts,
            "denominators": {
                "sealed_alias_references": {"numerator": counts["sealed_alias_references"], "denominator": total_citations, "unit": "citations"},
                "direct_source_mine_citations": {"numerator": counts["direct_source_mine_citations"], "denominator": total_lines, "unit": "lines"},
                "out_of_baseline_concept_references": {"numerator": counts["out_of_baseline_concept_references"], "denominator": total_citations, "unit": "citations"},
                "old_wording_or_loser_hits": {"numerator": counts["old_wording_or_loser_hits"], "denominator": total_lines, "unit": "lines"},
                "invalid_version_digest_citations": {"numerator": counts["invalid_version_digest_citations"], "denominator": total_citations, "unit": "citations"},
            },
            "open_residual_for_scope": open_residuals,
            "per_document": per_doc,
            "all_zero": all(v == 0 for v in counts.values()),
            "claim_ceiling": CLAIM_CEILING,
            "generated_at_utc": now_utc(),
        }


class DeltaRevalidationTrigger:
    """Baseline digest change → affected clauses/interfaces delta revalidation (explicit)."""

    def __init__(self, baseline_pack_digest: str = PACK_DIGEST):
        self.baseline_pack_digest = baseline_pack_digest

    def evaluate(self, new_pack_digest: str, change_class: str, changed_concepts: list[str], changed_interfaces: list[str]) -> dict:
        digest_changed = new_pack_digest != self.baseline_pack_digest
        required = bool(digest_changed)
        reasons = []
        if digest_changed:
            reasons.append("PACK_DIGEST_CHANGED")
        if change_class == "MAJOR":
            required = True
            reasons.append("MAJOR_CHANGE")
        if change_class == "MINOR" and changed_concepts:
            required = True
            reasons.append("MINOR_CONCEPT_CHANGE")
        if changed_interfaces:
            required = True
            reasons.append("INTERFACE_CHANGE")
        return {
            "delta_revalidation_required": required,
            "reasons": reasons,
            "old_pack_digest": self.baseline_pack_digest,
            "new_pack_digest": new_pack_digest,
            "changed_concepts_count": len(changed_concepts or []),
            "changed_interfaces": list(changed_interfaces or []),
            "affected_scope": ["AMBP clauses", "acceptance cases", "Track2 supply gate", "Track3 consumer support pack", "S3 reconciliation"],
            "claim_ceiling": CLAIM_CEILING,
        }


class Track2SupplyIntake:
    """Finalized-envelope intake + per-item shadow gate over Track2 supply-v3 (read-only)."""

    def __init__(self, closure_root: Path = TRACK2_CLOSURE, index: BaselineIndex | None = None):
        self.closure = Path(closure_root)
        self.index = index or BaselineIndex()
        self.envelope_path = self.closure / "shadow" / "TRACK1-HANDOFF-ENVELOPE-V3.json"
        self.manifest_path = self.closure / "supply-v3" / "SUPPLY-MANIFEST.json"
        self.receipt_path = self.closure / "supply-v3" / "SUPPLY-RECEIPT.json"

    def validate_envelope(self) -> dict:
        raw_env = self.envelope_path.read_bytes()
        raw_manifest = self.manifest_path.read_bytes()
        env = json.loads(raw_env.decode("utf-8"))
        manifest = json.loads(raw_manifest.decode("utf-8"))
        manifest_sha = sha256_json_bytes(raw_manifest)
        issues = []
        if env.get("intake_ready") is not True:
            issues.append("INTAKE_NOT_READY")
        if env.get("intake_blocked") is not False:
            issues.append("INTAKE_BLOCKED_FLAG")
        text = raw_env.decode("utf-8")
        if "__PENDING" in text or "{{" in text:
            issues.append("PLACEHOLDER_REMAINS")
        if env.get("manifest_sha256") != manifest_sha or env.get("subject_sha256") != manifest_sha:
            issues.append("MANIFEST_SHA_MISMATCH")
        expected_adapter = sha256_text(f"{env.get('subject_sha256')}:{env.get('item_count')}")
        if env.get("adapter_digest") != expected_adapter:
            issues.append("ADAPTER_DIGEST_MISMATCH")
        if env.get("item_count") != manifest.get("effective_count") or env.get("effective_n") != manifest.get("effective_n"):
            issues.append("COUNT_MISMATCH")
        receipt = load_json(self.receipt_path)
        if receipt.get("manifest_sha256") != manifest_sha:
            issues.append("RECEIPT_MANIFEST_SHA_MISMATCH")
        return {
            "schema": "GENIEFULL-TRACK2-INTAKE/1",
            "ok": not issues, "issues": issues,
            "envelope_id": env.get("envelope_id"), "intake_ready": env.get("intake_ready"),
            "manifest_sha256": manifest_sha, "envelope_manifest_sha256": env.get("manifest_sha256"),
            "adapter_digest": env.get("adapter_digest"), "adapter_digest_expected": expected_adapter,
            "item_count": env.get("item_count"), "effective_n": env.get("effective_n"),
            "manifest_effective_count": manifest.get("effective_count"), "manifest_effective_n": manifest.get("effective_n"),
            "claim_ceiling": CLAIM_CEILING,
            "checked_at_utc": now_utc(),
            "envelope_sha256": sha256_json_bytes(raw_env),
            "manifest_path": str(self.manifest_path), "envelope_path": str(self.envelope_path),
        }

    def load_items(self) -> list[dict]:
        manifest = load_json(self.manifest_path)
        out = []
        base = self.closure / "supply-v3"
        for entry in manifest.get("entries", []):
            item_path = base / entry["item_path"].replace("supply-v3/", "")
            gate_path = base / entry["gate_result_path"].replace("supply-v3/", "")
            item = load_json(item_path) if item_path.exists() else None
            gate = load_json(gate_path) if gate_path.exists() else None
            out.append({
                "entry": entry,
                "item_path": str(item_path), "item_exists": item_path.exists(),
                "item_sha256_actual": sha256_file(item_path) if item_path.exists() else None,
                "gate_path": str(gate_path), "gate_exists": gate_path.exists(),
                "gate_sha256_actual": sha256_file(gate_path) if gate_path.exists() else None,
                "item": item, "gate": gate,
            })
        return out

    def decide(self, rec: dict) -> dict:
        """Shadow decision for a real supply item. PASS unless a concrete invariant fails."""
        e = rec["entry"]
        reasons = []
        if not rec["item_exists"] or rec["item"] is None:
            reasons.append("ITEM_MISSING")
        if not rec["gate_exists"] or rec["gate"] is None:
            reasons.append("GATE_RESULT_MISSING")
        if rec["item_sha256_actual"] != e.get("item_sha256"):
            reasons.append("ITEM_SHA_MISMATCH")
        if rec["gate_sha256_actual"] != e.get("gate_result_sha256"):
            reasons.append("GATE_RESULT_SHA_MISMATCH")
        if e.get("gate_final_verdict") != "FINAL_PASS":
            reasons.append("NOT_FINAL_PASS")
        item = rec["item"] or {}
        gate = rec["gate"] or {}
        if gate.get("final_verdict") != "FINAL_PASS":
            reasons.append("GATE_OBJECT_NOT_FINAL_PASS")
        quote = item.get("quote") or {}
        qtext = quote.get("quote_text", "")
        if not qtext or sha256_text(qtext) != quote.get("quote_sha256"):
            reasons.append("QUOTE_SHA_MISMATCH")
        ca = item.get("concept_alignment") or {}
        if ca.get("baseline_version") != BASELINE_VERSION:
            reasons.append("CONCEPT_BASELINE_VERSION_MISMATCH")
        if ca.get("pack_digest") != PACK_DIGEST:
            reasons.append("CONCEPT_PACK_DIGEST_MISMATCH")
        for cid in ca.get("concept_ids", []):
            if cid == "NO_CONCEPT_MATCH":
                continue  # explicit sentinel allowed by Track2 contract; not forced onto a concept
            if cid not in self.index.concepts:
                reasons.append(f"OUT_OF_BASELINE_CONCEPT:{cid}")
        if ca.get("concept_match_status") not in ("MATCHED", "NO_CONCEPT_MATCH"):
            reasons.append("UNKNOWN_CONCEPT_MATCH_STATUS")
        if item.get("claim_ceiling") != CLAIM_CEILING:
            reasons.append("CLAIM_CEILING_NOT_TEST_ENV_ONLY")
        vf = item.get("value_field_guard") or {}
        if vf.get("applicable") is True:
            if not vf.get("k0_floor") and vf.get("k0_floor") is not None:
                reasons.append("VALUE_FIELD_GUARD_INCOMPLETE")
        return {
            "supply_id": e.get("supply_id"), "candidate_id": e.get("candidate_id"),
            "decision": "PASS" if not reasons else "INTERCEPT",
            "reasons": reasons, "item_sha256": rec["item_sha256_actual"],
            "gate_result_sha256": rec["gate_sha256_actual"],
        }


def sha256_json_bytes(b: bytes) -> str:
    import hashlib
    return hashlib.sha256(b).hexdigest()
