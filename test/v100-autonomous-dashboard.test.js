const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const root = path.resolve(__dirname, "..");

test("SARA v10.0 Autonomous Operator Dashboard & IPC wiring exist across main.js, preload, sara.html, sara-view.js", () => {
  const pkg = JSON.parse(fs.readFileSync(path.join(root, "package.json"), "utf8"));
  assert.ok(Number(pkg.version.split(".")[0]) >= 10, `Expected SARA major version >= 10, got ${pkg.version}`);

  const mainJs = fs.readFileSync(path.join(root, "app", "main.js"), "utf8");
  assert.match(mainJs, /ipcMain\.handle\("sara:v10"/);

  const preload = fs.readFileSync(path.join(root, "app", "preload.js"), "utf8");
  assert.match(preload, /"sara:v10"/);

  const saraPreload = fs.readFileSync(path.join(root, "app", "sara-preload.js"), "utf8");
  assert.match(saraPreload, /"sara:v10"/);
  assert.match(saraPreload, /v10:\s*\(payload\)/);

  const saraHtml = fs.readFileSync(path.join(root, "app", "sara.html"), "utf8");
  assert.match(saraHtml, /id="v10ObjectiveInput"/);
  assert.match(saraHtml, /id="v10StatusBadge"/);
  assert.match(saraHtml, /id="v10RunBtn"/);
  assert.match(saraHtml, /id="v10ApproveBtn"/);
  assert.match(saraHtml, /data-v10-mode="delegated_project"/);

  const saraView = fs.readFileSync(path.join(root, "app", "sara-view.js"), "utf8");
  assert.match(saraView, /v10_autonomy_run/);
  assert.match(saraView, /v10_autonomy_approve/);
  assert.match(saraView, /v10_proactive_scan/);
});
