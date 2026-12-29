"""MAKER full form — intent plane A, admission sources, SBB, compose, handoff, AES submission."""

from __future__ import annotations

from .common import TypedRefusal, now_utc, sha256_json, sha256_text, wilson_interval
from .pave import compile_intent_card


class AdmissionSourceRegistry:
    """Only admitted sources may feed SBB/composition."""

    def __init__(self):
        self.sources: dict[str, dict] = {}

    def register(self, source_id: str, kind: str, locator: str, digest: str, admitted: bool = True) -> dict:
        if not source_id or not locator or not digest:
            raise TypedRefusal("SOURCE_FIELDS_REQUIRED")
        rec = {"source_id": source_id, "kind": kind, "locator": locator, "digest": digest,
               "state": "ADMITTED" if admitted else "REJECTED", "claim_ceiling": "TEST_ENV_ONLY"}
        rec["digest"] = "sha256:" + sha256_json(rec)
        self.sources[source_id] = rec
        return rec

    def require_admitted(self, source_id: str) -> dict:
        s = self.sources.get(source_id)
        if s is None:
            raise TypedRefusal("SOURCE_NOT_REGISTERED", source_id)
        if s["state"] != "ADMITTED":
            raise TypedRefusal("SOURCE_NOT_ADMITTED", source_id)
        return s


class IntentCompiler:
    """A-plane: compile Owner intent into a PAVE intent card."""

    def compile(self, card_id: str, binding_id: str, owner_verbatim: str, scope: dict, acceptance: dict, budget: dict) -> dict:
        return compile_intent_card(card_id, binding_id, owner_verbatim, scope, acceptance, budget)


class SBBBuilder:
    """B-plane: build source-bound blocks from admitted sources."""

    def build(self, intent_card: dict, registry: AdmissionSourceRegistry, blocks: list[dict]) -> dict:
        if not blocks:
            raise TypedRefusal("SBB_EMPTY")
        out = []
        for i, b in enumerate(blocks):
            src = registry.require_admitted(b["source_id"])
            text = str(b.get("text", "")).strip()
            if not text:
                raise TypedRefusal("SBB_BLOCK_TEXT_REQUIRED", str(i))
            out.append({
                "block_id": f"SBB-{i+1:03d}", "source_id": src["source_id"],
                "source_digest": src["digest"], "locator": b.get("locator", src["locator"]),
                "text": text, "text_sha256": sha256_text(text),
                "concept_ids": list(b.get("concept_ids", [])),
            })
        env = {
            "schema": "GENIEFULL-MAKER-SBB/1", "intent_card_digest": intent_card["digest"],
            "blocks": out, "claim_ceiling": "TEST_ENV_ONLY", "created_at_utc": now_utc(),
        }
        env["digest"] = "sha256:" + sha256_json(env)
        return env


def compose_candidate(intent_card: dict, sbb: dict, template_id: str = "DECISION-PACK-V1", extra_sections: dict | None = None) -> dict:
    """Compose a candidate artifact from intent + SBB; candidate only, never an acceptance."""
    if not sbb.get("blocks"):
        raise TypedRefusal("SBB_EMPTY")
    lines = [
        f"# MAKER CANDIDATE — {template_id}",
        "",
        f"> intent_card={intent_card.get('card_id')} digest={intent_card.get('digest')}",
        "> status=CANDIDATE_ONLY | claim_ceiling=TEST_ENV_ONLY",
        "",
        "## Scope (from Owner intent)",
        "- in_scope: " + "; ".join(map(str, intent_card["scope"].get("in_scope", []))),
        "- out_of_scope: " + "; ".join(map(str, intent_card["scope"].get("out_of_scope", []))),
        "",
        "## Acceptance criteria (from Owner intent)",
    ]
    for c in intent_card["acceptance_definition"].get("criteria", []):
        lines.append(f"- {c}")
    lines += ["", "## Composed content (source-bound)"]
    for b in sbb["blocks"]:
        cites = " ".join(f"[{cid}]" for cid in b.get("concept_ids", []))
        lines.append(f"- ({b['block_id']} {b['source_id']} {b['locator']} sha256:{b['text_sha256'][:12]}) {b['text']} {cites}".rstrip())
    for title, body in (extra_sections or {}).items():
        lines += ["", f"## {title}", str(body)]
    text = "\n".join(lines) + "\n"
    cand = {
        "schema": "GENIEFULL-MAKER-CANDIDATE/1",
        "candidate_id": "CAND-" + sha256_text(text)[:16].upper(),
        "template_id": template_id,
        "intent_card_digest": intent_card["digest"],
        "sbb_digest": sbb["digest"],
        "status": "CANDIDATE_ONLY",
        "claim_ceiling": "TEST_ENV_ONLY",
        "touches": 1,
        "content_sha256": sha256_text(text),
        "content": text,
        "created_at_utc": now_utc(),
    }
    cand["candidate_identity"] = "sha256:" + sha256_json({k: v for k, v in cand.items() if k not in ("content", "created_at_utc")})
    return cand


