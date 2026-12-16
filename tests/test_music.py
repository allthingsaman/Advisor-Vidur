"""Music on every Reel (his words, 9 Dec 2026: "by default add a music to the reel which is popular in India and trending
and fit the vibe of that reel"; "if I like your taste I will just post it, and if I don't I would follow my thing. Like
give you a YouTube link, then from a library you download the YouTube audio, then put that part which I want in that
reel"). The trending song picked for each Reel, its card and buttons, Instagram putting the song on, his own song from
the chat (a name, a YouTube link his laptop downloads, a file he sent, none, the steps), the mixing, and the laptop's
script. All against a pretend Instagram, Telegram, AI, ffmpeg and yt-dlp: no internet, no keys, nothing from YouTube."""
from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
import time
import urllib.parse
from pathlib import Path
from unittest import mock

from vidur import buttons, db, instagram, net, settings as S
from vidur.publish import music, reel, reels

from .test_social import SLOT, Social

ROOT = Path(__file__).resolve().parent.parent
TRENDING = [
    {"audio_id": "a1", "title": "Kesariya", "display_artist": "Arijit Singh", "duration_in_ms": 180000,
     "is_ads_eligible": True, "on_platform_audio_preview_link": "https://www.instagram.com/reels/audio/a1/"},
    {"audio_id": "a2", "title": "Naatu Naatu", "display_artist": "Rahul Sipligunj", "duration_in_ms": 210000,
     "is_ads_eligible": True, "on_platform_audio_preview_link": "https://www.instagram.com/reels/audio/a2/"},
    {"audio_id": "a3", "title": "Tum Hi Ho", "display_artist": "Arijit Singh", "duration_in_ms": 260000,
     "is_ads_eligible": True, "on_platform_audio_preview_link": "https://www.instagram.com/reels/audio/a3/"}]
FOUND = [
    {"audio_id": "s9", "title": "Kesariya (From Brahmastra)", "display_artist": "Arijit Singh, Pritam",
     "duration_in_ms": 268000, "on_platform_audio_preview_link": "https://www.instagram.com/reels/audio/s9/",
     "download_url": "https://cdn.example/s9.m4a?sig=abc"},
    {"audio_id": "s8", "title": "Chaleya", "display_artist": "Arijit Singh", "duration_in_ms": 200000,
     "download_url": "https://cdn.example/s8.m4a"}]


def field(body: bytes, name: str) -> str:
    m = re.search(rb'name="' + name.encode() + rb'"\r\n\r\n(.*?)\r\n--', body, re.S)
    return m.group(1).decode() if m else ""


class Result:
    def __init__(self, err="", code=0):
        self.stderr, self.returncode, self.stdout = err, code, ""


class Music(Social):
    def setUp(self):
        super().setUp()
        self.cards: list[dict] = []           # each Reel card sent: its text, buttons and file
        self.mid = 800
        self.tracks, self.found = list(TRENDING), list(FOUND)
        self.audio_down = False
        self.refuse_song = None
        self.status_error = False
        self.video = self.home / "out" / "r.mp4"
        self.video.parent.mkdir(parents=True, exist_ok=True)
        self.video.write_bytes(b"\x00" * 20000)
        exe = self.home / "ffmpeg"
        exe.write_text("pretend")
        self.s.data["instagram"]["reels"]["ffmpeg"] = str(exe)
        self.runs: list[list] = []
        self.started: list[list] = []
        self.ai_said: list = []
        self.ai_asked: list[str] = []
        patcher = mock.patch("vidur.publish.music.ai.ask_json", self.fake_ai)
        patcher.start()
        self.addCleanup(patcher.stop)

    # the pretend services
    def fake_ai(self, prompt, **kw):
        self.ai_asked.append(prompt)
        self.assertEqual((kw["role"], kw["max_out"]), ("meme_judge", 1500))
        said = self.ai_said.pop(0) if self.ai_said else {"pick": 1, "why": "Its calm love fits the smug joke."}
        if isinstance(said, Exception):
            raise said
        return said, None

    def telegram(self, call):
        if call["url"].rsplit("/", 1)[-1] == "sendVideo":
            self.mid += 1
            body = call["body"]
            self.cards.append({"text": field(body, "caption"), "keys": json.loads(field(body, "reply_markup") or "null"),
                               "file": re.search(rb'filename="([^"]+)"', body).group(1).decode(), "id": self.mid})
            self.tg.append(("sendVideo", {}))
            return net.Response(200, json.dumps({"ok": True, "result": {"message_id": self.mid}}).encode())
        return super().telegram(call)

    def instagram(self, call):
        path = urllib.parse.urlsplit(call["url"]).path.split("/", 2)[-1]
        form = {k: v[0] for k, v in urllib.parse.parse_qs((call["body"] or b"").decode()).items()}
        if path == "ig_audio":
            self.graph.append(("GET", path, call["query"]))
            if self.audio_down:
                return net.Response(500, b'{"error": {"message": "Service temporarily unavailable"}}')
            got = self.found if call["query"].get("search_query") else self.tracks
            return net.Response(200, json.dumps({"audio": got}).encode())
        if call["method"] == "POST" and path == "77/media" and self.refuse_song and "audio_configuration" in form:
            self.graph.append(("POST", path, form))
            return net.Response(400, json.dumps({"error": {"message": self.refuse_song, "code": 100}}).encode())
        if path == "C1" and self.status_error:
            self.graph.append(("GET", path, call["query"]))
            said = {"status_code": "ERROR", "status": "Error: the audio can't be used in your country"}
            return net.Response(200, json.dumps(said).encode())
        return super().instagram(call)

    def ffmpeg(self, args, **kw):
        """A pretend ffmpeg: a probe reads 7 seconds for a video, 5 minutes for a song; a mix writes its file."""
        self.runs.append(list(args))
        if "-filter_complex" in args:
            Path(args[-1]).write_bytes(b"\x00" * 20000)
            return Result()
        src = args[args.index("-i") + 1]
        return Result("  Duration: 00:00:07.00, start: 0.000000\n" if src.endswith(".mp4")
                      else "  Duration: 00:05:00.00, start: 0.000000\n")

    # helpers
    def offer(self, sound=True, video=None):
        return reels.offer(self.s, self.conn, self.home, "riyacooks", str(video or self.video), "Caption here #food",
                           "meme", sound, '"A setup" / "A turn"', made={"mood": "smug"}, now=SLOT)

    def song(self, rid=1):
        return reels.song_of(reels.get(self.conn, rid))

    def posts(self):
        return [g for g in self.graph if g[0] == "POST"]

    def publish(self, *a, **k):
        return instagram.publish_reel(*a, wait=lambda s: None, **k)

    def labels(self, card):
        return [[(b["text"], b["callback_data"]) for b in row] for row in card["keys"]["inline_keyboard"]]


