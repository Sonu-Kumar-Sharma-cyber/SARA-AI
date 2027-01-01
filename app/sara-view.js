const $ = (id) => document.getElementById(id),
  all = (q) => document.querySelectorAll(q);
const icons = {
  home: "M3 10 12 3 21 10V21H15V14H9V21H3Z",
  chat: "M21 12a8 8 0 0 1-8 8H5l2.5-3A8 8 0 1 1 21 12Z",
  mic: "M9 6a3 3 0 0 1 6 0v5a3 3 0 0 1-6 0ZM5 10a7 7 0 0 0 14 0M12 17v4",
  link: "M9 14l6-6M7 10l-2 2a5 5 0 0 0 7 7l2-2M10 7l2-2a5 5 0 0 1 7 7l-2 2",
  clock: "M3 12a9 9 0 1 0 18 0 9 9 0 1 0-18 0M12 7v5l4 2",
  float: "M2 5h20v14H2ZM11 11h8v5h-8Z",
  settings:
    "M3 7h4m4 0h10M3 17h10m4 0h4M7 7a2 2 0 1 0 4 0 2 2 0 1 0-4 0M13 17a2 2 0 1 0 4 0 2 2 0 1 0-4 0",
  arrow: "M12 20V4M5 11l7-7 7 7",
};
for (const i of all("[data-icon]"))
  i.innerHTML =
    '<svg viewBox="0 0 24 24"><path d="' + icons[i.dataset.icon] + '"/></svg>';
let modeChosen = false;
let current = {},
  toastTimer,
  lab = false,
  dictating = false,
  saraBusy = false,
  localAudio = null;

function playLocalAudio(dataUrl) {
  if (localAudio) {
    try {
      localAudio.pause();
      localAudio.src = "";
    } catch {}
    localAudio = null;
  }
  if (!dataUrl) return;
  const player = new Audio(dataUrl);
  localAudio = player;
  player.onended = () => {
    if (localAudio === player) localAudio = null;
  };
  player.play().catch(() => {});
}

pilot.audio?.((payload) => {
  if (!payload || payload.stop) playLocalAudio(null);
});

function dismissWelcome() {
  const card = $("welcomeHi");
  if (!card || card.hidden) return;
  card.classList.add("hiding");
  setTimeout(() => {
    card.hidden = true;
    card.classList.remove("hiding");
  }, 280);
}
if ($("welcomeClose")) $("welcomeClose").onclick = dismissWelcome;
if ($("welcomeOk")) $("welcomeOk").onclick = dismissWelcome;
if ($("welcomeTalk")) {
  $("welcomeTalk").onclick = () => {
    dismissWelcome();
    tab("chat");
  };
}
setTimeout(dismissWelcome, 6500);

function tab(id) {
  dismissWelcome();
  for (const s of all("section")) s.hidden = s.id !== id;
  for (const b of all("nav button"))
    b.classList.toggle("selected", b.dataset.tab === id);
  if (id === "chat") $("chatInput")?.focus();
}
function toast(msg) {
  $("toast").hidden = false;
  $("toast").textContent = msg;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => ($("toast").hidden = true), 4500);
}
function mode() {
  const live = $("mode").value === "live";
  $("modeInfo").textContent = live
    ? "Say “Hey SARA, open Chrome” for a shortcut. For AI, say “Hey SARA” and wait for Listening. Your provider can receive audio and primary screen images. Charges may apply."
    : "Only the listed commands run. No cloud audio. After 30 seconds of silence, say Hey SARA again.";
}
function paintUpdate(d) {
  const { phase, version, percent } = d.update || {};
  const button = $("upgrade");
  const labels = {
    checking: "Checking…",
    available: "Install & restart",
    downloading: "Downloading " + percent + "%",
    installing: "Restarting…",
    waiting: "Restart to update",
    manual: "View release ↗",
    retry: "Retry install",
    offline: "Retry check",
  };
  const label = labels[phase] || "Check for updates";
  const downloading = phase === "downloading";
  const box = $("updates");
  box.dataset.phase = phase || "idle";
  button.setAttribute("aria-label", label);
  button.disabled = ["checking", "downloading", "installing"].includes(phase);
  button.classList.toggle("new", !!version && !button.disabled);
  const titles = {
    current: "Up to date",
    offline: "Could not connect",
    retry: "Update failed",
    waiting: "Ready to restart",
    available: "Update available",
    manual: "Manual update",
    checking: "Checking for updates…",
    installing: "Restarting SARA…",
    downloading: "Downloading update",
  };
  const hints = {
    available: "Click to install and restart SARA.",
    current: "Click to check again.",
    waiting: "End your session, then click to restart.",
    downloading:
      "SARA will restart after the download unless a session is active.",
    offline: "Check your connection and click to retry.",
    retry: "Click to retry the installation.",
    manual: "Click to open the release page.",
  };
  $("release").textContent = titles[phase] || label;
  $("updatePercent").textContent = downloading ? percent + "%" : "";
  $("updateBar").hidden = !downloading;
  $("updateBar").value = percent || 0;
  $("updateHint").textContent =
    "SARA " +
    (version || d.version) +
    (hints[phase] ? " · " + hints[phase] : "");
  $("daily").checked = d.daily && d.packaged;
  $("daily").parentElement.hidden = !d.packaged;
}
$("upgrade").onclick = () => {
  const version = current?.update?.version;
  return version ? action("install", version) : action("scan");
};
$("daily").onchange = () => action("daily", $("daily").checked);

