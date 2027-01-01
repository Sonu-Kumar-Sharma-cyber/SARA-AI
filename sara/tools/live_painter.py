"""SARA v10.1 Live Painting & Drawing Engine.

Generates smooth, canvas-bounded multi-stroke vector paths for real desktop painting
(MS Paint, Paint 3D, Excalidraw, Krita, browser canvases, etc.) with strict safe-zone
clamping so strokes never accidentally hit toolbars, titlebars, or the Windows taskbar.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Iterable, List, Optional, Sequence, Tuple


SUPPORTED_SHAPES: Tuple[str, ...] = (
    "circle",
    "square",
    "rectangle",
    "triangle",
    "star",
    "heart",
    "house",
    "smiley",
    "sun",
    "spiral",
)


@dataclass(frozen=True)
class CanvasBox:
    """Safe drawing region in normalized [0..1000] coordinates (or physical pixels)."""

    left: float = 220.0
    top: float = 210.0
    right: float = 780.0
    bottom: float = 790.0

    @property
    def width(self) -> float:
        return max(10.0, self.right - self.left)

    @property
    def height(self) -> float:
        return max(10.0, self.bottom - self.top)

    @property
    def cx(self) -> float:
        return (self.left + self.right) / 2.0

    @property
    def cy(self) -> float:
        return (self.top + self.bottom) / 2.0

    def clamp_point(self, x: float, y: float) -> Tuple[float, float]:
        return (
            round(min(max(float(x), self.left), self.right), 2),
            round(min(max(float(y), self.top), self.bottom), 2),
        )


@dataclass
class PaintPlan:
    shape: str
    strokes: List[List[Tuple[float, float]]] = field(default_factory=list)
    canvas: CanvasBox = field(default_factory=CanvasBox)
    coordinate_space: str = "normalized_1000"  # or "physical_px"

    def to_dict(self) -> dict[str, Any]:
        return {
            "shape": self.shape,
            "coordinate_space": self.coordinate_space,
            "stroke_count": len(self.strokes),
            "point_count": sum(len(s) for s in self.strokes),
            "canvas": {
                "left": self.canvas.left,
                "top": self.canvas.top,
                "right": self.canvas.right,
                "bottom": self.canvas.bottom,
            },
            "strokes": [[{"x": p[0], "y": p[1]} for p in stroke] for stroke in self.strokes],
        }


def _interpolate_polyline(
    vertices: Sequence[Tuple[float, float]],
    steps_per_segment: int = 10,
) -> List[Tuple[float, float]]:
    if len(vertices) < 2:
        return list(vertices)
    out: List[Tuple[float, float]] = []
    segs = max(2, int(steps_per_segment))
    for i in range(len(vertices) - 1):
        x0, y0 = vertices[i]
        x1, y1 = vertices[i + 1]
        for s in range(segs):
            t = s / float(segs)
            out.append((x0 + (x1 - x0) * t, y0 + (y1 - y0) * t))
    out.append(vertices[-1])
    return out


def _circle_points(
    cx: float,
    cy: float,
    rx: float,
    ry: float,
    segments: int = 44,
    start_deg: float = 0.0,
    end_deg: float = 360.0,
) -> List[Tuple[float, float]]:
    pts: List[Tuple[float, float]] = []
    n = max(12, int(segments))
    a0 = math.radians(start_deg)
    a1 = math.radians(end_deg)
    for i in range(n + 1):
        t = a0 + (a1 - a0) * (i / float(n))
        pts.append((cx + rx * math.cos(t), cy + ry * math.sin(t)))
    return pts


def resolve_shape_name(raw: str) -> str:
    """Resolve English or Hindi/Hinglish shape names to a canonical shape."""
    text = str(raw or "").strip().lower()
    aliases = {
        "circle": "circle",
        "gol": "circle",
        "gola": "circle",
        "round": "circle",
        "square": "square",
        "box": "square",
        "dabba": "square",
        "rectangle": "rectangle",
        "rect": "rectangle",
        "triangle": "triangle",
        "trikon": "triangle",
        "star": "star",
        "sitara": "star",
        "tara": "star",
        "heart": "heart",
        "dil": "heart",
        "love": "heart",
        "house": "house",
        "home": "house",
        "ghar": "house",
        "hut": "house",
        "smiley": "smiley",
        "smile": "smiley",
        "face": "smiley",
        "emoji": "smiley",
        "sun": "sun",
        "suraj": "sun",
        "spiral": "spiral",
        "swirl": "spiral",
    }
    if text in aliases:
        return aliases[text]
    for key, canonical in aliases.items():
        if key in text:
            return canonical
    return "house"


class LivePainter:
    """Generates accurate multi-stroke painting plans and optionally executes them."""

    def __init__(self, default_canvas: Optional[CanvasBox] = None) -> None:
        self.default_canvas = default_canvas or CanvasBox()

    def build_plan(
        self,
        shape: str,
        *,
        size: float = 0.72,
        canvas: Optional[CanvasBox] = None,
        screen_width: Optional[int] = None,
        screen_height: Optional[int] = None,
    ) -> PaintPlan:
        canonical = resolve_shape_name(shape)
        scale = min(max(float(size), 0.2), 0.95)
        box = canvas or self.default_canvas
        coord_space = "normalized_1000"

        if screen_width and screen_height and screen_width > 0 and screen_height > 0:
            # Convert normalized canvas box into physical screen pixel coordinates
            box = CanvasBox(
                left=(box.left / 1000.0) * screen_width,
                top=(box.top / 1000.0) * screen_height,
                right=(box.right / 1000.0) * screen_width,
                bottom=(box.bottom / 1000.0) * screen_height,
            )
            coord_space = "physical_px"

        cx, cy = box.cx, box.cy
        r = min(box.width, box.height) * 0.5 * scale
        rx = box.width * 0.5 * scale
        ry = box.height * 0.5 * scale

        raw_strokes: List[List[Tuple[float, float]]] = []

        if canonical == "circle":
            raw_strokes.append(_circle_points(cx, cy, r, r, segments=48))

        elif canonical == "square":
            verts = [
                (cx - r, cy - r),
                (cx + r, cy - r),
                (cx + r, cy + r),
                (cx - r, cy + r),
                (cx - r, cy - r),
            ]
            raw_strokes.append(_interpolate_polyline(verts, 10))

        elif canonical == "rectangle":
            rw, rh = rx * 0.95, ry * 0.65
            verts = [
                (cx - rw, cy - rh),
                (cx + rw, cy - rh),
                (cx + rw, cy + rh),
                (cx - rw, cy + rh),
                (cx - rw, cy - rh),
            ]
            raw_strokes.append(_interpolate_polyline(verts, 10))

        elif canonical == "triangle":
            verts = [
                (cx, cy - r),
                (cx + r * 0.95, cy + r * 0.8),
                (cx - r * 0.95, cy + r * 0.8),
                (cx, cy - r),
            ]
            raw_strokes.append(_interpolate_polyline(verts, 12))

        elif canonical == "star":
            verts: List[Tuple[float, float]] = []
            for i in range(11):
                rad = r if i % 2 == 0 else r * 0.42
                ang = math.radians(-90 + i * 36)
                verts.append((cx + rad * math.cos(ang), cy + rad * math.sin(ang)))
            raw_strokes.append(_interpolate_polyline(verts, 6))

        elif canonical == "heart":
            pts: List[Tuple[float, float]] = []
            for i in range(65):
                t = (2.0 * math.pi * i) / 64.0
                hx = 16.0 * (math.sin(t) ** 3)
                hy = -(
                    13.0 * math.cos(t)
                    - 5.0 * math.cos(2 * t)
                    - 2.0 * math.cos(3 * t)
                    - math.cos(4 * t)
                )
                pts.append((cx + (hx / 17.0) * r, cy + (hy / 17.0) * r))
            raw_strokes.append(pts)

        elif canonical == "house":
            w = r * 0.95
            h = r * 0.72
            roof_y = cy - h * 0.15
            base_y = cy + h * 0.88
            # Walls
            raw_strokes.append(
                _interpolate_polyline(
                    [
                        (cx - w, roof_y),
                        (cx + w, roof_y),
                        (cx + w, base_y),
                        (cx - w, base_y),
                        (cx - w, roof_y),
                    ],
                    8,
                )
            )
            # Roof
            raw_strokes.append(
                _interpolate_polyline(
                    [
                        (cx - w * 1.12, roof_y),
                        (cx, cy - r * 0.98),
                        (cx + w * 1.12, roof_y),
                    ],
                    10,
                )
            )
            # Door
            dw = w * 0.28
            dh = (base_y - roof_y) * 0.56
            raw_strokes.append(
                _interpolate_polyline(
                    [
                        (cx - dw, base_y),
                        (cx - dw, base_y - dh),
                        (cx + dw, base_y - dh),
                        (cx + dw, base_y),
                    ],
                    6,
                )
            )
            # Left window
            wx = cx - w * 0.56
            wy = roof_y + (base_y - roof_y) * 0.22
            ws = w * 0.22
            raw_strokes.append(
                _interpolate_polyline(
                    [
                        (wx - ws, wy),
                        (wx + ws, wy),
                        (wx + ws, wy + ws * 1.6),
                        (wx - ws, wy + ws * 1.6),
                        (wx - ws, wy),
                    ],
                    5,
                )
            )

        elif canonical == "smiley":
            # Outer face
            raw_strokes.append(_circle_points(cx, cy, r, r, segments=48))
            # Left eye
            raw_strokes.append(_circle_points(cx - r * 0.34, cy - r * 0.25, r * 0.11, r * 0.11, segments=18))
            # Right eye
            raw_strokes.append(_circle_points(cx + r * 0.34, cy - r * 0.25, r * 0.11, r * 0.11, segments=18))
            # Smile arc
            raw_strokes.append(_circle_points(cx, cy + r * 0.05, r * 0.52, r * 0.44, segments=26, start_deg=20, end_deg=160))

        elif canonical == "sun":
            core = r * 0.52
            raw_strokes.append(_circle_points(cx, cy, core, core, segments=36))
            for i in range(12):
                ang = math.radians(i * 30)
                p1 = (cx + core * 1.18 * math.cos(ang), cy + core * 1.18 * math.sin(ang))
                p2 = (cx + r * 1.02 * math.cos(ang), cy + r * 1.02 * math.sin(ang))
                raw_strokes.append(_interpolate_polyline([p1, p2], 5))

        elif canonical == "spiral":
            pts = []
            turns = 3.5
            total = 96
            for i in range(total + 1):
                t = i / float(total)
                ang = t * turns * 2.0 * math.pi
                rad = r * t
                pts.append((cx + rad * math.cos(ang), cy + rad * math.sin(ang)))
            raw_strokes.append(pts)

        clamped = [[box.clamp_point(px, py) for (px, py) in stroke] for stroke in raw_strokes if stroke]
        return PaintPlan(
            shape=canonical,
            strokes=clamped,
            canvas=box,
            coordinate_space=coord_space,
        )

    def execute_plan(
        self,
        plan: PaintPlan,
        input_backend: Any,
        *,
        step_delay_ms: float = 5.0,
    ) -> dict[str, Any]:
        """Execute a PaintPlan on a live WindowsInputBackend (or mock backend in tests)."""
        drawn_strokes = 0
        total_points = 0
        for stroke in plan.strokes:
            if len(stroke) < 2:
                continue
            pts = [(int(round(x)), int(round(y))) for (x, y) in stroke]
            input_backend.draw_path(pts, button="left", step_delay_ms=step_delay_ms)
            drawn_strokes += 1
            total_points += len(pts)
        return {
            "ok": True,
            "shape": plan.shape,
            "drawn_strokes": drawn_strokes,
            "total_points": total_points,
        }
