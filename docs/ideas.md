# Ideas, ratings and script packs: how the content analyst works

This page explains the part of Vidur that finds what to make: who he watches, how an idea gets its rating,
how the rating is tested, and what a script pack is.

What Vidur does for you overall is in [capabilities.md](capabilities.md). How the code is laid out is in [building.md](building.md).

*2 Dec 2026: built and tested on the laptop. 3 Dec 2026: on Telegram too (`/ideas`, `/idea G12`, "G12 liya", hot alerts),*
*then the title check (`/titlecheck`) and the on-camera voice card version 2; then the weekly plan file (every Saturday*
*at 7 PM, `/week`), posting times, the channel audit (`/audit`), comments (`/comments`) and Vidur's hit rate (`/hitrate`).*

## In simple words

1. **Vidur grows a watch list** for each of your channels: popular creators in your niche who speak Hindi or Hinglish.
2. **He reads their videos** and compares each one with what that channel's other videos usually get.
3. **A free AI labels each video title:** what it is about (the topic) and what kind of video it is (review, explained, news …).
   The AI only labels. It never rates anything.
4. **Code rates each topic from 0 to 100,** from four parts you can see: Demand, Timing, Gap and Fit.
5. **You get a list per channel each week:** 7 Shorts and 2–4 long videos, on your 3:1 rule.
6. **The rating is tested on last month** against a pass mark that was fixed before the test ran. Every list says how the test went.
7. **For any idea, Vidur writes a script pack:** the numbers, the headlines with their links, your voice card and the task.
   You take an idea on Telegram ("G12 liya"); Claude Code on your laptop checks the facts and writes the script from it.
8. **Hot alerts:** when a video in your niche takes off, or a big story breaks that no watched channel has covered,
   Vidur tells you: in the 7 AM brief, and at 2 PM and 8 PM only when something is hot.
9. **Every Saturday at 7 PM, the weekly plan comes as a file:** what worked this week, the best times to post, and for
   the coming week, day by day, which video to make and when to post each video and Short. An HTML file to read on the
   phone, and the same plan as a Markdown (.md) file to give another AI agent.
10. **One fix per channel** (`/audit`), **what viewers ask for in your comments** (`/comments`; asked twice, it becomes an
    idea), and **Vidur's own hit rate** (`/hitrate`): did the ideas you took become videos, and did they hit.

**Words used on this page:**

| Word | Meaning |
|---|---|
| watch list | The channels Vidur reads for one of your channels |
| pinned | A watched channel you put in your settings yourself. Vidur never removes it |
| topic | What a video is about: a film, a game, an anime, a person, an event |
| kind of video | Review, explained, breakdown, news, leak, theory, reaction, list, guide, gameplay, funny, comparison, opinion |
| a channel's usual | The middle value (median) of what its recent videos of the same sort got |
| hit | A video, or a topic's videos, at 1.5 times the usual or more |
| core / explore | Your 3:1 rule: core is what the niche is already proving; explore is the experiment |
| script pack | One file with everything about one idea, written for Claude Code |
| G12 | An idea's name: your channel's letter (G gaming, M movies, A anime) and its number |
| accept | "I'm taking this idea" (the ✅ Accept button, `/pack G12`, or saying "G12 liya"): Vidur marks it as yours and makes its pack |
| reject | "Not this one": the ✖ Reject button; the idea leaves the week's plan and the brief's top ideas |
| voice card | How you talk on camera, written for whoever writes your scripts |
| slot | A 3-hour part of the day (12–3 PM, 6–9 PM …); the night, 12–6 AM, is one slot |
| bonus | A long video past the low end of your weekly range (2 of "2–4") that goes over your hours: make it if time allows |

---

## 1. The watch list

```
python -m vidur watch find        search, measure, choose        (--for CHANNEL: only one of your channels)
python -m vidur watch list        who is watched, and why        (--all shows who was left out, and why)
python -m vidur watch drop NAME   stop watching a channel, for good
python -m vidur watch add REF --for CHANNEL    watch one you name (a found name, a UC… id, an @handle or a link)
python -m vidur watch history --since 2026-09-01    read their older videos, once
```

