"""Tailscale plane RCA, four-layer acceptance, and hash-only bearer auth.

All checks are fail-closed.  Raw bearer tokens are accepted only as in-memory
arguments; persisted configuration, records, and ledgers carry SHA-256 hex
digests only.
"""

from __future__ import annotations

import copy
import hmac
import json
import re
import secrets
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

try:  # package import and direct-module import compatibility
    from .util import parse_utc, sha256_hex, utc_now
except ImportError:  # pragma: no cover
    from util import parse_utc, sha256_hex, utc_now


DEFAULT_IDENTITY_HEADER = "Tailscale-User-Login"
DEFAULT_MAX_EVIDENCE_AGE_MINUTES = 15
REQUIRED_LAYERS = ("TS-L1", "TS-L2", "TS-L3", "TS-L4")

UNTRUSTED_IDENTITY_HEADERS = frozenset({
    "host",
    "x-forwarded-user",
    "x-user",
    "x-tailscale-user",
    "x-forwarded-for",
})
FORGED_IDENTITY_HEADERS = frozenset({
    "x-forwarded-user",
    "x-user",
    "x-tailscale-user",
})
_KNOWN_IDENTITY_HEADERS = frozenset({
    "tailscale-user-login",
    "tailscale-user-name",
    "tailscale-user-profile-pic",
    "tailscale-user-tailnet",
    "x-forwarded-user",
    "x-user",
    "x-tailscale-user",
    "x-auth-request-user",
    "x-remote-user",
    "x-identity",
})
_HASH_FIELD_KEYS = ("sha256_hex", "token_hash", "sha256", "hash", "digest")
_HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
_POLICY_PATH = Path(__file__).resolve().parents[2] / "config" / "tailscale-policy.json"


