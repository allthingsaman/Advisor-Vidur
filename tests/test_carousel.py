"""Vidur 1.11.0 (his yes, 7 Dec 2026: "Carousels. I have no problem with carousels. Go ahead and build that. A Sunday
check that ranks hook ties by send and save per 1000 views. Yeah, go ahead, build that too. Yeah, and a reel made from
carousel slides, which music added by hand"): carousels when the story fits, a Reel from a carousel's slides sent to
his chat, and the Sunday check of what people sent and saved. All against a pretend internet and AI: no keys."""
from __future__ import annotations

import json
import shutil
import tempfile
from pathlib import Path
from unittest import mock

from vidur import net
from vidur.publish import card, critic, design, drafts, igpost, reel

from .helpers import Base, niche_settings
from .helpers import pool as make_pool
from .test_social import PLAN, SLOT, WRITTEN, Social, jpeg

CAROUSEL = {**WRITTEN, "format": "carousel", "slide_title": "Delhi Food Fest",
            "slide_facts": ["200 stalls from across India", "Open all weekend in Delhi", "Dishes from every state"],
            "slide_more": "Next: the stalls stay open all weekend"}


class Carousels(Social):
    def setUp(self):
        super().setUp()
        self.written = dict(CAROUSEL)
        self.albums: list[bytes] = []
        self.videos: list[bytes] = []
        self.edited = {"headline": "Delhi street food festival opens with 200 stalls", "picture": "keep", "lesson": ""}

    def ai(self, system, prompt):
        if "You change one Instagram post" in system:
            return self.edited
        return super().ai(system, prompt)

    def telegram(self, call):
        method = call["url"].rsplit("/", 1)[-1]
        if method == "sendMediaGroup":
            self.tg.append((method, {}))
            self.albums.append(call["body"])
            return net.Response(200, json.dumps({"ok": True, "result": [{"message_id": 701}, {"message_id": 702}]})
                                .encode())
        if method == "sendVideo":
            self.tg.append((method, {}))
            self.videos.append(call["body"])
            return net.Response(200, json.dumps({"ok": True, "result": {"message_id": 801}}).encode())
        return super().telegram(call)

    def made(self, did=1):
        return json.loads(self.conn.execute("SELECT made FROM ig_posts WHERE draft_id = ?", (did,)).fetchone()[0])

    def test_a_story_with_three_facts_becomes_a_carousel(self):
        self.assertEqual(self.plan(), [])
        made = self.made()
        self.assertEqual(made["answer"]["format"], "carousel")
        self.assertEqual(len(made["carousel"]), 3, "the cover, the facts, one more line")
        self.assertEqual(self.put_calls, made["carousel_paths"], "every slide put online, the cover first")
        from PIL import Image
        for path in made["carousel_paths"]:
            with Image.open(path) as img:
                self.assertEqual(img.size, (1080, 1350), "every slide 4:5: Instagram crops them to the first one")
        self.assertEqual(drafts.get(self.conn, 1)["image"], made["carousel_paths"][0], "the draft's picture is the cover")
        self.assertEqual([m for m, _ in self.tg], ["sendMediaGroup", "sendMessage"],
                         "the slides as one album, then the text with its buttons")
        self.assertIn("A carousel of 3 slides, exactly as it will go out:", self.tg[-1][1]["text"])
        self.assertIn("THE FORMAT: a carousel", self.write_system, "the writer decides when the story fits")

    def test_too_few_checked_facts_make_one_post(self):
        self.written = {**CAROUSEL, "slide_facts": ["200 stalls", "Opened with 300 chefs", "Costs Rs 50 to enter"]}
        self.plan()
        made = self.made()
        self.assertEqual(made["carousel"], [], "only one fact passed: numbers the sources don't have are left out")
        self.assertEqual([m for m, _ in self.tg], ["sendPhoto", "sendMessage"])

    def test_carousels_a_day_are_capped(self):
        self.s.data["instagram"]["posts"]["carousels_per_day"] = 0
        self.plan()
        self.assertEqual(self.made()["carousel"], [])
        facts = "STORY: 200 stalls"
        self.s.data["instagram"]["posts"]["carousels_per_day"] = 1
        self.conn.execute("INSERT INTO drafts (id, text, made_by, target, state, created_at) VALUES "
                          "(9, 'x', 'vidur', 'instagram', 'posted', ?)", (PLAN,))
        self.conn.execute("INSERT INTO ig_posts (draft_id, account, slot_at, made) VALUES (9, 'riyacooks', ?, ?)",
                          (PLAN - 3600, json.dumps({"carousel": ["a", "b"]})))
        self.assertIsNone(igpost.carousel_plan(self.s, self.conn, "riyacooks", CAROUSEL, facts, PLAN),
                          "today's carousel is done")
        self.assertIsNotNone(igpost.carousel_plan(self.s, self.conn, "riyacooks", CAROUSEL, facts, PLAN, did=9),
                             "a change to that same post may stay a carousel")

    def test_the_last_slide_falls_back_to_the_captions_question(self):
        got = igpost.carousel_plan(self.s, self.conn, "riyacooks",
                                   {**CAROUSEL, "slide_more": "Over 900 dishes", "caption": "It opened.\n\nWhich stall "
                                    "would you try first?"}, "STORY: 200 stalls", PLAN)
        self.assertEqual(got["more"], "Which stall would you try first?", "a number the sources don't have")

    def test_the_carousel_goes_out_as_one_post_with_its_reel_after(self):
        self.plan()
        self.tg.clear()
        made = self.made()

        def fake_make(settings, slides, out):
            self.assertEqual(slides, made["carousel_paths"])
            Path(out).parent.mkdir(parents=True, exist_ok=True)
            Path(out).write_bytes(b"\x00" * 20000)
            return out
        with mock.patch("vidur.publish.reel.make", fake_make):
            self.assertEqual(drafts.publish_due(self.s, self.conn, self.home, now=SLOT + 60), [])
        posts = [g for g in self.graph if g[0] == "POST"]
        self.assertEqual([g[2].get("is_carousel_item") for g in posts[:3]], ["true"] * 3)
        self.assertEqual([g[2]["image_url"] for g in posts[:3]], made["carousel"])
        self.assertEqual((posts[3][2]["media_type"], posts[3][2]["children"]), ("CAROUSEL", "C1,C1,C1"))
        self.assertEqual(posts[3][2]["caption"], drafts.get(self.conn, 1)["text"], "the caption on the carousel")
        self.assertEqual(posts[4], ("POST", "77/media_publish", {"creation_id": "C1"}))
        self.assertEqual(drafts.get(self.conn, 1)["state"], "posted")
        self.assertEqual(len(self.videos), 1, "the Reel went to his chat")
        self.assertIn("▶ Post now: I post it now. 🎵 Add music".encode(), self.videos[0])
        self.assertIn(b'"callback_data": "vd:rp:1"', self.videos[0], "with its two buttons")
        self.assertIn(b'"callback_data": "vd:rm:1"', self.videos[0])
        self.assertIn(b'name="chat_id"\r\n\r\n111', self.videos[0])
        self.assertEqual((self.made()["reel"]["slides"], self.made()["reel"]["id"]), (3, 1))
        r = self.conn.execute("SELECT * FROM reels WHERE id = 1").fetchone()
        self.assertEqual((r["state"], r["kind"], r["draft_id"], r["sound"]), ("waiting", "carousel", 1, 0),
                         "no tap, no post: it waits")
        self.assertTrue(Path(r["path"]).is_file(), "the video is kept until he decides")
        d = drafts.get(self.conn, 1)
        self.assertEqual(igpost.reel_after(self.s, self.conn, self.home, d, make=fake_make), "", "never twice")
        self.assertEqual(len(self.videos), 1)

    def test_one_reel_a_day_per_account_and_off_when_he_says(self):
        self.plan()
        made = self.made()
        sent = []

        def fake_make(settings, slides, out):
            Path(out).parent.mkdir(parents=True, exist_ok=True)
            Path(out).write_bytes(b"\x00" * 20000)
            return out
        self.conn.execute("UPDATE ig_posts SET posted_at = ? WHERE draft_id = 1", (SLOT,))
        self.conn.execute("INSERT INTO drafts (id, text, made_by, target, state, created_at) VALUES "
                          "(2, 'caption', 'vidur', 'instagram', 'posted', ?)", (SLOT,))
        self.conn.execute("INSERT INTO ig_posts (draft_id, account, slot_at, posted_at, made) VALUES "
                          "(2, 'riyacooks', ?, ?, ?)", (SLOT, SLOT, json.dumps(made)))
        send = lambda tok, chat, path, text, markup=None: sent.append(path)     # noqa: E731
        self.s.data["instagram"]["reels"] = {"on": False}
        self.assertEqual(igpost.reel_after(self.s, self.conn, self.home, drafts.get(self.conn, 1), make=fake_make,
                                           send=send, now=SLOT + 60), "")
        self.assertEqual(sent, [], "switched off")
        self.s.data["instagram"]["reels"] = {}
        igpost.reel_after(self.s, self.conn, self.home, drafts.get(self.conn, 1), make=fake_make, send=send,
                          now=SLOT + 60)
        igpost.reel_after(self.s, self.conn, self.home, drafts.get(self.conn, 2), make=fake_make, send=send,
                          now=SLOT + 120)
        self.assertEqual(len(sent), 1, "the first carousel of the day only")

    def test_a_reel_that_fails_never_touches_the_post(self):
        self.plan()
        with mock.patch("vidur.publish.reel.make", lambda *a: None):
            out = drafts.publish_due(self.s, self.conn, self.home, now=SLOT + 60)
        self.assertEqual(drafts.get(self.conn, 1)["state"], "posted")
        self.assertEqual(out, ["The Reel of post #1 could not be made (ffmpeg missing or failed)."], "said once")
        self.assertNotIn("Reel", drafts.get(self.conn, 1)["post_ref"], "the post's own link stays clean")

    def test_the_carousel_goes_to_his_channel_as_one_album(self):
        self.s.data["publish"] = {"telegram_channel": "@riyafood"}
        self.s.data["instagram"]["posts"]["accounts"]["riyacooks"]["channel"] = True
        self.plan()
        self.albums.clear()
        with mock.patch("vidur.publish.reel.make", lambda *a: None):
            drafts.publish_due(self.s, self.conn, self.home, now=SLOT + 60)
        self.assertEqual(len(self.albums), 1)
        self.assertIn(b'name="chat_id"\r\n\r\n@riyafood', self.albums[0])
        self.assertIn(b'"type": "photo", "media": "attach://p2"', self.albums[0], "all three slides")
        self.assertEqual(self.conn.execute("SELECT channel_ref FROM ig_posts").fetchone()[0], "https://t.me/riyafood/701")

    def test_a_change_keeps_the_carousel_unless_he_asks_for_one_picture(self):
        self.plan()
        igpost.edit(self.s, self.conn, self.home, make_pool(self.conn), 1, change="a sharper hook", now=PLAN + 600,
                    put=self.put)
        self.assertEqual(len(self.made()["carousel"]), 3, "still a carousel")
        self.edited["format"] = "single"
        igpost.edit(self.s, self.conn, self.home, make_pool(self.conn), 1, change="just one picture", now=PLAN + 900,
                    put=self.put)
        self.assertEqual(self.made()["carousel"], [])
        self.assertEqual(self.made()["answer"]["format"], "single")


