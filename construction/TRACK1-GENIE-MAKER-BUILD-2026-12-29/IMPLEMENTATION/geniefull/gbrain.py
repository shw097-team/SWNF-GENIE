"""GBRAIN 資料腦 / CAME full inheritance — SWNDF nine semantic rules, claim schema,
multi-temporal authority, unverified-not-written, semantic model reconciliation.

Owner additive 2026-12-29. Naming chain: SWNDF concept matrix -> GBRAIN product
surface -> CAME technical implementation. This is a full-form implementation in
the ticket's own directory, NOT a Gen1 CAME thin-core patch.
"""

from __future__ import annotations

import copy
import datetime as _dt
from typing import Any

from .common import TypedRefusal, canonical_json, now_utc, sha256_json, sha256_text

CLAIM_CEILING = "TEST_ENV_ONLY"

NAMING_CHAIN = [
    {"level": "CONCEPT_MATRIX", "name": "SWNDF 語意世界資料場", "role": "概念母體；不定義真相、不施工", "authority_over_engine": False},
    {"level": "PRODUCT_SURFACE", "name": "GBRAIN 資料腦", "role": "GENIE 產品面；給使用者看的資料腦", "authority_over_engine": False},
    {"level": "TECH_IMPLEMENTATION", "name": "CAME — Context Atlas Memory Engine", "role": "可落地技術實現；給施工與驗收看的引擎", "authority_over_engine": False},
]

NINE_RULES = [
    ("SWNDF-R1", "Context＝derived projection；Memory＝durable state：主房脈絡是組裝視圖不是真相。",
     "GBrainStore.project_as_view() 唯讀；durable claims 不被 projection 改寫"),
    ("SWNDF-R2", "Checkpoint→Dehydrate→Rehydrate→Revalidate：保留來源指標、只壓衍生敘事、回來先 revalidate、永不還原舊對話當 canonical。",
     "checkpoint()/rehydrate() 標 canonical=false 並強制 revalidate"),
    ("SWNDF-R3", "Current-state/supersession：原子取代鏈、舊定案不復活、禁 silent last-write-wins、同 epoch 雙 ACTIVE 明示衝突不偷選。",
     "supersede() 保留舊帳；as_of() 隱藏 superseded；detect_conflicts() 回報同 epoch 雙 ACTIVE"),
    ("SWNDF-R4", "Semantic Interest/AOI＋token_budget：只撈任務相關局部視圖、預過濾後水合、不收全世界。",
     "query_budget() 依 token_budget 截取且 world_not_injected=true"),
    ("SWNDF-R5", "LLM Wiki 編譯層＋RAG 檢索層分工：WIKI 是編譯後長期知識（非真相），檢索只管當下拿什麼。",
     "wiki_projection() 標 compiled=true/truth=false；query 走 claims"),
    ("SWNDF-R6", "檢索複雜度階梯 R0–R9＋升級量測閘：Exact→ripgrep→FTS5/BM25 先行；向量／圖／GraphRAG 未過量測不啟用。",
     "retrieval_ladder() 預設只啟 EXACT/FTS5_BM25，VECTOR/GRAPH 需 gate"),
    ("SWNDF-R7", "Candidate writeback＋owner admission＋雙寫禁令：未驗收不入共享記憶；外部記憶輪子只回候選／投影，不得同為真相寫入者。",
     "write_claim() 無 accepted ERC 拒寫；write_from_external_wheel() 永久拒絕"),
    ("SWNDF-R8", "Steward 維護面分離：維護是 JIT 角色、無 canonical authority、提議者不得自驗破壞性變更、升降留收據。",
     "steward_propose() 無 canonical authority；steward_self_verify() 拒絕"),
    ("SWNDF-R9", "SourceRoot 最小握手：原文留原地，只存索引／指紋／游標，查找走封存不走脈絡。",
     "source_root_handshake() 回 original_stays_in_place=true/canonical_text_moved=false"),
]

