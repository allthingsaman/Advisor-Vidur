"""VD-001 (22 Dec 2026, the health check: Gemini's free calls were used up every morning, the meme judge borrowed the
meme writer's model when its own ran out, and from 20 Dec the backup model wrote every meme; not one experiment was
made from 12 to 22 Dec, each "no answer"): every AI call counted by model and by step, the writer's model lent only
from what the writer can spare, cut-off answers told apart, the designer's real reason. All against a pretend
internet: no keys."""
from __future__ import annotations

import datetime as dt
import json
from unittest import mock

from vidur import ai, calls, chatctl, db, net, settings as S
from vidur.keys import KeyPool, find_keys
from vidur.publish import memes, memewriter

from .helpers import ENV, GEMINI_SECRET, NOW, Base
from .test_social import IST, Social

GEMINI = "generativelanguage.googleapis.com"
NVIDIA = "integrate.api.nvidia.com"
NVIDIA_SECRET = "nvapi-FAKEfakeFAKEfake0077"
HYDROGEN, FLASH, BACKUP, ULTRA = ("gemini-4-hydrogen", "gemini-3.5-flash", "gemini-3.8-flash",
                                  "nvidia/nemotron-3-ultra-550b-a55b")
LIMITS = {"gemini": {"calls_per_model_day": 20}}


def gemini_says(text: str, finish: str = "STOP", tokens: int = 40) -> net.Response:
    return net.Response(200, json.dumps({"candidates": [{"content": {"parts": [{"text": text}]},
                                                         "finishReason": finish}],
                                         "usageMetadata": {"totalTokenCount": tokens}}).encode())


def nvidia_says(text: str) -> net.Response:
    return net.Response(200, json.dumps({"choices": [{"message": {"content": text}, "finish_reason": "stop"}],
                                         "usage": {"total_tokens": 30}}).encode())


def model_of(call) -> str:
    if GEMINI in call["url"]:
        return call["url"].split("/models/")[1].split(":")[0]
    return json.loads(call["body"])["model"]


def judge_settings(**ai_over) -> S.Settings:
    return S.Settings({"ai": {
        "meme_writer": {"service": "gemini", "model": HYDROGEN, "spare": "meme_backup"},
        "meme_backup": {"service": "gemini", "model": BACKUP},
        "meme_judge": {"service": "gemini", "model": FLASH, "spare": ["meme_writer", "meme_spare"]},
        "meme_spare": {"service": "nvidia", "model": ULTRA}, **ai_over}})


def pair_judging_step(s, pool):
    """Stands in for a step of Vidur (memewriter.pairwise): the counter names the function that asked."""
    return ai.ask("Which meme?", settings=s, pool=pool, role="meme_judge", want_json=True)


class WithPool(Base):
    def setUp(self):
        super().setUp()
        self.pool = KeyPool(find_keys({**ENV, "NVIDIA_API_KEY": NVIDIA_SECRET}), self.conn, LIMITS, lambda: NOW)
        self.gkey = next(k for k in self.pool.keys if k.service == "gemini")
        self.s = judge_settings()

    def rows(self):
        return [dict(r) for r in self.conn.execute("SELECT * FROM ai_calls ORDER BY model, step")]


