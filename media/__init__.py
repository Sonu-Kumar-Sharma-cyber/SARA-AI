"""SARA media package: smooth drawing engine, Pillow/OpenCV image engine, FFmpeg video engine."""
from .drawing_engine import DrawingEngine, CanvasBounds, CANVAS_PROFILES, generate_shape_points, catmull_rom_spline
from .image_engine import ImageEngine
from .ffmpeg_manager import FFmpegManager
from .video_engine import VideoEngine
from .export_manager import ExportManager

__all__ = [
    "DrawingEngine",
    "CanvasBounds",
    "CANVAS_PROFILES",
    "generate_shape_points",
    "catmull_rom_spline",
    "ImageEngine",
    "FFmpegManager",
    "VideoEngine",
    "ExportManager",
]
