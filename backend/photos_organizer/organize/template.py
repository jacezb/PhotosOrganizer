"""Folder template engine with fallback chains, optional affixes, and {format} mapping."""

from __future__ import annotations

import re
from calendar import month_name
from typing import Any

from photos_organizer.config import DEFAULT_FORMAT_MAP
from photos_organizer.db.models import Asset, EventGroup
from photos_organizer.organize.sanitize import sanitize_segment

_EXPR_RE = re.compile(r"\{([^{}]+)\}")


def resolve_format(ext: str, format_map: dict[str, str] | None = None) -> str:
    e = ext.lower().lstrip(".")
    mapping = format_map if format_map is not None else DEFAULT_FORMAT_MAP
    return mapping.get(e, e.upper() or "OTHER")


def asset_tokens(
    a: Asset,
    file_ext: str,
    *,
    event: EventGroup | None = None,
    format_map: dict[str, str] | None = None,
    source_context: str | None = None,
    orig_stem: str | None = None,
    use_event_start_date: bool = True,
) -> dict[str, Any]:
    folder_dt = event.start if (use_event_start_date and event and event.start) else a.taken_at
    shot_dt = a.taken_at
    landmark = None
    natural_area = None
    district = None
    if event and event.location_json:
        import json

        loc = json.loads(event.location_json)
        landmark = loc.get("landmark")
        natural_area = loc.get("natural_area")
        district = loc.get("district")
    if not landmark and a.place:
        landmark = a.place

    return {
        "year": folder_dt.year if folder_dt else "Unknown date",
        "month": folder_dt.month if folder_dt else "",
        "month_name": month_name[folder_dt.month] if folder_dt else "",
        "day": folder_dt.day if folder_dt else "",
        "date": folder_dt.strftime("%Y-%m-%d") if folder_dt else "Unknown date",
        "date_compact": shot_dt.strftime("%Y%m%d") if shot_dt else "undated",
        "time_compact": shot_dt.strftime("%H%M%S") if shot_dt else "",
        "orig_stem": orig_stem,
        "country": a.country,
        "region": a.region,
        "city": a.city,
        "district": district,
        "landmark": landmark,
        "place": a.place or landmark,
        "natural_area": natural_area,
        "event_name": (
            event.name
            if (event and event.name)
            else (f"Event {event.id}" if event else None)
        ),
        "camera": a.camera,
        "media_type": a.media_kind,
        "source_context": source_context,
        "format": resolve_format(file_ext, format_map),
    }


def _eval_expr(expr: str, tokens: dict[str, Any]) -> str:
    expr = expr.strip()
    # Optional prefix/suffix: " - " + landmark?
    if expr.endswith("?") and "+" in expr:
        prefix_raw, tok_name = expr[:-1].split("+", 1)
        prefix = prefix_raw.strip().strip('"').strip("'")
        val = tokens.get(tok_name.strip())
        return f"{prefix}{val}" if val not in (None, "") else ""

    # Fallback chain: country|"Unknown location"
    for alt in expr.split("|"):
        alt = alt.strip()
        if (alt.startswith('"') and alt.endswith('"')) or (
            alt.startswith("'") and alt.endswith("'")
        ):
            return alt[1:-1]
        if ":" in alt:
            name, fmt = alt.split(":", 1)
            val = tokens.get(name.strip())
            if val not in (None, ""):
                return format(val, fmt.strip())
        else:
            val = tokens.get(alt)
            if val not in (None, ""):
                return str(val)
    return ""


def render_template(template: str, tokens: dict[str, Any]) -> list[str]:
    """Render template into non-empty path segments."""
    segments: list[str] = []
    for raw_seg in template.replace("\\", "/").split("/"):
        if not raw_seg.strip():
            continue
        rendered = _EXPR_RE.sub(lambda m: _eval_expr(m.group(1), tokens), raw_seg).strip()
        if rendered:
            segments.append(rendered)
    return segments


def template_ends_with_format(template: str) -> bool:
    parts = [p.strip() for p in template.replace("\\", "/").split("/") if p.strip()]
    return bool(parts) and parts[-1] == "{format}"


def effective_template(
    template: str,
    *,
    use_source_path_context: bool = False,
    position: str = "before_format",
) -> str:
    """Append {source_context} when enabled and not already present in template."""
    if not use_source_path_context or "{source_context}" in template:
        return template
    parts = [p.strip() for p in template.replace("\\", "/").split("/") if p.strip()]
    if position == "before_format" and parts and parts[-1] == "{format}":
        parts = parts[:-1] + ["{source_context}", "{format}"]
    else:
        parts = parts + ["{source_context}"]
    return "/".join(parts)


def render_filename(template: str, tokens: dict[str, Any], suffix: str) -> str:
    """Render a filename pattern (without extension), collapsing empty tokens cleanly."""
    raw = _EXPR_RE.sub(lambda m: _eval_expr(m.group(1), tokens), template)
    raw = re.sub(r"_+", "_", raw).strip(" _-")
    raw = re.sub(r"\s+", "_", raw)
    stem = sanitize_segment(raw, fallback=tokens.get("orig_stem") or "file")
    return f"{stem}{suffix}"
