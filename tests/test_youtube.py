import json
import unittest

from vidur.collect import youtube

from .helpers import ANIME, NOW, OWN, TODAY, WATCH, YOUTUBE_SECRET, Base, data, pool, settings, typical_youtube


class ReadingReplies(unittest.TestCase):
    def test_durations_and_times(self):
        for text, seconds in (("PT3M26S", 206), ("PT58S", 58), ("PT1H2M3S", 3723), ("P0D", 0), ("P1DT1S", 86401),
                              ("PT1M", 60)):
            self.assertEqual(youtube.parse_duration(text), seconds, text)
        self.assertIsNone(youtube.parse_duration("soon"))
        self.assertIsNone(youtube.parse_duration(None))
        self.assertEqual(youtube.parse_time("2027-01-10T01:00:00Z"), NOW)
        self.assertEqual(youtube.parse_time("2027-01-10T06:30:00+05:30"), NOW)
        self.assertIsNone(youtube.parse_time("yesterday"))

    def test_channels(self):
        a, b = youtube.read_channels(json.loads(data("yt_channels.json")))
        self.assertEqual(a, {"id": OWN, "name": "Riya Cooks", "country": None, "subscribers": 5400, "total_views": 1200300,
                             "video_count": 210})
        self.assertIsNone(b["subscribers"], "a channel that hides its subscribers has no count")
        self.assertEqual(youtube.read_channels(None), [])

    def test_a_list_of_videos(self):
        self.assertEqual(youtube.read_list(json.loads(data("yt_list.json"))), ["vid00000001", "vid00000002"])
        self.assertEqual(youtube.read_list({}), [])

    def test_videos(self):
        a, b, c = youtube.read_videos(json.loads(data("yt_videos.json")))
        self.assertEqual(a, {"id": "vid00000001", "channel_id": OWN, "published_at": NOW - 13 * 3600,
                             "title": "10-minute Paneer Tikka 🔥 || Hostel Wali Recipe", "duration_s": 206,
                             "views": 4521, "likes": 310, "comments": 42, "status": None})
        self.assertEqual((b["views"], b["likes"], b["duration_s"]), (None, None, 58), "hidden numbers stay empty")
        self.assertEqual((c["status"], c["duration_s"]), ("upcoming", 0))

    def test_a_public_feed(self):
        channel, videos = youtube.read_feed(data("yt_feed.xml"))
        self.assertEqual(channel, {"id": OWN, "name": "Riya Cooks"})
        self.assertEqual(videos[0], {"id": "sht00000001", "channel_id": OWN, "views": 937, "likes": 12,
                                     "title": "Chai Mein Namak? 😂 & Dosto Ka Reaction",
                                     "published_at": youtube.parse_time("2027-01-09T05:51:37+00:00")})
        self.assertEqual((videos[1]["id"], videos[1]["views"]), ("sht00000002", None))
        with self.assertRaises(ValueError):
            youtube.read_feed(b"<html>Sign in to confirm you are not a bot")


