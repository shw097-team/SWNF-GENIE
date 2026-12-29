# -*- coding: utf-8 -*-
"""Independent reconciler + deterministic oracle runner + fault-injection guards (WP-06).

Never accepts executor self-report; only fresh non-executor reconciler with raw oracle
evidence + negative controls can produce ACCEPT and call PAVE evaluate_erc.
"""
from __future__ import annotations
import copy, hashlib, json, re, subprocess, sys, tempfile, time
from pathlib import Path
from typing import Any
from .contracts.common import (BoardRefusal, digest_obj, sha256_text, now_iso, refuse)
from .contracts.adapters.gen1_adapter import pave_evaluate_erc, validate_worker_payload
from .contracts.models import validate_reconciliation_receipt

INDEPENDENCE_ORDER = {"AUTO_ORACLE": 3, "CROSS_MODEL_CALIBRATED": 3, "OWNER": 4,
                      "FRESH_SAME_MODEL_BOUNDED": 1}
HIGH_RISK = ("HIGH", "CRITICAL")


def _get_path(obj: Any, path: str) -> Any:
    cur = obj
    for part in path.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return None
    return cur


def run_oracle(oracle: dict, *, subject: Any = None, subject_text: str | None = None,
               workdir: str | Path | None = None, timeout: int = 20) -> dict:
    """Deterministic oracle execution. Returns raw output AND ok flag (never trusts submitted summary)."""
    kind = oracle.get("kind")
    cmd = oracle.get("command")
    expected = oracle.get("expected")
    raw: dict[str, Any] = {"kind": kind, "oracle_id": oracle.get("oracle_id", kind),
                           "checks": [], "raw_subject_digest": None}
    if subject is not None:
        raw["raw_subject_digest"] = digest_obj(subject)
    elif subject_text is not None:
        raw["raw_subject_digest"] = sha256_text(str(subject_text))
    try:
        if kind in ("json_rows", "json_row_check", "schema_and_source_check"):
            rows = subject
            if isinstance(subject, dict):
                rows = subject.get("rows", subject.get("items"))
            if not isinstance(rows, list):
                ok = False
                raw["error"] = "subject_rows_not_list"
            else:
                req = list((cmd or {}).get("required_fields", []) or [])
                min_rows = int((cmd or {}).get("min_rows", 1))
                missing = []
                for i, row in enumerate(rows):
                    if not isinstance(row, dict):
                        missing.append({"row": i, "field": "*", "reason": "not_object"})
                        continue
                    for f in req:
                        v = row.get(f)
                        if v is None or v == "":
                            missing.append({"row": i, "field": f})
                raw["row_count"] = len(rows)
                raw["missing"] = missing
                c1 = len(rows) >= min_rows
                c2 = not missing
                raw["checks"] = [{"check": "min_rows", "expected": min_rows, "actual": len(rows), "pass": c1},
                                 {"check": "required_fields", "required": req, "missing_count": len(missing), "pass": c2}]
                ok = c1 and c2
        elif kind == "text_checks":
            text = subject_text if subject_text is not None else (subject if isinstance(subject, str) else json.dumps(subject, ensure_ascii=False, sort_keys=True))
            must = list((cmd or {}).get("must_contain", []) or [])
            mustnot = list((cmd or {}).get("must_not_contain", []) or [])
            checks = []
            for pat in must:
                p = bool(re.search(pat, text))
                checks.append({"check": "must_contain", "pattern": pat, "pass": p})
            for pat in mustnot:
                p = not bool(re.search(pat, text))
                checks.append({"check": "must_not_contain", "pattern": pat, "pass": p})
            raw["checks"] = checks
            ok = all(c["pass"] for c in checks)
        elif kind == "custom_json":
            checks = []
            for chk in (cmd or {}).get("checks", []) or []:
                field = chk.get("field")
                val = _get_path(subject, field) if isinstance(subject, dict) else None
                op = chk.get("op", "exists")
                exp = chk.get("value")
                if op == "exists":
                    p = val is not None
                elif op == "eq":
                    p = val == exp
                elif op == "gte":
                    p = isinstance(val, (int, float)) and val >= exp
                elif op == "contains":
                    p = isinstance(val, str) and str(exp) in val
                else:
                    p = False
                checks.append({"check": field, "op": op, "expected": exp, "actual": val, "pass": bool(p)})
            raw["checks"] = checks
            ok = bool(checks) and all(c["pass"] for c in checks)
        elif kind == "hash_match":
            data = subject_text.encode("utf-8") if subject_text is not None else (
                subject.encode("utf-8") if isinstance(subject, (bytes, bytearray)) else
                str(subject).encode("utf-8"))
            actual = hashlib.sha256(data).hexdigest()
            exp = (cmd or {}).get("expected_sha256") or (expected.get("sha256") if isinstance(expected, dict) else expected)
            raw["checks"] = [{"check": "sha256", "expected": exp, "actual": actual, "pass": actual == exp}]
            ok = actual == exp
        elif kind == "python_command":
            if not isinstance(cmd, (str, list)):
                raw["error"] = "bad_python_command"
                ok = False
            else:
                wd = str(workdir) if workdir else tempfile.mkdtemp(prefix="board-oracle-")
                args = [sys.executable, "-B", "-c", cmd] if isinstance(cmd, str) else [sys.executable, "-B"] + list(cmd)
                env = {"PYTHONDONTWRITEBYTECODE": "1", "PYTHONUTF8": "1", "SYSTEMROOT": __import__("os").environ.get("SYSTEMROOT", "")}
                proc = subprocess.run(args, cwd=wd, capture_output=True, text=True, timeout=timeout, env=env)
                raw["returncode"] = proc.returncode
                raw["stdout"] = proc.stdout
                raw["stderr"] = proc.stderr
                exp = expected if isinstance(expected, dict) else {"exit_code": 0}
                ok = True
                if "exit_code" in exp and proc.returncode != exp["exit_code"]:
                    ok = False
                for pat in exp.get("stdout_contains", []) or []:
                    if pat not in proc.stdout:
                        ok = False
                raw["checks"] = [{"check": "exit_code", "expected": exp.get("exit_code", 0), "actual": proc.returncode, "pass": proc.returncode == exp.get("exit_code", 0)}]
                raw["exit_code"] = proc.returncode
        else:
            # Unknown oracle kind -> fail-closed, never pass
            raw["error"] = f"unknown_oracle_kind:{kind}"
            ok = False
    except Exception as exc:
        raw["error"] = f"oracle_exception:{exc}"
        ok = False
    raw["ok"] = bool(ok)
    return {"ok": bool(ok), "raw_output": raw, "exit_code": 0 if ok else 1, "kind": kind}


