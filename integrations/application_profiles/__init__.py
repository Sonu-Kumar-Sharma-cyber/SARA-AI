"""Testable application-specific profiles for browsers, productivity, creative, and system apps."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class ApplicationProfile:
    key: str
    name: str
    category: str  # browser | productivity | creative | system
    executables: tuple[str, ...]
    shortcuts: dict[str, list[str]] = field(default_factory=dict)
    supported_actions: tuple[str, ...] = ()
    unsupported_notes: str = ""
    recovery_strategy: str = "foreground_sendinput"


APPLICATION_PROFILES: dict[str, ApplicationProfile] = {
    # Browsers
    "chrome": ApplicationProfile("chrome", "Google Chrome", "browser", ("chrome.exe",), {"new_tab": ["CTRL", "T"], "close_tab": ["CTRL", "W"], "address_bar": ["CTRL", "L"], "next_tab": ["CTRL", "TAB"]}, ("open_url", "search", "switch_tab", "close_tab", "scroll", "download")),
    "edge": ApplicationProfile("edge", "Microsoft Edge", "browser", ("msedge.exe",), {"new_tab": ["CTRL", "T"], "close_tab": ["CTRL", "W"], "address_bar": ["CTRL", "L"]}, ("open_url", "search", "switch_tab", "close_tab", "scroll")),
    "firefox": ApplicationProfile("firefox", "Mozilla Firefox", "browser", ("firefox.exe",), {"new_tab": ["CTRL", "T"], "close_tab": ["CTRL", "W"], "address_bar": ["CTRL", "L"]}, ("open_url", "search", "switch_tab", "close_tab", "scroll")),
    # Productivity
    "word": ApplicationProfile("word", "Microsoft Word", "productivity", ("winword.exe",), {"save": ["CTRL", "S"], "bold": ["CTRL", "B"], "find": ["CTRL", "F"]}, ("type", "save", "format", "export_pdf")),
    "excel": ApplicationProfile("excel", "Microsoft Excel", "productivity", ("excel.exe",), {"save": ["CTRL", "S"], "find": ["CTRL", "F"]}, ("navigate_cells", "save", "formula_entry")),
    "powerpoint": ApplicationProfile("powerpoint", "Microsoft PowerPoint", "productivity", ("powerpnt.exe",), {"save": ["CTRL", "S"], "new_slide": ["CTRL", "M"]}, ("new_slide", "save", "present")),
    "pdf_reader": ApplicationProfile("pdf_reader", "PDF Reader", "productivity", ("acrobat.exe", "msedge.exe"), {"find": ["CTRL", "F"], "zoom_in": ["CTRL", "="]}, ("scroll", "search", "zoom")),
    "notepad": ApplicationProfile("notepad", "Notepad", "productivity", ("notepad.exe",), {"save": ["CTRL", "S"], "new": ["CTRL", "N"]}, ("type", "save", "find")),
    "vscode": ApplicationProfile("vscode", "Visual Studio Code", "productivity", ("code.exe",), {"command_palette": ["CTRL", "SHIFT", "P"], "save": ["CTRL", "S"], "terminal": ["CTRL", "`"]}, ("open_file", "command_palette", "terminal", "save")),
    # Creative
    "paint": ApplicationProfile("paint", "MS Paint", "creative", ("mspaint.exe",), {"save": ["CTRL", "S"], "undo": ["CTRL", "Z"]}, ("draw_path", "draw_shape", "save", "undo")),
    "photoshop": ApplicationProfile("photoshop", "Adobe Photoshop", "creative", ("photoshop.exe",), {"brush": ["B"], "save": ["CTRL", "S"], "undo": ["CTRL", "Z"]}, ("draw_path", "draw_shape", "shortcuts", "export"), "Complex layer masks require Photoshop scripting or visual grounding."),
    "gimp": ApplicationProfile("gimp", "GIMP", "creative", ("gimp-2.10.exe", "gimp.exe"), {"brush": ["P"], "export": ["CTRL", "SHIFT", "E"], "undo": ["CTRL", "Z"]}, ("draw_path", "draw_shape", "export")),
    "krita": ApplicationProfile("krita", "Krita", "creative", ("krita.exe",), {"brush": ["B"], "save": ["CTRL", "S"], "undo": ["CTRL", "Z"]}, ("draw_path", "draw_shape", "save")),
    "canva": ApplicationProfile("canva", "Canva", "creative", ("canva.exe",), {"undo": ["CTRL", "Z"], "text": ["T"]}, ("draw_path", "shortcuts", "browser_edit"), "Web/Electron canvas relies on visual grounding for element placement."),
    "capcut": ApplicationProfile("capcut", "CapCut", "creative", ("capcut.exe",), {"split": ["CTRL", "B"], "export": ["CTRL", "E"], "undo": ["CTRL", "Z"]}, ("split_clip", "export", "play_pause"), "Prefer SARA FFmpeg VideoEngine for deterministic batch cuts/exports."),
    "premiere": ApplicationProfile("premiere", "Adobe Premiere Pro", "creative", ("adobe premiere pro.exe",), {"razor": ["C"], "select": ["V"], "export": ["CTRL", "M"], "save": ["CTRL", "S"]}, ("timeline_cut", "export", "save"), "Custom keymap layouts may override default shortcuts."),
    "resolve": ApplicationProfile("resolve", "DaVinci Resolve", "creative", ("resolve.exe",), {"blade": ["B"], "select": ["A"], "save": ["CTRL", "S"]}, ("timeline_cut", "save", "play_pause"), "Node-graph grading requires visual grounding or Resolve Python API."),
    # System
    "settings": ApplicationProfile("settings", "Windows Settings", "system", ("systemsettings.exe",), {"search": ["CTRL", "E"]}, ("open_uri", "search", "uia_toggle")),
    "explorer": ApplicationProfile("explorer", "File Explorer", "system", ("explorer.exe",), {"address_bar": ["ALT", "D"], "new_folder": ["CTRL", "SHIFT", "N"]}, ("navigate", "new_folder", "search")),
    "calculator": ApplicationProfile("calculator", "Calculator", "system", ("calculatorapp.exe", "calc.exe"), {"clear": ["ESC"]}, ("type_expression", "uia_buttons")),
    "camera": ApplicationProfile("camera", "Windows Camera", "system", ("windowscamera.exe",), {"shutter": ["SPACE"]}, ("open", "capture")),
    "task_manager": ApplicationProfile("task_manager", "Task Manager", "system", ("taskmgr.exe",), {}, ("view_processes",), "Often runs elevated; SARA will never bypass UAC."),
    "terminal": ApplicationProfile("terminal", "Windows Terminal", "system", ("windowsterminal.exe", "wt.exe"), {"new_tab": ["CTRL", "SHIFT", "T"]}, ("run_command", "new_tab")),
    "control_panel": ApplicationProfile("control_panel", "Control Panel", "system", ("control.exe",), {}, ("open", "search")),
}


def get_profile(name: str) -> ApplicationProfile | None:
    key = name.strip().lower().replace(" ", "_")
    if key in APPLICATION_PROFILES:
        return APPLICATION_PROFILES[key]
    for prof in APPLICATION_PROFILES.values():
        if key in prof.name.lower() or any(key in exe for exe in prof.executables):
            return prof
    return None
