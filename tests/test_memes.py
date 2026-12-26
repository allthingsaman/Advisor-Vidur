"""Vidur 1.12.0 (his word, 7 Dec 2026: "I want myself to be completely out from this. I am leaving the whole thing up to
you … You can post memes by yourself"): the trend radar, the template shelf, the calendar's greetings, the meme writer
and its critic, the meme card, the pictures made by AI. All against a pretend internet and AI: no keys."""
from __future__ import annotations

import base64
import datetime as dt
import json
import re
from pathlib import Path
from unittest import mock

from vidur import ai, db, net, settings as S
from vidur.publish import aiimage, drafts, igpost, jokes, library, memebank, memecard, memes, memewriter, radar, shelf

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
PREMISES = {"handles": ["200 stalls: a wallet that gives up"], "premises": [
    {"material": "N1", "situation": "A food fest with 200 stalls and a student's wallet",
     "flip": "the wallet gives up at stall 3", "kind": "impossible exaggeration", "situations": ["broke-no-money"],
     "feeling": "angry", "needs": "nothing"},
    {"material": "RELATABLE", "situation": "Promising yourself one plate only at a buffet",
     "flip": "the hand is already on plate two", "kind": "misdirection", "situations": ["denial"],
     "feeling": "holding-anger", "needs": "nothing"}]}
