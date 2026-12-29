"""Round6 read-only journal inspection (sqlite mode=ro, no writes)."""
import json
import sqlite3
import sys
from contextlib import closing


def main():
    path = sys.argv[1]
    out = sys.argv[2] if len(sys.argv) > 2 else None
    uri = "file:" + path.replace("\\", "/") + "?mode=ro"
    con = sqlite3.connect(uri, uri=True)
    con.row_factory = sqlite3.Row
    with closing(con):
        tables = [r[0] for r in con.execute("select name from sqlite_master where type='table' order by name")]
        rows = [dict(r) for r in con.execute("select * from events order by seq")]
    doc = {
        "tables": tables,
        "row_count": len(rows),
        "max_seq": max((int(r["seq"]) for r in rows), default=None),
        "columns": sorted(rows[0].keys()) if rows else [],
    }
    # summarize
    summary = []
    for r in rows:
        try:
            payload = json.loads(r.get("payload_json") or "{}")
        except Exception:
            payload = {}
        summary.append({
            "seq": r.get("seq"),
            "event_type": r.get("event_type"),
            "state": r.get("state"),
            "source": r.get("source"),
            "work_order_id": r.get("work_order_id"),
            "action_id": r.get("action_id"),
            "ts_utc": r.get("ts_utc"),
            "payload_keys": sorted(payload.keys()) if isinstance(payload, dict) else None,
            "mvp": payload.get("mvp") if isinstance(payload, dict) else None,
            "board_card_id": payload.get("board_card_id") if isinstance(payload, dict) else None,
            "owner_approved": payload.get("owner_approved") if isinstance(payload, dict) else None,
            "owner_approved_at": payload.get("owner_approved_at") if isinstance(payload, dict) else None,
            "owner_approval_id": payload.get("owner_approval_id") if isinstance(payload, dict) else None,
        })
    doc["events"] = summary
    text = json.dumps(doc, ensure_ascii=False, indent=1, sort_keys=True)
    if out:
        with open(out, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text + "\n")
    print(json.dumps({"row_count": doc["row_count"], "max_seq": doc["max_seq"], "tables": tables}))


if __name__ == "__main__":
    main()
