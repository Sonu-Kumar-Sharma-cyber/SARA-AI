// ElevenLabs Text-to-Speech & Personal Voice client for SARA.
// Supports user-supplied ElevenLabs API keys (both full and scoped keys)
// and personal/cloned Voice IDs with ultra-low-latency streaming synthesis.

const BASE_URL = "https://api.elevenlabs.io/v1";
const DEFAULT_MODEL = "eleven_flash_v2_5";
const ALLOWED_MODELS = [
  "eleven_flash_v2_5",
  "eleven_turbo_v2_5",
  "eleven_multilingual_v2",
  "eleven_monolingual_v1",
];
// Built-in ElevenLabs Premade voices that work on Free-tier API keys.
const FREE_PREMADE_FALLBACK_VOICES = [
  "EXAVITQu4vr4xnSDxMaL", // Sarah (Premade, Free-tier compatible)
  "21m00Tcm4TlvDq8ikWAM", // Rachel (Premade, Free-tier compatible)
];

// Sanitize pasted API keys aggressively: strip whitespace, invisible Unicode,
// surrounding quotes, and accidental header prefixes like "xi-api-key:" or "Bearer ".
function sanitizeApiKey(apiKey) {
  let key = typeof apiKey === "string" ? apiKey : "";
  key = key
    .replace(/[\u200B-\u200D\uFEFF\u00A0\r\n\t]+/g, "")
    .trim()
    .replace(/^["'`]+|["'`]+$/g, "")
    .replace(/^(?:xi-api-key|bearer)\s*[:=]?\s*/i, "")
    .trim();
  return key;
}

function validateApiKey(apiKey) {
  const key = sanitizeApiKey(apiKey);
  if (!key || key.length < 8)
    throw Error("Enter a valid ElevenLabs API key first.");
  return key;
}

function validateVoiceId(voiceId) {
  const id = typeof voiceId === "string"
    ? voiceId.replace(/[\u200B-\u200D\uFEFF\u00A0\r\n\t]+/g, "").trim()
    : "";
  if (!id || !/^[a-zA-Z0-9_-]{8,128}$/.test(id))
    throw Error("Enter a valid ElevenLabs Voice ID (or pick one from your voices).");
  return id;
}

function cleanTextForSpeech(text) {
  return String(text || "")
    .replace(/```[\s\S]*?```/g, " ")
    .replace(/`([^`]+)`/g, "$1")
    .replace(/[*_~#>]+/g, " ")
    .replace(/\[([^\]]+)\]\([^)]+\)/g, "$1")
    .replace(/\s+/g, " ")
    .trim()
    .slice(0, 1200);
}

async function parseErrorDetail(response) {
  try {
    const raw = await response.text();
    if (!raw) return { code: "", message: "" };
    try {
      const parsed = JSON.parse(raw);
      const d = parsed?.detail;
      if (typeof d === "string") return { code: "", message: d };
      if (d && typeof d === "object") {
        return {
          code: String(d.status || d.code || ""),
          message: String(d.message || ""),
        };
      }
      return {
        code: String(parsed?.status || ""),
        message: String(parsed?.message || ""),
      };
    } catch {
      return { code: "", message: raw.slice(0, 200) };
    }
  } catch {
    return { code: "", message: "" };
  }
}

function mapHttpError(status, detail = {}) {
  const code = (detail.code || "").toLowerCase();
  const msg = detail.message || "";

  if (code === "missing_permissions" || /missing.*permission/i.test(msg)) {
    return (
      "This ElevenLabs key is scoped and missing a permission" +
      (msg ? ` (${msg})` : "") +
      ". You can still paste your Voice ID directly, or enable Text-to-Speech & Voices Read in ElevenLabs."
    );
  }
  if (code === "quota_exceeded" || /quota|credit|character/i.test(msg)) {
    return "ElevenLabs character quota exceeded on this account.";
  }
  if (status === 401) {
    return (
      "ElevenLabs rejected this API key" +
      (msg ? ` (${msg})` : "") +
      ". Make sure you copied the full key without extra spaces."
    );
  }
  if (status === 402) {
    return "ElevenLabs Free plan cannot use Voice Library voices via API. Pick a Premade voice or disable ElevenLabs to use free Windows voice.";
  }
  if (status === 403) {
    return (
      "ElevenLabs denied access (403)" +
      (msg ? `: ${msg}` : ". Check key permissions or disable VPN/proxy.")
    );
  }
  if (status === 404) {
    return "ElevenLabs Voice ID not found. Check your personal Voice ID.";
  }
  if (status === 422) {
    return msg
      ? `ElevenLabs rejected the request: ${msg}`
      : "ElevenLabs rejected the voice or model settings.";
  }
  if (status === 429) {
    return "ElevenLabs rate limit or character quota reached. Try again shortly.";
  }
  if (status >= 500) {
    return "ElevenLabs is temporarily unavailable. Try again shortly.";
  }
  return msg ? `ElevenLabs error (${status}): ${msg}` : `ElevenLabs request failed (${status}).`;
}

// Verify an ElevenLabs API key cleanly, supporting BOTH full keys and scoped TTS-only keys.
async function verifyApiKey(apiKey, request = fetch) {
  const key = validateApiKey(apiKey);
  try {
    const res = await request(`${BASE_URL}/voices`, {
      method: "GET",
      headers: { "xi-api-key": key, Accept: "application/json" },
      signal: AbortSignal.timeout(10000),
    });
    if (res.ok) {
      const data = await res.json().catch(() => ({}));
      const count = Array.isArray(data?.voices) ? data.voices.length : 0;
      return { ok: true, scoped: false, voiceCount: count };
    }
    const detail = await parseErrorDetail(res);
    // Scoped keys often lack voices_read but still have text_to_speech permission!
    if (
      (res.status === 401 || res.status === 403) &&
      (detail.code === "missing_permissions" || /missing.*permission/i.test(detail.message))
    ) {
      const modelRes = await request(`${BASE_URL}/models`, {
        method: "GET",
        headers: { "xi-api-key": key, Accept: "application/json" },
        signal: AbortSignal.timeout(8000),
      }).catch(() => null);
      if (modelRes && modelRes.ok) {
        return {
          ok: true,
          scoped: true,
          voiceCount: 0,
          note: "Key accepted (scoped key without voices_read). Paste your Voice ID directly.",
        };
      }
      return {
        ok: true,
        scoped: true,
        voiceCount: 0,
        note: "Key accepted (scoped TTS key). Paste your Voice ID directly to speak.",
      };
    }
    throw Error(mapHttpError(res.status, detail));
  } catch (err) {
    if (err?.message && /ElevenLabs|key|permission|quota|access/i.test(err.message)) {
      throw err;
    }
    throw Error("Could not reach ElevenLabs. Check your internet connection.");
  }
}

async function fetchVoices(apiKey, request = fetch) {
  const key = validateApiKey(apiKey);
  let response;
  try {
    response = await request(`${BASE_URL}/voices`, {
      method: "GET",
      headers: {
        "xi-api-key": key,
        Accept: "application/json",
      },
      signal: AbortSignal.timeout(10000),
    });
  } catch {
    throw Error("Could not reach ElevenLabs. Check your internet connection.");
  }
  if (!response.ok) {
    const detail = await parseErrorDetail(response);
    throw Error(mapHttpError(response.status, detail));
  }
  const data = await response.json();
  const list = Array.isArray(data?.voices) ? data.voices : [];
  const personalOrder = {
    cloned: 0,
    professional: 1,
    generated: 2,
    premade: 3,
  };
  return list
    .filter((v) => v && typeof v.voice_id === "string" && typeof v.name === "string")
    .map((v) => ({
      id: v.voice_id,
      name: v.name,
      category: v.category || "custom",
    }))
    .sort((a, b) => {
      const rankA = personalOrder[a.category] ?? 2;
      const rankB = personalOrder[b.category] ?? 2;
      return rankA - rankB || a.name.localeCompare(b.name);
    });
}

async function synthesizeSpeech(
  {
    apiKey,
    voiceId,
    text,
    modelId = DEFAULT_MODEL,
    stability = 0.45,
    similarityBoost = 0.8,
    style = 0.15,
  },
  request = fetch,
) {
  const key = validateApiKey(apiKey);
  const voice = validateVoiceId(voiceId);
  const spoken = cleanTextForSpeech(text);
  if (!spoken) throw Error("Nothing to speak.");
  const primaryModel = ALLOWED_MODELS.includes(modelId) ? modelId : DEFAULT_MODEL;
  const fallbackOrder = [
    primaryModel,
    ...ALLOWED_MODELS.filter((m) => m !== primaryModel),
  ];

  const attemptSynthesis = async (model, targetVoice = voice) => {
    // Use the low-latency streaming endpoint with compact 22kHz MP3 for instant playback
    const url = `${BASE_URL}/text-to-speech/${encodeURIComponent(targetVoice)}/stream?optimize_streaming_latency=4&output_format=mp3_22050_32`;
    let response;
    for (let attempt = 0; attempt < 2; attempt++) {
      try {
        response = await request(url, {
          method: "POST",
          headers: {
            "xi-api-key": key,
            "Content-Type": "application/json",
            Accept: "audio/mpeg",
          },
          body: JSON.stringify({
            text: spoken,
            model_id: model,
            voice_settings: {
              stability,
              similarity_boost: similarityBoost,
              style,
              use_speaker_boost: true,
            },
          }),
          signal: AbortSignal.timeout(18000),
        });
        if (response.status >= 500 && attempt === 0) continue;
        break;
      } catch {
        if (attempt === 1) {
          throw Error("Could not reach ElevenLabs. Check your internet connection.");
        }
      }
    }
    return response;
  };

  let lastError = null;
  for (let i = 0; i < Math.min(fallbackOrder.length, 2); i++) {
    const model = fallbackOrder[i];
    const response = await attemptSynthesis(model, voice);
    if (response.ok) {
      const buf = Buffer.from(await response.arrayBuffer());
      if (!buf.length) throw Error("ElevenLabs returned empty audio.");
      return "data:audio/mpeg;base64," + buf.toString("base64");
    }
    const detail = await parseErrorDetail(response);
    // Free-plan accounts get HTTP 402 on Community/Library voices: auto-fallback to a Free Premade voice!
    if (response.status === 402) {
      for (const fallbackVoice of FREE_PREMADE_FALLBACK_VOICES) {
        if (fallbackVoice === voice) continue;
        const fbRes = await attemptSynthesis(model, fallbackVoice);
        if (fbRes.ok) {
          const fbBuf = Buffer.from(await fbRes.arrayBuffer());
          if (fbBuf.length) {
            return "data:audio/mpeg;base64," + fbBuf.toString("base64");
          }
        }
      }
    }
    // If model is unsupported on this voice/plan (400/422), try fallback model once
    if ((response.status === 400 || response.status === 422) && i === 0) {
      lastError = mapHttpError(response.status, detail);
      continue;
    }
    throw Error(mapHttpError(response.status, detail));
  }
  throw Error(lastError || "ElevenLabs voice synthesis failed.");
}

module.exports = {
  BASE_URL,
  DEFAULT_MODEL,
  ALLOWED_MODELS,
  sanitizeApiKey,
  validateApiKey,
  validateVoiceId,
  cleanTextForSpeech,
  verifyApiKey,
  fetchVoices,
  synthesizeSpeech,
};
