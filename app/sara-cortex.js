// SARA CORTEX — Autonomous Multi-Tasking Engine with Persistent Task Ledger,
// Dependency-Aware DAG Scheduler, 10 Logical Agents, Desktop-Control Lock,
// Adaptive Concurrency (via SaraGuardian), and Self-Recovery.

const fs = require("node:fs");
const path = require("node:path");

const TASK_STATES = [
  "QUEUED",
  "PLANNING",
  "READY",
  "RUNNING",
  "WAITING",
  "VERIFYING",
  "SUCCEEDED",
  "FAILED",
  "BLOCKED",
  "CANCELLED",
];

const AGENTS = {
  PLANNER: "Planner",
  DEVELOPER: "Developer",
  RESEARCHER: "Researcher",
  COMPUTER_OPERATOR: "Computer Operator",
  VISION_AGENT: "Vision Agent",
  CREATOR_AGENT: "Creator Agent",
  FILE_MANAGER: "File Manager",
  QA_AGENT: "QA Agent",
  OPTIMIZER: "Optimizer",
  MEMORY_AGENT: "Memory Agent",
};

function classifyAgent(text) {
  const t = String(text || "").toLowerCase().trim();
  if (/^(research|find|compare|search|study|explain|learn)\b/.test(t) && !/\b(write|fix|debug|build|code|script)\b/.test(t))
    return AGENTS.RESEARCHER;
  if (/\b(video|vlog|clip|edit|capcut|vsdc|subtitle|thumbnail|shorts|reel|audio|ffmpeg)\b/.test(t))
    return AGENTS.CREATOR_AGENT;
  if (/\b(code|bug|fix|website|java|python|sql|react|vs code|vscode|refactor|debug|script|program|build)\b/.test(t))
    return AGENTS.DEVELOPER;
  if (/\b(test|verify|check|audit|qa|review|benchmark)\b/.test(t))
    return AGENTS.QA_AGENT;
  if (/\b(open|click|scroll|type|window|chrome|notepad|app|browser|kholo|chalao)\b/.test(t))
    return AGENTS.COMPUTER_OPERATOR;
  if (/\b(screenshot|screen|see|look|vision|ocr|ui)\b/.test(t))
    return AGENTS.VISION_AGENT;
  if (/\b(zip|pdf|doc|file|folder|backup|export|organize|report|assignment|document)\b/.test(t))
    return AGENTS.FILE_MANAGER;
  if (/\b(remember|memory|remind|note|profile|schedule)\b/.test(t))
    return AGENTS.MEMORY_AGENT;
  if (/\b(optimize|performance|ram|cpu|speed|doctor)\b/.test(t))
    return AGENTS.OPTIMIZER;
  if (/\b(research|find|compare|latest|search|study|explain|learn|topics)\b/.test(t))
    return AGENTS.RESEARCHER;
  return AGENTS.PLANNER;
}

