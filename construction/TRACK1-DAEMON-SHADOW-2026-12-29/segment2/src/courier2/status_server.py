from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable
from urllib.parse import urlparse


class StatusHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, addr: tuple[str, int],
                 snapshot_provider: Callable[[], dict[str, Any]],
                 authorizer: Any):
        self.snapshot_provider = snapshot_provider
        self.authorizer = authorizer
        super().__init__(addr, _StatusHandler)


class _StatusHandler(BaseHTTPRequestHandler):
    server_version = "Track1CourierS2Status/1"
    sys_version = ""

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return

    def _json(self, code: int, body: dict[str, Any]) -> None:
        raw = json.dumps(body, ensure_ascii=False, sort_keys=True).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def _authorize(self) -> tuple[bool, int, str]:
        result = self.server.authorizer.authorize(
            self.headers, self.client_address[0], path=self.path
        )
        if isinstance(result, tuple):
            ok, code, reason = result[0], int(result[1]), str(result[2])
            return bool(ok), code, reason
        return False, 500, "AUTHORIZER_RETURNED_INVALID_RESULT"

    def do_GET(self) -> None:  # noqa: N802
        ok, code, reason = self._authorize()
        if not ok:
            self._json(code, {"ok": False, "error": reason})
            return
        path = urlparse(self.path).path
        if path not in {"/status", "/healthz"}:
            self._json(404, {"ok": False, "error": "NOT_FOUND"})
            return
        try:
            snapshot = self.server.snapshot_provider()
            self._json(200, {"ok": True, "data": snapshot})
        except Exception as exc:  # noqa: BLE001
            self._json(500, {"ok": False, "error": "SNAPSHOT_FAILED",
                             "detail": str(exc)[:200]})

    def do_POST(self) -> None:  # noqa: N802
        self._json(405, {"ok": False, "error": "READ_ONLY_STATUS_ENDPOINT"})

    do_PUT = do_POST
    do_DELETE = do_POST
    do_PATCH = do_POST


def create_status_server(
    *,
    bind_host: str,
    port: int,
    snapshot_provider: Callable[[], dict[str, Any]],
    authorizer: Any,
) -> StatusHTTPServer:
    if bind_host not in {"127.0.0.1", "::1"}:
        raise ValueError("status server must bind loopback only")
    if not hasattr(authorizer, "authorize"):
        raise ValueError("authorizer must provide authorize(headers, client_ip, path=...)")
    return StatusHTTPServer((bind_host, int(port)), snapshot_provider, authorizer)


def start_status_server(server: StatusHTTPServer) -> threading.Thread:
    thread = threading.Thread(target=server.serve_forever, name="track1-s2-status", daemon=True)
    thread.start()
    return thread
