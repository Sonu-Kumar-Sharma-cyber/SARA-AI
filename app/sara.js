const { BrowserWindow, ipcMain, app, shell } = require("electron");
const path = require("node:path"),
  fs = require("node:fs"),
  { promisify } = require("node:util"),
  { spawn, execFile } = require("node:child_process");

const {
  translateCommand,
  search,
  splitCommand,
  followUp,
} = require("./sara-commands");
function chrome() {
  for (const key of ["ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"]) {
    const root = process.env[key];
    if (!root) continue;
    const exe = path.join(
      root,
      "Google",
      "Chrome",
      "Application",
      "chrome.exe",
    );
    if (fs.existsSync(exe)) return exe;
  }
  throw Error("Chrome installation not found.");
}
// Open a page in Chrome and say where it opened. chrome() only knows the
// Windows install folders. macOS finds Chrome by name, and without Chrome the
// page opens in the default browser, as it does on Linux.
async function openPage(url, platform = process.platform) {
  if (platform === "win32") {
    await new Promise((resolve, reject) => {
      const child = spawn(chrome(), ["--new-tab", url], {
        stdio: "ignore",
        detached: true,
      });
      child.once("error", reject);
      child.once("spawn", () => {
        child.unref();
        resolve();
      });
    });
    return "Chrome";
  }
  if (platform === "darwin")
    try {
      await promisify(execFile)("/usr/bin/open", ["-a", "Google Chrome", url]);
      return "Chrome";
    } catch {
      // Chrome isn't installed. The default browser will do.
    }
  await shell.openExternal(url);
  return "your browser";
}
// PowerShell can't read scripts inside the app archive. They ship unpacked.
const script = (name) =>
  path
    .join(__dirname, name)
    .replace("app.asar" + path.sep, "app.asar.unpacked" + path.sep);
