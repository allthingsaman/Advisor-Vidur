"""The rating check: do the ratings pick topics that go on to do well?

For every Monday of the test month, the check stands on that Monday, rates each topic with only
the videos published before it, and then looks at what the watched channels' videos on that topic
did in the seven days after. The weights are tuned on the month before, never on the test month.

The pass mark is fixed here, before anything runs:

    a HIT        a topic whose videos that week had a median of at least 1.5x what the same channels'
                 other videos usually get (a big topic counts once per kind of video)
    PASS needs   at least 60 topics tested, and the top-rated third must hit
                   15 points more often than the bottom-rated third,
                   10 points more often than all tested topics together (a random pick), and
                    5 points more often than "copy last week's biggest topic"

What it can't show: views are today's, not that day's (a video's later views leak in a little);
the outcome is measured on the watched channels, not the owner's; Fit is not tested at all.
"""
from __future__ import annotations

import calendar
import datetime as dt
import statistics
import time
from pathlib import Path

from . import channels as channels_mod, db, ideas, label
from .score import outliers

DAY = 86400
PASS = {"min_topics": 60, "top_minus_bottom": 15, "top_minus_all": 10, "top_minus_copy": 5}
TESTED_PARTS = ("demand", "timing", "gap")


def mondays(month: str, tz, now: int) -> list[int]:
    """The Mondays (00:00, the owner's time) of "2026-11" whose following week is over."""
    year, mon = (int(x) for x in month.split("-"))
    out = []
    for day in range(1, calendar.monthrange(year, mon)[1] + 1):
        d = dt.datetime(year, mon, day, tzinfo=tz)
        if d.weekday() == 0 and int(d.timestamp()) + 7 * DAY <= now:
            out.append(int(d.timestamp()))
    return out


def week_rows(settings, conn, own: dict, monday: int, now: int, ask_news: bool, news_pause: float) -> tuple[list, list]:
    """One channel, one Monday: every rated topic with what happened in the week after.
    Returns (rows, problems). A row's "outcome" is None when no watched channel made a video on it that week."""
    hit = settings.get("ideas.hit_score")
    topics, problems = ideas.rate(settings, conn, own, monday, ask_news=ask_news, news_pause=news_pause, now=now)
    group = channels_mod.group(settings, conn, own["slug"])
    marks = ",".join("?" * len(group))
    rows = []
    cache: dict = {}
    for t in topics:
        base, angle = ideas.base_of(t["topic"]), ideas.angle_of(t["topic"])
        after = conn.execute(
            f"SELECT channel_id, kind, views FROM videos WHERE channel_id IN ({marks}) AND topic = ? "
            f"AND (? IS NULL OR angle = ?) AND ignored = 0 "
            f"AND status IS NULL AND views IS NOT NULL AND published_at > ? AND published_at <= ? "
            f"AND published_at <= ?", (*group, base, angle, angle, monday, monday + 7 * DAY,
                                       now - outliers.SETTLE_DAYS * DAY)).fetchall()
        scores = []
        for v in after:
            usual = ideas.normal_without(conn, v["channel_id"], v["kind"], base, monday, cache)
            if usual:
                scores.append(v["views"] / usual)
        last_week = [v["score"] for v in t["videos"] if v["score"] is not None and v["age_days"] <= 10]
        outcome = statistics.median(scores) if scores else None
        rows.append({"channel": own["slug"], "monday": monday, "topic": t["topic"],
                     "parts": {p: t["parts"][p] for p in TESTED_PARTS}, "copy": max(last_week, default=0.0),
                     "demand_usual": t["demand_usual"], "demand_best": t["demand_best"],
                     "outcome": outcome, "videos_after": len(scores), "hit": outcome is not None and outcome >= hit})
    return rows, problems


def _parts(r: dict, w: dict) -> dict:
    """A row's parts, with Demand joined again when the weights carry their own share for the best video."""
    if "best_share" not in w or "demand_usual" not in r:
        return r["parts"]
    b = w["best_share"]
    return {**r["parts"], "demand": (1 - b) * r["demand_usual"] + b * r["demand_best"]}


