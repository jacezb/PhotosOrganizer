"""Export FastAPI OpenAPI schema to docs/reference/openapi.json.

Usage: python scripts/export_openapi.py [--check]   (run with the backend environment)
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

from photos_organizer.config import Settings
from photos_organizer.main import create_app

OUT = Path(__file__).resolve().parent.parent / "docs/reference/openapi.json"


def main() -> int:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        app = create_app(Settings(data_dir=Path(tmp)))
        schema = json.dumps(app.openapi(), indent=2, sort_keys=True) + "\n"
        app.state.engine.dispose()
    if "--check" in sys.argv:
        current = OUT.read_text(encoding="utf-8") if OUT.exists() else ""
        if current != schema:
            print("openapi.json is out of date; run scripts/export_openapi.py")
            return 1
        print("openapi docs OK")
        return 0
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(schema, encoding="utf-8")
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