class DefaultSong(Music):
    def test_every_reel_comes_with_a_trending_song_that_fits_and_four_buttons(self):
        self.assertEqual(self.offer(), 1)
        audio = [g for g in self.graph if g[1] == "ig_audio"]
        self.assertEqual(audio[0][2], {"audio_type": "music", "user_id": "77", "access_token": "SUAT-tok"},
                         "the trending list: no search words")
        self.assertIn("1. Kesariya by Arijit Singh, 3:00\n2. Naatu Naatu by Rahul Sipligunj, 3:30\n3. Tum Hi Ho by "
                      "Arijit Singh, 4:20", self.ai_asked[0])
        self.assertIn('What it is: "A setup" / "A turn"\nIts mood: smug', self.ai_asked[0])
        self.assertIn("Caption: Caption here #food", self.ai_asked[0])
        self.assertEqual(self.cards[0]["text"],
                         '🎬 Reel #1 for @riya.cooks: "A setup" / "A turn"\n'
                         "🎵 Song: Kesariya by Arijit Singh (trending on Instagram; it plays from its start). The video here "
                         "is silent: Instagram puts the song on when it posts. Hear it: "
                         "https://www.instagram.com/reels/audio/a1/\n"
                         "The clip's own sound stays under the song.\n"
                         "▶ Post now: I post it with this song. 🔁 Other song: I pick another. 🎵 My song: use yours. "
                         "🔇 No song: I post it with only its own sound. It goes out at 11:00 AM unless you tap ✖ "
                         "Skip.\n\nCaption:\nCaption here #food")
        self.assertEqual(self.labels(self.cards[0]), [[("▶ Post now", "vd:rp:1"), ("🔁 Other song", "vd:ro:1")],
                                                      [("🎵 My song", "vd:rs:1"), ("🔇 No song", "vd:rn:1")],
                                                      [("✖ Skip", "vd:rx:1")]])
        m = self.song()
        self.assertEqual({k: m[k] for k in ("source", "from", "audio_id", "title", "artist", "audio_volume",
                                            "video_volume")},
                         {"source": "instagram", "from": "trending", "audio_id": "a1", "title": "Kesariya",
                          "artist": "Arijit Singh", "audio_volume": 70, "video_volume": 60})
        r = reels.get(self.conn, 1)
        self.assertEqual((r["state"], r["message_id"], r["original"]), ("waiting", 801, str(self.video)))
        self.assertEqual(self.posts(), [], "nothing posted without his tap")

    def test_a_devotional_song_never_goes_under_a_reel(self):
        # 9 Dec 2026: Instagram's real trending list held a Krishna bhajan; his line: never mock a religion
        self.tracks = [{"audio_id": "d1", "title": "कान्हा तुझे कहाँ मैं ढूँढूँ", "display_artist": "Anju Kataria",
                        "duration_in_ms": 334356}, {"audio_id": "d2", "title": "Jai Shri Ram Bhajan",
                                                    "display_artist": "X", "duration_in_ms": 200000}] + TRENDING
        self.offer()
        self.assertNotIn("कान्हा", self.ai_asked[0])
        self.assertNotIn("Jai Shri Ram", self.ai_asked[0])
        self.assertTrue(music.devotional({"title": "Mere Sai Baba"}))
        self.assertFalse(music.devotional({"title": "Kesariya", "artist": "Shankar Mahadevan"}),
                         "a singer's name says nothing")

    def test_the_sound_card_guides_the_pick_by_the_reels_vibe(self):
        # 12 Dec 2026, his word: "see the same vibe, the same kind of meme, and from there you could take inspiration
        # of what sound to put, like whatever trending in India"
        systems = []

        def ask(prompt, **kw):
            systems.append(kw["system"])
            return {"vibe": "smug win", "pick": 2, "why": "A swagger beat for a smug win."}, None
        card = self.home / "cards" / music.SOUNDS_CARD
        card.parent.mkdir(parents=True, exist_ok=True)
        card.write_text("# Reel sounds\nHis words here.\n\n## Vibe to sound\n- smug win: a swagger beat\n")
        got = music.pick(self.s, self.conn, self.home, "riyacooks", {"what": "x", "mood": "smug"}, True, now=SLOT,
                         ask=ask)
        self.assertEqual(got["audio_id"], "a2")
        self.assertIn("HOW INDIAN MEME REELS CHOOSE THEIR SOUND", systems[0])
        self.assertIn("- smug win: a swagger beat", systems[0])
        self.assertNotIn("His words here", systems[0], "the card's title part stays out")
        self.assertIn('"vibe"', systems[0])
        card.unlink()
        self.assertEqual(music.guide(self.home), "", "no card, no guide: the pick works as before")
        self.assertEqual(music.guide(None), "")

    def test_a_silent_reel_gets_the_song_alone(self):
        self.offer(sound=False)
        self.assertEqual((self.song()["audio_volume"], self.song()["video_volume"]), (100, 1))
        self.assertIn("It has no sound of its own, so the song is all you hear.", self.cards[0]["text"])
        self.assertIn("🔇 No song: I post it silent.", self.cards[0]["text"])

    def test_the_trending_list_is_read_every_6_hours_and_a_song_is_not_used_twice_in_3_days(self):
        self.offer()
        self.offer()
        self.assertEqual(len([g for g in self.graph if g[1] == "ig_audio"]), 1, "kept for 6 hours")
        self.assertNotIn("Kesariya", self.ai_asked[1], "Reel #1 has it: never the same song twice in 3 days")
        self.assertEqual(self.song(2)["audio_id"], "a2")
        reels.offer(self.s, self.conn, self.home, "riyacooks", str(self.video), "c", "meme", True, "x",
                    now=SLOT + 7 * 3600)
        self.assertEqual(len([g for g in self.graph if g[1] == "ig_audio"]), 2, "read again after 6 hours")
        self.assertEqual(music.used_lately(self.conn, "riyacooks", SLOT + 4 * 86400), set())

    def test_no_song_when_the_list_or_the_ai_fails_and_the_card_is_the_one_from_before(self):
        self.audio_down = True
        self.offer()
        self.ai_said = [{"pick": 9}]
        self.audio_down = False
        self.offer()
        self.ai_said = [RuntimeError("No AI model answered.")]
        self.offer()
        for rid, card in enumerate(self.cards, 1):
            self.assertIsNone(reels.get(self.conn, rid)["music"])
            self.assertIn("It has its own sound (the clip's), and goes out with it.", card["text"])
            self.assertNotIn("🎵 Song:", card["text"])
            self.assertEqual(self.labels(card), [[("▶ Post now", f"vd:rp:{rid}"), ("🎵 Add music", f"vd:rm:{rid}")],
                                                 [("✖ Skip", f"vd:rx:{rid}")]])

    def test_off_means_no_song_and_no_call(self):
        self.s.data["instagram"]["reels"]["music"] = {"on": False}
        self.offer()
        self.assertEqual([g for g in self.graph if g[1] == "ig_audio"], [])
        self.assertEqual(self.ai_asked, [])
        self.assertIn("🎵 Add music", json.dumps(self.cards[0]["keys"], ensure_ascii=False))

    def test_the_setting_is_checked(self):
        bad = S.check(S._merge(S.DEFAULTS, {"instagram": {"reels": {"music": {"on": "yes"}}}}))
        self.assertIn("instagram.reels.music.on must be true or false (a trending song on every Reel, or none).", bad)
        good = S.check(S._merge(S.DEFAULTS, {"instagram": {"reels": {"music": {"on": False}}}}))
        self.assertFalse([p for p in good if "reels" in p])


