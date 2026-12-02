"""The news collector: Google News search feeds, in English and Hindi. No key needed.

Each channel in the settings lists its own searches. Headlines are saved once per channel.
"""
from __future__ import annotations

import email.utils
import time
import urllib.parse
import xml.etree.ElementTree as ET

from .. import db, net

SEARCH = "https://news.google.com/rss/search?"
EDITIONS = {"en": {"hl": "en-IN", "gl": "IN", "ceid": "IN:en"}, "hi": {"hl": "hi", "gl": "IN", "ceid": "IN:hi"}}


def search_url(q: str, lang: str, max_age_hours: int) -> str:
    age = f"{max_age_hours}h" if max_age_hours < 48 else f"{round(max_age_hours / 24)}d"
    return SEARCH + urllib.parse.urlencode({"q": f"{q} when:{age}", **EDITIONS[lang]})


def topic_url(name: str, lang: str, after, before) -> str:
    """A search for one exact name between two dates (after: that day or later, before: earlier than that day)."""
    return SEARCH + urllib.parse.urlencode({"q": f'"{name}" after:{after} before:{before}', **EDITIONS[lang]})


def parse_date(text: str | None) -> int | None:
    try:
        return int(email.utils.parsedate_to_datetime(text).timestamp())
    except (TypeError, ValueError):
        return None


def read(body: bytes) -> list[dict]:
    """A Google News feed -> headlines. Raises ValueError if it isn't a feed."""
    try:
        root = ET.fromstring(body)
    except ET.ParseError as e:
        raise ValueError(f"not a feed: {e}") from None
    out = []
    for it in root.iter("item"):
        title = (it.findtext("title") or "").strip()
        publisher = (it.findtext("source") or "").strip()
        if publisher and title.endswith(" - " + publisher):     # Google adds the outlet's name to every headline
            title = title[: -len(publisher) - 3].strip()
        link = (it.findtext("link") or "").strip()
        if title:
            out.append({"key": (it.findtext("guid") or link or title).strip(), "title": title, "url": link,
                        "publisher": publisher or None, "published_at": parse_date(it.findtext("pubDate"))})
    return out


def collect(settings, conn, now: int, pause: float = 1.0) -> dict:
    """Run every channel's searches. Returns {"searches", "headlines", "new", "problems"}."""
    max_age = settings.get("collect.news.max_age_hours")
    per_search = settings.get("collect.news.per_search")
    out = {"searches": 0, "headlines": 0, "new": 0, "problems": []}
    first = True
    for c in settings.channels("own"):
        for s in c["news"]:
            if not first and pause:
                time.sleep(pause)
            first = False
            try:
                r = net.get(search_url(s["q"], s["lang"], max_age))
                if r.status != 200:
                    raise net.NetError(f"HTTP {r.status}")
                found = [h for h in read(r.body)
                         if h["published_at"] is None or h["published_at"] >= now - max_age * 3600]
                found.sort(key=lambda h: -(h["published_at"] or 0))
                found = [{**h, "extra": {"q": s["q"], "lang": s["lang"]}} for h in found[:per_search]]
                out["new"] += db.save_items(conn, "news", c["slug"], found, now)
                out["headlines"] += len(found)
                out["searches"] += 1
            except (net.NetError, ValueError) as e:
                out["problems"].append(f"'{s['q']}' ({s['lang']}): {e}")
    conn.commit()
    return out
