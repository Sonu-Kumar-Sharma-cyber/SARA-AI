"""Smooth Catmull-Rom spline drawing and parametric shape engine with canvas protection."""
from __future__ import annotations

import math
import time
from dataclasses import dataclass
from typing import Sequence

from executor.cancellation import CancellationController
from executor.windows_input import WindowsInputBackend


@dataclass(frozen=True)
class CanvasBounds:
    left: int
    top: int
    right: int
    bottom: int
    app_name: str = "generic"
    brush_shortcut: str = "B"

    @property
    def width(self) -> int:
        return max(1, self.right - self.left)

    @property
    def height(self) -> int:
        return max(1, self.bottom - self.top)

    def clamp(self, x: float, y: float) -> tuple[int, int]:
        cx = min(max(int(round(x)), self.left), self.right - 1)
        cy = min(max(int(round(y)), self.top), self.bottom - 1)
        return cx, cy

    def contains(self, x: float, y: float) -> bool:
        return self.left <= x < self.right and self.top <= y < self.bottom


# Safe default canvas inset profiles (top/left/right/bottom toolbar margins in %)
CANVAS_PROFILES: dict[str, dict[str, object]] = {
    "ms_paint": {"app": "MS Paint", "top_margin": 0.16, "left_margin": 0.02, "right_margin": 0.02, "bottom_margin": 0.05, "brush_shortcut": "B"},
    "paint_net": {"app": "Paint.NET", "top_margin": 0.14, "left_margin": 0.06, "right_margin": 0.16, "bottom_margin": 0.05, "brush_shortcut": "B"},
    "photoshop": {"app": "Adobe Photoshop", "top_margin": 0.10, "left_margin": 0.05, "right_margin": 0.18, "bottom_margin": 0.04, "brush_shortcut": "B"},
    "krita": {"app": "Krita", "top_margin": 0.10, "left_margin": 0.05, "right_margin": 0.20, "bottom_margin": 0.04, "brush_shortcut": "B"},
    "gimp": {"app": "GIMP", "top_margin": 0.10, "left_margin": 0.08, "right_margin": 0.18, "bottom_margin": 0.05, "brush_shortcut": "P"},
    "canva": {"app": "Canva", "top_margin": 0.10, "left_margin": 0.18, "right_margin": 0.04, "bottom_margin": 0.08, "brush_shortcut": "D"},
    "figma": {"app": "Figma", "top_margin": 0.08, "left_margin": 0.15, "right_margin": 0.15, "bottom_margin": 0.04, "brush_shortcut": "P"},
    "excalidraw": {"app": "Excalidraw", "top_margin": 0.10, "left_margin": 0.03, "right_margin": 0.03, "bottom_margin": 0.08, "brush_shortcut": "7"},
}


def detect_canvas_bounds(app_key: str, win_left: int, win_top: int, win_w: int, win_h: int) -> CanvasBounds:
    prof = CANVAS_PROFILES.get(app_key.lower(), CANVAS_PROFILES["ms_paint"])
    left = win_left + int(win_w * float(prof["left_margin"]))
    top = win_top + int(win_h * float(prof["top_margin"]))
    right = win_left + win_w - int(win_w * float(prof["right_margin"]))
    bottom = win_top + win_h - int(win_h * float(prof["bottom_margin"]))
    return CanvasBounds(left=left, top=top, right=max(left + 10, right), bottom=max(top + 10, bottom), app_name=str(prof["app"]), brush_shortcut=str(prof["brush_shortcut"]))


