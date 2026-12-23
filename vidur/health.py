"""The daily health card (Vidur 1.7.0): one script-only job before the 7 AM brief, silent when all is well.

It looks at:
- Hermes' timed jobs: a failed last run, a failure streak, a message that couldn't be delivered, a job long overdue
  (read from Hermes' own jobs file, read only), and what `hermes cron doctor` and `hermes cron incidents` report;
- the collect's parts that failed in the last day;
- the free AI per provider (Groq, Gemini, NVIDIA): calls, limits hit, a provider with every key resting;
- the AIs that look at pictures (1.24.0): no answer since when, and what goes out unlooked meanwhile; his alerts bot
  hears it the same day (eyes_alarm, run with the meme job), not only the next morning;
- YouTube: points and searches used against Vidur's caps;
- Meta: refused calls, and an hour near its budget (instagram.GRAPH_HOUR_SAFE);
- sign-ins: LinkedIn's pass running out, a YouTube sign-in Google ended (an app in "Testing" ends them every 7 days),
  and a Gmail app password that no longer logs in;
- free disk and memory on the server;
- a scout that found nothing new 3 days running (a broken source usually fails quietly);
- the repo watch (1.23.0): a source or the judge silent for 2 days, a project newer than its card;
- Hermes' version against its newest stable release, and the LinkedIn API version before LinkedIn retires it;
- one-time notices other parts left (db.add_notice), shown once.
Each problem is one line. The full picture, problems and all that is fine, goes into the Sunday review from the
last run's saved results. Plain code, no AI.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import shutil
import smtplib
import subprocess
import time
from pathlib import Path

from . import db, instagram, keys, mail, net, paths
from .ai import LOOKS, PER_MODEL
from .publish import linkedin

DAY = 86400
AI = ("groq", "gemini", "nvidia")
DISK_MIN_GB = 3
MEMORY_MIN_GB = 1
OVERDUE_S = 2 * 3600
LINKEDIN_WARN_DAYS = 60
LINKEDIN_PASS_DAYS = 14
HERMES_RELEASES = "https://api.github.com/repos/NousResearch/hermes-agent/releases/latest"
WATCH_NAMES = {"clips": "Clip Scout", "news": "the tech news scout", "jobs": "the jobs scout"}


def _check(part: str, ok: bool, line: str) -> dict:
    return {"part": part, "ok": ok, "line": line}


def _hermes() -> str | None:
    found = Path.home() / ".local/bin/hermes"
    return str(found) if found.exists() else shutil.which("hermes")


def _run(args: list[str]) -> str | None:
    """A Hermes command's output, or None when Hermes isn't here or the command fails."""
    exe = _hermes()
    if not exe:
        return None
    try:
        r = subprocess.run([exe, *args], capture_output=True, text=True, timeout=90)
    except (OSError, subprocess.SubprocessError):
        return None
    return (r.stdout + r.stderr).strip() if r.returncode == 0 else None


def _when(iso: str | None) -> float | None:
    try:
        return dt.datetime.fromisoformat(iso).timestamp() if iso else None
    except ValueError:
        return None


def jobs(jobs_file: Path, now: int, run=_run, tz=None) -> list[dict]:
    out = []
    try:
        data = json.loads(jobs_file.read_text())
    except (OSError, ValueError):
        return [_check("jobs", True, "Timed jobs: Hermes' jobs file is not on this computer.")]
    active = [j for j in data.get("jobs", []) if j.get("enabled") and (j.get("schedule") or {}).get("kind") != "once"]
    bad = []
    for j in active:
        name = j.get("name") or j.get("id")
        if j.get("last_status") not in (None, "ok"):
            streak = int(j.get("failure_streak") or 0)
            why = keys.scrub(str(j.get("last_error") or "no reason kept"))[:120]
            bad.append(f"{name} failed its last run" + (f" ({streak} in a row)" if streak > 1 else "") + f": {why}")
        if j.get("last_delivery_error"):
            bad.append(f"{name} ran, but its message was not delivered: "
                       f"{keys.scrub(str(j['last_delivery_error']))[:120]}")
        nxt = _when(j.get("next_run_at"))
        if nxt is not None and now - nxt > OVERDUE_S:
            bad.append(f"{name} is overdue since {dt.datetime.fromtimestamp(nxt, tz):%a %H:%M} (is Hermes' scheduler "
                       "on?)")
    out += [_check("jobs", False, line) for line in bad]
    doctor = run(["cron", "doctor"])
    if doctor is not None and "no issues" not in doctor.lower():
        out.append(_check("jobs", False, "hermes cron doctor: " + " | ".join(
            x.strip() for x in doctor.splitlines() if x.strip())[:300]))
    incidents = run(["cron", "incidents"])
    if incidents is not None and "no cron failure incidents" not in incidents.lower():
        out.append(_check("jobs", False, "hermes cron incidents: " + " | ".join(
            x.strip() for x in incidents.splitlines() if x.strip())[:300]))
    if not bad and len(out) == 0:
        out.append(_check("jobs", True, f"Timed jobs: all {len(active)} ran fine."))
    return out


def collect_parts(conn, now: int) -> list[dict]:
    rows = conn.execute("SELECT part, COUNT(*) AS n, MAX(note) AS note FROM runs WHERE ok = 0 AND started_at > ? "
                        "GROUP BY part", (now - DAY,)).fetchall()
    if not rows:
        return [_check("collect", True, "The hourly collect: every part ran fine.")]
    return [_check("collect", False, f"The collect's {r['part']} part failed {r['n']} time{'s' if r['n'] > 1 else ''} "
                                     f"in the last day: {keys.scrub(r['note'] or '')[:150]}") for r in rows]


def _usage(conn, service: str, day: str) -> list[dict]:
    return [dict(r) for r in conn.execute("SELECT * FROM usage WHERE service = ? AND day = ?", (service, day))]


def ai(conn, now: int) -> list[dict]:
    out = []
    for service in AI:
        rows = _usage(conn, service, keys.day_of(service, now - DAY))
        if not rows:
            continue
        calls, errors = sum(r["calls"] for r in rows), sum(r["errors"] for r in rows)
        hit = [r for r in rows if r["errors"]]
        per_model = service in PER_MODEL      # 17 Dec 2026: a Gemini key rests for one model, not all of them
        whose = "a model's" if per_model else "its" if len(hit) == 1 else "their"
        line = (f"{service.capitalize() if service != 'nvidia' else 'NVIDIA'} yesterday: {calls:,} calls on "
                f"{len(rows)} key{'s' if len(rows) > 1 else ''}"
                + (f", {len(hit)} hit {whose} limit" if hit else ""))
        bad = len(hit) == len(rows) or (calls and errors / calls > 0.2)
        if len(hit) == len(rows):
            line += (": every key ran out on at least one model (each model has its own free calls), so some AI "
                     "writing may have failed" if per_model else ": every key had to rest, so some AI writing may "
                                                                  "have failed")
        out.append(_check("ai", not bad, line + "."))
    return out or [_check("ai", True, "Free AI: no calls yesterday.")]


EYES_FAILS = 4                 # looks in a row that nobody answered ...
EYES_S = 3600                  # ... for this long: no longer a busy minute


def _eyes(settings, conn, now: int) -> str:
    """What to tell him when nobody has looked at a picture for a while ("" when all is well). From 18 to 23 Dec 2026
    every look failed and 28 news cards went out on code's checks alone, with nothing on the health card."""
    got = db.get_meta(conn, LOOKS) or {}
    since, fails = int(got.get("since") or 0), int(got.get("fails") or 0)
    if fails < EYES_FAILS or now - since < EYES_S:
        return ""
    at = dt.datetime.fromtimestamp(since, settings.tz)
    return (f"No AI has been able to look at a picture since {at.day} {at:%b, %H:%M} ({fails} tries): Instagram cards go "
            "out on code's checks alone, with no look at the photo. Ask Claude to check the picture models "
            f"(ai.looker). Last answer: {keys.scrub(str(got.get('why') or 'none'))[:140]}")


