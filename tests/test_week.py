"""The weekly plan: the week it covers, the schedule (one Short a day, long videos spaced on the data's best days,
deadlines first, hours as a guide), and the document written twice (HTML for the phone, Markdown for agents)."""
import calendar
import shutil
import tempfile
from pathlib import Path

import yaml

from vidur import channels, db, ideas, week

from .helpers import DAY, OWN, Base, niche_settings, seed_niche, seed_video
from .test_ideas import topic

SAT = calendar.timegm((2027, 1, 9, 13, 30, 0))       # Saturday 9 Jan 2027, 7 PM in India
WED = calendar.timegm((2027, 1, 6, 6, 30, 0))        # Wednesday 6 Jan 2027, noon in India


def item(n, kind="long", rating=75, due_days=7, state="new", role="core", urgency="hard"):
    return {"id": f"X{n}", "kind": kind, "hook": f"Idea {n}", "topic": "", "rating": rating, "rating_text": f"{rating}/100",
            "role": role, "state": state, "deadline": SAT + due_days * DAY, "why": "", "carried": False, "bonus": False,
            "late": False, "urgency": urgency}


ADVICE = {"long": {"days": [1, 3], "time": "19:00"}, "short": {"days": [], "time": "13:00"}}   # Tue, Thu best


class Window(Base):
    def test_saturday_plans_the_coming_week(self):
        s = niche_settings()
        days, key = week.window(s, SAT)
        self.assertEqual((days[0].isoformat(), days[-1].isoformat(), key), ("2027-01-10", "2027-01-16", "2027-01-11"))
        days, key = week.window(s, WED)
        self.assertEqual((days[0].isoformat(), key), ("2027-01-07", "2027-01-04"), "mid-week: this week's ideas")

    def test_hours_said_plainly(self):
        self.assertEqual([week.hrs(h) for h in (0.75, 1, 2, 4.5)], ["45 min", "1 hour", "2 hours", "4 hours 30 min"])
        self.assertEqual((week.videos(1, 1), week.videos(2, 7)), ("1 long + 1 Short", "2 long + 7 Shorts"))
        self.assertEqual([week._age(d) for d in (1 / 24, 0.5, 1.0, 4)], ["1 hour", "12 hours", "1 day", "4 days"])


class Schedule(Base):
    def setUp(self):
        super().setUp()
        self.s = niche_settings()
        self.own = self.s.channels("own")[0]
        self.days, _ = week.window(self.s, SAT)

    def plan(self, items):
        return week.schedule(self.s, self.own, items, self.days, ADVICE)

    def test_one_short_a_day_and_long_videos_on_the_best_days(self):
        got = self.plan([item(n, "short") for n in range(7)] + [item(10), item(11)])
        self.assertEqual([i["post"] for i in got["shorts"]], [(d, "13:00") for d in range(7)])
        self.assertEqual([(self.days[i["post"][0]].strftime("%a"), i["post"][1]) for i in got["longs"]],
                         [("Tue", "19:00"), ("Thu", "19:00")])
        self.assertEqual(got["longs"][0]["make"], [(0, 2.0), (1, 2.0)], "two days of making before it goes up")
        self.assertEqual((got["total"], got["guide"]), (13.25, 14))

    def test_a_close_deadline_comes_first(self):
        got = self.plan([item(10), item(11, due_days=2)])
        first = got["longs"][0]
        self.assertEqual((first["id"], self.days[first["post"][0]].strftime("%a")), ("X11", "Mon"))
        self.assertEqual(first["make"], [(0, 4)], "made in one go the day before")
        self.assertFalse(first["late"])

    def test_bonus_only_past_his_range_and_never_a_good_idea(self):
        got = self.plan([item(n, "short") for n in range(7)] + [item(10, rating=80), item(11, rating=75),
                                                                 item(12, rating=60), item(13, rating=55)])
        self.assertEqual({i["id"]: i["bonus"] for i in got["longs"]}, {"X10": False, "X11": False, "X12": True,
                                                                         "X13": True})
        self.assertEqual(got["total"], 13.25)
        got = self.plan([item(n, "short") for n in range(7)] + [item(10 + n, rating=71 + n) for n in range(4)])
        self.assertFalse(any(i["bonus"] for i in got["longs"]), "70 and up: never dropped for time")
        self.assertEqual(got["total"], 21.25, "over his hours, and the plan says so")

    def test_how_real_a_deadline_is(self):
        def u(why, state="new"):
            return week.urgency({"state": state}, {"deadline_why": why})
        self.assertEqual([u("Street Food Festival is 5 day(s) away"), u("a video on it is taking off right now"),
                          u("fresh news that no watched channel has covered yet"), u("x", state="hot")], ["hard"] * 4)
        self.assertEqual([u("the news about it is well above its usual"), u("coverage is rising now")], ["soft"] * 2)
        self.assertEqual([u("no rush seen in the data"), u("")], ["none"] * 2)

    def test_no_rush_spreads_out_and_is_never_late(self):
        got = self.plan([item(n, "short", due_days=1, urgency="none") for n in range(7)] +
                        [item(10, due_days=1, urgency="none"), item(11, due_days=1, urgency="none")])
        self.assertEqual([i["post"][0] for i in got["shorts"]], list(range(7)), "one a day, never two")
        self.assertEqual([self.days[i["post"][0]].strftime("%a") for i in got["longs"]], ["Tue", "Thu"],
                         "the data's best days, with two days of making each")
        self.assertFalse(any(i["late"] for i in got["longs"] + got["shorts"]))
        self.assertTrue(all(len(i["make"]) == 2 for i in got["longs"]), "no long video squeezed into one day")

    def test_warm_news_goes_early_but_never_doubles_up_or_says_late(self):
        got = self.plan([item(n, "short", due_days=1, urgency="soft") for n in range(3)] +
                        [item(10, rating=60, urgency="none"), item(11, due_days=1, urgency="soft")])
        self.assertEqual([i["post"][0] for i in got["shorts"]], [0, 1, 2])
        self.assertEqual(got["longs"][0]["id"], "X11", "the warm one is placed first")
        self.assertLessEqual(got["longs"][0]["post"][0], 3, "in the first half of the week")
        self.assertFalse(any(i["late"] for i in got["longs"] + got["shorts"]))

    def test_urgent_shorts_double_up_then_say_late(self):
        got = self.plan([item(n, "short", due_days=1) for n in range(3)])
        self.assertEqual([i["post"] for i in got["shorts"]][:2], [(0, "13:00"), (0, "17:00")])
        self.assertTrue(got["shorts"][2]["late"])


