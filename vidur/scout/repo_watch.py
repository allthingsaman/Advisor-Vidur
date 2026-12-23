"""The repo watch at work (VD-002, phase 2): what it collects, when it judges, what reaches the owner and what he answers.
The finder and the judge themselves are in repos.py.

  through the day   collect(): the new posts of the Instagram pages in `scout.repos.pages` and GitHub's trending list. A
                    Reel's cover shows the repo's page, a plain text reader (cover_text.py) reads its address; a "top 10"
                    post names its repos in the caption. Each repo is kept once, for ever, in the table repo_finds.
  at night          night(): 3 to 6 AM, after the 1 AM learning, repo by repo, the longest waiting first. A busy service or
                    GitHub's used-up free hour stops the run; what is left waits for the next one. Nothing is lost.
  in the morning    the watch "repos" (watches.py) sends one card per need, only for a gain of 7 of 10 and up.
  on Sundays        a short list: gains of 6, lists of links, finds for a project on hold, "later" ones; and how many were
                    looked at and why the rest were not.

While `scout.repos.log_only` is true nothing is sent: `python -m vidur repos log` shows what would have gone. "Make it a
task" writes nothing by itself: it puts the find on the list that Claude Code reads (`python -m vidur repos tasks`), checks
again and turns into a task. "Not useful" is a lesson: the judge's last reader sees it from the next night on.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import subprocess
import tempfile
import time
from pathlib import Path

from .. import ai, db, instagram, net
from ..words import cut
from . import mark, repos, seen

DAY = 86400
READER = Path(__file__).with_name("cover_text.py")
COLLECT_REST = 4 * 3600         # the sources are read again after this long
NIGHT = range(3, 6)             # hours (India) in which repos are judged; the learning has the hours before
RUN_SECONDS = 14 * 60           # no new repo is started after this: the job runs every 20 minutes
TRIES = 5                       # a repo whose page can't be read this often, for this long, is given up
GIVE_UP = 7 * DAY
MISSES = 3                      # so many pages in a row that can't be read: the internet or GitHub is down, stop
MORNING_MOST = 3                # messages a morning at most; the rest go the next days
NEED_REST = 30 * DAY            # after a message for a need, the next find for the same need goes on the Sunday list
SUNDAY_MOST = 10
LOG_NIGHTS = 3
POST_FIELDS = "caption,timestamp,permalink,media_type,media_url,thumbnail_url"
NAMES = {"clipkaro": "ClipKaro", "postkaro": "PostKaro", "editkaro": "EditKaro", "designkaro": "DesignKaro",
         "vidur": "Vidur", "tulika": "Tulika AI"}
REPO_OF = {"clipkaro": "ClipKaro", "postkaro": "PostKaro", "editkaro": "EditKaro", "designkaro": "DesignKaro"}
TITLE = "Vidur · Repo watch"


def _cfg(settings) -> dict:
    return settings.get("scout.repos") or {}


def is_on(settings, conn) -> bool:
    from . import watches
    return bool((watches.get(settings, conn, "repos") or {}).get("on"))


def quiet(settings) -> bool:
    """Only the log is written, nothing goes to him (the first days, until Claude has read the log)."""
    return bool(_cfg(settings).get("log_only", True))


def url(row) -> str:
    return ("https://huggingface.co/" if row["host"] == "huggingface" else "https://github.com/") + row["repo"]


# ---------- collecting ----------

def add(conn, repo: str | None, source: str, now: int, host: str = "github", link: str = "", caption: str = "",
        problem: str = "") -> bool:
    """One repo to judge, or (repo None) a post whose repo wasn't found. False when it is known already."""
    if repo is None and conn.execute("SELECT 1 FROM repo_finds WHERE repo IS NULL AND link = ?", (link,)).fetchone():
        return False
    return conn.execute(
        "INSERT OR IGNORE INTO repo_finds (host, repo, source, link, caption, found_at, state, problem) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (host, repo, source, link, cut(" ".join((caption or "").split()), 600), now,
                                            "waiting" if repo else "lost", problem or None)).rowcount == 1


