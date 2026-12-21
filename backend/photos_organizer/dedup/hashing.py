"""Hashing for duplicate detection: SHA-256 for files and pHash/dHash for images."""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from pathlib import Path

import imagehash
from PIL import Image
from sqlalchemy.orm import Session, sessionmaker

from photos_organizer.db.models import Asset, File
from photos_organizer.scanning.fs import long_path
from photos_organizer.scanning.images import load_image


def sha256_file(path: str | Path, chunk_size: int = 1024 * 1024) -> str:
    h = hashlib.sha256()
    with open(long_path(path), "rb") as fh:
        while chunk := fh.read(chunk_size):
            h.update(chunk)
    return h.hexdigest()


def hash_to_bytes(h: imagehash.ImageHash) -> bytes:
    """Convert an 8x8 ImageHash (64 bits) to 8 big-endian bytes."""
    val = int(str(h), 16)
    return val.to_bytes(8, "big")


def bytes_to_int(b: bytes) -> int:
    return int.from_bytes(b, "big")


def compute_image_hashes(img: Image.Image) -> tuple[bytes, bytes]:
    """Compute 64-bit pHash and dHash on a normalized 256px grayscale image."""
    norm = img.convert("L").resize((256, 256), Image.Resampling.LANCZOS)
    p = imagehash.phash(norm, hash_size=8)
    d = imagehash.dhash(norm, hash_size=8)
    return hash_to_bytes(p), hash_to_bytes(d)


def compute_file_hashes(
    sf: sessionmaker[Session],
    checkpoint: Callable[[], None] = lambda: None,
    on_progress: Callable[[int, int], None] = lambda d, t: None,
) -> int:
    """Compute SHA-256 for files that don't have one yet. Idempotent."""
    with sf() as s:
        todo = [
            (f.id, f.path)
            for f in s.query(File).filter(File.sha256.is_(None), File.kind != "sidecar")
        ]
    done = 0
    if todo:
        on_progress(0, len(todo))
    for fid, path in todo:
        checkpoint()
        try:
            digest = sha256_file(path)
        except OSError:
            done += 1
            continue
        with sf() as s:
            row = s.get(File, fid)
            if row is not None:
                row.sha256 = digest
                s.commit()
        done += 1
        if done % 5 == 0 or done == len(todo):
            on_progress(done, len(todo))
    return done


def compute_asset_perceptual_hashes(
    sf: sessionmaker[Session],
    checkpoint: Callable[[], None] = lambda: None,
    on_progress: Callable[[int, int], None] = lambda d, t: None,
) -> int:
    """Compute pHash/dHash for photo/RAW assets missing them. Idempotent."""
    from photos_organizer.dedup.video_hash import compute_video_hashes

    with sf() as s:
        assets = s.query(Asset).filter(Asset.phash.is_(None)).all()
        todo: list[tuple[int, str, list[tuple[str, str]]]] = []
        for a in assets:
            files = s.query(File).filter(File.asset_id == a.id, File.kind != "sidecar").all()
            files.sort(key=lambda f: {"photo": 0, "raw": 1, "video": 2}.get(f.kind, 3))
            if files:
                todo.append((a.id, a.media_kind, [(f.path, f.kind) for f in files]))

    done = 0
    if todo:
        on_progress(0, len(todo))
    for aid, media_kind, candidates in todo:
        checkpoint()
        ph: bytes | None = None
        dh: bytes | None = None
        if media_kind == "video":
            for path, _ in candidates:
                try:
                    ph, dh = compute_video_hashes(path)
                    break
                except Exception:  # noqa: BLE001
                    continue
        else:
            for path, kind in candidates:
                try:
                    img = load_image(path, kind)
                    ph, dh = compute_image_hashes(img)
                    break
                except Exception:  # noqa: BLE001
                    continue
        if ph is not None and dh is not None:
            with sf() as s:
                row = s.get(Asset, aid)
                if row is not None:
                    row.phash, row.dhash = ph, dh
                    s.commit()
        done += 1
        if done % 5 == 0 or done == len(todo):
            on_progress(done, len(todo))
    return done
