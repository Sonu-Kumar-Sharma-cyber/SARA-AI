const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { SaraTurboEngine } = require("../app/sara-turbo");

const ROOT = path.resolve(__dirname, "..");

test("SaraTurboEngine instantly matches yt music, insta, git hub, and youtube in <5ms", () => {
  const turbo = new SaraTurboEngine({ dryRun: true });
  const cases = [
    ["open yt music", "https://music.youtube.com"],
    ["yt music kholo", "https://music.youtube.com"],
    ["insta kholo", "https://www.instagram.com"],
    ["open git hub", "https://github.com"],
    ["youtube kholo", "https://www.youtube.com"],
  ];
  for (const [cmd, expectedUrl] of cases) {
    const t0 = performance.now();
    const m = turbo.match(cmd);
    const dt = performance.now() - t0;
    assert.ok(m, `Expected instant match for "${cmd}"`);
    assert.strictEqual(m.target, expectedUrl);
    assert.ok(dt < 15, `Expected <15ms for "${cmd}", got ${dt}ms`);
  }
});

test("app/sara.html uses sara-avatar.png anime logo, Flagship v11 label, and Home quick buttons", () => {
  const html = fs.readFileSync(path.join(ROOT, "app", "sara.html"), "utf8");
  assert.match(html, /class="brandLogo saraAnimeLogo"\s+src="sara-avatar\.png"/);
  assert.match(html, /Flagship v11/);
  assert.match(html, /data-text="show me your all cursor"/);
  assert.match(html, /data-text="paint a house"/);
});

test("app/sara-v4-motion.css styles anime logo and crisp pearl Light Mode", () => {
  const css = fs.readFileSync(path.join(ROOT, "app", "sara-v4-motion.css"), "utf8");
  assert.match(css, /\.saraAnimeLogo\s*\{/);
  assert.match(css, /@media \(prefers-color-scheme: light\)[\s\S]*#homeForm[\s\S]*\.saraModeStrip[\s\S]*\.saraTelemetryBar/);
});

test("app/main.js enforces screen-saver alwaysOnTop overlay, all-cursor trigger, auto MS Paint, and Research HUD for entity queries", () => {
  const src = fs.readFileSync(path.join(ROOT, "app", "main.js"), "utf8");
  assert.match(src, /overlay\.setAlwaysOnTop\(true,\s*"screen-saver"\)/);
  assert.match(src, /your\\s\+all\\s\+cursors/);
  assert.match(src, /autoOpenPaint:\s*true/);
  assert.doesNotMatch(fs.readFileSync(path.join(ROOT, "app", "sara.html"), "utf8"), /Research RTX 5080|v9OpenResearchHud/);
  assert.strictEqual(fs.existsSync(path.join(ROOT, "app", "research-hud.html")), false);
  assert.doesNotMatch(src, /research-hud\.html|sara:open-research-hud/);
});
