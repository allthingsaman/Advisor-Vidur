# Changelog

What changed in each version of Vidur, newest first. The full design notes of every version are in
[docs/building.md](docs/building.md), section 3.

## 1.24.2 (26 Dec 2026): the right model for each job, with room to answer

- **The news posts have a writer of their own.** The first model asked for each Instagram news post gave no answer about 4
  times in 5: it spent all the room for its answer on thinking. The backup had been writing nearly every post. Both now get
  the room they need. In a blind comparison on 14 real stories the backup's posts were liked better, 8 to 4, so it is
  now the news writer, and the other one stands behind it.
- **The trend radar works every hour again.** The same fault hit its hourly sort, and the backup was cut off 1 time in 3.
- **"Cut off" is told apart from "failed"** in the count of AI calls, so a model without room no longer looks broken.
- **The repo watch has a judge again.** NVIDIA closed the free model behind it on 23 Dec, and 62 repos were waiting. One of
  Google's small free models does it now, tested on repos whose right answers were written down before. It takes no
  free calls from the meme models.

## 1.24.1 (26 Dec 2026): posts go out again

- **What was wrong.** From the evening of 25 Dec, posts, memes and Reels stopped. Instagram takes a picture only from a
  public address, so Vidur puts each one in a public GitHub repo first. Every new picture sent the whole week's pictures
  again (94 MB), and that no longer fitted in the 2 minutes an upload gets.
- **Now only the new picture travels.** Each day has its own branch in the picture repo, and a day older than a week goes by
  deleting its branch. An upload sends 3 small parts instead of 213.
- **One failure no longer stops the rest.** A post that fails in a way nobody planned for used to end the whole run, so the
  posts and Reels after it never got their turn. Now each one stands alone, and a time-out is tried again by itself.
- **A Reel can't get stuck.** A Reel left "posting" by a run that died is looked at after an hour: if it is on Instagram it
  is noted as posted, else it gets another try.
- Pictures of posts made before this version keep their old address until their week is over.

## 1.24.0 (23 Dec 2026): Vidur sees pictures again, and says so when he can't

- **What was wrong.** From 18 Dec, 9 PM, NVIDIA's free model that looks at pictures refused every call (a fault on their
  side). 28 news cards went out on code's checks alone, 8 of them with a clear fault in the picture, and the card
  still said "8/10". Nothing told you.
