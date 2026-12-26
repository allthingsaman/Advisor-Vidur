"""What his chat with Vidur can change and run (1.15.0, his words, 9 Dec 2026: "you should give me all the access, all
the functionality to setting or modifying the features Vidur provide via the Telegram chat bot as well. I don't want
to hear or see the necessary tool not have problem"; "suppose 3 post is set for a day, but what if I want another one
for that day?").

- Make now (`make_now`): a news post on a topic he names, a meme on it, or a GIF meme Reel, for one of his Instagram
  accounts, on top of the day's plan. It comes to his chat as the real card and waits for his tap (or goes out at the
  time he named, unless he taps Skip). A Reel goes out an hour later, or at the time he named, unless he
  taps ✖ Skip (1.21.0; until then it waited for ✅ Approve).
- His settings (`change`, `undo`, `shown`): what he changes in the chat is kept in settings-chat.json next to
  vidur.yaml, so his own file and its notes stay as they are; settings.load reads it over vidur.yaml. Each change
  keeps its old value, so "undo" brings it back. Only the settings in ALLOWED can change. Since 1.16.0 (his words,
  9 Dec 2026: "the LinkedIn tab rule can't be changed from the chat, I don't like this rule"; "I want Vidur server to
  control with that, the whole Vidur") that includes the AI models (each role's service and model, checked before it
  is kept) and LinkedIn's tap rule (linkedin.needs_tap: false lets the daily post go out by itself at its time unless
  he taps Skip; code posts it, never the AI). Never the keys, the limits of the free services or Hermes' own
  settings: the server itself is reached with Hermes' terminal tool, one command at a time on his tap.
- The timed jobs (`jobs`, `job`): pause, resume, run now, or move a daily job to another time, through Hermes' own
  `hermes cron` (its jobs.json is never edited by hand).
- Vidur's own commands (`run_command`): the same `python -m vidur …` Claude runs over SSH, the safe ones, so a request
  with no tool of its own still gets its answer.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path

from . import settings as settings_mod

OVERLAY = "settings-chat.json"
HISTORY = 50                       # changes kept for undo

# The settings his chat may change: a pattern (* = one name, like an account) and what it is, for the AI and for him.
ALLOWED = (
    ("instagram.posts.accounts.*.times", "the account's news post times each day, like [\"10:00\", \"15:00\", "
                                         "\"20:00\"]; one more time = one more post a day"),
    ("instagram.posts.accounts.*.on", "news posts on that account, on (true) or off (false)"),
    ("instagram.posts.accounts.*.topic", "what that account's news posts are about"),
    ("instagram.posts.accounts.*.searches", "the news searches that find that account's stories"),
    ("instagram.posts.accounts.*.hashtags", "the hashtags under that account's posts"),
    ("instagram.posts.preview_minutes", "how many minutes before a news post its preview card comes"),
    ("instagram.memes.on", "all memes, on or off"),
    ("instagram.memes.accounts.*.on", "memes on that account, on or off"),
    ("instagram.memes.accounts.*.niche", "what that account's memes are about"),
    ("instagram.memes.times", "the meme times of the first account each day (the second one goes 30 minutes later)"),
    ("instagram.memes.per_day", "memes a day per account"),
    ("instagram.memes.reels_per_day", "GIF meme Reels a day per account (0 turns them off)"),
    ("instagram.memes.reel_time", "the time of the day's GIF meme Reel"),
    ("instagram.memes.preview_minutes", "how many minutes before a meme its preview card comes"),
    ("instagram.memes.experiments.on", "the daily experiment memes (a new style, learned from memes working out "
                                       "there; he rates each), on or off"),
    ("instagram.memes.experiments.per_day", "experiment memes a day per page (0 to 2; 0 turns them off)"),
    ("instagram.memes.experiments.time", "the time of the first page's experiment meme (the next page 30 minutes "
                                         "later)"),
    ("instagram.memes.watch", "the Instagram meme pages Vidur watches for proven ideas"),
    ("instagram.autodm_defaults.*", "an auto-DM's default texts and limits"),
    ("scout.*.on", "a daily watch (clips, news, jobs, repos), on or off"),
    ("scout.*.time", "a daily watch's time"),
    ("scout.*.top", "how many items a daily watch sends"),
    ("scout.clips.min_score", "the lowest score a Clip Scout video needs"),
    ("scout.news.topics", "the tech news topics"),
    ("scout.repos.pages", "the Instagram pages whose GitHub repos the repo watch reads"),
    ("scout.repos.trending", "the repo watch also reads GitHub's trending list, or not"),
    ("scout.repos.log_only", "the repo watch only writes its log (true) or also sends him its finds (false)"),
    ("scout.jobs.roles", "the job roles the job watch looks for"),
    ("scout.jobs.skills", "his skills for the job watch"),
    ("scout.jobs.places", "where the jobs may be (remote, cities)"),
    ("scout.jobs.priority", "the job roles that come first"),
    ("youtube_replies.on", "replies to comments on his YouTube videos, on or off"),
    ("youtube_replies.max_per_hour", "comment replies an hour at most"),
    ("youtube_replies.max_per_day", "comment replies a day at most"),
    ("youtube_replies.delay_minutes", "how long after a comment its reply goes, like [10, 60] minutes"),
    ("instagram_replies.on", "replies to comments on his whole Instagram accounts (after the auto-DMs), on or off"),
    ("instagram_replies.max_per_hour", "Instagram comment replies an hour at most"),
    ("instagram_replies.max_per_day", "Instagram comment replies a day at most"),
    ("instagram_replies.delay_minutes", "how long after an Instagram comment its reply goes, like [10, 60] minutes"),
    ("instagram_replies.post_days", "posts this many days old get replies (7 by his word)"),
    ("linkedin.daily_time", "the time of the daily LinkedIn card"),
    ("linkedin.when_no_work", "on a day with no new work: ask (send him a question) or news (a take on tech news)"),
    ("linkedin.needs_tap", "LinkedIn's tap rule: true (the default) = the daily LinkedIn post goes out only when he "
                           "taps Post; false = it goes out by itself linkedin.auto_minutes after its card, unless he "
                           "taps Skip"),
    ("linkedin.auto_minutes", "with linkedin.needs_tap false: how many minutes after the daily LinkedIn card it goes "
                              "out by itself (5 to 180)"),
    ("ai.writer", "the AI that writes posts, captions and drafts: {\"service\": groq, gemini or nvidia, \"model\": "
                  "its name} (optional \"spare\": the role that answers when it can't, \"reasoning\" for groq and gemini)"),
    ("ai.checker", "the AI that checks facts and words: {\"service\", \"model\"}"),
    ("ai.backup", "the AI that answers when another can't: {\"service\", \"model\"}"),
    ("ai.news_writer", "the AI that writes the Instagram news posts and sorts the trends: {\"service\", \"model\", "
                       "\"spare\"}"),
    ("ai.advisor", "the AI behind the brief's advice lines: {\"service\", \"model\"}"),
    ("ai.looker", "the AI that looks at pictures (Instagram cards, memes): {\"service\": gemini or nvidia, \"model\", "
                  "\"spare\"}"),
    ("ai.looker_second", "the second AI that looks at every finished news card: {\"service\", \"model\", \"spare\"}"),
    ("ai.meme_writer", "the AI that writes memes: {\"service\", \"model\", \"spare\"}"),
    ("ai.meme_backup", "the AI that writes memes when the meme writer can't (its \"spare\"): {\"service\", \"model\"}"),
    ("ai.meme_judge", "the AI that judges memes: {\"service\", \"model\", \"spare\"}"),
    ("ai.meme_spare", "the last AI that checks memes' facts, when the judge and the writer can't: {\"service\", \"model\"}"),
    ("alerts.max_items", "how many items a hot alert carries"),
    ("alerts.kinds.*", "a kind of hot alert (rising, news), on or off"),
    ("hours.sleep", "his sleep hours, when Vidur sends nothing, like \"22:00-06:00\""),
    ("owner.call_me", "what Vidur calls him"),
    ("owner.address", "how Vidur addresses him in Hindi (tum or aap)"),
    ("owner.bluntness", "how blunt Vidur is"),
    ("publish.signature", "the line at the end of every post Vidur writes"),
    ("content.ideas_per_week.*", "how many video ideas a week (shorts, long)"),
)

TIME = re.compile(r"^([01]?\d|2[0-3]):[0-5]\d$")


class ChatError(Exception):
    """A change or a run that can't be done: the message says why, in plain words for him."""


