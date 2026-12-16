"""Hermes' timed job "vidur-night", at 1 AM and 8 AM India time, script only (1.18.0, his words, 12 Dec 2026: "I want
these kind of learning kind of thing you should do at night time, like around 12 to 4 AM, because at that time the
server will be idle, there is no workload").

At 1 AM: the night's learning (vidur/publish/night.py): Instagram's numbers read again, his picks studied, each page's
report of the day, what is kept from each pick, the lessons, today's experiments designed. Nothing is sent then.
At 8 AM: the night's report goes to his chat as a card (with a button to forget the night's lessons). It prints only
when that card could not be sent (Hermes then delivers the text), or when the night's learning did not run.
"""
import os
import sys
import time

sys.path.insert(0, os.path.expanduser("~/.hermes/plugins/vidur"))
from vidur import db, important, keys, paths, settings as settings_mod  # noqa: E402
from vidur.publish import night  # noqa: E402

conn = None
try:
    home = paths.home()
    settings = settings_mod.load(home / paths.SETTINGS_FILE)
    conn = db.connect(home / paths.DB_FILE)
    now = int(time.time())
    todo = night.due(settings, conn, now)
    if todo == "learn":
        try:
            night.learn(settings, conn, home, keys.KeyPool.from_env(settings, conn), now)
        except Exception as e:                           # kept for the morning: nothing is sent at night
            day = night._day(settings, now).isoformat()
            db.set_meta(conn, night.REPORT_META, {"day": day, "made_at": now, "sent_at": None, "lessons": False,
                                                  "text": f"🌙 Last night's learning stopped: {keys.scrub(e)}"[:600]})
            db.set_meta(conn, night.DONE_META, day)
            conn.commit()
    elif todo == "report":
        text = night.send_report(settings, conn, home, now)
        if text:
            print(text)
    elif todo == "missed":
        important.say(settings, "Vidur · last night's learning did not run (the night job was off or the server was "
                                "down). It runs again tonight at 1 AM.", conn)
except Exception as e:
    important.say(None, f"Vidur · the night job failed: {keys.scrub(e)}"[:400])
finally:
    if conn is not None:
        conn.close()
