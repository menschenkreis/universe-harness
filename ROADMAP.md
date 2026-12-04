# Roadmap — Universe Harness

This roadmap tracks the evolution of **Universe Harness** from a clean-room starter foundation into a full vendor-agnostic spatial multi-agent harness.

---

## `v0.1` — Foundation & Guided Onboarding *(Current)*
- [x] Zero-dependency Python 3 stdlib HTTP + SSE server (`server.py`, `universe_harness/server.py`).
- [x] Config loader with JSON overrides, deep merge, and `UNIVERSE_*` environment variables.
- [x] Typed Constellation Graph (`GraphNode`, `GraphEdge`, `UniverseSnapshot`) and fault-isolated `AdapterRegistry`.
- [x] **Guided 4-step Browser Onboarding Wizard** (auto-opens on first run, re-openable via **Setup**).
- [x] **Obsidian Vault Provisioner** (`.obsidian/`, `README.md`, `MISSION.md`, `HIERARCHY.md` with Mermaid diagram, `NOW.md`, `LOG.md`, `DECISIONS.md`, `BACKLOG.md`, `AGENTS-GUIDE.md`).
- [x] **Custom Hierarchy Builder** (5 selectable metaphors including non-Star-Trek default *Creative Studio*, plus fully custom lead, roles, tiers, vendors, and relationships).
- [x] **Agent-Ready Onboarding Protocol** (`ONBOARDING.md`, `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, and `python3 -m universe_harness.onboarding`).
- [x] Calm interactive Canvas 2D frontend (`Night`/`Day` themes, `Calm` reduced-motion toggle, pan/zoom camera, live SSE indicator, node Inspector).
- [x] Unit test suite (`unittest`) and GitHub Actions CI.

---

## `v0.2` — Pluggable Agent & Workspace Adapters
- [ ] Uniform CLI / MCP / HTTP agent adapter interface (Claude Code, Codex, Gemini, and custom local runners).
- [ ] Workspace adapters for Git status/branches, GitHub PRs & CI runs, and local host telemetry (CPU, memory, load).
- [ ] Incremental live graph storage (`sqlite3`) and diffed SSE snapshot events.

---

## `v0.3` — Multi-Universe Registry & Live Vault Sync
- [ ] Switchable multi-universe registry with per-universe isolated `.universe-data/` directories.
- [ ] Live Obsidian vault watcher (live log tail, board summary, decision cards).
- [ ] Optional knowledge-graph / ontology adapter hooks.

---

## `v0.4` — Multi-Agent Briefings, Split/Pop-out Comms & Missions
- [ ] Simultaneous **Briefing Room** for multi-agent discussions and 1-click task handoff.
- [ ] Resizable split-pane chat and floating draggable pop-out agent windows.
- [ ] Lightweight mission queue / Kanban board anchored directly on the canvas stage.

---

## `v0.5` — Effort/Model Controls, Skills Registry & Standing Orders
- [ ] Per-agent model and reasoning-effort selector persisted per universe.
- [ ] Searchable local `SKILL.md` library attachable to agents and missions.
- [ ] Human-guarded recurring jobs (`cron`) with overlap locks, execution logs, and spend guards.

---

## `v1.0` — Public Release & Adapter Ecosystem
- [ ] Stabilized adapter contract and versioned snapshot schema.
- [ ] Documentation site and community adapter examples.
- [ ] Accessibility and mobile ergonomics audit across all views.
