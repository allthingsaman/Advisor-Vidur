"""Vidur 1.10.0 (his words, 7 Dec 2026): the new Instagram cards. His template order ("template number 2, then template
number 1 and 3 … then template number 4"; never "two photo above and below"; never "only text"), the taller 4:5 size,
colours from each photo that always read ("pink is not readable"; "don't attach a single color to the channel"), no
head cut and no face covered ("the head of the Doctor Doom is being cut out … if you have any way to found this problem
prior before you send to AI"), never the same picture twice ("you used same image for all the doomsday post"), the
source on the card and in the caption ("like Google News"), fan art credited. No keys, no internet."""
from __future__ import annotations

import json
import random
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from vidur.publish import colour, critic, design, igpost, picture, vision

from .helpers import Base


def _pillow(test):
    try:
        import PIL  # noqa: F401
    except ImportError:
        test.skipTest("no Pillow in this Python")


def scene(path: Path, size=(1200, 800), seed=1, base=(30, 60, 120)) -> Path:
    """A picture with shapes in it (a fingerprint needs something to see; a plain colour is 'flat')."""
    from PIL import Image, ImageDraw
    rnd = random.Random(seed)
    img = Image.new("RGB", size, base)
    d = ImageDraw.Draw(img)
    w, h = size
    for _ in range(40):
        x, y = rnd.randrange(w), rnd.randrange(h)
        r = rnd.randrange(20, max(21, w // 5))
        d.ellipse([x - r, y - r, x + r, y + r], fill=tuple(rnd.randrange(256) for _ in range(3)))
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, "JPEG", quality=92)
    return path


class Colours(unittest.TestCase):
    def test_the_two_contrast_measures(self):
        self.assertAlmostEqual(colour.ratio((255, 255, 255), (0, 0, 0)), 21.0, places=1)
        self.assertLess(colour.apca((255, 255, 255), (0, 0, 0)), -100, "white on black: a big negative Lc")
        self.assertGreater(colour.apca((0, 0, 0), (255, 255, 255)), 100)
        self.assertTrue(colour.passes((255, 255, 255), (17, 17, 17), "subline"))
        self.assertFalse(colour.passes((255, 64, 160), (17, 17, 17), "subline"), "pink small words on a dark photo: "
                         "his word, 'pink is not readable'")

    def test_plates_and_tints_always_read(self):
        for accent in colour.CURATED + ((255, 64, 160), (255, 230, 0), (0, 200, 255)):
            self.assertTrue(colour.passes(colour.WHITE, colour.plate(accent), "plate"), accent)
            lit = colour.tint(accent, (20, 20, 28))
            self.assertTrue(colour.passes(lit, (20, 20, 28), "highlight"), accent)

    def test_the_accent_comes_from_the_photo_but_never_from_skin(self):
        _pillow(self)
        from PIL import Image
        img = Image.new("RGB", (200, 200), (222, 170, 140))        # skin
        img.paste(Image.new("RGB", (60, 200), (20, 160, 60)), (0, 0))    # and a green strip
        got = colour.palette(img)
        self.assertTrue(got["from_photo"])
        self.assertGreater(got["accent"][1], got["accent"][0], "green, not the skin's orange")
        grey = colour.palette(Image.new("RGB", (100, 100), (128, 128, 128)))
        self.assertFalse(grey["from_photo"])
        self.assertIn(grey["accent"], colour.CURATED)

    def test_cards_do_not_all_get_one_colour(self):
        _pillow(self)
        from PIL import Image
        seen = {colour.palette(Image.new("RGB", (80, 80), c))["accent"]
                for c in ((200, 30, 30), (30, 200, 30), (30, 30, 200), (200, 200, 30), (120, 30, 200))}
        self.assertGreaterEqual(len(seen), 4, "his word: 'don't attach a single color to the channel'")


class Cards(unittest.TestCase):
    def setUp(self):
        _pillow(self)
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.wide = str(scene(self.dir / "wide.jpg", (1600, 900), 1))
        self.tall = str(scene(self.dir / "tall.jpg", (800, 1200), 2, (120, 40, 40)))

    def spec(self, look, **kw):
        return {"kit": 2, "look": look, "photo": self.wide, "photo2": self.tall, "big": "Avengers Doomsday crosses "
                "Rs 1,000 crore in 10 days", "hi": ["Rs 1,000 crore"], "small": "The film made Rs 1,000 crore "
                "worldwide in its first ten days.", "points": ["Rs 1,000 crore", "10 days"],
                "footer": "Source: Google News · 7 Dec 2026", "label": "@riya.cooks", "out": str(self.dir / f"{look}.jpg"),
                **kw}

    def test_every_look_is_four_by_five_and_every_word_reads(self):
        from PIL import Image
        for look in design.LOOKS:
            out = design.post(self.spec(look, photo=None if look == "text" else self.wide))
            with Image.open(out) as img:
                self.assertEqual(img.size, (1080, 1350), look)
            notes = json.loads(Path(out).with_suffix(".json").read_text())
            self.assertEqual(notes["unreadable"], [], look)
            self.assertFalse(notes["cut"], look)
            self.assertEqual(notes["look"], look)
            self.assertIn("contrast", notes)

    def test_a_face_is_never_cut_or_covered_by_the_second_photo(self):
        face = [[0.62, 0.12, 0.74, 0.34]]                # a face high on the right: where the corner photo would go
        out = design.post(self.spec("corner", faces=face))
        notes = json.loads(Path(out).with_suffix(".json").read_text())
        self.assertEqual((notes["faces_cut"], notes["faces_covered"]), (0, 0), "the photo moves, or the second "
                         "photo goes to the other corner")

    def test_a_group_keeps_its_biggest_faces_and_counts_only_sliced_ones(self):
        from PIL import Image
        img = Image.new("RGB", (1600, 900), (40, 40, 40))
        row = [[0.05 + k * 0.15, 0.2, 0.15 + k * 0.15, 0.45] for k in range(6)]    # six faces across a wide poster
        row[2] = [0.33, 0.15, 0.47, 0.5]                                            # the hero, a little bigger
        _, info = design.fit(img, (1600, 900), 360, 440, row, None, design.HEADROOM["small"])
        self.assertEqual((info["cut"], len(info["keep"])), (0, 3), "a small crop: the hero and the faces that fit "
                         "with it, the edges between faces")
        three = [[0.15, 0.2, 0.40, 0.5], [0.40, 0.2, 0.65, 0.5], [0.65, 0.2, 0.90, 0.5]]   # three big faces, touching
        _, info = design.fit(img, (1600, 900), 360, 440, three, None, design.HEADROOM["small"])
        self.assertGreaterEqual(info["cut"], 1, "one of three faces sliced by the edge: that drawing is not used")
        centred = [[0.22 + k * 0.1, 0.2, 0.30 + k * 0.1, 0.45] for k in range(6)]
        _, info = design.fit(img, (1600, 900), 1080, 900, centred, None, design.HEADROOM["split"])
        self.assertEqual((info["cut"], len(info["keep"])), (0, 6), "shown big, the whole group fits")

    def test_one_picture_twice_is_drawn_once(self):
        out = design.post(self.spec("corner", photo2=self.wide))
        self.assertEqual(json.loads(Path(out).with_suffix(".json").read_text())["look"], "split")

    def test_a_photo_that_cannot_be_opened_is_refused(self):
        with self.assertRaises(ValueError):
            design.post(self.spec("split", photo=str(self.dir / "missing.jpg")))


class Fingerprints(unittest.TestCase):
    def setUp(self):
        _pillow(self)
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, True)

    def test_a_copy_at_another_size_is_the_same_picture_and_another_is_not(self):
        from PIL import Image, ImageOps
        a = scene(self.dir / "a.jpg", (1600, 900), 7)
        with Image.open(a) as img:
            img.resize((640, 360)).save(self.dir / "small.jpg", "JPEG", quality=60)
            ImageOps.mirror(img).save(self.dir / "mirror.jpg", "JPEG")
            img.crop((60, 30, 1540, 870)).save(self.dir / "crop.jpg", "JPEG")
        b = scene(self.dir / "b.jpg", (1600, 900), 8)
        pa = vision.prints(str(a))
        for name in ("small", "mirror", "crop"):
            self.assertTrue(vision.same(pa, vision.prints(str(self.dir / f"{name}.jpg"))), name)
        self.assertFalse(vision.same(pa, vision.prints(str(b))))

    def test_a_plain_picture_matches_nothing(self):
        from PIL import Image
        Image.new("RGB", (400, 300), (200, 40, 40)).save(self.dir / "red.jpg")
        Image.new("RGB", (400, 300), (40, 40, 200)).save(self.dir / "blue.jpg")
        red, blue = vision.prints(str(self.dir / "red.jpg")), vision.prints(str(self.dir / "blue.jpg"))
        self.assertTrue(red["flat"])
        self.assertFalse(vision.same(red, blue), "every plain picture has the same fingerprint: it says nothing")

    def test_without_opencv_there_is_no_recut_check_and_no_face_finder(self):
        with mock.patch.object(vision, "cv2", lambda: None):
            self.assertIsNone(vision.recut(["a.jpg"], ["b.jpg"]))
            self.assertIsNone(vision.faces("a.jpg", "model.onnx"))

    def test_a_recut_of_the_same_art_is_found_with_opencv(self):
        if vision.cv2() is None:
            self.skipTest("no OpenCV in this Python (the server has it)")
        from PIL import Image
        a = scene(self.dir / "a.jpg", (1600, 900), 3)
        with Image.open(a) as img:
            img.crop((200, 0, 1400, 900)).resize((800, 600)).save(self.dir / "recut.jpg", "JPEG", quality=70)
        b = scene(self.dir / "b.jpg", (1600, 900), 4)
        self.assertEqual(vision.recut([str(self.dir / "recut.jpg"), str(b)], [str(a)]), [0])

    def test_the_sheet_of_two_cards(self):
        a, b = scene(self.dir / "a.jpg", (1080, 1350), 5), scene(self.dir / "b.jpg", (1080, 1350), 6)
        out = vision.run({"vision": "pairup", "a": str(a), "b": str(b), "out": str(self.dir / "ab.jpg")})
        self.assertTrue(Path(out).is_file())
        with self.assertRaises(ValueError):
            vision.run({"vision": "nothing"})


