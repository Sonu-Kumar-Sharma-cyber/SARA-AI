const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const ROOT = path.resolve(__dirname, "..");

test("app/main.js passes physTarget (not logical DIP last) to driver.click", () => {
  const src = fs.readFileSync(path.join(ROOT, "app", "main.js"), "utf8");
  assert.match(src, /await\s+driver\.click\(\s*physTarget,/);
  assert.doesNotMatch(src, /await\s+driver\.click\(\s*last,/);
});

test("app/native.js sets Windows DPI awareness, snaps click to p, and implements async drag()", () => {
  const src = fs.readFileSync(path.join(ROOT, "app", "native.js"), "utf8");
  assert.match(src, /SetProcessDpiAwarenessContext/);
  assert.match(src, /async\s+drag\(points/);
  assert.match(src, /windowsClick\(p,|move\(Math\.round\(Number\(p\.x\)\)/);
});

test("Multi-Cursor Swarm is wired end-to-end across overlay.html, overlay.js, preload.js, sara-preload.js, main.js", () => {
  const ovh = fs.readFileSync(path.join(ROOT, "app", "overlay.html"), "utf8");
  const ovj = fs.readFileSync(path.join(ROOT, "app", "overlay.js"), "utf8");
  const pre = fs.readFileSync(path.join(ROOT, "app", "preload.js"), "utf8");
  const spre = fs.readFileSync(path.join(ROOT, "app", "sara-preload.js"), "utf8");
  const main = fs.readFileSync(path.join(ROOT, "app", "main.js"), "utf8");

  assert.match(ovh, /id="saraMultiCursorLayer"/);
  assert.match(ovj, /sky\.on\("multi-cursor",\s*handleMultiCursorEvent\)/);
  assert.match(pre, /"multi-cursor"/);
  assert.match(pre, /"sara:multi-cursor-demo"/);
  assert.match(pre, /"sara:paint-shape"/);
  assert.match(spre, /"sara:multi-cursor-demo"/);
  assert.match(spre, /"sara:paint-shape"/);
  assert.match(main, /ipcMain\.handle\("sara:multi-cursor-demo"/);
  assert.match(main, /ipcMain\.handle\("sara:paint-shape"/);
});

test("Flagship v10 UI exposes Multi-Cursor Swarm and Live Paint controls", () => {
  const html = fs.readFileSync(path.join(ROOT, "app", "sara.html"), "utf8");
  const view = fs.readFileSync(path.join(ROOT, "app", "sara-view.js"), "utf8");
  assert.match(html, /id="v10MultiCursorBtn"/);
  assert.match(html, /id="v10PaintShape"/);
  assert.match(html, /id="v10PaintBtn"/);
  assert.match(view, /sara:multi-cursor-demo/);
  assert.match(view, /sara:paint-shape/);
});
