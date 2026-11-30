"""Set task statuses in docs/agent/IMPLEMENTATION_PLAN.md and re-sync PROGRESS.md.

Usage: python scripts/set_status.py done T2.1 T2.2 ...   (or: todo | progress)
       python scripts/set_status.py done M2              (all tasks of a milestone)
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLAN = ROOT / "docs/agent/IMPLEMENTATION_PLAN.md"
LABEL = {"todo": "☐ todo", "progress": "◐ in progress", "done": "☑ done"}


def main() -> int:
    status, targets = sys.argv[1], sys.argv[2:]
    text = PLAN.read_text(encoding="utf-8")
    lines = text.splitlines()
    current = ""
    changed = 0
    for i, line in enumerate(lines):
        m = re.match(r"###\s+(T\d+\.\d+)\s", line)
        if m:
            current = m.group(1)
        if current and "Status:" in line:
            wanted = any(
                current == t or (re.fullmatch(r"M\d+", t) and current.startswith("T" + t[1:] + "."))
                for t in targets
            )
            if wanted:
                lines[i] = re.sub(r"Status:\s*[☐◐☑]\s*(todo|in progress|done)", f"Status: {LABEL[status]}", line)
                changed += 1
            current = ""
    PLAN.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"updated {changed} task(s)")
    return subprocess.call([sys.executable, str(ROOT / "scripts/check_progress.py"), "--sync"])


if __name__ == "__main__":
    sys.exit(main())
