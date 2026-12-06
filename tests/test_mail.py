"""E-mails from his Gmail (Vidur 1.6.0): written in the chat to an address he typed, shown on a card, sent only on his
✉ Send tap (his choice, 6 Dec 2026: "One tap on Send")."""
import json
import tempfile
from pathlib import Path
from unittest import mock

from vidur import buttons, mail, net

from .helpers import DAY, NOW, Base, niche_settings
from .test_apply import ENV, PASSWORD, FakeSMTP
from .test_plugin import PluginHome

BODY = "Hello Priya,\n\nThank you for the interview today. I enjoyed the talk about your support tools.\n\nBest,\nRiya"


class Mail(Base):
    def setUp(self):
        super().setUp()
        FakeSMTP.sent, FakeSMTP.refuse = [], False
        self.home = Path(tempfile.mkdtemp())
        (self.home / "cards").mkdir()
        (self.home / "cards" / "resume.pdf").write_bytes(b"%PDF-1.4 resume")
        self.settings = niche_settings()

    def make(self, to="priya@acme.io", body=BODY, **kw):
        return mail.make(self.conn, to, "Thank you for today", body, now=kw.pop("now", NOW), **kw)

    def send(self, mid, env=None, now=NOW + 60):
        return mail.send(self.settings, self.conn, self.home, mid, now=now, environ=ENV if env is None else env,
                         smtp=FakeSMTP)

    def test_it_goes_out_from_his_gmail_on_send(self):
        mid = self.make(cc="Boss@Acme.io, priya@acme.io", attach_resume=True)
        m = self.send(mid)
        self.assertEqual((m["state"], m["sent_at"]), ("sent", NOW + 60))
        msg = FakeSMTP.sent[0]
        self.assertEqual((msg["To"], msg["Cc"], msg["Subject"]), ("priya@acme.io", "boss@acme.io", "Thank you for today"))
        self.assertIn("riya@example.com", msg["From"])
        self.assertEqual(msg.get_body(("plain",)).get_content().strip(), BODY)
        self.assertEqual([p.get_filename() for p in msg.iter_attachments()], ["Riya - Resume.pdf"])
        with self.assertRaises(mail.MailError):
            self.send(mid)                                  # never twice
        self.assertEqual(len(FakeSMTP.sent), 1)

    def test_the_card_shows_it_exactly(self):
        m = mail.get(self.conn, self.make(attach_resume=True))
        text = mail.text(m)
        self.assertTrue(text.startswith(f"Vidur · E-mail #{m['id']} · not sent yet: tap ✉ Send\nTo: priya@acme.io\n"
                                        "Subject: Thank you for today\nAttached: your resume\n\nHello Priya,"), text)
        card = buttons.mail_card(self.conn, m["id"])
        self.assertEqual(card.keys, [[("✉ Send", f"vd:ms:{m['id']}"), ("✖ Skip", f"vd:mx:{m['id']}")]])
        self.assertEqual(card.bold, (text.split("\n")[0],))

    def test_a_gap_must_be_filled_first(self):
        mid = self.make(body=BODY.replace("today", "on [day of the interview?]"))
        self.assertIn("Fill [day of the interview?] first", mail.text(mail.get(self.conn, mid)))
        with self.assertRaises(mail.MailError) as e:
            self.send(mid)
        self.assertIn("Fill [day of the interview?] first", str(e.exception))
        self.assertEqual(FakeSMTP.sent, [])

    def test_a_new_version_replaces_the_old_card(self):
        old = self.make()
        new = self.make(body=BODY + "\n(shorter)", now=NOW + 300)
        self.assertEqual(mail.get(self.conn, old)["state"], "replaced")
        with self.assertRaises(mail.MailError) as e:
            self.send(old)
        self.assertIn("newer version", str(e.exception))
        self.assertEqual(self.send(new)["state"], "sent")
        other = self.make(to="hr@kite.dev", now=NOW + 400)
        self.assertEqual(mail.get(self.conn, other)["state"], "new", "another address is another e-mail")

    def test_wrong_parts_are_refused(self):
        for kw in ({"to": "nobody"}, {"to": "a@b.io, c@d.io"}, {"body": "Hi"}):
            with self.assertRaises(mail.MailError, msg=str(kw)):
                self.make(**kw)
        with self.assertRaises(mail.MailError):
            mail.make(self.conn, "a@b.io", "", BODY)

    def test_without_his_gmail_nothing_goes_and_it_says_why(self):
        mid = self.make()
        with self.assertRaises(mail.MailError) as e:
            self.send(mid, env={})
        self.assertIn("your Gmail is not connected", str(e.exception))
        self.assertEqual(mail.get(self.conn, mid)["state"], "new", "it can still go once Gmail is connected")

    def test_gmail_refusing_never_shows_the_password(self):
        FakeSMTP.refuse = True
        mid = self.make()
        with self.assertRaises(mail.MailError) as e:
            self.send(mid)
        self.assertNotIn(PASSWORD, str(e.exception))
        self.assertNotIn("SECRETapp", mail.get(self.conn, mid)["error"])

    def test_at_most_a_day(self):
        for k in range(mail.MAX_A_DAY):
            self.send(self.make(to=f"p{k}@acme.io"))
        with self.assertRaises(mail.MailError) as e:
            self.send(self.make(to="last@acme.io"))
        self.assertIn("the most in a day", str(e.exception))
        self.assertEqual(self.send(mail.make(self.conn, "last@acme.io", "Hi", BODY, now=NOW + DAY), now=NOW + DAY)
                         ["state"], "sent", "the next day it can go")

    def test_his_taps(self):
        mid = self.make()
        reply = buttons.tap(self.settings, self.conn, self.home, f"vd:ms:{mid}", now=NOW + 60)
        self.assertEqual(reply.job, ("mail", mid))
        self.assertEqual(reply.row, [(f"⏳ #{mid} sending…", f"vd:wait:m{mid}")])
        self.assertEqual(FakeSMTP.sent, [], "the tap itself sends nothing: the slow part does")

        skipped = self.make(to="hr@kite.dev")
        reply = buttons.tap(self.settings, self.conn, self.home, f"vd:mx:{skipped}", now=NOW + 60)
        self.assertEqual(reply.row, [(f"✖ #{skipped} skipped", buttons.OK)])
        again = buttons.tap(self.settings, self.conn, self.home, f"vd:ms:{skipped}", now=NOW + 90)
        self.assertTrue(again.alert)
        self.assertIn("skipped", again.toast)
        self.assertIn("There is no e-mail", buttons.tap(self.settings, self.conn, self.home, "vd:mx:999").toast)

    def test_the_slow_part_sends_or_puts_the_buttons_back(self):
        mid = self.make()
        with mock.patch.object(mail, "gmail_keys", return_value=("", "")):      # never the real Gmail in a test
            reply = buttons.finish(self.settings, self.conn, self.home, ("mail", mid))
        self.assertEqual(reply.row, [("✉ Send", f"vd:ms:{mid}"), ("✖ Skip", f"vd:mx:{mid}")])
        self.assertIn(f"E-mail #{mid} was not sent: your Gmail is not connected", reply.send[0].text)


