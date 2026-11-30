"""Windows-safe path sanitization and collision resolution."""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path

_FORBIDDEN_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_RESERVED = {
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}


def sanitize_segment(name: str, fallback: str = "Unknown") -> str:
    """Make a single folder or file-stem segment safe on Windows."""
    s = unicodedata.normalize("NFC", name)
    s = _FORBIDDEN_RE.sub("_", s).strip().rstrip(". ")
    if not s:
        s = fallback
    if s.upper() in _RESERVED:
        s = f"_{s}"
    return s[:120]


def sanitize_filename(filename: str) -> str:
    p = Path(filename)
    stem = sanitize_segment(p.stem, fallback="file")
    ext = _FORBIDDEN_RE.sub("", p.suffix)
    return f"{stem}{ext}"


def resolve_collision(target_path: Path, used: set[str]) -> Path:
    """Ensure target_path is unique in `used` (case-insensitive on Windows)."""
    key = str(target_path).lower()
    if key not in used:
        used.add(key)
        return target_path
    stem = target_path.stem
    suffix = target_path.suffix
    parent = target_path.parent
    n = 2
    while True:
        cand = parent / f"{stem}_{n}{suffix}"
        ck = str(cand).lower()
        if ck not in used:
            used.add(ck)
            return cand
        n += 1