# --- his settings -----------------------------------------------------------------------------------------------

def _match(pattern: str, dotted: str) -> bool:
    a, b = pattern.split("."), dotted.split(".")
    if pattern.endswith(".*"):
        return len(b) >= len(a) and all(x in ("*", y) for x, y in zip(a, b))
    return len(a) == len(b) and all(x in ("*", y) for x, y in zip(a, b))


def allowed(dotted: str) -> str:
    """What the setting is, when his chat may change it; '' when it may not."""
    for pattern, what in ALLOWED:
        if _match(pattern, dotted):
            return what
    return ""


def _overlay_path(home) -> Path:
    return Path(home) / OVERLAY


def read_overlay(home) -> dict:
    try:
        data = json.loads(_overlay_path(home).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _write_overlay(home, data: dict) -> None:
    path = _overlay_path(home)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.chmod(tmp, 0o600)
    tmp.replace(path)


def _get(data: dict, dotted: str, missing=None):
    v = data
    for part in dotted.split("."):
        if not isinstance(v, dict) or part not in v:
            return missing
        v = v[part]
    return v


def _set(data: dict, dotted: str, value) -> None:
    parts = dotted.split(".")
    v = data
    for part in parts[:-1]:
        if not isinstance(v.get(part), dict):
            v[part] = {}
        v = v[part]
    v[parts[-1]] = value


def apply(data: dict, values: dict) -> dict:
    """The settings data with his chat's values on top (for settings.load)."""
    out = json.loads(json.dumps(data))
    for dotted, value in (values or {}).items():
        _set(out, dotted, value)
    return out


_GONE = object()


def _value(raw, old):
    """His value in the type of the old one: "true"/"on" → True, "5" → 5, "10:00, 15:00" → a list."""
    if isinstance(raw, str):
        text = raw.strip()
        if isinstance(old, bool) or text.lower() in ("true", "false", "on", "off", "yes", "no"):
            low = text.lower()
            if low in ("true", "on", "yes"):
                return True
            if low in ("false", "off", "no"):
                return False
        if isinstance(old, list) or text.startswith("["):
            try:
                got = json.loads(text)
                if isinstance(got, list):
                    return got
            except ValueError:
                pass
            return [x.strip().strip('"\'') for x in text.strip("[]").split(",") if x.strip()]
        if isinstance(old, int) and not isinstance(old, bool) and re.fullmatch(r"-?\d+", text):
            return int(text)
        if isinstance(old, float) and re.fullmatch(r"-?\d+(\.\d+)?", text):
            return float(text)
        return text
    return raw


def _times_ok(dotted: str, value) -> str:
    if dotted.endswith(".times") or dotted.endswith("reel_time") or dotted.endswith(".time") or \
            dotted.endswith("daily_time"):
        items = value if isinstance(value, list) else [value]
        bad = [str(x) for x in items if not TIME.match(str(x).strip())]
        if bad:
            return f"{', '.join(bad)} is not a time like 20:30"
        if isinstance(value, list) and len(set(value)) != len(value):
            return "the same time twice"
    return ""


MODEL_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/@+-]{0,99}")
AI_EXAMPLE = '{"service": "gemini", "model": "gemini-3.5-flash"}'


