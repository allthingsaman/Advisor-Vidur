"""Step 4, the LinkedIn publisher: the sign-in, posting with a picture, timed posts, results, the work log, the
picture card and the writer's checks. LinkedIn and the AI are pretend; nothing here reaches the internet."""
import datetime as dt
import json
import subprocess
import shutil
import tempfile
from pathlib import Path

from vidur import db, net, report, worklog
from vidur.publish import card, drafts, linkedin, writer

from .helpers import DAY, NOW, Base, fake_groq, niche_settings, pool

ENV = {"LINKEDIN_CLIENT_ID": "cid-123", "LINKEDIN_CLIENT_SECRET": "li-secret-xyz"}


class LinkedInBase(Base):
    def setUp(self):
        super().setUp()
        self.s = niche_settings()
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: shutil.rmtree(self.tmp))

    def sign_in(self, now=NOW):
        said = []

        def ask(prompt):
            url = next(x for x in said if "oauth/v2/authorization" in x).strip()
            state = dict(p.split("=", 1) for p in url.split("?", 1)[1].split("&"))["state"]
            return f"https://localhost/vidur/?code=CODE9&state={state}"
        self.net.on("linkedin.com/oauth/v2/accessToken", body={"access_token": "LI-tok", "expires_in": 60 * DAY})
        self.net.on("api.linkedin.com/v2/userinfo", body={"sub": "abc123", "name": "Riya Sharma"})
        return linkedin.connect(self.s, self.conn, None, ask=ask, say=said.append, now=now, environ=ENV), said

    def fake_linkedin(self, status=201):
        posted = []
        self.net.on("rest/images?action=initializeUpload", body={"value": {
            "uploadUrl": "https://www.linkedin.com/dms-uploads/up1", "image": "urn:li:image:C4E"}})
        self.net.on("dms-uploads/up1", status=201)

        def posts(call):
            posted.append({"body": json.loads(call["body"]), "headers": call["headers"]})
            if status != 201:
                return net.Response(status, b'{"message": "Not allowed"}')
            return net.Response(201, b"", {"x-restli-id": "urn:li:share:7001"})
        self.net.on("api.linkedin.com/rest/posts", posts)
        return posted


