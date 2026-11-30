"""Fail if a table or column in backend models is missing from docs/architecture/data-model.md.

No models exist before T1.3; the check is skipped until backend/photos_organizer/db/models.py appears.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODELS = ROOT / "backend/photos_organizer/db/models.py"
DOC = ROOT / "docs/architecture/data-model.md"


def main() -> int:
    if not MODELS.exists():
        print("data model check skipped (no models yet)")
        return 0
    src = MODELS.read_text(encoding="utf-8")
    doc = DOC.read_text(encoding="utf-8").lower()
    missing = []
    for table in re.findall(r'__tablename__\s*=\s*"(\w+)"', src):
        if table.lower() not in doc:
            missing.append(table)
    for col in re.findall(r"^\s+(\w+)\s*:\s*Mapped\[", src, flags=re.M):
        if col.lower() not in doc:
            missing.append(col)
    for m in missing:
        print("ERROR not documented:", m)
    print("data model docs OK" if not missing else f"{len(missing)} undocumented")
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
