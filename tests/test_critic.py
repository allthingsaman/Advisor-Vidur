"""Vidur 1.9.2 (his word, 7 Dec 2026): a critic that looks at every Instagram post before he does ("I also want you
to have a critic which review your post before me"), the whole square used ("you are not utilizing the space … use the
bigger picture … or more than one picture, or more writings below the sub headline"), many pictures to choose from
("you clearly find a lot of picture related to Doomsday … do a Google search, use TMDB … fan art"), and his feedback
kept on the server for every post after ("Keep it as a feedback … so when Vidur backend server make an image, it
knows my feedback"). All against a pretend internet and AI: no keys."""
from __future__ import annotations

import json
import shutil
import tempfile
from pathlib import Path

from vidur import ai, db, learn, net
from vidur.publish import card, critic, drafts, igpost, picture

from .helpers import Base
from .helpers import pool as make_pool
from .test_pictures import TMDB_V3
from .test_social import PLAN, SLOT, WRITTEN, Social, jpeg


def _pillow(test):
    try:
        import PIL  # noqa: F401
    except ImportError:
        test.skipTest("no Pillow in this Python")


class Layout(Base):
    def setUp(self):
        super().setUp()
        _pillow(self)
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: shutil.rmtree(self.dir))
        from PIL import Image
        Image.new("RGB", (1600, 900), "#335577").save(self.dir / "wide.jpg")
        Image.new("RGB", (860, 860), "#EEEEEE").save(self.dir / "square.jpg")
        Image.new("RGB", (800, 1200), "#884422").save(self.dir / "tall.jpg")

    def draw(self, look, photo, photo2=None, points=("7,000mAh battery", "50MP ultrawide")):
        out = str(self.dir / f"{look}-{photo}-{photo2}.jpg")
        card.post({"layout": look, "photo": str(self.dir / photo), "photo2": str(self.dir / photo2) if photo2 else None,
                   "big": "Battery king or price trap?", "small": "The phone brings a 7,000mAh battery to India.",
                   "points": list(points), "label": "@gaming", "footer": "Source: A site · 7 Dec 2026", "out": out,
                   "size": [1080, 1080]})
        return out, card.measure(out)

    def test_a_square_photo_alone_leaves_the_square_empty_and_two_pictures_fill_it(self):
        out, alone = self.draw("framed", "square.jpg")
        self.assertLess(alone["filled"], critic.FILL_MIN, "his Gaming Things card of 7 Dec: a lot of empty space")
        self.assertFalse(Path(out).with_suffix(".json").exists(), "the note next to the picture is read once")
        _, two = self.draw("framed", "square.jpg", "tall.jpg")
        self.assertGreaterEqual(two["filled"], critic.FILL_MIN, "two pictures side by side use the space")
        self.assertEqual(two["points"], 2, "the short facts under the small line")

    def test_a_wide_photo_takes_the_room_the_words_leave(self):
        _, got = self.draw("framed", "wide.jpg")
        self.assertGreaterEqual(got["filled"], 0.62)
        _, inset = self.draw("framed", "wide.jpg", "square.jpg")
        self.assertGreaterEqual(inset["filled"], 0.62, "the second picture sits in the wide one's corner")

    def test_the_numbered_sheet_shows_every_picture(self):
        from PIL import Image
        out = card.sheet(None, [str(self.dir / x) for x in ("wide.jpg", "square.jpg", "tall.jpg")],
                         str(self.dir / "sheet.jpg"))
        with Image.open(out) as img:
            self.assertEqual(img.size, (2 * 300 + 3 * 8, 2 * 220 + 3 * 8), "two across, two rows")


class Facts(Base):
    def test_short_facts_only_from_the_sources(self):
        facts = "The phone has a 7,000mAh battery and a 50MP ultrawide camera, priced at Rs 54,000."
        got = igpost.points({"points": ["7,000mAh battery", "50MP ultrawide", "Comes with a free 256GB card",
                                        "128GB storage", "7,000mAh battery"]}, facts)
        self.assertEqual(got, ["7,000mAh battery", "50MP ultrawide"],
                         "too long, a number the sources don't have and a repeat are left out")
        self.assertEqual(igpost.points({"points": "not a list"}, facts), [])


