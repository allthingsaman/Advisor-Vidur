"""Vidur's settings: one YAML file with everything about the owner.

load() reads the file, fills in the defaults and says in plain words what is wrong.
Sections this step doesn't use yet (clip_scout, watches) are kept as they are.
"""
from __future__ import annotations

import json

import copy
import datetime as dt
import re
from pathlib import Path
from zoneinfo import ZoneInfo

DEFAULTS = {
    "owner": {"call_me": "", "address": "tum", "language": "hinglish-roman", "bluntness": "full",
              "gaali": False, "speaking_speed_wpm": 150},
    "hours": {"timezone": "Asia/Kolkata", "sleep": "22:00-06:00", "morning_brief": "07:00"},
    "goals": [],
    "content": {
        "ideas_per_week": {"shorts": "4-7", "long": "2-4"}, "rule_3_to_1": True, "channels": [],
        # the watch list Vidur grows by himself: how many channels he adds per channel of yours, and his bars
        "watch": {"per_niche": 12, "min_subscribers": 10000, "min_hindi_share": 0.5, "min_fit": 0.25,
                  "search_days": 30, "candidates": 40},
    },
    "releases": [],
    "collect": {
        "youtube": {"long": 30, "shorts": 30, "live": 10},   # newest videos read per channel, per kind
        "news": {"max_age_hours": 48, "per_search": 30},
        "trends": {"geo": "IN"},
        "anime": {"days_ahead": 7},
        "keep_days": 30,                                     # old news and trends are dropped after this
    },
    "ideas": {
        "lookback_days": 14,          # a topic's demand is read from this many days of videos
        "hit_score": 1.5,             # a video at this many times its channel's normal counts as a hit
        "news_topics": 20,            # per channel, this many of the strongest topics get their own news search
        "weights": {"demand": 0.4, "timing": 0.25, "gap": 0.15, "fit": 0.2},
        "best_share": 0.5,            # inside Demand: how much the week's single best video counts, next to the usual one
    },
    "brief": {"days": 7, "outlier_score": 1.5, "per_section": 5, "releases_days_ahead": 21},
    # Hot alerts (in the 7 AM brief, and at 2 PM and 8 PM when something is hot; the times are Hermes' timed jobs)
    "alerts": {
        "max_items": 3,               # items in one message, at most
        "repeat_days": 7,             # the same topic is never alerted twice in this many days
        "rising_hours": 48,           # "taking off": a watched video younger than this ...
        "rising_times": 3.0,          # ... already at this many times its channel's usual
        "gap_min": 50,                # ... on a topic with this much room left (Gap, 0 to 100)
        "news_hours": 24,             # "news nobody covered": a story from the last this-many hours ...
        "news_outlets": 5,            # ... written by at least this many outlets
        "kinds": {"rising": True, "news": True},
    },
    "ai": {
        "writer": {"service": "groq", "model": "openai/gpt-oss-120b", "reasoning": "medium"},
        "checker": {"service": "gemini", "model": "gemini-3.5-flash"},
        "backup": {"service": "groq", "model": "qwen/qwen3.8-27b"},
        # The Instagram news posts and the radar's hourly sort (1.24.2, 26 Dec 2026). Qwen had written nearly all of them as
        # the backup, since the writer thought until its room was gone. With the writer repaired, a blind review of 14
        # stories still liked Qwen's posts better (8 to 4, 2 ties), so Qwen keeps the job and the writer stands behind it.
        "news_writer": {"service": "groq", "model": "qwen/qwen3.8-27b", "spare": "writer"},
        # Vidur's two lines of advice on top of the morning brief: the same brain as his chat.
        "advisor": {"service": "nvidia", "model": "nvidia/nemotron-3.5-super-vl-120b-a12b"},
        # The AIs that look at pictures (1.24.0, 23 Dec 2026, his yes): NVIDIA's one model (advisor) refused every picture
        # from 18 Dec on, and nothing stood behind it. Google's two small models have free calls of their own, apart from
        # the meme models'. The critic asks both about a finished card (critic.review); elsewhere the second answers when
        # the first can't, and NVIDIA's after both.
        "looker": {"service": "gemini", "model": "gemini-3.5-flash-lite", "room": 1500,
                   "spare": ["looker_second", "advisor"]},
        "looker_second": {"service": "gemini", "model": "gemini-3.1-flash-lite", "room": 1500,
                          "spare": ["looker", "advisor"]},
        # Meaning fingerprints for the meme template map (1.14.0): NVIDIA's free embedding model.
        "embedder": {"service": "nvidia", "model": "nvidia/nemotron-3.5-embed-1b"},
        # Memes (1.16.0, his yes, 9 Dec 2026 night): the best free models measured on his own keys. Gemini 4 Hydrogen
        # writes (6.3 of 10 in a blind review; the Groq writer 1.9), Gemini 3.5 Flash judges (98% on clear pairs).
        # "spare" names the role that answers when this one can't (Hydrogen is often overloaded).
        # The writer's backup since 15 Dec 2026 (his yes): Gemini 3.8 Flash, the only other free model whose memes
        # passed our checks in the laptop bake-off (ALL THINGS 15 of 21, Gaming 12 of 12; a blind review 5.4 of 10 to
        # Hydrogen's 6.1). Each Gemini model has its own free limit, and their busy spells came at different times.
        # Nemotron (meme_spare) wrote no meme in our format and stays only as the truth check's last, non-Google line.
        "meme_writer": {"service": "gemini", "model": "gemini-4-hydrogen", "spare": "meme_backup"},
        "meme_backup": {"service": "gemini", "model": "gemini-3.8-flash"},
        # The judge's spares (VD-001, 22 Dec 2026): the writer's model only from what the writer can spare that day
        # (ai.kept), then NVIDIA's big model. Until then the judge took Hydrogen whenever 3.5 Flash ran out, and from
        # 20 Dec the writer found no Hydrogen calls left. A list is asked in its order; "meme_writer" alone is the old
        # way.
        "meme_judge": {"service": "gemini", "model": "gemini-3.5-flash", "spare": ["meme_writer", "meme_spare"]},
        "meme_spare": {"service": "nvidia", "model": "nvidia/nemotron-3-ultra-550b-a55b", "room": 12000},
        # The repo watch's judge (VD-002). NVIDIA's big model until 26 Dec 2026; from 23 Dec it answered "not found" (404) and
        # 62 repos waited. Google's small 3.1 has free calls of its own, apart from the memes' models. It must think long
        # ("high"): at its own level it sent nothing at all, not even the finds that are right. No spare on purpose.
        "scout_judge": {"service": "gemini", "model": "gemini-3.1-flash-lite", "reasoning": "high", "room": 12000},
        # room (VD-001 trial, 22 Dec 2026): it reasons before it answers, 3,400 to over 6,000 tokens for the
        # pair judging; with 4,000 and 6,000 it was cut off with no answer.
        "max_tokens_per_call": 6000,
    },
    # The weekly plan (Saturday 7 PM): his hours are a guide, never a cap on a good idea.
    "plan": {
        "hours_per_day": 2,           # per channel, every day of the week
        "hours": {"long": 4, "short": 0.75, "live": 2.5},     # making one, start to finish (his word, 3 Dec 2026)
        "good_rating": 70,            # an idea at or above this is never marked "bonus", whatever the hours say
        "times": {"long": "19:00", "short": "13:00"},         # posting times used when the data is too thin
    },
    # The 9 AM daily report: yesterday per channel, and the pace to YouTube's bar by this date
    "daily": {
        "goal_date": "2027-02-01",    # his goal: monetised before YouTube raises the bar on 1 Feb 2027
    },
    # Comments on his own videos: read once a day with the YouTube key, sorted by the free AI (text only, no names)
    "comments": {
        "every_hours": 20,            # a channel's comments are read at most this often
        "idea_asks": 2,               # this many viewers asking for one topic makes it an idea
    },
    # Replies to the comments on his own videos and Shorts (1.8.0, his word, 6 Dec 2026): every comment gets a reply
    # written for it, in its own language, from what the video says (ClipKaro's transcript first, then Gemini watching
    # the video, then YouTube's captions). Needs the reply permission on each channel's sign-in
    # (scripts/connect-youtube.sh). `channels`: slugs (empty: all his own channels). `delay_minutes`: a reply goes
    # this long after the comment (a random time in the range). `per_thread`: Vidur's replies in one thread at most.
    # `backlog_days`: on the first day, the comments of this many days before are answered too. `points_per_day`:
    # YouTube points the replies may spend a day, of his Google project's 10,000. `video_model`: the Gemini model
    # that watches a video.
    "youtube_replies": {"on": False, "channels": [], "delay_minutes": [10, 60], "max_per_hour": 15,
                        "max_per_day": 150, "per_thread": 2, "backlog_days": 3, "hide_abuse": True,
                        "read_minutes": 30, "points_per_day": 8000, "video_model": "gemini-3.5-flash"},
    # Replies to the comments on his Instagram posts and reels (1.19.0), as on YouTube: every comment gets a reply
    # written for it, in its own language, from what the post or reel is about. They run in the auto-DM's job, after
    # it, and only with what the auto-DMs leave: never while one of them is busy. `accounts`: short names of his
    # connected Instagram accounts (empty: all). `post_days`: posts this young are watched (his word: "start from
    # last 7 days"). `backlog_days`: on the first day, comments this old are answered too. `read_minutes`: how often
    # each account's posts are looked at. The rest as youtube_replies.
    "instagram_replies": {"on": False, "accounts": [], "delay_minutes": [10, 60], "max_per_hour": 15,
                          "max_per_day": 150, "per_thread": 2, "post_days": 7, "backlog_days": 7, "hide_abuse": True,
                          "read_minutes": 15},
    # gemini.calls_per_model_day (VD-001): Gemini's free calls a day for each model on each key (measured 11 Dec
    # 2026), for the estimate of what a model has left today (keys.KeyPool.left); it never stops a call by itself.
    # gemini.keep_for_writer: another role borrows the meme writer's model only from what the writer can spare today
    # (ai.kept); false is the way back to before VD-001 (borrowed whenever the borrower's own model ran out).
    "limits": {"groq": {"calls_per_day": 1000}, "youtube": {"units_per_day": 10000, "searches_per_day": 90},
               "gemini": {"calls_per_model_day": 20, "keep_for_writer": True}},
    # Where /post sends a post that is meant for a Telegram channel: its @username (a public channel) and its name.
    # "signature" is the last line of every post Vidur writes himself ({owner} is owner.call_me; empty: no line).
    # "channel_from" (1.4.0): his own channels (slugs) whose new videos and Shorts go to the channel by themselves.
    "publish": {"telegram_channel": "", "telegram_channel_name": "", "signature": "- Vidur ({owner}'s AI Advisor)",
                "channel_from": []},
    "keys": {"file": ""},
    # The business side: his GitHub name, for the scoreboard's projects (public numbers only)
    "business": {"github_user": ""},
    # Instagram (Meta's "Instagram API with Unified Login"): the Login URL copied from Meta's dashboard (the sign-in
    # starts from it), and the API version (empty: the one in the Login URL, else v25.0). Vidur reads the numbers, and
    # runs the auto-DMs the owner starts: by sending a reel's link in the chat (kept in the database), or set here, each
    # under a name (like oracle) with its own lines: account, post, message, public_reply, days, until, pace_seconds,
    # max_per_run, max_per_hour (vidur/autodm.py fills the ones left out). autodm_defaults: the texts used when he
    # doesn't choose within 5 minutes, the thank-yous for praise, the days, the most writes an hour the limit finder
    # may reach, the AI calls a day per auto-DM, and the web searches a day for all auto-DMs (Tavily's free plan).
    "instagram": {"api_version": "", "login_url": "", "autodm": {}, "autodm_defaults": {
        "message": "Thank you for your comment! 🙌 You can DM me here for more information.",
        "public_reply": "Thanks for your comment! I've sent you a DM 📩",
        "thanks": ["Thank you so much! 🙌", "Glad you liked it! ❤️", "Thanks a lot! 🔥"],
        "days": 2, "quiet_hours": 24, "max_per_hour": 120, "ai_calls_per_day": 50, "web_searches_per_day": 200},
        # Posts Vidur makes himself (vidur/publish/igpost.py): per account (its slug, as connected) its times (HH:MM),
        # its topic, the channels whose collected news count (news_from), its own Google News searches, hashtags and
        # card colours; channel: true also puts each of its posts on publish.telegram_channel, the same picture and
        # caption, right after Instagram (1.3.0); the preview card comes preview_minutes before each time; web
        # searches a day (second sources).
        # picture_from (1.2.0): where each post's photo is looked for, in order (vidur/publish/picture.py); none
        # found: the text card.
        "posts": {"preview_minutes": 60, "searches_per_day": None, "accounts": {},
                  "picture_from": ["tmdb", "steam", "article", "search"]},
        # Memes Vidur runs himself (vidur/publish/memes.py, 1.12.0): on each account of posts.accounts, per_day memes
        # at `times` (each next account 30 minutes later, or accounts.<slug>.times), on top of the news posts, posted
        # by themselves; the preview card comes preview_minutes before. hot: a moment rising right now may bring the
        # day's next meme forward. pause_on_tragedy: a meme about a subject that is in a death or disaster story today
        # waits a day. watch: public Instagram pages (business or creator accounts) whose fast-growing posts show
        # what India is talking about. weekly: a Sunday note of what is new in Indian memes, read by the meme writer.
        # experiments (12 Dec 2026, vidur/publish/experiments.py): per_day memes a day per page in a new style learned
        # from memes working out there, at `time` (the next page 30 minutes later), beside the usual memes; he gets
        # an alert to rate each style when it is posted.
        "memes": {"on": False, "preview_minutes": 30, "per_day": 2, "times": ["13:00", "22:00"], "accounts": {},
                  "hot": True, "pause_on_tragedy": False, "watch": [], "weekly": True,
                  "experiments": {"on": True, "per_day": 1, "time": "19:00"}},
        # Where the posts' pictures are put online (vidur/publish/media.py): his empty public repo, its raw address,
        # the deploy key on the server, how many days a picture stays, and (1.9.0) whose name is on its commit
        # ("Name <address>", his own GitHub account; empty: the repo's owner)
        "media": {"repo": "", "url": "", "key": "~/.ssh/vidur_media", "keep_days": 7, "author": ""},
        # Music on every Reel (vidur/publish/music.py, his word, 9 Dec 2026: "by default add a music to the reel which
        # is popular in India and trending and fit the vibe of that reel"): on, each Reel's card comes with a song
        # trending on Instagram in India that fits it (Instagram attaches it when the Reel goes out); off, Reels come
        # as before, with only their own sound.
        "reels": {"music": {"on": True}},
        # The song test (vidur/publish/songs.py, his word, 16 Dec 2026: "every second post have the song … then we
        # will review that after a week"): every second news post and meme of each page goes out as a short Reel of
        # its card with a song; off, every post goes as a picture.
        "songs": {"on": True}},
    # LinkedIn, his own profile: the API version, the name on the picture card, the Python that draws the card where
    # Hermes' own has no Pillow, the card's colours, (laptop only) the folder whose git projects feed the work log, and
    # daily_time: when the day's draft card comes (HH:MM, never earlier than 19:00 is his rule; empty: no daily card)
    "linkedin": {"api_version": "202609", "name": "", "card_python": "~/.hermes/vidur/venv/bin/python",
                 "card_colours": None, "work_folder": "", "daily_time": "",
                 # a day with no new work: "ask" him for the day's idea at the daily time (his word, 5 Dec 2026), or
                 # "news" (a professional take on a tech story, as before)
                 "when_no_work": "ask",
                 # LinkedIn's tap rule (1.16.0, his word, 9 Dec 2026: "the LinkedIn tab rule can't be changed from the
                 # chat, I don't like this rule"): true, the daily post goes out only on his Post tap; false, it goes
                 # out by itself auto_minutes after its card unless he taps Skip (code posts it, never the AI)
                 "needs_tap": True, "auto_minutes": 60},
    # The scout (step 5): three watches of its own, each sent once a day at its time, plus any watch made by message.
    "scout": {
        # Clip Scout: the most-viewed clippable videos of the last day, per category (one YouTube search = 100 points
        # per category and length). "q" empty = anything taking off in the region (the Open Feed). Songs, trailers,
        # Shorts and short videos are left out by code; so are videos YouTube marks as made for kids and cartoons
        # (1.4.0, his word, 6 Dec 2026: "these kind of thing children watch, so their views is like on the top, but we
        # couldn't make a good clip out of it"); the free AI judges the rest.
        "clips": {"on": True, "time": "08:00", "hours": 24, "min_minutes": 8, "region": "IN", "language": "hi",
                  "categories": [{"name": "Podcasts", "q": "podcast|पॉडकास्ट|interview|conversation", "top": 5,
                                  "length": "medium,long"},
                                 {"name": "Comedy", "q": "comedy|funny|roast|stand up|standup|कॉमेडी|मजेदार", "top": 5,
                                  "length": "medium,long"},
                                 {"name": "Open Feed", "q": "", "top": 5, "length": "long"}],
                  "skip_words": ["song", "lyric", "lyrical", "jukebox", "trailer", "teaser", "full movie", "audio",
                                 "whatsapp status", "status", "bhajan", "aarti", "ringtone", "full episode", "episode",
                                 "epi", "serial", "vlog", "shorts", "recipe", "cartoon", "cartoons", "animated",
                                 "animation", "kahani", "kahaniya", "kahaniyan", "कहानी", "कहानियां", "moral story",
                                 "bedtime story", "kids", "rhymes", "3d animation"],
                  # YouTube's categories that are never clipped: film, cars, music, pets, travel, how-to and style
                  # (cooking, fashion), movies, shows, trailers
                  "skip_categories": ["1", "2", "10", "15", "19", "26", "30", "43", "44"],
                  "languages": ["hi", "en"],        # the spoken language YouTube has on record, when it has one
                  "min_score": 7},                  # the AI's 0-10 for "can good clips be cut from it"
        # Tech news: Hacker News' front page and Google News searches for these topics, the same story from many
        # sites as one item, each with one line on why it matters to you.
        "news": {"on": True, "time": "10:00", "top": 7, "hn_min_points": 100,
                 "topics": ["AI agents", "open source AI model", "developer tools", "YouTube creators update"]},
        # Jobs: only new ones since the last list, matched to your roles and skills. Free sources with no key (remote
        # job boards, and the job boards of the companies you name); Adzuna's India search too once its keys are in
        # the key file (ADZUNA_APP_ID, ADZUNA_APP_KEY). `priority`: the roles that come first (1.5.0).
        "jobs": {"on": False, "time": "11:00", "top": 5, "roles": [], "skills": [], "places": ["remote"],
                 "priority": [],
                 # 1.7.0: Vidur's starter list of company boards with Forward Deployed Engineer roles, read on top of
                 # `companies`, and the other names FDE work goes by; your years, to label a job that asks 2+ more
                 # "stretch" (0: no label).
                 "fde": True, "hn": True, "experience_years": 0,
                 "skip_titles": ["staff", "principal", "director", "head of", "vp ", "vice president", "manager",
                                 "intern"],
                 "companies": {"greenhouse": [], "lever": [], "ashby": []},
                 # Applying (1.5.0): a job whose ad gives an e-mail address gets a short note from your Gmail with your
                 # resume (in Vidur's data folder) attached, when `email` is true and GMAIL_ADDRESS and
                 # GMAIL_APP_PASSWORD are in the key file; at most `per_day` a day, only with an AI fit of `min_fit`
                 # or more. The rest come ready to apply (`ready` a list), with ✅ Applied and ✖ Skip.
                 "apply": {"email": False, "per_day": 5, "min_fit": 7, "ready": 4, "resume": "cards/resume.pdf",
                           "sign_off": ""}},
        # The repo watch (1.23.0, VD-002): the new posts of public Instagram pages that show GitHub repos (`pages`, read
        # with your own connected Instagram account) and GitHub's trending list. Judged at night against the cards of
        # your projects (cards/projects/*.md in the data folder); a message only for a real improvement, the rest on
        # Sundays. `log_only`: nothing is sent, `python -m vidur repos log` shows what would have been. `reader`: a
        # Python with rapidocr, which reads the address on a Reel's cover.
        "repos": {"on": False, "time": "09:30", "pages": [], "trending": True, "log_only": True,
                  "reader": "~/.hermes/vidur/venv-ocr/bin/python"},
    },
}

