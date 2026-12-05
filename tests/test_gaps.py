"""Vidur 1.1.1, gaps in a draft (his word, 5 Dec 2026): the writer leaves [what was hard?] for him, he answers it
(/fill N <his words>, or in the chat) and the post is rewritten with his answer; a gap he didn't answer never goes
out. And the fact check asks again, then another model, before it gives up. Everything here is pretend."""
import json

from vidur import net
from vidur.publish import drafts, writer

from .helpers import NOW, Base, fake_groq, niche_settings, pool
from .test_plugin import PluginHome

SIGN = "- Vidur (Riya's AI Advisor)"
POST = ("I rounded every logo in ClipKaro 2.17.\n\n"
        "A square logo now gets round corners, so it sits well on any clip.\n\n"
        "[what was hard?]\n\n"
        "Try it and tell me what breaks.\n\n#ClipKaro")


class WithoutGaps(Base):
    def test_a_line_that_is_only_a_gap_goes(self):
        text, left = drafts.without_gaps(POST)
        self.assertEqual(left, ["[what was hard?]"])
        self.assertNotIn("[", text)
        self.assertIn("A square logo now gets round corners, so it sits well on any clip.\n\nTry it", text,
                      "no hole is left where the line was")

    def test_a_gap_inside_a_line_takes_only_its_sentence(self):
        text, left = drafts.without_gaps("It saved [number?] hours a week. Try it.\n→ [number?] users\n→ round logos")
        self.assertEqual((text, left), ("Try it.\n→ round logos", ["[number?]"]))
        text, _ = drafts.without_gaps("[what was hard?] Then it worked on the first clip.")
        self.assertEqual(text, "Then it worked on the first clip.", "the sentence after the gap stays")

    def test_other_brackets_and_plain_texts_stay(self):
        plain = "Live now [Hindi]. Watch it."
        self.assertEqual(drafts.without_gaps(plain), (plain, []))
        self.assertEqual(drafts.gaps("a [why?] b [why?] c [number?]"), ["[why?]", "[number?]"])


class PostingAGap(Base):
    def setUp(self):
        super().setUp()
        self.s = niche_settings()

    def draft(self, text=POST, target="linkedin", checks=None):
        did = drafts.add(self.conn, text, made_by="vidur", target=target, signature=SIGN, now=NOW,
                         checks=checks or ["1 gap(s) for you to fill: [what was hard?]", "not in your material: x"])
        return did

    def test_the_card_asks_for_the_answer_and_says_what_happens_without_one(self):
        did = self.draft()
        shown = drafts.show(self.conn, did)
        self.assertIn(f"Gap for you: [what was hard?]. Answer with /fill {did} <your words>", shown)
        self.assertIn("Post without answering and it is left out.", shown)
        self.assertIn("Check before posting: not in your material: x", shown)
        self.assertNotIn("gap(s) for you to fill", shown, "the gap is said once, in plain words")

    def test_posting_without_an_answer_leaves_the_gap_out_and_keeps_what_went_out(self):
        did = self.draft()
        drafts.show(self.conn, did)
        sent = []
        said = drafts.post(self.conn, self.s, did, send=lambda text: sent.append(text) or {"link": "https://li/1"},
                           now=NOW)
        self.assertNotIn("[", sent[0])
        self.assertTrue(sent[0].endswith(SIGN))
        self.assertIn("Left out, as you didn't answer it: [what was hard?].", said)
        d = drafts.get(self.conn, did)
        self.assertEqual((d["state"], d["text"]), ("posted", sent[0]), "the draft keeps the text that went out")

    def test_a_draft_of_only_gaps_is_not_posted(self):
        did = drafts.add(self.conn, "[what was hard?]", made_by="vidur", target="telegram", now=NOW)
        drafts.show(self.conn, did)
        with self.assertRaises(drafts.DraftError) as e:
            drafts.post(self.conn, self.s, did, send=lambda text: {"id": 1}, now=NOW)
        self.assertIn("only gaps", str(e.exception))

    def test_a_timed_draft_seen_again_after_a_change_still_goes_out(self):
        did = self.draft(POST.replace("[what was hard?]", "Corners were the hard part."))
        drafts.show(self.conn, did)
        drafts.post(self.conn, self.s, did, when="5pm", now=NOW)
        self.conn.execute("UPDATE drafts SET text = text || ' Done.' WHERE id = ?", (did,))
        self.conn.commit()
        drafts.show(self.conn, did)
        self.assertEqual(drafts.get(self.conn, did)["state"], "scheduled")
        drafts.post(self.conn, self.s, did, send=lambda text: {"id": 1}, now=NOW)
        self.assertEqual(drafts.get(self.conn, did)["state"], "posted")


