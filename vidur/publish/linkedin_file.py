"""LinkedIn's own analytics file (Vidur 1.7.0), instead of typing /result N for each post.

LinkedIn's API gives a member's post numbers only to registered companies, but every member can export them: on
LinkedIn, Analytics → Content → Export gives an Excel file (.xlsx). Once a week he sends that file to Vidur on Telegram.
Hermes saves a file sent in the chat in its document folder and tells the chat AI where; the AI passes that path to
the vidur_linkedin_numbers tool (read-only: it reads the file and saves numbers, nothing else). /linkedin_numbers does
the same with the newest .xlsx from the last 7 days in that folder, or in Vidur's own inbox folder (copied there over
SSH).

An .xlsx file is a zip of XML files, so Python's standard library reads it. Every table with a "Post URL" column is
read (the TOP POSTS sheet has two side by side: by engagements and by impressions), and so is a one-post file of
"label | value" rows. Each post is matched to Vidur's posted LinkedIn drafts: by the post's number in its link when it
is the same, else by the day it went up when that day has one Vidur post and one row. The numbers are saved on the
draft (views = impressions), so the LinkedIn writer and /learned learn from them. LinkedIn can change the file's
layout; a file with no post table is said so plainly.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import time
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
PKG = "{http://schemas.openxmlformats.org/package/2006/relationships}"
MAX_FILE = 10 * 1024 * 1024          # bytes on disk
MAX_INSIDE = 60 * 1024 * 1024        # bytes once unzipped: a "zip bomb" is refused
FRESH_DAYS = 7                       # /linkedin_numbers takes a file from the last week
METRICS = (("impression", "views"), ("engagement", "engagements"), ("reaction", "likes"), ("like", "likes"),
           ("comment", "comments"), ("repost", "reposts"), ("share", "reposts"), ("members reached", "reached"),
           ("save", "saves"), ("send", "sends"))
URN = re.compile(r"urn:li:(?:activity|share|ugcPost):(\d+)", re.I)


class FileError(Exception):
    pass


def _col(ref: str) -> int:
    n = 0
    for ch in re.match(r"[A-Z]+", ref or "A").group(0):
        n = n * 26 + ord(ch) - 64
    return n - 1


def sheets(path) -> dict[str, list[list]]:
    """Every sheet's rows, as lists of cell values (text, numbers, None for empty)."""
    path = Path(path)
    if not path.is_file() or path.stat().st_size > MAX_FILE:
        raise FileError("the file is missing or larger than 10 MB")
    try:
        z = zipfile.ZipFile(path)
    except zipfile.BadZipFile:
        raise FileError("this is not an Excel (.xlsx) file") from None
    with z:
        if sum(i.file_size for i in z.infolist()) > MAX_INSIDE:
            raise FileError("the file is too large inside")
        names = set(z.namelist())
        if "xl/workbook.xml" not in names:
            raise FileError("this is not an Excel (.xlsx) file")
        shared = []
        if "xl/sharedStrings.xml" in names:
            for si in ET.fromstring(z.read("xl/sharedStrings.xml")).iter(f"{MAIN}si"):
                shared.append("".join(t.text or "" for t in si.iter(f"{MAIN}t")))
        rels = {r.get("Id"): r.get("Target") for r in ET.fromstring(z.read("xl/_rels/workbook.xml.rels")).iter(
            f"{PKG}Relationship")} if "xl/_rels/workbook.xml.rels" in names else {}
        out = {}
        for s in ET.fromstring(z.read("xl/workbook.xml")).iter(f"{MAIN}sheet"):
            target = rels.get(s.get(f"{REL}id")) or ""
            target = target.lstrip("/") if target.startswith("/") else f"xl/{target}"
            if target not in names:
                continue
            rows = []
            for row in ET.fromstring(z.read(target)).iter(f"{MAIN}row"):
                cells: list = []
                for c in row.iter(f"{MAIN}c"):
                    k, kind, v = _col(c.get("r")), c.get("t"), c.find(f"{MAIN}v")
                    if kind == "inlineStr":
                        val = "".join(t.text or "" for t in c.iter(f"{MAIN}t"))
                    elif v is None or v.text is None:
                        val = None
                    elif kind == "s":
                        val = shared[int(v.text)] if v.text.isdigit() and int(v.text) < len(shared) else None
                    elif kind in ("str", "e", "b"):
                        val = v.text
                    else:
                        try:
                            val = float(v.text)
                            val = int(val) if val.is_integer() else val
                        except ValueError:
                            val = v.text
                    cells += [None] * (k - len(cells) + 1) if k >= len(cells) else []
                    cells[k] = val
                rows.append(cells)
            out[s.get("name") or target] = rows
    return out


