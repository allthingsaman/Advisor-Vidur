"""Vidur 1.8.4 (his word, 6 Dec 2026): several Tavily keys used in turn with no daily limit on the posts' searches
("if one ends, you can use the other one, and so on"), one plain line when a post's time passes with no post, a wide
picture first or two tall ones side by side ("if you are using vertical for any reason, use more than one image"),
a LinkedIn picture that is never plain unless he asks ("just don't keep it as blank"), and Gemini's video hours per
key. Everything here is pretend: no keys, no network."""
import datetime as dt
import json
import os
from pathlib import Path

from vidur import db, net, videomemory, websearch
from vidur.publish import card, drafts, igpost, picture, writer

from .helpers import DAY, NOW, Base, niche_settings, pool, settings
from .test_linkedin_edit import POINTS, EditBase, has_pillow
from .test_pictures import png_bytes

ENV = {"TAVILY_API_KEY": "tvly-ONE", "TAVILY_API_KEY_2": "tvly-TWO", "TAVILY_API_KEY_3": "tvly-THREE",
       "TAVILY_API_KEY_4": "tvly-TWO"}


class Rotation(Base):
    def setUp(self):
        super().setUp()
        self.s = settings()
        self.status: dict[str, int] = {}
        self.net.on("api.tavily.com/search", self.tavily)

    def tavily(self, call):
        status = self.status.get(call["headers"]["Authorization"].split()[-1], 200)
        body = {"results": [{"title": "A story", "url": "https://a.example/x", "content": "words"}]} \
            if status == 200 else {"detail": "no"}
        return net.Response(status, json.dumps(body).encode(), {})

    def used(self) -> list[str]:
        return [c["headers"]["Authorization"].split()[-1] for c in self.net.calls if "tavily" in c["url"]]

    def search(self, now=NOW, cap=None):
        return websearch.search(self.s, self.conn, "a story", cap, now=now, environ=ENV)

    def test_keys_go_by_number_with_the_chats_key_last_and_one_value_once(self):
        self.assertEqual([n for n, _ in websearch.all_keys(self.s, ENV)],
                         ["TAVILY_API_KEY_2", "TAVILY_API_KEY_3", "TAVILY_API_KEY"],
                         "Hermes' own chat search uses TAVILY_API_KEY: it goes last; _4 is _2 again")

    def test_a_used_up_key_rests_and_the_same_search_goes_to_the_next(self):
        self.status["tvly-TWO"] = 432
        found, why = self.search()
        self.assertEqual((why, len(found)), ("", 1))
        self.assertEqual(self.used(), ["tvly-TWO", "tvly-THREE"])
        self.assertEqual(websearch.set_aside(self.conn, NOW)["TAVILY_API_KEY_2"]["why"], "used up")
        self.search(NOW + 60)
        self.assertEqual(self.used()[-1], "tvly-THREE", "the resting key isn't asked again")
        self.assertEqual(websearch.used_today(self.s, self.conn, NOW + 60), 2, "one search counts once")
        self.status.clear()
        self.search(NOW + 12 * 3600 + 1)
        self.assertEqual(self.used()[-1], "tvly-TWO", "after 12 hours it is tried again")

    def test_all_used_up_is_said_once_a_day_and_a_wrong_key_once(self):
        self.status.update({"tvly-TWO": 432, "tvly-THREE": 401})
        self.assertEqual(self.search()[1], "")
        self.assertEqual(self.used(), ["tvly-TWO", "tvly-THREE", "tvly-ONE"])
        told = websearch.news(self.s, self.conn, NOW, ENV)
        self.assertEqual(len(told), 1)
        self.assertIn("TAVILY_API_KEY_3 (a wrong or closed key)", told[0])
        self.assertNotIn("tvly-", " ".join(told), "never a key's value")
        self.assertEqual(websearch.news(self.s, self.conn, NOW + 60, ENV), [], "told once")
        self.status["tvly-ONE"] = 433
        self.assertEqual(self.search(NOW + 120), ([], "used up"))
        told = websearch.news(self.s, self.conn, NOW + 180, ENV)
        self.assertEqual(len(told), 1)
        self.assertIn("all 3 Tavily keys are used up", told[0])
        self.assertEqual(websearch.news(self.s, self.conn, NOW + 240, ENV), [], "once a day")
        self.assertEqual(self.search(NOW + 300), ([], "used up"))
        self.assertEqual(len(self.used()), 4, "with every key resting, nothing is asked")

    def test_a_busy_key_rests_ten_minutes_and_is_not_called_used_up(self):
        self.status.update({"tvly-TWO": 429, "tvly-THREE": 429, "tvly-ONE": 429})
        self.assertEqual(self.search()[1], "Tavily refused the key (busy)")
        self.assertEqual(websearch.news(self.s, self.conn, NOW, ENV), [], "busy for a moment is no news")
        self.status.clear()
        self.assertEqual(self.search(NOW + 601)[1], "")

    def test_no_daily_limit_unless_one_is_set(self):
        db.set_meta(self.conn, websearch.META, {"day": websearch._day(self.s, NOW), "n": 500})
        self.assertEqual(self.search(cap=None)[1], "")
        self.assertEqual(self.search(cap=20), ([], "cap"))
        s = niche_settings()
        self.assertIsNone(s.get("instagram.posts.searches_per_day"), "the posts' searches have no daily limit")
        self.assertEqual(s.get("instagram.autodm_defaults.web_searches_per_day"), 200, "his word: 200 for auto-DMs")
        self.assertIsNone(writer.SUBJECT_SEARCHES)


