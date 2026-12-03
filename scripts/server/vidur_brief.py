"""Hermes' 7 AM timed job, script only: this week's ideas, then the morning brief. What it prints is the message.

Vidur's chat brain writes only the two lines of advice on top; everything else is laid out by code.
"""
import os
import sys

sys.path.insert(0, os.path.expanduser("~/.hermes/plugins/vidur"))
from vidur import db, ideas, keys, paths, report, settings as settings_mod  # noqa: E402

home = paths.home()
settings = settings_mod.load(home / paths.SETTINGS_FILE)
conn = db.connect(home / paths.DB_FILE)
pool = keys.KeyPool.from_env(settings, conn)
try:
    ideas.make(settings, conn, pool)
except Exception as e:                                   # the brief still goes out, with the ideas it has
    print(f"(Ideas could not be updated today: {keys.scrub(e)})\n")
print(report.morning(settings, conn, pool, home))
