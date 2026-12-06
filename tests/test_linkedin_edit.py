"""Vidur 1.8.3, changing a LinkedIn draft from the chat (his word, 6 Dec 2026: "It just have to make a new image and
rewrite the post and give me same kind of buttons of post and skip"): vidur_linkedin_edit rewrites the words (or
takes the whole text he accepted), makes a new picture (a list card with icons for a timeline, else a real picture,
else the plain card) and sends the same draft's card with Post and Skip. Nothing posts without his tap. And the
Instagram posts' reasons in plain words. Everything here is pretend."""
import datetime as dt
import json
import shutil
import tempfile
from pathlib import Path

from vidur import db, net, worklog
from vidur.publish import card, drafts, igpost, writer

from .helpers import NOW, Base, fake_groq, niche_settings, pool
from .test_linkedin import CLEAN
from .test_plugin import PluginHome

SIGN = "- Vidur (Riya's AI Advisor)"
NEW = CLEAN.replace("ClipKaro 2.17 rounds the corners", "ClipKaro 2.17 now rounds the corners")
POINTS = [{"text": "2.17: round corners for square logos", "icon": "youtube"},
          {"text": "2.16: clips for Instagram", "icon": "instagram"},
          {"text": "Sent to my Telegram", "icon": "telegram"}]


def has_pillow() -> bool:
    try:
        import PIL  # noqa: F401
    except ImportError:
        return False
    return True


class EditBase(Base):
    def setUp(self):
        super().setUp()
        self.s = niche_settings()
        self.s.data["ai"]["checker"] = {"service": "groq", "model": "openai/gpt-oss-120b"}
        self.s.data["linkedin"]["card_python"] = "/nowhere/python"
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: shutil.rmtree(self.tmp))
        (self.tmp / "cards").mkdir()
        (self.tmp / "cards" / "linkedin-voice.md").write_text("# Voice\nShort lines.\n")
        (self.tmp / "cards" / "profile.md").write_text("# Profile\nRiya builds tools for creators.\n")
        worklog.add(self.tmp, "ClipKaro: v2.17 (round logos): a square logo gets round corners",
                    dt.datetime.fromtimestamp(NOW, self.s.tz).date())
        self.old_image = str(self.tmp / "out" / "linkedin" / "card-1.png")
        self.did = drafts.add(self.conn, CLEAN, made_by="vidur", target="linkedin", now=NOW, image=self.old_image,
                              source="Work log, ClipKaro (2026-12-06): v2.17 (round logos)", signature=SIGN)
        drafts.show(self.conn, self.did)

    def ai(self, post=NEW, picture=None, unsupported=()):
        picture = picture or {"card_big": "ClipKaro 2.17 rounds every logo", "card_small": "", "points": []}
        return fake_groq(self.net, lambda system, prompt: (
            {"unsupported": list(unsupported)} if "You check" in system else
            picture if "plan the picture" in system else {"post": post}))

    def edit(self, **kw):
        return writer.edit(self.s, self.conn, pool(self.conn), self.tmp, kw.pop("draft", self.did), now=NOW + 60, **kw)


