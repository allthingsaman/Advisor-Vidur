"""Vidur's own posts (5 Dec 2026): Instagram posts with a preview card an hour before, the daily LinkedIn card, the
picture cards with Vidur's round mark, the picture repo, and what reached people. All against a pretend Instagram,
Telegram, GitHub, Tavily and AI: no internet, no keys."""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import subprocess
import tempfile
from unittest import mock
import urllib.parse
from pathlib import Path
from zoneinfo import ZoneInfo

from vidur import ai, db, net, settings as S, websearch
from vidur.publish import card, drafts, igpost, linkedin_day, media

from .helpers import NOW, Base, fake_groq, niche_settings, pool, rss

IST = ZoneInfo("Asia/Kolkata")
SLOT = int(dt.datetime(2027, 1, 10, 10, 0, tzinfo=IST).timestamp())
PLAN = SLOT - 3600 + 120                  # 9:02 AM: the preview time has come
JPEG = b"\xff\xd8\xff\xe0fake-jpeg"
STORY = "Delhi street food festival opens with 200 stalls"
WRITTEN = {"same_story": True, "headline": "Delhi street food festival opens",
           "line": "The festival has 200 stalls this year.",
           "caption": "Delhi's street food festival opened today with 200 stalls from across the country. "
                      "Food lovers can visit all weekend and try dishes from every corner of India.",
           "hashtags": ["#DelhiFood", "street food"], "second_source": "Food Times"}


def jpeg(width: int, height: int, colour="#3366AA") -> bytes:
    import io
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (width, height), colour).save(buf, "JPEG")
    return buf.getvalue()


def png(path: Path, colour="#AA3355") -> Path:
    from PIL import Image
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (300, 300), colour).save(path, "JPEG")
    return path


class Social(Base):
    def setUp(self):
        super().setUp()
        try:
            import PIL  # noqa: F401
        except ImportError:
            self.skipTest("no Pillow in this Python")
        self.home = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: subprocess.run(["rm", "-rf", str(self.home)]))
        (self.home / "keys.env").write_text("TELEGRAM_BOT_TOKEN=9:FAKEFAKEFAKEFAKE\nTELEGRAM_HOME_CHANNEL=111\n"
                                            "TAVILY_API_KEY=tvly-FAKE\n")
        os.environ["VIDUR_KEYS_FILE"] = str(self.home / "keys.env")
        self.addCleanup(lambda: os.environ.pop("VIDUR_KEYS_FILE", None))
        png(self.home / card.MARK_FILE)
        key = self.home / "deploy_key"
        key.write_text("pretend key")
        self.s = niche_settings()
        self.s.data["instagram"]["posts"] = {"preview_minutes": 60, "searches_per_day": 8, "accounts": {
            "riyacooks": {"times": ["10:00", "20:00"], "topic": "Street food and recipes from India.",
                          "searches": ["street food India"], "hashtags": ["#food", "#india", "#recipes"],
                          "colours": {"bg": "#06192A", "accent": "#1EA7FF"}}}}
        self.s.data["instagram"]["media"] = {"repo": "git@github.com:riya/vidur-media.git",
                                             "url": "https://raw.githubusercontent.com/riya/vidur-media/main",
                                             "key": str(key), "keep_days": 7}
        db.set_meta(self.conn, "instagram_accounts", {"riyacooks": {"user_id": "77", "username": "riya.cooks"}})
        self.passes.data["instagram:riyacooks"] = "SUAT-tok"
        db.save_items(self.conn, "news", "riyacooks", [
            {"key": "a", "title": STORY, "url": "https://news.example/a", "publisher": "Daily Food",
             "published_at": PLAN - 5 * 3600},
            {"key": "b", "title": "Rumour: a chef leaks the festival menu", "url": "https://news.example/b",
             "publisher": "Gossip", "published_at": PLAN - 3600},
            {"key": "c", "title": "Minister visits food stalls in Delhi", "url": "https://news.example/c",
             "publisher": "Politics Now", "published_at": PLAN - 3600},
            {"key": "d", "title": "Old story about biryani", "url": "https://news.example/d", "publisher": "X",
             "published_at": PLAN - 3 * 86400}], PLAN)
        self.conn.commit()
        self.net.on("news.google.com", body=rss([("Mumbai vada pav prices rise", "Mumbai Mirror", PLAN - 7200)]))
        self.net.on("api.tavily.com", body={"results": [
            {"title": "Delhi food fest opens", "url": "https://foodtimes.example/x",
             "content": "The Delhi street food festival opened with 200 stalls."}],
            "images": ["https://lookaside.instagram.com/seo/x.jpg"]})
        # the story's own page has a lead picture (1.2.0); the second source's page has none
        self.net.on("news.example/a", body='<html><head><meta content="https://img.example/fest.jpg" '
                                           'property="og:image"></head></html>')
        self.net.on("foodtimes.example", body="<html><head><title>Food fest</title></head></html>")
        self.photo = jpeg(1600, 900)
        self.net.on("img.example/fest.jpg", lambda call: net.Response(200, self.photo))
        self.written = dict(WRITTEN)
        self.picks = [{"pick": 1, "kind": "launch", "search": "Delhi street food festival 200 stalls"}]
        self.asked = fake_groq(self.net, self.ai)
        self.tg: list[tuple[str, dict]] = []
        self.photos: list[bytes] = []
        self.refuse_photo = None
        self.net.on("api.telegram.org", self.telegram)
        self.graph: list[tuple[str, str, dict]] = []
        self.refuse_post = None
        self.publish_500 = 0                 # media_publish answers HTTP 500 this many times (1.16.2)
        self.newest_posts: list[dict] = []   # what GET 77/media lists (the retry's "did it go up after all?")
        self.net.on("graph.facebook.com", self.instagram)
        self.put_calls = []
        self.check = media.setup_problem         # git ls-remote is not run in a test
        # where the faces are (1.9.0): the AI that sees pictures is pretend too; by default it finds none
        self.boxes = {"faces": [], "subject": None}
        self.write_system = ""
        from unittest import mock
        seen = mock.patch("vidur.publish.picture.subjects", lambda *a, **k: self.boxes)
        seen.start()
        self.addCleanup(seen.stop)
        # the critic's AI that sees pictures (1.9.2) is pretend too: by default it doesn't answer (code's checks only);
        # a test puts its answers in self.critic_said: {"sheet": {...}, "looks": [{"unclear": True}, ...]} ("looks": the
        # answers about each finished news card, 1.24.0; "review": a meme's picture checks)
        self.critic_said: dict = {}
        self.critic_asked: list[str] = []
        self.photos_asked: list[str] = []
        for name, stand_in in (("_see", self.critic_see), ("_opinions", self.critic_opinions)):
            looked = mock.patch(f"vidur.publish.critic.{name}", stand_in)
            looked.start()
            self.addCleanup(looked.stop)

    def critic_opinions(self, settings, pool, home, path, prompt):
        if prompt.startswith("This picture was found"):      # 1.24.0: one found photo, before anything is drawn on it
            self.photos_asked.append(path)
            return (self.critic_said.get("photos") or {}).get(len(self.photos_asked)) or []
        self.critic_asked.append(prompt)
        said = self.critic_said.get("looks") or []
        got = said.pop(0) if len(said) > 1 else (said[0] if said else None)
        return [] if got is None else got if isinstance(got, list) else [got]

    def critic_see(self, settings, pool, home, path, prompt, max_out=400, most=768, down=False):
        self.critic_asked.append(prompt)
        if "numbered pictures" in prompt:
            return self.critic_said.get("sheet")
        if "Two versions, A and B" in prompt:          # 1.10.0: which of two drawings (asked twice, swapped)
            said = self.critic_said.get("better") or []
            return said.pop(0) if said else None
        said = self.critic_said.get("review") or []
        return said.pop(0) if len(said) > 1 else (said[0] if said else None)

    # the pretend services
    def ai(self, system, prompt):
        if "You pick" in system:
            return self.picks.pop(0) if len(self.picks) > 1 else self.picks[0]
        if "You write one Instagram post" in system:
            self.write_system = system
            return self.written
        if "You write LinkedIn posts" in system:
            return {"material": 1, "post": "I shipped round logos today. " * 40 + "\n\n#ClipKaro",
                    "card_big": "Round logos", "card_small": "A plain line.", "project": "ClipKaro"}
        return {"unsupported": []}

    def telegram(self, call):
        method = call["url"].rsplit("/", 1)[-1]
        body = json.loads(call["body"]) if call["body"] and call["body"][:1] == b"{" else {}
        self.tg.append((method, body))
        if method == "sendPhoto" and self.refuse_photo:
            return net.Response(400, json.dumps({"ok": False, "description": self.refuse_photo}).encode())
        if method == "sendPhoto":
            self.photos.append(call["body"])
        result = {"message_id": 501} if method == "sendMessage" else {"message_id": 601} if method == "sendPhoto" \
            else True
        return net.Response(200, json.dumps({"ok": True, "result": result}).encode())

    def instagram(self, call):
        path = urllib.parse.urlsplit(call["url"]).path.split("/", 2)[-1]
        form = {k: v[0] for k, v in urllib.parse.parse_qs((call["body"] or b"").decode()).items()}
        self.graph.append((call["method"], path, form or call["query"]))
        if call["method"] == "POST" and path == "77/media":
            if self.refuse_post:
                return net.Response(403, json.dumps({"error": {"message": "no permission", "code": 10}}).encode())
            return net.Response(200, b'{"id": "C1"}')
        if path == "C1":
            return net.Response(200, b'{"status_code": "FINISHED"}')
        if path == "77/media_publish":
            if self.publish_500:
                self.publish_500 -= 1
                return net.Response(500, b'{"error": {"message": "An unknown error occurred", "code": 1}}')
            return net.Response(200, b'{"id": "M1"}')
        if call["method"] == "GET" and path == "77/media":
            return net.Response(200, json.dumps({"data": self.newest_posts}).encode())
        if path == "M1":
            return net.Response(200, b'{"permalink": "https://www.instagram.com/p/abc/"}')
        return net.Response(404, b'{"error": {"message": "unknown"}}')

    def put(self, settings, home, path, now):
        self.put_calls.append(path)
        return f"https://raw.githubusercontent.com/riya/vidur-media/main/2027-01-10/{Path(path).name}"

    def plan(self, now=PLAN):
        return igpost.run(self.s, self.conn, self.home, pool(self.conn), now=now, put=self.put, check=self.check)


