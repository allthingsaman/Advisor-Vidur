"""The title check: plain rules, the niche's patterns with counts, the reply, the command and the pack's part."""
import io
import shutil
import tempfile
from pathlib import Path

import yaml

from vidur import channels, cli, db, titles

from .helpers import NOW, W1, W2, W3, Base, niche_settings, seed_niche, seed_video


def seed_titles(conn, now=NOW):
    """Per watched channel: 12 Hinglish long videos on paneer tikka (half of them hits at 3x) and 4 English ones on
    dal (never hits). With the 8 old English videos each channel already has, both sides have 36 long videos."""
    for cid in (W1, W2, W3):
        for i in range(12):
            seed_video(conn, f"{cid[2:4]}-pt-{i}", cid, views=3000 if i < 6 else 1000, age_days=5 + i,
                       title=f"Paneer Tikka ka asli tarika {i}", topic="paneer tikka", now=now)
        for i in range(4):
            seed_video(conn, f"{cid[2:4]}-dal-{i}", cid, views=900, age_days=6 + i, title=f"Easy Dal Recipe Part {i}",
                       topic="dal", now=now)
    conn.commit()


class Rules(Base):
    def rule(self, title, thumb=None, topic=None, name=None):
        return titles.rules(title, thumb, topic, name)

    def test_length(self):
        self.assertEqual(self.rule("Dal ka sach")[0], (True, "11 characters: shows in full even on a phone"))
        ok, line = self.rule("Paneer Tikka ghar pe dhaba jaisa kaise banaye")[0]
        self.assertTrue(ok)
        self.assertIn("a phone shows the first ~40: \"Paneer Tikka ghar pe dhaba jaisa kaise b…\"", line)
        ok, line = self.rule("x" * 61)[0]
        self.assertFalse(ok)
        self.assertIn("a computer cuts it after ~60", line)
        self.assertIn("YouTube does not accept a title longer than 100", self.rule("x" * 101)[0][1])

    def test_the_topic_early_and_a_number_name_or_date(self):
        lines = self.rule("Ghar pe sabse aasaan aur sabse sasta tareeka: Paneer Tikka", topic="paneer tikka",
                          name="Paneer Tikka")
        self.assertIn((False, "Topic \"Paneer Tikka\" comes late: bring it into the first 40 characters"), lines)
        self.assertIn((True, "Has a number, name or date (Paneer Tikka)"), lines)
        self.assertIn((True, "Has a number, name or date (GTA 6)"),
                      self.rule("GTA 6 ka naya leak", topic="gta 6", name="GTA 6"), "the 6 in GTA 6 is the name")
        self.assertIn((True, "Has a number, name or date (number)"), self.rule("Ye 5 galtiyan mat karna"))
        self.assertIn((True, "Has a number, name or date (date)"), self.rule("Jo hua December mein"))
        self.assertIn((False, "No number, name or date: any one of them makes a title concrete"),
                      self.rule("Ye dekh ke maza aa gaya"))

    def test_vague_words_gaali_and_repeats(self):
        lines = dict((line.split(":")[0], ok) for ok, line in self.rule("SHOCKING sach, chutiya bana diya, sach mein"))
        self.assertFalse(lines["Vague word"])
        self.assertFalse(lines["Swear word without stars"])
        self.assertFalse(lines["Word used twice"])
        joined = " ".join(line for _, line in self.rule("Critics ne ch***ya bana diya"))
        self.assertNotIn("Swear word", joined, "stars are fine")

    def test_the_thumbnail(self):
        lines = self.rule("Paneer Tikka ka asli tarika", "DHABA STYLE")
        self.assertIn((True, "Thumbnail: 2 words"), lines)
        self.assertIn((True, "Thumbnail does not repeat the title"), lines)
        self.assertIn((True, "Thumbnail: 4 words, fine; 3 or fewer is better"), self.rule("Dal", "EK DO TEEN CHAAR"))
        self.assertFalse(self.rule("Dal", "EK DO TEEN CHAAR PAANCH")[1][0])
        self.assertIn("\"tikka\"", self.rule("Paneer Tikka ka asli tarika", "TIKKA HACK")[-1][1])

    def test_splitting_what_was_sent(self):
        self.assertEqual(titles.split_prefix("gaming: GTA 6 ka leak"), ("gaming", "GTA 6 ka leak"))
        self.assertEqual(titles.split_prefix("Plain title"), (None, "Plain title"))
        self.assertEqual(titles.split_thumb("A || B // C | MAP LEAK"), ("A || B // C", "MAP LEAK"))
        self.assertEqual(titles.split_thumb("A || B"), ("A || B", None), "his own '||' never splits off a thumbnail")


