const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const {
  getWindowsBackdropOptions,
  physicalToLogicalPoint,
  clampSpatialCard,
} = require("../app/dpi-calibration");
const { createBridgeWatchdog } = require("../app/sara-brain-bridge");

test("getWindowsBackdropOptions selects native Acrylic on Windows 11 22H2+ and transparent fallback on Windows 10", () => {
  const win11 = getWindowsBackdropOptions("10.0.22631", true);
  assert.equal(win11.backgroundMaterial, "acrylic");
  assert.equal(win11.fallbackGlass, false);

  const win10 = getWindowsBackdropOptions("10.0.19045", true);
  assert.equal(win10.transparent, true);
  assert.equal(win10.fallbackGlass, true);
});

test("physicalToLogicalPoint calibrates mixed-DPI multi-monitor coordinates with negative offsets", () => {
  const displays = [
    { id: 1, scaleFactor: 1.25, bounds: { x: 0, y: 0, width: 1920, height: 1080 } },
    { id: 2, scaleFactor: 1.5, bounds: { x: -1280, y: 0, width: 1280, height: 720 } },
  ];
  const pPrimary = physicalToLogicalPoint(1250, 625, displays);
  assert.equal(pPrimary.displayId, 1);
  assert.equal(pPrimary.x, 1000);
  assert.equal(pPrimary.y, 500);

  const pLeft = physicalToLogicalPoint(-1500, 300, displays);
  assert.equal(pLeft.displayId, 2);
  assert.equal(pLeft.x, -1000);
  assert.equal(pLeft.y, 200);
});

test("clampSpatialCard flips left near right screen edge so answer cards never clip", () => {
  const rightFit = clampSpatialCard(200, 200, 320, 120, 1920, 1080);
  assert.equal(rightFit.side, "right");

  const leftFlip = clampSpatialCard(1820, 1040, 320, 120, 1920, 1080);
  assert.equal(leftFlip.side, "left");
  assert.ok(leftFlip.x >= 16 && leftFlip.x + 320 <= 1920);
  assert.ok(leftFlip.y >= 16 && leftFlip.y + 120 <= 1080);
});

test("createBridgeWatchdog bounds restarts and stops cleanly", () => {
  const states = [];
  const wd = createBridgeWatchdog(() => {}, {
    maxRestarts: 2,
    baseDelayMs: 5000,
    onState: (s) => states.push(s.status),
  });
  assert.equal(wd.scheduleRestart("crash1"), true);
  assert.equal(wd.scheduleRestart("crash2"), true);
  assert.equal(wd.scheduleRestart("crash3"), false);
  assert.deepEqual(states, ["restarting", "restarting", "exhausted"]);
  wd.stop();
});

test("Settings Hub UI and NSIS data-retention packaging config exist", () => {
  const root = path.resolve(__dirname, "..");
  const hub = fs.readFileSync(path.join(root, "app", "settings-hub.html"), "utf8");
  assert.match(hub, /SARA Settings &amp; Guardian Diagnostics Hub/);
  assert.match(hub, /INR 0 Daily Quota Guard/);
  assert.match(hub, /Guardian Hash-Chained Audit Ledger/);

  const pkg = JSON.parse(fs.readFileSync(path.join(root, "package.json"), "utf8"));
  assert.equal(pkg.version, "10.0.0");
  assert.equal(pkg.build.nsis.deleteAppDataOnUninstall, false);
});
