"""The critic of Vidur's Instagram posts (1.9.2). His word, 7 Dec 2026: "I also want you to have a critic which review
your post before me. So I want you to make that logic and setup as well."

It works like a painter and a commenter (the way some poster-making systems work: draw, look, fix, until it is good
or the tries run out). Before a post reaches him it is looked at twice:
1. By code, which measures what an AI would only guess: how much of the square something real covers (card.post's
   measure; under FILL_MIN is "empty space", his word on the Gaming Things card: "you are not utilizing the space"),
   words cut short, no picture at all, and a stock photo of the story's world when the story is about a film, game,
   product or person that has pictures of its own (his word on the ALL THINGS card: "you clearly find a lot of picture
   related to Doomsday … what's stopping your creativity?").
2. By the AI that sees pictures (NVIDIA): the finished card, against his style card and his Instagram rules: is the
   picture about the story, is it a good picture (sharp, no other site's words or watermark), can every word be read,
   does a word sit on a face. It answers with a score out of 10, problems from a fixed list and the one fix.
A card that doesn't pass is drawn again with the fix (another picture, two pictures, another look), ROUNDS drawings at
most (igpost._draw); the best one goes to him, and his preview card carries the critic's line.

The same AI picks the post's picture first: the pictures found (picture.gather) on one numbered sheet, one look.
When no AI can look, the code's checks alone decide. An AI is often too sure about pictures (it may see problems that
aren't there), so what code can measure is never left to it.

Since 1.10.0 (his word, 7 Dec 2026: "pass it to a AI to review first, then only post it … the head of the Doctor Doom
is being cut out … if you have any way to found this problem prior before you send to AI, then that's well and good")
code measures more on every drawing, before any AI sees it (measured()): every word's contrast against the hardest
pixel behind it ("hard to read"), a head cut by the edge of a photo ("head cut"), a face under a word, a plate or the
second photo ("words on a face"). The drawings that pass are shown to the AI two at a time (better(): "which is the
better post?", asked twice with the order swapped, so its habit of picking the first doesn't decide), and the one it
prefers is reviewed whole (review()).
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

from .. import ai
from . import card

FILL_MIN = 0.6           # under this share of the square covered by something real: "empty space" (his card of 7 Dec,
                         # a square phone photo in the middle of the blurred background, measures 0.49 to 0.58; a wide
                         # photo that takes its room, two pictures, or the photo look measure 0.6 to 1)
PASS = 7                 # the AI's score out of 10 a card needs
ROUNDS = 3               # drawings of one post, at most
GOOD_PICTURE = 5         # a picture the AI scored this or more may go beside the best one
PROBLEMS = ("empty space", "words cut", "words on a face", "head cut", "picture not about the story", "poor picture",
            "words or watermark on the picture", "hard to read", "stock picture", "no picture", "small photo on a face")
HARD = ("empty space", "words cut", "words on a face", "head cut", "hard to read", "picture not about the story",
        "small photo on a face")         # 12 Dec 2026: Doom's small photo hid Thor's face (his word: "make Thor face hide")
MEASURED = ("empty space", "words cut", "no picture", "stock picture")      # code says these, never the AI
FIXES = ("good", "other picture", "two pictures", "other look")

PICK_PROMPT = (
    "These numbered pictures were found for one Instagram post about: {about}\n"
    "Judge each one as the post's main picture. Does it clearly show {subject} itself (a still or poster of the film "
    "or show, the game's art or a screenshot, the product, the person)? Is it sharp and good-looking? Is it free of "
    "other sites' words, logos, watermarks and price tags, and not a collage, a web page or a social media post? "
    "{art} A generic stock photo that doesn't show {subject} scores 3 or less.\n"
    'Answer only with JSON: {{"scores": {{"1": 0 to 10, "2": 0 to 10, ...}}, "best": the number of the best picture, '
    '"second": the number of another good picture of {subject} that would look good beside it, or 0}}')

REVIEW_PROMPT = (
    "You are a strict art director. Check this Instagram post card before its owner sees it. The post is about: "
    "{about}. Its main subject: {subject}. The photo comes from: {credit}.\n\nThe owner's own rules for these "
    "posts:\n{rules}\n\nAlready measured by code, so don't judge them: whether the words fit and are cut, how "
    "readable every word is (each was measured against the hardest pixel behind it), whether words sit on the "
    "photo's faces ({faces}), and how much of the card is used ({filled}). The small round picture of a man in a "
    "turban in the bottom-right corner is the owner's own mark: it belongs there and is never a watermark or a "
    "problem. The coloured box with the account's name at the top is the account's label.\n"
    "Look at the card and judge:\n"
    "- Is any head or face cut off by the edge of a photo or of the card (the top of a head, a chin, half a face)? "
    "Check the big photo and the small second photo, if there is one. That is the problem 'head cut'.\n"
    "- If a small second photo sits on top of the big photo: does it hide a face, a head or the main person or thing "
    "of the big photo, even partly? Both pictures must be seen whole. That is the problem 'small photo on a face'.\n"
    "- Is the photo about the story: {subject} itself (its still, poster, key art, screenshot, the product itself), "
    "not a generic stock photo of something near it?\n"
    "- Is it a good photo: sharp, not stretched, with no other site's words, logo or watermark on it?\n"
    "- Does the card look good as a whole: a hook that stands out, a clean layout, colours that work?\n"
    "Be honest: most first drafts are not a 9 or a 10. Name a problem only when you clearly see it.\n"
    'Answer only with JSON: {{"score": 1 to 10, "problems": [any of: {problems}], "fix": one of: {fixes}, '
    '"note": "one short sentence for the owner: what works, or what is still weak"}}')


def _json(text: str) -> dict | None:
    m = re.search(r"\{.*\}", text or "", re.S)
    try:
        got = json.loads(m.group(0)) if m else None
    except ValueError:
        return None
    return got if isinstance(got, dict) else None


def _see(settings, pool, home, path: str, prompt: str, max_out: int = 400, most: int = 768) -> dict | None:
    """Ask the AI that sees pictures about one picture (a small copy of it); its JSON answer, or None."""
    if pool is None:
        return None
    small = card.small_copy(settings, path, str(Path(home) / "out" / "instagram" / "photos" /
                                               f"{Path(path).stem}-critic.jpg"), most=most)
    if not small:
        return None
    try:
        data = Path(small).read_bytes()
    finally:
        Path(small).unlink(missing_ok=True)
    try:
        reply = ai.see(prompt, data, settings=settings, pool=pool, max_out=max_out)
    except ai.AIError:
        return None
    return _json(reply.text)


ART_OK = "Good fan art is welcome."
ART_FILM = ("Only a picture from this very film or series counts: its stills, posters, or its cast in it. Fan art, "
            "a drawing, a cartoon or a picture from another film or version of the same story scores 2 or less (his "
            "word, 12 Dec 2026, on an animated god used for the Ramayana film).")


def pick(settings, pool, home, photos: list[dict], about: str, subject: str, kind: str = "") -> list[dict]:
    """The pictures found, best first, as the AI that sees pictures judged them on one numbered sheet. Each gets its
    "score"; the one the AI would put beside the best becomes the best one's "partner". A picture scored under 3 is
    left out while a better one is left. Without an AI's answer the order found stays."""
    if len(photos) < 2:
        return photos
    out = str(Path(home) / "out" / "instagram" / "photos" / f"sheet-{int(time.time() * 1000) % 10 ** 8}.jpg")
    made = card.sheet(settings, [p["path"] for p in photos[:9]], out)
    if not made:
        return photos
    try:
        got = _see(settings, pool, home, made, PICK_PROMPT.format(
            about=about, subject=subject or "the story's subject",
            art=ART_FILM if str(kind).lower() in ("movie", "tv") else ART_OK), max_out=300)
    finally:
        Path(made).unlink(missing_ok=True)
    if not got:
        return photos
    scores: dict[int, float] = {}
    for k, v in (got.get("scores") or {}).items() if isinstance(got.get("scores"), dict) else []:
        try:
            scores[int(k)] = float(v)
        except (TypeError, ValueError):
            continue

    def number(x) -> int:
        try:
            n = int(x)
        except (TypeError, ValueError):
            return 0
        return n if 1 <= n <= min(len(photos), 9) else 0
    best, second = number(got.get("best")), number(got.get("second"))
    for k, p in enumerate(photos, 1):
        p["score"] = scores.get(k, 5.0 if k <= 9 else 0.0)
    order = sorted(range(1, len(photos) + 1), key=lambda k: (k != best, -photos[k - 1]["score"], k))
    ranked = [photos[k - 1] for k in order]
    keep = [p for p in ranked if p["score"] >= 3] or ranked[:1]
    for p in ranked:
        if p not in keep:
            Path(p["path"]).unlink(missing_ok=True)
    if second and second != best and photos[second - 1] in keep and photos[second - 1]["score"] >= GOOD_PICTURE:
        keep[0]["partner"] = photos[second - 1]
    return keep


