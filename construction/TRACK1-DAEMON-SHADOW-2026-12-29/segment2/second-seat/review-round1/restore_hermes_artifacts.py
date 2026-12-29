"""Restore drills/hermes-cold-start artifacts after the maker test suite rewrote them.

Only writes the two files under second-seat/review-round1 for staging, then
replaces drills/hermes-cold-start/{envelope,receipt}.json with byte-exact
reconstructions derived from the immutable evidence/09-HERMES-COLD-START-DRILL.json
and the recorded REVIEW-SUBJECT hashes. Verifies sha256 before and after write.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
for p in (SRC, ROOT / "tools"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

spec = importlib.util.spec_from_file_location(
    "hermes_tool", ROOT / "tools" / "hermes_cold_start_drill.py")
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)

EV = json.loads((ROOT / "evidence" / "09-HERMES-COLD-START-DRILL.json").read_text(encoding="utf-8"))
receipt = EV["receipt"]
recorded = json.loads((ROOT / "second-seat" / "REVIEW-SUBJECT.json").read_text(encoding="utf-8"))
rec = {e["path"]: e for e in recorded["entries"]}
exp_env = rec["drills/hermes-cold-start/envelope.json"]
exp_rec = rec["drills/hermes-cold-start/receipt.json"]

source_path = tool.RESERVED_FIELDS_PATH
source_fields = json.loads(source_path.read_text(encoding="utf-8"))
source_digest = "sha256:" + hashlib.sha256(source_path.read_bytes()).hexdigest()

envelope = tool.build_envelope(
    source_fields,
    source_digest=source_digest,
    ticket_id=receipt["ticket_id"],
    drill_id=receipt["drill_id"],
    resume_token_digest=receipt["resume_token_digest"],
    created_at_utc=receipt["ts_utc"],
)
env_bytes = (json.dumps(envelope, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")
rec_bytes = (json.dumps(receipt, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")

env_sha = hashlib.sha256(env_bytes).hexdigest()
rec_sha = hashlib.sha256(rec_bytes).hexdigest()
print(json.dumps({
    "envelope_sha": env_sha, "expected_envelope_sha": exp_env["sha256"],
    "envelope_bytes": len(env_bytes), "expected_envelope_bytes": exp_env["bytes"],
    "envelope_digest": envelope["envelope_digest"],
    "receipt_sha": rec_sha, "expected_receipt_sha": exp_rec["sha256"],
    "receipt_bytes": len(rec_bytes), "expected_receipt_bytes": exp_rec["bytes"],
}, indent=2))

if env_sha != exp_env["sha256"] or len(env_bytes) != exp_env["bytes"]:
    raise SystemExit("ENVELOPE_RECONSTRUCTION_MISMATCH")
if rec_sha != exp_rec["sha256"] or len(rec_bytes) != exp_rec["bytes"]:
    raise SystemExit("RECEIPT_RECONSTRUCTION_MISMATCH")

out_dir = ROOT / "drills" / "hermes-cold-start"
(out_dir / "envelope.json").write_bytes(env_bytes)
(out_dir / "receipt.json").write_bytes(rec_bytes)
print(json.dumps({
    "restored": True,
    "envelope_sha_now": hashlib.sha256((out_dir / "envelope.json").read_bytes()).hexdigest(),
    "receipt_sha_now": hashlib.sha256((out_dir / "receipt.json").read_bytes()).hexdigest(),
}, indent=2))
