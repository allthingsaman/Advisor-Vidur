# How to get a free Oracle Cloud server (and beat "Out of capacity")

Oracle Cloud's **Always Free** tier gives you real servers **with no end date**: ARM power worth 2 cores and 12 GB
of memory, 200 GB of disk, two small extra servers, 10 TB of traffic a month, and more (the full list is below).
I run my own AI assistant on mine, day and night. The catch: when you click **Create**, Oracle often says
**"Out of capacity"**, because every free machine is taken. You can click again and again for days.

So I wrote a small script, `get_server.py`. It asks Oracle for the server every two minutes and stops the moment it
gets one. Mine came after **107 tries, about three and a half hours**, in a busy region.

This guide covers everything, from the account to your first login.

*Checked in December 2026. Oracle changes its screens and free limits from time to time: if a number here differs
from Oracle's "Always Free" page, Oracle's page wins.*

---

## What you need

- **A card** for Oracle's sign-up check. It places a small hold and releases it. You are not charged.
- **A computer** with Python 3.9 or newer: Windows, macOS or Linux.
- **About 30 minutes of your time.** The waiting part is done by the script.

## What Oracle gives you free

From Oracle's "Always Free Resources" page (December 2026). Free in your home region, for the life of the account.

| What | How much |
|---|---|
| **ARM servers** (VM.Standard.A1.Flex) | 1,500 core-hours and 9,000 GB-hours a month: that is **2 cores and 12 GB of memory**, as one server or two servers of 1 core |
| **Small AMD servers** (VM.Standard.E2.1.Micro) | **2 servers**, each with 1/8 of a core and 1 GB of memory |
| **Disk** (block storage) | **200 GB in total**, boot disks and extra disks together, plus 5 backups |
| **Traffic out of the cloud** | **10 TB a month** |
| **File storage** (Object Storage) | 20 GB |
| **Databases** | 2 Autonomous Databases (20 GB each), 1 MySQL HeatWave (50 GB), NoSQL (3 tables of 25 GB) |
| **Networking** | 2 private networks (VCNs), 1 load balancer, 1 network load balancer |
| **Extras** | Monitoring, 3,000 emails a month, notifications, a vault for secrets, Bastion, and more |

**Older videos and guides say "4 cores and 24 GB".** That was the ARM allowance until Oracle halved it in mid-2026.
Follow an old guide today and you'd ask for more than the free size. The script in this guide never asks for more
than 2 cores and 12 GB.

## The server: my choices, and what you can pick instead

From that list, this guide makes **one ARM server that uses the whole ARM allowance**. The disk, the AMD servers and
the rest stay free for you to use later.

| | My choice (the default in this guide) | You can also pick |
|---|---|---|
| **Region** | Mumbai (India West), the one nearest to me | The region nearest to you (India also has Hyderabad). **Your first region is your home region forever, and free servers only work there.** Busy regions take longer |
| **Server type** | VM.Standard.A1.Flex (ARM, Ampere) | The small AMD servers (VM.Standard.E2.1.Micro) are free **on top of** the ARM one and usually easier to get, but tiny (1/8 of a core, 1 GB). The script doesn't ask for these |
| **Size** | 2 cores and 12 GB: the whole free size in one server | Two smaller servers, 1 core and 6 GB each. All A1 servers together must fit in 2 cores and 12 GB |
| **System** | Ubuntu 24.04 | Ubuntu 22.04, Oracle Linux 9 or Oracle Linux 10 (see "Changing the system") |
| **Disk** | 50 GB (the default boot disk) | Up to 200 GB, counting all your disks together. You can also make it bigger later |
| **Network** | Made first with Oracle's wizard (step 3) | Nothing else needed |

**What 2 cores and 12 GB are good for:** bots, AI agents that call online AI services, websites, small databases,
timed jobs. **Not** for video editing or running big AI models on the server itself.

---

## Step 1: make the account, and check that it's free

1. Sign up on Oracle Cloud's **Free Tier** page.
2. **Pick the home region with care.** It can never be changed (see the table above).
3. After the welcome mail, check two things in the console:
   - **Billing → Subscriptions** (or the account page): the plan says **Free Tier**.
   - You have **not** clicked **"Upgrade to Pay As You Go"**. Without that upgrade, Oracle has no way to charge you.

**The trial credit:** new accounts get a credit for 30 days. Anything bigger than the free size that you make with it
is removed when the trial ends. The free server in this guide stays.

## Step 2: make an SSH key

The server has no password. You log in with a key pair: the private half stays on your computer, the public half goes
to the server.

**Linux and macOS** (in a terminal):
```
ssh-keygen -t ed25519 -f ~/.ssh/oracle_server
cat ~/.ssh/oracle_server.pub
```

**Windows** (in PowerShell):
```
ssh-keygen -t ed25519 -f $HOME\.ssh\oracle_server
type $HOME\.ssh\oracle_server.pub
```

Press Enter at the questions. The last command prints one line starting with `ssh-ed25519`: that is your **public
key**. The file without `.pub` is your **private key**: never share it.

## Step 3: make the network first

