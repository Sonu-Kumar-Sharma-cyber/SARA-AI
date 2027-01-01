"""Live Windows UI Automation scanner, element structures, and Set-of-Mark numbered overlay."""
from __future__ import annotations

import sys
from dataclasses import dataclass
from typing import Callable, Sequence

from PIL import Image, ImageDraw

INTERACTIVE_CONTROL_TYPES = frozenset({
    "ButtonControl", "Button",
    "EditControl", "Edit",
    "MenuItemControl", "MenuItem",
    "TabItemControl", "TabItem",
    "ListItemControl", "ListItem",
    "CheckBoxControl", "CheckBox",
    "ComboBoxControl", "ComboBox",
    "HyperlinkControl", "Hyperlink",
})


@dataclass(frozen=True)
class UIElement:
    element_id: int
    name: str
    control_type: str
    left: int
    top: int
    width: int
    height: int
    source: str = "uia"  # uia | app_control | som | ocr | cv
    visible: bool = True
    enabled: bool = True
    confidence: float = 1.0

    @property
    def center(self) -> tuple[int, int]:
        return (self.left + self.width // 2, self.top + self.height // 2)

    @property
    def bounds_valid(self) -> bool:
        return self.width > 0 and self.height > 0 and self.visible


def format_element_table(elements: Sequence[UIElement], max_items: int = 80) -> str:
    """Compact LLM-ready element table: `#1 Button "Export" (100,200,80,30)`."""
    lines = []
    for el in elements[:max_items]:
        if not el.bounds_valid:
            continue
        safe_name = el.name.replace('"', "'").strip()[:60]
        lines.append(f'#{el.element_id} {el.control_type} "{safe_name}" ({el.left},{el.top},{el.width},{el.height})')
    return "\n".join(lines)


class WindowsUIAScanner:
    """Extracts live interactive UI elements from the foreground Windows application."""

    def __init__(self, provider: Callable[[], list[UIElement]] | None = None, exclude_titles: tuple[str, ...] = ("SARA", "SARA HUD")) -> None:
        self._provider = provider
        self.exclude_titles = tuple(t.lower() for t in exclude_titles)

    def scan_foreground(self, max_depth: int = 6, max_elements: int = 80) -> list[UIElement]:
        if self._provider is not None:
            return [e for e in self._provider() if e.bounds_valid and e.enabled][:max_elements]
        if sys.platform != "win32":
            return []
        try:
            import uiautomation as auto  # type: ignore
            win = auto.GetForegroundControl()
            if win is None:
                return []
            if any(ex in str(getattr(win, "Name", "")).lower() for ex in self.exclude_titles):
                return []
            found: list[UIElement] = []
            eid = 1

            def _walk(ctrl: object, depth: int) -> None:
                nonlocal eid
                if depth > max_depth or len(found) >= max_elements:
                    return
                ctype = str(getattr(ctrl, "ControlTypeName", ""))
                name = str(getattr(ctrl, "Name", "") or "").strip()
                enabled = bool(getattr(ctrl, "IsEnabled", True))
                offscreen = bool(getattr(ctrl, "IsOffscreen", False))
                rect = getattr(ctrl, "BoundingRectangle", None)
                if ctype in INTERACTIVE_CONTROL_TYPES and enabled and not offscreen and rect is not None:
                    w = int(rect.right - rect.left)
                    h = int(rect.bottom - rect.top)
                    if w > 2 and h > 2:
                        found.append(UIElement(
                            element_id=eid,
                            name=name or ctype.replace("Control", ""),
                            control_type=ctype.replace("Control", ""),
                            left=int(rect.left),
                            top=int(rect.top),
                            width=w,
                            height=h,
                            source="uia",
                            visible=True,
                            enabled=True,
                            confidence=0.98,
                        ))
                        eid += 1
                try:
                    for child in ctrl.GetChildren():  # type: ignore[attr-defined]
                        _walk(child, depth + 1)
                except Exception:
                    pass

            _walk(win, 0)
            return found
        except Exception:
            return []


class SetOfMarkOverlay:
    """Renders crisp numbered visual badges onto a downscaled screenshot for Set-of-Mark grounding."""

    @staticmethod
    def annotate(image: Image.Image, elements: Sequence[UIElement]) -> Image.Image:
        out = image.copy().convert("RGB")
        draw = ImageDraw.Draw(out)
        for el in elements:
            if not el.bounds_valid:
                continue
            x1, y1 = el.left, el.top
            x2, y2 = el.left + el.width, el.top + el.height
            draw.rectangle([x1, y1, x2, y2], outline=(79, 140, 255), width=2)
            tag = str(el.element_id)
            bx2 = x1 + max(18, len(tag) * 9 + 6)
            by2 = y1 + 16
            draw.rectangle([x1, y1, bx2, by2], fill=(79, 140, 255))
            draw.text((x1 + 4, y1 + 2), tag, fill=(255, 255, 255))
        return out
