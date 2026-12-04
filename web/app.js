const STORAGE_THEME = "universe-harness.theme";
const STORAGE_CALM = "universe-harness.calm";
const SESSION_SKIP_WIZARD = "universe-harness.skip-wizard";

const KIND_META = {
  human: { glyph: "◈", cssVar: "--kind-human", radius: 28 },
  agent: { glyph: "✦", cssVar: "--kind-agent", radius: 23 },
  workspace: { glyph: "◫", cssVar: "--kind-workspace", radius: 22 },
  vault: { glyph: "❖", cssVar: "--kind-vault", radius: 22 },
  infra: { glyph: "⚙", cssVar: "--kind-infra", radius: 22 },
};

const VAULT_PREVIEW_ITEMS = [
  ["README.md", "Vault entry point with [[wikilinks]]"],
  ["MISSION.md", "Purpose and guiding pillars"],
  ["HIERARCHY.md", "Roles table + live Mermaid flow diagram"],
  ["NOW.md", "Current active focus board"],
  ["LOG.md", "Append-only chronological log"],
  ["DECISIONS.md", "Recorded choices and rationale"],
  ["BACKLOG.md", "Prioritized upcoming work"],
  ["AGENTS-GUIDE.md", "Alignment protocol for AI agents"],
];

const state = {
  snapshot: null,
  nodes: [],
  edges: [],
  nodeById: new Map(),
  selectedId: null,
  hoveredId: null,
  camera: { x: 0, y: 0, zoom: 1 },
  drag: { active: false, moved: false, startX: 0, startY: 0, camX: 0, camY: 0 },
  stars: [],
  calm: false,
  theme: "night",
  sse: null,
  rafId: null,
  writeToken: "",
  onboardingMeta: null,
  wizard: {
    open: false,
    step: 0,
    submitting: false,
    vaultEdited: false,
    draft: null,
  },
};

const el = {
  root: document.documentElement,
  canvas: document.getElementById("universe-canvas"),
  universeName: document.getElementById("universe-name"),
  sseStatus: document.getElementById("sse-status"),
  btnSetup: document.getElementById("btn-setup"),
  btnTheme: document.getElementById("btn-theme"),
  btnCalm: document.getElementById("btn-calm"),
  btnReset: document.getElementById("btn-reset"),
  inspector: document.getElementById("inspector"),
  btnCloseInspector: document.getElementById("btn-close-inspector"),
  insKind: document.getElementById("ins-kind"),
  insLabel: document.getElementById("ins-label"),
  insSubtitle: document.getElementById("ins-subtitle"),
  insId: document.getElementById("ins-id"),
  insStatus: document.getElementById("ins-status"),
  insMeta: document.getElementById("ins-meta"),
  insConnections: document.getElementById("ins-connections"),
  toast: document.getElementById("toast"),
  wizardBackdrop: document.getElementById("wizard-backdrop"),
  wizardStepLabel: document.getElementById("wizard-step-label"),
  wizardTitle: document.getElementById("wizard-title"),
  wizardSteps: document.getElementById("wizard-steps"),
  wizardBody: document.getElementById("wizard-body"),
  wizardError: document.getElementById("wizard-error"),
  btnWizardClose: document.getElementById("btn-wizard-close"),
  btnWizardSkip: document.getElementById("btn-wizard-skip"),
  btnWizardBack: document.getElementById("btn-wizard-back"),
  btnWizardNext: document.getElementById("btn-wizard-next"),
};

function readWriteToken() {
  const meta = document.querySelector('meta[name="universe-token"]');
  const token = meta ? String(meta.getAttribute("content") || "").trim() : "";
  if (!token || token === "__UNIVERSE_TOKEN__") {
    return "";
  }
  return token;
}

function showToast(message) {
  el.toast.textContent = message;
  el.toast.hidden = false;
  window.clearTimeout(showToast._timer);
  showToast._timer = window.setTimeout(() => {
    el.toast.hidden = true;
  }, 4200);
}

function cssColor(varName, fallback) {
  const val = getComputedStyle(el.root).getPropertyValue(varName).trim();
  return val || fallback;
}

function buildStars(count = 90) {
  const stars = [];
  for (let i = 0; i < count; i += 1) {
    const a = Math.sin(i * 12.9898) * 43758.5453;
    const b = Math.sin(i * 78.233) * 24634.6345;
    const c = Math.sin(i * 39.425) * 19283.4123;
    stars.push({
      nx: a - Math.floor(a),
      ny: b - Math.floor(b),
      r: 0.7 + (c - Math.floor(c)) * 1.4,
      phase: (c - Math.floor(c)) * Math.PI * 2,
    });
  }
  return stars;
}

function applyTheme(theme) {
  state.theme = theme === "day" ? "day" : "night";
  el.root.setAttribute("data-theme", state.theme);
  el.btnTheme.textContent = state.theme === "night" ? "Day" : "Night";
  el.btnTheme.setAttribute("aria-pressed", String(state.theme === "day"));
  try {
    localStorage.setItem(STORAGE_THEME, state.theme);
  } catch {
    // Ignore storage errors in restricted contexts.
  }
  requestDraw();
}

function applyCalm(calm) {
  state.calm = Boolean(calm);
  el.root.setAttribute("data-calm", String(state.calm));
  el.btnCalm.setAttribute("aria-pressed", String(state.calm));
  try {
    localStorage.setItem(STORAGE_CALM, String(state.calm));
  } catch {
    // Ignore storage errors in restricted contexts.
  }
  scheduleLoop();
}

function loadPreferences() {
  let savedTheme = "night";
  let savedCalm = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  try {
    const t = localStorage.getItem(STORAGE_THEME);
    if (t === "day" || t === "night") {
      savedTheme = t;
    }
    const c = localStorage.getItem(STORAGE_CALM);
    if (c === "true" || c === "false") {
      savedCalm = c === "true";
    }
  } catch {
    // Ignore storage errors.
  }
  applyTheme(savedTheme);
  applyCalm(savedCalm);
}

