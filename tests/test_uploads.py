"""His new uploads on his Telegram channel (Vidur 1.4.0, his word, 6 Dec 2026: "post something from my channel"):
each new video or Short of a channel in publish.channel_from goes out once, by itself, after the hourly collect."""
from vidur import db
from vidur.publish import drafts, nudges, uploads

from .helpers import DAY, NOW, OWN, W1, Base, niche_settings, seed_niche, seed_video


def channel_settings(**publish):
    s = niche_settings()
    s.data["publish"] = {"telegram_channel": "@riyacooks", "channel_from": ["riyacooks"],
                         "signature": "- Vidur ({owner}'s AI Advisor)", **publish}
    return s


class Uploads(Base):
    def setUp(self):
        super().setUp()
        seed_niche(self.conn)
        self.sent = []

    def send(self, text):
        self.sent.append(text)
        return {"id": len(self.sent), "link": f"https://t.me/riyacooks/{len(self.sent)}"}

    def go(self, s=None, now=NOW):
        return uploads.run(s or channel_settings(), self.conn, now=now, send=self.send)

    def test_the_first_run_only_notes_what_is_there(self):
        seed_video(self.conn, "old1", OWN, kind="short", age_days=0.2, title="Purana Short #shorts")
        self.assertEqual(self.go(), [])
        self.assertEqual(self.sent, [], "nothing that was there before goes out")
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM drafts").fetchone()[0], 0)

    def test_a_new_short_and_a_new_video_go_out_once_signed(self):
        self.go()
        seed_video(self.conn, "new1", OWN, kind="short", age_days=0.05, title="GTA 6 Ka Naya Trailer #shorts #gta6")
        seed_video(self.conn, "new2", OWN, kind="long", age_days=0.04, title="Poori Kahani")
        seed_video(self.conn, "w1x", W1, kind="short", age_days=0.04, title="Someone else's Short")
        self.assertEqual(self.go(now=NOW + 3600), [])
        self.assertEqual(len(self.sent), 2, "only his own channel's uploads")
        self.assertTrue(self.sent[0].startswith("New Short on Riya Cooks: GTA 6 Ka Naya Trailer\n"
                                                "https://youtube.com/shorts/new1"))
        self.assertTrue(self.sent[1].startswith("New video on Riya Cooks: Poori Kahani\nhttps://youtu.be/new2"))
        self.assertTrue(self.sent[0].endswith("- Vidur (Riya's AI Advisor)"), "signed like every post Vidur writes")
        self.assertEqual(drafts.get(self.conn, 1)["state"], "posted")
        self.go(now=NOW + 7200)
        self.assertEqual(len(self.sent), 2, "never twice")

    def test_an_old_or_hidden_upload_stays_off(self):
        self.go()
        seed_video(self.conn, "late", OWN, kind="short", age_days=2)
        seed_video(self.conn, "gone", OWN, kind="short", age_days=0.1)
        self.conn.execute("UPDATE videos SET status = 'private' WHERE id = 'gone'")
        self.go(now=NOW + 3600)
        self.assertEqual(self.sent, [])

    def test_off_without_channel_from_and_a_refusal_is_said(self):
        seed_video(self.conn, "x1", OWN, kind="short", age_days=0.1)
        self.assertEqual(uploads.run(channel_settings(channel_from=[]), self.conn, now=NOW, send=self.send), [])
        self.assertIsNone(db.get_meta(self.conn, uploads.META), "off: nothing is even noted")
        self.go()

        def refuse(text):
            from vidur.publish import telegram
            raise telegram.SendError("Telegram said: chat not found")
        seed_video(self.conn, "x2", OWN, kind="short", age_days=0.01, now=NOW + 3600)
        out = uploads.run(channel_settings(), self.conn, now=NOW + 3600, send=refuse)
        self.assertEqual(len(out), 1)
        self.assertIn("your new upload could not go to your Telegram channel", out[0])
        self.assertIn("chat not found", out[0])
        self.assertEqual(uploads.run(channel_settings(), self.conn, now=NOW + 7200, send=self.send), [],
                         "a refused one isn't tried every hour")
        self.assertEqual(self.sent, [])

    def test_a_long_video_asks_for_hype_only_where_it_helps(self):
        self.go()
        seed_video(self.conn, "long1", OWN, kind="long", age_days=0.04, title="Poori Kahani")
        seed_video(self.conn, "short1", OWN, kind="short", age_days=0.04, title="Ek Short")
        self.go(now=NOW + 3600)
        long_post, short_post = sorted(self.sent, key=lambda t: "Short" in t)
        self.assertIn("https://youtu.be/long1\n\nEnjoyed it? Hype it on YouTube this week (the Hype button under the "
                      "video): it helps the channel get found.", long_post, "5,000 subscribers: Hype helps")
        self.assertNotIn("Hype", short_post, "Shorts can't be hyped")
        self.assertNotIn("Hype", uploads.text_of("Big", {"kind": "long", "id": "x", "title": "T"}, 600_000))
        self.assertNotIn("Hype", uploads.text_of("New", {"kind": "long", "id": "x", "title": "T"}, 499))


class Nudges(Base):
    """1.7.0: Test & Compare and auto-dubbing reminders in his private chat, and the winner 14 days later."""

    def setUp(self):
        super().setUp()
        seed_niche(self.conn)

    def test_test_and_compare_dubbing_and_the_winner(self):
        s = niche_settings()
        seed_video(self.conn, "before", OWN, kind="long", age_days=0.1, title="Pehle Wala")
        self.assertEqual(nudges.run(s, self.conn, NOW), [], "the first run only notes what is there")
        seed_video(self.conn, "v1", OWN, kind="long", age_days=0.02, title="Biryani Ki Kahani #food", now=NOW + 3600)
        seed_video(self.conn, "s1", OWN, kind="short", age_days=0.02, title="Ek Short", now=NOW + 3600)
        got = nudges.run(s, self.conn, NOW + 3600)
        self.assertEqual(len(got), 1, "long videos only")
        self.assertTrue(got[0].startswith("Vidur · Your new video is up: Biryani Ki Kahani (Riya Cooks)\n\n"
                                          "• Test & Compare: in YouTube Studio on a computer"), got[0])
        self.assertNotIn("dubbing", got[0], "a cooking channel")
        self.assertEqual(nudges.run(s, self.conn, NOW + 7200), [], "once")
        self.assertEqual(nudges.run(s, self.conn, NOW + 13 * DAY), [])
        winner = nudges.run(s, self.conn, NOW + 3600 + 14 * DAY)
        self.assertEqual(len(winner), 1)
        self.assertIn('Vidur · Test & Compare: 14 days on "Biryani Ki Kahani" (Riya Cooks)', winner[0])
        self.assertIn("https://studio.youtube.com/video/v1/edit", winner[0])
        self.assertEqual(nudges.run(s, self.conn, NOW + 15 * DAY), [], "the winner reminder comes once")

    def test_anime_and_gaming_long_videos_get_the_dubbing_line(self):
        s = niche_settings(niche="anime")
        nudges.run(s, self.conn, NOW)
        seed_video(self.conn, "a1", OWN, kind="long", age_days=0.01, title="Naruto Ki Kahani", now=NOW + 3600)
        got = nudges.run(s, self.conn, NOW + 3600)
        self.assertIn("• Auto-dubbing: check in Studio that automatic dubbing is on for it", got[0])
