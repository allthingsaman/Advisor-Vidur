"""Hermes' timed job "vidur-autodm", every 5 minutes, script only: the Instagram auto-DMs Aman set up and switched on.

Everyone new who commented on an auto-DM's post gets his exact DM text (vidur/autodm.py). Each auto-DM is off unless
he switched it on with /autodm NAME on, and stops by itself after its days (never longer than 7 days).

It prints nothing on a normal run, so he gets no message every 5 minutes. It prints one line only when an auto-DM had
to stop (a missing permission, a bad setting), and the same stop of the same auto-DM at most once a day. Instagram's
limit pauses every auto-DM (vidur/autodm.py: no calls until the pause ends, then it carries on by itself); it is told
only when the pause is an hour or longer, at most once a day.
"""
import datetime as dt
import os
import sys
import time

sys.path.insert(0, os.path.expanduser("~/.hermes/plugins/vidur"))
from vidur import autodm, db, keys, paths, settings as settings_mod  # noqa: E402


def tell_once(conn, name: str, kind: str, text: str, long_pause: bool = False) -> None:
    """Print the stop, unless the same auto-DM already told the same kind of stop today. Instagram's limit is told only
    when it paused the auto-DMs for an hour or more."""
    today = dt.date.today().isoformat()
    autodm.note_stop(conn, name, kind, text, int(time.time()))
    told = db.get_meta(conn, "autodm_told") or {}
    key = f"{name}:{kind}"
    if (kind != "rate" or long_pause) and told.get(key) != today:
        told[key] = today
        db.set_meta(conn, "autodm_told", told)
        if kind == "rate":
            print(f"Vidur · Instagram auto-DM '{name}' paused: {text}.\n"
                  f"Nothing to do: see /autodm {name}, or ask me how it is going.")
        else:
            print(f"Vidur · Instagram auto-DM '{name}' stopped: {text}\n"
                  f"See /autodm {name}, or stop it with /autodm {name} off.")
    conn.commit()


conn = home = None
try:
    home = paths.home()
    settings = settings_mod.load(home / paths.SETTINGS_FILE)
    conn = db.connect(home / paths.DB_FILE)
    got = autodm.run(settings, conn, home)
    for name, r in got["jobs"].items():
        if r["stopped"]:
            st = r["stopped"]
            tell_once(conn, name, st["kind"], st["text"], long_pause=int(st.get("until") or 0) - time.time() >= 3600)
        elif r["sent"] or r["failed"]:
            autodm.note_stop(conn, name, None, None, int(time.time()))
except Exception as e:                                   # he hears that it failed, at most once a day
    if conn is not None:
        try:
            told = db.get_meta(conn, "autodm_told") or {}
            if told.get("run:error") != dt.date.today().isoformat():
                told["run:error"] = dt.date.today().isoformat()
                db.set_meta(conn, "autodm_told", told)
                conn.commit()
                print(f"Vidur · Instagram auto-DM: the run failed ({keys.scrub(e)})"[:300]
                      + ". See /autodm, or stop them all with /autodm all off.")
        except Exception:
            print(f"Vidur · Instagram auto-DM: the run failed ({keys.scrub(e)}). See /autodm.")
    else:                                                # no database: a stamp file keeps it to once a day
        stamp = (home or paths.home()) / "autodm.told"
        if not stamp.exists() or stamp.read_text().strip() != dt.date.today().isoformat():
            stamp.write_text(dt.date.today().isoformat())
            print(f"Vidur · Instagram auto-DM: the run could not start ({keys.scrub(e)}). See /autodm.")