function paintSara(sara) {
  if (!sara) return;
  const gBadge = $("saraGeminiBadge");
  const eBadge = $("saraElevenBadge");
  if (sara.geminiEnv) {
    gBadge.textContent = `✓ Active (${sara.geminiEnv})`;
    gBadge.classList.add("saved");
  } else if (sara.geminiSaved || sara.geminiReady) {
    gBadge.textContent = sara.geminiKeyHint
      ? `✓ Saved (${sara.geminiKeyHint})`
      : "✓ Saved & Active";
    gBadge.classList.add("saved");
  } else {
    gBadge.textContent = "Not set";
    gBadge.classList.remove("saved");
  }
  $("saraGeminiKey").placeholder = sara.geminiReady
    ? "Saved key active (leave blank to keep, or paste new key to replace)"
    : "Paste your Gemini API key (AIza...)";

  if (sara.elevenLabsEnv) {
    eBadge.textContent = `✓ Active (${sara.elevenLabsEnv})`;
    eBadge.classList.add("saved");
  } else if (sara.elevenLabsSaved || sara.elevenLabsKeyHint) {
    eBadge.textContent = sara.elevenLabsKeyHint
      ? `✓ Saved (${sara.elevenLabsKeyHint})`
      : "✓ Saved & Active";
    eBadge.classList.add("saved");
  } else {
    eBadge.textContent = "Not set";
    eBadge.classList.remove("saved");
  }
  $("saraElevenKey").placeholder =
    sara.elevenLabsSaved || sara.elevenLabsEnv
      ? "Saved key active (leave blank to keep, or paste new key to replace)"
      : "Paste your ElevenLabs API key (sk_...)";
  if (document.activeElement !== $("saraVoiceId"))
    $("saraVoiceId").value = sara.elevenLabsVoiceId || "";
  if (document.activeElement !== $("saraPersona"))
    $("saraPersona").value = sara.persona || "";
  if (sara.chatModel) $("saraChatModel").value = sara.chatModel;
  if (sara.elevenLabsModel) $("saraElevenModel").value = sara.elevenLabsModel;
  $("saraElevenEnabled").checked = sara.elevenLabsPref !== false;
  const setKeyBadge = (badgeId, inputId, ready, hint, defaultPlaceholder) => {
    const b = $(badgeId);
    const inp = $(inputId);
    if (b) {
      if (ready) {
        b.textContent = hint ? `✓ Saved (${hint})` : "✓ Saved & Active";
        b.classList.add("saved");
      } else {
        b.textContent = "Not set";
        b.classList.remove("saved");
      }
    }
    if (inp) {
      inp.placeholder = ready
        ? "Saved key active (leave blank to keep, or paste new key)"
        : defaultPlaceholder;
    }
  };
  setKeyBadge("saraOpenAIBadge", "saraOpenAIKey", sara.openaiReady, sara.openaiKeyHint, "Paste your OpenAI API key (sk-...)");
  setKeyBadge("saraOpenRouterBadge", "saraOpenRouterKey", sara.openrouterReady, sara.openrouterKeyHint, "Paste your OpenRouter API key (sk-or-...)");
  setKeyBadge("saraDeepSeekBadge", "saraDeepSeekKey", sara.deepseekReady, sara.deepseekKeyHint, "Paste your DeepSeek API key (sk-...)");

  const activeSel = $("saraActiveApi");
  if (activeSel) {
    const apis = Array.isArray(sara.savedApis) ? sara.savedApis : [];
    activeSel.replaceChildren();
    if (apis.length === 0) {
      const opt = document.createElement("option");
      opt.value = "gemini";
      opt.textContent = "Add an API key above first";
      activeSel.append(opt);
      activeSel.disabled = true;
    } else {
      activeSel.disabled = false;
      for (const a of apis) {
        const opt = document.createElement("option");
        opt.value = a.id;
        opt.textContent = `${a.name} (Key saved ✓)`;
        activeSel.append(opt);
      }
      if (apis.some((a) => a.id === sara.activeApi)) {
        activeSel.value = sara.activeApi;
      }
    }
  }

  for (const b of all("[data-exec-mode]")) {
    b.classList.toggle("selected", b.dataset.execMode === (sara.executionMode || "drive"));
  }
  if ($("saraCursorToggle")) {
    $("saraCursorToggle").checked = sara.cursorEnabled !== false;
  }
  if ($("saraQuietToggle")) {
    $("saraQuietToggle").checked = !!sara.quietMode;
  }
  if (sara.memory) {
    const p = sara.memory.profile || {};
    if ($("memOwnerName") && document.activeElement !== $("memOwnerName"))
      $("memOwnerName").value = p.ownerName || "";
    if ($("memCollege") && document.activeElement !== $("memCollege"))
      $("memCollege").value = p.collegeSchedule || "";
    if ($("memChannel") && document.activeElement !== $("memChannel"))
      $("memChannel").value = p.youtubeChannel || "";
    if ($("memTools") && document.activeElement !== $("memTools"))
      $("memTools").value = p.tools || "";

    const vList = $("vlogList");
    if (vList) {
      vList.replaceChildren();
      const vlogs = sara.memory.vlogs || [];
      if (!vlogs.length) {
        const empty = document.createElement("small");
        empty.textContent = "No creator items yet — add a new idea above.";
        vList.append(empty);
      }
      for (const v of vlogs) {
        const row = document.createElement("div");
        row.className = "memRow";
        const left = document.createElement("div");
        const badge = document.createElement("span");
        badge.className = "memBadge";
        badge.textContent = v.stage;
        left.append(badge, document.createTextNode(v.title));
        const acts = document.createElement("div");
        acts.className = "memActions";
        const nextBtn = document.createElement("button");
        nextBtn.type = "button";
        nextBtn.textContent = "Next Stage →";
        nextBtn.onclick = () => action("saraMemory", { op: "advanceVlog", payload: { id: v.id } });
        const delBtn = document.createElement("button");
        delBtn.type = "button";
        delBtn.textContent = "×";
        delBtn.onclick = () => action("saraMemory", { op: "removeVlog", payload: { id: v.id } });
        acts.append(nextBtn, delBtn);
        row.append(left, acts);
        vList.append(row);
      }
    }

    const nList = $("memNotesList");
    if (nList) {
      nList.replaceChildren();
      const notes = sara.memory.notes || [];
      if (!notes.length) {
        const empty = document.createElement("small");
        empty.textContent = "No saved memories yet.";
        nList.append(empty);
      }
      for (const n of notes) {
        const row = document.createElement("div");
        row.className = "memRow";
        const left = document.createElement("div");
        const badge = document.createElement("span");
        badge.className = "memBadge";
        badge.textContent = n.category || "General";
        left.append(badge, document.createTextNode(n.text));
        const delBtn = document.createElement("button");
        delBtn.type = "button";
        delBtn.textContent = "×";
        delBtn.onclick = () => action("saraMemory", { op: "removeNote", payload: { id: n.id } });
        row.append(left, delBtn);
        nList.append(row);
      }
    }
  }

  const anyApiReady =
    sara.geminiReady || sara.openaiReady || sara.openrouterReady || sara.deepseekReady;
  $("chatSetupBanner").hidden = !!anyApiReady;
  const voiceSummary = sara.elevenLabsEnabled
    ? `ElevenLabs active (${sara.elevenLabsVoiceName || sara.elevenLabsVoiceId})`
    : "Text chat ready (add ElevenLabs for personal voice)";
  const activeApiLabel =
    (sara.savedApis || []).find((a) => a.id === sara.activeApi)?.name ||
    (sara.savedApis || [])[0]?.name ||
    "API";
  $("chatStatus").textContent = anyApiReady
    ? `${activeApiLabel} · ${voiceSummary}`
    : "Add an API key (Gemini, OpenAI, OpenRouter, or DeepSeek) in Connections to talk with SARA.";
  $("voiceElevenStatus").textContent = sara.elevenLabsEnabled
    ? `Connected to ElevenLabs personal voice: ${sara.elevenLabsVoiceName || sara.elevenLabsVoiceId} (${sara.elevenLabsModel}).`
    : "Connect your ElevenLabs API key and personal Voice ID in Connections so SARA speaks in your chosen voice.";
}

function paint(d) {
  paintUpdate(d);
  paintSara(d.sara);
  $("routine").checked = d.review === "never";
  $("routine").disabled = !!d.active;
  $("spaceCard").hidden = !d.spaceSupported;
  $("desktopCard").hidden = d.provider === "minicpm";
  for (const id of ["spaceShortcuts", "shareDesktop"]) {
    $(id).disabled = !!d.active;
    $(id).checked = !!d[id];
  }
  $("chooseFile").disabled = !!d.active;
  $("forgetFile").disabled = !!d.active;
  $("showFile").disabled = !!d.active;
  $("showFile").hidden = $("forgetFile").hidden = !d.taskFile;
  $("taskFile").textContent =
    d.taskFile ||
    "Saved screenshots and chosen files appear here until you clear them or quit.";
  $("routineInfo").textContent =
    d.review === "never"
      ? "Hands-free is on. SARA never asks for approval and fixes its own mistakes. Press Esc to stop."
      : "SARA asks before some actions. Turn on hands-free to let it do everything you ask.";
  $("analyticsCard").hidden = !d.analyticsSupported;
  $("analytics").checked = !!d.analyticsEnabled;
  current = d;
  const names = {
    gemini: "Gemini Live",
    api: "OpenAI Realtime",
    openai: "OpenAI",
    chatgpt: "ChatGPT via Codex",
    google: "Google Gemini",
    routerlive: "Gemini via OpenRouter",
    custom: "Custom endpoint",
    local: "Local commands",
  };
  $("model").textContent = $("provider").textContent =
    names[d.provider] || d.provider;
  $("detail").textContent = d.configured
    ? (d.model || "Default model") +
      " · " +
      (d.direct
        ? "Direct voice available"
        : "Text and screenshots · Local dictation")
    : "No API key required for built-in commands.";
  $("hotkey").textContent = d.shortcut || "Use the sidebar";
  $("review").textContent =
    "Approvals: " +
    ({
      all: "Clicks & keys",
      clicks: "Clicks",
      never: "Never (hands-free)",
      matters: "Sensitive actions",
    }[d.review] || "Settings");
  $("hands").hidden = d.review !== "never";
  for (const el of all("[data-windows]")) el.hidden = d.windows === false;
  $("demo").hidden = !d.lab;
  if (typeof d.sound === "boolean") $("sound").checked = d.sound;
  if (
    !modeChosen &&
    d.direct &&
    $("mode").value !== "live" &&
    d.wake === "off"
  ) {
    $("mode").value = "live";
    mode();
  }
  for (const b of all("[data-theme]"))
    b.classList.toggle("selected", d.theme === b.dataset.theme);
  if (d.kind === "lab") lab = true;
  if (d.kind === "dictating") dictating = true;
  if (["stop", "error", "done", "dictated"].includes(d.kind)) {
    lab = false;
    dictating = false;
  }
  const wake = d.wake !== "off",
    listening = d.voice || dictating || d.wake === "awake";
  $("privacy").textContent = d.startingMic
    ? "Mic starting"
    : d.muted
      ? "Mic muted · Tap Space to unmute"
      : listening
        ? "Mic on · Listening"
        : wake
          ? "Mic on · Hey SARA"
          : "Mic off";
  $("privacy").classList.toggle("on", wake || listening);
  $("state").textContent = d.startingMic
    ? "Starting voice…"
    : d.muted
      ? "Muted"
      : lab
        ? "Testing SARA"
        : listening
          ? "Listening…"
          : d.active
            ? "Working…"
            : wake
              ? "Say “Hey SARA”"
              : "What can I do for you?";
  $("hint").textContent = d.startingMic
    ? "Wait for Listening before speaking."
    : d.muted
      ? "Nothing you say reaches the AI. Tap Space once to unmute."
      : lab
        ? "Scripted offline session"
        : d.voice
          ? "Voice and screen sharing active"
          : dictating
            ? "Speak one English command."
            : d.wake === "awake"
              ? "Try “open calculator” or “scroll down”."
              : wake
                ? d.wake === "armed"
                  ? "Wake to start AI voice and screen sharing."
                  : "Follow up within 30 seconds without repeating Hey SARA."
                : "Type a command or use the microphone.";
  $("wave").classList.toggle("active", !!(listening || d.active || lab));
  const micModel =
    d.provider === "chatgpt" &&
    d.direct &&
    (d.chatAudioModels?.includes(d.model) ? d.model : d.chatAudioModels?.[0]);
  $("mic").title = micModel
    ? "Start voice and share screen with " + micModel
    : d.direct
      ? "Start AI voice and share screen"
      : "Dictate one English command";
  if (micModel && micModel !== d.model)
    $("detail").textContent = "Text: " + d.model + " · Voice: " + micModel;
  for (const b of all("[data-start]"))
    b.textContent = wake ? "Turn off Hey SARA" : "Enable “Hey SARA”";
  $("mode").disabled = wake;
  $("liveReplies").checked = d.liveReplies !== false;
  if (d.kind === "heard") {
    $("hint").textContent = "Heard · " + d.text;
    return;
  }
  if (d.kind === "dictating" && d.text.startsWith("Say your"))
    $("hint").textContent = d.text;
  if (d.text) {
    const row = document.createElement("div"),
      time = document.createElement("time");
    row.textContent = d.text;
    row.className = d.kind;
    time.textContent = new Date().toLocaleTimeString("en-GB");
    row.append(time);
    $("feed").prepend(row);
    if ($("feed").children.length > 60) $("feed").lastChild.remove();
    $("latest").textContent = d.text + "  ›";
    if (d.kind === "error" || d.text.startsWith("Try open")) toast(d.text);
  }
}
async function action(op, data) {
  try {
    const d = await pilot.send(op, data);
    if (typeof d === "string") {
      toast(d);
      return false;
    }
    if (d && d.sara !== undefined) paint(d);
    else if (d && d.provider !== undefined) paint(d);
    return d ?? true;
  } catch {
    toast("Could not complete that action. Check Settings.");
    return false;
  }
}

