"""Replies to the comments on his whole Instagram accounts (Vidur 1.19.0), as on YouTube: the auto-DMs go first (nothing
while one is busy, paused, or the hour's calls are kept for them), posts of the last 7 days, what a post is about (his
own record, the ClipKaro clip by its caption, else Gemini watching the reel), "@username reply" in the comment's
language, abuse hidden, a follow-up once, and a reply Instagram hides stops that account until midnight."""
import base64
import json
import random
import urllib.parse

from vidur import autodm, db, instagram, net
from vidur.publish import igreplies

from .helpers import DAY, NOW, Base, fake_groq, niche_settings, pool
from .test_autodm import stamp

GRAPH = "graph.facebook.com/v25.0"
TRANSCRIPT = "\n".join([
    "[0.40-6.20] Thor ki asli maa Gaea hai, Frigga ne sirf use paala tha.",
    "[6.30-12.00] Gaea Elder Gods mein se ek hai, Odin se bhi purani.",
    "[12.10-20.50] Aur isi liye Thor itna powerful hai, uske andar dharti ki shakti hai.",
    "[30.10-41.00] Ab dusri baat, Loki ka asli baap Laufey hai."])
CLIPS = [{"title": "Thor Ki Asli Maa Kaun Hai", "youtube_title": "Thor Ki Asli Maa Kaun Hai? #shorts",
          "instagram_caption": "Thor ki asli maa kaun hai? ⚡ Marvel comics ka ye fact bahut kam fans jaante hain.",
          "hook": "Thor ki asli maa Frigga nahi hai", "ranges": [[0.4, 20.5]]},
         {"title": "Loki Ka Asli Baap", "youtube_title": "Loki Ka Asli Baap", "instagram_caption":
          "Loki ka asli baap kaun? 🐍 Laufey ki kahani", "hook": "", "ranges": [[30.1, 41.0]]}]


def settings(**over):
    s = niche_settings()
    s.data["instagram_replies"] = {"on": True, "delay_minutes": [10, 60], **over}
    return s


def cmt(cid, user_id, username, text, ago=900, replies=()):
    c = {"id": cid, "text": text, "timestamp": stamp(NOW - ago), "username": username,
         "from": {"id": user_id, "username": username}}
    if replies:
        c["replies"] = {"data": list(replies)}
    return c


