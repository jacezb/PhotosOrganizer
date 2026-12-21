"""Generate a synthetic photo library for tests.

Layout (relative to root) and what each file is for:

    trip/IMG_20240712_101500.jpg       scene A, EXIF date + GPS (Krakow), camera Pentax K-1
    trip/IMG_20240712_101500_small.jpg resized copy of A (duplicate: resized)
    trip/IMG_20240712_101500.xmp       sidecar of A
    backup/A_copy.png                  PNG conversion of A, resized (different_resolution)
    backup/A_same_res.png              PNG conversion of A, same 1600x1200 (different_format)
    backup/A_recompressed.jpg          same 1600x1200, heavy JPEG compression (different_format)
    backup/A_bright_bw.jpg             same 1600x1200, brightness+contrast+B&W (graphical_adjusted)
    trip/IMG_20240712_113000.jpg       scene B, same day, same camera, NO GPS
    backup/B_exact.jpg                 byte-identical copy of B (exact_binary)
    trip/IMG_20240712_113000_crop.jpg  crop of B, same 4:3 aspect (NOT a duplicate)
    backup/B_flip.jpg                  horizontal flip of B (NOT a duplicate)
    other/20230501_120000_noexif.jpg   scene C, no EXIF, date in file name
    other/plain.jpg                    scene D, no EXIF, no date (mtime fallback)
    raw/IMGP0001.PEF + raw/IMGP0001.JPG scene E, RAW+JPEG pair (the .PEF is a TIFF stand-in)
    holiday/DSC_0001.jpg, DSC_0002.jpg scenes F, G: 2022-12-24 evening, no GPS (needs LLM)
    videos/clip_a.mp4, clip_a_reenc.mp4 same video, second one smaller (duplicate: re-encoded)
"""

from __future__ import annotations

import random
import shutil
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np
import piexif
from PIL import Image, ImageDraw, ImageEnhance, ImageOps

KRAKOW = (50.0614, 19.9372)
ROME = (41.9028, 12.4964)


