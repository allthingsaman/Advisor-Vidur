"""What every test shares: a fake internet, made-up settings, and a pretend YouTube.

No test may touch the real network. The fake internet answers only the addresses a test has
set up; anything else is written down and fails the test when it ends.
"""
from __future__ import annotations

import calendar
import datetime as dt
import json
import unittest
import urllib.parse
from pathlib import Path

from vidur import db, net
from vidur.keys import Key, KeyPool
from vidur.settings import Settings

DATA = Path(__file__).parent / "data"
NOW = calendar.timegm((2027, 1, 10, 1, 0, 0))      # Sunday 10 Jan 2027, 06:30 in India
DAY = 86400
TODAY = "2027-01-10"

OWN = "UCaaaaaaaaaaaaaaaaaaaaaa"
WATCH = "UCbbbbbbbbbbbbbbbbbbbbbb"
ANIME = "UCcccccccccccccccccccccc"

GROQ_SECRETS = ["gsk_FAKEfakeFAKEfake0001", "gsk_FAKEfakeFAKEfake0002", "gsk_FAKEfakeFAKEfake0003"]
GEMINI_SECRET = "AIzaFAKEfakeFAKEfake0009"
YOUTUBE_SECRET = "AIzaFAKEyoutubeFAKE0042"
ALL_SECRETS = GROQ_SECRETS + [GEMINI_SECRET, YOUTUBE_SECRET]
ENV = {"API_KEY_1": GROQ_SECRETS[0], "API_KEY_2": GROQ_SECRETS[1], "GROQ_API_KEY": GROQ_SECRETS[2],
       "API_KEY_9": GEMINI_SECRET, "YOUTUBE_API_KEY": YOUTUBE_SECRET}


def data(name: str) -> bytes:
    return (DATA / name).read_bytes()


def settings(**over) -> Settings:
    base = {
        "owner": {"call_me": "Riya", "speaking_speed_wpm": 160},
        "content": {"channels": [
            {"name": "Riya Cooks", "youtube": OWN, "niche": "cooking",
             "watch": [{"name": "Tadka Lab", "youtube": "@tadkalab"}],
             "news": [{"q": "street food India", "lang": "en"}, {"q": "रेसिपी", "lang": "hi"}]},
            {"name": "Riya Anime", "youtube": ANIME, "niche": "anime", "calendars": ["anime"]},
        ]},
        "releases": [{"title": "Street Food Festival", "date": "2027-01-15", "niche": "cooking"}],
    }
    base.update(over)
    return Settings(base)


def pool(conn=None, env: dict | None = None, limits: dict | None = None, clock=None) -> KeyPool:
    from vidur.keys import find_keys
    return KeyPool(find_keys(ENV if env is None else env), conn, limits or {}, clock or (lambda: NOW))


class FakeNet:
    """Stands in for the internet. on() sets up an answer; every call made is kept in .calls."""

    def __init__(self):
        self.routes: list[tuple] = []
        self.calls: list[dict] = []
        self.unexpected: list[str] = []

    def on(self, part_of_url: str, answer=None, status: int = 200, body: bytes | str | dict = b"", headers=None):
        """When a call's address contains this text, give this answer.
        `answer` may be a function(call) -> net.Response, for answers that depend on the call."""
        if answer is None:
            if isinstance(body, (dict, list)):
                body = json.dumps(body)
            raw = body.encode("utf-8") if isinstance(body, str) else body
            answer = lambda call: net.Response(status, raw, dict(headers or {}))   # noqa: E731
        self.routes.insert(0, (part_of_url, answer))     # the newest rule wins
        return self

    def __call__(self, method, url, headers, body, timeout):
        call = {"method": method, "url": url, "headers": headers, "body": body,
                "query": dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))}
        self.calls.append(call)
        for part, answer in self.routes:
            if part in url:
                return answer(call)
        self.unexpected.append(url)
        raise ConnectionError("a test tried to reach an address it did not set up")

    def urls(self, part: str = "") -> list[str]:
        return [c["url"] for c in self.calls if part in c["url"]]


