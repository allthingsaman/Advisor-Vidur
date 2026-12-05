"""The owner's marks on ideas: "taken" (the Accept button, /pack G12 or "G12 liya"), which also makes the script pack,
and "skipped" (the Reject button), which takes the idea out of the week's plan, the morning's top ideas and that week's
repeat alerts.

Every mark is kept with its time, so a later step can learn from what he picks and measure Vidur's hit rate.
"""
from __future__ import annotations

import time

from . import ideas

TAKEN = "taken"
SKIPPED = "skipped"


def take(conn, idea_id: str, via: str, now: int | None = None) -> dict:
    """Mark an idea as taken. Returns the idea (as ideas.get gives it) with "again": True when it was taken before.
    Raises ValueError for an unknown id."""
    now = int(now if now is not None else time.time())
    idea = ideas.get(conn, idea_id)
    if idea is None:
        raise ValueError(f"There is no idea called '{idea_id.strip()}'. List: /ideas")
    again = conn.execute("SELECT 1 FROM marks WHERE idea_id = ? AND mark = ?", (idea["id"], TAKEN)).fetchone() is not None
    conn.execute("INSERT INTO marks (idea_id, mark, via, at) VALUES (?, ?, ?, ?)", (idea["id"], TAKEN, via, now))
    conn.execute("UPDATE ideas SET state = ?, updated_at = ? WHERE id = ?", (TAKEN, now, idea["id"]))
    conn.commit()
    return {**idea, "state": TAKEN, "again": again}


def skip(conn, idea_id: str, via: str, now: int | None = None) -> dict:
    """Mark an idea as skipped (the "Reject" button). An idea he already took stays taken: the idea comes back unchanged with
    "refused": True. Raises ValueError for an unknown id. /pack G12 (or "G12 liya") still takes a skipped idea."""
    now = int(now if now is not None else time.time())
    idea = ideas.get(conn, idea_id)
    if idea is None:
        raise ValueError(f"There is no idea called '{idea_id.strip()}'. List: /ideas")
    if idea["state"] in (TAKEN, "packed"):
        return {**idea, "refused": True}
    conn.execute("INSERT INTO marks (idea_id, mark, via, at) VALUES (?, ?, ?, ?)", (idea["id"], SKIPPED, via, now))
    conn.execute("UPDATE ideas SET state = ?, updated_at = ? WHERE id = ?", (SKIPPED, now, idea["id"]))
    conn.commit()
    return {**idea, "state": SKIPPED, "refused": False}


def marked_at(conn, idea_id: str, mark: str) -> int | None:
    """When he last gave this idea this mark, or None."""
    row = conn.execute("SELECT MAX(at) FROM marks WHERE idea_id = ? AND mark = ?", (idea_id, mark)).fetchone()
    return row[0] if row else None


def taken_at(conn, idea_id: str) -> int | None:
    row = conn.execute("SELECT MIN(at) FROM marks WHERE idea_id = ? AND mark = ?", (idea_id, TAKEN)).fetchone()
    return row[0] if row else None
