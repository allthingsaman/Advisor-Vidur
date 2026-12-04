"""Hermes' timed job "vidur-autodm", every 5 minutes, script only: the Instagram auto-DM on the one post Aman named.

Everyone new who commented on the post gets his exact DM text (vidur/autodm.py). Off unless he switched it on with
/autodm on, and never longer than 7 days after that.

It prints nothing on a normal run, so he gets no message every 5 minutes. It prints one line only when the run had to
stop (a missing permission, a bad setting, Instagram's limit), and the same stop at most once a day.
"""
import datetime as dt
import os
import sys
import time

sys.path.insert(0, os.path.expanduser("~/.hermes/plugins/vidur"))
from vidur import autodm, db, keys, paths, settings as settings_mod  # noqa: E402


def tell_once(conn, kind: str, text: str) -> None:
    """Print the stop, unless the same kind of stop was already told today. The rate limit is never told."""
    today = dt.date.today().isoformat()
    db.set_meta(conn, "autodm_last_stop", {"kind": kind, "text": text, "at": int(time.time())})
    told = db.get_meta(conn, "autodm_told") or {}
    if kind != "rate" and told.get(kind) != today:
        told[kind] = today
        db.set_meta(conn, "autodm_told", told)
        print(f"Vidur · Instagram auto-DM stopped: {text}\nSee /autodm, or stop it with /autodm off.")
    conn.commit()


conn = home = None
try:
    home = paths.home()
    settings = settings_mod.load(home / paths.SETTINGS_FILE)
    conn = db.connect(home / paths.DB_FILE)
    got = autodm.run(settings, conn, home)
    if got["stopped"]:
        tell_once(conn, got["stopped"]["kind"], got["stopped"]["text"])
    elif got["sent"] or got["failed"]:
        db.set_meta(conn, "autodm_last_stop", None)
        conn.commit()
except Exception as e:                                   # he hears that it failed, at most once a day
    if conn is not None:
        try:
            tell_once(conn, "error", f"the run failed ({keys.scrub(e)})"[:300])
        except Exception:
            print(f"Vidur · Instagram auto-DM: the run failed ({keys.scrub(e)}). See /autodm.")
    else:                                                # no database: a stamp file keeps it to once a day
        stamp = (home or paths.home()) / "autodm.told"
        if not stamp.exists() or stamp.read_text().strip() != dt.date.today().isoformat():
            stamp.write_text(dt.date.today().isoformat())
            print(f"Vidur · Instagram auto-DM: the run could not start ({keys.scrub(e)}). See /autodm.")
