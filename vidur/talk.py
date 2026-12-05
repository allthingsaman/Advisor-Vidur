"""How the owner talks on camera, measured from transcripts of his own videos. Plain code, no AI.

The transcripts are copies of the ones his clipping tool made (one file per video, named by the video's id, like
TUCOQmoZZeY.txt) in the data folder's voice/transcripts/. Each line looks like "[12.81-13.31] Achchha." Only a video
the database says is on one of his own channels is read; anything else is skipped and named.

The numbers feed his on-camera voice card (cards/voice-on-camera.md), which Claude Code writes from them and from
reading the transcripts. `python -m vidur voice` prints them and saves them to voice/measured.md.
"""
from __future__ import annotations

import re
import statistics
from collections import Counter
from pathlib import Path

FOLDER = "voice/transcripts"
REPORT = "voice/measured.md"
LINE = re.compile(r"^\[(\d+(?:\.\d+)?)-(\d+(?:\.\d+)?)\]\s*(.+?)\s*$")
VIDEO_ID = re.compile(r"([A-Za-z0-9_-]{11})\.txt$")
WORD = re.compile(r"[a-z]+")
EDGE_SECONDS = 20          # the opening and the ending are the lines in the first and last 20 seconds
PHRASE_SHARE = 0.25        # a phrase counts as his when it comes up in at least a quarter of the videos

# Words too common to make a phrase his own. A phrase made only of these is left out.
COMMON = frozenset("""hai hain ki ke ka ko se ne to toh ye yah yeh vo wo voh aur mein me main bhi hi nahin nahi kya tha
the thi ek is us iske uske unke inke ab jo par pe kar ho raha rahi rahe tak koi kuchh kuch sab apne apni hota hoti hote
gaya gayi gaye diya liya kiya karta karte karti hua hui hue jab tab agar lekin magar kyonki ki a an the of and in on it
is that this to for was be you i we they he she so but or not with as at by lie liye saath baad vajah jaata jaati
jaate sakte sakta sakti raha rahe rahi hoon hun yahaan vahaan tarike tarah log logon dena dete deta chuke chuka chuki kie
kiye vaala vaale vaali vala wale wali kaaphi saare badi bada bade use unko inko unhen inhen mujhe hamen apna kaise kyon
kahaan karne karna kare karke dekh sakte jaise aise vaise uski iski unki inki kisi kuchh chiz chizen chizon bahut
hamaare tumhaare unhonne isliye islie phir fir yahi vahi""".split())
# Casual words: how often each comes up, per 1,000 words.
CASUAL = ("bhai", "yaar", "matlab", "dekho", "achchha", "basically", "actually", "obviously", "literally", "ekdam",
          "bilkul", "pakka", "simple", "scene", "solid", "bawaal", "bawal", "bakwaas", "mast", "guys", "dosto")
# Ways of speaking to the viewer.
AAP = frozenset("aap aapko aapne aapka aapki aapke aapse aapne dekhoge dekhenge batao bataiye kijie kijiye".split())
TUM = frozenset("tum tumhe tumhen tumko tumne tumhara tumhari tumhare".split())
TU = frozenset("tu tujhe tera teri tere".split())
# Swear words as a speech model writes them in Roman letters. Counted, never judged.
GAALI = frozenset("""bc mc bsdk bkl chutiya chutiye chutiyapa chootiya chootiye chootiyapa saala saale saali kamina
kamine harami haraami haramee gandu gaandu bhosdi bhosdike bhosadi bhosadike bhosdiwale madarchod behenchod bhenchod
behnchod lavde lode lodu jhaat bakchodi bakchod""".split())


def read(path: Path) -> dict:
    """One transcript: its header lines (# title, # channel, # duration) and its timed lines."""
    head, lines = {}, []
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if raw.startswith("#"):
            key, _, value = raw[1:].partition(":")
            if value and key.strip() in ("channel", "duration", "language"):
                head[key.strip()] = value.strip()
            elif "title" not in head and raw[1:].strip():
                head["title"] = raw[1:].strip()
            continue
        m = LINE.match(raw)
        if m:
            lines.append((float(m[1]), float(m[2]), m[3]))
    return {"head": head, "lines": lines}