/* SARA API settings handlers */
$("saraSaveApis").onclick = async () => {
  const voicePicker = $("saraVoicePicker");
  const pickedOption =
    voicePicker.selectedOptions && voicePicker.selectedOptions[0];
  const payload = {
    geminiKey: $("saraGeminiKey").value.trim(),
    openaiKey: $("saraOpenAIKey") ? $("saraOpenAIKey").value.trim() : "",
    openrouterKey: $("saraOpenRouterKey") ? $("saraOpenRouterKey").value.trim() : "",
    deepseekKey: $("saraDeepSeekKey") ? $("saraDeepSeekKey").value.trim() : "",
    activeApi: $("saraActiveApi") && !$("saraActiveApi").disabled ? $("saraActiveApi").value : undefined,
    chatModel: $("saraChatModel").value,
    elevenLabsKey: $("saraElevenKey").value.trim(),
    elevenLabsVoiceId: $("saraVoiceId").value.trim(),
    elevenLabsVoiceName:
      pickedOption && pickedOption.value === $("saraVoiceId").value.trim()
        ? pickedOption.textContent
        : undefined,
    elevenLabsModel: $("saraElevenModel").value,
    elevenLabsEnabled: $("saraElevenEnabled").checked,
    persona: $("saraPersona").value.trim(),
  };
  const res = await action("saraConfig", payload);
  if (res) {
    $("saraGeminiKey").value = "";
    if ($("saraOpenAIKey")) $("saraOpenAIKey").value = "";
    if ($("saraOpenRouterKey")) $("saraOpenRouterKey").value = "";
    if ($("saraDeepSeekKey")) $("saraDeepSeekKey").value = "";
    $("saraElevenKey").value = "";
    $("saraApiNote").textContent = "Saved securely on your device — only saved APIs will run.";
    toast("SARA API settings saved.");
  }
};

$("saraClearGemini").onclick = async () => {
  $("saraGeminiKey").value = "";
  const res = await action("saraConfig", { removeGeminiKey: true });
  if (res) toast("Saved Gemini API key cleared.");
};

$("saraClearEleven").onclick = async () => {
  $("saraElevenKey").value = "";
  const res = await action("saraConfig", { removeElevenLabsKey: true });
  if (res) toast("Saved ElevenLabs API key cleared.");
};

$("saraVerifyEleven").onclick = async () => {
  const btn = $("saraVerifyEleven");
  btn.disabled = true;
  btn.textContent = "Checking…";
  try {
    const res = await pilot.send("saraVerifyEleven", {
      apiKey: $("saraElevenKey").value.trim(),
    });
    if (typeof res === "string") {
      $("saraApiNote").textContent = res;
      toast(res);
      return;
    }
    const msg = res?.note
      ? res.note
      : `✓ ElevenLabs key verified (${res?.voiceCount ?? 0} voices accessible).`;
    $("saraApiNote").textContent = msg;
    toast(msg);
  } catch {
    toast("Could not verify ElevenLabs API key.");
  } finally {
    btn.disabled = false;
    btn.textContent = "Verify Key";
  }
};

$("saraLoadVoices").onclick = async () => {
  const btn = $("saraLoadVoices");
  btn.disabled = true;
  btn.textContent = "Loading…";
  try {
    const res = await pilot.send("saraVoices", {
      apiKey: $("saraElevenKey").value.trim(),
    });
    if (typeof res === "string") {
      toast(res);
      return;
    }
    const voices = res?.voices || [];
    const picker = $("saraVoicePicker");
    picker.replaceChildren(
      new Option(`Pick a voice (${voices.length} found)…`, ""),
    );
    for (const v of voices) {
      const label =
        v.category && v.category !== "premade"
          ? `${v.name} (${v.category})`
          : v.name;
      picker.append(new Option(label, v.id));
    }
    picker.hidden = false;
    if (current.sara?.elevenLabsVoiceId)
      picker.value = current.sara.elevenLabsVoiceId;
    toast(`Loaded ${voices.length} ElevenLabs voices.`);
  } catch {
    toast("Could not load ElevenLabs voices.");
  } finally {
    btn.disabled = false;
    btn.textContent = "Load my voices";
  }
};

$("saraVoicePicker").onchange = () => {
  if ($("saraVoicePicker").value)
    $("saraVoiceId").value = $("saraVoicePicker").value;
};

async function runVoiceTest() {
  const res = await pilot.send("saraTestVoice", {
    apiKey: $("saraElevenKey").value.trim(),
    voiceId: $("saraVoiceId").value.trim(),
    modelId: $("saraElevenModel").value,
  });
  if (typeof res === "string") toast(res);
  else toast("Playing SARA’s voice…");
}
$("saraTestVoice").onclick = runVoiceTest;
$("voiceTestBtn").onclick = runVoiceTest;

/* Talk to SARA (Conversational AI Chat) */
function appendChatMessage(role, text, audioDataUrl = null) {
  const empty = $("chatEmpty");
  if (empty) empty.hidden = true;
  const box = document.createElement("div");
  box.className = "chatMsg " + role;
  const body = document.createElement("div");
  body.textContent = text;
  box.append(body);
  const meta = document.createElement("div");
  meta.className = "chatMeta";
  const label = document.createElement("span");
  label.textContent =
    (role === "user" ? "You" : "SARA") +
    " · " +
    new Date().toLocaleTimeString("en-GB", {
      hour: "2-digit",
      minute: "2-digit",
    });
  meta.append(label);
  if (role === "sara" && audioDataUrl) {
    const replay = document.createElement("button");
    replay.type = "button";
    replay.className = "chatReplay";
    replay.textContent = "🔊 Replay";
    replay.onclick = () => playLocalAudio(audioDataUrl);
    meta.append(replay);
  }
  box.append(meta);
  $("chatLog").append(box);
  $("chatLog").scrollTop = $("chatLog").scrollHeight;
  return box;
}

const pendingBubbles = new Map();
let activeStreamBubble = null;
let activeReqId = null;

pilot.chatStream?.(({ reqId, fullText }) => {
  if (reqId && reqId === activeReqId && activeStreamBubble) {
    const body = activeStreamBubble.firstElementChild;
    if (body) body.textContent = window.SaraTextSanitizer ? window.SaraTextSanitizer.sanitizeText(fullText, { isStreaming: true }) : fullText;
    $("chatLog").scrollTop = $("chatLog").scrollHeight;
  }
});

function speakBrowserFallback(text) {
  if (!text || !window.speechSynthesis) return;
  try {
    window.speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(String(text).slice(0, 600));
    u.lang = "en-IN";
    window.speechSynthesis.speak(u);
  } catch {}
}