class Slots(Social):
    def test_slots_come_due_an_hour_before_and_only_once(self):
        self.assertEqual(igpost.slots(self.s, self.s.get("instagram.posts.accounts.riyacooks"),
                                      dt.date(2027, 1, 10))[0], SLOT)
        self.assertEqual(igpost.due(self.s, self.conn, SLOT - 3601), [], "too early")
        self.assertEqual(igpost.due(self.s, self.conn, PLAN), [("riyacooks", SLOT)])
        self.assertEqual(igpost.due(self.s, self.conn, SLOT - 10 * 60), [], "too late to preview it properly")
        self.s.data["instagram"]["posts"]["accounts"]["riyacooks"]["on"] = False
        self.assertEqual(igpost.due(self.s, self.conn, PLAN), [], "an account switched off")

    def test_the_word_list_keeps_rumours_politics_religion_and_crime_out(self):
        for t in ("GTA 6 leak shows the map", "Minister cuts ribbon", "Temple run festival", "Actor arrested",
                  "Reportedly, a sequel"):
            self.assertTrue(igpost.no_go(t), t)
        for t in ("God of War Ragnarok gets a PC update", "Death Stranding 2 review", "Avengers advance booking"):
            self.assertEqual(igpost.no_go(t), "", t)

    def test_stories_are_of_the_last_day_without_the_no_go_ones_or_old_posts(self):
        got = [s["title"] for s in igpost.stories(self.s, self.conn, "riyacooks",
                                                  self.s.get("instagram.posts.accounts.riyacooks"), PLAN)]
        self.assertIn(STORY, got)
        self.assertIn("Mumbai vada pav prices rise", got, "the account's own search")
        self.assertFalse({"Rumour: a chef leaks the festival menu", "Minister visits food stalls in Delhi",
                          "Old story about biryani"} & set(got))
        self.conn.execute("INSERT INTO ig_posts (draft_id, account, slot_at, story) VALUES (9, 'other', ?, ?)",
                          (PLAN - 86400, "Delhi street food festival opens with 200 stalls today"))
        got = [s["title"] for s in igpost.stories(self.s, self.conn, "riyacooks",
                                                  self.s.get("instagram.posts.accounts.riyacooks"), PLAN)]
        self.assertNotIn(STORY, got, "never the same story twice, on any account")


