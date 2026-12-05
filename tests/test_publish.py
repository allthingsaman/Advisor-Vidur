"""Plain-word numbers, drafts and /post: shown exactly, posted only as shown, never twice, no token on screen."""
import json

from vidur import net
from vidur.publish import drafts, telegram
from vidur.words import hours, plain

from .helpers import NOW, Base, niche_settings

TOKEN = "123456:FAKEtelegramFAKEtokenFAKE"


class Words(Base):
    def test_numbers_said_plainly(self):
        cases = {0: "0", 12: "12", 999: "999", 4560: "4,600", 45300: "45 hazaar", 99499: "99 hazaar", 99999: "1 lakh",
                 245000: "2.5 lakh", 7796304: "78 lakh", 9950000: "1 crore", 32000000: "3.2 crore", -2500: "-2,500"}
        for n, want in cases.items():
            self.assertEqual(plain(n), want, n)
        self.assertEqual(plain(7796304, about=True), "about 78 lakh")
        self.assertEqual(plain(500, about=True), "500", "an exact number gets no 'about'")
        self.assertEqual(plain(None), "?")
        self.assertEqual((hours(29808), hours(260)), ("497 hours", "4.3 hours"))


class FakeTelegram:
    def __init__(self, fake_net, ok=True, status="administrator", can_post=True):
        self.sent = []
        self.ok, self.status, self.can_post = ok, status, can_post
        fake_net.on("api.telegram.org", self._answer)

    def _answer(self, call):
        method = call["url"].rsplit("/", 1)[1]
        body = json.loads(call["body"] or b"{}")
        if method == "getMe":
            result = {"id": 42, "username": "vidur_bot"}
        elif method == "getChatMember":
            result = {"status": self.status, "can_post_messages": self.can_post}
        elif method == "sendMessage":
            if not self.ok:
                return net.Response(403, json.dumps({"ok": False, "description": "Forbidden: bot is not a member"}).encode())
            self.sent.append(body)
            result = {"message_id": 77}
        return net.Response(200, json.dumps({"ok": True, "result": result}).encode())


class Drafts(Base):
    def setUp(self):
        super().setUp()
        self.s = niche_settings(); self.s.data["publish"] = {"telegram_channel": "@riyacooks", "telegram_channel_name": "Riya"}
        self.env = {"TELEGRAM_BOT_TOKEN": TOKEN}

    def post(self, n, **kw):
        tok = telegram.token(self.s, self.env)
        return drafts.post(self.conn, self.s, n, send=lambda text: telegram.send(tok, "@riyacooks", text), now=NOW, **kw)

    def test_a_draft_goes_out_only_after_it_was_shown_and_only_once(self):
        tg = FakeTelegram(self.net)
        n = drafts.add(self.conn, "Aaj ka post\n\nhttps://youtu.be/x", made_by="vidur", now=NOW)
        with self.assertRaises(drafts.DraftError) as e:
            self.post(n)
        self.assertIn("You haven't seen draft", str(e.exception))
        shown = drafts.show(self.conn, n, now=NOW)
        self.assertIn(f"Draft #{n} (Telegram: Riya), exactly as it will go out:\n\nAaj ka post", drafts.framed(drafts.get(self.conn, n), "Riya"))
        self.assertIn(f"/post {n}", shown)
        self.assertEqual(self.post(n), f"Posted draft #{n}. https://t.me/riyacooks/77")
        self.assertEqual(tg.sent, [{"chat_id": "@riyacooks", "text": "Aaj ka post\n\nhttps://youtu.be/x",
                                    "link_preview_options": {"is_disabled": True}}])
        self.assertIn("already posted", self.post(n))
        self.assertEqual(len(tg.sent), 1, "never twice")

    def test_the_signature_is_the_last_line_once(self):
        n = drafts.add(self.conn, "Aaj ka post", made_by="vidur", signature="- Vidur (Riya's AI Advisor)")
        self.assertEqual(drafts.get(self.conn, n)["text"], "Aaj ka post\n\n- Vidur (Riya's AI Advisor)")
        self.assertEqual(drafts.signed("Post\n\n- V", "- V"), "Post\n\n- V", "never twice")
        self.assertEqual(drafts.signed("Post", ""), "Post", "no signature set: the text as it is")

    def test_a_draft_that_changed_after_it_was_shown_is_refused(self):
        FakeTelegram(self.net)
        n = drafts.add(self.conn, "Pehla text", made_by="vidur")
        drafts.show(self.conn, n)
        self.conn.execute("UPDATE drafts SET text = 'Badla hua text' WHERE id = ?", (n,))
        with self.assertRaises(drafts.DraftError) as e:
            self.post(n)
        self.assertIn("changed after you saw it", str(e.exception))
        drafts.show(self.conn, n)
        self.assertIn("Posted", self.post(n), "seen again, it may go")

    def test_skip_failures_and_the_queue(self):
        FakeTelegram(self.net, ok=False)
        a = drafts.add(self.conn, "Ek\nline do", made_by="morning brief")
        b = drafts.add(self.conn, "Doosra", made_by="vidur")
        drafts.show(self.conn, a)
        with self.assertRaises(drafts.DraftError) as e:
            self.post(a)
        self.assertIn("NOT posted", str(e.exception))
        self.assertIn("bot is not a member", str(e.exception))
        self.assertNotIn(TOKEN, str(e.exception))
        self.assertEqual(drafts.get(self.conn, a)["state"], "failed")
        self.assertIn(f"#{a} · Telegram · morning brief · Ek · last try failed", drafts.queue(self.conn))
        self.assertEqual(drafts.skip(self.conn, b), f"Dropped draft #{b}.")
        with self.assertRaises(drafts.DraftError):
            self.post(b)
        with self.assertRaises(drafts.DraftError):
            drafts.get(self.conn, "abc")
        with self.assertRaises(drafts.DraftError):
            drafts.add(self.conn, "  ", made_by="vidur")
        with self.assertRaises(drafts.DraftError):
            drafts.add(self.conn, "x" * 5000, made_by="vidur")

    def test_the_token_never_shows_and_the_bots_rights_are_checked(self):
        FakeTelegram(self.net, status="member", can_post=False)
        tok = telegram.token(self.s, self.env)
        ok, why = telegram.can_post(tok, "@riyacooks")
        self.assertFalse(ok)
        self.assertIn("without the right to post", why)
        for call in self.net.calls:
            self.assertNotIn(TOKEN, call["body"].decode() if call["body"] else "")
        with self.assertRaises(telegram.SendError):
            telegram.token(self.s, {})
