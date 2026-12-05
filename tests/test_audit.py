"""The channel audit: fixed rules in a fixed order, the first that fails is the one fix, the rest still shown."""
import datetime as dt

from vidur import audit, channels

from .helpers import NOW, OWN, Base, niche_settings, seed_niche, seed_video

END = dt.date(2027, 1, 8)            # Google's newest day, two days behind


class Audit(Base):
    def setUp(self):
        super().setUp()
        self.s = niche_settings()
        seed_niche(self.conn)
        channels.tidy(self.s, self.conn)
        self.own = self.s.channels("own")[0]

    def uploads(self, long=8, short=28):
        for n in range(long):
            seed_video(self.conn, f"up-long-{n}", OWN, views=1500, age_days=1 + n * 3, kind="long", now=NOW)
        for n in range(short):
            seed_video(self.conn, f"up-short-{n}", OWN, views=1000, age_days=0.5 + n, kind="short", now=NOW)
        self.conn.commit()

    def numbers(self, views=400, gained=4, lost=1, shown=8000, ctr=6.0, stay_long=45, stay_short=80):
        for n in range(28):
            day = (END - dt.timedelta(days=n)).isoformat()
            self.conn.execute("INSERT INTO own_daily (channel_id, day, content, views, minutes) VALUES (?, ?, 'long', "
                              "?, 600)", (OWN, day, views))
            self.conn.execute("INSERT INTO own_subs (channel_id, day, gained, lost, views) VALUES (?, ?, ?, ?, ?)",
                              (OWN, day, gained, lost, views))
            self.conn.execute("INSERT INTO own_traffic (channel_id, day, source, views) VALUES (?, ?, 'yt_search', ?)",
                              (OWN, day, views))
        for n in range(4):
            self.conn.execute("INSERT INTO own_reach VALUES (?, ?, ?, ?, ?)",
                              (OWN, END.isoformat(), f"up-long-{n}", shown // 4, shown / 4 * ctr / 100))
            self.conn.execute("INSERT INTO own_video_stats VALUES (?, ?, '28d', ?, 1000, 100, 60, ?, 2)",
                              (OWN, f"up-long-{n}", END.isoformat(), stay_long))
        for n in range(6):
            self.conn.execute("INSERT INTO own_video_stats VALUES (?, ?, '28d', ?, 1000, 10, 20, ?, 0)",
                              (OWN, f"up-short-{n}", END.isoformat(), stay_short))
        self.conn.commit()

    def test_too_few_uploads_comes_first(self):
        a = audit.audit(self.s, self.conn, self.own, NOW)
        self.assertEqual(a["fix"]["key"], "uploads")
        self.assertIn("in 28 days: 0 long and 0 Shorts; the plan is 8 long and 28 Shorts", a["checks"][0]["seen"])
        self.assertEqual(a["checks"][1]["state"], "no data", "no private numbers yet: said, not guessed")

    def test_low_click_rate_is_the_fix_once_uploads_are_fine(self):
        self.uploads()
        self.numbers(ctr=2.0)
        a = audit.audit(self.s, self.conn, self.own, NOW)
        self.assertEqual(a["fix"]["key"], "ctr")
        self.assertIn("2.0% clicked (bar 4.0%)", next(r for r in a["checks"] if r["key"] == "ctr")["seen"])
        self.assertEqual(next(r for r in a["checks"] if r["key"] == "uploads")["state"], "ok")

    def test_then_how_long_people_stay(self):
        self.uploads()
        self.numbers(stay_long=20)
        a = audit.audit(self.s, self.conn, self.own, NOW)
        self.assertEqual(a["fix"]["key"], "stay_long")
        self.assertIn("the typical viewer watches 20% (4 videos; bar 35%)", a["fix"]["seen"])

    def test_losing_subscribers_and_too_few_clicks_to_judge(self):
        self.uploads()
        self.numbers(gained=0, lost=3, shown=900)
        a = audit.audit(self.s, self.conn, self.own, NOW)
        ctr = next(r for r in a["checks"] if r["key"] == "ctr")
        self.assertEqual(ctr["state"], "no data")
        self.assertEqual(a["fix"]["key"], "subs", "no new subscribers is under the bar, and it comes before 'losing'")
        self.assertEqual(next(r for r in a["checks"] if r["key"] == "losing")["state"], "fix")

    def test_all_fine_means_more_of_what_worked(self):
        self.uploads()
        self.numbers(gained=20)
        a = audit.audit(self.s, self.conn, self.own, NOW)
        self.assertEqual(a["fix"]["key"], "keep")
        self.assertIn("the topic or format that did best", a["fix"]["fix"])
        text = audit.text(self.s, self.conn, NOW)
        self.assertIn("ONE FIX: More of what worked.", text)
        self.assertIn("Where views come from: YouTube search 100%.", text)
        self.assertIn("These bars are rules of thumb", text)
