"""Vidur 1.14.0 (his words, 8 Dec 2026: "So yes, you can post reels on Instagram"; "before posting you will notify me, and
without my approval you will not post that … give me a button like approve or add music"): a Reel waits in his chat;
no tap, no post. Since 9 Dec 2026 (his words: music on every Reel) a Reel with a trending song gets four buttons
(tests/test_music.py); when no song is found, as here (the pretend Instagram has no music list), the card is the one
from before, with ✅ Approve and 🎵 Add music. Also the GIF meme's video and its frame. All against a pretend
internet: no keys.

Since 1.21.0 (his word, 16 Dec 2026: "from now on you can simply post reels without my approval as well"): every Reel
has a time an hour after its card and goes out by itself unless he taps ✖ Skip; ✅ Approve is ▶ Post now."""
from __future__ import annotations

import json
import subprocess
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

    def test_a_reel_comes_to_his_chat_with_its_time_and_buttons(self):
        rid = self.offer()
        self.assertEqual(rid, 1)
        body = self.videos[0]
        self.assertIn(b'"text": "\\u25b6 Post now", "callback_data": "vd:rp:1"', body)
        self.assertIn(b'"callback_data": "vd:rm:1"', body)
        self.assertIn(b'"callback_data": "vd:rx:1"', body, "✖ Skip")
        self.assertIn("It has its own sound (the clip's), and goes out with it.".encode(), body)
        self.assertIn("It goes out at 11:00 AM unless you tap ✖ Skip.".encode(), body)
        r = reels.get(self.conn, 1)
        self.assertEqual((r["state"], r["post_at"]), ("waiting", SLOT + 3600), "an hour after its card")
        self.assertEqual([g for g in self.graph if g[0] == "POST"], [], "nothing posted before its time")
        reels.offer(self.s, self.conn, self.home, "riyacooks", str(self.video), "c", "meme", False, "x", now=SLOT)
        self.assertIn("No song fitted it, so it goes out with its own sound".encode(), self.videos[1])
        self.assertGreaterEqual(reels.get(self.conn, 2)["post_at"], SLOT + 3600 + reels.GAP,
                                "never two Reels of one page within 50 minutes")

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

    def test_a_reel_held_for_his_song_is_let_go_after_two_days(self):
        self.offer()
        self.assertEqual(reels.tidy(self.conn, SLOT + 49 * 3600), 0, "a timed Reel is never let go")
        buttons.tap(self.s, self.conn, self.home, "vd:rs:1", now=SLOT + 60)
        self.assertIsNone(reels.get(self.conn, 1)["post_at"], "🎵 My song holds the clock")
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
        self.conn.execute("UPDATE reels SET post_at = NULL")           # held: only a held Reel is let go
        r = reels.get(self.conn, 1)
        self.assertEqual((r["path"], r["original"]), (str(mixed), str(self.video)))
        self.assertEqual(reels.tidy(self.conn, SLOT + 49 * 3600), 1)
        self.assertFalse(self.video.exists(), "its own video goes")
        self.assertFalse(mixed.exists(), "and the one with the song")

    # --- by themselves at their time (1.21.0) -----------------------------------------------------------------

    def publish(self, refuse_song=0, fail=0):
        calls = []

        def go(settings, conn, home, slug, url, caption, audio=None):
            calls.append(audio)
            if audio and refuse_song:
                raise instagram.SongRefused("Invalid audio (HTTP 400)")
            if len(calls) <= fail:
                raise instagram.InstagramError("Instagram said HTTP 500: An unknown error occurred")
            return {"id": "R1", "link": "https://www.instagram.com/reel/R1/"}
        return calls, go

    def test_with_no_tap_it_goes_out_at_its_time(self):
        self.offer()
        calls, go = self.publish()
        self.assertEqual(reels.post_due(self.s, self.conn, self.home, SLOT + 3599, put=self.put, publish=go), [])
        self.assertEqual(calls, [], "not before its time")
        edits = []
        self.assertEqual(reels.post_due(self.s, self.conn, self.home, SLOT + 3600, put=self.put, publish=go,
                                        edit=lambda *a: edits.append(a)), [])
        r = reels.get(self.conn, 1)
        self.assertEqual((r["state"], r["link"]), ("posted", "https://www.instagram.com/reel/R1/"))
        self.assertIn("✅ Reel #1 posted", json.dumps(edits[0][2]["reply_markup"], ensure_ascii=False),
                      "its card says so")
        self.assertEqual(reels.post_due(self.s, self.conn, self.home, SLOT + 7200, put=self.put, publish=go), [])
        self.assertEqual(len(calls), 1, "once")

    def test_skip_stops_it(self):
        self.offer()
        got = buttons.tap(self.s, self.conn, self.home, "vd:rx:1", now=SLOT + 60)
        self.assertIn("skipped", got.toast)
        calls, go = self.publish()
        reels.post_due(self.s, self.conn, self.home, SLOT + 4000, put=self.put, publish=go)
        self.assertEqual((calls, reels.get(self.conn, 1)["state"]), ([], "skipped"))
        self.assertTrue(buttons.tap(self.s, self.conn, self.home, "vd:rp:1", now=SLOT + 4100).alert)

    def test_a_refused_song_goes_out_with_its_own_sound(self):
        self.offer()
        self.conn.execute("UPDATE reels SET music = ?", (json.dumps({"source": "instagram", "audio_id": "9",
                                                                     "title": "Song"}),))
        calls, go = self.publish(refuse_song=1)
        out = reels.post_due(self.s, self.conn, self.home, SLOT + 3600, put=self.put, publish=go)
        self.assertEqual(calls, [{"audio_id": "9", "audio_volume": None, "video_volume": None}, None])
        self.assertEqual(reels.get(self.conn, 1)["state"], "posted")
        self.assertIn("refused its song", out[0])

    def test_a_failed_try_is_tried_again_then_he_hears(self):
        self.offer()
        calls, go = self.publish(fail=9)
        t = SLOT + 3600
        for n in range(reels.AUTO_TRIES):
            out = reels.post_due(self.s, self.conn, self.home, t, put=self.put, publish=go)
            t += reels.RETRY
        self.assertEqual(len(calls), reels.AUTO_TRIES)
        self.assertIn("did not go out after 3 tries", out[0])
        r = reels.get(self.conn, 1)
        self.assertEqual((r["state"], r["post_at"]), ("waiting", None), "his ▶ Post now can still put it out")

    def test_an_unplanned_fault_in_one_reel_never_stops_the_next(self):
        self.offer()
        reels.offer(self.s, self.conn, self.home, "riyacooks", str(self.video), "Second", "meme", False, "x", now=SLOT)
        self.conn.execute("UPDATE reels SET post_at = ?", (SLOT,))
        calls, go = self.publish()

        def put(settings, home, path, now):
            if not calls and not put.failed:
                put.failed = True
                raise subprocess.TimeoutExpired("git", 120)
            return self.put(settings, home, path, now)
        put.failed = False
        self.assertEqual(reels.post_due(self.s, self.conn, self.home, SLOT + 60, put=put, publish=go), [])
        self.assertEqual(reels.get(self.conn, 2)["state"], "posted")
        r = reels.get(self.conn, 1)
        self.assertEqual((r["state"], r["post_at"], r["tries"]), ("waiting", SLOT + 60 + reels.RETRY, 1))
        self.assertIn("timed out", r["error"])

    def stuck(self, **change):
        """A Reel whose run died while posting it (25 Dec 2026: #46 and #47 stayed "posting" for a day)."""
        self.offer()
        self.conn.execute("UPDATE reels SET state = 'posting', decided_at = ?", (SLOT + 3600,))
        for k, v in change.items():
            self.conn.execute(f"UPDATE reels SET {k} = ?", (v,))

    def test_a_reel_left_posting_goes_out_after_an_hour(self):
        self.stuck()
        calls, go = self.publish()
        t = SLOT + 3600
        self.assertEqual(reels.post_due(self.s, self.conn, self.home, t + 1800, put=self.put, publish=go), [])
        self.assertEqual(reels.get(self.conn, 1)["state"], "posting", "a run may still be on it")
        reels.post_due(self.s, self.conn, self.home, t + 3600, put=self.put, publish=go)
        self.assertEqual((reels.get(self.conn, 1)["state"], calls), ("waiting", []))
        reels.post_due(self.s, self.conn, self.home, t + 3600 + reels.RETRY, put=self.put, publish=go)
        self.assertEqual((reels.get(self.conn, 1)["state"], len(calls)), ("posted", 1))

    def test_a_reel_left_posting_that_is_on_instagram_is_never_posted_again(self):
        self.stuck()
        cap = reels.get(self.conn, 1)["caption"]
        self.newest_posts = [{"id": "P1", "caption": cap, "permalink": "https://www.instagram.com/p/P1/"},
                             {"id": "R7", "caption": cap, "permalink": "https://www.instagram.com/reel/R7/"}]
        calls, go = self.publish()
        self.assertEqual(reels.post_due(self.s, self.conn, self.home, SLOT + 9000, put=self.put, publish=go), [])
        r = reels.get(self.conn, 1)
        self.assertEqual((r["state"], r["media_id"], calls), ("posted", "R7", []), "the Reel, not a post like it")

    def test_a_reel_left_posting_too_often_waits_for_his_tap(self):
        self.stuck(tries=reels.AUTO_TRIES - 1)
        calls, go = self.publish()
        out = reels.post_due(self.s, self.conn, self.home, SLOT + 9000, put=self.put, publish=go)
        self.assertIn("Vidur stopped while posting it", out[0])
        r = reels.get(self.conn, 1)
        self.assertEqual((r["state"], r["post_at"], calls), ("waiting", None, []))

    def test_his_tap_and_its_time_never_post_it_twice(self):
        self.offer()
        buttons.tap(self.s, self.conn, self.home, "vd:rp:1", now=SLOT + 3590)
        calls, go = self.publish()
        reels.post_due(self.s, self.conn, self.home, SLOT + 3600, put=self.put, publish=go)
        self.assertEqual(calls, [], "his tap has it")

    def test_his_own_song_starts_the_clock_again(self):
        self.offer()
        buttons.tap(self.s, self.conn, self.home, "vd:rs:1", now=SLOT + 60)
        reels.resend(self.s, self.conn, self.home, 1)
        self.assertIsNotNone(reels.get(self.conn, 1)["post_at"], "his song is in: 30 minutes on")

    def test_a_reel_goes_out_only_in_his_day(self):
        import datetime as dt
        from .test_social import IST
        late = int(dt.datetime(2027, 1, 10, 23, 0, tzinfo=IST).timestamp())
        at = reels.free_time(self.s, self.conn, "riyacooks", late + 3600)
        self.assertEqual(dt.datetime.fromtimestamp(at, IST).strftime("%d %H:%M"), "11 08:00")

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