class ClosedSlot(Base):
    def setUp(self):
        super().setUp()
        self.s = niche_settings()
        self.s.data.setdefault("instagram", {})["posts"] = {"accounts": {"riya": {"times": ["20:00"]}}}
        day = dt.datetime.fromtimestamp(NOW, self.s.tz).date()
        self.slot = igpost.slots(self.s, {"times": ["20:00"]}, day)[0]
        self.key = f"riya@{self.slot}"

    def tries(self, n, why=("the AI could not pick a story", "no second source could be looked up: x")):
        db.set_meta(self.conn, "igpost_tried", {self.key: n})
        db.set_meta(self.conn, "igpost_why", {self.key: list(why)})

    def test_a_slot_that_closed_after_a_try_or_two_says_so_once(self):
        self.tries(2)
        self.assertEqual(igpost.closed(self.s, self.conn, self.slot - 20 * 60), [], "still time to plan it")
        got = igpost.run(self.s, self.conn, None, None, now=self.slot - 10 * 60)
        self.assertEqual(got, ["Vidur · no Instagram post on riya at 8:00 PM: no second source could be looked up: "
                               "x."])
        self.assertEqual(igpost.run(self.s, self.conn, None, None, now=self.slot - 5 * 60), [], "told once")

    def test_no_line_when_three_tries_already_told_or_it_was_posted_or_never_tried(self):
        self.tries(3)
        self.assertEqual(igpost.closed(self.s, self.conn, self.slot), [])
        self.tries(0)
        self.assertEqual(igpost.closed(self.s, self.conn, self.slot), [])
        self.tries(1)
        did = drafts.add(self.conn, "A post.", made_by="vidur", now=NOW)
        self.conn.execute("INSERT INTO ig_posts (draft_id, account, slot_at) VALUES (?, 'riya', ?)", (did, self.slot))
        self.assertEqual(igpost.closed(self.s, self.conn, self.slot), [])


class WideFirst(Base):
    def setUp(self):
        super().setUp()
        import tempfile
        self.home = Path(tempfile.mkdtemp())
        sizes = {"tall1": (800, 1200), "tall2": (820, 1230), "copy": (800, 1200), "wide": (1600, 900)}
        for name, (w, h) in sizes.items():
            self.net.on(f"img.example/{name}.png", body=png_bytes(w, h))

    def find(self, *names):
        return picture.find(settings(), self.home, {}, {"url": ""}, [],
                            [f"https://img.example/{n}.png" for n in names], "t", order=("search",))

    def photos(self):
        return sorted(p.name for p in (self.home / "out" / "instagram" / "photos").iterdir())

    def test_a_wide_picture_wins_over_a_tall_one_found_first(self):
        got = self.find("tall1", "wide")
        self.assertEqual((got["url"].rsplit("/", 1)[1], got["second"]), ("wide.png", None))
        self.assertEqual(self.photos(), ["t.png"], "the tall one is not kept")

    def test_two_different_tall_pictures_come_together_and_one_poster_twice_does_not(self):
        got = self.find("tall1", "tall2")
        self.assertTrue(picture.is_tall(got["size"]))
        self.assertEqual(Path(got["second"]).name, "t-2.png")
        self.assertEqual(igpost.choose_look(self.conn, "riya", got, ""), "pair")
        for p in self.photos():
            (self.home / "out" / "instagram" / "photos" / p).unlink()
        got = self.find("tall1", "copy")
        self.assertIsNone(got["second"], "the same size twice is one poster twice")


