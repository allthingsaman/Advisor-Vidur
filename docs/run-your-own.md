# Run your own Vidur, step by step

*Written in December 2026. Websites change their buttons now and then. If a screen looks different, look for the
same words nearby.*

This guide takes you from nothing to your own Vidur answering you on Telegram, and then adds each feature you want,
one at a time. Go in order. Every part says how long it takes and whether you need it.

## Before you start

### What Vidur is made of

Vidur isn't one program you download. He is four things working together:

| Part | What it is | Where it lives |
|---|---|---|
| **A server** | A computer that stays on day and night | A free cloud server, or a spare computer at home |
| **Hermes Agent** | A free, open-source assistant. It gives the chat, memory, voice notes, timed jobs and a settings page | On the server. You **install** it |
| **Vidur** | This repo: a plugin for Hermes, plus his own Python code and 16 timed jobs | On the server. You **deploy** it from your computer |
| **Your accounts** | Telegram, free AI keys, and the apps that let him read YouTube and post on Instagram and LinkedIn | On each website. You make them once, and their keys go to the server |

```
 Your computer ──── SSH (a secure terminal link) ────►  Server (Linux, no screen needed)
 you deploy Vidur from here                             Hermes + Vidur run here, 24/7
                                                              │
                                                              ▼
                                                      your Telegram bot
```

### Four words used below

| Word | What it means |
|---|---|
| **Terminal** | The window where you type commands (Terminal on Linux and macOS; Ubuntu in WSL on Windows) |
| **SSH** | A safe way to type commands on another computer from your own terminal |
| **sudo** | "Run this as the admin". It asks for your password. Only the blocks marked as admin need it |
| **Key** | A long secret code a website gives you, so a program can use your account. Treat it like a password |

### How long it takes

| Part | Time | Needed? |
|---|---|---|
| 1. A server | 30 minutes, plus waiting (on Oracle, minutes to days) | Yes |
| 2. Your computer ready | 15 minutes | Yes |
| 3. Hermes on the server | 30 minutes | Yes |
| 4. Telegram, the AI keys and Hermes' settings | 45 minutes | Yes |
| 5. Vidur on the server | 30–45 minutes | Yes |
| 6. Features, one by one | 10–30 minutes each | Only the ones you want |
| 7. Keeping it running | A few minutes a week | Yes |

**Cost:** ₹0 if you use a free server and the free AI plans. Some options in Part 1 cost a little money, and they say
so plainly.

### Which accounts each feature needs

You can stop after Part 5 with a working chat, and add features later.

| Feature | You need |
|---|---|
| The chat on Telegram, voice notes, reminders | Part 5 only |
| Video ideas, the morning brief, the daily report, the weekly plan | A YouTube API key (6.1) |
| Your private YouTube numbers (watch time, where viewers come from) | A Google sign-in app (6.3) |
| Replies to comments on your YouTube videos | The same Google app, with the reply permission (6.3) |
| Instagram news posts, memes, Reels, auto-DMs, comment replies | A Meta app, a picture repo and your own website (6.2, 6.4) |
| LinkedIn posts (only on your tap) | A LinkedIn app (6.5) |
| Web search for posts and auto-DM answers | A Tavily key (6.6) |
| Film and series pictures on posts | A TMDB key (6.7) |
| E-mails and job applications from your Gmail | A Gmail app password (6.8) |
| More job listings | An Adzuna key (6.9) |
| AI-drawn pictures for some memes | A Cloudflare key (6.10) |
| Posts on your Telegram channel | Your bot as the channel's admin (6.11) |

### Three rules for keys

1. **Never paste a key into a chat**, an AI tool, an issue or a screenshot.
2. Keep every key in **one file on your computer** (Part 2), one per line, like `NAME=value`.
3. Keys go to the server with `scripts/send-keys.py`. It prints only the key names, never the keys.

### Using an AI coding assistant

If you use an AI coding assistant in a terminal (Claude Code or similar), it can run Parts 3 and 5 for you over the
SSH link while you watch and approve each step. You still do the steps in a browser yourself (making accounts and
apps), and you type the `sudo` (admin) commands yourself. Never give it your keys: it only needs the key file's path.

---

## Part 1: get a server

### What the server must have

| | Needed | Better |
|---|---|---|
| **System** | Linux. Ubuntu 24.04 is the one tested | Ubuntu 24.04 |
| **Processor** | ARM or Intel/AMD, 1 core | 2 cores |
| **Memory** | 2 GB (Hermes and Vidur use about 1.3 GB) | 4 GB or more |
| **Disk** | 20 GB free | 50 GB |
| **Always on** | Yes. The timed jobs run day and night | |
| **Open ports** | **None.** Vidur fetches his Telegram messages himself, so nothing needs to reach the server | |

Pick **one** of the options below. They are in order, best first.

### Option A: Oracle's free server (best, ₹0 for good)

Oracle Cloud's "Always Free" plan gives a server with **2 ARM cores and 12 GB of memory**, free with no end date.
That's more than Vidur needs.

**The catch:** in busy regions, Oracle often answers **"Out of capacity"** when you click Create. Many people never
get one on the first day. The tips below help, and Options B to E are there if it doesn't work out.

**A1. Make the account (20 minutes)**
1. Open Oracle Cloud's free tier page and click **Start for free**.
2. Use a **Visa or Mastercard credit card**. RuPay, prepaid, virtual and most debit cards fail. Turn on international
   and online payments in your bank's app. Turn off any VPN.
3. **Home region: choose with care. It can never be changed, and free servers only work in your home region.**
   A less popular region near you has free machines more often. (In India, guides say Hyderabad is easier than Mumbai.)