class Fresh(Base):
    """A picture used before never comes back, at any size (his word: "you used same image for all the doomsday
    post")."""

    def setUp(self):
        super().setUp()
        _pillow(self)
        self.home = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.home, True)
        from vidur.settings import Settings
        self.s = Settings({})
        used = scene(self.home / "used.jpg", (1600, 900), 11)
        self.conn.execute("INSERT INTO ig_posts (draft_id, account, slot_at, story, made) VALUES (1, 'a', ?, 's', ?)",
                          (1000, json.dumps({"answer": {"subject": "Avengers: Doomsday"},
                                             "prints": [vision.prints(str(used))], "copies": [str(used)]})))
        from PIL import Image
        with Image.open(used) as img:
            img.resize((800, 450)).save(self.home / "copy.jpg", "JPEG", quality=70)

    def pic(self, path):
        return {"path": str(path), "url": "https://x/" + Path(path).name, "size": [1600, 900]}

    def test_a_copy_of_a_used_picture_is_dropped(self):
        new = scene(self.home / "new.jpg", (1600, 900), 12)
        got = igpost.fresh(self.s, self.conn, self.home, [self.pic(self.home / "copy.jpg"), self.pic(new)],
                           "Avengers Doomsday", 2000)
        self.assertEqual([Path(p["path"]).name for p in got], ["new.jpg"])
        self.assertFalse((self.home / "copy.jpg").exists(), "the copy's file is removed")
        self.assertIn("prints", got[0])

    def test_two_copies_in_one_set_are_one_picture(self):
        a = scene(self.home / "a.jpg", (1600, 900), 13)
        from PIL import Image
        with Image.open(a) as img:
            img.resize((900, 506)).save(self.home / "a-small.jpg", "JPEG")
        got = igpost.fresh(self.s, self.conn, self.home, [self.pic(a), self.pic(self.home / "a-small.jpg")], "", 2000)
        self.assertEqual(len(got), 1)

    def test_the_recut_check_goes_only_to_the_same_subject(self):
        asked = []
        real = igpost.card.helper

        def helper(settings, spec, timeout=120):
            if spec.get("vision") == "recut":
                asked.append(spec["used"])
                return []
            return real(settings, spec, timeout)
        new = scene(self.home / "new.jpg", (1600, 900), 14)
        with mock.patch.object(igpost.card, "helper", helper):
            igpost.fresh(self.s, self.conn, self.home, [self.pic(new)], "Avengers Doomsday", 2000)
            igpost.fresh(self.s, self.conn, self.home, [self.pic(new)], "GTA 6", 2000)
        self.assertEqual(asked, [[str(self.home / "used.jpg")]], "only Doomsday's used pictures, for Doomsday")