class Slides(Base):
    def setUp(self):
        super().setUp()
        try:
            import PIL  # noqa: F401
        except ImportError:
            self.skipTest("no Pillow in this Python")
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: shutil.rmtree(self.dir))
        from PIL import Image
        Image.new("RGB", (1600, 900), "#335577").save(self.dir / "wide.jpg")

    def test_the_facts_slide_stands_alone_and_reads(self):
        out = design.facts_slide({"photo": str(self.dir / "wide.jpg"), "title": "Delhi Food Fest",
                                  "facts": ["200 stalls from across India", "Open all weekend", "Dishes from every state"],
                                  "footer": "Source: Daily Food · 10 Jan 2027", "label": "@riya.cooks",
                                  "palette": {"accent": "#1EA7FF", "base": "#06192A"}, "out": str(self.dir / "s2.jpg")})
        m = card.measure(out)
        self.assertEqual((m["look"], m["points"], m["cut"], m["unreadable"]), ("facts", 3, False, []))
        self.assertGreaterEqual(m["filled"], critic.FILL_MIN, "a framed photo, the name and the facts use the room")
        self.assertEqual((m["accent"], m["base"]), ("#1EA7FF", "#06192A"), "the cover's colours")

    def test_a_fact_too_long_for_two_lines_is_cut(self):
        out = design.facts_slide({"photo": str(self.dir / "wide.jpg"), "title": "Delhi Food Fest",
                                  "facts": ["word " * 40], "out": str(self.dir / "s2.jpg")})
        self.assertTrue(card.measure(out)["cut"])

    def test_the_cover_gets_a_swipe_arrow_and_keeps_its_colours(self):
        spec = {"look": "split", "photo": str(self.dir / "wide.jpg"), "big": "Delhi street food festival opens",
                "small": "The festival has 200 stalls.", "label": "@riya.cooks", "footer": "Source: Daily Food"}
        design.post({**spec, "out": str(self.dir / "a.jpg")})
        plain = card.measure(str(self.dir / "a.jpg"))
        design.post({**spec, "arrow": True, "palette": {"accent": plain["accent"], "base": plain["base"]},
                     "out": str(self.dir / "b.jpg")})
        arrowed = card.measure(str(self.dir / "b.jpg"))
        self.assertEqual((arrowed["accent"], arrowed["base"]), (plain["accent"], plain["base"]))
        from PIL import Image, ImageChops
        box = design.swipe_box(1080)
        with Image.open(self.dir / "a.jpg") as a, Image.open(self.dir / "b.jpg") as b:
            self.assertIsNotNone(ImageChops.difference(a.crop(box), b.crop(box)).getbbox(), "the arrow is drawn")


