const crypto = require("node:crypto");
const fs = require("node:fs");
const path = require("node:path");
const { languageCode } = require("./languages");
const { localModel, studioId } = require("./local-services");
const { normalizeBaseUrl } = require("./gateway-url");

let vaultDir = null;
function setVaultDir(dir) {
  if (typeof dir === "string" && dir.trim()) vaultDir = dir.trim();
}
function vaultKeyBytes() {
  if (!vaultDir) {
    return crypto.createHash("sha256").update("sara-assistant-local-vault").digest();
  }
  try {
    fs.mkdirSync(vaultDir, { recursive: true, mode: 0o700 });
    const keyFile = path.join(vaultDir, "sara-vault.key");
    if (fs.existsSync(keyFile)) {
      const hex = fs.readFileSync(keyFile, "utf8").trim();
      if (/^[0-9a-f]{64}$/i.test(hex)) return Buffer.from(hex, "hex");
    }
    const raw = crypto.randomBytes(32);
    fs.writeFileSync(keyFile, raw.toString("hex"), { mode: 0o600 });
    return raw;
  } catch {
    return crypto.createHash("sha256").update("sara-assistant-local-vault:" + vaultDir).digest();
  }
}
function encryptVault(plain) {
  const iv = crypto.randomBytes(12);
  const cipher = crypto.createCipheriv("aes-256-gcm", vaultKeyBytes(), iv);
  const enc = Buffer.concat([cipher.update(String(plain), "utf8"), cipher.final()]);
  const tag = cipher.getAuthTag();
  return "enc2:" + Buffer.concat([iv, tag, enc]).toString("base64");
}
function decryptVault(token) {
  const raw = Buffer.from(token.slice(5), "base64");
  if (raw.length < 29) return "";
  const iv = raw.subarray(0, 12);
  const tag = raw.subarray(12, 28);
  const data = raw.subarray(28);
  const decipher = crypto.createDecipheriv("aes-256-gcm", vaultKeyBytes(), iv);
  decipher.setAuthTag(tag);
  return Buffer.concat([decipher.update(data), decipher.final()]).toString("utf8");
}
function maskSecret(secret) {
  const s = typeof secret === "string" ? secret.trim() : "";
  if (!s) return "";
  if (s.length <= 8) return "••••" + s.slice(-2);
  return s.slice(0, 4) + "••••••" + s.slice(-4);
}

// “clicks” is from earlier versions. Settings no longer offers it.
const reviewModes = ["matters", "all", "clicks", "never"];
const names = {
  openai: "OpenAI",
  google: "Google",
  api: "OpenAI",
  vercel: "Vercel AI Gateway",
  deepseek: "DeepSeek",
  custom: "OpenAI-compatible API",
  openrouter: "OpenRouter",
  trustedrouter: "TrustedRouter",
  routerlive: "OpenRouter",
  gemini: "Google",
};
// Two ways to use one service share its key.
const slots = {
  openai: "secret",
  google: "geminiSecret",
  api: "secret",
  vercel: "gatewaySecret",
  deepseek: "deepseekSecret",
  custom: "customSecret",
  openrouter: "routerSecret",
  trustedrouter: "trustedRouterSecret",
  routerlive: "routerSecret",
  gemini: "geminiSecret",
};
const variables = {
  openai: "OPENAI_API_KEY",
  google: "GEMINI_API_KEY",
  api: "OPENAI_API_KEY",
  vercel: "AI_GATEWAY_API_KEY",
  deepseek: "DEEPSEEK_API_KEY",
  custom: "OPENSKY_CUSTOM_API_KEY",
  openrouter: "OPENROUTER_API_KEY",
  trustedrouter: "TRUSTEDROUTER_API_KEY",
  routerlive: "OPENROUTER_API_KEY",
  gemini: "GEMINI_API_KEY",
};
// Read only the provider settings we use. Keep credentials out of the
// environment inherited by helpers, browsers and other apps we start.
function takeProviderEnvironment(env) {
  const settings = Object.create(null);
  const names = new Set(Object.values(variables));
  for (const name of [...names, "ELEVENLABS_API_KEY", "OPENSKY_CUSTOM_BASE_URL", "OPENSKY_MODEL"]) {
    if (env[name] !== undefined) settings[name] = env[name];
  }
  // Windows names are case-insensitive. A spread copy of process.env isn't.
  for (const name of Object.keys(env)) {
    if (names.has(name.toUpperCase()) || /_API_KEY$/i.test(name))
      delete env[name];
  }
  return settings;
}
const liveModels = {
  gemini: ["gemini-4-live", "gemini-live-1", "gemini-3.8-live", "gemini-2.5-flash-native-audio-preview-12-2025"],
  routerlive: ["google/gemini-3.8-live"],
};
const defaults = {
  openai: "gpt-6.1-terra",
  google: "gemini-4-neon",
  api: "gpt-realtime-2.1",
  vercel: "openai/gpt-6.1-terra",
  deepseek: "deepseek-flash",
  custom: "",
  openrouter: "openai/gpt-6.1-terra",
  trustedrouter: "anthropic/claude-haiku-5.5",
  gemini: liveModels.gemini[0],
  routerlive: liveModels.routerlive[0],
  here: "qwen3-vl-2b",
  ollama: "qwen3-vl:2b-instruct",
  studio: "",
  minicpm: "MiniCPM-o 4.5",
  chatgpt: "",
};