function setSseState(statusKey, label) {
  el.sseStatus.setAttribute("data-state", statusKey);
  const textEl = el.sseStatus.querySelector(".status-text");
  if (textEl) {
    textEl.textContent = label;
  }
}

function applySnapshot(snapshot) {
  if (!snapshot || typeof snapshot !== "object") {
    return;
  }
  state.snapshot = snapshot;
  state.nodes = Array.isArray(snapshot.nodes) ? snapshot.nodes : [];
  state.edges = Array.isArray(snapshot.edges) ? snapshot.edges : [];
  state.nodeById = new Map(state.nodes.map((node) => [node.id, node]));

  const universeName = snapshot.universe && snapshot.universe.name ? snapshot.universe.name : "Starter Universe";
  el.universeName.textContent = universeName;

  if (state.selectedId) {
    if (state.nodeById.has(state.selectedId)) {
      renderInspector(state.nodeById.get(state.selectedId));
    } else {
      selectNode(null);
    }
  }
  requestDraw();
}

function fitCamera() {
  const rect = el.canvas.getBoundingClientRect();
  if (!state.nodes.length || rect.width === 0 || rect.height === 0) {
    state.camera = { x: 0, y: 0, zoom: 1 };
    requestDraw();
    return;
  }

  let minX = Infinity;
  let maxX = -Infinity;
  let minY = Infinity;
  let maxY = -Infinity;
  for (const node of state.nodes) {
    minX = Math.min(minX, node.x);
    maxX = Math.max(maxX, node.x);
    minY = Math.min(minY, node.y);
    maxY = Math.max(maxY, node.y);
  }

  const spanX = Math.max(220, maxX - minX + 180);
  const spanY = Math.max(220, maxY - minY + 180);
  const zoom = Math.max(0.45, Math.min(1.25, Math.min(rect.width / spanX, rect.height / spanY)));

  state.camera = {
    x: (minX + maxX) / 2,
    y: (minY + maxY) / 2,
    zoom,
  };
  requestDraw();
}

function screenToWorld(clientX, clientY) {
  const rect = el.canvas.getBoundingClientRect();
  const sx = clientX - rect.left;
  const sy = clientY - rect.top;
  return {
    x: (sx - rect.width / 2) / state.camera.zoom + state.camera.x,
    y: (sy - rect.height / 2) / state.camera.zoom + state.camera.y,
  };
}

function worldToScreen(wx, wy, width, height) {
  return {
    x: (wx - state.camera.x) * state.camera.zoom + width / 2,
    y: (wy - state.camera.y) * state.camera.zoom + height / 2,
  };
}

function nodeRadius(node) {
  const meta = KIND_META[node.kind];
  return meta ? meta.radius : 21;
}

function findNodeAt(worldX, worldY) {
  for (let i = state.nodes.length - 1; i >= 0; i -= 1) {
    const node = state.nodes[i];
    const r = nodeRadius(node) + 6;
    const dx = worldX - node.x;
    const dy = worldY - node.y;
    if (dx * dx + dy * dy <= r * r) {
      return node;
    }
  }
  return null;
}

function selectNode(nodeId) {
  state.selectedId = nodeId;
  if (!nodeId || !state.nodeById.has(nodeId)) {
    el.inspector.hidden = true;
    requestDraw();
    return;
  }
  renderInspector(state.nodeById.get(nodeId));
  el.inspector.hidden = false;
  requestDraw();
}

function renderInspector(node) {
  el.insKind.textContent = node.kind || "node";
  el.insLabel.textContent = node.label || node.id;
  el.insSubtitle.textContent = node.subtitle || "";
  el.insSubtitle.hidden = !node.subtitle;
  el.insId.textContent = node.id;
  el.insStatus.textContent = node.status || "idle";

  el.insMeta.replaceChildren();
  const metaEntries = node.meta && typeof node.meta === "object" ? Object.entries(node.meta) : [];
  if (metaEntries.length === 0) {
    const empty = document.createElement("div");
    empty.className = "meta-row";
    const dt = document.createElement("dt");
    dt.textContent = "Details";
    const dd = document.createElement("dd");
    dd.textContent = "None";
    empty.append(dt, dd);
    el.insMeta.appendChild(empty);
  } else {
    for (const [key, val] of metaEntries) {
      const row = document.createElement("div");
      row.className = "meta-row";
      const dt = document.createElement("dt");
      dt.textContent = String(key);
      const dd = document.createElement("dd");
      dd.textContent = typeof val === "string" ? val : JSON.stringify(val);
      row.append(dt, dd);
      el.insMeta.appendChild(row);
    }
  }

  el.insConnections.replaceChildren();
  const related = state.edges.filter((edge) => edge.source === node.id || edge.target === node.id);
  if (related.length === 0) {
    const item = document.createElement("li");
    item.className = "conn-item";
    item.textContent = "No connected nodes";
    el.insConnections.appendChild(item);
  } else {
    for (const edge of related) {
      const outgoing = edge.source === node.id;
      const peerId = outgoing ? edge.target : edge.source;
      const peer = state.nodeById.get(peerId);
      const peerName = peer ? peer.label : peerId;
      const arrow = outgoing ? "→" : "←";
      const relLabel = edge.label || edge.kind || "link";

      const item = document.createElement("li");
      item.className = "conn-item";
      item.textContent = `${arrow} ${peerName} (${relLabel})`;
      el.insConnections.appendChild(item);
    }
  }
}

