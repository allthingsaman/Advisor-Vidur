"""The song test (1.21.0, his words, 16 Dec 2026: "every second post have the song … half will go in the same old way and
half will go with the song, and then we will review that after a week"; "song should go on memes too"). Whose turn it
is, the song's choice (the post's own song first, no song on a tragedy, never a devotional song), its line and buttons
on the card, the post going out as a Reel of its card with the song (or as the picture when that can't be), and the
week's comparison. All against a pretend Instagram, AI and ffmpeg: no internet, no keys."""
from __future__ import annotations

import json
from pathlib import Path

from vidur import buttons, instagram
from vidur.publish import drafts, igpost, music, songs

from .test_social import SLOT, Social

TRENDING = [
    {"audio_id": "t1", "title": "Vailiyaan de Sardaar (From \"Avengers: Doomsday\")", "artist": "Jasmine Sandlas",
     "seconds": 180.0, "link": "https://www.instagram.com/reels/audio/t1/", "download_url": "", "from": "trending"},
    {"audio_id": "t2", "title": "Saat Hin Ghodva Suraj Dev", "artist": "Anuradha Paudwal", "seconds": 300.0,
     "link": "", "download_url": "", "from": "trending"},
    {"audio_id": "t3", "title": "Hormone", "artist": "VEX", "seconds": 150.0, "link": "", "download_url": "",
     "from": "trending"}]
STOCK = {"epic cinematic trailer": [{"audio_id": "m1", "title": "Big Screen Blockbuster", "artist": "Global Genius",
                                     "seconds": 120.0, "link": "", "download_url": "https://cdn.example/m1"}],
         "sad emotional piano": [{"audio_id": "m2", "title": "Holding On", "artist": "Rachael Fuller",
                                  "seconds": 140.0, "link": "", "download_url": "https://cdn.example/m2"}]}


