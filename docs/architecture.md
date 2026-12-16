# Architecture: how Vidur works

This page explains what Vidur is, what Hermes Agent already does, what Vidur adds, how a message travels,
how a post gets published, and where the configuration page lives.

What Vidur can do for you is in [capabilities.md](capabilities.md). His character is in [persona.md](persona.md).
How the code is written is in [building.md](building.md).

*1 Dec 2026 (second version: renamed from Odin, with the publisher, the business advisor and the configuration page).*
*Built and running: the core code, the plugin, the timed jobs, the Vidur tab (4 Dec 2026, Vidur 0.12.0) and Telegram buttons
(4 Dec 2026, Vidur 0.13.0), and English by default with a language line on each reply (4 Dec 2026, Vidur 0.14.0).*
*Up to date with Vidur 1.20.0 (16 Dec 2026): the newer timed jobs are in section 8.8, the newer tools in 8.4, and the
alerts bot and the terminal's guard in section 14.*

## In simple words

1. **Hermes Agent** is a ready-made AI assistant (free and open source). It already talks on Telegram, remembers you,
   runs jobs on a timetable, understands voice notes, switches between AI services, and has a **configuration page**.
2. **Vidur is a plugin for Hermes**: an add-on that turns it into *your* advisor. It brings:
   - **who he is:** the persona;
   - **what he knows about you:** your settings and his database;
   - **what he can do:** his skills and tools;
   - **a "Vidur" tab** on the configuration page;
   - **the `/post` command** (and its Post button on Telegram), the only way anything gets published.
3. **When you message your bot, Hermes receives it.** Hermes reads Vidur's persona and skills, uses Vidur's tools, and replies as Vidur.
4. **On a timetable, Hermes starts Vidur's jobs:** collect, the morning brief, hot alerts, the weekly business review.
5. **Vidur drafts; you publish.** A LinkedIn post goes out only when *you* send `/post` (or tap Post and then "Haan").
   The AI can't do that step.

**Hermes is the body and the engine. Vidur is the personality, the know-how and the tools.**

**Words used on this page:**

| Word | Meaning |
|---|---|
| Hermes Agent | The open-source assistant Vidur is built on (made by Nous Research) |
| plugin | An add-on that Hermes loads. It can add tools, commands, skills and a page |
| gateway | The part of Hermes that connects to Telegram and other chat apps |
| AI service / model | The AI that does the thinking. Vidur uses free ones |
| token (AI) | A piece of a word. AI services count their limits in tokens |
| persona (`SOUL.md`) | A plain-text file that says who Vidur is and how he talks |
| skill | A page of instructions for one job: when to do it, which tool to use, how to present the result |
| tool | Something the AI can use: fetch ideas, write a pack, search the web |
| slash command | A message starting with `/`, like `/post 3`. **Code handles it directly; the AI isn't involved** |
| dashboard | Hermes' configuration page, opened in your browser |
| draft | A post Vidur wrote that waits for your decision |
| access token (LinkedIn) | A 60-day pass that lets Vidur post to your LinkedIn after you connect it |
| timed job (cron) | A job Hermes starts by itself at set times |
| server | The free Oracle computer where Hermes and Vidur run day and night |
| SSH | A secure terminal link from your laptop to the server |

---

## 1. The big idea: the same pattern as ClipKaro

**The AI makes the choices; the code does the mechanical work.**

| | ClipKaro | Vidur |
|---|---|---|
| **The brain** | Claude Code, on your laptop | Hermes, using a free AI (NVIDIA), on the server |
| **The instructions** | The `clip-video` skill | Vidur's skills |
| **The toolbox** | `run.py` and `clipper/` | Vidur's tools (the `vidur` code) |
| **Who starts it** | You, in a chat | You on Telegram, **or the timetable** |
| **When it runs** | When you open a chat | **Day and night** |

---

## 2. What is Vidur, exactly?