- **Two of Google's small free models look now,** each by itself, with NVIDIA's behind them. They are asked plain yes/no
  questions about the photo (broken? unclear? about something else? another page's words?), and code decides. One "yes"
  is enough for another drawing.
- **Each found photo is looked at before anything is drawn on it.** That is the only moment when every word in the photo
  is somebody else's. A photo with a fault is left out while a clean one is left; a post never loses its picture over it.
- **Titles don't get chopped.** A card shows only a part of a photo, so a poster's title came out as a few stray letters.
  A photo with a big title in it now goes behind a clean one that scored nearly as well.
- **See-through pictures come out clean.** A product photo without a background got stripes and jagged edges. That was
  Vidur's own bug: he threw the see-through part away. Now it lies on white, or on dark grey when the thing itself is white.
- **You hear about it the same day.** When no AI could look at a picture for an hour, one message says so, and the
  health card shows it until it works again. The card on your phone says "code's checks only" with 7/10, not 8.
- **No meme is thrown away because a service is down.** A meme, a template or a pick of yours that nobody could look at
  keeps its try and waits. The memes lost since 18 Dec were put back in the line.
- **Memes are read as before:** on 26 memes that NVIDIA had read earlier, the new model agreed on 25.
- **Honest limits.** On 50 real photos the check found 7 of 9 bad ones and stopped none of the 41 good ones. When every photo
  of a story has a title or a fault, the least bad one still goes on the card. A very faint watermark is missed.
- It costs nothing: about 16 small calls a card. The models can be changed from the chat (`ai.looker`, `ai.looker_second`).

## 1.23.0 (23 Dec 2026): the repo watch: new GitHub repos that would really improve one of your projects

- **What it does.** Through the day Vidur collects the repos that a page you follow on Instagram posts, and GitHub's own
  trending list. A caption never holds a link, so he reads the address off the Reel's cover. At night he reads each
  repo's README, code and history, and checks it against a card of each of your projects: what it has and why, what was
  tried and rejected, what it still needs, what your machines can't run.
- **Two tiers, so your chat stays quiet.** A message comes only for a gain of 7 of 10 or more, one per need, with what
  gets better, what you use now, the catch and a first step. A 6, a list of links and every find for a project on hold
  wait for a short list on Sunday, with one line: how many were looked at, and why the rest were not worth it.
- **Your answer counts.** ✅ Make it a task puts the find on a list that Claude Code reads and checks once more. ✖ Not
  useful means the same kind of tool doesn't come again for that project. 🕒 Later brings it back on a Sunday.
- **Ask any time:** `/repos check <link>` judges a repo or a model's page in 1 to 4 minutes and always answers, also
  with a no. `/repos` shows how it stands, `/repos tasks` your tasks. On and off: `/watches off repos`.
- **The first nights only write a log.** Nothing is sent until the log has been read (`scout.repos.log_only`).
- **Honest limits.** On repos the judge had never seen, 3 of 167 were sent that shouldn't have been, and 5 of the 11 useful
  ones were found; the higher bar and the two tiers came out of that. A missed repo is better than a noisy chat.
- It costs nothing: NVIDIA's free model, no Gemini call. The health card says when a source or the judge is silent for
  2 days, or when a project is newer than its card.

## 1.22.0 (22 Dec 2026): Gemini's free calls go to the meme writer first, and experiments work

- **The meme writer keeps its calls.** Every day Gemini's free calls ran out by morning, and from 20 Dec the backup
  model wrote every meme. The cause: when the meme judge's own model ran out, it borrowed the writer's model and used
  up its calls. Now the judge borrows the writer's model only while more calls are left today than the writer still
  needs before Gemini's day turns (1:30 PM). After that it goes to NVIDIA's big model instead.
- **Experiments get made again.** Not one experiment was made from 12 to 22 Dec: the designer model ran out of room
  while it was still thinking, and the message said only "no answer". It now has more room (8,000 tokens, was 2,500;
  the night's learning 6,000, was 2,000). When it still fails, the message says why (cut off, no calls left, busy).
  A half-written answer goes to the next model at once.
- **Every AI call is counted**, by model, key and step (ok, limit, busy, cut off): `python -m vidur calls`, also from
  the chat. After two days it shows how many Gemini keys are really needed.
- **Fewer free calls lost to "busy".** Google counts a "busy" reply against the free day (the laptop trial: a key's
  21st call was refused after 17 busy replies). A busy Gemini model is now asked twice, not three times, before its
  backup; the meme still gets its half-hour retry.
- **Experiments that can pass the checks.** The designer now knows the page's rules (short lines, no made-up numbers,
  pictures of named people, films or games), and the writer takes an experiment's picture only from the page's own
  templates and stills. The first experiment was made end to end on the laptop.
- **NVIDIA's big model gets room to think** (12,000 tokens): as the judge's and the truth check's last line it was
  cut off with no answer. A model's room is a setting, also from the chat.
- **The way back** is one setting, from the chat: `limits.gemini.keep_for_writer: false`.

## 1.21.2 (17 Dec 2026): Gemini's limits counted per model

- **One Gemini model running out no longer stops the others.** Google gives about 20 free calls a day for each model
  on each key. Until now, when one model (the meme writer, Gemini 4 Hydrogen) used up its calls, Vidur stopped using
  that key for every Gemini model, so the backup meme writer had no key left and 7 memes and experiments did not go out
  on 16 and 17 Dec. Now the key rests for that model only, and the backup writer and the fact checker keep working.
- **A clearer "no meme" message.** When the free calls really are used up, it says what ran out, when it comes back
  (1:30 PM), and that there is nothing for you to do. The morning health card also says a key "hit a model's limit".

## 1.21.1 (17 Dec 2026): auto-DM reels kept apart, a warning before one goes off

- **Auto-DM reels are kept apart.** The replies to comments on your whole Instagram account never touch a reel that
  has an auto-DM, even after the auto-DM has gone off. A public reply there with no DM would annoy people waiting for
  the guide. When comments come in on such a reel, turn its auto-DM on again, and it answers what it missed.
- **A warning before an auto-DM goes off.** 3 hours before a quiet day would stop an auto-DM, your alerts bot says
  when it goes off, with ⏩ Keep on 1 more day and Let it go off. The line when it stops, with ▶ Turn on again, comes
  to the alerts bot too. "Keep oracle one more day" in the chat does the same as ⏩.

## 1.21.0 (16 Dec 2026): no meme twice, Reels go out by themselves

- **Reels go out by themselves.** A Reel's card comes with its time (an hour later, never within 30 minutes of another
  post of that page, between 8 AM and 11:30 PM) and ▶ Post now, 🔁 Other song, 🎵 My song, 🔇 No song and ✖ Skip.
  With no tap it goes out at its time with its song; when Instagram refuses the song, with its own sound. 🎵 My song
  holds it until your song is in.
