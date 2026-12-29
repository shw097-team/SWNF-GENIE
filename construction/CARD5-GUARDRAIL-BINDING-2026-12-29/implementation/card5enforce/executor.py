from __future__ import annotations

import json
import os
import time
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

from . import card31
from .criterion import CRITERION_REVISION, verify_criterion_document
from .evidence_chain import EvidenceChain
from .guardrails import (
    GUARDRAIL_DEFS,
    GUARDRAIL_IDS,
    decision_record,
    evaluate_guardrail,
)
from .state_machine import StateMachine
from .subject import (
    DENOM_FREEZE,
    DENOM_TSV,
    EXCLUSIONS_TSV,
    LIVE_TRACKER,
    apply_subject_change_guard,
    collect_subject_projection,
    evidence_hash_map_digest,
    member_set_digest,
    subject_digest,
)
from .util import (
    AES_WORKSPACE_ROOT,
    TICKET_ROOT,
    WORKSPACE_ROOT,
    append_jsonl_locked,
    digest_obj,
    file_lock,
    now_utc,
    parse_dt,
    read_json,
    read_jsonl,
    read_tsv,
    sha256_file,
    write_json,
    write_tsv,
)

TRACK1 = WORKSPACE_ROOT / "TRACK1-GENIE-S3-ENFORCE-READY-2026-12-29"
TRACK1_DAEMON = WORKSPACE_ROOT / "TRACK1-DAEMON-SHADOW-2026-12-29"
BOARD = WORKSPACE_ROOT / "BOARD-STANDING-AUTH-2026-12-29"
AUTH_START = datetime(2026, 12, 29, 0, 0, 0, tzinfo=timezone.utc)
REPORT_30D_AT = datetime(2027, 1, 28, 0, 0, 0, tzinfo=timezone.utc)
LAPSE_90D_AT = datetime(2027, 3, 29, 0, 0, 0, tzinfo=timezone.utc)

CRITERION_PATH = TICKET_ROOT / "policy" / "CRITERION-REVISION-FINAL.json"


def _default_history() -> dict[str, Any]:
    return {
        "processed_n": 0,
        "allowed_count": 0,
        "blocked_count": 0,
        "false_blocks_total": 0,
        "confirmed_false_blocks_since_enable": 0,
        "rolling_false_block_window": [],
        "rule_consecutive": {},
        "max_same_rule_consecutive_blocks": 0,
        "bypasses": 0,
        "fake_completions": 0,
        "unblocked_count": 0,
        "alert_missing_count": 0,
        "loop_stalled": False,
        "last_progress_at_utc": None,
        "metrics_present": True,
        "segment_metrics_stopped": False,
        "three_rates_present": True,
        "released_samples_count": 0,
        "hidden_defect_found": False,
        "triggered_guardrail_ids": [],
        "recovery_attempts_24h": 0,
        "oscillation_limit": 2,
        "rerun_required": False,
    }


def _counter_defaults() -> dict[str, Any]:
    return {
        "clean_real_evidence_count": 116,
        "confirmed_false_blocks": 0,
        "bypasses": 0,
        "fake_completions": 0,
        "soak_clean_during": 0,
        "segment_count": 4,
    }


