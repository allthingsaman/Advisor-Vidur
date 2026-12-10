"""Vidur 1.9.1 (his word, 7 Dec 2026): an Instagram post changed from the chat ("why Vidur cannot modify that earlier
post in a way I want?"), text that never runs off the card ("the h is cutting out of screen"), a photo behind every
card ("there is no background image"), no picture used twice in two weeks ("same image for all doomsday related
post"), and a list for what no tool can do yet. All against a pretend internet and AI: no keys."""
from __future__ import annotations

import json
import os
import shutil
import tempfile
from pathlib import Path

from vidur import db, net
from vidur.publish import card, drafts, igpost, picture

from .helpers import Base
from .helpers import pool as make_pool
from .test_pictures import TMDB_V3
from .test_social import PLAN, SLOT, WRITTEN, Social, jpeg

EDITED = {"headline": "Can you eat at all 200 stalls?", "line": "The festival has 200 stalls this year.",
          "caption": "Delhi's street food festival opened today with 200 stalls from across the country. "
                     "It runs all weekend.\n\nWhich stall would you try first?",
          "hook_kind": "question", "new_picture": False, "picture_search": "", "look": ""}


class Fitting(Base):
    def test_a_long_word_never_runs_off_the_card(self):
        try:
            from PIL import Image, ImageDraw
        except ImportError:
            self.skipTest("no Pillow in this Python")
        d = ImageDraw.Draw(Image.new("RGB", (1080, 1080)))
        font, size, lines = card._fit(d, "7,000mAh", 912, 1, 230, 80, step=10)
        self.assertLessEqual(d.textlength(lines[0], font=font), 912, "his card of 7 Dec: the h was cut off")
        font, size, lines = card._fit(d, "Supercalifragilisticexpialidocious", 300, 2, 90, 40)
        self.assertTrue(all(d.textlength(x, font=font) <= 300 for x in lines), "smaller than the smallest if it must")

    def test_the_text_look_sits_on_a_photo_when_there_is_one(self):
        try:
            from PIL import Image, ImageStat
        except ImportError:
            self.skipTest("no Pillow in this Python")
        home = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: shutil.rmtree(home))
        bg = home / "bg.jpg"
        Image.new("RGB", (1600, 900), "#E0A040").save(bg)
        out = card.post({"layout": "text", "photo": str(bg), "big": "A hook?", "small": "The fact.",
                         "out": str(home / "c.jpg"), "size": [1080, 1080]})
        with Image.open(out) as img:
            corner = ImageStat.Stat(img.crop((900, 300, 1060, 500))).mean
        self.assertGreater(corner[0], 60, "the warm photo shows through, not the plain dark colour")


class Variety(Base):
    def test_a_film_whose_main_picture_was_used_gets_another_backdrop(self):
        self.net.on("api.themoviedb.org/3/search/movie", body={"results": [
            {"id": 7, "title": "Doom Day", "backdrop_path": "/main.jpg", "poster_path": "/poster.jpg"}]})
        self.net.on("api.themoviedb.org/3/movie/7/images", body={"backdrops": [
            {"file_path": "/words.jpg", "iso_639_1": "en", "vote_average": 9},
            {"file_path": "/main.jpg", "iso_639_1": None, "vote_average": 8},
            {"file_path": "/clean.jpg", "iso_639_1": None, "vote_average": 5}]})
        main = picture.TMDB_IMG + "original/main.jpg"
        self.assertEqual(picture.from_tmdb(TMDB_V3, "Doom Day", "movie")[0][0], main)
        self.assertEqual(self.net.urls("/images"), [], "no extra call when nothing was used")
        got = [u for u, _, _ in picture.from_tmdb(TMDB_V3, "Doom Day", "movie", avoid={main})]
        self.assertEqual(got[:2], [picture.TMDB_IMG + "original/clean.jpg", picture.TMDB_IMG + "original/words.jpg"],
                         "the backdrops with no words first, never the one used")

    def test_a_picture_used_lately_is_never_picked(self):
        home = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: shutil.rmtree(home))
        self.net.on("img.example/a.jpg", lambda call: net.Response(200, jpeg(1600, 900, "#112233")))
        self.net.on("img.example/b.jpg", lambda call: net.Response(200, jpeg(1600, 900, "#332211")))
        urls = ["https://img.example/a.jpg", "https://img.example/b.jpg"]
        got = picture.find(self.settings_for_find(), home, {}, {"url": ""}, [], urls, "s", order=("search",),
                           avoid={urls[0]})
        self.assertEqual(got["url"], urls[1])

    def settings_for_find(self):
        from vidur.settings import Settings
        return Settings({})