pilot.chatAudio?.(({ reqId, audioDataUrl, audioError }) => {
  const box = pendingBubbles.get(reqId);
  pendingBubbles.delete(reqId);
  if (audioError) {
    toast("ElevenLabs unavailable (" + audioError + ") — using system voice.");
    if ($("chatSpeakToggle")?.checked && box?.firstElementChild?.textContent) {
      speakBrowserFallback(box.firstElementChild.textContent);
    }
    return;
  }
  if (audioDataUrl && box) {
    const meta = box.querySelector(".chatMeta");
    if (meta && !meta.querySelector(".chatReplay")) {
      const replay = document.createElement("button");
      replay.type = "button";
      replay.className = "chatReplay";
      replay.textContent = "🔊 Replay";
      replay.onclick = () => playLocalAudio(audioDataUrl);
      meta.append(replay);
    }
  }
});

async function sendChat(text) {
  const trimmed = String(text || "").trim();
  if (!trimmed || saraBusy) return;
  saraBusy = true;
  $("chatSend").disabled = true;
  appendChatMessage("user", trimmed);
  const reqId = String(Date.now()) + "-" + Math.random().toString(36).slice(2, 7);
  const bubble = appendChatMessage("sara", "…");
  activeStreamBubble = bubble;
  activeReqId = reqId;
  pendingBubbles.set(reqId, bubble);
  try {
    const res = await pilot.send("saraChat", {
      reqId,
      text: trimmed,
      speak: $("chatSpeakToggle").checked,
    });
    activeStreamBubble = null;
    activeReqId = null;
    if (typeof res === "string") {
      pendingBubbles.delete(reqId);
      bubble.firstElementChild.textContent = "⚠️ " + res;
      toast(res);
      return;
    }
    bubble.firstElementChild.textContent = res.reply;
    $("chatLog").scrollTop = $("chatLog").scrollHeight;
    if (res.audioError) {
      pendingBubbles.delete(reqId);
      toast("Voice: " + res.audioError);
    } else if (!res.audioPending && !res.audioDataUrl) {
      pendingBubbles.delete(reqId);
      if ($("chatSpeakToggle").checked && window.speechSynthesis) {
        try {
          window.speechSynthesis.cancel();
          const u = new SpeechSynthesisUtterance(res.reply);
          u.lang = "en-IN";
          window.speechSynthesis.speak(u);
        } catch {}
      }
    }
  } catch {
    activeStreamBubble = null;
    activeReqId = null;
    pendingBubbles.delete(reqId);
    bubble.firstElementChild.textContent = "⚠️ SARA could not reply. Check your Gemini API key.";
    toast("SARA could not reply. Check your Gemini API key.");
  } finally {
    saraBusy = false;
    $("chatSend").disabled = false;
    $("chatInput").focus();
  }
}

$("chatForm").onsubmit = async (e) => {
  e.preventDefault();
  const v = $("chatInput").value.trim();
  if (!v) return;
  $("chatInput").value = "";
  await sendChat(v);
};

for (const b of all(".chatStarter")) {
  b.onclick = () => sendChat(b.dataset.chat);
}

$("chatClear").onclick = async () => {
  await pilot.send("saraClearChat");
  for (const m of all("#chatLog .chatMsg")) m.remove();
  if ($("chatEmpty")) $("chatEmpty").hidden = false;
  toast("Conversation cleared.");
};

$("chatStopAudio").onclick = () => {
  playLocalAudio(null);
  try {
    window.speechSynthesis?.cancel();
  } catch {}
  pilot.send("saraStopAudio");
};

/* Native Microphone Voice Input in Talk to SARA (MediaRecorder -> Gemini/OpenAI API) */
let chatMediaRec = null;
let chatMediaStream = null;
let chatAutoStopTimer = null;

function stopChatRecording() {
  if (chatAutoStopTimer) {
    clearTimeout(chatAutoStopTimer);
    chatAutoStopTimer = null;
  }
  if (chatMediaRec && chatMediaRec.state !== "inactive") {
    try {
      chatMediaRec.stop();
    } catch {}
  }
}

$("chatMic").onclick = async () => {
  if (chatMediaRec && chatMediaRec.state === "recording") {
    stopChatRecording();
    return;
  }
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    toast("Microphone not available on this device.");
    return;
  }
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    chatMediaStream = stream;
    const mimeType = MediaRecorder.isTypeSupported("audio/webm;codecs=opus")
      ? "audio/webm;codecs=opus"
      : MediaRecorder.isTypeSupported("audio/webm")
        ? "audio/webm"
        : "";
    const rec = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream);
    const chunks = [];
    chatMediaRec = rec;
    $("chatMic").classList.add("listening");
    toast("Listening… tap mic again to send.");

    rec.ondataavailable = (ev) => {
      if (ev.data && ev.data.size > 0) chunks.push(ev.data);
    };
    rec.onstop = async () => {
      $("chatMic").classList.remove("listening");
      chatMediaRec = null;
      if (chatMediaStream) {
        for (const t of chatMediaStream.getTracks()) t.stop();
        chatMediaStream = null;
      }
      if (!chunks.length) return;
      const blob = new Blob(chunks, { type: rec.mimeType || "audio/webm" });
      const reader = new FileReader();
      reader.onloadend = async () => {
        const dataUrl = String(reader.result || "");
        const res = await pilot.send("saraTranscribe", {
          audio: dataUrl,
          mimeType: (rec.mimeType || "audio/webm").split(";")[0],
        });
        if (typeof res === "string") {
          toast(res);
          return;
        }
        const transcript = (res?.text || "").trim();
        if (transcript) {
          await sendChat(transcript);
        } else {
          toast("No speech heard — try speaking a little closer to the mic.");
        }
      };
      reader.readAsDataURL(blob);
    };
    rec.start();
    chatAutoStopTimer = setTimeout(stopChatRecording, 15000);
  } catch (err) {
    $("chatMic").classList.remove("listening");
    toast("Microphone blocked or not found. Check Windows Sound Input.");
  }
};

pilot.watch(paint);
$("routine").onchange = async () => {
  await action("routine", $("routine").checked);
  await action("state");
};
for (const id of ["chooseFile", "showFile", "forgetFile"])
  $(id).onclick = () => action(id);
$("analytics").onchange = async () => {
  const box = $("analytics");
  box.disabled = true;
  try {
    if (!(await action("analytics", box.checked))) await action("state");
  } finally {
    box.checked = !!current.analyticsEnabled;
    box.disabled = false;
  }
};
pilot.transcript((s) => {
  tab("home");
  $("prompt").value = s;
  $("prompt").focus();
});
for (const b of all("[data-tab]")) b.onclick = () => tab(b.dataset.tab);
for (const b of all("[data-op]")) b.onclick = () => action(b.dataset.op);
for (const b of all("[data-theme]"))
  b.onclick = () => action("theme", b.dataset.theme);
for (const b of all("[data-text]"))
  b.onclick = () => {
    $("prompt").value = b.dataset.text;
    $("prompt").focus();
  };
const dialog = document.querySelector("dialog");
for (const b of all("[data-start]"))
  b.onclick = () => {
    if (current.wake !== "off") return action("stop");
    if ($("mode").value === "live" && !current.direct) {
      toast("Select a direct voice model first.");
      tab("models");
      return;
    }
    $("consent").textContent =
      $("mode").value === "live"
        ? "Windows listens locally. Hey SARA followed by a listed shortcut runs it automatically. Nearby voices can trigger actions. Hey SARA alone starts sharing microphone audio and the primary display with your AI provider. Usage may cost money."
        : "Your mic stays on locally until Stop. After “Hey SARA”, recognized app and navigation commands run automatically. Nearby voices can trigger actions. Say “go to sleep” for standby.";
    dialog.showModal();
  };
$("cancel").onclick = () => dialog.close();
$("allow").onclick = () => {
  dialog.close();
  tab("home");
  action("wake", $("mode").value);
};
$("mode").onchange = () => {
  modeChosen = true;
  mode();
};
$("sound").onchange = () => action("sound", $("sound").checked);
mode();
$("speak").onchange = () => action("speak", $("speak").checked);
for (const id of ["spaceShortcuts", "shareDesktop"])
  $(id).onchange = async () => {
    if (!(await action(id, $(id).checked))) $(id).checked = !!current[id];
  };
$("liveReplies").onchange = () =>
  action("liveReplies", $("liveReplies").checked);
