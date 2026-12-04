"""Telegram buttons: where they are, what each tap does (the same as its command), the two taps a post needs, how a
card is sent (and sent the old way when that fails), and that only the owner's taps count."""
import json
import os
import shutil
import tempfile
from pathlib import Path
from unittest import mock

from vidur import buttons, cards, db, ideas, marks, net, report, week
from vidur.publish import drafts

from .helpers import NOW, Base, niche_settings, rss, seed_niche
from .test_ideas import topic

ENV = {"TELEGRAM_BOT_TOKEN": "9:FAKEFAKEFAKEFAKE", "TELEGRAM_HOME_CHANNEL": "111"}


def ok(message_id=5):
    return lambda call: net.Response(200, json.dumps({"ok": True, "result": {"message_id": message_id}}).encode())


class Tg(Base):
    """A home folder, a cooking channel with this week's ideas, and a fake Telegram that keeps what it was sent."""

    def setUp(self):
        super().setUp()
        self.enterContext(mock.patch("time.time", return_value=float(NOW)))
        self.enterContext(mock.patch("time.sleep"))
        root = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: shutil.rmtree(root))
        self.home = root / ".hermes" / "vidur"
        self.home.mkdir(parents=True)
        (self.home / "keys.env").write_text("TELEGRAM_BOT_TOKEN=9:FAKEFAKEFAKEFAKE\nTELEGRAM_HOME_CHANNEL=111\n")
        os.environ["VIDUR_KEYS_FILE"] = str(self.home / "keys.env")
        self.addCleanup(lambda: os.environ.pop("VIDUR_KEYS_FILE", None))
        self.s = niche_settings()
        self.s.data["publish"] = {"telegram_channel": "@riyacooks", "telegram_channel_name": "Riya"}
        seed_niche(self.conn)
        topic(self.conn, "paneer tikka", (3000, 2500, 300), (5, 6, 8))
        topic(self.conn, "dal makhani", (2000, 1800, 900), (4, 5, 6), kind="short")
        ideas.make(self.s, self.conn, None, NOW, use_ai=False, ask_news=False)
        self.ids = [r[0] for r in self.conn.execute("SELECT id FROM ideas ORDER BY kind, rating DESC")]
        self.idea = self.ids[0]
        self.sent = []
        self.net.on("api.telegram.org", self.telegram)

    def telegram(self, call):
        method = call["url"].rsplit("/", 1)[-1]
        body = json.loads(call["body"]) if call["headers"].get("Content-Type", "").startswith("application/json") else {}
        self.sent.append((method, body))
        return net.Response(200, json.dumps({"ok": True, "result": {"message_id": 40 + len(self.sent)}}).encode())

    def methods(self):
        return [m for m, _ in self.sent]

    def tap(self, data):
        return buttons.tap(self.s, self.conn, self.home, data, NOW)

    def every_button(self, keys):
        return [b for row in keys for b in row]


