// SARA Spatial Overlay — Precision Split-Blade Pointer, Wrist-Curved Glide,
// Cursor-Attached Spatial Answer Callout, and Spotlight/Ring/Underline/Box Marks.
// Zero idle animation loops so CPU stays at 0% when SARA is idle.
if (!/Mac/.test(navigator.platform))
  document.documentElement.classList.add("win");

const marksRoot = document.getElementById("saraMarks") || document.body;
const cursorEl = document.getElementById("saraCursor");
const cursorBadgeEl = document.getElementById("saraCursorBadge");
const cursorTextEl = document.getElementById("saraCursorText");
const answerCardEl = document.getElementById("saraAnswerCard");
const ansTagTextEl = document.getElementById("saraAnsTagText");
const ansTitleEl = document.getElementById("saraAnsTitle");
const ansBodyEl = document.getElementById("saraAnsBody");
const ansSourceEl = document.getElementById("saraAnsSource");

const reducedMotion = window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches;
const trail = [...document.querySelectorAll(".cursorTrail")];

let cursorHideTimer = null;
let answerHideTimer = null;
let cursorAt = null;
let activeAnim = null;

function leaveTrail(fromX, fromY, toX, toY) {
  if (reducedMotion) return;
  const dist = Math.hypot(toX - fromX, toY - fromY);
  if (dist < 60) return;
  trail.forEach((dot, i) => {
    const t = (i + 1) / (trail.length + 1);
    // Slight wrist-arc offset matching the dual-axis glide curve
    const arc = Math.sin(t * Math.PI) * Math.min(18, dist * 0.045);
    const tx = Math.round(fromX + (toX - fromX) * t);
    const ty = Math.round(fromY + (toY - fromY) * t - arc);
    dot.style.left = tx + "px";
    dot.style.top = ty + "px";
    dot.classList.remove("moving");
    void dot.offsetWidth;
    dot.classList.add("moving");
  });
}

function hideAnswer() {
  if (!answerCardEl) return;
  answerCardEl.classList.remove("visible", "verified");
  if (answerHideTimer) {
    clearTimeout(answerHideTimer);
    answerHideTimer = null;
  }
}

function hideCursor() {
  cursorEl?.classList.remove("visible", "clicking");
  hideAnswer();
  cursorAt = null;
}

const place = (el, left, top, width, height) =>
  Object.assign(el.style, {
    left: left + "px",
    top: top + "px",
    width: width + "px",
    height: height + "px",
  });

function add(action) {
  const el = document.createElement("div");
  el.className = "mark " + action;
  marksRoot.append(el);
  return el;
}

function positionAnswerCard(anchorX, anchorY) {
  if (!answerCardEl) return;
  const pad = 16;
  const cardW = Math.min(340, answerCardEl.offsetWidth || 300);
  const cardH = answerCardEl.offsetHeight || 96;
  const preferRight = anchorX + 34 + cardW + pad < innerWidth;
  const lx = preferRight
    ? Math.min(innerWidth - cardW - pad, anchorX + 30)
    : Math.max(pad, anchorX - cardW - 22);
  const ly = Math.max(pad, Math.min(innerHeight - cardH - pad, anchorY - 12));
  answerCardEl.style.transform = `translate3d(${Math.round(lx)}px, ${Math.round(ly)}px, 0) scale(1)`;
}

function showSpatialAnswer(x, y, { title = "", body = "", source = "", tag = "SARA", verified = false, ttlMs = 14000 } = {}) {
  if (!answerCardEl || (!title && !body)) return;
  if (ansTagTextEl) ansTagTextEl.textContent = tag || "SARA";
  if (ansTitleEl) ansTitleEl.textContent = title || body;
  if (ansBodyEl) {
    if (body && title) {
      ansBodyEl.textContent = body;
      ansBodyEl.hidden = false;
    } else {
      ansBodyEl.hidden = true;
    }
  }
  if (ansSourceEl) {
    if (source) {
      ansSourceEl.textContent = source;
      ansSourceEl.hidden = false;
    } else {
      ansSourceEl.hidden = true;
    }
  }
  answerCardEl.classList.toggle("verified", Boolean(verified));
  if (cursorBadgeEl) cursorBadgeEl.style.display = "none";
  positionAnswerCard(x, y);
  answerCardEl.classList.add("visible");
  if (answerHideTimer) clearTimeout(answerHideTimer);
  answerHideTimer = setTimeout(() => {
    hideAnswer();
    if (cursorBadgeEl) cursorBadgeEl.style.display = "";
  }, ttlMs);
}