class Reels(Base):
    def test_the_reel_is_9_by_16_with_a_fade_between_slides(self):
        cmd = reel.command("ffmpeg", ["a.jpg", "b.jpg", "c.jpg"], "out.mp4")
        graph = cmd[cmd.index("-filter_complex") + 1]
        self.assertEqual(graph.count("xfade"), 2)
        self.assertIn("crop=1080:1920", graph, "the blurred copy fills the 9:16 frame")
        self.assertIn("overlay=0:285", graph, "each slide whole in the middle")
        self.assertIn("anullsrc", " ".join(cmd), "a silent track: he adds the song in the app")
        self.assertEqual(cmd[cmd.index("-map") + 1], "[x2]")
        self.assertEqual(reel.length(3), 11.2)
        self.assertEqual(reel.seconds(2), [reel.COVER_S, reel.FACTS_S])

    def test_no_ffmpeg_or_a_failed_run_makes_no_reel(self):
        d = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: shutil.rmtree(d))
        for x in ("a.jpg", "b.jpg"):
            (d / x).write_bytes(b"x")
        slides = [str(d / "a.jpg"), str(d / "b.jpg")]

        class Settings:
            def __init__(self, data):
                self.data = data

            def get(self, key, default=None):
                return self.data.get(key, default)
        with mock.patch("shutil.which", lambda name: None):
            self.assertIsNone(reel.make(Settings({"linkedin.card_python": str(d / "py")}), slides, str(d / "r.mp4")))
        exe = d / "ffmpeg"
        exe.write_text("")

        def ran(code):
            def run(cmd, **kw):
                Path(cmd[-1]).write_bytes(b"\x00" * 20000)
                return mock.Mock(returncode=code)
            return run
        s = Settings({"instagram.reels.ffmpeg": str(exe)})
        self.assertEqual(reel.make(s, slides, str(d / "r.mp4"), run=ran(0)), str(d / "r.mp4"))
        self.assertIsNone(reel.make(s, slides, str(d / "r2.mp4"), run=ran(1)))
        self.assertFalse((d / "r2.mp4").exists(), "a failed video is not left behind")
        self.assertIsNone(reel.make(s, slides[:1], str(d / "r3.mp4"), run=ran(0)), "one slide is not a Reel")


