"""Jobs: only new ones since the last list, matched to his roles and skills. Plain code, no AI.

Sources, all free: remote job boards with open feeds (Remotive, Himalayas, Remote OK), the job boards of companies he
names (Greenhouse, Lever and Ashby keep theirs open), and Adzuna's India search once its two keys are in the key file.
Indeed and LinkedIn can't be read by a program, so they aren't here.

A job counts when its title names one of his roles, or the job asks for 3 of his skills; titles above his level
(staff, director …) are left out; it must be remote and open to India, or in one of his places. His first-choice
roles (scout.jobs.priority, 1.5.0: forward deployed, then full stack) come first. What is then applied to, by e-mail,
or shown ready to apply, is scout/apply.py.
"""
from __future__ import annotations

import datetime as dt
import os
import re
import urllib.parse

from .. import keys as keys_mod, net
from ..words import cut
from . import ago, plain_text, words

REMOTIVE = "https://remotive.com/api/remote-jobs?category=software-dev"
HIMALAYAS = "https://himalayas.app/jobs/api?limit=20"
HIMALAYAS_SEARCH = "https://himalayas.app/jobs/api/search?"     # open to India, by role
REMOTEOK = "https://remoteok.com/api"
GREENHOUSE = "https://boards-api.greenhouse.io/v1/boards/{}/jobs?content=true"
LEVER = "https://api.lever.co/v0/postings/{}?mode=json"
ASHBY = "https://api.ashbyhq.com/posting-api/job-board/{}"
ADZUNA = "https://api.adzuna.com/v1/api/jobs/in/search/1?"
OPEN_TO_INDIA = ("worldwide", "anywhere", "global", "india", "asia", "apac")
MAX_DAYS = 14


def _get(url: str):
    r = net.get(url, {"User-Agent": "vidur-assistant", "Accept": "application/json"})
    if r.status != 200:
        raise net.NetError(f"HTTP {r.status}")
    return r.json()


def _ts(value) -> int:
    if value in (None, ""):
        return 0
    if isinstance(value, (int, float)) or str(value).isdigit():
        n = int(value)
        return n // 1000 if n > 10**11 else n
    try:
        d = dt.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return int((d if d.tzinfo else d.replace(tzinfo=dt.timezone.utc)).timestamp())
    except ValueError:
        return 0


def _job(source, jid, title, company, place, remote, at, url, text="", salary=""):
    return {"key": f"{source}:{jid}", "source": source, "title": " ".join(str(title or "").split()),
            "company": str(company or "").strip(), "place": " ".join(str(place or "").split()), "remote": bool(remote),
            "at": _ts(at), "url": url, "text": plain_text(text)[:3000], "salary": str(salary or "").strip()}


def remotive() -> list[dict]:
    return [_job("Remotive", j.get("id"), j.get("title"), j.get("company_name"), j.get("candidate_required_location"),
                 True, j.get("publication_date"), j.get("url"), j.get("description", "") + " " + " ".join(j.get("tags") or []),
                 j.get("salary")) for j in _get(REMOTIVE).get("jobs") or []]


def _countries(names: list[str]) -> str:
    """Himalayas lists every country a job is open to, sometimes a hundred: India first, then how many more."""
    if not names:
        return "Worldwide"
    if "India" in names:
        return "India" + (f" +{len(names) - 1} countries" if len(names) > 1 else "")
    return ", ".join(names[:3]) + (f" +{len(names) - 3}" if len(names) > 3 else "")


def himalayas(roles: list[str] = ()) -> list[dict]:
    out, seen = [], set()
    urls = [HIMALAYAS] + [HIMALAYAS_SEARCH + urllib.parse.urlencode({"q": r, "country": "India"}) for r in roles[:3]]
    for url in urls:
        for j in _get(url).get("jobs") or []:
            if j.get("guid") in seen:
                continue
            seen.add(j.get("guid"))
            lo, hi = j.get("minSalary"), j.get("maxSalary")
            pay = f"{j.get('currency') or ''} {lo}–{hi}".strip() if lo and hi else ""
            out.append(_job("Himalayas", j.get("guid"), j.get("title"), j.get("companyName"),
                            _countries(j.get("locationRestrictions") or []), True, j.get("pubDate"),
                            j.get("applicationLink") or j.get("guid"),
                            " ".join([j.get("excerpt") or "", " ".join(j.get("categories") or []),
                                      " ".join(j.get("seniority") or [])]), pay))
    return out