def read_covers(settings, home, pictures: list[str]) -> dict[str, list[str]]:
    """The text on these pictures, by the small text reader in its own Python. Raises RuntimeError when it can't run."""
    python = Path(str(_cfg(settings).get("reader") or "")).expanduser()
    if not python.is_file():
        raise RuntimeError(f"the text reader isn't installed ({python})")
    models = Path(home) / "models" / "ocr"
    models.mkdir(parents=True, exist_ok=True)
    try:
        r = subprocess.run([str(python), str(READER), str(models), *pictures], capture_output=True, text=True, timeout=300)
        return json.loads(r.stdout)
    except (OSError, subprocess.SubprocessError, ValueError) as e:
        raise RuntimeError(f"the text reader failed ({type(e).__name__})") from None


def posts(settings, conn, home, page: str, get=None) -> list[dict]:
    """The page's newest posts, through the owner's own Instagram login (Business Discovery)."""
    from .. import connections
    slug, info = next(iter(instagram.accounts(conn).items()), ("", {}))
    token = connections.store(home).get(instagram._key(slug)) if slug else None
    if not token:
        raise instagram.InstagramError("no Instagram account is connected")
    got = (get or instagram._get)(info["user_id"], token, settings, fields=
                                  f"business_discovery.username({page}){{media.limit(20){{{POST_FIELDS}}}}}")
    return (((got or {}).get("business_discovery") or {}).get("media") or {}).get("data") or []


def from_page(settings, conn, home, page: str, trending: list[str], now: int, read=None, get=None) -> int:
    """The repos in this page's new posts. A post is remembered only once its repo is settled, so a limit or a failed
    call means "next time", never "lost"."""
    found = [p for p in posts(settings, conn, home, page, get) if p.get("permalink")]
    old = seen(conn, "repos", [p["permalink"] for p in found])
    todo = [p for p in found if p["permalink"] not in old]
    source, rows, new = f"@{page}", [], 0
    with tempfile.TemporaryDirectory() as folder:
        files = {}
        for i, p in enumerate(todo):
            r = net.get(p.get("thumbnail_url") or p.get("media_url") or "")
            if r.status == 200:                          # else this post waits for the next time
                files[i] = str(Path(folder) / f"{i:02d}.jpg")
                Path(files[i]).write_bytes(r.body)
        text = (read or read_covers)(settings, home, list(files.values())) if files else {}
    todo = [(p, repos.address(text.get(files[i]) or []) or repos.address((p.get("caption") or "").splitlines()))
            for i, p in enumerate(todo) if i in files]
    for (p, where), item in zip(todo, repos.confirm_all([w for _, w in todo])):
        host, names = where["host"] if where else "github", repos.listed(p.get("caption") or "")
        if host == "huggingface":
            item = repos.model_page(where["owner"], where["name"])
        if not where and names:                          # a "top 10" post: taken only when most of its names are clear
            full = [x for x in dict.fromkeys(repos.by_bare_name(n, trending) for n in names) if x]
            if 2 * len(full) >= len(names):
                rows += [(x, host, p, "") for x in full]
                continue
        rows.append((item["full_name"] if item else None, host, p, "" if item else
                     f"GitHub knows no {where['owner']}/{where['name']}" if where else "no address on its picture"))
    for name, host, p, why in rows:
        new += add(conn, name, source, now, host, p["permalink"], p.get("caption") or "", why) and bool(name)
    mark(conn, "repos", [p["permalink"] for p, _ in todo], now)          # commits
    return new


@instagram.metered
def collect(settings, conn, home, now: int | None = None, force: bool = False, read=None, get=None) -> dict:
    """Read every source whose time has come: {"new": how many repos, "problems": [...]}. When each source last worked is
    kept for the health card (`repos_read`)."""
    now = int(now or time.time())
    at = db.get_meta(conn, "repos_collected") or 0
    if not force and now - at < COLLECT_REST:
        return {"new": 0, "problems": []}
    conn.commit()                                        # never hold the database while a site answers
    worked, problems, new, names = db.get_meta(conn, "repos_read") or {}, [], 0, []

    def source(name, fn):
        nonlocal new
        state = worked.setdefault(name, {"ok": now, "why": ""})
        try:
            new += fn()
            state.update(ok=now, why="")
        except (instagram.InstagramError, net.NetError, RuntimeError, ValueError) as e:
            state["why"] = str(e)[:200]
            problems.append(f"{name}: {e}")

    def trending():
        r = net.get(repos.TRENDING, {"User-Agent": "repo-reader"})
        names.extend(repos.trending(r.text) if r.status == 200 else [])
        if not names:
            raise net.NetError(f"the trending page gave no repos (HTTP {r.status})")
        got = sum(add(conn, x, "trending", now) for x in names)
        conn.commit()
        return got
    if _cfg(settings).get("trending", True):
        source("trending", trending)
    for page in _cfg(settings).get("pages") or []:
        page = str(page).lstrip("@").strip()
        source(f"@{page}", lambda page=page: from_page(settings, conn, home, page, names, now, read, get))
    db.set_meta(conn, "repos_read", worked)
    db.set_meta(conn, "repos_collected", now)
    conn.commit()
    return {"new": new, "problems": problems}


