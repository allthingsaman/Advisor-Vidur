"""Vidur's database: one SQLite file.

Only the tables this step uses. Each later step adds its own (ideas, drafts, goals …) as a new
numbered change in MIGRATIONS, so an existing database is upgraded in place and never rebuilt.
All times are stored as seconds since 1970, in UTC.
"""
from __future__ import annotations

import json
import threading
import time
import sqlite3
import weakref
from pathlib import Path

from . import net

DAY = 86400
BUSY_SECONDS = 60          # a write waits this long for another job's write before "database is locked"

MIGRATIONS = [
    # 1: channels and videos with views over time, collected items, free limits used, the collect log
    """
    CREATE TABLE channels (
        id TEXT PRIMARY KEY, slug TEXT, name TEXT, handle TEXT, role TEXT, niche TEXT,
        subscribers INTEGER, total_views INTEGER, video_count INTEGER, updated_at INTEGER);
    CREATE TABLE channel_stats (
        channel_id TEXT NOT NULL, day TEXT NOT NULL, subscribers INTEGER, total_views INTEGER, video_count INTEGER,
        PRIMARY KEY (channel_id, day));
    CREATE TABLE videos (
        id TEXT PRIMARY KEY, channel_id TEXT NOT NULL, kind TEXT NOT NULL, title TEXT, published_at INTEGER,
        duration_s INTEGER, views INTEGER, likes INTEGER, comments INTEGER, status TEXT,
        first_seen INTEGER, updated_at INTEGER);
    CREATE INDEX videos_by_channel ON videos (channel_id, kind, published_at);
    CREATE TABLE video_views (
        video_id TEXT NOT NULL, at INTEGER NOT NULL, views INTEGER NOT NULL, PRIMARY KEY (video_id, at));
    CREATE TABLE items (
        id INTEGER PRIMARY KEY, source TEXT NOT NULL, topic TEXT NOT NULL, key TEXT NOT NULL, title TEXT NOT NULL,
        url TEXT, publisher TEXT, published_at INTEGER, happens_at INTEGER, extra TEXT, first_seen INTEGER,
        UNIQUE (source, topic, key));
    CREATE INDEX items_by_topic ON items (source, topic, published_at);
    CREATE TABLE usage (
        day TEXT NOT NULL, service TEXT NOT NULL, key_name TEXT NOT NULL,
        calls INTEGER NOT NULL DEFAULT 0, tokens INTEGER NOT NULL DEFAULT 0, units INTEGER NOT NULL DEFAULT 0,
        errors INTEGER NOT NULL DEFAULT 0, blocked_until INTEGER NOT NULL DEFAULT 0, last_error TEXT,
        PRIMARY KEY (day, service, key_name));
    CREATE TABLE runs (
        id INTEGER PRIMARY KEY, part TEXT NOT NULL, started_at INTEGER NOT NULL, seconds REAL, ok INTEGER, note TEXT);
    """,
    # 2: the watch list Vidur grows, labels on videos and headlines, ideas with ratings, small saved facts
    """
    ALTER TABLE videos ADD COLUMN ignored INTEGER NOT NULL DEFAULT 0;
    ALTER TABLE videos ADD COLUMN topic TEXT;
    ALTER TABLE videos ADD COLUMN angle TEXT;
    ALTER TABLE videos ADD COLUMN lang TEXT;
    ALTER TABLE items ADD COLUMN topic_label TEXT;
    CREATE INDEX videos_by_topic ON videos (topic, published_at);
    CREATE TABLE watchlist (
        channel_id TEXT PRIMARY KEY, name TEXT, follows TEXT NOT NULL, niche TEXT, state TEXT NOT NULL,
        source TEXT NOT NULL, subscribers INTEGER, hindi_share REAL, fit REAL, median_views INTEGER,
        uploads_30d INTEGER, hits INTEGER, reason TEXT, country TEXT, audio_hindi REAL, kind TEXT, spoken TEXT,
        titles TEXT, found_at INTEGER, updated_at INTEGER);
    CREATE TABLE ideas (
        id TEXT PRIMARY KEY, channel TEXT NOT NULL, week TEXT NOT NULL, topic TEXT NOT NULL, kind TEXT NOT NULL,
        angle TEXT, title TEXT, why TEXT, rating INTEGER, parts TEXT, sure TEXT, role TEXT, deadline INTEGER,
        facts TEXT, state TEXT NOT NULL DEFAULT 'new', made_at INTEGER, updated_at INTEGER,
        UNIQUE (channel, week, topic, kind));
    CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
    """,
    # 3: the owner's own private numbers, read through the read-only YouTube connection
    """
    CREATE TABLE own_daily (
        channel_id TEXT NOT NULL, day TEXT NOT NULL, content TEXT NOT NULL, views INTEGER, engaged_views INTEGER,
        minutes REAL, avg_view_s REAL, likes INTEGER, comments INTEGER, shares INTEGER,
        PRIMARY KEY (channel_id, day, content));
    CREATE TABLE own_subs (
        channel_id TEXT NOT NULL, day TEXT NOT NULL, gained INTEGER, lost INTEGER, views INTEGER, minutes REAL,
        PRIMARY KEY (channel_id, day));
    CREATE TABLE own_traffic (
        channel_id TEXT NOT NULL, day TEXT NOT NULL, source TEXT NOT NULL, views INTEGER, minutes REAL,
        PRIMARY KEY (channel_id, day, source));
    CREATE TABLE own_video_stats (
        channel_id TEXT NOT NULL, video_id TEXT NOT NULL, period TEXT NOT NULL, read_day TEXT, views INTEGER,
        minutes REAL, avg_view_s REAL, avg_view_pct REAL, subs_gained INTEGER,
        PRIMARY KEY (channel_id, video_id, period));
    CREATE TABLE own_reach (
        channel_id TEXT NOT NULL, day TEXT NOT NULL, video_id TEXT NOT NULL, impressions INTEGER, clicks REAL,
        PRIMARY KEY (channel_id, day, video_id));
    """,
    # 4: posts waiting for the owner's /post, and what happened to each
    """
    CREATE TABLE drafts (
        id INTEGER PRIMARY KEY AUTOINCREMENT, target TEXT NOT NULL, text TEXT NOT NULL, made_by TEXT NOT NULL,
        state TEXT NOT NULL DEFAULT 'new', shown_hash TEXT, shown_at INTEGER, posted_at INTEGER, post_ref TEXT,
        error TEXT, created_at INTEGER NOT NULL);
    """,
    # 5: the owner's marks on ideas ("G12 liya"), and every hot alert that went out
    """
    CREATE TABLE marks (
        id INTEGER PRIMARY KEY AUTOINCREMENT, idea_id TEXT NOT NULL, mark TEXT NOT NULL, via TEXT, at INTEGER NOT NULL);
    CREATE INDEX marks_by_idea ON marks (idea_id, at);
    CREATE TABLE alerts (
        id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, channel TEXT NOT NULL, topic TEXT NOT NULL,
        idea_id TEXT, title TEXT, facts TEXT, slot TEXT, sent_at INTEGER NOT NULL);
    CREATE INDEX alerts_by_topic ON alerts (channel, topic, sent_at);
    """,
    # 6: comments on the owner's own videos (the text only: no names), and what the free AI sorted each into
    """
    CREATE TABLE comments (
        id TEXT PRIMARY KEY, channel_id TEXT NOT NULL, video_id TEXT, text TEXT NOT NULL, likes INTEGER,
        replies INTEGER, published_at INTEGER, first_seen INTEGER, kind TEXT, topic TEXT, note TEXT,
        labelled_at INTEGER, idea_id TEXT);
    CREATE INDEX comments_by_channel ON comments (channel_id, published_at);
    """,
    # 7: his GitHub projects, one line per repository per day (the scoreboard)
    """
    CREATE TABLE github_repos (
        repo TEXT NOT NULL, day TEXT NOT NULL, stars INTEGER, forks INTEGER, release TEXT, pushed_at TEXT,
        PRIMARY KEY (repo, day));
    """,
    # 8: his Instagram accounts, read-only: one line per account per day, and each recent post's numbers
    """
    CREATE TABLE ig_daily (
        account TEXT NOT NULL, day TEXT NOT NULL, followers INTEGER, views INTEGER, reach INTEGER, engaged INTEGER,
        interactions INTEGER, PRIMARY KEY (account, day));
    CREATE TABLE ig_media (
        id TEXT PRIMARY KEY, account TEXT NOT NULL, kind TEXT, caption TEXT, permalink TEXT, posted_at INTEGER,
        views INTEGER, reach INTEGER, likes INTEGER, comments INTEGER, shares INTEGER, saved INTEGER,
        avg_watch_s REAL, read_at INTEGER);
    CREATE INDEX ig_media_by_account ON ig_media (account, posted_at);
    """,
    # 9: LinkedIn drafts: a picture, a time to post it, what it was made from, the code check's notes, his results
    """
    ALTER TABLE drafts ADD COLUMN image TEXT;
    ALTER TABLE drafts ADD COLUMN scheduled_at INTEGER;
    ALTER TABLE drafts ADD COLUMN source TEXT;
    ALTER TABLE drafts ADD COLUMN checks TEXT;
    ALTER TABLE drafts ADD COLUMN results TEXT;
    """,
    # 10: the scout: what each watch has already sent (a clip, a story, a job), so nothing comes twice
    """
    CREATE TABLE scout_seen (
        watch TEXT NOT NULL, key TEXT NOT NULL, first_seen INTEGER NOT NULL, PRIMARY KEY (watch, key));
    """,
    # 11: learning (step 6): his rules for each place Vidur writes, and the clips he picked for ClipKaro
    """
    CREATE TABLE rules (
        id INTEGER PRIMARY KEY AUTOINCREMENT, place TEXT NOT NULL, text TEXT NOT NULL, state TEXT NOT NULL,
        via TEXT, made_at INTEGER);
    CREATE TABLE picks (
        id INTEGER PRIMARY KEY AUTOINCREMENT, watch TEXT NOT NULL, key TEXT NOT NULL, title TEXT, channel_id TEXT,
        channel TEXT, category TEXT, at INTEGER NOT NULL);
    CREATE INDEX picks_by_watch ON picks (watch, at);
    """,
    # 12: the Instagram auto-DM on one post (4 Dec 2026): each comment seen, and whether its private message went
    """
    CREATE TABLE autodm_sent (
        comment_id TEXT PRIMARY KEY, media_id TEXT, user_id TEXT, username TEXT, text TEXT, commented_at INTEGER,
        sent_at INTEGER, ok INTEGER, error TEXT, public_reply_id TEXT, state TEXT NOT NULL,
        tries INTEGER NOT NULL DEFAULT 0);
    CREATE INDEX autodm_by_media ON autodm_sent (media_id, state);
    """,
    # 13: auto-DMs have names (4 Dec 2026, "Oracle auto DM off"): which one each comment was seen by
    """
    ALTER TABLE autodm_sent ADD COLUMN job TEXT;
    CREATE INDEX autodm_by_job ON autodm_sent (job, state);
    """,
    # 14: the Intelligent auto-DM (5 Dec 2026): per comment its label (wants_it, praise, question, abuse …), what was
    # done (dm, reply, hide), the public reply's text, whether the AI wrote it, and the writes it took (for the hourly
    # budget, which counts every DM, reply and hide)
    """
    ALTER TABLE autodm_sent ADD COLUMN label TEXT;
    ALTER TABLE autodm_sent ADD COLUMN actions TEXT;
    ALTER TABLE autodm_sent ADD COLUMN reply_text TEXT;
    ALTER TABLE autodm_sent ADD COLUMN ai INTEGER NOT NULL DEFAULT 0;
    ALTER TABLE autodm_sent ADD COLUMN writes INTEGER NOT NULL DEFAULT 0;
    UPDATE autodm_sent SET writes = 1 + (public_reply_id IS NOT NULL), label = 'wants_it',
        actions = CASE WHEN public_reply_id IS NULL THEN 'dm' ELSE 'dm,reply' END WHERE state = 'sent';
    UPDATE autodm_sent SET writes = tries WHERE state = 'failed';
    CREATE INDEX autodm_by_time ON autodm_sent (sent_at);
    """,
    # 15: Instagram posts Vidur makes himself (5 Dec 2026): a draft's account and the Telegram card that previews it,
    # and per post its slot, its kind of story, the story itself, the public picture and Instagram's id (for its reach)
    """
    ALTER TABLE drafts ADD COLUMN account TEXT;
    ALTER TABLE drafts ADD COLUMN card_ref TEXT;
    CREATE TABLE ig_posts (
        draft_id INTEGER PRIMARY KEY, account TEXT NOT NULL, slot_at INTEGER NOT NULL, kind TEXT, story TEXT,
        story_url TEXT, image_url TEXT, media_id TEXT, permalink TEXT, posted_at INTEGER);
    CREATE INDEX ig_posts_by_account ON ig_posts (account, slot_at);
    """,
    # 16: where each Instagram post's photo came from and its look (Vidur 1.2.0)
    """
    ALTER TABLE ig_posts ADD COLUMN picture TEXT;
    ALTER TABLE ig_posts ADD COLUMN layout TEXT;
    """,
    # 17: the same post on his Telegram channel (Vidur 1.3.0): its link, or "failed: why"
    """
    ALTER TABLE ig_posts ADD COLUMN channel_ref TEXT;
    """,
    # 18: his job applications (Vidur 1.5.0): each job Vidur applied to by email, or showed him ready to apply
    """
    CREATE TABLE job_apps (
        id INTEGER PRIMARY KEY, key TEXT NOT NULL UNIQUE, title TEXT, company TEXT, place TEXT, url TEXT, source TEXT,
        fit REAL, why TEXT, note TEXT, how TEXT NOT NULL, sent_to TEXT, state TEXT NOT NULL, error TEXT,
        found_at INTEGER, applied_at INTEGER);
    CREATE INDEX job_apps_by_state ON job_apps (state, applied_at);
    """,
    # 19: e-mails from his Gmail (Vidur 1.6.0): written in the chat, sent only on his Send tap
    """
    CREATE TABLE mails (
        id INTEGER PRIMARY KEY, to_addr TEXT NOT NULL, cc TEXT, subject TEXT NOT NULL, body TEXT NOT NULL,
        attach TEXT, state TEXT NOT NULL, error TEXT, made_at INTEGER, sent_at INTEGER);
    CREATE INDEX mails_by_state ON mails (state, sent_at);
    """,
    # 20: each new video of his, checked once 3 to 7 days after it went up (Vidur 1.7.0)
    """
    CREATE TABLE video_checks (
        video_id TEXT PRIMARY KEY, channel_id TEXT NOT NULL, kind TEXT, checked_at INTEGER NOT NULL,
        state TEXT NOT NULL, engaged INTEGER, impressions INTEGER, ctr REAL, at30 REAL, relative REAL,
        subs INTEGER, diagnosis TEXT, text TEXT);
    """,
    # 21: follow-ups on his job applications (Vidur 1.7.0): rounds shown, the follow-up e-mail, and how it ended
    # (replied, likely closed, closed)
    """
    ALTER TABLE job_apps ADD COLUMN no_follow INTEGER;
    ALTER TABLE job_apps ADD COLUMN follow_n INTEGER NOT NULL DEFAULT 0;
    ALTER TABLE job_apps ADD COLUMN follow_at INTEGER;
    ALTER TABLE job_apps ADD COLUMN follow_mail INTEGER;
    ALTER TABLE job_apps ADD COLUMN outcome TEXT;
    ALTER TABLE job_apps ADD COLUMN outcome_at INTEGER;
    """,
    # 22: replies to the comments on his videos (Vidur 1.8.0). video_memory: what each of his videos says (ClipKaro's
    # transcript, Gemini watching it, or YouTube's captions) and its short card; a Short made from a longer video
    # points to it (parent_id) with its own words (part). yt_replies: each comment Vidur answered, hid or left, with
    # its text (never the writer's name: `who` is a short one-way code of the writer's channel, to know the same
    # person answered back).
    """
    CREATE TABLE video_memory (
        video_id TEXT PRIMARY KEY, channel_id TEXT, title TEXT, source TEXT, transcript TEXT, clips TEXT, card TEXT,
        parent_id TEXT, part TEXT, made_at INTEGER, tries INTEGER NOT NULL DEFAULT 0, tried_at INTEGER,
        problem TEXT, file_mtime INTEGER);
    CREATE TABLE yt_replies (
        comment_id TEXT PRIMARY KEY, thread_id TEXT NOT NULL, channel_id TEXT NOT NULL, video_id TEXT, text TEXT,
        round INTEGER NOT NULL DEFAULT 1, who TEXT, state TEXT NOT NULL, why TEXT, due_at INTEGER, tries INTEGER
        NOT NULL DEFAULT 0, reply_id TEXT, reply TEXT, posted_at INTEGER, checks INTEGER NOT NULL DEFAULT 0,
        published_at INTEGER, seen_at INTEGER NOT NULL);
    CREATE INDEX yt_replies_by_state ON yt_replies (state, due_at);
    CREATE INDEX yt_replies_by_thread ON yt_replies (thread_id);
    """,
    # 23: Gemini's notes kept apart (Vidur 1.8.1, his word 6 Dec 2026: "keep them"). What Gemini wrote when it watched
    # a video (its card and the creator's spoken lines) stays for good: a ClipKaro transcript that comes later replaces
    # the main card and transcript, never these.
    """
    ALTER TABLE video_memory ADD COLUMN watched TEXT;
    ALTER TABLE video_memory ADD COLUMN watched_spoken TEXT;
    ALTER TABLE video_memory ADD COLUMN watched_at INTEGER;
    UPDATE video_memory SET watched = card, watched_spoken = transcript, watched_at = made_at WHERE source = 'gemini';
    """,
    # 24: the kind of hook on each Instagram post's picture (Vidur 1.9.0, his word 6 Dec 2026: "the catchy thing should
    # be on image"): a question, a this-or-that, a surprising fact, a rating or a tag; the Sunday review compares their
    # comments.
    """
    ALTER TABLE ig_posts ADD COLUMN hook TEXT;
    """,
    # 25 (1.9.1): what each Instagram post was made from (its words, sources and picture's address), so it can be
    # changed from the chat (his word, 7 Dec 2026: "why Vidur cannot modify that earlier post in a way I want?") and
    # no picture is used twice in two weeks ("you are using same image for all doomsday related post").
    """
    ALTER TABLE ig_posts ADD COLUMN made TEXT;
    """,
    # 26 (1.12.0): memes Vidur runs himself (his word, 7 Dec 2026: "I want myself to be completely out from this. I am
    # leaving the whole thing up to you"). trend_signals: what the trend radar read (Google Trends India, YouTube's
    # India charts, the news, the watched Instagram pages), kept 3 days; moments: what the AI made of them (one moment
    # India is talking about, the pages it fits, rising or fading); meme_templates: the shelf of evergreen reaction
    # stills and their famous lines ("some meme template which is evergreen … you could use them in near future").
    """
    CREATE TABLE trend_signals (
        id INTEGER PRIMARY KEY, source TEXT NOT NULL, key TEXT NOT NULL, title TEXT NOT NULL, heat REAL, extra TEXT,
        seen_at INTEGER NOT NULL);
    CREATE INDEX trend_signals_by_time ON trend_signals (seen_at);
    CREATE TABLE moments (
        id INTEGER PRIMARY KEY, key TEXT NOT NULL UNIQUE, title TEXT NOT NULL, about TEXT, line TEXT, subject TEXT,
        kind TEXT, pages TEXT, state TEXT, heat REAL, sources TEXT, seen INTEGER NOT NULL DEFAULT 1,
        first_seen INTEGER NOT NULL, last_seen INTEGER NOT NULL, used TEXT);
    CREATE INDEX moments_by_seen ON moments (last_seen);
    CREATE TABLE meme_templates (
        id TEXT PRIMARY KEY, source TEXT, who TEXT, line TEXT NOT NULL, short TEXT, meaning TEXT, emotions TEXT,
        scene TEXT, search TEXT, tmdb TEXT, pages TEXT, lasting TEXT, image TEXT, image_from TEXT, tried_at INTEGER,
        uses INTEGER NOT NULL DEFAULT 0, last_used INTEGER, added_at INTEGER, added_by TEXT, state TEXT);
    """,
    # 27: the meme bank: memes doing much better than usual on other pages, read by the AI that sees pictures (8 Dec 2026)
    """
    CREATE TABLE meme_bank (
        key TEXT PRIMARY KEY, source TEXT NOT NULL, page TEXT, posted_at INTEGER, seen_at INTEGER NOT NULL,
        likes INTEGER, ratio REAL, image_url TEXT, caption TEXT, state TEXT NOT NULL DEFAULT 'new', reading TEXT,
        read_at INTEGER, tries INTEGER NOT NULL DEFAULT 0, used TEXT);
    CREATE INDEX meme_bank_by_state ON meme_bank (state, seen_at);
    """,
    # 28: the bank's ideas read again, now also for politics, religion, crime and their language (8 Dec 2026: a
    # political community brought memes about wars and parties, and memes in Tamil came from a watched page)
    """
    UPDATE meme_bank SET state = 'new', tries = 0 WHERE state = 'read';
    """,
    # 29 (1.14.0): the template library and its map (his words, 8 Dec 2026: "download all of them, the GIF and the
    # images … categorize them … map them as their description … how famous this template in India, how frequently
    # the memes on that template will be made"): imgflip's meme and GIF templates beside the Indian shelf, each with a
    # card (structure, feeling, situations, what it fits and must not be used for, its slots, how well India knows it,
    # harm) and a meaning fingerprint (vector), so finding the best few for a joke is arithmetic, not an AI reading all.
    """
    ALTER TABLE meme_templates ADD COLUMN origin TEXT;
    ALTER TABLE meme_templates ADD COLUMN kind TEXT;
    ALTER TABLE meme_templates ADD COLUMN code TEXT;
    ALTER TABLE meme_templates ADD COLUMN slug TEXT;
    ALTER TABLE meme_templates ADD COLUMN rank INTEGER;
    ALTER TABLE meme_templates ADD COLUMN uses_global INTEGER;
    ALTER TABLE meme_templates ADD COLUMN aliases TEXT;
    ALTER TABLE meme_templates ADD COLUMN width INTEGER;
    ALTER TABLE meme_templates ADD COLUMN height INTEGER;
    ALTER TABLE meme_templates ADD COLUMN structure TEXT;
    ALTER TABLE meme_templates ADD COLUMN situations TEXT;
    ALTER TABLE meme_templates ADD COLUMN feeling TEXT;
    ALTER TABLE meme_templates ADD COLUMN fits TEXT;
    ALTER TABLE meme_templates ADD COLUMN not_fits TEXT;
    ALTER TABLE meme_templates ADD COLUMN slots TEXT;
    ALTER TABLE meme_templates ADD COLUMN looks TEXT;
    ALTER TABLE meme_templates ADD COLUMN india INTEGER;
    ALTER TABLE meme_templates ADD COLUMN india_seen INTEGER NOT NULL DEFAULT 0;
    ALTER TABLE meme_templates ADD COLUMN known REAL;
    ALTER TABLE meme_templates ADD COLUMN harm INTEGER NOT NULL DEFAULT 0;
    ALTER TABLE meme_templates ADD COLUMN example TEXT;
    ALTER TABLE meme_templates ADD COLUMN vector TEXT;
    ALTER TABLE meme_templates ADD COLUMN card_by TEXT;
    ALTER TABLE meme_templates ADD COLUMN card_at INTEGER;
    ALTER TABLE meme_templates ADD COLUMN checked TEXT;
    ALTER TABLE meme_templates ADD COLUMN score REAL NOT NULL DEFAULT 0;
    ALTER TABLE meme_templates ADD COLUMN seen_at INTEGER;
    CREATE INDEX meme_templates_by_origin ON meme_templates (origin, rank);
    """,
    # 30 (1.14.0): a template that only works with its own famous line on it ("Dekh raha hai Binod" without the line
    # meant nothing, 8 Dec 2026), and whose face to use (the speaker's, never the listener's)
    """
    ALTER TABLE meme_templates ADD COLUMN needs_line INTEGER NOT NULL DEFAULT 0;
    ALTER TABLE meme_templates ADD COLUMN frame TEXT;
    """,
    # 31 (1.14.0): Reels waiting for his tap (his word, 8 Dec 2026: "before posting you will notify me, and without my
    # approval you will not post that … give me a button like approve or add music"). state: waiting, posting,
    # posted, manual (he posts it by hand with a song), expired (no tap in time), failed.
    """
    CREATE TABLE reels (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        account TEXT NOT NULL,
        kind TEXT NOT NULL,
        path TEXT,
        caption TEXT NOT NULL DEFAULT '',
        sound INTEGER NOT NULL DEFAULT 0,
        state TEXT NOT NULL DEFAULT 'waiting',
        draft_id INTEGER,
        made TEXT,
        made_at INTEGER NOT NULL,
        decided_at INTEGER,
        posted_at INTEGER,
        media_id TEXT,
        link TEXT,
        error TEXT
    );
    CREATE INDEX reels_by_state ON reels (state, made_at);
    """,
    # 32 (1.14.0): what people really wrote on a template (the captions of its top memes on imgflip this year), so the
    # card writer learns how it is used from real memes instead of guessing ('[]' = looked, none found).
    """
    ALTER TABLE meme_templates ADD COLUMN examples TEXT;
    """,
    # 33 (1.14.0): where the words go on a template (its makers' own text boxes on imgflip's generator: place, size,
    # colours), so Drake's words sit beside each face and Gru's on his four boards ('[]' = looked, none found).
    """
    ALTER TABLE meme_templates ADD COLUMN spots TEXT;
    """,
    # 34 (music on every Reel, his words, 9 Dec 2026: "by default add a music to the reel which is popular in India and
    # trending and fit the vibe of that reel"; "give you a YouTube link … then put that part which I want in that
    # reel"): the Reel's song (music, JSON), its own video before a song was mixed in (original), its card's message
    # (message_id, so a card sent again retires the old one's buttons), and the songs he asked for (music_asks).
    # music_asks.kind: link (a YouTube link) and name (a YouTube search), both downloaded by his laptop; file (a song
    # he sent in the chat); meta (an Instagram track's own file). state: pending, done, failed, replaced, dropped.
    """
    ALTER TABLE reels ADD COLUMN music TEXT;
    ALTER TABLE reels ADD COLUMN original TEXT;
    ALTER TABLE reels ADD COLUMN message_id INTEGER;
    CREATE TABLE music_asks (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        reel_id INTEGER NOT NULL,
        kind TEXT NOT NULL,
        query TEXT NOT NULL DEFAULT '',
        title TEXT,
        start_s REAL,
        end_s REAL,
        state TEXT NOT NULL DEFAULT 'pending',
        made_at INTEGER NOT NULL,
        done_at INTEGER,
        error TEXT
    );
    CREATE INDEX music_asks_by_state ON music_asks (state, made_at);
    """,
    # 35 (experiments, his words, 12 Dec 2026: "parallelly when we post our memes, we do experiment with our
    # improvisation and post them too … specifically alert me … so I could review those experiments"): one meme a day
    # per page in a new style, learned from memes working out there. state: made, posted. rating: keep, okay, drop.
    # learned: JSON {form, example, differs, learned: [the memes out there it came from]}.
    """
    CREATE TABLE experiments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        account TEXT NOT NULL,
        slot_at INTEGER NOT NULL,
        draft_id INTEGER,
        style TEXT NOT NULL,
        recipe TEXT NOT NULL,
        why TEXT,
        learned TEXT,
        state TEXT NOT NULL DEFAULT 'made',
        made_at INTEGER NOT NULL,
        posted_at INTEGER,
        rating TEXT,
        rated_at INTEGER,
        message_id INTEGER
    );
    CREATE INDEX experiments_by_account ON experiments (account, slot_at);
    CREATE INDEX experiments_by_draft ON experiments (draft_id);
    """,
    # 36 (his picks, his words, 12 Dec 2026: "if I send you a meme, then analyzing that, seeing the template context
    # for the experiment, then choosing if we keep that template or the style or what we learn from that meme … at
    # night time"): memes he sends on Telegram as great, kept at once and read at night. state: new, read, failed.
    # reading: JSON, the AI's reading (memebank's, plus template, source, context, style). verdict: JSON, what was done.
    """
    CREATE TABLE his_picks (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        path TEXT NOT NULL,
        page TEXT,
        note TEXT,
        state TEXT NOT NULL DEFAULT 'new',
        made_at INTEGER NOT NULL,
        read_at INTEGER,
        reading TEXT,
        verdict TEXT,
        tries INTEGER NOT NULL DEFAULT 0
    );
    CREATE INDEX his_picks_by_state ON his_picks (state, id);
    """,
    # 37 (1.19.0): replies to the comments on his Instagram posts and reels, as on YouTube (his words, 15 Dec 2026:
    # "if user commenting something on my reel or video, I want them to feel special by replying them. So like we
    # are doing on YouTube, I want to do that on Instagram also"). ig_replies: one row per comment, like yt_replies
    # (account: the account's short name; username: the commenter's, only for the @ code puts before the reply; the
    # AI never sees it). ig_memory: what each post or reel is about, made once and kept: Vidur's own post's words, a
    # ClipKaro clip's lines (matched by its Instagram caption), or Gemini watching a reel that has no transcript.
    """
    CREATE TABLE ig_replies (
        comment_id TEXT PRIMARY KEY, thread_id TEXT NOT NULL, account TEXT NOT NULL, media_id TEXT NOT NULL,
        text TEXT, round INTEGER NOT NULL DEFAULT 1, who TEXT, username TEXT, state TEXT NOT NULL, why TEXT,
        due_at INTEGER, tries INTEGER NOT NULL DEFAULT 0, reply_id TEXT, reply TEXT, posted_at INTEGER,
        checks INTEGER NOT NULL DEFAULT 0, published_at INTEGER, seen_at INTEGER NOT NULL);
    CREATE INDEX ig_replies_by_state ON ig_replies (state, due_at);
    CREATE INDEX ig_replies_by_thread ON ig_replies (thread_id);
    CREATE TABLE ig_memory (
        media_id TEXT PRIMARY KEY, account TEXT, kind TEXT, caption TEXT, source TEXT, video_id TEXT, ranges TEXT,
        card TEXT, words TEXT, made_at INTEGER, tries INTEGER NOT NULL DEFAULT 0, tried_at INTEGER, problem TEXT);
    """,
    # 38 (1.20.0): a reply that would speak for him goes to his alerts bot first (his words, 16 Dec 2026: "for these
    # kind of reply you can simply give me an alert kind of thing on my Vidur ... to approve this or to cut these part
    # and the rest of the reply can stay, or the reply on your own"). State "asking": draft is the AI's reply, cut the
    # same without its stock opening, flag why it waits, asked_msg the alert card's message id, asked_at when sent;
    # state "approved": `reply` is the text he chose, posted at the next run. Every refused draft is kept in drafts.
    """
    ALTER TABLE ig_replies ADD COLUMN draft TEXT;
    ALTER TABLE ig_replies ADD COLUMN cut TEXT;
    ALTER TABLE ig_replies ADD COLUMN flag TEXT;
    ALTER TABLE ig_replies ADD COLUMN asked_msg INTEGER;
    ALTER TABLE ig_replies ADD COLUMN asked_at INTEGER;
    ALTER TABLE ig_replies ADD COLUMN drafts TEXT;
    """,
    # 39 (1.21.0): Reels go out by themselves at their time unless he skips (his word, 16 Dec 2026: "from now on you
    # can simply post reels without my approval as well … if I not click on post now, you could post it on their
    # time"). post_at: when it goes out (NULL while it waits for his own song, or once decided); tries: tries at its
    # time that failed.
    """
    ALTER TABLE reels ADD COLUMN post_at INTEGER;
    ALTER TABLE reels ADD COLUMN tries INTEGER NOT NULL DEFAULT 0;
    CREATE INDEX reels_by_time ON reels (state, post_at);
    """,
    # 40 (1.22.0, VD-001, 22 Dec 2026): every AI call counted by model and by the step that asked, with what it came
    # to. The health check of 22 Dec found Gemini's free calls used up every morning and nobody could see by whom:
    # the usage table counts per key only. day: the service's own day (Gemini's turns at midnight Pacific).
    """
    CREATE TABLE ai_calls (
        day TEXT NOT NULL, service TEXT NOT NULL, model TEXT NOT NULL, key_name TEXT NOT NULL, step TEXT NOT NULL,
        calls INTEGER NOT NULL DEFAULT 0, ok INTEGER NOT NULL DEFAULT 0, limited INTEGER NOT NULL DEFAULT 0,
        busy INTEGER NOT NULL DEFAULT 0, cut INTEGER NOT NULL DEFAULT 0, failed INTEGER NOT NULL DEFAULT 0,
        tokens INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY (day, service, model, key_name, step));
    """,
    # 41 (1.23.0, VD-002, 23 Dec 2026): the repo watch. One row per repo ever met (host: github or huggingface), or per
    # post whose repo could not be found (repo NULL). state: waiting (for the night), judged, lost (not found, gone, or
    # never readable). tier: message (7 of 10 and up), sunday (6, a list of links, a project on hold), no. need: the
    # line of the project's card it answers, so one need gives one message. answer: his button (task, no, later), or
    # done (Claude has written the task). result: everything the judge said, as JSON.
    """
    CREATE TABLE repo_finds (
        id INTEGER PRIMARY KEY AUTOINCREMENT, host TEXT NOT NULL DEFAULT 'github', repo TEXT COLLATE NOCASE,
        source TEXT NOT NULL, link TEXT, caption TEXT, found_at INTEGER NOT NULL,
        state TEXT NOT NULL DEFAULT 'waiting', tries INTEGER NOT NULL DEFAULT 0, problem TEXT, judged_at INTEGER,
        step TEXT, tier TEXT, project TEXT, need TEXT, why TEXT, size INTEGER, result TEXT,
        sent_at INTEGER, answer TEXT, answered_at INTEGER, UNIQUE (host, repo));
    CREATE INDEX repo_finds_by_state ON repo_finds (state, tier, sent_at);
    """,
]


