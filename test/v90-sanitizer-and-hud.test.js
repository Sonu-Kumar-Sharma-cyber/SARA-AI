const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const root = path.resolve(__dirname, "..");
const { sanitizeText, sanitizeStreamChunk } = require(path.join(root, "app", "text-sanitizer.js"));

// --- 10 Mandatory Square-Bracket & Raw UI Artifact Regression Tests ---

test("sanitizer #1: removes leaked [object Object]", () => {
  assert.equal(sanitizeText("Result: [object Object] done"), "Result: done");
});

test("sanitizer #2: unwraps raw serialized JSON array dumps", () => {
  assert.equal(sanitizeText('[{"text":"Line 1"},{"text":"Line 2"}]'), "Line 1\nLine 2");
});

test("sanitizer #3: strips <think>...</think> blocks cleanly", () => {
  assert.equal(sanitizeText("<think>hidden reasoning</think>Final clean answer."), "Final clean answer.");
});

test("sanitizer #4: suppresses unclosed <think> during streaming", () => {
  const { display } = sanitizeStreamChunk("Hello ", "<think>still thinking without close");
  assert.equal(display.trim(), "Hello");
});

test("sanitizer #5: strips model special tokens", () => {
  assert.equal(sanitizeText("<|im_start|>assistant\nNamaste!<|im_end|>"), "Namaste!");
});

test("sanitizer #6: strips internal tool-call tokens", () => {
  assert.equal(sanitizeText('<tool_call>{"name":"search"}</tool_call>Done [TOOL_CALL]x[/TOOL_CALL]'), "Done");
});

test("sanitizer #7: decodes HTML entities cleanly", () => {
  assert.equal(sanitizeText("Tom &amp; Jerry&#39;s &quot;Show&quot; &lt;3&gt;"), 'Tom & Jerry\'s "Show" <3>');
});

test("sanitizer #8: normalizes broken citations and removes orphaned empty []", () => {
  assert.equal(sanitizeText("Fact [[1]] and [cite: 2] with [] noise."), "Fact [1] and [2] with noise.");
});

test("sanitizer #9: preserves legitimate brackets in links, code, math, and citations", () => {
  const sample = "See [NVIDIA](https://nvidia.com), code `arr[0]`, range [0, 1], and citation [1].";
  assert.equal(sanitizeText(sample), sample);
});

test("sanitizer #10: handles partial streaming fragments without flashing tokens", () => {
  const { display } = sanitizeStreamChunk("Answer ready ", "<|im_");
  assert.equal(display, "Answer ready ");
});

// --- Research HUD, Crimson-Obsidian + Light Mode, Wiring & Attribution Checks ---

test("Research HUD files exist with Crimson-Obsidian, Light Mode, Low-Perf Mode, and zero Sharingan branding", () => {
  const html = fs.readFileSync(path.join(root, "app", "research-hud.html"), "utf8");
  const css = fs.readFileSync(path.join(root, "app", "research-hud.css"), "utf8");
  const js = fs.readFileSync(path.join(root, "app", "research-hud.js"), "utf8");

  assert.match(html, /sara-neural-core/);
  assert.match(css, /#0b080a/i);
  assert.match(css, /#ef4444/i);
  assert.match(css, /body\.theme-light/);
  assert.match(css, /body\.low-perf/);
  assert.match(js, /SaraTextSanitizer/);

  // Zero Sharingan / Mangekyo / Ultron user-facing branding
  for (const text of [html, js]) {
    assert.doesNotMatch(text, /\b(sharingan|mangekyo|openultron)\b/i);
  }
});

test("Electron IPC, preload, sara.html, .env.example, attribution, and package.json v11.1.0 are wired", () => {
  const pkg = JSON.parse(fs.readFileSync(path.join(root, "package.json"), "utf8"));
  assert.equal(pkg.version, "11.1.0");

  const preload = fs.readFileSync(path.join(root, "app", "preload.js"), "utf8");
  assert.match(preload, /"sara:v9"/);
  assert.match(preload, /"sara:open-research-hud"/);

  const mainJs = fs.readFileSync(path.join(root, "app", "main.js"), "utf8");
  assert.match(mainJs, /ipcMain\.handle\("sara:v9"/);
  assert.match(mainJs, /ipcMain\.handle\("sara:open-research-hud"/);

  const saraHtml = fs.readFileSync(path.join(root, "app", "sara.html"), "utf8");
  assert.match(saraHtml, /text-sanitizer\.js/);
  assert.match(saraHtml, /v9OpenResearchHud/);

  const envEx = fs.readFileSync(path.join(root, ".env.example"), "utf8");
  assert.match(envEx, /GEMINI_API_KEY=/);
  assert.match(envEx, /OPENROUTER_API_KEY=/);
  assert.match(envEx, /NVIDIA_API_KEY=/);
  assert.match(envEx, /GROQ_API_KEY=/);
  assert.match(envEx, /OLLAMA_HOST=/);
  assert.doesNotMatch(envEx, /AIzaSy|sk-or-v1-|nvapi-/);

  const notices = fs.readFileSync(path.join(root, "THIRD_PARTY_NOTICES.md"), "utf8");
  assert.match(notices, /OpenUltron/);
  assert.match(notices, /OpenJarvis/);
  assert.match(notices, /Apache License, Version 2\.0/);
  assert.ok(fs.existsSync(path.join(root, "app", "licenses", "OPENULTRON-APACHE-2.0.txt")));
  assert.ok(fs.existsSync(path.join(root, "OPENULTRON_COMPARISON_REPORT.md")));
});

test("sara-preload.js exposes window.sky and window.sara so Flagship v8/v9 buttons work inside sara.html", () => {
  const saraPreload = fs.readFileSync(path.join(root, "app", "sara-preload.js"), "utf8");
  assert.match(saraPreload, /exposeInMainWorld\("sky"/);
  assert.match(saraPreload, /exposeInMainWorld\("sara"/);
  assert.match(saraPreload, /"sara:v8"/);
  assert.match(saraPreload, /"sara:v9"/);
  assert.match(saraPreload, /"sara:open-research-hud"/);

  const barHtml = fs.readFileSync(path.join(root, "app", "bar.html"), "utf8");
  assert.match(barHtml, /text-sanitizer\.js/);
  assert.doesNotMatch(barHtml, /id="hudBtn"/);

  const barJs = fs.readFileSync(path.join(root, "app", "bar.js"), "utf8");
  assert.match(barJs, /SaraTextSanitizer/);

  const saraView = fs.readFileSync(path.join(root, "app", "sara-view.js"), "utf8");
  assert.match(saraView, /SaraTextSanitizer\.sanitizeText\(fullText/);
});