class Verdicts(Base):
    def setUp(self):
        super().setUp()
        from unittest import mock
        self.said: list = []
        looked = mock.patch("vidur.publish.critic._opinions", lambda *a, **k: self.said)
        looked.start()
        self.addCleanup(looked.stop)

    def review(self, measure, photo=True, background=False, subject="Doom Day", source="article", **kw):
        return critic.review(None, None, "/tmp", "/tmp/x.jpg", measure, about="A hook (a fact)", subject=subject,
                             photo={"path": "p", "source": source, "credit": "x"} if photo else None,
                             background=background, **kw)

    def test_code_finds_what_it_can_measure(self):
        got = self.review({"filled": 0.5})
        self.assertEqual((got["ok"], got["fix"], got["by"]), (False, "two pictures", "code"))
        self.assertIn("empty space", got["problems"])
        got = self.review({"filled": 0.7, "cut": True})
        self.assertIn("words cut", got["problems"])
        self.assertFalse(got["ok"])
        got = self.review({"filled": 0.7}, background=True)
        self.assertEqual((got["problems"], got["fix"]), (["stock picture"], "other picture"),
                         "his ALL THINGS card of 7 Dec: a theatre when the film has its own pictures")
        self.assertTrue(self.review({"filled": 0.9})["ok"])

    def test_the_score_says_how_many_looked(self):
        clean = {"shows": "Two phones.", "unrelated": False, "damaged": False}
        self.assertEqual(self.review({"filled": 0.9})["score"], 7, "nobody looked: code's checks alone (until 1.24.0 "
                         "this said 8/10, and 28 cards went out that way)")
        self.said = [clean]
        self.assertEqual((self.review({"filled": 0.9})["score"], self.review({"filled": 0.9})["by"]), (8, "ai"))
        self.said = [clean, clean]
        got = self.review({"filled": 0.9})
        self.assertEqual((got["score"], got["looks"], got["ok"], got["fix"], got["note"]), (9, 2, True, "good", ""))

    def test_one_yes_of_the_two_is_enough(self):
        self.said = [{"shows": "Headphones."}, {"shows": "Headphones with white stripes.", "damaged": True}]
        got = self.review({"filled": 0.8})
        self.assertEqual((got["problems"], got["fix"], got["ok"]), (["broken picture"], "other picture", False),
                         "the Gaming card of 21 Dec 2026: one model saw the stripes, the other didn't")
        self.assertEqual(got["note"], "The photo: Headphones with white stripes.")
        self.assertIn("Critic: 5/10 · still weak: broken picture", critic.line({**got, "rounds": 1}))
        self.said = [{"empty": True, "damaged": "false", "made_up": True}]
        got = self.review({"filled": 0.8})
        self.assertEqual((got["problems"], got["fix"]), (["little of the picture seen"], "other look"),
                         "only a plain true counts, and only the questions that were asked")

    def test_what_code_knows_is_wrong_is_left_out(self):
        # his cards of 7 Dec: the film's own TMDB still was called "a generic collage"
        self.said = [{"unrelated": True}]
        self.assertEqual(self.review({"filled": 0.65}, source="tmdb")["problems"], [], "code knows better")
        self.assertEqual(self.review({"filled": 0.65}, source="search")["problems"], ["picture not about the story"],
                         "a picture from a web search may really be about something else")
        self.assertEqual(self.review({"filled": 0.65}, background=True, subject="")["problems"], [],
                         "a calm photo behind the words, for a story with no subject, isn't meant to show it")
        self.said = [{"covers": True}]
        other = {"path": "q", "source": "search"}
        self.assertEqual(self.review({"filled": 0.8}, second=other)["problems"], [], "two photos side by side hide nothing")
        self.assertEqual(self.review({"filled": 0.8}, second=other, nested=True)["problems"], ["small photo on a face"])

    def test_only_another_pages_words_count(self):
        """The AI copies the words it sees and code compares them: asked yes/no, it took our own label for a watermark."""
        words = ["Doom Day crosses Rs 451 crore", "All Things"]
        for said, bad in (("", False), ("ALL THINGS", False), ("DOOM DAY, Marvel Studios", False), ("DOON DAY", False),
                          ("ALL THINQS", False), ("none", False), ("PixelGazette", True), ("\u20b9232.25 CR DAY 5 NETT", True)):
            self.said = [{"shows": "A poster.", "others_words": said}]
            got = self.review({"filled": 0.8}, source="search", words=words)
            self.assertEqual(got["problems"], ["words or watermark on the picture"] if bad else [], said)
        self.assertEqual(got["note"], "The photo: A poster. (on it: \u20b9232.25 CR DAY 5 NETT)")
        self.assertEqual(self.review({"filled": 0.8}, source="steam", words=words)["problems"], [],
                         "a boss's name in the game's own screenshot is the maker's")

    def test_a_photo_already_found_clean_isnt_asked_about_other_pages_again(self):
        self.said = [{"others_words": "PixelGazette"}]
        clean, unseen = {"path": "p", "source": "search", "faults": []}, {"path": "q", "source": "search"}

        def problems(photo, second=None):
            return critic.review(None, None, "/tmp", "/tmp/x.jpg", {"filled": 0.8}, about="A hook", subject="Doom Day",
                                 photo=photo, background=False, second=second)["problems"]
        self.assertEqual(problems(clean), [])
        self.assertEqual(problems(clean, clean), [])
        self.assertEqual(problems(clean, unseen), ["words or watermark on the picture"], "the second was never looked at")

    def test_the_small_photo_is_asked_about_only_when_there_is_one(self):
        one = critic.check_prompt("A hook", "Doom Day")
        self.assertNotIn("covers", one)
        self.assertNotIn("two photos", one)
        self.assertIn("not Doom Day itself", one)
        nested = critic.check_prompt("A hook", "Doom Day", two=True, nested=True)
        self.assertIn('"covers": false', nested)
        self.assertIn("judge both", nested)