class Counting(WithPool):

    def test_every_call_is_counted_by_model_and_by_the_step_that_asked(self):
        replies = iter([net.Response(503, b'{"error": {"message": "The model is overloaded."}}'),
                        gemini_says('{"best": [1]}')])
        self.net.on(GEMINI, lambda call: next(replies))
        with mock.patch("vidur.ai.pause"):
            r = pair_judging_step(self.s, self.pool)
        self.assertEqual((r.model, r.finish), (FLASH, "STOP"))
        row, = self.rows()
        self.assertEqual((row["day"], row["service"], row["model"], row["key_name"], row["step"]),
                         ("2027-01-09", "gemini", FLASH, "API_KEY_9", "test_calls.pair_judging_step"),
                         "Gemini's own day (Pacific), the model, the key, the step")
        self.assertEqual((row["calls"], row["ok"], row["busy"], row["limited"], row["cut"], row["failed"],
                          row["tokens"]), (2, 1, 1, 0, 0, 0, 40))
        self.assertEqual(self.pool.counted("gemini", FLASH), {"API_KEY_9": 2}, "a busy reply counts, to be safe")
        self.assertEqual(self.pool.left("gemini", FLASH), 18)
        self.assertNoSecret(self.rows())

    def test_a_limit_answer_is_counted_as_a_limit_and_rests_that_model(self):
        self.net.on(GEMINI, lambda call: net.Response(429, b'{"error": {"message": "Quota exceeded for metric: '
                                                           b'GenerateRequestsPerDayPerProjectPerModel-FreeTier"}}')
                    if model_of(call) == FLASH else gemini_says("{}"))
        self.net.on(NVIDIA, lambda call: nvidia_says('{"best": [2]}'))
        with mock.patch("vidur.publish.memes.writer_need", return_value=0):
            r = pair_judging_step(self.s, self.pool)
        self.assertEqual(r.model, HYDROGEN, "the writer needs nothing more today: the judge may borrow its model")
        got = {(x["model"], x["limited"], x["ok"]) for x in self.rows()}
        self.assertEqual(got, {(FLASH, 1, 0), (HYDROGEN, 0, 1)})
        self.assertEqual(self.pool.left("gemini", FLASH), 0, "that model rests on the only key")

    def test_a_cut_off_json_answer_goes_to_the_next_model_at_once(self):
        # 22 Dec 2026: a thinking model's thinking counts against maxOutputTokens; half a JSON answer can't be read,
        # and the same ask would be cut again.
        asked = []

        def gemini(call):
            asked.append(model_of(call))
            return gemini_says('{"style": "X co', "MAX_TOKENS") if model_of(call) == HYDROGEN else gemini_says('{"a": 1}')
        self.net.on(GEMINI, gemini)
        r = ai.ask("Design.", settings=self.s, pool=self.pool, role="meme_writer", want_json=True, max_out=2500)
        self.assertEqual((r.model, asked), (BACKUP, [HYDROGEN, BACKUP]), "one try, then the spare")
        cut = next(x for x in self.rows() if x["model"] == HYDROGEN)
        self.assertEqual((cut["cut"], cut["ok"], cut["step"]), (1, 0, "test_calls.test_a_cut_off_json_answer_goes_to_"
                                                                     "the_next_model_at_once"))

    def test_groqs_no_room_refusal_is_a_cut_off_not_a_broken_model(self):
        # 26 Dec 2026: asked for JSON, Groq answers 400 "Failed to validate JSON" with an empty failed_generation when all
        # the room went into thinking. It was counted as "failed", so the news writer looked broken for days.
        def groq(failed):
            return lambda call: net.Response(400, json.dumps({"error": {
                "message": "Failed to validate JSON. Please adjust your prompt.", "code": "json_validate_failed",
                "failed_generation": failed}}).encode()) if "gpt-oss" in model_of(call) else nvidia_says('{"pick": 2}')
        for failed, cut, broken in (("", 1, 0), ('{"pick": 2', 0, 1)):
            self.conn.execute("DELETE FROM ai_calls")
            self.net.on("api.groq.com", groq(failed))
            got, r = ai.ask_json("Pick.", settings=self.s, pool=self.pool, max_out=300)
            self.assertEqual((got, r.model), ({"pick": 2}, "qwen/qwen3.8-27b"), "the backup answers, after one try")
            row = next(x for x in self.rows() if "gpt-oss" in x["model"])
            self.assertEqual((row["calls"], row["cut"], row["failed"]), (1, cut, broken))
        with self.assertRaises(ai.AIError) as e:
            self.net.on("api.groq.com", groq(""))
            ai.ask_json("Pick.", settings=self.s, pool=self.pool, max_out=300, backup=False)
        self.assertIn("cut off, it needed more room than 300 tokens", str(e.exception), "the real reason, in the log")

    def test_a_model_with_its_own_room_gets_it(self):
        # 22 Dec 2026 trial: NVIDIA's big model reasons before it answers; the shortlist's 4,000 tokens were all reasoning
        rooms = {}
        self.net.on(GEMINI, lambda call: net.Response(503, b'{"error": {"message": "high demand"}}'))

        def nvidia(call):
            rooms["nvidia"] = json.loads(call["body"])["max_tokens"]
            return nvidia_says('{"best": [1]}')
        self.net.on(NVIDIA, nvidia)
        s = judge_settings(meme_spare={"service": "nvidia", "model": ULTRA, "room": 12000},
                           meme_judge={"service": "gemini", "model": FLASH, "spare": "meme_spare"})
        r = ai.ask("Shortlist.", settings=s, pool=self.pool, role="meme_judge", want_json=True, max_out=4000)
        self.assertEqual((r.model, rooms["nvidia"]), (ULTRA, 12000))
        gem = [json.loads(c["body"])["generationConfig"]["maxOutputTokens"] for c in self.net.calls if GEMINI in c["url"]]
        self.assertEqual(set(gem), {4000}, "a model with no room setting keeps the room it was asked with")
        r = ai.ask("Write.", settings=s, pool=self.pool, role="meme_spare", want_json=True, max_out=16000, cap=40000)
        self.assertEqual(rooms["nvidia"], 16000, "the room is the least, never less than asked")

    def test_a_google_model_thinks_as_long_as_its_role_says(self):
        # 26 Dec 2026: at its own level Google's small model sent no repo at all; thinking long it finds the right ones
        self.net.on(GEMINI, lambda call: gemini_says("{}"))
        ai.ask("Judge.", settings=self.s, pool=self.pool, role="scout_judge", want_json=True)
        ai.ask("Judge.", settings=self.s, pool=self.pool, role="meme_judge", want_json=True)
        long, own = (json.loads(c["body"])["generationConfig"] for c in self.net.calls)
        self.assertEqual((long["thinkingConfig"], long["maxOutputTokens"]), ({"thinkingLevel": "high"}, 12000))
        self.assertNotIn("thinkingConfig", own, "a role without the setting is asked as before")

    def test_a_thinking_level_is_checked_for_the_services_that_have_one(self):
        for service, level, fine in (("gemini", "high", True), ("gemini", "none", False), ("groq", "none", True),
                                     ("groq", "a lot", False), ("nvidia", "medium", True)):
            data = S._merge(S.DEFAULTS, {"ai": {"writer": {"service": service, "model": "x", "reasoning": level}}})
            self.assertEqual(any("ai.writer.reasoning" in p for p in S.check(data)), not fine,
                             f"{service} {level}: NVIDIA's models ignore the default writer's level, which a file may keep")

    def test_a_cut_off_answer_that_is_not_json_is_still_used(self):
        self.net.on(GEMINI, lambda call: gemini_says("A long post that ends in the midd", "MAX_TOKENS"))
        r = ai.ask("Write.", settings=self.s, pool=self.pool, role="meme_judge", max_out=100)
        self.assertEqual((r.text, r.finish), ("A long post that ends in the midd", "MAX_TOKENS"))
        self.assertEqual(self.rows()[0]["cut"], 1)

    def test_the_calls_command_shows_models_and_steps(self):
        for outcome in ("ok", "ok", "limited", "busy", "cut"):
            self.pool.note(self.gkey, FLASH, "memewriter.pairwise", outcome, 10)
        self.pool.note(self.gkey, HYDROGEN, "memewriter.write", "ok", 900)
        out = calls.text(self.conn, NOW)
        self.assertIn("Sat 09 Jan", out)
        self.assertIn(f"gemini {FLASH}: 5 calls (2 ok, 1 limit, 1 busy, 1 cut off) on 1 key", out)
        self.assertIn("memewriter.pairwise 5 calls", out)
        self.assertIn(f"gemini {HYDROGEN}: 1 call (1 ok) on 1 key", out)
        self.assertNoSecret(out)
        empty = db.connect(":memory:")
        self.assertIn("No AI calls counted yet", calls.text(empty, NOW))
        empty.close()

    def test_the_count_lives_in_memory_without_a_database(self):
        p = KeyPool(find_keys(ENV), None, LIMITS, lambda: NOW)
        key = next(k for k in p.keys if k.service == "gemini")
        for _ in range(3):
            p.note(key, FLASH, "x.y", "ok")
        p.note(key, FLASH, "x.y", "limited")
        self.assertEqual((p.counted("gemini", FLASH), p.left("gemini", FLASH)), ({"API_KEY_9": 3}, 17))
        self.assertIsNone(KeyPool(find_keys(ENV), None, {}, lambda: NOW).left("gemini", FLASH),
                          "no daily number set: no estimate")


