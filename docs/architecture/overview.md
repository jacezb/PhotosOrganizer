# Architecture overview

```mermaid
flowchart LR
  UI[React UI] <--> API[FastAPI + job runner]
  API --> P1[Scan + inventory] --> P2[Metadata - exiftool] --> P3[Hashing]
  P3 --> P4[Duplicate groups]
  P2 --> P5[Reverse geocoding] --> P6[Event groups + GPS propagation]
  P6 --> P7[Selective vision LLM] --> P8[Embeddings]
  P4 & P8 --> P9[Organizer planner] --> P10[Copy executor]
  API <--> DB[(SQLite + sqlite-vec + FTS5)]
```

## Principles
- Local-first; originals are read-only.
- Every stage is incremental (`path,size,mtime` fingerprint) and resumable.
- The LLM is called once per event group (1–3 representative photos), results are cached by image hash.

Per-stage pages are added to `architecture/pipeline/` as stages are implemented.
