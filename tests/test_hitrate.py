"""Vidur's hit rate: a taken idea is linked to the video made from it, judged on its views 7 days after it went up,
and set against his other videos of the same time."""
from vidur import channels, hitrate, ideas, marks

from .helpers import DAY, NOW, OWN, Base, niche_settings, seed_niche, seed_video


def idea(conn, own, key, kind="long"):
    i = {"topic": key, "name": key.title(), "kind": kind, "angle": "guide", "rating": 70,
         "parts": {"demand": 70, "timing": 50, "gap": 50, "fit": 50}, "sure": "medium", "role": "core",
         "deadline": NOW, "why": "test", "facts": {}}
    return ideas.save(conn, own, ideas.week_of(NOW, niche_settings().tz), i, None, NOW)


class HitRate(Base):
    def setUp(self):
        super().setUp()
        self.s = niche_settings()
        seed_niche(self.conn)                       # his 8 long and 8 short videos, 30 days and older, at 1,000 views
        channels.tidy(self.s, self.conn)
        self.own = self.s.channels("own")[0]

    def test_nothing_taken_yet_shows_the_line_to_beat(self):
        line = hitrate.line(hitrate.summary(self.s, self.conn, NOW))
        self.assertIn("abhi koi idea liya nahi gaya", line)
        self.assertIn("Tumhare baaki videos: 0 of 6 hit (0%)", line,
                      "his videos of the last 90 days that had a normal (5 older videos) when they went up")

    def test_a_taken_idea_its_video_and_the_result(self):
        hit = idea(self.conn, self.own, "paneer tikka")
        missed = idea(self.conn, self.own, "dal")
        fresh = idea(self.conn, self.own, "momos", "short")
        marks.take(self.conn, missed, "command", now=NOW - 30 * DAY)
        marks.take(self.conn, hit, "command", now=NOW - 12 * DAY)
        marks.take(self.conn, fresh, "command", now=NOW - 2 * DAY)
        seed_video(self.conn, "pt-1", OWN, views=5000, age_days=10, title="Paneer Tikka dhaba style",
                   topic="paneer tikka")
        seed_video(self.conn, "other-1", OWN, views=900, age_days=9, title="Aloo ki sabzi", topic="aloo")
        self.conn.execute("INSERT INTO video_views VALUES ('pt-1', ?, 2500)", (NOW - 3 * DAY,))   # day 7: 2,500
        self.conn.commit()
        s = hitrate.summary(self.s, self.conn, NOW)
        self.assertEqual((s["taken"], s["made"], s["missed"], s["judged"], s["hits"]), (3, 1, 1, 1, 1))
        row = next(r for r in s["rows"] if r["idea"]["id"] == hit)
        self.assertEqual((row["video"]["id"], row["result"]["times"], row["result"]["exact"]), ("pt-1", 2.5, True),
                         "judged on day 7's views, not today's 5,000")
        self.assertEqual((s["others"], s["others_hits"]), (3, 0), "his other videos since the first idea was taken")
        line = hitrate.line(s)
        self.assertIn("3 ideas liye, 1 pe video bana, 1 ka 7 din ka result aaya, unme 1 hit (100%)", line)
        self.assertIn("Abhi data bahut kam hai", line)
        text = hitrate.text(self.s, self.conn, NOW)
        self.assertIn(f"- {hit} (liya", text)
        self.assertIn("\"Paneer Tikka dhaba style\" · 2.5x normal · HIT", text)
        self.assertIn(f"- {missed} (liya", text)
        self.assertIn("21 din mein video nahi aaya", text)
        self.assertIn(f"- {fresh} (liya", text)
        self.assertIn("abhi video nahi aaya", text)

    def test_a_video_on_another_topic_or_kind_is_not_linked(self):
        taken = idea(self.conn, self.own, "paneer tikka")
        marks.take(self.conn, taken, "command", now=NOW - 5 * DAY)
        seed_video(self.conn, "s-1", OWN, views=900, age_days=3, kind="short", title="Paneer Tikka in 30 seconds",
                   topic="paneer tikka")
        seed_video(self.conn, "l-1", OWN, views=900, age_days=2, title="Aloo ki sabzi", topic="aloo")
        self.conn.commit()
        (row,) = hitrate.matches(self.s, self.conn, NOW)
        self.assertIsNone(row["video"], "a Short is not the long video he took")
        self.assertEqual(row["state"], "not yet")
