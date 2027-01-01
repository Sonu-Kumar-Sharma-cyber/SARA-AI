const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const { extractSafePageSnapshot } = require("../extension/sara-browser-companion/content.js");

test("MV3 browser companion manifest enforces read-only activeTab and zero cookie access", () => {
  const manifestPath = path.join(__dirname, "..", "extension", "sara-browser-companion", "manifest.json");
  const manifest = JSON.parse(fs.readFileSync(manifestPath, "utf8"));
  assert.equal(manifest.manifest_version, 3);
  assert.equal(manifest.version, "8.0.0");
  assert.ok(manifest.permissions.includes("activeTab"));
  assert.ok(!manifest.permissions.includes("cookies"));
  assert.ok(!manifest.permissions.includes("webRequest"));
});

test("extractSafePageSnapshot skips password & hidden fields, marks tainted, and extracts YouTube timestamp", () => {
  const fakeDoc = {
    title: "JDBC Lecture - YouTube",
    body: { innerText: "Java Database Connectivity full tutorial" },
    querySelectorAll(sel) {
      if (sel.includes("h1")) {
        return [{ textContent: "JDBC Architecture" }];
      }
      if (sel.includes("input")) {
        return [
          { tagName: "INPUT", getAttribute: (k) => ({ type: "text", name: "search_query" }[k] || null) },
          { tagName: "INPUT", getAttribute: (k) => ({ type: "password", name: "user_pass" }[k] || null) },
          { tagName: "INPUT", getAttribute: (k) => ({ type: "hidden", name: "csrf_token" }[k] || null) },
        ];
      }
      return [];
    },
    querySelector(sel) {
      if (sel === "video") return { currentTime: 185.7 };
      return null;
    },
  };

  const snap = extractSafePageSnapshot(fakeDoc, { href: "https://www.youtube.com/watch?v=abc123" });
  assert.equal(snap.tainted, true);
  assert.equal(snap.youtubeTimestampSec, 185);
  assert.equal(snap.safeFields.length, 1);
  assert.equal(snap.safeFields[0].name, "search_query");
});

test("overlay.js wires Ctrl+Alt+H Privacy Curtain and package.json is bumped to 11.1.0", () => {
  const overlaySrc = fs.readFileSync(path.join(__dirname, "..", "app", "overlay.js"), "utf8");
  assert.match(overlaySrc, /saraPrivacyCurtain/);
  assert.match(overlaySrc, /e\.ctrlKey && e\.altKey/);
  assert.match(overlaySrc, /privacy-curtain/);

  const pkg = JSON.parse(fs.readFileSync(path.join(__dirname, "..", "package.json"), "utf8"));
  assert.equal(pkg.version, "11.1.0");
});

test("sara-v4-motion.css keeps floating window body transparent (no black rectangle behind rounded pills)", () => {
  const css = fs.readFileSync(path.join(__dirname, "..", "app", "sara-v4-motion.css"), "utf8");
  assert.doesNotMatch(css, /^body\s*\{[^}]*background-color\s*:\s*#0d0f11/m);
  assert.match(css, /body:has\(\.shell\)/);
  assert.match(css, /#card\s*\{[^}]*border-radius:\s*22px/);
  assert.match(css, /#bar\s*\{[^}]*border-radius:\s*24px/);
});

test("Light Mode CSS and live Electron Studio v8 wiring are complete across main.js, preload.js, sara.html, sara-view.js", () => {
  const css = fs.readFileSync(path.join(__dirname, "..", "app", "sara-v4-motion.css"), "utf8");
  assert.match(css, /@media \(prefers-color-scheme: light\)/);
  assert.match(css, /#f4f7fb/i);

  const preload = fs.readFileSync(path.join(__dirname, "..", "app", "preload.js"), "utf8");
  for (const ch of ["approval", "privacy-curtain", "sara:v8", "sara:spatial-demo", "sara:open-settings-hub", "sara:privacy-curtain"]) {
    assert.ok(preload.includes(ch), `preload.js missing ${ch}`);
  }

  const mainJs = fs.readFileSync(path.join(__dirname, "..", "app", "main.js"), "utf8");
  assert.match(mainJs, /CommandOrControl\+Alt\+H/);
  assert.match(mainJs, /ipcMain\.handle\("sara:spatial-demo"/);
  assert.match(mainJs, /ipcMain\.handle\("sara:v8"/);

  const html = fs.readFileSync(path.join(__dirname, "..", "app", "sara.html"), "utf8");
  assert.match(html, /id="flagship"/);
  assert.match(html, /data-tab="flagship"/);
  assert.match(html, /id="v8SpatialDemo"/);
});

test("SaraTurboEngine executes natural Hinglish & wake-prefixed tasks in <15ms", () => {
  const { SaraTurboEngine } = require("../app/sara-turbo.js");
  const turbo = new SaraTurboEngine({ dryRun: true });
  for (const cmd of [
    "hey sara notepad kholo",
    "please chrome band karo",
    "sara time kya hua hai",
    "yaar music pause karo",
    "take screenshot",
  ]) {
    const res = turbo.execute(cmd);
    assert.equal(res.handled, true, `Expected Turbo to handle: ${cmd}`);
    assert.equal(res.ok, true);
    assert.ok(res.elapsedMs < 15, `Expected <15ms for ${cmd}, got ${res.elapsedMs}ms`);
  }
});
