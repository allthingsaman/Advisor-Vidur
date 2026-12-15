"""Replies to the comments on his videos (Vidur 1.8.0): the video memory (ClipKaro first, then Gemini watching, then
captions), sorting, writing in the comment's language, posting as "@handle reply", hiding abuse, conversations of at
most two replies, the check that a reply is there for everyone, and the sign-in with the reply permission."""
import json
import os
import random
import tempfile
import unittest
import urllib.parse
from pathlib import Path
from unittest import mock

from vidur import connections, db, net, transcripts, videomemory
from vidur.publish import ytreplies

from .helpers import DAY, NOW, OWN, Base, fake_groq, iso, niche_settings, pool, seed_niche, seed_video
from .test_connections import ENV as OAUTH_ENV, REFRESH, FakeGoogle, asker

LONG, SHORT, OTHER = "vidLONG0001", "vidSHORT001", "vidOTHER001"
TRANSCRIPT = "\n".join([
    "[0.40-6.20] To aaj main aapko bataunga ki biryani mein kesar kab daalna chahiye.",
    "[6.30-12.00] Sabse badi galti log ye karte hain ki chawal pehle hi pura paka dete hain.",
    "[12.10-20.50] Dum pe rakhne se pehle kesar wala doodh upar se daalo, mix mat karo.",
    "[20.60-30.00] Aur haan, Lucknowi biryani mein aloo nahi hota, wo Kolkata wali mein hota hai.",
    "[30.10-41.00] Comment karke batao tumhe kaunsi biryani pasand hai, Hyderabadi ya Lucknowi."])


def replies_settings(**over):
    s = niche_settings()
    s.data["youtube_replies"] = {**s.data["youtube_replies"], "on": True, **over}
    return s


def thread(tid, text, author="UCviewerAAAAAAAAAAAAAAAA", handle="@rahul_gamer", ago=600, video=LONG, replies=()):
    return {"id": tid, "snippet": {"videoId": video, "totalReplyCount": len(replies), "topLevelComment": {
        "id": tid, "snippet": {"textOriginal": text, "authorDisplayName": handle, "authorChannelId": {"value": author},
                               "publishedAt": iso(NOW - ago), "videoId": video}}},
            "replies": {"comments": list(replies)}}


def reply_comment(cid, parent, text, author, at, handle="@someone"):
    return {"id": cid, "snippet": {"parentId": parent, "textOriginal": text, "authorDisplayName": handle,
                                   "authorChannelId": {"value": author}, "publishedAt": iso(at)}}


class FakeYouTube:
    """YouTube's Data API for these tests: threads, comments, posting, hiding, videos and captions."""

    def __init__(self, fake_net):
        self.threads: list[dict] = []
        self.replies: dict[str, list[dict]] = {}
        self.posted: list[dict] = []
        self.held: list[str] = []
        self.hide_posts = False
        self.videos = {LONG: ("Biryani Ki Kahani", "The full story of biryani", 420),
                       SHORT: ("Kesar Kab Daale? #shorts", "Full video: https://youtu.be/" + LONG, 45),
                       OTHER: ("Ek Aur Video", "", 300)}
        self.captions = None
        self.refuse_post = None
        fake_net.on("www.googleapis.com/youtube/v3/", self)

    @staticmethod
    def _json(obj, status=200):
        return net.Response(status, json.dumps(obj).encode())

    def _all(self):
        for t in self.threads:
            yield t["snippet"]["topLevelComment"]
            yield from self.replies.get(t["id"], [])

    def __call__(self, call):
        path = urllib.parse.urlsplit(call["url"]).path.split("/youtube/v3/")[1]
        q = call["query"]
        if path == "commentThreads" and "id" in q:
            return self._json({"items": [{"id": t["id"], "snippet": {"totalReplyCount": len(self.replies.get(
                t["id"], []))}} for t in self.threads if t["id"] in q["id"].split(",")]})
        if path == "commentThreads":
            assert q["allThreadsRelatedToChannelId"] == OWN and q["order"] == "time"
            items = sorted(self.threads, key=lambda t: t["snippet"]["topLevelComment"]["snippet"]["publishedAt"],
                           reverse=True)
            return self._json({"items": items})
        if path == "comments" and call["method"] == "POST":
            if self.refuse_post:
                return self._json({"error": {"code": 403, "errors": [{"reason": self.refuse_post}]}}, 403)
            assert call["headers"]["Authorization"].startswith("Bearer ")
            sn = json.loads(call["body"])["snippet"]
            rid = f"reply{len(self.posted) + 1}"
            self.posted.append({"id": rid, **sn})
            if not self.hide_posts:
                self.replies.setdefault(sn["parentId"], []).append(
                    reply_comment(rid, sn["parentId"], sn["textOriginal"], OWN, NOW))
            return self._json({"id": rid, "snippet": sn})
        if path == "comments" and "parentId" in q:
            return self._json({"items": self.replies.get(q["parentId"], [])})
        if path == "comments":
            return self._json({"items": [c for c in self._all() if c["id"] == q["id"]]})
        if path == "comments/setModerationStatus":
            assert q["moderationStatus"] == "heldForReview"
            self.held.append(q["id"])
            self.threads = [t for t in self.threads if t["id"] != q["id"]]
            return net.Response(204, b"")
        if path == "videos":
            return self._json({"items": [{"id": v, "snippet": {"title": self.videos[v][0], "description":
                                          self.videos[v][1], "channelId": OWN, "channelTitle": "Riya Cooks"},
                                          "contentDetails": {"duration": f"PT{self.videos[v][2]}S"}}
                                         for v in q["id"].split(",") if v in self.videos]})
        if path == "captions":
            return self._json({"items": [{"id": "cap1", "snippet": {"trackKind": "asr", "language": "hi",
                                                                    "status": "serving"}}] if self.captions else []})
        if path.startswith("captions/"):
            return net.Response(200, self.captions.encode())
        raise AssertionError(f"unexpected YouTube call {path}")


