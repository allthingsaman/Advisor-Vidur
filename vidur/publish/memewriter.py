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
    "- A label on a person or thing in the picture names who or what it stands for (\"Scout OP\" on the swerving "
    "car), never what it does (\"driving\"): the picture shows the action. Never say in one spot what the picture or "
    "another spot already says (with the car named \"Scout OP\", the exit says \"Arishfa nikal do\", not \"Scout's "
    "exit: Arishfa nikal do\").\n"
    "- A template with its own famous line (\"Dekh raha hai Binod…\", \"Hum amar hain\") is said only in that "
    "voice, by its own speaker: the line said keeps its own line and fills in the rest. Someone else's words never go "
    "in his mouth; for those, take another template. A line said never starts with a name (\"Scout OP: ...\"): "
    "whoever is in the picture says it.\n"
    "- When that famous line names its own character as the one the joke is about (\"Ye Baburao ka style hai\": "
    "whose style) and the meme is about someone else, put the real person's name in its place: \"Ye Scout OP ka "
    "style hai\". A name in the line that is another person in the scene stays (\"Dekh raha hai Binod\": Binod is "
    "the one being told).\n"
    "- The top line holds the situation that makes the turn funny (\"GTA 6 Online pushed to 2027. GTA 5 Online:\" "
    "before \"Hum amar hain\"), never a side fact (when GTA 5 Online came out). A meme on a real quote or news says "
    "whose words they are and to whom, so a follower who missed the news still gets it.\n"
    "- What the crowd has said about a show, a star or a game for years (Bigg Boss is biased; every update breaks "
    "something) makes a strong turn on today's news: today's news proves the old feeling.\n"
    "- A template with text spots is different: its spots are listed in order with what goes in each (a speech bubble "
    "holds what that character SAYS, never his name). Put every word for the picture in \"labels\", one per spot in "
    "that order, and leave \"dialogue\" empty; \"top\" may still hold a short setup.\n"
    "- Every link between the two lines must make sense; never paste a gaming or cricket word next to a topic with no "
    "logic linking them. Names everyone in India knows; a name only a few fans know loses the rest.\n"
    "- Facts: only what the MATERIAL says or what every fan knows. Never invent a number, a quote, a ground, a record or "
    "a fight. Exaggeration nobody could take as news is fine. About real people, every cause, motive and relationship "
    "the meme says or implies must be in the FACTS: two things that happened are never one done for the other unless "
    "the FACTS say so.\n"
    "- A template brings its own situation (a stab in the back is a betrayal by a friend; \"Aurat ka chakkar\" is a "
    "romance behind the mess; a famous question is a mystery people really argue about). Use it only when that "
    "situation is true of the people it stands for (its \"only when\"), and write in \"fits\" the fact that makes it "
    "true. Turning the news into a feeling everyone has had (\"When you think 2 AM gossip stays private\") beats "
    "restating the news as a headline.\n"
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
    'still:<exact name>"}}], "fits": "for a template: the fact that makes its situation true here, or \'\'", "labels": ["for a template with text spots: the words for each spot, in the order its '
    'spots are listed; for two or more people or frames: who is who"], "sent_to": "who sends it to whom, 6 words", "caption": "one short line"}}]}}')

JUDGE_SYSTEM = (
    "You judge memes for Indian Instagram pages (films, cricket and pop culture; gaming and tech) for Indians aged 16 to "
    "30 who read Hinglish. The test: which meme would more people SEND to a friend or a group chat: a real laugh or a "
    "strong \"this is so us\", got in two seconds. A plain statement, a label, a question with no turn, a joke that "
    "needs explaining, two lines with no logic between them, a habit only a few people have, jargon even its own crowd must stop to think about, clumsy wording nobody would really say, "
    "or a picture that does not fit the words lose, and so does a line that makes no sense from the one saying it to the one hearing it (a setup that names the people the line talks about as if they said it), or a label that adds nothing "
    "(a bare \"Me\"), and so does a meme that says or implies something about real people the facts do not (a cause, "
    "a romance, a friendship, a betrayal) or uses a template whose situation is not true of them. A label that says "
    "what the picture already shows (\"driving\" on a swerving car) or repeats another label loses; so does a "
    "template's own famous line turned into words its speaker would never say (someone else's words in his mouth), a "
    "top line that does not set up the turn (a side fact), and a meme on news or a quote that a follower who missed "
    "the news cannot follow. When two are as funny, the one on what India is talking about right now wins. Do not reward "
    "length or cleverness.\n\nTHE OWNER'S OWN RATINGS, WITH HIS REASONS (judge as he would):\n{his}")