def _norm(v) -> str:
    return " ".join(str(v).lower().split()) if v is not None else ""


def _num(v) -> int | None:
    if isinstance(v, (int, float)):
        return int(v)
    m = re.fullmatch(r"\s*([\d,]+)(?:\.\d+)?\s*", str(v or ""))
    return int(m.group(1).replace(",", "")) if m else None


def _day(v) -> dt.date | None:
    if isinstance(v, (int, float)) and 20000 < v < 80000:          # Excel's day number (1955 to 2119)
        return dt.date(1899, 12, 30) + dt.timedelta(days=int(v))
    text = str(v or "").strip()
    for fmt in ("%m/%d/%Y", "%Y-%m-%d", "%d %b %Y", "%b %d, %Y", "%d/%m/%Y"):
        try:
            return dt.datetime.strptime(text[:12].strip(), fmt).date()
        except ValueError:
            continue
    return None


def _metric(header: str) -> str | None:
    if "rate" in header or "%" in header:                 # "Engagement rate" is a share, not a count
        return None
    return next((key for word, key in METRICS if word in header), None)


def posts(book: dict[str, list[list]]) -> list[dict]:
    """The posts in the file: {"url", "day", "views", "engagements", …}, one per post link."""
    found: dict[str, dict] = {}

    def add(url, day, numbers):
        url = str(url or "").strip()
        if not url.startswith("http"):
            return
        p = found.setdefault(url, {"url": url, "day": None})
        p["day"] = p["day"] or day
        p.update({k: v for k, v in numbers.items() if v is not None})

    for rows in book.values():
        for i, row in enumerate(rows):
            heads = [_norm(c) for c in row]
            for j, h in enumerate(heads):
                if h != "post url":
                    continue
                cols = {}
                for k in range(j + 1, len(heads)):           # this table's columns, up to a gap or the next table
                    if not heads[k] or heads[k] == "post url":
                        break
                    cols[k] = heads[k]
                for below in rows[i + 1:]:
                    url = below[j] if j < len(below) else None
                    if not url:
                        break
                    day = next((_day(below[k]) for k, name in cols.items() if "date" in name and k < len(below)), None)
                    add(url, day, {key: _num(below[k]) for k, name in cols.items()
                                   if k < len(below) and (key := _metric(name))})
        label = {_norm(r[0]): r[1] for r in rows if len(r) >= 2 and r[0] is not None}   # a one-post file
        if "post url" in label:
            day = next((_day(v) for k, v in label.items() if "date" in k), None)
            add(label["post url"], day, {key: _num(v) for k, v in label.items() if (key := _metric(k))})
    return list(found.values())