class Making(Social):
    def test_a_post_is_made_previewed_and_timed_for_its_slot(self):
        self.assertEqual(self.plan(), [], "the card went with its buttons: nothing to print")
        d = drafts.get(self.conn, 1)
        self.assertEqual((d["target"], d["account"], d["state"], d["scheduled_at"]),
                         ("instagram", "riyacooks", "scheduled", SLOT))
        self.assertTrue(d["text"].startswith("Delhi's street food festival opened today with 200 stalls"))
        self.assertIn("\n\nSource: Daily Food, Food Times\nPicture: news.example\n\n", d["text"], "the sources and the "
                      "picture credited (5 Dec 2026)")
        self.assertIn("#DelhiFood #streetfood #food #india #recipes", d["text"], "the story's tags, then the account's")
        self.assertTrue(d["text"].endswith("\n\n- Vidur (Riya's AI Advisor)"), "signed")
        self.assertEqual(d["card_ref"], "111:501", "where the preview card is, for later")
        from PIL import Image
        with Image.open(d["image"]) as img:
            self.assertEqual((img.size, img.format), ((1080, 1350), "JPEG"), "4:5 (1.10.0, his yes, 7 Dec 2026)")
        p = self.conn.execute("SELECT * FROM ig_posts WHERE draft_id = 1").fetchone()
        self.assertEqual((p["kind"], p["story"], p["slot_at"]), ("launch", STORY, SLOT))
        self.assertEqual((p["picture"], p["layout"]), ("news.example", "split"), "the story page's own picture, "
                         "edge to edge (one picture: the corner look without its second photo)")
        self.assertEqual(list((self.home / "out" / "instagram" / "photos").iterdir()), [], "only the post is kept")
        self.assertNotIn("instagram.com", " ".join(self.net.urls()), "no one else's post as a picture")
        self.assertTrue(p["image_url"].startswith("https://raw.githubusercontent.com/"))
        methods = [m for m, _ in self.tg]
        self.assertEqual(methods, ["sendPhoto", "sendMessage"], "the picture, then the text with its buttons")
        text = self.tg[1][1]["text"]
        self.assertIn("post #1 goes out at 10:00 AM unless you tap Skip", text)
        self.assertIn("The picture: news.example · look: split", text)
        self.assertEqual([b["callback_data"] for b in self.tg[1][1]["reply_markup"]["inline_keyboard"][0]],
                         ["vd:dp:1", "vd:ds:1"])
        self.assertEqual(self.tg[1][1]["reply_markup"]["inline_keyboard"][0][0]["text"], "📤 Post #1 now")
        self.assertEqual(self.plan(PLAN + 300), [], "the slot is done: nothing again")
        self.assertEqual(websearch.used_today(self.s, self.conn, PLAN, "websearch_day:igpost"), 1)
        self.assertEqual(websearch.used_today(self.s, self.conn, PLAN), 0, "the auto-DM's searches are apart")
        tavily = json.loads(next(c["body"] for c in self.net.calls if "tavily" in c["url"]))
        self.assertEqual((tavily["topic"], tavily["days"], tavily["include_images"]), ("news", 2, True))

    def test_the_news_writer_has_its_own_model_and_room_to_answer(self):
        # 26 Dec 2026: with "medium" thinking and 300 or 1,100 tokens the first model thought until its room was gone, and
        # the backup had written nearly every post; a blind review liked the backup's better, so it is the news writer now
        self.assertEqual(self.s.get("ai.news_writer"),
                         {"service": "groq", "model": "qwen/qwen3.8-27b", "spare": "writer"})
        self.assertEqual(len(self.plan()), 0)
        sent = [json.loads(c["body"]) for c in self.net.calls if "api.groq.com" in c["url"]]
        self.assertEqual([(b["model"], b["max_completion_tokens"], b.get("reasoning_effort")) for b in sent[:2]],
                         [("qwen/qwen3.8-27b", igpost.PICK_ROOM, None), ("qwen/qwen3.8-27b", igpost.WRITE_ROOM, None)])

    def test_the_news_writers_spare_thinks_little(self):
        # the news writer's calls as igpost.make asks them, with its model gone: the spare gets "low", never its "medium"
        def groq(call):
            b = json.loads(call["body"])
            return net.Response(404, b'{"error": {"message": "model not found"}}') if "qwen" in b["model"] else \
                net.Response(200, json.dumps({"choices": [{"message": {"content": '{"pick": 1}'}}]}).encode())
        self.net.on("api.groq.com", groq)
        ai.ask_json("STORIES:", settings=self.s, pool=pool(self.conn), role=igpost.ROLE, max_out=igpost.PICK_ROOM,
                    reasoning=igpost.THINK)
        last = json.loads(self.net.calls[-1]["body"])
        self.assertEqual((last["model"], last["reasoning_effort"], last["max_completion_tokens"]),
                         ("openai/gpt-oss-120b", "low", igpost.PICK_ROOM))

    def test_a_post_he_asked_for_waits_and_takes_a_story_about_it_when_the_ai_picks_none(self):
        found = igpost.stories(self.s, self.conn, "riyacooks", self.s.get("instagram.posts.accounts.riyacooks"), PLAN)
        self.picks = [{"pick": 0}]
        with mock.patch.object(igpost, "stories_on", return_value=found):
            did = igpost.make(self.s, self.conn, self.home, pool(self.conn), "riyacooks", SLOT, PLAN,
                              topic="Delhi street food festival", wait=True, put=self.put)
        d = drafts.get(self.conn, did)
        self.assertNotEqual(d["state"], "scheduled", "it waits for his Post tap")
        self.assertEqual(self.conn.execute("SELECT story FROM ig_posts WHERE draft_id = ?", (did,)).fetchone()[0],
                         STORY, "the AI said none, but the story is about what he asked for")
        with mock.patch.object(igpost, "stories_on", return_value=found), self.assertRaises(igpost.SkipSlot):
            igpost.make(self.s, self.conn, self.home, pool(self.conn), "riyacooks", SLOT, PLAN + 60,
                        topic="Cricket world cup final", wait=True, put=self.put)

    def test_no_second_source_tries_the_next_story_then_leaves_the_slot(self):
        self.written = {**WRITTEN, "same_story": False}
        self.picks = [{"pick": 1, "kind": "launch", "search": "x"}, {"pick": 1, "kind": "price", "search": "y"}]
        self.assertEqual(self.plan(), [])
        self.assertEqual(len([c for c in self.net.calls if "tavily" in c["url"]]), 2, "two stories tried")
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM drafts").fetchone()[0], 0)
        self.plan(PLAN + 300)
        out = self.plan(PLAN + 600)
        self.assertEqual(len(out), 1)
        self.assertIn("no Instagram post on @riya.cooks at 10:00 AM", out[0])
        self.assertEqual(self.plan(PLAN + 900), [], "told once")

    def test_numbers_the_sources_dont_have_are_caught(self):
        facts = "STORY: 200 stalls"
        self.assertEqual(igpost.check(WRITTEN, facts), [])
        self.assertIn("numbers not in the sources: 500",
                      igpost.check({**WRITTEN, "caption": WRITTEN["caption"] + " Over 500 chefs."}, facts))
        self.assertTrue(any("leaks" in x for x in igpost.check({**WRITTEN, "line": "The menu leaks."}, facts)))

    def test_without_the_picture_repo_it_waits_and_says_so_once_a_day(self):
        self.s.data["instagram"]["media"]["repo"] = ""
        out = self.plan()
        self.assertEqual(len(out), 1)
        self.assertIn("Instagram posts are waiting: the picture repo is not set", out[0])
        self.assertEqual(self.plan(PLAN + 300), [])
        self.assertEqual(self.asked, [], "no AI call while it can't post")


