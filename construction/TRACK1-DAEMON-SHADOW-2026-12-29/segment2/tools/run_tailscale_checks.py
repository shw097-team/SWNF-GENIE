from __future__ import annotations

import hashlib
import json
import secrets
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from courier2.status_server import create_status_server, start_status_server  # noqa: E402
from courier2.tailscale import (  # noqa: E402
    ServeIdentityAuthorizer,
    classify_owner_actions,
    evaluate_four_layers,
    live_snapshot,
)
from courier2.util import atomic_write_json, read_json, utc_now  # noqa: E402


def http_case(url: str, headers: dict[str, str]) -> dict:
    req = urllib.request.Request(url, method="GET")
    for k, v in headers.items():
        req.add_header(k, v)
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return {"status_code": resp.status, "accepted": True,
                    "body": json.loads(resp.read().decode("utf-8"))}
    except urllib.error.HTTPError as exc:
        try:
            body = json.loads(exc.read().decode("utf-8"))
        except Exception:
            body = {}
        return {"status_code": exc.code, "accepted": False, "body": body}


def auth_matrix_live() -> dict:
    raw = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(raw.encode()).hexdigest()
    cfg = {
        "identity_allowlist": ["muse@tailnet.local"],
        "identity_header_allowlist": ["Tailscale-User-Login"],
        "bearer_tokens": [{
            "subject": "muse@tailnet.local",
            "algorithm": "sha256",
            "sha256_hex": token_hash,
        }],
        "hash_only": True,
    }
    authz = ServeIdentityAuthorizer(cfg)
    server = create_status_server(
        bind_host="127.0.0.1", port=0,
        snapshot_provider=lambda: {
            "mode": "COMPOSITE_SHADOW", "claim_ceiling": "TEST_ENV_ONLY"
        },
        authorizer=authz,
    )
    start_status_server(server)
    url = f"http://127.0.0.1:{server.server_address[1]}/status"
    try:
        positive = http_case(url, {
            "Tailscale-User-Login": "muse@tailnet.local",
            "Authorization": "Bearer " + raw,
        })
        no_token = http_case(url, {"Tailscale-User-Login": "muse@tailnet.local"})
        wrong_token = http_case(url, {
            "Tailscale-User-Login": "muse@tailnet.local",
            "Authorization": "Bearer wrong-token",
        })
        non_allowlist = http_case(url, {
            "Tailscale-User-Login": "intruder@tailnet.local",
            "Authorization": "Bearer " + raw,
        })
        forged_header = http_case(url, {
            "X-Forwarded-User": "muse@tailnet.local",
            "Authorization": "Bearer " + raw,
        })
        host_only = http_case(url, {
            "Host": "muse.tail.ts.net",
            "Authorization": "Bearer " + raw,
        })
        loopback_only = http_case(url, {"Authorization": "Bearer " + raw})
        # Empty allowlist is validated against a separate authorizer instance.
        empty_authz = ServeIdentityAuthorizer({
            "identity_allowlist": [],
            "identity_header_allowlist": ["Tailscale-User-Login"],
            "bearer_tokens": cfg["bearer_tokens"],
        })
        ok_empty, code_empty, reason_empty = empty_authz.authorize(
            {"Tailscale-User-Login": "muse@tailnet.local",
             "Authorization": "Bearer " + raw},
            "127.0.0.1",
        )
    finally:
        server.shutdown()
        server.server_close()
    return {
        "schema": "TRACK1-S2-AUTH-MATRIX-LIVE/1",
        "generated_at_utc": utc_now(),
        "claim_ceiling": "TEST_ENV_ONLY",
        "token_storage": "sha256_hash_only",
        "raw_token_persisted": False,
        "serve_injected_header_used_only": True,
        "loopback_alone_rejected": (
            not loopback_only["accepted"] and loopback_only["status_code"] == 403
        ),
        "host_header_rejected": (
            not host_only["accepted"] and host_only["status_code"] == 403
        ),
        "positives": {
            "allowlisted_identity_and_valid_token": {
                "accepted": bool(positive["accepted"] and positive["status_code"] == 200),
                "status_code": positive["status_code"],
            }
        },
        "negatives": {
            "forged_header": {
                "rejected": not forged_header["accepted"],
                "status_code": forged_header["status_code"],
                "reason": forged_header["body"].get("error"),
            },
            "no_token": {
                "rejected": not no_token["accepted"],
                "status_code": no_token["status_code"],
            },
            "wrong_token": {
                "rejected": not wrong_token["accepted"],
                "status_code": wrong_token["status_code"],
            },
            "non_allowlist": {
                "rejected": not non_allowlist["accepted"],
                "status_code": non_allowlist["status_code"],
            },
            "empty_allowlist": {
                "rejected": not ok_empty,
                "status_code": code_empty,
                "reason": reason_empty,
            },
        },
        "additional_negatives": {
            "host_header_without_identity": {
                "rejected": not host_only["accepted"],
                "status_code": host_only["status_code"],
            },
            "loopback_without_identity": {
                "rejected": not loopback_only["accepted"],
                "status_code": loopback_only["status_code"],
            },
        },
        "ok": bool(
            positive["accepted"]
            and not no_token["accepted"]
            and not wrong_token["accepted"]
            and not non_allowlist["accepted"]
            and not forged_header["accepted"]
            and not host_only["accepted"]
            and not loopback_only["accepted"]
            and not ok_empty
        ),
    }


