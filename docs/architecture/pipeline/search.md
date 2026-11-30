# Semantic descriptions and hybrid search (M6)

The **index** job (`jobs/pipeline.py`, kind `index`) ensures every asset has a text description and indexes it for search.

## 1. Descriptions (`search/descriptions.py`)
- Assets analyzed by the vision LLM keep their `scene_description` + tags (`origin = "llm"`).
- GPS / propagated / manual assets without an LLM description get a structured description built from their English place names and date (`origin = "geocode"`).
- Manual descriptions are preserved.

## 2. Embeddings & hybrid RRF search (`search/embedder.py`, `search/index.py`)
- Uses `SentenceTransformerEmbedder` (`BAAI/bge-m3` by default, 1024-dim normalized vectors) when `sentence-transformers` is installed, with a deterministic `HashingEmbedder` fallback for lightweight/offline test environments.
- Vectors are stored in `vec_descriptions` (`sqlite-vec`), and full text is stored in `fts_descriptions` (FTS5).
- `GET /api/search` combines vector KNN and FTS5 BM25 via **Reciprocal Rank Fusion (RRF)** and applies SQL/metadata filters (`country`, `city`, `media_kind`, `date_from`, `date_to`).
