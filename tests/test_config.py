"""Tests for universe_harness.config."""
from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from universe_harness.config import DEFAULT_CONFIG, deep_merge, load_config, resolve_data_dir


class ConfigTests(unittest.TestCase):
    def test_defaults_when_no_file_exists(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "missing.json"
            with mock.patch.dict(os.environ, {}, clear=True):
                cfg = load_config(missing)
        self.assertEqual(cfg["host"], "127.0.0.1")
        self.assertEqual(cfg["port"], 8995)
        self.assertEqual(cfg["universe"]["name"], "Starter Universe")
        self.assertTrue(cfg["adapters"]["starter"])

    def test_deep_merge_and_json_override(self) -> None:
        merged = deep_merge(DEFAULT_CONFIG, {"universe": {"name": "Research Lab"}, "port": 9100})
        self.assertEqual(merged["universe"]["name"], "Research Lab")
        self.assertEqual(merged["universe"]["id"], "starter")
        self.assertEqual(merged["port"], 9100)
        self.assertEqual(DEFAULT_CONFIG["port"], 8995)

        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "universe.config.json"
            cfg_path.write_text(
                json.dumps({"universe": {"name": "Custom Space"}, "adapters": {"starter": False}}),
                encoding="utf-8",
            )
            with mock.patch.dict(os.environ, {}, clear=True):
                loaded = load_config(cfg_path)
        self.assertEqual(loaded["universe"]["name"], "Custom Space")
        self.assertFalse(loaded["adapters"]["starter"])

    def test_env_overrides(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "none.json"
            env = {
                "UNIVERSE_HOST": "0.0.0.0",
                "UNIVERSE_PORT": "9901",
                "UNIVERSE_DATA_DIR": "/tmp/uh-data",
            }
            with mock.patch.dict(os.environ, env, clear=True):
                cfg = load_config(missing)
        self.assertEqual(cfg["host"], "0.0.0.0")
        self.assertEqual(cfg["port"], 9901)
        self.assertEqual(cfg["data_dir"], "/tmp/uh-data")

    def test_malformed_json_falls_back_to_defaults(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad.json"
            bad.write_text("{not valid json", encoding="utf-8")
            with mock.patch.dict(os.environ, {}, clear=True):
                cfg = load_config(bad)
        self.assertEqual(cfg["port"], 8995)
        self.assertEqual(cfg["universe"]["id"], "starter")

    def test_resolve_data_dir(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            anchor = Path(tmp)
            resolved = resolve_data_dir({"data_dir": ".universe-data"}, base_dir=anchor)
            self.assertEqual(resolved, (anchor / ".universe-data").resolve())


if __name__ == "__main__":
    unittest.main()