class Options(unittest.TestCase):
    """His order of the looks (7 Dec 2026)."""

    def p(self, w, h, score=8):
        return {"path": f"/x/{w}x{h}-{score}.jpg", "size": [w, h], "score": score}

    def test_his_order(self):
        a, b = self.p(1600, 900), self.p(1200, 800)
        looks = [o[2] for o in igpost._options([a, b])]
        self.assertEqual(looks[:5], ["corner", "inset", "split", "framed", "photo"], "template 2, then 1 and 3")
        self.assertNotIn("text", looks, "never only text when there is a picture")

    def test_two_tall_product_pictures_go_side_by_side_first(self):
        a, b = self.p(800, 1400), self.p(900, 1500)
        self.assertEqual(igpost._options([a, b], kind="other")[0][2], "pair", "his word: 'in case of the phone'")
        self.assertEqual(igpost._options([a, b], kind="movie")[0][2], "corner")

    def test_after_a_nested_post_the_other_looks_take_turns_for_two_posts(self):
        a, b = self.p(1600, 900), self.p(1200, 800)
        after = [o[2] for o in igpost._options([a, b], last=["split", "corner"])]
        self.assertNotIn(after[0], ("corner", "inset"), "his word, 12 Dec: 'way too much the nested layout'")
        self.assertEqual(after[0], "framed", "the look least used lately comes first")
        self.assertIn("corner", after, "corner stays, after the others, for when they cut a head")
        self.assertNotIn(igpost._options([a, b], last=["corner", "split"])[0][2], ("corner", "inset"),
                         "still resting one post later")
        self.assertEqual(igpost._options([a, b], last=["corner", "split", "framed"])[0][2], "corner",
                         "then a nested look again: about one post in three")
        self.assertNotIn(igpost._options([a, b], last=["framed", "inset"])[0][2], ("corner", "inset"),
                         "the inset look (a small photo on a framed one) is nested too")

    def test_a_week_of_posts_is_about_one_nested_in_three(self):
        a, b = self.p(1600, 900), self.p(1200, 800)
        looks: list = []
        for _ in range(12):
            looks.append(igpost._options([a, b], last=looks[-5:])[0][2])
        self.assertEqual(sum(x in ("corner", "inset") for x in looks), 4, looks)
        self.assertGreaterEqual(len(set(looks)), 4, "the other looks take turns")

    def test_the_last_look_goes_behind_its_rank(self):
        a, b = self.p(1600, 900), self.p(1200, 800)
        self.assertEqual([o[2] for o in igpost._options([a, b], last="split")][:4], ["corner", "inset", "framed", "split"])

    def test_his_asked_look_and_only_two_pictures(self):
        a, b = self.p(1600, 900), self.p(1200, 800)
        self.assertEqual(igpost._options([a, b], look="pair")[0][2], "pair")
        self.assertEqual(igpost._options([a, b], look="side by side")[0][2], "pair")
        self.assertIn("corner", [o[2] for o in igpost._options([a, b], look="pair")], "the others after it")
        self.assertTrue(all(o[1] is not None for o in igpost._options([a, b], two=True)))
        self.assertEqual(igpost._options([]), [(None, None, "text")], "no picture at all: the words alone")