def _ai_role(dotted: str, raw, old: dict) -> dict:
    """His new AI for one role (ai.writer, ai.meme_judge …), checked before it is kept (1.16.0): a service Vidur has
    keys for and a model name; "spare" (another role that answers when this one can't), "reasoning" (groq and gemini) and
    "room" (the least room to answer, for a model that reasons first) when he gives them. What he doesn't give is kept from the role as it is now, except the old model's reasoning.
    Never a key or a limit. Raises ChatError."""
    role = dotted.split(".", 1)[1]
    value = raw
    if isinstance(raw, str):
        try:
            value = json.loads(raw)
        except ValueError:
            value = None
    if not isinstance(value, dict):
        raise ChatError(f"'{dotted}' takes the service and the model together, like {AI_EXAMPLE}.")
    extra = sorted(set(value) - {"service", "model", "spare", "reasoning", "room"})
    if extra:
        raise ChatError(f"'{dotted}' takes only service, model, spare, reasoning and room, not {', '.join(extra)}. Keys "
                        "and service limits can't be set from the chat.")
    service = str(value.get("service") or "").strip().lower()
    if service not in settings_mod.AI_SERVICES:
        raise ChatError(f"The service must be one of {', '.join(settings_mod.AI_SERVICES)} (the ones Vidur has keys "
                        f"for), not '{value.get('service') or ''}'.")
    model = str(value.get("model") or "").strip()
    if not MODEL_NAME.fullmatch(model):
        raise ChatError("The model needs its exact name, like gemini-3.5-flash or openai/gpt-oss-120b.")
    new = {**(old or {}), "service": service, "model": model}
    if "spare" in value:
        spare = value["spare"]
        if spare is not None and not settings_mod.spare_ok(role, spare):
            raise ChatError(f"The spare must be another AI role, or a list of them "
                            f"({', '.join(r for r in settings_mod.AI_ROLES if r != role)}), or null for none.")
        new["spare"] = spare
    reasoning = value.get("reasoning")
    if reasoning is not None:
        levels = settings_mod.REASONING.get(service, ())
        if str(reasoning).lower() not in levels:
            raise ChatError(f"reasoning for {service} models is one of {', '.join(levels)}." if levels else
                            "reasoning is only for groq and gemini models.")
        new["reasoning"] = str(reasoning).lower()
    elif (old or {}).get("reasoning") and (service, model) != (old.get("service"), old.get("model")):
        new["reasoning"] = None                  # the old model's reasoning effort doesn't carry to another model
    if "room" in value:                          # the least room to answer, for a model that reasons first (VD-001)
        got = value["room"]
        if got is not None and (not isinstance(got, int) or isinstance(got, bool) or not 0 <= got <= 32000):
            raise ChatError("room is a whole number of tokens, 0 to 32000, or null for none.")
        new["room"] = got
    elif (old or {}).get("room") and (service, model) != (old.get("service"), old.get("model")):
        new["room"] = None                       # like reasoning: the old model's room doesn't carry to another model
    return new