AI_SERVICES = ("groq", "gemini", "nvidia")
REASONING = {"groq": ("none", "default", "low", "medium", "high"),      # how long a model thinks before it answers
             "gemini": ("minimal", "low", "medium", "high")}
AI_ROLES = ("writer", "checker", "backup", "news_writer", "advisor", "looker", "looker_second", "meme_writer", "meme_backup",
            "meme_judge", "meme_spare", "scout_judge")


def spare_ok(role: str, spare) -> bool:
    """A role's spare: another role's name, or a non-empty list of other roles' names (VD-001)."""
    names = spare if isinstance(spare, list) else [spare]
    return bool(names) and all(isinstance(n, str) and n in AI_ROLES and n != role for n in names)
NEWS_LANGUAGES = ("en", "hi")
CALENDARS = ("anime",)
LEANS = ("shorts", "long")
CONFIDENCES = ("normal", "low")


def owner_name(settings) -> str:
    """What Vidur calls the owner in his prompts: owner.call_me, or "the owner" when it is not set."""
    return str(settings.get("owner.call_me") or "").strip() or "the owner"


def signature(settings) -> str:
    """The last line of every post Vidur writes himself (publish.signature, his word 5 Dec 2026). With no owner.call_me
    "{owner}'s " is left out: "- Vidur (AI Advisor)"."""
    text = " ".join(str(settings.get("publish.signature") or "").split())
    name = str(settings.get("owner.call_me") or "").strip()
    return text.replace("{owner}'s ", f"{name}'s " if name else "").replace("{owner}", name or "the owner")


