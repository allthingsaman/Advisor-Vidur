"""The trends collector: Google Trends "Trending now" for one country. No key needed.

A side signal only: most of it is cricket, weather and politics. The brief shows a trend only when
it touches one of the owner's niches.
"""
from __future__ import annotations

import xml.etree.ElementTree as ET

from .. import db, net
from .news import parse_date

FEED = "https://trends.google.com/trending/rss?geo="
HT = {"ht": "https://trends.google.com/trending/rss"}


def read(body: bytes) -> list[dict]:
    """The trends feed -> searches that are trending, each with the headlines Google links to it."""
    try:
        root = ET.fromstring(body)
    except ET.ParseError as e:
        raise ValueError(f"not a feed: {e}") from None
    out = []
    for it in root.iter("item"):
        title = (it.findtext("title") or "").strip()
        if not title:
            continue
        published = parse_date(it.findtext("pubDate"))
        news = [{"title": (n.findtext("ht:news_item_title", "", HT) or "").strip(),
                 "url": n.findtext("ht:news_item_url", None, HT),
                 "publisher": n.findtext("ht:news_item_source", None, HT)}
                for n in it.findall("ht:news_item", HT)]
        out.append({"key": f"{title.lower()}|{(published or 0) // 86400}", "title": title, "published_at": published,
                    "extra": {"traffic": it.findtext("ht:approx_traffic", None, HT),
                              "news": [n for n in news if n["title"]][:3]}})
    return out


def collect(settings, conn, now: int) -> dict:
    geo = settings.get("collect.trends.geo")
    out = {"trends": 0, "new": 0, "problems": []}
    try:
        r = net.get(FEED + geo)
        if r.status != 200:
            raise net.NetError(f"HTTP {r.status}")
        found = read(r.body)
        out["new"] = db.save_items(conn, "trends", geo, found, now)
        out["trends"] = len(found)
    except (net.NetError, ValueError) as e:
        out["problems"].append(str(e))
    conn.commit()
    return out
