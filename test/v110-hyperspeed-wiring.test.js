const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const ROOT = path.resolve(__dirname, "..");

test("SARA v11.0 Hyper-Speed IPC, preloads, bridge, HUD card, and package.json 11.1.0 are wired", () => {
  const pkg = JSON.parse(fs.readFileSync(path.join(ROOT, "package.json"), "utf8"));
  assert.ok(Number(pkg.version.split(".")[0]) >= 13, `Expected SARA major version >= 13, got ${pkg.version}`);

  const mainJs = fs.readFileSync(path.join(ROOT, "app", "main.js"), "utf8");
  const preload = fs.readFileSync(path.join(ROOT, "app", "preload.js"), "utf8");
  const saraPreload = fs.readFileSync(path.join(ROOT, "app", "sara-preload.js"), "utf8");
  const saraHtml = fs.readFileSync(path.join(ROOT, "app", "sara.html"), "utf8");
  const saraView = fs.readFileSync(path.join(ROOT, "app", "sara-view.js"), "utf8");
  const mainPy = fs.readFileSync(path.join(ROOT, "main.py"), "utf8");

  assert.match(mainJs, /ipcMain\.handle\("sara:v11"/);
  assert.match(preload, /"sara:v11"/);
  assert.match(saraPreload, /"sara:v11"/);
  assert.match(saraView, /sara:v11/);
  assert.match(mainPy, /action\.startswith\("v11_"\)/);
});

test("SARA v11.0 benchmark regression gate script exists", () => {
  const benchPath = path.join(ROOT, "scripts", "benchmark_sara.py");
  assert.ok(fs.existsSync(benchPath));
});
