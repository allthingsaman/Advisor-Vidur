"""Hermes' timed job at 6:30 AM every day, script only: the health card. Prints only the problems (failed or late
timed jobs, AI and YouTube limits, Meta's refusals, sign-ins running out, disk and memory, a scout finding nothing, a
newer Hermes, the LinkedIn API version), one line each; prints nothing when all is well, and an empty output sends no
message. The full picture goes into the Sunday review.
"""
import os
import sys
import time

sys.path.insert(0, os.path.expanduser("~/.hermes/plugins/vidur"))
from vidur import db, health, important, keys, paths, settings as settings_mod  # noqa: E402

try:
    home = paths.home()
    settings = settings_mod.load(home / paths.SETTINGS_FILE)
    conn = db.connect(home / paths.DB_FILE)
    text = health.run_daily(settings, conn, home, int(time.time()))
except Exception as e:  # the check itself broke: that is worth one line too
    text = keys.scrub(f"Vidur · health: the daily check could not run ({type(e).__name__}: {e})")[:300]
important.say(None, text)          # the card comes only when something is wrong: the alerts bot