class Conn(sqlite3.Connection):
    """A connection that knows the thread it was opened in, so release() can let go of its write."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.thread = threading.get_ident()


_OPEN: "weakref.WeakSet[Conn]" = weakref.WeakSet()


def release() -> int:
    """Commit the open write of every connection of this thread. Called before every web call (net.request) and
    every long helper program (card drawings, the Reel), so no other job waits on a write held while the internet or
    a drawing answers: on 8 Dec 2026 the YouTube replies job failed with "database is locked" because the trend radar
    held a write during its Instagram calls. Returns how many writes were committed."""
    me, n = threading.get_ident(), 0
    for c in list(_OPEN):
        if getattr(c, "thread", None) != me:
            continue
        try:
            if c.in_transaction:
                c.commit()
                n += 1
        except sqlite3.Error:          # closed, or busy: left as it is
            pass
    return n


net.add_before(release)


def is_locked(e: BaseException) -> bool:
    """True for SQLite's "database is locked" (another job's write outlasted BUSY_SECONDS)."""
    return isinstance(e, sqlite3.OperationalError) and "locked" in str(e).lower()


def locked_again(conn, job: str, now: int | None = None, most: int = 3) -> bool:
    """Count a run of `job` that failed on a lock; True when `most` runs in a row did (then he hears of it). A lock
    that the next run (10 minutes later) gets past is not worth a message. Any good run resets it (lock_cleared)."""
    now = int(now or time.time())
    try:
        conn.rollback()
        seen = get_meta(conn, "locked_runs") or {}
        n = int((seen.get(job) or {}).get("n", 0)) + 1
        seen[job] = {"n": n, "at": now}
        set_meta(conn, "locked_runs", seen)
        conn.commit()
    except sqlite3.Error:
        return False
    return n >= most


def lock_cleared(conn, job: str) -> None:
    try:
        seen = get_meta(conn, "locked_runs") or {}
        if job in seen:
            seen.pop(job)
            set_meta(conn, "locked_runs", seen)
            conn.commit()
    except sqlite3.Error:
        pass


def connect(path: str | Path) -> sqlite3.Connection:
    """Open the database (making it if needed) and bring it up to the newest layout."""
    if str(path) != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=BUSY_SECONDS, factory=Conn)
    conn.row_factory = sqlite3.Row
    _OPEN.add(conn)
    if str(path) != ":memory:":
        conn.execute("PRAGMA journal_mode=WAL")   # the chat and a timed job can use the file at the same time
    migrate(conn)
    return conn


def migrate(conn: sqlite3.Connection) -> int:
    have = conn.execute("PRAGMA user_version").fetchone()[0]
    if have > len(MIGRATIONS):
        raise RuntimeError(f"This database is from a newer Vidur (layout {have}; this code knows {len(MIGRATIONS)}).")
    for n in range(have, len(MIGRATIONS)):
        conn.executescript("BEGIN;" + MIGRATIONS[n] + f"PRAGMA user_version = {n + 1}; COMMIT;")
    return len(MIGRATIONS)


def save_channel(conn, c: dict, now: int, day: str | None = None) -> None:
    """Add or update one channel. With `day`, today's numbers are also kept in the history."""
    conn.execute(
        """INSERT INTO channels (id, slug, name, handle, role, niche, subscribers, total_views, video_count, updated_at)
           VALUES (:id, :slug, :name, :handle, :role, :niche, :subscribers, :total_views, :video_count, :now)
           ON CONFLICT (id) DO UPDATE SET
             slug = excluded.slug, name = excluded.name, role = excluded.role, niche = excluded.niche,
             handle = COALESCE(excluded.handle, handle),
             subscribers = COALESCE(excluded.subscribers, subscribers),
             total_views = COALESCE(excluded.total_views, total_views),
             video_count = COALESCE(excluded.video_count, video_count), updated_at = excluded.updated_at""",
        {"handle": None, "subscribers": None, "total_views": None, "video_count": None, **c, "now": now})
    if day and c.get("subscribers") is not None:
        conn.execute("INSERT OR REPLACE INTO channel_stats VALUES (?, ?, ?, ?, ?)",
                     (c["id"], day, c["subscribers"], c.get("total_views"), c.get("video_count")))


