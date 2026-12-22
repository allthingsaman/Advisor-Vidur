"""Experiments (his words, 12 Dec 2026: "parallelly when we post our memes, we do experiment with our improvisation and
post them too. For improvisation memes, I want you to specifically alert me or notified me on Vidur Telegram bot so I
could review those experiments … develop a logic in which you see what's trending, what's working out there and do
your experiment"): one meme a day per page in a new style learned from memes working out there, its own time, the
alert with three buttons when it posts, his rating kept and read back. All against a pretend internet and AI."""
from __future__ import annotations

import datetime as dt
import json

from vidur import buttons, chatctl, db, settings as S
from vidur.publish import drafts, experiments, igpost, memes

from .helpers import pool as make_pool
from . import test_memes as base
from .test_social import IST

AT = int(dt.datetime(2027, 1, 14, 19, 0, tzinfo=IST).timestamp())      # the first page's experiment
EARLY = AT - 28 * 60                                                    # 18:32: its preview time has come
OUT_THERE = [   # memes that beat their page's usual this week (the meme bank)
    ("k1", "@funnypage", 85.0, {"words": "Food fest core: 3 stalls, 2 hours of queue, 1 plate", "format": "top",
                                "picture": "a long queue at a food stall", "joke": "the queue is the whole fest"}),
    ("k2", "@desimemes", 40.0, {"words": "Food fest core: paying 400 for a 40 rupee samosa", "format": "top",
                                "picture": "a man staring at a bill", "joke": "fest prices are a scam we love"}),
    ("k3", "@otherpage", 12.0, {"words": "Nobody: / Me at a buffet:", "format": "two",
                                "picture": "a man with five plates", "joke": "greed at buffets"}),
    ("k4", "@otherpage", 9.0, {"words": "Mom: we have food at home", "format": "screenshot",
                               "picture": "a chat", "joke": "mom's line"}),
]
STYLE = {"style": "X core", "recipe": "Name a place or a thing, add 'core', then three short true-to-life details "
                                      "that everyone there has lived, the last one the funniest.",
         "form": "band", "example": "Food fest core: queue, queue, one samosa [a crowd]", "learned_from": [1, 2],
         "why": "Two 'core' memes beat their pages' usual likes by 40 to 85 times this week.",
         "differs": "Our memes are one setup and a famous line; this is a list that builds to the laugh."}


