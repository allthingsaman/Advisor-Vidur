"""Vidur by hand, on the laptop or the server:

    python -m vidur status              what is set up, what was collected, limits used today
    python -m vidur check               read the settings file and say what is wrong with it
    python -m vidur collect             read every source into the database
    python -m vidur collect --only news,trends
    python -m vidur brief               the facts for the morning brief
    python -m vidur watch find          search YouTube for channels worth watching, and add the best
                                        (--again: judge the ones found before again, without a new search)
    python -m vidur watch list          who is watched for each of your channels (--all: also found and dropped)
    python -m vidur watch add REF --for CHANNEL      watch a channel you name (a found name, UC… id, @handle, link)
    python -m vidur watch drop NAME     stop watching a channel, for good
    python -m vidur watch history --since 2026-09-01   read every watched channel's videos back to that date
    python -m vidur label               the free AI labels new video titles: topic and kind (--since, --limit)
    python -m vidur ideas               this week's ideas with ratings (--new: work them out again first)
    python -m vidur check-ratings       test the ratings on a past month (--month 2026-11 --tune 2026-10)
    python -m vidur pack G12            write the script pack for one idea, for Claude Code
    python -m vidur alerts              what is hot right now (nothing sent); --replay 4 tests the rules on past days
    python -m vidur connect youtube     sign in to your channels on Google's page (read-only), one after another
    python -m vidur connect status      which of your channels are connected
    python -m vidur connect remove CHANNEL    disconnect one channel (its short name)
    python -m vidur numbers             your channels' own numbers: watch hours, Shorts views, subscribers, sources
    python -m vidur voice               how you talk on camera, measured from transcripts of your own videos
    python -m vidur title "gaming: GTA 6 ka leak | MAP LEAK"    check a title and its thumbnail text
    python -m vidur week                the weekly plan for the 7 days from tomorrow, as an HTML and a Markdown file
                                        (--new-ideas: make the week's ideas again first)
    python -m vidur timing [CHANNEL]    when to post, from the data
    python -m vidur audit [CHANNEL]     each channel's last 28 days against fixed rules, ending in one fix
    python -m vidur comments [CHANNEL]  what viewers asked, corrected and questioned (--sort: sort new ones first)
    python -m vidur hitrate             did the ideas you took become videos, and did they hit
    python -m vidur calls [DAYS]        every AI call by model and by step (ok, limit, busy, cut off)
    python -m vidur daily               the 9 AM report: yesterday per channel, the pace to 1 Feb, today's work
                                        (--no-ai: without the two lines of advice)
    python -m vidur score [CHANNEL]     the scoreboard: the last 7 days per channel, Instagram, GitHub
    python -m vidur monetise [CHANNEL]  the monetisation tracker: both bars, the date at this pace, what 1 Feb needs
    python -m vidur goals               this week's goals and how far along they are
    python -m vidur goal "gaming: 5 shorts a week"   set a goal (goal drop N removes one)
    python -m vidur review              the Sunday business review of the week that ended (--no-ai)
    python -m vidur connect instagram CHANNEL   sign in one Instagram account (paste the address back)
    python -m vidur connect linkedin    sign in to LinkedIn so /post can post on your profile (paste the address back)
    python -m vidur worklog scan        add your projects' git commit lines of the last 7 days to the work log
    python -m vidur worklog add "ClipKaro: round logos for every brand"    add one note by hand
    python -m vidur worklog show        the work log of the last 14 days
    python -m vidur transcripts         pack ClipKaro's transcripts of your videos for the server (--from FOLDER)
    python -m vidur memes               the memes: status, radar (read the trends now), moments, warm N
    python -m vidur ytreplies           the comment replies: on or off per channel, the last ones (on/off CHANNEL)
    python -m vidur igreplies           the Instagram comment replies: on or off per account (on/off ACCOUNT)
    python -m vidur important           his alerts bot: is it set up and working? ("test" sends it a test message)
    python -m vidur linkedin ["about"]  write a LinkedIn draft in your voice (saved as a draft; /post publishes it)
    python -m vidur publish-due         post the drafts whose time has come (the timed job vidur-publish runs this)
    python -m vidur scout               the daily watches: Clip Scout, tech news, jobs and his own keyword watches
    python -m vidur scout clips         one watch's list now (clips, news, jobs, repos, W1 …); nothing is sent or remembered
                                        (--no-ai: without the AI's check of clips and the "why" lines of news)
    python -m vidur repos               the repo watch: how it stands (tasks · check LINK · new · open N · log [DAYS] ·
                                        done N: its task is written · night: judge what waits now)
    python -m vidur learned             what Vidur has learned: your rules, the ideas you take, clips, LinkedIn results
    python -m vidur rule "linkedin: 'journey' mat likho"    save a rule (rule alone lists them; rule drop N)
    python -m vidur music todo          the songs from YouTube his laptop should download (JSON; scripts/music.sh)
    python -m vidur music done ID       the song for a request is here: mix it into its Reel, send the card again
    python -m vidur music failed ID "reason"   the laptop couldn't download it: he hears why in his chat

Nothing here ever prints a key: keys are shown by name only.
"""
from __future__ import annotations

