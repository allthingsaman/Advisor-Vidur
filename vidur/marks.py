"""The owner's marks on ideas. For now one mark: "taken" ("G12 liya"), which also makes the script pack.

Every mark is kept with its time, so a later step can learn from what he picks and measure Vidur's hit rate.
"""
from __future__ import annotations

import time

from . import ideas

TAKEN = "taken"


def take(conn, idea_id: str, via: str, now: int | None = None) -> dict:
    """Mark an idea as taken. Returns the idea (as ideas.get gives it) with "again": True when it was taken before.
    Raises ValueError for an unknown id."""
    now = int(now if now is not None else time.time())
    idea = ideas.get(conn, idea_id)
    if idea is None:
        raise ValueError(f"'{idea_id.strip()}' naam ka koi idea nahi hai. List: /ideas")
    again = conn.execute("SELECT 1 FROM marks WHERE idea_id = ? AND mark = ?", (idea["id"], TAKEN)).fetchone() is not None
    conn.execute("INSERT INTO marks (idea_id, mark, via, at) VALUES (?, ?, ?, ?)", (idea["id"], TAKEN, via, now))
    conn.execute("UPDATE ideas SET state = ?, updated_at = ? WHERE id = ?", (TAKEN, now, idea["id"]))
    conn.commit()
    return {**idea, "state": TAKEN, "again": again}


def taken_at(conn, idea_id: str) -> int | None:
    row = conn.execute("SELECT MIN(at) FROM marks WHERE idea_id = ? AND mark = ?", (idea_id, TAKEN)).fetchone()
    return row[0] if row else None
