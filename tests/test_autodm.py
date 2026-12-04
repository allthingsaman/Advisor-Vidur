"""The Instagram auto-DM on one post (4 Dec 2026): everyone who comments gets his exact text once, by private reply."""
import datetime as dt
import json
import urllib.parse

from vidur import autodm, db, net, report, settings as settings_mod

from .helpers import DAY, NOW, Base, niche_settings, seed_niche

POST = "https://www.instagram.com/reel/ORACLE1/"
DM = "Here is the Oracle free server guide: https://example.com/oracle-guide"
GRAPH = "graph.instagram.com/v25.0"


def stamp(ts: int) -> str:
    return dt.datetime.fromtimestamp(ts, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+0000")


def comment(cid, user_id, username, text="guide", age_days=0.5, replies=()):
    c = {"id": cid, "text": text, "timestamp": stamp(int(NOW - age_days * DAY)), "username": username,
         "from": {"id": user_id, "username": username}}
    if replies:
        c["replies"] = {"data": list(replies)}
    return c


class AutoDM(Base):
    def setUp(self):
        super().setUp()
        seed_niche(self.conn)
        self.s = self.make_settings()
        db.set_meta(self.conn, "instagram_accounts", {"riyacooks": {"user_id": "77", "username": "riya.cooks"}})
        self.conn.commit()
        self.passes.data["instagram:riyacooks"] = "LONG-tok"
        self.slept = []
        self.sent_to = []                 # comment ids a private reply went to
        self.refuse = {}                  # comment id -> (status, error) the message call answers
        self.comments = [
            comment("c1", "501", "asha", "guide"),
            comment("c2", "502", "bilal", "Guide please!", age_days=0.6, replies=[
                comment("r1", "77", "riya.cooks", "Check your DMs"),       # his own reply
                comment("r2", "501", "asha", "thanks, got it?"),           # the same person again
            ]),
            comment("c3", "503", "chetan", "guide", age_days=8),           # too old for a private reply
        ]
        self.net.on(f"{GRAPH}/me/media", self.media)
        self.net.on(f"{GRAPH}/M2/comments", lambda call: self.json({"data": self.comments}))
        self.net.on(f"{GRAPH}/77/messages", self.message)

    def make_settings(self, **autodm_over):
        s = niche_settings()
        s.data["instagram"]["autodm"].update({"account": "riyacooks", "post": POST, "message": DM, **autodm_over})
        return s

    @staticmethod
    def json(body, status=200):
        return net.Response(status, json.dumps(body).encode(), {})

    def media(self, call):
        if call["query"].get("after") == "P2":
            return self.json({"data": [{"id": "M2", "permalink": POST, "caption": "Oracle free server, forever"}]})
        return self.json({"data": [{"id": "M1", "permalink": "https://www.instagram.com/reel/OTHER9/"}],
                          "paging": {"next": f"https://{GRAPH}/me/media?after=P2"}})

    def message(self, call):
        payload = json.loads(call["body"])
        cid = payload["recipient"]["comment_id"]
        if cid in self.refuse:
            status, err = self.refuse[cid]
            return self.json({"error": err}, status)
        self.sent_to.append(cid)
        return self.json({"recipient_id": "x", "message_id": f"m-{cid}"})

    def go(self, now=NOW, settings=None):
        return autodm.run(settings or self.s, self.conn, None, now=now, sleep=self.slept.append, clock=lambda: 0)

    def switch_on(self, now=NOW):
        autodm.switch(self.s, self.conn, True, now)

    def test_everyone_who_comments_gets_the_exact_dm_once(self):
        self.switch_on()
        got = self.go()
        self.assertEqual((got["sent"], got["failed"], got["skipped"], got["stopped"]), (2, 0, 3, None))
        self.assertEqual(self.sent_to, ["c2", "c1"], "oldest first; one each for asha and bilal")
        call = next(c for c in self.net.calls if "/77/messages" in c["url"])
        self.assertEqual(json.loads(call["body"]), {"recipient": {"comment_id": "c2"}, "message": {"text": DM}})
        self.assertEqual(call["headers"]["Authorization"], "Bearer LONG-tok")
        self.assertFalse(any("LONG-tok" in c["url"] for c in self.net.calls), "the pass never goes in an address")
        self.assertEqual(self.slept, [8], "a steady pace between messages")
        why = dict(self.conn.execute("SELECT comment_id, error FROM autodm_sent WHERE state = 'skipped'").fetchall())
        self.assertEqual(why, {"r1": "your own comment", "r2": "already sent to this person", "c3": "older than 7 days"})
        self.assertEqual(self.net.urls("/replies"), [], "no public reply unless he sets one")

        media_calls = len(self.net.urls("/me/media"))
        self.assertEqual(self.go(NOW + 300)["sent"], 0, "nobody gets it twice")
        self.assertEqual(len(self.net.urls("/me/media")), media_calls, "the post's id is kept once found")
        self.comments.append(comment("c4", "504", "divya", "GUIDE", age_days=0))
        self.comments.append(comment("c5", "502", "bilal", "send again pls", age_days=0))
        got = self.go(NOW + 600)
        self.assertEqual((got["sent"], got["skipped"]), (1, 1))
        self.assertEqual(self.sent_to, ["c2", "c1", "c4"])

    def test_a_public_reply_goes_under_each_comment_only_when_set(self):
        self.s = self.make_settings(public_reply="Sent you the guide in DM. Check your message requests!")
        self.net.on("/replies", lambda call: self.json({"id": "R-" + call["url"].split("/")[-2]}))
        self.switch_on()
        self.assertEqual(self.go()["sent"], 2)
        replies = [c for c in self.net.calls if c["url"].endswith("/replies")]
        self.assertEqual([c["url"].split("/")[-2] for c in replies], ["c2", "c1"])
        self.assertEqual(urllib.parse.parse_qs(replies[0]["body"].decode())["message"],
                         ["Sent you the guide in DM. Check your message requests!"])
        self.assertEqual(self.conn.execute("SELECT public_reply_id FROM autodm_sent WHERE comment_id = 'c1'")
                         .fetchone()[0], "R-c1")

    def test_a_missing_permission_stops_the_run_and_says_how_to_fix_it(self):
        self.refuse["c2"] = (403, {"message": "Application does not have permission for this action", "code": 10})
        self.switch_on()
        got = self.go()
        self.assertEqual(got["stopped"]["kind"], "permission")
        self.assertIn("scripts/connect-instagram.sh riyacooks", got["stopped"]["text"])
        self.assertIn("Allow access to messages", got["stopped"]["text"])
        self.assertEqual(self.sent_to, [], "the run stops at the first refusal")
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM autodm_sent WHERE state != 'skipped'").fetchone()[0],
                         0, "nothing is marked, so it is tried again once fixed")
        del self.refuse["c2"]
        self.assertEqual(self.go(NOW + 300)["sent"], 2)

    def test_one_bad_comment_is_tried_twice_and_the_rest_still_get_it(self):
        self.refuse["c2"] = (400, {"message": "The user cannot receive this message", "code": 100})
        self.switch_on()
        got = self.go()
        self.assertEqual((got["sent"], got["failed"]), (1, 1))
        self.assertEqual(self.sent_to, ["c1"])
        self.assertEqual(self.go(NOW + 300)["failed"], 1, "tried a second time")
        self.assertEqual(self.go(NOW + 600)["failed"], 0, "then left alone")
        self.assertIn("@bilal: Instagram said HTTP 400: The user cannot receive this message (code 100)",
                      autodm.status(self.s, self.conn, NOW + 600))

    def test_instagrams_limit_stops_the_run_quietly_for_the_next_one(self):
        self.refuse["c2"] = (400, {"message": "Too many calls", "code": 4})
        self.switch_on()
        self.assertEqual(self.go()["stopped"]["kind"], "rate")

    def test_off_ended_or_not_set_up_sends_nothing(self):
        self.assertEqual(self.go()["note"], "off", "off until he switches it on")
        self.assertEqual(self.net.calls, [])
        self.switch_on()
        self.assertEqual(self.go(NOW + 7 * DAY + 1)["note"], "ended", "never longer than 7 days")
        until = self.make_settings(until="2027-01-10 05:00")       # his time (India): 23:30 UTC on the 9th
        self.assertEqual(self.go(settings=until)["note"], "ended")
        self.assertEqual(self.net.calls, [])
        got = self.go(settings=self.make_settings(message=""))
        self.assertEqual(got["stopped"]["kind"], "setup")
        self.assertIn("instagram.autodm.message", got["stopped"]["text"])
        autodm.switch(self.s, self.conn, False, NOW + 60)
        self.assertEqual(self.go(NOW + 120)["note"], "off", "/autodm off stops it at once")
        self.assertEqual(self.net.calls, [])

    def test_on_in_the_settings_file_counts_from_the_first_run_and_the_switch_wins(self):
        on = self.make_settings(on=True)
        self.assertEqual(self.go(settings=on)["sent"], 2)
        self.assertEqual(db.get_meta(self.conn, "autodm_switch"), {"on": True, "since": NOW})
        autodm.switch(on, self.conn, False, NOW + 60)
        self.assertEqual(self.go(NOW + 120, settings=on)["note"], "off", "his /autodm off beats the file")

    def test_switching_on_again_keeps_the_window(self):
        self.switch_on()
        self.switch_on(NOW + DAY)
        self.assertEqual(db.get_meta(self.conn, "autodm_switch")["since"], NOW)
        autodm.switch(self.s, self.conn, False, NOW + 2 * DAY)
        self.switch_on(NOW + 3 * DAY)
        self.assertEqual(db.get_meta(self.conn, "autodm_switch")["since"], NOW + 3 * DAY, "off, then on: a new week")

    def test_a_post_that_is_not_on_the_account_is_named(self):
        self.s = self.make_settings(post="https://www.instagram.com/p/NOPE42/")
        self.switch_on()
        got = self.go()
        self.assertEqual(got["stopped"]["kind"], "setup")
        self.assertIn("NOPE42", got["stopped"]["text"])
        self.assertEqual(autodm.shortcode("https://www.instagram.com/riya.cooks/reel/AbC_1-2/?igsh=x"), "AbC_1-2")

    def test_an_account_not_signed_in_says_how(self):
        self.passes.data.clear()
        self.switch_on()
        got = self.go()
        self.assertEqual(got["stopped"]["kind"], "signin")
        self.assertIn("connect-instagram.sh riyacooks", got["stopped"]["text"])

    def test_status_and_the_morning_line(self):
        self.assertIn("Vidur · Instagram auto-DM · OFF", autodm.status(self.s, self.conn, NOW))
        self.assertIsNone(autodm.brief_line(self.s, self.conn, NOW))
        self.switch_on()
        self.go()
        text = autodm.status(self.s, self.conn, NOW + 60)
        self.assertIn("Vidur · Instagram auto-DM · ON", text)
        self.assertIn(f"Post: {POST} (account: riyacooks)", text)
        self.assertIn("State: on until Sun 17 Jan 6:30 AM", text)
        self.assertIn(f'The DM: "{DM}"', text)
        self.assertIn("Sent: 2 · failed: 0 · skipped: 3", text)
        self.assertIn("Switch: /autodm on · /autodm off", text)
        self.assertEqual(autodm.brief_line(self.s, self.conn, NOW + 3600),
                         "Instagram auto-DM: 2 sent, 0 failed (on until Sun 17 Jan 6:30 AM).")
        self.assertIsNone(autodm.brief_line(self.s, self.conn, NOW + 2 * DAY), "only after a day with activity")
        brief = report.morning(self.s, self.conn, None, None, now=NOW + 3600, use_ai=False, make_draft=False)
        self.assertIn("Instagram auto-DM: 2 sent, 0 failed", brief)
        blank = niche_settings()
        self.assertIn("instagram.autodm.post", autodm.status(blank, self.conn, NOW))


class Settings(Base):
    def problems(self, **autodm_over):
        data = settings_mod._merge(settings_mod.DEFAULTS, {"instagram": {"autodm": autodm_over}})
        return [p for p in settings_mod.check(data) if "autodm" in p]

    def test_the_settings_are_checked(self):
        self.assertEqual(self.problems(), [], "off and empty is fine")
        self.assertEqual(self.problems(on=True), [], "a half-filled block is told by /autodm, never stops Vidur")
        self.assertIn("instagram.autodm.message must be 1000 characters or fewer.", self.problems(message="x" * 1001))
        self.assertIn("instagram.autodm.until 'tomorrow' must be a time like \"2026-12-11 09:00\".",
                      self.problems(until="tomorrow"))
        self.assertEqual(self.problems(until="2026-12-11 09:00"), [])
        self.assertIn("instagram.autodm.pace_seconds must be a number from 0 to 120.", self.problems(pace_seconds=500))
        self.assertIn("instagram.autodm.max_per_run must be a whole number from 1 to 1000.",
                      self.problems(max_per_run=0))
        self.assertIn("instagram.autodm.on must be true or false.", self.problems(on="yes"))