Every server sits inside a private network of your own (Oracle calls it a VCN). Oracle's wizard makes it with
everything a server needs to be reachable from the internet.

1. Menu (☰) → **Networking** → **Virtual cloud networks**.
2. **Start VCN Wizard** (it may be under **Actions**) → **Create VCN with Internet Connectivity**.
3. Give it a name, for example `my-net`. Leave everything else as it is.
4. **Next** → **Create**, and wait until every line says Done.

**Why first?** In the server form, the switch "Automatically assign public IPv4 address" can stay greyed out when you
let the form make a new network. A server without a public address can't be reached. The script also needs this
network to exist.

## Step 4: try the console once

If Oracle has a free machine right now, this is the fastest way. Menu → **Compute** → **Instances** →
**Create instance**.

| Screen | Choose | Check |
|---|---|---|
| **Image** | **Canonical Ubuntu 24.04** (not "Minimal") | |
| **Shape** | **Ampere → VM.Standard.A1.Flex**, 2 OCPUs, 12 GB | It says **"Always Free-eligible"** |
| **Security** | Leave both switches off | |
| **Networking** | **Select existing virtual cloud network** → your network → the **public** subnet. Turn on **Automatically assign public IPv4 address** | The review page says **Public IPv4 address: Yes** |
| **SSH keys** | **Paste public key**: the line from step 2 | Never "No SSH keys" |
| **Storage** | The default boot volume (about 50 GB) | |

Click **Create**. If the server reaches **Running**, jump to step 6.
If you see **"Out of capacity for shape VM.Standard.A1.Flex"**, your form is fine: every free machine is taken. Go to
step 5.

**Don't make the server bigger to get past the error.** A bigger one is harder to get, and anything above the free size
costs money.

---

## Step 5: let the script wait for you

### 5.1 Get Python ready

Put `get_server.py` in a folder of its own. It saves its log and your choices next to itself.

| Your computer | Install the one package it needs |
|---|---|
| **Windows** | Install Python from python.org (tick **"Add python.exe to PATH"**), then: `py -m pip install cryptography` |
| **macOS** | `pip3 install cryptography` |
| **Ubuntu, Debian** | `sudo apt install python3-cryptography` |
| **Fedora** | Usually there already. If not: `sudo dnf install python3-cryptography` |

In the commands below, Windows users type **`py`** where it says `python3`.

### 5.2 Make an API key in Oracle

This key lets the script ask Oracle on your behalf. It is separate from the SSH key.

1. Profile icon (top right) → **User settings** → **Tokens and keys** → **Add API key**.
2. Keep **Generate API key pair** selected. Click **Download private key** (it lands in your Downloads folder).
3. Click **Add**. Oracle shows a box called **Configuration file preview**. Keep it open.

### 5.3 Give the script your details

In a terminal, inside the script's folder:
```
python3 get_server.py setup
```

It asks for three things, one after another:

