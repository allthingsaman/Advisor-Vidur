"""Ideas with ratings: the four parts, no peeking past the moment asked about, the 3:1 list, and the wording."""
import datetime as dt
import json

from vidur import channels, db, ideas, label

from .helpers import DAY, NOW, OWN, W1, W2, W3, Base, fake_groq, niche_settings, pool, rss, seed_niche, seed_video


def topic(conn, key, views, ages, cids=(W1, W2, W3), kind="long", angle="guide", now=NOW):
    """One video per (views, age) on a topic, spread over the watched channels."""
    for n, (v, age) in enumerate(zip(views, ages)):
        cid = cids[n % len(cids)]
        seed_video(conn, f"{key.replace(' ', '')}-{kind}-{n}-{age}", cid, views=v, age_days=age, kind=kind,
                   title=f"{key.title()} video {n}", topic=key, angle=angle, now=now)
    conn.commit()


class Parts(Base):
    def test_points_rise_with_times_normal(self):
        self.assertEqual([round(ideas.as_points(x)) for x in (0.5, 1, 1.5, 2, 3, 10)], [12, 45, 64, 78, 97, 100])

    def test_news_is_measured_against_the_topics_own_usual_level(self):
        self.assertIsNone(ideas.news_level(None, None))
        self.assertIsNone(ideas.news_level(2, 0), "under three outlets is too few to call it news")
        self.assertEqual(ideas.news_level(60, 210), 1.0, "a famous name: 60 outlets in two days is its usual")
        self.assertEqual(ideas.news_level(12, 0), 12.0, "nothing before, twelve now")
        self.assertEqual(ideas.news_level(20, 14), 5.0)

    def test_timing(self):
        t = lambda *a: ideas.timing(*a, False, False)        # noqa: E731
        self.assertEqual(t(None, None, None), 40, "news not asked: a little under neutral")
        self.assertEqual((t(0, 0, None), t(2, 50, None)), (30, 40))
        self.assertEqual([t(n, 35, None) for n in (5, 10, 15, 30, 50)], [35, 50, 65, 80, 92],
                         "against a usual of 10 outlets in two days: half, the same, 1.5x, 3x, 5x")
        self.assertEqual(t(0, 0, 3), 89, "a release 3 days away outranks quiet news")
        self.assertEqual(t(0, 0, 15), 65, "the run-up to a release counts from three weeks out")
        self.assertEqual(t(0, 0, 30), 30, "a far date adds nothing")
        self.assertEqual(ideas.timing(0, 0, None, True, True), 80, "an episode this week, and coverage rising")

    def test_gap(self):
        self.assertEqual(ideas.gap({"covered_7d": 0, "active": 12}), 100, "nobody covered it this week")
        self.assertEqual(round(ideas.gap({"covered_7d": 1, "active": 3}), 1), 33.3)
        self.assertEqual(ideas.gap({"covered_7d": 6, "active": 12}), 0, "half of the active channels already did")

    def test_weights_join_the_parts(self):
        parts = {"demand": 80, "timing": 60, "gap": 100, "fit": 50}
        w = {"demand": 0.4, "timing": 0.25, "gap": 0.15, "fit": 0.2}
        self.assertEqual(ideas.combine(parts, w), 72)
        self.assertEqual(ideas.combine(parts, w, with_fit=False), 78, "without Fit the other three share the whole")


