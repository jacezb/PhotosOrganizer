"""Batched LLM extraction and DB caching of meaningful labels from relative source paths."""

from __future__ import annotations

import asyncio
from collections import Counter
from collections.abc import Callable
from pathlib import Path

from sqlalchemy.orm import Session, sessionmaker

from photos_organizer.db.models import File, PathLabelCache, SourceFolder
from photos_organizer.llm.base import VisionProvider


def normalize_rel_dir(file_path: str, source_root: str) -> str:
    """Return normalized relative parent directory (forward slashes, '' if directly in root)."""
    try:
        rel = Path(file_path).relative_to(source_root).parent
    except ValueError:
        rel = Path(file_path).parent
    s = rel.as_posix().strip("/")
    return "" if s == "." else s


def collect_relative_dirs(sf: sessionmaker[Session]) -> dict[str, int]:
    """Return {rel_dir: file_count} for all non-sidecar files."""
    counts: Counter[str] = Counter()
    with sf() as s:
        sources = {x.id: x.path for x in s.query(SourceFolder).all()}
        for f in s.query(File).filter(File.kind != "sidecar").all():
            root = sources.get(f.source_id, "")
            rd = normalize_rel_dir(f.path, root)
            if rd:
                counts[rd] += 1
    return dict(counts)


def get_path_labels_map(sf: sessionmaker[Session]) -> dict[str, str | None]:
    with sf() as s:
        return {row.rel_dir: row.label for row in s.query(PathLabelCache).all()}


def extract_missing_path_labels(
    sf: sessionmaker[Session],
    provider: VisionProvider,
    *,
    batch_size: int = 50,
    checkpoint: Callable[[], None] = lambda: None,
    on_progress: Callable[[int, int, str], None] = lambda d, t, m: None,
) -> dict[str, int]:
    """Extract labels for uncached relative source directories in text-only batches."""
    counts = collect_relative_dirs(sf)
    with sf() as s:
        cached = {r.rel_dir for r in s.query(PathLabelCache).all()}
    todo = sorted(rd for rd in counts if rd not in cached)
    stats = {
        "total_dirs": len(counts),
        "already_cached": len(cached),
        "extracted": 0,
        "requests": 0,
    }
    if not todo:
        return stats

    on_progress(0, len(todo), "Extracting source-path labels")
    for i in range(0, len(todo), batch_size):
        checkpoint()
        chunk = todo[i : i + batch_size]
        mapping = asyncio.run(provider.extract_path_labels(chunk))
        stats["requests"] += 1
        with sf() as s:
            for rd in chunk:
                label = mapping.get(rd)
                if isinstance(label, str):
                    label = label.strip() or None
                if s.get(PathLabelCache, rd) is None:
                    s.add(
                        PathLabelCache(
                            rel_dir=rd,
                            label=label,
                            origin="llm",
                            provider=provider.name,
                            model=provider.model,
                        )
                    )
            s.commit()
        stats["extracted"] += len(chunk)
        on_progress(min(i + len(chunk), len(todo)), len(todo), f"Batch {stats['requests']}")
    return stats
