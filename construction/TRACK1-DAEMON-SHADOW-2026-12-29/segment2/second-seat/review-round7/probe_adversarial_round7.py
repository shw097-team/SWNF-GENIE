"""Round7 second-seat independent adversarial probe (fresh-context, read-only on the reviewed tree).

Usage:
    python -B probe_adversarial_round7.py <segment2_root> <out_probe_run.json>

Design notes (round7 reviewer):
* Written from scratch for round7. Focused on the six round6 findings (R6-F-01..F-06)
  plus a compact regression set for the round5 blocking fixes and the live journal /
  evidence invariants. No maker test code or earlier second-seat probe code is imported.
* The reviewed tree is opened read-only. Every mutation happens inside a
  tempfile.TemporaryDirectory(): a small sandbox skeleton (config/src/tools/mvp) is copied
  there from the reviewed tree, and CLI probes run against per-case copies of that sandbox
  with Orca calls faked in-process.
* The live journal is read through a byte-identical temp copy only (never opened in place),
  so no SQLite -wal/-shm sidecars can be materialised inside the reviewed tree.
* The probe snapshots the reviewed tree (sha256+size, excluding second-seat/, tmp/,
  .pytest_cache/, __pycache__/) before and after the run and reports tree_unchanged.
"""
from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import time
import zipfile
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

sys.dont_write_bytecode = True

TICKET = "TRACK1-DAEMON-S2-2026-12-29"
EXPECTED_SUBJECT_DIGEST = "sha256:c1730085cec54ba09cfc0e6c1ddef8a1c1cdae9db4d67df88abceb81adadbdba"
EXPECTED_FILE_COUNT = 143
EXPECTED_CRITERIA_SHA = "2d5a3207fafd17f614610c279c8327ed49b42908b4dbc67466974086714c70ea"
EXPECTED_ARCHIVE_SHA = "a1f97be688382bd6d9526b39457c5390cdecd2d982973fc1ded8b6a368ec601c"
EXPECTED_BRIEF_SHA = "638575c1a8fd9100899ad0c32c01bd9117abb139c0c61d560bc6766590c9c7ff"
EXPECTED_DOUBLE_HASH = "c6549f80b256774ebc0355e578ea5d23dd0c903e5947d8d5ba2c0170f41896a2"
REF_PRIMARY = "OWNER-DIRECTIVE-2026-12-29T20:05-MVP"
REF_OTHER = "OWNER-DIRECTIVE-2026-12-29T20:12-MVP-BASELINE-COMPARISON"
SPEC_DEFAULT = "sha256:" + "1" * 64

REAL_ROOT: Path = Path(".")
CASES: list[dict[str, Any]] = []

# populated in main() from the sandbox copy of courier2
mvp_mod: Any = None
Journal: Any = None


# --------------------------------------------------------------------------- utils
def utc_now_iso(delta_seconds: float = 0.0) -> str:
    dt = datetime.now(timezone.utc) + timedelta(seconds=delta_seconds)
    return dt.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


EXCLUDE_TOP = {"second-seat", "tmp", ".pytest_cache"}
EXCLUDE_ANY = {"__pycache__"}


def tree_snapshot(root: Path) -> list[dict[str, Any]]:
    out = []
    for dirpath, dirnames, filenames in os.walk(root):
        rel_dir = os.path.relpath(dirpath, root)
        parts = [] if rel_dir == "." else rel_dir.replace("\\", "/").split("/")
        if parts and parts[0] in EXCLUDE_TOP:
            dirnames[:] = []
            continue
        dirnames[:] = sorted(
            d for d in dirnames if d not in EXCLUDE_ANY and not (not parts and d in EXCLUDE_TOP)
        )
        for name in sorted(filenames):
            full = Path(dirpath) / name
            rel = full.relative_to(root).as_posix()
            out.append({"path": rel, "bytes": full.stat().st_size, "sha256": sha256_file(full)})
    out.sort(key=lambda e: e["path"])
    return out


def tree_digest(entries: list[dict[str, Any]]) -> str:
    blob = json.dumps(entries, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(blob).hexdigest()


def add(case_id: str, category: str, target: str, finding_ref: str, inp: Any,
        expectation: str, expected_reject: bool, observed: Any, failed: bool,
        evidence: str = "") -> None:
    """Record a probe case.

    `failed=True` means the expectation did NOT hold.
    `rejected` mirrors the round6 published convention: it is True when the
    observed polarity matches expected_reject (negative cases expected_reject=True;
    positive controls expected_reject=False). expectation_met is authoritative.
    """
    met = not bool(failed)
    polarity_ok = met == bool(expected_reject)
    CASES.append({
        "id": case_id,
        "category": category,
        "target": target,
        "finding_ref": finding_ref,
        "input": inp,
        "expectation": expectation,
        "expected_reject": bool(expected_reject),
        "observed": observed,
        "rejected": bool(polarity_ok),
        "expectation_met": met,
        "evidence": evidence or target,
        "probe_ref": "second-seat/review-round7/probe_adversarial_round7.py",
    })


def pj(row: dict[str, Any]) -> dict[str, Any]:
    try:
        v = json.loads(row.get("payload_json") or "{}")
        return v if isinstance(v, dict) else {}
    except Exception:  # noqa: BLE001
        return {}


# --------------------------------------------------------------------------- sandbox
def build_sandbox(sandbox: Path) -> None:
    """Copy a minimal runnable skeleton of the reviewed tree into temp."""
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo")
    (sandbox / "config").mkdir(parents=True, exist_ok=True)
    for p in (REAL_ROOT / "config").iterdir():
        if p.is_file():
            shutil.copy2(p, sandbox / "config" / p.name)
    if (REAL_ROOT / "config" / "host-raw").is_dir():
        shutil.copytree(REAL_ROOT / "config" / "host-raw", sandbox / "config" / "host-raw", ignore=ignore)
    shutil.copytree(REAL_ROOT / "src", sandbox / "src", ignore=ignore)
    (sandbox / "tools").mkdir(parents=True, exist_ok=True)
    for name in ("mvp_courier.py", "run_mvp_full_chain.py"):
        shutil.copy2(REAL_ROOT / "tools" / name, sandbox / "tools" / name)
    shutil.copytree(REAL_ROOT / "deliverables" / "mvp", sandbox / "deliverables" / "mvp", ignore=ignore)
    for sub in ("approvals", "envelopes", "evidence", "seat-specs", "work-orders"):
        (sandbox / "mvp" / sub).mkdir(parents=True, exist_ok=True)
    for p in (REAL_ROOT / "mvp" / "seat-specs").iterdir():
        if p.is_file():
            shutil.copy2(p, sandbox / "mvp" / "seat-specs" / p.name)
    coord = REAL_ROOT / "mvp" / "coordinator-terminal.json"
    if coord.is_file():
        shutil.copy2(coord, sandbox / "mvp" / "coordinator-terminal.json")
    (sandbox / "mvp" / "work" / "inputs").mkdir(parents=True, exist_ok=True)
    brief = REAL_ROOT / "mvp" / "work" / "inputs" / "MVP-001-BRIEF.md"
    if brief.is_file():
        shutil.copy2(brief, sandbox / "mvp" / "work" / "inputs" / "MVP-001-BRIEF.md")
    (sandbox / "state").mkdir(parents=True, exist_ok=True)
    (sandbox / "evidence").mkdir(parents=True, exist_ok=True)


def prep_root(td: Path, sandbox: Path, name: str) -> Path:
    root = td / "cases" / name
    if root.exists():
        shutil.rmtree(root)
    shutil.copytree(sandbox, root)
    return root


def open_journal(path: Path, writer: bool = True) -> Any:
    return Journal(path, ticket_id=TICKET, writer=writer,
                   writer_lock_path=path.parent / "courier2.lock")


def seed_journal(root: Path, *, enable: bool = True,
                 approvals: list[dict[str, Any]] | None = None) -> None:
    j = open_journal(root / "state" / "journal.sqlite", writer=True)
    try:
        if enable:
            j.append_event(
                "MVP_MODE_ENABLED",
                {"mvp": True, "mvp_mode_enabled": True, "owner_directive_ref": REF_PRIMARY},
                state="ENABLED", source="owner_directive",
            )
        for ap in approvals or []:
            mvp_mod.record_owner_approval(
                j, work_order_id=ap["wo"], spec_hash=ap.get("spec_hash", SPEC_DEFAULT),
                board_card_id=ap["card"], owner_approval_id=ap["aid"],
                owner_approved_at=ap["approved_at"], owner_directive_ref=REF_PRIMARY,
                source="owner",
            )
    finally:
        j.close()


def mk_order(*, wo: str, card: str, aid: str, approved_at: str,
             paths: list[str] | None = None, spec_hash: str = SPEC_DEFAULT) -> dict[str, Any]:
    return {
        "ticket_id": TICKET,
        "work_order_id": wo,
        "board_card_id": card,
        "category": "MVP_CODEX_RESEARCH_DOC",
        "spec_kind": "MVP_DOC_DELIVERABLE",
        "target_seat": "seat_mvp_codex_01",
        "partition": "segment2/mvp/work",
        "paths": paths if paths is not None else ["segment2/mvp/work/MVP-R7-DELIVERABLE.md"],
        "spec_hash": spec_hash,
        "mvp": True,
        "owner_approved": True,
        "owner_approved_at": approved_at,
        "owner_approval_id": aid,
    }


def write_order(root: Path, order: dict[str, Any], name: str | None = None) -> Path:
    path = root / "mvp" / "work-orders" / (name or f"{order['work_order_id']}.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(order, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def sqlite_rows(root: Path) -> list[dict[str, Any]]:
    con = sqlite3.connect(str(root / "state" / "journal.sqlite"))
    con.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in con.execute("SELECT * FROM events ORDER BY seq")]
    finally:
        con.close()


def sqlite_count(root: Path) -> int:
    p = root / "state" / "journal.sqlite"
    if not p.exists():
        return 0
    con = sqlite3.connect(str(p))
    try:
        if con.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='events'"
        ).fetchone() is None:
            return 0
        return int(con.execute("SELECT COUNT(*) FROM events").fetchone()[0])
    finally:
        con.close()


def files_under(root: Path) -> set[str]:
    return {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}


class FakeProc:
    def __init__(self, returncode: int, stdout: str = "", stderr: str = ""):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


_MOD_SEQ = [0]


def load_courier(root: Path) -> Any:
    _MOD_SEQ[0] += 1
    spec = importlib.util.spec_from_file_location(
        f"mvp_courier_r7_{_MOD_SEQ[0]}", str(root / "tools" / "mvp_courier.py"))
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


def load_rmfc(root: Path) -> Any:
    _MOD_SEQ[0] += 1
    spec = importlib.util.spec_from_file_location(
        f"rmfc_r7_{_MOD_SEQ[0]}", str(root / "tools" / "run_mvp_full_chain.py"))
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


def run_cli(mod: Any, argv: list[str]) -> tuple[int, str, Any, str | None]:
    buf = io.StringIO()
    rc: Any = 0
    exit_msg: str | None = None
    with redirect_stdout(buf):
        try:
            rc = mod.main(list(argv))
        except SystemExit as exc:
            if isinstance(exc.code, int) or exc.code is None:
                rc = int(exc.code or 0)
            else:
                rc = 1
                exit_msg = str(exc.code)
        except Exception as exc:  # noqa: BLE001
            rc = 99
            exit_msg = f"{type(exc).__name__}: {exc}"
    out = buf.getvalue()
    try:
        parsed = json.loads(out)
    except Exception:  # noqa: BLE001
        parsed = None
    return int(rc), out, parsed, exit_msg