// Keep existing fallback priority so adding another key does not reroute requests.
function availableKey(config, env = process.env) {
  return [
    "gemini",
    "api",
    "openrouter",
    "vercel",
    "deepseek",
    "trustedrouter",
  ].find((id) => env[variables[id]] || config[slots[id]]);
}
function modelSettings(config, env = process.env) {
  return {
    ...defaults,
    ollama: config.model || defaults.ollama,
    api: env.OPENSKY_MODEL || defaults.api,
    ...config.models,
  };
}
// A custom key only applies to its configured root, including any tenant path.
function customEnvRoot(env) {
  if (!env.OPENSKY_CUSTOM_API_KEY || !env.OPENSKY_CUSTOM_BASE_URL) return "";
  try {
    return normalizeBaseUrl(env.OPENSKY_CUSTOM_BASE_URL);
  } catch {
    return "";
  }
}
function activeVariable(id, config, env) {
  if (
    id === "custom" &&
    (!config.customBaseUrl || config.customBaseUrl !== customEnvRoot(env))
  )
    return null;
  return env[variables[id]] ? variables[id] : null;
}
function credentials(config, env = process.env) {
  const result = Object.fromEntries(
    Object.keys(slots).map((id) => [
      id,
      {
        saved: Boolean(config[slots[id]]),
        env: activeVariable(id, config, env),
      },
    ]),
  );
  result.custom.envBaseUrl = customEnvRoot(env);
  return result;
}
function readKey(id, config, storage, env = process.env) {
  if (!Object.hasOwn(slots, id)) return null;
  const variable = activeVariable(id, config, env);
  if (variable) return env[variable];
  const value = config[slots[id]];
  if (!value) return "";
  let secret = "";
  try {
    secret =
      typeof value === "string" && value.startsWith("enc2:")
        ? decryptVault(value)
        : storage.decryptString(Buffer.from(value, "base64"));
  } catch {
    return "";
  }
  if (id !== "custom") return secret;
  // Also check at use time in case the preferences file was edited directly.
  const prefix = config.customBaseUrl + "\n";
  return secret.startsWith(prefix) ? secret.slice(prefix.length) : "";
}

