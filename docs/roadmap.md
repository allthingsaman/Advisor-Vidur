# Roadmap: what gets built, in order

*3 Dec 2026 (fourth version). Times are estimates, counted in Claude Code chats.*

## Where we are

| Done | Date |
|---|---|
| The idea, the planning rounds and the decisions (`../discussion.md`) | 29–30 Nov 2026 |
| **The step 0 trial:** your channels read, sources and free limits measured, video packs tested on free AI | 29 Nov 2026 |
| **The verdict: built on Hermes Agent.** You said yes | 30 Nov 2026 |
| **All keys added and tested** (NVIDIA, Z.ai, OpenRouter, YouTube, the Telegram bot, your user number) | 30 Nov 2026 |
| **The Oracle account:** Free Tier, no payment method saved, region Mumbai | 1 Dec 2026 |
| **The server:** `vidur`, 2 cores, 12 GB, Ubuntu 24.04, Mumbai. Oracle was full, so a retry script got it on try 107 | 2 Dec 2026 |
| **Step 0's install:** Hermes on the server, keys moved, settings, the first persona, your new Telegram bot. Main model **Nemotron 3.5 Super** (Nemotron 3 Ultra was too crowded); replies in about 10 s ([install.md](install.md), Stage 3) | 2 Dec 2026 |
| **Renamed to Vidur.** New jobs: publisher, business advisor. Persona designed. Redesigned as a Hermes plugin with a tab on Hermes' configuration page | 1 Dec 2026 |
| **The core code** (the Hermes-free half of step 1): settings, database, key pool, small AI calls, collectors (YouTube, news, trends, anime calendar), outlier score, the brief's facts, commands. 121 tests, and one real collect on the laptop: 9 channels, 519 videos, 267 headlines | 1 Dec 2026 |
| **Read-only connections to your 3 YouTube channels:** watch hours, Shorts engaged views, subscribers, where viewers come from, top videos, read twice a day; impressions and click rate from Google's daily file. Checked against your Earn pages ([ideas.md](ideas.md), section 10) | 2 Dec 2026 |
| **The test day report** (`../step0-install-report.md`): the free setup lasts a day; Nemotron 3.5 Super stays the main brain | 3 Dec 2026 |
| **Step 1 on the server:** the Vidur plugin (four tools, `/brief`, `/drafts`, `/post`, `/skip`), the guard (no terminal, files, code or browser for the chat), persona v2 ("tum"), the 7 AM brief laid out by code, the hourly collect, posts to your Telegram channel only on `/post`, the configuration page as a service, a weekly backup to the laptop ([building.md](building.md), section 3.2) | 3 Dec 2026 |
| **The laptop half of step 2 (content analyst):** the watch list Vidur grows (36 Hindi-speaking creators found, 12 per channel), a free AI labelling about 4,100 video titles, ideas with ratings made by code, the rating check on November (**failed** its pass mark: better than random by 14 points, but "copy last week's biggest topic" did 5 points better; 132 topics tested), the script pack for Claude Code, and a twice-a-day collect on the laptop. 183 tests ([ideas.md](ideas.md)) | 2 Dec 2026 |
| **Step 2b: ideas, packs and hot alerts on Telegram:** `/ideas`, `/ideas gaming`, `/idea G12` (with links), "G12 liya" or `/pack G12` (your mark is saved, the pack is made on the server, `scripts/get-pack.sh` brings it to the laptop), hot alerts in the 7 AM brief and at 2 PM and 8 PM only when something is hot, `/alerts off`. The alerts' replay passed its fixed pass mark (1.2 items a day per kind, on 1.7 days of history). 241 tests ([ideas.md](ideas.md), sections 5 to 7) | 3 Dec 2026 |
| **Step 2c: the title check and your voice card v2:** `/titlecheck <title> \| <thumbnail>` (plain rules and the niche's title patterns with counts, no AI, no score); packs carry the patterns and Claude Code must check every title; the on-camera voice card rewritten from 21 of your own videos (`python -m vidur voice` measures them); your speed set to **230** words a minute. 255 tests ([ideas.md](ideas.md), section 8) | 3 Dec 2026 |
| **Step 2d: the weekly plan, the audit, comments and the hit rate:** every Saturday at 7 PM (and `/week` any day) a plan file, an HTML for the phone and a .md for another AI agent: what worked this week, when to post (from what worked: the API has no "viewers online" chart), and day by day what to make and when to post each video and Short, sized to your hours (2 a day per channel, a guide that never drops a good idea); `/audit` (one fix per channel), `/comments` (read daily without names; asked twice, it becomes an idea), `/hitrate`. 289 tests ([ideas.md](ideas.md), sections 11 to 15) | 3 Dec 2026 |
| **Step 3: the business advisor:** the 9 AM daily report (`/daily`), the five weekly-plan fixes, `/score` (the last 7 days per channel, Instagram, your GitHub projects), `/monetise` (both bars, the date at this pace, what 1 Feb needs), goals (`/goals`, `/target`; 7 Shorts and 2 long a week per channel until you change them), the Sunday 10 AM business review (`/weekreview`), and read-only Instagram (built; waits for your sign-in). 315 tests | 3 Dec 2026 |

**Your tests (3 Dec):** `/brief`, `/drafts`, `/post` (went out to @atgamingthings) and a voice note worked. **Still to do:** send `/new` once on Telegram (your chat started before persona v2, and Hermes keeps the persona a chat started with); a friend messages the bot. The message format gets reworked together later.
**Step 2b, for you to test:** `/ideas`, `/idea G12`, `/pack G12`, then "Write the script for Vidur pack G12" in a laptop Claude Code chat; `/alerts off` and `/alerts on`; the first alert (8 PM, if anything is hot) and the brief's "ABHI HOT" part.
Since 3 Dec evening Vidur's commands sit at the top of Telegram's "/" menu (your wish).
**Step 2c, for you to test:** `/titlecheck` with a title of yours; read the new voice card (`private/cards/voice-on-camera.md`) and say what's wrong; the next script you ask for.
**Open question:** three early ALL THINGS videos (Jan–Feb 2022) end with "main tha gaurav from all things", so they were left out of the voice card. Are they yours?
**Step 2d, for you to test:** the first Saturday 7 PM file (open the HTML on the phone; give the .md to your other AI agent); `/week`, `/audit`, `/comments`, `/hitrate`; compare the suggested times with Studio's Audience chart; say if 4 hours a long video and 45 minutes a Short are right.
**Version 1 = everything on this page, by Sun 6 Dec 2026** (your word, 3 Dec night: build it all first, polish after). Order: the 9 AM daily report (built 3 Dec), the five weekly-plan fixes (built 3 Dec, Vidur 0.7.2), the rest of step 3 (built 3 Dec, Vidur 0.8.0), step 4 (built 4 Dec, Vidur 0.9.0), step 5 (built 4 Dec, Vidur 0.10.0), step 6 (built 4 Dec, Vidur 0.11.0), step 1b (the tab, built 4 Dec, Vidur 0.12.0), Telegram buttons (your wish, built 4 Dec, Vidur 0.13.0; [building.md](building.md), section 3.4), English by default (your rule, built 4 Dec, Vidur 0.14.0; building.md, "The language line"), the Instagram auto-DM on one post (your wish for the Oracle reel, built 4 Dec; building.md, section 3.5), then the GitHub release as "Vidur Assistant". Left in step 2: a Gaming Things source for the voice card.

**The daily report, for you to test:** the first 9 AM report (Fri 4 Dec); `/daily`; do yesterday's views look right next to Studio?

---

## The build steps

| Step | What gets built | What you can do after it | Chats *(est.)* |
|---|---|---|---|
| **0. Install Hermes** | Hermes on the server; keys; Telegram locked to you; NVIDIA plus backups; voice notes; approvals; the first persona. **The test day,** including a tiny test plugin and the configuration page through SSH | Chat with Vidur by text or voice; reminders; quick research | 1 |
| **1. Vidur's base** | ✅ *Done (1 and 3 Dec):* your settings, the key pool, the collectors, the plugin, the persona v2, the hourly collect, the 7 AM brief, `/post` for your Telegram channel. ✅ *Done 4 Dec (1b, Vidur 0.12.0):* **the Vidur tab** (Setup with live tests, Connections with the LinkedIn sign-in, You with the settings file, Posts to look at, Persona; [building.md](building.md), section 5). ✅ *Done 4 Dec (Vidur 0.13.0):* **Telegram buttons** (Accept / Reject on ideas, a button per idea or draft under lists, Post with a second tap / Skip on drafts, Clip Scout numbers, Yes / No before saving a watch or rule; [building.md](building.md), section 3.4). ✅ *Done 4 Dec (Vidur 0.14.0):* **English by default** (replies in the language of your message; everything Vidur sends on his own, and every button, in English; titles and script hooks stay Hinglish) | Open the configuration page; get a brief every morning; tap instead of typing | 1 more |
| **2. Content analyst** | ✅ *Done (2 and 3 Dec):* the watch list, ideas with ratings, the rating check, the script pack ([ideas.md](ideas.md)), the read-only YouTube connection; ideas, packs and hot alerts on Telegram, and your marks ("G12 liya"). *Done 3 Dec (2c):* the title check, your voice card v2. *Done 3 Dec (2d):* the weekly plan file (Saturday 7 PM), posting times, the audit, comments, Vidur's hit rate. *Left:* a Gaming Things source for the voice card. **The whole step:** **Shorts first:** 7 Short ideas and 2–4 long ideas a week per channel, with your 3:1 rule; scores (outlier, Hindi gap, format); the video pack and Short scripts with their checks; titles, audit, weekly plan, comments; hot alerts. **Added 2 Dec:** the watch list grown per niche (popular Hinglish channels first); your on-camera voice card from your own videos; read-only connections to your 3 YouTube channels; the ratings tested on last month's data before you see them | Ask for any pack; get ideas and alerts with deadlines | 1–2 more |
| **3. Business advisor** | ✅ *Done 3 Dec:* the 9 AM daily report (`/daily`), `/score`, `/monetise`, goals, the Sunday review, read-only Instagram (*left:* your Instagram sign-in). **The whole step:** The scoreboard; goals; the Sunday business review; blunt decision answers. **Added 2 Dec:** read-only connections to your 2 Instagram accounts; the monetisation tracker (1,000 subscribers and the watch hours, against the 1 Feb 2027 change); Vidur's own hit rate (*its first part, for ideas, built in step 2d*) | A weekly review with one decision to make | 1 |
| **4. Publisher** | ✅ *Done 4 Dec (Vidur 0.9.0):* the profile card, `/linkedin` drafts in your voice from the work log, GitHub releases and best videos; the code check and the checker AI's fact check; a picture card with every draft, `/photo N` for your screenshot; `/post N` and `/post N 5pm` (the timed job `vidur-publish`); `/result N`; the 60-day reminder and the result asks in the morning brief; `scripts/worklog.sh` (*left:* your LinkedIn sign-in and the first real post; the Posts page is on the tab since 4 Dec, to look at: `/post` publishes). **The whole step:** Your profile card (LinkedIn profile, resume) and LinkedIn voice card; **the work feed from your laptop**; drafts **with an image**; the AI-sounding check; **`/post`, `/skip`, `/drafts`**; scheduling; the Posts page; the 60-day reminder | Approve and publish LinkedIn posts from Telegram | 2 |
| **4b. Instagram auto-DM** | ✅ *Built 4 Dec (your wish):* everyone who comments on the one post you name gets your exact DM (Instagram's private reply: no follow needed, within 7 days of the comment), once per person; each auto-DM has a name (0.16.0): `/autodm oracle on`, `/autodm oracle off` or "Oracle auto DM off" in the chat, `/autodm`; the timed job `vidur-autodm` every 5 minutes; a line in the 7 AM brief; Meta's Unified Login since 0.16.0 (*left:* the login configuration, the testers and the Instagram sign-in, and the first real comment from a friend; "Allow access to messages" is on; [building.md](building.md), section 3.5) | Everyone asking for a guide gets it while you sleep | 1 |
| **5. Scout** | ✅ *Done 4 Dec (Vidur 0.10.0):* Clip Scout at 8 AM (Podcasts, Mysteries and the Open Feed, with code filters and the free AI's 0–10 score), tech news at 10 AM (one item per story, a "why it matters" line), jobs at 11 AM (free remote boards, company boards you name, Adzuna once its key is in), your own keyword watches (`/watches add`, or one message), `/clips`, `/news`, `/jobs`, `/watches`, the timed job `vidur-scout` every 15 minutes; nothing is sent twice (*left:* your look at the first lists, and the Adzuna key if you want India's job sites). **The whole step:** Clip Scout, **with picks for your Open Feed clipping channel**; the watch engine with tech news and jobs | Pick clips each morning; make any watch with one message | 1–2 |
| **6. Learning and links** | ✅ *Done 4 Dec (Vidur 0.11.0):* your rules (`/rule`, or a correction in the chat that waits for your yes) in every prompt of their place and in the packs; your picks (ideas taken, clips picked with `/clip N`) and results (hit rate, LinkedIn numbers) shown by `/learned` and the Sunday review; Clip Scout puts channels you picked first and shows its judge your picks; the LinkedIn writer learns from 3 posts with numbers; hand-offs: `/clip N` for ClipKaro, an EditKaro brief with PostKaro's posting texts next to every script, the script itself for Tulika AI; weekly backups were already running (Sunday 10 AM) (*left:* X posting, only if you want it; learning needs your marks and results to start). **The whole step:** Learning from marks, edits and results; **hand-offs to ClipKaro, Tulika AI, EditKaro and PostKaro** ([capabilities.md](capabilities.md), "Working with your other tools") and Claude Code; weekly backups; X posting if you want it | Vidur fits you better over time | 1 |

**In total: about 10–13 chats' worth of work.** Since 3 Dec 2026 the steps can run one after another in the same chat (your word).

**The order is yours (1 Dec 2026):** content first, then business, then the publisher. Growing the channels and your presence is the first priority.

**Step 0 is also the test.** If the free AI services don't last a normal day, or no free model can hold Vidur's persona,
we stop and rethink before building more.

---

## After the first version

| Idea | Note |
|---|---|
| **X posting** | About $0.015 a post through X's API. Reading X is the expensive part |
| **Threads, Bluesky** | Free official posting |
| **Carousels drawn by code** | A post's points turned into a swipeable document |
| **Other chat apps** (WhatsApp, Discord) | Hermes already supports them |
| **Voice replies** | Hermes already has them (`/voice on`) |
| **Reddit watching** | Needs a free Reddit app login |
| **Reading X, Instagram trends** | Paid or restricted |
| **Claude "paid mode"** | A switch, if you ever want Claude's API in place of free models |
| **Claude Code using Vidur's tools** | Through MCP over SSH ([building.md](building.md), section 10) |
| **Tulika AI avatar** | On days you can't record, Tulika makes the video from Vidur's full script |
| **Links to EditKaro, PostKaro and Tulika** | Optional switches. Vidur stays standalone |
| **A public address for the configuration page** | With a password and HTTPS, for people who can't use SSH |
| **Retention coach** | Send your retention file; Vidur replies with the one fix |
| **A LinkedIn Page** for your tools | Needs LinkedIn's company approval |
| **Open-source release** | Under a unique public name ([building.md](building.md), section 11) |
