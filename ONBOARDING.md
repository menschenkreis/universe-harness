# Onboarding Guide (For AI Agents & Users)

This file is the canonical setup protocol for **Universe Harness**.

If a user asks you to set up, onboard, or configure Universe Harness, follow this guide step by step. You can also inspect live presets programmatically with:

```bash
python3 -m universe_harness.onboarding --print-presets
```

---

## How to Interview the User

Keep the conversation calm and focused. **Ask one short group of questions per turn** (never dump all questions at once), and always offer sensible defaults so the user can reply quickly.

### Turn 1 — Universe, Mission & Pillars
Ask:
1. **Universe name** (e.g., *"My Studio"*, *"Acme Research"*).
2. **Mission in 1–2 sentences** — what is this workspace built to accomplish?
3. **Guiding pillars (optional)** — offer the built-in templates (`product`, `research`, `creative`, `operations`) or custom 3–4 pillars.

### Turn 2 — Workspace & Obsidian Vault
Ask:
1. **Project workspace path** (default: `.`).
2. **Obsidian vault path** (default: `./vault` or `<workspace>/vault`).

Recommend keeping the **Obsidian vault enabled** (`"create_vault": true`): it creates `.obsidian/` plus `README.md`, `MISSION.md`, `HIERARCHY.md` (with a Mermaid diagram), `NOW.md`, `LOG.md`, `DECISIONS.md`, `BACKLOG.md`, and `AGENTS-GUIDE.md` non-destructively (existing notes are preserved; only `HIERARCHY.md` updates on re-run).

### Turn 3 — Your Hierarchy (Any Metaphor or Custom Structure)
Explain that **any hierarchy or naming convention works** — there is no requirement to use Star-Trek titles. Offer:
- `studio` *(default)* — **Creative Studio** (`Founder` → `Director`, `Engineer`, `Designer`, `Reviewer`)
- `research` — **Research Lab** (`Principal Investigator` → `Lead Researcher`, `Data Analyst`, `Synthesizer`, `Peer Reviewer`)
- `orchestra` — **Orchestra** (`Conductor` → `Concertmaster`, `Composer`, `Instrumentalist`, `Critic`)
- `workshop` — **Craft Workshop** (`Master` → `Architect`, `Artisan`, `Scribe`, `Inspector`)
- `starship` — **Starship Bridge** (`Commander` → `Captain`, `First Officer`, `Science Officer`, `Chief Engineer`)
- `custom` — Any lead title, custom roles, short codes, tiers (`coordinator`, `specialist`, `advisor`), and reporting links (`reports_to`).

Ask which preset they want to start from (or what custom lead title and roles they want).

### Turn 4 — AI Vendors & Preferences
Ask:
1. Which AI tools/vendors will staff these roles (`claude`, `codex`, `gemini`, `local`, `custom`)?
2. Visual preferences: **Theme** (`night` default or `day`), **Calm reduced-motion mode** (`false` default or `true`), and **Port** (`8995` default).

---

## Provisioning Command & JSON Schema

Once the user confirms their choices, run `python3 -m universe_harness.onboarding --from-json -` with the following JSON schema on stdin:

```json
{
  "universe": {
    "name": "My Studio",
    "mission": "Build calm, reliable software with clear human-agent ownership.",
    "root": ".",
    "vault": "./vault",
    "create_vault": true,
    "pillar_preset": "product"
  },
  "hierarchy": {
    "theme": "studio",
    "lead": {
      "title": "Founder",
      "subtitle": "Vision & Decisions"
    },
    "roles": [
      {
        "id": "director",
        "name": "Director",
        "code": "DIR",
        "tier": "coordinator",
        "vendor": "claude",
        "responsibility": "Planning, scope, and review",
        "reports_to": "lead"
      },
      {
        "id": "engineer",
        "name": "Engineer",
        "code": "ENG",
        "tier": "specialist",
        "vendor": "codex",
        "responsibility": "Implementation and tests",
        "reports_to": "director"
      }
    ]
  },
  "preferences": {
    "theme": "night",
    "calm": false,
    "port": 8995
  }
}
```

Notes on the schema:
- You may omit `roles` when using a built-in `hierarchy.theme` (`studio`, `research`, `orchestra`, `workshop`, `starship`) to inherit its default roles, or pass a custom `roles` array (and optional `relations` array with `source`, `target`, `type`, `label`).
- Pass custom `universe.pillars` (`[{"code": "P1", "name": "...", "description": "..."}]`) instead of `pillar_preset` whenever the user defines custom pillars.
- `universe.config.json` and `.universe-data/` are git-ignored so local workspace details stay private.

---

## Verify After Provisioning

1. Run the test suite:
   ```bash
   python3 -m unittest discover -s tests -v
   ```
2. Start the server and tell the user the local URL:
   ```bash
   python3 server.py
   ```
   Open `http://127.0.0.1:8995` (or their chosen port). They can also reopen the browser wizard anytime via the **Setup** button.
