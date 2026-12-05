"""Web search for the auto-DM's short answers, through Tavily's free plan (about 1,000 searches a month, no card;
his ask of 5 Dec 2026: "we need to add a web search").

Only public text goes out: a reel's topic and a stranger's public comment (@mentions and links taken out), never
the owner's own details. Searches are counted per day (his day) for all auto-DMs together, against
instagram.autodm_defaults.web_searches_per_day. With no key, the day's searches used, or a failed call, the caller
answers from the caption alone, as before. Tested without internet (net.set_transport).
"""
from __future__ import annotations

import datetime as dt
import os
import re
import time

from . import db, keys, net
from .words import cut

OWN_PAGES = re.compile(r"^https?://([\w-]+\.)*tavily\.com(/|$)", re.I)
URL = "https://api.tavily.com/search"
KEY = "TAVILY_API_KEY"
META = "websearch_day"
QUERY_MAX = 350                  # Tavily takes up to 400 characters
RESULTS = 3
SNIPPET = 300


def key(settings, environ: dict | None = None) -> str:
    """The Tavily key from the key file or the environment, or "" when there is none."""
    real = environ is None
    environ = dict(os.environ) if real else dict(environ)
    env: dict[str, str] = {}
    for f in (environ.get("VIDUR_KEYS_FILE", ""), settings.get("keys.file", ""), "~/.hermes/.env" if real else ""):
        if f:
            env = {**keys.read_env_file(f), **env}
    env.update(environ)
    k = env.get(KEY, "").strip()
    if k:
        keys.hide(k)
    return k


def _day(settings, now: int) -> str:
    return dt.datetime.fromtimestamp(now, settings.tz).date().isoformat()


def used_today(settings, conn, now: int | None = None, counter: str = META) -> int:
    now = int(now if now is not None else time.time())
    got = db.get_meta(conn, counter) or {}
    return int(got.get("n") or 0) if isinstance(got, dict) and got.get("day") == _day(settings, now) else 0


def _count(settings, conn, now: int, counter: str = META) -> None:
    db.set_meta(conn, counter, {"day": _day(settings, now), "n": used_today(settings, conn, now, counter) + 1})
    conn.commit()


def query_of(*parts: str) -> str:
    """One search line from public text: @mentions and links out, spaces squeezed, cut to Tavily's size."""
    text = " ".join(str(p or "") for p in parts)
    text = re.sub(r"@\S+", " ", text)
    text = re.sub(r"(?i)\bhttps?://\S+|\bwww\.\S+", " ", text)
    return re.sub(r"\s+", " ", text).strip()[:QUERY_MAX]


def search(settings, conn, query: str, cap: int, now: int | None = None, environ: dict | None = None,
           counter: str = META, news_days: int = 0) -> tuple[list[dict], str]:
    """(results, why). Results: up to 3 of {"title", "url", "content"} (content cut short). why is "" when the search
    ran, else "no key", "cap" (the day's searches are used), "empty" or the failure, safe to show.
    `counter` keeps a day's count apart per use (the auto-DM's, the Instagram posts'); `news_days` > 0 searches only
    news of the last that many days."""
    results, _, why = search_full(settings, conn, query, cap, now, environ, counter, news_days)
    return results, why


def search_full(settings, conn, query: str, cap: int, now: int | None = None, environ: dict | None = None,
                counter: str = META, news_days: int = 0, images: bool = False) -> tuple[list[dict], list[str], str]:
    """Like search(), and with `images` also the addresses of the pictures the search found (same one search):
    (results, image addresses, why)."""
    now = int(now if now is not None else time.time())
    q = query_of(query)
    if not q:
        return [], [], "empty"
    k = key(settings, environ)
    if not k:
        return [], [], "no key"
    if used_today(settings, conn, now, counter) >= int(cap or 0):
        return [], [], "cap"
    _count(settings, conn, now, counter)                # counted when tried: a free plan's searches are few
    ask = {"query": q, "search_depth": "basic", "max_results": RESULTS, "include_answer": False}
    if news_days:
        ask.update(topic="news", days=int(news_days))
    if images:
        ask["include_images"] = True
    try:
        r = net.post_json(URL, ask, {"Authorization": f"Bearer {k}"}, timeout=20)
        data = r.json() if r.status == 200 else None
    except net.NetError as e:
        return [], [], keys.scrub(f"the search failed: {e}")[:160]
    if not isinstance(data, dict):
        return [], [], f"the search failed (HTTP {r.status})"
    out = []
    for x in data.get("results") or []:
        if isinstance(x, dict) and OWN_PAGES.search(str(x.get("url") or "")):
            continue                                    # the search service's own pages are never a source (5 Dec 2026)
        if isinstance(x, dict) and (x.get("content") or x.get("title")):
            out.append({"title": cut(str(x.get("title") or ""), 120), "url": str(x.get("url") or ""),
                        "content": cut(re.sub(r"\s+", " ", str(x.get("content") or "")), SNIPPET)})
    pictures = []
    for x in data.get("images") or []:
        url = x if isinstance(x, str) else str(x.get("url") or "") if isinstance(x, dict) else ""
        if url.startswith("http"):
            pictures.append(url)
    return out[:RESULTS], pictures[:8], ""


def notes(results: list[dict]) -> str:
    """The results as one short text for the AI."""
    return " | ".join(f"{r['title']}: {r['content']}".strip(": ") for r in results)
