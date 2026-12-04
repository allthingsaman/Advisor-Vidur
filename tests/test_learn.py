"""Step 6, learning: his rules, his picks, what Vidur says it learned, and the clip hand-off to ClipKaro."""
import json

from vidur import db, learn, review
from vidur.publish import drafts
from vidur.scout import watches

from .helpers import NOW, Base, niche_settings, seed_niche

LIST = {"at": NOW, "text": "…", "new": 2, "items": [
    {"n": 1, "id": "pod-1", "title": "Podcast with a space scientist", "channel": "Talk Hub",
     "channel_id": "UCtalk", "cat": "Podcasts", "seconds": 3600, "views": 500000},
    {"n": 2, "id": "mys-1", "title": "Ek purani haveli ka rahasya", "channel": "Story Ghar",
     "channel_id": "UCstory", "cat": "Mysteries", "seconds": 1500, "views": 70000}]}


class Rules(Base):
    def test_a_rule_for_one_place_or_every_place_he_writes(self):
        self.assertEqual(learn.parse("linkedin: 'journey' mat likho"), ("linkedin", "'journey' mat likho"))
        self.assertEqual(learn.parse("Khabar: crypto wali mat bhejo"), ("news", "crypto wali mat bhejo"))
        self.assertEqual(learn.parse("Note: lambi lines mat likho"), ("all", "Note: lambi lines mat likho"))
        self.assertIn("Rule 1 saved [LinkedIn]", learn.command(self.conn, "linkedin: 'journey' mat likho"))
        learn.command(self.conn, "lambi lines mat likho")                      # everywhere he writes
        learn.command(self.conn, "clips: political videos mat bhejo")
        self.assertIn("'journey'", learn.block(self.conn, "linkedin"))
        self.assertIn("lambi lines", learn.block(self.conn, "script"))
        self.assertIn("lambi lines", learn.block(self.conn, "news"))
        self.assertNotIn("lambi lines", learn.block(self.conn, "clips"), "a writing rule isn't a clip rule")
        self.assertIn("political", learn.block(self.conn, "clips"))
        self.assertEqual(learn.block(self.conn, "nowhere"), "")
        listed = learn.command(self.conn, "")
        self.assertIn("1. [LinkedIn] 'journey' mat likho", listed)
        self.assertIn("2. [everywhere] lambi lines mat likho", listed)
        self.assertIn("Removed", learn.command(self.conn, "drop 1"))
        self.assertEqual(learn.block(self.conn, "linkedin").count("\n- "), 1)
        self.assertIn("What is the rule?", learn.command(self.conn, "x"))

    def test_a_rule_the_chat_saved_waits_for_his_yes(self):
        r = learn.add_rule(self.conn, "script: intro chhota rakho", via="chat", waiting=True)
        self.assertEqual(learn.block(self.conn, "script"), "", "not used before his yes")
        self.assertIn(f"to confirm: /rule on {r['id']}", learn.rules_text(self.conn))
        self.assertIn("Confirmed", learn.command(self.conn, f"on {r['id']}"))
        self.assertIn("intro chhota", learn.block(self.conn, "script"))


class Learned(Base):
    def setUp(self):
        super().setUp()
        self.s = niche_settings()

    def test_with_nothing_yet_it_says_how_learning_starts(self):
        text = learn.text(self.s, self.conn, NOW)
        for part in ("Rules: 0 on", "Ideas: no idea accepted yet", "no clip picked yet",
                     "no post numbers yet", "The AI itself doesn't get smarter"):
            self.assertIn(part, text)

    def test_the_ideas_he_takes_become_his_taste(self):
        seed_niche(self.conn)
        for n, (kind, angle) in enumerate([("short", "news")] * 4 + [("long", "review")] * 2):
            self.conn.execute("INSERT INTO ideas (id, channel, week, topic, kind, angle) VALUES (?, 'riyacooks', 'w', ?, ?, ?)",
                              (f"M{n}", f"topic {n}", kind, angle))
            self.conn.execute("INSERT INTO marks (idea_id, mark, via, at) VALUES (?, 'taken', 'chat', ?)", (f"M{n}", NOW))
        t = learn.taste(self.s, self.conn)
        self.assertEqual(t["taken"], 6)
        self.assertIn("You mostly take: news Short (4), review long (2)", t["line"])
        self.assertIn("Riya Cooks (6)", t["line"])

    def test_linkedin_numbers_teach_the_writer_after_three_posts(self):
        for n, (src, views) in enumerate([("Work log, ClipKaro: x", 1200), ("GitHub release: y", 300)], 1):
            did = drafts.add(self.conn, f"Post {n} first line\nmore", made_by="vidur", target="linkedin", source=src)
            self.conn.execute("UPDATE drafts SET state = 'posted', posted_at = ?, results = ? WHERE id = ?",
                              (NOW, json.dumps({"views": views}), did))
        self.assertIn("3 are needed for a pattern", learn.linkedin_line(self.conn))
        self.assertEqual(learn.linkedin_hint(self.conn), "")
        did = drafts.add(self.conn, "Post 3 first line", made_by="vidur", target="linkedin", source="Work log, Vidur: z")
        self.conn.execute("UPDATE drafts SET state = 'posted', posted_at = ?, results = ? WHERE id = ?",
                          (NOW, json.dumps({"views": 900}), did))
        self.assertIn("work log 1,050, GitHub release 300. Best source: work log", learn.linkedin_line(self.conn))
        hint = learn.linkedin_hint(self.conn)
        self.assertIn('best: "Post 1 first line" (work log', hint)
        self.assertIn("never mention these numbers", hint)

    def test_the_sunday_review_says_what_was_learned(self):
        seed_niche(self.conn)
        body, _ = review.facts_text(self.s, self.conn, NOW)
        self.assertIn("WHAT VIDUR LEARNED (/learned)", body)
        self.assertIn("Rules: 0 on", body)


class ClipHandOff(Base):
    def setUp(self):
        super().setUp()
        self.s = niche_settings()

    def test_a_pick_becomes_a_line_for_clipkaro_and_is_remembered(self):
        self.assertIn("There is no Clip Scout list yet", watches.clip(self.s, self.conn, "1", NOW))
        db.set_meta(self.conn, "watch_last:clips", {"at": NOW, "text": "old list"})
        self.assertIn("from before /clip existed", watches.clip(self.s, self.conn, "1", NOW))
        db.set_meta(self.conn, "watch_last:clips", LIST)
        self.assertIn("Which video?", watches.clip(self.s, self.conn, "", NOW))
        self.assertIn("has no 5: it runs from 1 to 2", watches.clip(self.s, self.conn, "5", NOW))
        reply = watches.clip(self.s, self.conn, "2 1", NOW)
        self.assertIn("open a Claude Code chat in ~/Desktop/Vishwakarma/ClipKaro", reply)
        self.assertIn("https://youtu.be/mys-1", reply)
        self.assertIn("https://youtu.be/pod-1", reply)
        self.assertLess(reply.index("mys-1"), reply.index("pod-1"), "in the order he gave")
        self.assertNotIn("Brand:", reply)
        self.assertEqual(learn.picked_channels(self.conn), {"UCtalk", "UCstory"})
        watches.clip(self.s, self.conn, "1", NOW)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM picks").fetchone()[0], 2, "a pick counts once")
        self.assertIn("Clips: 2 picked", learn.clips_line(self.conn))
        self.s.data["scout"]["clips"]["clipkaro_brand"] = "openfeed"
        self.assertIn("Brand: openfeed", watches.clip(self.s, self.conn, "1", NOW))
