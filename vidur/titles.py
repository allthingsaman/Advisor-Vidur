"""The title check: one title (and its thumbnail text) against plain rules and against what works in the niche.

Plain code, no AI and no score. The rules are craft rules (length, the topic early, a number or a name, stars on
swear words, a short thumbnail that doesn't repeat the title). The niche part is facts with counts: of the watched
channels' videos in the last 90 days, how many titles like this one were hits. Those are patterns, never tested,
and every message says so.

On Telegram: /titlecheck [channel:] <title> | <thumbnail text>. On the laptop: python -m vidur title "…".
"""
from __future__ import annotations

import re
import time

from . import channels as channels_mod
from . import label, lang
from .score import outliers

DAY = 86400
PHONE = 40                 # about what a phone shows of a title in the feed
DESKTOP = 60               # about what a computer shows before it cuts the title
YOUTUBE_MAX = 100          # YouTube refuses a longer title
THUMB_BEST = 3             # thumbnail words: 3 or fewer is best, 4 is the most
PATTERN_DAYS = 90
MIN_GROUP = 30             # a pattern is shown only when both sides have at least this many videos
LONG_TITLE = 60

VAGUE = ("shocking", "amazing", "unbelievable", "crazy", "insane", "epic", "mind blowing", "mindblowing", "must watch",
         "won't believe", "wont believe", "hosh ud", "dimag hil", "rongte khade", "kuch aisa", "omg")
# Swear words that need stars in a title (his rule: spoken as he says them, starred on screen).
STRONG_GAALI = frozenset("""bc mc bsdk bkl chutiya chutiye chutiyapa chootiya chootiye chootiyapa bhosdi bhosdike
bhosadi bhosadike bhosdiwale madarchod behenchod bhenchod behnchod lavde lode lodu gandu gaandu jhaat bakchodi
bakchod""".split())
PLAIN = frozenset("""hai hain ki ke ka ko se ne to toh ye yah yeh vo wo aur mein me main bhi hi nahi nahin kya the a an
of and in on is it for to this that with vs ab jo par pe kar ho""".split())
EMOJI = re.compile("[\U0001F300-\U0001FAFF☀-➿⭐⭕]")
TOKEN = re.compile(r"[a-z0-9*]+")
CAPS_WORD = re.compile(r"\b[A-Z]{4,}\b")
SPLIT = re.compile(r"\|\||//|\|")

# What each pattern looks at: (key, the name of the side the title is on, the name of the other side, test).
FEATURES = (
    ("lang", "Hinglish or Hindi title", "English title", lambda t: lang.title_lang(t) in ("hi", "hinglish")),
    ("number", "with a number", "no number", lambda t: bool(re.search(r"\d", t))),
    ("question", "with a question (?)", "no question", lambda t: "?" in t),
    ("emoji", "with an emoji", "no emoji", lambda t: bool(EMOJI.search(t))),
    ("caps", "with a CAPS word", "no CAPS word", lambda t: bool(CAPS_WORD.search(t))),
    ("split", "two parts (|| or //)", "one part", lambda t: bool(SPLIT.search(t))),
    ("long", f"{LONG_TITLE}+ characters", f"up to {LONG_TITLE} characters", lambda t: len(t) > LONG_TITLE),
)


def split_prefix(text: str) -> tuple[str | None, str]:
    """'gaming: GTA 6 ka leak' -> ('gaming', 'GTA 6 ka leak'). Whether the word is really a channel is decided later:
    "Avengers: Doomsday Review" is a title with a colon in it."""
    text = (text or "").strip()
    m = re.match(r"^([A-Za-z][\w ]{0,20}?)\s*:\s+(.+)$", text, re.S)
    return (m[1].strip(), m[2].strip()) if m else (None, text)


def split_thumb(text: str) -> tuple[str, str | None]:
    """'GTA 6 ka leak || Vice City | MAP LEAK' -> ('GTA 6 ka leak || Vice City', 'MAP LEAK'). The thumbnail text comes
    after the last lone "|"; his own titles use "||" and "//", which never split."""
    parts = re.split(r"(?<!\|)\|(?!\|)", (text or "").strip())
    if len(parts) > 1:
        return "|".join(parts[:-1]).strip(), (parts[-1].strip() or None)
    return (text or "").strip(), None


