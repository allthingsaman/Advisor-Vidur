"""Jobs: only new ones since the last list, matched to his roles and skills. Plain code, no AI.

Sources, all free: remote job boards with open feeds (Remotive, Himalayas, Remote OK), the job boards of companies he
names (Greenhouse, Lever and Ashby keep theirs open), and Adzuna's India search once its two keys are in the key file.
Indeed and LinkedIn can't be read by a program, so they aren't here.

Forward Deployed Engineer roles (1.7.0, scout.jobs.fde, on by default): a starter list of company boards that hire
for them (FDE_BOARDS) is read on top of his own, and the many names the work goes by count as "forward deployed"
(FDE_TITLE). A job's place of just "India" counts as his. The years an ad asks for are read: a job asking 2+ years more
than scout.jobs.experience_years is labelled "stretch" instead of being hidden. Pay is shown where the board gives it.

Hacker News' monthly "Who is hiring?" thread (1.7.0, scout.jobs.hn, on by default) is read too: scout/hn.py. Its
posts stay fresh for the whole month (35 days, other boards 14).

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
from concurrent.futures import ThreadPoolExecutor

from .. import keys as keys_mod, net
from ..words import cut
from . import ago, hn, plain_text, words

REMOTIVE = "https://remotive.com/api/remote-jobs?category=software-dev"
HIMALAYAS = "https://himalayas.app/jobs/api?limit=20"
HIMALAYAS_SEARCH = "https://himalayas.app/jobs/api/search?"     # open to India, by role
REMOTEOK = "https://remoteok.com/api"
GREENHOUSE = "https://boards-api.greenhouse.io/v1/boards/{}/jobs?content=true"
GREENHOUSE_LIST = "https://boards-api.greenhouse.io/v1/boards/{}/jobs"
GREENHOUSE_JOB = "https://boards-api.greenhouse.io/v1/boards/{}/jobs/{}"
LEVER = "https://api.lever.co/v0/postings/{}?mode=json"
ASHBY = "https://api.ashbyhq.com/posting-api/job-board/{}?includeCompensation=true"
ADZUNA = "https://api.adzuna.com/v1/api/jobs/in/search/1?"
OPEN_TO_INDIA = ("worldwide", "anywhere", "global", "india", "asia", "apac")
MAX_DAYS = 14
# The research's live check of 6 Dec 2026: companies whose open boards had FDE-type roles. Board names change; a board
# that is gone is skipped without a word (it is Vidur's guess, not his).
FDE_BOARDS = {"greenhouse": ["anthropic", "scaleai", "gleanwork", "databricks", "cresta", "mongodb", "intercom",
                             "highradius", "turing", "cloudflare"],
              "lever": ["palantir", "levelai"],
              "ashby": ["openai", "cognition", "langchain", "notion", "sarvam", "composio", "decagon", "sierra",
                        "cohere", "elevenlabs", "harvey", "writer"]}
FDE_TITLE = re.compile(r"forward[\s-]*deployed|\bfde\b|deploy(?:ed|ment) engineer|applied ai engineer|"
                       r"deployment strategist|solutions engineer|agent (?:development|deployment)", re.I)
YEARS = re.compile(r"(\d{1,2})\s*\+?\s*(?:(?:-|–|to)\s*\d{1,2}\s*\+?\s*)?(?:years?|yrs?)\b[^.\n]{0,40}?experience",
                   re.I)
DETAILS_PER_BOARD = 15          # a Greenhouse board is read as a list; only jobs whose title fits are read in full
WORKERS = 6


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


def greenhouse(slug: str, keep=None) -> list[dict]:
    """A Greenhouse board. With `keep` (a test on the title), the list is read without the ads, and only the jobs
    whose title passes are read in full: big boards hold hundreds of jobs."""
    if keep is None:
        rows = _get(GREENHOUSE.format(slug)).get("jobs") or []
    else:
        rows = [j for j in _get(GREENHOUSE_LIST.format(slug)).get("jobs") or [] if keep(j.get("title") or "")]
        full = []
        for j in rows[:DETAILS_PER_BOARD]:
            try:
                full.append({**j, **_get(GREENHOUSE_JOB.format(slug, j.get("id")))})
            except (net.NetError, ValueError):
                full.append(j)
        rows = full
    return [_job(f"{slug} (Greenhouse)", j.get("id"), j.get("title"), slug, (j.get("location") or {}).get("name"),
                 "remote" in str((j.get("location") or {}).get("name", "")).lower(), j.get("updated_at"),
                 j.get("absolute_url"), j.get("content", "")) for j in rows]


def _lever_pay(j: dict) -> str:
    s = j.get("salaryRange") or {}
    if not (s.get("min") and s.get("max")):
        return ""
    return f"{s.get('currency') or ''} {s['min']:,}–{s['max']:,}".strip() + (f" {s['interval']}" if s.get("interval")
                                                                              else "")


def lever(slug: str) -> list[dict]:
    return [_job(f"{slug} (Lever)", j.get("id"), j.get("text"), slug, (j.get("categories") or {}).get("location"),
                 j.get("workplaceType") == "remote", j.get("createdAt"), j.get("hostedUrl"),
                 j.get("descriptionPlain", ""), _lever_pay(j)) for j in _get(LEVER.format(slug))]


def ashby(slug: str) -> list[dict]:
    """An Ashby board. Its isRemote was wrong on many jobs (the research, 6 Dec 2026): remote is read from
    workplaceType and the place text. Secondary places count as places too."""
    out = []
    for j in _get(ASHBY.format(slug)).get("jobs") or []:
        if not j.get("isListed", True):
            continue
        places = [str(j.get("location") or "")] + [str(x.get("location") or "") for x in j.get("secondaryLocations") or []
                                                   if isinstance(x, dict)]
        place = "; ".join(p for p in places if p)
        pay = (j.get("compensation") or {}) if isinstance(j.get("compensation"), dict) else {}
        out.append(_job(f"{slug} (Ashby)", j.get("id"), j.get("title"), slug, place,
                        str(j.get("workplaceType") or "").lower() == "remote" or "remote" in place.lower(),
                        j.get("publishedAt"), j.get("jobUrl"), j.get("descriptionPlain", ""),
                        pay.get("compensationTierSummary") or pay.get("scrapeableCompensationSalarySummary") or ""))
    return out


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


def boards(cfg: dict) -> dict[str, list[str]]:
    """His own company boards, then Vidur's FDE starter list (scout.jobs.fde), each board once."""
    own = cfg.get("companies") or {}
    out = {}
    for kind in ("greenhouse", "lever", "ashby"):
        mine = [str(s).strip().lower() for s in own.get(kind) or [] if str(s).strip()]
        extra = FDE_BOARDS[kind] if cfg.get("fde", True) else []
        out[kind] = list(dict.fromkeys(mine + [s for s in extra if s not in mine]))
    return out


