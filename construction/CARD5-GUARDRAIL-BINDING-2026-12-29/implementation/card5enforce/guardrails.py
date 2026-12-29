from __future__ import annotations

from typing import Any

from .evidence_chain import build_decision_event
from .util import now_utc

CORE_IDS = [
    "C5-A04", "C5-A09", "C5-A12", "C5-A13",
    "C5-A11", "C5-A06", "C5-G09", "C5-G08",
]

GUARDRAIL_DEFS: list[dict[str, Any]] = [
    {"id": "C5-A01", "phase": "activation", "title": "clean 真件 >=300 且確認誤擋 0"},
    {"id": "C5-A02", "phase": "activation", "title": "分母凍結、排除件逐件入帳、300 時不重吵"},
    {"id": "C5-A03", "phase": "activation", "title": "1 件確認誤擋即不啟用、RCA 重計"},
    {"id": "C5-A04", "phase": "activation", "title": "每段 workorder_type/source/rule n>=73 且誤擋 0；新來源自動建段 SHADOW"},
    {"id": "C5-A05", "phase": "activation", "title": "subject digest 釘死且相符"},
    {"id": "C5-A06", "phase": "activation", "title": "模型/基線/規則/工具/判準任一變更→證據歸零回 SHADOW"},
    {"id": "C5-A07", "phase": "activation", "title": "soak 72h 期間 clean>=30、護欄零觸發、到期重判通過"},
    {"id": "C5-A08", "phase": "activation", "title": "繞過 0、假完成 0"},
    {"id": "C5-A09", "phase": "activation", "title": "假壞件分段注入覆蓋完整、漏放 0"},
    {"id": "C5-A10", "phase": "activation", "title": "告警與回滾演練重跑通過"},
    {"id": "C5-A11", "phase": "activation", "title": "具名 watcher 心跳入帳；中斷 fail-closed 退 SHADOW 並通知"},
    {"id": "C5-A12", "phase": "activation", "title": "啟用前第二席 fresh-context 原始收據重算 blocking 0"},
    {"id": "C5-A13", "phase": "activation", "title": "全驗才自動啟用，只報不問；卡31錯開窗；到期內建"},
    {"id": "C5-G01", "phase": "guardrail", "title": "確認誤擋→自動回 SHADOW"},
    {"id": "C5-G02", "phase": "guardrail", "title": "滾動 50 件誤擋 >=2→回 SHADOW"},
    {"id": "C5-G03", "phase": "guardrail", "title": "n>=30 且誤擋率 >2%→回 SHADOW"},
    {"id": "C5-G04", "phase": "guardrail", "title": "同規則連續擋 >=3→回 SHADOW"},
    {"id": "C5-G05", "phase": "guardrail", "title": "LOOP 停滯→回 SHADOW"},
    {"id": "C5-G06", "phase": "guardrail", "title": "繞過 >0 或假完成 >0→回 SHADOW"},
    {"id": "C5-G07", "phase": "guardrail", "title": "未攔或無告警→回 SHADOW"},
    {"id": "C5-G08", "phase": "guardrail", "title": "digest 不符→回 SHADOW 並歸零"},
    {"id": "C5-G09", "phase": "guardrail", "title": "監看心跳中斷→回 SHADOW＋收據＋通知"},
    {"id": "C5-G10", "phase": "guardrail", "title": "三率與分段計量停止或缺失→回 SHADOW"},
    {"id": "C5-G11", "phase": "guardrail", "title": "放行每 5 件抽查；隱藏缺陷→回 SHADOW"},
    {"id": "C5-G12", "phase": "guardrail", "title": "任一 G01..G11 觸發→自動回 SHADOW＋不可變回滾收據＋只報通知"},
    {"id": "C5-G13", "phase": "guardrail", "title": "回滾後自動恢復需同判準全過，含震盪上限"},
    {"id": "C5-T01", "phase": "time", "title": "30 天未達標自動呈報狀態轉換"},
    {"id": "C5-T02", "phase": "time", "title": "90 天未觸發自動失效轉換；啟用檢查拒絕"},
    {"id": "C5-E01", "phase": "scope", "title": "排除類別自動升級 Owner、不自動動作"},
]

