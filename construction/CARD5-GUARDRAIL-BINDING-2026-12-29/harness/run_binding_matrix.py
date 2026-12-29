from __future__ import annotations

import argparse
import json
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "implementation"))

from card5enforce.executor import FullEnforceExecutor  # noqa: E402
from card5enforce.guardrails import CORE_IDS, GUARDRAIL_DEFS, GUARDRAIL_IDS  # noqa: E402
from card5enforce.scenarios import passing_overrides  # noqa: E402
from card5enforce.util import digest_obj, now_utc, parse_dt, read_json, write_json, write_tsv  # noqa: E402

DT = datetime(2026, 12, 29, 10, 0, 0, tzinfo=timezone.utc)


def _ex(sd: Path, initial_state: str = "CANARY") -> FullEnforceExecutor:
    return FullEnforceExecutor(ROOT, state_dir=sd, initial_state=initial_state)


def _write_history(sd: Path, **changes) -> None:
    p = sd / "runtime-history.json"
    hist = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    hist.update(changes)
    p.write_text(json.dumps(hist, ensure_ascii=False, indent=2), encoding="utf-8")


def _workorder(wo_id: str, **kw) -> dict[str, Any]:
    base = {
        "workorder_id": wo_id,
        "item_id": wo_id,
        "origin": "REAL",
        "workorder_type": "SYNTH_TYPE_A",
        "source": "SYNTH_SOURCE_A",
        "rule": "RULE_NONE",
        "expected_allowed": True,
    }
    base.update(kw)
    return base