function draw(nowMs = 0) {
  const rect = el.canvas.getBoundingClientRect();
  if (rect.width === 0 || rect.height === 0) {
    return;
  }

  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  const targetW = Math.round(rect.width * dpr);
  const targetH = Math.round(rect.height * dpr);
  if (el.canvas.width !== targetW || el.canvas.height !== targetH) {
    el.canvas.width = targetW;
    el.canvas.height = targetH;
  }

  const ctx = el.canvas.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, rect.width, rect.height);

  const starColor = cssColor("--star-color", "rgba(255,255,255,0.4)");
  const edgeColor = cssColor("--edge-color", "rgba(148,163,198,0.35)");
  const edgeActive = cssColor("--edge-active", "#7aa2ff");
  const nodeBg = cssColor("--node-bg", "#151e37");
  const textColor = cssColor("--text", "#eef2ff");
  const mutedColor = cssColor("--text-muted", "#9aa7c7");
  const focusRing = cssColor("--focus-ring", "#93c5fd");

  const t = state.calm ? 0 : nowMs * 0.0012;
  ctx.save();
  for (const star of state.stars) {
    const twinkle = state.calm ? 0.65 : 0.4 + 0.4 * Math.sin(t + star.phase);
    ctx.globalAlpha = twinkle;
    ctx.fillStyle = starColor;
    ctx.beginPath();
    ctx.arc(star.nx * rect.width, star.ny * rect.height, star.r, 0, Math.PI * 2);
    ctx.fill();
  }
  ctx.restore();

  for (const edge of state.edges) {
    const src = state.nodeById.get(edge.source);
    const dst = state.nodeById.get(edge.target);
    if (!src || !dst) {
      continue;
    }
    const p1 = worldToScreen(src.x, src.y, rect.width, rect.height);
    const p2 = worldToScreen(dst.x, dst.y, rect.width, rect.height);
    const isHighlighted =
      state.selectedId && (edge.source === state.selectedId || edge.target === state.selectedId);

    const mx = (p1.x + p2.x) / 2;
    const my = (p1.y + p2.y) / 2;
    const dx = p2.x - p1.x;
    const dy = p2.y - p1.y;
    const cx = mx - dy * 0.08;
    const cy = my + dx * 0.08;

    ctx.save();
    ctx.strokeStyle = isHighlighted ? edgeActive : edgeColor;
    ctx.lineWidth = isHighlighted ? 2.2 : 1.3;
    ctx.beginPath();
    ctx.moveTo(p1.x, p1.y);
    ctx.quadraticCurveTo(cx, cy, p2.x, p2.y);
    ctx.stroke();

    if (edge.label && state.camera.zoom >= 0.72) {
      ctx.font = "11px -apple-system, BlinkMacSystemFont, sans-serif";
      ctx.fillStyle = isHighlighted ? textColor : mutedColor;
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText(edge.label, cx, cy);
    }
    ctx.restore();
  }

  for (const node of state.nodes) {
    const pos = worldToScreen(node.x, node.y, rect.width, rect.height);
    const r = nodeRadius(node) * Math.max(0.75, Math.min(1.2, state.camera.zoom));
    const kindInfo = KIND_META[node.kind] || { glyph: "●", cssVar: "--accent" };
    const ringColor = cssColor(kindInfo.cssVar, "#7aa2ff");
    const isSelected = node.id === state.selectedId;
    const isHovered = node.id === state.hoveredId;

    ctx.save();
    if (isSelected || isHovered) {
      ctx.beginPath();
      ctx.arc(pos.x, pos.y, r + 6, 0, Math.PI * 2);
      ctx.strokeStyle = isSelected ? focusRing : ringColor;
      ctx.lineWidth = isSelected ? 2.4 : 1.4;
      ctx.globalAlpha = isSelected ? 0.95 : 0.55;
      ctx.stroke();
      ctx.globalAlpha = 1;
    }

    ctx.beginPath();
    ctx.arc(pos.x, pos.y, r, 0, Math.PI * 2);
    ctx.fillStyle = nodeBg;
    ctx.fill();
    ctx.lineWidth = 2.2;
    ctx.strokeStyle = ringColor;
    ctx.stroke();

    ctx.fillStyle = ringColor;
    ctx.font = `${Math.round(r * 0.78)}px -apple-system, BlinkMacSystemFont, sans-serif`;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(kindInfo.glyph, pos.x, pos.y + 0.5);

    ctx.fillStyle = textColor;
    ctx.font = "600 13px -apple-system, BlinkMacSystemFont, sans-serif";
    ctx.textBaseline = "top";
    ctx.fillText(node.label || node.id, pos.x, pos.y + r + 8);

    if (node.subtitle && state.camera.zoom >= 0.65) {
      ctx.fillStyle = mutedColor;
      ctx.font = "11px -apple-system, BlinkMacSystemFont, sans-serif";
      ctx.fillText(node.subtitle, pos.x, pos.y + r + 25);
    }
    ctx.restore();
  }
}

function requestDraw() {
  if (state.calm) {
    draw(0);
  }
}

function scheduleLoop() {
  if (state.rafId !== null) {
    cancelAnimationFrame(state.rafId);
    state.rafId = null;
  }
  if (state.calm) {
    draw(0);
    return;
  }
  const tick = (now) => {
    draw(now);
    state.rafId = requestAnimationFrame(tick);
  };
  state.rafId = requestAnimationFrame(tick);
}

/* ---------- Guided Onboarding Wizard ---------- */

function cloneJson(value) {
  return JSON.parse(JSON.stringify(value));
}

