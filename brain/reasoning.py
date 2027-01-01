"""Task classification layer routing work to Tier 1 Native, Tier 2 UIA, or Tier 3 Vision."""
from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum


class TaskType(str, Enum):
    SIMPLE_DESKTOP = "simple_desktop"
    FILE_MANAGEMENT = "file_management"
    CODING = "coding"
    BROWSER_AUTOMATION = "browser_automation"
    COMPLEX_WORKFLOW = "complex_workflow"
    SCREENSHOT_ACTION = "screenshot_action"
    IMAGE_EDITING = "image_editing"
    VIDEO_EDITING = "video_editing"
    CREATIVE_CANVAS = "creative_canvas"
    RESEARCH = "research"


class ExecutionTier(str, Enum):
    TIER_1_NATIVE = "tier_1_native"
    TIER_2_UIA = "tier_2_uia"
    TIER_3_VISION = "tier_3_vision"


@dataclass(frozen=True)
class TaskClassification:
    task_type: TaskType
    tier: ExecutionTier
    preferred_tool: str
    is_complex: bool


def classify_task(instruction: str) -> TaskClassification:
    t = instruction.strip().lower()

    if re.search(r"\b(draw|sketch|heart|star|circle|spiral|canvas|paint|brush)\b", t):
        return TaskClassification(TaskType.CREATIVE_CANVAS, ExecutionTier.TIER_3_VISION, "drawing_engine", False)

    if re.search(r"\b(trim|merge|split|ffmpeg|subtitle|caption|9:16|16:9|video|clip|reel|shorts|thumbnail)\b", t):
        return TaskClassification(TaskType.VIDEO_EDITING, ExecutionTier.TIER_1_NATIVE, "ffmpeg_video_engine", False)

    if re.search(r"\b(resize|crop|rotate|flip|watermark|collage|brightness|contrast|sharpen|denoise|background removal|image|photo|jpg|png|webp)\b", t):
        return TaskClassification(TaskType.IMAGE_EDITING, ExecutionTier.TIER_1_NATIVE, "pillow_opencv_image_engine", False)

    if re.search(r"\b(code|python|javascript|typescript|refactor|debug|unit test|git|compile|script)\b", t):
        return TaskClassification(TaskType.CODING, ExecutionTier.TIER_1_NATIVE, "filesystem_and_terminal", True)

    if re.search(r"\b(rename|organize|folder|directory|zip|unzip|csv|excel|pdf|backup|copy files|move files)\b", t):
        return TaskClassification(TaskType.FILE_MANAGEMENT, ExecutionTier.TIER_1_NATIVE, "native_filesystem", False)

    if re.search(r"\b(research|compare|summarize|find information|latest news)\b", t):
        return TaskClassification(TaskType.RESEARCH, ExecutionTier.TIER_1_NATIVE, "provider_and_browser", True)

    if re.search(r"\b(chrome|edge|firefox|website|url|tab|form|download|google|youtube)\b", t):
        return TaskClassification(TaskType.BROWSER_AUTOMATION, ExecutionTier.TIER_2_UIA, "browser_integration", False)

    if re.search(r"\b(click on|on screen|button|icon|visually|screenshot)\b", t):
        return TaskClassification(TaskType.SCREENSHOT_ACTION, ExecutionTier.TIER_3_VISION, "vision_and_calibrated_input", False)

    if re.search(r"\b(and then|after that|workflow|automate|steps|pipeline)\b|,", t):
        return TaskClassification(TaskType.COMPLEX_WORKFLOW, ExecutionTier.TIER_2_UIA, "plan_execute_verify", True)

    return TaskClassification(TaskType.SIMPLE_DESKTOP, ExecutionTier.TIER_1_NATIVE, "fast_path", False)