class Drawing(Base):
    def setUp(self):
        super().setUp()
        if not has_pillow():
            self.skipTest("no Pillow here")
        import tempfile
        from PIL import Image
        self.dir = Path(tempfile.mkdtemp())
        self.red, self.blue = str(self.dir / "red.jpg"), str(self.dir / "blue.jpg")
        Image.new("RGB", (800, 1200), "#CC2222").save(self.red)
        Image.new("RGB", (800, 1200), "#2244CC").save(self.blue)

    def test_two_tall_pictures_side_by_side_and_one_alone_fills_the_square(self):
        from PIL import Image
        spec = {"big": "A film crosses Rs 20 crore", "small": "A slow start.", "footer": "Source: X",
                "layout": "pair", "photo": self.red, "photo2": self.blue, "out": str(self.dir / "pair.jpg")}
        with Image.open(card.post(spec)) as img:
            self.assertEqual(img.size, (1080, 1080))
            left, right = img.getpixel((300, 300)), img.getpixel((780, 300))
        self.assertGreater(left[0], left[2], "red on the left")
        self.assertGreater(right[2], right[0], "blue on the right")
        with Image.open(card.post({**spec, "photo2": self.red, "out": str(self.dir / "one.jpg")})) as img:
            self.assertEqual(img.size, (1080, 1080), "one poster twice: the photo look, the square filled")

    def test_a_list_card_over_a_photo_and_without_one(self):
        from PIL import Image
        out = card.draw("1.4 to 1.8", "", "Riya", str(self.dir / "list.png"), points=POINTS, photo=self.red)
        with Image.open(out) as img:
            self.assertNotEqual(img.getpixel((5, 5)), (15, 23, 42), "the photo is behind the words")
        out = card.draw("1.4 to 1.8", "", "Riya", str(self.dir / "plain.png"), points=POINTS,
                        photo=str(self.dir / "missing.jpg"))
        with Image.open(out) as img:
            self.assertEqual(img.getpixel((5, 5)), (15, 23, 42), "no photo: the plain colour")


class NeverPlain(EditBase):
    def setUp(self):
        super().setUp()
        keys = self.tmp / "keys.env"
        keys.write_text("TAVILY_API_KEY=tvly-FAKE\n")
        os.environ["VIDUR_KEYS_FILE"] = str(keys)
        self.addCleanup(lambda: os.environ.pop("VIDUR_KEYS_FILE", None))
        self.net.on("api.tavily.com", body={"results": [], "images": [
            "https://www.shutterstock.com/image-photo/desk-1.jpg", "https://img.example/desk.jpg",
            "https://images.unsplash.com/photo-desk.jpg"]})
        self.net.on("images.unsplash.com/photo-desk.jpg", body=png_bytes(1600, 1000))
        self.net.on("img.example/desk.jpg", body=png_bytes(1600, 1000))

    def queries(self):
        return [json.loads(c["body"])["query"] for c in self.net.calls if "tavily" in c["url"]]

    def test_a_list_card_sits_over_a_free_photo_never_a_stock_watermark(self):
        if not has_pillow():
            self.skipTest("no Pillow here")
        self.ai(picture={"card_big": "ClipKaro this week", "points": POINTS, "background": "laptop with code"})
        got = self.edit(idea="a timeline of the releases with icons")
        self.assertEqual(got["picture"], "a list card with icons over a photo")
        self.assertEqual(self.queries(), ["laptop with code photo"])
        pictures = [c["url"] for c in self.net.calls if "tavily" not in c["url"] and "groq" not in c["url"]]
        self.assertEqual(pictures[0], "https://images.unsplash.com/photo-desk.jpg", "a free photo site first")
        self.assertFalse(any("shutterstock" in u for u in pictures), "stock sites put watermarks on theirs")
        self.assertEqual(list((self.tmp / "out" / "instagram" / "photos").iterdir()), [], "the photo is not kept")

    def test_plain_only_when_he_asks_and_it_stays_plain_when_the_words_change(self):
        self.ai()
        got = self.edit(idea="remove the image and make it plain")
        self.assertEqual(got["picture"], "the plain card, as you asked")
        self.assertIn(writer.PLAIN_TAG + ".png", got["image"])
        self.assertEqual(self.queries(), [], "no photo is looked for")
        got = self.edit(change="say it now rounds the corners")
        self.assertEqual(got["picture"], "the plain card, as you asked")
        self.assertFalse(writer.wants_plain("a laptop with code behind the words"))
        self.assertFalse(writer.wants_plain("explain the plan"))


class GeminiHours(Base):
    def test_each_gemini_key_adds_its_own_free_hours(self):
        one = pool(self.conn, env={"GEMINI_API_KEY": "AIzaFAKEone0000000001"})
        two = pool(self.conn, env={"GEMINI_API_KEY": "AIzaFAKEone0000000001", "GEMINI_API_KEY_2": "AIzaFAKEtwo0002",
                                   "GEMINI_API_KEY_3": "AIzaFAKEone0000000001"})
        self.assertEqual((videomemory.gemini_keys(one), videomemory.gemini_keys(two)), (1, 2), "one value counts once")
        db.set_meta(self.conn, videomemory.GEMINI_META,
                    {"day": videomemory._gemini_day(NOW), "seconds": int(7.5 * 3600)})
        s = settings()
        with self.assertRaises(videomemory.VideoError) as e:
            videomemory.watch(s, self.conn, one, "abc", "A video", "Riya", 600, NOW)
        self.assertIn("free hours", str(e.exception))
        self.net.on("generativelanguage.googleapis.com", status=500, body={"error": {"message": "x"}})
        with self.assertRaises(videomemory.VideoError) as e:
            videomemory.watch(s, self.conn, two, "abc", "A video", "Riya", 600, NOW + DAY // 2)
        self.assertNotIn("free hours", str(e.exception), "two keys: 14 hours a day")
