"""Vidur by hand, on the laptop or the server:

    python -m vidur status              what is set up, what was collected, limits used today
    python -m vidur check               read the settings file and say what is wrong with it
    python -m vidur collect             read every source into the database
    python -m vidur collect --only news,trends
    python -m vidur brief               the facts for the morning brief

Nothing here ever prints a key: keys are shown by name only.
"""
from __future__ import annotations

import argparse
import datetime as dt
import sys
import time

from . import __version__, brief, collect, db, paths, settings as settings_mod
from .keys import KeyPool, scrub


def main(argv: list[str] | None = None, out=None) -> int:
    out = out or sys.stdout
    say = lambda line="": print(scrub(line), file=out)   # noqa: E731  (one place where everything is scrubbed)

    parser = argparse.ArgumentParser(prog="vidur", description="Vidur's core, by hand.")
    parser.add_argument("--home", help="the folder with vidur.yaml and vidur.db (default: found by itself)")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("status", help="what is set up, what was collected, limits used today")
    sub.add_parser("check", help="read the settings file and say what is wrong with it")
    p = sub.add_parser("collect", help="read every source into the database")
    p.add_argument("--only", help="only these parts, comma-separated: " + ", ".join(collect.PARTS))
    sub.add_parser("brief", help="the facts for the morning brief")
    args = parser.parse_args(argv)

    home = paths.home(args.home)
    try:
        settings = settings_mod.load(home / paths.SETTINGS_FILE)
    except settings_mod.SettingsError as e:
        say(f"Settings: {home / paths.SETTINGS_FILE}")
        for line in str(e).splitlines():
            say(f"  ✗ {line}")
        return 2
    if args.command == "check":
        own, watch = settings.channels("own"), settings.channels("watch")
        say(f"Settings are fine: {home / paths.SETTINGS_FILE}")
        say(f"  {len(own)} channel(s) of yours, {len(watch)} you follow, "
            f"{sum(len(c['news']) for c in own)} news searches, {len(settings.releases())} release date(s).")
        return 0

    conn = db.connect(home / paths.DB_FILE)
    try:
        pool = KeyPool.from_env(settings, conn)
        if args.command == "status":
            return _status(say, home, settings, conn, pool)
        if args.command == "collect":
            only = [x.strip() for x in args.only.split(",") if x.strip()] if args.only else None
            unknown = [x for x in only or [] if x not in collect.PARTS]
            if unknown:
                say(f"Not a part of the collect: {', '.join(unknown)}. Parts: {', '.join(collect.PARTS)}.")
                return 2
            results = collect.run(settings, conn, pool, only)
            for r in results:
                say(f"{'✓' if r['ok'] else '✗'} {r['part']}: {r['note']}")
            return 0 if all(r["ok"] for r in results) else 1
        if args.command == "brief":
            say(brief.text(brief.facts(settings, conn, pool)))
            return 0
    finally:
        conn.commit()
        conn.close()
    return 2


def _status(say, home, settings, conn, pool) -> int:
    now = time.time()
    say(f"Vidur core {__version__}")
    say(f"Data folder: {home}")
    own, watch = settings.channels("own"), settings.channels("watch")
    say(f"Settings: fine. {len(own)} channel(s) of yours, {len(watch)} you follow.")
    c = db.counts(conn)
    say(f"Database: {c['channels']} channels, {c['videos']} videos, {c['video_views']} view readings, "
        f"{c['items']} news and calendar items.")
    say("Keys (names only):")
    if not pool.keys:
        say("  none found. The collect still works from public feeds; the AI calls need keys.")
    for service, n in pool.services().items():
        say(f"  {service}: {n} key(s): {', '.join(pool.names(service))}")
    say("Used today:")
    for u in pool.usage_today():
        cap = u["units_cap"] if u["service"] == "youtube" else u["calls_cap"]
        used = f"{u['units']:,} points" if u["service"] == "youtube" else f"{u['calls']:,} calls, {u['tokens']:,} tokens"
        say(f"  {u['service']}: {used}" + (f" (daily cap {cap:,})" if cap else "")
            + (f"; {u['resting']} key(s) resting" if u["resting"] else ""))
    say("Last collect:")
    runs = db.last_runs(conn)
    if not runs:
        say("  never. Run: python -m vidur collect")
    for r in runs:
        when = dt.datetime.fromtimestamp(r["started_at"], settings.tz)
        say(f"  {'✓' if r['ok'] else '✗'} {r['part']}: {when:%d %b %H:%M}, {brief._ago(now - r['started_at'])} ago. "
            f"{r['note']}")
    return 0