import argparse
import calendar
import datetime as dt
import sys
import time
from pathlib import Path

from . import (__version__, alerts, audit, brief, cards, channels, collect, comments, connections, daily, db, goals,
               hitrate, ideas, instagram, label, learn, monetise, pack, paths, ratingcheck, review, scoreboard,
               settings as settings_mod, talk, timing, titles, watch, week, worklog)
from .publish import drafts, linkedin, writer
from .scout import watches as scout
from .collect import analytics
from .keys import KeyPool, scrub


def main(argv: list[str] | None = None, out=None) -> int:
    out = out or sys.stdout
    say = lambda line="": print(scrub(line), file=out)   # noqa: E731  (one place where everything is scrubbed)

    parser = argparse.ArgumentParser(prog="vidur", description="Vidur's core, by hand.")
    parser.add_argument("--home", help="the folder with vidur.yaml and vidur.db (default: found by itself)")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("status", help="what is set up, what was collected, limits used today")
    sub.add_parser("check", help="read the settings file and say what is wrong with it")
    p = sub.add_parser("collect", help="read every source into the database")
    p.add_argument("--only", help="only these parts, comma-separated: " + ", ".join(collect.PARTS))
    sub.add_parser("brief", help="the facts for the morning brief")
    p = sub.add_parser("watch", help="the watch list Vidur grows: find, list, add, drop, history")
    p.add_argument("action", choices=("find", "list", "add", "drop", "history"))
    p.add_argument("name", nargs="?", help="for add and drop: the channel")
    p.add_argument("--for", dest="follows", help="for add: which of your channels it is watched for (its short name); for find: only this channel")
    p.add_argument("--all", action="store_true", help="for list: also the found and the dropped ones")
    p.add_argument("--since", help="for history: a date like 2026-09-01")
    p.add_argument("--again", action="store_true", help="for find: judge the channels found before again, no new search")
    p = sub.add_parser("label", help="have the free AI label new video titles with their topic and kind")
    p.add_argument("--since", help="label videos published since this date (default: 90 days back)")
    p.add_argument("--limit", type=int, help="stop after about this many titles")
    p = sub.add_parser("ideas", help="this week's ideas with ratings")
    p.add_argument("--new", action="store_true", help="work the list out again from the newest data first")
    p.add_argument("--no-ai", action="store_true", help="with --new: plain working titles, no AI call")
    p.add_argument("--no-news", action="store_true", help="with --new: don't ask the news about each topic")
    p = sub.add_parser("check-ratings", help="test the ratings on a past month")
    p.add_argument("--month", help="the month to test on, like 2026-11 (default: last month)")
    p.add_argument("--tune", help="the month the weights are tuned on (default: the month before that)")
    p.add_argument("--no-news", action="store_true", help="don't ask the news about each topic")
    p = sub.add_parser("connect", help="read-only connections to your own YouTube channels")
    p.add_argument("action", choices=("youtube", "instagram", "linkedin", "status", "remove"))
    p.add_argument("channel", nargs="?", help="for instagram and remove: the channel's short name")
    p.add_argument("--instagram", action="store_true", help="for remove: the channel's Instagram account")
    p.add_argument("--linkedin", action="store_true", help="for remove: your LinkedIn sign-in")
    p.add_argument("--once", action="store_true", help="for youtube: one sign-in only")
    p.add_argument("--minutes", type=float, default=5, help="for youtube: how long to wait for each sign-in")
    p.add_argument("--same-browser", action="store_true",
                   help="for youtube: use your usual browser, not a fresh empty window for each sign-in")
    p.add_argument("--replies", action="store_true",
                   help="for youtube: sign in again each channel whose sign-in can't reply to comments yet")
    p.add_argument("--port", type=int, default=0, help="for youtube: listen on this port (on a server, over SSH)")
    p.add_argument("--no-browser", action="store_true", help="for youtube: only print the address to open")
    sub.add_parser("numbers", help="your channels' own numbers, from the read-only connection")
    p = sub.add_parser("pack", help="write the script pack for one idea, for Claude Code")
    p.add_argument("idea", help="the idea's id, like G12")
    p.add_argument("--no-search", action="store_true", help="skip the one YouTube search")
    p = sub.add_parser("alerts", help="what is hot right now (nothing is sent or saved); --replay tests the rules")
    p.add_argument("--replay", type=int, metavar="DAYS", help="run the rules on the past DAYS days' slots instead")
    sub.add_parser("voice", help="how you talk on camera, measured from transcripts of your own videos")
    p = sub.add_parser("title", help="check a title and its thumbnail text against plain rules and the niche")
    p.add_argument("text", nargs="+", help='"[channel:] <title> | <thumbnail text>"')
    p = sub.add_parser("daily", help="the 9 AM report: yesterday per channel, the pace to the goal date, today's work")
    p.add_argument("--no-ai", action="store_true", help="without the two lines of advice")
    for name, what in (("score", "the scoreboard: the last 7 days per channel, Instagram, GitHub"),
                       ("monetise", "the monetisation tracker: both bars, the date at this pace, what 1 Feb needs")):
        p = sub.add_parser(name, help=what)
        p.add_argument("channel", nargs="?", help="one channel (gaming, anime, movies ...); all when left out")
    sub.add_parser("goals", help="this week's goals and how far along they are")
    p = sub.add_parser("goal", help='set a goal ("gaming: 5 shorts a week"), or "drop N"')
    p.add_argument("text", nargs="+")
    p = sub.add_parser("review", help="the Sunday business review of the week that ended")
    p.add_argument("--no-ai", action="store_true", help="without the decision line on top")
    p = sub.add_parser("week", help="the weekly plan for the 7 days from tomorrow (HTML and Markdown files)")
    p.add_argument("--new-ideas", action="store_true", help="make the week's ideas again first")
    for name, what in (("timing", "when to post, from the data"),
                       ("audit", "each channel's last 28 days against fixed rules, ending in one fix"),
                       ("comments", "what viewers asked, corrected and questioned on your videos")):
        p = sub.add_parser(name, help=what)
        p.add_argument("channel", nargs="?", help="one channel only: gaming, movies, anime ...")
        if name == "comments":
            p.add_argument("--sort", action="store_true", help="have the free AI sort new comments, then make ideas")
    sub.add_parser("hitrate", help="did the ideas you took become videos, and did they hit")
    p = sub.add_parser("calls", help="every AI call by model and by step, with what it came to (ok, limit, busy, cut)")
    p.add_argument("days", nargs="?", type=int, default=2, help="how many days, newest first (default 2)")
    p = sub.add_parser("worklog", help="the work log LinkedIn drafts are written from: scan, add, show")
    p.add_argument("action", choices=("scan", "add", "show"))
    p.add_argument("text", nargs="*", help='for add: "Project: what you did"')
    p.add_argument("--days", type=int, default=7, help="for scan: how many days of git history (default 7)")
    p.add_argument("--folder", help="for scan: the folder of git projects (default: linkedin.work_folder)")
    p = sub.add_parser("transcripts", help="pack ClipKaro's transcripts of your videos for the server")
    p.add_argument("--from", dest="source", default="~/Desktop/Vishwakarma/ClipKaro/output",
                   help="ClipKaro's output folder (default ~/Desktop/Vishwakarma/ClipKaro/output)")
    p = sub.add_parser("memes", help="the memes Vidur runs: status, radar (read the trends now), moments, warm N")
    p.add_argument("words", nargs="*")
    p = sub.add_parser("ytreplies", help="the replies to comments on your videos: status, on/off CHANNEL")
    p.add_argument("words", nargs="*", help="on CHANNEL or off CHANNEL")
    p = sub.add_parser("igreplies", help="the replies to comments on your Instagram posts: status, on/off ACCOUNT")
    p.add_argument("words", nargs="*", help="on ACCOUNT or off ACCOUNT")
    p = sub.add_parser("important", help="his alerts bot: status, or test (sends a test message)")
    p.add_argument("words", nargs="*", help="test")
    p = sub.add_parser("linkedin", help="write a LinkedIn draft in your voice (it is only saved; /post publishes it)")
    p.add_argument("about", nargs="*", help="what it should be about, in your words (optional)")
    sub.add_parser("publish-due", help="post the drafts whose time has come")
    p = sub.add_parser("scout", help="the daily watches; one watch's list now (nothing is sent or remembered)")
    p.add_argument("which", nargs="?", default="list", help="list (default), clips, news, jobs, repos, or W1 …")
    p.add_argument("--no-ai", action="store_true", help="without the AI's check of clips and the 'why' lines")
    p = sub.add_parser("repos", help="the repo watch: status, tasks, check LINK, new, open N, log [DAYS], done N, night")
    p.add_argument("words", nargs="*")
    sub.add_parser("learned", help="what Vidur has learned about you")
    p = sub.add_parser("rule", help="your rules: rule \"place: words\", rule drop N, rule on N; alone it lists them")
    p.add_argument("words", nargs="*")
    p = sub.add_parser("make", help="make an Instagram post, meme or GIF meme Reel now on a topic; its card goes to "
                                    "your chat (make post gamingthings GTA 6 trailer --at 8pm)")
    p.add_argument("kind", choices=["post", "meme", "reel"])
    p.add_argument("account", help="the account: allthings, gamingthings, or its name")
    p.add_argument("topic", nargs="*", help="what it is about")
    p.add_argument("--at", default="", help="when it goes out unless you tap Skip; without it, it waits for your tap")
    p.add_argument("--tell", action="store_true", help="also send the result line (or why it failed) to your chat")
    p = sub.add_parser("music", help="songs on the Reels: todo (the laptop's list), done ID, failed ID \"reason\"")
    p.add_argument("words", nargs="*")
    args = parser.parse_args(argv)

    home = paths.home(args.home)
    try:
        settings = settings_mod.load(home / paths.SETTINGS_FILE)
    except settings_mod.SettingsError as e:
        say(f"Settings: {home / paths.SETTINGS_FILE}")
        for line in str(e).splitlines():
            say(f"  ✗ {line}")
        return 2
    if args.command == "check":
        own, watch = settings.channels("own"), settings.channels("watch")
        say(f"Settings are fine: {home / paths.SETTINGS_FILE}")
        say(f"  {len(own)} channel(s) of yours, {len(watch)} you follow, "
            f"{sum(len(c['news']) for c in own)} news searches, {len(settings.releases())} release date(s).")
        return 0

    conn = db.connect(home / paths.DB_FILE)
    try:
        pool = KeyPool.from_env(settings, conn)
        if args.command == "status":
            return _status(say, home, settings, conn, pool)
        if args.command == "collect":
            only = [x.strip() for x in args.only.split(",") if x.strip()] if args.only else None
            unknown = [x for x in only or [] if x not in collect.PARTS]
            if unknown:
                say(f"Not a part of the collect: {', '.join(unknown)}. Parts: {', '.join(collect.PARTS)}.")
                return 2
            results = collect.run(settings, conn, pool, only, home=home)
            for r in results:
                say(f"{'✓' if r['ok'] else '✗'} {r['part']}: {r['note']}")
            return 0 if all(r["ok"] for r in results) else 1
        if args.command == "brief":
            say(brief.text(brief.facts(settings, conn, pool)))
            return 0
        if args.command == "watch":
            return _watch(say, args, settings, conn, pool)
        if args.command == "connect":
            return _connect(say, args, settings, conn, home)
        if args.command == "numbers":
            say(analytics.text(analytics.numbers(settings, conn, home)))
            return 0
        if args.command == "ideas":
            if args.new:
                got = ideas.make(settings, conn, pool, use_ai=not args.no_ai, ask_news=not args.no_news)
                for problem in got["problems"]:
                    say(f"✗ {problem}")
                if got["unlabelled"]:
                    say(f"Note: {got['unlabelled']} recent videos have no label yet and were not used. "
                        "Run: python -m vidur label")
            say(ideas.text(settings, conn))
            return 0
        if args.command == "alerts":
            if args.replay:
                say(alerts.replay_text(alerts.replay(settings, conn, pool, days=args.replay)))
                return 0
            found, problems = alerts.find(settings, conn, pool, int(time.time()))
            say(f"Hot right now ({len(found)}; nothing is sent or saved; alerts are "
                f"{'OFF' if alerts.is_off(conn) else 'on'}):")
            for n, c in enumerate(found, 1):
                say(f"\n{n}. " + "\n".join(alerts.item_lines(settings, conn, c, None)))
            for problem in problems:
                say(f"✗ {problem}")
            return 0
        if args.command == "title":
            try:
                say(titles.message(settings, titles.check(settings, conn, " ".join(args.text))))
            except ValueError as e:
                say(str(e).replace("/titlecheck", 'python -m vidur title'))
                return 2
            return 0
        if args.command in ("timing", "audit", "comments"):
            channel = None
            if args.channel:
                channel = cards.which_channel(settings, conn, args.channel)
                if channel is None:
                    say(f"'{args.channel}' is not one of your channels: "
                        + ", ".join(c["niche"] for c in settings.channels("own")))
                    return 2
            if args.command == "comments" and args.sort:
                got = comments.sort_new(settings, conn, pool)
                made = comments.to_ideas(settings, conn)
                say(f"{got['sorted']} comments sorted in {got['calls']} AI calls; {got['left']} left."
                    + (f" Ideas made or noted: {', '.join(made)}." if made else ""))
                if got["problem"]:
                    say(f"  ✗ {got['problem']}")
                return 0 if not got["problem"] else 1
            module = {"timing": timing, "audit": audit, "comments": comments}[args.command]
            say(module.text(settings, conn, channel=channel))
            return 0
        if args.command == "hitrate":
            say(hitrate.text(settings, conn))
            return 0
        if args.command == "calls":
            from . import calls
            say(calls.text(conn, int(time.time()), args.days))
            return 0
        if args.command == "worklog":
            return _worklog(say, args, settings, home)
        if args.command == "transcripts":
            from . import transcripts
            written, total = transcripts.scan(Path(args.source).expanduser(), home / "transcripts",
                                              [c["name"] for c in settings.channels("own")])
            say(f"ClipKaro transcripts of your channels' videos: {total}; new or changed: {len(written)}"
                + (f" ({', '.join(written)})" if written else "") + f". In {home / 'transcripts'}.")
            return 0
        if args.command == "memes":
            from .publish import memes
            say(memes.command(settings, conn, home, pool, " ".join(args.words)))
            return 0
        if args.command == "ytreplies":
            from .publish import ytreplies
            say(ytreplies.command(settings, conn, " ".join(args.words)))
            return 0
        if args.command == "igreplies":
            from .publish import igreplies
            say(igreplies.command(settings, conn, " ".join(args.words)))
            return 0
        if args.command == "important":
            from . import important
            if args.words[:1] == ["test"]:
                sent = important.send(settings, "✅ Vidur's alerts bot works. Only what needs you comes here.",
                                      conn=conn)
                say("Sent: look in your alerts bot." if sent else "Not sent: " + important.status_text(settings, conn))
            else:
                say("Vidur · " + important.status_text(settings, conn) + ".")
            return 0
        if args.command == "linkedin":
            try:
                got = writer.write(settings, conn, pool, home, " ".join(args.about).strip() or None)
            except drafts.DraftError as e:
                say(f"✗ {e}")
                return 1
            say(drafts.framed(drafts.get(conn, got["id"]), tz=settings.tz))
            say(f"From: {got['from'] or '?'}")
            say(f"Written by: {got['by']}")
            say(f"Picture: {got['image'] or 'none (no Python here can draw it)'}")
            return 0
        if args.command == "learned":
            say(learn.text(settings, conn))
            return 0
        if args.command == "make":                      # 1.15.0: what he asks for in the chat, made now
            from . import chatctl
            try:
                line = chatctl.make_now(settings, conn, home, pool, args.kind, args.account, " ".join(args.topic),
                                        args.at)
                ok = True
            except chatctl.ChatError as e:
                line, ok = f"Vidur · {e}", False
            except Exception as e:                      # he asked and waits: he hears why, whatever went wrong
                line, ok = f"Vidur · the {args.kind} could not be made: {type(e).__name__}: {e}", False
            say(line)
            if args.tell and (not ok or chatctl.BELOW in line):     # the card came; this he should know too
                chatctl.tell(settings, line)
            return 0 if ok else 1
        if args.command == "music":                     # music on every Reel (9 Dec 2026): his laptop's songs
            from .publish import music
            return music.command(settings, conn, home, args.words, say)
        if args.command == "rule":
            say(learn.command(conn, " ".join(args.words)))
            return 0
        if args.command == "scout":
            now = int(time.time())
            if args.which == "list":
                say(scout.list_text(settings, conn, now))
                return 0
            w = scout.get(settings, conn, args.which)
            if w is None:
                say(f"No watch called '{args.which}'. " + ", ".join(x["id"] for x in scout.all_watches(settings, conn)))
                return 2
            text, found, _ = scout.make(settings, conn, pool, home, w, now, use_ai=not args.no_ai)
            say(text)
            say(f"\n({len(found)} new; nothing was sent or remembered.)")
            return 0
        if args.command == "repos":                     # the repo watch (1.23.0)
            from .scout import repo_watch
            got = repo_watch.command(settings, conn, home, pool, " ".join(args.words), int(time.time()))
            say(got if isinstance(got, str) else got.text)
            return 0
        if args.command == "publish-due":
            for line in drafts.publish_due(settings, conn, home):
                say(line)
            return 0
        if args.command == "daily":
            say(daily.text(settings, conn, None if args.no_ai else pool, use_ai=not args.no_ai))
            return 0
        if args.command in ("score", "monetise"):
            channel = cards.which_channel(settings, conn, args.channel) if args.channel else None
            if args.channel and channel is None:
                say(f"'{args.channel}' is not one of your channels: " + ", ".join(c["slug"] for c in settings.channels("own")))
                return 2
            say((scoreboard if args.command == "score" else monetise).text(settings, conn, channel_only=channel))
            return 0
        if args.command == "goals":
            say(goals.text(settings, conn))
            return 0
        if args.command == "goal":
            say(goals.command(settings, conn, " ".join(args.text)))
            return 0
        if args.command == "review":
            say(review.text(settings, conn, None if args.no_ai else pool, use_ai=not args.no_ai))
            return 0
        if args.command == "week":
            got = week.build(settings, conn, pool, home, make_ideas="always" if args.new_ideas else "if missing",
                             say=say)
            say(got["caption"])
            for problem in got["problems"]:
                say(f"✗ {problem}")
            say(f"Written: {got['html']}")
            say(f"         {got['md']}")
            return 0
        if args.command == "voice":
            got, report = talk.run(conn, home)
            if not got["all"]:
                say(talk.text(got).rstrip())
                say("Copy the transcripts there, one file per video named by its id (like TUCOQmoZZeY.txt).")
                return 1
            a = got["all"]
            say(f"{a['videos']} of your videos read ({a['minutes']} minutes, {a['words']:,} words); "
                f"{len(got['skipped'])} skipped.")
            for name, s in sorted(got["channels"].items()):
                say(f"  {name}: {s['videos']} videos, {s['wpm']} words a minute, "
                    f"gaali {s['gaali_per_1000']} per 1,000 words")
            say(f"The settings say {settings.get('owner.speaking_speed_wpm')} words a minute.")
            say(f"Everything measured: {report}")
            return 0
        if args.command == "check-ratings":
            return _check_ratings(say, args, settings, conn, home)
        if args.command == "pack":
            try:
                got = pack.make(settings, conn, pool, args.idea, home, search=not args.no_search)
            except ValueError as e:
                say(str(e))
                return 2
            for problem in got["problems"]:
                say(f"✗ {problem}")
            say(f"Pack written: {got['path']}")
            say(f"The script will go to: ~/Desktop/Vishwakarma/{got['target']}")
            say("In a Claude Code chat, say:")
            say(f"  {got['ask']}")
            return 0
        if args.command == "label":
            since = _since(args.since, 90)
            if since is None:
                say("--since needs a date like 2026-09-01.")
                return 2
            got = label.run(settings, conn, pool, since, args.limit, say=say)
            say(f"{got['labelled']} titles labelled in {got['calls']} AI calls; {got['left']} left.")
            if got["problem"]:
                say(f"  ✗ stopped: {got['problem']}")
            return 0 if not got["problem"] else 1
    finally:
        conn.commit()
        conn.close()
    return 2