class NoMemes(Exception):
    """No AI wrote any meme. `why` (15 Dec 2026, his word: "if this also not work, then I think we should retry half an
    hour later, but if it's about limit reach, then we can skip that day"): "busy" when a model was overloaded or too
    slow (a try half an hour later may work), "limit" when only the free limits stopped it, else ""."""

    def __init__(self, msg: str = "no AI wrote memes", said: str = ""):
        super().__init__(msg)
        self.why = why_failed(said)


BUSY = re.compile(r"HTTP 5\d\d|time[d ]?out|high demand|overloaded|URLError|connection", re.I)


def why_failed(said: str) -> str:
    """What the models' failures say: "busy" (overloaded or slow: worth a later try) wins over "limit" (a free limit:
    no try helps until it resets), since a busy model with free calls left may answer later."""
    said = str(said or "")
    if BUSY.search(said):
        return "busy"
    return "limit" if re.search(r"\blimit\b", said, re.I) else ""


# --- what the writer sees ---------------------------------------------------------------------------------------

REST_DAYS = 7                   # a template used on a meme rests a week, so the pages show many (10 Dec 2026:
                                # "use variety of template … after 1 week or 2 week, you have the data")


def templates_for(conn, media: str = "still", most: int = TEMPLATES_SHOWN, now: int | None = None,
                  skip=(), liked=()) -> tuple[str, set]:
    """The templates the writer may use: checked cards (or ready ones) with a kept picture, the most famous in India
    first, without the ones used in the last REST_DAYS (9 Dec 2026: the trial put two memes on Batman slapping Robin)
    and `skip` (the trial's own); `liked` (his picks' templates) first. Returns (the list as the writer reads it, their
    ids)."""
    from pathlib import Path
    from . import jokes
    kind = "gif" if media == "gif" else "still"
    rows = conn.execute("SELECT * FROM meme_templates WHERE state IN ('carded', 'ready') AND harm = 0 AND kind = ? "
                        "AND image IS NOT NULL AND image != '' ORDER BY coalesce(india, 0) DESC, "
                        "coalesce(uses_global, 0) DESC LIMIT 400", (kind,)).fetchall()
    rested = (now or 0) - REST_DAYS * 86400
    rows = [dict(r) for r in rows if Path(r["image"]).is_file() and r["id"] not in skip and
            not (now and r["last_used"] and int(r["last_used"]) >= rested)]
    if liked:                     # the templates of memes he sent as great come first (picks.py, 12 Dec 2026)
        order = {t: n for n, t in enumerate(liked)}
        rows.sort(key=lambda r: order.get(r["id"], len(order)))
    rows = rows[:most]
    out = []
    for c in rows:
        bit = f'{c["id"]}: {(c.get("short") or c["id"])[:50]} = {(c.get("meaning") or "")[:110]}'
        if c.get("line") and c.get("needs_line"):
            bit += f' (NEEDS its line: "{c["line"][:70]}")'
        if c.get("who"):          # who says it to whom (10 Dec 2026: "Indian tech companies:" above Bhushan's line to Binod)
            bit += f"; said by: {c['who'][:90]}"
        if c.get("feeling"):
            bit += f"; face: {c['feeling'][:40]}"
        when = only_when(c.get("fits"))
        if when:                  # what must be true for it (10 Dec 2026: Kattappa's stab on two who were never friends)
            bit += f"; only when: {when}"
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


