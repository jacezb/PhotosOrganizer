# ADR 0001 – SQLite with sqlite-vec and FTS5

**Context:** local single-user app, up to ~500k assets, needs vector and keyword search combined with filters.
**Decision:** one SQLite file (WAL) with `sqlite-vec` for KNN and FTS5 for BM25; results merged with RRF.
**Consequences:** no server to install; filters in SQL; vector search is brute-force/ANN limited but sufficient at this scale.
