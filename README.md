# Vidur

**A personal AI advisor that lives in your chat app and runs on your own computer or server.**

Vidur is a plugin for Hermes Agent, an open-source assistant, plus its own plain-Python core.
It has four jobs: content analyst, publisher, business advisor and scout.
The name comes from Vidura, the counsellor in the Mahabharata who told the king the truth even when he didn't want to hear it.

*Status, 3 Dec 2026: the core, the Hermes plugin and the content analyst are built and tested: ideas, packs, alerts,
title checks and a weekly plan file. The business advisor, publisher and scout come next.*

## What works today

| Part | What it does |
|---|---|
| Collectors | Read public YouTube data, news, trends and release calendars into one database |
| The watch list | Finds popular creators in your niche by itself; you can add and drop |
| Ideas with ratings | Rates what to make, from numbers you can see, and says honestly whether the ratings were tested |
| The rating check | Tests the ratings on a past month, against a pass mark fixed beforehand |
| Script packs | One brief per idea: the numbers, the headlines with links, your voice card, the task |
| The weekly plan | A file every week (HTML for the phone, Markdown for another AI agent): what worked, when to post, and what to make and post each day, sized to your hours |
| The daily report | Every morning: yesterday on each channel, whether it is on pace for YouTube's earning bar by your goal date and what that needs a day, and today's work |
| Audit, comments, hit rate | One fix per channel; what viewers ask for in the comments (no names kept); whether the ideas you took became videos and hit |

```
python -m vidur check        read your settings and say what's wrong
python -m vidur collect      read every source into the database
python -m vidur ideas        this week's ideas with ratings
python -m vidur pack M11     write the brief for one idea
python -m vidur week         the plan for the next 7 days, as HTML and Markdown
python -m unittest           all tests: no internet, no keys
```

It needs Python 3.11 or newer and one library, PyYAML. Copy `settings/vidur.example.yaml` to `private/vidur.yaml` and fill it in.

## The guides

| Guide | What's inside |
|---|---|
| [docs/architecture.md](docs/architecture.md) | How Vidur works, and why nothing is published without your own command |
| [docs/capabilities.md](docs/capabilities.md) | What each of the four jobs gives you |
| [docs/ideas.md](docs/ideas.md) | The watch list, how a rating is made, the rating check, the script pack, the weekly plan, posting times, the audit, comments |
| [docs/persona.md](docs/persona.md) | Who Vidur is and how he talks |
| [docs/building.md](docs/building.md) | How the code is laid out and tested |
| [docs/roadmap.md](docs/roadmap.md) | What gets built, in order |

## Your accounts and your data

- Vidur runs on your own machine. There is no Vidur server, and the makers receive nothing.
- The YouTube connection is read-only. Vidur cannot upload, edit or delete.
- [Privacy policy](docs/privacy.md) · [Terms of use](docs/terms.md)

## Your own website (needed once, for Google)

Google lets your Google app leave "Testing" only when it has a home page and a privacy policy link.
The `docs/` folder has the pages (`index.md`, `privacy.md`, `terms.md`). Put them online for free with GitHub Pages:

1. Put this repo on GitHub under your account, as a public repo.
2. Go to the repo's **Settings** → **Pages** → **Source: Deploy from a branch**. Pick branch **main**
   and folder **/docs**, then press **Save**.
3. A minute later your site is at `https://<github-user>.github.io/Vidur/`. The privacy policy is at
   `…/Vidur/privacy.html` and the terms are at `…/Vidur/terms.html`.

In the Google app, **Authorized domains** then takes `<github-user>.github.io`.
