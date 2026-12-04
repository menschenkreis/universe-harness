"""Pluggable adapter protocol, Obsidian vault inspection, and constellation adapters."""
from __future__ import annotations

from abc import ABC, abstractmethod
import math
from pathlib import Path
from typing import Any

from universe_harness.graph import GraphEdge, GraphNode


def inspect_vault(vault_path: str | Path | None, base_dir: Path | None = None) -> dict[str, Any]:
    """Inspect a local Obsidian vault without modifying any files."""
    raw = str(vault_path or "").strip()
    if not raw:
        return {"path": "", "exists": False, "obsidian": False, "note_count": 0, "last_log": ""}

    candidate = Path(raw).expanduser()
    if not candidate.is_absolute():
        anchor = base_dir if base_dir is not None else Path.cwd()
        candidate = anchor / candidate
    resolved = candidate.resolve()

    if not resolved.is_dir():
        return {"path": str(resolved), "exists": False, "obsidian": False, "note_count": 0, "last_log": ""}

    note_count = 0
    for path in resolved.rglob("*.md"):
        try:
            rel_parts = path.relative_to(resolved).parts
        except ValueError:
            continue
        if any(part.startswith(".") for part in rel_parts):
            continue
        if path.is_file():
            note_count += 1

    last_log = ""
    log_file = resolved / "LOG.md"
    if log_file.is_file():
        try:
            lines = [ln.strip() for ln in log_file.read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.strip().startswith("#")]
            if lines:
                last_log = lines[-1][:140]
        except OSError:
            last_log = ""

    return {
        "path": str(resolved),
        "exists": True,
        "obsidian": (resolved / ".obsidian").is_dir(),
        "note_count": note_count,
        "last_log": last_log,
    }


def _has_custom_hierarchy(cfg: dict[str, Any]) -> bool:
    hierarchy = cfg.get("hierarchy")
    if not isinstance(hierarchy, dict):
        return False
    return bool(hierarchy.get("lead") or hierarchy.get("roles"))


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
    """Emits a calm, vendor-agnostic starter constellation prior to onboarding."""

    name = "starter"
    kind = "constellation"
    description = "Baseline spatial constellation for lead, agents, workspace, vault, and pipelines."

    def collect(self, cfg: dict[str, Any]) -> tuple[list[GraphNode], list[GraphEdge]]:
        if _has_custom_hierarchy(cfg):
            return [], []

        universe = cfg.get("universe") if isinstance(cfg.get("universe"), dict) else {}
        universe_name = str(universe.get("name") or "Starter Universe")
        universe_root = str(universe.get("root") or ".")
        raw_base = cfg.get("_base_dir")
        base_dir = Path(str(raw_base)) if raw_base else None
        vault_info = inspect_vault(universe.get("vault") or "", base_dir=base_dir)
        vault_sub = f"{vault_info['note_count']} notes" if vault_info["exists"] else "Notes & Decisions"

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
                subtitle=vault_sub,
                status="connected" if vault_info["exists"] else "ready",
                x=0.0,
                y=200.0,
                meta={
                    "format": "Obsidian Markdown",
                    "obsidian": vault_info["obsidian"],
                    "note_count": vault_info["note_count"],
                    "path": vault_info["path"],
                },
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


def _arc_positions(count: int, radius: float, start_deg: float, end_deg: float) -> list[tuple[float, float]]:
    if count <= 0:
        return []
    if count == 1:
        mid = math.radians((start_deg + end_deg) / 2.0)
        return [(round(math.cos(mid) * radius, 1), round(math.sin(mid) * radius, 1))]
    out: list[tuple[float, float]] = []
    for idx in range(count):
        frac = idx / (count - 1)
        angle = math.radians(start_deg + (end_deg - start_deg) * frac)
        out.append((round(math.cos(angle) * radius, 1), round(math.sin(angle) * radius, 1)))
    return out


