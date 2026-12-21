"""Vision LLM interface, structured LocationGuess schema, prompt builder, and mock provider."""

from __future__ import annotations

from typing import Protocol

from pydantic import BaseModel, Field


class LocationGuess(BaseModel):
    country: str | None = Field(None, description="Country name in English.")
    region: str | None = Field(
        None, description="State, province, or geographic region in English."
    )
    city: str | None = Field(None, description="City, town, or village in English.")
    district: str | None = Field(None, description="Part of the city / neighbourhood in English.")
    landmark: str | None = Field(None, description="Architecture object or POI in English.")
    natural_area: str | None = Field(
        None, description="Mountains, lake, national park, or coast in English."
    )
    scene_description: str = Field(
        ..., description="1-3 sentences describing what is visible in the photo(s) for search."
    )
    tags: list[str] = Field(default_factory=list, description="Short keywords in English.")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Confidence 0..1.")
    reasoning: str = Field("", description="Short explanation for the UI tooltip.")


class PathLabelItem(BaseModel):
    rel_dir: str = Field(..., description="Exact relative directory path from the input list.")
    label: str | None = Field(
        None,
        description=(
            "Concise meaningful English folder label (event, trip, subject, sub-location), "
            "or null if the path has only generic/camera/date/format segments."
        ),
    )


class PathLabelBatch(BaseModel):
    items: list[PathLabelItem]


class VisionProvider(Protocol):
    name: str
    model: str

    async def describe_location(
        self, images: list[bytes], hints: dict[str, object]
    ) -> LocationGuess: ...

    async def extract_path_labels(self, paths: list[str]) -> dict[str, str | None]: ...


def build_prompt(hints: dict[str, object]) -> str:
    hint_lines = [f"- {k}: {v}" for k, v in hints.items() if v]
    hint_text = "\n".join(hint_lines) if hint_lines else "None"
    return (
        "Identify the geographical location and scene shown in these photo(s) from the same event.\n"
        "Rules:\n"
        "1. Use ENGLISH names for country, region, city, district, landmark, and natural_area.\n"
        "2. If you cannot tell the exact city or country with confidence, leave those fields null "
        "and set a lower confidence score (0.0 to 1.0).\n"
        "3. Provide a clear 1-3 sentence scene_description and useful search tags.\n"
        f"Context hints:\n{hint_text}\n"
        "Return ONLY valid JSON matching the requested schema."
    )


def build_path_prompt(paths: list[str]) -> str:
    listed = "\n".join(f"- {p}" for p in paths)
    return (
        "Extract the meaningful human-readable context (event, occasion, trip name, subject, "
        "or sub-location) from each relative photo folder path below.\n"
        "Rules:\n"
        "1. Ignore generic camera/OS/app/backup/format folders (e.g. DCIM, 100PENTX, Camera, "
        "Camera Roll, Pictures, Photos, Backup, New Folder, WhatsApp, JPG, RAW, PEF) and pure "
        "dates/years/months.\n"
        "2. Return a concise, filesystem-safe ENGLISH label (preserving proper names), or null if "
        "no meaningful part exists.\n"
        "3. Return one item per input path with the exact rel_dir.\n"
        f"Paths:\n{listed}\n"
        "Return ONLY valid JSON matching the requested schema."
    )


class MockVisionProvider:
    """Deterministic provider for tests and offline dry runs."""

    name = "mock"
    model = "mock-vision-1"

    def __init__(self, fixed: LocationGuess | None = None) -> None:
        self._fixed = fixed or LocationGuess(
            country="Poland",
            region="Lesser Poland",
            city="Zakopane",
            district=None,
            landmark=None,
            natural_area="Tatra Mountains",
            scene_description="Snowy mountain valley and wooden cabins in winter.",
            tags=["mountains", "winter", "cabins", "snow"],
            confidence=0.85,
            reasoning="Recognizable Tatra wooden architecture and alpine valley.",
        )
        self.calls: int = 0

    async def describe_location(
        self, images: list[bytes], hints: dict[str, object]
    ) -> LocationGuess:
        self.calls += 1
        return self._fixed

    async def extract_path_labels(self, paths: list[str]) -> dict[str, str | None]:
        self.calls += 1
        noise = {"dcim", "camera", "backup", "pictures", "photos", "raw", "jpg", "jpeg", "videos"}
        out: dict[str, str | None] = {}
        for p in paths:
            parts = [
                seg.replace("_", " ").strip()
                for seg in p.replace("\\", "/").split("/")
                if seg
                and seg.lower() not in noise
                and not seg.isdigit()
                and not seg.lower().startswith("100")
            ]
            out[p] = " - ".join(parts) if parts else None
        return out