def save_video(conn, v: dict, now: int) -> bool:
    """Add or update one video, and note its views now if they moved. Returns True for a video not seen before."""
    is_new = conn.execute("SELECT 1 FROM videos WHERE id = ?", (v["id"],)).fetchone() is None
    conn.execute(
        """INSERT INTO videos (id, channel_id, kind, title, published_at, duration_s, views, likes, comments, status,
                               first_seen, updated_at)
           VALUES (:id, :channel_id, :kind, :title, :published_at, :duration_s, :views, :likes, :comments, :status,
                   :now, :now)
           ON CONFLICT (id) DO UPDATE SET
             kind = excluded.kind, title = excluded.title, status = excluded.status,
             published_at = COALESCE(excluded.published_at, published_at),
             duration_s = COALESCE(excluded.duration_s, duration_s),
             views = COALESCE(excluded.views, views), likes = COALESCE(excluded.likes, likes),
             comments = COALESCE(excluded.comments, comments), updated_at = excluded.updated_at""",
        {"duration_s": None, "likes": None, "comments": None, "status": None, "views": None, **v, "now": now})
    if v.get("views") is not None:
        _note_views(conn, v["id"], v["views"], v.get("published_at"), now)
    return is_new


def _note_views(conn, video_id: str, views: int, published_at: int | None, now: int) -> None:
    """Keep views over time without filling the disk: hourly for a video's first 14 days, daily after that."""
    last = conn.execute("SELECT at, views FROM video_views WHERE video_id = ? ORDER BY at DESC LIMIT 1",
                        (video_id,)).fetchone()
    if last is not None:
        young = published_at is not None and now - published_at < 14 * DAY
        gap = 50 * 60 if young else 23 * 3600
        if views == last["views"] or now - last["at"] < gap:
            return
    conn.execute("INSERT OR REPLACE INTO video_views VALUES (?, ?, ?)", (video_id, now, views))


