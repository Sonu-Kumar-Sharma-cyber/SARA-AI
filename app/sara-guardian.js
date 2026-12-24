// SARA Performance Guardian — Real CPU/RAM telemetry & adaptive concurrency controller
// Optimized for Intel Core i3 5th Gen / 8 GB DDR3 RAM / Intel HD Graphics 5500.

const os = require("node:os");

const PROFILES = ["BALANCED", "PERFORMANCE", "BACKGROUND", "QUIET"];

class SaraGuardian {
  constructor() {
    this.profile = "BALANCED";
    this._prevCpu = this._sampleCpuTimes();
    this._lastCpuPct = 0;
  }

  _sampleCpuTimes() {
    const cpus = os.cpus() || [];
    let idle = 0;
    let total = 0;
    for (const c of cpus) {
      const t = c.times || {};
      idle += t.idle || 0;
      total += (t.user || 0) + (t.nice || 0) + (t.sys || 0) + (t.idle || 0) + (t.irq || 0);
    }
    return { idle, total };
  }

  setProfile(profile) {
    const p = String(profile || "").trim().toUpperCase();
    if (PROFILES.includes(p)) this.profile = p;
    return this.profile;
  }

  telemetry(activeWorkers = 0) {
    const nowCpu = this._sampleCpuTimes();
    const dIdle = nowCpu.idle - this._prevCpu.idle;
    const dTotal = nowCpu.total - this._prevCpu.total;
    if (dTotal > 0) {
      this._lastCpuPct = Math.max(0, Math.min(100, Math.round((1 - dIdle / dTotal) * 100)));
      this._prevCpu = nowCpu;
    }

    const totalMem = os.totalmem();
    const freeMem = os.freemem();
    const usedMem = Math.max(0, totalMem - freeMem);
    const ramUsedPct = totalMem > 0 ? Math.round((usedMem / totalMem) * 100) : 0;
    const freeRamMB = Math.round(freeMem / (1024 * 1024));
    const totalRamMB = Math.round(totalMem / (1024 * 1024));
    const usedRamMB = Math.round(usedMem / (1024 * 1024));
    const cpuCores = (os.cpus() || []).length || 2;

    const memoryCritical = freeRamMB < 700 || ramUsedPct >= 90;
    const memoryTight = freeRamMB < 1300 || ramUsedPct >= 82;

    let maxApiWorkers = 3;
    let maxHeavyWorkers = 1;
    if (this.profile === "PERFORMANCE") {
      maxApiWorkers = Math.min(4, Math.max(2, cpuCores));
      maxHeavyWorkers = 1;
    } else if (this.profile === "BACKGROUND") {
      maxApiWorkers = 2;
      maxHeavyWorkers = 1;
    } else if (this.profile === "QUIET") {
      maxApiWorkers = 1;
      maxHeavyWorkers = 0;
    } else {
      // BALANCED
      maxApiWorkers = cpuCores >= 4 ? 3 : 2;
      maxHeavyWorkers = 1;
    }

    if (memoryCritical || this._lastCpuPct >= 88) {
      maxApiWorkers = 1;
      maxHeavyWorkers = 0;
    } else if (memoryTight || this._lastCpuPct >= 75) {
      maxApiWorkers = Math.min(maxApiWorkers, 2);
      maxHeavyWorkers = Math.min(maxHeavyWorkers, 1);
    }

    return {
      profile: this.profile,
      profiles: PROFILES,
      cpuPct: this._lastCpuPct,
      cpuCores,
      ramUsedPct,
      usedRamMB,
      freeRamMB,
      totalRamMB,
      memoryTight,
      memoryCritical,
      activeWorkers,
      maxApiWorkers,
      maxHeavyWorkers,
      lowEndHardware: totalRamMB <= 8500 || cpuCores <= 4,
    };
  }
}

module.exports = { SaraGuardian, PROFILES };
