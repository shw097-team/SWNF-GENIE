from __future__ import annotations

from pathlib import Path
from typing import Any

from .util import read_json


def project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def resolve_path(root: Path | str, value: str | Path) -> Path:
    p = Path(value)
    return p if p.is_absolute() else Path(root) / p


def load_named(root: Path | str, relative: str) -> dict[str, Any]:
    return read_json(resolve_path(root, relative))


def load_whitelist(root: Path | str) -> dict[str, Any]:
    return load_named(root, "config/dispatch-whitelist.json")


def load_activation_criteria(root: Path | str) -> dict[str, Any]:
    return load_named(root, "config/activation-criteria.json")


def load_l1_config(root: Path | str) -> dict[str, Any]:
    return load_named(root, "config/l1-interface.json")


def load_tailscale_policy(root: Path | str) -> dict[str, Any]:
    return load_named(root, "config/tailscale-policy.json")


def load_supervision_config(root: Path | str) -> dict[str, Any]:
    return load_named(root, "config/supervision.json")


def load_orca_pin(root: Path | str) -> dict[str, Any]:
    return load_named(root, "config/orca-pin.json")
