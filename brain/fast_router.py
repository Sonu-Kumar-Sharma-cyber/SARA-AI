"""Zero-LLM deterministic local fast-path router (<100 ms, English + Hindi/Hinglish)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from executor.app_launcher import AppLauncher
from executor.command_parser import CommandRecord


@dataclass(frozen=True)
class FastRouteMatch:
    matched: bool
    commands: list[CommandRecord] = field(default_factory=list)
    needs_clarification: bool = False
    clarification_prompt: str = ""
    candidates: list[str] = field(default_factory=list)
    intent: str = ""


_PREFIX = re.compile(r"^(?:hey\s+sara|hi\s+sara|ok(?:ay)?\s+sara|sara|please)[,\s]+", re.I)
_MULTI_STEP = re.compile(r"\b(?:and|then|aur|phir|after|before|until)\b|[,;]", re.I)


class FastRouter:
    """Routes unambiguous local desktop commands directly to Windows APIs without calling an LLM."""

    def __init__(self, launcher: AppLauncher | None = None) -> None:
        self.launcher = launcher or AppLauncher(dry_run=True)

    def route(self, text: str) -> FastRouteMatch:
        cleaned = _PREFIX.sub("", text.strip()).strip().rstrip(".!?।")
        if not cleaned or _MULTI_STEP.search(cleaned):
            return FastRouteMatch(matched=False)

        low = cleaned.lower()

        # Direct deterministic local mappings
        exact_map: dict[str, tuple[str, list[CommandRecord]]] = {
            "scroll down": ("scroll_down", [CommandRecord("scroll", {"dx": 0, "dy": 360})]),
            "neeche scroll karo": ("scroll_down", [CommandRecord("scroll", {"dx": 0, "dy": 360})]),
            "scroll up": ("scroll_up", [CommandRecord("scroll", {"dx": 0, "dy": -360})]),
            "upar scroll karo": ("scroll_up", [CommandRecord("scroll", {"dx": 0, "dy": -360})]),
            "volume up": ("volume_up", [CommandRecord("press", {"key": "VOLUME_UP"})]),
            "volume badhao": ("volume_up", [CommandRecord("press", {"key": "VOLUME_UP"})]),
            "volume down": ("volume_down", [CommandRecord("press", {"key": "VOLUME_DOWN"})]),
            "volume kam karo": ("volume_down", [CommandRecord("press", {"key": "VOLUME_DOWN"})]),
            "mute": ("mute", [CommandRecord("press", {"key": "VOLUME_MUTE"})]),
            "unmute": ("mute", [CommandRecord("press", {"key": "VOLUME_MUTE"})]),
            "next tab": ("next_tab", [CommandRecord("hotkey", {"keys": ["CTRL", "TAB"]})]),
            "previous tab": ("prev_tab", [CommandRecord("hotkey", {"keys": ["CTRL", "SHIFT", "TAB"]})]),
            "close window": ("close_window", [CommandRecord("hotkey", {"keys": ["ALT", "F4"]})]),
            "minimize window": ("minimize_window", [CommandRecord("hotkey", {"keys": ["WIN", "DOWN"]})]),
            "maximize window": ("maximize_window", [CommandRecord("hotkey", {"keys": ["WIN", "UP"]})]),
            "take screenshot": ("screenshot", [CommandRecord("hotkey", {"keys": ["WIN", "SHIFT", "S"]})]),
            "screenshot lo": ("screenshot", [CommandRecord("hotkey", {"keys": ["WIN", "SHIFT", "S"]})]),
            "pause": ("media_pause", [CommandRecord("press", {"key": "MEDIA_PLAY_PAUSE"})]),
            "resume": ("media_resume", [CommandRecord("press", {"key": "MEDIA_PLAY_PAUSE"})]),
            "play": ("media_play", [CommandRecord("press", {"key": "MEDIA_PLAY_PAUSE"})]),
            "stop": ("media_stop", [CommandRecord("press", {"key": "MEDIA_STOP"})]),
            "lock computer": ("lock_computer", [CommandRecord("hotkey", {"keys": ["WIN", "L"]})]),
            "lock screen": ("lock_computer", [CommandRecord("hotkey", {"keys": ["WIN", "L"]})]),
        }

        if low in exact_map:
            intent, cmds = exact_map[low]
            return FastRouteMatch(matched=True, commands=cmds, intent=intent)

        # Open app pattern: "open <app>" or "<app> kholo"
        m_en = re.match(r"^(?:open|launch|start)\s+(.+)$", low)
        m_hi = re.match(r"^(.+?)\s+(?:kholo|khol do|open karo|chalao)$", low)
        target = (m_en.group(1) if m_en else m_hi.group(1) if m_hi else "").strip()
        if target:
            entry, candidates = self.launcher.resolve(target)
            if candidates:
                names = [c.name for c in candidates]
                return FastRouteMatch(
                    matched=True,
                    needs_clarification=True,
                    clarification_prompt=f"Multiple apps match '{target}': {', '.join(names)}. Which one should I open?",
                    candidates=names,
                    intent="open_ambiguous",
                )
            if entry is not None:
                return FastRouteMatch(
                    matched=True,
                    commands=[CommandRecord("open", {"app": entry.name})],
                    intent=f"open:{entry.name}",
                )

        return FastRouteMatch(matched=False)
