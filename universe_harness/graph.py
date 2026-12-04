"""Typed constellation graph data models for Universe Harness."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(frozen=True)
class GraphNode:
    """A spatial entity rendered on the Universe canvas."""

    id: str
    kind: str
    label: str
    subtitle: str = ""
    status: str = "idle"
    x: float = 0.0
    y: float = 0.0
    meta: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class GraphEdge:
    """A directed relationship connecting two nodes in the constellation."""

    source: str
    target: str
    kind: str = "link"
    label: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class UniverseSnapshot:
    """Serializable point-in-time snapshot of a Universe and its active adapters."""

    universe: dict[str, Any]
    version: str
    generated_at: str
    adapters: list[dict[str, Any]]
    nodes: list[GraphNode]
    edges: list[GraphEdge]

    def to_dict(self) -> dict[str, Any]:
        return {
            "universe": dict(self.universe),
            "version": self.version,
            "generated_at": self.generated_at,
            "adapters": [dict(item) for item in self.adapters],
            "nodes": [node.to_dict() for node in self.nodes],
            "edges": [edge.to_dict() for edge in self.edges],
        }
