"""Vidur 1.9.0 (his word, 6 Dec 2026): the hook goes on the picture ("no one read caption. So the catchy thing should
be on image, like is Salman stardom over"), his style card reaches the writer, the words never sit on a face (the AI
that sees pictures says where the faces are), and the Sunday review learns which hooks get comments. No internet."""
from __future__ import annotations

import datetime as dt
import json
import unittest
from pathlib import Path
from unittest import mock

from vidur import ai, db, net
from vidur.keys import KeyPool, find_keys
from vidur.publish import card, drafts, igpost, picture
from vidur.settings import Settings

from .helpers import NOW, FakeNet
from .test_social import IST, PLAN, WRITTEN, Social, jpeg

NV = {"NVIDIA_API_KEY": "nvapi-FAKEfakeFAKE0001"}


def nvidia_pool():
    return KeyPool(find_keys(NV), None, {}, lambda: 0)


BOTH = {**NV, "GEMINI_API_KEY": "AIzaFAKEfakeFAKE0001", "GEMINI_API_KEY_2": "AIzaFAKEfakeFAKE0002"}
ONLY_NVIDIA = {"ai": {"looker": {"service": "nvidia", "model": "seer"}, "looker_second": {"service": "groq", "model": "m"}}}


class Seeing(unittest.TestCase):
    def setUp(self):
        self.fake = FakeNet()
        old = net.set_transport(self.fake)
        self.addCleanup(lambda: net.set_transport(old))
        self.waits = []
        waiting = mock.patch.object(ai, "pause", self.waits.append)
        waiting.start()
        self.addCleanup(waiting.stop)
        self.conn = db.connect(":memory:")
        self.addCleanup(self.conn.close)
        self.now = 1_000_000

    def pool(self, env=None):
        return KeyPool(find_keys(BOTH if env is None else env), self.conn, {}, lambda: self.now)

    def google(self, **says):
        """What each Google model answers: words, or an HTTP status."""
        self.asked = []

        def answer(call):
            model = call["url"].split("/models/")[1].split(":")[0]
            self.asked.append((model, call["headers"].get("x-goog-api-key", "")[-1:]))
            said = says["first" if "3.5" in model else "second"]
            said = said.pop(0) if isinstance(said, list) else said
            if isinstance(said, int):
                return net.Response(said, b'{"error": {"message": "no"}}')
            return net.Response(200, json.dumps({"candidates": [{"content": {"parts": [{"text": said}]}}],
                                                 "usageMetadata": {"totalTokenCount": 7}}).encode())
        self.fake.on("generativelanguage.googleapis.com", answer)

    def see(self, **kw):
        return ai.see("Where are the faces?", b"\xff\xd8jpeg", settings=Settings({}), pool=self.pool(), **kw)

    def looks(self):
        return db.get_meta(self.conn, ai.LOOKS) or {}

    def test_google_looks_first_and_is_asked_for_json(self):
        self.google(first='{"faces": []}')
        reply = self.see()
        self.assertEqual((reply.text, reply.service, reply.model), ('{"faces": []}', "gemini", "gemini-3.5-flash-lite"))
        body = json.loads(self.fake.calls[0]["body"])
        self.assertEqual(body["contents"][0]["parts"][1], {"text": "Where are the faces?"})
        self.assertEqual(body["contents"][0]["parts"][0]["inline_data"]["mime_type"], "image/jpeg")
        self.assertEqual(body["generationConfig"]["responseMimeType"], "application/json")
        self.assertEqual(self.looks(), {"ok_at": self.now})

    def test_a_busy_model_leaves_it_to_the_next(self):
        self.google(first=503, second="{}")
        self.assertEqual(self.see().model, "gemini-3.1-flash-lite")
        self.assertEqual(len(self.asked), 2, "no second try on the busy one: the next model answers at once")
        self.assertEqual(self.waits, [])

    def test_a_key_at_its_limit_leaves_it_to_the_next_key(self):
        self.google(first=[429, "{}"])
        self.assertEqual(self.see().model, "gemini-3.5-flash-lite")
        self.assertEqual([k for _, k in self.asked], ["1", "2"], "the main key first, the other only once it is refused")

    def test_nvidia_stands_behind_both_and_gets_the_picture_without_thinking(self):
        self.google(first=503, second=503)
        self.fake.on("integrate.api.nvidia.com", body={"choices": [{"message": {"content": "{}"}}],
                                                       "usage": {"total_tokens": 300}})
        self.assertEqual(self.see().service, "nvidia")
        body = json.loads(self.fake.calls[-1]["body"])
        content = body["messages"][0]["content"]
        self.assertEqual(content[0], {"type": "text", "text": "Where are the faces?"})
        self.assertTrue(content[1]["image_url"]["url"].startswith("data:image/jpeg;base64,"))
        self.assertEqual(body["chat_template_kwargs"], {"enable_thinking": False}, "else the answer is all thinking")

    def test_when_nobody_can_look_it_says_so_and_it_is_written_down(self):
        self.google(first=503, second=503)
        self.fake.on("integrate.api.nvidia.com", status=503,
                     body={"error": {"message": "content safety screening is temporarily unavailable"}})
        with self.assertRaises(ai.NoEyes):
            self.see()
        self.assertEqual((len(self.fake.calls), len(self.waits)), (6, 1), "one more round after a short wait")
        first = self.now
        self.now += 700
        with self.assertRaises(ai.NoEyes):
            self.see()
        got = self.looks()
        self.assertEqual((got["fails"], got["since"]), (2, first))
        self.assertIn("content safety screening", got["why"])
        self.google(first="{}")
        self.see()
        self.assertEqual(self.looks(), {"ok_at": self.now}, "an answer ends the outage")

    def test_a_second_opinion_is_that_model_or_nothing(self):
        self.google(first="{}", second=503)
        with self.assertRaises(ai.NoEyes):
            self.see(role="looker_second", backup=False)
        self.assertEqual({m for m, _ in self.asked}, {"gemini-3.1-flash-lite"})
        self.assertEqual(self.looks(), {}, "one model's bad minute is no outage")

    def test_a_model_that_cant_see_is_never_asked(self):
        with self.assertRaises(ai.AIError) as e:
            ai.see("x", b"j", settings=Settings({"ai": {"looker": {"service": "groq", "model": "m",
                                                                       "spare": "writer"}}}), pool=self.pool())
        self.assertNotIsInstance(e.exception, ai.NoEyes, "a wrong setting is not an outage")
        self.assertEqual(self.fake.calls, [])

    def test_a_key_nvidia_refused_rests(self):
        self.fake.on("integrate.api.nvidia.com", status=429, body={"error": "slow down"})
        pool = self.pool(NV)
        for _ in range(2):
            with self.assertRaises(ai.AIError):
                ai.see("x", b"j", settings=Settings(ONLY_NVIDIA), pool=pool)
        self.assertEqual(len(self.fake.calls), 1, "a key that hit its limit rests")