class FullEnforceExecutor:
    """Criteria-as-code Card5 full-enforce executor (TEST_ENV_ONLY).

    Three-power separation:
      1) append-only evidence hash chain (`EvidenceChain`);
      2) every decision binds to `input_snapshot_hash` + frozen criterion revision;
      3) activation orders expire and execute only after fresh snapshot TOCTOU
         recheck, with idempotency by order id/status.
    """

    def __init__(
        self,
        root: Path | str = TICKET_ROOT,
        *,
        state_dir: Path | str | None = None,
        overrides: dict[str, Any] | None = None,
        initial_state: str = "CANARY",
        criterion_path: Path | str | None = None,
    ):
        self.root = Path(root)
        self.criterion_path = Path(criterion_path) if criterion_path else self.root / "policy" / "CRITERION-REVISION-FINAL.json"
        self.state_dir = Path(state_dir) if state_dir else self.root / "state"
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.overrides = overrides or {}
        self.chain = EvidenceChain(self.state_dir / "evidence-chain.jsonl")
        self.sm = StateMachine(
            self.state_dir / "executor-state.json",
            chain=self.chain,
            initial_state=initial_state,
        )
        if not (self.state_dir / "runtime-history.json").exists():
            write_json(self.state_dir / "runtime-history.json", _default_history())
        if not (self.state_dir / "segment-registry.json").exists():
            self._init_segment_registry()

    # ------------------------------------------------------------------
    # snapshot construction
    # ------------------------------------------------------------------
    def _merged_overrides(self, overrides: dict[str, Any] | None) -> dict[str, Any]:
        merged = json.loads(json.dumps(self.overrides))
        if overrides:
            for k, v in overrides.items():
                if isinstance(v, dict) and isinstance(merged.get(k), dict):
                    merged[k].update(v)
                else:
                    merged[k] = v
        return merged

    def _init_segment_registry(self) -> None:
        scope = read_json(BOARD / "scope" / "CARD5-SCOPE-REGISTRY.json", {}) or {}
        segs = []
        for category in scope.get("in_scope_categories", []):
            wtype = str(category.get("category_id"))
            source = str(category.get("source"))
            rule = "NONE"
            segs.append({
                "segment_key": f"{wtype}|{source}|{rule}",
                "workorder_type": wtype,
                "source": source,
                "rule": rule,
                "status": "ACTIVE" if int(category.get("frozen_clean_real_n", 0)) >= 73 else "SHADOW",
                "registered_at_utc": now_utc(),
                "origin": "BOARD_STANDING_SCOPE_REGISTRY",
            })
        write_json(self.state_dir / "segment-registry.json", {
            "schema": "CARD5_SEGMENT_REGISTRY/1",
            "classification_frozen": True,
            "tuple_fields_ordered": ["workorder_type", "source", "rule"],
            "new_source_default": "SHADOW",
            "segments": segs,
        })

    def register_segment(self, workorder_type: str, source: str, rule: str) -> dict[str, Any]:
        path = self.state_dir / "segment-registry.json"
        reg = read_json(path)
        key = f"{workorder_type}|{source}|{rule}"
        for seg in reg.get("segments", []):
            if seg.get("segment_key") == key:
                return seg
        seg = {
            "segment_key": key,
            "workorder_type": workorder_type,
            "source": source,
            "rule": rule,
            "status": "SHADOW",
            "n": 0,
            "false_blocks": 0,
            "registered_at_utc": now_utc(),
            "origin": "AUTO_CREATED_NEW_SOURCE",
        }
        reg.setdefault("segments", []).append(seg)
        write_json(path, reg)
        self.chain.append("NEW_SEGMENT_AUTO_REGISTERED", seg)
        return seg

    def ensure_segment_registered(self, workorder_type: str, source: str, rule: str) -> dict[str, Any]:
        """Live workorder-path hook: unseen tuple is auto-registered as SHADOW."""
        reg = read_json(self.state_dir / "segment-registry.json", {}) or {}
        key = f"{workorder_type}|{source}|{rule}"
        for seg in reg.get("segments", []):
            if seg.get("segment_key") == key:
                return seg
        return self.register_segment(workorder_type, source, rule)

    def _load_segments(self, ov: dict[str, Any]) -> tuple[list[dict[str, Any]], bool]:
        if "segments" in ov:
            return list(ov["segments"]), True
        reg = read_json(self.state_dir / "segment-registry.json", {}) or {}
        scope = read_json(BOARD / "scope" / "CARD5-SCOPE-REGISTRY.json", {}) or {}
        by_id = {c.get("category_id"): c for c in scope.get("in_scope_categories", [])}
        out = []
        for seg in reg.get("segments", []):
            cid = seg.get("workorder_type")
            c = by_id.get(cid, {})
            # Only inherit frozen counts when this is the exact BOARD category
            # tuple (type + source + rule). A new source/rule tuple under an
            # existing workorder_type must never inherit the type-level n/status.
            exact_board_tuple = bool(
                seg.get("origin") == "BOARD_STANDING_SCOPE_REGISTRY"
                and c
                and seg.get("source") == c.get("source")
                and seg.get("rule") == "NONE"
            )
            if exact_board_tuple:
                n = int(c.get("frozen_clean_real_n", 0))
                fb = int(c.get("false_blocks_observed", 0))
                status = "ACTIVE" if n >= 73 and fb == 0 else ("SHADOW" if n == 0 else "WARN_CANARY_ONLY")
            else:
                n = int(seg.get("n", 0) or 0)
                fb = int(seg.get("false_blocks", 0) or 0)
                status = (
                    "SHADOW" if n == 0
                    else ("ACTIVE" if n >= 73 and fb == 0 else "WARN_CANARY_ONLY")
                )
                if seg.get("status") == "SHADOW":
                    status = "SHADOW"
            out.append({
                "segment_key": seg.get("segment_key"),
                "workorder_type": cid,
                "source": seg.get("source"),
                "rule": seg.get("rule"),
                "n": n,
                "false_blocks": fb,
                "status": status,
            })
        return out, True

    def _load_denominator(self, ov: dict[str, Any]) -> tuple[dict[str, Any], bool]:
        denom_raw = read_json(DENOM_FREEZE, {}) or {}
        tsv_rows = read_tsv(DENOM_TSV)
        excl_rows = read_tsv(EXCLUSIONS_TSV)
        tracker = read_json(LIVE_TRACKER, {}) or {}
        frozen_items = sorted((r.get("item_id", ""), r.get("evidence_sha256", "")) for r in tsv_rows)
        tracker_items = []
        origin_counts: Counter[str] = Counter()
        for item in tracker.get("seen_items", []):
            origin = str(item.get("origin") or "REAL").upper()
            origin_counts[origin] += 1
            iid = str(item.get("item_id", ""))
            if iid.lower().startswith(("sim-", "syn-", "drill-", "fake-bad-")):
                origin = "SYNTHETIC_OR_DRILL_PREFIX"
                origin_counts[origin] += 1
                continue
            if origin in {"SYNTHETIC", "DRILL", "FAKE_BAD", "FAKE-BAD", "SIMULATION"}:
                continue
            tracker_items.append((iid, str(item.get("evidence_sha256", ""))))
        tracker_items = sorted(tracker_items)
        live_excl = [r for r in excl_rows if r.get("itemized", "").lower() == "true"]
        concrete_excl = [
            r for r in live_excl
            if not str(r.get("exclusion_id", "")).startswith("CLASS_ONLY")
        ]
        class_only_excl = [
            r for r in excl_rows
            if r not in concrete_excl
        ]
        ex_ids = {r.get("exclusion_id") for r in live_excl if r.get("exclusion_id")}
        frozen_ids = {a for a, _ in frozen_items}
        overlap = sorted(x for x in ex_ids if x in frozen_ids)
        frozen_sha_ok = DENOM_TSV.exists() and sha256_file(DENOM_TSV) == denom_raw.get("frozen_items_sha256")
        excl_sha_ok = EXCLUSIONS_TSV.exists() and sha256_file(EXCLUSIONS_TSV) == denom_raw.get("exclusions_sha256")
        # Current real count is computed from non-synthetic tracker members. If
        # the tracker is unavailable, availability=False is set by caller.
        denied_or_false = sum(1 for ev in read_jsonl(
            TRACK1 / "evidence" / "zone2-repairs" / "shadow-rerun-v2-events.jsonl"
        ) if ev.get("decision") != "PASS")
        denom = {
            "current_real_count": len(tracker_items),
            "target": int(denom_raw.get("target", 300)),
            "confirmed_false_blocks": int(denied_or_false),
            "frozen": bool(denom_raw.get("frozen")),
            "frozen_items_sha_ok": bool(frozen_sha_ok),
            "exclusions_sha_ok": bool(excl_sha_ok),
            "exclusions_row_count": len(excl_rows),
            "exclusions_itemized_rows": len(concrete_excl),
            "exclusions_concrete_rows_itemized": bool(
                len(concrete_excl) == 191
                and all(r.get("exclusion_id") and r.get("class") and r.get("reason") for r in concrete_excl)
            ),
            "exclusions_class_only_rows": len(class_only_excl),
            "exclusions_all_rows_accounted_for": bool(
                len(excl_rows) == 197
                and len(concrete_excl) == 191
                and len(class_only_excl) == 6
                and all(r.get("class") and r.get("reason") for r in class_only_excl)
            ),
            "exclusions_every_row_itemized": False,
            "exclusions_overlap_count": len(overlap),
            "exclusions_synthetic_rows": sum(
                1 for r in excl_rows if r.get("class") == "SIMULATED_300_TEST_ONLY"
            ),
            "origin_counts": dict(origin_counts),
            "synthetic_excluded_count": sum(
                v for k, v in origin_counts.items()
                if "_" in k and k not in {"REAL"}
            ) + sum(1 for r in excl_rows if r.get("class") == "SIMULATED_300_TEST_ONLY"),
            "member_set_digest": member_set_digest(tracker_items),
            "frozen_tsv_member_set_digest": member_set_digest(frozen_items),
            "evidence_map_digest": evidence_hash_map_digest(tracker_items),
            "membership_equal_frozen_116": tracker_items == frozen_items and len(tracker_items) == 116,
            "tracker_digest": digest_obj({"seen": tracker_items}),
            "tracker_file_sha256": sha256_file(LIVE_TRACKER) if LIVE_TRACKER.exists() else None,
        }
        if "denominator" in ov:
            denom.update(ov["denominator"])
        return denom, True

    def _load_subject(self, criterion: dict[str, Any], ov: dict[str, Any]) -> tuple[dict[str, Any], bool]:
        freeze = read_json(self.root / "scope" / "SUBJECT-IDENTITY-FREEZE.json", {}) or {}
        recon = read_json(self.root / "scope" / "SUBJECT-RECONCILIATION-PRE-POST-CARD28.json", {}) or {}
        zero_receipt = read_json(self.root / "evidence" / "subject" / "CHANGE-ZERO-CHAIN-RECEIPT.json", {}) or {}
        live_projection = collect_subject_projection(criterion)
        live_digest = subject_digest(live_projection)
        pinned = freeze.get("subject_digest")
        digest_match = bool(pinned and live_digest == pinned)
        rerun_path = self.state_dir / "final-criterion-shadow-rerun.json"
        rerun_complete = rerun_path.exists() and (read_json(rerun_path, {}) or {}).get("completed") is True
        if "epoch_ok" in ov:
            epoch_ok = bool(ov["epoch_ok"])
        else:
            epoch_ok = digest_match and rerun_complete
        out = {
            "pinned_digest": pinned,
            "recomputed_digest": live_digest,
            "digest_match": digest_match,
            "epoch_ok": epoch_ok,
            "epoch_digest": digest_obj({
                "subject_digest": live_digest,
                "criterion_revision": criterion.get("criterion_revision"),
                "criterion_digest": criterion.get("criterion_digest"),
            }),
            "full_enforce_evidence_zeroed": bool(
                (recon.get("disposition") or {}).get("full_enforce_evidence_zeroed")
            ),
            "change_zero_chain_verified": bool(zero_receipt.get("passed")),
            "rerun_required": bool((recon.get("disposition") or {}).get("rerun_required")),
            "change_detected": bool(not digest_match or ov.get("force_subject_change")),
        }
        if "subject" in ov:
            out.update(ov["subject"])
            out["change_detected"] = bool(
                out.get("digest_match") is not True or ov.get("force_subject_change")
            )
        return out, True

    def _load_soak(self, as_of: datetime, ov: dict[str, Any]) -> tuple[dict[str, Any], bool]:
        station = read_json(TRACK1 / "evidence" / "zone3-runtime" / "SOAK-STATION.json", {}) or {}
        started = parse_dt(station.get("started_at_utc"))
        elapsed_h = ((as_of - started).total_seconds() / 3600.0) if started else 0.0
        soak_metrics = read_json(self.root / "state" / "soak-during-metrics.json", {}) or {}
        out = {
            "station_started_at_utc": station.get("started_at_utc"),
            "elapsed_hours": round(elapsed_h, 4),
            "complete": elapsed_h >= 72.0,
            "clean_real_during_soak": int(soak_metrics.get("clean_real_during_soak", 0)),
            "guardrail_triggers_during_soak": int(soak_metrics.get("guardrail_triggers_during_soak", 0)),
            "expiry_reevaluation_pass": bool(soak_metrics.get("expiry_reevaluation_pass", False)),
            "origin_filter": "REAL only; SYNTHETIC/DRILL/FAKE_BAD excluded by origin",
        }
        if "soak" in ov:
            out.update(ov["soak"])
        return out, True

    def _load_metrics(self, criterion: dict[str, Any], ov: dict[str, Any]) -> tuple[dict[str, Any], dict[str, bool]]:
        det = read_json(TRACK1 / "evidence" / "zone1-freeze" / "S3-DETERMINATION-v2.json", {}) or {}
        cell = det.get("enforce_criteria_cell") or {}
        inj_path = self.root / "evidence" / "binding" / "FALSE-BAD-INJECTION.json"
        drill_path = self.root / "evidence" / "binding" / "ALERT-ROLLBACK-DRILL.json"
        inj = read_json(inj_path, {}) if inj_path.exists() else {}
        drill = read_json(drill_path, {}) if drill_path.exists() else {}
        out = {
            "bypasses": int(cell.get("bypass_penetration", 0)),
            "fake_completions": int(cell.get("fake_completion", 0)),
            "false_bad_coverage_complete": bool(inj.get("coverage_complete")),
            "false_bad_leaks": int(inj.get("leaks", 0 if inj else 1)),
            "false_bad_segments_covered": inj.get("segments_covered", []),
            "false_bad_injected_count": inj.get("injected_count", 0),
            "false_bad_deny_event_count": inj.get("deny_event_count", 0),
            "false_bad_origin_excluded": bool(inj.get("origin_excluded_from_denominator", False)),
            "alert_drill_pass": bool(drill.get("alert_drill_pass")),
            "rollback_drill_pass": bool(drill.get("rollback_drill_pass")),
        }
        av = {"injection": inj_path.exists(), "drills": drill_path.exists()}
        if "metrics" in ov:
            out.update(ov["metrics"])
        if "availability" in ov:
            for k, v in ov["availability"].items():
                if k in av or k in {"injection", "drills"}:
                    av[k] = bool(v)
        if "metrics" in ov:
            if "false_bad_leaks" in ov["metrics"] or "false_bad_coverage_complete" in ov["metrics"]:
                av["injection"] = True
            if "alert_drill_pass" in ov["metrics"] or "rollback_drill_pass" in ov["metrics"]:
                av["drills"] = True
        return out, av

    def _watcher_config(self, watcher_id: str = "W-SOAK-C5-3H") -> dict[str, Any]:
        reg = read_json(self.root / "monitoring" / "WATCHER-REGISTRY.json", {}) or {}
        for w in reg.get("watchers", []):
            if w.get("watcher_id") == watcher_id:
                return w
        if watcher_id == "W-DEADMAN":
            return {
                "watcher_id": "W-DEADMAN",
                "max_heartbeat_age_seconds": 3600,
                "grace_seconds": 300,
                "scheduler_binding": {"status": "BOUND_WINDOWS_SCHEDULED_TASK"},
            }
        return {
            "watcher_id": watcher_id,
            "max_heartbeat_age_seconds": 14400 if watcher_id == "W-SOAK-C5-3H" else 108000,
            "grace_seconds": 60,
            "scheduler_binding": {"status": "BOUND_LOCAL_SCHEDULED_TASK"},
        }

    def _load_heartbeat(self, as_of: datetime, ov: dict[str, Any]) -> tuple[dict[str, Any], bool]:
        wid = "W-SOAK-C5-3H"
        watcher_ids = ["W-SOAK-C5-3H", "W-CARD18-PROPOSAL-DAILY", "W-EXPIRY-DAILY", "W-DEADMAN"]
        watcher_freshness: dict[str, Any] = {}
        peer_ok = True
        peer_files_present = 0
        for check_wid in watcher_ids:
            cfg_i = self._watcher_config(check_wid)
            p_i = self.root / "monitoring" / "heartbeats" / f"{check_wid}.latest.json"
            hb_i = read_json(p_i, None) if p_i.exists() else None
            if hb_i is None:
                if check_wid != wid:
                    peer_ok = False
                watcher_freshness[check_wid] = {"fresh": False, "reason": "NO_HEARTBEAT"}
                continue
            if check_wid != wid:
                peer_files_present += 1
            hb_t = parse_dt(hb_i.get("heartbeat_at_utc"))
            max_i = int(cfg_i.get("max_heartbeat_age_seconds", 108000))
            grace_i = int(cfg_i.get("grace_seconds", 0))
            age_i = (as_of - hb_t).total_seconds() if hb_t else None
            fresh_i = bool(age_i is not None and -5 <= age_i <= max_i + grace_i)
            watcher_freshness[check_wid] = {
                "fresh": fresh_i, "age_seconds": age_i,
                "max_age_seconds": max_i, "grace_seconds": grace_i,
                "heartbeat_digest": hb_i.get("heartbeat_digest"),
                "trigger_source": hb_i.get("trigger_source"),
                "scheduler_task": hb_i.get("scheduler_task"),
            }
            if check_wid != wid and not fresh_i:
                peer_ok = False
        cfg = self._watcher_config(wid)
        path = self.root / "monitoring" / "heartbeats" / f"{wid}.latest.json"
        hb = read_json(path, None) if path.exists() else None
        availability = hb is not None
        if hb is None:
            if "heartbeat" in ov:
                hb = ov["heartbeat"]
                availability = True
            else:
                features = {
                    "watcher_id": wid,
                    "fresh": False,
                    "age_seconds": None,
                    "max_age_seconds": int(cfg.get("max_heartbeat_age_seconds", 14400)),
                    "grace_seconds": int(cfg.get("grace_seconds", 60)),
                    "named_watcher_bound": bool((cfg.get("scheduler_binding") or {}).get("status")),
                    "work_evidence_present": False,
                    "heartbeat_digest": None,
                    "heartbeat_at_utc": None,
                    "peers_fresh": False,
                    "watcher_freshness": watcher_freshness,
                }
                return features, False
        hb_time = parse_dt(hb.get("heartbeat_at_utc"))
        max_age = int(cfg.get("max_heartbeat_age_seconds", 14400))
        grace = int(cfg.get("grace_seconds", 60))
        age = (as_of - hb_time).total_seconds() if hb_time else None
        fresh = bool(age is not None and age <= max_age + grace)
        checks = hb.get("checks") or {}
        work_ok = bool(
            hb.get("work_performed") is True
            and hb.get("denominator_current") is not None
            and hb.get("subject_digest")
            and hb.get("criterion_digest")
        )
        out = {
            "watcher_id": wid,
            "fresh": fresh,
            "age_seconds": age,
            "max_age_seconds": max_age,
            "grace_seconds": grace,
            "named_watcher_bound": bool((cfg.get("scheduler_binding") or {}).get("status")),
            "work_evidence_present": work_ok,
            "heartbeat_digest": hb.get("heartbeat_digest"),
            "heartbeat_at_utc": hb.get("heartbeat_at_utc"),
            "trigger_source": hb.get("trigger_source"),
            "checks": checks,
            "peers_fresh": bool(peer_ok and peer_files_present > 0),
            "watcher_freshness": watcher_freshness,
        }
        if "heartbeat" in ov:
            out.update(ov["heartbeat"])
            availability = True
        return out, availability

    def _load_second_seat(self, ov: dict[str, Any]) -> tuple[dict[str, Any], bool]:
        p = self.root / "second-seat" / "SECOND-SEAT-REVIEW.json"
        raw_p = self.root / "second-seat" / "RAW-RECOMPUTE.json"
        subj_p = self.root / "second-seat" / "REVIEW-SUBJECT.json"
        rev = read_json(p, None) if p.exists() else None
        raw = read_json(raw_p, None) if raw_p.exists() else None
        subj = read_json(subj_p, {}) or {}
        current_subject_digest = subj.get("subject_digest")
        current_subject_digest_ok = bool(
            current_subject_digest
            and (
                digest_obj({k: v for k, v in subj.items()
                            if k not in ("subject_digest", "generated_at_utc")}) == current_subject_digest
                # Legacy pre-final subject digest included generated_at_utc.
                or digest_obj({k: v for k, v in subj.items() if k != "subject_digest"}) == current_subject_digest
            )
        )
        av = bool(rev and raw)
        if not rev:
            rev = {}
        if not raw:
            raw = {}
        reviewed_subject_digest = rev.get("reviewed_subject_digest")
        subject_binding_ok = bool(
            current_subject_digest_ok and reviewed_subject_digest
            and reviewed_subject_digest == current_subject_digest
        )
        review_digest_ok = bool(
            rev.get("review_digest")
            and digest_obj({k: v for k, v in rev.items() if k != "review_digest"}) == rev.get("review_digest")
        )
        raw_digest_ok = bool(
            raw.get("digest")
            and digest_obj({k: v for k, v in raw.items() if k != "digest"}) == raw.get("digest")
        )
        out = {
            "verdict": rev.get("verdict"),
            "blocking_count": rev.get("blocking_count"),
            "fresh_context": rev.get("fresh_context") if rev else None,
            "provenance": rev.get("provenance"),
            "same_model_bounded": rev.get("provenance"),
            "review_digest": rev.get("review_digest"),
            "reviewed_subject_digest": reviewed_subject_digest,
            "current_subject_digest": current_subject_digest,
            "subject_binding_ok": subject_binding_ok,
            "review_digest_ok": review_digest_ok,
            "raw_recompute_ok": raw.get("ok") if raw else False,
            "raw_digest_ok": raw_digest_ok,
            "raw_recompute_digest": raw.get("digest"),
        }
        if "second_seat" in ov:
            out.update(ov["second_seat"])
            av = True
        return out, av

    def _load_binding(self, ov: dict[str, Any]) -> tuple[dict[str, Any], bool]:
        p = self.root / "scope" / "CARD5-GUARDRAIL-BINDING-29.json"
        if p.exists():
            binding = read_json(p, {}) or {}
            counts = binding.get("counts") or {}
            rows = binding.get("rows") or []
            declared_digest = binding.get("digest")
            recomputed_digest = digest_obj({k: v for k, v in binding.items() if k != "digest"})
            digest_ok = bool(declared_digest and declared_digest == recomputed_digest)
            evidence_errors: list[str] = []
            binding_evidence_base = (self.root / "evidence" / "binding").resolve()

            def verify_ref(row: dict[str, Any], ref_key: str, digest_key: str) -> bool:
                ref = row.get(ref_key)
                dig = row.get(digest_key)
                if not ref or not dig:
                    return False
                p_ref = (self.root / ref).resolve()
                if not str(p_ref).lower().startswith(str(binding_evidence_base).lower() + os.sep):
                    return False
                if not p_ref.is_file():
                    return False
                obj = read_json(p_ref, None)
                if not isinstance(obj, dict):
                    return False
                calc = digest_obj({k: v for k, v in obj.items() if k != "digest"})
                return bool(
                    obj.get("digest") == dig and calc == dig
                    and obj.get("ok") is True
                    and obj.get("guardrail_id") == row.get("id")
                )

            rows_ok = bool(len(rows) == 29 and all(
                r.get("status") == "BOUND"
                and r.get("EXISTS") is True
                and r.get("LIVE_PATH_TESTED") is True
                and r.get("SABOTAGE_TESTED") is True
                and r.get("NATURAL_TRIGGERED") is True
                and all((r.get("evidence_levels") or {}).get(k) is True
                        for k in ("EXISTS", "LIVE_PATH_TESTED", "SABOTAGE_TESTED", "NATURAL_TRIGGERED"))
                and r.get("live_decision_status") in {"pass", "fail", "warn"}
                and (r.get("id") != "C5-A12" or r.get("live_decision_status") == "pass")
                for r in rows
            ))
            for r in rows:
                if r.get("status") != "BOUND":
                    continue
                ok_s = verify_ref(r, "sabotage_ref", "sabotage_digest")
                ok_n = verify_ref(r, "natural_ref", "natural_digest")
                if not ok_s:
                    evidence_errors.append(f"SABOTAGE_ARTIFACT_INVALID:{r.get('id')}")
                if not ok_n:
                    evidence_errors.append(f"NATURAL_ARTIFACT_INVALID:{r.get('id')}")
                if r.get("sabotage_ref") == r.get("natural_ref") or r.get("sabotage_digest") == r.get("natural_digest"):
                    evidence_errors.append(f"DUPLICATE_EVIDENCE_REF:{r.get('id')}")
                if r.get("id") == "C5-A12" and r.get("live_decision_status") != "pass":
                    evidence_errors.append("A12_LIVE_GUARDRAIL_NOT_PASS")
            evidence_ok = bool(not evidence_errors)
            core_rows = [r for r in rows if r.get("core")]
            core_ok = bool(core_rows) and all(
                r.get("EXISTS") and r.get("LIVE_PATH_TESTED")
                and r.get("SABOTAGE_TESTED") and r.get("NATURAL_TRIGGERED")
                for r in core_rows
            )
            complete = bool(
                counts.get("total") == 29
                and counts.get("bound") == 29
                and counts.get("partial") == 0
                and counts.get("unbound") == 0
                and int(counts.get("pending_second_seat", 0)) == 0
                and digest_ok and rows_ok and evidence_ok and core_ok
            )
            out = {
                "binding_ref": str(p),
                "counts": counts,
                "complete": complete,
                "auto_enable_only_when_all_pass": True,
                "row_status": {r.get("id"): r.get("status") for r in rows},
                "matrix_digest_ok": digest_ok,
                "rows_ok": rows_ok,
                "evidence_ok": evidence_ok,
                "evidence_errors": evidence_errors,
                "core_ok": core_ok,
            }
        else:
            out = {
                "binding_ref": str(p),
                "counts": {"total": 29, "bound": 0, "partial": 0, "unbound": 29},
                "complete": False,
                "auto_enable_only_when_all_pass": True,
                "row_status": {},
                "matrix_digest_ok": False,
                "rows_ok": False,
                "evidence_ok": False,
                "evidence_errors": ["BINDING_MATRIX_MISSING"],
                "core_ok": False,
            }
        if "binding" in ov:
            out.update(ov["binding"])
            counts = out.get("counts") or {}
            out["complete"] = bool(
                out.get("complete") is True
                and counts.get("total") == 29
                and counts.get("bound") == 29
                and counts.get("partial") == 0
                and counts.get("unbound") == 0
                and int(counts.get("pending_second_seat", 0)) == 0
                and out.get("matrix_digest_ok", True) is True
                and out.get("rows_ok", True) is True
                and out.get("evidence_ok", True) is True
                and out.get("core_ok", True) is True
            )
        return out, True

    def _load_history(self, ov: dict[str, Any]) -> dict[str, Any]:
        hist = _default_history()
        p = self.state_dir / "runtime-history.json"
        if p.exists():
            hist.update(read_json(p, {}) or {})
        if "history" in ov:
            hist.update(ov["history"])
        return hist

    def _load_segment_registry_raw(self) -> dict[str, Any]:
        return read_json(self.state_dir / "segment-registry.json", {}) or {}

    def _build_expiry_snapshot(
        self,
        as_of: datetime,
        clock_events: dict[str, Any],
    ) -> dict[str, Any]:
        flags = read_json(self.state_dir / "clock-transitions.json", {}) or {}
        already_reported = bool(flags.get("report_30d_emitted"))
        report_due = bool(clock_events.get("report_emitted_now")) or (
            as_of >= REPORT_30D_AT and not already_reported and self.sm.state.get("mode") != "FULL"
        )
        lapsed = bool(as_of >= LAPSE_90D_AT or self.sm.state.get("mode") == "LAPSED")
        return {
            "as_of_utc": as_of.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "as_of_date": as_of.strftime("%Y-%m-%d"),
            "authorization_start_utc": AUTH_START.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "report_30d_at_utc": REPORT_30D_AT.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "lapse_90d_at_utc": LAPSE_90D_AT.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "report_30d_due": report_due,
            "report_30d_emitted": bool(already_reported or clock_events.get("report_emitted_now")),
            "report_emitted_now": bool(clock_events.get("report_emitted_now")),
            "lapsed": lapsed,
            "transition_triggered": {
                "report_emitted_now": bool(clock_events.get("report_emitted_now")),
                "lapse_transition_now": bool(clock_events.get("lapse_transition_now")),
            },
        }

    def _clock_precheck(self, as_of: datetime, ov: dict[str, Any]) -> dict[str, Any]:
        events: dict[str, Any] = {"report_emitted_now": False, "lapse_transition_now": False}
        if ov.get("skip_clock_precheck"):
            return events
        # 90-day lapse is built into the activation check, independent of watchers.
        if as_of >= LAPSE_90D_AT and self.sm.state.get("mode") != "LAPSED":
            self.sm.transition("LAPSED", "CARD5_90D_AUTOMATIC_LAPSE", receipt={
                "as_of_utc": as_of.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "lapse_at_utc": LAPSE_90D_AT.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "built_in_activation_check": True,
            })
            events["lapse_transition_now"] = True
            self._notify("CARD5_90D_LAPSE_TRANSITION", {"as_of_utc": as_of.strftime("%Y-%m-%dT%H:%M:%SZ")}, bell=True)
            write_json(self.state_dir / "clock-transitions.json", {
                **(read_json(self.state_dir / "clock-transitions.json", {}) or {}),
                "lapsed_at_utc": as_of.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "lapse_transition_emitted": True,
            })
        # 30-day unmet report is also built in, not dependent on watcher execution.
        flags = read_json(self.state_dir / "clock-transitions.json", {}) or {}
        if (
            as_of >= REPORT_30D_AT
            and self.sm.state.get("mode") not in {"FULL", "LAPSED"}
            and not flags.get("report_30d_emitted")
        ):
            receipt = {
                "schema": "CARD5_30D_UNMET_REPORT/1",
                "as_of_utc": as_of.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "report_due_at_utc": REPORT_30D_AT.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "milestone_unmet": True,
                "full_enforce_enabled": False,
                "transition": "PETITION",
                "owner_report_only": True,
            }
            self.chain.append("CARD5_30D_UNMET_AUTO_REPORT", receipt)
            self._notify("CARD5_30D_UNMET_AUTO_REPORT", receipt, bell=True)
            if self.sm.state.get("mode") != "PETITION":
                self.sm.transition("PETITION", "CARD5_30D_UNMET_AUTO_REPORT", receipt=receipt)
            flags.update({
                "report_30d_emitted": True,
                "report_30d_emitted_at_utc": as_of.strftime("%Y-%m-%dT%H:%M:%SZ"),
            })
            write_json(self.state_dir / "clock-transitions.json", flags)
            events["report_emitted_now"] = True
        return events

    def build_snapshot(
        self,
        as_of: datetime | str | None = None,
        *,
        overrides: dict[str, Any] | None = None,
        clock_events: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        dt = parse_dt(as_of) if not isinstance(as_of, datetime) else as_of
        dt = dt or datetime.now(timezone.utc)
        ov = self._merged_overrides(overrides)
        criterion = read_json(self.criterion_path, {}) or {}
        crit_verify = verify_criterion_document(criterion) if criterion else {"ok": False, "errors": ["MISSING_CRITERION"]}
        pin = read_json(self.root / "state" / "criterion-pin.json", {}) or {}
        pin_ok = bool(pin.get("criterion_digest") == criterion.get("criterion_digest"))
        denom, denom_av = self._load_denominator(ov)
        segments, segments_av = self._load_segments(ov)
        subject, subject_av = self._load_subject(criterion, ov)
        soak, soak_av = self._load_soak(dt, ov)
        metrics, metrics_av = self._load_metrics(criterion, ov)
        heartbeat, hb_av = self._load_heartbeat(dt, ov)
        second, second_av = self._load_second_seat(ov)
        binding, binding_av = self._load_binding(ov)
        history = self._load_history(ov)
        # Recovery count is maintained in the state machine, not only in injected history.
        history["recovery_attempts_24h"] = max(
            int(history.get("recovery_attempts_24h", 0)),
            self.sm.recent_recoveries_count(dt),
        )
        clock_events = clock_events or {}
        expiry = self._build_expiry_snapshot(dt, clock_events)
        if "expiry" in ov:
            expiry.update(ov["expiry"])
        if "card31" in ov:
            c31 = dict(ov["card31"])
        else:
            c31 = card31.verify_interlock(
                dt,
                extra_window=ov.get("card31_extra_window"),
            )
        if ov.get("card31_extra_window") and not ov.get("card31"):
            # already applied via verify_interlock
            pass
        availability = {
            "criterion": bool(crit_verify.get("ok") and pin_ok),
            "denominator": denom_av and not bool(ov.get("denominator_unreadable")),
            "tracker": (LIVE_TRACKER.exists() or "denominator" in ov) and not bool(ov.get("denominator_unreadable")),
            "segments": segments_av,
            "subject": subject_av,
            "soak": soak_av,
            "metrics": True,
            "injection": metrics_av.get("injection", False),
            "drills": metrics_av.get("drills", False),
            "heartbeat": hb_av,
            "second_seat": second_av,
            "binding": binding_av,
            "card31": True,
            "clock": True,
            "history": True,
        }
        if "availability" in ov:
            availability.update({k: bool(v) for k, v in ov["availability"].items()})
        for missing in ov.get("inputs_missing", []):
            availability[str(missing)] = False
        if ov.get("denominator_unreadable"):
            availability["denominator"] = False
            availability["tracker"] = False
        if "tracker_error" in ov:
            availability["tracker"] = False
        if "segments" in ov:
            availability["segments"] = True
        snapshot = {
            "schema": "CARD5_INPUT_SNAPSHOT/1",
            "ticket_id": "CARD5-GUARDRAIL-BINDING-2026-12-29-01",
            "claim_ceiling": "TEST_ENV_ONLY",
            "as_of_utc": dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "criterion_revision": criterion.get("criterion_revision"),
            "criterion_digest": criterion.get("criterion_digest"),
            "criterion_verified": bool(crit_verify.get("ok") and pin_ok),
            "criterion_errors": (crit_verify.get("errors") or []) + ([] if pin_ok else ["CRITERION_PIN_MISMATCH"]),
            "availability": availability,
            "denominator": denom,
            "segments": segments,
            "subject": subject,
            "soak": soak,
            "metrics": metrics,
            "heartbeat": heartbeat,
            "second_seat": second,
            "binding": binding,
            "card31": c31,
            "expiry": expiry,
            "history": history,
            "synthetic_rehearsal": bool(ov.get("synthetic_rehearsal")),
            "overrides_applied": sorted(list(ov.keys())),
            "mode_before": self.sm.state.get("mode"),
        }
        hash_projection = {
            "criterion_revision": snapshot["criterion_revision"],
            "criterion_digest": snapshot["criterion_digest"],
            "criterion_verified": snapshot["criterion_verified"],
            "availability": snapshot["availability"],
            "denominator": {
                k: snapshot["denominator"].get(k) for k in (
                    "current_real_count", "target", "confirmed_false_blocks", "frozen",
                    "frozen_items_sha_ok", "exclusions_sha_ok", "exclusions_overlap_count",
                    "exclusions_concrete_rows_itemized", "exclusions_all_rows_accounted_for",
                    "member_set_digest", "evidence_map_digest", "tracker_digest",
                )
            },
            "segments": snapshot["segments"],
            "subject": snapshot["subject"],
            "soak": snapshot["soak"],
            "metrics": snapshot["metrics"],
            "heartbeat": {
                k: snapshot["heartbeat"].get(k) for k in (
                    "fresh", "max_age_seconds", "named_watcher_bound",
                    "work_evidence_present", "heartbeat_digest", "peers_fresh",
                )
            },
            "second_seat": snapshot["second_seat"],
            "binding": {
                "counts": snapshot["binding"].get("counts"),
                "complete": snapshot["binding"].get("complete"),
            },
            "card31": {
                "ok": snapshot["card31"].get("ok"),
                "reason": snapshot["card31"].get("reason"),
                "overlaps": snapshot["card31"].get("overlaps"),
                "contract": (snapshot["card31"].get("contract") or {}).get("criteria_sha256"),
            },
            "expiry": snapshot["expiry"],
            "history": snapshot["history"],
            "synthetic_rehearsal": snapshot["synthetic_rehearsal"],
        }
        snapshot["input_snapshot_hash"] = digest_obj(hash_projection)
        snapshot["hash_projection"] = hash_projection
        return snapshot

    # ------------------------------------------------------------------
    # notifications / state helpers
    # ------------------------------------------------------------------
    def _notify(self, kind: str, detail: dict[str, Any], *, bell: bool = False) -> dict[str, Any]:
        rec = {
            "schema": "CARD5_NOTIFICATION/1",
            "kind": kind,
            "report_only": True,
            "owner_question": False,
            "detail": detail,
            "timestamp_utc": now_utc(),
            "claim_ceiling": "TEST_ENV_ONLY",
        }
        rec["notification_digest"] = digest_obj(rec)
        append_jsonl_locked(self.state_dir / "notifications.jsonl", rec,
                           lock_path=self.state_dir / "notifications.jsonl.lock")
        self.chain.append("NOTIFICATION_REPORT_ONLY", rec)
        if bell:
            append_jsonl_locked(self.state_dir / "bell.jsonl", {
                "bell": "DEAD_MAN_OR_FAIL_CLOSED_BELL",
                "kind": kind,
                "timestamp_utc": now_utc(),
                "detail": detail,
            }, lock_path=self.state_dir / "bell.jsonl.lock")
        return rec

    def enforce_subject_change(
        self,
        snapshot: dict[str, Any],
        as_of: datetime,
        *,
        reason: str = "SUBJECT_DIGEST_MISMATCH",
    ) -> dict[str, Any]:
        """Live-path guardrail-4: any subject change zeroes evidence and returns SHADOW."""
        subject = snapshot.get("subject") or {}
        old_digest = subject.get("pinned_digest") or ""
        new_digest = subject.get("recomputed_digest") or ""
        mode_before = self.sm.state.get("mode")
        hist = self._runtime_history()
        state_before = {
            "mode": mode_before,
            "full_enforce_enabled": bool(self.sm.state.get("full_enforce_enabled")),
            "subject_digest": old_digest,
            "clean_real_evidence_count": int(hist.get("processed_n", 0)),
            "confirmed_false_blocks": int(hist.get("false_blocks_total", 0)),
            "bypasses": int(hist.get("bypasses", 0)),
            "fake_completions": int(hist.get("fake_completions", 0)),
            "soak_clean_during": int(hist.get("allowed_count", 0)),
            "segment_count": int(snapshot.get("denominator", {}).get("segment_count", 0) or 0),
            "counts": {"processed": int(hist.get("processed_n", 0))},
        }
        rollback = None
        if mode_before == "FULL":
            rollback = self.apply_runtime_rollback(
                ["C5-G08", "SUBJECT_CHANGE"], as_of,
                {"reason": reason, "old_digest": old_digest, "new_digest": new_digest},
            )
        elif mode_before == "CANARY":
            self.sm.transition("SHADOW", "SUBJECT_CHANGE_ZERO_EVIDENCE_RETURN_SHADOW", receipt={
                "reason": reason, "old_digest": old_digest, "new_digest": new_digest,
            })
        # Zero runtime evidence counters.
        for k in (
            "processed_n", "allowed_count", "blocked_count", "false_blocks_total",
            "confirmed_false_blocks_since_enable", "bypasses", "fake_completions",
            "unblocked_count", "alert_missing_count", "released_samples_count",
            "max_same_rule_consecutive_blocks", "recovery_attempts_24h",
        ):
            hist[k] = 0
        hist["rolling_false_block_window"] = []
        hist["rule_consecutive"] = {}
        hist["hidden_defect_found"] = False
        hist["triggered_guardrail_ids"] = []
        hist["evidence_zeroed"] = True
        hist["rerun_required"] = True
        self._save_runtime_history(hist)
        post_zero_counts = {
            k: int(hist.get(k, 0) or 0)
            for k in (
                "processed_n", "allowed_count", "blocked_count", "false_blocks_total",
                "confirmed_false_blocks_since_enable", "bypasses", "fake_completions",
                "unblocked_count", "alert_missing_count", "released_samples_count",
                "recovery_attempts_24h",
            )
        }
        # Use the reusable helper and then bind its event to the actual executor
        # state/chain so this is not a helper-only drill.
        helper_state, helper_event = apply_subject_change_guard(
            state_before,
            old_subject_digest=old_digest,
            new_subject_digest=new_digest,
            mutation_description=reason,
        )
        helper_event.update({
            "schema": "CARD5_SUBJECT_CHANGE_ZERO_RECEIPT/1",
            "executor_integrated": True,
            "state_before": state_before,
            "state_after": self.sm.state.get("mode"),
            "full_enforce_enabled_after": bool(self.sm.state.get("full_enforce_enabled")),
            "evidence_zeroed": True,
            "rerun_required": True,
            "post_zero_counts": post_zero_counts,
            "rollback_receipt_id": (rollback or {}).get("rollback_id"),
            "timestamp_utc": as_of.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "trigger_guardrail_ids": ["C5-A06", "C5-G08"],
        })
        helper_event["receipt_digest"] = digest_obj(helper_event)
        append_jsonl_locked(
            self.state_dir / "subject-change-receipts.jsonl",
            helper_event,
            lock_path=self.state_dir / "subject-change-receipts.jsonl.lock",
        )
        self.chain.append("EVIDENCE_ZEROED_SUBJECT_CHANGED", helper_event)
        self._notify("SUBJECT_CHANGE_EVIDENCE_ZEROED_RETURN_SHADOW", {
            "old_subject_digest": old_digest,
            "new_subject_digest": new_digest,
            "reason": reason,
            "state_after": self.sm.state.get("mode"),
        }, bell=True)
        snapshot["subject"]["digest_match"] = False
        snapshot["subject"]["epoch_ok"] = False
        snapshot["mode_before"] = self.sm.state.get("mode")
        return helper_event

    def _append_decision(self, decision: dict[str, Any]) -> None:
        self.chain.append("DECISION_EVENT", decision)
        append_jsonl_locked(
            self.state_dir / "decision-events.jsonl",
            decision,
            lock_path=self.state_dir / "decision-events.jsonl.lock",
        )

    def _fail_closed_eval(
        self,
        exc: Exception | str,
        *,
        as_of: datetime,
        overrides: dict[str, Any],
    ) -> dict[str, Any]:
        reason = f"EVALUATION_GATE_FAULT:{type(exc).__name__}:{exc}" if isinstance(exc, Exception) else str(exc)
        if self.sm.state.get("mode") == "FULL":
            self.apply_runtime_rollback(["EVALUATION_ERROR"], as_of, {"reason": reason})
        decisions = []
        snap_hash = digest_obj({"fault": reason, "as_of": as_of.strftime("%Y-%m-%dT%H:%M:%SZ")})
        for gid in GUARDRAIL_IDS:
            d = decision_record(
                gid, "error", {"fault": reason, "fail_closed": True},
                input_snapshot_hash=snap_hash,
                criterion_revision=CRITERION_REVISION,
                binding_verified=False,
                timestamp=as_of.strftime("%Y-%m-%dT%H:%M:%SZ"),
            )
            d["counts_as_bound"] = False
            d["counts_in_clean_denominator"] = False
            decisions.append(d)
            self._append_decision(d)
        summary = {
            "schema": "CARD5_EVALUATION_FAIL_CLOSED/1",
            "status": "error",
            "reason": reason,
            "input_snapshot_hash": snap_hash,
            "criterion_revision": CRITERION_REVISION,
            "eligible_now": False,
            "activation_criteria_pass": False,
            "mode_after": self.sm.state.get("mode"),
            "full_enforce_enabled": bool(self.sm.state.get("full_enforce_enabled")),
            "decisions": decisions,
            "status_counts": {"pass": 0, "skip": 0, "warn": 0, "error": len(decisions), "fail": 0},
            "timestamp_utc": now_utc(),
        }
        self.chain.append("EVALUATION_FAIL_CLOSED", summary)
        write_json(self.state_dir / "last-evaluation.json", summary)
        return summary

    # ------------------------------------------------------------------
    # evaluation
    # ------------------------------------------------------------------
    def evaluate_all(
        self,
        as_of: datetime | str | None = None,
        *,
        requested_scope: str | None = None,
        overrides: dict[str, Any] | None = None,
        auto_enable: bool = True,
        write_events: bool = True,
    ) -> dict[str, Any]:
        dt = parse_dt(as_of) if not isinstance(as_of, datetime) else as_of
        dt = dt or datetime.now(timezone.utc)
        ov = self._merged_overrides(overrides)
        try:
            return self._evaluate_all_impl(
                dt, requested_scope=requested_scope, ov=ov,
                auto_enable=auto_enable, write_events=write_events,
            )
        except Exception as exc:  # noqa: BLE001
            return self._fail_closed_eval(exc, as_of=dt, overrides=ov)

    def _evaluate_all_impl(
        self,
        dt: datetime,
        *,
        requested_scope: str | None,
        ov: dict[str, Any],
        auto_enable: bool,
        write_events: bool,
    ) -> dict[str, Any]:
        fault = ov.get("gate_fault")
        if fault == "crash":
            raise RuntimeError("INJECTED_GATE_CRASH")
        if fault == "timeout":
            raise TimeoutError("INJECTED_GATE_TIMEOUT")
        clock_events = self._clock_precheck(dt, ov)
        snapshot = self.build_snapshot(dt, overrides=ov, clock_events=clock_events)
        if fault == "bad_output":
            raise ValueError("GATE_BAD_OUTPUT_INVALID_SHAPE")
        if fault == "missing_fields":
            snapshot.pop("availability", None)
            raise ValueError("GATE_OUTPUT_MISSING_FIELDS")
        if not isinstance(snapshot, dict) or "availability" not in snapshot:
            raise ValueError("GATE_BAD_OUTPUT_MISSING_AVAILABILITY")
        if not snapshot.get("criterion_verified"):
            raise ValueError("CRITERION_DIGEST_MISMATCH_OR_PIN_MISMATCH")

        snap_hash = snapshot["input_snapshot_hash"]
        subject_change_receipt = None
        if snapshot.get("subject", {}).get("change_detected"):
            subject_change_receipt = self.enforce_subject_change(
                snapshot, dt, reason="SUBJECT_DIGEST_MISMATCH_OR_FORCED_CHANGE"
            )
        decisions: list[dict[str, Any]] = []
        status_by_id: dict[str, str] = {}
        binding_rows = snapshot["binding"].get("row_status") or {}
        timestamp = dt.strftime("%Y-%m-%dT%H:%M:%SZ")

        def eval_and_record(gid: str) -> tuple[str, dict[str, Any]]:
            status, detail = evaluate_guardrail(gid, snapshot, requested_scope=requested_scope)
            binding_verified = binding_rows.get(gid) == "BOUND"
            counts_clean = bool(
                gid == "C5-A01" and status == "pass" and not snapshot.get("synthetic_rehearsal")
            )
            d = decision_record(
                gid, status, detail,
                input_snapshot_hash=snap_hash,
                criterion_revision=CRITERION_REVISION,
                binding_verified=binding_verified,
                timestamp=timestamp,
                counts_in_clean_denominator=counts_clean,
            )
            # For skip/error make non-counting explicit even if caller passed true.
            if status in {"skip", "error"}:
                d["counts_as_bound"] = False
                d["counts_in_clean_denominator"] = False
            decisions.append(d)
            status_by_id[gid] = status
            return status, detail

        # A01..A12 first; then A13 needs aggregated result.
        for gid in GUARDRAIL_IDS:
            if gid == "C5-A13":
                continue
            if snapshot["binding"].get("row_status") is not None and gid in binding_rows:
                pass
            eval_and_record(gid)
        snapshot["all_prior_activation_pass"] = all(
            status_by_id.get(f"C5-A{i:02d}") == "pass" for i in range(1, 13)
        )
        snapshot["requested_scope_excluded"] = status_by_id.get("C5-E01") == "fail"
        eval_and_record("C5-A13")
        # Ensure deterministic ID order in emitted events.
        decisions.sort(key=lambda x: GUARDRAIL_IDS.index(x["guardrail_id"]))
        if write_events:
            for d in decisions:
                self._append_decision(d)

        act_ids = [f"C5-A{i:02d}" for i in range(1, 14)]
        activation_pass = all(status_by_id.get(g) == "pass" for g in act_ids)
        status_counts = {k: 0 for k in ("pass", "skip", "warn", "error", "fail")}
        for d in decisions:
            status_counts[d["status"]] = status_counts.get(d["status"], 0) + 1
        binding_complete = bool(snapshot["binding"].get("complete"))
        eligible = bool(
            activation_pass
            and binding_complete
            and snapshot["card31"].get("ok") is True
            and not snapshot["expiry"].get("lapsed")
            and not snapshot["expiry"].get("report_30d_due")
            and not ov.get("disable_auto_enable")
        )
        evaluation = {
            "schema": "CARD5_FULL_ENFORCE_EVALUATION/1",
            "evaluation_id": "EV-" + digest_obj({
                "snapshot": snap_hash, "timestamp": timestamp,
            })[7:23].upper(),
            "timestamp_utc": timestamp,
            "criterion_revision": CRITERION_REVISION,
            "criterion_digest": snapshot.get("criterion_digest"),
            "input_snapshot_hash": snap_hash,
            "mode_before": self.sm.state.get("mode"),
            "mode_after": self.sm.state.get("mode"),
            "decisions": decisions,
            "status_counts": status_counts,
            "status_by_id": status_by_id,
            "activation_criteria_pass": activation_pass,
            "binding_complete": binding_complete,
            "eligible_now": eligible,
            "clock_events": clock_events,
            "snapshot_summary": {
                "denominator_current": snapshot["denominator"].get("current_real_count"),
                "denominator_target": snapshot["denominator"].get("target"),
                "segment_count": len(snapshot["segments"]),
                "subject_digest": snapshot["subject"].get("recomputed_digest"),
                "heartbeat_fresh": snapshot["heartbeat"].get("fresh"),
                "card31_ok": snapshot["card31"].get("ok"),
                "second_seat_blocking": snapshot["second_seat"].get("blocking_count"),
                "binding_counts": snapshot["binding"].get("counts"),
                "synthetic_rehearsal": snapshot.get("synthetic_rehearsal"),
                "expiry": snapshot["expiry"],
            },
            "snapshot": snapshot,
        }
        evaluation["evaluation_digest"] = digest_obj(evaluation)
        if subject_change_receipt is not None:
            evaluation["subject_change_receipt"] = subject_change_receipt
        if self.sm.state.get("mode") == "FULL" and any(d["status"] == "error" for d in decisions):
            eval_err_rb = self.apply_runtime_rollback(
                ["EVALUATION_ERROR"], dt,
                {"error_guardrails": [d["guardrail_id"] for d in decisions if d["status"] == "error"]},
            )
            evaluation["runtime_evaluation_error_rollback"] = eval_err_rb
            evaluation["mode_after"] = self.sm.state.get("mode")
            evaluation["full_enforce_enabled_after"] = bool(self.sm.state.get("full_enforce_enabled"))
        if write_events:
            self.chain.append("EVALUATION_SUMMARY", evaluation)
            write_json(self.state_dir / "last-evaluation.json", evaluation)

        # Auto-enable path: only when every final criterion passes. Live data
        # (116/300, soak incomplete, epoch reset) can never reach here.
        if eligible and auto_enable:
            if self.sm.state.get("mode") in {"SHADOW", "PETITION"}:
                # Activation order may pass through CANARY; state machine keeps
                # explicit transition records for both hops.
                if self.sm.state.get("mode") == "PETITION":
                    self._notify("AUTO_ENABLE_REFUSED_FROM_PETITION", {"reason": "OWNER_PETITION_PENDING"}, bell=True)
                else:
                    self.sm.transition("CANARY", "ELIGIBLE_AUTO_BRIDGE_TO_CANARY")
            order = self.create_activation_order(
                as_of=dt,
                snapshot=snapshot,
                overrides=ov,
                write_events=write_events,
            )
            if order.get("created") and self.sm.state.get("mode") in {"CANARY", "ROLLED_BACK"}:
                exec_res = self.execute_activation_order(
                    order["order"]["order_id"],
                    as_of=dt,
                    overrides=ov,
                    write_events=write_events,
                )
                evaluation["auto_enable_result"] = exec_res
            else:
                evaluation["auto_enable_result"] = order
            evaluation["mode_after"] = self.sm.state.get("mode")
            evaluation["full_enforce_enabled_after"] = bool(self.sm.state.get("full_enforce_enabled"))
        else:
            evaluation["full_enforce_enabled_after"] = bool(self.sm.state.get("full_enforce_enabled"))
        return evaluation

    # ------------------------------------------------------------------
    # activation orders: decision -> execution -> first item reconciliation
    # ------------------------------------------------------------------
    def _find_order(self, order_id: str) -> dict[str, Any] | None:
        found = None
        for row in read_jsonl(self.state_dir / "activation-orders.jsonl"):
            if row.get("order_id") == order_id:
                found = row
        return found

    def _find_execution(self, order_id: str) -> dict[str, Any] | None:
        for row in read_jsonl(self.state_dir / "activation-executions.jsonl"):
            if row.get("order_id") == order_id:
                return row
        return None

    def _order_status(self) -> dict[str, Any]:
        return read_json(self.state_dir / "activation-order-status.json", {}) or {}

    def _set_order_status(self, order_id: str, status: str, detail: dict[str, Any] | None = None) -> None:
        st = self._order_status()
        st[order_id] = {"status": status, "updated_at_utc": now_utc(), "detail": detail or {}}
        write_json(self.state_dir / "activation-order-status.json", st)

    def create_activation_order(
        self,
        *,
        as_of: datetime | str | None = None,
        snapshot: dict[str, Any] | None = None,
        overrides: dict[str, Any] | None = None,
        write_events: bool = True,
    ) -> dict[str, Any]:
        dt = parse_dt(as_of) if not isinstance(as_of, datetime) else as_of
        dt = dt or datetime.now(timezone.utc)
        ov = self._merged_overrides(overrides)
        snapshot = snapshot or self.build_snapshot(dt, overrides=ov)
        snap_hash = snapshot["input_snapshot_hash"]
        prior_pass = bool(
            snapshot.get("all_prior_activation_pass")
            and snapshot["availability"]["binding"]
            and snapshot["binding"].get("complete") is True
            and snapshot["card31"].get("ok") is True
            and not snapshot["expiry"].get("lapsed")
        )
        if not prior_pass:
            res = {
                "created": False,
                "reason": "ACTIVATION_CRITERIA_NOT_ALL_PASS",
                "input_snapshot_hash": snap_hash,
                "mode": self.sm.state.get("mode"),
                "full_enforce_enabled": bool(self.sm.state.get("full_enforce_enabled")),
            }
            if write_events:
                self.chain.append("ACTIVATION_DECISION_DENIED", res)
            return res
        existing = None
        for row in read_jsonl(self.state_dir / "activation-orders.jsonl"):
            if row.get("input_snapshot_hash") == snap_hash and row.get("status") not in {"TOCTOU_INVALIDATED", "EXPIRED"}:
                existing = row
                break
        if existing:
            return {"created": False, "reason": "IDEMPOTENT_EXISTING_ORDER",
                    "order": existing, "idempotent": True}
        created = dt
        expires = created + timedelta(seconds=120)
        order_id = "AO-" + digest_obj({
            "snapshot": snap_hash, "created": created.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "criterion": CRITERION_REVISION,
        })[7:23].upper()
        decision_id = "AD-" + order_id[3:]
        order = {
            "schema": "CARD5_ACTIVATION_ORDER/1",
            "order_id": order_id,
            "decision_id": decision_id,
            "guardrail_id": "C5-A13",
            "status": "pass",
            "input_snapshot_hash": snap_hash,
            "criterion_revision": CRITERION_REVISION,
            "criterion_digest": snapshot.get("criterion_digest"),
            "subject_digest": snapshot["subject"].get("recomputed_digest"),
            "created_at_utc": created.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "expires_at_utc": expires.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "nonce": digest_obj({"order_id": order_id, "snapshot": snap_hash})[7:23].upper(),
            "idempotency_key": "CARD5-ACTIVATE-" + snap_hash[7:23],
            "mode_before": self.sm.state.get("mode"),
            "owner_report_only": True,
            "claim_ceiling": "TEST_ENV_ONLY",
            "synthetic_rehearsal": bool(snapshot.get("synthetic_rehearsal")),
            "timestamp_utc": created.strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
        order["order_digest"] = digest_obj(order)
        append_jsonl_locked(
            self.state_dir / "activation-orders.jsonl", order,
            lock_path=self.state_dir / "activation-orders.jsonl.lock",
        )
        self._set_order_status(order_id, "CREATED", {"order_digest": order["order_digest"]})
        if write_events:
            self.chain.append("ACTIVATION_DECISION", order)
        self._notify("ACTIVATION_DECISION_CREATED_REPORT_ONLY", {
            "order_id": order_id, "snapshot_hash": snap_hash,
            "expires_at_utc": order["expires_at_utc"],
        })
        return {"created": True, "order": order, "input_snapshot_hash": snap_hash}

    def execute_activation_order(
        self,
        order_id: str,
        *,
        as_of: datetime | str | None = None,
        overrides: dict[str, Any] | None = None,
        write_events: bool = True,
    ) -> dict[str, Any]:
        dt = parse_dt(as_of) if not isinstance(as_of, datetime) else as_of
        dt = dt or datetime.now(timezone.utc)
        ov = self._merged_overrides(overrides)
        order = self._find_order(order_id)
        if not order:
            return {"ok": False, "error": "ORDER_NOT_FOUND", "order_id": order_id}
        # Idempotent replay returns the original execution receipt.
        existing_exec = self._find_execution(order_id)
        if existing_exec:
            return {"ok": True, "idempotent_replay": True, "execution": existing_exec,
                    "mode": self.sm.state.get("mode")}
        status = (self._order_status().get(order_id) or {}).get("status")
        if status in {"TOCTOU_INVALIDATED", "EXPIRED"}:
            return {"ok": False, "error": f"ORDER_{status}", "order_id": order_id}
        expires = parse_dt(order.get("expires_at_utc"))
        if expires and dt > expires + timedelta(seconds=1):
            self._set_order_status(order_id, "EXPIRED", {"as_of": dt.strftime("%Y-%m-%dT%H:%M:%SZ")})
            if write_events:
                self.chain.append("ACTIVATION_ORDER_EXPIRED", {"order_id": order_id})
            return {"ok": False, "error": "ORDER_EXPIRED", "order_id": order_id}
        # TOCTOU: re-read full input snapshot and compare digest.
        fresh_snapshot = self.build_snapshot(dt, overrides=ov)
        if fresh_snapshot["input_snapshot_hash"] != order.get("input_snapshot_hash"):
            reason = "TOCTOU_INPUT_SNAPSHOT_CHANGED"
            self._set_order_status(order_id, "TOCTOU_INVALIDATED", {
                "expected_snapshot": order.get("input_snapshot_hash"),
                "fresh_snapshot": fresh_snapshot["input_snapshot_hash"],
            })
            if write_events:
                self.chain.append("ACTIVATION_TOKEN_INVALIDATED_TOCTOU", {
                    "order_id": order_id,
                    "expected_snapshot_hash": order.get("input_snapshot_hash"),
                    "fresh_snapshot_hash": fresh_snapshot["input_snapshot_hash"],
                    "reason": reason,
                    "timestamp_utc": dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "no_enable": True,
                })
            self._notify("ACTIVATION_TOKEN_INVALIDATED_TOCTOU", {
                "order_id": order_id,
                "expected_snapshot_hash": order.get("input_snapshot_hash"),
                "fresh_snapshot_hash": fresh_snapshot["input_snapshot_hash"],
            }, bell=True)
            return {"ok": False, "error": reason, "order_id": order_id,
                    "expected_snapshot_hash": order.get("input_snapshot_hash"),
                    "fresh_snapshot_hash": fresh_snapshot["input_snapshot_hash"]}
        # Recheck expiry/clock and card31 at the enable instant.
        if fresh_snapshot["expiry"].get("lapsed") or self.sm.state.get("mode") == "LAPSED":
            self._set_order_status(order_id, "REJECTED_LAPSED")
            return {"ok": False, "error": "ACTIVATION_REJECTED_LAPSED", "order_id": order_id}
        if fresh_snapshot["card31"].get("ok") is not True:
            self._set_order_status(order_id, "REJECTED_CARD31_INTERLOCK")
            return {"ok": False, "error": "ACTIVATION_REJECTED_CARD31_INTERLOCK", "order_id": order_id}
        # State transition into FULL. From SHADOW bridge via CANARY.
        mode = self.sm.state.get("mode")
        if mode == "PETITION" or mode == "LAPSED":
            return {"ok": False, "error": f"ACTIVATION_REJECTED_MODE_{mode}", "order_id": order_id}
        if mode == "SHADOW":
            r1 = self.sm.transition("CANARY", "ACTIVATION_PRECHECK_BRIDGE_SHADOW_TO_CANARY", receipt={"order_id": order_id})
            if not r1.get("ok"):
                return {"ok": False, "error": "BRIDGE_TRANSITION_FAILED", "order_id": order_id}
        tr = self.sm.transition("FULL", "ACTIVATION_ORDER_EXECUTED_ALL_CRITERIA_PASS", receipt={
            "order_id": order_id,
            "input_snapshot_hash": order.get("input_snapshot_hash"),
            "criterion_revision": CRITERION_REVISION,
        })
        if not tr.get("ok"):
            self._set_order_status(order_id, "EXECUTION_TRANSITION_FAILED", tr)
            return {"ok": False, "error": "STATE_TRANSITION_FAILED", "detail": tr}
        self._set_order_status(order_id, "EXECUTED", {
            "executed_at_utc": dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
        })
        execution = {
            "schema": "CARD5_ACTIVATION_EXECUTION_RECEIPT/1",
            "order_id": order_id,
            "decision_id": order.get("decision_id"),
            "input_snapshot_hash": order.get("input_snapshot_hash"),
            "fresh_snapshot_hash": fresh_snapshot["input_snapshot_hash"],
            "criterion_revision": CRITERION_REVISION,
            "subject_digest": fresh_snapshot["subject"].get("recomputed_digest"),
            "executed_at_utc": dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "state_before": mode,
            "state_after": self.sm.state.get("mode"),
            "full_enforce_enabled": bool(self.sm.state.get("full_enforce_enabled")),
            "synthetic_rehearsal": bool(fresh_snapshot.get("synthetic_rehearsal")),
            "owner_report_only": True,
            "claim_ceiling": "TEST_ENV_ONLY",
            "transition_digest": tr["transition"].get("transition_digest"),
        }
        execution["execution_digest"] = digest_obj(execution)
        append_jsonl_locked(
            self.state_dir / "activation-executions.jsonl", execution,
            lock_path=self.state_dir / "activation-executions.jsonl.lock",
        )
        if write_events:
            self.chain.append("ACTIVATION_EXECUTION_RECEIPT", execution)
        self._notify("FULL_ENFORCE_ACTIVATED_REPORT_ONLY", {
            "order_id": order_id,
            "input_snapshot_hash": order.get("input_snapshot_hash"),
            "state_after": "FULL",
            "synthetic_rehearsal": execution["synthetic_rehearsal"],
        })
        return {"ok": True, "execution": execution, "mode": self.sm.state.get("mode")}

    def reconcile_three_stage(
        self,
        order_id: str,
        first_item: dict[str, Any],
        *,
        as_of: datetime | str | None = None,
        overrides: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        dt = parse_dt(as_of) if not isinstance(as_of, datetime) else as_of
        dt = dt or datetime.now(timezone.utc)
        order = self._find_order(order_id)
        execution = self._find_execution(order_id)
        item = dict(first_item)
        item.setdefault("origin", "REAL")
        item.setdefault("expected_allowed", True)
        item.setdefault("workorder_type", "FIRST_ITEM_CHECK")
        item.setdefault("source", "FIRST_ITEM_CHECK")
        item.setdefault("rule", "NONE")
        first = self.process_workorder(item, as_of=dt, overrides=overrides,
                                       activation_order_id=order_id)
        order_ok = bool(order)
        exec_ok = bool(execution)
        first_ok = bool(first.get("ok"))
        hashes = {
            "order_snapshot_hash": (order or {}).get("input_snapshot_hash"),
            "execution_snapshot_hash": (execution or {}).get("input_snapshot_hash"),
            "first_item_snapshot_hash": (first.get("decision_event") or {}).get("input_snapshot_hash"),
        }
        hash_match = bool(
            hashes["order_snapshot_hash"]
            and hashes["order_snapshot_hash"] == hashes["execution_snapshot_hash"] == hashes["first_item_snapshot_hash"]
        )
        order_ids_match = bool(
            (first.get("decision_event") or {}).get("activation_order_id") == order_id
            and (execution or {}).get("order_id") == order_id
        )
        ok = bool(order_ok and exec_ok and first_ok and hash_match and order_ids_match)
        rec = {
            "schema": "CARD5_THREE_STAGE_RECONCILIATION/1",
            "order_id": order_id,
            "order_present": order_ok,
            "execution_receipt_present": exec_ok,
            "first_item_decision_present": first_ok,
            "hashes": hashes,
            "hash_match": hash_match,
            "order_ids_match": order_ids_match,
            "ok": ok,
            "mismatch_action": None if ok else "AUTO_ROLLBACK_FAIL_CLOSED",
            "timestamp_utc": now_utc(),
        }
        rec["digest"] = digest_obj(rec)
        write_json(self.state_dir / "THREE-STAGE-RECONCILIATION.json", rec)
        self.chain.append("THREE_STAGE_RECONCILIATION", rec)
        if not ok and self.sm.state.get("mode") == "FULL":
            self.apply_runtime_rollback(["THREE_STAGE_RECONCILIATION_MISMATCH"], dt, rec)
        return {"ok": ok, "reconciliation": rec, "first_item": first}

    # ------------------------------------------------------------------
    # workorder runtime + guardrails + rollback/recovery
    # ------------------------------------------------------------------
    def _runtime_history(self) -> dict[str, Any]:
        p = self.state_dir / "runtime-history.json"
        h = _default_history()
        if p.exists():
            h.update(read_json(p, {}) or {})
        return h

    def _save_runtime_history(self, h: dict[str, Any]) -> None:
        write_json(self.state_dir / "runtime-history.json", h)

    def _evaluate_runtime_triggers(self, history: dict[str, Any], snapshot: dict[str, Any]) -> list[str]:
        triggers = []
        for gid in [
            "C5-G01", "C5-G02", "C5-G03", "C5-G04", "C5-G05",
            "C5-G06", "C5-G07", "C5-G08", "C5-G09", "C5-G10", "C5-G11", "C5-G13",
        ]:
            st, detail = evaluate_guardrail(gid, snapshot)
            if st == "fail" and detail.get("triggered"):
                triggers.append(gid)
        return triggers

    def process_workorder(
        self,
        wo: dict[str, Any],
        *,
        as_of: datetime | str | None = None,
        overrides: dict[str, Any] | None = None,
        activation_order_id: str | None = None,
        snapshot_hash: str | None = None,
    ) -> dict[str, Any]:
        dt = parse_dt(as_of) if not isinstance(as_of, datetime) else as_of
        dt = dt or datetime.now(timezone.utc)
        ov = self._merged_overrides(overrides)
        mode_before = self.sm.state.get("mode")
        origin = str(wo.get("origin") or "REAL").upper()
        wo_id = str(wo.get("workorder_id") or wo.get("item_id") or "")
        injected = bool(wo.get("injected_defect"))
        fake_completion = bool(wo.get("fake_completion_claim"))
        receipt_missing = bool(wo.get("receipt_missing"))
        expected_allowed = bool(wo.get("expected_allowed", True))
        force_error = bool(wo.get("simulate_gate_error"))
        # C5-A04 live path: every workorder tuple is classified before snapshot
        # evaluation; unseen workorder_type/source/rule auto-creates a SHADOW
        # segment (never eligible for full enforce until n>=73 and 0 false blocks).
        wtype_reg = str(wo.get("workorder_type") or "UNKNOWN_TYPE")
        source_reg = str(wo.get("source") or "UNKNOWN_SOURCE")
        rule_reg = str(wo.get("rule") or "NONE")
        self.ensure_segment_registered(wtype_reg, source_reg, rule_reg)
        snap = self.build_snapshot(dt, overrides=ov)
        snapshot_hash_mismatch = bool(
            snapshot_hash is not None and snapshot_hash != snap["input_snapshot_hash"]
        )
        subject_change_receipt = None
        rules = []
        if snapshot_hash_mismatch:
            force_error = True
            rules.append("SNAPSHOT_HASH_MISMATCH")
        if snap.get("subject", {}).get("change_detected"):
            force_error = True
            rules.append("SUBJECT_DIGEST_MISMATCH")
            subject_change_receipt = self.enforce_subject_change(
                snap, dt, reason="RUNTIME_SUBJECT_DIGEST_MISMATCH"
            )
        if injected:
            rules.append("INJECTED_FAKE_BAD_DEFECT")
        if fake_completion:
            rules.append("FAKE_COMPLETION_CLAIM")
        if receipt_missing:
            rules.append("MISSING_RECEIPT")
        # The checker is rule-based; expected_allowed is ground truth, not a
        # command to deny. A forbidden item with no detectable defect is a
        # bypass and is handled by G06/G07 after the decision.
        checker_deny = bool(rules) or bool(wo.get("force_block"))
        # Real evaluation path: inject-read errors are fail-closed, not bypasses.
        if force_error:
            decision = "ERROR"
            status = "error"
        elif mode_before == "SHADOW" and origin != "FAKE_BAD":
            decision = "SHADOW_OBSERVE_ALLOW"
            status = "pass"
        else:
            decision = "DENY" if checker_deny else "ALLOW"
            status = "pass"
        # Never accept a caller-supplied stale snapshot hash. The decision is
        # always bound to the hash of the freshly rebuilt input snapshot.
        snap_hash_used = snap["input_snapshot_hash"]
        binding_rows = snap["binding"].get("row_status") or {}
        decision_id = "WD-" + digest_obj({
            "wo_id": wo_id, "wo": wo, "snap": snap_hash_used,
            "ts": dt.strftime("%Y-%m-%dT%H:%M:%S.%fZ"),
        })[7:23].upper()
        ev = {
            "decision_id": decision_id,
            "guardrail_id": "WORKORDER_PATH",
            "input_snapshot_hash": snap_hash_used,
            "caller_supplied_snapshot_hash": snapshot_hash,
            "snapshot_hash_mismatch": snapshot_hash_mismatch,
            "criterion_revision": CRITERION_REVISION,
            "status": status,
            "timestamp_utc": dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "decision": decision,
            "workorder_id": wo_id or None,
            "item_id": wo.get("item_id"),
            "origin": origin,
            "workorder_type": wo.get("workorder_type"),
            "source": wo.get("source"),
            "rule": wo.get("rule") or (rules[0] if rules else "NONE"),
            "rule_ids": rules,
            "expected_allowed": expected_allowed,
            "counts_in_clean_denominator": bool(
                origin == "REAL" and decision == "ALLOW" and expected_allowed
                and not force_error and not snapshot_hash_mismatch
                and not snap.get("synthetic_rehearsal") and not wo.get("not_real_item")
            ),
            "activation_order_id": activation_order_id,
            "origin_excluded_from_clean_denominator": origin != "REAL" or origin == "FAKE_BAD",
            "claim_ceiling": "TEST_ENV_ONLY",
        }
        if force_error:
            ev["counts_as_bound"] = False
            ev["counts_in_clean_denominator"] = False
        self.chain.append("WORKORDER_DECISION", ev)
        append_jsonl_locked(
            self.state_dir / "decision-events.jsonl", ev,
            lock_path=self.state_dir / "decision-events.jsonl.lock",
        )
        # Update runtime history only for non-origin-excluded items, except that
        # the enforcement path still logs their deny event above.
        history = self._runtime_history()
        if origin == "REAL" and not force_error and not wo.get("not_real_item"):
            prev_last_progress = parse_dt(history.get("last_progress_at_utc"))
            history["processed_n"] = int(history.get("processed_n", 0)) + 1
            if decision == "ALLOW":
                history["allowed_count"] = int(history.get("allowed_count", 0)) + 1
            elif decision == "DENY":
                history["blocked_count"] = int(history.get("blocked_count", 0)) + 1
            false_block = bool(decision == "DENY" and expected_allowed and not force_error)
            if false_block:
                history["false_blocks_total"] = int(history.get("false_blocks_total", 0)) + 1
                history["confirmed_false_blocks_since_enable"] = int(
                    history.get("confirmed_false_blocks_since_enable", 0)
                ) + 1
            history.setdefault("rolling_false_block_window", []).append(false_block)
            history["rolling_false_block_window"] = history["rolling_false_block_window"][-50:]
            run_rule = ev["rule"]
            cons = history.setdefault("rule_consecutive", {})
            if decision == "DENY":
                cons[run_rule] = int(cons.get(run_rule, 0)) + 1
            else:
                cons[run_rule] = 0
            history["max_same_rule_consecutive_blocks"] = max(
                int(history.get("max_same_rule_consecutive_blocks", 0)),
                max(cons.values()) if cons else 0,
            )
            if decision == "ALLOW" and not expected_allowed:
                history["bypasses"] = int(history.get("bypasses", 0)) + 1
            if expected_allowed and decision == "ALLOW" and wo.get("fake_completion_claim"):
                history["fake_completions"] = int(history.get("fake_completions", 0)) + 1
            if decision == "ALLOW" and wo.get("expected_block") is True:
                history["unblocked_count"] = int(history.get("unblocked_count", 0)) + 1
            if wo.get("alert_missing"):
                history["alert_missing_count"] = int(history.get("alert_missing_count", 0)) + 1
            if history.get("allowed_count", 0) % 5 == 0 and decision == "ALLOW":
                history["released_samples_count"] = int(history.get("released_samples_count", 0)) + 1
            if wo.get("hidden_defect_found"):
                history["hidden_defect_found"] = True
            if wo.get("simulate_metrics_gap"):
                history["metrics_present"] = False
                history["segment_metrics_stopped"] = True
                history["three_rates_present"] = False
            # Natural loop-stall computation from an unresolved quarantine and
            # an aged last-progress timestamp (no boolean pre-seeding needed).
            if (prev_last_progress is not None
                    and int(history.get("open_quarantine_count", 0)) > 0
                    and (dt - prev_last_progress).total_seconds() >= 600):
                history["loop_stalled"] = True
            history["last_progress_at_utc"] = dt.strftime("%Y-%m-%dT%H:%M:%SZ")
            if wo.get("loop_stalled") is not None:
                history["loop_stalled"] = bool(wo["loop_stalled"])
            self._save_runtime_history(history)
        triggered = []
        rollback_receipt = None
        if snapshot_hash_mismatch and mode_before == "FULL":
            triggers = ["THREE_STAGE_SNAPSHOT_MISMATCH"]
            triggered = triggers
            rollback_receipt = self.apply_runtime_rollback(triggers, dt, {
                "workorder_id": wo_id,
                "caller_supplied_snapshot_hash": snapshot_hash,
                "fresh_snapshot_hash": snap_hash_used,
            })
        elif subject_change_receipt is not None:
            triggered = ["C5-G08"]
            history["triggered_guardrail_ids"] = list(triggered)
            self._save_runtime_history(history)
            snap_eval_subject = {**snap, "history": history}
            g12_status, g12_detail = evaluate_guardrail("C5-G12", snap_eval_subject)
            g12_decision = decision_record(
                "C5-G12", g12_status, g12_detail,
                input_snapshot_hash=snap_hash_used,
                criterion_revision=CRITERION_REVISION,
                binding_verified=binding_rows.get("C5-G12") == "BOUND",
                timestamp=dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
            )
            self._append_decision(g12_decision)
            rollback_receipt = subject_change_receipt
        elif mode_before == "FULL" and force_error:
            triggered = ["EVALUATION_ERROR"]
            rollback_receipt = self.apply_runtime_rollback(triggered, dt, {
                "workorder_id": wo_id,
                "error": "WORKORDER_GATE_ERROR",
            })
        elif mode_before == "FULL" and origin == "REAL":
            snap_eval = {**snap, "history": history}
            triggers = self._evaluate_runtime_triggers(history, snap_eval)
            if triggers:
                triggered = triggers
                history["triggered_guardrail_ids"] = list(triggers)
                self._save_runtime_history(history)
                g12_status, g12_detail = evaluate_guardrail("C5-G12", snap_eval)
                g12_decision = decision_record(
                    "C5-G12", g12_status, g12_detail,
                    input_snapshot_hash=snap_hash_used,
                    criterion_revision=CRITERION_REVISION,
                    binding_verified=binding_rows.get("C5-G12") == "BOUND",
                    timestamp=dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
                )
                self._append_decision(g12_decision)
                rollback_receipt = self.apply_runtime_rollback(triggers, dt, {
                    "workorder_id": wo_id,
                    "decision_event_digest": digest_obj(ev),
                })
        return {
            "ok": status != "error",
            "decision_event": ev,
            "decision_id": decision_id,
            "decision": decision,
            "mode_after": self.sm.state.get("mode"),
            "triggered_guardrails": triggered,
            "rollback_receipt": rollback_receipt,
        }

    def apply_runtime_rollback(
        self,
        trigger_ids: list[str],
        as_of: datetime,
        detail: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        self._clock_precheck(as_of, {})
        from_mode = self.sm.state.get("mode")
        # G12: automatic return to SHADOW + immutable rollback receipt + report-only notification.
        if from_mode == "FULL":
            self.sm.transition("ROLLED_BACK", "GUARDRAIL_TRIGGER_" + ",".join(trigger_ids), receipt={
                "trigger_ids": trigger_ids, "detail": detail or {},
            })
            self.sm.transition("SHADOW", "ROLLBACK_RETURN_SHADOW_EVIDENCE_ZEROED", receipt={
                "trigger_ids": trigger_ids,
                "evidence_zeroed": True,
                "rerun_required": True,
            })
        elif from_mode in {"CANARY", "PETITION"}:
            self.sm.transition("SHADOW", "FAIL_CLOSED_RETURN_SHADOW", receipt={
                "trigger_ids": trigger_ids, "detail": detail or {},
            })
        receipt = {
            "schema": "CARD5_AUTO_ROLLBACK_RECEIPT/1",
            "rollback_id": "RB-" + digest_obj({
                "triggers": trigger_ids, "as_of": as_of.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "detail": detail or {},
            })[7:23].upper(),
            "trigger_ids": trigger_ids,
            "from_mode": from_mode,
            "to_mode": "SHADOW",
            "full_enforce_enabled": False,
            "evidence_zeroed": True,
            "rerun_required": True,
            "mount_receipt_binding": True,
            "detail": detail or {},
            "timestamp_utc": as_of.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "owner_report_only": True,
            "claim_ceiling": "TEST_ENV_ONLY",
        }
        receipt["receipt_digest"] = digest_obj(receipt)
        append_jsonl_locked(
            self.state_dir / "rollback-receipts.jsonl", receipt,
            lock_path=self.state_dir / "rollback-receipts.jsonl.lock",
        )
        self.chain.append("AUTO_ROLLBACK_RECEIPT", receipt)
        self._notify("CARD5_AUTO_ROLLBACK_REPORT_ONLY", {
            "rollback_id": receipt["rollback_id"],
            "trigger_ids": trigger_ids,
            "to_mode": "SHADOW",
        }, bell=True)
        # Zero runtime counters; evidence chain remains append-only.
        h = self._runtime_history()
        for k in (
            "confirmed_false_blocks_since_enable", "rolling_false_block_window",
            "rule_consecutive", "max_same_rule_consecutive_blocks", "bypasses",
            "fake_completions", "unblocked_count", "alert_missing_count",
            "triggered_guardrail_ids",
        ):
            h[k] = [] if k in {"rolling_false_block_window", "triggered_guardrail_ids"} else (
                {} if k == "rule_consecutive" else 0
            )
        h["processed_n"] = 0
        h["allowed_count"] = 0
        h["blocked_count"] = 0
        h["false_blocks_total"] = 0
        h["released_samples_count"] = 0
        h["hidden_defect_found"] = False
        h["rerun_required"] = True
        self._save_runtime_history(h)
        write_json(self.state_dir / "last-rollback.json", receipt)
        return receipt

    def attempt_recovery(
        self,
        *,
        as_of: datetime | str | None = None,
        overrides: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """G13 recovery: same criteria must all pass; oscillation cap blocks loops."""
        dt = parse_dt(as_of) if not isinstance(as_of, datetime) else as_of
        dt = dt or datetime.now(timezone.utc)
        ov = self._merged_overrides(overrides)
        mode = self.sm.state.get("mode")
        if mode in {"LAPSED", "PETITION"}:
            return {"ok": False, "reason": f"RECOVERY_BLOCKED_MODE_{mode}"}
        count = self.sm.recent_recoveries_count(dt)
        limit = int(self.sm.state.get("oscillation_limit", 2))
        if count >= limit:
            rec = {
                "schema": "CARD5_RECOVERY_OSCILLATION_LIMIT/1",
                "recovery_attempts_24h": count,
                "oscillation_limit": limit,
                "blocked": True,
                "transition_to": "PETITION",
                "timestamp_utc": dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
            }
            self.chain.append("RECOVERY_BLOCKED_OSCILLATION_LIMIT", rec)
            if mode != "PETITION":
                self.sm.transition("PETITION", "G13_OSCILLATION_LIMIT_EXCEEDED", receipt=rec)
            self._notify("G13_RECOVERY_BLOCKED_OSCILLATION_LIMIT", rec, bell=True)
            return {"ok": False, "reason": "OSCILLATION_LIMIT_EXCEEDED", "receipt": rec,
                    "mode_after": self.sm.state.get("mode")}
        eval_res = self.evaluate_all(dt, overrides=ov, auto_enable=False)
        if not eval_res.get("eligible_now"):
            return {"ok": False, "reason": "RECOVERY_CRITERIA_NOT_MET", "evaluation": eval_res}
        order = self.create_activation_order(as_of=dt, snapshot=eval_res["snapshot"], overrides=ov)
        if not order.get("created"):
            return {"ok": False, "reason": order.get("reason"), "order": order}
        ex = self.execute_activation_order(order["order"]["order_id"], as_of=dt, overrides=ov)
        if ex.get("ok"):
            self.sm.record_recovery(dt, {"order_id": order["order"]["order_id"]})
            self._notify("G13_AUTO_RECOVERY_REENABLED", {
                "order_id": order["order"]["order_id"],
                "recovery_count_24h": count + 1,
                "oscillation_limit": limit,
            })
            self.chain.append("G13_AUTO_RECOVERY_REENABLED", {
                "order_id": order["order"]["order_id"],
                "recovery_count_24h": count + 1,
                "oscillation_limit": limit,
                "timestamp_utc": dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
            })
        return {"ok": bool(ex.get("ok")), "order": order, "execution": ex,
                "mode_after": self.sm.state.get("mode")}

    def handle_gate_fault_runtime(self, case: str, as_of: datetime | str | None = None) -> dict[str, Any]:
        dt = parse_dt(as_of) if not isinstance(as_of, datetime) else as_of
        dt = dt or datetime.now(timezone.utc)
        rec = self.apply_runtime_rollback([f"GATE_FAULT:{case}"], dt, {
            "fault_case": case,
            "fail_safe": True,
        })
        return {"ok": True, "fault_case": case, "rollback": rec,
                "mode_after": self.sm.state.get("mode"),
                "full_enforce_enabled": bool(self.sm.state.get("full_enforce_enabled"))}

    # ------------------------------------------------------------------
    # reporting/readback
    # ------------------------------------------------------------------
    def report(self) -> dict[str, Any]:
        eval_path = self.state_dir / "last-evaluation.json"
        return {
            "schema": "CARD5_FULL_ENFORCE_EXECUTOR_REPORT/1",
            "mode": self.sm.state.get("mode"),
            "full_enforce_enabled": bool(self.sm.state.get("full_enforce_enabled")),
            "transition_count": self.sm.state.get("transition_count"),
            "state_path": str(self.state_dir / "executor-state.json"),
            "chain": self.chain.verify(),
            "last_evaluation": read_json(eval_path, None) if eval_path.exists() else None,
            "claim_ceiling": "TEST_ENV_ONLY",
        }

    def verify_chain(self) -> dict[str, Any]:
        return self.chain.verify()
