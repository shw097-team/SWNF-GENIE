from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "implementation"))

from card5enforce.guardrails import CORE_IDS, GUARDRAIL_DEFS  # noqa: E402
from card5enforce.util import digest_obj, now_utc, read_json, read_tsv, sha256_file, write_json, write_tsv  # noqa: E402


def main() -> int:
    criterion = read_json(ROOT / "policy" / "CRITERION-REVISION-FINAL.json")
    old = read_json(ROOT.parent / "BOARD-STANDING-AUTH-2026-12-29" / "scope" / "CARD5-BINDING-ASSESSMENT.json")
    old_by_id = {r["id"]: r for r in old.get("rows", [])}
    rows = []
    for d in GUARDRAIL_DEFS:
        gid = d["id"]
        prior = old_by_id.get(gid, {})
        rows.append({
            "id": gid,
            "phase": d["phase"],
            "title": d["title"],
            "core": gid in CORE_IDS,
            "prior_status": prior.get("status", "UNKNOWN"),
            "requirement_digest": digest_obj(d),
        })
    freeze = {
        "schema": "CARD5_CORE_ROW_FREEZE/1",
        "ticket_id": "CARD5-GUARDRAIL-BINDING-2026-12-29-01",
        "claim_ceiling": "TEST_ENV_ONLY",
        "frozen_at_utc": now_utc(),
        "frozen_before_binding_matrix_construction": True,
        "criterion_revision": criterion.get("criterion_revision"),
        "criterion_digest": criterion.get("criterion_digest"),
        "core_ids": list(CORE_IDS),
        "core_meaning": (
            "C5-A04 per-segment n>=73; C5-A09 false-bad injection; C5-A12 second-seat raw recompute; "
            "C5-A13 auto-enable runtime; C5-A11 monitor fail-closed; C5-A06 digest-change zeroing; "
            "C5-G08 digest-mismatch rollback; C5-G09 heartbeat-lapse shadow."
        ),
        "core_four_level_evidence_required": [
            "EXISTS", "LIVE_PATH_TESTED", "SABOTAGE_TESTED", "NATURAL_TRIGGERED",
        ],
        "all_ids": [d["id"] for d in GUARDRAIL_DEFS],
        "rows": rows,
        "row_count": len(rows),
        "core_count": len(CORE_IDS),
        "live_contacts_sha256": sha256_file(ROOT / "config" / "LIVE-CONTACTS.tsv"),
        "prior_assessment_sha256": sha256_file(ROOT.parent / "BOARD-STANDING-AUTH-2026-12-29" / "scope" / "CARD5-BINDING-ASSESSMENT.json"),
    }
    freeze["digest"] = digest_obj(freeze)
    write_json(ROOT / "scope" / "CORE-ROW-FREEZE.json", freeze)
    write_tsv(ROOT / "scope" / "CORE-ROW-FREEZE.tsv", rows, [
        "id", "phase", "title", "core", "prior_status", "requirement_digest",
    ])
    print(json.dumps({"ok": True, "row_count": len(rows), "core_count": len(CORE_IDS),
                      "digest": freeze["digest"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