class Taps(Music):
    def test_approve_posts_the_reel_with_the_song_attached_by_instagram(self):
        self.offer()
        got = buttons.tap(self.s, self.conn, self.home, "vd:rp:1", now=SLOT + 60)
        self.assertEqual(got.job, ("reel", 1))
        self.assertIn("Posting Reel #1 with Kesariya", got.toast)
        self.assertEqual(got.keys, [[("⏳ #1 posting…", "vd:wait:r1")]])
        r = reels.post(self.s, self.conn, self.home, 1, put=self.put, publish=self.publish, now=SLOT + 90)
        self.assertEqual(r["state"], "posted")
        sent = self.posts()[0][2]
        self.assertEqual(json.loads(sent["audio_configuration"]),
                         {"audio_id": "a1", "audio_volume": 70, "video_volume": 60})
        self.assertEqual((sent["media_type"], sent["share_to_feed"]), ("REELS", "true"))
        self.assertTrue(sent["video_url"].endswith("/r.mp4"))
        self.assertTrue(self.song()["posted_song"])
        self.assertFalse(self.video.exists(), "posted: the files go")

    def test_no_song_posts_it_with_only_its_own_sound(self):
        self.offer()
        got = buttons.tap(self.s, self.conn, self.home, "vd:rn:1", now=SLOT + 60)
        self.assertEqual(got.job, ("reelbare", 1))
        reels.post(self.s, self.conn, self.home, 1, put=self.put, publish=self.publish, now=SLOT + 90, song=False)
        self.assertNotIn("audio_configuration", self.posts()[0][2])
        self.assertFalse(self.song()["posted_song"])
        self.assertEqual(music.used_lately(self.conn, "riyacooks", SLOT + 100), set(), "the song wasn't used")

    def test_instagram_refusing_the_song_never_posts_it_silent(self):
        self.offer()
        buttons.tap(self.s, self.conn, self.home, "vd:rp:1", now=SLOT + 60)
        self.refuse_song = "The audio is not available for this media"
        with self.assertRaises(instagram.SongRefused) as e:
            reels.post(self.s, self.conn, self.home, 1, put=self.put, publish=self.publish, now=SLOT + 90)
        self.assertEqual(str(e.exception), "The audio is not available for this media (HTTP 400)")
        self.assertEqual(reels.get(self.conn, 1)["state"], "waiting", "back to waiting: only his tap posts")
        self.assertEqual([g[1] for g in self.posts()], ["77/media"], "no second try without the song")
        self.assertTrue(self.video.exists())

    def test_a_video_instagram_cant_make_with_the_song_is_refused_too(self):
        self.offer()
        self.status_error = True
        with self.assertRaises(instagram.SongRefused) as e:
            reels.post(self.s, self.conn, self.home, 1, put=self.put, publish=self.publish, now=SLOT + 90)
        self.assertIn("the audio can't be used in your country", str(e.exception))
        self.assertNotIn("77/media_publish", [g[1] for g in self.posts()])

    def test_he_hears_the_refusal_in_plain_words_with_his_two_ways_out(self):
        self.offer()
        refused = instagram.SongRefused("The audio is not available for this media (HTTP 400)")
        with mock.patch.object(reels, "post", side_effect=refused):
            got = buttons.finish(self.s, self.conn, self.home, ("reel", 1))
        self.assertEqual(got.send[0].text, "Reel #1 was not posted. Instagram refused the song: The audio is not "
                                           "available for this media (HTTP 400). Tap 🔇 No song to post without it, "
                                           "or 🎵 My song.")
        self.assertEqual(got.keys, reels.keys(1, True), "the four buttons come back")
        with mock.patch.object(reels, "post", side_effect=instagram.InstagramError("Instagram said HTTP 500: busy")):
            got = buttons.finish(self.s, self.conn, self.home, ("reel", 1))
        self.assertEqual(got.send[0].text, "Reel #1 was not posted: Instagram said HTTP 500: busy Tap again to retry. "
                                           "Or tap 🔇 No song to post it without the song.")

    def test_other_song_picks_the_next_best_and_sends_the_card_again(self):
        self.offer()
        got = buttons.tap(self.s, self.conn, self.home, "vd:ro:1", now=SLOT + 60)
        self.assertEqual((got.job, got.keys), (("reelsong", 1), [[("⏳ Finding another song…", "vd:wait:r1")]]))
        done = buttons.finish(self.s, self.conn, self.home, ("reelsong", 1))
        self.assertEqual(done.keys, [[(reels.REPLACED, buttons.OK)]], "the old card's buttons are retired")
        self.assertNotIn("Kesariya", self.ai_asked[1], "never the song he turned down")
        self.assertEqual((self.song()["audio_id"], self.song()["tried"]), ("a2", ["a1"]))
        self.assertIn("🎵 Song: Naatu Naatu by Rahul Sipligunj", self.cards[1]["text"])
        self.assertEqual(self.labels(self.cards[1])[1], [("🎵 My song", "vd:rs:1"), ("🔇 No song", "vd:rn:1")])
        self.assertEqual(reels.get(self.conn, 1)["message_id"], 802)
        buttons.finish(self.s, self.conn, self.home, ("reelsong", 1))
        self.assertEqual(self.song()["audio_id"], "a3")
        last = buttons.finish(self.s, self.conn, self.home, ("reelsong", 1))
        self.assertEqual(last.send[0].text, "I found no other trending song for Reel #1 right now. Tap 🎵 My song to "
                                            "give yours.")
        self.assertEqual(self.song()["audio_id"], "a3", "nothing else changed")
        self.assertEqual(self.posts(), [])

    def test_my_song_says_how_and_changes_nothing(self):
        self.offer()
        got = buttons.tap(self.s, self.conn, self.home, "vd:rs:1", now=SLOT + 60)
        self.assertIsNone(got.job)
        self.assertIsNone(got.keys)
        self.assertEqual(got.send[0].text, "🎵 Your own song for Reel #1: send me a YouTube link with the seconds, "
                                           "like: reel 1 song https://youtu.be/xxxx 0:45 to 1:00; or a song name; or "
                                           "send the song as a file. Or say 'steps' for posting by hand. It goes "
                                           "out 30 minutes after your song is in; ✖ Skip stops it.")
        self.assertEqual(reels.get(self.conn, 1)["state"], "waiting")

    def test_the_old_cards_buttons_still_work(self):
        self.offer()
        got = buttons.tap(self.s, self.conn, self.home, "vd:rm:1", now=SLOT + 60)
        self.assertIn("Save to gallery", got.send[0].text)
        self.assertEqual(reels.get(self.conn, 1)["state"], "manual")
        again = buttons.tap(self.s, self.conn, self.home, "vd:rn:1", now=SLOT + 70)
        self.assertTrue(again.alert, "decided: no song posts nothing now")
        self.assertEqual(again.keys, [[("🎵 Reel #1: yours to post", buttons.OK)]])

    def test_a_tap_replaces_both_rows_of_buttons(self):
        self.offer()
        edits = []
        self.net.on("editMessageReplyMarkup", lambda call: (edits.append(json.loads(call["body"])),
                                                            net.Response(200, b'{"ok": true, "result": true}'))[1])
        self.net.on("answerCallbackQuery", body={"ok": True, "result": True})
        rows = self.labels(self.cards[0])
        with mock.patch.object(reels, "post", side_effect=lambda *a, **k: {"link": "https://www.instagram.com/p/x/"}), \
                mock.patch("vidur.db.Conn.close", lambda conn: None):          # handle() closes what it opened
            buttons.handle(lambda: (self.home, self.s, self.conn), True, "111", 801, "q1", "vd:rp:1", rows,
                           now=SLOT + 60)
        self.assertEqual([e["reply_markup"]["inline_keyboard"] for e in edits],
                         [[[{"text": "⏳ #1 posting…", "callback_data": "vd:wait:r1"}]],
                          [[{"text": "✅ Reel #1 posted", "callback_data": "vd:ok"}]]])