def only_when(fits) -> str:
    """What must be true for a template, from its card's "fits" (without its example)."""
    text = re.split(r"(?i)[;.]?\s*(?:for )?example:|[;.]\s*e\.g\.", " ".join(str(fits or "").split()))[0]
    return text.strip(" ;.")[:110]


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
    if o.get("template_fits"):                              # what the template's picture means (10 Dec 2026)
        said += f" | THE TEMPLATE MEANS: {o.get('template_fits')}"
    if o.get("fits"):
        said += f" | WHY IT FITS: {o.get('fits')}"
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


def _ask(settings, pool, role: str, system: str, prompt: str, temperature: float, max_out: int, backup: bool = True,
         errors: list | None = None):
    """`errors`: a list that gets what the models said when none answered."""
    try:
        reply = ai.ask(prompt, settings=settings, pool=pool, role=role, system=system, want_json=True,
                       max_out=max_out, temperature=temperature, cap=CAP, backup=backup)
    except ai.AIError as e:
        if errors is not None:
            errors.append(str(e))
        return None, None
    got = _json(reply.text)
    if got is None and errors is not None:     # say why, never only "no answer" (VD-001, 22 Dec 2026)
        errors.append(f"{reply.service} {reply.model} answered with something that is not JSON"
                      + (" (cut off: it ran out of room)" if reply.finish in ai.CUT else ""))
    return got, reply


# --- writing ----------------------------------------------------------------------------------------------------

def write(settings, pool, page: str, niche: str, listing: str, templates: str, donors_text: str, his: str,
          extra: str = "", k: int = PER_CALL, calls: int = WRITE_CALLS, today: str = "") -> list[dict]:
    """Many memes from the writer (each with "by": the model that wrote it). Raises NoMemes when none came. `today`
    ("Saturday 12 December 2026"): the writer is told the date, so a meme never says last year as now (12 Dec 2026:
    "Coding in 2025:" went out on Gaming Things, his word: "it's 2026")."""
    when = (f"TODAY: {today}. Any year you write is this year unless the MATERIAL names another.\n\n"
            if today else "")
    system = WRITE_SYSTEM.format(page=page, niche=niche, donors=donors_text, his=his or "(none yet)",
                                 templates=templates or "(none: use stills)", extra=extra, k=k)
    out, errors = [], []
    for c in range(calls):
        got, reply = _ask(settings, pool, "meme_writer", system,
                          f"{when}MATERIAL:\n{listing}\n\n(Batch {c + 1}: start from different items than an earlier "
                          f"batch would.)", 1.0, WRITE_OUT, errors=errors)
        for o in (got or {}).get("memes") or []:
            if isinstance(o, dict) and str(o.get("top") or o.get("dialogue") or "").strip():
                out.append({**o, "by": f"{reply.service} {reply.model}"})
    if not out:
        raise NoMemes("no AI wrote memes", " | ".join(errors))
    return out


def normal(conn, o: dict) -> dict:
    """The writer's fields in the shape Vidur's checks and drawing read: setup and punch (the band's words), dialogue
    (said on the picture), flip, material, the picture's kind and its template id."""
    def clean(x):
        return " ".join(str(x or "").replace("\\n", " ").split())
    o["setup"], o["punch"], o["dialogue"] = clean(o.get("top")), clean(o.get("bottom")), clean(o.get("dialogue"))
    o["said_by"] = clean(o.get("said_by"))
    o["fits"] = clean(o.get("fits"))
    if o["dialogue"] and (o["punch"] == o["dialogue"] or same_line(o["punch"], o["dialogue"])):
        o["punch"] = ""            # the line said, once: on the picture (10 Dec 2026: a near copy sat in the band too)
    if not o["setup"] and o["dialogue"] and not o["punch"]:
        pass                               # a famous line alone on its picture: the subtitle is the meme
    o["flip"] = clean(o.get("punchline") or o["punch"] or o["dialogue"])
    o["material"] = clean(o.get("m") or o.get("material")).upper()
    o["picture"] = str(o.get("picture") or "").strip().lower().partition(":")[0]
    if o["picture"] == "template":
        o["template"] = shelf.match(conn, o.get("template") or "") or o.get("template")
        card = shelf.get(conn, o["template"] or "") or {}
        o["template_fits"] = only_when(card.get("fits")) or clean(card.get("meaning"))[:110]
    o["labels"] = [clean(x) for x in o.get("labels") or [] if clean(x)]
    return o


