"""Vidur 1.12.0 (his word, 7 Dec 2026: "I want myself to be completely out from this. I am leaving the whole thing up to
you … You can post memes by yourself"): the trend radar, the template shelf, the calendar's greetings, the meme writer
and its critic, the meme card, the pictures made by AI. All against a pretend internet and AI: no keys."""
from __future__ import annotations

import base64
import datetime as dt
import json
from pathlib import Path
from unittest import mock

from vidur import db, net, settings as S
from vidur.publish import aiimage, design, drafts, igpost, memebank, memes, radar, shelf

from .helpers import pool as make_pool
from .test_social import IST, Social, jpeg

DAY = dt.date(2027, 1, 14)
SLOT = int(dt.datetime(2027, 1, 14, 13, 0, tzinfo=IST).timestamp())
RUN = SLOT - 28 * 60                       # 12:32: the meme's preview time has come
SEED = """templates:
  - id: baburao-utha-le
    source: Hera Pheri (2000)
    who: Baburao Ganpatrao Apte (Paresh Rawal)
    line: "Utha le re baba, utha le"
    short: Utha le re baba
    meaning: frustration with two annoying things
    emotions: [frustration]
    scene: Baburao looking up and praying
    search: Hera Pheri Baburao utha le re baba
    pages: both
  - id: majnu-control
    source: Welcome (2007)
    who: Majnu Bhai (Anil Kapoor)
    line: "Control Uday, control"
    short: Control Uday
    meaning: holding back excitement
    emotions: [joy, denial]
    scene: Majnu bhai calming Uday
    search: Welcome Majnu control Uday
    pages: films
stars:
  Salman Khan: ["Ek baar jo maine commitment kar di, uske baad toh main khud ki bhi nahi sunta"]
"""
CALENDAR = """- date: 2027-01-14
  name: Makar Sankranti
  kind: festival
  scope: all-india
  pages: both
  greet: true
  angle: kites and the street food of the day
  source: https://example.org
- date: 2027-01-20
  name: Some other day
  pages: both
  greet: true
"""
OPTIONS = {"options": [
    {"material": "N1", "setup": "Delhi food fest: 200 stalls. My wallet after stall 3:", "punch": "Utha le re baba",
     "highlight": ["baba"], "template": "baburao-utha-le", "picture": "template", "caption": "Which stall first?",
     "hashtags": ["#DelhiFood"]},
    {"material": "RELATABLE", "setup": "Me promising 1 plate only", "punch": "Control Uday, control",
     "template": "majnu-control", "picture": "template", "caption": "Be honest.", "hashtags": ["#food"]}]}


