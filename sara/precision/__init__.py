"""SARA v16.0 Precision Engine (adapted from NVIDIA NOCA, Apache-2.0)."""

from sara.precision.sara_argument_repair import DuplicateKeyError, decode_json_strings
from sara.precision.sara_visual_zoom import grid_point, grid_region, map_crop_to_original, zoom_screenshot_region
from sara.precision.sara_action_verifier import SaraIdempotencyGuard, compact_step_history, verify_visual_effect

__all__ = [
    "DuplicateKeyError",
    "decode_json_strings",
    "grid_point",
    "grid_region",
    "zoom_screenshot_region",
    "map_crop_to_original",
    "SaraIdempotencyGuard",
    "verify_visual_effect",
    "compact_step_history",
]