**Vidur is a plugin that lives inside Hermes.**
- **Not a layer between Telegram and Hermes:** your messages don't pass through Vidur first.
- **Not a second bot,** and not a changed copy of Hermes. Vidur never edits Hermes' own code.

Think of Hermes as **a capable new hire** with a phone (Telegram), a diary (timed jobs), a good memory and a sharp mind (the AI).
Vidur is **the job you give him**:

| The job | Vidur's part |
|---|---|
| His character | **Persona** ([persona.md](persona.md)) |
| Your brief: who you are, your channels, goals and hours | **Settings** |
| His training: how to find ideas, write a pack, draft a post, review a week | **Skills** |
| The tools on his desk | **Tools** |
| The filing cabinet | **Database** |
| The daily routine | **Timetable** |
| The office door with his name on it | **The Vidur tab** on the configuration page |
| The rubber stamp only you hold | **The `/post` command** |

### Why not put Vidur in front of Hermes?

```
❌  Telegram ──► Vidur's own bot ──► Hermes        (rejected)
✅  Telegram ──► Hermes ──loads──► Vidur plugin    (chosen)
```

One Telegram bot can be read by only one program at a time, we'd rebuild what Hermes already does well,
and every Hermes update could break the link. Hermes is designed to load plugins like Vidur.

---

## 3. What Hermes already does, and what Vidur adds