class SettingsError(Exception):
    """The settings can't be used. The message lists every problem, one per line."""


def _merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(name).lower())


def parse_youtube(ref) -> tuple[str, str] | None:
    """Turn a channel id, a handle or a channel link into ("id", "UC…") or ("handle", "@name")."""
    ref = str(ref or "").strip()
    m = re.search(r"(?:^|/)@([A-Za-z0-9._-]{3,30})(?:$|[/?])", ref)
    if m:
        return "handle", "@" + m.group(1)
    m = re.search(r"(?:^|/channel/)(UC[0-9A-Za-z_-]{22})(?:$|[/?])", ref)
    if m:
        return "id", m.group(1)
    return None


def parse_hhmm(text) -> int | None:
    """"07:30" -> minutes after midnight, or None when it isn't a time."""
    m = re.fullmatch(r"(\d{1,2}):(\d{2})", str(text).strip())
    if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
        return None
    return int(m.group(1)) * 60 + int(m.group(2))


def parse_date(value) -> dt.date | None:
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, dt.date):
        return value
    try:
        return dt.date.fromisoformat(str(value).strip())
    except ValueError:
        return None


def parse_range(value) -> tuple[int, int] | None:
    """"4-7" -> (4, 7); 5 -> (5, 5)."""
    m = re.fullmatch(r"(\d+)(?:\s*-\s*(\d+))?", str(value).strip())
    if not m:
        return None
    lo, hi = int(m.group(1)), int(m.group(2) or m.group(1))
    return (lo, hi) if lo <= hi else None