class Base(unittest.TestCase):
    """A test with the fake internet switched on and an empty database in memory."""

    def setUp(self):
        self.net = FakeNet()
        self._old_transport = net.set_transport(self.net)
        self.conn = db.connect(":memory:")
        self.addCleanup(self._cleanup)

    def _cleanup(self):
        net.set_transport(self._old_transport)
        self.conn.close()
        self.assertEqual(self.net.unexpected, [], "the test reached for the internet")

    def assertNoSecret(self, text, where="the output"):
        for s in ALL_SECRETS:
            self.assertNotIn(s, str(text), f"a key showed up in {where}")


def iso(ts: int) -> str:
    return dt.datetime.fromtimestamp(ts, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class FakeYouTube:
    """A pretend YouTube: channels with their long videos, Shorts and live streams.

    It answers the API's three calls and the public feeds from the same data, counts the API calls,
    and can run out of free points after a set number of them.
    """

    def __init__(self, fake_net: FakeNet):
        self.channels: dict[str, dict] = {}
        self.api_calls = 0
        self.points_left: int | None = None
        self.keys_seen: set[str] = set()
        fake_net.on("googleapis.com/youtube/v3/", self._api)
        fake_net.on("youtube.com/feeds/videos.xml", self._feed)

    def channel(self, cid: str, name: str, handle: str | None = None, subscribers: int | None = 1000):
        self.channels[cid] = {"name": name, "handle": handle, "subscribers": subscribers,
                              "videos": {"long": [], "short": [], "live": []}}
        return self

    def video(self, cid: str, vid: str, kind: str = "long", views: int | None = 100, age_days: float = 10,
              title: str | None = None, status: str = "none", seconds: int = 300):
        self.channels[cid]["videos"][kind].append(
            {"id": vid, "title": title or f"Video {vid}", "views": views, "published_at": int(NOW - age_days * DAY),
             "status": status, "seconds": seconds})
        self.channels[cid]["videos"][kind].sort(key=lambda v: -v["published_at"])
        return self

    def set_views(self, vid: str, views: int):
        for c in self.channels.values():
            for vs in c["videos"].values():
                for v in vs:
                    if v["id"] == vid:
                        v["views"] = views

    # -- the API --
    def _api(self, call) -> net.Response:
        self.api_calls += 1
        self.keys_seen.add(call["headers"].get("X-goog-api-key", ""))
        if self.points_left is not None:
            if self.points_left <= 0:
                return net.Response(403, data("yt_quota_error.json"))
            self.points_left -= 1
        q, path = call["query"], urllib.parse.urlsplit(call["url"]).path.rsplit("/", 1)[-1]
        if path == "channels":
            if "forHandle" in q:
                ids = [cid for cid, c in self.channels.items() if c["handle"] == q["forHandle"]]
            else:
                ids = [cid for cid in q["id"].split(",") if cid in self.channels]
            return self._json({"items": [self._channel_item(cid) for cid in ids]})
        if path == "playlistItems":
            kind = {"UULF": "long", "UUSH": "short", "UULV": "live"}[q["playlistId"][:4]]
            cid = "UC" + q["playlistId"][4:]
            videos = self.channels.get(cid, {"videos": {kind: []}})["videos"][kind]
            if not videos:
                return net.Response(404, json.dumps({"error": {"code": 404, "errors": [
                    {"reason": "playlistNotFound"}]}}).encode())
            return self._json({"items": [{"contentDetails": {"videoId": v["id"], "videoPublishedAt": iso(
                v["published_at"])}} for v in videos[: int(q.get("maxResults", 5))]]})
        if path == "videos":
            wanted = q["id"].split(",")
            assert len(wanted) <= 50, "the API takes 50 ids at most"
            items = []
            for cid, c in self.channels.items():
                for vs in c["videos"].values():
                    for v in vs:
                        if v["id"] in wanted:
                            stats = {} if v["views"] is None else {"viewCount": str(v["views"]), "likeCount": "5",
                                                                   "commentCount": "1"}
                            items.append({"id": v["id"], "snippet": {
                                "publishedAt": iso(v["published_at"]), "channelId": cid, "title": v["title"],
                                "liveBroadcastContent": v["status"]},
                                "contentDetails": {"duration": f"PT{v['seconds']}S"}, "statistics": stats})
            return self._json({"items": items})
        return net.Response(400, b'{"error": {"code": 400, "message": "unknown call"}}')

    def _channel_item(self, cid: str) -> dict:
        c = self.channels[cid]
        stats = {"viewCount": "50000", "videoCount": "40", "hiddenSubscriberCount": c["subscribers"] is None}
        if c["subscribers"] is not None:
            stats["subscriberCount"] = str(c["subscribers"])
        return {"id": cid, "snippet": {"title": c["name"]}, "statistics": stats}

    @staticmethod
    def _json(obj) -> net.Response:
        return net.Response(200, json.dumps(obj).encode())

    # -- the public feeds --
    def _feed(self, call) -> net.Response:
        pid = call["query"]["playlist_id"]
        kind, cid = {"UULF": "long", "UUSH": "short", "UULV": "live"}[pid[:4]], "UC" + pid[4:]
        c = self.channels.get(cid)
        if c is None or not c["videos"][kind]:
            return net.Response(404, b"")
        entries = "".join(
            f"<entry><yt:videoId>{v['id']}</yt:videoId><yt:channelId>{cid}</yt:channelId><title>{v['title']}</title>"
            f"<published>{iso(v['published_at']).replace('Z', '+00:00')}</published><media:group><media:community>"
            f"<media:statistics views=\"{v['views'] or 0}\"/></media:community></media:group></entry>"
            for v in c["videos"][kind][:15])
        return net.Response(200, (
            '<?xml version="1.0" encoding="UTF-8"?><feed xmlns:yt="http://www.youtube.com/xml/schemas/2015" '
            'xmlns:media="http://search.yahoo.com/mrss/" xmlns="http://www.w3.org/2005/Atom">'
            f"<yt:channelId>{cid}</yt:channelId><author><name>{c['name']}</name></author>{entries}</feed>"
        ).encode())


def typical_youtube(fake_net: FakeNet) -> FakeYouTube:
    """The pretend YouTube most tests use: one channel of the owner's, one they follow, one anime channel."""
    yt = FakeYouTube(fake_net)
    yt.channel(OWN, "Riya Cooks", subscribers=5400)
    yt.channel(WATCH, "Tadka Lab", handle="@tadkalab", subscribers=900000)
    yt.channel(ANIME, "Riya Anime", subscribers=180)
    for i in range(8):                                   # eight settled long videos at about 1,000 views
        yt.video(OWN, f"own-long-{i}", "long", views=900 + i * 30, age_days=10 + i * 7)
        yt.video(WATCH, f"watch-long-{i}", "long", views=90000 + i * 3000, age_days=10 + i * 3)
    for i in range(6):
        yt.video(OWN, f"own-short-{i}", "short", views=200 + i * 10, age_days=5 + i * 2, seconds=40)
    yt.video(OWN, "own-new", "long", views=2600, age_days=1, title="Paneer Tikka In 10 Minutes")
    yt.video(WATCH, "watch-hit", "long", views=420000, age_days=2, title="We Tried 100 Year Old Chaat")
    yt.video(WATCH, "watch-plain", "long", views=80000, age_days=4, title="Dal Tadka Basics")
    yt.video(OWN, "own-live-soon", "live", views=0, age_days=-0.5, status="upcoming", seconds=0)
    return yt