def main() -> int:
    criteria = read_json(ROOT / "config" / "activation-criteria.json")
    policy = read_json(ROOT / "config" / "tailscale-policy.json")
    live = live_snapshot()
    planes = live.get("planes", {})
    rca_receipt = {
        "schema": "TRACK1-S2-TAILSCALE-RCA/1",
        "generated_at_utc": utc_now(),
        "claim_ceiling": "TEST_ENV_ONLY",
        "host_authenticity_verified": False,
        "live_snapshot_ok": bool(live.get("ok")),
        "live_errors": live.get("errors", []),
        "planes": planes,
        "rca": live.get("rca", []),
        "rca_explanations": {
            "magicdns_registered_neq_online": "MagicDNS 名稱註冊或存在，不等於 Self.Online / 可達。",
            "no_state_does_not_imply_not_logged_in": "BackendState=NoState 只代表 backend 尚無狀態；HaveNodeKey/AuthURL/health 需分開判讀，不能直接斷言未登入。",
            "connector_unknown": "VM 側 connector pending/connected 不從本機 tailscale status 推論；需 VM/connector 端獨立證據。",
            "serve_config_missing": "本機 tailscale serve 尚無設定，不能宣稱 live serve 上線。",
        },
        "local_status_summary": {
            "BackendState": (live.get("local_status") or {}).get("BackendState"),
            "HaveNodeKey": (live.get("local_status") or {}).get("HaveNodeKey"),
            "AuthURL": (live.get("local_status") or {}).get("AuthURL"),
            "Self.Online": ((live.get("local_status") or {}).get("Self") or {}).get("Online"),
            "Self.DNSName": ((live.get("local_status") or {}).get("Self") or {}).get("DNSName"),
            "Health": (live.get("local_status") or {}).get("Health"),
        },
        "serve_status_parsed": live.get("serve_status"),
        "serve_mutations_performed": 0,
        "owner_action_required": True,
    }
    atomic_write_json(ROOT / "evidence" / "05-TAILSCALE-RCA.json", rca_receipt)

    auth = auth_matrix_live()
    atomic_write_json(ROOT / "evidence" / "05-AUTH-MATRIX-LIVE.json", auth)

    now_s = utc_now()
    local = live.get("local_status") or {}
    serve_plane = planes.get("serve", {}) if isinstance(planes, dict) else {}
    serve_receipt = {
        "checked_at_utc": now_s,
        "config_present": bool(serve_plane.get("config_present", False)),
        "target": serve_plane.get("target"),
        "cert_ready": bool(serve_plane.get("cert_ready") is True),
        "magicdns_name": serve_plane.get("magicdns_name"),
        "funnel_enabled": serve_plane.get("funnel_enabled"),
    }
    live_receipt = {
        "schema": "TRACK1-S2-TAILSCALE-FOUR-LAYER-RECEIPT/1",
        "ticket_id": "TRACK1-DAEMON-S2-2026-12-29",
        "checked_at_utc": now_s,
        "claim_ceiling": "TEST_ENV_ONLY",
        "local_status": local,
        "serve": serve_receipt,
        "muse_https": {
            "checked_at_utc": now_s,
            "checked_from": "MUSE_NOT_RUN_OWNER_ACTION_REQUIRED",
            "url": None,
            "tls_verified": False,
            "https_ok": False,
            "status_code": None,
        },
        "auth_matrix": auth,
        "owner_action_required": True,
        "owner_actions": [],
    }
    preliminary = evaluate_four_layers(live_receipt, criteria)
    actions = classify_owner_actions(planes, preliminary)
    live_receipt["owner_actions"] = actions
    four = evaluate_four_layers(live_receipt, criteria)
    four_receipt = {
        "schema": "TRACK1-S2-TAILSCALE-FOUR-LAYERS/1",
        "generated_at_utc": utc_now(),
        "claim_ceiling": "TEST_ENV_ONLY",
        "host_authenticity_verified": False,
        "ok": bool(four.get("ok")),
        "live_serve_four_layers_all_pass": bool(four.get("ok")),
        "honest_live_state": "NOT_ONLINE" if not four.get("ok") else "FOUR_LAYERS_PASS",
        "receipt": live_receipt,
        "evaluation": four,
        "owner_actions": actions,
        "owner_action_classes": ["PC_LOGIN", "GUI_RESTART", "VM_APPROVAL"],
        "tailscale_up_login_executed": False,
        "serve_config_modified": False,
        "fake_online_claim": False,
        "policy_ref": str(ROOT / "config" / "tailscale-policy.json"),
        "policy_serve_target": policy["serve_target"],
    }
    atomic_write_json(ROOT / "evidence" / "05-TAILSCALE-FOUR-LAYERS.json", four_receipt)
    print(json.dumps({
        "ok": True,
        "rca": rca_receipt["rca"],
        "live_four_layers_ok": four_receipt["ok"],
        "remaining": four.get("remaining_conditions", []),
        "owner_actions": actions,
        "auth_matrix_ok": auth["ok"],
    }, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
