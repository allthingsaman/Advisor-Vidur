"""Hermes' timed job "vidur-autodm", every 5 minutes, script only: the Instagram auto-DMs the owner started (a reel's link
in the chat, /autodm <link>, or /autodm NAME on for one in vidur.yaml), then (1.19.0) the replies to the comments on
his whole Instagram accounts, with what the auto-DMs leave (vidur/publish/igreplies.py).

Each new comment on an auto-DM's reel is hidden, gets the DM, a thank-you or a short AI reply (vidur/autodm.py). Each
auto-DM stops by itself after 24 hours with no new comment (1.16.2). The replies never touch an auto-DM's reel, on or
off (17 Dec 2026).

It prints nothing on a normal run, so he gets no message every 5 minutes. Vidur sends himself (with buttons; printed
for Hermes to send only if that fails): "Started 'NAME' with the default texts" when he didn't choose in 5 minutes.
His alerts bot gets (17 Dec 2026), Vidur's bot only when it can't: 3 hours before a quiet day would stop one, the
warning with ⏩ Keep on 1 more day and Let it go off, once per end time; and one line when it stopped, with ▶ Turn on
again. One line when one had to stop (a missing permission, a bad setting), the same stop of the same
auto-DM at most once a day. Instagram's limit pauses every auto-DM (no calls until the pause ends, then it carries on
by itself with a halved hourly budget); it is told only when the pause is an hour or longer, at most once a day.
"""
import datetime as dt
import os
import sys
import time

sys.path.insert(0, os.path.expanduser("~/.hermes/plugins/vidur"))
from vidur import autodm, buttons, db, important, keys, paths, settings as settings_mod  # noqa: E402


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
            important.say(None, f"Vidur · Instagram auto-DM '{name}' paused: {text}.\n"
                                f"Nothing to do: see /autodm {name}, or ask me how it is going.", conn)
        else:
            important.say(None, f"Vidur · Instagram auto-DM '{name}' stopped: {text}\n"
                                f"See /autodm {name}, or stop it with /autodm {name} off.", conn)
    conn.commit()


conn = home = got = None
try:
    home = paths.home()
    settings = settings_mod.load(home / paths.SETTINGS_FILE)
    conn = db.connect(home / paths.DB_FILE)
    got = autodm.run(settings, conn, home, pool=keys.KeyPool.from_env(settings, conn))
    for name, r in got["jobs"].items():
        if r["stopped"]:
            st = r["stopped"]
            tell_once(conn, name, st["kind"], st["text"], long_pause=int(st.get("until") or 0) - time.time() >= 3600)
        elif r["sent"] or r["failed"] or r.get("hidden") or r.get("replied"):
            autodm.note_stop(conn, name, None, None, int(time.time()))
    for card in autodm.notices(settings, conn, got):     # the default texts started, the warning, an end
        if card.alert and important.send(settings, card.text, card.keys, conn):
            continue                                     # the warning and the end: his alerts bot (17 Dec 2026)
        out = buttons.deliver(settings, card)
        if out:
            print(out)
except Exception as e:                                   # he hears that it failed, at most once a day
    if conn is not None:
        try:
            told = db.get_meta(conn, "autodm_told") or {}
            if told.get("run:error") != dt.date.today().isoformat():
                told["run:error"] = dt.date.today().isoformat()
                db.set_meta(conn, "autodm_told", told)
                conn.commit()
                important.say(None, f"Vidur · Instagram auto-DM: the run failed ({keys.scrub(e)})"[:300]
                              + ". See /autodm, or stop them all with /autodm all off.", conn)
        except Exception:
            important.say(None, f"Vidur · Instagram auto-DM: the run failed ({keys.scrub(e)}). See /autodm.")
    else:                                                # no database: a stamp file keeps it to once a day
        stamp = (home or paths.home()) / "autodm.told"
        if not stamp.exists() or stamp.read_text().strip() != dt.date.today().isoformat():
            stamp.write_text(dt.date.today().isoformat())
            important.say(None, f"Vidur · Instagram auto-DM: the run could not start ({keys.scrub(e)}). See /autodm.")

# Second, the replies to comments on his whole Instagram accounts (1.19.0), only after the auto-DMs ran and only with
# what they left (vidur/publish/igreplies.py: nothing while an auto-DM is busy or Instagram's limit has paused them).
# A failure here never touches the auto-DMs, which are done by now.
if got is not None:
    try:
        from vidur.publish import igreplies  # noqa: E402
        text = igreplies.safe_run(settings, conn, keys.KeyPool.from_env(settings, conn), home, int(time.time()),
                                  autodm_got=got)
        important.say(settings, text, conn)              # a first start, a stop, a failure: all for the alerts bot
    except Exception as e:                               # safe_run catches its own; this is only a broken import
        important.say(None, f"Vidur · Instagram replies couldn't start ({keys.scrub(e)})"[:300])
