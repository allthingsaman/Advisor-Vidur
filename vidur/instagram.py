"""Instagram: his accounts' followers, reach and views, and each recent post's numbers, through Meta's
"Instagram API with Instagram Login". Vidur reads through it. The one thing he sends is the auto-DM on the one post
Aman names, with Aman's exact text, while Aman has it switched on (vidur/autodm.py, his yes of 4 Dec 2026).

What he does once (docs/setup.md): make each account a Professional account (Creator), make a Meta app with the
Instagram product, add each account as an Instagram tester and accept the invite in the Instagram app, put the app's
Instagram app ID and secret in the key file (INSTAGRAM_APP_ID, INSTAGRAM_APP_SECRET), then sign in once per account:
`scripts/connect-instagram.sh gaming` runs the sign-in on the server, so the pass never leaves it.

The sign-in: Vidur prints Instagram's page address; he opens it, picks the account and allows; the browser then goes
to https://localhost/vidur/ (which doesn't load, that is expected); he copies that address back into the terminal.
The pass lasts 60 days and Vidur renews it himself well before then.

Read once a day by the hourly collect: the profile (followers), the account's views, reach, accounts engaged and
interactions for each day not read yet (up to 28 days back), and the numbers of each post of the last 30 days.
"""
from __future__ import annotations

import datetime as dt
import os
import secrets
import time
import urllib.parse
from pathlib import Path

from . import connections, db, keys, net
from .words import cut, plain

AUTH = "https://www.instagram.com/oauth/authorize"
TOKEN = "https://api.instagram.com/oauth/access_token"
GRAPH = "https://graph.instagram.com"
# Reading, plus the comments and messages the auto-DM needs (vidur/autodm.py). An account signed in before 4 Dec 2026
# has only the first two: it signs in again once with scripts/connect-instagram.sh to get the other two.
SCOPES = ("instagram_business_basic,instagram_business_manage_insights,instagram_business_manage_comments,"
          "instagram_business_manage_messages")
REDIRECT = "https://localhost/vidur/"
APP_ID, APP_SECRET = "INSTAGRAM_APP_ID", "INSTAGRAM_APP_SECRET"
DAY = 86400
EVERY_HOURS = 20               # an account is read at most this often
RENEW_DAYS = 20                # the 60-day pass is renewed once it is this old
BACK_DAYS = 28                 # the first read goes this far back
MEDIA_DAYS = 30                # posts this young get their numbers read
ACCOUNT_METRICS = ("views", "reach", "accounts_engaged", "total_interactions")
MEDIA_METRICS = ("views", "reach", "likes", "comments", "shares", "saved", "total_interactions")


class InstagramError(Exception):
    """A step that could not be done. The text is safe to show."""


def _key(slug: str) -> str:
    return f"instagram:{slug}"


def version(settings) -> str:
    return settings.get("instagram.api_version") or "v25.0"


def app(settings, environ: dict | None = None) -> tuple[str, str]:
    """The Instagram app ID and secret of his own Meta app, from the key file or the environment."""
    real = environ is None
    environ = dict(os.environ) if real else dict(environ)
    env: dict[str, str] = {}
    for f in (environ.get("VIDUR_KEYS_FILE", ""), settings.get("keys.file", ""), "~/.hermes/.env" if real else ""):
        if f:
            env = {**keys.read_env_file(f), **env}
    env.update(environ)
    cid, secret = env.get(APP_ID, "").strip(), env.get(APP_SECRET, "").strip()
    if not cid or not secret:
        raise InstagramError(f"The key file needs two lines first: {APP_ID} and {APP_SECRET} (docs/setup.md, the "
                             "Instagram section).")
    keys.hide(secret)
    return cid, secret


def accounts(conn) -> dict:
    """slug -> {"user_id", "username", "since", "renewed_at", "read_at"} for each connected account."""
    return db.get_meta(conn, "instagram_accounts", {}) or {}


def _save_account(conn, slug: str, info: dict | None) -> None:
    got = accounts(conn)
    if info is None:
        got.pop(slug, None)
    else:
        got[slug] = info
    db.set_meta(conn, "instagram_accounts", got)
    conn.commit()


def _get(path: str, token: str, settings, **params) -> dict:
    q = urllib.parse.urlencode({**params, "access_token": token})
    r = net.get(f"{GRAPH}/{version(settings)}/{path}?{q}")
    body = {}
    try:
        body = r.json()
    except net.NetError:
        pass
    if r.status != 200:
        err = (body.get("error") or {}) if isinstance(body, dict) else {}
        raise InstagramError(keys.scrub(f"Instagram said HTTP {r.status}: {err.get('message') or 'no reason given'}"))
    return body