OPTIONS = {"options": [
    {"premise": 1, "material": "N1", "setup": "Delhi food fest: 200 stalls. My wallet after stall 3:",
     "punch": "Utha le re baba", "flip": "the wallet begs to be taken away", "highlight": ["baba"],
     "template": "baburao-utha-le", "picture": "template", "caption": "Which stall first?",
     "hashtags": ["#DelhiFood"]},
    {"premise": 2, "material": "RELATABLE", "setup": "Me promising 1 plate only", "punch": "Control Uday, control",
     "flip": "the promise needs a bodyguard", "template": "majnu-control", "picture": "template",
     "caption": "Be honest.", "hashtags": ["#food"]}]}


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
        self.premises = json.loads(json.dumps(PREMISES))
        self.reading = {}                    # the reader: every meme got, unless a test says not
        self.below_bar: set[str] = set()     # top lines every juror puts below his best-rated trial meme
        self.never: set[str] = set()         # top lines every juror would never post
        self.bad_first = False               # every juror puts his 1/10 above his best-rated meme (none counted)
        self.moments = {"moments": []}
        self.meme_systems: list[str] = []    # what the writers were told
        self.meme_prompts: list[str] = []
        self.premise_prompts: list[str] = []
        self.premise_systems: list[str] = []
        self.jury_prompts: list[str] = []
        self.judge_systems: list[str] = []
        self.reader_prompts: list[str] = []
        self.sheet = {"events": [], "people": [], "unknown": []}   # the fact sheet (10 Dec 2026); none unless a test says
        self.untrue: dict[str, str] = {}     # top lines the truth check finds untrue, and why
        self.off_topic: set[str] = set()     # top lines the truth check says are not about his request
        self.no_about = False                # the truth check leaves out "about" (then the words decide)
        self.cold: dict = {"clear": True, "score": 7}     # the last look's answer on every drawn meme
        self.missed = ""                     # what the follower missed (the joke did not land), "" when it landed
        self.cold_images: list[int] = []     # the size of each picture the last look was shown
        self.fact_prompts: list[str] = []
        self.truth_prompts: list[str] = []
        self.s.data["instagram"]["memes"]["writers"] = ["writer"]      # one writer, unless a test wants two
        self.net.on("generativelanguage.googleapis.com", self.gemini)   # the checker
        self.gemini_options = {"options": []}
        # the map: each shelf template has a meaning fingerprint; a premise about money lands on Baburao
        for tid, vec in (("baburao-utha-le", [1.0, 0.0, 0.0]), ("majnu-control", [0.0, 1.0, 0.0])):
            self.conn.execute("UPDATE meme_templates SET vector = ? WHERE id = ?", (library.pack(vec), tid))
        self.conn.commit()
        self.embedded: list[list[str]] = []
        fp = mock.patch("vidur.ai.embed", self.embed)
        fp.start()
        self.addCleanup(fp.stop)

    def embed(self, texts, *, settings, pool, kind="passage"):
        self.embedded.append(list(texts))
        return [[1.0, 0.2, 0.0] if "wallet" in t else [0.2, 1.0, 0.0] for t in texts]

    def gemini(self, call):
        body = json.loads(call["body"])
        system = "".join(p.get("text", "") for p in (body.get("systemInstruction") or {}).get("parts") or [])
        prompt = "".join(p.get("text", "") for c in body.get("contents") or [] for p in c.get("parts") or [])
        for c in body.get("contents") or []:
            for p in c.get("parts") or []:
                if p.get("inline_data"):
                    self.cold_images.append(len(p["inline_data"].get("data") or ""))
        text = json.dumps(self.ai(system, prompt))
        return net.Response(200, json.dumps({"candidates": [{"content": {"parts": [{"text": text}]}}]}).encode())

    def jury_answer(self, prompt):
        """Every juror: the memes in the options' own order, then the anchors (a real top meme, his best-rated trial
        meme, one of his 1/10s); a meme in self.below_bar goes under the bar."""
        lines = [ln for ln in prompt.split("\n") if re.match(r"\d+\. ", ln)]
        roles = {a["seen"]: a["role"] for side in jokes.ANCHORS.values() for a in side}
        tops = [o.get("setup") or o.get("top") or "" for o in self.options["options"]]

        def key(line):
            text = line.split(". ", 1)[1]
            if text in roles:
                return {"good": 100, "bar": 101, "bad": 99 if self.bad_first else 300}[roles[text]]
            at = next((i for i, t in enumerate(tops) if t and f'"{t}"' in text), 50)
            return at + (200 if tops[at:at + 1] and tops[at] in self.below_bar else 0) if at < 50 else 50
        order = sorted(range(1, len(lines) + 1), key=lambda n: key(lines[n - 1]))
        never = [n for n in order if any(f'"{t}"' in lines[n - 1] for t in self.never)]
        return {"order": order, "never": never}

    def v2_memes(self) -> dict:
        """The options as meme engine v2's writer gives them (1.16.0)."""
        out = []
        for o in self.options["options"]:
            out.append({"m": o.get("material"), "punchline": o.get("flip"), "top": o.get("setup"),
                        "bottom": o.get("punch"), "dialogue": o.get("dialogue", ""), "picture": o.get("picture"),
                        "template": o.get("template", ""), "subject": o.get("subject", ""),
                        "subject_kind": o.get("subject_kind", ""), "panels": o.get("panels", []),
                        "labels": o.get("labels", []), "caption": o.get("caption", ""),
                        "highlight": o.get("highlight", []), "hashtags": o.get("hashtags", []),
                        "ai_picture": o.get("ai_picture", ""), "layout": o.get("layout", "")})
        return {"memes": out}

    def judge_rank(self, text: str) -> int:
        """Where a meme the judge sees stands: the options' own order, a top line in self.below_bar after the bar."""
        tops = [o.get("setup") or "" for o in self.options["options"]]
        at = next((i for i, t in enumerate(tops) if t and f"TOP: {t} |" in text), None)
        if at is None:                                   # his rated meme, the bar
            return 100
        return at + (200 if tops[at] in self.below_bar else 0)

    def judge_answer(self, prompt: str) -> dict:
        self.jury_prompts.append(prompt)
        if "PAIR 1" in prompt:
            picks = []
            for n, block in enumerate(re.split(r"PAIR \d+\n", prompt)[1:], 1):
                a = re.search(r"^A: (.*)$", block, re.M).group(1)
                b = re.search(r"^B: (.*)$", block, re.M).group(1)
                picks.append({"pair": n, "pick": "A" if self.judge_rank(a) <= self.judge_rank(b) else "B"})
            return {"picks": picks}
        lines = [ln for ln in prompt.split("\n") if re.match(r"\d+\. TOP: ", ln)]
        return {"best": sorted(range(1, len(lines) + 1), key=lambda n: self.judge_rank(lines[n - 1]))}

    def ai(self, system, prompt):
        if "You write memes for" in system:
            self.meme_systems.append(system)
            self.meme_prompts.append(prompt)
            return self.v2_memes()
        if "You judge memes for" in system:
            self.judge_systems.append(system)
            return self.judge_answer(prompt)
        if "You find meme premises for" in system:
            self.premise_systems.append(system)
            self.premise_prompts.append(prompt)
            return self.premises
        if "You turn news about real people" in system:
            self.fact_prompts.append(prompt)
            return self.sheet
        if "You check memes about real people" in system:
            self.truth_prompts.append(prompt)
            lines = [ln for ln in prompt.split("\n") if re.match(r"\d+\. TOP: ", ln)]
            checks = []
            for n, ln in enumerate(lines, 1):
                why = next((w for t, w in self.untrue.items() if f"TOP: {t} |" in ln), "")
                checks.append({"n": n, "ok": not why, "why": why} if self.no_about else
                              {"n": n, "ok": not why, "why": why,
                               "about": not any(f"TOP: {t} |" in ln for t in self.off_topic)})
            return {"checks": checks}
        if "You are the last look before a meme" in system:
            return {"joke": "the joke", "who": "", "about": "it", "unclear": "", **self.cold}
        if "A meme's writer meant one joke" in system:
            return {"landed": not self.missed, "missed": self.missed}
        if "You write finished memes for" in system:
            self.meme_systems.append(system)
            self.meme_prompts.append(prompt)
            return self.options
        if "You are a random 20-year-old in India" in system:
            self.reader_prompts.append(prompt)
            n = prompt.count("Words on top:")
            fine = {"got": True, "joke": "it is funny", **{k: False for k in jokes.FATAL + ("buried", "cliche")}}
            return {str(k): {**fine, **self.reading.get(k, {})} for k in range(1, n + 1)}
        if "You choose memes for" in system:
            self.jury_prompts.append(prompt)
            return self.jury_answer(prompt)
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

    # --- busy models and used-up limits (his word, 15 Dec 2026: "retry half an hour later, but if it's about limit
    # reach, then we can skip") -----------------------------------------------------------------------------------

    BUSY_SAID = ("No AI model answered. gemini gemini-4-hydrogen: HTTP 503, This model is currently experiencing high "
                 "demand. | gemini gemini-3.8-flash: HTTP 503, This model is currently experiencing high demand.")
    LIMIT_SAID = ("No AI model answered. gemini gemini-4-hydrogen: no gemini key can be used right now (GEMINI_API_KEY_2: "
                  "this key used today's limit)")

    def test_what_the_models_said_tells_busy_from_limit(self):
        self.assertEqual(memewriter.why_failed(self.BUSY_SAID), "busy")
        self.assertEqual(memewriter.why_failed("gemini x: TimeoutError: timed out"), "busy")
        self.assertEqual(memewriter.why_failed(self.LIMIT_SAID), "limit")
        self.assertEqual(memewriter.why_failed(self.LIMIT_SAID + " | gemini y: HTTP 503, busy"), "busy",
                         "one model out of limit, the other busy: a later try may still work")
        self.assertEqual(memewriter.why_failed("gemini x: HTTP 400, bad request"), "")
        with mock.patch("vidur.ai.ask", side_effect=memewriter.ai.AIError(self.BUSY_SAID)):
            with self.assertRaises(memewriter.NoMemes) as got:
                memewriter.write(S.Settings(), None, "ALL THINGS", "films", "M1. x", "", "", "")
        self.assertEqual(got.exception.why, "busy")

    def test_the_writer_falls_to_gemini_flash(self):
        self.assertEqual(S.Settings().get("ai.meme_writer.spare"), "meme_backup")
        self.assertEqual(S.Settings().get("ai.meme_backup"), {"service": "gemini", "model": "gemini-3.8-flash"})
        self.assertEqual(S.Settings().get("ai.meme_spare.service"), "nvidia", "the truth check keeps its last line")

    def test_busy_models_get_one_more_try_half_an_hour_later(self):
        busy = memewriter.NoMemes("no AI wrote memes", self.BUSY_SAID)
        with mock.patch("vidur.publish.memes.memewriter.write", side_effect=busy):
            self.assertEqual(self.run_memes(RUN), [], "no word to him yet: it tries again")
        self.assertIsNone(self.conn.execute("SELECT 1 FROM ig_posts").fetchone())
        self.assertEqual(memes.due(self.s, self.conn, RUN + 600), [], "not again at the old time")
        self.assertEqual(memes.due(self.s, self.conn, SLOT + 2), [("riyacooks", SLOT + memes.LATER)])
        self.assertEqual(self.run_memes(SLOT + 2), [], "the models answer now")
        row = self.conn.execute("SELECT slot_at, draft_id FROM ig_posts WHERE kind = 'meme'").fetchone()
        self.assertEqual(row["slot_at"], SLOT + memes.LATER, "it posts half an hour later")
        self.assertEqual(drafts.get(self.conn, row["draft_id"])["scheduled_at"], SLOT + memes.LATER)

    def test_busy_again_after_the_retry_skips_the_meme_and_tells_him(self):
        busy = memewriter.NoMemes("no AI wrote memes", self.BUSY_SAID)
        with mock.patch("vidur.publish.memes.memewriter.write", side_effect=busy):
            self.run_memes(RUN)
            out = self.run_memes(SLOT + 2)
        self.assertEqual(len(out), 1)
        self.assertIn("no meme on", out[0])
        self.assertIn("the AI models were busy", out[0])
        self.assertEqual(memes.due(self.s, self.conn, SLOT + 602), [], "one retry only")

    def test_used_up_limits_skip_the_meme_at_once(self):
        spent = memewriter.NoMemes("no AI wrote memes", self.LIMIT_SAID)
        with mock.patch("vidur.publish.memes.memewriter.write", side_effect=spent):
            out = self.run_memes(RUN)
        self.assertEqual(len(out), 1)
        self.assertIn("free Gemini calls for today are used up on every key, so no AI could write it. They come "
                      "back at 1:30 PM, and the next memes are made as usual. Nothing for you to do.", out[0])
        self.assertEqual(memes.due(self.s, self.conn, RUN + 600), [], "no more tries")
        self.assertEqual(memes.due(self.s, self.conn, SLOT + 2), [], "and no half-hour retry")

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
            self.assertEqual(img.width, 1080)
            self.assertTrue(566 <= img.height <= 1350, "Instagram's sizes, from 1.91:1 to 4:5")
        made = self.made(row["draft_id"])
        self.assertEqual(made["meme"]["punch"], "Utha le re baba")
        self.assertEqual(made["material"]["kind"], "news")
        self.assertEqual(shelf.get(self.conn, "baburao-utha-le")["uses"], 1)
        self.assertIn("sendPhoto", [m for m, _ in self.tg], "the preview card, just to see it")
        self.assertIn("Makar Sankranti", self.meme_prompts[0], "today's festival is in the material")
        self.assertIn("Delhi street food festival", self.meme_prompts[0], "the day's news is in the material")
        self.assertIn("baburao-utha-le: Utha le re baba", self.meme_systems[0], "the writer sees the templates")
        self.assertIn("SENDS it to a friend", self.meme_systems[0])
        self.assertEqual(len(self.meme_prompts), memewriter.WRITE_CALLS, "many memes, from more than one call")
        self.assertEqual(made["meme"]["beats_bar"], [True, True], "the judge put it above his rated meme both ways")
        self.assertTrue(any("TOP: The interval samosa costs more than the ticket" in p for p in self.jury_prompts))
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
        self.below_bar = {self.options["options"][0]["setup"]}
        self.run_memes()
        self.assertEqual(self.made(1)["meme"]["punch"], "Control Uday, control", "the judge put it lower")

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
        sent = [json.loads(c["body"]) for c in self.net.calls if "api.groq.com" in c["url"]]
        self.assertEqual((sent[-1]["model"], sent[-1]["max_completion_tokens"]), ("qwen/qwen3.8-27b", radar.SORT_ROOM),
                         "the news writer's model, with room for the whole answer (26 Dec 2026)")
        self.assertEqual(radar.sort(self.s, self.conn, make_pool(self.conn), RUN + 2000), 0, "once an hour")
        radar.sort(self.s, self.conn, make_pool(self.conn), RUN + 1900 + 3600)
        m = self.conn.execute("SELECT * FROM moments").fetchone()
        self.assertEqual((m["key"], m["seen"], m["pages"]), ("biryani price war", 2, "riyacooks"))
        self.assertEqual([x["key"] for x in radar.open_moments(self.conn, RUN + 6000, "riyacooks")], ["biryani price war"])
        radar.use(self.conn, "biryani price war", "riyacooks", RUN + 6000)
        self.assertEqual(radar.open_moments(self.conn, RUN + 6000, "riyacooks"), [], "used once per account")

    def test_a_hot_moment_brings_the_next_meme_forward(self):
        self.s.data["instagram"]["posts"]["accounts"]["riyacooks"]["times"] = ["20:00"]   # no news post near 10:05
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
        self.s.data["instagram"]["posts"]["accounts"]["riyacooks"]["times"] = ["20:00"]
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

    def five_a_day(self):
        """His five memes a day (1.16.1), as on 14-16 Dec 2026, with the news posts away from them."""
        self.s.data["instagram"]["memes"]["per_day"] = 5
        self.s.data["instagram"]["memes"]["times"] = ["08:30", "12:30", "17:30", "21:30", "23:00"]
        self.s.data["instagram"]["posts"]["accounts"]["riyacooks"]["times"] = ["10:00", "15:00", "19:00"]
        at = lambda h, m: int(dt.datetime(2027, 1, 14, h, m, tzinfo=IST).timestamp())
        self.conn.execute("INSERT INTO moments (key, title, kind, pages, state, heat, sources, seen, first_seen, "
                          "last_seen) VALUES ('ipl', 'A record IPL deal', 'moment', 'riyacooks', 'rising', 9, '[]', 1, "
                          "?, ?)", (at(11, 0), at(11, 50)))
        return at

    def test_a_hot_moment_never_puts_two_memes_on_one_slot(self):
        """14 and 15 Dec 2026: at about 11:55 the hot time came out as 12:30, already a meme slot; the 17:30 meme was
        moved onto it, and two memes (one picture, two captions) went out at 12:30, none at 17:30."""
        at = self.five_a_day()
        self.assertEqual(memes.due(self.s, self.conn, at(11, 52)), [])
        got = memes.slots(self.s, self.conn, "riyacooks", DAY)
        self.assertEqual(len(got), 5, "all five memes stay")
        self.assertEqual(got.count(at(12, 30)), 1)
        self.assertIn(at(17, 30), got, "the evening meme keeps its time")
        self.assertEqual(db.get_meta(self.conn, "memes_hot").get(f"riyacooks@{at(12, 30)}"), "ipl",
                         "the 12:30 meme takes the hot moment instead")
        self.assertEqual(memes.due(self.s, self.conn, at(12, 0)), [("riyacooks", at(12, 30))], "one slot, once")
        memes.due(self.s, self.conn, at(12, 5))
        self.assertEqual(len(memes.slots(self.s, self.conn, "riyacooks", DAY)), 5, "and once a day")

    def test_a_hot_moment_never_moves_a_meme_next_to_a_planned_post(self):
        at = self.five_a_day()
        self.conn.execute("UPDATE moments SET first_seen = ?, last_seen = ?", (at(14, 0), at(14, 10)))
        memes.due(self.s, self.conn, at(14, 15))           # 14:50 would be ten minutes before the 15:00 news post
        self.assertFalse(db.get_meta(self.conn, "memes_moved"), "the 15:00 post isn't made yet, but it is planned")

    def test_a_run_never_makes_two_memes_for_one_slot(self):
        at = self.five_a_day()
        made = []
        with mock.patch.object(memes, "due", return_value=[("riyacooks", at(12, 30))] * 2), \
                mock.patch.object(memes, "make", side_effect=lambda *a, **k: (made.append(a[5]), self._one(a[5]))[1]):
            memes.run(self.s, self.conn, self.home, make_pool(self.conn), now=at(12, 0), put=self.put,
                      send=lambda *a: "")
        self.assertEqual(made, [at(12, 30)])

    def _one(self, slot):
        self.conn.execute("INSERT INTO drafts (target, text, made_by, state, created_at, account) VALUES "
                          "('instagram', 'm', 'vidur', 'scheduled', 1, 'riyacooks')")
        did = self.conn.execute("SELECT MAX(id) FROM drafts").fetchone()[0]
        self.conn.execute("INSERT INTO ig_posts (draft_id, account, slot_at, kind) VALUES (?, 'riyacooks', ?, 'meme')",
                          (did, slot))
        return did

    def test_a_meme_whose_twin_went_out_is_never_posted(self):
        """The last guard: the same picture, or a second meme for a slot whose meme went out, is refused."""
        a, b = self._one(SLOT), self._one(SLOT)
        self.conn.execute("UPDATE ig_posts SET image_url = 'https://m.example/x.jpg'")
        self.conn.execute("UPDATE ig_posts SET posted_at = 5 WHERE draft_id = ?", (a,))
        p = self.conn.execute("SELECT * FROM ig_posts WHERE draft_id = ?", (b,)).fetchone()
        self.assertIn("same post twice", igpost.posted_twin(self.conn, b, p))
        self.conn.execute("UPDATE ig_posts SET image_url = 'https://m.example/y.jpg' WHERE draft_id = ?", (b,))
        p = self.conn.execute("SELECT * FROM ig_posts WHERE draft_id = ?", (b,)).fetchone()
        self.assertIn("a time gets one meme", igpost.posted_twin(self.conn, b, p))
        self.assertEqual(igpost.posted_twin(self.conn, a, self.conn.execute(
            "SELECT * FROM ig_posts WHERE draft_id = ?", (a,)).fetchone()), "")
        with self.assertRaises(drafts.DraftError):
            igpost.publish(self.s, self.conn, self.home, drafts.get(self.conn, b))

    def test_two_memes_never_share_a_picture_file(self):
        self.run_memes()
        stems = [Path(r[0]).name for r in self.conn.execute("SELECT image FROM drafts WHERE image IS NOT NULL")]
        self.assertTrue(stems and all(re.search(r"-[0-9a-f]{6}\.jpg$", x) for x in stems), stems)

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

    def test_the_meme_card_layouts(self):
        out, photo = self.home / "m.jpg", self.home / "p.jpg"
        photo.write_bytes(jpeg(1600, 900, "#3366AA"))

        def drawn(**spec):
            memecard.draw({"setup": "A setup", "punch": "", "photo": str(photo), "name": "ALL THINGS",
                           "out": str(out), **spec})
            return json.loads(out.with_suffix(".json").read_text())
        for layout in memecard.LAYOUTS:
            got = drawn(layout=layout, punch="A turn 💀", photo2=str(photo), labels=["Me", "Exam"])
            self.assertEqual(got["look"], f"meme-{layout}")
            self.assertEqual((got["emoji"], got["emoji_missing"]), (1, 0), f"{layout}: the emoji is drawn in colour")
            self.assertEqual(got["unreadable"], [])
        for band in memecard.BANDS:
            self.assertEqual(drawn(layout="band-top", band=band)["unreadable"], [], f"a {band} band reads")
        self.assertEqual(drawn(layout="side-by-side")["look"], "meme-band-top", "one picture can't go side by side")
        self.assertEqual(drawn(layout="band-top", photo=None)["look"], "meme-one-liner", "no picture: words alone")
        from PIL import Image, ImageDraw
        d, f = ImageDraw.Draw(Image.new("RGB", (10, 10))), memecard.design.font(60, "ExtraBold")
        words = memecard.words_of("BB house mein entry", None) + [memecard.BREAK] + memecard.words_of("Task aaya", None)
        lines = memecard.wrap(d, words, f, 2000)
        self.assertEqual([" ".join(s for rs, _ in ln for _, s in rs) for ln in lines],
                         ["BB house mein entry", "Task aaya"], "a one-liner's bottom words start their own line")
        covered = drawn(layout="on-picture", punch="A long turn at the foot of the picture",
                        faces=[[0.3, 0.75, 0.7, 0.98]])
        self.assertGreaterEqual(covered["faces_covered"], 1, "words on a face are noted, so the band is used instead")
        self.assertEqual(drawn(layout="band-top", setup="Nobody: / Me at 3 AM: bas ek aur episode")["cut"], False)
        self.assertEqual(drawn(layout="band-top", setup="Odd sign \U0001F8FF here")["emoji_missing"], 1,
                         "a sign the font lacks is left out, never drawn as a box")

    def test_words_sit_in_the_templates_own_spots(self):
        out, photo = self.home / "s.jpg", self.home / "drake.jpg"
        photo.write_bytes(jpeg(1200, 1200, "#C08040"))
        spots = [{"x": 0.51, "y": 0.01, "w": 0.48, "h": 0.48, "color": "#000000", "outline": "#ffffff",
                  "align": "center", "valign": "middle"},
                 {"x": 0.51, "y": 0.51, "w": 0.48, "h": 0.48, "color": "#000000", "outline": "#ffffff",
                  "align": "center", "valign": "middle", "caps": True}]
        memecard.draw({"layout": "spots", "spots": spots, "labels": ["Studying for the exam", "One more reel 💀"],
                       "photo": str(photo), "name": "ALL THINGS", "out": str(out)})
        got = json.loads(out.with_suffix(".json").read_text())
        self.assertEqual((got["look"], got["spots"], got["band"], got["cut"]), ("meme-spots", 2, 0, False))
        self.assertEqual(got["emoji"], 1, "an emoji in a spot is drawn in colour")
        from PIL import Image
        img = Image.open(out)
        right, left = img.crop((560, 120, 1080, 560)), img.crop((0, 120, 520, 560))
        dark = lambda im: sum(1 for p in im.convert("L").getdata() if p < 40)
        self.assertGreater(dark(right), 500, "the words are in the right half, where the template's spot is")
        self.assertLess(dark(left), 50, "nothing is written on the face side")

    def test_emoji_stay_whole_and_the_font_draws_them(self):
        self.assertTrue(memecard.emoji_ok(), "the bitmap emoji font is shipped and draws in colour")
        self.assertEqual(memecard.runs("Luck \U0001F926\U0001F3FD\u200d\u2642\ufe0f India \U0001F1EE\U0001F1F3!"),
                         [("t", "Luck "), ("e", "\U0001F926\U0001F3FD\u200d\u2642\ufe0f"), ("t", " India "),
                          ("e", "\U0001F1EE\U0001F1F3"), ("t", "!")])
        self.assertEqual(memecard.runs("5 minute aur"), [("t", "5 minute aur")])

    def test_the_layout_band_and_name_of_a_meme(self):
        one, two = [{"path": "a"}], [{"path": "a"}, {"path": "b"}]
        self.assertEqual(memes.layout_of({"layout": "subtitle"}, one), "subtitle")
        self.assertEqual(memes.layout_of({"layout": "stacked"}, two), "stacked")
        self.assertEqual(memes.layout_of({"layout": "on-picture"}, two), "side-by-side")
        self.assertEqual(memes.layout_of({"layout": "labels"}, one), "band-top", "labels need words for the spots")
        self.assertEqual(memes.layout_of({"layout": "labels", "labels": ["Me"]}, one), "labels")
        self.assertEqual(memes.layout_of({"layout": "side by side"}, one), "band-top")
        self.assertEqual(memes.layout_of({"layout": "made up"}, one), "band-top")
        spotted = [{"path": "a", "spots": [{"x": 0, "y": 0, "w": 1, "h": 0.5}]}]
        self.assertEqual(memes.layout_of({"layout": "band-top", "labels": ["Me"]}, spotted), "spots",
                         "a template's own text spots carry its labels")
        self.assertEqual(memes.layout_of({"layout": "spots", "labels": []}, spotted), "band-top")
        self.assertEqual(memes.layout_of({"layout": "spots", "labels": ["Me"]}, one), "band-top", "no spots: a band")
        self.assertEqual(memes.band_of("films", {"setup": "POV: you"}, "x"), "colour")
        styles = {memes.band_of("films", {"setup": "a"}, f"stem-{k}") for k in range(12)}
        self.assertEqual(styles, set(memecard.BANDS), "the band's style turns from meme to meme")
        self.assertEqual(memes.page_name(self.s, self.conn, "riyacooks"), igpost.account_name(self.s, self.conn,
                                                                                             "riyacooks"))
        self.s.data["instagram"]["memes"]["accounts"] = {"riyacooks": {"name": "RIYA COOKS"}}
        self.assertEqual(memes.page_name(self.s, self.conn, "riyacooks"), "RIYA COOKS")
        self.assertEqual(S._check_ig_memes({"accounts": {"x": {"name": "ALL THINGS"}}}), [])
        self.assertEqual(len(S._check_ig_memes({"accounts": {"x": {"name": 5}}})), 1)

    def test_a_one_liner_needs_no_picture(self):
        self.options["options"][0].update({"layout": "one-liner", "picture": "ai", "template": "",
                                           "ai_picture": "a cartoon wallet crying"})
        with mock.patch("vidur.publish.memes.pictures", side_effect=AssertionError("no picture is looked for")):
            self.run_memes()
        made = self.made(1)
        self.assertEqual(made["measure"]["look"], "meme-one-liner")

    def gifs(self, n=None):
        clip = self.home / "memes" / "library" / "c.mp4"
        clip.parent.mkdir(parents=True, exist_ok=True)
        clip.write_bytes(b"\x00" * 4000)
        for k in range(memes.GIFS_NEEDED if n is None else n):
            self.conn.execute("INSERT OR IGNORE INTO meme_templates (id, short, line, pages, state, origin, kind, image, vector, "
                              "known, india, added_at, added_by) VALUES (?, ?, '', 'both', 'ready', 'imgflip-gif', "
                              "'gif', ?, ?, 0.9, 4, 0, 'test')",
                              (f"gif-{k}", f"Gif {k}", str(clip), library.pack([0.5, 0.5, 0.0])))
        self.conn.commit()
        return clip

    def test_the_days_gif_reel_comes_at_its_time(self):
        six = SLOT + 5 * 3600                                  # 18:00 on the day
        self.gifs(3)
        self.assertEqual(memes.reels_due(self.s, self.conn, six + 300), [], "too few GIF templates on the map")
        self.gifs()
        self.assertEqual(memes.reels_due(self.s, self.conn, six - 300), [], "not before its time")
        self.assertEqual(memes.reels_due(self.s, self.conn, six + 300), ["riyacooks"])
        self.s.data["instagram"]["posts"]["accounts"]["second"] = {"times": ["11:00"], "topic": "Gaming news."}
        self.assertEqual(memes.reel_time(self.s, "second"), "18:30", "each next account 30 minutes on")
        self.s.data["instagram"]["memes"]["reels_per_day"] = 0
        self.assertEqual(memes.reels_due(self.s, self.conn, six + 300), [], "switched off")
        self.assertEqual(S._check_ig_memes({"reels_per_day": 1, "reel_time": "18:00"}), [])
        self.assertEqual(len(S._check_ig_memes({"reels_per_day": 9, "reel_time": "6 pm"})), 2)

    def test_a_gif_meme_reel_waits_for_his_tap(self):
        clip = self.gifs()
        six = SLOT + 5 * 3600
        o = {"setup": "Free delivery wala sale", "punch": "Platform fee sabko 💀", "flip": "fees for all",
             "template": "gif-0", "picture": "template", "caption": "Kaun kaun?", "hashtags": ["#sale"],
             "jury": {"above": 2, "of": 2}, "by": "writer", "material": "RELATABLE"}
        made = []

        def video(settings, frame, clip_path, hole, out):
            made.append((frame, clip_path, hole))
            Path(out).write_bytes(b"\x00" * 20000)
            return {"path": out, "seconds": 7.2, "sound": True}
        with mock.patch("vidur.publish.memes.think", lambda *a, **k: ([o], [o])), \
                mock.patch("vidur.publish.reel.ffmpeg", lambda s: "ffmpeg"), \
                mock.patch("vidur.publish.reel.probe", lambda exe, p, run=None: {"seconds": 2.4, "audio": True,
                                                                                "size": (406, 276)}), \
                mock.patch("vidur.publish.reel.meme_video", video):
            self.run_memes(six + 300)
        r = dict(self.conn.execute("SELECT * FROM reels").fetchone())
        self.assertEqual((r["kind"], r["state"], r["sound"], r["account"]), ("meme", "waiting", 1, "riyacooks"))
        self.assertEqual(made[0][1], str(clip), "the GIF plays in the frame's hole")
        self.assertGreaterEqual(made[0][2][1], memecard.REEL_TOP)
        self.assertIn("Kaun kaun?", r["caption"])
        self.assertTrue(r["caption"].rstrip().endswith(S.signature(self.s)))
        self.assertEqual(shelf.get(self.conn, "gif-0")["uses"], 1)
        self.assertIsNone(self.conn.execute("SELECT 1 FROM ig_posts").fetchone(), "nothing posted: it waits for a tap")
        self.assertEqual(memes.reels_due(self.s, self.conn, six + 900), [], "one a day")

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

    def test_a_dead_service_never_uses_up_a_memes_tries(self):
        """18 to 23 Dec 2026: NVIDIA refused every picture, and 335 memes were skipped unread after three "tries" each."""
        for k in range(3):
            memebank.save(self.conn, f"m{k}", "instagram:@p", "@p", RUN - 3600, 900, 5.0 - k,
                          f"https://cdn.example/m{k}.jpg", "", RUN)
        asked = []

        def nobody(*a, **k):
            asked.append(k.get("down"))
            raise ai.NoEyes("all busy")
        for _ in range(5):
            self.assertEqual(memebank.read(self.s, self.conn, None, self.home, RUN, most=3, see=nobody,
                                           fetch=lambda url: (jpeg(800, 800, "#123456"), (800, 800))), 0)
        self.assertEqual(asked, [True] * 5, "one ask a run: the rest of the run waits too")
        self.assertEqual({tuple(r) for r in self.conn.execute("SELECT state, tries FROM meme_bank")}, {("new", 0)})

    def test_a_dead_service_never_marks_a_template_without_a_still(self):
        self.conn.execute("UPDATE meme_templates SET image = NULL, state = 'new', tried_at = NULL "
                          "WHERE id = 'majnu-control'")

        def nobody(*a, **k):
            raise ai.NoEyes("all busy")
        got = shelf.still(self.s, self.conn, self.home, make_pool(self.conn), "majnu-control", RUN, see=nobody,
                          search=lambda *a, **k: ([], ["https://cdn.example/a.jpg"], ""),
                          fetch=lambda url: (jpeg(1280, 720), (1280, 720)))
        self.assertIsNone(got)
        self.assertEqual(tuple(self.conn.execute("SELECT state, tried_at FROM meme_templates WHERE id = "
                                                 "'majnu-control'").fetchone()), ("new", None), "tried again next time")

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
            "# x\n\n## Aman's ratings of the 9 Dec trial\n\n- 3/10: the whole family at Ramayana. Why: few people do it."
            "\n\n## Good memes\n\n- A cat with a loading circle\n\n"
            "## Life: films and pop culture\n\n- The interval samosa costs more than the ticket\n- Spoilers in the group\n")
        self.bank_row("f", "films")
        self.run_memes()
        self.assertIn("PROVEN", self.meme_prompts[0])
        self.assertIn("P1. [films, 9,000 likes, 4x its page's usual, format top] Joke: When the trailer was better",
                      self.meme_prompts[0])
        self.assertIn("L1. ", self.meme_prompts[0])
        self.assertIn("the whole family at Ramayana. Why: few people do it.", self.meme_systems[0], "his taste")

    def test_the_writer_knows_todays_date_and_a_past_year_is_turned_down(self):
        self.run_memes()
        self.assertRegex(self.meme_prompts[0], r"^TODAY: \w+day \d+ \w+ 20\d\d\. Any year you write is this year")
        year = __import__("time").gmtime().tm_year
        o = {"setup": f"Coding in {year - 1}:", "punch": "", "dialogue": "", "picture": "template",
             "template": "drake"}
        self.assertIn(f"the year {year - 1} is past: it is {year} now",
                      memes.problems(o, "", set(), {"drake"}), "12 Dec 2026, #63: 'it's 2026'")
        self.assertEqual([p for p in memes.problems(o, f"Released in {year - 1}", set(), {"drake"}) if "year" in p],
                         [], "a year the material names is fine")
        self.assertEqual([p for p in memes.problems({**o, "setup": "Bachpan ka 1999 PC:"}, "", set(), {"drake"})
                          if "year" in p], [], "nostalgia is fine")

    def test_the_name_in_a_templates_line_becomes_the_real_person(self):
        self.assertIn("Ye Scout OP ka style hai", memewriter.WRITE_SYSTEM, "his word, 12 Dec 2026")
        self.assertIn("Binod is the one being told", memewriter.WRITE_SYSTEM)

    def test_the_judge_compares_every_pair_both_ways_beside_his_rated_meme(self):
        (self.home / "cards" / memes.EXAMPLES_CARD).write_text(
            "# x\n\n## Aman's ratings of the 9 Dec trial\n\n- 7/10: the spoiler friend slapped. Why: everyone has him."
            "\n\n## Good memes\n\n- A cat with a loading circle\n")
        self.bank_row("f", "films")
        self.options["options"][0]["material"] = "P1"
        self.run_memes()
        judge = "\n".join(self.jury_prompts)
        self.assertIn("TOP: The interval samosa costs more than the ticket", judge, "his rated meme is the bar")
        self.assertIn("the spoiler friend slapped", "\n".join(self.judge_systems), "his ratings and reasons")
        self.assertNotIn("Trailer vs film", judge, "no notes, no material: the meme as a viewer sees it")
        self.assertNotIn("Daily Food", judge)
        both = "\n".join(p for p in self.jury_prompts if "PAIR 1" in p)
        self.assertTrue(re.search(r"A: TOP: Delhi food fest.*\nB: TOP: Me promising", both), "one order")
        self.assertTrue(re.search(r"A: TOP: Me promising.*\nB: TOP: Delhi food fest", both), "and the other")

    def test_a_juror_who_puts_a_one_out_of_ten_above_the_bar_is_not_counted(self):
        opts = [{"setup": "a", "punch": "", "picture": "still", "subject": "X", "by": "writer"},
                {"setup": "b", "punch": "", "picture": "still", "subject": "Y", "by": "writer"}]
        seen = lambda conn, o: f'Words on top: "{o["setup"]}". Picture: a picture of {o["subject"]}.'
        anchors = {a["role"]: a["seen"] for a in jokes.ANCHORS["films"]}

        def answer(prompt, *, role, **kw):
            lines = {ln.split(". ", 1)[1]: int(ln.split(".")[0]) for ln in prompt.splitlines() if re.match(r"\d+\. ", ln)}
            want = {"writer": [seen(0, opts[0]), anchors["good"], anchors["bar"], seen(0, opts[1]), anchors["bad"]],
                    "backup": [seen(0, opts[0]), seen(0, opts[1]), anchors["good"], anchors["bar"], anchors["bad"]],
                    "advisor": [anchors["bad"], seen(0, opts[1]), anchors["bar"], seen(0, opts[0]), anchors["good"]]}
            return {"order": [lines[x] for x in want[role]], "never": []}, None
        self.s.data["instagram"]["memes"]["jury"] = ["writer", "backup", "advisor"]
        with mock.patch("vidur.ai.ask_json", answer):
            got = jokes.jury(self.s, self.conn, make_pool(self.conn), "@p", "films", "films", "films", opts, seen)
        self.assertEqual(opts[0]["jury"]["of"], 2, "the advisor put a 1/10 meme first: its taste is not counted")
        self.assertEqual([o["setup"] for o in got], ["a"], "b beat the bar for one juror of two: not most")
        self.assertEqual((opts[0]["jury"]["above"], opts[1]["jury"]["above"]), (2, 1))

    def test_no_meme_good_enough_leaves_the_slot_empty(self):
        for o in self.options["options"]:
            o["setup"] = "Delhi food fest: 999 stalls. My plate:"
        self.run_memes()
        self.assertIsNone(self.conn.execute("SELECT 1 FROM ig_posts").fetchone(), "every meme failed code's checks")
        self.options = json.loads(json.dumps(OPTIONS))
        self.below_bar = {self.options["options"][0]["setup"]}
        self.run_memes(RUN + 600)
        self.assertEqual(self.made(1)["meme"]["punch"], "Control Uday, control", "the judge's first goes")

    def test_the_last_look_turns_down_a_picture_that_does_not_fit(self):
        self.critic_said = {"review": [{"joke": "?", "fits": False, "readable": True},
                                       {"joke": "holding back at a buffet", "fits": True, "readable": True}]}
        self.run_memes()
        self.assertEqual(self.made(1)["meme"]["punch"], "Control Uday, control")
        self.assertTrue(any("This is a meme made for" in p for p in self.critic_asked))

    def test_the_last_look_sees_the_drawn_meme_cold_and_scores_it_as_he_would(self):
        # 10 Dec 2026, his ratings of the third Gemini trial (4 of 7 he would not post): Gemini sees the finished
        # picture with no notes; a meme a follower would not get, or one scored under 5, is never made
        self.cold = {"clear": False, "score": 6, "unclear": "whose words these are"}
        state = {"avoid": set(), "seen": []}
        with self.assertRaises(igpost.SkipSlot) as no:
            memes.make(self.s, self.conn, self.home, make_pool(self.conn), "riyacooks", SLOT, RUN, put=self.put,
                       trial=state)
        self.assertIn("the last look gave it 6/10, not clear: whose words these are", str(no.exception))
        self.assertTrue(self.cold_images, "Gemini was shown the drawn picture")
        self.assertEqual(len(state["turned"]), 2, "both drawn memes turned down, kept for the trial's review")
        self.assertTrue(all(Path(x["image"]).is_file() for x in state["turned"]))
        self.cold = {"clear": True, "score": 4}
        with self.assertRaises(igpost.SkipSlot) as no:
            memes.make(self.s, self.conn, self.home, make_pool(self.conn), "riyacooks", SLOT, RUN + 60, put=self.put,
                       trial={"avoid": set(), "seen": []})
        self.assertIn("the last look gave it 4/10", str(no.exception))
        self.cold = {"clear": True, "score": 6}
        got = memes.make(self.s, self.conn, self.home, make_pool(self.conn), "riyacooks", SLOT, RUN + 120,
                         put=self.put, trial={"avoid": set(), "seen": []})
        self.assertEqual((got["meme"]["last_look"]["score"], got["meme"]["landed"]["landed"]), (6, True))
        self.assertEqual(got["turned"] if "turned" in got else [], [])

    def test_a_joke_the_follower_read_another_way_did_not_land(self):
        # "Hum amar hain" under "GTA 5 Online (launched 2 weeks after game)": the last look read GTA 5 Online living
        # forever and scored it 6; the joke meant (GTA 6 Online pushed to 2027) never reached the picture
        self.missed = "the comparison to GTA 6 Online's delay"
        with self.assertRaises(igpost.SkipSlot) as no:
            memes.make(self.s, self.conn, self.home, make_pool(self.conn), "riyacooks", SLOT, RUN, put=self.put,
                       trial={"avoid": set(), "seen": []})
        self.assertIn("the joke did not land: the follower missed the comparison to GTA 6 Online's delay",
                      str(no.exception))

    def test_with_no_gemini_answer_the_meme_goes_on_nvidias_look_alone(self):
        from PIL import Image
        pic = self.home / "drawn.jpg"
        Image.new("RGB", (400, 500), (200, 120, 40)).save(pic)
        self.net.on("generativelanguage.googleapis.com", lambda call: net.Response(400, b'{"error": {}}'))
        self.assertIsNone(memes.last_look(self.s, make_pool(self.conn), self.home, str(pic), "@p", "films", ""))
        self.net.on("generativelanguage.googleapis.com", self.gemini)
        self.assertTrue(memes.last_look(self.s, make_pool(self.conn), self.home, str(pic), "@p", "films", "")["ok"])
        self.assertEqual(memewriter.landed(self.s, make_pool(self.conn), {"flip": "x"}, {"joke": "x"})["landed"],
                         True)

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

    def test_the_engine_parts(self):
        pool = make_pool(self.conn)
        self.premises["premises"].append({"material": "N1", "situation": "Food is costly", "flip": ""})
        ps = jokes.premises(self.s, self.conn, pool, "@p", "films", "films", "MATERIAL", "")
        self.assertEqual(len(ps), 2, "a premise with no flip is only an observation")
        self.assertEqual((ps[0]["situations"], ps[0]["feeling"]), (["broke-no-money"], "angry"))
        jokes.offer(self.s, self.conn, pool, "films", ps, RUN)
        self.assertEqual([c["id"] for c in ps[0]["cards"]], ["baburao-utha-le", "majnu-control"])
        self.assertEqual(ps[1]["cards"], [], "a template goes to one premise only")
        self.assertEqual(self.embedded, [[jokes.premise_text(p) for p in ps]], "one embedding call for all")
        self.conn.execute("UPDATE meme_templates SET kind = 'gif' WHERE id = 'baburao-utha-le'")
        jokes.offer(self.s, self.conn, pool, "films", ps, RUN)
        self.assertEqual([c["id"] for c in ps[0]["cards"]], ["majnu-control"], "GIFs only in Reels")
        self.options = {"options": [{"premise": 1, "top": "x", "bottom": "y", "flip": "z",
                                     "picture": "template:baburao-utha-le"},
                                    {"premise": 2, "setup": "u", "punch": "v", "flip": "w", "template": "majnu-control"},
                                    {"premise": 1, "top": "", "bottom": "nothing on top"}]}
        got = jokes.compose(self.s, self.conn, pool, "@p", "films", ps, "MATERIAL", "")
        self.assertEqual([(o["setup"], o["punch"], o["picture"], o["template"]) for o in got],
                         [("x", "y", "template", "baburao-utha-le"), ("u", "v", "template", "majnu-control")])
        self.assertEqual(got[0]["offered"], ["majnu-control"])
        self.assertIn("a template the map did not offer for this premise", jokes.faults(self.conn, got[0]))
        self.conn.execute("UPDATE meme_templates SET needs_line = 1 WHERE id = 'majnu-control'")
        self.assertIn('the template needs its own line ("Control Uday, control")', jokes.faults(self.conn, got[1]))
        self.assertEqual(jokes.faults(self.conn, {**got[1], "punch": "Control Uday, kontrol"}), [],
                         "a one-word change of the line is fine")
        self.assertIn("no flip", jokes.faults(self.conn, {**got[1], "flip": ""}))
        # 10 Dec 2026: "Scout OP: Main bias hoon…" as Bhushan's subtitle, "Dekh raha hai Binod…" only in a label
        # ("this template only suits to that kind of meme in which he says dekh raha hai Binod")
        theirs = {**got[1], "punch": "", "labels": ["Control Uday, control"], "dialogue": "Main toh sirf ek plate"}
        self.assertIn('the line said is not the template\'s own line ("Control Uday, control"): someone else\'s words '
                      "in its speaker's mouth", jokes.faults(self.conn, theirs))
        self.assertEqual(jokes.faults(self.conn, {**theirs, "dialogue": "Control Uday, ek plate pe control"}), [])
        self.assertIn("a name before the line said (Name: line): whoever is in the picture says it",
                      jokes.faults(self.conn, {**theirs, "dialogue": "Scout OP: Control Uday, control"}))
        self.assertNotIn("a name before the line said (Name: line): whoever is in the picture says it",
                         jokes.faults(self.conn, {**theirs, "dialogue": "POV: Control Uday, control"}))
        two = json.dumps([{"x": 0.5, "y": 0, "w": 0.5, "h": 0.5}, {"x": 0.5, "y": 0.5, "w": 0.5, "h": 0.5}])
        self.conn.execute("UPDATE meme_templates SET spots = ?, needs_line = 0 WHERE id = 'majnu-control'", (two,))
        self.assertIn("the template has 2 text spots and labels fills none of them", jokes.faults(self.conn, got[1]))
        self.assertIn("3 labels for a template with 2 text spots",
                      jokes.faults(self.conn, {**got[1], "labels": ["a", "b", "c"]}))
        self.assertEqual(jokes.faults(self.conn, {**got[1], "labels": ["Sleep", "One more reel"]}), [])
        line = jokes.card_line(dict(self.conn.execute("SELECT * FROM meme_templates WHERE id = 'majnu-control'"
                                                      ).fetchone()))
        self.assertIn("2 text spots on the picture, so labels holds exactly 2 texts in this order", line)
        self.assertTrue(jokes._has_line("Dekh raha hai Binod, sab acting kar rahe hain", "Dekh raha hai Binod…"))
        self.assertTrue(jokes._has_line("21 din mein paisa double", "21 din mein paisa double (Koimoi's wording)"),
                        "a note in brackets is not part of the line")
        self.assertFalse(jokes._has_line("Tension lene ka nahi", "Tension lene ka nahi, sirf dene ka."),
                         "the line's own turn is missing")
        self.assertTrue(jokes._has_line("Pushpa naam sunke flower samjhe? Fire hai main",
                                        "Pushpa naam sunke flower samjhe kya? Fire hai main!"), "70% of a long line")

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
        self.assertEqual(memes.problems({**hindi, "setup": "Ranveer's luck went up \U0001F480"}, "", set(),
                                        {"baburao-utha-le"}), [], "one or two emoji are fine since 8 Dec 2026")
        self.assertIn("more than two emoji", jokes.faults(self.conn, {"setup": "Luck \U0001F480\U0001F480\U0001F62D",
                                                                      "flip": "x", "picture": "still"}))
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

    def test_a_meme_he_asked_for_puts_his_topic_first(self):
        mat = {"ideas": [], "life": ["fan life " * 30] * 8, "templates": shelf.shortlist(self.conn, "films", 16, RUN),
               "moments": [{"title": "A moment " * 10, "key": "m", "state": "rising", "about": "about it " * 60}] * 5,
               "news": [{"title": "A story " * 10, "sources": {"Site"}}] * 4, "greet": [], "days": [], "hot": None,
               "recent": ["an old meme"] * 6,
               "asked": {"topic": "Zero Lag in Bigg Boss", "facts": ["Zero Lag became captain in week 7"], "url": "u"}}
        text = memes._listing(mat, self.conn)
        self.assertTrue(text.startswith("ASKED (he asked for a meme on this: Zero Lag in Bigg Boss"))
        self.assertIn("A1. Zero Lag became captain in week 7", text)
        self.assertIn("captain in week 7", memes._facts(mat), "its facts count for the checks")
        self.assertEqual(memes._item(mat, {"material": "A1"}), ("asked", {"title": "Zero Lag in Bigg Boss", "url": "u"}))

    def test_memes_he_rated_go_out_at_their_times(self):
        # 10 Dec 2026, his word: "the meme we already have made it, and I rated them good. So let's just post them too"
        pic = self.home / "rated.jpg"
        pic.write_bytes(jpeg(1080, 1080, "#334455"))
        at = dt.datetime.fromtimestamp(RUN + 5 * 3600, self.s.tz).strftime("%Y-%m-%d %H:%M")
        sent = []
        item = {"account": "riyacooks", "image": str(pic), "at": at, "setup": "Me promising 1 plate only",
                "dialogue": "Control Uday, control", "template": "majnu-control", "caption": "Be honest.",
                "rated": 7}
        got = memes.ready(self.s, self.conn, self.home, [item, {**item, "at": "8pm"}, {**item}], RUN, put=self.put,
                          send=lambda s, c, h, did: sent.append(did) or "")
        self.assertTrue(got[0].startswith("✓ #"), got)
        self.assertIn("not a time", got[1])
        self.assertIn("already has a post", got[2], "one post per slot")
        did = sent[0]
        row = self.conn.execute("SELECT d.state, d.scheduled_at, p.slot_at, p.kind, d.text FROM drafts d JOIN ig_posts p "
                                "ON p.draft_id = d.id WHERE d.id = ?", (did,)).fetchone()
        self.assertEqual(tuple(row)[:4], ("scheduled", row[2], row[2], "meme"))
        self.assertIn("Be honest.", row[4])
        self.assertEqual(self.made(did)["meme"]["rated"], 7)
        self.assertNotIn("majnu-control", memewriter.templates_for(self.conn, now=RUN + 3600)[1],
                         "its template rests like any used one")

    def test_a_meme_he_asked_for_is_on_his_topic_and_waits_for_his_tap(self):
        found = {"topic": "Delhi food fest plate", "facts": ["Delhi food fest: 200 stalls"], "url": "u"}
        with mock.patch.object(memes, "asked", return_value=found):
            did = memes.make(self.s, self.conn, self.home, make_pool(self.conn), "riyacooks", SLOT, RUN,
                             put=self.put, topic="Delhi food fest plate", wait=True)
        meme = self.made(did)["meme"]
        self.assertTrue(self.meme_prompts[-1].count("ASKED (") == 1 and "LIFE (" not in self.meme_prompts[-1],
                        "his topic's facts only: the day's other material stays out")
        self.assertEqual(meme["setup"], self.options["options"][0]["setup"])
        self.assertEqual(self.conn.execute("SELECT state FROM drafts WHERE id = ?", (did,)).fetchone()[0] != "scheduled",
                         True, "it waits for his tap")
        off = {"topic": "Zero Lag in Bigg Boss", "facts": ["Zero Lag became captain in week 7"], "url": "u"}
        self.off_topic = {o["setup"] for o in self.options["options"]}    # the checker sees nothing of his topic
        trial = {"avoid": set(), "seen": []}
        with mock.patch.object(memes, "asked", return_value=off), self.assertRaises(igpost.SkipSlot) as no:
            memes.make(self.s, self.conn, self.home, make_pool(self.conn), "riyacooks", SLOT, RUN + 120,
                       put=self.put, topic="Zero Lag in Bigg Boss", trial=trial)
        self.assertIn("not about what he asked for (2 of 2)", str(no.exception), "he hears the real reason")
        self.assertTrue(all(any("not about what he asked for" in f for f in x["faults"]) for x in trial["last"]),
                        "a meme the checker finds nothing of his topic in never goes to him")
        # 10 Dec 2026: "Rockstar's release cycle: Hum amar hain" was thrown out on GTA 6 Online's delay for its words
        # alone: the checker's word wins, so a meme on his topic in other words goes
        self.off_topic = set()
        with mock.patch.object(memes, "asked", return_value=off):
            got = memes.make(self.s, self.conn, self.home, make_pool(self.conn), "riyacooks", SLOT, RUN + 180,
                             put=self.put, topic="Zero Lag in Bigg Boss", trial={"avoid": set(), "seen": []})
        self.assertIn(got["meme"]["setup"], [o["setup"] for o in self.options["options"]],
                      "a meme with none of his topic's words goes when the checker sees his topic in it")
        self.no_about = True             # the checker says nothing on it: the words decide, as before
        with mock.patch.object(memes, "asked", return_value=off), self.assertRaises(igpost.SkipSlot) as no:
            memes.make(self.s, self.conn, self.home, make_pool(self.conn), "riyacooks", SLOT, RUN + 240,
                       put=self.put, topic="Zero Lag in Bigg Boss", trial={"avoid": set(), "seen": []})
        self.assertIn("not about what he asked for (2 of 2)", str(no.exception))
        self.assertTrue(memes.on_topic({"setup": "Bas ek aur task", "subject": "ZeroLagOP"}, "Zero Lag in Bigg Boss"),
                        "his picture counts, and ZeroLagOP is Zero Lag")
        self.assertTrue(memes.on_topic({"setup": "80 centuries, each a samosa"}, "Virat Kohli century"))

    def test_a_meme_on_real_people_says_only_what_the_facts_say(self):
        # 10 Dec 2026, his ratings of #55 and #56: two separate events made one ("favoured Aamrapali to knock Arishfa
        # out"), and a romance and a betrayal that were never there. "Have the idea and context about the meme."
        found = {"topic": "Delhi food fest plate", "facts": ["Delhi food fest: 200 stalls", "Riya's stall sold out"],
                 "url": "u"}
        self.sheet = {"events": ["The Delhi food fest has 200 stalls."], "people": ["Riya and Sameer: no known link."],
                      "unknown": ["why Riya's stall sold out"]}
        first = self.options["options"][0]["setup"]
        self.untrue = {first: "says Riya sold out to help Sameer"}
        trial = {"avoid": set(), "seen": []}
        with mock.patch.object(memes, "asked", return_value=found):
            got = memes.make(self.s, self.conn, self.home, make_pool(self.conn), "riyacooks", SLOT, RUN,
                             put=self.put, topic="Delhi food fest plate", trial=trial)
        self.assertNotEqual(got["meme"]["setup"], first, "the untrue meme is never made")
        self.assertIn("not true to the facts: says Riya sold out to help Sameer",
                      next(x for x in got["others"] if x["top"] == first)["faults"])
        self.assertIn("HIS REQUEST: Delhi food fest plate", self.fact_prompts[-1])
        self.assertIn("FACTS (the only truth about these people", self.meme_prompts[-1], "the writer reads the sheet")
        self.assertIn("NOT KNOWN (never assume it): why Riya's stall sold out", self.meme_prompts[-1])
        self.assertIn("Riya and Sameer: no known link.", self.truth_prompts[-1], "the checker reads the facts")
        self.assertEqual(got["facts"]["people"], ["Riya and Sameer: no known link."])
        self.untrue = {}
        with mock.patch.object(memes, "asked", return_value=found), \
                mock.patch.object(memewriter, "TRUTH_SYSTEM", "Nobody answers this."), \
                self.assertRaises(igpost.SkipSlot):
            memes.make(self.s, self.conn, self.home, make_pool(self.conn), "riyacooks", SLOT, RUN + 120,
                       put=self.put, topic="Delhi food fest plate", trial={"avoid": set(), "seen": []})

    def test_the_truth_check_reads_only_the_shortlist(self):
        found = {"topic": "Delhi food fest plate", "facts": ["Delhi food fest: 200 stalls"], "url": "u"}
        seen = []
        real_check = memewriter.true_to_facts

        def check(settings, pool, facts, options, topic=""):
            seen.append(len(options))
            return real_check(settings, pool, facts, options, topic=topic)
        with mock.patch.object(memes, "asked", return_value=found), \
                mock.patch.object(memewriter, "SHORTLIST", 1), mock.patch.object(memewriter, "true_to_facts", check):
            memes.make(self.s, self.conn, self.home, make_pool(self.conn), "riyacooks", SLOT, RUN, put=self.put,
                       topic="Delhi food fest plate", trial={"avoid": set(), "seen": []})
        self.assertTrue(seen and all(n <= 1 for n in seen), f"one shortlist at a time, not every meme: {seen}")

    def test_a_card_with_words_on_a_face_is_never_used(self):
        # #55: the line said sat across both faces, and Vidur sent it; now the next meme is drawn instead
        real, drawn = memes.draw, []

        def draw(*a, **k):
            image, measure = real(*a, **k)
            drawn.append(a[5].get("setup"))
            return image, ({**measure, "faces_covered": 2} if len(drawn) == 1 else measure)
        with mock.patch.object(memes, "draw", draw):
            did = memes.make(self.s, self.conn, self.home, make_pool(self.conn), "riyacooks", SLOT, RUN, put=self.put)
        self.assertEqual(len(drawn), 2, drawn)
        self.assertEqual(self.made(did)["meme"]["setup"], drawn[1])

    def test_the_writers_call_always_fits_the_size_cap(self):
        card = dict(self.conn.execute("SELECT * FROM meme_templates WHERE id = 'majnu-control'").fetchone())
        card.update(meaning="a long meaning " * 20, scene="a long scene " * 20, feeling="a long face " * 10)
        ps = [{"material": f"N{n}", "situation": "a situation " * 40, "flip": "a flip " * 10, "feeling": "x",
               "needs": "", "cards": [card] * jokes.OFFER_EACH} for n in range(1, 7)]
        sizes = []

        def ask(conn, role, prompt, **kw):
            sizes.append(jokes.ai.est_tokens(kw["system"]) + jokes.ai.est_tokens(prompt) + kw["max_out"])
            return {"options": []}, role
        with mock.patch.object(jokes, "ask", ask):
            jokes.compose(self.s, self.conn, None, "@p", "films", ps, "M " * 9000, "E " * 3000, "HE ASKED " * 50)
        self.assertTrue(sizes and max(sizes) <= jokes.CAP, sizes)

    def test_his_topic_keeps_only_what_is_about_it(self):
        heads = [{"title": "Bigg Boss 20: Zero Lag becomes captain", "url": "https://n/1", "source": "Site", "at": 5},
                 {"title": "Arjun Rao joins a bank", "url": "https://n/2", "source": "Site", "at": 9}]
        web = [{"title": "Arjun Rao", "url": "https://www.linkedin.com/in/arjun", "content": "Zero Lag Bigg Boss"},
               {"title": "Arjun Rao", "url": "https://x.com/a", "content": "Product manager in Lucknow"},
               {"title": "Zero Lag in the house", "url": "https://w/3", "content": "Zero Lag fights in Bigg Boss"}]
        with mock.patch("vidur.scout.news.google_news", return_value=heads), \
                mock.patch("vidur.websearch.search_full", return_value=(web, [], "")):
            got = memes.asked(self.s, self.conn, "Zero Lag (Arjun Rao) in Bigg Boss 20", RUN)
        self.assertEqual(got["facts"], ["Bigg Boss 20: Zero Lag becomes captain (Site)",
                                        "Zero Lag in the house: Zero Lag fights in Bigg Boss"])
        self.assertEqual(got["url"], "https://n/1")
        with mock.patch("vidur.scout.news.google_news", return_value=heads[1:]), \
                mock.patch("vidur.websearch.search_full", return_value=(web[:2], [], "")), \
                self.assertRaises(igpost.SkipSlot):
            memes.asked(self.s, self.conn, "Zero Lag (Arjun Rao) in Bigg Boss 20", RUN)

    def test_a_left_out_picture_kind_comes_from_the_filled_field(self):
        self.options["options"][0].update({"picture": "", "template": "majnu-control"})
        self.run_memes()
        self.assertEqual(self.made(1)["meme"]["picture"], "template")

    def test_a_slow_ai_is_passed_over_for_an_hour(self):
        clock = [1000.0]

        def slow_answer(*a, **k):
            clock[0] += jokes.SLOW_SECONDS + 5
            return {}, None
        with mock.patch("vidur.publish.jokes.time.time", lambda: clock[0]), mock.patch("vidur.ai.ask_json", slow_answer):
            jokes.ask(self.conn, "checker", "x", settings=self.s, pool=make_pool(self.conn), max_out=50)
            self.assertTrue(jokes.slow(self.conn, "checker"), "65 seconds for one answer: passed over")
            self.assertFalse(jokes.slow(self.conn, "writer"))
        with mock.patch("vidur.publish.jokes.time.time", lambda: 1000.0 + jokes.SLOW_SECONDS + 5 + jokes.SLOW_REST + 1):
            self.assertFalse(jokes.slow(self.conn, "checker"), "after an hour it is asked again")