class Posting(Social):
    def made(self):
        self.plan()
        self.tg.clear()
        self.photos.clear()                  # the preview card's own picture
        return drafts.get(self.conn, 1)

    def test_with_no_tap_it_posts_at_its_time_and_the_card_says_posted(self):
        self.made()
        self.assertEqual(drafts.publish_due(self.s, self.conn, self.home, now=SLOT - 60), [], "not before its time")
        self.assertEqual(drafts.publish_due(self.s, self.conn, self.home, now=SLOT + 60), [],
                         "posted quietly: the preview card itself says so")
        d = drafts.get(self.conn, 1)
        self.assertEqual((d["state"], d["post_ref"]), ("posted", "https://www.instagram.com/p/abc/"))
        posted = [g for g in self.graph if g[0] == "POST"]
        self.assertEqual(posted[0][1], "77/media")
        self.assertEqual(posted[0][2]["image_url"],
                         self.conn.execute("SELECT image_url FROM ig_posts").fetchone()[0])
        self.assertEqual(posted[0][2]["caption"], d["text"], "exactly the caption he was shown")
        self.assertEqual(posted[1], ("POST", "77/media_publish", {"creation_id": "C1"}))
        self.assertEqual(self.tg[0][0], "editMessageReplyMarkup")
        self.assertEqual(self.tg[0][1]["reply_markup"]["inline_keyboard"][0][0],
                         {"text": "📤 #1 posted · open", "url": "https://www.instagram.com/p/abc/"})
        p = self.conn.execute("SELECT media_id, permalink FROM ig_posts").fetchone()
        self.assertEqual(tuple(p), ("M1", "https://www.instagram.com/p/abc/"))

    def test_skip_stops_it_and_post_now_posts_it_at_once(self):
        from vidur import buttons
        self.made()
        drafts.skip(self.conn, 1)
        self.assertEqual(drafts.publish_due(self.s, self.conn, self.home, now=SLOT + 60), [])
        self.assertEqual([g for g in self.graph if g[1] != "ig_audio"], [],
                         "a skipped post never reaches Instagram (reading the music list for its song is no post)")
        self.conn.execute("UPDATE drafts SET state = 'scheduled' WHERE id = 1")
        r = buttons.tap(self.s, self.conn, self.home, "vd:dp:1", PLAN + 600)
        self.assertEqual(r.job, ("post", 1), "one tap on Post now")
        done = buttons.finish(self.s, self.conn, self.home, r.job)
        self.assertIn("Posted draft #1. https://www.instagram.com/p/abc/", done.send[0].text)
        self.assertEqual(drafts.publish_due(self.s, self.conn, self.home, now=SLOT + 60), [], "never twice")

    def test_a_500_from_instagram_is_tried_again_10_and_25_minutes_later(self):
        """1.16.2, his yes of 14 Dec 2026: #113-#115 were lost to Instagram's HTTP 500 between 10:00 and 10:30."""
        self.made()
        self.publish_500 = 2
        self.assertEqual(drafts.publish_due(self.s, self.conn, self.home, now=SLOT + 60), [], "first 500: no message")
        d = drafts.get(self.conn, 1)
        self.assertEqual((d["state"], d["scheduled_at"]), ("scheduled", SLOT + 60 + 600), "10 minutes later")
        self.assertEqual(drafts.publish_due(self.s, self.conn, self.home, now=SLOT + 300), [], "not before")
        self.assertEqual(drafts.publish_due(self.s, self.conn, self.home, now=SLOT + 660), [], "second 500: quiet")
        self.assertEqual(drafts.get(self.conn, 1)["scheduled_at"], SLOT + 660 + 900, "then 15 minutes more")
        self.assertEqual(drafts.publish_due(self.s, self.conn, self.home, now=SLOT + 1560), [])
        d = drafts.get(self.conn, 1)
        self.assertEqual((d["state"], d["post_ref"]), ("posted", "https://www.instagram.com/p/abc/"))
        self.assertEqual(drafts.retries(self.conn), {}, "forgotten once posted")
        self.assertEqual([g[1] for g in self.graph if g[0] == "GET" and g[1] == "77/media"], ["77/media", "77/media"],
                         "each retry first looks whether the earlier try went up after all")

    def test_after_three_500s_he_hears_once(self):
        self.made()
        self.publish_500 = 3
        drafts.publish_due(self.s, self.conn, self.home, now=SLOT + 60)
        drafts.publish_due(self.s, self.conn, self.home, now=SLOT + 660)
        out = drafts.publish_due(self.s, self.conn, self.home, now=SLOT + 1560)
        self.assertEqual(len(out), 1)
        self.assertIn("HTTP 500", out[0])
        self.assertIn("(tried 3 times in 25 minutes)", out[0])
        self.assertEqual(drafts.get(self.conn, 1)["state"], "failed")
        self.assertEqual(drafts.publish_due(self.s, self.conn, self.home, now=SLOT + 3000), [], "not again")

    def test_a_retry_never_posts_twice_when_the_first_try_went_up(self):
        d = self.made()
        self.publish_500 = 1
        drafts.publish_due(self.s, self.conn, self.home, now=SLOT + 60)
        self.newest_posts = [{"id": "M9", "caption": drafts.get(self.conn, 1)["text"],
                              "permalink": "https://www.instagram.com/p/went-up/"}]
        drafts.publish_due(self.s, self.conn, self.home, now=SLOT + 660)
        d = drafts.get(self.conn, 1)
        self.assertEqual((d["state"], d["post_ref"]), ("posted", "https://www.instagram.com/p/went-up/"))
        self.assertEqual(len([g for g in self.graph if g[1] == "77/media_publish"]), 1, "published once only")

    def test_a_refusal_on_our_side_is_not_tried_again(self):
        self.made()
        self.refuse_post = True
        out = drafts.publish_due(self.s, self.conn, self.home, now=SLOT + 60)
        self.assertEqual(len(out), 1, "a permission problem: told at once")
        self.assertEqual(drafts.get(self.conn, 1)["state"], "failed")
        self.assertFalse(drafts.passing("Instagram said HTTP 403: no permission"))
        self.assertTrue(drafts.passing("Instagram said HTTP 500: An unknown error occurred"))
        self.assertTrue(drafts.passing("TimeoutError: The read operation timed out"))

    def on_the_channel(self):
        self.s.data["publish"] = {"telegram_channel": "@riyafood", "telegram_channel_name": "Riya Food"}
        self.s.data["instagram"]["posts"]["accounts"]["riyacooks"]["channel"] = True

    def test_the_same_post_goes_to_his_telegram_channel_with_no_tap(self):
        self.on_the_channel()
        d = self.made()
        self.assertEqual(drafts.publish_due(self.s, self.conn, self.home, now=SLOT + 60), [])
        self.assertEqual(len(self.photos), 1, "his word, 5 Dec 2026: the same post on the channel, no approval")
        body = self.photos[0]
        self.assertIn(b'name="chat_id"\r\n\r\n@riyafood', body)
        self.assertIn(b'name="caption"\r\n\r\n' + d["text"].encode(), body, "the same caption")
        self.assertIn(Path(d["image"]).read_bytes()[:64], body, "the same picture")
        self.assertEqual(self.conn.execute("SELECT channel_ref FROM ig_posts").fetchone()[0], "https://t.me/riyafood/601")
        row = next(b for m, b in self.tg if m == "editMessageReplyMarkup")["reply_markup"]["inline_keyboard"][0]
        self.assertEqual(row[1], {"text": "✈ Channel · open", "url": "https://t.me/riyafood/601"})
        self.assertEqual(drafts.get(self.conn, 1)["post_ref"], "https://www.instagram.com/p/abc/", "the post's own link")

    def test_an_account_without_channel_true_stays_off_the_channel(self):
        self.s.data["publish"] = {"telegram_channel": "@riyafood"}
        self.made()
        drafts.publish_due(self.s, self.conn, self.home, now=SLOT + 60)
        self.assertEqual((self.photos, drafts.get(self.conn, 1)["state"]), ([], "posted"))
        self.assertIsNone(self.conn.execute("SELECT channel_ref FROM ig_posts").fetchone()[0])

    def test_a_refused_channel_post_is_said_once_and_instagram_keeps_its_post(self):
        self.on_the_channel()
        self.made()
        self.refuse_photo = "Bad Request: chat not found"
        out = drafts.publish_due(self.s, self.conn, self.home, now=SLOT + 60)
        self.assertEqual(out, ["Post #1 went out on Instagram, but not on your Telegram channel: Telegram refused the "
                               "picture: Bad Request: chat not found"])
        self.assertEqual(drafts.get(self.conn, 1)["state"], "posted")
        self.assertEqual(drafts.publish_due(self.s, self.conn, self.home, now=SLOT + 400), [], "said once")
        self.assertEqual(igpost.to_channel(self.s, self.conn, self.home, drafts.get(self.conn, 1)), "",
                         "never sent twice")

    def test_post_now_says_where_it_went(self):
        from vidur import buttons
        self.on_the_channel()
        self.made()
        done = buttons.finish(self.s, self.conn, self.home, ("post", 1))
        self.assertIn("Posted draft #1. https://www.instagram.com/p/abc/ (and on your Telegram channel: "
                      "https://t.me/riyafood/601)", done.send[0].text)

    def test_a_caption_too_long_for_a_photo_follows_as_a_message(self):
        from vidur.publish import telegram
        pic = self.home / "p.jpg"
        pic.write_bytes(jpeg(1080, 1080))
        got = telegram.send_photo("9:FAKEFAKEFAKEFAKE", "@riyafood", str(pic), "x" * 1100)
        self.assertEqual(got, {"message_id": 601})
        self.assertNotIn(b'name="caption"', self.photos[0])
        self.assertEqual([m for m, _ in self.tg], ["sendPhoto", "sendMessage"])
        self.assertEqual(self.tg[1][1]["text"], "x" * 1100)

    def test_a_refused_post_fails_once_and_says_what_to_fix(self):
        self.made()
        self.refuse_post = True
        out = drafts.publish_due(self.s, self.conn, self.home, now=SLOT + 60)
        self.assertEqual(len(out), 1)
        self.assertIn("instagram_content_publish", out[0])
        self.assertEqual(drafts.get(self.conn, 1)["state"], "failed")
        self.assertEqual(drafts.publish_due(self.s, self.conn, self.home, now=SLOT + 400), [], "not tried again")


