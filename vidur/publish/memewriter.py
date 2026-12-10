"""Meme engine v2 (1.16.0): one strong writer writes many memes, code checks them, and a judge compares them two at a
time, each pair in both orders.

Why (9 Dec 2026 night, measured on his own keys, private/reports/Stronger meme writers and judges.md): the Groq models
that wrote memes until 1.15.0 scored 1.9 and 2.8 out of 10 in a blind review; Gemini 4 Hydrogen scored 6.3. Picking
matters more than writing: write 20 to 50, then let a judge choose by comparing two at a time (scores out of 10 don't
work), with the owner's own rated memes and his reasons in its prompt. The laptop trial built this way gave memes he
rated 3 to 7 ("all 8 of them are decent and postable"; the trial before scored 0 to 5).

His rules from that trial, in the writer's prompt: a line a character says goes ON the picture like a subtitle, the rest
stays in the band; the joke must pinch many people (a thing few people do doesn't land); names everyone knows. His word
on trends (9 Dec 2026): "with humor, they should also follow the trend": at least half of the memes are on what India
is talking about now, and the judge prefers the meme on today's trend when two are as funny.

The roles (vidur.yaml ai.meme_writer, ai.meme_judge, each with its spare) and the keys' failover are in ai.py and
keys.py. Calls per meme: 2 to write, 1 to shortlist, about 3 for the pairs.
"""
from __future__ import annotations

import json
import random
import re

from .. import ai
from . import shelf

WRITE_CALLS = 2                 # writer calls per meme slot ...
PER_CALL = 12                   # ... each asked for this many memes
SHORTLIST = 8                   # the judge's shortlist, then every pair of it in both orders
PAIRS_PER_CALL = 30
TEMPLATES_SHOWN = 110           # the most-used templates in India the writer may pick from (with a kept picture)
DONORS = 8                      # real memes that beat their page's usual, shown to learn the shape
WRITE_OUT, JUDGE_OUT = 16000, 6000
CAP = 60000                     # Gemini's free limits are large; one call may be this big

# His rated memes, the bar each finalist is compared with (both orders). Only an order of the list, never a gate: he
# rated memes the judge put under it at 6 to 7 (9 Dec 2026).
BAR = {"gaming": {"top": "When every new phone is just", "bottom": "Phone A", "picture": "still",
                  "subject": "a close-up of Captain America's helmet, its big white A filling the frame"},
       "films": {"top": "The interval samosa costs more than the ticket", "bottom": "", "picture": "still",
                 "subject": "Munna Bhaiya's blank stare (Mirzapur)"}}

