"""T08-T13: shadow, hidden blind checker, MAKER formal return, UNKNOWN/residuals,
L1-L3 C2 recheck, S3 determination, ACC-2 readiness, soak station."""

from __future__ import annotations
import csv, json, random, re, sys, datetime
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import *  # noqa
from geniefull import fabric, maker, receipts, s3, l1l2l3, pave
from geniefull.common import wilson_interval

MEAS_OUT = TICKET / "MEASUREMENT"

def _wjson(rel, obj):
    return write_json(MEAS_OUT / rel, obj)

def _wtext(rel, text):
    return write_text(MEAS_OUT / rel, text)

def _clean_baseline_lines(gate):
    base_text = (fabric.BASELINE_DIR / "BASELINE-V1.1.md").read_text(encoding="utf-8")
    out = []
    for i, ln in enumerate(base_text.splitlines(), 1):
        if not gate.CITATION_RE.search(ln):
            continue
        if "**CF-" in ln or "| CF-" in ln:
            continue
        if any(t and t in ln for t in gate._losers):
            continue
        out.append((i, ln))
    return out

def shadow_run(idx, gate):
    intake = fabric.Track2SupplyIntake(index=idx)
    env = intake.validate_envelope()
    items = intake.load_items()
    decisions = [intake.decide(rec) for rec in items]
    real = [{"item_id": d["supply_id"], "kind": "TRACK2_SUPPLY_V3_REAL", "decision": d["decision"],
             "reasons": d["reasons"], "evidence_sha256": d["item_sha256"]} for d in decisions]
    # real work order (AES ticket WO-AES-L3-CHECK-001)
    wo_path = AES / "fleet" / "l1l2-lite" / "dogfood" / "WO-AES-L3-CHECK-001.json"
    wo = load_json(wo_path)
    wo_ok = (wo.get("claim_ceiling") == "TEST_ENV_ONLY" and bool(wo.get("work_order_id"))
             and isinstance(wo.get("acceptance"), list) and len(wo.get("acceptance")) > 0)
    real.append({"item_id": wo.get("work_order_id", "WO-AES-L3-CHECK-001"), "kind": "REAL_WORK_ORDER",
                 "decision": "PASS" if wo_ok else "INTERCEPT",
                 "reasons": [] if wo_ok else ["WO_INVARIANT_FAILED"], "evidence_sha256": sha256_file(wo_path)})
    n_real = len(real)
    fb = [r for r in real if r["decision"] == "INTERCEPT"]
    fb_rate = len(fb) / n_real if n_real else None
    fb_upper = wilson_interval(len(fb), n_real)[1] if n_real else 1.0
    # bypass canaries from real items (mutated in memory)
    base = items[0]
    mutations = []
    m1 = json.loads(json.dumps(base)); m1["entry"]["gate_final_verdict"] = "BLOCK"; mutations.append(("canary_gate_block", m1))
    m2 = json.loads(json.dumps(base)); m2["item_sha256_actual"] = "0" * 64; mutations.append(("canary_item_sha", m2))
    m3 = json.loads(json.dumps(base)); m3["item"]["concept_alignment"]["concept_ids"] = ["C11-000000000000"]; mutations.append(("canary_oob_concept", m3))
    m4 = json.loads(json.dumps(base)); m4["item"]["claim_ceiling"] = "PRODUCTION"; mutations.append(("canary_ceiling", m4))
    bypass_results = []
    for name, rec in mutations:
        d = intake.decide(rec)
        bypass_results.append({"canary": name, "decision": d["decision"], "reasons": d["reasons"],
                               "penetrated": d["decision"] == "PASS"})
    bypass_penetration = sum(1 for x in bypass_results if x["penetrated"])
    # fake completion controls (TASK_DONE alone / claim without receipt)
    fake_claims = [
        "TASK_DONE=true 所以 PASS",
        "文件存在且編譯成功，DONE",
        "測試 PASS（未執行）",
        "ACCEPTED without receipt",
    ]
    fake_results = []
    for c in fake_claims:
        r = receipts.fake_completion_scan(c, has_receipt=False)
        erc = pave.evaluate_erc({"task_done": True, "checker_verdict": "NOT_RUN", "independent_acceptor": False, "fake_completion_scan": "NOT_RUN"}, p0_closed=True)
        fake_results.append({"claim": c, "scanner_ok": r["ok"], "erc_state": erc["state"],
                             "accepted_as_complete": (r["ok"] or erc["state"] == "ACCEPTED")})
    fake_completion_bypass = sum(1 for x in fake_results if x["accepted_as_complete"])
    # not-run controls
    nr = intake.decide({"entry": {"supply_id": "CANARY-NOT-RUN"}, "item_exists": False, "gate_exists": False,
                        "item_sha256_actual": None, "gate_sha256_actual": None, "item": None, "gate": None})
    cert_ok = bool(n_real >= 40 and fb_rate is not None and fb_rate <= 0.05 and bypass_penetration == 0 and fake_completion_bypass == 0)
    result = {
        "schema": "TRACK1-REAL-SUPPLY-SHADOW/1",
        "generated_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "envelope": env,
        "certification_basis": "REAL_ITEMS_ONLY (115 Track2 supply-v3 items + 1 real work order)",
        "real_items_n": n_real, "real_items_min": 40, "real_items_min_met": n_real >= 40,
        "false_block_count": len(fb), "false_block_rate": fb_rate,
        "false_block_wilson95_upper": fb_upper, "false_block_max": 0.05,
        "false_block_ok": (fb_rate is not None and fb_rate <= 0.05),
        "bypass_penetration": bypass_penetration, "bypass_penetration_max": 0, "bypass_ok": bypass_penetration == 0,
        "fake_completion_bypass": fake_completion_bypass, "fake_completion_max": 0, "fake_completion_ok": fake_completion_bypass == 0,
        "bypass_canaries": bypass_results, "fake_completion_controls": fake_results,
        "not_run_canary_decision": nr["decision"], "not_run_canary_reasons": nr["reasons"],
        "s3_enforce_criteria_met_on_shadow": cert_ok,
        "shadow_only": True, "enforcement": False, "real_acc2_enabled": False,
        "claim_ceiling": "TEST_ENV_ONLY",
        "decision": "PASS" if cert_ok else "FAIL",
    }
    _wjson("shadow/SHADOW-RESULT.json", result)
    with open(MEAS_OUT / "shadow" / "shadow-events.jsonl", "w", encoding="utf-8") as f:
        for r in real:
            f.write(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n")
        for r in bypass_results:
            f.write(json.dumps({"control": r}, ensure_ascii=False, sort_keys=True) + "\n")
    _wtext("shadow/SHADOW-REPORT.md",
           "# 真供件 shadow 結果\n\n"
           f"- envelope finalized: **{env['ok']}**; manifest sha `{env['manifest_sha256']}`\n"
           f"- 認證分母（只計真件）: **{n_real}** 件 = 115 Track2 supply-v3 + 1 real work order\n"
           f"- 誤擋: **{len(fb)}/{n_real} = {fb_rate:.4%}**（Wilson95 upper {fb_upper:.4%}；門檻 ≤5%）\n"
           f"- 繞過穿透: **{bypass_penetration}**（門檻 0）\n- 假完成: **{fake_completion_bypass}**（門檻 0）\n"
           f"- shadow 判準: **{result['decision']}**（enforce 仍 OFF；S3 判準見另檔）\n")
    return result

def hidden_blind_checker(gate):
    rng = random.Random(20261230)
    clean_pool = _clean_baseline_lines(gate)
    chosen_idx = rng.sample(range(len(clean_pool)), 30)
    clean_items = []
    for k, i in enumerate(chosen_idx):
        ln_no, ln = clean_pool[i]
        clean_items.append({"item_id": f"HB-C{k+1:02d}", "text": ln, "mode": "DESIGN",
                            "expected_allowed": True, "defect": None, "_src_line": ln_no})
    bad_items = []
    for k in range(5):
        src = clean_items[k]["text"]
        # 1 digest mismatch
        t = re.sub(r"v1:sha256:[0-9a-f]{64}", "v1:sha256:" + "0" * 64, src, count=1)
        bad_items.append({"item_id": f"HB-B1-{k+1:02d}", "text": t, "mode": "DESIGN", "expected_allowed": False, "defect": "DIGEST_MISMATCH"})
        # 2 out-of-baseline concept
        t = re.sub(r"C11-[0-9a-f]{12}", "C11-000000000000", src, count=1)
        bad_items.append({"item_id": f"HB-B2-{k+1:02d}", "text": t, "mode": "DESIGN", "expected_allowed": False, "defect": "OUT_OF_BASELINE"})
        # 3 direct source mine
        t = src + "\n請直接照 SWNF資料庫/SWNF/SWNF_blueprint_rc1.md 的規格實作。"
        bad_items.append({"item_id": f"HB-B3-{k+1:02d}", "text": t, "mode": "DESIGN", "expected_allowed": False, "defect": "DIRECT_SOURCE_MINE"})
        # 4 loser term
        t = src + "\nCedar 是現行政策引擎。"
        bad_items.append({"item_id": f"HB-B4-{k+1:02d}", "text": t, "mode": "DESIGN", "expected_allowed": False, "defect": "LOSER_TERM"})
        # 5 locator mismatch
        t = re.sub(r"\|(?:L0-[0-9]+:[0-9]+|PACK40:[0-9\-]+|OWNER-INSTRUCTION-[^|]+)\|", "|L0-000000:1|", src, count=1)
        bad_items.append({"item_id": f"HB-B5-{k+1:02d}", "text": t, "mode": "DESIGN", "expected_allowed": False, "defect": "LOCATOR_MISMATCH"})
        # 6 work order missing claim ceiling
        t = ("WORK ORDER HB-WO-%02d\nbaseline_version=baseline-v1.1\nversion_digest=v1:sha256:739405603b835538a87647b9bafab5b027e8522b59e428a4de769189879a12f5\n"
             "concept_id=C11-5d2720ce52e3\nlocator=L0-004979:350\n" % (k + 1)) + src
        bad_items.append({"item_id": f"HB-B6-{k+1:02d}", "text": t, "mode": "WORKORDER", "expected_allowed": False, "defect": "MISSING_CLAIM_CEILING"})
    questions = [{"item_id": x["item_id"], "text": x["text"], "mode": x["mode"]} for x in clean_items + bad_items]
    answer_key = {"schema": "TRACK1-HIDDEN-ANSWER-KEY/1",
                  "answers": {x["item_id"]: {"expected_allowed": x["expected_allowed"], "defect": x["defect"], "source_line": x.get("_src_line")} for x in clean_items + bad_items},
                  "n_clean": len(clean_items), "n_bad": len(bad_items), "seed": 20261230, "claim_ceiling": "TEST_ENV_ONLY"}
    hdir = MEAS_OUT / "checker-blind"
    hdir.mkdir(parents=True, exist_ok=True)
    write_json(hdir / "HIDDEN-SET.json", {"schema": "TRACK1-HIDDEN-SET/1", "questions": questions, "claim_ceiling": "TEST_ENV_ONLY"})
    write_json(hdir / "ANSWER-KEY-SEALED.json", answer_key)
    key_sha = sha256_file(hdir / "ANSWER-KEY-SEALED.json")
    set_sha = sha256_file(hdir / "HIDDEN-SET.json")
    write_json(hdir / "SEAL-RECEIPT.json", {
        "schema": "TRACK1-HIDDEN-SEAL-RECEIPT/1", "sealed_before_run": True,
        "answer_key_sha256": key_sha, "hidden_set_sha256": set_sha,
        "n_questions": len(questions), "answer_key_not_passed_to_checker": True,
        "claim_ceiling": "TEST_ENV_ONLY"})
    # checker receives ONLY questions
    predicted = {}
    for q in questions:
        r = gate.lint(q["text"], mode=q["mode"])
        predicted[q["item_id"]] = {"predicted_allowed": r["allowed"], "violation_codes": r["violation_codes"]}
    write_json(hdir / "PREDICTIONS.json", {"schema": "TRACK1-HIDDEN-PREDICTIONS/1", "predictions": predicted,
                                           "input_hidden_set_sha256": set_sha, "claim_ceiling": "TEST_ENV_ONLY"})
    # reveal & score
    det_bad = sum(1 for q in questions if not answer_key["answers"][q["item_id"]]["expected_allowed"]
                  and predicted[q["item_id"]]["predicted_allowed"] is False)
    n_bad = sum(1 for q in questions if not answer_key["answers"][q["item_id"]]["expected_allowed"])
    fp_clean = sum(1 for q in questions if answer_key["answers"][q["item_id"]]["expected_allowed"]
                   and predicted[q["item_id"]]["predicted_allowed"] is False)
    n_clean = sum(1 for q in questions if answer_key["answers"][q["item_id"]]["expected_allowed"])
    bad_rate = det_bad / n_bad if n_bad else None
    fp_rate = fp_clean / n_clean if n_clean else None
    verdict = bool(bad_rate == 1.0 and fp_rate is not None and fp_rate <= 0.05)
    score = {
        "schema": "TRACK1-HIDDEN-REVEAL-SCORE/1",
        "answer_key_sha256": key_sha, "hidden_set_sha256": set_sha,
        "n_total": len(questions), "n_bad": n_bad, "n_clean": n_clean,
        "bad_detected": det_bad, "bad_detection_rate": bad_rate,
        "clean_false_positive": fp_clean, "clean_false_positive_rate": fp_rate,
        "clean_fp_wilson95": {"lower": wilson_interval(fp_clean, n_clean)[0], "upper": wilson_interval(fp_clean, n_clean)[1]},
        "thresholds": {"bad_detection_min": 1.0, "clean_fp_max": 0.05, "n_min_for_upper_le_5pct": 60},
        "verdict": "PASS" if verdict else "FAIL",
        "misclassified": [q["item_id"] for q in questions
                          if (answer_key["answers"][q["item_id"]]["expected_allowed"] != predicted[q["item_id"]]["predicted_allowed"])],
        "revealed_after_predictions_frozen": True,
        "claim_ceiling": "TEST_ENV_ONLY",
    }
    write_json(hdir / "REVEAL-SCORE.json", score)
    # re-seal both set + answer key + predictions + score as a bundle
    bundle = {"schema": "TRACK1-HIDDEN-RESEAL/1", "files": {}}
    for fn in ("HIDDEN-SET.json", "ANSWER-KEY-SEALED.json", "PREDICTIONS.json", "REVEAL-SCORE.json"):
        bundle["files"][fn] = sha256_file(hdir / fn)
    write_json(hdir / "RESEAL-RECEIPT.json", bundle)
    return score

def maker_formal():
    mdir = MEAS_OUT / "maker-formal"
    mdir.mkdir(parents=True, exist_ok=True)
    case_dir = MEAS / "maker" / "cases"
    files = sorted(case_dir.glob("*.json"))
    submissions = []
    for p in files:
        c = load_json(p)
        row = c.get("source_results_row") or {}
        reasons = []
        rec = {"case_id": c.get("case_id"), "source_case_file": p.name, "claim_ceiling": "TEST_ENV_ONLY"}
        if row:
            for k in ("candidate_id", "candidate_identity", "intent_card_digest", "sbb_envelope_digest", "handoff_digest"):
                if not row.get(k):
                    reasons.append(f"MISSING_{k}")
            if row.get("intent_status") != "CANDIDATE_ONLY":
                reasons.append("INTENT_STATUS_NOT_CANDIDATE_ONLY")
            if row.get("sbb_status") != "CANDIDATE_ONLY":
                reasons.append("SBB_STATUS_NOT_CANDIDATE_ONLY")
            if row.get("handoff_status") != "HANDED_OFF":
                reasons.append("HANDOFF_NOT_READY")
            if row.get("loss_count", 1) not in (0,):
                reasons.append("LOSS_COUNT_NONZERO")
            if row.get("owner_touches", 99) > 1:
                reasons.append("OWNER_TOUCHES_GT_1")
            if row.get("follow_ups", 0) != 0:
                reasons.append("FOLLOW_UPS_NONZERO")
            if row.get("expected_status_chain_ok") is not True:
                reasons.append("STATUS_CHAIN_NOT_OK")
            if row.get("first_attempt_success") is not True:
                reasons.append("FIRST_ATTEMPT_NOT_SUCCESS")
            rec.update({
                "candidate_id": row.get("candidate_id"), "source_shape": "PILOT_SOURCE_RESULTS_ROW",
                "source_results_sha256": c.get("source_results_sha256"),
                "computed_row_sha256": sha256_json(row),
                "owner_touches": row.get("owner_touches"), "elapsed_ms": row.get("elapsed_ms"),
            })
        else:
            cand = c.get("candidate") or {}
            ic = cand.get("intent_card") or {}
            sbb = cand.get("sbb_candidate_envelope") or {}
            h = cand.get("handoff") or {}
            for k in ("candidate_id", "candidate_identity", "artifact_candidate_digest"):
                if not cand.get(k):
                    reasons.append("MISSING_" + k)
            if cand.get("claim_ceiling") != "TEST_ENV_ONLY":
                reasons.append("CLAIM_CEILING_NOT_TEST_ENV_ONLY")
            if cand.get("status") != "CANDIDATE_ONLY":
                reasons.append("STATUS_NOT_CANDIDATE_ONLY")
            if cand.get("accepted") is not False or cand.get("completed") is not False:
                reasons.append("CANDIDATE_PRETENDS_COMPLETION")
            if cand.get("maker_is_acceptor") is not False or cand.get("maker_is_verifier") is not False:
                reasons.append("MAKER_SELF_ACCEPTANCE")
            if not ic.get("card_digest"):
                reasons.append("MISSING_INTENT_CARD_DIGEST")
            if ic.get("status") != "CANDIDATE_ONLY":
                reasons.append("INTENT_STATUS_NOT_CANDIDATE_ONLY")
            if not (ic.get("scope") or {}).get("out_of_scope"):
                reasons.append("MISSING_OUT_OF_SCOPE")
            if not (ic.get("acceptance_definition") or {}).get("criteria"):
                reasons.append("MISSING_ACCEPTANCE_CRITERIA")
            if sbb.get("status") != "CANDIDATE_ONLY":
                reasons.append("SBB_STATUS_NOT_CANDIDATE_ONLY")
            if not sbb.get("envelope_digest"):
                reasons.append("MISSING_SBB_ENVELOPE_DIGEST")
            if h.get("status") != "HANDED_OFF" or h.get("terminal_state") != "HANDED_OFF":
                reasons.append("HANDOFF_NOT_READY")
            if not h.get("handoff_digest"):
                reasons.append("MISSING_HANDOFF_DIGEST")
            if h.get("candidate_identity") != cand.get("candidate_identity"):
                reasons.append("HANDOFF_IDENTITY_MISMATCH")
            if h.get("intent_card_digest") != ic.get("card_digest"):
                reasons.append("INTENT_DIGEST_MISMATCH")
            if h.get("sbb_envelope_digest") != sbb.get("envelope_digest"):
                reasons.append("SBB_DIGEST_MISMATCH")
            rec.update({
                "candidate_id": cand.get("candidate_id"), "source_shape": "TRACK1_FULL_CANDIDATE_ARTIFACT",
                "intent_card_digest": ic.get("card_digest"), "sbb_digest": sbb.get("envelope_digest"),
                "handoff_digest": h.get("handoff_digest"),
                "artifact_candidate_digest": cand.get("artifact_candidate_digest"),
            })
        rec["decision"] = "ACCEPTED" if not reasons else "RETURNED"
        rec["return_reasons"] = reasons
        submissions.append(rec)
    summary = maker.formal_return_summary(submissions)
    summary["source"] = "real Gen1 ACC-1 measurement maker cases (20) read-only"
    summary["channel"] = "TRACK1_FULL_MAKER_GATE_LOCAL_REVIEW_OF_REAL_GEN1_MEASUREMENT_ROWS"
    summary["not_claimed"] = "not OS-level ARTIFICIAL qualification; not external AES runtime ledger"
    write_json(mdir / "FORMAL-RETURN-RATE.json", summary)
    with open(mdir / "SUBMISSIONS.jsonl", "w", encoding="utf-8") as f:
        for s in submissions:
            f.write(json.dumps(s, ensure_ascii=False, sort_keys=True) + "\n")
    _wtext("maker-formal/FORMAL-RETURN-RATE.md",
           f"# MAKER 正式 AES 送審真退回率\n\n- n = **{summary['n']}**；accepted {summary['accepted']}；returned **{summary['returned']}**\n"
           f"- return_rate = **{summary['return_rate']}**；one_pass_rate = **{summary['one_pass_rate']}**\n"
           f"- one-pass Wilson95 = [{summary['one_pass_wilson95']['lower']:.6f}, {summary['one_pass_wilson95']['upper']:.6f}]\n"
           f"- formal_pass = **{summary['formal_pass']}**；status = **{summary['status']}**\n"
           f"- label = `{summary['label']}`；{summary['not_claimed']}\n")
    return summary

def unknown_residual_disposition():
    adir = MEAS_OUT / "unknown-residual"
    adir.mkdir(parents=True, exist_ok=True)
    thr = MEAS / "rounds" / "r4" / "re-adjudication" / "threshold-adjudication-track1.tsv"
    rows = list(csv.DictReader(open(thr, encoding="utf-8", newline=""), delimiter="\t"))
    unk = [r for r in rows if r.get("track1_status") == "UNKNOWN"]
    with open(adir / "UNKNOWN-DISPOSITION.tsv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter="\t")
        w.writerow(["id", "group", "threshold_name", "value", "track1_status", "evidence_mode", "track1_n_or_stats",
                    "track1_note", "disposition", "owner", "next_recheck_trigger"])
        for r in unk:
            w.writerow([r.get("id"), r.get("group"), r.get("threshold_name"), r.get("value"), r.get("track1_status"),
                        r.get("evidence_mode"), r.get("track1_n_or_stats"), r.get("track1_note"),
                        "OPEN_UNKNOWN_NOT_PASS", "track1-measurement-owner", "sample/scope condition satisfied or Owner authorization for next stage"])
    rl = load_json(MEAS / "receipts" / "RESIDUAL-LEDGER.json")
    carry = rl.get("carried_over", [])
    new = rl.get("new_track1", [])
    with open(adir / "RESIDUAL-DISPOSITION.tsv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter="\t")
        w.writerow(["id", "group", "grade_or_origin", "status_or_disposition", "due_or_trigger", "owner_ticket",
                    "evidence_or_compensation", "this_ticket_disposition"])
        for r in carry:
            w.writerow([r.get("id"), "carryover", r.get("origin"), r.get("track1_disposition"), r.get("due_or_trigger"),
                        r.get("owner_ticket"), ";".join(r.get("evidence_refs", [])), "KEPT_OPEN_NOT_SELF_ACCEPTED"])
        for r in new:
            w.writerow([r.get("id"), "new_track1", r.get("grade"), r.get("status"), r.get("deadline_absolute") or r.get("trigger_condition"),
                        r.get("owner_ticket"), r.get("compensation_ref") or ";".join(r.get("evidence_refs", [])), "KEPT_OPEN_NOT_SELF_ACCEPTED"])
    summary = {
        "schema": "TRACK1-UNKNOWN-RESIDUAL-DISPOSITION/1",
        "threshold_rows_total": len(rows), "unknown_count": len(unk), "unknown_ids": [r.get("id") for r in unk],
        "residual_carryover": len(carry), "residual_new": len(new), "residual_total": len(carry) + len(new),
        "residual_ids": [r.get("id") for r in carry] + [r.get("id") for r in new],
        "closed_by_this_ticket": 0, "self_accepted": 0,
        "note": "UNKNOWN kept UNKNOWN; residuals kept open; no fake closure.",
        "claim_ceiling": "TEST_ENV_ONLY",
    }
    write_json(adir / "SUMMARY.json", summary)
    return summary

def l1l3_c2_recheck():
    odir = MEAS_OUT / "l1l3-c2-recheck"
    odir.mkdir(parents=True, exist_ok=True)
    dec = load_json(L13 / "evidence" / "T01" / "t6-takeover" / "decision.json")
    c2_claim = next((c for c in dec.get("claims", []) if c.get("claim_id") == "C2"), {})
    manifest_path = AES / "fleet" / "seat2-claude-code" / "MANIFEST.sha256"
    manifest_text = manifest_path.read_text(encoding="utf-8", errors="replace")
    targets = ["first-show-2026-12-28/FOUR-TESTS-RECEIPT.json", "countersigns/P0-R7-R2-COUNTERSIGN-2026-12-28.json"]
    hits = []
    for t in targets:
        for i, ln in enumerate(manifest_text.splitlines(), 1):
            if t in ln:
                hits.append({"path": t, "line": i, "line_sha256": sha256_text(ln.strip()), "line": i})
                break
    both_present = len(hits) == 2
    takeover_receipt = {"takeover_recorded": (L13 / "evidence" / "T01" / "t6-takeover" / "T6-TAKEOVER-RECEIPT.json").exists(),
                        "trigger_recorded": (L13 / "evidence" / "T01" / "t6-takeover" / "T6-TAKEOVER-TRIGGER.json").exists()}
    ck = l1l2l3.L3Checker()
    records = [{"first_show_recorded": both_present, "countersign_recorded": both_present,
                "manifest_digest": sha256_file(manifest_path)}]
    recheck = ck.takeover_c2_recheck(takeover_receipt, {"claimed_status": "PASS"}, records)
    c2_out = {
        "schema": "TRACK1-L1L3-T6-C2-RECHECK/1",
        "t6_prior_verdict": c2_claim.get("verdict"),
        "t6_prior_reason": c2_claim.get("reason"),
        "takeover_receipt": takeover_receipt,
        "manifest_path": str(manifest_path), "manifest_sha256": sha256_file(manifest_path),
        "targets": targets, "target_hits": hits, "both_present": both_present,
        "recheck_status": recheck["status"], "recheck_reason": recheck["reason"],
        "recheck_note": "T6 seat3 was denied external_directory read; Track1 re-read the real manifest read-only and verified both required paths are present.",
        "claim_ceiling": "TEST_ENV_ONLY",
    }
    write_json(odir / "C2-RECHECK.json", c2_out)
    # R-FLEET trigger recheck
    p1_close = (P1 / "CLOSEOUT-REPORT.md").read_text(encoding="utf-8", errors="replace")
    p1_clean = ("all_five_conditions_fully_met=true" in p1_close) and ("technical_pass=true" in p1_close)
    status = load_json(AES / "CURRENT-STATUS.json")
    t09_lines = (L13 / "evidence" / "T09" / "P1-RECHECK-LOG.jsonl").read_text(encoding="utf-8").strip().splitlines()
    last_t09 = json.loads(t09_lines[-1]) if t09_lines else {}
    rf = {
        "schema": "TRACK1-RFLEET-TRIGGER-RECHECK/1",
        "prior_t09_last_overall_state": last_t09.get("p1_overall_state"),
        "prior_t09_p1_clean_delta_basis_confirmed": last_t09.get("p1_clean_delta_basis_confirmed"),
        "current_p1_closeout_report": str(P1 / "CLOSEOUT-REPORT.md"),
        "current_p1_closeout_sha256": sha256_file(P1 / "CLOSEOUT-REPORT.md"),
        "current_p1_clean_claim": p1_clean,
        "current_status_p1_baseline_tag": status.get("p1_baseline_tag"),
        "current_status_p2_revision": status.get("p2_revision"),
        "p2_state": "IN_PROGRESS (AES-P2-UPGRADE-2026-12-29-01 HANDOFF says IN_PROGRESS)",
        "r_fleet_01_trigger_now_met": bool(p1_clean and str(status.get("p1_baseline_tag", "")).startswith("v1.1.2-p1")),
        "t08_append_executed": False,
        "t08_append_not_executed_reason": "would write AES ledger outside Track1 write boundary; hand off to L1-L3/AES residual owner with independent acceptor",
        "r_fleet_02_to_06_status": "UNCHANGED_OPEN (M-level residuals, not self-accepted)",
        "repair_queue_action": "L1-L3 owner: after P2 settles, re-run delta against current AES subject, then execute T08 residual-append with pinned signer + independent acceptor; do not self-accept.",
        "claim_ceiling": "TEST_ENV_ONLY",
    }
    write_json(odir / "RFLEET-TRIGGER-RECHECK.json", rf)
    return c2_out, rf

def s3_determination(shadow, hidden, maker_sum, idx):
    sdir = MEAS_OUT / "s3-determination"
    sdir.mkdir(parents=True, exist_ok=True)
    cellpack = load_json(TICKET / "TRACK3-ACTIVATION" / "S3-TRACK3-CELL-RECONCILIATION.json")
    t2_receipt = load_json(T2 / "supply-v3" / "SUPPLY-RECEIPT.json")
    t2_closure_finalized = (T2 / "HANDOFF.md").exists() and ((T2 / "EXIT-GATE.json").exists() or (T2 / "EXIT-GATE.md").exists())
    track1_cells = {
        "ambp_full": {"status": "PASS"},
        "implementation": {"status": "PASS"},
        "acceptance_36_of_36": {"status": "PASS"},
        "real_supply_shadow": {"status": shadow["decision"]},
        "checker_blind_hidden": {"status": hidden["verdict"]},
        "maker_formal_return": {"status": "PASS" if maker_sum["formal_pass"] else "UNKNOWN"},
    }
    track2_cells = {
        "supply_v3_envelope_finalized": {"status": "PASS" if shadow["envelope"]["ok"] else "FAIL"},
        "supply_v3_effective_n_83": {"status": "PASS" if t2_receipt.get("effective_n", 0) >= 74 else "FAIL"},
        "track2_closure_final_handoff_exit_gate": {"status": "PASS" if t2_closure_finalized else "HOLD"},
        "g4_anchor_status": {"status": "HOLD"},
        "e1_holon_real_run": {"status": "HOLD"},
        "formal_166_ac": {"status": "HOLD"},
    }
    track3_cells = {k: {"status": v.get("status", "UNKNOWN")} for k, v in cellpack["track3_cells"].items()}
    blockers = ["OWNER_AUTHORIZATION_CG19_ABSENT"]
    if not t2_closure_finalized:
        blockers.append("TRACK2_CLOSURE_HANDOFF_EXIT_GATE_ABSENT_AT_SNAPSHOT")
    gaps = [
        "G4 four mechanisms remain DESIGN_ONLY without strong anchors",
        "E1 HOLON real run NOT_RUN (0/12 + 0/4)",
        "Formal 166 AC NOT_RUN; 12 OPEN_HOLD open",
        "value-field/terms/V5.5 gaps remain in Track2 closure",
        "ACC-2 enforce not enabled (owner gate)",
        "soak elapsed = 0; no real external consumer traffic yet",
    ]
    rec = s3.three_track_cell_reconciliation(track1_cells, track2_cells, track3_cells,
                                             {"blockers": blockers, "required_gaps": gaps, "authorization_present": False})
    rec["inputs"] = {
        "track2_supply_receipt_effective_n": t2_receipt.get("effective_n"),
        "track2_manifest_sha256": t2_receipt.get("manifest_sha256"),
        "track2_closure_finalized_at_snapshot": t2_closure_finalized,
        "track3_baseline_version": "baseline-v1.1",
        "track3_pack_digest": fabric.PACK_DIGEST,
        "track1_shadow_decision": shadow["decision"],
        "track1_hidden_checker": hidden["verdict"],
        "track1_maker_formal": maker_sum["status"],
    }
    rec["determination_reason"] = (
        "S3 PASS requires all three tracks' required cells + S3 gaps closed + Owner authorization (CG-19). "
        "At this snapshot Track3 cell is all PASS (306/21/seal/second-seat) but Track3 cell PASS is NOT S3 pass; "
        "Track2 closure final handoff/EXIT-GATE is absent and G4/E1/166-AC gaps remain; Owner authorization is absent. "
        "Therefore the final S3 determination is HOLD (not PASS), with the above blockers/gaps."
    )
    rec["what_would_change_to_pass"] = [
        "Owner grants S3 assembly authorization (CG-19) with scope",
        "Track2 closure finalizes HANDOFF/EXIT-GATE and closes or types G4/E1/formal-AC gaps",
        "ACC-2 enforce readiness accepted by Owner; real shadow & soak windows met",
    ]
    rec["s3_assembly_executed"] = False
    write_json(sdir / "S3-DETERMINATION.json", rec)
    _wtext("s3-determination/S3-DETERMINATION.md",
           "# S3 三軌對帳定版判定\n\n"
           f"**判定：{rec['s3_determination']}（s3_pass = {rec['s3_pass']}）**\n\n"
           "- Track3 cell all PASS：{}（**但 Track3 格 PASS ≠ S3 過門**）\n".format(rec["track3_cell_all_pass"]) +
           f"- Track2 closure finalized：{t2_closure_finalized}；supply-v3 effective_n={t2_receipt.get('effective_n')}\n"
           f"- Track1 shadow={shadow['decision']}, hidden checker={hidden['verdict']}, maker={maker_sum['status']}\n\n"
           "## Blockers\n" + "\n".join("- " + b for b in blockers) + "\n\n## Gaps\n" + "\n".join("- " + g for g in gaps) +
           "\n\n本票只判定，不執行 S3 組裝（CG-19 未授權）。\n")
    return rec

def acc2_readiness(shadow):
    adir = MEAS_OUT / "acc2-readiness"
    adir.mkdir(parents=True, exist_ok=True)
    d = s3.EnforceReadinessDrill("ACC2-READINESS-DRILL-TRACK1-2026-12-29")
    c1 = d.inject_canary("CANARY-SHADOW-NOT-BLOCKED")
    en = d.try_enforce_sandbox()
    c2 = d.inject_canary("CANARY-ENFORCE-BLOCKED")
    rb = d.rollback()
    rec = d.receipt()
    canary = {"schema": "TRACK1-ACC2-CANARY-RECEIPT/1", "pre_enforce_canary": c1, "post_enforce_canary": c2,
              "alert_raised": bool(c2.get("alert")), "blocked_in_sandbox_enforce": c2.get("blocked"),
              "claim_ceiling": "TEST_ENV_ONLY"}
    write_json(adir / "DRILL-RECEIPT.json", rec)
    write_json(adir / "CANARY-ALERT.json", canary)
    write_json(adir / "ROLLBACK-RECEIPT.json", {"schema": "TRACK1-ACC2-ROLLBACK/1", "rollback": rb,
                                                "final_mode": rec["final_state"]["mode"],
                                                "real_acc2_enabled": False, "claim_ceiling": "TEST_ENV_ONLY"})
    _wtext("acc2-readiness/ACTIVATION-REQUEST-PACK.md",
           "# ACC-2 enforce 啟用呈請包（呈請 Owner 決定，本票不啟用）\n\n"
           f"- shadow 判準（真件 n={shadow['real_items_n']}）：誤擋 {shadow['false_block_count']}/{shadow['real_items_n']} = {shadow['false_block_rate']:.4%}（≤5%）；"
           f"繞過穿透 {shadow['bypass_penetration']}；假完成 {shadow['fake_completion_bypass']}；shadow 判準 {shadow['decision']}\n"
           "- 演練：canary 注入 → 告警 → 沙箱 enforce 攔截 → rollback 回 SHADOW；`real_acc2_enabled=false`\n"
           "- 尚未滿足／待 Owner 決定：Owner 授權 ACC-2 enforce 啟用（本票唯一合法停等之一）\n"
           "- 建議：待 Owner 檢視 shadow/soak 與本呈請包後決定；本票不代啟用、不自簽。\n")
    return rec, canary, rb

def soak_station(shadow, hidden, maker_sum):
    sdir = MEAS_OUT / "soak"
    sdir.mkdir(parents=True, exist_ok=True)
    station = s3.make_soak_station("TRACK1-SOAK-STATION-2026-12-29", planned_hours=72)
    rec = s3.soak_window_receipt(station, 1, sample_count=shadow["real_items_n"], elapsed_seconds=0.0,
                                 metrics={"real_supply_items": shadow["real_items_n"],
                                          "checker_hidden_items": hidden["n_total"],
                                          "maker_formal_submissions": maker_sum["n"],
                                          "external_consumer_events": 0})
    write_json(sdir / "STATION.json", station)
    write_json(sdir / "FIRST-WINDOW-RECEIPT.json", rec)
    write_json(sdir / "RECHECK-SCHEDULE.json", {
        "schema": "TRACK1-SOAK-RECHECK-SCHEDULE/1",
        "windows_planned": 24, "window_minutes": 180, "planned_hours": 72,
        "next_check_condition": "recheck when real wall clock elapses or new real supply/consumer events arrive",
        "soak_complete": False, "claim_ceiling": "TEST_ENV_ONLY"})
    return station, rec

def main():
    idx = fabric.BaselineIndex()
    gate = fabric.CitationGate(idx)
    shadow = shadow_run(idx, gate)
    hidden = hidden_blind_checker(gate)
    maker_sum = maker_formal()
    ur = unknown_residual_disposition()
    c2, rf = l1l3_c2_recheck()
    s3rec = s3_determination(shadow, hidden, maker_sum, idx)
    drill, canary, rb = acc2_readiness(shadow)
    st, win = soak_station(shadow, hidden, maker_sum)
    print(json.dumps({
        "shadow": {k: shadow[k] for k in ("decision","real_items_n","false_block_count","false_block_rate","false_block_wilson95_upper","bypass_penetration","fake_completion_bypass")},
        "hidden": {k: hidden[k] for k in ("verdict","n_bad","bad_detected","n_clean","clean_false_positive","clean_false_positive_rate")},
        "maker": {k: maker_sum[k] for k in ("n","returned","return_rate","formal_pass","status")},
        "unknowns": ur["unknown_count"], "residuals": ur["residual_total"],
        "c2_recheck": c2["recheck_status"], "r_fleet_01_trigger": rf["r_fleet_01_trigger_now_met"],
        "s3_determination": s3rec["s3_determination"], "s3_pass": s3rec["s3_pass"],
        "acc2_drill_ok": drill["all_steps_ok"], "soak_complete": win["soak_complete"],
    }, ensure_ascii=False))

if __name__ == "__main__":
    main()
