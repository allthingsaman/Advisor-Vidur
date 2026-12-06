"""The outlier score: a video's views compared with its own channel's normal.

"Normal" is the median of the channel's recent videos of the same kind (long videos, Shorts and live
streams each have their own). A score of 3 means three times the channel's normal.

Since 24 Aug 2026 YouTube counts a view from the first frame (the old kind is now an "engaged view"), so the public
counts of older videos are lower for the same audience. Once a channel has MIN_BASE settled videos from after that
day, its normal uses only those; before that, the normal mixes the two periods and says so ("mixed").
"""
from __future__ import annotations

import datetime as dt
import statistics

DAY = 86400
SETTLE_DAYS = 3     # a video younger than this is still climbing, so it doesn't count towards the normal
MIN_BASE = 5        # with fewer settled videos than this, the normal is too shaky to call anything an outlier
BASE_SIZE = 30      # the normal looks at this many of the newest settled videos
VIEW_RULE = int(dt.datetime(2026, 8, 24, tzinfo=dt.timezone.utc).timestamp())   # views from the first frame


def normal_info(conn, channel_id: str, kind: str, now: int) -> dict:
    """{"median", "base" (how many videos it stands on), "mixed" (True when it mixes videos from before and after
    24 Aug 2026)}. median is None when there are no videos."""
    rows = conn.execute(
        """SELECT views, published_at FROM videos WHERE channel_id = ? AND kind = ? AND views IS NOT NULL
           AND status IS NULL AND ignored = 0 AND published_at <= ? ORDER BY published_at DESC LIMIT ?""",
        (channel_id, kind, now - SETTLE_DAYS * DAY, BASE_SIZE)).fetchall()
    new = [r for r in rows if r["published_at"] >= VIEW_RULE]
    use = new if len(new) >= MIN_BASE else rows
    if not use:
        return {"median": None, "base": 0, "mixed": False}
    return {"median": statistics.median(r["views"] for r in use), "base": len(use),
            "mixed": 0 < len(new) < len(use)}


def normal(conn, channel_id: str, kind: str, now: int) -> tuple[float | None, int]:
    """(The channel's normal views for this kind, how many videos it is based on). None when there are no videos."""
    n = normal_info(conn, channel_id, kind, now)
    return n["median"], n["base"]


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
    normals: dict[str, dict] = {}
    out = []
    for r in rows:
        if r["kind"] not in normals:
            normals[r["kind"]] = normal_info(conn, channel_id, r["kind"], now)
        n = normals[r["kind"]]
        median, base = n["median"], n["base"]
        score = round(r["views"] / median, 1) if median and base >= MIN_BASE else None
        out.append({"id": r["id"], "kind": r["kind"], "title": r["title"], "views": r["views"],
                    "age_days": round((now - r["published_at"]) / DAY, 1), "score": score,
                    "normal": median, "base": base, "mixed": n["mixed"], "speed": speed(conn, r["id"])})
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
