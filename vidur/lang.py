"""Which language a video title is in. Plain code, no AI.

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
