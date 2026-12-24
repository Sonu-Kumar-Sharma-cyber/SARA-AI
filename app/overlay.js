// SARA Overlay — Original Skydive-style Second Mouse Pointer + Click Ripple + Guide Highlights.
// Zero idle animation loops so CPU stays at 0% when SARA is idle.
if (!/Mac/.test(navigator.platform))
  document.documentElement.classList.add("win");

const marksRoot = document.getElementById("saraMarks") || document.body;
const cursorEl = document.getElementById("saraCursor");
const cursorTextEl = document.getElementById("saraCursorText");
let cursorHideTimer = null;
const trail = [...document.querySelectorAll(".cursorTrail")];
let cursorAt = null;

function leaveTrail(x, y) {
  if (cursorAt && Math.hypot(x - cursorAt.x, y - cursorAt.y) > 55) {
    trail.forEach((dot, i) => {
      const t = (i + 1) / (trail.length + 1);
      const tx = Math.round(cursorAt.x + (x - cursorAt.x) * t);
      const ty = Math.round(cursorAt.y + (y - cursorAt.y) * t);
      dot.style.transform = `translate3d(${tx}px, ${ty}px, 0)`;
      dot.classList.remove("moving");
      void dot.offsetWidth;
      dot.classList.add("moving");
    });
  }
  cursorAt = { x, y };
}

function hideCursor() {
  cursorEl?.classList.remove("visible", "clicking");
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

function moveSaraCursor(x, y, label = "SARA", clicking = false) {
  if (!cursorEl) return;
  const cx = Math.max(0, Math.min(innerWidth - 2, Math.round(x)));
  const cy = Math.max(0, Math.min(innerHeight - 2, Math.round(y)));
  if (cursorTextEl) cursorTextEl.textContent = label || "SARA";
  cursorEl.style.transform = `translate3d(${cx}px, ${cy}px, 0)`;
  cursorEl.classList.add("visible");
  leaveTrail(cx, cy);
  if (clicking) {
    cursorEl.classList.add("clicking");
    setTimeout(() => cursorEl.classList.remove("clicking"), 170);
  }
  if (cursorHideTimer) clearTimeout(cursorHideTimer);
  cursorHideTimer = setTimeout(hideCursor, 25000);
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
  svg.innerHTML = '<line x2="100%" y2="100%"/>';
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

  // SARA Second Mouse Pointer glide / guide event
  if (s.action === "cursor") {
    moveSaraCursor(s.x, s.y, s.label || "SARA", Boolean(s.clicking));
    if (s.guide) {
      const ring = add("cursorGuideRing");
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
        { transform: "scale(1.4)", opacity: 0 },
      ],
      { duration: 280, easing: "ease-out", fill: "forwards" },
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

  const el = add(s.action);
  const x = (s.x * innerWidth) / 1000;
  const y = (s.y * innerHeight) / 1000;
  moveSaraCursor(
    x,
    y,
    s.text ? `SARA · ${String(s.text).slice(0, 26)}` : "SARA · Guiding",
    false,
  );
  if (s.action === "label") {
    place(el, x, y, 0, 0);
    return placeLabel(el, s);
  }
  const w = ((s.w || 0) * innerWidth) / 1000;
  const h = ((s.h || 0) * innerHeight) / 1000;
  if (s.action === "line") drawLine(el, x, y, w, h);
  else drawBox(el, x, y, w, h);
  if (s.text) placeCaption(el, s.text);
});
