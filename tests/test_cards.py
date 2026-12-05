"""Ideas on Telegram: the week's list, one channel's list, one idea's card, the "liya" mark and the pack reply."""
import shutil
import tempfile
from pathlib import Path

from vidur import cards, channels, ideas, marks, net, pack

from .helpers import NOW, W1, Base, FakeYouTube, niche_settings, pool, rss, seed_niche
from .test_ideas import topic
from .test_pack import HEADLINES


class Cards(Base):
    def setUp(self):
        super().setUp()
        seed_niche(self.conn)
        self.s = niche_settings(fit={"confidence": "low", "why": "its views are on Instagram"})
        topic(self.conn, "paneer tikka", (3000, 2500, 300), (5, 6, 8))
        topic(self.conn, "paneer tikka", (8000,), (5,), kind="short", angle="funny")
        topic(self.conn, "dal makhani", (1500, 1400), (4, 9))
        channels.tidy(self.s, self.conn)
        ideas.make(self.s, self.conn, None, NOW, use_ai=False, ask_news=False)
        self.long_id = self.conn.execute("SELECT id FROM ideas WHERE kind = 'long' AND topic = 'paneer tikka'").fetchone()[0]

    def test_the_weeks_list(self):
        text = cards.week_list(self.s, self.conn, NOW)
        lines = text.split("\n")
        self.assertEqual(lines[0], "Vidur · this week's ideas · week of 04 Jan")
        self.assertIn("Ratings are not tested yet", lines[1])
        self.assertIn("RIYA COOKS (cooking · mostly Shorts)", text)
        self.assertIn(f"\n{self.long_id} · ", text)
        self.assertIn("Paneer Tikka Guide: Shuru Kaise Karein", text, "without an AI title, the plain one")
        self.assertIn("One idea in full: /idea C11 · To accept one: /pack C11", text)
        self.assertNotIn("Why:", text, "the whole list stays short")
        one = cards.week_list(self.s, self.conn, NOW, channel=self.s.channels("own")[0])
        self.assertIn("Why: 3 channel, 4 video · typical video 2.75x · best of 7 days 8.0x (Tadka Lab) · 2 of 2 channels made it this week", one)
        self.assertIn("Fit 50 (low confidence) · best as", one)

    def test_which_channel_a_word_means(self):
        own = self.s.channels("own")[0]
        for word in ("cooking", "riyacooks", "C", "riya", "Riya Cooks"):
            self.assertEqual(cards.which_channel(self.s, self.conn, word), own, word)
        self.assertIsNone(cards.which_channel(self.s, self.conn, "gaming"))
        self.assertIsNone(cards.which_channel(self.s, self.conn, ""))

    def test_one_ideas_card(self):
        text = cards.card(self.s, self.conn, self.long_id.lower(), NOW)
        self.assertTrue(text.startswith(f"{self.long_id} · Riya Cooks · long video · "))
        for part in ("Topic: Paneer Tikka · kind of video: guide", "THE 4 PARTS OF THE RATING", "Why: ", "Fit: ",
                     "WHAT WORKED ON THIS TOPIC", "Tadka Lab · 3,000 views · 3.0x their normal",
                     f"To accept it: /pack {self.long_id}"):
            self.assertIn(part, text)
        self.assertRegex(text, r"https://youtu\.be/paneertikka-long-0-5")
        with self.assertRaises(ValueError):
            cards.card(self.s, self.conn, "Z99", NOW)

    def test_taking_an_idea_is_marked_once_and_remembered(self):
        got = marks.take(self.conn, self.long_id, via="command", now=NOW)
        self.assertEqual((got["state"], got["again"]), ("taken", False))
        self.assertEqual(marks.take(self.conn, self.long_id, via="chat", now=NOW + 60)["again"], True)
        self.assertEqual(marks.taken_at(self.conn, self.long_id), NOW)
        self.assertEqual([tuple(r) for r in self.conn.execute("SELECT idea_id, mark, via FROM marks")],
                         [(self.long_id, "taken", "command"), (self.long_id, "taken", "chat")])
        self.assertIn("You accepted it: 10 Jan, 06:30 AM", cards.card(self.s, self.conn, self.long_id, NOW))
        self.assertIn("you accepted", cards.week_list(self.s, self.conn, NOW))
        ideas.make(self.s, self.conn, None, NOW + 60, use_ai=False, ask_news=False)
        self.assertEqual(ideas.get(self.conn, self.long_id)["state"], "taken", "a new list keeps the mark")
        with self.assertRaises(ValueError):
            marks.take(self.conn, "Z99", via="chat")

    def test_the_pack_reply(self):
        home = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: shutil.rmtree(home))
        self.net.on("news.google.com/rss/search", lambda call: net.Response(200, rss(HEADLINES)))
        yt = FakeYouTube(self.net)
        yt.channel(W1, "Tadka Lab")
        yt.video(W1, "s1", views=70000, title="Paneer Tikka kaise banaye")
        yt.video(W1, "s2", views=90000, title="Paneer Tikka Recipe")
        yt.search_results["Paneer Tikka"] = [("s1", W1), ("s2", W1)]
        got = pack.make(self.s, self.conn, pool(self.conn), self.long_id, home, NOW, news_pause=0)
        text = cards.pack_reply(self.s, got)
        lines = text.split("\n")
        self.assertEqual(lines[0], f"Pack {self.long_id} ready: Paneer Tikka Guide: Shuru Kaise Karein")
        self.assertEqual(lines[1], "Riya Cooks · long video, 6 to 9 minutes (about 960 to 1,440 words, plus opinion slots)")
        for part in ("On YouTube this week: 2 videos on this topic, 1 of them in Hindi or Hinglish.",
                     "News: 3 headlines from the last 7 days are in the pack", "BEST ON THIS TOPIC",
                     f"Write the script for Vidur pack {self.long_id}", "Claude Code fetches it"):
            self.assertIn(part, text)
        self.assertIn("You accepted this idea before", cards.pack_reply(self.s, got, again=True))
        self.assertIn(f"40 headlines from the last 7 days; the newest {pack.NEWS_SHOWN} are in the pack",
                      cards.pack_reply(self.s, {**got, "headlines": 40}), "many headlines: say how many went in")
