const { Room, wave } = require("./speech");

// Waits for “Hey SARA”. The microphone is on, so this keeps as little as it
// can: the last moment of quiet, and the first two seconds after somebody
// starts to speak. Those are read on this computer. If they aren't the phrase,
// they're gone.
const rate = 16000;
// Mono PCM16 in blocks of 20 ms. The numbers below count blocks.
const size = 640;
const lead = 14;
const onset = 4;
// “Hey SARA” takes longer than this, with the moment before and after it.
const shortest = 36;
const longest = 120;
// The shortest pause is read at once, or the bar would open late.
const pause = 6;
// After this much quiet, the next sound is a new beginning. Somebody who only
// said “Hey” may still be taking a breath.
const breath = 15;
const ending = 40;
// The bar should be listening by then. Nothing waits for it any longer.
const patience = 1000;

// The same sound at another rate, for a service that wants more samples.
function resample(data, to) {
  if (to === rate) return data;
  const last = data.length / 2 - 1;
  const samples = Math.floor(((last + 1) * to) / rate);
  const result = Buffer.alloc(samples * 2);
  for (let i = 0; i < samples; i++) {
    const place = (i * rate) / to;
    const before = Math.floor(place);
    const a = data.readInt16LE(before * 2);
    const b = data.readInt16LE(Math.min(before + 1, last) * 2);
    result.writeInt16LE(Math.round(a + (b - a) * (place - before)), i * 2);
  }
  return result;
}
function blocks(data, length) {
  const list = [];
  for (let i = 0; i + length <= data.length; i += length)
    list.push(data.subarray(i, i + length));
  return list;
}

class Wake {
  // `read` gives the words after “Hey SARA”, or undefined if somebody said
  // something else. `heard` opens the bar.
  constructor({ read, heard }) {
    Object.assign(this, { read, heard });
    // How loud it is around here stays the same between two requests.
    this.room = new Room();
    this.stop();
  }
  // Another program can use the microphone now, or the bar does.
  stop() {
    this.reading?.controller.abort();
    this.reading = this.woken = null;
    this.parts = [];
    this.rest();
  }
  // Wait for somebody to start speaking.
  rest() {
    this.active = this.over = this.long = false;
    this.loud = this.quiet = this.sound = 0;
    this.parts = this.parts.slice(-lead);
  }
  push(bytes) {
    const data = Buffer.from(bytes);
    if (data.length !== size) return;
    if (this.woken) return this.keep(data);
    const loud = this.room.loud(data, !this.active);
    if (this.reading) {
      this.reading.parts.push(data);
      if (loud) this.reading.later++;
    }
    this.parts.push(data);
    this.loud = loud ? this.loud + 1 : 0;
    if (!this.active) {
      this.parts = this.parts.slice(-lead);
      if (this.loud < onset) return;
      this.active = true;
      this.sound = onset;
      return;
    }
    if (loud) this.sound++;
    this.quiet = loud ? 0 : this.quiet + 1;
    if (this.quiet >= (this.over || this.sound > 30 ? breath : ending))
      return this.rest();
    // The phrase comes first. What follows is none of our business.
    if (this.over) {
      this.parts = this.parts.slice(-lead);
      return;
    }
    if (this.reading) return;
    const long = this.parts.length >= longest;
    if (long || (this.quiet === pause && this.parts.length >= shortest))
      this.check(long);
  }
  async check(long) {
    this.over = long;
    const controller = new AbortController();
    const parts = this.parts.slice();
    const reading = (this.reading = { controller, parts, later: 0 });
    const audio = wave(Buffer.concat(parts.slice(0, longest)), rate);
    const words = await this.read(audio, controller.signal).catch(() => {});
    if (this.reading !== reading) return;
    this.reading = null;
    if (words === undefined) return;
    // Hold on to all of it until the bar listens. “Open Chrome” in the same
    // breath is the request.
    const more = !!words || reading.later >= onset;
    this.woken = { parts, more, quiet: this.quiet };
    this.rest();
    this.heard();
  }
  keep(data, room = this.room) {
    const { woken } = this;
    const loud = room.loud(data);
    woken.parts.push(data);
    this.loud = loud ? this.loud + 1 : 0;
    woken.quiet = loud ? 0 : woken.quiet + 1;
    if (this.loud >= onset) woken.more = true;
    if (woken.parts.length > patience) this.stop();
  }
  // The bar listens now, and `bytes` is what it hears. Returns what it should
  // hear instead: everything since “Hey SARA” if there's more than that, or
  // nothing until that's clear.
  follow(bytes, to) {
    const { woken } = this;
    if (!woken) return [bytes];
    if (!woken.to) {
      woken.to = to;
      const sound = resample(Buffer.concat(woken.parts), to);
      woken.parts = blocks(sound, to / 25);
    }
    this.keep(Buffer.from(bytes));
    if (!this.woken) return [bytes];
    if (woken.more) {
      this.stop();
      return woken.parts;
    }
    if (woken.quiet >= ending) this.stop();
    return [];
  }
}
class Listener {
  constructor(timeoutMs = 30000) {
    this.timeoutMs = timeoutMs;
    this.awakeUntil = 0;
  }
  _normalize(text) {
    return String(text || "")
      .toLowerCase()
      .replace(/[.,!?।]+/g, " ")
      .replace(/\s+/g, " ")
      .trim();
  }
  _toSafeShortcut(cmd) {
    const c = this._normalize(cmd)
      .replace(/\bkholo\b|\bopen karo\b/g, "")
      .trim();
    if (!c || /\b(don'?t|do not|mat|nahi|never)\b/.test(c)) return undefined;
    if (/^(?:what can you do|help|madad)$/.test(c)) return "help";
    if (/^(?:go to sleep|sleep|so jao)$/.test(c)) return "sleep";
    if (/^(?:stop|cancel|ruko|band karo)$/.test(c)) return "stop";
    const safe = {
      notepad: "open notepad",
      "open notepad": "open notepad",
      calculator: "open calculator",
      calc: "open calculator",
      "open calculator": "open calculator",
      chrome: "open chrome",
      "google chrome": "open chrome",
      "open chrome": "open chrome",
      "scroll down": "scroll down",
      "scroll up": "scroll up",
    };
    return safe[c];
  }
  hear(text, now = Date.now(), liveOnly = false) {
    const norm = this._normalize(text);
    if (!norm) return undefined;
    if (/^(?:stop|cancel|ruko)$/.test(norm)) {
      this.awakeUntil = 0;
      return "stop";
    }
    const wakeMatch = norm.match(/^(?:hey|hi|hello|ok|okay)\s+(?:sara|sarah)(?:\s+(.*))?$/i);
    if (wakeMatch) {
      const rest = (wakeMatch[1] || "").trim();
      if (!rest) {
        if (!liveOnly) this.awakeUntil = now + this.timeoutMs;
        return "wake";
      }
      if (/\b(don'?t|do not|mat|nahi)\b/.test(rest)) return undefined;
      const mapped = this._toSafeShortcut(rest);
      if (mapped && !liveOnly) this.awakeUntil = now + this.timeoutMs;
      return mapped;
    }
    if (liveOnly || now > this.awakeUntil) return undefined;
    const mapped = this._toSafeShortcut(norm);
    if (mapped === "sleep") {
      this.awakeUntil = 0;
      return "sleep";
    }
    if (mapped) this.awakeUntil = now + this.timeoutMs;
    return mapped;
  }
  doubt(text) {
    const norm = this._normalize(text);
    if (/^(?:stop|cancel|ruko)$/.test(norm)) return "stop";
    return norm || undefined;
  }
}
module.exports = { Wake, Listener };
