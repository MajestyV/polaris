"""Self-contained zero-CDN interactive HTML viewer for POLARIS provenance graphs.

Renders a `polaris.graph/v1` IR into a single offline-capable HTML document
with:
- Hybrid SVG stage + HTML sidebar/inspector overlay (classic `<script>` for
  `file://` compatibility, zero external CDN or runtime libraries).
- Three-lane constrained layout + lane-clamped dragging and damped spring
  relaxation so sandbox nodes can never cross the Crimson Epistemic Firewall.
- Strict XSS safety: JSON island escapes `<`, `>`, `&`, U+2028, U+2029; all
  workspace strings are rendered via `textContent` / `createTextNode` only;
  external links allow only `https://` and `http://` with `noopener noreferrer`.
- Split CSP: `connect-src 'none'` on static exports (polling dormant) vs.
  `connect-src 'self'` on loopback `--serve` live preview (500 ms ETag hot-swap).
"""

from __future__ import annotations

import html
import json
from typing import Any

STATIC_CSP = (
    "default-src 'none'; "
    "script-src 'unsafe-inline'; "
    "style-src 'unsafe-inline'; "
    "img-src 'self' data:; "
    "connect-src 'none'"
)

LIVE_CSP = (
    "default-src 'none'; "
    "script-src 'unsafe-inline'; "
    "style-src 'unsafe-inline'; "
    "img-src 'self' data:; "
    "connect-src 'self'"
)


