import json
import unittest

from vidur import ai, net

from .helpers import GEMINI_SECRET, GROQ_SECRETS, Base, data, pool, settings

GROQ, GEMINI = "api.groq.com", "generativelanguage.googleapis.com"


def groq_says(text: str, tokens: int = 50) -> dict:
    return {"choices": [{"message": {"role": "assistant", "content": text}}], "usage": {"total_tokens": tokens}}


class Asking(Base):
    def setUp(self):
        super().setUp()
        self.s = settings()
        self.pool = pool(self.conn)

    def ask(self, prompt="Paneer tikka kitni der mein banta hai?", **kw):
        return ai.ask(prompt, settings=self.s, pool=self.pool, **kw)

    def usage(self, service):
        return next(u for u in self.pool.usage_today() if u["service"] == service)

    def test_the_writer_is_groq(self):
        self.net.on(GROQ, body=data("groq_ok.json"))
        r = self.ask(system="Tum ek dost ho.", max_out=800)
        self.assertEqual((r.text, r.service, r.model, r.key_name, r.tokens),
                         ("Paneer tikka 10 minute mein ban jata hai.", "groq", "openai/gpt-oss-120b", "GROQ_API_KEY", 62))
        call = self.net.calls[0]
        sent = json.loads(call["body"])
        self.assertEqual(call["headers"]["Authorization"], f"Bearer {GROQ_SECRETS[2]}")
        self.assertEqual(sent["model"], "openai/gpt-oss-120b")
        self.assertEqual([m["role"] for m in sent["messages"]], ["system", "user"])
        self.assertEqual((sent["max_completion_tokens"], sent["reasoning_effort"], sent["temperature"]),
                         (800, "medium", 0.7))
        self.assertNotIn("response_format", sent)
        self.assertEqual((self.usage("groq")["calls"], self.usage("groq")["tokens"]), (1, 62))

    def test_the_checker_is_gemini(self):
        self.net.on(GEMINI, body=data("gemini_ok.json"))
        answer, r = ai.ask_json("Check this.", settings=self.s, pool=self.pool, role="checker", system="You check facts.")
        self.assertEqual(answer, {"ok": True, "problems": []})
        self.assertEqual((r.service, r.model, r.tokens), ("gemini", "gemini-3.5-flash", 39))
        call = self.net.calls[0]
        sent = json.loads(call["body"])
        self.assertIn("/models/gemini-3.5-flash:generateContent", call["url"])
        self.assertNotIn(GEMINI_SECRET, call["url"], "the key travels in a header, never in the address")
        self.assertEqual(call["headers"]["x-goog-api-key"], GEMINI_SECRET)
        self.assertEqual(sent["systemInstruction"], {"parts": [{"text": "You check facts."}]})
        self.assertEqual(sent["generationConfig"],
                         {"temperature": 0.2, "maxOutputTokens": 1500, "responseMimeType": "application/json"})

    def test_a_call_over_the_cap_is_refused_before_any_call(self):
        with self.assertRaises(ai.TooBig) as e:
            self.ask("word " * 6000)
        self.assertIn("cap is 6000", str(e.exception))
        with self.assertRaises(ai.TooBig):
            self.ask("short", max_out=6000)
        self.assertEqual(self.net.calls, [])

    def test_hindi_letters_count_as_heavier(self):
        self.assertEqual(ai.est_tokens("abcd" * 10), 10)
        self.assertEqual(ai.est_tokens("नमस्ते"), 5)
        self.assertEqual(ai.est_tokens(""), 0)

    def test_a_key_at_its_limit_rests_and_the_next_key_answers(self):
        replies = iter([net.Response(429, b'{"error": {"message": "Rate limit reached"}}', {"retry-after": "30"}),
                        net.Response(200, json.dumps(groq_says("theek hai")).encode())])
        self.net.on(GROQ, lambda call: next(replies))
        r = self.ask()
        self.assertEqual((r.text, r.key_name), ("theek hai", "API_KEY_1"))
        used = [c["headers"]["Authorization"][-4:] for c in self.net.calls]
        self.assertEqual(used, ["0003", "0001"])          # the main key (GROQ_API_KEY) first, then the next
        self.assertEqual(self.usage("groq")["resting"], 1)
        row = self.conn.execute("SELECT blocked_until, last_error FROM usage WHERE key_name = 'GROQ_API_KEY'").fetchone()
        self.assertEqual((row["blocked_until"], row["last_error"]), (self.pool.clock() + 30, "this key hit its limit"))

    def test_a_daily_limit_rests_the_key_until_the_services_new_day(self):
        replies = iter([net.Response(429, b'{"error": {"message": "Quota exceeded for metric: requests per day"}}',
                                     {"retry-after": "20"}),
                        net.Response(200, json.dumps(groq_says("ok")).encode())])
        self.net.on(GROQ, lambda call: next(replies))
        self.assertEqual(self.ask().key_name, "API_KEY_1")
        row = self.conn.execute("SELECT blocked_until FROM usage WHERE key_name = 'GROQ_API_KEY'").fetchone()
        self.assertGreater(row["blocked_until"], self.pool.clock() + 60)

    def test_geminis_daily_limit_is_read_from_its_quota_id(self):
        # 11 Dec 2026: Gemini's free keys take 20 calls a day per model; the message's first words don't say "day",
        # only the quota id deep in the body does. Key 1 was tried 44 times and keys 5 and 6 never reached.
        body = {"error": {"code": 429, "message": "You exceeded your current quota, please check your plan and billing "
                          "details. For more information on this error, head to: https://ai.google.dev/gemini-api/"
                          "docs/rate-limits. To monitor your current usage, head to: https://ai.dev/rate-limit. "
                          "* Quota exceeded for metric: generativelanguage.googleapis.com/generate_content_free_tier"
                          "_requests, limit: 20, model: gemini-3.5-flash",
                          "details": [{"@type": "type.googleapis.com/google.rpc.QuotaFailure", "violations": [
                              {"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier",
                               "quotaValue": "20"}]}]}}
        r = net.Response(429, json.dumps(body).encode(), {"retry-after": "30"})
        self.assertTrue(ai.daily_limit(r, ai._problem(r)))
        minute = net.Response(429, json.dumps({"error": {"message": "Resource exhausted", "details": [
            {"violations": [{"quotaId": "GenerateRequestsPerMinutePerProjectPerModel-FreeTier"}]}]}}).encode())
        self.assertFalse(ai.daily_limit(minute, ai._problem(minute)), "a minute's limit is a short rest")

    def test_a_gemini_models_day_rests_that_model_only(self):
        # 16-17 Dec 2026: Hydrogen used its ~20 calls a day on each key, and each key then rested for every Gemini
        # model, so the backup writer (Gemini 3.8 Flash) found no key and 7 memes and experiments did not go out.
        from vidur.settings import Settings
        s = Settings({"ai": {"meme_writer": {"service": "gemini", "model": "gemini-4-hydrogen", "spare": "meme_backup"},
                             "meme_backup": {"service": "gemini", "model": "gemini-3.8-flash"},
                             "checker": {"service": "gemini", "model": "gemini-3.5-flash"}}})
        day = {"error": {"code": 429, "message": "You exceeded your current quota.", "details": [
            {"violations": [{"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier"}]}]}}
        asked = []

        def gemini(call):
            model = call["url"].split("/models/")[1].split(":")[0]
            asked.append(model)
            if model == "gemini-4-hydrogen":
                return net.Response(429, json.dumps(day).encode(), {"retry-after": "30"})
            return net.Response(200, data("gemini_ok.json"))
        self.net.on(GEMINI, gemini)
        r = ai.ask("Ek meme likho.", settings=s, pool=self.pool, role="meme_writer")
        self.assertEqual((r.model, r.key_name), ("gemini-3.8-flash", "API_KEY_9"), "the backup answers on the same key")
        self.assertEqual(asked, ["gemini-4-hydrogen", "gemini-3.8-flash"])
        asked.clear()
        self.assertEqual(ai.ask("Ek aur.", settings=s, pool=self.pool, role="meme_writer").model, "gemini-3.8-flash")
        self.assertEqual(asked, ["gemini-3.8-flash"], "Hydrogen is not asked again today on that key")
        self.assertEqual(ai.ask("Check.", settings=s, pool=self.pool, role="checker").model, "gemini-3.5-flash")
        row = self.conn.execute("SELECT blocked_until, errors, last_error FROM usage WHERE key_name = 'API_KEY_9'"
                                ).fetchone()
        self.assertEqual((row["blocked_until"], row["errors"]), (0, 1), "the key itself never rests")
        self.assertIn("gemini-4-hydrogen", row["last_error"])
        self.assertEqual(self.pool.models_resting("gemini"), {"gemini-4-hydrogen": 1})
        self.assertGreater(self.pool.soonest("gemini", "gemini-4-hydrogen"), ai.SHORT_REST, "a day's rest: no wait")
        self.assertEqual(self.pool.soonest("gemini", "gemini-3.8-flash"), 0.0)
        with self.assertRaises(ai.NoKey) as e:
            self.pool.pick("gemini", "gemini-4-hydrogen")
        self.assertIn("for gemini-4-hydrogen", str(e.exception))
        later = pool(self.conn, clock=lambda: self.pool.clock() + 86400)     # the next day: Hydrogen is back
        self.assertEqual(later.pick("gemini", "gemini-4-hydrogen").name, "API_KEY_9")

    def test_other_services_still_rest_the_whole_key(self):
        replies = iter([net.Response(429, b'{"error": {"message": "Quota exceeded for metric: requests per day"}}'),
                        net.Response(200, json.dumps(groq_says("ok")).encode())])
        self.net.on(GROQ, lambda call: next(replies))
        self.ask()
        self.assertEqual(self.pool.models_resting("groq"), {})

    def test_a_meme_role_falls_to_its_own_spare(self):
        from vidur.settings import Settings
        s = Settings({"ai": {"meme_writer": {"service": "gemini", "model": "gemini-4-hydrogen", "spare": "checker"},
                             "checker": {"service": "groq", "model": "openai/gpt-oss-120b"}}})
        self.net.on(GEMINI, status=503, body={"error": {"message": "The model is overloaded."}})
        self.net.on(GROQ, body=data("groq_ok.json"))
        r = ai.ask("Ek line likho.", settings=s, pool=self.pool, role="meme_writer")
        self.assertEqual((r.service, r.model), ("groq", "openai/gpt-oss-120b"))

    def test_a_long_answer_gets_a_long_wait_and_two_timeouts_go_to_the_spare(self):
        # 9 Dec 2026: the meme writer's 16,000-token answer timed out at the old 60 seconds, every try
        from vidur.settings import Settings
        s = Settings({"ai": {"meme_writer": {"service": "gemini", "model": "gemini-4-hydrogen", "spare": "checker"},
                             "checker": {"service": "groq", "model": "openai/gpt-oss-120b"}}})

        def slow(call):
            raise TimeoutError("The read operation timed out")
        self.net.on(GEMINI, slow)
        self.net.on(GROQ, body=data("groq_ok.json"))
        r = ai.ask("Write 12 memes.", settings=s, pool=self.pool, role="meme_writer", max_out=16000, cap=60000)
        self.assertEqual(r.service, "groq")
        self.assertEqual([c["timeout"] for c in self.net.calls if GEMINI in c["url"]], [300, 300],
                         "a third long wait won't help: the spare answers after two timeouts")
        self.assertEqual((ai.waited(1500), ai.waited(6000), ai.waited(16000), ai.waited(1500, 120)), (60, 120, 300, 120))

    def test_when_every_key_rests_under_a_minute_the_call_waits_once_instead_of_the_spare(self):
        # 9 Dec 2026: on the laptop trial every Gemini key hit its per-minute limit and the writer fell to its spare
        from unittest import mock
        from vidur.settings import Settings
        now = [1_800_000_000.0]
        p = pool(self.conn, env={"GEMINI_API_KEY": GEMINI_SECRET}, clock=lambda: now[0])
        p.block(p.pick("gemini"), 30, "this key hit its limit")
        s = Settings({"ai": {"meme_writer": {"service": "gemini", "model": "gemini-4-hydrogen", "spare": "checker"},
                             "checker": {"service": "groq", "model": "openai/gpt-oss-120b"}}})
        self.net.on(GEMINI, body=data("gemini_ok.json"))
        waits = []

        def wait(seconds):
            waits.append(seconds)
            now[0] += seconds
        with mock.patch.object(ai, "pause", wait):
            r = ai.ask("Ek line likho.", settings=s, pool=p, role="meme_writer")
        self.assertEqual((r.service, waits), ("gemini", [31.0]))
        self.assertEqual(p.soonest("gemini"), 0.0)
        p.block_for_today(p.pick("gemini"), "this key used today's limit")
        self.assertGreater(p.soonest("gemini"), ai.SHORT_REST, "a day's rest is never waited for")

    def test_a_refused_key_rests_for_the_day(self):
        replies = iter([net.Response(401, b'{"error": {"message": "Invalid API Key"}}'),
                        net.Response(200, json.dumps(groq_says("ok")).encode())])
        self.net.on(GROQ, lambda call: next(replies))
        self.assertEqual(self.ask().key_name, "API_KEY_1")
        row = self.conn.execute("SELECT blocked_until FROM usage WHERE key_name = 'GROQ_API_KEY'").fetchone()
        self.assertGreater(row["blocked_until"], self.pool.clock() + 3600)

    def test_an_empty_answer_is_asked_again(self):
        replies = iter([groq_says(""), groq_says("   "), groq_says("ab aaya")])
        self.net.on(GROQ, lambda call: net.Response(200, json.dumps(next(replies)).encode()))
        self.assertEqual(self.ask().text, "ab aaya")

    def test_the_backup_model_answers_when_the_first_cannot(self):
        self.net.on(GEMINI, status=503, body={"error": {"message": "The model is overloaded."}})
        self.net.on(GROQ, body=groq_says('{"ok": false}'))
        answer, r = ai.ask_json("Check this.", settings=self.s, pool=self.pool, role="checker")
        self.assertEqual((answer, r.service, r.model), ({"ok": False}, "groq", "qwen/qwen3.8-27b"))
        self.assertEqual(len(self.net.urls(GEMINI)), ai.GEMINI_BUSY_TRIES, "a busy reply costs Gemini's free day")
        sent = json.loads(self.net.calls[-1]["body"])
        self.assertEqual(sent["response_format"], {"type": "json_object"})
        self.assertNotIn("reasoning_effort", sent, "only a model set up with reasoning gets that setting")

    def test_a_bad_request_is_not_repeated_with_other_keys(self):
        self.net.on(GROQ, lambda call: net.Response(
            404 if "gpt-oss" in json.loads(call["body"])["model"] else 200,
            json.dumps({"error": {"message": "model not found"}} if "gpt-oss" in json.loads(call["body"])["model"]
                       else groq_says("backup yahan hai")).encode()))
        r = self.ask()
        self.assertEqual((r.text, r.model), ("backup yahan hai", "qwen/qwen3.8-27b"))
        self.assertEqual(len(self.net.calls), 2)

    def test_when_nothing_answers_the_error_says_why_without_any_key(self):
        def broken(call):
            raise TimeoutError(f"timed out calling with {call['headers'].get('Authorization')}")
        self.net.on(GROQ, broken)
        self.net.on(GEMINI, lambda call: net.Response(
            400, json.dumps({"error": {"message": f"API key {GEMINI_SECRET} is odd"}}).encode()))
        for role in ("writer", "checker"):
            with self.assertRaises(ai.AIError) as e:
                self.ask(role=role)
            self.assertIn("No AI model answered", str(e.exception))
            self.assertNoSecret(e.exception, "an error")
        self.assertIn("***", str(e.exception))

    def test_no_keys_at_all(self):
        self.pool = pool(self.conn, env={})
        with self.assertRaises(ai.AIError) as e:
            self.ask()
        self.assertIn("no groq key is set", str(e.exception))
        self.assertEqual(self.net.calls, [])

    def test_json_in_a_code_fence_and_not_json(self):
        self.net.on(GROQ, body=groq_says('```json\n{"hooks": ["a", "b"]}\n```'))
        answer, _ = ai.ask_json("Give hooks.", settings=self.s, pool=self.pool)
        self.assertEqual(answer, {"hooks": ["a", "b"]})
        self.net.on(GROQ, body=groq_says("Sure! Here are your hooks."))
        with self.assertRaises(ai.AIError) as e:
            ai.ask_json("Give hooks.", settings=self.s, pool=self.pool)
        self.assertIn("asked for JSON", str(e.exception))

    def test_the_models_are_settings(self):
        self.s = settings(ai={"writer": {"service": "gemini", "model": "gemini-next"},
                              "backup": {"service": "gemini", "model": "gemini-next"}})
        self.net.on(GEMINI, body=data("gemini_ok.json"))
        self.assertEqual(self.ask().model, "gemini-next")
        self.assertIn("/models/gemini-next:generateContent", self.net.calls[0]["url"])