def words(text: str) -> list[str]:
    return TOKEN.findall((text or "").lower())


def niche_topics(settings, conn, own: dict, now: int) -> list[str]:
    """The topics the channels watched for this channel made videos on in the last 90 days, most used first."""
    group = channels_mod.group(settings, conn, own["slug"])
    if not group:
        return []
    marks = ",".join("?" * len(group))
    rows = conn.execute(f"SELECT topic, COUNT(*) n FROM videos WHERE channel_id IN ({marks}) AND topic IS NOT NULL "
                        f"AND topic != ? AND published_at > ? GROUP BY topic ORDER BY n DESC",
                        (*group, label.GENERAL, now - PATTERN_DAYS * DAY)).fetchall()
    return [r["topic"] for r in rows]


def topic_in(title: str, topics: list[str]) -> str | None:
    """The longest known topic whose words stand together in the title."""
    key = f" {label.topic_key(title)} "
    found = [t for t in topics if t and f" {t} " in key]
    return max(found, key=len) if found else None


def guess_channel(settings, conn, title: str, now: int) -> tuple[dict | None, str | None]:
    """The channel whose niche knows the title's topic best: (channel, topic), or (None, None)."""
    best = (None, None, 0)
    for own in settings.channels("own"):
        topics = niche_topics(settings, conn, own, now)
        topic = topic_in(title, topics)
        if topic:
            weight = len(topics) - topics.index(topic)          # how high the topic sits in that niche
            if weight > best[2]:
                best = (own, topic, weight)
    return best[0], best[1]