class FakeGemini:
    """Gemini: watching a video (a YouTube link in the request) or writing a card from a transcript."""

    def __init__(self, fake_net):
        self.watched: list[str] = []
        self.cards: list[str] = []
        self.refuse_watch = False
        fake_net.on("generativelanguage.googleapis.com", self)

    def __call__(self, call):
        body = json.loads(call["body"])
        parts = body["contents"][0]["parts"]
        link = next((p["file_data"]["file_uri"] for p in parts if "file_data" in p), None)
        if link:
            self.watched.append(link)
            if self.refuse_watch:
                return net.Response(400, json.dumps({"error": {"message": "video not available"}}).encode())
            text = ("SUMMARY: A recipe video.\nPOINTS:\n- 00:10 the secret is slow cooking\n"
                    "ON SCREEN:\nA copper handi of biryani on a clay stove.\n"
                    "SPOKEN:\nSlow cooking hi asli raaz hai.")
        else:
            self.cards.append(parts[0]["text"])
            text = "SUMMARY: When to add saffron to biryani.\nPOINTS:\n- 00:12 saffron milk on top before dum"
        return net.Response(200, json.dumps({"candidates": [{"content": {"parts": [{"text": text}]}}],
                                             "usageMetadata": {"totalTokenCount": 500}}).encode())


CARDS: list[str] = []         # what Groq was given to write a video's card from (1.8.5: never Gemini for words)


def writer(system, prompt):
    """The pretend reply writer: answers in the language the system rule asks for. A card from a transcript too."""
    if "memory card" in system:
        CARDS.append(prompt)
        return "SUMMARY: When to add saffron to biryani.\nPOINTS:\n- 00:12 saffron milk on top before dum"
    comment = prompt.rsplit('The comment: "', 1)[1]
    if "Hindi (Devanagari)" in system:
        return {"reply": "हाँ, दम से पहले केसर वाला दूध ऊपर से डालो, मिलाना नहीं!"}
    if "Hinglish" in system and "English letters only" in system:
        if "doodh garam" in comment:
            return {"reply": "Halka garam doodh best rehta hai, kesar ka rang achha chhodta hai!"}
        return {"reply": "Haan, dum se pehle kesar wala doodh upar se daalo, mix mat karna!"}
    if "buy followers" in comment:
        return {"reply": "SKIP", "why": "spam"}
    return {"reply": f"Saffron milk goes on top just before dum, no mixing. Try it! ({len(comment)})"}