class Reach(Social):
    def test_the_best_kinds_and_times_come_from_reach(self):
        for n, (kind, hour, reach) in enumerate([("launch", 10, 900), ("launch", 20, 1100), ("price", 10, 200),
                                                 ("price", 20, 300)], 1):
            at = int(dt.datetime(2027, 1, 8, hour, 0, tzinfo=IST).timestamp())
            self.conn.execute("INSERT INTO ig_posts (draft_id, account, slot_at, kind, story, media_id, posted_at) "
                              "VALUES (?, 'riyacooks', ?, ?, 's', ?, ?)", (n, at, kind, f"M{n}", at))
            self.conn.execute("INSERT INTO ig_media (id, account, reach) VALUES (?, 'riyacooks', ?)", (f"M{n}", reach))
        got = igpost.learned(self.conn, "riyacooks", NOW, tz=IST)
        self.assertEqual(got["kinds"][0], ("launch", 1000, 2))
        self.assertEqual(got["times"][0], ("20:00", 700, 2))
        self.assertIn("launch (1,000 people on average, 2 posts)", igpost.hint(self.conn, "riyacooks", NOW))
        line = igpost.review_lines(self.s, self.conn, NOW)[0]
        self.assertIn("@riya.cooks: 4 posts by Vidur this week", line)
        self.assertIn("Best kind of story (4 weeks): launch", line)
        self.assertIn("Best time: 20:00", line)


class Cards(Social):
    def test_both_cards_carry_the_round_mark_and_the_right_size(self):
        from PIL import Image
        out = card.draw("Big line here", "Small line.", "Riya · ClipKaro", str(self.home / "li.png"),
                        mark=str(self.home / card.MARK_FILE))
        with Image.open(out) as img:
            self.assertEqual(img.size, (1200, 1200))
            r, g, b = img.convert("RGB").getpixel((1200 - 79 - 66, 1200 - 79 - 66))
            self.assertEqual((r > 150, b < 120), (True, True), "the mark sits in the bottom-right corner")
        out = card.render(self.s, {"big": "x", "out": str(self.home / "ig.jpg"), "size": list(card.INSTAGRAM)})
        with Image.open(out) as img:
            self.assertEqual((img.size, img.format), ((1080, 1080), "JPEG"))

    def test_the_mark_is_the_bots_telegram_photo_fetched_once(self):
        (self.home / card.MARK_FILE).unlink()
        photo = (self.home / "p.jpg")
        png(photo)

        def tg(call):
            method = call["url"].rsplit("/", 1)[-1]
            if "/file/bot" in call["url"]:
                return net.Response(200, photo.read_bytes())
            result = {"getMe": {"id": 42}, "getUserProfilePhotos": {"photos": [[
                {"file_id": "small", "width": 160, "height": 160}, {"file_id": "big", "width": 640, "height": 640}]]},
                "getFile": {"file_path": "photos/f.jpg"}}[method]
            return net.Response(200, json.dumps({"ok": True, "result": result}).encode())
        self.net.on("api.telegram.org", tg)
        got = card.mark_of(self.s, self.home)
        self.assertEqual(got, str(self.home / card.MARK_FILE))
        self.assertIn('"file_id": "big"', next(c["body"].decode() for c in self.net.calls if "getFile" in c["url"]))
        n = len(self.net.calls)
        card.mark_of(self.s, self.home)
        self.assertEqual(len(self.net.calls), n, "kept, not fetched again")

    def test_no_photo_means_no_mark_and_one_try_a_day(self):
        (self.home / card.MARK_FILE).unlink()
        self.net.on("api.telegram.org", lambda call: net.Response(200, json.dumps({"ok": True, "result": (
            {"id": 42} if "getMe" in call["url"] else {"photos": []})}).encode()))
        self.assertIsNone(card.mark_of(self.s, self.home))
        n = len(self.net.calls)
        self.assertIsNone(card.mark_of(self.s, self.home))
        self.assertEqual(len(self.net.calls), n, "tried again only tomorrow")