4. Oracle places a small check on the card and gives it back. **It doesn't charge you.**
5. **Make only one account.** Oracle blocks people who make several.

**A2. Keep it free (5 minutes, once)**
- **Never click "Upgrade" or "Upgrade to Pay As You Go".** On a Free Tier account, nothing can be charged. Upgrading
  is the only way a cost can ever appear.
- **Billing & Cost Management → Budgets → Create Budget**: amount **1**, alert on **Actual spend**, your email. It
  only warns you if anything ever costs money.
- The first 30 days come with trial credit. Ignore it: anything you make with it is deleted when the trial ends.

**A3. Make an SSH key on your computer (2 minutes)**

The server has no password. It opens only for a key file on your computer. In your computer's terminal:
```
ssh-keygen -t ed25519 -f ~/.ssh/vidur_server -C vidur-server
cat ~/.ssh/vidur_server.pub
```
Press Enter twice when it asks for a passphrase. The second line prints one line starting with `ssh-ed25519`: that's
the public half, safe to give Oracle. **Never share the file without `.pub`.** Anyone who has that file can open your
server, so keep your one backup copy offline (a USB stick), never in e-mail, a chat or a shared cloud folder. Lose it
and you can't open the server again.

**A4. Make the network first (5 minutes)**

If you let the server form make its own network, the "public address" switch can stay greyed out, and a server
without a public address can't be reached.
1. Menu (☰) → **Networking** → **Virtual cloud networks** → **Start VCN Wizard**.
2. **Create VCN with Internet Connectivity**, name it `vidur-net`, leave the rest → **Next** → **Create**.

**A5. Create the server (10 minutes)**

Menu (☰) → **Compute** → **Instances** → **Create instance**, then:

| Setting | Choose | Check |
|---|---|---|
| Name | `vidur` | |
| Image | **Canonical Ubuntu 24.04** (not "Minimal") | |
| Shape | **Ampere → VM.Standard.A1.Flex**, **2 OCPUs, 12 GB** | It says **"Always Free-eligible"** |
| Networking | **Select existing virtual cloud network** → `vidur-net` → the **public** subnet; turn on **Automatically assign public IPv4 address** | The review says **Public IPv4 address: Yes** |
| SSH keys | **Paste public key**: the `ssh-ed25519 …` line from A3 | Never "No SSH keys" |
| Boot volume | The default (about 50 GB) | The free total is 200 GB |

Click **Create**. When the status turns **Running**, copy the **Public IP address**.

**A6. If it says "Out of capacity"**

Nothing is wrong with your form: every free machine in your region is taken right now.
- **Try 1 OCPU and 6 GB.** That's enough for Vidur.
- **Try again at quiet hours** (late night, early morning) over a few days.
- **Let the retry script wait for you:** [tools/oracle-free-server/](../tools/oracle-free-server/) in this repo asks
  Oracle for the free server every two minutes and stops the moment it gets one (ours came after 107 tries, about
  three and a half hours). Its README walks you through it. It only ever asks for one server of the free size, and
  refuses anything bigger. It needs an Oracle API key, and that key can do anything in your Oracle account: keep it
  on your own computer, and delete it (Profile → User settings → Tokens and keys) the moment you have the server.
  Don't use retry scripts from elsewhere unless you can read their code.
- **Never raise the size** to get past the error. Above 2 cores and 12 GB isn't free.
- **Never upgrade the account** to get past it.
- While you wait, run Vidur on Option B or C, and move him later (Part 7.4).

**A7. Oracle's idle rule**

Oracle may take back a free server that looks unused for 7 days: CPU, network **and** memory all under 20%. Vidur
works in short bursts, so it can happen. A backup doesn't stop it, but it means nothing is lost: keep the weekly
backup on (Part 7.2), and if it ever happens, a new server and Part 7.4 bring him back with all his data.

### Option B: a computer at home (₹0, plus a little electricity)

An old laptop, a desktop, a mini PC or a Raspberry Pi 5 with 8 GB works well, as long as it stays on.
1. Install **Ubuntu 24.04** (Server or Desktop). On a Raspberry Pi, use Ubuntu for Raspberry Pi.
2. Turn on SSH: `sudo apt-get install -y openssh-server`.
3. Make it never sleep: in Ubuntu's settings, set "Automatic suspend" to off. A laptop can stay plugged in with the
   lid closed if you set "lid close: do nothing" (in `/etc/systemd/logind.conf`, `HandleLidSwitch=ignore`).
4. Put your public key from A3 on it: `ssh-copy-id -i ~/.ssh/vidur_server.pub yourname@<its address on your Wi-Fi>`.
5. To reach it from outside your home, use a free private-network app like Tailscale. **Don't open ports on your
   router.** Vidur doesn't need any.

You still need the SSH key from A3: make it on the computer you deploy from.

Everything else in this guide is the same. Where it says `ubuntu@…`, use your own user name.

### Option C: your own laptop (₹0, for trying it out)

Vidur runs on any Linux laptop, or on Windows inside WSL (Ubuntu). It works fine for a test, but **the timed jobs
stop whenever the laptop sleeps**, so posts and the morning brief get missed. Use it to try Vidur, then move to A,
B or D. The laptop is then both "your computer" and "the server": turn on SSH as in Option B (steps 2 and 4), and
in 2.3 use `HostName localhost`.

### Option D: free credit on another cloud (₹0 for a few months)

Other big clouds give new accounts a free credit or a tiny free server. They are good as a **bridge** while you wait
for Oracle, not as a forever home:

| Cloud | What new accounts get (December 2026) | For Vidur |
|---|---|---|
| **Google Cloud** | $300 credit for 90 days; also one always-free e2-micro in three US regions | The credit runs a 4 GB server for 3 months. The free e2-micro has about 1 GB of memory: too small |
| **AWS** | Up to $200 credit on the Free plan, for up to 6 months | Enough for a small 2–4 GB server for months. At the end of the Free plan, the account is closed unless you upgrade |
| **Microsoft Azure** | A credit for the first month, plus some small servers free for 12 months | The free small server has 1 GB: too small without extra swap |

**Read each offer's terms before you start.** These clouds can bill your card once the credit runs out or if you
make something outside the offer. Set a budget alert on day one, and move Vidur before the credit ends.

### Option E: a small paid server (about ₹400–800 a month)

If you'd rather not wait or keep a computer on: any provider's small server with **2 cores and 4 GB** and
Ubuntu 24.04 works. ARM servers are usually the cheapest. Check the monthly price and that the price includes the
public address. Make the SSH key as in A3 and paste its `.pub` line where the provider asks for an SSH key.

---

## Part 2: get your computer ready (15 minutes)

You deploy Vidur from your own computer (Linux, macOS, or Windows with WSL).

**2.1 What it needs:** `git`, `python3` (3.11 or newer: check with `python3 --version`), `rsync`, `ssh` and the
PyYAML library. Install PyYAML the way your system likes:

| System | Command |
|---|---|
| Ubuntu, Debian, WSL | `sudo apt-get install -y git rsync python3-yaml` |
| Fedora | `sudo dnf install -y git rsync python3-pyyaml` |
| macOS | `python3 -m pip install --user pyyaml` |

Then get Vidur and run his tests:
```
git clone https://github.com/allthingsaman/Advisor-Vidur.git Vidur
cd Vidur
python3 -m unittest -q          # all tests, no internet or keys needed: it should end with OK
```

**2.2 Your key file.** Make one text file for all your keys, outside the repo, for example `~/vidur-keys.env`.
Lock it so only you can read it, and tell Vidur's scripts where it is:
```
touch ~/vidur-keys.env && chmod 600 ~/vidur-keys.env
echo 'export VIDUR_KEYS_FILE=~/vidur-keys.env' >> ~/.bashrc
```

