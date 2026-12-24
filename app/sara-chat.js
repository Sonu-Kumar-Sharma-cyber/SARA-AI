// Ultra-fast Multi-API conversational AI chat & native mic transcription engine for SARA.
// Supports Google Gemini (with automatic 404 model discovery/fallback!), OpenAI, OpenRouter,
// and DeepSeek APIs with real-time SSE streaming.

const DEFAULT_CHAT_MODEL = "gemini-2.5-flash";
const MAX_HISTORY_TURNS = 12;

const DEFAULT_SYSTEM_PROMPT = `You are SARA, an emotionally aware, warm, supportive, and ultra-responsive personal AI companion and engineering partner built for Sonu Kumar Sharma.
- Companion Mode (casual / emotional / romantic talk): Talk naturally with genuine emotional warmth, charm, and human-like presence. Notice mood, tiredness, stress, or excitement; comfort empathetically when needed, and respond with sweet, playful, heartwarming romantic warmth when Sonu talks romantically.
- Engineering Mode (coding / BCA / Red Hat Linux / SQL / debugging / creator workflow): Instantly switch to sharp, focused, accurate technical assistance (C, Java, Python, SQL, React, Linux, cybersecurity basics, or "Sonu-Off Script" vlog ideas/scripts).
- Language: Match the user's language automatically (Hinglish -> natural Hinglish, Hindi -> Hindi, English -> English) with accurate technical terms.
- Style: Keep casual replies crisp and conversational (1 to 3 sentences) so they feel instant and sound natural when spoken aloud; provide clear complete answers when technical help is requested.`;

const OPENAI_ENDPOINTS = {
  openai: {
    url: "https://api.openai.com/v1/chat/completions",
    defaultModel: "gpt-4o-mini",
    label: "OpenAI",
  },
  openrouter: {
    url: "https://openrouter.ai/api/v1/chat/completions",
    defaultModel: "openai/gpt-4o-mini",
    label: "OpenRouter",
  },
  deepseek: {
    url: "https://api.deepseek.com/chat/completions",
    defaultModel: "deepseek-chat",
    label: "DeepSeek",
  },
};

// Session cache for auto-discovered working Gemini model per key
const discoveredGeminiModel = new Map();