class IGReplies(Base):
    def setUp(self):
        super().setUp()
        self.s = settings()
        db.set_meta(self.conn, "instagram_accounts", {"allthings": {"user_id": "77", "username": "allthings.in"}})
        self.conn.commit()
        self.passes.data["instagram:allthings"] = "SUAT-tok"
        self.media = [
            {"id": "R1", "caption": "Thor ki asli maa kaun hai? ⚡ Marvel comics ka ye fact bahut kam fans jaante",
             "media_product_type": "REELS", "media_type": "VIDEO", "permalink": "https://www.instagram.com/reel/R1/",
             "timestamp": stamp(NOW - DAY), "comments_count": 3},
            {"id": "OLD", "caption": "an old post", "media_type": "IMAGE", "permalink": "x",
             "timestamp": stamp(NOW - 9 * DAY), "comments_count": 5}]
        self.comments = {"R1": [
            cmt("c1", "501", "asha_k", "Bhai Thor ki maa to Frigga thi na?"),
            cmt("c2", "502", "troll99", "chutiya video"),
            cmt("c3", "77", "allthings.in", "Comment karo apni theory"),           # his own comment
            cmt("c4", "503", "ravi", "Nice", replies=[cmt("c4r", "77", "allthings.in", "Thanks!")])]}
        self.posted, self.hidden, self.reads = [], [], []
        self.gone_replies = set()
        self.refuse = None
        self.net.on(GRAPH + "/", self.graph)
        self.asked = fake_groq(self.net, self.writer)
        self.watched = []
        self.net.on("generativelanguage.googleapis.com", self.gemini)
        self.net.on("cdn.example/reel.mp4", lambda call: net.Response(200, b"\x00\x00\x00 ftypmp4 fake video"))
        # The ClipKaro transcript of the video the Thor reel was cut from.
        self.conn.execute("INSERT INTO video_memory (video_id, title, source, transcript, clips, card, tries) VALUES "
                          "(?, ?, 'clipkaro', ?, ?, ?, 0)", ("vidTHOR0001", "Marvel Ke Bhagwan", TRANSCRIPT,
                                                              json.dumps(CLIPS), "SUMMARY: Marvel's gods."))
        self.conn.commit()

    @staticmethod
    def json(body, status=200):
        return net.Response(status, json.dumps(body).encode(), {})

    def graph(self, call):
        path = urllib.parse.urlsplit(call["url"]).path.split("/v25.0/")[1]
        self.reads.append((call["method"], path))
        if self.refuse:
            return self.json({"error": self.refuse}, 400)
        if call["method"] == "POST":
            form = {k: v[0] for k, v in urllib.parse.parse_qs(call["body"].decode()).items()}
            if path.endswith("/replies"):
                self.posted.append((path.split("/")[0], form["message"]))
                return self.json({"id": f"RE{len(self.posted)}"})
            self.hidden.append(path)
            return self.json({"success": True})
        if path == "77/media":
            return self.json({"data": self.media})
        if path.endswith("/comments"):
            return self.json({"data": self.comments.get(path.split("/")[0], [])})
        if path.startswith("RE"):
            if path in self.gone_replies:
                return self.json({"error": {"message": "Object with ID 'x' does not exist", "code": 100}}, 400)
            return self.json({"id": path, "hidden": False})
        one = next((m for m in self.media if m["id"] == path), None)
        if one and "caption" in call["query"].get("fields", ""):
            return self.json(one)
        if call["query"].get("fields") == "media_url":
            return self.json({"media_url": "https://cdn.example/reel.mp4"})
        return self.json({"error": {"message": f"unknown {path}", "code": 100}}, 400)

    def writer(self, system, prompt):
        self.last_prompt, self.last_system = prompt, system
        return {"reply": "Comics mein Thor ki asli maa Gaea hai, Frigga ne use paala tha 🙂"}

    def gemini(self, call):
        body = json.loads(call["body"])
        parts = body["contents"][0]["parts"]
        self.watched.append(next(p for p in parts if "inline_data" in p or "file_data" in p))
        text = "SUMMARY: A GTA 6 glitch.\nPOINTS:\n- the car flies\nON SCREEN:\nGTA 6 gameplay.\nSPOKEN:\nYe kya hua bhai"
        return net.Response(200, json.dumps({"candidates": [{"content": {"parts": [{"text": text}]}}],
                                             "usageMetadata": {"totalTokenCount": 500}}).encode())

    def go(self, now=NOW, got=None, s=None):
        return igreplies.run(s or self.s, self.conn, pool(self.conn), None, now, rng=random.Random(3),
                             autodm_got=got, clock=lambda: 0)

    def rows(self):
        return {r["comment_id"]: dict(r) for r in self.conn.execute("SELECT * FROM ig_replies")}

    # --- the auto-DMs first -----------------------------------------------------------------------------------------

    def test_nothing_while_the_auto_dm_is_paused_or_busy(self):
        autodm.pause(self.conn, NOW - 60, 30, "limit")
        self.assertEqual(self.go(), [])
        self.assertEqual(self.net.calls, [])
        db.set_meta(self.conn, "autodm_pause", {})
        self.assertEqual(self.go(got={"jobs": {"oracle": {"note": "more next run", "stopped": None}}}), [])
        self.assertEqual(self.net.calls, [])
        self.assertIn("busy", db.get_meta(self.conn, "ig_replies_waited")["why"])

    def test_nothing_when_the_hours_calls_are_kept_for_the_auto_dms(self):
        for _ in range(igreplies.CALLS_CAP):
            instagram.count_call(self.conn, self.s, 200, NOW)
        self.go()
        self.assertEqual(self.reads, [])

    def test_a_post_under_an_auto_dm_is_left_to_it(self):
        db.set_meta(self.conn, "autodm_jobs", {"thor": {"account": "allthings", "post":
                                                         "https://www.instagram.com/reel/R1/", "media_id": "R1",
                                                         "source": "chat", "message": "hi", "texts": "default"}})
        autodm.switch(self.conn, "thor", True, NOW - 100)
        self.go()
        self.assertNotIn(("GET", "R1/comments"), self.reads)
        self.assertEqual(self.rows(), {})

    def test_a_post_whose_auto_dm_went_off_is_still_left_alone(self):
        # 17 Dec 2026, his words: "we cannot just reply at that, we have to DM on that as well".
        db.set_meta(self.conn, "autodm_jobs", {"thor": {"account": "allthings", "post":
                                                         "https://www.instagram.com/reel/R1/", "media_id": "R1",
                                                         "source": "chat", "message": "hi", "texts": "default"}})
        autodm.switch(self.conn, "thor", True, NOW - 3 * DAY)
        autodm.switch(self.conn, "thor", False, NOW - DAY, ended=NOW - DAY)     # the quiet day stopped it
        self.go()
        self.assertNotIn(("GET", "R1/comments"), self.reads)
        self.assertEqual(self.rows(), {})
        self.assertIn(("GET", "77/media"), self.reads)                          # the other posts are still read

    def test_meta_limit_pauses_the_auto_dms_too(self):
        self.refuse = {"message": "Application request limit reached", "code": 4}
        self.go()
        self.assertIsNotNone(autodm.paused_until(self.conn, NOW))

    # --- reading and sorting ----------------------------------------------------------------------------------------

    def test_first_read_plans_hides_and_leaves(self):
        out = self.go()
        rows = self.rows()
        self.assertEqual(rows["c1"]["state"], "planned")
        self.assertEqual(rows["c2"]["state"], "held")
        self.assertEqual(self.hidden, ["c2"])
        self.assertEqual(rows["c4"]["state"], "skipped")               # he answered it himself
        self.assertNotIn("c3", rows)                                    # his own comment
        self.assertNotIn(("GET", "OLD/comments"), self.reads)          # older than 7 days: not listed
        self.assertIn("Instagram replies are on for @allthings.in", out[0])
        self.assertTrue(NOW + 60 <= rows["c1"]["due_at"] <= NOW + 60 * 60)
        # The next run within read_minutes reads nothing; a run after it reads only a post whose count went up.
        self.reads.clear()
        self.go(now=NOW + 60)
        self.assertNotIn(("GET", "77/media"), self.reads)
        self.go(now=NOW + 16 * 60)
        self.assertIn(("GET", "77/media"), self.reads)
        self.assertNotIn(("GET", "R1/comments"), self.reads)

    def test_a_comment_the_auto_dm_handled_is_never_answered_again(self):
        self.conn.execute("INSERT INTO autodm_sent (comment_id, media_id, state, tries) VALUES ('c1', 'R1', 'sent', 1)")
        self.conn.commit()
        self.go()
        self.assertNotIn("c1", self.rows())

    # --- what the post is about, and writing --------------------------------------------------------------------------

    def test_a_clipkaro_reel_is_answered_from_its_own_clip(self):
        self.go()
        self.go(now=NOW + 3600)
        self.assertEqual(self.posted[0][0], "c1")
        self.assertTrue(self.posted[0][1].startswith("@asha_k Comics mein Thor"))
        self.assertIn("Gaea Elder Gods", self.last_prompt)              # the clip's own lines
        self.assertNotIn("Loki ka asli baap", self.last_prompt)         # not the other clip's
        self.assertNotIn("asha_k", self.last_prompt)                    # the AI never sees the name
        self.assertIn("Hinglish", self.last_system)
        mem = igreplies.get_memory(self.conn, "R1")
        self.assertEqual((mem["source"], mem["video_id"]), ("clipkaro", "vidTHOR0001"))
        self.assertEqual(self.watched, [])                              # no Gemini for a mapped reel
        self.assertEqual(self.rows()["c1"]["state"], "posted")

    def test_a_reel_with_no_clip_is_watched_by_gemini_once(self):
        self.media[0]["caption"] = "GTA 6 mein ek aur glitch 😂 Jason dumbbell pe khada"
        self.go()
        self.go(now=NOW + 3600)
        self.assertEqual(len(self.watched), 1)
        self.assertEqual(base64.b64decode(self.watched[0]["inline_data"]["data"]), b"\x00\x00\x00 ftypmp4 fake video")
        self.assertIn("GTA 6 glitch", self.last_prompt)
        self.assertEqual(igreplies.get_memory(self.conn, "R1")["source"], "gemini")

    def test_a_reel_waiting_for_its_retry_doesnt_hold_up_the_next(self):
        """16 Dec 2026: Gemini failed on one reel; while it waited its hour, it took the run's one watch, so the next
        reel's reply went out 1h45m late."""
        self.media[0]["caption"] = "GTA 6 mein ek aur glitch 😂 Jason dumbbell pe khada"
        self.media.insert(1, {"id": "R2", "caption": "GTA 6 ka naya trailer breakdown", "media_product_type": "REELS",
                              "media_type": "VIDEO", "permalink": "https://www.instagram.com/reel/R2/",
                              "timestamp": stamp(NOW - DAY), "comments_count": 1})
        self.comments["R2"] = [cmt("d1", "601", "neha", "Trailer mein Lucia kahan thi?", ago=800)]
        ok = self.gemini
        self.gemini_fail = True

        def gemini(call):
            if self.gemini_fail:
                self.gemini_fail = False
                return net.Response(503, b'{"error": {"message": "high demand"}}')
            return ok(call)
        self.net.on("generativelanguage.googleapis.com", gemini)
        self.go()
        self.go(now=NOW + 3600)                  # R1's watch fails: it waits an hour
        self.go(now=NOW + 3900)                  # R2 is watched now, not after R1's hour
        self.assertEqual(self.rows()["d1"]["state"], "posted")

    def test_vidurs_own_post_uses_what_it_was_made_from(self):
        self.conn.execute("INSERT INTO ig_posts (draft_id, account, slot_at, kind, story, media_id, made) VALUES "
                          "(1, 'allthings', ?, 'box office', 'Ramayana overseas', 'R1', ?)",
                          (NOW, json.dumps({"answer": {"headline": "Ramayana crosses $50 million overseas",
                                                       "line": "In 11 days"}, "photo_url": "https://x/y.jpg",
                                            "facts": "STORY: Ramayana's overseas collection"})))
        self.conn.commit()
        self.go()
        self.go(now=NOW + 3600)
        self.assertIn("Ramayana crosses $50 million overseas", self.last_prompt)
        self.assertNotIn("https://x/y.jpg", self.last_prompt)
        self.assertEqual(igreplies.get_memory(self.conn, "R1")["source"], "vidur")

    def test_match_clip_needs_a_clear_lead(self):
        vid, ranges, score = igreplies.match_clip(self.conn, "Thor ki asli maa kaun hai? ⚡ Marvel comics ka ye fact")
        self.assertEqual((vid, ranges), ("vidTHOR0001", [[0.4, 20.5]]))
        self.assertEqual(igreplies.match_clip(self.conn, "GTA 6 mein bike mein aag lag gayi")[0], None)

    # --- conversations and checks -------------------------------------------------------------------------------------

    def test_one_follow_up_when_the_same_person_answers(self):
        self.go()
        self.go(now=NOW + 3600)
        self.comments["R1"][0] = cmt("c1", "501", "asha_k", "Bhai Thor ki maa to Frigga thi na?", replies=[
            cmt("RE1", "77", "allthings.in", self.posted[0][1], ago=-3600),
            cmt("c1b", "501", "asha_k", "Achha! Gaea kaun hai fir?", ago=-4000)])
        self.media[0]["comments_count"] = 6
        self.go(now=NOW + 2 * 3600)
        row = self.rows()["c1b"]
        self.assertEqual((row["state"], row["round"], row["thread_id"]), ("planned", 2, "c1"))
        self.go(now=NOW + 3 * 3600)
        self.assertEqual(self.posted[-1][0], "c1")
        self.assertIn("This thread so far", self.last_prompt)

    def test_a_reply_instagram_removed_stops_the_account_until_midnight(self):
        self.go()
        self.go(now=NOW + 3600)
        self.gone_replies.add("RE1")
        self.go(now=NOW + 3600 + 700)
        out = self.go(now=NOW + 3600 + 1400)
        self.assertEqual(self.rows()["c1"]["state"], "hidden")
        self.assertTrue(any("stop until midnight" in m for m in out))
        self.assertGreater(db.get_meta(self.conn, igreplies.META)["allthings"]["paused_until"], NOW + 3600)

    def test_off_in_settings_or_for_the_account(self):
        self.assertEqual(igreplies.run(settings(on=False), self.conn, pool(self.conn), None, NOW), [])
        self.assertIn("off for @allthings.in", igreplies.command(self.s, self.conn, "off allthings", NOW))
        self.go()
        self.assertEqual(self.reads, [])
        self.assertIn("off (/igreplies on allthings)", igreplies.command(self.s, self.conn, "", NOW))

    def test_the_settings_check(self):
        from vidur import settings as settings_mod
        bad = settings_mod.check({"instagram_replies": {"on": "yes", "post_days": 40, "delay_minutes": [60]}})
        self.assertTrue(any("instagram_replies.on" in p for p in bad))
        self.assertTrue(any("instagram_replies.post_days" in p for p in bad))
        self.assertTrue(any("instagram_replies.delay_minutes" in p for p in bad))

    def test_the_instagram_checks_refuse_what_sounds_made(self):
        """The 15 Dec 2026 laptop trial: long dashes, an invented guide or bio, and a swear word are refused (the
        writer tries again); a stock opening or a promise is no longer refused here: needs_ok() sends it to him."""
        ok, _ = igreplies.ig_check("Ye Berserk hai — Black Swordsman arc", "caption")
        self.assertEqual(ok, "Ye Berserk hai, Black Swordsman arc")
        for bad in ("Exact details guide mein check kar sakte ho", "Check the link in my bio"):
            self.assertIsNone(igreplies.ig_check(bad, "The reel's caption: \"Oracle free server\"")[0], bad)
        self.assertEqual(igreplies.ig_check("Haan, guide caption mein hai", "Comment GUIDE for the guide")[1], "")
        self.assertEqual(igreplies.ig_check("Totally agree, Darcy brings smarts", "x")[1], "")

    def test_what_speaks_for_him_needs_his_ok_unless_his_post_shows_it(self):
        """His rule, 16 Dec 2026: a promise always; a side taken or a stock opening only when the reply isn't built
        on his post ("if you have make something from the video and then it start with totally agree ... fine")."""
        ctx = "The creator's own lines in it:\nAur ye hai Darcy Lewis. My favorite yaar. Ek beauty bhi hona chahiye."
        needs = igreplies.needs_ok
        self.assertIn("promises", needs("Part 2 jaldi aayega bhai", "none", "", ctx))
        self.assertIn("side", needs("Totally agree, Darcy is the best", "agree", "", ctx))
        self.assertIn("side", needs("Haan Darcy best hai", "agree", "Thor is my favourite", ctx))     # not in the post
        self.assertEqual(needs("Totally agree, Darcy meri favourite hai", "agree", "Darcy Lewis. My favorite yaar", ctx),
                         "")
        self.assertIn("stock", needs("Thanks for watching bhai, mazaa aaya?", "none", "", ctx))
        self.assertEqual(needs("Haha, Darcy ka vibe hi alag hai", "none", "", ctx), "")
        self.assertEqual(igreplies.opening_cut("Totally agree, Darcy meri favourite hai isliye team mein li"),
                         "Darcy meri favourite hai isliye team mein li")
        self.assertEqual(igreplies.opening_cut("Haha, Wanda is wild"), "")
        # 16 Dec trial: religion or politics with a side always waits, even with his words behind it.
        after = "Mere hisaab se jaha par hamaara belief hota hai, ham marne ke baad vahaan jaate honge."
        self.assertIn("religion", needs("Haha, samajh raha hoon, philosophy bhi mazedaar hai na?", "none", "", after,
                                         "Bhai religion pe video mat banao, controversy hogi"))
        self.assertIn("caption", needs("I was on the free tier, not pay as you go", "none", "", "caption",
                                       "Were you on pay as you go tier?", "caption"))
        self.assertEqual(needs("Thank you bhai, mazaa aaya 🙏", "none", "", "caption", "Mast video bhai 🔥", "caption"), "")
        self.assertIn("religion", needs("Arre, belief hi decide karta hai, afterlife zaroor hoti hai", "disagree",
                                         "jaha par hamaara belief hota hai", after,
                                         "Mere hisaab se afterlife hota hi nahi"))

    def test_hinglish_promises_are_caught(self):
        """16 Dec 2026 trial: "jaise hi ready hoga, zarur post karunga" nearly went out for him."""
        for t in ("jaise hi ready hoga, zarur post karunga", "Part 2 bhi aayega bhai", "Video bana dunga",
                  "Next video mein dekhna", "Coming soon!",
                  "jaise hi plan banega batata hu", "aise topics future mein explore karenge shayad",
                  "Appreciate the support, bro! Will keep building more crazy teams for you."):
            self.assertIn("promises", igreplies.needs_ok(t, "none", "", "x"), t)
        for t in ("Dekhenge kaun jeetega, bas ticket book kar lo, maza aayega!", "Maine bata diya tha video mein"):
            self.assertNotIn("promises", igreplies.needs_ok(t, "none", "", "x"), t)

    def test_a_question_about_what_comes_next_is_his(self):
        for c in ("Part 2 kab aayega is theory ka?", "next video kab?", "When will you upload the full one?"):
            self.assertIn("comes next", igreplies.needs_ok("Abhi koi date nahi hai 😄", "none", "", "x", c), c)
        self.assertEqual(igreplies.needs_ok("Haha, Darcy ka vibe alag hai", "none", "", "x", "darcy is underrated frr"), "")

    def test_a_side_on_a_post_about_religion_waits_even_with_his_words(self):
        """The third fresh review: the afterlife reel and the Aurangzeb joke are his call, even when his lines speak."""
        ctx = "His lines: mere hisaab se afterlife mein jaha hamaara belief hai wahan jaate hain, soul omnipresent hai"
        self.assertIn("religion", igreplies.needs_ok("Mere hisaab se soul omnipresent hai, Tony bhi ja sakta hai", "disagree",
                                                     "soul omnipresent hai", ctx, "ye sab bakwas theory hai"))
        self.assertIn("religion", igreplies.needs_ok("Haan yaar, bilkul 😂", "agree", "", "x",
                                                     "Aurangzeb aur Mughal shasak ne kiya kardiya bhai 😅"))

    def test_praise_gets_thanks_and_comparisons_need_his_words(self):
        """The second fresh review, 16 Dec 2026: "Great video bro, keep it up!" answered about Wanda; "Darcy over
        Black Widow?" answered with "Black Widow's still a legend"."""
        needs = igreplies.needs_ok
        self.assertIn("praise", needs("Wanda's definitely the ace for Team Doom 😄", "none", "", "x",
                                      "Great video bro, keep it up!"))
        self.assertEqual(needs("Thanks bhai, means a lot 🙏", "none", "", "x", "Great video bro, keep it up!"), "")
        self.assertEqual(needs("Haan, Duat ka vibe alag hi level ka tha! 😎", "none", "", "x",
                               "Moon Knight ka Duat wala scene mast tha"), "")
        ctx = "His lines: Darcy Lewis my favorite yaar, brain hai to beauty bhi honi chahiye"
        self.assertIn("compare", needs("Black Widow's still a legend though!", "none", "", ctx,
                                       "Darcy over Black Widow? seriously bro"))
        self.assertEqual(needs("Darcy meri favorite hai, brain aur beauty dono 😄", "none",
                               "Darcy Lewis my favorite yaar", ctx, "Darcy over Black Widow? seriously bro"), "")

    def test_a_followers_short_hinglish_comment_is_hinglish(self):
        for text in ("Jane aur Tony mil jaayenge, mast theory 🔥", "Mere her week 550 rupees charge ho rhe the card se",
                     "Hyderabad wale me bhi nahi ho raha h mera"):
            self.assertEqual(igreplies.comment_lang(text), "hinglish", text)
        for text in ("Were you on pay as you go tier?", "Great video bro, keep it up!", "darcy is underrated frr"):
            self.assertEqual(igreplies.comment_lang(text), "en", text)

    def test_no_cut_button_when_the_cut_still_promises(self):
        self._alerts()
        self.asked = fake_groq(self.net, lambda system, prompt: {
            "reply": "Thanks for watching bhai, part 2 jaldi aayega 😊", "side": "none", "from": ""})
        self.go()
        self.go(now=NOW + 3600)
        row = self.rows()["c1"]
        self.assertEqual((row["state"], row["cut"]), ("asking", None))
        card = [b for m, b in self.tg if m == "sendMessage"][-1]
        datas = [b["callback_data"] for r in card["reply_markup"]["inline_keyboard"] for b in r]
        self.assertNotIn("ir:cut:c1", datas)

    # --- his alerts bot (1.20.0) ------------------------------------------------------------------------------------

    def _alerts(self):
        from unittest import mock
        env = mock.patch.dict("os.environ", {"TELEGRAM_BOT_TOKEN_FOR_ALERT": "123:ABCsecret", "TELEGRAM_HOME_CHANNEL": "999",
                                             "TELEGRAM_ALLOWED_USERS": "999"})
        env.start()
        self.addCleanup(env.stop)
        self.tg, self.updates = [], []

        def telegram(call):
            method = call["url"].rsplit("/", 1)[1]
            body = json.loads(call["body"] or b"{}")
            self.tg.append((method, body))
            if method == "getUpdates":
                got, self.updates = self.updates, []
                return self.json({"ok": True, "result": got})
            return self.json({"ok": True, "result": {"message_id": 40 + len(self.tg)} if method == "sendMessage"
                              else True})
        self.net.on("api.telegram.org", telegram)

    def _speaks_for_him(self, system, prompt):
        self.last_prompt = prompt
        return {"reply": "Totally agree, Thor ki maa sabse best hai!", "side": "agree", "from": ""}

    def test_a_reply_that_speaks_for_him_waits_for_his_tap(self):
        self._alerts()
        self.asked = fake_groq(self.net, self._speaks_for_him)
        self.go()
        self.go(now=NOW + 3600)
        row = self.rows()["c1"]
        self.assertEqual(row["state"], "asking")
        self.assertEqual(self.posted, [])                                 # nothing went out
        self.assertEqual(row["cut"], "Thor ki maa sabse best hai!")
        self.assertEqual(len(json.loads(row["drafts"])), 3)              # every try is kept
        card = [b for m, b in self.tg if m == "sendMessage"][-1]
        self.assertIn("needs your OK", card["text"])
        self.assertIn("Bhai Thor ki maa to Frigga thi na?", card["text"])
        datas = [b["callback_data"] for r in card["reply_markup"]["inline_keyboard"] for b in r]
        self.assertEqual(datas, ["ir:ok:c1", "ir:cut:c1", "ir:own:c1", "ir:skip:c1"])
        self.assertEqual(row["asked_msg"], 41 + [m for m, _ in self.tg].index("sendMessage"))
        self.assertNotIn("ABCsecret", json.dumps(self.tg))
        # His tap ✂: the reply without the opening goes out at the next run.
        from vidur import important
        self.updates = [{"update_id": 5, "callback_query": {"id": "q1", "from": {"id": 999}, "data": "ir:cut:c1",
                                                            "message": {"message_id": 41, "chat": {"id": 999}}}}]
        self.assertEqual(important.poll(self.s, self.conn, None, NOW + 3700), 1)
        self.assertEqual(self.rows()["c1"]["state"], "approved")
        self.go(now=NOW + 3800)
        self.assertEqual(self.posted, [("c1", "@asha_k Thor ki maa sabse best hai!")])
        self.assertEqual(db.get_meta(self.conn, important.OFFSET), 6)

    def test_his_own_words_and_only_his_taps(self):
        self._alerts()
        self.asked = fake_groq(self.net, self._speaks_for_him)
        self.go()
        self.go(now=NOW + 3600)
        from vidur import important
        stranger = {"update_id": 1, "callback_query": {"id": "q0", "from": {"id": 5}, "data": "ir:ok:c1",
                                                       "message": {"message_id": 41, "chat": {"id": 5}}}}
        own = {"update_id": 2, "callback_query": {"id": "q1", "from": {"id": 999}, "data": "ir:own:c1",
                                                  "message": {"message_id": 41, "chat": {"id": 999}}}}
        words = {"update_id": 3, "message": {"message_id": 50, "from": {"id": 999}, "chat": {"id": 999},
                                             "text": "Frigga ne paala, par asli maa Gaea hai 😄"}}
        self.updates = [stranger, own, words]
        important.poll(self.s, self.conn, None, NOW + 3700)
        self.assertEqual(self.rows()["c1"]["reply"], "Frigga ne paala, par asli maa Gaea hai 😄")
        self.go(now=NOW + 3800)
        self.assertEqual(self.posted, [("c1", "@asha_k Frigga ne paala, par asli maa Gaea hai 😄")])

    def test_the_auto_dm_buttons_work_on_the_alerts_bot(self):
        """17 Dec 2026: the warning before a quiet day stops an auto-DM, and the stop, come to his alerts bot."""
        self._alerts()
        from vidur import important
        db.set_meta(self.conn, "autodm_jobs", {"thor": {"account": "allthings", "post":
                                                         "https://www.instagram.com/reel/R1/", "media_id": "R1",
                                                         "source": "chat", "message": "hi", "texts": "default"}})
        autodm.switch(self.conn, "thor", True, NOW - 22 * 3600)

        def tap(n, data, who=999):
            return {"update_id": n, "callback_query": {"id": f"q{n}", "from": {"id": who}, "data": data,
                                                        "message": {"message_id": 41, "chat": {"id": who}}}}
        self.updates = [tap(1, "vd:ak:thor", who=5), tap(2, "vd:ok"), tap(3, "vd:dp:3")]
        important.poll(self.s, self.conn, None, NOW)
        self.assertNotIn("kept", autodm.state(self.conn, "thor"), "a stranger's tap does nothing")
        answers = [b.get("text", "") for m, b in self.tg if m == "answerCallbackQuery"]
        self.assertEqual(answers, ["Only the owner's taps count.", "", "Use this button in Vidur's chat."])
        self.tg.clear()
        self.updates = [tap(4, "vd:ak:thor")]
        important.poll(self.s, self.conn, None, NOW)
        self.assertEqual(autodm.state(self.conn, "thor")["kept"], NOW)
        edits = [b for m, b in self.tg if m == "editMessageReplyMarkup"]
        self.assertEqual(edits[0]["reply_markup"]["inline_keyboard"][0][0]["text"], "✅ 'thor' on for another day")
        self.tg.clear()
        self.updates = [tap(5, "vd:ai:thor")]                 # Details: the status card comes in this chat
        important.poll(self.s, self.conn, None, NOW)
        self.assertTrue(any(m == "sendMessage" and "thor" in b["text"] for m, b in self.tg))
        self.assertNotIn("ABCsecret", json.dumps(self.tg))

    def test_a_card_he_leaves_for_a_day_is_skipped(self):
        self._alerts()
        self.asked = fake_groq(self.net, self._speaks_for_him)
        self.go()
        self.go(now=NOW + 3600)
        self.go(now=NOW + 3600 + DAY + 60)
        self.assertEqual(self.rows()["c1"]["state"], "skipped")
        self.assertEqual(self.posted, [])

    def test_without_the_alerts_bot_the_reply_waits_and_failures_go_the_old_way(self):
        from vidur import important
        self.asked = fake_groq(self.net, self._speaks_for_him)
        self.go()
        self.go(now=NOW + 3600)
        self.assertEqual(self.rows()["c1"]["state"], "asking")
        self.assertIsNone(self.rows()["c1"]["asked_msg"])
        self.assertEqual(important.route(self.s, "Vidur · something failed", environ={}), "Vidur · something failed")

    def test_meta_usage_headers_are_kept(self):
        h = {"X-App-Usage": json.dumps({"call_count": 12, "total_time": 30, "total_cputime": 5}),
             "X-Business-Use-Case-Usage": json.dumps({"17841": [{"type": "instagram", "call_count": 4,
                                                                 "total_time": 2, "total_cputime": 1,
                                                                 "estimated_time_to_regain_access": 0}]})}
        instagram.note_usage(self.conn, self.s, h, NOW)
        instagram.note_usage(self.conn, self.s, {"X-App-Usage": json.dumps({"call_count": 8})}, NOW + 60)
        line = instagram.usage_line(self.s, self.conn, NOW + 60)
        self.assertIn("the app 8% of its hourly limit", line)
        self.assertIn("highest today: app 30%, account 4%", line)

    def test_old_transcript_copies_are_taken_in_again_and_keep_their_notes(self):
        import os
        import tempfile
        from vidur import videomemory
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "vidTHOR0001.json")
            with open(f, "w") as out:
                json.dump({"video_id": "vidTHOR0001", "title": "Marvel Ke Bhagwan", "transcript": TRANSCRIPT,
                           "clips": CLIPS}, out)
            old = [{k: v for k, v in c.items() if k not in ("instagram_caption", "hook")} for c in CLIPS]
            self.conn.execute("UPDATE video_memory SET clips = ?, file_mtime = ? WHERE video_id = 'vidTHOR0001'",
                              (json.dumps(old), int(os.stat(f).st_mtime)))
            self.conn.commit()
            self.assertEqual(videomemory.import_folder(self.conn, d, NOW), 1)
            row = videomemory.get(self.conn, "vidTHOR0001")
            self.assertIn("instagram_caption", json.loads(row["clips"])[0])
            self.assertEqual(row["card"], "SUMMARY: Marvel's gods.")             # same transcript: notes kept
            self.assertEqual(videomemory.import_folder(self.conn, d, NOW), 0)