class SundayCheck(Base):
    """Hook kinds ranked by sends and saves per 1,000 people reached."""

    def add(self, n, hook, reach, shares, saved, kind="carousel_album", age_days=5, by_vidur=True):
        at = self.now - age_days * 86400
        self.conn.execute("INSERT INTO ig_media (id, account, kind, posted_at, reach, shares, saved, comments) VALUES "
                          "(?, 'acct', ?, ?, ?, ?, ?, 0)", (f"m{n}", kind, at, reach, shares, saved))
        if by_vidur:
            self.conn.execute("INSERT INTO ig_posts (draft_id, account, slot_at, story, hook, media_id, posted_at) "
                              "VALUES (?, 'acct', ?, ?, ?, ?, ?)", (n, at, f"Story {n}", hook, f"m{n}", at))

    def setUp(self):
        super().setUp()
        self.s = niche_settings()
        self.now = 1_800_000_000
        n = 0
        for _ in range(9):
            n += 1
            self.add(n, "number", 1000, 6, 4)
        for _ in range(10):
            n += 1
            self.add(n, "change", 1000, 2, 9, kind="image")
        self.add(90, "number", 5000, 40, 1)                     # a breakout
        self.add(91, "", 2000, 10, 2, kind="reel", by_vidur=False)   # his own Reel, posted by hand
        self.add(92, "change", 1000, 99, 99, age_days=1)        # too young to count
        self.conn.commit()

    def test_hooks_are_ranked_by_sends_and_a_leader_is_named(self):
        got = igpost.rates(self.conn, "acct", self.now)
        self.assertEqual([r[0] for r in got["hooks"]], ["number", "change"])
        self.assertEqual(got["hooks"][0], ("number", 6.0, 4.0, 10))
        self.assertEqual(got["posts"], 20, "the post younger than 3 days doesn't count yet")
        lines = igpost.rate_lines(self.s, self.conn, "acct", self.now)
        self.assertIn("number 6 sends, 4 saves (10)", lines[0])
        self.assertIn("Leading: number hooks", lines[1])
        self.assertIn("Reel 5 sends, 1 saves (1)", lines[2], "his own Reels count among the formats")
        self.assertIn("Breakout: #90", lines[3])

    def test_no_numbers_no_lines(self):
        self.assertEqual(igpost.rate_lines(self.s, self.conn, "nobody", self.now), [])

    def test_meme_templates_are_ranked_by_sends(self):
        # 10 Dec 2026, his word: "use variety of template … after 1 week or 2 week, you have the data"
        import json
        at = self.now - 5 * 86400
        for n, tpl, shares in ((200, "binod", 30), (201, "binod", 10), (202, "batman", 5), (203, "", 50)):
            self.conn.execute("INSERT INTO ig_media (id, account, kind, posted_at, reach, shares, saved) VALUES "
                              "(?, 'acct', 'image', ?, 1000, ?, 0)", (f"m{n}", at, shares))
            self.conn.execute("INSERT INTO ig_posts (draft_id, account, slot_at, kind, media_id, posted_at, made) "
                              "VALUES (?, 'acct', ?, 'meme', ?, ?, ?)",
                              (n, at, f"m{n}", at, json.dumps({"meme": {"template": tpl}})))
        self.conn.commit()
        self.assertEqual(igpost.meme_templates(self.conn, "acct", self.now),
                         [("a real still", 50.0, 1), ("binod", 20.0, 2), ("batman", 5.0, 1)])
        self.assertIn("Meme templates by sends", igpost.rate_lines(self.s, self.conn, "acct", self.now)[-1])
