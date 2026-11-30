"""Offline reverse geocoding (reverse_geocoder + pycountry) with English place names."""

from __future__ import annotations

from dataclasses import dataclass

import pycountry
import reverse_geocoder as rg


@dataclass(frozen=True)
class GeoPlace:
    country: str | None
    region: str | None
    city: str | None
    district: str | None = None
    landmark: str | None = None
    natural_area: str | None = None


def country_name_en(code: str | None) -> str | None:
    if not code:
        return None
    c = pycountry.countries.get(alpha_2=code.upper())
    if c is None:
        return code.upper()
    return str(getattr(c, "common_name", None) or c.name)


def reverse_geocode_batch(coords: list[tuple[float, float]]) -> list[GeoPlace]:
    """Batch offline reverse geocoding returning English country/region/city."""
    if not coords:
        return []
    # reverse_geocoder uses a global KD-tree; mode=1 avoids multiprocessing spawn issues on Windows
    hits = rg.search(coords, mode=1)
    out: list[GeoPlace] = []
    for h in hits:
        cc = h.get("cc") or ""
        out.append(
            GeoPlace(
                country=country_name_en(cc),
                region=(h.get("admin1") or "").strip() or None,
                city=(h.get("name") or "").strip() or None,
            )
        )
    return out