class Check(Base):
    def setUp(self):
        super().setUp()
        self.s = niche_settings()
        seed_niche(self.conn)
        seed_titles(self.conn)
        channels.tidy(self.s, self.conn)

    def test_the_niche_patterns_have_counts(self):
        got = titles.check(self.s, self.conn, "Paneer Tikka ghar pe kaise banaye | DHABA STYLE", NOW)
        self.assertEqual(got["own"]["name"], "Riya Cooks", "the channel guessed from the topic")
        self.assertEqual((got["topic"], got["thumb"]), ("paneer tikka", "DHABA STYLE"))
        lang = next(p for p in got["patterns"] if p["key"] == "lang")
        self.assertEqual(lang["sides"]["long"], {"yes": (18, 36), "no": (0, 36)})
        self.assertNotIn("short", lang["sides"], "too few Hinglish Shorts to say anything")
        self.assertTrue(lang["mine"])
        text = titles.message(self.s, got)
        self.assertIn("Title check · Riya Cooks", text)
        self.assertIn("- Hinglish or Hindi title (like yours): long 50% of 36 · English title: long 0% of 36", text)
        self.assertIn("These are patterns, not tested", text)
        self.assertIn("BEST PERFORMERS ON PANEER TIKKA", text)
        self.assertIn("· 3.0x", text)
        self.assertLess(len(text), 4000, "one Telegram message")

    def test_the_channel_named_or_not(self):
        got = titles.check(self.s, self.conn, "cooking: Dal ki kahani | DAL", NOW)
        self.assertEqual((got["own"]["name"], got["title"], got["topic"]), ("Riya Cooks", "Dal ki kahani", "dal"))
        with self.assertRaises(ValueError) as e:
            titles.check(self.s, self.conn, "Avengers: Doomsday Review", NOW)
        self.assertIn("Which channel is this title for?", str(e.exception),
                      "'Avengers' is not a channel: all of it is the title")
        with self.assertRaises(ValueError):
            titles.check(self.s, self.conn, "cooking:  | DAL", NOW)

    def test_the_pack_part(self):
        own = self.s.channels("own")[0]
        lines = titles.pack_lines(self.s, self.conn, own, "long", NOW)
        self.assertIn("Patterns, not tested", lines[0])
        self.assertTrue(any("long 50% of 36" in line for line in lines))
        self.assertEqual(titles.pack_lines(self.s, self.conn, own, "short", NOW), [], "too few Shorts for any pattern")

    def test_the_command(self):
        home = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: shutil.rmtree(home))
        (home / "vidur.yaml").write_text(yaml.safe_dump(self.s.data), encoding="utf-8")
        conn = db.connect(home / "vidur.db")
        import time
        now = int(time.time())
        seed_niche(conn, now)
        seed_titles(conn, now)
        channels.tidy(self.s, conn)
        conn.close()
        out = io.StringIO()
        self.assertEqual(cli.main(["--home", str(home), "title", "Paneer", "Tikka", "ka", "sach", "|", "DHABA"], out), 0)
        self.assertIn("Title check · Riya Cooks", out.getvalue())
        out = io.StringIO()
        self.assertEqual(cli.main(["--home", str(home), "title", "Kuch bhi"], out), 2)
        self.assertIn("python -m vidur title gaming:", out.getvalue())
