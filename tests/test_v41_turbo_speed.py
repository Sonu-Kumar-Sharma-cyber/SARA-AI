"""SARA v4.1 Turbo Speed & Latency Verification Suite."""
from __future__ import annotations

import json
import subprocess
import sys
import time
import unittest
from pathlib import Path


class TestV41TurboSpeed(unittest.TestCase):
    def test_sara_turbo_sub_5ms_instant_execution_and_hindi_support(self) -> None:
        repo_root = Path(__file__).resolve().parents[1]
        node_bench = r"""
const { SaraTurboEngine } = require('./app/sara-turbo.js');
const turbo = new SaraTurboEngine({ dryRun: true });
const cases = [
  'open chrome',
  'क्रोम खोलो',
  'youtube par lofi bajao',
  'open downloads',
  'volume up',
  'awaz kam karo',
  'system info',
  'open capcut',
  'whatsapp kholo',
  'google search weather jaipur',
];
const times = [];
for (const cmd of cases) {
  const t0 = performance.now();
  const res = turbo.execute(cmd);
  const dt = performance.now() - t0;
  if (!res.handled || !res.ok) throw new Error('Failed turbo for: ' + cmd);
  times.push(dt);
}
// Compound / AI commands must NOT be hijacked by turbo
const aiCheck = turbo.execute('Research AI APIs and compare their prices then generate PDF');
if (aiCheck.handled) throw new Error('Turbo wrongly hijacked compound AI prompt');
times.sort((a, b) => a - b);
const median = times[Math.floor(times.length / 2)];
console.log(JSON.stringify({ ok: true, count: cases.length, medianMs: +median.toFixed(3), maxMs: +times[times.length - 1].toFixed(3) }));
"""
        proc = subprocess.run(["node", "-e", node_bench], cwd=str(repo_root), capture_output=True, text=True, timeout=15)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout.strip())
        self.assertTrue(data["ok"])
        self.assertLess(data["medianMs"], 5.0, f"Turbo median latency too high: {data}")

    def test_lazy_python_agent_cold_boot_without_cv2_import(self) -> None:
        """Verify SaraAgent boots without eagerly importing heavy OpenCV (cv2) or numpy."""
        repo_root = Path(__file__).resolve().parents[1]
        code = (
            "import sys, time; t0 = time.perf_counter(); "
            "from sara import SaraAgent; a = SaraAgent(dry_run=True); "
            "dt = (time.perf_counter() - t0) * 1000; "
            "print(f'{dt:.1f}|cv2={\"cv2\" in sys.modules}|ok={a is not None}')"
        )
        proc = subprocess.run([sys.executable, "-c", code], cwd=str(repo_root), capture_output=True, text=True, timeout=15)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = proc.stdout.strip()
        self.assertIn("cv2=False", out, f"cv2 was eagerly imported on boot: {out}")
        self.assertIn("ok=True", out)


if __name__ == "__main__":
    unittest.main()
