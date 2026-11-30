"""Optional online Nominatim reverse geocoding with DB cache and 1 req/s rate limit."""

from __future__ import annotations

import json
import time

import httpx
from sqlalchemy.orm import Session, sessionmaker

from photos_organizer.db.models import GeocodeCache
from photos_organizer.geo.reverse import GeoPlace


def grid_key(lat: float, lon: float) -> str:
    """Round to 3 decimal places (~110 m grid) so nearby photos share one cached lookup."""
    return f"{round(lat, 3):.3f},{round(lon, 3):.3f}"


class NominatimClient:
    def __init__(
        self,
        sf: sessionmaker[Session],
        *,
        user_agent: str = "PhotosOrganizer/0.1 (local-desktop-app)",
        min_interval_s: float = 1.05,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._sf = sf
        self._ua = user_agent
        self._min_interval = min_interval_s
        self._last_call = 0.0
        self._transport = transport

    def lookup(self, lat: float, lon: float) -> GeoPlace | None:
        key = grid_key(lat, lon)
        with self._sf() as s:
            cached = s.get(GeocodeCache, key)
            if cached is not None:
                data = json.loads(cached.json)
                return _parse_nominatim(data)

        wait = self._min_interval - (time.monotonic() - self._last_call)
        if wait > 0:
            time.sleep(wait)
        self._last_call = time.monotonic()

        with httpx.Client(
            headers={"User-Agent": self._ua, "Accept-Language": "en"},
            timeout=10.0,
            transport=self._transport,
        ) as client:
            r = client.get(
                "https://nominatim.openstreetmap.org/reverse",
                params={
                    "format": "jsonv2",
                    "lat": lat,
                    "lon": lon,
                    "zoom": 16,
                    "addressdetails": 1,
                },
            )
            if r.status_code != 200:
                return None
            payload = r.json()

        with self._sf() as s:
            if s.get(GeocodeCache, key) is None:
                s.add(GeocodeCache(grid_key=key, json=json.dumps(payload)))
                s.commit()
        return _parse_nominatim(payload)


def _parse_nominatim(payload: dict[str, object]) -> GeoPlace:
    addr = payload.get("address")
    if not isinstance(addr, dict):
        addr = {}
    country = _first_str(addr, "country")
    region = _first_str(addr, "state", "region", "province")
    city = _first_str(addr, "city", "town", "village", "municipality")
    district = _first_str(addr, "suburb", "city_district", "quarter", "neighbourhood")
    landmark = _first_str(addr, "tourism", "historic", "amenity", "building")
    natural_area = _first_str(addr, "natural", "leisure", "park", "national_park")
    return GeoPlace(
        country=country,
        region=region,
        city=city,
        district=district,
        landmark=landmark,
        natural_area=natural_area,
    )


def _first_str(d: dict[str, object], *keys: str) -> str | None:
    for k in keys:
        v = d.get(k)
        if isinstance(v, str) and v.strip():
            return v.strip()
    return None