def serialize_json_island(payload: dict[str, Any]) -> str:
    """Serialize IR JSON safely for embedding inside `<script type='application/json'>`."""
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    return (
        raw.replace("&", "\\u0026")
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


_CSS = r"""
:root {
  --bg-page: #060B14;
  --bg-panel: #0B1322;
  --bg-card: #0F1A2D;
  --bg-elev: #13223A;
  --bg-stage: #070E1A;
  --border: #203149;
  --border-strong: #2E4668;
  --text-main: #EDF3FA;
  --text-sub: #9CB0C9;
  --text-muted: #6C809B;
  --accent: #56B4E9;
  --crimson: #E53935;
  --crimson-soft: rgba(229, 57, 53, 0.16);
  --emerald: #2BB673;
  --amber: #E5A032;
  --violet: #B784E6;
  --slate: #94A3B8;
  --grid-line: rgba(124, 154, 196, 0.08);
  --lane-sandbox: rgba(86, 180, 233, 0.035);
  --lane-firewall: rgba(229, 57, 53, 0.055);
  --lane-governed: rgba(43, 182, 115, 0.035);
  --shadow: 0 10px 30px rgba(0, 0, 0, 0.42);
  --font-sans: -apple-system, BlinkMacSystemFont, "Segoe UI", "Helvetica Neue", Arial, sans-serif;
  --font-mono: "SFMono-Regular", Consolas, "Liberation Mono", Menlo, ui-monospace, monospace;
}

body.theme-light {
  --bg-page: #F3F5F8;
  --bg-panel: #FFFFFF;
  --bg-card: #F8FAFC;
  --bg-elev: #EEF2F7;
  --bg-stage: #FAFBFD;
  --border: #D5DEE9;
  --border-strong: #A8B8CC;
  --text-main: #161A20;
  --text-sub: #3A4759;
  --text-muted: #607085;
  --accent: #0B6FA4;
  --crimson: #D32F2F;
  --crimson-soft: rgba(211, 47, 47, 0.12);
  --emerald: #1B8754;
  --amber: #B7720B;
  --violet: #7C44B8;
  --slate: #64748B;
  --grid-line: rgba(22, 26, 32, 0.06);
  --lane-sandbox: rgba(11, 111, 164, 0.04);
  --lane-firewall: rgba(211, 47, 47, 0.055);
  --lane-governed: rgba(27, 135, 84, 0.04);
  --shadow: 0 8px 24px rgba(15, 23, 42, 0.08);
}

* { box-sizing: border-box; }
html, body {
  margin: 0;
  padding: 0;
  width: 100%;
  height: 100%;
  overflow: hidden;
  background: var(--bg-page);
  color: var(--text-main);
  font-family: var(--font-sans);
  font-size: 13px;
  line-height: 1.45;
}

.app-shell {
  display: grid;
  grid-template-rows: 52px 1fr;
  height: 100vh;
  width: 100vw;
}

.topbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 0 14px;
  background: var(--bg-panel);
  border-bottom: 1px solid var(--border);
  z-index: 20;
}

.brand-wrap {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}

.brand-title {
  font-weight: 700;
  font-size: 14px;
  letter-spacing: 0.04em;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.brand-sub {
  font-family: var(--font-mono);
  font-size: 11px;
  color: var(--text-muted);
  white-space: nowrap;
}

.topbar-right {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: nowrap;
}

.stat-pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 3px 9px;
  border-radius: 999px;
  border: 1px solid var(--border);
  background: var(--bg-card);
  font-family: var(--font-mono);
  font-size: 11px;
  color: var(--text-sub);
  white-space: nowrap;
}

.live-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--slate);
  display: inline-block;
}
.live-pill.is-live .live-dot {
  background: var(--emerald);
  box-shadow: 0 0 8px var(--emerald);
}
.live-pill.is-stale {
  border-color: var(--amber);
  color: var(--amber);
}
.live-pill.is-stale .live-dot {
  background: var(--amber);
}
.live-pill.is-flash {
  border-color: var(--emerald);
  color: var(--emerald);
}

.btn {
  appearance: none;
  border: 1px solid var(--border);
  background: var(--bg-card);
  color: var(--text-main);
  padding: 5px 9px;
  border-radius: 6px;
  font-family: var(--font-sans);
  font-size: 12px;
  font-weight: 500;
  cursor: pointer;
  white-space: nowrap;
  transition: background 0.14s ease, border-color 0.14s ease;
}
.btn:hover { background: var(--bg-elev); border-color: var(--border-strong); }
.btn:focus-visible { outline: 2px solid var(--accent); outline-offset: 1px; }
.btn.is-active {
  border-color: var(--crimson);
  background: var(--crimson-soft);
  color: var(--text-main);
}
.btn.is-accent {
  border-color: var(--accent);
}

.main-grid {
  display: grid;
  grid-template-columns: 268px 1fr 356px;
  height: 100%;
  min-height: 0;
  overflow: hidden;
}
.main-grid.sidebar-collapsed {
  grid-template-columns: 0 1fr 356px;
}

.sidebar, .inspector {
  background: var(--bg-panel);
  overflow-y: auto;
  min-height: 0;
}
.sidebar {
  border-right: 1px solid var(--border);
  padding: 12px;
  display: flex;
  flex-direction: column;
  gap: 14px;
}
.main-grid.sidebar-collapsed .sidebar {
  padding: 0;
  border-right: none;
  overflow: hidden;
}

.inspector {
  border-left: 1px solid var(--border);
  padding: 14px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.panel-heading {
  font-family: var(--font-mono);
  font-size: 10.5px;
  font-weight: 700;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: var(--text-muted);
  margin: 0 0 6px 0;
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.search-box {
  width: 100%;
  padding: 7px 10px;
  border-radius: 6px;
  border: 1px solid var(--border);
  background: var(--bg-card);
  color: var(--text-main);
  font-size: 12.5px;
  font-family: var(--font-sans);
}
.search-box:focus { outline: 2px solid var(--accent); border-color: var(--accent); }

.search-meta {
  font-family: var(--font-mono);
  font-size: 11px;
  color: var(--text-muted);
  margin-top: 4px;
}

.audit-card {
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 9px 10px;
  background: var(--bg-card);
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.audit-card.is-on {
  border-color: var(--crimson);
  background: var(--crimson-soft);
}
.audit-toggle-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  cursor: pointer;
  font-weight: 600;
  font-size: 12px;
}
.audit-hint {
  font-size: 11.5px;
  color: var(--text-sub);
  margin: 0;
}

.comm-list {
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.comm-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 5px 7px;
  border-radius: 6px;
  cursor: pointer;
  user-select: none;
}
.comm-item:hover { background: var(--bg-card); }
.comm-left {
  display: flex;
  align-items: center;
  gap: 7px;
  min-width: 0;
}
.comm-swatch {
  width: 10px;
  height: 10px;
  border-radius: 50%;
  flex: 0 0 auto;
}
.comm-swatch.diamond { border-radius: 2px; transform: rotate(45deg); }
.comm-swatch.dashed {
  background: transparent !important;
  border: 2px dashed var(--slate);
}
.comm-swatch.square { border-radius: 2px; }
.comm-name {
  font-size: 12px;
  color: var(--text-main);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.comm-count {
  font-family: var(--font-mono);
  font-size: 11px;
  color: var(--text-muted);
}

.node-jump-list {
  display: flex;
  flex-direction: column;
  gap: 3px;
  max-height: 220px;
  overflow-y: auto;
}
.node-jump-btn {
  text-align: left;
  width: 100%;
  border: 1px solid transparent;
  background: transparent;
  color: var(--text-sub);
  padding: 5px 7px;
  border-radius: 5px;
  cursor: pointer;
  font-size: 12px;
  display: flex;
  align-items: center;
  gap: 6px;
}
.node-jump-btn:hover { background: var(--bg-card); color: var(--text-main); }
.node-jump-btn.is-selected {
  background: var(--bg-elev);
  border-color: var(--accent);
  color: var(--text-main);
}

.stage-wrap {
  position: relative;
  width: 100%;
  height: 100%;
  background: var(--bg-stage);
  overflow: hidden;
  user-select: none;
}

.stage-svg {
  width: 100%;
  height: 100%;
  display: block;
  cursor: grab;
}
.stage-svg.is-panning { cursor: grabbing; }

.stage-hud {
  position: absolute;
  left: 12px;
  bottom: 12px;
  display: flex;
  align-items: center;
  gap: 6px;
  background: var(--bg-panel);
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 5px 8px;
  box-shadow: var(--shadow);
  font-family: var(--font-mono);
  font-size: 11px;
  color: var(--text-sub);
}

.stale-banner {
  position: absolute;
  top: 10px;
  left: 50%;
  transform: translateX(-50%);
  background: #2C1E06;
  border: 1px solid var(--amber);
  color: #FDE68A;
  padding: 6px 12px;
  border-radius: 6px;
  font-family: var(--font-mono);
  font-size: 11.5px;
  z-index: 15;
  box-shadow: var(--shadow);
  display: none;
}
body.theme-light .stale-banner {
  background: #FFFBEB;
  color: #92400E;
}
.stale-banner.is-visible { display: block; }

.node-group { cursor: pointer; }
.node-group:focus { outline: none; }
.node-group.is-dimmed { opacity: 0.16; }
.edge-path {
  fill: none;
  transition: opacity 0.15s ease;
}
.edge-path.is-dimmed { opacity: 0.08; }
.edge-path.is-trace {
  stroke-dasharray: 7 5;
  animation: polaris-flow 1.3s linear infinite;
}
.edge-path.is-blocked {
  stroke-dasharray: 5 4;
}

@keyframes polaris-flow {
  from { stroke-dashoffset: 24; }
  to { stroke-dashoffset: 0; }
}
@media (prefers-reduced-motion: reduce) {
  .edge-path.is-trace { animation: none; }
}

.node-label {
  font-family: var(--font-sans);
  font-size: 11px;
  font-weight: 600;
  fill: var(--text-main);
  pointer-events: none;
}
.node-sublabel {
  font-family: var(--font-mono);
  font-size: 9.5px;
  fill: var(--text-muted);
  pointer-events: none;
}

/* Inspector */
.insp-header {
  border-bottom: 1px solid var(--border);
  padding-bottom: 10px;
}
.insp-title {
  margin: 0 0 4px 0;
  font-size: 15px;
  font-weight: 700;
  color: var(--text-main);
  word-break: break-word;
}
.insp-id {
  font-family: var(--font-mono);
  font-size: 11px;
  color: var(--text-muted);
}

.badge-row {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
  margin-top: 8px;
}
.badge {
  display: inline-flex;
  align-items: center;
  padding: 2px 7px;
  border-radius: 4px;
  font-family: var(--font-mono);
  font-size: 10.5px;
  font-weight: 600;
  border: 1px solid var(--border);
  background: var(--bg-card);
  color: var(--text-sub);
}
.badge.tone-extracted { border-color: var(--accent); color: var(--accent); }
.badge.tone-inferred { border-color: var(--amber); color: var(--amber); }
.badge.tone-ambiguous { border-color: var(--violet); color: var(--violet); }
.badge.tone-unknown { border-color: var(--slate); color: var(--slate); }
.badge.tone-pass { border-color: var(--emerald); color: var(--emerald); }
.badge.tone-danger { border-color: var(--crimson); color: var(--crimson); background: var(--crimson-soft); }
.badge.tone-warn { border-color: var(--amber); color: var(--amber); }
.badge.tone-governed { border-color: var(--border-strong); color: var(--text-main); }

.insp-chrome-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 6px;
  padding: 8px;
  border-radius: 6px;
  border: 1px solid var(--border);
  background: var(--bg-card);
  font-family: var(--font-mono);
  font-size: 11px;
}
.chrome-cell-k { color: var(--text-muted); display: block; font-size: 10px; }
.chrome-cell-v { color: var(--text-main); font-weight: 600; }

.insp-section {
  border: 1px solid var(--border);
  border-radius: 7px;
  padding: 9px 10px;
  background: var(--bg-card);
}
.insp-sec-title {
  font-family: var(--font-mono);
  font-size: 10.5px;
  font-weight: 700;
  letter-spacing: 0.06em;
  text-transform: uppercase;
  color: var(--text-muted);
  margin: 0 0 6px 0;
}
.insp-text {
  margin: 0;
  color: var(--text-main);
  white-space: pre-wrap;
  word-break: break-word;
}
.insp-code {
  margin: 0;
  padding: 7px 8px;
  border-radius: 5px;
  background: var(--bg-page);
  border: 1px solid var(--border);
  font-family: var(--font-mono);
  font-size: 11.5px;
  color: var(--text-main);
  overflow-x: auto;
  white-space: pre-wrap;
  word-break: break-word;
}
.insp-kv {
  display: grid;
  grid-template-columns: auto 1fr;
  gap: 4px 10px;
  font-size: 12px;
}
.insp-kv-k {
  font-family: var(--font-mono);
  font-size: 11px;
  color: var(--text-muted);
}
.insp-kv-v {
  color: var(--text-main);
  word-break: break-word;
}

.insp-table-wrap { overflow-x: auto; }
.insp-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 11.5px;
}
.insp-table th, .insp-table td {
  text-align: left;
  padding: 4px 6px;
  border-bottom: 1px solid var(--border);
  vertical-align: top;
  word-break: break-word;
}
.insp-table th {
  font-family: var(--font-mono);
  font-size: 10.5px;
  color: var(--text-muted);
}

.insp-status-item {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 5px 0;
  border-bottom: 1px solid var(--border);
}
.insp-status-item:last-child { border-bottom: none; }
.insp-status-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  font-family: var(--font-mono);
  font-size: 11px;
}
.insp-status-detail {
  font-size: 11.5px;
  color: var(--text-sub);
  word-break: break-word;
}

.insp-link {
  display: inline-block;
  color: var(--accent);
  text-decoration: none;
  font-family: var(--font-mono);
  font-size: 11.5px;
  word-break: break-all;
}
.insp-link:hover { text-decoration: underline; }

.neighbor-list {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
}
.neighbor-chip {
  border: 1px solid var(--border);
  background: var(--bg-panel);
  color: var(--text-main);
  border-radius: 5px;
  padding: 3px 7px;
  font-size: 11.5px;
  cursor: pointer;
}
.neighbor-chip:hover { border-color: var(--accent); background: var(--bg-elev); }
.neighbor-chip.is-blocked { border-color: var(--crimson); color: var(--crimson); }

.retracted-alert {
  padding: 8px 10px;
  border-radius: 6px;
  border: 1px solid var(--crimson);
  background: var(--crimson-soft);
  color: var(--crimson);
  font-weight: 700;
  font-size: 12px;
}

.kbd {
  display: inline-block;
  padding: 1px 4px;
  border-radius: 3px;
  border: 1px solid var(--border);
  background: var(--bg-card);
  font-family: var(--font-mono);
  font-size: 10px;
}

@media (max-width: 1040px) {
  .main-grid { grid-template-columns: 220px 1fr 300px; }
}
@media (max-width: 820px) {
  .main-grid { grid-template-columns: 1fr; grid-template-rows: 1fr 44%; }
  .sidebar { display: none; }
  .inspector { border-left: none; border-top: 1px solid var(--border); }
}
"""

_JS = r"""
(function () {
  "use strict";

  var COMM_META = {
    EXTRACTED: { label: "EXTRACTED (Source-Backed)", color: "#56B4E9", shape: "circle" },
    INFERRED:  { label: "INFERRED (Advisory)",       color: "#E5A032", shape: "circle" },
    AMBIGUOUS: { label: "AMBIGUOUS (Contested)",     color: "#B784E6", shape: "diamond" },
    UNKNOWN:   { label: "UNKNOWN (Open Gap)",        color: "#94A3B8", shape: "dashed" },
    KILLED:    { label: "KILLED (Rejected Q)",       color: "#64748B", shape: "dashed" },
    CITATION:  { label: "VERIFIED CITATION (DOI)",   color: "#38BDF8", shape: "circle" },
    OTDV:      { label: "OTDV / VERIFICATION GATE",  color: "#2BB673", shape: "square" },
    SPEC:      { label: "SPEC / CODE CONTRACT",      color: "#10B981", shape: "square" },
    GOVERNED:  { label: "GOVERNED DELIVERABLE",      color: "#EDF3FA", shape: "square" }
  };

  var SVG_NS = "http://www.w3.org/2000/svg";
  var dataEl = document.getElementById("polaris-graph-data");
  var IR = JSON.parse(dataEl.textContent || "{}");

  var state = {
    ir: IR,
    nodes: [],
    nodeById: Object.create(null),
    edges: [],
    selectedId: null,
    searchQuery: "",
    showBlocked: false,
    physicsOn: !window.matchMedia("(prefers-reduced-motion: reduce)").matches,
    theme: "dark",
    enabledCommunities: Object.create(null),
    view: { x: 0, y: 0, k: 1 },
    draggingNode: null,
    panning: false,
    panStart: { x: 0, y: 0, vx: 0, vy: 0 },
    simEnergy: 0,
    rafId: null,
    liveUpdates: 0,
    currentEtag: (IR.meta && IR.meta.workspace_hash) ? IR.meta.workspace_hash : ""
  };

  var elStage = document.getElementById("stage-svg");
  var elViewport = document.getElementById("viewport-g");
  var elLanesG = document.getElementById("lanes-g");
  var elEdgesG = document.getElementById("edges-g");
  var elNodesG = document.getElementById("nodes-g");
  var elCommList = document.getElementById("comm-list");
  var elJumpList = document.getElementById("node-jump-list");
  var elInspector = document.getElementById("inspector-body");
  var elSearch = document.getElementById("search-input");
  var elSearchMeta = document.getElementById("search-meta");
  var elBlockedToggle = document.getElementById("blocked-toggle");
  var elAuditCard = document.getElementById("audit-card");
  var elBlockedCount = document.getElementById("blocked-count-label");
  var elHudZoom = document.getElementById("hud-zoom");
  var elStatsNodes = document.getElementById("stat-nodes");
  var elStatsBlocked = document.getElementById("stat-blocked");
  var elLivePill = document.getElementById("live-pill");
  var elLiveText = document.getElementById("live-text");
  var elStaleBanner = document.getElementById("stale-banner");
  var elBrandTitle = document.getElementById("brand-title");
  var elBrandSub = document.getElementById("brand-sub");
  var elMainGrid = document.getElementById("main-grid");

  function svgEl(tag, attrs) {
    var node = document.createElementNS(SVG_NS, tag);
    if (attrs) {
      var keys = Object.keys(attrs);
      for (var i = 0; i < keys.length; i++) {
        node.setAttribute(keys[i], String(attrs[keys[i]]));
      }
    }
    return node;
  }

  function hEl(tag, className, text) {
    var el = document.createElement(tag);
    if (className) el.className = className;
    if (text !== undefined && text !== null) el.textContent = String(text);
    return el;
  }

  function isSafeHttpUrl(url) {
    if (typeof url !== "string") return false;
    var trimmed = url.trim();
    return /^https?:\/\/[^\s]+$/i.test(trimmed);
  }

  function communityColor(comm, retracted) {
    if (retracted) return "#E53935";
    if (comm === "GOVERNED" && state.theme === "light") return "#161A20";
    var info = COMM_META[comm];
    return info ? info.color : "#94A3B8";
  }

  function getLaneBounds(laneId) {
    var lanes = state.ir.lanes || [];
    for (var i = 0; i < lanes.length; i++) {
      if (lanes[i].id === laneId) return lanes[i];
    }
    return { id: laneId, x_min: 60, x_max: 940 };
  }

  function initCommunitiesFromIR(ir, preserveExisting) {
    var present = Object.create(null);
    var nodes = ir.nodes || [];
    for (var i = 0; i < nodes.length; i++) {
      present[nodes[i].community] = true;
    }
    var keys = Object.keys(present);
    for (var j = 0; j < keys.length; j++) {
      var k = keys[j];
      if (!preserveExisting || state.enabledCommunities[k] === undefined) {
        state.enabledCommunities[k] = true;
      }
    }
  }

  function hydrateGraph(ir, preservePositions) {
    var prevPos = Object.create(null);
    if (preservePositions) {
      for (var i = 0; i < state.nodes.length; i++) {
        var pn = state.nodes[i];
        prevPos[pn.id] = { x: pn.x, y: pn.y, pinned: pn.pinned };
      }
    }
    state.ir = ir;
    state.nodes = [];
    state.nodeById = Object.create(null);
    var rawNodes = ir.nodes || [];
    for (var nIdx = 0; nIdx < rawNodes.length; nIdx++) {
      var rn = rawNodes[nIdx];
      var existing = prevPos[rn.id];
      var obj = {
        raw: rn,
        id: rn.id,
        lane: rn.lane,
        community: rn.community,
        label: rn.label,
        subtitle: rn.subtitle || "",
        shape: rn.shape || "circle",
        retracted: Boolean(rn.retracted),
        citation_eligible: Boolean(rn.citation_eligible),
        x0: Number(rn.x || 150),
        y0: Number(rn.y || 150),
        x: existing ? existing.x : Number(rn.x || 150),
        y: existing ? existing.y : Number(rn.y || 150),
        vx: 0,
        vy: 0,
        pinned: existing ? existing.pinned : false,
        domGroup: null
      };
      state.nodes.push(obj);
      state.nodeById[obj.id] = obj;
    }
    state.edges = (ir.edges || []).slice();
    initCommunitiesFromIR(ir, preservePositions);

    if (state.selectedId && !state.nodeById[state.selectedId]) {
      state.selectedId = null;
    }
    if (!state.selectedId && !preservePositions) {
      var defaultSel = null;
      for (var k = 0; k < state.nodes.length; k++) {
        if (state.nodes[k].raw.featured) { defaultSel = state.nodes[k].id; break; }
      }
      if (!defaultSel && state.nodes.length > 0) defaultSel = state.nodes[0].id;
      state.selectedId = defaultSel;
    }

    elBrandTitle.textContent = (ir.meta && ir.meta.title) ? ir.meta.title : "POLARIS Epistemic Constellation";
    var wName = (ir.meta && ir.meta.workspace_name) ? ir.meta.workspace_name : "workspace";
    var shortHash = (ir.meta && ir.meta.workspace_hash) ? ir.meta.workspace_hash.slice(0, 10) : "";
    elBrandSub.textContent = wName + (shortHash ? " · #" + shortHash : "");

    var blockedCount = 0;
    for (var e = 0; e < state.edges.length; e++) {
      if (state.edges[e].status === "blocked") blockedCount++;
    }
    elStatsNodes.textContent = state.nodes.length + " nodes · " + state.edges.length + " edges";
    elStatsBlocked.textContent = blockedCount + " blocked";
    elBlockedCount.textContent = "(" + blockedCount + ")";
  }

  function computeTraceSet(seedId) {
    if (!seedId || !state.nodeById[seedId]) return null;
    var nodeSet = Object.create(null);
    var edgeSet = Object.create(null);
    nodeSet[seedId] = true;

    function walk(direction) {
      var queue = [seedId];
      var seen = Object.create(null);
      seen[seedId] = true;
      while (queue.length > 0) {
        var cur = queue.shift();
        for (var i = 0; i < state.edges.length; i++) {
          var ed = state.edges[i];
          if (ed.status === "blocked" && !state.showBlocked) continue;
          var match = direction === "up" ? (ed.dst === cur) : (ed.src === cur);
          if (!match) continue;
          var nxt = direction === "up" ? ed.src : ed.dst;
          edgeSet[ed.id] = true;
          nodeSet[nxt] = true;
          if (!seen[nxt]) {
            seen[nxt] = true;
            queue.push(nxt);
          }
        }
      }
    }
    walk("up");
    walk("down");
    return { nodes: nodeSet, edges: edgeSet };
  }

  function nodeMatchesSearch(nodeObj) {
    var q = state.searchQuery.trim().toLowerCase();
    if (!q) return true;
    var hay = (nodeObj.raw.search_text || nodeObj.label || "").toLowerCase();
    return hay.indexOf(q) !== -1;
  }

  function isNodeVisible(nodeObj) {
    return Boolean(state.enabledCommunities[nodeObj.community]);
  }

  function computeStageExtent() {
    var maxY = 620;
    var maxX = 1280;
    for (var i = 0; i < state.nodes.length; i++) {
      if (state.nodes[i].y0 + 95 > maxY) maxY = state.nodes[i].y0 + 95;
      if (state.nodes[i].x0 + 115 > maxX) maxX = state.nodes[i].x0 + 115;
    }
    return { width: maxX, height: maxY };
  }

  function renderLanes() {
    while (elLanesG.firstChild) elLanesG.removeChild(elLanesG.firstChild);
    var extent = computeStageExtent();
    var lanes = state.ir.lanes || [];
    for (var i = 0; i < lanes.length; i++) {
      var ln = lanes[i];
      var x0 = ln.x_min - 26;
      var w = (ln.x_max - ln.x_min) + 52;
      var fillVar = ln.id === "firewall" ? "var(--lane-firewall)" : (ln.id === "governed" ? "var(--lane-governed)" : "var(--lane-sandbox)");
      elLanesG.appendChild(svgEl("rect", {
        x: x0, y: 18, width: w, height: extent.height - 36, rx: 12,
        fill: fillVar, stroke: ln.id === "firewall" ? "var(--crimson)" : "var(--border)",
        "stroke-opacity": ln.id === "firewall" ? "0.45" : "0.55",
        "stroke-dasharray": ln.id === "firewall" ? "6 5" : "none",
        "stroke-width": ln.id === "firewall" ? "1.4" : "1"
      }));

      var cx = (ln.x_min + ln.x_max) / 2;
      var hdr = svgEl("text", {
        x: cx, y: 40, "text-anchor": "middle",
        fill: ln.id === "firewall" ? "var(--crimson)" : "var(--text-sub)",
        "font-family": "var(--font-mono)", "font-size": "11", "font-weight": "700",
        "letter-spacing": "0.08em"
      });
      hdr.textContent = ln.label;
      elLanesG.appendChild(hdr);

      var sub = svgEl("text", {
        x: cx, y: 56, "text-anchor": "middle",
        fill: "var(--text-muted)",
        "font-family": "var(--font-mono)", "font-size": "9.5"
      });
      sub.textContent = ln.sublabel || "";
      elLanesG.appendChild(sub);
    }

    var fwX = (state.ir.firewall && state.ir.firewall.x) ? state.ir.firewall.x : 502;
    elLanesG.appendChild(svgEl("line", {
      x1: fwX, y1: 68, x2: fwX, y2: extent.height - 26,
      stroke: "var(--crimson)", "stroke-width": "2.2", "stroke-dasharray": "8 6", opacity: "0.75"
    }));
  }

  function edgePathD(src, dst) {
    var dx = dst.x - src.x;
    var ctrl = Math.max(40, Math.abs(dx) * 0.44);
    var c1x = src.x + (dx >= 0 ? ctrl : -ctrl);
    var c2x = dst.x - (dx >= 0 ? ctrl : -ctrl);
    return "M " + src.x.toFixed(1) + " " + src.y.toFixed(1) +
           " C " + c1x.toFixed(1) + " " + src.y.toFixed(1) +
           " " + c2x.toFixed(1) + " " + dst.y.toFixed(1) +
           " " + dst.x.toFixed(1) + " " + dst.y.toFixed(1);
  }

  function buildStageElements() {
    renderLanes();
    while (elEdgesG.firstChild) elEdgesG.removeChild(elEdgesG.firstChild);
    while (elNodesG.firstChild) elNodesG.removeChild(elNodesG.firstChild);

    for (var i = 0; i < state.edges.length; i++) {
      var ed = state.edges[i];
      var g = svgEl("g", { "data-edge-id": ed.id });
      var path = svgEl("path", {
        class: "edge-path" + (ed.status === "blocked" ? " is-blocked" : ""),
        "stroke-width": ed.status === "blocked" ? "1.6" : "1.45"
      });
      g.appendChild(path);
      if (ed.status === "blocked") {
        var stopBadge = svgEl("g", { class: "blocked-glyph" });
        stopBadge.appendChild(svgEl("circle", { r: "7", fill: "var(--bg-stage)", stroke: "var(--crimson)", "stroke-width": "1.6" }));
        var xTxt = svgEl("text", { y: "3.5", "text-anchor": "middle", fill: "var(--crimson)", "font-family": "var(--font-mono)", "font-size": "10", "font-weight": "700" });
        xTxt.textContent = "×";
        stopBadge.appendChild(xTxt);
        g.appendChild(stopBadge);
        ed._stopGlyph = stopBadge;
      }
      ed._domPath = path;
      ed._domGroup = g;
      elEdgesG.appendChild(g);
    }

    for (var j = 0; j < state.nodes.length; j++) {
      var n = state.nodes[j];
      var ng = svgEl("g", {
        class: "node-group",
        tabindex: "0",
        role: "button",
        "aria-label": n.label + " (" + n.community + ")",
        "data-node-id": n.id
      });
      var color = communityColor(n.community, n.retracted);
      var isEq = n.raw.kind === "core_equation";

      // Selection halo
      var halo = svgEl("circle", {
        class: "node-halo",
        r: isEq ? "24" : "17",
        fill: "none",
        stroke: isEq ? "var(--crimson)" : color,
        "stroke-width": "2",
        opacity: "0"
      });
      ng.appendChild(halo);
      n._halo = halo;

      if (isEq) {
        ng.appendChild(svgEl("rect", {
          x: -58, y: -18, width: 116, height: 36, rx: 6,
          fill: state.theme === "light" ? "#FFFFFF" : "#0B1628",
          stroke: "var(--crimson)", "stroke-width": "2.2"
        }));
      } else if (n.shape === "diamond") {
        ng.appendChild(svgEl("polygon", {
          points: "0,-12 12,0 0,12 -12,0",
          fill: "var(--bg-panel)", stroke: color, "stroke-width": "2.2"
        }));
      } else if (n.shape === "hex") {
        ng.appendChild(svgEl("polygon", {
          points: "0,-12 10.4,-6 10.4,6 0,12 -10.4,6 -10.4,-6",
          fill: "var(--bg-panel)", stroke: color, "stroke-width": "2.2"
        }));
      } else if (n.shape === "rounded") {
        ng.appendChild(svgEl("rect", {
          x: -13, y: -10, width: 26, height: 20, rx: 5,
          fill: "var(--bg-panel)", stroke: color, "stroke-width": "2"
        }));
      } else if (n.shape === "dashed_circle") {
        ng.appendChild(svgEl("circle", {
          r: "10", fill: "var(--bg-panel)", stroke: color,
          "stroke-width": "2", "stroke-dasharray": "4 3"
        }));
      } else {
        ng.appendChild(svgEl("circle", {
          r: n.raw.kind === "gate" ? "11.5" : "9.5",
          fill: "var(--bg-panel)", stroke: color, "stroke-width": "2.2"
        }));
        ng.appendChild(svgEl("circle", { r: "3.5", fill: color }));
      }

      var lbl = svgEl("text", {
        class: "node-label",
        x: "0",
        y: isEq ? "4" : "-15",
        "text-anchor": "middle"
      });
      lbl.textContent = n.label;
      ng.appendChild(lbl);

      if (!isEq && n.subtitle) {
        var sub = svgEl("text", {
          class: "node-sublabel",
          x: "0",
          y: "22",
          "text-anchor": "middle"
        });
        sub.textContent = n.subtitle;
        ng.appendChild(sub);
      }

      bindNodeEvents(ng, n);
      n.domGroup = ng;
      elNodesG.appendChild(ng);
    }

    updateGeometry();
    applyVisualState();
  }

  function updateGeometry() {
    for (var i = 0; i < state.nodes.length; i++) {
      var n = state.nodes[i];
      if (n.domGroup) {
        n.domGroup.setAttribute("transform", "translate(" + n.x.toFixed(1) + "," + n.y.toFixed(1) + ")");
      }
    }
    for (var j = 0; j < state.edges.length; j++) {
      var ed = state.edges[j];
      var s = state.nodeById[ed.src];
      var d = state.nodeById[ed.dst];
      if (!s || !d || !ed._domPath) continue;
      ed._domPath.setAttribute("d", edgePathD(s, d));
      if (ed._stopGlyph) {
        var fwX = (state.ir.firewall && state.ir.firewall.x) ? state.ir.firewall.x : 502;
        var midY = (s.y + d.y) / 2;
        ed._stopGlyph.setAttribute("transform", "translate(" + fwX.toFixed(1) + "," + midY.toFixed(1) + ")");
      }
    }
    elViewport.setAttribute(
      "transform",
      "translate(" + state.view.x.toFixed(1) + "," + state.view.y.toFixed(1) + ") scale(" + state.view.k.toFixed(3) + ")"
    );
    elHudZoom.textContent = Math.round(state.view.k * 100) + "%";
  }

  function applyVisualState() {
    var trace = computeTraceSet(state.selectedId);
    var hasSearch = state.searchQuery.trim().length > 0;
    var matchCount = 0;

    for (var i = 0; i < state.nodes.length; i++) {
      var n = state.nodes[i];
      var vis = isNodeVisible(n);
      if (n.domGroup) {
        n.domGroup.style.display = vis ? "" : "none";
        var searchHit = nodeMatchesSearch(n);
        if (vis && searchHit) matchCount++;

        var dimmed = false;
        if (hasSearch && !searchHit) {
          dimmed = true;
        } else if (trace && !trace.nodes[n.id]) {
          dimmed = true;
        }
        n.domGroup.classList.toggle("is-dimmed", dimmed);
        if (n._halo) {
          var isSel = n.id === state.selectedId;
          n._halo.setAttribute("opacity", isSel ? "0.95" : (hasSearch && searchHit ? "0.65" : "0"));
        }
      }
    }

    for (var j = 0; j < state.edges.length; j++) {
      var ed = state.edges[j];
      var s = state.nodeById[ed.src];
      var d = state.nodeById[ed.dst];
      var visEdge = Boolean(s && d && isNodeVisible(s) && isNodeVisible(d));
      if (ed.status === "blocked" && !state.showBlocked) visEdge = false;
      if (ed._domGroup) {
        ed._domGroup.style.display = visEdge ? "" : "none";
      }
      if (!ed._domPath) continue;

      var stroke = "#4B6384";
      var marker = "url(#arrow-std)";
      if (ed.status === "blocked" || ed.status === "retracted") {
        stroke = "var(--crimson)";
        marker = "url(#arrow-crimson)";
      } else if (ed.kind === "verifies" || ed.kind === "binds") {
        stroke = "var(--emerald)";
        marker = "url(#arrow-emerald)";
      } else if (ed.kind === "cites") {
        stroke = "var(--accent)";
        marker = "url(#arrow-accent)";
      }
      ed._domPath.setAttribute("stroke", stroke);
      ed._domPath.setAttribute("marker-end", marker);

      var inTrace = Boolean(trace && trace.edges[ed.id]);
      var dimEdge = false;
      if (hasSearch) {
        dimEdge = !(s && d && (nodeMatchesSearch(s) || nodeMatchesSearch(d)));
      } else if (trace) {
        dimEdge = !inTrace;
      }
      ed._domPath.classList.toggle("is-dimmed", dimEdge);
      ed._domPath.classList.toggle("is-trace", inTrace && ed.status !== "blocked");
    }

    elSearchMeta.textContent = hasSearch ? (matchCount + " match(es)") : "Shortcuts: / search · Esc clear · B blocked";
    renderJumpList();
    renderInspector();
  }

  function renderCommunities() {
    while (elCommList.firstChild) elCommList.removeChild(elCommList.firstChild);
    var counts = Object.create(null);
    for (var i = 0; i < state.nodes.length; i++) {
      var c = state.nodes[i].community;
      counts[c] = (counts[c] || 0) + 1;
    }
    var order = ["EXTRACTED", "INFERRED", "AMBIGUOUS", "UNKNOWN", "KILLED", "CITATION", "OTDV", "SPEC", "GOVERNED"];
    var extras = Object.keys(counts);
    for (var e = 0; e < extras.length; e++) {
      if (order.indexOf(extras[e]) === -1) order.push(extras[e]);
    }

    for (var k = 0; k < order.length; k++) {
      var comm = order[k];
      if (!counts[comm]) continue;
      var meta = COMM_META[comm] || { label: comm, color: "#94A3B8", shape: "circle" };
      var row = hEl("label", "comm-item");
      var left = hEl("span", "comm-left");
      var cb = document.createElement("input");
      cb.type = "checkbox";
      cb.checked = Boolean(state.enabledCommunities[comm]);
      cb.setAttribute("data-comm", comm);
      cb.addEventListener("change", function (ev) {
        var key = ev.target.getAttribute("data-comm");
        state.enabledCommunities[key] = ev.target.checked;
        applyVisualState();
      });
      var sw = hEl("span", "comm-swatch " + (meta.shape || "circle"));
      sw.style.background = communityColor(comm, false);
      left.appendChild(cb);
      left.appendChild(sw);
      left.appendChild(hEl("span", "comm-name", meta.label));
      row.appendChild(left);
      row.appendChild(hEl("span", "comm-count", counts[comm]));
      elCommList.appendChild(row);
    }
  }

  function renderJumpList() {
    while (elJumpList.firstChild) elJumpList.removeChild(elJumpList.firstChild);
    for (var i = 0; i < state.nodes.length; i++) {
      var n = state.nodes[i];
      if (!isNodeVisible(n) || !nodeMatchesSearch(n)) continue;
      var btn = hEl("button", "node-jump-btn" + (n.id === state.selectedId ? " is-selected" : ""));
      btn.type = "button";
      var dot = hEl("span", "comm-swatch");
      dot.style.background = communityColor(n.community, n.retracted);
      btn.appendChild(dot);
      btn.appendChild(hEl("span", "", n.label));
      (function (id) {
        btn.addEventListener("click", function () {
          selectNode(id, true);
        });
      })(n.id);
      elJumpList.appendChild(btn);
    }
  }

  function renderInspector() {
    while (elInspector.firstChild) elInspector.removeChild(elInspector.firstChild);
    var nodeObj = state.selectedId ? state.nodeById[state.selectedId] : null;
    if (!nodeObj) {
      elInspector.appendChild(hEl("p", "insp-text", "Select any node in the constellation or search list to trace its full epistemic lineage across the Crimson Firewall."));
      return;
    }

    var raw = nodeObj.raw;
    var insp = raw.inspector || {};
    var req = insp.required || {};

    var hdr = hEl("div", "insp-header");
    hdr.appendChild(hEl("h2", "insp-title", raw.label));
    hdr.appendChild(hEl("div", "insp-id", raw.id + " · " + raw.kind));

    var badges = hEl("div", "badge-row");
    var mBadges = insp.meta_badges || [];
    for (var b = 0; b < mBadges.length; b++) {
      badges.appendChild(hEl("span", "badge tone-" + (mBadges[b].tone || "governed"), mBadges[b].label));
    }
    hdr.appendChild(badges);
    elInspector.appendChild(hdr);

    if (req.retracted || raw.retracted) {
      elInspector.appendChild(hEl("div", "retracted-alert", "RETRACTED CITATION — Never treat as healthy support."));
    }

    // Mandatory epistemic chrome (always rendered, never optional)
    var chrome = hEl("div", "insp-chrome-grid");
    var chromeFields = [
      ["LANE", req.lane || raw.lane],
      ["EPISTEMIC", req.epistemic || raw.epistemic],
      ["CITATION ELIGIBLE", String(Boolean(req.citation_eligible))],
      ["STATUS", req.status || raw.status || "recorded"]
    ];
    for (var c = 0; c < chromeFields.length; c++) {
      var cell = hEl("div");
      cell.appendChild(hEl("span", "chrome-cell-k", chromeFields[c][0]));
      cell.appendChild(hEl("span", "chrome-cell-v", chromeFields[c][1]));
      chrome.appendChild(cell);
    }
    elInspector.appendChild(chrome);

    // Blocked edges warning card if applicable
    var blockedForNode = [];
    for (var be = 0; be < state.edges.length; be++) {
      var ed = state.edges[be];
      if (ed.status === "blocked" && (ed.src === raw.id || ed.dst === raw.id)) {
        blockedForNode.push(ed);
      }
    }
    if (blockedForNode.length > 0) {
      var bSec = hEl("div", "insp-section");
      bSec.style.borderColor = "var(--crimson)";
      bSec.appendChild(hEl("h3", "insp-sec-title", "Firewall Enforcement (" + blockedForNode.length + " blocked)"));
      for (var bi = 0; bi < blockedForNode.length; bi++) {
        bSec.appendChild(hEl("p", "insp-text", blockedForNode[bi].blocked_reason || "Direct promotion blocked by Epistemic Firewall."));
      }
      elInspector.appendChild(bSec);
    }

    // Generic typed sections
    var sections = insp.sections || [];
    for (var s = 0; s < sections.length; s++) {
      var sec = sections[s];
      var box = hEl("div", "insp-section");
      box.appendChild(hEl("h3", "insp-sec-title", sec.title || "Details"));

      if (sec.type === "text") {
        box.appendChild(hEl("p", "insp-text", sec.value || ""));
      } else if (sec.type === "code") {
        box.appendChild(hEl("pre", "insp-code", sec.value || ""));
      } else if (sec.type === "kv") {
        var kv = hEl("div", "insp-kv");
        var items = sec.items || [];
        for (var ki = 0; ki < items.length; ki++) {
          kv.appendChild(hEl("span", "insp-kv-k", items[ki].k));
          kv.appendChild(hEl("span", "insp-kv-v", items[ki].v));
        }
        box.appendChild(kv);
      } else if (sec.type === "table") {
        var tw = hEl("div", "insp-table-wrap");
        var tbl = hEl("table", "insp-table");
        var thead = document.createElement("thead");
        var htr = document.createElement("tr");
        var cols = sec.columns || [];
        for (var ci = 0; ci < cols.length; ci++) {
          htr.appendChild(hEl("th", "", cols[ci]));
        }
        thead.appendChild(htr);
        tbl.appendChild(thead);
        var tbody = document.createElement("tbody");
        var rows = sec.rows || [];
        for (var ri = 0; ri < rows.length; ri++) {
          var tr = document.createElement("tr");
          for (var rj = 0; rj < rows[ri].length; rj++) {
            tr.appendChild(hEl("td", "", rows[ri][rj]));
          }
          tbody.appendChild(tr);
        }
        tbl.appendChild(tbody);
        tw.appendChild(tbl);
        box.appendChild(tw);
      } else if (sec.type === "links") {
        var lItems = sec.items || [];
        for (var li = 0; li < lItems.length; li++) {
          var linkWrap = hEl("div");
          if (isSafeHttpUrl(lItems[li].url)) {
            var a = hEl("a", "insp-link", lItems[li].label || lItems[li].url);
            a.href = lItems[li].url.trim();
            a.target = "_blank";
            a.rel = "noopener noreferrer";
            linkWrap.appendChild(a);
          } else {
            linkWrap.appendChild(hEl("span", "badge tone-danger", "Blocked unsafe URL scheme: " + (lItems[li].label || "invalid")));
          }
          box.appendChild(linkWrap);
        }
      } else if (sec.type === "status_list") {
        var sItems = sec.items || [];
        for (var si = 0; si < sItems.length; si++) {
          var it = sItems[si];
          var rowEl = hEl("div", "insp-status-item");
          var top = hEl("div", "insp-status-top");
          top.appendChild(hEl("span", "", it.label || ""));
          var tone = it.status === "pass" ? "pass" : (it.status === "fail" ? "danger" : "warn");
          top.appendChild(hEl("span", "badge tone-" + tone, it.status || "info"));
          rowEl.appendChild(top);
          if (it.detail) rowEl.appendChild(hEl("div", "insp-status-detail", it.detail));
          box.appendChild(rowEl);
        }
      }
      elInspector.appendChild(box);
    }

    // Connected neighbor navigation (upstream / downstream)
    var up = [];
    var down = [];
    for (var ni = 0; ni < state.edges.length; ni++) {
      var ned = state.edges[ni];
      if (ned.dst === raw.id && state.nodeById[ned.src]) up.push({ node: state.nodeById[ned.src], edge: ned });
      if (ned.src === raw.id && state.nodeById[ned.dst]) down.push({ node: state.nodeById[ned.dst], edge: ned });
    }
    if (up.length > 0 || down.length > 0) {
      var navBox = hEl("div", "insp-section");
      navBox.appendChild(hEl("h3", "insp-sec-title", "Provenance Connections"));
      if (up.length > 0) {
        navBox.appendChild(hEl("div", "chrome-cell-k", "UPSTREAM (" + up.length + ")"));
        var upRow = hEl("div", "neighbor-list");
        for (var ui = 0; ui < up.length; ui++) {
          var uch = hEl("button", "neighbor-chip" + (up[ui].edge.status === "blocked" ? " is-blocked" : ""), "← " + up[ui].node.label);
          uch.type = "button";
          (function (id) { uch.addEventListener("click", function () { selectNode(id, false); }); })(up[ui].node.id);
          upRow.appendChild(uch);
        }
        navBox.appendChild(upRow);
      }
      if (down.length > 0) {
        var dlbl = hEl("div", "chrome-cell-k", "DOWNSTREAM (" + down.length + ")");
        dlbl.style.marginTop = "8px";
        navBox.appendChild(dlbl);
        var dnRow = hEl("div", "neighbor-list");
        for (var di = 0; di < down.length; di++) {
          var dch = hEl("button", "neighbor-chip" + (down[di].edge.status === "blocked" ? " is-blocked" : ""), "→ " + down[di].node.label);
          dch.type = "button";
          (function (id) { dch.addEventListener("click", function () { selectNode(id, false); }); })(down[di].node.id);
          dnRow.appendChild(dch);
        }
        navBox.appendChild(dnRow);
      }
      elInspector.appendChild(navBox);
    }
  }

  function selectNode(id, centerOnNode) {
    state.selectedId = id;
    applyVisualState();
    if (centerOnNode && state.nodeById[id]) {
      var rect = elStage.getBoundingClientRect();
      var n = state.nodeById[id];
      state.view.x = rect.width / 2 - n.x * state.view.k;
      state.view.y = rect.height / 2 - n.y * state.view.k;
      updateGeometry();
    }
  }

  function fitView() {
    var rect = elStage.getBoundingClientRect();
    var extent = computeStageExtent();
    if (rect.width <= 0 || rect.height <= 0) return;
    var pad = 28;
    var sx = (rect.width - pad * 2) / extent.width;
    var sy = (rect.height - pad * 2) / extent.height;
    var k = Math.max(0.45, Math.min(1.25, Math.min(sx, sy)));
    state.view.k = k;
    state.view.x = (rect.width - extent.width * k) / 2;
    state.view.y = (rect.height - extent.height * k) / 2;
    updateGeometry();
  }

  function clientToWorld(cx, cy) {
    var rect = elStage.getBoundingClientRect();
    return {
      x: (cx - rect.left - state.view.x) / state.view.k,
      y: (cy - rect.top - state.view.y) / state.view.k
    };
  }

  function clampNodeToLane(n) {
    var b = getLaneBounds(n.lane);
    if (n.x < b.x_min) n.x = b.x_min;
    if (n.x > b.x_max) n.x = b.x_max;
    if (n.y < 82) n.y = 82;
  }

  function wakePhysics(energy) {
    if (!state.physicsOn) return;
    state.simEnergy = Math.max(state.simEnergy, energy);
    if (!state.rafId) {
      state.rafId = window.requestAnimationFrame(stepPhysics);
    }
  }

  function stepPhysics() {
    state.rafId = null;
    if (!state.physicsOn || state.simEnergy <= 0.02) {
      state.simEnergy = 0;
      return;
    }
    var dt = 0.28;
    var damp = 0.78;
    var maxDisp = 0;

    for (var i = 0; i < state.nodes.length; i++) {
      var a = state.nodes[i];
      if (a === state.draggingNode || a.pinned) continue;
      // Soft tether back to lane semantic home
      var fx = (a.x0 - a.x) * 0.085;
      var fy = (a.y0 - a.y) * 0.085;

      // Pairwise short-range collision repulsion within same lane
      for (var j = 0; j < state.nodes.length; j++) {
        if (i === j) continue;
        var b = state.nodes[j];
        if (a.lane !== b.lane) continue;
        var dx = a.x - b.x;
        var dy = a.y - b.y;
        var distSq = dx * dx + dy * dy + 1;
        if (distSq < 2800) {
          var dist = Math.sqrt(distSq);
          var push = (52 - dist) * 0.09;
          if (push > 0) {
            fx += (dx / dist) * push;
            fy += (dy / dist) * push;
          }
        }
      }
      a.vx = (a.vx + fx * dt) * damp;
      a.vy = (a.vy + fy * dt) * damp;
      a.x += a.vx;
      a.y += a.vy;
      clampNodeToLane(a);
      var disp = Math.abs(a.vx) + Math.abs(a.vy);
      if (disp > maxDisp) maxDisp = disp;
    }

    updateGeometry();
    state.simEnergy = Math.min(state.simEnergy * 0.94, Math.max(maxDisp, state.simEnergy * 0.85));
    if (state.simEnergy > 0.04) {
      state.rafId = window.requestAnimationFrame(stepPhysics);
    } else {
      state.simEnergy = 0;
    }
  }

  function bindNodeEvents(ng, nodeObj) {
    ng.addEventListener("pointerdown", function (ev) {
      ev.stopPropagation();
      state.draggingNode = nodeObj;
      nodeObj.pinned = true;
      ng.setPointerCapture(ev.pointerId);
      selectNode(nodeObj.id, false);
    });
    ng.addEventListener("pointermove", function (ev) {
      if (state.draggingNode !== nodeObj) return;
      var pt = clientToWorld(ev.clientX, ev.clientY);
      nodeObj.x = pt.x;
      nodeObj.y = pt.y;
      clampNodeToLane(nodeObj);
      updateGeometry();
      wakePhysics(0.8);
    });
    ng.addEventListener("pointerup", function () {
      if (state.draggingNode === nodeObj) {
        state.draggingNode = null;
        wakePhysics(0.9);
      }
    });
    ng.addEventListener("dblclick", function (ev) {
      ev.stopPropagation();
      nodeObj.pinned = false;
      wakePhysics(1.4);
    });
    ng.addEventListener("keydown", function (ev) {
      if (ev.key === "Enter" || ev.key === " ") {
        ev.preventDefault();
        selectNode(nodeObj.id, false);
      }
    });
  }

  elStage.addEventListener("pointerdown", function (ev) {
    if (ev.target !== elStage && ev.target.closest && ev.target.closest(".node-group")) return;
    state.panning = true;
    elStage.classList.add("is-panning");
    state.panStart = { x: ev.clientX, y: ev.clientY, vx: state.view.x, vy: state.view.y };
  });
  window.addEventListener("pointermove", function (ev) {
    if (!state.panning) return;
    state.view.x = state.panStart.vx + (ev.clientX - state.panStart.x);
    state.view.y = state.panStart.vy + (ev.clientY - state.panStart.y);
    updateGeometry();
  });
  window.addEventListener("pointerup", function () {
    state.panning = false;
    elStage.classList.remove("is-panning");
  });
  elStage.addEventListener("wheel", function (ev) {
    ev.preventDefault();
    var rect = elStage.getBoundingClientRect();
    var mx = ev.clientX - rect.left;
    var my = ev.clientY - rect.top;
    var factor = ev.deltaY < 0 ? 1.1 : 0.91;
    var newK = Math.max(0.35, Math.min(2.6, state.view.k * factor));
    var ratio = newK / state.view.k;
    state.view.x = mx - (mx - state.view.x) * ratio;
    state.view.y = my - (my - state.view.y) * ratio;
    state.view.k = newK;
    updateGeometry();
  }, { passive: false });

  elSearch.addEventListener("input", function () {
    state.searchQuery = elSearch.value;
    applyVisualState();
  });
  elBlockedToggle.addEventListener("change", function () {
    state.showBlocked = elBlockedToggle.checked;
    elAuditCard.classList.toggle("is-on", state.showBlocked);
    applyVisualState();
  });

  document.getElementById("btn-fit").addEventListener("click", fitView);
  document.getElementById("btn-reset").addEventListener("click", function () {
    for (var i = 0; i < state.nodes.length; i++) {
      state.nodes[i].x = state.nodes[i].x0;
      state.nodes[i].y = state.nodes[i].y0;
      state.nodes[i].vx = 0;
      state.nodes[i].vy = 0;
      state.nodes[i].pinned = false;
    }
    fitView();
  });
  document.getElementById("btn-physics").addEventListener("click", function (ev) {
    state.physicsOn = !state.physicsOn;
    ev.target.textContent = state.physicsOn ? "Physics: On" : "Physics: Off";
    if (state.physicsOn) wakePhysics(1.0);
  });
  document.getElementById("btn-theme").addEventListener("click", function (ev) {
    state.theme = state.theme === "dark" ? "light" : "dark";
    document.body.classList.toggle("theme-light", state.theme === "light");
    ev.target.textContent = state.theme === "dark" ? "Light" : "Dark";
    buildStageElements();
    renderCommunities();
  });
  document.getElementById("btn-sidebar").addEventListener("click", function () {
    elMainGrid.classList.toggle("sidebar-collapsed");
  });
  document.getElementById("btn-export-svg").addEventListener("click", function () {
    var clone = elStage.cloneNode(true);
    clone.setAttribute("xmlns", SVG_NS);
    var cs = window.getComputedStyle(document.body);
    var varNames = [
      "--bg-stage", "--bg-panel", "--border", "--text-main", "--text-sub", "--text-muted",
      "--accent", "--crimson", "--emerald", "--amber", "--violet", "--slate",
      "--grid-line", "--lane-sandbox", "--lane-firewall", "--lane-governed",
      "--font-sans", "--font-mono"
    ];
    var cssVars = ":root{";
    for (var vi = 0; vi < varNames.length; vi++) {
      cssVars += varNames[vi] + ":" + cs.getPropertyValue(varNames[vi]).trim() + ";";
    }
    cssVars += "} .node-label{font-family:var(--font-sans);font-size:11px;font-weight:600;fill:var(--text-main);} .node-sublabel{font-family:var(--font-mono);font-size:9.5px;fill:var(--text-muted);} .edge-path{fill:none;} .edge-path.is-blocked{stroke-dasharray:5 4;}";
    var styleEl = svgEl("style");
    styleEl.textContent = cssVars;
    clone.insertBefore(styleEl, clone.firstChild);
    var bgColor = state.theme === "light" ? "#FAFBFD" : "#070E1A";
    var bgRect = svgEl("rect", { width: "100%", height: "100%", fill: bgColor });
    clone.insertBefore(bgRect, styleEl.nextSibling);
    var blob = new Blob([new XMLSerializer().serializeToString(clone)], { type: "image/svg+xml;charset=utf-8" });
    var url = URL.createObjectURL(blob);
    var a = document.createElement("a");
    a.href = url;
    a.download = "polaris-constellation.svg";
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    window.setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
  });
  document.getElementById("btn-all-comm").addEventListener("click", function () {
    var keys = Object.keys(state.enabledCommunities);
    for (var i = 0; i < keys.length; i++) state.enabledCommunities[keys[i]] = true;
    renderCommunities();
    applyVisualState();
  });

  window.addEventListener("keydown", function (ev) {
    if (ev.target && (ev.target.tagName === "INPUT" || ev.target.tagName === "TEXTAREA")) {
      if (ev.key === "Escape") { elSearch.blur(); }
      return;
    }
    if (ev.key === "/") {
      ev.preventDefault();
      elSearch.focus();
    } else if (ev.key === "Escape") {
      state.selectedId = null;
      state.searchQuery = "";
      elSearch.value = "";
      applyVisualState();
    } else if (ev.key === "b" || ev.key === "B") {
      elBlockedToggle.checked = !elBlockedToggle.checked;
      elBlockedToggle.dispatchEvent(new Event("change"));
    } else if (ev.key === "f" || ev.key === "F") {
      fitView();
    }
  });

  // Live loopback polling (STRICTLY dormant on static / file:// / GitHub Pages)
  function startLivePollingIfAllowed() {
    var mode = document.body.getAttribute("data-live-mode");
    var isLoopback = window.location.protocol === "http:" &&
      (window.location.hostname === "127.0.0.1" || window.location.hostname === "localhost");
    if (mode !== "live" || !isLoopback) {
      elLiveText.textContent = "STATIC SNAPSHOT · offline";
      return;
    }
    var pollMs = parseInt(document.body.getAttribute("data-poll-ms") || "500", 10);
    if (!pollMs || pollMs < 200) pollMs = 500;
    elLivePill.classList.add("is-live");
    elLiveText.textContent = "LIVE · synced";

    var inFlight = false;
    window.setInterval(function () {
      if (inFlight) return;
      inFlight = true;
      var headers = { "Cache-Control": "no-cache" };
      if (state.currentEtag) headers["If-None-Match"] = '"' + state.currentEtag + '"';

      window.fetch("/api/graph.json", { cache: "no-store", headers: headers })
        .then(function (resp) {
          if (resp.status === 304) {
            elLivePill.classList.remove("is-stale");
            elStaleBanner.classList.remove("is-visible");
            elLiveText.textContent = state.liveUpdates > 0 ? ("LIVE · updated #" + state.liveUpdates) : "LIVE · synced";
            return null;
          }
          if (!resp.ok) throw new Error("HTTP " + resp.status);
          return resp.json();
        })
        .then(function (payload) {
          if (!payload) return;
          var liveInfo = payload.live || {};
          if (liveInfo.stale) {
            elLivePill.classList.add("is-stale");
            elLiveText.textContent = "LIVE · stale (parse paused)";
            elStaleBanner.textContent = "Waiting for valid workspace save: " + (liveInfo.error || "transient read error");
            elStaleBanner.classList.add("is-visible");
            return;
          }
          elLivePill.classList.remove("is-stale");
          elStaleBanner.classList.remove("is-visible");
          var nextHash = (payload.meta && payload.meta.workspace_hash) ? payload.meta.workspace_hash : "";
          if (nextHash && nextHash !== state.currentEtag) {
            state.currentEtag = nextHash;
            state.liveUpdates += 1;
            hydrateGraph(payload, true);
            buildStageElements();
            renderCommunities();
            elLiveText.textContent = "LIVE · updated #" + state.liveUpdates;
            elLivePill.classList.add("is-flash");
            window.setTimeout(function () { elLivePill.classList.remove("is-flash"); }, 900);
          } else {
            elLiveText.textContent = state.liveUpdates > 0 ? ("LIVE · updated #" + state.liveUpdates) : "LIVE · synced";
          }
        })
        .catch(function () {
          elLivePill.classList.add("is-stale");
          elLiveText.textContent = "LIVE · reconnecting";
        })
        .finally(function () {
          inFlight = false;
        });
    }, pollMs);
  }

  hydrateGraph(IR, false);
  buildStageElements();
  renderCommunities();
  fitView();
  window.addEventListener("resize", fitView);
  startLivePollingIfAllowed();
})();
"""


def render_graph_html(
    ir: dict[str, Any],
    *,
    live_mode: bool = False,
    poll_ms: int = 500,
) -> str:
    """Render a self-contained single-file interactive HTML constellation viewer."""
    title = str((ir.get("meta") or {}).get("title") or "POLARIS Epistemic Constellation")
    csp = LIVE_CSP if live_mode else STATIC_CSP
    mode_attr = "live" if live_mode else "static"
    safe_json = serialize_json_island(ir)
    safe_title = html.escape(title, quote=True)
    safe_csp = html.escape(csp, quote=True)
    poll_val = max(200, int(poll_ms))

    return (
        "<!DOCTYPE html>\n"
        "<html lang=\"en\">\n"
        "<head>\n"
        "  <meta charset=\"utf-8\">\n"
        "  <meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
        f"  <meta http-equiv=\"Content-Security-Policy\" content=\"{safe_csp}\">\n"
        f"  <title>{safe_title}</title>\n"
        f"  <style>{_CSS}</style>\n"
        "</head>\n"
        f"<body data-live-mode=\"{mode_attr}\" data-poll-ms=\"{poll_val}\">\n"
        "  <div class=\"app-shell\">\n"
        "    <header class=\"topbar\">\n"
        "      <div class=\"brand-wrap\">\n"
        "        <button id=\"btn-sidebar\" class=\"btn\" type=\"button\" title=\"Toggle Controls\">☰</button>\n"
        "        <svg width=\"24\" height=\"24\" viewBox=\"0 0 256 256\" aria-hidden=\"true\">\n"
        "          <rect x=\"12\" y=\"12\" width=\"232\" height=\"232\" rx=\"44\" fill=\"#0F1A2D\" stroke=\"#56B4E9\" stroke-width=\"10\"/>\n"
        "          <g transform=\"translate(125,134) scale(1.45)\">\n"
        "            <path d=\"M -41.7,16.9 A 45,45 0 0,1 39.0,-22.5\" fill=\"none\" stroke=\"#EDF3FA\" stroke-width=\"5.5\"/>\n"
        "            <path d=\"M 14,-66 L 5,-4 L 0,0 L -4.5,-4.5 Z M -11,50 L -4,3.5 L 0,0 L 4,4 Z M 60,0 L 4,-4.5 L 0,0 L 4,4.5 Z M -50,0 L -4,-3.8 L 0,0 L -4,3.8 Z\" fill=\"#EDF3FA\"/>\n"
        "          </g>\n"
        "        </svg>\n"
        "        <div style=\"min-width:0\">\n"
        f"          <div id=\"brand-title\" class=\"brand-title\">{safe_title}</div>\n"
        "          <div id=\"brand-sub\" class=\"brand-sub\">POLARIS Epistemic Provenance Explorer</div>\n"
        "        </div>\n"
        "      </div>\n"
        "      <div class=\"topbar-right\">\n"
        "        <span id=\"stat-nodes\" class=\"stat-pill\">0 nodes</span>\n"
        "        <span id=\"stat-blocked\" class=\"stat-pill\" style=\"border-color:var(--crimson);color:var(--crimson)\">0 blocked</span>\n"
        "        <span id=\"live-pill\" class=\"stat-pill live-pill\"><span class=\"live-dot\"></span><span id=\"live-text\">STATIC</span></span>\n"
        "        <button id=\"btn-fit\" class=\"btn\" type=\"button\">Fit</button>\n"
        "        <button id=\"btn-reset\" class=\"btn\" type=\"button\">Reset</button>\n"
        "        <button id=\"btn-physics\" class=\"btn\" type=\"button\">Physics: On</button>\n"
        "        <button id=\"btn-theme\" class=\"btn\" type=\"button\">Light</button>\n"
        "        <button id=\"btn-export-svg\" class=\"btn is-accent\" type=\"button\">Export SVG</button>\n"
        "      </div>\n"
        "    </header>\n"
        "    <div id=\"main-grid\" class=\"main-grid\">\n"
        "      <aside class=\"sidebar\" aria-label=\"Graph Controls\">\n"
        "        <div>\n"
        "          <div class=\"panel-heading\"><span>Search Provenance</span><span class=\"kbd\">/</span></div>\n"
        "          <input id=\"search-input\" class=\"search-box\" type=\"search\" placeholder=\"DOI, claim, question, symbol...\">\n"
        "          <div id=\"search-meta\" class=\"search-meta\"></div>\n"
        "        </div>\n"
        "        <div id=\"audit-card\" class=\"audit-card\">\n"
        "          <label class=\"audit-toggle-row\">\n"
        "            <span>Firewall Audit <span id=\"blocked-count-label\">(0)</span></span>\n"
        "            <input id=\"blocked-toggle\" type=\"checkbox\">\n"
        "          </label>\n"
        "          <p class=\"audit-hint\">Reveal unverified advisory attempts blocked by the Crimson Epistemic Firewall (press <span class=\"kbd\">B</span>).</p>\n"
        "        </div>\n"
        "        <div>\n"
        "          <div class=\"panel-heading\">\n"
        "            <span>Communities</span>\n"
        "            <button id=\"btn-all-comm\" class=\"btn\" type=\"button\" style=\"padding:2px 6px;font-size:10.5px\">All</button>\n"
        "          </div>\n"
        "          <div id=\"comm-list\" class=\"comm-list\"></div>\n"
        "        </div>\n"
        "        <div style=\"min-height:0;display:flex;flex-direction:column\">\n"
        "          <div class=\"panel-heading\"><span>Nodes (Keyboard Nav)</span></div>\n"
        "          <div id=\"node-jump-list\" class=\"node-jump-list\"></div>\n"
        "        </div>\n"
        "      </aside>\n"
        "      <main class=\"stage-wrap\">\n"
        "        <div id=\"stale-banner\" class=\"stale-banner\" role=\"status\"></div>\n"
        "        <svg id=\"stage-svg\" class=\"stage-svg\" role=\"img\" aria-label=\"Interactive POLARIS Epistemic Provenance Constellation\">\n"
        "          <defs>\n"
        "            <pattern id=\"obs-grid\" width=\"32\" height=\"32\" patternUnits=\"userSpaceOnUse\">\n"
        "              <path d=\"M 32 0 L 0 0 0 32\" fill=\"none\" stroke=\"var(--grid-line)\" stroke-width=\"1\"/>\n"
        "            </pattern>\n"
        "            <marker id=\"arrow-std\" viewBox=\"0 0 10 10\" refX=\"18\" refY=\"5\" markerWidth=\"6\" markerHeight=\"6\" orient=\"auto\">\n"
        "              <path d=\"M 0 1 L 10 5 L 0 9 z\" fill=\"#4B6384\"/>\n"
        "            </marker>\n"
        "            <marker id=\"arrow-accent\" viewBox=\"0 0 10 10\" refX=\"18\" refY=\"5\" markerWidth=\"6\" markerHeight=\"6\" orient=\"auto\">\n"
        "              <path d=\"M 0 1 L 10 5 L 0 9 z\" fill=\"var(--accent)\"/>\n"
        "            </marker>\n"
        "            <marker id=\"arrow-emerald\" viewBox=\"0 0 10 10\" refX=\"18\" refY=\"5\" markerWidth=\"6\" markerHeight=\"6\" orient=\"auto\">\n"
        "              <path d=\"M 0 1 L 10 5 L 0 9 z\" fill=\"var(--emerald)\"/>\n"
        "            </marker>\n"
        "            <marker id=\"arrow-crimson\" viewBox=\"0 0 10 10\" refX=\"18\" refY=\"5\" markerWidth=\"6\" markerHeight=\"6\" orient=\"auto\">\n"
        "              <path d=\"M 0 1 L 10 5 L 0 9 z\" fill=\"var(--crimson)\"/>\n"
        "            </marker>\n"
        "          </defs>\n"
        "          <rect width=\"100%\" height=\"100%\" fill=\"url(#obs-grid)\" pointer-events=\"none\"/>\n"
        "          <g id=\"viewport-g\">\n"
        "            <g id=\"lanes-g\"></g>\n"
        "            <g id=\"edges-g\"></g>\n"
        "            <g id=\"nodes-g\"></g>\n"
        "          </g>\n"
        "        </svg>\n"
        "        <div class=\"stage-hud\">\n"
        "          <span>Drag nodes within lane · Scroll zoom · Click to trace</span>\n"
        "          <span>|</span>\n"
        "          <span id=\"hud-zoom\">100%</span>\n"
        "        </div>\n"
        "      </main>\n"
        "      <aside class=\"inspector\" aria-label=\"Claim and Verification Inspector\">\n"
        "        <div class=\"panel-heading\"><span>Claim &amp; Verification Inspector</span></div>\n"
        "        <div id=\"inspector-body\"></div>\n"
        "      </aside>\n"
        "    </div>\n"
        "  </div>\n"
        f"  <script id=\"polaris-graph-data\" type=\"application/json\">{safe_json}</script>\n"
        f"  <script>{_JS}</script>\n"
        "</body>\n"
        "</html>\n"
    )
