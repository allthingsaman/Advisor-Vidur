"""Jobs that get applied to (Vidur 1.5.0): an e-mail from his Gmail with his resume where the ad gives an address, the
rest ready to apply with ✅ Applied and ✖ Skip, and the tracker (/applied, the Sunday review)."""
import re
import smtplib
import tempfile
from pathlib import Path

from vidur import buttons, db
from vidur.scout import apply, jobs, watches
from vidur.settings import check

from .helpers import DAY, NOW, Base, fake_groq, niche_settings, pool
from .test_scout import remotive_job

CARD = """Career card: Riya
Target roles: Forward Deployed Engineer (first choice), Full Stack Developer.
- Built a React and Django dashboard used by 300 store owners; cut page load from 6 seconds to 2.
- Python and Node APIs on AWS for 3 years.
"""
PASSWORD = "abcdSECRETapppass"
ENV = {"GMAIL_ADDRESS": "riya@example.com", "GMAIL_APP_PASSWORD": "abcd SECR ETap ppass"}


def note(company):
    return (f"I would like to apply for this role at {company}. I build full stack products with React and Django, "
            "and my last dashboard was used by 300 store owners. I also write Python APIs on AWS, which fits what "
            "you describe. My resume is attached, and I would be glad to talk.")


class FakeSMTP:
    sent: list = []
    refuse = False

    def __init__(self, host, port, timeout=None):
        self.host, self.port = host, port

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def starttls(self, context=None):
        self.tls = True

    def login(self, user, password):
        if FakeSMTP.refuse:
            raise smtplib.SMTPAuthenticationError(535, f"bad password {password}".encode())
        self.user, self.password = user, password

    def send_message(self, msg):
        FakeSMTP.sent.append(msg)