def catmull_rom_spline(points: Sequence[tuple[float, float]], samples_per_segment: int = 8) -> list[tuple[float, float]]:
    """Interpolate smooth curves through control points using centripetal Catmull-Rom splines."""
    pts = [(float(p[0]), float(p[1])) for p in points]
    if len(pts) < 2:
        return pts
    if len(pts) == 2:
        x0, y0 = pts[0]
        x1, y1 = pts[1]
        return [
            (x0 + (x1 - x0) * i / samples_per_segment, y0 + (y1 - y0) * i / samples_per_segment)
            for i in range(samples_per_segment + 1)
        ]

    padded = [pts[0], *pts, pts[-1]]
    out: list[tuple[float, float]] = []
    for i in range(1, len(padded) - 2):
        p0, p1, p2, p3 = padded[i - 1], padded[i], padded[i + 1], padded[i + 2]
        for s in range(samples_per_segment):
            t = s / float(samples_per_segment)
            t2 = t * t
            t3 = t2 * t
            x = 0.5 * (
                (2 * p1[0])
                + (-p0[0] + p2[0]) * t
                + (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t2
                + (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t3
            )
            y = 0.5 * (
                (2 * p1[1])
                + (-p0[1] + p2[1]) * t
                + (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t2
                + (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t3
            )
            out.append((x, y))
    out.append(pts[-1])
    return out


def generate_shape_points(
    shape_name: str,
    center_x: float,
    center_y: float,
    size: float,
    sides: int = 6,
) -> list[tuple[float, float]]:
    """Generate parametric normalized coordinates for built-in SARA drawing shapes."""
    name = shape_name.strip().lower()
    r = float(size) / 2.0

    if name == "heart":
        raw = []
        steps = 96
        for i in range(steps + 1):
            t = 2.0 * math.pi * i / steps
            x = 16.0 * (math.sin(t) ** 3)
            y = -(13.0 * math.cos(t) - 5.0 * math.cos(2 * t) - 2.0 * math.cos(3 * t) - math.cos(4 * t))
            raw.append((x, y))
        max_extent = max(max(abs(px), abs(py)) for px, py in raw) or 1.0
        return [(center_x + (px / max_extent) * r, center_y + (py / max_extent) * r) for px, py in raw]

    if name == "circle":
        steps = 72
        return [
            (center_x + r * math.cos(2 * math.pi * i / steps), center_y + r * math.sin(2 * math.pi * i / steps))
            for i in range(steps + 1)
        ]

    if name == "star":
        pts = []
        for i in range(11):
            ang = -math.pi / 2 + i * math.pi / 5.0
            rad = r if i % 2 == 0 else r * 0.42
            pts.append((center_x + rad * math.cos(ang), center_y + rad * math.sin(ang)))
        return pts

    if name == "rectangle":
        return [
            (center_x - r, center_y - r * 0.7),
            (center_x + r, center_y - r * 0.7),
            (center_x + r, center_y + r * 0.7),
            (center_x - r, center_y + r * 0.7),
            (center_x - r, center_y - r * 0.7),
        ]

    if name == "triangle":
        pts = [
            (center_x + r * math.cos(-math.pi / 2 + i * 2 * math.pi / 3),
             center_y + r * math.sin(-math.pi / 2 + i * 2 * math.pi / 3))
            for i in range(3)
        ]
        pts.append(pts[0])
        return pts

    if name == "arrow":
        return [
            (center_x - r, center_y),
            (center_x + r, center_y),
            (center_x + r * 0.45, center_y - r * 0.45),
            (center_x + r, center_y),
            (center_x + r * 0.45, center_y + r * 0.45),
        ]

    if name == "spiral":
        steps = 90
        turns = 3.0
        return [
            (
                center_x + (r * i / steps) * math.cos(turns * 2 * math.pi * i / steps),
                center_y + (r * i / steps) * math.sin(turns * 2 * math.pi * i / steps),
            )
            for i in range(steps + 1)
        ]

    if name == "polygon":
        n = max(3, int(sides))
        pts = [
            (center_x + r * math.cos(-math.pi / 2 + i * 2 * math.pi / n),
             center_y + r * math.sin(-math.pi / 2 + i * 2 * math.pi / n))
            for i in range(n)
        ]
        pts.append(pts[0])
        return pts

    if name in ("freehand", "freehand_curve", "curve"):
        ctrl = [
            (center_x - r, center_y + r * 0.2),
            (center_x - r * 0.4, center_y - r * 0.6),
            (center_x + r * 0.3, center_y + r * 0.6),
            (center_x + r, center_y - r * 0.2),
        ]
        return catmull_rom_spline(ctrl, samples_per_segment=12)

    raise ValueError(f"Unsupported shape: {shape_name!r}")


@dataclass
class DrawResult:
    ok: bool
    points_drawn: int
    cancelled: bool
    mouse_released: bool
    message: str


class DrawingEngine:
    """Executes smooth interpolated strokes with strict canvas clamping and safe button release."""

    def __init__(
        self,
        input_backend: WindowsInputBackend | None = None,
        cancellation: CancellationController | None = None,
        canvas: CanvasBounds | None = None,
    ) -> None:
        self.input = input_backend or WindowsInputBackend(dry_run=True)
        self.cancellation = cancellation or CancellationController()
        self.canvas = canvas

    def draw_path(
        self,
        points: Sequence[tuple[float, float]],
        duration_ms: float = 400.0,
        smooth: bool = True,
        canvas: CanvasBounds | None = None,
    ) -> DrawResult:
        if len(points) < 2:
            return DrawResult(False, 0, False, True, "draw_path requires at least 2 points")

        active_canvas = canvas or self.canvas
        stroke = catmull_rom_spline(points, samples_per_segment=6) if smooth and len(points) < 40 else list(points)

        clamped: list[tuple[int, int]] = []
        for x, y in stroke:
            if active_canvas is not None:
                clamped.append(active_canvas.clamp(x, y))
            else:
                clamped.append((int(round(x)), int(round(y))))

        step_delay_s = max(0.0, (duration_ms / 1000.0) / max(1, len(clamped) - 1))
        if self.input.dry_run:
            step_delay_s = 0.0  # Do not sleep in dry-run tests

        drawn = 0
        cancelled = False
        try:
            self.cancellation.mark_synthetic_input(max(100.0, duration_ms + 50.0))
            self.input.move(clamped[0][0], clamped[0][1])
            self.input.mouse_down("left")
            drawn = 1
            for px, py in clamped[1:]:
                if self.cancellation.is_cancelled:
                    cancelled = True
                    break
                if not self.cancellation.wait_if_paused():
                    cancelled = True
                    break
                self.input.move(px, py)
                drawn += 1
                if step_delay_s > 0:
                    time.sleep(step_delay_s)
        finally:
            # Always release left mouse button on completion, cancellation, or error
            self.input.mouse_up("left")
            self.input.release_all_inputs()

        released = "left" not in self.input._held_buttons
        msg = "Stroke cancelled safely" if cancelled else f"Completed stroke ({drawn} points)"
        return DrawResult(not cancelled, drawn, cancelled, released, msg)

    @staticmethod
    def _subdivide_polyline(pts: list[tuple[float, float]], steps_per_edge: int = 8) -> list[tuple[float, float]]:
        if len(pts) < 2:
            return pts
        out: list[tuple[float, float]] = []
        for i in range(len(pts) - 1):
            x0, y0 = pts[i]
            x1, y1 = pts[i + 1]
            for s in range(steps_per_edge):
                t = s / float(steps_per_edge)
                out.append((x0 + (x1 - x0) * t, y0 + (y1 - y0) * t))
        out.append(pts[-1])
        return out

    def draw_shape(
        self,
        shape_name: str,
        center_x: float,
        center_y: float,
        size: float,
        duration_ms: float = 500.0,
        canvas: CanvasBounds | None = None,
    ) -> DrawResult:
        pts = generate_shape_points(shape_name, center_x, center_y, size)
        if len(pts) < 20:
            pts = self._subdivide_polyline(pts, steps_per_edge=8)
        return self.draw_path(pts, duration_ms=duration_ms, smooth=False, canvas=canvas)