function moveSaraCursor(x, y, label = "SARA", clicking = false) {
  if (!cursorEl) return 0;
  const cx = Math.max(4, Math.min(innerWidth - 6, Math.round(x)));
  const cy = Math.max(4, Math.min(innerHeight - 6, Math.round(y)));
  if (cursorTextEl) cursorTextEl.textContent = label || "SARA";

  const from = cursorAt || { x: Math.max(4, cx - 40), y: Math.max(4, cy - 20) };
  const dist = Math.hypot(cx - from.x, cy - from.y);
  const dur = reducedMotion ? 1 : Math.round(Math.max(190, Math.min(680, 190 + dist * 0.34)));

  if (activeAnim) {
    try { activeAnim.cancel(); } catch {}
    activeAnim = null;
  }

  // Offset by -4,-4 so the split-blade SVG tip (4,4) lands on the exact target pixel
  const tx = cx - 4;
  const ty = cy - 4;
  const fx = from.x - 4;
  const fy = from.y - 4;

  if (!reducedMotion && cursorAt && dist > 6) {
    // Wrist-curved arc via mid-keyframe perpendicular bend
    const mx = Math.round((fx + tx) / 2);
    const my = Math.round((fy + ty) / 2 - Math.min(22, dist * 0.055));
    activeAnim = cursorEl.animate(
      [
        { transform: `translate3d(${fx}px, ${fy}px, 0)` },
        { transform: `translate3d(${mx}px, ${my}px, 0)`, offset: 0.45 },
        { transform: `translate3d(${tx}px, ${ty}px, 0)` },
      ],
      { duration: dur, easing: "cubic-bezier(0.22, 1, 0.36, 1)", fill: "forwards" },
    );
    activeAnim.onfinish = () => {
      cursorEl.style.transform = `translate3d(${tx}px, ${ty}px, 0)`;
      activeAnim = null;
    };
    leaveTrail(from.x, from.y, cx, cy);
  } else {
    cursorEl.style.transform = `translate3d(${tx}px, ${ty}px, 0)`;
  }

  cursorEl.classList.add("visible");
  cursorAt = { x: cx, y: cy };

  if (clicking) {
    setTimeout(() => {
      cursorEl.classList.add("clicking");
      setTimeout(() => cursorEl.classList.remove("clicking"), 180);
    }, Math.min(dur, 240));
  }

  if (cursorHideTimer) clearTimeout(cursorHideTimer);
  cursorHideTimer = setTimeout(hideCursor, 25000);
  return dur;
}

function drawSpotlight(x, y, w, h) {
  const el = add("spotlight");
  const pad = 12;
  const rx = Math.max(0, x - pad);
  const ry = Math.max(0, y - pad);
  const rw = Math.max(24, w + pad * 2);
  const rh = Math.max(24, h + pad * 2);
  el.innerHTML = `
    <svg width="100%" height="100%" viewBox="0 0 ${innerWidth} ${innerHeight}" preserveAspectRatio="none">
      <defs>
        <mask id="saraSpotMask">
          <rect width="100%" height="100%" fill="white"/>
          <rect x="${rx}" y="${ry}" width="${rw}" height="${rh}" rx="12" fill="black"/>
        </mask>
      </defs>
      <rect width="100%" height="100%" fill="rgba(13, 15, 17, 0.58)" mask="url(#saraSpotMask)"/>
      <rect x="${rx}" y="${ry}" width="${rw}" height="${rh}" rx="12" fill="none" stroke="#80DBED" stroke-width="2"/>
    </svg>
  `;
  return el;
}

