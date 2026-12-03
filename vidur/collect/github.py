"""His GitHub projects for the scoreboard: each of his own public repositories' stars and forks, and its newest
release, read once a day from GitHub's public API (no key; 60 calls an hour are free). Plain code.

The GitHub name is in the settings (`business.github_user`); empty means this part does nothing.
"""
from __future__ import annotations

import datetime as dt
import urllib.parse

from .. import net

API = "https://api.github.com"
MAX_REPOS = 20                 # newest-pushed first; the release is read for each of these
HEADERS = {"Accept": "application/vnd.github+json"}


def collect(settings, conn, now: int) -> dict:
    user = (settings.get("business.github_user") or "").strip()
    if not user:
        return {"note": "no GitHub name in the settings (business.github_user)"}
    day = dt.datetime.fromtimestamp(now, settings.tz).date().isoformat()
    if conn.execute("SELECT 1 FROM github_repos WHERE day = ? LIMIT 1", (day,)).fetchone():
        return {"note": "already read today"}
    r = net.get(f"{API}/users/{urllib.parse.quote(user)}/repos?type=owner&sort=pushed&per_page=100", HEADERS)
    if r.status != 200:
        return {"problems": [f"GitHub said HTTP {r.status}"]}
    repos = [x for x in r.json() if isinstance(x, dict) and not x.get("fork") and not x.get("private")][:MAX_REPOS]
    problems = []
    for x in repos:
        release = None
        rel = net.get(f"{API}/repos/{x['full_name']}/releases/latest", HEADERS)
        if rel.status == 200:
            got = rel.json()
            release = f"{got.get('tag_name') or got.get('name') or '?'} {str(got.get('published_at') or '')[:10]}".strip()
        elif rel.status != 404:                  # 404: no release yet, which is fine
            problems.append(f"{x['name']}: release HTTP {rel.status}")
        conn.execute("INSERT OR REPLACE INTO github_repos (repo, day, stars, forks, release, pushed_at) "
                     "VALUES (?, ?, ?, ?, ?, ?)", (x["name"], day, x.get("stargazers_count") or 0,
                                                   x.get("forks_count") or 0, release, x.get("pushed_at")))
    return {"repos": len(repos), "problems": problems}
