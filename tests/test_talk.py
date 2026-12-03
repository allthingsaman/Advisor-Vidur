"""How the owner talks on camera, measured from transcripts of his own videos."""
import io
import os
import shutil
import tempfile
from pathlib import Path

from vidur import cli, db, talk

from .helpers import OWN, W1, Base, seed_niche, seed_video

FILLER = "khana banta hai garam garam"          # 5 plain words, none of them counted as anything


def lines(*parts):
    """Timed transcript lines from (start, end, text)."""
    return "\n".join(f"[{a:.2f}-{b:.2f}] {t}" for a, b, t in parts)


def filler(n_words: int) -> str:
    words = (FILLER.split() * (n_words // 5 + 1))[:n_words]
    return " ".join(words)


class Measured(Base):
    def setUp(self):
        super().setUp()
        self.home = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: shutil.rmtree(self.home))
        seed_niche(self.conn)
        seed_video(self.conn, "ownvideo001", OWN, title="Paneer ka sach")
        seed_video(self.conn, "ownvideo002", OWN, title="Dal ki kahani")
        seed_video(self.conn, "watched0001", W1, title="Someone else's video")
        self.conn.commit()
        folder = self.home / talk.FOLDER
        folder.mkdir(parents=True)
        # Video 1: one minute, 230 words. Opens with a question to the viewer, ends with his sign-off.
        (folder / "ownvideo001.txt").write_text(
            "# Paneer ka sach\n# channel: Riya Cooks\n# duration: 1:00.0\n\n" + lines(
                (0, 10, "Kya aapko pata hai paneer kaise banta hai? " + filler(1)),       # 9 words, a question
                (10, 50, "yaar matlab yaar " + filler(208) + " saale"),                  # 212 words, one gaali
                (50, 60, "to chalie bye bye milte hain " + filler(3))),                   # 9 words
            encoding="utf-8")
        # Video 2: one minute of talk in a two-minute stretch (a pause in the middle), 200 words.
        (folder / "ownvideo002.txt").write_text(
            "# Dal ki kahani\n# channel: Riya Cooks\n\n" + lines(
                (0, 30, "tum dekho bhai " + filler(97)),                                   # 100 words
                (90, 120, filler(95) + " to chalie bye bye tu")),                        # 100 words
            encoding="utf-8")
        (folder / "watched0001.txt").write_text(lines((0, 60, filler(200))), encoding="utf-8")
        (folder / "notes.txt").write_text("just notes", encoding="utf-8")

    def test_only_his_own_videos_are_measured(self):
        got = talk.measure(self.conn, self.home / talk.FOLDER)
        self.assertEqual(list(got["channels"]), ["Riya Cooks"])
        self.assertEqual(got["all"]["videos"], 2)
        self.assertEqual(sorted(s.split(":")[0] for s in got["skipped"]), ["notes.txt", "watched0001.txt"])

    def test_the_numbers(self):
        s = talk.measure(self.conn, self.home / talk.FOLDER)["channels"]["Riya Cooks"]
        self.assertEqual(s["words"], 430)
        self.assertEqual(s["wpm_range"], (100, 230), "video 2 spans two minutes for its 200 words")
        self.assertEqual(s["wpm"], 165, "the middle of 230 and 100")
        self.assertEqual(s["wpm_talking"], 215, "while talking: 230 and 200")
        self.assertEqual((s["aap"], s["tum"], s["tu"]), (1, 1, 1))
        self.assertEqual(s["gaali"], [("saale", 1)])
        self.assertEqual(s["gaali_videos"], 1)
        self.assertEqual(dict(s["casual"])["yaar"], round(2 * 1000 / 430, 1))
        self.assertIn(("to chalie bye", 2), s["phrases"], "a phrase in both videos")
        self.assertNotIn("chalie bye", dict(s["phrases"]), "a 2-word phrase inside a 3-word one is not listed twice")
        v1 = next(v for v in s["list"] if v["id"] == "ownvideo001")
        self.assertTrue(v1["opening"].startswith("Kya aapko pata hai"))
        self.assertTrue(v1["ending"].endswith("to chalie bye bye milte hain khana banta hai"), "the last 20 seconds")
        self.assertEqual(v1["questions"], 1)

    def test_the_report_and_the_command(self):
        with open(self.home / "vidur.yaml", "w") as f:
            f.write(f"owner: {{speaking_speed_wpm: 230}}\ncontent:\n  channels:\n"
                    f"    - {{name: Riya Cooks, youtube: {OWN}, niche: cooking}}\n")
        self.conn.close()
        conn = db.connect(self.home / "vidur.db")
        seed_niche(conn)
        for vid in ("ownvideo001", "ownvideo002"):
            seed_video(conn, vid, OWN)
        conn.commit()
        conn.close()
        self.conn = db.connect(":memory:")            # for the base class to close
        out = io.StringIO()
        self.assertEqual(cli.main(["--home", str(self.home), "voice"], out), 0)
        text = out.getvalue()
        self.assertIn("2 of your videos read (3 minutes, 430 words); 2 skipped.", text)
        self.assertIn("Riya Cooks: 2 videos, 165 words a minute", text)
        self.assertIn("The settings say 230 words a minute.", text)
        report = (self.home / talk.REPORT).read_text(encoding="utf-8")
        self.assertIn("# How he talks on camera: the measured numbers", report)
        self.assertIn("- Opens: Kya aapko pata hai paneer", report)
        self.assertIn("## Skipped", report)

    def test_no_transcripts_says_where_they_go(self):
        empty = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: shutil.rmtree(empty))
        got = talk.measure(self.conn, empty / talk.FOLDER)
        self.assertIsNone(got["all"])
        self.assertIn("No transcripts of your own videos found in", talk.text(got))
        self.assertTrue(os.path.basename(talk.FOLDER) == "transcripts")