class Base2(Base):
    def setUp(self):
        super().setUp()
        seed_niche(self.conn)
        seed_video(self.conn, LONG, OWN, kind="long", age_days=1, title="Biryani Ki Kahani")
        seed_video(self.conn, SHORT, OWN, kind="short", age_days=0.5, title="Kesar Kab Daale? #shorts")
        seed_video(self.conn, OTHER, OWN, kind="long", age_days=3, title="Ek Aur Video")
        self.conn.commit()
        self.yt = FakeYouTube(self.net)
        self.gemini = FakeGemini(self.net)
        self.google = FakeGoogle(self.net)
        self.asked = fake_groq(self.net, writer)
        CARDS.clear()
        self.pool = pool(self.conn)
        self.home = Path(tempfile.mkdtemp())
        env = mock.patch.dict(os.environ, OAUTH_ENV)
        env.start()
        self.addCleanup(env.stop)

    def sign_in(self, scopes=True):
        self.passes.data[OWN] = REFRESH
        db.set_meta(self.conn, f"connection:youtube:{OWN}", {"since": NOW - DAY, "name": "Riya Cooks", "scopes": (
            [*connections.SCOPES, connections.REPLY_SCOPE] if scopes else list(connections.SCOPES))})
        self.conn.commit()

    def clipkaro(self, vid=LONG, clips=None):
        folder = self.home / "transcripts"
        folder.mkdir(exist_ok=True)
        (folder / f"{vid}.json").write_text(json.dumps({
            "video_id": vid, "title": "Biryani Ki Kahani", "channel": "Riya Cooks", "transcript": TRANSCRIPT,
            "clips": clips if clips is not None else [{"title": "Kesar Kab Daale", "youtube_title": "Kesar Kab Daale?",
                                                       "ranges": [[0.0, 20.0]]}]}))

    def go(self, s=None, now=NOW, seed=1):
        return ytreplies.run(s or replies_settings(), self.conn, self.pool, self.home, now, random.Random(seed))

    def row(self, cid):
        r = self.conn.execute("SELECT * FROM yt_replies WHERE comment_id = ?", (cid,)).fetchone()
        return dict(r) if r else None


class Checks(unittest.TestCase):
    def test_what_a_reply_may_say(self):
        ok, _ = ytreplies.check("Haan bhai, dum se pehle kesar daalo!", "hinglish", [])
        self.assertEqual(ok, "Haan bhai, dum se pehle kesar daalo!")
        self.assertEqual(ytreplies.check("@rahul Great question, it's at the end.", "en", [])[0],
                         "Great question, it's at the end.", "a handle the AI added anyway is taken off")
        for reply, lang_, why in (("Watch it at youtube.com/xyz", "en", "link"), ("Ask @priya about it", "en", "@"),
                                  ("Next video on 12 Jan!", "en", "date"), ("Only ₹99 on my site", "en", "price"),
                                  ("Haan bhai, kesar pehle daalo", "en", "Hinglish"),
                                  ("Yes, add it before dum", "hi", "Hindi letters"),
                                  ("हाँ, पहले डालो", "hinglish", "Hindi letters for"), ("x" * 201, "en", "longer"),
                                  ("SKIP", "en", "skip")):
            got, problem = ytreplies.check(reply, lang_, [])
            self.assertIsNone(got, reply)
        self.assertIsNone(ytreplies.check("Saffron goes on top before dum!", "en",
                                          ["@amit Saffron goes on top before dum!!"])[0], "never the same reply twice")

    def test_sorting_and_handles(self):
        self.assertEqual(ytreplies.judge("Bhai kesar kab daalna hai?"), ("planned", ""))
        self.assertEqual(ytreplies.judge("madarchod video")[0], "abuse")
        self.assertEqual(ytreplies.judge("my recipes at tadka.example.com")[0], "skipped")
        self.assertEqual(ytreplies.judge("sub4sub anyone?"), ("skipped", "self-promotion"))
        self.assertEqual(ytreplies.good_handle("@rahul_gamer"), "@rahul_gamer")
        self.assertEqual(ytreplies.good_handle("Rahul Kumar"), "", "an old account's name, not a handle")
        self.assertEqual(ytreplies.good_handle("@www.freecoins.com"), "")
        self.assertEqual(ytreplies.who("UCx"), ytreplies.who("UCx"))
        self.assertNotIn("UCx", ytreplies.who("UCx"))


