"""Hot alerts: what counts as hot, the limits (one topic a week, the most per message, off), the message, the idea
each alert becomes, and the replay that tests the rules on past days without sending or saving anything."""
import shutil
import tempfile
from pathlib import Path

from vidur import alerts, db, ideas, net, pack

from .helpers import DAY, NOW, OWN, W1, W2, W3, Base, fake_groq, niche_settings, pool, rss, seed_niche, seed_video

STORY = [("Delhi Paneer Festival announced with record stalls", "Mint", NOW - 3600),
         ("Delhi Paneer Festival gets record stalls this year", "ET", NOW - 5000),
         ("Record stalls at Delhi Paneer Festival", "Hindustan Times", NOW - 7000),
         ("Delhi Paneer Festival: record stalls confirmed", "NDTV", NOW - 9000),
         ("Delhi Paneer Festival record stalls list", "India Today", NOW - 11000),
         ("Old story about dal", "Mint", NOW - 3 * DAY)]


def ai_answer(system, prompt):
    if "label YouTube video titles" in system:
        return {"labels": [{"n": 1, "topic": "Delhi Paneer Festival", "angle": "news"}]}
    return {"titles": [{"n": 1, "topic": "Delhi Paneer Festival", "title": "Delhi Paneer Mela Mein Kya Khaas Hai? // Delhi Paneer Festival"}]}


class Hot(Base):
    def setUp(self):
        super().setUp()
        seed_niche(self.conn)
        self.s = niche_settings(news=[{"q": "paneer", "lang": "en"}])
        self.s.data["alerts"]["gap_min"] = 30            # three active channels: one covering it leaves a gap of 33
        # Tadka Lab's Short from a day ago is at 4 times its usual; the other two channels posted about dal.
        seed_video(self.conn, "hot1", W1, views=4000, age_days=1, kind="short", title="Paneer Tikka trick",
                   topic="paneer tikka", angle="guide")
        seed_video(self.conn, "dal1", W2, views=1000, age_days=2, title="Dal Makhani", topic="dal")
        seed_video(self.conn, "dal2", W3, views=1100, age_days=2, title="Dal Tadka", topic="dal")
        self.conn.commit()

    def find(self, **kw):
        return alerts.find(self.s, self.conn, kw.pop("pool", None), kw.pop("now", NOW), **kw)

    def test_a_video_taking_off_on_a_topic_with_room_is_hot(self):
        found, problems = self.find()
        self.assertEqual([(c["kind"], c["key"], c["strength"]) for c in found], [("rising", "paneer tikka", 4.0)])
        self.assertEqual(problems, [], "no news was collected, so there is nothing to name")

    def test_what_is_not_hot(self):
        self.s.data["alerts"]["gap_min"] = 50
        self.assertEqual(self.find()[0], [], "1 of 3 active channels already covered it: Gap 33 is under 50")
        self.s.data["alerts"]["gap_min"] = 30
        self.conn.execute("UPDATE videos SET views = 2500 WHERE id = 'hot1'")
        self.assertEqual(self.find()[0], [], "2.5 times its usual is under the bar of 3")
        self.conn.execute("UPDATE videos SET views = 4000, published_at = ? WHERE id = 'hot1'", (NOW - int(2.5 * DAY),))
        self.assertEqual(self.find()[0], [], "60 hours old: older than 48 hours")
        self.conn.execute("UPDATE videos SET published_at = ? WHERE id = 'hot1'", (NOW - DAY,))
        seed_video(self.conn, "mine", OWN, views=900, age_days=3, topic="paneer tikka", title="Mera paneer tikka")
        self.assertEqual(self.find()[0], [], "he posted on it himself this week")

    def test_an_alert_becomes_an_idea_and_is_saved_once(self):
        blocks, found = alerts.run(self.s, self.conn, None, NOW, slot="dopahar")
        self.assertEqual(len(blocks), 1)
        idea_id = self.conn.execute("SELECT idea_id FROM alerts").fetchone()[0]
        idea = ideas.get(self.conn, idea_id)
        self.assertEqual((idea["state"], idea["kind"], idea["topic"]), ("hot", "short", "paneer tikka"))
        self.assertEqual(idea["deadline"], NOW + 2 * DAY)
        self.assertEqual(idea["facts"]["deadline_why"], "a video on it is taking off right now")
        self.assertIn(f"Idea {idea_id} · poora dekhna: /idea {idea_id} · lena hai: /pack {idea_id}", blocks[0])
        self.assertEqual(alerts.run(self.s, self.conn, None, NOW + 3600)[0], [], "the same topic only once a week")
        row = self.conn.execute("SELECT kind, channel, topic, slot FROM alerts").fetchone()
        self.assertEqual(tuple(row), ("rising", "riyacooks", "paneer tikka", "dopahar"))
        # The next morning's list keeps the hot idea (it is not switched off with the week's other ideas).
        ideas.make(self.s, self.conn, None, NOW + 3600, use_ai=False, ask_news=False)
        self.assertEqual(ideas.get(self.conn, idea_id)["state"], "hot")

    def test_the_message(self):
        text = alerts.message(self.s, self.conn, None, NOW, slot="shaam")
        lines = text.split("\n")
        self.assertEqual(lines[0], "Vidur · HOT · Sun 10 Jan, 6 AM")
        for part in ("1. RIYA COOKS · Paneer Tikka · abhi chal raha hai",
                     "Tadka Lab ka video 24 ghante mein unke normal se 4.0x (4,000 views), aur abhi badh raha hai",
                     "Paneer Tikka trick", "https://youtu.be/hot1",
                     "Hindi gap: 3 active watched channels mein se 1 ne is hafte is pe video banaya",
                     "Banao: Short · Tue 12 Jan tak", alerts.FOOTER):
            self.assertIn(part, text)
        self.assertEqual(alerts.message(self.s, self.conn, None, NOW + 600), "", "nothing new is hot: no message")

    def test_off_means_off_and_the_status(self):
        alerts.switch(self.conn, False)
        self.assertEqual(alerts.message(self.s, self.conn, None, NOW), "")
        self.assertIn("Alerts: BAND", alerts.status(self.s, self.conn, NOW))
        alerts.switch(self.conn, True)
        alerts.message(self.s, self.conn, None, NOW)
        status = alerts.status(self.s, self.conn, NOW)
        self.assertIn("Alerts: chalu", status)
        self.assertIn("Aaj ke alerts (1):", status)
        self.assertIn("riyacooks · Paneer Tikka · rising · idea C11", status)

    def test_at_most_max_items_strongest_first(self):
        seed_video(self.conn, "hot2", W2, views=9000, age_days=0.5, kind="short", title="Chaat hack", topic="chaat")
        seed_video(self.conn, "x4", W3, views=900, age_days=1, title="Kheer", topic="kheer")
        self.conn.commit()
        self.s.data["alerts"]["gap_min"] = 0
        self.s.data["alerts"]["max_items"] = 1
        found, _ = self.find()
        self.assertEqual([c["key"] for c in found], ["chaat"])


