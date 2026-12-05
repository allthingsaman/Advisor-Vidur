"""The calendar collector. For now: anime episodes airing in the next days, from AniList (no key needed).

Movie and game dates are a short hand-kept list in the settings ("releases") until a movie calendar
is tested from the server.
"""
from __future__ import annotations

import time

from .. import db, net

ANILIST = "https://graphql.anilist.co"
QUERY = """query ($from: Int, $to: Int, $page: Int) {
  Page(page: $page, perPage: 50) {
    pageInfo { hasNextPage }
    airingSchedules(airingAt_greater: $from, airingAt_lesser: $to, sort: TIME) {
      episode airingAt
      media { id isAdult popularity format countryOfOrigin title { romaji english } }
    }
  }
}"""
MAX_PAGES = 8


def read_anime(payload: dict) -> tuple[list[dict], bool]:
    """One page of AniList's reply -> (calendar entries, is there another page)."""
    try:
        page = payload["data"]["Page"]
        rows = page["airingSchedules"] or []
    except (KeyError, TypeError):
        raise ValueError("AniList's reply has no schedule in it") from None
    out = []
    for r in rows:
        m = r.get("media") or {}
        name = (m.get("title") or {}).get("english") or (m.get("title") or {}).get("romaji")
        if not name or m.get("isAdult") or not r.get("airingAt"):
            continue
        out.append({"key": f"anilist:{m.get('id')}:{r.get('episode')}", "title": f"{name} · episode {r.get('episode')}",
                    "url": f"https://anilist.co/anime/{m['id']}" if m.get("id") else None, "happens_at": r["airingAt"],
                    "extra": {"show": name, "episode": r.get("episode"), "popularity": m.get("popularity") or 0,
                              "format": m.get("format"), "country": m.get("countryOfOrigin")}})
    return out, bool((page.get("pageInfo") or {}).get("hasNextPage"))


def collect(settings, conn, now: int, pause: float = 1.0) -> dict:
    out = {"entries": 0, "new": 0, "problems": []}
    wanted = {cal for c in settings.channels("own") for cal in c["calendars"]}
    if "anime" not in wanted:
        return out
    until = now + settings.get("collect.anime.days_ahead") * 86400
    try:
        for page in range(1, MAX_PAGES + 1):
            if page > 1 and pause:
                time.sleep(pause)
            r = net.post_json(ANILIST, {"query": QUERY, "variables": {"from": now, "to": until, "page": page}})
            if r.status != 200:
                raise net.NetError(f"AniList: HTTP {r.status}")
            found, more = read_anime(r.json())
            out["new"] += db.save_items(conn, "calendar", "anime", found, now)
            out["entries"] += len(found)
            if not more:
                break
    except (net.NetError, ValueError) as e:
        out["problems"].append(str(e))
    conn.commit()
    return out