class Making(Social):
    def test_a_post_keeps_what_it_was_made_from_and_its_picture_is_not_used_again(self):
        self.plan()
        made = json.loads(self.conn.execute("SELECT made FROM ig_posts WHERE draft_id = 1").fetchone()[0])
        self.assertEqual(made["photo_url"], "https://img.example/fest.jpg")
        self.assertEqual(made["answer"]["headline"], WRITTEN["headline"])
        self.assertIn("STORY: Delhi street food festival", made["facts"])
        self.assertEqual(igpost.used_pictures(self.conn, PLAN), {"https://img.example/fest.jpg"})
        self.assertEqual(igpost.used_pictures(self.conn, PLAN + 15 * 86400), set(), "two weeks later it may come back")

    def test_with_no_real_picture_the_words_sit_on_a_background_photo(self):
        self.net.on("news.example/a", body="<html><head><title>no picture</title></head></html>")

        def tavily(call):
            q = json.loads(call["body"])["query"]
            images = ["https://images.pexels.com/photos/9/food-market.jpg"] if q.endswith(" photo") else []
            return net.Response(200, json.dumps({"results": [
                {"title": "Delhi food fest opens", "url": "https://foodtimes.example/x",
                 "content": "The Delhi street food festival opened with 200 stalls."}], "images": images}).encode())
        self.net.on("api.tavily.com", tavily)
        self.net.on("images.pexels.com", lambda call: net.Response(200, jpeg(1600, 1000, "#AA6633")))
        self.written = {**WRITTEN, "background": "street food market at night"}
        self.plan()
        p = self.conn.execute("SELECT layout, picture, made FROM ig_posts WHERE draft_id = 1").fetchone()
        self.assertIn(p["layout"], card.PHOTO_LOOKS, "his word, 7 Dec 2026: never a card with no picture behind it "
                                                     "(1.9.2: the photo shows whole, not only blurred)")
        made = json.loads(p["made"])
        self.assertTrue(made["background"])
        self.assertEqual(made["photo_url"], "https://images.pexels.com/photos/9/food-market.jpg")
        asked = [json.loads(c["body"])["query"] for c in self.net.calls if "tavily" in c["url"]]
        self.assertIn("street food market at night photo", asked, "the AI's words for the post's world")