def check(data) -> list[str]:
    """Every problem in the settings, in plain words. An empty list means they're fine."""
    if not isinstance(data, dict):
        return ["The settings file must be a list of named sections (owner:, hours:, content: …)."]
    p: list[str] = []

    def section(name):
        v = data.get(name, {})
        if not isinstance(v, dict):
            p.append(f"'{name}' must be a section with its own lines under it.")
            return {}
        return v

    hours = section("hours")
    try:
        ZoneInfo(str(hours.get("timezone")))
    except Exception:
        p.append(f"hours.timezone '{hours.get('timezone')}' is not a known timezone (example: Asia/Kolkata).")
    sleep = str(hours.get("sleep", "")).split("-")
    if len(sleep) != 2 or parse_hhmm(sleep[0]) is None or parse_hhmm(sleep[1]) is None:
        p.append(f"hours.sleep '{hours.get('sleep')}' must look like \"22:00-06:00\".")
    if parse_hhmm(hours.get("morning_brief", "")) is None:
        p.append(f"hours.morning_brief '{hours.get('morning_brief')}' must be a time like \"07:00\".")

    wpm = section("owner").get("speaking_speed_wpm")
    if not isinstance(wpm, (int, float)) or isinstance(wpm, bool) or not 80 <= wpm <= 400:
        p.append(f"owner.speaking_speed_wpm '{wpm}' must be a number between 80 and 400.")

    if not isinstance(data.get("goals", []), list):
        p.append("'goals' must be a list.")

    content = section("content")
    ideas = content.get("ideas_per_week", {})
    for kind in ("shorts", "long"):
        if not isinstance(ideas, dict) or parse_range(ideas.get(kind, "")) is None:
            p.append(f"content.ideas_per_week.{kind} must be a number or a range like \"4-7\".")

    channels = content.get("channels", [])
    if not isinstance(channels, list):
        p.append("content.channels must be a list.")
        channels = []
    seen: dict[str, str] = {}
    for i, c in enumerate(channels, 1):
        where = f"content.channels, entry {i}"
        if not isinstance(c, dict) or not str(c.get("name", "")).strip():
            p.append(f"{where}: needs a name.")
            continue
        where = f"channel '{c['name']}'"
        s = slug(c.get("slug") or c["name"])
        if not s:
            p.append(f"{where}: the name needs at least one letter or number.")
        elif s in seen:
            p.append(f"{where}: has the same short name as '{seen[s]}'. Give one of them a 'slug'.")
        seen[s] = c["name"]
        if parse_youtube(c.get("youtube")) is None:
            p.append(f"{where}: 'youtube' must be a channel id (UC…), a handle (@name) or a channel link.")
        if not str(c.get("niche", "")).strip():
            p.append(f"{where}: needs a 'niche' (one or two words, like movies).")
        for j, w in enumerate(c.get("watch") or [], 1):
            if not isinstance(w, dict) or not str(w.get("name", "")).strip() or parse_youtube(w.get("youtube")) is None:
                p.append(f"{where}, watch entry {j}: needs a name and a 'youtube' id, handle or link.")
        for j, n in enumerate(c.get("news") or [], 1):
            if not isinstance(n, dict) or not str(n.get("q", "")).strip():
                p.append(f"{where}, news entry {j}: needs 'q', the words to search for.")
            elif n.get("lang", "en") not in NEWS_LANGUAGES:
                p.append(f"{where}, news entry {j}: 'lang' must be en or hi.")
        for cal in c.get("calendars") or []:
            if cal not in CALENDARS:
                p.append(f"{where}: calendar '{cal}' is not known. Known: {', '.join(CALENDARS)}.")
        if c.get("lean", "shorts") not in LEANS:
            p.append(f"{where}: 'lean' must be shorts or long.")
        if not isinstance(c.get("ypp", False), bool):
            p.append(f"{where}: 'ypp' must be true (the channel is already in the YouTube Partner Program) or false.")
        find = c.get("find") or []
        if not isinstance(find, list) or any(not str(q).strip() for q in find):
            p.append(f"{where}: 'find' must be a list of search words, like [\"movie review hindi\"].")
        ig = c.get("ignore") or {}
        if not isinstance(ig, dict) or (ig.get("before") is not None and parse_date(ig["before"]) is None) \
                or not isinstance(ig.get("words") or [], list):
            p.append(f"{where}: 'ignore' takes 'before' (a date like 2022-01-01) and/or 'words' (a list).")
        fit = c.get("fit") or {}
        if not isinstance(fit, dict) or fit.get("confidence", "normal") not in CONFIDENCES:
            p.append(f"{where}: 'fit.confidence' must be normal or low.")

    releases = data.get("releases", [])
    if not isinstance(releases, list):
        p.append("'releases' must be a list.")
        releases = []
    watch = content.get("watch", {})
    for name in ("per_niche", "min_subscribers", "search_days", "candidates"):
        v = watch.get(name) if isinstance(watch, dict) else None
        if not isinstance(v, int) or isinstance(v, bool) or v < 0:
            p.append(f"content.watch.{name} must be a whole number, 0 or more.")
    weights = (data.get("ideas") or {}).get("weights") if isinstance(data.get("ideas"), dict) else None
    if not isinstance(weights, dict) or set(weights) != {"demand", "timing", "gap", "fit"} or any(
            not isinstance(v, (int, float)) or isinstance(v, bool) or v < 0 for v in weights.values()) \
            or not sum(weights.values()):
        p.append("ideas.weights needs four numbers: demand, timing, gap, fit.")

    for i, r in enumerate(releases, 1):
        if not isinstance(r, dict) or not str(r.get("title", "")).strip() or parse_date(r.get("date")) is None:
            p.append(f"releases, entry {i}: needs a title and a date like 2026-12-18.")

    collect = section("collect")
    yt = collect.get("youtube", {})
    for kind in ("long", "shorts", "live"):
        n = yt.get(kind) if isinstance(yt, dict) else None
        if not isinstance(n, int) or isinstance(n, bool) or not 0 <= n <= 50:
            p.append(f"collect.youtube.{kind} must be a whole number from 0 to 50.")
    for path in ("news.max_age_hours", "news.per_search", "anime.days_ahead", "keep_days"):
        v = collect
        for part in path.split("."):
            v = v.get(part) if isinstance(v, dict) else None
        if not isinstance(v, int) or isinstance(v, bool) or v < 1:
            p.append(f"collect.{path} must be a whole number, 1 or more.")

    ai = section("ai")
    for role in AI_ROLES:
        r = ai.get(role)
        if not isinstance(r, dict) or r.get("service") not in AI_SERVICES or not str(r.get("model", "")).strip():
            p.append(f"ai.{role} needs a service ({' or '.join(AI_SERVICES)}) and a model name.")
        elif r.get("spare") is not None and not spare_ok(role, r.get("spare")):
            p.append(f"ai.{role}.spare must name another AI role, or a list of them ({', '.join(AI_ROLES)}).")
        elif r.get("room") is not None and (not isinstance(r.get("room"), int) or isinstance(r.get("room"), bool)
                                            or not 0 <= r["room"] <= 32000):
            p.append(f"ai.{role}.room must be a whole number of tokens, 0 to 32000.")
        elif r.get("reasoning") is not None and r["reasoning"] not in REASONING.get(r["service"], (r["reasoning"],)):
            p.append(f"ai.{role}.reasoning must be one of {', '.join(REASONING[r['service']])}.")     # others ignore it
    channel = str((data.get("publish") or {}).get("telegram_channel", "") if isinstance(data.get("publish"), dict) else "")
    if channel and not re.fullmatch(r"@[A-Za-z][A-Za-z0-9_]{3,31}|-100\d{6,}", channel):
        p.append("publish.telegram_channel must be a public channel's @username (like @mychannel) or its id (-100…).")
    came = (data.get("publish") or {}).get("channel_from") if isinstance(data.get("publish"), dict) else None
    if came is not None:
        own = {slug(c.get("slug") or c.get("name") or "") for c in (data.get("content") or {}).get("channels") or []
               if isinstance(c, dict)}
        if not isinstance(came, list) or not all(isinstance(x, str) and x in own for x in came):
            p.append("publish.channel_from must be a list of your own channels' names (slugs), like [gamingthings].")
    sign = (data.get("publish") or {}).get("signature", "") if isinstance(data.get("publish"), dict) else ""
    if not isinstance(sign, str) or len(sign) > 100 or "\n" in sign:
        p.append("publish.signature must be one line of 100 characters or fewer (empty: no signature).")
    plan = section("plan")

    def number(v, low=0):
        return isinstance(v, (int, float)) and not isinstance(v, bool) and v > low
    if not number(plan.get("hours_per_day")):
        p.append("plan.hours_per_day must be a number above 0, like 2.")
    for kind in ("long", "short", "live"):
        if not number((plan.get("hours") or {}).get(kind) if isinstance(plan.get("hours"), dict) else None):
            p.append(f"plan.hours.{kind} must be the hours one takes to make, like 4 or 0.75.")
    for kind in ("long", "short"):
        t = (plan.get("times") or {}).get(kind) if isinstance(plan.get("times"), dict) else None
        if parse_hhmm(t or "") is None:
            p.append(f"plan.times.{kind} must be a time like \"19:00\".")
    if not number(plan.get("good_rating"), -1) or plan["good_rating"] > 100:
        p.append("plan.good_rating must be a number from 0 to 100.")
    comments = section("comments")
    for name in ("every_hours", "idea_asks"):
        v = comments.get(name)
        if not isinstance(v, int) or isinstance(v, bool) or v < 1:
            p.append(f"comments.{name} must be a whole number, 1 or more.")
    if parse_date(section("daily").get("goal_date")) is None:
        p.append("daily.goal_date must be a date like 2027-02-01.")
    cap = ai.get("max_tokens_per_call")
    if not isinstance(cap, int) or isinstance(cap, bool) or cap < 500:
        p.append("ai.max_tokens_per_call must be a whole number, 500 or more.")
    ig = section("instagram")
    for key in ("login_url", "api_version"):
        if ig.get(key) is not None and not isinstance(ig.get(key), str):
            p.append(f"instagram.{key} must be text, in quotes.")
    p += _check_autodm(ig.get("autodm") or {})
    p += _check_autodm_defaults(ig.get("autodm_defaults"))
    p += _check_ig_posts(ig.get("posts"), ig.get("media"))
    p += _check_ig_memes(ig.get("memes"))
    p += _check_reel_music(ig.get("reels"))
    daily = section("linkedin").get("daily_time")
    if daily not in (None, "") and not re.fullmatch(r"([01]?\d|2[0-3]):[0-5]\d", str(daily)):
        p.append("linkedin.daily_time must be a time like 19:00, or empty for no daily card.")
    if section("linkedin").get("when_no_work") not in (None, "ask", "news"):
        p.append("linkedin.when_no_work must be ask (Vidur asks you for the day's idea) or news (a take on tech news).")
    if not isinstance(section("linkedin").get("needs_tap", True), bool):
        p.append("linkedin.needs_tap must be true (the daily post waits for your Post tap) or false (it goes out by "
                 "itself at its time unless you tap Skip).")
    wait = section("linkedin").get("auto_minutes", 60)
    if not isinstance(wait, int) or isinstance(wait, bool) or not 5 <= wait <= 180:
        p.append("linkedin.auto_minutes must be a whole number of minutes from 5 to 180.")
    p += _check_jobs((section("scout") or {}).get("jobs"))
    p += _check_yt_replies(data.get("youtube_replies"))
    p += _check_ig_replies(data.get("instagram_replies"))
    return p