class TheWritersCalls(WithPool):
    """The judge borrows the writer's model only from what the writer can spare today."""

    def setUp(self):
        super().setUp()
        self.asked: list[str] = []

        def gemini(call):
            self.asked.append(model_of(call))
            return gemini_says('{"best": [1]}')

        def nvidia(call):
            self.asked.append(model_of(call))
            return nvidia_says('{"best": [3]}')
        self.net.on(GEMINI, gemini)
        self.net.on(NVIDIA, nvidia)
        self.pool.block_model_for_today(self.gkey, FLASH, f"this key used today's limit for {FLASH}")    # the judge's own

    def judge(self, need: int):
        with mock.patch("vidur.publish.memes.writer_need", return_value=need):
            return pair_judging_step(self.s, self.pool)

    def test_the_writers_model_is_lent_while_more_is_left_than_it_needs(self):
        self.assertEqual(self.judge(need=12).model, HYDROGEN)          # 20 left on the one key, 12 needed
        self.assertEqual(self.asked, [HYDROGEN])

    def test_kept_for_the_writer_the_judge_goes_to_nvidia(self):
        for _ in range(9):          # 9 of the writer's model's 20 used today: 11 left, and the writer needs 12
            self.pool.note(self.gkey, HYDROGEN, "memewriter.write", "ok")
        r = self.judge(need=12)
        self.assertEqual((r.service, r.model), ("nvidia", ULTRA))
        self.assertEqual(self.asked, [ULTRA], "the writer's model is never called for the judge")

    def test_with_nothing_left_anywhere_the_reason_names_the_writer(self):
        self.net.on(NVIDIA, lambda call: net.Response(503, b'{"error": "busy"}'))
        with mock.patch("vidur.ai.pause"), self.assertRaises(ai.AIError) as e:
            self.judge(need=40)
        self.assertIn("kept for the meme writer (20 calls left today, it needs about 40)", str(e.exception))

    def test_the_writer_itself_is_never_held_back(self):
        with mock.patch("vidur.publish.memes.writer_need", return_value=999):
            r = ai.ask("Write memes.", settings=self.s, pool=self.pool, role="meme_writer", want_json=True)
        self.assertEqual(r.model, HYDROGEN)

    def test_the_way_back_lends_freely(self):
        self.s.data["limits"] = {"gemini": {"keep_for_writer": False}}
        self.assertEqual(self.judge(need=999).model, HYDROGEN)

    def test_the_old_one_spare_setting_still_works(self):
        s = judge_settings(meme_judge={"service": "gemini", "model": FLASH, "spare": "meme_writer"})
        self.assertEqual([c["model"] for _, c in ai.chain(s, "meme_judge")], [FLASH, HYDROGEN])
        self.assertEqual([c["model"] for _, c in ai.chain(self.s, "meme_judge")], [FLASH, HYDROGEN, ULTRA])
        self.assertEqual([c["model"] for _, c in ai.chain(self.s, "meme_judge", backup=False)], [FLASH])

    def test_the_fact_checks_ask_nvidia_once(self):
        self.net.on(NVIDIA, lambda call: (self.asked.append("nvidia-busy"), net.Response(503, b"{}"))[1])
        with mock.patch("vidur.publish.memes.writer_need", return_value=40), mock.patch("vidur.ai.pause"):
            got, _ = memewriter._ask_checker(self.s, self.pool, "Check facts.", "MEMES: …", 500)
        self.assertIsNone(got)
        self.assertEqual(self.asked.count("nvidia-busy"), ai.TRIES_PER_MODEL,
                         "the judge's chain asked NVIDIA; meme_spare is not asked again")

    def test_the_default_settings_use_the_new_chain(self):
        s = S.Settings({})
        self.assertEqual(s.get("ai.meme_judge.spare"), ["meme_writer", "meme_spare"])
        self.assertEqual((s.get("limits.gemini.calls_per_model_day"), s.get("limits.gemini.keep_for_writer")),
                         (20, True))