class Rating(Base):
    def setUp(self):
        super().setUp()
        seed_niche(self.conn)
        self.s = niche_settings()
        self.own = self.s.channels("own")[0]
        topic(self.conn, "paneer tikka", (3000, 2500, 2000), (5, 6, 8))            # three channels, 2.5x normal
        topic(self.conn, "dal", (400,), (5,))                                        # one channel, a flop
        topic(self.conn, "momos", (9000,), (1,), cids=(W2,))                         # too new to score

    def rate(self, as_of=NOW, **kw):
        topics, problems = ideas.rate(self.s, self.conn, self.own, as_of, ask_news=False, **kw)
        return {t["topic"]: t for t in topics}, problems

    def test_demand_and_gap_come_from_the_watched_channels(self):
        got, _ = self.rate()
        p, d, m = got["paneer tikka"], got["dal"], got["momos"]
        self.assertEqual((p["median"], p["channels"], p["hits"]), (2.5, 3, 3))
        self.assertEqual((p["demand_usual"], p["best"], p["demand_best"]), (98.6, 3.0, 97.3),
                         "the usual video 2.5x on three channels; the best of the week 3x")
        self.assertEqual(p["parts"]["demand"], 98.0, "the two, half and half")
        self.assertLess(d["parts"]["demand"], 45)
        self.assertEqual((p["covered_7d"], p["active"], p["parts"]["gap"]), (2, 2, 0),
                         "both channels that posted this week covered it; the third one's video is 8 days old")
        self.assertEqual(d["parts"]["gap"], 0, "1 of 2 active channels is already half of them")
        self.assertEqual((m["scores"], m["demand_usual"]), ([], 40.0), "a 1-day-old video has no settled score yet")
        self.assertEqual((m["best"], m["best_video"]["score"]), (9.0, None),
                         "but it already has 9x the channel's usual, and can only go up: that is the best-video signal")
        self.assertIn("best video of the week: 9.0x in 24 hours and still climbing on Desi Rasoi (a channel you chose)",
                      ideas.why_line(m))
        self.assertEqual(m["parts"]["demand"], 70.0)
        self.assertGreater(p["rating"], d["rating"])
        self.assertEqual(list(got)[0], "paneer tikka", "best first")

    def test_a_fresh_video_counts_in_the_past_only_when_its_views_that_day_were_kept(self):
        then = NOW - 6 * DAY                 # paneer's 8-day-old video was 2 days old then: still climbing
        self.assertIsNone(self.rate(then)[0]["paneer tikka"]["best"], "no reading from that day: it is left out")
        self.conn.execute("INSERT OR REPLACE INTO video_views VALUES ('paneertikka-long-2-8', ?, 1500)", (then - 3600,))
        t = self.rate(then)[0]["paneer tikka"]
        self.assertEqual((t["best"], t["best_video"]["views"]), (1.5, 1500), "with a reading from then, it counts as it stood")
        self.assertEqual(ideas.views_at(self.conn, "x", 500, NOW, NOW + 5), (500, True))
        self.assertEqual(ideas.views_at(self.conn, "x", 500, NOW, NOW - 5), (500, False))

    def test_the_best_videos_share_is_a_setting_the_check_can_tune(self):
        t = self.rate()[0]["momos"]
        self.assertEqual((ideas.demand(t, 0), ideas.demand(t, 1)), (40.0, 100.0))
        from vidur import db
        self.assertEqual(ideas.best_share(self.s, self.conn), 0.5)
        db.set_meta(self.conn, "rating_best_share", 0.75)
        self.assertEqual(ideas.best_share(self.s, self.conn), 0.75)

    def test_nothing_after_the_moment_asked_about_is_used(self):
        before, _ = self.rate(NOW - 4 * DAY)
        self.assertNotIn("momos", before)
        self.assertEqual(before["paneer tikka"]["scores"], [2.0], "only the video that had settled by then")
        topic(self.conn, "paneer tikka", (90000,), (0.5,), cids=(W1,))
        again, _ = self.rate(NOW - 4 * DAY)
        self.assertEqual(again["paneer tikka"]["parts"], before["paneer tikka"]["parts"])

    def test_fit_reads_the_owners_own_videos_and_says_when_it_is_shaky(self):
        got, _ = self.rate()
        f = got["paneer tikka"]["fit"]
        self.assertEqual((f["points"], f["used"], f["confidence"]), (50.0, 50.0, "low"))
        self.assertIn("no video like it", f["why"])
        for n in range(3):
            seed_video(self.conn, f"mine{n}", OWN, views=2000, age_days=10 + n, topic="paneer tikka")
        f = self.rate()[0]["paneer tikka"]["fit"]
        self.assertEqual((f["n"], f["confidence"], f["points"]), (3, "normal", 78.0))
        self.assertEqual(f["used"], 78.0)
        self.assertIn("your 3 video(s) on this topic got 2.0x your normal", f["why"])
        seed_video(self.conn, "mine-guide", OWN, views=1500, age_days=12, topic="roti", angle="guide")
        d = self.rate()[0]["dal"]
        self.assertIn("of the kind 'guide'", d["fit"]["why"], "no video on the topic: the same kind is the next best")
        self.assertFalse(d["core"], "the same kind of video does not make a one-channel topic core")
        self.assertTrue(self.rate()[0]["paneer tikka"]["core"])

    def test_low_confidence_from_the_settings_pulls_fit_halfway_and_says_why(self):
        for n in range(3):
            seed_video(self.conn, f"mine{n}", OWN, views=2000, age_days=10 + n, topic="paneer tikka")
        self.s = niche_settings(fit={"confidence": "low", "why": "its views are on Instagram"})
        self.own = self.s.channels("own")[0]
        t = self.rate()[0]["paneer tikka"]
        self.assertEqual((t["fit"]["points"], t["fit"]["used"], t["fit"]["confidence"]), (78.0, 64.0, "low"))
        self.assertEqual(t["parts"]["fit"], 64.0)
        self.assertIn("low confidence: its views are on Instagram", t["fit"]["why"])

    def test_ignored_videos_never_count_towards_fit(self):
        for n in range(3):
            seed_video(self.conn, f"mine{n}", OWN, views=50000, age_days=900 + n, topic="paneer tikka")
        self.s = niche_settings(ignore={"before": "2026-01-01"})
        self.own = self.s.channels("own")[0]
        channels.tidy(self.s, self.conn)
        self.assertEqual(self.rate()[0]["paneer tikka"]["fit"]["n"], 0)

    def test_the_news_is_asked_once_per_topic_and_day(self):
        self.net.on("news.google.com/rss/search", lambda call: __import__("vidur").net.Response(200, rss(
            [("Paneer prices jump", "Mint", NOW - 3600), ("Paneer shortage", "Mint", NOW - 7200),
             ("Paneer tikka goes viral", "NDTV", NOW - 9000), ("Paneer tikka record", "ET", NOW - 9500),
             ("Paneer tikka in space", "Hindu", NOW - 9900), ("Old paneer story", "ET", NOW - 5 * DAY),
             ("Ancient paneer story", "ET", NOW - 20 * DAY)])))
        topics, problems = ideas.rate(self.s, self.conn, self.own, NOW, news_pause=0, now=NOW)
        t = {x["topic"]: x for x in topics}["paneer tikka"]
        self.assertEqual(problems, [])
        self.assertEqual((t["outlets"], t["outlets_before"], t["news_level"]), (4, 1, 4.0),
                         "four outlets in 48 hours, one in the week before; the ancient story counts nowhere")
        self.assertEqual(t["parts"]["timing"], 92)
        self.assertIn("4 news outlet(s) in the last 48 hours, 4.0x its usual level", ideas.why_line(t))
        self.assertEqual(ideas.deadline(t, NOW)[1], "the news about it is well above its usual")
        asked = len(self.net.calls)
        self.assertIn('%22Paneer+Tikka%22+after%3A2027-01-01+before%3A2027-01-11', self.net.calls[0]["url"])
        ideas.rate(self.s, self.conn, self.own, NOW, news_pause=0, now=NOW)
        self.assertEqual(len(self.net.calls), asked)

    def test_when_the_news_fails_the_rating_says_so(self):
        self.net.on("news.google.com/rss/search", status=503)
        topics, problems = ideas.rate(self.s, self.conn, self.own, NOW, news_pause=0, now=NOW)
        self.assertIn("HTTP 503", problems[0])
        self.assertEqual(topics[0]["parts"]["timing"], 40)
        self.assertIn("the news could not be asked", ideas.why_line(topics[0]))

    def test_a_topic_is_measured_against_the_channels_other_videos(self):
        # A channel that makes almost nothing but biryani: against its plain normal biryani can only look average.
        for n in range(20):
            seed_video(self.conn, f"bir{n}", W1, views=5000, age_days=4 + n, topic="biryani")
        t = self.rate()[0]["biryani"]
        self.assertEqual(t["median"], 5.0, "5,000 views against the 1,000 its other videos get")
        self.assertEqual(ideas.normal_without(self.conn, W1, "long", "biryani", NOW), 1000)
        self.assertEqual(ideas.normal_without(self.conn, W1, "long", "dal", NOW), 5000,
                         "for another topic, biryani is part of what the channel usually gets")

    def test_a_big_topic_is_split_by_kind_of_video(self):
        for n in range(6):
            seed_video(self.conn, f"f{n}", (W1, W2)[n % 2], views=4000, age_days=4 + n, topic="biryani", angle="funny")
            seed_video(self.conn, f"g{n}", (W1, W2)[n % 2], views=500, age_days=4 + n, topic="biryani", angle="guide")
        seed_video(self.conn, "one-news", W3, views=900, age_days=5, topic="biryani", angle="news")
        got, _ = self.rate()
        self.assertEqual({k for k in got if k.startswith("biryani")}, {"biryani|funny", "biryani|guide", "biryani"})
        self.assertEqual((got["biryani|funny"]["median"], got["biryani|guide"]["median"]), (4.0, 0.5))
        self.assertEqual(len(got["biryani"]["videos"]), 1, "a kind with too few videos stays under the plain topic")
        self.assertEqual((got["biryani|funny"]["name"], got["biryani|funny"]["angle"]), ("Biryani (funny)", "funny"))
        self.assertGreater(got["biryani|funny"]["rating"], got["biryani|guide"]["rating"])
        seed_video(self.conn, "mine-funny", OWN, views=3000, age_days=9, topic="biryani", angle="funny")
        self.assertIn("on this topic of the kind 'funny'", self.rate()[0]["biryani|funny"]["fit"]["why"])

    def test_a_release_date_in_the_settings_lifts_timing(self):
        topic(self.conn, "street food festival", (1500,), (5,))
        t = self.rate()[0]["street food festival"]
        self.assertEqual((t["release_days"], t["parts"]["timing"]), (5, 85.0))
        until, why = ideas.deadline(t, NOW)
        self.assertEqual(until, NOW + 4 * DAY)
        self.assertIn("5 day(s) away", why)