class Apply(Base):
    def setUp(self):
        super().setUp()
        FakeSMTP.sent, FakeSMTP.refuse = [], False
        self.home = Path(tempfile.mkdtemp())
        (self.home / "cards").mkdir()
        (self.home / "cards" / "job-profile.md").write_text(CARD)
        (self.home / "cards" / "resume.pdf").write_bytes(b"%PDF-1.4 resume")
        self.settings = niche_settings()
        self.settings.data["scout"]["jobs"].update(
            on=True, roles=["forward deployed", "full stack", "backend"], priority=["forward deployed", "full stack"],
            skills=["python", "react", "node", "aws", "django"], places=["remote", "noida"],
            companies={"greenhouse": [], "lever": [], "ashby": []}, fde=False, hn=False,
            apply={"email": True, "per_day": 5, "min_fit": 7, "ready": 4, "resume": "cards/resume.pdf",
                   "sign_off": "Riya\nGitHub: https://github.com/riya"})
        self.fits = {"Forward Deployed Engineer": 9, "Full Stack Developer": 8, "Backend Engineer": 7,
                     "Data Engineer": 3}
        self.notes = {}

    def boards(self, *more):
        self.net.on("remotive.com", body={"jobs": [
            remotive_job(1, "Forward Deployed Engineer", company="Nova",
                         text="python react aws. To apply, send your resume to Hiring@Nova.dev please."),
            remotive_job(2, "Full Stack Developer", company="Kite", text="react node django"),
            remotive_job(3, "Data Engineer", company="Lumen", text="python react aws django"),
            *more]})
        self.net.on("himalayas.app", body={"jobs": []})
        self.net.on("remoteok.com", body=[{"legal": ""}])

    def ai(self, system, prompt):
        out = []
        for n, title, company in re.findall(r"JOB (\d+): (.+?) · (.+?) ·", prompt):
            out.append({"n": int(n), "fit": self.fits.get(title, 5), "why": f"{title} with React and Python",
                        "note": self.notes.get(company, note(company)),
                        "stress": ["The dashboard for 300 store owners.", "Python APIs on AWS"]})
        return {"jobs": out}

    def go(self, env=None, now=NOW):
        asked = fake_groq(self.net, self.ai)
        text, keys, items = apply.run(self.settings, self.conn, pool(self.conn), self.home, now, set(),
                                      environ=ENV if env is None else env, smtp=FakeSMTP)
        self.asked = asked
        return text, keys, items

    def apps(self):
        return {r["company"]: dict(r) for r in self.conn.execute("SELECT * FROM job_apps")}

    # --- the parts ---

    def test_the_address_to_apply_to(self):
        self.assertEqual(apply.apply_email({"text": "Send your CV to jobs@acme.io today."}), "jobs@acme.io")
        self.assertEqual(apply.apply_email({"text": "Questions? press@acme.io. Apply: careers@acme.io"}),
                         "careers@acme.io")
        for text in ("Contact noreply@acme.io to apply", "Apply at jobs@greenhouse.io", "Our office: hi@acme.io",
                     "Do not email your resume to jobs@acme.io; use the form.", ""):
            self.assertEqual(apply.apply_email({"text": text}), "", text)

    def test_a_note_is_checked(self):
        self.assertEqual(apply.check_note(note("Nova"), CARD), "")
        self.assertIn("numbers not in his card", apply.check_note(note("Nova").replace("300", "5000"), CARD))
        self.assertIn("characters", apply.check_note("I want this job.", CARD))
        self.assertIn("long dash", apply.check_note(note("Nova").replace(". I also", " — I also"), CARD))
        self.assertIn("link", apply.check_note(note("Nova") + " https://riya.dev", CARD))
        self.assertIn("generated", apply.check_note(note("Nova").replace("I also write", "I have deep expertise in"), CARD))

    def test_the_card_never_carries_his_contacts(self):
        self.boards()
        self.go()
        prompt = "".join(m["content"] for m in self.asked[0]["messages"])
        self.assertIn("Built a React and Django dashboard", prompt)
        self.assertNotIn("riya@example.com", prompt)
        self.assertNotIn("github.com/riya", prompt, "the sign-off goes in the e-mail, not to the AI")

    # --- the run ---

    def test_it_applies_by_email_where_the_ad_allows_and_lists_the_rest(self):
        self.boards()
        text, keys, items = self.go()
        self.assertEqual(len(FakeSMTP.sent), 1)
        msg = FakeSMTP.sent[0]
        self.assertEqual(msg["To"], "hiring@nova.dev")
        self.assertEqual(msg["Subject"], "Application for Forward Deployed Engineer | Riya")
        self.assertIn("riya@example.com", msg["From"])
        body = msg.get_body(("plain",)).get_content()
        self.assertTrue(body.startswith("Hello Nova team,\n\nI would like to apply"), body)
        self.assertIn("Best regards,\nRiya\nGitHub: https://github.com/riya", body)
        files = [p.get_filename() for p in msg.iter_attachments()]
        self.assertEqual(files, ["Riya - Resume.pdf"])

        self.assertIn("APPLIED FOR YOU BY E-MAIL (1)", text)
        self.assertIn("1. Forward Deployed Engineer · Nova", text)
        self.assertIn("fit 9/10\n• Sent to hiring@nova.dev", text)
        self.assertIn("READY FOR YOU (1)", text)
        self.assertIn("2. Full Stack Developer · Kite · fit 8/10", text)
        self.assertIn("Note to send: I would like to apply for this role at Kite.", text)
        self.assertIn("Bring up: The dashboard for 300 store owners; Python APIs on AWS", text)
        self.assertNotIn("Data Engineer", text, "fit 3: not worth his time")
        self.assertNotIn(PASSWORD, text)

        apps = self.apps()
        self.assertEqual((apps["Nova"]["how"], apps["Nova"]["state"], apps["Nova"]["applied_at"]),
                         ("email", "applied", NOW))
        self.assertEqual((apps["Kite"]["how"], apps["Kite"]["state"]), ("card", "ready"))
        self.assertNotIn("Lumen", apps)
        self.assertEqual(items, [{"n": 2, "app": apps["Kite"]["id"]}])
        self.assertEqual(len(keys), 3)

    def test_laid_out_for_the_phone(self):
        self.boards(remotive_job(4, "Backend Engineer", company="Orbit", text="python django aws node"))
        text, _, _ = self.go(env={})
        self.assertIn("/forward-deployed\n\n2. ", text.replace("https://remotive.example/1", "/forward-deployed"),
                      "a blank line between jobs")
        self.assertNotIn("\n   ", text, "no indents")
        self.assertIn("\n• Why: ", text)
        card = buttons.jobs_card(self.conn, text)
        self.assertIn("READY FOR YOU (3): open the link, apply, then tap ✅ Applied", card.bold)
        self.assertIn("1. Forward Deployed Engineer · Nova · fit 9/10", card.bold)
        self.assertFalse(any(b.startswith("•") for b in card.bold))
        shown = buttons.html_lines(text, card.bold)
        self.assertIn("<b>1. Forward Deployed Engineer · Nova · fit 9/10</b>", shown)
        self.assertIn("\n• Why: Forward Deployed Engineer with React and Python\n", shown)
        self.assertEqual(card.plain(), text, "the old way (through Hermes) has no tags")

    def test_first_choice_roles_come_first(self):
        cfg = self.settings.get("scout.jobs")
        job = lambda title: {"title": title, "text": "python react aws", "place": "Worldwide", "remote": True,  # noqa
                             "at": NOW - DAY}
        fde = jobs.match(job("Forward-Deployed Engineer"), cfg, NOW)
        fs = jobs.match(job("Full Stack Developer"), cfg, NOW)
        be = jobs.match(job("Backend Engineer"), cfg, NOW)
        self.assertGreater(fde["score"], fs["score"])
        self.assertGreater(fs["score"], be["score"])

    def test_on_the_same_fit_his_first_choice_comes_first(self):
        self.fits["Forward Deployed Engineer"] = 8
        self.boards()
        text, _, _ = self.go(env={})
        self.assertLess(text.index("Forward Deployed Engineer · Nova"), text.index("Full Stack Developer · Kite"))

    def test_a_note_with_a_made_up_number_is_never_sent(self):
        self.boards()
        self.notes["Nova"] = note("Nova").replace("300 store owners", "12000 store owners")
        text, _, _ = self.go()
        self.assertEqual(FakeSMTP.sent, [])
        self.assertIn("Forward Deployed Engineer · Nova", text, "it comes to him to apply himself")
        self.assertIn("Apply by e-mail: hiring@nova.dev", text)
        self.assertNotIn("12000", text)

    def test_at_most_per_day_and_one_company_once(self):
        self.settings.data["scout"]["jobs"]["apply"]["per_day"] = 1
        self.boards(remotive_job(4, "Backend Engineer", company="Orbit",
                                 text="python django aws. Apply by mail: jobs@orbit.dev"))
        text, _, _ = self.go()
        self.assertEqual([m["To"] for m in FakeSMTP.sent], ["hiring@nova.dev"])
        self.assertIn("Apply by e-mail: jobs@orbit.dev", text)

        self.boards(remotive_job(5, "Full Stack Engineer", company="Nova",
                                 text="react node. Send your resume to hiring@nova.dev"))
        self.go(now=NOW + 2 * DAY)
        self.assertEqual(len(FakeSMTP.sent), 1, "Nova had an application 2 days ago")

    def test_gmail_refusing_puts_the_job_in_his_list(self):
        FakeSMTP.refuse = True
        self.boards()
        text, _, items = self.go()
        self.assertIn("E-mail not sent, so it is in the list above for you", text)
        self.assertIn("1. Forward Deployed Engineer · Nova", text)
        self.assertNotIn(PASSWORD, text)
        self.assertNotIn("SECRETapp", text)
        app = self.apps()["Nova"]
        self.assertEqual((app["state"], app["how"]), ("ready", "card"))
        self.assertIn("Gmail refused it", app["error"])
        self.assertEqual(len(items), 2)

    def test_without_the_gmail_keys_it_says_how_to_turn_it_on(self):
        self.boards()
        text, _, _ = self.go(env={})
        self.assertEqual(FakeSMTP.sent, [])
        self.assertIn("E-mail applications are off", text)
        self.assertIn("1. Forward Deployed Engineer · Nova", text)

    def test_off_by_default(self):
        self.settings.data["scout"]["jobs"]["apply"] = {}
        self.boards()
        self.go()
        self.assertEqual(FakeSMTP.sent, [])

    def test_a_job_is_never_shown_or_sent_twice(self):
        self.boards()
        self.go()
        text, _, items = self.go(now=NOW + 3600)
        self.assertEqual(len(FakeSMTP.sent), 1)
        self.assertEqual(items, [])
        self.assertIn("No new job has fit", text)

    # --- his taps and the tracker ---

    def test_his_taps_and_the_list_of_applications(self):
        self.boards()
        self.settings.data["scout"]["jobs"]["apply"]["email"] = False    # the watch's way uses the real Gmail
        fake_groq(self.net, self.ai)
        text, new = watches.run(self.settings, self.conn, pool(self.conn), self.home, watches.get(
            self.settings, self.conn, "jobs"), NOW)
        card = buttons.jobs_card(self.conn, text)
        self.assertEqual(len(card.keys), 2, "the two ready jobs have buttons")
        (applied_label, applied), (skip_label, skipped) = card.keys[0]
        self.assertTrue(applied_label.startswith("✅ Applied #"))
        self.assertTrue(skip_label.startswith("✖ Skip #"))

        reply = buttons.tap(self.settings, self.conn, self.home, applied, now=NOW + 60)
        self.assertIn("Noted: you applied to", reply.toast)
        self.assertTrue(reply.row[0][0].startswith("✅ Applied"))
        again = buttons.tap(self.settings, self.conn, self.home, skipped, now=NOW + 90)
        self.assertIn("Noted", again.toast, "applied stays applied")
        self.assertIn("no longer", buttons.tap(self.settings, self.conn, self.home, "vd:ja:9999", now=NOW).toast)

        listing = apply.applied_text(self.settings, self.conn, now=NOW + 120)
        self.assertIn("Your job applications (last 14 days):", listing)
        self.assertIn("by you", listing)
        self.assertEqual(apply.week_lines(self.conn, NOW - DAY, NOW + DAY)[0][:12], "Applied to 1")

    def test_skip(self):
        self.boards()
        _, _, items = self.go(env={})
        app = items[0]["app"]
        reply = buttons.tap(self.settings, self.conn, self.home, f"vd:jx:{app}", now=NOW + 60)
        self.assertIn("Skipped:", reply.toast)
        self.assertEqual(self.conn.execute("SELECT state FROM job_apps WHERE id = ?", (app,)).fetchone()[0], "skipped")
        self.assertIn("skipped: 1", apply.week_lines(self.conn, NOW - DAY, NOW + DAY)[0])

    def test_the_settings_are_checked(self):
        bad = {"scout": {"jobs": {"priority": "forward deployed",
                                  "apply": {"email": "yes", "per_day": 50, "resume": "/etc/passwd"}}}}
        problems = "\n".join(check(bad))
        self.assertIn("scout.jobs.priority must be a list", problems)
        self.assertIn("scout.jobs.apply.email must be true or false", problems)
        self.assertIn("scout.jobs.apply.per_day must be a number from 0 to 20", problems)
        self.assertIn("scout.jobs.apply.resume must be a file inside", problems)


