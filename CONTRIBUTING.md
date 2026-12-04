# Contributing to Universe Harness

Contributions are welcome! Universe Harness aims to stay lightweight, calm, readable, and dependency-free.

## Guidelines

1. **Stdlib-only core**: Keep `universe_harness/` and `web/` free of external runtime dependencies (Python 3.11+ stdlib on the backend, vanilla ES/Canvas/CSS on the frontend). Optional integrations belong in pluggable adapters.
2. **Clean, minimal diffs**: Keep modules small, single-purpose, and documented with concise docstrings.
3. **Privacy & secrets hygiene**: Never commit API keys, tokens, personal paths, machine hostnames, or private workspace fixtures.
4. **Tests before PRs**: Add or update unit tests in `tests/` for backend changes and run checks before opening a pull request:

```bash
python3 -m unittest discover -s tests -v
node --check web/app.js
```

## Writing an Adapter

Subclass `UniverseAdapter` from `universe_harness.adapters`:

1. Set unique `name`, `kind`, and `description` attributes.
2. Implement `collect(self, cfg: dict) -> tuple[list[GraphNode], list[GraphEdge]]`.
3. Register the adapter instance in `AdapterRegistry` and toggle it via `cfg["adapters"]`.
4. Handle missing local tools or directories gracefully so other adapters continue collecting cleanly.
