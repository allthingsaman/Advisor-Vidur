"""Hermes' timed job "vidur-important", every minute, script only (1.20.0): reads his taps and messages on his alerts
bot (vidur/important.py) and acts on them: ✅ Post it, ✂ Post without the opening, ✍ Write my own (his next message
there is the reply), ✖ Skip, for the Instagram replies that need his OK. Only his own taps count.

It prints nothing, so it never sends a message through Vidur's bot. With no alerts bot set up it does nothing.
"""
import os
import sys

sys.path.insert(0, os.path.expanduser("~/.hermes/plugins/vidur"))
from vidur import db, important, paths, settings as settings_mod  # noqa: E402

conn = None
try:
    home = paths.home()
    settings = settings_mod.load(home / paths.SETTINGS_FILE)
    if important.token(settings):
        conn = db.connect(home / paths.DB_FILE)
        important.poll(settings, conn, home)
except Exception:          # noqa: BLE001 - silent: it runs again in a minute, and the health card watches the bot
    pass
finally:
    if conn is not None:
        conn.close()
