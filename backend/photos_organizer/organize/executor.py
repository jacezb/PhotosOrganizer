"""Copy executor: copies files with shutil.copy2, verifies SHA-256, writes manifest.csv."""

from __future__ import annotations

import csv
import os
import shutil
from collections.abc import Callable
from pathlib import Path

from photos_organizer.dedup.hashing import sha256_file
from photos_organizer.organize.planner import CopyPlan
from photos_organizer.scanning.fs import long_path


def execute_copy_plan(
    plan: CopyPlan,
    *,
    checkpoint: Callable[[], None] = lambda: None,
    on_progress: Callable[[int, int, str], None] = lambda d, t, p: None,
) -> dict[str, int]:
    """Copy planned files to target_dir, verify SHA-256, and write manifest.csv.

    Idempotent & resumable: if destination already exists with matching SHA-256, skips copying.
    Originals are NEVER modified, moved, or deleted.
    """
    if not plan.enough_space:
        raise RuntimeError(
            f"Not enough free space on target drive: need {plan.total_bytes} B, "
            f"free {plan.free_bytes} B"
        )

    stats = {"copied": 0, "skipped_verified": 0, "failed": 0}
    total = len(plan.items)
    manifest_rows: list[list[object]] = []

    for idx, item in enumerate(plan.items, start=1):
        checkpoint()
        src_lp = long_path(item.source_path)
        dst_lp = long_path(item.target_path)
        expected_sha = item.sha256 or sha256_file(item.source_path)

        if os.path.isfile(dst_lp):
            try:
                if sha256_file(item.target_path) == expected_sha:
                    stats["skipped_verified"] += 1
                    manifest_rows.append(
                        [
                            item.asset_id,
                            item.kind,
                            item.source_path,
                            item.target_path,
                            expected_sha,
                            "verified",
                        ]
                    )
                    on_progress(idx, total, item.target_path)
                    continue
            except OSError:
                pass

        Path(dst_lp).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src_lp, dst_lp)
        actual_sha = sha256_file(item.target_path)
        if actual_sha != expected_sha:
            stats["failed"] += 1
            raise RuntimeError(f"SHA-256 verification failed for {item.target_path}")
        stats["copied"] += 1
        manifest_rows.append(
            [item.asset_id, item.kind, item.source_path, item.target_path, actual_sha, "copied"]
        )
        on_progress(idx, total, item.target_path)

    manifest_path = Path(plan.target_dir) / "manifest.csv"
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    with open(long_path(manifest_path), "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["asset_id", "kind", "source_path", "target_path", "sha256", "status"])
        w.writerows(manifest_rows)

    return stats