class Subjects(unittest.TestCase):
    def setUp(self):
        try:
            import PIL  # noqa: F401
        except ImportError:
            self.skipTest("no Pillow in this Python")
        import tempfile
        self.home = Path(tempfile.mkdtemp())
        self.pic = self.home / "p.jpg"
        self.pic.write_bytes(jpeg(1600, 900))

    def see(self, text):
        with mock.patch.object(ai, "see", lambda *a, **k: ai.Reply(text, "nvidia", "m", "k", 1, 0.1)) as _:
            return picture.subjects(Settings({}), None, self.home, str(self.pic))

    def test_boxes_on_the_1000_scale_become_fractions_and_the_small_copy_goes(self):
        got = self.see('```json\n{"faces": [[100, 50, 300, 400], [5, 5, 4, 9]], "subject": [0, 0, 1000, 1000]}\n```')
        self.assertEqual(got, {"faces": [[0.1, 0.05, 0.3, 0.4]], "subject": [0.0, 0.0, 1.0, 1.0]},
                         "a box with no size is dropped")
        self.assertEqual(list((self.home / "out" / "instagram" / "photos").iterdir()), [])

    def test_sides_by_name_and_faces_only_from_the_model_that_finds_them(self):
        said = ('{"faces": [{"left": 400, "top": 100, "right": 500, "bottom": 300}], '
                '"subject": {"left": 300, "top": 0, "right": 900, "bottom": 1000}}')
        self.assertEqual(self.see(said), {"faces": [[0.4, 0.1, 0.5, 0.3]], "subject": [0.3, 0.0, 0.9, 1.0]})
        with mock.patch.object(ai, "see", lambda *a, **k: ai.Reply(said, "gemini", "gemini-3.5-flash-lite", "k", 1, .1)):
            got = picture.subjects(Settings({}), None, self.home, str(self.pic))
        self.assertEqual(got, {"faces": [], "subject": [0.3, 0.0, 0.9, 1.0]},
                         "3.5 Flash-Lite boxes whole bodies as faces (7 of 25 right on real pictures): only its subject")

    def test_fractions_stay_and_no_answer_means_none(self):
        self.assertEqual(self.see('{"faces": [[0.2, 0.1, 0.4, 0.5]]}'),
                         {"faces": [[0.2, 0.1, 0.4, 0.5]], "subject": None})
        self.assertIsNone(self.see("I see a man."))

        def fails(*a, **k):
            raise ai.AIError("nvidia: HTTP 500")
        with mock.patch.object(ai, "see", fails):
            self.assertIsNone(picture.subjects(Settings({}), None, self.home, str(self.pic)))