def _check_ig_replies(r) -> list[str]:
    """instagram_replies (1.19.0)."""
    if r is None:
        return []
    if not isinstance(r, dict):
        return ["instagram_replies must be a block of lines."]
    p = []
    for key in ("on", "hide_abuse"):
        if r.get(key) is not None and not isinstance(r.get(key), bool):
            p.append(f"instagram_replies.{key} must be true or false.")
    accs = r.get("accounts")
    if accs is not None and (not isinstance(accs, list) or not all(isinstance(x, str) and x.strip() for x in accs)):
        p.append("instagram_replies.accounts must be a list of your Instagram accounts' short names, like "
                 "[allthings, gamingthings].")
    d = r.get("delay_minutes")
    if d is not None and not (isinstance(d, list) and len(d) == 2 and all(isinstance(x, int) and not isinstance(x, bool)
                                                                          for x in d) and 0 <= d[0] <= d[1] <= 1440):
        p.append("instagram_replies.delay_minutes must be two numbers of minutes, like [10, 60].")
    for key, low, high in (("max_per_hour", 1, 60), ("max_per_day", 1, 500), ("per_thread", 1, 5),
                           ("post_days", 1, 30), ("backlog_days", 0, 7), ("read_minutes", 5, 720)):
        v = r.get(key)
        if v is not None and (not isinstance(v, int) or isinstance(v, bool) or not low <= v <= high):
            p.append(f"instagram_replies.{key} must be a whole number from {low} to {high}.")
    return p