class HisSong(Music):
    def change(self, song, start="", end="", reel="", said="", hermes=None):
        return music.change(self.s, self.conn, self.home, reel, song, start, end, said=said,
                            hermes=hermes or self.home / "hermes", now=SLOT + 120, starter=self.started.append)

    def asks(self):
        return [dict(a) for a in self.conn.execute("SELECT * FROM music_asks ORDER BY id")]

    def test_a_song_name_instagram_has_is_put_on_by_instagram(self):
        self.offer()
        line = self.change("Kesariya by Arijit Singh")
        search = [g for g in self.graph if g[1] == "ig_audio"][-1][2]
        self.assertEqual(search["search_query"], "Kesariya by Arijit Singh")
        self.assertEqual(line, "Reel #1 now has Kesariya (From Brahmastra) by Arijit Singh, Pritam (from Instagram's "
                               "music; it plays from its start). Its card is in your chat again, with its time.")
        m = self.song()
        self.assertEqual((m["source"], m["from"], m["audio_id"], m["tried"]), ("instagram", "search", "s9", ["a1"]))
        self.assertIn("🎵 Song: Kesariya (From Brahmastra) by Arijit Singh, Pritam (from Instagram's music; it plays "
                      "from its start). The video here is silent: Instagram puts the song on when it posts. Hear it: "
                      "https://www.instagram.com/reels/audio/s9/", self.cards[1]["text"])
        self.assertIn("vd:ok", json.dumps([b for m, b in self.tg if m == "editMessageReplyMarkup"]),
                      "the old card's buttons are retired")

    def test_a_song_name_with_seconds_mixes_instagrams_own_file(self):
        self.offer()
        line = self.change("Kesariya", "0:45", "1:00")
        self.assertEqual(line, "Found Kesariya (From Brahmastra) by Arijit Singh, Pritam in Instagram's music. Mixing "
                               "0:45 to 1:00 into Reel #1 now; the new card comes to your chat in a minute or two.")
        a = self.asks()[0]
        self.assertEqual((a["kind"], a["query"], a["start_s"], a["end_s"]), ("meta", FOUND[0]["download_url"], 45, 60))
        self.assertEqual(self.started[0][-5:], ["--home", str(self.home), "music", "done", "1"][-5:])
        self.assertEqual(self.started[0][2:4], ["vidur", "--home"])
        self.net.on("cdn.example/s9.m4a", body=b"\x00" * 30000)
        got = music.done(self.s, self.conn, self.home, 1, now=SLOT + 200, run=self.ffmpeg)
        self.assertIn("the song is in", got)
        mix = self.runs[-1]
        self.assertEqual(mix[mix.index("-ss") + 1:mix.index("-ss") + 4], ["45.00", "-t", "15.00"],
                         "the whole song came: his part is cut from it")
        self.assertIn("🎵 Song: Kesariya (From Brahmastra) by Arijit Singh, Pritam (from Instagram's music), 0:45 to "
                      "1:00, mixed into the video.", self.cards[-1]["text"])
        r = reels.get(self.conn, 1)
        self.assertTrue(r["path"].endswith("reel-1-song-1.mp4"))
        self.assertEqual(r["original"], str(self.video))
        reels.post(self.s, self.conn, self.home, 1, put=self.put, publish=self.publish, now=SLOT + 300)
        sent = self.posts()[0][2]
        self.assertNotIn("audio_configuration", sent, "the song is in the video itself")
        self.assertTrue(sent["video_url"].endswith("/reel-1-song-1.mp4"))

    def test_a_youtube_link_waits_for_his_laptop(self):
        self.offer()
        line = self.change("https://youtu.be/abcDEF12345 0:45 to 1:00")
        self.assertEqual(line, "Got it: that YouTube song (0:45 to 1:00) for Reel #1. Your laptop seems to be off (not "
                               "seen yet), and songs from YouTube are downloaded there (YouTube blocks the server). It "
                               "will be done when the laptop is on, or send me the song as a file now.")
        self.assertEqual(music.todo(self.conn, SLOT + 130), [
            {"id": 1, "reel": 1, "query": "https://youtu.be/abcDEF12345", "start": 45.0, "end": 60.0,
             "section": "45-60"}])
        self.assertIn("downloads it within 2 minutes", music.laptop_line(self.s, self.conn, SLOT + 400))
        self.assertIn("last seen 10:02 AM", music.laptop_line(self.s, self.conn, SLOT + 130 + 11 * 60))
        (self.home / "music" / "in").mkdir(parents=True)
        (self.home / "music" / "in" / "1.m4a").write_bytes(b"\x00" * 30000)
        got = music.done(self.s, self.conn, self.home, 1, now=SLOT + 500, run=self.ffmpeg)
        self.assertEqual(got, "Reel #1: the song is in (15 seconds); its new card is in his chat.")
        mix = self.runs[-1]
        self.assertEqual(mix[mix.index("-ss") + 1:mix.index("-ss") + 4], ["0.00", "-t", "15.00"],
                         "the laptop sent only his part")
        self.assertEqual(mix[mix.index("-stream_loop") + 1], "-1", "15 seconds of song: the 7-second video loops")
        self.assertIn("amix=inputs=2", " ".join(mix), "the clip's own sound stays under the song")
        self.assertIn("afade=t=out:st=14.00:d=1.0", " ".join(mix))
        self.assertIn("🎵 Song: your YouTube song, 0:45 to 1:00, mixed into the video: https://youtu.be/abcDEF12345",
                      self.cards[-1]["text"])
        self.assertEqual(self.labels(self.cards[-1]), [[("▶ Post now", "vd:rp:1"), ("🔁 Other song", "vd:ro:1")],
                                                       [("🎵 My song", "vd:rs:1"), ("🔇 No song", "vd:rn:1")],
                                                       [("✖ Skip", "vd:rx:1")]])
        self.assertEqual(self.asks()[0]["state"], "done")
        self.assertFalse((self.home / "music" / "in" / "1.m4a").exists())
        self.assertEqual(music.todo(self.conn, SLOT + 600), [])
        buttons.tap(self.s, self.conn, self.home, "vd:rn:1", now=SLOT + 700)
        reels.post(self.s, self.conn, self.home, 1, put=self.put, publish=self.publish, now=SLOT + 800, song=False)
        self.assertTrue(self.posts()[0][2]["video_url"].endswith("/r.mp4"), "no song: the Reel's own video")

    def test_a_name_instagram_doesnt_have_goes_to_youtube_search(self):
        self.offer()
        db.set_meta(self.conn, "music_laptop_seen", SLOT + 60)
        line = self.change("Some Unknown Tune", "1:10")
        self.assertEqual(line, "I didn't find \"Some Unknown Tune\" in Instagram's music, so I'll take it from YouTube "
                               "(from 1:10) for Reel #1. My helper on your laptop downloads it within 2 minutes; then "
                               "the new card comes to your chat.")
        todo = music.todo(self.conn, SLOT + 130)
        self.assertEqual((todo[0]["query"], todo[0]["section"]), ("ytsearch1:Some Unknown Tune", "70-130"))

    def test_a_file_he_sent_is_mixed_in_at_once(self):
        self.offer()
        hermes = self.home / "hermes"
        song = hermes / "cache" / "audio" / "audio_5f2a.mp3"
        song.parent.mkdir(parents=True)
        song.write_bytes(b"\x00" * 30000)
        said = (f"[The user sent an audio file attachment: 'Kesariya.mp3'. It is saved at: {song}. Its content is not "
                "inlined here. If the user's request involves what the audio contains, transcribe or process it.]\n\n"
                "use this song for the reel from 0:30")
        line = self.change("file", "0:30", said=said, hermes=hermes)
        self.assertEqual(line, "Mixing the song you sent into Reel #1 (from 0:30) now. The new card comes to your chat "
                               "in a minute or two.")
        self.assertTrue((self.home / "music" / "in" / "1.mp3").is_file(), "kept: Hermes clears its own cache")
        self.assertEqual(oct((self.home / "music" / "in").stat().st_mode)[-3:], "700")
        self.assertEqual(self.started[0][-2:], ["done", "1"])
        music.done(self.s, self.conn, self.home, 1, now=SLOT + 200, run=self.ffmpeg)
        mix = self.runs[-1]
        self.assertEqual(mix[mix.index("-ss") + 1:mix.index("-ss") + 4], ["30.00", "-t", "7.00"],
                         "no end: as long as the video")
        self.assertNotIn("-stream_loop", mix)
        self.assertIn("🎵 Song: the song you sent (Kesariya.mp3), 0:30 to 0:37, mixed into the video.",
                      self.cards[-1]["text"])
        self.assertEqual(self.song()["source"], "file")

    def test_none_and_steps(self):
        self.offer()
        line = self.change("none")
        self.assertEqual(line, "Reel #1 has no song now. Its card is in your chat again: it goes out with only "
                               "its own sound.")
        self.assertIn("🔇 No song: you chose its own sound only.\n▶ Post now: I post it with only its own sound. 🔁 "
                      "Other song: I pick a trending one.", self.cards[-1]["text"])
        self.assertIsNone(reels.attached(self.song()))
        line = self.change("steps")
        self.assertEqual(line, "The steps to post Reel #1 by hand are in your chat.")
        guide = [b["text"] for m, b in self.tg if m == "sendMessage"][-1]
        self.assertIn("🎵 Post Reel #1 with a song, by hand:", guide)
        self.assertEqual(reels.get(self.conn, 1)["state"], "manual")

    def test_what_cant_be_done_is_said_plainly(self):
        with self.assertRaises(music.MusicError) as e:
            self.change("Kesariya")
        self.assertEqual(str(e.exception), "No Reel is waiting in your chat right now. Each new one comes with a song.")
        self.offer()
        for song, start, end, said in (("https://open.spotify.com/track/x", "", "", "I can take a YouTube link"),
                                       ("Kesariya", "1:00", "0:45", "The end (0:45) must come after the start (1:00)."),
                                       ("Kesariya", "soon", "", "I couldn't read the time 'soon'"),
                                       ("file", "", "", "I couldn't find a song file from you in the last 30 minutes")):
            with self.assertRaises(music.MusicError) as e:
                self.change(song, start, end)
            self.assertIn(said, str(e.exception))
        with self.assertRaises(music.MusicError) as e:
            self.change("Kesariya", reel="9")
        self.assertEqual(str(e.exception), "There is no Reel #9.")

    def test_a_new_ask_replaces_the_old_and_a_decided_reel_drops_it(self):
        self.offer()
        self.change("https://youtu.be/abcDEF12345")
        self.change("https://youtu.be/zzzZZZ99999", "10", "20")
        self.assertEqual([a["state"] for a in self.asks()], ["replaced", "pending"])
        self.conn.execute("UPDATE reels SET state = 'posted' WHERE id = 1")
        self.assertEqual(music.todo(self.conn, SLOT + 300), [])
        self.assertEqual(self.asks()[1]["state"], "dropped")

    def test_the_laptop_failing_is_told_to_him(self):
        self.offer()
        self.change("https://youtu.be/abcDEF12345")
        self.assertEqual(music.failed(self.s, self.conn, 1, "ERROR: Video unavailable"), "Song request #1 marked failed.")
        told = [b["text"] for m, b in self.tg if m == "sendMessage"][-1]
        self.assertEqual(told, "Reel #1: the song from YouTube could not be downloaded (ERROR: Video unavailable). "
                               "Send me another link, a song name, or the song as a file.")
        self.assertEqual(music.done(self.s, self.conn, self.home, 1), "Song request #1 is already failed.")

    def test_a_song_that_never_came_or_wont_mix_is_told_to_him(self):
        self.offer()
        self.change("https://youtu.be/abcDEF12345")
        self.assertEqual(music.done(self.s, self.conn, self.home, 1, run=self.ffmpeg),
                         "Song request #1 failed: the song file never arrived.")
        self.change("https://youtu.be/abcDEF12345")
        (self.home / "music" / "in").mkdir(parents=True)
        (self.home / "music" / "in" / "2.m4a").write_bytes(b"\x00" * 30000)
        out = music.done(self.s, self.conn, self.home, 2, run=lambda *a, **k: Result("no Duration here", 1))
        self.assertIn("could not be mixed into the video", out)
        self.assertIn("Send me another YouTube link", [b["text"] for m, b in self.tg if m == "sendMessage"][-1])
        self.assertEqual(reels.get(self.conn, 1)["path"], str(self.video), "the Reel is as it was")

    def test_the_cli_commands(self):
        self.offer()
        self.change("https://youtu.be/abcDEF12345")
        said = []
        self.assertEqual(music.command(self.s, self.conn, self.home, ["todo"], said.append), 0)
        self.assertEqual(json.loads(said[0])[0]["query"], "https://youtu.be/abcDEF12345")
        self.assertIsNotNone(db.get_meta(self.conn, "music_laptop_seen"), "asking counts as the laptop being on")
        self.assertEqual(music.command(self.s, self.conn, self.home, ["failed", "1", "no", "network"], said.append), 0)
        self.assertEqual(said[-1], "Song request #1 marked failed.")
        self.assertEqual(music.command(self.s, self.conn, self.home, ["what"], said.append), 2)