class WhereButtonsAre(Tg):
    def test_an_idea_card_has_accept_and_reject_and_one_he_took_has_none(self):
        card = buttons.idea_card(self.s, self.conn, self.idea)
        self.assertIn("THE 4 PARTS OF THE RATING", card.text)
        self.assertEqual(card.keys, [[("✅ Accept", f"vd:it:{self.idea}"), ("✖ Reject", f"vd:is:{self.idea}")]])
        marks.skip(self.conn, self.idea, via="test")
        self.assertEqual(buttons.idea_card(self.s, self.conn, self.idea).keys, [[("✅ Accept", f"vd:it:{self.idea}")]],
                         "a skipped idea can still be taken")
        marks.take(self.conn, self.idea, via="test")
        self.assertEqual(buttons.idea_card(self.s, self.conn, self.idea).keys, [])
        named = buttons.idea_keys(self.conn, self.ids[:3])
        self.assertEqual(named[0][0][0], f"✅ Accept {self.ids[1]}", "more than one idea: the id is on the button")

    def test_lists_open_cards_and_every_button_fits_telegram(self):
        card = buttons.ideas_card(self.s, self.conn)
        self.assertEqual(self.every_button(card.keys), [(x, f"vd:io:{x}") for x in self.ids],
                         "with only one channel, /ideas has a button per idea")
        self.s.data["content"]["channels"].append({"name": "Riya Games", "youtube": "UC" + "g" * 22, "niche": "gaming"})
        self.assertEqual(self.every_button(buttons.ideas_card(self.s, self.conn).keys),
                         [("Riya Cooks", "vd:ic:riyacooks"), ("Riya Games", "vd:ic:riyagames")])
        self.assertEqual(len(buttons.open_keys([f"G{n}" for n in range(40)])), 6, "24 at most, four to a row")
        d = drafts.add(self.conn, "Aaj ka post", made_by="vidur")
        everything = (buttons.idea_keys(self.conn, self.ids) + buttons.open_keys(self.ids) +
                      [buttons.draft_row(drafts.get(self.conn, d)), buttons.confirm_row(drafts.get(self.conn, d))] +
                      buttons.queue_keys([d, 12345]) + [[("✓", "vd:cc:1767225600:12")]])
        for label, data in self.every_button(everything):
            self.assertLessEqual(len(data.encode()), 64, data)
            self.assertRegex(data, buttons.DATA, data)

    def test_draft_cards_and_the_drafts_list(self):
        d = drafts.add(self.conn, "Aaj ka post", made_by="vidur")
        card = buttons.draft_card(self.s, self.conn, self.home, d)
        self.assertIn("Draft #1 (Telegram: Riya), exactly as it will go out:\n\nAaj ka post", card.text)
        self.assertEqual(card.keys, [[("📤 Post #1", "vd:dp:1"), ("✖ Skip #1", "vd:ds:1")]])
        self.assertEqual(drafts.get(self.conn, d)["state"], "shown", "showing the card records that he has seen it")
        self.assertEqual(buttons.queue_card(self.s, self.conn).keys, [[("#1", "vd:do:1")]])
        drafts.skip(self.conn, d)
        self.assertEqual(buttons.draft_card(self.s, self.conn, self.home, d).keys, [])

    def test_the_brief_and_the_clip_scout_list(self):
        found = {}
        text = report.morning(self.s, self.conn, None, self.home, NOW, use_ai=False, found=found)
        self.assertTrue(found["ideas"] and all(x in text for x in found["ideas"]))
        card = buttons.brief_card(self.conn, text, found, hot=[self.ids[-1]])
        self.assertEqual(card.keys[0], [(f"✅ Accept {self.ids[-1]}", f"vd:it:{self.ids[-1]}"),
                                        (f"✖ Reject {self.ids[-1]}", f"vd:is:{self.ids[-1]}")])
        self.assertNotIn(f"vd:io:{self.ids[-1]}", str(card.keys), "a hot idea isn't opened twice")
        self.assertEqual(buttons.clip_keys(self.conn), [], "no Clip Scout list yet")
        db.set_meta(self.conn, "watch_last:clips", {"at": NOW, "text": "list", "items": [
            {"n": n, "id": f"v{n}", "title": "t", "channel": "c", "channel_id": "C", "cat": "Gaming", "seconds": 60,
             "views": 9} for n in range(1, 8)]})
        keys = buttons.clip_keys(self.conn)
        self.assertEqual([len(r) for r in keys], [6, 1])
        self.assertEqual(keys[0][2], ("3", f"vd:cc:{NOW}:3"))