def _check_yt_replies(r) -> list[str]:
    """youtube_replies (1.8.0)."""
    if r is None:
        return []
    if not isinstance(r, dict):
        return ["youtube_replies must be a block of lines."]
    p = []
    for key in ("on", "hide_abuse"):
        if r.get(key) is not None and not isinstance(r.get(key), bool):
            p.append(f"youtube_replies.{key} must be true or false.")
    chans = r.get("channels")
    if chans is not None and (not isinstance(chans, list) or not all(isinstance(x, str) and x.strip() for x in chans)):
        p.append("youtube_replies.channels must be a list of your channels' short names, like [riyacooks, riyaanime].")
    d = r.get("delay_minutes")
    if d is not None and not (isinstance(d, list) and len(d) == 2 and all(isinstance(x, int) and not isinstance(x, bool)
                                                                          for x in d) and 0 <= d[0] <= d[1] <= 1440):
        p.append("youtube_replies.delay_minutes must be two numbers of minutes, like [10, 60].")
    for key, low, high in (("max_per_hour", 1, 60), ("max_per_day", 1, 190), ("per_thread", 1, 5),
                           ("backlog_days", 0, 7), ("read_minutes", 10, 720), ("points_per_day", 100, 10000)):
        v = r.get(key)
        if v is not None and (not isinstance(v, int) or isinstance(v, bool) or not low <= v <= high):
            p.append(f"youtube_replies.{key} must be a whole number from {low} to {high}.")
    if r.get("video_model") is not None and not str(r.get("video_model")).strip():
        p.append("youtube_replies.video_model must be a Gemini model name, like gemini-3.5-flash.")
    return p


def _check_jobs(jobs) -> list[str]:
    """scout.jobs.priority and scout.jobs.apply (1.5.0)."""
    if not isinstance(jobs, dict):
        return []
    p = []
    if jobs.get("fde") is not None and not isinstance(jobs.get("fde"), bool):
        p.append("scout.jobs.fde must be true (read Vidur's list of FDE company boards too) or false.")
    if jobs.get("hn") is not None and not isinstance(jobs.get("hn"), bool):
        p.append("scout.jobs.hn must be true (read Hacker News' monthly Who is hiring? thread) or false.")
    yrs = jobs.get("experience_years")
    if yrs is not None and (not isinstance(yrs, (int, float)) or isinstance(yrs, bool) or not 0 <= yrs <= 50):
        p.append("scout.jobs.experience_years must be a number from 0 to 50, like 2.5.")
    first = jobs.get("priority")
    if first is not None and (not isinstance(first, list) or not all(isinstance(x, str) and x.strip() for x in first)):
        p.append("scout.jobs.priority must be a list of roles, like [forward deployed, full stack].")
    a = jobs.get("apply")
    if a is None:
        return p
    if not isinstance(a, dict):
        return p + ["scout.jobs.apply must be a block of lines."]
    if a.get("email") is not None and not isinstance(a.get("email"), bool):
        p.append("scout.jobs.apply.email must be true or false.")
    for key, low, high in (("per_day", 0, 20), ("min_fit", 0, 10), ("ready", 0, 10)):
        v = a.get(key)
        if v is not None and (not isinstance(v, (int, float)) or isinstance(v, bool) or not low <= v <= high):
            p.append(f"scout.jobs.apply.{key} must be a number from {low} to {high}.")
    for key in ("resume", "sign_off"):
        if a.get(key) is not None and not isinstance(a.get(key), str):
            p.append(f"scout.jobs.apply.{key} must be text, in quotes.")
    if isinstance(a.get("resume"), str) and (a["resume"].startswith("/") or ".." in a["resume"]):
        p.append("scout.jobs.apply.resume must be a file inside Vidur's data folder, like cards/resume.pdf.")
    return p


def _check_ig_posts(posts, med) -> list[str]:
    """instagram.posts (the posts Vidur makes himself) and instagram.media (where their pictures go online)."""
    p = []
    if posts is None:
        return p
    if not isinstance(posts, dict):
        return ["instagram.posts must be a block of lines."]
    for key, low, high in (("preview_minutes", 20, 180), ("searches_per_day", 0, 1000), ("carousels_per_day", 0, 3)):
        v = posts.get(key)
        if v is not None and (not isinstance(v, int) or isinstance(v, bool) or not low <= v <= high):
            p.append(f"instagram.posts.{key} must be a whole number from {low} to {high}.")
    sources = posts.get("picture_from")
    if sources is not None and (not isinstance(sources, list) or not all(
            x in ("tmdb", "steam", "article", "search") for x in sources)):
        p.append("instagram.posts.picture_from must be a list of: tmdb, steam, article, search.")
    accounts = posts.get("accounts") or {}
    if not isinstance(accounts, dict):
        return p + ["instagram.posts.accounts must list accounts by their name (like mychannel:)."]
    for slug, a in accounts.items():
        where = f"instagram.posts.accounts.{slug}"
        if not isinstance(a, dict):
            p.append(f"{where} must be a block of lines (times, topic …).")
            continue
        times = a.get("times") or []
        if not isinstance(times, list) or len(times) > 6 or \
                not all(re.fullmatch(r"([01]?\d|2[0-3]):[0-5]\d", str(x)) for x in times):
            p.append(f"{where}.times must be a list of up to 6 times like \"10:00\".")
        if not str(a.get("topic") or "").strip():
            p.append(f"{where}.topic must say in a sentence what the account posts about.")
        for key in ("searches", "hashtags", "news_from"):
            if a.get(key) is not None and (not isinstance(a[key], list) or not all(isinstance(x, str) for x in a[key])):
                p.append(f"{where}.{key} must be a list of words in quotes.")
        if a.get("channel") is not None and not isinstance(a.get("channel"), bool):
            p.append(f"{where}.channel must be true (its posts also go to publish.telegram_channel) or false.")
        colours = a.get("colours")
        if colours is not None and (not isinstance(colours, dict) or not all(
                k in ("bg", "fg", "muted", "accent") and re.fullmatch(r"#[0-9A-Fa-f]{6}", str(v))
                for k, v in colours.items())):
            p.append(f"{where}.colours takes bg, fg, muted and accent, each like \"#1EA7FF\".")
    if isinstance(med, dict):
        url = str(med.get("url") or "")
        if url and not url.startswith("https://"):
            p.append("instagram.media.url must start with https://")
        keep = med.get("keep_days")
        if keep is not None and (not isinstance(keep, int) or isinstance(keep, bool) or not 1 <= keep <= 60):
            p.append("instagram.media.keep_days must be a whole number of days from 1 to 60.")
        who = str(med.get("author") or "").strip()
        if who and not re.fullmatch(r"(.+?)\s*<([^<>\s]+@[^<>\s]+)>", who):
            p.append('instagram.media.author must look like "name <address>", e.g. "riya <123+riya@users.noreply.'
                     'github.com>".')
    return p


TIME = r"([01]?\d|2[0-3]):[0-5]\d"