- **The song test.** For a week, every second news post and every second meme on each page goes out as a short Reel
  of its card with a song from Instagram's music (Instagram puts a song only on a Reel): the film's own song when it
  is trending, else one whose sound fits the post; a calm one for a farewell, none for a tragedy. Its card says which
  song, with 🔁 Other song and 🔇 No song. The Sunday review compares the two halves.
- **Fix: the same meme twice.** A trending moment could move the evening meme onto the midday slot, and that slot then
  got two memes sharing one picture (14 and 15 Dec). A moved meme now keeps 50 minutes from every planned meme, post
  and experiment; a slot gets one meme; each meme has its own picture file; and a picture already posted is never
  posted again.
- **Fix: Reels lost to two uploads at once.** Two taps a few seconds apart made two uploads collide ("cannot lock
  ref"). Uploads now take turns, and a failed upload is tried once more.

## 1.20.0 (16 Dec 2026): a second bot for what matters, replies that wait for your OK

- **An alerts bot**, separate from Vidur's chat: a job that failed, a decision to make, or a reply that needs your OK
  comes there. Updates, the scout and everything else stay in the main chat. `/important` shows if it works.
- **Replies that speak for you wait for your tap.** An Instagram reply that agrees with an opinion your post doesn't
  show, promises a next part, or touches religion or politics comes to the alerts bot with ✅ Post it, ✂ Post without
  the opening, ✍ Write my own and ✖ Skip. A plain answer to a question still goes out by itself.
- **Meta's own usage meter** is read on every call and shown in `/igreplies` and the health card.
- **Fixes:** ClipKaro's transcripts are matched to reels again, and a reel waiting for its video notes no longer holds
  up the replies to other reels.

## 1.19.0 (15 Dec 2026): a reply to every comment on your Instagram

- Every comment on your posts and reels (the last 7 days at first) gets a reply 10 to 60 minutes later, starting with
  the person's @name, in their language: Hinglish gets Hinglish.
- Each reply is built on what the post really says: Vidur's own post, your ClipKaro clip's transcript, or the reel's
  caption; Gemini watches a reel only when nothing else tells what is in it.
- The auto-DMs always go first: the replies use only the calls they leave free.

## 1.18.0 and 1.18.1 (12 to 15 Dec 2026): your picks, the night, a backup writer

- **Your picks:** send a meme you like and say "my pick". He keeps it and studies it at night.
- **The night:** at 1 AM he reads the day's numbers and your picks, keeps what is worth keeping (an idea, a template,
  a style) and at most 3 lessons, and plans the day's experiments. At 8 AM the report comes, with 🗑 Forget last
  night's lessons.
- **A backup meme writer** when the main model is busy, and one more try half an hour later; a day whose free limit is
  used up is skipped.

## 1.17.0 (12 Dec 2026): experiments

- One meme a day per page in a new style, learned from what is working on other pages this week. You rate it 🔥 Keep,
  😐 Okay or 👎 Drop: a kept style joins the usual writer, a dropped one never returns.
- News cards: a nested look about one post in three, the small photo never on a face, and a film uses its own stills.

## 1.16.0 to 1.16.2 (9 to 14 Dec 2026): meme engine v2, music on Reels, the server from the chat

- **Meme engine v2:** a strong model writes 24 memes, code checks them, and a judge compares every pair; five memes a
  day per page for the first weeks.
- **A song on every Reel**, picked to fit from what is trending: ✅ Approve, 🔁 Other song, 🎵 My song, 🔇 No song.
- **The server from the chat:** the terminal on your tap, behind a guard that blocks keys, root, code changes and the
  cloud account.
- **Keys one after another:** the main key first, the next only when it fails or runs out.
- 1.16.2: an auto-DM stops after a quiet day, and a post Instagram refuses is tried again twice.