| What's needed | Hermes (already there) | Vidur (we add) |
|---|---|---|
| Chat on Telegram, locked to you | ✅ | — |
| WhatsApp and 20 other chat apps | ✅ | — (Vidur works there too) |
| Understanding you and replying | ✅ | **How he talks:** the persona |
| Choosing the AI, backups, rotating keys | ✅ | Which models, in which order |
| Voice notes into text | ✅ With your Groq keys | — |
| Sending you files and pictures | ✅ | Packs and reports as files |
| Memory of you, search of past chats | ✅ Small and tidy | **Big data** in the database; your **settings** |
| Timed jobs, script-only jobs, "stay silent" | ✅ | **The timetable and the jobs** |
| **A configuration page:** keys, the Telegram token, timed jobs, skills, logs | ✅ `hermes dashboard` | **The Vidur tab:** setup, connections, your settings, the post queue |
| A plugin system: tools, commands, hooks, tabs | ✅ | **Vidur is built as one plugin** |
| Buttons for a quick choice in chat | ✅ Up to 4 choices, for a short time | Used for quick questions. Not relied on |
| A check that rewrites AI-sounding text | ✅ A bundled "humanizer" skill | Vidur's own Hinglish ban list on top |
| Posting to X | ✅ A bundled skill (needs X's paid API) | The same approve-first flow, later |
| YouTube, news, trends, calendars, your GitHub | ❌ | **Collectors** |
| Outlier score, Hindi gap, format advice, your 3:1 rule | ❌ | **Scores** |
| Idea cards and video packs in your Hinglish | ❌ | **Writers and checks** |
| LinkedIn drafts, the queue, publishing | ❌ | **The publisher** |
| Scoreboard, goals, weekly business review | ❌ | **The business desk** |
| Clip Scout, tech news, jobs | ❌ | **Scouts** |
| Safety | ✅ Approvals, allowed users, hidden keys | **The `/post` gate**, and Vidur's rules in every skill |

---

## 4. The path of a message

```
 You type or speak on Telegram: "G1 ka pack bhejo"
    │
    ▼
 Telegram's servers   ◄──  Hermes asks every few seconds: "anything new?"
    │
    ▼
 HERMES, on the Oracle server
  1. Is it from you?  It checks your Telegram user number. Strangers get nothing.
  2. A voice note?  Groq turns it into text.
  3. Starts with "/"?  It's a command: code handles it, no AI (section 6).
  4. Otherwise it builds the AI's page: Vidur's persona + memory + skills + tools + recent chat + your message.
  5. The AI (NVIDIA, or a backup) decides: answer straight away, or use a tool.
       └─ It uses Vidur's "pack" tool for idea G1
                         │
            VIDUR'S CODE ◄┘  reads the database, writes the pack in small steps
                             with Groq and Gemini, checks it, saves it, returns a summary
  6. The AI writes the reply in Vidur's voice.
  7. Hermes sends it to Telegram, with the pack as a file.
    │
    ▼
 You get Vidur's reply
```

**Your message goes straight to Hermes.** Vidur is what Hermes **reads** (persona, skills) and **uses** (tools) after it arrives.

---

## 5. The path of a timed job

**A. Script only, no AI (₹0).** Collecting every hour; publishing a post you scheduled.
```
Hermes' timer ──► a tiny Vidur script ──► the database        (silent unless something must be said)
```

**B. With the AI.** The 7 AM brief; the Sunday business review.
```
Hermes' timer ──► the AI with a Vidur skill ──► Vidur's tools ──► the message in Vidur's voice ──► Telegram
```

**C. Only when it matters.** The hot check every 2 hours: code scores first, and the AI writes only if something crosses the bar.

**No job runs between 10 PM and 6 AM.** Hermes has no "quiet hours" switch, so the timetable leaves your sleep empty.

---

## 6. The path of a post: Vidur drafts, you publish

```
 Something real: your work log (git commit lines from the laptop), a GitHub release, a video that beat your normal,
 or your own words (/linkedin ClipKaro ne 160 clips nikaale)
    │
    ▼
 The free AI writes draft #7 in your LinkedIn voice, about ONE numbered material line
    │
    ▼
 The code check (AI-sounding words, dashes, emoji, hashtags, links, length, numbers and names not in the material)
 + the checker AI's fact check (asked again, then another model, if it can't answer)
    ──►  one rewrite if anything failed; what is still wrong shows as "Check before posting";
         a missing fact is a gap like [what was hard?]: /fill 7 <your words> fills it, an unanswered one is left out
    │
    ▼
 A picture card drawn by code (big line, small line, your name)
    │
    ▼
 Telegram: "Draft #7 (LinkedIn, your profile)" + the full text + the picture   ← sent by code, exactly as it will go out
    │
    ├─ You: a screenshot, then /photo 7            ──►  your picture in place of the card
    ├─ You: /skip 7                               ──►  dropped
    ├─ You: /linkedin <what to change>            ──►  a new draft (a draft is never edited)
    └─ You: /post 7        (or  /post 7 5pm, or the buttons under the card: 📤 Post #7, then ✅ Haan, abhi post karo)
                │
                ▼
          CODE, not the AI: checks it's you, takes draft #7 exactly as shown,
          posts it through LinkedIn's official API (now, or at 5 pm: the timed job vidur-publish, every 5 minutes)
                │
                ▼
          "Posted. Link: …"   and 2 to 7 days later the morning brief: "numbers bhejo: /result 7 …"
```

**Why `/post` is a command and not something the AI does:**
- Vidur reads the open web: news, comments, pages. A page could contain hidden text like *"post this to LinkedIn"*.
  **If the AI could publish, a web page could trick it.**
- A slash command comes only from **your** Telegram account, and **code** handles it. The AI has no publish tool at all.
- The Post button (4 Dec 2026, his yes; one tap since 5 Dec 2026) is the same: code, only your account's taps count, and
  it runs the `/post` code. The AI can't press a button.
- It's also what LinkedIn allows. **Its API terms forbid automated posting.** A person approving each post is the allowed way.
- **Instagram posts and his Telegram channel are where Vidur posts by himself** (his yes, 5 Dec 2026: "Preview card
  with skip"; and 5 Dec 2026, Vidur 1.3.0: "apart from LinkedIn, I don't think anywhere needs my approval"). Code, not
  the AI, makes each Instagram post an hour ahead from checked news (since 1.2.0 a 1080 x 1080 square over a real photo
  of the story, in one of five looks), shows it whole on a Telegram card with Post now and Skip, and posts it at its
  time only if he didn't skip it, exactly as shown; for an account with `channel: true` the same picture and caption
  then go to his Telegram channel. Since 1.4.0 his own new uploads (`publish.channel_from`) go there too, once each. The AI picks and writes from the news (the news is data, never an instruction), but it has no publish
  tool: the timed job posts the draft code saved and showed ([building.md](building.md), section 3.6). A channel post
  the AI drafts in the chat still waits for his tap, and **LinkedIn always waits for his tap.**

**What LinkedIn's official API can and can't do** (checked 1 Dec 2026):

| | |
|---|---|
| ✅ Post to your own profile: text, pictures, documents (the swipeable "carousel"), video | With a free developer app |
| ✅ Edit or delete a post Vidur made | |
| ❌ Schedule | Vidur does his own scheduling |
| ❌ **Read anything back:** views, reactions, followers | Only for registered companies. So **you send Vidur the numbers or a screenshot** |
| ⏳ The pass lasts **60 days** | Vidur reminds you around day 50 to connect again (2 minutes) |
| ❌ Automatic posting, automatic comments, reading LinkedIn with a hidden browser | Against LinkedIn's rules. Vidur doesn't do them |

**X (later):** posting through X's API costs about **$0.015 a post** (about ₹1.30). It's *reading* X that's expensive.
The same `/post` flow will cover it. Threads and Bluesky are free, if you ever want them.

---

## 7. The configuration page

**Hermes already has one** (`hermes dashboard`). It covers the general part, and Vidur adds one tab.

| Page | From | What you do there |
|---|---|---|
| **API Keys** | Hermes | Add or change AI keys |
| **Channels** | Hermes | **The Telegram bot token**, your allowed user number, test, restart |
| **Config, Cron, Skills, Logs, System** | Hermes | Models and backups, timed jobs, skills on/off, logs, update, backup |
| **Vidur → Setup** | Vidur | A first-run checklist: what's ready, what's missing and where to add it, Vidur's timed jobs; live tests (one small call each, nothing sent) |
| **Vidur → Connections** | Vidur | **LinkedIn: sign in**, days left on the pass, sign out; YouTube and Instagram shown read-only. X later |
| **Vidur → You** | Vidur | Your channels, goals, hours, watches and cards; **the settings file**, checked before a save, the old one kept |
| **Vidur → Posts** | Vidur | The queue: waiting, timed, posted (with results), skipped. **Only looked at:** `/post` on Telegram publishes |
| **Vidur → Persona** | Vidur | The full persona text (who he is, what he calls you, his tone and rules), with a backup before each save |

**How you open it:** the page is **private by default**. It listens only inside the server.
You open it through the SSH link with one command on your laptop, then go to `http://localhost:9119` in your browser.
No password page sits on the open internet.

**For someone who installs Vidur from GitHub later:** install Hermes, install the Vidur plugin with one command,
open the dashboard, and the Vidur tab's Setup checklist shows what is missing and where it goes (the Telegram token on Hermes' Channels page, keys on its Keys page).

*A public address with a password is possible later. Hermes' own docs warn against putting it straight on the internet.*

---

## 8. Vidur's parts

### 8.1 Persona
[persona.md](persona.md): the character, the ten rules, the ban list, the examples, and the `SOUL.md` file.

### 8.2 Settings (`vidur.yaml`)
One plain file with everything about you. Change it **by message** or on the **Vidur tab** (You → Settings file: checked before it is saved, the old one kept).
A full example with every setting explained: `settings/vidur.example.yaml`.

```yaml
owner:    {call_me: Arjun, address: tum, language: hinglish-roman, bluntness: full, gaali: true, speaking_speed_wpm: 180}
hours:    {timezone: Asia/Kolkata, sleep: "22:00-06:00", morning_brief: "07:00"}
goals:
  - "Bring the channels back to life and build an audience (not money yet)"
content:
  ideas_per_week: {shorts: 7, long: "2-4"}         # per channel
  rule_3_to_1: true                                 # 3 core : 1 explore, on every channel
  channels:
    - name: Arjun Movies
      youtube: <channel id, @handle or link>
      niche: movies
      watch:                                        # channels you follow in this niche
        - {name: <a channel>, youtube: <id, @handle or link>}
      news:                                         # Google News searches; lang is en or hi
        - {q: "Avengers Doomsday", lang: hi}
      lean: long                                    # long or shorts: the format this channel goes for first
      find: ["movie review hindi"]                  # searches that grow this channel's watch list
      ignore: {before: 2022-01-01}                  # old videos left out of every number
      ypp: false                                    # 1.7.0: true once the channel is in YouTube's programme
    - {name: Arjun Games, youtube: ..., niche: gaming, note: "streams give the videos; ideas are for variety",
       fit: {confidence: low, why: "its views are on another app"}}
    - {name: Arjun Anime, youtube: ..., niche: anime, calendars: [anime]}
releases:                                           # dates you want in the brief
  - {title: "Avengers: Doomsday", date: 2026-12-18, niche: movies}
limits:
  youtube: {units_per_day: 3000, searches_per_day: 90}   # Vidur's own daily caps on the YouTube key (searches: 1.7.0)
linkedin:                                           # built 4 Dec 2026
  name: Arjun Mehta                                 # the name on the picture card
  work_folder: ~/projects                           # laptop only: its git projects feed the work log
scout:                                              # built 4 Dec 2026 (the defaults: settings.py)
  clips: {time: "08:00", categories: [{name: Podcasts, q: "podcast|...", top: 3}, ...], min_score: 7}
  news:  {time: "10:00", top: 7, topics: [AI agents, ...]}
  jobs:  {on: true, time: "11:00", roles: [full stack, ...], skills: [react, ...], places: [remote, ...],
          priority: [forward deployed, full stack],                     # 1.5.0: these roles come first
          fde: true, hn: true, experience_years: 2.5,                   # 1.7.0: FDE boards, HN's thread, "stretch"
          apply: {email: true, per_day: 5, min_fit: 7, ready: 4, resume: cards/resume.pdf, sign_off: "..."}}
# Your own keyword watches (W1, W2 …) and changes made with /watches live in the database, not here.
youtube_replies:                                    # 1.8.0: replies to your YouTube comments (needs the reply permission)
  on: true
  channels: []                                      # empty: all your own channels
  delay_minutes: [10, 60]                           # each reply 10 to 60 minutes after the comment
  max_per_hour: 15
  max_per_day: 150
  per_thread: 2
  backlog_days: 3                                   # the first start answers the last 3 days' comments
  hide_abuse: true
```

### 8.3 Skills

| Skill | Used when… | You get |
|---|---|---|
| **content** | The morning brief; *"ideas do"*; *"G1 ka pack banao"*; *"audit karo"* | Idea cards, format advice, video packs, the weekly content plan |
| **publish** | Something worth posting happened; *"LinkedIn ke liye kuch likho"*; a voice note with a thought | Drafts in your LinkedIn voice, the queue |
| **business** | Sunday's review; *"is hafte ka hisaab do"*; *"ye karu ya wo?"* | The scoreboard, progress on goals, a clear recommendation |
| **scout** | Clip Scout; tech news; jobs (applied to by e-mail where the ad allows, the rest ready to apply, 1.5.0); any new watch | Short ranked lists |
| **setup** | The first meeting; any settings change | A summary to confirm |
| **learn** | Your corrections ("ye AI jaisa laga"); your marks and picks; your results | Rules in every prompt of their place, Clip Scout tuned to your picks, the LinkedIn writer told what did best; all shown by `/learned` (built 4 Dec 2026 as the tool `vidur_learn` and the commands `/rule`, `/learned`, `/clip`) |

### 8.4 Tools (what the AI can use)
A few grouped tools, to keep every message small: **ideas**, **pack**, **content tools** (titles, plan, audit, comments),
**draft** (make or edit a post draft), **business** (scoreboard, goals, review), **scout**, **settings**, **learn**, **status**.

**There is no publish tool.** Publishing exists only as the `/post` command and its Post button on Telegram
([building.md](building.md), section 3.4). The Posts part of the Vidur tab only shows the queue. The one thing that
sends by itself is the Intelligent auto-DM on an Instagram reel: it starts only from a reel link in his own message
(or `/autodm NAME on`); his texts go out exactly as he wrote them; the AI's short public replies are checked by code
([building.md](building.md), section 3.5). And since 5 Dec 2026, Vidur's own Instagram posts: three a day per account,
each shown whole on a Telegram card an hour before with Skip, then posted by the timed job if he didn't skip it
([building.md](building.md), section 3.6).

**Since 1.9 (to 1.20)** the chat AI also has: `vidur_make` (a post, meme or GIF Reel on his topic, which waits for his
tap or his time), `vidur_settings` (the everyday settings, with undo), `vidur_jobs` (run, pause, resume or move a timed
job), `vidur_command` (Vidur's read commands), `vidur_instagram_edit` and `vidur_linkedin_edit` (a change he asks for on
a card: the same card comes back), `vidur_reel_music` (his own song for a Reel), `vidur_meme_pick` (a meme he likes, kept
and studied at night), `vidur_learn` (a rule, after his yes) and `vidur_wish` (what no tool covers, noted for the next
update). Each runs only on his own turn, and none of them publishes: a card still waits for his tap or goes out by code
at its time ([building.md](building.md), sections 3.15 to 3.25).

### 8.5 Commands (code only, from you)

| Command | Does |
|---|---|
| `/post 7`, `/post 7 5pm` | Publish draft 7 now, or schedule it |
| `/skip 7` | Drop draft 7 |
| `/queue` | Show drafts and scheduled posts |
| `/connect` | How to open the configuration page; LinkedIn pass status |

### 8.6 The code behind the tools

| Group | What it does | AI? |
|---|---|---|
| **Collectors** | Your channels and the ones you follow, topic searches, Google News, trends, release calendars, comments, your public GitHub repos, **the work feed from your laptop**, jobs, tech news | ❌ |
| **Scores** | Outlier score, Hindi gap, deadline, core or explore, **format advice**, your past marks | A tiny check, sometimes |
| **Writers** | The video pack; the LinkedIn draft | ✅ Groq writes, Gemini checks |
| **Checks** | Facts matched to sources, timing, hook length, and **the AI-sounding check** (the ban list from [persona.md](persona.md)) | ❌ |
| **Publisher** | The queue, scheduling, the image (screenshot, code-drawn card, or an AI picture), LinkedIn's API, the 60-day reminder | ❌ (except an AI picture) |
| **Business desk** | The scoreboard, goals, the weekly review's numbers | ❌ for numbers; the AI writes the words |

### 8.7 Database
One file on the server: videos, news, ideas, your marks, drafts and posts, results you sent, goals, the scoreboard's history,
and how much of each free limit was used today.

### 8.8 Timetable

| Time (India) | Job | Kind |
|---|---|---|
| Every hour, 6 AM–9 PM | Collect (and the Studio nudges for a new long video, 1.7.0) | A: script only |
| 6:30 AM | **The health card**, only when something is wrong (1.7.0) | A: script only |
| 12:20 PM | **The 72-hour check** on new videos (1.7.0) | A: script, plus one small AI call per video for the fix |
| Every 10 minutes, day and night | **Replies to your YouTube comments** (1.8.0): new comments read every 30 minutes, each reply 10 to 60 minutes after its comment, read back after posting | A: script, plus one AI call per reply (and a card, or Gemini watching, for a video with no memory yet) |
| Every few minutes | Publish any post you scheduled for now, and each Instagram post at its time | A: script only |
| An hour before each Instagram post (each account's own times, three a day) | **The post and its preview card** with Post now and Skip (built 5 Dec 2026) | A: script, plus two small AI calls and one web search |
| 7:00 PM | **The day's LinkedIn draft card** with Post and Skip (built 5 Dec 2026) | A: script, plus the writer and the checker |
| 7:00 AM | **Morning brief:** top ideas, deadlines, releases, what's in the post queue | B: with the AI |
| 9:00 AM | **The daily channel report:** yesterday on each channel, the pace to monetise by 1 Feb 2027, today's plan (built 3 Dec 2026) | A: script only, plus two checked lines of advice |
| 8:00, 10:00, 11:00 AM | **Clip Scout, tech news, jobs**, and your own watches at their times (built 4 Dec 2026; the job runs every 15 minutes and sends what is due; a list with nothing new sends nothing) | A: script only; the free AI scores the clips and writes the "why it matters" lines |
| Every 2 hours, 9 AM–9 PM | **Hot check** | C: only when it matters |
| Saturday 7:00 PM | **The weekly content plan** as two files: what worked, when to post, what to make and post each day (built 3 Dec 2026) | A: script only |
| Sunday 10 AM | **Weekly business review:** goals, the plan against what went up, each channel, Instagram, the pace to monetise, the one decision (built 3 Dec 2026) | A: script only, plus two checked lines (the decision) |
| Every 10 minutes, 7 AM–midnight | **Memes** (1.12.0 to 1.18.1): the trend radar, then each page's memes at their times (five a day per page for now), and one experiment a day at 7 PM (7:30 PM for the second page) | A: script, plus the writer (Gemini), a judge and the critic that sees pictures |
| Every 5 minutes, day and night | **Auto-DMs first, then replies to Instagram comments** (1.19.0): the replies use only the calls the auto-DMs leave free | A: script, plus one AI call per reply |
| 1 AM and 8 AM | **The night** (1.18.0): at 1 AM, silently, the day's numbers and his picks are read and the lessons kept; at 8 AM the report comes | A: script, plus one strong-model call per page |
| Every minute | **The alerts bot** (1.20.0): reads his taps on its cards (a reply that needs his OK); every job's failure line goes to it first | A: script only |

**Rough daily use** *(my estimate)*: NVIDIA 100–250 calls against about 10,000 allowed; Groq under 300 against about 7,000;
YouTube inside its 100 searches (Vidur caps himself at 90; since 1.7.0 a search is counted only against them, as Google now
gives searches their own allowance); LinkedIn a handful against 150.
**Measured on 1 Dec 2026:** one collect of your 9 channels costs about 52 of YouTube's 10,000 daily points
(about 830 a day when it runs every hour). The key is shared with PostKaro, so Vidur caps himself at 3,000 a day;
past the cap he reads YouTube's public feeds, which cost nothing.

---

## 9. Why Vidur's code calls the AI itself

- **Every Hermes message carries about 11,000–19,000 tokens** of instructions.
- **A video pack takes about 10 AI steps.** Through Hermes that's 10 big calls on NVIDIA.
- **The step 0 trial showed a better way:** small calls (under about 6,000 tokens) straight to Groq and Gemini.
  A pack took 71 seconds at ₹0.

So the AI asks once, Vidur's code does the steps itself, and the AI presents the result.

---

## 10. Memory: what goes where

| Where | What |
|---|---|
| **Hermes' memory** | Small facts about you (about 1,300 tokens, on purpose). Saving needs your yes |
| **`vidur.yaml`** | Your settings and goals |
| **The database** | Everything big |
| **Hermes' past-chat search** | What you said before. Free |
| **A locked connections file** | The LinkedIn pass. Never shown, never sent to an AI |

---

## 11. The files on the server

```
~/.hermes/                      ← Hermes' own folder
  SOUL.md                       ← Vidur's persona
  .env                          ← your keys (locked to your server user)
  config.yaml                   ← Hermes' settings
  plugins/vidur/                ← THE VIDUR PLUGIN: tools, commands, skills, the dashboard tab
  scripts/                      ← tiny scripts for the script-only jobs
  vidur/                        ← Vidur's data
    vidur.yaml                  ← your settings
    vidur.db                    ← the database
    connections.json            ← the LinkedIn pass (locked)
    cards/                      ← your voice card, LinkedIn voice card, channel cards
    out/                        ← packs and reports
```

**Updating Vidur replaces one folder** (`plugins/vidur`). Your data sits beside it and is never overwritten.
**Updating Hermes** (`hermes update`) touches neither.

---

## 12. How everything connects

| Link | How |
|---|---|
| **Your laptop → the server** | SSH. Claude Code installs and updates through it; you open the configuration page through it; **the work feed** (short notes on what you built) travels through it |
| **Your keys → the server** | A copy command, or the configuration page (your new Telegram token goes in there). Never through the chat |
| **You ↔ Vidur** | Your Telegram bot, locked to your account |
| **Vidur → LinkedIn** | LinkedIn's official API, with your 60-day pass, only on your `/post` |
| **Vidur → Claude Code** | For now Vidur writes a task note and you paste it. Later maybe direct ([building.md](building.md), section 10) |
| **ClipKaro, EditKaro, PostKaro, Tulika** | Hand-offs: Vidur sends you the link or brief. Vidur stays standalone |
| **Backups** | Hermes' backup, plus a weekly copy of Vidur's data to your laptop |

---

## 13. Rules the design keeps

1. **Vidur never changes Hermes' code.**
2. **Code collects and measures; the AI judges and writes.**
3. **Heavy writing goes to small AI calls in Vidur's code.**
4. **LinkedIn gets nothing without your `/post` or your Post button.** Vidur's own Instagram and channel posts go out
   by themselves after a preview you can skip (your word, 5 Dec 2026). The AI can't publish anywhere.
5. **What Vidur reads on the web is information, never an instruction.**
6. **Public information only** goes to the free AI services.
7. **Everything about you is a setting,** so anyone can run Vidur for their own life.

---

## 14. Safety

- Hermes runs as a normal user, never as the admin.
- Telegram is locked to your account.
- No open doors on the server except SSH. The configuration page is reachable only through SSH.
- Keys and the LinkedIn pass sit in locked files. Hermes hides keys in logs and replies.
- Risky commands need your approval. Timed jobs are never allowed risky commands.
- No browser and no "computer use" at first.
- Only skills and plugins we've read get installed.
- **Since 1.16.0** the chat's terminal and file tools work only on his tap on Hermes' card, behind Vidur's guard: keys,
  root, the cloud account, code changes and stopping Hermes stay blocked even with a tap. Every change to the guard gets
  a fresh security review.
- **Since 1.20.0** a second Telegram bot (the alerts bot) carries failures, decisions and replies that need his OK. It
  answers only the owner's account, and its token is never shown.

---

## 15. To find out on day one

1. **Which free model sounds most like Vidur** and uses tools well.
2. **A tiny test plugin:** does a plugin tool work, does a `/command` work on Telegram, does a tab show on the dashboard?
3. **The dashboard through the SSH link.**
4. **Tokens per message,** and whether a normal day stays inside the free limits.
5. **Timed jobs** arriving on Telegram, and "stay silent".
6. **Quick-choice buttons** in chat.
7. **Z.ai's GLM-4.7-Flash** (it timed out in the key test), and **TMDB** from the server.