LEGAL_POSITIONS = {"DECISION", "REDLINE", "GOAL", "PREFERENCE", "定案", "紅線", "目標", "偏好"}
CLAIM_STATUSES = {"CANDIDATE", "ACTIVE", "STALE", "SUPERSEDED", "WITHDRAWN", "TOMBSTONED"}
REQUIRED_CLAIM_FIELDS = (
    "claim_id", "claim", "source", "legal_position", "valid_from", "confidence",
    "status", "scope", "generation", "recorded_at", "support_set", "intent_binding_id",
)


def _parse_ts(s: str) -> _dt.datetime:
    if s is None:
        return None
    t = str(s)
    if t.endswith("Z"):
        t = t[:-1] + "+00:00"
    d = _dt.datetime.fromisoformat(t)
    if d.tzinfo is None:
        d = d.replace(tzinfo=_dt.timezone.utc)
    return d


def validate_claim(claim: dict) -> dict:
    """Claim schema: source/legal position/valid time/confidence/status + support set."""
    if not isinstance(claim, dict):
        raise TypedRefusal("CLAIM_SCHEMA_INVALID", "not a dict")
    missing = [k for k in REQUIRED_CLAIM_FIELDS if claim.get(k) in (None, "", [])]
    if missing:
        raise TypedRefusal("CLAIM_SCHEMA_INVALID", "missing:" + ",".join(missing))
    if claim.get("legal_position") not in LEGAL_POSITIONS:
        raise TypedRefusal("CLAIM_SCHEMA_INVALID", f"legal_position={claim.get('legal_position')}")
    if claim.get("status") not in CLAIM_STATUSES:
        raise TypedRefusal("CLAIM_SCHEMA_INVALID", f"status={claim.get('status')}")
    try:
        conf = float(claim.get("confidence"))
    except Exception:
        raise TypedRefusal("CLAIM_SCHEMA_INVALID", "confidence not numeric")
    if not (0.0 <= conf <= 1.0):
        raise TypedRefusal("CLAIM_SCHEMA_INVALID", f"confidence out of range:{conf}")
    if not isinstance(claim.get("support_set"), list) or len(claim.get("support_set")) < 1:
        raise TypedRefusal("CLAIM_SCHEMA_INVALID", "support_set must be non-empty list")
    try:
        vf = _parse_ts(claim.get("valid_from"))
        if claim.get("valid_until") is not None:
            vu = _parse_ts(claim.get("valid_until"))
            if vu <= vf:
                raise TypedRefusal("CLAIM_SCHEMA_INVALID", "valid_until must be > valid_from")
        _parse_ts(claim.get("recorded_at"))
    except TypedRefusal:
        raise
    except Exception as e:
        raise TypedRefusal("CLAIM_SCHEMA_INVALID", f"timestamp:{e}")
    out = copy.deepcopy(claim)
    out["confidence"] = conf
    out["schema"] = "GBRAIN-CLAIM/1"
    out["claim_ceiling"] = CLAIM_CEILING
    out["claim_digest"] = "sha256:" + sha256_json({k: v for k, v in out.items() if k != "claim_digest"})
    return out