def eyes(settings, conn, now: int) -> list[dict]:
    why = _eyes(settings, conn, now)
    got = db.get_meta(conn, LOOKS) or {}
    if why:
        return [_check("pictures", False, why)]
    return [_check("pictures", True, "Picture checks: the AIs that see pictures answer.")] if got.get("ok_at") else []


def eyes_alarm(settings, conn, now: int) -> str:
    """The same line for his alerts bot, once per outage, as soon as it is one ("" otherwise)."""
    why = _eyes(settings, conn, now)
    got = db.get_meta(conn, LOOKS) or {}
    if not why or got.get("told"):
        return ""
    db.set_meta(conn, LOOKS, {**got, "told": now})
    conn.commit()
    return "⚠️ " + why


def youtube(settings, conn, now: int) -> list[dict]:
    day = keys.day_of("youtube", now - DAY)
    rows = _usage(conn, "youtube", day)
    units = sum(r["units"] for r in rows)
    cap = (settings.get("limits.youtube.units_per_day") or 10000) * max(len(rows), 1)
    searches = sum(r["calls"] for r in _usage(conn, "youtube_search", day))
    scap = settings.get("limits.youtube.searches_per_day") or 90
    line = f"YouTube yesterday: {units:,} of {cap:,} points, {searches} of {scap} searches."
    bad = units >= 0.9 * cap or searches >= scap or any(r["errors"] for r in rows)
    return [_check("youtube", not bad, line + (" Near the cap: some numbers may be missing." if bad else ""))]