def scene(seed: int, size: tuple[int, int] = (1600, 1200)) -> Image.Image:
    """Low-frequency synthetic scene: random colored blocks and discs (robust to resizing)."""
    rng = random.Random(seed)
    w, h = size
    img = Image.new("RGB", size, tuple(rng.randrange(256) for _ in range(3)))
    d = ImageDraw.Draw(img)
    for _ in range(9):
        x0, y0 = rng.randrange(w - 100), rng.randrange(h - 100)
        x1, y1 = x0 + rng.randrange(100, w // 2), y0 + rng.randrange(100, h // 2)
        color = tuple(rng.randrange(256) for _ in range(3))
        if rng.random() < 0.5:
            d.rectangle([x0, y0, x1, y1], fill=color)
        else:
            d.ellipse([x0, y0, x1, y1], fill=color)
    return img


def _dms(value: float) -> tuple[tuple[int, int], tuple[int, int], tuple[int, int]]:
    value = abs(value)
    deg = int(value)
    minutes = int((value - deg) * 60)
    sec = round(((value - deg) * 60 - minutes) * 60 * 10000)
    return (deg, 1), (minutes, 1), (sec, 10000)


def exif_bytes(
    when: datetime | None,
    gps: tuple[float, float] | None,
    make: str | None = "PENTAX",
    model: str | None = "PENTAX K-1",
) -> bytes:
    zeroth: dict[int, object] = {}
    exif: dict[int, object] = {}
    gps_ifd: dict[int, object] = {}
    if make:
        zeroth[piexif.ImageIFD.Make] = make
    if model:
        zeroth[piexif.ImageIFD.Model] = model
    if when:
        stamp = when.strftime("%Y:%m:%d %H:%M:%S")
        exif[piexif.ExifIFD.DateTimeOriginal] = stamp
        exif[piexif.ExifIFD.DateTimeDigitized] = stamp
    if gps:
        lat, lon = gps
        gps_ifd[piexif.GPSIFD.GPSLatitudeRef] = "N" if lat >= 0 else "S"
        gps_ifd[piexif.GPSIFD.GPSLatitude] = _dms(lat)
        gps_ifd[piexif.GPSIFD.GPSLongitudeRef] = "E" if lon >= 0 else "W"
        gps_ifd[piexif.GPSIFD.GPSLongitude] = _dms(lon)
    return piexif.dump({"0th": zeroth, "Exif": exif, "GPS": gps_ifd})


def save_jpeg(img: Image.Image, path: Path, exif: bytes | None = None, quality: int = 90) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if exif:
        img.save(path, "JPEG", quality=quality, exif=exif)
    else:
        img.save(path, "JPEG", quality=quality)


def save_video(path: Path, seed: int, size: tuple[int, int], frames: int = 30) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 10.0, size)
    scenes = [np.asarray(scene(seed + k, (640, 480))) for k in range(3)]
    for i in range(frames):
        frame = cv2.resize(scenes[i * 3 // frames], size)
        writer.write(cv2.cvtColor(frame, cv2.COLOR_RGB2BGR))
    writer.release()


def make_library(root: Path) -> dict[str, Path]:
    root.mkdir(parents=True, exist_ok=True)
    p: dict[str, Path] = {}
    cam = {"make": "PENTAX", "model": "PENTAX K-1"}

    a = scene(1)
    t_a = datetime(2024, 7, 12, 10, 15, 0)
    p["A"] = root / "trip" / "IMG_20240712_101500.jpg"
    save_jpeg(a, p["A"], exif_bytes(t_a, KRAKOW, **cam))
    p["A_small"] = root / "trip" / "IMG_20240712_101500_small.jpg"
    save_jpeg(
        a.resize((800, 600), Image.Resampling.LANCZOS), p["A_small"], exif_bytes(t_a, KRAKOW, **cam)
    )
    p["A_xmp"] = root / "trip" / "IMG_20240712_101500.xmp"
    p["A_xmp"].write_text("<x:xmpmeta xmlns:x='adobe:ns:meta/'/>", encoding="utf-8")
    p["A_png"] = root / "backup" / "A_copy.png"
    p["A_png"].parent.mkdir(parents=True, exist_ok=True)
    a.resize((1000, 750), Image.Resampling.LANCZOS).save(p["A_png"])
    p["A_png_same_res"] = root / "backup" / "A_same_res.png"
    a.save(p["A_png_same_res"])
    p["A_recompressed"] = root / "backup" / "A_recompressed.jpg"
    save_jpeg(a, p["A_recompressed"], None, quality=25)
    a_bw = ImageEnhance.Brightness(
        ImageEnhance.Contrast(ImageOps.grayscale(a)).enhance(1.4)
    ).enhance(1.25)
    p["A_bright_bw"] = root / "backup" / "A_bright_bw.jpg"
    save_jpeg(a_bw.convert("RGB"), p["A_bright_bw"], None, quality=90)

    b = scene(2)
    t_b = datetime(2024, 7, 12, 11, 30, 0)
    p["B"] = root / "trip" / "IMG_20240712_113000.jpg"
    save_jpeg(b, p["B"], exif_bytes(t_b, None, **cam))
    p["B_exact"] = root / "backup" / "B_exact.jpg"
    p["B_exact"].parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(p["B"], p["B_exact"])
    p["B_crop"] = root / "trip" / "IMG_20240712_113000_crop.jpg"
    save_jpeg(b.crop((300, 200, 1100, 800)), p["B_crop"], exif_bytes(t_b, None, **cam))
    p["B_flip"] = root / "backup" / "B_flip.jpg"
    save_jpeg(ImageOps.mirror(b), p["B_flip"], None, quality=90)

    p["C"] = root / "other" / "20230501_120000_noexif.jpg"
    save_jpeg(scene(3), p["C"])
    p["D"] = root / "other" / "plain.jpg"
    save_jpeg(scene(4), p["D"])

    e = scene(5)
    t_e = datetime(2023, 8, 1, 9, 0, 0)
    ex = exif_bytes(t_e, ROME, make="PENTAX", model="PENTAX K-3")
    p["E_jpg"] = root / "raw" / "IMGP0001.JPG"
    save_jpeg(e, p["E_jpg"], ex)
    p["E_pef"] = root / "raw" / "IMGP0001.PEF"
    e.save(p["E_pef"], format="TIFF", exif=ex)  # TIFF stand-in for a real PEF

    p["F"] = root / "holiday" / "DSC_0001.jpg"
    save_jpeg(
        scene(6),
        p["F"],
        exif_bytes(datetime(2022, 12, 24, 20, 0, 0), None, make="NIKON", model="D750"),
    )
    p["G"] = root / "holiday" / "DSC_0002.jpg"
    save_jpeg(
        scene(7),
        p["G"],
        exif_bytes(datetime(2022, 12, 24, 20, 30, 0), None, make="NIKON", model="D750"),
    )

    p["V"] = root / "videos" / "clip_a.mp4"
    save_video(p["V"], 10, (320, 240))
    p["V_reenc"] = root / "videos" / "clip_a_reenc.mp4"
    save_video(p["V_reenc"], 10, (160, 120))
    return p
