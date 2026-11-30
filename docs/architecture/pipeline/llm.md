# Selective vision LLM analysis (M5)

The **llm** job (`jobs/pipeline.py`, kind `llm`) identifies locations and scene descriptions for `EventGroup`s that have no GPS coordinates (`status = "llm_pending"`).

## 1. Providers (`llm/base.py`, `llm/providers.py`)
- `VisionProvider` protocol returns a structured `LocationGuess` (English `country`, `region`, `city`, `district`, `landmark`, `natural_area`, `scene_description`, `tags`, `confidence`, `reasoning`).
- **Gemini** (`GeminiProvider`), **OpenAI** (`OpenAIProvider`), **Ollama** (`OllamaProvider` local), and **Mock** (`MockVisionProvider`).
- Cloud API keys are read from the OS keyring (`config.get_api_key`), never stored in config files or returned to the UI.

## 2. Representative selection (`events/representatives.py`)
`pick_representatives` selects 1–3 photos from an event group, spread across its time span, preferring sharp images (Laplacian variance) and landscape framing, while skipping near-duplicates (`pHash` distance ≤ 6). Videos contribute their middle keyframe.

## 3. Caching, budget & review (`llm/analyzer.py`)
- Images are downscaled to `llm.image_max_px` (default 1024 px) JPEG with EXIF stripped.
- Responses are cached in `llm_result` by SHA-256 of the sent images; re-runs cost 0 requests.
- `estimate_llm_cost` reports pending groups vs `llm.max_requests_per_run` (default 500) before running.
- Groups with `confidence < llm.min_confidence` (default 0.5) are flagged `status = "review"`. Manual locations (`loc_source = "manual"`) are never overwritten.
- `POST /api/events/{id}/reask` forces a fresh call bypassing cache.
