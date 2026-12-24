// SARA v4.1 TURBO ENGINE — Zero-LLM, <15ms Instant Windows Command Executor
// Runs directly inside Electron main process (no cloud API call, no screenshot, no Python cold start).
// Handles 50+ instant Windows apps, UWP/MSIX StartApps cache, folders, web/YouTube search,
// volume/media/system controls in English, Hindi, and Hinglish.

const { execFile, spawn } = require("node:child_process");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");

const IS_WIN = process.platform === "win32";
const CACHE_PATH = process.env.LOCALAPPDATA
  ? path.join(process.env.LOCALAPPDATA, "SARA", "app_index.json")
  : path.join(os.homedir(), ".sara", "app_index.json");

// Built-in instant app map (English + Hindi + Hinglish)
const INSTANT_APPS = [
  { name: "Google Chrome", target: "chrome", kind: "exe", aliases: ["chrome", "google chrome", "browser", "क्रोम", "गूगल क्रोम"] },
  { name: "Microsoft Edge", target: "msedge", kind: "exe", aliases: ["edge", "msedge", "एज"] },
  { name: "Firefox", target: "firefox", kind: "exe", aliases: ["firefox", "mozilla", "फायरफॉक्स"] },
  { name: "Notepad", target: "notepad", kind: "exe", aliases: ["notepad", "नोटपैड"] },
  { name: "Calculator", target: "calc", kind: "exe", aliases: ["calc", "calculator", "कैलकुलेटर"] },
  { name: "MS Paint", target: "mspaint", kind: "exe", aliases: ["paint", "mspaint", "पेंट"] },
  { name: "File Explorer", target: "explorer", kind: "exe", aliases: ["explorer", "file explorer", "files", "my computer", "this pc", "फाइल एक्सप्लोरर"] },
  { name: "Task Manager", target: "taskmgr", kind: "exe", aliases: ["task manager", "taskmgr", "टास्क मैनेजर"] },
  { name: "Control Panel", target: "control", kind: "exe", aliases: ["control panel", "कंट्रोल पैनल"] },
  { name: "Command Prompt", target: "cmd", kind: "exe", aliases: ["cmd", "command prompt", "terminal", "टर्मिनल"] },
  { name: "PowerShell", target: "powershell", kind: "exe", aliases: ["powershell", "पावरशेल"] },
  { name: "VS Code", target: "code", kind: "exe", aliases: ["vscode", "vs code", "visual studio code", "code"] },
  { name: "Windows Settings", target: "ms-settings:", kind: "uri", aliases: ["settings", "windows settings", "सेटिंग्स"] },
  { name: "Camera", target: "microsoft.windows.camera:", kind: "uri", aliases: ["camera", "कैमरा"] },
  { name: "Photos", target: "ms-photos:", kind: "uri", aliases: ["photos", "gallery", "फोटो", "फोटोज़"] },
  { name: "Microsoft Store", target: "ms-windows-store:", kind: "uri", aliases: ["store", "microsoft store", "स्टोर"] },
  { name: "WhatsApp", target: "shell:AppsFolder\\5319275A.WhatsAppDesktop_cv1g1gvanyjgm!App", kind: "uwp", aliases: ["whatsapp", "व्हाट्सएप"] },
  { name: "Spotify", target: "spotify", kind: "exe", aliases: ["spotify", "स्पॉटिफाई"] },
  { name: "CapCut", target: "CapCut", kind: "exe", aliases: ["capcut", "कैपकट"] },
  { name: "Adobe Photoshop", target: "Photoshop", kind: "exe", aliases: ["photoshop", "फोटोशॉप"] },
  { name: "VLC", target: "vlc", kind: "exe", aliases: ["vlc", "vlc player"] },
  { name: "Word", target: "winword", kind: "exe", aliases: ["word", "ms word", "microsoft word"] },
  { name: "Excel", target: "excel", kind: "exe", aliases: ["excel", "ms excel", "microsoft excel"] },
  { name: "PowerPoint", target: "powerpnt", kind: "exe", aliases: ["powerpoint", "ppt", "ms powerpoint"] },
];

const INSTANT_SITES = {
  youtube: "https://www.youtube.com",
  "यूट्यूब": "https://www.youtube.com",
  google: "https://www.google.com",
  "गूगल": "https://www.google.com",
  gmail: "https://mail.google.com",
  github: "https://github.com",
  chatgpt: "https://chatgpt.com",
  canva: "https://www.canva.com",
  instagram: "https://www.instagram.com",
  "whatsapp web": "https://web.whatsapp.com",
  "youtube music": "https://music.youtube.com",
};

const INSTANT_FOLDERS = {
  desktop: () => path.join(os.homedir(), "Desktop"),
  downloads: () => path.join(os.homedir(), "Downloads"),
  download: () => path.join(os.homedir(), "Downloads"),
  documents: () => path.join(os.homedir(), "Documents"),
  videos: () => path.join(os.homedir(), "Videos"),
  pictures: () => path.join(os.homedir(), "Pictures"),
  music: () => path.join(os.homedir(), "Music"),
};

