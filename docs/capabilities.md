# What Vidur can do

Vidur's four jobs, what to say to him, what comes free with Hermes, and what he won't do.
How it works inside is in [architecture.md](architecture.md). His character is in [persona.md](persona.md).

*2 Dec 2026, up to date with Vidur 1.20.0 (16 Dec 2026). Everything on this page is built and running; what changed in
each version is in [CHANGELOG.md](../CHANGELOG.md).*

## In simple words

Vidur lives on your Telegram. He has four jobs:

| Job | In one line | Built |
|---|---|---|
| **1. Content analyst** | Finds what's working in your niches, tells you what to make (**Shorts first**), and writes the full video pack in your Hinglish | 2–3 Dec 2026 |
| **2. Business advisor and analyst** | Keeps the scoreboard, tracks your goals, reviews the week, and gives a blunt recommendation when you ask | 3 Dec 2026 |
| **3. Publisher** | Runs your Instagram pages (news posts, carousels, memes, Reels with a song), replies to every comment on YouTube and Instagram, runs auto-DMs, and drafts LinkedIn posts that go out only on your tap | 4 to 16 Dec 2026 |
| **4. Scout** | Clip Scout, tech news, new jobs, and anything else you ask him to watch | 4 Dec 2026 |

Behind all four: **he learns** from your marks and results, and **everything about you is a setting**.

---

## What you can say (examples)

