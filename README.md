# Universe Harness

**Universe Harness** is a local-first, vendor-agnostic, spatial multi-agent command harness for steering AI crews, workspaces (*Universes*), knowledge vaults, and tools on a calm interactive 2D canvas.

Instead of juggling disconnected terminal tabs, dashboards, and chat windows, Universe Harness projects your active project topology onto a single navigable constellation so humans and agents share the same spatial picture.

---

## Core Principles

- **Zero external runtime dependencies**: Python 3 standard library on the backend (`http.server` + SSE) and vanilla ES/Canvas/CSS on the frontend.
- **Vendor-agnostic agents**: Designed to coordinate Claude Code, Codex, Gemini, local models, or custom CLI/MCP/HTTP runners behind a uniform adapter protocol.
- **Multi-universe isolation**: Each workspace ("Universe") carries its own config, isolated `.universe-data/` state, knowledge vault, and adapter bindings.
- **Pluggable adapters**: Repositories, Markdown vaults, CI pipelines, and host telemetry plug in cleanly without hardcoding any single stack.
- **Loopback-first security**: Binds to `127.0.0.1` by default with strict static path checks and per-boot write tokens for mutating endpoints.
- **Calm, neurodivergent-friendly defaults**: Showing over telling, minimal visual noise, Night/Day themes, and a first-class Calm mode (`prefers-reduced-motion` aware).

---

## Quickstart

Requires **Python 3.11+** (no `pip install` needed).

```bash
cp universe.config.example.json universe.config.json
python3 server.py
```

Open [http://127.0.0.1:8995](http://127.0.0.1:8995) in your browser.

Optional flags and environment variables:

```bash
python3 server.py --host 127.0.0.1 --port 8995 --config universe.config.json
# Or via env: UNIVERSE_HOST, UNIVERSE_PORT, UNIVERSE_DATA_DIR, UNIVERSE_CONFIG
```

---

## Running Tests

```bash
python3 -m unittest discover -s tests -v
node --check web/app.js
```

---

## Documentation

- [ARCHITECTURE.md](ARCHITECTURE.md) — Two-tier local architecture, core abstractions, adapter contract, and security boundaries.
- [ROADMAP.md](ROADMAP.md) — Phased roadmap from the `v0.1` foundation to pluggable adapters, multi-universe registries, briefings, and standing orders.
- [CONTRIBUTING.md](CONTRIBUTING.md) — Dependency discipline, testing, adapter authoring, and privacy hygiene.
- [LICENSE](LICENSE) — MIT License.