def own_videos(conn) -> dict[str, dict]:
    """Every video of the owner's channels the database knows: id -> its channel, title and kind."""
    rows = conn.execute("SELECT v.id, v.title, v.kind, c.slug, c.name, c.niche FROM videos v "
                        "JOIN channels c ON c.id = v.channel_id WHERE c.role = 'own'").fetchall()
    return {r[0]: {"title": r[1], "kind": r[2], "slug": r[3], "channel": r[4], "niche": r[5]} for r in rows}


def words_of(text: str) -> list[str]:
    return WORD.findall(text.lower())


def video_numbers(t: dict) -> dict | None:
    """Speed, questions and ways of speaking in one video. None when it has no timed lines."""
    lines = t["lines"]
    if not lines:
        return None
    words = [w for _, _, text in lines for w in words_of(text)]
    span = max(1.0, lines[-1][1] - lines[0][0]) / 60
    talking = max(1.0, sum(max(0.0, b - a) for a, b, _ in lines)) / 60
    start, end = lines[0][0], lines[-1][1]
    return {
        "words": len(words), "minutes": round(span, 1),
        "wpm": round(len(words) / span), "wpm_talking": round(len(words) / talking),
        "questions": sum(text.count("?") for _, _, text in lines),
        "sentences": len(lines),
        "aap": sum(w in AAP for w in words), "tum": sum(w in TUM for w in words), "tu": sum(w in TU for w in words),
        "gaali": Counter(w for w in words if w in GAALI),
        "casual": Counter(w for w in words if w in CASUAL),
        "opening": " ".join(text for a, _, text in lines if a < start + EDGE_SECONDS),
        "ending": " ".join(text for _, b, text in lines if b > end - EDGE_SECONDS),
        "phrases": phrases_in(lines),
    }


def phrases_in(lines) -> set[str]:
    """The 2- and 3-word phrases in one video, not counting the ones made only of very common words."""
    found = set()
    for _, _, text in lines:
        w = words_of(text)
        for n in (2, 3):
            for i in range(len(w) - n + 1):
                gram = w[i:i + n]
                if not all(x in COMMON for x in gram):
                    found.add(" ".join(gram))
    return found


def measure(conn, folder: Path) -> dict:
    """Every transcript in the folder that is one of the owner's videos, measured, grouped by his channel."""
    known = own_videos(conn)
    by_channel: dict[str, list] = {}
    skipped = []
    for path in sorted(folder.glob("*.txt")) if folder.exists() else []:
        m = VIDEO_ID.search(path.name)
        video = known.get(m[1]) if m else None
        if video is None:
            skipped.append(f"{path.name}: not a video of your channels in the database")
            continue
        numbers = video_numbers(read(path))
        if numbers is None:
            skipped.append(f"{path.name}: no timed lines")
            continue
        by_channel.setdefault(video["channel"], []).append({**video, "id": m[1], **numbers})
    channels = {name: summary(videos) for name, videos in by_channel.items()}
    every = [v for videos in by_channel.values() for v in videos]
    return {"channels": channels, "all": summary(every) if every else None, "skipped": skipped, "folder": str(folder)}