class Memes(Social):
    def setUp(self):
        super().setUp()
        self.s.data["instagram"]["memes"] = {"on": True, "preview_minutes": 30, "per_day": 2,
                                             "times": ["13:00", "22:00"], "accounts": {}, "hot": True,
                                             "pause_on_tragedy": True, "watch": [], "weekly": True}
        cards = self.home / "cards"
        cards.mkdir(parents=True, exist_ok=True)
        (cards / shelf.SEED).write_text(SEED)
        (cards / memes.CALENDAR).write_text(CALENDAR)
        shelf.sync(self.conn, self.home, RUN)
        still = self.home / "memes" / "templates" / "baburao-utha-le.jpg"
        still.parent.mkdir(parents=True, exist_ok=True)
        still.write_bytes(jpeg(1280, 720, "#886644"))
        still2 = still.with_name("majnu-control.jpg")
        still2.write_bytes(jpeg(1280, 720, "#446688"))
        self.conn.execute("UPDATE meme_templates SET image = ?, state = 'ready' WHERE id = 'baburao-utha-le'",
                          (str(still),))
        self.conn.execute("UPDATE meme_templates SET image = ?, state = 'ready' WHERE id = 'majnu-control'",
                          (str(still2),))
        db.save_items(self.conn, "news", "riyacooks", [
            {"key": "m1", "title": "Delhi street food festival opens with 200 stalls", "url": "https://news.example/a",
             "publisher": "Daily Food", "published_at": RUN - 3 * 3600}], RUN)
        db.set_meta(self.conn, "igpost_media_ok", DAY.isoformat())
        self.conn.commit()
        self.options = json.loads(json.dumps(OPTIONS))
        self.ranking = {"scores": {"1": 8, "2": 7}, "best": [1, 2], "broken": [], "why": "the wallet joke lands"}
        self.reading = {}                    # the two-second test: every meme got, unless a test says not
        self.moments = {"moments": []}
        self.meme_systems: list[str] = []
        self.meme_prompts: list[str] = []
        self.net.on("generativelanguage.googleapis.com", self.gemini)   # the second meme writer
        self.gemini_options = {"options": []}

    def gemini(self, call):
        body = json.loads(call["body"])
        system = "".join(p.get("text", "") for p in (body.get("systemInstruction") or {}).get("parts") or [])
        prompt = "".join(p.get("text", "") for c in body.get("contents") or [] for p in c.get("parts") or [])
        if "You make memes for" in system:
            self.meme_systems.append(system)
            self.meme_prompts.append(prompt)
            text = json.dumps(self.gemini_options)
        else:
            text = json.dumps(self.ai(system, prompt))
        return net.Response(200, json.dumps({"candidates": [{"content": {"parts": [{"text": text}]}}]}).encode())

    def ai(self, system, prompt):
        if "You make memes for" in system:
            self.meme_systems.append(system)
            self.meme_prompts.append(prompt)
            return self.options
        if "You are a random 20-year-old in India" in system:
            n = prompt.count("Words on top:")
            return {str(k): self.reading.get(k, {"got": True, "joke": "it is funny", "needs": "nothing", "send": 8})
                    for k in range(1, n + 1)}
        if "toughest meme editor" in system:
            self.judge_prompts = getattr(self, "judge_prompts", []) + [prompt]
            return self.ranking
        if "trend editor" in system:
            return self.moments
        if "keep an Indian meme page's knowledge" in system:
            return {"note": "Baccha hai tu mera is everywhere this week.", "templates": [
                {"id": "baccha-hai-tu-mera", "source": "Dhurandhar 2 (2026)", "line": "Baccha hai tu mera",
                 "short": "Baccha hai tu mera", "meaning": "a flex over a rival", "emotions": ["smug"],
                 "pages": "both"}]}
        return super().ai(system, prompt)

    def run_memes(self, now=RUN):
        return memes.run(self.s, self.conn, self.home, make_pool(self.conn), now=now, put=self.put)

    def made(self, did):
        return json.loads(self.conn.execute("SELECT made FROM ig_posts WHERE draft_id = ?", (did,)).fetchone()[0])

    # --- times ---------------------------------------------------------------------------------------------

    def test_meme_times_and_each_next_account_later(self):
        self.assertEqual(memes.times_of(self.s, "riyacooks"), ["13:00", "22:00"])
        self.s.data["instagram"]["posts"]["accounts"]["second"] = {"times": ["11:00"], "topic": "Gaming news."}
        self.assertEqual(memes.times_of(self.s, "second"), ["13:30", "22:30"], "30 minutes after the first account")
        self.assertEqual(memes.side({"topic": "Gaming news."}), "gaming")
        self.assertEqual(memes.side({"topic": "Street food."}), "films")
        self.assertEqual(memes.due(self.s, self.conn, RUN), [("riyacooks", SLOT)])
        self.assertEqual(memes.due(self.s, self.conn, SLOT - 45 * 60), [], "not before the preview time")
        self.s.data["instagram"]["memes"]["on"] = False
        self.assertEqual(memes.due(self.s, self.conn, RUN), [], "switched off")

    # --- one meme ------------------------------------------------------------------------------------------

    def test_a_meme_is_written_ranked_drawn_and_timed_with_no_tap(self):
        self.assertEqual(self.run_memes(), [])
        row = self.conn.execute("SELECT * FROM ig_posts WHERE kind = 'meme'").fetchone()
        self.assertIsNotNone(row)
        self.assertEqual((row["hook"], row["slot_at"]), ("meme", SLOT))
        self.assertTrue(row["layout"].startswith("meme-"))
        d = drafts.get(self.conn, row["draft_id"])
        self.assertEqual((d["state"], d["scheduled_at"]), ("scheduled", SLOT), "it posts at its time with no tap")
        self.assertIn("Template: Hera Pheri (2000)", d["text"])
        self.assertIn("Source: Daily Food", d["text"], "a meme on a news story names its source")
        self.assertTrue(d["text"].rstrip().endswith(S.signature(self.s)))
        from PIL import Image
        with Image.open(d["image"]) as img:
            self.assertEqual(img.size, (1080, 1350))
        made = self.made(row["draft_id"])
        self.assertEqual(made["meme"]["punch"], "Utha le re baba")
        self.assertEqual(made["material"]["kind"], "news")
        self.assertEqual(shelf.get(self.conn, "baburao-utha-le")["uses"], 1)
        self.assertIn("sendPhoto", [m for m, _ in self.tg], "the preview card, just to see it")
        self.assertIn("Makar Sankranti", self.meme_prompts[0], "today's festival is in the material")
        self.assertIn("Utha le re baba", self.meme_prompts[0], "the shelf's templates are offered")
        self.assertIn("Indians take a joke as a joke", self.meme_systems[0])
        self.assertEqual(drafts._hash(d["text"]), d["shown_hash"], "it counts as seen, so it can post")

    def test_an_option_with_a_made_up_number_falls_to_the_next(self):
        self.options["options"][0]["setup"] = "Delhi food fest: 999 stalls. My wallet:"
        self.run_memes()
        made = self.made(1)
        self.assertEqual(made["meme"]["punch"], "Control Uday, control")

    def test_broken_options_and_a_real_person_in_an_ai_picture_are_refused(self):
        o = {"setup": "x", "punch": "y", "picture": "ai", "ai_picture": "Salman Khan dancing on a kite"}
        self.assertIn("an AI picture of a real person", memes.problems(o, "", {"salman khan"}, set()))
        o = {"setup": "x", "punch": "y", "picture": "ai", "ai_picture": "a photorealistic portrait of an actor"}
        self.assertIn("an AI picture of a real person", memes.problems(o, "", set(), set()))
        o = {"setup": "x", "punch": "y", "picture": "ai", "ai_picture": "a cartoon cat flying a kite over Delhi"}
        self.assertEqual(memes.problems(o, "", {"salman khan"}, set()), [])
        o = {"setup": "5 minute aur, mummy. 3 AM:", "punch": "Bas ek game", "picture": "template",
             "template": "baburao-utha-le"}
        self.assertEqual(memes.problems(o, "", set(), {"baburao-utha-le"}), [], "small numbers are the joke's own")
        self.ranking = {"scores": {"1": 9, "2": 7}, "best": [1, 2], "broken": [1]}
        self.run_memes()
        self.assertEqual(self.made(1)["meme"]["punch"], "Control Uday, control", "the critic's broken one is out")

    def test_the_days_greeting_comes_once(self):
        self.options["options"][0]["material"] = "DAY"
        self.run_memes()
        self.assertEqual((db.get_meta(self.conn, "memes_greeted") or {}).get("riyacooks"), DAY.isoformat())
        self.assertIn("DAY (today, greet", self.meme_prompts[0])
        mat = memes.material(self.s, self.conn, self.home, "riyacooks", igpost.accounts_set(self.s)["riyacooks"],
                             RUN + 3600)
        self.assertEqual(mat["greet"], [], "greeted once a day per account")

    def test_a_tragedy_pauses_memes_on_that_subject_only(self):
        self.conn.execute("INSERT INTO moments (key, title, about, kind, pages, state, heat, sources, seen, first_seen, "
                          "last_seen) VALUES ('kite fest', 'Kite festival Jaipur', 'kites', 'moment', 'riyacooks', "
                          "'rising', 8, '[]', 1, ?, ?)", (RUN - 3600, RUN - 600))
        self.conn.execute("INSERT INTO moments (key, title, about, kind, pages, state, heat, sources, seen, first_seen, "
                          "last_seen) VALUES ('biryani', 'Biryani price war', 'prices', 'moment', 'both', 'rising', 6, "
                          "'[]', 1, ?, ?)", (RUN - 3600, RUN - 600))
        db.save_items(self.conn, "news", "riyacooks", [
            {"key": "t1", "title": "Stampede at kite festival in Jaipur leaves 3 dead", "url": "https://n.example/t",
             "publisher": "News", "published_at": RUN - 3600}], RUN)
        cfg = igpost.accounts_set(self.s)["riyacooks"]
        mat = memes.material(self.s, self.conn, self.home, "riyacooks", cfg, RUN)
        self.assertEqual([m["key"] for m in mat["moments"]], ["biryani"], "the kite festival's jokes wait a day")
        self.s.data["instagram"]["memes"]["pause_on_tragedy"] = False
        mat = memes.material(self.s, self.conn, self.home, "riyacooks", cfg, RUN)
        self.assertEqual(len(mat["moments"]), 2)

    def test_a_meme_never_blocks_a_news_post_on_the_same_story(self):
        self.run_memes()
        self.assertEqual(igpost._posted_words(self.conn, RUN + 60), [])

    def test_a_change_from_the_chat_makes_the_meme_again(self):
        self.run_memes()
        self.options["options"][0]["punch"] = "Utha le re baba, sab utha le"
        got = igpost.edit(self.s, self.conn, self.home, make_pool(self.conn), 1, "make the punchline longer",
                          now=RUN + 60, put=self.put)
        self.assertEqual(got["id"], 1)
        self.assertIn("HIS CHANGE FOR THIS MEME (do what he says): make the punchline longer", self.meme_systems[-1])
        d = drafts.get(self.conn, 1)
        self.assertEqual(self.made(1)["meme"]["punch"], "Utha le re baba, sab utha le")
        self.assertEqual(drafts._hash(d["text"]), d["shown_hash"])

    # --- the radar -----------------------------------------------------------------------------------------

    def test_the_radar_turns_signals_into_moments(self):
        radar.save(self.conn, "gtrends", "dhurandhar 2", "Dhurandhar 2", 200000, {"news": ["Box office day 4"]}, RUN)
        radar.save(self.conn, "news", "biryani prices", "Biryani prices rise across Delhi", 4, {}, RUN)
        radar.save(self.conn, "gtrends", "dhurandhar 2", "Dhurandhar 2", 500000, {}, RUN + 1800)
        row = self.conn.execute("SELECT heat, extra FROM trend_signals WHERE key = 'dhurandhar 2'").fetchone()
        self.assertEqual(row["heat"], 500000)
        self.assertEqual(json.loads(row["extra"])["runs"], 2, "seen again within a day: the same row, one more time")
        self.moments = {"moments": [
            {"key": "biryani price war", "title": "Biryani prices rise", "about": "Rs 50 more a plate", "kind": "news",
             "pages": "riyacooks", "state": "rising", "heat": 8, "signals": [1, 2]},
            {"key": "cricket", "title": "A cricket match", "pages": "none", "state": "peaking", "heat": 9}]}
        self.assertEqual(radar.sort(self.s, self.conn, make_pool(self.conn), RUN + 1900, force=True), 1,
                         "a moment that fits no page is left out")
        self.assertEqual(radar.sort(self.s, self.conn, make_pool(self.conn), RUN + 2000), 0, "once an hour")
        radar.sort(self.s, self.conn, make_pool(self.conn), RUN + 1900 + 3600)
        m = self.conn.execute("SELECT * FROM moments").fetchone()
        self.assertEqual((m["key"], m["seen"], m["pages"]), ("biryani price war", 2, "riyacooks"))
        self.assertEqual([x["key"] for x in radar.open_moments(self.conn, RUN + 6000, "riyacooks")], ["biryani price war"])
        radar.use(self.conn, "biryani price war", "riyacooks", RUN + 6000)
        self.assertEqual(radar.open_moments(self.conn, RUN + 6000, "riyacooks"), [], "used once per account")

    def test_a_hot_moment_brings_the_next_meme_forward(self):
        morning = int(dt.datetime(2027, 1, 14, 9, 30, tzinfo=IST).timestamp())
        self.conn.execute("INSERT INTO moments (key, title, kind, pages, state, heat, sources, seen, first_seen, "
                          "last_seen) VALUES ('trailer', 'A trailer drops', 'moment', 'riyacooks', 'rising', 9, '[]', 1, "
                          "?, ?)", (morning - 1800, morning))
        self.assertEqual(memes.due(self.s, self.conn, morning), [])
        moved = db.get_meta(self.conn, "memes_moved")
        self.assertEqual(list(moved), [f"riyacooks@{SLOT}"])
        new_at = moved[f"riyacooks@{SLOT}"]
        self.assertTrue(morning + 30 * 60 <= new_at <= morning + 45 * 60)
        self.assertEqual(memes.slots(self.s, self.conn, "riyacooks", DAY)[0], new_at)
        self.assertEqual(memes.due(self.s, self.conn, new_at - 25 * 60), [("riyacooks", new_at)])
        self.assertEqual(db.get_meta(self.conn, "memes_hot")[f"riyacooks@{new_at}"], "trailer")

    def test_a_hot_moment_never_lands_on_a_post_moved_by_hand(self):
        """7 Dec: post #27 had its 10 AM slot but was moved to 5:30 PM; a meme was moved onto that same minute."""
        morning = int(dt.datetime(2027, 1, 14, 9, 30, tzinfo=IST).timestamp())
        self.conn.execute("INSERT INTO moments (key, title, kind, pages, state, heat, sources, seen, first_seen, "
                          "last_seen) VALUES ('trailer', 'A trailer drops', 'moment', 'riyacooks', 'rising', 9, '[]', 1, "
                          "?, ?)", (morning - 1800, morning))
        early = int(dt.datetime(2027, 1, 14, 7, 0, tzinfo=IST).timestamp())
        self.conn.execute("INSERT INTO drafts (id, target, text, made_by, state, created_at, scheduled_at, account) "
                          "VALUES (900, 'instagram', 'x', 'vidur', 'scheduled', ?, ?, 'riyacooks')",
                          (early, morning + 40 * 60))
        self.conn.execute("INSERT INTO ig_posts (draft_id, account, slot_at, kind) VALUES (900, 'riyacooks', ?, 'box "
                          "office')", (early,))
        memes.due(self.s, self.conn, morning)
        self.assertFalse(db.get_meta(self.conn, "memes_moved"), "the meme stays at its own time")
        self.conn.execute("UPDATE drafts SET state = 'skipped' WHERE id = 900")
        memes.due(self.s, self.conn, morning)
        self.assertTrue(db.get_meta(self.conn, "memes_moved"), "a skipped post doesn't hold the time")

    def test_the_radar_never_holds_the_database_while_the_internet_answers(self):
        """8 Dec 9:01 AM: "YouTube replies: this run failed (database is locked)" while the radar fetched YouTube's
        charts with its first signals not yet kept."""
        held = []

        def api(pool, what, **kw):
            held.append(self.conn.in_transaction)
            return {"items": [{"id": f"v{len(held)}", "snippet": {"title": f"Video {len(held)}", "publishedAt":
                               "2027-01-14T00:00:00Z"}, "statistics": {"viewCount": "1000"}}]}
        self.conn.commit()
        self.assertEqual(radar.youtube_charts(self.s, self.conn, make_pool(self.conn), RUN, api=api), 5)
        self.assertEqual(held, [False] * 5, "every signal is kept before the next call goes out")
        self.assertFalse(self.conn.in_transaction)

    def test_a_watched_page_post_growing_fast_is_a_signal(self):
        now = int(dt.datetime(2027, 1, 14, 12, 0, tzinfo=dt.timezone.utc).timestamp())

        def at(hours):
            return dt.datetime.fromtimestamp(now - hours * 3600, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+0000")
        found = {"media": {"data": [
            {"caption": "old", "like_count": 100, "timestamp": at(50)},
            {"caption": "old", "like_count": 120, "timestamp": at(70)},
            {"caption": "old", "like_count": 80, "timestamp": at(90)},
            {"caption": "this trailer", "like_count": 80, "comments_count": 0, "timestamp": at(6),
             "permalink": "https://instagram.com/p/x"},
            {"caption": "slow one", "like_count": 10, "timestamp": at(12)}]}}
        fast = radar.fast_posts(found, now)
        self.assertEqual([p["caption"] for p in fast], ["this trailer"], "80% of the usual in 6 hours")
        self.assertGreaterEqual(fast[0]["speed"], radar.FAST)

    def test_the_sunday_note_and_new_templates(self):
        sunday = int(dt.datetime(2027, 1, 17, 10, 0, tzinfo=IST).timestamp())

        def search(settings, conn, q, cap, now, counter="", news_days=0):
            return [{"title": "Memes this week", "url": "https://m.example", "content": "Baccha hai tu mera"}], [], ""
        self.assertEqual(radar.weekly(self.s, self.conn, make_pool(self.conn), self.home, sunday, search=search), "")
        self.assertIn("Baccha hai tu mera", radar.week_note(self.home))
        self.assertIsNotNone(shelf.get(self.conn, "baccha-hai-tu-mera"), "a new line many use goes on the shelf")
        self.assertEqual(radar.weekly(self.s, self.conn, make_pool(self.conn), self.home, sunday + 3600,
                                      search=search), "", "once a week")
        self.assertEqual(radar.weekly(self.s, self.conn, make_pool(self.conn), self.home, sunday - 86400,
                                      search=search), "", "only on Sundays")

    # --- the shelf, the card, the AI pictures, the settings --------------------------------------------------

    def test_the_shelf_holds_the_seed_and_the_stars_lines(self):
        self.assertEqual({t["id"] for t in shelf.shortlist(self.conn, "films", 10, RUN)},
                         {"baburao-utha-le", "majnu-control"})
        self.assertEqual({t["id"] for t in shelf.shortlist(self.conn, "gaming", 10, RUN)}, {"baburao-utha-le"},
                         "a films-only template stays off the gaming page")
        self.assertEqual(len(shelf.star_lines(self.conn, "Salman Khan's new film crosses Rs 100 crore")), 1)
        self.assertEqual(shelf.star_lines(self.conn, "A new phone launches"), [])
        self.assertEqual(shelf.sync(self.conn, self.home, RUN), 0, "nothing new: the seed didn't change")
        self.conn.execute("UPDATE meme_templates SET state = 'no-still' WHERE id = 'majnu-control'")
        self.assertIn("[line only", shelf.line_of(shelf.get(self.conn, "majnu-control")))
        self.assertNotIn("[line only", shelf.line_of(shelf.get(self.conn, "baburao-utha-le")))
        self.assertEqual({t["id"] for t in shelf.shortlist(self.conn, "films", 10, RUN)}, {"baburao-utha-le"},
                         "a template with no still is not offered: its meme would fail")

    def test_a_template_still_is_found_once_and_kept(self):
        self.conn.execute("UPDATE meme_templates SET image = NULL, state = 'new' WHERE id = 'majnu-control'")
        pic = jpeg(1280, 720)
        said = [{"match": True, "words": True}, {"match": True, "words": False}]

        class Reply:
            def __init__(self, text):
                self.text = text

        def see(prompt, data, **kw):
            return Reply(json.dumps(said.pop(0)))
        search = lambda *a, **k: ([], ["https://img.example/1.jpg", "https://img.example/2.jpg"], "")
        got = shelf.still(self.s, self.conn, self.home, make_pool(self.conn), "majnu-control", RUN, search=search,
                          fetch=lambda url: (pic, (1280, 720)), see=see)
        self.assertTrue(got and Path(got).is_file(), "the first one had words on it: the second is kept")
        self.assertEqual(shelf.get(self.conn, "majnu-control")["state"], "ready")
        self.assertEqual(shelf.still(self.s, self.conn, self.home, None, "majnu-control", RUN), got, "kept")

    def test_a_right_scene_with_a_caption_band_is_trimmed_and_checked_again(self):
        self.conn.execute("UPDATE meme_templates SET image = NULL, state = 'new' WHERE id = 'majnu-control'")
        said = [{"match": True, "words": True, "where": "bottom"}, {"match": True, "words": False, "where": "none"}]
        sizes = []

        class Reply:
            def __init__(self, text):
                self.text = text

        def see(prompt, data, **kw):
            sizes.append(len(data))
            return Reply(json.dumps(said.pop(0)))
        search = lambda *a, **k: ([], ["https://img.example/1.jpg"], "")
        got = shelf.still(self.s, self.conn, self.home, make_pool(self.conn), "majnu-control", RUN, search=search,
                          fetch=lambda url: (jpeg(1280, 720), (1280, 720)), see=see)
        self.assertTrue(got and Path(got).is_file(), "the caption band cut off, the scene is kept")
        from PIL import Image
        with Image.open(got) as im:
            self.assertEqual(im.size, (1280, 720 - int(720 * shelf.TRIM)))
        self.assertEqual(len(sizes), 2, "the cut picture is checked again")

    def test_a_small_youtube_thumbnail_is_fetched_full_size_and_crawler_links_are_skipped(self):
        """7 Dec, first warm on the server: 15 of 19 templates found no still; every search picture was a 480 px YouTube
        thumbnail (too small) or an Instagram crawler link (never downloads)."""
        self.conn.execute("UPDATE meme_templates SET image = NULL, state = 'new' WHERE id = 'majnu-control'")
        tried = []

        def fetch(url):
            tried.append(url)
            return (jpeg(640, 480), (640, 480)) if url.endswith("/sddefault.jpg") else None

        class Reply:
            text = json.dumps({"match": True, "words": False})
        search = lambda *a, **k: ([], ["https://lookaside.instagram.com/seo/google_widget/crawler/?media_id=1",
                                       "https://i.ytimg.com/vi/abcdef123/hqdefault.jpg"], "")
        got = shelf.still(self.s, self.conn, self.home, make_pool(self.conn), "majnu-control", RUN, search=search,
                          fetch=fetch, see=lambda *a, **k: Reply())
        self.assertTrue(got)
        self.assertEqual(tried, ["https://i.ytimg.com/vi/abcdef123/maxresdefault.jpg",
                                 "https://i.ytimg.com/vi/abcdef123/sddefault.jpg"])

    def test_the_meme_card_moves_the_punchline_off_a_face(self):
        out = self.home / "m.jpg"
        photo = self.home / "p.jpg"
        photo.write_bytes(jpeg(1600, 900))
        design.meme({"look": "band", "setup": "A setup", "punch": "A punchline at the foot", "photo": str(photo),
                     "faces": [[0.3, 0.7, 0.7, 0.98]], "out": str(out)})
        measure = json.loads(out.with_suffix(".json").read_text())
        self.assertEqual(measure["look"], "meme-band")
        design.meme({"look": "top", "setup": "A setup", "punch": "A punchline", "photo": str(photo), "out": str(out)})
        self.assertEqual(json.loads(out.with_suffix(".json").read_text())["faces_covered"], 0)
        design.meme({"look": "panels", "setup": "PS5 vs GTA 6", "punch": "", "photo": str(photo),
                     "photo2": str(photo), "labels": ["PS5", "GTA 6"], "out": str(out)})
        self.assertEqual(json.loads(out.with_suffix(".json").read_text())["look"], "meme-panels")
        design.meme({"setup": "No picture today", "punch": "Bas yahi", "photo": None, "out": str(out)})
        self.assertTrue(out.is_file())

    def test_a_bottom_line_on_the_picture_stays_clear_of_the_round_mark(self):
        out, photo = self.home / "m.jpg", self.home / "p.jpg"
        photo.write_bytes(jpeg(1600, 900))
        design.meme({"look": "band", "setup": "Fan: 'Mithai le lo'", "punch": "Hardik: 'Gym ke liye diet hai bhai'",
                     "photo": str(photo), "out": str(out)})
        width = json.loads(out.with_suffix(".json").read_text())["punch_width"]
        self.assertGreater(width, 0)
        self.assertLessEqual(width, 1080 - 2 * (design.MM + design.MEME_MARK + 12),
                             "centred and narrower than the space between the two mark-wide margins")

    def test_ai_pictures_from_one_cloudflare_account(self):
        env = {"CLOUDFLARE_ACCOUNT_ID": "acc", "CLOUDFLARE_API_TOKEN": "tok-FAKE"}
        out = str(self.home / "ai.jpg")
        img = jpeg(1024, 1280)
        calls = []

        def call(method, url, headers, body, timeout=90):
            calls.append((url, headers.get("Content-Type", "")))
            return net.Response(200, json.dumps({"result": {"image": base64.b64encode(img).decode()}}).encode())
        self.assertEqual(aiimage.make(self.s, self.conn, "a cartoon cat", out, environ=env, now=RUN, call=call), out)
        self.assertTrue(calls[0][0].endswith("/accounts/acc/ai/run/@cf/black-forest-labs/flux-2-klein-4b"))
        self.assertTrue(calls[0][1].startswith("multipart/form-data; boundary="))

        def used_up(method, url, headers, body, timeout=90):
            return net.Response(429, json.dumps({"errors": [{"code": 3036, "message": "daily free allocation"}]}).encode())
        self.assertIsNone(aiimage.make(self.s, self.conn, "a cartoon cat", out, environ=env, now=RUN, call=used_up))
        self.assertGreater(db.get_meta(self.conn, aiimage.REST_META), RUN, "rests until the allowance resets")
        self.assertIsNone(aiimage.make(self.s, self.conn, "a cartoon cat", out, environ=env, now=RUN + 60, call=call))
        self.assertIsNone(aiimage.make(self.s, self.conn, "a cat", out, environ={}, now=RUN, call=call), "no account")

    def test_the_news_writer_cuts_long_results_to_fit_the_cap(self):
        """8 Dec: "no Instagram post … the AI could not write the post (This call is about 6702 tokens and the cap is
        6000)": Hindi search results count three bytes a letter."""
        from vidur import ai
        results = [{"title": f"खबर {i}", "url": f"https://news.example/{i}", "content": "रिलीज से पहले ही गर्दा उड़ा " * 200}
                   for i in range(5)]
        around = "x" * 16000                               # the system prompt and the story line
        text = igpost.fit_results(results, self.s, around, 1100)
        self.assertLessEqual(ai.est_tokens(around) + ai.est_tokens(text) + 1100, igpost.writer_cap(self.s))
        self.assertGreater(igpost.writer_cap(self.s), 6000, "his cards and rules alone are about 5,000 tokens")
        self.assertEqual(text.count("https://news.example/"), 5, "every result keeps its line, only shorter")
        self.assertEqual(igpost.fit_results(results[:1], self.s, "short", 1100).count("गर्दा"), 1200 // 28 + 1)

    def test_the_caption_names_its_source_once(self):
        got = memes._caption({"caption": "Bathroom break hata diya! (Source: Example.vn)\nKya bolte ho?"},
                             "Source: example.vn", {}, "- Vidur")
        self.assertEqual(got.count("Example.vn") + got.count("example.vn"), 1)
        self.assertTrue(got.startswith("Bathroom break hata diya!\nKya bolte ho?"))
        self.assertIn("The picture is half the joke", memes.WRITE_SYSTEM)

    def test_the_settings_check(self):
        self.assertEqual(S._check_ig_memes({"on": True, "times": ["13:00", "22:00"], "watch": ["@some.page"],
                                            "accounts": {"x": {"times": ["12:00"], "on": False}}}), [])
        self.assertEqual(len(S._check_ig_memes({"on": "yes", "per_day": 9, "times": ["25:00"],
                                                "watch": ["not a name!"], "accounts": {"x": {"times": "noon"}}})), 5)

    # --- 8 Dec 2026: memes anyone gets, from proven ideas, inside the page's niche ------------------------------

    def bank_row(self, key, niche, joke="When the trailer was better than the film", ratio=4.0, state="read"):
        memebank.save(self.conn, key, "instagram:@page", "@page", RUN - 3600, 9000, ratio, f"https://cdn.example/{key}.jpg",
                      "", RUN)
        self.conn.execute("UPDATE meme_bank SET state = ?, reading = ? WHERE key = ?", (state, json.dumps(
            {"meme": True, "niche": niche, "joke": joke, "words": "Trailer vs film", "picture": "a sad face",
             "format": "top", "needs": "nothing", "clear": 9, "off": False, "language": "english"}), key))

    def test_a_watched_pages_picture_meme_that_beats_its_usual_goes_to_the_bank(self):
        def at(hours):
            return dt.datetime.fromtimestamp(RUN - hours * 3600, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+0000")
        old = [{"like_count": 1000, "timestamp": at(30 + k), "media_type": "IMAGE", "media_url": "u", "permalink": f"o{k}"}
               for k in range(4)]
        found = {"media": {"data": old + [
            {"like_count": 3000, "timestamp": at(40), "media_type": "IMAGE", "media_url": "https://cdn/a.jpg",
             "permalink": "https://instagram.com/p/a", "caption": "a big one"},
            {"like_count": 9000, "timestamp": at(20), "media_type": "VIDEO", "media_url": "https://cdn/v.mp4",
             "permalink": "https://instagram.com/p/v"},
            {"like_count": 300, "timestamp": at(10), "media_type": "IMAGE", "media_url": "https://cdn/s.jpg",
             "permalink": "https://instagram.com/p/s"}]}}
        self.assertEqual(memebank.from_page(self.conn, "page", found, RUN), 1, "the reel and the slow one stay out")
        row = self.conn.execute("SELECT * FROM meme_bank").fetchone()
        self.assertEqual((row["key"], row["state"], row["ratio"]), ("https://instagram.com/p/a", "new", 3.0))

    def test_lemmy_gives_the_weeks_top_pictures_and_the_ai_reads_them(self):
        posts = [{"post": {"url": f"https://lemmy.example/pictrs/image/{k}.png", "ap_id": f"https://l/{k}",
                           "name": f"meme {k}", "published": "2027-01-13T10:00:00Z"}, "counts": {"score": 100 * (k + 1)}}
                 for k in range(4)] + [{"post": {"url": "https://news.example/story"}, "counts": {"score": 9999}}]
        self.s.data["instagram"]["memes"]["lemmy"] = ["programmer_humor@programming.dev"]
        got = memebank.lemmy(self.s, self.conn, RUN, get=lambda url, timeout=25: net.Response(
            200, json.dumps({"posts": posts}).encode()))
        self.assertEqual(got, 4, "a link with no picture is not a meme")
        self.assertEqual(memebank.lemmy(self.s, self.conn, RUN + 60, get=None), 0, "every six hours only")
        readings = iter([{"meme": True, "niche": "tech", "joke": "It works on my machine", "clear": 9, "format": "top",
                          "off": False, "language": "english"},
                         {"meme": False, "niche": "tech", "joke": "a news photo"},
                         {"meme": True, "niche": "none", "joke": "a joke about something else"},
                         None])
        n = memebank.read(self.s, self.conn, None, self.home, RUN, most=4,
                          fetch=lambda url: (jpeg(800, 800, "#123456"), (800, 800)),
                          see=lambda *a, **k: next(readings))
        self.assertEqual(n, 3)
        states = dict(self.conn.execute("SELECT key, state FROM meme_bank").fetchall())
        self.assertEqual(sorted(states.values()), ["new", "read", "skip", "skip"], "no answer: tried again later")

    def test_the_bank_keeps_out_politics_and_languages_his_followers_dont_read(self):
        ok = {"meme": True, "niche": "general", "joke": "a joke", "clear": 9, "off": False, "language": "english"}
        self.assertTrue(memebank.usable(memebank._clean(ok)))
        self.assertTrue(memebank.usable(memebank._clean({**ok, "language": "Hinglish"})))
        self.assertFalse(memebank.usable(memebank._clean({**ok, "off": True})), "politics, religion, crime: out")
        self.assertFalse(memebank.usable(memebank._clean({**ok, "language": "tamil"})), "Hindi, Hinglish, English")
        self.assertFalse(memebank.usable(memebank._clean({k: v for k, v in ok.items() if k != "off"})),
                         "no answer on politics: out, never a guess")
        self.assertNotIn("memes@lemmy.ml", memebank.LEMMY_DEFAULT)
        for k, lang in enumerate(["tamil", "another", "hinglish", "english"]):     # a Tamil page, one read as Hinglish
            memebank.save(self.conn, f"ta{k}", "instagram:@regional", "@regional", RUN - 3600, 900, 5.0,
                          f"https://cdn.example/ta{k}.jpg", "", RUN)
            self.conn.execute("UPDATE meme_bank SET state = ?, reading = ? WHERE key = ?", (
                "read" if lang in memebank.LANGUAGES else "skip",
                json.dumps({**memebank._clean({**ok, "language": lang})}), f"ta{k}"))
        self.assertEqual(memebank.foreign_pages(self.conn), {"@regional"})
        self.assertEqual([i["key"] for i in memebank.ideas(self.conn, "riyacooks", "films", RUN)], [],
                         "a page that mostly posts in another language gives no ideas")
        self.bank_row("p", "general")
        self.conn.execute("UPDATE meme_bank SET reading = json_set(reading, '$.off', json('true')) WHERE key = 'p'")
        self.assertEqual(memebank.ideas(self.conn, "riyacooks", "films", RUN), [], "a reading marked off is never an idea")

    def test_each_page_gets_ideas_from_its_own_niche(self):
        self.bank_row("f", "films")
        self.bank_row("g", "gaming")
        self.bank_row("t", "tech")
        self.bank_row("e", "general")
        films = [i["key"] for i in memebank.ideas(self.conn, "allthings", "films", RUN)]
        gaming = [i["key"] for i in memebank.ideas(self.conn, "gamingthings", "gaming", RUN)]
        self.assertEqual(films, ["f", "e"], "its own niche first, an everyday one it can bring in after")
        self.assertEqual(set(gaming[:2]), {"g", "t"})
        self.assertEqual(gaming[2], "e")
        memebank.use(self.conn, "f", "allthings", RUN)
        self.assertEqual([i["key"] for i in memebank.ideas(self.conn, "allthings", "films", RUN)], ["e"])
        self.assertEqual(memes.niche_of(self.s, "riyacooks", "gaming"), memes.NICHE["gaming"])
        self.s.data["instagram"]["memes"]["accounts"] = {"riyacooks": {"niche": "street food and home cooking"}}
        self.assertEqual(memes.niche_of(self.s, "riyacooks", "films"), "street food and home cooking")

    def test_the_writer_sees_proven_ideas_life_and_the_examples(self):
        (self.home / "cards" / memes.EXAMPLES_CARD).write_text(
            "# x\n\n## Good memes\n\n- A cat with a loading circle\n\n## Bad memes\n\n- A headline with a pasted line\n\n"
            "## Life: films and pop culture\n\n- The interval samosa costs more than the ticket\n- Spoilers in the group\n")
        self.bank_row("f", "films")
        self.run_memes()
        self.assertIn("PROVEN", self.meme_prompts[0])
        self.assertIn("P1. [films, 9,000 likes, 4x its page's usual, format top] Joke: When the trailer was better",
                      self.meme_prompts[0])
        self.assertIn("L1. ", self.meme_prompts[0])
        self.assertIn("A cat with a loading circle", self.meme_systems[0])
        self.assertIn("A headline with a pasted line", self.meme_systems[0])

    def test_the_judge_sees_the_meme_a_remake_comes_from(self):
        self.bank_row("f", "films")
        self.options["options"][0]["material"] = "P1"
        self.run_memes()
        self.assertIn("Remakes this meme that did well: Trailer vs film", self.judge_prompts[0])
        self.assertIn("a remake weaker or flatter than the meme it remakes", memes.JUDGE_SYSTEM)

    def test_a_meme_the_viewer_did_not_get_never_goes(self):
        self.reading = {1: {"got": False, "joke": "no idea", "needs": "what Metacritic is", "send": 2}}
        self.run_memes()
        self.assertEqual(self.made(1)["meme"]["punch"], "Control Uday, control", "the first one was not understood")

    def test_no_meme_good_enough_leaves_the_slot_empty(self):
        self.ranking = {"scores": {"1": 6, "2": 5}, "best": [1, 2], "broken": []}
        self.reading = {1: {"got": True, "joke": "ok", "needs": "nothing", "send": 6},
                        2: {"got": True, "joke": "ok", "needs": "nothing", "send": 5}}
        self.run_memes()
        self.assertIsNone(self.conn.execute("SELECT 1 FROM ig_posts").fetchone(), "below the floor: nothing goes")
        self.s.data["instagram"]["memes"]["floor"] = 5
        self.run_memes(RUN + 600)
        self.assertEqual(self.made(1)["meme"]["score"], 6.0, "the judge's 6 and the viewer's 6 together")
        self.assertIsNotNone(self.conn.execute("SELECT 1 FROM ig_posts").fetchone())

    def test_the_last_look_turns_down_a_picture_that_does_not_fit(self):
        self.critic_said = {"review": [{"joke": "?", "fits": False, "readable": True},
                                       {"joke": "holding back at a buffet", "fits": True, "readable": True}]}
        self.run_memes()
        self.assertEqual(self.made(1)["meme"]["punch"], "Control Uday, control")
        self.assertTrue(any("This is a meme made for" in p for p in self.critic_asked))

    def test_a_one_line_meme_is_fine(self):
        o = {"setup": "When the trailer was better than the whole film", "punch": "", "picture": "template",
             "template": "baburao-utha-le"}
        self.assertEqual(memes.problems(o, "", set(), {"baburao-utha-le"}), [])
        self.assertEqual(memes._seen_as(self.conn, o).split(". Picture")[0],
                         'Words on top: "When the trailer was better than the whole film"')

    def test_the_trial_makes_memes_and_saves_or_posts_nothing(self):
        state = {"avoid": set(), "seen": []}
        got = memes.make(self.s, self.conn, self.home, make_pool(self.conn), "riyacooks", SLOT, RUN, put=self.put,
                         trial=state)
        self.assertTrue(Path(got["image"]).is_file())
        self.assertEqual(got["meme"]["setup"], self.options["options"][0]["setup"])
        self.assertIn("seen", got["meme"])
        self.assertIsNone(self.conn.execute("SELECT 1 FROM drafts").fetchone(), "no draft, nothing online")
        self.assertEqual(len(state["seen"]), 1)
        self.assertIn("delhi street food festival opens with 200 stalls", {x.lower() for x in state["avoid"]})

    def test_the_judge_never_sees_the_viewers_number(self):
        self.run_memes()
        self.assertTrue(self.judge_prompts)
        self.assertNotIn("would send", " ".join(self.judge_prompts), "it copied the number: two opinions, one in fact")

    def test_a_real_persons_still_must_show_a_person(self):
        shots = []
        for k in range(3):
            path = self.home / f"web-{k}.jpg"
            path.write_bytes(jpeg(800, 600, "#335577"))
            shots.append({"path": str(path)})
        asked_where = []

        def gather(settings, home, answer, story, results, images, stem, order=None, avoid=(), extra=(), most=4):
            asked_where.append(tuple(order or ()))
            return [] if order else list(shots)
        self.critic_said = {"review": [{"shows": "a video editor's timeline", "right": False, "words": True},
                                       {"shows": "a man at a microphone", "right": True, "words": False}]}
        with mock.patch("vidur.publish.picture.gather", gather), \
                mock.patch("vidur.publish.igpost.subject_images", lambda *a, **k: ["u1", "u2"]), \
                mock.patch("vidur.publish.igpost.fresh", lambda s, c, h, photos, subject, now: photos):
            got = memes._one(self.s, self.conn, self.home, make_pool(self.conn), "still:Pritam|person", "t", RUN)
        self.assertEqual(asked_where, [()], "TMDB and Steam hold films and games, not people")
        self.assertEqual(got["path"], shots[1]["path"], "the screenshot is passed over")
        self.assertTrue(any("a photo of Pritam, a real person" in p for p in self.critic_asked))
        self.critic_said = {"review": [{"shows": "a chart", "right": False}]}
        with mock.patch("vidur.publish.picture.gather", gather), \
                mock.patch("vidur.publish.igpost.subject_images", lambda *a, **k: ["u1"]), \
                mock.patch("vidur.publish.igpost.fresh", lambda s, c, h, photos, subject, now: photos):
            self.critic_asked.clear()
            got = memes._one(self.s, self.conn, self.home, make_pool(self.conn), "still:Pritam|person", "t", RUN)
        self.assertIsNone(got, "no right picture: the next option is tried")
        self.assertEqual(len(self.critic_asked), memes.CHECKS_EACH)

    def test_a_still_is_of_a_name_and_never_carries_a_watermark(self):
        o = {"setup": "Mom when the kiss scene starts", "punch": "", "picture": "still",
             "subject": "Family in a living room, mother covering eyes during a kiss scene", "subject_kind": "other"}
        self.assertIn("a still of a scene, not of a named person, film, show or game",
                      memes.problems(o, "", set(), set()))
        two = {"setup": "GTA 6 wait: school vs EMI", "punch": "", "picture": "two", "panels": [
            {"label": "School", "picture": "still:a happy school kid on a swing in the park"},
            {"label": "EMI", "picture": "ai:a tired office worker at a desk at night"}]}
        self.assertEqual(memes.problems(two, "", set(), set()),
                         ["a still of a scene, not of a named person, film, show or game"])
        two["panels"][0]["picture"] = "ai:a happy cartoon kid on a swing"
        self.assertEqual(memes.problems(two, "", set(), set()), [], "a scene in a panel is an AI picture")
        hindi = {"setup": "\u091c\u092c Anupama \u0928\u0947 \u0939\u0930 job \u0932\u0947 \u0932\u0940",
                 "punch": "", "picture": "template", "template": "baburao-utha-le"}
        self.assertEqual(memes.problems(hindi, "", set(), {"baburao-utha-le"}),
                         ["words in Devanagari: his followers type Hinglish in Roman letters"])
        self.assertIn("an emoji on the meme", memes.problems(
            {**hindi, "setup": "Ranveer's luck went up \u2764\ufe0f"}, "", set(), {"baburao-utha-le"}))
        path = self.home / "stock.jpg"
        path.write_bytes(jpeg(800, 600, "#775533"))
        self.critic_said = {"review": [{"shows": "a mother on a sofa", "right": True, "words": True, "mark": True}]}
        ok, _ = memes.checked(self.s, make_pool(self.conn), self.home, str(path), "a picture of a mother")
        self.assertFalse(ok, "a stock site's watermark: never used")

    def test_an_ai_picture_has_nothing_written_in_it(self):
        scenes = []

        def make(settings, conn, prompt, out, now=None):
            scenes.append(prompt)
            Path(out).parent.mkdir(parents=True, exist_ok=True)
            Path(out).write_bytes(jpeg(800, 600, "#553377"))
            return out
        self.critic_said = {"review": [{"shows": "a phone", "right": True, "words": True},
                                       {"shows": "a phone", "right": True, "words": False}]}
        with mock.patch("vidur.publish.aiimage.make", make):
            got = memes._one(self.s, self.conn, self.home, make_pool(self.conn),
                             'ai:A phone screen showing "SPOILER ALERT" in a dark room', "t", RUN)
        self.assertNotIn("SPOILER", scenes[0], "quoted words would be drawn, misspelt")
        self.assertEqual(len(scenes), 2, "made once more when the first had words in it")
        self.assertIn("Nothing written anywhere", scenes[1])
        self.assertTrue(got["ai"] and got["path"].endswith("-ai-2.jpg"))
        self.critic_said = {"review": [{"shows": "a phone", "right": True, "words": True}]}
        scenes.clear()
        with mock.patch("vidur.publish.aiimage.make", make):
            self.assertIsNone(memes._one(self.s, self.conn, self.home, make_pool(self.conn), "ai:a phone", "t", RUN))
        self.critic_said = {}
        with mock.patch("vidur.publish.aiimage.make", make):
            self.assertIsNotNone(memes._one(self.s, self.conn, self.home, make_pool(self.conn), "ai:a phone", "t",
                                            RUN), "no picture AI answers: it goes, as before")

    def test_a_template_named_in_the_picture_field_is_understood(self):
        self.options["options"][0].update({"picture": "template:majnu-control", "template": ""})
        self.run_memes()
        self.assertEqual(self.made(1)["meme"]["template"], "majnu-control")

    def test_the_template_the_writer_meant_is_found(self):
        self.assertEqual(shelf.match(self.conn, "majnu-control"), "majnu-control")
        self.assertEqual(shelf.match(self.conn, "Control Uday"), "majnu-control", "by its line")
        self.assertEqual(shelf.match(self.conn, "baburao utha le"), "baburao-utha-le")
        self.assertIsNone(shelf.match(self.conn, "shocked cat"), "nothing close: still no such template")
        self.assertEqual(shelf.match(self.conn, "hera_pheri"), "baburao-utha-le", "by its film")

    def test_the_writer_always_sees_the_templates(self):
        self.conn.execute("INSERT INTO meme_templates (id, source, who, line, short, meaning, emotions, scene, search, "
                          "tmdb, pages, lasting, image, state, added_at, added_by) SELECT id || '-x', source, who, line, "
                          "short, meaning, emotions, scene, search, tmdb, pages, lasting, image, state, added_at, "
                          "added_by FROM meme_templates")
        mat = {"ideas": [{"page": "@p", "likes": 9000, "ratio": 4, "niche": "films", "format": "top",
                          "joke": "a long proven joke " * 20, "words": "w " * 40, "picture": "p", "needs": "n"}] * 8,
               "life": ["an everyday line of the page's fans"] * 8, "templates": shelf.shortlist(self.conn, "films", 16, RUN),
               "moments": [{"title": "A moment " * 10, "key": "m", "state": "rising", "about": "about it " * 30}] * 5,
               "news": [{"title": "A story " * 10, "sources": {"Site"}}] * 4, "greet": [], "days": [], "hot": None,
               "recent": ["an old meme"] * 6}
        text = memes._listing(mat, self.conn)
        self.assertLessEqual(len(text), memes.LISTING)
        self.assertIn("TEMPLATES", text, "the templates come before the moments and the news")
        self.assertIn("baburao-utha-le", text)
        self.assertIn("RECENT MEMES", text)

    def test_a_left_out_picture_kind_comes_from_the_filled_field(self):
        self.options["options"][0].update({"picture": "", "template": "majnu-control"})
        self.run_memes()
        self.assertEqual(self.made(1)["meme"]["picture"], "template")

    def test_a_slow_ai_is_passed_over_for_an_hour(self):
        clock = [1000.0]

        def slow_answer(*a, **k):
            clock[0] += memes.SLOW_SECONDS + 5
            return {}, None
        with mock.patch("vidur.publish.memes.time.time", lambda: clock[0]), mock.patch("vidur.ai.ask_json", slow_answer):
            memes._ask(self.conn, "checker", "x", settings=self.s, pool=make_pool(self.conn), max_out=50)
            self.assertTrue(memes._slow(self.conn, "checker"), "65 seconds for one answer: passed over")
            self.assertFalse(memes._slow(self.conn, "writer"))
        with mock.patch("vidur.publish.memes.time.time", lambda: 1000.0 + memes.SLOW_SECONDS + 5 + memes.SLOW_REST + 1):
            self.assertFalse(memes._slow(self.conn, "checker"), "after an hour it is asked again")

    def test_the_two_second_test_is_a_must_and_never_by_the_writer(self):
        self.s.data["ai"]["checker"] = dict(self.s.data["ai"]["writer"])   # no other AI to read the memes
        self.s.data["ai"]["advisor"] = dict(self.s.data["ai"]["writer"])
        self.s.data["ai"]["backup"] = dict(self.s.data["ai"]["writer"])
        self.run_memes()
        self.assertIsNone(self.conn.execute("SELECT 1 FROM ig_posts").fetchone(), "no reading by another AI: no meme")