class ClipKaroFiles(unittest.TestCase):
    def test_only_his_channels_and_only_what_changed(self):
        root = Path(tempfile.mkdtemp())
        out = root / "packed"
        for name, channel in (("biryani-ki-kahani-vidLONG0001", "Riya Cooks"), ("someone-elses-podcast-vidOTHER001",
                                                                                  "Other Show"), ("zz-parttest", "Riya Cooks")):
            (root / "output" / name / "transcript").mkdir(parents=True)
            (root / "output" / name / "transcript" / "transcript.txt").write_text(
                f"# Biryani Ki Kahani\n# channel: {channel}\n# duration: 7:00.0\n# language: hinglish  (Hindi in "
                f"English letters)\n# format: [start-end] text\n\n{TRANSCRIPT}\n")
        (root / "output" / "biryani-ki-kahani-vidLONG0001" / "clips.json").write_text(json.dumps({"clips": [
            {"title": "Kesar Kab Daale", "ranges": [[0.4, 20.5]], "post": {"youtube": {"title": "Kesar Kab Daale?"}}}]}))
        written, total = transcripts.scan(root / "output", out, ["Riya Cooks", "Riya Anime"])
        self.assertEqual((written, total), (["vidLONG0001"], 1), "another creator's video and a test folder stay out")
        data = json.loads((out / "vidLONG0001.json").read_text())
        self.assertEqual((data["title"], data["channel"], data["language"]), ("Biryani Ki Kahani", "Riya Cooks",
                                                                              "hinglish"))
        self.assertEqual(data["clips"], [{"title": "Kesar Kab Daale", "youtube_title": "Kesar Kab Daale?",
                                          "instagram_caption": "", "hook": "", "ranges": [[0.4, 20.5]]}])
        self.assertTrue(data["transcript"].startswith("[0.40-6.20] To aaj"))
        self.assertEqual(transcripts.scan(root / "output", out, ["Riya Cooks"]), ([], 1), "unchanged: not written again")


