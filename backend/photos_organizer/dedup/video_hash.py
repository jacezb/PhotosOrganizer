"""Video keyframe perceptual hashing for detecting re-encoded or resized videos."""

from __future__ import annotations

import cv2
import imagehash
from PIL import Image

from photos_organizer.scanning.fs import long_path

KEYFRAME_POSITIONS = (0.1, 0.3, 0.5, 0.7, 0.9)


def extract_keyframe_hashes(path: str) -> list[int]:
    """Return 64-bit pHashes (as ints) for 5 keyframes across the video."""
    cap = cv2.VideoCapture(long_path(path))
    hashes: list[int] = []
    try:
        total = cap.get(cv2.CAP_PROP_FRAME_COUNT)
        for pos in KEYFRAME_POSITIONS:
            if total and total > 0:
                cap.set(cv2.CAP_PROP_POS_FRAMES, max(0, int(total * pos)))
            ok, frame = cap.read()
            if not ok:
                continue
            img = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
            norm = img.convert("L").resize((256, 256), Image.Resampling.LANCZOS)
            h = imagehash.phash(norm, hash_size=8)
            hashes.append(int(str(h), 16))
    finally:
        cap.release()
    if not hashes:
        raise ValueError(f"no frames readable in video: {path}")
    return hashes


def _majority_hash(hashes: list[int]) -> int:
    """Bitwise majority vote across keyframe hashes -> single 64-bit summary hash."""
    out = 0
    threshold = len(hashes) / 2.0
    for bit in range(64):
        ones = sum((h >> bit) & 1 for h in hashes)
        if ones > threshold:
            out |= 1 << bit
    return out


def compute_video_hashes(path: str) -> tuple[bytes, bytes]:
    """Return (summary_phash_bytes, packed_keyframes_bytes)."""
    khashes = extract_keyframe_hashes(path)
    summary = _majority_hash(khashes).to_bytes(8, "big")
    packed = b"".join(h.to_bytes(8, "big") for h in khashes)
    return summary, packed


def unpack_keyframe_hashes(data: bytes) -> list[int]:
    return [
        int.from_bytes(data[i : i + 8], "big")
        for i in range(0, len(data), 8)
        if len(data[i : i + 8]) == 8
    ]


def mean_keyframe_distance(a: bytes, b: bytes) -> float:
    ha, hb = unpack_keyframe_hashes(a), unpack_keyframe_hashes(b)
    n = min(len(ha), len(hb))
    if n == 0:
        return 64.0
    return sum((ha[i] ^ hb[i]).bit_count() for i in range(n)) / n
