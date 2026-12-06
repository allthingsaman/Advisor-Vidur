"""Hacker News' monthly "Ask HN: Who is hiring?" thread as a job source (Vidur 1.7.0), through HN's free Algolia API.

The newest thread (posted by the account "whoishiring" on the first weekday of each month) is found with
search_by_date, and all its comments come in one call to /items/{id}. Each top-level comment is one company's post;
its first line is a header like "Acme | Senior Full Stack Engineer | Remote (India) | $120k". The posts become jobs
like any other board's, so the same matching, the same caps and the same e-mail applications apply. The thread is read
every day, so posts added later in the month are found too; what was seen is never shown again. Addresses written
"name [at] acme [dot] com" are made whole, so an e-mail application can find them. HN doesn't allow bots to post, so
his own "Who wants to be hired?" post stays his to make.
"""
from __future__ import annotations

import html
import re
import time

from .. import net

SEARCH = "https://hn.algolia.com/api/v1/search_by_date?tags=story,author_whoishiring&hitsPerPage=10"
ITEM = "https://hn.algolia.com/api/v1/items/{}"
THREAD_DAYS = 35            # a thread older than this is last month's: no new posts come to it
POST_DAYS = 35              # a post stays a fresh job for the whole month (other boards: 14 days)
ROLE_WORD = re.compile(r"engineer|developer|deployed|\bfde\b|full[\s-]*stack|backend|back-end|frontend|front-end|"
                       r"software|programmer|swe\b|devops|sre\b", re.I)
NOT_PLACE = re.compile(r"https?://|www\.|\.(?:com|io|ai|co|dev|org|net)\b|full[\s-]*time|part[\s-]*time|contract|"
                       r"intern|visa|equity|salary|\$|€|£|₹|\d+\s*k\b", re.I)
NO_REMOTE = re.compile(r"\b(?:no|not|non)[\s-]*remote\b", re.I)
# "REMOTE" in the header, but the body says who may apply: then the place carries it, so India isn't taken as welcome
ONLY = re.compile(r"\b(us|u\.s\.|usa|united states|north america|canada|eu|europe|uk|emea|latam)[\s-]*(?:only|based|residents?|"
                  r"citizens?|time ?zones?)\b|(?:must|need to) (?:be )?(?:located|based|live|reside) in (?:the )?"
                  r"(us|usa|united states|north america|canada|europe|eu|uk)\b", re.I)
AT = re.compile(r"\s*[\[(<{]\s*at\s*[\])>}]\s*", re.I)
DOT = re.compile(r"\s*[\[(<{]\s*dot\s*[\])>}]\s*", re.I)


def _get(url: str):
    r = net.get(url, {"User-Agent": "vidur-assistant", "Accept": "application/json"})
    if r.status != 200:
        raise net.NetError(f"HTTP {r.status}")
    return r.json()


def thread(now: float) -> dict | None:
    """The newest "Who is hiring?" story: {"id", "title", "at"}, or None when there isn't one from the last 35 days."""
    for h in _get(SEARCH).get("hits") or []:
        title = str(h.get("title") or "")
        if title.lower().startswith("ask hn: who is hiring"):
            at = int(h.get("created_at_i") or 0)
            return {"id": h.get("objectID"), "title": title, "at": at} if now - at <= THREAD_DAYS * 86400 else None
    return None


def text_of(raw: str) -> str:
    """A comment's HTML as plain text, with paragraphs on their own lines and hidden addresses made whole."""
    t = re.sub(r"<p>|<br\s*/?>", "\n", raw or "", flags=re.I)
    t = html.unescape(re.sub(r"<[^>]+>", " ", t))
    t = DOT.sub(".", AT.sub("@", t))
    return "\n".join(" ".join(line.split()) for line in t.split("\n") if line.strip())


def header(text: str) -> dict:
    """The first line "Company | Role | Place | REMOTE | pay" -> {"company", "role", "place", "remote"}."""
    first = text.split("\n", 1)[0]
    remote = "remote" in first.lower() and not NO_REMOTE.search(first)
    parts = [p.strip() for p in first.split("|") if p.strip()]
    if len(parts) < 2:                                   # some write "Company – Role – Remote" instead
        parts = [p.strip() for p in re.split(r"\s+[–—-]\s+", first) if p.strip()]
    if len(parts) < 2:
        return {"company": parts[0][:60] if parts else "", "role": "", "place": "", "remote": remote}
    company = parts[0]
    role = next((p for p in parts[1:] if ROLE_WORD.search(p)), "")
    places = [p for p in parts[1:] if p is not role and (re.search(r"remote|onsite|on-site|hybrid", p, re.I)
                                                         or (len(p) < 60 and not NOT_PLACE.search(p)
                                                             and not ROLE_WORD.search(p)))]
    place = " · ".join(places[:2])
    only = ONLY.search(text)
    if remote and only and not re.search(r"india|worldwide|anywhere|global", place, re.I):
        place = f"{place} ({(only.group(1) or only.group(2)).upper()} only)".strip()
    return {"company": company, "role": role, "place": place, "remote": remote}


def posts(now: float | None = None) -> list[dict]:
    """The thread's posts as jobs (the same shape as scout/jobs.py's)."""
    from .jobs import _job                           # here, so the two modules don't import each other at load time
    now = now or time.time()
    found = thread(now)
    if not found:
        return []
    out = []
    for c in _get(ITEM.format(found["id"])).get("children") or []:
        if not c.get("text") or c.get("author") in (None, "whoishiring"):
            continue
        body = text_of(c["text"])
        h = header(body)
        title = h["role"] or body.split("\n", 1)[0][:90]
        job = _job("HN Who is hiring", c.get("id"), title, h["company"], h["place"], h["remote"],
                   c.get("created_at_i"), f"https://news.ycombinator.com/item?id={c.get('id')}")
        job["text"] = body[:3000]                     # with its lines, so the addresses are found as written
        job["max_days"] = POST_DAYS
        out.append(job)
    return out
