// SARA v2.5 Electron <-> Python Autonomous Agent Bridge
// Lazy-starts main.py bridge with automatic crash-restart (max 3 retries),
// streams newline-delimited HUD/progress events without blocking Electron,
// and exposes doctor, runInstruction, pause, resume, abort, and stop.

const { spawn } = require("node:child_process");
const path = require("node:path");
const fs = require("node:fs");
function resolveDefaultPython(rootDir) {
  const candidates = process.platform === "win32"
    ? [path.join(rootDir, ".venv", "Scripts", "python.exe"), path.join(rootDir, "venv", "Scripts", "python.exe"), "python"]
    : [path.join(rootDir, ".venv", "bin", "python"), path.join(rootDir, "venv", "bin", "python"), "python3"];
  for (const c of candidates) {
    if (c === "python" || c === "python3") return c;
    try { if (fs.existsSync(c)) return c; } catch {}
  }
  return process.platform === "win32" ? "python" : "python3";
}

const readline = require("node:readline");

class SaraBrainBridge {
  constructor({
    pythonCmd = null,
    rootDir = path.resolve(__dirname, ".."),
    maxRestarts = 3,
    onEvent = null,
  } = {}) {
    this.pythonCmd = pythonCmd || resolveDefaultPython(rootDir);
    this.rootDir = rootDir;
    this.maxRestarts = maxRestarts;
    this.onEvent = typeof onEvent === "function" ? onEvent : null;
    this.proc = null;
    this._queue = [];
    this._restarts = 0;
    this._stopping = false;
  }

  start() {
    if (this.proc) return;
    this._stopping = false;
    this.proc = spawn(this.pythonCmd, [path.join(this.rootDir, "main.py"), "bridge"], {
      cwd: this.rootDir,
      stdio: ["pipe", "pipe", "pipe"],
      windowsHide: true,
    });

    const rl = readline.createInterface({ input: this.proc.stdout });
    rl.on("line", (line) => {
      const trimmed = line.trim();
      if (!trimmed) return;
      let msg;
      try {
        msg = JSON.parse(trimmed);
      } catch {
        return;
      }
      // Streamed status/progress events do not consume the RPC response queue
      if (msg && msg.type === "event") {
        if (this.onEvent) {
          try { this.onEvent(msg); } catch {}
        }
        return;
      }
      const pending = this._queue.shift();
      if (pending) pending.resolve(msg);
    });

    this.proc.on("exit", (code) => {
      this.proc = null;
      while (this._queue.length) {
        this._queue.shift().reject(new Error(`SARA Python bridge exited (code=${code})`));
      }
      if (!this._stopping && this._restarts < this.maxRestarts) {
        this._restarts += 1;
        setTimeout(() => {
          if (!this._stopping) this.start();
        }, 300 * this._restarts);
      }
    });
  }

  request(payload, timeoutMs = 30000) {
    this.start();
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => reject(new Error("SARA bridge request timed out")), timeoutMs);
      this._queue.push({
        resolve: (v) => { clearTimeout(timer); resolve(v); },
        reject: (e) => { clearTimeout(timer); reject(e); },
      });
      try {
        this.proc.stdin.write(JSON.stringify(payload) + "\n");
      } catch (err) {
        clearTimeout(timer);
        reject(err);
      }
    });
  }

  send(payload, timeoutMs = 15000) { return this.request(payload, timeoutMs); }
  doctor() { return this.request({ action: "doctor" }); }
  runInstruction(instruction) { return this.request({ action: "run", instruction }, 60000); }
  pause() { return this.request({ action: "pause" }, 5000); }
  resume() { return this.request({ action: "resume" }, 5000); }
  abort() { return this.request({ action: "abort" }, 5000); }

  async stop() {
    this._stopping = true;
    if (!this.proc) return;
    try {
      await this.request({ action: "quit" }, 1500);
    } catch {
      try { this.proc?.kill(); } catch {}
    }
    this.proc = null;
  }
}

function shouldRouteToPythonAgent(text) {
  const s = String(text || "").trim().toLowerCase();
  if (!s) return false;
  return /\b(trim|merge|compress|9:16|16:9|subtitle|watermark|collage|resize|denoise|ffmpeg|winget|update software|check updates|upgrade app|draw a |draw heart|draw star|draw circle|draw spiral|playwright|extract page|download file|refresh apps)\b/i.test(s);
}

module.exports = { SaraBrainBridge, shouldRouteToPythonAgent };

function createBridgeWatchdog(spawnFn, { maxRestarts = 4, baseDelayMs = 600, onState = () => {} } = {}) {
  let restarts = 0;
  let stopped = false;
  let timer = null;
  function scheduleRestart(reason) {
    if (stopped || restarts >= maxRestarts) {
      onState({ status: stopped ? "stopped" : "exhausted", restarts, reason });
      return false;
    }
    restarts += 1;
    const delay = Math.min(8000, baseDelayMs * Math.pow(2, restarts - 1));
    onState({ status: "restarting", restarts, delayMs: delay, reason });
    timer = setTimeout(() => {
      if (!stopped) spawnFn();
    }, delay);
    return true;
  }
  return {
    scheduleRestart,
    reset() { restarts = 0; },
    stop() {
      stopped = true;
      if (timer) clearTimeout(timer);
    },
    get restarts() { return restarts; },
  };
}

module.exports.createBridgeWatchdog = createBridgeWatchdog;
