"""Guided onboarding, Obsidian vault provisioner, custom hierarchy builder, and CLI.

Python 3.11+ standard library only.
"""
from __future__ import annotations

import argparse
import copy
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from typing import Any

from universe_harness.config import DEFAULT_CONFIG, deep_merge, load_config, resolve_config_path, resolve_data_dir

TIERS = ("coordinator", "specialist", "advisor")
VENDORS = ("claude", "codex", "gemini", "local", "custom", "")
RELATION_TYPES = ("directs", "co_leads", "delegates", "reviews", "collaborates", "advises")

_EXACT_FORBIDDEN_PATHS = (
    Path("/"),
    Path("/System"),
    Path("/usr"),
    Path("/etc"),
    Path("/bin"),
    Path("/sbin"),
    Path("/var"),
    Path("/Library"),
    Path("/Applications"),
)
_DESCENDANT_FORBIDDEN_DIRS = (
    Path("/System"),
    Path("/usr"),
    Path("/etc"),
    Path("/bin"),
    Path("/sbin"),
    Path("/Library"),
    Path("/Applications"),
)
_FORBIDDEN_EXACT = {p for raw in _EXACT_FORBIDDEN_PATHS for p in (raw, raw.resolve())}
_FORBIDDEN_PARENTS = {p for raw in _DESCENDANT_FORBIDDEN_DIRS for p in (raw, raw.resolve())}

PILLAR_TEMPLATES: dict[str, list[dict[str, str]]] = {
    "product": [
        {"code": "P1", "name": "Reference Quality", "description": "Every feature and interface stands up to craft with no half-finished shortcuts."},
        {"code": "P2", "name": "Clarity & Calm", "description": "Low cognitive load, showing over telling, and explicit ownership per role."},
        {"code": "P3", "name": "Verifiable Engineering", "description": "Reproducible tests, clean git hygiene, and honest verification before shipping."},
        {"code": "P4", "name": "Sustainable Scope", "description": "Transparent compute usage and deliberate simplicity."},
    ],
    "research": [
        {"code": "R1", "name": "Primary Evidence", "description": "Every claim traces back to primary sources, reproducible scripts, or verified data."},
        {"code": "R2", "name": "Synthesis Over Volume", "description": "Distill findings into structured vault notes and clear visual diagrams."},
        {"code": "R3", "name": "Adversarial Rigor", "description": "Actively test counter-hypotheses and document open uncertainties explicitly."},
    ],
    "creative": [
        {"code": "C1", "name": "Bespoke Craft", "description": "Original visual and narrative voice — never generic templates."},
        {"code": "C2", "name": "Cohesive World", "description": "Shared design language, constraints, and lore documented in the Obsidian vault."},
        {"code": "C3", "name": "Playable Iteration", "description": "Fast prototypes inspected directly rather than over-theorized."},
    ],
    "operations": [
        {"code": "O1", "name": "Reliability First", "description": "Predictable workflows, clear runbooks, and graceful recovery."},
        {"code": "O2", "name": "Human-in-the-Loop", "description": "Explicit approvals before external deploys, destructive actions, or spend."},
        {"code": "O3", "name": "Auditability", "description": "Append-only decision and activity logs in the shared vault."},
    ],
}