def _check_ig_memes(m) -> list[str]:
    """instagram.memes (1.12.0): the memes Vidur posts himself."""
    if m is None:
        return []
    if not isinstance(m, dict):
        return ["instagram.memes must be a block of lines."]
    p = []
    for key in ("on", "hot", "pause_on_tragedy", "weekly"):
        if m.get(key) is not None and not isinstance(m[key], bool):
            p.append(f"instagram.memes.{key} must be true or false.")
    for key, low, high in (("preview_minutes", 10, 120), ("per_day", 0, 6)):
        v = m.get(key)
        if v is not None and (not isinstance(v, int) or isinstance(v, bool) or not low <= v <= high):
            p.append(f"instagram.memes.{key} must be a whole number from {low} to {high}.")

    def times_ok(t) -> bool:
        return isinstance(t, list) and len(t) <= 6 and all(re.fullmatch(TIME, str(x)) for x in t)

    if m.get("times") is not None and not times_ok(m["times"]):
        p.append('instagram.memes.times must be a list of up to 6 times like "13:00".')
    accounts = m.get("accounts")
    if accounts is not None:
        if not isinstance(accounts, dict):
            p.append("instagram.memes.accounts must list accounts by their name (like mychannel:).")
        else:
            for slug, a in accounts.items():
                if not isinstance(a, dict) or (a.get("times") is not None and not times_ok(a["times"])) or \
                        (a.get("on") is not None and not isinstance(a["on"], bool)) or \
                        (a.get("niche") is not None and not (isinstance(a["niche"], str) and 3 <= len(a["niche"]) <= 300)) or \
                        (a.get("name") is not None and not (isinstance(a["name"], str) and 2 <= len(a["name"]) <= 40)):
                    p.append(f'instagram.memes.accounts.{slug} takes times (like ["13:00", "22:00"]), on '
                             f'(true or false), niche (the page\'s world, in a few words) and name (the name on '
                             f'its memes, like ALL THINGS).')
    rp = m.get("reels_per_day")
    if rp is not None and (isinstance(rp, bool) or not isinstance(rp, int) or not 0 <= rp <= 3):
        p.append("instagram.memes.reels_per_day must be 0 to 3 (GIF meme Reels a day per account; 0 turns them off).")
    rt = m.get("reel_time")
    if rt is not None and not (isinstance(rt, str) and times_ok([rt])):
        p.append('instagram.memes.reel_time must be a time like "18:00" (each next account comes 30 minutes later).')
    ex = m.get("experiments")             # one meme a day per page in a new style (12 Dec 2026)
    if ex is not None and (not isinstance(ex, dict) or
                           (ex.get("on") is not None and not isinstance(ex["on"], bool)) or
                           (ex.get("per_day") is not None and (isinstance(ex["per_day"], bool) or
                                                               not isinstance(ex["per_day"], int) or
                                                               not 0 <= ex["per_day"] <= 2)) or
                           (ex.get("time") is not None and not (isinstance(ex["time"], str) and times_ok([ex["time"]])))):
        p.append('instagram.memes.experiments takes on (true or false), per_day (0 to 2 a day per page) and time '
                 '(like "19:00"; each next page 30 minutes later).')
    fl = m.get("floor")
    if fl is not None and (isinstance(fl, bool) or not isinstance(fl, (int, float)) or not 1 <= fl <= 10):
        p.append("instagram.memes.floor must be a number from 1 to 10 (the judge's score a meme needs to go out).")
    lem = m.get("lemmy")
    if lem is not None and (not isinstance(lem, list) or not all(
            isinstance(x, str) and re.fullmatch(r"[A-Za-z0-9_]{1,60}@[A-Za-z0-9.-]{3,80}", x.strip()) for x in lem)):
        p.append('instagram.memes.lemmy must be a list of communities like "programmer_humor@programming.dev".')
    watch = m.get("watch")
    if watch is not None and (not isinstance(watch, list) or not all(
            isinstance(x, str) and re.fullmatch(r"@?[A-Za-z0-9._]{1,30}", x.strip()) for x in watch)):
        p.append("instagram.memes.watch must be a list of Instagram usernames in quotes.")
    return p


def _check_reel_music(r) -> list[str]:
    """instagram.reels.music (music on every Reel, 9 Dec 2026): on is true or false."""
    if r is None:
        return []
    if not isinstance(r, dict):
        return ["instagram.reels must be a block of lines."]
    m = r.get("music")
    if m is None:
        return []
    if not isinstance(m, dict):
        return ["instagram.reels.music must be a block of lines, like: music: {on: true}"]
    if m.get("on") is not None and not isinstance(m["on"], bool):
        return ["instagram.reels.music.on must be true or false (a trending song on every Reel, or none)."]
    return []


def _check_autodm_defaults(d) -> list[str]:
    """instagram.autodm_defaults: the default texts, the thank-yous, the days, the hourly ceiling, the AI calls a day."""
    where = "instagram.autodm_defaults"
    if not isinstance(d, dict):
        return [f"{where} must be a section with its own lines under it (message, public_reply, thanks …)."]
    p = []
    for key, most in (("message", 1000), ("public_reply", 300)):
        v = d.get(key)
        if not isinstance(v, str) or not v.strip():
            p.append(f"{where}.{key} must be text, in quotes.")
        elif len(v) > most:
            p.append(f"{where}.{key} must be {most} characters or fewer.")
    thanks = d.get("thanks")
    if (not isinstance(thanks, list) or not thanks
            or any(not isinstance(t, str) or not t.strip() or len(t) > 200 for t in thanks)):
        p.append(f"{where}.thanks must be a list of short thank-you texts (each 200 characters or fewer).")
    days = d.get("days")
    if not isinstance(days, (int, float)) or isinstance(days, bool) or not 0 < days <= 30:
        p.append(f"{where}.days must be a number above 0 and at most 30.")
    quiet = d.get("quiet_hours", 24)
    if not isinstance(quiet, (int, float)) or isinstance(quiet, bool) or not 1 <= quiet <= 168:
        p.append(f"{where}.quiet_hours must be a number from 1 to 168 (an auto-DM stops after that many hours with no "
                 "new comment).")
    hourly = d.get("max_per_hour")
    if not isinstance(hourly, int) or isinstance(hourly, bool) or not 3 <= hourly <= 750:
        p.append(f"{where}.max_per_hour must be a whole number from 3 to 750 (DMs, replies and hides an hour, for all "
                 "auto-DMs).")
    calls = d.get("ai_calls_per_day")
    if not isinstance(calls, int) or isinstance(calls, bool) or not 0 <= calls <= 1000:
        p.append(f"{where}.ai_calls_per_day must be a whole number from 0 to 1000 (0: no AI replies).")
    searches = d.get("web_searches_per_day")
    if not isinstance(searches, int) or isinstance(searches, bool) or not 0 <= searches <= 1000:
        p.append(f"{where}.web_searches_per_day must be a whole number from 0 to 1000 (0: no web search).")
    return p