BETTER_PROMPT = (
    "Two versions, A and B, of the same Instagram news post about: {about}. People see it on a phone while "
    "scrolling. Which one would make more of them stop and read it? Judge: every head and face whole and not covered "
    "by words or by the second photo, the main picture big and clear, the hook easy to read at a glance, a clean "
    "layout that uses the whole card, colours that go together.\n\nThe owner's own rules for these posts:\n{rules}\n\n"
    'Answer only with JSON: {{"better": "A" or "B", "why": "a few words"}}')


def better(settings, pool, home, a: str, b: str, *, about: str, rules: str = "") -> int | None:
    """Which of two drawn cards the AI that sees pictures prefers: 0 (a) or 1 (b); None when it can't say. It is asked
    twice, with the cards swapped the second time (an AI shown two pictures tends to prefer the first); when its two
    answers disagree, None (the code's order stays)."""
    if pool is None:
        return None
    votes = []
    for order in ((a, b), (b, a)):
        out = str(Path(home) / "out" / "instagram" / "photos" / f"pair-{int(time.time() * 1000) % 10 ** 8}.jpg")
        sheet = card.helper(settings, {"vision": "pairup", "a": order[0], "b": order[1], "out": out})
        if not sheet:
            return None
        try:
            got = _see(settings, pool, home, out, BETTER_PROMPT.format(about=about, rules=(rules or "(none)")[:12000]),
                       max_out=120, most=1140)
        finally:
            Path(out).unlink(missing_ok=True)
        pick = str((got or {}).get("better") or "").strip().upper()[:1]
        if pick not in ("A", "B"):
            return None
        votes.append(("AB".index(pick)) if order[0] == a else 1 - "AB".index(pick))
    return votes[0] if votes[0] == votes[1] else None


