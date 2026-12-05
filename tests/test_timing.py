"""When to post: slots and weekdays with counts, his own uploads first when there are enough, a default when the data
is thin, and his viewers' weekdays by the middle day (one viral day must not decide)."""
import datetime as dt

from vidur import channels, db, timing

from .helpers import NOW, OWN, W1, W2, W3, Base, niche_settings, seed_niche, settings

IST = dt.timezone(dt.timedelta(hours=5, minutes=30))


def at(date: str, hour: int, minute: int = 0) -> int:
    """A moment in India's time, as seconds."""
    d = dt.date.fromisoformat(date)
    return int(dt.datetime(d.year, d.month, d.day, hour, minute, tzinfo=IST).timestamp())


def put(conn, vid, cid, published_at, views, kind="long"):
    db.save_video(conn, {"id": vid, "channel_id": cid, "kind": kind, "title": f"Video {vid}",
                         "published_at": published_at, "views": views}, NOW)


class Slots(Base):
    def setUp(self):
        super().setUp()
        self.s = niche_settings()
        seed_niche(self.conn)                 # 8 old long videos per channel at 1,000 views, all at 6:30 AM
        for cid in (W1, W2, W3):
            for n in range(12):
                day = (dt.date(2026, 12, 1) + dt.timedelta(days=n)).isoformat()
                put(self.conn, f"{cid[2:4]}-eve-{n}", cid, at(day, 19, 10 if n % 2 else 50), 3000)   # hits
                put(self.conn, f"{cid[2:4]}-noon-{n}", cid, at(day, 13), 1000)
        self.conn.commit()
        channels.tidy(self.s, self.conn)
        self.own = self.s.channels("own")[0]

    def test_the_table_counts_each_slot(self):
        t = timing.table(self.s, self.conn, [W1, W2, W3], "long", NOW, timing.DAYS)
        slots = {s["label"]: (s["n"], s["hit_pct"], s["median_x"]) for s in t["slots"]}
        self.assertEqual(slots["6–9 PM"], (36, 100, 3.0))
        self.assertEqual(slots["12–3 PM"], (36, 0, 1.0))
        self.assertEqual(slots["6–9 AM"], (24, 0, 1.0))
        self.assertEqual((t["n"], t["hits"]), (96, 36))

    def test_the_best_slot_with_enough_videos_and_its_usual_minute(self):
        a = timing.advice(self.s, self.conn, self.own, "long", NOW)
        self.assertEqual((a["source"], a["slot"], a["time"]), ("niche", "6–9 PM", "19:30"),
                         "half went up at 7:10 and half at 7:50: the usual minute is 7:30")
        self.assertIn("36 niche long videos went up in the 6–9 PM slot; 100% of them became hits", a["why"])
        self.assertEqual(a["days"], [], "about 14 videos per weekday: too few to call any weekday better")

    def test_too_few_videos_means_the_default_and_says_so(self):
        a = timing.advice(self.s, self.conn, self.own, "short", NOW)
        self.assertEqual((a["source"], a["time"], a["days"]), ("default", "13:00", []))
        self.assertIn("is the settings default, not from the data", a["why"])

    def test_his_own_uploads_lead_once_there_are_enough(self):
        for n in range(64):
            day = (dt.date(2026, 10, 1) + dt.timedelta(days=n)).isoformat()
            put(self.conn, f"own-s-{n}", OWN, at(day, 9) if n % 2 else at(day, 21), 600 if n % 2 else 100, "short")
        self.conn.commit()
        a = timing.advice(self.s, self.conn, self.own, "short", NOW)
        self.assertEqual((a["source"], a["slot"], a["time"]), ("own", "9 AM–12 PM", "09:00"))
        self.assertIn("32 of your own Shorts", a["why"])

    def test_labels(self):
        self.assertEqual(timing.time_label("19:00"), "7 PM")
        self.assertEqual(timing.time_label("13:30"), "1:30 PM")
        self.assertEqual(timing.time_label("00:00"), "12 AM")
        self.assertEqual(timing.slot_label((9, 12)), "9 AM–12 PM")


class WatchDays(Base):
    def test_the_middle_day_not_the_average(self):
        s = settings()
        db.save_channel(self.conn, {"id": OWN, "slug": "riyacooks", "name": "Riya Cooks", "role": "own",
                                    "niche": "cooking"}, NOW)
        start = dt.date(2026, 11, 15)               # a Sunday; 8 weeks of days
        for n in range(56):
            day = start + dt.timedelta(days=n)
            views = 1000 if day.weekday() == 6 else 100
            if n == 1:
                views = 100_000                      # one viral Monday
            self.conn.execute("INSERT INTO own_daily (channel_id, day, content, views) VALUES (?, ?, 'shorts', ?)",
                              (OWN, day.isoformat(), views))
        got = timing.watch_days(s, self.conn, s.channels("own")[0], NOW)["shorts"]
        best = max(got, key=lambda d: d["vs"])
        self.assertEqual(best["label"], "Sun")
        self.assertEqual(next(d for d in got if d["label"] == "Mon")["views"], 100, "the viral day doesn't count")
        self.assertNotIn("long", timing.watch_days(s, self.conn, s.channels("own")[0], NOW))

