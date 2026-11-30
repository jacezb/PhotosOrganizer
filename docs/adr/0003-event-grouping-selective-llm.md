# ADR 0003 – Event grouping and selective LLM use

**Context:** vision LLM calls are costly; photos from the same occasion share a location.
**Decision:** group by same day, time gap < N h (default 3), compatible camera; split on GPS jumps > 50 km. GPS propagates to untagged photos in the group (±2 h). LLM gets 1–3 representative photos per GPS-less group in one structured request; results cached by image hash; low confidence flags the group for review.
**Consequences:** big cost reduction; a group spanning two places may need manual split (UI supports it).
