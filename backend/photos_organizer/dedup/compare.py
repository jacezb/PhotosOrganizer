"""Visual signature comparison: separates graphical edits from geometrical edits."""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np
from PIL import Image


@dataclass(frozen=True)
class ImageSignature:
    """Compact 64x64 visual signature for fast pair comparison."""

    rgb: np.ndarray  # shape (64, 64, 3), uint8
    gray_norm: np.ndarray  # shape (64, 64), float32 zero-mean unit-norm
    edges_norm: np.ndarray  # shape (64, 64), float32 zero-mean unit-norm


def _z_normalize(arr: np.ndarray) -> np.ndarray:
    f = arr.astype(np.float32)
    f = f - f.mean()
    norm = float(np.linalg.norm(f))
    if norm < 1e-6:
        return np.zeros_like(f, dtype=np.float32)
    return f / norm


def compute_signature(img: Image.Image) -> ImageSignature:
    """Build a 64x64 RGB + ZNCC + Sobel edge signature from an oriented RGB image."""
    small = img.convert("RGB").resize((64, 64), Image.Resampling.LANCZOS)
    rgb = np.asarray(small, dtype=np.uint8)
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY).astype(np.float32)
    gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
    edges = np.hypot(gx, gy)
    return ImageSignature(
        rgb=rgb,
        gray_norm=_z_normalize(gray),
        edges_norm=_z_normalize(edges),
    )


def compare_signatures(a: ImageSignature, b: ImageSignature) -> tuple[float, float]:
    """Return (geometry_similarity, rgb_mae).

    - geometry_similarity in [-1, 1]: min(grayscale ZNCC, Sobel edge correlation).
      Both overall luminance layout AND structural edges must align at the same (x, y)
      coordinates. Graphical edits (brightness, contrast, B&W, filters) preserve both;
      different photos with similar coarse lighting (e.g. sky over ground) fail edge
      correlation, and crops/flips fail both.
    - rgb_mae in [0, 255]: mean absolute pixel difference across RGB channels.
      Low (< ~12) for format conversion, recompression, or resizing; higher for color/exposure edits.
    """
    zncc = float(np.sum(a.gray_norm * b.gray_norm))
    edge_corr = float(np.sum(a.edges_norm * b.edges_norm))
    geom_sim = min(zncc, edge_corr)
    rgb_mae = float(np.mean(np.abs(a.rgb.astype(np.float32) - b.rgb.astype(np.float32))))
    return geom_sim, rgb_mae