HIERARCHY_PRESETS: dict[str, dict[str, Any]] = {
    "studio": {
        "label": "Creative Studio",
        "description": "Default calm product/studio structure — no sci-fi jargon.",
        "lead": {"title": "Founder", "subtitle": "Vision & Decisions"},
        "roles": [
            {"id": "director", "name": "Director", "code": "DIR", "tier": "coordinator", "vendor": "claude", "responsibility": "Planning, scope, and review", "reports_to": "lead"},
            {"id": "engineer", "name": "Engineer", "code": "ENG", "tier": "specialist", "vendor": "codex", "responsibility": "Implementation and tests", "reports_to": "director"},
            {"id": "designer", "name": "Designer", "code": "DES", "tier": "specialist", "vendor": "gemini", "responsibility": "UX, visuals, and architecture", "reports_to": "director"},
            {"id": "reviewer", "name": "Reviewer", "code": "REV", "tier": "advisor", "vendor": "claude", "responsibility": "Quality and safety checks", "reports_to": "lead"},
        ],
        "relations": [
            {"source": "lead", "target": "director", "type": "directs", "label": "goals"},
            {"source": "director", "target": "engineer", "type": "delegates", "label": "builds"},
            {"source": "director", "target": "designer", "type": "delegates", "label": "craft"},
            {"source": "reviewer", "target": "engineer", "type": "reviews", "label": "verifies"},
            {"source": "reviewer", "target": "lead", "type": "advises", "label": "risks"},
        ],
    },
    "research": {
        "label": "Research Lab",
        "description": "Evidence-driven lab with synthesis and peer review.",
        "lead": {"title": "Principal Investigator", "subtitle": "Hypothesis & Direction"},
        "roles": [
            {"id": "lead-researcher", "name": "Lead Researcher", "code": "LRS", "tier": "coordinator", "vendor": "claude", "responsibility": "Research plan and synthesis", "reports_to": "lead"},
            {"id": "data-analyst", "name": "Data Analyst", "code": "ANA", "tier": "specialist", "vendor": "codex", "responsibility": "Experiments, scripts, and metrics", "reports_to": "lead-researcher"},
            {"id": "synthesizer", "name": "Synthesizer", "code": "SYN", "tier": "specialist", "vendor": "gemini", "responsibility": "Literature and vault notes", "reports_to": "lead-researcher"},
            {"id": "peer-reviewer", "name": "Peer Reviewer", "code": "PRV", "tier": "advisor", "vendor": "claude", "responsibility": "Counter-checks and rigor", "reports_to": "lead"},
        ],
        "relations": [
            {"source": "lead", "target": "lead-researcher", "type": "directs", "label": "questions"},
            {"source": "lead-researcher", "target": "data-analyst", "type": "delegates", "label": "experiments"},
            {"source": "lead-researcher", "target": "synthesizer", "type": "delegates", "label": "synthesis"},
            {"source": "peer-reviewer", "target": "data-analyst", "type": "reviews", "label": "methods"},
            {"source": "peer-reviewer", "target": "lead", "type": "advises", "label": "critique"},
        ],
    },
    "orchestra": {
        "label": "Orchestra",
        "description": "Musical ensemble organized around tempo, composition, and critique.",
        "lead": {"title": "Conductor", "subtitle": "Tempo & Interpretation"},
        "roles": [
            {"id": "concertmaster", "name": "Concertmaster", "code": "CON", "tier": "coordinator", "vendor": "claude", "responsibility": "Ensemble alignment and cues", "reports_to": "lead"},
            {"id": "composer", "name": "Composer", "code": "CMP", "tier": "specialist", "vendor": "gemini", "responsibility": "Structure, themes, and design", "reports_to": "concertmaster"},
            {"id": "instrumentalist", "name": "Instrumentalist", "code": "INS", "tier": "specialist", "vendor": "codex", "responsibility": "Execution and precision", "reports_to": "concertmaster"},
            {"id": "critic", "name": "Critic", "code": "CRT", "tier": "advisor", "vendor": "claude", "responsibility": "Listening, balance, and review", "reports_to": "lead"},
        ],
        "relations": [
            {"source": "lead", "target": "concertmaster", "type": "directs", "label": "tempo"},
            {"source": "concertmaster", "target": "composer", "type": "collaborates", "label": "score"},
            {"source": "concertmaster", "target": "instrumentalist", "type": "delegates", "label": "parts"},
            {"source": "critic", "target": "lead", "type": "advises", "label": "balance"},
        ],
    },
    "workshop": {
        "label": "Craft Workshop",
        "description": "Guild-inspired workshop focused on architecture, making, and inspection.",
        "lead": {"title": "Master", "subtitle": "Craft & Standards"},
        "roles": [
            {"id": "architect", "name": "Architect", "code": "ARC", "tier": "coordinator", "vendor": "gemini", "responsibility": "Blueprints and system design", "reports_to": "lead"},
            {"id": "artisan", "name": "Artisan", "code": "ART", "tier": "specialist", "vendor": "codex", "responsibility": "Hands-on building and tooling", "reports_to": "architect"},
            {"id": "scribe", "name": "Scribe", "code": "SCR", "tier": "specialist", "vendor": "claude", "responsibility": "Documentation and vault chronicle", "reports_to": "architect"},
            {"id": "inspector", "name": "Inspector", "code": "INP", "tier": "advisor", "vendor": "claude", "responsibility": "Verification and acceptance", "reports_to": "lead"},
        ],
        "relations": [
            {"source": "lead", "target": "architect", "type": "directs", "label": "brief"},
            {"source": "architect", "target": "artisan", "type": "delegates", "label": "build"},
            {"source": "architect", "target": "scribe", "type": "delegates", "label": "record"},
            {"source": "inspector", "target": "artisan", "type": "reviews", "label": "inspects"},
            {"source": "inspector", "target": "lead", "type": "advises", "label": "sign-off"},
        ],
    },
    "starship": {
        "label": "Starship Bridge",
        "description": "Classic bridge crew metaphor for mission command and exploration.",
        "lead": {"title": "Commander", "subtitle": "Mission & Directives"},
        "roles": [
            {"id": "captain", "name": "Captain", "code": "CPT", "tier": "coordinator", "vendor": "claude", "responsibility": "Crew steering, reviews, and merges", "reports_to": "lead"},
            {"id": "first-officer", "name": "First Officer", "code": "XO", "tier": "coordinator", "vendor": "codex", "responsibility": "Execution, ops, and backup lead", "reports_to": "captain"},
            {"id": "science-officer", "name": "Science Officer", "code": "SCI", "tier": "specialist", "vendor": "gemini", "responsibility": "Research, architecture, and analysis", "reports_to": "captain"},
            {"id": "chief-engineer", "name": "Chief Engineer", "code": "ENG", "tier": "specialist", "vendor": "codex", "responsibility": "Core systems and pipelines", "reports_to": "first-officer"},
        ],
        "relations": [
            {"source": "lead", "target": "captain", "type": "directs", "label": "mission"},
            {"source": "captain", "target": "first-officer", "type": "co_leads", "label": "bridge"},
            {"source": "captain", "target": "science-officer", "type": "delegates", "label": "inquiry"},
            {"source": "first-officer", "target": "chief-engineer", "type": "delegates", "label": "systems"},
        ],
    },
}

