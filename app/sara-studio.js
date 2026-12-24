// SARA Creator Studio — Real FFmpeg & Windows Video Editor integration.
// Zero fake progress bars: parses live FFmpeg progress and runs with low-CPU thread limits
// so Windows stays responsive on Intel Core i3 5th Gen / 8 GB RAM.

const { spawn, execFile } = require("node:child_process");
const fs = require("node:fs");
const path = require("node:path");

function runCmd(cmd, args, timeoutMs = 8000) {
  return new Promise((resolve) => {
    execFile(cmd, args, { timeout: timeoutMs, windowsHide: true }, (err, stdout, stderr) => {
      resolve({ ok: !err, stdout: String(stdout || ""), stderr: String(stderr || ""), err });
    });
  });
}

function checkInstalledEditors(env = process.env) {
  const local = env.LOCALAPPDATA || "";
  const pf = env.ProgramFiles || "";
  const pf86 = env["ProgramFiles(x86)"] || "";
  const existsAny = (list) => list.some((p) => p && fs.existsSync(p));
  return {
    capcut: existsAny([
      path.join(local, "CapCut", "Apps", "CapCut.exe"),
      path.join(pf, "CapCut", "CapCut.exe"),
    ]),
    vsdc: existsAny([
      path.join(pf, "FlashIntegro", "VideoEditor", "VideoEditor.exe"),
      path.join(pf86, "FlashIntegro", "VideoEditor", "VideoEditor.exe"),
    ]),
    canva: existsAny([
      path.join(local, "Programs", "Canva", "Canva.exe"),
      path.join(pf, "Canva", "Canva.exe"),
    ]),
  };
}

class SaraStudio {
  constructor() {
    this.activeProcess = null;
    this.activeJob = null;
  }

  async detectTools() {
    const [ff, fp] = await Promise.all([
      runCmd("ffmpeg", ["-version"], 5000),
      runCmd("ffprobe", ["-version"], 5000),
    ]);
    const editors = checkInstalledEditors();
    return {
      ffmpeg: ff.ok,
      ffmpegVersion: ff.ok ? (ff.stdout.split(/\r?\n/)[0] || "ffmpeg") : "",
      ffprobe: fp.ok,
      editors,
      installHint: ff.ok
        ? ""
        : "Install FFmpeg on Windows: open CMD and run `winget install Gyan.FFmpeg`, then restart SARA.",
    };
  }

  async analyze(filePath) {
    if (!filePath || !fs.existsSync(filePath)) {
      throw Error("Select a valid video or audio file first.");
    }
    const res = await runCmd(
      "ffprobe",
      ["-v", "quiet", "-print_format", "json", "-show_format", "-show_streams", filePath],
      15000,
    );
    if (!res.ok) {
      throw Error("FFprobe is not installed or could not read this file. Install FFmpeg (`winget install Gyan.FFmpeg`).");
    }
    const data = JSON.parse(res.stdout || "{}");
    const vStream = (data.streams || []).find((s) => s.codec_type === "video");
    const aStream = (data.streams || []).find((s) => s.codec_type === "audio");
    const durationSec = Number(data?.format?.duration || 0);
    const sizeMB = Number(data?.format?.size || 0) / (1024 * 1024);
    return {
      file: path.basename(filePath),
      filePath,
      durationSec: Number(durationSec.toFixed(2)),
      sizeMB: Number(sizeMB.toFixed(2)),
      width: vStream?.width || 0,
      height: vStream?.height || 0,
      fps: vStream?.r_frame_rate || "",
      videoCodec: vStream?.codec_name || "none",
      audioCodec: aStream?.codec_name || "none",
    };
  }

