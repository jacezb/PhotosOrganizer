"""Extract a meaningful ancestor folder name from a relative source path."""

from __future__ import annotations

import re

_GENERIC_NAMES = {
    "dcim",
    "camera",
    "camera roll",
    "pictures",
    "photos",
    "photo",
    "images",
    "image",
    "backup",
    "backups",
    "new folder",
    "whatsapp",
    "whatsapp images",
    "whatsapp video",
    "downloads",
    "screenshots",
    "export",
    "exports",
    "edited",
    "sorted",
    "unsorted",
    "misc",
    "other",
    "jpg",
    "jpeg",
    "raw",
    "pef",
    "dng",
    "cr2",
    "cr3",
    "nef",
    "arw",
    "heic",
    "png",
    "mp4",
    "mov",
    "videos",
    "video",
    "movies",
}

# Pure digits / separators (e.g. "100_2007", "2018", "2018-07-12", "07")
_NUMERIC_OR_DATE_RE = re.compile(r"^[\d_\-.\s]+$")
# Camera DCF folders like "100PENTX", "101CANON", "102_FUJI", "100APPLE"
_DCIM_SUB_RE = re.compile(r"^\d{3}[A-Za-z_]{3,8}$")


def is_noise_segment(segment: str) -> bool:
    s = segment.strip()
    if not s:
        return True
    if s.lower() in _GENERIC_NAMES:
        return True
    if _NUMERIC_OR_DATE_RE.match(s):
        return True
    if _DCIM_SUB_RE.match(s):
        return True
    return False


def meaningful_folder_key(
    rel_dir: str,
    cached_labels: dict[str, str | None] | None = None,
) -> str | None:
    """Return the deepest meaningful ancestor segment (or cached LLM label) for a rel_dir."""
    if not rel_dir:
        return None
    if cached_labels and cached_labels.get(rel_dir):
        return cached_labels[rel_dir]
    parts = [p.strip() for p in rel_dir.replace("\\", "/").split("/") if p.strip()]
    for seg in reversed(parts):
        if not is_noise_segment(seg):
            return seg
    return None