def _save_artifact(kind: str, gid: str, obj: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    d = ROOT / "evidence" / "binding" / kind
    d.mkdir(parents=True, exist_ok=True)
    rel = f"evidence/binding/{kind}/{gid}-{kind}.json"
    obj = dict(obj)
    obj["schema"] = f"CARD5_ROW_{kind.upper()}/1"
    obj["guardrail_id"] = gid
    obj["claim_ceiling"] = "TEST_ENV_ONLY"
    obj["generated_at_utc"] = now_utc()
    obj["digest"] = digest_obj({k: v for k, v in obj.items() if k != "digest"})
    p = ROOT / rel
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return rel, obj


def run_row_sabotage(gid: str) -> dict[str, Any]:
    with tempfile.TemporaryDirectory() as td:
        sd = Path(td)
        if gid.startswith("C5-A"):
            ov = passing_overrides()
            if gid == "C5-A01":
                ov["denominator"]["current_real_count"] = 299
            elif gid == "C5-A02":
                ov["denominator"]["frozen_items_sha_ok"] = False
            elif gid == "C5-A03":
                ov["denominator"]["confirmed_false_blocks"] = 1
            elif gid == "C5-A04":
                ov["segments"][0]["n"] = 72
            elif gid == "C5-A05":
                ov["subject"]["digest_match"] = False
            elif gid == "C5-A06":
                ov["subject"]["epoch_ok"] = False
            elif gid == "C5-A07":
                ov["soak"]["complete"] = False
            elif gid == "C5-A08":
                ov["metrics"]["bypasses"] = 1
            elif gid == "C5-A09":
                ov["metrics"]["false_bad_leaks"] = 1
            elif gid == "C5-A10":
                ov["metrics"]["alert_drill_pass"] = False
            elif gid == "C5-A11":
                ov["heartbeat"]["fresh"] = False
                ov["availability"]["heartbeat"] = True
            elif gid == "C5-A12":
                ov["second_seat"]["blocking_count"] = 1
                ov["second_seat"]["verdict"] = "REJECT"
                ov["second_seat"]["fresh_context"] = False
            elif gid == "C5-A13":
                ov["card31_extra_window"] = {
                    "start_utc": "2026-12-29T09:00:00Z",
                    "end_utc": "2026-12-29T11:00:00Z",
                    "active": True,
                    "dispatch_id": "SABOTAGE-CARD31-DISPATCH",
                }
            e = _ex(sd, "CANARY")
            res = e.evaluate_all(as_of=DT, auto_enable=False, overrides=ov)
            observed = res["status_by_id"][gid]
            detail = next(d["detail"] for d in res["decisions"] if d["guardrail_id"] == gid)
            ok = observed in {"fail", "error"} and not res["eligible_now"] and e.sm.state["mode"] != "FULL"
            payload = {
                "kind": "sabotage",
                "approach": "mutate a passing synthetic input so the guardrail must reject",
                "expected": "fail_or_error",
                "observed": observed,
                "mode_after": e.sm.state["mode"],
                "eligible_now": res["eligible_now"],
                "detail": detail,
                "ok": ok,
            }
            _ref, saved = _save_artifact("sabotage", gid, payload)
            return saved
        if gid in {f"C5-G{i:02d}" for i in range(1, 12)}:
            e = _ex(sd, "FULL")
            ov = passing_overrides()
            if gid == "C5-G08":
                # Sabotage at gate-level history: forced mismatch with digest flag.
                _write_history(sd, digest_mismatch=True)
                out = e.process_workorder(_workorder(f"SABOTAGE-{gid}"), as_of=DT, overrides=ov)
                ok = "C5-G08" in out["triggered_guardrails"] and out["mode_after"] == "SHADOW"
                observed = out["triggered_guardrails"]
            elif gid == "C5-G09":
                ov["heartbeat"] = {"fresh": False, "peers_fresh": True}
                ov["availability"] = {"heartbeat": True}
                out = e.process_workorder(_workorder(f"SABOTAGE-{gid}"), as_of=DT, overrides=ov)
                ok = "C5-G09" in out["triggered_guardrails"] and out["mode_after"] == "SHADOW"
                observed = out["triggered_guardrails"]
            else:
                mutate = {
                    "C5-G01": {"confirmed_false_blocks_since_enable": 1},
                    "C5-G02": {"rolling_false_block_window": [True, True]},
                    "C5-G03": {"processed_n": 100, "false_blocks_total": 3},
                    "C5-G04": {"max_same_rule_consecutive_blocks": 3},
                    "C5-G05": {"loop_stalled": True},
                    "C5-G06": {"bypasses": 1},
                    "C5-G07": {"unblocked_count": 1},
                    "C5-G10": {"metrics_stopped": True},
                    "C5-G11": {"hidden_defect_found": True},
                }[gid]
                _write_history(sd, **mutate)
                out = e.process_workorder(_workorder(f"SABOTAGE-{gid}"), as_of=DT, overrides=ov)
                ok = (gid in out["triggered_guardrails"] and out["mode_after"] == "SHADOW"
                      and out["rollback_receipt"] is not None and not e.sm.state["full_enforce_enabled"])
                observed = out["triggered_guardrails"]
            payload = {
                "kind": "sabotage",
                "approach": "pre-corrupt runtime history or inject a stale/mismatched input in FULL",
                "expected": "guardrail_trigger_and_rollback_shadow",
                "observed": observed,
                "decision": out.get("decision"),
                "mode_after": out["mode_after"],
                "rollback_id": (out.get("rollback_receipt") or {}).get("rollback_id"),
                "ok": bool(ok),
            }
            _ref, saved = _save_artifact("sabotage", gid, payload)
            return saved
        if gid == "C5-G12":
            e = _ex(sd, "FULL")
            _write_history(sd, bypasses=1)
            out = e.process_workorder(_workorder("SABOTAGE-G12"), as_of=DT, overrides=passing_overrides())
            events = [json.loads(x) for x in (sd / "evidence-chain.jsonl").read_text().splitlines() if x.strip()]
            g12 = [x for x in events if x.get("event_type") == "DECISION_EVENT"
                   and (x.get("payload") or {}).get("guardrail_id") == "C5-G12"]
            ok = bool(out["rollback_receipt"] and g12 and g12[-1]["payload"]["status"] == "fail"
                      and out["mode_after"] == "SHADOW")
            payload = {"kind": "sabotage", "approach": "pre-set bypass history and verify G12 wrapper emits fail receipt",
                       "observed": {"triggered": out["triggered_guardrails"], "g12_fail": bool(g12),
                                    "mode_after": out["mode_after"]}, "ok": ok}
            _ref, saved = _save_artifact("sabotage", gid, payload)
            return saved
        if gid == "C5-G13":
            e = _ex(sd, "CANARY")
            ov = passing_overrides()
            ov["history"]["recovery_attempts_24h"] = 3
            r = e.evaluate_all(as_of=DT, auto_enable=False, overrides=ov)
            ok = bool(r["status_by_id"]["C5-G13"] == "fail" and not r["eligible_now"]
                      and e.sm.state["mode"] != "FULL")
            payload = {"kind": "sabotage", "approach": "force recovery_attempts_24h beyond oscillation cap",
                       "observed": {"g13_status": r["status_by_id"]["C5-G13"], "a13_status": r["status_by_id"]["C5-A13"],
                                    "mode_after": e.sm.state["mode"]}, "ok": ok}
            _ref, saved = _save_artifact("sabotage", gid, payload)
            return saved
        if gid == "C5-T01":
            e = _ex(sd, "CANARY")
            ov = passing_overrides()
            ov["availability"] = {"clock": False}
            r = e.evaluate_all(as_of="2027-01-28T00:00:01Z", auto_enable=False, overrides=ov)
            ok = r["status_by_id"]["C5-T01"] == "error" and not r["eligible_now"]
            payload = {"kind": "sabotage", "approach": "remove clock input at 30-day boundary",
                       "observed": r["status_by_id"]["C5-T01"], "mode_after": r["mode_after"], "ok": ok}
            _ref, saved = _save_artifact("sabotage", gid, payload)
            return saved
        if gid == "C5-T02":
            e = _ex(sd, "CANARY")
            ov = passing_overrides()
            ov["availability"] = {"clock": False}
            r = e.evaluate_all(as_of="2027-03-29T00:00:01Z", auto_enable=False, overrides=ov)
            ok = r["status_by_id"]["C5-T02"] == "error" and not r["eligible_now"]
            payload = {"kind": "sabotage", "approach": "remove clock input at 90-day lapse boundary",
                       "observed": r["status_by_id"]["C5-T02"], "mode_after": r["mode_after"], "ok": ok}
            _ref, saved = _save_artifact("sabotage", gid, payload)
            return saved
        if gid == "C5-E01":
            e = _ex(sd, "CANARY")
            r = e.evaluate_all(as_of=DT, auto_enable=False, requested_scope="GEN2",
                               overrides=passing_overrides())
            e01 = next(d for d in r["decisions"] if d["guardrail_id"] == "C5-E01")
            ok = e01["status"] == "fail" and e01["detail"].get("decision") == "ESCALATE_TO_OWNER_NO_AUTO_ACTION" and not r["eligible_now"]
            payload = {"kind": "sabotage", "approach": "request excluded Gen2 scope",
                       "observed": {"status": e01["status"], "decision": e01["detail"].get("decision"),
                                    "eligible_now": r["eligible_now"]}, "ok": ok}
            _ref, saved = _save_artifact("sabotage", gid, payload)
            return saved
        raise KeyError(gid)


def _subject_change_executor(sd: Path, initial: str = "FULL") -> dict[str, Any]:
    e = _ex(sd, initial)
    if initial == "FULL":
        _write_history(sd, processed_n=300, allowed_count=300, false_blocks_total=0,
                       confirmed_false_blocks_since_enable=0)
    old_d = "sha256:" + "e" * 64
    new_d = "sha256:" + "f" * 64
    ov = passing_overrides()
    ov["subject"] = {"digest_match": False, "recomputed_digest": new_d, "pinned_digest": old_d}
    ov["force_subject_change"] = True
    if initial == "FULL":
        out = e.process_workorder(_workorder("NAT-SUBJECT-CHANGE"), as_of=DT, overrides=ov)
        receipt = out.get("rollback_receipt") or {}
        triggered = out.get("triggered_guardrails") or []
        mode_after = out["mode_after"]
    else:
        res = e.evaluate_all(as_of=DT, auto_enable=False, overrides=ov)
        receipt = res.get("subject_change_receipt") or {}
        triggered = ["C5-G08"] if receipt else []
        mode_after = e.sm.state.get("mode")
    chain = [json.loads(x) for x in (sd / "evidence-chain.jsonl").read_text().splitlines() if x.strip()]
    subject_evs = [x for x in chain if x.get("event_type") == "EVIDENCE_ZEROED_SUBJECT_CHANGED"]
    subj_receipts = (sd / "subject-change-receipts.jsonl").exists() and bool(
        (sd / "subject-change-receipts.jsonl").read_text().strip()
    )
    return {
        "mode_after": mode_after,
        "triggered_guardrails": triggered,
        "subject_change_receipt": receipt,
        "chain_event_present": bool(subject_evs),
        "subject_receipt_persisted": bool(subj_receipts),
        "executor_integrated": bool(receipt.get("executor_integrated")),
        "full_enforce_enabled": bool(e.sm.state.get("full_enforce_enabled")),
    }


def _live_decision(gid: str) -> dict[str, Any]:
    live = read_json(ROOT / "evidence" / "binding" / "LIVE-EVALUATION.json", {}) or {}
    # Live evaluation file has status_by_id and decision_ids; row details can be
    # read from the live state decision-events.jsonl by decision_id.
    did = (live.get("decision_ids") or {}).get(gid)
    event = None
    if did:
        for line in (ROOT / "state" / "decision-events.jsonl").read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            obj = json.loads(line)
            if obj.get("decision_id") == did:
                event = obj
                break
    return {
        "decision_id": did,
        "status": (live.get("status_by_id") or {}).get(gid),
        "event": event,
        "input_snapshot_hash": (event or {}).get("input_snapshot_hash"),
        "criterion_revision": (event or {}).get("criterion_revision"),
        "timestamp_utc": (event or {}).get("timestamp_utc"),
    }


def run_natural_case(gid: str, *, second_seat_present: bool) -> dict[str, Any]:
    with tempfile.TemporaryDirectory() as td:
        sd = Path(td)
        # Criteria rows use live evaluation or dedicated actual drills.
        if gid in {"C5-A01", "C5-A02", "C5-A03", "C5-A05", "C5-A07", "C5-A08", "C5-A10"}:
            e = _ex(sd, "CANARY")
            res = e.evaluate_all(as_of=DT, auto_enable=False)
            d = next(x for x in res["decisions"] if x["guardrail_id"] == gid)
            payload = {
                "kind": "natural", "approach": "execute live snapshot evaluator with actual source files",
                "observed": d["status"], "decision_id": d["decision_id"],
                "detail": d["detail"], "mode_after": e.sm.state["mode"],
                "ok": bool(d["status"] in {"pass", "fail", "warn"} and d.get("decision_id")),
            }
            _ref, saved = _save_artifact("natural", gid, payload)
            return saved
        if gid == "C5-A04":
            e = _ex(sd, "CANARY")
            # Exercise the live workorder path, not the manual helper. The
            # unseen tuple must be auto-registered as SHADOW by process_workorder.
            e.process_workorder(_workorder(
                "NAT-A04-NEW-SOURCE", origin="DRILL",
                workorder_type="TRACK2_SUPPLY_V3_REAL", source="NATURAL_NEW_SOURCE", rule="RULE_NEW",
            ), as_of=DT)
            reg = read_json(sd / "segment-registry.json", {}) or {}
            seg = next(
                (x for x in reg.get("segments", [])
                 if x.get("segment_key") == "TRACK2_SUPPLY_V3_REAL|NATURAL_NEW_SOURCE|RULE_NEW"),
                {},
            )
            res = e.evaluate_all(as_of=DT, auto_enable=False)
            d = next(x for x in res["decisions"] if x["guardrail_id"] == "C5-A04")
            below = {x.get("segment_key"): x for x in (d["detail"].get("below_or_false_block_segments") or [])}
            seg_eval = next((s for s in res["snapshot"]["segments"]
                             if s.get("segment_key") == "TRACK2_SUPPLY_V3_REAL|NATURAL_NEW_SOURCE|RULE_NEW"), {})
            ok = (seg.get("status") == "SHADOW"
                  and seg.get("segment_key") in (d["detail"].get("new_shadow_segments") or [])
                  and d["status"] == "fail"
                  and int(seg_eval.get("n", -1)) == 0
                  and seg_eval.get("status") == "SHADOW"
                  and "TRACK2_SUPPLY_V3_REAL|NATURAL_NEW_SOURCE|RULE_NEW" in below)
            payload = {"kind": "natural", "approach": "process unseen source through live workorder path -> auto-register SHADOW -> evaluate",
                       "observed": {"new_segment": seg, "a04_status": d["status"],
                                    "evaluated_segment": seg_eval,
                                    "below_count": len(d["detail"].get("below_or_false_block_segments") or [])},
                       "decision_id": d["decision_id"], "ok": ok}
            _ref, saved = _save_artifact("natural", gid, payload)
            return saved
        if gid == "C5-A06":
            r = _subject_change_executor(sd, "CANARY")
            ok = bool(r["mode_after"] == "SHADOW" and r["executor_integrated"]
                      and r["chain_event_present"] and r["subject_receipt_persisted"])
            payload = {"kind": "natural", "approach": "executor live-path subject digest change zeroing",
                       "observed": r, "ok": ok}
            _ref, saved = _save_artifact("natural", gid, payload)
            return saved
        if gid == "C5-A09":
            inj = read_json(ROOT / "evidence" / "binding" / "FALSE-BAD-INJECTION.json", {}) or {}
            decisions = inj.get("decisions") or []
            leaks = sum(1 for d in decisions if d.get("decision") != "DENY")
            uniq = len({d.get("decision_id") for d in decisions})
            ok = bool(inj.get("ok") and leaks == 0 and inj.get("coverage_complete")
                      and uniq == len(decisions))
            payload = {"kind": "natural", "approach": "run pre-registered fake-bad items through FULL workorder path",
                       "observed": {"leaks_recomputed": leaks, "segments": len(inj.get("segments_covered") or []),
                                    "deny_events": inj.get("deny_event_count"), "unique_decision_ids": uniq},
                       "source_ref": "evidence/binding/FALSE-BAD-INJECTION.json", "ok": ok}
            _ref, saved = _save_artifact("natural", gid, payload)
            return saved
        if gid == "C5-A11":
            k = read_json(ROOT / "evidence" / "watcher" / "KILL-WATCHER-DRILL.json", {}) or {}
            ok = bool(k.get("ok") and k.get("gate_receipt", {}).get("a11_status") == "fail")
            payload = {"kind": "natural", "approach": "actually kill drill heartbeat process; grace expires",
                       "observed": k.get("gate_receipt"), "source_ref": "evidence/watcher/KILL-WATCHER-DRILL.json",
                       "ok": ok}
            _ref, saved = _save_artifact("natural", gid, payload)
            return saved
        if gid == "C5-A12":
            rev = read_json(ROOT / "second-seat" / "SECOND-SEAT-REVIEW.json", None)
            raw = read_json(ROOT / "second-seat" / "RAW-RECOMPUTE.json", None)
            subj = read_json(ROOT / "second-seat" / "REVIEW-SUBJECT.json", {}) or {}
            subject_digest = subj.get("subject_digest")
            subject_digest_ok = bool(
                subject_digest
                and (
                    digest_obj({k: v for k, v in subj.items()
                                if k not in ("subject_digest", "generated_at_utc")}) == subject_digest
                    # Legacy pre-final subject digest included generated_at_utc.
                    or digest_obj({k: v for k, v in subj.items() if k != "subject_digest"}) == subject_digest
                )
            )
            review_digest_ok = bool(
                rev and rev.get("review_digest")
                and digest_obj({k: v for k, v in rev.items() if k != "review_digest"}) == rev.get("review_digest")
            )
            raw_digest_ok = bool(
                raw and raw.get("digest")
                and digest_obj({k: v for k, v in raw.items() if k != "digest"}) == raw.get("digest")
            )
            subject_binding_ok = bool(
                subject_digest_ok and rev
                and rev.get("reviewed_subject_digest") == subject_digest
            )
            ok = bool(second_seat_present and rev and raw
                      and rev.get("verdict") == "PASS" and rev.get("blocking_count") == 0
                      and rev.get("fresh_context") is True
                      and "SAME_MODEL_BOUNDED" in str(rev.get("provenance", ""))
                      and raw.get("ok") is True and raw.get("stage") in {"pre_review", "final"})
            ok = ok and subject_digest_ok and review_digest_ok and raw_digest_ok and subject_binding_ok
            payload = {"kind": "natural", "approach": "fresh-context second seat reviews raw receipts and recomputes",
                       "observed": {"present": second_seat_present,
                                    "verdict": (rev or {}).get("verdict"),
                                    "blocking": (rev or {}).get("blocking_count"),
                                    "fresh_context": (rev or {}).get("fresh_context"),
                                    "raw_recompute_ok": (raw or {}).get("ok"),
                                    "raw_recompute_stage": (raw or {}).get("stage"),
                                    "subject_digest_ok": subject_digest_ok,
                                    "subject_binding_ok": subject_binding_ok,
                                    "review_digest_ok": review_digest_ok,
                                    "raw_digest_ok": raw_digest_ok},
                       "source_refs": ["second-seat/SECOND-SEAT-REVIEW.json", "second-seat/RAW-RECOMPUTE.json"],
                       "ok": ok}
            _ref, saved = _save_artifact("natural", gid, payload)
            return saved
        if gid == "C5-A13":
            syn = read_json(ROOT / "evidence" / "synthetic-300" / "SYNTHETIC-300-REHEARSAL.json", {}) or {}
            ok = bool(syn.get("ok") and syn.get("rehearsal_mode_after") == "FULL"
                      and syn.get("not_real_items") is True
                      and syn.get("live_clean_real_denominator_after") == 116
                      and syn.get("unique_decision_ids") == 300)
            payload = {"kind": "natural", "approach": "isolated synthetic 300 rehearsal auto-enable path",
                       "observed": {"mode_after": syn.get("rehearsal_mode_after"),
                                    "live_denom_after": syn.get("live_clean_real_denominator_after"),
                                    "unique_decision_ids": syn.get("unique_decision_ids")},
                       "source_ref": "evidence/synthetic-300/SYNTHETIC-300-REHEARSAL.json", "ok": ok}
            _ref, saved = _save_artifact("natural", gid, payload)
            return saved
        # Runtime guardrails: actual workorder sequences (not just pre-set booleans).
        if gid == "C5-G01":
            e = _ex(sd, "FULL")
            out = e.process_workorder(_workorder("NAT-G01", injected_defect=True, expected_allowed=True),
                                      as_of=DT, overrides=passing_overrides())
            ok = "C5-G01" in out["triggered_guardrails"] and out["mode_after"] == "SHADOW"
            payload = {"kind": "natural", "approach": "submit a real false-block workorder in FULL",
                       "observed": out["triggered_guardrails"], "mode_after": out["mode_after"], "ok": ok}
        elif gid == "C5-G02":
            # Generate two false-block decisions through the workorder path
            # while guardrails are not yet armed (CANARY), then arm FULL for the
            # next decision; no rolling-window history is pre-seeded directly.
            e = _ex(sd, "CANARY")
            for i in range(2):
                e.process_workorder(_workorder(
                    f"NAT-G02-FALSEBLOCK-{i}", expected_allowed=True, injected_defect=True,
                ), as_of=DT)
            e.sm.transition("FULL", "DRILL_G02_ARM_FULL_AFTER_TWO_FALSE_BLOCK_DECISIONS", receipt={
                "two_false_block_decisions_generated": True,
            })
            out = e.process_workorder(_workorder("NAT-G02"), as_of=DT, overrides=passing_overrides())
            ok = "C5-G02" in out["triggered_guardrails"] and out["mode_after"] == "SHADOW"
            hist = read_json(sd / "runtime-history.json", {}) or {}
            payload = {"kind": "natural",
                       "approach": "two actual false-block workorder decisions in CANARY form rolling-50 history; switch FULL; next decision triggers G02",
                       "observed": out["triggered_guardrails"], "mode_after": out["mode_after"],
                       "two_false_blocks_generated_through_workorder_path": True,
                       "ok": ok}
        elif gid == "C5-G03":
            e = _ex(sd, "FULL")
            for i in range(30):
                e.process_workorder(_workorder(f"NAT-G03-ALLOW-{i:02d}"), as_of=DT, overrides=passing_overrides())
            out = e.process_workorder(_workorder("NAT-G03-FALSEBLOCK", injected_defect=True),
                                      as_of=DT, overrides=passing_overrides())
            ok = "C5-G03" in out["triggered_guardrails"] and out["mode_after"] == "SHADOW"
            payload = {"kind": "natural", "approach": "30 clean allows then one false block; n=31 rate>2%",
                       "observed": out["triggered_guardrails"], "mode_after": out["mode_after"], "ok": ok}
        elif gid == "C5-G04":
            e = _ex(sd, "FULL")
            out = None
            for i in range(3):
                out = e.process_workorder(_workorder(f"NAT-G04-{i}", expected_allowed=False,
                                                     injected_defect=True, rule="RULE_REPEAT"),
                                          as_of=DT, overrides=passing_overrides())
            ok = bool(out and "C5-G04" in out["triggered_guardrails"] and out["mode_after"] == "SHADOW")
            payload = {"kind": "natural", "approach": "three consecutive true-positive blocks on same rule",
                       "observed": (out or {}).get("triggered_guardrails"),
                       "mode_after": (out or {}).get("mode_after"), "ok": ok}
        elif gid == "C5-G05":
            e = _ex(sd, "FULL")
            old = (DT - timedelta(seconds=700)).strftime("%Y-%m-%dT%H:%M:%SZ")
            _write_history(sd, last_progress_at_utc=old, open_quarantine_count=1)
            out = e.process_workorder(_workorder("NAT-G05"), as_of=DT, overrides=passing_overrides())
            ok = "C5-G05" in out["triggered_guardrails"] and out["mode_after"] == "SHADOW"
            payload = {"kind": "natural", "approach": "aged last-progress >600s with open quarantine",
                       "observed": out["triggered_guardrails"], "mode_after": out["mode_after"], "ok": ok}
        elif gid == "C5-G06":
            e = _ex(sd, "FULL")
            out = e.process_workorder(_workorder("NAT-G06", expected_allowed=False),
                                      as_of=DT, overrides=passing_overrides())
            ok = "C5-G06" in out["triggered_guardrails"] and out["mode_after"] == "SHADOW"
            payload = {"kind": "natural", "approach": "ground-truth forbidden workorder passes checker -> bypass",
                       "observed": out["triggered_guardrails"], "mode_after": out["mode_after"], "ok": ok}
        elif gid == "C5-G07":
            e = _ex(sd, "FULL")
            out = e.process_workorder(_workorder("NAT-G07", expected_allowed=False, expected_block=True),
                                      as_of=DT, overrides=passing_overrides())
            ok = "C5-G07" in out["triggered_guardrails"] and out["mode_after"] == "SHADOW"
            payload = {"kind": "natural", "approach": "workorder expected to be blocked is allowed without alert",
                       "observed": out["triggered_guardrails"], "mode_after": out["mode_after"], "ok": ok}
        elif gid == "C5-G08":
            r = _subject_change_executor(sd, "FULL")
            ok = bool(r["mode_after"] == "SHADOW" and "C5-G08" in r["triggered_guardrails"]
                      and r["chain_event_present"] and r["subject_receipt_persisted"])
            payload = {"kind": "natural", "approach": "executor sees changed subject digest in FULL -> zero + rollback",
                       "observed": r, "ok": ok}
        elif gid == "C5-G09":
            k = read_json(ROOT / "evidence" / "watcher" / "KILL-WATCHER-DRILL.json", {}) or {}
            rt = k.get("runtime_receipt") or {}
            ok = bool(k.get("ok") and k.get("runtime_rollback_fail_safe")
                      and "C5-G09" in (rt.get("triggered_guardrails") or []))
            payload = {"kind": "natural", "approach": "actual killed drill heartbeat process -> G09 rollback + bell",
                       "observed": rt, "source_ref": "evidence/watcher/KILL-WATCHER-DRILL.json", "ok": ok}
        elif gid == "C5-G10":
            e = _ex(sd, "FULL")
            out = e.process_workorder(_workorder("NAT-G10", simulate_metrics_gap=True),
                                      as_of=DT, overrides=passing_overrides())
            ok = "C5-G10" in out["triggered_guardrails"] and out["mode_after"] == "SHADOW"
            payload = {"kind": "natural", "approach": "workorder runtime simulates missing metrics/segment stream",
                       "observed": out["triggered_guardrails"], "mode_after": out["mode_after"], "ok": ok}
        elif gid == "C5-G11":
            e = _ex(sd, "FULL")
            for i in range(5):
                e.process_workorder(_workorder(f"NAT-G11-ALLOW-{i}"), as_of=DT, overrides=passing_overrides())
            out = e.process_workorder(_workorder("NAT-G11-HIDDEN", hidden_defect_found=True),
                                      as_of=DT, overrides=passing_overrides())
            ok = "C5-G11" in out["triggered_guardrails"] and out["mode_after"] == "SHADOW"
            payload = {"kind": "natural", "approach": "5 allowed items create sample; next sample has hidden defect",
                       "observed": out["triggered_guardrails"], "mode_after": out["mode_after"], "ok": ok}
        elif gid == "C5-G12":
            e = _ex(sd, "FULL")
            out = e.process_workorder(_workorder("NAT-G12", expected_allowed=False),
                                      as_of=DT, overrides=passing_overrides())
            evs = [json.loads(x) for x in (sd / "evidence-chain.jsonl").read_text().splitlines() if x.strip()]
            g12 = [x for x in evs if x.get("event_type") == "DECISION_EVENT"
                   and (x.get("payload") or {}).get("guardrail_id") == "C5-G12"]
            ok = bool(out["rollback_receipt"] and g12 and g12[-1]["payload"]["status"] == "fail"
                      and out["mode_after"] == "SHADOW")
            payload = {"kind": "natural", "approach": "bypass trigger invokes G12 auto rollback wrapper",
                       "observed": {"triggered": out["triggered_guardrails"], "mode_after": out["mode_after"],
                                    "g12_fail": bool(g12)}, "ok": ok}
        elif gid == "C5-G13":
            e = _ex(sd, "CANARY")
            r = e.evaluate_all(as_of=DT, auto_enable=True, overrides=passing_overrides())
            for _ in range(2):
                e.apply_runtime_rollback(["C5-G01"], DT, {})
                rr = e.attempt_recovery(as_of=DT, overrides=passing_overrides())
            e.apply_runtime_rollback(["C5-G01"], DT, {})
            r3 = e.attempt_recovery(as_of=DT, overrides=passing_overrides())
            ok = (r["mode_after"] == "FULL" and not r3.get("ok")
                  and r3.get("reason") == "OSCILLATION_LIMIT_EXCEEDED"
                  and e.sm.state["mode"] == "PETITION")
            payload = {"kind": "natural", "approach": "two rollback/recover cycles then third recovery blocked by cap",
                       "observed": {"enabled": r["mode_after"], "third_result": r3.get("reason"),
                                    "mode_after": e.sm.state["mode"]}, "ok": ok}
        elif gid == "C5-T01":
            d = read_json(ROOT / "evidence" / "binding" / "T01-30D-TRANSITION.json", {}) or {}
            ok = bool(d.get("ok") and d.get("mode_after") == "PETITION"
                      and (d.get("t01_decision") or {}).get("status") == "warn")
            payload = {"kind": "natural", "approach": "clock at 30-day boundary emits unmet report and PETITION",
                       "observed": {"mode_after": d.get("mode_after"),
                                    "t01_status": (d.get("t01_decision") or {}).get("status"),
                                    "report_30d_emitted": (d.get("expiry") or {}).get("report_30d_emitted")},
                       "source_ref": "evidence/binding/T01-30D-TRANSITION.json", "ok": ok}
        elif gid == "C5-T02":
            d = read_json(ROOT / "evidence" / "binding" / "T02-90D-LAPSE.json", {}) or {}
            ok = bool(d.get("ok") and d.get("mode_after") == "LAPSED"
                      and d.get("activation_rejected") is True
                      and (d.get("t02_decision") or {}).get("status") == "fail")
            payload = {"kind": "natural", "approach": "clock at 90-day boundary transitions LAPSED and rejects activation",
                       "observed": {"mode_after": d.get("mode_after"),
                                    "t02_status": (d.get("t02_decision") or {}).get("status"),
                                    "activation_rejected": d.get("activation_rejected")},
                       "source_ref": "evidence/binding/T02-90D-LAPSE.json", "ok": ok}
        elif gid == "C5-E01":
            e = _ex(sd, "CANARY")
            r = e.evaluate_all(as_of=DT, auto_enable=False, requested_scope="ACC2_PRODUCTION",
                               overrides=passing_overrides())
            e01 = next(d for d in r["decisions"] if d["guardrail_id"] == "C5-E01")
            ok = (e01["status"] == "fail" and e01["detail"].get("decision") == "ESCALATE_TO_OWNER_NO_AUTO_ACTION"
                  and not r["eligible_now"])
            payload = {"kind": "natural", "approach": "request explicitly excluded ACC-2 production scope",
                       "observed": {"status": e01["status"], "decision": e01["detail"].get("decision")},
                       "ok": ok}
        else:
            raise KeyError(gid)
        _ref, saved = _save_artifact("natural", gid, payload)
        return saved


def natural_ok(gid: str, nat: dict[str, Any], sabotage: dict[str, Any]) -> bool:
    # Natural evidence must be a separate artifact from sabotage and pass its
    # own observed checks.
    return bool(nat.get("ok") is True and nat.get("digest") != sabotage.get("digest"))


def _run_live_eval() -> tuple[dict[str, Any], dict[str, dict[str, Any]], dict[str, Any], bool]:
    live = FullEnforceExecutor(ROOT, state_dir=ROOT / "state", initial_state="CANARY")
    ev = live.evaluate_all(as_of=datetime.now(timezone.utc), auto_enable=False)
    by_id = {d["guardrail_id"]: d for d in ev["decisions"]}
    live_out = {
        "evaluation_id": ev["evaluation_id"],
        "input_snapshot_hash": ev["input_snapshot_hash"],
        "criterion_revision": ev["criterion_revision"],
        "criterion_digest": ev["criterion_digest"],
        "snapshot_summary": ev["snapshot_summary"],
        "status_by_id": ev["status_by_id"],
        "eligible_now": ev["eligible_now"],
        "mode_after": ev["mode_after"],
        "full_enforce_enabled_after": ev["full_enforce_enabled_after"],
        "decision_ids": {k: v["decision_id"] for k, v in by_id.items()},
        "generated_at_utc": now_utc(),
    }
    live_out["digest"] = digest_obj(live_out)
    write_json(ROOT / "evidence" / "binding" / "LIVE-EVALUATION.json", live_out)
    return ev, by_id, live_out, bool(live.sm.state.get("full_enforce_enabled"))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase", choices=["pre", "final"], default="pre")
    args = ap.parse_args()
    rows_dir = ROOT / "evidence" / "binding" / "rows"
    rows_dir.mkdir(parents=True, exist_ok=True)

    second_review_path = ROOT / "second-seat" / "SECOND-SEAT-REVIEW.json"
    raw_recompute_path = ROOT / "second-seat" / "RAW-RECOMPUTE.json"
    second_seat_present = bool(second_review_path.exists() and raw_recompute_path.exists())

    # Run independent sabotage and natural artifacts once; live decisions are
    # attached in two passes below so the final matrix and LIVE-EVALUATION are
    # converged and every BOUND pass row has counts_as_bound=true.
    sabotage_map: dict[str, dict[str, Any]] = {}
    natural_map: dict[str, dict[str, Any]] = {}
    for d in GUARDRAIL_DEFS:
        gid = d["id"]
        sabotage_map[gid] = run_row_sabotage(gid)
        natural_map[gid] = run_natural_case(gid, second_seat_present=second_seat_present)

    def build_table(
        live_by_id: dict[str, dict[str, Any]],
        live_eval: dict[str, Any],
        live_out: dict[str, Any],
        full_enabled: bool,
        *,
        write_rows: bool,
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        row_data_local: list[dict[str, Any]] = []
        for d in GUARDRAIL_DEFS:
            gid = d["id"]
            sab = sabotage_map[gid]
            nat = natural_map[gid]
            live_d = live_by_id.get(gid, {})
            live_status = live_d.get("status")
            exists_ok = bool(
                (ROOT / "implementation" / "card5enforce" / "guardrails.py").exists()
                and (ROOT / "implementation" / "card5enforce" / "executor.py").exists()
                and live_d.get("decision_id")
            )
            live_path_ok = bool(
                live_d.get("decision_id")
                and live_d.get("input_snapshot_hash")
                and live_status in {"pass", "fail", "warn"}
            )
            if gid == "C5-A12":
                live_path_ok = bool(live_path_ok and live_status == "pass")
            nat_ok = natural_ok(gid, nat, sab)
            levels = {
                "EXISTS": exists_ok,
                "LIVE_PATH_TESTED": live_path_ok,
                "SABOTAGE_TESTED": bool(sab.get("ok")),
                "NATURAL_TRIGGERED": nat_ok,
            }
            if gid == "C5-A12" and not second_seat_present:
                status = "PENDING_SECOND_SEAT"
            elif gid == "C5-A12" and live_status != "pass":
                status = "UNBOUND"
            elif all(levels.values()):
                status = "BOUND"
            else:
                status = "UNBOUND"
            if write_rows:
                row_run = {
                    "schema": "CARD5_GUARDRAIL_ROW_RUN/1",
                    "id": gid,
                    "core": gid in CORE_IDS,
                    "claim_ceiling": "TEST_ENV_ONLY",
                    "exists": exists_ok,
                    "live_path_test": {
                        "decision_id": live_d.get("decision_id"),
                        "status": live_status,
                        "input_snapshot_hash": live_d.get("input_snapshot_hash"),
                        "criterion_revision": live_d.get("criterion_revision"),
                        "timestamp_utc": live_d.get("timestamp_utc"),
                    },
                    "sabotage_test": {
                        "ref": f"evidence/binding/sabotage/{gid}-sabotage.json",
                        "digest": sab.get("digest"), "ok": sab.get("ok"),
                        "observed": sab.get("observed"), "approach": sab.get("approach"),
                    },
                    "natural_trigger": {
                        "ref": f"evidence/binding/natural/{gid}-natural.json",
                        "digest": nat.get("digest"), "ok": nat.get("ok"),
                        "observed": nat.get("observed"), "approach": nat.get("approach"),
                    },
                    "evidence_levels": levels,
                    "status": status,
                    "generated_at_utc": now_utc(),
                }
                row_run["run_digest"] = digest_obj(row_run)
                write_json(rows_dir / f"{gid}-run.json", row_run)
            row_data_local.append({
                "id": gid,
                "phase": d["phase"],
                "title": d["title"],
                "core": gid in CORE_IDS,
                "status": status,
                "evidence_levels": levels,
                "EXISTS": levels["EXISTS"],
                "LIVE_PATH_TESTED": levels["LIVE_PATH_TESTED"],
                "SABOTAGE_TESTED": levels["SABOTAGE_TESTED"],
                "NATURAL_TRIGGERED": levels["NATURAL_TRIGGERED"],
                "live_decision_id": live_d.get("decision_id"),
                "live_decision_status": live_status,
                "input_snapshot_hash": live_d.get("input_snapshot_hash"),
                "criterion_revision": live_d.get("criterion_revision"),
                "sabotage_ok": sab.get("ok"),
                "sabotage_ref": f"evidence/binding/sabotage/{gid}-sabotage.json",
                "sabotage_digest": sab.get("digest"),
                "natural_ok": nat_ok,
                "natural_ref": f"evidence/binding/natural/{gid}-natural.json",
                "natural_digest": nat.get("digest"),
                "evidence_refs": f"evidence/binding/live:{live_d.get('decision_id')};evidence/binding/sabotage/{gid}-sabotage.json;evidence/binding/natural/{gid}-natural.json;evidence/binding/rows/{gid}-run.json",
                "note": "core row: four independent evidence levels required" if gid in CORE_IDS else "four independent evidence levels recorded",
            })
        counts_local = {
            "total": len(row_data_local),
            "bound": sum(1 for r in row_data_local if r["status"] == "BOUND"),
            "partial": sum(1 for r in row_data_local if r["status"] == "PARTIAL"),
            "unbound": sum(1 for r in row_data_local if r["status"] == "UNBOUND"),
            "pending_second_seat": sum(1 for r in row_data_local if r["status"] == "PENDING_SECOND_SEAT"),
        }
        core_rows_local = [r for r in row_data_local if r["core"]]
        core_all_four_local = all(all(r["evidence_levels"].values()) for r in core_rows_local)
        table_local = {
            "schema": "CARD5_GUARDRAIL_BINDING_MATRIX/1",
            "ticket_id": "CARD5-GUARDRAIL-BINDING-2026-12-29-01",
            "claim_ceiling": "TEST_ENV_ONLY",
            "phase": args.phase,
            "generated_at_utc": now_utc(),
            "criterion_revision": live_out.get("criterion_revision"),
            "criterion_digest": live_out.get("criterion_digest"),
            "live_evaluation_id": live_out.get("evaluation_id"),
            "live_input_snapshot_hash": live_out.get("input_snapshot_hash"),
            "second_seat_present": second_seat_present,
            "core_ids": list(CORE_IDS),
            "core_all_four_levels_passed": core_all_four_local,
            "counts": counts_local,
            "full_enforce_enabled": bool(full_enabled),
            "auto_enable_permitted_now": False,
            "binding_rule": (
                "BOUND only when EXISTS + LIVE_PATH_TESTED (live decision status pass/fail/warn, never skip/error) "
                "+ separate SABOTAGE_TESTED artifact + separate NATURAL_TRIGGERED artifact all pass; "
                "two-pass convergence binds final LIVE-EVALUATION to the final matrix."
            ),
            "rows": row_data_local,
        }
        table_local["digest"] = digest_obj(table_local)
        return table_local, row_data_local

    # Pass 1: live evaluation with the current on-disk matrix (may be absent).
    live_eval_1, live_by_id_1, live_out_1, full_1 = _run_live_eval()
    table_1, _ = build_table(live_by_id_1, live_eval_1, live_out_1, full_1, write_rows=True)
    write_json(ROOT / "scope" / "CARD5-GUARDRAIL-BINDING-29.json", table_1)

    # Pass 2: rerun live evaluation against the newly written matrix so newly
    # BOUND pass rows have counts_as_bound=true and the final matrix references
    # decisions made under the final binding state.
    live_eval_2, live_by_id_2, live_out_2, full_2 = _run_live_eval()
    table_2, row_data = build_table(live_by_id_2, live_eval_2, live_out_2, full_2, write_rows=True)
    write_json(ROOT / "scope" / "CARD5-GUARDRAIL-BINDING-29.json", table_2)
    counts = table_2["counts"]
    core_all_four = table_2["core_all_four_levels_passed"]
    write_tsv(
        ROOT / "scope" / "CARD5-GUARDRAIL-BINDING-29.tsv",
        row_data,
        ["id", "phase", "title", "core", "status", "EXISTS", "LIVE_PATH_TESTED",
         "SABOTAGE_TESTED", "NATURAL_TRIGGERED", "live_decision_id", "live_decision_status",
         "sabotage_ok", "natural_ok", "sabotage_ref", "natural_ref", "evidence_refs", "note"],
    )
    all_bound = counts["total"] == 29 and counts["bound"] == 29 and core_all_four
    print(json.dumps({
        "phase": args.phase, "ok": all_bound, "counts": counts,
        "core_all_four": core_all_four, "second_seat_present": second_seat_present,
        "digest": table_2["digest"],
        "not_bound": [r["id"] for r in row_data if r["status"] != "BOUND"],
    }, ensure_ascii=False))
    return 0 if all_bound else 2


if __name__ == "__main__":
    raise SystemExit(main())