def _worklog(say, args, settings, home) -> int:
    today = dt.datetime.now(settings.tz).date()
    if args.action == "add":
        text = " ".join(args.text).strip()
        if not text:
            say('Say what you did: python -m vidur worklog add "ClipKaro: round logos for every brand"')
            return 2
        e = worklog.add(home, text, today)
        say(f"✓ Added to {e['day']} · {e['project']}: {e['lines'][0]}")
        return 0
    if args.action == "scan":
        folder = args.folder or settings.get("linkedin.work_folder")
        if not folder:
            say("Which folder holds your git projects? Set linkedin.work_folder in the settings, or give --folder.")
            return 2
        found = worklog.scan(folder, args.days)
        before = sum(len(e["lines"]) for e in worklog.read(home))
        path = worklog.write(home, worklog.merge(worklog.read(home), found))
        after = sum(len(e["lines"]) for e in worklog.read(home))
        say(f"✓ {len({e['project'] for e in found})} project(s) with commits in the last {args.days} days; "
            f"{after - before} new line(s). Work log: {path}")
        return 0
    entries = worklog.recent(home, today, 14)
    if not entries:
        say("The work log has nothing from the last 14 days. python -m vidur worklog scan (or add) fills it.")
    for e in entries:
        say(f"{e['day']} · {e['project']}")
        for line in e["lines"]:
            say(f"  - {line}")
    return 0