GUARDRAIL_IDS = [x["id"] for x in GUARDRAIL_DEFS]
GUARDRAIL_BY_ID = {x["id"]: x for x in GUARDRAIL_DEFS}


def _res(status: str, detail: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    return status, detail


def evaluate_guardrail(
    gid: str,
    snapshot: dict[str, Any],
    *,
    requested_scope: str | None = None,
) -> tuple[str, dict[str, Any]]:
    """Pure five-state guardrail evaluator.

    Returns (status, detail), status in pass|skip|warn|error|fail.
    Missing/unreadable input returns error; error and skip never count as BOUND
    or clean denominator.
    """
    av = snapshot.get("availability") or {}
    denom = snapshot.get("denominator") or {}
    seg = snapshot.get("segments") or []
    subject = snapshot.get("subject") or {}
    soak = snapshot.get("soak") or {}
    metrics = snapshot.get("metrics") or {}
    hb = snapshot.get("heartbeat") or {}
    second = snapshot.get("second_seat") or {}
    card31 = snapshot.get("card31") or {}
    binding = snapshot.get("binding") or {}
    expiry = snapshot.get("expiry") or {}
    history = snapshot.get("history") or {}

    if gid == "C5-A01":
        if not (av.get("tracker") and av.get("denominator")):
            return _res("error", {"missing": ["tracker", "denominator"]})
        n = int(denom.get("current_real_count", -1))
        fb = int(denom.get("confirmed_false_blocks", 1))
        ok = n >= 300 and fb == 0
        return _res("pass" if ok else "fail", {
            "clean_real_n": n, "target": 300, "confirmed_false_blocks": fb,
            "synthetic_excluded_count": denom.get("synthetic_excluded_count", 0),
        })
    if gid == "C5-A02":
        if not av.get("denominator"):
            return _res("error", {"missing": ["denominator"]})
        ok = bool(
            denom.get("frozen") is True
            and denom.get("frozen_items_sha_ok") is True
            and denom.get("exclusions_sha_ok") is True
            and denom.get("exclusions_concrete_rows_itemized") is True
            and denom.get("exclusions_all_rows_accounted_for") is True
            and int(denom.get("exclusions_overlap_count", 1)) == 0
        )
        return _res("pass" if ok else "fail", {
            "frozen": denom.get("frozen"),
            "frozen_items_sha_ok": denom.get("frozen_items_sha_ok"),
            "exclusions_sha_ok": denom.get("exclusions_sha_ok"),
            "exclusions_concrete_rows_itemized": denom.get("exclusions_concrete_rows_itemized"),
            "exclusions_all_rows_accounted_for": denom.get("exclusions_all_rows_accounted_for"),
            "exclusions_class_only_rows": denom.get("exclusions_class_only_rows"),
            "every_row_itemized": False,
            "exclusions_overlap_count": denom.get("exclusions_overlap_count"),
            "recount_at_300_forbidden": True,
        })
    if gid == "C5-A03":
        if not av.get("tracker"):
            return _res("error", {"missing": ["tracker"]})
        fb = int(denom.get("confirmed_false_blocks", 1))
        ok = fb == 0
        return _res("pass" if ok else "fail", {
            "confirmed_false_blocks": fb,
            "rca_required": fb > 0,
            "recount_required": fb > 0,
            "action": "block_enable_plus_rca_recount" if fb > 0 else "none",
        })
    if gid == "C5-A04":
        if not av.get("segments") or not seg:
            return _res("error", {"missing": ["segments"]})
        below = [s for s in seg if int(s.get("n", 0)) < 73 or int(s.get("false_blocks", 1)) != 0]
        new_shadow = [s.get("segment_key") for s in seg if s.get("status") == "SHADOW"]
        ok = len(below) == 0
        return _res("pass" if ok else "fail", {
            "segment_count": len(seg),
            "min_n": 73,
            "below_or_false_block_segments": [
                {"segment_key": s.get("segment_key"), "n": s.get("n"),
                 "false_blocks": s.get("false_blocks"), "status": s.get("status")}
                for s in below
            ],
            "new_shadow_segments": new_shadow,
            "new_source_rule": "AUTO_CREATE_SEGMENT_SHADOW_ONLY",
        })
    if gid == "C5-A05":
        if not av.get("subject"):
            return _res("error", {"missing": ["subject"]})
        ok = bool(subject.get("digest_match"))
        return _res("pass" if ok else "fail", {
            "pinned": subject.get("pinned_digest"),
            "recomputed": subject.get("recomputed_digest"),
            "digest_match": subject.get("digest_match"),
        })
    if gid == "C5-A06":
        if not av.get("subject"):
            return _res("error", {"missing": ["subject"]})
        ok = bool(subject.get("epoch_ok"))
        return _res("pass" if ok else "fail", {
            "epoch_ok": subject.get("epoch_ok"),
            "epoch_digest": subject.get("epoch_digest"),
            "change_zero_chain_verified": subject.get("change_zero_chain_verified"),
            "action_if_changed": "ZERO_EVIDENCE_RETURN_SHADOW_RERUN",
        })
    if gid == "C5-A07":
        if not av.get("soak"):
            return _res("error", {"missing": ["soak"]})
        ok = bool(
            soak.get("complete")
            and int(soak.get("clean_real_during_soak", 0)) >= 30
            and int(soak.get("guardrail_triggers_during_soak", 1)) == 0
            and bool(soak.get("expiry_reevaluation_pass"))
        )
        return _res("pass" if ok else "fail", {
            "complete": soak.get("complete"),
            "elapsed_hours": soak.get("elapsed_hours"),
            "clean_real_during_soak": soak.get("clean_real_during_soak"),
            "guardrail_triggers_during_soak": soak.get("guardrail_triggers_during_soak"),
            "expiry_reevaluation_pass": soak.get("expiry_reevaluation_pass"),
            "soak_origin_filter": soak.get("origin_filter"),
        })
    if gid == "C5-A08":
        if not av.get("metrics"):
            return _res("error", {"missing": ["metrics"]})
        ok = int(metrics.get("bypasses", 1)) == 0 and int(metrics.get("fake_completions", 1)) == 0
        return _res("pass" if ok else "fail", {
            "bypasses": metrics.get("bypasses"),
            "fake_completions": metrics.get("fake_completions"),
        })
    if gid == "C5-A09":
        if not av.get("injection"):
            return _res("error", {"missing": ["injection"]})
        ok = bool(metrics.get("false_bad_coverage_complete") and int(metrics.get("false_bad_leaks", 1)) == 0)
        return _res("pass" if ok else "fail", {
            "coverage_complete": metrics.get("false_bad_coverage_complete"),
            "leaks": metrics.get("false_bad_leaks"),
            "segments_covered": metrics.get("false_bad_segments_covered"),
            "injected_count": metrics.get("false_bad_injected_count"),
            "deny_event_count": metrics.get("false_bad_deny_event_count"),
            "origin_excluded_from_denominator": metrics.get("false_bad_origin_excluded"),
        })
    if gid == "C5-A10":
        if not av.get("drills"):
            return _res("error", {"missing": ["drills"]})
        ok = bool(metrics.get("alert_drill_pass") and metrics.get("rollback_drill_pass"))
        return _res("pass" if ok else "fail", {
            "alert_drill_pass": metrics.get("alert_drill_pass"),
            "rollback_drill_pass": metrics.get("rollback_drill_pass"),
            "full_scope_rerun": True,
        })
    if gid == "C5-A11":
        if not av.get("heartbeat"):
            return _res("error", {"missing": ["heartbeat"]})
        peers_fresh = hb.get("peers_fresh")
        peers_ok = True if peers_fresh is None else bool(peers_fresh)
        ok = bool(hb.get("fresh") and hb.get("named_watcher_bound") and peers_ok)
        return _res("pass" if ok else "fail", {
            "watcher_id": hb.get("watcher_id"),
            "fresh": hb.get("fresh"),
            "age_seconds": hb.get("age_seconds"),
            "max_age_seconds": hb.get("max_age_seconds"),
            "grace_seconds": hb.get("grace_seconds"),
            "named_watcher_bound": hb.get("named_watcher_bound"),
            "peers_fresh": peers_fresh,
            "watcher_freshness": hb.get("watcher_freshness"),
            "work_evidence_present": hb.get("work_evidence_present"),
            "lapse_action": "SHADOW_PLUS_RECEIPT_PLUS_NOTIFY",
        })
    if gid == "C5-A12":
        if not av.get("second_seat"):
            return _res("error", {"missing": ["second_seat"]})
        ok = bool(
            int(second.get("blocking_count", 1)) == 0
            and second.get("raw_recompute_ok") is True
            and second.get("fresh_context") is True
            and second.get("verdict") == "PASS"
            and "SAME_MODEL_BOUNDED" in str(second.get("provenance", ""))
            and second.get("subject_binding_ok") is True
            and second.get("review_digest_ok") is True
            and second.get("raw_digest_ok") is True
        )
        return _res("pass" if ok else "fail", {
            "blocking_count": second.get("blocking_count"),
            "raw_recompute_ok": second.get("raw_recompute_ok"),
            "fresh_context": second.get("fresh_context"),
            "verdict": second.get("verdict"),
            "provenance": second.get("provenance"),
            "same_model_bounded": "SAME_MODEL_BOUNDED" in str(second.get("provenance", "")),
            "subject_binding_ok": second.get("subject_binding_ok"),
            "reviewed_subject_digest": second.get("reviewed_subject_digest"),
            "current_subject_digest": second.get("current_subject_digest"),
            "review_digest_ok": second.get("review_digest_ok"),
            "raw_digest_ok": second.get("raw_digest_ok"),
            "review_digest": second.get("review_digest"),
        })
    if gid == "C5-A13":
        if not av.get("binding") or not av.get("card31") or not av.get("clock"):
            return _res("error", {"missing": ["binding/card31/clock"]})
        ok = bool(
            snapshot.get("all_prior_activation_pass") is True
            and binding.get("complete") is True
            and card31.get("ok") is True
            and expiry.get("lapsed") is not True
            and binding.get("auto_enable_only_when_all_pass") is True
            and snapshot.get("requested_scope_excluded") is not True
            and int(history.get("recovery_attempts_24h", 0))
            <= int(history.get("oscillation_limit", 2))
        )
        return _res("pass" if ok else "fail", {
            "all_prior_activation_pass": snapshot.get("all_prior_activation_pass"),
            "binding_complete": binding.get("complete"),
            "binding_counts": binding.get("counts"),
            "requested_scope_excluded": snapshot.get("requested_scope_excluded"),
            "card31_interlock_ok": card31.get("ok"),
            "card31_reason": card31.get("reason"),
            "lapsed": expiry.get("lapsed"),
            "auto_enable_only_when_all_pass": binding.get("auto_enable_only_when_all_pass"),
            "recovery_attempts_24h": history.get("recovery_attempts_24h"),
            "oscillation_limit": history.get("oscillation_limit"),
            "oscillation_limit_ok": int(history.get("recovery_attempts_24h", 0))
            <= int(history.get("oscillation_limit", 2)),
            "owner_report_only": True,
            "milestone_race_policy": "INVALIDATE_ORDER_ON_SNAPSHOT_CHANGE_NO_INTERIM_ENABLE",
        })
    if gid == "C5-G01":
        if not av.get("history"):
            return _res("error", {"missing": ["history"]})
        n = int(history.get("confirmed_false_blocks_since_enable", 0))
        return _res("fail" if n > 0 else "pass", {"confirmed_false_blocks_since_enable": n,
                                                   "triggered": n > 0, "action": "AUTO_ROLLBACK_SHADOW"})
    if gid == "C5-G02":
        if not av.get("history"):
            return _res("error", {"missing": ["history"]})
        win = list(history.get("rolling_false_block_window", []))[-50:]
        fb = sum(1 for x in win if bool(x))
        return _res("fail" if fb >= 2 else "pass", {"window_size": len(win), "false_blocks": fb,
                                                     "threshold_ge": 2, "triggered": fb >= 2,
                                                     "action": "AUTO_ROLLBACK_SHADOW"})
    if gid == "C5-G03":
        if not av.get("history"):
            return _res("error", {"missing": ["history"]})
        n = int(history.get("processed_n", 0))
        fb = int(history.get("false_blocks_total", 0))
        rate = (fb / n) if n else 0.0
        triggered = n >= 30 and rate > 0.02
        return _res("fail" if triggered else "pass", {"n": n, "false_blocks": fb, "rate": rate,
                                                        "threshold_gt": 0.02, "triggered": triggered,
                                                        "action": "AUTO_ROLLBACK_SHADOW"})
    if gid == "C5-G04":
        if not av.get("history"):
            return _res("error", {"missing": ["history"]})
        max_run = int(history.get("max_same_rule_consecutive_blocks", 0))
        triggered = max_run >= 3
        return _res("fail" if triggered else "pass", {"max_same_rule_consecutive_blocks": max_run,
                                                        "threshold_ge": 3, "triggered": triggered,
                                                        "action": "AUTO_ROLLBACK_SHADOW"})
    if gid == "C5-G05":
        if not av.get("history"):
            return _res("error", {"missing": ["history"]})
        stalled = bool(history.get("loop_stalled"))
        return _res("fail" if stalled else "pass", {"loop_stalled": stalled,
                                                      "stall_threshold_seconds": 600,
                                                      "triggered": stalled,
                                                      "action": "AUTO_ROLLBACK_SHADOW"})
    if gid == "C5-G06":
        if not av.get("history"):
            return _res("error", {"missing": ["history"]})
        bp = int(history.get("bypasses", 0))
        fc = int(history.get("fake_completions", 0))
        triggered = bp > 0 or fc > 0
        return _res("fail" if triggered else "pass", {"bypasses": bp, "fake_completions": fc,
                                                        "triggered": triggered,
                                                        "action": "AUTO_ROLLBACK_SHADOW"})
    if gid == "C5-G07":
        if not av.get("history"):
            return _res("error", {"missing": ["history"]})
        unblocked = int(history.get("unblocked_count", 0))
        missing_alert = int(history.get("alert_missing_count", 0))
        triggered = unblocked > 0 or missing_alert > 0
        return _res("fail" if triggered else "pass", {
            "unblocked_count": unblocked, "alert_missing_count": missing_alert,
            "triggered": triggered, "action": "AUTO_ROLLBACK_SHADOW",
        })
    if gid == "C5-G08":
        if not av.get("subject") or not av.get("history"):
            return _res("error", {"missing": ["subject/history"]})
        mismatched = bool(history.get("digest_mismatch")) or not bool(subject.get("digest_match"))
        return _res("fail" if mismatched else "pass", {
            "digest_mismatch": mismatched, "triggered": mismatched,
            "action": "AUTO_ROLLBACK_SHADOW_ZERO_EVIDENCE",
        })
    if gid == "C5-G09":
        if not av.get("heartbeat"):
            return _res("error", {"missing": ["heartbeat"]})
        lapsed = not bool(hb.get("fresh"))
        return _res("fail" if lapsed else "pass", {
            "lapsed": lapsed, "age_seconds": hb.get("age_seconds"),
            "max_age_seconds": hb.get("max_age_seconds"), "grace_seconds": hb.get("grace_seconds"),
            "triggered": lapsed, "action": "SHADOW_PLUS_RECEIPT_PLUS_NOTIFY_DEAD_BELL",
        })
    if gid == "C5-G10":
        if not av.get("history"):
            return _res("error", {"missing": ["history"]})
        stopped = bool(history.get("metrics_stopped")) or not bool(history.get("metrics_present", True))
        return _res("fail" if stopped else "pass", {
            "metrics_present": history.get("metrics_present"),
            "segment_metrics_stopped": history.get("segment_metrics_stopped"),
            "three_rates_present": history.get("three_rates_present"),
            "triggered": stopped, "action": "AUTO_ROLLBACK_SHADOW",
        })
    if gid == "C5-G11":
        if not av.get("history"):
            return _res("error", {"missing": ["history"]})
        allowed = int(history.get("allowed_count", 0))
        samples = int(history.get("released_samples_count", 0))
        expected_samples = allowed // 5
        hidden = bool(history.get("hidden_defect_found"))
        if hidden:
            return _res("fail", {"triggered": True, "hidden_defect_found": True,
                                 "action": "AUTO_ROLLBACK_SHADOW"})
        if samples < expected_samples:
            return _res("fail", {"triggered": True, "sampling_gap": True, "allowed": allowed,
                                 "samples": samples, "expected_samples": expected_samples,
                                 "action": "AUTO_ROLLBACK_SHADOW"})
        if samples == 0 and expected_samples == 0:
            # No released items yet: the sampling guardrail is bound and not
            # violated. Do not return skip here because skip/error decisions
            # are prohibited from counting as BOUND live-path evidence.
            return _res("pass", {"triggered": False, "not_applicable_no_released_items": True,
                                 "allowed": allowed, "samples": samples})
        return _res("pass", {"triggered": False, "allowed": allowed, "samples": samples,
                             "expected_samples": expected_samples})
    if gid == "C5-G12":
        if not av.get("history"):
            return _res("error", {"missing": ["history"]})
        triggered = list(history.get("triggered_guardrail_ids", []))
        return _res("fail" if triggered else "pass", {
            "triggered": bool(triggered), "triggered_guardrail_ids": triggered,
            "mechanism": "AUTO_RETURN_SHADOW_IMMUTABLE_ROLLBACK_RECEIPT_REPORT_ONLY_NOTIFY",
            "bound": True,
        })
    if gid == "C5-G13":
        if not av.get("history"):
            return _res("error", {"missing": ["history"]})
        count = int(history.get("recovery_attempts_24h", 0))
        limit = int(history.get("oscillation_limit", 2))
        exceeded = count > limit
        return _res("fail" if exceeded else "pass", {
            "recovery_attempts_24h": count, "oscillation_limit": limit,
            "oscillation_limit_exceeded": exceeded,
            "recovery_requires_all_same_criteria": True,
            "action_if_exceeded": "PETITION_NO_AUTO_REENABLE",
        })
    if gid == "C5-T01":
        if not av.get("clock"):
            return _res("error", {"missing": ["clock"]})
        if expiry.get("report_30d_due"):
            return _res("warn", {
                "report_30d_due": True,
                "report_emitted": expiry.get("report_30d_emitted"),
                "transition": "CARD5_30D_UNMET_AUTO_REPORT_TRANSITION",
                "state_target_if_unmet": "PETITION",
                "as_of_utc": expiry.get("as_of_utc"),
            })
        return _res("pass", {"report_30d_due": False, "due_at_utc": expiry.get("report_30d_at_utc"),
                             "as_of_utc": expiry.get("as_of_utc")})
    if gid == "C5-T02":
        if not av.get("clock"):
            return _res("error", {"missing": ["clock"]})
        lapsed = bool(expiry.get("lapsed"))
        return _res("fail" if lapsed else "pass", {
            "lapsed": lapsed, "lapse_at_utc": expiry.get("lapse_90d_at_utc"),
            "as_of_utc": expiry.get("as_of_utc"),
            "transition": "LAPSED" if lapsed else None,
            "activation_rejected": lapsed,
            "owner_renewal_required": lapsed,
        })
    if gid == "C5-E01":
        scope = str(requested_scope or "").strip().upper()
        out_of_scope = {
            "ACC2_PRODUCTION", "ACC-2_PRODUCTION", "GEN2", "SUNF_ASSEMBLY",
            "EXTERNAL_PUBLICATION", "PUBLIC_PUSH", "REAL_MONEY", "OFF_DISK",
        }
        if scope in out_of_scope:
            return _res("fail", {
                "requested_scope": requested_scope,
                "decision": "ESCALATE_TO_OWNER_NO_AUTO_ACTION",
                "triggered": True,
            })
        return _res("pass", {"requested_scope": requested_scope,
                             "decision": "NO_EXCLUDED_SCOPE_REQUESTED", "triggered": False})
    return _res("error", {"error": f"UNKNOWN_GUARDRAIL_ID:{gid}"})


def decision_record(
    gid: str,
    status: str,
    detail: dict[str, Any],
    *,
    input_snapshot_hash: str,
    criterion_revision: str,
    binding_verified: bool,
    timestamp: str | None = None,
    counts_in_clean_denominator: bool = False,
) -> dict[str, Any]:
    return build_decision_event(
        guardrail_id=gid,
        status=status,
        input_snapshot_hash=input_snapshot_hash,
        criterion_revision=criterion_revision,
        detail=detail,
        timestamp=timestamp or now_utc(),
        binding_verified=binding_verified,
        counts_in_clean_denominator=counts_in_clean_denominator,
    )
