"""The Vidur tab on Hermes' configuration page: what its five parts show, and the few things it may change.

  Setup        a checklist of what is set up and what is missing, and live tests (Telegram, AI, YouTube, LinkedIn)
  Connections  LinkedIn (sign in, days left, sign out); YouTube and Instagram (shown as they are)
  You          his channels, goals, hours, watches and cards; the settings file, checked before it is saved
  Posts        the drafts: waiting, timed, posted, skipped. Only looked at here: /post on Telegram publishes
  Persona      the persona file (SOUL.md), with a backup before every change

Plain functions that return plain data, so they run and are tested without Hermes. The tab's small web API
(plugin/dashboard/plugin_api.py) only calls these. Keys and passes never leave this file: only names and states do.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import shutil
import subprocess
import time
from pathlib import Path

from . import __version__, connections, db, goals, instagram, keys, paths
from . import settings as settings_mod
from .publish import linkedin, telegram

MAX_TEXT = 200_000              # the longest settings or persona text the tab will save
PLACES = {"telegram": "Telegram", "linkedin": "LinkedIn", "instagram": "Instagram"}
PERSONA_FILE = "SOUL.md"
PERSONA_MARK = "persona-from-tab"   # in the data folder: the persona was changed on the tab (deploy.sh keeps it)
JOB_PREFIX = "vidur-"


def hermes_home() -> Path:
    return Path(os.environ.get("HERMES_HOME") or Path.home() / ".hermes").expanduser()


def load(home: Path):
    """(settings, None) or (None, the problems in plain words)."""
    try:
        return settings_mod.load(home / paths.SETTINGS_FILE), None
    except settings_mod.SettingsError as e:
        return None, str(e)


def _env(hh: Path, environ: dict | None) -> dict:
    """The key file and the environment. Every value with a secret-looking name is hidden first, so scrub() takes it
    out of anything shown on the page (a job's last error, say)."""
    env = dict(environ) if environ is not None else {**keys.read_env_file(hh / ".env"), **os.environ}
    for name, value in env.items():
        if any(w in name.upper() for w in ("KEY", "TOKEN", "SECRET", "PASSWORD")):
            keys.hide(str(value).strip())
    return env


def _when(ts, tz) -> str:
    if not ts:
        return ""
    return dt.datetime.fromtimestamp(int(ts), tz).strftime("%d %b %Y, %H:%M").lstrip("0")


def _row(cid: str, name: str, state: str, note: str, how: str = "") -> dict:
    return {"id": cid, "name": name, "state": state, "note": keys.scrub(note), "how": how}


# --- Setup ---------------------------------------------------------------------------------------------------

def jobs(hh: Path, tz) -> list[dict]:
    """Vidur's own timed jobs from Hermes' list (other jobs, like his reminders, are left out)."""
    try:
        data = json.loads((hh / "cron" / "jobs.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    rows = data.get("jobs", []) if isinstance(data, dict) else data
    out = []
    for j in rows if isinstance(rows, list) else []:
        name = str(j.get("name") or "")
        if not name.startswith(JOB_PREFIX):
            continue
        sched = j.get("schedule")
        out.append({"name": name, "when": j.get("schedule_display") or (sched.get("expr") or sched.get("display", "")
                                                                         if isinstance(sched, dict) else str(sched or "")),
                    "on": bool(j.get("enabled")), "last": j.get("last_status") or "",
                    "last_at": _iso_when(j.get("last_run_at"), tz), "next_at": _iso_when(j.get("next_run_at"), tz),
                    "error": keys.scrub(str(j.get("last_error") or ""))[:200] if j.get("last_status") not in (None, "ok") else ""})
    return sorted(out, key=lambda j: j["name"])


def _iso_when(text, tz) -> str:
    if not text:
        return ""
    try:
        return dt.datetime.fromisoformat(str(text)).astimezone(tz).strftime("%d %b, %H:%M").lstrip("0")
    except ValueError:
        return str(text)


def setup(home: Path, hh: Path | None = None, environ: dict | None = None, now: int | None = None) -> dict:
    """The first-run checklist. Reads files and the database only; the live tests are in tests()."""
    hh = hh or hermes_home()
    now = int(now or time.time())
    env = _env(hh, environ)
    settings, problem = load(home)
    tz = settings.tz if settings else dt.timezone.utc
    rows = []
    if problem:
        rows.append(_row("settings", "Settings file", "problem", problem, "Fix it under You → Settings file."))
    else:
        own, watch = settings.channels("own"), settings.channels("watch")
        rows.append(_row("settings", "Settings file", "ok" if own else "todo",
                         f"{len(own)} channel(s) of yours, {len(watch)} you follow." if own else "No channel of yours yet.",
                         "" if own else "Add your channels under You → Settings file."))
    soul = hh / PERSONA_FILE
    rows.append(_row("persona", "Persona", "ok" if soul.exists() and soul.stat().st_size else "todo",
                     f"{soul.stat().st_size:,} characters, changed {_when(soul.stat().st_mtime, tz)}." if soul.exists()
                     else "No persona file yet.", "" if soul.exists() else "Write it under Persona."))
    tok, users = env.get("TELEGRAM_BOT_TOKEN", "").strip(), [u for u in env.get("TELEGRAM_ALLOWED_USERS", "").split(",") if u.strip()]
    if tok:
        keys.hide(tok)
    rows.append(_row("telegram", "Telegram bot", "ok" if tok and users else "todo",
                     ("The bot's token is set; " if tok else "No bot token; ")
                     + (f"{len(users)} allowed user(s)." if users else "no allowed user."),
                     "" if tok and users else "Hermes' Channels page → Telegram → Manual setup: the token and your user number."))
    conn = None
    try:
        conn = db.connect(home / paths.DB_FILE)
        services = keys.KeyPool.from_env(settings, conn, environ=env).services()
        ai = {s: n for s, n in services.items() if s != "youtube"}
        rows.append(_row("ai", "Free AI keys", "ok" if ai else "todo",
                         ", ".join(f"{s}: {n} key(s)" for s, n in ai.items()) if ai else "None found.",
                         "" if ai else "Add a free Groq key (GROQ_API_KEY) on Hermes' Keys page."))
        yt = services.get("youtube", 0)
        rows.append(_row("youtube_key", "YouTube data key", "ok" if yt else "todo",
                         f"{yt} key(s)." if yt else "None found: the collect reads public feeds only.",
                         "" if yt else "Add YOUTUBE_API_KEY (free, from Google Cloud) on Hermes' Keys page."))
        if settings:
            linked = [c for c in connections.status(settings, conn, home) if c["connected"]]
            mine = settings.channels("own")
            rows.append(_row("youtube", "Your YouTube numbers (read-only)",
                             "ok" if mine and len(linked) == len(mine) else "todo",
                             f"{len(linked)} of {len(mine)} channel(s) connected.",
                             "" if mine and len(linked) == len(mine) else "See Connections."))
        a, left = linkedin.account(conn), linkedin.days_left(conn, now)
        if not a:
            li = ("todo", "Not connected.", "Connections → LinkedIn.")
        elif left < 0:
            li = ("problem", "The pass ran out.", "Connections → LinkedIn: sign in again.")
        elif left <= linkedin.REMIND_DAYS:
            li = ("todo", f"{a.get('name') or 'Connected'}; the pass has only {left} day(s) left.",
                  "Connections → LinkedIn: sign in again.")
        else:
            li = ("ok", f"{a.get('name') or 'Connected'}; the pass has {left} day(s) left.", "")
        rows.append(_row("linkedin", "LinkedIn (posting only through /post)", *li))
        runs = db.last_runs(conn)
        newest = max((r["started_at"] for r in runs), default=None)
        bad = [r["part"] for r in runs if not r["ok"]]
        rows.append(_row("collect", "The hourly collect", "todo" if not runs else "problem" if bad else "ok",
                         "Never ran yet." if not runs else f"Last ran {_when(newest, tz)}."
                         + (f" Failed last time: {', '.join(bad)}." if bad else ""),
                         "" if runs and not bad else "See Hermes' Cron and Logs pages."))
    finally:
        if conn is not None:
            conn.close()
    js = jobs(hh, tz)
    broken = [j["name"] for j in js if j["on"] and j["last"] not in ("", "ok")]
    rows.append(_row("jobs", "Timed jobs", "todo" if not js else "problem" if broken else "ok",
                     f"{sum(j['on'] for j in js)} of Vidur's {len(js)} job(s) on." if js else "None of Vidur's jobs found.",
                     f"Last run went wrong: {', '.join(broken)}." if broken else ""))
    return {"version": __version__, "home": str(home), "checks": rows, "jobs": js,
            "done": sum(r["state"] == "ok" for r in rows), "total": len(rows)}


def tests(home: Path, hh: Path | None = None, environ: dict | None = None, now: int | None = None) -> list[dict]:
    """Live tests, one small call each: who the Telegram bot is, one tiny AI answer, one YouTube point, and who the
    LinkedIn pass belongs to. Nothing is sent or posted anywhere."""
    from . import ai
    from .collect import youtube

    hh = hh or hermes_home()
    env = _env(hh, environ)
    settings, problem = load(home)
    out = []

    def run(cid, name, fn):
        try:
            out.append(_row(cid, name, "ok", fn()))
        except Exception as e:          # every failure becomes one plain line; keys are scrubbed out of it
            out.append(_row(cid, name, "problem", str(e) or type(e).__name__))

    def tg():
        tok = env.get("TELEGRAM_BOT_TOKEN", "").strip()
        if not tok:
            raise RuntimeError("No bot token.")
        keys.hide(tok)
        me = telegram.call(tok, "getMe", {})
        return f"Telegram knows the bot: @{me.get('username')}."
    run("telegram", "Telegram bot", tg)
    if not settings:
        out.append(_row("settings", "Settings file", "problem", problem or ""))
        return out
    conn = db.connect(home / paths.DB_FILE)
    try:
        pool = keys.KeyPool.from_env(settings, conn, environ=env)

        def think():
            t = time.time()
            r = ai.ask("Reply with one word: ok", settings=settings, pool=pool, role="checker", max_out=50)
            return f"{r.service} {r.model} answered in {time.time() - t:.1f} s."
        run("ai", "Free AI", think)

        def yt():
            ids = [c["id"] for c in connections.status(settings, conn, home) if c["id"]]
            if not pool.services().get("youtube"):
                raise RuntimeError("No YouTube key.")
            got = youtube.channel_numbers(pool, ids[:1] or ["UC_x5XG1OV2P6uZZ5FSM9Ttw"])
            return f"YouTube answered (1 point): {got[0].get('name') if got else 'no channel found'}."
        run("youtube_key", "YouTube data key", yt)
        if linkedin.account(conn):
            run("linkedin", "LinkedIn pass", lambda: f"LinkedIn says the pass is {linkedin.check(conn, home, now)}'s.")
    finally:
        conn.close()
    return out


# --- Connections ---------------------------------------------------------------------------------------------

def connections_view(home: Path, environ: dict | None = None, now: int | None = None) -> dict:
    now = int(now or time.time())
    settings, problem = load(home)
    if not settings:
        return {"problem": problem}
    tz = settings.tz
    conn = db.connect(home / paths.DB_FILE)
    try:
        try:
            linkedin.app(settings, environ)
            app = True
        except linkedin.LinkedInError:
            app = False
        a, left = linkedin.account(conn), linkedin.days_left(conn, now)
        li = {"app": app, "connected": bool(a), "name": (a or {}).get("name") or "",
              "since": _when((a or {}).get("since"), tz), "until": _when((a or {}).get("expires_at"), tz),
              "days_left": left, "ran_out": bool(a) and left is not None and left < 0}
        yt = [{"name": c["name"], "connected": c["connected"], "since": _when(c["since"], tz),
               "newest_day": c["newest_day"] or ""} for c in connections.status(settings, conn, home)]
        got = instagram.accounts(conn)
        ig = [{"name": c["name"], "connected": c["slug"] in got, "username": (got.get(c["slug"]) or {}).get("username") or "",
               "since": _when((got.get(c["slug"]) or {}).get("since"), tz),
               "read": _when((got.get(c["slug"]) or {}).get("read_at"), tz)} for c in settings.channels("own")]
        return {"linkedin": li, "youtube": yt, "instagram": ig,
                "telegram_channel": settings.get("publish.telegram_channel") or ""}
    finally:
        conn.close()


def linkedin_start(home: Path, environ: dict | None = None, now: int | None = None) -> dict:
    settings, problem = load(home)
    if not settings:
        return {"ok": False, "error": problem}
    conn = db.connect(home / paths.DB_FILE)
    try:
        return {"ok": True, "url": linkedin.start(settings, conn, now, environ), "redirect": linkedin.REDIRECT,
                "minutes": linkedin.SIGN_IN_MINUTES}
    except linkedin.LinkedInError as e:
        return {"ok": False, "error": str(e)}
    finally:
        conn.close()


def linkedin_finish(home: Path, address: str, environ: dict | None = None, now: int | None = None) -> dict:
    settings, problem = load(home)
    if not settings:
        return {"ok": False, "error": problem}
    conn = db.connect(home / paths.DB_FILE)
    try:
        a = linkedin.finish(settings, conn, home, str(address or "")[:4000], now, environ)
        return {"ok": True, "name": a.get("name") or "", "days": (a["expires_at"] - a["since"]) // linkedin.DAY}
    except linkedin.LinkedInError as e:
        return {"ok": False, "error": keys.scrub(str(e))}
    finally:
        conn.close()


def linkedin_remove(home: Path) -> dict:
    conn = db.connect(home / paths.DB_FILE)
    try:
        return {"ok": linkedin.remove(conn, home)}
    finally:
        conn.close()


# --- You -----------------------------------------------------------------------------------------------------

def you(home: Path) -> dict:
    settings, problem = load(home)
    if not settings:
        return {"problem": problem}
    from .scout import watches

    tz = settings.tz
    conn = db.connect(home / paths.DB_FILE)
    try:
        chans = []
        for c in settings.get("content.channels", []):
            chans.append({"name": c.get("name", ""), "niche": c.get("niche", ""), "lean": c.get("lean", ""),
                          "note": c.get("note", ""), "watching": len(c.get("watch") or [])})
        week_goals = [{"text": goals.name(settings, g), "default": bool(g.get("default"))}
                      for g in goals.saved(settings, conn)]
        ws = [{"name": w["name"], "time": w["time"], "on": w["on"], "own": w["own"]}
              for w in watches.all_watches(settings, conn)]
    finally:
        conn.close()
    cards = []
    folder = home / "cards"
    for f in sorted(folder.glob("*.md")) if folder.is_dir() else []:
        cards.append({"name": f.name, "size": f.stat().st_size, "changed": _when(f.stat().st_mtime, tz)})
    return {"call_me": settings.get("owner.call_me") or "", "language": settings.get("owner.language") or "",
            "timezone": settings.get("hours.timezone") or "", "sleep": settings.get("hours.sleep") or "",
            "brief": settings.get("hours.morning_brief") or "", "big_goals": list(settings.get("goals") or []),
            "week_goals": week_goals, "channels": chans, "watches": ws, "cards": cards,
            "linkedin_name": settings.get("linkedin.name") or ""}


def settings_file(home: Path) -> dict:
    path = home / paths.SETTINGS_FILE
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    return {"name": path.name, "text": text, "lines": text.count("\n") + bool(text and not text.endswith("\n"))}


def _backup_name(folder: Path, name: str, now: int) -> Path:
    stamp = dt.datetime.fromtimestamp(now).strftime("%Y%m%d-%H%M")
    target = folder / f"{name}.before-tab-{stamp}"
    n = 2
    while target.exists():
        target = folder / f"{name}.before-tab-{stamp}-{n}"
        n += 1
    return target


def _write(path: Path, text: str, now: int) -> str | None:
    """Write the file safely (a full copy first, then one rename), keeping the old one as a backup. Returns the
    backup's name."""
    backup = None
    mode = 0o600
    if path.exists():
        mode = path.stat().st_mode & 0o777
        b = _backup_name(path.parent, path.name, now)
        shutil.copy2(path, b)
        backup = b.name
    tmp = path.with_name(f".{path.name}.saving")
    tmp.write_text(text, encoding="utf-8")
    os.chmod(tmp, mode)
    os.replace(tmp, path)
    return backup


def save_settings(home: Path, text: str, save: bool = False, now: int | None = None) -> dict:
    """Check the text as a settings file; with save, also put it in place (the old file is kept as a backup)."""
    text = str(text or "")
    if len(text) > MAX_TEXT:
        return {"ok": False, "problems": [f"That is {len(text):,} characters; the tab saves at most {MAX_TEXT:,}."]}
    if text and not text.endswith("\n"):
        text += "\n"
    path = home / paths.SETTINGS_FILE
    trial = home / f".{paths.SETTINGS_FILE}.checking"
    trial.write_text(text, encoding="utf-8")
    try:
        got = settings_mod.load(trial)
    except settings_mod.SettingsError as e:
        return {"ok": False, "problems": str(e).replace(str(trial), path.name).splitlines()}
    finally:
        trial.unlink(missing_ok=True)
    own, watch = got.channels("own"), got.channels("watch")
    summary = f"Fine: {len(own)} channel(s) of yours, {len(watch)} you follow."
    if not save:
        return {"ok": True, "saved": False, "summary": summary}
    if path.exists() and path.read_text(encoding="utf-8") == text:
        return {"ok": True, "saved": False, "summary": summary + " Nothing changed."}
    backup = _write(path, text, int(now or time.time()))
    return {"ok": True, "saved": True, "backup": backup,
            "summary": summary + " Saved; Vidur uses it from his next message and job."}


# --- Posts ---------------------------------------------------------------------------------------------------

def posts(home: Path, limit: int = 30) -> dict:
    settings, _ = load(home)
    tz = settings.tz if settings else dt.timezone.utc
    conn = db.connect(home / paths.DB_FILE)
    try:
        rows = conn.execute("SELECT * FROM drafts ORDER BY id DESC LIMIT ?", (limit * 4,)).fetchall()
    finally:
        conn.close()
    out = {"waiting": [], "timed": [], "posted": [], "skipped": []}
    for r in rows:
        d = dict(r)
        group = {"new": "waiting", "shown": "waiting", "failed": "waiting", "scheduled": "timed",
                 "posted": "posted"}.get(d["state"], "skipped")
        if len(out[group]) >= limit:
            continue
        try:
            results = json.loads(d.get("results") or "null")
        except ValueError:
            results = None
        out[group].append({
            "id": d["id"], "place": PLACES.get(d["target"], "Telegram") + (
                f" {d['account']}" if d["target"] == "instagram" and d.get("account") else ""), "by": d["made_by"],
            "source": d.get("source") or "", "text": d["text"], "picture": bool(d.get("image")),
            "made": _when(d["created_at"], tz), "goes_out": _when(d.get("scheduled_at"), tz),
            "posted": _when(d.get("posted_at"), tz), "link": d.get("post_ref") or "",
            "results": results if isinstance(results, dict) else None,
            "error": keys.scrub(d.get("error") or "") if d["state"] == "failed" else ""})
    return out


# --- Persona -------------------------------------------------------------------------------------------------

def persona(home: Path, hh: Path | None = None) -> dict:
    hh = hh or hermes_home()
    path = hh / PERSONA_FILE
    settings, _ = load(home)
    tz = settings.tz if settings else dt.timezone.utc
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    return {"text": text, "changed": _when(path.stat().st_mtime, tz) if path.exists() else "",
            "backups": len(list(hh.glob(PERSONA_FILE + ".before-*"))), "from_tab": (home / PERSONA_MARK).exists()}


def refresh_chats() -> str:
    """Tell every running chat to rebuild its prompt with the new persona on its next message (Hermes' own command)."""
    exe = shutil.which("hermes") or str(Path.home() / ".local/bin/hermes")
    try:
        r = subprocess.run([exe, "sessions", "refresh-prompts"], capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as e:
        return f"Chats were not told ({e}); a new chat (/new) uses the new persona."
    first = (r.stdout or r.stderr).strip().splitlines()
    return first[0][:200] if first else ("Done." if r.returncode == 0 else f"Hermes said nothing (code {r.returncode}).")


def save_persona(home: Path, text: str, hh: Path | None = None, refresh=refresh_chats, now: int | None = None) -> dict:
    hh = hh or hermes_home()
    text = str(text or "").replace("\r\n", "\n")
    if not text.strip():
        return {"ok": False, "error": "The persona can't be empty."}
    if len(text) > MAX_TEXT:
        return {"ok": False, "error": f"That is {len(text):,} characters; the tab saves at most {MAX_TEXT:,}."}
    if not text.endswith("\n"):
        text += "\n"
    path = hh / PERSONA_FILE
    if path.exists() and path.read_text(encoding="utf-8") == text:
        return {"ok": True, "saved": False, "note": "Nothing changed."}
    now = int(now or time.time())
    backup = _write(path, text, now)
    home.mkdir(parents=True, exist_ok=True)
    (home / PERSONA_MARK).write_text(f"changed on the Vidur tab at {dt.datetime.fromtimestamp(now):%Y-%m-%d %H:%M}\n",
                                     encoding="utf-8")
    return {"ok": True, "saved": True, "backup": backup, "note": refresh() if refresh else ""}
