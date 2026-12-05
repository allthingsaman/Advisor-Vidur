"""The no-key collectors: news, trends and the anime calendar."""
import json
import unittest
import urllib.parse

from vidur.collect import calendars, news, trends

from .helpers import NOW, Base, data, settings


class News(Base):
    def test_the_search_address(self):
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(news.search_url("GTA 6", "hi", 48)).query))
        self.assertEqual(q, {"q": "GTA 6 when:2d", "hl": "hi", "gl": "IN", "ceid": "IN:hi"})
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(news.search_url("anime", "en", 12)).query))
        self.assertEqual(q, {"q": "anime when:12h", "hl": "en-IN", "gl": "IN", "ceid": "IN:en"})

    def test_reading_a_feed(self):
        found = news.read(data("news.xml"))
        self.assertEqual(len(found), 4, "an entry without a headline is left out")
        self.assertEqual(found[0], {
            "key": "AAA111", "title": "Delhi's oldest chaat shop turns 100, queues stretch a kilometre",
            "url": "https://news.google.com/rss/articles/AAA111?oc=5", "publisher": "The Daily Example",
            "published_at": NOW - 50 * 60})
        hindi = news.read(data("news_hi.xml"))
        self.assertEqual((hindi[0]["title"], hindi[0]["publisher"]),
                         ("दिल्ली की सबसे पुरानी चाट की दुकान 100 साल की हुई", "उदाहरण समाचार"))
        with self.assertRaises(ValueError):
            news.read(b"<html>not a feed")

    def test_collecting_saves_each_headline_once(self):
        self.net.on("news.google.com", body=data("news.xml"))
        self.net.on("hl=hi", body=data("news_hi.xml"))
        out = news.collect(settings(), self.conn, NOW, pause=0)
        self.assertEqual(out, {"searches": 2, "headlines": 5, "new": 5, "problems": []})
        rows = self.conn.execute("SELECT topic, title, extra FROM items WHERE source = 'news'").fetchall()
        self.assertEqual({r["topic"] for r in rows}, {"riyacooks"})
        self.assertNotIn("A headline from last week that the search still returned", [r["title"] for r in rows])
        self.assertIn({"q": "रेसिपी", "lang": "hi"}, [json.loads(r["extra"]) for r in rows])
        again = news.collect(settings(), self.conn, NOW + 3600, pause=0)
        self.assertEqual((again["headlines"], again["new"]), (5, 0))

    def test_only_the_newest_per_search_are_kept(self):
        self.net.on("news.google.com", body=data("news.xml"))
        self.net.on("hl=hi", body=data("news_hi.xml"))
        out = news.collect(settings(collect={"news": {"per_search": 1}}), self.conn, NOW, pause=0)
        self.assertEqual(out["headlines"], 2)
        self.assertEqual({r["key"] for r in self.conn.execute("SELECT key FROM items")}, {"AAA111", "HHH111"})

    def test_one_failed_search_does_not_stop_the_next(self):
        self.net.on("news.google.com", status=503)
        self.net.on("hl=hi", body=data("news_hi.xml"))
        out = news.collect(settings(), self.conn, NOW, pause=0)
        self.assertEqual((out["searches"], out["new"]), (1, 2))
        self.assertEqual(out["problems"], ["'street food India' (en): HTTP 503"])


class Trends(Base):
    def test_reading_the_feed(self):
        found = trends.read(data("trends.xml"))
        self.assertEqual([t["title"] for t in found], ["street food festival", "india vs australia"])
        self.assertEqual(found[0]["extra"], {"traffic": "2000+", "news": [{
            "title": "Street food festival opens in Mumbai this weekend", "publisher": "Example Times",
            "url": "https://exampletimes.test/street-food-festival"}]})
        self.assertEqual(found[0]["published_at"], NOW - 8 * 3600 - 30 * 60)

    def test_collecting(self):
        self.net.on("trends.google.com/trending/rss?geo=IN", body=data("trends.xml"))
        self.assertEqual(trends.collect(settings(), self.conn, NOW), {"trends": 2, "new": 2, "problems": []})
        self.assertEqual(trends.collect(settings(), self.conn, NOW + 3600)["new"], 0)
        self.net.on("trends.google.com", body=b"<html>blocked")
        out = trends.collect(settings(), self.conn, NOW)
        self.assertEqual(out["trends"], 0)
        self.assertIn("not a feed", out["problems"][0])


class AnimeCalendar(Base):
    def pages(self):
        def answer(call):
            page = json.loads(call["body"])["variables"]["page"]
            from vidur import net
            return net.Response(200, data(f"anilist_page{page}.json"))
        self.net.on("graphql.anilist.co", answer)

    def test_reading_a_page(self):
        found, more = calendars.read_anime(json.loads(data("anilist_page1.json")))
        self.assertTrue(more)
        self.assertEqual([e["title"] for e in found], ["The Genius Cook · episode 12", "Chiisana Mise · episode 3"],
                         "the English name when there is one; adult shows are left out")
        self.assertEqual(found[0]["key"], "anilist:9001:12")
        self.assertEqual(found[0]["extra"]["popularity"], 150000)
        with self.assertRaises(ValueError):
            calendars.read_anime({"errors": [{"message": "Too Many Requests"}]})

    def test_collecting_reads_every_page(self):
        self.pages()
        out = calendars.collect(settings(), self.conn, NOW, pause=0)
        self.assertEqual(out, {"entries": 3, "new": 3, "problems": []})
        sent = [json.loads(c["body"])["variables"] for c in self.net.calls]
        self.assertEqual(sent, [{"from": NOW, "to": NOW + 7 * 86400, "page": 1},
                                {"from": NOW, "to": NOW + 7 * 86400, "page": 2}])
        self.assertEqual(calendars.collect(settings(), self.conn, NOW, pause=0)["new"], 0)

    def test_nothing_is_fetched_when_no_channel_wants_anime(self):
        s = settings(content={"channels": [{"name": "Riya Cooks", "youtube": "@riya", "niche": "cooking"}]})
        self.assertEqual(calendars.collect(s, self.conn, NOW, pause=0), {"entries": 0, "new": 0, "problems": []})
        self.assertEqual(self.net.calls, [])

    def test_a_refusal_is_reported(self):
        self.net.on("graphql.anilist.co", status=429)
        self.assertEqual(calendars.collect(settings(), self.conn, NOW, pause=0)["problems"], ["AniList: HTTP 429"])


if __name__ == "__main__":
    unittest.main()