class Memory(Base2):
    def test_clipkaro_comes_first_and_a_short_gets_its_own_words(self):
        self.clipkaro()
        self.assertEqual(videomemory.import_folder(self.conn, self.home / "transcripts"), 1)
        self.assertEqual(videomemory.import_folder(self.conn, self.home / "transcripts"), 0, "only new files")
        long_ = videomemory.ensure(replies_settings(), self.conn, self.pool, self.home, LONG, NOW)
        self.assertEqual((long_["source"], self.gemini.watched), ("clipkaro", []), "no watching: the transcript is there")
        self.assertIn("saffron", long_["card"])
        self.assertIn("kesar wala doodh", CARDS[0], "the card is made from the transcript, by Groq")
        self.assertEqual(self.gemini.cards, [], "never Gemini when the words are there (his word, 6 Dec 2026)")
        short = videomemory.ensure(replies_settings(), self.conn, self.pool, self.home, SHORT, NOW)
        self.assertEqual((short["source"], short["parent_id"]), ("clipkaro-part", LONG), "the link in its description")
        self.assertIn("chawal pehle hi pura paka", short["card"])
        self.assertNotIn("Lucknowi", short["card"], "only the clip's own part, 0 to 20 seconds")

    def test_a_short_is_found_by_its_title_without_a_link(self):
        self.clipkaro()
        videomemory.import_folder(self.conn, self.home / "transcripts")
        self.assertEqual(videomemory.find_parent(self.conn, SHORT, "Kesar Kab Daale? 🔥 #shorts #biryani", ""),
                         (LONG, [[0.0, 20.0]]))
        self.assertEqual(videomemory.find_parent(self.conn, SHORT, "Something Else Entirely", ""), (None, None))

    def test_captions_come_before_gemini_and_gemini_watches_only_a_video_with_no_words(self):
        got = videomemory.ensure(replies_settings(), self.conn, self.pool, self.home, OTHER, NOW)
        self.assertEqual(got["source"], "gemini", "no transcript and no captions (no sign-in): Gemini watches")
        self.assertEqual(self.gemini.watched, [f"https://www.youtube.com/watch?v={OTHER}"])
        self.assertTrue(got["card"].startswith("SUMMARY: A recipe video."))
        self.assertEqual(got["transcript"], "Slow cooking hi asli raaz hai.")
        self.conn.execute("DELETE FROM video_memory")
        self.gemini.refuse_watch = True
        self.yt.captions = "1\n00:00:01,000 --> 00:00:04,500\nbiryani ka asli raaz\n\n2\n00:00:05,000 --> 00:00:07,000\ndum"
        self.assertIsNone(videomemory.ensure(replies_settings(), self.conn, self.pool, self.home, OTHER, NOW),
                          "captions need the sign-in with the reply permission")
        self.assertIn("Gemini: HTTP 400", videomemory.get(self.conn, OTHER)["problem"])
        self.assertIsNone(videomemory.ensure(replies_settings(), self.conn, self.pool, self.home, OTHER, NOW + 60),
                          "not tried again for an hour")
        self.sign_in()
        got = videomemory.ensure(replies_settings(), self.conn, self.pool, self.home, OTHER, NOW + 3601)
        self.assertEqual(got["source"], "captions")
        self.assertEqual(got["transcript"], "[1.00-4.50] biryani ka asli raaz\n[5.00-7.00] dum")
        self.assertIn("saffron", got["card"], "the card written by Groq from the captions")
        self.assertEqual(len(self.gemini.watched), 2, "with captions, Gemini isn't asked to watch")

    def test_with_captions_gemini_is_never_asked(self):
        self.sign_in()
        self.yt.captions = "1\n00:00:01,000 --> 00:00:04,500\nbiryani ka asli raaz"
        got = videomemory.ensure(replies_settings(), self.conn, self.pool, self.home, OTHER, NOW)
        self.assertEqual((got["source"], self.gemini.watched, self.gemini.cards), ("captions", [], []))

    def test_no_ai_for_the_card_still_gives_a_card_from_the_words(self):
        self.sign_in()
        self.yt.captions = "1\n00:00:01,000 --> 00:00:04,500\nbiryani ka asli raaz"
        self.net.on("api.groq.com", status=429, body={"error": {"message": "slow down"}})
        got = videomemory.ensure(replies_settings(), self.conn, self.pool, self.home, OTHER, NOW)
        self.assertEqual(got["source"], "captions")
        self.assertIn("biryani ka asli raaz", got["card"], "made by code from the video's own words")
        self.assertEqual((self.gemini.watched, self.gemini.cards), ([], []), "still never Gemini")

    def test_a_reply_never_waits_for_the_memory(self):
        self.sign_in()
        self.gemini.refuse_watch = True
        self.yt.captions = ""
        self.yt.threads = [thread("c1", "Kya mast video hai bhai", video=OTHER, ago=300)]
        self.go()
        self.assertEqual(self.row("c1")["state"], "planned")
        self.go(now=self.row("c1")["due_at"])
        self.assertNotEqual(self.row("c1")["state"], "planned", "answered at its time, 10 to 60 minutes after it")

    def test_geminis_notes_are_kept_when_clipkaro_comes_later(self):
        got = videomemory.ensure(replies_settings(), self.conn, self.pool, self.home, OTHER, NOW)
        self.assertEqual((got["source"], got["watched_spoken"]), ("gemini", "Slow cooking hi asli raaz hai."))
        text = ytreplies._memory_text(self.conn, got, "Ek Aur Video", "long", "handi kaunsi hai?")
        self.assertEqual(text.count("copper handi"), 1, "Gemini's card is the main card: not said twice")
        self.clipkaro(vid=OTHER)
        self.assertEqual(videomemory.import_folder(self.conn, self.home / "transcripts"), 1)
        got = videomemory.ensure(replies_settings(), self.conn, self.pool, self.home, OTHER, NOW + 60)
        self.assertEqual(got["source"], "clipkaro")
        self.assertIn("saffron", got["card"], "the card is now made from ClipKaro's transcript")
        self.assertTrue(got["watched"].startswith("SUMMARY: A recipe video."), "Gemini's notes are still there")
        self.assertEqual(got["watched_spoken"], "Slow cooking hi asli raaz hai.")
        self.assertEqual(len(self.gemini.watched), 1, "never watched twice")
        text = ytreplies._memory_text(self.conn, got, "Ek Aur Video", "long", "Lucknowi biryani mein aloo?")
        self.assertIn("What the video shows (seen by Gemini when it watched it):\nA copper handi", text)
        self.assertIn("Lucknowi biryani mein aloo nahi hota", text, "and ClipKaro's own lines")
        status = ytreplies.status_text(replies_settings(), self.conn, NOW + 60)
        self.assertIn("Gemini's notes kept: 1", status)

    def test_an_older_database_keeps_what_gemini_already_wrote(self):
        import sqlite3
        raw = sqlite3.connect(":memory:")
        raw.row_factory = sqlite3.Row
        for n in range(22):
            raw.executescript("BEGIN;" + db.MIGRATIONS[n] + f"PRAGMA user_version = {n + 1}; COMMIT;")
        raw.execute("INSERT INTO video_memory (video_id, source, card, transcript, made_at) VALUES "
                    "('aaaaaaaaaaa', 'gemini', 'SUMMARY: s', 'bolte hue', 5), ('bbbbbbbbbbb', 'clipkaro', 'c', 't', 6)")
        raw.commit()
        db.migrate(raw)
        rows = {r["video_id"]: dict(r) for r in raw.execute("SELECT * FROM video_memory")}
        self.assertEqual((rows["aaaaaaaaaaa"]["watched"], rows["aaaaaaaaaaa"]["watched_spoken"],
                          rows["aaaaaaaaaaa"]["watched_at"]), ("SUMMARY: s", "bolte hue", 5))
        self.assertIsNone(rows["bbbbbbbbbbb"]["watched"])

    def test_the_on_screen_part_whatever_its_marks(self):
        for card in ("SUMMARY: a\nON SCREEN: GTA 6 footage, a PC store page\n",
                     "### **SUMMARY**\na\n### **ON SCREEN**\nGTA 6 footage, a PC store page\n### **POINTS**\n- x",
                     "**ON SCREEN:** GTA 6 footage, a PC store page"):
            self.assertEqual(videomemory.on_screen(card), "GTA 6 footage, a PC store page")
        self.assertEqual(videomemory.on_screen("SUMMARY: nothing shown"), "")

    def test_geminis_spoken_lines_whatever_its_marks(self):
        for text, want in (("SUMMARY: a\nSPOKEN:\nbhai kya scene hai", ("SUMMARY: a", "bhai kya scene hai")),
                           ("Here is the card:\n### **SUMMARY**\nA.\n### **SPOKEN**\nBhai ye dekho",
                            ("### **SUMMARY**\nA.", "Bhai ye dekho")),
                           ("**SUMMARY:** A\n**SPOKEN:** Haan bhai", ("**SUMMARY:** A", "Haan bhai")),
                           ("SUMMARY: a\nSpoken word poetry is shown", ("SUMMARY: a\nSpoken word poetry is shown", ""))):
            self.assertEqual(videomemory.split_spoken(text), want)

    def test_the_lines_about_a_comment(self):
        near = videomemory.excerpt(TRANSCRIPT, "Lucknowi biryani mein aloo kyun nahi?")
        self.assertIn("[0:20] Aur haan, Lucknowi biryani mein aloo nahi hota", near)
        self.assertEqual(videomemory.excerpt(TRANSCRIPT, "🔥🔥"), "")