def _connect(say, args, settings, conn, home) -> int:
    def show() -> list[dict]:
        rows = connections.status(settings, conn, home)
        for s in rows:
            if s["connected"]:
                since = dt.datetime.fromtimestamp(s["since"], settings.tz).strftime("%d %b %Y") if s["since"] else "?"
                say(f"  ✓ {s['name']}: connected since {since}; numbers up to {s['newest_day'] or 'nothing read yet'}"
                    + ("; can reply to comments" if s.get("replies") else
                       "; can't reply to comments yet (scripts/connect-youtube.sh)"
                       if settings.get("youtube_replies.on") else ""))
            else:
                say(f"  · {s['name']}: not connected")
        return rows

    if args.action == "status":
        say(f"YouTube connections (kept in {connections.store(home).name}):")
        show()
        say("Instagram connections (reading; DMs only through the auto-DM you switch on):")
        for line in instagram.status_lines(settings, conn):
            say(line)
        a, left = linkedin.account(conn), linkedin.days_left(conn, int(time.time()))
        say("LinkedIn (posting on your profile, only through /post):")
        say(f"  ✓ {a.get('name') or 'connected'}: the pass has {left} day(s) left" if a and left >= 0 else
            "  ✗ the pass ran out: scripts/connect-linkedin.sh" if a else "  · not connected")
        return 0
    if args.action == "linkedin":
        try:
            got = linkedin.connect(settings, conn, home, say=say)
        except linkedin.LinkedInError as e:
            say(f"✗ {e}")
            return 1
        say(f"✓ Connected: {got.get('name') or 'your profile'}. The pass lasts "
            f"{(got['expires_at'] - got['since']) // 86400} days; Vidur reminds you 10 days before it runs out.")
        return 0
    if args.action == "remove" and args.linkedin:
        ok = linkedin.remove(conn, home)
        say("Disconnected LinkedIn; its pass is deleted here." if ok else "LinkedIn is not connected.")
        return 0 if ok else 2
    if args.action == "instagram":
        channel = cards.which_channel(settings, conn, args.channel or "")
        if channel is None:
            say("Name the channel this Instagram account belongs to: python -m vidur connect instagram gaming "
                "(or: " + ", ".join(c["slug"] for c in settings.channels("own")) + ")")
            return 2
        try:
            got = instagram.connect(settings, conn, home, channel["slug"], say=say)
        except instagram.InstagramError as e:
            say(f"✗ {e}")
            return 1
        say(f"✓ Connected: @{got['username']} for {channel['name']}. The hourly collect reads its numbers once a day; "
            "an auto-DM runs only when you start it (send Vidur a reel's link, or /autodm <link>).")
        return 0
    if args.action == "remove" and args.instagram:
        channel = cards.which_channel(settings, conn, args.channel or "")
        name = instagram.remove(settings, conn, home, channel["slug"]) if channel else None
        say(f"Disconnected Instagram @{name}; its pass is deleted here." if name else "No Instagram account is "
            "connected for that channel.")
        return 0 if name else 2
    if args.action == "remove":
        name = connections.remove(settings, conn, home, args.channel or "")
        say(f"Disconnected: {name}. Google was asked to cancel the pass, and it is deleted here." if name else
            f"'{args.channel}' is not one of your channels: " + ", ".join(c["slug"] for c in settings.channels("own")))
        return 0 if name else 2
    if args.replies and not settings.get("youtube_replies.on"):
        say("Comment replies are off (youtube_replies.on in vidur.yaml), so a sign-in wouldn't ask for the reply "
            "permission. Switch them on first.")
        return 2
    opener = None if (args.same_browser or args.no_browser) else connections.fresh_window_opener()
    if opener:
        say("Each sign-in opens in a fresh, empty Chrome window. Close that window after it says \"Vidur: done\".")
    failures = 0
    while True:
        left = [s for s in connections.status(settings, conn, home)
                if not s["connected"] or (args.replies and not s["replies"])]
        if not left:
            say("All your channels are connected" + (" and can reply to comments." if args.replies else "."))
            break
        say(f"Still to connect: {', '.join(s['name'] for s in left)}. "
            "On Google's page, pick the Google account that owns one of them, then press Allow.")
        try:
            got = connections.connect(settings, conn, home, say=say,
                                      ask=lambda build: connections.browser_ask(
                                          build, say, args.minutes * 60, port=args.port,
                                          **({"open_browser": opener} if opener else
                                             {"open_browser": None} if args.no_browser else {})))
            if got.get("replies"):
                say(f"✓ Connected: {got['name']} (reading, and replies to comments).")
            elif settings.get("youtube_replies.on"):
                say(f"✓ Connected: {got['name']}, but only to read: the box for managing your YouTube comments "
                    "wasn't ticked, so it can't reply. Sign in again and tick every box.")
            else:
                say(f"✓ Connected: {got['name']} (read-only).")
            failures = failures + 1 if args.replies and not got.get("replies") else 0
            if failures >= 3:
                break
        except connections.ConnectError as e:
            say(f"✗ {e}")
            failures += 1
            if "No answer came back" in str(e) or "key file needs" in str(e) or failures >= 3:
                break
        if args.once:
            break
    show()
    return 0 if any(s["connected"] for s in connections.status(settings, conn, home)) else 1


