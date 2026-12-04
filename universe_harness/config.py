"""Configuration loader for Universe Harness.

Loads optional JSON overrides from a specified path, $UNIVERSE_CONFIG, or
./universe.config.json, merges them onto DEFAULT_CONFIG, and applies
UNIVERSE_* environment overrides. Python standard library only.
"""
from __future__ import annotations

import copy
import json
import os
from pathlib import Path
from typing import Any

DEFAULT_CONFIG: dict[str, Any] = {
    "host": "127.0.0.1",
    "port": 8995,
    "data_dir": ".universe-data",
    "universe": {
        "id": "starter",
        "name": "Starter Universe",
        "root": ".",
    },
    "adapters": {
        "starter": True,
    },
    "agents": [],
}


def deep_merge(base: dict[str, Any], override: dict[str, Any] | None) -> dict[str, Any]:
    """Return a new dict combining ``base`` and ``override`` recursively."""
    out = copy.deepcopy(base)
    if not isinstance(override, dict):
        return out
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = deep_merge(out[key], value)
        else:
            out[key] = copy.deepcopy(value)
    return out


def load_config(config_path: str | os.PathLike[str] | None = None) -> dict[str, Any]:
    """Load configuration from JSON file and environment variables."""
    raw_path = config_path or os.environ.get("UNIVERSE_CONFIG") or "universe.config.json"
    override: dict[str, Any] = {}
    path = Path(raw_path).expanduser()
    if path.is_file():
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                override = loaded
        except (OSError, ValueError):
            override = {}

    cfg = deep_merge(DEFAULT_CONFIG, override)

    host_env = os.environ.get("UNIVERSE_HOST", "").strip()
    if host_env:
        cfg["host"] = host_env

    port_env = os.environ.get("UNIVERSE_PORT", "").strip()
    if port_env:
        try:
            cfg["port"] = int(port_env)
        except ValueError:
            pass

    data_dir_env = os.environ.get("UNIVERSE_DATA_DIR", "").strip()
    if data_dir_env:
        cfg["data_dir"] = data_dir_env

    return cfg


def resolve_data_dir(cfg: dict[str, Any], base_dir: str | os.PathLike[str] | None = None) -> Path:
    """Resolve the isolated runtime data directory without modifying caller paths."""
    raw = str(cfg.get("data_dir") or ".universe-data").strip() or ".universe-data"
    candidate = Path(raw).expanduser()
    if candidate.is_absolute():
        return candidate
    anchor = Path(base_dir).expanduser() if base_dir is not None else Path.cwd()
    return (anchor / candidate).resolve()
