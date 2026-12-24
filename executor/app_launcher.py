"""SARA v2.5 Universal Windows App Launcher: Get-StartApps, Registry, Start Menu, PATH, UWP/MSIX, Hindi/Hinglish."""
from __future__ import annotations

import difflib
import json
import os
import shutil
import subprocess
import sys
import time
import webbrowser
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable


@dataclass(frozen=True)
class AppEntry:
    name: str
    target: str
    kind: str  # exe | uwp | url | shortcut | start_app
    aliases: tuple[str, ...] = ()


@dataclass(frozen=True)
class LaunchResult:
    ok: bool
    app_name: str
    target: str
    kind: str
    message: str
    window_verified: bool = False
    ambiguous_candidates: list[str] | None = None


KNOWN_APPS: list[AppEntry] = [
    AppEntry("Google Chrome", "chrome.exe", "exe", ("chrome", "google chrome", "browser", "क्रोम", "गूगल क्रोम")),
    AppEntry("Microsoft Edge", "msedge.exe", "exe", ("edge", "msedge", "एज")),
    AppEntry("Firefox", "firefox.exe", "exe", ("firefox", "mozilla", "फायरफॉक्स")),
    AppEntry("Notepad", "notepad.exe", "exe", ("notepad", "नोटपैड")),
    AppEntry("Calculator", "calc.exe", "exe", ("calc", "calculator", "कैलकुलेटर")),
    AppEntry("MS Paint", "mspaint.exe", "exe", ("paint", "mspaint", "पेंट")),
    AppEntry("File Explorer", "explorer.exe", "exe", ("explorer", "file explorer", "files", "फ़ाइल एक्सप्लोरर", "फाइल एक्सप्लोरर")),
    AppEntry("Windows Settings", "ms-settings:", "uwp", ("settings", "windows settings", "सेटिंग्स")),
    AppEntry("Camera", "microsoft.windows.camera:", "uwp", ("camera", "कैमरा")),
    AppEntry("Photos", "ms-photos:", "uwp", ("photos", "gallery", "फोटोज़", "फोटो")),
    AppEntry("VS Code", "code", "exe", ("vscode", "vs code", "visual studio code", "code")),
    AppEntry("WhatsApp", "shell:AppsFolder\\5319275A.WhatsAppDesktop_cv1g1gvanyjgm!App", "uwp", ("whatsapp", "व्हाट्सएप")),
    AppEntry("Spotify", "spotify.exe", "exe", ("spotify", "स्पॉटिफाई")),
    AppEntry("CapCut", "CapCut.exe", "exe", ("capcut", "कॅपकट", "कैपकट")),
    AppEntry("Adobe Photoshop", "Photoshop.exe", "exe", ("photoshop", "फोटोशॉप")),
    AppEntry("Adobe Premiere Pro", "Adobe Premiere Pro.exe", "exe", ("premiere", "premiere pro", "प्रीमियर")),
    AppEntry("DaVinci Resolve", "Resolve.exe", "exe", ("resolve", "davinci", "davinci resolve")),
    AppEntry("YouTube Music", "https://music.youtube.com", "url", ("youtube music", "yt music")),
    AppEntry("Google", "https://www.google.com", "url", ("google", "गूगल")),
    AppEntry("YouTube", "https://www.youtube.com", "url", ("youtube", "यूट्यूब")),
    AppEntry("Canva", "https://www.canva.com", "url", ("canva", "कैनवा")),
    AppEntry("Windows Terminal", "wt.exe", "exe", ("terminal", "windows terminal", "wt", "टर्मिनल")),
    AppEntry("Task Manager", "taskmgr.exe", "exe", ("task manager", "taskmgr", "टास्क मैनेजर")),
    AppEntry("Control Panel", "control.exe", "exe", ("control panel", "कंट्रोल पैनल")),
]


def parse_start_apps_json(raw_json: str) -> list[AppEntry]:
    """Parse PowerShell `Get-StartApps | ConvertTo-Json -Compress` output into AppEntry records."""
    if not raw_json or not raw_json.strip():
        return []
    data = json.loads(raw_json)
    if isinstance(data, dict):
        data = [data]
    out: list[AppEntry] = []
    for item in data:
        if not isinstance(item, dict):
            continue
        name = str(item.get("Name") or item.get("name") or "").strip()
        app_id = str(item.get("AppID") or item.get("app_id") or "").strip()
        if not name or not app_id:
            continue
        extra = tuple(a for k in KNOWN_APPS if k.name.lower() in name.lower() or name.lower() in k.name.lower() for a in k.aliases)
        out.append(AppEntry(name=name, target=f"shell:AppsFolder\\{app_id}", kind="start_app", aliases=tuple(dict.fromkeys((name.lower(), *extra)))))
    return out