**2.3 A short name for the server.** Add this to `~/.ssh/config` on your computer (make the file if it isn't there):
```
Host vidur
    HostName <your server's public IP or address>
    User ubuntu
    IdentityFile ~/.ssh/vidur_server
```
Now `ssh vidur` opens the server. Every script in this repo uses the name `vidur`. If you pick another name, set
`export VIDUR_HOST=<that name>` in `~/.bashrc` too. Open a new terminal so both lines take effect.
**On macOS** the file is `~/.zshrc`, not `~/.bashrc`.

---

## Part 3: install Hermes on the server (30 minutes)

**3.1 The first login, and one admin block.** Log in:
```
ssh vidur
```
Type `yes` the first time. You're on the server when the line looks like `ubuntu@vidur:~$`. Paste this one block:
```
sudo apt-get update && sudo apt-get -y upgrade && sudo apt-get install -y git curl rsync libatomic1 python3-venv python3-yaml && sudo loginctl enable-linger $USER
```
It updates the system, adds the small tools Hermes and Vidur need, and lets your programs keep running after you log
out. If a purple box asks which services to restart, press Enter: it's safe. If it ends with "System restart required", run
`sudo reboot`, wait a minute and log in again.

**Don't** turn on a firewall (`ufw`) on an Oracle server: Oracle warns it can stop the server from starting. **Don't**
open any ports.

**3.2 Install Hermes.** Still on the server:
```
curl -fsSL https://hermes-agent.nousresearch.com/install.sh -o hermes-install.sh
less hermes-install.sh           # read it first (q to quit)
bash hermes-install.sh --skip-browser --skip-computer-use --non-interactive
source ~/.bashrc
hermes --version && hermes doctor
hermes pm install --extra telegram
```
The installer needs no admin rights: it puts Hermes and its own Python in your home folder. Skipping the browser and
"computer use" parts saves memory. If the page asks "Help improve Hermes?", **No thanks** keeps usage data off.

---

## Part 4: Telegram, the AI keys and Hermes' settings (45 minutes)

Put each key in your key file as you get it.

**4.1 Your Telegram bot (required).** Make a **new** bot just for Vidur. One bot can't be run by two programs.
1. In Telegram, open **@BotFather** (blue tick) → `/newbot` → name `Vidur` → a username ending in `bot`.
2. It replies with a token. Add `TELEGRAM_BOT_TOKEN=<the token>` to your key file.
3. Give the bot a profile photo (`/setuserpic`). Vidur puts that photo on his picture cards as his mark.
4. Open your new bot and press **Start**.
5. Find your own user number: open **@userinfobot**, press Start, and it replies with your Id. Add two lines:
   `TELEGRAM_ALLOWED_USERS=<your Id>` and `TELEGRAM_HOME_CHANNEL=<your Id>`. Only you can talk to Vidur, and
   strangers get no reply.

**4.2 A second bot for alerts (recommended).** Vidur's alerts bot speaks only when something needs you: a failure, a
decision, a reply that would speak for you. Make one more bot the same way, press **Start** on it, and add
`TELEGRAM_BOT_TOKEN_FOR_ALERT=<its token>`.

**4.3 The free AI keys.** None needs a card. Vidur uses each for a different kind of job.

| Service | Used for | How to get it | Key line |
|---|---|---|---|
| **Google Gemini** (required) | Memes, judging, checking facts, reading videos, looking at pictures | Google AI Studio → **Get API key** → Create | `GEMINI_API_KEY=…` |
| **Groq** (required) | Plain writing jobs, and turning your voice notes into text | console.groq.com → **API Keys** → Create | `GROQ_API_KEY=…` |
| **NVIDIA** (required) | The chat's main brain, a spare for looking at pictures | build.nvidia.com → sign in → profile → **API Keys** → Generate (starts with `nvapi-`) | `NVIDIA_API_KEY=…` |
| OpenRouter (optional) | A backup for the chat | openrouter.ai → Settings → Privacy: allow free models → **Keys** → Create | `OPENROUTER_API_KEY=…` |

- **When a free limit runs out, that job waits:** no meme or reply goes out until the limit comes back (most come
  back the next day), and the alerts bot tells you once. Free plans also change; if a service drops its free plan,
  the jobs that use it stop until you add another key.
- **Gemini's free plan gives each key about 20 calls a day per model.** One key is enough to start; Vidur rests a key
  when it runs out and picks the next one if you have it (`GEMINI_API_KEY_2`, `_3` …). Don't make extra accounts to
  get more free use: that breaks the services' terms.
- NVIDIA's terms say its free API is for trying things and that it may learn from what you send. Vidur sends it only
  public information.

**4.4 Send the keys to the server.** On your computer, in the `Vidur` folder:
```
python3 scripts/send-keys.py TELEGRAM_BOT_TOKEN TELEGRAM_ALLOWED_USERS TELEGRAM_HOME_CHANNEL TELEGRAM_BOT_TOKEN_FOR_ALERT GEMINI_API_KEY GROQ_API_KEY NVIDIA_API_KEY
```
It writes them into `~/.hermes/.env` on the server, locked, and prints only the names. Add `--dry-run` first to see
which names it would send. Run it again whenever you add or change a key (name only the new ones).

**4.5 Hermes' settings.** On the server, open Hermes' settings file with `nano ~/.hermes/config.yaml` (in nano,
Ctrl+W finds a word; Ctrl+O then Enter saves; Ctrl+X closes). For each block below, find the line that starts with
the same name at the very left (like `model:` or `timezone:`) and change it to what's shown. **Don't paste a second
copy of a name that's already there.** If a name isn't in the file at all, add its block at the end. Lines starting
with `#` are only notes.
```yaml
model:                          # the chat's main brain
  provider: nvidia
  default: nvidia/nemotron-3.5-super-vl-120b-a12b
fallback_providers:             # used in order when the main one fails
  - {provider: gemini, model: gemini-3.5-flash}
  - {provider: openrouter, model: google/gemma-4-31b-it:free}    # only if you made an OpenRouter key
stt: {enabled: true, provider: groq, language: ""}   # voice notes; "" means any language
timezone: Asia/Kolkata          # your own time zone
memory: {write_approval: true}  # he asks before remembering something
skills: {write_approval: true}
unauthorized_dm_behavior: ignore   # strangers get no reply at all
platform_toolsets:
  cli: [hermes-cli, vidur]
  telegram: [clarify, cronjob, memory, session_search, skills, todo, tts, vidur, vision, web]
```
Free models come and go. If a model name stops working, `hermes fallback list` shows what's set, and NVIDIA's and
Google's model pages show what's free today.

**4.6 Start Hermes for good.**
```
hermes gateway install && hermes gateway start && hermes gateway status
```
It now runs day and night and comes back after a restart. Send your bot **"hi"**: you should get an answer. (It
answers as plain Hermes until Part 5.)

**4.7 The settings page (needed: `deploy.sh` restarts it).** Hermes has a settings page, and Vidur adds his own tab to it. It
stays private: it listens only inside the server, and you reach it through the SSH link. On the server, make it a
service that starts by itself:
```
mkdir -p ~/.config/systemd/user
cat > ~/.config/systemd/user/hermes-dashboard.service <<EOF
[Unit]
Description=Hermes settings page (127.0.0.1:9119, reached through SSH)
After=network-online.target

[Service]
ExecStart=$HOME/.local/bin/hermes dashboard --host 127.0.0.1 --port 9119 --no-open --skip-build
Restart=on-failure
RestartSec=10

[Install]
WantedBy=default.target
EOF
systemctl --user daemon-reload && systemctl --user enable --now hermes-dashboard
```
To open it: on your computer run `ssh -L 9119:localhost:9119 vidur`, then open `http://localhost:9119` in your
browser. Vidur's tab is at `http://localhost:9119/vidur`. Keep that terminal open while you use the page.

---

## Part 5: Vidur on the server (30–45 minutes)

**5.1 Your settings.** On your computer, in the `Vidur` folder:
```
mkdir -p private && cp settings/vidur.example.yaml private/vidur.yaml
```
Open `private/vidur.yaml` and fill in the top part: your name (`owner`), your time zone and sleep hours (`hours`),
your goals, and your YouTube channels (`content.channels`: each channel's name, its handle like `@yourchannel`, its
niche, and a few searches). The example people and channels in it are made up. The parts lower down have good
defaults. Then check it:
```
python3 -m vidur check
```
It says what's missing or wrong, in plain words. `private/` is never sent to git.

**Each channel's short name** is its name in small letters with the spaces taken out: "Riya Cooks" becomes
`riyacooks`. Instagram settings and sign-ins use that short name.

**5.2 His persona.** Vidur's character is the block in section 9 of `docs/persona.md`. The example there is a made-up
creator. Make it yours:
```
cp docs/persona.md private/persona.md
```
Then change section 9 of `private/persona.md`: your name, how blunt he should be, your channels. Keep its rules.
Don't put made-up facts in its examples: he can repeat an example as if it were true.

**5.3 The picture tools (once).** Vidur draws his picture cards and Reels with Pillow, OpenCV and ffmpeg, in a small
Python of his own. On the server:
```
mkdir -p ~/.hermes/vidur/models
python3 -m venv ~/.hermes/vidur/venv
~/.hermes/vidur/venv/bin/pip install pillow opencv-python-headless numpy imageio-ffmpeg
curl -fL -o ~/.hermes/vidur/models/face_detection_yunet_2023mar.onnx \
  https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx
```
The last file is OpenCV's free face finder. It keeps words and crops off people's faces.

Only for the repo watch (new GitHub repos for your projects): a small text reader in a Python of its own, 272 MB.
```
python3 -m venv ~/.hermes/vidur/venv-ocr
~/.hermes/vidur/venv-ocr/bin/pip install rapidocr onnxruntime opencv-python-headless
```
Write one card per project in `private/cards/projects/` (`clipkaro.md` and so on; the names are in `CARDS` in
`vidur/scout/repos.py`): a "State:" line, then "Has today", "Tried or looked at, and rejected", "Still needs", "Can't use"
and "Looks useful but isn't", and `machines.md` with your computers. Then in `vidur.yaml`:
```
scout:
  repos:
    on: true
    pages: [a_page_that_posts_repos]     # its Instagram name; [] for GitHub's trending list alone
    log_only: true                       # false once you have read `python -m vidur repos log`
```

**5.4 Send your settings, then deploy.** On your computer:
```
ssh vidur 'mkdir -p ~/.hermes/vidur ~/.hermes/plugins ~/.hermes/scripts'
scp private/vidur.yaml vidur:.hermes/vidur/vidur.yaml
scripts/deploy.sh
```
`deploy.sh` runs the tests, copies the plugin, the timed-job scripts, your cards and your persona to the server, and
checks that Vidur loads there. It never touches the rest of his data.

**From now on, the server's copy of the settings is the real one.** Vidur changes it himself when you ask in the chat
("4 posts a day on this page"). To change it yourself, use the Vidur tab (4.7) → Settings file, or
`ssh -t vidur nano ~/.hermes/vidur/vidur.yaml`. Don't copy `private/vidur.yaml` over it again: that would undo the
changes made from the chat.

**5.5 Switch the plugin on, and Vidur's Hermes settings.** On the server:
```
hermes plugins enable vidur
```
Then on your computer:
```
scripts/hermes-control.sh --dry-run     # shows what it would change
scripts/hermes-control.sh               # the chat's terminal and file tools, each command only on your tap
scripts/hermes-tools.sh                 # keeps every Vidur tool in front of the AI
```
`hermes-control.sh` lets you run things on the server from Telegram, but **each command runs only after you tap to
approve it**, and Vidur's guard blocks keys, admin commands and code changes even then. Skip it if you don't want
that. It needs the one-line `telegram: [ … ]` list from 4.5. With it on, **your Telegram account becomes a key to
your server:** turn on Telegram's two-step verification (Settings → Privacy and Security → Two-Step Verification) and
never share your bot's token.

**5.6 The timed jobs (once).** These run Vidur's work by the clock. Paste this on the server. Change
`Asia/Kolkata` to your time zone if it differs:
```
add() { ~/.local/bin/hermes cron create "$1" --name "$2" --script "$3" --no-agent --deliver telegram \
        --no-wrap-response --interpreter /usr/bin/python3 --timezone Asia/Kolkata --catch-up off; }
add "40 6-21 * * *"  vidur-collect    vidur_collect.py      # read YouTube, news and trends, hourly
add "0 7 * * *"      vidur-brief      vidur_brief.py        # the morning brief
add "0 9 * * *"      vidur-daily      vidur_daily.py        # the daily report
add "0 14,20 * * *"  vidur-alerts     vidur_alerts.py       # hot topics
add "0 19 * * 6"     vidur-week       vidur_week.py         # Saturday: the weekly plan
add "0 10 * * 0"     vidur-review     vidur_review.py       # Sunday: the weekly review
add "30 6 * * *"     vidur-health     vidur_health.py       # health check (silent when all is well)
add "20 12 * * *"    vidur-videocheck vidur_videocheck.py   # each new video, 72 hours later
add "*/15 6-22 * * *" vidur-scout     vidur_scout.py        # clips, news and jobs
add "*/5 * * * *"    vidur-publish    vidur_publish.py      # LinkedIn and channel posts at their time
add "*/5 8-21 * * *" vidur-social     vidur_social.py       # Instagram news posts
add "*/10 7-23 * * *" vidur-memes     vidur_memes.py        # trends, memes and Reels
add "10,30,50 3-5,13,20 * * *" vidur-repos vidur_repos.py   # the repo watch: collects, judges at night
add "0 1,8 * * *"    vidur-night      vidur_night.py        # 1 AM learning, 8 AM report
add "*/5 * * * *"    vidur-autodm     vidur_autodm.py       # auto-DMs on a reel
add "*/10 * * * *"   vidur-ytreplies  vidur_ytreplies.py    # YouTube comment replies
add "* * * * *"      vidur-important  vidur_important.py    # the alerts bot
hermes cron list | grep Name
```
A job whose feature isn't set up yet has nothing to do: the Instagram jobs wait for Instagram, the replies wait for
the reply permission, and so on. If one keeps sending you a message about a missing setup, ask Vidur "pause the
<job> job", or on the server find its ID with `hermes cron list` and run `hermes cron pause <ID>`.

**5.7 Restart and say hello.** On your computer:
```
scripts/deploy.sh --restart
```
Then send your bot **"Hi Vidur, apna intro do"** (or in English). He should answer as Vidur. Send a voice note too.
Try `/brief` once your channels are in the settings and a YouTube key is in (6.1).

**You now have a working Vidur.** Everything below is optional. Add the features you want.

---

## Part 6: features, one by one

After adding any key: put it in your key file, then send it with `python3 scripts/send-keys.py <NAME>` (Part 4.4).
Where a step says "in your settings", change the server's copy (5.4): the Vidur tab, or
`ssh -t vidur nano ~/.hermes/vidur/vidur.yaml`.

### 6.1 YouTube data: ideas, briefs and reports (10 minutes)

1. Open the Google Cloud console and sign in. Top bar → project list → **New project** → name it `Vidur` → Create.
   Make sure `Vidur` is selected.
2. Search **YouTube Data API v3** → **Enable**.
3. **APIs & Services → Credentials → Create credentials → API key**. Then click the key → **API restrictions →
   Restrict key** → tick **YouTube Data API v3** → Save.
4. Add `YOUTUBE_API_KEY=…` and send it.

It reads only public data: it can't change anything on your channels. Google gives each project 10,000 free points a
day, and Vidur keeps well inside that.

### 6.2 Your own small website (15 minutes; needed for 6.3 and 6.4)

Google and Meta want a home page and a privacy policy before your apps work for good, and Meta's Instagram sign-in
needs an `https` address to return to. GitHub Pages gives you one free:
1. Fork this repo on GitHub (or push your copy there).
2. In your copy: **Settings → Pages** → branch **main**, folder **/docs** → Save.
3. After a minute your site is at `https://<your-github-name>.github.io/<repo-name>/`. The pages
   `privacy.html` and `terms.html` come from `docs/privacy.md` and `docs/terms.md`: put your name and contact
   e-mail in them first.
4. Everything in `docs/` is public. Keep your own files (persona, cards, settings) in `private/`, which git never
   sends.

### 6.3 Google sign-in: private YouTube numbers and comment replies (20 minutes)

The API key from 6.1 reads only what everyone can see. Watch time, viewer sources and replying to comments need you to
sign in as the channel's owner, through a small app of your own. Three words on Google's pages: a **scope** is one
permission the app asks for; **publishing** the app means it stops being a 7-day test; the **client ID and secret**
are the app's own key.
1. In the same `Vidur` project, **APIs & Services → Library**, enable: **YouTube Analytics API**, **YouTube Data API
   v3** and **YouTube Reporting API**.
2. **Google Auth Platform → Get started**: app name `Vidur`, your e-mail, audience **External**, contact e-mail →
   Create. On **Branding**: home page = your site from 6.2, privacy policy = `…/privacy.html`, terms = `…/terms.html`,
   authorized domain = `<your-github-name>.github.io`. No logo (a logo makes Google review the app).
3. **Data Access → Add or remove scopes**, tick:
   - `.../auth/yt-analytics.readonly` and `.../auth/youtube.readonly` (read your numbers);
   - `.../auth/youtube.force-ssl` only if you want **comment replies**. Vidur uses it only to post replies, hide
     abusive comments and read captions. His code never uploads, edits or deletes a video.
   Don't tick anything with "upload" or "monetary".
4. **Audience → Publish app** → the status becomes **In production**. (In "Testing", Google ends every sign-in after
   7 days.) You don't need Google's verification for your own use.
5. **Clients → Create client** → type **Desktop app**, name `Vidur` → copy the **Client ID** and **Client secret**
   (the secret is shown once). Add `GOOGLE_OAUTH_CLIENT_ID=…` and `GOOGLE_OAUTH_CLIENT_SECRET=…`, and send them.
6. Sign in each channel. On your computer:
   ```
   scripts/connect-youtube.sh
   ```
   For each channel a fresh browser window opens (Chrome or Chromium). Pick the account and the channel. At "Google
   hasn't verified this app", press **Advanced → Go to Vidur**: it's your own app. Tick every box → **Allow**. Check
   with `scripts/connect-youtube.sh status`.
7. For comment replies, set `youtube_replies: on: true` in the settings (or tell Vidur "turn on YouTube replies").

To take the permission back any time: your Google account → Security → Third-party connections → Vidur → Remove.

### 6.4 Instagram: posts, memes, Reels, auto-DMs and comment replies (45 minutes)

Vidur posts on Instagram through Meta's official API. This is the longest setup, done once.

**Read this first.** Once Instagram is set up, Vidur posts **by himself, under your name**: news posts after a preview
you can skip, memes and Reels at their times, replies and auto-DMs when you start them. His checks catch most
mistakes, but an AI can still get something wrong, and Instagram may limit an account that it thinks acts like a
bot. **Start gently:** for the first week keep `memes: on: false`, watch each news post's preview on Telegram, and
turn more on as you trust it.

**a. Each Instagram account becomes Professional (free).** Instagram app → Settings → Account type and tools →
Switch to professional account → **Creator** (or Business).

**b. A Meta app.**
1. On Meta for Developers: **My Apps → Create app** → the use case **"Manage messaging & content on Instagram"** →
   name it `Vidur`. If it asks for a business portfolio, make or pick one.
2. **Use cases → Customize** (next to the Instagram use case) → **API setup with Unified login** → **1. Configure
   your app** → **Create new configuration**. Keep the defaults (system-user token, expiration **Never**).
   - Permissions: make sure the configuration includes `instagram_basic`, `instagram_content_publish`,
     `instagram_manage_comments`, `instagram_manage_messages` and `instagram_manage_insights` (the last one gives
     reach and views).
   - **Redirect URL** (the address Meta sends you back to after you press Allow): your site from 6.2 plus `vidur/`,
     like `https://<your-github-name>.github.io/<repo-name>/vidur/`.
     No page needs to exist there: after the sign-in, the browser shows "404" and the address bar holds a one-time
     code, which you copy back.
   - Copy the **Login URL** it shows into your settings as `instagram: login_url: "…"`.
3. **2. Generate access tokens → Add account**: add each Instagram account as an **Instagram Tester**, then accept
   the invite while logged in as that account: on the website, instagram.com → Settings → Website permissions → Apps
   and websites → **Tester invites** → Accept; in the app, Settings → Website permissions → Apps and websites →
   Tester invites. The invite is easy to miss, and nothing works until it's accepted. Don't press "Generate token": Vidur makes his own.
4. **App settings → Basic**: copy the **App ID** and **App secret**. Add `INSTAGRAM_APP_ID=…` and
   `INSTAGRAM_APP_SECRET=…`, and send them. Fill the **Privacy Policy URL** with your site's `privacy.html`.
5. The app can stay in "Development" mode for your own accounts. **If Meta asks for a payment, stop.** None is needed.

**c. A picture repo.** Instagram takes a picture only from a public web address. Vidur puts each card in an empty
public GitHub repo of yours, and keeps only the last 7 days there. **Anyone can see that repo,** including a card
before its post goes out, so never use it for anything else.
1. On GitHub, make a new **public, empty** repo, like `vidur-media`.
2. On your computer: `scripts/media-key.sh`. It makes a key on the server and prints its public half.
3. In the new repo: **Settings → Deploy keys → Add deploy key** → paste it → tick **Allow write access** → Add. This
   key can write to this one repo and nothing else.
4. In your settings, under `instagram:`:
   ```yaml
   media:
     repo: "git@github.com:<your-github-name>/vidur-media.git"
     url: "https://raw.githubusercontent.com/<your-github-name>/vidur-media/main/"
   ```

**d. Sign in each Instagram account.** On your computer, with the channel's short name from 5.1:
```
scripts/connect-instagram.sh <short name>
scripts/connect-instagram.sh status
```
Open the address it prints, log in as that Instagram account, press **Allow**, and paste the whole address from the
browser's bar (the "404" page) back into the terminal. The pass stays only on the server.

**e. What Vidur posts, and when.** Add these under `instagram:` in your settings. Use your channels' short names:
```yaml
posts:                        # news posts from checked stories, previewed on Telegram an hour before
  preview_minutes: 60
  accounts:
    riyacooks:
      times: ["10:00", "15:00", "20:00"]
      topic: "Food news in India: new restaurants, street food, festivals, recipes going viral."
      news_from: [riyacooks]
      searches: ["street food India", "food festival India"]
      hashtags: ["#food", "#streetfood"]
memes:                        # memes Vidur makes and posts himself
  on: false                   # true after your first week (see "Read this first" above)
  per_day: 2
  times: ["13:00", "22:00"]
  accounts:
    riyacooks: {on: true, niche: "cooking and food life everyone in India knows"}
```
A preview of each post comes to Telegram with **Post now** and **Skip**. With no tap, it goes out at its time.

**f. Auto-DMs and comment replies.**
- On your phone: Instagram → Settings → **Messages and story replies → Message controls → Connected tools → Allow
  access to messages: on**. Without it, Instagram refuses every DM.
- Start an auto-DM by sending Vidur a reel's link with "auto DM this reel". Instagram allows a DM only within 7 days
  of a comment, one per comment, and Vidur slows down by himself before Instagram's limits.

**g. Songs on Reels.** Vidur picks a song trending on Instagram that fits. To use a song from YouTube, keep
`scripts/music.sh install` running on your computer (6.12): YouTube blocks downloads from servers.

### 6.5 LinkedIn: posts in your voice, only on your tap (20 minutes)

Posts go out from **your own profile**, and only when you tap Post on Telegram (or send `/post`).
1. LinkedIn needs a **Page** to own the app: For Business → Create a Company Page. A simple Page you manage is enough;
   nothing is ever posted on it.
2. LinkedIn Developers → **My apps → Create app**: name `Vidur`, your Page, a logo, and your site's privacy page. Then
   verify the app from the Page (the app's Settings tab has the link).
3. **Products** tab → add **Share on LinkedIn** and **Sign In with LinkedIn using OpenID Connect**.
4. **Auth** tab → under "Authorized redirect URLs", add exactly `https://localhost/vidur/` → Update. Copy the
   **Client ID** and **Client Secret**: add `LINKEDIN_CLIENT_ID=…` and `LINKEDIN_CLIENT_SECRET=…`, and send them.
5. Sign in: `scripts/connect-linkedin.sh`. Open the address, press **Allow**. The browser lands on
   `https://localhost/vidur/?code=…` with an error page: that's expected. Copy that whole address back into the
   terminal.
6. The pass lasts 60 days. The morning brief reminds you 10 days before; run the same script again.
7. **Your voice:** Vidur writes from your real work. Set `linkedin: work_folder:` to the folder with your git projects,
   then run `scripts/worklog.sh install` on your computer: each evening it sends your commit lines (never your code).

### 6.6 Web search (5 minutes)

Tavily's free plan gives about 1,000 searches a month. Sign up at tavily.com, copy the key (starts with `tvly-`), add
`TAVILY_API_KEY=…` and send it. To make the chat's own search use it too, set `web: {search_backend: tavily}` in
`~/.hermes/config.yaml`.

### 6.7 Film and series pictures (5 minutes)

Make a free account at themoviedb.org → Settings → **API** → request a key for personal use. Add `TMDB_API_KEY=…` and
send it. Posts about films then use the film's own stills and posters.

### 6.8 E-mails and job applications from your Gmail (10 minutes)

Vidur writes an e-mail when you ask; it goes only when you tap **✉ Send**, and only to addresses you typed yourself.
1. Your Google account → Security → turn on **2-Step Verification** (needed for the next step).
2. Search "App passwords" in your Google account → make one named `Vidur` → copy the 16 letters (without spaces).
3. Add `GMAIL_ADDRESS=<your gmail>` and `GMAIL_APP_PASSWORD=<the 16 letters>`, and send them. This password can send
   mail as you: it lives only in your key file and on the server. If you think it leaked, delete it in your Google
   account at once and make a new one.
4. For job applications: put your resume as `private/cards/resume.pdf` and your work facts (no phone or address) in
   `private/cards/job-profile.md`, then `scripts/deploy.sh`.

### 6.9 More job listings (5 minutes)

Make a free account at Adzuna's developer site → copy the App ID and key → add `ADZUNA_APP_ID=…` and
`ADZUNA_APP_KEY=…`, and send them.

### 6.10 AI-drawn pictures for some memes (10 minutes)

Cloudflare's free Workers AI draws pictures of made-up people for some memes. (A real person is never drawn: Vidur
uses a real still instead.) Cloudflare dashboard → copy your **Account ID** → **My Profile → API Tokens → Create
Token** with the **Workers AI** permission. Add `CLOUDFLARE_ACCOUNT_ID=…` and `CLOUDFLARE_API_TOKEN=…`, and send them.

### 6.11 Your Telegram channel (5 minutes)

Add your Vidur bot to your channel as an **admin** who can post. Put the channel's `@username` in your settings as
`publish: telegram_channel:`. To also post an Instagram page's posts there, add `channel: true` under that account in
`instagram: posts: accounts:`.

### 6.12 Helpers that run on your computer (optional)

Some jobs need your computer, because the server can't do them. Each sets up a timer of your own user (no admin
rights) with `install`, and has `status` and `remove`. **The timers need Linux with systemd** (most Linux laptops).
On macOS, or WSL without systemd, run them by hand instead: `scripts/backup.sh now`, `scripts/worklog.sh sync`,
`scripts/music.sh now`.

