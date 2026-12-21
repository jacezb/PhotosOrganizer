"""Duplicates review, rules, and reports endpoints."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session, sessionmaker

from photos_organizer.api.routes_library import asset_dict
from photos_organizer.config import DupKind, Settings
from photos_organizer.db.models import Asset, DupGroup, DupRule, File
from photos_organizer.dedup.rules import (
    DEFAULT_FORMAT_ORDER,
    Criterion,
    DupRuleConfig,
    apply_rules,
    get_kept_ids,
    suggest_keeper,
)
from photos_organizer.reports.duplicates import (
    write_duplicates_csv,
    write_duplicates_html,
    write_duplicates_xlsx,
)

router = APIRouter(prefix="/api", tags=["duplicates"])


def _sf(request: Request) -> sessionmaker[Session]:
    sf: sessionmaker[Session] = request.app.state.session_factory
    return sf


def _settings(request: Request) -> Settings:
    s: Settings = request.app.state.settings
    return s


class ResolveBody(BaseModel):
    kept_asset_id: int | None = None
    kept_asset_ids: list[int] | None = None
    remember_rule: DupRuleConfig | None = None


def _serialize_group(s: Session, g: DupGroup) -> dict[str, object]:
    assets = s.query(Asset).filter(Asset.dup_group_id == g.id).order_by(Asset.id).all()
    members_with_files = [(a, s.query(File).filter(File.asset_id == a.id).all()) for a in assets]
    suggested = suggest_keeper(members_with_files) if members_with_files else None
    return {
        "id": g.id,
        "kind": g.kind,
        "status": g.status,
        "kept_asset_id": g.kept_asset_id,
        "kept_asset_ids": sorted(get_kept_ids(g)),
        "suggested_asset_id": suggested,
        "rule_id": g.rule_id,
        "members": [asset_dict(a, files) for a, files in members_with_files],
    }


@router.get("/duplicates")
def list_duplicates(
    request: Request,
    status: str | None = None,
    kind: str | None = None,
    offset: int = 0,
    limit: int = 50,
) -> dict[str, object]:
    limit = max(1, min(limit, 200))
    with _sf(request)() as s:
        q = s.query(DupGroup)
        if status:
            q = q.filter(DupGroup.status == status)
        if kind:
            q = q.filter(DupGroup.kind == kind)
        total = q.count()
        groups = q.order_by(DupGroup.id).offset(offset).limit(limit).all()
        return {"total": total, "items": [_serialize_group(s, g) for g in groups]}


@router.get("/duplicates/criteria")
def list_dup_kinds() -> list[dict[str, str]]:
    return [
        {"value": DupKind.EXACT_BINARY.value, "label": "Exact binary match (identical bytes)"},
        {
            "value": DupKind.DIFFERENT_FORMAT.value,
            "label": "Different binary format (same content & resolution)",
        },
        {
            "value": DupKind.DIFFERENT_RESOLUTION.value,
            "label": "Different resolution (resized copy)",
        },
        {
            "value": DupKind.GRAPHICAL_ADJUSTED.value,
            "label": "Graphical adjustments (brightness/color/filters, same geometry)",
        },
    ]


@router.get("/duplicates/{group_id}")
def get_duplicate(group_id: int, request: Request) -> dict[str, object]:
    with _sf(request)() as s:
        g = s.get(DupGroup, group_id)
        if g is None:
            raise HTTPException(404, "Group not found")
        return _serialize_group(s, g)


@router.post("/duplicates/{group_id}/resolve")
def resolve_duplicate(group_id: int, body: ResolveBody, request: Request) -> dict[str, object]:
    with _sf(request)() as s:
        g = s.get(DupGroup, group_id)
        if g is None:
            raise HTTPException(404, "Group not found")
        member_ids = {a.id for a in s.query(Asset).filter(Asset.dup_group_id == group_id).all()}
        if body.kept_asset_ids is not None:
            ids = list(dict.fromkeys(body.kept_asset_ids))
        elif body.kept_asset_id is not None:
            ids = [body.kept_asset_id]
        else:
            raise HTTPException(422, "Provide kept_asset_ids or kept_asset_id")
        if any(x not in member_ids for x in ids):
            raise HTTPException(422, "kept_asset_ids must be a subset of group members")
        g.kept_asset_id = ids[0] if ids else None
        g.kept_asset_ids_json = json.dumps(ids)
        g.status = "manual"
        g.rule_id = None
        rule_id: int | None = None
        if body.remember_rule is not None:
            rc = body.remember_rule
            rule = DupRule(
                name=rc.name,
                applies_to=json.dumps([str(k) for k in rc.applies_to]),
                criteria=json.dumps(
                    {
                        "criteria": [str(c) for c in rc.criteria],
                        "preferred_formats": rc.preferred_formats,
                        "preferred_folders": rc.preferred_folders,
                    }
                ),
                auto_apply=rc.auto_apply,
            )
            s.add(rule)
            s.flush()
            rule_id = rule.id
        s.commit()

    auto_resolved = 0
    if body.remember_rule is not None and body.remember_rule.auto_apply:
        auto_resolved = apply_rules(_sf(request), only_pending=True)
    return {"status": "manual", "rule_id": rule_id, "auto_resolved": auto_resolved}


@router.post("/duplicates/{group_id}/undo")
def undo_duplicate(group_id: int, request: Request) -> dict[str, str]:
    with _sf(request)() as s:
        g = s.get(DupGroup, group_id)
        if g is None:
            raise HTTPException(404, "Group not found")
        g.kept_asset_id = None
        g.kept_asset_ids_json = None
        g.status = "pending"
        g.rule_id = None
        s.commit()
    return {"status": "pending"}


@router.get("/rules")
def list_rules(request: Request) -> list[dict[str, object]]:
    with _sf(request)() as s:
        out: list[dict[str, object]] = []
        for r in s.query(DupRule).order_by(DupRule.id):
            raw = json.loads(r.criteria)
            out.append(
                {
                    "id": r.id,
                    "name": r.name,
                    "applies_to": json.loads(r.applies_to),
                    "criteria": raw["criteria"] if isinstance(raw, dict) else raw,
                    "preferred_formats": (
                        raw.get("preferred_formats", DEFAULT_FORMAT_ORDER)
                        if isinstance(raw, dict)
                        else DEFAULT_FORMAT_ORDER
                    ),
                    "auto_apply": r.auto_apply,
                }
            )
        return out


@router.post("/rules", status_code=201)
def create_rule(body: DupRuleConfig, request: Request) -> dict[str, object]:
    with _sf(request)() as s:
        rule = DupRule(
            name=body.name,
            applies_to=json.dumps([str(k) for k in body.applies_to]),
            criteria=json.dumps(
                {
                    "criteria": [str(c) for c in body.criteria],
                    "preferred_formats": body.preferred_formats,
                    "preferred_folders": body.preferred_folders,
                }
            ),
            auto_apply=body.auto_apply,
        )
        s.add(rule)
        s.commit()
        rid = rule.id
    return {"id": rid, "name": body.name}


@router.delete("/rules/{rule_id}", status_code=204)
def delete_rule(rule_id: int, request: Request) -> None:
    with _sf(request)() as s:
        r = s.get(DupRule, rule_id)
        if r is None:
            raise HTTPException(404, "Rule not found")
        for g in s.query(DupGroup).filter(DupGroup.rule_id == rule_id):
            g.rule_id = None
        s.delete(r)
        s.commit()


@router.post("/rules/apply")
def run_apply_rules(request: Request) -> dict[str, int]:
    return {"resolved": apply_rules(_sf(request), only_pending=True)}


@router.get("/rules/criteria")
def list_criteria() -> list[str]:
    return [str(c) for c in Criterion]


@router.get("/reports/duplicates.{fmt}")
def duplicates_report(fmt: Literal["csv", "xlsx", "html"], request: Request) -> FileResponse:
    settings = _settings(request)
    reports_dir = Path(settings.data_dir) / "reports"
    if fmt == "csv":
        dest = write_duplicates_csv(_sf(request), reports_dir / "duplicates.csv")
        return FileResponse(dest, media_type="text/csv", filename="duplicates.csv")
    if fmt == "xlsx":
        dest = write_duplicates_xlsx(_sf(request), reports_dir / "duplicates.xlsx")
        return FileResponse(
            dest,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            filename="duplicates.xlsx",
        )
    dest = write_duplicates_html(_sf(request), reports_dir / "duplicates.html")
    return FileResponse(dest, media_type="text/html", filename="duplicates.html")