def same_line(a: str, b: str) -> bool:
    """Whether two lines are the same line said (one a shorter copy of the other): most of the shorter one's words are
    in the longer one."""
    wa, wb = (set(re.findall(r"[a-z0-9]+", str(x or "").lower())) for x in (a, b))
    short, long_ = (wa, wb) if len(wa) <= len(wb) else (wb, wa)
    return len(short) >= 2 and len(short & long_) >= 0.75 * len(short)


def unique(options: list[dict]) -> list[dict]:
    """The same meme written twice (two calls can meet on one idea) is kept once."""
    seen, out = set(), []
    for o in options:
        key = tuple(re.sub(r"[^a-z0-9]", "", str(o.get(k) or "").lower()) for k in ("setup", "punch", "dialogue"))
        if key not in seen:
            seen.add(key)
            out.append(o)
    return out


# --- the facts (10 Dec 2026) -------------------------------------------------------------------------------------
# His ratings of the Scout OP memes: #55 said Scout favoured Aamrapali "to knock Arishfa out" (two separate events made
# one; he knocked her out to help Yung DSA, and she is the housemate he likes least) on "Aurat ka chakkar" (no romance
# there); #56 put the two on Kattappa's stab in the back ("There is no equation between Scout and Arishfa that they are
# friends … So this is not betrayal. That was obvious"). "Have the idea and context about the meme."

FACTS_SYSTEM = (
    "You turn news about real people into a fact sheet for a meme writer, who must never get a fact wrong. From HIS "
    "REQUEST and the SOURCES write:\n"
    "- events: what happened, one event per line: who did what to whom, and why ONLY when a source or his request says "
    "why. Two things that happened are two lines: never make one the cause or the purpose of the other unless a source "
    "or his request says so.\n"
    "- people: how the people named get on (friends, rivals, a couple, allies, the one someone likes least, no known "
    "link), only as a source or his request says; \"no known link\" when nothing says.\n"
    "- unknown: what a meme writer might assume but nothing says (a motive, a romance, a friendship, a betrayal).\n"
    "What his request states as a fact is true: he watches it. Short plain English, names as the sources spell them. "
    'Answer only with JSON: {"events": ["..."], "people": ["..."], "unknown": ["..."]}')

TRUTH_SYSTEM = (
    "You check memes about real people against the FACTS before they are posted. A meme is wrong when its words, or the "
    "situation its template's picture shows (THE TEMPLATE MEANS), say or imply about the real people something the "
    "FACTS do not say: a cause or a motive (\"X did this to help Y\"), a romance, a friendship, a betrayal (it needs "
    "trust or a friendship first), a rivalry, a mystery (a question people argue about, when the answer is plain), or "
    "an event. Read every word: one word can make a fact stronger or add a motive the FACTS do not have (the one he "
    "likes least is not a \"vendetta\" or \"hate\"; help given on purpose is not \"random\"), or change who did "
    "it (the housemates named someone, not \"the audience\"). Every number and date must be the one in the FACTS "
    "(a launch on 19 Nov is not \"Nov 26\"). Plain exaggeration nobody would take as news is fine, and so is what "
    "every fan already knows. A meme about the viewers' own life (fans watching, the group chat) only needs its link "
    "to the facts to be true.\n{about}"
    'Answer only with JSON: {{"checks": [{{"n": 1, "ok": true, "why": "what it says that the facts do not, in a few '
    'words, or \'\'"{about_field}}}]}}')