def change(settings, home, dotted: str, raw, now: int | None = None, why: str = "") -> dict:
    """Set one of his settings from the chat. Returns {"setting", "what", "old", "new"}. Raises ChatError."""
    dotted = str(dotted or "").strip().strip(".")
    what = allowed(dotted)
    if not what:
        raise ChatError(f"'{dotted}' can't be changed from the chat (only Vidur's own settings can: post and meme "
                        "times and counts, accounts on or off, the watches, replies, alerts, his name and signature, "
                        "the AI models, LinkedIn's tap rule). Keys, service limits and Hermes' own settings stay as "
                        "they are; the server itself is reached with the terminal tool, one command at a time on his "
                        "tap.")
    data = settings.data
    old = _get(data, dotted, _GONE)
    if dotted.startswith("ai."):
        new = _ai_role(dotted, raw, old if isinstance(old, dict) else {})
    else:
        new = _plain_value(dotted, raw, old)
    over = read_overlay(home)
    values = dict(over.get("values") or {})
    values[dotted] = new
    base = settings_mod.read_file(settings.path) if settings.path else {}
    problems = settings_mod.check(settings_mod.merged(apply(base, values)))
    if problems:
        raise ChatError("That would break Vidur's settings: " + "; ".join(problems[:3]))
    history = list(over.get("history") or [])
    history.append({"setting": dotted, "old": None if old is _GONE else old, "was_set": dotted in (over.get("values")
                    or {}), "chat_old": (over.get("values") or {}).get(dotted), "new": new,
                    "at": int(now or time.time()), "why": str(why or "")[:200]})
    _write_overlay(home, {"values": values, "history": history[-HISTORY:]})
    return {"setting": dotted, "what": what, "old": None if old is _GONE else old, "new": new}