WRITE_SYSTEM = (
    "You write memes for {page}, an Indian Instagram page about {niche}, for Indians aged 16 to 30. The only goal: the "
    "viewer laughs or thinks \"this is so us\" within two seconds and SENDS it to a friend or a group chat.\n\n"
    "How a meme that gets sent is built:\n"
    "- It is about the VIEWER and his friends, family, office or fandom, not a report on a celebrity: there must be "
    "someone to send it to. It must pinch MANY people: a thing most fans do or feel, never a habit only a few have. "
    "A joke for one crowd (gamers, coders, one fandom) is fine when that crowd sends it to each other at once; "
    "never jargon even they must stop to think about.\n"
    "- It rides what India is talking about NOW when it can: the MOMENTS are today's trends; use a trend's own line "
    "when it has one. A fresh trend with a sharp turn gets sent far more than an old joke, but a forced trend "
    "joke loses to a sharp everyday one.\n"
    "- It has a turn: the last words, or the picture, flip what the first words set up. A plain statement, a label or a "
    "question with no turn is not a meme. Write the punchline FIRST, then the shortest setup that makes it land.\n"
    "- The best punchlines are lines people already say out loud: a famous film line, a template's own line, an "
    "everyday Hindi phrase, a gamer's excuse.\n"
    "- The laugh word comes last. Top line at most 12 words, bottom line at most 8. Never two full sentences that "
    "explain the idea.\n"
    "- The picture carries the feeling: one of the TEMPLATES below whose face and scene fit exactly, or a real still of "
    "the one famous person, film, show or game the meme is about. The words never describe what the picture shows.\n"
    "- A line a character in the picture SAYS (his famous dialogue, the template's own line, or that line changed for "
    "the joke) goes in \"dialogue\": it is drawn ON the picture at the bottom, like a film subtitle. Then \"top\" holds "
    "only what nobody says (the setup, or who is speaking, like \"GTA 5 on YouTube India:\") and \"bottom\" stays empty.\n"
    "- Who says it to whom must make sense. The dialogue is said BY the template's speaker (its \"said by\") TO the one "
    "he faces; so \"top\" sets up the situation or who the speaker stands for (\"Me to my friend:\", \"Every family "
    "function:\"), never the people the line talks about as if they said it. A label names who that person stands "
    "for; on a deal or an offer, the one making it. Write that reading in \"said_by\" (\"Bhushan, as me, says it to "
    "Binod, my friend, because ...\"); if the sentence does not make sense, fix the meme.\n"
    "- Labels only where the reader cannot tell who is who (two or more people or frames): 1 to 3 words each, left to "
    "right (or top to bottom). A spot stays empty unless its words add to the joke: never a bare \"Me\" or \"Main\" "
    "that adds nothing, and never stage directions like \"*scrolling Reels*\".\n"
    "- A template with text spots is different: its spots are listed in order with what goes in each (a speech bubble "
    "holds what that character SAYS, never his name). Put every word for the picture in \"labels\", one per spot in "
    "that order, and leave \"dialogue\" empty; \"top\" may still hold a short setup.\n"
    "- Every link between the two lines must make sense; never paste a gaming or cricket word next to a topic with no "
    "logic linking them. Names everyone in India knows; a name only a few fans know loses the rest.\n"
    "- Facts: only what the MATERIAL says or what every fan knows. Never invent a number, a quote, a ground, a record or "
    "a fight. Exaggeration nobody could take as news is fine.\n"
    "- Roman Hinglish as friends text in India (simple English only where it lands better), in words people really "
    "say; never Devanagari. Never mock a religion, caste or community. Everything else is allowed if it is funny.\n\n"
    "Ways to find the turn (vary them): two-worlds (the topic in the words of another world the audience lives in), "
    "exaggerate (a true thing pushed to an absurd size), quiet-part (what everyone thinks and nobody posts), "
    "famous-line (a line everyone knows answering this exactly), expectation-reality, that-one-friend (a kind of friend "
    "everyone has, so people tag him), me-vs (me versus the star, everyday life against the news).\n\n"
    "{donors}"
    "THE OWNER'S RATINGS OF EARLIER MEMES, WITH HIS REASONS (learn what he likes and dislikes; never write one "
    "of them again):\n{his}\n\n"
    "TEMPLATES you may use (id: name = meaning):\n{templates}{extra}\n\n"
    "Write {k} memes from the MATERIAL, spread over different items (at least half on MOMENTS when there are any), "
    "each one you would bet on.\n"
    'Answer only with JSON: {{"memes": [{{"m": "the material item it uses, like M2, P1, L4, N3 or A1", "way": "...", '
    '"punchline": "the turn, written first", "top": "...", "bottom": "... or \'\'", "dialogue": "words a character '
    'in the picture says, or \'\'", "said_by": "for a dialogue: who in the picture says it, to whom, and why, in one '
    'sentence, or \'\'", "picture": "template or still or two", "template": "a template id from the list, '
    'or \'\'", "subject": "for still: the exact name of the famous person, film, show or game", "subject_kind": '
    '"person, movie, tv, game or other", "panels": [{{"label": "1 to 3 words", "picture": "template:<id> or '
    'still:<exact name>"}}], "labels": ["for a template with text spots: the words for each spot, in the order its '
    'spots are listed; for two or more people or frames: who is who"], "sent_to": "who sends it to whom, 6 words", "caption": "one short line"}}]}}')

JUDGE_SYSTEM = (
    "You judge memes for Indian Instagram pages (films, cricket and pop culture; gaming and tech) for Indians aged 16 to "
    "30 who read Hinglish. The test: which meme would more people SEND to a friend or a group chat: a real laugh or a "
    "strong \"this is so us\", got in two seconds. A plain statement, a label, a question with no turn, a joke that "
    "needs explaining, two lines with no logic between them, a habit only a few people have, jargon even its own crowd must stop to think about, clumsy wording nobody would really say, "
    "or a picture that does not fit the words lose, and so does a line that makes no sense from the one saying it to the one hearing it (a setup that names the people the line talks about as if they said it), or a label that adds nothing "
    "(a bare \"Me\"). When two are as funny, the one on what India is talking about right now wins. Do not reward "
    "length or cleverness.\n\nTHE OWNER'S OWN RATINGS, WITH HIS REASONS (judge as he would):\n{his}")


