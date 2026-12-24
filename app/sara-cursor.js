// SARA cursor companion: lightweight pixel arrow with smooth spring-follow & expressive states.
// Ported and adapted from Roamies (https://github.com/KenKaiii/Roamies), by Ken Kai,
// showcase/roamies/10-dither.js (cursor form) and 12-sidekick.js (colours).
// SPDX-License-Identifier: AGPL-3.0-only. See licenses/ROAMIES-AGPL-3.0.txt.
// Updated for SARA v3.0: spring-follow interpolation, idle/thinking/working/happy states, settings toggle.
(() => {
  const ARROW = [
    "o", "oo", "o#o", "o##o", "o###o", "o####o", "o#####o", "o######o",
    "o#######o", "o#####ooo", "o##o##o", "o#oo##o", "oo  o##o", "    o##o", "     oo",
  ];
  // Obsidian-cyan-lavender palette harmonized with SARA v3.0 glass UI
  const PAL = ["#070b18", "#3a458c", "#5b8cff", "#52e5ff", "#e8fbff"];
  const BAYER = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5];
  const P = 3;

  function create(canvas, opts = {}) {
    const ratio = window.devicePixelRatio || 1;
    canvas.width = 10 * P * ratio;
    canvas.height = ARROW.length * P * ratio;
    canvas.style.width = 10 * P + "px";
    canvas.style.height = ARROW.length * P + "px";
    const ctx = canvas.getContext("2d");
    ctx.scale(ratio, ratio);

    let timer = null;
    let enabled = opts.enabled !== false;
    let state = "idle"; // idle | thinking | working | happy
    let happyUntil = 0;
    let blinkAt = 0;
    let curX = 0, curY = 0, targetX = 0, targetY = 0;
    let frame = 0;

    const dot = (c, r, level, solid) => {
      ctx.fillStyle = PAL[level];
      ctx.fillRect(c * P, r * P, solid ? P : P - 0.5, solid ? P : P - 0.5);
    };

    function draw() {
      if (!enabled) {
        ctx.clearRect(0, 0, canvas.width, canvas.height);
        return;
      }
      frame += 1;
      const now = performance.now();
      if (now > blinkAt + 140) blinkAt = now + 1800 + Math.random() * 2600;
      const blink = now >= blinkAt;
      const happy = state === "happy" || now < happyUntil;
      const shimmer = state === "working" || state === "thinking" ? Math.sin(frame * 0.35) * 0.14 : 0;

      // Smooth low-CPU spring follow if canvas is positioned as a companion overlay
      curX += (targetX - curX) * 0.22;
      curY += (targetY - curY) * 0.22;
      if (canvas.dataset && canvas.dataset.follow === "true") {
        canvas.style.transform = `translate3d(${Math.round(curX)}px, ${Math.round(curY)}px, 0)`;
      }

      ctx.clearRect(0, 0, canvas.width, canvas.height);
      ARROW.forEach((row, r) => {
        for (let c = 0; c < row.length; c++) {
          if (row[c] === "o") dot(c, r, 0, true);
          if (row[c] !== "#") continue;
          const rim = row[c - 1] === "o" || ARROW[r - 1]?.[c] === "o";
          const v = rim ? 1 : 0.78 - (r + c) * 0.018 + shimmer;
          const threshold = (BAYER[(r % 4) * 4 + (c % 4)] + 0.5) / 16;
          dot(c, r, Math.max(2, Math.min(4, Math.floor(v * 4 + threshold * 0.9))));
        }
      });

      for (const c of [2, 4]) {
        if (happy) dot(c, 6, 0, true);
        else if (blink) dot(c, 7, 0, true);
        else (dot(c, 6, 0, true), dot(c, 7, 0, true));
      }
      if (happy) (dot(2, 8, 0, true), dot(3, 9, 0, true), dot(4, 8, 0, true));
    }

    return {
      // Capped at ~15fps (66ms) to stay ultra-light on Intel HD 5500 / Core i3 laptops.
      start() {
        draw();
        timer ??= setInterval(draw, 16); // 60fps RTX smooth mode
      },
      stop() {
        clearInterval(timer);
        timer = null;
      },
      click() {
        happyUntil = performance.now() + 700;
        draw();
      },
      follow(x, y) {
        targetX = Number(x) || 0;
        targetY = Number(y) || 0;
      },
      setState(next) {
        state = ["idle", "thinking", "working", "happy"].includes(next) ? next : "idle";
        draw();
      },
      setEnabled(flag) {
        enabled = Boolean(flag);
        canvas.style.opacity = enabled ? "1" : "0";
        draw();
      },
    };
  }
  window.SaraCursor = { create };
})();