# --- signing in ----------------------------------------------------------------------------------------------

def auth_url(app_id: str, state: str) -> str:
    return AUTH + "?" + urllib.parse.urlencode({"client_id": app_id, "redirect_uri": REDIRECT, "response_type": "code",
                                                "scope": SCOPES, "state": state, "enable_fb_login": "0",
                                                "force_reauth": "true"})


def code_from(pasted: str, state: str) -> str:
    """The one-time code in the address the browser ended on. Its "state" must be the one Vidur sent."""
    q = urllib.parse.parse_qs(urllib.parse.urlparse(pasted.strip()).query)
    if q.get("error"):
        raise InstagramError(f"Instagram said no: {q.get('error_description', q['error'])[0]}")
    if q.get("state", [""])[0] != state:
        raise InstagramError("That address isn't from this sign-in (its check value doesn't match). Try again.")
    code = q.get("code", [""])[0].split("#")[0]
    if not code:
        raise InstagramError("No code in that address. Copy the whole address from the browser's bar.")
    return code


def connect(settings, conn, home: Path | None, slug: str, ask=input, say=print, now: int | None = None,
            environ: dict | None = None) -> dict:
    """Sign in one Instagram account for one of his channels (its slug). Returns the saved account info."""
    if slug not in {c["slug"] for c in settings.channels("own")}:
        raise InstagramError(f"'{slug}' is not one of your channels: "
                             + ", ".join(c["slug"] for c in settings.channels("own")))
    app_id, secret = app(settings, environ)
    state = secrets.token_urlsafe(16)
    say("1. Open this address in your browser (on any computer), log in to the Instagram account for this channel, "
        "and press Allow:")
    say("   " + auth_url(app_id, state))
    say(f"2. The browser then goes to {REDIRECT} and shows an error page. That is expected.")
    pasted = ask("3. Copy the whole address from the browser's bar and paste it here: ")
    code = code_from(pasted, state)
    r = net.request("POST", TOKEN, {"Content-Type": "application/x-www-form-urlencoded"}, urllib.parse.urlencode(
        {"client_id": app_id, "client_secret": secret, "grant_type": "authorization_code", "redirect_uri": REDIRECT,
         "code": code}).encode())
    short = r.json() if r.status == 200 else {}
    if not short.get("access_token"):
        raise InstagramError(f"Instagram didn't give a pass (HTTP {r.status}). The code works once and only for a few "
                             "minutes: start again.")
    keys.hide(short["access_token"])
    long_ = _exchange(short["access_token"], secret)
    me = _get("me", long_, settings, fields="user_id,username,account_type,followers_count,media_count")
    now = int(now or time.time())
    connections.store(home).put(_key(slug), f"Instagram, {me.get('username', slug)}", long_)
    info = {"user_id": str(me.get("user_id") or me.get("id")), "username": me.get("username"), "since": now,
            "renewed_at": now, "read_at": None, "account_type": me.get("account_type")}
    _save_account(conn, slug, info)
    return info


def _exchange(short: str, secret: str) -> str:
    """The one-hour pass -> the 60-day pass."""
    r = net.get(f"{GRAPH}/access_token?" + urllib.parse.urlencode(
        {"grant_type": "ig_exchange_token", "client_secret": secret, "access_token": short}))
    got = r.json() if r.status == 200 else {}
    if not got.get("access_token"):
        raise InstagramError(f"Instagram didn't give the 60-day pass (HTTP {r.status}).")
    keys.hide(got["access_token"])
    return got["access_token"]


def renew(settings, conn, home: Path | None, slug: str, now: int) -> bool:
    """Renew the 60-day pass when it is RENEW_DAYS old (Instagram allows it once a pass is a day old)."""
    info = accounts(conn).get(slug)
    token = connections.store(home).get(_key(slug))
    if not info or not token or now - (info.get("renewed_at") or 0) < RENEW_DAYS * DAY:
        return False
    r = net.get(f"{GRAPH}/refresh_access_token?" + urllib.parse.urlencode(
        {"grant_type": "ig_refresh_token", "access_token": token}))
    got = r.json() if r.status == 200 else {}
    if not got.get("access_token"):
        raise InstagramError(f"renewing the pass failed (HTTP {r.status}); sign in again if it keeps failing")
    keys.hide(got["access_token"])
    connections.store(home).put(_key(slug), f"Instagram, {info.get('username') or slug}", got["access_token"])
    _save_account(conn, slug, {**info, "renewed_at": now})
    return True