class Repo(Social):
    """The picture repo, with real git: a folder on this disk stands in for GitHub."""
    DAY = 86400

    def setUp(self):
        super().setUp()
        self.hub = self.home / "github.git"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(self.hub)], check=True)
        self.sent: list[int] = []            # how many files, folders and commits each push sent
        self.trouble: list[Exception | str] = []    # what the next pushes run into

    def run_git(self, cmd, **kw):
        kw["env"] = {**kw["env"], "GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": f"url.{self.hub}.insteadOf",
                     "GIT_CONFIG_VALUE_0": "git@github.com:riya/vidur-media.git"}
        if "push" in cmd:
            if self.trouble:
                e = self.trouble.pop(0)
                if isinstance(e, Exception):
                    raise e
                return subprocess.CompletedProcess(cmd, 1, "", e)
            r = media._run(["--progress" if x == "-q" else x for x in cmd], **kw)
            self.sent += [int(n) for n in re.findall(r"Writing objects: 100% \((\d+)/\d+\), ", r.stderr)]
            return r
        return media._run(cmd, **kw)

    def on_github(self, *args) -> str:
        return subprocess.run(["git", "-C", str(self.hub), *args], capture_output=True, text=True).stdout.strip()

    def fetch(self, url, timeout=0):
        day, name = url.removeprefix("https://raw.githubusercontent.com/riya/vidur-media/").split("/")
        r = subprocess.run(["git", "-C", str(self.hub), "show", f"{day}:{name}"], capture_output=True)
        return net.Response(200 if r.returncode == 0 else 404, r.stdout)

    def pic(self, name: str, body: bytes = b"") -> str:
        p = self.home / "out" / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(JPEG + name.encode() + body)
        return str(p)

    def put(self, name: str, now: int = NOW, **kw) -> str:
        return media.put(self.s, self.home, self.pic(name), now, run=self.run_git, fetch=self.fetch,
                         wait=lambda s: None, **kw)

    def test_each_picture_travels_alone(self):
        """25-26 Dec 2026: every push sent the whole week again (213 parts, 94 MB), ran past its 2 minutes, and
        nothing went out for a day. A push sends the new picture, its folder's list and its commit: 3 parts."""
        url = self.put("a.jpg")
        self.assertEqual(url, "https://raw.githubusercontent.com/riya/vidur-media/2027-01-10/a.jpg")
        self.sent.clear()
        for n in range(6):
            self.put(f"b{n}.jpg")
        self.put("next-day.jpg", NOW + self.DAY)
        self.assertEqual(self.sent, [3] * 7, "never the pictures that are already there")
        self.assertEqual(len(self.on_github("ls-tree", "--name-only", "2027-01-10").split()), 7, "all still there")
        self.assertEqual(self.on_github("ls-tree", "--name-only", "2027-01-11"), "next-day.jpg")
        self.assertEqual(self.on_github("ls-tree", "--name-only", "main"), "README.md")

    def test_the_commits_are_in_his_name(self):
        self.put("a.jpg")
        who = ("log", "-1", "--format=%an <%ae>", "2027-01-10")
        self.assertEqual(self.on_github(*who), "riya <riya@users.noreply.github.com>",
                         "the repo owner's own name, never a made-up one (a stranger's account, until 1.9.0)")
        self.s.data["instagram"]["media"]["author"] = "riya <123+riya@users.noreply.github.com>"
        self.put("b.jpg")
        self.assertEqual(self.on_github(*who), "riya <123+riya@users.noreply.github.com>")

    def test_a_day_older_than_a_week_leaves(self):
        for n in range(9):
            self.put(f"d{n}.jpg", NOW + n * self.DAY)
        days = self.on_github("for-each-ref", "--format=%(refname:lstrip=2)", "refs/heads").split()
        self.assertEqual(days, [f"2027-01-{d}" for d in range(11, 19)] + ["main"], "10 Jan is gone, 7 days are kept")
        here = subprocess.run(["git", "-C", str(self.home / media.WORK), "cat-file", "--batch-all-objects",
                               "--batch-check=%(objecttype)"], capture_output=True, text=True).stdout.split()
        self.assertEqual(here.count("blob"), 9, "and its picture is off this disk too (8 pictures and the README)")

    def test_the_week_an_older_vidur_left_goes_once_it_is_over(self):
        work = self.home / media.WORK
        for day in ("2027-01-02", "2027-01-09"):
            (work / day).mkdir(parents=True)
            (work / day / "x.jpg").write_bytes(JPEG)
        for cmd in (["init", "-q", "-b", "main"], ["remote", "add", "origin", str(self.hub)], ["add", "-A"],
                    ["-c", "user.name=x", "-c", "user.email=x@x", "commit", "-q", "-m", "the week"],
                    ["push", "-q", "origin", "main"]):
            subprocess.run(["git", "-C", str(work), *cmd], check=True, capture_output=True)
        self.put("a.jpg")
        self.assertFalse((work / "2027-01-02").exists())
        self.assertIn("2027-01-09", self.on_github("ls-tree", "--name-only", "main"),
                      "a post made before the change still finds its picture")
        self.put("b.jpg", NOW + 6 * self.DAY)
        self.assertIn("2027-01-09", self.on_github("ls-tree", "--name-only", "main"), "still kept: 7 days old")
        self.put("c.jpg", NOW + 7 * self.DAY)
        self.assertEqual(self.on_github("ls-tree", "--name-only", "main"), "README.md")
        self.assertFalse((work / "2027-01-09").exists())

    def test_tidying_that_fails_never_stops_a_post(self):
        self.put("a.jpg")
        real = self.run_git
        self.run_git = lambda cmd, **kw: (subprocess.CompletedProcess(cmd, 1, "", "no") if "ls-remote" in cmd
                                          else real(cmd, **kw))
        self.assertTrue(self.put("b.jpg", NOW + 8 * self.DAY).endswith("/2027-01-18/b.jpg"))

    def test_a_push_that_takes_too_long_is_a_failure_he_can_retry(self):
        self.put("a.jpg")
        self.trouble = [subprocess.TimeoutExpired("git", 120)]
        self.assertTrue(self.put("b.jpg").endswith("/b.jpg"), "once: tried again at once")
        self.trouble = [subprocess.TimeoutExpired("git", 120)] * media.PUSH_TRIES
        with self.assertRaises(media.MediaError) as e:
            self.put("c.jpg")
        self.assertIn("git push timed out after 120 seconds", str(e.exception))
        self.assertTrue(drafts.passing(str(e.exception)), "a timed post is tried again 10 minutes later")
        self.put("d.jpg")
        self.assertEqual(len(self.on_github("ls-tree", "--name-only", "2027-01-10").split()), 4,
                         "and the picture that didn't get through goes with the next one")

    def test_a_command_that_takes_too_long_is_stopped_with_all_it_started(self):
        """git push runs ssh. Stopping git alone left the ssh sending, next to the next try (26 Dec 2026)."""
        import time as _time
        mark = self.home / "still-running"
        with self.assertRaises(subprocess.TimeoutExpired):
            media._run(["sh", "-c", f"(sleep 1; touch '{mark}') & wait"], timeout=0.2, text=True)
        _time.sleep(1.2)
        self.assertFalse(mark.exists())

    def test_two_uploads_at_once_take_turns(self):
        """16 Dec 2026: two ✅ taps on Reels seconds apart pushed at once; the second failed with "cannot lock ref",
        and Reels #9, #12, #16 and #17 never went out. Now one upload waits for the other, and a failed push is tried
        once more."""
        import threading
        import time as _time
        inside, most, lock = [0], [0], threading.Lock()
        real = self.run_git

        def run(cmd, **kw):
            if "push" not in cmd:
                return real(cmd, **kw)
            with lock:
                inside[0] += 1
                most[0] = max(most[0], inside[0])
            _time.sleep(0.2)
            try:
                return real(cmd, **kw)
            finally:
                with lock:
                    inside[0] -= 1
        self.run_git = run
        errors = []

        def one(name):
            try:
                self.put(name)
            except Exception as e:      # noqa: BLE001
                errors.append(e)
        jobs = [threading.Thread(target=one, args=(n,)) for n in ("a.jpg", "b.jpg")]
        for j in jobs:
            j.start()
        for j in jobs:
            j.join()
        self.assertEqual(errors, [])
        self.assertEqual(most[0], 1, "never two pushes at once")
        self.assertEqual(self.on_github("ls-tree", "--name-only", "2027-01-10").split(), ["a.jpg", "b.jpg"])
        self.trouble = ["! [remote rejected] (cannot lock ref)"]
        self.assertTrue(self.put("c.jpg").endswith("/c.jpg"), "a push that fails once is tried again")

    def test_a_reel_video_passes_the_address_check(self):
        video = self.home / "out" / "reel-allthings-1.mp4"
        video.parent.mkdir(parents=True, exist_ok=True)
        mp4 = b"\x00\x00\x00\x20ftypisom\x00\x00\x02\x00isomiso2avc1mp41" + b"\x00" * 200
        video.write_bytes(mp4)
        url = media.put(self.s, self.home, str(video), NOW, run=self.run_git,
                        fetch=lambda url, timeout: net.Response(200, mp4), wait=lambda s: None)
        self.assertTrue(url.endswith("/2027-01-10/reel-allthings-1.mp4"),
                        "an MP4 is online once its address gives it back (until 12 Dec 2026 only a JPEG passed)")
        with self.assertRaises(media.MediaError) as e:
            media.put(self.s, self.home, str(video), NOW, run=self.run_git,
                      fetch=lambda url, timeout: net.Response(200, b"404: Not Found"), wait=lambda s: None)
        self.assertIn("The video was pushed", str(e.exception), "a page that is not the file still fails")

    def test_the_repo_is_checked_without_changing_it(self):
        seen = []

        def run(cmd, **kw):
            seen.append(cmd)
            return subprocess.CompletedProcess(cmd, 128, "", "ERROR: Repository not found.\nfatal: no")
        got = media.can_push(self.s, run=run)
        self.assertEqual(seen[0][:2], ["git", "ls-remote"])
        self.assertIn("git could not reach the picture repo (ERROR: Repository not found.)", got)
        self.assertEqual(media.can_push(self.s, run=lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0, "", "")), "")

    def test_what_is_missing_is_said_plainly(self):
        self.assertEqual(media.setup_problem(self.s), "")
        self.s.data["instagram"]["media"]["key"] = str(self.home / "nope")
        self.assertIn("run scripts/media-key.sh", media.setup_problem(self.s))
        self.s.data["instagram"]["media"]["url"] = "http://x"
        self.assertIn("https://", media.setup_problem(self.s))
        for url in ("https://raw.githubusercontent.com/riya/vidur-media/main/",
                    "https://raw.githubusercontent.com/riya/vidur-media/refs/heads/main"):
            self.s.data["instagram"]["media"]["url"] = url
            self.assertIn("deploy key", media.setup_problem(self.s), "both of GitHub's ways to write it are fine")
        self.s.data["instagram"]["media"]["url"] = "https://riya.github.io/vidur-media"
        self.assertIn("raw address", media.setup_problem(self.s))