if ($("saraClearOpenAI")) {
  $("saraClearOpenAI").onclick = async () => {
    $("saraOpenAIKey").value = "";
    const res = await action("saraConfig", { removeOpenAIKey: true });
    if (res) toast("Saved OpenAI API key cleared.");
  };
}
if ($("saraClearOpenRouter")) {
  $("saraClearOpenRouter").onclick = async () => {
    $("saraOpenRouterKey").value = "";
    const res = await action("saraConfig", { removeOpenRouterKey: true });
    if (res) toast("Saved OpenRouter API key cleared.");
  };
}
if ($("saraClearDeepSeek")) {
  $("saraClearDeepSeek").onclick = async () => {
    $("saraDeepSeekKey").value = "";
    const res = await action("saraConfig", { removeDeepSeekKey: true });
    if (res) toast("Saved DeepSeek API key cleared.");
  };
}
if ($("saraActiveApi")) {
  $("saraActiveApi").onchange = async () => {
    const val = $("saraActiveApi").value;
    if (val) {
      await action("saraConfig", { activeApi: val });
      toast("Active AI API switched.");
    }
  };
}
for (const b of all("[data-exec-mode]")) {
  b.onclick = async () => {
    const m = b.dataset.execMode;
    await action("saraConfig", { executionMode: m });
    toast(`SARA mode: ${m}`);
  };
}
if ($("saraCursorToggle")) {
  $("saraCursorToggle").onchange = async () => {
    const on = $("saraCursorToggle").checked;
    await action("saraConfig", { cursorEnabled: on });
    toast(on ? "SARA Companion Cursor ON" : "SARA Companion Cursor OFF");
  };
}
if ($("saraQuietToggle")) {
  $("saraQuietToggle").onchange = async () => {
    const on = $("saraQuietToggle").checked;
    await action("saraMemory", { op: "profile", payload: { quietMode: on } });
    toast(on ? "Quiet / Gaming Mode ON" : "Quiet Mode OFF");
  };
}
if ($("memSaveProfile")) {
  $("memSaveProfile").onclick = async () => {
    const res = await action("saraMemory", {
      op: "profile",
      payload: {
        ownerName: $("memOwnerName").value,
        collegeSchedule: $("memCollege").value,
        youtubeChannel: $("memChannel").value,
        tools: $("memTools").value,
      },
    });
    if (res) toast("Owner profile saved.");
  };
}
if ($("vlogAddBtn")) {
  $("vlogAddBtn").onclick = async () => {
    const title = $("vlogInput").value.trim();
    if (!title) return;
    const res = await action("saraMemory", { op: "addVlog", payload: { title } });
    if (res) {
      $("vlogInput").value = "";
      toast("Item added to SARA Creator pipeline.");
    }
  };
}
if ($("memAddNote")) {
  $("memAddNote").onclick = async () => {
    const text = $("memNoteInput").value.trim();
    if (!text) return;
    const res = await action("saraMemory", {
      op: "addNote",
      payload: { text, category: $("memCat").value },
    });
    if (res) {
      $("memNoteInput").value = "";
      toast("Saved to SARA memory.");
    }
  };
}
if ($("memClearNotes")) {
  $("memClearNotes").onclick = async () => {
    const res = await action("saraMemory", { op: "clearNotes" });
    if (res) toast("SARA memory notes cleared.");
  };
}
if ($("saraRunDoctor")) {
  $("saraRunDoctor").onclick = async () => {
    const out = $("saraDoctorOut");
    const res = await pilot.send("saraDoctor");
    if (typeof res === "string") {
      toast(res);
      return;
    }
    if (!out || !Array.isArray(res?.checks)) return;
    out.replaceChildren();
    for (const c of res.checks) {
      const row = document.createElement("div");
      row.className = "doctorItem " + (c.ok ? "ok" : "warn");
      const dot = document.createElement("span");
      dot.className = "doctorDot";
      dot.textContent = c.ok ? "✓" : "!";
      const body = document.createElement("div");
      const strong = document.createElement("strong");
      strong.textContent = c.label + ": ";
      body.append(strong, document.createTextNode(c.detail));
      row.append(dot, body);
      out.append(row);
    }
    out.hidden = false;
  };
}
$("clear").onclick = () => {
  $("feed").replaceChildren();
  $("latest").textContent = "View activity";
};
$("homeForm").onsubmit = async (e) => {
  e.preventDefault();
  const v = $("prompt").value;
  if (v.trim() && (await action("send", v)) && $("prompt").value === v)
    $("prompt").value = "";
};
document.onkeydown = (e) => {
  if (e.key === "Escape" && !dialog.open) action("stop");
};
action("state");

/* ================= SARA CORTEX, GUARDIAN TELEMETRY & CREATOR STUDIO ================= */
function renderTelemetry(tele, activeCount = 0) {
  if (!tele) return;
  if ($("teleCpu")) $("teleCpu").textContent = `CPU ${tele.cpuPct}%`;
  if ($("teleRam")) $("teleRam").textContent = `RAM ${tele.usedRamMB}/${tele.totalRamMB} MB (${tele.ramUsedPct}%)`;
  if ($("teleTasks")) $("teleTasks").textContent = `Tasks: ${activeCount} active`;
  if ($("guardianProfileSel") && tele.profile) $("guardianProfileSel").value = tele.profile;
}

function renderCortexSnapshot(snap) {
  if (!snap) return;
  renderTelemetry(snap.telemetry, snap.activeCount || 0);
  if ($("cortexProfileSel") && snap.executionProfile) {
    $("cortexProfileSel").value = snap.executionProfile;
  }
  if ($("cortexMeta")) {
    const lockText = snap.desktopLockBusy ? "Desktop Lock: BUSY" : "Desktop Lock: Free";
    $("cortexMeta").textContent = `${snap.activeCount || 0} active · ${snap.runningCount || 0} running · ${snap.paused ? "PAUSED" : "Running"} · ${lockText}`;
  }
  const list = $("cortexList");
  if (!list) return;
  const tasks = Array.isArray(snap.tasks) ? snap.tasks : [];
  if (!tasks.length) {
    list.innerHTML = '<div class="cortexEmpty">No autonomous tasks yet. Enter a multi-step goal above to launch SARA Cortex.</div>';
    return;
  }
  list.replaceChildren();
  for (const t of tasks) {
    const card = document.createElement("div");
    card.className = "cortexCard";
    const top = document.createElement("div");
    top.className = "cortexCardTop";
    const left = document.createElement("div");
    const title = document.createElement("strong");
    title.textContent = t.title || t.description;
    left.append(title);
    const right = document.createElement("div");
    right.style.display = "flex";
    right.style.gap = "6px";
    right.style.alignItems = "center";
    const ag = document.createElement("span");
    ag.className = "cortexAgent";
    ag.textContent = t.agent || "Planner";
    const st = document.createElement("span");
    st.className = "cortexBadge st-" + (t.status || "QUEUED");
    st.textContent = t.status || "QUEUED";
    right.append(ag, st);
    if (!["SUCCEEDED", "FAILED", "CANCELLED"].includes(t.status)) {
      const cBtn = document.createElement("button");
      cBtn.type = "button";
      cBtn.textContent = "Cancel";
      cBtn.onclick = async () => {
        const res = await pilot.send("cortexOp", { op: "cancel", payload: { id: t.id } });
        if (res && typeof res === "object") renderCortexSnapshot(res);
      };
      right.append(cBtn);
    }
    top.append(left, right);

    const bar = document.createElement("div");
    bar.className = "cortexBar";
    const fill = document.createElement("div");
    fill.className = "cortexBarFill";
    fill.style.width = `${Math.max(0, Math.min(100, Number(t.progress) || 0))}%`;
    bar.append(fill);

    const sub = document.createElement("div");
    sub.className = "cortexSub";
    const depsInfo = t.dependencies?.length ? ` · deps: ${t.dependencies.length}` : "";
    const timeInfo = t.elapsedMs ? ` · ${t.elapsedMs} ms` : "";
    sub.textContent = `${t.currentOperation || t.status}${depsInfo}${timeInfo}`;

    card.append(top, bar, sub);
    if (t.result || t.error) {
      const resBox = document.createElement("div");
      resBox.className = "cortexResult";
      resBox.textContent = t.error ? `Error: ${t.error}` : t.result;
      card.append(resBox);
    }
    list.append(card);
  }
}

pilot.cortexUpdate?.((snap) => renderCortexSnapshot(snap));

if ($("guardianProfileSel")) {
  $("guardianProfileSel").onchange = async () => {
    const res = await pilot.send("guardianProfile", { profile: $("guardianProfileSel").value });
    if (res && typeof res === "object") {
      renderCortexSnapshot(res);
      toast(`Performance profile: ${$("guardianProfileSel").value}`);
    }
  };
}
if ($("cortexProfileSel")) {
  $("cortexProfileSel").onchange = async () => {
    const res = await pilot.send("cortexOp", { op: "profile", payload: { profile: $("cortexProfileSel").value } });
    if (res && typeof res === "object") renderCortexSnapshot(res);
  };
}
if ($("cortexForm")) {
  $("cortexForm").onsubmit = async (e) => {
    e.preventDefault();
    const goal = $("cortexGoalInput").value.trim();
    if (!goal) return;
    const res = await pilot.send("cortexOp", { op: "submit", payload: { goal } });
    if (typeof res === "string") {
      toast(res);
      return;
    }
    $("cortexGoalInput").value = "";
    if (res?.snapshot) renderCortexSnapshot(res.snapshot);
    toast(`Launched ${res?.created?.length || 1} task(s) in SARA Cortex.`);
  };
}
for (const [btnId, op] of [
  ["cortexPauseBtn", "pause"],
  ["cortexResumeBtn", "resume"],
  ["cortexRetryBtn", "retry"],
  ["cortexCancelAllBtn", "cancelAll"],
  ["cortexClearBtn", "clear"],
]) {
  if ($(btnId)) {
    $(btnId).onclick = async () => {
      const res = await pilot.send("cortexOp", { op });
      if (res && typeof res === "object") renderCortexSnapshot(res);
    };
  }
}

