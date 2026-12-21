"""Duplicates reports in CSV, XLSX and HTML formats."""

from __future__ import annotations

import csv
import html
from pathlib import Path

from openpyxl import Workbook
from sqlalchemy.orm import Session, sessionmaker

from photos_organizer.db.models import Asset, DupGroup, DupRule, File
from photos_organizer.dedup.rules import get_kept_ids, is_resolved

COLUMNS = [
    "group_id",
    "group_kind",
    "group_status",
    "kept",
    "asset_id",
    "path",
    "folder",
    "size",
    "resolution",
    "format",
    "taken_at",
    "sha256",
    "reason",
]


def _rows(sf: sessionmaker[Session]) -> list[list[object]]:
    out: list[list[object]] = []
    with sf() as s:
        rules = {r.id: r.name for r in s.query(DupRule)}
        for g in s.query(DupGroup).order_by(DupGroup.id):
            reason = (
                f"rule: {rules.get(g.rule_id, g.rule_id)}"
                if g.status == "auto" and g.rule_id
                else g.status
            )
            resolved = is_resolved(g)
            kept_ids = get_kept_ids(g)
            assets = s.query(Asset).filter(Asset.dup_group_id == g.id).order_by(Asset.id).all()
            for a in assets:
                kept = "yes" if a.id in kept_ids else ("no" if resolved else "pending")
                res = f"{a.width}x{a.height}" if a.width and a.height else ""
                files = s.query(File).filter(File.asset_id == a.id, File.kind != "sidecar").all()
                for f in files:
                    p = Path(f.path)
                    out.append(
                        [
                            g.id,
                            g.kind,
                            g.status,
                            kept,
                            a.id,
                            f.path,
                            str(p.parent),
                            f.size,
                            res,
                            p.suffix.lstrip(".").upper(),
                            a.taken_at.isoformat() if a.taken_at else "",
                            f.sha256 or "",
                            reason if kept == "yes" else "",
                        ]
                    )
    return out


def write_duplicates_csv(sf: sessionmaker[Session], dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    rows = _rows(sf)
    with open(dest, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(COLUMNS)
        w.writerows(rows)
    return dest


def write_duplicates_xlsx(sf: sessionmaker[Session], dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = "Duplicates"
    ws.append(COLUMNS)
    for row in _rows(sf):
        ws.append(row)
    wb.save(dest)
    return dest


def write_duplicates_html(sf: sessionmaker[Session], dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    rows = _rows(sf)
    lines = [
        "<!doctype html><html><head><meta charset='utf-8'>",
        "<title>Duplicates Report</title>",
        "<style>body{font-family:system-ui,sans-serif;margin:2rem}table{border-collapse:collapse;width:100%}",
        "th,td{border:1px solid #ddd;padding:6px 8px;font-size:13px;text-align:left}",
        "tr.kept{background:#e6ffed}th{background:#f5f5f5}</style></head><body>",
        "<h1>Duplicates Report</h1><table><thead><tr>",
        "".join(f"<th>{html.escape(c)}</th>" for c in COLUMNS),
        "</tr></thead><tbody>",
    ]
    for r in rows:
        cls = " class='kept'" if r[3] == "yes" else ""
        cells = "".join(f"<td>{html.escape(str(v))}</td>" for v in r)
        lines.append(f"<tr{cls}>{cells}</tr>")
    lines.append("</tbody></table></body></html>")
    dest.write_text("\n".join(lines), encoding="utf-8")
    return dest