| Script | What it does |
|---|---|
| `scripts/backup.sh install` | Every Sunday, copies Vidur's data from the server to `private/server-backups/` (never keys) |
| `scripts/worklog.sh install` | Every evening, sends your git commit lines for LinkedIn posts (6.5) |
| `scripts/music.sh install` | Every 2 minutes while the computer is on, fetches the part of a YouTube song you asked for on a Reel. It needs `yt-dlp`: set `VIDUR_YTDLP` to its path |

---

## Part 7: keeping it running

### 7.1 Updates

- **Vidur:** on your computer, `git pull`, then `scripts/deploy.sh --restart`. It waits for a reply in progress before
  restarting.
- **Hermes:** `hermes update` on the server (or `/update` in the chat), then `scripts/deploy.sh` once more, which
  checks Vidur still fits the new Hermes.

### 7.2 Backups

Run `scripts/backup.sh install` once (6.12). Keep a copy of your key file and your SSH key file somewhere safe too.

### 7.3 Looking at the server

After `ssh vidur`:

| Command | Shows |
|---|---|
| `hermes status` | Overall health (no keys shown) |
| `hermes gateway status` | Is the Telegram link running? |
| `hermes cron list` | The timed jobs and when each runs next |
| `hermes logs -f` | What it's doing right now (Ctrl+C to stop watching) |
| `hermes fallback list` | The chat's main model and its backups |
| `free -h` and `df -h /` | Memory and disk left |