def remoteok() -> list[dict]:
    out = []
    for j in _get(REMOTEOK):
        if not isinstance(j, dict) or not j.get("position"):
            continue                                   # the first entry is Remote OK's terms, not a job
        lo, hi = j.get("salary_min"), j.get("salary_max")
        out.append(_job("Remote OK", j.get("id"), j.get("position"), j.get("company"), j.get("location") or "Worldwide",
                        True, j.get("epoch") or j.get("date"), j.get("url"),
                        (j.get("description") or "") + " " + " ".join(j.get("tags") or []),
                        f"${lo}–${hi}" if lo and hi and str(lo) != "0" else ""))
    return out


def greenhouse(slug: str) -> list[dict]:
    return [_job(f"{slug} (Greenhouse)", j.get("id"), j.get("title"), slug, (j.get("location") or {}).get("name"),
                 "remote" in str((j.get("location") or {}).get("name", "")).lower(), j.get("updated_at"),
                 j.get("absolute_url"), j.get("content", "")) for j in _get(GREENHOUSE.format(slug)).get("jobs") or []]


def lever(slug: str) -> list[dict]:
    return [_job(f"{slug} (Lever)", j.get("id"), j.get("text"), slug, (j.get("categories") or {}).get("location"),
                 j.get("workplaceType") == "remote", j.get("createdAt"), j.get("hostedUrl"),
                 j.get("descriptionPlain", "")) for j in _get(LEVER.format(slug))]


def ashby(slug: str) -> list[dict]:
    return [_job(f"{slug} (Ashby)", j.get("id"), j.get("title"), slug, j.get("location"),
                 j.get("isRemote") or j.get("workplaceType") == "Remote", j.get("publishedAt"),
                 j.get("jobUrl"), j.get("descriptionPlain", "")) for j in _get(ASHBY.format(slug)).get("jobs") or []
            if j.get("isListed", True)]


def adzuna_keys(settings, environ: dict | None = None) -> tuple[str, str] | None:
    env = dict(os.environ) if environ is None else dict(environ)
    for f in (env.get("VIDUR_KEYS_FILE", ""), settings.get("keys.file", ""),
              "~/.hermes/.env" if environ is None else ""):
        if f:
            env = {**keys_mod.read_env_file(f), **env}
    app_id, app_key = env.get("ADZUNA_APP_ID", "").strip(), env.get("ADZUNA_APP_KEY", "").strip()
    if not app_id or not app_key:
        return None
    keys_mod.hide(app_key)
    return app_id, app_key


def adzuna(app: tuple[str, str], role: str, place: str) -> list[dict]:
    q = {"app_id": app[0], "app_key": app[1], "what": role, "results_per_page": 50, "max_days_old": 3,
         "content-type": "application/json"}
    if place and place != "remote":
        q["where"] = place
    out = []
    for j in _get(ADZUNA + urllib.parse.urlencode(q)).get("results") or []:
        lo, hi = j.get("salary_min"), j.get("salary_max")
        out.append(_job("Adzuna", j.get("id"), j.get("title"), (j.get("company") or {}).get("display_name"),
                        (j.get("location") or {}).get("display_name"), "remote" in str(j.get("title", "")).lower(),
                        j.get("created"), j.get("redirect_url"), j.get("description", ""),
                        f"₹{round(lo):,}–₹{round(hi):,} a year" if lo and hi else ""))
    return out


def gather(settings, environ: dict | None = None) -> tuple[list[dict], list[str]]:
    cfg = settings.get("scout.jobs") or {}
    roles = list(cfg.get("roles") or [])
    calls = [("Remotive", remotive), ("Himalayas", lambda: himalayas(roles)), ("Remote OK", remoteok)]
    companies = cfg.get("companies") or {}
    for kind, fn in (("greenhouse", greenhouse), ("lever", lever), ("ashby", ashby)):
        calls += [(f"{slug} ({kind})", lambda s=slug, f=fn: f(s)) for slug in companies.get(kind) or []]
    app = adzuna_keys(settings, environ)
    if app:
        places = [p for p in cfg.get("places") or [] if p not in ("remote", "india")][:2] or [""]
        calls += [(f"Adzuna {r} {p}".strip(), lambda r=r, p=p: adzuna(app, r, p))
                  for r in (cfg.get("roles") or [])[:2] for p in places]
    out, problems = [], []
    for name, fn in calls:
        try:
            out += fn()
        except (net.NetError, ValueError, TypeError, AttributeError) as e:
            problems.append(keys_mod.scrub(f"{name}: {e}")[:120])
    return out, problems


def _flat(text: str) -> str:
    return " ".join(re.sub(r"[-_/,()|]", " ", text.lower()).split())