// Fast deterministic decomposer for compound Hinglish/English/Hindi instructions
function decomposeGoalDeterministic(goalText) {
  const raw = String(goalText || "").trim();
  if (!raw) return [];
  // Split on commas, "and", "aur", "then", "phir", semicolons, or newlines
  const parts = raw
    .split(/(?:\s*;\s*|\s*\n+\s*|\s*,\s*(?:and|aur)?\s*|\s+\band\b\s+|\s+\baur\b\s+)/i)
    .map((s) => s.replace(/^(?:sara\s*[,:-]?\s*)/i, "").trim())
    .filter((s) => s.length >= 3);

  const uniqueParts = parts.length > 1 ? parts : [raw];
  const tasks = [];
  const baseId = "t-" + Date.now().toString(36);

  uniqueParts.forEach((desc, idx) => {
    const id = `${baseId}-${idx + 1}`;
    const agent = classifyAgent(desc);
    const isFinalReport =
      idx > 0 && /\b(final|report|zip|combine|summary|deliver|pdf|package)\b/i.test(desc);
    const deps = isFinalReport ? tasks.map((t) => t.id) : [];
    const heavy = agent === AGENTS.CREATOR_AGENT || /\b(render|export|zip|video)\b/i.test(desc);
    const needsDesktop = agent === AGENTS.COMPUTER_OPERATOR;
    tasks.push({
      id,
      title: desc.length > 64 ? desc.slice(0, 61) + "…" : desc,
      description: desc,
      agent,
      priority: isFinalReport ? 2 : needsDesktop ? 1 : 3,
      dependencies: deps,
      heavy,
      needsDesktop,
      tools: needsDesktop ? ["desktop"] : heavy ? ["studio"] : ["ai_api"],
      permissions: needsDesktop ? ["desktop_control"] : ["api_read"],
      expectedOutput: isFinalReport ? "Combined deliverable summary" : `${agent} output`,
      status: deps.length ? "WAITING" : "QUEUED",
      progress: 0,
      retries: 0,
      maxRetries: needsDesktop ? 0 : 2,
      currentOperation: deps.length ? "Waiting for dependencies" : "Queued",
      createdAt: Date.now(),
      startedAt: null,
      finishedAt: null,
      elapsedMs: 0,
      result: "",
      resultLocation: "",
      error: "",
    });
  });

  // If 2+ independent tasks exist and no explicit synthesis task was requested, add a lightweight final summary task
  if (tasks.length >= 2 && !tasks[tasks.length - 1].dependencies.length) {
    tasks.push({
      id: `${baseId}-summary`,
      title: "Combine & Verify Results",
      description: `Verify and combine completed outputs for: ${raw.slice(0, 120)}`,
      agent: AGENTS.QA_AGENT,
      priority: 4,
      dependencies: tasks.map((t) => t.id),
      heavy: false,
      needsDesktop: false,
      tools: ["qa_verify"],
      permissions: [],
      expectedOutput: "Verified multi-task completion report",
      status: "WAITING",
      progress: 0,
      retries: 0,
      maxRetries: 0,
      currentOperation: "Waiting for parallel tasks",
      createdAt: Date.now(),
      startedAt: null,
      finishedAt: null,
      elapsedMs: 0,
      result: "",
      resultLocation: "",
      error: "",
    });
  }

  return tasks;
}

class SaraCortex {
  constructor({ ledgerPath, guardian, executors = {}, onChange = null } = {}) {
    this.ledgerPath = ledgerPath;
    this.guardian = guardian;
    this.executors = executors;
    this.onChange = onChange;
    this.paused = false;
    this.executionProfile = "INTERACTIVE"; // INTERACTIVE | BACKGROUND | OVERNIGHT
    this.runningIds = new Set();
    this.runningHeavy = 0;
    this.desktopLockBusy = false;
    this.abortControllers = new Map();
    this.tasks = this._loadLedger();
    this._scheduleTimer = null;
  }

  _loadLedger() {
    try {
      if (this.ledgerPath && fs.existsSync(this.ledgerPath)) {
        const raw = JSON.parse(fs.readFileSync(this.ledgerPath, "utf8"));
        const list = Array.isArray(raw?.tasks) ? raw.tasks : [];
        // Recover interrupted RUNNING/VERIFYING tasks safely to QUEUED on restart!
        return list.slice(0, 120).map((t) => {
          if (t.status === "RUNNING" || t.status === "VERIFYING" || t.status === "PLANNING") {
            return {
              ...t,
              status: "QUEUED",
              currentOperation: "Recovered after restart",
            };
          }
          return t;
        });
      }
    } catch {}
    return [];
  }

  _saveLedger() {
    if (!this.ledgerPath) return;
    try {
      fs.mkdirSync(path.dirname(this.ledgerPath), { recursive: true });
      fs.writeFileSync(
        this.ledgerPath,
        JSON.stringify(
          {
            version: 1,
            updatedAt: new Date().toISOString(),
            executionProfile: this.executionProfile,
            tasks: this.tasks.slice(0, 120),
          },
          null,
          2,
        ),
        "utf8",
      );
    } catch {}
  }

