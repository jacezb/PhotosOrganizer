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
    "filmy",
    "zdjecia",
    "zdjęcia",
    "fotki",
    "fotografie",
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


def meaningful_folder_bucket(
    rel_dir: str,
    cached_labels: dict[str, str | None] | None = None,
) -> tuple[str, str] | None:
    """Return ``(bucket_key, display_name)`` for *rel_dir*, or ``None`` if only noise.

    ``bucket_key`` is the normalized ancestor path up to the deepest meaningful segment
    (lowercased) so sibling subfolders like ``BergamoComo2018/100_2007`` and
    ``BergamoComo2018/101_2107`` share one bucket while distinct trips with the same
    LLM label (e.g. ``Narty_2004`` vs ``Narty_2012`` both labeled ``Skiing``) stay separate.
    """
    if not rel_dir:
        return None
    parts = [p.strip() for p in rel_dir.replace("\\", "/").split("/") if p.strip()]
    for idx in range(len(parts) - 1, -1, -1):
        seg = parts[idx]
        if not is_noise_segment(seg):
            bucket = "/".join(parts[: idx + 1]).lower()
            label = cached_labels.get(rel_dir) if cached_labels else None
            return bucket, (label or seg)
    if cached_labels and cached_labels.get(rel_dir):
        lbl = cached_labels[rel_dir]
        assert lbl is not None
        return lbl.lower(), lbl
    return None


def meaningful_folder_key(
    rel_dir: str,
    cached_labels: dict[str, str | None] | None = None,
) -> str | None:
    """Return the deepest meaningful ancestor segment (or cached LLM label) for a rel_dir."""
    res = meaningful_folder_bucket(rel_dir, cached_labels)
    return res[1] if res else None