# ---------- judging ----------

def turned_down(conn) -> dict[str, list[str]]:
    """Per project, what he called "not useful": the newest 8, each with what it does."""
    out: dict[str, list[str]] = {}
    for r in conn.execute("SELECT repo, project, result FROM repo_finds WHERE answer = 'no' AND project IS NOT NULL "
                          "ORDER BY answered_at DESC"):
        does = ((json.loads(r["result"] or "{}").get("look")) or {}).get("does") or ""
        got = out.setdefault(r["project"], [])
        if len(got) < 8:
            got.append(f"{r['repo']}: {cut(does, 160)}")
    return out


def tier(got: dict) -> str:
    """Where a judged repo goes: "message", "sunday" or "no". A find for a project on hold can wait for Sunday."""
    if got.get("send") and not got.get("on_hold"):
        return "message"
    return "sunday" if got.get("send") or got.get("near") else "no"


def look_at(conn, settings, home, pool, row, now: int, have: dict | None = None) -> dict:
    """Judge one row and keep what was said. Raises ai.AIError (the service is busy) and net.NetError (a page can't be
    read now); the row then stays as it is."""
    conn.commit()
    have = have or repos.cards(home)
    item = repos.by_name(row["repo"], row["host"])
    if item is None:
        conn.execute("UPDATE repo_finds SET state = 'lost', problem = 'it is gone', judged_at = ? WHERE id = ?",
                     (now, row["id"]))
        conn.commit()
        return {"repo": row["repo"], "send": False, "step": "gone", "why": "it no longer exists"}
    got = repos.judge(item, repos.page_text(item), row["caption"] or "", have, settings, pool, now,
                      turned=turned_down(conn))
    look, size = got.get("look") or {}, (got.get("doubt") or {}).get("size")
    got["facts"] = {k: v for k, v in repos.about(item, now).items() if k in ("stars", "licence", "language", "age_days")}
    conn.execute("UPDATE repo_finds SET state = 'judged', problem = NULL, judged_at = ?, step = ?, tier = ?, project = ?, "
                 "need = ?, why = ?, size = ?, result = ? WHERE id = ?",
                 (now, got["step"], tier(got), look.get("project") or None, look.get("touches") or None, got["why"], size,
                  json.dumps(got, ensure_ascii=False), row["id"]))
    conn.commit()
    return got


def night(settings, conn, home, pool, now: int | None = None, clock=time.time) -> dict:
    """Judge what waits, until the time is up or a service says "later": {"judged", "left", "stopped"}."""
    now = int(now or clock())
    have = repos.cards(home)
    end, done, misses, stopped = clock() + RUN_SECONDS, 0, 0, ""
    rows = conn.execute("SELECT * FROM repo_finds WHERE state = 'waiting' ORDER BY tries, found_at, id").fetchall()
    if not [k for k in have if k != repos.MACHINES]:
        rows, stopped = [], "there are no project cards"

    def missed(row, e, given_up=False):                  # it goes to the back of the line, so it never blocks the others
        conn.execute("UPDATE repo_finds SET tries = tries + 1, problem = ?, state = ? WHERE id = ?",
                     (str(e)[:200], "lost" if given_up else "waiting", row["id"]))
        conn.commit()
    for row in rows:
        if clock() >= end:
            stopped = "the time is up"
            break
        try:
            look_at(conn, settings, home, pool, row, now, have)
            done, misses = done + 1, 0
        except ai.AIError as e:                          # no weaker model steps in: the repo waits
            missed(row, e)
            stopped = f"the judge is busy ({e})"
            break
        except net.NetError as e:
            limit, misses = re.search(r"HTTP (403|429)", str(e)), misses + 1
            missed(row, e, not limit and row["tries"] + 1 >= TRIES and now - row["found_at"] >= GIVE_UP)
            if limit or misses >= MISSES:
                stopped = f"GitHub's free hour is used up ({e})" if limit else f"pages can't be read ({e})"
                break
    left = conn.execute("SELECT COUNT(*) FROM repo_finds WHERE state = 'waiting'").fetchone()[0]
    if done or not (left or stopped):
        nights = db.get_meta(conn, "repos_nights") or []
        day = dt.datetime.fromtimestamp(now, settings.tz).date().isoformat()
        if day not in nights:
            db.set_meta(conn, "repos_nights", (nights + [day])[-30:])
    db.set_meta(conn, "repos_night", {"at": now, "judged": done, "left": left, "stopped": stopped})
    conn.commit()
    return {"judged": done, "left": left, "stopped": stopped}


