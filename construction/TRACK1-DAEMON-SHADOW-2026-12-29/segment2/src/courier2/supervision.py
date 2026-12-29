from __future__ import annotations

import inspect
import json
import re
import subprocess
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable
from xml.sax.saxutils import escape, quoteattr

from .journal import Journal, WriterLock
from .util import (
    atomic_write_json,
    atomic_write_text,
    canonical_json,
    parse_utc,
    sha256_hex,
    sha256_prefixed,
    utc_now,
)


SCHEMA_WINSW = "TRACK1-S2-WINSW-XML/1"
SCHEMA_SCM_PROBE = "TRACK1-S2-SCM-PROBE/1"
SCHEMA_STARTUP = "TRACK1-S2-SUPERVISOR-STARTUP/1"
SCHEMA_HEARTBEAT_ALERT = "TRACK1-S2-L1-HEARTBEAT-ALERT/1"
SCHEMA_ARCHIVE = "TRACK1-S2-JOURNAL-ARCHIVE/1"
SCHEMA_ORCA_SELFCHECK = "TRACK1-S2-ORCA-SELFCHECK/1"
SCHEMA_ORCA_RECEIPT = "TRACK1-S2-ORCA-STARTUP-RECEIPT/1"

EXPECTED_STARTUP_SEQUENCE = [
    "acquire_single_instance_lock",
    "open_journal_writer",
    "mark_interrupted_indeterminate_to_L1_queue",
    "replay_and_reconcile_before_accepting_orders",
    "orca_selfcheck_pin_and_guide",
    "accept_orders",
]
EXPECTED_RECOVERY_DELAYS_MS = [5000, 15000, 30000]
EXPECTED_RESET_FAILURE_SECONDS = 86400
EXPECTED_STOP_TIMEOUT_SECONDS = 20
REQUIRED_WINSW_ENV = {
    "COURIER2_SINGLETON_LOCK": None,  # filled from config singleton.lock_file
    "COURIER2_TICKET_ID": None,       # filled from config ticket_id
    "COURIER2_SUPERVISION_CONFIG": "config/supervision.json",
}

EXPECTED_ORCA_VERBS = ("dispatch", "wait_events", "status", "reply", "deny_prompt", "stop")
WAIT_EVENTS_READ_ONLY_MAPPING = ("task-list", "worker-list", "inbox")
GUIDE_SHA_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
PIPE_NAME_RE = re.compile(r"^\\\\\.\\pipe\\orca-\d+-[0-9A-Za-z]{4}$")
SEGMENT_NAME_RE = re.compile(r"^[A-Za-z0-9._-]{1,120}$")


class CheckResult(dict):
    """JSON-serialisable structured result that is truthy only when ok is True."""

    def __bool__(self) -> bool:  # pragma: no cover - trivial
        return bool(self.get("ok"))


def _result(ok: bool, *, errors: list[str] | None = None,
            checks: dict[str, Any] | None = None, **extra: Any) -> CheckResult:
    out = CheckResult(
        ok=bool(ok),
        errors=list(errors or []),
        checks=dict(checks or {}),
    )
    out.update(extra)
    return out


def _normalize_time_ms(value: Any) -> str:
    return f"{int(value)}sec"


def _config_path(config: Any, dotted: str) -> Any:
    cur = config
    for part in dotted.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return None
        cur = cur[part]
    return cur


# ---------------------------------------------------------------------------
# WinSW service shape (NSSM forbidden)
# ---------------------------------------------------------------------------

def build_winsw_xml(config: dict[str, Any]) -> str:
    """Build deterministic WinSW v2/v3 XML from config/supervision.json.

    WinSW is the chosen wrapper. NSSM is explicitly forbidden and never emitted.
    """
    if not isinstance(config, dict):
        raise ValueError("SUPERVISION_CONFIG_NOT_OBJECT")
    if config.get("service_wrapper_choice") != "WINSW":
        raise ValueError("WINSW_WRAPPER_REQUIRED")
    if config.get("nssm_forbidden") is not True:
        raise ValueError("NSSM_MUST_BE_FORBIDDEN")
    svc = config.get("service")
    if not isinstance(svc, dict):
        raise ValueError("SERVICE_SECTION_REQUIRED")
    required = (
        "id", "display_name", "description", "start_mode", "executable",
        "arguments", "working_directory", "stop_timeout_seconds",
        "recovery_actions", "reset_failure_time_seconds",
    )
    for key in required:
        if key not in svc:
            raise ValueError(f"MISSING_SERVICE_FIELD:{key}")
    if not isinstance(svc["recovery_actions"], list):
        raise ValueError("RECOVERY_ACTIONS_MUST_BE_LIST")
    singleton = config.get("singleton")
    if not isinstance(singleton, dict) or not singleton.get("lock_file"):
        raise ValueError("SINGLETON_LOCK_FILE_REQUIRED")
    ticket_id = config.get("ticket_id") or ""
    if not ticket_id:
        raise ValueError("TICKET_ID_REQUIRED")

    lines: list[str] = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        "<service>",
        f"  <id>{escape(str(svc['id']))}</id>",
        f"  <name>{escape(str(svc['display_name']))}</name>",
        f"  <description>{escape(str(svc['description']))}</description>",
        f"  <executable>{escape(str(svc['executable']))}</executable>",
        f"  <arguments>{escape(str(svc['arguments']))}</arguments>",
        f"  <workingdirectory>{escape(str(svc['working_directory']))}</workingdirectory>",
        f"  <startmode>{escape(str(svc['start_mode']))}</startmode>",
        f"  <stoptimeout>{_normalize_time_ms(svc['stop_timeout_seconds'])}</stoptimeout>",
    ]
    for action in svc["recovery_actions"]:
        if not isinstance(action, dict):
            raise ValueError("RECOVERY_ACTION_NOT_OBJECT")
        act = str(action.get("action", ""))
        delay_ms = action.get("delay_ms")
        if not isinstance(delay_ms, int) or isinstance(delay_ms, bool):
            raise ValueError("RECOVERY_DELAY_MUST_BE_INT_MS")
        lines.append(
            "  <onfailure action=%s delay=%s/>"
            % (quoteattr(act), quoteattr(f"{delay_ms // 1000}sec"))
        )
    lines.append(
        f"  <resetfailure>{_normalize_time_ms(svc['reset_failure_time_seconds'])}</resetfailure>"
    )
    log_mode = svc.get("log_mode", "roll-by-size")
    lines.append(f"  <log mode={quoteattr(str(log_mode))}>")
    lines.append(f"    <sizeThreshold>{escape(str(svc.get('log_size_threshold', '10485760')))}</sizeThreshold>")
    lines.append(f"    <keepFiles>{escape(str(svc.get('log_keep_files', 5)))}</keepFiles>")
    lines.append("  </log>")
    env = {
        "COURIER2_TICKET_ID": str(ticket_id),
        "COURIER2_SINGLETON_LOCK": str(singleton["lock_file"]),
        "COURIER2_SUPERVISION_CONFIG": "config/supervision.json",
        "PYTHONPATH": str(
            svc.get("pythonpath")
            or str(Path(str(svc["working_directory"])) / "src")
        ),
    }
    for name in sorted(env):
        lines.append(f"  <env name={quoteattr(name)} value={quoteattr(env[name])}/>")
    lines.append("</service>")
    return "\n".join(lines) + "\n"


