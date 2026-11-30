"""Check that docs/agent/PROGRESS.md mirrors task statuses in IMPLEMENTATION_PLAN.md.

Usage:
  python scripts/check_progress.py          # verify (exit 1 on mismatch)
  python scripts/check_progress.py --sync   # regenerate the task table + milestone summary in PROGRESS.md
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLAN = ROOT / "docs/agent/IMPLEMENTATION_PLAN.md"
PROGRESS = ROOT / "docs/agent/PROGRESS.md"
BEGIN, END = "<!-- TASKS:BEGIN -->", "<!-- TASKS:END -->"
SYMBOL = {"todo": "☐", "in progress": "◐", "done": "☑"}


def parse_plan() -> list[tuple[str, str, str]]:
    tasks: list[tuple[str, str, str]] = []
    current: tuple[str, str] | None = None
    for line in PLAN.read_text(encoding="utf-8").splitlines():
        m = re.match(r"###\s+(T\d+\.\d+)\s+[–-]\s+(.*)", line)
        if m:
            current = (m.group(1), m.group(2).strip())
            continue
        s = re.search(r"Status:\s*([☐◐☑])\s*(todo|in progress|done)", line)
        if s and current:
            tasks.append((current[0], current[1], s.group(1)))
            current = None
    return tasks


def render(tasks: list[tuple[str, str, str]]) -> str:
    out = ["| Milestone | Done / Total | % |", "|---|---|---|"]
    ms: dict[str, list[str]] = {}
    for tid, _, st in tasks:
        ms.setdefault(tid.split(".")[0], []).append(st)
    for m, sts in ms.items():
        d = sts.count("☑")
        out.append(f"| {m.replace('T', 'M')} | {d} / {len(sts)} | {round(100 * d / len(sts))}% |")
    out += ["", "| Task | Title | Status |", "|---|---|---|"]
    out += [f"| {t} | {title} | {st} |" for t, title, st in tasks]
    return "\n".join(out)


def parse_progress() -> dict[str, str]:
    text = PROGRESS.read_text(encoding="utf-8")
    block = text.split(BEGIN)[1].split(END)[0] if BEGIN in text else ""
    return dict(re.findall(r"\|\s*(T\d+\.\d+)\s*\|[^|]*\|\s*([☐◐☑])\s*\|", block))


def main() -> int:
    tasks = parse_plan()
    if not tasks:
        print("No tasks parsed from plan")
        return 1
    if "--sync" in sys.argv:
        text = PROGRESS.read_text(encoding="utf-8")
        head, rest = text.split(BEGIN)
        tail = rest.split(END)[1]
        PROGRESS.write_text(f"{head}{BEGIN}\n{render(tasks)}\n{END}{tail}", encoding="utf-8")
        print(f"Synced {len(tasks)} tasks")
        return 0
    prog = parse_progress()
    errors = [f"{t}: plan={st} progress={prog.get(t)}" for t, _, st in tasks if prog.get(t) != st]
    errors += [f"{t}: in PROGRESS but not in plan" for t in prog if t not in {x[0] for x in tasks}]
    log = PROGRESS.read_text(encoding="utf-8").split("## Session log")[-1]
    errors += [f"{t}: done but no log entry mentioning it" for t, _, st in tasks if st == "☑" and t not in log]
    for e in errors:
        print("ERROR", e)
    print("progress OK" if not errors else f"{len(errors)} problem(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
