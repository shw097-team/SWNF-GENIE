from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "implementation"))
from card5enforce.util import digest_obj, now_utc, write_json  # noqa: E402


def build() -> dict:
    watchers = [
        {
            "watcher_id": "W-SOAK-C5-3H",
            "name": "Card30 Soak + Card5 Milestone 3h Watcher",
            "cadence": "every 3 hours",
            "rrule": "FREQ=HOURLY;INTERVAL=3",
            "max_heartbeat_age_seconds": 14400,
            "grace_seconds": 120,
            "max_age_semantics": "3h cadence + 1h tolerance + 120s grace",
            "scheduler_task_name": "SWNF-CARD5-W-SOAK-C5-3H",
            "runner": "harness/watcher_runner.py --watcher W-SOAK-C5-3H --trigger-source scheduled --scheduler-task SWNF-CARD5-W-SOAK-C5-3H",
            "heartbeat_evidence": "monitoring/heartbeats/W-SOAK-C5-3H.jsonl",
            "heartbeat_latest": "monitoring/heartbeats/W-SOAK-C5-3H.latest.json",
            "heartbeat_work_evidence_required": [
                "denominator_current", "denominator_target", "subject_digest",
                "criterion_digest", "input_snapshot_hash", "checks",
            ],
            "failure_action": "fail-closed: activation blocked; if FULL then auto rollback to SHADOW + bell + receipt",
            "scheduler_binding": {"status": "PENDING_REGISTRATION"},
        },
        {
            "watcher_id": "W-CARD18-PROPOSAL-DAILY",
            "name": "Card30 Card18 Proposal / Card5 State Daily Watcher",
            "cadence": "daily",
            "rrule": "FREQ=DAILY;INTERVAL=1",
            "max_heartbeat_age_seconds": 108000,
            "grace_seconds": 300,
            "max_age_semantics": "24h cadence + 6h tolerance + 300s grace",
            "scheduler_task_name": "SWNF-CARD5-W-CARD18-PROPOSAL-DAILY",
            "runner": "harness/watcher_runner.py --watcher W-CARD18-PROPOSAL-DAILY --trigger-source scheduled --scheduler-task SWNF-CARD5-W-CARD18-PROPOSAL-DAILY",
            "heartbeat_evidence": "monitoring/heartbeats/W-CARD18-PROPOSAL-DAILY.jsonl",
            "heartbeat_latest": "monitoring/heartbeats/W-CARD18-PROPOSAL-DAILY.latest.json",
            "heartbeat_work_evidence_required": [
                "denominator_current", "subject_digest", "criterion_digest",
                "card31_interlock", "card18_pack_digest", "checks",
            ],
            "failure_action": "fail-closed: activation blocked; proposal/state marked stale; bell + receipt",
            "scheduler_binding": {"status": "PENDING_REGISTRATION"},
        },
        {
            "watcher_id": "W-EXPIRY-DAILY",
            "name": "Card30 Expiry Registry & Peer Dead-man Daily Watcher",
            "cadence": "daily",
            "rrule": "FREQ=DAILY;INTERVAL=1",
            "max_heartbeat_age_seconds": 108000,
            "grace_seconds": 300,
            "max_age_semantics": "24h cadence + 6h tolerance + 300s grace",
            "scheduler_task_name": "SWNF-CARD5-W-EXPIRY-DAILY",
            "runner": "harness/watcher_runner.py --watcher W-EXPIRY-DAILY --trigger-source scheduled --scheduler-task SWNF-CARD5-W-EXPIRY-DAILY",
            "heartbeat_evidence": "monitoring/heartbeats/W-EXPIRY-DAILY.jsonl",
            "heartbeat_latest": "monitoring/heartbeats/W-EXPIRY-DAILY.latest.json",
            "heartbeat_work_evidence_required": [
                "denominator_current", "subject_digest", "criterion_digest",
                "expiry_due_flags", "peer_heartbeat_checks", "checks",
            ],
            "failure_action": "fail-closed: due expiry alert + peer heartbeat gap bell + receipt",
            "scheduler_binding": {"status": "PENDING_REGISTRATION"},
        },
    ]
    doc = {
        "schema": "CARD5_WATCHER_REGISTRY/1",
        "ticket_id": "CARD5-GUARDRAIL-BINDING-2026-12-29-01",
        "claim_ceiling": "TEST_ENV_ONLY",
        "created_at_utc": now_utc(),
        "writable_root": str(ROOT / "monitoring"),
        "independent_scheduler_jobs_required": 3,
        "shared_automation_single_point_disposition": {
            "existing_board_shared_automation_id": "f3bd077c-51ed-4500-b5f9-3f976afbe4b1",
            "existing_board_watchers_using_it": [
                "W-CARD18-PROPOSAL-DAILY", "W-EXPIRY-DAILY",
            ],
            "card30_uses_existing_shared_id": False,
            "card30_jobs_are_distinct": True,
            "disposition": (
                "Card30 does not reuse the BOARD shared automation ID. Its three logical watcher IDs bind to "
                "three distinct Windows Scheduled Tasks; W-CARD18 and W-EXPIRY therefore no longer share a "
                "single scheduler job in Card30. BOARD ticket artifacts are untouched."
            ),
        },
        "peer_deadman": {
            "watcher_id": "W-DEADMAN",
            "scheduler_task_name": "SWNF-CARD5-W-DEADMAN",
            "checks_all_three": True,
            "max_deadman_heartbeat_age_seconds": 3600,
            "on_failure": "bell + notification + fail-closed activation block; rollback FULL to SHADOW",
        },
        "watchers": watchers,
    }
    doc["digest"] = digest_obj(doc)
    return doc


def main() -> int:
    doc = build()
    write_json(ROOT / "monitoring" / "WATCHER-REGISTRY.json", doc)
    write_json(ROOT / "monitoring" / "DEADMAN-REGISTRY.json", {
        "schema": "CARD5_DEADMAN_REGISTRY/1",
        "ticket_id": doc["ticket_id"],
        "claim_ceiling": "TEST_ENV_ONLY",
        "watcher_id": "W-DEADMAN",
        "scheduler_task_name": "SWNF-CARD5-W-DEADMAN",
        "checks": [w["watcher_id"] for w in doc["watchers"]],
        "on_failure": doc["peer_deadman"]["on_failure"],
    })
    print(json.dumps({"ok": True, "watchers": len(doc["watchers"]), "digest": doc["digest"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
