const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { SaraTurboEngine, parseFastPaintIntent } = require("../app/sara-turbo");
const { SaraBrainBridge } = require("../app/sara-brain-bridge");

const ROOT = path.resolve(__dirname, "..");

test("SaraBrainBridge exposes .send() alias so LivePainter and v11 IPC never throw TypeError", () => {
  assert.strictEqual(typeof SaraBrainBridge.prototype.send, "function");
});

test("parseFastPaintIntent matches English, Hinglish, and Devanagari Hindi paint requests", () => {
  const cases = [
    ["paint a house", "house"],
    ["Hey SARA, please draw a car for me.", "car"],
    ["ek ghar banao", "house"],
    ["painting bana do", "house"],
    ["पेंटिंग बनाओ", "house"],
    ["सूरज बनाओ", "sun"],
    ["दिल बनाओ", "heart"],
    ["फूल बनाओ", "flower"],
    ["बिल्ली बनाओ", "cat"],
  ];
  for (const [phrase, expected] of cases) {
    const res = parseFastPaintIntent(phrase);
    assert.ok(res, `Expected paint match for "${phrase}"`);
    assert.strictEqual(res.shape, expected);
  }
  // Should NOT hijack "open paint" / "paint kholo"
  assert.strictEqual(parseFastPaintIntent("open paint"), null);
  assert.strictEqual(parseFastPaintIntent("paint kholo"), null);
});

test("SaraTurboEngine matches fast Google & YouTube search in English, Hinglish, and Devanagari in <15ms", () => {
  const turbo = new SaraTurboEngine({ dryRun: true });
  const cases = [
    ["search python tutorial", "https://www.google.com/search?q=python%20tutorial"],
    ["ipl score search karo", "https://www.google.com/search?q=ipl%20score"],
    ["गूगल पर मौसम सर्च करो", "https://www.google.com/search?q=%E0%A4%AE%E0%A5%8C%E0%A4%B8%E0%A4%AE"],
    ["youtube par lofi bajao", "https://www.youtube.com/results?search_query=lofi"],
    ["यूट्यूब पर लोफी चलाओ", "https://www.youtube.com/results?search_query=%E0%A4%B2%E0%A5%8B%E0%A4%AB%E0%A5%80"],
  ];
  for (const [cmd, expectedUrl] of cases) {
    const t0 = performance.now();
    const m = turbo.match(cmd);
    const dt = performance.now() - t0;
    assert.ok(m, `Expected fast search match for "${cmd}"`);
    assert.strictEqual(m.target, expectedUrl);
    assert.ok(dt < 15, `Expected <15ms for "${cmd}", got ${dt}ms`);
  }
});

test("app/main.js interrupts Gemini Live on fast-path and app/sara.js does not block web() while online", () => {
  const mainSrc = fs.readFileSync(path.join(ROOT, "app", "main.js"), "utf8");
  const saraSrc = fs.readFileSync(path.join(ROOT, "app", "sara.js"), "utf8");
  assert.match(mainSrc, /parseFastPaintIntent\(rawSpoken\)/);
  assert.match(mainSrc, /global\.__saraOnlineFastTimer/);
  assert.doesNotMatch(saraSrc, /if \(openingPage \|\| adapter\.state\(\)\.active\)/);
});