def run(settings, conn, home, pool, now: int | None = None, clock=time.time) -> dict:
    """The timed job: collect when it is time, and judge at night."""
    now = int(now or clock())
    if not is_on(settings, conn):
        return {}
    out = {"collect": collect(settings, conn, home, now)}
    if dt.datetime.fromtimestamp(now, settings.tz).hour in NIGHT:
        out["night"] = night(settings, conn, home, pool, now, clock)
    return out


# ---------- what he reads ----------

def get(conn, value):
    return conn.execute("SELECT * FROM repo_finds WHERE id = ?", (int(value),)).fetchone() if str(value).isdigit() else None


def _from(row) -> str:
    return {"trending": "GitHub's trending list", "you": "the link you sent"}.get(row["source"], row["source"])


def _facts(row) -> str:
    f = json.loads(row["result"] or "{}").get("facts") or {}
    stars = int(f.get("stars") or 0)
    n = f"{stars / 1000:.1f}k".replace(".0k", "k") if stars >= 1000 else str(stars)
    lic = str(f.get("licence") or "none")
    lic = "its own licence" if lic.lower().startswith(("noassertion", "other", "its own")) else f"licence {lic}"
    return f"{n} {'likes' if row['host'] == 'huggingface' else 'stars'} · {lic} · from {_from(row)}"


def text_of(row, others=()) -> str:
    """One find in full, in the order he needs it: what gets better, against what he has, the catch, the first step."""
    got = json.loads(row["result"] or "{}")
    look, d = got.get("look") or {}, got.get("doubt") or {}
    name = NAMES.get(row["project"] or "", "none of your projects")
    out = [f"{TITLE} · {row['repo']}", f"For {name}" + (f" · size of the gain {row['size']} of 10" if row["size"] else ""), ""]
    for head, said in (("What it is", look.get("does")), ("What gets better", d.get("gain") or look.get("better")),
                       ("You use now", look.get("today")), ("On the project's card" if not str(look.get("under") or "still needs").lower().startswith("still needs")
                        else "The need", row["need"]),
                       ("The catch", d.get("catch")), ("First step", d.get("first_step"))):
        if said and said.strip().lower() not in ("none", "not stated", ""):
            out.append(f"{head}: {said}")
    if row["tier"] == "no":
        out.append(f"Why not: {row['why']}")
    if others:
        out += ["", "The same need, a little weaker: " + ", ".join(f"[{o['repo']}]({url(o)})" for o in others)]
    return "\n".join(out + ["", _facts(row), url(row)])


ANSWERED = {"task": "✅ On Claude's list", "no": "✖ Not useful, noted", "later": "🕒 Later: on a Sunday list",
            "done": "✅ Claude made it a task"}


def keys(row) -> list:
    if row["state"] != "judged" or row["answer"] in ("task", "no", "done"):
        return []
    n = row["id"]
    return [[("✅ Make it a task", f"vd:gt:{n}")], [("✖ Not useful", f"vd:gx:{n}"), ("🕒 Later", f"vd:gl:{n}")]]


def card(row, others=()):
    from ..buttons import Card
    said = text_of(row, others)
    return Card(said, keys(row) + [[(cut(o["repo"].split("/")[-1], 30), f"vd:go:{o['id']}")] for o in others],
                bold=(said.split("\n")[0],))


def _open(conn, which: str) -> list:
    return conn.execute("SELECT * FROM repo_finds WHERE state = 'judged' AND tier = ? AND sent_at IS NULL AND answer IS "
                        "NULL ORDER BY size DESC, judged_at", (which,)).fetchall()


