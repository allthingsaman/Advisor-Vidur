"""Which language a video title, or one of the owner's messages, is in. Plain code, no AI.

"hi" is Hindi in its own letters, "hinglish" is Hindi written in Roman letters, "other" is another
script (Tamil, Telugu, Bengali, Urdu …), and everything else counts as "en".
"""
from __future__ import annotations

import re

DEVANAGARI = re.compile(r"[ऀ-ॿ]")
OTHER_SCRIPT = re.compile(r"[ঀ-෿؀-ۿЀ-ӿ぀-ヿ一-鿿가-힯]")
# One of these alone marks a title as Hinglish …
STRONG = frozenset("""hindi bhai kya kaise kyun kyu kyon hai hain mein nahi nahin aur yeh kaun wala wali sabse hoga
hogi kiya liye apna apni mera meri kuch toh hua hui dekho desi yaar accha achha naya nayi pehle baad khatam asli
wapas kahan kaha gaya gayi raha rahi aaya aayi karo banaya bawal bawaal bakwaas paisa dikha milega chahiye""".split())
# … these are too short to trust alone ("ho ho ho", "AB de Villiers"), so two of them are needed.
WEAK = frozenset("ka ki ke ko se ne ye kar tha thi bhi ab sab jab pura ho hi na".split())
WORD = re.compile(r"[a-z]+")


def title_lang(title: str | None) -> str:
    text = title or ""
    if DEVANAGARI.search(text):
        return "hi"
    if OTHER_SCRIPT.search(text):
        return "other"
    words = WORD.findall(text.lower())
    if any(w in STRONG for w in words) or len({w for w in words if w in WEAK}) >= 2:
        return "hinglish"
    return "en"


def shares(titles) -> dict[str, float]:
    """The share of titles in Hindi or Hinglish ("hindi") and in another script ("other"). 0 when there are none."""
    langs = [title_lang(t) for t in titles if t]
    if not langs:
        return {"hindi": 0.0, "other": 0.0}
    return {"hindi": round(sum(x in ("hi", "hinglish") for x in langs) / len(langs), 2),
            "other": round(sum(x == "other" for x in langs) / len(langs), 2)}


# --- the owner's messages: which language Vidur replies in ---------------------------------------------------------
# Common Hinglish chat words that a video title rarely has. Words that are also English ("main", "do", "to", "me",
# "is", "par", "log", "bas", "din") are left out on purpose, and so is "hindi" ("reply in Hindi" is English).
CHAT = frozenset("""bhejo batao bata bolo karu karun karoon banau banaun banaunga banana bana rakhu rakhun likho
likhna dekhna dikhao samjhao samjha samajh hafte hafta aaj kal abhi kab kitna kitne kitni lekin magar pe tum tumhe
tumhara tumhari mujhe mujhko maine humne hum hoon hu karna karta karti karte kar raha theek thik haan han nhi nahi
kyu sahi acha bahut zyada jyada rahe gaye liya diya kiya sakte sakta sakti wale koi kuch matlab bilkul phir fir kaam
haal soch socha chalo chal batana bataya aayega aayegi hoga lagta laga lag jaldi baje subah shaam raat dopahar
yaad dilana dila waise vaise abhi tak agar toh kyunki isliye uske iske unka unki inka mera tera usko isko ek dono
teen""".split())
AUDIO_NOTE = re.compile(r"\[User sent audio:[^\]]*\]")
QUOTED = re.compile(r"\"[^\"]*\"|“[^”]*”")
URDU = re.compile(r"[؀-ۿ]")
LETTER = re.compile(r"[^\W\d_]")


def message_lang(text: str | None) -> str:
    """The language of a message he sent: "hi" (Hindi letters, or a voice note that came out in Urdu letters),
    "hinglish" (Hindi in Roman letters), or "en" (everything else, including a message with no words).
    A voice note's own quote marks are kept; quotes inside a typed message (a title he pastes) don't count."""
    raw = AUDIO_NOTE.sub(" ", text or "").strip()
    if raw.startswith(("\"", "“")) and raw.endswith(("\"", "”")):
        raw = raw[1:-1]                          # a voice note's transcript comes wrapped in quotes
    letters = LETTER.findall(raw)
    if letters and (len(DEVANAGARI.findall(raw)) + len(URDU.findall(raw))) / len(letters) >= 0.25:
        return "hi"
    words = WORD.findall(QUOTED.sub(" ", raw).lower())
    if not words:
        return "en"
    score = sum(1.0 if (w in STRONG and w != "hindi") or w in CHAT else 0.5 if w in WEAK else 0.0 for w in words)
    if len(words) <= 3:
        return "hinglish" if score >= 1 else "en"
    return "hinglish" if score >= 2 and score / len(words) >= 0.2 else "en"


def reply_rule(text: str | None, platform: str | None = None, name: str = "the owner") -> str | None:
    """The one line Vidur's chat brain gets with each message about which language to reply in. None for a run
    with nobody to reply to (a helper agent)."""
    if platform == "subagent":
        return None
    if platform == "cron" or (text or "").lstrip().startswith("[IMPORTANT: You are running as a scheduled cron job"):
        return ("Language: this is a timed job. Write the whole message in plain English, with no Hindi or Hinglish "
                "words. Quote video titles, idea titles and lines from his scripts exactly as they are.")
    if message_lang(text) == "en":
        return (f"Language: {name} wrote in English, so reply only in plain English, with no Hindi or Hinglish words, "
                "unless he asks for another language. Quote video titles, idea titles and lines from his scripts "
                "exactly as they are.")
    return (f"Language: {name} wrote in Hindi or Hinglish, so reply in Roman Hinglish (call him tum), unless he asks "
            "for another language.")