class NoMemes(Exception):
    """No AI wrote any meme."""


# --- what the writer sees ---------------------------------------------------------------------------------------

REST_DAYS = 7                   # a template used on a meme rests a week, so the pages show many (10 Dec 2026:
                                # "use variety of template … after 1 week or 2 week, you have the data")


def templates_for(conn, media: str = "still", most: int = TEMPLATES_SHOWN, now: int | None = None,
                  skip=()) -> tuple[str, set]:
    """The templates the writer may use: checked cards (or ready ones) with a kept picture, the most famous in India
    first, without the ones used in the last REST_DAYS (9 Dec 2026: the trial put two memes on Batman slapping Robin)
    and `skip` (the trial's own). Returns (the list as the writer reads it, their ids)."""
    from pathlib import Path
    from . import jokes
    kind = "gif" if media == "gif" else "still"
    rows = conn.execute("SELECT * FROM meme_templates WHERE state IN ('carded', 'ready') AND harm = 0 AND kind = ? "
                        "AND image IS NOT NULL AND image != '' ORDER BY coalesce(india, 0) DESC, "
                        "coalesce(uses_global, 0) DESC LIMIT 400", (kind,)).fetchall()
    rested = (now or 0) - REST_DAYS * 86400
    rows = [dict(r) for r in rows if Path(r["image"]).is_file() and r["id"] not in skip and
            not (now and r["last_used"] and int(r["last_used"]) >= rested)][:most]
    out = []
    for c in rows:
        bit = f'{c["id"]}: {(c.get("short") or c["id"])[:50]} = {(c.get("meaning") or "")[:110]}'
        if c.get("line") and c.get("needs_line"):
            bit += f' (NEEDS its line: "{c["line"][:70]}")'
        if c.get("who"):          # who says it to whom (10 Dec 2026: "Indian tech companies:" above Bhushan's line to Binod)
            bit += f"; said by: {c['who'][:90]}"
        if c.get("feeling"):
            bit += f"; face: {c['feeling'][:40]}"
        n = len(jokes.spots_of(c))
        if n:
            try:
                slots = json.loads(c.get("slots") or "[]")
            except ValueError:
                slots = []
            slots = [str(x)[:60] for x in slots if x][:n] if isinstance(slots, list) else []
            # which box is which, in box order (9 Dec 2026: told only "4 text spots", the writer put "Me in my 20s"
            # under Buff Doge and the strong one's line above Cheems)
            bit += f"; {n} text spots, in order: " + " | ".join(slots) if len(slots) == n else f"; {n} text spots"
        out.append(bit)
    return "\n".join(out), {c["id"] for c in rows}


def donors(conn, kind: str, now: int, most: int = DONORS) -> str:
    """Real memes from the meme bank that did far better than their page's usual (8x or more) in the last month, as the
    AI that sees pictures read them: their shape, never their words."""
    from . import memebank
    rows = conn.execute("SELECT ratio, reading FROM meme_bank WHERE state = 'read' AND seen_at >= ? AND ratio >= 8 "
                        "ORDER BY ratio DESC LIMIT 80", (now - 30 * 86400,)).fetchall()
    mine = (*memebank.NICHES.get(kind, ()), "general")
    own, rest = [], []
    for r in rows:
        try:
            x = json.loads(r["reading"] or "{}")
        except ValueError:
            continue
        if not isinstance(x, dict) or not memebank.usable(x):
            continue
        words = f' Words: "{x["words"]}".' if x.get("words") else ""
        line = f"- {x.get('joke') or ''}{words} Picture: {x.get('picture') or ''}"
        if len(line) < 330:
            (own if x.get("niche") in mine else rest).append(f"{line} ({round(float(r['ratio']))}x its page's usual "
                                                             "likes)")
    out = (own + rest)[:most]        # the page's own first, then others' shapes (10 Dec 2026: Gaming had only 3)
    return ("REAL MEMES THAT GOT SENT on Indian pages (learn their shape; never copy them):\n" + "\n".join(out) +
            "\n\n") if out else ""


