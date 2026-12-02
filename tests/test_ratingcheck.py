"""The rating check: the pass mark as numbers, the thirds, the tuning, no peeking, and the report."""
import calendar
import tempfile
from pathlib import Path

from vidur import db, ideas, ratingcheck

from .helpers import DAY, NOW, W1, W2, W3, Base, niche_settings, seed_niche, seed_video

W = {"demand": 0.4, "timing": 0.25, "gap": 0.15, "fit": 0.2}


def row(topic, demand, hit, copy=0.0, outcome=1.0, channel="c", monday=1, timing=40, gap=50):
    return {"channel": channel, "monday": monday, "topic": topic, "copy": copy, "hit": hit,
            "parts": {"demand": demand, "timing": timing, "gap": gap}, "outcome": outcome, "videos_after": 1}


class PassMark(Base):
    def test_the_numbers_are_fixed(self):
        self.assertEqual(ratingcheck.PASS, {"min_topics": 60, "top_minus_bottom": 15, "top_minus_all": 10,
                                            "top_minus_copy": 5})

    def test_thirds_by_rating_and_by_copying_last_week(self):
        rows = [row("a", 90, True, copy=0.1), row("b", 80, True, copy=0.2), row("c", 60, False, copy=5.0),
                row("d", 50, True, copy=4.0), row("e", 30, False, copy=0.3), row("f", 20, False, copy=0.4),
                row("nobody made it", 99, False, outcome=None),
                row("x", 70, True, channel="tiny"), row("y", 10, False, channel="tiny")]
        e = ratingcheck.evaluate(rows, W)
        self.assertEqual((e["rated"], e["tested"], e["not_tested"], e["in_small_lists"]), (9, 8, 1, 2))
        self.assertEqual((e["lists"], e["third"]), (1, 2))
        self.assertEqual((e["top"], e["bottom"], e["all"], e["copy"]), (100.0, 0.0, 50.0, 50.0))

    def test_verdict_at_the_exact_marks(self):
        base = {"tested": 60, "top": 50.0, "bottom": 35.0, "all": 40.0, "copy": 45.0}
        self.assertEqual(ratingcheck.verdict(base)[0], "pass")
        self.assertEqual(ratingcheck.verdict({**base, "tested": 59})[0], "too_few")
        self.assertEqual(ratingcheck.verdict({**base, "bottom": 35.1})[0], "fail")
        self.assertEqual(ratingcheck.verdict({**base, "all": 40.1})[0], "fail")
        outcome, lines = ratingcheck.verdict({**base, "copy": 45.1})
        self.assertEqual(outcome, "fail")
        self.assertTrue(lines[0].startswith("PASS") and lines[2].startswith("FAIL"))
        self.assertIn("+4.9 points (needed: +5)", lines[2])
        self.assertEqual(ratingcheck.verdict({"tested": 80, "top": None})[0], "too_few")

    def test_tuning_finds_the_part_that_tells_hits_from_misses(self):
        rows = []
        for n in range(9):       # timing separates the hits; demand points the wrong way
            rows.append(row(f"t{n}", demand=90 - n * 10, timing=10 + n * 10, hit=n >= 6))
        w = ratingcheck.tune(rows, W)
        self.assertGreater(w["timing"], w["demand"])
        self.assertEqual(round(w["demand"] + w["timing"] + w["gap"], 5), 1)
        self.assertIn(w["best_share"], (0.0, 0.25, 0.5, 0.75, 1.0))
        rows2 = [{**row(f"b{n}", demand=50, hit=n >= 6), "demand_usual": 90 - n * 10, "demand_best": 10 + n * 10}
                 for n in range(9)]
        self.assertGreaterEqual(ratingcheck.tune(rows2, W)["best_share"], 0.75, "when only the best video tells, it leads")
        final = ratingcheck.with_fit(w, 0.2)
        self.assertEqual(round(sum(final.values()), 3), 1.0)
        self.assertEqual(final["fit"], 0.2)

    def test_mondays_whose_week_is_over(self):
        tz = niche_settings().tz
        now = calendar.timegm((2026, 12, 2, 12, 0, 0))
        got = [__import__("datetime").datetime.fromtimestamp(m, tz).strftime("%d %b %H:%M")
               for m in ratingcheck.mondays("2026-11", tz, now)]
        self.assertEqual(got, ["02 Nov 00:00", "09 Nov 00:00", "16 Nov 00:00", "23 Nov 00:00"],
                         "30 Nov is left out: its week isn't over on 2 Dec")