/* SARA Creator Studio */
let studioFilePath = "";
async function refreshStudioTools() {
  const row = $("studioToolsStatus");
  const hint = $("studioInstallHint");
  if (!row) return;
  const res = await pilot.send("studioOp", { op: "tools" });
  if (typeof res === "string" || !res) {
    row.textContent = res || "Could not inspect video tools.";
    return;
  }
  row.replaceChildren();
  const items = [
    ["FFmpeg", res.ffmpeg],
    ["FFprobe", res.ffprobe],
    ["CapCut", res.editors?.capcut],
    ["VSDC", res.editors?.vsdc],
    ["Canva", res.editors?.canva],
  ];
  for (const [name, ok] of items) {
    const b = document.createElement("span");
    b.className = "studioToolBadge " + (ok ? "ok" : "warn");
    b.textContent = `${ok ? "✓" : "○"} ${name}`;
    row.append(b);
  }
  if (hint) hint.textContent = res.installHint || "FFmpeg ready for real local video processing.";
}

pilot.studioProgress?.((prog) => {
  if ($("studioProgressWrap")) $("studioProgressWrap").hidden = false;
  if ($("studioCancelBtn")) $("studioCancelBtn").hidden = prog.progress >= 100;
  if ($("studioProgressBar")) $("studioProgressBar").value = prog.progress || 0;
  if ($("studioProgressLabel")) {
    $("studioProgressLabel").textContent = `${prog.label || "Processing"} · ${prog.progress || 0}%`;
  }
});

async function runStudioAction(op, extra = {}) {
  if (!studioFilePath) {
    toast("Select a video or audio file first.");
    return;
  }
  if ($("studioProgressWrap")) $("studioProgressWrap").hidden = false;
  if ($("studioProgressBar")) $("studioProgressBar").value = 5;
  if ($("studioProgressLabel")) $("studioProgressLabel").textContent = `Running ${op}…`;
  if ($("studioCancelBtn")) $("studioCancelBtn").hidden = false;
  const res = await pilot.send("studioOp", { op, payload: { filePath: studioFilePath, ...extra } });
  if ($("studioCancelBtn")) $("studioCancelBtn").hidden = true;
  if (typeof res === "string") {
    toast(res);
    if ($("studioOutput")) {
      $("studioOutput").hidden = false;
      $("studioOutput").textContent = "Error: " + res;
    }
    return;
  }
  if ($("studioProgressBar")) $("studioProgressBar").value = 100;
  if ($("studioOutput")) {
    $("studioOutput").hidden = false;
    $("studioOutput").textContent = JSON.stringify(res, null, 2);
  }
  toast(`Studio ${op} finished.`);
}

if ($("studioRefreshTools")) $("studioRefreshTools").onclick = refreshStudioTools;
if ($("studioPickFile")) {
  $("studioPickFile").onclick = async () => {
    const res = await pilot.send("studioOp", { op: "pickFile" });
    if (res?.filePath) {
      studioFilePath = res.filePath;
      if ($("studioFileLabel")) $("studioFileLabel").textContent = res.filePath;
    }
  };
}
if ($("studioAnalyzeBtn")) $("studioAnalyzeBtn").onclick = () => runStudioAction("analyze");
if ($("studioExtractAudioBtn")) $("studioExtractAudioBtn").onclick = () => runStudioAction("extractAudio");
if ($("studioSilenceBtn")) $("studioSilenceBtn").onclick = () => runStudioAction("detectSilence");
if ($("studioExportYtBtn")) $("studioExportYtBtn").onclick = () => runStudioAction("exportPreset", { preset: "youtube_1080p" });
if ($("studioExportShortsBtn")) $("studioExportShortsBtn").onclick = () => runStudioAction("exportPreset", { preset: "shorts_9_16" });
if ($("studioExportProxyBtn")) $("studioExportProxyBtn").onclick = () => runStudioAction("exportPreset", { preset: "proxy_720p" });
if ($("studioTrimBtn")) {
  $("studioTrimBtn").onclick = () =>
    runStudioAction("trim", {
      startSec: Number($("studioTrimStart")?.value || 0),
      endSec: Number($("studioTrimEnd")?.value || 0),
    });
}
if ($("studioCancelBtn")) {
  $("studioCancelBtn").onclick = async () => {
    await pilot.send("studioOp", { op: "cancel" });
    $("studioCancelBtn").hidden = true;
    toast("Studio render cancelled.");
  };
}

/* Real SARA Benchmark */
if ($("saraRunBench")) {
  $("saraRunBench").onclick = async () => {
    const out = $("saraDoctorOut");
    toast("Running real SARA benchmark…");
    const b = await pilot.send("saraBenchmark");
    if (typeof b === "string" || !b) {
      toast(b || "Benchmark failed.");
      return;
    }
    if (!out) return;
    out.replaceChildren();
    const rows = [
      ["Goal Decomposer Latency", `${b.decomposeAvgMs} ms avg (50 runs)`, true],
      ["Parallel 3-Task Wave + Verify", `${b.parallelWaveMs} ms measured`, true],
      ["CPU / RAM Telemetry", `CPU ${b.cpuPct}% · RAM ${b.ramUsedMB}/${b.ramTotalMB} MB (${b.ramFreeMB} MB free)`, b.ramFreeMB > 700],
      ["Adaptive Worker Budget", `${b.maxApiWorkers} parallel API workers (${b.profile})`, true],
      ["Display DPI Calibration", b.dpi || "unknown", true],
      ["FFmpeg / Video Studio", b.ffmpegReady ? "FFmpeg installed & ready" : "Not installed (`winget install Gyan.FFmpeg`)", b.ffmpegReady],
    ];
    for (const [label, detail, ok] of rows) {
      const row = document.createElement("div");
      row.className = "doctorItem " + (ok ? "ok" : "warn");
      const dot = document.createElement("span");
      dot.className = "doctorDot";
      dot.textContent = ok ? "✓" : "!";
      const body = document.createElement("div");
      const strong = document.createElement("strong");
      strong.textContent = label + ": ";
      body.append(strong, document.createTextNode(detail));
      row.append(dot, body);
      out.append(row);
    }
    out.hidden = false;
  };
}

// Initial live hydration for Cortex snapshot, telemetry & Studio tools
setTimeout(async () => {
  try {
    const snap = await pilot.send("cortexOp", { op: "snapshot" });
    if (snap && typeof snap === "object") renderCortexSnapshot(snap);
    refreshStudioTools();
  } catch {}
}, 350);
setInterval(async () => {
  try {
    const snap = await pilot.send("cortexOp", { op: "snapshot" });
    if (snap && typeof snap === "object") renderTelemetry(snap.telemetry, snap.activeCount || 0);
  } catch {}
}, 5000);

