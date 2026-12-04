"""Pluggable adapter protocol and starter constellation for Universe Harness."""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from universe_harness.graph import GraphEdge, GraphNode


class UniverseAdapter(ABC):
    """Base protocol for collecting nodes and edges into a Universe snapshot."""

    name: str = "adapter"
    kind: str = "generic"
    description: str = ""

    @abstractmethod
    def collect(self, cfg: dict[str, Any]) -> tuple[list[GraphNode], list[GraphEdge]]:
        """Collect nodes and edges for the active configuration."""


class AdapterRegistry:
    """Registry that executes enabled adapters with error and ID isolation."""

    def __init__(self) -> None:
        self._adapters: list[UniverseAdapter] = []

    def register(self, adapter: UniverseAdapter) -> None:
        """Register an adapter instance (replaces existing adapter with same name)."""
        self._adapters = [a for a in self._adapters if a.name != adapter.name]
        self._adapters.append(adapter)

    def list_info(self) -> list[dict[str, str]]:
        """Return lightweight metadata describing registered adapters."""
        return [
            {
                "name": adapter.name,
                "kind": adapter.kind,
                "description": adapter.description,
            }
            for adapter in self._adapters
        ]

    def collect_all(
        self, cfg: dict[str, Any]
    ) -> tuple[list[GraphNode], list[GraphEdge], list[dict[str, Any]]]:
        """Run all enabled adapters, returning deduplicated nodes, edges, and status."""
        enabled_map = cfg.get("adapters") if isinstance(cfg.get("adapters"), dict) else {}
        seen_ids: set[str] = set()
        nodes: list[GraphNode] = []
        edges: list[GraphEdge] = []
        statuses: list[dict[str, Any]] = []

        for adapter in self._adapters:
            if enabled_map.get(adapter.name, True) is False:
                statuses.append(
                    {
                        "name": adapter.name,
                        "kind": adapter.kind,
                        "enabled": False,
                        "ok": True,
                        "nodes": 0,
                        "edges": 0,
                    }
                )
                continue

            try:
                raw_nodes, raw_edges = adapter.collect(cfg)
            except Exception as exc:  # pragma: no cover - defensive isolation
                statuses.append(
                    {
                        "name": adapter.name,
                        "kind": adapter.kind,
                        "enabled": True,
                        "ok": False,
                        "error": f"{type(exc).__name__}: {exc}",
                        "nodes": 0,
                        "edges": 0,
                    }
                )
                continue

            added_nodes = 0
            for node in raw_nodes:
                if node.id in seen_ids:
                    continue
                seen_ids.add(node.id)
                nodes.append(node)
                added_nodes += 1

            edges.extend(raw_edges)
            statuses.append(
                {
                    "name": adapter.name,
                    "kind": adapter.kind,
                    "enabled": True,
                    "ok": True,
                    "nodes": added_nodes,
                    "edges": len(raw_edges),
                }
            )

        return nodes, edges, statuses


class StarterAdapter(UniverseAdapter):
    """Emits a calm, vendor-agnostic starter constellation around the Lead node."""

    name = "starter"
    kind = "constellation"
    description = "Baseline spatial constellation for lead, agents, workspace, vault, and pipelines."

    def collect(self, cfg: dict[str, Any]) -> tuple[list[GraphNode], list[GraphEdge]]:
        universe = cfg.get("universe") if isinstance(cfg.get("universe"), dict) else {}
        universe_name = str(universe.get("name") or "Starter Universe")
        universe_root = str(universe.get("root") or ".")

        nodes = [
            GraphNode(
                id="lead",
                kind="human",
                label="Lead",
                subtitle="Mission & Decisions",
                status="active",
                x=0.0,
                y=0.0,
                meta={"universe": universe_name, "role": "Human Decision Maker"},
            ),
            GraphNode(
                id="agent-orchestrator",
                kind="agent",
                label="Orchestrator",
                subtitle="Claude / Codex / Gemini",
                status="ready",
                x=-210.0,
                y=-120.0,
                meta={"role": "Planning, delegation, and review", "vendor": "agnostic"},
            ),
            GraphNode(
                id="agent-builder",
                kind="agent",
                label="Builder",
                subtitle="Code & Tests",
                status="ready",
                x=0.0,
                y=-195.0,
                meta={"role": "Implementation and verification", "vendor": "agnostic"},
            ),
            GraphNode(
                id="agent-researcher",
                kind="agent",
                label="Researcher",
                subtitle="Docs & Analysis",
                status="ready",
                x=210.0,
                y=-120.0,
                meta={"role": "Architecture, synthesis, and research", "vendor": "agnostic"},
            ),
            GraphNode(
                id="workspace-repo",
                kind="workspace",
                label="Repository",
                subtitle=universe_root,
                status="connected",
                x=-215.0,
                y=145.0,
                meta={"root": universe_root, "adapter": "workspace"},
            ),
            GraphNode(
                id="knowledge-vault",
                kind="vault",
                label="Knowledge Vault",
                subtitle="Notes & Decisions",
                status="connected",
                x=0.0,
                y=200.0,
                meta={"format": "Markdown", "adapter": "vault"},
            ),
            GraphNode(
                id="ci-pipelines",
                kind="infra",
                label="Pipelines & Hosts",
                subtitle="Checks & Telemetry",
                status="idle",
                x=215.0,
                y=145.0,
                meta={"scope": "CI runners & local host", "adapter": "infra"},
            ),
        ]

        edges = [
            GraphEdge(source="lead", target="agent-orchestrator", kind="command", label="briefs"),
            GraphEdge(source="lead", target="agent-builder", kind="command", label="tasks"),
            GraphEdge(source="lead", target="agent-researcher", kind="command", label="inquiry"),
            GraphEdge(source="lead", target="knowledge-vault", kind="context", label="aligns"),
            GraphEdge(source="agent-orchestrator", target="workspace-repo", kind="reads", label="reviews"),
            GraphEdge(source="agent-orchestrator", target="knowledge-vault", kind="reads", label="logs"),
            GraphEdge(source="agent-builder", target="workspace-repo", kind="writes", label="edits"),
            GraphEdge(source="agent-builder", target="ci-pipelines", kind="verifies", label="tests"),
            GraphEdge(source="agent-researcher", target="knowledge-vault", kind="writes", label="notes"),
            GraphEdge(source="agent-researcher", target="ci-pipelines", kind="observes", label="status"),
        ]
        return nodes, edges


def build_default_registry() -> AdapterRegistry:
    """Create an AdapterRegistry populated with built-in adapters."""
    registry = AdapterRegistry()
    registry.register(StarterAdapter())
    return registry
