"""Instagram auto-DMs (4 Dec 2026): everyone who comments on a named auto-DM's post gets his exact text once, by
private reply. Each auto-DM has a name, so "Oracle auto DM off" stops exactly that one."""
import datetime as dt
import json
import urllib.parse

from vidur import autodm, db, net, report, settings as settings_mod

from .helpers import DAY, NOW, Base, niche_settings, seed_niche

POST = "https://www.instagram.com/reel/ORACLE1/"
POST2 = "https://www.instagram.com/reel/LINUX22/"
DM = "Here is the Oracle free server guide: https://example.com/oracle-guide"
DM2 = "Here is the Linux cheat sheet: https://example.com/linux"
GRAPH = "graph.facebook.com/v25.0"


def stamp(ts: int) -> str:
    return dt.datetime.fromtimestamp(ts, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+0000")


def comment(cid, user_id, username, text="guide", age_days=0.5, replies=()):
    c = {"id": cid, "text": text, "timestamp": stamp(int(NOW - age_days * DAY)), "username": username,
         "from": {"id": user_id, "username": username}}
    if replies:
        c["replies"] = {"data": list(replies)}
    return c


def make_settings(oracle=None, **more):
    s = niche_settings()
    jobs = {"oracle": {"account": "riyacooks", "post": POST, "message": DM, **(oracle or {})}}
    jobs.update(more)
    s.data["instagram"]["autodm"] = jobs
    return s


class AutoDM(Base):
    def setUp(self):
        super().setUp()
        seed_niche(self.conn)
        self.s = make_settings()
        db.set_meta(self.conn, "instagram_accounts", {"riyacooks": {"user_id": "77", "username": "riya.cooks"}})
        self.conn.commit()
        self.passes.data["instagram:riyacooks"] = "SUAT-tok"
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
        self.comments2 = [comment("k1", "601", "farah", "linux")]
        self.net.on(f"{GRAPH}/77/media", self.media)
        self.net.on(f"{GRAPH}/M2/comments", lambda call: self.json({"data": self.comments}))
        self.net.on(f"{GRAPH}/M3/comments", lambda call: self.json({"data": self.comments2}))
        self.net.on(f"{GRAPH}/77/messages", self.message)

    @staticmethod
    def json(body, status=200):
        return net.Response(status, json.dumps(body).encode(), {})

    def media(self, call):
        if call["query"].get("after") == "P2":
            return self.json({"data": [{"id": "M2", "permalink": POST, "caption": "Oracle free server, forever"},
                                       {"id": "M3", "permalink": POST2, "caption": "Linux in 60 seconds"}]})
        return self.json({"data": [{"id": "M1", "permalink": "https://www.instagram.com/reel/OTHER9/"}],
                          "paging": {"next": f"https://{GRAPH}/77/media?after=P2"}})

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

    def oracle(self, got):
        return got["jobs"]["oracle"]

    def switch_on(self, name="oracle", now=NOW):
        autodm.switch(self.conn, name, True, now)

    def test_everyone_who_comments_gets_the_exact_dm_once(self):
        self.switch_on()
        got = self.oracle(self.go())
        self.assertEqual((got["sent"], got["failed"], got["skipped"], got["stopped"]), (2, 0, 3, None))
        self.assertEqual(self.sent_to, ["c2", "c1"], "oldest first; one each for asha and bilal")
        call = next(c for c in self.net.calls if "/77/messages" in c["url"])
        self.assertIn("https://graph.facebook.com/v25.0/77/messages", call["url"])
        self.assertEqual(json.loads(call["body"]), {"recipient": {"comment_id": "c2"}, "message": {"text": DM}})
        self.assertEqual(call["headers"]["Authorization"], "Bearer SUAT-tok")
        self.assertFalse(any("SUAT-tok" in c["url"] for c in self.net.calls), "the pass never goes in an address")
        self.assertFalse(any("/me/" in c["url"] for c in self.net.calls), "the account's own id, never 'me'")
        self.assertEqual(self.slept, [20], "a steady pace between messages")
        why = dict(self.conn.execute("SELECT comment_id, error FROM autodm_sent WHERE state = 'skipped'").fetchall())
        self.assertEqual(why, {"r1": "your own comment", "r2": "already sent to this person", "c3": "older than 7 days"})
        self.assertEqual({r[0] for r in self.conn.execute("SELECT job FROM autodm_sent")}, {"oracle"})
        self.assertEqual(self.net.urls("/replies"), [], "no public reply unless he sets one")

        media_calls = len(self.net.urls("/77/media"))
        self.assertEqual(self.oracle(self.go(NOW + 300))["sent"], 0, "nobody gets it twice")
        self.assertEqual(len(self.net.urls("/77/media")), media_calls, "the post's id is kept once found")
        self.comments.append(comment("c4", "504", "divya", "GUIDE", age_days=0))
        self.comments.append(comment("c5", "502", "bilal", "send again pls", age_days=0))
        got = self.oracle(self.go(NOW + 600))
        self.assertEqual((got["sent"], got["skipped"]), (1, 1))
        self.assertEqual(self.sent_to, ["c2", "c1", "c4"])

    def test_two_named_auto_dms_run_and_stop_on_their_own(self):
        self.s = make_settings(linux={"account": "riyacooks", "post": POST2, "message": DM2, "days": 3})
        self.switch_on("oracle")
        self.switch_on("linux")
        got = self.go()
        self.assertEqual((got["jobs"]["oracle"]["sent"], got["jobs"]["linux"]["sent"]), (2, 1))
        k1 = next(c for c in self.net.calls if "/77/messages" in c["url"] and b'"k1"' in c["body"])
        self.assertEqual(json.loads(k1["body"])["message"]["text"], DM2, "each post gets its own text")
        self.assertEqual(autodm.counts(self.conn, name="linux")["sent"], 1)
        self.assertEqual(autodm.counts(self.conn, name="oracle")["sent"], 2)

        self.assertIn("Switched off 'oracle'", autodm.stop(self.s, self.conn, "Oracle auto DM", NOW + 60))
        self.comments.append(comment("c9", "509", "gita", "guide", age_days=0))
        self.comments2.append(comment("k2", "602", "hari", "linux", age_days=0))
        got = self.go(NOW + 120)
        self.assertNotIn("oracle", got["jobs"], "off: not even read")
        self.assertEqual(got["jobs"]["linux"]["sent"], 1, "the other one goes on")
        self.assertNotIn("c9", self.sent_to)

        got = self.go(NOW + 3 * DAY + 1)
        self.assertEqual(got["jobs"]["linux"]["note"], "ended", "its own 3 days")
        self.assertFalse(autodm.state(self.conn, "linux")["on"], "switched off when it ends")
        self.assertIn("State: ended Wed 13 Jan 6:30 AM, now off", autodm.status(self.s, self.conn, "linux", NOW + 4 * DAY))

    def test_his_off_stops_a_run_that_is_going_before_the_next_dm(self):
        self.switch_on()
        got = autodm.run(self.s, self.conn, None, now=NOW, clock=lambda: 0,
                         sleep=lambda _s: autodm.switch(self.conn, "oracle", False, NOW + 5))
        self.assertEqual(self.sent_to, ["c2"], "the DM after his off never goes")
        self.assertEqual((self.oracle(got)["sent"], self.oracle(got)["note"]), (1, "switched off"))

    def test_it_stops_after_its_days_until_or_seven_days(self):
        self.switch_on()
        self.assertEqual(self.oracle(self.go(NOW + 2 * DAY + 1))["note"], "ended", "2 days unless set")
        self.switch_on(now=NOW + 3 * DAY)
        self.assertEqual(autodm.state(self.conn, "oracle")["since"], NOW + 3 * DAY, "ended, then on: a new window")
        week = make_settings({"days": 30})
        self.assertEqual(autodm.ends_at(week, autodm.jobs(week)["oracle"], NOW), NOW + 7 * DAY, "never over 7 days")
        until = make_settings({"until": "2027-01-10 18:00"})                 # his time (India)
        self.assertEqual(autodm.ends_at(until, autodm.jobs(until)["oracle"], NOW), NOW + int(11.5 * 3600))
        self.assertEqual(self.net.urls("/messages"), [])

    def test_a_public_reply_goes_under_each_comment_only_when_set_and_not_where_he_replied(self):
        self.s = make_settings({"public_reply": "Sent you the guide in DM. Check your message requests!"})
        self.net.on("/replies", lambda call: self.json({"id": "R-" + call["url"].split("/")[-2]}))
        self.switch_on()
        self.assertEqual(self.oracle(self.go())["sent"], 2)
        replies = [c for c in self.net.calls if c["url"].endswith("/replies")]
        self.assertEqual([c["url"].split("/")[-2] for c in replies], ["c1"],
                         "c2 already has his own reply (r1): it gets the DM but no second public reply")
        self.assertEqual(self.sent_to, ["c2", "c1"])
        self.assertEqual(self.conn.execute("SELECT error FROM autodm_sent WHERE comment_id = 'c2'").fetchone()[0],
                         "you had already replied under it, so no public reply")
        self.assertEqual(urllib.parse.parse_qs(replies[0]["body"].decode())["message"],
                         ["Sent you the guide in DM. Check your message requests!"])
        self.assertEqual(self.conn.execute("SELECT public_reply_id FROM autodm_sent WHERE comment_id = 'c1'")
                         .fetchone()[0], "R-c1")

    def test_a_missing_permission_stops_the_run_and_says_how_to_fix_it(self):
        self.refuse["c2"] = (403, {"message": "Application does not have permission for this action", "code": 10})
        self.switch_on()
        got = self.oracle(self.go())
        self.assertEqual(got["stopped"]["kind"], "permission")
        self.assertIn("instagram_manage_messages", got["stopped"]["text"])
        self.assertIn("scripts/connect-instagram.sh riyacooks", got["stopped"]["text"])
        self.assertIn("Allow access to messages", got["stopped"]["text"])
        self.assertEqual(self.sent_to, [], "the run stops at the first refusal")
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM autodm_sent WHERE state != 'skipped'").fetchone()[0],
                         0, "nothing is marked, so it is tried again once fixed")
        del self.refuse["c2"]
        self.assertEqual(self.oracle(self.go(NOW + 300))["sent"], 2)

    def test_one_bad_comment_is_tried_twice_and_the_rest_still_get_it(self):
        self.refuse["c2"] = (400, {"message": "The user cannot receive this message", "code": 100})
        self.switch_on()
        got = self.oracle(self.go())
        self.assertEqual((got["sent"], got["failed"]), (1, 1))
        self.assertEqual(self.sent_to, ["c1"])
        self.assertEqual(self.oracle(self.go(NOW + 300))["failed"], 1, "tried a second time")
        self.assertEqual(self.oracle(self.go(NOW + 600))["failed"], 0, "then left alone")
        self.assertIn("@bilal: Instagram said HTTP 400: The user cannot receive this message (code 100)",
                      autodm.status(self.s, self.conn, "oracle", NOW + 600))

    def test_instagrams_limit_pauses_every_auto_dm_with_no_calls_then_carries_on(self):
        self.s = make_settings(linux={"account": "riyacooks", "post": POST2, "message": DM2})
        self.refuse["c2"] = (403, {"message": "(#4) Application request limit reached", "code": 4})
        self.switch_on("oracle")
        self.switch_on("linux")
        got = self.go()
        stop = got["jobs"]["oracle"]["stopped"]
        self.assertEqual(stop["kind"], "rate")
        self.assertIn("Sending a DM: Instagram said HTTP 403: (#4) Application request limit reached (code 4)",
                      stop["text"])
        self.assertIn("Vidur makes no calls until", stop["text"])
        self.assertEqual(stop["until"], NOW + 15 * 60, "the first limit: 15 minutes")
        self.assertNotIn("linux", got["jobs"], "the limit is the app's, so the rest waits too")
        calls = len(self.net.calls)
        later = self.go(NOW + 600)
        self.assertEqual(len(self.net.calls), calls, "during the pause: no calls at all, not even reading comments")
        self.assertIn("paused until", later["jobs"]["oracle"]["note"])
        self.assertIn("Paused by Instagram's limit until", autodm.status(self.s, self.conn, "oracle", NOW + 600))
        del self.refuse["c2"]
        after = self.go(NOW + 16 * 60)
        self.assertEqual(after["jobs"]["oracle"]["sent"], 1, "after the pause it carries on by itself, gently: the "
                         "hour's DMs are halved to 10 and spread over 12 runs")
        self.assertEqual(self.oracle(self.go(NOW + 21 * 60))["sent"], 1)

    def test_metas_own_wait_and_a_limit_that_comes_back_wait_longer_and_send_fewer(self):
        def limited(call):
            return net.Response(403, json.dumps({"error": {"message": "limit", "code": 4}}).encode(), {
                "x-business-use-case-usage": json.dumps({"1441": [{"type": "instagram", "call_count": 100,
                                                                   "estimated_time_to_regain_access": 45}]})})
        self.net.on(f"{GRAPH}/77/messages", limited)
        self.switch_on()
        job = autodm.jobs(self.s)["oracle"]
        self.assertEqual(autodm.hour_budget(job, self.conn, NOW), 20)
        self.assertEqual(self.oracle(self.go())["stopped"]["until"], NOW + 45 * 60, "Meta said 45 minutes")
        self.assertEqual(autodm.hour_budget(job, self.conn, NOW), 10, "one recent limit halves the hourly DMs")
        self.net.on(f"{GRAPH}/77/messages", lambda call: self.json({"error": {"message": "limit", "code": 4}}, 403))
        self.assertEqual(self.oracle(self.go(NOW + 46 * 60))["stopped"]["until"], NOW + 46 * 60 + 30 * 60,
                         "the second limit: 30 minutes")
        self.assertEqual(autodm.hour_budget(job, self.conn, NOW + 46 * 60), 5)
        self.assertEqual(autodm.hour_budget(job, self.conn, NOW + 7 * 3600), 20, "back to normal after 6 quiet hours")

    def test_the_hourly_budget_counts_every_auto_dm_and_makes_no_calls_when_used(self):
        self.s = make_settings({"max_per_hour": 1})
        self.switch_on()
        got = self.oracle(self.go())
        self.assertEqual((got["sent"], self.sent_to), (1, ["c2"]))
        calls = len(self.net.calls)
        got = self.oracle(self.go(NOW + 300))
        self.assertEqual((got["sent"], got["note"]), (0, "this hour's DMs are used; more within the hour"))
        self.assertEqual(len(self.net.calls), calls, "no reading when no DM may go")
        self.assertIn("DMs in the last hour (all auto-DMs): 1 of 1 allowed.",
                      autodm.status(self.s, self.conn, "oracle", NOW + 300))
        self.assertEqual(self.oracle(self.go(NOW + 3601))["sent"], 1, "the next hour has room again")
        self.assertEqual(self.sent_to, ["c2", "c1"])

    def test_off_or_not_set_up_sends_nothing(self):
        self.assertEqual(self.go(), {"jobs": {}, "note": "nothing on"}, "off until he switches it on")
        self.assertEqual(self.net.calls, [])
        self.switch_on()
        got = self.oracle(self.go(settings=make_settings({"message": ""})))
        self.assertEqual(got["stopped"]["kind"], "setup")
        self.assertIn("instagram.autodm.oracle.message", got["stopped"]["text"])
        autodm.switch(self.conn, "oracle", False, NOW + 60)
        self.assertEqual(self.go(NOW + 120)["jobs"], {}, "/autodm oracle off stops it at once")
        self.assertEqual(self.net.calls, [])

    def test_switching_on_again_keeps_the_window(self):
        self.switch_on()
        self.switch_on(now=NOW + 3600)
        self.assertEqual(autodm.state(self.conn, "oracle")["since"], NOW)
        autodm.switch(self.conn, "oracle", False, NOW + 7200)
        self.switch_on(now=NOW + 3 * 3600)
        self.assertEqual(autodm.state(self.conn, "oracle")["since"], NOW + 3 * 3600, "off, then on: a new window")

    def test_a_post_that_is_not_on_the_account_is_named(self):
        self.s = make_settings({"post": "https://www.instagram.com/p/NOPE42/"})
        self.switch_on()
        got = self.oracle(self.go())
        self.assertEqual(got["stopped"]["kind"], "setup")
        self.assertIn("NOPE42", got["stopped"]["text"])
        self.assertEqual(autodm.shortcode("https://www.instagram.com/riya.cooks/reel/AbC_1-2/?igsh=x"), "AbC_1-2")

    def test_an_account_not_signed_in_says_how(self):
        self.passes.data.clear()
        self.switch_on()
        got = self.oracle(self.go())
        self.assertEqual(got["stopped"]["kind"], "signin")
        self.assertIn("connect-instagram.sh riyacooks", got["stopped"]["text"])

    def test_off_without_a_name_only_asks_and_all_stops_every_one(self):
        self.s = make_settings(linux={"account": "riyacooks", "post": POST2, "message": DM2})
        self.switch_on("oracle")
        self.switch_on("linux")
        ask = autodm.stop(self.s, self.conn, "", NOW)
        self.assertTrue(ask.startswith("Which one? /autodm oracle off · /autodm linux off"), ask)
        self.assertTrue(autodm.state(self.conn, "oracle")["on"] and autodm.state(self.conn, "linux")["on"],
                        "never guesses")
        self.assertEqual(autodm.stop(self.s, self.conn, "auto DM", NOW), ask, "no name in it: asks too")
        self.assertIn("No auto-DM called 'netflix'. Yours: oracle (ON), linux (ON).",
                      autodm.stop(self.s, self.conn, "Netflix auto DM off", NOW))
        self.assertEqual(autodm.stop(self.s, self.conn, "all", NOW), "Switched off: 'oracle', 'linux'. No more DMs go out.")
        self.assertFalse(autodm.state(self.conn, "oracle")["on"] or autodm.state(self.conn, "linux")["on"])
        self.assertIn("'oracle' was already off.", autodm.stop(self.s, self.conn, "oracle", NOW))
        self.assertEqual(self.net.calls, [], "stopping sends nothing")

    def test_status_and_the_morning_line(self):
        self.assertIn("Vidur · Instagram auto-DM 'oracle' · OFF", autodm.status(self.s, self.conn, "oracle", NOW))
        self.assertIsNone(autodm.brief_line(self.s, self.conn, NOW))
        self.switch_on()
        self.go()
        text = autodm.overview(self.s, self.conn, NOW + 60)
        self.assertIn("Vidur · Instagram auto-DM 'oracle' · ON", text)
        self.assertIn(f"Post: {POST} (account: riyacooks)", text)
        self.assertIn("State: on until Tue 12 Jan 6:30 AM", text)
        self.assertIn(f'The DM: "{DM}"', text)
        self.assertIn("Sent: 2 · failed: 0 · skipped: 3", text)
        self.assertIn('Switch: /autodm oracle on · /autodm oracle off (or say "Oracle auto DM off")', text)
        self.assertEqual(autodm.brief_line(self.s, self.conn, NOW + 3600),
                         "Instagram auto-DM 'oracle': 2 sent, 0 failed (on until Tue 12 Jan 6:30 AM).")
        self.assertIsNone(autodm.brief_line(self.s, self.conn, NOW + 2 * DAY), "only after a day with activity")
        brief = report.morning(self.s, self.conn, None, None, now=NOW + 3600, use_ai=False, make_draft=False)
        self.assertIn("Instagram auto-DM 'oracle': 2 sent, 0 failed", brief)
        half = make_settings({"post": ""})
        self.assertIn("instagram.autodm.oracle.post", autodm.status(half, self.conn, "oracle", NOW))
        blank = niche_settings()
        self.assertIn("none set up yet", autodm.overview(blank, self.conn, NOW))
        self.assertIn("/autodm oracle on", autodm.overview(blank, self.conn, NOW))

    def test_a_name_is_found_in_his_words(self):
        self.s = make_settings(**{"linux-tips": {"account": "riyacooks", "post": POST2, "message": DM2}})
        self.assertEqual(autodm.find(self.s, "Oracle"), "oracle")
        self.assertEqual(autodm.find(self.s, "oracle auto DM off"), "oracle")
        self.assertEqual(autodm.find(self.s, "'Oracle' auto-DM"), "oracle")
        self.assertEqual(autodm.find(self.s, "linux-tips"), "linux-tips")
        self.assertEqual(autodm.find(self.s, "linux tips auto dm"), "linux-tips")
        self.assertIsNone(autodm.find(self.s, "netflix"))
        upper = niche_settings()
        upper.data["instagram"]["autodm"] = {"Oracle": {"account": "riyacooks", "post": POST, "message": DM}}
        self.assertEqual(list(autodm.jobs(upper)), ["oracle"], "names in small letters")