def _month(text: str | None, back: int, tz) -> str | None:
    """"2026-11" checked; without one, the month `back` months before this one."""
    if text:
        try:
            dt.date.fromisoformat(text + "-01")
            return text
        except ValueError:
            return None
    today = dt.datetime.now(tz).date()
    year, month = today.year, today.month - back
    while month < 1:
        year, month = year - 1, month + 12
    return f"{year}-{month:02d}"


def _check_ratings(say, args, settings, conn, home) -> int:
    month = _month(args.month, 1, settings.tz)
    tune = _month(args.tune, 1, settings.tz) if args.tune else (
        _month(None, 0, settings.tz) if month is None else
        (dt.date.fromisoformat(month + "-01") - dt.timedelta(days=1)).strftime("%Y-%m"))
    if month is None or tune is None:
        say("--month and --tune need a month like 2026-11.")
        return 2
    p = ratingcheck.PASS
    say(f"The pass mark, fixed before the run: at least {p['min_topics']} topics tested; the top-rated third must "
        f"hit {p['top_minus_bottom']} points more often than the bottom third, {p['top_minus_all']} more than all "
        f"tested topics, and {p['top_minus_copy']} more than \"copy last week's biggest topic\".")
    got = ratingcheck.run(settings, conn, month, tune, home, ask_news=not args.no_news, say=say)
    say(f"Rated {got['rated']} topics, tested {got['tested']} (not tested: {got['not_tested']}).")
    for line in got["lines"]:
        say(f"  {line}")
    say({"pass": "VERDICT: PASSED.", "fail": "VERDICT: FAILED. The starting weights stay; idea lists will say so.",
         "too_few": "VERDICT: too few topics to say. Idea lists stay marked UNTESTED."}[got["verdict"]])
    say(f"Report: {got['report']}")
    return 0