function slugDraftId(name, idx) {
  const clean = String(name || "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "");
  return clean || `role-${idx + 1}`;
}

function defaultDraftFromMeta(meta) {
  const presets = (meta && meta.presets) || {};
  const pillarTemplates = (meta && meta.pillar_templates) || {};
  const current = (meta && meta.current) || {};
  const curUni = current.universe || {};
  const curHier = current.hierarchy || {};
  const curPrefs = current.preferences || {};

  const themeKey = curHier.theme && presets[curHier.theme] ? curHier.theme : curHier.lead ? "custom" : "studio";
  const basePreset = presets[themeKey] || presets.studio || {
    lead: { title: "Founder", subtitle: "Vision & Decisions" },
    roles: [],
    relations: [],
  };

  const rolesSource = Array.isArray(curHier.roles) && curHier.roles.length ? curHier.roles : basePreset.roles || [];
  const pillarsSource =
    Array.isArray(curUni.pillars) && curUni.pillars.length
      ? curUni.pillars
      : pillarTemplates.product || [];

  const rootVal = curUni.root || ".";
  const defaultVault = curUni.vault || (rootVal === "." ? "./vault" : `${rootVal.replace(/\/+$/, "")}/vault`);

  return {
    universe: {
      name: curUni.name && curUni.name !== "Starter Universe" ? curUni.name : "My Universe",
      mission:
        curUni.mission || "Coordinate humans, AI agents, and shared knowledge in one calm workspace.",
      root: rootVal,
      vault: defaultVault,
      create_vault: true,
      pillar_preset: "product",
      pillars: cloneJson(pillarsSource),
    },
    hierarchy: {
      theme: themeKey,
      lead: cloneJson(curHier.lead || basePreset.lead || { title: "Founder", subtitle: "Vision & Decisions" }),
      roles: cloneJson(rolesSource),
      relations: cloneJson(curHier.relations || basePreset.relations || []),
      preset_untouched: !(Array.isArray(curHier.roles) && curHier.roles.length),
    },
    preferences: {
      theme: curPrefs.theme === "day" ? "day" : state.theme,
      calm: typeof curPrefs.calm === "boolean" ? curPrefs.calm : state.calm,
    },
  };
}

function makeLabeledField(labelText, controlEl, hintText = "", fullWidth = false) {
  const wrap = document.createElement("label");
  wrap.className = fullWidth ? "field full" : "field";
  const label = document.createElement("span");
  label.className = "field-label";
  label.textContent = labelText;
  wrap.append(label, controlEl);
  if (hintText) {
    const hint = document.createElement("span");
    hint.className = "field-hint";
    hint.textContent = hintText;
    wrap.appendChild(hint);
  }
  return wrap;
}

function setWizardError(message) {
  if (!message) {
    el.wizardError.hidden = true;
    el.wizardError.textContent = "";
    return;
  }
  el.wizardError.textContent = message;
  el.wizardError.hidden = false;
}

function renderWizardStep() {
  const step = state.wizard.step;
  const draft = state.wizard.draft;
  const meta = state.onboardingMeta || {};

  const titles = [
    "Name your Universe & mission",
    "Attach your Obsidian Vault",
    "Design your hierarchy",
    "Review & launch",
  ];
  el.wizardStepLabel.textContent = `Step ${step + 1} of 4`;
  el.wizardTitle.textContent = titles[step] || "Setup";

  for (const btn of el.wizardSteps.querySelectorAll(".step-pill")) {
    const idx = Number(btn.getAttribute("data-step"));
    if (idx === step) {
      btn.setAttribute("aria-current", "step");
    } else {
      btn.removeAttribute("aria-current");
    }
  }

  el.btnWizardBack.disabled = step === 0 || state.wizard.submitting;
  el.btnWizardNext.disabled = state.wizard.submitting;
  el.btnWizardNext.textContent =
    step === 3 ? (state.wizard.submitting ? "Creating..." : "Create Universe & Vault") : "Next";

  setWizardError("");
  el.wizardBody.replaceChildren();

  if (step === 0) {
    renderStepUniverse(draft, meta);
  } else if (step === 1) {
    renderStepVault(draft);
  } else if (step === 2) {
    renderStepHierarchy(draft, meta);
  } else {
    renderStepReview(draft, meta);
  }
}

function renderStepUniverse(draft, meta) {
  const intro = document.createElement("p");
  intro.className = "wizard-intro";
  intro.textContent =
    "Give this workspace a clear name, a concise mission, and guiding pillars so every agent understands what good work looks like.";
  el.wizardBody.appendChild(intro);

  const grid = document.createElement("div");
  grid.className = "form-grid";

  const nameInput = document.createElement("input");
  nameInput.className = "input";
  nameInput.type = "text";
  nameInput.value = draft.universe.name;
  nameInput.placeholder = "e.g. Studio Workbench";
  nameInput.addEventListener("input", () => {
    draft.universe.name = nameInput.value;
  });

  const rootInput = document.createElement("input");
  rootInput.className = "input";
  rootInput.type = "text";
  rootInput.value = draft.universe.root;
  rootInput.placeholder = ".";
  rootInput.addEventListener("input", () => {
    draft.universe.root = rootInput.value;
    if (!state.wizard.vaultEdited) {
      const cleanRoot = rootInput.value.trim() || ".";
      draft.universe.vault = cleanRoot === "." ? "./vault" : `${cleanRoot.replace(/\/+$/, "")}/vault`;
    }
  });

  const missionInput = document.createElement("textarea");
  missionInput.className = "textarea";
  missionInput.value = draft.universe.mission;
  missionInput.addEventListener("input", () => {
    draft.universe.mission = missionInput.value;
  });

  grid.append(
    makeLabeledField("Universe name", nameInput),
    makeLabeledField("Project workspace path", rootInput, "Relative to this harness or an absolute path"),
    makeLabeledField("Mission", missionInput, "One or two calm sentences describing the outcome", true)
  );
  el.wizardBody.appendChild(grid);

  const bar = document.createElement("div");
  bar.className = "section-bar";
  const h = document.createElement("h2");
  h.className = "section-title";
  h.textContent = "Guiding pillars";

  const presetWrap = document.createElement("div");
  presetWrap.className = "controls-group";
  const presetSelect = document.createElement("select");
  presetSelect.className = "select";
  const templates = meta.pillar_templates || {};
  for (const key of Object.keys(templates)) {
    const opt = document.createElement("option");
    opt.value = key;
    opt.textContent = `Template: ${key}`;
    opt.selected = draft.universe.pillar_preset === key;
    presetSelect.appendChild(opt);
  }
  presetSelect.addEventListener("change", () => {
    const chosen = presetSelect.value;
    draft.universe.pillar_preset = chosen;
    draft.universe.pillars = cloneJson(templates[chosen] || []);
    renderWizardStep();
  });

  const addPillarBtn = document.createElement("button");
  addPillarBtn.type = "button";
  addPillarBtn.className = "ctrl-btn";
  addPillarBtn.textContent = "+ Add pillar";
  addPillarBtn.addEventListener("click", () => {
    const nextIdx = draft.universe.pillars.length + 1;
    draft.universe.pillars.push({ code: `P${nextIdx}`, name: "", description: "" });
    renderWizardStep();
  });

  presetWrap.append(presetSelect, addPillarBtn);
  bar.append(h, presetWrap);
  el.wizardBody.appendChild(bar);

  const list = document.createElement("div");
  list.className = "pillar-list";
  draft.universe.pillars.forEach((pillar, idx) => {
    const row = document.createElement("div");
    row.className = "pillar-row";

    const codeIn = document.createElement("input");
    codeIn.className = "input";
    codeIn.value = pillar.code || "";
    codeIn.placeholder = "P1";
    codeIn.addEventListener("input", () => {
      pillar.code = codeIn.value;
    });

    const nameIn = document.createElement("input");
    nameIn.className = "input";
    nameIn.value = pillar.name || "";
    nameIn.placeholder = "Pillar name";
    nameIn.addEventListener("input", () => {
      pillar.name = nameIn.value;
    });

    const descIn = document.createElement("input");
    descIn.className = "input";
    descIn.value = pillar.description || "";
    descIn.placeholder = "What it asks of every task";
    descIn.addEventListener("input", () => {
      pillar.description = descIn.value;
    });

    const rmBtn = document.createElement("button");
    rmBtn.type = "button";
    rmBtn.className = "icon-btn";
    rmBtn.textContent = "✕";
    rmBtn.setAttribute("aria-label", "Remove pillar");
    rmBtn.addEventListener("click", () => {
      draft.universe.pillars.splice(idx, 1);
      renderWizardStep();
    });

    row.append(codeIn, nameIn, descIn, rmBtn);
    list.appendChild(row);
  });
  el.wizardBody.appendChild(list);
}

function renderStepVault(draft) {
  const intro = document.createElement("p");
  intro.className = "wizard-intro";
  intro.textContent =
    "An Obsidian vault gives humans and every AI agent one shared Markdown memory. Existing notes are never overwritten (except HIERARCHY.md when you update your roles).";
  el.wizardBody.appendChild(intro);

  const checkLabel = document.createElement("label");
  checkLabel.className = "checkbox-row";
  const checkbox = document.createElement("input");
  checkbox.type = "checkbox";
  checkbox.checked = Boolean(draft.universe.create_vault);
  checkbox.addEventListener("change", () => {
    draft.universe.create_vault = checkbox.checked;
    renderWizardStep();
  });
  const checkText = document.createElement("span");
  checkText.textContent = "Create or attach an Obsidian Vault (recommended)";
  checkLabel.append(checkbox, checkText);
  el.wizardBody.appendChild(checkLabel);

  const vaultInput = document.createElement("input");
  vaultInput.className = "input";
  vaultInput.type = "text";
  vaultInput.value = draft.universe.vault;
  vaultInput.disabled = !draft.universe.create_vault;
  vaultInput.addEventListener("input", () => {
    state.wizard.vaultEdited = true;
    draft.universe.vault = vaultInput.value;
  });
  el.wizardBody.appendChild(
    makeLabeledField(
      "Obsidian vault folder",
      vaultInput,
      "Open this folder in Obsidian via 'Open folder as vault'. Relative paths resolve beside universe.config.json.",
      true
    )
  );

  const previewTitle = document.createElement("h2");
  previewTitle.className = "section-title";
  previewTitle.textContent = "Included vault structure";
  el.wizardBody.appendChild(previewTitle);

  const ul = document.createElement("ul");
  ul.className = "vault-preview-list";
  for (const [fname, desc] of VAULT_PREVIEW_ITEMS) {
    const li = document.createElement("li");
    li.className = "vault-preview-item";
    const strong = document.createElement("strong");
    strong.textContent = fname;
    const span = document.createElement("span");
    span.textContent = desc;
    li.append(strong, span);
    ul.appendChild(li);
  }
  el.wizardBody.appendChild(ul);
}

function renderStepHierarchy(draft, meta) {
  const intro = document.createElement("p");
  intro.className = "wizard-intro";
  intro.textContent =
    "Choose any structure or metaphor that fits your work — Star-Trek is optional. Rename your Lead role and customize agents freely.";
  el.wizardBody.appendChild(intro);

  const presets = meta.presets || {};
  const presetGrid = document.createElement("div");
  presetGrid.className = "preset-grid";

  const presetEntries = [
    ...Object.entries(presets),
    ["custom", { label: "Custom / Blank", description: "Start from your own roles and titles." }],
  ];

  for (const [key, info] of presetEntries) {
    const card = document.createElement("button");
    card.type = "button";
    card.className = "preset-card";
    card.setAttribute("aria-pressed", String(draft.hierarchy.theme === key));
    const nameEl = document.createElement("span");
    nameEl.className = "preset-name";
    nameEl.textContent = info.label || key;
    const descEl = document.createElement("span");
    descEl.className = "preset-desc";
    descEl.textContent = info.description || "";
    card.append(nameEl, descEl);

    card.addEventListener("click", () => {
      draft.hierarchy.theme = key;
      if (key === "custom") {
        draft.hierarchy.preset_untouched = false;
        if (!draft.hierarchy.roles.length) {
          draft.hierarchy.roles = [
            {
              id: "assistant",
              name: "Assistant",
              code: "AST",
              tier: "coordinator",
              vendor: "claude",
              responsibility: "Planning and coordination",
              reports_to: "lead",
            },
          ];
        }
      } else if (presets[key]) {
        draft.hierarchy.lead = cloneJson(presets[key].lead);
        draft.hierarchy.roles = cloneJson(presets[key].roles);
        draft.hierarchy.relations = cloneJson(presets[key].relations || []);
        draft.hierarchy.preset_untouched = true;
      }
      renderWizardStep();
    });
    presetGrid.appendChild(card);
  }
  el.wizardBody.appendChild(presetGrid);

  const leadGrid = document.createElement("div");
  leadGrid.className = "form-grid";

  const leadTitleIn = document.createElement("input");
  leadTitleIn.className = "input";
  leadTitleIn.value = draft.hierarchy.lead.title || "";
  leadTitleIn.placeholder = "e.g. Founder, Principal Investigator, Conductor";
  leadTitleIn.addEventListener("input", () => {
    draft.hierarchy.lead.title = leadTitleIn.value;
  });

  const leadSubIn = document.createElement("input");
  leadSubIn.className = "input";
  leadSubIn.value = draft.hierarchy.lead.subtitle || "";
  leadSubIn.placeholder = "Vision & Decisions";
  leadSubIn.addEventListener("input", () => {
    draft.hierarchy.lead.subtitle = leadSubIn.value;
  });

  leadGrid.append(
    makeLabeledField("Your (human lead) title", leadTitleIn),
    makeLabeledField("Lead focus subtitle", leadSubIn)
  );
  el.wizardBody.appendChild(leadGrid);

  const rolesBar = document.createElement("div");
  rolesBar.className = "section-bar";
  const rolesTitle = document.createElement("h2");
  rolesTitle.className = "section-title";
  rolesTitle.textContent = `Roles (${draft.hierarchy.roles.length})`;

  const addRoleBtn = document.createElement("button");
  addRoleBtn.type = "button";
  addRoleBtn.className = "ctrl-btn";
  addRoleBtn.textContent = "+ Add role";
  addRoleBtn.addEventListener("click", () => {
    const idx = draft.hierarchy.roles.length;
    draft.hierarchy.preset_untouched = false;
    draft.hierarchy.roles.push({
      id: `role-${idx + 1}`,
      name: `Specialist ${idx + 1}`,
      code: `R${idx + 1}`,
      tier: "specialist",
      vendor: "claude",
      responsibility: "",
      reports_to: "lead",
    });
    renderWizardStep();
  });
  rolesBar.append(rolesTitle, addRoleBtn);
  el.wizardBody.appendChild(rolesBar);

  const tiers = meta.tiers || ["coordinator", "specialist", "advisor"];
  const vendors = meta.vendors || ["claude", "codex", "gemini", "local", "custom"];

  const roleList = document.createElement("div");
  roleList.className = "role-list";
  draft.hierarchy.roles.forEach((role, idx) => {
    const card = document.createElement("div");
    card.className = "role-card";

    const topRow = document.createElement("div");
    topRow.className = "role-card-grid";

    const nameIn = document.createElement("input");
    nameIn.className = "input";
    nameIn.value = role.name || "";
    nameIn.placeholder = "Role title";
    nameIn.addEventListener("input", () => {
      draft.hierarchy.preset_untouched = false;
      role.name = nameIn.value;
      if (!role._idLocked) {
        role.id = slugDraftId(nameIn.value, idx);
      }
    });

    const codeIn = document.createElement("input");
    codeIn.className = "input";
    codeIn.value = role.code || "";
    codeIn.placeholder = "CODE";
    codeIn.maxLength = 6;
    codeIn.addEventListener("input", () => {
      draft.hierarchy.preset_untouched = false;
      role.code = codeIn.value.toUpperCase();
    });

    const tierSel = document.createElement("select");
    tierSel.className = "select";
    for (const t of tiers) {
      const opt = document.createElement("option");
      opt.value = t;
      opt.textContent = t;
      opt.selected = role.tier === t;
      tierSel.appendChild(opt);
    }
    tierSel.addEventListener("change", () => {
      draft.hierarchy.preset_untouched = false;
      role.tier = tierSel.value;
    });

    const vendorSel = document.createElement("select");
    vendorSel.className = "select";
    for (const v of vendors) {
      const opt = document.createElement("option");
      opt.value = v;
      opt.textContent = v;
      opt.selected = (role.vendor || "custom") === v;
      vendorSel.appendChild(opt);
    }
    vendorSel.addEventListener("change", () => {
      draft.hierarchy.preset_untouched = false;
      role.vendor = vendorSel.value;
    });

    const rmBtn = document.createElement("button");
    rmBtn.type = "button";
    rmBtn.className = "icon-btn";
    rmBtn.textContent = "✕";
    rmBtn.setAttribute("aria-label", "Remove role");
    rmBtn.addEventListener("click", () => {
      draft.hierarchy.preset_untouched = false;
      draft.hierarchy.roles.splice(idx, 1);
      renderWizardStep();
    });

    topRow.append(nameIn, codeIn, tierSel, vendorSel, rmBtn);

    const subRow = document.createElement("div");
    subRow.className = "role-card-sub";

    const respIn = document.createElement("input");
    respIn.className = "input";
    respIn.value = role.responsibility || "";
    respIn.placeholder = "Responsibility (e.g. Implementation & tests)";
    respIn.addEventListener("input", () => {
      draft.hierarchy.preset_untouched = false;
      role.responsibility = respIn.value;
    });

    const repSel = document.createElement("select");
    repSel.className = "select";
    const leadOpt = document.createElement("option");
    leadOpt.value = "lead";
    leadOpt.textContent = `Reports to: ${draft.hierarchy.lead.title || "Lead"}`;
    leadOpt.selected = (role.reports_to || "lead") === "lead";
    repSel.appendChild(leadOpt);
    for (const peer of draft.hierarchy.roles) {
      if (peer === role) {
        continue;
      }
      const opt = document.createElement("option");
      opt.value = peer.id;
      opt.textContent = `Reports to: ${peer.name || peer.id}`;
      opt.selected = role.reports_to === peer.id;
      repSel.appendChild(opt);
    }
    repSel.addEventListener("change", () => {
      draft.hierarchy.preset_untouched = false;
      role.reports_to = repSel.value;
    });

    subRow.append(respIn, repSel);
    card.append(topRow, subRow);
    roleList.appendChild(card);
  });
  el.wizardBody.appendChild(roleList);
}

function renderStepReview(draft, meta) {
  const intro = document.createElement("p");
  intro.className = "wizard-intro";
  intro.textContent =
    "Review your Universe setup below. Everything writes cleanly to universe.config.json, .universe-data/hierarchy.json, and your Obsidian vault.";
  el.wizardBody.appendChild(intro);

  const summaryGrid = document.createElement("div");
  summaryGrid.className = "summary-grid";

  const makeCard = (title, bodyText) => {
    const card = document.createElement("div");
    card.className = "summary-card";
    const h = document.createElement("h3");
    h.textContent = title;
    const p = document.createElement("p");
    p.textContent = bodyText;
    card.append(h, p);
    return card;
  };

  summaryGrid.append(
    makeCard(
      `Universe: ${draft.universe.name || "My Universe"}`,
      `${draft.universe.mission} · Workspace: ${draft.universe.root} · Pillars: ${draft.universe.pillars.length}`
    ),
    makeCard(
      "Obsidian Vault",
      draft.universe.create_vault
        ? `Will provision/attach vault at ${draft.universe.vault} (non-destructive; preserves existing notes).`
        : "Skipped for now (can be enabled anytime via Setup)."
    ),
    makeCard(
      `Hierarchy (${draft.hierarchy.theme})`,
      `Lead: ${draft.hierarchy.lead.title} · Roles: ${
        draft.hierarchy.roles.map((r) => `${r.name} (${r.code})`).join(", ") || "none"
      }`
    )
  );
  el.wizardBody.appendChild(summaryGrid);

  const promptWrap = document.createElement("div");
  promptWrap.className = "prompt-box";
  const bar = document.createElement("div");
  bar.className = "section-bar";
  const title = document.createElement("h2");
  title.className = "section-title";
  title.textContent = "Prefer configuring through an AI agent?";
  const copyBtn = document.createElement("button");
  copyBtn.type = "button";
  copyBtn.className = "ctrl-btn";
  copyBtn.textContent = "Copy prompt";
  const promptText =
    (meta && meta.agent_prompt) ||
    "Read ONBOARDING.md and guide me step by step through setting up Universe Harness.";
  copyBtn.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(promptText);
      copyBtn.textContent = "Copied";
      window.setTimeout(() => {
        copyBtn.textContent = "Copy prompt";
      }, 1800);
    } catch {
      showToast("Copy failed — select the prompt text manually.");
    }
  });
  bar.append(title, copyBtn);

  const pre = document.createElement("pre");
  pre.className = "prompt-code";
  pre.textContent = promptText;

  promptWrap.append(bar, pre);
  el.wizardBody.appendChild(promptWrap);
}