class FaceSpots(unittest.TestCase):
    def test_the_photo_look_is_refused_only_when_its_words_would_sit_on_a_face(self):
        wide, tall = (1600, 900), (800, 1600)
        self.assertFalse(card.covers_faces(wide, []))
        self.assertFalse(card.covers_faces(wide, [[0.4, 0.05, 0.55, 0.3]]), "a face at the top: words below it")
        self.assertTrue(card.covers_faces(wide, [[0.4, 0.6, 0.6, 0.95]]), "a face low in the picture")
        self.assertFalse(card.covers_faces(tall, [[0.3, 0.05, 0.6, 0.2]]), "the crop keeps a high face up")
        self.assertTrue(card.covers_faces(tall, [[0.3, 0.75, 0.6, 0.95]]), "a face at the foot of a poster")
        star, extras = [0.47, 0.12, 0.54, 0.30], [[0.31, 0.56, 0.35, 0.64], [0.67, 0.52, 0.71, 0.59]]
        self.assertFalse(card.covers_faces(wide, [star, *extras]), "small extras far behind the star don't count")
        team = [[0.27, 0.33, 0.31, 0.42], [0.29, 0.11, 0.32, 0.18], [0.48, 0.60, 0.52, 0.68], [0.76, 0.62, 0.80, 0.72]]
        self.assertTrue(card.covers_faces(wide, team), "a team of the same size: every face counts")
        self.assertEqual(card.main_faces([star, *extras]), [star])

    def test_the_crop_moves_toward_the_faces(self):
        fy, fx = card.focus_on([[0.8, 0.1, 0.95, 0.4]], (1600, 900), 1080, 1080, card.PHOTO_AIM)
        self.assertGreater(fx, 0.5, "a face on the right pulls the crop right")

    def test_a_look_is_chosen_from_what_the_ai_saw(self):
        import sqlite3
        conn = db.connect(":memory:") if hasattr(db, "connect") else sqlite3.connect(":memory:")
        photo = {"size": (1600, 900)}
        self.assertEqual(igpost.choose_look(conn, "a", photo, ""), "photo", "the LinkedIn cards don't look")
        self.assertEqual(igpost.choose_look(conn, "a", photo, "", {"faces": [], "subject": None}), "photo")
        self.assertNotEqual(igpost.choose_look(conn, "a", photo, "", None), "photo", "no AI looked: no words on it")
        self.assertNotEqual(igpost.choose_look(conn, "a", photo, "", {"faces": [[0.4, 0.6, 0.6, 0.95]]}), "photo")
        self.assertEqual(igpost.choose_look(conn, "a", {"size": (800, 1600)}, "", None), "split",
                         "a tall picture still fills the square")


