---
title: Vidur privacy policy
---

# Vidur privacy policy

*Last updated: 6 December 2026*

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

Without comment replies, Vidur does **not** ask for permission to upload, edit or delete anything on YouTube, and it
cannot. YouTube offers no smaller permission for replying to comments, so the one above is the only way to do it.
Vidur does not read your messages or your earnings.

Other connections will be added to this page when they are built.

## Where your data is kept
- **On your own machine only.** The sign-in that Google gives after you press "Allow" is stored in your computer's
  own password store, or in a locked file on your own server.
- **Your numbers** are stored in one database file on your own machine.
- **Nothing is shared** with the makers of Vidur or with anyone else.

## AI services
Vidur uses AI services that you choose and set up with your own keys.
- Vidur's own code sends them **public information only**, such as public video titles and news headlines.
- **Numbers read from your YouTube account are not sent to an AI service.** Vidur's code works with them and shows them to you.
- **With comment replies on,** the AI service that writes a reply sees the comment's text and what your video says (its
  transcript, captions or a summary). It never sees the commenter's name, and Vidur never stores it. To know what a
  public video says, Vidur may also send its public YouTube link to Google's Gemini, which watches it.
- If a later version offers to let an AI service see those numbers, it will be a switch that is off until you turn it on,
  and this page will say so first.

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
