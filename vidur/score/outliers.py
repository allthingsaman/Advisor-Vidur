"""The outlier score: a video's views compared with its own channel's normal.

"Normal" is the median of the channel's recent videos of the same kind (long videos, Shorts and live
streams each have their own). A score of 3 means three times the channel's normal.
"""
from __future__ import annotations

import statistics

DAY = 86400
SETTLE_DAYS = 3     # a video younger than this is still climbing, so it doesn't count towards the normal
MIN_BASE = 5        # with fewer settled videos than this, the normal is too shaky to call anything an outlier
BASE_SIZE = 30      # the normal looks at this many of the newest settled videos


def normal(conn, channel_id: str, kind: str, now: int) -> tuple[float | None, int]:
    """(The channel's normal views for this kind, how many videos it is based on). None when there are no videos."""
    rows = conn.execute(
        """SELECT views FROM videos WHERE channel_id = ? AND kind = ? AND views IS NOT NULL
           AND status IS NULL AND ignored = 0 AND published_at <= ? ORDER BY published_at DESC LIMIT ?""",
        (channel_id, kind, now - SETTLE_DAYS * DAY, BASE_SIZE)).fetchall()
    if not rows:
        return None, 0
    return statistics.median(r["views"] for r in rows), len(rows)


def speed(conn, video_id: str) -> float | None:
    """Views gained per hour between the last two times the video was read. None when it was read only once."""
    rows = conn.execute("SELECT at, views FROM video_views WHERE video_id = ? ORDER BY at DESC LIMIT 2",
                        (video_id,)).fetchall()
    if len(rows) < 2 or rows[0]["at"] <= rows[1]["at"]:
        return None
    return round((rows[0]["views"] - rows[1]["views"]) / ((rows[0]["at"] - rows[1]["at"]) / 3600), 1)


def recent(conn, channel_id: str, now: int, days: int) -> list[dict]:
    """A channel's videos from the last `days` days, newest first, each with its score.

    "score" is None when the channel has too few settled videos of that kind, or its normal is zero;
    "base" says how many videos the normal stands on, so a shaky score can be shown as shaky.
    """
    rows = conn.execute(
        """SELECT id, kind, title, published_at, views, status, duration_s FROM videos
           WHERE channel_id = ? AND published_at >= ? AND published_at <= ? AND views IS NOT NULL
           AND status IS NULL AND ignored = 0 ORDER BY published_at DESC""", (channel_id, now - days * DAY, now)).fetchall()
    normals: dict[str, tuple] = {}
    out = []
    for r in rows:
        if r["kind"] not in normals:
            normals[r["kind"]] = normal(conn, channel_id, r["kind"], now)
        median, base = normals[r["kind"]]
        score = round(r["views"] / median, 1) if median and base >= MIN_BASE else None
        out.append({"id": r["id"], "kind": r["kind"], "title": r["title"], "views": r["views"],
                    "age_days": round((now - r["published_at"]) / DAY, 1), "score": score,
                    "normal": median, "base": base, "speed": speed(conn, r["id"])})
    return out


def standouts(conn, channel_ids: list[str], now: int, days: int, min_score: float) -> list[dict]:
    """Across several channels: the recent videos at or above min_score, best first."""
    out = []
    for cid in channel_ids:
        name = conn.execute("SELECT name FROM channels WHERE id = ?", (cid,)).fetchone()
        for v in recent(conn, cid, now, days):
            if v["score"] is not None and v["score"] >= min_score:
                out.append({**v, "channel": name["name"] if name else cid})
    return sorted(out, key=lambda v: -v["score"])