def _policy() -> dict[str, Any]:
    try:
        data = json.loads(_POLICY_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _clean_dns_name(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    text = value.strip()
    while text.endswith("."):
        text = text[:-1]
    return text or None


def _is_true(value: Any) -> bool:
    return value is True


def _as_mapping(value: Any) -> dict[str, Any]:
    if isinstance(value, Mapping):
        return {str(k): v for k, v in value.items()}
    return {}


def _first_bool(*values: Any) -> bool | None:
    for value in values:
        if isinstance(value, bool):
            return value
    return None


def _parse_serve_text(text: str) -> dict[str, Any] | None:
    """Parse plain ``tailscale serve status`` output fail-closed."""

    raw = text.strip()
    if not raw:
        return None
    lower = raw.lower()
    if "no serve config" in lower or "serve is not configured" in lower:
        return {
            "config_present": False,
            "target": None,
            "funnel_enabled": None,
            "magicdns_name": None,
            "cert_ready": None,
        }
    url_match = re.search(r"https://([^/\s:]+)", raw, re.IGNORECASE)
    proxy_match = re.search(r"proxy\s+(\S+)", raw, re.IGNORECASE)
    if not url_match and not proxy_match:
        return None
    funnel_enabled: bool | None = None
    if re.search(r"\(funnel\s+on\)|funnel\s+(?:on|enabled)", raw, re.IGNORECASE):
        funnel_enabled = True
    elif re.search(r"\(tailnet\s+only\)|funnel\s+(?:off|disabled)", raw, re.IGNORECASE):
        funnel_enabled = False
    return {
        "config_present": True,
        "target": proxy_match.group(1) if proxy_match else None,
        "funnel_enabled": funnel_enabled,
        "magicdns_name": (
            _clean_dns_name(url_match.group(1)) if url_match else None
        ),
        "cert_ready": None,
    }


def _normalize_serve_status(serve_status: Any) -> tuple[dict[str, Any] | None, bool]:
    """Return (serve dict, parse_ok)."""

    if serve_status is None:
        return {}, True
    if isinstance(serve_status, Mapping):
        data = {str(k): v for k, v in serve_status.items()}
        if not any(k in data for k in (
            "Web", "web", "TCP", "tcp", "Handlers", "config_present",
            "serve_config_present", "target", "serve_target", "AllowFunnel",
            "funnel_enabled", "cert_ready",
        )):
            for wrapper in ("serve", "serve_status"):
                if isinstance(data.get(wrapper), Mapping):
                    return _normalize_serve_status(data[wrapper])
        return data, True
    if isinstance(serve_status, str):
        text = serve_status.strip()
        if not text:
            return {}, True
        if text.startswith(("{", "[")):
            try:
                parsed = json.loads(text)
            except ValueError:
                return None, False
            if not isinstance(parsed, Mapping):
                return None, False
            return _normalize_serve_status(parsed)
        parsed_text = _parse_serve_text(text)
        if parsed_text is None:
            return None, False
        return parsed_text, True
    return None, False


def _serve_targets(serve: Mapping[str, Any]) -> list[str]:
    targets: list[str] = []
    for key in ("target", "serve_target", "proxy", "upstream"):
        value = serve.get(key)
        if isinstance(value, str) and value.strip():
            targets.append(value.strip())
    for web_key in ("Web", "web"):
        web = serve.get(web_key)
        if not isinstance(web, Mapping):
            continue
        for entry in web.values():
            if not isinstance(entry, Mapping):
                continue
            direct = entry.get("Proxy", entry.get("proxy"))
            if isinstance(direct, str) and direct.strip():
                targets.append(direct.strip())
            handlers = entry.get("Handlers", entry.get("handlers"))
            if isinstance(handlers, Mapping):
                for handler in handlers.values():
                    if isinstance(handler, Mapping):
                        proxy = handler.get("Proxy", handler.get("proxy"))
                        if isinstance(proxy, str) and proxy.strip():
                            targets.append(proxy.strip())
    handlers = serve.get("Handlers", serve.get("handlers"))
    if isinstance(handlers, Mapping):
        for handler in handlers.values():
            if isinstance(handler, Mapping):
                proxy = handler.get("Proxy", handler.get("proxy"))
                if isinstance(proxy, str) and proxy.strip():
                    targets.append(proxy.strip())
    return targets


def _serve_magicdns(serve: Mapping[str, Any]) -> str | None:
    for key in ("magicdns_name", "magicdns", "MagicDNSName"):
        name = _clean_dns_name(serve.get(key))
        if name:
            return name
    for web_key in ("Web", "web"):
        web = serve.get(web_key)
        if isinstance(web, Mapping):
            keys = list(web.keys())
            for key in keys:
                text = str(key)
                host = text.rsplit(":", 1)[0] if text.rsplit(":", 1)[-1].isdigit() else text
                name = _clean_dns_name(host)
                if name:
                    return name
    return None


def _cert_ready(cert_state: Any, serve: Mapping[str, Any],
                magicdns_name: str | None) -> bool | None:
    if isinstance(cert_state, bool):
        return cert_state
    if isinstance(cert_state, Mapping):
        explicit = _first_bool(
            cert_state.get("cert_ready"),
            cert_state.get("ready"),
            cert_state.get("ok"),
        )
        if explicit is not None:
            return explicit
        status = cert_state.get("status", cert_state.get("state"))
        if isinstance(status, str):
            low = status.strip().lower()
            if low in {"ready", "valid", "issued", "active", "ok"}:
                return True
            if low in {"missing", "none", "not_ready", "invalid", "error"}:
                return False
        domains: list[str] = []
        for key in ("CertDomains", "cert_domains", "domains", "certificates"):
            value = cert_state.get(key)
            if isinstance(value, str):
                domains.append(value)
            elif isinstance(value, (list, tuple, set)):
                for item in value:
                    if isinstance(item, str):
                        domains.append(item)
                    elif isinstance(item, Mapping):
                        for subkey in ("domain", "name", "dns_name"):
                            if isinstance(item.get(subkey), str):
                                domains.append(item[subkey])
        if domains:
            clean = {_clean_dns_name(item) for item in domains}
            if magicdns_name:
                return magicdns_name.lower() in {
                    d.lower() for d in clean if isinstance(d, str)
                }
            return True
    if isinstance(cert_state, str):
        low = cert_state.strip().lower()
        if low in {"ready", "valid", "issued", "active", "ok"}:
            return True
        if low in {"missing", "none", "not_ready", "invalid", "error"}:
            return False
    explicit = _first_bool(
        serve.get("cert_ready"),
        serve.get("CertReady"),
        serve.get("certificate_ready"),
    )
    return explicit


def _funnel_enabled(serve: Mapping[str, Any]) -> bool | None:
    for key in ("funnel_enabled", "FunnelEnabled"):
        if key in serve:
            value = serve.get(key)
            return value if isinstance(value, bool) else None
    if "funnel" in serve:
        value = serve.get("funnel")
        if isinstance(value, bool):
            return value
    for key in ("AllowFunnel", "allow_funnel", "Funnel"):
        allow = serve.get(key)
        if isinstance(allow, bool):
            return allow
        if isinstance(allow, Mapping) and allow:
            values: list[bool] = []
            for value in allow.values():
                if isinstance(value, bool):
                    values.append(value)
                elif isinstance(value, str):
                    low = value.strip().lower()
                    if low in {"on", "true", "enabled", "yes"}:
                        values.append(True)
                    elif low in {"off", "false", "disabled", "no"}:
                        values.append(False)
                elif isinstance(value, Mapping):
                    enabled = value.get("enabled")
                    if isinstance(enabled, bool):
                        values.append(enabled)
            if values:
                return any(values)
    return None


def classify_planes(
    local_status: dict,
    serve_status: Any,
    connector_state: dict | None,
    cert_state: dict | None,
) -> dict:
    """Classify backend, serve, and VM connector planes independently."""

    local = _as_mapping(local_status)
    if "BackendState" not in local and "backend_state" not in local:
        for wrapper in ("local_status", "status"):
            if isinstance(local.get(wrapper), Mapping):
                local = _as_mapping(local[wrapper])
                break
    self_obj = _as_mapping(local.get("Self", local.get("self")))

    state_raw = local.get("BackendState", local.get("backend_state"))
    backend_state = state_raw if isinstance(state_raw, str) else None
    have_node_key = _first_bool(
        local.get("HaveNodeKey"),
        local.get("have_node_key"),
        self_obj.get("HaveNodeKey"),
        self_obj.get("have_node_key"),
    )
    auth_raw = local.get("AuthURL", local.get("auth_url"))
    auth_url = auth_raw if isinstance(auth_raw, str) else None
    if auth_url is None and auth_raw is not None:
        auth_url = str(auth_raw)
    auth_url_present = isinstance(auth_url, str) and bool(auth_url.strip())

    self_online = _first_bool(
        local.get("self_online"),
        self_obj.get("Online"),
        self_obj.get("online"),
    )
    magicdns_name = _clean_dns_name(
        self_obj.get("MagicDNSName")
        or self_obj.get("DNSName")
        or local.get("MagicDNSName")
        or local.get("DNSName")
        or local.get("magicdns_name")
    )
    magicdns_registered = _first_bool(
        local.get("magicdns_registered"),
        self_obj.get("magicdns_registered"),
    )
    if magicdns_registered is None:
        magicdns_registered = bool(magicdns_name)

    if auth_url_present:
        logged_in: bool | None = False
        login_state = "NEEDS_LOGIN"
    elif backend_state == "NoState":
        logged_in = None
        login_state = "UNKNOWN"
    elif backend_state == "Running" and have_node_key is True:
        logged_in = True
        login_state = "LOGGED_IN"
    elif have_node_key is False:
        logged_in = False
        login_state = "NO_NODE_KEY"
    else:
        logged_in = None
        login_state = "UNKNOWN"

    no_state_with_key = (
        backend_state == "NoState"
        and have_node_key is True
        and not auth_url_present
    )

    backend_plane = {
        "BackendState": backend_state,
        "HaveNodeKey": have_node_key,
        "AuthURL": auth_url,
        "magicdns_registered": magicdns_registered,
        "self_online": self_online,
        "magicdns_name": magicdns_name,
        "backend_state": backend_state,
        "have_node_key": have_node_key,
        "auth_url": auth_url,
        "auth_url_present": auth_url_present,
        "logged_in": logged_in,
        "login_state": login_state,
    }

    serve, serve_parse_ok = _normalize_serve_status(serve_status)
    serve = serve or {}
    raw_policy_target = _policy().get("serve_target")
    expected_target = raw_policy_target if isinstance(raw_policy_target, str) else None
    targets = _serve_targets(serve)
    serve_magicdns = _serve_magicdns(serve)
    resolved_magicdns = serve_magicdns or magicdns_name
    cert_ready = _cert_ready(cert_state, serve, resolved_magicdns)

    config_present = None
    for key in ("serve_config_present", "config_present", "present"):
        if isinstance(serve.get(key), bool):
            config_present = serve[key]
            break
    if config_present is None:
        if not serve or not serve_parse_ok:
            config_present = False
        else:
            web = serve.get("Web", serve.get("web"))
            tcp = serve.get("TCP", serve.get("tcp"))
            handlers = serve.get("Handlers", serve.get("handlers"))
            allow = serve.get("AllowFunnel", serve.get("allow_funnel"))
            config_present = bool(
                targets
                or (isinstance(web, Mapping) and bool(web))
                or (isinstance(tcp, Mapping) and bool(tcp))
                or (isinstance(handlers, Mapping) and bool(handlers))
                or (isinstance(allow, Mapping) and bool(allow))
                or serve_magicdns
            )

    if targets:
        exact_target = (
            expected_target is not None
            and all(target == expected_target for target in targets)
        )
    else:
        exact_target = (
            serve.get("exact_target") is True and expected_target is not None
        )

    funnel_enabled = _funnel_enabled(serve)
    serve_plane = {
        "serve_config_present": config_present,
        "config_present": config_present,
        "exact_target": exact_target,
        "target": targets[0] if targets else None,
        "targets": targets,
        "cert_ready": cert_ready,
        "funnel_enabled": funnel_enabled,
        "magicdns_name": serve_magicdns or resolved_magicdns,
    }

    connector = _as_mapping(connector_state)
    connector_pending: bool | None = _first_bool(
        connector.get("connector_pending"),
        connector.get("pending"),
    )
    if connector_pending is None and isinstance(connector_state, bool):
        connector_pending = connector_state
    connector_status = connector.get("state", connector.get("status"))
    if connector_pending is None and isinstance(connector_status, str):
        low = connector_status.strip().lower()
        if low == "pending":
            connector_pending = True
        elif low in {"connected", "approved", "ready", "ok", "active"}:
            connector_pending = False
        elif low in {"unknown", ""}:
            connector_pending = None
    if connector_pending is None:
        connected = connector.get("connected")
        if connected is True:
            connector_pending = False
        elif connected is False:
            connector_pending = True
    if isinstance(connector_state, str):
        low = connector_state.strip().lower()
        if low == "pending":
            connector_pending = True
        elif low in {"connected", "approved", "ready", "ok"}:
            connector_pending = False
    connector_plane = {
        "connector_pending": connector_pending,
        "state": (
            "pending" if connector_pending is True
            else "connected" if connector_pending is False
            else "unknown"
        ),
        "source": "VM_SIDE_INDEPENDENT",
    }

    rca: list[str] = []
    if backend_state is None:
        rca.append("backend_state_unknown")
    elif backend_state != "Running":
        rca.append("backend_not_running")
    if self_online is False:
        rca.append("self_not_online")
    if magicdns_registered and self_online is not True:
        rca.append("magicdns_registered_neq_online")
    if no_state_with_key:
        rca.append("no_state_does_not_imply_not_logged_in")
    if auth_url_present:
        rca.append("auth_url_present")
    if not config_present:
        rca.append("serve_config_missing")
    elif not exact_target:
        rca.append("serve_target_mismatch")
    if cert_ready is True:
        pass
    elif cert_ready is False:
        rca.append("cert_not_ready")
    else:
        rca.append("cert_unknown")
    if funnel_enabled is True:
        rca.append("funnel_enabled")
    elif funnel_enabled is None:
        rca.append("funnel_unknown")
    if connector_pending is True:
        rca.append("connector_pending")
    elif connector_pending is None:
        rca.append("connector_unknown")

    return {
        "backend": backend_plane,
        "serve": serve_plane,
        "connector": connector_plane,
        "rca": rca,
        "rca_codes": list(rca),
    }


def _normalize_hash(value: Any) -> str:
    if not isinstance(value, str):
        raise ValueError("TOKEN_HASH_INVALID")
    text = value.strip().lower()
    if text.startswith("sha256:"):
        text = text[7:]
    if not _HEX64_RE.fullmatch(text):
        raise ValueError("TOKEN_HASH_INVALID")
    return text


def hash_token(raw: str) -> str:
    """Return the lowercase 64-hex SHA-256 digest of a raw token."""

    if not isinstance(raw, str) or not raw:
        raise ValueError("TOKEN_MUST_BE_NON_EMPTY_STRING")
    return sha256_hex(raw.encode("utf-8"))


def _raw_key_forbidden(key: str) -> bool:
    norm = re.sub(r"[^a-z0-9]", "", key.lower())
    if norm in {
        "token",
        "rawtoken",
        "rawbearertoken",
        "tokenraw",
        "plaintexttoken",
        "tokplaintext",
        "unhashedtoken",
        "tokenvalue",
        "bearertokenvalue",
        "raw",
    }:
        return True
    return (
        ("raw" in norm or "plaintext" in norm or "unhashed" in norm)
        and "token" in norm
    )


def _reject_raw_fields(value: Any, path: str = "$") -> None:
    if isinstance(value, Mapping):
        for key, child in value.items():
            if not isinstance(key, str):
                raise ValueError("AUTH_CONFIG_KEY_INVALID")
            if _raw_key_forbidden(key):
                raise ValueError("RAW_TOKEN_FIELD_FORBIDDEN")
            _reject_raw_fields(child, f"{path}.{key}")
    elif isinstance(value, (list, tuple)):
        for index, child in enumerate(value):
            _reject_raw_fields(child, f"{path}[{index}]")


def _record_hash(record: Any) -> str:
    if isinstance(record, str):
        return _normalize_hash(record)
    if not isinstance(record, Mapping):
        raise ValueError("BEARER_TOKEN_RECORD_INVALID")
    found: list[str] = []
    for key in _HASH_FIELD_KEYS:
        if key in record:
            value = record.get(key)
            if value is None:
                continue
            found.append(_normalize_hash(value))
    if not found:
        raise ValueError("BEARER_TOKEN_HASH_MISSING")
    if len(set(found)) != 1:
        raise ValueError("BEARER_TOKEN_HASH_CONFLICT")
    return found[0]


def _record_active(record: Any) -> bool:
    if isinstance(record, str):
        return True
    if not isinstance(record, Mapping):
        return False
    if record.get("revoked") is True:
        return False
    if record.get("active") is False:
        return False
    status = record.get("status", record.get("state"))
    if isinstance(status, str) and status.strip().lower() in {
        "revoked", "inactive", "disabled",
    }:
        return False
    if record.get("revoked_at_utc"):
        return False
    return True


def _name_list(value: Any, default: list[str]) -> list[str]:
    if value is None:
        return list(default)
    if isinstance(value, str):
        return [part.strip() for part in value.split(",") if part.strip()]
    if isinstance(value, (list, tuple, set)):
        return [item.strip() for item in value
                if isinstance(item, str) and item.strip()]
    raise ValueError("ALLOWLIST_INVALID")


def _headers_to_map(headers: Any) -> tuple[dict[str, str], bool]:
    if headers is None:
        return {}, False
    try:
        items = list(headers.items())
    except AttributeError:
        return {}, True
    result: dict[str, str] = {}
    conflict = False
    for key, value in items:
        name = str(key).strip().lower()
        if not name:
            continue
        if isinstance(value, (list, tuple)):
            text = ",".join(str(v) for v in value)
        elif isinstance(value, bytes):
            text = value.decode("utf-8", errors="replace")
        else:
            text = str(value)
        text = text.strip()
        if name in result and result[name] != text:
            conflict = True
        result[name] = text
    return result, conflict


class ServeIdentityAuthorizer:
    """Authorize requests using allowlisted serve identity + hash-only bearer."""

    def __init__(self, auth_config: dict[str, Any] | None = None):
        if auth_config is None:
            config: dict[str, Any] = {}
        elif isinstance(auth_config, Mapping):
            config = copy.deepcopy(dict(auth_config))
        else:
            raise ValueError("AUTH_CONFIG_MUST_BE_OBJECT")

        _reject_raw_fields(config)

        self._identity_headers = _name_list(
            config.get("identity_header_allowlist"),
            [DEFAULT_IDENTITY_HEADER],
        )
        # Fail closed: missing identity_allowlist means an empty allowlist,
        # never "any identity is allowed".
        self._identity_values: set[str] | None = set()
        for key in ("identity_allowlist", "allowed_identities", "identity_values"):
            if key in config:
                values = _name_list(config.get(key), [])
                self._identity_values = set(values)
                break

        hashes: list[str] = []
        if "bearer_tokens" in config:
            tokens = config.get("bearer_tokens")
            if tokens is None:
                tokens = []
            if not isinstance(tokens, (list, tuple)):
                raise ValueError("BEARER_TOKENS_MUST_BE_LIST")
            for record in tokens:
                if _record_active(record):
                    hashes.append(_record_hash(record))
        if "bearer_token" in config:
            token = config.get("bearer_token")
            if token is not None and _record_active(token):
                hashes.append(_record_hash(token))
        top_hash_fields = {
            key: config[key]
            for key in _HASH_FIELD_KEYS
            if key in config and config[key] is not None
        }
        if top_hash_fields:
            hashes.append(_record_hash(top_hash_fields))
        self._token_hashes = tuple(dict.fromkeys(hashes))

    def __repr__(self) -> str:
        return f"ServeIdentityAuthorizer(headers={len(self._identity_headers)})"

    def _token_matches(self, candidate: str) -> bool:
        if not isinstance(candidate, str) or not candidate:
            return False
        digest = hash_token(candidate)
        matched = False
        for expected in self._token_hashes:
            if hmac.compare_digest(digest, expected):
                matched = True
        return matched

    def authorize(
        self,
        headers: Any,
        client_ip: str,
        path: str | None = None,
    ) -> tuple[bool, int, str]:
        # client_ip/path are intentionally not identity or authentication inputs.
        del client_ip, path
        hmap, conflict = _headers_to_map(headers)
        if conflict:
            return False, 403, "AMBIGUOUS_IDENTITY_HEADERS"

        for name in FORGED_IDENTITY_HEADERS:
            if hmap.get(name):
                return False, 403, "FORGED_IDENTITY_HEADER"

        trusted_headers = [
            name.lower() for name in self._identity_headers
            if name.lower() not in UNTRUSTED_IDENTITY_HEADERS
        ]
        if not trusted_headers or (
            self._identity_values is not None and not self._identity_values
        ):
            return False, 403, "IDENTITY_ALLOWLIST_EMPTY"

        for name, value in hmap.items():
            if not value or name in trusted_headers:
                continue
            if name in UNTRUSTED_IDENTITY_HEADERS and name not in FORGED_IDENTITY_HEADERS:
                continue
            identity_like = (
                name in _KNOWN_IDENTITY_HEADERS
                or (name.startswith("tailscale-user-"))
                or (name.startswith("x-") and name.endswith("-user"))
                or (name.startswith("x-") and name.endswith("-login"))
            )
            if identity_like:
                return False, 403, "IDENTITY_HEADER_NOT_ALLOWLISTED"

        auth_header = hmap.get("authorization", "")
        if not auth_header:
            return False, 401, "BEARER_TOKEN_MISSING"
        parts = auth_header.split()
        if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1]:
            return False, 401, "BEARER_TOKEN_MISSING"
        if not self._token_matches(parts[1]):
            return False, 401, "BEARER_TOKEN_INVALID"

        identities: list[str] = []
        for name in dict.fromkeys(trusted_headers):
            value = hmap.get(name, "")
            if value:
                identities.append(value)
        if not identities:
            return False, 403, "IDENTITY_HEADER_NOT_ALLOWLISTED"
        if len(set(identities)) != 1:
            return False, 403, "IDENTITY_AMBIGUOUS"
        identity = identities[0]
        if "," in identity:
            return False, 403, "IDENTITY_INVALID"
        if self._identity_values is not None and identity not in self._identity_values:
            return False, 403, "IDENTITY_NOT_ALLOWLISTED"
        return True, 200, "AUTHORIZED"


def _resolve_now(now: Any) -> datetime | None:
    if now is None:
        return datetime.now(timezone.utc)
    if isinstance(now, datetime):
        if now.tzinfo is None:
            return now.replace(tzinfo=timezone.utc)
        return now.astimezone(timezone.utc)
    if isinstance(now, str):
        return parse_utc(now)
    return None


def _freshness(
    checked_at: Any,
    now: datetime | None,
    max_age_minutes: float | None,
) -> tuple[bool, float | None]:
    if now is None or max_age_minutes is None:
        return False, None
    if isinstance(checked_at, datetime):
        parsed = (
            checked_at.replace(tzinfo=timezone.utc)
            if checked_at.tzinfo is None
            else checked_at.astimezone(timezone.utc)
        )
    elif isinstance(checked_at, str):
        parsed = parse_utc(checked_at)
    else:
        parsed = None
    if parsed is None:
        return False, None
    age_seconds = (now - parsed).total_seconds()
    age_minutes = age_seconds / 60.0
    if age_seconds < 0:
        return False, age_minutes
    return age_seconds <= max_age_minutes * 60.0, age_minutes


def _max_age_minutes(criteria: Mapping[str, Any], ts_cfg: Mapping[str, Any]) -> float | None:
    raw = ts_cfg.get(
        "max_evidence_age_minutes",
        criteria.get("max_evidence_age_minutes"),
    )
    if raw is None:
        raw = _policy().get("max_evidence_age_minutes",
                            DEFAULT_MAX_EVIDENCE_AGE_MINUTES)
    if isinstance(raw, bool) or not isinstance(raw, (int, float)) or raw < 0:
        return None
    return float(raw)


def _layer_result(
    layer_id: str,
    checks: dict[str, bool],
    problems: list[str],
    age_minutes: float | None,
) -> dict[str, Any]:
    class _LayerResult(dict):
        """Dict result that also behaves truthy only when ``ok`` is true."""

        def __bool__(self) -> bool:
            return self.get("ok") is True

        def __eq__(self, other: Any) -> bool:
            if isinstance(other, bool):
                return (self.get("ok") is True) is other
            return dict.__eq__(self, other)

        def __ne__(self, other: Any) -> bool:
            return not self.__eq__(other)

        __hash__ = None

    ok = bool(checks) and all(value is True for value in checks.values())
    remaining = [f"{layer_id}_{problem}" for problem in problems]
    return _LayerResult({
        "layer": layer_id,
        "ok": ok,
        "checks": checks,
        "remaining_conditions": remaining,
        "evidence_age_minutes": age_minutes,
    })


def _auth_case_ok(entry: Any, key: str) -> bool:
    if isinstance(entry, Mapping):
        return entry.get(key) is True
    return entry is True


def evaluate_four_layers(
    receipt: dict,
    criteria: dict,
    now: datetime | None = None,
) -> dict:
    """Evaluate TS-L1..TS-L4 fail-closed from a structured receipt."""

    receipt_map = _as_mapping(receipt)
    criteria_map = _as_mapping(criteria)
    ts_cfg = criteria_map.get("tailscale")
    if not isinstance(ts_cfg, Mapping):
        ts_cfg = criteria_map
    ts_cfg = _as_mapping(ts_cfg)

    policy = _policy()
    expected_target = (
        ts_cfg.get("serve_target")
        if isinstance(ts_cfg.get("serve_target"), str)
        else criteria_map.get("serve_target")
        if isinstance(criteria_map.get("serve_target"), str)
        else policy.get("serve_target")
        if isinstance(policy.get("serve_target"), str)
        else None
    )
    max_age = _max_age_minutes(criteria_map, ts_cfg)
    now_dt = _resolve_now(now)
    top_checked_at = receipt_map.get("checked_at_utc")

    # TS-L1: backend Running and Self.Online true, with fresh evidence.
    local = _as_mapping(receipt_map.get("local_status"))
    self_obj = _as_mapping(local.get("Self", local.get("self")))
    backend_state = local.get("BackendState", local.get("backend_state"))
    local_checked = local.get("checked_at_utc", top_checked_at)
    l1_fresh, l1_age = _freshness(local_checked, now_dt, max_age)
    l1_checks = {
        "backend_state_running": backend_state == "Running",
        "self_online": _first_bool(
            self_obj.get("Online"),
            self_obj.get("online"),
            local.get("self_online"),
        ) is True,
        "evidence_fresh": l1_fresh,
    }
    l1_problems: list[str] = []
    if not l1_checks["backend_state_running"]:
        l1_problems.append("BACKEND_NOT_RUNNING")
    if not l1_checks["self_online"]:
        l1_problems.append("SELF_NOT_ONLINE")
    if not l1_fresh:
        l1_problems.append("EVIDENCE_STALE_OR_INVALID")
    l1 = _layer_result("TS-L1", l1_checks, l1_problems, l1_age)

    # TS-L2: exact serve target, cert ready, Funnel explicitly false, fresh.
    serve = _as_mapping(receipt_map.get("serve"))
    serve_checked = serve.get("checked_at_utc")
    if serve_checked is None:
        serve_checked = top_checked_at
    l2_fresh, l2_age = _freshness(serve_checked, now_dt, max_age)
    serve_target = serve.get("target")
    config_present = serve.get("config_present")
    if not isinstance(config_present, bool):
        config_present = serve.get("serve_config_present")
    l2_checks = {
        "config_present": config_present is True,
        "target_matches": (
            isinstance(serve_target, str)
            and expected_target is not None
            and serve_target == expected_target
        ),
        "cert_ready": serve.get("cert_ready") is True,
        "funnel_explicitly_disabled": serve.get("funnel_enabled") is False,
        "evidence_fresh": l2_fresh,
    }
    l2_problems: list[str] = []
    if not l2_checks["config_present"]:
        l2_problems.append("SERVE_CONFIG_MISSING")
    if not l2_checks["target_matches"]:
        l2_problems.append("SERVE_TARGET_MISMATCH")
    if not l2_checks["cert_ready"]:
        l2_problems.append("CERT_NOT_READY")
    if not l2_checks["funnel_explicitly_disabled"]:
        l2_problems.append("FUNNEL_NOT_EXPLICITLY_DISABLED")
    if not l2_fresh:
        l2_problems.append("EVIDENCE_STALE_OR_INVALID")
    l2 = _layer_result("TS-L2", l2_checks, l2_problems, l2_age)

    # TS-L3: Muse-side exact MagicDNS HTTPS /status check, TLS verified.
    muse = _as_mapping(receipt_map.get("muse_https"))
    muse_checked = muse.get("checked_at_utc")
    if muse_checked is None:
        muse_checked = top_checked_at
    l3_fresh, l3_age = _freshness(muse_checked, now_dt, max_age)
    raw_magicdns = (
        self_obj.get("MagicDNSName")
        or self_obj.get("DNSName")
        or local.get("MagicDNSName")
        or local.get("DNSName")
        or receipt_map.get("magicdns_name")
    )
    magicdns_name = _clean_dns_name(raw_magicdns)
    expected_urls: set[str] = set()
    if isinstance(raw_magicdns, str) and raw_magicdns.strip():
        expected_urls.add(f"https://{raw_magicdns.strip()}/status")
    if magicdns_name:
        expected_urls.add(f"https://{magicdns_name}/status")
    l3_checks = {
        "checked_from_muse": muse.get("checked_from") == "MUSE",
        "url_exact": (
            isinstance(muse.get("url"), str)
            and muse.get("url") in expected_urls
        ),
        "tls_verified": muse.get("tls_verified") is True,
        "https_ok": muse.get("https_ok") is True,
        "status_code_200": (
            isinstance(muse.get("status_code"), int)
            and not isinstance(muse.get("status_code"), bool)
            and muse.get("status_code") == 200
        ),
        "evidence_fresh": l3_fresh,
    }
    l3_problems: list[str] = []
    if not l3_checks["checked_from_muse"]:
        l3_problems.append("CHECKED_FROM_NOT_MUSE")
    if not l3_checks["url_exact"]:
        l3_problems.append("URL_NOT_EXACT_MAGICDNS_STATUS")
    if not l3_checks["tls_verified"]:
        l3_problems.append("TLS_NOT_VERIFIED")
    if not l3_checks["https_ok"]:
        l3_problems.append("HTTPS_NOT_OK")
    if not l3_checks["status_code_200"]:
        l3_problems.append("STATUS_CODE_NOT_200")
    if not l3_fresh:
        l3_problems.append("EVIDENCE_STALE_OR_INVALID")
    l3 = _layer_result("TS-L3", l3_checks, l3_problems, l3_age)

    # TS-L4: serve-injected identity allowlist + bearer positive/negatives.
    matrix = _as_mapping(receipt_map.get("auth_matrix"))
    matrix_checked = matrix.get("checked_at_utc")
    if matrix_checked is None:
        matrix_checked = top_checked_at
    l4_fresh, l4_age = _freshness(matrix_checked, now_dt, max_age)
    positives = matrix.get("positives")
    negatives = matrix.get("negatives")
    positives_map = _as_mapping(positives)
    negatives_map = _as_mapping(negatives)

    l4_checks: dict[str, bool] = {
        "serve_injected_header_used_only": (
            matrix.get("serve_injected_header_used_only") is True
        ),
        "loopback_alone_rejected": matrix.get("loopback_alone_rejected") is True,
        "host_header_rejected": matrix.get("host_header_rejected") is True,
    }
    l4_problems: list[str] = []
    if not l4_checks["serve_injected_header_used_only"]:
        l4_problems.append("SERVE_INJECTED_HEADER_ONLY_NOT_PROVEN")
    if not l4_checks["loopback_alone_rejected"]:
        l4_problems.append("LOOPBACK_ALONE_NOT_REJECTED")
    if not l4_checks["host_header_rejected"]:
        l4_problems.append("HOST_HEADER_NOT_REJECTED")

    required_positive = "allowlisted_identity_and_valid_token"
    positive_ok = (
        required_positive in positives_map
        and _auth_case_ok(positives_map.get(required_positive), "accepted")
    )
    l4_checks["positive_allowlisted_identity_and_valid_token"] = positive_ok
    if not positive_ok:
        l4_problems.append("POSITIVE_CASE_NOT_ACCEPTED")
    for name, entry in positives_map.items():
        check_name = f"positive_{name}_accepted"
        value = _auth_case_ok(entry, "accepted")
        if name == required_positive:
            continue
        l4_checks[check_name] = value
        if not value:
            l4_problems.append(f"POSITIVE_CASE_FAILED:{name}")

    required_negatives = (
        "forged_header",
        "no_token",
        "wrong_token",
        "non_allowlist",
        "empty_allowlist",
    )
    for name in required_negatives:
        present = name in negatives_map
        rejected = present and _auth_case_ok(negatives_map.get(name), "rejected")
        l4_checks[f"negative_{name}_rejected"] = rejected
        if not present:
            l4_problems.append(f"NEGATIVE_CASE_MISSING:{name}")
        elif not rejected:
            l4_problems.append(f"NEGATIVE_CASE_NOT_REJECTED:{name}")
    for name, entry in negatives_map.items():
        if name in required_negatives:
            continue
        value = _auth_case_ok(entry, "rejected")
        l4_checks[f"negative_{name}_rejected"] = value
        if not value:
            l4_problems.append(f"NEGATIVE_CASE_FAILED:{name}")
    l4_checks["evidence_fresh"] = l4_fresh
    if not l4_fresh:
        l4_problems.append("EVIDENCE_STALE_OR_INVALID")
    l4 = _layer_result("TS-L4", l4_checks, l4_problems, l4_age)

    layer_results = {
        "TS-L1": l1,
        "TS-L2": l2,
        "TS-L3": l3,
        "TS-L4": l4,
    }
    remaining: list[str] = []
    for layer_id in REQUIRED_LAYERS:
        remaining.extend(layer_results[layer_id]["remaining_conditions"])

    owner_action_required = receipt_map.get("owner_action_required") is True
    owner_actions: list[Any] = []
    raw_actions = receipt_map.get("owner_actions")
    if isinstance(raw_actions, list):
        owner_actions.extend(copy.deepcopy(raw_actions))
    if owner_action_required:
        remaining.append("OWNER_ACTION_REQUIRED")
        if not owner_actions:
            if not l1["ok"]:
                owner_actions.append({
                    "class": "PC_LOGIN",
                    "reason": "TS-L1_BACKEND_OR_ONLINE_NOT_READY",
                })
            elif not l2["ok"]:
                owner_actions.append({
                    "class": "PC_LOGIN",
                    "reason": "TS-L2_SERVE_NOT_READY",
                })
            else:
                owner_actions.append({
                    "class": "VM_APPROVAL",
                    "reason": "OWNER_ACTION_REQUIRED",
                })

    ok = all(layer_results[layer_id]["ok"] for layer_id in REQUIRED_LAYERS)
    if owner_action_required:
        ok = False
    return {
        "ok": ok,
        "layer_results": layer_results,
        "remaining_conditions": remaining,
        "owner_actions": owner_actions,
    }


def _plane_part(plane_rca: Any, name: str) -> dict[str, Any]:
    data = _as_mapping(plane_rca)
    inner = data.get(name)
    if isinstance(inner, Mapping):
        return _as_mapping(inner)
    # Also accept a flat plane dict (for direct unit use).
    return data


def _rca_codes(plane_rca: Any) -> set[str]:
    if isinstance(plane_rca, str):
        return {plane_rca.lower()}
    if isinstance(plane_rca, (list, tuple, set)):
        return {str(code).lower() for code in plane_rca}
    data = _as_mapping(plane_rca)
    codes = data.get("rca", data.get("rca_codes", []))
    if isinstance(codes, str):
        return {codes.lower()}
    if isinstance(codes, (list, tuple, set)):
        return {str(code).lower() for code in codes}
    return set()


def _gui_blocked(plane_rca: Any, four_layers: Any) -> bool:
    data = _as_mapping(plane_rca)
    candidates: list[Any] = [data]
    for key in ("backend", "serve"):
        if isinstance(data.get(key), Mapping):
            candidates.append(data[key])
    layers = _as_mapping(four_layers)
    candidates.append(layers)
    for candidate in candidates:
        mapping = _as_mapping(candidate)
        for key in ("gui_blocked", "orca_gui_blocked", "gui_restart_required"):
            if mapping.get(key) is True:
                return True
        gui = mapping.get("gui")
        if isinstance(gui, Mapping) and (
            gui.get("blocked") is True or gui.get("restart_required") is True
        ):
            return True
        gui_status = mapping.get("gui_status")
        if isinstance(gui_status, Mapping) and gui_status.get("blocked") is True:
            return True
    codes = _rca_codes(plane_rca)
    return bool(codes & {
        "gui_blocked", "gui_restart_required", "orca_gui_blocked",
    })


def classify_owner_actions(plane_rca: dict, four_layers: dict) -> list[dict[str, Any]]:
    """Map unresolved planes/layers to explicit Owner action classes."""

    actions: list[dict[str, Any]] = []
    codes = _rca_codes(plane_rca)
    backend = _plane_part(plane_rca, "backend")
    serve = _plane_part(plane_rca, "serve")
    connector = _plane_part(plane_rca, "connector")
    data = _as_mapping(plane_rca)
    layers = _as_mapping(four_layers)
    layer_results = _as_mapping(layers.get("layer_results"))
    l2 = _as_mapping(layer_results.get("TS-L2"))
    l2_checks = _as_mapping(l2.get("checks"))

    backend_state = backend.get("BackendState", backend.get("backend_state"))
    self_online = _first_bool(
        backend.get("self_online"),
        backend.get("Online"),
    )
    if isinstance(backend.get("Self"), Mapping):
        self_obj = _as_mapping(backend["Self"])
        self_online = _first_bool(self_obj.get("Online"), self_online)

    if backend_state == "NoState":
        actions.append({"class": "PC_LOGIN", "reason": "BACKEND_NOSTATE"})
    elif backend_state is not None and backend_state != "Running":
        actions.append({
            "class": "PC_LOGIN",
            "reason": f"BACKEND_STATE_{str(backend_state).upper()}",
        })
    if self_online is False:
        actions.append({"class": "PC_LOGIN", "reason": "SELF_NOT_ONLINE"})
    if "backend_not_running" in codes and not any(
        action["class"] == "PC_LOGIN" for action in actions
    ):
        actions.append({"class": "PC_LOGIN", "reason": "BACKEND_NOT_RUNNING"})
    if codes & {"backend_nostate"} and not any(
        action["class"] == "PC_LOGIN" for action in actions
    ):
        actions.append({"class": "PC_LOGIN", "reason": "BACKEND_NOSTATE"})
    if "self_not_online" in codes and not any(
        action["class"] == "PC_LOGIN" for action in actions
    ):
        actions.append({"class": "PC_LOGIN", "reason": "SELF_NOT_ONLINE"})

    config_present = serve.get(
        "serve_config_present",
        serve.get("config_present", l2_checks.get("config_present")),
    )
    if config_present is False or "serve_config_missing" in codes:
        if _gui_blocked(data, layers):
            actions.append({
                "class": "GUI_RESTART",
                "reason": "GUI_BLOCKED_SERVE_CONFIG_MISSING",
            })
        else:
            actions.append({
                "class": "PC_LOGIN",
                "reason": "SERVE_CONFIG_MISSING",
            })

    connector_pending = connector.get("connector_pending")
    connector_state = connector.get("state")
    if connector_pending is True or connector_state == "pending":
        actions.append({"class": "VM_APPROVAL", "reason": "CONNECTOR_PENDING"})
    elif "connector_pending" in codes:
        actions.append({"class": "VM_APPROVAL", "reason": "CONNECTOR_PENDING"})
    elif connector_pending is None or connector_state == "unknown":
        actions.append({"class": "VM_APPROVAL", "reason": "CONNECTOR_UNKNOWN"})
    elif "connector_unknown" in codes:
        actions.append({"class": "VM_APPROVAL", "reason": "CONNECTOR_UNKNOWN"})

    deduped: list[dict[str, Any]] = []
    by_class: dict[str, dict[str, Any]] = {}
    for action in actions:
        cls = str(action.get("class"))
        if cls not in by_class:
            by_class[cls] = action
            deduped.append(action)
        else:
            existing = by_class[cls]
            reasons = existing.setdefault("reasons", [existing.get("reason")])
            if action.get("reason") not in reasons:
                reasons.append(action.get("reason"))
    return deduped


def _run_command(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        args,
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )


def live_snapshot(orca_status: Any = None) -> dict[str, Any]:
    """Read local Tailscale snapshots without executing up/login.

    Command failure or output parse failure is fail-closed (``ok`` is false).
    """

    errors: list[str] = []
    local_status: dict[str, Any] | None = None
    serve_status: dict[str, Any] | None = None
    ok = True

    try:
        status_proc = _run_command(["tailscale", "status", "--json"])
        if status_proc.returncode != 0:
            errors.append("TAILSCALE_STATUS_FAILED")
            ok = False
        else:
            try:
                parsed = json.loads(status_proc.stdout or "")
            except (TypeError, ValueError):
                parsed = None
            if not isinstance(parsed, dict):
                errors.append("TAILSCALE_STATUS_JSON_INVALID")
                ok = False
            else:
                local_status = parsed
    except (OSError, subprocess.SubprocessError):
        errors.append("TAILSCALE_STATUS_COMMAND_FAILED")
        ok = False

    try:
        serve_proc = _run_command(["tailscale", "serve", "status"])
        if serve_proc.returncode != 0:
            errors.append("TAILSCALE_SERVE_STATUS_FAILED")
            ok = False
        else:
            output = (serve_proc.stdout or "").strip()
            parsed_serve: dict[str, Any] | None = None
            if output.startswith(("{", "[")):
                try:
                    candidate = json.loads(output)
                except ValueError:
                    candidate = None
                if isinstance(candidate, Mapping):
                    parsed_serve = {str(k): v for k, v in candidate.items()}
                else:
                    errors.append("TAILSCALE_SERVE_STATUS_JSON_INVALID")
                    ok = False
            else:
                parsed_serve = _parse_serve_text(output)
                if parsed_serve is None:
                    errors.append("TAILSCALE_SERVE_STATUS_PARSE_FAILED")
                    ok = False
            serve_status = parsed_serve
    except (OSError, subprocess.SubprocessError):
        errors.append("TAILSCALE_SERVE_STATUS_COMMAND_FAILED")
        ok = False

    connector_state = None
    cert_state = None
    if isinstance(orca_status, Mapping):
        if isinstance(orca_status.get("connector"), Mapping):
            connector_state = orca_status.get("connector")
        elif "connector_pending" in orca_status:
            connector_state = orca_status
        if isinstance(orca_status.get("cert_state"), Mapping):
            cert_state = orca_status.get("cert_state")

    planes = classify_planes(
        local_status or {},
        serve_status,
        connector_state,
        cert_state,
    )
    return {
        "ok": ok,
        "captured_at_utc": utc_now(),
        "local_status": local_status,
        "serve_status": serve_status,
        "planes": planes,
        "rca": list(planes.get("rca", [])),
        "orca_status": orca_status,
        "errors": errors,
    }


def generate_token_record(subject: str, raw_token: str | None = None) -> dict[str, Any]:
    """Return a hash-only token record; raw tokens remain in memory only."""

    if not isinstance(subject, str) or not subject.strip():
        raise ValueError("SUBJECT_MUST_BE_NON_EMPTY_STRING")
    token = raw_token
    if token is None:
        token = secrets.token_urlsafe(32)
    digest = hash_token(token)
    return {
        "subject": subject.strip(),
        "algorithm": "sha256",
        "sha256_hex": digest,
        "token_hash": digest,
        "active": True,
        "revoked": False,
        "created_at_utc": utc_now(),
        "hash_only": True,
    }


def rotate_token_hashes(
    auth_config: dict[str, Any] | None,
    subject: str,
    raw_token: str | None = None,
) -> tuple[dict[str, Any], dict[str, Any], str]:
    """Rotate to a new token hash, revoking the subject's previous hashes."""

    if auth_config is None:
        config: dict[str, Any] = {}
    elif isinstance(auth_config, Mapping):
        config = copy.deepcopy(dict(auth_config))
    else:
        raise ValueError("AUTH_CONFIG_MUST_BE_OBJECT")
    _reject_raw_fields(config)
    if not isinstance(subject, str) or not subject.strip():
        raise ValueError("SUBJECT_MUST_BE_NON_EMPTY_STRING")
    subject = subject.strip()

    if raw_token is None:
        raw_token_once = secrets.token_urlsafe(32)
    elif isinstance(raw_token, str) and raw_token:
        raw_token_once = raw_token
    else:
        raise ValueError("TOKEN_MUST_BE_NON_EMPTY_STRING")
    new_hash = hash_token(raw_token_once)
    new_record = generate_token_record(subject, raw_token_once)

    revoked: list[str] = []
    preserved_records: list[Any] = []
    preserved_hashes: list[str] = []

    if "bearer_tokens" in config:
        tokens = config.get("bearer_tokens")
        if tokens is None:
            tokens = []
        if not isinstance(tokens, (list, tuple)):
            raise ValueError("BEARER_TOKENS_MUST_BE_LIST")
        original_list = list(tokens)
        strings_mode = bool(original_list) and all(
            isinstance(item, str) for item in original_list
        )
        for item in original_list:
            if isinstance(item, str):
                digest = _normalize_hash(item)
                revoked.append(digest)
                continue
            if not isinstance(item, Mapping):
                raise ValueError("BEARER_TOKEN_RECORD_INVALID")
            record = dict(item)
            digest = _record_hash(record)
            item_subject = record.get("subject")
            if item_subject is None or str(item_subject).strip() == subject:
                revoked.append(digest)
            elif _record_active(record):
                preserved_records.append(record)
                preserved_hashes.append(digest)
        if strings_mode:
            config["bearer_tokens"] = [new_hash]
        else:
            config["bearer_tokens"] = preserved_records + [new_record]

    if "bearer_token" in config:
        old_token = config.get("bearer_token")
        if isinstance(old_token, str):
            revoked.append(_normalize_hash(old_token))
            config["bearer_token"] = new_hash
        elif isinstance(old_token, Mapping):
            old_record = dict(old_token)
            revoked.append(_record_hash(old_record))
            config["bearer_token"] = new_record
        elif old_token is None:
            config["bearer_token"] = new_record
        else:
            raise ValueError("BEARER_TOKEN_RECORD_INVALID")

    if "bearer_tokens" not in config and "bearer_token" not in config:
        config["bearer_tokens"] = [new_record]

    revoked_unique = list(dict.fromkeys(revoked))
    ledger = {
        "schema": "TRACK1-S2-TOKEN-ROTATION-LEDGER/1",
        "event_type": "TOKEN_HASH_ROTATED",
        "subject": subject,
        "algorithm": "sha256",
        "revoked_token_hashes": revoked_unique,
        "active_token_hash": new_hash,
        "new_token_hash": new_hash,
        "token_hashes": revoked_unique + [new_hash],
        "hash_only": True,
        "ts_utc": utc_now(),
    }
    return config, ledger, raw_token_once


__all__ = [
    "DEFAULT_IDENTITY_HEADER",
    "classify_planes",
    "ServeIdentityAuthorizer",
    "evaluate_four_layers",
    "hash_token",
    "generate_token_record",
    "rotate_token_hashes",
    "classify_owner_actions",
    "live_snapshot",
]