def title_fits(title: str, cfg: dict) -> bool:
    """A title that names one of his roles, or (with scout.jobs.fde) any name of FDE work."""
    t = _flat(title)
    return bool((cfg.get("fde", True) and FDE_TITLE.search(title)) or any(
        re.search(rf"\b{re.escape(_flat(r))}\b", t) for r in cfg.get("roles") or []))


def gather(settings, environ: dict | None = None) -> tuple[list[dict], list[str]]:
    cfg = settings.get("scout.jobs") or {}
    roles = list(cfg.get("roles") or [])
    calls = [("Remotive", remotive, False), ("Himalayas", lambda: himalayas(roles), False), ("Remote OK", remoteok, False)]
    mine = cfg.get("companies") or {}
    keep = (lambda title: title_fits(title, cfg))
    for kind, fn in (("greenhouse", greenhouse), ("lever", lever), ("ashby", ashby)):
        own = {str(s).strip().lower() for s in mine.get(kind) or []}
        for slug in boards(cfg)[kind]:
            starter = slug not in own                       # his own boards are read whole, as before
            call = ((lambda s=slug: greenhouse(s, keep)) if kind == "greenhouse" and starter
                    else (lambda s=slug, f=fn: f(s)))
            calls.append((f"{slug} ({kind})", call, starter))
    if cfg.get("hn", True):                                  # HN's monthly "Who is hiring?" thread (1.7.0)
        calls.append(("HN Who is hiring", hn.posts, False))
    app = adzuna_keys(settings, environ)
    if app:
        places = [p for p in cfg.get("places") or [] if p not in ("remote", "india")][:2] or [""]
        calls += [(f"Adzuna {r} {p}".strip(), lambda r=r, p=p: adzuna(app, r, p), False)
                  for r in (cfg.get("roles") or [])[:2] for p in places]

    def one(call):
        name, fn, starter = call
        try:
            return fn(), None
        except (net.NetError, ValueError, TypeError, AttributeError) as e:
            quiet = starter and "HTTP 404" in str(e)          # a starter board that is gone: skipped quietly
            return [], None if quiet else keys_mod.scrub(f"{name}: {e}")[:120]

    out, problems = [], []
    with ThreadPoolExecutor(WORKERS) as pool:               # some 30 boards: read side by side
        for got, problem in pool.map(one, calls):
            out += got
            if problem:
                problems.append(problem)
    return out, problems