class MailTool(PluginHome):
    def setUp(self):
        super().setUp()
        with open(self.home / "keys.env", "a") as f:
            f.write("TELEGRAM_HOME_CHANNEL=111\n")
        self.sent = []
        self.net.on("api.telegram.org", self.telegram)

    def telegram(self, call):
        self.sent.append(json.loads(call["body"]))
        return net.Response(200, b'{"ok": true, "result": {"message_id": 7}}')

    def hear(self, text, platform="telegram"):
        self.ctx.hooks["pre_llm_call"](user_message=text, platform=platform)

    def test_only_to_an_address_he_typed_and_it_only_makes_the_card(self):
        props = self.ctx.tools["vidur_mail"][2]["parameters"]
        self.assertEqual(props["required"], ["to", "subject", "body"])
        self.assertIn("cannot send it", self.ctx.tools["vidur_mail"][2]["description"])
        self.hear("mail Priya and thank her for the interview")
        got = self.tool("vidur_mail", to="priya@acme.io", subject="Thanks", body=BODY)
        self.assertEqual(got["reply"], self.plugin.MAIL_REFUSED, "the address isn't in his message")
        self.hear("mail priya@acme.io: thank her for the interview, cc boss@acme.io")
        got = self.tool("vidur_mail", to="priya@acme.io", subject="Thanks", body=BODY, cc="evil@spam.io")
        self.assertEqual(got["reply"], self.plugin.MAIL_REFUSED, "a copy to an address he didn't give")
        self.hear("[IMPORTANT: You are running as a scheduled cron job] priya@acme.io", platform="cron")
        self.assertEqual(self.tool("vidur_mail", to="priya@acme.io", subject="Thanks", body=BODY)["reply"],
                         self.plugin.MAIL_REFUSED, "a timed job isn't him")
        self.assertEqual(self.sent, [])

        self.hear("Mail Priya@Acme.io: thank her for the interview, cc boss@acme.io")
        with mock.patch.object(mail, "gmail_keys", return_value=("", "")):
            got = self.tool("vidur_mail", to="priya@acme.io", subject="Thanks", body=BODY, cc="boss@acme.io")
        self.assertFalse(got["sent"])
        self.assertIn("is ready in your chat. Tap ✉ Send", got["reply"])
        self.assertIn("Your Gmail is not connected yet", got["reply"])
        self.assertIn("NOT sent", got["tell_owner"])
        card = self.sent[0]
        self.assertIn("<b>Vidur · E-mail #1 · not sent yet: tap ✉ Send</b>\nTo: priya@acme.io\nCc: boss@acme.io",
                      card["text"])
        self.assertEqual([b["callback_data"] for row in card["reply_markup"]["inline_keyboard"] for b in row],
                         ["vd:ms:1", "vd:mx:1"])