class GBrainStore:
    """In-process GBRAIN durable state + multi-temporal claim authority.

    CAME engine implementation; no control plane / no MAKER / no acceptor authority.
    """

    def __init__(self, concept_index: dict | None = None, engine_model_version: str = "CAME-GBRAIN/1.0"):
        self.claims: dict[str, dict] = {}
        self.events: list[dict] = []
        self.concept_index = concept_index or {}
        self.engine_model_version = engine_model_version
        self.projection = None

    def _event(self, kind: str, **detail: Any) -> dict:
        e = {"seq": len(self.events) + 1, "kind": kind, "ts_utc": now_utc(), **detail, "claim_ceiling": CLAIM_CEILING}
        e["digest"] = "sha256:" + sha256_json(e)
        self.events.append(e)
        return e

    # --- write authority ---
    def write_claim(self, claim: dict, acceptance: dict | None, actor: str = "came") -> dict:
        """Unverified (no accepted ERC) is refused and NOT written."""
        if not (isinstance(acceptance, dict) and acceptance.get("state") == "ACCEPTED" and acceptance.get("digest")):
            raise TypedRefusal("UNVERIFIED_WRITE_REFUSED", "accepted ERC receipt required; unverified not written")
        c = validate_claim(claim)
        if c["claim_id"] in self.claims:
            raise TypedRefusal("CLAIM_ID_DUPLICATE", c["claim_id"])
        c["admitted_by"] = actor
        c["acceptance_digest"] = acceptance["digest"]
        self.claims[c["claim_id"]] = c
        self._event("CLAIM_ACTIVATED", claim_id=c["claim_id"], acceptance_digest=acceptance["digest"])
        return copy.deepcopy(c)

    def stage_candidate(self, claim: dict, actor: str = "came") -> dict:
        """Candidate staging (non-authoritative). Does not enter authoritative store."""
        c = validate_claim({**claim, "status": "CANDIDATE"})
        if c["claim_id"] in self.claims:
            raise TypedRefusal("CLAIM_ID_DUPLICATE", c["claim_id"])
        c["admitted"] = False
        c["stage_only"] = True
        self._pending = getattr(self, "_pending", {})
        self._pending[c["claim_id"]] = c
        self._event("CLAIM_CANDIDATE_STAGED", claim_id=c["claim_id"])
        return copy.deepcopy(c)

    def admit_candidate(self, claim_id: str, acceptance: dict | None, actor: str = "came") -> dict:
        if not (isinstance(acceptance, dict) and acceptance.get("state") == "ACCEPTED" and acceptance.get("digest")):
            raise TypedRefusal("UNVERIFIED_WRITE_REFUSED", claim_id)
        pending = getattr(self, "_pending", {})
        if claim_id not in pending:
            raise TypedRefusal("CANDIDATE_NOT_FOUND", claim_id)
        c = pending.pop(claim_id)
        c = validate_claim({**c, "status": "ACTIVE"})
        c.pop("stage_only", None)
        c["admitted"] = True
        c["admitted_by"] = actor
        c["acceptance_digest"] = acceptance["digest"]
        self.claims[claim_id] = c
        self._event("CLAIM_ADMITTED_FROM_CANDIDATE", claim_id=claim_id, acceptance_digest=acceptance["digest"])
        return copy.deepcopy(c)

    def write_from_external_wheel(self, *args: Any, **kwargs: Any) -> None:
        """Double-write ban: external memory wheels only return candidates/projections."""
        raise TypedRefusal("EXTERNAL_WHEEL_CANNOT_WRITE_TRUTH", "external wheel may return candidate/projection only")

    def supersede(self, old_claim_id: str, new_claim: dict, acceptance: dict | None, actor: str = "came") -> dict:
        if old_claim_id not in self.claims:
            raise TypedRefusal("CLAIM_NOT_FOUND", old_claim_id)
        if not (isinstance(acceptance, dict) and acceptance.get("state") == "ACCEPTED" and acceptance.get("digest")):
            raise TypedRefusal("UNVERIFIED_WRITE_REFUSED", "supersede requires accepted ERC")
        nc = {**new_claim}
        nc.setdefault("supersedes_ref", old_claim_id)
        if nc.get("supersedes_ref") != old_claim_id:
            raise TypedRefusal("SUPERSEDES_REF_MISMATCH", old_claim_id)
        newrec = self.write_claim(nc, acceptance, actor)
        old = self.claims[old_claim_id]
        if old["status"] != "WITHDRAWN":
            old["status"] = "SUPERSEDED"
        self._event("CLAIM_SUPERSEDED", old=old_claim_id, new=newrec["claim_id"])
        return newrec

    # --- read authority (multi-temporal) ---
    def _is_superseded_at(self, c: dict, valid_time: _dt.datetime, known_at: _dt.datetime) -> bool:
        for other in self.claims.values():
            if other.get("supersedes_ref") != c["claim_id"]:
                continue
            if other.get("admitted") is False:
                continue
            if _parse_ts(other["recorded_at"]) > known_at:
                continue
            if _parse_ts(other["valid_from"]) <= valid_time:
                return True
        return False

    def as_of(self, valid_time: str, known_at: str, scope: str | None = None, strict_conflict: bool = False) -> list[dict]:
        vt, kt = _parse_ts(valid_time), _parse_ts(known_at)
        out = []
        for c in self.claims.values():
            if c.get("status") in ("CANDIDATE", "WITHDRAWN", "TOMBSTONED"):
                continue
            if c.get("admitted") is False:
                continue
            if _parse_ts(c["recorded_at"]) > kt:
                continue
            if _parse_ts(c["valid_from"]) > vt:
                continue
            if c.get("valid_until") is not None and _parse_ts(c["valid_until"]) < vt:
                continue
            if self._is_superseded_at(c, vt, kt):
                continue
            if scope is not None and c.get("scope") != scope:
                continue
            out.append(copy.deepcopy(c))
        if strict_conflict:
            conflicts = self.detect_conflicts(out)
            if conflicts:
                raise TypedRefusal("SAME_EPOCH_DOUBLE_ACTIVE_CONFLICT", str(len(conflicts)))
        return sorted(out, key=lambda x: (-x["confidence"], x["claim_id"]))

    def detect_conflicts(self, claims: list[dict] | None = None) -> list[dict]:
        pool = claims if claims is not None else [c for c in self.claims.values() if c.get("status") == "ACTIVE"]
        conflicts = []
        for i, a in enumerate(pool):
            for b in pool[i + 1:]:
                if a.get("scope") != b.get("scope") or a.get("generation") != b.get("generation"):
                    continue
                if a.get("claim_id") == b.get("claim_id"):
                    continue
                # if one supersedes the other, not a conflict
                if b.get("supersedes_ref") == a.get("claim_id") or a.get("supersedes_ref") == b.get("claim_id"):
                    continue
                # overlapping valid intervals?
                a0, a1 = _parse_ts(a["valid_from"]), _parse_ts(a["valid_until"]) if a.get("valid_until") else None
                b0, b1 = _parse_ts(b["valid_from"]), _parse_ts(b["valid_until"]) if b.get("valid_until") else None
                if a1 is not None and b0 > a1:
                    continue
                if b1 is not None and a0 > b1:
                    continue
                conflicts.append({"scope": a.get("scope"), "generation": a.get("generation"),
                                  "claim_a": a["claim_id"], "claim_b": b["claim_id"],
                                  "resolution": "EXPLICIT_CONFLICT_NOT_AUTO_PICKED"})
        return conflicts

    def query_budget(self, keyword: str, valid_time: str, known_at: str, token_budget: int = 200, scope: str | None = None) -> dict:
        """R4: task-local retrieval within an explicit token budget; never inject the world."""
        hits = []
        for c in self.as_of(valid_time, known_at, scope=scope):
            score = (c["claim"].count(keyword) if keyword else 0) * 2 + (1 if keyword in c.get("source", "") else 0)
            if score <= 0 and keyword:
                continue
            est_tokens = max(1, len(canonical_json(c)) // 16)
            hits.append((score, est_tokens, c))
        hits.sort(key=lambda x: (-x[0], -x[2]["confidence"], x[2]["claim_id"]))
        used, selected = 0, []
        for score, est, c in hits:
            if used + est > token_budget:
                continue
            used += est
            selected.append(c)
        return {"items": selected, "tokens_used_estimate": used, "token_budget": token_budget,
                "world_not_injected": True, "hits_considered": len(hits), "claim_ceiling": CLAIM_CEILING}

    # --- projections / checkpoints / wiki ---
    def project_as_view(self, valid_time: str, known_at: str) -> dict:
        """R1/R5: derived projection; not truth, not authoritative; deterministic digest."""
        items = self.as_of(valid_time, known_at)
        body = {
            "schema": "GBRAIN-PROJECTED-VIEW/1",
            "derived_projection": True, "truth": False, "authoritative": False,
            "item_count": len(items),
            "items": [{"claim_id": c["claim_id"], "claim": c["claim"], "legal_position": c["legal_position"],
                       "confidence": c["confidence"], "status": c["status"]} for c in items],
            "claim_ceiling": CLAIM_CEILING,
        }
        body["view_digest"] = "sha256:" + sha256_json(body)
        # keep the projection object but do NOT replace durable claims
        self.projection = body
        return copy.deepcopy(body)

    def wiki_projection(self, valid_time: str, known_at: str, scope: str | None = None) -> dict:
        """R5: compiled long-term knowledge view; non-truth, rebuildable."""
        items = self.as_of(valid_time, known_at, scope=scope)
        body = {"schema": "GBRAIN-WIKI-PROJECTION/1", "compiled": True, "truth": False,
                "authoritative": False, "rebuildable": True, "items": [
                    {"claim_id": c["claim_id"], "text": c["claim"], "legal_position": c["legal_position"]}
                    for c in items], "claim_ceiling": CLAIM_CEILING}
        body["digest"] = "sha256:" + sha256_json(body)
        return body

    def checkpoint(self, claim_ids: list[str] | None = None) -> dict:
        """R2: checkpoint keeps source pointers; never canonical; requires revalidate."""
        ids = claim_ids or list(self.claims.keys())
        cp = {
            "schema": "GBRAIN-CHECKPOINT/1", "canonical": False, "truth": False,
            "revalidate_required": True, "source_pointers": ids,
            "non_compressible_facts": [self.claims[i]["claim_digest"] for i in ids if i in self.claims],
            "claim_ceiling": CLAIM_CEILING,
        }
        cp["digest"] = "sha256:" + sha256_json(cp)
        return cp

    def rehydrate(self, checkpoint: dict, valid_time: str, known_at: str) -> dict:
        """R2: revalidate against current authority; old checkpoint content is never canonical."""
        if not checkpoint.get("revalidate_required"):
            raise TypedRefusal("CHECKPOINT_MUST_REVALIDATE")
        live = self.as_of(valid_time, known_at)
        live_ids = {c["claim_id"] for c in live}
        pointers = checkpoint.get("source_pointers", [])
        return {
            "schema": "GBRAIN-REHYDRATE/1", "canonical": False, "revalidated": True,
            "restored_from_checkpoint": False, "live_claim_ids": sorted(live_ids),
            "stale_pointers": [p for p in pointers if p not in live_ids],
            "items": live, "claim_ceiling": CLAIM_CEILING,
        }

    # --- retrieval ladder ---
    def retrieval_ladder(self, vector_gate_passed: bool = False, graph_gate_passed: bool = False) -> dict:
        """R6: exact -> FTS5/BM25 first; vector/graph only after measured gate."""
        ladder = [
            {"rung": "R0_EXACT", "enabled": True},
            {"rung": "R1_RIPGREP", "enabled": True},
            {"rung": "R2_FTS5_BM25", "enabled": True},
            {"rung": "R6_VECTOR", "enabled": bool(vector_gate_passed)},
            {"rung": "R8_GRAPH", "enabled": bool(graph_gate_passed)},
        ]
        return {"schema": "GBRAIN-RETRIEVAL-LADDER/1", "ladder": ladder,
                "active": [x["rung"] for x in ladder if x["enabled"]], "claim_ceiling": CLAIM_CEILING}

    # --- steward separation / source root ---
    def steward_propose(self, proposal: dict, actor: str = "steward-jit") -> dict:
        out = {"schema": "GBRAIN-STEWARD-PROPOSAL/1", "actor": actor, "proposal": proposal,
               "canonical_authority": False, "self_verification_allowed": False,
               "requires_independent_acceptance": True, "claim_ceiling": CLAIM_CEILING}
        out["digest"] = "sha256:" + sha256_json(out)
        return out

    def steward_self_verify(self, *args: Any, **kwargs: Any) -> None:
        raise TypedRefusal("PROPOSER_CANNOT_SELF_VERIFY", "maintenance proposal cannot self-verify")

    def source_root_handshake(self, path: str, locator: str, content_sha256: str) -> dict:
        """R9: original text stays in place; index/fingerprint/cursor only."""
        return {"schema": "GBRAIN-SOURCEROOT-HANDSHAKE/1", "original_path": path, "locator": locator,
                "original_stays_in_place": True, "canonical_text_moved": False,
                "index_only": True, "fingerprint": content_sha256,
                "cursor": {"path": path, "locator": locator}, "claim_ceiling": CLAIM_CEILING}

    # --- internal semantic model reconciliation protocol ---
    def reconcile_internal_model(self, claims: list[dict], concepts: dict | None = None,
                                 engine_model_version: str | None = None) -> dict:
        """Internal semantic model reconciliation: no silent merge, no self-resolved authority."""
        concepts = concepts if concepts is not None else self.concept_index
        claims = claims if claims is not None else list(self.claims.values())
        emv = engine_model_version or self.engine_model_version
        matched, definition_mismatch, missing_binding, extra_concepts = [], [], [], []
        referenced = set()
        for c in claims:
            cid = c.get("concept_id")
            if not cid or cid not in concepts:
                missing_binding.append({"claim_id": c.get("claim_id"), "concept_id": cid})
                continue
            referenced.add(cid)
            cdef = concepts[cid].get("definition_sha256") or "sha256:" + sha256_text(concepts[cid].get("definition", concepts[cid].get("canonical_name", "")))
            if c.get("semantic_model_concept_digest") and c.get("semantic_model_concept_digest") != cdef:
                definition_mismatch.append({"claim_id": c.get("claim_id"), "concept_id": cid,
                                            "claim_ref": c.get("semantic_model_concept_digest"), "baseline_ref": cdef})
            else:
                matched.append({"claim_id": c.get("claim_id"), "concept_id": cid})
        for cid in concepts:
            if cid not in referenced:
                extra_concepts.append(cid)
        conflicts = self.detect_conflicts()
        divergent = bool(definition_mismatch or missing_binding or conflicts)
        status = "CONSISTENT" if not divergent and len(claims) > 0 else ("DIVERGENT" if divergent else "UNKNOWN")
        out = {
            "schema": "GBRAIN-INTERNAL-MODEL-RECONCILIATION/1",
            "status": status, "engine_model_version": emv,
            "claims": len(claims), "concepts": len(concepts),
            "matched": matched[:100], "matched_count": len(matched),
            "definition_mismatch": definition_mismatch[:100], "definition_mismatch_count": len(definition_mismatch),
            "missing_concept_binding": missing_binding[:100], "missing_concept_binding_count": len(missing_binding),
            "unreferenced_concepts_count": len(extra_concepts),
            "conflicts": conflicts[:100], "conflicts_count": len(conflicts),
            "auto_merged": False, "authority_self_resolved": False,
            "requires_independent_adjudication": divergent,
            "claim_ceiling": CLAIM_CEILING,
        }
        out["digest"] = "sha256:" + sha256_json({k: v for k, v in out.items() if k != "digest"})
        return out

    def durable_state_digest(self) -> str:
        return "sha256:" + sha256_json([{k: c[k] for k in ("claim_id", "status", "claim_digest")} for c in
                                        sorted(self.claims.values(), key=lambda x: x["claim_id"])])


def inheritance_from_gen1_thin(thin_record: dict) -> dict:
    """Gen1 CAME thin-core record -> GBRAIN claim inheritance check.

    A thin CAME memory record cannot masquerade as full GBRAIN inheritance.
    """
    missing = [k for k in REQUIRED_CLAIM_FIELDS if thin_record.get(k) in (None, "", [])]
    for k in ("legal_position", "confidence", "valid_from", "recorded_at"):
        if k not in thin_record and k not in missing:
            missing.append(k)
    full = len(missing) == 0
    return {
        "schema": "GBRAIN-THIN-INHERITANCE-CHECK/1",
        "full_inheritance": bool(full),
        "missing_fields": missing,
        "claim_created": False,
        "gen1_thin_core_is_not_full_inheritance": True,
        "note": "Gen1 CAME thin-core lacks legal_position/confidence/valid-time/multi-temporal claim schema; cannot be claimed as full GBRAIN inheritance.",
        "claim_ceiling": CLAIM_CEILING,
    }


def nine_rules_selfcheck() -> dict:
    """Concrete executable checks for all nine SWNDF semantic rules on a temp store."""
    acc = {"state": "ACCEPTED", "digest": "sha256:" + "a" * 64}
    base = {
        "claim_id": "CL-1", "claim": "context is projection not truth", "source": "test",
        "legal_position": "定案", "valid_from": "2026-01-01T00:00:00Z", "valid_until": None,
        "confidence": 0.9, "status": "ACTIVE", "scope": "PAVE", "generation": 1,
        "recorded_at": "2026-12-29T00:00:00Z", "support_set": ["S-1"], "intent_binding_id": "IB-1",
    }
    st = GBrainStore()
    checks = {}
    c1 = st.write_claim(base, acc)
    view = st.project_as_view("2026-12-30T00:00:00Z", "2026-12-30T00:00:00Z")
    checks["SWNDF-R1"] = bool(view["truth"] is False and st.durable_state_digest() != view["view_digest"])
    cp = st.checkpoint(["CL-1"])
    reh = st.rehydrate(cp, "2026-12-30T00:00:00Z", "2026-12-30T00:00:00Z")
    checks["SWNDF-R2"] = bool(cp["canonical"] is False and reh["revalidated"] is True and reh["restored_from_checkpoint"] is False)
    c2 = dict(base, claim_id="CL-2", claim="newer decision", valid_from="2026-06-01T00:00:00Z",
              recorded_at="2026-12-29T00:00:01Z", supersedes_ref="CL-1")
    st.supersede("CL-1", c2, acc)
    asof_old = st.as_of("2026-03-01T00:00:00Z", "2026-12-30T00:00:00Z")
    asof_new = st.as_of("2026-09-01T00:00:00Z", "2026-12-30T00:00:00Z")
    checks["SWNDF-R3"] = bool([x["claim_id"] for x in asof_old] == ["CL-1"] and [x["claim_id"] for x in asof_new] == ["CL-2"] and st.claims["CL-1"]["status"] == "SUPERSEDED")
    q = st.query_budget("newer", "2026-09-01T00:00:00Z", "2026-12-30T00:00:00Z", token_budget=64)
    checks["SWNDF-R4"] = bool(q["world_not_injected"] is True and len(q["items"]) <= 1)
    wiki = st.wiki_projection("2026-09-01T00:00:00Z", "2026-12-30T00:00:00Z")
    checks["SWNDF-R5"] = bool(wiki["truth"] is False and wiki["compiled"] is True and wiki["rebuildable"] is True)
    ladder = st.retrieval_ladder()
    checks["SWNDF-R6"] = bool("R2_FTS5_BM25" in ladder["active"] and "R6_VECTOR" not in ladder["active"])
    try:
        GBrainStore().write_claim(base, None)
        refused = False
    except TypedRefusal as e:
        refused = e.code == "UNVERIFIED_WRITE_REFUSED"
    try:
        GBrainStore().write_from_external_wheel()
        ext_ref = False
    except TypedRefusal as e2:
        ext_ref = e2.code == "EXTERNAL_WHEEL_CANNOT_WRITE_TRUTH"
    checks["SWNDF-R7"] = bool(refused and ext_ref)
    sp = st.steward_propose({"x": 1})
    try:
        st.steward_self_verify()
        self_ref = False
    except TypedRefusal as e3:
        self_ref = e3.code == "PROPOSER_CANNOT_SELF_VERIFY"
    checks["SWNDF-R8"] = bool(sp["canonical_authority"] is False and self_ref)
    sr = st.source_root_handshake("path", "L1", "sha256:" + "b" * 64)
    checks["SWNDF-R9"] = bool(sr["original_stays_in_place"] is True and sr["canonical_text_moved"] is False)
    rows = [{"rule_id": rid, "statement": stmt, "enforcement": enf, "ok": checks.get(rid, False)}
            for rid, stmt, enf in NINE_RULES]
    return {"schema": "GBRAIN-NINE-RULES-SELFCHECK/1", "checks": rows,
            "passed": sum(1 for r in rows if r["ok"]), "total": len(rows),
            "all_pass": all(r["ok"] for r in rows), "claim_ceiling": CLAIM_CEILING}
