"""The work feed: what he built in his projects, as short notes Vidur can turn into LinkedIn posts.

One Markdown file, `worklog.md` in Vidur's data folder (private/ on the laptop, ~/.hermes/vidur/ on the server):

    ## 2026-12-03 · ClipKaro
    - v2.17: round logos for every brand
    - Fix: captions no longer cut a word in half

On the laptop `python -m vidur worklog scan` adds each project's git commit lines (the projects are the git folders
inside `linkedin.work_folder`), `python -m vidur worklog add "ClipKaro: a note"` adds one by hand, and
`scripts/worklog.sh sync` does the scan and sends the file to the server (a daily timer can do it: `install`).
Vidur only reads the file. Plain code.
"""
from __future__ import annotations

import datetime as dt
import re
import subprocess
from pathlib import Path

FILE = "worklog.md"
HEAD = re.compile(r"^## (\d{4}-\d{2}-\d{2}) · (.+?)\s*$")
SKIP = re.compile(r"^(merge|wip|bump|update readme|typo)\b", re.I)
PER_DAY = 8                     # commit lines kept per project per day
LONGEST = 200                   # a longer commit line keeps its first sentence (or is cut at a word)


def parse(text: str) -> list[dict]:
    """[{"day", "project", "lines"}] in file order."""
    out, cur = [], None
    for line in text.splitlines():
        m = HEAD.match(line)
        if m:
            cur = {"day": m.group(1), "project": m.group(2), "lines": []}
            out.append(cur)
        elif cur is not None and line.strip().startswith("- "):
            cur["lines"].append(line.strip()[2:].strip())
    return out


def render(entries: list[dict]) -> str:
    entries = sorted(entries, key=lambda e: (e["day"], e["project"].lower()), reverse=True)
    parts = ["# Work log (Vidur reads it for LinkedIn drafts)\n"]
    for e in entries:
        if e["lines"]:
            parts.append(f"## {e['day']} · {e['project']}\n" + "\n".join(f"- {x}" for x in e["lines"]) + "\n")
    return "\n".join(parts)


def merge(old: list[dict], new: list[dict]) -> list[dict]:
    by = {(e["day"], e["project"]): {**e, "lines": list(e["lines"])} for e in old}
    for e in new:
        cur = by.setdefault((e["day"], e["project"]), {"day": e["day"], "project": e["project"], "lines": []})
        for line in e["lines"]:
            if line not in cur["lines"]:
                cur["lines"].append(line)
    return list(by.values())


def read(home) -> list[dict]:
    p = Path(home) / FILE
    return parse(p.read_text(encoding="utf-8")) if p.is_file() else []


def write(home, entries: list[dict]) -> Path:
    p = Path(home) / FILE
    p.write_text(render(entries), encoding="utf-8")
    p.chmod(0o600)
    return p


def add(home, text: str, day: dt.date) -> dict:
    """ "ClipKaro: round logos for every brand" -> a note for today under that project."""
    project, _, note = text.partition(":") if ":" in text else ("General", "", text)
    e = {"day": day.isoformat(), "project": project.strip() or "General", "lines": [" ".join(note.split())]}
    write(home, merge(read(home), [e]))
    return e


def short(line: str) -> str:
    line = " ".join(line.split())
    if len(line) <= LONGEST:
        return line
    end = line.find(". ", 40)
    if 0 < end < LONGEST:
        return line[:end + 1]
    return line[:LONGEST].rsplit(" ", 1)[0].rstrip(",;:") + " …"


def scan(folder, days: int = 7, run=subprocess.run) -> list[dict]:
    """Each git project inside `folder`: its commit lines of the last `days` days, by day."""
    out = []
    for repo in sorted(Path(folder).expanduser().iterdir()) if Path(folder).expanduser().is_dir() else []:
        if not (repo / ".git").exists():
            continue
        r = run(["git", "-C", str(repo), "log", f"--since={days}.days", "--no-merges", "--date=short",
                 "--pretty=%ad\t%s"], capture_output=True, text=True, timeout=30)
        if r.returncode != 0:
            continue
        by_day: dict[str, list[str]] = {}
        for line in r.stdout.splitlines():
            day, _, subject = line.partition("\t")
            subject = short(subject)
            if subject and not SKIP.match(subject) and len(by_day.setdefault(day, [])) < PER_DAY:
                by_day[day].append(subject)
        out += [{"day": d, "project": repo.name, "lines": lines} for d, lines in by_day.items() if lines]
    return out


def recent(home, today: dt.date, days: int = 14) -> list[dict]:
    since = (today - dt.timedelta(days=days)).isoformat()
    return [e for e in read(home) if e["day"] >= since]
