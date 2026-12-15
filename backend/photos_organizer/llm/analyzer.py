"""Selective LLM analysis pipeline with EXIF-stripped downscaling, caching, and budget."""

from __future__ import annotations

import asyncio
import hashlib
import io
import json
from collections.abc import Callable

from sqlalchemy.orm import Session, sessionmaker

from photos_organizer.config import Settings
from photos_organizer.db.models import Asset, Description, EventGroup, File, LlmResult
from photos_organizer.dedup.rules import excluded_duplicate_asset_ids
from photos_organizer.events.naming import (
    deduplicate_group_name,
    is_auto_fallback_name,
    location_group_name,
)
from photos_organizer.events.representatives import pick_representatives
from photos_organizer.llm.base import LocationGuess, VisionProvider
from photos_organizer.scanning.images import load_image


def prepare_llm_jpeg(path: str, kind: str, max_px: int = 1024) -> bytes:
    """Load oriented image, downscale to max_px, and encode as EXIF-stripped JPEG."""
    img = load_image(path, kind)
    img.thumbnail((max_px, max_px))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=85)
    return buf.getvalue()


def estimate_llm_cost(sf: sessionmaker[Session], settings: Settings) -> dict[str, int | str]:
    with sf() as s:
        pending = s.query(EventGroup).filter(EventGroup.status == "llm_pending").count()
    capped = min(pending, settings.llm.max_requests_per_run)
    return {
        "pending_groups": pending,
        "requests_planned": capped,
        "max_requests_per_run": settings.llm.max_requests_per_run,
        "provider": settings.llm.provider,
        "model": settings.llm.model,
    }


def _apply_guess(s: Session, grp: EventGroup, guess: LocationGuess, min_confidence: float) -> None:
    place = guess.landmark or guess.district or guess.natural_area
    loc = {
        "country": guess.country,
        "region": guess.region,
        "city": guess.city,
        "place": place,
        "district": guess.district,
        "landmark": guess.landmark,
        "natural_area": guess.natural_area,
        "scene_description": guess.scene_description,
        "tags": guess.tags,
        "confidence": guess.confidence,
        "reasoning": guess.reasoning,
    }
    grp.location_json = json.dumps(loc)
    grp.status = "review" if guess.confidence < min_confidence else "llm_done"
    if is_auto_fallback_name(grp.name, start=grp.start, group_id=grp.id):
        candidate = location_group_name(loc, start=grp.start, group_id=grp.id)
        grp.name = deduplicate_group_name(s, candidate, exclude_id=grp.id)

    desc_text = guess.scene_description
    if guess.tags:
        desc_text = f"{desc_text} ({', '.join(guess.tags)})"

    for a in s.query(Asset).filter(Asset.event_group_id == grp.id).all():
        if a.loc_source != "manual":
            a.country = guess.country
            a.region = guess.region
            a.city = guess.city
            a.place = place
            a.loc_source = "llm"
        existing = s.get(Description, a.id)
        if existing is None:
            s.add(Description(asset_id=a.id, text=desc_text, origin="llm"))
        elif existing.origin != "manual":
            existing.text = desc_text
            existing.origin = "llm"