class Document(Base):
    def setUp(self):
        super().setUp()
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: shutil.rmtree(self.root))
        self.s = niche_settings()
        seed_niche(self.conn, SAT)
        for n in range(8):
            topic(self.conn, f"core dish {n}", (3000 - n * 200, 2500 - n * 200), (5, 6), now=SAT)
        seed_video(self.conn, "mine-1", OWN, views=1800, age_days=4, title="<script>alert(1)</script> Paneer | Dhaba",
                   now=SAT)
        channels.tidy(self.s, self.conn)
        _, key = week.window(self.s, SAT)
        ideas.make(self.s, self.conn, None, SAT, use_ai=False, ask_news=False, week=key)
        self.conn.commit()

    def build(self, home):
        home.mkdir(parents=True, exist_ok=True)
        (home / "vidur.yaml").write_text(yaml.safe_dump(self.s.data), encoding="utf-8")
        return week.build(self.s, self.conn, None, home, SAT)

    def test_both_files_from_the_same_plan(self):
        got = self.build(self.root / "data")
        md, html = got["md"].read_text(), got["html"].read_text()
        for heading in ("## At a glance", "## 1. What happened this week", "## 2. When to post",
                        "## 3. Next week's plan", "## 4. Day by day", "## 5. One fix per channel", "## 6. Comments",
                        "## 7. Vidur's hit rate", "## 8. For AI agents"):
            self.assertIn(heading, md)
        self.assertIn("# Vidur · Weekly plan · Sun 10 Jan – Sat 16 Jan 2027", md)
        planned = [r[0] for r in self.conn.execute("SELECT id FROM ideas WHERE week = '2027-01-11' AND state != 'off'")]
        self.assertTrue(planned)
        for idea_id in planned:
            self.assertIn(f"**{idea_id}**", md)
        saved = db.get_meta(self.conn, "week_plan")
        self.assertEqual((saved["days"][0], saved["days"][-1]), ("2027-01-10", "2027-01-16"), "kept for the 9 AM report")
        self.assertEqual(sorted(i["id"] for i in saved["channels"]["riyacooks"]), sorted(planned))
        self.assertTrue(all(i["post"][0] in saved["days"] for i in saved["channels"]["riyacooks"]))
        self.assertEqual(db.get_meta(self.conn, "week_plan:2027-01-10"), saved, "kept by week for the Sunday review")
        self.assertIn("### Sun 10 Jan", md)
        self.assertIn("| Id | Type | Idea | Rating | Make | Post | Due |", md)
        self.assertIn("<table>", html)
        self.assertNotIn("<script>", html, "a video title can't put code into the page")
        self.assertIn("&lt;script&gt;", html)
        self.assertNotIn("http", html.split("<style>")[1].split("</style>")[0], "no outside fonts or files")
        self.assertEqual(got["send"], [got["html"], got["md"]], "on the laptop the files stay in the data folder")
        self.assertTrue(got["html"].parent.match("out/week"))
        self.assertIn("Riya Cooks:", got["caption"])
        self.assertIn("give the .md to your AI agent", got["caption"])

    def test_on_the_server_the_files_go_where_hermes_sends_from(self):
        got = self.build(self.root / ".hermes" / "vidur")
        docs = self.root / ".hermes" / "cache" / "documents"
        self.assertEqual(got["send"], [docs / "Vidur-plan-2027-01-10.html", docs / "Vidur-plan-2027-01-10.md"])
        self.assertTrue(all(p.exists() for p in got["send"]))
        message = week.message(got)
        self.assertTrue(message.startswith("Vidur · next week's plan (Sun 10 Jan – Sat 16 Jan) is ready."))
        self.assertIn(f"\nMEDIA:{docs / 'Vidur-plan-2027-01-10.html'}\nMEDIA:{docs / 'Vidur-plan-2027-01-10.md'}", message)

    def test_old_plans_are_tidied(self):
        folder = self.root / "data" / "out" / "week"
        folder.mkdir(parents=True)
        for n in range(20):
            (folder / f"Vidur-plan-2026-0{1 + n // 10}-{10 + n % 10}.md").write_text("old")
        self.build(self.root / "data")
        self.assertEqual(len(list(folder.glob("Vidur-plan-*"))), 2 * week.KEEP)
        self.assertTrue((folder / "Vidur-plan-2027-01-10.html").exists(), "the newest are kept")