class SeeThrough(unittest.TestCase):
    """A see-through picture (1.24.0): the Gaming card of 21 Dec 2026 showed headphones on black with white stripes."""

    def setUp(self):
        _pillow(self)

    def test_a_see_through_picture_is_laid_on_a_plain_colour(self):
        from PIL import Image, ImageDraw
        img = Image.new("RGBA", (100, 100), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        for y in range(0, 100, 9):                       # what the file keeps under its see-through part
            d.line([0, y, 99, y], fill=(255, 255, 255, 0), width=3)
        d.ellipse([30, 30, 70, 70], fill=(20, 20, 20, 255))
        got = vision.flat(img)
        self.assertEqual({got.getpixel((5, y)) for y in range(0, 100, 5)}, {(255, 255, 255)}, "no stripes")
        self.assertEqual(got.getpixel((50, 50)), (20, 20, 20))
        white = Image.new("RGBA", (100, 100), (255, 255, 255, 0))
        ImageDraw.Draw(white).ellipse([30, 30, 70, 70], fill=(255, 255, 255, 255))
        self.assertLess(vision.flat(white).getpixel((5, 5))[0], 60, "a white logo gets a dark ground, or it is gone")

    def test_a_plain_picture_stays_as_it_is(self):
        from PIL import Image
        self.assertEqual(vision.flat(Image.new("RGB", (9, 9), "#335577")).getpixel((1, 1)), (0x33, 0x55, 0x77))
        self.assertEqual(vision.flat(Image.new("RGBA", (9, 9), (1, 2, 3, 255))).getpixel((1, 1)), (1, 2, 3))
        self.assertEqual(vision.flat(Image.new("RGBA", (9, 9), (1, 2, 3, 0))).getpixel((1, 1)), (255, 255, 255))

    def test_the_drawing_opens_pictures_that_way(self):
        import tempfile
        from PIL import Image
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "p.png"
            Image.new("RGBA", (40, 40), (0, 0, 0, 0)).save(path)
            for opened in (vision._open(str(path)), design._open(str(path))[0]):
                self.assertEqual(opened.getpixel((5, 5)), (255, 255, 255))


class Judging(Base):
    def test_code_measures_before_any_ai(self):
        m = {"filled": 0.9, "cut": False, "unreadable": ["subline"], "faces_cut": 1, "faces_covered": 1}
        self.assertEqual(critic.measured(m, {"url": "x"}, False, "Doomsday"),
                         ["hard to read", "head cut", "words on a face"])
        self.assertTrue(set(critic.measured(m, {"url": "x"}, False, "")) <= set(critic.HARD))

    def test_the_ai_must_prefer_one_card_both_ways(self):
        answers = []
        with mock.patch.object(critic, "_see", lambda *a, **k: answers.pop(0)), \
                mock.patch.object(critic.card, "helper", lambda s, spec, timeout=120: spec["out"]):
            answers[:] = [{"better": "B"}, {"better": "A"}]
            self.assertEqual(critic.better(None, object(), "/tmp", "a.jpg", "b.jpg", about="x"), 1)
            answers[:] = [{"better": "A"}, {"better": "B"}]
            self.assertEqual(critic.better(None, object(), "/tmp", "a.jpg", "b.jpg", about="x"), 0)
            answers[:] = [{"better": "A"}, {"better": "A"}]
            self.assertIsNone(critic.better(None, object(), "/tmp", "a.jpg", "b.jpg", about="x"), "it always picks "
                              "the first: no real choice")
        self.assertIsNone(critic.better(None, None, "/tmp", "a.jpg", "b.jpg", about="x"), "no AI")

    def test_the_ai_may_see_a_head_cut(self):
        with mock.patch.object(critic, "_opinions", lambda *a, **k: [{"shows": "A hood.", "head_cut": True}]):
            got = critic.review(None, object(), "/tmp", "x.jpg", {"filled": 0.9, "look": "corner", "contrast": {}},
                                about="x", subject="", photo={"credit": "TMDB", "source": "tmdb"}, background=False)
        self.assertFalse(got["ok"])
        self.assertEqual((got["problems"], got["fix"]), (["head cut"], "other look"))


class Faces(unittest.TestCase):
    def test_opencv_faces_first_and_the_ai_adds_what_it_misses(self):
        exact = [[0.40, 0.10, 0.50, 0.30]]
        ai = {"faces": [[0.41, 0.11, 0.49, 0.29], [0.70, 0.20, 0.80, 0.45]], "subject": [0.3, 0.0, 0.9, 1.0]}
        with mock.patch.object(picture, "_subjects_ai", lambda *a: ai), \
                mock.patch("vidur.publish.card.helper", lambda *a, **k: exact):
            got = picture.subjects(None, None, "/tmp", "x.jpg")
        self.assertEqual(got["faces"], [exact[0], [0.70, 0.20, 0.80, 0.45]], "the same face once; a mask OpenCV "
                         "missed is kept")
        self.assertEqual(got["subject"], ai["subject"])

    def test_without_opencv_the_ai_alone(self):
        ai = {"faces": [[0.1, 0.1, 0.2, 0.2]], "subject": None}
        with mock.patch.object(picture, "_subjects_ai", lambda *a: ai), \
                mock.patch("vidur.publish.card.helper", lambda *a, **k: None):
            self.assertEqual(picture.subjects(None, None, "/tmp", "x.jpg"), ai)


class Credits(unittest.TestCase):
    def test_google_news_when_the_story_names_no_source(self):
        text = igpost.caption_of({"caption": "Big news.\n\nWhat do you expect next?"}, {"sources": []}, "", {}, "- V")
        self.assertIn("Source: Google News", text)

    def test_fan_art_is_credited_as_fan_art(self):
        photo = {"by": "TMDB", "second_by": "ArtStation"}
        text = igpost.caption_of({"caption": "Big news."}, {"sources": ["Variety"]}, "", {}, "- V", photo)
        self.assertIn("Source: Variety\nPicture: TMDB\nFan art: ArtStation", text)
        self.assertEqual(picture._pretty("https://cdna.artstation.com/p/assets/images/x.jpg"), "ArtStation")
        self.assertEqual(picture._pretty("https://cdn.mos.cms.example.net/x.jpg"), "example.net")
        self.assertEqual(picture._pretty("https://img.news.example.co.in/x.jpg"), "example.co.in")

    def test_the_source_on_the_card(self):
        self.assertEqual(igpost._named(["Variety"], {}), "Variety")
        self.assertEqual(igpost._named(["दैनिक भास्कर"], {"second_source": "Bollywood Hungama"}), "Bollywood Hungama")
        self.assertEqual(igpost._named([], {}), "Google News")

    def test_lines_the_code_adds_itself_are_not_written_twice(self):
        got = igpost.hooked({"headline": "Ramayana crosses Rs 1,900 crore", "caption": "It crossed Rs 1,900 crore.\n"
                             "Is it the year's biggest?\n\nSource: The Times of India\n#Ramayana #BoxOffice"})
        self.assertEqual(got["caption"], "It crossed Rs 1,900 crore.\nIs it the year's biggest?")
        self.assertEqual(picture._pretty("https://fl-i.thgim.com/public/x.jpg"), "The Hindu")
        again = igpost.hooked({"headline": "Ramayana crosses Rs 1,900 crore", "caption": "It crossed Rs 1,900 crore. "
                               "Is it the year's biggest?\n\nSource: TOI\n\nHit or miss for you? Tell us why."})
        self.assertEqual(again["caption"], "It crossed Rs 1,900 crore. Is it the year's biggest?", "one question")

    def test_the_new_film_before_an_old_one_of_the_same_name(self):
        items = [{"title": "Ramayana", "release_date": "1987-01-25", "poster_path": "/old.jpg"},
                 {"title": "Ramayana: Part One", "release_date": "2026-11-08", "poster_path": "/new.jpg"},
                 {"title": "Ramayana: The Legend", "release_date": "1993-01-01"},
                 {"title": "Mahabharata", "release_date": "2026-01-01"}]
        got = [x["title"] for x in picture._recent_first(items, "Ramayana", this_year=2026)]
        self.assertEqual(got, ["Ramayana: Part One", "Ramayana"], "an old title with a colon is not the subject")
        self.assertEqual([x["title"] for x in picture._recent_first(items[:1], "Ramayana", 2026)], ["Ramayana"])

    def test_the_rupee_sign_stays_on_the_card(self):
        self.assertEqual(igpost.points({"points": ["₹100 crore advance"]}, "₹100 crore"), ["₹100 crore advance"])


if __name__ == "__main__":
    unittest.main()