def remove(settings, conn, home: Path | None, slug: str) -> str | None:
    info = accounts(conn).get(slug)
    if info is None:
        return None
    connections.store(home).remove(_key(slug))
    _save_account(conn, slug, None)
    return info.get("username") or slug


# --- reading -------------------------------------------------------------------------------------------------

def _values(got: dict) -> dict[str, float]:
    out = {}
    for m in got.get("data") or []:
        v = (m.get("total_value") or {}).get("value")
        if v is None and m.get("values"):
            v = m["values"][-1].get("value")
        if isinstance(v, (int, float)):
            out[m.get("name")] = v
    return out


def _insights(path: str, token: str, settings, metrics: tuple, **params) -> dict[str, float]:
    """All the metrics in one call; when Instagram refuses the set (one metric it doesn't know), one by one."""
    try:
        return _values(_get(path, token, settings, metric=",".join(metrics), **params))
    except InstagramError:
        out = {}
        for m in metrics:
            try:
                out.update(_values(_get(path, token, settings, metric=m, **params)))
            except InstagramError:
                continue
        return out


def read_account(settings, conn, slug: str, info: dict, token: str, now: int) -> dict:
    tz = settings.tz
    today = dt.datetime.fromtimestamp(now, tz).date()
    uid = info["user_id"]
    me = _get("me", token, settings, fields="followers_count,media_count,username")
    conn.execute("INSERT INTO ig_daily (account, day, followers) VALUES (?, ?, ?) ON CONFLICT (account, day) DO "
                 "UPDATE SET followers = excluded.followers", (slug, today.isoformat(), me.get("followers_count")))
    days = 0
    have = {r[0] for r in conn.execute("SELECT day FROM ig_daily WHERE account = ? AND views IS NOT NULL", (slug,))}
    for k in range(BACK_DAYS, 0, -1):
        d = today - dt.timedelta(days=k)
        if d.isoformat() in have and k > 2:              # the last two days are read again: Instagram fills them late
            continue
        a = int(dt.datetime.combine(d, dt.time(0), tz).timestamp())
        v = _insights(f"{uid}/insights", token, settings, ACCOUNT_METRICS, period="day", metric_type="total_value",
                      since=a, until=a + DAY)
        conn.execute("INSERT INTO ig_daily (account, day, views, reach, engaged, interactions) VALUES (?, ?, ?, ?, ?, ?) "
                     "ON CONFLICT (account, day) DO UPDATE SET views = excluded.views, reach = excluded.reach, "
                     "engaged = excluded.engaged, interactions = excluded.interactions",
                     (slug, d.isoformat(), v.get("views"), v.get("reach"), v.get("accounts_engaged"),
                      v.get("total_interactions")))
        days += 1
    media = _get(f"{uid}/media", token, settings, limit=50,
                 fields="id,caption,media_type,media_product_type,permalink,timestamp,like_count,comments_count")
    posts = 0
    for m in media.get("data") or []:
        try:
            at = int(dt.datetime.strptime(m["timestamp"], "%Y-%m-%dT%H:%M:%S%z").timestamp())
        except (KeyError, ValueError):
            continue
        if at < now - MEDIA_DAYS * DAY:
            continue
        kind = "reel" if m.get("media_product_type") == "REELS" else (m.get("media_type") or "post").lower()
        metrics = MEDIA_METRICS + (("ig_reels_avg_watch_time",) if kind == "reel" else ())
        v = _insights(f"{m['id']}/insights", token, settings, metrics)
        conn.execute(
            "INSERT OR REPLACE INTO ig_media (id, account, kind, caption, permalink, posted_at, views, reach, likes, "
            "comments, shares, saved, avg_watch_s, read_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (m["id"], slug, kind, cut(m.get("caption") or "", 200), m.get("permalink"), at, v.get("views"),
             v.get("reach"), v.get("likes", m.get("like_count")), v.get("comments", m.get("comments_count")),
             v.get("shares"), v.get("saved"),
             (v["ig_reels_avg_watch_time"] / 1000) if v.get("ig_reels_avg_watch_time") else None, now))
        posts += 1
    return {"days": days, "posts": posts}


def collect(settings, conn, home, now: int) -> dict:
    got = accounts(conn)
    if not got:
        return {"note": "no Instagram account connected"}
    read = posts = 0
    problems = []
    store = connections.store(home)
    for slug, info in got.items():
        if info.get("read_at") and now - info["read_at"] < EVERY_HOURS * 3600:
            continue
        try:
            renew(settings, conn, home, slug, now)
            token = store.get(_key(slug))
            if not token:
                problems.append(f"{slug}: no pass kept here; sign in again")
                continue
            keys.hide(token)
            r = read_account(settings, conn, slug, info, token, now)
            _save_account(conn, slug, {**accounts(conn).get(slug, info), "read_at": now})
            read += 1
            posts += r["posts"]
        except (InstagramError, net.NetError) as e:
            problems.append(f"{slug}: {e}")
    return {"accounts": read, "posts": posts, "problems": problems}


