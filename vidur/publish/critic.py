"""The critic of Vidur's Instagram posts (1.9.2). His word, 7 Dec 2026: "I also want you to have a critic which review
your post before me. So I want you to make that logic and setup as well."

It works like a painter and a commenter (the way some poster-making systems work: draw, look, fix, until it is good
or the tries run out). Before a post reaches him it is looked at twice:
1. By code, which measures what an AI would only guess: how much of the square something real covers (card.post's
   measure; under FILL_MIN is "empty space", his word on the Gaming Things card: "you are not utilizing the space"),
   words cut short, no picture at all, and a stock photo of the story's world when the story is about a film, game,
   product or person that has pictures of its own (his word on the ALL THINGS card: "you clearly find a lot of picture
   related to Doomsday … what's stopping your creativity?").
2. By the AIs that see pictures (since 1.24.0 two of Google's small free ones, NVIDIA's behind them): the finished
   card, with plain yes/no questions about the photo in it (QUESTIONS): is it about the story, is it broken, unclear,
   half empty, a face cut, another page's words on it. Code makes the verdict of the answers: one "yes" is a problem.
A card that doesn't pass is drawn again with the fix (another picture, two pictures, another look), ROUNDS drawings at
most (igpost._draw); the best one goes to him, and his preview card carries the critic's line.

The same AIs pick the post's picture first: the pictures found (picture.gather) on one numbered sheet, then the best
ones each by itself (_clean, 1.24.0), before our own words are on it. When no AI can look, the code's checks alone decide. An AI is often too sure about pictures (it may see problems that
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
MEASURED = ("empty space", "words cut", "no picture", "stock picture", "words on a face", "hard to read")   # by code
FIXES = ("good", "other picture", "two pictures", "other look")

# What the AIs that see pictures are asked about a finished card (1.24.0, 23 Dec 2026): plain yes/no questions, each with
# the problem a "yes" names; code decides the rest. The old question (a score, problems from a list, a fix) needed a big
# model: the free small ones passed a broken picture with 9/10 and failed good cards on old knowledge ("Modern Warfare 4
# does not exist"). With these, two small ones together found 7 of the 8 bad cards of 19-23 Dec, and no fault in 8 good.
QUESTIONS = (
    ("unrelated", "picture not about the story",
     "the photo shows an ordinary place, an ordinary person or something else, not {subject} itself or a scene, "
     "character, logo or product of it"),
    ("others_words", "words or watermark on the picture",
     "the watermark, site name, channel logo, headline or numbers of ANOTHER page that are printed inside the photo, "
     "copied as written; \"\" when there are none. Not our own words, and not the maker's own name or title on its "
     "product, poster or logo"),
    ("damaged", "broken picture",
     "the photo is broken: stripes, streaks, blocks, jagged edges, missing parts"),
    ("empty", "little of the picture seen",
     "most of the photo is blank, or its main thing is cut off so that little of it is seen"),
    ("unclear", "unclear picture", "someone scrolling past could not tell what the photo shows"),
    ("head_cut", "head cut",
     "the main person's or character's face is cut by the photo's edge, so that the eyes or the mouth are missing"),
)
COVERS = ("covers", "small photo on a face",
          "the small photo with the white border hides a face, or the main person or thing, of the big photo")
FAULTS = {k: problem for k, problem, _ in (*QUESTIONS, COVERS)}
PROBLEMS = ("empty space", "words cut", "words on a face", "hard to read", "stock picture", "no picture",
            *FAULTS.values())
HARD = ("empty space", "words cut", "words on a face", "head cut", "hard to read", "picture not about the story",
        "broken picture", "small photo on a face")       # 12 Dec 2026: Doom's small photo hid Thor's face (his word)
OTHER_PICTURE = ("picture not about the story", "broken picture", "unclear picture", "words or watermark on the picture",
                 "stock picture")                        # these ask for another picture, the rest for another look

PICK_PROMPT = (
    "These numbered pictures were found for one Instagram post about: {about}\n"
    "Judge each one as the post's main picture. Does it clearly show {subject} itself (a still or poster of the film "
    "or show, the game's art or a screenshot, the product, the person)? Is it sharp and good-looking? Is it free of "
    "other sites' words, logos, watermarks and price tags, and not a collage, a web page or a social media post? "
    "{art} A generic stock photo that doesn't show {subject} scores 3 or less. Your knowledge may be older than the news: "
    "never mark a picture down because the thing is not out yet or does not exist.\n"
    'Answer only with JSON: {{"scores": {{"1": 0 to 10, "2": 0 to 10, ...}}, "best": the number of the best picture, '
    '"second": the number of another good picture of {subject} that would look good beside it, or 0}}')

CHECK_PROMPT = (
    "This is a finished Instagram news card. The big words, the small line, the coloured labels, the account's name, the "
    "source line and the small round picture of a man in a turban were added by us and are right: never judge them, and "
    "never judge whether the news is true or the thing exists (your knowledge may be older than the news). Look ONLY at "
    "the photo in the card{two}. The news is about {subject}: {about}\n"
    "First say what you see, then answer each question with true or false (others_words: with the words); true only "
    "when you clearly see it:\n"
    "- shows: what the photo shows, in one plain sentence.\n{questions}\n"
    'Answer only with JSON: {{"shows": "...", {keys}}}')


def check_prompt(about: str, subject: str, two: bool = False, nested: bool = False) -> str:
    """The questions about one finished card (`two`: two photos are on it; `nested`: the second is a small one over the
    first, and only then the question about it)."""
    subject = subject or "the story"
    asks = [*QUESTIONS, *([COVERS] if nested else [])]
    return CHECK_PROMPT.format(
        subject=subject, about=about, two=" (there are two photos: judge both)" if two else "",
        questions="\n".join(f"- {k}: {q.format(subject=subject)}." for k, _, q in asks),
        keys=", ".join(f'"{k}": ' + ('""' if k == "others_words" else "false") for k, _, _ in asks))


# One found photo, before anything is drawn on it (1.24.0): every word in it is somebody else's here, which no AI can tell
# on the finished card (another page's "₹232.25 CR" graphic stood under our "Rs 451 crore", 22 Dec 2026).
PHOTO_PROMPT = (
    "This picture was found for an Instagram news post about {subject}: {about}\n"
    "Never judge whether the thing exists or is out yet (your knowledge may be older than the news). First say what you "
    "see, then answer; true only when you clearly see it:\n"
    "- shows: what the picture shows, in one plain sentence.\n"
    "- mark: a watermark, site name, channel logo or handle of someone other than the maker of {subject}, copied as "
    "written; \"\" when there is none (the maker's own name or title on its product, poster or logo is fine).\n"
    "- graphic: true when it is another page's own post, news card, chart, price tag, web page, app screenshot or video "
    "thumbnail with its own headline or numbers written on it, not a plain photo, film still, official poster or "
    "product picture.\n"
    "- unrelated: true when it shows an ordinary place, an ordinary person or something else, not {subject} itself or a "
    "scene, character, logo or product of it.\n"
    "- damaged: true when it is broken, badly blurred or stretched.\n"
    "- unclear: true when someone scrolling past could not tell what it shows (nearly all black, or nothing to see).\n"
    "- title: the big title, name or logo lettering printed in the picture, copied as written; \"\" when there is none "
    "(small letters on a product, a shirt or a sign don't count).\n"
    'Answer only with JSON: {{"shows": "...", "mark": "", "title": "", "graphic": false, "unrelated": false, "damaged": false, '
    '"unclear": false}}')
PHOTO_FAULTS = ("graphic", "mark", "unrelated", "damaged", "unclear")
MAKERS = frozenset("marvel studios studio pictures films film movies entertainment productions games game netflix prime "
                   "video imax official trailer teaser poster the of and".split())


def photo_faults(answers: list[dict], about: str, subject: str, own: bool = False) -> list[str]:
    """What is wrong with a found photo, from the AIs' answers to PHOTO_PROMPT ([] when nothing, or nobody looked). One
    "yes" is enough, except for "graphic": both must say it (on 41 good photos, 23 Dec 2026, one AI alone called four
    makers' own banners a graphic; the real ones were called so by both). `own`: the photo comes from the subject's own
    page, so it is about the subject and its marks are the maker's."""
    ours = _tokens(about, subject) | MAKERS
    out = []
    for key in PHOTO_FAULTS:
        if own and key in ("mark", "unrelated"):
            continue
        yes = sum(1 for a in answers if a.get(key) is True or (key == "mark" and isinstance(a.get(key), str)
                                                               and _others(a[key], ours)))
        if yes >= (2 if key == "graphic" else 1):
            out.append(key)
    return out


def _others(said: str, ours: set[str]) -> bool:
    """Whether copied words are somebody else's: at least one real word that isn't ours, nor nearly (an AI misreads a
    letter: "VAVA" for LAVA)."""
    from difflib import SequenceMatcher
    for w in _tokens(said) - {"none", "null", "false"}:
        if len(w) >= 3 and not any(SequenceMatcher(None, w, o).ratio() >= 0.7 for o in ours if len(o) >= 3):
            return True
    return False


def _tokens(*texts) -> set[str]:
    return set(re.findall(r"\w+", " ".join(str(x or "") for x in texts).lower()))


def _yes(answer: dict, key: str, ours: set[str]) -> bool:
    """Whether an answer names this fault. Another page's words count only when they are not all our own (`ours`: every
    word written on the card): on 50 cards (23 Dec 2026) a plain yes/no took the card's own label for a watermark ten
    times, so the AI copies the words and code compares them."""
    said = answer.get(key)
    if key != "others_words" or isinstance(said, bool):
        return said is True
    return _others(str(said or ""), ours)


def _json(text: str) -> dict | None:
    m = re.search(r"\{.*\}", text or "", re.S)
    try:
        got = json.loads(m.group(0)) if m else None
    except ValueError:
        return None
    return got if isinstance(got, dict) else None


def _look(settings, pool, home, path: str, prompt: str, max_out: int, most: int, asks) -> list:
    """A small copy of the picture shown with the prompt, once for each (role, spares too) in `asks`: [(the model, its
    JSON answer or None)]. A model that already answered isn't asked again; ai.NoEyes when nobody could look."""
    small = card.small_copy(settings, path, str(Path(home) / "out" / "instagram" / "photos" /
                                               f"{Path(path).stem}-critic.jpg"), most=most)
    if not small:
        return []
    try:
        data = Path(small).read_bytes()
    finally:
        Path(small).unlink(missing_ok=True)
    out, down = [], None
    for role, spares in asks:
        if any(m == (settings.get(f"ai.{role}") or {}).get("model") for m, _ in out):
            continue                            # it answered already, for the first one
        try:
            reply = ai.see(prompt, data, settings=settings, pool=pool, max_out=max_out, role=role, backup=spares)
        except ai.NoEyes as e:
            down = e
            continue
        except ai.AIError:
            continue
        out.append((reply.model, _json(reply.text)))
    if down and not out:
        raise down
    return out


def _see(settings, pool, home, path: str, prompt: str, max_out: int = 400, most: int = 768,
         down: bool = False) -> dict | None:
    """Ask the AI that sees pictures about one picture (a small copy of it); its JSON answer, or None. With `down`,
    ai.NoEyes is raised when no such AI could be reached (nobody looked: not the picture's fault)."""
    if pool is None:
        return None
    try:
        got = _look(settings, pool, home, path, prompt, max_out, most, [("looker", True)])
    except ai.NoEyes:
        if down:
            raise
        return None
    return got[0][1] if got else None


def _opinions(settings, pool, home, path: str, prompt: str) -> list[dict]:
    """Two AIs' answers about one finished card, each asked by itself ([] when none could look)."""
    if pool is None:
        return []
    try:
        got = _look(settings, pool, home, path, prompt, 500, 768, [("looker", True), ("looker_second", False)])
    except ai.NoEyes:
        return []
    return [x for _, x in got if x]


ART_OK = "Good fan art is welcome."
ART_FILM = ("Only a picture from this very film or series counts: its stills, posters, or its cast in it. Fan art, "
            "a drawing, a cartoon or a picture from another film or version of the same story scores 2 or less (his "
            "word, 12 Dec 2026, on an animated god used for the Ramayana film).")


def pick(settings, pool, home, photos: list[dict], about: str, subject: str, kind: str = "") -> list[dict]:
    """The pictures found, best first, as the AI that sees pictures judged them on one numbered sheet. Each gets its
    "score"; the one the AI would put beside the best becomes the best one's "partner". A picture scored under 3 is
    left out while a better one is left. Then the best ones are looked at one by one (_clean, 1.24.0): a photo with a
    fault scores 2 at most. Without an AI's answer the order found stays."""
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
        return _clean(settings, pool, home, photos, about, subject, kind)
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
    keep = _clean(settings, pool, home, [photos[k - 1] for k in order], about, subject, kind)
    beside = photos[second - 1] if second and second != best else None
    if beside is not None and any(p is beside for p in keep[1:]) and beside["score"] >= GOOD_PICTURE and \
            not beside.get("titled"):
        keep[0]["partner"] = beside
    return keep


CLEAN = 3                # photos without a fault that are enough for one post (igpost._options draws the first three)
MOST_LOOKS = 6           # photos looked at one by one for one post, at most (two calls each)
FAULTY = 2.0             # the score of a photo with a fault, at most
TITLED = 3               # points a photo with a big title in it goes back in the order: a card shows a part of the photo,
                         # and "vivo V80 FE" becomes "80 FE" (5 of the 8 cards a blind reviewer refused, 23 Dec 2026)


def _titled(said, kind: str) -> bool:
    """Whether the copied lettering is a big title. On a product one word is only the brand's name on its back."""
    words = [w for w in re.findall(r"\w+", str(said or "").lower()) if w not in ("none", "null", "false")]
    if not re.search(r"\w{3}|\w \w \w", " ".join(words)):
        return False
    return len(words) > 1 or str(kind).lower() in ("movie", "tv", "game")


def _clean(settings, pool, home, ranked: list[dict], about: str, subject: str, kind: str = "") -> list[dict]:
    """The ranked photos, each of the best looked at by itself by both AIs (PHOTO_PROMPT) until CLEAN have no fault and no
    title. Those with a fault ("faults") go behind the rest, and are left out while a better one is left, like every
    photo under 3. One with a big title in it ("titled") only goes TITLED points back: a poster is still a good picture."""
    clean = 0
    top = max([p.get("score", GOOD_PICTURE) for p in ranked], default=GOOD_PICTURE)
    place = {id(p): top if k == 0 else p.get("score", GOOD_PICTURE) for k, p in enumerate(ranked)}
    for p in ranked[:MOST_LOOKS]:
        if clean >= CLEAN:
            break
        answers = _opinions(settings, pool, home, p["path"], PHOTO_PROMPT.format(
            about=about, subject=subject or "the story"))
        if not answers:
            continue
        p["faults"] = photo_faults(answers, about, subject, str(p.get("source") or "") in OWN_SOURCES)
        if p["faults"]:
            p["score"] = min(p.get("score", FAULTY), FAULTY) - 0.1 * len(p["faults"])
        p["titled"] = any(_titled(a.get("title"), kind) for a in answers)
        if p["titled"]:
            place[id(p)] -= TITLED
        elif not p["faults"]:
            clean += 1
    ranked = sorted(ranked, key=lambda p: (len(p.get("faults") or []), -place[id(p)]))     # stable: else the order stays
    keep = [p for p in ranked if p.get("score", GOOD_PICTURE) >= 3] or ranked[:1]
    for p in ranked:
        if p not in keep:
            Path(p["path"]).unlink(missing_ok=True)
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


def review(settings, pool, home, image: str, measure: dict, *, about: str, subject: str, photo: dict | None,
           background: bool, second: dict | None = None, nested: bool = False, words=()) -> dict:
    """The critic's verdict on a drawn card: {"score" 1-10, "problems", "fix", "note", "by" (ai or code), "looks" (how
    many AIs looked), "ok", "filled"}. Code measures what it can (measured()); two AIs that see pictures answer the plain
    questions (QUESTIONS), and one "yes" is enough to name a problem: a false alarm costs one more drawing, a miss goes
    out. What code knows better is left out: a picture from the subject's own page (its film's TMDB still) is about the
    story and its words are the maker's; a photo already looked at by itself without a fault (_clean) has no other page's
    words; a calm photo behind the words (`background`) isn't meant to be about the story (measured() says "stock
    picture"); and the card's own words (`words`) are no other page's. "ok" when nothing is named: 9 when two looked, 8
    when one did, 7 when none could (code's checks alone). `second`: the second photo on the card; `nested`: it is a
    small one over the first."""
    problems: list[str] = measured(measure, photo, background, subject)
    answers = _opinions(settings, pool, home, image, check_prompt(about, subject, second is not None, nested)) if photo else []
    ours = _tokens(about, subject, *(words or ())) | MAKERS
    pictures = [p for p in (photo, second) if p]
    own = background or all(str(p.get("source") or "") in OWN_SOURCES for p in pictures)
    known = {"unrelated": own, "covers": not nested,
             "others_words": all(str(p.get("source") or "") in OWN_SOURCES or p.get("faults") == [] for p in pictures)}
    note = ""
    for key, problem in FAULTS.items():
        said = [a for a in answers if _yes(a, key, ours)]
        if not said or problem in problems or known.get(key):
            continue
        problems.append(problem)
        note = note or " ".join(str(said[0].get("shows") or "").split())[:160]
        if key == "others_words" and isinstance(said[0][key], str):
            note = f"{note} (on it: {' '.join(said[0][key].split())[:60]})"
    if problems:
        score = max(1, 6 - len(problems))
        fix = ("two pictures" if "empty space" in problems else
               "other picture" if set(problems) & set(OTHER_PICTURE) else "other look")
    else:
        score, fix = PASS + min(2, len(answers)), "good"
    return {"score": score, "problems": problems, "fix": fix, "note": f"The photo: {note}" if note else "",
            "by": "ai" if answers else "code", "looks": len(answers),
            "ok": score >= PASS and not any(p in HARD for p in problems), "filled": measure.get("filled")}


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
