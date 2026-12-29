from __future__ import annotations

import copy
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from courier2 import tailscale as ts  # noqa: E402


DOMAIN = "muse.example-tailnet.ts.net"
TARGET = "http://127.0.0.1:18766"
NOW = datetime(2026, 12, 29, 12, 0, 0, tzinfo=timezone.utc)
FRESH = "2026-12-29T11:55:00Z"
STALE = "2026-12-29T11:00:00Z"
RAW = "s205-raw-token-never-persist"
OWNER = "owner@example-tailnet.ts.net"


def good_local() -> dict:
    return {
        "BackendState": "Running",
        "HaveNodeKey": True,
        "AuthURL": "",
        "Self": {
            "Online": True,
            "MagicDNSName": DOMAIN,
        },
    }


def good_serve_structured() -> dict:
    return {
        "config_present": True,
        "target": TARGET,
        "cert_ready": True,
        "magicdns_name": DOMAIN,
        "funnel_enabled": False,
        "checked_at_utc": FRESH,
    }


def good_serve_raw() -> dict:
    return {
        "TCP": {"443": {"HTTPS": True}},
        "Web": {
            f"{DOMAIN}:443": {
                "Handlers": {"/": {"Proxy": TARGET}},
            }
        },
        "AllowFunnel": {f"{DOMAIN}:443": False},
    }


def good_auth_matrix() -> dict:
    return {
        "serve_injected_header_used_only": True,
        "loopback_alone_rejected": True,
        "host_header_rejected": True,
        "positives": {
            "allowlisted_identity_and_valid_token": {"accepted": True},
        },
        "negatives": {
            "forged_header": {"rejected": True},
            "no_token": {"rejected": True},
            "wrong_token": {"rejected": True},
            "non_allowlist": {"rejected": True},
            "empty_allowlist": {"rejected": True},
        },
    }


def good_receipt() -> dict:
    return {
        "checked_at_utc": FRESH,
        "local_status": good_local(),
        "serve": good_serve_structured(),
        "muse_https": {
            "checked_from": "MUSE",
            "url": f"https://{DOMAIN}/status",
            "tls_verified": True,
            "https_ok": True,
            "status_code": 200,
            "checked_at_utc": FRESH,
        },
        "auth_matrix": good_auth_matrix(),
        "owner_action_required": False,
    }


def auth_config(header_allowlist=None, identity_allowlist=None, tokens=None) -> dict:
    return {
        "identity_header_allowlist": (
            ["Tailscale-User-Login"]
            if header_allowlist is None else header_allowlist
        ),
        "identity_allowlist": (
            [OWNER] if identity_allowlist is None else identity_allowlist
        ),
        "bearer_tokens": tokens if tokens is not None else [{
            "subject": OWNER,
            "algorithm": "sha256",
            "sha256_hex": ts.hash_token(RAW),
        }],
    }


def auth_headers(raw_token: str = RAW, identity: str = OWNER,
                 header: str = "Tailscale-User-Login", **extra) -> dict:
    headers = {
        header: identity,
        "Authorization": f"Bearer {raw_token}",
    }
    headers.update(extra)
    return headers


