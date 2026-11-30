# ADR 0002 – exiftool and perceptual hashing

**Context:** need metadata from JPEG, HEIC, RAW (incl. PEF) and video; duplicates across sizes/formats.
**Decision:** `exiftool` in batch mode for metadata; pHash+dHash on a normalized 256 px grayscale image (RAW: embedded preview); videos by duration + keyframe pHashes. BK-tree radius ≤6 duplicate, ≤12 similar; aspect ratio must match within 2% (rejects crops).
**Consequences:** exiftool binary must be bundled/downloaded; thresholds are configurable and tuned on fixtures.