class LinkedInDay(Social):
    def setUp(self):
        super().setUp()
        self.s.data["linkedin"]["daily_time"] = "19:00"
        self.s.data["linkedin"]["card_python"] = str(self.home / "no-python")
        self.s.data["ai"]["checker"] = {"service": "groq", "model": "openai/gpt-oss-120b"}
        self.sent = []

    def at(self, hour, minute=0, day=10):
        return int(dt.datetime(2027, 1, day, hour, minute, tzinfo=IST).timestamp())

    def deliver(self, settings, c):
        self.sent.append(c)
        return ""

    def day(self, now):
        return linkedin_day.run(self.s, self.conn, pool(self.conn), self.home, now=now, deliver=self.deliver)

    def test_one_card_a_day_after_7_pm_from_new_work(self):
        (self.home / "worklog.md").write_text("## 2027-01-10 · ClipKaro\n- Fix a typo\n"
                                              "- v2.17: round logos for every brand\n")
        self.assertEqual(self.day(self.at(18, 55)), [], "never before 7 PM")
        self.assertEqual(self.day(self.at(19, 0)), [])
        self.assertEqual(len(self.sent), 1)
        c = self.sent[0]
        self.assertTrue(c.text.startswith("Your LinkedIn post for today (from today's work). One tap on Post sends it."))
        self.assertEqual(c.keys, [[("📤 Post #1", "vd:dp:1"), ("✖ Skip #1", "vd:ds:1")]])
        self.assertIn("Work log, ClipKaro (2027-01-10): v2.17: round logos for every brand; Fix a typo",
                      drafts.get(self.conn, 1)["source"], "a release line leads")
        self.assertEqual(self.day(self.at(19, 5)), [], "one a day")
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(drafts.get(self.conn, 1)["state"], "shown", "it waits for his tap")

    def test_no_new_work_means_he_is_asked_for_the_days_idea(self):
        (self.home / "worklog.md").write_text("## 2027-01-10 · ClipKaro\n- v2.17: round logos\n")
        db.set_meta(self.conn, "linkedin_day", {"day": "2027-01-09", "used": ["2027-01-10·ClipKaro"]})
        db.set_meta(self.conn, "watch_last:news", {"at": self.at(9), "text": (
            "Vidur · Tech news · Sun 10 Jan\n\n1. Python 3.15 is out\n   Hacker News · 800 points · 3 hours ago\n")})
        out = self.day(self.at(19, 0))
        self.assertEqual(out, [linkedin_day.ASK], "his word, 5 Dec 2026: ask me for the idea")
        self.assertIn("Send /linkedin <your idea", out[0])
        self.assertEqual((self.sent, self.conn.execute("SELECT COUNT(*) FROM drafts").fetchone()[0]), ([], 0),
                         "no draft of its own: not even a news one")
        self.assertEqual(self.day(self.at(20, 0)), [], "asked once a day")
        self.assertEqual(db.get_meta(self.conn, "linkedin_day")["used"], ["2027-01-10·ClipKaro"])

    def test_no_new_work_means_todays_tech_news_and_neither_means_a_line(self):
        self.s.data["linkedin"]["when_no_work"] = "news"
        (self.home / "worklog.md").write_text("## 2027-01-10 · ClipKaro\n- v2.17: round logos\n")
        db.set_meta(self.conn, "linkedin_day", {"day": "2027-01-09", "used": ["2027-01-10·ClipKaro"]})
        db.set_meta(self.conn, "watch_last:news", {"at": self.at(9), "text": (
            "Vidur · Tech news · Sun 10 Jan\n\n1. Python 3.15 is out\n   Hacker News · 800 points · 3 hours ago\n")})
        self.day(self.at(19, 0))
        self.assertIn("no new work today, so a take on today's tech news", self.sent[0].text)
        self.assertIn("Python 3.15 is out (Hacker News)", drafts.get(self.conn, 1)["source"])
        db.set_meta(self.conn, "watch_last:news", {})
        out = self.day(self.at(19, 0, day=11))
        self.assertEqual(out, ["Vidur · no LinkedIn draft today: no new work in the work log today, and no tech news "
                               "list today."])

    def test_with_his_tap_rule_off_the_post_goes_out_by_itself_unless_he_taps_skip(self):
        """1.16.0, his word, 9 Dec 2026: "the LinkedIn tab rule can't be changed from the chat, I don't like this rule"."""
        self.s.data["linkedin"]["needs_tap"] = False
        (self.home / "worklog.md").write_text("## 2027-01-10 · ClipKaro\n- v2.17: round logos for every brand\n")
        self.day(self.at(19, 0))
        c = self.sent[0]
        self.assertTrue(c.text.startswith("Your LinkedIn post for today (from today's work). It goes out by itself at "
                                          "8:00 PM (in 60 minutes) unless you tap Skip. Post now sends it at once."))
        self.assertEqual(c.keys, [[("📤 Post #1 now", "vd:dp:1"), ("✖ Skip #1", "vd:ds:1")]])
        d = drafts.get(self.conn, 1)
        self.assertEqual((d["state"], d["scheduled_at"]), ("scheduled", self.at(20, 0)))
        sent = []
        send = lambda text: sent.append(text) or {"id": "urn:li:share:9", "link": "https://lnkd/9"}   # noqa: E731
        self.assertEqual(drafts.publish_due(self.s, self.conn, None, now=self.at(19, 59), send=send), [])
        out = drafts.publish_due(self.s, self.conn, None, now=self.at(20, 1), send=send)
        self.assertIn("Posted draft #1. https://lnkd/9", out[0])
        self.assertEqual(len(sent), 1, "posted by Vidur's code at its time, once")

    def test_a_skip_tap_stops_it_and_the_wait_is_his_setting(self):
        self.s.data["linkedin"].update(needs_tap=False, auto_minutes=30)
        (self.home / "worklog.md").write_text("## 2027-01-10 · ClipKaro\n- v2.17: round logos for every brand\n")
        self.day(self.at(19, 0))
        self.assertIn("It goes out by itself at 7:30 PM (in 30 minutes) unless you tap Skip.", self.sent[0].text)
        drafts.skip(self.conn, 1)
        sent = []
        self.assertEqual(drafts.publish_due(self.s, self.conn, None, now=self.at(20), send=sent.append), [])
        self.assertEqual((sent, drafts.get(self.conn, 1)["state"]), ([], "skipped"))

    def test_a_post_with_a_gap_still_waits_for_his_tap(self):
        self.s.data["linkedin"]["needs_tap"] = False
        (self.home / "worklog.md").write_text("## 2027-01-10 · ClipKaro\n- v2.17: round logos for every brand\n")
        with mock.patch.object(linkedin_day.drafts, "gaps", return_value=["what was hard?"]):
            self.day(self.at(19, 0))
        self.assertIn("It has a gap for you to answer, so this one waits for your tap even though your LinkedIn tap "
                      "rule is off.", self.sent[0].text)
        self.assertEqual(drafts.get(self.conn, 1)["state"], "shown")

    def test_a_daily_time_before_7_pm_counts_as_7_pm(self):
        self.s.data["linkedin"]["daily_time"] = "17:30"
        self.assertEqual(linkedin_day.time_of(self.s), (19, 0))
        self.s.data["linkedin"]["daily_time"] = ""
        self.assertFalse(linkedin_day.due(self.s, self.conn, self.at(20)))


