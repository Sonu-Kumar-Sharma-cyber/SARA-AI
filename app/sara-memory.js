// Ultra-lightweight local memory, Owner Profile, and "Sonu-Off Script" Vlog Pipeline
// for Project SARA v2.0 — zero heavy daemons, zero native DB bloat (i3 5th Gen friendly).

const fs = require("node:fs");
const path = require("node:path");

const VLOG_STAGES = ["IDEA", "SCRIPT", "SHOOT", "EDIT", "THUMBNAIL", "UPLOAD"];

const DEFAULT_PROFILE = {
  ownerName: "Sonu Kumar Sharma",
  timezone: "Asia/Kolkata",
  collegeSchedule: "RIET Jaipur (BCA 2nd Year / 3rd Semester)",
  youtubeChannel: "Sonu-Off Script (College & Lifestyle Vlogs)",
  tools: "VS Code, MySQL Workbench, CapCut, VSDC, Canva, Ubuntu Linux",
  spendingLimit: "INR 0 (Free-tier APIs only)",
  quietMode: false,
};

function defaultData() {
  return {
    version: 2,
    profile: { ...DEFAULT_PROFILE },
    notes: [],
    vlogs: [],
  };
}

class SaraMemory {
  constructor(filePath) {
    this.filePath = filePath;
    this.data = this._load();
  }

  _load() {
    try {
      if (this.filePath && fs.existsSync(this.filePath)) {
        const raw = JSON.parse(fs.readFileSync(this.filePath, "utf8"));
        return {
          version: 2,
          profile: { ...DEFAULT_PROFILE, ...(raw?.profile || {}) },
          notes: Array.isArray(raw?.notes) ? raw.notes.slice(0, 80) : [],
          vlogs: Array.isArray(raw?.vlogs) ? raw.vlogs.slice(0, 40) : [],
        };
      }
    } catch {}
    return defaultData();
  }

  _save() {
    if (!this.filePath) return;
    try {
      fs.mkdirSync(path.dirname(this.filePath), { recursive: true });
      fs.writeFileSync(this.filePath, JSON.stringify(this.data, null, 2), "utf8");
    } catch {}
  }

  snapshot() {
    return {
      profile: { ...this.data.profile },
      notes: this.data.notes.map((n) => ({ ...n })),
      vlogs: this.data.vlogs.map((v) => ({ ...v })),
      stages: VLOG_STAGES,
    };
  }

  updateProfile(patch = {}) {
    const allowed = [
      "ownerName",
      "timezone",
      "collegeSchedule",
      "youtubeChannel",
      "tools",
      "spendingLimit",
    ];
    for (const key of allowed) {
      if (typeof patch[key] === "string") {
        this.data.profile[key] = patch[key].trim().slice(0, 200);
      }
    }
    if (typeof patch.quietMode === "boolean") {
      this.data.profile.quietMode = patch.quietMode;
    }
    this._save();
    return this.snapshot();
  }

  addNote(text, category = "General") {
    const clean = String(text || "").trim().slice(0, 300);
    if (!clean) throw Error("Enter a memory note first.");
    const cat = String(category || "General").trim().slice(0, 40);
    const note = {
      id: "n-" + Date.now().toString(36) + "-" + Math.random().toString(36).slice(2, 6),
      text: clean,
      category: cat,
      createdAt: new Date().toISOString(),
    };
    this.data.notes.unshift(note);
    if (this.data.notes.length > 80) this.data.notes = this.data.notes.slice(0, 80);
    this._save();
    return this.snapshot();
  }

  removeNote(id) {
    this.data.notes = this.data.notes.filter((n) => n.id !== id);
    this._save();
    return this.snapshot();
  }

  clearNotes() {
    this.data.notes = [];
    this._save();
    return this.snapshot();
  }

  addVlog(title) {
    const clean = String(title || "").trim().slice(0, 160);
    if (!clean) throw Error("Enter a vlog title or idea first.");
    const vlog = {
      id: "v-" + Date.now().toString(36) + "-" + Math.random().toString(36).slice(2, 6),
      title: clean,
      stage: VLOG_STAGES[0],
      updatedAt: new Date().toISOString(),
    };
    this.data.vlogs.unshift(vlog);
    if (this.data.vlogs.length > 40) this.data.vlogs = this.data.vlogs.slice(0, 40);
    this._save();
    return this.snapshot();
  }

  advanceVlog(id) {
    const item = this.data.vlogs.find((v) => v.id === id);
    if (item) {
      const idx = VLOG_STAGES.indexOf(item.stage);
      item.stage = VLOG_STAGES[(idx + 1) % VLOG_STAGES.length];
      item.updatedAt = new Date().toISOString();
      this._save();
    }
    return this.snapshot();
  }

  removeVlog(id) {
    this.data.vlogs = this.data.vlogs.filter((v) => v.id !== id);
    this._save();
    return this.snapshot();
  }

  buildPromptContext() {
    const p = this.data.profile;
    const lines = [
      `Owner: ${p.ownerName} (${p.timezone})`,
      `Academic/Career: ${p.collegeSchedule}; aspiring Red Hat hacker & developer (C, Java, Python, SQL, React, Linux).`,
      `YouTube Channel: ${p.youtubeChannel}`,
      `Primary Tools: ${p.tools}`,
    ];
    if (this.data.notes.length) {
      const topNotes = this.data.notes
        .slice(0, 8)
        .map((n) => `[${n.category}] ${n.text}`)
        .join("; ");
      lines.push(`Saved Memory: ${topNotes}`);
    }
    if (this.data.vlogs.length) {
      const topVlogs = this.data.vlogs
        .slice(0, 5)
        .map((v) => `${v.title} (${v.stage})`)
        .join("; ");
      lines.push(`Active Vlogs: ${topVlogs}`);
    }
    return lines.join("\n");
  }
}

module.exports = {
  SaraMemory,
  VLOG_STAGES,
  DEFAULT_PROFILE,
};