class Photos(Base):
    """A found photo looked at by itself (1.24.0), before our own words are on it: every word in it is somebody else's."""

    def faults(self, *answers, own=False):
        return critic.photo_faults(list(answers), "Doom Day crosses Rs 451 crore (a fact)", "Doom Day", own)

    def test_what_is_wrong_with_a_found_photo(self):
        self.assertEqual(self.faults(), [], "nobody looked")
        self.assertEqual(self.faults({"shows": "A hood.", "mark": "", "graphic": False}), [])
        self.assertEqual(self.faults({"mark": "FilmyPage"}, {"mark": ""}), ["mark"], "one is enough")
        self.assertEqual(self.faults({"mark": "DOOM DAY"}, {"mark": "Marvel Studios"}), [], "the maker's own")
        self.assertEqual(self.faults({"graphic": True}, {"graphic": False}), [],
                         "one AI alone took four makers' own banners for another page's graphic")
        self.assertEqual(self.faults({"graphic": True}, {"graphic": True, "damaged": True}), ["graphic", "damaged"])
        self.assertEqual(self.faults({"mark": "THE COLOSSUS", "unrelated": True, "unclear": True}, own=True), ["unclear"],
                         "a still from the film's own page is about it, but it can still be nearly black")

    def ranked(self, answers: dict, n=4, sheet=None, **more):
        from unittest import mock
        home = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: shutil.rmtree(home))
        photos, asked = [], []
        for k in range(1, n + 1):
            (home / f"{k}.jpg").write_bytes(b"x")
            photos.append({"path": str(home / f"{k}.jpg"), "source": "search", "n": k, **more})

        def look(settings, pool, home, path, prompt):
            asked.append(int(Path(path).stem))
            return answers.get(asked[-1], [{"shows": "Doom."}])
        with mock.patch.object(critic, "_opinions", look), mock.patch.object(critic, "_see", lambda *a, **k: sheet), \
                mock.patch.object(card, "sheet", lambda *a, **k: str(home / "sheet.jpg")):
            got = critic.pick(None, None, home, photos, "A hook", "Doom Day")
        return got, asked, [p["n"] for p in photos if Path(p["path"]).is_file()]

    def test_a_faulty_photo_is_left_out_while_a_clean_one_is_left(self):
        got, asked, files = self.ranked({2: [{"mark": "FilmyPage"}]}, n=5, sheet={
            "scores": {"1": 5, "2": 9, "3": 8, "4": 7, "5": 6}, "best": 2, "second": 3})
        self.assertEqual([p["n"] for p in got], [3, 4, 5, 1], "the best of the sheet had another page's name on it")
        self.assertEqual(asked, [2, 3, 4, 5], "until three clean ones are found, no more")
        self.assertEqual(files, [1, 3, 4, 5], "the faulty one's file is gone")
        self.assertNotIn("partner", got[0], "the second-best moved up: it is never its own partner")
        got, _, _ = self.ranked({}, sheet={"scores": {"1": 9, "2": 3, "3": 8, "4": 7}, "best": 1, "second": 4})
        self.assertEqual((got[0]["n"], got[0]["partner"]["n"]), (1, 4))

    def test_a_photo_with_a_big_title_goes_back_but_stays(self):
        title = [{"title": "DOOM DAY"}, {"title": ""}]
        sheet = {"scores": {"1": 10, "2": 8, "3": 6, "4": 4}, "best": 1, "second": 2}
        got, asked, files = self.ranked({1: title}, sheet=sheet)
        self.assertEqual([p["n"] for p in got], [2, 1, 3, 4], "a card shows a part of it: DOOM DAY became OOM DA")
        self.assertEqual((asked, files), ([1, 2, 3, 4], [1, 2, 3, 4]))
        got, _, _ = self.ranked({2: title}, sheet=sheet)
        self.assertNotIn("partner", got[0], "nor does it go into the small photo")
        got, _, _ = self.ranked({1: title, 2: title, 3: title, 4: title}, sheet=sheet)
        self.assertEqual([p["n"] for p in got], [1, 2, 3, 4], "when all have one, the order stays")

    def test_a_brands_name_on_a_product_is_no_title(self):
        for said, kind, titled in (("vivo", "product", False), ("vivo V80 FE", "product", True), ("KING", "movie", True),
                                   ("D U N E", "movie", True), ("", "movie", False), (None, "game", False),
                                   ("none", "movie", False)):
            self.assertEqual(critic._titled(said, kind), titled, said)

    def test_with_only_faulty_ones_the_least_bad_stays(self):
        bad = [{"mark": "FilmyPage"}]
        got, asked, _ = self.ranked({1: [{"mark": "FilmyPage", "unclear": True}], 2: bad, 3: bad}, n=3)
        self.assertEqual([p["n"] for p in got], [2], "a post never loses its picture over this")
        self.assertEqual((asked, got[0]["faults"]), ([1, 2, 3], ["mark"]))

    def test_when_nobody_can_look_the_order_stays(self):
        got, _, files = self.ranked({k: [] for k in range(1, 5)})
        self.assertEqual(([p["n"] for p in got], files), ([1, 2, 3, 4], [1, 2, 3, 4]))
        self.assertNotIn("faults", got[0], "not looked at is not the same as clean")