def show(o: dict) -> str:
    """A meme as the judge reads it: its words and its picture."""
    pic = o.get("template") or o.get("subject") or " + ".join(
        str(p.get("picture")) for p in o.get("panels") or [] if isinstance(p, dict))
    lab = f" | LABELS: {' / '.join(map(str, o.get('labels') or []))}" if o.get("labels") else ""
    said = f" | SAID ON THE PICTURE: {o.get('dialogue')}" if o.get("dialogue") else ""
    if o.get("dialogue") and o.get("said_by"):              # who says it to whom, as the writer reads it (10 Dec 2026)
        said += f" | WHO SAYS IT TO WHOM: {o.get('said_by')}"
    return (f"TOP: {o.get('top') or o.get('setup')} | BOTTOM: {o.get('bottom') or o.get('punch') or '-'}{said}{lab} | "
            f"PICTURE: {o.get('picture')}: {pic}")


def _json(text: str):
    """The JSON object in a reply (a spare model may wrap it in words)."""
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", str(text or "").strip())
    a, b = text.find("{"), text.rfind("}")
    try:
        return json.loads(text[a:b + 1]) if a >= 0 < b else None
    except ValueError:
        return None


def _ask(settings, pool, role: str, system: str, prompt: str, temperature: float, max_out: int):
    try:
        reply = ai.ask(prompt, settings=settings, pool=pool, role=role, system=system, want_json=True,
                       max_out=max_out, temperature=temperature, cap=CAP)
    except ai.AIError:
        return None, None
    return _json(reply.text), reply


# --- writing ----------------------------------------------------------------------------------------------------

def write(settings, pool, page: str, niche: str, listing: str, templates: str, donors_text: str, his: str,
          extra: str = "", k: int = PER_CALL, calls: int = WRITE_CALLS) -> list[dict]:
    """Many memes from the writer (each with "by": the model that wrote it). Raises NoMemes when none came."""
    system = WRITE_SYSTEM.format(page=page, niche=niche, donors=donors_text, his=his or "(none yet)",
                                 templates=templates or "(none: use stills)", extra=extra, k=k)
    out = []
    for c in range(calls):
        got, reply = _ask(settings, pool, "meme_writer", system,
                          f"MATERIAL:\n{listing}\n\n(Batch {c + 1}: start from different items than an earlier "
                          f"batch would.)", 1.0, WRITE_OUT)
        for o in (got or {}).get("memes") or []:
            if isinstance(o, dict) and str(o.get("top") or o.get("dialogue") or "").strip():
                out.append({**o, "by": f"{reply.service} {reply.model}"})
    if not out:
        raise NoMemes("no AI wrote memes")
    return out


def normal(conn, o: dict) -> dict:
    """The writer's fields in the shape Vidur's checks and drawing read: setup and punch (the band's words), dialogue
    (said on the picture), flip, material, the picture's kind and its template id."""
    def clean(x):
        return " ".join(str(x or "").replace("\\n", " ").split())
    o["setup"], o["punch"], o["dialogue"] = clean(o.get("top")), clean(o.get("bottom")), clean(o.get("dialogue"))
    o["said_by"] = clean(o.get("said_by"))
    if o["dialogue"] and o["punch"] == o["dialogue"]:
        o["punch"] = ""
    if not o["setup"] and o["dialogue"] and not o["punch"]:
        pass                               # a famous line alone on its picture: the subtitle is the meme
    o["flip"] = clean(o.get("punchline") or o["punch"] or o["dialogue"])
    o["material"] = clean(o.get("m") or o.get("material")).upper()
    o["picture"] = str(o.get("picture") or "").strip().lower().partition(":")[0]
    if o["picture"] == "template":
        o["template"] = shelf.match(conn, o.get("template") or "") or o.get("template")
    o["labels"] = [clean(x) for x in o.get("labels") or [] if clean(x)]
    return o


