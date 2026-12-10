# Vidur documentation

**Vidur is your personal AI advisor on Telegram:** a content analyst, a publisher for LinkedIn, and a business advisor and analyst.
He's named after Vidura, the counsellor in the Mahabharata who told the king the truth even when the king didn't want to hear it.

He's built as a **plugin for Hermes Agent**, a free, open-source assistant that provides chat, memory, timed jobs,
voice notes and a configuration page. Vidur adds the persona, the know-how and the tools.

*Version 1.12.0 (7 Dec 2026): all four jobs are built and tested, and run every day on the first owner's own server. 1.12.0
adds memes the owner leaves wholly to Vidur: a trend radar of what India is talking about (Google Trends, YouTube's
India charts, the news, watched Instagram pages), a shelf of evergreen reaction templates, a calendar of festivals and
fan days, and two memes a day per account written, ranked and posted by themselves. 1.11.0
adds carousels when a story has three or more checked facts, a 9:16 Reel made from the day's first carousel for the
owner to post with a song, and a Sunday check of what people sent and saved per 1,000 reached for each hook. 1.10.0
gives the Instagram posts new 4:5 cards in the owner's own order of looks, colours taken from each photo that always
read, faces found first so no head is cut or covered, a check that never uses the same picture twice (even at another
size or cut), the source on the card and under the caption, an AI that picks the better of two drawings, and hooks from
research on what grows a news page. 1.9.2 puts a
critic in front of every Instagram post (it looks, finds what is weak and draws the post again), uses the whole square, chooses
from many pictures of the story's own subject, and keeps the owner's feedback as rules for every post after. 1.9.1 lets
him change an Instagram post from the chat, keeps text inside the card with a photo behind it, and never repeats a
picture. 1.9.0 puts
a hook on every Instagram picture (a question, a this-or-that, a surprising fact) and keeps the words off faces. 1.8.5 writes
replies from a video's captions without Gemini and never makes a reply wait. 1.8.4 uses
several web search keys in turn with no daily search limit for posts, picks wide pictures (or two tall ones side by
side) and never leaves a LinkedIn picture plain unless he asks. 1.8.3 lets
him change a LinkedIn draft by asking in the chat (new words, a new picture, the card again with Post and Skip). 1.8.0
added replies to the comments on his YouTube channels, in each viewer's language, written from what the video says.
1.7.0 added
YouTube's 2027 bar to the monetise tracker, Studio's own numbers (/studio), a check on every video after 72 hours, a daily
health card, FDE job boards and Hacker News' hiring thread, follow-ups on applications, LinkedIn's numbers file and
upload nudges ([capabilities.md](capabilities.md)).*
*The content analyst (ideas with ratings, script packs, alerts, the daily report and the weekly plan), the publisher*
*(LinkedIn and a Telegram channel, only on your `/post`), the business advisor (the scoreboard, goals, the weekly*
*review, the Instagram auto-DM) and the scout (clips, news and jobs). [roadmap.md](roadmap.md) has the steps and*
*their dates.*

New here? Read the "In simple words" part of [architecture.md](architecture.md) first.

| Guide | What's inside | For |
|---|---|---|
| [architecture.md](architecture.md) | **How Vidur works:** what he is (a plugin inside Hermes), what Hermes already does and what Vidur adds, the path of a message, of a timed job and of a post, the configuration page, his parts, safety | everyone |
| [capabilities.md](capabilities.md) | **What Vidur can do:** his four jobs (content analyst, publisher, business advisor, scout), what to say to him, format advice for Shorts and long videos, the commands, and what he won't do | everyone |
| [ideas.md](ideas.md) | **How ideas are found and rated:** the watch list, the four parts of a rating, the rating check and its pass mark, the script pack, the title check, the weekly plan, posting times, the audit, comments, the hit rate | everyone |
| [persona.md](persona.md) | **Who Vidur is and how he talks:** the character, the ten rules, the list of machine-made habits he avoids, examples, the three voices, and the persona file itself | everyone |
| [building.md](building.md) | **How the code is written:** the plugin, the folder, tools, the `/post` command, skills, the Vidur tab, the database, tests, laptop → server, open-sourcing | developers, curious users |
| [roadmap.md](roadmap.md) | **What gets built, in order,** with a rough number of chats per step, and ideas for later | everyone |
| [privacy.md](privacy.md) · [terms.md](terms.md) | The privacy policy and terms of use for the Google app you make for your own Vidur | everyone |

The owner's own setup notes (the server, the keys, the first sign-ins) and the planning history are kept outside this repo.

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