1. **The key file.** It finds the newest key in your Downloads folder and asks "Use it?". Answer `y`.
   If your key is somewhere else, name it yourself:
   ```
   python3 get_server.py setup C:\path\to\your-key.pem      (Windows)
   python3 get_server.py setup ~/path/to/your-key.pem       (Linux, macOS)
   ```
   The key is moved into a private folder: `~/.oci/` (on Windows `C:\Users\<you>\.oci\`).
2. **The Configuration file preview.** Copy the whole box from Oracle, paste it, press Enter. It holds your user ID,
   your tenancy ID, the key's fingerprint and your region. The script checks that the box and the key file belong
   together.
3. **Three questions.** Press Enter to keep the answer in [brackets]:
   - a name for the server (`my-server`);
   - the name of your network from step 3 (`my-net`);
   - your SSH **public** key file from step 2 (`~/.ssh/oracle_server.pub`).

Your answers are saved in `settings.ini`, next to the script. The size is set to the free maximum.

**Keep these private:** the `.oci` folder, the key file and the box you pasted. Never post them, share them in a group
or paste them into a chat. They let anyone act in your Oracle account.

### 5.4 Test it (this creates nothing)

```
python3 get_server.py check
```

You should see that Oracle accepted the key, then the Ubuntu image and your network. Fix anything that says
**Problem** (see "When something goes wrong").

### 5.5 Start it

**Linux and macOS** (it runs in the background, so you can close the terminal):
```
python3 get_server.py start      # start
python3 get_server.py status     # running? how many tries? the last lines
python3 get_server.py stop       # stop
```

**Windows** (keep this window open):
```
py get_server.py run
```

When Oracle gives the server, the script stops by itself, shows a notification (Linux, macOS), and saves the server's address in
`server-ip.txt`.

**Good to know**
- **Keep the computer on.** The script pauses while the computer sleeps. After a restart, start it again.
- **Don't click Create in the console while it runs,** or you may end up with two servers.
- **A message on your phone (optional):** put your own Telegram bot's token and your chat number in the `[notify]`
  part of `settings.ini`. `check` sends a test message.

---

## Step 6: the first login

```
ssh -i ~/.ssh/oracle_server ubuntu@YOUR-ADDRESS
```
(Windows: `ssh -i $HOME\.ssh\oracle_server ubuntu@YOUR-ADDRESS`.) Type `yes` the first time. Then update the system:
```
sudo apt-get update && sudo apt-get -y upgrade
```
If it ends with "System restart required", run `sudo reboot`, wait a minute, and log in again.

**Afterwards:** the API key from step 5.2 isn't needed any more. You can delete it in Oracle (User settings → Tokens and
keys), and delete the `.oci` folder.

---

## Your choices in `settings.ini`

Open `settings.ini` in any text editor, change a line, save, then run `check` again.

| Line | Default | What you can put |
|---|---|---|
| `name` | `my-server` | Any name. It shows in the Oracle console |
| `cores` | `2` | 1 or 2 (all your A1 servers together: at most 2) |
| `memory_gb` | `12` | Up to 12 (all your A1 servers together: at most 12), and at least 1 GB per core |
| `disk_gb` | `50` | 50 to 200 (all your disks together: at most 200) |
| `network` | `my-net` | The name of your network from step 3. Empty works if you have only one network |
| `ssh_public_key` | `~/.ssh/oracle_server.pub` | Your public key file (the one ending in `.pub`) |
| `compartment_id` | empty | Leave empty, unless you use compartments in Oracle |
| `telegram_bot_token`, `telegram_chat_id` | empty | Optional: a phone message when the server is ready |

The script refuses anything above the free size, so a typo can't cost you money.

### Changing the system

The system is set by two lines near the top of `get_server.py`:
```
IMAGE_SYSTEM = "Canonical Ubuntu"
IMAGE_NAME_STARTS_WITH = "Canonical-Ubuntu-24.04-aarch64-"
```

| For | Put |
|---|---|
| Ubuntu 24.04 (default) | leave as it is |
| Ubuntu 22.04 | `IMAGE_NAME_STARTS_WITH = "Canonical-Ubuntu-22.04-aarch64-"` |
| Oracle Linux 9 | `IMAGE_SYSTEM = "Oracle Linux"` and `IMAGE_NAME_STARTS_WITH = "Oracle-Linux-9."` |
| Oracle Linux 10 | `IMAGE_SYSTEM = "Oracle Linux"` and `IMAGE_NAME_STARTS_WITH = "Oracle-Linux-10."` |

On Oracle Linux, the login user is **`opc`**, not `ubuntu`.

---

## Keeping it free, and keeping it

- **Stay inside the free size.** A second A1 server is free only if all of them together fit in 2 cores and 12 GB.
  The two small AMD servers come on top of that, and all disks together must fit in 200 GB.
- **Don't upgrade the account** unless you mean to.
- **Don't leave it idle.** Oracle may take back a free server when, over 7 days, its CPU, network and memory use all
  stay under 20%. A server that runs a real service all day is normally fine.
- **Back up what matters.** Copy your important files off the server from time to time.
- **Opening another port takes two changes.** Only SSH (port 22) is open. For a website, add an ingress rule to the
  network's security list in the console, **and** open the port in the server's own firewall (Oracle's Ubuntu blocks
  everything else by default).

## When something goes wrong

| You see | It means | Do this |
|---|---|---|
| **Out of capacity** in the console | No free machine right now | Step 5 |
| The public address switch is greyed out | The form's own network option | Step 3, then "Select existing virtual cloud network" |
| `No module named 'cryptography'` | The package is missing | Step 5.1 |
| `externally-managed-environment` (pip on Linux) | Your system wants its own package | `sudo apt install python3-cryptography` |
| `python3` is not found (Windows) | Windows uses another name | Type `py` instead |
| `check` says Oracle refused the key | The API key was deleted, or your computer's clock is wrong | Fix the clock, or make a new API key and run `setup` again |
| `check` says the key and the settings don't belong together | The key file and the pasted box come from two different keys | Delete that key in Oracle, add a new one, run `setup` again |
| `check` says you would go above the free size | Another A1 server already uses the room | Delete it, or ask for less in `settings.ini` |
| "There are several networks" | The script can't guess which one | Put the right name in `settings.ini` as `network` |
| The log says "too many requests" | Oracle wants fewer tries | Nothing. The script slows down by itself |
| The script says **STOPPED** | Oracle refused for a reason that retrying won't fix | Read the last line of `get_server.log` |
| SSH says "Permission denied" | The wrong key file, or the wrong user | Use the file without `.pub`, and the user `ubuntu` (`opc` on Oracle Linux) |

## What the script does, exactly

- It asks for **one** server with the name, size, network and key from `settings.ini`. Nothing else is created.
- Before every try, it lists your servers. If one with that name exists, it stops. If the new one wouldn't fit in the
  free size, it stops.
- It tries every zone of your region, waits about two minutes, and tries again. When Oracle says "too many requests",
  it slows down.
- Your key stays on your computer. The script talks only to Oracle, and to Telegram if you set that up.
- It is one file of plain Python: you can read every line before you run it.

Files it makes next to itself: `settings.ini`, `get_server.log`, `server-ip.txt`. They are yours: don't share them.
