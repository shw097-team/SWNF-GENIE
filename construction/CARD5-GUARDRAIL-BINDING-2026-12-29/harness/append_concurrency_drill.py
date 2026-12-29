from __future__ import annotations

import hashlib
import json
import multiprocessing as mp
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "harness"))
sys.path.insert(0, str(ROOT / "implementation"))

from append_shared_ledger import append_event, verify_own_segment  # noqa: E402
from card5enforce.util import now_utc, sha256_file, write_json  # noqa: E402

SHARED = ROOT.parent / "SHARED-RECEIPT-ACCOUNT.jsonl"


def worker(account_str: str, idx: int, out_dir: str) -> dict:
    account = Path(account_str)
    payload = {
        "drill": "CONCURRENT_APPEND_CARD21_PARALLEL",
        "worker": idx,
        "ticket": "CARD5-GUARDRAIL-BINDING-2026-12-29-01",
        "claim_ceiling": "TEST_ENV_ONLY",
    }
    out = Path(out_dir) / f"worker-{idx}.json"
    res = append_event(
        account,
        payload=payload,
        event_type="CARD5_CONCURRENT_APPEND_DRILL_EVENT",
        entry_id=f"CARD5-CONCURRENT-DRILL-{idx:02d}-2026-12-29",
        out_path=out,
        attempts=60,
    )
    return {"worker": idx, "ok": res["ok"], "line": res["after_line_count"],
            "digest": res["event"]["event_digest"],
            "existing_bytes_unchanged": res["existing_bytes_unchanged"]}


def main() -> int:
    drill_dir = ROOT / "state" / "concurrency-drill"
    drill_dir.mkdir(parents=True, exist_ok=True)
    account = drill_dir / "SHARED-RECEIPT-ACCOUNT.copy.jsonl"
    original = SHARED.read_bytes()
    account.write_bytes(original)
    before_sha = hashlib.sha256(original).hexdigest()
    before_len = len(original)
    before_lines = len(original.decode("utf-8").splitlines())

    ctx = mp.get_context("spawn")
    with ctx.Pool(4) as pool:
        results = pool.starmap(worker, [(str(account), i, str(drill_dir)) for i in range(1, 5)])
    after = account.read_bytes()
    prefix_unchanged = after[:before_len] == original
    rows = [json.loads(x) for x in after.decode("utf-8").splitlines() if x.strip()]
    drill_rows = [r for r in rows if str(r.get("entry_id", "")).startswith("CARD5-CONCURRENT-DRILL-")]
    digest_set = {r.get("event_digest") for r in drill_rows}
    # Do not claim a whole-file legacy chain (historical file has legacy
    # entries outside this segment). Verify hash chain for our drill rows and
    # their link to the actual immediate predecessor at append time.
    chain_errors = []
    for i, r in enumerate(rows):
        if not str(r.get("entry_id", "")).startswith("CARD5-CONCURRENT-DRILL-"):
            continue
        body = {k: v for k, v in r.items() if k != "event_digest"}
        calc = "sha256:" + hashlib.sha256(
            json.dumps(body, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
        ).hexdigest()
        if r.get("event_digest") != calc:
            chain_errors.append(f"EVENT_DIGEST_MISMATCH:{i+1}")
        predecessor = rows[i - 1].get("event_digest") if i > 0 else None
        if r.get("segment_prev_digest") != predecessor:
            chain_errors.append(f"PREV_MISMATCH:{i+1}")
    own = verify_own_segment(account)
    ok = bool(
        len(drill_rows) == 4
        and len(digest_set) == 4
        and prefix_unchanged
        and all(r["ok"] for r in results)
        and not chain_errors
        and own["ok"]
    )
    out = {
        "schema": "CARD5_SHARED_RECEIPT_CONCURRENCY_DRILL/1",
        "claim_ceiling": "TEST_ENV_ONLY",
        "source_account": str(SHARED),
        "drill_account": str(account),
        "source_account_sha256": sha256_file(SHARED),
        "source_account_lines": len(SHARED.read_text(encoding="utf-8").splitlines()),
        "prefix_sha256_before": before_sha,
        "prefix_bytes": before_len,
        "prefix_unchanged": prefix_unchanged,
        "lines_before": before_lines,
        "lines_after": len(rows),
        "concurrent_workers": 4,
        "worker_results": sorted(results, key=lambda x: x["worker"]),
        "drill_event_count": len(drill_rows),
        "unique_drill_digests": len(digest_set),
        "drill_segment_chain_errors": chain_errors,
        "no_whole_legacy_chain_claim": True,
        "own_segment_verification": own,
        "ok": ok,
        "note": "Drill runs on a byte-identical copy; live account is not polluted by drill rows.",
        "generated_at_utc": now_utc(),
    }
    write_json(ROOT / "evidence" / "acceptance" / "SHARED-RECEIPT-CONCURRENCY-DRILL.json", out)
    print(json.dumps({"ok": ok, "workers": len(results), "lines_after": len(rows),
                      "prefix_unchanged": prefix_unchanged}, ensure_ascii=False))
    return 0 if ok else 2


if __name__ == "__main__":
    raise SystemExit(main())