def summary(videos: list[dict]) -> dict:
    words = sum(v["words"] for v in videos)
    phrase_videos = Counter(p for v in videos for p in v["phrases"])
    need = max(2, round(len(videos) * PHRASE_SHARE))
    common = [(p, n) for p, n in phrase_videos.most_common() if n >= need]
    # A 2-word phrase that only ever comes inside a 3-word one is dropped in favour of the longer phrase.
    longer = {p for p, _ in common if len(p.split()) == 3}
    common = [(p, n) for p, n in common
              if len(p.split()) == 3 or not any(p in q and phrase_videos[q] >= n for q in longer)]
    gaali = sum((v["gaali"] for v in videos), Counter())
    casual = sum((v["casual"] for v in videos), Counter())
    return {
        "videos": len(videos), "words": words, "minutes": round(sum(v["minutes"] for v in videos)),
        "wpm": round(statistics.median(v["wpm"] for v in videos)),
        "wpm_range": (min(v["wpm"] for v in videos), max(v["wpm"] for v in videos)),
        "wpm_talking": round(statistics.median(v["wpm_talking"] for v in videos)),
        "questions_per_minute": round(sum(v["questions"] for v in videos) / max(1, sum(v["minutes"] for v in videos)), 1),
        "aap": sum(v["aap"] for v in videos), "tum": sum(v["tum"] for v in videos), "tu": sum(v["tu"] for v in videos),
        "gaali_per_1000": round(sum(gaali.values()) * 1000 / max(1, words), 1),
        "gaali": gaali.most_common(8),
        "gaali_videos": sum(1 for v in videos if v["gaali"]),
        "phrases": common[:20], "phrase_need": need,
        "casual": [(w, round(n * 1000 / max(1, words), 1)) for w, n in casual.most_common()
                   if round(n * 1000 / max(1, words), 1) > 0],
        "list": sorted(videos, key=lambda v: v["title"] or ""),
    }


def text(got: dict) -> str:
    """The measured numbers as a page for the voice card's maker."""
    if not got["all"]:
        out = [f"No transcripts of your own videos found in {got['folder']}."]
        out += [f"- skipped {s}" for s in got["skipped"]]
        return "\n".join(out)
    a = got["all"]
    out = ["# How he talks on camera: the measured numbers", "",
           f"From {a['videos']} of his own videos ({a['minutes']} minutes, {a['words']:,} words). Plain code; the words are "
           "as a speech model wrote them, so a few are misheard, and a model may clean up swear words.", ""]
    for name, s in [("All channels", a)] + sorted(got["channels"].items()):
        out += [f"## {name}", "",
                f"- **Speed:** {s['wpm']} words a minute over the whole video (the middle of {s['videos']} videos; "
                f"{s['wpm_range'][0]} to {s['wpm_range'][1]}), {s['wpm_talking']} while actually talking.",
                f"- **Questions:** {s['questions_per_minute']} a minute.",
                f"- **To the viewer:** \"aap\" words {s['aap']} times, \"tum\" words {s['tum']}, \"tu\" words {s['tu']}.",
                f"- **Gaali:** {s['gaali_per_1000']} per 1,000 words, in {s['gaali_videos']} of {s['videos']} videos"
                + (f" ({', '.join(f'{w} {n}' for w, n in s['gaali'])})." if s["gaali"] else "."),
                f"- **Casual words, per 1,000 words:** "
                + (", ".join(f"{w} {n}" for w, n in s["casual"]) or "none") + ".",
                f"- **His phrases** (in at least {s['phrase_need']} of the {s['videos']} videos): "
                + (", ".join(f"\"{p}\" ({n})" for p, n in s["phrases"]) or "none that often") + ".", ""]
    out += ["## Each video: how it opens and how it ends", ""]
    for name, s in sorted(got["channels"].items()):
        for v in s["list"]:
            out += [f"**{v['title']}** ({name}, {v['minutes']} min, {v['wpm']} words a minute)",
                    f"- Opens: {v['opening'][:400]}", f"- Ends: {v['ending'][:400]}", ""]
    if got["skipped"]:
        out += ["## Skipped", ""] + [f"- {s}" for s in got["skipped"]]
    return "\n".join(out).rstrip() + "\n"


def run(conn, home: Path) -> tuple[dict, Path]:
    got = measure(conn, home / FOLDER)
    report = home / REPORT
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(text(got), encoding="utf-8")
    return got, report