def validate_recovery_config(config: dict[str, Any]) -> CheckResult:
    """Mechanically verify recovery actions, reset window and non-crash recovery."""
    checks: dict[str, Any] = {}
    errors: list[str] = []
    if not isinstance(config, dict):
        return _result(False, errors=["CONFIG_NOT_OBJECT"], checks={"config_object": False})
    svc = config.get("service")
    if not isinstance(svc, dict):
        return _result(False, errors=["SERVICE_SECTION_MISSING"], checks={"service_section": False})

    checks["wrapper_winsw"] = config.get("service_wrapper_choice") == "WINSW"
    checks["nssm_forbidden"] = config.get("nssm_forbidden") is True
    checks["start_mode_automatic"] = svc.get("start_mode") == "Automatic"
    checks["stop_timeout_20_seconds"] = svc.get("stop_timeout_seconds") == EXPECTED_STOP_TIMEOUT_SECONDS

    actions = svc.get("recovery_actions")
    actions_valid = isinstance(actions, list)
    delays: list[int] = []
    if actions_valid:
        for act in actions:
            if (
                not isinstance(act, dict)
                or act.get("action") != "restart"
                or not isinstance(act.get("delay_ms"), int)
                or isinstance(act.get("delay_ms"), bool)
            ):
                actions_valid = False
                break
            delays.append(int(act["delay_ms"]))
    checks["recovery_actions_well_formed"] = actions_valid
    checks["restart_delays_5_15_30_seconds"] = actions_valid and delays == EXPECTED_RECOVERY_DELAYS_MS
    checks["reset_failure_86400_seconds"] = (
        svc.get("reset_failure_time_seconds") == EXPECTED_RESET_FAILURE_SECONDS
    )
    checks["recovery_action_on_non_crash_failure"] = (
        svc.get("recovery_action_on_non_crash_failure") is True
    )

    for name, ok in checks.items():
        if not ok:
            errors.append(f"RECOVERY_CHECK_FAILED:{name}")
    return _result(
        all(checks.values()),
        errors=errors,
        checks=checks,
        delays_ms=delays,
        reset_failure_time_seconds=svc.get("reset_failure_time_seconds"),
        recovery_action_on_non_crash_failure=svc.get(
            "recovery_action_on_non_crash_failure"
        ),
    )


def validate_startup_sequence(config: dict[str, Any]) -> CheckResult:
    checks: dict[str, Any] = {}
    errors: list[str] = []
    singleton = _config_path(config, "singleton")
    seq = singleton.get("startup_sequence") if isinstance(singleton, dict) else None
    lock_file = singleton.get("lock_file") if isinstance(singleton, dict) else None
    checks["startup_sequence_is_list"] = isinstance(seq, list)
    seq_list = list(seq) if isinstance(seq, list) else []
    checks["startup_sequence_exact"] = seq_list == EXPECTED_STARTUP_SEQUENCE
    checks["singleton_lock_path_present"] = isinstance(lock_file, str) and bool(lock_file.strip())
    checks["lock_acquired_first"] = bool(seq_list) and seq_list[0] == "acquire_single_instance_lock"
    checks["accept_orders_last"] = bool(seq_list) and seq_list[-1] == "accept_orders"
    try:
        i_mark = seq_list.index("mark_interrupted_indeterminate_to_L1_queue")
        i_recon = seq_list.index("replay_and_reconcile_before_accepting_orders")
        i_self = seq_list.index("orca_selfcheck_pin_and_guide")
        i_accept = seq_list.index("accept_orders")
        checks["indeterminate_before_reconcile"] = i_mark < i_recon
        checks["reconcile_before_selfcheck"] = i_recon < i_self
        checks["selfcheck_before_accept"] = i_self < i_accept
    except ValueError:
        checks["indeterminate_before_reconcile"] = False
        checks["reconcile_before_selfcheck"] = False
        checks["selfcheck_before_accept"] = False
    for name, ok in checks.items():
        if not ok:
            errors.append(f"STARTUP_SEQUENCE_CHECK_FAILED:{name}")
    return _result(all(checks.values()), errors=errors, checks=checks)


def validate_winsw_xml(xml_text: str, config: dict[str, Any]) -> CheckResult:
    """Mechanically validate WinSW XML against supervision config.

    Checks: parseable XML, service id/exe/args/workdir/startmode/stoptimeout,
    every recovery action and reset window, roll-by-size log config, singleton
    and environment parameters, and that NSSM is absent.
    """
    checks: dict[str, Any] = {}
    errors: list[str] = []
    if not isinstance(xml_text, str) or not xml_text.strip():
        return _result(False, errors=["XML_EMPTY"], checks={"xml_non_empty": False})
    if not isinstance(config, dict):
        return _result(False, errors=["CONFIG_NOT_OBJECT"], checks={"config_object": False})

    raw_lower = xml_text.lower()
    checks["wrapper_is_winsw"] = config.get("service_wrapper_choice") == "WINSW"
    checks["nssm_forbidden_in_config"] = config.get("nssm_forbidden") is True
    checks["no_nssm_in_xml"] = "nssm" not in raw_lower

    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        checks["xml_parse"] = False
        errors.append(f"XML_PARSE_ERROR:{exc}")
        for name, ok in checks.items():
            if not ok:
                errors.append(f"WINSW_CHECK_FAILED:{name}")
        return _result(False, errors=errors, checks=checks)
    checks["xml_parse"] = True
    checks["root_is_service"] = root.tag == "service"

    def _text(tag: str) -> str | None:
        node = root.find(tag)
        if node is None or node.text is None:
            return None
        return node.text.strip()

    svc = config.get("service") if isinstance(config.get("service"), dict) else {}
    singleton = config.get("singleton") if isinstance(config.get("singleton"), dict) else {}

    checks["service_id"] = _text("id") == svc.get("id")
    checks["display_name"] = _text("name") == svc.get("display_name")
    checks["description"] = _text("description") == svc.get("description")
    checks["executable"] = _text("executable") == svc.get("executable")
    checks["arguments"] = _text("arguments") == svc.get("arguments")
    checks["working_directory"] = _text("workingdirectory") == svc.get("working_directory")
    checks["no_unresolved_placeholders"] = not any(
        token in str(value)
        for value in (
            svc.get("executable"), svc.get("arguments"), svc.get("working_directory")
        )
        for token in ("<segment2>", "<", ">")
    )
    checks["start_mode_automatic"] = _text("startmode") == "Automatic" and svc.get(
        "start_mode"
    ) == "Automatic"
    timeout = svc.get("stop_timeout_seconds")
    checks["stop_timeout_20sec"] = (
        isinstance(timeout, int)
        and not isinstance(timeout, bool)
        and _text("stoptimeout") == f"{timeout}sec"
        and timeout == EXPECTED_STOP_TIMEOUT_SECONDS
    )

    # Recovery actions: exact match on action + delay for every configured entry.
    xml_actions: list[dict[str, Any]] = []
    for node in root.findall("onfailure"):
        xml_actions.append({
            "action": (node.attrib.get("action") or "").strip(),
            "delay": (node.attrib.get("delay") or "").strip(),
        })
    configured = svc.get("recovery_actions") if isinstance(svc.get("recovery_actions"), list) else []
    expected_actions = []
    actions_valid = True
    for act in configured:
        if (
            not isinstance(act, dict)
            or not isinstance(act.get("delay_ms"), int)
            or isinstance(act.get("delay_ms"), bool)
        ):
            actions_valid = False
            break
        expected_actions.append({
            "action": str(act.get("action", "")),
            "delay": f"{int(act['delay_ms']) // 1000}sec",
        })
    checks["recovery_actions_match_all"] = bool(actions_valid and xml_actions == expected_actions)
    checks["recovery_delays_are_5_15_30_seconds"] = [
        a["delay"] for a in xml_actions
    ] == ["5sec", "15sec", "30sec"]
    checks["recovery_actions_all_restart"] = bool(xml_actions) and all(
        a["action"] == "restart" for a in xml_actions
    )

    reset = svc.get("reset_failure_time_seconds")
    checks["reset_failure_86400sec"] = (
        isinstance(reset, int)
        and not isinstance(reset, bool)
        and _text("resetfailure") == f"{reset}sec"
        and reset == EXPECTED_RESET_FAILURE_SECONDS
    )

    log_node = root.find("log")
    checks["log_roll_by_size"] = (
        log_node is not None
        and log_node.attrib.get("mode") == "roll-by-size"
        and svc.get("log_mode", "roll-by-size") == "roll-by-size"
    )
    size_node = log_node.find("sizeThreshold") if log_node is not None else None
    keep_node = log_node.find("keepFiles") if log_node is not None else None
    checks["log_size_threshold"] = (
        size_node is not None
        and (size_node.text or "").strip() == str(svc.get("log_size_threshold"))
    )
    checks["log_keep_files"] = (
        keep_node is not None
        and (keep_node.text or "").strip() == str(svc.get("log_keep_files"))
    )

    env_map: dict[str, str] = {}
    for node in root.findall("env"):
        name = node.attrib.get("name")
        if name:
            env_map[name] = node.attrib.get("value", "")
    required_env = {
        "COURIER2_TICKET_ID": str(config.get("ticket_id") or ""),
        "COURIER2_SINGLETON_LOCK": str(singleton.get("lock_file") or ""),
        "COURIER2_SUPERVISION_CONFIG": "config/supervision.json",
    }
    checks["env_parameters_present"] = bool(env_map) and all(
        k in env_map for k in required_env
    )
    checks["env_pythonpath_present"] = (
        "PYTHONPATH" in env_map
        and env_map.get("PYTHONPATH", "").strip().endswith("src")
    )
    checks["env_singleton_lock_matches_config"] = bool(
        required_env["COURIER2_SINGLETON_LOCK"]
        and env_map.get("COURIER2_SINGLETON_LOCK") == required_env["COURIER2_SINGLETON_LOCK"]
    )
    checks["env_ticket_id_matches_config"] = bool(
        required_env["COURIER2_TICKET_ID"]
        and env_map.get("COURIER2_TICKET_ID") == required_env["COURIER2_TICKET_ID"]
    )
    checks["non_crash_failure_recovery"] = (
        svc.get("recovery_action_on_non_crash_failure") is True
    )

    for name, ok in checks.items():
        if not ok:
            errors.append(f"WINSW_CHECK_FAILED:{name}")
    return _result(
        all(checks.values()),
        errors=errors,
        checks=checks,
        service_id=svc.get("id"),
        xml_digest=sha256_prefixed(xml_text),
        recovery_actions=xml_actions,
    )


