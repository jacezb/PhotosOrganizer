"""Unit tests for visual signature comparison (graphical vs geometrical edits)."""

from __future__ import annotations

from PIL import Image, ImageDraw, ImageEnhance, ImageOps

from photos_organizer.dedup.compare import compare_signatures, compute_signature
from tests.fixtures.make_library import scene


def test_graphical_edits_keep_high_geometry_similarity() -> None:
    orig = scene(42)
    sig_orig = compute_signature(orig)

    # Resized copy: high geometry similarity, low RGB MAE
    resized = orig.resize((800, 600))
    geom, mae = compare_signatures(sig_orig, compute_signature(resized))
    assert geom >= 0.85 and mae < 8.0

    # Graphical edit (brightness + contrast + grayscale): high geometry similarity, high RGB MAE
    bw = ImageEnhance.Brightness(
        ImageEnhance.Contrast(ImageOps.grayscale(orig)).enhance(1.5)
    ).enhance(1.3)
    geom_bw, mae_bw = compare_signatures(sig_orig, compute_signature(bw.convert("RGB")))
    assert geom_bw >= 0.65 and mae_bw > 12.0


def test_different_scenes_with_similar_lighting_are_rejected() -> None:
    # Two different scenes both with bright sky on top and dark ground on bottom
    im1 = Image.new("RGB", (800, 600), (200, 220, 255))
    d1 = ImageDraw.Draw(im1)
    d1.rectangle([0, 300, 800, 600], fill=(40, 50, 30))
    d1.rectangle([100, 200, 220, 450], fill=(120, 80, 60))

    im2 = Image.new("RGB", (800, 600), (200, 220, 255))
    d2 = ImageDraw.Draw(im2)
    d2.rectangle([0, 300, 800, 600], fill=(40, 50, 30))
    d2.ellipse([500, 180, 700, 480], fill=(90, 110, 140))

    geom, _ = compare_signatures(compute_signature(im1), compute_signature(im2))
    assert geom < 0.65


def test_geometrical_edits_are_rejected() -> None:
    orig = scene(42)
    sig_orig = compute_signature(orig)

    # Same 4:3 aspect ratio crop
    cropped = orig.crop((300, 225, 1100, 825))
    geom_crop, _ = compare_signatures(sig_orig, compute_signature(cropped))
    assert geom_crop < 0.65

    # Horizontal flip
    flipped = ImageOps.mirror(orig)
    geom_flip, _ = compare_signatures(sig_orig, compute_signature(flipped))
    assert geom_flip < 0.65
