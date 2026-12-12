"""Gemini, OpenAI, and Ollama vision providers using httpx + structured JSON output."""

from __future__ import annotations

import base64
import json
from typing import Any

import httpx
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from photos_organizer.config import Settings, get_api_key
from photos_organizer.llm.base import (
    LocationGuess,
    MockVisionProvider,
    PathLabelBatch,
    VisionProvider,
    build_path_prompt,
    build_prompt,
)


class ProviderError(RuntimeError):
    pass


def _gemini_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Convert Pydantic JSON Schema to Gemini's OpenAPI-3.0 responseSchema subset.

    Inlines $defs/$ref, converts anyOf[..., null] to nullable=True, and strips unsupported keys.
    """
    defs = schema.get("$defs", {})

    def _clean(node: dict[str, Any]) -> dict[str, Any]:
        if "$ref" in node:
            ref_name = str(node["$ref"]).rsplit("/", 1)[-1]
            return _clean(defs[ref_name])
        if "anyOf" in node:
            variants = node["anyOf"]
            non_null = [v for v in variants if v.get("type") != "null"]
            nullable = any(v.get("type") == "null" for v in variants)
            base: dict[str, Any] = _clean(non_null[0]) if non_null else {"type": "string"}
            if nullable:
                base["nullable"] = True
            if "description" in node:
                base["description"] = node["description"]
            return base
        out: dict[str, Any] = {}
        for k, v in node.items():
            if k in ("$defs", "title", "default", "additionalProperties"):
                continue
            if k == "properties" and isinstance(v, dict):
                out[k] = {pk: _clean(pv) for pk, pv in v.items()}
            elif k == "items" and isinstance(v, dict):
                out[k] = _clean(v)
            else:
                out[k] = v
        return out

    return _clean(schema)


class GeminiProvider:
    name = "gemini"

    def __init__(
        self,
        api_key: str,
        model: str = "gemini-2.5-flash",
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._key = api_key
        self.model = model
        self._transport = transport

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=8),
        retry=retry_if_exception_type(httpx.TransportError),
        reraise=True,
    )
    async def describe_location(
        self, images: list[bytes], hints: dict[str, object]
    ) -> LocationGuess:
        parts: list[dict[str, object]] = [{"text": build_prompt(hints)}]
        for img in images:
            parts.append(
                {
                    "inline_data": {
                        "mime_type": "image/jpeg",
                        "data": base64.b64encode(img).decode("ascii"),
                    }
                }
            )
        schema = _gemini_schema(LocationGuess.model_json_schema())
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model}:generateContent?key={self._key}"
        )
        body = {
            "contents": [{"parts": parts}],
            "generationConfig": {
                "responseMimeType": "application/json",
                "responseSchema": schema,
            },
        }
        async with httpx.AsyncClient(timeout=60.0, transport=self._transport) as c:
            r = await c.post(url, json=body)
        if r.status_code >= 400:
            raise ProviderError(f"Gemini error {r.status_code}: {r.text[:300]}")
        data = r.json()
        text = data["candidates"][0]["content"]["parts"][0]["text"]
        return LocationGuess.model_validate_json(text)

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=8),
        retry=retry_if_exception_type(httpx.TransportError),
        reraise=True,
    )
    async def extract_path_labels(self, paths: list[str]) -> dict[str, str | None]:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model}:generateContent?key={self._key}"
        )
        body = {
            "contents": [{"parts": [{"text": build_path_prompt(paths)}]}],
            "generationConfig": {
                "responseMimeType": "application/json",
                "responseSchema": _gemini_schema(PathLabelBatch.model_json_schema()),
            },
        }
        async with httpx.AsyncClient(timeout=60.0, transport=self._transport) as c:
            r = await c.post(url, json=body)
        if r.status_code >= 400:
            raise ProviderError(f"Gemini error {r.status_code}: {r.text[:300]}")
        text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
        batch = PathLabelBatch.model_validate_json(text)
        return {it.rel_dir: it.label for it in batch.items}


class OpenAIProvider:
    name = "openai"

    def __init__(
        self,
        api_key: str,
        model: str = "gpt-4o-mini",
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._key = api_key
        self.model = model
        self._transport = transport

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=8),
        retry=retry_if_exception_type(httpx.TransportError),
        reraise=True,
    )
    async def describe_location(
        self, images: list[bytes], hints: dict[str, object]
    ) -> LocationGuess:
        content: list[dict[str, object]] = [{"type": "text", "text": build_prompt(hints)}]
        for img in images:
            b64 = base64.b64encode(img).decode("ascii")
            content.append(
                {
                    "type": "image_url",
                    "image_url": {"url": f"data:image/jpeg;base64,{b64}", "detail": "low"},
                }
            )
        body = {
            "model": self.model,
            "messages": [{"role": "user", "content": content}],
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": "location_guess",
                    "schema": LocationGuess.model_json_schema(),
                },
            },
        }
        async with httpx.AsyncClient(timeout=60.0, transport=self._transport) as c:
            r = await c.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {self._key}"},
                json=body,
            )
        if r.status_code >= 400:
            raise ProviderError(f"OpenAI error {r.status_code}: {r.text[:300]}")
        data = r.json()
        text = data["choices"][0]["message"]["content"]
        return LocationGuess.model_validate_json(text)

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=8),
        retry=retry_if_exception_type(httpx.TransportError),
        reraise=True,
    )
    async def extract_path_labels(self, paths: list[str]) -> dict[str, str | None]:
        body = {
            "model": self.model,
            "messages": [{"role": "user", "content": build_path_prompt(paths)}],
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": "path_label_batch",
                    "schema": PathLabelBatch.model_json_schema(),
                },
            },
        }
        async with httpx.AsyncClient(timeout=60.0, transport=self._transport) as c:
            r = await c.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {self._key}"},
                json=body,
            )
        if r.status_code >= 400:
            raise ProviderError(f"OpenAI error {r.status_code}: {r.text[:300]}")
        text = r.json()["choices"][0]["message"]["content"]
        batch = PathLabelBatch.model_validate_json(text)
        return {it.rel_dir: it.label for it in batch.items}


class OllamaProvider:
    name = "ollama"

    def __init__(
        self,
        model: str = "qwen2.5vl",
        base_url: str = "http://127.0.0.1:11434",
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.model = model
        self._base = base_url.rstrip("/")
        self._transport = transport

    async def describe_location(
        self, images: list[bytes], hints: dict[str, object]
    ) -> LocationGuess:
        body = {
            "model": self.model,
            "stream": False,
            "format": LocationGuess.model_json_schema(),
            "messages": [
                {
                    "role": "user",
                    "content": build_prompt(hints),
                    "images": [base64.b64encode(img).decode("ascii") for img in images],
                }
            ],
        }
        async with httpx.AsyncClient(timeout=120.0, transport=self._transport) as c:
            r = await c.post(f"{self._base}/api/chat", json=body)
        if r.status_code >= 400:
            raise ProviderError(f"Ollama error {r.status_code}: {r.text[:300]}")
        data = r.json()
        raw = data["message"]["content"]
        if isinstance(raw, dict):
            return LocationGuess.model_validate(raw)
        return LocationGuess.model_validate(json.loads(raw))

    async def extract_path_labels(self, paths: list[str]) -> dict[str, str | None]:
        body = {
            "model": self.model,
            "stream": False,
            "format": PathLabelBatch.model_json_schema(),
            "messages": [{"role": "user", "content": build_path_prompt(paths)}],
        }
        async with httpx.AsyncClient(timeout=120.0, transport=self._transport) as c:
            r = await c.post(f"{self._base}/api/chat", json=body)
        if r.status_code >= 400:
            raise ProviderError(f"Ollama error {r.status_code}: {r.text[:300]}")
        raw = r.json()["message"]["content"]
        batch = (
            PathLabelBatch.model_validate(raw)
            if isinstance(raw, dict)
            else PathLabelBatch.model_validate_json(raw)
        )
        return {it.rel_dir: it.label for it in batch.items}


def make_provider(settings: Settings) -> VisionProvider:
    p = settings.llm.provider
    if p == "mock":
        return MockVisionProvider()
    if p == "ollama":
        return OllamaProvider(model=settings.llm.model)
    key = get_api_key(p) or ""
    if not key:
        raise ProviderError(f"No API key configured in keyring for provider '{p}'")
    if p == "gemini":
        return GeminiProvider(api_key=key, model=settings.llm.model)
    return OpenAIProvider(api_key=key, model=settings.llm.model)