  _runFfmpeg(args, { durationSec = 0, onProgress = null, label = "Processing" } = {}) {
    if (this.activeProcess) {
      throw Error("Another Video Studio render is already running. Wait or cancel it first.");
    }
    return new Promise((resolve, reject) => {
      const started = Date.now();
      const child = spawn("ffmpeg", ["-y", "-threads", "2", ...args], {
        windowsHide: true,
        stdio: ["ignore", "pipe", "pipe"],
      });
      this.activeProcess = child;
      this.activeJob = { label, started, progress: 0 };
      let stderrTail = "";

      child.stderr.on("data", (buf) => {
        const chunk = buf.toString("utf8");
        stderrTail = (stderrTail + chunk).slice(-4000);
        const m = chunk.match(/time=(\d+):(\d+):(\d+(?:\.\d+)?)/);
        if (m && durationSec > 0) {
          const curSec = Number(m[1]) * 3600 + Number(m[2]) * 60 + Number(m[3]);
          const pct = Math.max(0, Math.min(99, Math.round((curSec / durationSec) * 100)));
          this.activeJob.progress = pct;
          onProgress?.({ progress: pct, curSec, durationSec, label });
        }
      });

      child.on("error", (err) => {
        this.activeProcess = null;
        this.activeJob = null;
        reject(
          Error(
            err.code === "ENOENT"
              ? "FFmpeg not found on this PC. Run `winget install Gyan.FFmpeg` in CMD."
              : err.message,
          ),
        );
      });

      child.on("close", (code) => {
        const elapsedMs = Date.now() - started;
        this.activeProcess = null;
        this.activeJob = null;
        if (code === 0) {
          onProgress?.({ progress: 100, label });
          resolve({ ok: true, elapsedMs, stderrTail });
        } else {
          reject(Error(`FFmpeg exited with code ${code}.`));
        }
      });
    });
  }

  cancel() {
    if (this.activeProcess) {
      try {
        this.activeProcess.kill("SIGTERM");
      } catch {}
      this.activeProcess = null;
      this.activeJob = null;
      return true;
    }
    return false;
  }

  async extractAudio(filePath, outDir, onProgress) {
    const info = await this.analyze(filePath);
    const dir = outDir || path.dirname(filePath);
    const base = path.basename(filePath, path.extname(filePath));
    const outPath = path.join(dir, `${base}_sara_audio.mp3`);
    const res = await this._runFfmpeg(
      ["-i", filePath, "-vn", "-acodec", "libmp3lame", "-q:a", "3", outPath],
      { durationSec: info.durationSec, onProgress, label: "Extracting audio" },
    );
    return { ...res, outPath, info };
  }

  async detectSilence(filePath, onProgress) {
    const info = await this.analyze(filePath);
    const res = await this._runFfmpeg(
      ["-i", filePath, "-af", "silencedetect=noise=-30dB:d=0.6", "-f", "null", "-"],
      { durationSec: info.durationSec, onProgress, label: "Detecting silence" },
    );
    const silences = [];
    const re = /silence_end:\s*([\d.]+)\s*\|\s*silence_duration:\s*([\d.]+)/g;
    let m;
    while ((m = re.exec(res.stderrTail)) !== null) {
      silences.push({
        endSec: Number(m[1]),
        durationSec: Number(m[2]),
      });
    }
    return { ok: true, silences, count: silences.length, elapsedMs: res.elapsedMs, info };
  }

  async trim(filePath, startSec, endSec, outDir, onProgress) {
    const info = await this.analyze(filePath);
    const s = Math.max(0, Number(startSec) || 0);
    const e = Number(endSec) > s ? Number(endSec) : info.durationSec;
    const dir = outDir || path.dirname(filePath);
    const base = path.basename(filePath, path.extname(filePath));
    const ext = path.extname(filePath) || ".mp4";
    const outPath = path.join(dir, `${base}_trimmed_${Math.round(s)}-${Math.round(e)}${ext}`);
    const res = await this._runFfmpeg(
      ["-ss", String(s), "-to", String(e), "-i", filePath, "-c", "copy", outPath],
      { durationSec: Math.max(1, e - s), onProgress, label: "Trimming clip" },
    );
    return { ...res, outPath, info };
  }

  async exportPreset(filePath, preset = "youtube_1080p", outDir, onProgress) {
    const info = await this.analyze(filePath);
    const dir = outDir || path.dirname(filePath);
    const base = path.basename(filePath, path.extname(filePath));
    let vf = "scale=-2:1080";
    let suffix = "youtube_1080p";
    let crf = "22";
    if (preset === "shorts_9_16") {
      vf = "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920";
      suffix = "shorts_9x16";
      crf = "23";
    } else if (preset === "proxy_720p") {
      vf = "scale=-2:720";
      suffix = "proxy_720p";
      crf = "26";
    }
    const outPath = path.join(dir, `${base}_sara_${suffix}.mp4`);
    const res = await this._runFfmpeg(
      [
        "-i",
        filePath,
        "-vf",
        vf,
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        crf,
        "-c:a",
        "aac",
        "-b:a",
        "128k",
        "-movflags",
        "+faststart",
        outPath,
      ],
      { durationSec: info.durationSec, onProgress, label: `Exporting ${suffix}` },
    );
    return { ...res, outPath, preset, info };
  }
}

module.exports = { SaraStudio, checkInstalledEditors };