In the chat, `/brief`, `/daily` and `/score` show Vidur's own state, and the 6:30 AM health check tells you only when
something is wrong.

### 7.4 Moving to another server

1. Make the new server (Part 1) and repeat Parts 3 and 4.4 to 4.7.
2. Copy Vidur's data folder from the old server: `rsync -a old:.hermes/vidur/ new:.hermes/vidur/` (or from a backup).
3. Point `HostName` in `~/.ssh/config` to the new server, then do 5.3, run `scripts/deploy.sh` (skip 5.4's copy of
   `vidur.yaml`: the restored data already has your newest settings), then 5.5 to 5.7.

### 7.5 When something goes wrong

| You see | Do this |
|---|---|
| Oracle: "Out of capacity" | Part 1, A6 |
| Oracle: "Error processing transaction" at sign-up | Don't make a new account. Try another Visa or Mastercard credit card with international payments on, or contact Oracle's sign-up support |
| SSH: "Permission denied (publickey)" | Check the user name (`ubuntu` on Oracle) and the key file in `~/.ssh/config`; you must have pasted the `.pub` line into Oracle |
| SSH: "Connection timed out" | Check the address, and that the server shows **Running** with a public address |
| The bot doesn't answer | `hermes gateway status` on the server; check `TELEGRAM_ALLOWED_USERS` is your own Id |
| He answers as plain Hermes, without Vidur's tools | `hermes plugins list` should show `vidur` enabled; `vidur` must be in the `telegram:` list (4.5); then `scripts/deploy.sh --restart` |
| "the picture repo is not set" | Part 6.4 c |
| "No meme: today's free AI limits are used up" | Gemini's free day ran out. It comes back by itself at midnight US Pacific time (1:30 PM in India in winter, 12:30 PM in summer) |
| OpenRouter: "No endpoints found matching your data policy" | OpenRouter → Settings → Privacy: allow free models |
| `scripts/connect-youtube.sh` opens a page that says "400 … malformed" | Use the fresh window it opens, signed in to only one Google account |
| `python3 -m vidur check` lists problems | Fix each line it names. Before the first send, in `private/vidur.yaml`; after it, in the server's copy (5.4). On the server the check is `cd ~/.hermes/plugins/vidur && /usr/bin/python3 -m vidur check` |

If a feature misbehaves, tell Vidur in the chat what went wrong: he keeps your corrections as rules, and what no tool
can do yet is noted as a wish for the next version.
