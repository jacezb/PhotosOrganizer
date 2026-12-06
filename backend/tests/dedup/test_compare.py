"""Unit tests for visual signature comparison (graphical vs geometrical edits)."""

from __future__ import annotations

from PIL import ImageEnhance, ImageOps

from photos_organizer.dedup.compare import compare_signatures, compute_signature
from tests.fixtures.make_library import scene


def test_graphical_edits_keep_high_geometry_similarity() -> None:
    orig = scene(42)
    sig_orig = compute_signature(orig)

    # Resized copy: high geometry similarity, low RGB MAE
    resized = orig.resize((800, 600))
    geom, mae = compare_signatures(sig_orig, compute_signature(resized))
    assert geom >= 0.90 and mae < 8.0

    # Graphical edit (brightness + contrast + grayscale): high geometry similarity, high RGB MAE
    bw = ImageEnhance.Brightness(
        ImageEnhance.Contrast(ImageOps.grayscale(orig)).enhance(1.5)
    ).enhance(1.3)
    geom_bw, mae_bw = compare_signatures(sig_orig, compute_signature(bw.convert("RGB")))
    assert geom_bw >= 0.75 and mae_bw > 12.0


def test_geometrical_edits_are_rejected() -> None:
    orig = scene(42)
    sig_orig = compute_signature(orig)

    # Same 4:3 aspect ratio crop
    cropped = orig.crop((300, 225, 1100, 825))
    geom_crop, _ = compare_signatures(sig_orig, compute_signature(cropped))
    assert geom_crop < 0.75

    # Horizontal flip
    flipped = ImageOps.mirror(orig)
    geom_flip, _ = compare_signatures(sig_orig, compute_signature(flipped))
    assert geom_flip < 0.75