def _prepare_group_images(
    sf: sessionmaker[Session],
    group_id: int,
    settings: Settings,
    *,
    num_reps: int | None,
    bypass_cache: bool,
) -> tuple[list[bytes], dict[str, object], str, LocationGuess | None]:
    """Load group hints/images and check cache synchronously (runs in worker thread)."""
    with sf() as s:
        grp = s.get(EventGroup, group_id)
        if grp is None:
            raise KeyError(group_id)
        excluded_ids = excluded_duplicate_asset_ids(s)
        members = [
            (a, s.query(File).filter(File.asset_id == a.id).all())
            for a in s.query(Asset).filter(Asset.event_group_id == group_id).all()
            if a.id not in excluded_ids
        ]
        prev_grp = (
            s.query(EventGroup)
            .filter(EventGroup.id < group_id, EventGroup.location_json.isnot(None))
            .order_by(EventGroup.id.desc())
            .first()
        )
        prev_hint = prev_grp.location_json if prev_grp else None
        hints: dict[str, object] = {
            "date": grp.start.strftime("%Y-%m-%d") if grp.start else None,
            "folder_name": grp.name,
            "previous_group_location": prev_hint,
        }

    reps = pick_representatives(members, k=num_reps or settings.llm.representatives_per_group)
    images: list[bytes] = []
    for _a, files in reps:
        for f in sorted(files, key=lambda x: {"photo": 0, "raw": 1, "video": 2}.get(x.kind, 3)):
            if f.kind == "sidecar":
                continue
            try:
                images.append(prepare_llm_jpeg(f.path, f.kind, settings.llm.image_max_px))
                break
            except Exception:  # noqa: BLE001
                continue
    if not images:
        raise ValueError(f"No readable images in event group {group_id}")

    cache_key = hashlib.sha256(b"".join(images)).hexdigest()
    if not bypass_cache:
        with sf() as s:
            cached = (
                s.query(LlmResult)
                .filter(LlmResult.image_sha256 == cache_key)
                .order_by(LlmResult.id.desc())
                .first()
            )
            if cached is not None:
                guess = LocationGuess.model_validate_json(cached.json)
                grp = s.get(EventGroup, group_id)
                assert grp is not None
                _apply_guess(s, grp, guess, settings.llm.min_confidence)
                s.commit()
                return images, hints, cache_key, guess

    return images, hints, cache_key, None


def _save_group_guess(
    sf: sessionmaker[Session],
    group_id: int,
    provider_name: str,
    provider_model: str,
    guess: LocationGuess,
    cache_key: str,
    min_confidence: float,
) -> None:
    """Persist LLM result and update EventGroup/Assets synchronously (runs in worker thread)."""
    with sf() as s:
        s.add(
            LlmResult(
                event_group_id=group_id,
                provider=provider_name,
                model=provider_model,
                json=guess.model_dump_json(),
                confidence=guess.confidence,
                image_sha256=cache_key,
            )
        )
        grp = s.get(EventGroup, group_id)
        assert grp is not None
        _apply_guess(s, grp, guess, min_confidence)
        s.commit()


async def analyze_group(
    sf: sessionmaker[Session],
    group_id: int,
    provider: VisionProvider,
    settings: Settings,
    *,
    num_reps: int | None = None,
    bypass_cache: bool = False,
) -> tuple[LocationGuess, bool]:
    """Analyze one EventGroup. Returns (guess, used_cache)."""
    images, hints, cache_key, cached_guess = await asyncio.to_thread(
        _prepare_group_images,
        sf,
        group_id,
        settings,
        num_reps=num_reps,
        bypass_cache=bypass_cache,
    )
    if cached_guess is not None:
        return cached_guess, True

    guess = await provider.describe_location(images, hints)
    await asyncio.to_thread(
        _save_group_guess,
        sf,
        group_id,
        provider.name,
        provider.model,
        guess,
        cache_key,
        settings.llm.min_confidence,
    )
    return guess, False


def analyze_pending_groups(
    sf: sessionmaker[Session],
    provider: VisionProvider,
    settings: Settings,
    *,
    checkpoint: Callable[[], None] = lambda: None,
    on_progress: Callable[[int, int, str], None] = lambda d, t, m: None,
) -> dict[str, int]:
    """Analyze all llm_pending groups up to max_requests_per_run."""
    with sf() as s:
        pending_ids = [
            g.id
            for g in s.query(EventGroup)
            .filter(EventGroup.status == "llm_pending")
            .order_by(EventGroup.id)
            .all()
        ]
    total = len(pending_ids)
    stats = {"done": 0, "cached": 0, "requests": 0, "stopped_at_budget": 0}
    for idx, gid in enumerate(pending_ids, start=1):
        checkpoint()
        if stats["requests"] >= settings.llm.max_requests_per_run:
            stats["stopped_at_budget"] = 1
            break
        _, used_cache = asyncio.run(analyze_group(sf, gid, provider, settings))
        stats["done"] += 1
        if used_cache:
            stats["cached"] += 1
        else:
            stats["requests"] += 1
        on_progress(idx, total, f"Group #{gid}")
    return stats