def _check_autodm(a) -> list[str]:
    """The Instagram auto-DMs' settings (instagram.autodm): one section per auto-DM, under its name."""
    if not isinstance(a, dict):
        return ["instagram.autodm must be a section with one section per auto-DM under it (like oracle:)."]
    p, seen = [], set()
    for name, job in a.items():
        where = f"instagram.autodm.{name}"
        if not re.fullmatch(r"[A-Za-z0-9-]+", str(name)):
            p.append(f"{where}: an auto-DM's name may have only letters, digits and dashes, like oracle.")
            continue
        if str(name).lower() in seen:
            p.append(f"{where}: two auto-DMs have this name.")
        seen.add(str(name).lower())
        if not isinstance(job, dict):
            p.append(f"{where} must be a section with its own lines under it (account, post, message …).")
            continue
        for key in ("account", "post", "message", "public_reply", "until"):
            if job.get(key) is not None and not isinstance(job.get(key), str):
                p.append(f"{where}.{key} must be text, in quotes.")
        if len(str(job.get("message") or "")) > 1000:      # a missing account, post or text is told by /autodm, not
            p.append(f"{where}.message must be 1000 characters or fewer.")   # here, so a half-filled block never
        if len(str(job.get("public_reply") or "")) > 300:                    # stops the rest of Vidur
            p.append(f"{where}.public_reply must be 300 characters or fewer.")
        until = str(job.get("until") or "").strip()
        if until:
            try:
                dt.datetime.fromisoformat(until)
            except ValueError:
                p.append(f"{where}.until '{until}' must be a time like \"2026-12-11 09:00\".")
        days = job.get("days", 2)
        if not isinstance(days, (int, float)) or isinstance(days, bool) or not 0 < days <= 30:
            p.append(f"{where}.days must be a number above 0 and at most 30 (no longer used since 1.16.2: an auto-DM "
                     "stops after a day with no new comment).")
        pace = job.get("pace_seconds", 20)
        if not isinstance(pace, (int, float)) or isinstance(pace, bool) or not 0 <= pace <= 120:
            p.append(f"{where}.pace_seconds must be a number from 0 to 120.")
        most = job.get("max_per_run", 150)
        if not isinstance(most, int) or isinstance(most, bool) or not 1 <= most <= 1000:
            p.append(f"{where}.max_per_run must be a whole number from 1 to 1000.")
        hourly = job.get("max_per_hour", 120)
        if not isinstance(hourly, int) or isinstance(hourly, bool) or not 1 <= hourly <= 750:
            p.append(f"{where}.max_per_hour must be a whole number from 1 to 750 (DMs, replies and hides an hour, for "
                     "all auto-DMs).")
    return p


class Settings:
    """The settings, with the defaults filled in."""

    def __init__(self, data: dict | None = None, path: Path | None = None):
        self.data = _merge(DEFAULTS, data or {})
        self.path = path

    def get(self, dotted: str, default=None):
        v = self.data
        for part in dotted.split("."):
            if not isinstance(v, dict) or part not in v:
                return default
            v = v[part]
        return v

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.get("hours.timezone"))

    def channels(self, role: str | None = None) -> list[dict]:
        """The owner's channels (role "own") and the ones they follow ("watch"), one entry per channel."""
        out, seen = [], set()
        for c in self.get("content.channels", []):
            own = self._channel(c, "own", c.get("niche", ""), None)
            entries = [own] + [self._channel(w, "watch", w.get("niche") or c.get("niche", ""), own["slug"])
                               for w in c.get("watch") or []]
            for e in entries:
                if e["ref"] not in seen:
                    seen.add(e["ref"])
                    out.append(e)
        return [c for c in out if role in (None, c["role"])]

    @staticmethod
    def _channel(c: dict, role: str, niche: str, follows: str | None) -> dict:
        kind, ref = parse_youtube(c.get("youtube"))
        return {
            "slug": slug(c.get("slug") or c["name"]), "name": str(c["name"]).strip(), "role": role,
            "niche": str(niche).strip(), "follows": follows, "ref": ref,
            "youtube_id": ref if kind == "id" else None, "handle": ref if kind == "handle" else None,
            "news": [{"q": str(n["q"]).strip(), "lang": n.get("lang", "en")} for n in c.get("news") or []],
            "calendars": list(c.get("calendars") or []), "note": c.get("note", ""),
            "lean": c.get("lean", "shorts"), "ypp": c.get("ypp") is True, "find": [str(q).strip() for q in c.get("find") or []],
            "ignore_before": parse_date((c.get("ignore") or {}).get("before")) if (c.get("ignore") or {}).get(
                "before") is not None else None,
            "ignore_words": [str(w).lower().strip() for w in (c.get("ignore") or {}).get("words") or []],
            "fit_confidence": (c.get("fit") or {}).get("confidence", "normal"),
            "fit_why": str((c.get("fit") or {}).get("why", "")).strip(),
            "via": "api", "pinned": True,
        }

    def releases(self) -> list[dict]:
        return sorted(({"title": str(r["title"]).strip(), "date": parse_date(r["date"]),
                        "niche": str(r.get("niche", "")).strip()} for r in self.get("releases", [])),
                      key=lambda r: r["date"])


def _read_yaml(text: str):
    """PyYAML where it is installed (the laptop); inside Hermes, the ruamel.yaml library Hermes itself carries."""
    try:
        import yaml
        return _on_off_keys(yaml.safe_load(text))
    except ImportError:
        pass
    try:
        from ruamel.yaml import YAML
    except ImportError:
        raise SettingsError("The settings file is YAML and needs the PyYAML library: pip install pyyaml") from None
    return _plain(YAML(typ="safe", pure=True).load(text))


def _on_off_keys(value):
    """PyYAML reads a key written `on:` or `off:` as True or False (old YAML rules); it is the word again here."""
    if isinstance(value, dict):
        return {("on" if k is True else "off" if k is False else k): _on_off_keys(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_on_off_keys(v) for v in value]
    return value


def _plain(value):
    """ruamel's own list and dict types, turned into plain ones."""
    if isinstance(value, dict):
        return {str(k): _plain(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_plain(v) for v in value]
    return value


CHAT_FILE = "settings-chat.json"   # what he changed in the chat (1.15.0, chatctl.py), read over vidur.yaml


def read_file(path: str | Path) -> dict:
    """vidur.yaml as it is on disk, without his chat's changes."""
    path = Path(path).expanduser()
    if not path.exists():
        raise SettingsError(f"No settings file at {path}. Copy settings/vidur.example.yaml there and fill it in.")
    try:
        data = _read_yaml(path.read_text(encoding="utf-8")) or {}
    except SettingsError:
        raise
    except Exception as e:      # the YAML library's own error, whichever library it is
        raise SettingsError(f"The settings file {path} can't be read as YAML:\n{e}") from None
    if not isinstance(data, dict):
        raise SettingsError("\n".join(check(data)))
    return data


def merged(data: dict) -> dict:
    """The settings data with the defaults filled in."""
    return _merge(DEFAULTS, data)


def with_chat(data: dict, path: Path) -> dict:
    """The settings with his chat's changes on top (settings-chat.json next to vidur.yaml). A file that can't be
    read, or changes that no longer pass the checks (vidur.yaml changed under them), are left out: Vidur keeps
    running on vidur.yaml alone."""
    try:
        over = json.loads((path.parent / CHAT_FILE).read_text(encoding="utf-8"))
        values = over.get("values") if isinstance(over, dict) else None
    except (OSError, ValueError):
        return data
    if not isinstance(values, dict) or not values:
        return data
    out = json.loads(json.dumps(data))
    for dotted, value in values.items():
        parts, v = str(dotted).split("."), out
        for part in parts[:-1]:
            if not isinstance(v.get(part), dict):
                v[part] = {}
            v = v[part]
        v[parts[-1]] = value
    return out if not check(_merge(DEFAULTS, out)) else data


def load(path: str | Path) -> Settings:
    path = Path(path).expanduser()
    data = read_file(path)
    problems = check(_merge(DEFAULTS, data))
    if problems:
        raise SettingsError("\n".join(problems))
    return Settings(with_chat(data, path), path)