def rules(title: str, thumb: str | None, topic: str | None, topic_name: str | None) -> list[tuple[bool, str]]:
    """The craft rules, each (fine?, the line to show)."""
    out = []
    n = len(title)
    if n > YOUTUBE_MAX:
        out.append((False, f"{n} characters: YouTube does not accept a title longer than {YOUTUBE_MAX}"))
    elif n > DESKTOP:
        out.append((False, f"{n} characters: a computer cuts it after ~{DESKTOP}. A phone shows the first ~{PHONE}: "
                           f"\"{title[:PHONE].rstrip()}…\""))
    elif n > PHONE:
        out.append((True, f"{n} characters: shows in full on a computer; a phone shows the first ~{PHONE}: "
                          f"\"{title[:PHONE].rstrip()}…\""))
    else:
        out.append((True, f"{n} characters: shows in full even on a phone"))
    if topic:
        first = topic.split()[0]
        m = re.search(rf"(?<![a-z0-9]){re.escape(first)}(?![a-z0-9])", title.lower())
        where = m.start() if m else None
        if where is not None and where < PHONE:
            out.append((True, f"Topic \"{topic_name}\" is in the first {PHONE} characters"))
        else:
            out.append((False, f"Topic \"{topic_name}\" comes late: bring it into the first {PHONE} characters"))
    rest = title.lower()
    if topic:                                                   # the 6 in "GTA 6" is the name, not a number
        rest = re.sub(r"\s+".join(map(re.escape, topic.split())), " ", rest)
    has_number = bool(re.search(r"\d", rest))
    months = re.search(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b", title.lower())
    if has_number or topic or months:
        out.append((True, "Has a number, name or date" + (" (" + ", ".join(
            x for x in (topic_name if topic else None, "number" if has_number else None,
                        "date" if months else None) if x) + ")")))
    else:
        out.append((False, "No number, name or date: any one of them makes a title concrete"))
    low = title.lower()
    vague = [v for v in VAGUE if re.search(rf"(?<![a-z]){re.escape(v)}(?![a-z])", low)]
    if vague:
        out.append((False, "Vague word: " + ", ".join(f"\"{v}\"" for v in vague)
                    + ". A number, name or date works better"))
    gaali = [w for w in words(title) if w in STRONG_GAALI]
    if gaali:
        out.append((False, "Swear word without stars: " + ", ".join(f"\"{w}\"" for w in gaali)
                    + ". Put stars in the title (like ch***ya)"))
    counted = [w for w in words(title) if len(w) >= 3 and w not in PLAIN]
    twice = sorted({w for w in counted if counted.count(w) > 1})
    if twice:
        out.append((False, "Word used twice: " + ", ".join(f"\"{w}\"" for w in twice)))
    if thumb:
        tw = [w for w in thumb.split() if re.search(r"\w", w)]
        if len(tw) <= THUMB_BEST:
            out.append((True, f"Thumbnail: {len(tw)} word{'' if len(tw) == 1 else 's'}"))
        elif len(tw) == THUMB_BEST + 1:
            out.append((True, f"Thumbnail: {len(tw)} words, fine; {THUMB_BEST} or fewer is better"))
        else:
            out.append((False, f"Thumbnail: {len(tw)} words, too many; keep it to {THUMB_BEST} or fewer"))
        title_words = set(counted)
        same = sorted({w for w in words(thumb) if len(w) >= 3 and w not in PLAIN and w in title_words})
        if same:
            out.append((False, "Thumbnail repeats words from the title: " + ", ".join(f"\"{w}\"" for w in same)
                        + ". Make them work together, not repeat each other"))
        else:
            out.append((True, "Thumbnail does not repeat the title"))
    return out


def niche_videos(settings, conn, own: dict, now: int) -> list[dict]:
    """The watched channels' settled videos of the last 90 days, each with its title, kind and x normal."""
    group = channels_mod.group(settings, conn, own["slug"])
    if not group:
        return []
    marks = ",".join("?" * len(group))
    rows = conn.execute(
        f"""SELECT v.title, v.kind, v.views, v.channel_id, v.topic, c.name AS channel FROM videos v
            JOIN channels c ON c.id = v.channel_id
            WHERE v.channel_id IN ({marks}) AND v.kind IN ('long', 'short') AND v.views IS NOT NULL
              AND v.status IS NULL AND v.ignored = 0 AND v.published_at > ? AND v.published_at <= ?""",
        (*group, now - PATTERN_DAYS * DAY, now - outliers.SETTLE_DAYS * DAY)).fetchall()
    normals: dict = {}
    out = []
    for r in rows:
        key = (r["channel_id"], r["kind"])
        if key not in normals:
            normals[key] = outliers.normal(conn, r["channel_id"], r["kind"], now)[0]
        usual = normals[key]
        if usual and r["title"]:
            out.append({**dict(r), "times": r["views"] / usual})
    return out


def patterns(settings, videos: list[dict], title: str | None = None) -> list[dict]:
    """For each feature: the hit share of titles with it and without it, for long videos and for Shorts."""
    hit = settings.get("ideas.hit_score")
    out = []
    for key, yes_name, no_name, test in FEATURES:
        sides = {}
        for kind in ("long", "short"):
            group = [v for v in videos if v["kind"] == kind]
            yes = [v for v in group if test(v["title"])]
            no = [v for v in group if not test(v["title"])]
            if len(yes) >= MIN_GROUP and len(no) >= MIN_GROUP:
                sides[kind] = {"yes": (sum(v["times"] >= hit for v in yes), len(yes)),
                               "no": (sum(v["times"] >= hit for v in no), len(no))}
        if sides:
            out.append({"key": key, "yes_name": yes_name, "no_name": no_name, "sides": sides,
                        "mine": test(title) if title is not None else None})
    return out


def _share(pair: tuple[int, int]) -> str:
    hits, n = pair
    return f"{round(100 * hits / n)}% of {n:,}"


def pattern_lines(found: list[dict], kinds=("long", "short")) -> list[str]:
    out = []
    names = {"long": "long", "short": "Shorts"}
    for p in found:
        shown = [k for k in kinds if k in p["sides"]]
        if not shown:
            continue
        mine = p["mine"]
        first, second = ("yes", "no") if mine is not False else ("no", "yes")
        label_of = {"yes": p["yes_name"], "no": p["no_name"]}
        part = lambda side: label_of[side] + (" (like yours)" if mine is not None and side == first else "") + ": " + \
            ", ".join(f"{names[k]} {_share(p['sides'][k][side])}" for k in shown)          # noqa: E731
        out.append(f"- {part(first)} · {part(second)}")
    return out


def top_on_topic(videos: list[dict], topic: str, n: int = 3) -> list[dict]:
    return sorted((v for v in videos if v["topic"] == topic), key=lambda v: -v["times"])[:n]


def check(settings, conn, text: str, now: int | None = None, channel=None) -> dict:
    """Everything the message needs. Raises ValueError with a plain reply when the title is missing or the channel
    can't be told."""
    from . import cards                                          # cards imports ideas; kept out of import time
    now = int(now if now is not None else time.time())
    word, body = split_prefix(text)
    own = channel
    if own is None and word:
        own = cards.which_channel(settings, conn, word)
        if own is None:
            body = (text or "").strip()                         # the colon was part of the title
    title, thumb = split_thumb(body)
    if not title:
        raise ValueError("What is the title? Write it like this: "
                         "/titlecheck GTA 6 ka naya leak // Vice City map | MAP LEAK")
    topic = None
    if own is None:
        own, topic = guess_channel(settings, conn, title, now)
        if own is None:
            names = ", ".join(c["niche"] for c in settings.channels("own"))
            raise ValueError(f"Which channel is this title for? I couldn't tell from the topic. Write it like this: "
                             f"/titlecheck gaming: <title> | <thumbnail> (channels: {names}).")
    else:
        topic = topic_in(title, niche_topics(settings, conn, own, now))
    topic_name = label.name_of(conn, topic) if topic else None
    videos = niche_videos(settings, conn, own, now)
    return {"own": own, "title": title, "thumb": thumb, "topic": topic, "topic_name": topic_name,
            "rules": rules(title, thumb, topic, topic_name), "videos": len(videos),
            "patterns": patterns(settings, videos, title),
            "top": top_on_topic(videos, topic) if topic else []}


def message(settings, got: dict) -> str:
    hit = settings.get("ideas.hit_score")
    head = f"Title check · {got['own']['name']}"
    out = [head, f"\"{got['title']}\""
           + (f" + thumbnail \"{got['thumb']}\"" if got["thumb"] else " (no thumbnail text given)"), ""]
    out += [("✓ " if ok else "✗ ") + line for ok, line in got["rules"]]
    if got["patterns"]:
        out += ["", f"WHICH TITLES WORKED IN THIS NICHE (last {PATTERN_DAYS} days, {got['videos']:,} videos; hit = "
                    f"{hit:g}x that channel's normal or more)"]
        out += pattern_lines(got["patterns"])
        out.append("These are patterns, not tested: take them as a hint; the decision is yours.")
    elif got["videos"]:
        out += ["", f"Too few videos in this niche for patterns yet ({got['videos']})."]
    if got["top"]:
        out += ["", f"BEST PERFORMERS ON {got['topic_name'].upper()}"]
        out += [f"- \"{v['title'][:80]}\" · {v['channel']} · {v['times']:.1f}x" for v in got["top"]]
    return "\n".join(out)


def pack_lines(settings, conn, own: dict, kind: str, now: int) -> list[str]:
    """The niche's title patterns for a script pack, for one kind of video ("long" or "short")."""
    videos = niche_videos(settings, conn, own, now)
    found = patterns(settings, videos)
    kinds = ("short",) if kind == "short" else ("long",)
    lines = pattern_lines(found, kinds)
    if not lines:
        return []
    hit = settings.get("ideas.hit_score")
    return [f"Of the watched channels' {'Shorts' if kind == 'short' else 'long videos'} in the last {PATTERN_DAYS} days, "
            f"the share that were hits ({hit:g}x their channel's normal or more), by how the title is written. "
            "Patterns, not tested: a hint, not a rule.", ""] + lines
