"""Image loading (photo, RAW preview, video frame) and thumbnail cache."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
import pillow_heif
from PIL import Image, ImageOps

from photos_organizer.scanning.fs import ext_of, long_path

pillow_heif.register_heif_opener()
Image.MAX_IMAGE_PIXELS = None


def _video_frame(path: str, position: float = 0.5) -> Image.Image:
    cap = cv2.VideoCapture(path)
    try:
        total = cap.get(cv2.CAP_PROP_FRAME_COUNT)
        if total and total > 0:
            cap.set(cv2.CAP_PROP_POS_FRAMES, max(0, int(total * position)))
        ok, frame = cap.read()
        if not ok:
            cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            ok, frame = cap.read()
        if not ok:
            raise ValueError(f"cannot read video frame: {path}")
        return Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
    finally:
        cap.release()


def _raw_preview(path: str) -> Image.Image:
    import io

    import rawpy

    try:
        with rawpy.imread(path) as raw:
            thumb = raw.extract_thumb()
            if thumb.format == rawpy.ThumbFormat.JPEG:
                return Image.open(io.BytesIO(thumb.data))
            return Image.fromarray(np.asarray(thumb.data))
    except Exception:  # noqa: BLE001 - e.g. TIFF-like test files or unsupported RAW
        return Image.open(path)


def load_image(path: str, kind: str, position: float = 0.5) -> Image.Image:
    """Return an RGB image with EXIF orientation applied. RAW → embedded preview; video → frame."""
    p = long_path(path)
    if kind == "video" or ext_of(path) in {"mp4", "mov", "m4v", "avi", "mkv", "3gp", "mts"}:
        img = _video_frame(p, position)
    elif kind == "raw":
        img = _raw_preview(p)
    else:
        img = Image.open(p)
    img = ImageOps.exif_transpose(img)
    img.load()
    return img.convert("RGB")


def make_thumbnail(path: str, kind: str, dest: Path, size: int = 320) -> Path:
    if dest.exists():
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    img = load_image(path, kind)
    img.thumbnail((size, size))
    tmp = dest.with_suffix(".tmp")
    img.save(tmp, format="JPEG", quality=82)
    tmp.replace(dest)
    return dest