def match(conn, found: list[dict], tz) -> tuple[list[tuple[int, dict]], list[dict]]:
    """(draft id, post) pairs, and the posts that matched no Vidur draft."""
    mine = [dict(r) for r in conn.execute("SELECT id, post_ref, posted_at FROM drafts WHERE target = 'linkedin' AND "
                                          "state = 'posted' AND posted_at IS NOT NULL")]
    day_of = lambda ts: dt.datetime.fromtimestamp(ts, tz).date()          # noqa: E731
    pairs, left = [], []
    for p in found:
        urn = URN.search(p["url"])
        d = next((d for d in mine if urn and urn.group(1) in (d["post_ref"] or "")), None)
        if d is None and p["day"]:
            same = [d for d in mine if day_of(d["posted_at"]) == p["day"]]
            rows_that_day = [q for q in found if q["day"] == p["day"]]
            d = same[0] if len(same) == 1 and len(rows_that_day) == 1 else None
        (pairs.append((d["id"], p)) if d else left.append(p))
    return pairs, left


def import_file(settings, conn, path, now: int | None = None) -> str:
    """Read the file, save the numbers on the drafts they belong to; the reply for the chat."""
    from .. import learn
    now = int(now or time.time())
    try:
        found = posts(sheets(path))
    except (FileError, ET.ParseError, KeyError, ValueError) as e:
        return f"Vidur · LinkedIn numbers: I couldn't read that file ({e})."
    if not found:
        return ("Vidur · LinkedIn numbers: no post table in that file. Export it on LinkedIn from Analytics → Content → "
                "Export (the file has a TOP POSTS sheet), and send it again.")
    pairs, left = match(conn, found, settings.tz)
    out = ["Vidur · LinkedIn numbers from your file", "",
           f"{len(found)} post{'' if len(found) == 1 else 's'} in the file; {len(pairs)} matched to Vidur's posts."]
    for draft_id, p in sorted(pairs, key=lambda x: x[0]):
        row = conn.execute("SELECT results, posted_at FROM drafts WHERE id = ?", (draft_id,)).fetchone()
        old = json.loads(row["results"]) if row["results"] else {}
        got = {k: p[k] for k in ("views", "engagements", "likes", "comments", "reposts", "reached", "saves", "sends")
               if p.get(k) is not None}
        days = round((now - (row["posted_at"] or now)) / 86400, 1)
        conn.execute("UPDATE drafts SET results = ? WHERE id = ?",
                     (json.dumps({**old, **got, "after_days": days, "from": "LinkedIn file"}), draft_id))
        out.append(f"• #{draft_id}" + (f" ({p['day']:%d %b})" if p["day"] else "") + ": "
                   + ", ".join(f"{v:,} {k}" for k, v in got.items()))
    conn.commit()
    if left:
        out.append(f"\nNot matched: {len(left)} (posts you wrote yourself, or two posts on one day).")
    out += ["", learn.linkedin_line(conn)]
    return "\n".join(out)


def folders(home) -> list[Path]:
    """Where a file he sent can be: Hermes' document folder (new and old name), and Vidur's own inbox."""
    home = Path(home)
    return [home.parent / "cache" / "documents", home.parent / "document_cache", home / "inbox"]


def allowed(path, home) -> Path | None:
    """The file, if it is an .xlsx inside one of those folders; else None (the tool reads nothing else)."""
    try:
        p = Path(str(path or "")).expanduser().resolve()
    except (OSError, RuntimeError):
        return None
    for f in folders(home):
        try:
            if p.suffix.lower() == ".xlsx" and p.is_file() and p.is_relative_to(f.resolve()):
                return p
        except OSError:
            continue
    return None


def newest(home, now: int | None = None) -> Path | None:
    now = now or time.time()
    files = [p for f in folders(home) if f.is_dir() for p in f.glob("*.xlsx")
             if p.is_file() and now - p.stat().st_mtime <= FRESH_DAYS * 86400]
    return max(files, key=lambda p: p.stat().st_mtime) if files else None


def command(settings, conn, home, now: int | None = None) -> str:
    """/linkedin_numbers: the newest LinkedIn file he sent this week."""
    p = newest(home, now)
    if p is None:
        return ("Send me LinkedIn's analytics file first: on LinkedIn, Analytics → Content → Export (an .xlsx file), "
                "then send that file here in the chat.")
    return import_file(settings, conn, p, now)