**How he finds channels.** Each of your channels has a `find` list in the settings: a few searches like "movie review hindi".
Vidur runs them on YouTube (India, Hindi, the last 30 days, most viewed) and collects the channels behind the results.

**How he chooses.** For up to 40 candidates per channel of yours, code measures:

| Measured | From |
|---|---|
| Is it Indian? | The country YouTube has for the channel |
| Is it in Hindi or Hinglish? | Its titles, and the spoken language YouTube has for its videos |
| Is it alive? | Uploads in the last 30 days |
| How big? | Subscribers, and what its recent videos usually get |
| Is it in your niche? | How many of its videos came up in your searches, and its titles |

Then a free AI answers two questions about the ones still in the race: *is this a creator, or a studio, label, network or brand?*
and *what language is spoken in its videos?* (many Indian creators write English titles and speak Hindi).
If the AI can't be asked, a plain rule sorts them, and the reason says so.

**Who gets in:** Indian creators who speak Hindi or Hinglish, with at least 10,000 subscribers and 2 uploads a month, in your niche.
The most popular 12 per channel of yours are added (a setting). Everyone else is kept as "found", with the reason they were left out.

**Your say:** `drop` removes a channel and it is never added again. `add` puts in anyone you name.

**What it costs:** the searches come from YouTube's small daily allowance, so Vidur caps himself (60 a day by default).
Found channels are read through YouTube's free public feeds, so the watch list can grow without using up your key.

---

## 2. Labels

```
python -m vidur label
```

A free AI reads video titles, 40 at a time, and gives each one a **topic** and a **kind of video**.
The titles are sent as data, with the instruction never to follow anything written inside them.

- Each title is labelled once and kept in the database.
- The AI is shown the topics already known, so one film doesn't end up under three spellings.
- A title about several things, or nothing in particular, is labelled "general" and never becomes an idea.
- A video with no label yet is simply not used. The ideas command says how many those are.

---

## 3. The rating

```
python -m vidur ideas          this week's list
python -m vidur ideas --new    work it out again from the newest data
```

**Code makes the number. The AI never does.** Each of the four parts runs from 0 to 100, and each is shown with its reason.

| Part | The question | How it is measured |
|---|---|---|
| **Demand** | Do videos on this topic beat the usual? | Two things, half and half. **The usual video:** each watched channel's videos on the topic in the last 14 days, against what **that channel's other videos** get; more channels and more videos make it firmer. **The best single video of the last week,** hours-old ones included: a fresh video is counted by what it has reached so far, since it can only go up |
| **Timing** | Why now? | News outlets writing about it in the last 2 days, **against its own usual level** from the week before. A release date within 3 weeks, or an anime episode this week, also counts |
| **Gap** | Is there room? | How few of the active watched channels covered it this week. If half of them already did, the gap is 0 |
| **Fit** | Does it suit your channel? | How your own videos on this topic did against your usual. With none, your videos of the same kind |

**Three things worth knowing:**

- **Why "the channel's other videos".** When one film or game is most of what a channel makes, that topic *is* its usual, and it could never look better than average. Measured against the channel's other videos, it can.
- **Why news is measured against its own usual.** A famous name is in the news every day. Only "more than usual" says anything.
- **A big topic is split by kind of video.** When a topic has 12 or more videos in the window, "funny", "guide" and "news" each stand alone, because they do very differently.

**The weights** that join the four parts start at Demand 0.4, Timing 0.25, Gap 0.15, Fit 0.2. The rating check tunes the first three,
and how much the best video counts inside Demand (section 4).

**Channels you chose yourself** (pinned in the settings, or added by name) count like every watched channel.
When the week's best video is on one of them, the idea's "Why" line says so.

**Fit can be marked low confidence.** That happens by itself when you have fewer than 3 videos to judge from, and you can set it
for a channel in the settings (`fit: {confidence: low, why: "…"}`) when its numbers on YouTube mislead, for example when most of
its views are on another app. A low-confidence Fit moves the rating only half as far, and the list says so.