function openWizard(step = 0) {
  state.wizard.draft = defaultDraftFromMeta(state.onboardingMeta);
  state.wizard.step = step;
  state.wizard.vaultEdited = false;
  state.wizard.submitting = false;
  state.wizard.open = true;
  el.wizardBackdrop.hidden = false;
  renderWizardStep();
}

function closeWizard(rememberSkip = false) {
  state.wizard.open = false;
  el.wizardBackdrop.hidden = true;
  if (rememberSkip) {
    try {
      sessionStorage.setItem(SESSION_SKIP_WIZARD, "true");
    } catch {
      // Ignore storage errors.
    }
  }
}

async function submitOnboarding() {
  if (!state.writeToken) {
    setWizardError("Missing security token. Reload the page and try again.");
    return;
  }
  const draft = state.wizard.draft;
  state.wizard.submitting = true;
  renderWizardStep();

  const hierarchyPayload = {
    theme: draft.hierarchy.theme,
    lead: draft.hierarchy.lead,
    roles: draft.hierarchy.roles.map((r) => ({
      id: r.id,
      name: r.name,
      code: r.code,
      tier: r.tier,
      vendor: r.vendor,
      responsibility: r.responsibility,
      reports_to: r.reports_to,
    })),
  };
  if (draft.hierarchy.preset_untouched && Array.isArray(draft.hierarchy.relations) && draft.hierarchy.relations.length) {
    hierarchyPayload.relations = draft.hierarchy.relations;
  }

  const body = {
    universe: {
      name: draft.universe.name,
      mission: draft.universe.mission,
      root: draft.universe.root,
      vault: draft.universe.vault,
      create_vault: draft.universe.create_vault,
      pillars: draft.universe.pillars,
    },
    hierarchy: hierarchyPayload,
    preferences: {
      theme: state.theme,
      calm: state.calm,
    },
  };

  try {
    const res = await fetch("/api/onboarding/complete", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-Universe-Token": state.writeToken,
      },
      body: JSON.stringify(body),
    });
    const data = await res.json();
    if (!res.ok || !data.ok) {
      throw new Error((data && data.error) || `Setup failed (${res.status})`);
    }
    if (data.snapshot) {
      applySnapshot(data.snapshot);
      fitCamera();
    }
    await fetchOnboardingState(false);
    closeWizard(false);
    const vaultMsg =
      data.result && data.result.vault
        ? ` · Obsidian vault ready (${data.result.vault.created.length} created)`
        : "";
    showToast(`Universe "${body.universe.name}" configured${vaultMsg}`);
  } catch (err) {
    state.wizard.submitting = false;
    renderWizardStep();
    setWizardError(err instanceof Error ? err.message : "Could not save onboarding setup.");
  }
}

