# Architecture — Universe Harness

Universe Harness uses a lean **two-tier local architecture**:

`Python 3 stdlib HTTP + SSE` ↔ `Vanilla HTML / CSS / Canvas 2D / ES`

No build step, no bundler, and zero external runtime dependencies.

---

## Core Abstractions

### 1. Universe (Workspace Profile)
A **Universe** is a self-contained workspace definition loaded via `universe_harness/config.py` (`universe.config.json`, `$UNIVERSE_CONFIG`, or environment overrides). Runtime state lives isolated under `data_dir` (`.universe-data/` by default) so the target project repository stays clean.

### 2. Constellation Graph (`universe_harness/graph.py`)
Every view of a Universe is projected as an immutable, JSON-serializable snapshot:

- `GraphNode`: `id`, `kind` (`human`, `agent`, `workspace`, `vault`, `infra`, etc.), `label`, `subtitle`, `status`, `(x, y)` spatial coordinates, and arbitrary `meta` attributes.
- `GraphEdge`: directed relationship (`source`, `target`, `kind`, `label`).
- `UniverseSnapshot`: `universe`, `version`, `generated_at`, active `adapters` metadata, `nodes`, and `edges`.

### 3. Adapter Protocol (`universe_harness/adapters.py`)
Adapters implement `UniverseAdapter.collect(cfg) -> (nodes, edges)` and register with `AdapterRegistry`. `AdapterRegistry.collect_all(cfg)` runs enabled adapters in isolation:

- Node IDs are deduplicated deterministically.
- Failing adapters record an error summary in `adapters` metadata without crashing the snapshot or starving healthy adapters.
- Planned adapter categories (`ROADMAP.md`):
  - **Agent Runners** (CLI/MCP/HTTP bridges for Claude, Codex, Gemini, local runners)
  - **Context & Vault Stores** (Markdown/Obsidian vaults, optional graph databases)
  - **Telemetry & Infra Collectors** (Git/GitHub state, CI runners, host metrics)

### 4. Missions & Briefings *(Planned — `v0.4`)*
Cross-agent task dispatch, simultaneous multi-officer briefings, and split/floating chat panes will layer onto the same snapshot + SSE bus.

---

## Security & Safety Boundaries

- **Loopback bind by default**: `host` defaults to `127.0.0.1` (`port` `8995`).
- **Per-boot write token**: `UniverseState` generates a cryptographically random `write_token` (`secrets.token_urlsafe(24)`) at startup for future mutating routes (`X-Universe-Token`).
- **Safe static file resolution**: Static requests under `web/` canonicalize paths with `Path.resolve()`, block `..` traversal and escaping symlinks with `403`, and set `X-Content-Type-Options: nosniff` and `Referrer-Policy: no-referrer`.
- **Safe DOM rendering**: The frontend builds Inspector content with `textContent` and DOM APIs rather than `innerHTML` with untrusted data.
- **Human-in-the-loop gates**: External deployments, paid API calls, and destructive operations remain explicitly gated behind human approval.

---

## Module Map

```text
universe-harness/
├── server.py                      # CLI entrypoint (--host, --port, --config)
├── universe.config.example.json   # Example configuration template
├── universe_harness/
│   ├── __init__.py                # Package version
│   ├── config.py                  # Config loader, deep merge, env overrides
│   ├── graph.py                   # GraphNode, GraphEdge, UniverseSnapshot
│   ├── adapters.py                # UniverseAdapter ABC, AdapterRegistry, StarterAdapter
│   └── server.py                  # ThreadingHTTPServer, SSE stream, static + API routes
├── web/
│   ├── index.html                 # Top bar, full-bleed canvas, node Inspector
│   ├── style.css                  # Night/Day tokens, Calm mode, responsive layout
│   └── app.js                     # Canvas 2D constellation, camera, SSE client, Inspector
└── tests/
    ├── test_config.py
    ├── test_graph.py
    └── test_server.py
```