class SaraTurboEngine {
  constructor({ dryRun = false, cachePath = CACHE_PATH } = {}) {
    this.dryRun = dryRun;
    this.cachePath = cachePath;
    this._cachedApps = [];
    this._loadCache();
  }

  _loadCache() {
    try {
      if (!fs.existsSync(this.cachePath)) return;
      const raw = JSON.parse(fs.readFileSync(this.cachePath, "utf8"));
      const list = Array.isArray(raw) ? raw : Array.isArray(raw.apps) ? raw.apps : [];
      this._cachedApps = list
        .filter((e) => e && e.name && e.target)
        .map((e) => ({
          name: String(e.name),
          target: String(e.target),
          kind: String(e.kind || "start_app"),
          aliases: Array.isArray(e.aliases) ? e.aliases.map((a) => String(a).toLowerCase()) : [String(e.name).toLowerCase()],
        }));
    } catch {
      this._cachedApps = [];
    }
  }

  /** Warm Windows StartApps cache in background without blocking Electron UI. */
  warmAppIndexInBackground() {
    if (!IS_WIN || this.dryRun) return;
    try {
      if (fs.existsSync(this.cachePath)) {
        const ageMs = Date.now() - fs.statSync(this.cachePath).mtimeMs;
        if (ageMs < 24 * 3600 * 1000 && this._cachedApps.length > 0) return;
      }
    } catch {}
    execFile(
      "powershell.exe",
      ["-NoProfile", "-NonInteractive", "-Command", "Get-StartApps | ConvertTo-Json -Compress"],
      { windowsHide: true, timeout: 12000, maxBuffer: 4 * 1024 * 1024 },
      (err, stdout) => {
        if (err || !stdout) return;
        try {
          const parsed = JSON.parse(stdout.trim());
          const arr = Array.isArray(parsed) ? parsed : [parsed];
          const entries = arr
            .filter((x) => x && x.Name && x.AppID)
            .map((x) => ({
              name: String(x.Name).trim(),
              target: `shell:AppsFolder\\${String(x.AppID).trim()}`,
              kind: "start_app",
              aliases: [String(x.Name).trim().toLowerCase()],
            }));
          fs.mkdirSync(path.dirname(this.cachePath), { recursive: true });
          fs.writeFileSync(this.cachePath, JSON.stringify({ updated_at: Date.now() / 1000, apps: entries }, null, 2));
          this._cachedApps = entries;
        } catch {}
      },
    );
  }

  /** Sub-millisecond intent match for Path A instant local actions. */
  match(rawInput) {
    const text = String(rawInput || "").trim();
    if (!text) return null;
    const low = text.toLowerCase().replace(/[.!?]+$/, "").trim();

    // Never hijack multi-step / compound instructions
    if (/\b(and then|then|aur phir|compare|research|generate pdf|edit video|trim|merge|write code)\b/i.test(low)) {
      return null;
    }

    // 1. Direct YouTube search ("youtube par lofi bajao", "play kesariya on youtube", "search X on youtube")
    const ytMatch =
      low.match(/^(?:youtube\s+(?:par|pe|mein|me|search)\s+)(.+?)(?:\s+(?:chalao|bajao|play|dikhao|search karo))?$/i) ||
      low.match(/^(?:play|search)\s+(.+?)\s+on\s+youtube$/i);
    if (ytMatch && ytMatch[1].trim()) {
      const q = ytMatch[1].trim();
      return {
        type: "url",
        label: `YouTube: ${q}`,
        target: `https://www.youtube.com/results?search_query=${encodeURIComponent(q)}`,
      };
    }

    // 2. Direct Google search ("google search X", "google par X search karo")
    const gMatch =
      low.match(/^(?:google\s+(?:search|par|pe)\s+)(.+?)(?:\s+(?:search karo|dikhao))?$/i) ||
      low.match(/^search\s+(.+?)\s+on\s+google$/i);
    if (gMatch && gMatch[1].trim()) {
      const q = gMatch[1].trim();
      return {
        type: "url",
        label: `Google: ${q}`,
        target: `https://www.google.com/search?q=${encodeURIComponent(q)}`,
      };
    }

    // 3. Volume & System controls
    if (/^(volume\s+up|increase\s+volume|awaz\s+badhao|volume\s+badhao)$/i.test(low)) {
      return { type: "system", action: "volume_up", label: "Volume Up" };
    }
    if (/^(volume\s+down|decrease\s+volume|awaz\s+kam\s+karo|volume\s+kam\s+karo)$/i.test(low)) {
      return { type: "system", action: "volume_down", label: "Volume Down" };
    }
    if (/^(mute|unmute|mute\s+volume|awaz\s+band\s+karo)$/i.test(low)) {
      return { type: "system", action: "volume_mute", label: "Toggle Mute" };
    }
    if (/^(lock\s+pc|lock\s+screen|computer\s+lock\s+karo|screen\s+lock\s+karo)$/i.test(low)) {
      return { type: "system", action: "lock_pc", label: "Lock PC" };
    }
    if (/^(show\s+desktop|minimize\s+all|sab\s+minimize\s+karo)$/i.test(low)) {
      return { type: "system", action: "show_desktop", label: "Show Desktop" };
    }
    if (/^(system\s+info|pc\s+info|computer\s+info|ram\s+check|cpu\s+check)$/i.test(low)) {
      return { type: "info", action: "sysinfo", label: "System Info" };
    }

    // 4. Open app / folder / website ("open X", "launch X", "start X", "X kholo", "X chalu karo")
    let targetQuery = null;
    const mPrefix = low.match(/^(?:open|launch|start|run|kholo|khol|खोलो|खोल)\s+(.+)$/i);
    const mSuffix = low.match(/^(.+?)\s+(?:kholo|khol\s+do|chalu\s+karo|open\s+karo|start\s+karo|खोलो|खोल\s+दो|चालू\s+करो)$/i);
    if (mPrefix) targetQuery = mPrefix[1].trim();
    else if (mSuffix) targetQuery = mSuffix[1].trim();

    if (targetQuery) {
      targetQuery = targetQuery.replace(/^(the|my|app|folder)\s+/i, "").trim();

      // Folder match
      if (INSTANT_FOLDERS[targetQuery]) {
        return { type: "folder", label: targetQuery, target: INSTANT_FOLDERS[targetQuery]() };
      }

      // Website match
      if (INSTANT_SITES[targetQuery]) {
        return { type: "url", label: targetQuery, target: INSTANT_SITES[targetQuery] };
      }

      // Direct URL
      if (/^https?:\/\//i.test(targetQuery) || /^[a-z0-9-]+\.(com|in|org|io|dev|net|ai)$/i.test(targetQuery)) {
        const url = /^https?:\/\//i.test(targetQuery) ? targetQuery : `https://${targetQuery}`;
        return { type: "url", label: targetQuery, target: url };
      }

      // Cached Windows StartApps (exact or alias first, then prefix)
      const allApps = [...this._cachedApps, ...INSTANT_APPS];
      for (const app of allApps) {
        if (app.name.toLowerCase() === targetQuery || app.aliases.includes(targetQuery)) {
          return { type: "app", label: app.name, target: app.target, kind: app.kind };
        }
      }
      const prefixHits = allApps.filter((a) => a.name.toLowerCase().startsWith(targetQuery));
      if (prefixHits.length === 1) {
        return { type: "app", label: prefixHits[0].name, target: prefixHits[0].target, kind: prefixHits[0].kind };
      }
    }

    return null;
  }