async function fetchOnboardingState(autoOpen = true) {
  try {
    const res = await fetch("/api/onboarding/state", { cache: "no-store" });
    if (!res.ok) {
      return;
    }
    const data = await res.json();
    state.onboardingMeta = data;
    if (autoOpen && !data.completed) {
      let skipped = false;
      try {
        skipped = sessionStorage.getItem(SESSION_SKIP_WIZARD) === "true";
      } catch {
        skipped = false;
      }
      if (!skipped) {
        openWizard(0);
      }
    }
  } catch {
    // Non-fatal if offline.
  }
}

async function fetchInitialSnapshot() {
  try {
    const res = await fetch("/api/snapshot", { cache: "no-store" });
    if (!res.ok) {
      return;
    }
    const data = await res.json();
    applySnapshot(data);
    fitCamera();
  } catch {
    setSseState("reconnecting", "Offline");
  }
}

function connectEvents() {
  if (state.sse) {
    state.sse.close();
  }
  const es = new EventSource("/events");
  state.sse = es;

  es.addEventListener("open", () => {
    setSseState("live", "Live");
  });

  es.addEventListener("snapshot", (event) => {
    try {
      const payload = JSON.parse(event.data);
      const firstLoad = !state.snapshot;
      applySnapshot(payload);
      if (firstLoad) {
        fitCamera();
      }
      setSseState("live", "Live");
    } catch {
      // Ignore malformed SSE frame.
    }
  });

  es.addEventListener("error", () => {
    setSseState("reconnecting", "Reconnecting");
  });
}