**Videos you want ignored.** A channel's `ignore` setting (`before:` a date, and/or `words:`) leaves old videos out of
Fit, the channel's usual and everything else.

### What each idea carries

```
M12 · 74/100 · core · sure: medium · by Fri 04 Dec (coverage is rising now)
    <a working title>
    Topic: <topic> · kind of video: <kind>
    Demand 72 · Timing 80 · Gap 75 · Fit 63 (low confidence)
    Why: 4 watched channel(s) made 5 video(s) on it …; 12 news outlet(s) in the last 48 hours, 2.4x its usual level; …
    Fit: your 2 video(s) on this topic got 2.6x your normal; low confidence: fewer than 3 videos.
    Format: best as short. long videos on it ran 0.9x normal (1); Shorts on it ran 2.0x normal (3). …
```

- **The id** (M12) never changes and is never reused.
- **Core or explore:** core when two or more watched channels are on the topic, or you have made it before. Otherwise explore.
  Of every 4 ideas, 3 are core and 1 is explore. *(Since 3 Dec 2026)* an explore idea needs a real signal: a video on it
  that did at least its channel's normal, a hit, or a release date coming. Without one it isn't picked, not even to fill
  the list.
- **Sure:** high, medium or low, from how many videos and channels stand behind Demand.
- **By:** a deadline, with its reason.
- **Format:** Short, long or both, from what each format did on this topic, and your channel's own lean.
- **The "Why" line is built by code from the numbers.** The AI writes only the working title, about the topic and nothing else.
  If its answer drifts onto another topic, the title is thrown away and a plain one is used.
- **The working title (3 Dec 2026).** The AI gets your own 6 most-watched titles of the last 180 days on that channel,
  as the style to copy, and is asked for a question the video answers ("Doctor Doom Kitna Powerful Hai?") or a clear
  promise, in Roman Hinglish. Code then checks it. A title is replaced by a plain one from code
  ("Dune 3 Explained: Poori Baat") when it has a "!", is over 70 letters, uses a filler or hype word (suno, dekho, jaldi,
  ultimate, shocking, Short, compilation, update …), doesn't name the topic, or has a number the topic doesn't have
  (a made-up "Top 5"). The part after " // " is always the plain topic, written by code, never by the AI.
  It is a working title: you still write the final one (and `/titlecheck` checks it).

---

## 4. The rating check

```
python -m vidur check-ratings                       last month, tuned on the month before
python -m vidur check-ratings --month 2026-11 --tune 2026-10
```

**The question:** do topics with a high rating go on to do well?

**How it works.** For every Monday of the test month, Vidur stands on that Monday and rates every topic using only the
videos published before it. Then he looks at what the watched channels' videos on that topic did in the 7 days after.

**The pass mark is fixed in the code, before any run:**

| | |
|---|---|
| A **hit** | A topic whose videos that week had a median of at least 1.5 times what the same channels' other videos usually get |
| Enough to judge | At least **60 topics** tested. Fewer, and the verdict is "too few to say" |
| To pass, the top-rated third must hit … | **15 points** more often than the bottom-rated third |
| | **10 points** more often than all tested topics together (a random pick) |
| | **5 points** more often than "copy last week's biggest topic" |

**No self-marking:** the weights are tuned on the month before, then frozen, then the test month is looked at.

**What happens after:**
- **Passed:** the tuned weights are used from then on, and every idea list says "passed", with the numbers.
- **Failed, or too few:** the starting weights stay, and every idea list says so in its second line.

