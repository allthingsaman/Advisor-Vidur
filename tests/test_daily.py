"""The 9 AM daily report: yesterday's views counted per video, the pace to YouTube's bar on the goal date (the bar's
own window on that day), today's part of the weekly plan, and the advice's number check."""
import calendar
import datetime as dt

from vidur import daily, db

from .helpers import DAY, NOW, OWN, Base, fake_groq, niche_settings, pool, seed_niche, seed_video

START = calendar.timegm((2027, 1, 8, 18, 30, 0))     # Sat 9 Jan 2027, midnight in India: "yesterday" for NOW
END = dt.date(2027, 1, 8)                             # Google's newest day, two days behind


class Report(Base):
    def setUp(self):
        super().setUp()
        self.s = niche_settings()
        seed_niche(self.conn)                         # his old videos: counted at NOW only, so not part of yesterday

    def text(self, s=None, **kw):
        return daily.text(s or self.s, self.conn, kw.pop("pool", None), NOW, use_ai=kw.pop("use_ai", False))

    def snap(self, vid, at, views):
        self.conn.execute("INSERT OR REPLACE INTO video_views VALUES (?, ?, ?)", (vid, at, views))

    def yesterday_videos(self):
        seed_video(self.conn, "old-1", OWN, views=1600, age_days=5)
        seed_video(self.conn, "new-1", OWN, views=900, kind="short", title="Paneer in 30 seconds",
                   age_days=(NOW - START - 2 * 3600) / DAY)
        self.conn.execute("DELETE FROM video_views WHERE video_id IN ('old-1', 'new-1')")
        self.snap("old-1", START - 3600, 1000)
        self.snap("old-1", START + 20 * 3600, 1600)
        self.snap("new-1", START + 3 * 3600, 200)
        self.snap("new-1", START + 20 * 3600, 900)
        db.log_run(self.conn, "youtube", START + 20 * 3600, 1.0, True, "ok")
        self.conn.commit()

    def private(self, kind="shorts", days=7, value=1000, minutes=0, views=1500, gained=3, lost=1):
        for n in range(days):
            day = (END - dt.timedelta(days=n)).isoformat()
            self.conn.execute("INSERT INTO own_daily (channel_id, day, content, views, engaged_views, minutes) "
                              "VALUES (?, ?, ?, ?, ?, ?)", (OWN, day, kind, views, value, minutes))
            self.conn.execute("INSERT OR REPLACE INTO own_subs (channel_id, day, gained, lost, views) VALUES (?, ?, ?, ?, ?)",
                              (OWN, day, gained, lost, views))
        self.conn.commit()

    def test_yesterday_is_counted_per_video_and_new_videos_listed(self):
        self.yesterday_videos()
        text = self.text()
        self.assertTrue(text.startswith("Vidur · roz ka report · Sun 10 Jan"))
        self.assertIn("Kal (Sat 9 Jan): tumhare videos pe 1,500 views, 1 naya video (1 Short).", text,
                      "600 more on the old video, 900 on the new one")
        self.assertIn("  - Paneer in 30 seconds · Short · abhi 900 views · https://youtu.be/new-1", text)
        self.assertIn("Subscribers 5,000 (YouTube bada count gol karke dikhata hai", text)
        self.conn.execute("UPDATE channels SET subscribers = 985")
        for day, subs in (("2027-01-08", 980), ("2027-01-09", 985)):
            self.conn.execute("INSERT INTO channel_stats VALUES (?, ?, ?, 0, 0)", (OWN, day, subs))
        self.assertIn("Subscribers 985 (+5 kal).", self.text())
        self.assertLess(len(text), 4096)

    def test_no_earlier_count_or_no_collect_is_said_not_shown_as_zero(self):
        self.yesterday_videos()
        self.conn.execute("DELETE FROM video_views WHERE at < ?", (START,))      # the first day Vidur read them
        self.conn.execute("DELETE FROM video_views WHERE video_id = 'new-1'")
        self.assertIn("views nahi gine ja sake (Vidur ke paas kal se pehle ki ginti nahi thi)", self.text())
        self.yesterday_videos()
        self.conn.execute("DELETE FROM runs")
        self.assertIn("views nahi gine ja sake", self.text(), "no collect ran yesterday")

    def test_shorts_channel_pace_to_the_goal_date(self):
        self.conn.execute("UPDATE channels SET subscribers = 985")
        self.private()
        text = self.text()
        self.assertIn("Google (Fri 8 Jan, 2 din peeche): 1,500 views, 0 watch hours (long + live), 1,000 Shorts engaged "
                      "views; subscribers +3 -1.", text)
        self.assertIn("1 Feb tak (22 din): 1,000 subscribers aur 1 crore Shorts views (90 din) chahiye.", text)
        self.assertIn("Subscribers 985; pichhle 7 din roz +2 → 1 Feb ko lagbhag 1,029.", text)
        self.assertIn("Shorts views jo 1 Feb ko ginenge: abhi 7,000. Pichhle 7 din roz 1,000 aaye → 1 Feb ko lagbhag "
                      "31 hazaar.", text, "the 24 days Google hasn't sent yet, at the last 7 days' pace")
        self.assertIn("Is raftaar se 1 Feb tak nahi hoga. Chahiye: roz 4.2 lakh Shorts views.", text,
                      "the subscribers will make it, so only the Shorts views are asked for")

    def test_long_channel_counts_the_hours_that_will_still_count_on_the_goal_date(self):
        s = niche_settings(lean="long")
        self.private(kind="long", days=28, value=0, minutes=600, views=200)
        self.conn.execute("INSERT INTO own_daily (channel_id, day, content, views, minutes) VALUES (?, '2026-01-15', "
                          "'long', 10, 6000)", (OWN,))                           # 100 hours, out of the window by 1 Feb
        text = self.text(s)
        self.assertIn("1 Feb tak (22 din): 4,000 watch hours (365 din, long + live) chahiye.", text)
        self.assertIn("Watch hours jo 1 Feb ko ginenge: abhi 280 (aaj 380 hain; 100 purane ghante tab tak 365 din se "
                      "bahar ho jaayenge). Pichhle 7 din roz 10 ghante aaye → 1 Feb ko lagbhag 520.", text)
        self.assertIn("Chahiye: roz 155 ghante, yaani about 3,100 long-video views roz (tumhare viewers ek view pe about "
                      "3 min dekhte hain).", text)

    def test_today_and_yesterday_from_the_saved_weekly_plan(self):
        days = [(dt.date(2027, 1, 9) + dt.timedelta(days=n)).isoformat() for n in range(7)]

        def i(id_, kind, post, make):
            return {"id": id_, "kind": kind, "hook": id_, "bonus": False, "post": post, "make": make}
        db.set_meta(self.conn, "week_plan", {"made_at": 0, "days": days, "channels": {"riyacooks": [
            i("C1", "short", ["2027-01-09", "13:00"], [["2027-01-09", 0.75]]),
            i("C2", "long", ["2027-01-10", "19:00"], [["2027-01-08", 2], ["2027-01-09", 2]]),
            i("C3", "long", ["2027-01-12", "19:00"], [["2027-01-10", 2], ["2027-01-11", 2]]),
            i("C4", "short", ["2027-01-10", "13:00"], [["2027-01-10", 0.75]])]}})
        text = self.text()
        self.assertIn("Kal ka plan: 1 Short post karna tha; aaye kuch nahi.", text)
        self.assertIn("Aaj ka plan: post C4 (Short) 1 PM; post C2 (long) 7 PM; banao C3 (long, 2 ghante).", text)
        self.assertIn("Ek fix: ", text)

    def test_without_a_plan_the_best_idea_is_named(self):
        self.conn.execute("INSERT INTO ideas (id, channel, week, topic, kind, rating, state) VALUES "
                          "('C11', 'riyacooks', '2027-01-04', 'paneer', 'short', 80, 'new')")
        self.assertIn("Aaj: is hafte ka plan nahi bana (/week bhejo). Sabse achha idea: C11 (Short, 80/100).", self.text())

    def test_advice_on_top_and_invented_numbers_are_dropped(self):
        s = niche_settings()
        s.data["ai"]["advisor"] = {"service": "groq", "model": "openai/gpt-oss-120b"}
        answers = iter(["Aaj ek Short daalo, upload hi pehla fix hai.", "Kal 12 Shorts daalo.", "Phir se 99 crore."])
        asked = fake_groq(self.net, lambda system, prompt: next(answers))
        text = self.text(s, pool=pool(self.conn), use_ai=True)
        self.assertIn("Sun 10 Jan\n\nAaj ek Short daalo, upload hi pehla fix hai.\n\n1. RIYA COOKS", text)
        system = asked[0]["messages"][0]["content"]
        self.assertIn("never add a number", system)
        self.assertIn('"tum" (never "tu", never "aap")', system)
        self.assertIn("daily report", system)
        text = self.text(s, pool=pool(self.conn), use_ai=True)
        self.assertTrue(text.startswith("Vidur · roz ka report · Sun 10 Jan\n\n1. RIYA COOKS"),
                        "both tries invented a number: no advice at all")