def _plain_value(dotted: str, raw, old):
    """His value for a setting that is one value (a time, a list, a number, on or off), in the old one's type."""
    if isinstance(old, dict):
        raise ChatError(f"'{dotted}' is a group of settings: name the one inside it to change "
                        f"({', '.join(sorted(old)[:12])}).")
    new = _value(raw, None if old is _GONE else old)
    if dotted.endswith(".times") and isinstance(new, list):
        new = sorted({str(x).strip().zfill(5) for x in new})
    bad = _times_ok(dotted, new)
    if bad:
        raise ChatError(f"That can't be set: {bad}.")
    if old is not _GONE and old is not None and not isinstance(new, type(old)) and not (
            isinstance(old, (int, float)) and isinstance(new, (int, float)) and not isinstance(new, bool)):
        raise ChatError(f"'{dotted}' takes {type(old).__name__} values (it is {json.dumps(old, ensure_ascii=False)} "
                        f"now), not {json.dumps(new, ensure_ascii=False)}.")
    return new


def undo(settings, home) -> dict:
    """Take back the last change made in the chat. Returns that change. Raises ChatError."""
    over = read_overlay(home)
    history = list(over.get("history") or [])
    if not history:
        raise ChatError("No change made in the chat is left to undo.")
    last = history.pop()
    values = dict(over.get("values") or {})
    if last.get("was_set"):
        values[last["setting"]] = last.get("chat_old")
    else:
        values.pop(last["setting"], None)
    _write_overlay(home, {"values": values, "history": history})
    return last


def shown(settings, home, dotted: str = "") -> list[str]:
    """Lines for him: one setting's value, a group's values, or his chat changes and what can change."""
    dotted = str(dotted or "").strip().strip(".")
    if dotted:
        v = settings.get(dotted)
        if v is None:
            return [f"There is no setting '{dotted}'."]
        if isinstance(v, dict) and allowed(dotted):          # an AI role: its service and model, as one value
            return [f"{dotted} = {json.dumps(v, ensure_ascii=False)[:400]}"]
        if isinstance(v, dict):
            return [f"{dotted}.{k} = {json.dumps(x, ensure_ascii=False)[:200]}" for k, x in v.items()
                    if allowed(f"{dotted}.{k}") or isinstance(x, dict)]
        return [f"{dotted} = {json.dumps(v, ensure_ascii=False)[:400]}" +
                ("" if allowed(dotted) else " (can't be changed from the chat)")]
    over = read_overlay(home)
    out = [f"Changed in the chat: {k} = {json.dumps(v, ensure_ascii=False)[:200]}"
           for k, v in (over.get("values") or {}).items()] or ["Nothing changed in the chat yet."]
    return out + ["Can change: " + "; ".join(f"{p} ({w})" for p, w in ALLOWED)]


# --- the timed jobs -------------------------------------------------------------------------------------------

JOB_NAMES = {               # what he may call a job -> its Hermes name
    "brief": "vidur-brief", "morning brief": "vidur-brief", "daily": "vidur-daily", "daily report": "vidur-daily",
    "report": "vidur-daily", "alerts": "vidur-alerts", "hot alerts": "vidur-alerts", "week": "vidur-week",
    "weekly plan": "vidur-week", "review": "vidur-review", "sunday review": "vidur-review",
    "health": "vidur-health", "health card": "vidur-health", "videocheck": "vidur-videocheck",
    "video check": "vidur-videocheck", "publish": "vidur-publish", "posting": "vidur-publish",
    "memes": "vidur-memes", "scout": "vidur-scout", "watches": "vidur-scout", "social": "vidur-social",
    "instagram posts": "vidur-social", "autodm": "vidur-autodm", "auto dm": "vidur-autodm",
    "ytreplies": "vidur-ytreplies", "youtube replies": "vidur-ytreplies", "comment replies": "vidur-ytreplies",
    "collect": "vidur-collect", "night": "vidur-night", "night report": "vidur-night", "night learning": "vidur-night",
    "learning": "vidur-night", "repos": "vidur-repos", "repo watch": "vidur-repos",
}


def _hermes_home() -> Path:
    return Path(os.environ.get("HERMES_HOME") or Path.home() / ".hermes")


