"""Which language Vidur replies in: the owner's message decides; a timed job is always English (his word, 4 Dec 2026)."""
import unittest

from vidur import lang

ENGLISH = [
    "Hi",
    "ok",
    "Accept G12",
    "/ideas",
    "",
    "Where is today's update",
    "Can you check the views on yesterday's video, bhai",
    "Write it in Hindi please",
    "Do you have access to my channel numbers?",
    "Is the brief ready? Me and my friend want to see it",
    "Remind me tomorrow at 9 to upload the video",
    "Main to-do's for today is I have to complete activity 3,4 and 5 of the controller because today is the deadline",
    'What do you think of this title: "GTA 6 ka naya leak aa gaya"',
    '"I want to check if you can understand my voice note as well" [User sent audio: /x/a.ogg]',
]
HINGLISH = [
    "haan",
    "theek hai",
    "G12 liya",
    "hi bhai",
    "GTA 6 ka trailer kab aayega",
    "Mujhe batao is hafte kya banana chahiye",
    "Ek line mein bata: aaj Short banau ya long video?",
    "Main soch raha hoon ki next video GTA 6 pe banau",
    "kal subah 9 baje yaad dilana ki video upload karna hai",
    "Yaar gaming channel pe subscribers nahi badh rahe, kya karu? Teen line mein batao.",
]
HINDI = [
    "आज दोपहर 12:00 मुझे याद दिलाना कि मुझे कंपनी का एक काम करना है",
    '"याद रखना है कि मैं 220 words per minute बोलता हूँ, यह मेरी average है, kind of." [User sent audio: /x/a.ogg]',
    '"تو صحیح سے کام کر رہے ہیں" [User sent audio: /x/a.ogg]',
]


class MessageLanguage(unittest.TestCase):
    def test_each_message_gets_its_language(self):
        for text, want in [(t, "en") for t in ENGLISH] + [(t, "hinglish") for t in HINGLISH] + [(t, "hi") for t in HINDI]:
            with self.subTest(text=text):
                self.assertEqual(lang.message_lang(text), want)

    def test_the_reply_line_follows_the_message(self):
        self.assertIn("reply only in plain English", lang.reply_rule("Where is today's update", "telegram"))
        self.assertIn("reply in Roman Hinglish", lang.reply_rule("Aaj gaming mein kya chal raha hai?", "telegram"))
        self.assertIn("reply in Roman Hinglish", lang.reply_rule(HINDI[0], "telegram"))
        self.assertIn("Quote video titles, idea titles and lines from his scripts exactly",
                      lang.reply_rule("Give me a hook for the GTA video", "telegram"))

    def test_the_reply_line_names_the_owner(self):
        self.assertIn("Language: Riya wrote in English", lang.reply_rule("Where is today's update", "telegram", "Riya"))
        self.assertIn("Language: Riya wrote in Hindi or Hinglish", lang.reply_rule("Aaj kya chal raha hai?", "telegram", "Riya"))
        self.assertIn("Language: the owner wrote in English", lang.reply_rule("Where is today's update", "telegram"))

    def test_a_timed_job_is_always_english_and_a_helper_gets_nothing(self):
        cron = "[IMPORTANT: You are running as a scheduled cron job. ...]\n\nRiya ko yaad dilao ki video upload karna hai"
        for text, platform in ((cron, "telegram"), ("Riya ko yaad dilao", "cron")):
            self.assertIn("this is a timed job. Write the whole message in plain English", lang.reply_rule(text, platform))
        self.assertIsNone(lang.reply_rule("kuch bhi", "subagent"))
