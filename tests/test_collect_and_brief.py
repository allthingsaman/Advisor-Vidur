import json
import unittest

from vidur import brief, collect, db, net
from vidur.collect import youtube

from .helpers import DAY, NOW, YOUTUBE_SECRET, Base, data, pool, settings, typical_youtube


class World(Base):
    """A fake internet where every source answers."""

    def setUp(self):
        super().setUp()
        self.yt = typical_youtube(self.net)
        self.net.on("news.google.com", body=data("news.xml"))
        self.net.on("hl=hi", body=data("news_hi.xml"))
        self.net.on("trends.google.com", body=data("trends.xml"))
        self.net.on("graphql.anilist.co", lambda call: net.Response(
            200, data(f"anilist_page{json.loads(call['body'])['variables']['page']}.json")))
        self.s = settings()
        self.pool = pool(self.conn, limits={"groq": {"calls_per_day": 1000}, "youtube": {"units_per_day": 3000}})

    def run_collect(self, now=NOW, **kw):
        return collect.run(self.s, self.conn, self.pool, now=now, pause=0, **kw)


class TheCollectRun(World):
    def test_every_part_runs_and_is_logged(self):
        results = self.run_collect()
        self.assertEqual([(r["part"], r["ok"]) for r in results],
                         [("youtube", True), ("news", True), ("trends", True), ("calendar", True),
                          ("analytics", True), ("comments", True), ("github", True), ("instagram", True)])
        self.assertEqual(results[0]["note"], "3 channels, 26 videos, from api")
        self.assertEqual(results[1]["note"], "2 searches, 5 headlines, 5 new")
        logged = {r["part"]: r for r in db.last_runs(self.conn)}
        self.assertEqual(set(logged), set(collect.PARTS))
        self.assertEqual(logged["calendar"]["note"], "3 entries, 3 new")
        self.assertEqual(logged["analytics"]["note"], "no channel connected; 0 channels, 0 days")
        self.assertEqual(db.counts(self.conn)["items"], 5 + 2 + 3)

    def test_only_the_named_parts(self):
        results = self.run_collect(only=["news", "trends"])
        self.assertEqual([r["part"] for r in results], ["news", "trends"])
        self.assertEqual(self.yt.api_calls, 0)

    def test_one_part_blowing_up_does_not_stop_the_rest(self):
        original = youtube.collect

        def explode(*a, **kw):
            raise RuntimeError(f"something broke near {YOUTUBE_SECRET}")
        youtube.collect = explode
        self.addCleanup(setattr, youtube, "collect", original)
        results = self.run_collect()
        self.assertEqual([(r["part"], r["ok"]) for r in results],
                         [("youtube", False), ("news", True), ("trends", True), ("calendar", True),
                          ("analytics", True), ("comments", True), ("github", True), ("instagram", True)])
        self.assertIn("failed: RuntimeError: something broke near ***", results[0]["note"])
        self.assertNoSecret(results, "the results")
        self.assertNoSecret([tuple(r) for r in self.conn.execute("SELECT * FROM runs")], "the collect log")

    def test_a_source_that_is_down_is_marked_failed_with_the_reason(self):
        self.net.on("trends.google.com", status=503)
        trends = next(r for r in self.run_collect() if r["part"] == "trends")
        self.assertEqual((trends["ok"], trends["note"]), (False, "0 trends, 0 new; 1 problem(s): HTTP 503"))

    def test_a_part_with_some_problems_but_some_data_still_counts(self):
        self.net.on("ceid=IN%3Aen", status=503)
        news = next(r for r in self.run_collect() if r["part"] == "news")
        self.assertTrue(news["ok"])
        self.assertIn("1 problem(s): 'street food India' (en): HTTP 503", news["note"])

    def test_old_news_is_cleared_after_a_full_run(self):
        db.save_items(self.conn, "news", "riyacooks", [{"key": "ancient", "title": "Old", "published_at": NOW - 60 * DAY}],
                      NOW - 60 * DAY)
        self.run_collect(only=["trends"])
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM items WHERE key = 'ancient'").fetchone()[0], 1)
        self.run_collect()
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM items WHERE key = 'ancient'").fetchone()[0], 0)