class News(Base):
    def setUp(self):
        super().setUp()
        seed_niche(self.conn)
        self.s = niche_settings(news=[{"q": "paneer", "lang": "en"}])
        self.s.data["alerts"]["kinds"]["rising"] = False
        db.save_items(self.conn, "news", "riyacooks", [
            {"key": f"k{n}", "title": t, "publisher": p, "url": f"https://news.example/{n}", "published_at": at}
            for n, (t, p, at) in enumerate(STORY)], NOW - 600)
        self.conn.commit()
        self.asked = fake_groq(self.net, ai_answer)

    def find(self):
        return alerts.find(self.s, self.conn, pool(self.conn), NOW)

    def test_a_big_fresh_story_nobody_covered_is_hot(self):
        found, problems = self.find()
        self.assertEqual(problems, [])
        self.assertEqual([(c["kind"], c["key"], c["strength"]) for c in found], [("news", "delhi paneer festival", 5.0)])
        self.find()
        self.assertEqual(len(self.asked), 1, "a story's topic is asked once and kept")

    def test_a_watched_video_since_the_news_covers_it_only_if_it_is_about_the_news(self):
        seed_video(self.conn, "old-memories", W2, views=500, age_days=0.4, title="Delhi Paneer Festival memories",
                   topic="delhi paneer festival")
        self.assertEqual(len(self.find()[0]), 1, "a video on the festival, but not about the record stalls")
        seed_video(self.conn, "tour", W3, views=500, age_days=0.4, title="Delhi Paneer Festival stalls tour",
                   topic="delhi paneer festival")
        self.assertEqual(self.find()[0], [], "a watched channel already made a video on the news")

    def test_without_the_free_ai_news_alerts_say_why_they_are_missing(self):
        found, problems = alerts.find(self.s, self.conn, None, NOW)
        self.assertEqual(found, [])
        self.assertEqual(problems, ["news alerts need the free AI to name a story's topic, and it can't be asked"])

    def test_too_few_outlets_or_an_old_story_is_not_hot(self):
        self.s.data["alerts"]["news_outlets"] = 6
        self.assertEqual(self.find()[0], [])

    def test_a_news_alert_becomes_an_idea_that_a_pack_can_be_made_from(self):
        blocks, _ = alerts.run(self.s, self.conn, pool(self.conn), NOW, slot="dopahar")
        self.assertIn("RIYA COOKS · Delhi Paneer Festival · nayi news, abhi tak kisi watched Hindi channel ka video nahi",
                      blocks[0])
        self.assertIn("5 news sites ne pichhle 24 ghante mein likha:", blocks[0])
        self.assertIn("[Khabar padho](https://news.example/0)", blocks[0])
        idea_id = self.conn.execute("SELECT idea_id FROM alerts").fetchone()[0]
        idea = ideas.get(self.conn, idea_id)
        self.assertEqual((idea["kind"], idea["role"], idea["sure"], idea["state"]), ("short", "explore", "low", "hot"))
        self.assertEqual(idea["title"], "Delhi Paneer Mela Mein Kya Khaas Hai? // Delhi Paneer Festival")
        self.assertIsInstance(idea["rating"], int)
        self.assertIn("made a video on it since the news broke", idea["why"])
        home = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: shutil.rmtree(home))
        self.net.on("news.google.com/rss/search", lambda call: net.Response(200, rss(STORY[:2])))
        got = pack.make(self.s, self.conn, None, idea_id, home, NOW, search=False, news_pause=0)
        text = got["path"].read_text()
        self.assertIn("## 3. What worked on this topic", text)
        self.assertIn("No watched channel has a video on it in this window any more.", text)
        self.assertEqual(got["headlines"], 2)


