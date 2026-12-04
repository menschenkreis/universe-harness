const STORAGE_THEME = "universe-harness.theme";
const STORAGE_CALM = "universe-harness.calm";

const KIND_META = {
  human: { glyph: "◈", cssVar: "--kind-human", radius: 28 },
  agent: { glyph: "✦", cssVar: "--kind-agent", radius: 23 },
  workspace: { glyph: "◫", cssVar: "--kind-workspace", radius: 22 },
  vault: { glyph: "❖", cssVar: "--kind-vault", radius: 22 },
  infra: { glyph: "⚙", cssVar: "--kind-infra", radius: 22 },
};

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
};

const el = {
  root: document.documentElement,
  canvas: document.getElementById("universe-canvas"),
  universeName: document.getElementById("universe-name"),
  sseStatus: document.getElementById("sse-status"),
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
};

function cssColor(varName, fallback) {
  const val = getComputedStyle(el.root).getPropertyValue(varName).trim();
  return val || fallback;
}

function buildStars(count = 90) {
  const stars = [];
  for (let i = 0; i < count; i += 1) {
    // Deterministic distribution avoids visual jumps on resize.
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

  // Starfield (static when Calm mode is enabled).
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

  // Edges.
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

  // Nodes.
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
      selectNode(null);
    } else if (event.key === "0") {
      fitCamera();
    }
  });

  window.addEventListener("resize", () => {
    requestDraw();
  });
}

function boot() {
  state.stars = buildStars();
  loadPreferences();
  bindEvents();
  scheduleLoop();
  fetchInitialSnapshot();
  connectEvents();
}

boot();