class Words(EditBase):
    def test_his_change_rewrites_the_same_draft_signed_and_it_must_be_seen_again(self):
        asked = self.ai()
        got = self.edit(change="say it now rounds the corners")
        d = drafts.get(self.conn, self.did)
        self.assertEqual(got["id"], self.did, "the same draft, the same number")
        self.assertEqual(d["text"], NEW + "\n\n" + SIGN)
        self.assertEqual(d["state"], "new", "seen again on its new card before it can go out")
        with self.assertRaises(drafts.DraftError):
            drafts.post(self.conn, self.s, self.did, send=lambda text: {"link": "x"}, now=NOW + 90)
        prompt = next(m["content"] for b in asked for m in b["messages"]
                      if m["role"] == "user" and "THE POST:" in m["content"])
        self.assertIn("His own words for this change: say it now rounds the corners", prompt)
        self.assertIn("Work log, ClipKaro", prompt, "the draft's material goes along, for the facts")
        self.assertNotIn(SIGN, prompt.split("THE POST:")[1], "the signature is put back by code, not by the AI")
        self.assertNotEqual(d["image"], self.old_image, "the words changed, so Vidur's own picture is made again")
        self.assertFalse(any("linkedin.com" in c["url"] for c in self.net.calls), "nothing was posted")

    def test_a_rewrite_with_problems_is_written_once_more(self):
        tries = iter([CLEAN + " I'm thrilled.", NEW])
        fake_groq(self.net, lambda system, prompt: {"unsupported": []} if "You check" in system else (
            {"card_big": "x", "points": []} if "plan the picture" in system else {"post": next(tries)}))
        self.assertTrue(self.edit(change="shorter")["text"].startswith(NEW))

    def test_the_text_he_accepted_in_the_chat_is_taken_as_it_is_and_still_checked(self):
        self.ai(unsupported=["works on Instagram"])
        got = self.edit(text=NEW + "\n\n" + SIGN)
        self.assertEqual(got["text"], NEW + "\n\n" + SIGN, "signed once")
        self.assertEqual(got["by"], "your text")
        self.assertIn("not in your material: works on Instagram", " | ".join(got["checks"]))
        shown = drafts.show(self.conn, self.did)
        self.assertIn("Check before posting: not in your material: works on Instagram", shown)

    def test_his_own_screenshot_stays_when_only_the_words_change(self):
        drafts.attach(self.conn, self.did, str(self.tmp / "inbox" / "his-shot.png"))
        drafts.show(self.conn, self.did)
        self.ai()
        got = self.edit(change="say it now rounds the corners")
        self.assertEqual(got["image"], str(self.tmp / "inbox" / "his-shot.png"))
        self.assertEqual(got["picture"], "kept")

    def test_what_it_refuses(self):
        self.ai()
        with self.assertRaises(drafts.DraftError) as e:
            self.edit()
        self.assertIn("the words, the picture, or both", str(e.exception))
        tg = drafts.add(self.conn, "A channel post.", made_by="vidur", now=NOW)
        with self.assertRaises(drafts.DraftError) as e:
            self.edit(draft=tg, change="x")
        self.assertIn("not a LinkedIn draft", str(e.exception))
        drafts.skip(self.conn, self.did)
        with self.assertRaises(drafts.DraftError) as e:
            self.edit(change="x")
        self.assertIn("dropped with /skip", str(e.exception))
        with self.assertRaises(drafts.DraftError) as e:
            self.edit(draft=None, change="x")
        self.assertIn("No LinkedIn draft is waiting", str(e.exception), "no number: the newest LinkedIn draft")

    def test_too_long_is_refused_and_nothing_changes(self):
        self.ai(post="Long words. " * 300)
        with self.assertRaises(drafts.DraftError) as e:
            self.edit(change="make it long")
        self.assertIn("LinkedIn takes 3,000", str(e.exception))
        self.assertEqual(drafts.get(self.conn, self.did)["text"], CLEAN + "\n\n" + SIGN)


class Picture(EditBase):
    def test_a_timeline_idea_gets_a_list_card_and_the_words_stay(self):
        if not has_pillow():
            self.skipTest("no Pillow in this Python")
        asked = self.ai(picture={"card_big": "ClipKaro 2.14 to 2.17", "points": POINTS})
        before = drafts.get(self.conn, self.did)
        got = self.edit(idea="a timeline of the releases with icons")
        self.assertEqual(got["picture"], "a list card with icons")
        self.assertEqual(got["text"], before["text"], "only the picture was asked for")
        self.assertEqual(got["checks"], [], "the words didn't change, so neither did their checks")
        self.assertTrue(Path(got["image"]).is_file())
        prompt = next(m["content"] for b in asked for m in b["messages"]
                      if m["role"] == "user" and "HIS IDEA" in m["content"])
        self.assertIn("a timeline of the releases with icons", prompt)
        self.assertFalse(any("You check" in m["content"] for b in asked for m in b["messages"]), "no fact check needed")

    def test_numbers_on_the_picture_must_be_in_the_post(self):
        if not has_pillow():
            self.skipTest("no Pillow in this Python")
        drawn = []
        real = card.render
        self.addCleanup(lambda: setattr(card, "render", real))
        card.render = lambda settings, spec: drawn.append(spec) or real(settings, spec)
        self.ai(picture={"card_big": "40 hours saved", "card_small": "Used by 5000 creators",
                         "points": [{"text": "2.17: round logos", "icon": "youtube"},
                                    {"text": "Saved 40 hours", "icon": "bogus"},
                                    {"text": "2.17 for everyone", "icon": "bogus"}]})
        self.edit(idea="a list")
        spec = drawn[-1]
        self.assertEqual(spec["big"], CLEAN.splitlines()[0], "a made-up number: the post's first line instead")
        self.assertEqual(spec["small"], "")
        self.assertEqual([p["text"] for p in spec["points"]], ["2.17: round logos", "2.17 for everyone"])
        self.assertEqual(spec["points"][1]["icon"], "", "an unknown icon is a plain dot")

    def test_a_list_card_draws_every_icon(self):
        if not has_pillow():
            self.skipTest("no Pillow in this Python")
        from PIL import Image
        out = self.tmp / "list.png"
        pts = [{"text": f"Line {k} about {k}", "icon": k} for k in (*card.ICONS, "other")]
        got = card.render(self.s, {"big": "Six things it does now", "points": pts, "footer": "Riya", "out": str(out)})
        self.assertEqual(got, str(out))
        with Image.open(out) as img:
            self.assertEqual(img.size, (1200, 1200))


