"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { performance } = require("node:perf_hooks");

const ROOT = path.resolve(__dirname, "..");
const { Pointer } = require(path.join(ROOT, "app", "pointer.js"));
const { SaraTurboEngine } = require(path.join(ROOT, "app", "sara-turbo.js"));

test("Opensky Pointer.borrow() pins exact DPI pixel, clicks accurately, and restores user's mouse", async () => {
  let cursorLogical = { x: 100, y: 100 };
  const log = [];

  const mockDriver = {
    pressing: () => false,
    move(phys) {
      log.push(["move", phys.x, phys.y]);
      cursorLogical = { x: Math.round(phys.x / 1.5), y: Math.round(phys.y / 1.5) };
    },
    pin(phys) {
      log.push(["pin", phys.x, phys.y]);
    },
    unpin() {
      log.push(["unpin"]);
    },
    click(phys, btn, cnt) {
      log.push(["click", phys.x, phys.y, btn, cnt]);
    },
  };

  const ptr = new Pointer({
    driver: mockDriver,
    cursor: () => ({ ...cursorLogical }),
    toScreen: (p) => ({ x: Math.round(p.x * 1.5), y: Math.round(p.y * 1.5) }),
    delay: async () => {},
  });

  await ptr.borrow({ x: 850, y: 420 }, async () => {}, async (place) => {
    mockDriver.click(place, "left", 1);
  });

  // 1. Pinned at exact 150% physical pixel (1275, 630)
  assert.deepEqual(log.find((e) => e[0] === "pin"), ["pin", 1275, 630]);
  // 2. Clicked at exact physical pixel (1275, 630)
  assert.deepEqual(log.find((e) => e[0] === "click"), ["click", 1275, 630, "left", 1]);
  // 3. Unpinned after click
  assert.ok(log.some((e) => e[0] === "unpin"));
  // 4. User's real mouse immediately returned to original spot (100, 100 -> 150, 150)
  assert.deepEqual(cursorLogical, { x: 100, y: 100 });
});

test("app/main.js wires Opensky Pointer.borrow() by default and app/native.js has pin/unpin/drag/DPI", () => {
  const mainJs = fs.readFileSync(path.join(ROOT, "app", "main.js"), "utf8");
  const nativeJs = fs.readFileSync(path.join(ROOT, "app", "native.js"), "utf8");
  assert.match(mainJs, /require\("\.\/pointer"\)/);
  assert.match(mainJs, /saraPtr\.borrow\(/);
  assert.match(mainJs, /config\.saraRestoreMouse !== false/);
  assert.match(nativeJs, /SetProcessDpiAwarenessContext/);
  assert.match(nativeJs, /pin\(\{ x, y \}\)/);
  assert.match(nativeJs, /unpin\(\)/);
  assert.match(nativeJs, /async drag\(/);
  assert.ok(fs.existsSync(path.join(ROOT, "app", "controls", "windows-helper.cs")));
  assert.ok(fs.existsSync(path.join(ROOT, "app", "controls", "outcome.js")));
  assert.ok(fs.existsSync(path.join(ROOT, "app", "controls", "detail.js")));
});

test("Fast app opening covers direct Chrome/Edge/Firefox/Brave/VSCode/Spotify and matches in <1ms", () => {
  const wa = fs.readFileSync(path.join(ROOT, "app", "windows-apps.js"), "utf8");
  for (const appKey of ["chrome:", "edge:", "firefox:", "brave:", "vscode:", "spotify:", "whatsapp:"]) {
    assert.ok(wa.includes(appKey), `Missing fast direct-spawn entry ${appKey} in windows-apps.js`);
  }
  const turbo = new SaraTurboEngine();
  const queries = ["open chrome", "open yt music", "open github", "open youtube", "open notepad"];
  const t0 = performance.now();
  for (let i = 0; i < 100; i++) {
    for (const q of queries) {
      const m = turbo.match(q);
      assert.ok(m, `Expected fast match for: ${q}`);
    }
  }
  const avgMs = (performance.now() - t0) / (100 * queries.length);
  assert.ok(avgMs < 1.0, `Expected <1ms average fast-open match, got ${avgMs.toFixed(4)}ms`);
});