class Songs(Social):
    def setUp(self):
        super().setUp()
        self.asked: list[str] = []
        self.said: list = []
        self.found: list[str] = []
        self.conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES ('music_trending:riyacooks', ?)",
                          (json.dumps({"at": SLOT, "tracks": TRENDING}),))
        self.conn.commit()

    def ask(self, prompt, **kw):
        self.asked.append(prompt)
        self.assertEqual(kw["role"], "meme_judge", "a creative choice: the best model")
        return (self.said.pop(0) if self.said else {"vibe": "hype", "own": True, "pick": 1, "fit": 9,
                                                     "why": "The film's own anthem."}), None

    def find(self, words):
        self.found.append(words)
        return [dict(t) for t in STOCK.get(words, [])]

    def post(self, kind="news", story="Avengers Doomsday's Punjabi anthem goes viral", text="The anthem is out.",
             carousel=False):
        img = self.home / "out" / f"card-{len(self.asked)}-{kind}.jpg"
        img.parent.mkdir(parents=True, exist_ok=True)
        img.write_bytes(b"\xff\xd8" + b"\x00" * 3000)
        self.conn.execute("INSERT INTO drafts (target, text, made_by, state, created_at, account, image, "
                          "scheduled_at) VALUES ('instagram', ?, 'vidur', 'scheduled', ?, 'riyacooks', ?, ?)",
                          (text, SLOT - 3600, str(img), SLOT))
        did = self.conn.execute("SELECT MAX(id) FROM drafts").fetchone()[0]
        made = {"carousel": ["https://a/1.jpg", "https://a/2.jpg"]} if carousel else {}
        if kind == "meme":
            made["meme"] = {"setup": "Me at the premiere", "punch": "Bhangra on", "flip": "fans dance"}
        self.conn.execute("INSERT INTO ig_posts (draft_id, account, slot_at, kind, story, image_url, made) VALUES "
                          "(?, 'riyacooks', ?, ?, ?, ?, ?)", (did, SLOT + did, "meme" if kind == "meme" else "news",
                                                             ("Meme · " if kind == "meme" else "") + story,
                                                             f"https://m.example/{did}.jpg", json.dumps(made)))
        self.conn.commit()
        return did

    def made(self, did):
        return json.loads(self.conn.execute("SELECT made FROM ig_posts WHERE draft_id = ?", (did,)).fetchone()[0])

    def attach(self, did):
        return songs.attach(self.s, self.conn, self.home, None, did, SLOT, ask=self.ask, find=self.find)

    # --- whose turn -----------------------------------------------------------------------------------------------

    def test_every_second_post_and_meme_has_a_song(self):
        got = [self.attach(self.post()) for _ in range(4)]
        self.assertEqual(got, ["song", "plain", "song", "plain"], "news posts take turns")
        memes = [self.attach(self.post("meme")) for _ in range(2)]
        self.assertEqual(memes, ["song", "plain"], "memes take their own turns")
        self.assertEqual(self.attach(self.post(carousel=True)), "", "a carousel keeps its own Reel")
        self.assertEqual(self.attach(self.post()), "song", "and doesn't count")

    def test_when_no_song_fits_the_next_post_takes_the_turn(self):
        self.said = [{"pick": 1, "fit": 4, "why": "weak"}]
        self.assertEqual(self.attach(self.post()), "song-none")
        self.assertIn("fitted only 4/10", self.made(1)["song_why"])
        self.assertEqual(self.attach(self.post()), "song", "so about half still get songs")

    def test_off_means_no_test(self):
        self.s.data["instagram"]["songs"] = {"on": False}
        self.assertEqual(self.attach(self.post()), "")

    # --- the choice -----------------------------------------------------------------------------------------------

    def test_the_films_own_song_first_and_never_a_devotional_one(self):
        self.attach(self.post())
        s = self.made(1)["song"]
        self.assertEqual((s["audio_id"], s["own"], s["fit"]), ("t1", True, 9))
        self.assertIn("Vailiyaan de Sardaar", self.asked[0])
        self.assertNotIn("Suraj Dev", self.asked[0], "a Chhath song never reaches the list (16 Dec's trending list)")
        self.assertIn("Big Screen Blockbuster by Global Genius (stock music, mood: epic cinematic trailer", self.asked[0])
        self.assertEqual(s["audio_volume"], 100, "the video is silent: the song is all you hear")

    def test_a_tragedy_gets_no_song_and_no_ai_call(self):
        self.assertEqual(self.attach(self.post(story="Stampede at the premiere: 3 dead")), "song-none")
        self.assertEqual(self.asked, [])
        self.assertIn("tragedy", self.made(1)["song_why"])

    def test_a_memes_own_words_are_never_taken_for_a_tragedy(self):
        """The laptop trial: the Meta outage meme ("Backup bhi crash ho gaya") was taken for a tragedy."""
        self.assertEqual(self.attach(self.post("meme", story="Meta Services Outage Hits India",
                                               text="Backup bhi crash ho gaya")), "song")
        self.assertEqual(len(self.asked), 1)

    def test_one_death_may_get_a_calm_song(self):
        self.said = [{"vibe": "a farewell", "own": False, "pick": 4, "fit": 8, "why": "soft piano for a farewell"}]
        self.attach(self.post(story="Veteran actor passes away at 89", text="Rest in peace."))
        self.assertEqual(self.made(1)["song"]["title"], "Holding On")

    def test_a_song_used_lately_on_the_page_is_not_offered(self):
        self.attach(self.post())
        self.attach(self.post())                          # plain
        self.attach(self.post())
        self.assertNotIn("Vailiyaan", self.asked[1], "used on this page in the last 3 days")

    def test_the_moods_are_read_once_a_day(self):
        self.attach(self.post())
        n = len(self.found)
        self.attach(self.post())
        self.attach(self.post())
        self.assertEqual(len(self.found), n)
        self.assertEqual(n, len(songs.MOODS))

    # --- the card ------------------------------------------------------------------------------------------------

    def test_the_card_says_which_half_with_its_buttons(self):
        a, b = self.post(), self.post()
        self.attach(a)
        self.attach(b)
        line = songs.card_line(self.conn, a)
        self.assertIn("goes out as a short Reel of the same card with \"Vailiyaan de Sardaar", line)
        self.assertIn("its own film's song", line)
        self.assertEqual(songs.keys_row(self.conn, a), [("🔁 Other song", f"vd:so:{a}"), ("🔇 No song", f"vd:sn:{a}")])
        self.assertIn("goes out as a picture (the next one gets a song)", songs.card_line(self.conn, b))
        self.assertEqual(songs.keys_row(self.conn, b), [])
        card = igpost.preview_card(self.s, self.conn, self.home, a)
        self.assertIn("🎵 Song test", card.text)
        self.assertEqual(card.keys[1], songs.keys_row(self.conn, a))

    def test_no_song_and_other_song(self):
        did = self.post()
        self.attach(did)
        self.said = [{"vibe": "hype", "own": False, "pick": 2, "fit": 7, "why": "big and cinematic"}]
        got = buttons.tap(self.s, self.conn, self.home, f"vd:so:{did}", now=SLOT)
        self.assertEqual(got.job, ("postsong", did))
        done = songs.finish(self.s, self.conn, self.home, did, now=SLOT, ask=self.ask, find=self.find)
        self.assertIn("now goes out with \"Big Screen Blockbuster\"", done.send[0].text)
        self.assertNotIn("Vailiyaan", self.asked[-1], "never the one he turned down")
        got = buttons.tap(self.s, self.conn, self.home, f"vd:sn:{did}", now=SLOT)
        self.assertIn("as a picture", got.toast)
        self.assertIsNone(songs.song_of(self.made(did)))

    # --- posting ---------------------------------------------------------------------------------------------------

    def publish(self, did, refuse=False, video=True):
        calls = []

        def still(settings, image, out, secs):
            calls.append(("still", secs))
            if not video:
                return None
            Path(out).parent.mkdir(parents=True, exist_ok=True)
            Path(out).write_bytes(b"\x00" * 20000)
            return out

        def reel_post(settings, conn, home, slug, url, caption, audio=None):
            calls.append(("reel", url, audio))
            if refuse:
                raise instagram.SongRefused("Invalid audio (HTTP 400)")
            return {"id": "R9", "link": "https://www.instagram.com/reel/R9/"}
        d = drafts.get(self.conn, did)
        p = self.conn.execute("SELECT * FROM ig_posts WHERE draft_id = ?", (did,)).fetchone()
        got = songs.publish(self.s, self.conn, self.home, d, p, self.made(did), still=still,
                            put=lambda s, h, path: "https://m.example/song.mp4", reel_post=reel_post)
        return got, calls

    def test_a_post_with_a_song_goes_out_as_a_reel_of_its_card(self):
        did = self.post()
        self.attach(did)
        got, calls = self.publish(did)
        self.assertEqual(got["link"], "https://www.instagram.com/reel/R9/")
        self.assertEqual(calls[0], ("still", 10.0), "a news card shows 10 seconds")
        self.assertEqual(calls[1][2], {"audio_id": "t1", "audio_volume": 100, "video_volume": 1})
        self.assertTrue(self.made(did)["song_posted"])

    def test_a_refused_song_or_no_video_means_the_picture(self):
        did = self.post()
        self.attach(did)
        got, _ = self.publish(did, refuse=True)
        self.assertIsNone(got)
        self.assertIn("Instagram refused the song", self.made(did)["song_why"])
        got, _ = self.publish(did, video=False)
        self.assertIsNone(got)
        self.assertFalse(self.made(did)["song_posted"])

    def test_igpost_publish_uses_the_reel_and_falls_back_to_the_picture(self):
        did = self.post()
        self.attach(did)
        from unittest import mock
        with mock.patch.object(songs, "publish", return_value={"id": "R9", "link": "L"}) as sp, \
                mock.patch.object(instagram, "publish_photo") as photo:
            igpost.publish(self.s, self.conn, self.home, drafts.get(self.conn, did))
        self.assertTrue(sp.called)
        self.assertFalse(photo.called)
        with mock.patch.object(songs, "publish", return_value=None), \
                mock.patch.object(instagram, "publish_photo", return_value={"id": "P1", "link": "L2"}) as photo:
            igpost.publish(self.s, self.conn, self.home, drafts.get(self.conn, did))
        self.assertTrue(photo.called, "the picture when the Reel can't be")

    # --- the review -------------------------------------------------------------------------------------------------

    def test_the_week_compares_the_two_halves(self):
        for k in range(4):
            did = self.post()
            self.attach(did)
            made = self.made(did)
            made["song_posted"] = made.get("song_test") == "song"
            self.conn.execute("UPDATE ig_posts SET made = ?, media_id = ?, posted_at = ? WHERE draft_id = ?",
                              (json.dumps(made), f"M{did}", SLOT - 3 * 86400, did))
            reach = 2000 if made["song_posted"] else 1000
            self.conn.execute("INSERT INTO ig_media (id, account, reach, shares, saved) VALUES (?, 'riyacooks', ?, "
                              "?, ?)", (f"M{did}", reach, 10, 4))
        lines = songs.report_lines(self.s, self.conn, SLOT)
        self.assertEqual(len(lines), 1)
        self.assertIn("news posts · song: reach 2000, 5.0 sends and 2.0 saves per 1,000 (2) | picture: reach 1000, "
                      "10.0 sends and 4.0 saves per 1,000 (2)", lines[0])
        self.assertIn("memes · song: none with numbers yet", lines[0])

    def test_devotional_list_catches_chhath_songs(self):
        for title in ("Saat Hin Ghodva Suraj Dev", "Saat Hi Ghodwa Suhag Dev Chhath", "Chhathi Maiya Aayi"):
            self.assertTrue(music.devotional({"title": title}), title)
        self.assertFalse(music.devotional({"title": "Hormone"}))