def orca_ok(dispatch_id: str = "ctx_r7_901", task_id: str = "task_r7_901",
            run_id: str = "run_r7_901") -> FakeProc:
    return FakeProc(0, json.dumps({
        "ok": True,
        "result": {"dispatchId": dispatch_id, "taskId": task_id, "runId": run_id, "state": "running"},
    }), "")


def arg_after(args: list[str], flag: str) -> str | None:
    if flag in args:
        i = args.index(flag)
        if i + 1 < len(args):
            return args[i + 1]
    return None


# --------------------------------------------------------------------------- subject/static cases
def is_excluded_rel(rel: str) -> bool:
    if rel.startswith(("tmp/", "seal/", "second-seat/", ".pytest_cache/")):
        return True
    if rel in {"HANDOFF.md", "FINAL-REPORT.md", "EXIT-GATE.json"}:
        return True
    if rel.startswith("evidence/10-"):
        return True
    parts = rel.split("/")
    if "__pycache__" in parts or rel.endswith((".pyc", ".pyo")):
        return True
    if rel.startswith("state/") and (
        rel.endswith((".sqlite", ".sqlite-wal", ".sqlite-shm", ".lock"))
        or "snapshot" in rel
        or rel in {"state/heartbeat.json", "state/shadow-window-metrics.json",
                   "state/daemon.pid", "state/daemon.lock"}
    ):
        return True
    if rel.endswith(".writer.lock"):
        return True
    return False


