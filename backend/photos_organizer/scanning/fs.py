"""File system helpers: Windows long paths and extension classification."""

from __future__ import annotations

import os
from pathlib import Path

PHOTO_EXT = {"jpg", "jpeg", "jpe", "png", "heic", "heif", "webp", "tif", "tiff", "bmp", "gif"}
RAW_EXT = {"pef", "cr2", "cr3", "nef", "arw", "dng", "orf", "rw2", "raf", "srw", "raw", "3fr"}
VIDEO_EXT = {"mp4", "mov", "m4v", "avi", "mkv", "3gp", "mts"}
SIDECAR_EXT = {"xmp", "aae"}


def ext_of(path: str | Path) -> str:
    return Path(path).suffix.lower().lstrip(".")


def classify(path: str | Path) -> str | None:
    """Return photo | raw | video | sidecar, or None when not a media file."""
    e = ext_of(path)
    if e in PHOTO_EXT:
        return "photo"
    if e in RAW_EXT:
        return "raw"
    if e in VIDEO_EXT:
        return "video"
    if e in SIDECAR_EXT:
        return "sidecar"
    return None


def long_path(path: str | Path) -> str:
    """Prefix absolute Windows paths with \\\\?\\ so paths over 260 chars work."""
    p = os.path.abspath(str(path))
    if os.name == "nt" and not p.startswith("\\\\?\\"):
        if p.startswith("\\\\"):
            return "\\\\?\\UNC\\" + p[2:]
        return "\\\\?\\" + p
    return p