class SignInAndPost(LinkedInBase):
    def test_sign_in_keeps_the_pass_only_in_the_store_and_reminds_before_it_runs_out(self):
        got, said = self.sign_in()
        self.assertEqual((got["sub"], got["name"]), ("abc123", "Riya Sharma"))
        self.assertEqual(self.passes.data, {"linkedin": "LI-tok"})
        self.assertNotIn("LI-tok", json.dumps(linkedin.account(self.conn)))
        self.assertFalse(any("LI-tok" in x or "li-secret" in x for x in said), "no pass or secret on screen")
        auth = next(x for x in said if "oauth/v2/authorization" in x)
        self.assertIn("scope=openid+profile+w_member_social", auth, "who he is and posting; nothing that reads")
        self.assertIn(b"code=CODE9", self.net.calls[0]["body"])
        self.assertEqual(linkedin.days_left(self.conn, NOW), 60)
        self.assertIsNone(linkedin.reminder(self.conn, NOW))
        self.assertIn("runs out in 10 days", linkedin.reminder(self.conn, NOW + 50 * DAY))
        self.assertIn("has run out", linkedin.reminder(self.conn, NOW + 61 * DAY))
        for bad in ("https://localhost/vidur/?code=X&state=wrong", "https://localhost/vidur/?error=user_cancelled"
                    "&error_description=Cancelled&state=right", "https://localhost/vidur/?state=right"):
            with self.assertRaises(linkedin.LinkedInError):
                linkedin.code_from(bad, "right")
        with self.assertRaises(linkedin.LinkedInError):
            linkedin.app(self.s, {})
        self.assertTrue(linkedin.remove(self.conn, None))
        self.assertEqual(self.passes.data, {})
        self.assertIsNone(linkedin.account(self.conn))

    def test_little_text_makes_real_hashtags_and_shows_the_rest_as_typed(self):
        self.assertEqual(linkedin.little_text("Hi (me) #Clip_Karo a_b"),
                         "Hi \\(me\\) {hashtag|\\#|Clip\\_Karo} a\\_b")
        self.assertEqual(linkedin.little_text("C# and x#y"), "C\\# and x\\#y", "only a # that starts a word is a tag")

    def test_a_post_with_a_picture(self):
        self.sign_in()
        posted = self.fake_linkedin()
        pic = self.tmp / "card.png"
        pic.write_bytes(b"\x89PNG fake")
        got = linkedin.post(self.s, self.conn, None, "Built it. #ClipKaro", str(pic), now=NOW)
        self.assertEqual(got, {"id": "urn:li:share:7001", "link": "https://www.linkedin.com/feed/update/urn:li:share:7001/"})
        body, headers = posted[0]["body"], posted[0]["headers"]
        self.assertEqual(body["author"], "urn:li:person:abc123")
        self.assertEqual(body["commentary"], "Built it. {hashtag|\\#|ClipKaro}")
        self.assertEqual(body["content"]["media"]["id"], "urn:li:image:C4E")
        self.assertEqual((body["visibility"], body["lifecycleState"]), ("PUBLIC", "PUBLISHED"))
        self.assertEqual(headers["LinkedIn-Version"], "202609")
        upload = next(c for c in self.net.calls if "dms-uploads" in c["url"])
        self.assertEqual((upload["method"], upload["body"]), ("PUT", b"\x89PNG fake"))

    def test_what_stops_a_post(self):
        with self.assertRaises(linkedin.LinkedInError) as e:
            linkedin.post(self.s, self.conn, None, "x", now=NOW)
        self.assertIn("isn't connected", str(e.exception))
        self.sign_in()
        with self.assertRaises(linkedin.LinkedInError) as e:
            linkedin.post(self.s, self.conn, None, "x", now=NOW + 61 * DAY)
        self.assertIn("ran out", str(e.exception))
        with self.assertRaises(linkedin.LinkedInError):
            linkedin.post(self.s, self.conn, None, "x" * 3001, now=NOW)
        with self.assertRaises(linkedin.LinkedInError) as e:
            linkedin.post(self.s, self.conn, None, "x", str(self.tmp / "gone.png"), now=NOW)
        self.assertIn("missing", str(e.exception))
        self.fake_linkedin(status=401)
        with self.assertRaises(linkedin.LinkedInError) as e:
            linkedin.post(self.s, self.conn, None, "x", now=NOW)
        self.assertIn("sign in again", str(e.exception))
        self.assertNotIn("LI-tok", str(e.exception))