def jobs(path: Path | None = None) -> list[dict]:
    """Vidur's timed jobs in Hermes: name, id, schedule, on."""
    path = path or _hermes_home() / "cron" / "jobs.json"
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    rows = data.get("jobs", data) if isinstance(data, dict) else data
    out = []
    for j in rows if isinstance(rows, list) else []:
        if not isinstance(j, dict) or not str(j.get("name") or "").startswith("vidur-"):
            continue
        sch = j.get("schedule") or {}
        out.append({"name": j["name"], "id": str(j.get("id") or ""), "schedule": sch.get("expr") or sch.get("display")
                    or "", "on": j.get("enabled", True) is not False and not j.get("paused")})
    return out


def _which_job(name: str, rows: list[dict]) -> dict:
    key = " ".join(str(name or "").lower().replace("_", " ").replace("-", " ").split())
    want = JOB_NAMES.get(key) or ("vidur-" + key.replace("vidur ", "").replace(" ", "")) if key else ""
    for j in rows:
        if j["name"] == want:
            return j
    raise ChatError(f"No timed job called '{name}'. Vidur's jobs: {', '.join(j['name'][6:] for j in rows)}.")


def _hermes(args: list[str], runner=None) -> str:
    exe = shutil.which("hermes") or str(Path.home() / ".local" / "bin" / "hermes")
    run = runner or (lambda a: subprocess.run(a, capture_output=True, text=True, timeout=60))
    r = run([exe, "cron", *args])
    if getattr(r, "returncode", 0) != 0:
        raise ChatError(f"Hermes said: {(r.stderr or r.stdout or '').strip()[:200]}")
    return (r.stdout or "").strip()


def _at_time(expr: str, hhmm: str) -> str:
    """A daily job's cron schedule moved to another time ("0 7 * * *" at 08:30 -> "30 8 * * *")."""
    parts = expr.split()
    if len(parts) != 5 or not parts[0].isdigit() or not parts[1].isdigit():
        raise ChatError("That job runs more than once a day, not at one time: it can be paused, resumed or run now, "
                        "not moved.")
    h, m = hhmm.split(":")
    return " ".join([str(int(m)), str(int(h))] + parts[2:])


def job(action: str, name: str, at: str = "", runner=None, path: Path | None = None) -> str:
    """Pause, resume, run now or move one of Vidur's timed jobs. Returns a line for him. Raises ChatError."""
    rows = jobs(path)
    if action == "list":
        return "\n".join(f"{j['name'][6:]}: {j['schedule']} ({'on' if j['on'] else 'paused'})" for j in rows) or \
            "No timed jobs found."
    j = _which_job(name, rows)
    short = j["name"][6:]
    if action == "pause":
        _hermes(["pause", j["id"]], runner)
        return f"Paused '{short}': it won't run until you say resume."
    if action == "resume":
        _hermes(["resume", j["id"]], runner)
        return f"'{short}' runs again ({j['schedule']})."
    if action == "run":
        _hermes(["run", j["id"]], runner)
        return f"'{short}' runs now (within a minute); its message comes as usual."
    if action == "time":
        hhmm = _clock(at)
        if not hhmm:
            raise ChatError(f"'{at}' is not a time like 8:30 or 8:30pm.")
        new = _at_time(j["schedule"], hhmm)
        _hermes(["edit", j["id"], "--schedule", new], runner)
        return f"'{short}' now runs at {hhmm} (it was '{j['schedule']}')."
    raise ChatError(f"'{action}' is not something a job can do: list, pause, resume, run or time.")


def _clock(text: str) -> str:
    """'8pm', '8:30 pm', '20:30' -> '20:30'; '' when it isn't a time."""
    m = re.fullmatch(r"\s*(\d{1,2})(?:[:.](\d{2}))?\s*(am|pm)?\s*", str(text or "").lower())
    if not m:
        return ""
    h, mi, half = int(m.group(1)), int(m.group(2) or 0), m.group(3)
    if half == "pm" and h < 12:
        h += 12
    if half == "am" and h == 12:
        h = 0
    return f"{h:02d}:{mi:02d}" if h < 24 and mi < 60 else ""


