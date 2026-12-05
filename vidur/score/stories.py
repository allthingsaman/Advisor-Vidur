"""Folds many headlines about the same thing into one story.

The same news arrives from ten outlets with ten slightly different headlines. Counting the outlets
is a cheap, honest sign of how big a story is. Works on Roman and Devanagari headlines alike.
"""
from __future__ import annotations

import re

SAME_SHARE = 0.6     # share of the shorter headline's words that the other must also have
SAME_WORDS = 3       # and at least this many words in common: two shared words is often only a headline pattern
SMALL_WORDS = frozenset("""
a an the and or but of in on at to for from by with as is are was were be been it its this that these those
you your we our they he she his her their my me not no do does did can will would should could may has have had
how why what who when where which after before over into out up new now all more most than then here there
says say said vs best top about just get gets got
hai hain ho tha thi ka ki ke ko se ne mein par pe aur ya kya kyu kyun kaise kab yeh ye wo woh bhi hi toh na nahi ek
है हैं था थी थे हो का की के को से ने में पर और या क्या क्यों कैसे कब यह ये वह वो भी ही तो न नहीं एक
हुआ हुई हुए कर किया लिए जानिए
""".split())


def words(title: str) -> frozenset[str]:
    # \w alone would cut a Hindi word at every vowel sign, so the Devanagari letters are named too.
    found = re.findall(r"[\w\u0900-\u0963\u0966-\u097F]+", title.lower())
    return frozenset(w for w in found if len(w) > 1 and w not in SMALL_WORDS)


def fold(headlines: list[dict], ignore: frozenset[str] = frozenset()) -> list[dict]:
    """Headlines ({"title", "publisher", "published_at", "url"}) -> stories, the biggest first.

    A story is {"title", "url", "outlets", "headlines", "newest"}; its title is its newest headline.
    `ignore` holds the words that were searched for: every headline has them, so they prove nothing.
    """
    stories: list[dict] = []
    for h in sorted(headlines, key=lambda h: -(h.get("published_at") or 0)):
        w = words(h["title"]) - ignore
        home = None
        for s in stories:
            common = len(w & s["_words"])
            if w and (w == s["_words"] or (common >= SAME_WORDS
                                           and common / min(len(w), len(s["_words"])) >= SAME_SHARE)):
                home = s
                break
        if home is None:
            home = {"title": h["title"], "url": h.get("url"), "newest": h.get("published_at"), "_words": w,
                    "_outlets": set(), "headlines": 0}
            stories.append(home)
        home["headlines"] += 1
        home["_outlets"].add(h.get("publisher") or h["title"])
    for s in stories:
        s["outlets"] = len(s.pop("_outlets"))
        del s["_words"]
    return sorted(stories, key=lambda s: (-s["outlets"], -(s["newest"] or 0)))