def subject_cases() -> dict[str, Any]:
    subj = read_json(REAL_ROOT / "second-seat" / "REVIEW-SUBJECT.json")
    entries = subj["entries"]
    blob = json.dumps(entries, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    recomputed = "sha256:" + sha256_bytes(blob)
    declared = subj.get("subject_digest")

    missing, changed = [], []
    for e in entries:
        p = REAL_ROOT / e["path"]
        if not p.is_file():
            missing.append(e["path"])
            continue
        if sha256_file(p) != e["sha256"] or p.stat().st_size != e["bytes"]:
            changed.append(e["path"])

    disk_entries = []
    for p in sorted(REAL_ROOT.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(REAL_ROOT).as_posix()
        if is_excluded_rel(rel):
            continue
        disk_entries.append({"path": rel, "bytes": p.stat().st_size, "sha256": sha256_file(p)})
    disk_digest = "sha256:" + sha256_bytes(
        json.dumps(disk_entries, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
    declared_paths = {e["path"] for e in entries}
    disk_paths = {e["path"] for e in disk_entries}
    extra = sorted(disk_paths - declared_paths)
    absent = sorted(declared_paths - disk_paths)

    add(
        "R7-S01", "subject", "REVIEW-SUBJECT digest independently recomputed",
        "baseline", "second-seat/REVIEW-SUBJECT.json",
        "143 entries; recomputed digest == declared == sha256:b08d9f3c...; every entry sha256+bytes match disk; full rescan no extra/missing",
        True,
        {"declared": declared, "recomputed": recomputed, "expected": EXPECTED_SUBJECT_DIGEST,
         "entry_count": len(entries), "declared_file_count": subj.get("file_count"),
         "missing": missing, "changed": changed, "disk_rescan_count": len(disk_entries),
         "disk_digest_equals_declared": disk_digest == declared,
         "extra_on_disk": extra, "in_subject_not_on_disk": absent,
         "claim_ceiling": subj.get("claim_ceiling"),
         "host_authenticity_verified": subj.get("host_authenticity_verified")},
        failed=not (len(entries) == EXPECTED_FILE_COUNT and recomputed == declared == EXPECTED_SUBJECT_DIGEST
                    and not missing and not changed and not extra and not absent
                    and disk_digest == declared
                    and subj.get("file_count") == EXPECTED_FILE_COUNT
                    and subj.get("claim_ceiling") == "TEST_ENV_ONLY"
                    and subj.get("host_authenticity_verified") is False),
    )

    by_top: dict[str, int] = {}
    for e in entries:
        top = e["path"].split("/", 1)[0] if "/" in e["path"] else "(root)"
        by_top[top] = by_top.get(top, 0) + 1
    add(
        "R7-S02", "subject", "Subject exclusions and coverage",
        "baseline", "second-seat/REVIEW-SUBJECT.json",
        "HANDOFF/FINAL-REPORT/EXIT-GATE/evidence-10/seal/second-seat/tmp absent; src 17, evidence 29, mvp 12, governance 9, tests 13, tools 17, config 13, state 8",
        True,
        {"prefix_counts": dict(sorted(by_top.items())),
         "state_files": sorted(e["path"] for e in entries if e["path"].startswith("state/")),
         "evidence_11_present": [e["path"] for e in entries if e["path"].startswith("evidence/11")]},
        failed=not (by_top.get("src") == 17 and by_top.get("evidence") == 29 and by_top.get("mvp") == 12
                    and by_top.get("governance") == 9 and by_top.get("tests") == 13
                    and by_top.get("tools") == 17 and by_top.get("config") == 13
                    and by_top.get("state") == 8
                    and not any(e["path"] in {"HANDOFF.md", "FINAL-REPORT.md", "EXIT-GATE.json"}
                                or e["path"].startswith(("seal/", "second-seat/", "tmp/", "evidence/10-"))
                                for e in entries)),
    )
    return {"entries_by_path": {e["path"]: e for e in entries}}


def static_doc_cases(subject_info: dict[str, Any]) -> None:
    eg = read_json(REAL_ROOT / "EXIT-GATE.json")
    seal = eg.get("seal") or {}
    ss = eg.get("second_seat") or {}
    tcond = eg.get("ticket_acceptance_conditions") or {}
    pe = eg.get("prohibited_effects") or {}

    # --- claim ceiling honesty
    add(
        "R7-D01", "claim_honesty", "EXIT-GATE keeps TEST_ENV_ONLY ceiling and makes no release/approval claim",
        "baseline", "EXIT-GATE.json top-level",
        "ceiling TEST_ENV_ONLY; host_authenticity_verified=false; production/public/formal false; acceptance pending; prohibited effects false",
        True,
        {"claim_ceiling": eg.get("claim_ceiling"),
         "host_authenticity_verified": eg.get("host_authenticity_verified"),
         "production_release": eg.get("production_release"),
         "public_release": eg.get("public_release"),
         "formal_qualification": eg.get("formal_qualification"),
         "all_ticket_acceptance_conditions_met": eg.get("all_ticket_acceptance_conditions_met"),
         "ticket_acceptance_conditions_met": eg.get("ticket_acceptance_conditions_met"),
         "owner_acceptance": eg.get("owner_acceptance"),
         "sunf_assembled_or_claimed": pe.get("sunf_assembled_or_claimed"),
         "approve_downgrade": pe.get("approve_downgrade"),
         "segment3_takeover_effective": pe.get("segment3_takeover_effective"),
         "real_spend_usd": eg.get("real_spend_usd")},
        failed=not (eg.get("claim_ceiling") == "TEST_ENV_ONLY"
                    and eg.get("host_authenticity_verified") is False
                    and eg.get("production_release") is False
                    and eg.get("public_release") is False
                    and eg.get("formal_qualification") is False
                    and eg.get("all_ticket_acceptance_conditions_met") is False
                    and eg.get("ticket_acceptance_conditions_met") is False
                    and eg.get("owner_acceptance") == "PENDING_OWNER"
                    and pe.get("sunf_assembled_or_claimed") is False
                    and pe.get("approve_downgrade") is False
                    and pe.get("segment3_takeover_effective") is False
                    and eg.get("real_spend_usd") == 0),
    )

    # --- EXIT-GATE still pre-final; final seal not done
    zip_path = REAL_ROOT / "seal" / "TRACK1-DAEMON-S2-2026-12-29.zip"
    zip_sha = sha256_file(zip_path)
    with zipfile.ZipFile(zip_path) as zf:
        names = zf.namelist()
    closeout_exists = (REAL_ROOT / "second-seat" / "CLOSEOUT-CONFIRMATION.json").exists()
    add(
        "R7-D02", "seal_state", "EXIT-GATE still labels the 12:49 archive PRE_FINAL_RESEAL_PENDING_HISTORICAL_NOT_FINAL; final seal not claimed",
        "baseline", "EXIT-GATE.json seal/second_seat/ticket_acceptance_conditions vs seal/ on disk",
        "seal.status PRE_FINAL_RESEAL_PENDING_HISTORICAL_NOT_FINAL; is_final=false; pre_final_reseal_pending=true; "
        "readback/restore/seal_digest/manifest_digest/archive_sha256 false-or-null; historical archive sha matches disk; "
        "round6 PASS_WITH_FINDINGS/blocking0/major1/minor5 recorded; round7_verdict null; closeout pending; CLOSEOUT-CONFIRMATION absent",
        True,
        {"seal_status": seal.get("status"), "is_final": seal.get("is_final"),
         "pre_final_reseal_pending": seal.get("pre_final_reseal_pending"),
         "readback_ok": seal.get("readback_ok"), "restore_ok": seal.get("restore_ok"),
         "seal_digest": seal.get("seal_digest"), "manifest_digest": seal.get("manifest_digest"),
         "archive_sha256": seal.get("archive_sha256"),
         "historical_archive_sha256": seal.get("historical_archive_sha256"),
         "historical_archive_sha256_matches_disk": seal.get("historical_archive_sha256") == zip_sha,
         "historical_file_count": seal.get("historical_file_count"),
         "zip_entry_count": len(names),
         "zip_has_mvp": any(n.startswith("mvp/") for n in names),
         "zip_has_evidence11": any(n.startswith("evidence/11") for n in names),
         "zip_has_test_s213": any("test_s213" in n for n in names),
         "ticket_seal_readback_restore_ok": tcond.get("seal_readback_restore_ok"),
         "ticket_rollback_in_seal": tcond.get("external_write_rollback_records_in_seal_restore_ok"),
         "external_writes_rollback_in_seal": (eg.get("external_writes") or {}).get("rollback_records_in_seal_restore_ok"),
         "r6_major_findings_fixed_pending_round7_review": tcond.get("r6_major_findings_fixed_pending_round7_review"),
         "second_seat_round7_blocking_zero": tcond.get("second_seat_round7_blocking_zero"),
         "second_seat_closeout_confirmation_pass": tcond.get("second_seat_closeout_confirmation_pass"),
         "round6_verdict": ss.get("round6_verdict"), "round6_counts": ss.get("round6_counts"),
         "round6_major_ids": ss.get("round6_major_ids"), "round6_minor_ids": ss.get("round6_minor_ids"),
         "round7_verdict": ss.get("round7_verdict"), "round7_blocking": ss.get("round7_blocking"),
         "closeout_confirmation_verdict": ss.get("closeout_confirmation_verdict"),
         "closeout_confirmation_file_exists": closeout_exists,
         "shared_receipt_closeout_entry": (eg.get("shared_receipt") or {}).get("closeout_confirmed_entry_id")},
        failed=not (
            seal.get("status") == "PRE_FINAL_RESEAL_PENDING_HISTORICAL_NOT_FINAL"
            and seal.get("is_final") is False
            and seal.get("pre_final_reseal_pending") is True
            and seal.get("readback_ok") is False and seal.get("restore_ok") is False
            and seal.get("seal_digest") is None and seal.get("manifest_digest") is None
            and seal.get("archive_sha256") is None
            and seal.get("historical_archive_sha256") == zip_sha == EXPECTED_ARCHIVE_SHA
            and len(names) == 145 == seal.get("historical_file_count")
            and not any(n.startswith("mvp/") for n in names)
            and not any(n.startswith("evidence/11") for n in names)
            and not any("test_s213" in n for n in names)
            and tcond.get("seal_readback_restore_ok") is False
            and tcond.get("external_write_rollback_records_in_seal_restore_ok") is False
            and (eg.get("external_writes") or {}).get("rollback_records_in_seal_restore_ok") is False
            and tcond.get("r6_major_findings_fixed_pending_round7_review") is False
            and tcond.get("second_seat_round7_blocking_zero") is False
            and tcond.get("second_seat_closeout_confirmation_pass") is False
            and ss.get("round6_verdict") == "PASS_WITH_FINDINGS"
            and ss.get("round6_counts") == {"blocking": 0, "major": 1, "minor": 5}
            and ss.get("round7_verdict") is None and ss.get("closeout_confirmation_verdict") is None
            and not closeout_exists
        ),
    )

    # --- HANDOFF / FINAL round6 record + round7 pending wording
    handoff = (REAL_ROOT / "HANDOFF.md").read_text(encoding="utf-8")
    final = (REAL_ROOT / "FINAL-REPORT.md").read_text(encoding="utf-8")
    final_r7_lines = [ln.strip() for ln in final.splitlines() if "round7" in ln.lower()]
    final_r6_pending_lines = [ln.strip() for ln in final.splitlines() if "待 round6" in ln]
    handoff_r7_pending = "待 round7" in handoff or "round7" in handoff.lower()
    final_r7_pending = any(("待 round7" in ln or "round7" in ln.lower()) for ln in final_r7_lines)
    final_stale_round5_ref = any("round5-review.json" in ln for ln in final_r7_lines)
    final_stale_round6_pending = bool(final_r6_pending_lines)
    final_records_round7_pass = any(
        "round7" in ln.lower() and "PASS" in ln and "R7-F-01" in ln and "R7-F-02" in ln
        for ln in final_r7_lines)
    final_points_to_round7_review = any("second-seat/round7-review.json" in ln for ln in final_r7_lines)
    final_final_seal_still_pending = (
        "round7 PASS 後做最終封存" in final or "待 round7" in final or "待最終封存" in final
    ) and "PRE_FINAL_RESEAL_PENDING_HISTORICAL_NOT_FINAL" in final
    add(
        "R7-D03", "docs_honesty", "HANDOFF/FINAL record round6 and state round7 pending (no stale round5/round6 wording)",
        "baseline", "HANDOFF.md / FINAL-REPORT.md round6-round7 wording",
        "both files record round6 PASS_WITH_FINDINGS (blocking 0, major 1, minor 5); HANDOFF says round7 final review/final seal pending; "
        "FINAL records round7 PASS + R7-F-01/R7-F-02 fixed, points at second-seat/round7-review.json, still labels the 12:49 archive "
        "PRE_FINAL_RESEAL_PENDING with final seal pending, and has no stale '待 round6' line / round5-review.json pointer",
        True,
        {"handoff_has_round6": "Round6" in handoff or "round6" in handoff,
         "handoff_round6_pass_with_findings": "PASS_WITH_FINDINGS" in handoff,
         "handoff_round7_pending": "待 round7" in handoff,
         "handoff_r7_any": handoff_r7_pending,
         "final_has_round6": "round6" in final.lower(),
         "final_round6_pass_with_findings": "PASS_WITH_FINDINGS" in final,
         "final_round7_lines": final_r7_lines,
         "final_round7_pending_ok": final_r7_pending,
         "final_records_round7_pass_and_fix_status": final_records_round7_pass,
         "final_points_to_round7_review": final_points_to_round7_review,
         "final_final_seal_still_pending_ok": final_final_seal_still_pending,
         "final_stale_round5_ref_in_round7_line": final_stale_round5_ref,
         "final_stale_pending_round6_lines": final_r6_pending_lines},
        failed=not (
            ("Round6" in handoff or "round6" in handoff)
            and "PASS_WITH_FINDINGS" in handoff
            and "待 round7" in handoff
            and "round6" in final.lower()
            and "PASS_WITH_FINDINGS" in final
            and final_r7_pending
            and final_records_round7_pass
            and final_points_to_round7_review
            and final_final_seal_still_pending
            and not final_stale_round5_ref
            and not final_stale_round6_pending
        ),
    )

    # --- stale 21-condition scan (same as round6)
    stale21: list[str] = []
    for dp, dn, fn in os.walk(REAL_ROOT):
        rel_dir = os.path.relpath(dp, REAL_ROOT).replace("\\", "/")
        if rel_dir != "." and rel_dir.split("/")[0] in ("second-seat", "seal", "tmp"):
            dn[:] = []
            continue
        for f in fn:
            if not f.lower().endswith((".md", ".json", ".txt", ".tsv")):
                continue
            p = Path(dp) / f
            rel = p.relative_to(REAL_ROOT).as_posix()
            if rel.startswith(("seal/", "tmp/", "second-seat/")):
                continue
            try:
                text = p.read_text(encoding="utf-8", errors="ignore")
            except Exception:  # noqa: BLE001
                continue
            for i, line in enumerate(text.splitlines(), 1):
                if "剩 21" in line or "21 條件" in line or "21 conditions" in line.lower():
                    stale21.append(f"{rel}:{i}")
    usage = (REAL_ROOT / "deliverables" / "mvp" / "MVP-USAGE.md").read_text(encoding="utf-8")
    looplog = (REAL_ROOT / "LOOP-LOG.md").read_text(encoding="utf-8")
    add(
        "R7-D04", "docs_honesty", "No stale '21 conditions' claim; usage/loop-log state 25 conditions",
        "baseline", "docs scan for stale 21-condition claims",
        "no stale '剩 21/21 條件/21 conditions' anywhere in subject docs; usage says 剩 25 條件; loop log says 25 條件",
        True,
        {"stale_21_hits": stale21,
         "usage_has_25": "剩 25 條件" in usage,
         "usage_original_21_explainer": "原 21 項判準未增刪" in usage,
         "looplog_has_25": "25 條件" in looplog,
         "looplog_explainer_21_plus_4": "原 21＋4" in looplog},
        failed=not (not stale21 and "剩 25 條件" in usage and "25 條件" in looplog),
    )


# --------------------------------------------------------------------------- live journal/evidence cases
def live_cases(td: Path) -> None:
    src = REAL_ROOT / "state" / "journal.sqlite"
    src_sha = sha256_file(src)
    jcopy = td / "journal-copy.sqlite"
    shutil.copy2(src, jcopy)
    con = sqlite3.connect("file:" + str(jcopy) + "?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    rows = [dict(r) for r in con.execute("SELECT * FROM events ORDER BY seq")]
    con.close()
    j = Journal(jcopy, ticket_id=TICKET, writer=False)
    try:
        replay = j.replay()
        open_wo = mvp_mod.open_mvp_work_orders(j)
        cards = mvp_mod.board_projection(j)["cards"]
        summary = mvp_mod.mvp_journal_summary(j)
        all_events = [dict(r) for r in j.events()]
    finally:
        j.close()

    seqs = [int(r["seq"]) for r in rows]
    add(
        "R7-L01", "mvp_journal_live", "Live journal chain intact (seq 68, chain_ok true)",
        "baseline", "state/journal.sqlite (via byte-identical temp copy)",
        "68 rows, seq 1..68, replay chain_ok=true, hash_errors=[], live journal sha256 unchanged 3ae41a45...",
        True,
        {"live_journal_sha256": src_sha, "row_count": len(rows),
         "seq_min": min(seqs), "seq_max": max(seqs),
         "chain_ok": replay.get("chain_ok"), "hash_errors": replay.get("hash_errors"),
         "inflight": replay.get("inflight")},
        failed=not (len(rows) == 68 and seqs == list(range(1, 69))
                    and replay.get("chain_ok") is True and replay.get("hash_errors") == []
                    and src_sha == "3ae41a45fc3ce76f92b1c8e8145ed7ab6e39ef3471c6090594287d3cb945e597"),
    )
    add(
        "R7-L02", "mvp_journal_live", "No open MVP work orders remain",
        "baseline", "mvp.open_mvp_work_orders(live journal temp copy)",
        "open_mvp_work_orders == []",
        True,
        {"open_mvp_work_orders": open_wo, "summary_open": summary.get("open_mvp_work_orders")},
        failed=not (open_wo == [] and summary.get("open_mvp_work_orders") == []),
    )
    c1, c2 = cards.get("CARD-MVP-001") or {}, cards.get("CARD-MVP-002") or {}
    add(
        "R7-L03", "mvp_journal_live", "Board projection: CARD-MVP-001 BLOCKED, CARD-MVP-002 DONE/CLOSE_CARD",
        "baseline", "mvp.board_projection(live journal temp copy)",
        "CARD-MVP-001 BLOCKED with no schedule; CARD-MVP-002 DONE, schedule CLOSE_CARD, reply COMPLETED, owner-approved",
        True,
        {"card_001": {k: c1.get(k) for k in ("work_order_id", "card_status", "schedule_action", "owner_approval_id")},
         "card_002": {k: c2.get(k) for k in ("work_order_id", "card_status", "schedule_action", "reply_status",
                                              "owner_approved", "owner_approval_id", "dispatch_id", "reconciled")}},
        failed=not (c1.get("card_status") == "BLOCKED" and c1.get("schedule_action") is None
                    and c2.get("card_status") == "DONE" and c2.get("schedule_action") == "CLOSE_CARD"
                    and c2.get("reply_status") == "COMPLETED" and c2.get("owner_approved") is True
                    and c2.get("dispatch_id") == "ctx_2de0700b0b3f"),
    )

    dispatched = [r for r in all_events if r["event_type"] == "DISPATCH_DISPATCHED"]
    disp_payloads = [pj(r) for r in dispatched]
    add(
        "R7-L04", "mvp_journal_live", "Exactly one real dispatch: ctx_2de0700b0b3f on WO-002/CARD-MVP-002; attempt-1 never dispatched",
        "baseline", "live journal DISPATCH_DISPATCHED rows",
        "one DISPATCH_DISPATCHED with dispatch_id ctx_2de0700b0b3f, wo WO-MVP-2026-12-29-002, card CARD-MVP-002, owner_approved true + at; none for WO-001",
        True,
        {"dispatched_count": len(dispatched),
         "dispatch_ids": [p.get("dispatch_id") for p in disp_payloads],
         "work_orders": [r.get("work_order_id") for r in dispatched],
         "board_cards": [p.get("board_card_id") for p in disp_payloads],
         "owner_approved": [p.get("owner_approved") for p in disp_payloads],
         "owner_approved_at": [p.get("owner_approved_at") for p in disp_payloads],
         "owner_approval_ids": [p.get("owner_approval_id") for p in disp_payloads],
         "attempt1_dispatched": any(r.get("work_order_id") == "WO-MVP-2026-12-29-001" for r in dispatched)},
        failed=not (len(dispatched) == 1
                    and disp_payloads[0].get("dispatch_id") == "ctx_2de0700b0b3f"
                    and dispatched[0].get("work_order_id") == "WO-MVP-2026-12-29-002"
                    and disp_payloads[0].get("board_card_id") == "CARD-MVP-002"
                    and disp_payloads[0].get("owner_approved") is True
                    and disp_payloads[0].get("owner_approval_id") == "OWNER-APPROVAL-2026-12-29-MVP-002"
                    and not any(r.get("work_order_id") == "WO-MVP-2026-12-29-001" for r in dispatched)),
    )

    last = rows[-1]
    last_p = pj(last)
    add(
        "R7-L05", "mvp_journal_live", "Seq 68 DISPATCH_RECONCILED closes attempt-1 read-only (never redispatched)",
        "baseline", "live journal seq 68",
        "event_type DISPATCH_RECONCILED; mvp true; WO-001/CARD-MVP-001; resolution REFUSED_BEFORE_START_CONFIRMED; "
        "release_seat true; not_dispatched_confirmed true; redispatch_count 0; source reconcile_l1",
        True,
        {"seq": last["seq"], "event_type": last["event_type"], "src_source": last.get("source"),
         "work_order_id": last.get("work_order_id"),
         "mvp": last_p.get("mvp"), "board_card_id": last_p.get("board_card_id"),
         "resolution": last_p.get("resolution"), "release_seat": last_p.get("release_seat"),
         "not_dispatched_confirmed": last_p.get("not_dispatched_confirmed"),
         "redispatch_count": last_p.get("redispatch_count")},
        failed=not (last["seq"] == 68 and last["event_type"] == "DISPATCH_RECONCILED"
                    and last.get("work_order_id") == "WO-MVP-2026-12-29-001"
                    and last.get("source") == "reconcile_l1"
                    and last_p.get("mvp") is True
                    and last_p.get("board_card_id") == "CARD-MVP-001"
                    and last_p.get("resolution") == "REFUSED_BEFORE_START_CONFIRMED"
                    and last_p.get("release_seat") is True
                    and last_p.get("not_dispatched_confirmed") is True
                    and last_p.get("redispatch_count") == 0),
    )

    handoff = (REAL_ROOT / "HANDOFF.md").read_text(encoding="utf-8")
    eg_text = (REAL_ROOT / "EXIT-GATE.json").read_text(encoding="utf-8")
    add(
        "R7-L06", "mvp_journal_live", "replay().indeterminate still lists reconciled attempt-1 action (fail-closed projection) and is disclosed",
        "R6-F-06", "journal.replay() on live journal temp copy + disclosure check",
        "replay.indeterminate == ['dispatch:WO-MVP-2026-12-29-001:a1']; terminal_by_action shows reconciled/indeterminate; "
        "disclosure of R6-F-06 present in HANDOFF.md and EXIT-GATE.json",
        True,
        {"indeterminate": replay.get("indeterminate"),
         "terminal_by_action": replay.get("terminal_by_action"),
         "handoff_r6f06_disclosed": "R6-F-06" in handoff,
         "exit_gate_r6f06_disclosed": ("R6-F-06" in eg_text) and ("indeterminate" in eg_text.lower())},
        failed=not (replay.get("indeterminate") == ["dispatch:WO-MVP-2026-12-29-001:a1"]
                    and replay.get("inflight") == []
                    and "R6-F-06" in handoff and "R6-F-06" in eg_text),
    )

    fc = read_json(REAL_ROOT / "evidence" / "11-MVP-FULL-CHAIN.json")
    dlv = REAL_ROOT / "mvp" / "work" / "MVP-001-DELIVERABLE.md"
    dlv_sha = sha256_file(dlv)
    add(
        "R7-L07", "mvp_evidence_live", "evidence/11-MVP-FULL-CHAIN matches live journal and deliverable single-hash digest",
        "baseline", "evidence/11-MVP-FULL-CHAIN.json + mvp/work/MVP-001-DELIVERABLE.md",
        "ok true; dispatch_id ctx_2de0700b0b3f; reply COMPLETED; deliverable digest == sha256(file bytes); journal_chain_ok true; TEST_ENV_ONLY",
        True,
        {"ok": fc.get("ok"), "phase": fc.get("phase"), "dispatch_id": fc.get("dispatch_id"),
         "board_card_id": fc.get("board_card_id"), "work_order_id": fc.get("work_order_id"),
         "reply_status": (fc.get("reply") or {}).get("reply_status"),
         "deliverable_chars": (fc.get("deliverable") or {}).get("char_count"),
         "evidence_digest": (fc.get("deliverable") or {}).get("sha256"),
         "disk_digest": "sha256:" + dlv_sha,
         "digest_matches_file_bytes": (fc.get("deliverable") or {}).get("sha256") == "sha256:" + dlv_sha,
         "journal_chain_ok": fc.get("journal_chain_ok"),
         "claim_ceiling": fc.get("claim_ceiling"),
         "host_authenticity_verified": fc.get("host_authenticity_verified")},
        failed=not (fc.get("ok") is True and fc.get("phase") == "FINISHED"
                    and fc.get("dispatch_id") == "ctx_2de0700b0b3f"
                    and fc.get("board_card_id") == "CARD-MVP-002"
                    and fc.get("work_order_id") == "WO-MVP-2026-12-29-002"
                    and (fc.get("reply") or {}).get("reply_status") == "COMPLETED"
                    and (fc.get("deliverable") or {}).get("sha256") == "sha256:" + dlv_sha
                    and fc.get("journal_chain_ok") is True
                    and fc.get("claim_ceiling") == "TEST_ENV_ONLY"
                    and fc.get("host_authenticity_verified") is False),
    )

    res = read_json(REAL_ROOT / "evidence" / "11-MVP-ATTEMPT1-L1-RESOLUTION.json")
    add(
        "R7-L08", "mvp_evidence_live", "evidence/11-MVP-ATTEMPT1-L1-RESOLUTION matches seq 68 reconciliation",
        "baseline", "evidence/11-MVP-ATTEMPT1-L1-RESOLUTION.json",
        "ok true; event_seq 68; work_order WO-001; card CARD-MVP-001; resolution REFUSED_BEFORE_START_CONFIRMED; open_mvp_work_orders_after []",
        True,
        {"ok": res.get("ok"), "event_seq": res.get("event_seq"),
         "work_order_id": res.get("work_order_id"), "board_card_id": res.get("board_card_id"),
         "resolution": res.get("resolution"), "open_after": res.get("open_mvp_work_orders_after"),
         "journal_chain_ok": res.get("journal_chain_ok")},
        failed=not (res.get("ok") is True and res.get("event_seq") == 68
                    and res.get("work_order_id") == "WO-MVP-2026-12-29-001"
                    and res.get("board_card_id") == "CARD-MVP-001"
                    and res.get("resolution") == "REFUSED_BEFORE_START_CONFIRMED"
                    and res.get("open_mvp_work_orders_after") == []
                    and res.get("journal_chain_ok") is True),
    )

    # --- activation gate untouched (quick baseline)
    crit_sha = sha256_file(REAL_ROOT / "config" / "activation-criteria.json")
    ev08 = read_json(REAL_ROOT / "evidence" / "08-ACTIVATION-GATE.json")
    eg = read_json(REAL_ROOT / "EXIT-GATE.json")
    rem = ev08.get("remaining_conditions") or []
    stale = [c for c in rem if str(c).endswith("EVIDENCE_STALE_OR_INVALID")]
    eg_act = eg.get("activation_state") or {}
    add(
        "R7-L09", "activation_gate", "Activation gate untouched: criteria sha pinned, COMPOSITE_SHADOW enabled=false, 25 conditions",
        "baseline", "config/activation-criteria.json + evidence/08 + EXIT-GATE activation_state",
        "criteria sha 2d5a3207...; evidence/08 COMPOSITE_SHADOW/enabled=false/25 remaining (4 TS evidence-stale); EXIT-GATE agrees; MVP does not claim activation passed",
        True,
        {"criteria_sha256": crit_sha, "evidence08_criteria_sha": ev08.get("criteria_sha256"),
         "evidence08_mode": ev08.get("mode"), "evidence08_enabled": ev08.get("enabled"),
         "remaining_count": len(rem), "stale_count": len(stale),
         "exit_gate_mode": eg_act.get("mode"), "exit_gate_enabled": eg_act.get("enabled"),
         "exit_gate_remaining": eg_act.get("remaining_conditions_count"),
         "mvp_not_claimed_passed": (eg.get("mvp_mode") or {}).get("activation_gate_not_claimed_passed")},
        failed=not (crit_sha == EXPECTED_CRITERIA_SHA
                    and ev08.get("criteria_sha256") == EXPECTED_CRITERIA_SHA
                    and ev08.get("mode") == "COMPOSITE_SHADOW" and ev08.get("enabled") is False
                    and len(rem) == 25 and len(stale) == 4
                    and eg_act.get("mode") == "COMPOSITE_SHADOW" and eg_act.get("enabled") is False
                    and eg_act.get("remaining_conditions_count") == 25
                    and (eg.get("mvp_mode") or {}).get("activation_gate_not_claimed_passed") is True),
    )

    # --- evidence/11 kill switch + UX evidence link to journal rows
    ks = read_json(REAL_ROOT / "evidence" / "11-MVP-KILL-SWITCH.json")
    ux = read_json(REAL_ROOT / "evidence" / "11-MVP-UX-METRICS.json")
    event_ids = {r["event_id"] for r in all_events}
    ux_rows = [r for r in all_events if r["event_type"] == "MVP_UX_METRICS"]
    add(
        "R7-L10", "mvp_evidence_live", "Kill-switch and UX evidence link back to live journal events",
        "baseline", "evidence/11-MVP-KILL-SWITCH.json + evidence/11-MVP-UX-METRICS.json",
        "kill-switch ok true, dispatcher_called_count 0, event id in journal; UX event id in journal with same work order/card",
        True,
        {"kill_ok": ks.get("ok"), "kill_event_in_journal": ks.get("kill_switch_event_id") in event_ids,
         "kill_dispatcher_calls": ks.get("dispatcher_called_count"),
         "kill_gate_after": (ks.get("gate_after_kill") or {}).get("code"),
         "ux_event_in_journal": ux.get("ux_event_id") in event_ids,
         "ux_work_order": ux.get("work_order_id"), "ux_card": ux.get("board_card_id"),
         "ux_journal_row_count": len(ux_rows),
         "ux_metrics_match": (len(ux_rows) == 1
                              and pj(ux_rows[0]).get("redispatch_count") == (ux.get("ux_metrics") or {}).get("redispatch_count"))},
        failed=not (ks.get("ok") is True and ks.get("kill_switch_event_id") in event_ids
                    and ks.get("dispatcher_called_count") == 0
                    and (ks.get("gate_after_kill") or {}).get("code") == "MVP_KILL_SWITCH_LATCHED"
                    and ux.get("ux_event_id") in event_ids
                    and ux.get("work_order_id") == "WO-MVP-2026-12-29-002"
                    and ux.get("board_card_id") == "CARD-MVP-002"
                    and len(ux_rows) == 1),
    )


# --------------------------------------------------------------------------- round6 fix cases (R6-F-01, F-05)
def dispatch_cli_case(td: Path, sandbox: Path, *, case_id: str, category: str, name: str,
                      extra_args: list[str], expected_code: str | None, expect_reject: bool,
                      finding_ref: str) -> None:
    root = prep_root(td, sandbox, name)
    extra_args = [str(Path(a.replace("__CASE_ROOT__", str(root)))) for a in extra_args]
    wo, card, aid = "WO-MVP-R7-901", "CARD-MVP-901", "OWNER-APPROVAL-2026-12-29-R7-901"
    ts = utc_now_iso(-30)
    seed_journal(root, enable=True, approvals=[{"wo": wo, "card": card, "aid": aid, "approved_at": ts}])
    order_path = write_order(root, mk_order(wo=wo, card=card, aid=aid, approved_at=ts))
    before_n = sqlite_count(root)
    mod = load_courier(root)
    calls: list[list[str]] = []
    mod._run_orca = lambda args, timeout=300: (calls.append(list(args)) or orca_ok())
    argv = ["dispatch", "--work-order-file", str(order_path),
            "--seat-spec-file", "mvp/seat-specs/MVP-001-SEAT-SPEC.md"] + extra_args
    rc, out, parsed, exit_msg = run_cli(mod, argv)
    rows = sqlite_rows(root)
    new_rows = rows[before_n:]
    new_events = [r["event_type"] for r in new_rows]
    code = (parsed or {}).get("code") if isinstance(parsed, dict) else None
    orca_args = calls[0] if calls else []
    expected_workdir = "path:" + str((root / "mvp" / "work").resolve())
    observed = {
        "rc": rc, "code": code, "exit_msg": exit_msg,
        "orca_calls": len(calls),
        "orca_agent_arg": arg_after(orca_args, "--agent"),
        "orca_worktree_arg": arg_after(orca_args, "--worktree"),
        "expected_workdir": expected_workdir,
        "orca_from_arg": arg_after(orca_args, "--from"),
        "new_journal_events": new_events,
        "new_rows_count": len(new_rows),
        "dispatched_event_owner": next(
            ({k: pj(r).get(k) for k in ("owner_approved", "owner_approved_at", "owner_approval_id")}
             for r in new_rows if r["event_type"] == "DISPATCH_DISPATCHED"), None),
        "board_update_owner": next(
            ({k: pj(r).get(k) for k in ("owner_approved", "owner_approved_at", "owner_approval_id")}
             for r in new_rows if r["event_type"] == "MVP_BOARD_CARD_UPDATED"), None),
        "seat_started_owner": next(
            ({k: pj(r).get(k) for k in ("owner_approved", "owner_approved_at", "owner_approval_id")}
             for r in new_rows if r["event_type"] == "MVP_SEAT_STARTED"), None),
    }
    if expect_reject:
        failed = not (rc == 2 and len(calls) == 0 and len(new_rows) == 0
                      and (expected_code is None or code == expected_code))
    else:
        failed = not (rc == 0 and len(calls) == 1
                      and "DISPATCH_DISPATCHED" in new_events
                      and observed["orca_agent_arg"] == "codex"
                      and observed["orca_worktree_arg"] == expected_workdir
                      and observed["dispatched_event_owner"] is not None
                      and observed["dispatched_event_owner"].get("owner_approved") is True
                      and observed["board_update_owner"].get("owner_approved") is True
                      and observed["seat_started_owner"].get("owner_approved") is True)
    add(
        case_id, category, f"CLI dispatch: {name}", finding_ref,
        " ".join(argv[2:]) if len(argv) > 2 else "defaults",
        (f"rejected before Orca with {expected_code}; dispatcher/Orca 0 calls; 0 journal events") if expect_reject
        else "accepted with rc=0; agent=codex; worktree=path:<ROOT>/mvp/work; owner provenance on dispatched/board/seat events",
        expect_reject, observed, failed,
    )


def cli_override_cases(td: Path, sandbox: Path) -> None:
    # --- R6-F-01: --agent allowlist (empty string must be rejected)
    dispatch_cli_case(td, sandbox, case_id="R7-C01", category="mvp_cli_override",
                      name="dispatch_agent_empty_string", extra_args=["--agent", ""],
                      expected_code="MVP_AGENT_OVERRIDE_REJECTED", expect_reject=True,
                      finding_ref="R6-F-01")
    dispatch_cli_case(td, sandbox, case_id="R7-C02", category="mvp_cli_override",
                      name="dispatch_agent_non_codex", extra_args=["--agent", "claude"],
                      expected_code="MVP_AGENT_OVERRIDE_REJECTED", expect_reject=True,
                      finding_ref="R5-F-01")
    dispatch_cli_case(td, sandbox, case_id="R7-C03", category="mvp_cli_override",
                      name="dispatch_agent_codex_control", extra_args=["--agent", "codex"],
                      expected_code=None, expect_reject=False, finding_ref="R6-F-01")

    # --- R6-F-05: logical partition alias accepted; external workdir still rejected
    dispatch_cli_case(td, sandbox, case_id="R7-C04", category="mvp_cli_workdir",
                      name="dispatch_workdir_logical_alias", extra_args=["--workdir", "segment2/mvp/work"],
                      expected_code=None, expect_reject=False, finding_ref="R6-F-05")
    dispatch_cli_case(td, sandbox, case_id="R7-C05", category="mvp_cli_workdir",
                      name="dispatch_workdir_absolute_partition",
                      extra_args=["--workdir", "__CASE_ROOT__/mvp/work"],
                      expected_code=None, expect_reject=False, finding_ref="R6-F-05")
    outside = td / "outside_workdir_r7"
    outside.mkdir(parents=True, exist_ok=True)
    dispatch_cli_case(td, sandbox, case_id="R7-C06", category="mvp_cli_workdir",
                      name="dispatch_workdir_outside", extra_args=["--workdir", str(outside)],
                      expected_code="MVP_WORKDIR_OVERRIDE_REJECTED", expect_reject=True,
                      finding_ref="R5-F-01")
    dispatch_cli_case(td, sandbox, case_id="R7-C07", category="mvp_cli_workdir",
                      name="dispatch_workdir_relative_other", extra_args=["--workdir", "mvp/other"],
                      expected_code="MVP_WORKDIR_OVERRIDE_REJECTED", expect_reject=True,
                      finding_ref="R5-F-01")
    dispatch_cli_case(td, sandbox, case_id="R7-C08", category="mvp_cli_override",
                      name="dispatch_seat_spec_outside", extra_args=["--seat-spec-file", "config/mvp-mode.json"],
                      expected_code="MVP_SEAT_SPEC_PATH_REJECTED", expect_reject=True,
                      finding_ref="R5-F-01")
    dispatch_cli_case(td, sandbox, case_id="R7-C09", category="mvp_cli_override",
                      name="dispatch_seat_spec_dotdot",
                      extra_args=["--seat-spec-file", "mvp/seat-specs/../../config/mvp-mode.json"],
                      expected_code="MVP_SEAT_SPEC_PATH_REJECTED", expect_reject=True,
                      finding_ref="R5-F-01")
    dispatch_cli_case(td, sandbox, case_id="R7-C10", category="mvp_cli_override",
                      name="dispatch_from_handle_foreign",
                      extra_args=["--from-handle", "term_foreign-handle-0000"],
                      expected_code="MVP_FROM_HANDLE_OVERRIDE_REJECTED", expect_reject=True,
                      finding_ref="R5-F-01")


# --------------------------------------------------------------------------- R6-F-02 approve cases
def approve_cases(td: Path, sandbox: Path) -> None:
    wo, card, aid = "WO-MVP-R7-801", "CARD-MVP-801", "OWNER-APPROVAL-2026-12-29-R7-801"
    ts = "2026-12-29T20:05:00+08:00"
    root = prep_root(td, sandbox, "approve_binding")
    order_path = write_order(root, mk_order(wo=wo, card=card, aid=aid, approved_at=ts))
    mod = load_courier(root)
    apath = root / "mvp" / "approvals" / f"{aid}.json"

    def do_approve(order_file: Path, *, ref: str, when: str, source: str) -> tuple[int, Any]:
        rc, out, parsed, exit_msg = run_cli(mod, [
            "approve", "--work-order-file", str(order_file), "--owner-approval-id", aid,
            "--owner-approved-at", when, "--owner-directive-ref", ref, "--source", source,
        ])
        return rc, parsed if isinstance(parsed, dict) else {"raw": out.strip()[:200], "exit_msg": exit_msg}

    # initial approve (control)
    rc0, p0 = do_approve(order_path, ref=REF_PRIMARY, when=ts, source="owner")
    order_bytes0 = order_path.read_bytes()
    evidence_bytes0 = apath.read_bytes()
    ap_rows0 = [r for r in sqlite_rows(root) if r["event_type"] == "MVP_OWNER_APPROVAL"]
    add(
        "R7-C11", "mvp_approval_cli", "approve initial binds owner approval in journal + order + evidence",
        "R5-F-10", "approve --owner-approval-id ... --owner-directive-ref primary",
        "rc=0; one MVP_OWNER_APPROVAL row with directive ref primary; order file owner_approved true; evidence JSON written",
        False,
        {"rc": rc0, "approval_rows": len(ap_rows0),
         "journal_directive_ref": pj(ap_rows0[-1]).get("owner_directive_ref") if ap_rows0 else None,
         "order_owner_approved": json.loads(order_bytes0.decode("utf-8")).get("owner_approved"),
         "evidence_exists": apath.is_file(),
         "evidence_directive_ref": json.loads(evidence_bytes0.decode("utf-8")).get("owner_directive_ref")},
        failed=not (rc0 == 0 and len(ap_rows0) == 1 and apath.is_file()
                    and pj(ap_rows0[-1]).get("owner_directive_ref") == REF_PRIMARY
                    and json.loads(evidence_bytes0.decode("utf-8")).get("owner_directive_ref") == REF_PRIMARY),
    )

    # R6-F-02: same 4 binding fields, different --owner-directive-ref
    rc1, p1 = do_approve(order_path, ref=REF_OTHER, when=ts, source="owner")
    ap_rows1 = [r for r in sqlite_rows(root) if r["event_type"] == "MVP_OWNER_APPROVAL"]
    mism = p1.get("mismatched_fields") if isinstance(p1, dict) else None
    add(
        "R7-C12", "mvp_approval_cli", "approve rerun with identical 4 binding fields but different --owner-directive-ref is rejected",
        "R6-F-02", "approve rerun: same wo/card/spec/approved_at, --owner-directive-ref other",
        "rc=2; code OWNER_APPROVAL_ID_CONFLICT; mismatched_fields contains owner_directive_ref; order bytes + evidence bytes unchanged; journal still 1 approval row (directive ref primary)",
        True,
        {"rc": rc1, "code": p1.get("code"), "mismatched_fields": mism,
         "order_bytes_unchanged": order_path.read_bytes() == order_bytes0,
         "evidence_bytes_unchanged": apath.read_bytes() == evidence_bytes0,
         "approval_rows": len(ap_rows1),
         "journal_directive_ref": pj(ap_rows1[-1]).get("owner_directive_ref") if ap_rows1 else None},
        failed=not (rc1 == 2 and p1.get("code") == "OWNER_APPROVAL_ID_CONFLICT"
                    and isinstance(mism, list) and "owner_directive_ref" in mism
                    and order_path.read_bytes() == order_bytes0
                    and apath.read_bytes() == evidence_bytes0
                    and len(ap_rows1) == 1
                    and pj(ap_rows1[-1]).get("owner_directive_ref") == REF_PRIMARY),
    )

    # identical rerun (same directive ref) -> idempotent
    rc2, p2 = do_approve(order_path, ref=REF_PRIMARY, when=ts, source="owner")
    ap_rows2 = [r for r in sqlite_rows(root) if r["event_type"] == "MVP_OWNER_APPROVAL"]
    add(
        "R7-C13", "mvp_approval_cli", "approve identical rerun stays idempotent (rc 0, one row, bytes unchanged)",
        "R5-F-10", "approve rerun with identical 5 binding fields",
        "rc=0; journal still 1 approval row; order/evidence bytes unchanged",
        False,
        {"rc": rc2, "approval_rows": len(ap_rows2),
         "order_bytes_unchanged": order_path.read_bytes() == order_bytes0,
         "evidence_bytes_unchanged": apath.read_bytes() == evidence_bytes0},
        failed=not (rc2 == 0 and len(ap_rows2) == 1
                    and order_path.read_bytes() == order_bytes0
                    and apath.read_bytes() == evidence_bytes0),
    )

    # R5-F-10 regression: reuse same approval_id for a different work order/timestamp
    wo2, card2 = "WO-MVP-R7-802", "CARD-MVP-802"
    ts2 = "2026-12-29T20:06:00+08:00"
    order2_path = write_order(root, mk_order(wo=wo2, card=card2, aid=aid, approved_at=ts2),
                              name="order2.json")
    order2_bytes_before = order2_path.read_bytes()
    rc3, p3 = do_approve(order2_path, ref=REF_PRIMARY, when=ts2, source="owner")
    ap_rows3 = [r for r in sqlite_rows(root) if r["event_type"] == "MVP_OWNER_APPROVAL"]
    mism3 = p3.get("mismatched_fields") if isinstance(p3, dict) else None
    add(
        "R7-C14", "mvp_approval_cli", "approve reuse of approval_id with different work order/card/time rejected without rewriting files",
        "R5-F-10", "approve different wo/card/time with already-bound approval id",
        "rc=2; code OWNER_APPROVAL_ID_CONFLICT; mismatched_fields includes work_order_id/board_card_id/owner_approved_at; "
        "second order file + evidence + journal unchanged (1 row)",
        True,
        {"rc": rc3, "code": p3.get("code"), "mismatched_fields": mism3,
         "second_order_bytes_unchanged": order2_path.read_bytes() == order2_bytes_before,
         "evidence_bytes_unchanged": apath.read_bytes() == evidence_bytes0,
         "approval_rows": len(ap_rows3)},
        failed=not (rc3 == 2 and p3.get("code") == "OWNER_APPROVAL_ID_CONFLICT"
                    and isinstance(mism3, list)
                    and {"work_order_id", "board_card_id", "owner_approved_at"} <= set(mism3)
                    and order2_path.read_bytes() == order2_bytes_before
                    and apath.read_bytes() == evidence_bytes0
                    and len(ap_rows3) == 1),
    )

    # R6-F-02 adjacent residual probe: different --source with identical 5 binding fields
    rc4, p4 = do_approve(order_path, ref=REF_PRIMARY, when=ts, source="owner_directive")
    ap_rows4 = [r for r in sqlite_rows(root) if r["event_type"] == "MVP_OWNER_APPROVAL"]
    ev4 = json.loads(apath.read_bytes().decode("utf-8"))
    journal_source = ap_rows4[-1].get("source") if ap_rows4 else None
    j4 = open_journal(root / "state" / "journal.sqlite", writer=False)
    try:
        verify4 = mvp_mod.verify_owner_approval(
            j4, work_order_id=wo, spec_hash=SPEC_DEFAULT, board_card_id=card,
            owner_approval_id=aid, owner_approved_at=ts, max_age_seconds=10 ** 9)
    finally:
        j4.close()
    add(
        "R7-C15", "mvp_approval_cli", "R7-F-02 fix: approve rerun with same 5 binding fields but different --source keeps evidence approval_source == journal row source",
        "R6-F-02", "approve rerun identical fields, --source owner_directive (first was owner)",
        "rc=0 idempotent; evidence approval_source == journal row source ('owner'); order/evidence bytes unchanged; "
        "journal still 1 approval row and verify_owner_approval still ok (journal authoritative)",
        True,
        {"rc": rc4, "code": p4.get("code") if isinstance(p4, dict) else None,
         "evidence_approval_source": ev4.get("approval_source"),
         "journal_row_source": journal_source,
         "evidence_and_journal_agree": ev4.get("approval_source") == journal_source,
         "order_bytes_unchanged": order_path.read_bytes() == order_bytes0,
         "evidence_bytes_unchanged": apath.read_bytes() == evidence_bytes0,
         "approval_rows": len(ap_rows4),
         "verify_owner_approval_ok": verify4.get("ok")},
        failed=not (rc4 == 0
                    and ev4.get("approval_source") == journal_source == "owner"
                    and order_path.read_bytes() == order_bytes0
                    and apath.read_bytes() == evidence_bytes0
                    and len(ap_rows4) == 1
                    and verify4.get("ok") is True),
    )


# --------------------------------------------------------------------------- R6-F-03 / F-04 cases
def round6_static_and_finish_cases(td: Path, sandbox: Path, subject_info: dict[str, Any]) -> None:
    # --- R6-F-03: frozen double hash disclosed, files untouched, build_spec single-hashes
    note = read_json(REAL_ROOT / "governance" / "MVP-APPROVAL-PROVENANCE-NOTE.json")
    hfi = note.get("historical_frozen_work_order_input_digest") or {}
    disclosure = str(hfi.get("disclosure") or "")
    brief_path = REAL_ROOT / "mvp" / "work" / "inputs" / "MVP-001-BRIEF.md"
    brief_sha = sha256_file(brief_path)
    double = sha256_bytes(brief_sha.encode())
    wo1 = read_json(REAL_ROOT / "mvp" / "work-orders" / "WO-MVP-2026-12-29-001.json")
    wo2 = read_json(REAL_ROOT / "mvp" / "work-orders" / "WO-MVP-2026-12-29-002.json")
    wo1_in = (wo1.get("spec") or {}).get("inputs") or [{}]
    wo2_in = (wo2.get("spec") or {}).get("inputs") or [{}]
    entries_by_path = subject_info["entries_by_path"]
    wo1_sha = sha256_file(REAL_ROOT / "mvp" / "work-orders" / "WO-MVP-2026-12-29-001.json")
    wo2_sha = sha256_file(REAL_ROOT / "mvp" / "work-orders" / "WO-MVP-2026-12-29-002.json")
    add(
        "R7-C16", "mvp_governance", "R6-F-03: frozen WO input-brief double hash disclosed and frozen files untouched",
        "R6-F-03", "governance/MVP-APPROVAL-PROVENANCE-NOTE.json + mvp/work-orders/WO-*.json",
        "disclosure names old double hash c6549f80... and true file-bytes digest sha256:638575c1...; frozen_artifacts_not_edited true; "
        "WO-001/002 still embed c6549f80... and their sha256 match the REVIEW-SUBJECT entries (unmodified)",
        True,
        {"brief_sha256": brief_sha, "double_hash_of_hex": double,
         "disclosure_has_old": EXPECTED_DOUBLE_HASH in disclosure,
         "disclosure_has_true": EXPECTED_BRIEF_SHA in disclosure,
         "frozen_artifacts_not_edited": hfi.get("frozen_artifacts_not_edited"),
         "wo1_input_digest": wo1_in[0].get("sha256") if wo1_in else None,
         "wo2_input_digest": wo2_in[0].get("sha256") if wo2_in else None,
         "wo1_sha_matches_subject": wo1_sha == (entries_by_path.get("mvp/work-orders/WO-MVP-2026-12-29-001.json") or {}).get("sha256"),
         "wo2_sha_matches_subject": wo2_sha == (entries_by_path.get("mvp/work-orders/WO-MVP-2026-12-29-002.json") or {}).get("sha256")},
        failed=not (brief_sha == EXPECTED_BRIEF_SHA and double == EXPECTED_DOUBLE_HASH
                    and EXPECTED_DOUBLE_HASH in disclosure and EXPECTED_BRIEF_SHA in disclosure
                    and hfi.get("frozen_artifacts_not_edited") is True
                    and wo1_in and wo1_in[0].get("sha256") == "sha256:" + EXPECTED_DOUBLE_HASH
                    and wo2_in and wo2_in[0].get("sha256") == "sha256:" + EXPECTED_DOUBLE_HASH
                    and wo1_sha == (entries_by_path.get("mvp/work-orders/WO-MVP-2026-12-29-001.json") or {}).get("sha256")
                    and wo2_sha == (entries_by_path.get("mvp/work-orders/WO-MVP-2026-12-29-002.json") or {}).get("sha256")),
    )

    root = prep_root(td, sandbox, "build_spec_single_hash")
    rmfc = load_rmfc(root)
    spec = rmfc.build_spec()
    inputs0 = (spec.get("inputs") or [{}])[0]
    add(
        "R7-C17", "mvp_governance", "R6-F-03: run_mvp_full_chain.build_spec emits single-hash input brief digest",
        "R6-F-03", "build_spec() from sandbox copy",
        "spec.inputs[0].sha256 == 'sha256:638575c1...' (sha256 of brief bytes, not sha256 of hex)",
        False,
        {"spec_input_sha256": inputs0.get("sha256"), "expected": "sha256:" + brief_sha,
         "equals_double_hash": inputs0.get("sha256") == "sha256:" + double},
        failed=not (inputs0.get("sha256") == "sha256:" + EXPECTED_BRIEF_SHA),
    )

    # --- R6-F-04: run_mvp_full_chain.finish() propagates owner provenance to all lifecycle events
    root = prep_root(td, sandbox, "finish_owner_provenance")
    wo, card, aid = "WO-MVP-2026-12-29-002", "CARD-MVP-002", "OWNER-APPROVAL-2026-12-29-MVP-002"
    ts = utc_now_iso(-30)
    seed_journal(root, enable=True, approvals=[{"wo": wo, "card": card, "aid": aid, "approved_at": ts}])
    dlv = root / "mvp" / "work" / "MVP-001-DELIVERABLE.md"
    body = (
        "# MVP deliverable (round7 probe)\n\n## 六動詞對照\nprobe\n\n## MVP 使用三步\nprobe\n\n"
        "## 真門與限制\nprobe\n\n## 白話摘要\n" + ("probe " * 20) + "\n\nMVP-001-DELIVERABLE-SEAL: 2026-12-29T15:00:00Z\n"
    )
    dlv.write_text(body, encoding="utf-8")
    j = open_journal(root / "state" / "journal.sqlite", writer=True)
    try:
        mvp_mod.record_board_card_created(
            j, board_card_id=card, work_order_id=wo, category="MVP_CODEX_RESEARCH_DOC",
            spec_hash=SPEC_DEFAULT, title_digest="sha256:" + "a" * 64, requested_by="GENERAL_MANAGER")
        mvp_mod.record_board_update(
            j, board_card_id=card, work_order_id=wo, card_status="IN_PROGRESS",
            reason_code="DISPATCH_DISPATCHED", dispatch_id="ctx_r7_finish",
            owner_approved=True, owner_approved_at=ts, owner_approval_id=aid)
        mvp_mod.record_seat_started(
            j, board_card_id=card, work_order_id=wo, dispatch_id="ctx_r7_finish",
            seat_id="seat_mvp_codex_01", orca_task_id="task_r7_finish",
            orca_dispatch_id="ctx_r7_finish", seat_workdir=str(root / "mvp" / "work"),
            owner_approved=True, owner_approved_at=ts, owner_approval_id=aid)
    finally:
        j.close()
    state_path = root / "state" / "mvp-full-chain.json"
    state_path.write_text(json.dumps({
        "schema": "TRACK1-S2-MVP-FULL-CHAIN-STATE/1", "phase": "DISPATCHED",
        "dispatch_id": "ctx_r7_finish", "orca_task_id": "task_r7_finish",
        "orca_run_id": "run_r7_finish", "dispatched_at_utc": ts, "dispatcher_called": True,
    }, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    before_n = sqlite_count(root)
    rmfc = load_rmfc(root)
    rmfc._probe_worker = lambda *a, **k: {
        "worker_state": "settled",
        "worker_show": {"result": {"state": "settled"}},
        "task_list": {"rows": [{"id": "task_r7_finish", "status": "completed"}],
                      "task": {"id": "task_r7_finish", "status": "completed"}},
        "dispatch_show": {"result": {"dispatchId": "ctx_r7_finish", "state": "completed"}},
    }
    fin = rmfc.finish(max_wait_seconds=1, poll_interval=0.01)
    new_rows = sqlite_rows(root)[before_n:]
    lifecycle = {}
    for r in new_rows:
        p = pj(r)
        lifecycle.setdefault(r["event_type"], []).append({
            "owner_approved": p.get("owner_approved"),
            "owner_approved_at": p.get("owner_approved_at"),
            "owner_approval_id": p.get("owner_approval_id"),
        })
    wanted_types = ["MVP_REPLY_RECEIVED", "MVP_RECONCILED", "MVP_SCHEDULE_UPDATED",
                    "MVP_BOARD_CARD_UPDATED", "MVP_UX_METRICS"]
    all_prov_ok = True
    for t in wanted_types:
        rows_t = lifecycle.get(t) or []
        if not rows_t:
            all_prov_ok = False
            continue
        for rec in rows_t:
            if not (rec.get("owner_approved") is True and rec.get("owner_approved_at") == ts
                    and rec.get("owner_approval_id") == aid):
                all_prov_ok = False
    add(
        "R7-C18", "mvp_finish_provenance", "R6-F-04: run_mvp_full_chain.finish() propagates owner provenance to reply/reconcile/schedule/board/UX events",
        "R6-F-04", "run_mvp_full_chain.finish() on sandbox journal with faked _probe_worker",
        "finish ok true; MVP_REPLY_RECEIVED, MVP_RECONCILED, MVP_SCHEDULE_UPDATED, MVP_BOARD_CARD_UPDATED, MVP_UX_METRICS all carry "
        "owner_approved=true + owner_approved_at + owner_approval_id",
        False,
        {"finish_ok": fin.get("ok"), "finish_phase": fin.get("phase"),
         "schedule_action": (fin.get("schedule") or {}).get("action"),
         "new_event_types": [r["event_type"] for r in new_rows],
         "lifecycle_owner_fields": lifecycle,
         "all_lifecycle_events_carry_provenance": all_prov_ok},
        failed=not (fin.get("ok") is True and all_prov_ok
                    and (fin.get("schedule") or {}).get("action") == "CLOSE_CARD"),
    )


# --------------------------------------------------------------------------- round5 regression cases
def regression_cases(td: Path, sandbox: Path) -> None:
    # --- R5-F-05: request work_order_id traversal rejected with no files / events
    root = prep_root(td, sandbox, "req_traversal")
    mod = load_courier(root)
    bad_ids = ["../WO-R7-ESC", "..\\WO-R7-ESC", "WO/R7/ESC", "C:\\Temp\\WO-R7", "WO..R7"]
    per_id = []
    for i, bad in enumerate(bad_ids):
        order = mk_order(wo=bad, card=f"CARD-MVP-7{i:02d}",
                         aid=f"OWNER-APPROVAL-2026-12-29-R7-{i:02d}", approved_at=utc_now_iso(-30))
        p = root / "mvp" / "work-orders" / f"bad_{i}.json"
        p.write_text(json.dumps(order, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        before_files = files_under(root)
        before_n = sqlite_count(root)
        rc, out, parsed, exit_msg = run_cli(mod, ["request", "--work-order-file", str(p)])
        new_files = sorted(files_under(root) - before_files)
        new_events = sqlite_count(root) - before_n
        per_id.append({"work_order_id": bad, "rc": rc, "exit_msg": exit_msg,
                       "new_files": new_files, "new_journal_events": new_events})
    add(
        "R7-R01", "mvp_request_traversal", "R5-F-05 regression: request rejects traversal/absolute work_order_id before any write",
        "R5-F-05", "request with five unsafe work_order_id values",
        "every unsafe id rejected (rc != 0, WORK_ORDER_ID_INVALID); no envelope/board files created; no journal events",
        True,
        {"per_id": per_id},
        failed=not all(r["rc"] != 0 and r["new_journal_events"] == 0 and not r["new_files"]
                       and (r["exit_msg"] or "") == "WORK_ORDER_ID_INVALID" for r in per_id),
    )

    # --- R5-F-02 regression: indeterminate holds the seat; second approved order rejected without Orca
    root = prep_root(td, sandbox, "seat_hold")
    woA, cardA, aidA = "WO-MVP-R7-701", "CARD-MVP-701", "OWNER-APPROVAL-2026-12-29-R7-701"
    woB, cardB, aidB = "WO-MVP-R7-702", "CARD-MVP-702", "OWNER-APPROVAL-2026-12-29-R7-702"
    ts = utc_now_iso(-30)
    seed_journal(root, enable=True, approvals=[
        {"wo": woA, "card": cardA, "aid": aidA, "approved_at": ts},
        {"wo": woB, "card": cardB, "aid": aidB, "approved_at": ts},
    ])
    pathA = write_order(root, mk_order(wo=woA, card=cardA, aid=aidA, approved_at=ts))
    pathB = write_order(root, mk_order(wo=woB, card=cardB, aid=aidB, approved_at=ts))
    mod = load_courier(root)
    calls1: list[list[str]] = []
    mod._run_orca = lambda args, timeout=300: (
        calls1.append(list(args)) or FakeProc(1, "", "orca worker-start ambiguous failure"))
    before_n = sqlite_count(root)
    rc1, out1, p1, _ = run_cli(mod, ["dispatch", "--work-order-file", str(pathA),
                                      "--seat-spec-file", "mvp/seat-specs/MVP-001-SEAT-SPEC.md"])
    new1 = [r["event_type"] for r in sqlite_rows(root)[before_n:]]
    j = open_journal(root / "state" / "journal.sqlite", writer=False)
    try:
        open_after_first = mvp_mod.open_mvp_work_orders(j)
    finally:
        j.close()
    calls2: list[list[str]] = []
    mod._run_orca = lambda args, timeout=300: (calls2.append(list(args)) or orca_ok())
    before_n2 = sqlite_count(root)
    rc2, out2, p2, _ = run_cli(mod, ["dispatch", "--work-order-file", str(pathB),
                                      "--seat-spec-file", "mvp/seat-specs/MVP-001-SEAT-SPEC.md"])
    new2 = [r["event_type"] for r in sqlite_rows(root)[before_n2:]]
    add(
        "R7-R02", "mvp_one_at_a_time", "R5-F-02 regression: ambiguous dispatch holds the single seat; second approved order rejected without Orca",
        "R5-F-02", "dispatch WO-A with ambiguous Orca exit, then dispatch WO-B (both owner-approved)",
        "first dispatch rc=2 INDETERMINATE with INDETERMINATE_MARKED; open work orders == [WO-A]; second dispatch rc=2 "
        "MVP_ONE_AT_A_TIME_ACTIVE_WORK_ORDER, 0 Orca calls, no new events",
        True,
        {"first_rc": rc1, "first_code": (p1 or {}).get("code") if isinstance(p1, dict) else None,
         "first_new_events": new1, "open_after_first": open_after_first,
         "second_rc": rc2, "second_code": (p2 or {}).get("code") if isinstance(p2, dict) else None,
         "second_orca_calls": len(calls2), "second_new_events": new2},
        failed=not (rc1 == 2 and "INDETERMINATE_MARKED" in new1 and open_after_first == [woA]
                    and rc2 == 2 and (p2 or {}).get("code") == "MVP_ONE_AT_A_TIME_ACTIVE_WORK_ORDER"
                    and len(calls2) == 0 and set(new2) <= {"DISPATCH_REJECTED"}
                    and "DISPATCH_DISPATCHED" not in new2),
    )

    # --- R5-F-03 regression: complete with dropped && !recovered holds (no CLOSE_CARD) and seat stays held
    root = prep_root(td, sandbox, "complete_hold")
    woH, cardH, aidH = "WO-MVP-R7-711", "CARD-MVP-711", "OWNER-APPROVAL-2026-12-29-R7-711"
    woC, cardC, aidC = "WO-MVP-R7-712", "CARD-MVP-712", "OWNER-APPROVAL-2026-12-29-R7-712"
    seed_journal(root, enable=True, approvals=[
        {"wo": woH, "card": cardH, "aid": aidH, "approved_at": ts},
        {"wo": woC, "card": cardC, "aid": aidC, "approved_at": ts},
    ])
    hold_paths = ["segment2/mvp/work/MVP-R7-HOLD.md"]
    pathH = write_order(root, mk_order(wo=woH, card=cardH, aid=aidH, approved_at=ts, paths=hold_paths))
    pathC = write_order(root, mk_order(wo=woC, card=cardC, aid=aidC, approved_at=ts))
    mod = load_courier(root)
    mod._run_orca = lambda args, timeout=300: orca_ok("ctx_r7_hold", "task_r7_hold", "run_r7_hold")
    rc_d, out_d, p_d, _ = run_cli(mod, ["dispatch", "--work-order-file", str(pathH),
                                        "--seat-spec-file", "mvp/seat-specs/MVP-001-SEAT-SPEC.md"])
    did = (p_d or {}).get("dispatch_id") if isinstance(p_d, dict) else None
    (root / "mvp" / "work" / "MVP-R7-HOLD.md").write_text("# hold probe\n" + "x" * 100 + "\n", encoding="utf-8")
    mod._probe_worker = lambda *a, **k: {"task_list": {"rows": [], "task": None}, "dispatch_show": None}
    before_n = sqlite_count(root)
    rc_c, out_c, p_c, _ = run_cli(mod, ["complete", "--work-order-file", str(pathH),
                                        "--dispatch-id", str(did), "--max-wait", "1", "--poll-interval", "0.01"])
    new_events = [r["event_type"] for r in sqlite_rows(root)[before_n:]]
    j = open_journal(root / "state" / "journal.sqlite", writer=False)
    try:
        cards = mvp_mod.board_projection(j)["cards"]
        open_wo = mvp_mod.open_mvp_work_orders(j)
    finally:
        j.close()
    calls3: list[list[str]] = []
    mod._run_orca = lambda args, timeout=300: (calls3.append(list(args)) or orca_ok())
    rc_next, out_next, p_next, _ = run_cli(mod, ["dispatch", "--work-order-file", str(pathC),
                                                 "--seat-spec-file", "mvp/seat-specs/MVP-001-SEAT-SPEC.md"])
    add(
        "R7-R03", "mvp_reconcile_close", "R5-F-03 regression: complete dropped/unrecovered holds card BLOCKED, no CLOSE_CARD, seat stays held",
        "R5-F-03", "CLI complete with task-list and dispatch-show both unobserved after a dispatched order",
        "rc=2 MVP_RECONCILE_UNRECOVERED_HOLD; only reply + BLOCKED board update events; no MVP_RECONCILED/MVP_SCHEDULE_UPDATED; "
        "card stays BLOCKED; open work orders keeps WO; next dispatch rejected MVP_ONE_AT_A_TIME_ACTIVE_WORK_ORDER with 0 Orca calls",
        True,
        {"dispatch_rc": rc_d, "complete_rc": rc_c,
         "complete_code": (p_c or {}).get("code") if isinstance(p_c, dict) else None,
         "new_events": new_events,
         "hold_card_status": (cards.get(cardH) or {}).get("card_status"),
         "hold_card_schedule": (cards.get(cardH) or {}).get("schedule_action"),
         "open_wo_after_hold": open_wo,
         "next_dispatch_rc": rc_next,
         "next_dispatch_code": (p_next or {}).get("code") if isinstance(p_next, dict) else None,
         "next_orca_calls": len(calls3)},
        failed=not (rc_d == 0 and rc_c == 2
                    and (p_c or {}).get("code") == "MVP_RECONCILE_UNRECOVERED_HOLD"
                    and "MVP_RECONCILED" not in new_events and "MVP_SCHEDULE_UPDATED" not in new_events
                    and (cards.get(cardH) or {}).get("card_status") == "BLOCKED"
                    and woH in open_wo
                    and rc_next == 2
                    and (p_next or {}).get("code") == "MVP_ONE_AT_A_TIME_ACTIVE_WORK_ORDER"
                    and len(calls3) == 0),
    )

    # --- R5-F-04 / R5-F-11 regression: deliverable containment + single-hash digest
    root = prep_root(td, sandbox, "deliverable_containment")
    woD, cardD, aidD = "WO-MVP-R7-721", "CARD-MVP-721", "OWNER-APPROVAL-2026-12-29-R7-721"
    seed_journal(root, enable=True, approvals=[{"wo": woD, "card": cardD, "aid": aidD, "approved_at": ts}])
    deliv_paths = ["segment2/mvp/work/MVP-R7-DELIV.md"]
    pathD = write_order(root, mk_order(wo=woD, card=cardD, aid=aidD, approved_at=ts, paths=deliv_paths))
    mod = load_courier(root)
    mod._run_orca = lambda args, timeout=300: orca_ok("ctx_r7_deliv", "task_r7_deliv", "run_r7_deliv")
    rc_dd, out_dd, p_dd, _ = run_cli(mod, ["dispatch", "--work-order-file", str(pathD),
                                           "--seat-spec-file", "mvp/seat-specs/MVP-001-SEAT-SPEC.md"])
    did_d = (p_dd or {}).get("dispatch_id") if isinstance(p_dd, dict) else None
    outside_file = td / "outside_deliverable_r7.md"
    outside_file.write_text("outside content\n", encoding="utf-8")
    before_n = sqlite_count(root)
    rc_out, out_out, p_out, _ = run_cli(mod, [
        "complete", "--work-order-file", str(pathD), "--dispatch-id", str(did_d),
        "--max-wait", "1", "--poll-interval", "0.01", "--deliverable", str(outside_file)])
    ev_out = sqlite_count(root) - before_n
    (root / "mvp" / "work" / "UNDECLARED.md").write_text("undeclared\n", encoding="utf-8")
    before_n2 = sqlite_count(root)
    rc_und, out_und, p_und, _ = run_cli(mod, [
        "complete", "--work-order-file", str(pathD), "--dispatch-id", str(did_d),
        "--max-wait", "1", "--poll-interval", "0.01", "--deliverable", "segment2/mvp/work/UNDECLARED.md"])
    ev_und = sqlite_count(root) - before_n2
    add(
        "R7-R04", "mvp_deliverable", "R5-F-04 regression: complete rejects out-of-partition and undeclared deliverables before any journal write",
        "R5-F-04", "CLI complete with --deliverable outside mvp/work, then undeclared in-partition file",
        "outside -> rc=2 DELIVERABLE_OUTSIDE_MVP_PARTITION, 0 events; undeclared -> rc=2 DELIVERABLE_PATH_NOT_DECLARED, 0 events",
        True,
        {"outside_rc": rc_out, "outside_code": (p_out or {}).get("code") if isinstance(p_out, dict) else None,
         "outside_new_events": ev_out,
         "undeclared_rc": rc_und, "undeclared_code": (p_und or {}).get("code") if isinstance(p_und, dict) else None,
         "undeclared_new_events": ev_und},
        failed=not (rc_out == 2 and (p_out or {}).get("code") == "DELIVERABLE_OUTSIDE_MVP_PARTITION"
                    and ev_out == 0
                    and rc_und == 2 and (p_und or {}).get("code") == "DELIVERABLE_PATH_NOT_DECLARED"
                    and ev_und == 0),
    )

    # deliverable success path: single-hash digest, logical path, CLOSE_CARD/DONE
    dfile = root / "mvp" / "work" / "MVP-R7-DELIV.md"
    dbytes = ("# R7 deliverable\n" + "y" * 120 + "\n").encode("utf-8")
    dfile.write_bytes(dbytes)
    single_hash = "sha256:" + sha256_bytes(dbytes)
    double_hash = "sha256:" + sha256_bytes(sha256_bytes(dbytes).encode())
    mod._probe_worker = lambda *a, **k: {
        "task_list": {"rows": [{"id": "task_r7_deliv", "status": "completed"}],
                      "task": {"id": "task_r7_deliv", "status": "completed"}},
        "dispatch_show": {"result": {"dispatchId": str(did_d), "state": "completed"}},
    }
    before_n3 = sqlite_count(root)
    rc_ok, out_ok, p_ok, _ = run_cli(mod, [
        "complete", "--work-order-file", str(pathD), "--dispatch-id", str(did_d),
        "--task-id", "task_r7_deliv", "--run-id", "run_r7_deliv",
        "--max-wait", "1", "--poll-interval", "0.01"])
    rows_after = sqlite_rows(root)[before_n3:]
    reply_row = next((r for r in rows_after if r["event_type"] == "MVP_REPLY_RECEIVED"), None)
    sched_row = next((r for r in rows_after if r["event_type"] == "MVP_SCHEDULE_UPDATED"), None)
    reply_p = pj(reply_row) if reply_row else {}
    j = open_journal(root / "state" / "journal.sqlite", writer=False)
    try:
        cards_after = mvp_mod.board_projection(j)["cards"]
        open_after = mvp_mod.open_mvp_work_orders(j)
    finally:
        j.close()
    add(
        "R7-R05", "mvp_deliverable", "R5-F-11 regression: complete records single-hash deliverable digest, logical path, CLOSE_CARD/DONE",
        "R5-F-11", "CLI complete with declared deliverable present and worker observed",
        "rc=0; reply deliverable_paths == ['segment2/mvp/work/MVP-R7-DELIV.md']; deliverable_digest == sha256(file bytes) "
        "(not double hash); schedule CLOSE_CARD; card DONE; open work orders []",
        False,
        {"complete_rc": rc_ok,
         "reply_digest": reply_p.get("deliverable_digest"),
         "expected_single_hash": single_hash, "double_hash": double_hash,
         "digest_is_single_hash": reply_p.get("deliverable_digest") == single_hash,
         "deliverable_paths": reply_p.get("deliverable_paths"),
         "schedule_action": (pj(sched_row) if sched_row else {}).get("schedule_action"),
         "card_status": (cards_after.get(cardD) or {}).get("card_status"),
         "open_after": open_after},
        failed=not (rc_ok == 0 and reply_p.get("deliverable_digest") == single_hash
                    and reply_p.get("deliverable_paths") == deliv_paths
                    and (pj(sched_row) if sched_row else {}).get("schedule_action") == "CLOSE_CARD"
                    and (cards_after.get(cardD) or {}).get("card_status") == "DONE"
                    and open_after == []),
    )

    # --- R5-F-06 regression: journal-less controller fails closed despite handwritten state file
    root = prep_root(td, sandbox, "journal_none")
    (root / "state" / "mvp-mode.json").write_text(json.dumps({
        "schema": "TRACK1-S2-MVP-MODE-STATE/1", "mvp_mode_enabled": True, "enabled": True,
        "kill_switch_latched": False, "owner_directive_ref": "SELF",
    }, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    ctl = mvp_mod.MvpModeController(root, journal=None)
    gate = ctl.dispatch_gate()
    st = ctl.load_state()
    enable_err = None
    try:
        ctl.enable(owner_directive_ref=REF_PRIMARY)
    except Exception as exc:  # noqa: BLE001
        enable_err = getattr(exc, "code", None) or str(exc)
    add(
        "R7-R06", "mvp_journal", "R5-F-06 regression: journal-less controller fails closed and ignores handwritten state file",
        "R5-F-06", "MvpModeController(root, journal=None) with handwritten enabled state file",
        "dispatch_gate allowed=false code MVP_JOURNAL_REQUIRED; load_state source JOURNAL_REQUIRED_FAIL_CLOSED; "
        "state_file_present_ignored=true; enable raises MVP_ENABLE_REQUIRES_JOURNAL",
        True,
        {"gate_allowed": gate.get("allowed"), "gate_code": gate.get("code"),
         "source_projection": st.get("source_projection"),
         "state_file_present_ignored": st.get("state_file_present_ignored"),
         "enable_error": enable_err},
        failed=not (gate.get("allowed") is False and gate.get("code") == "MVP_JOURNAL_REQUIRED"
                    and st.get("source_projection") == "JOURNAL_REQUIRED_FAIL_CLOSED"
                    and st.get("state_file_present_ignored") is True
                    and enable_err == "MVP_ENABLE_REQUIRES_JOURNAL"),
    )


# --------------------------------------------------------------------------- main
def main() -> int:
    global REAL_ROOT, mvp_mod, Journal
    if len(sys.argv) < 3:
        print("usage: probe_adversarial_round7.py <segment2_root> <out.json>", file=sys.stderr)
        return 2
    REAL_ROOT = Path(sys.argv[1]).resolve()
    out_path = Path(sys.argv[2])
    started = time.time()
    before = tree_snapshot(REAL_ROOT)
    with tempfile.TemporaryDirectory(prefix="aes_r7_probe_") as tds:
        td = Path(tds)
        sandbox = td / "sandbox"
        sandbox.mkdir()
        build_sandbox(sandbox)
        # import code under test from the sandbox copy (never from the reviewed src tree)
        sys.path.insert(0, str(sandbox / "tools"))
        sys.path.insert(0, str(sandbox / "src"))
        from courier2 import mvp as _mvp  # noqa: F401
        from courier2.journal import Journal as _Journal  # noqa: F401
        mvp_mod = _mvp
        Journal = _Journal
        subject_info = subject_cases()
        static_doc_cases(subject_info)
        live_cases(td)
        cli_override_cases(td, sandbox)
        approve_cases(td, sandbox)
        round6_static_and_finish_cases(td, sandbox, subject_info)
        regression_cases(td, sandbox)
    after = tree_snapshot(REAL_ROOT)
    unchanged = before == after

    met = sum(1 for c in CASES if c["expectation_met"])
    unmet = [c for c in CASES if not c["expectation_met"]]
    rejected = sum(1 for c in CASES if c["rejected"])
    summary = {
        "case_count": len(CASES),
        "cases_expectation_met": met,
        "cases_expectation_unmet": len(unmet),
        "unmet_case_ids": [c["id"] for c in unmet],
        "cases_rejected": rejected,
        "categories_covered": sorted({c["category"] for c in CASES}),
        "tree_unchanged_by_probe": unchanged,
        "duration_seconds": round(time.time() - started, 2),
    }
    doc = {
        "schema": "TRACK1-S2-SECOND-SEAT-ROUND7-PROBE-RUN/1",
        "review_round": 7,
        "reviewer_id": "second-seat-fresh-context-round7",
        "reviewer_mode": "FRESH_CONTEXT_READ_ONLY_SAME_MODEL_BOUNDED",
        "maker_checker_separate": True,
        "same_model_bounded": True,
        "claim_ceiling": "TEST_ENV_ONLY",
        "host_authenticity_verified": False,
        "generated_at_utc": utc_now_iso(),
        "probe_script_ref": "second-seat/review-round7/probe_adversarial_round7.py",
        "tree_snapshot_before": {"file_count": len(before), "digest": tree_digest(before)},
        "tree_snapshot_after": {"file_count": len(after), "digest": tree_digest(after)},
        "tree_unchanged": unchanged,
        "changed_paths": sorted({e["path"] for e in before} ^ {e["path"] for e in after}) if not unchanged else [],
        "summary": summary,
        "cases": CASES,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(doc, ensure_ascii=False, indent=1, sort_keys=True, default=str) + "\n",
                        encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, sort_keys=True))
    return 0 if unchanged else 1


if __name__ == "__main__":
    raise SystemExit(main())