def meta(settings, conn, now: int) -> list[dict]:
    day = dt.datetime.fromtimestamp(now - DAY, settings.tz).date().isoformat()
    rows = _usage(conn, "instagram", day)
    if not rows:
        return []
    calls, errors = sum(r["calls"] for r in rows), sum(r["errors"] for r in rows)
    busiest = max(rows, key=lambda r: r["calls"])
    line = f"Meta yesterday: {calls:,} calls, busiest hour {busiest['key_name']} with {busiest['calls']}"
    if errors:
        line += f"; {errors} refused (last: {busiest['last_error'] or 'HTTP error'})"
    bad = errors > 0 or busiest["calls"] >= instagram.GRAPH_HOUR_SAFE
    top = ((db.get_meta(conn, instagram.USAGE) or {}).get("days") or {}).get(day) or {}
    if top:                    # Meta's own meter (1.20.0): 75% of a limit on any day is worth his look
        line += f"; Meta's own meter peaked at app {top.get('app', 0)}%, account {top.get('account', 0)}%"
        bad = bad or max(top.get("app", 0), top.get("account", 0)) >= 75
    return [_check("meta", not bad, line + ".")]


def gmail_login(settings, environ=None, smtp=smtplib.SMTP) -> tuple[bool | None, str]:
    """(True, "") when Gmail takes the app password, (False, why) when it refuses, (None, "") with no Gmail keys."""
    addr, pw = mail.gmail_keys(settings, environ)
    if not (addr and pw):
        return None, ""
    keys.hide(pw)
    try:
        s = smtp(mail.GMAIL[0], mail.GMAIL[1], timeout=30)
        try:
            s.starttls()
            s.login(addr, pw)
        finally:
            try:
                s.quit()
            except Exception:
                pass
    except smtplib.SMTPAuthenticationError:
        return False, ("Gmail refused the app password (a changed Google password ends app passwords): make a new "
                       "one at myaccount.google.com/apppasswords and put it in GMAIL_APP_PASSWORD.")
    except (OSError, smtplib.SMTPException) as e:
        return False, keys.scrub(f"Gmail could not be reached ({type(e).__name__}).")
    return True, ""