const windows = process.platform === "win32";
// The offline Freefall test needs the developer's Python environment.
const labPython = path.resolve(__dirname, "../../.sara-env/Scripts/python.exe");
function start(adapter) {
  const { nativeTheme } = require("electron");
  const themePath = path.join(app.getPath("userData"), "sara-theme.txt");
  const themes = ["system", "dark", "light"];
  try {
    const t = fs.readFileSync(themePath, "utf8").trim();
    if (themes.includes(t)) nativeTheme.themeSource = t;
    else nativeTheme.themeSource = "dark";
  } catch {
    nativeTheme.themeSource = "dark";
  }
  // A soft chime tells the person SARA heard them, like a smart speaker.
  const soundPath = path.join(app.getPath("userData"), "sara-sound.txt");
  let sound = true;
  try {
    sound = fs.readFileSync(soundPath, "utf8") !== "off";
  } catch {}
  let listener,
    wakeState = "off",
    // "live" or "local" while the person wants Hey SARA. An AI voice session
    // pauses the listener; it comes back when that session ends.
    wakeMode = null,
    idle,
    waiting = 0,
    pending = false;
  const state = () => ({
    ...adapter.state(),
    theme: nativeTheme.themeSource,
    wake: wakeState,
    sound,
    // Hey SARA, dictation and spoken replies use Windows speech.
    windows,
    lab: windows && fs.existsSync(labPython),
  });
  let chimed = 0;
  function chime(kind = "on") {
    if (!sound || pulse.isDestroyed()) return;
    const now = Date.now();
    // Hey SARA followed by the voice session starting is one moment, one sound.
    if (kind === "on" && now - chimed < 1500) return;
    chimed = now;
    pulse.webContents.send("sara:chime", kind);
  }
  function disableWake() {
    clearTimeout(idle);
    wakeState = "off";
    if (listener) {
      listener.kill();
      listener = null;
    }
  }
  function enableWake(cloud) {
    wakeMode = cloud ? "live" : "local";
    const { Listener } = require("./wake");
    const session = new Listener();
    const { SystemRoot, APPDATA, LOCALAPPDATA, USERPROFILE, TEMP, PATH } =
      process.env;
    const child = (listener = spawn(
      path.join(SystemRoot, "System32/WindowsPowerShell/v1.0/powershell.exe"),
      ["-NoProfile", "-NonInteractive", "-File", script("wake.ps1")],
      {
        env: { SystemRoot, APPDATA, LOCALAPPDATA, USERPROFILE, TEMP, PATH },
        windowsHide: true,
        stdio: ["ignore", "pipe", "ignore"],
      },
    ));
    wakeState = "starting";
    notify("wake", "Starting local speech recognition");
    const failed = () => {
      if (listener === child) {
        disableWake();
        notify(
          "error",
          "Check microphone permission and Windows English (US) speech.",
        );
      }
    };
    child.on("error", failed);
    child.on("exit", failed);
    require("node:readline")
      .createInterface({ input: child.stdout })
      .on("line", async (line) => {
        if (listener !== child) return;
        const standby = () => {
          wakeState = cloud ? "armed" : "standby";
          notify(
            "wake",
            cloud ? "Say Hey SARA to start AI voice" : "Say Hey SARA to wake",
          );
        };
        if (line === "READY") {
          standby();
          return;
        }
        // Heard without enough confidence: never run it. Stop still stops.
        if (line.startsWith("UNSURE ")) {
          const doubt = session.doubt(line.slice(7));
          if (doubt === "stop") {
            chime("off");
            halt();
          } else if (doubt)
            notify("wake", "Did you say “" + doubt + "”? Say it again.");
          return;
        }
        if (!line.startsWith("HEARD ")) return;
        const cmd = session.hear(line.slice(6), Date.now(), cloud);
        if (!cmd) return;
        if (cmd === "stop") {
          chime("off");
          halt();
          return;
        }
        const startLive = cloud && cmd === "wake";
        clearTimeout(idle);
        if (cmd === "sleep") {
          chime("off");
          generation++;
          waiting++;
          standby();
          return;
        }
        chime("on");
        wakeState = cloud ? "armed" : "awake";
        idle = setTimeout(standby, 30000);
        if (cmd === "help") {
          notify(
            "wake",
            "Try open Notepad, open Chrome, open calculator, scroll down or show numbers.",
          );
          return;
        }
        if (cmd === "wake" && !cloud) {
          notify("wake", "Listening for commands for 30 seconds");
          return;
        }
        // Busy: hold the newest command and run it as soon as SARA is free.
        const turn = ++waiting;
        const busy = () => pending || openingPage || adapter.state().active;
        if (busy()) {
          notify("wake", "Ek second, yeh agla karungi · " + cmd);
          for (let i = 0; i < 60 && busy(); i++) {
            await new Promise((r) => setTimeout(r, 250));
            // A newer command, Stop or sleep replaces this one.
            if (turn !== waiting || listener !== child) return;
          }
          if (busy()) {
            notify("wake", "Busy. Repeat when ready.");
            return;
          }
        }
        const token = ++generation;
        pending = true;
        if (startLive) {
          disableWake();
          notify(
            "wake",
            "Starting AI voice. Wait for Listening before speaking.",
          );
        } else notify("wake", "Heard · " + cmd);
        try {
          if (cmd === "youtube search") {
            disableWake();
            show();
            await new Promise((r) => setTimeout(r, 100));
            if (token === generation && !w.isDestroyed())
              dictate("YouTube par ");
            return;
          }
          if (cmd === "open youtube") {
            await web(cmd);
            return;
          }
          if (w.isFocused()) w.minimize();
          await new Promise((r) => setTimeout(r, 100));
          if (
            token !== generation ||
            w.isDestroyed() ||
            adapter.state().active ||
            (!startLive && listener !== child) ||
            (startLive && !adapter.state().direct)
          )
            return;
          await adapter.dispatch(
            startLive ? "voice" : "send",
            startLive ? "" : cmd,
          );
        } catch {
          notify("error", "Command interrupted");
        } finally {
          pending = false;
        }
      });
  }
  // Fit the dashboard on small or scaled screens, centered in the work area.
  const area = require("electron").screen.getPrimaryDisplay().workArea;
  const width = Math.min(1060, area.width - 48),
    height = Math.min(738, area.height - 48);
  const w = new BrowserWindow({
    width,
    height,
    x: Math.round(area.x + (area.width - width) / 2),
    y: Math.round(area.y + (area.height - height) / 2),
    minWidth: Math.min(920, width),
    minHeight: Math.min(600, height),
    show: false,
    backgroundColor: "#090c16",
    autoHideMenuBar: true,
    title: "SARA",
    icon: path.join(__dirname, windows ? "../assets/icon.ico" : "../assets/sara.png"),
    webPreferences: {
      preload: path.join(__dirname, "sara-preload.js"),
      sandbox: true,
      contextIsolation: true,
      nodeIntegration: false,
    },
  });
  w.removeMenu();
  w.webContents.setWindowOpenHandler(() => ({ action: "deny" }));
  w.webContents.on("will-navigate", (e) => e.preventDefault());
  let generation = 0,
    lab,
    openingPage = false,
    dictation,
    fade,
    speaker,
    speak = true;
  function stopVoiceAudio() {
    if (!pulse.isDestroyed()) pulse.webContents.send("sara:audio", { stop: true });
    if (!w.isDestroyed()) w.webContents.send("sara:audio", { stop: true });
  }
  function speakWithWindows(text) {
    if (!windows || !text) return;
    if (speaker) speaker.kill();
    const { SystemRoot, APPDATA, LOCALAPPDATA, USERPROFILE, TEMP, PATH } =
      process.env;
    const p = (speaker = spawn(
      path.join(SystemRoot, "System32/WindowsPowerShell/v1.0/powershell.exe"),
      ["-NoProfile", "-NonInteractive", "-File", script("speak.ps1")],
      {
        env: { SystemRoot, APPDATA, LOCALAPPDATA, USERPROFILE, TEMP, PATH },
        windowsHide: true,
        stdio: ["pipe", "ignore", "ignore"],
      },
    ));
    p.on("error", () => notify("error", "Speech unavailable"));
    p.on("exit", (code) => {
      if (speaker === p) {
        speaker = null;
        if (code) notify("error", "Windows speech could not play");
      }
    });
    p.stdin.on("error", () => {});
    p.stdin.end(String(text).slice(0, 450));
  }
  function speakReply(text) {
    const currentState = adapter.state();
    if (listener || dictation || currentState.voice || !text) return;
    if (currentState.sara?.elevenLabsEnabled && adapter.saraSpeak) {
      if (speaker) {
        speaker.kill();
        speaker = null;
      }
      adapter
        .saraSpeak(String(text).slice(0, 600))
        .then((dataUrl) => {
          if (!pulse.isDestroyed() && dataUrl)
            pulse.webContents.send("sara:audio", { dataUrl });
        })
        .catch((err) => {
          notify(
            "ready",
            (err?.message || "ElevenLabs unavailable") + " — using Windows voice",
          );
          speakWithWindows(text);
        });
      return;
    }
    if (!speak || !windows) return;
    speakWithWindows(text);
  }
  const pulse = new BrowserWindow({
    width: 340,
    height: 84,
    show: false,
    frame: false,
    transparent: true,
    focusable: false,
    alwaysOnTop: true,
    resizable: false,
    skipTaskbar: true,
    hasShadow: false,
    webPreferences: {
      preload: path.join(__dirname, "pulse-preload.js"),
      // The chime plays without a click, even while the card is hidden.
      autoplayPolicy: "no-user-gesture-required",
      backgroundThrottling: false,
      sandbox: true,
      contextIsolation: true,
      nodeIntegration: false,
    },
  });
  pulse.setIgnoreMouseEvents(true);
  pulse.setContentProtection(true);
  pulse.loadFile(path.join(__dirname, "pulse.html"));
  w.on("restore", () => pulse.isDestroyed() || pulse.hide());
  const notify = (kind, text = "") => {
    if (kind === "voice" || kind === "stop") disableWake();
    if (kind === "voice") chime("on");
    if (kind === "mute" || kind === "unmute") chime(kind);
    if (kind === "ended") {
      chime("off");
      // Hands-free: listen for Hey SARA again once the AI voice session ends.
      if (wakeMode && !listener && !w.isDestroyed())
        setTimeout(() => {
          if (
            wakeMode &&
            !listener &&
            !w.isDestroyed() &&
            !adapter.state().voice
          )
            enableWake(wakeMode === "live");
        }, 900);
    }
    if (!w.isDestroyed())
      w.webContents.send("sara:event", { kind, text, ...state() });
    if (pulse.isDestroyed() || w.isDestroyed()) return;
    if (kind === "stop") {
      pulse.hide();
      return;
    }
    // On a Mac with a notch the island already shows this.
    if (
      !w.isFocused() &&
      !adapter.island?.() &&
      [
        "voice",
        "heard",
        "missed",
        "wake",
        "step",
        "busy",
        "done",
        "review",
        "notice",
        "reply",
        "paused",
      ].includes(kind)
    ) {
      const a = require("electron").screen.getPrimaryDisplay().workArea;
      const [width, height] = pulse.getSize();
      pulse.setPosition(a.x + a.width - width - 8, a.y + a.height - height - 8);
      pulse.webContents.send("sara:pulse", { kind, text });
      pulse.showInactive();
      clearTimeout(fade);
      // A question or a pause stays until the next event; news fades.
      const keep = ["review", "paused", "notice"].includes(kind);
      fade = setTimeout(
        () => {
          if (pulse.isDestroyed()) return;
          pulse.webContents.send("sara:pulse", null);
          fade = setTimeout(() => pulse.isDestroyed() || pulse.hide(), 260);
        },
        keep ? 9000 : kind === "voice" || kind === "wake" ? 4200 : 3200,
      );
    }
  };
  function halt() {
    wakeMode = null;
    expires = 0;
    disableWake();
    generation++;
    stopVoiceAudio();
    if (speaker) {
      speaker.kill();
      speaker = null;
    }
    if (dictation) {
      dictation.kill();
      dictation = null;
    }
    if (lab) {
      lab.kill();
      lab = null;
    }
    adapter.stop();
    notify("stop", "Session stopped");
  }
  function dictate(prefix = "") {
    const { SystemRoot, APPDATA, LOCALAPPDATA, USERPROFILE, TEMP, PATH } =
      process.env;
    const p = (dictation = spawn(
      path.join(SystemRoot, "System32/WindowsPowerShell/v1.0/powershell.exe"),
      ["-NoProfile", "-NonInteractive", "-File", script("dictate.ps1")],
      {
        env: { SystemRoot, APPDATA, LOCALAPPDATA, USERPROFILE, TEMP, PATH },
        windowsHide: true,
        stdio: ["ignore", "pipe", "ignore"],
      },
    ));
    adapter.dictating?.();
    notify("dictating", "Starting Windows speech • English US");
    const resumeToken = generation;
    async function end(text) {
      if (dictation !== p) return;
      dictation = null;
      p.kill();
      if (prefix) {
        if (text?.trim()) await web(prefix + text.trim().slice(0, 300));
        else notify("error", "I missed the search. Say YouTube search again.");
        if (
          !w.isDestroyed() &&
          !listener &&
          !adapter.state().active &&
          resumeToken === generation
        )
          enableWake(wakeMode === "live");
        return;
      }
      if (text)
        w.webContents.send(
          "sara:transcript",
          prefix + text.slice(0, prefix ? 300 : 1500),
        );
      notify(
        text ? "dictated" : "error",
        text
          ? "Voice draft ready • review and send"
          : "No speech detected. Check your Windows microphone.",
      );
    }
    require("node:readline")
      .createInterface({ input: p.stdout })
      .on("line", (s) => {
        if (dictation !== p) return;
        if (s === "READY" && prefix)
          notify("dictating", "What should I search for on YouTube?");
        else if (s === "READY")
          notify("dictating", "Listening locally • one English command");
        if (s.startsWith("TEXT ")) end(s.slice(5));
      });
    p.on("exit", () => end());
    p.on("error", () => end());
    setTimeout(() => end(), 20000).unref();
  }
  function show() {
    if (!w.isDestroyed()) {
      w.restore();
      w.show();
      w.focus();
    }
  }
  function demo() {
    const env = {
      SystemRoot: process.env.SystemRoot,
      LOCALAPPDATA: process.env.LOCALAPPDATA,
      APPDATA: process.env.APPDATA,
      USERPROFILE: process.env.USERPROFILE,
      PATH: process.env.PATH,
      TEMP: process.env.TEMP,
    };
    const child = (lab = spawn(
      labPython,
      ["-B", path.join(__dirname, "lab.py")],
      { env, windowsHide: true, stdio: ["ignore", "pipe", "ignore"] },
    ));
    notify("lab", "Freefall • starting offline test");
    require("node:readline")
      .createInterface({ input: child.stdout })
      .on("line", (s) => {
        if (lab === child && s.length < 120) notify("lab", s);
      });
    child.on("error", () => {
      if (lab === child) {
        lab = null;
        notify("error", "Freefall environment unavailable");
      }
    });
    child.on("exit", (code) => {
      if (lab === child) {
        lab = null;
        notify(
          code ? "error" : "done",
          code ? "Freefall test failed" : "Offline test completed",
        );
      }
    });
  }
  let lastSite,
    expires = 0;
  async function web(text, chained = false) {
    const dest = search(text, Date.now() < expires ? lastSite : undefined);
    if (!dest) return false;
    if (openingPage) {
      notify("error", "Finish the current task first.");
      return "blocked";
    }
    if (!chained) adapter.dropChain?.();
    if (dest === "query") {
      show();
      w.webContents.send(
        "sara:transcript",
        /google/i.test(text) ? "Google par " : "YouTube par ",
      );
      notify(
        "error",
        "Enter your search after the site name, then press Send.",
      );
      return "blocked";
    }
    const id = generation;
    openingPage = true;
    adapter.webCommand?.();
    try {
      // The site is open already: use that tab instead of a new one.
      const reused = await adapter.reusePage?.(dest);
      if (id !== generation) return "blocked";
      const where = reused ? "the tab that was open" : await openPage(dest);
      if (id === generation) {
        adapter.opened?.(dest, where);
        lastSite = dest.startsWith("https://www.youtube.com/")
          ? "youtube"
          : "google";
        expires = Date.now() + 120000;
        notify("done", "Opened " + lastSite + " in " + where);
        return "opened";
      }
    } catch {
      if (id === generation)
        notify("error", "Browser action interrupted. Check the active window.");
    } finally {
      openingPage = false;
    }
    return "blocked";
  }
  ipcMain.handle("sara:action", async (e, op, data) => {
    if (
      w.isDestroyed() ||
      e.sender !== w.webContents ||
      e.senderFrame !== w.webContents.mainFrame
    )
      return;
    if (op === "state") return state();
    if (op === "saraConfig") {
      try {
        adapter.saraConfig?.(data || {});
        return state();
      } catch (err) {
        return err?.message || "Could not save SARA API settings.";
      }
    }
    if (op === "saraVerifyEleven") {
      try {
        return await adapter.saraVerifyEleven?.(data?.apiKey);
      } catch (err) {
        return err?.message || "Could not verify ElevenLabs API key.";
      }
    }
    if (op === "saraVoices") {
      try {
        const voices = await adapter.saraVoices?.(data?.apiKey);
        return { voices };
      } catch (err) {
        return err?.message || "Could not load ElevenLabs voices.";
      }
    }
    if (op === "saraTestVoice") {
      const sample =
        (typeof data?.text === "string" && data.text.trim()) ||
        "Namaste! Main SARA hoon, aapki personal AI assistant. Bataiye, aaj main aapki kya madad kar sakti hoon?";
      try {
        const dataUrl = await adapter.saraSpeak?.(sample, data || {});
        if (!pulse.isDestroyed() && dataUrl)
          pulse.webContents.send("sara:audio", { dataUrl });
        return { ok: true, dataUrl };
      } catch (err) {
        if (windows) {
          speakWithWindows(sample);
          return { ok: true, fallback: true, note: err?.message || "Using Windows voice." };
        }
        return err?.message || "Could not test ElevenLabs voice.";
      }
    }
    if (op === "saraChat") {
      try {
        const text = typeof data?.text === "string" ? data.text.trim() : "";
        const speakOut = data?.speak !== false;
        const reqId = data?.reqId || String(Date.now());
        const result = await adapter.saraChat?.(text, speakOut, {
          onChunk: (delta, fullText) => {
            if (!w.isDestroyed())
              w.webContents.send("sara:chat-stream", { reqId, delta, fullText });
          },
          onAudio: ({ audioDataUrl, audioError }) => {
            if (audioDataUrl && !pulse.isDestroyed())
              pulse.webContents.send("sara:audio", { dataUrl: audioDataUrl });
            if (!w.isDestroyed())
              w.webContents.send("sara:chat-audio", { reqId, audioDataUrl, audioError });
          },
        });
        return result;
      } catch (err) {
        return err?.message || "SARA could not reply right now.";
      }
    }
    if (op === "saraClearChat") {
      return adapter.saraClearChat?.() || { ok: true };
    }
    if (op === "saraStopAudio") {
      stopVoiceAudio();
      return { ok: true };
    }
    if (op === "saraTranscribe") {
      try {
        return await adapter.saraTranscribe?.(data?.audio, data?.mimeType);
      } catch (err) {
        return err?.message || "Could not transcribe voice.";
      }
    }
    if (op === "saraDoctor") {
      try {
        return adapter.saraDoctor?.();
      } catch (err) {
        return err?.message || "Could not run SARA Doctor.";
      }
    }
    if (op === "saraMemory") {
      try {
        adapter.saraMemoryOp?.(data?.op, data?.payload || {});
        return state();
      } catch (err) {
        return err?.message || "Could not update SARA memory.";
      }
    }
    if (op === "cortexOp") {
      try {
        return adapter.cortexOp?.(data?.op, data?.payload || {});
      } catch (err) {
        return err?.message || "SARA Cortex action failed.";
      }
    }
    if (op === "guardianProfile") {
      try {
        return adapter.guardianProfile?.(data?.profile);
      } catch (err) {
        return err?.message || "Could not switch performance profile.";
      }
    }
    if (op === "studioOp") {
      try {
        return await adapter.studioOp?.(data?.op, data?.payload || {}, w, (prog) => {
          if (!w.isDestroyed()) w.webContents.send("sara:studio-progress", prog);
        });
      } catch (err) {
        return err?.message || "SARA Studio action failed.";
      }
    }
    if (op === "saraBenchmark") {
      try {
        return await adapter.saraBenchmark?.();
      } catch (err) {
        return err?.message || "SARA benchmark failed.";
      }
    }
    if (
      [
        "chooseFile",
        "showFile",
        "forgetFile",
        "routine",
        "spaceShortcuts",
        "shareDesktop",
      ].includes(op)
    ) {
      if (!w.isFocused() || adapter.state().active || occupied())
        return "Stop the current task first.";
      await adapter.taskSetting(op, data, w);
      return state();
    }
    if (op === "analytics" && typeof data === "boolean" && w.isFocused()) {
      await adapter.setAnalytics(data);
      return state();
    }
    if (op === "scan" || op === "install" || op === "daily") {
      if (op === "daily" && typeof data === "boolean") adapter.daily(data);
      if (op === "scan") await adapter.scan();
      if (op === "install" && typeof data === "string")
        await adapter.install(data);
      return state();
    }
    if (op === "theme" && themes.includes(data)) {
      nativeTheme.themeSource = data;
      fs.writeFileSync(themePath, data);
      return state();
    }
    if (op === "sound") {
      sound = data === true;
      fs.writeFileSync(soundPath, sound ? "on" : "off");
      if (sound) {
        chimed = 0;
        chime("on");
      }
      return state();
    }
    if (op === "liveReplies" && typeof data === "boolean" && w.isFocused()) {
      adapter.liveReplies(data);
      return state();
    }
    if (op === "speak") {
      speak = data === true;
      if (!speak && speaker) {
        speaker.kill();
        speaker = null;
      }
      notify(
        "note",
        speak ? "Spoken replies enabled for text tasks" : "Replies muted",
      );
      return;
    }
    if (
      op === "stop" ||
      (op === "send" &&
        typeof data === "string" &&
        /^(stop|ruko|रुको)$/i.test(data.trim()))
    )
      return halt();
    if (op === "quit") return app.quit();
    if (
      op === "send" &&
      typeof data === "string" &&
      data.length <= 1500 &&
      adapter.queueFollowUp(data)
    )
      return;
    if (openingPage || lab || dictation || pending || adapter.state().active)
      return "Stop the current task first.";
    if (op === "wake") {
      if (listener) {
        halt();
        return;
      }
      const cloud = data === "live";
      if (cloud && !adapter.state().direct)
        return "Connect a direct voice provider first.";
      if (speaker) {
        speaker.kill();
        speaker = null;
      }
      enableWake(cloud);
      return;
    }
    if (listener && op !== "bar") {
      disableWake();
      notify("sync", "Wake listening paused");
    }
    if (op === "voice-settings") {
      await adapter.panel("voice");
      return;
    }
    if (op === "dictate" || op === "voice") {
      if (speaker) {
        speaker.kill();
        speaker = null;
      }
      if (op === "dictate" || !adapter.state().direct) {
        dictate();
        return;
      }
    }
    if (op === "demo") {
      demo();
      return;
    }
    if (
      !["bar", "voice", "ai", "main", "ask", "send", "key", "server"].includes(
        op,
      )
    )
      return;
    const id = ++generation;
    const text = op === "send" && typeof data === "string" ? data.trim() : "";
    if (op === "send" && (!text || text.length > 1500))
      return "Use a command up to 1,500 characters.";
    if (op === "send" && (await web(text))) return;
    if (["main", "ai", "ask", "key", "server"].includes(op)) {
      await adapter.panel(op);
      return;
    }
    notify(
      "route",
      op === "bar"
        ? "Floating controls opened"
        : op === "voice"
          ? "Voice requested"
          : "Command submitted",
    );
    // Keep foreground permission until Windows has activated the chosen app.
    // Minimizing first can hand the keyboard to an unrelated window.
    if (op === "send" && adapter.directOpen(text)) {
      await adapter.dispatch(op, text);
      return;
    }
    w.minimize();
    await new Promise((r) => setTimeout(r, 360));
    if (id === generation && !w.isDestroyed()) await adapter.dispatch(op, text);
  });
  w.once("closed", () => {
    disableWake();
    if (speaker) speaker.kill();
    if (dictation) dictation.kill();
    if (lab) lab.kill();
    clearTimeout(fade);
    app.quit();
  });
  w.once("ready-to-show", () => {
    if (!adapter.hidden) show();
    notify("ready", "Windows controller ready");
  });
  w.loadFile(path.join(__dirname, "sara.html"));
  const occupied = () =>
    !!(openingPage || lab || dictation || pending || speaker);
  return {
    sendCortexUpdate: (snap) => { if (!w.isDestroyed()) w.webContents.send('sara:cortex-update', snap); },

    notify,
    show,
    speakReply,
    web,
    window: w,
    occupied,
    acknowledge: () => chime("complete"),
  };
}
module.exports = {
  start,
  translateCommand,
  search,
  splitCommand,
  followUp,
  chrome,
};
