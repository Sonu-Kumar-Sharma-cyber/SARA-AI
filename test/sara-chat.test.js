const test = require("node:test");
const assert = require("node:assert/strict");
const { SaraChat, DEFAULT_CHAT_MODEL } = require("../app/sara-chat");

test("SaraChat sends multi-turn history to Gemini API and stores replies", async () => {
  const requests = [];
  const mockFetch = async (url, init) => {
    requests.push({ url, headers: init.headers, body: JSON.parse(init.body) });
    return {
      ok: true,
      status: 200,
      json: async () => ({
        candidates: [
          {
            content: {
              parts: [{ text: "Namaste! Main SARA hoon, bilkul theek hoon." }],
            },
          },
        ],
      }),
    };
  };

  const chat = new SaraChat({ persona: "Speak warmly in Hinglish." });
  const r1 = await chat.send("Hi SARA, kaise ho?", "AIzaTestKey12345", mockFetch);
  assert.equal(r1.model, DEFAULT_CHAT_MODEL);
  assert.equal(r1.reply, "Namaste! Main SARA hoon, bilkul theek hoon.");
  assert.equal(r1.historyLength, 2);
  assert.equal(requests[0].headers["x-goog-api-key"], "AIzaTestKey12345");
  assert.match(requests[0].body.systemInstruction.parts[0].text, /You are SARA/);

  await chat.send("Mera naam Rahul hai", "AIzaTestKey12345", mockFetch);
  assert.equal(requests[1].body.contents.length, 3);
  assert.equal(requests[1].body.contents[0].role, "user");
  assert.equal(requests[1].body.contents[1].role, "model");
  assert.equal(requests[1].body.contents[2].parts[0].text, "Mera naam Rahul hai");

  chat.clear();
  assert.equal(chat.history.length, 0);
});

test("SaraChat reports missing Gemini API key clearly", async () => {
  const chat = new SaraChat();
  await assert.rejects(
    () => chat.send("Hello", ""),
    /Add an API key \(Gemini/i,
  );
});
