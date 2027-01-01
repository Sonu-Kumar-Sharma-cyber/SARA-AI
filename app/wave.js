// Futuristic glowing magenta-to-cyan dual neon sine-wave visualizer for SARA's floating bar.
const hash = (n) => {
  const s = Math.sin(n * 127.1) * 43758.5453;
  return s - Math.floor(s);
};
const noise = (x) => {
  const i = Math.floor(x);
  const f = x - i;
  const u = f * f * (3 - 2 * f);
  return hash(i) * (1 - u) + hash(i + 1) * u;
};
function ridge(x, seed) {
  let value = 0;
  let size = 0.56;
  let rate = 1;
  for (let octave = 0; octave < 5; octave++) {
    value +=
      size * (1 - Math.abs(2 * noise(x * rate + seed + octave * 17) - 1));
    size *= 0.46;
    rate *= 2.05;
  }
  return value;
}

function drawWave(canvas, level, time) {
  const ratio = Math.min(2, devicePixelRatio) || 1;
  const { clientWidth: width, clientHeight: height } = canvas;
  if (!width) return;
  if (canvas.width !== Math.round(width * ratio)) {
    canvas.width = Math.round(width * ratio);
    canvas.height = Math.round(height * ratio);
  }
  const ctx = canvas.getContext("2d");
  ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
  ctx.clearRect(0, 0, width, height);

  const mid = height / 2;
  const amp = (height * 0.34) * (0.35 + level * 0.95);
  const t = time * 0.0042;

  const grad1 = ctx.createLinearGradient(0, 0, width, 0);
  grad1.addColorStop(0, "rgba(192, 132, 252, 0)");
  grad1.addColorStop(0.22, "#e879f9");
  grad1.addColorStop(0.55, "#38f2ff");
  grad1.addColorStop(0.82, "#60a5fa");
  grad1.addColorStop(1, "rgba(56, 242, 255, 0)");

  const grad2 = ctx.createLinearGradient(0, 0, width, 0);
  grad2.addColorStop(0, "rgba(168, 85, 247, 0)");
  grad2.addColorStop(0.28, "#a855f7");
  grad2.addColorStop(0.6, "#22d3ee");
  grad2.addColorStop(1, "rgba(34, 211, 238, 0)");

  // Soft glowing ribbon fill
  ctx.save();
  ctx.beginPath();
  for (let x = 0; x <= width; x += 2) {
    const nx = x / width;
    const env = Math.sin(Math.PI * nx) ** 1.4;
    const y = mid + Math.sin(nx * 10 - t) * amp * env;
    if (x === 0) ctx.moveTo(x, y);
    else ctx.lineTo(x, y);
  }
  for (let x = width; x >= 0; x -= 2) {
    const nx = x / width;
    const env = Math.sin(Math.PI * nx) ** 1.4;
    const y = mid - Math.sin(nx * 10 - t + 1.1) * amp * 0.85 * env;
    ctx.lineTo(x, y);
  }
  ctx.closePath();
  ctx.fillStyle = grad2;
  ctx.globalAlpha = 0.28;
  ctx.fill();
  ctx.restore();

  // Crisp glowing neon wave strokes
  const waves = [
    { freq: 10.5, speed: 1.0, phase: 0, scale: 1.0, stroke: grad1, lw: 2.2, blur: 10 },
    { freq: 8.5, speed: -0.82, phase: 1.4, scale: 0.78, stroke: grad2, lw: 1.8, blur: 8 },
    { freq: 13.0, speed: 1.35, phase: 2.6, scale: 0.52, stroke: "#e0f2fe", lw: 1.1, blur: 5 },
  ];
  for (const w of waves) {
    ctx.save();
    ctx.beginPath();
    for (let x = 0; x <= width; x += 2) {
      const nx = x / width;
      const env = Math.sin(Math.PI * nx) ** 1.3;
      const y =
        mid +
        Math.sin(nx * w.freq - t * w.speed + w.phase) * amp * w.scale * env;
      if (x === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    }
    ctx.strokeStyle = w.stroke;
    ctx.lineWidth = w.lw;
    ctx.shadowColor = "#38f2ff";
    ctx.shadowBlur = w.blur;
    ctx.stroke();
    ctx.restore();
  }
}

class Wave {
  constructor(canvas) {
    this.canvas = canvas;
    this.level = this.target = 0;
    this.still = matchMedia("(prefers-reduced-motion: reduce)");
  }
  set(level) {
    this.target = Math.max(0, Math.min(1, level));
  }
  start() {
    if (this.frame) return;
    const step = (time) => {
      this.level += (this.target - this.level) * 0.24;
      drawWave(this.canvas, this.level, this.still.matches ? 0 : time);
      this.frame = requestAnimationFrame(step);
    };
    this.frame = requestAnimationFrame(step);
  }
  stop() {
    cancelAnimationFrame(this.frame);
    this.frame = null;
    this.level = this.target = 0;
  }
}

function loudness(bytes) {
  const samples = new Int16Array(bytes.buffer ?? bytes);
  let power = 0;
  for (const sample of samples) power += sample * sample;
  const db = 10 * Math.log10(power / samples.length / 2 ** 30 + 1e-9);
  return Math.max(0, Math.min(1, (db + 52) / 36));
}
function measureAudio(bytes) {
  return { level: loudness(bytes) };
}
if (typeof module !== "undefined") module.exports = { loudness, ridge, measureAudio };
