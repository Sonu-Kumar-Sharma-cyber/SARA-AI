// SARA Ultimate Verification & Real Benchmark Suite
// Tests: Cortex DAG decomposition, parallel execution, dependency gating, failure isolation,
// pause/resume/cancel, persistent ledger recovery, single desktop-control lock,
// Performance Guardian telemetry/profiles, and Creator Studio tool detection.

const assert = require("node:assert/strict");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");

const { SaraGuardian, PROFILES } = require("../app/sara-guardian");
const { SaraStudio } = require("../app/sara-studio");
const {
  SaraCortex,
  AGENTS,
  decomposeGoalDeterministic,
} = require("../app/sara-cortex");

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function waitForIdle(cortex, timeoutMs = 4000) {
  const end = Date.now() + timeoutMs;
  while (Date.now() < end) {
    const snap = cortex.getSnapshot();
    if (snap.activeCount === 0) return snap;
    await sleep(15);
  }
  return cortex.getSnapshot();
}

async function runTests() {
  const results = [];
  const pass = (name, detail = "") => results.push({ name, ok: true, detail });

  // 1. SaraGuardian Telemetry & Profiles
  const guardian = new SaraGuardian();
  const tBal = guardian.telemetry(0);
  assert.ok(tBal.totalRamMB > 0, "Total RAM must be > 0");
  assert.ok(tBal.cpuCores >= 1, "CPU cores must be >= 1");
  assert.deepEqual(tBal.profiles, PROFILES);
  assert.equal(guardian.setProfile("QUIET"), "QUIET");
  assert.equal(guardian.telemetry(0).maxHeavyWorkers, 0);
  guardian.setProfile("PERFORMANCE");
  pass("SaraGuardian Telemetry & Profiles", `RAM ${tBal.usedRamMB}/${tBal.totalRamMB} MB, ${tBal.cpuCores} cores`);

  // 2. Deterministic Compound Goal Decomposition + Benchmark
  const d0 = performance.now();
  let sampleTasks = [];
  for (let i = 0; i < 100; i++) {
    sampleTasks = decomposeGoalDeterministic(
      "Research React hooks, write a Python script, open Notepad, and prepare final summary",
    );
  }
  const avgDecomposeMs = Number(((performance.now() - d0) / 100).toFixed(3));
  assert.equal(sampleTasks.length, 4, "Should decompose 4 sub-tasks");
  assert.equal(sampleTasks[0].agent, AGENTS.RESEARCHER);
  assert.equal(sampleTasks[1].agent, AGENTS.DEVELOPER);
  assert.equal(sampleTasks[2].agent, AGENTS.COMPUTER_OPERATOR);
  assert.equal(sampleTasks[2].needsDesktop, true);
  assert.equal(sampleTasks[3].dependencies.length, 3, "Final summary depends on 3 upstream tasks");
  pass("Compound Goal Decomposer", `${avgDecomposeMs} ms avg over 100 runs`);

  // 3. Parallel Execution Speedup & Dependency Gating
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "sara-test-"));
  const ledgerPath = path.join(tmpDir, "sara-tasks.json");
  let maxConcurrent = 0;
  let currentConcurrent = 0;

  const cortex = new SaraCortex({
    ledgerPath,
    guardian,
    executors: {
      runTask: async (task) => {
        currentConcurrent++;
        if (currentConcurrent > maxConcurrent) maxConcurrent = currentConcurrent;
        await sleep(60);
        currentConcurrent--;
        return `Result(${task.agent})`;
      },
    },
  });

  const p0 = performance.now();
  cortex.submitGoal("Research Java JDBC, code MySQL helper, check study notes");
  const snapPar = await waitForIdle(cortex);
  const parallelMs = Math.round(performance.now() - p0);
  assert.ok(maxConcurrent >= 2, `Expected >=2 parallel workers, got ${maxConcurrent}`);
  assert.ok(snapPar.tasks.every((t) => t.status === "SUCCEEDED"), "All parallel + QA tasks must succeed");
  pass("Parallel DAG Execution + QA Synthesis", `${maxConcurrent} concurrent workers, completed in ${parallelMs} ms`);

  // 4. Failure Isolation (failing task blocks only its dependent, unrelated tasks succeed)
  const cortexIso = new SaraCortex({
    guardian,
    executors: {
      runTask: async (task) => {
        if (/code/i.test(task.description)) throw Error("Simulated failure");
        await sleep(20);
        return "OK";
      },
    },
  });
  const createdIso = cortexIso.submitGoal("Research topic X, code broken module, prepare final report");
  for (const t of createdIso) t.maxRetries = 0;
  const snapIso = await waitForIdle(cortexIso);
  const byTitle = (re) => snapIso.tasks.find((t) => re.test(t.description));
  assert.equal(byTitle(/Research/i).status, "SUCCEEDED");
  assert.equal(byTitle(/code/i).status, "FAILED");
  assert.equal(byTitle(/final report/i).status, "BLOCKED");
  pass("Failure Isolation & Dependency Blocking", "Unrelated succeeded, dependent blocked");

  // 5. Single Desktop-Control Lock Mutual Exclusion
  let desktopConcurrent = 0;
  let desktopPeak = 0;
  const cortexDesk = new SaraCortex({
    guardian,
    executors: {
      runTask: async (task) => {
        if (task.needsDesktop) {
          desktopConcurrent++;
          if (desktopConcurrent > desktopPeak) desktopPeak = desktopConcurrent;
          await sleep(50);
          desktopConcurrent--;
        }
        return "Desktop OK";
      },
    },
  });
  cortexDesk.submitGoal("open Notepad, open Chrome, open calculator");
  await waitForIdle(cortexDesk);
  assert.equal(desktopPeak, 1, `Desktop lock violated! Peak concurrent = ${desktopPeak}`);
  pass("Single Desktop-Control Lock", `Peak desktop concurrency = ${desktopPeak}`);

  // 6. Persistent Ledger Restart Recovery (RUNNING -> QUEUED)
  const crashLedger = path.join(tmpDir, "crash-recovery.json");
  fs.writeFileSync(
    crashLedger,
    JSON.stringify({
      version: 1,
      tasks: [
        {
          id: "t-crash-1",
          title: "Interrupted task",
          description: "Interrupted task",
          agent: AGENTS.RESEARCHER,
          dependencies: [],
          status: "RUNNING",
        },
      ],
    }),
  );
  const recovered = new SaraCortex({ ledgerPath: crashLedger, guardian });
  assert.equal(recovered.tasks[0].status, "QUEUED", "Interrupted RUNNING task must recover to QUEUED");
  pass("Crash/Restart Ledger Recovery", "RUNNING recovered cleanly to QUEUED");

  // 7. Pause / Resume / Cancel Control
  const cortexCtrl = new SaraCortex({
    guardian,
    executors: {
      runTask: async () => {
        await sleep(30);
        return "Done";
      },
    },
  });
  cortexCtrl.pauseAll();
  const cTasks = cortexCtrl.submitGoal("Research A, research B");
  await sleep(50);
  assert.ok(cortexCtrl.getSnapshot().runningCount === 0, "No tasks should start while paused");
  cortexCtrl.cancelTask(cTasks[0].id);
  assert.equal(cortexCtrl.tasks.find((t) => t.id === cTasks[0].id).status, "CANCELLED");
  cortexCtrl.resumeAll();
  await waitForIdle(cortexCtrl);
  assert.equal(cortexCtrl.tasks.find((t) => t.id === cTasks[1].id).status, "SUCCEEDED");
  pass("Pause / Resume / Cancel Controls", "Verified live state transitions");

  // 8. Creator Studio Real Tool Detection
  const studio = new SaraStudio();
  const tools = await studio.detectTools();
  assert.equal(typeof tools.ffmpeg, "boolean");
  assert.equal(typeof tools.ffprobe, "boolean");
  pass("SaraStudio Tool Detection", `ffmpeg=${tools.ffmpeg}, ffprobe=${tools.ffprobe}`);

  fs.rmSync(tmpDir, { recursive: true, force: true });

  console.log("\n=== SARA ULTIMATE VERIFICATION & BENCHMARK REPORT ===");
  for (const r of results) {
    console.log(`[PASS] ${r.name}${r.detail ? " — " + r.detail : ""}`);
  }
  console.log(`\nALL ${results.length}/${results.length} TESTS PASSED.\n`);
}

runTests().catch((err) => {
  console.error("TEST FAILED:", err);
  process.exit(1);
});
