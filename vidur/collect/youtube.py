"""The YouTube collector: each channel's newest long videos, Shorts and live streams, with their views.

Two ways in. With a YouTube API key it uses the official API (exact numbers, and it works from a
cloud server). Without a key, or once the day's points are used, it reads YouTube's public feeds
(the newest 15 of each kind, views included).

YouTube keeps three ready-made lists per channel: long videos, Shorts and live streams. Reading them
separately is how a video's kind is known for certain.
"""
from __future__ import annotations

import calendar
import datetime as dt
import re
import urllib.parse
import xml.etree.ElementTree as ET

from .. import db, net
from ..keys import KeyPool, NoKey, day_of

API = "https://www.googleapis.com/youtube/v3/"
FEED = "https://www.youtube.com/feeds/videos.xml?playlist_id="
LISTS = {"long": "UULF", "short": "UUSH", "live": "UULV"}       # list id = this + the channel id without "UC"
SETTING = {"long": "long", "short": "shorts", "live": "live"}    # the name of each kind in collect.youtube
QUOTA_REASONS = {"quotaExceeded", "dailyLimitExceeded", "rateLimitExceeded", "userRateLimitExceeded"}
NS = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015",
      "media": "http://search.yahoo.com/mrss/"}


class OutOfPoints(Exception):
    """The API can't be used any more today (no key, or the free points are used). The feeds take over."""


# --- reading replies (no network: these are what the tests run on saved files) ----------------------

def parse_time(iso: str | None) -> int | None:
    if not iso:
        return None
    try:
        return calendar.timegm(dt.datetime.fromisoformat(iso.replace("Z", "+00:00")).utctimetuple())
    except ValueError:
        return None