def save_items(conn, source: str, topic: str, items: list[dict], now: int) -> int:
    """Add collected items (news, trends, calendar entries). Returns how many were new."""
    new = 0
    for it in items:
        extra = json.dumps(it["extra"], ensure_ascii=False) if it.get("extra") is not None else None
        known = conn.execute("SELECT id FROM items WHERE source = ? AND topic = ? AND key = ?",
                             (source, topic, it["key"])).fetchone()
        if known is None:
            conn.execute(
                """INSERT INTO items (source, topic, key, title, url, publisher, published_at, happens_at, extra,
                                      first_seen) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (source, topic, it["key"], it["title"], it.get("url"), it.get("publisher"), it.get("published_at"),
                 it.get("happens_at"), extra, now))
            new += 1
        elif it.get("happens_at") is not None:   # a calendar entry can move: keep its newest date
            conn.execute("UPDATE items SET title = ?, happens_at = ?, extra = ? WHERE id = ?",
                         (it["title"], it["happens_at"], extra, known["id"]))
    return new


def log_run(conn, part: str, started_at: int, seconds: float, ok: bool, note: str) -> None:
    conn.execute("INSERT INTO runs (part, started_at, seconds, ok, note) VALUES (?, ?, ?, ?, ?)",
                 (part, started_at, round(seconds, 2), int(ok), note[:500]))


def last_runs(conn) -> list[sqlite3.Row]:
    """The newest run of each part of the collect."""
    return conn.execute(
        "SELECT part, started_at, seconds, ok, note FROM runs WHERE id IN (SELECT MAX(id) FROM runs GROUP BY part) "
        "ORDER BY part").fetchall()


def prune(conn, now: int, keep_days: int) -> int:
    """Drop news and trends older than keep_days, and calendar entries that long past. Returns rows removed."""
    cut = now - keep_days * DAY
    n = conn.execute("DELETE FROM items WHERE source IN ('news', 'trends') AND COALESCE(published_at, first_seen) < ?",
                     (cut,)).rowcount
    n += conn.execute("DELETE FROM items WHERE source = 'calendar' AND happens_at < ?", (cut,)).rowcount
    n += conn.execute("DELETE FROM runs WHERE started_at < ?", (cut,)).rowcount
    n += conn.execute("DELETE FROM items WHERE source = 'topicnews' AND COALESCE(published_at, first_seen) < ?",
                      (now - max(keep_days, 120) * DAY,)).rowcount      # kept longer: the rating check reads it
    return n


def get_meta(conn, key: str, default=None):
    row = conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
    return json.loads(row["value"]) if row else default


def set_meta(conn, key: str, value) -> None:
    conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)", (key, json.dumps(value, ensure_ascii=False)))


def add_notice(conn, key: str, text: str, now: int | None = None) -> None:
    """A one-time line for the next daily health card (health.py), kept until that card has shown it."""
    notes = get_meta(conn, "notices", {}) or {}
    if key not in notes:
        notes[key] = {"text": text, "at": int(now or time.time())}
        set_meta(conn, "notices", notes)


def counts(conn) -> dict:
    return {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
            for t in ("channels", "videos", "video_views", "items", "runs")}
