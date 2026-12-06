# ADR 0005 – Configurable 4-criterion duplicate detection

**Context:** Users need explicit control over which kinds of copies count as duplicates:
1. Binary identical (`exact_binary`)
2. Same content, different binary format (`different_format`)
3. Same content, different resolution (`different_resolution`)
4. Same content, non-geometrical graphical adjustments (`graphical_adjusted`)

**Decision:**
- `DedupSettings.enabled_criteria` stores an independent list of active `DupKind` values (default: `exact_binary`, `different_format`, `different_resolution`).
- Visual candidates from the pHash BK-tree (`phash_max_distance=14`) are verified with a 64×64 signature (`dedup/compare.py`) measuring **geometry similarity** (`max(ZNCC, Sobel edge correlation) >= 0.75`) and **RGB MAE** (`<= 12.0`).
- Geometrical edits (crops, flips, shifts) drop geometry similarity below `0.75` and are rejected even when `graphical_adjusted` is enabled.
- Unedited geometric matches (`RGB MAE <= 12.0`) are split by equal vs. different `(width, height)` into `different_format` and `different_resolution`; higher-MAE geometric matches are `graphical_adjusted`.

**Consequences:**
- Users can toggle any subset of the 4 criteria in Settings or on the Duplicates page.
- Enabling only `exact_binary` skips perceptual hashing and image comparison completely.
- `DupGroup.kind` values are `exact_binary | different_format | different_resolution | graphical_adjusted` (legacy rule kinds are mapped automatically).
