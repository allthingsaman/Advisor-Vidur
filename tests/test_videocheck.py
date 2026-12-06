"""The 3-day check (Vidur 1.7.0): each new video of his, once, 3 to 7 days after it went up."""
import datetime as dt
import json
import urllib.parse
from unittest import mock

from vidur import connections, net, videocheck

from .helpers import DAY, NOW, OWN, Base, fake_groq, niche_settings, pool, seed_niche, seed_video


class FakeAnalytics:
    """Answers the Analytics API by what is asked: totals, the retention curve, the traffic sources."""

    def __init__(self, fake_net, engaged=900, subs=12, curve=None, sources=None):
        self.engaged, self.subs, self.asked = engaged, subs, []
        self.curve = curve if curve is not None else [(k / 100, 1.0 - k / 200, 0.3) for k in range(1, 101)]
        self.sources = sources if sources is not None else [("SHORTS", 700), ("YT_SEARCH", 200), ("RELATED_VIDEO", 100)]
        fake_net.on("youtubeanalytics.googleapis.com", self.answer)

    def answer(self, call):
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(call["url"]).query))
        self.asked.append(q)
        if q.get("dimensions") == "elapsedVideoTimeRatio":
            heads, rows = ["elapsedVideoTimeRatio", "audienceWatchRatio", "relativeRetentionPerformance"], self.curve
        elif q.get("dimensions") == "insightTrafficSourceType":
            heads, rows = ["insightTrafficSourceType", "views"], self.sources
        else:
            heads, rows = ["views", "engagedViews", "subscribersGained"], [[self.engaged + 50, self.engaged, self.subs]]
        return net.Response(200, json.dumps({"columnHeaders": [{"name": h} for h in heads],
                                             "rows": [list(r) for r in rows]}).encode())


def reach(conn, vid, published_days_ago, shown, ctr, days=3):
    day0 = dt.datetime.fromtimestamp(NOW - published_days_ago * DAY, dt.timezone.utc).date()
    for k in range(days):
        conn.execute("INSERT OR REPLACE INTO own_reach VALUES (?, ?, ?, ?, ?)",
                     (OWN, (day0 + dt.timedelta(days=k)).isoformat(), vid, shown / days, shown / days * ctr))