class Fill(Base):
    def setUp(self):
        super().setUp()
        self.s = niche_settings()
        self.s.data["ai"]["checker"] = {"service": "groq", "model": "openai/gpt-oss-120b"}
        self.did = drafts.add(self.conn, POST, made_by="vidur", target="linkedin", signature=SIGN, now=NOW,
                              checks=["1 gap(s) for you to fill: [what was hard?]"])
        drafts.show(self.conn, self.did)

    def fill(self, answer="corners on transparent logos", ai=None):
        asked = fake_groq(self.net, ai or (lambda system, prompt: {"post": POST.replace(
            "[what was hard?]", "The hard part was the corners on transparent logos.")}))
        return writer.fill(self.s, self.conn, pool(self.conn), self.did, answer), asked

    def test_his_answer_goes_in_and_he_sees_it_again_before_it_can_go_out(self):
        got, asked = self.fill()
        d = drafts.get(self.conn, self.did)
        self.assertIn("The hard part was the corners on transparent logos.", d["text"])
        self.assertNotIn("[", d["text"])
        self.assertTrue(d["text"].endswith(SIGN), "the signature stays the last line")
        self.assertEqual((d["state"], d["checks"]), ("new", None))
        self.assertIn("HIS ANSWER:\ncorners on transparent logos", asked[0]["messages"][-1]["content"])
        self.assertNotIn(SIGN, asked[0]["messages"][-1]["content"], "the signature isn't the AI's to touch")
        with self.assertRaises(drafts.DraftError):
            drafts.post(self.conn, self.s, self.did, send=lambda text: {"id": 1}, now=NOW)
        drafts.show(self.conn, self.did)
        drafts.post(self.conn, self.s, self.did, send=lambda text: {"id": 1}, now=NOW)

    def test_an_answer_that_changes_other_lines_or_adds_numbers_falls_back_to_his_own_words(self):
        bad = iter([{"post": POST.replace("[what was hard?]", "It took 40 hours.")},
                    {"post": "Something else entirely."}])
        got, asked = self.fill("the corners", ai=lambda system, prompt: next(bad))
        self.assertEqual(len(asked), 2, "asked once more with the problems named")
        self.assertIn("numbers that are neither in the post nor in his answer: 40", asked[1]["messages"][-1]["content"])
        text = drafts.get(self.conn, self.did)["text"]
        self.assertIn("\n\nthe corners\n\n", text, "his words, exactly as he wrote them, in the gap's place")
        self.assertIn("his own words", got["by"])

    def test_a_line_only_tidied_by_vidur_counts_as_kept(self):
        dashed = POST.replace("Try it and tell me what breaks.", "Try it \u2013 tell me what \u201cbreaks\u201d.")
        self.conn.execute("UPDATE drafts SET text = ? WHERE id = ?", (dashed + "\n\n" + SIGN, self.did))
        got, asked = self.fill(ai=lambda system, prompt: {"post": POST.replace(
            "[what was hard?]", "The corners were the hard part.").replace(
            "Try it and tell me what breaks.", 'Try it, tell me what "breaks".')})
        self.assertEqual(len(asked), 1, "accepted the first time")
        self.assertNotIn("his own words", got["by"])
        self.assertIn("The corners were the hard part.", drafts.get(self.conn, self.did)["text"])

    def test_with_no_ai_his_words_still_go_in(self):
        self.net.on("api.groq.com", lambda call: net.Response(400, b'{"error": {"message": "bad"}}'))
        writer.fill(self.s, self.conn, pool(self.conn), self.did, "the corners")
        self.assertIn("\n\nthe corners\n\n", drafts.get(self.conn, self.did)["text"])

    def test_what_cant_be_filled_says_why(self):
        for state, words in (("posted", "already posted"), ("skipped", "dropped")):
            self.conn.execute("UPDATE drafts SET state = ? WHERE id = ?", (state, self.did))
            with self.assertRaises(drafts.DraftError) as e:
                writer.fill(self.s, self.conn, pool(self.conn), self.did, "x")
            self.assertIn(words, str(e.exception))
        self.conn.execute("UPDATE drafts SET state = 'shown' WHERE id = ?", (self.did,))
        with self.assertRaises(drafts.DraftError) as e:
            writer.fill(self.s, self.conn, pool(self.conn), self.did, "  ")
        self.assertIn(f"/fill {self.did}", str(e.exception))
        plain = drafts.add(self.conn, "No gap here.", made_by="vidur", now=NOW)
        with self.assertRaises(drafts.DraftError) as e:
            writer.fill(self.s, self.conn, pool(self.conn), plain, "x")
        self.assertIn("no gap", str(e.exception))

    def test_fill_with_no_number_means_the_newest_draft_with_a_gap(self):
        drafts.add(self.conn, "No gap here.", made_by="vidur", now=NOW)
        self.assertEqual(writer.open_gap_draft(self.conn), self.did)
        self.conn.execute("UPDATE drafts SET state = 'posted'")
        self.assertIsNone(writer.open_gap_draft(self.conn))


