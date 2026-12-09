"""Vidur 1.14.0 (his words, 8 Dec 2026: "So yes, you can post reels on Instagram"; "before posting you will notify me, and
without my approval you will not post that … give me a button like approve or add music"): a Reel waits in his chat;
no tap, no post. Since 9 Dec 2026 (his words: music on every Reel) a Reel with a trending song gets four buttons
(tests/test_music.py); when no song is found, as here (the pretend Instagram has no music list), the card is the one
from before, with ✅ Approve and 🎵 Add music. Also the GIF meme's video and its frame. All against a pretend
internet: no keys."""
from __future__ import annotations

import json
from pathlib import Path

from vidur import buttons, instagram, net
from vidur.publish import media, memecard, reel, reels

from .test_social import SLOT, Social


class Reels(Social):
    def setUp(self):
        super().setUp()
        self.videos: list[bytes] = []
        self.status = ["IN_PROGRESS", "FINISHED"]
        self.video = self.home / "out" / "r.mp4"
        self.video.parent.mkdir(parents=True, exist_ok=True)
        self.video.write_bytes(b"\x00" * 20000)

    def telegram(self, call):
        if call["url"].rsplit("/", 1)[-1] == "sendVideo":
            self.tg.append(("sendVideo", {}))
            self.videos.append(call["body"])
            return net.Response(200, json.dumps({"ok": True, "result": {"message_id": 801}}).encode())
        return super().telegram(call)

    def instagram(self, call):
        path = call["url"].split("?")[0].rsplit("/", 1)[-1]
        if path == "C1" and call["method"] == "GET":
            self.graph.append((call["method"], "C1", call["query"]))
            st = self.status.pop(0) if len(self.status) > 1 else self.status[0]
            return net.Response(200, json.dumps({"status_code": st}).encode())
        return super().instagram(call)

    def offer(self, sound=True):
        return reels.offer(self.s, self.conn, self.home, "riyacooks", str(self.video), "Caption here #food", "meme",
                           sound, '"A setup" / "A turn"', made={"mood": "smug"}, now=SLOT)

    def test_a_reel_waits_in_his_chat_with_two_buttons(self):
        rid = self.offer()
        self.assertEqual(rid, 1)
        body = self.videos[0]
        self.assertIn(b'"callback_data": "vd:rp:1"', body)
        self.assertIn(b'"callback_data": "vd:rm:1"', body)
        self.assertIn("It has its own sound (the clip's), so ✅ Approve posts it as it is.".encode(), body)
        self.assertIn(b"No tap, no post", body)
        self.assertEqual(reels.get(self.conn, 1)["state"], "waiting")
        self.assertEqual([g for g in self.graph if g[0] == "POST"], [], "nothing posted without his tap")
        reels.offer(self.s, self.conn, self.home, "riyacooks", str(self.video), "c", "meme", False, "x", now=SLOT)
        self.assertIn("no sound of its own".encode(), self.videos[1])

    def test_add_music_sends_the_steps_and_posts_nothing(self):
        self.offer()
        got = buttons.tap(self.s, self.conn, self.home, "vd:rm:1", now=SLOT + 60)
        self.assertIsNone(got.job)
        steps = got.send[0].text
        self.assertIn("Save to gallery", steps)
        self.assertIn("tap +, then Reel", steps)
        self.assertIn("music note", steps)
        self.assertIn("Lower the clip's own sound", steps, "this clip has sound of its own")
        self.assertIn("Caption here #food", steps)
        self.assertEqual(reels.get(self.conn, 1)["state"], "manual")
        again = buttons.tap(self.s, self.conn, self.home, "vd:rp:1", now=SLOT + 120)
        self.assertTrue(again.alert, "decided already: Approve does nothing now")
        self.assertEqual([g for g in self.graph if g[0] == "POST"], [])

    def test_approve_puts_it_online_and_posts_the_reel(self):
        self.offer()
        got = buttons.tap(self.s, self.conn, self.home, "vd:rp:1", now=SLOT + 60)
        self.assertEqual(got.job, ("reel", 1))
        self.assertEqual(reels.get(self.conn, 1)["state"], "posting")
        waits = []
        r = reels.post(self.s, self.conn, self.home, 1, put=self.put,
                       publish=lambda *a: instagram.publish_reel(*a, wait=waits.append), now=SLOT + 90)
        self.assertEqual((r["state"], r["link"]), ("posted", "https://www.instagram.com/p/abc/"))
        posts = [g for g in self.graph if g[0] == "POST"]
        self.assertEqual({k: posts[0][2][k] for k in ("media_type", "share_to_feed", "caption")},
                         {"media_type": "REELS", "share_to_feed": "true", "caption": "Caption here #food"})
        self.assertTrue(posts[0][2]["video_url"].endswith("/r.mp4"))
        self.assertEqual(waits, [10], "a video is checked every 10 seconds until Instagram is done with it")
        self.assertFalse(self.video.exists(), "posted: the file goes")

    def test_a_failed_post_goes_back_to_waiting(self):
        self.offer()
        buttons.tap(self.s, self.conn, self.home, "vd:rp:1", now=SLOT + 60)

        def refuse(*a, **k):
            raise media.MediaError("GitHub refused the push.")
        with self.assertRaises(media.MediaError):
            reels.post(self.s, self.conn, self.home, 1, put=refuse)
        self.assertEqual(reels.get(self.conn, 1)["state"], "waiting", "he can tap again")
        self.assertIn("GitHub refused", reels.get(self.conn, 1)["error"])

    def test_no_tap_means_no_post_and_the_file_goes(self):
        self.offer()
        self.assertEqual(reels.tidy(self.conn, SLOT + 47 * 3600), 0)
        self.assertEqual(reels.tidy(self.conn, SLOT + 49 * 3600), 1)
        self.assertEqual(reels.get(self.conn, 1)["state"], "expired")
        self.assertFalse(self.video.exists())
        late = buttons.tap(self.s, self.conn, self.home, "vd:rp:1", now=SLOT + 50 * 3600)
        self.assertTrue(late.alert)
        self.assertEqual(reels.today(self.s, self.conn, "riyacooks", "meme", SLOT), 1)

    def test_a_reel_with_a_song_mixed_in_lets_go_of_both_videos(self):
        self.offer()
        mixed = self.home / "out" / "reel-1-song-1.mp4"
        mixed.write_bytes(b"\x00" * 20000)
        reels.set_song(self.conn, reels.get(self.conn, 1), {"source": "file", "name": "a.mp3"}, str(mixed))
        r = reels.get(self.conn, 1)
        self.assertEqual((r["path"], r["original"]), (str(mixed), str(self.video)))
        self.assertEqual(reels.tidy(self.conn, SLOT + 49 * 3600), 1)
        self.assertFalse(self.video.exists(), "its own video goes")
        self.assertFalse(mixed.exists(), "and the one with the song")

    def test_the_gif_meme_video_command(self):
        cmd, total = reel.meme_command("ffmpeg", "f.png", "c.mp4", [0, 500, 1080, 720],
                                       {"seconds": 2.4, "audio": True}, "o.mp4")
        self.assertEqual(total, 7.2, "three whole loops: never cut mid-loop")
        self.assertIn("-stream_loop", cmd)
        self.assertEqual(cmd[cmd.index("-stream_loop") + 1], "2")
        self.assertEqual(cmd[cmd.index("-map", cmd.index("[v]") - 1) + 3], "1:a:0", "the clip's own sound")
        quiet, _ = reel.meme_command("ffmpeg", "f.png", "c.mp4", [0, 500, 1080, 720], {"seconds": 4}, "o.mp4")
        self.assertIn("anullsrc=r=44100:cl=stereo", quiet, "no sound: a silent track")

        class R:
            def __init__(self, err):
                self.stderr, self.returncode = err, 0
        said = ["  Duration: 00:00:02.40, start: 0.0\n  Stream #0:0: Video: h264, yuv420p, 406x276\n"
                "  Stream #0:1: Audio: aac", "[Parsed_volumedetect_0] max_volume: -91.0 dB"]
        info = reel.probe("ffmpeg", "c.mp4", run=lambda *a, **k: R(said.pop(0)))
        self.assertEqual(info, {"seconds": 2.4, "audio": False, "size": (406, 276)}, "a silent track is no sound")

    def test_the_reel_frame_keeps_clear_of_instagrams_buttons(self):
        out = self.home / "frame.png"
        memecard.reel_frame({"setup": "Diwali sale ka free delivery 🎁", "punch": "Platform fee sabko 💀",
                             "clip_size": [406, 276], "name": "ALL THINGS", "out": str(out)})
        note = json.loads(out.with_suffix(".json").read_text())
        x, y, w, h = note["hole"]
        self.assertEqual((note["emoji"], note["emoji_missing"]), (2, 0))
        self.assertGreaterEqual(y, memecard.REEL_TOP)
        self.assertLessEqual(y + h, memecard.REEL_H - memecard.REEL_BOTTOM)
        self.assertEqual(w, 1080)
        memecard.reel_frame({"setup": "Tall", "clip_size": [300, 900], "out": str(out)})
        x, y, w, h = json.loads(out.with_suffix(".json").read_text())["hole"]
        self.assertLessEqual(y + h, memecard.REEL_H - memecard.REEL_BOTTOM, "a tall clip is made smaller")
        self.assertLess(w, 1080)
        self.assertTrue(Path(out).is_file())
