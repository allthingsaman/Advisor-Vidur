"""The key pool: finds the owner's keys, uses the main one and falls to the next only when it can't answer,
counts what each used today,
and makes sure no key is ever printed.

Keys come from the environment (on the server, Hermes' own .env) and from one key file.
A key's value lives only inside a Key object; its name is all that is ever shown or stored.
"""
from __future__ import annotations

import datetime as dt
import os
import re
import sqlite3
import time
from pathlib import Path
from zoneinfo import ZoneInfo

# Where each service's free daily limit starts again. Others count by the UTC day.
RESET_ZONE = {"youtube": "America/Los_Angeles", "gemini": "America/Los_Angeles"}

# Key names that say which service they belong to. A number at the end means one more key of the same kind.
NAMED = [
    (re.compile(r"^GROQ_API_KEY(_\d+)?$"), "groq"),
    (re.compile(r"^(GEMINI|GOOGLE)_API_KEY(_\d+)?$"), "gemini"),
    (re.compile(r"^YOUTUBE_API_KEY(_\d+)?$"), "youtube"),
    (re.compile(r"^NVIDIA_API_KEY(_\d+)?$"), "nvidia"),
]
# Keys with a plain name (API_KEY_1 …) are told apart by how the key itself starts.
BY_SHAPE = [("gsk_", "groq"), ("AIza", "gemini"), ("AQ.", "gemini")]

_secrets: set[str] = set()


def scrub(text) -> str:
    """Replace every known key inside a text with ***. Used on anything that could be shown or stored."""
    text = str(text)
    for s in sorted(_secrets, key=len, reverse=True):
        text = text.replace(s, "***")
    return text


def hide(secret: str) -> None:
    """Remember a secret that is not a Key (a sign-in pass, a client secret), so scrub() removes it everywhere."""
    if secret and len(secret) >= 8:
        _secrets.add(secret)


class Key:
    """One key. Printing it, or putting it in an error, shows only its name."""
    __slots__ = ("name", "service", "_secret")

    def __init__(self, name: str, service: str, secret: str):
        self.name, self.service, self._secret = name, service, secret
        if len(secret) >= 8:
            _secrets.add(secret)

    def reveal(self) -> str:
        """The key itself. Only for the header of a web call."""
        return self._secret

    def __repr__(self) -> str:
        return f"<Key {self.service}:{self.name}>"

    __str__ = __repr__


class NoKey(Exception):
    """No key of this service can be used right now. The message says why, in plain words."""


def read_env_file(path: str | Path) -> dict[str, str]:
    """Read NAME=value lines. A missing file is simply no keys."""
    out: dict[str, str] = {}
    try:
        lines = Path(path).expanduser().read_text(encoding="utf-8").splitlines()
    except OSError:
        return out
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, value = line.split("=", 1)
        name = name.strip().removeprefix("export ").strip()
        value = value.strip().strip("\"'")
        if name and value:
            out[name] = value
    return out


def find_keys(env: dict[str, str]) -> list[Key]:
    """Pick the keys Vidur's own code uses (Groq, Gemini, YouTube) out of everything in the environment."""
    found = []
    for name in sorted(env, key=_natural):
        value = env[name].strip()
        if not value:
            continue
        service = next((s for rx, s in NAMED if rx.match(name)), None)
        if service is None and re.match(r"^API_KEY_\d+$", name):
            service = next((s for start, s in BY_SHAPE if value.startswith(start)), None)
        if service:
            found.append(Key(name, service, value))
    seen, unique = set(), []
    for k in found:                      # the same key under two names counts once
        if (k.service, k.reveal()) not in seen:
            seen.add((k.service, k.reveal()))
            unique.append(k)
    return unique


def rank(name: str) -> int:
    """A key's place in the failover order: the number at the end of its name (GEMINI_API_KEY_3 is 3); a name with
    no number (GOOGLE_API_KEY, GROQ_API_KEY) is the main key and comes first."""
    m = re.search(r"_(\d+)$", name)
    return int(m.group(1)) if m else 0


def _natural(name: str):
    return [int(p) if p.isdigit() else p for p in re.split(r"(\d+)", name)]


def day_of(service: str, now: float) -> str:
    """The date of the service's current free-limit day."""
    zone = ZoneInfo(RESET_ZONE.get(service, "UTC"))
    return dt.datetime.fromtimestamp(now, zone).date().isoformat()