def unique(options: list[dict]) -> list[dict]:
    """The same meme written twice (two calls can meet on one idea) is kept once."""
    seen, out = set(), []
    for o in options:
        key = tuple(re.sub(r"[^a-z0-9]", "", str(o.get(k) or "").lower()) for k in ("setup", "punch", "dialogue"))
        if key not in seen:
            seen.add(key)
            out.append(o)
    return out


# --- judging ----------------------------------------------------------------------------------------------------

def shortlist(settings, pool, his: str, options: list[dict], keep: int = SHORTLIST) -> list[dict]:
    """The judge's pick of the `keep` memes most people would send, best first. With no answer: the first `keep`."""
    if len(options) <= keep:
        return list(options)
    text = "\n".join(f"{n}. {show(o)}" for n, o in enumerate(options, 1))
    got, _ = _ask(settings, pool, "meme_judge", JUDGE_SYSTEM.format(his=his),
                  f"MEMES:\n{text}\n\nPick the {keep} that most people would send, best first. "
                  f'Answer only with JSON: {{"best": [numbers]}}', 0.1, 4000)
    seen = []
    for x in (got or {}).get("best") or []:
        if str(x).isdigit() and 1 <= int(x) <= len(options) and options[int(x) - 1] not in seen:
            seen.append(options[int(x) - 1])
    for o in options:                              # a short answer is topped up in the writer's order
        if len(seen) >= keep:
            break
        if o not in seen:
            seen.append(o)
    return seen[:keep]


def pairwise(settings, pool, his: str, pairs: list[tuple]) -> dict:
    """Every pair asked in both orders, shuffled, in calls of PAIRS_PER_CALL. Returns {(pair index, order): True when
    the pair's first meme won}."""
    jobs = [(i, o) for o in (0, 1) for i in range(len(pairs))]
    random.Random(len(pairs)).shuffle(jobs)
    votes = {}
    for at in range(0, len(jobs), PAIRS_PER_CALL):
        part = jobs[at:at + PAIRS_PER_CALL]
        lines = []
        for n, (i, o) in enumerate(part, 1):
            a, b = pairs[i] if o == 0 else pairs[i][::-1]
            lines.append(f"PAIR {n}\nA: {show(a)}\nB: {show(b)}")
        got, _ = _ask(settings, pool, "meme_judge", JUDGE_SYSTEM.format(his=his), "\n\n".join(lines) +
                      '\n\nFor every pair, which meme would more people send? Answer only with JSON: {"picks": '
                      '[{"pair": 1, "pick": "A" or "B"}]}', 0.1, JUDGE_OUT)
        for p in (got or {}).get("picks") or []:
            try:
                n, pick = int(p.get("pair")), str(p.get("pick")).strip().upper()[:1]
            except (TypeError, ValueError, AttributeError):
                continue
            if 1 <= n <= len(part) and pick in ("A", "B"):
                i, o = part[n - 1]
                votes[(i, o)] = (pick == "A") == (o == 0)
    return votes


def rank(settings, pool, his: str, short: list[dict], kind: str) -> list[dict]:
    """The shortlist in the judge's order: memes that beat his rated meme (the bar) in more orders first, then the most
    wins over the others. Each meme gets "beats_bar" ([first order, second order]), "wins" and "of" (pairs it was in);
    the list gets the count of pairs whose answer turned with the order, as "flips" on its first meme."""
    if not short:
        return []
    bar = BAR.get(kind) or BAR["films"]
    pairs = [(a, b) for i, a in enumerate(short) for b in short[i + 1:]] + [(o, bar) for o in short]
    votes = pairwise(settings, pool, his, pairs)
    wins = {id(o): 0.0 for o in short}
    for (i, _), a_won in votes.items():
        a, b = pairs[i]
        if b is not bar:
            wins[id(a if a_won else b)] += 1
    base = len(pairs) - len(short)
    for k, o in enumerate(short):
        o["beats_bar"] = [votes.get((base + k, 0)), votes.get((base + k, 1))]
        o["wins"], o["of"] = wins[id(o)], 2 * (len(short) - 1)
    flips = sum(1 for i in range(len(pairs)) if (i, 0) in votes and (i, 1) in votes and votes[(i, 0)] != votes[(i, 1)])
    ranked = sorted(short, key=lambda o: (-o["beats_bar"].count(True), -o["wins"]))
    ranked[0]["flips"] = [flips, len(pairs)]
    return ranked