## 1.15.0 (9 Dec 2026): everything from the chat

- Make a post, a meme or a GIF Reel on your topic now; change the everyday settings with undo; run, pause or move the
  timed jobs; Vidur's read commands, all by just asking.

## 1.12.0 to 1.14.0 (7 to 8 Dec 2026): memes he runs himself

- A trend radar (Google Trends, YouTube's charts, the news, watched pages), a meme bank of memes that worked on other
  pages, a library of 500 templates mapped by meaning, eight card layouts, and GIF memes as Reels.
- Greetings on festivals and national days from a calendar. Never a joke on a religion, caste or community.

## 1.10.0 and 1.11.0 (7 Dec 2026): new cards, carousels, Reels

- Taller 4:5 cards in four looks, colours taken from each photo, faces found first so no head is cut or covered,
  never the same picture twice, the source on the card. Hooks chosen from research on what grows a news page.
- Carousels of 3 slides when a story has 3 checked facts, and the day's first carousel as a 9:16 Reel.
- The Sunday review ranks hook kinds by sends and saves per 1,000 people reached.

## 1.9.0 to 1.9.2 (6 to 7 Dec 2026): hooks, changes from the chat, a critic

- The big line on the picture is a hook, the small line the fact, and words never sit on a face.
- Change any post by replying to its card; Vidur never says "I can't" (what no tool does is noted for the next update).
- A critic looks at every post before you do, and a weak card is drawn again.

## 1.8: He replies to your YouTube comments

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

## 1.7: Ready for YouTube's 2027 bar, checks that catch problems early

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

## 1.6: E-mails from your Gmail

- **Ask in the chat:** "mail hr@company.com: thank them for the interview". Vidur writes the e-mail in your voice and
  shows it on a card: To, Subject, what is attached, and the whole text.
- **One tap on ✉ Send** sends it from your own Gmail, so it is in your Sent folder and replies come to you. ✖ Skip
  drops it; "make it shorter" gives a new card that replaces the old one. "With my resume" attaches it.
- **Only addresses you typed.** Vidur writes only to addresses in your own message, and the AI has no way to send:
  only your tap does. Anything only you know comes as a [gap] to fill first. At most 20 a day.
- **The jobs list is easier to read:** a blank line between jobs, and the job titles in bold.

## 1.5: Jobs he applies to

- **Applications by e-mail.** When a job ad asks for applications by e-mail, Vidur sends one from your own Gmail: a
  short note written for that job from your career card, with your resume attached. It is in your Sent folder, and
  replies come to you. At most a few a day, one company once in 60 days, never the same job twice, and only for jobs
  the AI rates a good fit. Off until you turn it on and add a Gmail app password.
- **Every other job, ready to apply.** The link, why it fits, a note to paste and two points from your resume to bring
  up, with ✅ Applied and ✖ Skip buttons. Job sites like Indeed and Naukri give no way for a program to apply, so the
  last click there is yours.
- **Your first-choice roles first.** `scout.jobs.priority` puts the roles you want most at the top.
- **The tracker.** `/applied` lists what you applied to in the last two weeks, and the Sunday review counts it.

## 1.4: Cleaner mornings

- **Your own uploads on your channel.** Name your channels in `publish.channel_from`, and each new video or Short of
  theirs goes to your Telegram channel by itself within about an hour: its title and link. The morning brief no
  longer makes a channel post of other channels' top videos.
- **Clip Scout skips what children watch.** Videos YouTube marks as made for kids, cartoons and animated stories are
  left out. The sections are now Podcasts, Comedy (funny videos, roasts, stand-up) and the Open Feed.
- **An easier daily report.** Each channel comes in short blocks: yesterday, the goal (now → at this pace, on pace or
  not), today's work, then Google's late numbers.
- **A shorter brief.** The auto-DM line keeps its counts and any problem; the AI's replies are only in `/autodm NAME`.

## 1.3: Your Telegram channel runs by itself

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

## 1.2: Real pictures, square posts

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

## 1.1: Vidur's own posts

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


## 1.0.0 (5 Dec 2026): the first public release

The core (settings, database, key pool, collectors), the content analyst (ideas with ratings, script packs, hot
alerts, the weekly plan, the daily report), the LinkedIn publisher, the scout, Telegram buttons and the Instagram
auto-DM. Built from 1 Dec 2026; the history before 1.0.0 is in the commits.