class Pieces(Music):
    def test_reading_his_times_and_names(self):
        self.assertEqual([music.seconds(x) for x in ("45", "45s", "0:45", "1:02:03", "", "12.5 seconds")],
                         [45, 45, 45, 3723, None, 12.5])
        self.assertEqual(music.times("", "1:00"), (0, 60), "an end alone starts at the song's start")
        self.assertEqual(music.times("0:10", "5:00"), (10, 100), "90 seconds at most")
        self.assertEqual(music.split_times("Kesariya 0:45 to 1:00"), ("Kesariya", "0:45", "1:00"))
        self.assertEqual(music.split_times("Kesariya from 1:10"), ("Kesariya", "1:10", ""))
        self.assertEqual(music.split_times("7 rings"), ("7 rings", "", ""))
        tracks = [music._track(t, "search") for t in FOUND + TRENDING]
        self.assertEqual(music.match("kesariya arijit", tracks)["audio_id"], "s9")
        self.assertEqual(music.match("Naatu Naatu song", tracks)["audio_id"], "a2")
        self.assertIsNone(music.match("Tum Se Hi", tracks))
        self.assertEqual([music.clock(x) for x in (0, 45, 62, 3725)], ["0:00", "0:45", "1:02", "1:02:05"])

    def test_the_mix_command(self):
        cmd = reel.music_command("ffmpeg", "v.mp4", "s.m4a", "o.mp4", 45.0, 15.0, True, True)
        text = " ".join(cmd)
        self.assertEqual(cmd[cmd.index("-stream_loop") + 1], "-1")
        self.assertIn("-ss 45.00 -t 15.00 -i s.m4a", text)
        self.assertIn("[0:a]aformat=sample_rates=44100:channel_layouts=stereo,volume=0.6[c]", text)
        self.assertIn("scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920", text)
        self.assertIn("-c:v libx264", text)
        self.assertIn("-c:a aac", text)
        quiet = " ".join(reel.music_command("ffmpeg", "v.mp4", "s.m4a", "o.mp4", 0.0, 7.0, False, False))
        self.assertNotIn("[0:a]", quiet, "a silent Reel: the song alone")
        self.assertNotIn("-stream_loop", quiet)
        self.assertEqual(reel.song_part(7, 30, 45, None), (45, 0), "past the song's end: nothing left")
        self.assertEqual(reel.song_part(7, 300, 10, None), (10, 7), "no end: as long as the video")
        self.assertEqual(reel.song_part(7, 300, 0, 200), (0, 90), "90 seconds at most")

    def test_the_song_file_he_sent_is_found_only_in_hermes_caches(self):
        hermes = self.home / "hermes"
        audio = hermes / "cache" / "audio"
        audio.mkdir(parents=True)
        voice, song, old = audio / "audio_1.ogg", audio / "audio_2.mp3", audio / "audio_0.m4a"
        for f in (voice, song, old):
            f.write_bytes(b"x")
        now = time.time()
        os.utime(old, (now - 3600, now - 3600))
        os.utime(song, (now - 60, now - 60))
        outside = self.home / "secret.mp3"
        outside.write_bytes(b"x")
        self.assertEqual(music.sent_file(hermes, f"[User sent a file: {outside}]", now=now)[0], song.resolve(),
                         "a path outside Hermes' caches is never read: the newest song in them instead")
        self.assertEqual(music.sent_file(hermes, f'"use this"\n[User sent audio: {voice}]', now=now)[0],
                         song.resolve(), "a voice note is never the song")
        clip = hermes / "cache" / "videos" / "1_2_dance.mp4"
        clip.parent.mkdir(parents=True)
        clip.write_bytes(b"x")
        said = (f"[The user sent a video attachment: 'dance.mp4'. It is saved at: {clip}. Its content is not inlined "
                "here.]")
        self.assertEqual(music.sent_file(hermes, said, now=now), (clip.resolve(), "dance.mp4"))
        self.assertEqual(music.sent_file(hermes, "", now=now + 3600), None, "older than 30 minutes")