def _later(conn) -> list:
    """What he called "later", until it has been on a Sunday list."""
    return conn.execute("SELECT * FROM repo_finds WHERE answer = 'later' AND answered_at >= sent_at ORDER BY size DESC"
                        ).fetchall()


def _same_need(row) -> tuple:
    return row["project"], " ".join(str(row["need"] or row["repo"]).lower().split())


def ready(conn, now: int) -> list[list]:
    """The messages to send, one per need: [[the best find, others for the same need ...], ...]. A need that had a message
    in the last 30 days gets no second one: its finds go to the Sunday list."""
    lately = {_same_need(r) for r in conn.execute("SELECT * FROM repo_finds WHERE tier = 'message' AND sent_at >= ?",
                                                  (now - NEED_REST,))}
    groups: dict[tuple, list] = {}
    for r in _open(conn, "message"):
        if _same_need(r) not in lately:
            groups.setdefault(_same_need(r), []).append(r)
    return list(groups.values())


def for_sunday(conn, now: int) -> list:
    going = {r["id"] for g in ready(conn, now) for r in g}
    rows = _later(conn) + [r for r in _open(conn, "message") if r["id"] not in going] + _open(conn, "sunday")
    return rows[:SUNDAY_MOST]


def why_sunday(row) -> str:
    got = json.loads(row["result"] or "{}")
    if row["answer"] == "later":
        return "you said later"
    if got.get("on_hold"):
        return f"{NAMES.get(row['project'], row['project'])} is on hold"
    if (got.get("code") or {}).get("verdict") == "LIST":
        return "a list of links, not a tool by itself"
    return "a smaller gain" if row["tier"] == "sunday" else "you already had a message for this need"


def sunday_text(rows: list) -> str:
    out = [f"{TITLE} · Sunday list", "Nothing urgent: good to know. Tap a number for the whole card."]
    for n, r in enumerate(rows, 1):
        gain = (json.loads(r["result"] or "{}").get("doubt") or {}).get("gain") or r["why"] or ""
        out += ["", f"{n}. [{r['repo']}]({url(r)}) · {NAMES.get(r['project'], r['project'])} · {why_sunday(r)}", cut(gain, 220)]
    return "\n".join(out)


def make(settings, conn, now: int) -> tuple[str, list[str], list[dict]]:
    """For the watch engine: (text, keys, items). items: {"ids": [...]} per message, {"sunday": [...]} for the list."""
    if quiet(settings):
        return "", [], []
    groups = ready(conn, now)[:MORNING_MOST]
    items = [{"ids": [r["id"] for r in g]} for g in groups]
    texts = [text_of(g[0], g[1:]) for g in groups]
    if dt.datetime.fromtimestamp(now, settings.tz).weekday() == 6:
        rows = for_sunday(conn, now)
        if rows:
            items.append({"sunday": [r["id"] for r in rows]})
            texts.append(sunday_text(rows) + "\n\n" + week_line(conn, now - 7 * DAY, now))
    return "\n\n———\n\n".join(texts), [f"find:{n}" for i in items for n in i.get("ids") or i["sunday"]], items


def sent(conn, items: list[dict], now: int) -> None:
    ids = [n for i in items for n in i.get("ids") or i.get("sunday") or []]
    conn.executemany("UPDATE repo_finds SET sent_at = ? WHERE id = ?", [(now, n) for n in ids])


def cards(conn, now: int) -> list:
    """The cards of the list the watch engine made just now."""
    from ..buttons import Card, grid
    last = db.get_meta(conn, "watch_last:repos") or {}
    out = []
    for i in last.get("items") or []:
        rows = [r for r in (get(conn, n) for n in i.get("ids") or i.get("sunday") or []) if r]
        if i.get("ids") and rows:
            out.append(card(rows[0], rows[1:]))
        elif rows:
            said = sunday_text(rows) + "\n\n" + week_line(conn, now - 7 * DAY, now)
            out.append(Card(said, grid([(str(n), f"vd:go:{r['id']}") for n, r in enumerate(rows, 1)], 5),
                            bold=(said.split("\n")[0],)))
    return out


