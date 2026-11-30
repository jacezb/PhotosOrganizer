"""Incremental folder scanner. Source folders are only read, never written."""

from __future__ import annotations

import os
from collections.abc import Callable, Iterator
from datetime import datetime
from fnmatch import fnmatch
from pathlib import Path

from sqlalchemy.orm import Session, sessionmaker

from photos_organizer.db.models import File, SourceFolder
from photos_organizer.scanning.fs import classify, long_path

DEFAULT_EXCLUDES = ["$RECYCLE.BIN", "System Volume Information", ".git", "@eaDir", "Thumbs.db"]


def walk_media(
    root: str, excludes: list[str], skip: list[str] | None = None
) -> Iterator[tuple[str, str, int, float]]:
    """Yield (path, kind, size, mtime) for media files below root."""
    skip_resolved = [os.path.normcase(os.path.abspath(s)) for s in (skip or [])]
    stack = [root]
    while stack:
        current = stack.pop()
        try:
            it = os.scandir(long_path(current))
        except OSError:
            continue
        with it:
            for entry in it:
                name = entry.name
                if any(fnmatch(name, pat) for pat in excludes):
                    continue
                full = os.path.join(current, name)
                try:
                    if entry.is_dir(follow_symlinks=False):
                        if os.path.normcase(os.path.abspath(full)) not in skip_resolved:
                            stack.append(full)
                        continue
                    kind = classify(name)
                    if kind is None or not entry.is_file(follow_symlinks=False):
                        continue
                    st = entry.stat(follow_symlinks=False)
                except OSError:
                    continue
                yield full, kind, st.st_size, st.st_mtime


def scan_source(
    sf: sessionmaker[Session],
    source_id: int,
    *,
    excludes: list[str] | None = None,
    skip_dirs: list[str] | None = None,
    checkpoint: Callable[[], None] = lambda: None,
    on_progress: Callable[[int, str], None] = lambda n, p: None,
) -> dict[str, int]:
    """Add new files, refresh changed ones, drop vanished ones. Returns counters."""
    stats = {"new": 0, "changed": 0, "unchanged": 0, "removed": 0}
    with sf() as s:
        src = s.get(SourceFolder, source_id)
        if src is None:
            raise KeyError(source_id)
        root = src.path
        known = {f.path: f for f in s.query(File).filter(File.source_id == source_id)}
        seen: set[str] = set()
        n = 0
        for path, kind, size, mtime in walk_media(
            root, excludes if excludes is not None else DEFAULT_EXCLUDES, skip_dirs
        ):
            n += 1
            if n % 200 == 0:
                checkpoint()
                s.commit()
                on_progress(n, path)
            seen.add(path)
            f = known.get(path)
            if f is None:
                s.add(File(path=path, size=size, mtime=mtime, kind=kind, source_id=source_id))
                stats["new"] += 1
            elif f.size != size or f.mtime != mtime:
                f.size, f.mtime, f.kind = size, mtime, kind
                f.sha256 = None
                f.meta_json = None
                stats["changed"] += 1
            else:
                stats["unchanged"] += 1
        for path, f in known.items():
            if path not in seen:
                s.delete(f)
                stats["removed"] += 1
        src.last_scan_at = datetime.utcnow()
        s.commit()
        on_progress(n, "")
    return stats


def relative_to_source(path: str, root: str) -> str:
    try:
        return str(Path(path).relative_to(root))
    except ValueError:
        return path
