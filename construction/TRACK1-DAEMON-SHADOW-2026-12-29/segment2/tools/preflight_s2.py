from __future__ import annotations

import hashlib
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PARENT = ROOT.parent
SWNF = PARENT.parent
AES_WS = Path(r"C:\Projects\Agent_Workspace\AES_Workspace")
CARD28 = AES_WS / "evidence" / "install-refresh-2026-12-29"
CARD20 = Path(r"C:\Projects\Agent_Workspace\E12 & SUNF-VNMCE_Workspace\AES_CKRS_LOOP_E12_CRE_KAF_BLUEPRINT_2026-12-25\track2-dual-promotion-amendment-2026-12-29")
SHARED = SWNF / "SHARED-RECEIPT-ACCOUNT.jsonl"
sys.path.insert(0, str(ROOT / "tools"))
from append_shared_receipt_s2 import append_event  # noqa: E402


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path: Path, obj: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8")


def get_field(obj, dotted):
    cur = obj
    for part in dotted.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return None
    return cur


def main() -> int:
    criteria_path = ROOT / "config" / "activation-criteria.json"
    criteria = json.loads(criteria_path.read_text(encoding="utf-8"))
    criteria_sha = sha(criteria_path)
    external_path = ROOT / "governance" / "EXTERNAL-WRITES.json"
    external_sha = sha(external_path)

    parent_seal = PARENT / "seal" / "SEAL-RECEIPT.json"
    parent_zip = PARENT / "seal" / "TRACK1-DAEMON-SHADOW-2026-12-29.zip"
    parent_seal_obj = json.loads(parent_seal.read_text(encoding="utf-8"))
    parent_zip_sha = sha(parent_zip)

    interface_files = {
        "stage1_six_verb_contract": PARENT / "config" / "six-verb-contract.json",
        "stage1_host_independent_interface": PARENT / "contracts" / "HOST-INDEPENDENT-INTERFACE.md",
        "stage1_orca_cli_contract": PARENT / "contracts" / "ORCA-CLI-1.4.324-SIX-VERB-CONTRACT.md",
        "stage1_authority_boundary": PARENT / "governance" / "AUTHORITY-BOUNDARY.md",
    }
    interface = {
        "digests": {k: sha(p) for k, p in interface_files.items()},
        "aggregate_sha256": hashlib.sha256(
            "".join(f"{k}={sha(p)}\n" for k, p in sorted(interface_files.items())).encode()
        ).hexdigest(),
    }

    def check_conditions(conds: list[dict]) -> list[dict]:
        out = []
        for c in conds:
            root = AES_WS if c["root"] == "AES_WORKSPACE" else CARD20
            p = root / c["path"]
            exists = p.exists()
            file_sha = sha(p) if exists else None
            obj = json.loads(p.read_text(encoding="utf-8")) if exists else {}
            val = get_field(obj, c["field"])
            out.append({
                "id": c["id"],
                "path": str(p),
                "exists": exists,
                "sha256_matches": file_sha == c["sha256"],
                "observed_value": val,
                "expected": c["expected"],
                "value_matches": val == c["expected"],
                "timestamp": get_field(obj, c.get("timestamp_field", "")),
            })
        return out

    c28 = check_conditions(criteria["card28_conditions"])
    c20 = check_conditions(criteria["card20_conditions"])

    # Shared receipt opening state, read-only before append.
    raw = SHARED.read_bytes()
    text = raw.decode("utf-8")
    lines = [ln for ln in text.splitlines() if ln.strip()]
    tail = json.loads(lines[-1])
    prefix_sha = hashlib.sha256(raw[:-1]).hexdigest() if raw.endswith(b"\n") else hashlib.sha256(raw).hexdigest()

    freeze = {
        "schema": "TRACK1-S2-PREFLIGHT-FREEZE/1",
        "ticket_id": "TRACK1-DAEMON-S2-2026-12-29",
        "generated_at_utc": utc_now(),
        "claim_ceiling": "TEST_ENV_ONLY",
        "host_authenticity_verified": False,
        "write_root": str(ROOT),
        "write_root_add_only_under_parent": True,
        "parent_segment01_seal": {
            "archive_sha256": parent_zip_sha,
            "expected_archive_sha256": "86627eae06451cead90d25565b7261d76176300b050781c0d1f1fb1004065c27",
            "seal_digest": parent_seal_obj.get("seal_digest"),
            "unchanged": parent_zip_sha == "86627eae06451cead90d25565b7261d76176300b050781c0d1f1fb1004065c27",
        },
        "aes_p2_subject": {
            "subject_digest": "34feeb09f03c9338ed221baa619ba7d44f4f0b9c9847892450fb4b195ee4afb1",
            "plugin_tree_sha256": "99b3255015e1de47f113c4da814b4fefbdad720c64a69305f021732ea980c74f",
            "source": "card28 install refresh receipt",
        },
        "interface_subject": interface,
        "criteria": {
            "path": str(criteria_path),
            "sha256": criteria_sha,
            "preregistered_at_utc": criteria["preregistered_at_utc"],
            "immutable": True,
        },
        "external_writes_plan": {
            "path": str(external_path),
            "sha256": external_sha,
        },
        "card28_delta_after_refresh": {
            "refresh_completed": all(x["exists"] and x["sha256_matches"] and x["value_matches"] for x in c28),
            "conditions": c28,
        },
        "card20_parallel_observed": {
            "all_current_conditions_observed": all(
                x["exists"] and x["sha256_matches"] and x["value_matches"] for x in c20
            ),
            "conditions": c20,
            "not_modified_by_this_ticket": True,
            "parallel_card": True,
        },
        "shared_receipt_before": {
            "path": str(SHARED),
            "bytes": len(raw),
            "line_count": len(lines),
            "last_entry_id": tail.get("entry_id"),
            "last_event_digest": tail.get("event_digest"),
            "prefix_sha256": prefix_sha,
        },
        "zero_overlap_with_canary_and_track2": True,
        "performed_external_writes": [],
    }
    write_json(ROOT / "evidence" / "00-PREFLIGHT-FREEZE.json", freeze)

    opening_payload = {
        "ticket": "TRACK1-DAEMON-S2-2026-12-29",
        "status": "OPENED_SEGMENT2_PREREGISTERED",
        "claim_ceiling": "TEST_ENV_ONLY",
        "parent_ticket": "TRACK1-DAEMON-S0S1-2026-12-29",
        "parent_segment01_seal_unchanged": freeze["parent_segment01_seal"]["unchanged"],
        "aes_p2_subject_digest": freeze["aes_p2_subject"]["subject_digest"],
        "aes_plugin_tree_sha256": freeze["aes_p2_subject"]["plugin_tree_sha256"],
        "interface_aggregate_sha256": interface["aggregate_sha256"],
        "criteria_id": criteria["criteria_id"],
        "criteria_sha256": criteria_sha,
        "criteria_preregistered_at_utc": criteria["preregistered_at_utc"],
        "shadow_window": criteria["shadow_window"],
        "external_writes_plan_sha256": external_sha,
        "card28_refresh_completed": freeze["card28_delta_after_refresh"]["refresh_completed"],
        "card20_parallel_observed": freeze["card20_parallel_observed"]["all_current_conditions_observed"],
        "card20_not_modified": True,
        "shared_receipt_tail_before": tail.get("event_digest"),
        "shared_receipt_prefix_sha256": prefix_sha,
        "write_root": str(ROOT),
        "real_seat_dispatch_enabled": False,
        "controlled_isolated_drill_only": True,
        "activation_gate_pre_registered": True,
    }
    write_json(ROOT / "state" / "opening-payload.json", opening_payload)
    receipt_path = ROOT / "evidence" / "00-SHARED-RECEIPT-OPENING.json"
    res = append_event(
        SHARED,
        opening_payload,
        "T1D_S2_OPENED_PREREGISTERED",
        "T1D-S2-OPENING-2026-12-29",
        "codex-main-track1-daemon-s2",
        receipt_path,
    )
    ok = bool(
        res.get("ok")
        and res.get("existing_bytes_unchanged")
        and res.get("readback_found")
        and res.get("predecessor_chain_ok")
        and freeze["parent_segment01_seal"]["unchanged"]
    )
    print(json.dumps({
        "ok": ok,
        "preflight": str(ROOT / "evidence" / "00-PREFLIGHT-FREEZE.json"),
        "opening_receipt": str(receipt_path),
        "event_digest": res.get("event", {}).get("event_digest"),
        "readback_is_tail": res.get("readback_is_tail"),
        "existing_bytes_unchanged": res.get("existing_bytes_unchanged"),
        "card28_refresh_completed": freeze["card28_delta_after_refresh"]["refresh_completed"],
        "card20_conditions_observed": freeze["card20_parallel_observed"]["all_current_conditions_observed"],
    }, ensure_ascii=False, sort_keys=True))
    return 0 if ok else 2


if __name__ == "__main__":
    raise SystemExit(main())
