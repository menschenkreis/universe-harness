"""Tests for universe_harness.graph and universe_harness.adapters."""
from __future__ import annotations

import unittest

from universe_harness.adapters import AdapterRegistry, StarterAdapter, UniverseAdapter, build_default_registry
from universe_harness.config import DEFAULT_CONFIG
from universe_harness.graph import GraphEdge, GraphNode, UniverseSnapshot


class _BrokenAdapter(UniverseAdapter):
    name = "broken"
    kind = "test"
    description = "Always raises"

    def collect(self, cfg):
        raise RuntimeError("boom")


class _DuplicateAdapter(UniverseAdapter):
    name = "dup"
    kind = "test"
    description = "Emits duplicate lead node"

    def collect(self, cfg):
        return [
            GraphNode(id="lead", kind="human", label="Duplicate"),
            GraphNode(id="extra-node", kind="agent", label="Extra"),
        ], [GraphEdge(source="lead", target="extra-node", label="helps")]


class GraphAndAdapterTests(unittest.TestCase):
    def test_snapshot_serialization(self) -> None:
        snap = UniverseSnapshot(
            universe={"id": "demo", "name": "Demo"},
            version="0.1.0-dev",
            generated_at="2026-12-04T00:00:00+00:00",
            adapters=[{"name": "starter", "ok": True}],
            nodes=[GraphNode(id="n1", kind="agent", label="Agent 1", meta={"vendor": "agnostic"})],
            edges=[GraphEdge(source="n1", target="n1", label="self")],
        )
        data = snap.to_dict()
        self.assertEqual(data["universe"]["id"], "demo")
        self.assertEqual(data["nodes"][0]["id"], "n1")
        self.assertEqual(data["nodes"][0]["meta"]["vendor"], "agnostic")
        self.assertEqual(data["edges"][0]["label"], "self")

    def test_starter_adapter_emits_constellation(self) -> None:
        registry = build_default_registry()
        nodes, edges, statuses = registry.collect_all(DEFAULT_CONFIG)
        self.assertGreaterEqual(len(nodes), 6)
        self.assertGreaterEqual(len(edges), 6)
        self.assertEqual(statuses[0]["name"], "starter")
        self.assertTrue(statuses[0]["ok"])
        node_ids = {n.id for n in nodes}
        self.assertIn("lead", node_ids)
        self.assertIn("agent-orchestrator", node_ids)

    def test_registry_isolates_failures_and_deduplicates_ids(self) -> None:
        registry = AdapterRegistry()
        registry.register(StarterAdapter())
        registry.register(_BrokenAdapter())
        registry.register(_DuplicateAdapter())

        nodes, edges, statuses = registry.collect_all(DEFAULT_CONFIG)
        ids = [n.id for n in nodes]
        self.assertEqual(ids.count("lead"), 1)
        self.assertIn("extra-node", ids)
        self.assertTrue(any(e.target == "extra-node" for e in edges))

        by_name = {s["name"]: s for s in statuses}
        self.assertTrue(by_name["starter"]["ok"])
        self.assertFalse(by_name["broken"]["ok"])
        self.assertIn("RuntimeError: boom", by_name["broken"]["error"])
        self.assertTrue(by_name["dup"]["ok"])


if __name__ == "__main__":
    unittest.main()