class Looking(Base):
    """The two AIs that look at a finished card (1.24.0): each asked by itself, and what happens when they can't."""

    def setUp(self):
        super().setUp()
        _pillow(self)
        from unittest import mock
        from vidur.settings import Settings
        self.s = Settings({"keys": {"file": ""}})
        waiting = mock.patch.object(ai, "pause", lambda s: None)
        waiting.start()
        self.addCleanup(waiting.stop)
        self.home = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: shutil.rmtree(self.home))
        self.pic = self.home / "card.jpg"
        self.pic.write_bytes(jpeg(1080, 1350))
        self.asked = []

    def models(self, **says):
        """A pretend Google: each model's answer (a dict, or an HTTP status)."""
        def answer(call):
            model = call["url"].split("/models/")[1].split(":")[0]
            self.asked.append(model)
            said = says["first" if "3.5" in model else "second"]
            if isinstance(said, int):
                return net.Response(said, b'{"error": {"message": "high demand"}}')
            return net.Response(200, json.dumps({"candidates": [{"content": {"parts": [{"text": json.dumps(said)}]}}],
                                                 "usageMetadata": {"totalTokenCount": 9}}).encode())
        self.net.on("generativelanguage.googleapis.com", answer)
        self.net.on("integrate.api.nvidia.com", status=503,
                    body={"error": {"message": "content safety screening is temporarily unavailable"}})

    def look(self):
        return critic._opinions(self.s, make_pool(self.conn), self.home, str(self.pic), "Look.")

    def test_two_models_are_asked_one_question_each(self):
        self.models(first={"unclear": False}, second={"unclear": True})
        self.assertEqual(self.look(), [{"unclear": False}, {"unclear": True}])
        self.assertEqual(self.asked, ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite"])
        self.assertFalse(list((self.home / "out" / "instagram" / "photos").glob("*")), "no copy left behind")
        steps = {r[0] for r in self.conn.execute("SELECT step FROM ai_calls")}
        self.assertEqual(steps, {"test_critic.look"}, "counted under the step that asked, not under the critic's helpers")

    def test_when_the_first_is_busy_the_second_is_not_asked_twice(self):
        self.models(first=503, second={"unclear": True})
        self.assertEqual(self.look(), [{"unclear": True}], "one opinion, not the same one counted twice")
        self.assertEqual(self.asked, ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite"])

    def test_when_nobody_answers_there_is_no_opinion(self):
        self.models(first=503, second=503)
        self.assertEqual(self.look(), [])
        self.assertIsNone(critic._see(self.s, make_pool(self.conn), self.home, str(self.pic), "Look."))
        with self.assertRaises(ai.NoEyes):
            critic._see(self.s, make_pool(self.conn), self.home, str(self.pic), "Look.", down=True)


class Gathering(Base):
    def setUp(self):
        super().setUp()
        self.home = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: shutil.rmtree(self.home))
        self.net.on("api.themoviedb.org/3/search/movie", body={"results": [
            {"id": 7, "title": "Doom Day", "backdrop_path": "/main.jpg", "poster_path": "/poster.jpg"}]})
        self.net.on("api.themoviedb.org/3/movie/7/images", body={
            "backdrops": [{"file_path": f"/still{k}.jpg", "iso_639_1": None, "vote_average": 9 - k} for k in range(6)],
            "posters": [{"file_path": "/poster.jpg", "iso_639_1": "en", "vote_average": 9},
                        {"file_path": "/teaser.jpg", "iso_639_1": "en", "vote_average": 8}]})
        self.net.on("image.tmdb.org", lambda call: net.Response(200, jpeg(1600, 900)))
        self.net.on("fans.example", lambda call: net.Response(200, jpeg(1400, 800)))

    def test_many_pictures_of_the_film_from_tmdb_and_the_web(self):
        from vidur.settings import Settings
        s = Settings({"keys": {"file": ""}})
        import os
        os.environ["TMDB_API_KEY"] = TMDB_V3
        self.addCleanup(lambda: os.environ.pop("TMDB_API_KEY", None))
        main = picture.TMDB_IMG + "original/main.jpg"
        got = picture.gather(s, self.home, {"subject": "Doom Day", "subject_kind": "movie"}, {"url": ""}, [], [],
                             "p", avoid={main}, extra=["https://fans.example/a.jpg", "https://fans.example/b.jpg"],
                             order=("tmdb", "search"))
        urls = [x["url"] for x in got]
        self.assertNotIn(main, urls, "the picture used lately is never picked")
        self.assertEqual(len([u for u in urls if "tmdb" in u]), picture.PER_SOURCE, "variety: a few from each source")
        self.assertEqual(urls[-2:], ["https://fans.example/a.jpg", "https://fans.example/b.jpg"],
                         "and the web search's pictures of the film itself (fan art too)")
        self.assertTrue(all(Path(x["path"]).is_file() for x in got))
        more = [u for u, _, _ in picture.from_tmdb(TMDB_V3, "Doom Day", "movie", more=True)]
        self.assertEqual(more[:2], [main, picture.TMDB_IMG + "w780/poster.jpg"], "its main pictures first")
        self.assertIn(picture.TMDB_IMG + "w780/teaser.jpg", more, "then its other stills and posters")


class Critic(Social):
    """A post drawn, looked at, and drawn again when the critic says so."""

    def setUp(self):
        super().setUp()
        self.images = ["https://img.example/stalls.jpg"]

        def tavily(call):
            return net.Response(200, json.dumps({"results": [
                {"title": "Delhi food fest opens", "url": "https://foodtimes.example/x",
                 "content": "The Delhi street food festival opened with 200 stalls."}], "images": self.images}).encode())
        self.net.on("api.tavily.com", tavily)
        self.stalls = jpeg(900, 1000, "#AA3355")
        self.net.on("img.example/stalls.jpg", lambda call: net.Response(200, self.stalls))

    def made(self, did=1):
        return json.loads(self.conn.execute("SELECT made FROM ig_posts WHERE draft_id = ?", (did,)).fetchone()[0])

    def test_a_card_the_critic_finds_weak_is_drawn_again_with_another_picture(self):
        learn.add_rule(self.conn, "instagram: use the whole square, never big empty areas")
        self.critic_said = {"sheet": {"scores": {"1": 8, "2": 7}, "best": 1, "second": 0},
                            "looks": [{"shows": "A parked car.", "unrelated": True}, {"shows": "Stalls."}]}
        self.plan()
        made = self.made()
        self.assertEqual(made["photo_url"], "https://img.example/stalls.jpg", "the second picture, after the critic")
        self.assertIsNone(made["photo2_url"], "the picture the critic turned down is not beside it either")
        # 1.10.0: the corner and inset looks of the first picture passed code's checks; the critic turned the first
        # picture down, so the inset (the same picture) was never reviewed: the other picture was drawn next
        self.assertEqual([d["look"] for d in made["critic"]["drawings"]], ["corner", "inset", "split"])
        self.assertEqual((made["critic"]["score"], made["critic"]["rounds"], made["critic"]["ok"]), (8, 3, True))
        reviews = [x for x in self.critic_asked if "finished Instagram news card" in x]
        self.assertEqual(len(reviews), 2)
        self.assertIn("use the whole square, never big empty areas", self.write_system, "the writer knows his rules")
        self.assertEqual(len(list((self.home / "out" / "instagram").glob("*.jpg"))), 1, "only the chosen card is kept")
        self.assertFalse(list((self.home / "out" / "instagram" / "photos").glob("*")), "no picture left behind")
        card_text = igpost.preview_card(self.s, self.conn, self.home, 1).text
        self.assertIn("Critic: 8/10 after 3 drawings", card_text, "he sees what the critic thought")

    PASSES = [{"shows": "The festival's stalls."}]

    def test_a_second_picture_goes_in_the_corner_first(self):
        self.photo = jpeg(860, 860)                    # the story's own picture: square, like his phone card
        db.set_meta(self.conn, igpost.LOOKS_META, {"riyacooks": ["split"]})
        self.critic_said = {"looks": list(self.PASSES)}
        self.plan()
        made = self.made()
        p = self.conn.execute("SELECT layout FROM ig_posts WHERE draft_id = 1").fetchone()
        self.assertEqual(p["layout"], "corner", "his first choice (7 Dec 2026): template 2")
        self.assertEqual(made["photo2_url"], "https://img.example/stalls.jpg", "the second picture in its corner")
        self.assertEqual((made["critic"]["rounds"], made["critic"]["by"]), (2, "ai"), "two drawings passed code")
        self.assertGreaterEqual(made["critic"]["filled"], critic.FILL_MIN)

    def test_a_nested_card_the_ai_never_saw_is_not_taken(self):
        self.photo = jpeg(860, 860)
        db.set_meta(self.conn, igpost.LOOKS_META, {"riyacooks": ["split"]})
        self.plan()                                    # the AI that sees pictures doesn't answer
        made = self.made()
        p = self.conn.execute("SELECT layout FROM ig_posts WHERE draft_id = 1").fetchone()
        self.assertNotIn(p["layout"], ("corner", "inset"),
                         "code can't see a small photo on a face (12 Dec 2026: Doom's photo hid Thor's face)")
        reviews = [x for x in self.critic_asked if "finished Instagram news card" in x]
        self.assertGreaterEqual(len(reviews), 3, "the nested card was asked about twice, then a one-photo look")
        self.assertIn("the small photo with the white border hides a face", reviews[0], "it is told to look for it")

    def test_a_small_photo_on_a_face_means_a_look_with_one_photo(self):
        self.photo = jpeg(860, 860)
        db.set_meta(self.conn, igpost.LOOKS_META, {"riyacooks": ["split"]})
        self.critic_said = {"looks": [{"covers": True}, {"covers": False}]}
        self.plan()
        made = self.made()
        p = self.conn.execute("SELECT layout FROM ig_posts WHERE draft_id = 1").fetchone()
        self.assertNotIn(p["layout"], ("corner", "inset"))
        self.assertEqual(made["critic"]["drawings"][0]["look"], "corner")

    def test_the_ai_chooses_between_the_two_that_pass(self):
        self.critic_said = {"better": [{"better": "B"}, {"better": "A"}],      # B both times, swapped: the inset
                            "looks": list(self.PASSES)}
        self.plan()
        p = self.conn.execute("SELECT layout FROM ig_posts WHERE draft_id = 1").fetchone()
        self.assertEqual(p["layout"], "inset")
        asked = [x for x in self.critic_asked if "Two versions, A and B" in x]
        self.assertEqual(len(asked), 2, "asked twice, the second time swapped")
        self.assertFalse(list((self.home / "out" / "instagram" / "photos").glob("*")), "no sheet left behind")

    def test_two_answers_that_disagree_keep_his_order(self):
        self.critic_said = {"better": [{"better": "A"}, {"better": "A"}],      # always the first: no real choice
                            "looks": list(self.PASSES)}
        self.plan()
        p = self.conn.execute("SELECT layout FROM ig_posts WHERE draft_id = 1").fetchone()
        self.assertEqual(p["layout"], "corner")

    def test_the_best_drawing_is_kept_when_none_passes(self):
        self.critic_said = {"looks": [{"empty": True, "unclear": True}, {"empty": True},
                                      {"empty": True, "unclear": True, "damaged": True}]}
        self.plan()
        made = self.made()
        self.assertEqual((made["critic"]["score"], made["critic"]["ok"]), (5, False))
        self.assertEqual(len([x for x in self.critic_asked if "finished Instagram news card" in x]), igpost.REVIEWS)
        self.assertIn("still weak: little of the picture seen", igpost.preview_card(self.s, self.conn, self.home, 1).text)

    def test_searches_for_the_subject_itself(self):
        self.written = {**WRITTEN, "subject": "Delhi Food Fest", "subject_kind": "other"}
        self.plan()
        asked = [json.loads(c["body"])["query"] for c in self.net.calls if "tavily" in c["url"]]
        self.assertIn("Delhi Food Fest official images", asked)
        self.assertIn("Delhi Food Fest photo", asked)


class Lessons(Social):
    """His words on a post become a rule for every post after."""

    def setUp(self):
        super().setUp()
        self.edited = {"headline": "Can you eat at all 200 stalls?", "line": "The festival has 200 stalls this year.",
                       "caption": "Delhi's street food festival opened today with 200 stalls from across the country. "
                                  "It runs all weekend.\n\nWhich stall would you try first?",
                       "hook_kind": "question", "picture": "keep", "picture_search": "", "look": "",
                       "points": ["200 stalls", "All weekend"],
                       "lesson": "Use the whole square: a bigger picture, two pictures or short facts"}

    def ai(self, system, prompt):
        if "You change one Instagram post" in system:
            self.edit_system = system
            return self.edited
        return super().ai(system, prompt)

    def edit(self, change="you are not utilizing the space", now=PLAN + 600):
        return igpost.edit(self.s, self.conn, self.home, make_pool(self.conn), 1, change=change, now=now, put=self.put)

    def test_the_lesson_of_a_change_is_kept_for_every_post_after(self):
        self.plan()
        got = self.edit()
        self.assertEqual(got["lesson"], "Use the whole square: a bigger picture, two pictures or short facts")
        rules = learn.rules(self.conn, "instagram")
        self.assertEqual(len(rules), 1)
        self.assertEqual((rules[0]["state"], rules[0]["via"]), ("on", "edit"), "his own words: no yes needed")
        self.assertIn('(his words, ', rules[0]["text"])
        self.assertIn('"you are not utilizing the space")', rules[0]["text"])
        self.assertEqual(self.made()["answer"]["points"], ["200 stalls", "All weekend"])
        self.assertIsNotNone(got["critic"])
        self.edit(change="again, use the space")       # the same lesson twice is kept once
        self.assertEqual(len(learn.rules(self.conn, "instagram")), 1)
        self.assertIn("Use the whole square", igpost.taught(self.home, self.conn))
        self.assertIn("Use the whole square", self.edit_system, "the next change knows it too")

    def test_more_pictures_keeps_his_picture_and_adds_one_beside_it(self):
        self.plan()
        self.net.on("api.tavily.com", body={"results": [], "images": ["https://img2.example/stalls.jpg"]})
        self.net.on("img2.example/stalls.jpg", lambda call: net.Response(200, jpeg(900, 1000, "#335577")))
        self.edited = {**self.edited, "picture": "more", "picture_search": "Delhi food festival stalls", "lesson": ""}
        got = self.edit(change="use more than one picture")
        made = self.made()
        self.assertEqual((made["photo_url"], made["photo2_url"]),
                         ("https://img.example/fest.jpg", "https://img2.example/stalls.jpg"))
        self.assertEqual(got["look"], "corner", "his picture edge to edge, the new one in its corner")
        self.assertEqual(got["lesson"], "")
        self.assertEqual(learn.rules(self.conn, "instagram"), [], "a one-off change keeps no rule")

    def test_more_pictures_never_falls_back_to_one(self):
        self.plan()
        self.net.on("api.tavily.com", body={"results": [], "images": ["https://img2.example/a.jpg",
                                                                      "https://img3.example/b.jpg"]})
        self.net.on("img2.example/a.jpg", lambda call: net.Response(200, jpeg(900, 1000, "#335577")))
        self.net.on("img3.example/b.jpg", lambda call: net.Response(200, jpeg(1000, 1000, "#AA2211")))
        self.critic_said = {"looks": [{"shows": "?", "empty": True}, {"shows": "Two stalls."}]}
        self.edited = {**self.edited, "picture": "more", "picture_search": "Delhi food festival stalls", "lesson": ""}
        got = self.edit(change="use more than one picture")
        made = self.made()
        self.assertEqual(made["photo_url"], "https://img.example/fest.jpg")
        self.assertIn(made["photo2_url"], ("https://img2.example/a.jpg", "https://img3.example/b.jpg"),
                      "always two pictures")
        self.assertEqual((got["look"], got["critic"]["rounds"]), ("inset", 2), "the critic asked for another look")
        self.assertTrue(all(d["two"] for d in got["critic"]["drawings"]), "every drawing had two pictures")

    def test_a_post_from_before_names_its_subject_for_the_picture_search(self):
        self.plan()
        self.conn.execute("UPDATE ig_posts SET made = ? WHERE draft_id = 1", (json.dumps(
            {"answer": {}, "facts": "", "sources": [], "photo_url": "https://img.example/fest.jpg"}),))
        self.edited = {**self.edited, "picture": "new", "picture_search": "", "subject": "Delhi Food Fest",
                       "subject_kind": "other", "lesson": ""}
        self.net.on("api.tavily.com", body={"results": [], "images": []})
        self.edit(change="use a different picture")
        asked = [json.loads(c["body"])["query"] for c in self.net.calls if "tavily" in c["url"]]
        self.assertIn("Delhi Food Fest official images", asked)
        self.assertEqual(self.made()["answer"]["subject"], "Delhi Food Fest")

    def made(self, did=1):
        return json.loads(self.conn.execute("SELECT made FROM ig_posts WHERE draft_id = ?", (did,)).fetchone()[0])


class Rules(Base):
    def test_instagram_is_a_place_for_his_rules(self):
        r = learn.add_rule(self.conn, "insta: always use the film's own pictures")
        self.assertEqual((r["place"], r["text"]), ("instagram", "always use the film's own pictures"))
        self.assertIn("[Instagram posts] always use the film's own pictures", learn.rules_text(self.conn))
        self.assertEqual(learn.block(self.conn, "linkedin"), "", "an Instagram rule stays on Instagram")

    def test_lessons_are_capped_and_never_crowd_out_his_own_rules(self):
        import hashlib
        for k in range(learn.MAX_LESSONS + 3):
            learn.add_lesson(self.conn, "instagram", "Lesson " + hashlib.sha1(str(k).encode()).hexdigest(), "his words",
                             1000 + k)
        mine = [r for r in learn.rules(self.conn, "instagram") if r["via"] == "edit"]
        self.assertEqual(len(mine), learn.MAX_LESSONS)
        self.assertTrue(mine[0]["text"].startswith("Lesson " + hashlib.sha1(b"3").hexdigest()), "the oldest went first")
        learn.add_lesson(self.conn, "instagram", "Lesson " + hashlib.sha1(b"17").hexdigest() + " again", "")
        self.assertEqual(len([r for r in learn.rules(self.conn, "instagram") if r["via"] == "edit"]), learn.MAX_LESSONS,
                         "one like a lesson already kept is not kept twice")
        self.assertEqual(learn.add_lesson(self.conn, "instagram", "short"), "", "too short to be a lesson")