# --- what the scoreboard and the review show ----------------------------------------------------------------

def week(settings, conn, slug: str, now: int, days: int = 7) -> dict | None:
    """The last `days` full days of one account: views, reach, followers and their change, posts, the best post."""
    today = dt.datetime.fromtimestamp(now, settings.tz).date()
    a, b = (today - dt.timedelta(days=days)).isoformat(), (today - dt.timedelta(days=1)).isoformat()
    row = conn.execute("SELECT SUM(views), SUM(reach), COUNT(views) FROM ig_daily WHERE account = ? AND day >= ? AND "
                       "day <= ?", (slug, a, b)).fetchone()
    before = conn.execute("SELECT SUM(views) FROM ig_daily WHERE account = ? AND day >= ? AND day < ?",
                          (slug, (today - dt.timedelta(days=2 * days)).isoformat(), a)).fetchone()[0]
    fol = conn.execute("SELECT day, followers FROM ig_daily WHERE account = ? AND followers IS NOT NULL ORDER BY day",
                       (slug,)).fetchall()
    if not row[2] and not fol:
        return None
    start = int(dt.datetime.combine(today - dt.timedelta(days=days), dt.time(0), settings.tz).timestamp())
    end = int(dt.datetime.combine(today, dt.time(0), settings.tz).timestamp())
    posts = conn.execute("SELECT kind, caption, permalink, views, reach FROM ig_media WHERE account = ? AND "
                         "posted_at >= ? AND posted_at < ? ORDER BY COALESCE(views, reach, 0) DESC",
                         (slug, start, end)).fetchall()
    then = next((r["followers"] for r in fol if r["day"] <= a), None)
    return {"views": int(row[0] or 0) if row[2] else None, "reach": int(row[1] or 0) if row[2] else None,
            "views_before": before, "followers": fol[-1]["followers"] if fol else None,
            "followers_change": fol[-1]["followers"] - then if fol and then is not None else None,
            "posts": [dict(p) for p in posts]}


def board_lines(settings, conn, now: int) -> list[str]:
    got = accounts(conn)
    names = {c["slug"]: c["name"] for c in settings.channels("own")}
    if not got:
        return ["INSTAGRAM", "Not connected yet (the read-only sign-in is still to do: "
                             "scripts/connect-instagram.sh <channel>)."]
    lines = ["INSTAGRAM (last 7 days)"]
    for slug, info in got.items():
        w = week(settings, conn, slug, now)
        who = f"{names.get(slug, slug)} (@{info.get('username') or '?'})"
        if w is None:
            lines.append(f"- {who}: not read yet.")
            continue
        parts = []
        if w["views"] is not None:
            ch = ""
            if w["views_before"]:
                pct = round(100 * (w["views"] / w["views_before"] - 1))
                ch = f" ({'+' if pct >= 0 else ''}{pct}%)"
            parts.append(f"{plain(w['views'])} views{ch}, reach {plain(w['reach'])}")
        if w["followers"] is not None:
            c = w["followers_change"]
            parts.append(f"followers {plain(w['followers'])}" + ("" if c is None else f" ({'+' if c >= 0 else ''}{c})"))
        parts.append(f"{len(w['posts'])} post{'' if len(w['posts']) == 1 else 's'}")
        lines.append(f"- {who}: " + "; ".join(parts) + ".")
        if w["posts"] and (w["posts"][0]["views"] or w["posts"][0]["reach"]):
            p = w["posts"][0]
            lines.append(f"  Best: \"{cut(p['caption'] or p['kind'], 50)}\" · "
                         f"{plain(p['views'] or p['reach'])} views · {p['permalink']}")
    return lines


def status_lines(settings, conn) -> list[str]:
    got = accounts(conn)
    out = []
    for c in settings.channels("own"):
        info = got.get(c["slug"])
        if info:
            since = dt.datetime.fromtimestamp(info["since"], settings.tz).strftime("%d %b %Y")
            read = (dt.datetime.fromtimestamp(info["read_at"], settings.tz).strftime("%d %b %H:%M")
                    if info.get("read_at") else "not read yet")
            out.append(f"  ✓ {c['name']}: @{info.get('username')} since {since}; last read {read}")
        else:
            out.append(f"  · {c['name']}: not connected")
    return out