class Replay(Base):
    def setUp(self):
        super().setUp()
        seed_niche(self.conn)
        self.s = niche_settings()
        self.s.data["alerts"]["gap_min"] = 30
        seed_video(self.conn, "hot1", W1, views=4000, age_days=1, kind="short", title="Paneer Tikka trick",
                   topic="paneer tikka")
        seed_video(self.conn, "dal1", W2, views=1000, age_days=2, topic="dal")
        seed_video(self.conn, "dal2", W3, views=1100, age_days=2, topic="dal")
        # What was known before now: history from three days ago, and the hot Short at 3,500 views 12 hours ago.
        self.conn.execute("INSERT INTO video_views VALUES ('dal1', ?, 900)", (NOW - 3 * DAY,))
        self.conn.execute("INSERT INTO video_views VALUES ('hot1', ?, 3500)", (NOW - 12 * 3600,))
        self.conn.commit()

    def test_the_replay_uses_only_what_was_known_and_saves_nothing(self):
        got = alerts.replay(self.s, self.conn, None, NOW, days=2)
        rising = got["rising"]
        # Only the 8 PM slot of the day before knew the Short's views (3,500 = 3.5 times its usual).
        self.assertEqual([(i["slot"], i["topic"], i["strength"]) for i in rising["items"]],
                         [("shaam", "Paneer Tikka", 3.5)])
        self.assertEqual(rising["verdict"], "pass")
        self.assertEqual(got["news"]["verdict"], "too little history", "no news was ever collected")
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM alerts").fetchone()[0], 0)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM ideas").fetchone()[0], 0)
        self.assertIn("-> PASS ==", alerts.replay_text(got))


class InTheBrief(Base):
    def test_the_morning_brief_carries_the_hot_items_whole(self):
        from vidur import report
        seed_niche(self.conn)
        s = niche_settings()
        long_block = "RIYA COOKS · Paneer Tikka · abhi chal raha hai\n" + "x" * 900
        text = report.morning(s, self.conn, None, None, NOW, use_ai=False, make_draft=False,
                              hot=[long_block, long_block, long_block])
        self.assertIn("ABHI HOT (alerts naye hain, abhi test nahi hue)\n\n1. RIYA COOKS · Paneer Tikka", text)
        self.assertEqual(text.count("x" * 900), 3, "never cut")
        self.assertNotIn("ABHI HOT", report.morning(s, self.conn, None, None, NOW, use_ai=False, make_draft=False))
