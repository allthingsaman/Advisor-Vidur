"""The morning brief: its layout, the channel draft, the two lines of advice and their number check."""
import calendar
import datetime as dt
import re

from vidur import db, report
from vidur.publish import drafts

from .helpers import DAY, NOW, OWN, W1, W2, W3, Base, fake_groq, niche_settings, pool, seed_niche, seed_video


def gaming_settings(**publish):
    s = niche_settings(niche="gaming", lean="shorts")
    s.data["publish"] = {"telegram_channel": "@riyacooks", "telegram_channel_name": "Riya", **publish}
    return s


class Brief(Base):
    def setUp(self):
        super().setUp()
        seed_niche(self.conn)
        self.conn.execute("UPDATE channels SET niche = 'gaming'")
        seed_video(self.conn, "hit", W1, views=9000, age_days=1, title="GTA 6 Money Glitch #shorts #gta6", topic="gta 6")
        seed_video(self.conn, "big", W2, views=4500000, age_days=1, title="PMGC Finals Day 1", topic="pmgc")
        seed_video(self.conn, "train", W3, views=9000000, age_days=1, title="Stupid Train Driver of India", topic="railways")
        self.conn.commit()

    def brief(self, s=None, **kw):
        return report.morning(s or gaming_settings(), self.conn, kw.pop("pool", None), None, now=NOW, **kw)

    def test_layout_links_and_plain_numbers(self):
        text = self.brief(use_ai=False)
        self.assertTrue(text.startswith("Vidur · morning update · Sun 10 Jan"))
        self.assertIn("WHAT'S WORKING IN GAMING (watched channels, last 3 days)", text)
        self.assertIn("2. GTA 6 Money Glitch #shorts #gta6\nTadka Lab · 9,000 views · 9.0x their normal\nhttps://youtu.be/hit", text)
        self.assertNotIn("Train", text.split("POST #1 FOR YOUR CHANNEL")[0], "the gaming section shows only videos about games")
        self.assertNotRegex(text, r"\d{5,}|\d{1,3}(,\d{2,3}){2,}", "no raw big numbers anywhere")
        self.assertIn("COMING UP\n\n1. Street Food Festival · 15 Jan (in 5 days)", text.replace("niche: cooking", ""))
        self.assertLess(len(text), 4096)

    def test_the_channel_draft_holds_only_gaming_and_is_shown_whole(self):
        text = self.brief(gaming_settings(signature="- Vidur ({owner}'s AI Advisor)"), use_ai=False)
        d = drafts.get(self.conn, 1)
        at = dt.datetime.fromtimestamp(NOW + report.CHANNEL_WAIT, gaming_settings().tz).strftime("%I:%M %p").lstrip("0")
        self.assertIn(f"POST #1 FOR YOUR CHANNEL (Riya) goes out by itself at {at}, exactly as shown (skip it: /skip 1; "
                      f"now: /post 1):\n\n{d['text']}", text)
        self.assertTrue(d["shown_hash"], "printed whole, so it counts as seen")
        self.assertEqual((d["state"], d["scheduled_at"]), ("scheduled", NOW + 3600),
                         "his word, 5 Dec 2026: the channel needs no approval; it goes out an hour later by itself")
        self.assertIn("1. PMGC Finals Day 1\nDesi Rasoi · about 45 lakh views\nhttps://youtu.be/big", d["text"])
        self.assertIn("2. GTA 6 Money Glitch\nTadka Lab", d["text"], "hashtags come off titles in the post")
        self.assertNotIn("Train", d["text"], "a gaming channel's video that isn't about games stays out")
        self.assertTrue(d["text"].endswith("\n\n- Vidur (Riya's AI Advisor)"), "signed, and shown signed")

    def test_no_channel_set_means_no_draft(self):
        self.brief(gaming_settings(telegram_channel=""), use_ai=False)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM drafts").fetchone()[0], 0)

    def test_advice_on_top_and_invented_numbers_are_dropped(self):
        s = gaming_settings()
        s.data["ai"]["advisor"] = {"service": "groq", "model": "openai/gpt-oss-120b"}
        answers = iter(["Make a Short on PMGC today, the topic has 45 lakh views.",
                        "Post 12 Shorts tomorrow.", "Again, 99 crore is on the table."])
        asked = fake_groq(self.net, lambda system, prompt: next(answers))
        text = self.brief(s, pool=pool(self.conn))
        self.assertIn("Sun 10 Jan\n\nMake a Short on PMGC today, the topic has 45 lakh views.", text)
        self.assertIn("never add a number", asked[0]["messages"][0]["content"])
        self.assertIn("in plain, simple English", asked[0]["messages"][0]["content"])
        self.assertIn(f"You are Vidur, {s.get('owner.call_me') or 'the owner'}'s blunt", asked[0]["messages"][0]["content"])
        self.assertNotIn("{owner}", asked[0]["messages"][0]["content"])
        text = self.brief(s, pool=pool(self.conn))
        self.assertNotIn("12 Shorts", text)
        self.assertNotIn("99 crore", text, "both tries invented a number: no advice at all")

    def test_a_failed_source_is_mentioned(self):
        db.log_run(self.conn, "news", NOW - 600, 1.0, False, "HTTP 503")
        db.log_run(self.conn, "youtube", NOW - 5 * 3600, 1.0, True, "ok")
        text = self.brief(use_ai=False)
        self.assertIn("Note: the last news collect failed; youtube not collected for 5 hours.", text)

    def test_a_long_brief_is_cut_but_never_the_draft(self):
        s = gaming_settings()
        s.data["releases"] = [{"title": f"Release number {n} " + "x" * 120, "date": "2027-01-15"} for n in range(60)]
        text = self.brief(s, use_ai=False)
        self.assertLess(len(text), 4096)
        self.assertIn("(For the rest, ask", text)
        self.assertTrue(text.rstrip().endswith(drafts.get(self.conn, 1)["text"]), "the draft stays whole at the end")

    def test_the_channel_post_goes_out_by_itself_unless_skipped(self):
        self.brief(use_ai=False)
        sent = []
        send = lambda text: sent.append(text) or {"id": 5, "link": "https://t.me/riyacooks/5"}
        self.assertEqual(drafts.publish_due(gaming_settings(), self.conn, now=NOW + 3500, send=send), [])
        out = drafts.publish_due(gaming_settings(), self.conn, now=NOW + 3600, send=send)
        self.assertEqual(len(sent), 1)
        self.assertIn("Posted draft #1. https://t.me/riyacooks/5", out[0])
        self.assertEqual(drafts.get(self.conn, 1)["state"], "posted")
        self.brief(use_ai=False)                      # the next day's draft, skipped in time: never posted
        drafts.skip(self.conn, 2)
        self.assertEqual(drafts.publish_due(gaming_settings(), self.conn, now=NOW + 7200, send=send), [])
        self.assertEqual(len(sent), 1)