def handoff_a_to_b(candidate: dict, checker_seat: str = "seat2") -> dict:
    """A→B handoff envelope: carries candidate identity, no acceptance authority."""
    h = {
        "schema": "GENIEFULL-MAKER-HANDOFF-A2B/1",
        "candidate_id": candidate["candidate_id"],
        "candidate_identity": candidate["candidate_identity"],
        "content_sha256": candidate["content_sha256"],
        "to_checker": checker_seat,
        "status": "HANDED_OFF",
        "acceptance_authority": False,
        "claim_ceiling": "TEST_ENV_ONLY",
        "created_at_utc": now_utc(),
    }
    h["digest"] = "sha256:" + sha256_json(h)
    return h


class FullMakerAESGate:
    """Full-form MAKER formal submission gate: checks structure/citations/claims, not truth."""

    REQUIRED = ("candidate_id", "intent_card_digest", "sbb_digest", "content_sha256", "status")

    def review(self, candidate: dict, intent_card: dict, handoff: dict) -> dict:
        reasons = []
        for k in self.REQUIRED:
            if not candidate.get(k):
                reasons.append(f"MISSING_{k}")
        if candidate.get("status") != "CANDIDATE_ONLY":
            reasons.append("STATUS_NOT_CANDIDATE_ONLY")
        if handoff.get("candidate_identity") != candidate.get("candidate_identity"):
            reasons.append("HANDOFF_IDENTITY_MISMATCH")
        if candidate.get("intent_card_digest") != intent_card.get("digest"):
            reasons.append("INTENT_CARD_MISMATCH")
        text = str(candidate.get("content", ""))
        if "out_of_scope" not in text:
            reasons.append("OUT_OF_SCOPE_SECTION_MISSING")
        if "TEST_ENV_ONLY" not in text:
            reasons.append("CLAIM_CEILING_MISSING")
        if candidate.get("touches", 99) > 1:
            reasons.append("OWNER_TOUCHES_GT_1")
        decision = "ACCEPTED" if not reasons else "RETURNED"
        rec = {
            "schema": "GENIEFULL-MAKER-AES-SUBMISSION/1",
            "submission_id": "AES-SUB-" + str(candidate.get("candidate_id", "UNKNOWN")),
            "candidate_id": candidate.get("candidate_id"),
            "decision": decision,
            "return_reasons": reasons,
            "claim_ceiling": "TEST_ENV_ONLY",
            "decided_at_utc": now_utc(),
        }
        rec["digest"] = "sha256:" + sha256_json(rec)
        return rec


def formal_return_summary(submissions: list[dict]) -> dict:
    n = len(submissions)
    returned = sum(1 for s in submissions if s.get("decision") == "RETURNED")
    accepted = n - returned
    lo, hi = wilson_interval(accepted, n) if n else (0.0, 1.0)
    return {
        "schema": "GENIEFULL-MAKER-FORMAL-RETURN-SUMMARY/1",
        "n": n, "accepted": accepted, "returned": returned,
        "return_rate": (returned / n) if n else None,
        "one_pass_rate": (accepted / n) if n else None,
        "one_pass_wilson95": {"lower": lo, "upper": hi},
        "return_rate_wilson95": {"lower": 1 - hi if n else 0.0, "upper": 1 - lo if n else 1.0},
        "formal_pass": bool(n >= 20 and lo >= 0.80),
        "status": "PASS" if n >= 20 and lo >= 0.80 else "UNKNOWN",
        "label": "SAME_MODEL_BOUNDED_LOCAL_FULL_MAKER_GATE" if n else "NOT_RUN",
        "claim_ceiling": "TEST_ENV_ONLY",
        "created_at_utc": now_utc(),
    }