class LaptopScript(Music):
    def test_the_laptop_downloads_only_his_part_and_hands_it_over(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: subprocess.run(["rm", "-rf", str(tmp)]))
        bin_, log, server = tmp / "bin", tmp / "log", tmp / "server"
        bin_.mkdir()
        todo = json.dumps([{"id": 7, "reel": 3, "query": "https://youtu.be/abcDEF12345", "start": 45, "end": 60,
                            "section": "45-60"},
                           {"id": 8, "reel": 4, "query": "ytsearch1:fail me", "start": None, "end": None,
                            "section": "0-60"}])
        fakes = {
            "ssh": f'echo "ssh $*" >> "$FAKE_LOG"\ncase "$*" in *"music todo"*) echo \'{todo}\';; esac\n',
            "scp": 'echo "scp $*" >> "$FAKE_LOG"\ndest="${@: -1}"; mkdir -p "$FAKE_SERVER/$(dirname "${dest#*:}")"\n'
                   'cp "${@: -2:1}" "$FAKE_SERVER/${dest#*:}"\n',
            "yt-dlp": 'echo "yt-dlp $*" >> "$FAKE_LOG"\nwhile [ $# -gt 0 ]; do [ "$1" = "-o" ] && out="$2"; last="$1"; '
                      'shift; done\ncase "$last" in *fail*) echo "ERROR: Video unavailable" >&2; exit 1;; esac\n'
                      'printf "song" > "${out%.*}.m4a"\n'}
        for name, body in fakes.items():
            (bin_ / name).write_text("#!/bin/bash\n" + body)
            (bin_ / name).chmod(0o755)
        env = {**os.environ, "PATH": f"{bin_}:{os.environ['PATH']}", "VIDUR_HOST": "fakehost",
               "VIDUR_YTDLP": str(bin_ / "yt-dlp"), "FAKE_LOG": str(log), "FAKE_SERVER": str(server)}
        got = subprocess.run(["bash", str(ROOT / "scripts" / "music.sh"), "now"], env=env, cwd=str(tmp), capture_output=True,
                             text=True, timeout=60)
        self.assertEqual(got.returncode, 0, got.stderr)
        lines = log.read_text().splitlines()
        self.assertIn("ssh -n -o ConnectTimeout=15 -o BatchMode=yes fakehost cd ~/.hermes/plugins/vidur && "
                      "/usr/bin/python3 -m vidur music todo", lines)
        fetched = [x for x in lines if x.startswith("yt-dlp")]
        self.assertIn("-f bestaudio --download-sections *45-60 -x --audio-format m4a", fetched[0])
        self.assertTrue(fetched[0].endswith("-- https://youtu.be/abcDEF12345"))
        self.assertIn("--download-sections *0-60", fetched[1], "no part named: the first 60 seconds")
        self.assertTrue(fetched[1].endswith("-- ytsearch1:fail me"))
        self.assertTrue(any(x.startswith("scp") and x.endswith("fakehost:.hermes/vidur/music/in/7.m4a") for x in lines))
        self.assertEqual((server / ".hermes/vidur/music/in/7.m4a").read_text(), "song")
        self.assertTrue(any("chmod 700 .hermes/vidur/music .hermes/vidur/music/in" in x for x in lines))
        self.assertTrue(any(x.endswith("python3 -m vidur music done 7") for x in lines))
        self.assertTrue(any("python3 -m vidur music failed 8 'ERROR: Video unavailable" in x for x in lines))
        self.assertFalse(any("music done 8" in x for x in lines))