def seconds_to_reset(service: str, now: float) -> int:
    zone = ZoneInfo(RESET_ZONE.get(service, "UTC"))
    t = dt.datetime.fromtimestamp(now, zone)
    midnight = (t + dt.timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return max(60, int((midnight - t).total_seconds()))


MODEL_RESTS = "ai_model_rests"     # meta: {"service|key name|model": [until, why]} (17 Dec 2026)
# What one AI call came to (table ai_calls, VD-001, 22 Dec 2026): an answer, the service's limit, busy (a 5xx or a
# timeout), cut off (it ran out of room before the end), or anything else.
OUTCOMES = ("ok", "limited", "busy", "cut", "failed")
# The outcomes counted against a free day's calls. Google may count a busy reply too (developers report so; no
# official word), so it is counted, to be safe, until the counter's own numbers show otherwise.
COUNTED = ("ok", "busy", "cut")


class KeyPool:
    """Hands out the main key, and the next one only while the keys before it rest. With a database it remembers the day's use across runs.

    A key can also rest for one model only (17 Dec 2026): Gemini's free limits are per model (about 20 calls a day
    each), so a key that used up Gemini 4 Hydrogen's day can still serve Gemini 3.8 Flash and 3.5 Flash. Until then one
    model's limit rested the whole key, so on 16-17 Dec all 6 keys were resting for every model and the backup meme
    writer could not write: 7 memes and experiments did not go out."""

    def __init__(self, keys: list[Key], conn=None, limits: dict | None = None, clock=time.time):
        self.keys, self.conn, self.limits, self.clock = list(keys), conn, limits or {}, clock
        self._mem: dict[tuple, dict] = {}
        self._rests: dict[str, list] = {}
        self._calls: dict[tuple, dict] = {}

    @classmethod
    def from_env(cls, settings=None, conn=None, environ: dict | None = None, clock=time.time) -> "KeyPool":
        """Keys from the key file (if any), then the environment on top.

        The file is the first one named by: $VIDUR_KEYS_FILE, the setting keys.file, then Hermes' own .env.
        `environ` stands in for the real environment in tests; Hermes' .env is then left alone.
        """
        real = environ is None
        environ = dict(os.environ) if real else dict(environ)
        files = [environ.get("VIDUR_KEYS_FILE", ""), settings.get("keys.file", "") if settings else "",
                 "~/.hermes/.env" if real else ""]
        env: dict[str, str] = {}
        for f in files:
            if f:
                env = {**read_env_file(f), **env}
        env.update(environ)
        return cls(find_keys(env), conn, settings.get("limits", {}) if settings else {}, clock)

    def has(self, service: str) -> bool:
        return any(k.service == service for k in self.keys)

    def names(self, service: str | None = None) -> list[str]:
        return [k.name for k in self.keys if service in (None, k.service)]

    def services(self) -> dict[str, int]:
        out: dict[str, int] = {}
        for k in self.keys:
            out[k.service] = out.get(k.service, 0) + 1
        return out

    # --- the day's numbers -------------------------------------------------------------------------

    def _row(self, key: Key) -> dict:
        ident = (day_of(key.service, self.clock()), key.service, key.name)
        if self.conn is None:
            return self._mem.setdefault(ident, {"calls": 0, "tokens": 0, "units": 0, "errors": 0,
                                                "blocked_until": 0, "last_error": None})
        self.conn.execute("INSERT OR IGNORE INTO usage (day, service, key_name) VALUES (?, ?, ?)", ident)
        return dict(self.conn.execute(
            "SELECT calls, tokens, units, errors, blocked_until, last_error FROM usage "
            "WHERE day = ? AND service = ? AND key_name = ?", ident).fetchone())

    def _add(self, key: Key, **change) -> None:
        row = self._row(key)
        ident = (day_of(key.service, self.clock()), key.service, key.name)
        for name, value in change.items():
            row[name] = value if name in ("blocked_until", "last_error") else row[name] + value
        if self.conn is None:
            self._mem[ident] = row
        else:
            self.conn.execute(
                "UPDATE usage SET calls = ?, tokens = ?, units = ?, errors = ?, blocked_until = ?, last_error = ? "
                "WHERE day = ? AND service = ? AND key_name = ?",
                (row["calls"], row["tokens"], row["units"], row["errors"], row["blocked_until"], row["last_error"],
                 *ident))
            self.conn.commit()

    def _full(self, key: Key, row: dict) -> str | None:
        """Why this key can't be used now, or None when it can."""
        if row["blocked_until"] > self.clock():
            return row["last_error"] or "resting after an error"
        cap = self.limits.get(key.service) or {}
        if cap.get("calls_per_day") and row["calls"] >= cap["calls_per_day"]:
            return f"today's {cap['calls_per_day']} calls are used"
        if cap.get("units_per_day") and row["units"] >= cap["units_per_day"]:
            return f"today's {cap['units_per_day']} points are used"
        return None

    # --- one model's rest on one key (17 Dec 2026) --------------------------------------------------

    def _model_rests(self) -> dict:
        if self.conn is None:
            return self._rests
        from . import db                 # imported here: db reaches net, which must not wait on this module
        got = db.get_meta(self.conn, MODEL_RESTS) or {}
        return got if isinstance(got, dict) else {}

    def model_rest(self, key: Key, model: str | None) -> tuple[int, str] | None:
        """(until, why) while this key rests for this model, else None."""
        if not model:
            return None
        got = self._model_rests().get(f"{key.service}|{key.name}|{model}")
        if isinstance(got, list) and len(got) == 2 and int(got[0]) > self.clock():
            return int(got[0]), str(got[1])
        return None

    def block_model(self, key: Key, model: str, seconds: float, reason: str) -> None:
        """Rest this key for one model only: that model's limit. It counts as an error on the key (the health card
        shows it), and the key stays free for the service's other models."""
        now = self.clock()
        rests = {k: v for k, v in self._model_rests().items()
                 if isinstance(v, list) and len(v) == 2 and int(v[0]) > now}       # the old rests fall away
        rests[f"{key.service}|{key.name}|{model}"] = [int(now + seconds), scrub(reason)[:200]]
        if self.conn is None:
            self._rests = rests
        else:
            from . import db
            db.set_meta(self.conn, MODEL_RESTS, rests)
        self._add(key, errors=1, last_error=scrub(f"{model}: {reason}")[:200])

    def block_model_for_today(self, key: Key, model: str, reason: str) -> None:
        self.block_model(key, model, seconds_to_reset(key.service, self.clock()), reason)

    def models_resting(self, service: str) -> dict[str, int]:
        """model -> how many of this service's keys rest for it now."""
        out: dict[str, int] = {}
        names = {k.name for k in self.keys if k.service == service}
        for ident, v in self._model_rests().items():
            svc, name, model = (ident.split("|", 2) + ["", ""])[:3]
            if svc == service and name in names and isinstance(v, list) and len(v) == 2 and int(v[0]) > self.clock():
                out[model] = out.get(model, 0) + 1
        return out

    # --- every AI call by model and by step (VD-001, 22 Dec 2026) ----------------------------------------

    def note(self, key: Key, model: str, step: str, outcome: str, tokens: int = 0) -> None:
        """Count one AI call: the service's day, the model, the key, the step that asked (memewriter.pairwise …) and
        what it came to (OUTCOMES). Until 22 Dec 2026 calls were counted per key only, so nobody could see which step
        or model used up Gemini's free calls. A count never stops a call."""
        outcome = outcome if outcome in OUTCOMES else "failed"
        ident = (day_of(key.service, self.clock()), key.service, str(model or ""), key.name, str(step or "?")[:80])
        if self.conn is None:
            row = self._calls.setdefault(ident, dict.fromkeys(("calls", *OUTCOMES, "tokens"), 0))
            row["calls"] += 1
            row[outcome] += 1
            row["tokens"] += int(tokens or 0)
            return
        try:
            self.conn.execute("INSERT OR IGNORE INTO ai_calls (day, service, model, key_name, step) "
                              "VALUES (?, ?, ?, ?, ?)", ident)
            self.conn.execute(f"UPDATE ai_calls SET calls = calls + 1, {outcome} = {outcome} + 1, tokens = tokens + ? "
                              "WHERE day = ? AND service = ? AND model = ? AND key_name = ? AND step = ?",
                              (int(tokens or 0), *ident))
            self.conn.commit()
        except sqlite3.Error:
            pass

    def counted(self, service: str, model: str) -> dict[str, int]:
        """key name -> this model's calls today on that key that count against the free day (COUNTED)."""
        day = day_of(service, self.clock())
        if self.conn is None:
            out: dict[str, int] = {}
            for (d, svc, m, name, _), row in self._calls.items():
                if (d, svc, m) == (day, service, model):
                    out[name] = out.get(name, 0) + sum(row[x] for x in COUNTED)
            return out
        try:
            rows = self.conn.execute(f"SELECT key_name, SUM({' + '.join(COUNTED)}) FROM ai_calls "
                                     "WHERE day = ? AND service = ? AND model = ? GROUP BY key_name",
                                     (day, service, model)).fetchall()
        except sqlite3.Error:
            return {}
        return {r[0]: int(r[1] or 0) for r in rows}

    def left(self, service: str, model: str) -> int | None:
        """About how many calls this model has left today over the keys that can still serve it: the service's
        limits.<service>.calls_per_model_day for each such key, less what was counted on it. None when that number
        isn't set. Only an estimate: a key Google stops early rests at its first "limit" answer, as before."""
        per = (self.limits.get(service) or {}).get("calls_per_model_day")
        if not per:
            return None
        used = self.counted(service, model)
        total = 0
        for k in (k for k in self.keys if k.service == service):
            if self._full(k, self._row(k)) or self.model_rest(k, model):
                continue
            total += max(0, int(per) - used.get(k.name, 0))
        return total

    # --- what callers use --------------------------------------------------------------------------

    def pick(self, service: str, model: str | None = None) -> Key:
        """The first usable key of this service, main key first. Raises NoKey when none can be used.

        His rule (9 Dec 2026 night): the keys from his other accounts are a backup, never a way to raise a limit: "use
        all the keys in rotation, but don't use the one with higher limit. Only use the second one if one fully fails
        or fully exhaust." So the main key (a name with no number, or number 1) takes every call; the next key takes a
        call only while every key before it is resting (it hit its limit, or the service refused it). With `model`, a
        key resting for that model only is passed over too."""
        mine = sorted((k for k in self.keys if k.service == service), key=lambda k: (rank(k.name), self.keys.index(k)))
        if not mine:
            raise NoKey(f"no {service} key is set")
        ok, why = [], []
        for k in mine:
            row = self._row(k)
            reason = self._full(k, row)
            rest = self.model_rest(k, model)
            if reason:
                why.append(f"{k.name}: {reason}")
            elif rest:
                why.append(f"{k.name}: {rest[1]}")
            else:
                ok.append((row["calls"], row["units"], mine.index(k), k))
        if not ok:
            raise NoKey(f"no {service} key can be used right now" + (f" for {model}" if model else "")
                        + f" ({'; '.join(why)})")
        return ok[0][3]

    def soonest(self, service: str, model: str | None = None) -> float | None:
        """Seconds until the first resting key of this service (for this model, when given) may be used again, when
        every key only rests for a while (a per-minute limit), else None (no key, or a day's cap is used)."""
        waits = []
        for k in (k for k in self.keys if k.service == service):
            row = self._row(k)
            rest = self.model_rest(k, model)
            left = max(row["blocked_until"], rest[0] if rest else 0) - self.clock()
            if left <= 0:
                if self._full(k, row):
                    continue            # a day's cap: no wait helps
                return 0.0
            waits.append(left)
        return min(waits) if waits else None

    def used(self, key: Key, calls: int = 1, tokens: int = 0, units: int = 0) -> None:
        self._add(key, calls=calls, tokens=tokens, units=units)

    def block(self, key: Key, seconds: float, reason: str) -> None:
        """Rest this key for a while: it hit its limit, or the service refused it."""
        self._add(key, errors=1, blocked_until=int(self.clock() + seconds), last_error=scrub(reason)[:200])

    def block_for_today(self, key: Key, reason: str) -> None:
        self.block(key, seconds_to_reset(key.service, self.clock()), reason)

    def usage_today(self) -> list[dict]:
        """One line per service: keys, calls, tokens and points used in its current day, and its daily cap."""
        out = []
        for service, n in self.services().items():
            rows = [self._row(k) for k in self.keys if k.service == service]
            cap = self.limits.get(service) or {}
            out.append({
                "service": service, "keys": n,
                "calls": sum(r["calls"] for r in rows), "tokens": sum(r["tokens"] for r in rows),
                "units": sum(r["units"] for r in rows), "errors": sum(r["errors"] for r in rows),
                "resting": sum(1 for k, r in zip([k for k in self.keys if k.service == service], rows)
                               if self._full(k, r)),
                "calls_cap": cap.get("calls_per_day") and cap["calls_per_day"] * n,     # caps are per key
                "units_cap": cap.get("units_per_day") and cap["units_per_day"] * n,
            })
        if self.conn is not None:
            self.conn.commit()
        return out