class WholeRun(Base):
    """Two months of made-up videos. Strong topics run 3x normal on two channels and go on to hit.
    Weak topics have one freak video at 9x and the rest far under normal, and go on to miss: so
    "copy last week's biggest video" picks the wrong ones, and the rating should not."""

    def setUp(self):
        super().setUp()
        self.now = calendar.timegm((2026, 12, 5, 0, 0, 0))
        self.s = niche_settings()
        seed_niche(self.conn, self.now - 60 * DAY)          # the channels' normal: 1,000 views
        tz = self.s.tz
        n = 0
        for month in ("2026-10", "2026-11"):
            for monday in ratingcheck.mondays(month, tz, self.now):
                for cid in (W1, W2, W3):                     # plenty of plain videos keep each normal at 1,000
                    for j in range(20):
                        n += 1
                        self.video(f"plain{n}", cid, 1000, monday - 4 * DAY - j * 3600, "general")
                for k in range(8):
                    key = f"dish {k}"
                    before = (3000, 3000) if k < 4 else (9000, 200, 200)
                    for j, views in enumerate(before):
                        n += 1
                        self.video(f"b{n}", (W1, W2, W1)[j], views, monday - (5 + j) * DAY, key)
                    n += 1                                   # the week after, on the third channel
                    self.video(f"a{n}", W3, 2500 if k < 4 else 600, monday + 2 * DAY, key)
        self.conn.commit()
        self.home = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(self.home))

    def video(self, vid, cid, views, when, topic):
        seed_video(self.conn, vid, cid, views=views, age_days=(self.now - when) / DAY, topic=topic, now=self.now)

    def run_it(self):
        return ratingcheck.run(self.s, self.conn, "2026-11", "2026-10", self.home, now=self.now, ask_news=False)

    def test_counts_verdict_and_report(self):
        got = self.run_it()
        self.assertEqual((got["rated"], got["tested"], got["not_tested"]), (32, 32, 0))
        self.assertEqual((got["top"], got["bottom"], got["all"], got["copy"]), (100.0, 0.0, 50.0, 0.0))
        self.assertEqual(got["verdict"], "too_few", "32 topics is under the 60 the pass mark asks for")
        self.assertIsNone(db.get_meta(self.conn, "rating_weights"), "no pass, no new weights")
        self.assertIn("UNTESTED", ideas.check_line(self.conn))
        self.assertIn("32 tested, 60 needed", ideas.check_line(self.conn))
        text = Path(got["report"]).read_text()
        self.assertTrue(got["report"].endswith("rating-check-2026-11.md"))
        for part in ("TOO FEW TOPICS TO SAY", "**Tested: 32**", "At least **60 topics**", "**15 points**",
                     "Views are today's, not that day's", "Fit is not tested", "| Riya Cooks | 32 |"):
            self.assertIn(part, text)

    def test_with_enough_topics_it_passes_and_the_weights_are_kept(self):
        old = ratingcheck.PASS["min_topics"]
        ratingcheck.PASS["min_topics"] = 30
        self.addCleanup(lambda: ratingcheck.PASS.__setitem__("min_topics", old))
        got = self.run_it()
        self.assertEqual(got["verdict"], "pass")
        self.assertEqual(db.get_meta(self.conn, "rating_weights"), got["weights"])
        self.assertEqual(db.get_meta(self.conn, "rating_best_share"), got["best_share"])
        self.assertEqual(got["version"], ideas.RATING_VERSION)
        self.assertEqual(got["weights"]["fit"], 0.2)
        self.assertIn("passed the check on 2026-11 (32 topics tested", ideas.check_line(self.conn))
        self.assertIn("PASSED", Path(got["report"]).read_text())

    def test_a_failed_check_takes_tuned_weights_away_again(self):
        db.set_meta(self.conn, "rating_weights", {"demand": 1, "timing": 0, "gap": 0, "fit": 0})
        self.run_it()
        self.assertIsNone(db.get_meta(self.conn, "rating_weights"))

    def test_the_week_after_never_leaks_into_the_rating(self):
        monday = ratingcheck.mondays("2026-11", self.s.tz, self.now)[0]
        own = self.s.channels("own")[0]
        before, _ = ratingcheck.week_rows(self.s, self.conn, own, monday, self.now, False, 0)
        self.video("late", W1, 900000, monday + 1 * DAY, "dish 7")
        after, _ = ratingcheck.week_rows(self.s, self.conn, own, monday, self.now, False, 0)
        pick = lambda rows: {r["topic"]: r["parts"] for r in rows}      # noqa: E731
        self.assertEqual(pick(before), pick(after), "a video after the Monday changes the outcome, never the rating")
        self.assertEqual({r["topic"]: r["videos_after"] for r in after}["dish 7"],
                         {r["topic"]: r["videos_after"] for r in before}["dish 7"] + 1)

    def test_the_owners_marks_are_shown_next_to_the_rating(self):
        (self.home / "trial-marks.tsv").write_text("# id\tmark\tchannel\ttopic\nX1\tGood\triyacooks\tDish 1\n"
                                                    "X2\tBad\triyacooks\tNo Such Dish\nX3\tGood\tnochannel\tDish 1\n")
        marks = ratingcheck.trial_marks(self.s, self.conn, self.home / "trial-marks.tsv",
                                        ratingcheck.mondays("2026-11", self.s.tz, self.now)[-1])
        self.assertEqual([(m["id"], m["rating"] is None) for m in marks], [("X1", False), ("X2", True)])
        self.assertIn("| X2 | Bad | No Such Dish | not in the data |", ratingcheck.report_text(self.s, {
            **self.run_it(), }, marks))
