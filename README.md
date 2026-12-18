<p align="center">
  <img src="docs/images/vidur.png" width="150" alt="Vidur's picture: an old counsellor in a white turban and an orange robe">
</p>

<h1 align="center">Vidur</h1>

<p align="center"><b>A personal AI advisor and content manager for a YouTube creator.<br>
He lives in your Telegram, runs on your own free server, and runs your Instagram pages by himself.</b></p>

<p align="center">
  <a href="CHANGELOG.md"><img src="https://img.shields.io/badge/version-1.20.0-orange.svg" alt="Version 1.20.0"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-yellow.svg" alt="License: MIT"></a>
  <img src="https://img.shields.io/badge/python-3.11%2B-blue.svg" alt="Python 3.11 or newer">
  <a href="https://github.com/NousResearch/hermes-agent"><img src="https://img.shields.io/badge/plugin%20for-Hermes%20Agent-lightgrey.svg" alt="A plugin for Hermes Agent"></a>
</p>

Vidur is a plugin for [Hermes Agent](https://github.com/NousResearch/hermes-agent), a free, open-source assistant,
plus his own plain-Python core. He is named after Vidura, the counsellor in the Mahabharata who told the king the truth
even when the king didn't want to hear it. Vidur does the same: blunt advice from real numbers, never flattery. Built
for Hindi and Hinglish creators: he answers in the language you write in.

<p align="center">
  <img src="docs/images/hero.gif" width="800" alt="Real posts Vidur made and posted by himself, changing every few seconds: news posts about films, games and phones with the page's name, a hook, one line, the source and Vidur's round mark; memes on well-known templates with Hinglish lines; and a 3-slide carousel about a phone's price.">
</p>
<p align="center"><sub>Real output from two Instagram pages he runs, not mock-ups. Every card is drawn by his own code.</sub></p>

> 🆕 **New in 1.19 and 1.20:** a reply to every comment on your Instagram, and a second Telegram bot that speaks only
> when something needs you (a failure, a decision, a reply that would speak for you). [All versions](CHANGELOG.md).

## A day with Vidur, in your Telegram

<p align="center">
  <img src="docs/images/chat-day.jpg" width="100%" alt="Three Telegram screenshots. 7 AM, the morning update: one piece of advice (post the Doomsday theory video today, similar videos get twice the usual views), then each channel's views, subscribers and progress to YouTube's bar. 8 AM, what he learned last night: each page's posts and memes of the day, the best and weakest meme with their reach, and today's experiments. 9 AM, the daily report: yesterday's uploads with their views, the goal by 1 February with the pace needed, and today's plan.">
</p>
<p align="center">
  <img src="docs/images/chat-tap.jpg" width="100%" alt="Three Telegram screenshots. 7 PM, a LinkedIn post written from the day's real work, with its picture card and the whole text. Its end: a gap in square brackets for the owner to fill, the signature, and the Post and Skip buttons; nothing goes to LinkedIn without that tap. A Reel made from the carousel that just went out, with the trending song picked for it, the caption, the sources, and four buttons: Approve, Other song, My song, No song.">
</p>
<p align="center"><sub>Real screenshots from the owner's chat. Other creators' names are blurred.</sub></p>

## What he does, best first

### 📸 Instagram pages that run themselves
News posts from the day's checked stories (three a day per page works well): a story goes out only when a second
source reports it, and rumours, leaks, spoilers, politics, religion and crime stay out. Each card is drawn by his code
on the story's own picture (the film's still, the game's art, the phone), in a 4:5 look with a hook, the fact and the
source; faces are found first so words never cover a head. A critic looks at every card before you do, and a weak one
is drawn again. Stories with 3 checked facts become carousels. A preview comes to Telegram before each post with
**Post now** and **Skip**; with no tap, it goes out at its time.

### 😂 Memes he makes and posts himself
Five a day per page. He watches what is trending (Google Trends, YouTube's charts, the news) and which memes are
working on other pages, writes many options on a library of 500 templates, and a judge picks the best; below the bar,
the slot stays empty. Every day he tries one meme in a new style, and you rate it 🔥 Keep, 😐 Okay or 👎 Drop. Send him
a meme you like with "my pick": at night he studies it, along with the day's numbers, and the morning report says what
he learned. Never a joke on a religion, caste or community.

### 🎬 Reels with a trending song
The day's first carousel and GIF memes become 9:16 Reels. He picks a song trending on Instagram that fits, and you
choose: ✅ Approve, 🔁 Other song, 🎵 My song (a YouTube link or a file) or 🔇 No song. No tap, no post.

### 💬 A reply to every comment, on YouTube and Instagram
Each comment gets a reply 10 to 60 minutes later, starting with the person's @name, in their language (Hindi,
Hinglish or English), written from what the video or reel really says: its transcript, its captions, or Gemini watching
it when there are no words to read. Abuse is hidden, links and self-promotion are left alone, and at most 15 replies an
hour. A reply that would speak for you (agreeing with an opinion your video doesn't show, promising a part 2) waits in
the **alerts bot** for your ✅ Post it, ✂ Post without the opening, ✍ Write my own or ✖ Skip.

### 📩 Auto-DM on a reel
Send a reel's link in the chat: everyone who comments for the guide gets your DM, praise gets a thank-you, questions get
a short public answer (with a web search when it is a fact), and abuse is hidden. It slows down by itself before
Instagram's limit and stops after a quiet day.

### 💼 LinkedIn in your voice, only on your tap
Every evening a post written from your real work (your git commits and releases), with a picture card. Where only you
know something, it leaves a [gap] for you to fill. **Nothing goes to LinkedIn without your tap.** Ask in the chat to
change the words or the picture, and the same card comes back.

### 📊 Your numbers, and blunt advice on them
The 7 AM update and the 9 AM report: each channel's views, subscribers and pace toward YouTube's earning bar (the
2027 rules included), and the one thing to do today. Video ideas rated from numbers you can see, a script pack for the
idea you take, a check of every new video after 72 hours, and a Sunday review that names the one thing to change.

### 🔎 The scout
Every morning: the most-viewed new videos to clip, the news on topics you follow, and new jobs that fit you. Where a
job ad asks for an e-mail, he can apply from your Gmail with your resume; every other job comes ready to apply.

### 🎛 Everything from the chat
"Make a meme on this", "4 posts a day on this page", "pause the news scout", "use a different picture": he does it with
his own tools and confirms in one line. A setting change has an undo. He never answers "I can't": what no tool covers
is noted for the next update.

## How it works

<p align="center">
  <img src="docs/images/how-it-works.png" width="100%" alt="How Vidur works. Left: you on Telegram, and his alerts bot for what needs you. Middle: your own server, with Hermes Agent for the chat, the Vidur plugin (persona, tools, guards) and Vidur's core in plain Python with SQLite, running timed jobs day and night: the 7 AM brief, the 9 AM report, news posts, memes, Reels, comment replies, auto-DMs, the 7 PM LinkedIn card, the scout, the 1 AM learning and a health check. Right: what he reads (YouTube, news, trends, calendars, other pages' memes, job boards), where he posts and replies (Instagram, YouTube comments, your Telegram channel, LinkedIn and e-mail on your tap), and the free AI models he thinks with (Gemini, Groq, NVIDIA). At the bottom: never without you, a LinkedIn post, an e-mail, a Reel or a reply that speaks for you; never at all, the AI pressing a publish button.">
</p>

- **Your machine, your data.** There is no Vidur server, and the makers receive nothing. Keys live in your own key file.
- **Only what it needs.** Your YouTube numbers are read-only, and his code never uploads, edits or deletes a video:
  the comment permission is used only to reply and to hide abuse.
- **The AI never publishes.** Posting is done by code, at the time you set or on your tap. The chat's terminal works
  only on your tap, behind a guard that blocks keys, root and code changes.
- **Free to run.** Free AI models in a key pool (the main key first, the next only when it runs out), the free YouTube
  API quota, and a free cloud server are enough.

## Try the core on a laptop

The core runs and is tested without Hermes, without internet and without keys. It needs Python 3.11 or newer and one
library, PyYAML.

```
pip install pyyaml
mkdir -p private && cp settings/vidur.example.yaml private/vidur.yaml   # then fill it in: your name, your channels
python -m vidur check        read your settings and say what's wrong
python -m vidur collect      read every source into the database (needs a YOUTUBE_API_KEY)
python -m vidur ideas        this week's ideas with ratings
python -m vidur pack M11     write the brief for one idea
python -m unittest           all tests: no internet, no keys
```

## Run him for real

**The full step-by-step guide is [docs/run-your-own.md](docs/run-your-own.md):** choosing a server (Oracle's free one,
and what to do when it says "Out of capacity"), Hermes, Vidur, and every feature's apps and keys. In short:

1. **A server** that stays on (a free cloud server works), with [Hermes Agent](https://github.com/NousResearch/hermes-agent)
   installed and talking to your own Telegram bot.
2. **Keys** in `~/.hermes/.env` on the server: your Telegram bot token, at least one free AI key (Gemini or Groq), a
   YouTube Data API key. Optional: a second Telegram bot for alerts (`TELEGRAM_BOT_TOKEN_FOR_ALERT`), a Google sign-in
   app (YouTube analytics and comment replies), a Meta app (Instagram), a LinkedIn app, a Tavily key (web search), a
   TMDB key (film pictures), a Gmail app password (e-mails). `python3 scripts/send-keys.py NAME …` copies keys from
   your laptop's key file to the server without showing them.
3. **Settings:** your filled-in `vidur.yaml` goes to `~/.hermes/vidur/vidur.yaml` on the server.
4. **Your persona:** copy `docs/persona.md` to `private/persona.md` and make section 9 yours (the example is a
   made-up creator).
5. **Deploy:** `VIDUR_HOST=<your ssh host> scripts/deploy.sh --restart` copies the plugin, the timed-job scripts and the
   persona, and checks them on the server.
6. **Sign-ins:** `scripts/connect-youtube.sh`, `scripts/connect-instagram.sh <channel>` and
   `scripts/connect-linkedin.sh` run each sign-in so the passes stay on the server. Instagram posts also need a public
   GitHub repo for the pictures: [docs/building.md](docs/building.md), section 3.6.

## The guides

| Guide | What's inside |
|---|---|
| [CHANGELOG.md](CHANGELOG.md) | What changed in each version |
| [docs/capabilities.md](docs/capabilities.md) | Every feature and every command |
| [docs/architecture.md](docs/architecture.md) | How Vidur works, the path of a message and of a post, and his guards |
| [docs/ideas.md](docs/ideas.md) | The watch list, how a rating is made, the script pack, the weekly plan |
| [docs/persona.md](docs/persona.md) | Who Vidur is, how he talks, and the persona file |
| [docs/building.md](docs/building.md) | How the code is laid out, every version's design, the database and the tests |
| [docs/roadmap.md](docs/roadmap.md) | How he was built, step by step, and what comes next |

**Your own website (needed once, for Google and Meta):** both want a home page and a privacy policy before an app
leaves testing. The `docs/` folder has them (`index.md`, `privacy.md`, `terms.md`): turn on GitHub Pages for your copy
(Settings → Pages → branch **main**, folder **/docs**).

## Licence

MIT: use it, change it, share it. See [LICENSE](LICENSE).