class Hooks(Social):
    def test_the_hook_is_on_the_picture_and_its_kind_is_kept(self):
        self.written = {**WRITTEN, "headline": "Can you eat at all 200 stalls?", "hook_kind": "question",
                        "caption": WRITTEN["caption"] + "\n\nWhich stall would you try first?"}
        self.plan()
        p = self.conn.execute("SELECT hook, layout FROM ig_posts WHERE draft_id = 1").fetchone()
        self.assertEqual(p["hook"], "question")
        self.assertEqual(db.get_meta(self.conn, igpost.HOOKS_META), {"riyacooks": ["question"]})
        text = drafts.get(self.conn, 1)["text"]
        self.assertIn("Which stall would you try first?", text)
        self.assertNotIn(igpost.ASK_LINE, text, "it already asks")
        self.assertIn("THE HOOK, the picture's big line", self.write_system)
        self.assertIn("never ask people to tag a friend", self.write_system, "1.10.0: Instagram's bait rules")
        self.assertIn("only as a question", self.write_system)

    def test_his_style_card_and_the_last_hooks_reach_the_writer(self):
        (self.home / "cards").mkdir(exist_ok=True)
        (self.home / "cards" / igpost.STYLE_CARD).write_text("Never put the words on a face.")
        db.set_meta(self.conn, igpost.HOOKS_META, {"riyacooks": ["question", "question"]})
        self.plan()
        self.assertIn("HIS STYLE CARD", self.write_system)
        self.assertIn("Never put the words on a face.", self.write_system)
        self.assertIn("The last hooks on this account: question, question. Use another kind", self.write_system)
        self.assertEqual(db.get_meta(self.conn, igpost.HOOKS_META)["riyacooks"], ["question", "question", "change"],
                         "WRITTEN has no hook kind, no question mark and no number: what changes")

    def test_a_judgement_on_the_picture_becomes_a_question_and_every_caption_asks(self):
        got = igpost.hooked({"headline": "Maatrubhumi is a disaster", "caption": "It made Rs 20 crore.",
                             "hook_kind": "masala"})
        self.assertEqual(got["headline"], "Maatrubhumi is a disaster?")
        self.assertEqual(got["hook_kind"], "question")
        head, ask = got["caption"].split("\n\n")
        self.assertEqual(head, "It made Rs 20 crore.")
        self.assertIn(ask, igpost.ASK_LINES, "an open question, not always the same one (1.10.0)")
        same = igpost.hooked({"headline": "200 stalls in one weekend", "hook_kind": "number",
                              "caption": "A big one.\nWhich stall first?"})
        self.assertEqual((same["headline"], same["hook_kind"], same["caption"]),
                         ("200 stalls in one weekend", "number", "A big one.\nWhich stall first?"))

    def test_bait_and_shouting_are_taken_out(self):
        """1.10.0: Instagram shows posts that ask for tags, a comment word or a rating to fewer people, and lists
        '!' among clickbait signs."""
        for bait in ("Tag a friend who needs this!", "Rate it out of 10.", "Comment YES if you agree.",
                     "Drop an emoji if you're in."):
            got = igpost.hooked({"headline": "200 stalls in one weekend!!", "hook_kind": "Surprise",
                                 "caption": "A big one.\n" + bait})
            self.assertEqual(got["headline"], "200 stalls in one weekend")
            self.assertEqual(got["hook_kind"], "number", "an old or unknown kind with a number: a number hook")
            self.assertEqual(got["caption"].splitlines()[0], "A big one.")
            self.assertIn(got["caption"].splitlines()[-1], igpost.ASK_LINES, bait)

    def test_the_words_to_colour(self):
        self.assertEqual(igpost.highlight({"headline": "Pushpa 2 crosses Rs 1,000 crore", "highlight": ["Rs 1,000 crore"]}),
                         ["Rs 1,000 crore"])
        self.assertEqual(igpost.highlight({"headline": "Pushpa 2 crosses Rs 1,000 crore", "highlight": ["Rs 900 crore"]}),
                         ["Rs 1,000 crore"], "not in the headline: its number with a unit instead")
        self.assertEqual(igpost.highlight({"headline": "GTA 6 trailer hits 90 million views"}), ["90 million"])
        self.assertEqual(igpost.highlight({"headline": "Season 3 is coming"}), ["3"])
        self.assertEqual(igpost.highlight({"headline": "No number here"}), [])

    def test_a_face_where_the_words_go_gives_another_look(self):
        self.boxes = {"faces": [[0.4, 0.6, 0.6, 0.95]], "subject": None}
        self.plan()
        p = self.conn.execute("SELECT layout FROM ig_posts WHERE draft_id = 1").fetchone()
        self.assertNotEqual(p["layout"], "photo")

    def test_no_ai_to_look_means_no_words_over_the_photo(self):
        self.boxes = None
        self.plan()
        self.assertNotEqual(self.conn.execute("SELECT layout FROM ig_posts").fetchone()[0], "photo")

    def test_the_review_says_which_hooks_got_comments(self):
        for n, (hook, comments) in enumerate([("question", 40), ("question", 20), ("surprise", 4), ("rate", 9)], 1):
            at = int(dt.datetime(2027, 1, 8, 10, 0, tzinfo=IST).timestamp()) + n
            self.conn.execute("INSERT INTO ig_posts (draft_id, account, slot_at, kind, story, media_id, posted_at, hook)"
                              " VALUES (?, 'riyacooks', ?, 'launch', 's', ?, ?, ?)", (n, at, f"M{n}", at, hook))
            self.conn.execute("INSERT INTO ig_media (id, account, reach, comments) VALUES (?, 'riyacooks', 500, ?)",
                              (f"M{n}", comments))
        got = igpost.learned(self.conn, "riyacooks", NOW, tz=IST)
        self.assertEqual(got["hooks"][0], ("question", 30, 2))
        self.assertIn("Most comments: the question hooks (30 on average, 2 posts)",
                      igpost.review_lines(self.s, self.conn, NOW)[0])
        self.assertIn("question (30 comments on average, 2 posts)", igpost.hook_hint(self.conn, "riyacooks", NOW))


if __name__ == "__main__":
    unittest.main()