class TimedPostsAndResults(LinkedInBase):
    def add(self, text="Mera LinkedIn post", **kw):
        n = drafts.add(self.conn, text, made_by="vidur", target="linkedin", now=NOW, **kw)
        drafts.show(self.conn, n, now=NOW)
        return n

    def test_post_at_a_time_goes_out_once_when_its_time_comes(self):
        sent = []
        send = lambda text: sent.append(text) or {"id": "urn:li:share:9", "link": "https://lnkd/9"}   # noqa: E731
        n = self.add()
        reply = drafts.post(self.conn, self.s, n, when="5pm", now=NOW)
        self.assertIn("goes out on Sun 10 Jan, 5:00 PM (LinkedIn, your profile)", reply)
        at = drafts.get(self.conn, n)["scheduled_at"]
        self.assertEqual(dt.datetime.fromtimestamp(at, self.s.tz).strftime("%Y-%m-%d %H:%M"), "2027-01-10 17:00")
        self.assertIn("Goes out on Sun 10 Jan, 5:00 PM", drafts.framed(drafts.get(self.conn, n), tz=self.s.tz))
        self.assertEqual(drafts.publish_due(self.s, self.conn, None, now=at - 60, send=send), [])
        out = drafts.publish_due(self.s, self.conn, None, now=at + 60, send=send)
        self.assertEqual(len(out), 1)
        self.assertIn(f"Posted draft #{n}. https://lnkd/9", out[0])
        self.assertIn("first comment", out[0])
        self.assertEqual(drafts.publish_due(self.s, self.conn, None, now=at + 400, send=send), [])
        self.assertEqual(sent, ["Mera LinkedIn post"], "once")

    def test_a_timed_draft_that_changed_fails_once_and_is_not_tried_again(self):
        n = self.add()
        drafts.post(self.conn, self.s, n, when="kal 10am", now=NOW)
        self.conn.execute("UPDATE drafts SET text = 'badla' WHERE id = ?", (n,))
        out = drafts.publish_due(self.s, self.conn, None, now=NOW + 2 * DAY, send=lambda t: {"id": "x"})
        self.assertIn("changed after you saw it", out[0])
        self.assertEqual(drafts.get(self.conn, n)["state"], "failed")
        self.assertEqual(drafts.publish_due(self.s, self.conn, None, now=NOW + 2 * DAY + 300), [])

    def test_a_fault_nobody_planned_for_never_stops_the_drafts_after_it(self):
        """25-26 Dec 2026: one post's upload ran past its time, and that one error ended every run for a day."""
        a, b, c = self.add("Pehla"), self.add("Doosra"), self.add("Teesra")
        for n in (a, b, c):
            drafts.post(self.conn, self.s, n, when="5pm", now=NOW)
        at = drafts.get(self.conn, a)["scheduled_at"]

        def send(text):
            if text == "Pehla":
                raise subprocess.TimeoutExpired("git push", 120)
            if text == "Doosra":
                raise KeyError("id")
            return {"id": "x", "link": "https://lnkd/x"}
        out = drafts.publish_due(self.s, self.conn, None, now=at + 60, send=send)
        self.assertEqual(drafts.get(self.conn, c)["state"], "posted", "the last one goes out")
        first, second = drafts.get(self.conn, a), drafts.get(self.conn, b)
        self.assertEqual((first["state"], first["scheduled_at"]), ("scheduled", at + 660), "a time-out: tried again")
        self.assertEqual(second["state"], "failed", "a fault that would only repeat is not")
        self.assertEqual(len(out), 2)
        self.assertIn(f"Draft #{b} was NOT posted. KeyError", out[0])

    def test_a_fault_after_the_post_is_out_never_posts_it_twice(self):
        n = self.add()
        drafts.post(self.conn, self.s, n, when="5pm", now=NOW)
        at = drafts.get(self.conn, n)["scheduled_at"]
        sent = []

        def send(text):
            sent.append(text)
            return {"id": "x", "link": "https://lnkd/x"}
        real = drafts.retries
        drafts.retries = lambda conn: (_ for _ in ()).throw(OSError("disk"))
        try:
            out = drafts.publish_due(self.s, self.conn, None, now=at + 60, send=send)
        finally:
            drafts.retries = real
        self.assertIn(f"Post #{n} is out, but a step after it failed: OSError", out[0])
        self.assertEqual(drafts.publish_due(self.s, self.conn, None, now=at + 400, send=send), [])
        self.assertEqual(sent, ["Mera LinkedIn post"])

    def test_times_it_reads_and_ones_it_wont_guess(self):
        tz = self.s.tz
        when = lambda t: dt.datetime.fromtimestamp(drafts.parse_when(t, NOW, tz), tz).strftime("%d %H:%M")  # noqa
        self.assertEqual([when(t) for t in ("5pm", "17:30", "kal 10am", "tomorrow 9:15am", "6am")],
                         ["10 17:00", "10 17:30", "11 10:00", "11 09:15", "11 06:00"], "a time gone today is tomorrow")
        self.assertIsNone(drafts.parse_when("5", NOW, tz), "5 AM or 5 PM? It asks")
        n = self.add()
        with self.assertRaises(drafts.DraftError):
            drafts.post(self.conn, self.s, n, when="sham ko", now=NOW)
        self.assertEqual(drafts.get(self.conn, n)["state"], "shown")

    def test_the_post_now_path_goes_through_linkedin(self):
        self.sign_in()
        self.fake_linkedin()
        n = self.add("Live now #ClipKaro")
        reply = drafts.post(self.conn, self.s, n, home=None)
        self.assertIn("https://www.linkedin.com/feed/update/urn:li:share:7001/", reply)
        self.assertIn(f"/result {n}", reply)
        self.fake_linkedin(status=403)
        m = self.add("Second one")
        with self.assertRaises(drafts.DraftError) as e:
            drafts.post(self.conn, self.s, m, home=None)
        self.assertIn("NOT posted", str(e.exception))
        self.assertEqual(drafts.get(self.conn, m)["state"], "failed")

    def test_results_are_asked_for_then_saved(self):
        n = self.add()
        drafts.post(self.conn, self.s, n, send=lambda t: {"id": "urn:li:share:1"}, now=NOW)
        self.assertEqual(drafts.asking_results(self.conn, NOW + DAY), [], "not before 2 days")
        self.assertEqual([d["id"] for d in drafts.asking_results(self.conn, NOW + 3 * DAY)], [n])
        lines = report.linkedin_lines(self.conn, NOW + 3 * DAY)
        self.assertIn(f"Send the numbers for LinkedIn post #{n} (3 days old)", lines[0])
        self.assertIn("Saved for draft", drafts.record_result(self.conn, n, "1.2k views, 35 likes 4 comments 2 reposts",
                                                              now=NOW + 3 * DAY))
        got = json.loads(drafts.get(self.conn, n)["results"])
        self.assertEqual(got, {"views": 1200, "likes": 35, "comments": 4, "reposts": 2, "after_days": 3.0})
        self.assertEqual(drafts.asking_results(self.conn, NOW + 4 * DAY), [])
        with self.assertRaises(drafts.DraftError):
            drafts.record_result(self.conn, n, "bahut accha gaya")
        m = self.add("Not posted")
        with self.assertRaises(drafts.DraftError):
            drafts.record_result(self.conn, m, "100 views")

    def test_a_picture_and_the_checks_show_with_the_draft(self):
        n = self.add(checks=["long dashes (use full stops)"])
        shown = drafts.framed(drafts.get(self.conn, n), tz=self.s.tz)
        self.assertIn(f"No picture yet: send a screenshot, then /photo {n}", shown)
        self.assertIn("Check before posting: long dashes (use full stops)", shown)
        self.assertIn(f"/post {n} 5pm", shown)
        pic = self.tmp / "shot.png"
        pic.write_bytes(b"png")
        drafts.attach(self.conn, n, str(pic))
        self.assertIn("Picture: shot.png", drafts.framed(drafts.get(self.conn, n)))
        self.assertEqual(drafts.media_line(None, drafts.get(self.conn, n)), f"\nMEDIA:{pic}")
        drafts.post(self.conn, self.s, n, send=lambda t: {"id": "x"}, now=NOW)
        with self.assertRaises(drafts.DraftError):
            drafts.attach(self.conn, n, str(pic))