class Experiments(base.Memes):
    def setUp(self):
        super().setUp()
        self.s.data["instagram"]["memes"]["experiments"] = {"on": True, "per_day": 1, "time": "19:00"}
        for key, page, ratio, x in OUT_THERE:
            reading = {"meme": True, "niche": "films", "clear": 8, "off": False, "language": "english", **x}
            self.conn.execute("INSERT INTO meme_bank (key, source, page, posted_at, seen_at, likes, ratio, state, "
                              "reading) VALUES (?, 'instagram', ?, ?, ?, 5000, ?, 'read', ?)",
                              (key, page, base.RUN - 86400, base.RUN - 86400, ratio, json.dumps(reading)))
        self.conn.commit()
        self.design_answers = [dict(STYLE)]
        self.design_prompts: list[str] = []
        self.design_systems: list[str] = []

    def ai(self, system, prompt):
        if "You run the experiments of" in system:
            self.design_systems.append(system)
            self.design_prompts.append(prompt)
            return self.design_answers.pop(0) if self.design_answers else dict(STYLE)
        return super().ai(system, prompt)

    def run_at(self, now):
        return memes.run(self.s, self.conn, self.home, make_pool(self.conn), now=now, put=self.put)

    def made_one(self):
        self.assertEqual(self.run_at(EARLY), [])
        return self.conn.execute("SELECT * FROM experiments").fetchone()

    def test_the_designer_knows_the_pages_checks(self):
        # VD-001 (22 Dec 2026): a style of made-up counts could never pass memes.problems; the prompt names its limits
        from vidur.publish import memes as m
        text = experiments.DESIGN_SYSTEM
        self.assertIn(f"a top line of at most {m.SETUP_MAX[0]} words", text)
        self.assertIn(f"a bottom line of at most {m.PUNCH_MAX[0]} words", text)
        self.assertIn(f"no number above {m.SMALL_NUMBERS} ", text)
        self.assertIn("never a template id", text)
        self.assertIn("a template from the list above (its exact id)", experiments.EXPERIMENT_EXTRA)

    def test_a_cut_off_designer_says_so(self):
        # VD-001, 22 Dec 2026: every experiment from 12 to 22 Dec failed with "no answer"; the designer now has more
        # room (DESIGN_OUT), and when it still runs out the line says so.
        plain = self.gemini

        def gemini(call):
            body = json.loads(call["body"])
            system = "".join(p.get("text", "") for p in (body.get("systemInstruction") or {}).get("parts") or [])
            if "You run the experiments of" not in system:
                return plain(call)
            self.assertEqual(body["generationConfig"]["maxOutputTokens"], experiments.DESIGN_OUT)
            return base.net.Response(200, json.dumps({"candidates": [{
                "content": {"parts": [{"text": '{"style": "X core", "reci'}]}, "finishReason": "MAX_TOKENS"}]}).encode())
        self.net.on("generativelanguage.googleapis.com", gemini)
        with self.assertRaises(experiments.NoExperiment) as e:
            experiments.design(self.s, self.conn, self.home, make_pool(self.conn), "riyacooks", EARLY)
        self.assertIn("no answer: No AI model answered.", str(e.exception))
        self.assertIn(f"cut off, it needed more room than {experiments.DESIGN_OUT} tokens", str(e.exception))

    # --- when --------------------------------------------------------------------------------------------------

    def test_busy_models_move_the_experiment_half_an_hour_once(self):
        busy = base.memewriter.NoMemes("no AI wrote memes", base.Memes.BUSY_SAID)
        with base.mock.patch("vidur.publish.memes.memewriter.write", side_effect=busy):
            self.assertEqual(self.run_at(EARLY), [], "no word to him yet: it tries again")
            self.assertEqual(experiments.due(self.s, self.conn, EARLY + 600), [])
            self.assertEqual(experiments.due(self.s, self.conn, AT + 2), [("riyacooks", AT + memes.LATER)])
            out = self.run_at(AT + 2)
        self.assertEqual(len(out), 1)
        self.assertIn("no experiment on", out[0])
        self.assertIn("busy", out[0])
        self.assertEqual(experiments.due(self.s, self.conn, AT + 602), [], "one retry only")

    def test_a_retried_experiment_is_made_at_its_new_time(self):
        busy = base.memewriter.NoMemes("no AI wrote memes", base.Memes.BUSY_SAID)
        with base.mock.patch("vidur.publish.memes.memewriter.write", side_effect=busy):
            self.run_at(EARLY)
        self.assertEqual(self.run_at(AT + 2), [])
        e = self.conn.execute("SELECT * FROM experiments").fetchone()
        self.assertEqual(e["slot_at"], AT + memes.LATER)

    def test_the_experiment_has_its_own_time_beside_the_usual_memes(self):
        self.assertEqual(experiments.time_of(self.s, "riyacooks"), "19:00")
        self.s.data["instagram"]["posts"]["accounts"]["second"] = {"times": ["11:00"], "topic": "Gaming news."}
        self.assertEqual(experiments.time_of(self.s, "second"), "19:30", "the next page 30 minutes later")
        del self.s.data["instagram"]["posts"]["accounts"]["second"]
        self.assertEqual(experiments.due(self.s, self.conn, EARLY), [("riyacooks", AT)])
        self.assertEqual(experiments.due(self.s, self.conn, base.RUN), [], "not at a usual meme's time")
        self.assertEqual(memes.due(self.s, self.conn, base.RUN), [("riyacooks", memes.slots(self.s, self.conn,
                                                                                       "riyacooks", base.DAY)[0])],
                         "the usual memes stay as they are")
        self.s.data["instagram"]["memes"]["experiments"]["per_day"] = 0
        self.assertEqual(experiments.due(self.s, self.conn, EARLY), [], "0 a day: off")
        self.s.data["instagram"]["memes"]["experiments"] = {"on": False}
        self.assertEqual(experiments.due(self.s, self.conn, EARLY), [], "switched off")
        self.s.data["instagram"]["memes"]["experiments"] = {"on": True, "per_day": 1, "time": "19:00"}
        self.s.data["instagram"]["memes"]["on"] = False
        self.assertEqual(experiments.due(self.s, self.conn, EARLY), [], "no memes, no experiments")

    # --- the style ---------------------------------------------------------------------------------------------

    def test_the_style_is_learned_from_memes_working_out_there_and_every_meme_is_written_in_it(self):
        e = self.made_one()
        self.assertEqual((e["style"], e["account"], e["slot_at"], e["state"]), ("X core", "riyacooks", AT, "made"))
        prompt = self.design_prompts[0]
        self.assertIn("W1. [@funnypage, 85x its usual likes, format top, films] Words: \"Food fest core", prompt)
        self.assertIn("THE PAGE'S OWN MEMES", prompt)
        self.assertIn("EXPERIMENTS SO FAR (with his rating):\n(none yet: this is the first)", prompt)
        self.assertIn("Thursday 14 January 2027", prompt, "the designer knows the date")
        self.assertIn("never a topic", self.design_systems[0])
        self.assertIn("Never a style he DROPPED", self.design_systems[0])
        writer = self.meme_systems[-1]
        self.assertIn("TODAY'S MEMES ARE AN EXPERIMENT IN A NEW STYLE", writer)
        self.assertIn("X core. How to write it: Name a place", writer)
        self.assertIn("- [@funnypage, 85x its usual] \"Food fest core: 3 stalls", writer,
                      "the writer sees the memes the style came from")
        learned = json.loads(e["learned"])
        self.assertEqual([x["key"] for x in learned["learned"]], ["k1", "k2"])
        row = self.conn.execute("SELECT * FROM ig_posts WHERE draft_id = ?", (e["draft_id"],)).fetchone()
        self.assertEqual((row["slot_at"], row["kind"]), (AT, "meme"))
        self.assertEqual(json.loads(row["made"])["experiment"]["style"], "X core")
        d = drafts.get(self.conn, e["draft_id"])
        self.assertEqual((d["state"], d["scheduled_at"]), ("scheduled", AT), "it posts at its time, like any meme")
        card = igpost.preview_card(self.s, self.conn, self.home, e["draft_id"])
        self.assertTrue(card.text.startswith('🧪 EXPERIMENT #1: a new style, "X core". Two \'core\' memes'))
        self.assertIn("sendPhoto", [m for m, _ in self.tg], "its preview card went to his chat")
        self.assertEqual(experiments.due(self.s, self.conn, EARLY + 600), [], "made once")

    def test_a_dropped_style_never_comes_back_and_a_tried_one_rests(self):
        items = experiments.out_there(self.conn, "riyacooks", "films", base.RUN)
        self.assertEqual([i["key"] for i in items[:2]], ["k1", "k2"], "the best ratio first")
        dropped = [{"style": "X core", "rating": "drop", "slot_at": base.RUN - 30 * 86400}]
        self.assertEqual(experiments.faults(STYLE, items, dropped, base.RUN), ['he dropped "X core"'])
        self.assertTrue(experiments.faults({**STYLE, "style": "The X Core style"}, items, dropped, base.RUN),
                        "the same style by another name")
        lately = [{"style": "X core", "rating": "okay", "slot_at": base.RUN - 3 * 86400}]
        self.assertTrue(experiments.faults(STYLE, items, lately, base.RUN), "tried 3 days ago: it rests")
        self.assertEqual(experiments.faults(STYLE, items, [{**lately[0], "slot_at": base.RUN - 11 * 86400}], base.RUN), [])
        self.assertEqual(experiments.faults(STYLE, items, [{**lately[0], "rating": "keep"}], base.RUN), [],
                         "a kept style may come back")
        self.assertIn("it must name the memes out there it learned from (their W numbers)",
                      experiments.faults({**STYLE, "learned_from": []}, items, [], base.RUN))
        self.assertIn("it must name the memes out there it learned from (their W numbers)",
                      experiments.faults({**STYLE, "learned_from": [9]}, items, [], base.RUN), "no such meme")
        self.assertEqual(experiments.faults({**STYLE, "learned_from": ["W2"]}, items, [], base.RUN), [])
        self.assertEqual(experiments.faults(None, items, [], base.RUN), ["no answer"])

    def test_a_style_dropped_on_any_page_however_long_ago_never_comes_back(self):
        for n in range(150):                 # many experiments since, on this page
            self.conn.execute("INSERT INTO experiments (account, slot_at, style, recipe, state, made_at) VALUES "
                              "('riyacooks', ?, ?, 'r', 'posted', ?)", (base.RUN - n * 3600, f"style {n}", base.RUN))
        self.conn.execute("INSERT INTO experiments (account, slot_at, style, recipe, state, made_at, rating) VALUES "
                          "('otherpage', ?, 'X core', 'r', 'posted', ?, 'drop')", (base.RUN - 400 * 86400, base.RUN))
        self.conn.commit()
        history = experiments.history_for(self.conn, "riyacooks")
        items = experiments.out_there(self.conn, "riyacooks", "films", base.RUN)
        self.assertIn('he dropped "X core"', experiments.faults(STYLE, items, history, base.RUN))
        self.assertTrue(experiments._same("The meme style", "the meme style"), "a name of only common words")
        self.assertFalse(experiments._same("The meme style", "X core"))

    def test_the_memes_it_learned_from_are_read_in_any_shape(self):
        items = experiments.out_there(self.conn, "riyacooks", "films", base.RUN)
        for got, keys in (([1, 2], ["k1", "k2"]), (["W1", "W2"], ["k1", "k2"]), ("W2, W1", ["k2", "k1"]),
                          ("W3", ["k3"]), (2.0, ["k2"]), ([1, "1", 9], ["k1"]), (None, []), ("", [])):
            self.assertEqual([x["key"] for x in experiments._learned({"learned_from": got}, items)], keys, got)

    def test_an_alert_telegram_did_not_take_is_sent_on_the_next_run(self):
        e = self.made_one()
        self.refuse = True
        real = self.telegram

        def down(call):
            if call["url"].endswith("/sendMessage") and self.refuse:
                return base.net.Response(502, b'{"ok": false, "description": "Bad Gateway"}')
            return real(call)
        self.net.on("api.telegram.org", down)
        drafts.publish_due(self.s, self.conn, self.home, now=AT + 60)
        row = self.conn.execute("SELECT state, message_id FROM experiments").fetchone()
        self.assertEqual(tuple(row), ("posted", None), "posted, but the alert did not go")
        self.refuse = False
        self.tg.clear()
        self.run_at(AT + 600)
        self.assertTrue(any("Experiment #1 is live" in b.get("text", "") for m, b in self.tg if m == "sendMessage"))
        self.assertIsNotNone(self.conn.execute("SELECT message_id FROM experiments").fetchone()[0])
        self.tg.clear()
        self.run_at(AT + 1200)
        self.assertFalse(any("Experiment #1" in b.get("text", "") for m, b in self.tg if m == "sendMessage"),
                         "one alert")

    def test_an_error_in_the_experiment_never_stops_the_rest(self):
        with base.mock.patch("vidur.publish.experiments.design", side_effect=RuntimeError("boom")):
            self.assertEqual(self.run_at(EARLY), [])
            said = self.run_at(EARLY + 600)
        self.assertIn("no experiment on", said[0])
        self.assertIn("RuntimeError: boom", said[0])
        with base.mock.patch("vidur.publish.experiments.due", side_effect=ValueError("bad time")):
            self.assertEqual(self.run_at(base.RUN), [])
        self.assertIsNotNone(self.conn.execute("SELECT 1 FROM ig_posts WHERE slot_at = ?",
                                               (memes.slots(self.s, self.conn, "riyacooks", base.DAY)[0],)).fetchone(),
                             "the usual meme was made all the same")

    def test_a_style_that_cant_be_used_is_asked_again_once(self):
        self.conn.execute("INSERT INTO experiments (account, slot_at, style, recipe, state, made_at, rating) VALUES "
                          "('riyacooks', ?, 'X core', 'r', 'posted', ?, 'drop')", (base.RUN - 20 * 86400, base.RUN - 20 * 86400))
        self.conn.commit()
        self.design_answers = [dict(STYLE), {**STYLE, "style": "Nobody / Me", "learned_from": [3]}]
        e = self.conn.execute("SELECT * FROM experiments WHERE id = 1").fetchone()
        self.assertEqual(e["rating"], "drop")
        self.run_at(EARLY)
        self.assertIn('YOUR LAST ANSWER COULD NOT BE USED: he dropped "X core"', self.design_prompts[1])
        self.assertIn("he DROPPED it", self.design_prompts[0], "the designer sees his ratings")
        new = self.conn.execute("SELECT style FROM experiments WHERE id = 2").fetchone()
        self.assertEqual(new["style"], "Nobody / Me")

    def test_no_style_means_no_experiment_and_he_hears_it_once(self):
        self.conn.execute("DELETE FROM meme_bank")
        self.conn.commit()
        self.assertEqual(self.run_at(EARLY), [])
        said = self.run_at(EARLY + 600)
        self.assertEqual(len(said), 1, "the second try is the last: he hears it then")
        self.assertIn("no experiment on", said[0])
        self.assertIn("too few memes working out there", said[0])
        self.assertEqual(self.run_at(EARLY + 900), [], "given up for the day")
        self.conn.execute("DELETE FROM meta WHERE key = 'experiments_tried'")
        self.assertEqual(len(self.run_at(AT - 15 * 60)), 1, "a first try with no run after it is the last too")
        self.assertIsNone(self.conn.execute("SELECT 1 FROM ig_posts").fetchone())

    # --- his alert and his rating ----------------------------------------------------------------------------------

    def test_when_it_posts_he_gets_an_alert_with_three_buttons_and_his_rating_is_kept(self):
        e = self.made_one()
        self.tg.clear()
        drafts.publish_due(self.s, self.conn, self.home, now=AT + 60)
        self.assertEqual(drafts.get(self.conn, e["draft_id"])["state"], "posted")
        alert = next(b for m, b in self.tg if m == "sendMessage" and "Experiment #1" in b.get("text", ""))
        self.assertIn('🧪 Experiment #1 is live on', alert["text"])
        self.assertIn('"X core"', alert["text"])
        self.assertIn("What I tried: Name a place", alert["text"])
        self.assertIn("learned from @desimemes, @funnypage", alert["text"])
        self.assertIn("How it differs from our usual memes: Our memes are one setup", alert["text"])
        self.assertIn("See it: https://www.instagram.com/p/abc/", alert["text"])
        self.assertEqual([[b["callback_data"] for b in row] for row in alert["reply_markup"]["inline_keyboard"]],
                         [["vd:xr:1:1", "vd:xr:1:2", "vd:xr:1:3"]])
        got = self.conn.execute("SELECT state, posted_at FROM experiments").fetchone()
        self.assertEqual(tuple(got), ("posted", AT + 60))
        self.assertEqual(experiments.alert(self.s, self.conn, self.home, drafts.get(self.conn, e["draft_id"]), ""),
                         False, "one alert")

        r = buttons.tap(self.s, self.conn, self.home, "vd:xr:1:1", now=AT + 3600)
        self.assertEqual(r.row, [("🔥 Kept · #1", buttons.OK)])
        self.assertIn('Kept: "X core" joins the usual memes\' styles.', r.toast)
        self.assertEqual(self.conn.execute("SELECT rating FROM experiments").fetchone()[0], "keep")
        self.assertIn("X core", experiments.kept_text(self.conn, "riyacooks"))

        self.meme_systems.clear()                         # the next usual meme may use the kept style
        mat = memes.material(self.s, self.conn, self.home, "riyacooks", igpost.accounts_set(self.s)["riyacooks"],
                             base.RUN + 86400)
        memes.think(self.s, self.conn, self.home, make_pool(self.conn), "riyacooks", mat, base.RUN + 86400)
        self.assertIn("STYLES HE KEPT FROM EARLIER EXPERIMENTS", self.meme_systems[0])
        self.assertIn("- X core: Name a place", self.meme_systems[0])
        self.assertNotIn("TODAY'S MEMES ARE AN EXPERIMENT", self.meme_systems[0])

        r = buttons.tap(self.s, self.conn, self.home, "vd:xr:1:3", now=AT + 7200)
        self.assertEqual(r.row, [("👎 Dropped · #1", buttons.OK)], "he may change his mind")
        self.assertEqual(experiments.kept_text(self.conn, "riyacooks"), "")
        self.assertTrue(buttons.tap(self.s, self.conn, self.home, "vd:xr:9:1").alert, "no such experiment")

    def test_a_usual_meme_brings_no_alert(self):
        self.run_at(base.RUN)
        self.tg.clear()
        drafts.publish_due(self.s, self.conn, self.home, now=base.RUN + 3600)
        self.assertFalse(any("Experiment" in b.get("text", "") for m, b in self.tg if m == "sendMessage"))
        self.assertEqual(experiments.card_line(self.conn, 1), "")

    def test_the_sunday_review_and_the_read_command_show_each_experiment(self):
        e = self.made_one()
        drafts.publish_due(self.s, self.conn, self.home, now=AT + 60)
        buttons.tap(self.s, self.conn, self.home, "vd:xr:1:2", now=AT + 3600)
        lines = experiments.week_lines(self.s, self.conn, "riyacooks", AT + 86400)
        self.assertEqual(lines, ['   🧪 #1 "X core": 😐 Okay; its numbers come once Instagram has them'])
        self.conn.execute("INSERT INTO ig_media (id, account, kind, posted_at, reach, likes, shares, saved) VALUES "
                          "('M1', 'riyacooks', 'IMAGE', ?, 2400, 300, 41, 12)", (AT,))
        self.conn.commit()
        self.assertIn("reached 2,400, 41 sends, 12 saves, 300 likes",
                      experiments.week_lines(self.s, self.conn, "riyacooks", AT + 86400)[0])
        self.assertIn('🧪 #1 "X core"', "\n".join(igpost.review_lines(self.s, self.conn, AT + 86400)))
        listing = memes.command(self.s, self.conn, self.home, make_pool(self.conn), "experiments", now=AT + 86400)
        self.assertIn("Experiments: on, 1 a day per page at 19:00", listing)
        self.assertIn(f'#1 14 Jan 19:00', listing)
        self.assertIn(f'"X core" · posted · 😐 Okay · reached 2,400', listing)
        self.assertIn(f"post #{e['draft_id']}", listing)
        self.assertIn('he found it okay; reached 2,400',
                      experiments.history_text(self.conn, "riyacooks", self.s.tz), "the designer sees the numbers")

    # --- settings and the chat -------------------------------------------------------------------------------------

    def test_the_settings_are_checked_and_open_to_his_chat(self):
        good = {"instagram": {"memes": {"experiments": {"on": True, "per_day": 2, "time": "18:30"}}}}
        self.assertFalse([p for p in S.check(good) if "experiments" in p])
        for bad in ({"per_day": 5}, {"on": "yes"}, {"time": "7pm"}, "on"):
            self.assertTrue([p for p in S.check({"instagram": {"memes": {"experiments": bad}}})
                             if "experiments" in p], bad)
        for name in ("instagram.memes.experiments.on", "instagram.memes.experiments.per_day",
                     "instagram.memes.experiments.time"):
            self.assertTrue(any(chatctl._match(p, name) for p, _ in chatctl.ALLOWED), name)
        self.assertEqual(S.DEFAULTS["instagram"]["memes"]["experiments"], {"on": True, "per_day": 1, "time": "19:00"})
        self.assertIsNone(db.get_meta(self.conn, "experiments_tried"))


for _name in dir(base.Memes):         # only this file's tests run here: the meme tests run in their own file
    if _name.startswith("test_") and _name not in Experiments.__dict__:
        setattr(Experiments, _name, None)
