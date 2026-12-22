"""Every AI call by model and by step (VD-001, 22 Dec 2026): `python -m vidur calls [days]`.

The health check of 22 Dec 2026 found Gemini's free calls used up every morning, and the usage table could not say by
whom: it counts per key only. The key pool now counts each call in the table ai_calls (keys.KeyPool.note): the
service's own day, the model, the key, the step that asked (the calling function, like memewriter.pairwise) and what
it came to: ok, limit (the service said the limit was reached), busy (a 5xx or a timeout), cut (it ran out of room
before the end) or failed. This prints it, newest day first.
"""
from __future__ import annotations

import datetime as dt

from . import keys

OUT = ("ok", "limited", "busy", "cut", "failed")
WORD = {"ok": "ok", "limited": "limit", "busy": "busy", "cut": "cut off", "failed": "failed"}
STEPS_SHOWN = 8


def _days(service: str, now: int, days: int) -> list[str]:
    today = dt.date.fromisoformat(keys.day_of(service, now))
    return [(today - dt.timedelta(days=n)).isoformat() for n in range(max(1, days))]


def rows(conn, now: int, days: int = 2) -> list[dict]:
    """The counted calls of the last `days` days of each service (each counted in its own day)."""
    try:
        services = [r[0] for r in conn.execute("SELECT DISTINCT service FROM ai_calls")]
    except Exception:            # noqa: BLE001 - an old database: nothing counted yet
        return []
    out = []
    for service in services:
        wanted = _days(service, now, days)
        marks = ",".join("?" * len(wanted))
        out += [dict(r) for r in conn.execute(
            f"SELECT * FROM ai_calls WHERE service = ? AND day IN ({marks})", (service, *wanted))]
    return out


def _counts(rs: list[dict]) -> str:
    total = sum(r["calls"] for r in rs)
    parts = [f"{sum(r[x] for r in rs)} {WORD[x]}" for x in OUT if sum(r[x] for r in rs)]
    return f"{total} call{'s' if total != 1 else ''}" + (f" ({', '.join(parts)})" if parts else "")


def text(conn, now: int, days: int = 2) -> str:
    got = rows(conn, now, days)
    if not got:
        return ("No AI calls counted yet: the counter starts with Vidur 1.22.0 (VD-001). Each service is counted in "
                "its own day; Gemini's turns at midnight Pacific time (1:30 PM in India).")
    lines = ["AI calls by model and by step (each service in its own day; Gemini's turns at midnight Pacific, "
             "1:30 PM in India). Busy and cut-off calls may count against a free day too."]
    for day in sorted({r["day"] for r in got}, reverse=True):
        lines.append("")
        lines.append(dt.date.fromisoformat(day).strftime("%a %d %b"))
        for service in sorted({r["service"] for r in got if r["day"] == day}):
            for model in sorted({r["model"] for r in got if r["day"] == day and r["service"] == service}):
                rs = [r for r in got if (r["day"], r["service"], r["model"]) == (day, service, model)]
                keys_used = len({r["key_name"] for r in rs})
                lines.append(f"• {service} {model}: {_counts(rs)} on {keys_used} key{'s' if keys_used != 1 else ''}")
                steps: dict[str, list[dict]] = {}
                for r in rs:
                    steps.setdefault(r["step"], []).append(r)
                ranked = sorted(steps.items(), key=lambda kv: -sum(r["calls"] for r in kv[1]))
                shown = [f"{name} {_counts(s)}" for name, s in ranked[:STEPS_SHOWN]]
                if len(ranked) > STEPS_SHOWN:
                    shown.append(f"{len(ranked) - STEPS_SHOWN} more")
                lines.append("    " + " · ".join(shown))
    return "\n".join(lines)
