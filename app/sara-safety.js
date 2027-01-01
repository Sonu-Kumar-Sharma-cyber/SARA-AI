// SARA Execution Modes (Drive / Guide / Dry-run), Safety Gate, and SARA Doctor
// diagnostics — built for fast, safe, transparent desktop automation.

const EXECUTION_MODES = ["drive", "guide", "dry-run"];

const DANGEROUS_PATTERNS = [
  /\brm\s+-[a-z]*r[a-z]*f[a-z]*\s+[\/\\~]/i,
  /\bformat\s+[a-z]:/i,
  /\bdel\s+\/[a-z]*s[a-z]*\s+\/[a-z]*q/i,
  /\brd\s+\/s\s+\/q\s+[a-z]:\\/i,
  /\brmdir\s+\/s\s+\/q\s+[a-z]:\\/i,
  /\bshutdown\s+(\/s|\/r|-h|-r)/i,
  /\breg\s+delete\s+hk(lm|cu)\\/i,
  /\bmkfs\./i,
  /\bdd\s+if=.*of=\/dev\//i,
];

function normalizeMode(mode) {
  const m = typeof mode === "string" ? mode.trim().toLowerCase() : "";
  return EXECUTION_MODES.includes(m) ? m : "drive";
}

function checkSafetyGate(step) {
  if (!step || typeof step !== "object") return { allowed: true };
  const text = [step.text, step.command, step.cmd, step.url]
    .filter((v) => typeof v === "string")
    .join(" ");
  if (text) {
    for (const pattern of DANGEROUS_PATTERNS) {
      if (pattern.test(text)) {
        return {
          allowed: false,
          reason: "Blocked by SARA Safety Gate: potentially destructive system command.",
        };
      }
    }
  }
  return { allowed: true };
}

function describeAction(step) {
  if (!step || typeof step !== "object") return "SARA · Working";
  const a = String(step.action || "").toLowerCase();
  if (a === "click") return "SARA · Clicking";
  if (a === "double_click") return "SARA · Double-clicking";
  if (a === "right_click") return "SARA · Right-clicking";
  if (a === "drag") return "SARA · Dragging";
  if (a === "type" || a === "paste") return "SARA · Typing";
  if (a === "scroll") return "SARA · Scrolling";
  if (a === "press") return `SARA · Key ${step.key || ""}`.trim();
  if (a === "open") return `SARA · Opening ${step.app || step.url || ""}`.trim();
  if (a === "move") return "SARA · Pointing";
  return "SARA · Working";
}

function runDoctor({
  apiKeys = {},
  activeProvider = "",
  activeChatModel = "",
  elevenLabsReady = false,
  executionMode = "drive",
  cursorEnabled = true,
  quietMode = false,
  displayInfo = null,
  platform = process.platform,
} = {}) {
  const savedApis = Object.entries(apiKeys)
    .filter(([, ready]) => Boolean(ready))
    .map(([name]) => name);

  const scalePct = displayInfo?.scaleFactor
    ? Math.round(displayInfo.scaleFactor * 100)
    : 100;
  const resText =
    displayInfo?.width && displayInfo?.height
      ? `${displayInfo.width}×${displayInfo.height} @ ${scalePct}% DPI`
      : "Standard DPI";

  const checks = [
    {
      id: "apis",
      label: "AI API Keys (API-Only)",
      ok: savedApis.length > 0,
      detail:
        savedApis.length > 0
          ? `Ready (${savedApis.join(", ")}) · Active: ${activeProvider || savedApis[0]}${activeChatModel ? ` · Model: ${activeChatModel} (404 auto-fallback active)` : ""}`
          : "No API key saved yet. Add a Gemini, OpenAI, OpenRouter, or DeepSeek API key in Connections.",
    },
    {
      id: "voice",
      label: "SARA Voice & Mic",
      ok: savedApis.includes("Gemini") || savedApis.includes("OpenAI"),
      detail:
        savedApis.includes("Gemini") || savedApis.includes("OpenAI")
          ? `Native API mic transcription ready${elevenLabsReady ? " + ElevenLabs Voice active" : " (System voice fallback)"}. If Windows mic is silent, verify Settings > System > Sound > Input.`
          : "Add a Gemini or OpenAI API key for native mic transcription.",
    },
    {
      id: "display",
      label: "Cursor & Coordinate Calibration",
      ok: Boolean(cursorEnabled),
      detail: `${resText} · Pixel-exact DPI snap active · Independent SARA Cursor ${cursorEnabled ? "ON (mouse stays where SARA clicked)" : "OFF"}.`,
    },
    {
      id: "mode",
      label: "Execution & Focus Mode",
      ok: true,
      detail:
        (executionMode === "drive"
          ? "Drive mode (Hands-free)"
          : executionMode === "guide"
            ? "Guide mode (Point & highlight)"
            : "Dry-run mode (Preview only)") +
        (quietMode ? " · Quiet/Gaming Mode ON (no popup interruptions)" : " · Quiet Mode OFF"),
    },
    {
      id: "safety",
      label: "SARA Safety Gate",
      ok: true,
      detail: `Active on ${platform === "win32" ? "Windows" : platform === "darwin" ? "macOS" : "Linux"} — blocks destructive shell commands & INR 0 API-only guardrails.`,
    },
  ];

  return {
    ok: checks.every((c) => c.ok),
    savedApis,
    checks,
  };
}

module.exports = {
  EXECUTION_MODES,
  normalizeMode,
  checkSafetyGate,
  describeAction,
  runDoctor,
};
