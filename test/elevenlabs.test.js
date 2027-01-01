const test = require("node:test");
const assert = require("node:assert/strict");
const {
  fetchVoices,
  synthesizeSpeech,
  cleanTextForSpeech,
  DEFAULT_MODEL,
} = require("../app/elevenlabs");

test("cleanTextForSpeech strips markdown clutter cleanly", () => {
  const cleaned = cleanTextForSpeech("Hello **SARA**! Check [this](https://example.com) `code` ```js\n1+1\n```");
  assert.equal(cleaned, "Hello SARA ! Check this code");
});

test("fetchVoices sorts personal/cloned voices before premade voices", async () => {
  let calledUrl = "";
  let calledKey = "";
  const mockFetch = async (url, init) => {
    calledUrl = url;
    calledKey = init.headers["xi-api-key"];
    return {
      ok: true,
      status: 200,
      json: async () => ({
        voices: [
          { voice_id: "premade_001", name: "Rachel", category: "premade" },
          { voice_id: "cloned_999", name: "My Personal Voice", category: "cloned" },
        ],
      }),
    };
  };

  const voices = await fetchVoices("sk_test_12345678", mockFetch);
  assert.equal(calledUrl, "https://api.elevenlabs.io/v1/voices");
  assert.equal(calledKey, "sk_test_12345678");
  assert.equal(voices[0].id, "cloned_999");
  assert.equal(voices[0].category, "cloned");
  assert.equal(voices[1].id, "premade_001");
});

test("synthesizeSpeech calls ElevenLabs TTS endpoint and returns data URL", async () => {
  let reqUrl = "";
  let reqBody = null;
  const fakeMp3 = Uint8Array.from([0x49, 0x44, 0x33, 0x03]);
  const mockFetch = async (url, init) => {
    reqUrl = url;
    reqBody = JSON.parse(init.body);
    return {
      ok: true,
      status: 200,
      arrayBuffer: async () => fakeMp3.buffer,
    };
  };

  const dataUrl = await synthesizeSpeech(
    {
      apiKey: "sk_test_12345678",
      voiceId: "MyVoice12345",
      text: "Namaste! Main SARA hoon.",
    },
    mockFetch,
  );
  assert.equal(
    reqUrl,
    "https://api.elevenlabs.io/v1/text-to-speech/MyVoice12345/stream?optimize_streaming_latency=4&output_format=mp3_22050_32",
  );
  assert.equal(reqBody.model_id, DEFAULT_MODEL);
  assert.equal(reqBody.text, "Namaste! Main SARA hoon.");
  assert.ok(dataUrl.startsWith("data:audio/mpeg;base64,"));
});

test("synthesizeSpeech rejects invalid key or voice ID", async () => {
  await assert.rejects(
    () => synthesizeSpeech({ apiKey: "short", voiceId: "MyVoice12345", text: "Hi" }),
    /valid ElevenLabs API key/i,
  );
  await assert.rejects(
    () => synthesizeSpeech({ apiKey: "sk_test_12345678", voiceId: "bad", text: "Hi" }),
    /valid ElevenLabs Voice ID/i,
  );
});