def evaluate(rows: list[dict], w: dict) -> dict:
    """Hit rates of the top and bottom third by rating, of everything, and of the top third by "copy last week"."""
    tested = [r for r in rows if r["outcome"] is not None]
    lists: dict[tuple, list] = {}
    for r in tested:
        lists.setdefault((r["channel"], r["monday"]), []).append(r)
    top, bottom, copy, small = [], [], [], 0
    for members in lists.values():
        if len(members) < 3:
            small += len(members)
            continue
        k = max(1, round(len(members) / 3))
        by_rating = sorted(members, key=lambda r: (-ideas.combine(_parts(r, w), w, with_fit=False), r["topic"]))
        by_copy = sorted(members, key=lambda r: (-r["copy"], r["topic"]))
        top += by_rating[:k]
        bottom += by_rating[-k:]
        copy += by_copy[:k]

    def rate(group):
        return round(100 * sum(r["hit"] for r in group) / len(group), 1) if group else None
    return {"rated": len(rows), "tested": len(tested), "not_tested": len(rows) - len(tested), "in_small_lists": small,
            "lists": sum(len(m) >= 3 for m in lists.values()), "third": len(top),
            "top": rate(top), "bottom": rate(bottom), "all": rate(tested), "copy": rate(copy)}


def verdict(e: dict) -> tuple[str, list[str]]:
    """("pass" | "fail" | "too_few", one line per rule saying how it went)."""
    if e["tested"] < PASS["min_topics"] or e["top"] is None:
        return "too_few", [f"{e['tested']} topics tested; {PASS['min_topics']} are needed before a verdict means anything."]
    checks = [("the bottom-rated third", e["bottom"], PASS["top_minus_bottom"]),
              ("all tested topics (a random pick)", e["all"], PASS["top_minus_all"]),
              ("\"copy last week's biggest topic\"", e["copy"], PASS["top_minus_copy"])]
    lines, ok = [], True
    for name, other, need in checks:
        got = round(e["top"] - other, 1)
        passed = got >= need
        ok = ok and passed
        lines.append(f"{'PASS' if passed else 'FAIL'}: the top-rated third hit {e['top']}%, {name} {other}%: "
                     f"{got:+} points (needed: +{need}).")
    return ("pass" if ok else "fail"), lines


def tune(rows: list[dict], default: dict) -> dict:
    """The weights for Demand, Timing and Gap (in tenths, adding up to 1), and inside Demand the share of the
    week's best video (in quarters), that best split hits from misses."""
    best, best_key = None, None
    for share in (0.0, 0.25, 0.5, 0.75, 1.0):
        for d in range(0, 11):
            for t in range(0, 11 - d):
                w = {"demand": d / 10, "timing": t / 10, "gap": (10 - d - t) / 10, "fit": 0.0, "best_share": share}
                e = evaluate(rows, w)
                if e["top"] is None:
                    continue
                distance = sum(abs(w[p] - default[p]) for p in TESTED_PARTS) + abs(share - 0.5)
                key = (e["top"] - e["bottom"], e["top"], -distance)
                if best_key is None or key > best_key:
                    best, best_key = w, key
    return best or {**{p: default[p] for p in ("demand", "timing", "gap", "fit")}, "best_share": 0.5}


def with_fit(w: dict, fit_weight: float) -> dict:
    """Put the untested Fit weight back and shrink the other three to make room."""
    total = sum(w[p] for p in TESTED_PARTS) or 1
    out = {p: round(w[p] / total * (1 - fit_weight), 3) for p in TESTED_PARTS}
    out["fit"] = fit_weight
    return out