class HierarchyAdapter(UniverseAdapter):
    """Projects the user's custom hierarchy and live Obsidian vault onto the canvas."""

    name = "hierarchy"
    kind = "constellation"
    description = "Custom user-defined hierarchy, roles, reporting edges, and Obsidian vault state."

    def collect(self, cfg: dict[str, Any]) -> tuple[list[GraphNode], list[GraphEdge]]:
        if not _has_custom_hierarchy(cfg):
            return [], []

        universe = cfg.get("universe") if isinstance(cfg.get("universe"), dict) else {}
        hierarchy = cfg.get("hierarchy") if isinstance(cfg.get("hierarchy"), dict) else {}
        lead = hierarchy.get("lead") if isinstance(hierarchy.get("lead"), dict) else {}
        roles = [r for r in (hierarchy.get("roles") or []) if isinstance(r, dict) and r.get("id")]
        relations = [rel for rel in (hierarchy.get("relations") or []) if isinstance(rel, dict)]

        universe_name = str(universe.get("name") or "My Universe")
        universe_root = str(universe.get("root") or ".")
        mission = str(universe.get("mission") or "")
        raw_base = cfg.get("_base_dir")
        base_dir = Path(str(raw_base)) if raw_base else None
        vault_info = inspect_vault(universe.get("vault") or "./vault", base_dir=base_dir)

        lead_title = str(lead.get("title") or "Lead")
        lead_sub = str(lead.get("subtitle") or "Mission & Decisions")

        nodes: list[GraphNode] = [
            GraphNode(
                id="lead",
                kind="human",
                label=lead_title,
                subtitle=lead_sub,
                status="active",
                x=0.0,
                y=0.0,
                meta={
                    "universe": universe_name,
                    "theme": hierarchy.get("theme", "custom"),
                    "mission": mission,
                    "role": "Human Decision Maker",
                },
            )
        ]

        coordinators = [r for r in roles if r.get("tier") == "coordinator"]
        specialists = [r for r in roles if r.get("tier") not in ("coordinator", "advisor")]
        advisors = [r for r in roles if r.get("tier") == "advisor"]

        coord_pos = _arc_positions(len(coordinators), 165.0, -135.0, -45.0)
        spec_pos = _arc_positions(len(specialists), 265.0, -155.0, -25.0)

        advisor_pos: list[tuple[float, float]] = []
        for idx in range(len(advisors)):
            side = -1.0 if idx % 2 == 0 else 1.0
            row = idx // 2
            advisor_pos.append((round(side * 255.0, 1), round(15.0 + row * 85.0, 1)))

        tier_groups = [
            (coordinators, coord_pos),
            (specialists, spec_pos),
            (advisors, advisor_pos),
        ]

        for group, coords in tier_groups:
            for role, (rx, ry) in zip(group, coords):
                vendor = str(role.get("vendor") or "").strip() or "agnostic"
                code = str(role.get("code") or "").strip()
                sub = f"{code} · {vendor}" if code else vendor
                nodes.append(
                    GraphNode(
                        id=str(role["id"]),
                        kind="agent",
                        label=str(role.get("name") or role["id"]),
                        subtitle=sub,
                        status="ready",
                        x=rx,
                        y=ry,
                        meta={
                            "code": code,
                            "tier": role.get("tier", "specialist"),
                            "vendor": vendor,
                            "reports_to": role.get("reports_to", "lead"),
                            "responsibility": role.get("responsibility", ""),
                        },
                    )
                )

        vault_subtitle = (
            f"Obsidian · {vault_info['note_count']} notes"
            if vault_info["exists"]
            else "Obsidian Vault (pending)"
        )

        nodes.extend(
            [
                GraphNode(
                    id="workspace-repo",
                    kind="workspace",
                    label="Workspace",
                    subtitle=universe_root,
                    status="connected",
                    x=-220.0,
                    y=170.0,
                    meta={"root": universe_root, "adapter": "workspace"},
                ),
                GraphNode(
                    id="knowledge-vault",
                    kind="vault",
                    label="Obsidian Vault",
                    subtitle=vault_subtitle,
                    status="connected" if vault_info["exists"] else "ready",
                    x=0.0,
                    y=215.0,
                    meta={
                        "obsidian": vault_info["obsidian"],
                        "note_count": vault_info["note_count"],
                        "path": vault_info["path"],
                        "last_log": vault_info["last_log"],
                    },
                ),
                GraphNode(
                    id="ci-pipelines",
                    kind="infra",
                    label="Pipelines & Hosts",
                    subtitle="Checks & Telemetry",
                    status="idle",
                    x=220.0,
                    y=170.0,
                    meta={"scope": "CI runners & local host", "adapter": "infra"},
                ),
            ]
        )

        valid_ids = {n.id for n in nodes}
        edges: list[GraphEdge] = []
        for rel in relations:
            src = str(rel.get("source") or "").strip()
            dst = str(rel.get("target") or "").strip()
            if src in valid_ids and dst in valid_ids and src != dst:
                edges.append(
                    GraphEdge(
                        source=src,
                        target=dst,
                        kind=str(rel.get("type") or "link"),
                        label=str(rel.get("label") or ""),
                    )
                )

        edges.append(GraphEdge(source="lead", target="knowledge-vault", kind="context", label="aligns"))
        if coordinators:
            edges.append(GraphEdge(source=str(coordinators[0]["id"]), target="knowledge-vault", kind="reads", label="vault"))
        if specialists:
            edges.append(GraphEdge(source=str(specialists[0]["id"]), target="workspace-repo", kind="writes", label="builds"))
            edges.append(GraphEdge(source=str(specialists[0]["id"]), target="ci-pipelines", kind="verifies", label="checks"))

        return nodes, edges


def build_default_registry() -> AdapterRegistry:
    """Create an AdapterRegistry populated with built-in adapters."""
    registry = AdapterRegistry()
    registry.register(StarterAdapter())
    registry.register(HierarchyAdapter())
    return registry
