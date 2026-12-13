"""Application settings (pydantic-settings). API keys live in the OS keyring, never here."""

from __future__ import annotations

import json
from enum import StrEnum
from pathlib import Path
from typing import Literal

import keyring
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

KEYRING_SERVICE = "photos-organizer"

DEFAULT_TEMPLATE = '{event_name|city|region|natural_area|"Other"}'

DEFAULT_FILENAME_TEMPLATE = "{date_compact}_{time_compact}_{country}_{city|event_name|place}_{orig_stem}"

DEFAULT_FORMAT_MAP: dict[str, str] = {
    "jpeg": "JPG",
    "jpg": "JPG",
    "jpe": "JPG",
    "heif": "HEIC",
    "tif": "TIFF",
}


class GroupingSettings(BaseModel):
    max_gap_days: float = Field(
        3.0, description="Max day distance between consecutive photos in the same event group."
    )
    group_by_meaningful_folder: bool = Field(
        True, description="Group photos sharing a meaningful ancestor source folder together."
    )
    use_event_start_date: bool = Field(
        True,
        description="Use the event group start date for {year}/{month} so multi-month trips stay in one folder.",
    )
    gps_split_km: float = Field(50.0, description="Split a group at GPS jumps larger than this.")
    propagation_window_hours: float = Field(
        72.0, description="Max time distance for copying GPS to untagged photos."
    )


class DupKind(StrEnum):
    EXACT_BINARY = "exact_binary"
    DIFFERENT_FORMAT = "different_format"
    DIFFERENT_RESOLUTION = "different_resolution"
    GRAPHICAL_ADJUSTED = "graphical_adjusted"


class DedupSettings(BaseModel):
    enabled_criteria: list[DupKind] = Field(
        default_factory=lambda: [
            DupKind.EXACT_BINARY,
            DupKind.DIFFERENT_FORMAT,
            DupKind.DIFFERENT_RESOLUTION,
        ],
        description="Which duplication criteria are active when grouping duplicates.",
    )
    phash_max_distance: int = Field(
        10, description="Max pHash Hamming distance for candidate visual matches."
    )
    geometry_min_similarity: float = Field(
        0.65,
        description="Min ZNCC and edge correlation (rejects crops, flips, and different scenes).",
    )
    content_max_rgb_mae: float = Field(
        12.0, description="Max 64x64 RGB MAE (0..255) for unedited format/resolution matches."
    )
    aspect_tolerance: float = Field(0.02, description="Aspect ratio tolerance (rejects crops).")


class LlmSettings(BaseModel):
    provider: Literal["gemini", "openai", "ollama", "mock"] = Field(
        "gemini", description="Vision provider used for GPS-less groups."
    )
    model: str = Field("gemini-2.5-flash", description="Model name for the provider.")
    max_requests_per_run: int = Field(500, description="Hard limit of LLM requests per run.")
    min_confidence: float = Field(0.5, description="Below this the group is flagged for review.")
    representatives_per_group: int = Field(3, ge=1, le=3, description="Photos sent per group.")
    image_max_px: int = Field(1024, description="Longest edge of images sent to the LLM.")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="PHOTOS_ORGANIZER_", env_nested_delimiter="__")

    data_dir: Path = Field(
        Path.home() / ".photos_organizer", description="Where the DB and thumbnails are stored."
    )
    host: str = Field("127.0.0.1", description="Server bind address.")
    port: int = Field(8765, description="Server port.")
    target_dir: Path | None = Field(None, description="Root folder of the new structure.")
    folder_template: str = Field(DEFAULT_TEMPLATE, description="Target folder template.")
    rename_files: bool = Field(
        False, description="Rename copied files using filename_template (originals untouched)."
    )
    filename_template: str = Field(
        DEFAULT_FILENAME_TEMPLATE,
        description="Filename pattern (without extension) when rename_files is enabled.",
    )
    use_source_path_context: bool = Field(
        False,
        description="Extract meaningful source-path folder labels via LLM for destination folders.",
    )
    source_path_position: Literal["before_format", "after_format"] = Field(
        "before_format",
        description="Where to place {source_context} when auto-appended to the template.",
    )
    format_map: dict[str, str] = Field(
        default_factory=lambda: dict(DEFAULT_FORMAT_MAP),
        description="Extension (lower case) to {format} folder name; others upper-cased.",
    )
    grouping: GroupingSettings = GroupingSettings()
    dedup: DedupSettings = DedupSettings()
    llm: LlmSettings = LlmSettings()
    embedding_model: str = Field("BAAI/bge-m3", description="Sentence-transformer model.")
    nominatim_enabled: bool = Field(False, description="Use Nominatim for district/landmark.")
    exiftool_path: Path | None = Field(
        None, description="Path to exiftool(.exe). Auto-detected when empty."
    )
    thumbnail_size: int = Field(320, description="Thumbnail longest edge in pixels.")

    @property
    def db_path(self) -> Path:
        return self.data_dir / "photos.db"


def get_api_key(provider: str) -> str | None:
    return keyring.get_password(KEYRING_SERVICE, provider)


def set_api_key(provider: str, key: str) -> None:
    keyring.set_password(KEYRING_SERVICE, provider, key)


PERSISTED_SETTING_FIELDS: frozenset[str] = frozenset(
    {
        "target_dir",
        "folder_template",
        "rename_files",
        "filename_template",
        "use_source_path_context",
        "source_path_position",
        "format_map",
        "grouping",
        "dedup",
        "llm",
        "embedding_model",
        "nominatim_enabled",
    }
)


def settings_file_path(data_dir: Path) -> Path:
    return data_dir / "settings.json"


def save_persisted_settings(settings: Settings) -> Path:
    """Persist user-configurable settings to ``<data_dir>/settings.json`` (no secrets)."""
    path = settings_file_path(settings.data_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = settings.model_dump(mode="json", include=set(PERSISTED_SETTING_FIELDS))
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return path


def load_persisted_settings(base: Settings | None = None) -> Settings:
    """Load persisted settings from ``<data_dir>/settings.json`` over *base* (or defaults)."""
    s = base or Settings()
    path = settings_file_path(s.data_dir)
    if not path.is_file():
        return s
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return s
    if not isinstance(raw, dict):
        return s
    filtered = {k: v for k, v in raw.items() if k in PERSISTED_SETTING_FIELDS}
    if not filtered:
        return s
    merged = s.model_dump()
    merged.update(filtered)
    try:
        return Settings.model_validate(merged)
    except ValueError:
        return s