class Taps(Tg):
    def test_accept_makes_the_pack_after_answering_the_tap(self):
        self.net.on("news.google.com/rss/search", lambda call: net.Response(200, rss([("Paneer news", "Mint", NOW)])))
        r = self.tap(f"vd:it:{self.idea}")
        self.assertEqual(r.toast, f"Making the pack for {self.idea} (about half a minute)…")
        self.assertEqual(r.row, [(f"⏳ {self.idea} · making the pack…", f"vd:wait:{self.idea}")])
        self.assertEqual(r.job, ("take", self.idea))
        self.assertIsNone(marks.taken_at(self.conn, self.idea), "nothing is taken before the slow part")
        done = buttons.finish(self.s, self.conn, self.home, r.job)
        self.assertEqual(done.row, [(f"✅ {self.idea} accepted · pack ready", buttons.OK)])
        self.assertTrue(done.send[0].text.startswith(f"Pack {self.idea} ready:"))
        self.assertEqual(self.conn.execute("SELECT mark, via FROM marks").fetchall()[0][:], ("taken", "button"))
        again = self.tap(f"vd:it:{self.idea}")
        self.assertIsNone(again.job, "a second tap on an old card doesn't make the pack again")
        self.assertIn(f"/pack {self.idea}", again.toast)
        self.assertIsNone(self.tap(f"vd:is:{self.idea}").job)
        self.assertEqual(ideas.get(self.conn, self.idea)["state"], "taken", "Reject doesn't undo an idea he took")

    def test_reject_takes_the_idea_out_of_the_plan_and_the_brief(self):
        before = report._ideas(self.s, self.conn, self.s.channels("own")[0], NOW)
        self.assertTrue(before[0].startswith(self.idea))
        r = self.tap(f"vd:is:{self.idea}")
        self.assertEqual(r.row, [(f"✖ {self.idea} rejected", buttons.OK)])
        self.assertEqual(ideas.get(self.conn, self.idea)["state"], "skipped")
        self.assertEqual(self.conn.execute("SELECT mark, via FROM marks").fetchone()[:], ("skipped", "button"))
        after = report._ideas(self.s, self.conn, self.s.channels("own")[0], NOW)
        self.assertFalse(any(x.startswith(self.idea + " ") for x in after), "the next best steps up in the brief")
        self.assertIn(f"{self.idea} · ", cards.week_list(self.s, self.conn), "/ideas still lists it…")
        self.assertIn("you rejected", cards.week_list(self.s, self.conn), "…marked")
        self.assertIn("You rejected it:", cards.card(self.s, self.conn, self.idea))
        planned = week.items(self.s, self.conn, self.s.channels("own")[0], ideas.week_of(NOW, self.s.tz), NOW, [])
        self.assertNotIn(self.idea, [i["id"] for i in planned])
        ideas.make(self.s, self.conn, None, NOW + 3600, use_ai=False, ask_news=False)
        self.assertEqual(ideas.get(self.conn, self.idea)["state"], "skipped", "the next morning's list keeps it skipped")
        self.assertIsNotNone(self.tap(f"vd:it:{self.idea}").job, "and it can still be taken")

    def test_opening_cards_and_lists(self):
        r = self.tap(f"vd:io:{self.idea}")
        self.assertIsNone(r.row, "the list keeps its buttons")
        self.assertIn("THE 4 PARTS OF THE RATING", r.send[0].text)
        self.assertEqual(r.send[0].keys[0][0], ("✅ Accept", f"vd:it:{self.idea}"))
        self.assertIn("Why:", self.tap("vd:ic:riyacooks").send[0].text)
        self.assertTrue(self.tap("vd:ic:nobody").alert)
        self.assertIn("There is no idea called 'Z99'", self.tap("vd:io:Z99").toast)

    def test_a_post_needs_two_taps_and_cancel_undoes_the_first(self):
        d = drafts.add(self.conn, "Aaj ka post", made_by="vidur")
        buttons.draft_card(self.s, self.conn, self.home, d)
        first = self.tap("vd:dp:1")
        self.assertEqual(first.row, [("✅ Yes, post #1 now", "vd:dy:1"), ("Cancel", "vd:dn:1")])
        self.assertIn("#1 goes to your Telegram channel. Sure?", first.toast)
        self.assertEqual(drafts.get(self.conn, d)["state"], "shown", "the first tap posts nothing")
        self.assertEqual(self.tap("vd:dn:1").row, [("📤 Post #1", "vd:dp:1"), ("✖ Skip #1", "vd:ds:1")])
        yes = self.tap("vd:dy:1")
        self.assertEqual((yes.job, yes.row[0][1]), (("post", 1), "vd:wait:d1"))
        self.assertEqual(self.sent, [], "nothing goes out before the slow part")
        done = buttons.finish(self.s, self.conn, self.home, yes.job)
        self.assertEqual(done.row, [("📤 #1 posted", buttons.OK)])
        self.assertEqual(done.send[0].text, "Posted draft #1. https://t.me/riyacooks/41")
        self.assertEqual(self.sent[0][1]["chat_id"], "@riyacooks", "posted through the same code as /post")
        self.assertEqual(self.tap("vd:dp:1").row, [("📤 #1 already posted", buttons.OK)])

    def test_a_post_that_fails_or_changed_isnt_posted(self):
        d = drafts.add(self.conn, "Aaj ka post", made_by="vidur")
        self.assertIn("haven't seen draft #1", buttons.finish(self.s, self.conn, self.home, ("post", d)).send[0].text)
        buttons.draft_card(self.s, self.conn, self.home, d)
        self.net.on("api.telegram.org", lambda call: net.Response(400, b'{"ok": false, "description": "chat not found"}'))
        done = buttons.finish(self.s, self.conn, self.home, ("post", d))
        self.assertIn("was NOT posted", done.send[0].text)
        self.assertEqual(done.row, [("📤 Post #1", "vd:dp:1"), ("✖ Skip #1", "vd:ds:1")], "he can try again")

    def test_skip_and_open_a_draft(self):
        d = drafts.add(self.conn, "Aaj ka post", made_by="vidur")
        self.assertIn("exactly as it will go out", self.tap("vd:do:1").send[0].text)
        self.assertEqual(self.tap("vd:ds:1").row, [("✖ #1 skipped", buttons.OK)])
        self.assertEqual(drafts.get(self.conn, d)["state"], "skipped")
        self.assertTrue(self.tap("vd:dy:1").alert, "a skipped draft can't be posted from an old card")
        self.assertIn("There is no draft #99", self.tap("vd:dp:99").toast)

    def test_a_clip_number_is_clip_n_and_an_old_list_is_caught(self):
        db.set_meta(self.conn, "watch_last:clips", {"at": NOW, "text": "list", "items": [
            {"n": 1, "id": "abc", "title": "Big match", "channel": "Ch", "channel_id": "C1", "cat": "Gaming",
             "seconds": 600, "views": 9000}]})
        r = self.tap(f"vd:cc:{NOW}:1")
        self.assertEqual(r.button, ("✓ 1", buttons.OK))
        self.assertIn("https://youtu.be/abc", r.send[0].text)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM picks").fetchone()[0], 1, "remembered like /clip 1")
        self.assertIn("list is old", self.tap(f"vd:cc:{NOW - 86400}:1").toast)

    def test_old_or_odd_buttons(self):
        self.assertEqual(self.tap(buttons.OK).toast, "Already done.")
        self.assertIn("one moment", self.tap("vd:wait:G1").toast)
        for data in ("vd:zz:1", "nonsense", "vd:it:'; DROP TABLE ideas", ""):
            self.assertTrue(self.tap(data).alert, data)

    def test_swap_and_relabel(self):
        rows = [[("a", "vd:it:G1"), ("b", "vd:is:G1")], [("c", "vd:dp:1")]]
        self.assertEqual(buttons.swap(rows, "vd:is:G1", [("x", "vd:ok")]), [[("x", "vd:ok")], [("c", "vd:dp:1")]])
        self.assertEqual(buttons.swap(rows, "vd:dp:1", []), [rows[0]])
        self.assertIs(buttons.swap(rows, "vd:dp:1", None), rows)
        self.assertEqual(buttons.relabel(rows, "vd:dp:1", ("✓", "vd:ok"))[1], [("✓", "vd:ok")])