AGENT_ONBOARDING_PROMPT = (
    "Read ONBOARDING.md in this repository and guide me step by step through setting up "
    "Universe Harness for my project. Ask one short group of questions at a time, recommend "
    "an Obsidian vault, let me pick or customize my own hierarchy (no Star-Trek theme required), "
    "and finish by running `python3 -m universe_harness.onboarding --from-json -`."
)


def slugify(text: str, fallback: str = "universe") -> str:
    raw = re.sub(r"[^a-z0-9]+", "-", str(text or "").strip().lower()).strip("-")
    if not raw:
        return fallback
    if not raw[0].isalpha():
        return f"u-{raw}"[:40].strip("-") or fallback
    return raw[:40].strip("-") or fallback


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=str(path.parent))
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def _write_if_missing(path: Path, text: str) -> bool:
    if path.exists():
        return False
    _atomic_write(path, text)
    return True


def validate_target_path(raw_path: str, base_dir: Path, label: str = "path") -> Path:
    """Validate and resolve a workspace or vault path without allowing traversal or system roots."""
    s = str(raw_path or "").strip()
    if not s:
        raise ValueError(f"{label} must not be empty.")
    expanded = Path(s).expanduser()
    if ".." in expanded.parts:
        raise ValueError(f"{label} must not contain '..' segments.")

    candidate = expanded if expanded.is_absolute() else (base_dir / expanded)
    resolved = candidate.resolve()

    if resolved in _FORBIDDEN_EXACT:
        raise ValueError(f"{label} cannot point to system root: {resolved}")
    for forbidden in _FORBIDDEN_PARENTS:
        if resolved == forbidden or forbidden in resolved.parents:
            raise ValueError(f"{label} cannot reside inside system directory: {forbidden}")
    return resolved


def _sanitize_code(raw_code: str, fallback_name: str, used_codes: set[str]) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9]+", "", str(raw_code or "").upper())[:6]
    if not cleaned:
        words = re.findall(r"[A-Za-z0-9]+", fallback_name.upper())
        if len(words) >= 2:
            cleaned = "".join(w[0] for w in words[:4])[:6]
        elif words:
            cleaned = words[0][:3]
        else:
            cleaned = "AGT"
    candidate = cleaned
    idx = 2
    while candidate in used_codes:
        suffix = str(idx)
        candidate = f"{cleaned[: max(1, 6 - len(suffix))]}{suffix}"
        idx += 1
    used_codes.add(candidate)
    return candidate


def _normalize_pillars(raw_pillars: Any) -> list[dict[str, str]]:
    if not isinstance(raw_pillars, list):
        return copy.deepcopy(PILLAR_TEMPLATES["product"])
    out: list[dict[str, str]] = []
    for idx, item in enumerate(raw_pillars[:8]):
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip()
        desc = str(item.get("description") or "").strip()
        code = re.sub(r"[^A-Za-z0-9_-]+", "", str(item.get("code") or f"P{idx + 1}")).upper()[:8] or f"P{idx + 1}"
        if name or desc:
            out.append({"code": code, "name": name or code, "description": desc})
    return out