class Edits(Social):
    def setUp(self):
        super().setUp()
        self.edited = dict(EDITED)
        self.edit_prompt = ""

    def ai(self, system, prompt):
        if "You change one Instagram post" in system:
            self.edit_prompt = prompt
            return self.edited
        return super().ai(system, prompt)

    def edit(self, did=1, change="make the hook catchier", now=PLAN + 600, image=""):
        return igpost.edit(self.s, self.conn, self.home, make_pool(self.conn), did, change=change, image=image,
                           now=now, put=self.put)

    def test_new_words_on_the_same_picture_and_the_card_again(self):
        self.plan()
        fetched = len(self.net.urls("img.example/fest.jpg"))
        got = self.edit()
        self.assertEqual((got["id"], got["kept"]), (1, ""))
        d = drafts.get(self.conn, 1)
        self.assertIn("Which stall would you try first?", d["text"])
        self.assertEqual((d["state"], d["scheduled_at"]), ("scheduled", SLOT), "its own time: still ahead")
        self.assertEqual(drafts._hash(d["text"]), d["shown_hash"], "seen on the new card, so it may go out")
        self.assertEqual(len(self.net.urls("img.example/fest.jpg")), fetched + 1, "the same picture, fetched again")
        p = self.conn.execute("SELECT hook, made FROM ig_posts WHERE draft_id = 1").fetchone()
        self.assertEqual(p["hook"], "question")
        self.assertEqual(json.loads(p["made"])["answer"]["headline"], EDITED["headline"])
        self.assertIn("HIS REQUEST: make the hook catchier", self.edit_prompt)
        self.assertIn(f"big line: {WRITTEN['headline']}", self.edit_prompt, "the AI sees the post as it is")
        self.assertIn("SEARCH RESULTS", self.edit_prompt, "and the sources it was made from")
        self.assertEqual(igpost.send_preview(self.s, self.conn, self.home, 1), "", "the card goes with its buttons")

    def test_a_skipped_post_gets_a_new_picture_and_a_new_time(self):
        self.plan()
        drafts.skip(self.conn, 1)

        def tavily(call):
            q = json.loads(call["body"])["query"]
            return net.Response(200, json.dumps({"results": [], "images": (
                ["https://img2.example/stalls.jpg"] if "stalls" in q else [])}).encode())
        self.net.on("api.tavily.com", tavily)
        self.net.on("img2.example/stalls.jpg", lambda call: net.Response(200, jpeg(1600, 900, "#335577")))
        self.edited = {**EDITED, "new_picture": True, "picture_search": "Delhi food festival stalls"}
        late = SLOT + 2 * 3600 + 60
        got = self.edit(change="same image again, use another one", now=late)
        d = drafts.get(self.conn, 1)
        self.assertEqual(d["state"], "scheduled", "a post he skipped comes back when he asks for a change")
        self.assertEqual(d["scheduled_at"], (late + 3600 + 299) // 300 * 300, "an hour from now: its time has passed")
        self.assertEqual(got["picture"], "img2.example")
        made = json.loads(self.conn.execute("SELECT made FROM ig_posts WHERE draft_id = 1").fetchone()[0])
        self.assertEqual(made["photo_url"], "https://img2.example/stalls.jpg")
        self.assertNotIn("img.example/fest.jpg", " ".join(self.net.urls("fest.jpg")[1:]), "the old one not fetched")

    def test_words_that_fail_the_checks_leave_the_old_ones(self):
        self.plan()
        self.edited = {**EDITED, "caption": EDITED["caption"] + " Over 900 chefs came."}
        got = self.edit()
        self.assertIn("numbers not in the sources: 900", got["kept"])
        self.assertNotIn("900", drafts.get(self.conn, 1)["text"])

    def test_a_posted_post_and_no_words_are_said_plainly(self):
        self.plan()
        with self.assertRaises(drafts.DraftError) as e:
            self.edit(change="")
        self.assertIn("Tell me what to change in post #1", str(e.exception))
        self.conn.execute("UPDATE drafts SET state = 'posted' WHERE id = 1")
        with self.assertRaises(drafts.DraftError) as e:
            self.edit()
        self.assertIn("already on Instagram", str(e.exception))

    def test_the_card_he_replied_to_finds_its_post(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("no Pillow in this Python")
        self.plan()
        other = self.home / "out" / "instagram" / "other.jpg"
        Image.new("RGB", (1080, 1080), "#00FF00").save(other)
        did = drafts.add(self.conn, "x", made_by="vidur", target="instagram", now=PLAN, image=str(other))
        self.conn.execute("INSERT INTO ig_posts (draft_id, account, slot_at, kind, story) VALUES (?, 'riyacooks', ?, "
                          "'other', 's')", (did, SLOT + 3600))
        self.conn.commit()
        replied = self.home / "cache-copy.jpg"
        with Image.open(drafts.get(self.conn, 1)["image"]) as img:          # Telegram's copy: smaller, recompressed
            img.resize((640, 640)).save(replied, "JPEG", quality=60)
        self.assertEqual(igpost.find_post(self.s, self.conn, image=str(replied), now=PLAN), 1)
        with self.assertRaises(drafts.DraftError) as e:
            igpost.find_post(self.s, self.conn, now=PLAN)
        self.assertIn("Which post? #2", str(e.exception))
        self.assertEqual(igpost.find_post(self.s, self.conn, did=2, now=PLAN), 2)


class Tools(Base):
    def setUp(self):
        super().setUp()
        root = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: shutil.rmtree(root))
        self.root = root
        os.environ["HERMES_HOME"] = str(root / ".hermes")
        os.environ["VIDUR_HOME"] = str(root / ".hermes" / "vidur")
        (root / ".hermes" / "vidur").mkdir(parents=True)
        self.addCleanup(lambda: [os.environ.pop(k, None) for k in ("HERMES_HOME", "VIDUR_HOME")])
        from .test_plugin import load_plugin
        self.plugin = load_plugin()

    def test_only_a_picture_in_hermes_cache_is_read(self):
        inside = self.root / ".hermes" / "cache" / "images" / "img_1.jpg"
        inside.parent.mkdir(parents=True)
        inside.write_bytes(b"x")
        outside = self.root / "keys.env"
        outside.write_text("secret")
        self.assertEqual(self.plugin._hermes_image(str(inside)), str(inside.resolve()))
        self.assertEqual(self.plugin._hermes_image(str(outside)), "")
        self.assertEqual(self.plugin._hermes_image(str(inside.parent / ".." / ".." / ".." / "keys.env")), "")

    def test_a_request_no_tool_can_do_is_noted_for_the_next_update(self):
        got = self.plugin.tool_wish({"what": "post a story to Instagram", "missing": "a story tool"})
        self.assertEqual(got["reply"], "Noted for Vidur's next update: post a story to Instagram")
        text = (self.root / ".hermes" / "vidur" / "wishes.md").read_text()
        self.assertIn("· post a story to Instagram (missing: a story tool)", text)
        self.assertIn("Never say you have no tool", got["tell_owner"])