class AppLauncher:
    """Indexes StartApps (PowerShell), Registry App Paths & Uninstall keys, Start Menu .lnk, PATH, and URLs."""

    def __init__(
        self,
        dry_run: bool = False,
        cache_path: Path | None = None,
        start_apps_provider: Callable[[], str] | None = None,
        window_verifier: Callable[[str], bool] | None = None,
    ) -> None:
        self.dry_run = dry_run
        local_app = os.environ.get("LOCALAPPDATA", "")
        self.cache_path = cache_path or (Path(local_app) / "SARA" / "app_index.json" if local_app else Path.home() / ".sara" / "app_index.json")
        self._start_apps_provider = start_apps_provider
        self._window_verifier = window_verifier
        self._index: list[AppEntry] = list(KNOWN_APPS)
        self.refresh_index(force=False)

    def _query_windows_start_apps(self) -> list[AppEntry]:
        if self._start_apps_provider is not None:
            return parse_start_apps_json(self._start_apps_provider())
        if sys.platform != "win32":
            return []
        try:
            res = subprocess.run(
                ["powershell", "-NoProfile", "-Command", "Get-StartApps | ConvertTo-Json -Compress"],
                capture_output=True,
                text=True,
                timeout=12.0,
                check=False,
            )
            if res.returncode == 0 and res.stdout.strip():
                return parse_start_apps_json(res.stdout)
        except Exception:
            pass
        return []

    def _scan_windows_registry(self) -> list[AppEntry]:
        if sys.platform != "win32":
            return []
        entries: list[AppEntry] = []
        try:
            import winreg  # type: ignore
            # 1. Registry App Paths
            for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
                try:
                    with winreg.OpenKey(hive, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths") as key:
                        i = 0
                        while True:
                            try:
                                sub = winreg.EnumKey(key, i)
                                i += 1
                                with winreg.OpenKey(key, sub) as sk:
                                    exe_path, _ = winreg.QueryValueEx(sk, None)
                                    if exe_path and Path(str(exe_path).strip('"')).exists():
                                        stem = Path(sub).stem
                                        entries.append(AppEntry(stem, str(exe_path).strip('"'), "exe", (stem.lower(), sub.lower())))
                            except OSError:
                                break
                except OSError:
                    continue
            # 2. Registry Uninstall keys for heavy desktop software
            uninstall_paths = [
                (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
                (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
                (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
            ]
            for hive, reg_path in uninstall_paths:
                try:
                    with winreg.OpenKey(hive, reg_path) as key:
                        i = 0
                        while True:
                            try:
                                sub = winreg.EnumKey(key, i)
                                i += 1
                                with winreg.OpenKey(key, sub) as sk:
                                    name, _ = winreg.QueryValueEx(sk, "DisplayName")
                                    icon, _ = winreg.QueryValueEx(sk, "DisplayIcon")
                                    exe = str(icon).split(",")[0].strip().strip('"')
                                    if name and exe.lower().endswith(".exe") and Path(exe).exists():
                                        entries.append(AppEntry(str(name).strip(), exe, "exe", (str(name).strip().lower(),)))
                            except OSError:
                                continue
                except OSError:
                    continue
        except Exception:
            pass
        return entries

    def _load_cache(self) -> list[AppEntry] | None:
        try:
            if not self.cache_path.exists():
                return None
            age_s = time.time() - self.cache_path.stat().st_mtime
            if age_s > 86400:  # 24 hours TTL
                return None
            raw = json.loads(self.cache_path.read_text(encoding="utf-8"))
            return [
                AppEntry(r["name"], r["target"], r["kind"], tuple(r.get("aliases", ())))
                for r in raw
            ]
        except Exception:
            return None

    def _save_cache(self, dynamic_entries: list[AppEntry]) -> None:
        try:
            self.cache_path.parent.mkdir(parents=True, exist_ok=True)
            payload = [asdict(e) for e in dynamic_entries]
            self.cache_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass

    def refresh_index(self, force: bool = True) -> int:
        dynamic: list[AppEntry] = []
        cached = None if force else self._load_cache()
        if cached is not None and self._start_apps_provider is None:
            dynamic = cached
        else:
            dynamic.extend(self._query_windows_start_apps())
            dynamic.extend(self._scan_windows_registry())
            if sys.platform == "win32":
                start_dirs = [
                    Path(os.environ.get("APPDATA", "")) / "Microsoft/Windows/Start Menu/Programs",
                    Path(os.environ.get("PROGRAMDATA", "C:/ProgramData")) / "Microsoft/Windows/Start Menu/Programs",
                ]
                for d in start_dirs:
                    if d.exists():
                        for lnk in d.rglob("*.lnk"):
                            dynamic.append(AppEntry(lnk.stem, str(lnk), "shortcut", (lnk.stem.lower(),)))
            if dynamic:
                self._save_cache(dynamic)

        # Merge while preferring dynamic live Windows StartApps/Registry entries over generic placeholders
        merged: dict[str, AppEntry] = {}
        for e in KNOWN_APPS:
            merged[e.name.lower()] = e
        for e in dynamic:
            key = e.name.lower()
            if key in merged:
                merged[key] = AppEntry(e.name, e.target, e.kind, tuple(set(merged[key].aliases) | set(e.aliases)))
            else:
                merged[key] = e
        self._index = list(merged.values())
        return len(self._index)

    def resolve(self, query: str) -> tuple[AppEntry | None, list[AppEntry]]:
        """Rank matches: Exact name > Exact alias > Prefix > Token overlap > Fuzzy >= 0.78."""
        q = query.strip()
        if not q:
            return None, []
        if q.startswith(("http://", "https://")):
            return AppEntry(q, q, "url"), []

        ql = q.lower()
        # 1. Exact name
        for e in self._index:
            if ql == e.name.lower():
                return e, []
        # 2. Exact alias
        for e in self._index:
            if ql in e.aliases:
                return e, []
        # 3. Prefix match
        prefixes = [e for e in self._index if e.name.lower().startswith(ql) or any(a.startswith(ql) for a in e.aliases)]
        if len(prefixes) == 1:
            return prefixes[0], []
        if len(prefixes) > 1:
            return None, prefixes[:5]
        # 4. Token overlap
        q_tokens = set(ql.split())
        token_hits = [e for e in self._index if q_tokens and q_tokens.issubset(set(e.name.lower().split()))]
        if len(token_hits) == 1:
            return token_hits[0], []
        if len(token_hits) > 1:
            return None, token_hits[:5]
        # 5. Fuzzy similarity >= 0.78
        lookup: dict[str, AppEntry] = {}
        for e in self._index:
            lookup[e.name.lower()] = e
            for a in e.aliases:
                lookup[a] = e
        close = difflib.get_close_matches(ql, list(lookup.keys()), n=4, cutoff=0.78)
        unique = list({lookup[c].name: lookup[c] for c in close}.values())
        if len(unique) == 1:
            return unique[0], []
        if len(unique) > 1:
            return None, unique[:5]
        # 6. Exact PATH binary
        found_path = shutil.which(q)
        if found_path:
            return AppEntry(q, found_path, "exe"), []
        return None, []

    def _verify_window_foreground(self, app_name: str, timeout_s: float = 8.0) -> bool:
        if self._window_verifier is not None:
            return bool(self._window_verifier(app_name))
        if sys.platform != "win32":
            return False
        from executor.window_manager import WindowManager
        wm = WindowManager()
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            win = wm.find_window(app_name)
            if win is not None:
                wm.bring_to_foreground(win)
                return True
            time.sleep(0.35)
        return False

    def open_app(self, query: str) -> LaunchResult:
        entry, candidates = self.resolve(query)
        if candidates:
            return LaunchResult(
                ok=False,
                app_name=query,
                target="",
                kind="ambiguous",
                message=f"Multiple apps match '{query}': {', '.join(c.name for c in candidates)}. Please clarify.",
                ambiguous_candidates=[c.name for c in candidates],
            )
        if entry is None:
            return LaunchResult(False, query, "", "unknown", f"Could not safely resolve application '{query}'.")

        if self.dry_run:
            return LaunchResult(True, entry.name, entry.target, entry.kind, f"[dry-run] Would open {entry.name} ({entry.target})", window_verified=True)

        try:
            if entry.kind == "url":
                webbrowser.open(entry.target)
                return LaunchResult(True, entry.name, entry.target, "url", f"Opened {entry.name} in default browser", window_verified=True)
            if sys.platform == "win32":
                if entry.kind in ("start_app", "uwp") and entry.target.startswith("shell:AppsFolder\\"):
                    subprocess.Popen(["explorer.exe", entry.target], shell=False)
                elif entry.kind in ("uwp", "shortcut"):
                    os.startfile(entry.target)  # type: ignore[attr-defined]
                else:
                    subprocess.Popen([entry.target], shell=False)
                verified = self._verify_window_foreground(entry.name, timeout_s=8.0)
                return LaunchResult(True, entry.name, entry.target, entry.kind, f"Launched {entry.name}", window_verified=verified)
            return LaunchResult(False, entry.name, entry.target, entry.kind, f"Resolved {entry.name} ({entry.target}), but Windows app launch requires Windows.")
        except Exception as exc:
            return LaunchResult(False, entry.name, entry.target, entry.kind, f"Failed to launch {entry.name}: {exc}")


_DEFAULT_LAUNCHER = AppLauncher()


def open_app(query: str, dry_run: bool = False) -> LaunchResult:
    launcher = AppLauncher(dry_run=dry_run) if dry_run else _DEFAULT_LAUNCHER
    return launcher.open_app(query)
