---
title: Vidur privacy policy
---

# Vidur privacy policy

*Last updated: 16 December 2026*

Vidur is free, open-source software that **you run yourself**, on your own computer or your own server.
This page explains what it accesses, where that is kept, and how to remove it.

## Who runs Vidur
**You do.** Vidur has no server of its own, no accounts of its own, no analytics and no advertising.
The people who make Vidur never receive your account information, your numbers or your sign-ins.
You connect it through a Google app that you create in your own Google account.

## What Vidur accesses, and why

| Service | Access | Used only to |
|---|---|---|
| YouTube (Google) | "View YouTube Analytics reports for your YouTube content" (read-only) | Read your own channels' numbers: views, watch time, how long people stay, where viewers come from, subscribers gained and lost, impressions and click rate. |
| YouTube (Google) | "View your YouTube account" (read-only) | Know which channel you connected, and show its name. |
| YouTube (Google) | Public data, with an API key | Read what anyone can see: public videos and their view counts, on your channels and on channels you choose to watch. |
| YouTube (Google) | "See, edit, and permanently delete your YouTube videos, ratings, comments and captions" (asked **only if you switch comment replies on**) | Post replies to the comments on your own videos, from your channel; hold abusive comments for your review (they are hidden until you approve them in YouTube Studio); read your own videos' captions when no other transcript exists. Nothing else: it never uploads, edits or deletes a video, and never deletes a comment. |
| Instagram (Meta) | `instagram_basic`, `instagram_manage_insights` | Read your own accounts' posts, comments and numbers (reach, likes, sends, saves). |
| Instagram (Meta) | `instagram_content_publish` | Post on your own accounts the posts, memes and Reels you set Vidur to make. A Reel waits for your tap. |
| Instagram (Meta) | `instagram_manage_comments`, `instagram_manage_messages` | Reply to the comments on your own posts, hide abusive comments, and send the DMs of an auto-DM you started. A reply that would speak for you waits for your tap. |
| LinkedIn | `openid profile w_member_social` | Know who you are, and post on your profile only when you tap Post. It never reads your network or messages. |
| Gmail | An app password you make (sending only) | Send an e-mail only when you tap Send, only to addresses you typed, or a job application where you switched that on. It never reads your mail. |

Without comment replies, Vidur does **not** ask for permission to upload, edit or delete anything on YouTube, and it
cannot. YouTube offers no smaller permission for replying to comments, so the one above is the only way to do it.
Vidur does not read your messages or your earnings.

New connections are added to this page when they are built.

## Where your data is kept
- **On your own machine only.** The sign-in that Google gives after you press "Allow" is stored in your computer's
  own password store, or in a locked file on your own server.
- **Your numbers** are stored in one database file on your own machine.
- **Nothing is shared** with the makers of Vidur or with anyone else.

## AI services
Vidur uses AI services that you choose and set up with your own keys.
- Vidur's own code sends them **public information only**, such as public video titles and news headlines.
- **Numbers read from your YouTube account** are worked out by Vidur's code. To write the one or two lines of advice
  at the top of your own reports (the daily report, the weekly review and the 72-hour check on a new video), the
  report's numbers are sent to the AI service you chose; code then checks that every number in its lines is in your
  report. They are used for nothing else. Free AI services may keep what they are sent, under their own terms.
- **With comment replies on,** the AI service that writes a reply sees the comment's text and what your video says (its
  transcript, captions or a summary). It never sees the commenter's name, and Vidur never stores it. To know what a
  public video says, Vidur may also send its public YouTube link to Google's Gemini, which watches it.
- **Instagram comments and DMs** are handled the same way: the AI that writes a reply sees the comment's text and what
  your post says, never the person's name (their @name is added by code). Pictures of your posts may be sent to an AI
  that sees pictures (Google's Gemini, or NVIDIA's when that is down), to check them before they go out.
- Any new use of your numbers by an AI service will be written on this page first.

## How to remove your data
- **Disconnect** a channel with Vidur's own command. This deletes its sign-in from your machine.
- **Cancel access yourself,** at any time: <https://myaccount.google.com/permissions>
- **Delete everything:** delete Vidur's data folder (the one that holds `vidur.db`).

## YouTube and Google
Vidur uses the YouTube API Services. By using Vidur with YouTube you agree to the
[YouTube Terms of Service](https://www.youtube.com/t/terms). Google's handling of your data is
described in the [Google Privacy Policy](https://policies.google.com/privacy).

Vidur's use of information received from Google APIs follows the
[Google API Services User Data Policy](https://developers.google.com/terms/api-services-user-data-policy),
including the Limited Use requirements.

## Changes and questions
If this policy changes, the new version will be published on this page with a new date. For
questions, open an issue in the Vidur repository on GitHub.