def open_to_india(place: str) -> bool:
    """A remote job India can take: worldwide, India, Asia … or no country named ("Remote")."""
    p = place.lower()
    return any(w in p for w in OPEN_TO_INDIA) or not re.sub(r"\bremote\b|[^a-z]", "", p)


def has_skill(skill: str, tokens: set[str], text: str) -> bool:
    s = skill.lower().strip()
    if " " in s:
        return s in text
    return bool({s, s.replace(".", ""), s.removesuffix(".js") + "js"} & tokens)


def match(job: dict, cfg: dict, now: int) -> dict | None:
    """The job with its score and the reasons, or None when it doesn't fit."""
    title, place = _flat(job["title"]), job["place"].lower()
    if job["at"] and now - job["at"] > MAX_DAYS * 86400:
        return None
    if any(re.search(rf"(?<![a-z]){re.escape(w.strip().lower())}(?![a-z])", title)
           for w in cfg.get("skip_titles") or []):
        return None
    roles = [r for r in cfg.get("roles") or []
             if re.search(rf"\b{re.escape(_flat(r))}\b", title) or _flat(r).replace(" ", "") in title.replace(" ", "")]
    text = (job["title"] + " " + job["text"]).lower()
    tokens = words(text)
    skills = [s for s in cfg.get("skills") or [] if has_skill(s, tokens, text)]
    if not roles and len(skills) < 3:
        return None
    places = [p.lower() for p in cfg.get("places") or []]
    near = [p for p in places if p != "remote" and p in place]
    remote_ok = job["remote"] and "remote" in places and open_to_india(place)
    if not near and not remote_ok:
        return None
    first = 0                                     # his first-choice roles lead (1.5.0): 6 for the first, 4, 2
    for k, p in enumerate(cfg.get("priority") or []):
        if re.search(rf"\b{re.escape(_flat(p))}\b", title):
            first = max(first, 6 - 2 * k)
    return {**job, "roles": roles, "skills": skills, "near": near, "first": first,
            "score": 3 * bool(roles) + first + len(skills) + 2 * bool(near) + (job["at"] or 0) / 1e10}


def find(settings, now: int, already: set[str], environ: dict | None = None, top: int | None = None) -> dict:
    cfg = settings.get("scout.jobs") or {}
    if not cfg.get("roles") and not cfg.get("skills"):
        return {"jobs": [], "problems": [], "unset": True}
    found, problems = gather(settings, environ)
    fits = [m for m in (match(j, cfg, now) for j in found) if m and m["key"] not in already]
    unique: dict[tuple, dict] = {}
    for j in sorted(fits, key=lambda j: -j["score"]):
        same = unique.setdefault((j["title"].lower(), j["company"].lower()), {**j, "keys": []})
        same["keys"].append(j["key"])               # the same job on two boards comes once, and is remembered twice
    return {"jobs": list(unique.values())[: int(top or cfg.get("top", 5))], "problems": problems, "unset": False,
            "looked": len(found)}


def text(got: dict, now: int, tz) -> str:
    day = dt.datetime.fromtimestamp(now, tz)
    out = [f"Vidur · New jobs · {day:%a %d %b}"]
    if got.get("unset"):
        return out[0] + ("\n\nFor the jobs watch, tell me first: your roles (like full stack developer), skills, and "
                         "city or remote. In the settings: scout.jobs (roles, skills, places).")
    for n, j in enumerate(got["jobs"], 1):
        why = ", ".join(j["skills"][:5]) or ", ".join(j["roles"])
        where = "Remote" + (f" ({j['place']})" if j["place"] else "") if j["remote"] else j["place"]
        out += ["", f"{n}. {cut(j['title'], 90)} · {j['company'] or '?'}",
                f"   {where}" + (f" · {j['salary']}" if j["salary"] else "") + (f" · {ago(now - j['at'])}" if j["at"] else ""),
                f"   Match: {why} · source: {j['source']}", f"   {j['url']}"]
    if not got["jobs"]:
        out.append(f"\nNo new job has matched your roles and skills since the last list "
                   f"({got.get('looked', 0)} checked).")
    else:
        out.append("\nYou apply yourself; Vidur never applies.")
    if got["problems"]:
        out.append("Problems: " + "; ".join(got["problems"])[:300])
    return "\n".join(out)


def run(settings, now: int, already: set[str], environ: dict | None = None) -> tuple[str, list[str]]:
    got = find(settings, now, already, environ)
    return text(got, now, settings.tz), [k for j in got["jobs"] for k in j["keys"]]