# --- Vidur's own commands ----------------------------------------------------------------------------------------

SAFE = frozenset("""status check brief ideas numbers alerts voice title daily score monetise goals goal review timing
audit comments hitrate learned rule scout memes ytreplies igreplies important watch week pack calls repos""".split())
NOT_THESE = (                       # parts of a safe command that stay with Claude Code (heavy, or long AI work)
    ("memes", ("trial", "experiment", "night learn", "warm", "library files", "library card", "library recard", "library embed", "library export",
               "library spots", "library list")),
    ("repos", ("night", "done", "log")),
)
COMMAND_SECONDS = 240


def run_command(words: str, runner=None, root: Path | None = None) -> str:
    """Run one of Vidur's own commands (python -m vidur …) and return what it printed (the end of it when long)."""
    try:
        parts = shlex.split(str(words or ""))
    except ValueError as e:
        raise ChatError(f"That command can't be read: {e}.") from None
    if parts and parts[0] in ("vidur", "python", "python3", "-m"):
        parts = [p for p in parts if p not in ("vidur", "python", "python3", "-m")]
    if not parts or parts[0] not in SAFE:
        raise ChatError(f"'{parts[0] if parts else words}' is not one of Vidur's commands the chat can run. "
                        f"They are: {', '.join(sorted(SAFE))}.")
    if any(p.startswith("--home") for p in parts):
        raise ChatError("The chat can't point a command at another folder.")
    rest = " ".join(parts[1:])
    for cmd, no in NOT_THESE:
        if parts[0] == cmd and any(rest == x or rest.startswith(x + " ") for x in no):
            raise ChatError(f"'{parts[0]} {rest}' is heavy work that Claude Code runs on the laptop, not from the chat.")
    root = root or Path(__file__).resolve().parent.parent
    exe = "/usr/bin/python3" if Path("/usr/bin/python3").exists() else sys.executable
    run = runner or (lambda a: subprocess.run(a, capture_output=True, text=True, timeout=COMMAND_SECONDS, cwd=str(root)))
    try:
        r = run([exe, "-m", "vidur", *parts])
    except subprocess.TimeoutExpired:
        raise ChatError(f"'{' '.join(parts)}' took longer than {COMMAND_SECONDS // 60} minutes and was stopped.") from None
    text = ((r.stdout or "") + ("\n" + r.stderr if getattr(r, "returncode", 0) and r.stderr else "")).strip()
    return text[-3500:] if text else "(it printed nothing)"


# --- make now -----------------------------------------------------------------------------------------------------

def which_account(settings, conn, name: str) -> str:
    """The account he named (its slug, its @name or its words, like 'Gaming Things'). Raises ChatError."""
    from .publish import igpost
    set_ = igpost.accounts_set(settings)
    key = re.sub(r"[^a-z0-9]", "", str(name or "").lower())
    if not key:
        raise ChatError("Which account: " + ", ".join(igpost.account_name(settings, conn, s) for s in set_) + "?")
    for slug in set_:
        names = {re.sub(r"[^a-z0-9]", "", slug.lower()),
                 re.sub(r"[^a-z0-9]", "", igpost.account_name(settings, conn, slug).lower())}
        if key in names or any(key in n or n in key for n in names if len(n) > 4):
            return slug
    raise ChatError(f"No Instagram account '{name}'. They are: "
                    + ", ".join(igpost.account_name(settings, conn, s) for s in set_) + ".")


def when(settings, at: str, now: int) -> int | None:
    """The time he named, today (tomorrow when it has passed); None when he named none."""
    hhmm = _clock(at) if at else ""
    if at and not hhmm:
        raise ChatError(f"'{at}' is not a time like 8pm or 20:30.")
    if not hhmm:
        return None
    h, m = map(int, hhmm.split(":"))
    day = dt.datetime.fromtimestamp(now, settings.tz)
    t = day.replace(hour=h, minute=m, second=0, microsecond=0)
    if t.timestamp() <= now + 5 * 60:
        t += dt.timedelta(days=1)
    return int(t.timestamp())


BELOW = " It is below the usual bar of your best-rated memes: the best of what was written."