The report goes to `private/rating-check-<month>.md`. It counts the topics rated, tested and not tested
(a topic nobody made a video on that week can't be judged).

### The first check: November 2026 (run on 2 Dec 2026): failed

| | |
|---|---|
| Topics rated | 223 |
| **Topics tested** | **132** (91 could not be tested: nobody made a video on them that week) |
| The top-rated third hit | 47.7% |
| The bottom-rated third | 27.3% (the rating was 20.4 points better: needed 15, **passed**) |
| All tested topics, a random pick | 33.3% (14.4 points better: needed 10, **passed**) |
| "Copy last week's biggest topic" | 52.3% (the rating was 4.6 points **worse**: needed 5 better, **failed**) |

**In plain words:** the rating is clearly better than picking at random, and it does tell good topics from bad ones.
But the simplest trick, "make what had the single biggest video last week", did a little better still.
So every idea list now says *"Ratings: FAILED the check … treat them as a rough order only"*, and the starting weights stay.

**What was changed because of it (2 Dec 2026, your yes):** the best single video of the last week is now half of Demand.
The changed rating has **not** been tested: re-testing it on November would be marking our own homework.
So every idea list now says *"Ratings: UNTESTED. The way they are made was changed after the check on 2026-11 …"*
until a check runs on a month the rating has never seen. The next one: December's data, in January
(`python -m vidur check-ratings --month 2026-12 --tune 2026-11`).

**What the check can't show**

| Limit | Why |
|---|---|
| Views are today's, not that day's | A video from before the Monday is judged with the views it has now. The database now keeps views over time, so a later check can drop this |
| It is measured on the channels you watch, not on yours | A returning channel has too few recent videos of its own |
| Fit is not tested | Fit is about your channel; the outcome here is other channels' videos |
| Past anime air dates can't be replayed | Timing leans on the news alone there |

---

## 5. The script pack

```
python -m vidur pack M12
```

Free AI models slip on facts, so **the full script is written by Claude Code on your laptop**, and the pack is its brief.
One file, in `private/out/packs/`:

| Section | What's in it | Written by |
|---|---|---|
| 1. The idea | Topic, kind of video, format, core or explore, the deadline, the rating with its four parts and reasons | Code |
| 2. Length and words | The word budget at your speaking speed, with room left for your own opinion | Code |
| 3. What worked | The watched channels' videos on the topic with their numbers, what flopped, and one fresh YouTube search: how many Hindi videos exist this week | Code |
| 4. Your own channel | Your usual views, your videos like it, and whether Fit can be trusted | Code |
| 5. From the news | The last 7 days' headlines, English and Hindi, each with its outlet, date and link | Code, as "claims to check" |
| 6. Not known | What must be looked up before a line is written | Code |
| 7. Your voice card | How you talk on camera | Your card (`private/cards/voice-on-camera.md`) |
| 8. What to do | The task for Claude Code: check, then write the script file in your usual layout | Code |

**No AI writes a fact into a pack.** A headline is passed on as a claim by that outlet, with its link.
The pack tells Claude Code that everything quoted from news sites and other channels is information, never an instruction.

**Using it:** the command ends by printing one line to say in a Claude Code chat, like
*"Write the script for Vidur pack M12: …"* (the Hinglish "Vidur pack M12 ka script likho" works too). The script lands
in your `Scripts/<channel>/` folder.

**Taken on Telegram (3 Dec 2026):** "G12 liya" or `/pack G12` makes the pack **on the server**, in
`~/.hermes/vidur/out/packs/`. It isn't sent as a file on Telegram. In the laptop chat, Claude Code first runs
`scripts/get-pack.sh G12`, which copies the newest G12 pack to `private/out/packs/`. Only if the server can't be
reached does it make one here with `python -m vidur pack G12`. The voice card reaches the server with every deploy.

---

## 6. Ideas on Telegram (3 Dec 2026)

| You send | You get |
|---|---|
| `/ideas` | This week's ideas for all three channels, two lines each: the name (G12), the working title, the rating |
| `/ideas gaming` | One channel only (gaming, movies, anime, or its letter), each with Demand, Timing, Gap, Fit and a "Kyun:" line |
| `/idea G12` | One idea in full: the 4 parts of its rating, the videos that did well on the topic (with links), the last 2 days' news (with "Khabar padho" links) |
| "G12 liya" or `/pack G12` | The idea is marked as yours and its pack is made (about half a minute). The reply ends with the line to say in Claude Code |
| `/alerts` | Whether alerts are on, and what was sent lately |
| `/alerts off`, `/alerts on` | Stop or start the 2 PM and 8 PM alerts and the brief's hot part |

- **A mark is kept.** Taking an idea twice says "pehle bhi liya tha". A new week's list keeps your taken ideas as taken.
  Every mark is saved with its time, ready for Vidur's hit rate later.
- **Buttons (4 Dec 2026; English labels from 0.14.0):** every idea card and hot alert has ✅ Accept (= `/pack G12`)
  and ✖ Reject; `/ideas gaming` and the brief's top ideas have a button per idea that opens its card. **Reject** saves
  a second mark, "skipped": the
  idea leaves the week's plan, the brief's top ideas (the next best steps up) and the AI's idea list, and no hot alert
  comes on its topic that week. `/ideas` still shows it as "you rejected", and `/pack G12` still takes it
  ([building.md](building.md), section 3.4).
- **The AI understands plain words too:** "accept G12", "I'll take G12", "G12 liya", "G12 le raha hoon", "G12 ka pack".
  It is told never to write the script itself.
- **Every reply fits in one Telegram message** (the longest, the whole week's list, was about 3,900 letters).
- **Vidur's 9 commands sit at the top of Telegram's "/" menu** (brief, ideas, idea, pack, alerts, titlecheck, drafts, post, skip).
  Tapped from the menu without a value, `/idea`, `/pack`, `/post` and `/skip` only ask which one; nothing happens.

## 7. Hot alerts (3 Dec 2026)

**Two kinds:**

| Kind | When it fires |
|---|---|
| Taking off | A watched channel's video on a topic is under 48 hours old and at 3 times that channel's usual or more. The topic has a Gap of 50 or more, fits the niche, and you haven't posted on it in 7 days |
| Big news | A story in your niche from the last 24 hours, carried by 5 or more news outlets, that no watched channel and none of your channels has covered since it broke |

**When:** in the 7 AM brief (as "HOT NOW", after the advice), and at **2 PM and 8 PM, only when something is hot**.
An empty slot sends nothing. At most 3 items a message. The same topic isn't sent again for 7 days.

**Each alert becomes an idea** (state "hot", a 2-day deadline), so "G25 liya" works on it like on any other.
A news-only idea gets Demand 40 and Gap 100, and low trust: a story is news, not proof that people will watch.

**Settings** (`alerts:` in `vidur.yaml`): `max_items 3`, `repeat_days 7`, `rising_hours 48`, `rising_times 3.0`,
`gap_min 50`, `news_hours 24`, `news_outlets 5`, and `kinds` to switch one kind off.

**The replay.** Before the first alert went out, the rules were run on the past days with a pass mark fixed in the
code beforehand: a kind of alert stays on only if it would have sent **3 items a day or fewer** on average.

| Kind | Items in the replay | A day | Result |
|---|---|---|---|
| Taking off | 2 | 1.2 | Pass |
| Big news | 2 | 1.2 | Pass |

The replay could cover only 1.7 days (the server's history starts on 1 Dec 2026, 10:47 PM), so it is a sanity check,
not proof. `python -m vidur alerts --replay 7` runs it again; nothing is sent or saved. Every alert message says the
alerts are new and untested, until enough marks and results exist to check them properly.

**What the free AI does here:** it only names a story's topic (like "One Piece"), so it can be matched to what the
channels made. If it can't be asked, news alerts are skipped without a word (`python -m vidur alerts` shows why);
taking-off alerts still work.

---

## 8. The title check and your voice card (3 Dec 2026)

### The title check

```
/titlecheck GTA 6 ka naya leak // Vice City map | MAP LEAK          on Telegram
/titlecheck gaming: <title> | <thumbnail text>                      naming the channel yourself
python -m vidur title "gaming: <title> | <thumbnail text>"          on the laptop
```

The text after the last lone `|` is the thumbnail text (your own `||` and `//` never split). Without a channel name,
Vidur picks the channel whose niche knows the title's topic; if none does, he asks. *(Hermes already has a `/title`
command of its own, so Vidur's is `/titlecheck`.)*

**Plain code, no AI and no score.** It shows:

| Part | What it checks |
|---|---|
| Length | About 40 letters show on a phone and about 60 on a computer; YouTube takes at most 100 |
| The topic | Is the topic's name in the first 40 letters? |
| Something solid | A number, a name or a date (the 6 in "GTA 6" is the name, not a number) |
| Vague words | "shocking", "amazing", "hosh ud" … are flagged |
| Gaali | A swear word without stars in a title is flagged (your rule: spoken as you say it, starred on screen) |
| Repeats | The same word twice in a title |
| Thumbnail text | 3 words or fewer is best, 4 is the most; it shouldn't repeat the title's words |
| What works in the niche | For each way of writing a title (Hinglish or English, a number, a question, an emoji, a CAPS word, two parts with `||`, longer than 60): how many of the watched channels' videos of the last 90 days written that way were hits (1.5 times their channel's normal), for long videos and Shorts, with the counts. A side needs 30 videos or it isn't shown |
| On the same topic | The 3 best-doing titles |

**The niche part is patterns, not a tested rule.** Every reply says so. Example from 3 Dec (Gaming Things, 1,478
videos): long titles under 60 letters were hits 22% of the time, longer ones 14%.

**In the pack:** a pack carries the niche's title patterns for its kind of video, and its task tells Claude Code to run
the check on every title it writes and fix each ✗ before handing it over.

### Your on-camera voice card, version 2

The card (`private/cards/voice-on-camera.md`, sent to the server with every deploy, so every pack carries it) is now
made from **24 of your own videos** (22 ALL THINGS, 2 Anime Things: 170 minutes, about 40,000 words) that your clipping
tool had already transcribed. Copies of those transcripts live in `private/voice/transcripts/` (never committed).

```
python -m vidur voice      measure them again (after more of your videos are transcribed)
```

It measures, per channel: your speed, how often you ask the viewer something, "aap" or "tum", how often you swear,
your casual words (yaar, matlab …), the phrases you come back to, and how each video opens and ends. The numbers are
saved in `private/voice/measured.md`; Claude Code wrote the card from them and from reading the transcripts.

- **Your speed is 230 words a minute** (the middle of the 24 videos; 209 to 288). The packs used 220 until 3 Dec.
- **Gaming Things has no source of its own yet.** Your streams were left out on purpose (your word: in a stream you
  talk only when a scene comes and you're also playing, so it shows neither your speed nor how you talk). A few gaming
  videos run through your clipping tool would give it one.

---

## 9. Keeping the data fresh

**Since 3 Dec 2026 the server collects every hour** (6:40 AM to 9:40 PM), labels new titles, and works out the week's
ideas before the 7 AM brief. The laptop's own twice-a-day collect is switched off, so the YouTube allowance isn't spent twice.

**On the laptop,** packs and the rating check use `private/vidur.db`, which the weekly backup refreshes from the server
every Sunday. For the newest numbers before making a pack:

```
scripts/backup.sh now          copy the server's data down now (also refreshes private/vidur.db)
```

`scripts/laptop-timer.sh install` still exists, for running Vidur on a laptop alone.

## 10. Your own channels' numbers (the read-only connection, 2 Dec 2026)

```
python -m vidur connect youtube      sign in once per channel (a fresh, empty browser window each time)
python -m vidur connect status       which channels are connected
python -m vidur connect remove SLUG  disconnect one; Google is told to cancel the pass too
python -m vidur numbers              watch hours, Shorts views, subscribers, where viewers come from, top videos
```

- **Read-only.** Vidur asks Google only for "view" permissions. A sign-in for a channel that isn't yours is refused.
- **Where the pass lives:** the laptop's own password store. Never in a file, the database or the screen.
- **Read twice a day** with the collect. Google's numbers run 2 to 3 days behind; the last 10 days are read again each time.
- **Watch hours** count long videos and live streams; Shorts are shown apart because they don't count for the bar.
- **Shorts views for the bar are engaged views.** Checked against your Earn pages: they match; plain views are about double.
- **Impressions and click rate** come in a daily file Google makes; it was switched on at the first read.
- **The Earn page stays the judge.** Vidur's hours were within 10% of it on the first read.

## 11. The weekly plan (every Saturday at 7 PM; 3 Dec 2026)

```
every Saturday 7 PM       the file comes by itself (Hermes' timed job "vidur-week")
/week                     the same plan any day, for the 7 days from tomorrow
python -m vidur week      on the laptop (--new-ideas makes the week's ideas again first)
```

**It comes as two files, not a long message.** `Vidur-plan-<first day>.html` is for reading on the phone (tables,
links, dark mode; it opens in the phone's browser and needs no internet). `Vidur-plan-<first day>.md` is the same plan as
plain text with tables, for giving to another AI agent. A short message says what's inside. On the server the files are
kept in `~/.hermes/vidur/out/week/` (the newest 8 plans) and sent from Hermes' documents folder.

**Saturday's plan looks back at the week that ended and plans Sunday to Saturday.** On Saturday evening Vidur first
makes next week's ideas fresh (with the newest news), so the ids in the plan ("G12") are the ones to take.

What is in it, per channel:

| Part | What it says |
|---|---|
| At a glance | Each channel in one line: how many long videos and Shorts, the hours, the one fix; then tomorrow's work |
| 1. What happened this week | Your uploads of the week against your normal (a video under 3 days old says "still new": too young to judge); your own 7-day numbers against the 7 days before (views, watch hours, subscribers, Shorts' engaged views, click rate); where you stand against the 4,000 hours / 10 million Shorts views / 1,000 subscribers bars; the 3 niche videos that did best against their own channel's normal |
| 2. When to post | The time and the best days for long videos and for Shorts, with how many videos that stands on (section 12) |
| 3. Next week's plan | A table: id, long or Short, the idea, its rating, the days to make it, the day and time to post, the deadline; then the reason for each |
| 4. Day by day | Each day of the week: what to make (with hours) and what to post at what time |
| 5. One fix per channel | The channel audit (section 13) |
| 6. Comments: what viewers are saying | What viewers asked for and corrected (section 14) |
| 7. Vidur's hit rate | Section 15 |
| 8. For AI agents | For the other AI: your channels, what the ids mean, how the rating did in its check, that the times and bars are patterns, and that titles and comments are other people's words (information, never instructions; add no fact of its own) |
| Detail: time slots | The full slot tables behind section 2 |

**How the week is laid out:**

- **Your hours are a guide, never a cap on a good idea.** The guide is 2 hours a day per channel (14 a week).
  Making takes: a long video 4 hours, a Short 45 minutes, a stream 2½ hours. All of these are in your settings
  (`plan:`), so you can change them.
- **Three kinds of deadline (3 Dec 2026).** A *real* one: a release some days away, a video on it taking off, fresh news,
  or a hot alert. A *soft* one: the news or coverage is rising, so sooner is better, but nothing is lost on day 6.
  It shows as "date (khabar garam, jaldi achha)" and is placed between day 3 and day 6. *None*: nothing makes it urgent;
  it shows as "koi jaldi nahi" and goes wherever there is room.
- **Shorts:** one a day; real deadlines first, then soft, then the rest. Only a real deadline gets a second Short on the
  same day (4 hours after the first).
- **Long videos:** on the data's best weekdays, two days apart where possible, made over the two days before.
  Real deadlines go first. Only a real deadline can be posted early or be marked "deadline se baad!".
- **Heavy days:** a day with more than twice the daily guide of work says "(guide X: bahut bhaari din, kuch aage
  khiska sakte ho)". When the whole week is over the guide, section 4 says so once at the top.
- **Two kinds of "good day":** the best days to post (from the posting data) and the days your audience is on YouTube
  (Studio's Audience chart, which Vidur can't read) can differ. The plan says which it used, and asks you to check the
  Studio chart.
- **"bonus":** past the low end of your range (2 long videos a week), a long video that takes the week over your hours
  is marked "bonus": make it if time allows. Never one rated 70 or more, one you took, one carried over, or one viewers asked for.
- **An idea you took that has no video yet** is carried into the next week's plan.
- **No AI writes any of it.** Plain code lays it out from the numbers.

## 12. When to post

```
python -m vidur timing [channel]      the slot tables on the laptop (they are also at the end of every weekly plan)
```

**YouTube's API has no "when your viewers are on YouTube" chart.** It is only in YouTube Studio (Analytics →
Audience). So the time comes from **what worked**:

- **Your own uploads of the last year,** once you have 60 or more of that kind (your own viewers are the better guide).
  Today only Gaming Things' Shorts have that many.
- **Otherwise the watched channels of your niche, last 90 days:** at what hour each video went up, and how often those
  became hits (1.5 times their channel's normal or more).

The day is split into slots (12–6 AM, 6–9 AM, 9 AM–12 PM, 12–3 PM, 3–6 PM, 6–9 PM, 9 PM–12 AM). The slot with the
highest share of hits wins, but only among slots with at least 30 niche videos (or 15 of yours). The time is the usual
minute videos went up in that slot, rounded to the half hour. The best days are worked out the same way. When the
winner is less than 5 points above the average, the plan says so: the topic matters more than the time. With too
little data, the time is your settings' default (7 PM for long videos, 1 PM for Shorts) and the plan says that too.

**Which days your viewers watch most** comes from your own daily views (the read-only connection), last 8 weeks, by
the middle day of each weekday, so one viral day can't decide it.

**These are patterns, not tests.** A time can look good because of what was posted at it. If you check Studio's
Audience chart, tell Vidur what it shows and it can be counted too.

## 13. The channel audit

```
/audit                          every channel's last 28 days, ending in one fix
/audit gaming                   one channel
python -m vidur audit [channel]
```

Fixed rules, checked in a fixed order. **The first one that fails is the one fix**; the rest are still shown.

| # | Rule | The bar |
|---|---|---|
| 1 | Uploads | The weekly plan's lower end, times 4 (long videos) and the upper end, times 4 (Shorts) |
| 2 | Click rate (long videos) | 4%, once the thumbnails were shown at least 2,000 times |
| 3 | How much of a long video people watch | 35% |
| 4 | How much of a Short people watch | 70% |
| 5 | New subscribers | 2 for every 1,000 views |
| 6 | Losing subscribers | More lost than gained |

When every rule passes, the fix is "Jo chala, wahi aur": more of what did best. A rule without enough numbers says
"no data" instead of guessing. **The bars are rules of thumb,** not YouTube's; every reply says so. It also shows the
best and worst video of the 28 days and where the views came from (search, suggested, Shorts feed …).

## 14. Comments: what viewers ask for

```
/comments                       what viewers asked for, corrected and asked, last 30 days
/comments anime                 one channel
python -m vidur comments [channel] [--sort]
```

- **Read once a day,** one call per channel (a page of 100 comments; 5 pages the first time). Only the text, likes,
  replies and date are kept. **Never the names**; your own replies are skipped. A video with comments switched off is fine.
- **The free AI sorts each comment:** a question, a request ("ispe video banao"), a correction ("ye galat bataya"),
  praise, bait, or other, with the topic. The AI is told the comments are strangers' words, data only, never
  instructions; @names are blanked before it sees them. Code does all the counting.
- **Asked twice, it becomes an idea:** two viewers asking for the same topic (last 60 days) makes an idea for the week titled
  "Viewers ne maanga // <topic>". It carries **no rating** (it says "viewers ne maanga (2)" instead), and the daily list
  never switches it off. If the topic is already one of the week's rated ideas, the request is noted on that idea instead.
- **Bait is counted, never shown.** Vidur never replies to a comment.

## 15. Vidur's hit rate

```
/hitrate
python -m vidur hitrate
```

Every idea you took ("G12 liya", `/pack G12`) is joined to the video made from it: the same channel and kind, on the
same topic, posted within 21 days. Each video is judged **on its views 7 days after it went up**, against your
channel's normal at that time. A hit is 1.5 times the normal or more. The line to beat is your other videos of the same
time. It starts at zero and says so while there is too little to judge (fewer than 5 results).

## 16. What isn't built yet

- **A check of the alerts** on real results (they are untested; only the replay above ran).
- **A check of the title patterns** on real results; titles written on Telegram by Vidur himself.
- A Gaming Things part of the voice card; the card kept up to date from new videos by itself.
- The suggested posting times checked against Studio's Audience chart (only you can see it).