class Sending(Tg):
    def test_text_for_telegram(self):
        self.assertEqual(buttons.html("a < b & c > d"), "a &lt; b &amp; c &gt; d")
        self.assertEqual(buttons.html("[Khabar padho](https://x.com/a?b=1&c=2)"),
                         '<a href="https://x.com/a?b=1&amp;c=2">Khabar padho</a>')
        self.assertEqual(buttons.html("https://youtu.be/abc"), "https://youtu.be/abc", "Telegram links a bare address")
        long = "\n\n".join(f"Para {n} " + "x" * 300 for n in range(30))
        parts = buttons.chunks(long, 1000)
        self.assertTrue(all(len(p) <= 1000 for p in parts))
        self.assertEqual("\n\n".join(parts), long, "nothing lost, cut between paragraphs")
        self.assertTrue(all(len(p) <= 50 for p in buttons.chunks("y" * 120, 50)))

    def test_a_card_goes_with_its_buttons_under_the_last_part(self):
        card = buttons.Card("\n\n".join(["z" * 3400, "end " * 50]), [[("✅ Accept", "vd:it:G1")]])
        ids = buttons.send("9:FAKEFAKEFAKEFAKE", "111", card)
        self.assertEqual(ids, [41, 42])
        self.assertNotIn("reply_markup", self.sent[0][1])
        self.assertEqual(self.sent[1][1]["reply_markup"],
                         {"inline_keyboard": [[{"text": "✅ Accept", "callback_data": "vd:it:G1"}]]})
        self.assertEqual((self.sent[1][1]["parse_mode"], self.sent[1][1]["link_preview_options"]),
                         ("HTML", {"is_disabled": True}))

    def test_a_linkedin_drafts_picture_goes_first(self):
        pic = self.home / "shot.png"
        pic.write_bytes(b"\x89PNG fake")
        d = drafts.add(self.conn, "Mera post", made_by="vidur", target="linkedin", image=str(pic))
        card = buttons.draft_card(self.s, self.conn, self.home, d)
        self.assertEqual(card.image, str(pic))
        self.assertIn("\nMEDIA:", card.plain(), "the old way still sends the picture")
        buttons.send("9:FAKEFAKEFAKEFAKE", "111", card)
        self.assertEqual(self.methods(), ["sendPhoto", "sendMessage"])
        photo = next(c for c in self.net.calls if c["url"].endswith("/sendPhoto"))
        self.assertIn(b'name="photo"; filename="shot.png"', photo["body"])
        self.assertIn(b"\x89PNG fake", photo["body"])

    def test_a_timed_jobs_card_falls_back_to_the_old_way(self):
        plain = buttons.Card("Clip list")
        self.assertEqual(buttons.deliver(self.s, plain, ENV), "Clip list", "no buttons: Hermes sends it as before")
        self.assertEqual(self.sent, [])
        card = buttons.Card("Hot!", [[("✅ Accept", "vd:it:G1")]])
        self.assertEqual(buttons.deliver(self.s, card, ENV), "", "sent by Vidur: the job prints nothing")
        self.assertEqual(self.sent[0][1]["chat_id"], "111")
        self.assertEqual(buttons.deliver(self.s, card, {"TELEGRAM_BOT_TOKEN": "9:FAKEFAKEFAKEFAKE"}), "Hot!",
                         "no home chat known: the old way")
        self.net.on("api.telegram.org", lambda call: net.Response(502, b"bad gateway"))
        self.assertEqual(buttons.deliver(self.s, card, ENV), "Hot!", "Telegram refused: the old way")
        n = [0]

        def second_fails(call):
            n[0] += 1
            return ok()(call) if n[0] == 1 else net.Response(502, b"{}")
        self.net.on("api.telegram.org", second_fails)
        two = buttons.Card("a" * 3400 + "\n\n" + "b" * 100, [[("x", "vd:ok")]])
        self.assertEqual(buttons.deliver(self.s, two, ENV), "b" * 100, "only the part that didn't go goes again")
        self.assertEqual(buttons.deliver(self.s, buttons.Card("  "), ENV), "")