def normalize_onboarding_payload(raw: dict[str, Any], base_dir: Path) -> dict[str, Any]:
    """Normalize and validate an onboarding payload from the wizard, agent, or CLI."""
    if not isinstance(raw, dict):
        raise ValueError("Onboarding payload must be a JSON object.")

    raw_universe = raw.get("universe") if isinstance(raw.get("universe"), dict) else {}
    raw_hierarchy = raw.get("hierarchy") if isinstance(raw.get("hierarchy"), dict) else {}
    raw_prefs = raw.get("preferences") if isinstance(raw.get("preferences"), dict) else {}

    universe_name = str(raw_universe.get("name") or "My Universe").strip() or "My Universe"
    universe_id = slugify(str(raw_universe.get("id") or universe_name), fallback="universe")
    mission = str(raw_universe.get("mission") or "Coordinate humans, agents, and knowledge in one calm workspace.").strip()

    raw_root = str(raw_universe.get("root") or ".").strip() or "."
    root_path = validate_target_path(raw_root, base_dir, label="Workspace root")

    create_vault = bool(raw_universe.get("create_vault", True))
    default_vault_raw = str(Path(raw_root) / "vault") if raw_root != "." else "./vault"
    raw_vault = str(raw_universe.get("vault") or default_vault_raw).strip() or default_vault_raw
    vault_path = validate_target_path(raw_vault, base_dir, label="Obsidian vault path")

    pillars_raw = raw_universe.get("pillars")
    if pillars_raw is None:
        pillar_preset = str(raw_universe.get("pillar_preset") or "product").strip().lower()
        pillars = copy.deepcopy(PILLAR_TEMPLATES.get(pillar_preset, PILLAR_TEMPLATES["product"]))
    else:
        pillars = _normalize_pillars(pillars_raw)

    theme_key = str(raw_hierarchy.get("theme") or "studio").strip().lower()
    preset = HIERARCHY_PRESETS.get(theme_key)

    raw_lead = raw_hierarchy.get("lead") if isinstance(raw_hierarchy.get("lead"), dict) else {}
    default_lead = preset["lead"] if preset else {"title": "Lead", "subtitle": "Mission & Decisions"}
    lead_title = str(raw_lead.get("title") or default_lead["title"]).strip() or default_lead["title"]
    lead_subtitle = str(raw_lead.get("subtitle") or default_lead["subtitle"]).strip() or default_lead["subtitle"]

    if "roles" in raw_hierarchy and isinstance(raw_hierarchy.get("roles"), list):
        source_roles = raw_hierarchy["roles"]
    elif preset is not None:
        source_roles = preset["roles"]
    else:
        source_roles = HIERARCHY_PRESETS["studio"]["roles"]

    roles: list[dict[str, str]] = []
    used_ids: set[str] = {"lead"}
    used_codes: set[str] = set()
    id_remap: dict[str, str] = {"lead": "lead"}

    for idx, item in enumerate(source_roles[:24]):
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip()
        if not name:
            continue
        orig_id = str(item.get("id") or name).strip()
        base_id = slugify(orig_id, fallback=f"role-{idx + 1}")
        role_id = base_id
        n = 2
        while role_id in used_ids:
            role_id = f"{base_id[:34]}-{n}"
            n += 1
        used_ids.add(role_id)
        if orig_id:
            id_remap[orig_id] = role_id

        code = _sanitize_code(str(item.get("code") or ""), name, used_codes)
        tier = str(item.get("tier") or "specialist").strip().lower()
        if tier not in TIERS:
            tier = "specialist"
        vendor = str(item.get("vendor") or "").strip().lower()
        if vendor not in VENDORS:
            vendor = "custom"
        responsibility = str(item.get("responsibility") or "").strip()
        reports_to_raw = str(item.get("reports_to") or "lead").strip() or "lead"

        roles.append(
            {
                "id": role_id,
                "name": name,
                "code": code,
                "tier": tier,
                "vendor": vendor,
                "responsibility": responsibility,
                "reports_to": reports_to_raw,
            }
        )

    valid_nodes = {"lead", *(r["id"] for r in roles)}
    for role in roles:
        mapped = id_remap.get(role["reports_to"], role["reports_to"])
        if mapped not in valid_nodes or mapped == role["id"]:
            mapped = "lead"
        role["reports_to"] = mapped

    if "relations" in raw_hierarchy and isinstance(raw_hierarchy.get("relations"), list):
        raw_rels = raw_hierarchy["relations"]
    elif "roles" not in raw_hierarchy and preset is not None:
        raw_rels = preset["relations"]
    else:
        raw_rels = [
            {
                "source": r["reports_to"],
                "target": r["id"],
                "type": "directs" if r["reports_to"] == "lead" else "delegates",
                "label": r["responsibility"].split(",")[0][:24] if r["responsibility"] else "owns",
            }
            for r in roles
        ]

    relations: list[dict[str, str]] = []
    seen_edges: set[tuple[str, str, str]] = set()
    for rel in raw_rels:
        if not isinstance(rel, dict):
            continue
        src = id_remap.get(str(rel.get("source") or "").strip(), str(rel.get("source") or "").strip())
        dst = id_remap.get(str(rel.get("target") or "").strip(), str(rel.get("target") or "").strip())
        if src not in valid_nodes or dst not in valid_nodes or src == dst:
            continue
        rtype = str(rel.get("type") or "collaborates").strip().lower()
        if rtype not in RELATION_TYPES:
            rtype = "collaborates"
        label = str(rel.get("label") or rtype).strip()[:32]
        key = (src, dst, rtype)
        if key in seen_edges:
            continue
        seen_edges.add(key)
        relations.append({"source": src, "target": dst, "type": rtype, "label": label})

    ui_theme = str(raw_prefs.get("theme") or "night").strip().lower()
    if ui_theme not in ("night", "day"):
        ui_theme = "night"
    calm = bool(raw_prefs.get("calm", False))

    port_val = raw_prefs.get("port", DEFAULT_CONFIG["port"])
    try:
        port = int(port_val)
    except (TypeError, ValueError) as exc:
        raise ValueError("Port must be an integer.") from exc
    if port != 0 and not (1024 <= port <= 65535):
        raise ValueError("Port must be 0 or between 1024 and 65535.")

    return {
        "universe": {
            "id": universe_id,
            "name": universe_name,
            "mission": mission,
            "root": raw_root,
            "root_resolved": str(root_path),
            "vault": raw_vault,
            "vault_resolved": str(vault_path),
            "create_vault": create_vault,
            "pillars": pillars,
        },
        "hierarchy": {
            "theme": theme_key or "custom",
            "lead": {"title": lead_title, "subtitle": lead_subtitle},
            "roles": roles,
            "relations": relations,
        },
        "preferences": {
            "theme": ui_theme,
            "calm": calm,
            "port": port,
        },
    }