class Collecting(Base):
    def setUp(self):
        super().setUp()
        self.yt = typical_youtube(self.net)
        self.s = settings()
        self.pool = pool(self.conn)

    def collect(self, now=NOW, day=TODAY):
        return youtube.collect(self.s, self.conn, self.pool, now, day)

    def kinds(self, channel):
        rows = self.conn.execute("SELECT kind, COUNT(*) FROM videos WHERE channel_id = ? GROUP BY kind", (channel,))
        return dict(rows.fetchall())

    def points(self):
        return next(u for u in self.pool.usage_today() if u["service"] == "youtube")["units"]

    def test_with_a_key_everything_comes_from_the_api(self):
        out = self.collect()
        self.assertEqual(out, {"channels": 3, "videos": 26, "source": "api", "problems": []})
        self.assertEqual(self.kinds(OWN), {"long": 9, "short": 6, "live": 1})
        self.assertEqual(self.kinds(WATCH), {"long": 10})
        own = self.conn.execute("SELECT * FROM channels WHERE id = ?", (OWN,)).fetchone()
        self.assertEqual((own["name"], own["slug"], own["role"], own["niche"], own["subscribers"]),
                         ("Riya Cooks", "riyacooks", "own", "cooking", 5400))
        followed = self.conn.execute("SELECT * FROM channels WHERE id = ?", (WATCH,)).fetchone()
        self.assertEqual((followed["handle"], followed["role"], followed["niche"]), ("@tadkalab", "watch", "cooking"))
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM channel_stats WHERE day = ?", (TODAY,)).fetchone()[0], 3)
        hit = self.conn.execute("SELECT * FROM videos WHERE id = 'watch-hit'").fetchone()
        self.assertEqual((hit["views"], hit["duration_s"], hit["status"]), (420000, 300, None))
        soon = self.conn.execute("SELECT status, kind FROM videos WHERE id = 'own-live-soon'").fetchone()
        self.assertEqual(tuple(soon), ("upcoming", "live"))

    def test_every_call_is_counted_as_one_point(self):
        self.collect()
        # 1 handle looked up + 1 for all channel numbers + 3 lists for each of 3 channels
        # + 1 videos call for each list that has videos (three of the owner's, one of the followed channel's)
        self.assertEqual(self.yt.api_calls, 1 + 1 + 9 + 4)
        self.assertEqual(self.points(), self.yt.api_calls)

    def test_the_key_travels_in_a_header_never_in_the_address(self):
        self.collect()
        self.assertEqual(self.yt.keys_seen, {YOUTUBE_SECRET})
        for url in self.net.urls():
            self.assertNotIn(YOUTUBE_SECRET, url)
            self.assertNotIn("key=", url)

    def test_a_handle_is_looked_up_only_once(self):
        self.collect()
        self.collect(NOW + 3600)
        self.assertEqual(len(self.net.urls("forHandle")), 1)

    def test_only_as_many_videos_as_the_settings_ask_for(self):
        self.s = settings(collect={"youtube": {"long": 3, "shorts": 0, "live": 0}})
        self.collect()
        self.assertEqual(self.kinds(OWN), {"long": 3})
        self.assertEqual(self.net.urls("UUSH"), [])

    def test_views_are_followed_over_time(self):
        self.collect()
        self.yt.set_views("own-new", 3100)
        self.collect(NOW + 3600)
        rows = self.conn.execute("SELECT at, views FROM video_views WHERE video_id = 'own-new' ORDER BY at").fetchall()
        self.assertEqual([tuple(r) for r in rows], [(NOW, 2600), (NOW + 3600, 3100)])

    def test_without_a_key_the_public_feeds_are_used(self):
        self.pool = pool(self.conn, env={})
        out = self.collect()
        self.assertEqual(self.yt.api_calls, 0)
        self.assertEqual((out["channels"], out["source"]), (2, "public feeds (no YouTube key is set)"))
        self.assertEqual(len(out["problems"]), 1)
        self.assertIn("Tadka Lab: @tadkalab needs a YouTube key once", out["problems"][0])
        self.assertEqual(self.kinds(OWN), {"long": 9, "short": 6, "live": 1})
        self.assertEqual(self.conn.execute("SELECT views FROM videos WHERE id = 'own-new'").fetchone()[0], 2600)

    def test_when_the_free_points_run_out_the_feeds_take_over(self):
        self.yt.points_left = 4          # the handle, the channel numbers, and two calls into the first channel
        out = self.collect()
        self.assertEqual((out["channels"], out["problems"]), (3, []))
        self.assertEqual(out["source"], "public feeds (today's free YouTube points are used)")
        self.assertEqual(self.kinds(OWN), {"long": 9, "short": 6, "live": 1})
        self.assertEqual(self.kinds(WATCH), {"long": 10})
        calls_before = self.yt.api_calls
        again = self.collect(NOW + 3600)
        self.assertEqual(self.yt.api_calls, calls_before, "the key rests until the points come back")
        self.assertIn("free YouTube points are used", again["source"])

    def test_a_refused_key_falls_back_to_the_feeds_too(self):
        self.net.on("googleapis.com/youtube/v3/", status=400, body={"error": {
            "code": 400, "message": "API key not valid. Please pass a valid API key.", "status": "INVALID_ARGUMENT"}})
        out = self.collect()
        self.assertEqual(out["channels"], 2)
        self.assertIn("YouTube refused the key", out["source"])

    def test_one_broken_channel_does_not_stop_the_others(self):
        self.net.on("playlistId=UULF" + OWN[2:], status=500, body="oops")
        out = self.collect()
        self.assertEqual(out["channels"], 2)
        self.assertEqual(len(out["problems"]), 1)
        self.assertIn("Riya Cooks: YouTube API playlistItems: HTTP 500", out["problems"][0])
        self.assertEqual(self.kinds(WATCH), {"long": 10})

    def test_a_handle_youtube_does_not_know(self):
        self.s = settings(content={"channels": [{"name": "Ghost", "youtube": "@nobodyhere", "niche": "x"}]})
        out = self.collect()
        self.assertEqual((out["channels"], out["problems"]),
                         (0, ["Ghost: YouTube knows no channel called @nobodyhere"]))

    def test_a_channel_with_no_anime_videos_is_still_a_channel(self):
        out = self.collect()
        self.assertEqual(self.kinds(ANIME), {})
        self.assertEqual(out["channels"], 3)


if __name__ == "__main__":
    unittest.main()