def counts(conn, a: int, b: int) -> dict:
    """What happened to the repos judged from a to b."""
    out = {"looked": 0, "message": 0, "sunday": 0, "have": 0, "no need": 0, "ruled out": 0, "thin": 0, "weak": 0, "lost": 0}
    for r in conn.execute("SELECT * FROM repo_finds WHERE judged_at BETWEEN ? AND ? OR (state = 'lost' AND judged_at IS "
                          "NULL AND found_at BETWEEN ? AND ?)", (a, b, a, b)):
        if r["state"] == "lost":
            out["lost"] += 1
            continue
        out["looked"] += 1
        verdict = ((json.loads(r["result"] or "{}").get("look")) or {}).get("verdict")
        out[r["tier"] if r["tier"] != "no" else "ruled out" if r["step"] == "gate" else "have" if verdict == "HAVE" else
            "no need" if r["step"] == "first look" else "thin" if r["step"] == "deep read" else "weak"] += 1
    return out


def week_line(conn, a: int, b: int) -> str:
    n = counts(conn, a, b)
    why = [f"{n[k]} {words}" for k, words in (
        ("no need", "that no project needs"), ("have", "you already have as good or better"),
        ("ruled out", "without a licence, closed or a copy"), ("thin", "with little real code behind the claim"),
        ("weak", "too small a gain"), ("lost", "that could not be found")) if n[k]]
    return (f"{n['looked']} repos looked at in 7 days: {n['message']} good enough for a message, {n['sunday']} for a Sunday "
            "list" + (". The rest: " + ", ".join(why) if why else "") + ".")


# ---------- his answers and commands ----------

def answer(conn, value, said: str, now: int):
    """His button on a find: task, no or later. Returns the row as it is now, or None."""
    row = get(conn, value)
    if row is None or row["answer"] in ("task", "no", "done"):
        return row
    conn.execute("UPDATE repo_finds SET answer = ?, answered_at = ?, sent_at = COALESCE(sent_at, ?) WHERE id = ?",
                 (said, now, now, row["id"]))
    conn.commit()
    return get(conn, value)


def tap(conn, what: str, value: str, now: int):
    """gt make it a task · gx not useful · gl later · go open its card. An answer turns the three buttons into one line;
    the buttons of the other finds on the card stay."""
    from ..buttons import OK, Reply
    row = get(conn, value)
    if row is None:
        return Reply("This find is no longer there. List: /repos", alert=True)
    if what == "go":
        return Reply(send=[card(row)])
    others = [[(cut(o["repo"].split("/")[-1], 30), f"vd:go:{o['id']}")] for o in conn.execute(
        "SELECT * FROM repo_finds WHERE tier = 'message' AND id != ? AND sent_at = ? AND project = ? AND need = ?",
        (row["id"], row["sent_at"], row["project"], row["need"]))]
    if row["answer"] in ("task", "no", "done"):
        return Reply("Already answered.", keys=[[(ANSWERED[row["answer"]], OK)]] + others)
    said = {"gt": "task", "gx": "no", "gl": "later"}[what]
    answer(conn, value, said, now)
    toast = {"task": "On the list. The next Claude Code chat checks it once more and writes the task.",
             "no": "Noted. The judge remembers it for this project.", "later": "OK, it comes again on a Sunday list."}[said]
    return Reply(toast, keys=[[(ANSWERED[said], OK)]] + others)


def _line(r) -> str:
    size = f", {r['size']} of 10" if r["size"] else ""
    return f"#{r['id']} {r['repo']} · {NAMES.get(r['project'], '-')}{size}"


def tasks_text(conn) -> str:
    rows = conn.execute("SELECT * FROM repo_finds WHERE answer = 'task' ORDER BY answered_at").fetchall()
    if not rows:
        return "No find is waiting to become a task."
    return "\n\n———\n\n".join([f"{len(rows)} waiting for Claude to check once more and write as a task:"]
                              + [f"#{r['id']}\n{text_of(r)}" for r in rows])