class Settings(Base):
    def problems(self, **jobs):
        data = settings_mod._merge(settings_mod.DEFAULTS, {"instagram": {"autodm": jobs}})
        return [p for p in settings_mod.check(data) if "autodm" in p]

    def test_the_settings_are_checked(self):
        self.assertEqual(self.problems(), [], "none is fine")
        self.assertEqual(self.problems(oracle={}), [], "a half-filled block is told by /autodm, never stops Vidur")
        self.assertIn("instagram.autodm.oracle.message must be 1000 characters or fewer.",
                      self.problems(oracle={"message": "x" * 1001}))
        self.assertIn("instagram.autodm.oracle.until 'tomorrow' must be a time like \"2026-12-11 09:00\".",
                      self.problems(oracle={"until": "tomorrow"}))
        self.assertEqual(self.problems(oracle={"until": "2026-12-11 09:00", "days": 1.5}), [])
        self.assertIn("instagram.autodm.oracle.pace_seconds must be a number from 0 to 120.",
                      self.problems(oracle={"pace_seconds": 500}))
        self.assertIn("instagram.autodm.oracle.max_per_run must be a whole number from 1 to 1000.",
                      self.problems(oracle={"max_per_run": 0}))
        self.assertTrue(any(p.startswith("instagram.autodm.oracle.days must be a number above 0 and at most 7")
                            for p in self.problems(oracle={"days": 10})))
        self.assertTrue(any("only letters, digits and dashes" in p for p in self.problems(**{"my dm": {}})))
        self.assertTrue(any("must be a section" in p for p in self.problems(oracle="yes")))
        self.assertEqual(settings_mod.check(settings_mod._merge(settings_mod.DEFAULTS, {"instagram": {"login_url": 5}})),
                         ["instagram.login_url must be text, in quotes."])