// --- SARA v8.0 Studio Tab Wiring ---
(function initSaraV8Studio() {
  const byId = (id) => document.getElementById(id);
  const showJson = (id, data) => {
    const el = byId(id);
    if (el) el.textContent = typeof data === "string" ? data : JSON.stringify(data, null, 2);
  };
  const callV8 = async (payload, outId) => {
    showJson(outId, "Running...");
    try {
      const res = await sky.invoke("sara:v8", payload);
      showJson(outId, res);
      return res;
    } catch (err) {
      showJson(outId, "Error: " + String(err));
      return null;
    }
  };

  byId("v8SpatialDemo")?.addEventListener("click", async () => {
    const res = await sky.invoke("sara:spatial-demo");
    showJson("v8SecurityOut", res);
  });
  byId("v8OpenSettingsHub")?.addEventListener("click", () => {
    sky.invoke("sara:open-settings-hub");
  });
  byId("v8PrivacyToggle")?.addEventListener("click", async () => {
    const res = await sky.invoke("sara:privacy-curtain");
    showJson("v8SecurityOut", res);
  });
  byId("v8StatusBtn")?.addEventListener("click", () => callV8({ action: "v8_status" }, "v8SecurityOut"));
  byId("v8DigestBtn")?.addEventListener("click", () => callV8({ action: "v8_security_digest" }, "v8SecurityOut"));

  for (const btn of document.querySelectorAll("[data-v8-profile]")) {
    btn.addEventListener("click", async () => {
      const profile = btn.getAttribute("data-v8-profile");
      const res = await callV8({ action: "v8_profile_switch", profile }, "v8SecurityOut");
      if (res?.profile && byId("v8ProfileBadge")) byId("v8ProfileBadge").textContent = res.profile;
    });
  }

  byId("v8FileSearchBtn")?.addEventListener("click", () => {
    const query = byId("v8FileQuery")?.value || "";
    callV8({ action: "v8_file_search", query }, "v8FileOut");
  });
  byId("v8BriefingBtn")?.addEventListener("click", () => callV8({ action: "daily_briefing" }, "v8PlanOut"));
  byId("v8FocusBtn")?.addEventListener("click", () => callV8({ action: "focus_start", minutes: 25, label: "Deep Focus" }, "v8PlanOut"));
  byId("v8WhereBtn")?.addEventListener("click", () => callV8({ action: "v8_where_was_i" }, "v8PlanOut"));
  byId("v8WorkflowsBtn")?.addEventListener("click", () => callV8({ action: "v8_workflow_list" }, "v8PlanOut"));

  byId("v8SolveBtn")?.addEventListener("click", () => {
    const expression = byId("v8MathExpr")?.value || "(12 + 8) * 5 / 2";
    callV8({ action: "v8_study_solve", expression }, "v8StudyOut");
  });
  byId("v8FlashcardsBtn")?.addEventListener("click", () => callV8({ action: "v8_study_flashcards" }, "v8StudyOut"));
  byId("v8MentorBtn")?.addEventListener("click", () => callV8({ action: "v8_coding_mentor", topic: "jdbc" }, "v8StudyOut"));
})();


// --- SARA v9.0 SARA v15.0 Autonomous Controls (Research HUD, Provider Failover, Ollama, Pilot #491) ---
(() => {
  const san = (v) =>
    window.SaraTextSanitizer && typeof window.SaraTextSanitizer.sanitizeText === "function"
      ? window.SaraTextSanitizer.sanitizeText(v)
      : String(v ?? "");
  const out = document.getElementById("v9ProviderOut");
  const invokeV9 = async (payload) => {
    if (window.sara && typeof window.sara.v9 === "function") return window.sara.v9(payload);
    if (window.sky && typeof window.sky.invoke === "function") return window.sky.invoke("sara:v9", payload);
    return { ok: false, error: "SARA bridge unavailable" };
  };
  document.getElementById("v9ProvidersBtn")?.addEventListener("click", async () => {
    if (out) out.textContent = "Checking configured providers...";
    const res = await invokeV9({ action: "v9_providers_status" });
    if (out) {
      out.textContent = res.ok
        ? san(`Priority: ${(res.priority || []).join(" -> ")}\nConfigured: ${res.configured_count}/${(res.providers || []).length}`)
        : san(res.error || "Unable to fetch provider status");
    }
  });
  document.getElementById("v9OllamaBtn")?.addEventListener("click", async () => {
    if (out) out.textContent = "Checking local Ollama service...";
    const res = await invokeV9({ action: "v9_ollama_status", model: "qwen3.5:2b" });
    if (out) {
      out.textContent = res.ok
        ? san(`Status: ${res.status} | Service running: ${res.service_running}\n${res.user_message}`)
        : san(res.error || "Ollama check unavailable");
    }
  });
  document.getElementById("v9PilotTestBtn")?.addEventListener("click", async () => {
    const res = await invokeV9({ action: "v9_pilot_check", kind: "key_combo", keys: "control + a", app_context: "Document Editor" });
    if (out) {
      out.textContent = res.ok
        ? san(`Pilot Guard (#491): keys=${res.normalized_keys} | requires_confirmation=${res.requires_confirmation}\n${res.reason}`)
        : san(res.error || "Pilot check unavailable");
    }
  });
})();


// --- SARA v10.0 Autonomous Operator Dashboard Wiring ---
(() => {
  const san = (v) =>
    window.SaraTextSanitizer && typeof window.SaraTextSanitizer.sanitizeText === "function"
      ? window.SaraTextSanitizer.sanitizeText(v)
      : String(v ?? "");
  const badge = document.getElementById("v10StatusBadge");
  const out = document.getElementById("v10DashOut");
  const approveBtn = document.getElementById("v10ApproveBtn");
  let lastPending = null;

  const invokeV10 = async (payload) => {
    if (window.sara && typeof window.sara.v10 === "function") return window.sara.v10(payload);
    if (window.sky && typeof window.sky.invoke === "function") return window.sky.invoke("sara:v10", payload);
    return { ok: false, error: "SARA v10 bridge unavailable" };
  };

  const renderDash = (res) => {
    if (!res) return;
    if (badge && res.status) badge.textContent = String(res.status);
    if (res.pending_approval && res.task_id) {
      lastPending = { task_id: res.task_id, step_id: res.pending_approval.step_id };
      if (approveBtn) approveBtn.hidden = false;
    } else {
      lastPending = null;
      if (approveBtn) approveBtn.hidden = true;
    }
    if (out) {
      const lines = [
        `Status: ${res.status || "IDLE"} | Mode: ${res.mode || "autonomous"} | Progress: ${res.progress_pct ?? 0}%`,
        res.current_step ? `Step: ${res.current_step} (${res.active_tool || ""})` : "",
        res.summary ? `Summary: ${res.summary}` : "",
        res.pending_approval ? `Approval Needed: ${res.pending_approval.prompt}` : "",
        res.error ? `Error: ${res.error}` : "",
      ].filter(Boolean);
      out.textContent = san(lines.join("\n"));
    }
  };

  document.querySelectorAll("[data-v10-mode]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const mode = btn.getAttribute("data-v10-mode");
      const res = await invokeV10({ action: "v10_autonomy_mode", mode });
      if (out) out.textContent = san(`Operating Mode switched to: ${res.mode || mode}`);
    });
  });

  document.getElementById("v10RunBtn")?.addEventListener("click", async () => {
    const objective = (document.getElementById("v10ObjectiveInput")?.value || "").trim();
    if (!objective) return;
    if (badge) badge.textContent = "EXECUTING";
    if (out) out.textContent = san(`Running objective: ${objective}...`);
    const res = await invokeV10({ action: "v10_autonomy_run", objective });
    renderDash(res);
  });

  document.getElementById("v10ApproveBtn")?.addEventListener("click", async () => {
    if (!lastPending) return;
    const res = await invokeV10({ action: "v10_autonomy_approve", ...lastPending });
    renderDash(res);
  });

  document.getElementById("v10PauseBtn")?.addEventListener("click", async () => {
    const res = await invokeV10({ action: "v10_autonomy_pause" });
    if (out) out.textContent = san(`Paused: ${res.paused}`);
  });

  document.getElementById("v10ResumeBtn")?.addEventListener("click", async () => {
    const res = await invokeV10({ action: "v10_autonomy_resume" });
    if (out) out.textContent = san(`Resumed (paused=${res.paused})`);
  });

  document.getElementById("v10StopBtn")?.addEventListener("click", async () => {
    const res = await invokeV10({ action: "v10_autonomy_cancel" });
    if (badge) badge.textContent = "CANCELLED";
    if (out) out.textContent = san("Autonomous task stopped and state preserved.");
  });

  document.getElementById("v11TelemetryBtn")?.addEventListener("click", async () => {
    const out = document.getElementById("v11TelemetryOut");
    const badge = document.getElementById("v11StateBadge");
    const sug = document.getElementById("v11SuggestionsRow");
    const r = await window.sky?.invoke?.("sara:v11", { action: "v11_status" });
    if (r?.ok) {
      if (badge) badge.textContent = r.daemon_prewarmed ? "PRE-WARMED" : "COLD";
      const t = r.telemetry || {};
      const rm = t.metrics_ms?.router_ms?.p50 ?? 0;
      const ed = t.metrics_ms?.early_exec_vs_endpoint_ms?.p50 ?? 0;
      if (out) out.textContent = `v11.0 | Utterances: ${t.total_utterances || 0} | Router P50: ${rm}ms | Early-Exec Delta P50: ${ed}ms | Dup: ${t.duplicate_rate_pct || 0}% | Unsafe: ${t.unsafe_speculation_rate_pct || 0}% | Profile: ${r.hardware_profile?.stt_compute_type || "int8"} (${r.hardware_profile?.max_workers || 2} workers)`;
      if (sug && Array.isArray(r.hud_suggestions)) {
        sug.innerHTML = r.hud_suggestions.map((s) => `<span class="v8Badge">Predicted: ${s.intent} → ${s.target} (${Math.round((s.probability || 0) * 100)}%)</span>`).join(" ");
      }
    } else if (out) {
      out.textContent = r?.error || "Hyper-Speed v11 engine unavailable.";
    }
  });
  document.getElementById("v11StreamTestBtn")?.addEventListener("click", async () => {
    const inp = document.getElementById("v11TestInput");
    const out = document.getElementById("v11TelemetryOut");
    const txt = (inp?.value || "").trim() || "VS Code kholo aur SARA folder open karo";
    const words = txt.split(/\s+/);
    const partials = words.length > 2 ? [words.slice(0, 2).join(" "), txt, txt] : [txt, txt];
    const r = await window.sky?.invoke?.("sara:v11", { action: "v11_stream_utterance", partials, final_text: txt });
    if (r?.ok && out) {
      const d = r.trace?.deltas_ms || {};
      out.textContent = `Intent: ${r.trace?.intent} (${r.trace?.tier}) | Early-Executed: ${r.trace?.early_executed} | Delta vs Endpoint: ${d.early_exec_vs_endpoint_ms ?? 0}ms | Router: ${d.router_ms ?? 0}ms | Final: ${r.final?.action}`;
    } else if (out) {
      out.textContent = r?.error || "Stream test failed.";
    }
  });
  document.getElementById("v10MultiCursorBtn")?.addEventListener("click", async () => {
    const out = document.getElementById("v10DashOut");
    if (out) out.textContent = "Launching 4-cursor visual swarm across desktop...";
    const r = await window.sky?.invoke?.("sara:multi-cursor-demo");
    if (out) out.textContent = r?.ok ? `Multi-Cursor Swarm active: ${r.cursors} simultaneous glowing cursors.` : (r?.error || "Multi-cursor demo unavailable.");
  });
  document.getElementById("v10PaintBtn")?.addEventListener("click", async () => {
    const shape = document.getElementById("v10PaintShape")?.value || "house";
    const out = document.getElementById("v10DashOut");
    if (out) out.textContent = `Switch to MS Paint / canvas! Painting "${shape}" in 3 seconds...`;
    const r = await window.sky?.invoke?.("sara:paint-shape", { shape, size: 0.72, countdownMs: 3000 });
    if (out) out.textContent = r?.ok ? `Painted "${r.shape}" cleanly (${r.strokeCount} strokes).` : (r?.error || "Live paint failed.");
  });
  document.getElementById("v10ProactiveBtn")?.addEventListener("click", async () => {
    const res = await invokeV10({ action: "v10_proactive_scan", opt_in: true });
    if (out) {
      const items = res.suggestions || [];
      out.textContent = items.length
        ? san(items.map((s) => `• ${s.title}: ${s.detail}`).join("\n"))
        : "Proactive Scan: All clear (no unfinished tasks or low-disk warnings).";
    }
  });
})();