def _mermaid_safe(text: str) -> str:
    return str(text or "").replace('"', "'").replace("\n", " ").strip()


def _render_hierarchy_markdown(spec: dict[str, Any]) -> str:
    universe = spec["universe"]
    hierarchy = spec["hierarchy"]
    lead = hierarchy["lead"]
    roles = hierarchy["roles"]
    relations = hierarchy["relations"]

    lines = [
        "---",
        f"universe: {universe['id']}",
        f"theme: {hierarchy['theme']}",
        "---",
        f"# Hierarchy — {universe['name']}",
        "",
        f"**Lead:** {lead['title']} — *{lead['subtitle']}*",
        "",
        "## Roles",
        "",
        "| Code | Role | Tier | Vendor | Reports To | Responsibility |",
        "|---|---|---|---|---|---|",
    ]

    name_by_id = {"lead": lead["title"], **{r["id"]: r["name"] for r in roles}}
    for role in roles:
        vendor_display = role["vendor"] or "agnostic"
        reports_label = name_by_id.get(role["reports_to"], role["reports_to"])
        resp = role["responsibility"] or "—"
        lines.append(
            f"| `{role['code']}` | {role['name']} | {role['tier']} | {vendor_display} | {reports_label} | {resp} |"
        )

    lines.extend(["", "## Flow", "", "```mermaid", "flowchart TD"])
    lines.append(f'    lead["{_mermaid_safe(lead["title"])} ({_mermaid_safe(lead["subtitle"])})"]')
    for role in roles:
        mid = re.sub(r"[^A-Za-z0-9_]", "_", role["id"])
        lines.append(f'    {mid}["{_mermaid_safe(role["code"])}: {_mermaid_safe(role["name"])}"]')
    for rel in relations:
        src = "lead" if rel["source"] == "lead" else re.sub(r"[^A-Za-z0-9_]", "_", rel["source"])
        dst = "lead" if rel["target"] == "lead" else re.sub(r"[^A-Za-z0-9_]", "_", rel["target"])
        lbl = _mermaid_safe(rel.get("label") or rel.get("type") or "")
        if lbl:
            lines.append(f"    {src} -->|{lbl}| {dst}")
        else:
            lines.append(f"    {src} --> {dst}")
    lines.extend(["```", ""])
    return "\n".join(lines)