  /** Execute matched instant command in <15ms with zero LLM overhead. */
  execute(rawInput) {
    const t0 = performance.now();
    const matched = this.match(rawInput);
    if (!matched) return { handled: false };

    if (matched.type === "info" && matched.action === "sysinfo") {
      const freeMb = Math.round(os.freemem() / 1048576);
      const totalMb = Math.round(os.totalmem() / 1048576);
      const cpus = os.cpus()?.length || 1;
      const ms = +(performance.now() - t0).toFixed(2);
      return {
        handled: true,
        ok: true,
        elapsedMs: ms,
        summary: `RAM: ${totalMb - freeMb}/${totalMb} MB used · ${cpus} CPU threads (${ms} ms)`,
      };
    }

    if (this.dryRun || !IS_WIN) {
      const ms = +(performance.now() - t0).toFixed(2);
      return {
        handled: true,
        ok: true,
        elapsedMs: ms,
        summary: `[Turbo ${ms} ms] ${matched.label}`,
        matched,
      };
    }

    try {
      if (matched.type === "url" || matched.type === "folder") {
        spawn("explorer.exe", [matched.target], { detached: true, stdio: "ignore", windowsHide: true }).unref();
      } else if (matched.type === "app") {
        if (matched.kind === "uwp" || matched.kind === "start_app" || matched.target.startsWith("shell:AppsFolder\\")) {
          spawn("explorer.exe", [matched.target], { detached: true, stdio: "ignore", windowsHide: true }).unref();
        } else {
          spawn("cmd.exe", ["/c", "start", "", matched.target], { detached: true, stdio: "ignore", windowsHide: true }).unref();
        }
      } else if (matched.type === "system") {
        const psMap = {
          volume_up: "(New-Object -ComObject WScript.Shell).SendKeys([char]175)",
          volume_down: "(New-Object -ComObject WScript.Shell).SendKeys([char]174)",
          volume_mute: "(New-Object -ComObject WScript.Shell).SendKeys([char]173)",
          lock_pc: "rundll32.exe user32.dll,LockWorkStation",
          show_desktop: "(New-Object -ComObject Shell.Application).ToggleDesktop()",
        };
        const cmd = psMap[matched.action];
        if (cmd) {
          spawn("powershell.exe", ["-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden", "-Command", cmd], {
            detached: true,
            stdio: "ignore",
            windowsHide: true,
          }).unref();
        }
      }
      const ms = +(performance.now() - t0).toFixed(2);
      return { handled: true, ok: true, elapsedMs: ms, summary: `Opened ${matched.label} (${ms} ms)`, matched };
    } catch (err) {
      return { handled: true, ok: false, summary: `Turbo failed: ${err.message}` };
    }
  }
}

module.exports = { SaraTurboEngine, INSTANT_APPS };