class TailscaleS205Tests(unittest.TestCase):
    def test_three_planes_are_independent_and_parse_serve_json(self):
        planes = ts.classify_planes(
            good_local(),
            good_serve_raw(),
            {"connector_pending": False},
            {"cert_ready": True},
        )
        self.assertEqual(planes["backend"]["BackendState"], "Running")
        self.assertTrue(planes["backend"]["self_online"])
        self.assertEqual(planes["backend"]["magicdns_name"], DOMAIN)
        self.assertTrue(planes["serve"]["serve_config_present"])
        self.assertTrue(planes["serve"]["exact_target"])
        self.assertTrue(planes["serve"]["cert_ready"])
        self.assertIs(planes["serve"]["funnel_enabled"], False)
        self.assertEqual(planes["serve"]["magicdns_name"], DOMAIN)
        self.assertIs(planes["connector"]["connector_pending"], False)
        self.assertEqual(planes["connector"]["source"], "VM_SIDE_INDEPENDENT")

    def test_no_state_with_node_key_is_not_judged_logged_out(self):
        local = {
            "BackendState": "NoState",
            "HaveNodeKey": True,
            "AuthURL": "",
            "Self": {"Online": False, "MagicDNSName": DOMAIN},
        }
        planes = ts.classify_planes(
            local, good_serve_structured(),
            {"connector_pending": False}, {"cert_ready": True},
        )
        self.assertIsNot(planes["backend"]["logged_in"], False)
        self.assertEqual(planes["backend"]["login_state"], "UNKNOWN")
        self.assertIn(
            "no_state_does_not_imply_not_logged_in", planes["rca"]
        )
        self.assertIn("magicdns_registered_neq_online", planes["rca"])

    def test_connector_missing_is_unknown_and_not_inferred_from_local(self):
        planes = ts.classify_planes(
            good_local(), good_serve_structured(), None, {"cert_ready": True}
        )
        self.assertIsNone(planes["connector"]["connector_pending"])
        self.assertEqual(planes["connector"]["state"], "unknown")
        self.assertIn("connector_unknown", planes["rca"])
        self.assertIsNone(
            ts.classify_planes(
                good_local(), good_serve_raw(),
                {"connector_pending": False}, None,
            )["serve"]["cert_ready"]
        )

    def test_four_layers_all_pass_with_full_criteria(self):
        criteria = {"tailscale": {"max_evidence_age_minutes": 15}}
        result = ts.evaluate_four_layers(good_receipt(), criteria, now=NOW)
        self.assertTrue(result["ok"])
        self.assertEqual(
            set(result["layer_results"]),
            {"TS-L1", "TS-L2", "TS-L3", "TS-L4"},
        )
        for layer in result["layer_results"].values():
            self.assertTrue(layer["ok"])
        self.assertEqual(result["remaining_conditions"], [])
        self.assertEqual(result["owner_actions"], [])

    def test_four_layers_accept_policy_criteria_and_custom_age(self):
        criteria = {
            "serve_target": TARGET,
            "max_evidence_age_minutes": 5,
            "magicdns_name": None,
        }
        result = ts.evaluate_four_layers(good_receipt(), criteria, now=NOW)
        self.assertTrue(result["ok"])
        stale = good_receipt()
        stale["checked_at_utc"] = "2026-12-29T11:54:59Z"
        stale["serve"]["checked_at_utc"] = "2026-12-29T11:54:59Z"
        stale["muse_https"]["checked_at_utc"] = "2026-12-29T11:54:59Z"
        result = ts.evaluate_four_layers(stale, criteria, now=NOW)
        self.assertFalse(result["ok"])
        self.assertFalse(result["layer_results"]["TS-L1"]["ok"])
        self.assertFalse(result["layer_results"]["TS-L2"]["ok"])
        self.assertFalse(result["layer_results"]["TS-L3"]["ok"])

    def test_ts_l1_requires_running_online_and_fresh(self):
        criteria = {"tailscale": {"max_evidence_age_minutes": 15}}
        cases = []
        r = good_receipt()
        r["local_status"]["Self"]["Online"] = False
        cases.append(("offline", r))
        r = good_receipt()
        del r["local_status"]["Self"]["Online"]
        cases.append(("missing_online", r))
        r = good_receipt()
        r["local_status"]["BackendState"] = "NoState"
        cases.append(("no_state", r))
        r = good_receipt()
        r["checked_at_utc"] = STALE
        cases.append(("stale", r))
        for name, receipt in cases:
            with self.subTest(name=name):
                result = ts.evaluate_four_layers(receipt, criteria, now=NOW)
                self.assertFalse(result["ok"])
                self.assertFalse(result["layer_results"]["TS-L1"]["ok"])

    def test_ts_l2_each_gate_and_explicit_funnel_false(self):
        criteria = {"tailscale": {"max_evidence_age_minutes": 15}}
        cases = []
        r = good_receipt()
        r["serve"]["config_present"] = False
        cases.append(("no_config", r))
        r = good_receipt()
        r["serve"]["target"] = "http://127.0.0.1:18767"
        cases.append(("wrong_target", r))
        r = good_receipt()
        r["serve"]["cert_ready"] = False
        cases.append(("cert_not_ready", r))
        r = good_receipt()
        del r["serve"]["funnel_enabled"]
        cases.append(("funnel_missing", r))
        r = good_receipt()
        r["serve"]["funnel_enabled"] = None
        cases.append(("funnel_none", r))
        r = good_receipt()
        r["serve"]["funnel_enabled"] = True
        cases.append(("funnel_true", r))
        r = good_receipt()
        r["serve"]["checked_at_utc"] = STALE
        cases.append(("stale", r))
        for name, receipt in cases:
            with self.subTest(name=name):
                result = ts.evaluate_four_layers(receipt, criteria, now=NOW)
                self.assertFalse(result["layer_results"]["TS-L2"]["ok"])
                self.assertFalse(result["ok"])

    def test_ts_l3_requires_muse_exact_url_tls_https_200_and_fresh(self):
        criteria = {"tailscale": {"max_evidence_age_minutes": 15}}
        cases = []
        for label, key, value in (
            ("wrong_source", "checked_from", "PC"),
            ("wrong_url_suffix", "url", f"https://{DOMAIN}/status/"),
            ("http_url", "url", f"http://{DOMAIN}/status"),
            ("tls_false", "tls_verified", False),
            ("https_false", "https_ok", False),
            ("status_201", "status_code", 201),
            ("stale", "checked_at_utc", STALE),
        ):
            r = good_receipt()
            r["muse_https"][key] = value
            cases.append((label, r))
        for name, receipt in cases:
            with self.subTest(name=name):
                result = ts.evaluate_four_layers(receipt, criteria, now=NOW)
                self.assertFalse(result["layer_results"]["TS-L3"]["ok"])
                self.assertFalse(result["ok"])

    def test_ts_l4_requires_all_negatives_positives_and_flags(self):
        criteria = {"tailscale": {"max_evidence_age_minutes": 15}}
        cases = []
        for negative in (
            "forged_header", "no_token", "wrong_token",
            "non_allowlist", "empty_allowlist",
        ):
            r = good_receipt()
            del r["auth_matrix"]["negatives"][negative]
            cases.append((f"missing_{negative}", r))
        r = good_receipt()
        r["auth_matrix"]["negatives"]["no_token"]["rejected"] = False
        cases.append(("negative_not_rejected", r))
        r = good_receipt()
        r["auth_matrix"]["positives"]["allowlisted_identity_and_valid_token"][
            "accepted"
        ] = False
        cases.append(("positive_not_accepted", r))
        for field in (
            "serve_injected_header_used_only",
            "loopback_alone_rejected",
            "host_header_rejected",
        ):
            r = good_receipt()
            r["auth_matrix"][field] = False
            cases.append((f"flag_{field}", r))
        for name, receipt in cases:
            with self.subTest(name=name):
                result = ts.evaluate_four_layers(receipt, criteria, now=NOW)
                self.assertFalse(result["layer_results"]["TS-L4"]["ok"])
                self.assertFalse(result["ok"])

    def test_owner_action_required_cannot_make_layers_pass(self):
        receipt = good_receipt()
        receipt["owner_action_required"] = True
        result = ts.evaluate_four_layers(
            receipt, {"tailscale": {"max_evidence_age_minutes": 15}}, now=NOW
        )
        self.assertFalse(result["ok"])
        self.assertIn("OWNER_ACTION_REQUIRED", result["remaining_conditions"])
        self.assertTrue(result["owner_actions"])
        self.assertFalse(result["layer_results"]["TS-L2"]["ok"] is True
                         and result["ok"])

    def test_auth_positive_and_token_errors(self):
        authorizer = ts.ServeIdentityAuthorizer(auth_config())
        self.assertEqual(
            authorizer.authorize(auth_headers(), "127.0.0.1", "/status"),
            (True, 200, "AUTHORIZED"),
        )
        self.assertEqual(authorizer.authorize({}, "127.0.0.1")[1], 401)
        no_auth = {"Tailscale-User-Login": OWNER}
        self.assertEqual(authorizer.authorize(no_auth, "127.0.0.1")[1], 401)
        self.assertEqual(
            authorizer.authorize(auth_headers("wrong"), "127.0.0.1")[1], 401
        )
        bad_scheme = auth_headers()
        bad_scheme["Authorization"] = f"Basic {RAW}"
        self.assertEqual(authorizer.authorize(bad_scheme, "127.0.0.1")[1], 401)

    def test_auth_untrusted_headers_host_loopback_and_allowlist_empty(self):
        authorizer = ts.ServeIdentityAuthorizer(auth_config())
        for name in (
            "X-Forwarded-User", "X-User", "X-Tailscale-User",
        ):
            with self.subTest(header=name):
                headers = {
                    name: OWNER,
                    "Authorization": f"Bearer {RAW}",
                }
                self.assertEqual(
                    authorizer.authorize(headers, "127.0.0.1")[1], 403
                )
        host_only = {"Host": OWNER, "Authorization": f"Bearer {RAW}"}
        self.assertEqual(authorizer.authorize(host_only, "127.0.0.1")[1], 403)
        loopback_only = {"Authorization": f"Bearer {RAW}"}
        self.assertEqual(
            authorizer.authorize(loopback_only, "127.0.0.1")[1], 403
        )
        forged_with_valid = auth_headers(**{"X-Forwarded-User": OWNER})
        self.assertEqual(
            authorizer.authorize(forged_with_valid, "127.0.0.1")[1], 403
        )
        non_allowlisted_value = auth_headers(identity="someone@example.com")
        self.assertEqual(
            authorizer.authorize(non_allowlisted_value, "127.0.0.1")[1], 403
        )
        empty_cfg = ts.ServeIdentityAuthorizer(
            auth_config(header_allowlist=[])
        )
        for token in (RAW, "wrong"):
            with self.subTest(token=token):
                self.assertEqual(
                    empty_cfg.authorize(auth_headers(token), "127.0.0.1")[1],
                    403,
                )
        untrusted_allow_cfg = ts.ServeIdentityAuthorizer({
            "identity_header_allowlist": ["X-Forwarded-User"],
            "identity_allowlist": [OWNER],
            "bearer_tokens": [{"sha256_hex": ts.hash_token(RAW)}],
        })
        self.assertEqual(
            untrusted_allow_cfg.authorize(
                {"X-Forwarded-User": OWNER,
                 "Authorization": f"Bearer {RAW}"},
                "127.0.0.1",
            )[1],
            403,
        )
        host_allow_cfg = ts.ServeIdentityAuthorizer({
            "identity_header_allowlist": ["Host"],
            "bearer_tokens": [{"sha256_hex": ts.hash_token(RAW)}],
        })
        self.assertEqual(
            host_allow_cfg.authorize(
                {"Host": OWNER, "Authorization": f"Bearer {RAW}"},
                "127.0.0.1",
            )[1],
            403,
        )

    def test_auth_config_supports_both_bearer_shapes(self):
        digest = ts.hash_token(RAW)
        for config in (
            {
                "identity_header_allowlist": ["Tailscale-User-Login"],
                "identity_allowlist": [OWNER],
                "bearer_token": {
                    "subject": OWNER,
                    "algorithm": "sha256",
                    "sha256_hex": digest,
                },
            },
            {"identity_allowlist": [OWNER], "bearer_tokens": [digest]},
            {"identity_allowlist": [OWNER],
             "bearer_tokens": [{"token_hash": f"sha256:{digest}"}]},
        ):
            with self.subTest(config=config):
                authorizer = ts.ServeIdentityAuthorizer(config)
                ok, code, _ = authorizer.authorize(
                    auth_headers(), "127.0.0.1"
                )
                self.assertTrue(ok)
                self.assertEqual(code, 200)
        prefixed = ts.ServeIdentityAuthorizer({
            "identity_header_allowlist": ["Tailscale-User-Login"],
            "identity_allowlist": [OWNER],
            "bearer_token": {"sha256_hex": f"sha256:{digest}"},
        })
        self.assertEqual(
            prefixed.authorize(auth_headers(), "127.0.0.1")[1], 200
        )

    def test_auth_rejects_raw_token_fields_and_non_hash_values(self):
        digest = ts.hash_token(RAW)
        bad_configs = [
            {"raw_token": RAW},
            {"bearer_tokens": [{"sha256_hex": digest, "raw_token": RAW}]},
            {"bearer_token": {"token": RAW}},
            {"bearer_token": {"sha256_hex": digest, "raw": RAW}},
            {"bearer_tokens": [RAW]},
            {"bearer_token": "not-a-sha256-hex"},
        ]
        for config in bad_configs:
            with self.subTest(config=list(config)):
                with self.assertRaises(ValueError) as caught:
                    ts.ServeIdentityAuthorizer(config)
                self.assertNotIn(RAW, str(caught.exception))

    def test_token_hash_and_generate_record_are_hash_only(self):
        expected = hashlib.sha256(RAW.encode("utf-8")).hexdigest()
        self.assertEqual(ts.hash_token(RAW), expected)
        self.assertRegex(ts.hash_token(RAW), r"^[0-9a-f]{64}$")
        record = ts.generate_token_record(OWNER, RAW)
        self.assertEqual(record["subject"], OWNER)
        self.assertEqual(record["sha256_hex"], expected)
        self.assertNotIn("raw_token", record)
        self.assertNotIn(RAW, json.dumps(record, sort_keys=True))
        generated = ts.generate_token_record(OWNER)
        self.assertRegex(generated["sha256_hex"], r"^[0-9a-f]{64}$")
        self.assertNotIn("raw_token", generated)

    def test_rotate_list_config_revokes_old_and_writes_no_raw_file(self):
        old_raw = "s205-old-raw-token"
        new_raw = "s205-new-raw-token"
        other_raw = "s205-other-raw-token"
        old_hash = ts.hash_token(old_raw)
        other_hash = ts.hash_token(other_raw)
        config = auth_config(tokens=[
            {"subject": OWNER, "sha256_hex": old_hash},
            {"subject": "other@example-tailnet.ts.net",
             "sha256_hex": other_hash},
        ])
        new_config, ledger, raw_once = ts.rotate_token_hashes(
            config, OWNER, new_raw
        )
        self.assertEqual(raw_once, new_raw)
        self.assertEqual(config["bearer_tokens"][0]["sha256_hex"], old_hash)
        self.assertIn(old_hash, ledger["revoked_token_hashes"])
        self.assertEqual(ledger["active_token_hash"], ts.hash_token(new_raw))
        self.assertEqual(ledger["event_type"], "TOKEN_HASH_ROTATED")
        self.assertNotIn(old_hash, json.dumps(new_config))
        self.assertIn(ts.hash_token(new_raw), json.dumps(new_config))
        self.assertIn(other_hash, json.dumps(new_config))
        blob = json.dumps({"config": new_config, "ledger": ledger})
        for raw in (old_raw, new_raw, other_raw):
            self.assertNotIn(raw, blob)

        rotated = ts.ServeIdentityAuthorizer(new_config)
        self.assertEqual(
            rotated.authorize(auth_headers(new_raw), "127.0.0.1")[1], 200
        )
        self.assertEqual(
            rotated.authorize(auth_headers(old_raw), "127.0.0.1")[1], 401
        )
        self.assertEqual(
            rotated.authorize(auth_headers(other_raw), "127.0.0.1")[1], 200
        )
        with tempfile.TemporaryDirectory() as tmp:
            token_file = Path(tmp) / "token-ledger.json"
            token_file.write_text(blob, encoding="utf-8")
            persisted = token_file.read_text(encoding="utf-8")
            for raw in (old_raw, new_raw, other_raw):
                self.assertNotIn(raw, persisted)
            self.assertIn(ts.hash_token(new_raw), persisted)

    def test_rotate_dict_config_and_generated_token_once(self):
        old_raw = "s205-dict-old-token"
        old_hash = ts.hash_token(old_raw)
        config = {
            "identity_header_allowlist": ["Tailscale-User-Login"],
            "identity_allowlist": [OWNER],
            "bearer_token": {
                "subject": OWNER,
                "algorithm": "sha256",
                "sha256_hex": old_hash,
            },
        }
        new_config, ledger, raw_once = ts.rotate_token_hashes(config, OWNER)
        self.assertIsInstance(raw_once, str)
        self.assertTrue(raw_once)
        self.assertEqual(
            new_config["bearer_token"]["sha256_hex"], ts.hash_token(raw_once)
        )
        self.assertNotIn(old_hash, json.dumps(new_config))
        self.assertIn(old_hash, ledger["revoked_token_hashes"])
        for raw in (old_raw, raw_once):
            self.assertNotIn(raw, json.dumps([new_config, ledger]))
        authorizer = ts.ServeIdentityAuthorizer(new_config)
        self.assertEqual(
            authorizer.authorize(auth_headers(raw_once), "127.0.0.1")[1], 200
        )
        self.assertEqual(
            authorizer.authorize(auth_headers(old_raw), "127.0.0.1")[1], 401
        )

    def test_classify_owner_actions_mapping(self):
        no_state_local = {
            "BackendState": "NoState",
            "HaveNodeKey": True,
            "AuthURL": "",
            "Self": {"Online": False, "MagicDNSName": DOMAIN},
        }
        planes = ts.classify_planes(
            no_state_local, good_serve_raw(),
            {"connector_pending": False}, {"cert_ready": True},
        )
        actions = ts.classify_owner_actions(planes, {"ok": False})
        classes = [action["class"] for action in actions]
        self.assertIn("PC_LOGIN", classes)
        self.assertTrue(all("reason" in action for action in actions))

        planes = ts.classify_planes(
            good_local(), None, {"connector_pending": False},
            {"cert_ready": True},
        )
        actions = ts.classify_owner_actions(planes, {"ok": False})
        self.assertEqual([a["class"] for a in actions], ["PC_LOGIN"])
        self.assertIn("SERVE_CONFIG_MISSING", actions[0]["reason"])

        planes["gui_blocked"] = True
        actions = ts.classify_owner_actions(planes, {"ok": False})
        self.assertEqual([a["class"] for a in actions], ["GUI_RESTART"])

        planes_pending = ts.classify_planes(
            good_local(), good_serve_raw(), {"connector_pending": True},
            {"cert_ready": True},
        )
        self.assertEqual(
            [a["class"] for a in ts.classify_owner_actions(
                planes_pending, {"ok": False}
            )],
            ["VM_APPROVAL"],
        )
        planes_unknown = ts.classify_planes(
            good_local(), good_serve_raw(), None, {"cert_ready": True}
        )
        self.assertEqual(
            [a["class"] for a in ts.classify_owner_actions(
                planes_unknown, {"ok": False}
            )],
            ["VM_APPROVAL"],
        )
        planes_ok = ts.classify_planes(
            good_local(), good_serve_raw(), {"connector_pending": False},
            {"cert_ready": True},
        )
        self.assertEqual(
            ts.classify_owner_actions(planes_ok, {"ok": True}), []
        )

    def test_live_snapshot_success_and_no_up_or_login_commands(self):
        calls: list[list[str]] = []

        def fake_run(args, **kwargs):
            calls.append(list(args))
            if args == ["tailscale", "status", "--json"]:
                return subprocess.CompletedProcess(
                    args, 0, json.dumps(good_local()), ""
                )
            if args == ["tailscale", "serve", "status"]:
                text = (
                    f"https://{DOMAIN} (tailnet only)\n"
                    f"|-- / proxy {TARGET}\n"
                )
                return subprocess.CompletedProcess(args, 0, text, "")
            return subprocess.CompletedProcess(args, 1, "", "unexpected")

        with mock.patch.object(
            ts.subprocess, "run", side_effect=fake_run
        ):
            snapshot = ts.live_snapshot({
                "connector": {"connector_pending": False},
            })
        self.assertTrue(snapshot["ok"])
        self.assertEqual(snapshot["errors"], [])
        self.assertEqual(calls, [
            ["tailscale", "status", "--json"],
            ["tailscale", "serve", "status"],
        ])
        for command in calls:
            self.assertNotIn("up", command)
            self.assertNotIn("login", command)
        self.assertEqual(
            snapshot["planes"]["backend"]["BackendState"], "Running"
        )
        self.assertTrue(
            snapshot["planes"]["serve"]["serve_config_present"]
        )
        self.assertTrue(snapshot["planes"]["serve"]["exact_target"])
        self.assertIs(
            snapshot["planes"]["serve"]["funnel_enabled"], False
        )
        self.assertIs(
            snapshot["planes"]["connector"]["connector_pending"], False
        )

    def test_live_snapshot_fail_closed_on_parse_or_command_errors(self):
        def fake_bad_status(args, **kwargs):
            if args == ["tailscale", "status", "--json"]:
                return subprocess.CompletedProcess(args, 0, "{not-json", "")
            return subprocess.CompletedProcess(
                args, 0, f"https://{DOMAIN} (tailnet only)", ""
            )

        with mock.patch.object(
            ts.subprocess, "run", side_effect=fake_bad_status
        ):
            snapshot = ts.live_snapshot()
        self.assertFalse(snapshot["ok"])
        self.assertIn("TAILSCALE_STATUS_JSON_INVALID", snapshot["errors"])

        def fake_bad_serve(args, **kwargs):
            if args == ["tailscale", "status", "--json"]:
                return subprocess.CompletedProcess(
                    args, 0, json.dumps(good_local()), ""
                )
            return subprocess.CompletedProcess(args, 0, "garbage output", "")

        with mock.patch.object(
            ts.subprocess, "run", side_effect=fake_bad_serve
        ):
            snapshot = ts.live_snapshot()
        self.assertFalse(snapshot["ok"])
        self.assertIn(
            "TAILSCALE_SERVE_STATUS_PARSE_FAILED", snapshot["errors"]
        )

        with mock.patch.object(
            ts.subprocess, "run", side_effect=FileNotFoundError("tailscale")
        ):
            snapshot = ts.live_snapshot()
        self.assertFalse(snapshot["ok"])
        self.assertTrue(snapshot["errors"])


if __name__ == "__main__":
    unittest.main()
