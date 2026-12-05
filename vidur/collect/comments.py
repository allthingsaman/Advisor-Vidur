"""Comments on the owner's own videos, read with the YouTube key: one call gives a channel's newest 100 comments
across all its videos (1 point). Each channel is read at most once in `comments.every_hours`.

Only the text, the likes, the reply count, the video and the time are kept. Names and channel ids of the people
who wrote are never stored. The owner's own comments are skipped.
"""
from __future__ import annotations

from .. import db, net
from ..keys import KeyPool
from . import youtube

PAGE = 100
FIRST_PAGES = 5           # the first read of a channel goes back up to 500 comments
LATER_PAGES = 2           # later reads stop at the first comment already kept, or after this many pages
TEXT_MAX = 600
SOFT = frozenset({"commentsDisabled", "forbidden", "channelNotFound", "videoNotFound"})


def read_threads(payload: dict, owner_id: str) -> tuple[list[dict], str | None]:
    """One page of comment threads -> (comments, the next page's token or None). The owner's own are left out."""
    out = []
    for it in (payload or {}).get("items") or []:
        sn = it.get("snippet") or {}
        top = ((sn.get("topLevelComment") or {}).get("snippet")) or {}
        author = (top.get("authorChannelId") or {}).get("value")
        text = " ".join(str(top.get("textOriginal") or top.get("textDisplay") or "").split())
        if not it.get("id") or not text or author == owner_id:
            continue
        out.append({"id": it["id"], "video_id": sn.get("videoId") or top.get("videoId"), "text": text[:TEXT_MAX],
                    "likes": youtube._int(top.get("likeCount")), "replies": youtube._int(sn.get("totalReplyCount")),
                    "published_at": youtube.parse_time(top.get("publishedAt"))})
    return out, (payload or {}).get("nextPageToken")


def read_channel(conn, pool: KeyPool, channel_id: str, now: int) -> int:
    """Read one channel's newest comments into the database. Returns how many were new."""
    first = conn.execute("SELECT 1 FROM comments WHERE channel_id = ? LIMIT 1", (channel_id,)).fetchone() is None
    new, token = 0, None
    for _ in range(FIRST_PAGES if first else LATER_PAGES):
        params = {"part": "snippet", "allThreadsRelatedToChannelId": channel_id, "maxResults": PAGE,
                  "order": "time", "textFormat": "plainText"}
        if token:
            params["pageToken"] = token
        rows, token = read_threads(youtube._api(pool, "commentThreads", soft=SOFT, **params), channel_id)
        seen_old = False
        for c in rows:
            known = conn.execute("SELECT 1 FROM comments WHERE id = ?", (c["id"],)).fetchone()
            if known:
                seen_old = True
                conn.execute("UPDATE comments SET likes = ?, replies = ? WHERE id = ?", (c["likes"], c["replies"], c["id"]))
                continue
            conn.execute("INSERT INTO comments (id, channel_id, video_id, text, likes, replies, published_at, first_seen) "
                         "VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (c["id"], channel_id, c["video_id"], c["text"], c["likes"],
                                                             c["replies"], c["published_at"], now))
            new += 1
        conn.commit()
        if not token or seen_old:
            break
    return new


def collect(settings, conn, pool: KeyPool, now: int) -> dict:
    """Every channel of the owner's that is due. Returns {"channels", "comments", "problems"} (and "note")."""
    from .. import channels as channels_mod
    out = {"channels": 0, "comments": 0, "problems": []}
    if not pool.has("youtube"):
        out["note"] = "no YouTube key"
        return out
    every = settings.get("comments.every_hours") * 3600
    own = settings.channels("own")
    found = channels_mod.ids(conn, own)
    due = 0
    for c in own:
        cid = found.get(c["ref"])
        if not cid:
            continue
        last = db.get_meta(conn, f"comments_read:{cid}", 0) or 0
        if now - last < every:
            continue
        due += 1
        try:
            out["comments"] += read_channel(conn, pool, cid, now)
            out["channels"] += 1
            db.set_meta(conn, f"comments_read:{cid}", now)
            conn.commit()
        except youtube.OutOfPoints as e:
            out["problems"].append(f"comments: {e}")
            break
        except net.NetError as e:
            out["problems"].append(f"{c['name']}: {e}")
            db.set_meta(conn, f"comments_read:{cid}", now)      # a channel with comments off is not asked every hour
            conn.commit()
    if not due:
        out["note"] = "not due yet"
    return out