def overview(settings, conn, now: int):
    """/repos: how it stands, with a button for each find he hasn't answered."""
    from ..buttons import Card, grid
    from . import watches
    w = watches.get(settings, conn, "repos") or {}
    waiting = conn.execute("SELECT COUNT(*) FROM repo_finds WHERE state = 'waiting'").fetchone()[0]
    out = [f"{TITLE} · {'on, daily at ' + str(w.get('time')) if w.get('on') else 'off'}"]
    if quiet(settings):
        out.append("It only writes to its log for now. Nothing is sent until Claude has read the log.")
    out += ["", week_line(conn, now - 7 * DAY, now), f"{waiting} wait for the night."]
    unanswered = conn.execute("SELECT * FROM repo_finds WHERE state = 'judged' AND tier != 'no' AND COALESCE(answer, 'later') = 'later' AND "
                              "(sent_at IS NOT NULL OR ?) ORDER BY size DESC, judged_at DESC LIMIT 10",
                              (0 if quiet(settings) else 1,)).fetchall()
    if unanswered:
        out += ["", "Without your answer (tap one to open it):"] + [_line(r) for r in unanswered]
    tasks = conn.execute("SELECT * FROM repo_finds WHERE answer = 'task' ORDER BY answered_at").fetchall()
    if tasks:
        out += ["", "On Claude's list to become tasks:"] + [_line(r) for r in tasks]
    out += ["", "Check any repo: /repos check <link> · read the sources now: /repos new · on or off: /watches off repos"]
    return Card("\n".join(out), grid([(f"#{r['id']}", f"vd:go:{r['id']}") for r in unanswered], 5), bold=(out[0],))


def check(settings, conn, home, pool, link: str, now: int):
    """A link he sent: judged now, and always answered, also when the answer is no."""
    from ..buttons import Card
    where = repos.address([link])
    if not where:
        return Card("Send the link of a GitHub repo or a Hugging Face model: /repos check https://github.com/owner/name")
    name = f"{where['owner']}/{where['name']}"
    try:
        item = repos.by_name(name, where["host"])
        if item is None:
            return Card(f"There is no public repo at {name}.")
        add(conn, item["full_name"], "you", now, where["host"])
        row = conn.execute("SELECT * FROM repo_finds WHERE host = ? AND repo = ?", (where["host"], item["full_name"])).fetchone()
        if row["state"] != "judged":
            got = look_at(conn, settings, home, pool, row, now)
            row = get(conn, row["id"])
            conn.execute("UPDATE repo_finds SET sent_at = ? WHERE id = ?", (now, row["id"]))      # he has it now
            conn.commit()
            if got["step"] == "gate":
                return Card(f"{TITLE} · {row['repo']}\nNot looked at further: {got['why']}.\n{url(row)}")
    except ai.AIError:
        return Card(f"The judge is busy right now. {name} is on the list for tonight.")
    except net.NetError as e:
        return Card(f"Its page can't be read right now ({e}). Try again in an hour.")
    verdict = {"message": "Worth it.", "sunday": "Good to know, not urgent.", "no": "Not worth your time."}[row["tier"]]
    c = card(row) if row["tier"] != "no" else Card(text_of(row))
    c.text = verdict + "\n\n" + c.text
    return c


def log_text(settings, conn, now: int, days: int = 3) -> str:
    """For Claude: every repo judged in the last days, with what would have been sent."""
    rows = conn.execute("SELECT * FROM repo_finds WHERE COALESCE(judged_at, found_at) >= ? ORDER BY COALESCE(judged_at, "
                        "found_at), id", (now - days * DAY,)).fetchall()
    out = [f"Repo watch log, {days} days · {'log only' if quiet(settings) else 'live'} · nights: "
           + ", ".join(db.get_meta(conn, "repos_nights") or ["none"]), week_line(conn, now - days * DAY, now), ""]
    for r in rows:
        when = dt.datetime.fromtimestamp(r["judged_at"] or r["found_at"], settings.tz).strftime("%d %b %H:%M")
        what = r["tier"].upper() if r["tier"] else r["state"]
        out.append(f"{when} {what} #{r['id']} {r['repo'] or r['link']} [{r['source']}] {r['step'] or ''} "
                   f"{r['project'] or ''} {r['size'] or ''} · {r['why'] or r['problem'] or ''}")
        if r["tier"] in ("message", "sunday"):
            out.append("    " + text_of(r).replace("\n", "\n    "))
    return "\n".join(out)