function drawBox(el, x, y, w, h) {
  const edge = 4;
  const left = Math.max(edge, x - 10);
  const top = Math.max(edge, y - 10);
  const right = Math.min(innerWidth - edge, x + w + 10);
  const bottom = Math.min(innerHeight - edge, y + h + 10);
  place(el, left, top, Math.max(0, right - left), Math.max(0, bottom - top));
}

function drawLine(el, x, y, w, h) {
  place(el, x, y, w, h);
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("width", "100%");
  svg.setAttribute("height", "100%");
  svg.innerHTML = '<line x2="100%" y2="100%" stroke="#80DBED" stroke-width="2.2"/>';
  el.append(svg);
}

sky.on("clear", () => {
  marksRoot.replaceChildren();
  hideCursor();
  if (cursorHideTimer) {
    clearTimeout(cursorHideTimer);
    cursorHideTimer = null;
  }
});

sky.on("mark", (s) => {
  if (!s || typeof s !== "object") return;

  // Spatial answer card attached directly to SARA's cursor
  if (s.action === "answer") {
    const x = s.x ?? (cursorAt ? cursorAt.x : Math.round(innerWidth * 0.5));
    const y = s.y ?? (cursorAt ? cursorAt.y : Math.round(innerHeight * 0.25));
    const dur = moveSaraCursor(x, y, s.tag || "SARA", false);
    setTimeout(() => {
      showSpatialAnswer(x, y, {
        title: s.title || s.text || "",
        body: s.body || s.detail || "",
        source: s.source || "",
        tag: s.tag || "SARA",
        verified: Boolean(s.verified),
        ttlMs: s.ttlMs || 14000,
      });
    }, Math.min(dur, 260));
    return;
  }

  // SARA Precision Pointer glide / guide event
  if (s.action === "cursor") {
    const dur = moveSaraCursor(s.x, s.y, s.label || "SARA", Boolean(s.clicking));
    if (s.answer || s.detail) {
      setTimeout(() => {
        showSpatialAnswer(s.x, s.y, {
          title: s.label || "SARA",
          body: s.answer || s.detail,
          source: s.source || "",
          verified: Boolean(s.verified),
        });
      }, Math.min(dur, 260));
    }
    if (s.guide) {
      const ring = add("ring");
      place(ring, s.x - 26, s.y - 26, 52, 52);
      setTimeout(() => ring.remove(), 2200);
    }
    return;
  }

  if (s.action === "pulse") {
    moveSaraCursor(s.x, s.y, s.label || "SARA · Clicking", true);
    const ring = add("pulse");
    place(ring, s.x - 22, s.y - 22, 44, 44);
    ring.animate(
      [
        { transform: "scale(.35)", opacity: 1 },
        { transform: "scale(1.45)", opacity: 0 },
      ],
      { duration: 300, easing: "cubic-bezier(0.16, 1, 0.3, 1)", fill: "forwards" },
    ).onfinish = () => ring.remove();
    return;
  }

  if (s.action === "numbers") {
    marksRoot.replaceChildren();
    for (const [i, { x, y }] of s.points.entries()) {
      const badge = add("number");
      badge.style.left = x + "px";
      badge.style.top = y + "px";
      badge.textContent = String(i + 1);
    }
    return;
  }

  const x = (s.x * innerWidth) / 1000;
  const y = (s.y * innerHeight) / 1000;
  const w = ((s.w || 0) * innerWidth) / 1000;
  const h = ((s.h || 0) * innerHeight) / 1000;

  if (s.action === "spotlight") {
    drawSpotlight(x, y, w, h);
    moveSaraCursor(x + w / 2, y + h / 2, s.label || "SARA · Focus", false);
    if (s.text) showSpatialAnswer(x + w, y, { title: s.text, body: s.detail || "", verified: Boolean(s.verified) });
    return;
  }

  const el = add(s.action);
  moveSaraCursor(
    x,
    y,
    s.text ? `SARA · ${String(s.text).slice(0, 26)}` : "SARA · Guiding",
    false,
  );
  if (s.action === "label") {
    place(el, x, y, 0, 0);
    if (s.text) showSpatialAnswer(x, y, { title: s.text, body: s.detail || "", verified: Boolean(s.verified) });
    return placeLabel(el, s);
  }
  if (s.action === "line") drawLine(el, x, y, w, h);
  else if (s.action === "underline") place(el, x - 2, y + h + 3, Math.max(24, w + 4), 3);
  else drawBox(el, x, y, w, h);
  if (s.text) {
    placeCaption(el, s.text);
    showSpatialAnswer(x + w, y, { title: s.text, body: s.detail || "", verified: Boolean(s.verified) });
  }
});