def sign_ins(settings, conn, home, now: int, environ=None, smtp=smtplib.SMTP) -> list[dict]:
    out = []
    left = linkedin.days_left(conn, now)
    if left is not None:
        line = (f"LinkedIn pass: runs out in {left} days." if left >= 0 else "LinkedIn pass: it has run out.")
        out.append(_check("sign-ins", left > LINKEDIN_PASS_DAYS, line + ("" if left > LINKEDIN_PASS_DAYS else
                                                                        " Sign in again: scripts/connect-linkedin.sh.")))
    ended = conn.execute("SELECT COUNT(*) FROM runs WHERE part = 'analytics' AND started_at > ? AND note LIKE "
                         "'%ended this sign-in%'", (now - DAY,)).fetchone()[0]
    names = [k for (k,) in conn.execute("SELECT key FROM meta WHERE key LIKE 'connection:youtube:%'").fetchall()]
    since = [m["since"] for m in (db.get_meta(conn, k) or {} for k in names) if m.get("since")]
    if ended:
        out.append(_check("sign-ins", False, "Google ended a YouTube sign-in. If the Google Cloud app is in Testing, "
                                             "Google ends sign-ins every 7 days: set it to In production (Cloud Console "
                                             "→ Google Auth Platform → Audience), then: python -m vidur connect youtube."))
    elif since:
        age = (now - min(since)) // DAY
        if age >= 8:
            out.append(_check("sign-ins", True, f"YouTube sign-in: working {age} days on, so Google's app is not in "
                                                "Testing (those end in 7 days)."))
        else:
            out.append(_check("sign-ins", True, f"YouTube sign-in: {age} days old. If it still works after 7 days, "
                                                "Google's app is not in Testing."))
    ok, why = gmail_login(settings, environ, smtp)
    if ok is not None:
        out.append(_check("sign-ins", ok, "Gmail: the app password logs in." if ok else why))
    return out


def machine(home: Path) -> list[dict]:
    out = []
    try:
        disk = shutil.disk_usage(home)
        free = disk.free / 1e9
        out.append(_check("machine", free >= DISK_MIN_GB and disk.free / disk.total >= 0.1,
                          f"Disk: {free:.1f} GB free of {disk.total / 1e9:.0f} GB."))
    except OSError:
        pass
    try:
        info = Path("/proc/meminfo").read_text()
        avail = int(re.search(r"MemAvailable:\s+(\d+)", info).group(1)) / 1e6
        out.append(_check("machine", avail >= MEMORY_MIN_GB, f"Memory: {avail:.1f} GB free."))
    except (OSError, AttributeError):
        pass
    return out


def scouts(conn) -> list[dict]:
    out = []
    for (key,) in conn.execute("SELECT key FROM meta WHERE key LIKE 'watch_counts:%'"):
        wid = key.split(":", 1)[1]
        if wid == "repos":                               # most days nothing is worth a message: it has its own check
            continue
        runs = db.get_meta(conn, key) or []
        last = {d: n for d, n in runs}                       # one count a day: the day's last run
        days = sorted(last)[-3:]
        name = WATCH_NAMES.get(wid, f"the watch {wid}")
        if len(days) == 3 and all(last[d] == 0 for d in days):
            out.append(_check("scouts", False, f"{name[0].upper() + name[1:]} found nothing new 3 days running: a "
                                               "source may be broken."))
    return out


def repo_watch(settings, conn, home: Path, now: int) -> list[dict]:
    from .scout import repo_watch as watch
    return [_check("repo watch", ok, line) for ok, line in watch.health(settings, conn, home, now)]


def _version(text: str | None) -> tuple[int, ...] | None:
    m = re.search(r"v?(\d+)\.(\d+)\.(\d+)", text or "")
    return tuple(int(x) for x in m.groups()) if m else None