if __name__ == "__main__":
    unittest.main()


class Nvidia(unittest.TestCase):
    def test_the_advisor_calls_nvidia_and_drops_inline_thinking(self):
        import json as _json
        from vidur import ai, net
        from vidur.keys import KeyPool, find_keys
        from vidur.settings import Settings
        from .helpers import FakeNet
        fake = FakeNet()
        old = net.set_transport(fake)
        self.addCleanup(lambda: net.set_transport(old))
        fake.on("integrate.api.nvidia.com", body={"choices": [{"message": {"content": "<think>hmm</think>Long video banao."}}],
                                                  "usage": {"total_tokens": 900}})
        pool = KeyPool(find_keys({"NVIDIA_API_KEY": "nvapi-FAKEfakeFAKE0001"}), None, {}, lambda: 0)
        reply = ai.ask("facts", settings=Settings({}), pool=pool, role="advisor", system="s", max_out=3000)
        self.assertEqual((reply.text, reply.service, reply.tokens), ("Long video banao.", "nvidia", 900))
        body = _json.loads(fake.calls[0]["body"])
        self.assertEqual((body["model"], body["max_tokens"]), ("nvidia/nemotron-3.5-super-vl-120b-a12b", 3000))
        self.assertEqual(fake.calls[0]["headers"]["Authorization"], "Bearer nvapi-FAKEfakeFAKE0001")