class FromTheChat(PluginHome):
    def setUp(self):
        super().setUp()
        conn = db.connect(self.home / "vidur.db")
        self.did = drafts.add(conn, CLEAN, made_by="vidur", target="linkedin", now=NOW, signature=SIGN)
        drafts.show(conn, self.did)
        conn.close()
        (self.home / card.MARK_FILE).write_bytes(b"")          # Vidur's mark is there already: no fetch
        fake_groq(self.net, lambda system, prompt: {"unsupported": []} if "You check" in system else (
            {"card_big": "x", "points": []} if "plan the picture" in system else {"post": NEW}))
        with open(self.home / "keys.env", "a") as f:
            f.write("TELEGRAM_HOME_CHANNEL=111\n")
        self.sent = []
        self.net.on("api.telegram.org", lambda call: self.sent.append(call) or net.Response(
            200, b'{"ok": true, "result": {"message_id": 7}}'))

    def test_the_new_card_comes_with_post_and_skip_and_nothing_is_posted(self):
        got = self.tool("vidur_linkedin_edit", draft=f"#{self.did}", change="say it now rounds the corners")
        self.assertIn(f"Draft #{self.did} is changed", got["reply"])
        self.assertIn("NOT posted", got["tell_owner"])
        self.assertIn("Don't repeat the card", got["tell_owner"])
        body = self.sent[-1]["body"]
        body = body.decode("utf-8", "replace") if isinstance(body, bytes) else str(body)
        self.assertIn("now rounds the corners", body)
        self.assertIn(f"vd:dp:{self.did}", body, "the Post button")
        self.assertIn(f"vd:ds:{self.did}", body, "the Skip button")
        self.assertFalse(any("linkedin.com" in c["url"] for c in self.net.calls))

    def test_a_problem_is_one_plain_line_never_code(self):
        got = self.tool("vidur_linkedin_edit", draft=str(self.did))
        self.assertIn("the words, the picture, or both", got["reply"])
        self.assertIn("Never send code, HTML", got["tell_owner"])


class InstagramReasons(Base):
    def test_a_used_up_search_says_so_in_plain_words_and_each_try_is_kept(self):
        self.assertIn("today's web searches for posts are used up", igpost.WHY["cap"])
        self.assertIn("used up", igpost.WHY["used up"])
        s = niche_settings()
        s.data.setdefault("instagram", {})["posts"] = {"accounts": {"riya": {"times": ["20:00"]}}}
        slot = next(t for t in igpost.slots(s, {"times": ["20:00"]}, dt.datetime.fromtimestamp(NOW, s.tz).date()))
        real = igpost.make
        self.addCleanup(lambda: setattr(igpost, "make", real))

        def make(*a, **k):
            raise igpost.SkipSlot("no second source could be looked up: " + igpost.WHY["cap"])
        igpost.make = make
        db.set_meta(self.conn, "igpost_media_ok", dt.datetime.fromtimestamp(slot - 1800, s.tz).date().isoformat())
        out = []
        for k in range(3):
            out += igpost.run(s, self.conn, None, None, now=slot - 1800 + k * 300)
        why = db.get_meta(self.conn, "igpost_why")[f"riya@{slot}"]
        self.assertEqual(len(why), 3)
        self.assertIn("used up", out[-1])
        self.assertNotIn("(cap)", out[-1])


class InstagramRepeats(Base):
    def test_a_short_and_a_long_headline_of_one_story_are_one_story(self):
        from vidur.scout import news as scout_news
        kw = scout_news._key_words
        old = [kw("'Avengers: Doomsday' advance booking: Robert Downey Jr starrer crosses Rs 110 crore mark in India "
                  "before")]
        self.assertTrue(igpost._seen(kw("Avengers Doomsday advance bookings approach Rs 110 crore in India"), old))
        self.assertFalse(igpost._seen(kw("Avengers Doomsday trailer 2 date announced by Marvel"), old),
                         "the same film, another story")
        self.assertFalse(igpost._seen(kw("GTA 6 PC release confirmed in Take-Two filing"),
                                      [kw("GTA 6 trailer 3 date leaked")]))
