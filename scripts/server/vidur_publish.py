"""Hermes' timed job "vidur-publish", every 5 minutes, script only: posts the drafts the owner timed with "/post N 5pm".

It prints only when something was posted or failed, so on most runs nothing is sent to him. The draft's text is
checked against what he saw when he gave the time, so a changed draft never goes out.
"""
import os
import sys

sys.path.insert(0, os.path.expanduser("~/.hermes/plugins/vidur"))
from vidur import db, important, keys, paths, settings as settings_mod  # noqa: E402
from vidur.publish import drafts  # noqa: E402

try:
    home = paths.home()
    settings = settings_mod.load(home / paths.SETTINGS_FILE)
    conn = db.connect(home / paths.DB_FILE)
    lines = drafts.publish_due(settings, conn, home)
    if lines:
        print("Vidur, timed posts:\n" + "\n".join(lines))
except Exception as e:                                   # he hears that it failed, and what to do
    important.say(None, f"Vidur: a timed post could not go out ({keys.scrub(e)}). See /drafts, then post it now "
                        "with /post N.")