// --- SARA v13.1 SARA Control & Guardian Settings Panel Wiring (Autonomy, Emergency Stop/Resume, Audit Ledger, Routine Planner) ---
(function wireSaraControlSettingsPanel() {
  const gOut = () => document.getElementById("saraGuardianOut");
  const pOut = () => document.getElementById("saraPlanOut");
  const badge = () => document.getElementById("saraAutonomyBadge");

  async function callBridge(payload) {
    if (window.sara && typeof window.sara.v10 === "function") return await window.sara.v10(payload);
    if (window.sky && typeof window.sky.invoke === "function") return await window.sky.invoke("sara:v10", payload);
    return { ok: false, error: "Bridge unavailable" };
  }

  document.querySelectorAll("[data-sara-autonomy]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const mode = btn.getAttribute("data-sara-autonomy") || "balanced";
      document.querySelectorAll("[data-sara-autonomy]").forEach((b) => b.classList.toggle("primary", b === btn));
      if (badge()) badge().textContent = mode.toUpperCase();
      const res = await callBridge({ action: "v13_guardian_eval", capability: "memory.read", mode, origin: "owner" });
      if (gOut()) gOut().textContent = `Autonomy set to ${mode.toUpperCase()} · Halted: ${Boolean(res?.halted)} · Chain valid: ${res?.chain_valid !== false}`;
    });
  });

  document.getElementById("saraEmergencyStopBtn")?.addEventListener("click", async () => {
    const res = await callBridge({ action: "v13_guardian_stop", how: "settings_button" });
    if (gOut()) gOut().textContent = res?.ok ? "EMERGENCY STOP ACTIVE — All state-changing actions blocked until Owner Resume." : JSON.stringify(res);
  });

  document.getElementById("saraResumeBtn")?.addEventListener("click", async () => {
    const res = await callBridge({ action: "v13_guardian_resume", by: "owner" });
    if (gOut()) gOut().textContent = res?.ok ? "SARA resumed by Owner · Guardian active." : JSON.stringify(res);
  });

  document.getElementById("saraVerifyLedgerBtn")?.addEventListener("click", async () => {
    const res = await callBridge({ action: "v13_guardian_ledger", limit: 8 });
    const count = Array.isArray(res?.entries) ? res.entries.length : 0;
    if (gOut()) gOut().textContent = `SHA-256 Audit Ledger: ${res?.chain_valid ? "VERIFIED OK" : "CHECK FAILED"} · Recent entries: ${count}`;
  });

  document.getElementById("saraPlanDayBtn")?.addEventListener("click", async () => {
    const res = await callBridge({
      action: "v13_plan_day",
      tasks: [
        { id: "1", title: "Deep Focus Work Block", duration_minutes: 60 },
        { id: "2", title: "Review & Daily Wrap-Up", duration_minutes: 30 },
      ],
    });
    if (pOut()) {
      if (res?.ok && Array.isArray(res.blocks)) {
        pOut().textContent = res.blocks.map((b) => `• ${b.title}: ${b.start.slice(11, 16)} → ${b.end.slice(11, 16)}`).join("\n") || "No free blocks left today.";
      } else {
        pOut().textContent = JSON.stringify(res);
      }
    }
  });

  document.getElementById("saraTestCursorBtn")?.addEventListener("click", async () => {
    if (window.sara && typeof window.sara.multiCursorDemo === "function") await window.sara.multiCursorDemo();
    else if (window.sky && typeof window.sky.invoke === "function") await window.sky.invoke("sara:multi-cursor-demo");
  });
})();

document.getElementById("saraSaveVoiceSettingsBtn")?.addEventListener("click", () => {
  try {
    const prefs = {
      engine: document.getElementById("saraVoiceEngineSel")?.value || "gemini",
      pause: Number(document.getElementById("saraVoicePause")?.value || 0.55),
      followup: Number(document.getElementById("saraVoiceFollowup")?.value || 8),
      wake: Boolean(document.getElementById("saraWakeWordChk")?.checked),
      speak: Boolean(document.getElementById("saraSpeakRepliesChk")?.checked),
      mute: Boolean(document.getElementById("saraMuteAllChk")?.checked),
    };
    localStorage.setItem("sara_voice_prefs", JSON.stringify(prefs));
    const g = document.getElementById("saraGuardianOut");
    if (g) g.textContent = `Voice & Sound saved (${prefs.engine}, pause ${prefs.pause}s, wake: ${prefs.wake ? "ON" : "OFF"}).`;
  } catch {}
});


  // --- SARA v15.0 Master Autonomous Controls (Hardware, Diagnostics, 6-Agent Hub, Resumable Tasks) ---
  async function callV15(payload) {
    if (window.sky && typeof window.sky.invoke === "function") return await window.sky.invoke("sara:v15", payload);
    if (window.sara && typeof window.sara.v15 === "function") return await window.sara.v15(payload);
    return { ok: false, error: "SARA v15 bridge unavailable" };
  }
  const v15Out = document.getElementById("saraV15Out");
  const hwBadge = document.getElementById("saraHwProfileBadge");
  document.getElementById("saraV15DiagBtn")?.addEventListener("click", async () => {
    if (v15Out) v15Out.textContent = "Running SARA v15.0 self-diagnostics…";
    const r = await callV15({ action: "v15_diagnostics" });
    if (v15Out) v15Out.textContent = JSON.stringify(r, null, 2);
  });
  document.getElementById("saraV15HwBtn")?.addEventListener("click", async () => {
    const r = await callV15({ action: "v15_hardware_profile" });
    if (r?.hardware?.profile_name && hwBadge) hwBadge.textContent = r.hardware.profile_name;
    if (v15Out) v15Out.textContent = JSON.stringify(r, null, 2);
  });
  document.getElementById("saraV15AgentsBtn")?.addEventListener("click", async () => {
    const r = await callV15({ action: "v15_agents_status" });
    if (v15Out) v15Out.textContent = JSON.stringify(r, null, 2);
  });
  document.getElementById("saraV15ResumeBtn")?.addEventListener("click", async () => {
    const r = await callV15({ action: "v15_unfinished_tasks" });
    if (v15Out) v15Out.textContent = JSON.stringify(r, null, 2);
  });