TRUTH_ABOUT = ("Also say whether each meme is about HIS REQUEST: \"about\" is true when a follower sees his "
               "request's news, show, game or person in it, even in other words; false when it is about something "
               "else.\n")

TRUTH_EACH = 6                  # memes per truth call (12 ran out of room twice on 10 Dec: half a run unchecked)
TRUTH_OUT = 5000
CHECKERS = ("meme_judge", "meme_spare")   # Gemini Flash and its spares, then NVIDIA's big model unless the judge's
                                          # spares asked it already (VD-001): when Gemini's free day is used up the
                                          # facts are still checked (10 Dec 2026 laptop trial)


def _ask_checker(settings, pool, system: str, prompt: str, max_out: int):
    """Only the strong models check facts: Gemini Flash (then Hydrogen), then NVIDIA's big model, never its small
    backup (10 Dec 2026 trial: Groq's qwen 27B passed a meme that made no sense; his rule: a job that needs thinking
    gets the best model)."""
    asked: set = set()
    for role in CHECKERS:
        try:
            models = {(c["service"], c["model"]) for _, c in ai.chain(settings, role, backup=role == "meme_judge")}
        except ai.AIError:
            continue
        if asked and models <= asked:  # the judge's own spares already asked it (VD-001: NVIDIA is the judge's last)
            continue
        asked |= models
        got, reply = _ask(settings, pool, role, system, prompt, 0.1, max_out, backup=role == "meme_judge")
        if isinstance(got, dict):
            return got, reply
    return None, None


def fact_sheet(settings, pool, topic: str, sources: list[str]) -> dict:
    """The fact sheet for a meme on real people: {"events", "people", "unknown"}, each a list of short lines; {} when
    no AI answered (the sources alone are then the facts)."""
    text = "\n".join(f"- {x}" for x in sources)
    got, reply = _ask_checker(settings, pool, FACTS_SYSTEM, f"HIS REQUEST: {topic}\n\nSOURCES:\n{text}", 2500)
    if not isinstance(got, dict):
        return {}
    out = {k: [" ".join(str(x).split())[:220] for x in got.get(k) or [] if str(x).strip()][:8]
           for k in ("events", "people", "unknown")}
    return {**out, "by": f"{reply.service} {reply.model}"} if out["events"] else {}


def sheet_lines(sheet: dict) -> list[str]:
    """The fact sheet as the writer and the checker read it."""
    return ([f"- {x}" for x in sheet.get("events") or []] + [f"- {x}" for x in sheet.get("people") or []] +
            [f"- NOT KNOWN (never assume it): {x}" for x in sheet.get("unknown") or []])


def true_to_facts(settings, pool, facts: str, options: list[dict], topic: str = "") -> None:
    """The truth check: each meme's words and its template's situation against the facts. A meme that says or implies
    what the facts do not gets a fault; so does one the checker gave no answer on, after a second try (a meme on real
    people is never posted unchecked). With `topic` (his request) each meme also gets "about": whether the checker
    sees his request in it (True or False; None with no answer)."""
    system = TRUTH_SYSTEM.format(about=TRUTH_ABOUT if topic else "",
                                 about_field=', "about": true' if topic else "")
    ask = f"HIS REQUEST: {topic}\n\n" if topic else ""
    for at in range(0, len(options), TRUTH_EACH):
        part = options[at:at + TRUTH_EACH]
        answers = {}
        for _ in range(2):                         # the ones with no answer are asked once more
            left = [n for n in range(1, len(part) + 1) if n not in answers]
            if not left:
                break
            text = "\n".join(f"{k}. {show(part[n - 1])}" for k, n in enumerate(left, 1))
            got, reply = _ask_checker(settings, pool, system, f"{ask}FACTS:\n{facts}\n\nMEMES:\n{text}", TRUTH_OUT)
            for c in (got or {}).get("checks") or []:
                try:
                    k = int(c.get("n"))
                except (TypeError, ValueError, AttributeError):
                    continue
                if 1 <= k <= len(left) and isinstance(c, dict):
                    answers[left[k - 1]] = {**c, "n": left[k - 1], "by": f"{reply.service} {reply.model}"}
        for n, o in enumerate(part, 1):
            c = answers.get(n)
            if topic:
                a = (c or {}).get("about")
                o["about"] = None if a is None else (a is True or str(a).lower() == "true")
            if c is None:
                o.setdefault("faults", []).append("the facts could not be checked")
            elif c.get("ok") is False or str(c.get("ok")).lower() == "false":
                why = " ".join(str(c.get("why") or "").split())[:120] or "says what the facts do not"
                o.setdefault("faults", []).append(f"not true to the facts: {why}")
            o["truth"] = c