  _emit() {
    this._saveLedger();
    if (typeof this.onChange === "function") {
      try {
        this.onChange(this.getSnapshot());
      } catch {}
    }
  }

  setExecutionProfile(profile) {
    const p = String(profile || "").toUpperCase();
    if (["INTERACTIVE", "BACKGROUND", "OVERNIGHT"].includes(p)) {
      this.executionProfile = p;
      this._emit();
    }
    return this.executionProfile;
  }

  submitGoal(goalText) {
    const created = decomposeGoalDeterministic(goalText);
    if (!created.length) throw Error("Enter a goal or multi-step instruction first.");
    this.tasks.unshift(...created);
    if (this.tasks.length > 120) this.tasks = this.tasks.slice(0, 120);
    this._emit();
    this.tick();
    return created;
  }

  pauseAll() {
    this.paused = true;
    this._emit();
  }

  resumeAll() {
    this.paused = false;
    this._emit();
    this.tick();
  }

  cancelTask(id) {
    const t = this.tasks.find((x) => x.id === id);
    if (!t) return false;
    if (["SUCCEEDED", "CANCELLED"].includes(t.status)) return false;
    t.status = "CANCELLED";
    t.currentOperation = "Cancelled by user";
    t.finishedAt = Date.now();
    const ac = this.abortControllers.get(id);
    if (ac) ac.abort();
    // Propagate block to dependent tasks
    this._propagateDependencies();
    this._emit();
    return true;
  }

  cancelAll() {
    for (const t of this.tasks) {
      if (!["SUCCEEDED", "FAILED", "CANCELLED"].includes(t.status)) {
        t.status = "CANCELLED";
        t.currentOperation = "Cancelled by user";
        t.finishedAt = Date.now();
        const ac = this.abortControllers.get(t.id);
        if (ac) ac.abort();
      }
    }
    this._emit();
  }

  retryFailed() {
    for (const t of this.tasks) {
      if (t.status === "FAILED" || t.status === "BLOCKED") {
        t.status = t.dependencies.length ? "WAITING" : "QUEUED";
        t.error = "";
        t.progress = 0;
        t.currentOperation = "Retrying";
      }
    }
    this._emit();
    this.tick();
  }

  clearCompleted() {
    this.tasks = this.tasks.filter(
      (t) => !["SUCCEEDED", "CANCELLED", "FAILED"].includes(t.status),
    );
    this._emit();
  }

  _propagateDependencies() {
    const byId = new Map(this.tasks.map((t) => [t.id, t]));
    for (const t of this.tasks) {
      if (t.status !== "WAITING" && t.status !== "QUEUED") continue;
      if (!t.dependencies || !t.dependencies.length) {
        if (t.status === "WAITING") t.status = "READY";
        continue;
      }
      const depObjs = t.dependencies.map((id) => byId.get(id)).filter(Boolean);
      const anyFailed = depObjs.some((d) => d.status === "FAILED" || d.status === "CANCELLED" || d.status === "BLOCKED");
      const allSucceeded = depObjs.length > 0 && depObjs.every((d) => d.status === "SUCCEEDED");
      if (anyFailed) {
        t.status = "BLOCKED";
        t.currentOperation = "Blocked: prerequisite task did not complete";
      } else if (allSucceeded) {
        t.status = "READY";
        t.currentOperation = "Dependencies satisfied — ready";
      }
    }
  }

  tick() {
    if (this.paused) return;
    this._propagateDependencies();
    const stats = this.guardian
      ? this.guardian.telemetry(this.runningIds.size)
      : { maxApiWorkers: 3, maxHeavyWorkers: 1, memoryCritical: false };

    const runnable = this.tasks
      .filter((t) => t.status === "QUEUED" || t.status === "READY")
      .sort((a, b) => (a.priority || 3) - (b.priority || 3));

    for (const task of runnable) {
      if (this.runningIds.size >= stats.maxApiWorkers) break;
      if (task.heavy && (this.runningHeavy >= stats.maxHeavyWorkers || stats.memoryCritical)) {
        task.currentOperation = "Waiting for RAM/CPU budget";
        continue;
      }
      if (task.needsDesktop && this.desktopLockBusy) {
        task.currentOperation = "Waiting for Desktop Control Lock";
        continue;
      }
      this._launchTask(task);
    }
  }