class Replies(Base2):
    def test_off_does_nothing(self):
        self.sign_in()
        self.assertEqual(ytreplies.run(niche_settings(), self.conn, self.pool, self.home, NOW), [])
        self.assertEqual(self.net.calls, [])

    def test_without_the_reply_permission_he_is_told_once_a_day(self):
        self.sign_in(scopes=False)
        out = self.go()
        self.assertEqual(len(out), 1)
        self.assertIn("Riya Cooks can't reply yet", out[0])
        self.assertIn("scripts/connect-youtube.sh", out[0])
        self.assertEqual(self.go(now=NOW + 600), [], "once a day")
        self.assertEqual(self.yt.posted, [])

    def test_the_first_day_sorting_replying_and_the_check(self):
        self.sign_in()
        self.clipkaro()
        self.yt.threads = [
            thread("c-new", "Bhai kesar kab daalna chahiye? Main hamesha pehle daal deta hun", ago=300),
            thread("c-hindi", "केसर कब डालना चाहिए?", author="UCviewerBBBBBBBBBBBBBBBB", handle="@meera.k", ago=2 * DAY),
            thread("c-en", "Does saffron go before or after dum?", author="UCviewerCCCCCCCCCCCCCCCC", handle="Old Name",
                   ago=DAY, video=SHORT),
            thread("c-abuse", "madarchod bakwas video", author="UCviewerDDDDDDDDDDDDDDDD", ago=900),
            thread("c-link", "best biryani at mybiryani.example.com", author="UCviewerEEEEEEEEEEEEEEEE", ago=900),
            thread("c-mine", "Thanks all!", author=OWN, ago=800),
            thread("c-answered", "Nice recipe", author="UCviewerFFFFFFFFFFFFFFFF", ago=700, replies=[
                reply_comment("r-own", "c-answered", "Thank you!", OWN, NOW - 600)]),
            thread("c-old", "Purana comment", author="UCviewerGGGGGGGGGGGGGGGG", ago=4 * DAY)]
        out = self.go()
        self.assertEqual(len(out), 1)
        self.assertIn("YouTube replies are on for Riya Cooks. From the last 3 days: 3 comment(s) will get replies", out[0])
        self.assertIn("1 abusive one(s) hidden, 2 left", out[0])
        self.assertEqual(self.yt.held, ["c-abuse"], "abuse is hidden at once")
        self.assertEqual(self.row("c-abuse")["state"], "held")
        self.assertEqual(self.row("c-link")["why"], "someone else's link")
        self.assertEqual(self.row("c-answered")["why"], "you replied yourself")
        self.assertIsNone(self.row("c-mine"), "his own comment")
        self.assertIsNone(self.row("c-old"), "older than 3 days")
        self.assertEqual(self.yt.posted, [], "nothing goes out at once")
        fresh = self.row("c-new")
        self.assertTrue(NOW - 300 + 600 <= fresh["due_at"] <= NOW - 300 + 3600, "10 to 60 minutes after the comment")
        self.assertNotIn("rahul", json.dumps(dict(fresh)).lower(), "the writer's name is never kept")

        self.go(now=NOW + 3700, seed=2)
        self.assertEqual(len(self.yt.posted), 3)
        by = {p["parentId"]: p["textOriginal"] for p in self.yt.posted}
        self.assertEqual(by["c-new"], "@rahul_gamer Haan, dum se pehle kesar wala doodh upar se daalo, mix mat karna!")
        self.assertEqual(by["c-hindi"], "@meera.k हाँ, दम से पहले केसर वाला दूध ऊपर से डालो, मिलाना नहीं!")
        self.assertTrue(by["c-en"].startswith("Saffron milk goes on top"), "an old account's name is left off")
        prompts = " ".join(m["content"] for b in self.asked for m in b["messages"])
        self.assertNotIn("rahul_gamer", prompts, "the AI never sees the handle")
        self.assertIn("saffron milk on top before dum", prompts, "the video's card")
        self.assertIn("This Short is a part of the video", prompts, "the Short's long video")
        self.assertIn("Dum pe rakhne se pehle kesar wala doodh", prompts, "the transcript lines about the comment")
        self.assertEqual(self.row("c-new")["state"], "posted")

        self.assertEqual(self.go(now=NOW + 3700 + 601), [])
        self.assertEqual(self.row("c-new")["checks"], ytreplies.SEEN, "the reply is there for everyone")
        self.assertEqual(ytreplies.day_line(replies_settings(), self.conn, NOW - DAY, NOW + DAY), "",
                         "a normal day: nothing in the 9 AM report")
        status = ytreplies.command(replies_settings(), self.conn, "", NOW + 4400)
        self.assertIn("Riya Cooks: last 24 hours 3 replies, 1 abusive hidden", status)
        self.assertIn("https://www.youtube.com/watch?v=", status)

    def test_a_hidden_reply_stops_the_channel_until_midnight(self):
        self.sign_in()
        self.yt.hide_posts = True
        self.yt.threads = [thread("c1", "Kya mast video hai bhai, biryani dekh ke bhookh lag gayi", ago=5000),
                           thread("c2", "Hyderabadi wali best hai", author="UCviewerBBBBBBBBBBBBBBBB", ago=4000)]
        self.go(s=replies_settings(max_per_hour=1))
        self.go(now=NOW + 3700, s=replies_settings(max_per_hour=1))
        self.assertEqual(len(self.yt.posted), 1, "one an hour")
        self.assertEqual(self.go(now=NOW + 3700 + 601, s=replies_settings(max_per_hour=1)), [])
        out = self.go(now=NOW + 3700 + 1202, s=replies_settings(max_per_hour=1))
        self.assertEqual(len(out), 1)
        self.assertIn("YouTube hid one of the replies on Riya Cooks", out[0])
        self.assertIn("replies there stop until midnight", out[0])
        self.go(now=NOW + 3 * 3600, s=replies_settings(max_per_hour=1))
        self.assertEqual(len(self.yt.posted), 1, "paused")
        self.assertEqual(ytreplies.day_line(replies_settings(), self.conn, NOW - DAY, NOW + DAY),
                         "YouTube replies, something went wrong yesterday: 1 hidden by YouTube. Details: /ytreplies")

    def test_a_conversation_gets_two_replies_at_most(self):
        self.sign_in()
        viewer = "UCviewerAAAAAAAAAAAAAAAA"
        self.yt.threads = [thread("c1", "Bhai kesar pehle daalu ya baad mein?", author=viewer, ago=300)]
        self.go()
        self.go(now=NOW + 3700)
        self.assertEqual(len(self.yt.posted), 1)
        self.yt.replies["c1"].append(reply_comment("r-v1", "c1", "Achha! aur doodh garam ho ya thanda?", viewer,
                                                   NOW + 3800))
        self.yt.replies["c1"].append(reply_comment("r-x", "c1", "Mujhe bhi jaanna hai", "UCotherHHHHHHHHHHHHHHHH",
                                                   NOW + 3850))
        self.go(now=NOW + 3700 + 1800 + 1)
        self.assertEqual(self.row("r-v1")["round"], 2)
        self.assertIsNone(self.row("r-x"), "only the same viewer's answer")
        self.go(now=NOW + 3700 + 1800 + 3700)
        self.assertEqual(len(self.yt.posted), 2)
        self.assertEqual(self.yt.posted[1]["parentId"], "c1", "a reply to a reply goes in the same thread")
        thread_prompt = self.asked[-1]["messages"][-1]["content"]
        self.assertIn("This thread so far", thread_prompt)
        self.yt.replies["c1"].append(reply_comment("r-v2", "c1", "Aur ek baat bhai", viewer, NOW + 3 * 3600))
        self.go(now=NOW + 4 * 3600)
        self.go(now=NOW + 6 * 3600)
        self.assertIsNone(self.row("r-v2"), "two replies of Vidur's in a thread at most")
        self.assertEqual(len(self.yt.posted), 2)

    def test_spam_by_the_ai_and_a_refused_permission(self):
        self.sign_in()
        self.yt.threads = [thread("c1", "Great video, buy followers cheap from me", ago=300),
                           thread("c2", "Kesar kab daale?", author="UCviewerBBBBBBBBBBBBBBBB", ago=300)]
        self.go()
        self.yt.refuse_post = "insufficientPermissions"
        out = self.go(now=NOW + 3700)
        self.assertEqual(self.row("c1")["state"], "skipped")
        self.assertIn("the AI left it: spam", self.row("c1")["why"])
        self.assertIn("can't post replies", " ".join(out))
        self.assertFalse(connections.can_reply(self.conn, OWN), "it waits for a new sign-in")
        self.assertEqual(self.row("c2")["state"], "planned", "kept for after the new sign-in")

    def test_on_and_off_per_channel(self):
        self.sign_in()
        self.assertIn("off for Riya Cooks", ytreplies.command(replies_settings(), self.conn, "off riyacooks"))
        self.yt.threads = [thread("c1", "Kesar kab daale?", ago=300)]
        self.assertEqual(self.go(), [])
        self.assertEqual(self.net.urls("commentThreads"), [], "an off channel isn't even read")
        self.assertIn("on for Riya Cooks", ytreplies.command(replies_settings(), self.conn, "on Riya"))
        self.assertIn("Which channel?", ytreplies.command(replies_settings(), self.conn, "off cricket"))

    def test_back_on_after_days_off_goes_back_three_days_at_most(self):
        self.sign_in()
        self.yt.threads = [thread("c1", "Kesar kab daale?", ago=300)]
        self.go()
        ytreplies.command(replies_settings(), self.conn, "off riyacooks")
        later = NOW + 10 * DAY
        self.yt.threads += [thread("c-mid", "Biryani mast bani", author="UCviewerBBBBBBBBBBBBBBBB", ago=-5 * DAY),
                            thread("c-late", "Recipe kahan milegi?", author="UCviewerCCCCCCCCCCCCCCCC", ago=-9 * DAY)]
        ytreplies.command(replies_settings(), self.conn, "on riyacooks")
        self.go(now=later)
        self.assertIsNone(self.row("c-mid"), "5 days before: further back than 3 days")
        self.assertEqual(self.row("c-late")["state"], "planned")


