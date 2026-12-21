"""SQLAlchemy models. Keep docs/architecture/data-model.md in sync (checked by scripts)."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Integer, LargeBinary, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class SourceFolder(Base):
    __tablename__ = "source_folder"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    path: Mapped[str] = mapped_column(Text, unique=True)
    added_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    last_scan_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    files: Mapped[list[File]] = relationship(back_populates="source")


class DupGroup(Base):
    __tablename__ = "dup_group"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[str] = mapped_column(
        String(32)
    )  # exact_binary | different_format | different_resolution | graphical_adjusted
    kept_asset_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    kept_asset_ids_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="pending")  # pending|auto|manual
    rule_id: Mapped[int | None] = mapped_column(ForeignKey("dup_rule.id"), nullable=True)


class DupRule(Base):
    __tablename__ = "dup_rule"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(128))
    applies_to: Mapped[str] = mapped_column(Text)  # JSON list of group kinds
    criteria: Mapped[str] = mapped_column(Text)  # JSON ordered list of criteria
    auto_apply: Mapped[bool] = mapped_column(default=False)


class EventGroup(Base):
    __tablename__ = "event_group"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str | None] = mapped_column(String(256), nullable=True)
    start: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    end: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    location_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="llm_pending")


class Asset(Base):
    """One photo/video, possibly a bundle of several files (RAW+JPEG, Live Photo)."""

    __tablename__ = "asset"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    taken_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
    date_source: Mapped[str | None] = mapped_column(String(16), nullable=True)
    lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    lon: Mapped[float | None] = mapped_column(Float, nullable=True)
    loc_source: Mapped[str | None] = mapped_column(String(16), nullable=True)
    country: Mapped[str | None] = mapped_column(String(128), nullable=True)
    region: Mapped[str | None] = mapped_column(String(128), nullable=True)
    city: Mapped[str | None] = mapped_column(String(128), nullable=True)
    place: Mapped[str | None] = mapped_column(String(256), nullable=True)
    width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    camera: Mapped[str | None] = mapped_column(String(128), nullable=True)
    media_kind: Mapped[str] = mapped_column(String(8), default="photo")  # photo | video
    duration: Mapped[float | None] = mapped_column(Float, nullable=True)
    phash: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    dhash: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    dup_group_id: Mapped[int | None] = mapped_column(ForeignKey("dup_group.id"), nullable=True)
    event_group_id: Mapped[int | None] = mapped_column(ForeignKey("event_group.id"), nullable=True)

    files: Mapped[list[File]] = relationship(back_populates="asset")


class File(Base):
    __tablename__ = "file"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    path: Mapped[str] = mapped_column(Text, unique=True)
    size: Mapped[int] = mapped_column(Integer)
    mtime: Mapped[float] = mapped_column(Float)
    sha256: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    kind: Mapped[str] = mapped_column(String(16))  # photo | video | raw | sidecar
    meta_json: Mapped[str | None] = mapped_column(Text, nullable=True)  # extracted metadata
    source_id: Mapped[int] = mapped_column(ForeignKey("source_folder.id"))
    asset_id: Mapped[int | None] = mapped_column(ForeignKey("asset.id"), nullable=True)

    source: Mapped[SourceFolder] = relationship(back_populates="files")
    asset: Mapped[Asset | None] = relationship(back_populates="files")


class LlmResult(Base):
    __tablename__ = "llm_result"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    event_group_id: Mapped[int | None] = mapped_column(ForeignKey("event_group.id"), nullable=True)
    provider: Mapped[str] = mapped_column(String(32))
    model: Mapped[str] = mapped_column(String(64))
    json: Mapped[str] = mapped_column(Text)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    image_sha256: Mapped[str] = mapped_column(String(64), index=True)


class Description(Base):
    __tablename__ = "description"

    asset_id: Mapped[int] = mapped_column(ForeignKey("asset.id"), primary_key=True)
    text: Mapped[str] = mapped_column(Text)
    origin: Mapped[str] = mapped_column(String(16))  # llm | geocode | manual


class Job(Base):
    __tablename__ = "job"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[str] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(16), default="queued")
    done: Mapped[int] = mapped_column(Integer, default=0)
    total: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class GeocodeCache(Base):
    __tablename__ = "geocode_cache"

    grid_key: Mapped[str] = mapped_column(String(32), primary_key=True)
    json: Mapped[str] = mapped_column(Text)


class PathLabelCache(Base):
    __tablename__ = "path_label_cache"

    rel_dir: Mapped[str] = mapped_column(Text, primary_key=True)
    label: Mapped[str | None] = mapped_column(String(256), nullable=True)
    origin: Mapped[str] = mapped_column(String(16), default="llm")  # llm | manual
    provider: Mapped[str | None] = mapped_column(String(32), nullable=True)
    model: Mapped[str | None] = mapped_column(String(64), nullable=True)