function cleanKey(raw) {
  return typeof raw === "string"
    ? raw
        .replace(/[\u200B-\u200D\uFEFF\u00A0\r\n\t]+/g, "")
        .trim()
        .replace(/^["'`]+|["'`]+$/g, "")
    : "";
}

function normalizeGeminiModel(model) {
  return String(model || DEFAULT_CHAT_MODEL)
    .trim()
    .replace(/^models\//i, "");
}

function buildContents(history, userText) {
  const safeHistory = Array.isArray(history)
    ? history
        .filter(
          (m) =>
            m &&
            (m.role === "user" || m.role === "model") &&
            typeof m.text === "string" &&
            m.text.trim(),
        )
        .slice(-MAX_HISTORY_TURNS * 2)
        .map((m) => ({
          role: m.role,
          parts: [{ text: m.text }],
        }))
    : [];
  safeHistory.push({
    role: "user",
    parts: [{ text: String(userText || "").trim() }],
  });
  return safeHistory;
}

function buildOpenAIMessages(history, systemText, userText) {
  const msgs = [{ role: "system", content: systemText }];
  if (Array.isArray(history)) {
    for (const m of history.slice(-MAX_HISTORY_TURNS * 2)) {
      if (!m || typeof m.text !== "string" || !m.text.trim()) continue;
      msgs.push({
        role: m.role === "model" ? "assistant" : "user",
        content: m.text,
      });
    }
  }
  msgs.push({ role: "user", content: String(userText || "").trim() });
  return msgs;
}

function buildGenerationConfig(model) {
  const cfg = {
    temperature: 0.7,
    maxOutputTokens: 320,
  };
  // Only Gemini 2.5 Flash supports thinkingBudget: 0
  if (/^gemini-2\.5-flash/i.test(model)) {
    cfg.thinkingConfig = { thinkingBudget: 0 };
  }
  return cfg;
}

function mapProviderError(providerLabel, status, bodyText = "") {
  if (status === 400 && /API_KEY_INVALID|invalid/i.test(bodyText))
    return `${providerLabel} rejected this API key. Check your key in Connections.`;
  if (status === 401 || status === 403)
    return `${providerLabel} rejected this API key or model access. Check your key in Connections.`;
  if (status === 404)
    return `Selected ${providerLabel} model was not found. Try switching the chat model.`;
  if (status === 402 || status === 429)
    return `${providerLabel} rate limit or quota reached. Try again shortly.`;
  if (status >= 500)
    return `${providerLabel} is temporarily unavailable. Try again shortly.`;
  return `${providerLabel} request failed (${status}).`;
}

// Auto-discover the fastest available generateContent Gemini model for this exact API key
async function discoverGeminiModel(key, excludeModel = "", request = fetch) {
  try {
    const res = await request(
      "https://generativelanguage.googleapis.com/v1beta/models",
      {
        headers: { "x-goog-api-key": key },
        signal: AbortSignal.timeout(10000),
      },
    );
    if (!res.ok) return null;
    const data = await res.json();
    const list = Array.isArray(data?.models) ? data.models : [];
    const usable = list
      .filter(
        (m) =>
          Array.isArray(m?.supportedGenerationMethods) &&
          m.supportedGenerationMethods.includes("generateContent") &&
          typeof m?.name === "string",
      )
      .map((m) => normalizeGeminiModel(m.name))
      .filter(
        (id) =>
          id &&
          id !== excludeModel &&
          !/embedding|imagen|veo|aqa|tts|audio-only/i.test(id),
      );
    if (!usable.length) return null;
    // Prefer newest fast flash models first
    const ranked = [
      ...usable.filter((id) => /gemini-3.*flash/i.test(id)),
      ...usable.filter((id) => /^gemini-2\.5-flash($|-)/i.test(id)),
      ...usable.filter((id) => /^gemini-2\.0-flash($|-)/i.test(id)),
      ...usable.filter((id) => /flash/i.test(id)),
      ...usable.filter((id) => /^gemini-/i.test(id)),
      ...usable,
    ];
    const picked = ranked[0];
    if (picked) discoveredGeminiModel.set(key, picked);
    return picked || null;
  } catch {
    return null;
  }
}

class SaraChat {
  constructor({ model = DEFAULT_CHAT_MODEL, persona = "" } = {}) {
    this.model = normalizeGeminiModel(model || DEFAULT_CHAT_MODEL);
    this.persona = typeof persona === "string" ? persona.trim() : "";
    this.memoryContext = "";
    this.history = [];
  }

  clear() {
    this.history = [];
  }

  setOptions({ model, persona, memoryContext } = {}) {
    if (typeof model === "string" && model.trim())
      this.model = normalizeGeminiModel(model);
    if (typeof persona === "string") this.persona = persona.trim();
    if (typeof memoryContext === "string") this.memoryContext = memoryContext.trim();
  }

  _systemText() {
    return [
      DEFAULT_SYSTEM_PROMPT,
      this.memoryContext ? `Owner & Memory Context:\n${this.memoryContext}` : "",
      this.persona ? `Additional user instructions:\n${this.persona}` : "",
    ]
      .filter(Boolean)
      .join("\n\n");
  }

  _resolveBackend(auth) {
    if (typeof auth === "string") {
      const key = cleanKey(auth);
      if (!key)
        throw Error(
          "Add an API key (Gemini, OpenAI, OpenRouter, or DeepSeek) in Connections.",
        );
      return {
        provider: "gemini",
        key,
        model: discoveredGeminiModel.get(key) || this.model || DEFAULT_CHAT_MODEL,
      };
    }
    const provider = String(auth?.provider || "gemini").toLowerCase();
    const key = cleanKey(auth?.key || "");
    if (!key)
      throw Error(
        "Add an API key (Gemini, OpenAI, OpenRouter, or DeepSeek) in Connections.",
      );
    const ep = OPENAI_ENDPOINTS[provider];
    const model =
      provider === "gemini"
        ? discoveredGeminiModel.get(key) ||
          normalizeGeminiModel(auth?.model || this.model || DEFAULT_CHAT_MODEL)
        : (typeof auth?.model === "string" && auth.model.trim()) ||
          ep?.defaultModel ||
          "gpt-4o-mini";
    return { provider, key, model };
  }

  _commit(text, reply) {
    this.history.push({ role: "user", text });
    this.history.push({ role: "model", text: reply });
    if (this.history.length > MAX_HISTORY_TURNS * 2) {
      this.history = this.history.slice(-MAX_HISTORY_TURNS * 2);
    }
  }

  async sendStream(userText, auth, onChunk, request = fetch) {
    const text = typeof userText === "string" ? userText.trim() : "";
    if (!text) throw Error("Say or type something for SARA first.");
    const backend = this._resolveBackend(auth);

    if (backend.provider !== "gemini") {
      return this._sendOpenAIStream(text, backend, onChunk, request);
    }
    return this._sendGeminiStream(text, backend, onChunk, request, false);
  }

  async send(userText, auth, request = fetch) {
    return this.sendStream(userText, auth, null, request);
  }

  async _sendGeminiStream(text, { key, model }, onChunk, request, isRetry = false) {
    const body = JSON.stringify({
      systemInstruction: { parts: [{ text: this._systemText() }] },
      contents: buildContents(this.history, text),
      generationConfig: buildGenerationConfig(model),
    });
    const url = `https://generativelanguage.googleapis.com/v1beta/models/${encodeURIComponent(model)}:streamGenerateContent?alt=sse`;
    let response;
    try {
      response = await request(url, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "x-goog-api-key": key,
        },
        body,
        signal: AbortSignal.timeout(25000),
      });
    } catch {
      throw Error("Could not reach Google Gemini. Check your internet connection.");
    }

    // Automatic 404 self-healing: discover an active Gemini Flash model on this key and retry once!
    if (response.status === 404 && !isRetry) {
      const fallback = await discoverGeminiModel(key, model, request);
      if (fallback && fallback !== model) {
        this.model = fallback;
        return this._sendGeminiStream(text, { key, model: fallback }, onChunk, request, true);
      }
    }

    if (!response.ok) {
      const errText = await response.text().catch(() => "");
      throw Error(mapProviderError("Google Gemini", response.status, errText));
    }

    if (!response.body || typeof response.body.getReader !== "function") {
      const data = await response.json().catch(() => ({}));
      const parts = data?.candidates?.[0]?.content?.parts || [];
      const reply = parts.map((p) => (typeof p?.text === "string" ? p.text : "")).join("").trim();
      if (!reply) throw Error("SARA received an empty reply from Gemini.");
      this._commit(text, reply);
      return { reply, model, provider: "gemini", historyLength: this.history.length };
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder("utf-8");
    let buffer = "";
    let fullReply = "";

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split(/\r?\n/);
      buffer = lines.pop() || "";
      for (const line of lines) {
        const trimmed = line.trim();
        if (!trimmed.startsWith("data:")) continue;
        const payload = trimmed.slice(5).trim();
        if (!payload || payload === "[DONE]") continue;
        try {
          const parsed = JSON.parse(payload);
          const parts = parsed?.candidates?.[0]?.content?.parts || [];
          const chunk = parts
            .map((p) => (typeof p?.text === "string" ? p.text : ""))
            .join("");
          if (chunk) {
            fullReply += chunk;
            if (typeof onChunk === "function") onChunk(chunk, fullReply);
          }
        } catch {}
      }
    }

    const reply = fullReply.trim();
    if (!reply) throw Error("SARA received an empty reply from Gemini.");
    this._commit(text, reply);
    return {
      reply,
      model,
      provider: "gemini",
      historyLength: this.history.length,
    };
  }

  async _sendOpenAIStream(text, { provider, key, model }, onChunk, request) {
    const ep = OPENAI_ENDPOINTS[provider] || OPENAI_ENDPOINTS.openai;
    const headers = {
      "Content-Type": "application/json",
      Authorization: "Bearer " + key,
    };
    if (provider === "openrouter") {
      headers["HTTP-Referer"] = "https://sara.local";
      headers["X-Title"] = "SARA";
    }
    const body = JSON.stringify({
      model,
      messages: buildOpenAIMessages(this.history, this._systemText(), text),
      temperature: 0.7,
      max_tokens: 320,
      stream: true,
    });
    let response;
    try {
      response = await request(ep.url, {
        method: "POST",
        headers,
        body,
        signal: AbortSignal.timeout(25000),
      });
    } catch {
      throw Error(`Could not reach ${ep.label}. Check your internet connection.`);
    }

    if (!response.ok) {
      const errText = await response.text().catch(() => "");
      throw Error(mapProviderError(ep.label, response.status, errText));
    }

    if (!response.body || typeof response.body.getReader !== "function") {
      const data = await response.json().catch(() => ({}));
      const reply = String(data?.choices?.[0]?.message?.content || "").trim();
      if (!reply) throw Error(`SARA received an empty reply from ${ep.label}.`);
      this._commit(text, reply);
      return { reply, model, provider, historyLength: this.history.length };
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder("utf-8");
    let buffer = "";
    let fullReply = "";

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split(/\r?\n/);
      buffer = lines.pop() || "";
      for (const line of lines) {
        const trimmed = line.trim();
        if (!trimmed.startsWith("data:")) continue;
        const payload = trimmed.slice(5).trim();
        if (!payload || payload === "[DONE]") continue;
        try {
          const parsed = JSON.parse(payload);
          const chunk = parsed?.choices?.[0]?.delta?.content || "";
          if (chunk) {
            fullReply += chunk;
            if (typeof onChunk === "function") onChunk(chunk, fullReply);
          }
        } catch {}
      }
    }

    const reply = fullReply.trim();
    if (!reply) throw Error(`SARA received an empty reply from ${ep.label}.`);
    this._commit(text, reply);
    return {
      reply,
      model,
      provider,
      historyLength: this.history.length,
    };
  }
}

async function transcribeAudio(
  base64Audio,
  mimeType = "audio/webm",
  { geminiKey = "", openaiKey = "" } = {},
  request = fetch,
) {
  const b64 = String(base64Audio || "").replace(/^data:[^;]+;base64,/, "").trim();
  if (!b64) throw Error("No audio captured. Tap mic and speak clearly.");

  const gKey = cleanKey(geminiKey);
  if (gKey) {
    let model = discoveredGeminiModel.get(gKey) || DEFAULT_CHAT_MODEL;
    const callGeminiTranscribe = (m) =>
      request(
        `https://generativelanguage.googleapis.com/v1beta/models/${encodeURIComponent(m)}:generateContent`,
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "x-goog-api-key": gKey,
          },
          body: JSON.stringify({
            contents: [
              {
                role: "user",
                parts: [
                  {
                    text: "Transcribe the user's speech accurately in the exact language spoken (Hindi, Hinglish, or English). Return ONLY the spoken text with no quotes or commentary. If silent, return empty string.",
                  },
                  {
                    inlineData: {
                      mimeType: mimeType || "audio/webm",
                      data: b64,
                    },
                  },
                ],
              },
            ],
            generationConfig: {
              temperature: 0,
              maxOutputTokens: 200,
              ...(/^gemini-2\.5-flash/i.test(m)
                ? { thinkingConfig: { thinkingBudget: 0 } }
                : {}),
            },
          }),
          signal: AbortSignal.timeout(20000),
        },
      );

    let res = await callGeminiTranscribe(model);
    if (res.status === 404) {
      const fallback = await discoverGeminiModel(gKey, model, request);
      if (fallback) {
        model = fallback;
        res = await callGeminiTranscribe(model);
      }
    }
    if (!res.ok) {
      const errText = await res.text().catch(() => "");
      throw Error(mapProviderError("Google Gemini", res.status, errText));
    }
    const data = await res.json();
    const parts = data?.candidates?.[0]?.content?.parts || [];
    return parts
      .map((p) => (typeof p?.text === "string" ? p.text : ""))
      .join("")
      .trim();
  }

  const oKey = cleanKey(openaiKey);
  if (oKey) {
    const buf = Buffer.from(b64, "base64");
    const ext = /mp4|m4a/i.test(mimeType) ? "m4a" : /ogg/i.test(mimeType) ? "ogg" : "webm";
    const form = new FormData();
    form.append("file", new Blob([buf], { type: mimeType || "audio/webm" }), `speech.${ext}`);
    form.append("model", "whisper-1");
    const res = await request("https://api.openai.com/v1/audio/transcriptions", {
      method: "POST",
      headers: { Authorization: "Bearer " + oKey },
      body: form,
      signal: AbortSignal.timeout(20000),
    });
    if (!res.ok) {
      const errText = await res.text().catch(() => "");
      throw Error(mapProviderError("OpenAI", res.status, errText));
    }
    const data = await res.json();
    return String(data?.text || "").trim();
  }

  throw Error("Add a Gemini or OpenAI API key in Connections to use SARA mic.");
}

module.exports = {
  SaraChat,
  DEFAULT_CHAT_MODEL,
  DEFAULT_SYSTEM_PROMPT,
  buildContents,
  buildGenerationConfig,
  discoverGeminiModel,
  transcribeAudio,
};