def _since(text: str | None, default_days: int) -> int | None:
    """A date like 2026-09-01 as seconds; without one, `default_days` back from now. None when it isn't a date."""
    if not text:
        return int(time.time()) - default_days * 86400
    day = settings_mod.parse_date(text)
    return calendar.timegm(day.timetuple()) if day else None


def _watch(say, args, settings, conn, pool) -> int:
    if args.action == "find":
        if args.follows and args.follows not in [c["slug"] for c in settings.channels("own")]:
            say(f"'{args.follows}' is not one of your channels: " + ", ".join(c["slug"] for c in settings.channels("own")))
            return 2
        got = watch.find(settings, conn, pool, say=say, search=not args.again, only=args.follows)
        say(f"{got['searches']} searches, {got['looked_at']} channels looked at, {len(got['added'])} added.")
        for name in got["added"]:
            say(f"  + {name}")
        for problem in got["problems"]:
            say(f"  ✗ {problem}")
        if got["added"]:
            say("Next: python -m vidur watch history --since <a date>   (their older videos, once)")
        return 0 if got["looked_at"] else 1
    if args.action == "list":
        for group in watch.listing(settings, conn, args.all):
            say(f"== watched for {group['channel']} ({group['slug']}): "
                f"{sum(r['state'] in ('pinned', 'watching') for r in group['rows'])} channels ==")
            for r in group["rows"]:
                say(f"  [{r['state']}] {r['name']}: {r['reason']}")
        return 0
    if args.action == "drop":
        name = watch.drop(conn, args.name or "")
        say(f"Dropped: {name}. It won't be added again." if name else
            f"No single found channel matches '{args.name}'. See: python -m vidur watch list --all")
        return 0 if name else 2
    if args.action == "add":
        try:
            say(f"Watching: {watch.add(settings, conn, pool, args.name or '', args.follows or '')}")
            return 0
        except ValueError as e:
            say(str(e))
            return 2
    since = _since(args.since, 0) if args.since else None
    if since is None:
        say("history needs --since with a date like 2026-09-01.")
        return 2
    got = watch.history(settings, conn, pool, since, say=say)
    say(f"{got['channels']} channels read back, {got['videos']} videos.")
    for problem in got["problems"]:
        say(f"  ✗ {problem}")
    return 0 if not got["problems"] else 1