class TheList(Base):
    def setUp(self):
        super().setUp()
        seed_niche(self.conn)
        self.s = niche_settings()
        for n in range(8):                       # eight topics on two channels or more: core
            topic(self.conn, f"core dish {n}", (3000 - n * 200, 2500 - n * 200), (5, 6))
        for n in range(4):                       # four topics on one channel only: explore
            topic(self.conn, f"new dish {n}", (4000 - n * 300,), (5,), cids=(W3,))

    def make(self, **kw):
        return ideas.make(self.s, self.conn, pool(self.conn), NOW, ask_news=False, **kw)

    def rows(self, kind):
        return self.conn.execute("SELECT * FROM ideas WHERE kind = ? AND state != 'off' ORDER BY rating DESC",
                                 (kind,)).fetchall()

    def test_seven_shorts_four_long_three_to_one(self):
        got = self.make(use_ai=False)
        self.assertEqual((got["ideas"], got["problems"]), (11, []))
        shorts, longs = self.rows("short"), self.rows("long")
        self.assertEqual((len(shorts), len(longs)), (7, 4))
        self.assertEqual(sum(r["role"] == "explore" for r in shorts), 2)
        self.assertEqual(sum(r["role"] == "explore" for r in longs), 1)
        self.assertEqual(sorted(r["id"] for r in shorts + longs), [f"C{n}" for n in range(11, 22)],
                         "C for cooking, numbers from 11")
        self.assertIn("Core Dish 0 Guide: Shuru Kaise Karein // Core Dish 0", [r["title"] for r in shorts],
                      "without the AI: a plain working title")

    def test_numbers_are_kept_and_never_reused(self):
        self.make(use_ai=False)
        first = {(r["topic"], r["kind"]): r["id"] for r in self.conn.execute("SELECT * FROM ideas")}
        topic(self.conn, "fresh hit", (9000, 8000, 8500), (4, 5, 6))
        self.make(use_ai=False)
        now = {(r["topic"], r["kind"]): r["id"] for r in self.conn.execute("SELECT * FROM ideas")}
        for key, idea_id in first.items():
            self.assertEqual(now[key], idea_id)
        self.assertEqual(now[("fresh hit", "short")], "C23")
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM ideas WHERE state = 'off'").fetchone()[0], 2,
                         "the two ideas pushed off the list stay in the database, marked off")
        self.assertEqual(len(self.rows("short")), 7)

    def test_an_explore_idea_needs_a_signal_of_its_own(self):
        def topic_(name, core, best=None, hits=0, release=None, rating=70):
            return {"topic": name, "core": core, "best": best, "hits": hits, "release_days": release, "rating": rating}
        topics = [topic_("c1", True, rating=80), topic_("c2", True, rating=79), topic_("c3", True, rating=78),
                  topic_("weak", False, best=0.56, rating=90), topic_("strong", False, best=1.4, rating=60),
                  topic_("film", False, release=5, rating=50)]
        self.assertEqual([x["topic"] for x in ideas.pick(topics, 4)], ["c1", "c2", "c3", "strong"],
                         "one video at half its channel's usual is no signal, whatever the rating says")
        got = [x["topic"] for x in ideas.pick(topics, 6)]
        self.assertNotIn("weak", got, "not even to fill the list")
        self.assertIn("film", got, "a release coming is a signal")

    def test_the_ai_only_words_the_title(self):
        def answer(system, prompt):
            out = []
            for line in prompt.splitlines():
                if ". topic: " not in line:
                    continue
                n, rest = line.split(". topic: ", 1)
                topic_name = rest.split(" | ")[0]
                out.append({"n": int(n), "topic": topic_name,
                            "title": f"{topic_name.title()} Ki Poori Kahani Samjho // something the AI made up"})
            out[2]["topic"] = "Something Else"           # the AI drifts onto another topic for one line
            out[3]["title"] = "Ye Dekho Abhi, Miss Mat Karo! // x"     # hype: replaced by the plain title
            out[4]["title"] = "Top 5 Baatein // x"                       # a number the topic doesn't have
            out[5]["title"] = "Iski Poori Kahani Samjho // x"            # doesn't name the topic at all
            return {"titles": out}
        seed_video(self.conn, "mine-1", OWN, views=5000, age_days=20, title="Wanda Ne Illuminati Ka Safaya Kiya")
        self.conn.commit()
        asked = fake_groq(self.net, answer)
        self.make()
        self.assertEqual(len(asked), 1, "one small call for the whole channel")
        system, prompt = asked[0]["messages"][0]["content"], asked[0]["messages"][1]["content"]
        self.assertIn("Never state a fact, number, name or event that is not in the line itself", system)
        self.assertIn("His own titles (the style only; they are about other topics):\n- Wanda Ne Illuminati Ka Safaya Kiya",
                      prompt)
        self.assertNotIn("video 0", prompt, "other channels' titles are not sent along")
        rows = self.rows("short") + self.rows("long")
        kept = [r for r in rows if "Ki Poori Kahani Samjho" in r["title"]]
        self.assertEqual(len(kept), 7)
        self.assertTrue(all(r["title"].endswith(" // " + r["title"].split(" Ki Poori")[0]) for r in kept),
                        "after ' // ' always the plain topic, set by code, whatever the AI wrote there")
        self.assertEqual(sum("Guide: Shuru Kaise Karein //" in r["title"] for r in rows), 4,
                         "a drifted, a hype, a made-up-number and a no-topic title all fall back to the plain one")
        self.assertTrue(all("watched channel(s) made" in r["why"] for r in rows), "the reason is built by code")

    def test_the_list_as_text_is_honest_about_testing_and_fit(self):
        self.s = niche_settings(lean="long", fit={"confidence": "low", "why": "its views are on Instagram"})
        self.make(use_ai=False)
        text = ideas.text(self.s, self.conn, NOW)
        self.assertIn("Ratings: UNTESTED", text)
        self.assertIn("== Riya Cooks (cooking) · leans long videos ==", text)
        self.assertIn("LONG VIDEOS (4; 3 core, 1 explore)", text)
        self.assertIn("SHORTS (7; 5 core, 2 explore)", text)
        self.assertIn("Fit 50 (low confidence)", text)
        self.assertIn("low confidence: its views are on Instagram", text)
        check = {"verdict": "fail", "month": "2026-12", "tested": 80, "top": 30.0, "bottom": 28.0,
                 "version": ideas.RATING_VERSION}
        db.set_meta(self.conn, "rating_check", check)
        self.assertIn("Ratings: FAILED the check on 2026-12 (80 topics tested", ideas.text(self.s, self.conn, NOW))
        db.set_meta(self.conn, "rating_check", {**check, "version": ideas.RATING_VERSION - 1})
        self.assertIn("Ratings: UNTESTED. The way they are made was changed after the check on 2026-12 (which the old "
                      "way failed)", ideas.text(self.s, self.conn, NOW), "an old check never vouches for a changed rating")

    def test_format_advice_follows_what_worked(self):
        topic(self.conn, "core dish 0", (9000, 9500), (5, 6), kind="short")
        own = self.s.channels("own")[0]
        topics = ideas.rate(self.s, self.conn, own, NOW, ask_news=False)[0]
        t = [x for x in topics if x["topic"] == "core dish 0"][0]
        kind, why = ideas.format_advice(t, own)
        self.assertEqual(kind, "short")
        self.assertIn("Shorts on it ran 9.2x normal (2)", why)
        self.assertEqual(ideas.sureness(t), "medium")
        longs = [x["topic"] for x in ideas.pick(topics, 4, "long", own)]
        self.assertNotIn("core dish 0", longs, "its rating is the highest, but the data says Short: it leaves the long list")
        self.assertEqual(ideas.pick(topics, 7, "short", own)[0]["topic"], "core dish 0")

    def test_weights_tuned_by_the_check_are_used(self):
        self.assertEqual(ideas.weights(self.s, self.conn)["demand"], 0.4)
        db.set_meta(self.conn, "rating_weights", {"demand": 0.6, "timing": 0.1, "gap": 0.1, "fit": 0.2})
        self.assertEqual(ideas.weights(self.s, self.conn)["demand"], 0.6)

    def test_week_starts_on_monday(self):
        self.assertEqual(ideas.week_of(NOW, self.s.tz), "2027-01-04")
        self.assertEqual(json.loads(self.make(use_ai=False) and "1"), 1)
        self.assertEqual({r["week"] for r in self.conn.execute("SELECT week FROM ideas")}, {"2027-01-04"})