def hermes_version(conn, run=_run) -> list[dict]:
    have = _version(run(["--version"]))
    if have is None:
        return []
    newest = None
    try:
        r = net.get(HERMES_RELEASES, {"Accept": "application/vnd.github+json"})
        if r.status == 200:
            newest = _version(r.json().get("tag_name"))
    except net.NetError:
        pass
    mine = ".".join(map(str, have))
    if newest is None or newest <= have:
        return [_check("versions", True, f"Hermes {mine}" + (": the newest stable." if newest else "."))]
    new = ".".join(map(str, newest))
    told = db.get_meta(conn, "hermes_told")
    db.set_meta(conn, "hermes_told", new)
    return [_check("versions", told == new, f"Hermes {mine} on the server; the newest stable is {new}. Read its "
                                            "release notes for security fixes, try it on the laptop first, then update.")]


def linkedin_version(settings, now: int) -> list[dict]:
    v = linkedin.version(settings)
    m = re.fullmatch(r"(\d{4})(\d{2})", v)
    if not m:
        return []
    year, month = int(m.group(1)), int(m.group(2))
    ends = dt.date(year + 1, month, 15)                   # LinkedIn keeps a version about a year (202601: 15 Jan 2027)
    left = (ends - dt.datetime.fromtimestamp(now, settings.tz).date()).days
    ok = left > LINKEDIN_WARN_DAYS
    return [_check("versions", ok, f"LinkedIn API version {v}: LinkedIn retires it around {ends:%d %b %Y}"
                                   + ("." if ok else f" ({left} days): set linkedin.api_version to a newer one."))]


def alerts_bot(settings, conn, environ=None) -> list[dict]:
    """His alerts bot (1.20.0): a problem only when it is set up and its last send failed."""
    from . import important
    if not important.token(settings, environ):
        return []
    st = db.get_meta(conn, important.STATUS) or {}
    return [_check("alerts bot", st.get("ok", True), important.status_text(settings, conn).capitalize() + ".")]


def notices(conn) -> list[dict]:
    got = db.get_meta(conn, "notices", {}) or {}
    return [_check("notices", False, n["text"]) for n in got.values()]


def check_all(settings, conn, home: Path | None = None, now: int | None = None, run=_run, environ=None,
              smtp=smtplib.SMTP) -> list[dict]:
    now = int(now or time.time())
    home = Path(home or paths.home())
    out = (jobs(home.parent / "cron" / "jobs.json", now, run, settings.tz) + collect_parts(conn, now) + ai(conn, now)
           + eyes(settings, conn, now)
           + youtube(settings, conn, now) + meta(settings, conn, now)
           + sign_ins(settings, conn, home, now, environ, smtp) + machine(home) + scouts(conn)
           + repo_watch(settings, conn, home, now)
           + hermes_version(conn, run) + linkedin_version(settings, now) + alerts_bot(settings, conn, environ)
           + notices(conn))
    db.set_meta(conn, "health_last", {"at": now, "checks": out})
    db.set_meta(conn, "notices", {})                     # shown once
    conn.commit()
    return out


def card(settings, checks: list[dict], now: int) -> str:
    """The daily card: only the problems, one line each; "" when all is well."""
    bad = [c["line"] for c in checks if not c["ok"]]
    if not bad:
        return ""
    today = dt.datetime.fromtimestamp(now, settings.tz).date()
    return "\n".join([f"Vidur · health · {today:%a} {today.day} {today:%b}", ""] + [f"• {x}" for x in bad])


def run_daily(settings, conn, home=None, now: int | None = None, **kw) -> str:
    now = int(now or time.time())
    return card(settings, check_all(settings, conn, home, now, **kw), now)


def review_lines(conn, now: int) -> list[str]:
    """For the Sunday review: every line of the last daily run (problems first), and how old it is."""
    last = db.get_meta(conn, "health_last") or {}
    if not last.get("checks"):
        return ["No health check has run yet (it runs every day at 6:30 AM)."]
    checks = sorted(last["checks"], key=lambda c: c["ok"])
    out = [("⚠ " if not c["ok"] else "• ") + c["line"] for c in checks]
    hours = (now - last["at"]) // 3600
    return out + ([f"(From the check {hours} hours ago.)"] if hours >= 24 else [])
