"""Hermes' timed job "vidur-publish", every 5 minutes, script only: posts the drafts the owner timed with "/post N 5pm",
the posts and memes at their times, and the Reels at their times (1.21.0).

It prints only when something was posted or failed, so on most runs nothing is sent to him. The draft's text is
checked against what he saw when he gave the time, so a changed draft never goes out.
"""
import os
import sys

sys.path.insert(0, os.path.expanduser("~/.hermes/plugins/vidur"))
from vidur import db, important, keys, paths, settings as settings_mod  # noqa: E402
from vidur.publish import drafts, reels  # noqa: E402

try:
    home = paths.home()
    settings = settings_mod.load(home / paths.SETTINGS_FILE)
    conn = db.connect(home / paths.DB_FILE)
    lines = []
    try:
        lines += drafts.publish_due(settings, conn, home)
    except Exception as e:                               # the Reels below still go (1.24.1)
        conn.rollback()
        lines.append(f"Posts at their time: this run failed ({keys.scrub(e)}). See /drafts, then post it now with "
                     "/post N.")
    try:                                                 # Reels at their time, unless he skipped (1.21.0)
        lines += reels.post_due(settings, conn, home)
    except Exception as e:                               # the posts above already went
        lines.append(f"Reels at their time: this run failed ({keys.scrub(e)}).")
    if lines:
        print("Vidur, timed posts:\n" + "\n".join(lines))
except Exception as e:                                   # he hears that it failed, and what to do
    important.say(None, f"Vidur: a timed post could not go out ({keys.scrub(e)}). See /drafts, then post it now "
                        "with /post N.")
