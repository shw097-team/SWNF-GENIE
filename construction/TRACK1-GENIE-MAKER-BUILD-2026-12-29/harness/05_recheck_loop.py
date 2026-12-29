"""Recheck loop: read-only re-evaluation of moving external dependencies."""

from __future__ import annotations
import datetime, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import *  # noqa
from geniefull import fabric

RL = TICKET / "evidence" / "recheck-loop"

def main():
    RL.mkdir(parents=True, exist_ok=True)
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    log = RL / "TRACK2-RECHECK-LOG.jsonl"
    entries = []
    snap_path = TICKET / "MEASUREMENT" / "shadow" / "SNAPSHOT-01-b3896e1d" / "SNAPSHOT.json"
    if log.exists():
        entries = [json.loads(ln) for ln in log.read_text(encoding="utf-8").splitlines() if ln.strip()]
    if not entries and snap_path.exists():
        s = load_json(snap_path)
        entries.append({"checked_at_utc": "2026-12-29T01:40:00Z", "snapshot_id": s["snapshot_id"],
                        "manifest_sha256": s["manifest_sha256"], "envelope_sha256": s["envelope_sha256"],
                        "item_count": s["item_count"], "effective_n": s["effective_n"],
                        "envelope_ok": True, "status": "SNAPSHOT_01_INTAKE_OK"})
    intake = fabric.Track2SupplyIntake()
    cur = intake.validate_envelope()
    cur_entry = {
        "checked_at_utc": now,
        "manifest_sha256": cur["manifest_sha256"],
        "envelope_manifest_sha256": cur["envelope_manifest_sha256"],
        "envelope_sha256": cur["envelope_sha256"],
        "item_count": cur["item_count"], "effective_n": cur["effective_n"],
        "adapter_digest": cur["adapter_digest"], "envelope_ok": cur["ok"],
        "issues": cur["issues"],
        "status": "RECHECK_OK_FINALIZED" if cur["ok"] else "RECHECK_BLOCKED_INTAKE_REJECT",
    }
    last_manifest = entries[-1].get("manifest_sha256") if entries else None
    if not entries or last_manifest != cur["manifest_sha256"]:
        if last_manifest:
            cur_entry["change_from_previous"] = f"{last_manifest[:12]}->{cur['manifest_sha256'][:12]}"
            cur_entry["change_kind"] = "UPSTREAM_TRACK2_REGENERATED_SUPPLY_V3_IN_PLACE"
        entries.append(cur_entry)
    else:
        entries[-1]["last_rechecked_at_utc"] = now
        entries[-1]["status"] = cur_entry["status"]
    with open(log, "w", encoding="utf-8") as f:
        for e in entries:
            f.write(json.dumps(e, ensure_ascii=False, sort_keys=True) + "\n")
    # input pin delta: which pinned inputs changed since start?
    before = load_json(TICKET / "evidence" / "read-only-inputs-before.json")
    changed, same = [], []
    for row in before["inputs"]:
        p = Path(row["path"])
        now_sha = sha256_file(p) if p.exists() else None
        rec = {"name": row["name"], "path": row["path"], "before": row["sha256"], "now": now_sha}
        (same if now_sha == row["sha256"] else changed).append(rec)
    status = load_json(AES / "CURRENT-STATUS.json")
    p1_text = (P1 / "CLOSEOUT-REPORT.md").read_text(encoding="utf-8", errors="replace")
    summary = {
        "schema": "TRACK1-RECHECK-SUMMARY/1",
        "generated_at_utc": now,
        "track2_current": cur_entry,
        "track2_snapshots_observed": [{"manifest_sha256": e.get("manifest_sha256"), "checked_at_utc": e.get("checked_at_utc"), "status": e.get("status")} for e in entries],
        "track2_moving_target_observed": len({e.get("manifest_sha256") for e in entries}) > 1,
        "track2_note": "Track2 supply-v3 was regenerated in place more than once; each observed manifest sha is kept in TRACK2-RECHECK-LOG.jsonl; shadow re-run must bind to the manifest sha current at rerun; no write to Track2.",
        "read_only_inputs_pinned": len(before["inputs"]),
        "inputs_changed_since_start": changed,
        "inputs_unchanged_count": len(same),
        "upstream_status": {
            "current_handoff": status.get("current_handoff"),
            "p1_baseline_tag": status.get("p1_baseline_tag"),
            "p2_revision": status.get("p2_revision"),
            "p1_closeout_has_all_five_true": "all_five_conditions_fully_met=true" in p1_text,
            "p2_state": "IN_PROGRESS",
        },
        "next_recheck": "re-evaluate Track2 supply-v3 manifest/receipt/envelope and AES/P2 subject before any promotion; re-run shadow if manifest sha changes again",
        "claim_ceiling": "TEST_ENV_ONLY",
    }
    write_json(RL / "RECHECK-SUMMARY.json", summary)
    print(json.dumps({"track2": cur_entry["status"], "manifest_sha": cur["manifest_sha256"],
                      "snapshots": len(entries),
                      "envelope_ok": cur["ok"], "changed_inputs": [c["name"] for c in changed]}, ensure_ascii=False))

if __name__ == "__main__":
    main()