class WorkLog(LinkedInBase):
    def test_notes_by_hand_and_from_git(self):
        day = dt.date(2027, 1, 9)
        worklog.add(self.tmp, "ClipKaro: round logos for every brand", day)
        worklog.add(self.tmp, "ClipKaro: round logos for every brand", day)
        worklog.add(self.tmp, "a note with no project", day)
        got = worklog.read(self.tmp)
        self.assertEqual(sorted((e["project"], e["lines"]) for e in got),
                         [("ClipKaro", ["round logos for every brand"]), ("General", ["a note with no project"])])
        self.assertEqual(oct((self.tmp / worklog.FILE).stat().st_mode & 0o777), "0o600")
        folder = self.tmp / "work"
        (folder / "ClipKaro" / ".git").mkdir(parents=True)
        (folder / "notes").mkdir()
        long = "v2.18: brand folders, one for every channel you post to. " + "word " * 80

        class Done:
            returncode, stdout = 0, f"2027-01-09\tv2.17: logos\n2027-01-09\tMerge branch 'x'\n2027-01-08\t{long}\n"
        runs = []
        found = worklog.scan(folder, 7, run=lambda cmd, **kw: runs.append(cmd) or Done())
        self.assertEqual(len(runs), 1, "only the git folders are read")
        self.assertEqual(found, [{"day": "2027-01-09", "project": "ClipKaro", "lines": ["v2.17: logos"]},
                                 {"day": "2027-01-08", "project": "ClipKaro",
                                  "lines": ["v2.18: brand folders, one for every channel you post to."]}])
        worklog.write(self.tmp, worklog.merge(worklog.read(self.tmp), found))
        self.assertEqual([e["lines"] for e in worklog.read(self.tmp) if e["day"] == "2027-01-09" and
                          e["project"] == "ClipKaro"], [["round logos for every brand", "v2.17: logos"]])
        self.assertEqual(len(worklog.recent(self.tmp, dt.date(2027, 1, 30), 14)), 0)
        self.assertTrue(worklog.short("x " * 200).endswith(" …"))