def _below(conn, table: str, key: str, value: int) -> bool:
    row = conn.execute(f"SELECT made FROM {table} WHERE {key} = ?", (value,)).fetchone()
    try:
        made = json.loads((row["made"] if row else None) or "{}")
    except ValueError:
        return False
    return bool((made.get("meme") or {}).get("below_bar") or made.get("below_bar"))


def make_now(settings, conn, home, pool, kind: str, account: str, topic: str = "", at: str = "",
             now: int | None = None, send=None) -> str:
    """Make a post, a meme or a GIF meme Reel now, on his topic, and send its card to his chat. Returns a line for
    him. Raises ChatError."""
    from .publish import igpost, memes
    now = int(now or time.time())
    kind = str(kind or "post").lower().strip()
    slug = which_account(settings, conn, account)
    slot = when(settings, at, now)
    wait = slot is None
    slot = slot or now + 3600
    topic = " ".join(str(topic or "").split())[:300]
    try:
        if kind in ("post", "news", "news post", "carousel"):
            did = igpost.make(settings, conn, home, pool, slug, slot, now, topic=topic, wait=wait)
        elif kind in ("meme", "memes"):
            did = memes.make(settings, conn, home, pool, slug, slot, now, topic=topic, wait=wait)
        elif kind in ("reel", "gif", "gif meme", "gif reel"):
            from .publish import reels
            rid = memes.make_reel(settings, conn, home, pool, slug, now, topic=topic, post_at=None if wait else slot)
            at = (reels.get(conn, rid) or {}).get("post_at")
            return (f"The GIF meme Reel #{rid} for {igpost.account_name(settings, conn, slug)} is in your chat and "
                    f"goes out{' at ' + igpost._clock(settings, at) if at else ''} unless you tap ✖ Skip (▶ Post now "
                    "puts it out at once)." + (BELOW if _below(conn, "reels", "id", rid) else ""))
        else:
            raise ChatError(f"'{kind}' is not something Vidur makes: post, meme or reel.")
    except igpost.SkipSlot as e:
        raise ChatError(f"No {kind} could be made: {e}.") from None
    left = (send or igpost.send_preview)(settings, conn, home, did)
    name = igpost.account_name(settings, conn, slug)
    note = BELOW if kind.startswith("meme") and _below(conn, "ig_posts", "draft_id", did) else ""
    if left:                        # the card couldn't go with its buttons: the text goes back to the chat
        return left
    if wait:
        return f"{kind.capitalize()} #{did} for {name} is in your chat: tap Post to put it out, or Skip.{note}"
    return (f"{kind.capitalize()} #{did} for {name} is in your chat and goes out at "
            f"{igpost._clock(settings, slot)} unless you tap Skip.{note}")


def tell(settings, text: str) -> None:
    """A line to his chat (when something he asked for in the chat failed in the background)."""
    from . import buttons, keys
    from .publish import telegram
    try:
        chat = buttons.home_chat(settings)
        if chat:
            telegram.send(telegram.token(settings), chat, keys.scrub(text)[:3500])
    except Exception:                                    # nothing more can be done from here
        pass


def start_make(kind: str, account: str, topic: str, at: str = "", root: Path | None = None, starter=None) -> None:
    """Start making it in the background (a meme takes a few minutes; the chat tool must answer at once). The card,
    or the reason it failed, comes to his chat by itself."""
    root = root or Path(__file__).resolve().parent.parent
    exe = "/usr/bin/python3" if Path("/usr/bin/python3").exists() else sys.executable
    args = [exe, "-m", "vidur", "make", kind, account, *str(topic or "").split()] + (["--at", at] if at else []) + \
        ["--tell"]
    from . import paths
    log = paths.home() / "out" / "make.log"
    if starter is not None:
        starter(args)
        return
    log.parent.mkdir(parents=True, exist_ok=True)
    with open(log, "a", encoding="utf-8") as f:
        f.write(f"\n--- {time.strftime('%Y-%m-%d %H:%M')} {' '.join(args[3:])}\n")
        f.flush()
        subprocess.Popen(args, cwd=str(root), stdout=f, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                         start_new_session=True)