| You say | Vidur does |
|---|---|
| *"Aaj ke ideas do"* | The top ideas per channel, with format and deadline |
| *"G1 ka pack bhejo"* | The full video pack for idea G1 |
| *"Is topic pe Short banau ya long?"* | Format advice with the reason |
| `/titlecheck <title> \| <thumbnail>` | Checks the title and thumbnail text against plain rules and what works in the niche (built 3 Dec 2026). Better pairs come from Claude Code in the pack |
| `/week` | The plan for the next 7 days as a file: what to make each day and when to post it (it also comes every Saturday at 7 PM; built 3 Dec 2026) |
| `/audit gaming` | The channel's last 28 days, ending in one fix |
| `/comments` | What viewers asked for, corrected and asked in your comments |
| `/ytreplies`, `/ytreplies off gaming` | Vidur's replies to your YouTube comments: each channel's state, the last day, the last replies; stop or start one channel (1.8.0) |
| `/hitrate` | Did the ideas you took become videos, and did they hit |
| `/daily` | Yesterday on each channel, whether you are on pace to monetise by 1 Feb and what it needs a day, and today's work (it also comes every day at 9 AM; built 3 Dec 2026). Since 1.4.0 each channel comes in short blocks with bullets: Yesterday, Goal by 1 Feb (now → at this pace, ✅ or ❌), Today, then Google's late numbers |
| *"LinkedIn ke liye kuch likho"* | A draft from this week's real material |
| *A voice note with a thought* | A LinkedIn draft built from your own words |
| `/post 7` or `/post 7 5pm` | Publishes draft 7 now, or at 5 pm |
| *"Is hafte ka hisaab do"*, `/score` | The scoreboard: the last 7 days per channel, Instagram, GitHub; and your goals (built 3 Dec 2026) |
| `/monetise` | Both YouTube bars per channel, the date you get there at this pace, what 1 Feb needs a day (built 3 Dec 2026) |
| `/goals`, `/target gaming: 5 shorts a week` | This week's goals (Sunday to Saturday) and how far along; set or drop one (built 3 Dec 2026) |
| `/weekreview` | The business review of the week that ended (it also comes every Sunday at 10 AM; built 3 Dec 2026) |
| *"ClipKaro pe time lagau ya channel pe?"* | One recommendation, the reason, the numbers, and the risk |
| *"Aaj ke clips dikhao"*, `/clips` | Today's Clip Scout list (`/clips new` for a new one; built 4 Dec 2026) |
| `/news`, `/jobs` | Tech news that matters to you; new jobs that match your roles and skills (built 4 Dec 2026), applied to by e-mail where the ad allows, the rest ready to apply (1.5.0) |
| `/applied` | The jobs you applied to in the last 14 days: by Vidur's e-mail or by you (1.5.0) |
| *"mail hr@company.com: thank them for the interview"* | An e-mail in your voice, shown on a card (To, Subject, the whole text); one tap on ✉ Send sends it from your Gmail; "make it shorter" gives a new card; "with my resume" attaches it (1.6.0) |
| `/studio gaming 12 lakh shorts 812 hours` | What Studio's Earn page shows, once a week: `/monetise` then shows Studio's exact numbers next to Vidur's, with a safety margin (1.7.0) |
| *(send LinkedIn's analytics .xlsx in the chat)*, `/linkedin_numbers` | Every LinkedIn post's numbers from LinkedIn's own file, saved on Vidur's drafts (1.7.0) |
| `/applied reply 12` | Job 12 replied: no more follow-ups for it, and it counts for your reply rate (1.7.0) |
| `/repos`, `/repos check <link>` | New GitHub repos that would really improve one of your projects (1.23.0); any repo or model checked in 1 to 4 minutes |
| *"Roz 9 baje GTA 6 ki khabar bhejo"*, `/watches add GTA 6 9am` | Makes a new watch; one asked for in the chat starts after your okay |
| `/watches` | Every watch, its time, on or off; `/watches off clips`, `/watches time news 9:30am`, `/watches drop W1` |
| *"Sleep time 11 se 7 kar do"* | Changes the setting and repeats it back |
| *"Ye AI jaisa laga"*, `/rule linkedin: 'journey' mat likho` | Saves what was wrong as a rule (in the chat it asks for your yes first; built 4 Dec 2026) |
| `/clip 3` | Clip Scout's video 3 as a ready line for ClipKaro, remembered as your pick (built 4 Dec 2026) |
| `/learned` | What Vidur has learned about you: your rules, the ideas you take, the clips you pick, your LinkedIn results |
| `/autodm <reel link>`, `/autodm`, `/autodm oracle`, `/autodm off <reel link>`, `/autodm oracle off` | The Intelligent auto-DM: start one from a reel's link (or say "auto DM this reel <link>"); the list with Stop buttons; how one is going. Askers get your DM and reply, praise a thank-you, questions a short AI reply, abuse and others' links are hidden (built 4 Dec 2026, intelligent in 0.17.0) |
| *"Gaming Things pe ek meme banao <topic>"*, *"ALL THINGS pe <topic> ki post 9pm pe"* | Makes it now; its card waits for your tap, or goes out at the time you named (1.15.0) |
| *"4 posts a day on Gaming Things"*, then *"undo"* | Changes the setting and repeats it back; undo puts it back (1.15.0) |
| *"Use a different picture"*, *"make the hook catchier"* (as a reply to a card) | Redraws that post; the same card comes back with Post now and Skip (1.9.1) |
| *(a meme you like, sent as a photo)* + *"my pick"* | Keeps it, studies it at night, and the 8 AM report says what he kept (1.18.0) |
| `/igreplies` | Vidur's replies to your Instagram comments: the day, the posts he knows, the last replies, any waiting for your OK, and Meta's own usage meter (1.19.0) |
| `/important`, `/important test` | Whether the alerts bot works; a test message to it (1.20.0) |

---

## Job 1: Content analyst

**For:** each of your YouTube channels (for example a movie, a gaming and an anime channel), and Reels from the same ideas.

### Your plan (1 Dec 2026): Shorts first
**The goal right now is audience:** bring the channels back to life and build viewers for the new ones.

**An example first goal: get two of your channels monetised.**
- Today's bar: **1,000 subscribers** and **4,000 watch hours** in 12 months (or 10 million Shorts views in 90 days).
- **From 1 Feb 2027 YouTube doubles it for new channels:** 8,000 hours, or 20 million Shorts views. Vidur tracks both lines.
- **Views in the Shorts feed don't count as watch hours.** Long videos and streams do. So Shorts bring the subscribers, and
  long videos and streams bring the hours.

| | Each week, per channel |
|---|---|
| **Short ideas** | **7** (one a day; your target, 2 Dec 2026) |
| **Long-video ideas** | **2–4** |
| **Your 3:1 rule** | Of every 4 ideas, **3 core** (what should bring the most views) and **1 explore** (an experiment to widen the channel, so it isn't stuck on one topic) |

- **A gaming channel:** your streams give you videos and clips already. Vidur's job there is **variety**: ideas beyond whichever game is working right now, so it stays a gaming channel, not a one-game channel.
- **Core and explore come from the data, per channel:** core = what does best on that channel and the channels it watches; explore = the rest of its niche. Vidur already reads all three channels and the channels each one watches.
- **Shorts come two ways:** ideas made as Shorts from the start, and clips cut from your long videos and streams with your clipping tool.
  Vidur marks which long ideas will clip well.

### What you get
- **The morning brief (7 AM):** top ideas per channel, today's deadlines, and what's releasing soon.
- **Hot alerts (built 3 Dec 2026):** a video in your niche taking off with a Hindi gap, or big news no channel has covered yet,
  with a 2-day deadline. In the 7 AM brief, and at 2 PM and 8 PM only when something is hot ([ideas.md](ideas.md), section 7).
- **Ideas on Telegram (built 3 Dec 2026):** `/ideas`, `/idea G12`, and "G12 liya" to take one: Vidur saves your mark and makes its pack.
- **Viral finder:** videos that beat their own channel's normal by a wide margin, and what they have in common.
- **Idea cards:** the idea, why now, the data, the **Hindi gap**, core or explore (your 3:1 rule), the deadline,
  **the format**, and how sure Vidur is.
- **The video pack** (on request, about a minute):
  - **5 hooks, the best 2 word for word,** with scores;
  - titles and thumbnail text, checked for phone and desktop length;
  - the plan with timing;
  - **the full script word for word** at your speed (230 words a minute, measured from 24 of your videos), in your voice;
  - a **Short script**;
  - a description draft;
  - every number with its source.
- **The weekly plan (built 3 Dec 2026), every Saturday at 7 PM, as a file:** what worked this week, the best times to post
  (from what worked in your niche and on your channel), and for the coming week, day by day, which video to make and
  when to post each video and Short, sized to your hours (2 a day per channel; a guide, never a reason to drop a good idea).
  An HTML to read on the phone and a .md to give another AI agent ([ideas.md](ideas.md), sections 11 and 12).
- **A check on every new video after 72 hours (1.7.0, 12:20 PM):** how many people engaged, the click rate on
  YouTube's own thumbnails, how many stayed past 30 seconds (to the end for a Short), the biggest drop, and where the
  views came from, each against your own usual. One line names the problem (the title and thumbnail, the opening, or
  YouTube hasn't found it an audience yet), and one fix from the free AI. A video under 100 engaged views waits until
  day 7; up to 3 videos a day.
- **A channel audit** with one fix per channel, **comments** turned into ideas ("viewers ne maanga"), and **Vidur's hit rate**
  (sections 13 to 15). Since 1.8.0 he also replies to your comments by himself (Job 3, "Replies to your YouTube comments").

### Format advice: what the numbers say about a Shorts-first plan
**For your goal, Shorts first is the right call:** Shorts are how new viewers find a channel. Three things from the 2026 data to keep in mind:

| What the data says | What Vidur does with it |
|---|---|
| **Shorts bring discovery; long videos bring nearly all the money.** Shorts pay a small fraction per view | Fine for now, since audience is the goal. Vidur tells you when a channel is ready to lean on long videos |
| Channels posting Shorts had much stronger long videos than channels with none, but **at 35+ Shorts a month the gain was gone** | Your 7 a week is about 30 a month: just under that line. Vidur keeps it there |
| A vendor study found **gaming channels grow better on long videos** than on Shorts | For a gaming channel, the stream videos stay the base and Shorts are the hook |
| **A Short over 1 minute with any copyright claim is blocked worldwide** | Shorts with movie or anime footage stay **under 60 seconds** |
| Instagram and Facebook now **cut the reach of accounts that mostly re-upload** others' videos; clips with added analysis count as original | Reels get your voice or your take on top, never a bare clip |

For every idea Vidur says **Short, long or both, and why**. Once a month he checks the mix against your real results and tells you bluntly if it isn't working.
*These numbers come from large studies of mostly English channels. No Hindi-only study exists, so your own results outrank them.*

### How mistakes are kept out
- **Ratings are made by code, not by an AI,** and tested on last month against a pass mark fixed beforehand.
  Every idea list says whether the ratings passed ([ideas.md](ideas.md), section 4).
- **Scripts (your decision, 2 Dec 2026):** until Vidur has a strong model, he writes a **script pack** (the idea, the numbers,
  the headlines with their links, your voice card, the task), and **Claude Code on your laptop checks the facts and writes the script**.
- Later, on the server: a second model checks every pack; code forces a rewrite when a number has no source, the timing is off,
  or a line sounds machine-made.

---

## Job 2: Business advisor and analyst

**The analyst (numbers):**
- **The scoreboard:** for each channel, uploads, views, subscribers and the best and worst video against your normal;
  your GitHub projects (stars, releases); LinkedIn numbers you send.
- **Your private numbers (your yes, 2 Dec 2026):** read-only connections to your **3 YouTube channels** and your
  **2 Instagram accounts**. They add how many people click, how long they watch, where viewers come from, and how the
  same clip does on Reels and on Shorts. Vidur reads through them and never posts. The one thing he sends on Instagram
  is the Intelligent auto-DM on a reel whose link you sent him (Job 3).
- **The monetisation tracker (`/monetise`; the 2027 rules since 1.7.0):** three roads per channel. **A:** the old
  bar (1,000 subscribers and 4,000 watch hours or 10 million Shorts views in 90 days), only while you can still apply,
  until 31 January 2027. **B:** the bar from 1 February 2027 (8,000 hours or 20 million Shorts views). **C:** the first
  level (500 subscribers, 3 uploads in 90 days, 3,000 hours or 3 million Shorts views). For each: where you are, the
  date at this pace, and what a day needs; the nearest road is named. It also shows the active-channel rule, the new
  terms to accept by 31 January, and, for a Shorts channel, the Shorts creator pool (10 million Shorts views in 90
  days, even inside the programme). `ypp: true` on a channel in the settings marks it as already in.
- **Studio's own numbers (`/studio`, 1.7.0):** YouTube counts "qualified" watch hours and engaged Shorts views, which
  Vidur can't read exactly. Once a week send what Studio's Earn page shows (`/studio gaming 12 lakh shorts`); the
  tracker shows Studio's numbers next to Vidur's and a safety margin ("aim for X on Vidur's count"). After 7 days it
  asks again in the Sunday review.
- **The health card (1.7.0, 6:30 AM, only when something is wrong):** a timed job that failed, lost its message or is
  late; Hermes' own cron doctor and incidents; an AI service where every key had to rest; YouTube near its points or
  search cap; Instagram's busiest hour near Meta's limit; the LinkedIn pass, the YouTube sign-in or the Gmail password
  about to stop working; a full disk or low memory; a scout with nothing new 3 days running; a newer Hermes (told once);
  LinkedIn's API version before it retires. Nothing wrong, no message; the Sunday review has the full picture.
- **Goals:** you set a few (for example *"Arjun Movies: 2 long videos a week"*, *"LinkedIn: 3 posts a week"*).
  Vidur tracks them and tells you plainly where you're behind.
- **The weekly business review (Sunday):** what worked, what didn't, the one decision waiting on you, and next week's plan sized to your hours.
- **Opportunity watch:** things worth acting on in your field (a release date, a trend, a paid clipping campaign, a programme you qualify for).

**The advisor (judgment):** ask him anything: *"ye karu ya wo?"* He answers the way [persona.md](persona.md) describes:
- **one recommendation**;
- the reason and the numbers behind it;
- the risk;
- what would change his mind.

**An honest limit:** free AI models are decent at reasoning from numbers and weak at deep business judgment.
Vidur's advice is as good as the data he has. **For a decision that costs real money or months, use "Claude se check karao".**

---

## Job 3: Publisher (LinkedIn, Instagram, your Telegram channel)

**The goal:** grow your LinkedIn audience as a builder, with posts that sound like you; keep your Instagram accounts
posting every day with fresh, checked news.

**Every post Vidur writes himself ends with his signature,** `- Vidur (<your name>'s AI Advisor)` (your name from your settings;
`publish.signature` changes it or turns it off). Every card he draws carries his round picture (your bot's Telegram
photo) in the bottom-right corner.

### The day's LinkedIn post, 7 PM (built 5 Dec 2026)
- **At 7 PM a card comes** with the day's draft, its picture, **📤 Post** and **✖ Skip**. One tap posts it. Never
  earlier than 7 PM, one a day, and nothing goes out without your tap.
- **What it is written from:** your new work of the day in the work log (your own `Vishwakarma` projects only, never
  company work; a release like "Vidur 1.1.0" comes first).
- **A day with no new work (1.3.0):** at 7 PM he asks what today's post should be about. Answer with
  `/linkedin <your idea>`, or just tell him in the chat; the draft card comes with its picture (a post about a film, a
  game or a product gets that thing's picture) and waits for your tap. `linkedin.when_no_work: news` gives a
  professional take on one of the day's tech stories instead, as before 1.3.0.
- `linkedin.daily_time` sets the time (an earlier time counts as 7 PM); empty switches the card off. `/linkedin` still
  writes one whenever you ask.
- **Change it by asking (1.8.3):** reply to the card in the chat with what you want ("change the image", "use a real
  picture", "mention everything it does", or "keep this text" after he showed you a version). He rewrites the words
  with his checks, makes the new picture (a real one, or a list card with icons for a timeline) and sends the same
  draft's card again with 📤 Post and ✖ Skip. It still posts only on your tap. Ask only about the picture and the
  words stay as they are.
- **Never a blank picture (1.8.4, your word: "just don't keep it as blank"):** with no project, story or film picture,
  a background photo from the post's world (a laptop with code, a server room) sits behind the words, a list card
  too. Free photo sites first, never a stock site's watermark. Say "remove the image, make it plain" and it is plain,
  and stays plain when the words change.

### How it works (built 4 Dec 2026)
1. **You ask:** `/linkedin`, `/linkedin ClipKaro ne 160 clips nikaale` (your own words come first), or in the chat
   *"LinkedIn ke liye kuch likho"*.
2. **Vidur starts from something real,** a numbered list of material gathered by code:
   - **what you built in your `Vishwakarma` projects** (the work log, below), one line per project;
   - what you shipped publicly (your public GitHub releases of the last 3 weeks);
   - a video of yours that beat your normal 3 times or more.
   The post must be about one of those lines. Your profile card is only background, never the topic.
3. **The free AI writes the draft** in your LinkedIn voice (the voice card), and two checks read it:
   - **a code check** for what sounds generated: the ban list (*thrilled, journey, game-changer, Introducing…, not just X
     but Y …*), long dashes, emoji at a line start, more than 3 hashtags, more than 5 list lines, a link in the post, a
     length outside 900–2,000 characters, **a number or a person's name that isn't in your material**;
   - **a fact check by a second free AI** (the checker): any claim your material doesn't back up (a story, a feature,
     a thank-you). When the checker can't answer, it is asked again after 20 seconds, then a model of another service
     is asked (1.1.1); only when all three fail does the card say the check couldn't run.
   A draft that fails is written once more with the problems named. What is still wrong shows under the draft as
   **"Check before posting"**.
   **Gaps (1.1.1):** where a fact is missing he leaves a gap in square brackets for you, like `[what was hard?]` on a
   line of its own, or `[number?]`. Answer it with `/fill 7 <your words>` (or just tell him in the chat) and he rewrites
   the post with your answer and shows it to you again. Tap Post without answering and the gap is left out: the line,
   or the sentence it sits in. A gap never goes out.
4. **You get "Draft #7" on Telegram** exactly as it would be posted, with its picture and its character count.
5. **You post it** (`/post 7`), **time it** (`/post 7 5pm`, `/post 7 kal 10am`), or drop it (`/skip 7`). Apart from
   your answers to its gaps, a draft is never edited: for a different one, ask again (`/linkedin <what to change>`).
6. **Two to seven days later** the morning brief asks for its numbers (`/result 7 1200 views 35 likes 4 comments`).
   They are kept with the post, for step 6 to learn what works for you. **Easier (1.7.0):** once a week export your
   analytics on LinkedIn (Analytics → Content → Export, an .xlsx file) and send the file in the chat, or send
   `/linkedin_numbers` after it: every post's numbers at once. Each row is matched to Vidur's post by its link, or by
   the day it went up when that day had one post.

### Who he writes as
You're a software engineer who builds his own AI tools and runs channels. Vidur keeps a **private profile card** made from
your LinkedIn profile and resume, so posts fit your real experience.

### The work log: from your laptop to Vidur
Vidur lives on the server and can't see your laptop. So:
- `scripts/worklog.sh sync` reads the last 7 days of **git commit lines** of every project in your `Vishwakarma` folder
  (merges and "wip" left out, a long line cut to its first sentence) into one file, `private/worklog.md`, and sends only
  that file to the server. Your code never leaves the laptop. `scripts/worklog.sh install` does it every day at 18:30,
  in time for the 7 PM card;
- a note by hand: `python3 -m vidur worklog add "ClipKaro: round logos for every brand"`;
- Vidur reads the last 14 days of it for each draft.

### The image
Every post gets an image, because posts with real pictures reach more people and generated art is the fastest way to
look AI-made:
1. **A clean card drawn by code** comes with every draft: a big line, a small line and your name, 1200 x 1200, dark
   with an amber bar, Vidur's round picture in the corner. The text is always spelled right, because nothing generates
   it as a picture.
2. **A real picture when one fits (1.2.0):** a post about one of your projects is drawn over the biggest picture of
   that project's README on GitHub (a screenshot of it, say); a post on the day's tech news over the article's own
   picture, with the credit on the card.
3. **Your own screenshot is best:** send it on Telegram as a photo, then `/photo 7`. Vidur takes the newest photo of the
   last hour and keeps his own copy.

An AI-generated picture is not built (it would look AI-made, the thing we avoid).

### What he follows (from 2026 studies of millions of posts)
- **2–4 posts a week.** More than about 7 a week lowers the reach of each one.
- **A picture or a swipeable document with a real screenshot** reaches more people than plain text or video.
- **Text of 1,000+ characters** does better than a few short lines. The first line has to earn the "see more".
- **No link in the post body** (it cuts reach by about a fifth to a quarter).
- **Weekday afternoons,** roughly 3–8 pm, then adjusted to your own results.
- **Three hashtags or fewer.** No reshares, no "comment YES" bait.
- **Posts that read as AI-written got 22–45% less engagement** in detector-based studies. This is why the persona work matters.

### The limits you should know
- **You approve every LinkedIn post** with one tap. LinkedIn's rules forbid automated posting, and the design makes it
  impossible anyway.
- **LinkedIn doesn't let a personal app read results.** So you send Vidur the numbers or a screenshot.
- **You reconnect LinkedIn every 60 days** (2 minutes; Vidur reminds you).
- **No auto-comments, no auto-likes, no hidden browser.** All three can get an account restricted. (The Instagram
  auto-DM is different: Instagram's official private reply and comment replies, only on a reel you started it for.)
- **A blunt expectation:** no study promises a follower count. Growth on LinkedIn is slow and steady; reach per post has fallen for most creators since 2024.

### Instagram posts by Vidur (built 5 Dec 2026)
**Three posts a day on each account** (your word: "3 posts on my each Instagram account"), each from a news story of the
last 24 hours:
- **Each account has its topic,** in a sentence of yours: for example films and series popular in India (Indian, and
  big Hollywood titles with an Indian fan base: box office, release dates, trailers, OTT releases, casting), or gaming
  and tech news (launches, updates, reviews, consoles, PC and phone hardware, prices in India).
- **Times:** yours, per account (for example 10 AM, 3 PM and 8 PM, and a second account half an hour later;
  `instagram.posts.accounts`).
- **Where the stories come from:** the news Vidur collects every hour for each channel, plus each account's own news
  searches. The same story from several sites counts as one.
- **What never goes:** rumours, leaks, spoilers, politics, religion, crime, and a story already posted on any account in
  the last 14 days. Every post needs a **second source**: one web search finds the story on another site, or it is dropped.
- **The words:** the free AI writes the picture's two lines and an English caption (2 to 4 sentences) only from the
  story and the second source; code checks that no number appears that the sources don't have.
- **The hook on the picture (1.9.0,** your word: "no one read caption. So the catchy thing should be on image, like is
  Salman stardom over"; "add your masala"**):** the big line is a hook, never the news site's headline: a question ("Is
  Salman Khan's stardom over?"), a this-or-that, a surprising fact from the sources, a rating ask or a tag; the small line
  is the plain fact behind it ("Maatrubhumi made only Rs 20 crore after a slow start."). A strong opinion (flop,
  disaster) only as a question, and code adds the question mark if the AI forgot. The caption's last line asks
  followers to answer. Your style card (`cards/instagram-style.md`) is read for every post; the kind of hook changes
  from post to post, and the Sunday review says which kind got the most comments. The caption ends with
  "Source: …" (the news sites), "Picture: …" (where the picture came from), five hashtags (the story's own first, like
  #GTA6, then its topic's biggest, like #GamingNews) and the signature.
- **The picture (1.2.0):** a 1080 x 1080 square drawn by code over a real photo of the story: the film's or series'
  backdrop or poster from TMDB (with your TMDB key), a game's art from its store page, else the lead picture of the news
  page or a picture the web search found (never someone's social media post, never a small blurry one). The photo is
  never posted as found (your word: "make it 1:1, add our layers"): it is cropped, and on it go the account's name, the
  headline, one line, the source, and Vidur's round picture bottom right, in the account's own colours. **Five looks
  take turns:** photo (full, text over it), split (photo on top, text below), framed (the photo on a blurred copy of
  itself), pair (two tall pictures side by side with a gap, 1.8.4), number (one big number from the story) and text
  (no photo found). The words never sit on a face (1.9.0, your word: "the text can be on above the character face"):
  the AI that sees pictures finds the faces first; the full-photo look only when no face is under the words, and the
  crop moves toward the faces. A wide picture is picked first; one tall picture fills the square, never with empty sides (your
  word, 6 Dec 2026: "use a landscape image, and if you are using vertical for any reason, use more than one image"). The
  preview card says where the photo came from and which look it is.
- **Change a post by saying what's wrong (1.9.1,** your word: "why Vidur cannot modify that earlier post in a way I
  want?"**):** reply to its card ("the text is cut off", "no background image", "same picture again", "make the hook
  catchier"): Vidur redraws it and sends its new card with Post now and Skip, even for a post you skipped (it then goes
  out an hour later unless you tap Skip). Text never runs off the card, every card has a photo behind its words (a
  calm photo of the story's world when there is no real picture), and no picture is used twice in two weeks.
- **A critic before you see it (1.9.2,** your word: "I also want you to have a critic which review your post before
  me"**):** every post is looked at before its preview card comes: code measures the empty space and the words, the AI
  that sees pictures judges the picture and the card against your style card and your rules, and a weak card is drawn
  again (another picture, two pictures, another look), three drawings at most. The card says what the critic thought
  ("Critic: 7/10 after 2 drawings"). Since 1.24.0 two free Google models look, each found photo is checked before
  anything is drawn on it, and you get one message when no AI can look at pictures (the morning health card shows it too).
- **The whole square used, the story's own pictures (1.9.2,** your words: "you are not utilizing the space"; "do a
  Google search, use TMDB … fan art"**):** Vidur gathers up to 8 pictures (the film's stills and posters on TMDB, the
  game's art, web searches for the subject itself) and the AI picks the best; short facts sit under the small line; the
  photo takes the room the words leave, or two pictures go side by side.
- **Your feedback stays (1.9.2):** what you say about how all your posts should look is kept as your Instagram rules
  (`/rule instagram: …`, or said in the chat; a change you ask for keeps its lesson by itself), and every post reads
  them with your style card.
- **New cards in your order (1.10.0,** your word: "template number 2, then template number 1 and 3 … then template
  number 4"**):** 4:5 cards, 1080 x 1350. The photo edge to edge with a second photo in its corner first, then a framed
  photo (with or without a second one), then two photos side by side (first for a phone); never one photo above
  another, never words without a picture. Colours come from each post's own photo, so the posts don't all look alike,
  and every word is checked against what is behind it ("pink is not readable").
- **No head cut, never the same picture (1.10.0,** your words: "the head of the Doctor Doom is being cut out"; "you
  used same image for all the doomsday post"**):** faces are found first (OpenCV, then the AI for masks and drawn
  characters) and kept whole and uncovered; code checks every drawing, the AI picks the better of the two best and
  reviews it. Every picture is checked against those used in the last 90 days, even another size, crop or colour of it.
- **The source, always (1.10.0,** your word: "like Google News"**):** in small letters at the bottom left of the card and
  as "Source: …" under the caption (Google News when the story names no site); fan art is credited.
- **Hooks that grow a page (1.10.0,** your word: "I want you to have that knowledge yourself"**):** the research found
  that a plain statement with a name or a number beats a question on the picture, and that Instagram shows posts
  asking for tags or ratings to fewer people. So the hooks are a number or record, what changes for fans, a first, a
  this-or-that with both numbers, a fact whose why the caption tells; a question like "Is Salman Khan's stardom over?"
  is the trial kind, about one post in six. The caption ends with a fresh open question. What Vidur learnt is on his
  server as a playbook card the writer reads.
- **Carousels when the story fits (1.11.0,** your word: "Carousels. I have no problem with carousels. Go ahead and
  build that"**):** a story with 3 or more checked facts (box office by day, specs, prices), a versus or a why becomes 3
  slides: the cover with the hook and a small swipe arrow, the facts (it makes sense alone, since Instagram shows a
  carousel again from its second slide), and one more line on another picture. Two a day per account at most. The
  preview card shows all the slides.
- **A Reel from the carousel (1.11.0,** your word: "a reel made from carousel slides, which music added by hand"**):**
  when the day's first carousel goes out, its slides come to your chat as an 11-second 9:16 video with the caption.
  Post it in the Instagram app as a Reel and add a trending song there (the API can't add music).
- **Memes, run by Vidur himself (1.12.0,** your word: "I want myself to be completely out from this. I am leaving the
  whole thing up to you"**):** two memes a day on each account on top of the news posts, every day, posted by
  themselves (a preview card comes half an hour before, just to see it). Vidur watches what India is talking about
  (Google Trends India, YouTube's India charts, the news, big Indian Instagram pages), keeps a shelf of evergreen
  reaction templates with their famous lines, greets your followers on festivals and fan days, and writes many options
  with two AIs before a tough critic picks the best. A moment rising right now brings the next meme forward. Every
  Sunday he reads what is new in Indian memes, so his knowledge stays fresh. Pictures: real stills, and pictures made
  by AI (Cloudflare) for scenes with no real person. Change one in the chat like any post.
- **An hour before each post, a preview card** comes on Telegram: the picture, the caption, the time, **📤 Post now** and
  **✖ Skip**. With no tap it goes out at its time, exactly as shown, and the card then says "posted · open" with the link.
- **The Sunday check of sends and saves (1.11.0,** your word: "A Sunday check that ranks hook ties by send and save per
  1000 views"**):** each hook kind's middle post in sends and saves per 1,000 people reached (4 weeks, posts 3 days old
  or more), the format that did best (your own Reels count too), the kind that leads once it has 8 posts, and the
  breakout posts.
- **What reached people:** once Instagram's numbers come in (the insights permission), each post's reach is saved; the
  Sunday review shows the best kind of story and the best time (and, since 1.9.0, the hook that got the most comments),
  and Vidur leans toward the kinds that reached most people.
- **Before the first post:** an empty public GitHub repo (`vidur-media`) holds the pictures for a week (Instagram fetches
  a picture only from a public address), with a deploy key from the server that can write to that one repo only.

### Your Telegram channel (built 3 Dec 2026; posts by itself since 1.3.0, 5 Dec 2026)
- **Your Instagram posts, on your channel too.** For an account with `channel: true`, each Instagram post goes to your
  channel right after, with the same picture and caption. Its preview card then has a second link, **✈ Channel · open**.
  If the channel refuses it, you get one line; the Instagram post stays.
- **Your new uploads, on your channel** (1.4.0). For each channel named in `publish.channel_from`, a new video or
  Short goes to your Telegram channel by itself within about an hour: "New Short on <channel>: <title>" and its
  link, signed. Each one once; uploads from before it was switched on are never posted. (Until 1.4.0 the morning brief
  carried a channel post of other channels' top gaming videos; your word, 6 Dec 2026: "It's like me promoting other
  channel videos".)
  - **Hype (1.7.0):** a long video's post also asks your followers to Hype it on YouTube in its first week (the line
    comes only while the channel has 500 to 500,000 subscribers, where Hype helps; Shorts can't be hyped).
  - **Studio reminders (1.7.0), in your own chat, not the channel:** for each new long video, Test & Compare (up to 3
    titles or thumbnails, in Studio on a computer) and 14 days later a reminder to read the winner; for anime and
    gaming long videos, a reminder to check that auto-dubbing is on.
- **Ask in chat** ("channel ke liye ek post likho") and Vidur saves a draft. **The AI cannot post it;** it goes out when
  you tap Post or send `/post N`.
- **`/drafts`** lists what is waiting; **`/drafts 3`** shows draft 3 exactly as it will go out; **`/post 3`** posts it;
  **`/skip 3`** drops it. `/post` refuses a draft you haven't seen, or one that changed after you saw it.

### Replies to your YouTube comments (1.8.0, 6 Dec 2026)
- **Your wish:** every comment on your Shorts and long videos, on all your channels, gets a reply in the commenter's
  language, starting with their handle, with no approval needed.
- **How a reply is made:** Vidur reads new comments every 30 minutes. Each one gets a reply 10 to 60 minutes after it
  was written, in its own language (Hindi in Hindi letters, Hinglish, or English), in your way of talking (learnt from
  your own transcripts), and it starts with the viewer's @handle (added by code; the AI never sees the name). At most
  15 an hour and 150 a day for all channels, and at most 2 of his replies in one thread: a viewer who answers back gets
  one more.
- **He knows the video:** first the transcript ClipKaro made when it clipped the video (the laptop sends new ones to the
  server every hour), then YouTube's captions (their notes written by NVIDIA or Groq), and Gemini watching the public
  video only when there are no words to read (1.8.5). A reply never waits for the notes. A comment on a Short is
  answered from the matching part of the full video, found from the full video's link in the Short's description.
- **What gets no reply:** abusive comments (also held for review, so they're hidden from the video), comments with
  someone else's link or self-promotion, and threads you already answered yourself.
- **Checked by code before it goes:** the right language and letters, 200 characters at most, no links, hashtags,
  prices, dates or promises, and never the same reply twice. **Read back after posting:** if YouTube hid a reply, that
  channel stops for the day and you're told.
- **On the first start** only the last 3 days' comments get replies, and you get one line per channel. `/ytreplies`
  shows the last day and the last replies; `/ytreplies off gaming` stops one channel. You hear about replies only
  when something goes wrong (a reply YouTube hid or refused, a sign-in that can't post; your word, 6 Dec 2026).
- **What it needs:** the reply permission on your Google app and one more sign-in per channel. Google's free points
  allow about 190 replies a day for all channels together; Vidur keeps to 150.

### The Intelligent auto-DM, Instagram reels (built 4 Dec 2026; intelligent in 0.17.0, 5 Dec 2026)
- **Your wish:** for a reel like the Oracle free server guide, everyone who asks gets your DM with the link while you
  sleep, and every other comment gets the right answer: a thank-you, a short reply, or hidden.
- **Start it with the link:** send the reel's link and say "auto DM this reel" (or `/autodm <link>`). Vidur finds which
  of your accounts posted it, reads the caption's keyword (`Comment "Guide" For …`), and sends you a card with a
  suggested DM and reply: **[Use suggested] [Use default] [Stop]**. Or send your own: "DM: … Reply: …", used exactly as
  you wrote them. If the caption has no link, the suggested DM holds `[your link]` until you send it. With no choice in
  5 minutes, the default texts go. It only starts for a link you sent yourself.
- **What each comment gets:**
  - asks for it (the keyword, link, guide, bhejo, chahiye, mujhe bhi, 🙌, a small typo): your DM, then your public
    reply (DM first), once per person;
  - praise (nice, op, mast): a thank-you in turn, plus "Want anything more? DM me 📩";
  - a question or anything else: a short public reply the free AI writes from the caption and your DM, checked by code
    (no outside links, prices, dates or promises; a bad one becomes "Thanks for your comment! DM me if you need more
    help 📩");
  - abuse, 🖕, someone else's link, spam: hidden, no reply.
- **They don't need to follow you.** It uses Instagram's own private reply: once per comment, within 7 days of it. If
  they don't follow you, it lands in their message requests.
- **Never twice,** and no public reply under a comment you already answered.
- **2 days** unless you set it. 3 hours before the end a card asks: **[+12 hours] [+1 day] [+2 days] [Let it end]**.
- **Stop:** `/autodm` lists them with a Stop button each; `/autodm off <link>`, or "Oracle auto DM off" in the chat.
  Ask "is the oracle auto-DM working?" and Vidur answers from its numbers.
- **Instagram's limit:** Vidur finds it by himself: 20 writes an hour to start, 10 more after each clean hour, up to
  120, half after a refusal, with a pause of 15 minutes or more. You hear about it only if a pause is an hour or longer.
- **Several accounts:** each connected Instagram account works through the same Meta app.
- **Web search (0.17.1):** for a question the caption can't answer, Vidur looks it up first (Tavily, at most 20
  searches a day), so "Wrong info, only 2/12 is free" gets a checked answer. Only the comment and the reel's topic go
  out.
- The 7 AM brief says how many got it in the last 24 hours. Details: [building.md](building.md), section 3.5.

### Memes he runs himself (1.12.0 to 1.18.1)
- **Five a day per page** for now, at set times (a preview card 30 minutes before; no tap needed). A trend radar
  (Google Trends, YouTube's charts, the news, watched pages) says what people talk about; a meme bank holds memes that
  worked on other pages; a library of about 500 templates is mapped by meaning.
- A strong model writes many options, code checks them, and a judge compares every pair; below a 7 of 10, the slot
  stays empty. The drawn meme gets a last look before it goes out.
- **Experiments:** one meme a day per page in a new style learned from what works this week. You rate it 🔥 Keep,
  😐 Okay or 👎 Drop; a kept style joins the writer, a dropped one never returns.
- **Your picks and the night:** send a meme you like with "my pick". At 1 AM he reads the day's numbers and your picks
  and keeps at most 3 lessons; at 8 AM the report comes, with 🗑 Forget last night's lessons.
- Never a joke on a religion, caste or community; an AI picture never shows a real person. Details:
  [building.md](building.md), sections 3.19 to 3.26.

### Reels with a song (1.11.0, 1.14.0, 1.16.0)
- The day's first carousel and GIF memes become 9:16 Reels. He picks a song trending on Instagram that fits, and the
  card waits for you: ✅ Approve, 🔁 Other song, 🎵 My song (a YouTube link or a song file), 🔇 No song. No tap in 48
  hours, no post.

### Replies to your Instagram comments (1.19.0 and 1.20.0)
- Every comment on your posts and reels gets a reply 10 to 60 minutes later, with the person's @name, in their language,
  built on what the post really says (Vidur's own post, your ClipKaro transcript, the caption, or Gemini watching the
  reel). At most 15 an hour and 150 a day. The auto-DMs always go first.
- **A reply that speaks for you waits for your OK:** one that agrees with an opinion your post doesn't show, promises a
  next part, or touches religion or politics comes to the alerts bot with ✅ Post it, ✂ Post without the opening,
  ✍ Write my own and ✖ Skip. `/igreplies` shows what waits. Details: [building.md](building.md), sections 3.27 and 3.28.

### The alerts bot (1.20.0)
- A second Telegram bot that speaks only when something needs you: a timed job that failed, a decision to make, a reply
  that needs your OK. Updates, the scout and everything else stay in Vidur's chat. Set it up with a token from
  BotFather as `TELEGRAM_BOT_TOKEN_FOR_ALERT`, press Start in the new bot once, then `/important test`.

### Later
- **X:** posting costs about $0.015 a post through X's API (reading X is the expensive part). Same `/post` flow.
- **Threads and Bluesky:** free, if you want them.

---

## Job 4: Scout

**The goal:** each day, only what is new and worth your time, at a fixed hour. Built 4 Dec 2026 (Vidur 0.10.0).

Every watch sends **once a day at its time**, and **nothing it sent comes again** (it remembers for 30 days). A list
with nothing new isn't sent at all. Times and on/off change from Telegram with `/watches`; the list itself comes again
any time with its command (the day's list, or `new` for what came after it).

| Watch | Time | Command | Where it looks |
|---|---|---|---|
| **Clip Scout** | 8 AM | `/clips` | YouTube searches, India, Hindi, the last 24 hours, sorted by views |
| **Tech news** | 10 AM | `/news` | Hacker News front page and Google News |
| **Jobs** | 11 AM | `/jobs` | Remotive, Himalayas, Remote OK; company job boards you name; a starter list of boards that hire Forward Deployed Engineers; Hacker News' monthly "Who is hiring?" thread (1.7.0); Adzuna India once you add its free key |
| **Repo watch** (1.23.0) | 9:30 AM | `/repos` | The Instagram pages you name that post GitHub repos, and GitHub's trending list |
| **Your own** (W1, W2 …) | your time | `/watches W1` | Hacker News search and Google News, English and Hindi |

- **Clip Scout:** the most-viewed **clippable** videos of the last 24 hours in three sections: **Podcasts** (top 5),
  **Comedy** (top 5: funny videos, roasts, stand-up; 1.4.0, in place of Mysteries, whose animated horror stories were
  what children watch on autoplay) and the **Open Feed** (top 5: any long video taking off).
  - Code leaves out what can't be clipped: Shorts and videos under 8 minutes; videos YouTube marks as **made for
    kids**, and cartoons, animated stories and "kahani" videos by title (1.4.0); YouTube's categories for music, film,
    shows, how-to and style (cooking, fashion); songs, episodes, serials, vlogs by title; a spoken language other
    than Hindi or English; recorded live streams (selling, cooking, prayers), except gaming; your own videos.
  - The free AI gives the rest a score from 0 to 10 for "can good clips be cut from it"; under 7 is dropped. Each
    video comes with its views, length, age, one line on the moment worth clipping, and "subscribers se 10x views"
    when it beat its channel's size. When the AI can't answer, the list comes on views alone and says so.
  - It costs about 400 of the day's 3,000 YouTube points (4 searches).
  - *The first list carries one warning, once: these are other people's videos. Clips without permission can bring a
    copyright claim, and YouTube holds back pay on reused content. Add your own take, or use clipping campaigns
    where the creator pays.*
- **Tech news:** the 7 top stories. The same story from many sites is one item; it ranks by how many sites carry it,
  Hacker News points (100 or more) and freshness, with a nudge for your topics (AI agents, open models, developer
  tools, YouTube for creators). The free AI adds one line per story on why it matters to you, from your profile card.
- **Jobs:** only jobs new since the last list. A job counts when its title names one of your roles (full stack,
  backend, software engineer …), or it asks for 3 of your skills; titles above your level (staff, lead, director …)
  are left out; it must be remote and open to India (worldwide, India, Asia), or in one of your cities; and no
  older than 14 days. The same job on two boards comes once. Your first-choice roles (`scout.jobs.priority`, like
  forward deployed, then full stack) come first.
  - **Forward Deployed Engineer roles (1.7.0, `scout.jobs.fde`, on by default):** 24 company boards that hire
    for them (Greenhouse, Lever, Ashby) are read on top of yours, and the many names the work goes by (deployment
    engineer, solutions engineer, AI engineer for customers …) count as forward deployed. A job whose place is just
    "India" counts as yours. Pay is shown where the board gives it. A job that asks 2 or more years beyond
    `scout.jobs.experience_years` is marked **stretch** instead of being hidden.
  - **Hacker News' "Who is hiring?" (1.7.0, `scout.jobs.hn`, on by default):** the month's thread, read every day, so
    posts added later are found too. Each post's first line gives the company, role and place; "REMOTE" with "US only"
    in the text doesn't count as open to India. Addresses written "jobs [at] acme [dot] com" are made whole, so an
    e-mail application can go. A post stays a fresh job for the whole month (35 days).
  - **Applying (1.5.0, your word, 6 Dec 2026: "instead of just showing this new jobs … I have applied to these, and
    on that you cannot apply, you could ask me").** One free-AI call rates each new job from 0 to 10 against your
    career card (`cards/job-profile.md` in Vidur's data folder: work facts only, never your phone, e-mail or address),
    with a line on why, a short note in your voice for that job and two resume points to bring up. Code checks each
    note: no number that isn't in your card or the job, no words that sound generated, a sane length.
  - **By e-mail:** when the ad gives an address to apply to, the fit is 7 or more and the note passed, Vidur sends the
    note from your Gmail with your resume attached. It is in your Sent folder and replies come to you. At most 5 a day,
    one company once in 60 days, never the same job twice. Off until `scout.jobs.apply.email: true` and a Gmail app
    password (`GMAIL_ADDRESS`, `GMAIL_APP_PASSWORD`) in the key file. If Gmail refuses one, the job comes to you instead.
  - **Ready for you:** up to 4 other jobs a day that fit (5 or more), each with the link, why, the note to paste and
    the points to bring up, and ✅ Applied / ✖ Skip buttons. Jobs the AI rates under 5 are left out.
  - Indeed, Naukri and Instahyre give no way for a program to apply, and a program clicking Apply in your accounts
    breaks their rules, so the last click there is yours. Naukri's own paid AI agent can apply inside Naukri
    if you want that.
  - `/applied` lists the last 14 days, with each job's number and how it ended, and your reply rate per source
    (last 90 days); the Sunday review counts the week, replies too.
  - **Follow-ups (1.7.0):** a "Follow up?" card 7 to 10 days after you applied, and one more at 14 to 21 days. Applied
    by e-mail: the follow-up e-mail to the same address, shown whole, with ✉ Send / ✖ Skip / 💬 Got a reply (only your
    tap sends it). Applied yourself: the text to send the recruiter, with 💬 Got a reply / ✖ Skip. Before each card
    the posting is checked; one that disappeared is marked **likely closed** and gets no card. After 4 weeks with no
    reply: **closed – no reply**. No card when the ad asked not to be followed up; at most 5 cards a day. Got a reply
    some other way? `/applied reply 12`.
- **Repo watch (1.23.0):** on most days you hear nothing. At night the free AI reads each new repo's README, code and
  history in three steps, each of which can only throw out: does any project need it, does the code really do what the
  page claims, and is there a reason not to bother you? It knows your projects from their cards
  (`cards/projects/*.md`).
  - **A message** only for a gain of 7 of 10 or more, one per need: what gets better, what you use now, the catch, a first
    step of an hour or two, the link. ✅ Make it a task · ✖ Not useful · 🕒 Later.
  - **The Sunday list:** smaller gains, lists of links, finds for a project on hold, and one line on all the rest.
  - `/repos check <link>` checks one now, also a model's page. `/repos tasks`: what waits to become a task.
  - It misses good ones too: 6 of 11 in the tests. That is the price of a quiet chat.
- **Your own watch:** say *"roz 9 baje GTA 6 ki khabar bhejo"* and he shows a sample list and asks first; it starts
  after your yes. `/watches add GTA 6 9am` starts it at once. Up to 10.

---

## Working with your other tools (2 Dec 2026)

Vidur is one part of your suite. **He stays standalone:** he runs without the other tools and shares no code with them.
**And everything he makes is ready to hand over:**

| Vidur gives | It goes to | For |
|---|---|---|
| A clip pick: `/clip 3` gives the video's link (and your brand, if `scout.clips.clipkaro_brand` is set), ready to paste into a Claude Code chat in your ClipKaro folder, which takes a pasted link as it is | **ClipKaro** | Open Feed and your own channels |
| The full script, word for word, with timing (`Scripts/<channel>/…md`, written by Claude Code from the pack) | **You on camera**, or **Tulika AI** with your voice on days you can't record (the script file is its input until Tulika has its own) | Any video |
| The EditKaro brief next to the script (`…-editkaro.md`): the project name and EditKaro's kind of video (review, explainer, talking-head; a vertical Short), the B-roll at each script time, the on-screen text, and a one-line start: `edit this video: "<recording>" --name <name>. Read the brief … first.` | **EditKaro** | The edit |
| The title, description (with chapters) and tags, inside the EditKaro brief as one block in PostKaro's own `post.json` "text" format, so EditKaro's post step hands them to PostKaro with the finished video | **PostKaro** | Posting |

After you post, Vidur reads the results on YouTube and Instagram himself and learns from them.
*Fixed on 4 Dec 2026 (step 6), from what each tool reads today: ClipKaro takes a link pasted into its chat, EditKaro
a recording and its kind of video, PostKaro a `post.json` (EditKaro writes it after the edit). Vidur still shares no
code with any of them, and runs without them.*

---

## Setup, settings and learning

- **The first meeting:** he asks what to call you, your language, what you want help with, your channels, goals and hours.
- **Changing anything:** by message, or on the **Vidur tab** of the configuration page (built 4 Dec 2026): Setup shows
  what is ready and what is missing and runs live tests; Connections signs in to LinkedIn; You holds the settings file
  (checked before a save, the old one kept); Posts shows the queue (only `/post` publishes); Persona holds his persona text.
- **Buttons on Telegram** (4 Dec 2026, Vidur 0.13.0; English labels from 0.14.0): ✅ Accept / ✖ Reject on an idea card
  and each hot alert; a button per idea under `/ideas` and the brief's top ideas; 📤 Post (one tap, from 5 Dec 2026) / ✖ Skip on a
  draft; a button per draft under `/drafts`; a button per Clip Scout video (= `/clip N`); ✅ Applied / ✖ Skip on each
  ready job (1.5.0); ✉ Send / ✖ Skip on an e-mail you asked for (1.6.0); ✉ Send / ✖ Skip / 💬 Got a reply on a job
  follow-up (1.7.0); Yes / No
  when the chat asks before saving a watch or a rule. Every command stays. Details: [building.md](building.md), section 3.4.
- **English unless you write Hinglish** (4 Dec 2026, Vidur 0.14.0): he replies in the language of your message, and
  everything he sends on his own (the brief, alerts, reports, reminders, your Telegram channel's daily post, buttons) is
  in English. Titles and script hooks stay in Hinglish. Details: [building.md](building.md), "The language line".
- **Keys and connections** (the Telegram token, AI keys, LinkedIn) are entered on the configuration page, never in chat.
- **Learning (built 4 Dec 2026):** the AI itself doesn't get smarter; what grows is **what Vidur knows about you**,
  kept in his database, all of it shown by `/learned` and in the Sunday review:
  - **Your rules.** Drafts are never edited (a change is a new draft), so your corrections become rules: `/rule
    linkedin: 'journey' word kabhi mat likho`, `/rule clips: political videos mat bhejo`. Each is for one place
    (linkedin, script, news, clips, instagram) or for every place he writes for you (no place named). From then on every AI
    prompt of that place carries it, and the packs list your script rules for Claude Code. Said in the chat ("ye AI
    jaisa laga, …"), the rule waits for your yes. `/rule` lists them, `/rule drop 2` removes one.
  - **Your picks.** The ideas you take ("G12 liya") and the clips you pick (`/clip 3`). Clip Scout puts videos from
    channels you picked first and shows its judge your last picks as examples of your taste.
  - **Your results.** The hit rate of the ideas you took, and your LinkedIn numbers (`/result`, or LinkedIn's own
    file since 1.7.0): after 3 posts with
    numbers, the writer is told which post did best and from what kind of material.
  - What it needs: it starts at zero (no idea taken and no LinkedIn result yet on 4 Dec), and says so until there is
    enough (5 ideas for a taste line, 3 posts for a LinkedIn pattern).

---

## Free with Hermes

- Chat about anything; quick web research.
- Voice notes in, and voice replies if you turn them on (`/voice on`).
- Reminders: *"Kal 10 baje yaad dilana ki thumbnail banana hai."*
- Search of your past chats.
- WhatsApp, Discord and other chat apps later, with the same Vidur.

| Command | What it does |
|---|---|
| `/post 7`, `/post 7 5pm`, `/skip 7`, `/drafts` | Publish now or at a time, drop, or list drafts (Vidur's) |
| `/linkedin`, `/photo 7`, `/fill 7 …`, `/result 7 …`, `/linkedin_numbers` | A LinkedIn draft, your screenshot on it, your answer to its gap, its numbers, LinkedIn's numbers file (Vidur's) |
| `/monetise`, `/studio gaming 12 lakh shorts` | The road to YouTube's earning bar; Studio's own numbers, once a week (Vidur's) |
| `/applied`, `/applied reply 12` | Your applications, follow-ups and reply rate; a reply you got (Vidur's) |
| `/ytreplies`, `/ytreplies off gaming` | The replies to your YouTube comments; one channel's switch (Vidur's) |
| `/approve`, `/deny` | Allow or refuse a risky action |
| `/memory pending` | What Vidur wants to remember; then approve or reject |
| `/voice on`, `/voice off` | Voice replies |
| `/update` | Update Hermes |

---

## What Vidur won't do

| He won't | Why |
|---|---|
| Post on LinkedIn without your `/post` or your Post button | Your name is on it. It's also LinkedIn's rule. What goes out by itself: his own Instagram posts and their channel copies, each after a preview you can skip, and your own new uploads (1.4.0) (your word, 5 Dec 2026: "apart from LinkedIn, I don't think anywhere needs my approval"), and the Instagram auto-DM, only on a reel whose link you sent (your yes, 5 Dec 2026) |
| Comment, like or message as you on his own, except where you said so | Automated engagement gets accounts restricted. The auto-DM uses Instagram's own private-reply feature, one DM per person, at a pace that finds Instagram's limit. The YouTube comment replies (1.8.0, your word: "it should don't need my approval") answer only comments on your own videos, through YouTube's own API, paced, each reply different and read back; a channel whose reply YouTube hides stops for the day |
| Post to YouTube, Instagram or Facebook | You post videos with your own tools. Vidur stays standalone |
| Apply for a job through a job site, or e-mail anyone without your tap | Job sites forbid programs that apply. He applies only where a job ad asks for an e-mail, from your Gmail, once you turned it on (your word, 6 Dec 2026); the rest wait for your click. Any other e-mail goes only on your ✉ Send tap, and only to an address you typed (your choice, 6 Dec 2026) |
| Read your LinkedIn numbers by himself | LinkedIn doesn't allow it for a personal app. You send them. (YouTube and Instagram numbers he reads through the connections you make) |
| Read Indeed, or X's feed | Blocked, or paid |
| Call a fact right because an AI wrote it | Checks catch most slips; the Claude check is for the big ones |
| Handle passwords or private details in chat | The free AI services may keep what they're sent |