def trial_marks(settings, conn, path: Path, as_of: int) -> list[dict]:
    """The owner's own marks on earlier ideas (a small tab-separated file: id, mark, channel, topic) next to
    the rating each topic gets as of that day."""
    if not path.exists():
        return []
    cache: dict[str, dict] = {}
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in line.split("\t")]
        if cells[0] == "as_of" and len(cells) > 1:          # the day the marks were given: rate with that day's data
            day = dt.date.fromisoformat(cells[1])
            as_of, cache = calendar.timegm(day.timetuple()) + 12 * 3600, {}
            continue
        if len(cells) < 4 or cells[0].startswith("#"):
            continue
        idea, mark, slug, topic = cells[:4]
        own = next((c for c in settings.channels("own") if c["slug"] == slug), None)
        if own is None:
            continue
        if slug not in cache:
            topics, _ = ideas.rate(settings, conn, own, as_of, ask_news=False)
            cache[slug] = {t["topic"]: (n, t) for n, t in enumerate(topics, 1)}
        base = label.topic_key(topic.split("|")[0])
        key = base + ("|" + topic.split("|")[1].strip() if "|" in topic else "")
        found = cache[slug].get(key) or cache[slug].get(base)      # a kind that isn't split out: the plain topic
        out.append({"id": idea, "mark": mark, "topic": topic, "rating": found[1]["rating"] if found else None,
                    "rank": found[0] if found else None, "of": len(cache[slug])})
    return out


def run(settings, conn, month: str, tune_month: str, home: Path, now: int | None = None, ask_news: bool = True,
        news_pause: float = 1.0, say=lambda line: None) -> dict:
    """Tune on one month, test on the next, save the verdict, write the report. Returns the result."""
    now = int(now if now is not None else time.time())
    default = dict(settings.get("ideas.weights"))
    problems: list[str] = []

    def collect(m):
        rows = []
        for monday in mondays(m, settings.tz, now):
            for own in settings.channels("own"):
                got, probs = week_rows(settings, conn, own, monday, now, ask_news, news_pause)
                rows += got
                problems.extend(p for p in probs if p not in problems)
            say(f"  {dt.datetime.fromtimestamp(monday, settings.tz):%d %b}: done")
        return rows

    say(f"Tuning month {tune_month}:")
    tune_rows = collect(tune_month)
    tuned = tune(tune_rows, default)
    say(f"Test month {month}:")
    test_rows = collect(month)
    result = evaluate(test_rows, tuned)
    outcome, lines = verdict(result)
    per_channel = {own["name"]: evaluate([r for r in test_rows if r["channel"] == own["slug"]], tuned)
                   for own in settings.channels("own")}
    final = with_fit(tuned, default["fit"])
    share = tuned.get("best_share", 0.5)
    out = {"month": month, "tune_month": tune_month, "verdict": outcome, "lines": lines, **result,
           "version": ideas.RATING_VERSION, "best_share": share,
           "needed": PASS["min_topics"], "weights": final, "tuned_on": evaluate(tune_rows, tuned),
           "default_weights_result": evaluate(test_rows, {**default, "best_share": 0.5}), "per_channel": per_channel,
           "problems": problems, "made_at": now,
           "mondays": [dt.datetime.fromtimestamp(m, settings.tz).strftime("%d %b") for m in
                       mondays(month, settings.tz, now)]}
    db.set_meta(conn, "rating_check", out)
    if outcome == "pass":
        db.set_meta(conn, "rating_weights", final)
        db.set_meta(conn, "rating_best_share", share)
    else:   # a failed check never changes the weights
        conn.execute("DELETE FROM meta WHERE key IN ('rating_weights', 'rating_best_share')")
    conn.commit()
    marks = trial_marks(settings, conn, home / "trial-marks.tsv", now)
    report = home / f"rating-check-{month}.md"
    report.write_text(report_text(settings, out, marks), encoding="utf-8")
    out["report"] = str(report)
    return out


def _pct(x) -> str:
    return "none" if x is None else f"{x}%"