function bindEvents() {
  el.btnSetup.addEventListener("click", () => {
    openWizard(0);
  });

  el.btnWizardClose.addEventListener("click", () => {
    closeWizard(true);
  });

  el.btnWizardSkip.addEventListener("click", () => {
    closeWizard(true);
  });

  el.btnWizardBack.addEventListener("click", () => {
    if (state.wizard.step > 0) {
      state.wizard.step -= 1;
      renderWizardStep();
    }
  });

  el.btnWizardNext.addEventListener("click", () => {
    if (state.wizard.step < 3) {
      state.wizard.step += 1;
      renderWizardStep();
    } else {
      submitOnboarding();
    }
  });

  for (const btn of el.wizardSteps.querySelectorAll(".step-pill")) {
    btn.addEventListener("click", () => {
      if (state.wizard.submitting) {
        return;
      }
      state.wizard.step = Number(btn.getAttribute("data-step")) || 0;
      renderWizardStep();
    });
  }

  el.btnTheme.addEventListener("click", () => {
    applyTheme(state.theme === "night" ? "day" : "night");
  });

  el.btnCalm.addEventListener("click", () => {
    applyCalm(!state.calm);
  });

  el.btnReset.addEventListener("click", () => {
    fitCamera();
  });

  el.btnCloseInspector.addEventListener("click", () => {
    selectNode(null);
  });

  el.canvas.addEventListener("pointerdown", (event) => {
    el.canvas.setPointerCapture(event.pointerId);
    state.drag = {
      active: true,
      moved: false,
      startX: event.clientX,
      startY: event.clientY,
      camX: state.camera.x,
      camY: state.camera.y,
    };
    el.canvas.classList.add("dragging");
  });

  el.canvas.addEventListener("pointermove", (event) => {
    if (state.drag.active) {
      const dx = event.clientX - state.drag.startX;
      const dy = event.clientY - state.drag.startY;
      if (Math.abs(dx) > 4 || Math.abs(dy) > 4) {
        state.drag.moved = true;
      }
      state.camera.x = state.drag.camX - dx / state.camera.zoom;
      state.camera.y = state.drag.camY - dy / state.camera.zoom;
      requestDraw();
      return;
    }

    const world = screenToWorld(event.clientX, event.clientY);
    const hovered = findNodeAt(world.x, world.y);
    const nextHover = hovered ? hovered.id : null;
    if (nextHover !== state.hoveredId) {
      state.hoveredId = nextHover;
      el.canvas.style.cursor = nextHover ? "pointer" : "grab";
      requestDraw();
    }
  });

  el.canvas.addEventListener("pointerup", (event) => {
    const wasMoved = state.drag.moved;
    state.drag.active = false;
    el.canvas.classList.remove("dragging");
    if (!wasMoved) {
      const world = screenToWorld(event.clientX, event.clientY);
      const hit = findNodeAt(world.x, world.y);
      selectNode(hit ? hit.id : null);
    }
  });

  el.canvas.addEventListener("pointercancel", () => {
    state.drag.active = false;
    el.canvas.classList.remove("dragging");
  });

  el.canvas.addEventListener(
    "wheel",
    (event) => {
      event.preventDefault();
      const before = screenToWorld(event.clientX, event.clientY);
      const factor = event.deltaY < 0 ? 1.1 : 0.9;
      const nextZoom = Math.max(0.35, Math.min(2.6, state.camera.zoom * factor));
      state.camera.zoom = nextZoom;
      const after = screenToWorld(event.clientX, event.clientY);
      state.camera.x += before.x - after.x;
      state.camera.y += before.y - after.y;
      requestDraw();
    },
    { passive: false }
  );

  el.canvas.addEventListener("dblclick", () => {
    fitCamera();
  });

  window.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      if (state.wizard.open && !state.wizard.submitting) {
        closeWizard(true);
      } else {
        selectNode(null);
      }
    } else if (event.key === "0" && !state.wizard.open) {
      const tag = document.activeElement ? document.activeElement.tagName : "";
      if (tag !== "INPUT" && tag !== "TEXTAREA" && tag !== "SELECT") {
        fitCamera();
      }
    }
  });

  window.addEventListener("resize", () => {
    requestDraw();
  });
}

function boot() {
  state.writeToken = readWriteToken();
  state.stars = buildStars();
  loadPreferences();
  bindEvents();
  scheduleLoop();
  fetchInitialSnapshot();
  fetchOnboardingState(true);
  connectEvents();
}

boot();
