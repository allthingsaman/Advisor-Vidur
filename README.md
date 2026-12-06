<p align="center">
  <img src="docs/images/vidur.png" width="150" alt="Vidur's picture: an old counsellor in a white turban and an orange robe">
</p>

<h1 align="center">Vidur</h1>

**A personal AI advisor for a YouTube creator. He lives in your Telegram and runs on your own server.**

Vidur is a plugin for [Hermes Agent](https://github.com/NousResearch/hermes-agent), a free, open-source assistant,
plus his own plain-Python core. He is named after Vidura, the counsellor in the Mahabharata who told the king the truth
even when the king didn't want to hear it. Vidur does the same: blunt advice from real numbers, never flattery.

*Version 1.9.0, 6 December 2026. Built for Hindi and Hinglish creators; every text he sends on his own is in English,
and he replies in the language you write in.*

## His four jobs

| Job | What you get |
|---|---|
| **Content analyst** | Video ideas for each of your channels, rated from numbers you can see (demand, timing, gap, fit). A script pack for the idea you take: the numbers, the headlines with links, your voice card, the task. Hot-topic alerts, a title check, a 9 AM daily report and a weekly plan file (HTML for the phone, Markdown for another AI agent) |
| **Publisher** | LinkedIn posts in your voice, written from your real work (git commits, releases, your best videos), with a picture card; a draft card every evening, one tap to post; on a day with no new work he asks you for the day's idea. **Nothing goes to LinkedIn without your `/post` command or your own Post button.** Instagram posts from checked news of the day, a few a day per account, each shown to you on Telegram an hour before with a Skip button, and the same posts on your Telegram channel if you want. Every post he writes is signed, and every card carries his round picture |
| **Business advisor** | The scoreboard (the last 7 days per channel, Instagram and GitHub), weekly goals, the road to YouTube's earning bar, and a weekly review that names the one thing to change. Replies to the comments on your YouTube channels, in each viewer's language. The Instagram auto-DM: send a reel's link and everyone who comments for the guide gets your DM, abuse and spam are hidden, and questions get a short public reply. E-mails from your own Gmail: ask in the chat, check the card, one tap on Send |
| **Scout** | Every morning: the most-viewed new videos in categories you pick (for clips), the news on topics you follow, and new jobs that fit your roles and skills. Where a job ad gives an e-mail address, he applies for you from your Gmail with your resume; every other job comes ready to apply, with a note written for it, and he keeps the list of what you applied to |

He also learns: when you correct his work ("this sounded like AI"), he saves it as a rule, with your yes.

## New in 1.8: he replies to your YouTube comments

- **Every comment gets a reply**, on Shorts and long videos, on the channels you choose, by itself: in the commenter's
  language (Hindi, Hinglish or English), starting with their @handle, and in your way of talking, learnt from your own
  transcripts. Each reply goes 10 to 60 minutes after the comment, at most 15 an hour and 150 a day, and at most 2 of
  his in one thread (a viewer who answers back gets one more).
- **He knows the video.** A reply is written from what the video says: the transcript ClipKaro made when it clipped the
  video (sent to the server by itself, every hour), else the video's captions, and only when there are no words to
  read, Gemini watches the public video. A comment on a Short is answered from the matching part of the full video (found from the
  full video's link in the Short's description, or the clip's title). What he learns about a video is kept for good,
  so a comment months later is answered from it; what Gemini saw on screen is kept even after a transcript arrives.
- **Safe by code:** abusive comments get no reply and are held for review (hidden); comments with someone else's link
  or self-promotion get no reply; the AI never sees the commenter's name; each reply is checked before it goes: the
  comment's language, 200 characters at most, no links, prices, dates or promises, never the same reply twice. Every
  reply is read back after posting: if YouTube hid it, that channel stops for the day and you are told.
- **On first start** he answers only the comments from the last 3 days. `/ytreplies` shows the last day and the last
  replies; `/ytreplies off gaming` stops one channel. You hear about replies only when something goes wrong (a reply
  YouTube hid or refused, a sign-in that can't post); a normal day sends nothing.
- **Needs one more permission from Google** (to post replies) and one more sign-in per channel; the privacy page says
  what it is used for.

## New in 1.7: ready for YouTube's 2027 bar, checks that catch problems early

- **The monetise tracker knows the 2027 rules.** YouTube's bar for new channels doubles on 1 February 2027 (8,000 watch
  hours or 20 million Shorts views). `/monetise` shows three roads: the old bar while you can still apply (until
  31 January), the new bar, and the first level (500 subscribers). It also shows the "active channel" rule, the terms to
  accept, and, for a Shorts channel, the Shorts creator pool (10 million Shorts views in 90 days).
- **Your numbers match Studio's.** Once a week, send `/studio gaming 12 lakh shorts` with what Studio's Earn page
  shows: Vidur keeps Studio's exact count next to his own, with a safety margin. A click rate in percent is read
  right, and a normal that mixes views from before and after YouTube's 24 August 2026 view rule is marked.
- **Every new video gets a check after 72 hours:** how many people engaged, the click rate, how many stayed past
  30 seconds, and where the views came from, against your own usual. One line says what went wrong (the title and
  thumbnail, the opening, or YouTube hasn't found it an audience yet) and one fix.
- **A health card at 6:30 AM, only when something is wrong:** a timed job that failed or didn't run, an AI key pool
  that ran dry, YouTube or Instagram near their limits, a sign-in about to run out, a full disk, a scout that found
  nothing for three days, a newer Hermes. The Sunday review gets the full picture.
- **Jobs:** Forward Deployed Engineer roles from a starter list of company boards that hire for them, with the many
  names the role goes by; Hacker News' monthly "Who is hiring?" thread; pay where the board shows it; and jobs that ask
  for more years than you have are marked "stretch" instead of hidden.
- **Follow-ups on your applications:** a card at 7 to 10 days and at 14 to 21 days, with the follow-up e-mail ready
  (one tap on ✉ Send) or the text to send yourself, and 💬 Got a reply. A posting that disappears is marked "likely
  closed"; after 4 weeks with no reply, "closed". `/applied` shows your reply rate per source.
- **LinkedIn's own numbers file:** export your analytics on LinkedIn (an .xlsx file) and send it in the chat, or
  `/linkedin_numbers`: every post's numbers at once, instead of typing `/result` for each.
- **After each upload:** a long video's channel post asks fans to Hype it in its first week (for channels with 500 or
  more subscribers), and your own chat gets a Test & Compare reminder, a second one 14 days later to read the winner,
  and an auto-dubbing reminder for anime and gaming videos.
- **Sturdier:** Instagram calls are counted per hour so the auto-DM slows down before Meta's limit, and searches are
  counted against YouTube's own search allowance.

## New in 1.6: e-mails from your Gmail

- **Ask in the chat:** "mail hr@company.com: thank them for the interview". Vidur writes the e-mail in your voice and
  shows it on a card: To, Subject, what is attached, and the whole text.
- **One tap on ✉ Send** sends it from your own Gmail, so it is in your Sent folder and replies come to you. ✖ Skip
  drops it; "make it shorter" gives a new card that replaces the old one. "With my resume" attaches it.
- **Only addresses you typed.** Vidur writes only to addresses in your own message, and the AI has no way to send:
  only your tap does. Anything only you know comes as a [gap] to fill first. At most 20 a day.
- **The jobs list is easier to read:** a blank line between jobs, and the job titles in bold.

## New in 1.5: jobs he applies to

- **Applications by e-mail.** When a job ad asks for applications by e-mail, Vidur sends one from your own Gmail: a
  short note written for that job from your career card, with your resume attached. It is in your Sent folder, and
  replies come to you. At most a few a day, one company once in 60 days, never the same job twice, and only for jobs
  the AI rates a good fit. Off until you turn it on and add a Gmail app password.
- **Every other job, ready to apply.** The link, why it fits, a note to paste and two points from your resume to bring
  up, with ✅ Applied and ✖ Skip buttons. Job sites like Indeed and Naukri give no way for a program to apply, so the
  last click there is yours.
- **Your first-choice roles first.** `scout.jobs.priority` puts the roles you want most at the top.
- **The tracker.** `/applied` lists what you applied to in the last two weeks, and the Sunday review counts it.

## New in 1.4: cleaner mornings

- **Your own uploads on your channel.** Name your channels in `publish.channel_from`, and each new video or Short of
  theirs goes to your Telegram channel by itself within about an hour: its title and link. The morning brief no
  longer makes a channel post of other channels' top videos.
- **Clip Scout skips what children watch.** Videos YouTube marks as made for kids, cartoons and animated stories are
  left out. The sections are now Podcasts, Comedy (funny videos, roasts, stand-up) and the Open Feed.
- **An easier daily report.** Each channel comes in short blocks: yesterday, the goal (now → at this pace, on pace or
  not), today's work, then Google's late numbers.
- **A shorter brief.** The auto-DM line keeps its counts and any problem; the AI's replies are only in `/autodm NAME`.

## New in 1.3: your Telegram channel runs by itself

- **The same posts on your Telegram channel.** Set `channel: true` on an Instagram account, and each of its posts also
  goes to your Telegram channel right after Instagram: the same picture, the same caption. When it goes, the preview
  card gets a second link, **✈ Channel · open**. If the channel refuses it, he tells you once; the Instagram post
  stays as it is.
- **Only LinkedIn waits for your tap.** LinkedIn's rules forbid automated posting, so a LinkedIn draft still goes out
  only when you tap Post.
- **A day with no new work: he asks you.** At the LinkedIn time, if your projects had no new work, he asks what
  today's post should be about. Answer with `/linkedin <your idea>`, or just tell him in the chat, and he writes the
  post with a picture for your OK. A post about a film, a game or a product gets that thing's picture. (Set
  `linkedin.when_no_work: news` to get a post on the day's tech news instead, as before.)

## New in 1.2: real pictures, square posts

- **A real picture behind every Instagram post.** For a film, a series or a person, the picture comes from The Movie
  Database (with a free TMDB key); for a game, from its store page; otherwise from the story's own news page or the
  web search. Other people's social media posts and small, blurry pictures are never used.
- **Never posted as found.** The picture is cropped to a 1080 x 1080 square and Vidur draws his own layers over it: the
  account's name, the headline, one line, the source and his round mark in the bottom-right corner.
- **Six looks, taking turns:** the photo full and the text over it, the photo on top and the text below, the photo
  framed on a blurred copy of itself, two tall pictures side by side, one big number from the story, or text only. A
  wide picture is picked first; a tall one fills the square (or two go side by side), so the sides are never empty,
  and a small picture is never stretched. With no good picture, the post still goes out as a text card.
- **Credits in every caption.** The caption names the news sources and where the picture came from, and ends with
  the story's own popular hashtags (five at most, Instagram's limit).
- **LinkedIn cards with pictures too.** A post about one of your projects gets the biggest picture of that project's
  README on GitHub (a screenshot, say); a post on the day's tech news gets the article's own picture. The credit is on
  the card. With nothing else, a calm background photo from the post's world (a laptop with code, say) sits behind
  the words (1.8.4): the plain card comes only when you ask for it.
- **Change a LinkedIn draft just by asking (1.8.3).** Tell him in the chat what to change ("change the image", "mention
  everything it does", "make a timeline picture"): he rewrites the post with his checks, makes the new picture (a real
  one, or a list card with YouTube, Instagram, Telegram, Gmail and LinkedIn icons over a photo) and sends the same
  draft's card again with Post and Skip. Ask only about the picture and the words stay as they are; say "make it
  plain" for no photo. Never code to save, never a post to copy.
- **He learns which look works.** The Sunday review names the look that reached the most people.

## New in 1.1: Vidur's own posts

- **One tap.** The 📤 Post button under a draft posts it at once. No second "are you sure" tap.
- **Instagram posts from the day's news**, at the times you set for each account (three a day works well). Each one
  is about one story of the last 24 hours that a second source also reports; with no second source, the story is
  dropped. Rumours, leaks, spoilers, politics, religion and crime stay out, and no story goes out twice. An hour
  before each one you get the whole post on Telegram with **Post now** and **Skip**; with no tap, it goes out at
  its time.
- **A LinkedIn card every evening** (never before 7 PM), written from the day's real work in your own projects, or
  from the day's tech news when there was no work. It posts only when you tap Post.
- **Gaps are yours.** Where the material doesn't say something (like what was hard), the draft leaves a gap in square
  brackets. Answer it with `/fill 7 <your words>`, or in the chat, and he rewrites the post with your words. Tap Post
  without answering and the gap is left out. A gap never goes out.
- **Signed and marked.** Every post he writes ends with his signature, and every card carries his round picture.
- **He learns from reach.** Each post's reach is saved, and the Sunday review shows which kinds of post and which
  times did best, so he leans toward them.

## See him

The posts are drawn by Vidur's own code, with no design tool and no paid service. Three of the five looks, from real
news (the first two are the same story in two looks; the account name is made up):

<p>
  <img src="docs/images/post-split.jpg" width="32%" alt="An example Instagram post in the split look: the film's picture on the top half, the account name over it, the headline, one line and the source on the account's colour below, and Vidur's round picture in the corner">
  <img src="docs/images/post-framed.jpg" width="32%" alt="An example Instagram post in the framed look: the film's picture whole, with rounded corners, on a blurred copy of itself, the headline, one line and the source below, and Vidur's round picture in the corner">
  <img src="docs/images/card-instagram.jpg" width="32%" alt="An example Instagram post in the number look: the account name, one big number from the story, a bold headline, one line, the source and date, and Vidur's round picture in the corner">
</p>

And the clean LinkedIn card, for a post with no fitting picture:

<p><img src="docs/images/card-linkedin.png" width="40%" alt="An example LinkedIn card: a bold headline, one line, your name, and Vidur's round picture in the corner"></p>

The Vidur tab on Hermes' own configuration page: a setup checklist with live tests, your connections, your settings,
the post queue and the persona. It can't post anything; posting stays on Telegram.

![The Vidur tab in Hermes: nine setup checks all ready, and Vidur's ten timed jobs with their times and last results](docs/images/tab-setup.png)

## How it works

```
You (Telegram) ──► Hermes, on your server ──► the Vidur plugin: persona, tools, commands, guards
                                                   │
                         Vidur's core (plain Python) + one SQLite database on the server
                                                   │
                  YouTube · news · trends · release calendars · free AI models · LinkedIn · Instagram
```

- **Your machine, your data.** There is no Vidur server, and the makers receive nothing. Keys live in your own key file.
- **Read-only where it can be.** The YouTube connection can't upload, edit or delete.
- **No terminal for the AI.** A guard blocks the terminal, files, code, the browser and sending messages; Vidur's own
  tools are all the AI gets. Publishing is done by code, on your command.
- **Free to run.** Free AI models (Groq, Gemini and others, in a key pool that rests a key when it reaches its daily
  cap), the free YouTube API quota, and a free cloud server are enough.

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
python -m vidur week         the plan for the next 7 days, as HTML and Markdown
python -m unittest           all tests: no internet, no keys
```

## Run him for real

1. **A server** that stays on (a free cloud server works), with [Hermes Agent](https://github.com/NousResearch/hermes-agent)
   installed and talking to your own Telegram bot.
2. **Keys** in `~/.hermes/.env` on the server: your Telegram bot token, at least one free AI key (Groq or Gemini), a
   YouTube Data API key. Optional: a Google sign-in app (read-only YouTube Analytics), a LinkedIn app (posting), a Meta
   app (Instagram), a Tavily key (web search for the auto-DM's answers and the Instagram posts), a TMDB key (film and
   series pictures for the Instagram posts), Adzuna (India's job sites).
   `python3 scripts/send-keys.py NAME …` copies keys from your laptop's key file to the server without showing them.
3. **Settings:** your filled-in `vidur.yaml` goes to `~/.hermes/vidur/vidur.yaml` on the server.
4. **Your persona:** copy `docs/persona.md` to `private/persona.md` and make section 9 yours (the example is a
   made-up creator).
5. **Deploy:** `VIDUR_HOST=<your ssh host> scripts/deploy.sh --restart` copies the plugin, the timed-job scripts and the
   persona, and checks them on the server.
6. **Sign-ins:** `scripts/connect-linkedin.sh` and `scripts/connect-instagram.sh <channel>` run the sign-in on the
   server, so the passes stay there. The Vidur tab in Hermes' configuration page has a Setup checklist with live tests.
7. **Instagram posts (optional):** Instagram takes a picture only from a public address. Make an empty public GitHub
   repo for the pictures, run `scripts/media-key.sh` on the server, and add the key it prints under the repo's
   **Settings → Deploy keys** with **Allow write access** ticked. Then set `instagram.media` and your accounts under
   `instagram.posts` in `vidur.yaml`. The key can write to that one repo only, and the repo keeps just the last 7 days
   of pictures. Your Instagram sign-in needs `instagram_content_publish`. The details are in
   [docs/building.md](docs/building.md), section 3.6.

## The guides

| Guide | What's inside |
|---|---|
| [docs/architecture.md](docs/architecture.md) | How Vidur works, the path of a message and of a post, and why nothing is published without your command |
| [docs/capabilities.md](docs/capabilities.md) | What each of the four jobs gives you, and every command |
| [docs/ideas.md](docs/ideas.md) | The watch list, how a rating is made, the rating check, the script pack, the weekly plan, posting times, the audit |
| [docs/persona.md](docs/persona.md) | Who Vidur is, how he talks, the habits he avoids, and the persona file |
| [docs/building.md](docs/building.md) | How the code is laid out, the tools, the commands, the tab, the database and the tests |
| [docs/roadmap.md](docs/roadmap.md) | How version 1 was built, step by step, and ideas for later |

## Your own website (needed once, for Google)

Google lets your Google app leave "Testing" only when it has a home page and a privacy policy link.
The `docs/` folder has the pages (`index.md`, `privacy.md`, `terms.md`). Put them online for free with GitHub Pages:

1. Put your copy of this repo on GitHub under your account, as a public repo.
2. Go to the repo's **Settings** → **Pages** → **Source: Deploy from a branch**. Pick branch **main**
   and folder **/docs**, then press **Save**.
3. A minute later your site is at `https://<github-user>.github.io/<repo>/`. The privacy policy is at
   `…/<repo>/privacy.html` and the terms are at `…/<repo>/terms.html`.

In the Google app, **Authorized domains** then takes `<github-user>.github.io`.

## Licence

MIT: use it, change it, share it. See [LICENSE](LICENSE).
