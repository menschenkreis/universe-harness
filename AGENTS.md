# Agent Instructions — Universe Harness

## First-Time Setup & Onboarding
If the user asks you to set up, onboard, or configure **Universe Harness** (or pastes the onboarding prompt), **read and follow [ONBOARDING.md](ONBOARDING.md)**.

## Core Repo Conventions
1. **Stdlib-only core**: Keep `universe_harness/` and `web/` free of external runtime dependencies (Python 3.11+ stdlib on the backend, vanilla HTML/CSS/Canvas/ES on the frontend).
2. **Obsidian vault alignment**: Once onboarding creates a `vault/` folder, read `vault/MISSION.md`, `vault/HIERARCHY.md`, `vault/NOW.md`, and `vault/DECISIONS.md` before starting substantive work, and append concise updates to `vault/LOG.md`.
3. **Calm, clear craft**: Prefer showing over telling, low cognitive load, safe DOM construction (`textContent`, never untrusted `innerHTML`), and explicit path/token guards on server routes.
4. **Verification before commit**:
   ```bash
   python3 -m unittest discover -s tests -v
   node --check web/app.js
   ```
5. **Privacy hygiene**: Never commit `universe.config.json`, `.universe-data/`, personal paths, hostnames, API keys, or tokens.