def provision_obsidian_vault(vault_path: Path, spec: dict[str, Any]) -> dict[str, Any]:
    """Create a structured Obsidian vault non-destructively (updates HIERARCHY.md)."""
    universe = spec["universe"]
    hierarchy = spec["hierarchy"]
    lead = hierarchy["lead"]
    roles = hierarchy["roles"]
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    vault_path.mkdir(parents=True, exist_ok=True)
    (vault_path / ".obsidian").mkdir(parents=True, exist_ok=True)
    (vault_path / "notes").mkdir(parents=True, exist_ok=True)
    (vault_path / "inbox").mkdir(parents=True, exist_ok=True)

    created: list[str] = []
    updated: list[str] = []
    preserved: list[str] = []

    def ensure(rel: str, content: str) -> None:
        target = vault_path / rel
        if _write_if_missing(target, content):
            created.append(rel)
        else:
            preserved.append(rel)

    ensure(
        ".obsidian/app.json",
        json.dumps(
            {
                "useMarkdownLinks": False,
                "newLinkFormat": "shortest",
                "strictLineBreaks": False,
                "showUnsupportedFiles": False,
            },
            indent=2,
        )
        + "\n",
    )

    ensure(
        ".obsidian/graph.json",
        json.dumps(
            {
                "collapse-filter": False,
                "search": "",
                "showTags": True,
                "showAttachments": False,
                "hideUnresolved": False,
                "colorGroups": [
                    {"query": "path:MISSION OR path:HIERARCHY", "color": {"a": 1, "rgb": 6461690}},
                    {"query": "path:NOW OR path:BACKLOG", "color": {"a": 1, "rgb": 3461017}},
                    {"query": "path:LOG OR path:DECISIONS", "color": {"a": 1, "rgb": 16096779}},
                ],
            },
            indent=2,
        )
        + "\n",
    )

    ensure(
        "README.md",
        "\n".join(
            [
                f"# {universe['name']} — Knowledge Vault",
                "",
                "This Obsidian vault is the shared memory for humans and AI agents working in this Universe.",
                "",
                "## Core Notes",
                "- [[MISSION]] — Purpose, guiding principles, and quality pillars",
                "- [[HIERARCHY]] — Lead, roles, responsibilities, and reporting map",
                "- [[NOW]] — Current active focus and open streams",
                "- [[LOG]] — Append-only chronological activity log",
                "- [[DECISIONS]] — Recorded decisions and rationale",
                "- [[BACKLOG]] — Prioritized upcoming work",
                "- [[AGENTS-GUIDE]] — How AI agents read, write, and align here",
                "",
                "## Folders",
                "- `notes/` — Topic notes, architecture memos, and research",
                "- `inbox/` — Briefs and incoming tasks",
                "",
            ]
        ),
    )

    pillar_rows = [
        f"| `{p['code']}` | {p['name']} | {p['description'] or '—'} |"
        for p in universe["pillars"]
    ] or ["| `P1` | Clarity | Keep goals, ownership, and decisions explicit. |"]

    ensure(
        "MISSION.md",
        "\n".join(
            [
                "---",
                f"universe: {universe['id']}",
                f"created: {now_iso}",
                "---",
                f"# Mission — {universe['name']}",
                "",
                universe["mission"],
                "",
                "## Guiding Pillars",
                "",
                "| Code | Pillar | Standard |",
                "|---|---|---|",
                *pillar_rows,
                "",
            ]
        ),
    )

    ensure(
        "NOW.md",
        "\n".join(
            [
                "---",
                f"updated: {now_iso}",
                "---",
                f"# NOW — {universe['name']}",
                "",
                "## Active Focus",
                "- Universe initialized and ready for first workstream.",
                "",
                "## Next Up",
                "1. Review [[MISSION]] and [[HIERARCHY]].",
                "2. Add first tasks to [[BACKLOG]].",
                "",
            ]
        ),
    )

    role_codes = ", ".join(r["code"] for r in roles) or "none"
    ensure(
        "LOG.md",
        "\n".join(
            [
                "# Activity Log",
                "",
                f"- `{now_iso}` **INIT** `{universe['id']}` — Provisioned Obsidian vault (lead: {lead['title']}; roles: {role_codes}).",
                "",
            ]
        ),
    )

    ensure(
        "DECISIONS.md",
        "\n".join(
            [
                "# Decisions",
                "",
                "| ID | Date | Decision | Rationale |",
                "|---|---|---|---|",
                f"| D1 | {now_iso[:10]} | Hierarchy theme: `{hierarchy['theme']}` ({lead['title']}) | Selected during Universe Harness onboarding. |",
                "",
            ]
        ),
    )

    ensure(
        "BACKLOG.md",
        "\n".join(
            [
                "# Backlog",
                "",
                "## Ready",
                "- [ ] Define the first milestone in [[NOW]] and record key constraints in `notes/`.",
                "",
                "## Later",
                "- [ ] Connect additional repository, telemetry, or agent adapters.",
                "",
            ]
        ),
    )

    ensure(
        "AGENTS-GUIDE.md",
        "\n".join(
            [
                f"# Agent Alignment Guide — {universe['name']}",
                "",
                "1. Read [[MISSION]], [[HIERARCHY]], [[NOW]], and the end of [[LOG]] before starting a task.",
                "2. Check [[DECISIONS]] instead of guessing open product or architecture questions.",
                "3. Log meaningful progress and hand-offs as concise lines in [[LOG]].",
                "4. Store reusable findings in `notes/` with `[[wikilinks]]`.",
                "5. Ask the human Lead before external deploys, destructive writes, or paid runs.",
                "",
            ]
        ),
    )

    hierarchy_path = vault_path / "HIERARCHY.md"
    had_hierarchy = hierarchy_path.exists()
    _atomic_write(hierarchy_path, _render_hierarchy_markdown(spec))
    (updated if had_hierarchy else created).append("HIERARCHY.md")

    return {
        "vault_path": str(vault_path),
        "created": created,
        "updated": updated,
        "preserved": preserved,
    }


