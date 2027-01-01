"""SARA v8.0 Engineering Polish & Ecosystem:
1. Automated Performance Profiler & SARA_BENCHMARKS.md writer
2. Zero-Downtime Local Plugin SDK (`sara-plugin.json` schema + declarative permissions)
3. Self-Healing Diagnostics (`SelfHealingDoctor` with 1-click guided fixes)
4. Multi-Profile Manager (`study`, `coding`, `personal`, `guest` with hard guest lock)
"""
from __future__ import annotations

import json
import resource
import shutil
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sara.security.guardian_ledger import SARA_CAPABILITIES


class PerformanceProfiler:
    """Measures real process RSS and operation latency and writes SARA_BENCHMARKS.md."""

    @staticmethod
    def current_rss_mb() -> float:
        # On Linux ru_maxrss is in KiB
        rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return round(rss / 1024.0, 2)

    def benchmark_callable(self, name: str, fn: Any, iterations: int = 50) -> dict[str, Any]:
        t0 = time.perf_counter()
        for _ in range(max(1, iterations)):
            fn()
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return {
            "name": name,
            "iterations": iterations,
            "avg_ms": round(elapsed_ms / max(1, iterations), 3),
            "rss_mb": self.current_rss_mb(),
        }

    def write_benchmarks_md(self, out_path: str | Path, rows: list[dict[str, Any]]) -> Path:
        p = Path(out_path)
        lines = [
            "# SARA Measured Performance Benchmarks",
            "",
            "| Benchmark | Iterations | Avg Latency (ms) | Peak RSS (MB) |",
            "|---|---:|---:|---:|",
        ]
        for r in rows:
            lines.append(f"| {r['name']} | {r['iterations']} | {r['avg_ms']} | {r['rss_mb']} |")
        p.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return p


@dataclass(frozen=True)
class PluginManifest:
    plugin_id: str
    name: str
    version: str
    entry: str
    permissions: tuple[str, ...]


class LocalPluginLoader:
    """Declarative `sara-plugin.json` loader validating permissions against SARA_CAPABILITIES."""

    def load_directory(self, plugins_dir: str | Path) -> tuple[list[PluginManifest], list[str]]:
        loaded: list[PluginManifest] = []
        errors: list[str] = []
        root = Path(plugins_dir)
        if not root.exists():
            return loaded, errors
        for manifest_file in sorted(root.rglob("sara-plugin.json")):
            try:
                raw = json.loads(manifest_file.read_text(encoding="utf-8"))
                pid = str(raw["id"]).strip()
                name = str(raw["name"]).strip()
                ver = str(raw.get("version", "1.0.0")).strip()
                entry = str(raw["entry"]).strip()
                perms = tuple(str(p).strip() for p in raw.get("permissions", []))
                unknown = [p for p in perms if p not in SARA_CAPABILITIES]
                if unknown:
                    errors.append(f"{pid}: unknown permissions {unknown}")
                    continue
                if not (manifest_file.parent / entry).exists():
                    errors.append(f"{pid}: missing entry file '{entry}'")
                    continue
                loaded.append(PluginManifest(pid, name, ver, entry, perms))
            except Exception as exc:
                errors.append(f"{manifest_file.name}: {exc}")
        return loaded, errors


class SelfHealingDoctor:
    """Detects missing runtimes/tools and emits exact 1-click guided remediation commands."""

    def diagnose(self) -> dict[str, Any]:
        checks: list[dict[str, Any]] = []
        checks.append({
            "tool": "python",
            "ok": sys.version_info >= (3, 11),
            "detail": f"Python {sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
            "fix": "winget install Python.Python.3.11",
        })
        for tool, fix in (
            ("node", "winget install OpenJS.NodeJS.LTS"),
            ("git", "winget install Git.Git"),
            ("ffmpeg", "winget install Gyan.FFmpeg"),
        ):
            found = shutil.which(tool) is not None
            checks.append({
                "tool": tool,
                "ok": found,
                "detail": "Installed" if found else "Not found on PATH",
                "fix": "" if found else fix,
            })
        return {
            "all_ok": all(c["ok"] for c in checks),
            "checks": checks,
            "guided_fixes": [c["fix"] for c in checks if not c["ok"] and c["fix"]],
        }


class MultiProfileManager:
    """Switches between study, coding, personal, and guest profiles (hard-locking private data in guest)."""

    PROFILES: dict[str, dict[str, Any]] = {
        "study": {"memory_access": True, "vault_access": True, "files_access": True, "quiet_notifications": True},
        "coding": {"memory_access": True, "vault_access": True, "files_access": True, "quiet_notifications": False},
        "personal": {"memory_access": True, "vault_access": True, "files_access": True, "quiet_notifications": False},
        "guest": {"memory_access": False, "vault_access": False, "files_access": False, "quiet_notifications": True},
    }

    def __init__(self, initial: str = "personal") -> None:
        self.active_profile = initial if initial in self.PROFILES else "personal"

    def switch(self, profile: str) -> dict[str, Any]:
        p = (profile or "").strip().lower()
        if p not in self.PROFILES:
            raise ValueError(f"Unknown profile '{profile}'. Valid: {', '.join(self.PROFILES)}")
        self.active_profile = p
        return {"profile": p, **self.PROFILES[p]}

    def can_access(self, resource_name: str) -> bool:
        return bool(self.PROFILES[self.active_profile].get(f"{resource_name}_access", False))