const approvalPillEl = document.getElementById("saraApprovalPill");
const aprSummaryEl = document.getElementById("saraAprSummary");
const aprReasonEl = document.getElementById("saraAprReason");
const aprAllowBtn = document.getElementById("saraAprAllow");
const aprDenyBtn = document.getElementById("saraAprDeny");
let activeApprovalId = null;

function resolveSpatialApproval(approved) {
  if (!activeApprovalId) return;
  const id = activeApprovalId;
  activeApprovalId = null;
  approvalPillEl?.classList.remove("visible");
  if (typeof sky !== "undefined" && typeof sky.send === "function") {
    sky.send("approval-decision", { approvalId: id, approved: Boolean(approved) });
  }
}

aprAllowBtn?.addEventListener("click", () => resolveSpatialApproval(true));
aprDenyBtn?.addEventListener("click", () => resolveSpatialApproval(false));
window.addEventListener("keydown", (e) => {
  if (!activeApprovalId) return;
  if (e.key === "y" || e.key === "Y") resolveSpatialApproval(true);
  else if (e.key === "n" || e.key === "N" || e.key === "Escape") resolveSpatialApproval(false);
});

sky.on("approval", (a) => {
  if (!a || !approvalPillEl) return;
  activeApprovalId = a.approvalId || a.id || "apr_pending";
  if (aprSummaryEl) aprSummaryEl.textContent = a.summary || a.capability || "Approve action?";
  if (aprReasonEl) aprReasonEl.textContent = a.reason || "Requires owner confirmation.";
  const ax = a.x ?? (cursorAt ? cursorAt.x : Math.round(innerWidth * 0.5));
  const ay = a.y ?? (cursorAt ? cursorAt.y : Math.round(innerHeight * 0.28));
  moveSaraCursor(ax, ay, "SARA · Approval", false);
  const lx = Math.max(16, Math.min(innerWidth - 356, ax + 26));
  const ly = Math.max(16, Math.min(innerHeight - 150, ay - 10));
  approvalPillEl.style.transform = `translate3d(${Math.round(lx)}px, ${Math.round(ly)}px, 0) scale(1)`;
  approvalPillEl.classList.add("visible");
});

// --- SARA v8.0 Privacy Curtain (Ctrl+Alt+H Panic Hide / Screen-Share Guard) ---
let saraPrivacyCurtain = false;
function setSaraPrivacyCurtain(active) {
  saraPrivacyCurtain = Boolean(active);
  const targets = [
    document.getElementById("saraCursor"),
    document.getElementById("saraAnswerCard"),
    document.getElementById("saraApprovalPill"),
    document.getElementById("saraMarks"),
    document.getElementById("saraMultiCursorLayer"),
    document.getElementById("saraSpotlight"),
  ];
  for (const el of targets) {
    if (!el) continue;
    el.style.visibility = saraPrivacyCurtain ? "hidden" : "";
    el.dataset.privacyHidden = saraPrivacyCurtain ? "1" : "0";
  }
  if (typeof sky !== "undefined" && typeof sky.send === "function") {
    sky.send("privacy-curtain-changed", { active: saraPrivacyCurtain });
  }
}

window.addEventListener("keydown", (e) => {
  if (e.ctrlKey && e.altKey && (e.key === "h" || e.key === "H")) {
    e.preventDefault();
    setSaraPrivacyCurtain(!saraPrivacyCurtain);
  }
});