class Handle(Tg):
    def open_vidur(self):
        return self.home, self.s, NoClose(self.conn)

    def handle(self, data, rows, owner=True):
        buttons.handle(self.open_vidur, owner, "111", 77, "q1", data, rows, NOW)

    def test_only_the_owner_and_a_post_from_start_to_end(self):
        d = drafts.add(self.conn, "Aaj ka post", made_by="vidur")
        buttons.draft_card(self.s, self.conn, self.home, d)
        rows = [[("📤 Post #1", "vd:dp:1"), ("✖ Skip #1", "vd:ds:1")]]
        self.handle("vd:dy:1", rows, owner=False)
        self.assertEqual(self.sent, [("answerCallbackQuery", {"callback_query_id": "q1",
                                                              "text": "This button is only for the owner.",
                                                              "show_alert": False})])
        self.assertEqual(drafts.get(self.conn, d)["state"], "shown")
        self.sent.clear()
        self.handle("vd:dp:1", rows)
        self.assertEqual(self.methods(), ["answerCallbackQuery", "editMessageReplyMarkup"])
        confirm = self.sent[1][1]["reply_markup"]["inline_keyboard"][0]
        self.assertEqual([b["callback_data"] for b in confirm], ["vd:dy:1", "vd:dn:1"])
        self.sent.clear()
        self.handle("vd:dy:1", [[("✅ Yes, post #1 now", "vd:dy:1"), ("Cancel", "vd:dn:1")]])
        self.assertEqual(self.methods(), ["answerCallbackQuery", "editMessageReplyMarkup", "sendMessage",
                                          "editMessageReplyMarkup", "sendMessage"])
        self.assertEqual(self.sent[2][1]["chat_id"], "@riyacooks", "the post itself")
        self.assertEqual(self.sent[3][1]["reply_markup"]["inline_keyboard"],
                         [[{"text": "📤 #1 posted", "callback_data": "vd:ok"}]])
        self.assertIn("Posted draft #1.", self.sent[4][1]["text"])
        self.assertEqual(self.sent[4][1]["chat_id"], "111", "the result goes to his chat")

    def test_a_tap_already_being_worked_on_is_not_done_twice(self):
        buttons._BUSY.add(("111", 77, f"vd:it:{self.idea}"))
        self.addCleanup(buttons._BUSY.clear)
        self.handle(f"vd:it:{self.idea}", [])
        self.assertEqual(self.sent, [("answerCallbackQuery", {"callback_query_id": "q1", "text": "Working on it, one moment…",
                                                              "show_alert": False})])
        self.assertIsNone(marks.taken_at(self.conn, self.idea))

    def test_a_failing_tap_still_answers(self):
        with mock.patch.object(buttons, "tap", side_effect=ValueError("kuch galat")):
            self.handle("vd:io:G1", [])
        self.assertEqual(self.sent[0][1]["text"], "kuch galat")
        self.assertTrue(self.sent[0][1]["show_alert"])