def asks_years(text: str) -> int | None:
    """The most years of experience an ad asks for (the lower end of a range), or None."""
    found = [int(m.group(1)) for m in YEARS.finditer(text or "") if 0 < int(m.group(1)) <= 15]
    return max(found) if found else None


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
    if job["at"] and now - job["at"] > job.get("max_days", MAX_DAYS) * 86400:   # HN posts: the whole month
        return None
    if any(re.search(rf"(?<![a-z]){re.escape(w.strip().lower())}(?![a-z])", title)
           for w in cfg.get("skip_titles") or []):
        return None
    roles = [r for r in cfg.get("roles") or []
             if re.search(rf"\b{re.escape(_flat(r))}\b", title) or _flat(r).replace(" ", "") in title.replace(" ", "")]
    fde = bool(cfg.get("fde", True) and FDE_TITLE.search(job["title"]))
    if fde and not any("forward deployed" in _flat(r) for r in roles):
        roles.append("forward deployed")
    text = (job["title"] + " " + job["text"]).lower()
    tokens = words(text)
    skills = [s for s in cfg.get("skills") or [] if has_skill(s, tokens, text)]
    if not roles and len(skills) < 3:
        return None
    places = [p.lower() for p in cfg.get("places") or []]
    near = [p for p in places if p != "remote" and p in place]
    if not near and re.sub(r"[^a-z]+", " ", place.replace("remote", "")).strip() == "india":
        near = ["india"]                          # just "India": anywhere in India, often remote in India
    remote_ok = job["remote"] and "remote" in places and open_to_india(place)
    if not near and not remote_ok:
        return None
    first = 0                                     # his first-choice roles lead (1.5.0): 6 for the first, 4, 2
    for k, p in enumerate(cfg.get("priority") or []):
        if re.search(rf"\b{re.escape(_flat(p))}\b", title) or (fde and "forward deployed" in _flat(p)):
            first = max(first, 6 - 2 * k)
    years = asks_years(job["text"])
    have = cfg.get("experience_years") or 0
    stretch = bool(have and years and years - have >= 2)
    return {**job, "roles": roles, "skills": skills, "near": near, "first": first, "years": years, "stretch": stretch,
            "score": 3 * bool(roles) + first + len(skills) + 2 * bool(near) + (job["at"] or 0) / 1e10}


def stretch_note(j: dict) -> str:
    """" · stretch: asks 5+ years" for a job above his years, else ""."""
    return f" · stretch: asks {j['years']}+ years" if j.get("stretch") else ""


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
                f"   {where}" + (f" · {j['salary']}" if j["salary"] else "") + stretch_note(j)
                + (f" · {ago(now - j['at'])}" if j["at"] else ""),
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
