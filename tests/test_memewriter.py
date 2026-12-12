"""Vidur 1.16.0, meme engine v2 (his yes, 9 Dec 2026 night) and the meme card's fixes from his review of the trial:
the writer's fields, the judge's pairs in both orders, the bar, a dialogue drawn on the picture, blank edges cut away,
the card as tall as the picture, two-frame templates never cut. No keys, no internet."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from vidur import settings as S
from vidur.publish import memecard, memes, memewriter

from .test_social import jpeg


class Writer(unittest.TestCase):
    def test_normal_reads_the_writers_fields(self):
        o = memewriter.normal(None, {"m": "m2", "top": "New games trend for 2 weeks and vanish", "bottom": "",
                                     "dialogue": "Hum amar hain", "punchline": "", "picture": "Still: Munna",
                                     "labels": [" ", "GTA 5"]})
        self.assertEqual((o["setup"], o["punch"], o["dialogue"], o["flip"], o["material"], o["picture"], o["labels"]),
                         ("New games trend for 2 weeks and vanish", "", "Hum amar hain", "Hum amar hain", "M2",
                          "still", ["GTA 5"]))
        o = memewriter.normal(None, {"top": "x", "bottom": "Hum amar hain", "dialogue": "Hum amar hain"})
        self.assertEqual(o["punch"], "", "a line said on the picture is not written twice")

    def test_the_truth_check_asks_six_at_a_time_and_asks_again_for_the_missing(self):
        # 10 Dec 2026: twelve memes to a call ran out of room twice, and half a run was thrown out unchecked
        options = [{"setup": f"Meme {k}", "picture": "still", "subject": "x"} for k in range(1, 9)]
        asked = []

        def checker(prompt, **kw):
            asked.append(prompt)
            n = prompt.count(". TOP: ")
            if len(asked) == 1:               # the first answer leaves out its last two memes
                checks = [{"n": k, "ok": k != 2, "why": "says a vendetta" if k == 2 else "", "about": k != 3}
                          for k in range(1, n - 1)]
            else:
                checks = [{"n": k, "ok": True, "why": "", "about": True} for k in range(1, n + 1)]
            return mock.Mock(text=json.dumps({"checks": checks}), service="gemini", model="m")
        with mock.patch("vidur.ai.ask", side_effect=checker):
            memewriter.true_to_facts(S.Settings(), None, "- facts", options, topic="Scout OP in Bigg Boss")
        self.assertEqual([p.count(". TOP: ") for p in asked], [6, 2, 2],
                         "six to a call; the two left out asked again; then the last two")
        self.assertIn("HIS REQUEST: Scout OP in Bigg Boss", asked[0])
        self.assertEqual(options[1]["faults"], ["not true to the facts: says a vendetta"])
        self.assertEqual([o.get("about") for o in options[:4]], [True, True, False, True])
        self.assertFalse(any(o.get("faults") for k, o in enumerate(options) if k != 1), "none left unchecked")
        self.assertEqual(options[5]["truth"]["n"], 6, "the answer is kept under the meme's own number")

    def test_the_small_words_numbers_and_dates_are_checked(self):
        system = memewriter.TRUTH_SYSTEM.format(about="", about_field="")
        for word in ('"vendetta"', '"random"', '"the audience"', '"Nov 26"'):
            self.assertIn(word, system)
        self.assertNotIn("about", system.split("Answer only")[1], "no topic: no about field")

    def test_the_same_meme_twice_is_kept_once(self):
        a = {"setup": "Me: 1 plate only", "punch": "Control Uday", "dialogue": ""}
        b = {"setup": "me: 1 plate only!", "punch": "Control  Uday", "dialogue": ""}
        self.assertEqual(memewriter.unique([a, b, {"setup": "other"}]), [a, {"setup": "other"}])

    def test_the_judge_sees_what_is_said_on_the_picture(self):
        text = memewriter.show({"setup": "GTA 5 on YouTube India:", "dialogue": "Hum amar hain", "picture": "still",
                                "subject": "Munna Bhaiya"})
        self.assertIn("SAID ON THE PICTURE: Hum amar hain", text)
        self.assertIn("PICTURE: still: Munna Bhaiya", text)

    def test_every_pair_is_asked_both_ways_and_the_bar_orders_the_list(self):
        short = [{"top": "A", "picture": "still", "subject": "x"}, {"top": "B", "picture": "still", "subject": "y"},
                 {"top": "C", "picture": "still", "subject": "z"}]
        asked = []

        def judge(prompt, **kw):
            asked.append(prompt)
            picks = []
            blocks = prompt.split("PAIR ")[1:]
            for block in blocks:
                n = int(block.split("\n")[0])
                a = block.split("\nA: TOP: ")[1][:1]
                b = block.split("\nB: TOP: ")[1][:1]
                rank = {"C": 0, "A": 1, "B": 2}            # C is best, and only C beats his meme (TOP: The interval…)
                pa, pb = rank.get(a, 1.5), rank.get(b, 1.5)
                picks.append({"pair": n, "pick": "A" if pa < pb else "B"})
            return mock.Mock(text=json.dumps({"picks": picks}), service="gemini", model="m")
        with mock.patch("vidur.ai.ask", side_effect=judge):
            ranked = memewriter.rank(S.Settings(), None, "his", short, "films")
        self.assertEqual([o["top"] for o in ranked], ["C", "A", "B"])
        self.assertEqual(ranked[0]["beats_bar"], [True, True])
        self.assertEqual(ranked[1]["beats_bar"], [True, True], "A (rank 1) beats the bar (rank 1.5) too")
        self.assertEqual(ranked[2]["beats_bar"], [False, False])
        both = "\n".join(asked)
        self.assertIn("A: TOP: A |", both)
        self.assertIn("A: TOP: B |", both, "each pair in both orders")
        self.assertEqual(ranked[0]["flips"], [0, 6], "3 pairs and 3 against the bar; no answer turned with the order")

    def test_the_writer_knows_which_text_spot_is_which(self):
        # 9 Dec 2026: told only "4 text spots", the writer put "Me in my 20s" under Buff Doge
        from vidur import db
        with tempfile.TemporaryDirectory() as tmp:
            conn = db.connect(Path(tmp) / "v.db")
            db.migrate(conn)
            pic = Path(tmp) / "doge.jpg"
            pic.write_bytes(jpeg(40, 30))
            spots = json.dumps([{"x": 0, "y": 0, "w": 0.4, "h": 0.1}] * 2)
            conn.execute("INSERT INTO meme_templates (id, source, line, short, meaning, image, state, kind, harm, "
                         "india, slots, spots, added_at, added_by) VALUES ('doge', 'imgflip', '', 'Buff Doge vs. "
                         "Cheems', 'strong then, weak now', ?, 'carded', 'still', 0, 4, ?, ?, 0, 'test')",
                         (str(pic), json.dumps(["the strong one (left)", "the weak one (right)"]), spots))
            text, ids = memewriter.templates_for(conn)
            conn.execute("UPDATE meme_templates SET who = 'Bhushan, to his companion Binod'")
            said = memewriter.templates_for(conn)[0]
            conn.execute("UPDATE meme_templates SET last_used = 1000000")
            rested = memewriter.templates_for(conn, now=1000000 + 2 * 86400)[1]
            back = memewriter.templates_for(conn, now=1000000 + 8 * 86400)[1]
            skipped = memewriter.templates_for(conn, skip={"doge"})[1]
            from vidur.publish import jokes
            o = {"picture": "template", "template": "doge", "flip": "x", "dialogue": "Keep the secrets",
                 "labels": ["Russo Brothers", "Fan typing spoilers"]}
            lost = jokes.faults(conn, o)
            kept = jokes.faults(conn, {**o, "labels": ["Fan typing spoilers", "Keep the secrets!"]})
            acted = jokes.faults(conn, {**o, "dialogue": "", "labels": ["Friend: *spoils climax*", "Group: *kicks him*"]})
            named = jokes.faults(conn, {**o, "dialogue": "", "labels": ["Russo Brothers: 'Keep the secrets'",
                                                                       "Family group: 'Spoil kar do'"]})
            plain = jokes.faults(conn, {**o, "dialogue": "", "labels": ["Keep the secrets!", "Spoil kar do"]})
            conn.close()
        self.assertEqual(ids, {"doge"})
        self.assertEqual((rested, back, skipped), (set(), {"doge"}, set()),
                         "a template used in the last week rests (9 and 10 Dec 2026: variety of templates)")
        self.assertIn("2 text spots, in order: the strong one (left) | the weak one (right)", text)
        self.assertNotIn("said by", text)
        self.assertIn("said by: Bhushan, to his companion Binod", said, "10 Dec 2026: who says the line to whom")
        self.assertTrue(any("a name before the words" in f for f in named), "10 Dec 2026: Batman's bubble")
        self.assertFalse(any("a name before the words" in f for f in plain))
        self.assertIn("a dialogue on a template with text spots: what is said goes in its spots", lost,
                      "9 Dec 2026: the spots carried names and the line was never drawn")
        self.assertEqual(kept, [])
        self.assertIn("a stage direction (*like this*) in a text spot: write what is said", acted)

    def test_no_answer_from_the_writer_is_no_memes(self):
        with mock.patch("vidur.ai.ask", side_effect=memewriter.ai.AIError("busy")):
            with self.assertRaises(memewriter.NoMemes):
                memewriter.write(S.Settings(), None, "ALL THINGS", "films", "M1. x", "", "", "")

    def test_a_dialogue_goes_on_the_picture(self):
        o = {"setup": "GTA 5 on YouTube India:", "dialogue": "Hum amar hain", "picture": "still"}
        self.assertEqual(memes.layout_of(o, [{"path": "x.jpg"}]), "subtitle")
        o = {"setup": "x", "labels": ["a", "b"], "dialogue": "y", "picture": "template"}
        self.assertEqual(memes.layout_of(o, [{"path": "x.jpg", "spots": [[0, 0, 1, 1]]}]), "spots",
                         "a template's own text spots come first")
        self.assertIn("the dialogue is too long for a subtitle",
                      memes.problems({"setup": "x", "dialogue": " ".join(["word"] * 14), "picture": "still",
                                      "subject": "Munna"}, "", set(), set()))


class Card(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())

    def picture(self, name, w, h, colour="#886644", blank=None):
        from PIL import Image, ImageDraw
        img = Image.new("RGB", (w, h), colour)
        d = ImageDraw.Draw(img)
        for k in range(0, w, 37):                          # some texture, so it is not one flat colour
            d.line((k, 0, k, h), fill=(40 + k % 120, 90, 60), width=3)
        if blank == "right":
            d.rectangle((w // 2, 0, w, h), fill=(0, 0, 0))
        if blank == "line":
            d.rectangle((0, h // 2 - 3, w, h // 2 + 3), fill=(255, 255, 255))
        path = self.dir / name
        img.save(path, "JPEG", quality=92)
        return str(path)

    def spec(self, **over):
        return {"layout": "band-top", "setup": "Me: I build backend servers for a living",
                "punch": "Relatives: Beta mera printer theek kar do", "band": "white", "name": "@page",
                "out": str(self.dir / "card.jpg"), **over}

    def test_a_blank_half_is_cut_away(self):
        from PIL import Image
        path = self.picture("jethalal.jpg", 1200, 800, blank="right")
        with Image.open(path) as p:
            box = memecard.blank_box(p.convert("RGB"))
        self.assertIsNotNone(box)
        self.assertLess(box[2], 640, "the black right half is gone")
        with Image.open(self.picture("plain.jpg", 1200, 800)) as p:
            self.assertIsNone(memecard.blank_box(p.convert("RGB")), "nothing blank: nothing cut")

    def test_a_wide_picture_makes_a_shorter_card_with_no_empty_bands(self):
        from PIL import Image
        out = memecard.draw(self.spec(photo=self.picture("wide.jpg", 1600, 900)))
        with Image.open(out) as img:
            self.assertEqual(img.width, 1080)
            self.assertLess(img.height, 1350)
            self.assertGreaterEqual(img.height, memecard.MIN_H)
        out = memecard.draw(self.spec(photo=self.picture("tall.jpg", 800, 1200)))
        with Image.open(out) as img:
            self.assertEqual(img.size, (1080, 1350), "a tall picture fills the 4:5 card")

    def test_two_frames_are_shown_whole(self):
        from PIL import Image
        path = self.picture("two.jpg", 700, 1000, blank="line")
        with Image.open(path) as p:
            self.assertTrue(memecard.has_frames(p.convert("RGB")))
        with Image.open(self.picture("one.jpg", 700, 1000)) as p:
            self.assertFalse(memecard.has_frames(p.convert("RGB")))
        out = memecard.draw(self.spec(photo=path))
        note = json.loads(Path(out).with_suffix(".json").read_text())
        self.assertEqual(note["faces_cut"], 0)

    def test_on_frames_one_above_the_other_the_line_sits_at_the_first_frames_foot(self):
        # 9 Dec 2026: "I am inevitable" went up to the band, off Thanos' frame; a 1-pixel line between frames is lost
        # when the picture is made small, so a sharp change right across it counts too
        from PIL import Image, ImageDraw
        img = Image.new("RGB", (800, 800), (100, 100, 110))       # mid tones: not lifted, nothing near white
        d = ImageDraw.Draw(img)
        d.rectangle((0, 400, 800, 800), fill=(160, 140, 120))
        for x in range(0, 800, 40):
            d.rectangle((x, 0, x + 18, 395), fill=(120, 120, 140))
            d.rectangle((x, 405, x + 25, 800), fill=(190, 170, 150))
        self.assertAlmostEqual(memecard.frame_split(img), 0.5, delta=0.03)
        with Image.open(self.picture("one.jpg", 700, 1000)) as p:
            self.assertIsNone(memecard.frame_split(p.convert("RGB")))
        path = self.dir / "frames.jpg"
        img.save(path, "JPEG", quality=92)
        out = memecard.draw(self.spec(layout="subtitle", photo=str(path), setup="Akshay Kumar:",
                                      punch="I am inevitable."))
        with Image.open(out) as card:
            note = json.loads(Path(out).with_suffix(".json").read_text())
            band, h = note["band"], card.height
            px = card.convert("RGB").load()
            white = [y for y in range(band, h) if sum(min(px[x, y]) > 253 for x in range(300, 800, 4)) > 8]
        self.assertTrue(white, "the words are on the picture")
        self.assertLess(max(white), band + 0.62 * (h - band), "the words end near the line between the frames, "
                                                               "not at the foot of the second frame")

    def test_two_frames_of_the_same_wall_are_still_found(self):
        # 10 Dec 2026: Panchayat's "Dekh raha hai Binod" is two frames of one wall: the change runs across only half
        # the row, so the line went on Binod's frame, over his head
        from PIL import Image, ImageDraw

        def stripes(d, x0, x1, y0, y1, a, b):
            for x in range(x0, x1, 10):
                d.rectangle((x, y0, x + 4, y1), fill=a)
                d.rectangle((x + 5, y0, x + 9, y1), fill=b)
        two = Image.new("RGB", (400, 500))
        d = ImageDraw.Draw(two)
        stripes(d, 0, 400, 0, 500, (120, 130, 125), (100, 110, 105))     # the wall, in both frames
        stripes(d, 0, 230, 0, 249, (60, 80, 160), (200, 200, 210))      # the speaker's shirt, only in the first
        self.assertAlmostEqual(memecard.frame_split(two), 0.5, delta=0.03)
        held = Image.new("RGB", (400, 500))
        d = ImageDraw.Draw(held)
        stripes(d, 0, 400, 0, 500, (120, 130, 125), (100, 110, 105))
        stripes(d, 0, 230, 175, 500, (235, 235, 235), (225, 225, 225))  # a sheet held up, its edge at 35%
        self.assertIsNone(memecard.frame_split(held), "a single photo with an edge off the middle is not two frames")

    def test_the_dialogue_is_drawn_on_the_picture_under_the_band(self):
        from PIL import Image
        out = memecard.draw(self.spec(layout="subtitle", setup="GTA 5 on YouTube India:", punch="Hum amar hain",
                                      photo=self.picture("munna.jpg", 1280, 720)))
        note = json.loads(Path(out).with_suffix(".json").read_text())
        self.assertEqual(note["look"], "meme-subtitle")
        self.assertGreater(note["band"], 0, "what nobody says stays in the band")
        with Image.open(out) as img:
            self.assertLess(img.height, 1350, "the card as tall as the picture")

    def test_a_line_that_would_cover_a_face_moves_to_the_top_of_the_picture(self):
        # 10 Dec 2026: Akshay's "Zor zor se bol ke" fell back to the band when a head sat where the subtitle goes; his
        # rule: "It should be on image", so it goes to the head of the picture, never a band or a strip
        from PIL import Image
        photo = self.picture("akshay.jpg", 1280, 720)
        plain = memecard.draw(self.spec(layout="subtitle", setup="Me:", punch="Zor zor se bol ke", photo=photo,
                                        out=str(self.dir / "a.jpg")))
        out = memecard.draw(self.spec(layout="subtitle", setup="Me:", punch="Zor zor se bol ke", photo=photo,
                                      faces=[[0.3, 0.45, 0.7, 0.99]], out=str(self.dir / "b.jpg")))
        note = json.loads(Path(out).with_suffix(".json").read_text())
        self.assertEqual(json.loads(Path(plain).with_suffix(".json").read_text())["said_at"], "bottom")
        self.assertEqual(note["said_at"], "top")
        self.assertEqual(note["faces_covered"], 0)
        self.assertNotIn("strip", note)
        with Image.open(plain) as a, Image.open(out) as b:
            self.assertEqual(a.height, b.height, "no strip added under the picture")

    def test_the_page_name_gives_way_and_the_line_sits_at_the_pictures_foot(self):
        # 10 Dec 2026, his word on #55: "because of my at.all things name you have to put the caption on the face …
        # You could just put the at.all things anywhere on the corner, like top right"
        photo = self.picture("raju.jpg", 1280, 720)
        line = "Aurat ka chakkar, Babu Bhaiya… aurat ka chakkar, sab aurat ka chakkar hai"
        out = memecard.draw(self.spec(layout="subtitle", setup="Every group project:", punch=line, photo=photo,
                                      faces=[[0.35, 0.1, 0.65, 0.6]], out=str(self.dir / "c.jpg")))
        note = json.loads(Path(out).with_suffix(".json").read_text())
        self.assertEqual((note["said_at"], note["faces_covered"]), ("bottom", 0), "the foot is free of faces")
        self.assertNotEqual(note["tag_at"], "bottom-left", "the line fills the foot: the name moves to a corner")
        self.assertTrue(note["tag_at"].startswith("top"), note["tag_at"])
        short = memecard.draw(self.spec(layout="band-top", setup="When the plan works", photo=photo,
                                        faces=[[0.35, 0.1, 0.65, 0.6]], out=str(self.dir / "d.jpg")))
        self.assertEqual(json.loads(Path(short).with_suffix(".json").read_text())["tag_at"], "bottom-left",
                         "nothing in the way: the name stays at the bottom left")

    def test_faces_filling_the_picture_leave_no_place_for_the_line(self):
        # #55: both faces filled the still, so the line covered them; the card says so and Vidur tries another meme
        out = memecard.draw(self.spec(layout="subtitle", setup="Me:", punch="Aurat ka chakkar, Babu Bhaiya",
                                      photo=self.picture("both.jpg", 1280, 720),
                                      faces=[[0.15, 0.05, 0.48, 0.99], [0.52, 0.02, 0.88, 0.99]],
                                      out=str(self.dir / "e.jpg")))
        self.assertGreater(json.loads(Path(out).with_suffix(".json").read_text())["faces_covered"], 0)

    def test_the_name_takes_the_first_free_corner(self):
        area, size = (0, 300, 1080, 1000), (240, 64)
        self.assertEqual(memecard.tag_spot(area, size, [], [])[0], "bottom-left")
        self.assertEqual(memecard.tag_spot(area, size, [(60, 900, 600, 990)], [])[0], "bottom-right")
        self.assertEqual(memecard.tag_spot(area, size, [(60, 880, 1020, 990)], [])[0], "top-right")
        corner, box = memecard.tag_spot(area, size, [(60, 880, 1020, 990)], [[800, 310, 1080, 600]])
        self.assertEqual(corner, "top-left", "a face in the top right corner")
        self.assertGreaterEqual(box[1], 300, "on the picture, under the band")
        self.assertEqual(memecard.tag_spot(area, size, [(60, 880, 1020, 990)], [[800, 420, 1000, 620]])[0],
                         "top-left", "the hair above a face box counts as the head (10 Dec 2026 trial)")

    def test_a_near_copy_of_the_line_said_stays_out_of_the_band(self):
        o = memewriter.normal(None, {"top": "Scout admits bias on national TV:",
                                     "bottom": "Zor zor se bol ke schemein bata de.",
                                     "dialogue": "Zor zor se bol ke logon ko schemein bata de.", "picture": "still"})
        self.assertEqual(o["punch"], "")
        self.assertFalse(memewriter.same_line("Seh lenge thoda", "Group se nikal saale"))

    def test_a_template_says_what_must_be_true_for_it(self):
        self.assertEqual(memewriter.only_when("Betrayal by a friend who turned; example: the friend who said no"),
                         "Betrayal by a friend who turned")
        shown = memewriter.show({"setup": "Scout ne Arishfa ko kyun knock kiya?", "picture": "template",
                                 "template": "kattappa", "template_fits": "Betrayal by a friend who turned",
                                 "fits": "they were friends"})
        self.assertIn("THE TEMPLATE MEANS: Betrayal by a friend who turned", shown)
        self.assertIn("WHY IT FITS: they were friends", shown)

    def test_a_lone_slash_or_new_line_in_the_band_starts_a_new_line(self):
        words = memecard.words_of("Me: 'Sir, Wi-Fi down' / Discord status: online", [], True)
        self.assertIn(memecard.BREAK, words)
        self.assertNotIn("/", [s for rs, _ in words for _, s in rs])
        self.assertIn(memecard.BREAK, memecard.words_of("Boss:\\nDiscord:", [], True))
        self.assertNotIn(memecard.BREAK, memecard.words_of("Me: a / b", []), "only the band's words")
        from PIL import Image, ImageDraw
        d = ImageDraw.Draw(Image.new("RGB", (10, 10)))
        words = memecard.words_of("Me: 'Sir, Wi-Fi down' / Discord status: 'Playing Valorant':", [], True)
        f, lines, cut = memecard.fit(d, words, 980, 3, 62, 44, "Bold")
        self.assertEqual([" ".join(s for rs, _ in ln for _, s in rs) for ln in lines],
                         ["Me: 'Sir, Wi-Fi down'", "Discord status: 'Playing Valorant':"],
                         "each part on one whole line (10 Dec 2026)")
        self.assertEqual(memecard.words_of("10/10 / done", [], True)[0][0][0][1], "10/10")

    def test_a_dark_still_is_lifted(self):
        from PIL import Image, ImageStat
        dark = Image.new("RGB", (400, 300), (25, 25, 30))
        self.assertGreater(ImageStat.Stat(memecard.lift(dark).convert("L")).mean[0], 30)
        light = Image.new("RGB", (400, 300), (160, 160, 160))
        self.assertIs(memecard.lift(light), light)

    def test_picture_sizes_are_read_without_pillow(self):
        self.assertEqual(memes.pixels(self.picture("size.jpg", 641, 359)), (641, 359))
        from PIL import Image
        Image.new("RGB", (300, 200)).save(self.dir / "s.png")
        self.assertEqual(memes.pixels(self.dir / "s.png"), (300, 200))
        self.assertEqual(memes.pixels(self.dir / "missing.jpg"), (0, 0))


if __name__ == "__main__":
    unittest.main()