def parse_duration(iso: str | None) -> int | None:
    """"PT3M26S" -> 206. An upcoming live stream says "P0D" -> 0."""
    m = re.fullmatch(r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?", iso or "")
    if not m:
        return None
    d, h, mi, s = (int(x or 0) for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + s


def _int(value) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def read_channels(payload: dict) -> list[dict]:
    out = []
    for it in (payload or {}).get("items") or []:
        st = it.get("statistics") or {}
        out.append({"id": it["id"], "name": (it.get("snippet") or {}).get("title"),
                    "country": (it.get("snippet") or {}).get("country"),
                    "subscribers": None if st.get("hiddenSubscriberCount") else _int(st.get("subscriberCount")),
                    "total_views": _int(st.get("viewCount")), "video_count": _int(st.get("videoCount"))})
    return out


def read_list(payload: dict) -> list[str]:
    """The video ids in one of a channel's lists, newest first."""
    return [it["contentDetails"]["videoId"] for it in (payload or {}).get("items") or []
            if (it.get("contentDetails") or {}).get("videoId")]


def read_videos(payload: dict) -> list[dict]:
    out = []
    for it in (payload or {}).get("items") or []:
        sn, st = it.get("snippet") or {}, it.get("statistics") or {}
        live = sn.get("liveBroadcastContent")
        out.append({"id": it["id"], "channel_id": sn.get("channelId"), "title": sn.get("title"),
                    "published_at": parse_time(sn.get("publishedAt")),
                    "duration_s": parse_duration((it.get("contentDetails") or {}).get("duration")),
                    "views": _int(st.get("viewCount")), "likes": _int(st.get("likeCount")),
                    "comments": _int(st.get("commentCount")),
                    "status": live if live in ("upcoming", "live") else None})
    return out


def read_feed(body: bytes) -> tuple[dict, list[dict]]:
    """A public feed -> (the channel's id and name, its videos). Raises ValueError if it isn't a feed."""
    try:
        root = ET.fromstring(body)
    except ET.ParseError as e:
        raise ValueError(f"not a feed: {e}") from None
    channel = {"id": root.findtext("yt:channelId", None, NS), "name": root.findtext("a:author/a:name", None, NS)}
    videos = []
    for e in root.findall("a:entry", NS):
        stats = e.find("media:group/media:community/media:statistics", NS)
        stars = e.find("media:group/media:community/media:starRating", NS)
        videos.append({"id": e.findtext("yt:videoId", None, NS), "channel_id": e.findtext("yt:channelId", None, NS),
                       "title": e.findtext("a:title", None, NS),
                       "published_at": parse_time(e.findtext("a:published", None, NS)),
                       "views": _int(stats.get("views")) if stats is not None else None,
                       "likes": _int(stars.get("count")) if stars is not None else None})
    return channel, [v for v in videos if v["id"]]


def read_page(payload: dict) -> tuple[list[tuple[str, int | None]], str | None]:
    """One page of a channel's list -> ([(video id, when it was published)], the next page's token or None)."""
    rows = []
    for it in (payload or {}).get("items") or []:
        cd = it.get("contentDetails") or {}
        if cd.get("videoId"):
            rows.append((cd["videoId"], parse_time(cd.get("videoPublishedAt"))))
    return rows, (payload or {}).get("nextPageToken")


def read_search(payload: dict) -> list[dict]:
    """Search results -> the videos found, each with its channel."""
    out = []
    for it in (payload or {}).get("items") or []:
        sn, vid = it.get("snippet") or {}, (it.get("id") or {}).get("videoId")
        if vid and sn.get("channelId"):
            out.append({"video_id": vid, "channel_id": sn["channelId"], "channel_name": sn.get("channelTitle"),
                        "title": sn.get("title"), "published_at": parse_time(sn.get("publishedAt"))})
    return out


# --- the calls -----------------------------------------------------------------------------------

def _api(pool: KeyPool, path: str, soft: frozenset = frozenset(), **params):
    """One API call (1 point). Returns the reply, or None for "not found".
    `soft`: refusal reasons that are about the thing asked for (like "commentsDisabled"), not about the key: those
    raise a plain NetError and never rest the key for the day."""
    try:
        key = pool.pick("youtube")
    except NoKey as e:
        raise OutOfPoints(str(e)) from None
    r = net.get(API + path + "?" + urllib.parse.urlencode(params), {"X-goog-api-key": key.reveal()})
    pool.used(key, units=0 if path == "search" else 1)   # a search has its own daily allowance (counted in search())
    if r.status == 200:
        return r.json()
    if r.status == 404:
        return None
    try:
        err = r.json().get("error") or {}
        reason = ((err.get("errors") or [{}])[0].get("reason")) or err.get("status") or ""
        message = err.get("message") or ""
    except (net.NetError, AttributeError):
        reason, message = "", r.text[:120]
    if reason in soft:
        raise net.NetError(f"YouTube API {path}: {reason}")
    if r.status in (403, 429) and reason in QUOTA_REASONS:
        pool.block_for_today(key, "today's free YouTube points are used")
        raise OutOfPoints("today's free YouTube points are used")
    if r.status in (401, 403) or (r.status == 400 and "api key" in message.lower()):
        pool.block_for_today(key, f"YouTube refused the key ({reason or r.status})")
        raise OutOfPoints(f"YouTube refused the key ({reason or r.status})")
    raise net.NetError(f"YouTube API {path}: HTTP {r.status} {reason} {message}"[:200])


# Searches have their own daily allowance (100 calls a day since 2026, 1 point each, outside the 10,000 points), so
# they are counted apart and never charged to the points. Vidur's cap (limits.youtube.searches_per_day) keeps a margin.
SEARCH_SERVICE = "youtube_search"


def searches_today(conn, now: float) -> int:
    row = conn.execute("SELECT SUM(calls) FROM usage WHERE day = ? AND service = ?",
                       (day_of("youtube", now), SEARCH_SERVICE)).fetchone()
    return row[0] or 0


def search(pool: KeyPool, conn, now: float, cap: int | None, **params) -> list[dict]:
    """One YouTube search for videos. Raises OutOfPoints when today's searches (Vidur's own cap) are used."""
    if conn is not None and cap is not None and searches_today(conn, now) >= cap:
        raise OutOfPoints(f"today's {cap} YouTube searches are used")
    found = read_search(_api(pool, "search", part="snippet", type="video", maxResults=50, **params))
    if conn is not None:
        ident = (day_of("youtube", now), SEARCH_SERVICE, "searches")
        conn.execute("INSERT OR IGNORE INTO usage (day, service, key_name) VALUES (?, ?, ?)", ident)
        conn.execute("UPDATE usage SET calls = calls + 1 WHERE day = ? AND service = ? AND key_name = ?", ident)
        conn.commit()
    return found


def channel_numbers(pool: KeyPool, channel_ids: list[str]) -> list[dict]:
    """Name, subscribers and totals for many channels: one point per 50."""
    out = []
    for i in range(0, len(channel_ids), 50):
        out += read_channels(_api(pool, "channels", part="snippet,statistics", id=",".join(channel_ids[i:i + 50])))
    return out


def channel_by_handle(pool: KeyPool, handle: str) -> dict | None:
    found = read_channels(_api(pool, "channels", part="snippet,statistics", forHandle=handle))
    return found[0] if found else None


def audio_languages(pool: KeyPool, video_ids: list[str]) -> dict[str, str | None]:
    """The spoken language YouTube has on record for each video (often missing, sometimes wrong). 1 point per 50."""
    out = {}
    for i in range(0, len(video_ids), 50):
        for it in (_api(pool, "videos", part="snippet", id=",".join(video_ids[i:i + 50])) or {}).get("items") or []:
            out[it["id"]] = (it.get("snippet") or {}).get("defaultAudioLanguage")
    return out


def feed_videos(channel_id: str, kinds=("long", "short")) -> list[dict]:
    """A channel's newest videos from the free public feeds (up to 15 of each kind), each marked with its kind."""
    out = []
    for kind in kinds:
        r = net.get(FEED + _list_id(kind, channel_id))
        if r.status == 404:
            continue
        if r.status != 200:
            raise net.NetError(f"YouTube feed: HTTP {r.status}")
        out += [{**v, "kind": kind} for v in read_feed(r.body)[1]]
    return out


def history(conn, pool: KeyPool, channel_id: str, since: int, now: int, kinds=("long", "short", "live"),
            max_pages: int = 40) -> int:
    """Every video a channel published since `since`, not only the newest few. About 2 points per 50 videos."""
    saved = 0
    for kind in kinds:
        ids, token, pages = [], None, 0
        while pages < max_pages:
            params = {"part": "contentDetails", "playlistId": _list_id(kind, channel_id), "maxResults": 50}
            if token:
                params["pageToken"] = token
            rows, token = read_page(_api(pool, "playlistItems", **params))
            pages += 1
            ids += [vid for vid, at in rows if at is None or at >= since]
            if not token or not rows or any(at is not None and at < since for _, at in rows):
                break
        for i in range(0, len(ids), 50):
            for v in read_videos(_api(pool, "videos", part="snippet,statistics,contentDetails",
                                      id=",".join(ids[i:i + 50]))):
                db.save_video(conn, {**v, "channel_id": channel_id, "kind": kind}, now)
                saved += 1
        conn.commit()
    return saved


def _list_id(kind: str, channel_id: str) -> str:
    return LISTS[kind] + channel_id[2:]


def _channel_by_api(conn, pool, c: dict, want: dict, now: int) -> int:
    saved = 0
    for kind, n in want.items():
        if not n:
            continue
        ids = read_list(_api(pool, "playlistItems", part="contentDetails", playlistId=_list_id(kind, c["youtube_id"]),
                             maxResults=n))
        for i in range(0, len(ids), 50):
            for v in read_videos(_api(pool, "videos", part="snippet,statistics,contentDetails",
                                      id=",".join(ids[i:i + 50]))):
                db.save_video(conn, {**v, "channel_id": c["youtube_id"], "kind": kind}, now)
                saved += 1
    return saved


def _channel_by_feed(conn, c: dict, want: dict, now: int) -> int:
    saved = 0
    for kind, n in want.items():
        if not n:
            continue
        r = net.get(FEED + _list_id(kind, c["youtube_id"]))
        if r.status == 404:
            continue                    # the channel has no videos of this kind
        if r.status != 200:
            raise net.NetError(f"YouTube feed: HTTP {r.status}")
        info, videos = read_feed(r.body)
        if info.get("name"):
            db.save_channel(conn, _row(c, {"name": info["name"]}), now)
        for v in videos[:n]:
            db.save_video(conn, {**v, "channel_id": c["youtube_id"], "kind": kind}, now)
            saved += 1
    return saved


def _row(c: dict, numbers: dict | None = None) -> dict:
    return {"id": c["youtube_id"], "slug": c["slug"], "name": c["name"], "handle": c["handle"], "role": c["role"],
            "niche": c["niche"], **(numbers or {})}


def collect(settings, conn, pool: KeyPool, now: int, day: str, channels: list[dict] | None = None) -> dict:
    """Read every channel (the settings' own, unless a list is given). Channels marked via "feed" are read
    through the free public feeds even when a key is there. Returns {"channels", "videos", "source", "problems"}."""
    channels = settings.channels() if channels is None else channels
    want = {kind: settings.get(f"collect.youtube.{SETTING[kind]}") for kind in LISTS}
    out = {"channels": 0, "videos": 0, "source": "api", "problems": []}
    use_api, why_not = pool.has("youtube"), "no YouTube key is set"

    def api_off(reason):
        nonlocal use_api, why_not
        use_api, why_not = False, reason

    # 1. A handle (@name) has to be turned into the channel's id once. The database remembers it.
    for c in channels:
        if c["youtube_id"]:
            continue
        known = conn.execute("SELECT id FROM channels WHERE handle = ?", (c["handle"],)).fetchone()
        if known:
            c["youtube_id"] = known["id"]
        elif use_api:
            try:
                found = read_channels(_api(pool, "channels", part="snippet,statistics", forHandle=c["handle"]))
                if found:
                    c["youtube_id"] = found[0]["id"]
                else:
                    out["problems"].append(f"{c['name']}: YouTube knows no channel called {c['handle']}")
            except OutOfPoints as e:
                api_off(str(e))
            except net.NetError as e:
                out["problems"].append(f"{c['name']}: {e}")
        if not c["youtube_id"] and not use_api:
            out["problems"].append(f"{c['name']}: {c['handle']} needs a YouTube key once, or put the channel id "
                                   "(UC…) in the settings")
    ready = [c for c in channels if c["youtube_id"]]
    for c in ready:
        db.save_channel(conn, _row(c), now)

    # 2. Subscribers and totals for all channels: one call for up to 50 channels.
    if use_api and ready:
        try:
            by_id = {c["youtube_id"]: c for c in ready}
            for i in range(0, len(ready), 50):
                ids = ",".join(c["youtube_id"] for c in ready[i:i + 50])
                for info in read_channels(_api(pool, "channels", part="snippet,statistics", id=ids)):
                    db.save_channel(conn, _row(by_id[info["id"]], {k: info[k] for k in
                                                                    ("subscribers", "total_views", "video_count")}),
                                    now, day)
        except OutOfPoints as e:
            api_off(str(e))
        except net.NetError as e:
            out["problems"].append(f"channel numbers: {e}")

    # 3. Each channel's newest videos, kind by kind. One channel failing doesn't stop the others.
    for c in ready:
        try:
            if use_api and c.get("via") != "feed":
                try:
                    out["videos"] += _channel_by_api(conn, pool, c, want, now)
                except OutOfPoints as e:
                    api_off(str(e))
                    out["videos"] += _channel_by_feed(conn, c, want, now)
            else:
                out["videos"] += _channel_by_feed(conn, c, want, now)
            out["channels"] += 1
        except (net.NetError, ValueError) as e:
            out["problems"].append(f"{c['name']}: {e}")
        conn.commit()
    if not use_api:
        out["source"] = f"public feeds ({why_not})"
    return out