def measured(measure: dict, photo: dict | None, background: bool, subject: str) -> list[str]:
    """The problems code measured on a drawn card (design.post's notes), before any AI looks: empty space, words cut,
    hard to read (a word under its contrast), head cut (a face cut by a photo's edge), words on a face (a face under a
    word, a plate or the second photo), no picture, a stock picture."""
    out = []
    filled = measure.get("filled")
    if isinstance(filled, (int, float)) and filled < FILL_MIN:
        out.append("empty space")
    if measure.get("cut"):
        out.append("words cut")
    if measure.get("unreadable"):
        out.append("hard to read")
    if measure.get("faces_cut"):
        out.append("head cut")
    if measure.get("faces_covered"):
        out.append("words on a face")
    if not photo:
        out.append("no picture")
    elif background and subject:
        out.append("stock picture")
    return out


OWN_SOURCES = ("tmdb", "steam", "repo")       # the subject's own page: its picture is about the story by itself
WORDS_ON_PHOTO = ("photo",)                   # the only look whose words sit on the photo itself


def review(settings, pool, home, image: str, measure: dict, *, about: str, subject: str, rules: str,
           photo: dict | None, background: bool, faces_known: bool | None = None) -> dict:
    """The critic's verdict on a drawn card: {"score" 1-10, "problems", "fix", "note", "by" (ai or code), "ok",
    "filled"}. "ok" when the score is PASS or more and no HARD problem was found. What the AI says that code knows to
    be wrong is left out (his two cards of 7 Dec: it called the film's own TMDB still "a generic collage" and saw
    words on faces where none were): "not about the story" for a picture from the subject's own page, "words on a
    face" and "hard to read" where the words are not on the photo. When all it named was left out, its score counts
    as a pass. A card drawn by design.py (1.10.0) carries code's measures of every word's contrast and of the faces:
    then "hard to read" is code's to say, and "words on a face" too where the faces were found (`faces_known`)."""
    look = str(measure.get("look") or "")
    filled = measure.get("filled")
    problems: list[str] = measured(measure, photo, background, subject)
    own = bool(photo) and str(photo.get("source") or "") in OWN_SOURCES
    kit2 = "contrast" in measure
    on_photo = look in WORDS_ON_PHOTO and not (kit2 and faces_known)
    got = _see(settings, pool, home, image, REVIEW_PROMPT.format(
        about=about, subject=subject or "the story's subject", rules=(rules or "(none written yet)")[:12000],
        credit=(f"{photo.get('credit')}, the subject's own page" if own else str(photo.get("credit") or "a web search"))
        if photo else "no photo", faces="checked: none" if not on_photo else "the faces were found first and kept clear",
        filled=f"{round((filled or 0) * 100)}%", problems=", ".join(PROBLEMS), fixes=", ".join(FIXES)))
    score, fix, note, by = None, "", "", "code"
    if got:
        by = "ai"
        try:
            score = max(1, min(10, int(round(float(got.get("score"))))))
        except (TypeError, ValueError):
            score = None
        said = [str(x).strip().lower() for x in got.get("problems") or [] if isinstance(x, str)]
        known_wrong = {"picture not about the story"} if own else set()
        if not on_photo:
            known_wrong |= {"words on a face", "hard to read"}
        if kit2:
            known_wrong |= {"hard to read"}             # every word was measured against the hardest pixel behind it
        kept = [x for x in said if x in PROBLEMS and x not in MEASURED and x not in known_wrong]
        problems += [x for x in kept if x not in problems]
        if said and not kept and score is not None:
            score = max(score, PASS)                    # all it named, code knows better
        fix = str(got.get("fix") or "").strip().lower()
        note = " ".join(str(got.get("note") or "").split())[:180]
        if "empty space" not in problems and re.search(r"\b(empty|blank|unused|wasted)\b", note, re.I):
            note = ""                                   # code measured the space as used: the AI's guess is wrong
        if kit2 and "hard to read" not in problems and re.search(
                r"hard to read|difficult to read|not readable|unreadable|low contrast", note, re.I):
            note = ""                                   # code measured every word against what is behind it
        if kit2 and faces_known and not {"words on a face", "head cut", "small photo on a face"} & set(problems) and \
                re.search(r"\b(over|on|covers?|covering|across)\b[^.]*\bface", note, re.I):
            note = ""                                   # code found the faces and measured them clear
    if score is None:
        score = 8 if not problems else 5
    if any(p in HARD for p in problems):
        score = min(score, PASS - 1)
    if fix not in FIXES or (fix == "good" and problems):
        fix = ("two pictures" if "empty space" in problems else
               "other picture" if set(problems) & {"picture not about the story", "poor picture",
                                                   "words or watermark on the picture", "stock picture"} else
               "other look" if problems else "good")
    if "small photo on a face" in problems and fix in ("good", "two pictures"):
        fix = "other look"
    return {"score": score, "problems": problems, "fix": fix, "note": note, "by": by,
            "ok": score >= PASS and not any(p in HARD for p in problems), "filled": filled}


def line(verdict: dict | None) -> str:
    """The critic's line on his preview card."""
    if not verdict:
        return ""
    head = f"Critic: {verdict.get('score')}/10"
    if verdict.get("rounds", 1) > 1:
        head += f" after {verdict['rounds']} drawings"
    weak = [p for p in verdict.get("problems") or []]
    if weak:
        head += " · still weak: " + ", ".join(weak)
    if verdict.get("note"):
        head += f" · {verdict['note']}"
    if verdict.get("by") == "code":
        head += " (the AI that sees pictures didn't answer: code's checks only)"
    return head
