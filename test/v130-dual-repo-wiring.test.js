const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const ROOT = path.resolve(__dirname, "..");

test("package.json enforces unified SARA identity (com.sara.desktop, v13.0.0)", () => {
  const pkg = JSON.parse(fs.readFileSync(path.join(ROOT, "package.json"), "utf8"));
  assert.strictEqual(pkg.name, "sara");
  assert.strictEqual(pkg.productName, "SARA");
  assert.ok(Number(pkg.version.split(".")[0]) >= 13, `Expected SARA major version >= 13, got ${pkg.version}`);
  if (pkg.build) assert.strictEqual(pkg.build.appId, "com.sara.desktop");
});

test("Opensky v0.9.21 windows-memory.js and sara-workflow-learning.js are integrated cleanly", () => {
  const winMem = require("../app/windows-memory");
  assert.strictEqual(typeof winMem.keepInMemory, "function");
  const wf = require("../app/sara-workflow-learning");
  assert.strictEqual(typeof wf.learningCommand, "function");
  assert.deepStrictEqual(wf.learningCommand("learn workflow morning setup"), { action: "learn", name: "morning-setup" });
});

test("SARA contains zero restricted ITACHI/Sharingan branding in UI files and includes full integration docs", () => {
  const uiFiles = ["app/sara.html", "app/bar.html", "app/overlay.html", "app/sara-v4-motion.css"];
  for (const rel of uiFiles) {
    const txt = fs.readFileSync(path.join(ROOT, rel), "utf8");
    assert.doesNotMatch(txt, /sharingan|mangeky|itachi/i, `Restricted branding found in ${rel}`);
  }
  for (const doc of ["SARA_ARCHITECTURE.md", "SARA_INTEGRATION_MAP.md", "SARA_DESIGN_SYSTEM.md", "SARA_DYNAMIC_ISLAND.md", "SARA_SECURITY.md", "SARA_KNOWN_ISSUES.md", "SARA_THIRD_PARTY_LICENSES.md"]) {
    assert.ok(fs.existsSync(path.join(ROOT, doc)), `Missing required doc: ${doc}`);
  }
});