# --- did it land (10 Dec 2026) -----------------------------------------------------------------------------------
# The last look (memes.last_look) read "Hum amar hain" under "GTA 5 Online (launched 2 weeks after game)" as GTA 5
# Online living forever, and scored it 6: the joke meant (GTA 6 Online pushed to 2027 while GTA 5 Online still runs)
# never reached the picture. He: "that joke is doesn't landing … something wrong with the top line".

LANDS_SYSTEM = (
    "A meme's writer meant one joke. A follower who saw only the finished picture got a reading of it. Say whether the "
    "follower got the joke that is ON THE MEME: the same turn (what makes it funny) and the same thing it is about; "
    "for a meme on news or on a request, the news itself, not only a side fact of it. A reading that misses the part "
    "that makes it funny, or is about something else, did not land. Small differences in wording do not matter.\n"
    "Judge only by what the meme shows (its words and its template): the writer's note may name a film, a line or a "
    "reason that never made it onto the meme, and a follower cannot miss what is not there. When the reading fits the "
    "words on the meme, it landed.\n"
    'Answer only with JSON: {"landed": true, "missed": "what the follower missed, in a few words, or \'\'"}')


def landed(settings, pool, o: dict, reading: dict, topic: str = "") -> dict | None:
    """Whether the follower's reading (the last look's) is the joke the writer meant: {"landed", "missed", "by"}, or
    None when no strong model answered (the meme then goes on the last look's score alone)."""
    shown = [f"top: {o.get('setup') or ''}"] + ([f"bottom: {o['punch']}"] if o.get("punch") else []) + \
        ([f"said on the picture: {o['dialogue']}"] if o.get("dialogue") else []) + \
        ([f"labels: {' | '.join(str(x) for x in o['labels'])}"] if o.get("labels") else []) + \
        ([f"template: {o['template']}"] if o.get("template") else [])
    meant = ["ON THE MEME: " + "; ".join(shown),                 # 12 Dec 2026: "South dubbed films on TV every
             f"THE WRITER'S NOTE OF THE JOKE: {o.get('flip') or o.get('punch') or o.get('dialogue') or ''}"]
    #                                                             weekend: Hum amar hain" was failed over a Mirzapur line
    #                                                             that was only in the writer's note
    if o.get("fits"):
        meant.append(f"WHY THE PICTURE FITS: {o.get('fits')}")
    if o.get("dialogue") and o.get("said_by"):
        meant.append(f"WHO SAYS IT TO WHOM: {o.get('said_by')}")
    if topic:
        meant.append(f"IT WAS MADE ON THIS NEWS OR REQUEST: {topic}")
    got_by = [f"JOKE: {reading.get('joke') or ''}", f"ABOUT: {reading.get('about') or ''}"]
    if reading.get("who"):
        got_by.append(f"WHO SAYS IT TO WHOM: {reading.get('who')}")
    got, reply = _ask_checker(settings, pool, LANDS_SYSTEM, "\n".join(meant) + "\n\nTHE FOLLOWER'S READING:\n" +
                              "\n".join(got_by), 1500)
    if not isinstance(got, dict) or "landed" not in got:
        return None
    yes = got.get("landed") is True or str(got.get("landed")).lower() == "true"
    return {"landed": yes, "missed": " ".join(str(got.get("missed") or "").split())[:200],
            "by": f"{reply.service} {reply.model}"}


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