class ChatTool(Music):
    def test_the_chat_tool_works_only_on_his_turn_and_with_his_own_link(self):
        from .test_plugin import Ctx, load_plugin
        plugin = load_plugin()
        ctx = Ctx()
        plugin.register(ctx)
        toolset, handler, schema = ctx.tools["vidur_reel_music"]
        self.assertEqual((toolset, schema["parameters"]["required"]), ("vidur", ["song"]))
        self.assertIn("replace the music with", schema["description"])
        plugin._HEARD["text"] = ""
        self.assertEqual(json.loads(handler({"song": "Kesariya"}))["tell_owner"],
                         "This works only when he asks for it in his own message. Ask him.")
        plugin._HEARD["text"] = "change the song on the reel"
        got = json.loads(handler({"song": "https://youtu.be/abcDEF12345"}))
        self.assertEqual(got["reply"], plugin.SONG_LINK_REFUSED, "a link from anywhere but his message is refused")
        self.offer()
        plugin._HEARD["text"] = "reel 1 song https://youtu.be/abcDEF12345 0:45 to 1:00"
        with mock.patch.object(plugin, "_open", lambda: (self.home, self.s, self.conn)), \
                mock.patch("vidur.db.Conn.close", lambda conn: None):          # the tool closes what it opened
            got = json.loads(handler({"song": "https://youtu.be/abcDEF12345", "start": "0:45", "end": "1:00",
                                      "reel": "1"}))
        self.assertTrue(got["ok"])
        self.assertTrue(got["reply"].startswith("Got it: that YouTube song (0:45 to 1:00) for Reel #1."))
        self.assertIn("goes out at the time on its card, or on his ▶ Post now tap", got["tell_owner"])
        self.assertEqual(music.todo(self.conn, SLOT)[0]["section"], "45-60")
