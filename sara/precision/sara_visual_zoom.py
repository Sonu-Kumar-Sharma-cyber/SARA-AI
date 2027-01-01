"""SARA Precision Visual Zoom & Exact Coordinate Mapping.

Adapted from NVIDIA-Labs Open Computer Agent (NOCA, Apache-2.0) visual_tools.py
and interaction.py (grid_point, grid_region, LANCZOS crop enlargement, exact
coordinate_mapping back to original screenshot pixels).
"""

from __future__ import annotations

import base64
from io import BytesIO
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from PIL import Image


def grid_point(size: Tuple[int, int], scale: int, x: float, y: float) -> Tuple[int, int]:
    """Map normalized 0..scale grid coordinates to exact pixel coordinates."""
    w, h = size
    px = max(0, min(w - 1, round(x * w / scale)))
    py = max(0, min(h - 1, round(y * h / scale)))
    return int(px), int(py)


def grid_region(
    size: Tuple[int, int],
    scale: int,
    x: float,
    y: float,
    width: float,
    height: float,
) -> Tuple[int, int, int, int]:
    """Round both edges together so a valid region stays inside the screenshot."""
    if not (
        0 <= x < scale
        and 0 <= y < scale
        and width > 0
        and height > 0
        and x + width <= scale
        and y + height <= scale
    ):
        raise ValueError(f"The entire screenshot region must fit within the 0-{scale} grid.")
    left, top = grid_point(size, scale, x, y)
    right = round((x + width) * size[0] / scale)
    bottom = round((y + height) * size[1] / scale)
    return left, top, max(1, right - left), max(1, bottom - top)


def zoom_screenshot_region(
    image_source: str | Path | bytes | Image.Image,
    *,
    x: float,
    y: float,
    width: float,
    height: float,
    output_width: int = 1024,
    coordinate_scale: Optional[int] = None,
) -> Dict[str, Any]:
    """Crop & LANCZOS-enlarge a region locally with exact coordinate_mapping."""
    if isinstance(image_source, Image.Image):
        img = image_source
        close_img = False
    elif isinstance(image_source, (bytes, bytearray)):
        img = Image.open(BytesIO(image_source))
        close_img = True
    else:
        img = Image.open(image_source)
        close_img = True

    try:
        orig_w, orig_h = img.size
        if coordinate_scale is not None:
            ix, iy, iw, ih = grid_region((orig_w, orig_h), coordinate_scale, x, y, width, height)
        else:
            ix, iy, iw, ih = int(round(x)), int(round(y)), int(round(width)), int(round(height))
        if ix < 0 or iy < 0 or iw <= 0 or ih <= 0 or ix + iw > orig_w or iy + ih > orig_h:
            raise ValueError(f"Crop ({ix},{iy},{iw},{ih}) exceeds original {orig_w}x{orig_h} screenshot.")
        output_width = max(1, min(2048, int(output_width)))
        output_height = max(1, round(ih * output_width / iw))
        if output_height > 2048:
            raise ValueError("Zoom height exceeds 2048px; reduce output_width or widen crop region.")
        crop = img.crop((ix, iy, ix + iw, iy + ih)).resize(
            (output_width, output_height), Image.Resampling.LANCZOS
        )
        buf = BytesIO()
        crop.save(buf, format="PNG")
    finally:
        if close_img:
            img.close()

    if coordinate_scale is not None:
        mapping = {
            "mode": "grid",
            "coordinate_scale": coordinate_scale,
            "origin_x": ix * coordinate_scale / orig_w,
            "origin_y": iy * coordinate_scale / orig_h,
            "grid_units_per_crop_unit_x": iw / orig_w,
            "grid_units_per_crop_unit_y": ih / orig_h,
            "original_width": orig_w,
            "original_height": orig_h,
        }
    else:
        mapping = {
            "mode": "pixel",
            "origin_x": ix,
            "origin_y": iy,
            "original_pixels_per_crop_pixel_x": iw / output_width,
            "original_pixels_per_crop_pixel_y": ih / output_height,
            "original_width": orig_w,
            "original_height": orig_h,
        }

    return {
        "ok": True,
        "original_size": {"width": orig_w, "height": orig_h},
        "crop_size": {"width": output_width, "height": output_height},
        "coordinate_mapping": mapping,
        "screenshot_b64": base64.b64encode(buf.getvalue()).decode("ascii"),
    }


def map_crop_to_original(crop_x: float, crop_y: float, mapping: Dict[str, Any]) -> Dict[str, int]:
    """Map a click coordinate inside a zoomed crop back to exact original screen pixels."""
    if mapping.get("mode") == "grid":
        scale = int(mapping["coordinate_scale"])
        gx = float(mapping["origin_x"]) + float(crop_x) * float(mapping["grid_units_per_crop_unit_x"])
        gy = float(mapping["origin_y"]) + float(crop_y) * float(mapping["grid_units_per_crop_unit_y"])
        px, py = grid_point((int(mapping["original_width"]), int(mapping["original_height"])), scale, gx, gy)
        return {"x": px, "y": py}

    px = round(float(mapping["origin_x"]) + float(crop_x) * float(mapping["original_pixels_per_crop_pixel_x"]))
    py = round(float(mapping["origin_y"]) + float(crop_y) * float(mapping["original_pixels_per_crop_pixel_y"]))
    orig_w = int(mapping.get("original_width", px + 1))
    orig_h = int(mapping.get("original_height", py + 1))
    return {"x": max(0, min(orig_w - 1, int(px))), "y": max(0, min(orig_h - 1, int(py)))}