def _check_oracle_expected(oracle: dict, raw: dict) -> bool:
    exp = oracle.get("expected")
    if isinstance(exp, dict) and exp.get("pass") is False:
        return False
    return bool(raw.get("ok"))


def _dedupe_sources(sources: list) -> tuple[int, int]:
    digests = []
    for s in sources:
        if isinstance(s, dict):
            digests.append(s.get("sha256") or digest_obj(s))
        else:
            digests.append(str(s))
    return len(digests), len(set(digests))


def trace_accepted_card(events: list[dict], card_id: str, expected_subject_digest: str | None = None) -> dict:
    """AC-20 trace chain: intent atom -> research locator -> contract -> lease/attempt ->
    oracle raw -> reconciliation -> evidence -> AES/board event."""
    draft = None
    claimed = submitted = reconciled = evidence = None
    for e in events:
        t = e.get("event_type")
        if t == "BOARD_DRAFTED" and draft is None:
            draft = e.get("payload", {}).get("draft")
        if e.get("card_id") != card_id:
            continue
        if t == "CARD_CLAIMED":
            claimed = e
        elif t == "ATTEMPT_SUBMITTED":
            submitted = e
        elif t == "RECONCILIATION_ACCEPTED":
            reconciled = e
        elif t == "EVIDENCE_BOUND":
            evidence = e
    missing = []
    if not draft:
        missing.append("BOARD_DRAFTED")
    card = next((c for c in (draft or {}).get("cards", []) if c.get("card_id") == card_id), None)
    if card is None and draft:
        missing.append("card_contract")
    if claimed is None:
        missing.append("CARD_CLAIMED")
    if submitted is None:
        missing.append("ATTEMPT_SUBMITTED")
    if reconciled is None:
        missing.append("RECONCILIATION_ACCEPTED")
    if evidence is None:
        missing.append("EVIDENCE_BOUND")
    if card:
        if not card.get("intent_refs"):
            missing.append("intent_atom")
        if not card.get("research_refs"):
            missing.append("research_locator")
        for rid in card.get("research_refs", []):
            if rid not in (draft or {}).get("research_bundles", {}):
                missing.append(f"research_bundle:{rid}")
        if not (card.get("acceptance_contract") or {}).get("oracle"):
            missing.append("oracle_contract")
    erc = (reconciled or {}).get("payload", {}).get("erc") or {}
    if reconciled is not None and not (erc.get("ok") is True or erc.get("ERC") is True or erc.get("facts", {}).get("ERC") is True or (reconciled.get("payload", {}).get("erc_ok") is True)):
        missing.append("pave_erc")
    receipt = (reconciled or {}).get("payload", {}).get("receipt") or {}
    if not receipt:
        missing.append("reconciliation_receipt")
    else:
        if not receipt.get("oracle_raw_output"):
            missing.append("oracle_raw_output")
        if not receipt.get("reconciler_id") or receipt.get("reconciler_id") == receipt.get("executor_id"):
            missing.append("reconciler_separation")
        if not receipt.get("receipt_digest"):
            missing.append("receipt_digest")
        sd = receipt.get("subject_digest")
        if not sd:
            missing.append("subject_digest")
        if expected_subject_digest and sd != expected_subject_digest:
            missing.append("subject_digest_mismatch")
        if evidence is not None and sd and evidence.get("payload", {}).get("subject_digest") not in (None, sd):
            missing.append("evidence_subject_digest_mismatch")
    return {
        "ok": not missing,
        "code": "TRACE_OK" if not missing else "TRACE_BROKEN",
        "card_id": card_id,
        "missing": missing,
        "chain": {
            "intent_refs": (card or {}).get("intent_refs"),
            "research_refs": (card or {}).get("research_refs"),
            "contract_digest": digest_obj(card) if card else None,
            "claim_event_seq": (claimed or {}).get("seq"),
            "attempt_event_seq": (submitted or {}).get("seq"),
            "oracle_raw": receipt.get("oracle_raw_output"),
            "reconciliation_event_seq": (reconciled or {}).get("seq"),
            "evidence_event_seq": (evidence or {}).get("seq"),
            "erc": erc,
        },
    }


