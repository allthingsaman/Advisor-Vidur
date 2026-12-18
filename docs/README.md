# Vidur documentation

**Vidur is your personal AI advisor on Telegram:** a content analyst, a publisher that runs your Instagram pages and
drafts your LinkedIn posts, a business advisor and analyst, and a scout.
He's named after Vidura, the counsellor in the Mahabharata who told the king the truth even when the king didn't want to hear it.

He's built as a **plugin for Hermes Agent**, a free, open-source assistant that provides chat, memory, timed jobs,
voice notes and a configuration page. Vidur adds the persona, the know-how and the tools.

*Version 1.20.0 (16 Dec 2026): all four jobs are built and run every day on the first owner's own server. The newest:
news posts, carousels, memes and Reels with a song on his Instagram pages, made and posted by Vidur himself; a reply to
every comment on YouTube and Instagram; experiments and learning at night; everything from the chat; and a second
Telegram bot for what needs him. What changed in each version is in [CHANGELOG.md](../CHANGELOG.md); every feature
and command is in [capabilities.md](capabilities.md).*

New here? Read the "In simple words" part of [architecture.md](architecture.md) first.

| Guide | What's inside | For |
|---|---|---|
| [run-your-own.md](run-your-own.md) | **Run your own Vidur, step by step:** a free server (and the alternatives), Hermes, Vidur, then each feature's accounts and keys, and keeping it running | everyone who sets him up |
| [architecture.md](architecture.md) | **How Vidur works:** what he is (a plugin inside Hermes), what Hermes already does and what Vidur adds, the path of a message, of a timed job and of a post, the configuration page, his parts, safety | everyone |
| [capabilities.md](capabilities.md) | **What Vidur can do:** his four jobs (content analyst, publisher, business advisor, scout), what to say to him, format advice for Shorts and long videos, the commands, and what he won't do | everyone |
| [ideas.md](ideas.md) | **How ideas are found and rated:** the watch list, the four parts of a rating, the rating check and its pass mark, the script pack, the title check, the weekly plan, posting times, the audit, comments, the hit rate | everyone |
| [persona.md](persona.md) | **Who Vidur is and how he talks:** the character, the ten rules, the list of machine-made habits he avoids, examples, the three voices, and the persona file itself | everyone |
| [building.md](building.md) | **How the code is written:** the plugin, the folder, tools, the `/post` command, skills, the Vidur tab, the database, tests, laptop → server, open-sourcing | developers, curious users |
| [roadmap.md](roadmap.md) | **What gets built, in order,** with a rough number of chats per step, and ideas for later | everyone |
| [privacy.md](privacy.md) · [terms.md](terms.md) | The privacy policy and terms of use for the Google app you make for your own Vidur | everyone |

The owner's own setup notes (the server, the keys, the first sign-ins) and the planning history are kept outside this repo.

## Vidur in one minute

![How Vidur works: you and his alerts bot on Telegram; your own server running Hermes, the Vidur plugin and his core with its timed jobs; what he reads, where he posts and replies, and the free AI models he thinks with](images/how-it-works.png)

- **Your message goes straight to Hermes.** Hermes reads Vidur's persona and skills, uses his tools, and replies as Vidur.
- **The AI never publishes.** Posts go out by code: at their time (Instagram, after a preview you can skip) or only on
  your tap (LinkedIn, e-mails, Reels, a reply that speaks for you).
- **Keys stay on your server,** in Hermes' own key file; `scripts/send-keys.py` copies them there without showing them.
- **Cost: ₹0.** A free server, free data and free AI.