class FactCheckTriesAgain(Base):
    def setUp(self):
        super().setUp()
        self.s = niche_settings()
        self.s.data["ai"]["checker"] = {"service": "groq", "model": "check-model"}
        self.s.data["ai"]["backup"] = {"service": "groq", "model": "backup-model"}
        self.waited = []

    def answer(self, works):
        asked = []

        def reply(call):
            model = json.loads(call["body"])["model"]
            asked.append(model)
            if not works(model, len(asked)):
                return net.Response(400, b'{"error": {"message": "busy"}}')
            return net.Response(200, json.dumps({"choices": [{"message": {"content": json.dumps(
                {"unsupported": ["a story about an ssh warning"]})}}], "usage": {"total_tokens": 9}}).encode())
        self.net.on("api.groq.com", reply)
        return asked

    def test_the_checker_is_asked_again_after_a_wait(self):
        asked = self.answer(lambda model, n: n > 2)
        got = writer.fact_check(self.s, pool(self.conn), "MATERIAL", "POST", wait=self.waited.append)
        self.assertEqual(got, ["not in your material: a story about an ssh warning"])
        self.assertEqual((asked, self.waited), (["check-model", "backup-model", "check-model"], [writer.CHECK_WAIT]))

    def test_then_the_writers_model_and_only_then_the_warning(self):
        asked = self.answer(lambda model, n: model == self.s.get("ai.writer")["model"])
        got = writer.fact_check(self.s, pool(self.conn), "MATERIAL", "POST", wait=self.waited.append)
        self.assertEqual(got, ["not in your material: a story about an ssh warning"])
        self.assertEqual(asked[-1], self.s.get("ai.writer")["model"])
        self.answer(lambda model, n: False)
        self.assertEqual(writer.fact_check(self.s, pool(self.conn), "MATERIAL", "POST", wait=self.waited.append),
                         ["the fact check could not run: read it once for anything made up"])


class FillFromTelegram(PluginHome):
    def setUp(self):
        super().setUp()
        from vidur import db
        conn = db.connect(self.home / "vidur.db")
        self.did = drafts.add(conn, POST, made_by="vidur", target="linkedin", now=NOW)
        drafts.show(conn, self.did)
        conn.close()
        fake_groq(self.net, lambda system, prompt: {"post": POST.replace("[what was hard?]",
                                                                         "Transparent logos were the hard part.")})
        with open(self.home / "keys.env", "a") as f:
            f.write("TELEGRAM_HOME_CHANNEL=111\n")
        self.sent = []
        self.net.on("api.telegram.org", lambda call: self.sent.append(json.loads(call["body"])) or net.Response(
            200, b'{"ok": true, "result": {"message_id": 7}}'))

    def text(self):
        from vidur import db
        conn = db.connect(self.home / "vidur.db")
        try:
            return drafts.get(conn, self.did)["text"]
        finally:
            conn.close()

    def test_fill_rewrites_the_draft_and_shows_it_again(self):
        self.assertEqual(self.ctx.hints["fill"], "[N] [your words]")
        said = self.command("fill", f"{self.did} transparent logos")
        self.assertIn(f"Draft #{self.did}", said)
        self.assertIn("Transparent logos were the hard part.", said)
        self.assertNotIn("[what was hard?]", self.text())
        self.assertIn("/fill", self.command("fill", f"{self.did}"), "no answer: it says how")

    def test_fill_with_no_number_takes_the_newest_draft_with_a_gap(self):
        self.assertIn("Transparent logos were the hard part.", self.command("fill", "transparent logos"))
        self.assertIn("No draft is waiting with a [gap]", self.command("fill", "more words"))

    def test_the_chat_tool_takes_only_his_own_words(self):
        self.ctx.hooks["pre_llm_call"](user_message="the hard part was transparent logos", platform="telegram")
        refused = self.tool("vidur_fill", answer="it took me three weeks")
        self.assertIn("only put your own words", refused["reply"])
        self.assertIn("[what was hard?]", self.text(), "nothing changed")
        got = self.tool("vidur_fill", answer="transparent logos", draft=str(self.did))
        self.assertIn("now has your answer", got["reply"])
        self.assertIn("NOT posted", got["tell_owner"])
        self.assertIn("Transparent logos were the hard part.", self.sent[-1].get("caption") or self.sent[-1].get("text"))
        self.assertNotIn("[what was hard?]", self.text())
