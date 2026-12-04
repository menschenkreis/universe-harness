"""Tests for universe_harness.onboarding and HierarchyAdapter."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from universe_harness.adapters import HierarchyAdapter, inspect_vault
from universe_harness.onboarding import (
    HIERARCHY_PRESETS,
    apply_onboarding,
    normalize_onboarding_payload,
    provision_obsidian_vault,
    validate_target_path,
)


class OnboardingTests(unittest.TestCase):
    def test_all_presets_normalize_cleanly_and_studio_is_default(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            default_spec = normalize_onboarding_payload({"universe": {"name": "Default"}}, base)
            self.assertEqual(default_spec["hierarchy"]["theme"], "studio")
            self.assertEqual(default_spec["hierarchy"]["lead"]["title"], "Founder")

            for key in ("studio", "research", "orchestra", "workshop", "starship"):
                spec = normalize_onboarding_payload(
                    {"universe": {"name": f"Test {key}"}, "hierarchy": {"theme": key}},
                    base,
                )
                self.assertEqual(spec["hierarchy"]["theme"], key)
                self.assertEqual(spec["hierarchy"]["lead"]["title"], HIERARCHY_PRESETS[key]["lead"]["title"])
                self.assertGreaterEqual(len(spec["hierarchy"]["roles"]), 4)
                self.assertGreaterEqual(len(spec["hierarchy"]["relations"]), 4)

    def test_custom_hierarchy_and_relations(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            payload = {
                "universe": {"name": "Editorial Desk", "mission": "Publish verified investigations."},
                "hierarchy": {
                    "theme": "custom",
                    "lead": {"title": "Editor in Chief", "subtitle": "Editorial Direction"},
                    "roles": [
                        {
                            "id": "managing-editor",
                            "name": "Managing Editor",
                            "code": "ME",
                            "tier": "coordinator",
                            "vendor": "claude",
                            "responsibility": "Assign stories",
                            "reports_to": "lead",
                        },
                        {
                            "id": "fact-checker",
                            "name": "Fact Checker",
                            "code": "FC",
                            "tier": "advisor",
                            "vendor": "gemini",
                            "responsibility": "Verify claims",
                            "reports_to": "managing-editor",
                        },
                    ],
                },
            }
            spec = normalize_onboarding_payload(payload, base)
            self.assertEqual(spec["hierarchy"]["lead"]["title"], "Editor in Chief")
            self.assertEqual(len(spec["hierarchy"]["roles"]), 2)
            edges = spec["hierarchy"]["relations"]
            self.assertTrue(any(e["source"] == "lead" and e["target"] == "managing-editor" for e in edges))
            self.assertTrue(any(e["source"] == "managing-editor" and e["target"] == "fact-checker" for e in edges))

    def test_path_validation_rejects_traversal_and_system_roots(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            with self.assertRaises(ValueError):
                validate_target_path("../outside", base, "vault")
            with self.assertRaises(ValueError):
                validate_target_path("/etc/bad-vault", base, "vault")
            with self.assertRaises(ValueError):
                validate_target_path("   ", base, "vault")

    def test_obsidian_vault_provisioning_is_non_destructive(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            spec = normalize_onboarding_payload(
                {
                    "universe": {"name": "Sound Lab", "vault": "./vault"},
                    "hierarchy": {"theme": "orchestra"},
                },
                base,
            )
            vault_dir = Path(spec["universe"]["vault_resolved"])
            res1 = provision_obsidian_vault(vault_dir, spec)

            expected_files = [
                ".obsidian/app.json",
                ".obsidian/graph.json",
                "README.md",
                "MISSION.md",
                "NOW.md",
                "LOG.md",
                "DECISIONS.md",
                "BACKLOG.md",
                "AGENTS-GUIDE.md",
                "HIERARCHY.md",
            ]
            for rel in expected_files:
                self.assertTrue((vault_dir / rel).is_file(), f"Missing vault file {rel}")
                self.assertIn(rel, res1["created"])

            hierarchy_md = (vault_dir / "HIERARCHY.md").read_text(encoding="utf-8")
            self.assertIn("```mermaid", hierarchy_md)
            self.assertIn("Conductor", hierarchy_md)

            # Simulate user edits to MISSION.md and LOG.md, then re-run with updated role.
            mission_file = vault_dir / "MISSION.md"
            mission_file.write_text("# Custom User Mission\nKeep this intact.\n", encoding="utf-8")
            log_file = vault_dir / "LOG.md"
            log_file.write_text("# Activity Log\n- Custom entry\n", encoding="utf-8")

            spec2 = normalize_onboarding_payload(
                {
                    "universe": {"name": "Sound Lab", "vault": "./vault"},
                    "hierarchy": {
                        "theme": "workshop",
                        "lead": {"title": "Studio Master", "subtitle": "Acoustics"},
                    },
                },
                base,
            )
            res2 = provision_obsidian_vault(vault_dir, spec2)
            self.assertIn("MISSION.md", res2["preserved"])
            self.assertIn("LOG.md", res2["preserved"])
            self.assertIn("HIERARCHY.md", res2["updated"])
            self.assertIn("Keep this intact.", mission_file.read_text(encoding="utf-8"))
            self.assertIn("Studio Master", (vault_dir / "HIERARCHY.md").read_text(encoding="utf-8"))

            info = inspect_vault(vault_dir)
            self.assertTrue(info["exists"])
            self.assertTrue(info["obsidian"])
            self.assertGreaterEqual(info["note_count"], 8)
            self.assertEqual(info["last_log"], "- Custom entry")

    def test_apply_onboarding_and_cli_from_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cfg_path = root / "universe.config.json"
            payload_file = root / "onboarding.json"
            payload_file.write_text(
                json.dumps(
                    {
                        "universe": {
                            "name": "CLI Universe",
                            "mission": "Automate calmly.",
                            "root": ".",
                            "vault": "./vault",
                            "create_vault": True,
                        },
                        "hierarchy": {
                            "theme": "research",
                            "lead": {"title": "Lab Director", "subtitle": "Strategy"},
                        },
                    }
                ),
                encoding="utf-8",
            )

            repo_root = Path(__file__).resolve().parent.parent
            proc = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "universe_harness.onboarding",
                    "--config",
                    str(cfg_path),
                    "--from-json",
                    str(payload_file),
                ],
                cwd=str(repo_root),
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            out = json.loads(proc.stdout)
            self.assertTrue(out["ok"])
            self.assertTrue(cfg_path.is_file())
            self.assertTrue((root / ".universe-data" / "hierarchy.json").is_file())
            self.assertTrue((root / "vault" / ".obsidian" / "app.json").is_file())

            saved_cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
            self.assertTrue(saved_cfg["onboarding"]["completed"])
            nodes, edges = HierarchyAdapter().collect(saved_cfg)
            self.assertEqual(nodes[0].label, "Lab Director")
            self.assertGreaterEqual(len(edges), 5)

    def test_apply_onboarding_direct_call(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cfg_path = root / "universe.config.json"
            res = apply_onboarding(
                {"universe": {"name": "Direct Call"}, "hierarchy": {"theme": "studio"}},
                config_path=cfg_path,
                base_dir=root,
            )
            self.assertTrue(res["ok"])
            self.assertTrue(res["config"]["onboarding"]["completed"])
            self.assertTrue((root / "vault" / "HIERARCHY.md").is_file())


if __name__ == "__main__":
    unittest.main()
