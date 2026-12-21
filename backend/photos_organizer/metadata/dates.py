"""Date resolution: EXIF → QuickTime → filename pattern → folder path → file mtime."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any

_EXIF_RE = re.compile(r"^(\d{4}):(\d{2}):(\d{2})[ T](\d{2}):(\d{2}):(\d{2})")

_FILENAME_YMD_HMS = [
    # IMG_20240712_153012, PXL_20240712_153012345, VID_20240712_153012, 20240712_153012
    re.compile(r"(?<!\d)(20\d{2}|19\d{2})(\d{2})(\d{2})[_-]?(\d{2})(\d{2})(\d{2})"),
    # 2024-07-12 15.30.12 / 2024-07-12_15-30-12 / WhatsApp Image 2024-07-12 at 15.30.12
    re.compile(
        r"(20\d{2}|19\d{2})[-_.](\d{2})[-_.](\d{2})(?:[ _T]|\s+at\s+)(\d{2})[.\-_:](\d{2})[.\-_:](\d{2})"
    ),
]

# Full date patterns (used for both filenames and path segments)
_YMD_SEP_RE = re.compile(r"(?<!\d)(20\d{2}|19\d{2})[-_.\s](\d{1,2})[-_.\s](\d{1,2})(?!\d)")
_YMD_COMPACT_RE = re.compile(r"(?<!\d)(20\d{2}|19\d{2})(\d{2})(\d{2})(?!\d)")
_DMY_SEP_RE = re.compile(r"(?<!\d)(\d{1,2})[-_.](\d{1,2})[-_.](20\d{2}|19\d{2})(?!\d)")
_DMY_COMPACT_RE = re.compile(r"(?<!\d)(\d{2})(\d{2})(20\d{2}|19\d{2})(?!\d)")
# 2-digit year with explicit separators (e.g. "Cor 05-04-07 001.jpg" -> 2007-04-05)
_DMY_SHORT_RE = re.compile(r"(?<!\d)(\d{2})[-.](\d{2})[-.](\d{2})(?!\d)")

# Year + month patterns for path segments
_YM_SEP_RE = re.compile(r"(?<!\d)(20\d{2}|19\d{2})[-_.\s](\d{1,2})(?!\d)")
_MY_SEP_RE = re.compile(r"(?<!\d)(\d{1,2})[-_.](20\d{2}|19\d{2})(?!\d)")

# Cross-segment helpers
_PURE_MONTH_RE = re.compile(r"^(\d{1,2})$")
# Pentax/DCF folder like "100_2007" -> day=20, month=07
_DCF_DDMM_RE = re.compile(r"^\d{3}_(\d{2})(\d{2})$")

# Year-only in a folder segment (reject camera prefixes like IMG_2048, DSC02010, DSCF2015)
_CAMERA_PREFIX_RE = re.compile(r"^(?:img|dsc|dscf|dscn|p|pxl|vid|mov|mvi)[_-]?\d+$", re.IGNORECASE)
_YEAR_RE = re.compile(r"(?<!\d)(20\d{2}|19\d{2})(?!\d)")

_MONTH_NAMES: dict[str, int] = {
    # English
    "january": 1,
    "jan": 1,
    "february": 2,
    "feb": 2,
    "march": 3,
    "mar": 3,
    "april": 4,
    "apr": 4,
    "may": 5,
    "june": 6,
    "jun": 6,
    "july": 7,
    "jul": 7,
    "august": 8,
    "aug": 8,
    "september": 9,
    "sep": 9,
    "sept": 9,
    "october": 10,
    "oct": 10,
    "november": 11,
    "nov": 11,
    "december": 12,
    "dec": 12,
    # Polish (with and without diacritics)
    "styczen": 1,
    "styczeń": 1,
    "stycznia": 1,
    "luty": 2,
    "lutego": 2,
    "marzec": 3,
    "marca": 3,
    "kwiecien": 4,
    "kwiecień": 4,
    "kwietnia": 4,
    "maj": 5,
    "maja": 5,
    "czerwiec": 6,
    "czerwca": 6,
    "lipiec": 7,
    "lipca": 7,
    "sierpien": 8,
    "sierpień": 8,
    "sierpnia": 8,
    "wrzesien": 9,
    "wrzesień": 9,
    "wrzesnia": 9,
    "września": 9,
    "pazdziernik": 10,
    "październik": 10,
    "pazdziernika": 10,
    "października": 10,
    "listopad": 11,
    "listopada": 11,
    "grudzien": 12,
    "grudzień": 12,
    "grudnia": 12,
}

_WORD_RE = re.compile(r"[a-zA-ZąćęłńóśźżĄĆĘŁŃÓŚŹŻ]+")


def _max_year() -> int:
    return datetime.now().year + 1


def _valid_date(y: int, m: int, d: int, h: int = 0, mi: int = 0, s: int = 0) -> datetime | None:
    if not (1970 <= y <= _max_year()):
        return None
    try:
        return datetime(y, m, d, h, mi, s)
    except ValueError:
        return None


def _expand_two_digit_year(yy: int) -> int | None:
    cur_yy = datetime.now().year % 100
    if 0 <= yy <= cur_yy + 1:
        return 2000 + yy
    if 70 <= yy <= 99:
        return 1900 + yy
    return None


def _full_date_from_text(text: str, allow_short_year: bool = False) -> datetime | None:
    for pat in _FILENAME_YMD_HMS:
        m = pat.search(text)
        if m:
            y, mo, d, h, mi, s = (int(x) for x in m.groups())
            dt = _valid_date(y, mo, d, h, mi, s)
            if dt and dt.year >= 1990:
                return dt

    m = _YMD_SEP_RE.search(text)
    if m:
        dt = _valid_date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        if dt:
            return dt

    m = _YMD_COMPACT_RE.search(text)
    if m:
        dt = _valid_date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        if dt and dt.year >= 1990:
            return dt

    m = _DMY_SEP_RE.search(text)
    if m:
        dt = _valid_date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
        if dt:
            return dt

    m = _DMY_COMPACT_RE.search(text)
    if m:
        dt = _valid_date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
        if dt and dt.year >= 1990:
            return dt

    if allow_short_year:
        m = _DMY_SHORT_RE.search(text)
        if m:
            d, mo, yy = int(m.group(1)), int(m.group(2)), int(m.group(3))
            y_opt = _expand_two_digit_year(yy)
            if y_opt is not None:
                dt = _valid_date(y_opt, mo, d)
                if dt:
                    return dt
    return None


def _month_from_words(text: str) -> int | None:
    for w in _WORD_RE.findall(text.lower()):
        if w in _MONTH_NAMES:
            return _MONTH_NAMES[w]
    return None


def _year_month_from_segment(seg: str) -> datetime | None:
    m = _YM_SEP_RE.search(seg)
    if m:
        dt = _valid_date(int(m.group(1)), int(m.group(2)), 1)
        if dt:
            return dt

    m = _MY_SEP_RE.search(seg)
    if m:
        dt = _valid_date(int(m.group(2)), int(m.group(1)), 1)
        if dt:
            return dt

    y_opt = _year_from_segment(seg)
    mo_opt = _month_from_words(seg)
    if y_opt is not None and mo_opt is not None:
        return _valid_date(y_opt, mo_opt, 1)
    return None


def _year_from_segment(seg: str) -> int | None:
    if _CAMERA_PREFIX_RE.match(seg.strip()):
        return None
    for m in _YEAR_RE.finditer(seg):
        y = int(m.group(1))
        if 1970 <= y <= _max_year():
            return y
    return None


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
    if _CAMERA_PREFIX_RE.match(name.rsplit(".", 1)[0]):
        return None
    return _full_date_from_text(name, allow_short_year=True)


def date_from_path(rel_dir: str) -> datetime | None:
    """Extract the most specific meaningful date from a relative source directory path."""
    if not rel_dir:
        return None
    parts = [p.strip() for p in rel_dir.replace("\\", "/").split("/") if p.strip()]
    if not parts:
        return None

    # 1. Full date in any segment (deepest first)
    for seg in reversed(parts):
        dt = _full_date_from_text(seg, allow_short_year=False)
        if dt:
            return dt

    # 2. Cross-segment: DCF child "100_DDMM" (e.g. BergamoComo2018/100_2007) + ancestor year
    for idx in range(len(parts) - 1, 0, -1):
        m_dcf = _DCF_DDMM_RE.match(parts[idx])
        if m_dcf:
            day, month = int(m_dcf.group(1)), int(m_dcf.group(2))
            for anc in reversed(parts[:idx]):
                y = _year_from_segment(anc)
                if y is not None:
                    dt = _valid_date(y, month, day)
                    if dt:
                        return dt

    # 3. Year + month in any segment (deepest first)
    for seg in reversed(parts):
        dt = _year_month_from_segment(seg)
        if dt:
            return dt

    # 4. Cross-segment: pure month child (e.g. "2018/07") or month-name child + ancestor year
    for idx in range(len(parts) - 1, 0, -1):
        seg = parts[idx]
        m_mo = _PURE_MONTH_RE.match(seg)
        mo = int(m_mo.group(1)) if m_mo else _month_from_words(seg)
        if mo is not None and 1 <= mo <= 12:
            for anc in reversed(parts[:idx]):
                y = _year_from_segment(anc)
                if y is not None:
                    dt = _valid_date(y, mo, 1)
                    if dt:
                        return dt

    # 5. Year only in any segment (deepest first)
    for seg in reversed(parts):
        y = _year_from_segment(seg)
        if y is not None:
            return _valid_date(y, 1, 1)

    return None


def _utc_to_local(dt: datetime) -> datetime:
    """QuickTime dates are UTC; convert to the machine's local time."""
    return dt.replace(tzinfo=UTC).astimezone().replace(tzinfo=None)


def resolve_date(
    meta: dict[str, Any],
    filename: str,
    mtime: float,
    rel_dir: str = "",
) -> tuple[datetime, str]:
    """Return (naive local datetime, source).

    Priority: ``exif`` → ``quicktime`` → ``filename`` → ``path`` → ``mtime``.
    """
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
    if rel_dir:
        dt = date_from_path(rel_dir)
        if dt:
            return dt, "path"
    return datetime.fromtimestamp(mtime), "mtime"
