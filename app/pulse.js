const $ = (id) => document.getElementById(id);
// What the card says for each kind of event.
const looks = {
  voice: ["listen", "Listening"],
  heard: ["listen", "Heard"],
  missed: ["warn", "Didn’t catch that"],
  wake: ["listen", "Hey SARA"],
  step: ["work", "Working"],
  busy: ["work", "Working"],
  done: ["done", "Done"],
  reply: ["done", "SARA"],
  review: ["warn", "Needs you"],
  notice: ["warn", "SARA"],
  paused: ["warn", "Paused"],
  error: ["error", "Something went wrong"],
};
window.readPulse((event) => {
  const card = $("card");
  if (!event) return card.classList.remove("shown");
  const [tone, title] = looks[event.kind] || ["", "SARA"];
  card.className = tone;
  $("title").textContent = title;
  $("event").textContent = event.text || "";
  // Restart the entrance so a new event is noticed.
  void card.offsetWidth;
  card.classList.add("shown");
});

// A soft two-note chime, synthesized here so no file is needed: rising when
// SARA starts listening, falling when it stops. Quiet, short and rounded,
// like a smart speaker's acknowledgement.
let audio;
function chime(kind) {
  audio ??= new AudioContext();
  if (audio.state === "suspended") audio.resume();
  const start = audio.currentTime + 0.03;
  const notes = {
    on: [659.25, 987.77],
    off: [783.99, 523.25],
    complete: [523.25, 659.25],
    // One note each, so neither sounds like starting or stopping.
    mute: [392],
    unmute: [659.25],
  }[kind] || [659.25, 987.77];
  const out = audio.createGain();
  out.gain.value = 0.16;
  const soften = audio.createBiquadFilter();
  soften.type = "lowpass";
  soften.frequency.value = 3800;
  out.connect(soften).connect(audio.destination);
  notes.forEach((frequency, i) => {
    const at = start + i * 0.12;
    // A pure tone with faint overtones sounds like a soft bell, not a beep.
    for (const [overtone, level, ring] of [
      [1, 1, 0.9],
      [2, 0.16, 0.45],
      [3, 0.04, 0.25],
    ]) {
      const tone = audio.createOscillator();
      tone.type = "sine";
      tone.frequency.value = frequency * overtone;
      const env = audio.createGain();
      env.gain.setValueAtTime(0.0001, at);
      env.gain.exponentialRampToValueAtTime(level, at + 0.015);
      env.gain.exponentialRampToValueAtTime(0.0001, at + ring);
      tone.connect(env).connect(out);
      tone.start(at);
      tone.stop(at + ring + 0.05);
    }
  });
}
window.readChime(chime);

// Play ElevenLabs TTS audio cleanly in the background pulse window so it works
// across Windows, macOS, and Linux even when the main SARA window is minimized.
let voicePlayer = null;
window.readVoiceAudio?.((payload) => {
  if (voicePlayer) {
    try {
      voicePlayer.pause();
      voicePlayer.src = "";
    } catch {}
    voicePlayer = null;
  }
  if (!payload || payload.stop || !payload.dataUrl) return;
  const player = new Audio(payload.dataUrl);
  voicePlayer = player;
  player.onended = () => {
    if (voicePlayer === player) voicePlayer = null;
  };
  player.onerror = () => {
    if (voicePlayer === player) voicePlayer = null;
  };
  player.play().catch(() => {});
});