class Settings(Base):
    def test_a_spare_may_be_a_list_of_other_roles(self):
        self.assertTrue(S.spare_ok("meme_judge", ["meme_writer", "meme_spare"]))
        self.assertTrue(S.spare_ok("meme_judge", "meme_writer"))
        for bad in ([], ["meme_judge"], ["meme_writer", "nobody"], [3]):
            self.assertFalse(S.spare_ok("meme_judge", bad), bad)
        data = S._merge(S.DEFAULTS, {"ai": {"meme_judge": {"service": "gemini", "model": FLASH,
                                                           "spare": ["meme_judge"]}}})
        self.assertTrue(any("ai.meme_judge.spare" in p for p in S.check(data)))
        self.assertFalse(any("spare" in p for p in S.check(S._merge(S.DEFAULTS, {}))))

    def test_a_room_is_a_whole_number_of_tokens(self):
        ok = S._merge(S.DEFAULTS, {"ai": {"meme_spare": {"service": "nvidia", "model": ULTRA, "room": 12000}}})
        self.assertFalse(any("room" in p for p in S.check(ok)))
        for bad in ("lots", -1, 40000, True):
            data = S._merge(S.DEFAULTS, {"ai": {"meme_spare": {"service": "nvidia", "model": ULTRA, "room": bad}}})
            self.assertTrue(any("ai.meme_spare.room" in p for p in S.check(data)), bad)
        self.assertEqual(chatctl._ai_role("ai.meme_spare", {"service": "nvidia", "model": ULTRA, "room": 12000},
                                          {})["room"], 12000)
        with self.assertRaises(chatctl.ChatError):
            chatctl._ai_role("ai.meme_spare", {"service": "nvidia", "model": ULTRA, "room": "lots"}, {})

    def test_the_chat_can_set_a_list_spare(self):
        new = chatctl._ai_role("ai.meme_judge", {"service": "gemini", "model": FLASH,
                                                 "spare": ["meme_writer", "meme_spare"]}, {})
        self.assertEqual(new["spare"], ["meme_writer", "meme_spare"])
        with self.assertRaises(chatctl.ChatError):
            chatctl._ai_role("ai.meme_judge", {"service": "gemini", "model": FLASH, "spare": ["meme_judge"]}, {})
        self.assertIn("calls", chatctl.SAFE)