class PictureCard(LinkedInBase):
    def test_the_card_is_drawn_square_with_its_words(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("no Pillow in this Python")
        out = self.tmp / "out" / "c.png"
        got = card.render(self.s, {"big": "ClipKaro 2.17 rounds every logo", "small": "A plain line.",
                                   "footer": "Riya · ClipKaro", "out": str(out)})
        self.assertEqual(got, str(out))
        with Image.open(out) as img:
            self.assertEqual(img.size, (1200, 1200))


CLEAN = ("ClipKaro 2.17 rounds the corners of a square logo by itself.\n\n"
         + "I made it because my own logos looked odd on the clips. A logo with its own background now gets a clean "
           "circle, and a logo with see-through corners keeps its shape.\n\n" * 5
         + "Try it on your own channel and tell me what breaks.\n\n#ClipKaro #OpenSource")


class Writer(LinkedInBase):
    def setUp(self):
        super().setUp()
        self.s.data["ai"]["checker"] = {"service": "groq", "model": "openai/gpt-oss-120b"}
        self.s.data["linkedin"]["card_python"] = str(self.tmp / "no-python")
        (self.tmp / "cards").mkdir()
        (self.tmp / "cards" / "linkedin-voice.md").write_text("# Voice\nShort lines.\n## How this card improves\nNOTES")
        (self.tmp / "cards" / "profile.md").write_text("# Profile\nRiya builds tools for creators.\n")
        today = dt.datetime.fromtimestamp(NOW, self.s.tz).date()
        worklog.add(self.tmp, "ClipKaro: v2.17 (round logos): a square logo gets round corners", today)

    def test_the_check_catches_what_sounds_generated_or_made_up(self):
        bad = ("Introducing ClipKaro! I'm thrilled — it's not just fast, but smart.\n🚀 It saved 40 hours.\n"
               "Thanks to Rohit Bhai. See https://x.com/a #a #b #c #d [number?]")
        found = " | ".join(writer.check(bad, "MATERIAL: 2.17"))
        for part in ("thrilled", "Introducing", "not just … but", "long dashes", "emoji at the start", "4 hashtags",
                     "a link", "characters", "numbers not in your material: 40", "a name not in your material: Rohit",
                     "1 gap(s) for you to fill: [number?]"):
            self.assertIn(part, found)
        self.assertEqual(writer.check(CLEAN, "v2.17 (round logos)"), [], "a plain post passes")
        self.assertEqual(writer.tidy("breaks \u2013 tell me\u2014now, no\u2011break\u00a0here "), "breaks, tell me, now, no-break here")
        self.assertEqual(writer.check(CLEAN.replace("Try it", "Thank you Asha for testing it. Try it"),
                                      "v2.17 Asha tested it")[:1], [], "a name from the material is fine")

    def test_a_draft_is_written_checked_rewritten_once_and_only_saved(self):
        answers = iter([
            {"material": 1, "post": "I'm thrilled. Thank you Rohit Bhai.", "card_big": "Round logos", "card_small": "",
             "project": "ClipKaro"},
            {"material": 1, "post": CLEAN, "card_big": "ClipKaro 2.17 rounds every logo",
             "card_small": "A logo with its own background gets round corners.", "project": "ClipKaro"}])
        asked = fake_groq(self.net, lambda system, prompt: {"unsupported": []} if "You check" in system
                          else next(answers))
        got = writer.write(self.s, self.conn, pool(self.conn), self.tmp, now=NOW)
        d = drafts.get(self.conn, got["id"])
        self.assertEqual((d["target"], d["made_by"], d["state"], d["text"]),
                         ("linkedin", "vidur", "new", CLEAN + "\n\n- Vidur (Riya's AI Advisor)"), "signed by Vidur")
        self.assertEqual(got["text"], d["text"], "what he is shown is what goes out")
        self.assertIsNone(d["checks"])
        self.assertTrue(got["from"].startswith("Work log, ClipKaro"))
        prompts = [m["content"] for b in asked for m in b["messages"] if m["role"] == "user"]
        self.assertIn("1. Work log, ClipKaro", prompts[0])
        self.assertNotIn("NOTES", prompts[0], "the card's notes for us are left out")
        rewrite = next(p for p in prompts if "Write it again" in p)
        self.assertIn("thrilled", rewrite)
        self.assertIn("a name not in your material: Rohit", rewrite)
        self.assertFalse(any("linkedin.com" in c["url"] for c in self.net.calls), "nothing was posted")

    def test_his_rules_go_into_the_prompt(self):
        from vidur import learn
        learn.add_rule(self.conn, "linkedin: 'journey' word kabhi mat likho")
        learn.add_rule(self.conn, "clips: political videos mat bhejo")
        asked = fake_groq(self.net, lambda system, prompt: {"unsupported": []} if "You check" in system else
                          {"material": 1, "post": CLEAN, "card_big": "x", "card_small": "", "project": ""})
        writer.write(self.s, self.conn, pool(self.conn), self.tmp, now=NOW)
        prompt = asked[0]["messages"][-1]["content"]
        self.assertIn("HIS OWN RULES", prompt)
        self.assertIn("'journey' word kabhi mat likho", prompt)
        self.assertNotIn("political", prompt)

    def test_his_own_words_come_first_and_what_is_still_wrong_is_shown(self):
        bad = {"material": 2, "post": CLEAN + " It took 40 hours.", "card_big": "x", "card_small": "", "project": ""}
        asked = fake_groq(self.net, lambda system, prompt: {"unsupported": ["a 40-hour effort"]} if "You check" in system
                          else bad)
        got = writer.write(self.s, self.conn, pool(self.conn), self.tmp, about="ClipKaro ne 160 clips nikaale",
                           now=NOW)
        self.assertIn("1. His own words for this post: ClipKaro ne 160 clips nikaale", asked[0]["messages"][-1]["content"])
        checks = " | ".join(got["checks"])
        for part in ("numbers not in your material: 40", "isn't about your own words", "not in your material: a 40-hour"):
            self.assertIn(part, checks)
        self.assertEqual(json.loads(drafts.get(self.conn, got["id"])["checks"]), got["checks"])

    def test_no_material_asks_what_to_write_about(self):
        empty = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: shutil.rmtree(empty))
        with self.assertRaises(drafts.DraftError) as e:
            writer.write(self.s, self.conn, pool(self.conn), empty, now=NOW)
        self.assertIn("/linkedin <what you built", str(e.exception))
        self.assertEqual(self.net.calls, [])