function validModel(id, model) {
  if (typeof model !== "string") return false;
  if (id === "studio") return studioId(model);
  if (id === "minicpm" || id === "here") return model === defaults[id];
  // A custom ID is sent as a JSON string. Gateways can use names like @org/model+vision.
  if (id === "custom")
    return !!model.trim() && /^[^\p{Cc}]{1,256}$/u.test(model);
  return /^[~a-zA-Z0-9._:/-]{1,160}$/.test(model);
}
function saveConfig(config, prefs, storage, env = process.env) {
  const { provider: id, model, key, remove } = prefs;
  if (!Object.hasOwn(defaults, id)) throw Error("Unknown connection.");
  if (!validModel(id, model)) throw Error("Choose a model first.");
  if (id === "ollama" && !localModel(model))
    throw Error("Use a locally installed model.");
  if (liveModels[id] && !liveModels[id].includes(model))
    throw Error("Select a supported Gemini Live model.");
  // The approval level belongs to the person, not to the AI. Switching AI
  // keeps it, so hands-free stays hands-free.
  const customRoot = id === "custom" ? normalizeBaseUrl(prefs.baseUrl) : null;
  const next = {
    ...config,
    provider: id,
    models: { ...config.models, [id]: model },
    slow: !!prefs.slow,
    reviewMode: reviewModes.includes(prefs.reviewMode)
      ? prefs.reviewMode
      : reviewModes.includes(config.reviewMode)
        ? config.reviewMode
        : "never",
    shareControls: id !== "minicpm" && prefs.shareControls === true,
    localVoice:
      id === "chatgpt" && typeof prefs.localVoice === "boolean"
        ? prefs.localVoice
        : !!config.localVoice,
    speed:
      id === "chatgpt"
        ? ["priority", "ultrafast"].includes(prefs.speed)
          ? prefs.speed
          : ""
        : config.speed,
    language: languageCode(prefs.language ?? config.language),
    preferences: prefs.preferences.slice(0, 3000),
    onboarded: true,
    autoListen: !!prefs.autoListen,
  };
  if (id === "custom") {
    next.customBaseUrl = customRoot;
    if (config.customBaseUrl !== next.customBaseUrl) {
      delete next[slots.custom];
      if (config.customBaseUrl) next.shareControls = false;
      if (config.customBaseUrl) next.autoListen = false;
    }
  }
  if (slots[id]) {
    const slot = slots[id];
    if (remove) delete next[slot];
    if (key) {
      if (activeVariable(id, next, env))
        throw Error("The environment key is active.");
      if (
        id !== "trustedrouter" &&
        id !== "custom" &&
        key.startsWith("sk-tr-v1-")
      )
        throw Error("Choose TrustedRouter for this key.");
      if (id !== "vercel" && id !== "custom" && /^vck[_-]/.test(key))
        throw Error("Choose Vercel AI Gateway for this key.");
      if (id === "vercel" && /^(sk-|AIza|AQ\.|vcp_)/.test(key))
        throw Error("Use a Vercel AI Gateway API key.");
      if (
        ["openai", "api", "deepseek", "trustedrouter"].includes(id) &&
        key.startsWith("sk-or-")
      )
        throw Error("Choose OpenRouter for this key.");
      if (
        ["deepseek", "trustedrouter"].includes(id) &&
        key.startsWith("sk-proj-")
      )
        throw Error("Choose OpenAI for this key.");
      if (slot === "routerSecret" && !key.startsWith("sk-or-"))
        throw Error("Use an OpenRouter key beginning with sk-or-.");
      if (["gemini", "google"].includes(id) && key.startsWith("sk-"))
        throw Error("Use a Gemini API key from Google AI Studio.");
      if (
        ["openai", "api", "deepseek", "trustedrouter"].includes(id) &&
        /^(AIza|AQ\.)/.test(key)
      )
        throw Error("Choose Google for this key.");
      const secret = id === "custom" ? next.customBaseUrl + "\n" + key : key;
      if (
        storage &&
        typeof storage.isEncryptionAvailable === "function" &&
        storage.isEncryptionAvailable() &&
        !(
          typeof storage.getSelectedStorageBackend === "function" &&
          storage.getSelectedStorageBackend() === "basic_text"
        )
      ) {
        next[slot] = storage.encryptString(secret).toString("base64");
      } else {
        next[slot] = encryptVault(secret);
      }
    }
    if (id !== "custom" && !env[variables[id]] && !next[slot] && !remove)
      throw Error("Enter your " + names[id] + " API key.");
    if (remove && !key) next.autoListen = false;
  }
  return next;
}
function codexModels(data) {
  return data
    .filter((m) => m.inputModalities?.includes("image") && !m.hidden)
    .map((m) => ({
      id: m.model,
      audio: m.inputModalities.includes("audio"),
      preferred: !!m.isDefault,
      tiers: (m.serviceTiers || [])
        .filter((t) => ["priority", "ultrafast"].includes(t.id))
        .map((t) => ({ id: t.id, name: t.name })),
    }))
    .sort(
      (a, b) =>
        Number(b.audio) - Number(a.audio) ||
        Number(b.preferred) - Number(a.preferred),
    );
}
// One malformed catalog entry should not hide the other models. Strings also
// have includes(), but only an array can declare individual capabilities.
function hasCapability(list, name) {
  return Array.isArray(list) && list.includes(name);
}
function routerModels(data) {
  return data
    .filter(
      (m) =>
        validModel("openrouter", m?.id) &&
        hasCapability(m.architecture?.input_modalities, "image") &&
        hasCapability(m.supported_parameters, "tools") &&
        !m.id.endsWith(":batch"),
    )
    .map((m) => ({
      id: m.id,
      audio: m.architecture.input_modalities.includes("audio"),
    }))
    .sort(
      (a, b) => Number(b.audio) - Number(a.audio) || a.id.localeCompare(b.id),
    );
}
// Keep existing choices, including explicit opt-outs from older versions.
function sharesControls(config, id) {
  return id !== "minicpm" && config.shareControls === true;
}
function readSecret(slot, envName, config, storage, env = process.env) {
  if (envName && env[envName]) return env[envName];
  const value = config?.[slot];
  if (!value) return "";
  try {
    if (typeof value === "string" && value.startsWith("enc2:"))
      return decryptVault(value);
    return storage.decryptString(Buffer.from(value, "base64"));
  } catch {
    return "";
  }
}
function encryptSecret(secret, storage, envName) {
  const clean = typeof secret === "string" ? secret.trim() : "";
  if (!clean)
    throw Error("Enter a valid API key for " + (envName || "this service") + ".");
  try {
    if (
      storage &&
      typeof storage.isEncryptionAvailable === "function" &&
      storage.isEncryptionAvailable() &&
      !(
        typeof storage.getSelectedStorageBackend === "function" &&
        storage.getSelectedStorageBackend() === "basic_text"
      )
    ) {
      return storage.encryptString(clean).toString("base64");
    }
  } catch {
    // Fall through to persistent AES-256-GCM local vault so keys survive restarts.
  }
  return encryptVault(clean);
}
module.exports = {
  readSecret,
  encryptSecret,
  setVaultDir,
  maskSecret,
  sharesControls,
  takeProviderEnvironment,
  availableKey,
  modelSettings,
  credentials,
  readKey,
  saveConfig,
  validModel,
  hasCapability,
  codexModels,
  routerModels,
  liveModels,
  defaults,
  slots,
  reviewModes,
};