class FollowUps(Apply):
    """1.7.0: a follow-up card at 7–10 days and at 14–21, "likely closed" when the posting is gone, "closed – no reply"
    after 28 days, and his 💬 Got a reply."""

    def start(self):
        from vidur.scout import followup
        self.f = followup
        self.boards(remotive_job(4, "Backend Engineer", company="Orbit", text="python django. To apply, email your "
                                 "resume to jobs@orbit.dev. Please do not follow up on your application."))
        _, _, items = self.go()
        buttons.tap(self.settings, self.conn, self.home, f"vd:ja:{items[0]['app']}", now=NOW + 60)   # Kite, by him
        self.net.on("remotive.example/", body="<html>open</html>")
        return self.apps()

    def test_the_rounds_his_reply_and_closing(self):
        apps = self.start()
        self.assertEqual((apps["Nova"]["how"], apps["Kite"]["how"], apps["Orbit"]["no_follow"]), ("email", "card", 1))
        self.assertEqual(self.f.run(self.settings, self.conn, self.home, NOW + 3 * DAY), [], "too early")

        cards = self.f.run(self.settings, self.conn, self.home, NOW + 8 * DAY)
        self.assertEqual(len(cards), 2, "Orbit's ad asked not to be followed up")
        nova, kite = cards
        self.assertTrue(nova.text.startswith("Vidur · Follow up? · Forward Deployed Engineer · Nova\nYou applied by "
                                             "e-mail on Sun 10 Jan (8 days ago)"), nova.text)
        self.assertIn("To: hiring@nova.dev\nSubject: Re: Application for Forward Deployed Engineer", nova.text)
        self.assertIn("I applied for the Forward Deployed Engineer role on 10 Jan and wanted to follow up.", nova.text)
        mid = self.conn.execute("SELECT follow_mail FROM job_apps WHERE id = ?", (apps["Nova"]["id"],)).fetchone()[0]
        self.assertEqual(nova.keys, [[("✉ Send", f"vd:ms:{mid}"), ("✖ Skip", f"vd:mx:{mid}"),
                                      ("💬 Got a reply", f"vd:jr:{apps['Nova']['id']}")]])
        self.assertIn("If you know the recruiter or the hiring manager, send them this", kite.text)
        self.assertEqual(kite.keys, [[("💬 Got a reply", f"vd:jr:{apps['Kite']['id']}"),
                                      ("✖ Skip", f"vd:jn:{apps['Kite']['id']}")]])
        self.assertEqual(self.f.run(self.settings, self.conn, self.home, NOW + 8 * DAY + 60), [], "once a round")
        self.assertEqual(FakeSMTP.sent[-1]["To"], "jobs@orbit.dev", "nothing was sent by the follow-ups")

        from vidur import mail
        mail.send(self.settings, self.conn, self.home, mid, now=NOW + 8 * DAY, environ=ENV, smtp=FakeSMTP)
        self.assertEqual((FakeSMTP.sent[-1]["To"], FakeSMTP.sent[-1]["Subject"]),
                         ("hiring@nova.dev", "Re: Application for Forward Deployed Engineer | Riya"))
        self.assertIn("OK, no follow-up", buttons.tap(self.settings, self.conn, self.home,
                                                     f"vd:jn:{apps['Kite']['id']}", now=NOW + 9 * DAY).toast)
        got = buttons.tap(self.settings, self.conn, self.home, f"vd:jr:{apps['Kite']['id']}", now=NOW + 9 * DAY)
        self.assertEqual((got.toast[:12], got.row), ("Noted: Full ", [("💬 Reply noted", buttons.OK)]))

        second = self.f.run(self.settings, self.conn, self.home, NOW + 15 * DAY)
        self.assertEqual(len(second), 1, "Kite replied: no more for it")
        self.assertIn("If the role has been filled, a one-line reply would help me a lot.", second[0].text)
        self.assertIn("This is the last follow-up Vidur suggests for it.", second[0].text)
        self.assertEqual(self.f.run(self.settings, self.conn, self.home, NOW + 21 * DAY), [])

        end = self.f.run(self.settings, self.conn, self.home, NOW + 29 * DAY)
        self.assertEqual(len(end), 1)
        self.assertIn("Closed with no reply after 4 weeks:\n• Forward Deployed Engineer · Nova\n"
                      "• Backend Engineer · Orbit", end[0].text)
        listing = apply.applied_text(self.settings, self.conn, now=NOW + 29 * DAY, days=40)
        self.assertIn(f"{apps['Kite']['id']}. Full Stack Developer · Kite\n• Sun 10 Jan, by you · 💬 replied", listing)
        self.assertIn("by e-mail to hiring@nova.dev · closed – no reply", listing)
        self.assertIn("Replies (last 90 days): 1 of 3 (33%). By source: Remotive 1 of 3", listing)
        self.assertIn("replies: 1", apply.week_lines(self.conn, NOW, NOW + 10 * DAY)[0])

    def test_a_posting_that_is_gone_and_the_reply_command(self):
        apps = self.start()
        self.net.on("remotive.example/2", status=410, body="gone")
        cards = self.f.run(self.settings, self.conn, self.home, NOW + 8 * DAY)
        self.assertEqual(len(cards), 2, "Nova's card, then the note")
        self.assertIn("Likely closed (the posting is gone, so no follow-up):\n• Full Stack Developer · Kite",
                      cards[-1].text)
        self.assertEqual(apply.reply_command(self.settings, self.conn, "reply 999"),
                         "There is no application number 999. List: /applied")
        self.assertIn("Say it like this", apply.reply_command(self.settings, self.conn, "reply soon"))
        got = apply.reply_command(self.settings, self.conn, f"reply #{apps['Nova']['id']}", now=NOW + 9 * DAY)
        self.assertEqual(got, "Noted: Forward Deployed Engineer · Nova replied. No more follow-ups for it.")
        self.assertEqual(self.conn.execute("SELECT state FROM mails ORDER BY id DESC").fetchone()[0], "skipped",
                         "the follow-up e-mail that waited is dropped")

    def test_which_boards_say_a_job_is_gone(self):
        from vidur.scout import followup
        row = lambda key, url="": {"key": key, "url": url}                       # noqa: E731
        self.net.on("boards-api.greenhouse.io/v1/boards/acme/jobs/7", status=404, body="{}")
        self.net.on("api.lever.co/v0/postings/kite/ab-1", body="{}")
        self.net.on("api.ashbyhq.com/posting-api/job-board/nova", body={"jobs": [{"id": "x1"}]})
        self.assertIs(followup.gone(row("acme (Greenhouse):7")), True)
        self.assertIs(followup.gone(row("kite (Lever):ab-1")), False)
        cache = {}
        self.assertIs(followup.gone(row("nova (Ashby):x1"), cache), False)
        self.assertIs(followup.gone(row("nova (Ashby):x2"), cache), True)
        self.assertEqual(len(self.net.urls("ashbyhq")), 1, "one board list for all its jobs")
        self.assertIsNone(followup.gone(row("HN Who is hiring:5", "https://news.ycombinator.com/item?id=5")))
        def timeout(call):
            raise TimeoutError("timed out")
        self.net.on("down.example", answer=timeout)
        self.assertIsNone(followup.gone(row("Remote OK:9", "https://down.example/9")), "no answer: can't tell")
        self.assertEqual(followup.family("acme (Greenhouse)"), "Greenhouse boards")


class Layout(Base):
    def test_the_table(self):
        cols = [r[1] for r in self.conn.execute("PRAGMA table_info(job_apps)")]
        for c in ("key", "fit", "note", "how", "sent_to", "state", "applied_at"):
            self.assertIn(c, cols)
        self.assertGreaterEqual(len(db.MIGRATIONS), 18)
