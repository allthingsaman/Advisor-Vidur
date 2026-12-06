"""Web search for the auto-DM's short answers, through Tavily's free plan (about 1,000 searches a month, no card;
his ask of 5 Dec 2026: "we need to add a web search").

Only public text goes out: a reel's topic and a stranger's public comment (@mentions and links taken out), never
the owner's own details. Searches are counted per day (his day) for all auto-DMs together, against
instagram.autodm_defaults.web_searches_per_day. With no key, the day's searches used, or a failed call, the caller
answers from the caption alone, as before. Tested without internet (net.set_transport).

Several keys (1.8.4, his word, 6 Dec 2026: "if one ends, you can use the other one, and so on"): TAVILY_API_KEY,
TAVILY_API_KEY_2, TAVILY_API_KEY_3 … are used in turn, by their number, with TAVILY_API_KEY last: Hermes' own web
search in the chat can only use that one, so it is kept for the chat. A key Tavily refuses is put aside (its month's
searches used up: 12 hours, then tried again; busy: 10 minutes; a wrong or closed key: a day) and the same search goes
to the next key at once. news() says once when a key is wrong and once a day when all are used up.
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
KEY_NAME = re.compile(r"^TAVILY_API_KEY(?:_(\d+))?$")
META = "websearch_day"
KEYS_META = "websearch_keys"      # {key name: {"until", "why", "at"}}: keys Tavily refused, put aside until then
TOLD_META = "websearch_told"      # what news() already said: {"wrong": [names], "all_out": day}
SET_ASIDE = {401: ("wrong or closed", 86400), 403: ("wrong or closed", 86400), 429: ("busy", 600),
             432: ("used up", 12 * 3600), 433: ("used up", 12 * 3600)}
QUERY_MAX = 350                  # Tavily takes up to 400 characters
RESULTS = 3
SNIPPET = 300


def _env(settings, environ: dict | None) -> dict[str, str]:
    real = environ is None
    environ = dict(os.environ) if real else dict(environ)
    env: dict[str, str] = {}
    for f in (environ.get("VIDUR_KEYS_FILE", ""), settings.get("keys.file", ""), "~/.hermes/.env" if real else ""):
        if f:
            env = {**keys.read_env_file(f), **env}
    env.update(environ)
    return env


def all_keys(settings, environ: dict | None = None) -> list[tuple[str, str]]:
    """Every Tavily key as (name, key), in the order they are used: by number, TAVILY_API_KEY last. The same key under
    two names counts once."""
    env = _env(settings, environ)
    named = sorted(((int(m.group(1) or 1), n) for n in env if (m := KEY_NAME.match(n)) and env[n].strip()))
    order = [n for _, n in named if n != KEY] + [n for _, n in named if n == KEY]
    out, seen = [], set()
    for n in order:
        v = env[n].strip()
        if v not in seen:
            seen.add(v)
            keys.hide(v)
            out.append((n, v))
    return out


def key(settings, environ: dict | None = None) -> str:
    """A Tavily key from the key file or the environment (the first one used), or "" when there is none."""
    got = all_keys(settings, environ)
    return got[0][1] if got else ""


def set_aside(conn, now: int | None = None) -> dict:
    """The keys put aside right now: {name: {"until", "why", "at"}}."""
    now = int(now if now is not None else time.time())
    got = db.get_meta(conn, KEYS_META) or {}
    return {n: v for n, v in got.items() if isinstance(v, dict) and int(v.get("until") or 0) > now}


def news(settings, conn, now: int | None = None, environ: dict | None = None) -> list[str]:
    """Lines for his chat, each said once: a key Tavily calls wrong or closed, and (once a day) all keys used up."""
    now = int(now if now is not None else time.time())
    ks = all_keys(settings, environ)
    if not ks:
        return []
    aside = set_aside(conn, now)
    told = db.get_meta(conn, TOLD_META) or {}
    out = []
    wrong = [n for n, v in aside.items() if v.get("why") == "wrong or closed" and n not in (told.get("wrong") or [])]
    if wrong:
        out.append("Vidur · web search: Tavily refused " + ", ".join(wrong) + " (a wrong or closed key). Check "
                   + ("it" if len(wrong) == 1 else "them") + " in your key file.")
    if wrong or set(told.get("wrong") or []) - set(aside):     # a key fixed and refused again is told again
        told["wrong"] = [n for n in (told.get("wrong") or []) if n in aside] + wrong
    if all(aside.get(n, {}).get("why") in ("used up", "wrong or closed") for n, _ in ks) and told.get("all_out") != _day(settings, now):
        out.append(f"Vidur · web search: all {len(ks)} Tavily keys are used up for now (each has about 1,000 "
                   "searches a month). Instagram posts wait for a second source and auto-DMs answer from the caption "
                   "until one works again.")
        told["all_out"] = _day(settings, now)
    if told != (db.get_meta(conn, TOLD_META) or {}):
        db.set_meta(conn, TOLD_META, told)
        conn.commit()
    return out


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


def search(settings, conn, query: str, cap: int | None, now: int | None = None, environ: dict | None = None,
           counter: str = META, news_days: int = 0) -> tuple[list[dict], str]:
    """(results, why). Results: up to 3 of {"title", "url", "content"} (content cut short). why is "" when the search
    ran, else "no key", "cap" (the day's searches are used; cap None: no daily limit), "used up" (every key is put
    aside), "empty" or the failure, safe to show.
    `counter` keeps a day's count apart per use (the auto-DM's, the Instagram posts'); `news_days` > 0 searches only
    news of the last that many days."""
    results, _, why = search_full(settings, conn, query, cap, now, environ, counter, news_days)
    return results, why


def search_full(settings, conn, query: str, cap: int | None, now: int | None = None, environ: dict | None = None,
                counter: str = META, news_days: int = 0, images: bool = False) -> tuple[list[dict], list[str], str]:
    """Like search(), and with `images` also the addresses of the pictures the search found (same one search):
    (results, image addresses, why)."""
    now = int(now if now is not None else time.time())
    q = query_of(query)
    if not q:
        return [], [], "empty"
    ks = all_keys(settings, environ)
    if not ks:
        return [], [], "no key"
    if cap is not None and used_today(settings, conn, now, counter) >= int(cap):
        return [], [], "cap"
    aside = set_aside(conn, now)
    ready = [(n, k) for n, k in ks if n not in aside]
    if not ready:
        return [], [], _refused([v.get("why") for v in aside.values()])
    _count(settings, conn, now, counter)                # counted when tried, once a search, whatever the keys
    ask = {"query": q, "search_depth": "basic", "max_results": RESULTS, "include_answer": False}
    if news_days:
        ask.update(topic="news", days=int(news_days))
    if images:
        ask["include_images"] = True
    data, refused = None, []
    for name, k in ready:
        try:
            r = net.post_json(URL, ask, {"Authorization": f"Bearer {k}"}, timeout=20)
        except net.NetError as e:                       # the internet, not the key: the next key wouldn't help
            return [], [], keys.scrub(f"the search failed: {e}")[:160]
        if r.status in SET_ASIDE:                       # this key can't search now: the next one, at once
            why, wait = SET_ASIDE[r.status]
            got = db.get_meta(conn, KEYS_META) or {}
            got[name] = {"until": now + wait, "why": why, "at": now}
            db.set_meta(conn, KEYS_META, got)
            conn.commit()
            refused.append(why)
            continue
        data = r.json() if r.status == 200 else None
        if not isinstance(data, dict):
            return [], [], f"the search failed (HTTP {r.status})"
        break
    if not isinstance(data, dict):
        return [], [], _refused(refused)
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


def _refused(whys: list) -> str:
    """Why no key could search: "used up" when a key's month is used, else what Tavily said about the key."""
    return "used up" if "used up" in whys or not whys else f"Tavily refused the key ({whys[-1]})"


def notes(results: list[dict]) -> str:
    """The results as one short text for the AI."""
    return " | ".join(f"{r['title']}: {r['content']}".strip(": ") for r in results)