class SignInWithReplies(Base):
    def setUp(self):
        super().setUp()
        seed_niche(self.conn)
        self.google = FakeGoogle(self.net)

    def test_the_reply_permission_is_asked_only_when_replies_are_on(self):
        ask = asker()
        connections.connect(niche_settings(), self.conn, None, ask=ask, say=lambda x: None, now=NOW, environ=OAUTH_ENV)
        self.assertNotIn("force-ssl", ask.query["scope"])
        ask = asker()
        got = connections.connect(replies_settings(), self.conn, None, ask=ask, say=lambda x: None, now=NOW,
                                  environ=OAUTH_ENV)
        self.assertIn(connections.REPLY_SCOPE, ask.query["scope"].split())
        self.assertFalse(got["replies"], "the box wasn't ticked: reading only")
        self.assertFalse(connections.can_reply(self.conn, OWN))
        self.google.scope = " ".join([*connections.SCOPES, connections.REPLY_SCOPE])
        got = connections.connect(replies_settings(), self.conn, None, ask=asker(), say=lambda x: None, now=NOW,
                                  environ=OAUTH_ENV)
        self.assertTrue(got["replies"])
        self.assertTrue(connections.can_reply(self.conn, OWN))
        self.assertTrue(connections.status(replies_settings(), self.conn, None)[0]["replies"])


if __name__ == "__main__":
    unittest.main()