def probe_scm_shape(service_id: str, sc_exe: str = "sc.exe") -> dict[str, Any]:
    """Probe Windows SCM registration shape without ever claiming success falsely.

    Calls only `sc.exe query <service_id>`. If the tool is missing, access is
    denied, or the service does not exist, returns registered=false with
    reason ACCESS_DENIED_OR_NOT_REGISTERED and owner_action_required=true.
    This function never registers, starts, stops or modifies a service.
    """
    base: dict[str, Any] = {
        "schema": SCHEMA_SCM_PROBE,
        "service_id": service_id,
        "sc_exe": sc_exe,
        "probe_command": [sc_exe, "query", str(service_id)],
        "registered": False,
        "reason": "ACCESS_DENIED_OR_NOT_REGISTERED",
        "owner_action_required": True,
        "mutation_performed": False,
        "probed_at": utc_now(),
    }
    if not isinstance(service_id, str) or not service_id.strip():
        base["detail"] = "INVALID_SERVICE_ID"
        return base
    try:
        proc = subprocess.run(
            [sc_exe, "query", service_id],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except Exception as exc:
        base["detail"] = f"SC_PROBE_ERROR:{type(exc).__name__}"
        base["exit_code"] = None
        return base

    stdout = proc.stdout or ""
    stderr = proc.stderr or ""
    combined = (stdout + "\n" + stderr).strip()
    base["exit_code"] = int(proc.returncode)
    base["output_digest"] = sha256_prefixed(stdout + "\n" + stderr)
    base["output_excerpt"] = combined[:500]
    upper = combined.upper()
    if proc.returncode == 0 and "SERVICE_NAME" in upper and "STATE" in upper:
        match = re.search(r"STATE\s*:\s*\d+\s+([A-Z_]+)", combined, re.IGNORECASE)
        base["registered"] = True
        base["reason"] = "REGISTERED"
        base["owner_action_required"] = False
        base["state"] = match.group(1).upper() if match else "UNKNOWN"
        return base
    if "ACCESS IS DENIED" in upper or "5:" in upper[:80]:
        base["detail"] = "ACCESS_DENIED"
    elif "1060" in combined:
        base["detail"] = "SERVICE_DOES_NOT_EXIST"
    else:
        base["detail"] = "SC_QUERY_NONZERO_OR_UNRECOGNIZED_OUTPUT"
    return base


def service_shape_selftest(config: dict[str, Any]) -> CheckResult:
    """Validate WinSW XML + recovery + startup sequence shape only.

    Does not register anything and never claims SCM registration.
    """
    checks: dict[str, Any] = {}
    errors: list[str] = []
    try:
        xml_text = build_winsw_xml(config)
    except Exception as exc:
        return _result(
            False,
            errors=[f"BUILD_WINSW_XML_FAILED:{exc}"],
            checks={"build_xml": False},
            registered_claim=False,
        )
    validation = validate_winsw_xml(xml_text, config)
    recovery = validate_recovery_config(config)
    startup = validate_startup_sequence(config)
    checks["xml_validation_ok"] = bool(validation.get("ok"))
    checks["recovery_config_ok"] = bool(recovery.get("ok"))
    checks["startup_sequence_ok"] = bool(startup.get("ok"))
    checks["wrapper_winsw"] = config.get("service_wrapper_choice") == "WINSW"
    checks["nssm_absent"] = "nssm" not in xml_text.lower()
    for name, ok in checks.items():
        if not ok:
            errors.append(f"SHAPE_SELFTEST_FAILED:{name}")
    errors.extend(str(e) for e in validation.get("errors", []))
    errors.extend(str(e) for e in recovery.get("errors", []))
    errors.extend(str(e) for e in startup.get("errors", []))
    return _result(
        all(checks.values()),
        errors=errors,
        checks=checks,
        wrapper="WINSW",
        nssm_used=False,
        service_id=_config_path(config, "service.id"),
        xml_digest=sha256_prefixed(xml_text),
        validation=validation,
        recovery=recovery,
        startup_sequence=startup,
        registered_claim=False,
        scm_probe_required_for_registration=True,
    )


# ---------------------------------------------------------------------------
# Singleton lock + startup replay reconciliation before accepting orders
# ---------------------------------------------------------------------------

def _call_with_optional_arg(fn: Callable[..., Any], arg: Any) -> Any:
    """Call fn(arg) if it accepts one positional argument, else fn()."""
    try:
        sig = inspect.signature(fn)
    except (TypeError, ValueError):
        return fn(arg)
    positional: list[inspect.Parameter] = []
    has_varargs = False
    for param in sig.parameters.values():
        if param.kind in (inspect.Parameter.POSITIONAL_ONLY,
                          inspect.Parameter.POSITIONAL_OR_KEYWORD):
            positional.append(param)
        elif param.kind == inspect.Parameter.VAR_POSITIONAL:
            has_varargs = True
    if has_varargs or positional:
        return fn(arg)
    return fn()


def _structured_ok(result: Any, *, require_dict: bool = False) -> bool:
    if isinstance(result, dict):
        if result.get("accepted") is False or result.get("ok") is False:
            return False
        return result.get("accepted") is True or result.get("ok") is True
    if result is True and not require_dict:
        return True
    return False


class SupervisorStartup:
    """Fail-closed startup coordinator for the courier daemon.

    Order: acquire singleton lock -> open journal writer -> mark interrupted
    indeterminate to L1 queue -> replay/reconcile (accepted/ok true) ->
    selfcheck -> accept_orders=true. Any failure leaves accept_orders false
    and releases the lock. submit_order/accept_order are rejected until the
    full sequence completes.
    """

    def __init__(
        self,
        journal_factory: Callable[[], Any] | Any,
        lock_path: Path | str,
        reconcile_fn: Callable[..., Any],
        selfcheck_fn: Callable[..., Any] | None = None,
        *,
        source: str = "daemon",
        selfcheck_step_name: str = "orca_selfcheck_pin_and_guide",
    ):
        self.journal_factory = journal_factory
        self.lock_path = Path(lock_path)
        self.reconcile_fn = reconcile_fn
        self.selfcheck_fn = selfcheck_fn
        self.source = source
        self.selfcheck_step_name = selfcheck_step_name
        self.accept_orders = False
        self._lock: WriterLock | None = None
        self._journal: Any | None = None
        self._owns_journal = False
        self._receipt: dict[str, Any] | None = None
        self._steps: list[str] = []

    @property
    def can_accept_orders(self) -> bool:
        return bool(self.accept_orders)

    @property
    def startup_receipt(self) -> dict[str, Any] | None:
        return self._receipt

    @property
    def journal(self) -> Any | None:
        return self._journal

    def _default_selfcheck(self, journal: Any) -> dict[str, Any]:
        snap = journal.replay()
        chain_ok = bool(snap.get("chain_ok"))
        inflight = list(snap.get("inflight") or [])
        ok = chain_ok and not inflight
        return {
            "ok": ok,
            "chain_ok": chain_ok,
            "inflight": inflight,
            "seq_count": snap.get("seq_count"),
            "reason": "JOURNAL_CHAIN_OK_NO_INFLIGHT" if ok else "JOURNAL_SELFCHECK_FAILED",
        }

    def _append_startup_event(self, journal: Any, payload: dict[str, Any]) -> str | None:
        append = getattr(journal, "append_event", None)
        if not callable(append):
            return None
        try:
            ev = append(
                "SUPERVISION_STARTUP",
                payload,
                state="STARTUP_ACCEPTED",
                source=self.source,
            )
        except TypeError:
            ev = append("SUPERVISION_STARTUP", payload)
        if isinstance(ev, dict):
            return ev.get("event_id")
        return None

    def _cleanup(self, *, close_journal: bool) -> None:
        journal, self._journal = self._journal, None
        if close_journal and journal is not None and self._owns_journal:
            close = getattr(journal, "close", None)
            if callable(close):
                try:
                    close()
                except Exception:
                    pass
        lock, self._lock = self._lock, None
        if lock is not None:
            try:
                lock.release()
            except Exception:
                pass

    def startup(self) -> dict[str, Any]:
        if self.accept_orders and self._receipt is not None:
            receipt = dict(self._receipt)
            receipt["idempotent_replay"] = True
            return receipt

        self._steps = []
        base: dict[str, Any] = {
            "schema": SCHEMA_STARTUP,
            "ok": False,
            "accepted": False,
            "accept_orders": False,
            "steps": self._steps,
            "failed_step": None,
            "reason": None,
            "marked_indeterminate_count": 0,
            "reconcile_result": None,
            "selfcheck_result": None,
            "journal_event_id": None,
            "singleton_lock_held": False,
            "singleton_lock_path": str(self.lock_path),
            "ts_utc": utc_now(),
        }

        def fail(step: str, reason: str, **extra: Any) -> dict[str, Any]:
            base["failed_step"] = step
            base["reason"] = reason
            base["ok"] = False
            base["accepted"] = False
            base["accept_orders"] = False
            base.update(extra)
            self.accept_orders = False
            self._cleanup(close_journal=True)
            base["singleton_lock_held"] = False
            self._receipt = dict(base)
            return dict(base)

        # 1. singleton lock (same-process and cross-process contention rejected)
        lock = WriterLock(self.lock_path)
        try:
            lock.acquire()
        except Exception as exc:
            base["failed_step"] = "acquire_single_instance_lock"
            base["reason"] = "SINGLETON_LOCK_HELD"
            base["error"] = f"{type(exc).__name__}: {exc}"
            base["owner_action_required"] = False
            self._receipt = dict(base)
            return dict(base)
        self._lock = lock
        base["singleton_lock_held"] = True
        self._steps.append("acquire_single_instance_lock")

        # 2. open journal writer
        try:
            if callable(self.journal_factory):
                journal = self.journal_factory()
                self._owns_journal = True
            else:
                journal = self.journal_factory
                self._owns_journal = False
            if journal is None:
                raise RuntimeError("journal_factory returned None")
        except Exception as exc:
            return fail(
                "open_journal_writer",
                "JOURNAL_OPEN_FAILED",
                error=f"{type(exc).__name__}: {exc}",
            )
        self._journal = journal
        self._steps.append("open_journal_writer")

        # 3. mark interrupted indeterminate -> L1 isolated queue
        try:
            marker = getattr(journal, "mark_interrupted_indeterminate", None)
            if not callable(marker):
                raise RuntimeError("journal lacks mark_interrupted_indeterminate")
            marked = marker()
            if not isinstance(marked, list):
                raise RuntimeError("mark_interrupted_indeterminate must return list")
        except Exception as exc:
            return fail(
                "mark_interrupted_indeterminate_to_L1_queue",
                "MARK_INDETERMINATE_FAILED",
                error=f"{type(exc).__name__}: {exc}",
            )
        base["marked_indeterminate_count"] = len(marked)
        self._steps.append("mark_interrupted_indeterminate_to_L1_queue")

        # 4. replay + reconcile; orders remain rejected until this returns accepted/ok.
        try:
            reconcile_result = _call_with_optional_arg(self.reconcile_fn, journal)
        except Exception as exc:
            return fail(
                "replay_and_reconcile_before_accepting_orders",
                "RECONCILE_EXCEPTION",
                error=f"{type(exc).__name__}: {exc}",
            )
        base["reconcile_result"] = reconcile_result if isinstance(reconcile_result, dict) else {
            "value": reconcile_result
        }
        if not _structured_ok(reconcile_result, require_dict=True):
            return fail(
                "replay_and_reconcile_before_accepting_orders",
                "RECONCILE_NOT_ACCEPTED",
                reconcile_result=base["reconcile_result"],
            )
        self._steps.append("replay_and_reconcile_before_accepting_orders")

        # 5. selfcheck (Orca pin/guide/flags/pipe or injectable check)
        try:
            if self.selfcheck_fn is None:
                selfcheck_result = self._default_selfcheck(journal)
            else:
                selfcheck_result = _call_with_optional_arg(self.selfcheck_fn, journal)
        except Exception as exc:
            return fail(
                self.selfcheck_step_name,
                "SELFCHECK_EXCEPTION",
                error=f"{type(exc).__name__}: {exc}",
            )
        base["selfcheck_result"] = selfcheck_result if isinstance(selfcheck_result, dict) else {
            "value": selfcheck_result
        }
        if not _structured_ok(selfcheck_result, require_dict=False):
            return fail(
                self.selfcheck_step_name,
                "SELFCHECK_FAILED",
                selfcheck_result=base["selfcheck_result"],
            )
        self._steps.append(self.selfcheck_step_name)

        # 6. append startup receipt event then accept orders.
        try:
            payload = {
                "steps": list(self._steps),
                "accept_orders": True,
                "singleton_lock_held": True,
                "marked_indeterminate_count": base["marked_indeterminate_count"],
                "reconcile_accepted": True,
                "selfcheck_ok": True,
            }
            event_id = self._append_startup_event(journal, payload)
        except Exception as exc:
            return fail(
                "accept_orders",
                "STARTUP_EVENT_APPEND_FAILED",
                error=f"{type(exc).__name__}: {exc}",
            )
        base["journal_event_id"] = event_id
        self._steps.append("accept_orders")
        self.accept_orders = True
        base["ok"] = True
        base["accepted"] = True
        base["accept_orders"] = True
        self._receipt = dict(base)
        return dict(base)

    def submit_order(self, order: Any = None) -> dict[str, Any]:
        if not self.accept_orders:
            return {
                "ok": False,
                "accepted": False,
                "order_accepted": False,
                "reason": "STARTUP_RECONCILE_NOT_COMPLETE",
                "accept_orders": False,
            }
        return {
            "ok": True,
            "accepted": True,
            "order_accepted": True,
            "reason": "ACCEPTED_BY_SUPERVISOR",
            "accept_orders": True,
            "order": order,
        }

    # Alias used by callers that name the intake path accept_order.
    def accept_order(self, order: Any = None) -> dict[str, Any]:
        return self.submit_order(order)

    def shutdown(self) -> dict[str, Any]:
        self.accept_orders = False
        self._cleanup(close_journal=True)
        return {
            "ok": True,
            "accept_orders": False,
            "singleton_lock_held": False,
            "ts_utc": utc_now(),
        }

    def __enter__(self) -> "SupervisorStartup":
        self.startup()
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.shutdown()


# ---------------------------------------------------------------------------
# L1-side heartbeat freshness judgment / alert
# ---------------------------------------------------------------------------

def _normalize_now(now: Any) -> datetime:
    if now is None:
        return datetime.now(timezone.utc)
    if isinstance(now, datetime):
        return now.replace(tzinfo=timezone.utc) if now.tzinfo is None else now.astimezone(timezone.utc)
    if isinstance(now, (int, float)) and not isinstance(now, bool):
        return datetime.fromtimestamp(float(now), tz=timezone.utc)
    if isinstance(now, str):
        dt = parse_utc(now)
        if dt is not None:
            return dt
    raise ValueError("NOW_MUST_BE_DATETIME_OR_ISO_OR_EPOCH")


def _call_notify(notify_fn: Callable[..., Any] | None, payload: dict[str, Any]) -> tuple[bool, str | None]:
    if notify_fn is None:
        return False, "NO_NOTIFY_FN"
    if not callable(notify_fn):
        return False, "NOTIFY_FN_NOT_CALLABLE"
    try:
        try:
            sig = inspect.signature(notify_fn)
            pos = [
                p for p in sig.parameters.values()
                if p.kind in (inspect.Parameter.POSITIONAL_ONLY,
                              inspect.Parameter.POSITIONAL_OR_KEYWORD)
            ]
            has_varargs = any(
                p.kind == inspect.Parameter.VAR_POSITIONAL
                for p in sig.parameters.values()
            )
            if pos or has_varargs:
                notify_fn(payload)
            else:
                notify_fn()
        except (TypeError, ValueError):
            notify_fn(payload)
        return True, None
    except Exception as exc:
        return False, f"NOTIFY_ERROR:{type(exc).__name__}"


def evaluate_l1_heartbeat(
    heartbeat_path: Path | str,
    now: Any,
    stale_after_seconds: float | int,
    notify_fn: Callable[..., Any] | None,
) -> dict[str, Any]:
    """L1-side heartbeat liveness judgment.

    Only the L1 side reads the heartbeat file and decides crash/asleep. Missing,
    malformed, incomplete or stale heartbeats always alert regardless of any
    daemon self-report, loopback status or channel_connected claim.
    """
    path = Path(heartbeat_path)
    now_dt = _normalize_now(now)
    threshold = float(stale_after_seconds)
    if threshold <= 0:
        raise ValueError("STALE_AFTER_SECONDS_MUST_BE_POSITIVE")

    result: dict[str, Any] = {
        "schema": SCHEMA_HEARTBEAT_ALERT,
        "ok": False,
        "alert_required": False,
        "state": None,
        "reason": None,
        "heartbeat_path": str(path),
        "age_seconds": None,
        "stale_after_seconds": threshold,
        "heartbeat_ts": None,
        "observed_daemon_state": None,
        "observed_pid": None,
        "alert": None,
        "notified": False,
        "notify_error": None,
        "detected_by": "L1_SIDE",
        "daemon_self_report_trusted": False,
        "loopback_trusted": False,
        "self_certification_accepted": False,
        "ts_utc": utc_now(),
    }

    def alert(reason: str, detail: str | None = None) -> dict[str, Any]:
        result["alert_required"] = True
        result["ok"] = False
        result["state"] = "DAEMON_CRASHED_OR_HOST_ASLEEP"
        result["reason"] = reason
        if detail is not None:
            result["detail"] = detail
        alert_payload = {
            "schema": SCHEMA_HEARTBEAT_ALERT,
            "alert": "L1_HEARTBEAT_STALE_OR_MISSING",
            "state": "DAEMON_CRASHED_OR_HOST_ASLEEP",
            "reason": reason,
            "heartbeat_path": str(path),
            "age_seconds": result["age_seconds"],
            "stale_after_seconds": threshold,
            "detected_by": "L1_SIDE",
            "daemon_self_report_trusted": False,
            "loopback_trusted": False,
            "ts_utc": utc_now(),
        }
        result["alert"] = alert_payload
        notified, notify_error = _call_notify(notify_fn, alert_payload)
        result["notified"] = notified
        result["notify_error"] = notify_error
        return result

    if not path.exists():
        return alert("HEARTBEAT_MISSING")
    try:
        raw = path.read_text(encoding="utf-8")
        data = json.loads(raw)
    except FileNotFoundError:
        return alert("HEARTBEAT_MISSING")
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        return alert("HEARTBEAT_MALFORMED_JSON", type(exc).__name__)
    except OSError as exc:
        return alert("HEARTBEAT_READ_ERROR", type(exc).__name__)
    if not isinstance(data, dict):
        return alert("HEARTBEAT_NOT_OBJECT")

    missing: list[str] = []
    pid = data.get("pid")
    if not isinstance(pid, int) or isinstance(pid, bool) or pid <= 0:
        missing.append("pid")
    hb_state = data.get("state")
    if not isinstance(hb_state, str) or not hb_state.strip():
        missing.append("state")
    ts_raw = data.get("ts_utc", data.get("last_heartbeat_ts"))
    hb_ts = parse_utc(ts_raw) if isinstance(ts_raw, str) else None
    if hb_ts is None:
        missing.append("ts_utc")
    if missing:
        return alert("HEARTBEAT_MISSING_REQUIRED_FIELDS", ",".join(missing))

    result["observed_daemon_state"] = str(hb_state).strip()
    result["observed_pid"] = pid
    result["heartbeat_ts"] = hb_ts.isoformat().replace("+00:00", "Z")
    age = (now_dt - hb_ts).total_seconds()
    result["age_seconds"] = round(age, 6)

    # Deliberately ignore alive/loopback_ok/channel_connected self-reports.
    if age > threshold:
        return alert("HEARTBEAT_STALE")

    result["ok"] = True
    result["alert_required"] = False
    result["state"] = "HEARTBEAT_FRESH"
    result["reason"] = "HEARTBEAT_FRESH_L1_VERIFIED"
    return result


# ---------------------------------------------------------------------------
# Journal retention: archive only, never delete/update (digest chain)
# ---------------------------------------------------------------------------

def _archive_events_text(rows: list[dict[str, Any]]) -> str:
    return "".join(canonical_json(row) + "\n" for row in rows)


def _verify_archived_rows(rows: list[dict[str, Any]]) -> tuple[bool, list[str]]:
    errors: list[str] = []
    prev = "GENESIS"
    last_seq = 0
    for row in rows:
        try:
            seq = int(row["seq"])
        except Exception:
            errors.append("ROW_SEQ_INVALID")
            return False, errors
        if seq <= last_seq:
            errors.append(f"SEQ_NOT_ASCENDING:{seq}")
        last_seq = seq
        if row.get("prev_hash") != prev:
            errors.append(f"PREV_HASH_MISMATCH:{seq}")
        try:
            recomputed = sha256_hex(canonical_json(Journal._hash_payload(row)))
        except Exception:
            errors.append(f"ROW_HASH_FIELDS_MISSING:{seq}")
            return False, errors
        if recomputed != row.get("event_hash"):
            errors.append(f"EVENT_HASH_MISMATCH:{seq}")
        prev = str(row.get("event_hash") or "")
    return not errors, errors


def verify_journal_archive(
    archive_json_path: Path | str,
    archive_jsonl_path: Path | str | None = None,
) -> CheckResult:
    """Recompute archive digests and archived hash chain from disk."""
    json_path = Path(archive_json_path)
    jsonl_path = (
        Path(archive_jsonl_path)
        if archive_jsonl_path is not None
        else json_path.with_suffix(".jsonl")
    )
    checks: dict[str, Any] = {}
    errors: list[str] = []
    try:
        manifest = json.loads(json_path.read_text(encoding="utf-8"))
        lines = jsonl_path.read_text(encoding="utf-8").splitlines()
        rows = [json.loads(line) for line in lines if line.strip()]
    except Exception as exc:
        return _result(False, errors=[f"ARCHIVE_READ_ERROR:{type(exc).__name__}:{exc}"],
                       checks={"archive_readable": False})
    checks["archive_readable"] = True
    checks["manifest_is_object"] = isinstance(manifest, dict)
    if not isinstance(manifest, dict):
        return _result(False, errors=["ARCHIVE_MANIFEST_NOT_OBJECT"], checks=checks)

    events_digest = sha256_prefixed(_archive_events_text(rows))
    checks["events_digest_matches"] = events_digest == manifest.get("events_digest")
    without_digest = {k: v for k, v in manifest.items() if k != "archive_digest"}
    computed_archive_digest = sha256_prefixed(canonical_json(without_digest))
    checks["archive_digest_matches"] = (
        computed_archive_digest == manifest.get("archive_digest")
    )
    checks["seq_count_matches"] = len(rows) == manifest.get("seq_count")
    first_ok = (not rows and manifest.get("seq_count") == 0) or (
        bool(rows)
        and rows[0].get("seq") == manifest.get("seq_first")
        and rows[0].get("event_hash") == manifest.get("first_hash")
    )
    last_ok = (not rows and manifest.get("seq_count") == 0) or (
        bool(rows)
        and rows[-1].get("seq") == manifest.get("seq_last")
        and rows[-1].get("event_hash") == manifest.get("last_hash")
    )
    checks["first_hash_matches"] = first_ok
    checks["last_hash_matches"] = last_ok
    chain_ok, chain_errors = _verify_archived_rows(rows)
    checks["archived_digest_chain_ok"] = chain_ok
    for name, ok in checks.items():
        if not ok:
            errors.append(f"ARCHIVE_VERIFY_FAILED:{name}")
    errors.extend(chain_errors)
    return _result(
        all(checks.values()),
        errors=errors,
        checks=checks,
        events_digest=events_digest,
        archive_digest=computed_archive_digest,
        seq_count=len(rows),
    )


def archive_journal_segment(
    journal: Any,
    archive_dir: Path | str,
    segment_name: str,
) -> CheckResult:
    """Archive journal events with digest chain proof. Never DELETE/UPDATE.

    Writes <segment>.jsonl and <segment>.json (manifest with seq range, first/
    last hash, counts, digest), verifies archive readback, and confirms the
    original journal seq_count/chain_ok/tail are unchanged.
    """
    errors: list[str] = []
    checks: dict[str, Any] = {}
    if not isinstance(segment_name, str) or not SEGMENT_NAME_RE.match(segment_name):
        return _result(False, errors=["INVALID_SEGMENT_NAME"], checks={"segment_name_valid": False})
    archive_dir_p = Path(archive_dir)
    json_path = archive_dir_p / f"{segment_name}.json"
    jsonl_path = archive_dir_p / f"{segment_name}.jsonl"
    if json_path.exists() or jsonl_path.exists():
        return _result(
            False,
            errors=["ARCHIVE_TARGET_EXISTS"],
            checks={"archive_target_fresh": False},
            delete_performed=False,
            update_performed=False,
        )

    try:
        before = journal.replay()
        rows = [dict(r) for r in journal.events()]
    except Exception as exc:
        return _result(
            False,
            errors=[f"JOURNAL_READ_FAILED:{type(exc).__name__}:{exc}"],
            checks={"journal_readable": False},
            delete_performed=False,
            update_performed=False,
        )
    checks["journal_readable"] = True
    checks["chain_ok_before"] = bool(before.get("chain_ok"))
    checks["journal_non_empty"] = len(rows) > 0
    checks["replay_count_matches_events"] = int(before.get("seq_count", -1)) == len(rows)
    row_chain_ok, row_chain_errors = _verify_archived_rows(rows)
    checks["rows_digest_chain_ok"] = row_chain_ok
    if not all(checks.values()):
        for name, ok in checks.items():
            if not ok:
                errors.append(f"ARCHIVE_PRECHECK_FAILED:{name}")
        errors.extend(row_chain_errors)
        return _result(False, errors=errors, checks=checks,
                       delete_performed=False, update_performed=False)

    counts = dict(sorted(Counter(str(r.get("event_type")) for r in rows).items()))
    events_text = _archive_events_text(rows)
    events_digest = sha256_prefixed(events_text)
    seq_first = int(rows[0]["seq"])
    seq_last = int(rows[-1]["seq"])
    manifest: dict[str, Any] = {
        "schema": SCHEMA_ARCHIVE,
        "segment_name": segment_name,
        "ticket_id": getattr(journal, "ticket_id", None),
        "created_at": utc_now(),
        "archive_only": True,
        "delete_performed": False,
        "update_performed": False,
        "seq_range": {"first": seq_first, "last": seq_last},
        "seq_first": seq_first,
        "seq_last": seq_last,
        "seq_count": len(rows),
        "first_hash": rows[0]["event_hash"],
        "last_hash": rows[-1]["event_hash"],
        "first_prev_hash": rows[0]["prev_hash"],
        "last_prev_hash": rows[-1]["prev_hash"],
        "counts": counts,
        "events_digest": events_digest,
        "chain_ok": True,
    }
    manifest["archive_digest"] = sha256_prefixed(canonical_json(manifest))

    try:
        archive_dir_p.mkdir(parents=True, exist_ok=True)
        atomic_write_text(jsonl_path, events_text)
        atomic_write_json(json_path, manifest)
    except Exception as exc:
        return _result(
            False,
            errors=[f"ARCHIVE_WRITE_FAILED:{type(exc).__name__}:{exc}"],
            checks=checks,
            delete_performed=False,
            update_performed=False,
        )

    verification = verify_journal_archive(json_path, jsonl_path)
    checks["archive_readback_verified"] = bool(verification.get("ok"))
    try:
        after = journal.replay()
    except Exception as exc:
        after = None
        errors.append(f"JOURNAL_POST_READ_FAILED:{type(exc).__name__}")
    journal_unchanged = bool(
        isinstance(after, dict)
        and after.get("seq_count") == before.get("seq_count")
        and after.get("chain_ok") is True
        and (after.get("last_event") or {}).get("event_hash")
        == (before.get("last_event") or {}).get("event_hash")
    )
    checks["journal_unchanged_seq_count_and_tail"] = journal_unchanged
    if not verification.get("ok"):
        errors.extend(str(e) for e in verification.get("errors", []))
    for name, ok in checks.items():
        if not ok and f"ARCHIVE_VERIFY_FAILED:{name}" not in errors:
            errors.append(f"ARCHIVE_POSTCHECK_FAILED:{name}")

    ok = all(checks.values()) and bool(verification.get("ok"))
    return _result(
        ok,
        errors=errors,
        checks=checks,
        archive_json_path=str(json_path),
        archive_jsonl_path=str(jsonl_path),
        digest=manifest["archive_digest"],
        archive_digest=manifest["archive_digest"],
        events_digest=events_digest,
        seq_first=seq_first,
        seq_last=seq_last,
        seq_range={"first": seq_first, "last": seq_last},
        seq_count=len(rows),
        counts=counts,
        first_hash=rows[0]["event_hash"],
        last_hash=rows[-1]["event_hash"],
        journal_seq_count_before=before.get("seq_count"),
        journal_seq_count_after=None if after is None else after.get("seq_count"),
        chain_ok_before=before.get("chain_ok"),
        chain_ok_after=None if after is None else after.get("chain_ok"),
        delete_performed=False,
        update_performed=False,
        archive_only=True,
        verification=verification,
    )


# ---------------------------------------------------------------------------
# Orca update fail-closed repin selfcheck (no mutation, never guess flags)
# ---------------------------------------------------------------------------

def _normalize_version(value: Any) -> str | None:
    if isinstance(value, str) and value.strip():
        return value.strip()
    if isinstance(value, dict):
        for key in ("version", "appVersion", "app_version", "observed_version", "orca_version"):
            candidate = value.get(key)
            if isinstance(candidate, str) and candidate.strip():
                return candidate.strip()
    return None


def _normalize_guide(value: Any) -> dict[str, Any]:
    """Return {text, sha256, provided_sha256, error}."""
    out: dict[str, Any] = {
        "text": None,
        "sha256": None,
        "provided_sha256": None,
        "error": None,
    }
    raw_bytes: bytes | None = None
    if isinstance(value, bytes):
        raw_bytes = value
        out["text"] = value.decode("utf-8", errors="replace")
    elif isinstance(value, str):
        out["text"] = value
        raw_bytes = value.encode("utf-8")
    elif isinstance(value, dict):
        text_val = None
        for key in ("guide", "text", "content", "stdout", "output"):
            if key in value:
                text_val = value[key]
                break
        if isinstance(text_val, bytes):
            raw_bytes = text_val
            out["text"] = text_val.decode("utf-8", errors="replace")
        elif isinstance(text_val, str):
            out["text"] = text_val
            raw_bytes = text_val.encode("utf-8")
        for key in ("sha256", "guide_sha256", "digest"):
            p = value.get(key)
            if isinstance(p, str) and p.strip():
                out["provided_sha256"] = _normalize_sha(p)
                break
        if raw_bytes is None and out["provided_sha256"] is None:
            out["error"] = "GUIDE_PROBE_EMPTY"
    elif value is None:
        out["error"] = "GUIDE_PROBE_NONE"
    else:
        out["error"] = "GUIDE_PROBE_INVALID_TYPE"
    if raw_bytes is not None:
        out["sha256"] = sha256_prefixed(raw_bytes)
    elif out["provided_sha256"] is not None:
        out["sha256"] = out["provided_sha256"]
    if (
        out["sha256"] is not None
        and out["provided_sha256"] is not None
        and out["provided_sha256"] != out["sha256"]
    ):
        out["error"] = "GUIDE_DIGEST_SELF_INCONSISTENT"
    return out


def _normalize_sha(value: str) -> str:
    text = value.strip().lower()
    if re.fullmatch(r"[0-9a-f]{64}", text):
        return "sha256:" + text
    return text


def _normalize_flags(raw: Any) -> list[str] | None:
    if isinstance(raw, dict):
        raw = list(raw.keys())
    if isinstance(raw, (list, tuple, set)):
        flags: list[str] = []
        for item in raw:
            if isinstance(item, str) and item.strip():
                flags.append(item.strip())
            elif isinstance(item, dict):
                name = item.get("flag") or item.get("name")
                if isinstance(name, str) and name.strip():
                    flags.append(name.strip())
                else:
                    return None
            else:
                return None
        return flags
    return None


def _extract_mapping(entry: dict[str, Any]) -> list[str] | None:
    raw = None
    for key in ("mapped_commands", "mapping", "maps_to", "commands", "read_only_commands"):
        if key in entry:
            raw = entry[key]
            break
    if isinstance(raw, dict):
        raw = list(raw.values())
    if isinstance(raw, str):
        raw = [raw]
    if isinstance(raw, (list, tuple, set)):
        out: list[str] = []
        for item in raw:
            if isinstance(item, str) and item.strip():
                out.append(item.strip())
            else:
                return None
        return out
    return None


def _probe_version_checked(version_fn: Callable[[], Any]) -> tuple[str | None, str | None]:
    try:
        raw = version_fn()
    except Exception as exc:
        return None, f"VERSION_PROBE_ERROR:{type(exc).__name__}"
    version = _normalize_version(raw)
    if not version:
        return None, "VERSION_PROBE_UNRECOGNIZED"
    return version, None


def orca_selfcheck(
    pin_config: dict[str, Any],
    version_fn: Callable[[], Any],
    guide_fn: Callable[[], Any],
    flag_probe_fn: Callable[[], Any],
    pipe_probe_fn: Callable[[], Any],
) -> CheckResult:
    """Fail-closed startup selfcheck for pinned Orca version/guide/flags/pipe.

    Any drift returns ok=false with a refusal code and never_guess_flags=true.
    Never executes Orca mutation commands and never modifies global settings.
    """
    failures: list[dict[str, Any]] = []
    checks: dict[str, Any] = {}
    flags_summary: dict[str, Any] = {}

    def fail(code: str, detail: str) -> None:
        failures.append({"code": code, "detail": detail})

    pin_valid = True
    pinned_version = None
    pinned_guide = None
    if not isinstance(pin_config, dict):
        pin_valid = False
        fail("PIN_CONFIG_INVALID", "pin_config_not_object")
    else:
        pinned_version = pin_config.get("pinned_version") or pin_config.get("version_pin")
        if not isinstance(pinned_version, str) or not pinned_version.strip():
            pin_valid = False
            fail("PIN_CONFIG_INVALID", "pinned_version_missing")
        else:
            pinned_version = pinned_version.strip()
        raw_pin_guide = pin_config.get("guide_sha256")
        if not isinstance(raw_pin_guide, str) or not GUIDE_SHA_RE.match(
            _normalize_sha(raw_pin_guide)
        ):
            pin_valid = False
            fail("PIN_CONFIG_INVALID", "guide_sha256_missing_or_malformed")
        else:
            pinned_guide = _normalize_sha(raw_pin_guide)
        if pin_config.get("never_guess_flags") is False:
            pin_valid = False
            fail("PIN_CONFIG_INVALID", "never_guess_flags_must_be_true")
    checks["pin_config_valid"] = pin_valid

    # 1) version == pin
    observed_version: str | None = None
    if pinned_version is not None:
        observed_version, ver_err = _probe_version_checked(version_fn)
        if ver_err:
            fail("PROBE_ERROR", ver_err)
            checks["version_matches_pin"] = False
        elif observed_version != pinned_version:
            fail("VERSION_DRIFT", f"observed={observed_version} pinned={pinned_version}")
            checks["version_matches_pin"] = False
        else:
            checks["version_matches_pin"] = True
    else:
        checks["version_matches_pin"] = False

    # 2) guide sha256 == pin
    observed_guide_sha: str | None = None
    try:
        guide_raw = guide_fn()
        guide_info = _normalize_guide(guide_raw)
    except Exception as exc:
        guide_info = {"sha256": None, "error": f"GUIDE_PROBE_ERROR:{type(exc).__name__}"}
    observed_guide_sha = guide_info.get("sha256")
    if guide_info.get("error"):
        fail("PROBE_ERROR", str(guide_info["error"]))
        checks["guide_matches_pin"] = False
    elif pinned_guide is None or observed_guide_sha != pinned_guide:
        fail("GUIDE_DRIFT", f"observed={observed_guide_sha} pinned={pinned_guide}")
        checks["guide_matches_pin"] = False
    else:
        checks["guide_matches_pin"] = True

    # 3) six verbs + read-only wait_events mapping flags/usage
    flags_ok = True
    wait_mapping_ok = True
    raw_flags: Any = None
    flag_probe_error = False
    try:
        raw_flags = flag_probe_fn()
    except Exception as exc:
        fail("PROBE_ERROR", f"FLAG_PROBE_ERROR:{type(exc).__name__}")
        flags_ok = False
        wait_mapping_ok = False
        flag_probe_error = True
    if isinstance(raw_flags, dict) and raw_flags.get("verbs") is not None:
        raw_flags = raw_flags["verbs"]
    if isinstance(raw_flags, dict):
        pin_required_flags = None
        if isinstance(pin_config, dict):
            candidate = pin_config.get("verb_required_flags") or pin_config.get("required_flags")
            if isinstance(candidate, dict):
                pin_required_flags = candidate
        for verb in EXPECTED_ORCA_VERBS:
            entry = raw_flags.get(verb)
            if not isinstance(entry, dict):
                flags_ok = False
                if verb == "wait_events":
                    wait_mapping_ok = False
                flags_summary[verb] = {"present": False, "flags": [], "usage_present": False}
                fail("FLAG_OR_USAGE_DRIFT", f"{verb}:verb_entry_missing")
                continue
            flags = _normalize_flags(
                entry.get("flags") if "flags" in entry else entry.get("options")
            )
            usage = None
            for key in ("usage", "help", "usage_text"):
                if isinstance(entry.get(key), str) and entry[key].strip():
                    usage = entry[key].strip()
                    break
            entry_unknown = bool(
                entry.get("unknown_command") is True
                or entry.get("unknown") is True
                or entry.get("flag_probe_ok") is False
            )
            exit_code = entry.get("exit_code")
            exit_bad = isinstance(exit_code, int) and not isinstance(exit_code, bool) and exit_code != 0
            usage_unknown = bool(
                usage is not None
                and re.search(r"unknown command|unknown flag|unrecognized|error:", usage, re.IGNORECASE)
            )
            verb_flags_ok = bool(
                flags
                and all(f.startswith("-") for f in flags)
                and usage
                and not entry_unknown
                and not exit_bad
                and not usage_unknown
            )
            if pin_required_flags and isinstance(pin_required_flags.get(verb), (list, tuple)):
                required = [str(x) for x in pin_required_flags[verb]]
                if flags is None or any(req not in flags for req in required):
                    verb_flags_ok = False
                    fail("FLAG_OR_USAGE_DRIFT", f"{verb}:required_flag_missing")
            if not verb_flags_ok:
                flags_ok = False
                fail("FLAG_OR_USAGE_DRIFT", f"{verb}:flags_or_usage_missing_or_unknown")

            summary: dict[str, Any] = {
                "present": True,
                "flags": list(flags or []),
                "flags_count": len(flags or []),
                "usage_present": bool(usage),
                "usage_digest": sha256_prefixed(usage) if usage else None,
                "usage_excerpt": usage[:300] if usage else None,
                "ok": verb_flags_ok,
            }
            if verb == "wait_events":
                read_only_marker = entry.get("read_only")
                if isinstance(read_only_marker, str):
                    read_only = read_only_marker.strip().lower() in {"read_only", "read-only", "readonly"}
                else:
                    read_only = read_only_marker is True
                mapped = _extract_mapping(entry)
                mapped_lower = [m.lower() for m in mapped] if mapped else None
                mapping_allowed = bool(
                    mapped_lower
                    and all(m in WAIT_EVENTS_READ_ONLY_MAPPING for m in mapped_lower)
                )
                wait_ok = bool(verb_flags_ok and read_only and mapping_allowed)
                summary["read_only"] = read_only
                summary["mapped_commands"] = mapped or []
                summary["read_only_mapping_ok"] = mapping_allowed
                wait_mapping_ok = wait_ok
                if not read_only:
                    fail("WAIT_EVENTS_MAPPING_DRIFT", "wait_events:read_only_not_true")
                if not mapping_allowed:
                    fail("WAIT_EVENTS_MAPPING_DRIFT",
                         f"wait_events:mapped_commands_invalid:{mapped}")
            flags_summary[verb] = summary
        extra_verbs = sorted(k for k in raw_flags if k not in EXPECTED_ORCA_VERBS)
        for extra in extra_verbs:
            flags_summary[extra] = {"present": True, "unexpected_verb": True}
    elif not flag_probe_error:
        flags_ok = False
        wait_mapping_ok = False
        fail("FLAG_OR_USAGE_DRIFT", "flag_probe_output_not_mapping")
        for verb in EXPECTED_ORCA_VERBS:
            flags_summary[verb] = {"present": False, "flags": [], "usage_present": False}
    else:
        for verb in EXPECTED_ORCA_VERBS:
            flags_summary[verb] = {"present": False, "flags": [], "usage_present": False}
    checks["flags_and_usage_ok"] = flags_ok
    checks["wait_events_read_only_mapping_ok"] = wait_mapping_ok

    # 4) named pipe connected
    pipe_connected = False
    pipe_name: str | None = None
    pipe_shape_ok = True
    try:
        pipe_raw = pipe_probe_fn()
        if isinstance(pipe_raw, bool):
            pipe_connected = pipe_raw
        elif isinstance(pipe_raw, dict):
            if pipe_raw.get("connected") is False or pipe_raw.get("pipe_connected") is False:
                pipe_connected = False
            else:
                pipe_connected = bool(
                    pipe_raw.get("connected") is True
                    or pipe_raw.get("pipe_connected") is True
                    or pipe_raw.get("ok") is True
                )
            name = pipe_raw.get("pipe") or pipe_raw.get("name")
            if isinstance(name, str) and name.strip():
                pipe_name = name.strip()
                pipe_shape_ok = bool(PIPE_NAME_RE.match(pipe_name))
            if pipe_raw.get("shape_ok") is False:
                pipe_shape_ok = False
        else:
            pipe_connected = False
            pipe_shape_ok = False
    except Exception as exc:
        fail("PROBE_ERROR", f"PIPE_PROBE_ERROR:{type(exc).__name__}")
        pipe_connected = False
        pipe_shape_ok = False
    if not pipe_connected:
        fail("PIPE_DISCONNECTED", "named_pipe_not_connected")
    elif not pipe_shape_ok:
        fail("PIPE_DISCONNECTED", f"pipe_name_shape_invalid:{pipe_name}")
    checks["pipe_connected"] = bool(pipe_connected and pipe_shape_ok)

    unique_codes = sorted({f["code"] for f in failures})
    if not unique_codes:
        ok = True
        refusal_code = None
    else:
        ok = False
        if len(unique_codes) == 1:
            refusal_code = "REFUSE_START_" + unique_codes[0]
        else:
            refusal_code = "REFUSE_START_MULTIPLE_DRIFT"

    receipt = {
        "schema": SCHEMA_ORCA_RECEIPT,
        "ok": ok,
        "selfcheck_ok": ok,
        "refusal_code": refusal_code,
        "refusal_codes": unique_codes,
        "failures": failures,
        "observed_version": observed_version,
        "pinned_version": pinned_version,
        "guide_sha256_observed": observed_guide_sha,
        "guide_sha256_pinned": pinned_guide,
        "flags_summary": flags_summary,
        "pipe": {
            "connected": pipe_connected,
            "pipe_name": pipe_name,
            "shape_ok": pipe_shape_ok,
        },
        "never_guess_flags": True,
        "mutation_commands_executed": False,
        "global_orca_settings_modified": False,
        "tool_chain": "no_mutation_selfcheck_only",
        "ts_utc": utc_now(),
    }
    return _result(
        ok,
        errors=[f"{f['code']}:{f['detail']}" for f in failures],
        checks=checks,
        schema=SCHEMA_ORCA_SELFCHECK,
        refusal_code=refusal_code,
        refusal_codes=unique_codes,
        never_guess_flags=True,
        failures=failures,
        observed_version=observed_version,
        pinned_version=pinned_version,
        guide_sha256_observed=observed_guide_sha,
        guide_sha256_pinned=pinned_guide,
        flags_summary=flags_summary,
        pipe={"connected": pipe_connected, "pipe_name": pipe_name, "shape_ok": pipe_shape_ok},
        startup_receipt=receipt,
        mutation_commands_executed=False,
        global_orca_settings_modified=False,
    )
