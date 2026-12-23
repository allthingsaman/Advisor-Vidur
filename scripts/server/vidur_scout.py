"""Hermes' timed job every 15 minutes, 6 AM to 11 PM, script only: the scout. Sends the first watch that is due
(Clip Scout, the repo watch, tech news, jobs, his own keyword watches), once a day at its time. Prints nothing when nothing is due or
nothing is new, and an empty output sends no message.

The Clip Scout list has a button per video (the same as /clip N), so Vidur sends it himself and prints nothing; if that
send fails, it prints the list and Hermes sends it the old way. The other lists have no buttons and go as before.
The repo watch (1.23.0) sends a card per find, each with its own buttons.
After the jobs list come the day's follow-up cards on his applications (1.7.0, vidur/scout/followup.py).
"""
import os
import sys
import time

sys.path.insert(0, os.path.expanduser("~/.hermes/plugins/vidur"))
from vidur import buttons, db, important, keys, paths, settings as settings_mod  # noqa: E402
from vidur.scout import repo_watch, watches  # noqa: E402

home = paths.home()
settings = settings_mod.load(home / paths.SETTINGS_FILE)
conn = db.connect(home / paths.DB_FILE)
which = {}
try:
    text = watches.timed(settings, conn, keys.KeyPool.from_env(settings, conn), home, int(time.time()), which=which)
except Exception as e:  # one short line in the chat, not a long error; the watch isn't tried again today
    important.say(settings, keys.scrub(f"Vidur · scout: one of today's lists could not be made "
                                       f"({type(e).__name__}: {e})")[:300], conn)
    text = ""
if text:
    make = {"clips": buttons.clips_card, "jobs": buttons.jobs_card}.get(which.get("watch"))
    todo = (repo_watch.cards(conn, int(time.time())) if which.get("watch") == "repos" else
            [make(conn, text) if make else buttons.Card(text)])
    for card in todo:
        out = buttons.deliver(settings, card)
        if out:
            print(out)
if which.get("watch") == "jobs":     # 1.7.0: follow-ups on his applications, once a day after the jobs list
    from vidur.scout import followup  # noqa: E402
    try:
        for card in followup.run(settings, conn, home, int(time.time())):
            out = buttons.deliver(settings, card)
            if out:
                print(out)
    except Exception as e:
        important.say(settings, keys.scrub(f"Vidur · job follow-ups could not be made ({type(e).__name__}: {e})")[:300],
                      conn)