def report_text(settings, r: dict, marks: list[dict]) -> str:
    made = dt.datetime.fromtimestamp(r["made_at"], settings.tz)
    head = {"pass": "PASSED", "fail": "FAILED", "too_few": "TOO FEW TOPICS TO SAY"}[r["verdict"]]
    w = r["weights"]
    lines = [
        f"# The rating check on {r['month']}: {head}", "",
        f"Made {made:%d %b %Y, %H:%M}. PRIVATE: it names the channels you watch.", "",
        "## What was done",
        f"- Vidur stood on each Monday of the month ({', '.join(r['mondays']) or 'none'}) and rated every topic "
        "with only the videos published before that Monday.",
        "- Then he looked at what the watched channels' videos on each topic did in the 7 days after.",
        f"- The weights were tuned on {r['tune_month']} and frozen before {r['month']} was looked at.", "",
        "## The pass mark (fixed before the run)",
        "- A **hit** is a topic whose videos that week had a median of at least 1.5x what the same channels' other "
        "videos usually get. A big topic is split by kind of video, and each kind counts as its own topic.",
        f"- At least **{PASS['min_topics']} topics** must be tested.",
        f"- The top-rated third must hit **{PASS['top_minus_bottom']} points** more often than the bottom-rated third,",
        f"  **{PASS['top_minus_all']} points** more than all tested topics together (a random pick),",
        f"  and **{PASS['top_minus_copy']} points** more than \"copy last week's biggest topic\".", "",
        "## How many topics",
        f"- Rated: **{r['rated']}** (a topic counts once per channel and week).",
        f"- **Tested: {r['tested']}** (a watched channel made a video on it in the week after).",
        f"- Not tested: {r['not_tested']} (nobody made a video on it that week, so there is nothing to compare).",
        f"- Of the tested ones, {r['in_small_lists']} sat in lists too short to split into thirds.",
        f"- Each third holds {r['third']} topics, from {r['lists']} lists (one list per channel and week).", "",
        "## The result",
        "| Picked by | Hit rate |", "|---|---|",
        f"| **The top-rated third** | **{_pct(r['top'])}** |",
        f"| The bottom-rated third | {_pct(r['bottom'])} |",
        f"| All tested topics (a random pick) | {_pct(r['all'])} |",
        f"| \"Copy last week's biggest topic\" | {_pct(r['copy'])} |", ""]
    lines += [f"- {line}" for line in r["lines"]]
    lines += ["", "## Per channel", "| Channel | Tested | Top third | Bottom third | All |", "|---|---|---|---|---|"]
    for name, e in r["per_channel"].items():
        lines.append(f"| {name} | {e['tested']} | {_pct(e['top'])} | {_pct(e['bottom'])} | {_pct(e['all'])} |")
    t, d = r["tuned_on"], r["default_weights_result"]
    lines += [
        "", "## The weights",
        f"- Tuned on {r['tune_month']} ({t['tested']} topics tested there; top third {_pct(t['top'])}, bottom third "
        f"{_pct(t['bottom'])}): Demand {w['demand']}, Timing {w['timing']}, Gap {w['gap']}, Fit {w['fit']} "
        f"(Fit keeps its starting weight: it can't be tested this way). Inside Demand the week's best video counts "
        f"{round(r.get('best_share', 0.5) * 100)}%, the usual video the rest.",
        f"- With the starting weights, {r['month']} would have read: top third {_pct(d['top'])}, bottom third "
        f"{_pct(d['bottom'])}.",
        ("- These tuned weights are now in use." if r["verdict"] == "pass" else
         "- The check did not pass, so the starting weights stay in use and every idea list says so."), "",
        "## What this check can't show",
        "- **Views are today's, not that day's.** A video from before the Monday is judged with the views it has now.",
        "- **The outcome is measured on the channels you watch, not on yours.** Your channels have too few recent videos.",
        "- **Fit is not tested.** It is about your channel, and the outcome here is other channels' videos.",
        "- **Anime air dates can't be replayed** for a past week, so Timing leans on the news alone there.",
        "- From now on the database keeps views over time, so a later check can drop the first limit."]
    if r["problems"]:
        lines += ["", "## Problems during the run"] + [f"- {p}" for p in r["problems"]]
    if marks:
        lines += ["", "## Your own marks on the trial ideas (29 Nov 2026), next to the rating on that day's data",
                  "| Idea | Your mark | Topic | Rating | Place in that channel's list |", "|---|---|---|---|---|"]
        for m in marks:
            rating = "not in the data" if m["rating"] is None else f"{m['rating']}/100"
            place = "" if m["rank"] is None else f"{m['rank']} of {m['of']}"
            topic = m["topic"].replace("|", ", kind: ")           # a bar would break the table
            lines.append(f"| {m['id']} | {m['mark']} | {topic} | {rating} | {place} |")
        lines += ["", "A small sample, so read it as a hint only. The rating knows a topic and a kind of video, "
                      "not the exact angle you had in mind (a UFO location and a price story are both \"GTA 6\")."]
    return "\n".join(lines) + "\n"
