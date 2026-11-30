"""Select 1-3 sharp, diverse representative assets from an EventGroup for LLM analysis."""

from __future__ import annotations

import cv2
import numpy as np
from PIL import Image

from photos_organizer.db.models import Asset, File
from photos_organizer.dedup.bktree import hamming
from photos_organizer.dedup.hashing import bytes_to_int
from photos_organizer.scanning.images import load_image


def sharpness_score(img: Image.Image) -> float:
    """Laplacian variance on a downscaled grayscale image (higher = sharper)."""
    small = img.convert("L").resize((256, 256))
    arr = np.asarray(small, dtype=np.float32)
    lap = cv2.Laplacian(arr, cv2.CV_32F)
    return float(lap.var())


def pick_representatives(
    members: list[tuple[Asset, list[File]]],
    k: int = 3,
) -> list[tuple[Asset, list[File]]]:
    """Pick up to k representatives spread across time, sharp, and not near-duplicates."""
    if len(members) <= k:
        return members

    ordered = sorted(
        members,
        key=lambda pair: (pair[0].taken_at.timestamp() if pair[0].taken_at else 0.0, pair[0].id),
    )

    # Candidate bucket positions: start, middle, end (or evenly spaced)
    n = len(ordered)
    chosen: list[tuple[Asset, list[File]]] = []
    chosen_hashes: list[int] = []

    # Divide into k roughly equal time slices and pick the sharpest/widest in each
    for s_idx in range(k):
        lo = (s_idx * n) // k
        hi = ((s_idx + 1) * n) // k
        bucket = ordered[lo:hi] or ordered
        scored: list[tuple[float, tuple[Asset, list[File]]]] = []
        for pair in bucket:
            a, files = pair
            if a.phash and any(hamming(bytes_to_int(a.phash), ch) <= 6 for ch in chosen_hashes):
                continue
            landscape_bonus = 1.25 if (a.width and a.height and a.width >= a.height) else 1.0
            sharp = 1.0
            for f in files:
                if f.kind != "sidecar":
                    try:
                        sharp = max(1.0, sharpness_score(load_image(f.path, f.kind)))
                        break
                    except Exception:  # noqa: BLE001
                        continue
            scored.append((sharp * landscape_bonus, pair))
        if not scored:
            scored = [(1.0, bucket[0])]
        scored.sort(key=lambda x: x[0], reverse=True)
        best = scored[0][1]
        chosen.append(best)
        if best[0].phash:
            chosen_hashes.append(bytes_to_int(best[0].phash))

    return chosen
