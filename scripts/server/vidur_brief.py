"""Hermes' 7 AM timed job, script only: this week's ideas, the morning's hot alerts, then the morning brief.

Vidur sends it himself, with its buttons (Le liya / Chhodo on each hot idea, a button per top idea, Post / Skip on the
channel draft), and prints nothing. If that send fails, it prints the brief and Hermes sends it the old way.
Vidur's chat brain writes only the two lines of advice on top; everything else is laid out by code.
"""
import os
import sys

sys.path.insert(0, os.path.expanduser("~/.hermes/plugins/vidur"))
from vidur import alerts, buttons, db, ideas, keys, paths, report, settings as settings_mod  # noqa: E402

home = paths.home()
settings = settings_mod.load(home / paths.SETTINGS_FILE)
conn = db.connect(home / paths.DB_FILE)
pool = keys.KeyPool.from_env(settings, conn)
notes = []
try:
    ideas.make(settings, conn, pool)
except Exception as e:                                   # the brief still goes out, with the ideas it has
    notes.append(f"(Ideas could not be updated today: {keys.scrub(e)})")
hot, found = [], []
try:
    hot, found = alerts.run(settings, conn, pool, slot="subah")
except Exception as e:                                   # a failed alert check never stops the brief
    notes.append(f"(Hot alerts could not be checked: {keys.scrub(e)})")
got = {}
text = report.morning(settings, conn, pool, home, hot=hot, found=got)
card = buttons.brief_card(conn, "\n\n".join(notes + [text]), got, hot=[c.get("idea_id") for c in found])
out = buttons.deliver(settings, card)
if out:
    print(out)
