# -*- coding: utf-8 -*-
"""Read-only SPFR BoardView CLI (AMBP v1.0 §9, AC-15, WP-07). TEST_ENV_ONLY.

Subcommands (stdlib argparse only, no network, no event writes):
  view    --events <jsonl> [--json]
  ready   --events <jsonl> [--json]
  project --events <jsonl> --out <file>
  verify  --events <jsonl> --projection <file>

Only the derived projection file explicitly named by --out is ever written. There is
no manual-done / percent / set-accepted command; unknown subcommands exit nonzero.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Sequence

from board.contracts.common import BoardRefusal
from board.projection import build_projection, save_projection, verify_projection
from board.view import GROUP_LABELS, build_board_view, validate_view_contract

EXIT_OK = 0
EXIT_FAIL = 1
EXIT_USAGE = 2
EXIT_REFUSED = 3


class CLIError(Exception):
    """Fail-closed CLI usage/input error (translated to a nonzero exit code)."""


class _ArgumentParser(argparse.ArgumentParser):
    """ArgumentParser that raises CLIError instead of calling sys.exit on errors."""

    def error(self, message: str) -> None:  # type: ignore[override]
        raise CLIError(message)


def load_events_file(path: str | Path) -> list[dict]:
    """Read a JSONL event file (read-only). Single-board logs only, seq-sorted."""
    p = Path(path)
    if not p.exists():
        raise CLIError(f"events file not found: {p}")
    events: list[dict] = []
    for lineno, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            ev = json.loads(line)
        except json.JSONDecodeError as exc:
            raise CLIError(f"invalid JSON on line {lineno}: {exc}") from exc
        if not isinstance(ev, dict):
            raise CLIError(f"line {lineno} is not a JSON object")
        events.append(ev)
    if not events:
        raise CLIError(f"events file is empty: {p}")
    boards = sorted({str(e.get("board_id")) for e in events})
    if len(boards) > 1:
        raise CLIError(f"events file contains multiple boards {boards}; expected one board")
    events.sort(key=lambda e: int(e.get("seq", 0) or 0))
    return events


def render_table(headers: Sequence[Any], rows: Sequence[Sequence[Any]]) -> str:
    """Render a plain-text fixed-width table (stdlib only)."""
    head = [str(h) for h in headers]
    body = [[("" if v is None else str(v)) for v in row] for row in rows]
    widths = [len(h) for h in head]
    for row in body:
        for i in range(len(head)):
            val = row[i] if i < len(row) else ""
            widths[i] = max(widths[i], len(val))
    lines = ["  ".join(head[i].ljust(widths[i]) for i in range(len(head))).rstrip()]
    lines.append("  ".join("-" * widths[i] for i in range(len(head))).rstrip())
    for row in body:
        lines.append("  ".join((row[i] if i < len(row) else "").ljust(widths[i])
                               for i in range(len(head))).rstrip())
    return "\n".join(lines)


def render_view_table(view: dict) -> str:
    """Render a BoardView as readable tables (no linear progress/percent columns)."""
    lines: list[str] = []
    lines.append(f"board_id={view.get('board_id')} board_state={view.get('board_state')} "
                 f"last_seq={view.get('last_seq')} derived={view.get('derived')}")
    lines.append(f"event_root_digest={view.get('event_root_digest')}")
    lines.append(f"projection_digest={view.get('projection_digest')}")
    lines.append(f"claim_ceiling={view.get('claim_ceiling')}")
    lines.append("")
    lines.append("groups:")
    counts = view.get("group_counts") or {}
    lines.append(render_table(["GROUP", "COUNT"],
                              [[g, counts.get(g, 0)] for g in GROUP_LABELS]))
    lines.append("")
    lines.append("cards:")
    rows: list[list[Any]] = []
    for card in view.get("cards") or []:
        oracle = card.get("oracle_status") or {}
        oracle_txt = oracle.get("kind") if oracle.get("declared") else "MISSING"
        evidence = card.get("evidence")
        rows.append([
            card.get("card_id"),
            card.get("card_type"),
            card.get("group"),
            card.get("state"),
            card.get("risk_tier"),
            card.get("authorization_shape"),
            oracle_txt,
            "yes" if evidence else "no",
            card.get("reconciler") or card.get("independence_label"),
            card.get("last_seq"),
        ])
    lines.append(render_table(
        ["CARD_ID", "TYPE", "GROUP", "STATE", "RISK", "AUTH", "ORACLE",
         "EVIDENCE", "INDEPENDENCE", "LAST_SEQ"],
        rows,
    ))
    lines.append("")
    ready_ids = [str(r.get("card_id")) for r in (view.get("ready_set") or [])]
    lines.append("ready_set: " + (", ".join(ready_ids) if ready_ids else "(none)"))
    lines.append("gate_queue: " + (", ".join(view.get("gate_queue") or []) or "(none)"))
    lines.append("owner_actions: " + ", ".join(view.get("owner_actions") or []))
    return "\n".join(lines)


def render_ready_table(view: dict) -> str:
    """Render the READY set (deterministic claim order)."""
    rows: list[list[Any]] = []
    for item in view.get("ready_set") or []:
        rows.append([
            item.get("card_id"),
            item.get("priority"),
            item.get("deadline"),
            item.get("attempt_no"),
            item.get("contract_digest"),
        ])
    return render_table(["CARD_ID", "PRIORITY", "DEADLINE", "ATTEMPT_NO", "CONTRACT_DIGEST"], rows)


def _print_json(obj: Any) -> None:
    print(json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2))


def build_parser() -> argparse.ArgumentParser:
    parser = _ArgumentParser(
        prog="swngenie-board",
        description=("Read-only SPFR BoardView CLI (TEST_ENV_ONLY). No manual-done, "
                     "percent or set-accepted commands exist."),
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_view = sub.add_parser("view", help="render the read-only SPFR BoardView")
    p_view.add_argument("--events", required=True, help="append-only events JSONL file (read-only)")
    p_view.add_argument("--json", action="store_true", dest="as_json", help="emit JSON instead of a table")

    p_ready = sub.add_parser("ready", help="show the derived READY set")
    p_ready.add_argument("--events", required=True, help="append-only events JSONL file (read-only)")
    p_ready.add_argument("--json", action="store_true", dest="as_json", help="emit JSON instead of a table")

    p_project = sub.add_parser("project", help="build the derived projection and write it to --out")
    p_project.add_argument("--events", required=True, help="append-only events JSONL file (read-only)")
    p_project.add_argument("--out", required=True, help="output path for the derived projection JSON")

    p_verify = sub.add_parser("verify", help="verify a stored projection against the events")
    p_verify.add_argument("--events", required=True, help="append-only events JSONL file (read-only)")
    p_verify.add_argument("--projection", required=True, help="stored projection JSON to verify")
    return parser


def _cmd_view(args: argparse.Namespace) -> int:
    events = load_events_file(args.events)
    view = build_board_view(events)
    violations = validate_view_contract(view)
    if violations:
        raise CLIError("view contract violation: " + "; ".join(violations))
    if args.as_json:
        _print_json(view)
    else:
        print(render_view_table(view))
    return EXIT_OK


def _cmd_ready(args: argparse.Namespace) -> int:
    events = load_events_file(args.events)
    view = build_board_view(events)
    if args.as_json:
        _print_json(view["ready_set"])
    else:
        print(render_ready_table(view))
    return EXIT_OK


def _cmd_project(args: argparse.Namespace) -> int:
    events = load_events_file(args.events)
    proj = build_projection(events)
    out = Path(args.out)
    save_projection(proj, out)
    _print_json({
        "ok": True,
        "out": str(out),
        "board_id": proj.get("board_id"),
        "derived": True,
        "event_root_digest": proj.get("event_root_digest"),
        "projection_digest": proj.get("projection_digest"),
        "claim_ceiling": proj.get("claim_ceiling"),
    })
    return EXIT_OK


def _cmd_verify(args: argparse.Namespace) -> int:
    events = load_events_file(args.events)
    try:
        result = verify_projection(events, args.projection)
    except (OSError, ValueError) as exc:
        raise CLIError(f"cannot read/parse projection file {args.projection}: {exc}") from exc
    _print_json(result)
    return EXIT_OK if result.get("ok") else EXIT_FAIL


_HANDLERS = {
    "view": _cmd_view,
    "ready": _cmd_ready,
    "project": _cmd_project,
    "verify": _cmd_verify,
}


def main(argv: list[str] | None = None) -> int:
    """CLI entry point. Returns a process exit code (never calls sys.exit itself)."""
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except CLIError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_USAGE
    except SystemExit as exc:  # --help / -h
        code = exc.code
        if code is None:
            return EXIT_OK
        return code if isinstance(code, int) else EXIT_USAGE
    handler = _HANDLERS.get(getattr(args, "command", ""))
    if handler is None:
        print(f"error: unknown command {getattr(args, 'command', None)!r}", file=sys.stderr)
        return EXIT_USAGE
    try:
        return handler(args)
    except BoardRefusal as exc:
        print(json.dumps(exc.to_dict(), ensure_ascii=False, sort_keys=True), file=sys.stderr)
        return EXIT_REFUSED
    except CLIError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_USAGE
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_USAGE


if __name__ == "__main__":
    sys.exit(main())
