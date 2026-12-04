# Universe Harness

**Universe Harness** is a local-first, vendor-agnostic, spatial multi-agent command harness for steering AI crews, workspaces (*Universes*), Obsidian knowledge vaults, and tools on a calm interactive 2D canvas.

Instead of juggling disconnected terminal tabs, dashboards, and chat windows, Universe Harness projects your active project topology onto a single navigable constellation so humans and agents share the same spatial picture.

---

## Setup — Choose Your Path

### 1. Guided Browser Setup *(Recommended for first launch)*
Start the server (`Python 3.11+`, zero `pip install` needed):

```bash
python3 server.py
```

Open [http://127.0.0.1:8995](http://127.0.0.1:8995). On first run, the **4-step onboarding wizard** opens automatically to help you:
1. Name your Universe, mission, and guiding pillars.
2. Provision or attach an **Obsidian vault** (`README.md`, `MISSION.md`, `HIERARCHY.md` with Mermaid diagram, `NOW.md`, `LOG.md`, `DECISIONS.md`, `BACKLOG.md`, `AGENTS-GUIDE.md`).
3. Define your own **hierarchy** — choose from *Creative Studio* (default), *Research Lab*, *Orchestra*, *Craft Workshop*, *Starship Bridge*, or build completely custom titles, roles, tiers, and reporting lines.
4. Launch straight onto your live constellation (re-open anytime via **Setup**).

### 2. Agent-Guided Setup *(Paste into Claude Code, Codex, Gemini, or Cursor)*
Clone or open this repository in your coding agent and paste this prompt:

```text
Read ONBOARDING.md in this repository and guide me step by step through setting up Universe Harness for my project. Ask one short group of questions at a time, recommend an Obsidian vault, let me pick or customize my own hierarchy (no Star-Trek theme required), and finish by running `python3 -m universe_harness.onboarding --from-json -`.
```

### 3. Terminal Interactive Setup
Prefer staying in the terminal? Run:

```bash
python3 -m universe_harness.onboarding --interactive
python3 server.py
```

Optional overrides:
```bash
python3 server.py --host 127.0.0.1 --port 8995 --config universe.config.json
# Or via env: UNIVERSE_HOST, UNIVERSE_PORT, UNIVERSE_DATA_DIR, UNIVERSE_CONFIG
```

---

## Core Principles

- **Zero external runtime dependencies**: Python 3 stdlib on the backend (`http.server` + SSE) and vanilla ES/Canvas/CSS on the frontend.
- **Vendor-agnostic agents**: Built to coordinate Claude Code, Codex, Gemini, local models, or custom CLI/MCP/HTTP runners behind a uniform adapter protocol.
- **Obsidian-first shared memory**: Humans and agents read and log against one local Markdown vault without overwriting existing notes.
- **Any hierarchy you want**: Define your own roles, titles, tiers, and reporting edges — no fixed metaphor required.
- **Loopback-first security**: Binds to `127.0.0.1` by default with strict static path checks and per-boot `X-Universe-Token` write guards.
- **Calm, neurodivergent-friendly defaults**: Showing over telling, minimal visual noise, Night/Day themes, and a first-class Calm mode (`prefers-reduced-motion` aware).

---

## Running Tests

```bash
python3 -m unittest discover -s tests -v
node --check web/app.js
```

---

## Documentation

- [ONBOARDING.md](ONBOARDING.md) — Agent interview protocol, JSON schema, and CLI reference.
- [AGENTS.md](AGENTS.md) — Agent alignment rules (plus [CLAUDE.md](CLAUDE.md) and [GEMINI.md](GEMINI.md)).
- [ARCHITECTURE.md](ARCHITECTURE.md) — Two-tier local architecture, core abstractions, adapter contract, and security boundaries.
- [ROADMAP.md](ROADMAP.md) — Phased roadmap from `v0.1` onboarding & vaults to pluggable agent adapters, briefings, and standing orders.
- [CONTRIBUTING.md](CONTRIBUTING.md) — Dependency discipline, testing, adapter authoring, and privacy hygiene.
- [LICENSE](LICENSE) — MIT License.
