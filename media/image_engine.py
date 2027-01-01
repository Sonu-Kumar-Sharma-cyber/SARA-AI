"""Real local photo/image editing engine powered by Pillow and OpenCV."""
from __future__ import annotations

from pathlib import Path
from typing import Sequence

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

SUPPORTED_FORMATS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tiff", ".tif"}


def _safe_output_path(src: Path, dst: Path | str | None, suffix: str, ext: str | None = None, overwrite: bool = False) -> Path:
    if dst is not None:
        out = Path(dst)
    elif overwrite:
        out = src
    else:
        out = src.with_name(f"{src.stem}_{suffix}{ext or src.suffix}")
    if out.resolve() == src.resolve() and not overwrite:
        out = src.with_name(f"{src.stem}_{suffix}_edited{ext or src.suffix}")
    out.parent.mkdir(parents=True, exist_ok=True)
    return out


class ImageEngine:
    """Provides real local image manipulation while preserving original files by default."""

    def _open(self, src: Path | str) -> tuple[Path, Image.Image]:
        p = Path(src)
        if not p.exists():
            raise FileNotFoundError(f"Image not found: {p}")
        return p, Image.open(p)

    def _save(self, img: Image.Image, out: Path, quality: int = 90) -> Path:
        fmt_ext = out.suffix.lower()
        to_save = img.convert("RGB") if fmt_ext in (".jpg", ".jpeg", ".bmp") else img
        save_kwargs = {"quality": quality, "optimize": True} if fmt_ext in (".jpg", ".jpeg", ".webp") else {}
        to_save.save(out, **save_kwargs)
        return out

    def resize(self, src: Path | str, width: int, height: int, dst: Path | str | None = None, overwrite: bool = False) -> Path:
        p, img = self._open(src)
        resized = img.resize((int(width), int(height)), Image.Resampling.LANCZOS)
        return self._save(resized, _safe_output_path(p, dst, f"{width}x{height}", overwrite=overwrite))

    def crop(self, src: Path | str, left: int, top: int, right: int, bottom: int, dst: Path | str | None = None, overwrite: bool = False) -> Path:
        p, img = self._open(src)
        cropped = img.crop((int(left), int(top), int(right), int(bottom)))
        return self._save(cropped, _safe_output_path(p, dst, "cropped", overwrite=overwrite))

    def rotate(self, src: Path | str, angle: float, expand: bool = True, dst: Path | str | None = None, overwrite: bool = False) -> Path:
        p, img = self._open(src)
        out_img = img.rotate(float(angle), expand=expand, resample=Image.Resampling.BICUBIC)
        return self._save(out_img, _safe_output_path(p, dst, f"rot{int(angle)}", overwrite=overwrite))

    def flip(self, src: Path | str, direction: str = "horizontal", dst: Path | str | None = None, overwrite: bool = False) -> Path:
        p, img = self._open(src)
        mode = Image.Transpose.FLIP_LEFT_RIGHT if direction.lower().startswith("h") else Image.Transpose.FLIP_TOP_BOTTOM
        return self._save(img.transpose(mode), _safe_output_path(p, dst, f"flip_{direction}", overwrite=overwrite))

    def adjust(
        self,
        src: Path | str,
        brightness: float = 1.0,
        contrast: float = 1.0,
        saturation: float = 1.0,
        sharpness: float = 1.0,
        dst: Path | str | None = None,
        overwrite: bool = False,
    ) -> Path:
        p, img = self._open(src)
        work = img.convert("RGB")
        if brightness != 1.0:
            work = ImageEnhance.Brightness(work).enhance(brightness)
        if contrast != 1.0:
            work = ImageEnhance.Contrast(work).enhance(contrast)
        if saturation != 1.0:
            work = ImageEnhance.Color(work).enhance(saturation)
        if sharpness != 1.0:
            work = ImageEnhance.Sharpness(work).enhance(sharpness)
        return self._save(work, _safe_output_path(p, dst, "adjusted", overwrite=overwrite))

    def blur(self, src: Path | str, radius: float = 2.0, dst: Path | str | None = None, overwrite: bool = False) -> Path:
        p, img = self._open(src)
        return self._save(img.filter(ImageFilter.GaussianBlur(radius=radius)), _safe_output_path(p, dst, "blur", overwrite=overwrite))

    def denoise(self, src: Path | str, strength: float = 7.0, dst: Path | str | None = None, overwrite: bool = False) -> Path:
        p = Path(src)
        if not p.exists():
            raise FileNotFoundError(f"Image not found: {p}")
        bgr = cv2.imread(str(p))
        if bgr is None:
            raise ValueError(f"OpenCV could not decode image: {p}")
        clean = cv2.fastNlMeansDenoisingColored(bgr, None, strength, strength, 7, 21)
        out = _safe_output_path(p, dst, "denoised", overwrite=overwrite)
        cv2.imwrite(str(out), clean)
        return out

    def convert_format(self, src: Path | str, target_ext: str, quality: int = 88, dst: Path | str | None = None) -> Path:
        ext = target_ext if target_ext.startswith(".") else f".{target_ext}"
        if ext.lower() not in SUPPORTED_FORMATS:
            raise ValueError(f"Unsupported image format: {ext}")
        p, img = self._open(src)
        out = Path(dst) if dst else p.with_suffix(ext.lower())
        if out.resolve() == p.resolve():
            out = p.with_name(f"{p.stem}_converted{ext.lower()}")
        return self._save(img, out, quality=quality)

    def compress(self, src: Path | str, quality: int = 72, dst: Path | str | None = None) -> Path:
        p, img = self._open(src)
        out = _safe_output_path(p, dst, f"q{quality}", ext=".jpg")
        return self._save(img, out, quality=quality)

    def add_text_overlay(
        self,
        src: Path | str,
        text: str,
        position: tuple[int, int] = (20, 20),
        color: tuple[int, int, int] = (255, 255, 255),
        dst: Path | str | None = None,
        overwrite: bool = False,
    ) -> Path:
        p, img = self._open(src)
        work = img.convert("RGBA")
        draw = ImageDraw.Draw(work)
        x, y = position
        draw.text((x + 1, y + 1), text, fill=(0, 0, 0, 180))
        draw.text((x, y), text, fill=(*color, 255))
        return self._save(work, _safe_output_path(p, dst, "text", overwrite=overwrite))

    def collage(self, sources: Sequence[Path | str], dst: Path | str, cols: int = 2, tile_size: tuple[int, int] = (320, 240)) -> Path:
        if not sources:
            raise ValueError("collage requires at least one source image")
        tw, th = tile_size
        rows = (len(sources) + cols - 1) // cols
        canvas = Image.new("RGB", (cols * tw, rows * th), (18, 20, 26))
        for idx, s in enumerate(sources):
            _, im = self._open(s)
            tile = im.convert("RGB").resize((tw, th), Image.Resampling.LANCZOS)
            r, c = divmod(idx, cols)
            canvas.paste(tile, (c * tw, r * th))
        out = Path(dst)
        out.parent.mkdir(parents=True, exist_ok=True)
        return self._save(canvas, out)

    def batch_process(self, sources: Sequence[Path | str], output_dir: Path | str, width: int, height: int, target_ext: str = ".jpg") -> list[Path]:
        out_dir = Path(output_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        outputs: list[Path] = []
        ext = target_ext if target_ext.startswith(".") else f".{target_ext}"
        for s in sources:
            p = Path(s)
            dst = out_dir / f"{p.stem}_batch{ext}"
            outputs.append(self.resize(p, width, height, dst=dst))
        return outputs

    def remove_background(self, src: Path | str, dst: Path | str | None = None) -> Path:
        try:
            from rembg import remove  # type: ignore
        except ImportError as exc:
            raise RuntimeError("Optional background removal requires 'rembg' (`pip install rembg`).") from exc
        p = Path(src)
        out = _safe_output_path(p, dst, "nobg", ext=".png")
        out.write_bytes(remove(p.read_bytes()))
        return out
