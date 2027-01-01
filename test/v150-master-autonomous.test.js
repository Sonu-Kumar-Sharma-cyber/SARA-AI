"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { performance } = require("node:perf_hooks");

const ROOT = path.resolve(__dirname, "..");

test("package.json enforces SARA v15.0.0 unified identity", () => {
  const pkg = JSON.parse(fs.readFileSync(path.join(ROOT, "package.json"), "utf8"));
  assert.equal(pkg.name, "sara");
  assert.equal(pkg.productName, "SARA");
  assert.ok(/^(1[5-9]|[2-9]\d)\./.test(pkg.version), `Expected >=15.x, got ${pkg.version}`);
  assert.equal(pkg.build.appId, "com.sara.desktop");
});

test("User-facing HTML files have zero legacy Opensky/Freefall/Sonu-Off/Itachi branding", () => {
  const saraHtml = fs.readFileSync(path.join(ROOT, "app", "sara.html"), "utf8");
  const barHtml = fs.readFileSync(path.join(ROOT, "app", "bar.html"), "utf8");
  for (const forbidden of [/Opensky/i, /Freefall/i, /Sonu-Off/i, /Itachi/i, /Sharingan/i, /OpenUltron/i]) {
    assert.doesNotMatch(saraHtml, forbidden, `Found forbidden legacy label ${forbidden} in sara.html`);
    assert.doesNotMatch(barHtml, forbidden, `Found forbidden legacy label ${forbidden} in bar.html`);
  }
});

test("Floating bar has clean 22px shape, no star button, no hero girl bleed, and Light Pink theme", () => {
  const barHtml = fs.readFileSync(path.join(ROOT, "app", "bar.html"), "utf8");
  const barCss = fs.readFileSync(path.join(ROOT, "app", "bar.css"), "utf8");
  const motionCss = fs.readFileSync(path.join(ROOT, "app", "sara-v4-motion.css"), "utf8");
  assert.doesNotMatch(barHtml, /id="hudBtn"/);
  assert.match(barCss, /border-radius:\s*22px\s*!important/);
  assert.match(barCss, /@media\s*\(prefers-color-scheme:\s*light\)/);
  assert.match(barCss, /rgba\(255,\s*228,\s*241/);
  assert.match(motionCss, /body:has\(\.shell\)::after/);
});

test("SARA v15.0 IPC bridge and Hardware/Diagnostics UI are wired end-to-end", () => {
  const mainJs = fs.readFileSync(path.join(ROOT, "app", "main.js"), "utf8");
  const preloadJs = fs.readFileSync(path.join(ROOT, "app", "sara-preload.js"), "utf8");
  const saraHtml = fs.readFileSync(path.join(ROOT, "app", "sara.html"), "utf8");
  const viewJs = fs.readFileSync(path.join(ROOT, "app", "sara-view.js"), "utf8");
  assert.match(mainJs, /ipcMain\.handle\("sara:v15"/);
  assert.match(preloadJs, /"sara:v15"/);
  assert.match(saraHtml, /id="saraV15DiagBtn"/);
  assert.match(viewJs, /v15_diagnostics/);
});

test("Local fast-path shortcut recognition runs under 5ms on average", () => {
  const { SaraTurboEngine } = require(path.join(ROOT, "app", "sara-turbo.js"));
  const turbo = new SaraTurboEngine();
  const samples = ["open chrome", "open yt music", "open github", "youtube par lofi chalao", "google search python"];
  const t0 = performance.now();
  for (let i = 0; i < 50; i++) {
    for (const s of samples) {
      const m = turbo.match(s);
      assert.ok(m, `Expected fast match for: ${s}`);
    }
  }
  const avgMs = (performance.now() - t0) / (50 * samples.length);
  assert.ok(avgMs < 5.0, `Expected <5ms average local match, got ${avgMs.toFixed(3)}ms`);
});
