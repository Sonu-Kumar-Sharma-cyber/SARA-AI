/**
 * SARA v6.0 — Roamies Multi-Cursor Swarm & OpenAI Skydive-Style Action Overlay
 *
 * Derived from Roamies (https://github.com/KenKaiii/Roamies, GNU AGPL-3.0-only,
 * see app/licenses/ROAMIES-AGPL-3.0.txt) and inspired by OpenAI Skydive's glowing
 * cursor + live action tooltip pills.
 *
 * Supports up to 4 simultaneous glowing virtual cursors (Cyan, Violet, Emerald, Amber)
 * driven by SARA's MultiCursorSwarm telemetry events (cursor_move, cursor_click,
 * cursor_blocked, cursor_done) with 60fps easing and click ripple rings.
 */

const DEFAULT_PALETTE = ["#22D3EE", "#A855F7", "#34D399", "#F59E0B"];

class MultiCursorSwarmController {
  constructor(options = {}) {
    this.maxCursors = Math.max(1, Math.min(options.maxCursors || 4, 8));
    this.palette = options.palette || DEFAULT_PALETTE;
    this.cursors = new Map();
    this.listeners = new Set();
  }

  subscribe(fn) {
    if (typeof fn === "function") this.listeners.add(fn);
    return () => this.listeners.delete(fn);
  }

  _notify() {
    const snap = this.snapshot();
    for (const fn of this.listeners) {
      try {
        fn(snap);
      } catch {
        // Keep overlay loop resilient
      }
    }
  }

  _colorFor(cursorId) {
    const num = Number(String(cursorId).split("-").pop());
    const idx = Number.isFinite(num) ? Math.abs(num) % this.palette.length : 0;
    return this.palette[idx];
  }

  handleEvent(event) {
    if (!event || typeof event !== "object") return null;
    const id = String(event.cursor_id || "cursor-0");
    const type = String(event.type || "");
    const now = Date.now();

    if (type === "cursor_done") {
      this.cursors.delete(id);
      this._notify();
      return { action: "removed", cursor_id: id };
    }

    if (!this.cursors.has(id) && this.cursors.size >= this.maxCursors) {
      const oldestKey = this.cursors.keys().next().value;
      if (oldestKey) this.cursors.delete(oldestKey);
    }

    const prev = this.cursors.get(id) || {
      id,
      x: 0,
      y: 0,
      label: "",
      color: event.color || this._colorFor(id),
      state: "idle",
      rippleAt: 0,
      updatedAt: now,
    };

    const next = {
      ...prev,
      x: Number.isFinite(event.x) ? event.x : prev.x,
      y: Number.isFinite(event.y) ? event.y : prev.y,
      label: typeof event.label === "string" ? event.label : prev.label,
      color: event.color || prev.color,
      state:
        type === "cursor_click"
          ? "clicking"
          : type === "cursor_blocked"
            ? "blocked"
            : type === "cursor_error"
              ? "error"
              : "moving",
      rippleAt: type === "cursor_click" ? now : prev.rippleAt,
      updatedAt: now,
    };

    this.cursors.set(id, next);
    this._notify();
    return next;
  }

  clearAll() {
    this.cursors.clear();
    this._notify();
  }

  snapshot() {
    return Array.from(this.cursors.values());
  }
}

/**
 * Generates self-contained transparent click-through HTML for Electron BrowserWindow
 * rendering glowing Roamies/Skydive multi-cursors with live floating action tooltips.
 */
function buildOverlayHtml() {
  return `<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<style>
  html, body {
    margin: 0; padding: 0; width: 100vw; height: 100vh;
    overflow: hidden; background: transparent; pointer-events: none;
    font-family: 'Segoe UI', system-ui, -apple-system, sans-serif;
  }
  .sara-cursor {
    position: fixed; top: 0; left: 0;
    transition: transform 90ms cubic-bezier(0.22, 1, 0.36, 1), opacity 140ms ease;
    will-change: transform;
    display: flex; align-items: flex-start; gap: 8px;
  }
  .sara-pointer {
    width: 18px; height: 18px; border-radius: 50%;
    box-shadow: 0 0 18px currentColor, 0 0 6px #ffffff;
    border: 2px solid #ffffff;
    background: currentColor;
  }
  .sara-pill {
    padding: 4px 10px; border-radius: 999px;
    background: rgba(10, 12, 22, 0.86);
    border: 1px solid currentColor;
    color: #F8FAFC; font-size: 12px; font-weight: 600;
    letter-spacing: 0.01em; white-space: nowrap;
    box-shadow: 0 8px 24px rgba(0, 0, 0, 0.45);
    backdrop-filter: blur(12px);
  }
  .sara-ripple {
    position: fixed; width: 32px; height: 32px; margin: -16px 0 0 -16px;
    border-radius: 50%; border: 2px solid currentColor;
    animation: ripple 360ms ease-out forwards;
  }
  @keyframes ripple {
    from { transform: scale(0.4); opacity: 0.95; }
    to { transform: scale(2.1); opacity: 0; }
  }
</style>
</head>
<body>
<div id="stage"></div>
<script>
  const stage = document.getElementById("stage");
  const nodes = new Map();
  window.renderSaraCursors = function(cursors) {
    const alive = new Set();
    for (const c of cursors || []) {
      alive.add(c.id);
      let el = nodes.get(c.id);
      if (!el) {
        el = document.createElement("div");
        el.className = "sara-cursor";
        el.innerHTML = '<div class="sara-pointer"></div><div class="sara-pill"></div>';
        stage.appendChild(el);
        nodes.set(c.id, el);
      }
      el.style.color = c.color || "#22D3EE";
      el.style.transform = "translate3d(" + Math.round(c.x) + "px," + Math.round(c.y) + "px,0)";
      const pill = el.querySelector(".sara-pill");
      pill.textContent = c.label || c.id;
      pill.style.display = c.label ? "block" : "none";
      if (c.state === "clicking") {
        const rip = document.createElement("div");
        rip.className = "sara-ripple";
        rip.style.color = c.color || "#22D3EE";
        rip.style.left = Math.round(c.x + 9) + "px";
        rip.style.top = Math.round(c.y + 9) + "px";
        stage.appendChild(rip);
        setTimeout(() => rip.remove(), 380);
      }
    }
    for (const [id, el] of nodes.entries()) {
      if (!alive.has(id)) {
        el.remove();
        nodes.delete(id);
      }
    }
  };
</script>
</body>
</html>`;
}

module.exports = {
  MultiCursorSwarmController,
  buildOverlayHtml,
  DEFAULT_PALETTE,
};