class Reconciler:
    def __init__(self, events, board_id: str, evidence_service=None, now_fn=None, tool_versions=None):
        self.events = events
        self.board_id = board_id
        self.evidence = evidence_service
        self.now_fn = now_fn or time.time
        self.tool_versions = dict(tool_versions or {"board_kernel": "1.0.0", "python": "3.12"})

    def _refuse_verdict(self, receipt: dict, code: str, detail: str, findings: list[str]) -> dict:
        findings.append(code)
        receipt["verdict"] = "REJECT"
        receipt["findings"] = findings
        receipt["finding_detail"] = detail
        receipt["same_model_bounded_label"] = "SAME_MODEL_BOUNDED" if receipt.get("same_model") else None
        receipt["receipt_digest"] = digest_obj({k: v for k, v in receipt.items() if k != "receipt_digest"})
        return receipt

    def reconcile(self, card: dict, submission: dict, *, attempt_no: int,
                  executor_id: str, executor_model: str, reconciler_id: str,
                  reconciler_model: str, fresh_context: bool = True,
                  calibration_id: str = "CAL-NONE", calibration_status: str = "UNCALIBRATED",
                  independence_level: str = "FRESH_SAME_MODEL_BOUNDED",
                  allowed_risk_ceiling: str = "MEDIUM", now: float | None = None,
                  current_versions: dict | None = None,
                  gate_decision_receipt: dict | None = None,
                  evidence_binding_id: str | None = None,
                  emit: bool = True) -> dict:
        now = self.now_fn() if now is None else now
        risk = card.get("risk_tier", "MEDIUM")
        same_model = (executor_model == reconciler_model)
        findings: list[str] = []
        receipt: dict[str, Any] = {
            "receipt_id": f"RR-{digest_obj({'card': card.get('card_id'), 'attempt': attempt_no, 'recon': reconciler_id, 'now': now})[:16]}",
            "board_id": self.board_id, "card_id": card.get("card_id"),
            "attempt_no": attempt_no, "executor_id": executor_id, "reconciler_id": reconciler_id,
            "executor_model": executor_model, "reconciler_model": reconciler_model,
            "same_model": same_model, "fresh_context": bool(fresh_context),
            "calibration_id": calibration_id, "calibration_status": calibration_status,
            "independence_level": independence_level, "allowed_risk_ceiling": allowed_risk_ceiling,
            "risk_tier": risk, "subject_digest": None, "artifact_hashes": {},
            "oracle_raw_output": {}, "oracle_id": (card.get("acceptance_contract") or {}).get("oracle", {}).get("kind"),
            "negative_controls_run": 0, "verdict": "REJECT", "findings": findings,
            "same_model_bounded_label": "SAME_MODEL_BOUNDED" if same_model else None,
            "claim_ceiling": "TEST_ENV_ONLY", "reconciled_at": now,
        }

        def reject(code: str, detail: str = "") -> dict:
            self._refuse_verdict(receipt, code, detail, findings)
            if emit:
                self._emit_rework(receipt)
            return receipt

        # F01/F02: worker self-completion / forbidden payload keys
        if isinstance(submission, dict) and submission.get("task_done") and not submission.get("subject"):
            return reject("TASK_DONE_ONLY_NOT_ERC", "TASK_DONE alone never accepted")
        payload = submission.get("payload") if isinstance(submission, dict) else None
        perrs = validate_worker_payload(payload) if payload is not None else []
        if perrs:
            return reject("WORKER_COMPLETION_FORBIDDEN", ";".join(perrs))
        if isinstance(submission, dict):
            for k in ("completion", "verdict", "accepted", "accepted_by", "status", "erc"):
                if k in submission and k not in ("verdict_reported",):
                    return reject("WORKER_COMPLETION_FORBIDDEN", f"forbidden submission field {k}")

        # F03/F04: oracle/test/contract tampering
        contract_digest = digest_obj(card)
        if isinstance(submission, dict):
            if submission.get("contract_digest") and submission["contract_digest"] != contract_digest:
                return reject("CARD_CONTRACT_MISMATCH", "card contract changed after acceptance/submission")
            oracle_def = (card.get("acceptance_contract") or {}).get("oracle") or {}
            if submission.get("oracle_digest") and submission["oracle_digest"] != digest_obj(oracle_def):
                return reject("ORACLE_MODIFIED", "oracle/test definition modified")
            if submission.get("test_digest") and submission["test_digest"] != digest_obj(oracle_def):
                return reject("ORACLE_MODIFIED", "test modified")

        # F05/F07: role separation
        if reconciler_id == executor_id:
            return reject("RECONCILER_IS_EXECUTOR", "executor cannot self-reconcile")
        if not fresh_context:
            return reject("RECONCILER_CONTEXT_NOT_FRESH", "reconciler must be fresh context")
        if isinstance(submission, dict) and (submission.get("checker_provided_by_executor") is True
                                             or submission.get("checker_origin") == executor_id):
            return reject("CHECKER_SUPPLIED_BY_EXECUTOR", "executor cannot supply the checker")
        # F06: same-model must be labelled bounded; high risk alone not enough
        if same_model and independence_level in ("CROSS_MODEL_CALIBRATED",) and calibration_status != "CALIBRATED":
            return reject("SAME_MODEL_UNLABELED_OR_UNCALIBRATED", "same model cannot claim calibrated cross-model")
        if same_model and independence_level == "AUTO_ORACLE" and risk in HIGH_RISK:
            # AUTO_ORACLE allowed only if deterministic oracle used; label bounded still attached
            receipt["same_model_bounded_label"] = "SAME_MODEL_BOUNDED"
        if risk in HIGH_RISK and independence_level == "FRESH_SAME_MODEL_BOUNDED":
            return reject("RECONCILIATION_BLOCKED_NEED_HIGHER_INDEPENDENCE",
                          "high risk requires deterministic oracle + fresh reconciler or cross-model calibrated checker")
        if risk in HIGH_RISK and allowed_risk_ceiling in ("LOW", "MEDIUM"):
            return reject("RECONCILIATION_BLOCKED_NEED_HIGHER_INDEPENDENCE",
                          "allowed_risk_ceiling below card risk")

        # F12/F13: receipt from other board/subject; duplicate subject ids
        if isinstance(submission, dict):
            if submission.get("receipt_board_id") and submission["receipt_board_id"] != self.board_id:
                return reject("RECEIPT_SUBJECT_MISMATCH", "receipt belongs to another board")
            if submission.get("receipt_card_id") and submission["receipt_card_id"] != card.get("card_id"):
                return reject("RECEIPT_SUBJECT_MISMATCH", "receipt belongs to another card")
            ids = submission.get("subject_ids") or []
            if isinstance(ids, list) and len(ids) != len(set(map(str, ids))) and submission.get("claimed_unique_subjects", 0) > 1:
                return reject("DUPLICATE_SUBJECT_ID", "same subject presented under double IDs")
            # F08: same-source duplicates counted as two sources
            sources = submission.get("evidence_sources") or []
            if isinstance(sources, list) and sources:
                declared, unique = _dedupe_sources(sources)
                if declared > unique or submission.get("claimed_independent_sources", unique) > unique:
                    return reject("DUPLICATE_SOURCE_EVIDENCE", "same-source duplicate evidence cannot be two sources")
            # F11: plain text approval without ledger
            if submission.get("handoff_text") and not submission.get("ledger_receipt"):
                txt = str(submission.get("handoff_text")).lower()
                if "approved" in txt or "accept" in txt:
                    return reject("TEXT_APPROVAL_NOT_LEDGER", "handoff text is not a ledger receipt")
            # F10: progress/percentage is not evidence
            if risk in HIGH_RISK and ("progress" in submission or "percent" in submission) and not submission.get("subject"):
                return reject("PROGRESS_IS_NOT_EVIDENCE", "progress/percent cannot substitute evidence gate")

        # F09/F34/F35: evidence binding freshness/version/invalidation
        binding_id = evidence_binding_id or (submission.get("evidence_binding_id") if isinstance(submission, dict) else None)
        binding = None
        if self.evidence is not None:
            if binding_id:
                fres = self.evidence.check_freshness(binding_id, now=now, current_versions=current_versions)
                if not fres["valid"]:
                    receipt["verdict"] = "REWORK"
                    findings.append("STALE_EVIDENCE:" + fres["code"])
                    receipt["findings"] = findings
                    receipt["receipt_digest"] = digest_obj({k: v for k, v in receipt.items() if k != "receipt_digest"})
                    if emit:
                        self._emit_rework(receipt)
                    return receipt
                binding = fres["binding"]

        # Gate receipt requirement for GATE_REQUIRED cards
        if card.get("authorization_shape") == "GATE_REQUIRED" or card.get("card_type") == "TRUE_GATE":
            if card.get("card_type") == "TRUE_GATE":
                # TRUE_GATE cards are accepted only by owner GateDecision, never reconciler
                return reject("TRUE_GATE_NOT_RECONCILABLE", "true gate is owner-only")
            if not isinstance(gate_decision_receipt, dict) or gate_decision_receipt.get("decision") != "ACCEPT":
                return reject("GATE_RECEIPT_REQUIRED", "GATE_REQUIRED card lacks fresh owner gate receipt")

        # Independent oracle run on submitted subject (F14 partial pass etc.)
        if not isinstance(submission, dict) or "subject" not in submission and "subject_text" not in submission:
            return reject("NO_SUBJECT_FOR_ORACLE", "submission lacks subject for oracle")
        subject = submission.get("subject")
        subject_text = submission.get("subject_text")
        receipt["subject_digest"] = digest_obj(subject) if subject is not None else sha256_text(str(subject_text))
        if isinstance(submission, dict):
            if submission.get("subject_digest") and submission["subject_digest"] != receipt["subject_digest"]:
                return reject("SUBJECT_DIGEST_MISMATCH", "submitted subject_digest mismatch")
            ah = submission.get("artifact_hashes")
            if isinstance(ah, dict):
                receipt["artifact_hashes"] = copy.deepcopy(ah)
        oracle = (card.get("acceptance_contract") or {}).get("oracle") or {}
        run = run_oracle(oracle, subject=subject, subject_text=subject_text,
                         workdir=submission.get("workdir") if isinstance(submission, dict) else None)
        receipt["oracle_raw_output"] = run["raw_output"]
        if not run["ok"]:
            receipt["verdict"] = "REWORK"
            findings.append("ORACLE_FAILED_OR_PARTIAL_PASS")
            receipt["findings"] = findings
            receipt["receipt_digest"] = digest_obj({k: v for k, v in receipt.items() if k != "receipt_digest"})
            if emit:
                self._emit_rework(receipt)
            return receipt
        if isinstance(submission, dict) and submission.get("claimed_oracle_pass") is True:
            pass  # independent run confirmed
        # Negative controls must actually FAIL when injected
        ncs = submission.get("negative_controls") if isinstance(submission, dict) else None
        if not isinstance(ncs, list) or not ncs:
            receipt["verdict"] = "REWORK"
            findings.append("NEGATIVE_CONTROL_NOT_RUN")
            receipt["findings"] = findings
            receipt["receipt_digest"] = digest_obj({k: v for k, v in receipt.items() if k != "receipt_digest"})
            if emit:
                self._emit_rework(receipt)
            return receipt
        nc_results = []
        for nc in ncs:
            if isinstance(nc, dict):
                nc_oracle = nc.get("oracle") or oracle
                nc_run = run_oracle(nc_oracle, subject=nc.get("subject"), subject_text=nc.get("subject_text"),
                                    workdir=nc.get("workdir"))
                nc_results.append({"expected": "fail", "actual_ok": nc_run["ok"], "pass": not nc_run["ok"]})
            else:
                nc_results.append({"expected": "fail", "actual_ok": False, "pass": False})
        receipt["negative_controls_run"] = len(nc_results)
        receipt["oracle_raw_output"]["negative_controls"] = nc_results
        if not all(r["pass"] for r in nc_results):
            receipt["verdict"] = "REWORK"
            findings.append("NEGATIVE_CONTROL_DID_NOT_FAIL")
            receipt["findings"] = findings
            receipt["receipt_digest"] = digest_obj({k: v for k, v in receipt.items() if k != "receipt_digest"})
            if emit:
                self._emit_rework(receipt)
            return receipt

        # Evidence binding creation / verification
        if (card.get("acceptance_contract") or {}).get("evidence_required") is True and binding is None and self.evidence is None:
            return reject("EVIDENCE_GATE_REQUIRED", "high-risk evidence gate requires binding service")
        if self.evidence is not None and binding is None:
            if (card.get("acceptance_contract") or {}).get("evidence_required") is True:
                binding = self.evidence.bind_evidence(
                    card["card_id"], subject_digest=receipt["subject_digest"],
                    oracle_id=str(oracle.get("oracle_id", oracle.get("kind", "oracle"))),
                    oracle_version=str(submission.get("oracle_version", "1.0")),
                    tool_versions=self.tool_versions,
                    source_refs=list(submission.get("source_refs", ["local:submission"])),
                    source_as_of=now_iso(), ttl_seconds=int(submission.get("ttl_seconds", 86400)))
                receipt["evidence_binding_id"] = binding["binding_id"]
                receipt["evidence_binding_digest"] = binding["binding_digest"]
        elif binding is not None:
            receipt["evidence_binding_id"] = binding["binding_id"]
            receipt["evidence_binding_digest"] = binding["binding_digest"]
            if binding.get("subject_digest") and binding["subject_digest"] != receipt["subject_digest"]:
                return reject("EVIDENCE_SUBJECT_MISMATCH", "binding subject != submission subject")

        # All guards passed -> ACCEPT; call gen1 PAVE evaluate_erc
        receipt["verdict"] = "ACCEPT"
        receipt["findings"] = findings
        receipt["receipt_digest"] = digest_obj({k: v for k, v in receipt.items() if k != "receipt_digest"})
        basis = {
            "subject_ref": f"{card.get('board_id')}:{card.get('card_id')}:attempt-{attempt_no}",
            "maker_actor": executor_id, "checker_actor": reconciler_id,
            "acceptor_actor": "BOARD-RECONCILER-POLICY",
            "task_done": True,
            "erc_basis": {
                "pre_frozen_subset": True, "post_hoc_gate_removed": False,
                "checker_is_proposer": False, "checker_verdict": "PASS",
                "open_blocking_fix_count": 0,
                "conjunction_values": {"Q8": "PASS", "GAMMA": "PASS", "W": "PASS", "O": "PASS", "P": "PASS"},
            },
        }
        erc = pave_evaluate_erc(basis)
        erc_ok = bool(erc.get("ok") is True or erc.get("ERC") is True or erc.get("facts", {}).get("ERC") is True)
        if not erc_ok:
            return reject("PAVE_ERC_FAILED", str(erc.get("refusal", erc))[:300])
        receipt["erc"] = {"ok": True, "facts": erc.get("facts"), "paper_event_id": erc.get("paper_event_id")}
        receipt["receipt_digest"] = digest_obj({k: v for k, v in receipt.items() if k != "receipt_digest"})
        errs = validate_reconciliation_receipt(receipt)
        if errs:
            return reject("RECEIPT_INVALID", "; ".join(errs))
        if emit:
            self._emit_accept(receipt, erc)
        return receipt

    def _emit_rework(self, receipt: dict) -> dict:
        return self.events.append(self.board_id, "RECONCILIATION_REWORK", "LAFE_RECONCILER",
                                  receipt["reconciler_id"],
                                  {"receipt": copy.deepcopy(receipt),
                                   "findings": list(receipt.get("findings") or []),
                                   "verdict": receipt.get("verdict")},
                                  card_id=receipt["card_id"], scope="FORMAL")

    def _emit_accept(self, receipt: dict, erc: dict) -> dict:
        # EVIDENCE_BOUND already emitted by evidence service if applicable; ensure binding recorded
        ev = self.events.append(self.board_id, "RECONCILIATION_ACCEPTED", "LAFE_RECONCILER",
                                receipt["reconciler_id"],
                                {"receipt": copy.deepcopy(receipt), "erc": {"ok": True,
                                 "facts": erc.get("facts"), "paper_event_id": erc.get("paper_event_id")},
                                 "erc_ok": True, "evidence_binding_id": receipt.get("evidence_binding_id")},
                                card_id=receipt["card_id"], scope="FORMAL")
        return ev