def _status(say, home, settings, conn, pool) -> int:
    now = time.time()
    say(f"Vidur core {__version__}")
    say(f"Data folder: {home}")
    own, watch = settings.channels("own"), settings.channels("watch")
    say(f"Settings: fine. {len(own)} channel(s) of yours, {len(watch)} you follow.")
    c = db.counts(conn)
    say(f"Database: {c['channels']} channels, {c['videos']} videos, {c['video_views']} view readings, "
        f"{c['items']} news and calendar items.")
    say("Keys (names only):")
    if not pool.keys:
        say("  none found. The collect still works from public feeds; the AI calls need keys.")
    for service, n in pool.services().items():
        say(f"  {service}: {n} key(s): {', '.join(pool.names(service))}")
    say("Used today:")
    for u in pool.usage_today():
        cap = u["units_cap"] if u["service"] == "youtube" else u["calls_cap"]
        used = f"{u['units']:,} points" if u["service"] == "youtube" else f"{u['calls']:,} calls, {u['tokens']:,} tokens"
        say(f"  {u['service']}: {used}" + (f" (daily cap {cap:,})" if cap else "")
            + (f"; {u['resting']} key(s) resting" if u["resting"] else ""))
    say(f"YouTube searches today: {collect.youtube.searches_today(conn, now)} "
        f"(Vidur's cap {settings.get('limits.youtube.searches_per_day')})")
    say("Last collect:")
    runs = db.last_runs(conn)
    if not runs:
        say("  never. Run: python -m vidur collect")
    for r in runs:
        when = dt.datetime.fromtimestamp(r["started_at"], settings.tz)
        say(f"  {'✓' if r['ok'] else '✗'} {r['part']}: {when:%d %b %H:%M}, {brief._ago(now - r['started_at'])} ago. "
            f"{r['note']}")
    return 0
