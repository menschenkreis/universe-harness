# Architecture — Universe Harness

Universe Harness uses a lean **two-tier local architecture**:

`Python 3 stdlib HTTP + SSE` ↔ `Vanilla HTML / CSS / Canvas 2D / ES`

No build step, no bundler, and zero external runtime dependencies.

---

## Core Abstractions

### 1. Universe & Onboarding (`universe_harness/config.py`, `universe_harness/onboarding.py`)
A **Universe** is a self-contained workspace definition loaded from `universe.config.json`, `$UNIVERSE_CONFIG`, or `UNIVERSE_*` environment overrides.

The onboarding subsystem supports three synchronized entrypoints:
- **Guided Browser Wizard** (`GET /api/onboarding/state`, `POST /api/onboarding/complete`)
- **Agent-Guided Setup** (`ONBOARDING.md` + `python3 -m universe_harness.onboarding --from-json -`)
- **Interactive CLI** (`python3 -m universe_harness.onboarding --interactive`)

Onboarding persists `universe.config.json` and `.universe-data/hierarchy.json`, and non-destructively provisions an **Obsidian Vault** (`.obsidian/` + `README.md`, `MISSION.md`, `HIERARCHY.md` with Mermaid diagram, `NOW.md`, `LOG.md`, `DECISIONS.md`, `BACKLOG.md`, `AGENTS-GUIDE.md`).

### 2. Constellation Graph (`universe_harness/graph.py`)
Every view of a Universe is projected as an immutable, JSON-serializable snapshot:

- `GraphNode`: `id`, `kind` (`human`, `agent`, `workspace`, `vault`, `infra`, etc.), `label`, `subtitle`, `status`, `(x, y)` spatial coordinates, and arbitrary `meta` attributes.
- `GraphEdge`: directed relationship (`source`, `target`, `kind`, `label`).
- `UniverseSnapshot`: `universe`, `version`, `generated_at`, active `adapters` metadata, `nodes`, and `edges`.

### 3. Adapter Protocol (`universe_harness/adapters.py`)
Adapters implement `UniverseAdapter.collect(cfg) -> (nodes, edges)` and register with `AdapterRegistry`. Built-in adapters:

- `StarterAdapter`: emits a baseline preview constellation prior to onboarding.
- `HierarchyAdapter`: projects the user's custom lead title, role tiers (`coordinator`, `specialist`, `advisor`), custom reporting edges, and live Obsidian vault stats (`inspect_vault`).

Planned adapter categories (`ROADMAP.md`):
- **Agent Runners** (CLI/MCP/HTTP bridges for Claude, Codex, Gemini, local runners)
- **Telemetry & Infra Collectors** (Git/GitHub state, CI runners, host metrics)

### 4. Missions & Briefings *(Planned — `v0.4`)*
Cross-agent task dispatch, simultaneous multi-officer briefings, and split/floating chat panes will layer onto the same snapshot + SSE bus.

---

## Security & Safety Boundaries

- **Loopback bind by default**: `host` defaults to `127.0.0.1` (`port` `8995`).
- **Per-boot write token**: `UniverseState` generates a cryptographically random `write_token` (`secrets.token_urlsafe(24)`), injected into `index.html` (`<meta name="universe-token">`) and verified via `secrets.compare_digest` on `POST` routes (`X-Universe-Token`).
- **Validated target paths**: `validate_target_path` rejects `..` traversal and system root directories (`/`, `/etc`, `/System`, `/usr`, etc.).
- **Safe static file resolution**: Static requests under `web/` canonicalize paths with `Path.resolve()`, block `..` traversal and escaping symlinks with `403`, and set `X-Content-Type-Options: nosniff` and `Referrer-Policy: no-referrer`.
- **Safe DOM rendering**: The frontend builds Inspector and Wizard UI with `textContent` and DOM APIs rather than `innerHTML` with untrusted data.

---

## Module Map

```text
universe-harness/
├── server.py                      # CLI entrypoint (--host, --port, --config)
├── ONBOARDING.md                  # Agent-ready onboarding interview & JSON schema
├── AGENTS.md / CLAUDE.md / GEMINI.md
├── universe.config.example.json   # Example configuration template
├── universe_harness/
│   ├── __init__.py                # Package version
│   ├── config.py                  # Config loader, deep merge, env overrides
│   ├── graph.py                   # GraphNode, GraphEdge, UniverseSnapshot
│   ├── adapters.py                # AdapterRegistry, StarterAdapter, HierarchyAdapter, inspect_vault
│   ├── onboarding.py              # Presets, Obsidian vault provisioner, apply_onboarding, CLI
│   └── server.py                  # ThreadingHTTPServer, SSE stream, onboarding & static routes
├── web/
│   ├── index.html                 # Top bar, canvas, node Inspector, 4-step Onboarding Wizard
│   ├── style.css                  # Night/Day tokens, Calm mode, Wizard & responsive styles
│   └── app.js                     # Canvas 2D constellation, camera, SSE client, Wizard UI
└── tests/
    ├── test_config.py
    ├── test_graph.py
    ├── test_onboarding.py
    └── test_server.py
```
