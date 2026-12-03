"""The morning brief: its layout, the channel draft, the two lines of advice and their number check."""
import calendar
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
        self.assertTrue(text.startswith("Vidur · subah ka update · Sun 10 Jan"))
        self.assertIn("GAMING MEIN KYA CHAL RAHA HAI (watched channels, pichhle 3 din)", text)
        self.assertIn("2. GTA 6 Money Glitch #shorts #gta6\nTadka Lab · 9,000 views · unke normal se 9.0x\nhttps://youtu.be/hit", text)
        self.assertNotIn("Train", text.split("CHANNEL KE LIYE")[0], "the gaming section shows only videos about games")
        self.assertNotRegex(text, r"\d{5,}|\d{1,3}(,\d{2,3}){2,}", "no raw big numbers anywhere")
        self.assertIn("AANE WALA\n\n1. Street Food Festival · 15 Jan (5 din baad)", text.replace("niche: cooking", ""))
        self.assertLess(len(text), 4096)

    def test_the_channel_draft_holds_only_gaming_and_is_shown_whole(self):
        text = self.brief(use_ai=False)
        d = drafts.get(self.conn, 1)
        self.assertIn(f"CHANNEL KE LIYE DRAFT #1 (Riya), jaisa hai waisa hi jayega:\n\n{d['text']}\n\nPost karna hai: /post 1", text)
        self.assertEqual(d["state"], "shown", "printed whole, so it counts as seen")
        self.assertIn("1. PMGC Finals Day 1\nDesi Rasoi · about 45 lakh views\nhttps://youtu.be/big", d["text"])
        self.assertIn("2. GTA 6 Money Glitch\nTadka Lab", d["text"], "hashtags come off titles in the post")
        self.assertNotIn("Train", d["text"], "a gaming channel's video that isn't about games stays out")

    def test_no_channel_set_means_no_draft(self):
        self.brief(gaming_settings(telegram_channel=""), use_ai=False)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM drafts").fetchone()[0], 0)

    def test_advice_on_top_and_invented_numbers_are_dropped(self):
        s = gaming_settings()
        s.data["ai"]["advisor"] = {"service": "groq", "model": "openai/gpt-oss-120b"}
        answers = iter(["Aaj PMGC pe Short nikaalo, 45 lakh views wala topic hai.",
                        "Kal 12 Shorts daalo.", "Phir se 99 crore ka maal hai."])
        asked = fake_groq(self.net, lambda system, prompt: next(answers))
        text = self.brief(s, pool=pool(self.conn))
        self.assertIn("Sun 10 Jan\n\nAaj PMGC pe Short nikaalo, 45 lakh views wala topic hai.", text)
        self.assertIn("never add a number", asked[0]["messages"][0]["content"])
        self.assertIn('"tum" (never "tu", never "aap")', asked[0]["messages"][0]["content"])
        text = self.brief(s, pool=pool(self.conn))
        self.assertNotIn("12 Shorts", text)
        self.assertNotIn("99 crore", text, "both tries invented a number: no advice at all")

    def test_a_failed_source_is_mentioned(self):
        db.log_run(self.conn, "news", NOW - 600, 1.0, False, "HTTP 503")
        db.log_run(self.conn, "youtube", NOW - 5 * 3600, 1.0, True, "ok")
        text = self.brief(use_ai=False)
        self.assertIn("Dhyan do: news ka pichhla collect fail hua; youtube 5 ghante se collect nahi hua.", text)

    def test_a_long_brief_is_cut_but_never_the_draft(self):
        s = gaming_settings()
        s.data["releases"] = [{"title": f"Release number {n} " + "x" * 120, "date": "2027-01-15"} for n in range(60)]
        text = self.brief(s, use_ai=False)
        self.assertLess(len(text), 4096)
        self.assertIn("(Baaki: chat mein", text)
        self.assertTrue(text.rstrip().endswith("Chhodna hai: /skip 1"), "the draft stays whole at the end")