class Settings(Base):
    def test_the_posting_settings_are_checked(self):
        bad = S.check(S._merge(S.DEFAULTS, {"instagram": {"posts": {"accounts": {"x": {
            "times": ["25:00"], "colours": {"bg": "blue"}, "channel": "yes"}}}, "media": {"url": "http://a", "author": "vidur"}},
            "linkedin": {"daily_time": "7pm", "when_no_work": "skip"}, "publish": {"channel_from": ["nope"]}}))
        text = " ".join(bad)
        for part in ("instagram.posts.accounts.x.times", "instagram.posts.accounts.x.topic",
                     "instagram.posts.accounts.x.colours", "instagram.media.url", "instagram.media.author", "linkedin.daily_time",
                     "instagram.posts.accounts.x.channel", "linkedin.when_no_work", "publish.channel_from"):
            self.assertIn(part, text)
        self.assertEqual(S.check(S._merge(S.DEFAULTS, {})), [], "off by default")

    def test_linkedins_tap_rule_is_checked(self):
        self.assertTrue(S.DEFAULTS["linkedin"]["needs_tap"], "his tap stays the rule until he changes it")
        bad = " ".join(S.check(S._merge(S.DEFAULTS, {"linkedin": {"needs_tap": "no", "auto_minutes": 500}})))
        self.assertIn("linkedin.needs_tap", bad)
        self.assertIn("linkedin.auto_minutes", bad)
        self.assertEqual(S.check(S._merge(S.DEFAULTS, {"linkedin": {"needs_tap": False, "auto_minutes": 30}})), [])
