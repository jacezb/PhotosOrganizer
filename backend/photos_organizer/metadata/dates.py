"""Date resolution: EXIF → QuickTime → filename pattern → file mtime (low confidence)."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any

_EXIF_RE = re.compile(r"^(\d{4}):(\d{2}):(\d{2})[ T](\d{2}):(\d{2}):(\d{2})")

_FILENAME_PATTERNS = [
    # IMG_20240712_153012, PXL_20240712_153012345, VID_20240712_153012, 20240712_153012
    re.compile(r"(?<!\d)(20\d{2}|19\d{2})(\d{2})(\d{2})[_-]?(\d{2})(\d{2})(\d{2})"),
    # 2024-07-12 15.30.12 / 2024-07-12_15-30-12 / WhatsApp Image 2024-07-12 at 15.30.12
    re.compile(
        r"(20\d{2}|19\d{2})[-_.](\d{2})[-_.](\d{2})(?:[ _T]|\s+at\s+)(\d{2})[.\-_:](\d{2})[.\-_:](\d{2})"
    ),
    # date only: 2024-07-12 or 20240712
    re.compile(r"(?<!\d)(20\d{2}|19\d{2})[-_.]?(\d{2})[-_.]?(\d{2})(?!\d)"),
]


def parse_exif_date(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    m = _EXIF_RE.match(value.strip())
    if not m:
        return None
    y, mo, d, h, mi, s = (int(x) for x in m.groups())
    if y < 1900 or mo == 0 or d == 0:  # "0000:00:00 00:00:00" is common garbage
        return None
    try:
        return datetime(y, mo, d, h, mi, s)
    except ValueError:
        return None


def date_from_filename(name: str) -> datetime | None:
    for pat in _FILENAME_PATTERNS:
        m = pat.search(name)
        if not m:
            continue
        parts = [int(x) for x in m.groups()]
        parts += [0] * (6 - len(parts))
        try:
            dt = datetime(*parts)  # type: ignore[arg-type]
        except ValueError:
            continue
        if 1990 <= dt.year <= datetime.now().year + 1:
            return dt
    return None


def _utc_to_local(dt: datetime) -> datetime:
    """QuickTime dates are UTC; convert to the machine's local time."""
    return dt.replace(tzinfo=UTC).astimezone().replace(tzinfo=None)


def resolve_date(meta: dict[str, Any], filename: str, mtime: float) -> tuple[datetime, str]:
    """Return (naive local datetime, source). Source mtime/filename = low confidence."""
    for key in ("DateTimeOriginal", "CreateDate"):
        dt = parse_exif_date(meta.get(key))
        if dt:
            return dt, "exif"
    # QuickTime/keys CreationDate carries an offset and is already local time
    dt = parse_exif_date(meta.get("CreationDate"))
    if dt:
        return dt, "quicktime"
    for key in ("MediaCreateDate", "TrackCreateDate"):
        dt = parse_exif_date(meta.get(key))
        if dt:
            return _utc_to_local(dt), "quicktime"
    dt = date_from_filename(filename)
    if dt:
        return dt, "filename"
    return datetime.fromtimestamp(mtime), "mtime"
