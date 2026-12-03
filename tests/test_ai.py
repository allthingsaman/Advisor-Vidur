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
                         ("Paneer tikka 10 minute mein ban jata hai.", "groq", "openai/gpt-oss-120b", "API_KEY_1", 62))
        call = self.net.calls[0]
        sent = json.loads(call["body"])
        self.assertEqual(call["headers"]["Authorization"], f"Bearer {GROQ_SECRETS[0]}")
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
        self.assertEqual((r.text, r.key_name), ("theek hai", "API_KEY_2"))
        used = [c["headers"]["Authorization"][-4:] for c in self.net.calls]
        self.assertEqual(used, ["0001", "0002"])
        self.assertEqual(self.usage("groq")["resting"], 1)
        row = self.conn.execute("SELECT blocked_until, last_error FROM usage WHERE key_name = 'API_KEY_1'").fetchone()
        self.assertEqual((row["blocked_until"], row["last_error"]), (self.pool.clock() + 30, "this key hit its limit"))

    def test_a_refused_key_rests_for_the_day(self):
        replies = iter([net.Response(401, b'{"error": {"message": "Invalid API Key"}}'),
                        net.Response(200, json.dumps(groq_says("ok")).encode())])
        self.net.on(GROQ, lambda call: next(replies))
        self.assertEqual(self.ask().key_name, "API_KEY_2")
        row = self.conn.execute("SELECT blocked_until FROM usage WHERE key_name = 'API_KEY_1'").fetchone()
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
        self.assertEqual(len(self.net.urls(GEMINI)), ai.TRIES_PER_MODEL)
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
