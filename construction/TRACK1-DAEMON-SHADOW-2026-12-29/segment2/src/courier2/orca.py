from __future__ import annotations

import ctypes
import hashlib
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .util import canonical_json, sha256_prefixed

ORCA_DEFAULT = r"C:\Users\user\AppData\Local\Programs\orca\resources\bin\orca.exe"
_PIPE_RE = re.compile(r"^orca-(?P<pid>\d+)-(?P<suffix>[0-9a-f]+)$")


class OrcaError(RuntimeError):
    pass


@dataclass
class CommandResult:
    args: list[str]
    exit_code: int
    stdout: str
    stderr: str

    def json_or_error(self) -> dict[str, Any]:
        try:
            data = json.loads(self.stdout)
        except Exception as exc:  # noqa: BLE001
            raise OrcaError(f"ORCA_INVALID_JSON exit={self.exit_code}") from exc
        if not isinstance(data, dict):
            raise OrcaError("ORCA_JSON_NOT_OBJECT")
        return data


class OrcaClient:
    """Explicit Orca CLI wrapper.

    Read methods are safe for daemon observation. Mutation methods exist only for
    the single explicitly authorized controlled isolated dispatch drill and its
    rollback; they are never called by observation loops.
    """

    def __init__(self, cli: str | None = None, environment: str = "local"):
        self.cli = cli or os.environ.get("ORCA_CLI_COMMAND") or ORCA_DEFAULT
        self.environment = environment
        self.command_log: list[list[str]] = []

    def run(self, args: list[str], *, timeout: int = 40) -> CommandResult:
        args = [str(a) for a in args]
        self.command_log.append(list(args))
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
        try:
            p = subprocess.run(
                [self.cli] + args, capture_output=True, text=True, encoding="utf-8",
                errors="replace", timeout=timeout, creationflags=creationflags,
            )
        except FileNotFoundError as exc:
            raise OrcaError(f"ORCA_CLI_NOT_FOUND: {self.cli}") from exc
        except subprocess.TimeoutExpired as exc:
            raise OrcaError(f"ORCA_COMMAND_TIMEOUT: {' '.join(args)}") from exc
        return CommandResult(args, p.returncode, p.stdout, p.stderr)

    # ---- read-only ----
    def version(self) -> str:
        r = self.run(["--version"])
        if r.exit_code != 0:
            raise OrcaError(f"ORCA_VERSION_FAILED: {r.stderr.strip()}")
        lines = [x.strip() for x in r.stdout.splitlines() if x.strip()]
        if not lines:
            raise OrcaError("ORCA_VERSION_EMPTY")
        return lines[0]

    def guide(self) -> str:
        r = self.run(["skills", "get", "orchestration"])
        if r.exit_code != 0:
            raise OrcaError(f"ORCA_GUIDE_FAILED: {r.stderr.strip()}")
        return r.stdout

    def status_json(self) -> dict[str, Any]:
        r = self.run(["status", "--json"])
        if r.exit_code != 0:
            raise OrcaError(f"ORCA_STATUS_FAILED: {r.stderr.strip()}")
        return r.json_or_error()

    def status_fields(self) -> dict[str, Any]:
        data = self.status_json()
        res = data.get("result", {}) if isinstance(data, dict) else {}
        app = res.get("app", {}) if isinstance(res, dict) else {}
        rt = res.get("runtime", {}) if isinstance(res, dict) else {}
        return {
            "ok": bool(data.get("ok")),
            "app_running": app.get("running"),
            "app_pid": app.get("pid"),
            "runtime_state": rt.get("state"),
            "reachable": bool(rt.get("reachable")),
            "connection_state": rt.get("connectionState"),
            "runtime_id": rt.get("runtimeId"),
            "app_version": rt.get("appVersion"),
            "remote_update_support": rt.get("remoteUpdateSupport"),
        }

    def help_shape(self, args: list[str]) -> dict[str, Any]:
        r = self.run(list(args) + ["--help"])
        text = r.stdout + "\n" + r.stderr
        usage_lines = [ln.strip() for ln in text.splitlines() if "Usage:" in ln]
        flags = sorted(set(re.findall(r"--[a-z][a-z0-9-]*", text)))
        return {
            "args": list(args),
            "exit_code": r.exit_code,
            "shape": {
                "usage": usage_lines[0] if usage_lines else None,
                "flags": flags,
                "contains_unknown_command": "Unknown command" in text,
            },
            "stdout": r.stdout,
            "stderr": r.stderr,
        }

    def discover_pipes(self) -> list[str]:
        if os.name != "nt":
            return []
        try:
            names = os.listdir(r"\\.\pipe")
        except OSError:
            return []
        return sorted(
            r"\\.\pipe" + "\\" + n for n in names if _PIPE_RE.match(n)
        )

    def probe_pipe(self, status_obj: dict[str, Any] | None = None) -> dict[str, Any]:
        pipes = self.discover_pipes()
        if not pipes:
            return {"connected": False, "reason": "NO_ORCA_NAMED_PIPE", "discovered_pipes": []}
        result = (status_obj or {}).get("result", {})
        rt = result.get("runtime", {}) if isinstance(result, dict) else {}
        pid = result.get("app", {}).get("pid") if isinstance(result.get("app"), dict) else None
        rid = str(rt.get("runtimeId") or "")
        suffix = rid.replace("-", "")[:4]
        target = None
        if pid and suffix:
            for p in pipes:
                name = p.rsplit("\\", 1)[-1]
                if name == f"orca-{pid}-{suffix}":
                    target = p
                    break
        if target is None:
            return {
                "connected": False,
                "reason": "EXACT_RUNTIME_PIPE_NOT_FOUND",
                "expected_pipe": f"orca-{pid}-{suffix}" if pid and suffix else None,
                "discovered_pipes": pipes,
            }
        if os.name != "nt":
            return {"connected": False, "reason": "WINDOWS_NAMED_PIPE_REQUIRED",
                    "discovered_pipes": pipes, "target": target}
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        wait = kernel32.WaitNamedPipeW
        wait.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32]
        wait.restype = ctypes.c_bool
        create = kernel32.CreateFileW
        create.argtypes = [
            ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32,
            ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p,
        ]
        create.restype = ctypes.c_void_p
        close = kernel32.CloseHandle
        close.argtypes = [ctypes.c_void_p]
        close.restype = ctypes.c_bool
        waited = bool(wait(target, 150))
        invalid = ctypes.c_void_p(-1).value
        handle = create(target, 0x80000000 | 0x40000000, 0, None, 3, 0, None)
        if handle == invalid or handle is None:
            err = ctypes.get_last_error()
            return {"connected": False, "pipe": target, "win32_error": int(err),
                    "discovered_pipes": pipes}
        close(handle)
        return {"connected": True, "pipe": target, "wait_named_pipe_ok": waited,
                "win32_error": 0, "discovered_pipes": pipes}

    def run_list(self) -> dict[str, Any]:
        r = self.run(["orchestration", "run-list", "--environment", self.environment, "--json"])
        return r.json_or_error()

    def task_list(self, run_id: str) -> dict[str, Any]:
        r = self.run(["orchestration", "task-list", "--environment", self.environment,
                      "--run", run_id, "--json"])
        return r.json_or_error()

    def worker_list(self) -> dict[str, Any]:
        r = self.run(["orchestration", "worker-list", "--environment", self.environment, "--json"])
        return r.json_or_error()

    def inbox(self, run_id: str, limit: int = 50) -> dict[str, Any]:
        r = self.run(["orchestration", "inbox", "--environment", self.environment,
                      "--run", run_id, "--json", "--limit", str(limit)])
        return r.json_or_error()

    def dispatch_show(self, task_id: str, run_id: str | None = None) -> dict[str, Any]:
        # Orca 1.4.324 dispatch-show has no --run flag; do not guess flags.
        r = self.run(["orchestration", "dispatch-show", "--task", task_id, "--json"])
        return r.json_or_error()

    def terminal_list(self) -> dict[str, Any]:
        r = self.run(["terminal", "list", "--json"])
        return r.json_or_error()

    def observe(self, run_id: str | None = None) -> dict[str, Any]:
        commands: list[list[str]] = []
        tasks: list[dict[str, Any]] = []
        messages: list[dict[str, Any]] = []
        workers: list[dict[str, Any]] = []
        run_ids: list[str] = []
        if run_id:
            run_ids = [run_id]
        else:
            rl = self.run_list()
            for row in (rl.get("result", {}) or {}).get("runs", []):
                if not row.get("legacy") and row.get("id"):
                    run_ids.append(str(row["id"]))
        for rid in run_ids:
            tr = self.task_list(rid)
            for row in (tr.get("result", {}) or {}).get("tasks", []):
                title = str(row.get("title") or "")
                tasks.append({
                    "run_id": rid, "id": row.get("id"), "status": row.get("status"),
                    "title_digest": sha256_prefixed(title) if title else None,
                })
            ir = self.inbox(rid)
            for row in (ir.get("result", {}) or {}).get("messages", []):
                payload = row.get("payload") if isinstance(row.get("payload"), dict) else {}
                messages.append({
                    "id": row.get("id"), "type": row.get("type"),
                    "handled": bool(row.get("handled")),
                    "task_id": payload.get("taskId"),
                    "dispatch_id": payload.get("dispatchId"),
                })
        wr = self.worker_list()
        for row in (wr.get("result", {}) or {}).get("workers", []):
            workers.append({
                "dispatch_id": row.get("dispatchId"),
                "task_id": row.get("taskId"),
                "state": row.get("state"),
                "liveness": row.get("liveness"),
                "terminal": row.get("terminal"),
                "terminal_state": row.get("terminalState"),
            })
        sanitized = {
            "run_ids": sorted(run_ids),
            "tasks": sorted(tasks, key=lambda x: str(x.get("id"))),
            "workers": sorted(workers, key=lambda x: str(x.get("dispatch_id"))),
            "messages": sorted(messages, key=lambda x: str(x.get("id"))),
        }
        return {
            "run_ids": sorted(run_ids),
            "tasks": sanitized["tasks"],
            "workers": sanitized["workers"],
            "messages": sanitized["messages"],
            "counts": {
                "runs": len(run_ids),
                "tasks": len(tasks),
                "workers": len(workers),
                "messages": len(messages),
            },
            "observation_digest": sha256_prefixed(canonical_json(sanitized)),
            "readonly_commands": commands,
        }

    # ---- explicit controlled mutation helpers (not called by observation) ----
    def run_create(self, objective: str, caller_handle: str | None = None) -> dict[str, Any]:
        args = ["orchestration", "run-create", "--objective", objective, "--json"]
        if caller_handle:
            args += ["--from", caller_handle]
        return self.run(args).json_or_error()

    def task_create(self, spec_file: Path, title: str, run_id: str,
                    caller_handle: str | None = None) -> dict[str, Any]:
        args = ["orchestration", "task-create", "--spec-file", str(spec_file),
                "--task-title", title, "--run", run_id, "--json"]
        if caller_handle:
            args += ["--from", caller_handle]
        return self.run(args).json_or_error()

    def terminal_create(self, script_path: Path, title: str,
                        worktree_selector: str,
                        script_args: list[str] | None = None) -> dict[str, Any]:
        cmd = f'& "{sys.executable}" -u "{script_path}"'
        for arg in script_args or []:
            safe = str(arg).replace('"', '')
            cmd += f' "{safe}"'
        return self.run([
            "terminal", "create", "--worktree", worktree_selector,
            "--shell", "powershell.exe",
            "--title", title, "--command", cmd, "--keep-open", "--json",
        ]).json_or_error()

    def terminal_create_command(self, title: str, worktree_selector: str,
                                powershell_command: str) -> dict[str, Any]:
        return self.run([
            "terminal", "create", "--worktree", worktree_selector,
            "--shell", "powershell.exe",
            "--title", title, "--command", powershell_command,
            "--keep-open", "--json",
        ]).json_or_error()

    def dispatch(self, task_id: str, to_handle: str, run_id: str,
                 caller_handle: str | None = None,
                 inject: bool = False) -> dict[str, Any]:
        args = ["orchestration", "dispatch", "--task", task_id, "--to", to_handle,
                "--run", run_id, "--json"]
        if caller_handle:
            args += ["--from", caller_handle]
        if inject:
            args += ["--inject"]
        return self.run(args).json_or_error()

    def terminal_close(self, handle: str) -> dict[str, Any]:
        return self.run(["terminal", "close", "--terminal", handle, "--json"]).json_or_error()

    def terminal_read(self, handle: str, limit: int = 200) -> dict[str, Any]:
        return self.run([
            "terminal", "read", "--terminal", handle, "--limit", str(limit), "--json",
        ]).json_or_error()

    def task_update(self, task_id: str, run_id: str, status: str, result: str,
                    caller_handle: str | None = None) -> dict[str, Any]:
        args = [
            "orchestration", "task-update", "--id", task_id, "--run", run_id,
            "--status", status, "--result", result, "--json",
        ]
        if caller_handle:
            args += ["--from", caller_handle]
        return self.run(args).json_or_error()