class WriterNeed(Social):
    """What the meme writer still needs before Gemini's day turns (13:30 in India in January)."""

    def setUp(self):
        super().setUp()
        self.s.data["instagram"]["memes"] = {"on": True, "preview_minutes": 30, "per_day": 2,
                                             "times": ["13:00", "22:00"], "accounts": {},
                                             "experiments": {"on": True, "per_day": 1, "time": "19:00"}}

    def at(self, day: int, hh: int, mm: int = 0) -> int:
        return int(dt.datetime(2027, 1, day, hh, mm, tzinfo=IST).timestamp())

    def test_before_the_turn_only_the_next_meme_counts(self):
        # 12:32: the 13:00 meme (2 writer calls) before 13:30; the 22:00 meme, 19:00 experiment and 1 AM come after
        self.assertEqual(memes.writer_need(self.s, self.conn, self.at(14, 12, 32)), 3)          # 2, and half again

    def test_after_the_turn_the_whole_next_day_counts(self):
        # 14:00 to 13:30 next day: 22:00 and 13:00 memes (2 + 2), the 19:00 experiment (2 designer + 2 writer),
        # the 1 AM night for one page (3)
        self.assertEqual(memes.writer_need(self.s, self.conn, self.at(14, 14)), 17)             # 11, and half again
        self.conn.execute("INSERT INTO ig_posts (draft_id, account, slot_at, kind) VALUES (1, 'riyacooks', ?, 'meme')",
                          (self.at(14, 22),))
        self.assertEqual(memes.writer_need(self.s, self.conn, self.at(14, 14)), 14, "a meme already made needs none")

    def test_no_memes_need_nothing(self):
        self.s.data["instagram"]["memes"]["on"] = False
        self.assertEqual(memes.writer_need(self.s, self.conn, self.at(14, 14)), 0)