def apply_onboarding(
    raw_payload: dict[str, Any],
    config_path: str | Path | None = None,
    base_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Validate onboarding spec, provision Obsidian vault, and save config + hierarchy."""
    resolved_cfg_path = resolve_config_path(config_path)
    anchor = Path(base_dir).expanduser().resolve() if base_dir is not None else resolved_cfg_path.parent.resolve()

    spec = normalize_onboarding_payload(raw_payload, anchor)
    existing_cfg = load_config(resolved_cfg_path)

    vault_result: dict[str, Any] | None = None
    if spec["universe"]["create_vault"]:
        vault_result = provision_obsidian_vault(Path(spec["universe"]["vault_resolved"]), spec)

    agents_list = [
        {
            "id": role["id"],
            "name": role["name"],
            "code": role["code"],
            "tier": role["tier"],
            "vendor": role["vendor"],
            "role": role["responsibility"],
            "reports_to": role["reports_to"],
        }
        for role in spec["hierarchy"]["roles"]
    ]

    completed_at = datetime.now(timezone.utc).isoformat()
    next_cfg = deep_merge(
        existing_cfg,
        {
            "port": spec["preferences"]["port"],
            "universe": {
                "id": spec["universe"]["id"],
                "name": spec["universe"]["name"],
                "mission": spec["universe"]["mission"],
                "root": spec["universe"]["root"],
                "vault": spec["universe"]["vault"],
                "pillars": spec["universe"]["pillars"],
            },
            "onboarding": {
                "completed": True,
                "completed_at": completed_at,
            },
            "preferences": {
                "theme": spec["preferences"]["theme"],
                "calm": spec["preferences"]["calm"],
            },
            "hierarchy": spec["hierarchy"],
            "adapters": {
                "hierarchy": True,
                "vault": True,
                "starter": True,
            },
            "agents": agents_list,
        },
    )

    data_dir = resolve_data_dir(next_cfg, base_dir=anchor)
    data_dir.mkdir(parents=True, exist_ok=True)
    hierarchy_path = data_dir / "hierarchy.json"
    _atomic_write(hierarchy_path, json.dumps(spec["hierarchy"], indent=2) + "\n")
    _atomic_write(resolved_cfg_path, json.dumps(next_cfg, indent=2) + "\n")

    return {
        "ok": True,
        "config_path": str(resolved_cfg_path),
        "hierarchy_path": str(hierarchy_path),
        "vault": vault_result,
        "config": next_cfg,
        "hierarchy": spec["hierarchy"],
    }


def onboarding_metadata(cfg: dict[str, Any]) -> dict[str, Any]:
    """Return presets, templates, and current state for the wizard and agent tooling."""
    onboarding_block = cfg.get("onboarding") if isinstance(cfg.get("onboarding"), dict) else {}
    universe_block = cfg.get("universe") if isinstance(cfg.get("universe"), dict) else {}
    hierarchy_block = cfg.get("hierarchy") if isinstance(cfg.get("hierarchy"), dict) else {}
    prefs_block = cfg.get("preferences") if isinstance(cfg.get("preferences"), dict) else {}

    return {
        "completed": bool(onboarding_block.get("completed", False)),
        "completed_at": onboarding_block.get("completed_at"),
        "presets": HIERARCHY_PRESETS,
        "pillar_templates": PILLAR_TEMPLATES,
        "tiers": list(TIERS),
        "vendors": [v for v in VENDORS if v],
        "relation_types": list(RELATION_TYPES),
        "agent_prompt": AGENT_ONBOARDING_PROMPT,
        "current": {
            "universe": copy.deepcopy(universe_block),
            "hierarchy": copy.deepcopy(hierarchy_block),
            "preferences": copy.deepcopy(prefs_block),
        },
    }


def _prompt(label: str, default: str = "") -> str:
    suffix = f" [{default}]" if default else ""
    answer = input(f"{label}{suffix}: ").strip()
    return answer if answer else default


def _run_interactive_cli(config_path: Path) -> dict[str, Any]:
    print("\nUniverse Harness — Interactive Onboarding\n")
    print("Tip: An Obsidian vault is recommended so humans and agents share one memory.\n")

    name = _prompt("1. Universe name", "My Universe")
    mission = _prompt(
        "2. Mission in one sentence",
        "Coordinate humans, AI agents, and knowledge in one calm workspace.",
    )
    root = _prompt("3. Project workspace path", ".")
    default_vault = "./vault" if root == "." else str(Path(root) / "vault")
    vault = _prompt("4. Obsidian vault path", default_vault)

    print("\nHierarchy presets (any custom titles work — sci-fi is completely optional):")
    preset_keys = list(HIERARCHY_PRESETS.keys())
    for idx, key in enumerate(preset_keys, start=1):
        p = HIERARCHY_PRESETS[key]
        print(f"  {idx}) {key:10s} — {p['label']} (lead: {p['lead']['title']})")
    chosen = _prompt("5. Choose preset key or number", "studio").lower()
    if chosen.isdigit() and 1 <= int(chosen) <= len(preset_keys):
        chosen = preset_keys[int(chosen) - 1]
    if chosen not in HIERARCHY_PRESETS:
        chosen = "studio"

    preset_lead = HIERARCHY_PRESETS[chosen]["lead"]
    lead_title = _prompt("6. Your (human lead) title", preset_lead["title"])
    lead_subtitle = _prompt("7. Lead focus subtitle", preset_lead["subtitle"])
    theme = _prompt("8. UI theme (night / day)", "night").lower()
    calm_raw = _prompt("9. Enable Calm reduced-motion mode? (y/N)", "n").lower()

    payload = {
        "universe": {
            "name": name,
            "mission": mission,
            "root": root,
            "vault": vault,
            "create_vault": True,
        },
        "hierarchy": {
            "theme": chosen,
            "lead": {"title": lead_title, "subtitle": lead_subtitle},
        },
        "preferences": {
            "theme": "day" if theme == "day" else "night",
            "calm": calm_raw in ("y", "yes", "true", "1"),
        },
    }
    return apply_onboarding(payload, config_path=config_path, base_dir=config_path.parent)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Configure Universe Harness and provision an Obsidian vault.")
    parser.add_argument("--config", default=None, help="Target universe.config.json path")
    parser.add_argument("--from-json", dest="from_json", default=None, help="Apply onboarding from JSON file or '-' for stdin")
    parser.add_argument("--interactive", action="store_true", help="Run interactive terminal onboarding Q&A")
    parser.add_argument("--print-presets", action="store_true", help="Print hierarchy and pillar presets as JSON")
    parser.add_argument("--preset", default="studio", help="Hierarchy preset key (studio, research, orchestra, workshop, starship)")
    parser.add_argument("--name", default=None, help="Universe name")
    parser.add_argument("--mission", default=None, help="Universe mission statement")
    parser.add_argument("--root", default=".", help="Workspace root path")
    parser.add_argument("--vault", default=None, help="Obsidian vault path (default: <root>/vault)")
    parser.add_argument("--lead-title", default=None, help="Custom title for the human lead node")
    parser.add_argument("--no-vault", action="store_true", help="Skip Obsidian vault creation")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.print_presets:
        print(
            json.dumps(
                {
                    "presets": HIERARCHY_PRESETS,
                    "pillar_templates": PILLAR_TEMPLATES,
                    "tiers": list(TIERS),
                    "vendors": [v for v in VENDORS if v],
                    "relation_types": list(RELATION_TYPES),
                },
                indent=2,
            )
        )
        return 0

    config_path = resolve_config_path(args.config)

    if args.interactive:
        result = _run_interactive_cli(config_path)
    elif args.from_json is not None:
        raw_text = sys.stdin.read() if args.from_json == "-" else Path(args.from_json).expanduser().read_text(encoding="utf-8")
        payload = json.loads(raw_text)
        result = apply_onboarding(payload, config_path=config_path, base_dir=config_path.parent)
    else:
        preset_key = args.preset if args.preset in HIERARCHY_PRESETS else "studio"
        payload: dict[str, Any] = {
            "universe": {
                "name": args.name or "My Universe",
                "mission": args.mission or "Coordinate humans, agents, and knowledge in one calm workspace.",
                "root": args.root,
                "create_vault": not args.no_vault,
            },
            "hierarchy": {"theme": preset_key},
        }
        if args.vault:
            payload["universe"]["vault"] = args.vault
        if args.lead_title:
            payload["hierarchy"]["lead"] = {"title": args.lead_title}
        result = apply_onboarding(payload, config_path=config_path, base_dir=config_path.parent)

    summary = {
        "ok": result["ok"],
        "config_path": result["config_path"],
        "hierarchy_path": result["hierarchy_path"],
        "vault": result["vault"],
        "universe": result["config"]["universe"],
    }
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