class Check(Base):
    def setUp(self):
        super().setUp()
        self.s = niche_settings()
        seed_niche(self.conn)                                   # his older videos: 30 to 58 days old
        seed_video(self.conn, "fresh", OWN, kind="long", age_days=4, title="Paneer tikka in a pan")
        self.conn.execute("UPDATE videos SET duration_s = 600 WHERE id = 'fresh'")
        seed_video(self.conn, "baby", OWN, kind="long", age_days=1)          # too young: next time
        for i in range(4):                                      # his usual: 6% of 10,000 shown in the first days
            vid = f"{OWN[2:4]}-long-{i}"
            reach(self.conn, vid, 30 + i * 4, 10000, 0.06)
        self.conn.commit()
        self.token = mock.patch.object(connections, "access_token", return_value="tok")
        self.token.start()
        self.addCleanup(self.token.stop)

    def run_it(self, now=NOW, ai="Swap the thumbnail for a close-up of the paneer."):
        fake_groq(self.net, lambda system, prompt: ai)
        return videocheck.run(self.s, self.conn, pool(self.conn), None, now)

    def test_only_videos_from_3_to_7_days_ago_once(self):
        self.assertEqual([v["id"] for v in videocheck.due(self.s, self.conn, NOW)], ["fresh"])
        FakeAnalytics(self.net)
        reach(self.conn, "fresh", 4, 9000, 0.03)
        self.assertIn("Paneer tikka in a pan", self.run_it())
        self.assertEqual(videocheck.due(self.s, self.conn, NOW), [], "checked once")
        self.assertEqual(self.run_it(NOW + DAY), "")

    def test_packaging_the_card_and_the_ai_fix(self):
        FakeAnalytics(self.net)
        reach(self.conn, "fresh", 4, 9000, 0.03)                # half his usual click rate
        text = self.run_it()
        self.assertTrue(text.startswith("Vidur · 3-day check · \"Paneer tikka in a pan\" (long video, 4 days old)\n"
                                        "https://youtu.be/fresh\n"), text)
        self.assertIn("• Click rate 3.0% (your usual 6.0%) · shown 9,000 times (your usual 10 hazaar)", text)
        self.assertIn("• Still watching at 30 seconds: 98% · no sharp drop · holds viewers worse than most videos of its "
                      "length (0.30; 0.5 is the middle)", text)
        self.assertIn("• Came from: Shorts feed 70%, YouTube search 20%, suggested videos 10%", text)
        self.assertIn("• Subscribers: +12 (your usual builds from these checks) · 900 engaged views", text)
        self.assertIn("Packaging: people saw it but did not click.\nFix: Swap the thumbnail for a close-up of the paneer.",
                      text)
        row = self.conn.execute("SELECT state, diagnosis, engaged, subs FROM video_checks WHERE video_id = 'fresh'"
                                ).fetchone()
        self.assertEqual(tuple(row), ("sent", "packaging", 900, 12))

    def test_hook_and_a_fixed_line_when_the_ai_adds_a_number(self):
        FakeAnalytics(self.net)
        reach(self.conn, "fresh", 4, 10000, 0.06)               # click rate as usual; the curve holds worse (0.3)
        text = self.run_it(ai="Cut the first 45 seconds.")      # 45 isn't in the numbers: the AI line is dropped
        self.assertIn("Hook: people clicked but left early.\nFix: " + videocheck.FIX["hook"], text)

    def test_not_found_yet(self):
        good = [(k / 100, 1.0 - k / 300, 0.7) for k in range(1, 101)]
        FakeAnalytics(self.net, curve=good)
        reach(self.conn, "fresh", 4, 2000, 0.07)
        text = self.run_it(ai="")
        self.assertIn("holds viewers better than most videos of its length", text)
        self.assertIn("Not found yet: few people were shown it, but click rate and retention are fine.", text)

    def test_a_short_is_judged_at_its_end_and_without_a_click_rate(self):
        self.conn.execute("UPDATE videos SET kind = 'short', duration_s = 40 WHERE id = 'fresh'")
        curve = [(k / 100, 0.9 if k < 50 else 0.6, 0.5) for k in range(1, 101)]
        FakeAnalytics(self.net, curve=curve)
        text = self.run_it(ai="")
        self.assertIn("(Short, 4 days old)", text)
        self.assertIn("• Click rate: not in Google's reach file yet (it may not cover Shorts).", text)
        self.assertIn("• Still watching at the end: 60% · biggest drop at 0:20 (30 points)", text)
        self.assertIn("No clear problem", text)

    def test_too_few_views_waits_then_is_left_out_quietly(self):
        FakeAnalytics(self.net, engaged=40)
        self.assertEqual(self.run_it(), "")
        self.assertEqual([v["id"] for v in videocheck.due(self.s, self.conn, NOW)], ["fresh"], "tried again tomorrow")
        self.assertEqual(self.run_it(NOW + 2 * DAY), "")
        self.assertEqual(self.conn.execute("SELECT state FROM video_checks WHERE video_id = 'fresh'").fetchone()[0],
                         "few")
        self.assertFalse(any(q.get("dimensions") for q in FakeAnalytics(self.net).asked), "no curve asked for")

    def test_his_usual_builds_from_the_checks(self):
        for k in range(3):
            self.conn.execute("INSERT INTO video_checks (video_id, channel_id, kind, checked_at, state, subs, at30) "
                              "VALUES (?, ?, 'long', ?, 'sent', ?, 0.7)", (f"old{k}", OWN, NOW - (k + 10) * DAY, 20 + k))
        FakeAnalytics(self.net)
        reach(self.conn, "fresh", 4, 10000, 0.06)
        text = self.run_it(ai="")
        self.assertIn("• Subscribers: +12 (your usual +21)", text)
        self.assertIn("(your usual 70%)", text)

    def test_a_channel_not_connected_is_skipped(self):
        self.token.stop()
        with mock.patch.object(connections, "access_token", side_effect=connections.NotConnected("no")):
            self.assertEqual(videocheck.run(self.s, self.conn, None, None, NOW), "")
        self.token.start()
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM video_checks").fetchone()[0], 0, "tried again later")
