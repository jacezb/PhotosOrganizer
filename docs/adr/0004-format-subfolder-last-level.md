# ADR 0004 – Format subfolder as last hierarchy level

**Context:** user wants one subfolder per file format at the end of the path; RAW+JPEG pairs exist.
**Decision:** template ends with `{format}` (upper-case extension, normalized by a configurable mapping). A RAW+JPEG pair is one asset for dedup/grouping but each file is copied into its own format folder; sidecars follow their main file.
**Consequences:** deterministic layout; pairs are split across sibling folders (documented in the user guide).