class TheBrief(World):
    def facts(self, now=NOW + 600):
        return brief.facts(self.s, self.conn, self.pool, now)

    def test_before_any_collect_it_says_so(self):
        f = self.facts()
        self.assertEqual(f["warnings"], ["youtube: never collected", "news: never collected",
                                         "trends: never collected", "calendar: never collected"])
        self.assertFalse(f["channels"][0]["known"])
        self.assertIn("Not collected yet.", brief.text(f))

    def test_the_facts_after_a_collect(self):
        self.run_collect(NOW - DAY)                      # yesterday's numbers, for the subscriber change
        self.yt.channels["UCaaaaaaaaaaaaaaaaaaaaaa"]["subscribers"] = 5412
        self.yt.set_views("watch-hit", 426000)
        self.run_collect(NOW)
        f = self.facts()
        self.assertEqual(f["warnings"], [])
        cooking, anime = f["channels"]

        self.assertEqual((cooking["subscribers"], cooking["subscribers_change"]), (5412, 12))
        self.assertEqual(cooking["normal"]["long"], {"median": 1005.0, "base": 8, "mixed": False})
        self.assertEqual(cooking["last_upload_days"], {"long": 1.0, "short": 5.0})
        self.assertEqual([(v["id"], v["score"]) for v in cooking["uploads"]], [("own-new", 2.6), ("own-short-0", 0.9)])

        (hit,) = cooking["standouts"]
        # 426,000 views against a normal of 99,000 (the middle of the channel's nine settled videos)
        self.assertEqual((hit["channel"], hit["id"], hit["score"]), ("Tadka Lab", "watch-hit", 4.3))
        self.assertEqual(hit["speed"], 250.0)           # 6,000 more views in the 24 hours between the two collects

        # The two English outlets on the chaat shop fold into one story; the Hindi headlines stand alone.
        self.assertEqual([(s["title"][:24], s["outlets"], s["headlines"]) for s in cooking["news"]], [
            ("Delhi's oldest chaat sho", 2, 2),
            ("दिल्ली की सबसे पुरानी चा", 1, 1),
            ("Street food vendors get ", 1, 1),
            ("सर्दियों में गाजर का हलव", 1, 1)])
        self.assertEqual(cooking["coming"][0]["days_left"], 5)
        self.assertEqual(cooking["trends"], [{"title": "street food festival", "traffic": "2000+"}])
        self.assertNotIn("airing", cooking)

        self.assertEqual(anime["standouts"], [])
        self.assertEqual([a["title"] for a in anime["airing"]],
                         ["The Genius Cook · episode 12", "Chiisana Mise · episode 3", "Way of the Blade · episode 40"])
        self.assertEqual(anime["coming"], [], "a date tied to one niche stays with that niche")
        self.assertEqual({u["service"]: u["units"] for u in f["limits"]}["youtube"], 15 + 14 + 2 * 2,
                         "two collects a day apart; each reads both channels' comments (1 point each)")

    def test_the_text_is_plain_lines(self):
        self.run_collect(NOW)
        text = brief.text(self.facts())
        for line in (
            "BRIEF DATA · Sun 10 Jan 2027, 06:40",
            "Last collected 10 min ago.",
            "== Riya Cooks (cooking) ==",
            "Subscribers 5,400. Last long video: 1 day ago. Last Short: 5 days ago.",
            "Normal views: long 1,005 (from 8 videos), Shorts 225 (from 6 videos).",
            '  1. "Paneer Tikka In 10 Minutes" · long video · 2,600 views · 2.6x normal · 1 d old',
            '  1. Tadka Lab: "We Tried 100 Year Old Chaat" · long video · 420,000 views · 4.2x normal · 2 d old',
            "  - Street Food Festival · 15 Jan (in 5 days)",
            "Trending searches that touch this channel: street food festival (2000+)",
            "== Riya Anime (anime) ==",
            "  - The Genius Cook · episode 12 · Sun 10 Jan",
            "  - youtube: 17 points of 3,000",
            "  - groq: 0 calls of 3,000",
        ):
            self.assertIn(line, text.splitlines(), text)
        self.assertNotIn("|", text, "no tables: this is read on a phone")
        self.assertNoSecret(text)

    def test_a_young_channel_is_shown_as_too_new_to_compare(self):
        self.yt.channel("UCcccccccccccccccccccccc", "Riya Anime", subscribers=180)
        self.yt.video("UCcccccccccccccccccccccc", "anime-1", "short", views=40, age_days=1, title="Naruto News")
        self.run_collect(NOW)
        text = brief.text(self.facts())
        self.assertIn('  1. "Naruto News" · Short · 40 views · channel too new to compare · 1 d old', text.splitlines())
        self.assertIn("Subscribers 180. Last long video: never. Last Short: 1 day ago.", text.splitlines())

    def test_long_gaps_are_said_in_months_and_years(self):
        self.assertEqual([brief._days(d) for d in (None, 0.4, 1, 25, 59, 61, 200, 1545)],
                         ["never", "today", "1 day ago", "25 days ago", "59 days ago", "about 2 months ago",
                          "about 7 months ago", "about 4 years ago"])

    def test_stale_and_failed_sources_are_flagged(self):
        self.run_collect(NOW)
        self.net.on("trends.google.com", status=503)
        self.run_collect(NOW + 2 * 3600, only=["trends"])
        f = self.facts(NOW + 5 * 3600)
        self.assertEqual(f["warnings"], [
            "youtube: last collected 5 h ago", "news: last collected 5 h ago",
            "trends: the last collect failed (0 trends, 0 new; 1 problem(s): HTTP 503)",
            "calendar: last collected 5 h ago"])
        self.assertIn("Warning: youtube: last collected 5 h ago", brief.text(f))

    def test_a_release_outside_the_window_is_left_out(self):
        self.s = settings(releases=[{"title": "Far Away", "date": "2027-06-01"}, {"title": "Gone", "date": "2027-01-09"},
                                    {"title": "Today", "date": "2027-01-10"}])
        coming = self.facts()["channels"][0]["coming"]
        self.assertEqual([(r["title"], r["days_left"]) for r in coming], [("Today", 0)])
        self.assertIn("  - Today · 10 Jan (today)", brief.text(self.facts()))
        self.assertEqual(len(self.facts()["channels"][1]["coming"]), 1, "a date with no niche goes to every channel")

    def test_old_news_is_not_news(self):
        self.run_collect(NOW)
        f = self.facts(NOW + 3 * DAY)
        self.assertEqual(f["channels"][0]["news"], [])
        self.assertIn("News: nothing new.", brief.text(f))


if __name__ == "__main__":
    unittest.main()
