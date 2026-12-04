# Vidur documentation

**Vidur is your personal AI advisor on Telegram:** a content analyst, a publisher for LinkedIn, and a business advisor and analyst.
He's named after Vidura, the counsellor in the Mahabharata who told the king the truth even when the king didn't want to hear it.

He's built as a **plugin for Hermes Agent**, a free, open-source assistant that provides chat, memory, timed jobs,
voice notes and a configuration page. Vidur adds the persona, the know-how and the tools.

*Status, 2 Dec 2026: **Hermes is installed on the free Oracle server and Vidur answers on Telegram** (step 0's install;*
*the test day is next).* ***The core code is built and tested on the laptop** (settings, database, key pool, collectors, outlier score, the brief's facts).*
***The laptop half of the content analyst is built too (2 Dec 2026):** the watch list Vidur grows by himself, ideas with ratings,*
*the rating check on last month, and the script pack for Claude Code ([ideas.md](ideas.md)).*
***Step 1 runs on the server (3 Dec 2026):** the Vidur plugin, the 7 AM brief, the hourly collect, and posts to your*
*Telegram channel only on your `/post` ([building.md](building.md), section 3.2). The Vidur tab came on 4 Dec 2026 (Vidur 0.12.0; [building.md](building.md), section 5), and Telegram buttons the same day
(Vidur 0.13.0; [building.md](building.md), section 3.4). From Vidur 0.14.0 he answers in the language of your
message, and everything he sends on his own is in English.*
***Ideas on Telegram (3 Dec 2026):** `/ideas`, `/idea G12`, `/pack G12` (or the Accept button) makes the pack, and hot alerts in the brief and at*
*2 PM and 8 PM when something is hot ([ideas.md](ideas.md), sections 5 to 7).*
***The weekly plan (3 Dec 2026):** every Saturday at 7 PM a plan file (HTML for the phone, .md for another AI agent), posting*
*times, `/audit`, `/comments` and `/hitrate` ([ideas.md](ideas.md), sections 11 to 15).*
***The daily report (3 Dec 2026):** every day at 9 AM (and `/daily`): yesterday on each channel, the pace to monetise by*
*1 Feb 2027, and today's work ([building.md](building.md), section 3.2).*
*He was called Odin until 1 Dec 2026.*

New here? Read the "In simple words" part of [architecture.md](architecture.md) first.

| Guide | What's inside | For |
|---|---|---|
| [architecture.md](architecture.md) | **How Vidur works:** what he is (a plugin inside Hermes), what Hermes already does and what Vidur adds, the path of a message, of a timed job and of a post, the configuration page, his parts, safety | everyone |
| [capabilities.md](capabilities.md) | **What Vidur can do:** his four jobs (content analyst, publisher, business advisor, scout), what to say to him, format advice for Shorts and long videos, the commands, and what he won't do | everyone |
| [ideas.md](ideas.md) | **How ideas are found and rated:** the watch list, the four parts of a rating, the rating check and its pass mark, the script pack, the title check, the weekly plan, posting times, the audit, comments, the hit rate | everyone |
| [persona.md](persona.md) | **Who Vidur is and how he talks:** the character, the ten rules, the list of machine-made habits he avoids, examples, the three voices, and the persona file itself | everyone |
| [building.md](building.md) | **How the code is written:** the plugin, the folder, tools, the `/post` command, skills, the Vidur tab, the database, tests, laptop → server, open-sourcing | developers, curious users |
| [roadmap.md](roadmap.md) | **What gets built, in order,** with a rough number of chats per step, and ideas for later | everyone |
| [install.md](install.md) | **Step 0, start to finish:** the free checks, creating the server, installing Hermes and setting up Vidur, and the test day. *Local only* | the owner |
| [setup.md](setup.md) | **Your part:** keys, the LinkedIn app, the Oracle server, the first login. *Local only* | the owner |
| [youtube-skills-review.md](youtube-skills-review.md) | **The free YouTube skill pack:** all 11 skills explained, and ideas for the Karo tools. *Local only* | the owner |

**Also in the Vidur folder** (all local only): `discussion.md` (the full planning history; where it differs from these pages, these pages win),
`step0-trial-report.md` and `step0/` (the trial).

## Vidur in one minute

```
 You (Telegram) ──► Hermes, on a free Oracle server ──► the Vidur plugin: persona, skills, tools
                        │                                        │
                        │ free AI: NVIDIA (+ backups)            │ free data: YouTube, Google News, trends,
                        │ voice notes: Groq                      │ calendars, your GitHub, job feeds
                        ▼                                        │ writing: Groq + Gemini, small calls
                    reply in Vidur's voice  ◄────────────────────┘

 A LinkedIn post:  Vidur drafts ──► you read it on Telegram ──► you send /post ──► code publishes it
```

- **Your message goes straight to Hermes.** Hermes reads Vidur's persona and skills, uses his tools, and replies as Vidur.
- **Vidur drafts; you publish.** Only your `/post` command sends anything out. The AI can't.
- **Keys, the Telegram token and LinkedIn** are set on Hermes' configuration page, where Vidur has his own tab.
- **Cost: ₹0.** A free server, free data and free AI.
