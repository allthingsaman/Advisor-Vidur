"""Hermes' hourly timed job, script only: read every source into Vidur's database, then label new titles and sort
new comments (the free AI, only when there are new ones; a viewers' request asked twice becomes an idea), then post his
new uploads on his Telegram channel (publish.channel_from, 1.4.0), then the Studio nudges for a new long video (Test &
Compare, auto-dubbing, and the reminder 14 days later to read the winner; 1.7.0) in his own chat.

Silent on purpose: a timed job's printed output is sent to the owner, and an hourly message would be noise. Only a
new upload that could not go to the channel, and a Studio nudge, are printed. A part that fails is logged, and the
morning brief says so.
"""
import io
import os
import sys

sys.path.insert(0, os.path.expanduser("~/.hermes/plugins/vidur"))
from vidur import cli  # noqa: E402

cli.main(["collect"], io.StringIO())
cli.main(["label"], io.StringIO())
cli.main(["comments", "--sort"], io.StringIO())

from vidur import db, important, keys, paths, settings as settings_mod  # noqa: E402
from vidur.publish import nudges, uploads  # noqa: E402

home = paths.home()
conn = db.connect(home / paths.DB_FILE)
settings = settings_mod.load(home / paths.SETTINGS_FILE)
try:
    for line in uploads.run(settings, conn):
        print(line)
except Exception as e:                       # the collect is done; only the channel post failed
    important.say(settings, f"Vidur · your new uploads could not be checked for your Telegram channel: {keys.scrub(e)}",
                  conn)
try:
    said = nudges.run(settings, conn)
    if said:                                 # nothing printed: no message
        print("\n\n".join(said))
except Exception as e:
    important.say(settings, f"Vidur · the Studio nudges for your new uploads could not be made: {keys.scrub(e)}", conn)
conn.close()
