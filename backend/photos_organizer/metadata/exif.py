"""Metadata extraction with exiftool (photos, RAW incl. PEF, videos)."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
from collections.abc import Iterable
from pathlib import Path
from typing import Any

FIELDS = [
    "DateTimeOriginal",
    "OffsetTimeOriginal",
    "CreateDate",
    "ModifyDate",
    "MediaCreateDate",
    "TrackCreateDate",
    "CreationDate",
    "GPSLatitude",
    "GPSLongitude",
    "GPSCoordinates",
    "Make",
    "Model",
    "ImageWidth",
    "ImageHeight",
    "ExifImageWidth",
    "ExifImageHeight",
    "SourceImageWidth",
    "SourceImageHeight",
    "Orientation",
    "Duration",
    "ContentIdentifier",
    "FileType",
]


class ExifToolError(RuntimeError):
    pass


def find_exiftool(configured: Path | None = None) -> str:
    candidates: list[str] = []
    if configured:
        candidates.append(str(configured))
    env = os.environ.get("EXIFTOOL_PATH")
    if env:
        candidates.append(env)
    here = Path(__file__).resolve()
    for parent in here.parents:
        tools = parent / "tools"
        if tools.is_dir():
            candidates += [str(p) for p in sorted(tools.glob("exiftool*/exiftool.exe"))]
            candidates += [str(p) for p in sorted(tools.glob("exiftool*/exiftool"))]
            break
    which = shutil.which("exiftool")
    if which:
        candidates.append(which)
    for c in candidates:
        if Path(c).is_file():
            return c
    raise ExifToolError("exiftool not found. Set exiftool_path or put it in tools/exiftool-*/")


def parse_iso6709(value: str) -> tuple[float, float] | None:
    """Parse QuickTime GPSCoordinates like '+50.0614+019.9372+200.000/'."""
    m = re.match(r"^([+-]\d+(?:\.\d+)?)([+-]\d+(?:\.\d+)?)", value.strip())
    if not m:
        return None
    return float(m.group(1)), float(m.group(2))


def valid_gps(lat: Any, lon: Any) -> tuple[float, float] | None:
    try:
        la, lo = float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    if not (-90 <= la <= 90 and -180 <= lo <= 180):
        return None
    if abs(la) < 1e-6 and abs(lo) < 1e-6:  # (0, 0) means "no fix" in many cameras
        return None
    return la, lo


def extract_gps(meta: dict[str, Any]) -> tuple[float, float] | None:
    got = valid_gps(meta.get("GPSLatitude"), meta.get("GPSLongitude"))
    if got:
        return got
    coords = meta.get("GPSCoordinates")
    if isinstance(coords, str):
        parsed = parse_iso6709(coords)
        if parsed:
            return valid_gps(*parsed)
    return None


def read_metadata(
    paths: Iterable[str], exiftool: str, batch: int = 100
) -> dict[str, dict[str, Any]]:
    """Return {path: metadata} using exiftool in batches (numeric values, UTF-8 file names)."""
    result: dict[str, dict[str, Any]] = {}
    plist = list(paths)
    for i in range(0, len(plist), batch):
        chunk = plist[i : i + batch]
        with tempfile.NamedTemporaryFile("w", suffix=".args", delete=False, encoding="utf-8") as f:
            f.write("\n".join(chunk))
            args_file = f.name
        try:
            cmd = [
                exiftool,
                "-j",
                "-n",
                "-q",
                "-m",
                "-charset",
                "filename=utf8",
                "-charset",
                "exif=utf8",
            ]
            cmd += [f"-{tag}" for tag in FIELDS]
            cmd += ["-@", args_file]
            proc = subprocess.run(cmd, capture_output=True, check=False)
        finally:
            os.unlink(args_file)
        if proc.returncode not in (0, 1) and not proc.stdout:
            raise ExifToolError(proc.stderr.decode("utf-8", "replace")[:500])
        if proc.stdout.strip():
            for item in json.loads(proc.stdout.decode("utf-8", "replace")):
                src = item.pop("SourceFile", None)
                if src is not None:
                    result[_match_path(src, chunk)] = item
    return result


def _match_path(source_file: str, chunk: list[str]) -> str:
    norm = os.path.normcase(os.path.normpath(source_file))
    for c in chunk:
        if os.path.normcase(os.path.normpath(c)) == norm:
            return c
    return source_file