def command(settings, conn, home, pool, arg: str, now: int):
    """/repos [new | tasks | check LINK | open N]; for Claude Code also: log [DAYS], done N, night."""
    words = (arg or "").split()
    what = words[0].lower() if words else ""
    rest = words[1] if len(words) > 1 else ""
    link = next((w for w in words if repos.address([w])), "")
    if link:
        return check(settings, conn, home, pool, link, now)
    if what in ("new", "naya", "fresh"):
        got = collect(settings, conn, home, now, force=True)
        left = conn.execute("SELECT COUNT(*) FROM repo_finds WHERE state = 'waiting'").fetchone()[0]
        return (f"{got['new']} new repos found. {left} wait to be judged tonight."
                + ("\nNot read: " + "; ".join(got["problems"]) if got["problems"] else ""))
    if what in ("tasks", "task"):
        return tasks_text(conn)
    if what == "open":
        row = get(conn, rest.lstrip("#"))
        return card(row) if row and row["state"] == "judged" else f"There is no judged find '{rest}'. List: /repos"
    if what == "log":
        return log_text(settings, conn, now, int(rest) if rest.isdigit() else 3)
    if what == "done":
        n = conn.execute("UPDATE repo_finds SET answer = 'done' WHERE id = ? AND answer = 'task'",
                         (int(rest.lstrip("#") or 0) if rest.lstrip("#").isdigit() else 0,)).rowcount
        conn.commit()
        return "Noted: it is a task now." if n else f"'{rest}' is not on the list of tasks."
    if what == "night":
        got = night(settings, conn, home, pool, now)
        return f"{got['judged']} judged, {got['left']} left" + (f"; stopped: {got['stopped']}" if got["stopped"] else "") + "."
    if what == "check":
        return "Which one? /repos check https://github.com/owner/name"
    return overview(settings, conn, now)


# ---------- the health card ----------

def card_version(card_text: str) -> str:
    m = re.search(r"card written for version (\d+\.\d+(?:\.\d+)?)", card_text, re.I)
    return m[1] if m else ""


def health(settings, conn, home, now: int) -> list[tuple[bool, str]]:
    """(fine or not, line) for the daily health card: a source that can't be read for 2 days, a judge that didn't get
    through for 2 days, a project that is newer than its card, and the end of the log days (once)."""
    if not is_on(settings, conn):
        return []
    out, cfg = [], _cfg(settings)
    using = {"trending"} if cfg.get("trending", True) else set()
    using |= {"@" + str(p).lstrip("@").strip() for p in cfg.get("pages") or []}
    for name, s in (db.get_meta(conn, "repos_read") or {}).items():
        if name in using and now - int(s.get("ok") or now) >= 2 * DAY:
            out.append((False, f"Repo watch: {name} can't be read for {(now - s['ok']) // DAY} days ({s.get('why') or '?'})."))
    oldest = conn.execute("SELECT MIN(found_at) FROM repo_finds WHERE state = 'waiting'").fetchone()[0]
    newest_judged = conn.execute("SELECT MAX(judged_at) FROM repo_finds").fetchone()[0] or 0
    if oldest and now - oldest >= 2 * DAY and now - newest_judged >= 2 * DAY:       # a long line that moves is fine
        last = db.get_meta(conn, "repos_night") or {}
        out.append((False, f"Repo watch: no repo was judged for 2 days, and some wait since {(now - oldest) // DAY} days "
                           f"({last.get('stopped') or 'no night run'})."))
    have = repos.cards(home)
    newest = {r["repo"]: r["release"] for r in conn.execute("SELECT repo, release FROM github_repos WHERE day = (SELECT "
                                                            "MAX(day) FROM github_repos)")}
    number = lambda v: tuple(int(x) for x in re.findall(r"\d+", v)[:3])    # noqa: E731
    for key, repo in REPO_OF.items():
        mine = card_version(have.get(key, ""))
        m = re.search(r"v?(\d+\.\d+(?:\.\d+)?)", newest.get(repo) or "")
        if mine and m and number(m[1]) > number(mine):
            out.append((False, f"Repo watch: {repo} is at {m[1]}, its card is from {mine}: ask Claude to update the card."))
    nights = db.get_meta(conn, "repos_nights") or []
    if quiet(settings) and len(nights) >= LOG_NIGHTS and not db.get_meta(conn, "repos_log_told"):
        db.set_meta(conn, "repos_log_told", now)
        out.append((False, f"Repo watch: {len(nights)} nights are in its log and nothing was sent. Tell Claude Code: \"read "
                           "the repo watch log\". It checks them and switches the messages on."))
    return out or [(True, "Repo watch: its sources and the judge work.")]
