"""Image loading (photo, RAW preview, video frame) and thumbnail cache."""

from __future__ import annotations

import hashlib
import os
import threading
from pathlib import Path

import cv2
import numpy as np
import pillow_heif
from PIL import Image, ImageOps

from photos_organizer.scanning.fs import ext_of, long_path

pillow_heif.register_heif_opener()
Image.MAX_IMAGE_PIXELS = None


def thumb_cache_key(path: str, size: int, mtime: float) -> str:
    """Deterministic short key for a file's thumbnail so reused asset IDs never collide."""
    raw = f"{path}|{size}|{mtime}".encode("utf-8", errors="surrogateescape")
    return hashlib.sha1(raw).hexdigest()[:16]


def thumb_cache_path(thumbs_dir: Path, path: str, size: int, mtime: float) -> Path:
    return thumbs_dir / f"{thumb_cache_key(path, size, mtime)}.jpg"


def _native_path(path: str) -> str:
    """Use plain path on Windows when < 250 chars (cv2/rawpy fail on \\\\?\\ prefix)."""
    if os.name == "nt" and len(path) < 250:
        return path
    return long_path(path)


def _video_frame(path: str, position: float = 0.5) -> Image.Image:
    cap = cv2.VideoCapture(_native_path(path))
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

    native = _native_path(path)
    try:
        with rawpy.imread(native) as raw:
            try:
                thumb = raw.extract_thumb()
                if thumb.format == rawpy.ThumbFormat.JPEG:
                    return Image.open(io.BytesIO(thumb.data))
                return Image.fromarray(np.asarray(thumb.data))
            except Exception:  # noqa: BLE001 - RAW without embedded thumbnail
                return Image.fromarray(raw.postprocess(half_size=True))
    except Exception:  # noqa: BLE001 - e.g. TIFF-like test files or unsupported RAW
        return Image.open(long_path(path))


def load_image(path: str, kind: str, position: float = 0.5) -> Image.Image:
    """Return an RGB image with EXIF orientation applied. RAW → embedded preview; video → frame."""
    if kind == "video" or ext_of(path) in {"mp4", "mov", "m4v", "avi", "mkv", "3gp", "mts"}:
        img = _video_frame(path, position)
    elif kind == "raw":
        img = _raw_preview(path)
    else:
        img = Image.open(long_path(path))
    img = ImageOps.exif_transpose(img)
    img.load()
    return img.convert("RGB")


def _load_for_thumbnail(path: str, kind: str, size: int) -> Image.Image:
    """Fast loader for thumbnails: uses libjpeg DCT draft() downscaling for JPEGs."""
    if kind == "photo" and ext_of(path) in {"jpg", "jpeg", "jpe"}:
        opened = Image.open(long_path(path))
        try:
            opened.draft("RGB", (size * 2, size * 2))
        except Exception:  # noqa: BLE001
            pass
        img: Image.Image = ImageOps.exif_transpose(opened)
        img.load()
        return img.convert("RGB")
    return load_image(path, kind)


def make_thumbnail(path: str, kind: str, dest: Path, size: int = 320) -> Path:
    if dest.is_file() and dest.stat().st_size > 0:
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    img = _load_for_thumbnail(path, kind, size)
    img.thumbnail((size, size))
    tmp = dest.with_name(f".{dest.stem}.{os.getpid()}.{threading.get_ident()}.tmp")
    try:
        img.save(tmp, format="JPEG", quality=82)
        try:
            tmp.replace(dest)
        except OSError:
            if dest.is_file() and dest.stat().st_size > 0:
                return dest
            raise
    finally:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
    return dest