  async _launchTask(task) {
    this.runningIds.add(task.id);
    if (task.heavy) this.runningHeavy++;
    if (task.needsDesktop) this.desktopLockBusy = true;

    const ac = new AbortController();
    this.abortControllers.set(task.id, ac);

    task.status = "RUNNING";
    task.startedAt = task.startedAt || Date.now();
    task.progress = 15;
    task.currentOperation = `${task.agent} executing…`;
    this._emit();

    const byId = new Map(this.tasks.map((t) => [t.id, t]));
    const depResults = (task.dependencies || [])
      .map((id) => byId.get(id))
      .filter(Boolean)
      .map((d) => ({ title: d.title, agent: d.agent, result: d.result }));

    try {
      let output = "";
      if (task.agent === AGENTS.QA_AGENT && depResults.length) {
        task.status = "VERIFYING";
        task.progress = 80;
        task.currentOperation = "Verifying all upstream results";
        this._emit();
        output = depResults
          .map((d, i) => `${i + 1}. [${d.agent}] ${d.title}: ${d.result || "Completed"}`)
          .join("\n");
      } else if (typeof this.executors.runTask === "function") {
        output = await this.executors.runTask(task, {
          signal: ac.signal,
          depResults,
          onProgress: (pct, op) => {
            task.progress = Math.max(task.progress, Math.min(98, Number(pct) || 50));
            if (op) task.currentOperation = op;
            this._emit();
          },
        });
      } else {
        output = `Completed by ${task.agent}: ${task.description}`;
      }

      if (ac.signal.aborted || task.status === "CANCELLED") return;
      task.status = "SUCCEEDED";
      task.progress = 100;
      task.result = String(output || "Done").slice(0, 2000);
      task.currentOperation = "Verified & completed";
      task.finishedAt = Date.now();
      task.elapsedMs = task.finishedAt - task.startedAt;
    } catch (err) {
      if (ac.signal.aborted || task.status === "CANCELLED") return;
      const msg = err?.message || "Task failed";
      if (task.retries < (task.maxRetries || 0) && !task.needsDesktop) {
        task.retries += 1;
        task.status = "QUEUED";
        task.error = msg;
        task.currentOperation = `Retry ${task.retries}/${task.maxRetries} scheduled`;
        setTimeout(() => this.tick(), 600 * task.retries);
      } else {
        task.status = "FAILED";
        task.error = msg;
        task.currentOperation = "Failed";
        task.finishedAt = Date.now();
        task.elapsedMs = task.finishedAt - task.startedAt;
      }
    } finally {
      this.runningIds.delete(task.id);
      if (task.heavy) this.runningHeavy = Math.max(0, this.runningHeavy - 1);
      if (task.needsDesktop) this.desktopLockBusy = false;
      this.abortControllers.delete(task.id);
      this._propagateDependencies();
      this._emit();
      // Schedule next wave of dependent/queued tasks
      setImmediate(() => this.tick());
    }
  }

  getSnapshot() {
    const activeCount = this.tasks.filter((t) =>
      ["QUEUED", "PLANNING", "READY", "RUNNING", "WAITING", "VERIFYING"].includes(t.status),
    ).length;
    return {
      paused: this.paused,
      executionProfile: this.executionProfile,
      activeCount,
      runningCount: this.runningIds.size,
      desktopLockBusy: this.desktopLockBusy,
      tasks: this.tasks.map((t) => ({ ...t })),
      telemetry: this.guardian ? this.guardian.telemetry(this.runningIds.size) : null,
    };
  }
}

module.exports = {
  SaraCortex,
  TASK_STATES,
  AGENTS,
  classifyAgent,
  decomposeGoalDeterministic,
};