if (typeof sky !== "undefined" && typeof sky.on === "function") {
  sky.on("privacy-curtain", (payload) => {
    setSaraPrivacyCurtain(Boolean(payload && payload.active));
  });
}


// --- SARA v10.1 Live Multi-Cursor Swarm Renderer ---
const multiCursorLayer = document.getElementById("saraMultiCursorLayer");
const swarmCursors = new Map();
const SWARM_PALETTE = ["#80DBED", "#A78BFA", "#34D399", "#F5B85C"];

function ensureSwarmCursor(id, color, label) {
  if (!multiCursorLayer) return null;
  if (swarmCursors.has(id)) {
    const rec = swarmCursors.get(id);
    if (label && rec.badge) rec.badge.textContent = label;
    return rec;
  }
  const c = color || SWARM_PALETTE[swarmCursors.size % SWARM_PALETTE.length];
  const el = document.createElement("div");
  el.className = "saraSwarmCursor";
  el.style.setProperty("--swarm-color", c);
  el.innerHTML = `
    <svg class="saraSwarmBlade" viewBox="0 0 28 28" fill="none" style="filter:drop-shadow(0 0 7px ${c}) drop-shadow(0 2px 6px rgba(0,0,0,0.65))">
      <path d="M4 4 L12.5 23 L14.5 15 L4 4 Z" fill="#F1F6F9"/>
      <path d="M4 4 L23 12.5 L15 14.5 L4 4 Z" fill="${c}"/>
    </svg>
    <div class="saraSwarmBadge">${String(label || id)}</div>
  `;
  multiCursorLayer.appendChild(el);
  const rec = { el, badge: el.querySelector(".saraSwarmBadge"), color: c, timer: null };
  swarmCursors.set(id, rec);
  return rec;
}

function clearSwarmCursors() {
  for (const rec of swarmCursors.values()) {
    if (rec.timer) clearTimeout(rec.timer);
    rec.el.remove();
  }
  swarmCursors.clear();
  if (multiCursorLayer) multiCursorLayer.replaceChildren();
}

function handleMultiCursorEvent(evt) {
  if (!evt || typeof evt !== "object") return;
  const type = String(evt.type || "move");
  if (type === "clear") {
    clearSwarmCursors();
    return;
  }
  const id = String(evt.id || "c1");
  if (type === "done" || type === "remove") {
    const rec = swarmCursors.get(id);
    if (rec) {
      rec.el.classList.remove("visible");
      setTimeout(() => {
        rec.el.remove();
        swarmCursors.delete(id);
      }, 220);
    }
    return;
  }
  const rec = ensureSwarmCursor(id, evt.color, evt.label || id);
  if (!rec) return;
  const x = Math.max(4, Math.min(innerWidth - 6, Math.round(Number(evt.x ?? 0))));
  const y = Math.max(4, Math.min(innerHeight - 6, Math.round(Number(evt.y ?? 0))));
  rec.el.style.transform = `translate3d(${x - 4}px, ${y - 4}px, 0)`;
  rec.el.classList.add("visible");
  if (type === "click") {
    rec.el.classList.add("clicking");
    setTimeout(() => rec.el.classList.remove("clicking"), 180);
    const rip = document.createElement("div");
    rip.className = "saraSwarmRipple";
    rip.style.setProperty("--swarm-color", rec.color);
    rip.style.left = x + "px";
    rip.style.top = y + "px";
    multiCursorLayer?.appendChild(rip);
    setTimeout(() => rip.remove(), 380);
  }
  if (rec.timer) clearTimeout(rec.timer);
  rec.timer = setTimeout(() => {
    rec.el.classList.remove("visible");
    setTimeout(() => {
      rec.el.remove();
      swarmCursors.delete(id);
    }, 220);
  }, Number(evt.ttlMs || 10000));
}

if (typeof sky !== "undefined" && typeof sky.on === "function") {
  sky.on("multi-cursor", handleMultiCursorEvent);
}