class NoClose:
    """The test's database, which handle() may not close."""

    def __init__(self, conn):
        self._conn = conn

    def close(self):
        pass

    def __getattr__(self, name):
        return getattr(self._conn, name)


class SkippedTopicsArentAlerted(Base):
    def test_a_topic_he_skipped_this_week_isnt_alerted(self):
        from vidur import alerts

        from .helpers import W1, W2, W3, seed_video
        seed_niche(self.conn)
        s = niche_settings()
        s.data["alerts"]["gap_min"] = 30
        seed_video(self.conn, "hot1", W1, views=4000, age_days=1, kind="short", title="Paneer Tikka trick",
                   topic="paneer tikka", angle="guide")
        seed_video(self.conn, "dal1", W2, views=1000, age_days=2, title="Dal Makhani", topic="dal")
        seed_video(self.conn, "dal2", W3, views=1100, age_days=2, title="Dal Tadka", topic="dal")
        self.conn.commit()
        self.assertEqual([c["key"] for c in alerts.find(s, self.conn, None, NOW)[0]], ["paneer tikka"])
        week_ = ideas.week_of(NOW, s.tz)
        ideas.save(self.conn, s.channels("own")[0], week_, {
            "topic": "paneer tikka|guide", "name": "Paneer tikka", "kind": "long", "angle": "guide", "rating": 60, "parts": {}, "sure": "low",
            "role": "core", "deadline": NOW, "why": "", "facts": {}}, "Paneer // Paneer", NOW)
        idea = self.conn.execute("SELECT id FROM ideas").fetchone()[0]
        marks.skip(self.conn, idea, via="button", now=NOW)
        self.assertEqual(alerts.find(s, self.conn, None, NOW)[0], [], "he rejected this topic this week")
