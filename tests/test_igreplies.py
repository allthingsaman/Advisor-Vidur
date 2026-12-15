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
        """The 15 Dec 2026 laptop trial: stock openings, long dashes, promises of news, an invented guide or bio, and
        a swear word quoted from a meme."""
        ok, _ = igreplies.ig_check("Ye Berserk hai — Black Swordsman arc", "caption")
        self.assertEqual(ok, "Ye Berserk hai, Black Swordsman arc")
        for bad in ("Totally agree, Darcy brings smarts", "Haha, love the enthusiasm!", "Hang in there, keep trying",
                    "Price aate hi hum batayenge!", "Exact details guide mein check kar sakte ho",
                    "Check the link in my bio"):
            self.assertIsNone(igreplies.ig_check(bad, "The reel's caption: \"Oracle free server\"")[0], bad)
        self.assertEqual(igreplies.ig_check("Haan, guide caption mein hai", "Comment GUIDE for the guide")[1], "")
