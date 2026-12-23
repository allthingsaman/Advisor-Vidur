"""The Vidur plugin: a thin layer that hands Hermes Vidur's tools, commands and two guards.

Everything real lives in Vidur's own code (the `vidur` package next to this file). Data lives in
~/.hermes/vidur/, outside the plugin, so updating the plugin never touches it.

  Tools for the AI:   vidur_today, vidur_ideas, vidur_numbers, vidur_draft (saves a draft; cannot post),
                      vidur_linkedin (writes a LinkedIn draft in his voice; cannot post),
                      vidur_linkedin_edit (his change to a LinkedIn draft: new words, a new picture or both; sends
                      the new card with Post and Skip; cannot post),
                      vidur_pack ("G12 liya": marks the idea taken and makes its script pack),
                      vidur_business (scoreboard, goals, monetise tracker), vidur_goal (sets or drops a goal),
                      vidur_scout (the daily watches: shows a list, makes a keyword watch he asks for, hands a
                      clip to ClipKaro), vidur_learn (his rules from corrections, waiting for his yes; what was learned),
                      vidur_autodm_status (how the Instagram auto-DMs are going; read-only),
                      vidur_autodm_stop ("Oracle auto DM off": switches a named Instagram auto-DM off),
                      vidur_autodm_extend ("turn oracle on again": on again after it ended; no set end since 1.16.2),
                      vidur_instagram_edit ("no background image, redo this post": the post redrawn, its card again),
                      vidur_wish (a request no tool can do yet: noted for the next update),
                      vidur_autodm_start ("auto DM this reel <link>": starts one; only with the link in his own
                      message), vidur_autodm_text (his own DM, reply or link for one; only with them in his message),
                      vidur_fill (his answer to a draft's [gap?]; only with his words in his message; cannot post),
                      vidur_mail (an e-mail from his Gmail, to an address he typed; shows the card; cannot send)
                      vidur_linkedin_numbers (LinkedIn's analytics file he sent: saves each post's numbers;
                      read-only),
                      1.15.0, everything the server does, from his chat: vidur_make (a news post, meme or GIF meme
                      Reel on his topic, now: its card comes to his chat), vidur_settings (see or change Vidur's own
                      settings: times, counts, on/off; undo), vidur_jobs (pause, resume, run now or move a timed
                      job), vidur_command (Vidur's own safe commands, as Claude runs them over SSH). The changes and
                      runs only work on his own turn in the chat, never from a timed job.
                      1.18.0: vidur_meme_pick (a meme he sends as great: kept now, studied at night, reported at 8 AM).
  Commands, code only: /drafts [N], /post N [time], /skip N, /fill N <his words>, /linkedin [about], /photo N, /result N,
                      /linkedin_numbers,
                      /brief, /daily, /ideas [channel], /idea G12, /pack G12,
                      /alerts [on|off], /titlecheck, /week (the plan as files), /audit, /comments, /hitrate,
                      /score, /monetise, /goals, /target, /weekreview,
                      /clips, /news, /jobs (the scout's lists; "new" for a new one), /applied, /watches (list and
                      change them),
                      /clip N (a Clip Scout pick, ready for ClipKaro), /rule (his rules), /learned (what Vidur learned),
                      /autodm [name] [on|off], /autodm <reel link>, /autodm off <reel link> (the Instagram auto-DMs)
  Buttons (code only): Le liya / Chhodo on an idea, a button per idea or draft under a list, Post (one tap) / Skip on a
                      draft, a number per Clip Scout video, Use suggested / Use default / Stop /
                      +12 hours / Let it end on an auto-DM's cards, Applied / Skip on a ready job, Send / Skip on
                      an e-mail. Only the owner's taps count;
                      each does what its command does (vidur/buttons.py).
  Guards:             no code runner, browser, helpers or sending messages for the AI; the terminal and file tools only
                      on his own turn, each call shown whole on Hermes' approval card and run only on his tap
                      (1.16.0), never sudo, the Oracle account, keys, Hermes' code or stopping Hermes;
                      a voice note that came out in Urdu letters is transcribed again as Hindi
"""
from __future__ import annotations

import asyncio
import hashlib
import html
import json
import logging
import os
import posixpath
import re
import shutil
import socket
import time
import unicodedata
from fnmatch import fnmatchcase
from pathlib import Path

try:                                    # inside Hermes: Vidur's code is a package next to this file
    from .vidur import (alerts, audit, autodm, buttons, cards, chatctl, comments, daily, db, goals, hitrate, ideas, keys, lang,
                        learn, monetise, paths, report, review, scoreboard, settings as settings_mod, titles, voice,
                        week)
    from .vidur.collect import analytics
    from .vidur.publish import critic, drafts, igpost, linkedin_file, picks, telegram, writer
    from .vidur.scout import watches as scout
except ImportError:                     # the tests: Vidur's code from the repository
    from vidur import (alerts, audit, autodm, buttons, cards, chatctl, comments, daily, db, goals, hitrate, ideas, keys, lang,
                       learn, monetise, paths, report, review, scoreboard, settings as settings_mod, titles, voice,
                       week)
    from vidur.collect import analytics
    from vidur.publish import critic, drafts, igpost, linkedin_file, picks, telegram, writer
    from vidur.scout import watches as scout


def analytics_text(settings, conn, home) -> str:
    return analytics.text(analytics.numbers(settings, conn, home))


log = logging.getLogger("vidur")

# Tools the AI may never use, whatever a setting says or Aman taps. Names that start with one of BLOCKED_PREFIXES too.
BLOCKED = frozenset("execute_code send_message delegate_task computer_use image_generate process".split())
BLOCKED_PREFIXES = ("browser_", "computer_")
META_TOOLS = frozenset({"tool_call", "tool_describe"})     # Hermes' "call a tool by name" helpers
# The server's hands (1.16.0, his words, 9 Dec 2026: "I want same kind of access with Telegram bot as well … I want
# Vidur server to control with that, the whole Vidur"; "full server control from Telegram, then each command run only
# when I tap"): on his own turn each call goes to Hermes' approval card and runs only on his Allow Once tap.
HAND_TOOLS = frozenset("terminal process_manage read_file write_file patch search_files".split())
BLOCK_MESSAGE = ("Blocked by Vidur's rules: no code runner, browser, helpers or sending messages. For a command on the "
                 "server use the terminal tool: Aman taps to allow each one. Posting happens only through Vidur's own "
                 "code: the owner's /post, his own Post button, or a post's set time.")


def _open():
    home = paths.home()
    settings = settings_mod.load(home / paths.SETTINGS_FILE)
    return home, settings, db.connect(home / paths.DB_FILE)


def _owner_ids() -> set[str]:
    env = {**keys.read_env_file("~/.hermes/.env"), **os.environ}
    return {x.strip() for x in env.get("TELEGRAM_ALLOWED_USERS", "").split(",") if x.strip()}


# --- the guards --------------------------------------------------------------------------------------------
# Since 1.16.0 the terminal and file tools are not blocked on his own turn: each call goes to Hermes' approval card
# (the whole command, or the file and what changes) and runs only on his tap. Some things stay blocked even with his
# tap (NEVER, his rules), and when in doubt the guard blocks.
# A fresh security review (10 Dec 2026) found ways past the first rules; the rules below close them. Hermes runs each
# command in a new bash that first loads what earlier commands exported and starts in the folder the last one ended
# in, so nothing may change what a later card means: no cd outside brackets, no workdir, no export, aliases, functions
# or traps. And the card is the truth: no hidden characters, no code it can't show, nothing cut off.

NOT_HIS_TURN_BLOCK = ("Blocked by Vidur's rules: the terminal and file tools work only in Aman's own chat, on his own "
                      "message, and each one waits for his tap. Never from a timed job, a web page or anyone else.")
NEVER = ("Blocked by Vidur's rules, even with Aman's tap: {why}. Tell him in one line, then do it another way, with "
         "Vidur's own tools first.")
TOO_LONG = ("Blocked: this is too long to show whole on Aman's approval card ({n} characters, at most {room}). Split it "
            "into shorter steps, one at a time (a long file: write the first part, then add the rest with patch).")
ONE_AT_A_TIME = "Blocked: one terminal or file call at a time, so Aman sees each one on its own card."
EMPTY = "Blocked: the {what} is empty."
CD_STAYS = ("Blocked: a cd stays in force for the next command too, so a later card would not show where that one "
            "runs. Put it in brackets with the command, like ( cd ~/folder && ls ), or use full paths.")
WORKDIR_STAYS = ("Blocked: the workdir stays in force for the next command too. Leave it out and write "
                 "( cd <folder> && <command> ) instead.")
FULL_PATH = "Blocked: name the {what} with its full path (starting with / or ~/), so Aman's card shows where it is."
SCRIPT_UNSEEN = ("Blocked: {path} is a script Aman has not seen whole, and it is too long to show on this card. Write it "
                 "with write_file (a long one: the first part, then the rest with patch), so he sees it there, then run "
                 "it by its path.")
CARD_ROOM = 480     # Hermes cuts the reason on its Telegram card at 500 characters (HTML-escaped) and never sends the rest
WHY = {
    "root": "sudo and other root power are never used (his rule)",
    "oracle": "the Oracle account is never touched from the server (his rule: the server stays free)",
    "secret": "keys, tokens, passwords, Hermes' settings file, its conversation database and other programs' memory "
              "(/proc) are never read, searched for, printed, copied or sent",
    "wide": "a search, copy or file server over the home folder, Hermes' folder, its logs or its sessions would read "
            "the key files; name a smaller folder or the exact files",
    "code": "Hermes' code and settings, Vidur's code, the timed-job scripts, git's settings and the server's start-up "
            "files are never changed from the chat; that is done from the laptop",
    "gateway": "Hermes is never stopped or restarted from the chat (it would cut this chat off); that is done from the "
               "laptop",
    "hermes": "Hermes' own commands, which change it, start another AI or send messages, are never used from the chat "
              "(only read-only commands such as status, logs and doctor)",
    "address": "Hermes' own local addresses and ports (127.x, localhost, 0.0.0.0, ::1, the server's own name, port 9119 "
               "and the other open ports, its sockets) and web addresses written as bare numbers are never used",
    "home": "Hermes' folder, the home folder and the data of Vidur and Hermes (vidur.db, connections.json, sessions, "
            "state.db, SOUL.md, memories) are never deleted, moved, emptied or replaced",
    "memory": "Hermes' persona (SOUL.md), its memories, skills and context files are never written from the chat, so "
              "nothing a web page says can stay in Vidur's mind",
    "hidden": "the card must show what really runs: no hidden or control characters, no blank-line padding, no $( ), "
              "backticks, <( ), here-documents or {a,b} lists, no variables but $HOME, no wildcard in a cd, no "
              "decoding or piping into a shell, and a script runs only by its path once it exists",
    "inline": "code written into the command itself (python -c, bash -c, sed's e, awk's system, git -c and the like), "
              "a program that runs a text or a folder's own settings, or a shell that waits for typing, is never run; "
              "write a script (Aman sees it whole) and run it by its path",
    "shell": "nothing may change what a later command means: no export, PATH or other settings, aliases, functions, "
             "traps, set -o, shopt or source",
    "install": "nothing is installed from the chat (pip, npm, npx, uv and the like); Claude installs from the laptop",
    "disk": "a fork bomb, fallocate and dd into a file are never run (they fill the memory or the disk)",
    "pid": "a kill must name written-out process numbers, never Hermes' own; pkill and killall need a plain name that "
           "hits no part of Hermes",
    "post": "posts and messages go out only through Vidur's own code: his /post, his Post button or a post's set time",
}


def _block(message: str) -> dict:
    return {"action": "block", "message": message}


def _never(why: str) -> str:
    return NEVER.format(why=WHY[why])


def _why_message(why: str) -> str:
    """The message for a reason the guard found: a cd that would stay, a script he hasn't seen, or one of his rules."""
    if why == "cd":
        return CD_STAYS
    if why.startswith("unseen:"):
        return SCRIPT_UNSEEN.format(path=why[7:])
    return _never(why)


def _home_dir() -> str:
    return os.path.realpath(os.path.expanduser("~"))


def _hermes_dir() -> str:
    return os.path.realpath(os.path.expanduser(os.environ.get("HERMES_HOME") or "~/.hermes"))


def _inside(path: str, folder: str) -> bool:
    return path == folder or path.startswith(folder.rstrip("/") + "/")


def _flat(text) -> str:
    """A command as the guard reads it: no quotes or backslashes (so s"u"do reads sudo), and the home folder written
    as ~ (so /home/ubuntu/.hermes, $HOME/.hermes and ~/.hermes read the same)."""
    t = str(text or "").replace("\\\n", " ")
    t = re.sub(r"[\"'\\]", "", t)
    t = re.sub(r"\$\{HOME[^}]*\}|\$HOME\b", "~", t)
    for h in sorted({os.path.expanduser("~"), _home_dir(), "/root"}, key=len, reverse=True):
        t = re.sub(re.escape(h) + r"(?![\w.-])", "~", t)
    return re.sub(r"/home/[\w.-]+(?![\w.-])", "~", t)


def _home_word(word: str) -> str:
    return re.sub(r"\$\{HOME\}|\$HOME\b", "~", str(word or ""))


_START = r"(?:^|(?<=[\s;&|(){}`!/=:,\[])|(?<=\$\())"
_END = r"(?=$|[\s;&|()<>`,\]])"
_ROOT = re.compile(_START + r"(?:sudo|sudoedit|su|doas|pkexec|run0|machinectl)" + _END, re.M)
_ORACLE = re.compile(_START + r"oci" + _END + r"|\.oci\b|\boci[-_]|oraclecloud|169\.254\.169\.254|/opc/v[12]\b",
                     re.I | re.M)
_SECRET = re.compile(
    r"\.env(?:rc)?\b|\bauth\.json|connections\.json|(?<![\w-])\.ssh\b|\.gnupg|(?<![\w-])\.aws\b|(?<![\w-])\.kube\b"
    r"|\.netrc|\.git-credentials|\.docker/config|\.pem\b|\.p12\b|\.pfx\b|\.keystore\b|\.key\b"
    r"|\bid_(?:rsa|dsa|ecdsa|ed25519)|private[ _-]?key|secret-tool|\bkeyring\b|\benviron\b|show-environment|printenv"
    r"|getenv|os\.environ|load_dotenv|read_env_file|keypool|(?<![\w-])config\.yaml|\.hermes/+(?:pairing|vault|mcp-tokens"
    r"|secrets)|_history\b|\$\{?\w*(?:key|token|secret|passw|cred|cookie)"
    r"|%ENV\b|\$ENV\{|\bENV\[|process\.env|ENV\.fetch|\bstate\.db\b"
    r"|/proc/+(?:\d+|self|thread-self)(?![\w-])|/proc/+[^\s/]*[*?\[]|/dev/fd\b"
    r"|\b(?:gdb|gcore|py-spy|pyrasite|memdump)\b|(?:strace|ltrace)\b[^\n;&|]*\s-p|/proc/[^\s/]+/(?:mem|maps)\b", re.I)
_POST = re.compile(
    r"publish[-_]due|(?:python[\d.]*|sh|bash)\s+\S*vidur_(?:publish|memes|social|autodm|ytreplies)\.py|drafts\.post\b"
    r"|linkedin\.post\b|igpost\.publish|reels?\.post\b|api\.linkedin\.com|graph\.(?:facebook|instagram)\.com"
    r"|-m\s*vidur\s+post\b|api\.telegram\.org|smtplib|\bsendmail\b|gmail\.googleapis|youtube/v3/comments", re.I)
_GATEWAY = re.compile(
    r"(?<![\w-])hermes[\s,]+(?:-\S+[\s,]+)*gateway[\s,]+(?!status\b|list\b)\w|(?<![\w-])hermes[\s,]+(?:pause|resume)\b"
    r"|systemctl\b[^\n]*\b(?:stop|restart|kill|disable|mask|exit|isolate|reload)\b[^\n]*hermes", re.I)
_HERMES_RUN = re.compile(r"-m\s*hermes|hermes_cli|run_agent\b|(?<![\w-])hermes\b[^;&|\n]*\s(?:-z|--oneshot|--yolo)\b"
                         r"|gateway\.so", re.I)
# Hermes' dashboard (127.0.0.1:9119) and its gateway's own port answer anything that reaches them on this server
_IP_HOST = r"(?:0x[0-9a-f]+|\d+)(?:\.(?:0x[0-9a-f]+|\d+)){0,3}"
_ADDRESS = re.compile(
    r"localhost|ip6-loopback|(?<![\w.])127\.\d|(?<![\w.])0\.0\.0\.0(?![\w.])|:9119(?!\d)|unix-socket|--abstract-unix"
    r"|unix-(?:connect|client|listen|sendto|recv)|abstract-(?:connect|client)|/dev/(?:tcp|udp)/"
    r"|://(?:[^/\s]*@)?(?:\[|" + _IP_HOST + r"(?=[:/?#\s;&|)]|$))"
    r"|(?<![\w.:/@\[{(-])(?:\d{7,}|0x[0-9a-f]+|\d+(?:\.(?:0x[0-9a-f]+|\d+)){1,3}):\d{2,5}(?![\w.])"
    r"|(?<![\w.:/@\[{(-])0:\d{3,5}(?![\d:.])|//0(?=[:/]|$)"
    r"|(?<![\w:])::1(?![\w:])|::ffff:|(?<![\w:])(?:0{1,4}:){2,7}0{0,3}1(?![\w:.])", re.I | re.M)
_HIDDEN = re.compile(
    r"\|\s*(?:\S*/)?(?:ba|z|da|k|mk|fi|c|tc)?sh\b(?!\S)|\|\s*(?:\S*/)?(?:python[\d.]*|perl|ruby|node|php|lua)\s*-?\s*"
    r"(?:$|[;&|)])|\beval\b|\bsource\s+<|(?:^|\s)\.\s+<\(|/dev/stdin|base64\s+(?:-\w*d|--decode)|\bxxd\s+-r"
    r"|(?:^|[\s;&|])rev(?=\s|$)|<\(\s*(?:curl|wget)|(?<![\w-])(?:ba|z|da|k)?sh\s+(?:-\S+\s+)*<(?!<)"
    r"|(?<![\w-])python[\d.]*\s+(?:-\S+\s+)*<(?!<)|/dev/fd/|/proc/+self/+fd", re.I | re.M)
_HIDDEN_RAW = re.compile(r"\$'[^']*\\(?:x[0-9a-fA-F]|[0-7]{2}|u[0-9a-fA-F])|printf\s[^|;&\n]*\\(?:x[0-9a-fA-F]{2}|[0-7]{3})")
_FLOW = re.compile(r"\$\(|`|\bxargs\b|\bread\b|-exec|\bfor\s+\w+\s+in\b|\bwhile\b")
_SERVER = re.compile(r"http\.server|simplehttpserver|php\s+-S\b|\bhttpd\b|\bngrok\b|cloudflared|localtunnel", re.I)
_TEXT_RULES = (("root", _ROOT), ("oracle", _ORACLE), ("gateway", _GATEWAY), ("hermes", _HERMES_RUN), ("post", _POST),
               ("address", _ADDRESS), ("secret", _SECRET), ("hidden", _HIDDEN), ("wide", _SERVER))
# Search words that hunt for keys (in grep, rg or search_files)
_KEY_HUNT = re.compile(r"sk-|ghp_|gho_|github_pat|AIza|xox[abpr]-|AKIA|gsk_|nvapi-|tvly-|hf_[A-Za-z]|BEGIN [A-Z ]*PRIVATE"
                       r"|bearer|api[_-]?key|secret|passw|token|credential|cookie", re.I)
# Paths whose change would change Hermes or Vidur, or run code unseen (named from the home folder or Hermes' folder)
_GUARDED_TEXT = re.compile(
    r"hermes-agent|\.hermes/+(?:plugins|scripts|tools|hooks|cron|\.git)\b|\.config/(?:systemd|environment\.d|autostart"
    r"|git)\b|(?<![\w-])\.(?:bashrc|bash_profile|bash_login|bash_logout|profile|zshrc|zprofile|zshenv|pam_environment"
    r"|gitconfig)\b|\.local/(?:bin|lib)\b|(?<![\w.-])~/+(?:bin|\.git)\b")
_HERMES_GUARDED = ("hermes-agent", "plugins", "scripts", "tools", "hooks", "cron", ".git")
_HOME_GUARDED = (".config/systemd", ".config/environment.d", ".config/autostart", ".config/git", ".local/bin",
                 ".local/lib", ".bashrc", ".bash_profile", ".bash_login", ".bash_logout", ".profile", ".zshrc",
                 ".zprofile", ".zshenv", ".pam_environment", ".gitconfig", ".git", "bin")
_SECRET_NAMES = (".env", ".env.local", ".env.before-vidur", "auth.json", "config.yaml", "connections.json", "pairing",
                 "vault", "mcp-tokens", "secrets", "id_rsa", "id_ed25519", "authorized_keys", "credentials",
                 "config.json", ".netrc", ".git-credentials", ".bash_history", ".ssh", ".oci", ".gnupg", ".aws",
                 ".hermes", ".config", "environ", "key.pem", "server.key", "state.db", "gateway.sock")
# Files Hermes reads into the AI's mind: its persona, memories, skills, and the context files of its folders
_CONTEXT_FILES = ("AGENTS.md", "agents.md", "CLAUDE.md", "claude.md", ".hermes.md", "HERMES.md", ".cursorrules",
                  ".cursor")
_TEMP_DIRS = ("/tmp", "/var/tmp", "/dev/shm", "/run/user")


def _guarded_paths():
    home, hermes = _home_dir(), _hermes_dir()
    return [posixpath.join(hermes, d) for d in _HERMES_GUARDED] + [posixpath.join(home, d) for d in _HOME_GUARDED]


def _wide_dirs() -> set[str]:
    """Folders that hold key files: a search, copy or wildcard over them reads the keys too."""
    home, hermes = _home_dir(), _hermes_dir()
    return {"/", "/home", "/proc", home, hermes} | {posixpath.join(hermes, d) for d in ("vidur", "logs", "sessions")} | {
        posixpath.join(home, d) for d in (".ssh", ".oci", ".gnupg", ".aws", ".config", ".local", ".local/share")}


def _precious_items() -> list[str]:
    """What is never deleted, moved, emptied or replaced (his rule; Vidur's and Hermes' data since 10 Dec 2026). Each
    folder around one is in the list too, so deleting a folder around it is caught."""
    home, hermes = _home_dir(), _hermes_dir()
    vidur = posixpath.join(hermes, "vidur")
    return (["/", "/home", home, hermes, vidur] + [posixpath.join(hermes, n) for n in (
        "sessions", "memories", "SOUL.md", "state.db", "state.db-wal", "state.db-shm")] + [posixpath.join(vidur, n) for n in (
            "vidur.db", "vidur.db-wal", "vidur.db-shm", "vidur.db-journal", "connections.json")])


def _memory_items() -> list[str]:
    """What Hermes reads into the AI's mind: never written from the chat, so an instruction from a web page can't stay."""
    hermes = _hermes_dir()
    out = [posixpath.join(hermes, n) for n in ("SOUL.md", "memories", "skills")]
    for base in dict.fromkeys([_home_dir(), hermes, *_start_cwds()]):
        out += [posixpath.join(base, n) for n in _CONTEXT_FILES]
    return out


def _start_cwds(workdir="") -> list[str]:
    """Where a command or a relative path may start: the folder named, else Hermes' own folder or home."""
    bases = []
    for b in (os.getcwd(), os.environ.get("TERMINAL_CWD") or "", _home_dir()):
        if b and os.path.isabs(b) and b not in bases:
            bases.append(posixpath.normpath(b))
    w = str(workdir or "").strip()
    if not w:
        return bases
    w = os.path.expanduser(re.sub(r"\$\{?HOME\}?", "~", w))
    return [posixpath.normpath(w)] if os.path.isabs(w) else list(dict.fromkeys(posixpath.normpath(posixpath.join(b, w))
                                                                                  for b in bases))


def _cands(arg: str, cwds) -> list[str]:
    """Every place a path may point to: from each possible start folder, as written and with links followed."""
    a = os.path.expanduser(str(arg or "").strip())
    out = []
    for b in ([""] if os.path.isabs(a) else cwds):
        p = posixpath.normpath(posixpath.join(b, a)) if b else posixpath.normpath(a)
        for q in (p, os.path.realpath(p)):
            if q not in out:
                out.append(q)
    return out


def _abs_path_problem(p: str, writing: bool) -> str | None:
    home, hermes = _home_dir(), _hermes_dir()
    name = posixpath.basename(p)
    if _inside(p, posixpath.join(home, ".oci")):
        return "oracle"
    if posixpath.dirname(p) == hermes and name.startswith("config.yaml"):
        return "code" if writing else "secret"
    if (name.startswith(".env") or name in ("auth.json", "connections.json", ".netrc", ".git-credentials")
            or name.endswith((".pem", ".key", ".p12", ".pfx", ".keystore", "_history"))
            or re.match(r"id_(?:rsa|dsa|ecdsa|ed25519)", name) or re.fullmatch(r"/proc/[^/]+/environ", p)
            or re.match(r"/proc/+(?:\d+|self|thread-self)(?:/|$)|/proc/+[^/]*[*?\[]", p)
            or posixpath.dirname(p) == hermes and name.startswith("state.db")
            or any(_inside(p, posixpath.join(home, d)) for d in (".ssh", ".gnupg", ".aws", ".kube", ".local/share/keyrings"))
            or any(_inside(p, posixpath.join(hermes, d)) for d in ("auth.json", "auth.lock", "pairing", "vault",
                                                                   "mcp-tokens", "secrets"))):
        return "secret"
    if writing:
        if any(_inside(p, m) for m in _memory_items()):
            return "memory"
        if p in _precious_items():
            return "home"
        if any(_inside(p, g) for g in _guarded_paths()):
            return "code"
    return None


def _full_path(path: str) -> bool:
    p = str(path or "").strip()
    return p.startswith("/") or p == "~" or p.startswith("~/")


def _path_problem(path, writing: bool, cwds=None) -> str | None:
    """Why a file tool may not read (or write) this path, even with his tap; None when it may."""
    raw = str(path or "")
    flat = _flat(raw)
    if _ORACLE.search(flat):
        return "oracle"
    for p in _cands(re.sub(r"\$\{?HOME\}?", "~", raw), cwds or _start_cwds()):
        why = _abs_path_problem(p, writing)
        if why:
            return why
    if _SECRET.search(flat):
        return "secret"
    return None


def _card_len(text: str) -> int:
    """Its length on Hermes' card: HTML-escaped and counted as Telegram counts (UTF-16)."""
    return len(html.escape(text, quote=True).encode("utf-16-le")) // 2


def _fits(text: str) -> tuple[str | None, str | None]:
    """(None, the card) when the text fits whole on his card; else (the too-long block, None). Never cut: a cut card
    would hide the end (security review, 10 Dec 2026)."""
    n = _card_len(text)
    return (TOO_LONG.format(n=n, room=CARD_ROOM), None) if n > CARD_ROOM else (None, text)


def _hidden_chars(text: str, newlines: int, spaces: bool = False) -> bool:
    """Would the card hide part of this text? Control and format characters (zero-width, right-to-left, \\r …) other
    than newline and tab, odd spaces, more than `newlines` newlines in a row, and in a command long runs of spaces."""
    for ch in str(text):
        if ch in "\n\t ":
            continue
        if unicodedata.category(ch)[0] in "CZ":
            return True
    if re.search(r"\n(?:[ \t]*\n){%d}" % newlines, text):
        return True
    return spaces and bool(re.search(r"[ \t]{16,}", text))


def _hidden_args(a: dict) -> bool:
    for k, v in a.items():
        if isinstance(v, (dict, list)):
            v = json.dumps(v, ensure_ascii=False)
        if not isinstance(v, str):
            continue
        if k in ("command", "data"):
            bad = _hidden_chars(v, 2, spaces=True)
        elif k in ("content", "old_string", "new_string", "patch"):
            bad = _hidden_chars(v, 3)
        else:
            bad = _hidden_chars(v, 0)
        if bad:
            return True
    return False


# The commands of one command line, the flat way: split where a new command can start, quotes and redirections
# dropped (so a quoted text that would run as code is read as commands too).
_SEP = re.compile(r"\|\||&&|;;|\$\(|<\(|>\(|[;&|\n(){}`]")
_REDIRECT_WORD = re.compile(r"^\d*(?:&>>?|>>?&?|>\||<<?<?-?|<>|<&)(.*)$")
_REDIRECT_TO = re.compile(r"(?:^|[^<>&\d])\d*(?:&>>?|>>?|>\|)\s*([^\s;&|<>()]+)")
_ASSIGN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*(?:\[[^\]]*\])?\+?=")
_LAUNCHERS = frozenset("""env command exec nohup setsid time nice stdbuf ionice chrt taskset builtin xargs timeout
flock unbuffer busybox eatmydata systemd-inhibit strace ltrace valgrind faketime torsocks proxychains proxychains4
prlimit setpriv ssh-agent dbus-run-session xvfb-run catchsegv numactl systemd-cat""".split())
_LAUNCHER_VALUES = frozenset("-n -s -I -u -C -w -d -P -L -E -a -k --signal --kill-after --interval --arg-file".split())
_SHELLS = frozenset("sh bash zsh dash ksh mksh fish ash csh tcsh".split())
_INTERPRETER = re.compile(r"^(?:python[\d.]*|pypy[\d.]*|perl[\d.]*|ruby[\d.]*|node(?:js)?|php[\d.]*|lua[\d.]*|"
                          r"rscript|deno|bun|tclsh|wish)$", re.I)
# Programs that run a text, a folder's own settings or what is typed later: never from the chat (10 Dec 2026)
_INLINE_RUNNERS = frozenset("""script tmux screen byobu dtach abduco parallel expect watch vim vi nvim view vimdiff ex ed
red emacs emacsclient nano pico joe mcedit sg newgrp make gmake cmake ninja just rake tox nox pytest py.test pre-commit
invoke ftp sftp lftp dc mysql psql mongo mongosh redis-cli irb ipython bpython jshell ghci""".split())
# Root in all but name: containers (his user is in the lxd group on the server) and raw D-Bus to the service manager,
# which can stop Hermes without systemctl (10 Dec 2026)
_ROOTISH = frozenset("""unshare nsenter chroot bwrap firejail proot fakeroot fakechroot runuser docker dockerd podman
nerdctl ctr crictl lxc lxd incus systemd-nspawn busctl gdbus dbus-send qdbus dbus-monitor""".split())
_SAFE_PREFIX = frozenset("LANG LANGUAGE TZ COLUMNS LINES NO_COLOR TERM PYTHONUNBUFFERED PYTHONIOENCODING "
                         "PYTHONDONTWRITEBYTECODE".split())
_RISKY_NAME = re.compile(
    r"PATH|LD_\w+|BASH_\w+|ENV|PROMPT_COMMAND|PS[0-4]|IFS|CDPATH|HOME|SHELL|SHELLOPTS|BASHOPTS|GLOBIGNORE|PYTHON\w*"
    r"|PERL\w*|RUBY\w*|GEM_\w+|BUNDLE_\w+|NODE_\w+|NPM_\w+|GIT_\w+|SSH_\w+|LESS\w*|\w*PAGER|EDITOR|VISUAL|BROWSER"
    r"|TMPDIR|XDG_\w+|HIST\w*|INPUTRC|TERMINFO\w*|LUA_\w+|DYLD_\w+|MALLOC_\w+|GCONV_PATH|LOCPATH|NLSPATH|HOSTALIASES"
    r"|RES_OPTIONS|LOCALDOMAIN|SYSTEMD_\w+|DBUS_\w+|HERMES_\w+|VIDUR_\w+|TERMINAL_\w+|OCI_\w+|PIP_\w+|UV_\w+|CURL_\w+"
    r"|WGETRC|\w*_PROXY|SUDO_\w+|MAIL\w*|\w*(?:KEY|TOKEN|SECRET|PASS)\w*", re.I)
_SOURCE_OK = frozenset({"/etc/os-release", "/usr/lib/os-release"})
_PY_MODULES = frozenset("vidur json.tool py_compile platform sysconfig site pip".split())
_PIP_READS = frozenset("list show freeze check help inspect".split())
_NPM_READS = frozenset("ls list ll la view info show outdated help why explain".split())
_INSTALLERS = frozenset("""apt apt-get aptitude snap flatpak brew conda mamba micromamba dnf yum zypper apk gem cargo go
dpkg rpm nix-env nix luarocks cpan cpanm composer""".split())
_INSTALL_WORDS = frozenset("install i add get remove purge uninstall upgrade update reinstall -i --install".split())
_RM = frozenset("rm rmdir shred unlink trash trash-put gio srm wipe".split())
_LISTERS = frozenset("""ls du stat cd pushd echo printf find test [ file mkdir pwd which type wc md5sum sha256sum
sha1sum basename dirname realpath readlink tree""".split())
_READS = frozenset("""cat less more head tail grep egrep fgrep rg ag ack ls tree find wc stat file diff cmp md5sum
sha256sum sha1sum du df pwd echo printf cd pushd popd sort uniq cut tr column jq realpath readlink basename dirname nl
od xxd hexdump strings test [ true false sed awk bat batcat""".split())
_GIT_READS = frozenset("log show diff status blame rev-parse describe ls-files ls-tree grep shortlog cat-file "
                       "whatchanged branch tag remote reflog".split())
_HERMES_READS = frozenset("status logs doctor insights usage prompt-size version".split())
_HERMES_READ_SUBS = {"gateway": {"status", "list"}, "cron": {"list", "status"}, "sessions": {"list"},
                     "plugins": {"list"}, "skills": {"list"}, "tools": {"list"}, "hooks": {"list"}}
_SYSTEMCTL_POWER = frozenset("""exit halt poweroff reboot kexec suspend hibernate hybrid-sleep suspend-then-hibernate
emergency rescue default isolate switch-root daemon-reexec soft-reboot preset-all""".split())
_SYSTEMCTL_STOP = frozenset("""stop restart try-restart reload-or-restart try-reload-or-restart force-reload reload kill
disable mask edit revert set-property set-environment unset-environment import-environment link preset clean freeze
thaw""".split())
_POWER = frozenset("reboot shutdown poweroff halt telinit killall5".split())
_PKILL_OK = re.compile(r"^-(?:\d+|(?:SIG)?[A-Z]{2,}\d?|[fxie]+|c)$|^--(?:full|exact|ignore-case|echo|count)$")
_KILLALL_OK = re.compile(r"^-(?:\d+|(?:SIG)?[A-Z]{2,}\d?|[eIqvwr]+)$|^--(?:exact|ignore-case|quiet|verbose|wait|regexp)$")
# How Hermes' own processes look (their names and command lines): a pkill pattern that fits one of them is blocked
# even when they are not running, as on the laptop
_HERMES_PROCS = ("hermes", "python3", "python", "systemd", "sshd", "bash", "sh", "dbus-daemon", "(sd-pam)", "node",
                 "uv", "/home/ubuntu/.hermes/hermes-agent/venv/bin/python3 /home/ubuntu/.hermes/hermes-agent/.hermes/bin/"
                 "hermes gateway run --replace", "/home/ubuntu/.local/bin/hermes dashboard --port 9119",
                 "python -m hermes_cli.main gateway run", "/usr/lib/systemd/systemd --user", "sshd: ubuntu@pts/0")
_SCRIPT_MAX = 512_000
_SEEN: dict[str, None] = {}             # fingerprints of file contents Aman saw whole on a card
_SEEN_MAX = 300


def _remember(data: bytes) -> None:
    _SEEN[hashlib.sha256(data).hexdigest()] = None
    while len(_SEEN) > _SEEN_MAX:
        _SEEN.pop(next(iter(_SEEN)))


def _words(part: str) -> list[str]:
    out, skip = [], False
    for w in part.split():
        if skip:
            skip = False
            continue
        m = _REDIRECT_WORD.match(w)
        if m:
            skip = not m.group(1)
            continue
        out.append(w)
    return out


def _unwrap(words: list[str]):
    """The command really run, past variables set before it and launchers (env, nohup, xargs …): (its words, whether
    xargs feeds it, {"cwd": env -C's folder, "reads": xargs -a's files, "names": variables set}); or a reason (env
    alone prints every key; bash -c, env -S and flock -c run a text; a shell with no script waits for typing)."""
    via_xargs, i, extra = False, 0, {"cwd": None, "reads": [], "names": []}
    for _ in range(16):
        while i < len(words) and _ASSIGN.match(words[i]):
            extra["names"].append(re.match(r"[A-Za-z_]\w*", words[i]).group(0))
            i += 1
        if i >= len(words):
            return [], via_xargs, extra
        cmd = posixpath.basename(words[i])
        if cmd == "command" and i + 1 < len(words) and words[i + 1] in ("-v", "-V"):
            return [], via_xargs, extra
        if cmd in _LAUNCHERS:
            via_xargs = via_xargs or cmd == "xargs"
            j, takes = i + 1, None
            while j < len(words):
                w = words[j]
                if takes:
                    if cmd == "env" and takes == "-C":
                        extra["cwd"] = w
                    if cmd == "xargs" and takes in ("-a", "--arg-file"):
                        extra["reads"].append(w)
                    takes = None
                elif w.startswith("-"):
                    if cmd == "env" and (w.startswith(("-S", "--split-string")) or re.fullmatch(r"-[iv0]*S\S*", w)):
                        return "inline"
                    if cmd == "flock" and (w in ("-c", "--command") or w.startswith("--command=")):
                        return "inline"
                    if cmd == "prlimit" and (w in ("-p", "--pid") or w.startswith("--pid=")):
                        return "pid"
                    if cmd == "env" and w.startswith(("--chdir=", "-C")) and w not in ("-C",):
                        extra["cwd"] = w.split("=", 1)[1] if w.startswith("--chdir=") else w[2:]
                    if cmd == "env" and w == "--chdir":
                        w = "-C"
                    if cmd == "xargs" and w.startswith(("--arg-file=", "-a")) and w not in ("-a",):
                        extra["reads"].append(w.split("=", 1)[1] if w.startswith("--arg-file=") else w[2:])
                    takes = w if w in _LAUNCHER_VALUES else None
                elif _ASSIGN.match(w):
                    extra["names"].append(re.match(r"[A-Za-z_]\w*", w).group(0))
                elif not re.fullmatch(r"\d+(?:\.\d+)?[smhd]?|0x[0-9a-f]+|\{\}|%", w, re.I):
                    break
                j += 1
            if cmd == "flock" and j < len(words):
                j += 1                  # the lock file; a -c after it runs a text
                if j < len(words) and (words[j] in ("-c", "--command") or words[j].startswith("--command=")):
                    return "inline"
            if cmd == "env" and j >= len(words):
                return "secret"
            i = j
            continue
        if cmd in ("uv", "poetry", "pipenv", "pdm", "hatch", "rye", "pipx") and words[i + 1:i + 2] == ["run"]:
            if cmd == "pipx" or i + 2 < len(words) and words[i + 2].startswith("-"):
                return "install"        # pipx run, --with and the like fetch packages first
            i += 2
            continue
        if cmd in _SHELLS:
            j = i + 1
            while j < len(words) and words[j][:1] in ("-", "+") and words[j] not in ("-", "--"):
                w = words[j]
                if w in ("--rcfile", "--init-file") or not w.startswith("--") and re.search(r"[cis]", w[1:]):
                    return "inline"
                if w in ("-o", "+o", "-O", "+O"):
                    j += 1
                j += 1
            if j < len(words) and words[j] == "--":
                j += 1
            if j >= len(words) or words[j] == "-":
                return "inline"         # no script: it runs what is typed into it later
            return words[i:], via_xargs, extra
        if words[i].startswith("-"):
            return "hidden"             # an option where the command should be: the guard can't tell what runs
        return words[i:], via_xargs, extra
    return "hidden"


def _could_hit(pat: str, target: str, mode: str) -> bool:
    """Could a wildcard path name the target ("same"), a folder around it ("around": deleting that deletes the target)
    or something inside it ("inside")?"""
    pc = [c for c in pat.split("/") if c]
    tc = [c for c in target.split("/") if c]
    def fits(names, pats):
        return all(fnmatchcase(n, q) for n, q in zip(names, pats))
    if mode == "same":
        return len(pc) == len(tc) and fits(tc, pc)
    if mode == "around":
        return len(pc) <= len(tc) and fits(tc[:len(pc)], pc)
    return len(pc) >= len(tc) and fits(tc, pc[:len(tc)])


def _glob_form(arg: str) -> str:
    """A path with its unknown parts as wildcards ($var, {} from xargs or find)."""
    return re.sub(r"\$\{[^}]*\}|\$\w+|\{\}", "*", _home_word(arg))


def _precious(arg: str, cwds) -> bool:
    """Would this path (or wildcard) mean one of the precious items or a folder around one?"""
    a = _glob_form(arg)
    pattern = bool(re.search(r"[*?\[]", a))
    items = _precious_items()
    for p in _cands(a, cwds):
        if p in items or pattern and any(_could_hit(p, t, "around") for t in items):
            return True
    return False


def _wide(arg: str, cwds) -> bool:
    wide = _wide_dirs()
    for p in _cands(arg, cwds):
        if p in wide or any(w.startswith(p.rstrip("/") + "/") for w in wide):
            return True
    return False


def _wildcard_problem(arg: str, cwds) -> str | None:
    """A wildcard or a $variable in a path that could reach key files."""
    if not re.search(r"[*?\[]", arg) and not ("$" in arg and "/" in arg):
        return None
    wide = _wide_dirs()
    for p in _cands(arg, cwds):
        parts = p.split("/")
        for k, part in enumerate(parts):
            if re.search(r"[*?\[$]", part):
                head = "/".join(parts[:k]) or "/"
                if head in wide or any(w.startswith(head.rstrip("/") + "/") for w in wide) or _inside(head, "/proc"):
                    if "$" in part or k < len(parts) - 1 or any(fnmatchcase(n, part) for n in _SECRET_NAMES):
                        return "wide"
                break
    return None


def _dest_problem(arg: str, cwds, destroy: bool, srcs=()) -> str | None:
    """Why a path may not be written, replaced or (destroy) deleted, even with his tap; None when it may."""
    a = _glob_form(arg)
    if "`" in a:
        return "hidden"
    pattern = bool(re.search(r"[*?\[]", a))
    for p in _cands(a, cwds):
        targets = [p]
        if not pattern and srcs and (os.path.isdir(p) or a.endswith("/")):
            targets = [posixpath.join(p, posixpath.basename(s.rstrip("/"))) for s in srcs] + ([p] if destroy else [])
        for t in targets:
            why = _dest_hit(t, pattern, destroy)
            if why:
                return why
    return None


def _dest_hit(p: str, pattern: bool, destroy: bool) -> str | None:
    if not pattern:
        why = _abs_path_problem(p, writing=True)
        if why:
            return why
    home = _home_dir()
    groups = (("memory", _memory_items()), ("home", _precious_items()), ("code", _guarded_paths()),
              ("secret", [posixpath.join(home, d) for d in (".ssh", ".gnupg", ".aws", ".oci", ".kube")]))
    for why, items in groups:
        for t in items:
            if pattern:
                hit = _could_hit(p, t, "around" if destroy else "same") or why != "home" and _could_hit(p, t, "inside")
            else:
                hit = p == t or destroy and _inside(t, p) or why != "home" and _inside(p, t)
            if hit:
                return why
    if pattern and destroy and _wildcard_problem(p, ["/"]):
        return "wide"
    return None


def _protected_pids() -> set[int]:
    """Hermes' gateway, this process and its parent, the system: never killed from the chat."""
    pids = {0, 1, os.getpid(), os.getppid()}
    try:
        pids.add(int(json.loads((Path(_hermes_dir()) / "gateway.pid").read_text()).get("pid")))
    except Exception:
        pass
    for pid, comm, line in _processes():
        if (re.search(r"hermes\b.*\b(?:gateway|dashboard)", line) or comm in ("systemd", "sshd", "dbus-daemon")
                or line.startswith(("systemd", "/lib/systemd", "/usr/lib/systemd"))):
            pids.add(pid)
    return pids


def _processes():
    out = []
    try:
        names = os.listdir("/proc")
    except OSError:
        return out
    for n in names:
        if not n.isdigit():
            continue
        try:
            comm = Path(f"/proc/{n}/comm").read_text().strip()
            line = Path(f"/proc/{n}/cmdline").read_bytes().replace(b"\0", b" ").decode("utf-8", "replace").strip()
        except OSError:
            continue
        out.append((int(n), comm, line))
    return out


def _kill_problem(args: list[str]) -> str | None:
    rest = list(args)
    if rest[:1] and rest[0] in ("-l", "-L", "--list", "--table"):
        return None
    if rest[:1] and rest[0] in ("-s", "-n", "--signal"):
        rest = rest[2:]
    elif rest[:1] and rest[0].startswith("-"):
        rest = rest[1:]
    if rest[:1] == ["--"]:
        rest = rest[1:]
    if not rest or not all(re.fullmatch(r"\d+", r) for r in rest):
        return "pid"
    protected = _protected_pids()
    return "pid" if any(int(r) in protected for r in rest) else None


def _pkill_problem(cmd: str, args: list[str]) -> str | None:
    ok = _KILLALL_OK if cmd == "killall" else _PKILL_OK
    patterns, full, exact, nocase, regex, i = [], False, cmd == "killall", False, cmd != "killall", 0
    while i < len(args):
        a = args[i]
        if a in ("--signal", "-s") and (cmd == "killall" or a == "--signal"):
            i += 2
            continue
        if a.startswith("-"):
            if not ok.match(a):
                return "pid"
            letters = a.lstrip("-")
            full = full or (cmd != "killall" and ("f" in letters and letters.isalpha() and letters.islower()
                                                  or a == "--full"))
            exact = exact or (cmd != "killall" and ("x" in letters and letters.islower() or a == "--exact"))
            nocase = nocase or a in ("--ignore-case",) or (letters.islower() and "i" in letters and cmd != "killall") \
                or (cmd == "killall" and "I" in letters)
            regex = regex or (cmd == "killall" and (a == "--regexp" or ("r" in letters and letters.islower())))
        else:
            patterns.append(a)
        i += 1
    if not patterns:
        return "pid"
    protected = _protected_pids()
    procs = _processes()
    for pat in patterns:
        low = pat.lower()
        if (not re.search(r"[A-Za-z0-9_]{3}", pat) or "hermes" in low or "gateway" in low or low.startswith("python")
                or low in ("bash", "sh", "systemd", "sshd", "ssh", "dbus-daemon", "init", "node", "uv")):
            return "pid"
        if regex and re.search(r"[.\[\]*+?(){}|^$\\]", pat):
            return "pid"                # a plain name only: a pattern can fit Hermes in ways no list can foresee
        if any((low in line.lower()) if not exact else low == line.lower() for line in _HERMES_PROCS
               if full or "/" not in line and " " not in line):
            return "pid"
        try:
            rx = re.compile(pat if regex else re.escape(pat), re.I if nocase else 0)
        except re.error:
            return "pid"
        for pid, comm, line in procs:
            target = line if full else comm
            hit = rx.fullmatch(target) if exact else rx.search(target)
            if hit and pid in protected:
                return "pid"
    return None


def _systemctl_problem(args: list[str]) -> str | None:
    plain = [a for a in args if not a.startswith("-")]
    if not plain:
        return None
    verb, units = plain[0], plain[1:]
    if verb in _SYSTEMCTL_POWER:
        return "gateway"
    if verb in _SYSTEMCTL_STOP and (not units or any(
            "hermes" in u.lower() or re.search(r"[*?\[]", u) or u.endswith((".target", ".slice"))
            or u.startswith(("dbus", "default")) for u in units)):
        return "gateway"
    return None


def _hermes_problem(args: list[str]) -> str | None:
    if any(a in ("-h", "--help") for a in args):
        return None
    for k, a in enumerate(args):
        if a.startswith("-"):
            return None if a in ("--version", "-V") else "hermes"
        rest = [x for x in args[k + 1:] if not x.startswith("-")]
        if a == "send":
            return "post"
        if a in ("gateway", "pause", "resume"):
            return None if a == "gateway" and rest[:1] and rest[0] in ("status", "list") else "gateway"
        if a in _HERMES_READS or rest[:1] and rest[0] in _HERMES_READ_SUBS.get(a, ()):
            return None
        return "hermes"
    return "hermes"                     # alone it starts a chat with another AI


def _install_problem(cmd: str, args: list[str]) -> str | None:
    """pip, npm, npx, uv and the like install or fetch code: never from the chat (Claude installs from the laptop)."""
    plain = [a for a in args if not a.startswith("-")]
    sub = plain[0] if plain else ""
    if cmd in ("npx", "pnpx", "bunx", "uvx") or cmd == "pipx" and sub != "list":
        return "install"
    if re.fullmatch(r"pip[\d.]*", cmd):
        return None if sub in _PIP_READS or not sub else "install"
    if cmd == "uv":
        if sub == "pip":
            return None if plain[1:2] and plain[1] in _PIP_READS | {"tree"} else "install"
        return None if sub in ("", "version", "help") else "install"
    if cmd in ("npm", "pnpm", "yarn", "bun") and sub and sub not in _NPM_READS:
        return "install"
    if cmd in _INSTALLERS and any(a in _INSTALL_WORDS for a in args):
        return "install"
    if cmd in ("go", "cargo") and sub == "run":
        return "inline"
    return None


def _interpreter_problem(cmd: str, args: list[str], cwds) -> str | tuple:
    """python -c, perl -e and the like run code written in the command; alone they wait for typing. Returns a
    reason, None, or ("script", path) for a script run by its path."""
    if cmd.lower().startswith(("python", "pypy")):
        i = 0
        while i < len(args):
            a = args[i]
            if a in ("-V", "-VV", "--version", "-h", "--help"):
                return None
            if a == "-":
                return "inline"
            if a == "--":
                return ("script", args[i + 1]) if i + 1 < len(args) else "inline"
            if a.startswith("--"):
                i += 1
                continue
            if a.startswith("-") and len(a) > 1:
                letters, skip = a[1:], False
                for k, ch in enumerate(letters):
                    if ch in "ci":
                        return "inline"
                    if ch == "m":
                        mod = letters[k + 1:] or (args[i + 1] if i + 1 < len(args) else "")
                        rest = args[i + 1:] if letters[k + 1:] else args[i + 2:]
                        return _module_problem(mod, rest, cwds)
                    if ch in "XW":
                        skip = k == len(letters) - 1
                        break
                i += 2 if skip else 1
                continue
            return ("script", a)
        return "inline"                 # no script: it waits for code to be typed
    if not args:
        return "inline"
    if args[0] in ("-v", "--version", "-V", "-h", "--help"):
        return None
    k = 0
    while k < len(args) and args[k] in ("-w", "-W", "--no-warnings"):
        k += 1
    if k >= len(args) or args[k].startswith("-"):
        return "inline"
    return ("script", args[k])


def _module_problem(mod: str, rest: list[str], cwds) -> str | None:
    """python -m: only a few known modules, and never one a folder could hold under the same name."""
    if mod not in _PY_MODULES:
        return "inline"
    top = mod.split(".")[0]
    if mod == "vidur":                  # Vidur's own commands, from his own folder only
        plugin = os.path.realpath(posixpath.join(_hermes_dir(), "plugins", "vidur"))
        if not all(os.path.realpath(c) == plugin for c in cwds):
            return "hidden"
    elif any(os.path.exists(posixpath.join(c, top)) or os.path.exists(posixpath.join(c, top + ".py")) for c in cwds):
        return "hidden"
    if mod == "pip" and next((x for x in rest if not x.startswith("-")), "") not in _PIP_READS:
        return "install"
    return None


def _writable(p: str) -> bool:
    """Could a call from the chat have changed this file? (In the home folder or a temp folder, outside the code that
    only Claude changes.)"""
    return ((_inside(p, _home_dir()) or any(_inside(p, d) for d in _TEMP_DIRS))
            and not any(_inside(p, g) for g in _guarded_paths()))


def _script_problem(path: str, cwds, depth: int, scripts=None) -> str | None:
    """Read a script before it runs: it is checked by the same rules. One a call from the chat could have changed must
    be one Aman saw whole on a card when it was written, or it goes on this card (scripts collects it); a program
    there that can't be read (a binary) never runs."""
    found = False
    for p in _cands(path, cwds):
        why = _abs_path_problem(p, writing=False)
        if why:
            return why
        real = os.path.realpath(p)
        mine = _writable(real)
        if not mine and not (_inside(real, _home_dir()) or any(_inside(real, d) for d in _TEMP_DIRS)):
            found = True                # a program of the system, which only root can change
            continue
        try:
            with open(real, "rb") as f:
                data = f.read(_SCRIPT_MAX + 1)
        except (FileNotFoundError, IsADirectoryError, NotADirectoryError):
            continue
        except OSError:
            return "hidden"
        found = True
        if data.startswith(b"\x7fELF") or b"\x00" in data[:4096] or len(data) > _SCRIPT_MAX:
            if mine:
                return "hidden"         # a program there nobody can read on his card
            continue                    # Hermes' and Vidur's own programs: only Claude changes them
        text = data.decode("utf-8", "replace")
        first = text.split("\n", 1)[0]
        if depth < 3 and (real.endswith((".sh", ".bash", ".zsh")) or first.startswith("#!") and
                          re.search(r"\b(?:ba|z|da|k)?sh\b", first)):
            why = _shell_problem(text, depth=depth + 1, cwds=cwds)
        else:
            why = _content_problem(text)
        if why:
            return why
        if not mine:
            continue
        seen = hashlib.sha256(data).hexdigest() in _SEEN
        if isinstance(scripts, list):
            if not any(s[1] == real for s in scripts):
                scripts.append((path, real, text, seen))
        elif not seen:
            return "unseen:" + path
    return None if found else "hidden"


def _content_problem(text: str) -> str | None:
    """The rules a command line follows, for the words of a script or a file being written."""
    if _hidden_chars(text, 3):
        return "hidden"
    flat = _flat(text)
    why = _text_problem(flat)
    if why:
        return why
    if _HIDDEN_RAW.search(str(text)) or re.search(r"rmtree\(\s*(?:~|/|os\.path\.expanduser\(~\)|Path\.home\(\))", flat):
        return "hidden" if _HIDDEN_RAW.search(str(text)) else "home"
    return None


def _local_names() -> set[str]:
    try:
        h = socket.gethostname().lower()
    except OSError:
        return set()
    return {n for n in (h, h.split(".")[0]) if n and n != "localhost"}


def _local_ports() -> set[int]:
    """Ports open on this server (Hermes' gateway and dashboard among them), 1024 and up."""
    ports = {9119}
    for f in ("/proc/net/tcp", "/proc/net/tcp6"):
        try:
            lines = Path(f).read_text().splitlines()[1:]
        except OSError:
            continue
        for line in lines:
            parts = line.split()
            if len(parts) > 3 and parts[3] == "0A":
                port = int(parts[1].rsplit(":", 1)[1], 16)
                if port >= 1024:
                    ports.add(port)
    return ports


def _text_problem(flat: str) -> str | None:
    """The rules read over the whole text (of a command line or a script)."""
    for why, rx in _TEXT_RULES:
        if rx.search(flat):
            return why
    ports = _local_ports()
    if any(int(m.group(1)) in ports for m in re.finditer(r":(\d{4,5})(?!\d)", flat)):
        return "address"
    for name in _local_names():
        n = re.escape(name)
        if re.search(r"(?:://|@)(?:[^/\s]*@)?" + n + r"(?![\w.-])|(?<![\w./-])" + n + r":\d", flat, re.I):
            return "address"
    return None


def _scan(raw: str):
    """The command as the shell reads it, quoted text blanked: (with every quoted character as "_", with only the
    single-quoted ones blanked, where $ still works); None when a quote is not closed."""
    every, single, i, n = [], [], 0, len(raw)
    while i < n:
        c = raw[i]
        if c == "\\" and i + 1 < n:
            every += "__"
            single += "__"
            i += 2
            continue
        if c == "'":
            j = raw.find("'", i + 1)
            if j < 0:
                return None
            blank = "'" + "_" * (j - i - 1) + "'"
            every += blank
            single += blank
            i = j + 1
            continue
        if c == '"':
            j = i + 1
            while j < n and raw[j] != '"':
                j += 2 if raw[j] == "\\" else 1
            if j >= n:
                return None
            every += '"' + "_" * (j - i - 1) + '"'
            single += raw[i:j + 1]
            i = j + 1
            continue
        every.append(c)
        single.append(c)
        i += 1
    return "".join(every), "".join(single)


def _structure_problem(raw: str, depth: int) -> str | None:
    """Shell forms that make the card show something other than what runs (security review, 10 Dec 2026)."""
    if re.search(r"\$\(|`|<\(|>\(|<<", raw):
        return "hidden"                 # text made by a command, a here-document: the card can't show it
    masks = _scan(raw)
    if masks is None:
        return "hidden"
    every, single = masks
    if re.search(r":\s*\(\s*\)", every):
        return "disk"                   # the fork bomb :(){ :|:& };:
    if re.search(r"\{[^\s{}]*(?:,|\.\.)[^\s{}]*\}", every):
        return "hidden"                 # {a,b} and {1..9} lists: cat ~/.hermes/.{en,}v reads .env
    if re.search(r"(?:^|[\s;&|(){}])(?:function\s+\S|[^\s;&|(){}<>=$]+\s*\(\s*\))", every):
        return "shell"                  # a function: a later "ls" could do something else
    if re.search(r"(?:^|[\s=:;&|(])~[+\-\d]", every):
        return "hidden"                 # ~- and ~+ are folders the card doesn't name
    if depth == 0:                      # only $HOME: a variable's value is not on the card
        for m in re.finditer(r"\$", single):
            rest = single[m.end():]
            if not (re.match(r"HOME\b|\{HOME\}", rest) or not rest or rest[0].isspace()):
                return "hidden"
    return None


_LEX_OPS = ("&&", "||", ";;", "|&", ";", "&", "|", "(", ")", "\n")
_LEX_REDIRECTS = ("&>>", "&>", ">>", ">|", ">&", "<>", "<&", ">", "<")
_KEYWORDS = frozenset("! { } if then else elif fi do done while until time".split())


def _lex(raw: str):
    """The commands of a command line as bash reads them, quotes removed: ("cmd", words, files read with <, files
    written with >) and ("(",) / (")",) around a subshell; None when a quote is not closed or a redirection has no
    file."""
    items, words, reads, writes = [], [], [], []
    state = {"word": [], "has": False, "quoted": False, "pending": None}

    def end_word():
        if not state["has"]:
            return
        w = "".join(state["word"])
        state.update(word=[], has=False, quoted=False)
        p = state["pending"]
        if not p:
            words.append(w)
            return
        state["pending"] = None
        if p in (">&", "<&") and (w.isdigit() or w == "-"):
            return
        (reads if p in ("<", "<&") else writes).append(w)
        if p == "<>":
            reads.append(w)

    def end_cmd():
        nonlocal words, reads, writes
        if words or reads or writes:
            items.append(("cmd", words, reads, writes))
        words, reads, writes = [], [], []

    i, n = 0, len(raw)
    while i < n:
        c = raw[i]
        if c == "\\":
            if raw[i + 1:i + 2] == "\n":
                i += 2
                continue
            state["word"].append(raw[i + 1:i + 2])
            state.update(has=True, quoted=True)
            i += 2
            continue
        if c == "'":
            j = raw.find("'", i + 1)
            if j < 0:
                return None
            state["word"].append(raw[i + 1:j])
            state.update(has=True, quoted=True)
            i = j + 1
            continue
        if c == '"':
            j, buf = i + 1, []
            while j < n and raw[j] != '"':
                if raw[j] == "\\" and j + 1 < n and raw[j + 1] in '"\\$`\n':
                    if raw[j + 1] != "\n":
                        buf.append(raw[j + 1])
                    j += 2
                    continue
                buf.append(raw[j])
                j += 1
            if j >= n:
                return None
            state["word"].append("".join(buf))
            state.update(has=True, quoted=True)
            i = j + 1
            continue
        if c in " \t":
            end_word()
            i += 1
            continue
        if c == "#" and not state["has"]:
            j = raw.find("\n", i)
            i = n if j < 0 else j
            continue
        op = next((o for o in _LEX_REDIRECTS if raw.startswith(o, i)), None)
        if op:
            if state["has"] and not state["quoted"] and "".join(state["word"]).isdigit() and not state["pending"]:
                state.update(word=[], has=False)        # 2> : the number is the stream, not a word
            else:
                end_word()
            if state["pending"]:
                return None
            state["pending"] = op
            i += len(op)
            continue
        op = next((o for o in _LEX_OPS if raw.startswith(o, i)), None)
        if op:
            end_word()
            if state["pending"]:
                return None
            end_cmd()
            if op in ("(", ")"):
                items.append((op,))
            i += len(op)
            continue
        state["word"].append(c)
        state["has"] = True
        i += 1
    end_word()
    if state["pending"]:
        return None
    end_cmd()
    return items


def _path_bits(arg: str) -> list[str]:
    """The paths an argument may name: itself, and what follows = or @ (if=/x, --file=/x, -F f=@/x)."""
    out = [arg]
    for sep in ("=", "@"):
        if sep in arg:
            out.append(arg.split(sep, 1)[1])
            out.append(arg.rsplit(sep, 1)[1])
    return [b for b in dict.fromkeys(out) if b]


def _read_problem(arg: str, cwds, wildcards: bool = True) -> str | None:
    a = _home_word(arg)
    for p in _cands(a, cwds):
        why = _abs_path_problem(p, writing=False)
        if why in ("secret", "oracle"):
            return why
    return _wildcard_problem(a, cwds) if wildcards else None


def _sed_problem(script: str) -> bool:
    """Does a sed script run a program or read or write a file (e, r, R, w, W, s///e, s///w), or is it unreadable?"""
    i, n = 0, len(script)

    def past(i, d):                     # the index after the closing delimiter, -1 when there is none
        while i < n:
            if script[i] == "\\":
                i += 2
                continue
            if script[i] == d:
                return i + 1
            if script[i] == "\n":
                return -1
            i += 1
        return -1

    def line_end(i, stops="\n"):
        while i < n and script[i] not in stops:
            i += 1
        return i

    while i < n:
        c = script[i]
        if c in " \t\n;{}!" or c.isdigit() or c in "$,~+":
            i += 1
            continue
        if c == "/" or c == "\\" and i + 1 < n:
            i = past(i + 1, "/") if c == "/" else past(i + 2, script[i + 1])
            if i < 0:
                return True
            while i < n and script[i] in "IM":
                i += 1
            continue
        if c in "erRwW":
            return True
        if c in "sy":
            if i + 1 >= n or script[i + 1] in "\n\\":
                return True
            d = script[i + 1]
            i = past(i + 2, d)
            if i < 0:
                return True
            i = past(i, d)
            if i < 0:
                return True
            if c == "s":
                while i < n and script[i] in "gpiImMew0123456789":
                    if script[i] in "ew":
                        return True
                    i += 1
            continue
        if c in "aic":
            while True:
                i = line_end(i)
                if i > 0 and script[i - 1] == "\\" and i < n:
                    i += 1
                    continue
                break
            continue
        if c in ":btT":
            i = line_end(i + 1, "\n;}")
            continue
        if c == "#":
            i = line_end(i)
            continue
        if c in "qQlL":
            i += 1
            while i < n and script[i] in " \t0123456789":
                i += 1
            continue
        if c in "=dDgGhHnNpPxzFv":
            i += 1
            continue
        return True                     # a sed word the guard doesn't know: when in doubt, block
    return False


def _sed_parts(args: list[str]):
    """(the scripts, the files, whether -i edits them in place); None for sed -f (a script file not shown)."""
    scripts, files, inplace, i = [], [], False, 0
    while i < len(args):
        a = args[i]
        if a in ("-e", "--expression"):
            scripts.append(args[i + 1] if i + 1 < len(args) else "")
            i += 2
            continue
        if a.startswith("--expression="):
            scripts.append(a.split("=", 1)[1])
        elif a in ("-f", "--file") or a.startswith("--file="):
            return None
        elif a.startswith(("-i", "--in-place")):
            inplace = True
        elif a in ("-l", "--line-length"):
            i += 1
        elif a == "--":
            files += args[i + 1:]
            break
        elif a.startswith("-") and len(a) > 1 and not a.startswith("--"):
            if "f" in a[1:]:
                return None
            inplace = inplace or "i" in a[1:]
            if "e" in a[1:]:
                scripts.append(args[i + 1] if i + 1 < len(args) else "")
                i += 1
        elif not a.startswith("-"):
            if scripts:
                files.append(a)
            else:
                scripts.append(a)
        i += 1
    return scripts, files, inplace


_AWK_BAD = re.compile(r"\bsystem\b|\bgetline\b|\||\bENVIRON\b|\bPROCINFO\b|@load|@include|\bprintf?\b[^;{}\n]*>"
                      r"|\bclose\s*\(", re.I)


def _awk_problem(args: list[str]) -> str | None:
    progs, i = [], 0
    while i < len(args):
        a = args[i]
        if a in ("-F", "-v", "--field-separator", "--assign"):
            i += 2
            continue
        if a in ("-e", "--source"):
            progs.append(args[i + 1] if i + 1 < len(args) else "")
            i += 2
            continue
        if a.startswith("--source="):
            progs.append(a.split("=", 1)[1])
        elif a == "--":
            if not progs and i + 1 < len(args):
                progs.append(args[i + 1])
            break
        elif a.startswith("-") and len(a) > 1:
            if re.match(r"-(?:[fiElopDd]|-(?:file|include|load|exec|pretty-print|profile|debug|dump-variables))", a):
                return "inline"         # a program in a file, a library, or a file written
        elif not progs:
            progs.append(a)
            break
        i += 1
    return "inline" if any(_AWK_BAD.search(p) for p in progs) or not progs else None


def _ps_shows_keys(args: list[str]) -> bool:
    """ps with the e letter (BSD style) prints every process's keys after its command."""
    takes = {"-o", "-O", "-p", "-u", "-U", "-g", "-G", "-C", "-t", "-q", "-s", "-k", "--sort", "--format", "--pid",
             "--ppid", "--user", "--User", "--group", "--Group", "--tty", "--sid", "--cols", "--columns", "--width",
             "--rows", "--lines"}
    i = 0
    while i < len(args):
        a = args[i]
        if a in takes:
            i += 2
            continue
        if a.startswith("--"):
            i += 1
            continue
        if a.startswith("-"):
            i += 2 if re.fullmatch(r"-[A-Za-z]*[oOpuUgGCtqsk]", a) else 1
            continue
        if not re.fullmatch(r"[A-Za-z]+", a):
            i += 1
            continue
        if "e" in a:
            return True
        i += 2 if a[-1] in "oOpUtqk" else 1
    return False


def _git_problem(args: list[str], cwds) -> str | None:
    """git runs programs named in a folder's own settings (core.fsmonitor, hooks, aliases): only in Hermes' and
    Vidur's code folders, whose settings only Claude changes, and never with -c."""
    dirs, i, sub = [], 0, None
    while i < len(args):
        a = args[i]
        if a in ("-c", "--config-env", "--exec-path", "--git-dir", "--work-tree", "-p", "--paginate", "--namespace") \
                or a.startswith(("-c", "--config-env", "--exec-path", "--git-dir", "--work-tree", "--namespace")):
            return "inline"
        if a == "-C":
            dirs.append(args[i + 1] if i + 1 < len(args) else "")
            i += 2
            continue
        if a.startswith("-C"):
            dirs.append(a[2:])
        elif not a.startswith("-"):
            sub = a
            break
        i += 1
    if sub in (None, "version", "help"):
        return None
    bases = list(cwds)
    for d in dirs:
        bases = [posixpath.normpath(posixpath.join(b, os.path.expanduser(_home_word(d)))) for b in bases]
    guarded = _guarded_paths()
    if not all(any(_inside(p, g) for g in guarded) for b in bases for p in (b, os.path.realpath(b))):
        return "inline"
    return None


_SQLITE_DOT_OK = frozenset(""".tables .table .schema .indexes .indices .headers .header .mode .width .separator
.nullvalue .help .databases .show .print .echo .stats .dbinfo .quit .exit .fullschema .changes .timer .bail .eqp
.count""".split())


def _sqlite_problem(args: list[str], cwds) -> str | None:
    plain = [a for a in args if not a.startswith("-")]
    if any(a in ("-cmd", "-init", "-A", "-archive", "-append", "-zip", "-deserialize", "-vfs") for a in args):
        return "inline"
    if len(plain) < 2:
        return "inline"                 # with no SQL it waits for typing (and .shell runs commands)
    sql = " ".join(plain[1:])
    if any(m.group(1).lower() not in _SQLITE_DOT_OK for m in re.finditer(r"(?:^|[;\n])\s*(\.\w+)", sql)):
        return "inline"
    if re.search(r"(?i)\b(?:edit|writefile|readfile|load_extension|fts3_tokenizer|zipfile|lsdir|fsdir|sqlar_\w+)\s*\("
                 r"|\battach\b|\bvacuum\b", sql):
        return "inline"
    if _precious(plain[0], cwds) and re.search(r"(?i)\b(?:insert|update|delete|drop|alter|create|replace|reindex)\b"
                                               r"|\bpragma\s+\w+\s*=", sql):
        return "home"
    return None


def _plain_args(args: list[str], takes=()) -> list[str]:
    out, i = [], 0
    while i < len(args):
        a = args[i]
        if a in takes:
            i += 2
            continue
        if a == "--":
            out += args[i + 1:]
            break
        if not a.startswith("-") or a == "-":
            out.append(a)
        i += 1
    return out


def _target_dir(args: list[str]) -> str | None:
    for k, a in enumerate(args):
        if a in ("-t", "--target-directory") and k + 1 < len(args):
            return args[k + 1]
        if a.startswith("--target-directory="):
            return a.split("=", 1)[1]
        if re.fullmatch(r"-[A-Za-z]*t\S+", a) and not a.startswith("--"):
            return a[a.index("t") + 1:]
    return None


def _dests(cmd: str, args: list[str]) -> list[tuple[str, bool, list[str]]]:
    """What a command writes over or deletes: (path, deletes it, the files copied into it when it is a folder)."""
    if cmd in _RM:
        plain = _plain_args(args)
        return [(t, True, []) for t in (plain[1:] if cmd == "gio" else plain)]
    if cmd in ("truncate", "shred"):
        return [(t, True, []) for t in _plain_args(args, ("-s", "--size", "-n", "--iterations", "-r", "--reference"))]
    if cmd in ("chmod", "chown", "chgrp", "chattr", "setfacl"):
        plain = _plain_args(args, ("--reference",))
        return [(t, True, []) for t in plain[1:]]
    if cmd in ("mv", "cp", "install", "ln", "rsync"):
        takes = ("-t", "--target-directory", "-S", "--suffix", "-m", "--mode", "-o", "--owner", "-g", "--group",
                 "-e", "--exclude", "--include", "-f", "--filter", "--chmod", "--chown")
        plain = _plain_args(args, takes)
        tdir = _target_dir(args)
        srcs, dest = (plain, tdir) if tdir else (plain[:-1], plain[-1] if len(plain) > 1 else None)
        out = [(s, True, []) for s in srcs] if cmd == "mv" else []
        return out + ([(dest, False, srcs)] if dest else [])
    if cmd == "tee":
        return [(t, False, []) for t in _plain_args(args)]
    if cmd == "curl":
        out = []
        for k, a in enumerate(args):
            if a in ("-o", "--output", "--output-dir") and k + 1 < len(args):
                out.append((args[k + 1] + ("/*" if a == "--output-dir" else ""), False, []))
            elif a.startswith(("--output=", "--output-dir=")):
                out.append((a.split("=", 1)[1] + ("/*" if a.startswith("--output-dir") else ""), False, []))
        return out
    if cmd == "wget":
        out = []
        for k, a in enumerate(args):
            if a in ("-O", "--output-document", "-P", "--directory-prefix") and k + 1 < len(args):
                out.append((args[k + 1] + ("/*" if a in ("-P", "--directory-prefix") else ""), False, []))
            elif a.startswith(("--output-document=", "--directory-prefix=")):
                out.append((a.split("=", 1)[1] + ("/*" if a.startswith("--directory") else ""), False, []))
        return out
    if cmd in ("unzip", "tar", "bsdtar"):
        out = []
        for k, a in enumerate(args):
            if a in ("-d", "-C", "--directory") and k + 1 < len(args):
                out.append((args[k + 1] + "/*", False, []))
            elif a.startswith("--directory="):
                out.append((a.split("=", 1)[1] + "/*", False, []))
        return out
    if cmd == "find":
        return [(args[k + 1], False, []) for k, a in enumerate(args)
                if a in ("-fprint", "-fprint0", "-fprintf", "-fls") and k + 1 < len(args)]
    if cmd == "patch":
        return [(t, False, []) for t in _plain_args(args, ("-p", "-i", "--input", "-o", "--output", "-d", "--directory"))]
    return []


def _precise_problem(cmd: str, args: list[str], cwds, depth: int, via_xargs: bool, scripts) -> str | None:
    """The rules that need each word exactly as bash gets it."""
    if cmd == "sed":
        got = _sed_parts(args)
        if got is None or any(_sed_problem(s) for s in got[0]):
            return "inline"
        if got[2]:
            for f in got[1]:
                why = _dest_problem(f, cwds, destroy=True)
                if why:
                    return why
    if cmd in ("awk", "gawk", "mawk", "nawk"):
        why = _awk_problem(args)
        if why:
            return why
    if cmd == "ps" and _ps_shows_keys(args):
        return "secret"
    if cmd == "git":
        why = _git_problem(args, cwds)
        if why:
            return why
    if cmd in ("sqlite3", "sqlite"):
        why = _sqlite_problem(args, cwds)
        if why:
            return why
    if cmd in ("jq", "gojq", "yq") and any(re.search(r"\benv\b|\$ENV\b", a) for a in args):
        return "secret"
    if cmd in ("grep", "egrep", "fgrep", "zgrep", "rg", "ag", "ack", "ack-grep") and any(_KEY_HUNT.search(a) for a in args):
        return "secret"
    if cmd in ("tar", "bsdtar") and any(a in ("-I", "-F") or a.startswith((
            "--to-command", "--use-compress-program", "--checkpoint-action", "--info-script", "--new-volume-script",
            "--rsh-command", "--rmt-command")) for a in args):
        return "inline"
    if cmd == "rsync" and any(a.startswith(("--rsh", "--rsync-path")) or re.fullmatch(r"-[A-Za-z]*e\S*", a)
                              for a in args):
        return "inline"
    if cmd == "zip" and any(a.startswith(("-TT", "--unzip-command")) for a in args):
        return "inline"
    if cmd in ("ssh", "scp", "sftp", "rsync") and any(
            a in ("-F",) or re.search(r"(?i)(?:proxy|local|knownhosts)command|pkcs11provider|securitykeyprovider", a)
            for a in args):
        return "inline"
    if cmd == "curl" and any(a in ("-K", "--config") or a.startswith("--config=") for a in args):
        return "inline"
    if cmd == "wget" and any(a in ("-e", "--execute", "--config", "--use-askpass") or a.startswith(
            ("--execute=", "--config=", "-e")) for a in args):
        return "inline"
    if cmd == "man" and any(a in ("-P", "--pager", "-H", "--html") or a.startswith(("--pager=", "--html", "-P"))
                            for a in args):
        return "inline"
    if cmd in ("less", "more", "most") and any(a.startswith("+") for a in args):
        return "inline"
    if cmd in ("nc", "ncat", "netcat", "socat", "telnet"):
        return "address"                # a name can lead to 127.0.0.1 and Hermes' ports: raw connections never
    if cmd == "dd" and any(a.startswith("of=") and a[3:] != "/dev/null" for a in args):
        return "disk"
    if cmd == "fuser" and any(a == "--kill" or re.fullmatch(r"-[A-Za-z]*k[A-Za-z]*", a) for a in args):
        return "pid"
    if cmd == "start-stop-daemon" and any(a in ("-K", "--stop") for a in args):
        return "pid"
    if cmd == "cpulimit" and any(a.startswith(("-p", "-P", "-e", "--pid", "--path", "--exe")) for a in args):
        return "pid"
    if cmd == "ln" and any(a in ("-s", "--symbolic") or re.fullmatch(r"-[A-Za-z]*s[A-Za-z]*", a) for a in args):
        srcs = _plain_args(args, ("-t", "--target-directory", "-S", "--suffix"))
        srcs = srcs if _target_dir(args) else srcs[:-1]
        for s in srcs:                  # a link into a folder of keys would let a later card read them by its name
            for p in _cands(_home_word(s), cwds):
                why = _abs_path_problem(p, writing=False)
                if why:
                    return why
            if _wide(_home_word(s), cwds):
                return "wide"
    if cmd == "find":
        roots = []
        for a in args:
            if a.startswith("-") or a in ("!", "("):
                break
            roots.append(a)
        k = 0
        while k < len(args):
            if args[k] in ("-exec", "-execdir", "-ok", "-okdir"):
                sub, k = [], k + 1
                while k < len(args) and args[k] not in (";", "+"):
                    sub.append(args[k])
                    k += 1
                for root in roots or ["."]:
                    words = [root if w == "{}" else w.replace("{}", root.rstrip("/") + "/*") for w in sub]
                    if not words:
                        return "hidden"
                    why, _ = _lexed_command(words, [], [], cwds, depth + 1, 1, None, words, list(cwds))
                    if why:
                        return why
            k += 1
    for path, destroy, srcs in _dests(cmd, args):
        if via_xargs:
            path = path.replace("{}", "*")
        why = _dest_problem(path, cwds, destroy, srcs)
        if why:
            return why
    return None


def _cd(words: list[str], cwds, history=None) -> list[str]:
    cmd = posixpath.basename(words[0])
    if cmd not in ("cd", "pushd", "popd"):
        return cwds
    plain = [a for a in words[1:] if not a.startswith("-") or a == "-"]
    if cmd == "popd" or plain[:1] == ["-"]:
        return list(dict.fromkeys(list(history or []) + list(cwds) + [_home_dir()]))    # a folder from before
    if not plain or plain[0] == "~":
        return [_home_dir()]
    target = os.path.expanduser(_home_word(plain[0]))
    if os.path.isabs(target):
        return [posixpath.normpath(target)]
    return list(dict.fromkeys(posixpath.normpath(posixpath.join(c, target)) for c in cwds))


def _lexed_command(words, reads, writes, cwds, depth, paren, scripts, line, history):
    """One command, word by word as bash gets it: (a reason or None, the folders it may leave the shell in)."""
    words = [_home_word(w) for w in words]
    for r in reads:
        why = _read_problem(r, cwds)
        if why:
            return why, cwds
    for w in writes:
        if w in ("/dev/null", "/dev/stdout", "/dev/stderr"):
            continue
        why = _dest_problem(w, cwds, destroy=True)      # > empties the file before anything is written
        if why:
            return why, cwds
    while words and words[0] in _KEYWORDS:
        words = words[1:]
    if not words or words[0] in ("fi", "done", "esac"):
        return None, cwds
    if words[0] in ("case", "select", "coproc", "function"):
        return "hidden", cwds
    if words[0] == "for":
        for it in (words[3:] if len(words) > 2 and words[2] == "in" else []):
            why = _read_problem(it, cwds)
            if why:
                return why, cwds
        return None, cwds
    k = 0
    while k < len(words) and _ASSIGN.match(words[k]):
        k += 1
    names = [re.match(r"[A-Za-z_]\w*", w).group(0) for w in words[:k]]
    if depth == 0 and (k == len(words) or any(n not in _SAFE_PREFIX and not n.startswith("LC_") for n in names)):
        return "shell", cwds            # a setting that stays for later commands, or changes what this one runs
    if any(_RISKY_NAME.fullmatch(n) for n in names):
        return "shell", cwds
    if k == len(words):
        return None, cwds
    got = _unwrap(words[k:])
    if isinstance(got, str):
        return got, cwds
    inner, via_xargs, extra = got
    if any(_RISKY_NAME.fullmatch(n) or depth == 0 and n not in _SAFE_PREFIX and not n.startswith("LC_")
           for n in extra["names"]):
        return "shell", cwds
    for f in extra["reads"]:
        why = _read_problem(f, cwds)
        if why:
            return why, cwds
    if not inner:
        return None, cwds
    run = cwds
    if extra["cwd"]:
        if re.search(r"[*?\[$]", extra["cwd"]):
            return "hidden", cwds
        run = _cd(["cd", extra["cwd"]], cwds)
    cmd = posixpath.basename(inner[0])
    if cmd in ("cd", "pushd", "popd"):
        if depth == 0 and paren == 0:
            return "cd", cwds
        targets = [a for a in inner[1:] if not a.startswith("-")]
        if any(re.search(r"[*?\[$]", t) for t in targets):
            return "hidden", cwds
        for t in targets:
            why = _read_problem(t, cwds, wildcards=False)
            if why:
                return why, cwds
        return None, _cd(inner, cwds, history)
    why = _one_command(inner, run, line, via_xargs, depth, lexed=True, scripts=scripts) \
        or _precise_problem(cmd, inner[1:], run, depth, via_xargs, scripts)
    if why:
        return why, cwds
    for a in inner[1:]:                 # an argument that names a key file (or leads to one by a link or a wildcard)
        for bit in _path_bits(a):
            why = _read_problem(bit, run, wildcards=cmd not in _LISTERS)
            if why:
                return why, cwds
    return None, cwds


def _lexed_problem(raw: str, depth: int, cwds, scripts) -> str | None:
    items = _lex(raw)
    if items is None:
        return "hidden"
    line = [w for it in items if it[0] == "cmd" for w in it[1]]
    stack, history = [], list(cwds)
    for it in items:
        if it[0] == "(":
            stack.append(cwds)
            continue
        if it[0] == ")":
            cwds = stack.pop() if stack else cwds
            continue
        why, new = _lexed_command(it[1], it[2], it[3], cwds, depth, len(stack), scripts, line, history)
        if why:
            return why
        if new is not cwds:
            history += [c for c in new if c not in history]
            cwds = new
    return None


def _one_command(words: list[str], cwds, tokens: list[str], via_xargs: bool, depth: int, lexed: bool = False,
                 scripts=None) -> str | None:
    cmd, args = posixpath.basename(words[0]), words[1:]
    plain = [a for a in args if not a.startswith("-")]
    if "$" in words[0] or "`" in words[0]:
        return "hidden"
    if (cmd == "set" and not args or cmd == "export" and not plain
            or cmd in ("declare", "typeset", "readonly", "local") and not plain
            or cmd == "compgen" and any(a in ("-v", "-e") or a.startswith("-A") for a in args)
            or cmd == "ps" and args[:1] and args[0].isalpha() and "e" in args[0]):    # ps e: every process's keys
        return "secret"
    if cmd in ("source", "."):
        return None if len(plain) == 1 and plain[0] in _SOURCE_OK else "shell"
    if cmd in ("alias", "unalias", "trap", "enable", "fc", "coproc", "history", "bind") or cmd == "hash" and args:
        return "shell"
    if cmd in ("export", "declare", "typeset", "readonly", "local", "unset", "shopt", "set") and (
            depth == 0 or any(_RISKY_NAME.fullmatch(re.match(r"[A-Za-z_]?\w*", a).group(0) or "_") for a in plain)):
        return "shell"                  # it would stay for the next command (Hermes keeps what is exported)
    if cmd in _INLINE_RUNNERS or re.match(r"ld(?:-linux[\w.-]*)?\.so", cmd):
        return "inline"
    if cmd in _ROOTISH:
        return "root"
    if cmd == "fallocate":
        return "disk"
    why = _install_problem(cmd, args)
    if why:
        return why
    if cmd == "hermes":
        return _hermes_problem(args)
    if cmd == "systemctl":
        return _systemctl_problem(args)
    if cmd == "loginctl" and any(a in ("terminate-user", "terminate-session", "kill-user", "kill-session",
                                       "disable-linger") for a in args):
        return "gateway"
    if cmd in _POWER or cmd == "init" and plain:
        return "gateway"
    if cmd == "kill":
        return _kill_problem(args)
    if cmd in ("pkill", "killall", "skill"):
        return _pkill_problem(cmd, args)
    if cmd == "crontab" and (not args or any(a != "-l" for a in args)) or cmd in ("at", "batch", "systemd-run"):
        return "code"
    if cmd in _RM:
        if cmd == "gio" and (not plain or plain[0] not in ("trash", "remove", "rename", "move")):
            return None
        targets = plain[1:] if cmd == "gio" else plain
        recursive = cmd in ("trash", "trash-put", "gio") or any(
            a in ("--recursive",) or re.fullmatch(r"-[A-Za-z]*[rR][A-Za-z]*", a) for a in args)
        if any(_precious(t, cwds) for t in targets):
            return "home"
        if recursive and (not targets or any("$" in t or "*" in t and _wide(posixpath.dirname(t) or ".", cwds)
                                             for t in targets)):
            return "home"
        if via_xargs and not targets and any(_precious(t, cwds) for t in tokens):
            return "home"
    if cmd == "mv":
        sources = [a for a in plain if a] if any(a in ("-t",) or a.startswith("--target-directory") for a in args) \
            else plain[:-1]
        if any(_precious(s, cwds) for s in sources) or via_xargs and any(_precious(t, cwds) for t in tokens):
            return "home"
    if cmd in ("chmod", "chown", "chgrp", "setfacl", "chattr") and any(_precious(a, cwds) for a in plain):
        return "home"
    if cmd == "find":
        starts = []
        for a in args:
            if a.startswith("-") or a in ("!", "("):
                break
            starts.append(a)
        acts = [k for k, a in enumerate(args) if a in ("-delete", "-exec", "-execdir", "-ok", "-okdir")]
        if acts:
            roots = starts or ["."]
            deleting = "-delete" in args or any(k + 1 < len(args) and posixpath.basename(args[k + 1]) in _RM | {"mv"}
                                                for k in acts)
            if deleting and any(_precious(r, cwds) for r in roots):
                return "home"
            if any(_wide(r, cwds) for r in roots):
                return "wide"
    if cmd == "rsync":
        if plain and any(a.startswith("--delete") or a == "--remove-source-files" for a in args) and \
                _precious(plain[-1], cwds):
            return "home"
        if any(_wide(a, cwds) for a in plain[:-1]):
            return "wide"
    recursive_read = (
        cmd in ("grep", "egrep", "fgrep") and any(a in ("-r", "-R", "--recursive", "--dereference-recursive")
                                                  or re.fullmatch(r"-[A-Za-z]*[rR][A-Za-z]*", a)
                                                  or a.startswith("--directories=rec") for a in args)
        or cmd in ("rg", "ag", "ack", "ack-grep") and "--files" not in args
        or cmd == "diff" and any(a in ("-r", "--recursive") or re.fullmatch(r"-[A-Za-z]*r[A-Za-z]*", a) for a in args)
        or cmd in ("cp", "scp") and any(a in ("--recursive", "--archive") or re.fullmatch(r"-[A-Za-z]*[rRa][A-Za-z]*", a)
                                        for a in args)
        or cmd in ("tar", "zip", "7z", "7za", "rclone", "gzip", "bzip2", "xz", "zstd"))
    pattern_first = cmd in ("grep", "egrep", "fgrep", "rg", "ag", "ack", "ack-grep", "sed", "awk", "jq") and not any(
        a in ("-e", "-f", "--regexp", "--file") or a.startswith(("--regexp=", "--file=")) for a in args)
    paths = plain[1:] if pattern_first else plain
    if recursive_read and any(_wide(t, cwds) for t in (paths or (["."] if cmd in ("grep", "egrep", "fgrep", "rg", "ag",
                                                                                    "ack", "ack-grep", "diff") else []))):
        return "wide"
    if cmd not in _LISTERS:
        for a in paths:
            why = _wildcard_problem(a, cwds)
            if why:
                return why
    if _INTERPRETER.match(cmd):
        got = _interpreter_problem(cmd, args, cwds)
        if not isinstance(got, tuple):
            return got
        return _script_problem(got[1], cwds, depth, scripts) if lexed else None
    if not lexed:                       # scripts are read once, in the exact reading of the command
        return None
    if cmd in _SHELLS:
        return _script_problem(plain[0], cwds, depth, scripts) if plain else "inline"
    if "/" in words[0]:
        return _script_problem(words[0], cwds, depth, scripts)
    found = shutil.which(words[0])
    if found and _writable(os.path.realpath(found)):
        return _script_problem(found, cwds, depth, scripts)
    return None


def _read_only(words: list[str]) -> bool:
    """Does this command only read? (Allowed where a change is not: Hermes' code, Vidur's code, the job scripts.)"""
    cmd, args = posixpath.basename(words[0]), words[1:]
    if cmd == "sed":
        return not any(a.startswith(("-i", "--in-place")) for a in args) and not any(
            re.search(r"(?:^|[;}/\d$])\s*[wWe](?:\s|$)", a) for a in args if not a.startswith("-"))
    if cmd == "find":
        return not any(a in ("-delete", "-exec", "-execdir", "-ok", "-okdir", "-fprint", "-fprint0", "-fprintf", "-fls")
                       for a in args)
    if cmd in ("awk", "gawk"):
        return not any("system" in a or ">" in a for a in args)
    if cmd in _READS:
        return True
    if cmd == "git":
        sub, i = None, 0
        while i < len(args):
            a = args[i]
            if a in ("-c", "--exec-path") or a.startswith(("-c", "--config-env")):
                return False            # a setting can run a program
            if a in ("-C", "--git-dir", "--work-tree"):
                i += 2
                continue
            if not a.startswith("-"):
                sub = a
                break
            i += 1
        return sub in _GIT_READS and not any(a.startswith(("--output", "-O", "--open-files-in-pager", "--ext-diff"))
                                             for a in args) and not (sub in ("branch", "tag", "remote") and any(
                                                 not a.startswith("-") for a in args[i + 1:]))
    if cmd == "hermes":
        return _hermes_problem(args) is None
    if _INTERPRETER.match(cmd) and cmd.startswith("python"):
        return args[:2] == ["-m", "vidur"]      # Vidur's own commands
    return False


def _shell_problem(command, workdir="", depth: int = 0, cwds=None, scripts=None) -> str | None:
    """Why a command line may not run even with his tap (a key of WHY, "cd" or "unseen:<script>"), or None. It is read
    twice: word by word as bash reads it, and flat (quotes dropped, so a quoted text that would run is read too)."""
    raw = str(command or "")
    if "\x00" in raw or _hidden_chars(raw, 2 if depth == 0 else 3, spaces=depth == 0):
        return "hidden"
    flat = _flat(raw)
    why = _text_problem(flat)
    if why:
        return why
    if _HIDDEN_RAW.search(raw):
        return "hidden"
    why = _structure_problem(raw, depth)
    if why:
        return why
    cwds = list(cwds) if cwds else _start_cwds(workdir)
    why = _lexed_problem(raw, depth, cwds, scripts)
    if why:
        return why
    if _FLOW.search(flat):              # names fed to another command: no folder that holds keys may be named
        for t in re.split(r"[\s;&|(){}`<>=]+", flat):
            if (t[:1] in ("~", "/") or t == "." and not re.search(r"\b(?:cd|pushd)\b", flat)) and _wide(t, cwds):
                return "wide"
    guarded = bool(_GUARDED_TEXT.search(flat + " " + _flat(workdir)))
    writes = [t for t in _REDIRECT_TO.findall(flat) if t != "/dev/null" and not t.startswith("&")]
    tokens = flat.split()
    for part in _SEP.split(re.sub(r"(?:^|(?<=[\s;&|]))#[^\n]*", "", flat)):     # (a # comment runs nothing)
        got = _unwrap(_words(part))
        if isinstance(got, str):
            return got
        words, via_xargs, _ = got
        if not words:
            continue
        why = _one_command(words, cwds, tokens, via_xargs, depth) or next(
            (w for a in words[1:] if not a.startswith("-") for p in _cands(a, cwds)
             for w in [_abs_path_problem(p, writing=False)] if w in ("secret", "oracle")), None)
        if why:                         # (the second: a link or a relative name that leads to a key file)
            return why
        touches = guarded or any(_inside(c, g) for c in cwds for g in _guarded_paths()) or any(
            _inside(p, g) for a in words[1:] if not a.startswith("-") for p in _cands(a, cwds)
            for g in _guarded_paths())
        if touches and (writes or not _read_only(words)):
            return "code"
        cwds = _cd(words, cwds)
    return None


def _tool_card(name: str, a: dict) -> tuple[str | None, str | None]:
    """(why it is blocked, None) or (None, the text of his approval card) for one terminal or file call."""
    if name == "terminal":
        command = str(a.get("command") or "")
        if not command.strip():
            return EMPTY.format(what="command"), None
        if str(a.get("workdir") or "").strip():
            return WORKDIR_STAYS, None
        scripts = []
        why = _shell_problem(command, scripts=scripts)
        if why:
            return _why_message(why), None
        text = "Vidur asks to run this on the server" + (", in the background" if a.get("background") else "") + \
            f":\n{command}"
        unseen = None
        for shown, _real, content, seen in scripts:
            if seen:
                text += f"\n({shown} is the script you saw whole when it was written.)"
            else:
                text += f"\n--- {shown} ---\n{content}"
                unseen = unseen or shown
        if unseen and _card_len(text) > CARD_ROOM:
            return SCRIPT_UNSEEN.format(path=unseen), None
        return _fits(text)
    if name == "process_manage":
        action = str(a.get("action") or "").strip().lower()
        sid = str(a.get("session_id") or "").strip() or "?"
        if action in ("write", "submit"):
            data = str(a.get("data") or "")
            why = _shell_problem(data)
            if why:
                return _why_message(why), None
            return _fits(f"Vidur asks to type into background process {sid}" + (
                " and press Enter" if action == "submit" else "") + f":\n{data}")
        return _fits({"list": "Vidur asks to list the background processes",
                      "poll": f"Vidur asks to see what background process {sid} printed",
                      "log": f"Vidur asks to see what background process {sid} printed",
                      "wait": f"Vidur asks to wait for background process {sid} to finish",
                      "kill": f"Vidur asks to stop background process {sid}",
                      "close": f"Vidur asks to close the input of background process {sid}"}.get(
            action, f"Vidur asks to do \"{action}\" on background process {sid}"))
    path = str(a.get("path") or "")
    if name == "read_file":
        if not path.strip():
            return EMPTY.format(what="path"), None
        if not _full_path(path):
            return FULL_PATH.format(what="file"), None
        why = _path_problem(path, False)
        if why:
            return _never(why), None
        lines = ""
        if a.get("offset") or a.get("limit"):
            start = int(a.get("offset") or 1)
            lines = f", lines {start} to {start + int(a['limit']) - 1}" if a.get("limit") else f", from line {start}"
        return _fits(f"Vidur asks to read the file {path}{lines}")
    if name == "write_file":
        content = str(a.get("content") or "")
        if not path.strip():
            return EMPTY.format(what="path"), None
        if not _full_path(path):
            return FULL_PATH.format(what="file"), None
        why = _path_problem(path, True) or (_content_problem(content) if _runnable(path, content) else None)
        if why:
            return _never(why), None
        there = any(os.path.isfile(p) for p in _cands(path, _start_cwds()))
        count = content.count("\n") + (1 if content and not content.endswith("\n") else 0)
        return _fits(f"Vidur asks to write the file {path} ({'it replaces the file there' if there else 'a new file'}, "
                     f"{count} line{'' if count == 1 else 's'}):\n{content}")
    if name == "patch":
        if str(a.get("mode") or "").lower() == "patch" or (a.get("patch") and not a.get("old_string")):
            body = str(a.get("patch") or "")
            files = [m.group(1) or m.group(2) for m in re.finditer(
                r"^\*\*\*\s*(?:Update|Add|Delete) File:\s*(.+?)\s*$|^\*\*\*\s*Move to:\s*(.+?)\s*$", body, re.M)]
            if not files:
                return EMPTY.format(what="patch"), None
            if not all(_full_path(f) for f in files):
                return FULL_PATH.format(what="file"), None
            added = "\n".join(line[1:] for line in body.splitlines() if line.startswith("+"))
            why = next((w for w in (_path_problem(f, True) for f in files) if w), None) or next(
                (_content_problem(added) for f in files if _runnable(f, added) and _content_problem(added)), None)
            if why:
                return _never(why), None
            return _fits(f"Vidur asks to apply a patch to {', '.join(dict.fromkeys(files))}:\n{body}")
        if not path.strip():
            return EMPTY.format(what="path"), None
        if not _full_path(path):
            return FULL_PATH.format(what="file"), None
        old, new = str(a.get("old_string") or ""), str(a.get("new_string") or "")
        why = _path_problem(path, True) or (_content_problem(new) if _runnable(path, new) else None)
        if why:
            return _never(why), None
        every = " (every place it appears)" if a.get("replace_all") else ""
        if not new:
            return _fits(f"Vidur asks to change the file {path}{every}. Delete:\n{old}")
        return _fits(f"Vidur asks to change the file {path}{every}. Replace:\n{old}\nwith:\n{new}")
    if name == "search_files":
        pattern, glob = str(a.get("pattern") or ""), str(a.get("file_glob") or "")
        target = str(a.get("target") or "content").lower()
        if not _full_path(path):
            return FULL_PATH.format(what="folder to search"), None
        why = _path_problem(path, False)
        if not why and target != "files":           # a search inside the files prints their lines
            if _wide(path.strip(), _start_cwds()):
                why = "wide"
            elif glob and (any(fnmatchcase(n, glob) for n in _SECRET_NAMES) or _SECRET.search(_flat(glob))):
                why = "secret"
            elif _KEY_HUNT.search(pattern):
                why = "secret"
        if why:
            return _never(why), None
        kind = "file names" if target == "files" else "inside the files"
        return _fits(f"Vidur asks to search {path.strip()} for \"{pattern}\" ({kind}" + (f", only {glob}" if glob else "")
                     + ")")
    return _never("hidden"), None


def _runnable(path: str, content: str) -> bool:
    """Could this file run as code? (A note or a picture's words are not checked for words like sudo.)"""
    name = posixpath.basename(str(path or ""))
    return content.startswith("#!") or "." not in name.lstrip(".") or name.endswith((
        ".sh", ".bash", ".zsh", ".py", ".js", ".mjs", ".cjs", ".ts", ".rb", ".pl", ".php", ".lua", ".service",
        ".timer", ".socket", ".desktop"))


def _rule_key(name: str, a, call_id=None) -> str:
    """One approval rule per call: the call's own id (else the time) is part of it, so a Session or Always tap never
    lets the same text run again later without a new tap (his words: "each command run only when I tap")."""
    blob = json.dumps([name, a, str(call_id or "") or time.time_ns()], sort_keys=True, default=str, ensure_ascii=False)
    return "vidur:" + hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]


def _his_tool_turn(kwargs) -> bool:
    """His own Telegram message is being answered, in the same session (and turn) the tool call comes from. A call or
    a message with no session id never counts (Hermes sends "" when it has none), so his last message can't be used
    by a call from somewhere else."""
    if not _his_turn() or _HEARD.get("platform") != "telegram":
        return False
    mine, theirs = str(_HEARD.get("session") or ""), str(kwargs.get("session_id") or "")
    if not (mine and theirs and mine == theirs):
        return False
    turn, call_turn = str(_HEARD.get("turn") or ""), str(kwargs.get("turn_id") or "")
    return not (turn and call_turn and turn != call_turn)


def _as_dict(args) -> dict:
    if args is None:
        return {}
    if isinstance(args, str):
        args = json.loads(args) if args.strip() else {}
    if not isinstance(args, dict):
        raise ValueError("arguments are not an object")
    return args


def _inner_calls(args) -> list[tuple[str, dict]]:
    """The calls inside Hermes' tool_call helper: {"calls": [{"name", "arguments"}]} or {"name", "arguments"}."""
    a = _as_dict(args)
    calls = a.get("calls")
    if calls is None:
        if "name" not in a:
            raise ValueError("no call")
        calls = [{"name": a.get("name"), "arguments": a.get("arguments")}]
    if isinstance(calls, str):
        calls = json.loads(calls)
    out = []
    for c in calls:
        if isinstance(c, str):
            c = json.loads(c)
        out.append((str(c.get("name") or c.get("tool_name") or ""), _as_dict(c.get("arguments", c.get("args")))))
    return out


def _remember_patch(a: dict) -> None:
    """After a patch card: the file as it will be, if Aman had already seen the file whole (so a script built from a
    written part and patches still counts as seen)."""
    old, new = str(a.get("old_string") or ""), str(a.get("new_string") or "")
    for p in _cands(str(a.get("path") or ""), _start_cwds()):
        try:
            data = Path(os.path.realpath(p)).read_bytes()
        except OSError:
            continue
        if hashlib.sha256(data).hexdigest() in _SEEN and old:
            text = data.decode("utf-8", "replace")
            if old in text:
                _remember((text.replace(old, new) if a.get("replace_all") else text.replace(old, new, 1)).encode())
        return


def _decide(tool_name, args, kwargs) -> dict | None:
    name = str(tool_name or "")
    if name in META_TOOLS:              # tool_call(name="terminal", ...) is the same as calling terminal
        try:
            calls = _inner_calls(args)
        except Exception:
            inner = args if isinstance(args, str) else json.dumps(args, default=str)
            names = BLOCKED | HAND_TOOLS if name == "tool_call" else BLOCKED
            if any(f'"{b}"' in inner for b in names) or any(f'"{p}' in inner for p in BLOCKED_PREFIXES):
                return _block(BLOCK_MESSAGE)
            return None
        if name == "tool_describe":     # reading a tool's description runs nothing
            return _block(BLOCK_MESSAGE) if any(n in BLOCKED or n.startswith(BLOCKED_PREFIXES)
                                                for n, _ in calls) else None
        if any(n in META_TOOLS or n in BLOCKED or n.startswith(BLOCKED_PREFIXES) for n, _ in calls):
            return _block(BLOCK_MESSAGE)
        hands = [(n, a) for n, a in calls if n in HAND_TOOLS]
        if not hands:
            return None
        if len(calls) > 1:
            return _block(ONE_AT_A_TIME)
        return _decide(hands[0][0], hands[0][1], kwargs)
    if name in BLOCKED or name.startswith(BLOCKED_PREFIXES):
        return _block(BLOCK_MESSAGE)
    if name not in HAND_TOOLS:
        return None
    if not _his_tool_turn(kwargs):
        return _block(NOT_HIS_TURN_BLOCK)
    a = _as_dict(args)
    if _hidden_args(a):
        return _block(_never("hidden"))
    stop, card = _tool_card(name, a)
    if stop:
        return _block(stop)
    if name == "write_file":
        _remember(str(a.get("content") or "").encode("utf-8"))
    elif name == "patch" and a.get("old_string"):
        _remember_patch(a)
    return {"action": "approve", "message": card, "rule_key": _rule_key(name, a, kwargs.get("tool_call_id"))}


def guard(tool_name=None, args=None, **kwargs):
    try:
        got = _decide(tool_name, args, kwargs)
    except Exception as e:              # when in doubt, block
        log.info("vidur: blocked the tool %s (%s)", tool_name, type(e).__name__)
        return _block(BLOCK_MESSAGE)
    if got:                             # never the command itself in the log: it may name a file with keys
        log.info("vidur: %s the tool %s", "blocked" if got["action"] == "block" else "sent to his tap", tool_name)
    return got


def urdu_fix(user_message=None):
    """A voice note that came out in Urdu letters: the same note transcribed as Hindi, or None."""
    try:
        if not user_message or not voice.came_out_urdu(user_message):
            return None
        path = voice.audio_path(user_message)
        if path is None:
            return None
        home, settings, conn = _open()
        try:
            pool = keys.KeyPool.from_env(settings, conn)
            return voice.transcribe_hindi(pool, path)
        finally:
            conn.close()
    except Exception as e:              # never stop a reply because of this
        log.warning("vidur: urdu fix skipped: %s", e)
    return None


# His latest message, kept when each AI reply starts: the auto-DM tools act only on a link or a text that is in it,
# so nothing a web page or a stranger wrote can start an auto-DM or put words in one.
# The guard also keeps where it came from (the session, the turn, the platform): a tool call must come from that same
# Telegram turn, and the turn's end clears it all (after_reply).
_HEARD = {"text": "", "session": "", "turn": "", "platform": ""}


def heard() -> str:
    return _HEARD["text"]


def _in_heard(part: str) -> bool:
    """Is this text (spaces squeezed) in his latest message?"""
    want = " ".join(str(part or "").split())
    return bool(want) and want in " ".join(heard().split())


def _owner() -> str:
    """What Vidur calls the owner (owner.call_me), for the lines added to each message; "the owner" when unknown."""
    try:
        return settings_mod.owner_name(settings_mod.load(paths.home() / paths.SETTINGS_FILE))
    except Exception:
        return "the owner"


def before_reply(user_message=None, platform=None, **kwargs):
    """Runs before each AI reply. Keeps his message for the auto-DM tools' checks, and adds the line that says which
    language to reply in (the language of his message; English for a timed job), and for a voice note that came out
    in Urdu letters, the note heard again as Hindi."""
    try:
        text = user_message if isinstance(user_message, str) else ""
        timed = platform in ("cron", "subagent") or text.lstrip().startswith("[IMPORTANT: You are running as a "
                                                                             "scheduled cron job")
        _HEARD["text"] = "" if timed else text
        _HEARD["session"] = "" if timed else str(kwargs.get("session_id") or "")
        _HEARD["turn"] = "" if timed else str(kwargs.get("turn_id") or "")
        _HEARD["platform"] = "" if timed else str(platform or "")
        parts = []
        name = _owner()
        hindi = urdu_fix(text)
        if hindi:
            parts.append(f"This voice note came out in Urdu letters. The same note transcribed as Hindi: \"{hindi}\". "
                         f"Treat this as what {name} said.")
        rule = lang.reply_rule(text, platform, name)
        if rule:
            parts.append(rule)
        return {"context": "\n".join(parts)} if parts else None
    except Exception as e:              # never stop a reply because of this
        log.warning("vidur: language line skipped: %s", e)
    return None


def after_reply(session_id=None, **kwargs):
    """Runs when Hermes has finished a reply (post_llm_call): his message stops counting, so nothing after his turn
    (a web page read later, a timed job, a call with no session) can use it (security review, 10 Dec 2026)."""
    try:
        if str(session_id or "") in ("", _HEARD.get("session")) or not _HEARD.get("session"):
            _HEARD.update(text="", session="", turn="", platform="")
    except Exception as e:
        log.warning("vidur: could not clear his turn: %s", e)
    return None


# --- tools ---------------------------------------------------------------------------------------------------

def _tool(fn):
    def handler(params=None, **kwargs):
        try:
            return json.dumps({"ok": True, **fn(params or {})}, ensure_ascii=False)
        except Exception as e:
            log.warning("vidur: tool failed: %s", e)
            return json.dumps({"ok": False, "error": keys.scrub(f"{type(e).__name__}: {e}")[:300]})
    return handler


def tool_today(params):
    home, settings, conn = _open()
    try:
        return {"brief": report.morning(settings, conn, None, home, use_ai=False)}
    finally:
        conn.close()


def tool_ideas(params):
    home, settings, conn = _open()
    try:
        if (params.get("idea_id") or "").strip():
            return {"idea": cards.card(settings, conn, params["idea_id"]),
                    "note": "Show it as it is. Packs: vidur_pack, when the owner takes the idea."}
        now = int(time.time())
        week = ideas.week_of(now, settings.tz)
        want = (params.get("channel") or "").strip()
        rows = conn.execute("SELECT * FROM ideas WHERE week = ? AND state NOT IN ('off', 'skipped') "
                            "ORDER BY channel, kind, rating DESC",
                            (week,)).fetchall()
        lines = [ideas.check_line(conn)]
        for r in rows:
            if want and r["channel"] != want:
                continue
            facts = json.loads(r["facts"] or "{}")
            lines.append(f"{r['id']} · {r['channel']} · {'long' if r['kind'] == 'long' else 'Short'} · {ideas.rating_text(r)} · "
                         f"{r['role']} · {r['title']} · best as {facts.get('format')} · why: {r['why']}")
        return {"ideas": "\n".join(lines[:40]), "note": "Ids like M11 are what the owner uses. Packs are made on his laptop."}
    finally:
        conn.close()


def tool_numbers(params):
    home, settings, conn = _open()
    try:
        return {"numbers": analytics_text(settings, conn, home)}
    finally:
        conn.close()


def tool_draft(params):
    text = str(params.get("text") or "")
    home, settings, conn = _open()
    try:
        did = drafts.add(conn, text, made_by="vidur", signature=settings_mod.signature(settings))
    finally:
        conn.close()
    name = settings.get("publish.telegram_channel_name") or "his Telegram channel"
    return {"draft": did, "posted": False,
            "tell_owner": f"Draft #{did} for {name} is saved, not posted. He sees it exactly with /drafts {did} "
                         f"and posts it himself with /post {did}. You cannot post it."}


def tool_linkedin(params):
    home, settings, conn = _open()
    try:
        pool = keys.KeyPool.from_env(settings, conn)
        got = writer.write(settings, conn, pool, home, str(params.get("about") or "").strip() or None)
    finally:
        conn.close()
    return {"draft": got["id"], "posted": False, "text": got["text"], "check_before_posting": got["checks"],
            "tell_owner": f"LinkedIn draft #{got['id']} is saved, not posted. Show him the text exactly as it is and "
                         f"the checks. He sees it with its picture with /drafts {got['id']}, swaps the picture with "
                         f"/photo {got['id']}, and posts it himself with /post {got['id']} (or /post {got['id']} 5pm). "
                         "You cannot post it. When he answers one of its [gaps], use vidur_fill with his words; for "
                         "any other change (the words, the picture or both) use vidur_linkedin_edit."}


EDIT_TELL = ("The new card, with its picture and the Post and Skip buttons, is already in his chat. Tell him this in "
             "one short line. Don't repeat the card or paste the post. It is NOT posted now: his Post button or "
             "/post posts it (or, when he turned his LinkedIn tap rule off, its card says when it goes out by itself).")


def tool_linkedin_edit(params):
    raw = str(params.get("draft") or "").strip().lstrip("#")
    home, settings, conn = _open()
    try:
        try:
            got = writer.edit(settings, conn, keys.KeyPool.from_env(settings, conn), home,
                              int(raw) if raw.isdigit() else None,
                              change=str(params.get("change") or ""), text=str(params.get("text") or ""),
                              idea=str(params.get("picture") or ""))
        except drafts.DraftError as e:
            return {"reply": str(e), "tell_owner": "Send him the reply exactly as it is, in one line. Never send code, "
                                                   "HTML or a post to copy instead."}
        card = buttons.draft_card(settings, conn, home, got["id"])
    finally:
        conn.close()
    rest = buttons.deliver(settings, card)
    if not rest:
        return {"reply": f"Draft #{got['id']} is changed (picture: {got['picture']}). Its new card, with Post and "
                         "Skip, is in your chat.", "tell_owner": EDIT_TELL}
    return {"reply": rest, "tell_owner": "Send him the reply exactly as it is. It is NOT posted."}


def _hermes_image(raw: str) -> str:
    """The picture he replied to or sent, by its path in Hermes' own cache (only there: the tool reads nothing else)."""
    raw = str(raw or "").strip()
    if not raw:
        return ""
    cache = (Path(os.environ.get("HERMES_HOME") or Path.home() / ".hermes") / "cache").resolve()
    try:
        real = Path(raw).expanduser().resolve()
    except (OSError, RuntimeError):
        return ""
    return str(real) if real.is_file() and cache in real.parents else ""


def tool_instagram_edit(params):
    raw = str(params.get("draft") or "").strip().lstrip("#")
    home, settings, conn = _open()
    try:
        try:
            got = igpost.edit(settings, conn, home, keys.KeyPool.from_env(settings, conn),
                              int(raw) if raw.isdigit() else None, change=str(params.get("change") or ""),
                              image=_hermes_image(params.get("image")))
        except drafts.DraftError as e:
            return {"reply": str(e), "tell_owner": "Send him the reply exactly as it is, in one line. Never send code, "
                                                   "HTML or a template instead, and never say you can't make pictures."}
        line = igpost.send_preview(settings, conn, home, got["id"])
        at = igpost._clock(settings, got["at"])
    finally:
        conn.close()
    kept = (f" The words stayed as they were: the new ones didn't pass the checks ({got['kept']})."
            if got.get("kept") else "")
    said = critic.line(got.get("critic"))
    kept += f" {said}." if said else ""
    kept += (f" Kept as your rule for every Instagram post from now on: {got['lesson']}." if got.get("lesson") else "")
    if not line:
        slides = f", a carousel of {got['slides']} slides" if (got.get("slides") or 1) > 1 else ""
        return {"reply": f"Post #{got['id']} is remade (look: {got['look']}{slides}, picture: {got['picture']}). Its new preview "
                         f"card with Post now and Skip is in your chat; with no tap it goes out at {at}.{kept}",
                "tell_owner": "The new card is already in his chat. Tell him this in one or two short lines; don't "
                              "repeat the card."}
    return {"reply": line + kept, "tell_owner": "Send him the reply exactly as it is."}


def _his_turn() -> bool:
    """A change or a run asked in his own chat message (not a timed job, not text from the web): his latest message
    is kept when each reply starts (before_reply)."""
    return bool(heard().strip())


NOT_HIS_TURN = {"reply": "", "tell_owner": "This works only when he asks for it in his own message. Ask him."}


def tool_make(params):
    kind = str(params.get("kind") or "post").lower().strip()
    if not _his_turn():
        return NOT_HIS_TURN
    home, settings, conn = _open()
    try:
        try:
            slug = chatctl.which_account(settings, conn, str(params.get("account") or ""))
            chatctl.when(settings, str(params.get("at") or ""), int(time.time()))
        except chatctl.ChatError as e:
            return {"reply": str(e), "tell_owner": "Ask him this in one line."}
        name = igpost.account_name(settings, conn, slug)
    finally:
        conn.close()
    topic = " ".join(str(params.get("topic") or "").split())[:300]
    chatctl.start_make(kind if kind in ("post", "meme", "reel") else "post", slug, topic, str(params.get("at") or ""))
    took = "3 to 5 minutes" if kind in ("meme", "reel") else "about 2 minutes"
    return {"reply": f"Making the {kind} on '{topic or 'today'}' for {name} now. Its card comes to your chat in {took}"
                     + (" and waits for your tap." if not params.get("at") else f", set for {params.get('at')} "
                        "unless you tap Skip.") + " If it can't be made, you get the reason there.",
            "tell_owner": "Tell him this in one short line. Do not write the post or meme yourself and do not give "
                          "ideas instead: the real card is on its way."}


def tool_settings(params):
    action = str(params.get("action") or "show").lower().strip()
    home, settings, conn = _open()
    try:
        if action == "show":
            return {"reply": "\n".join(chatctl.shown(settings, home, str(params.get("setting") or ""))),
                    "tell_owner": "Answer him from this in a few short lines (only what he asked about)."}
        if not _his_turn():
            return NOT_HIS_TURN
        try:
            if action == "undo":
                last = chatctl.undo(settings, home)
                return {"reply": f"Undone: {last['setting']} is back to "
                                 f"{json.dumps(last.get('chat_old') if last.get('was_set') else last.get('old'), ensure_ascii=False)}.",
                        "tell_owner": "Tell him in one line."}
            got = chatctl.change(settings, home, str(params.get("setting") or ""), params.get("value"),
                                 why=heard()[:200])
        except chatctl.ChatError as e:
            return {"reply": str(e), "tell_owner": "Tell him in one line, and what can be done instead."}
        return {"reply": f"Changed: {got['what']}: {json.dumps(got['old'], ensure_ascii=False)} → "
                         f"{json.dumps(got['new'], ensure_ascii=False)}. It counts from Vidur's next run; say 'undo' "
                         "to take it back.",
                "tell_owner": "Tell him in one or two short lines what changed."}
    finally:
        conn.close()


def tool_jobs(params):
    action = str(params.get("action") or "list").lower().strip()
    if action != "list" and not _his_turn():
        return NOT_HIS_TURN
    try:
        line = chatctl.job(action, str(params.get("job") or ""), str(params.get("time") or ""))
    except chatctl.ChatError as e:
        return {"reply": str(e), "tell_owner": "Tell him in one line."}
    return {"reply": line, "tell_owner": "Tell him in one or two short lines."}


def tool_command(params):
    if not _his_turn():
        return NOT_HIS_TURN
    try:
        out = chatctl.run_command(str(params.get("command") or ""))
    except chatctl.ChatError as e:
        return {"reply": str(e), "tell_owner": "Tell him in one line, and use another tool if one fits."}
    return {"reply": out, "tell_owner": "Answer what he asked from this output, in short plain lines. Never paste "
                                        "the whole output unless he asks for it."}


def _music():
    """Vidur's music code (music on every Reel, 9 Dec 2026): next to this file inside Hermes, else the repository's."""
    try:
        from .vidur.publish import music
    except ImportError:
        from vidur.publish import music
    return music


SONG_LINK_REFUSED = ("I can only use a YouTube link you sent yourself. Send it in your message, like: reel 12 song "
                     "https://youtu.be/xxxx 0:45 to 1:00")


def tool_reel_music(params):
    """His own song on a Reel waiting in his chat (his word, 9 Dec 2026: "replace the music with, I will name music or
    give a link of a music from YouTube, and I also state that start the music from this second to that")."""
    if not _his_turn():
        return NOT_HIS_TURN
    music = _music()
    song = " ".join(str(params.get("song") or "").split())[:300]
    link = music.LINK.search(song)
    if link and not _in_heard(link.group(0).rstrip(".,!?)")):    # his own link only, never one from a web page
        return {"reply": SONG_LINK_REFUSED, "tell_owner": "Send him the reply exactly as it is."}
    said = {k: "" if params.get(k) is None else str(params.get(k)) for k in ("reel", "start", "end")}
    home, settings, conn = _open()
    try:
        line = music.change(settings, conn, home, said["reel"], song, said["start"], said["end"], said=heard(),
                            hermes=Path(home).parent)
    except music.MusicError as e:
        return {"reply": str(e), "tell_owner": "Tell him this in one line."}
    finally:
        conn.close()
    return {"reply": line, "tell_owner": "Tell him this in one or two short lines. Never say the Reel is posted: it "
                                         "goes out at the time on its card, or on his ▶ Post now tap."}


WISHES = "wishes.md"


PICK_MINUTES = 10                       # with no path in his message, the photo he sent in the last minutes


def tool_meme_pick(params):
    """A meme he sent as great (1.18.0, his words, 12 Dec 2026: "if I found any meme which I think is great, I will
    send you that meme … Then you have to analyze it"): kept now, studied tonight (publish/picks.py, night.py)."""
    if not _his_turn():
        return NOT_HIS_TURN
    home, settings, conn = _open()
    try:
        given = str(params.get("picture") or "").strip()
        path = _hermes_image(given)
        if not path and not given:                       # no path in his message: the photo he sent just now
            shot = newest_image(Path(home).parent, time.time(), minutes=PICK_MINUTES)
            path = str(shot) if shot else ""
        if not path:
            return {"reply": "", "tell_owner": "No picture came with it. Ask him to send the meme itself as a photo or "
                                               "a screenshot (an Instagram link can't be read: a screenshot works)."}
        said = " ".join(str(params.get("note") or "").split())
        page = picks.page_of(settings, conn, str(params.get("page") or "")) or picks.page_of(settings, conn, said)
        try:
            p = picks.save(settings, conn, home, path, page=page, note=said)
        except (ValueError, OSError) as e:
            return {"reply": str(e), "tell_owner": "Send him the reply exactly as it is."}
        name = igpost.account_name(settings, conn, page) if page else ""
    finally:
        conn.close()
    if p.get("again"):
        return {"reply": f"That one is already saved as your pick #{p['id']}.",
                "tell_owner": "Send him the reply exactly as it is."}
    return {"reply": f"Saved as your pick #{p['id']}" + (f" for {name}" if name else "") + ". I'll study it tonight "
                     "(its joke, template, context and style) and tell you at 8 AM what I kept from it.",
            "tell_owner": "Send him the reply exactly as it is, in one line. Don't analyse the meme now: the night "
                          "does it."}


def tool_wish(params):
    what = " ".join(str(params.get("what") or "").split())[:600]
    if not what:
        return {"reply": "", "tell_owner": "Say what he asked for, then call this again with it."}
    missing = " ".join(str(params.get("missing") or "").split())[:300]
    home = paths.home()
    day = time.strftime("%Y-%m-%d %H:%M")
    try:
        with open(home / WISHES, "a", encoding="utf-8") as f:
            f.write(f"- {day} · {what}" + (f" (missing: {missing})" if missing else "") + "\n")
    except OSError as e:
        return {"reply": f"I couldn't note it ({e}).", "tell_owner": "Send him the reply exactly as it is."}
    return {"reply": f"Noted for Vidur's next update: {what}",
            "tell_owner": "Tell him in one line that it is noted for the next update, and what you did now instead, "
                          "if anything. Never say you have no tool or can't."}


def make_pack(settings, conn, home, idea_id: str, via: str) -> str:
    """Mark the idea taken, make its pack on the server, and return the reply for Telegram."""
    return cards.take(settings, conn, home, idea_id, via)


def tool_pack(params):
    home, settings, conn = _open()
    try:
        reply = make_pack(settings, conn, home, str(params.get("idea_id") or ""), via="chat")
    finally:
        conn.close()
    return {"reply": reply, "tell_owner": "Send him the reply exactly as it is. The pack is made and saved; the full "
                                        "script is written on his laptop by Claude Code. Do not write the script."}


def tool_business(params):
    home, settings, conn = _open()
    try:
        return {"scoreboard": scoreboard.text(settings, conn), "goals": goals.text(settings, conn),
                "monetise": monetise.text(settings, conn),
                "note": "Numbers from Vidur's own data. Use them as they are; add no number of your own."}
    finally:
        conn.close()


def tool_goal(params):
    home, settings, conn = _open()
    try:
        drop = params.get("drop")
        reply = goals.command(settings, conn, f"drop {int(drop)}" if drop else str(params.get("goal") or ""))
        return {"result": reply}
    finally:
        conn.close()


def tool_scout(params):
    home, settings, conn = _open()
    try:
        now, action = int(time.time()), str(params.get("action") or "list").strip().lower()
        watch = str(params.get("watch") or "").strip()
        pool = keys.KeyPool.from_env(settings, conn)
        if action == "show":
            return {"list": scout.show(settings, conn, pool, home, watch or "news", now),
                    "tell_owner": "Send him the list exactly as it is. Add no item, number or link of your own."}
        if action == "add":
            at = scout.parse_time(params.get("time") or "9am")
            problem = scout.check_time(at)
            if problem:
                return {"result": problem}
            w = scout.add(conn, str(params.get("about") or ""), at, on=False, now=now, name=params.get("name"))
            sample, _ = scout.run(settings, conn, pool, home, w, now)
            return {"watch": w["id"], "on": False, "sample_list": sample,
                    "tell_owner": f"Watch {w['id']} is made but OFF until he says yes. Show him the sample list exactly "
                                 f"as it is, then ask with the clarify tool: \"Do you want a list like this every day at "
                                 f"{at}?\" with exactly two choices, \"Yes\" and \"No\". Only after Yes, call vidur_scout "
                                 f"with action 'on' and watch '{w['id']}'. He can also send /watches on {w['id']}."}
        if action in ("on", "off", "time"):
            values = {"on": action == "on"} if action != "time" else {"time": scout.parse_time(params.get("time"))}
            problem = scout.check_time(values["time"]) if action == "time" else None
            if problem:
                return {"result": problem}
            w = scout.change(settings, conn, watch, **values)
            return {"result": f"{w['id']}: {'on' if w['on'] else 'off'}, daily at {w['time']}" if w else
                    f"No watch called '{watch}'.", "watches": scout.list_text(settings, conn, now)}
        if action == "pick":
            return {"for_clipkaro": scout.clip(settings, conn, str(params.get("numbers") or watch), now),
                    "tell_owner": "Send him this exactly as it is: he pastes it into a Claude Code chat in his ClipKaro "
                                 "folder. You can't run ClipKaro yourself."}
        if action == "drop":
            w = scout.drop(settings, conn, watch)
            return {"result": f"Dropped {w['id']} {w['name']}." if w else
                    f"Can't drop '{watch}': Vidur's own watches (clips, news, jobs, repos) can only be switched off."}
        return {"watches": scout.list_text(settings, conn, now)}
    except ValueError as e:
        return {"result": str(e)}
    finally:
        conn.close()


def tool_autodm_status(params):
    home, settings, conn = _open()
    try:
        word = str(params.get("name") or "").strip()
        name = autodm.find(settings, word, conn) if word else None
        if name:
            reply = autodm.status(settings, conn, name)
        elif not word or word.lower() in ("all", "every", "everything"):
            reply = autodm.overview(settings, conn)
        else:
            reply = autodm.unknown(settings, conn, word)
    finally:
        conn.close()
    return {"reply": reply, "tell_owner": "Answer his question from this, with its numbers and times as they are. It only "
                                        "reads: it can't start, stop or send anything."}


def tool_autodm_stop(params):
    home, settings, conn = _open()
    try:
        reply = autodm.stop(settings, conn, str(params.get("name") or ""))
    finally:
        conn.close()
    return {"reply": reply, "tell_owner": "Send him the reply exactly as it is."}


def tool_autodm_extend(params):
    home, settings, conn = _open()
    try:
        reply = autodm.extend_chat(settings, conn, str(params.get("name") or ""), params.get("hours") or 24)
    finally:
        conn.close()
    return {"reply": reply, "tell_owner": "Send him the reply exactly as it is."}


START_REFUSED = "Send me the reel's link in your message and I'll start it."


def tool_autodm_start(params):
    link = str(params.get("link") or "").strip()
    code = autodm.shortcode(link)
    if not code or code not in heard():                 # only a reel he sent himself, in this message
        return {"reply": START_REFUSED, "tell_owner": "Send him exactly this line, nothing more."}
    home, settings, conn = _open()
    try:
        got = autodm.start_from_link(settings, conn, home, link, str(params.get("name") or ""))
    finally:
        conn.close()
    card = got.get("card")
    rest = buttons.deliver(settings, card) if card is not None and card.keys else got["text"]
    if not rest:
        return {"reply": f"{got['said']} The card with its buttons is in your chat.",
                "tell_owner": "The card with the buttons is already in his chat. Tell him this in one short line; if "
                             "it is waiting for his texts, say he can choose them there or send them as DM: … and "
                             "Reply: …. Don't repeat the card."}
    return {"reply": rest, "tell_owner": "Send him the reply exactly as it is."}


TEXT_REFUSED = ("I can only use texts and links you wrote yourself. Send them in your message, like: DM: … Reply: … "
                "(or just the link).")


def tool_autodm_text(params):
    parts = {k: str(params.get(k) or "").strip().strip('"\u201c\u201d').strip() for k in ("dm", "reply", "link")}
    if not any(parts.values()):
        return {"reply": "Send me the texts like this: DM: … and Reply: …", "tell_owner": "Send him the reply as it is."}
    if any(v and not _in_heard(v) for v in parts.values()):     # his own words only, exactly as he wrote them
        return {"reply": TEXT_REFUSED, "tell_owner": "Send him exactly this line, nothing more."}
    home, settings, conn = _open()
    try:
        word = str(params.get("name") or "").strip()
        name = autodm.find(settings, word, conn) if word else None
        if name is None:
            reply = (autodm.unknown(settings, conn, word) if word else
                     f"Which auto-DM are these texts for? Yours: {autodm.names_line(settings, conn)}.")
        else:
            reply = autodm.set_texts(settings, conn, name, parts["dm"], parts["reply"], parts["link"])
    finally:
        conn.close()
    return {"reply": reply, "tell_owner": "Send him the reply exactly as it is."}


FILL_REFUSED = ("I can only put your own words into a draft's gap. Send them in your message, like: "
                "/fill 10 getting the deploy key right took three tries")


def tool_fill(params):
    answer = str(params.get("answer") or "").strip().strip('"\u201c\u201d').strip()
    if not answer or not _in_heard(answer):             # his own words only, exactly as he wrote them
        return {"reply": FILL_REFUSED, "tell_owner": "Send him exactly this line, nothing more."}
    home, settings, conn = _open()
    try:
        raw = str(params.get("draft") or "").strip().lstrip("#")
        did = int(raw) if raw.isdigit() else writer.open_gap_draft(conn)
        if did is None:
            return {"reply": "No draft is waiting with a [gap] to fill. See /drafts.",
                    "tell_owner": "Send him the reply exactly as it is."}
        try:
            writer.fill(settings, conn, keys.KeyPool.from_env(settings, conn), did, answer)
        except drafts.DraftError as e:
            return {"reply": str(e), "tell_owner": "Send him the reply exactly as it is."}
        card = buttons.draft_card(settings, conn, home, did)
    finally:
        conn.close()
    rest = buttons.deliver(settings, card)
    if not rest:
        return {"reply": f"Draft #{did} now has your answer. Its new card, with Post and Skip, is in your chat.",
                "tell_owner": "The new draft card with its buttons is already in his chat. Tell him this in one short "
                             "line. Don't repeat the card. It is NOT posted now: his Post button or /post posts it (or, when "
                             "he turned his LinkedIn tap rule off, its card says when it goes out by itself)."}
    return {"reply": rest, "tell_owner": "Send him the reply exactly as it is. It is NOT posted."}


MAIL_REFUSED = ("Put the e-mail address in your message (typed, like name@company.com) and I'll write it. I only send "
                "to addresses you gave me yourself.")


def tool_mail(params):
    from vidur import mail
    to, cc = str(params.get("to") or "").strip(), params.get("cc") or ""
    said = heard().lower()
    wanted = mail.addresses(to) + mail.addresses(cc)
    if not mail.addresses(to) or any(a not in said for a in wanted):   # only addresses he typed, in this message
        return {"reply": MAIL_REFUSED, "tell_owner": "Send him exactly this line, nothing more."}
    home, settings, conn = _open()
    try:
        try:
            mid = mail.make(conn, to, str(params.get("subject") or ""), str(params.get("body") or ""), cc,
                            bool(params.get("attach_resume")))
        except mail.MailError as e:
            return {"reply": f"I couldn't make the e-mail: {e}.", "tell_owner": "Fix it and call vidur_mail again."}
        card = buttons.mail_card(conn, mid)
        connected = bool(mail.gmail_keys(settings)[0])
    finally:
        conn.close()
    rest = buttons.deliver(settings, card)
    note = "" if connected else (" Your Gmail is not connected yet, so Send won't work until GMAIL_ADDRESS and "
                                 "GMAIL_APP_PASSWORD are on the server.")
    if not rest:
        return {"mail": mid, "sent": False,
                "reply": f"E-mail #{mid} is ready in your chat. Tap ✉ Send to send it, or tell me what to change.{note}",
                "tell_owner": "The e-mail card with Send and Skip is already in his chat. Tell him this in one short "
                             "line; don't repeat the e-mail. It is NOT sent: only his Send tap sends it. For a change "
                             "he asks for, call vidur_mail again with the new text: the new card replaces the old one."}
    return {"mail": mid, "sent": False, "reply": rest + ("\n" + note.strip() if note else ""),
            "tell_owner": "Send him the reply exactly as it is. It is NOT sent."}


def tool_linkedin_numbers(params):
    home, settings, conn = _open()
    try:
        path = linkedin_file.allowed(params.get("path"), home)
        if path is None:
            return {"result": "Vidur reads only an .xlsx file the owner sent in this chat (Hermes' document folder) or "
                              "one in Vidur's inbox folder.",
                    "tell_owner": "Ask him to send LinkedIn's analytics file (Analytics → Content → Export) here."}
        return {"result": linkedin_file.import_file(settings, conn, path),
                "note": "Show it to him as it is; add no number of your own."}
    finally:
        conn.close()


def tool_learn(params):
    home, settings, conn = _open()
    try:
        action = str(params.get("action") or "learned").strip().lower()
        if action == "add":
            r = learn.add_rule(conn, str(params.get("rule") or ""), params.get("place"), via="chat", waiting=True)
            return {"rule": r["id"], "place": r["place"], "text": r["text"], "on": False,
                    "tell_owner": f"Rule {r['id']} is saved but WAITS for his yes. Ask with the clarify tool, the "
                                 f"rule in one line exactly as saved and then \"Save this rule?\", with exactly two "
                                 f"choices, \"Yes\" and \"No\". Only after Yes call vidur_learn with action 'confirm' and "
                                 f"rule {r['id']}. He can also send /rule on {r['id']}."}
        if action in ("confirm", "drop"):
            n = int(params.get("rule") or 0) if str(params.get("rule") or "").isdigit() else 0
            got = learn.confirm(conn, n) if action == "confirm" else learn.drop(conn, n)
            return {"result": (f"Rule {n} {'is on' if action == 'confirm' else 'is dropped'}: {got['text']}" if got
                               else f"No rule {n}."), "rules": learn.rules_text(conn)}
        if action == "rules":
            return {"rules": learn.rules_text(conn)}
        return {"learned": learn.text(settings, conn),
                "note": "Vidur's own data. Use it as it is; add no number of your own."}
    except ValueError as e:
        return {"result": str(e)}
    finally:
        conn.close()


TOOLS = [
    ("vidur_today", tool_today, "Today's facts from Vidur's own data: the owner's channels' numbers, what is taking off in "
     "each niche (with links), this week's top ideas, coming releases. Use it for 'today's update', 'what's going "
     "on', 'aaj ka update', 'kya chal raha hai'.",
     {}),
    ("vidur_ideas", tool_ideas, "This week's video ideas with ratings for the owner's channels (ids like M11, G15, A12). "
     "Use it when he asks for ideas, or about one idea id.",
     {"channel": {"type": "string", "enum": ["allthings", "gamingthings", "animethings"],
                  "description": "Optional: one channel only"},
      "idea_id": {"type": "string", "description": "Optional: one idea's full card, for an id like G12"}}),
    ("vidur_pack", tool_pack, "The owner takes an idea: use it when he says 'accept G12', 'I'll take G12', 'pack for G12', "
     "'G12 liya', 'G12 le raha hoon', 'G12 banaunga', 'G12 ka pack' or 'G12 ka script'. Marks the idea as taken and "
     "makes its script pack (about half a minute). "
     "Do not write the script yourself: Claude Code writes it on his laptop from the pack.",
     {"idea_id": {"type": "string", "description": "The idea's id, like G12, M15 or A11"}}),
    ("vidur_numbers", tool_numbers, "The owner's own channels' private numbers, read-only: watch hours, Shorts views, "
     "subscribers gained and lost, where viewers come from, most watched videos.", {}),
    ("vidur_fill", tool_fill, "The owner answers a gap in one of his drafts: the part in square brackets that ends "
     "with a question mark, like [what was hard?] or [number?]. Use it when he tells you what goes in a draft's gap. "
     "Pass his answer copied exactly from his message, and the draft number if he gave one. Vidur rewrites the draft "
     "with his answer and sends him its new card. It is NOT posted now: his Post button or /post posts it (or, "
     "when he turned his LinkedIn tap rule off, its card says when it goes out by itself).",
     {"answer": {"type": "string", "description": "His answer, copied exactly from his message"},
      "draft": {"type": "string", "description": "Optional: the draft's number, like 10"}}),
    ("vidur_mail", tool_mail, "Write an e-mail for the owner to send from his own Gmail. Use it only when he asks "
     "for an e-mail to someone and types their address in his message (copy the address exactly). Write the whole "
     "e-mail in his voice and in the language he asks for (English if he doesn't say): a greeting, the text, and a "
     "sign-off with his name. Use only facts he gave or that Vidur's data shows; for anything only he knows (a date, a "
     "number, a name) put a gap in square brackets, like [date of the interview?], and he fills it. Vidur shows him "
     "a card with To, Subject and the text, with Send and Skip buttons. It is NOT sent: only his Send tap sends it, "
     "and you cannot send it. For a change he asks for ('make it shorter'), call this again with the whole new text: "
     "the new card replaces the old one. Set attach_resume only when he asks for his resume or CV to go with it.",
     {"to": {"type": "string", "description": "The one address to send to, exactly as he typed it"},
      "subject": {"type": "string", "description": "The subject line"},
      "body": {"type": "string", "description": "The whole e-mail text, from the greeting to his name"},
      "cc": {"type": "string", "description": "Optional: addresses to copy, as he typed them, separated by commas"},
      "attach_resume": {"type": "boolean", "description": "Optional: attach his resume (only when he asks)"}}),
    ("vidur_linkedin_numbers", tool_linkedin_numbers, "Read LinkedIn's analytics file that the owner sent in this chat "
     "(an .xlsx he exported on LinkedIn: Analytics → Content → Export) and save each post's numbers on Vidur's "
     "LinkedIn drafts, so Vidur learns what works. Use it when he sends an .xlsx file from LinkedIn: pass the path "
     "the message says the file is saved at. Read-only: it posts and sends nothing.",
     {"path": {"type": "string", "description": "Where the file is saved, exactly as the message says"}}),
    ("vidur_draft", tool_draft, "Save a post for the owner's Telegram channel as a draft. It is NOT posted: only the owner's "
     "/post command posts. Use it when he asks you to write something for his Telegram channel. Never for LinkedIn: "
     "a LinkedIn draft is written with vidur_linkedin and changed with vidur_linkedin_edit.",
     {"text": {"type": "string", "description": "The post exactly as it should appear"}}),
    ("vidur_linkedin", tool_linkedin, "Write a LinkedIn post for the owner's own profile, in his voice, from his real "
     "work (his project work log, GitHub releases, his best videos), with a picture. It is only saved as a draft: "
     "only the owner's /post command posts. Use it for 'write something for LinkedIn', 'a LinkedIn post on ClipKaro', "
     "'LinkedIn ke liye kuch likho', and when he answers Vidur's 7 PM question about today's LinkedIn post with an "
     "idea (pass his idea as 'about'). Takes about a minute. Never write the LinkedIn post yourself.",
     {"about": {"type": "string", "description": "Optional: what it should be about, in the owner's words"}}),
    ("vidur_linkedin_edit", tool_linkedin_edit, "Change one of the owner's LinkedIn drafts when he asks: rewrite its "
     "words, make a new picture, or both ('remake this post', 'mention everything Vidur does', 'use a real image', "
     "'change the image', 'make it shorter', 'image badlo'). Vidur rewrites the post with his checks, makes the new "
     "picture by code (a real photo, or a list card with icons for a timeline or a list) and sends him the same "
     "draft's new card with Post and Skip. It is NOT posted: only his tap posts it. Pass 'change' with what he wants "
     "changed in the words, in his words; or 'text' with the whole post when he gave it or said yes to a version "
     "shown in this chat; and 'picture' when he asks for a new or different picture (what it should show, or 'new'). "
     "When he asks only about the picture, pass only 'picture': the words stay exactly as they are. Every picture "
     "has a photo behind it; pass picture 'plain' only when he asks for no image (like 'remove the image, make it "
     "plain'). Takes about a minute. Never write the post or the picture's code yourself, never send HTML or a post to copy.",
     {"draft": {"type": "string", "description": "The draft's number, like 21; empty for the newest LinkedIn draft"},
      "change": {"type": "string", "description": "Optional: what to change in the words, in the owner's words"},
      "text": {"type": "string", "description": "Optional: the whole new post, when he gave it or accepted it in "
                                                "this chat"},
      "picture": {"type": "string", "description": "Optional: what the new picture should show, like 'a timeline "
                                                   "of the releases with icons', 'a laptop with code behind the "
                                                   "words', 'new', or 'plain' only when he asks for no image"}}),
    ("vidur_business", tool_business, "The owner's business numbers: the scoreboard (last 7 days per channel, Instagram, "
     "GitHub), his weekly goals and how far along they are, and the monetisation tracker (both YouTube bars, the date "
     "at this pace, what 1 Feb 2027 needs a day). Use it for 'how am I doing', 'where are my goals', 'when will I "
     "monetise', 'hisaab do', 'monetise kab hoga'.",
     {}),
    ("vidur_goal", tool_goal, "Set or drop one of the owner's weekly goals when he asks. A counted goal is written "
     "'<channel>: <number> <shorts|long videos|streams> a week' or 'linkedin: <number> posts a week'.",
     {"goal": {"type": "string", "description": "The goal, like 'gaming: 5 shorts a week'"},
      "drop": {"type": "integer", "description": "Instead: the number of a goal to drop"}}),
    ("vidur_scout", tool_scout, "The owner's daily watches (the scout): Clip Scout (the last day's most-viewed videos that "
     "can be clipped, for his clipping channel), tech news, new jobs that match his skills, and keyword watches he "
     "asks for. Action 'show' with watch clips, news, jobs or W1 for 'today's clip videos', 'any tech news', 'any "
     "new jobs?'. Action 'add' when he asks for a daily list on something ('send me GTA 6 news every day at 9'): about "
     "= the search words, time = when; it stays off until he says yes. Also 'list', 'on', 'off', 'time', 'drop'.",
     {"action": {"type": "string", "enum": ["list", "show", "add", "on", "off", "time", "drop", "pick"]},
      "watch": {"type": "string", "description": "For show, on, off, time, drop: clips, news, jobs, repos, or W1, W2 …"},
      "numbers": {"type": "string", "description": "For pick: the Clip Scout list's numbers he wants for ClipKaro, "
                                                   "like '3' or '3 7'"},
      "about": {"type": "string", "description": "For add: the words to search news for, like 'GTA 6'"},
      "name": {"type": "string", "description": "For add: optional short name"},
      "time": {"type": "string", "description": "For add or time: like 9am, 9:30pm or 21:00"}}),
    ("vidur_learn", tool_learn, "What Vidur has learned about the owner, and his rules. When he corrects Vidur's work ('this "
     "sounds like AI', 'don't write like this', 'don't send clips like these', 'ye AI jaisa laga', 'aisa mat likho'), "
     "points out a mistake in it (a wrong year, name or picture) or gives feedback for later ('remember this', 'next "
     "time', 'from now on', 'yaad rakhna', 'aage se'), save it as a rule with "
     "action 'add': rule = the lesson in his words, place = linkedin, script, news, clips, instagram (his taste for "
     "Vidur's Instagram posts, memes and reels: their words, jokes, pictures, looks, songs, facts) or all. This is how "
     "Vidur remembers: never say he can't. It waits for his "
     "yes; after his yes call action 'confirm'. Action 'learned' shows what Vidur learned (ideas he takes, clips he "
     "picks, LinkedIn results); 'rules' lists his rules; 'drop' removes one.",
     {"action": {"type": "string", "enum": ["learned", "rules", "add", "confirm", "drop"]},
      "rule": {"type": "string", "description": "For add: the lesson in his words. For confirm or drop: the rule's number"},
      "place": {"type": "string", "enum": ["linkedin", "script", "news", "clips", "instagram", "all"],
                "description": "For add: where it applies"}}),
    ("vidur_autodm_status", tool_autodm_status, "See how the owner's Instagram auto-DMs are going: on or off, how many got "
     "the DM, failed or were skipped, whether Instagram's limit paused it and until when, the DMs sent in the last hour, "
     "and the last stop with its reason. Read-only. Use it whenever he asks if an auto-DM is working, how many got the "
     "DM, or why it stopped. name = one auto-DM (like oracle), or empty for all of them.",
     {"name": {"type": "string", "description": "The auto-DM's name, like oracle; empty for all"}}),
    ("vidur_autodm_stop", tool_autodm_stop, "Stop one of the owner's named Instagram auto-DMs when he asks, like 'Oracle "
     "auto DM off', 'stop the oracle auto-DM' or 'oracle auto DM band karo'. It only stops: it sends nothing. "
     "name = the auto-DM's name (like oracle), its reel's link, or 'all' to stop every one. If he named none, call it "
     "with an empty name: it lists them and asks which.",
     {"name": {"type": "string", "description": "The auto-DM's name, like oracle, or its reel's link; 'all' for "
                                                "every one"}}),
    ("vidur_instagram_edit", tool_instagram_edit, "Change one of the owner's Instagram posts (the ones Vidur makes for "
     "his accounts, shown on a preview card with Post now and Skip) when he asks: new words, a different or better "
     "picture, a background photo, a different look, text that fits, a carousel (slides) or one picture, or all of it "
     "('the h is cut off', 'no background image', 'same image again, use another', 'make the hook catchier', 'make it "
     "a carousel', 'just one picture', 'redo this post'). Vidur redraws it by code, "
     "puts it online and sends the same post's new preview card; with no tap it goes out at its time (an hour from "
     "now if that has passed), even a post he skipped. change = what he wants, in his words. draft = the post's number "
     "if he gave it or it is in the card he replied to ('post #28'); image = the path of the picture he replied to or "
     "sent, as shown in his message (like /home/…/.hermes/cache/images/img_….jpg), so the right post is found. Takes "
     "about a minute. Vidur's critic looks at the new card first and redraws a weak one; when his words say how all "
     "his posts should be ('use the whole space', 'always use the film's own pictures'), the lesson is kept for every "
     "post after, by itself. Memes (Vidur posts two a day per account by himself, since 1.12.0) change the same "
     "way: the meme writer makes that meme again with his words ('not funny', 'use a Hera Pheri template', 'shorter "
     "punchline'). Never write HTML or code for a picture, never say you can't make or change pictures.",
     {"change": {"type": "string", "description": "What to change, in the owner's words"},
      "draft": {"type": "string", "description": "Optional: the post's number, like 28"},
      "image": {"type": "string", "description": "Optional: the path of the picture he replied to or sent, from "
                                                 "his message"}}),
    ("vidur_make", tool_make, "Make a new Instagram post for one of the owner's accounts NOW, on what he names, on top "
     "of the day's plan: a news post (kind post), a meme (kind meme) or a GIF meme Reel (kind reel). Use it whenever "
     "he asks for a post, a meme or a reel on something ('make memes on ZeroLag in Bigg Boss', 'make a news post on "
     "the GTA 6 trailer', 'ek aur post daalo iss pe', 'iss trend pe meme banao'), even while Vidur's own memes are "
     "paused. Vidur searches the web for the topic, writes it with all his checks, draws it, and sends the real card "
     "to his chat in 2 to 5 minutes: it waits for his Post or Skip tap (with 'at', it goes out at that time unless he "
     "taps Skip; a Reel goes out an hour later, or at 'at', unless he taps Skip). account = the account he named or the one the topic "
     "fits: allthings for films, series and Indian pop culture, gamingthings for gaming, tech, phones and software. "
     "For several memes, call it once per meme. Never write the post or meme yourself and never answer with ideas "
     "instead: this tool makes the real thing.",
     {"kind": {"type": "string", "enum": ["post", "meme", "reel"]},
      "account": {"type": "string", "description": "allthings or gamingthings (or the account's name he used)"},
      "topic": {"type": "string", "description": "What it is about, in his words with the key names, like 'ZeroLag "
                                                 "(Arjun Rao) in Bigg Boss 20'"},
      "at": {"type": "string", "description": "Optional: when it goes out unless he taps Skip, like 8pm; empty = it "
                                              "waits for his tap"}}),
    ("vidur_settings", tool_settings, "See or change how Vidur works, when the owner asks in his message: the number "
     "and times of news posts per account (instagram.posts.accounts.<account>.times: one more time = one more post a "
     "day), posts or memes on an account on or off, meme times and counts, the GIF Reel time, the daily watches (clips, "
     "news, jobs: on, time, how many), YouTube comment replies (on, limits), the LinkedIn card time, alerts, his sleep "
     "hours, what Vidur calls him, the post signature, the AI model of each job (ai.writer, ai.checker, ai.backup, "
     "ai.advisor, ai.meme_writer, ai.meme_judge, ai.meme_spare; the AIs that look at pictures: ai.looker, "
     "ai.looker_second), and LinkedIn's tap rule (linkedin.needs_tap: true = "
     "the daily post waits for his Post tap; false = it goes out by itself linkedin.auto_minutes after its card unless "
     "he taps Skip). Action 'show' with setting = a name or a group (like instagram.posts.accounts.gamingthings) shows "
     "the values, or with no setting lists what can change; 'change' sets one (setting = its dotted name, value = the "
     "new value: a list like [\"10:00\", \"15:00\"] for times, true or false for on, a number, or for an AI job "
     "{\"service\": \"gemini\", \"model\": \"gemini-3.5-flash\"} with the service groq, gemini or nvidia); 'undo' takes "
     "back the last change. Show first when unsure of a name or of the current value. Keys, service limits and "
     "Hermes' settings can't be changed; for the server itself use the terminal tool (each command waits for his "
     "tap).",
     {"action": {"type": "string", "enum": ["show", "change", "undo"]},
      "setting": {"type": "string", "description": "The setting's dotted name, like "
                                                   "instagram.posts.accounts.allthings.times"},
      "value": {"type": "string", "description": "For change: the new value, like [\"10:00\", \"15:00\", \"20:00\", "
                                                 "\"22:00\"], true, false or 5; for an AI job a JSON object like "
                                                 "{\"service\": \"groq\", \"model\": \"openai/gpt-oss-120b\"}"}}),
    ("vidur_jobs", tool_jobs, "Vidur's timed jobs on the server (the morning brief, the 9 AM daily report, hot alerts, "
     "the weekly plan, the Sunday review, the health card, the 72-hour video check, posting, memes, the scout's "
     "watches, Instagram comments, auto-DMs, YouTube replies, collecting data). Action 'list' shows them and when "
     "they run; 'run' runs one now ('send me the brief again', 'run the daily report now'); 'pause' and 'resume' stop "
     "or restart one; 'time' moves a once-a-day job to another time (time = like 8:30am). Use it when he asks for "
     "any of these. Pausing posting stops every post going out.",
     {"action": {"type": "string", "enum": ["list", "run", "pause", "resume", "time"]},
      "job": {"type": "string", "description": "The job: brief, daily, alerts, week, review, health, videocheck, "
                                               "publish, memes, scout, social, autodm, ytreplies, collect, night "
                                               "(1 AM learning, 8 AM report)"},
      "time": {"type": "string", "description": "For time: the new time, like 8:30am or 20:00"}}),
    ("vidur_command", tool_command, "Run one of Vidur's own commands on the server and read its output, the same ones "
     "Claude Code runs over SSH. Use it for anything about Vidur's work that no other tool covers, before ever "
     "saying you can't. Commands: status (what is set up, limits used today), ideas [channel], numbers, daily, score "
     "[channel], monetise, goals, review, timing [channel] (when to post), audit [channel], comments [channel], "
     "hitrate, alerts (what is hot now), title \"<title>\" (check a title), learned, rule, scout [clips|news|jobs], "
     "watch list, repos (the repo watch: new GitHub repos for his projects) | repos check <link> (is this GitHub repo or "
     "Hugging Face model worth it for one of his projects? takes 1 to 4 minutes) | repos tasks | repos new, memes status | memes moments (trending moments) | memes bank | memes experiments (the daily "
     "experiment memes: each style tried, his rating, its numbers) | memes picks (the memes he sent as great, what "
     "was kept from each) | memes lessons (what the night taught the meme writer) | memes night (last night's "
     "report) | memes library find films|gaming <a "
     "joke idea> (which meme templates fit), ytreplies [status], brief, week, pack G12, goal \"<goal>\". "
     "command = the command and its words, like 'timing gaming' or 'memes moments'.",
     {"command": {"type": "string", "description": "The command with its words, like 'memes moments'"}}),
    ("vidur_meme_pick", tool_meme_pick, "Keep a meme the owner sends as a GREAT one to learn from, when his message "
     "says so (\"my pick\", \"meme for you\", \"isse seekho\", \"learn from this\", \"great meme\"); a picture for "
     "something else (a LinkedIn screenshot, a post to change) never goes here, and when unsure, ask him: "
     "Vidur studies it tonight (its joke, template, context and style), decides what the pages keep from it and "
     "reports at 8 AM. Use it whenever he sends a meme to learn from; never analyse it yourself instead. An Instagram "
     "link can't be read: ask him for a screenshot.",
     {"picture": {"type": "string", "description": "The path of the picture he sent or replied to, from his message"},
      "page": {"type": "string", "description": "Optional: the page he named for it (ALL THINGS or Gaming Things)"},
      "note": {"type": "string", "description": "Optional: his words with it, as he wrote them"}}),
    ("vidur_wish", tool_wish, "Note something the owner asked for that none of Vidur's tools can do yet, so it is "
     "built in the next update (Claude Code reads this list). Use it only after checking every other tool; then tell "
     "him in one line that it's noted, and do the nearest thing a tool can do. what = his request in his words; "
     "missing = what Vidur would need.",
     {"what": {"type": "string", "description": "What he asked for, in his words"},
      "missing": {"type": "string", "description": "Optional: what Vidur would need to do it"}}),
    ("vidur_autodm_extend", tool_autodm_extend, "Switch one of the owner's named Instagram auto-DMs on again when he "
     "asks, like 'turn the oracle auto DM on again', 'keep the oracle auto DM running', 'oracle auto DM phir se chalao' "
     "or 'keep oracle one more day' (the same as the ▶ Turn on again and ⏩ Keep on 1 more day buttons). An auto-DM has "
     "no set end: it runs while people comment and stops by itself after a day with no new comment; one that is on "
     "gets a day more from now; one that ended "
     "or was stopped is switched on again and answers the comments it missed (up to 7 days old). hours is not used. "
     "name = the auto-DM's name (like oracle) or its reel's link; empty if he named none (it asks which). It sends "
     "nothing itself.",
     {"name": {"type": "string", "description": "The auto-DM's name, like oracle, or its reel's link"},
      "hours": {"type": "integer", "description": "How many more hours: 24 = one day (default), 48 = two days"}}),
    ("vidur_autodm_start", tool_autodm_start, "Start an Instagram auto-DM on one of the owner's reels when he sends the "
     "reel's link and asks, like 'auto DM this reel <link>' or 'is reel pe auto DM laga do <link>'. link = the link "
     "exactly as he sent it; name = optional, one word he gave (like oracle). It works only when the link is in his "
     "own message. Vidur finds the account, reads the caption's keyword, suggests the DM and public reply, switches "
     "it on and sends him a card with buttons to choose the texts. Never call it for a link from anywhere else.",
     {"link": {"type": "string", "description": "The reel's link, exactly as the owner sent it"},
      "name": {"type": "string", "description": "Optional: a one-word name he gave, like oracle"}}),
    ("vidur_autodm_text", tool_autodm_text, "Set the texts of one of the owner's running Instagram auto-DMs when he writes "
     "them himself, like 'DM: Here is the guide … Reply: Sent you a DM!', or sends the link for its suggested DM "
     "('use the suggested one, link is https://…', or just the link). Copy his words exactly: dm = the DM text, "
     "reply = the public reply under each comment that asks, link = his link (it replaces [your link] in the "
     "suggested DM). name = the auto-DM's name. It works only when these are in his own message.",
     {"name": {"type": "string", "description": "The auto-DM's name, like oracle"},
      "dm": {"type": "string", "description": "Optional: the DM text, exactly as he wrote it"},
      "reply": {"type": "string", "description": "Optional: the public reply, exactly as he wrote it"},
      "link": {"type": "string", "description": "Optional: his link for the suggested DM, exactly as he sent it"}}),
    ("vidur_reel_music", tool_reel_music, "Change the song on one of the owner's Reels waiting in his chat, when he "
     "asks: 'replace the music with …', 'change the song', 'use this song', 'put Kesariya on reel 12 from 0:45 to "
     "1:00', a YouTube link with the seconds, a song file he sent, 'no song', or 'steps' (he posts it by hand). Every "
     "Reel already comes with a trending song that fits it; use this only when he wants another. reel = the Reel's "
     "number (empty: his newest waiting Reel); song = the YouTube link exactly as he sent it, a song name (with the "
     "artist if he said it), 'file' for the audio or video file he just sent in this chat, 'none' for no song, or "
     "'steps'; start and end = where the part of the song begins and ends, in seconds or m:ss, only if he said them. "
     "Vidur puts the song on and sends the Reel's card again with its buttons (a song from YouTube is downloaded by "
     "his laptop first); the Reel waits for his song, then goes out 30 minutes after it is in. Never say it is posted.",
     {"reel": {"type": "string", "description": "Optional: the Reel's number, like 12"},
      "song": {"type": "string", "description": "A YouTube link exactly as he sent it, a song name, 'file', 'none' "
                                                "or 'steps'"},
      "start": {"type": "string", "description": "Optional: where the part of the song starts, like 0:45 or 45"},
      "end": {"type": "string", "description": "Optional: where it ends, like 1:00 or 60"}}),
]


# --- commands (code only; the AI is not involved) -------------------------------------------------------------

# Chat apps, where anyone could write to the bot: there only the owner's own account counts.
# Anything else (Hermes' command line on the server, the dashboard) can only be reached by the owner.
CHAT_PLATFORMS = frozenset("""telegram discord whatsapp slack signal matrix email sms teams google_chat qqbot irc
mattermost line wechat""".split())


def _platform(source) -> str:
    value = getattr(source, "platform", "") if source is not None else ""
    value = getattr(value, "value", value)              # an enum in some Hermes versions
    return str(value or "").lower().rsplit(".", 1)[-1]


def _from_owner(source) -> bool:
    platform = _platform(source)
    if platform not in CHAT_PLATFORMS:
        return True
    ok = str(getattr(source, "user_id", "") or "") in _owner_ids()
    log.info("vidur: command from %s, owner=%s", platform, ok)
    return ok


def _with_buttons(card, source, settings):
    """A reply with buttons: in his Telegram chat Vidur sends it himself (Hermes can't put buttons under a command's
    reply) and Hermes sends nothing; anywhere else, or if that fails, the same text goes back to Hermes."""
    chat = getattr(source, "chat_id", None) if source is not None else None
    if not card.keys or _platform(source) != "telegram" or not chat:
        return card.plain()
    try:
        buttons.send(telegram.token(settings), str(chat), card)
        return None
    except buttons.Unsent as e:
        return e.rest
    except (telegram.SendError, OSError) as e:
        log.warning("vidur: card with buttons not sent, sending it plain: %s", e)
        return card.plain()


def _command(fn, needs_owner: bool = True):
    def handler(raw_args: str = "", source=None, **kwargs):
        if needs_owner and not _from_owner(source):
            return "Only the owner can do that."
        home, settings, conn = _open()
        try:
            got = fn(settings, conn, home, (raw_args or "").strip())
            return _with_buttons(got, source, settings) if isinstance(got, buttons.Card) else got
        except drafts.DraftError as e:
            return str(e)
        except Exception as e:
            log.warning("vidur: command failed: %s", e)
            return keys.scrub(f"That didn't work: {type(e).__name__}: {e}")[:300]
        finally:
            conn.close()
    return handler


def cmd_drafts(settings, conn, home, arg):
    if arg:
        return buttons.draft_card(settings, conn, home, arg)
    return buttons.queue_card(settings, conn)


def cmd_post(settings, conn, home, arg):
    if not arg:
        return "Which draft? /post N (see /drafts). LinkedIn at a time: /post N 5pm"
    draft_id, _, when = arg.partition(" ")
    return drafts.post(conn, settings, draft_id, when=when.strip() or None, home=home)


def cmd_fill(settings, conn, home, arg):
    """/fill N <his words>: his answer to draft N's [gap?]. /fill <his words>: the newest draft with a gap."""
    first, _, rest = (arg or "").strip().partition(" ")
    if first.lstrip("#").isdigit():
        did, answer = int(first.lstrip("#")), rest
    else:
        did, answer = writer.open_gap_draft(conn), arg or ""
        if did is None:
            return "No draft is waiting with a [gap] to fill. See /drafts."
    if not answer.strip():
        return f"Write your answer after the number: /fill {did} <what goes in the gap>"
    _say(f"Putting your answer into draft #{did}...")
    writer.fill(settings, conn, keys.KeyPool.from_env(settings, conn), did, answer)
    return buttons.draft_card(settings, conn, home, did)


def cmd_linkedin(settings, conn, home, arg):
    _say("Writing the LinkedIn draft (about a minute)...")
    pool = keys.KeyPool.from_env(settings, conn)
    got = writer.write(settings, conn, pool, home, arg or None)
    return buttons.draft_card(settings, conn, home, got["id"])


# Where Hermes keeps the photos sent to the bot (the newer folder, and the older one some installs still use).
IMAGE_DIRS = ("cache/images", "image_cache")
IMAGE_MINUTES = 60


def newest_image(hermes: Path, now: float, minutes: int = IMAGE_MINUTES) -> Path | None:
    found = [f for d in IMAGE_DIRS if (hermes / d).is_dir() for f in (hermes / d).iterdir()
             if f.is_file() and f.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp")
             and now - f.stat().st_mtime <= minutes * 60]
    return max(found, key=lambda f: f.stat().st_mtime) if found else None


def cmd_image(settings, conn, home, arg):
    if not arg:
        return "Which draft? Send the screenshot first, then: /photo N"
    d = drafts.get(conn, arg)
    if (d.get("target") or "telegram") != "linkedin":
        return f"Draft #{d['id']} is for Telegram; a picture goes only on LinkedIn drafts."
    shot = newest_image(Path(home).parent, time.time())
    if shot is None:
        return (f"No photo came in the last {IMAGE_MINUTES} minutes. Send the screenshot as a photo, then "
                f"/photo {d['id']}")
    keep = Path(home) / "out" / "linkedin" / f"shot-{d['id']}-{int(time.time())}{shot.suffix.lower()}"
    keep.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(shot, keep)                  # Hermes clears its own cache; the draft keeps its copy
    drafts.attach(conn, d["id"], str(keep))
    card = buttons.draft_card(settings, conn, home, d["id"])
    card.text = "Picture changed.\n\n" + card.text
    return card


def cmd_result(settings, conn, home, arg):
    draft_id, _, rest = arg.partition(" ")
    if not draft_id or not rest.strip():
        return "Send it like this: /result 7 1200 views 35 likes 4 comments (the numbers under the LinkedIn post)"
    return drafts.record_result(conn, draft_id, rest)


def cmd_linkedin_numbers(settings, conn, home, arg):
    return linkedin_file.command(settings, conn, home)


def cmd_skip(settings, conn, home, arg):
    if not arg:
        return "Which draft? /skip N (see /drafts)."
    return drafts.skip(conn, arg)


def cmd_ideas(settings, conn, home, arg):
    channel = None
    if arg:
        channel = cards.which_channel(settings, conn, arg)
        if channel is None:
            names = ", ".join(c["niche"] for c in settings.channels("own"))
            return f"I don't know which channel '{arg}' is. Write it like this: /ideas gaming (or: {names})."
    return buttons.ideas_card(settings, conn, channel)


def cmd_idea(settings, conn, home, arg):
    if not arg:
        return "Which idea? /idea G12 (list: /ideas)."
    try:
        return buttons.idea_card(settings, conn, arg)
    except ValueError as e:
        return str(e)


def cmd_pack(settings, conn, home, arg):
    if not arg:
        return "Which idea? /pack G12 (list: /ideas)."
    if ideas.get(conn, arg) is None:
        return f"There is no idea called '{arg}'. List: /ideas"
    _say(f"Making the pack for {arg.upper()} (about half a minute)...")
    try:
        return make_pack(settings, conn, home, arg, via="command")
    except ValueError as e:
        return str(e)


def cmd_titlecheck(settings, conn, home, arg):
    if not arg:
        return ("Which title? Write it like this: /titlecheck GTA 6 ka naya leak // Vice City map | MAP LEAK\n"
                "(after | comes the thumbnail text. To name the channel, put it first: /titlecheck gaming: <title>)")
    try:
        return titles.message(settings, titles.check(settings, conn, arg))
    except ValueError as e:
        return str(e)


def cmd_alerts(settings, conn, home, arg):
    word = arg.lower()
    if word in ("off", "band", "stop"):
        alerts.switch(conn, False)
        return "Alerts off. To turn them back on: /alerts on (the morning brief keeps coming)."
    if word in ("on", "chalu", "start"):
        alerts.switch(conn, True)
        return "Alerts on: 7 AM with the brief, 2 PM and 8 PM, only when something is hot."
    return alerts.status(settings, conn)


def _channel_or_all(settings, conn, arg, command):
    """(the channel a word names, or None for all; an error reply or None)."""
    if not arg:
        return None, None
    channel = cards.which_channel(settings, conn, arg)
    if channel is None:
        names = ", ".join(c["niche"] for c in settings.channels("own"))
        return None, f"I don't know which channel '{arg}' is. Write it like this: /{command} gaming (or: {names})."
    return channel, None


def cmd_studio(settings, conn, home, arg):
    """/studio <channel> <number>: what Studio's Earn page shows, once a week, next to Vidur's own count."""
    word, _, rest = (arg or "").strip().partition(" ")
    if not word:
        names = ", ".join(c["niche"] for c in settings.channels("own"))
        return ("Send what Studio's Earn page shows for one channel: /studio gaming 12 lakh shorts, or /studio movies "
                f"812 hours ({names}).")
    channel, problem = _channel_or_all(settings, conn, word, "studio")
    return problem or monetise.save_studio(settings, conn, channel, rest)


def cmd_igreplies(settings, conn, home, arg):
    """/igreplies: the replies to comments on his Instagram posts and reels; /igreplies off gaming, /igreplies on
    gaming (1.19.0)."""
    from vidur.publish import igreplies
    return igreplies.command(settings, conn, arg, int(time.time()))


def cmd_important(settings, conn, home, arg):
    """/important: is his alerts bot set up and working; /important test sends it a test message (1.20.0)."""
    from vidur import important
    if arg.strip().lower() == "test":
        sent = important.send(settings, "✅ Vidur's alerts bot works. Only what needs you comes here.", conn=conn)
        return "Sent: look in your alerts bot." if sent else "Not sent: " + important.status_text(settings, conn) + "."
    return "Vidur · " + important.status_text(settings, conn) + "."


def cmd_ytreplies(settings, conn, home, arg):
    """/ytreplies: the replies to comments on his videos; /ytreplies off gaming, /ytreplies on gaming."""
    from vidur.publish import ytreplies
    return ytreplies.command(settings, conn, arg, int(time.time()))


def cmd_week(settings, conn, home, arg):
    _say("Making the week's plan (a minute or two)...")
    pool = keys.KeyPool.from_env(settings, conn)
    return week.message(week.build(settings, conn, pool, home, say=_say))


def cmd_audit(settings, conn, home, arg):
    channel, problem = _channel_or_all(settings, conn, arg, "audit")
    return problem or audit.text(settings, conn, channel=channel)


def cmd_comments(settings, conn, home, arg):
    channel, problem = _channel_or_all(settings, conn, arg, "comments")
    return problem or comments.text(settings, conn, channel=channel)


def cmd_hitrate(settings, conn, home, arg):
    return hitrate.text(settings, conn)


_CTX = None


def _say(text: str) -> None:
    """A quick 'working on it' line in the chat while a slow command runs. Never stops the command."""
    try:
        if _CTX is not None and hasattr(_CTX, "post_message"):
            _CTX.post_message(text)
    except Exception:
        pass


def cmd_daily(settings, conn, home, arg):
    return daily.text(settings, conn, use_ai=False)


def cmd_score(settings, conn, home, arg):
    channel, problem = _channel_or_all(settings, conn, arg, "score")
    return problem or scoreboard.text(settings, conn, channel_only=channel)


def cmd_monetise(settings, conn, home, arg):
    channel, problem = _channel_or_all(settings, conn, arg, "monetise")
    return problem or monetise.text(settings, conn, channel_only=channel)


def cmd_goals(settings, conn, home, arg):
    return goals.text(settings, conn)


def cmd_goal(settings, conn, home, arg):
    return goals.command(settings, conn, arg)


def cmd_review(settings, conn, home, arg):
    return review.text(settings, conn, use_ai=False)


def _scout_list(which):
    def cmd(settings, conn, home, arg):
        now, new = int(time.time()), arg.lower() in ("new", "naya", "nayi", "fresh")
        if which == "clips" and (new or not scout.ran_today(settings, conn, which, now)):
            _say("Clip Scout is looking, one minute…")
        text = scout.show(settings, conn, keys.KeyPool.from_env(settings, conn), home, which, now, new=new)
        if which in ("clips", "jobs"):
            return (buttons.clips_card if which == "clips" else buttons.jobs_card)(conn, text)
        return text
    return cmd


def cmd_applied(settings, conn, home, arg):
    from vidur.scout import apply
    if (arg or "").strip().lower().startswith("reply"):
        return apply.reply_command(settings, conn, arg)
    return apply.applied_text(settings, conn)


def cmd_watches(settings, conn, home, arg):
    return scout.command(settings, conn, keys.KeyPool.from_env(settings, conn), home, arg, int(time.time()))


def cmd_repos(settings, conn, home, arg):
    """The repo watch (1.23.0): how it stands and the finds without an answer; a link is judged at once."""
    from vidur.scout import repo_watch, repos
    if any(repos.address([w]) for w in (arg or "").split()):
        _say("Reading its README and its code, 1 to 4 minutes…")
    return repo_watch.command(settings, conn, home, keys.KeyPool.from_env(settings, conn), arg, int(time.time()))


def cmd_clip(settings, conn, home, arg):
    return scout.clip(settings, conn, arg, int(time.time()))


def cmd_rule(settings, conn, home, arg):
    return learn.command(conn, arg)


def cmd_learned(settings, conn, home, arg):
    return learn.text(settings, conn)


def cmd_autodm(settings, conn, home, arg):
    """The Instagram auto-DMs, by name: the list with buttons, one's status, /autodm NAME on · /autodm NAME off, and
    /autodm <reel link> (starts one) · /autodm off <reel link> (code only). On or off without a name never guesses,
    even when there is only one."""
    now = int(time.time())
    link = next((w for w in (arg or "").split() if autodm.shortcode(w)), None)
    if link:
        rest = [w.lower() for w in (arg or "").split() if w != link]
        if any(w in ("off", "stop") for w in rest):
            return autodm.stop(settings, conn, link, now)
        got = autodm.start_from_link(settings, conn, home, link, next((w for w in rest if w != "on"), ""), now)
        return got["card"] or got["text"]
    words = (arg or "").strip().lower().split()
    action = next((w for w in words if w in ("on", "off")), None)
    rest = [w for w in words if w not in ("on", "off")]
    if len(words) - len(rest) > 1 or len(rest) > 1:
        return "Use /autodm to see them, /autodm oracle to see one, /autodm oracle on or /autodm oracle off."
    if not rest:
        return autodm.which_one(settings, conn, action) if action else autodm.overview_card(settings, conn, now)
    if action == "off":
        return autodm.stop(settings, conn, rest[0], now)
    name = autodm.find(settings, rest[0], conn)
    if name is None:
        if action == "on" and rest[0] == "all":
            return "Switch each auto-DM on by its name: " + autodm.which_one(settings, conn, "on")
        return autodm.unknown(settings, conn, rest[0])
    return autodm.start(settings, conn, name, now) if action == "on" else autodm.status(settings, conn, name, now)


def cmd_brief(settings, conn, home, arg):
    pool = keys.KeyPool.from_env(settings, conn)
    found: dict = {}
    text = report.morning(settings, conn, pool, home, use_ai=False, found=found)
    return buttons.brief_card(conn, text, found)


# Every hint is written as optional ("[N]", never "<N>"): Hermes leaves a command whose hint starts with "<" out of
# Telegram's "/" menu. Sent without a value, each command only asks which one, so tapping it in the menu is safe.
COMMANDS = [
    ("drafts", cmd_drafts, "Drafts waiting for you; /drafts N shows one exactly as it will go out", "[N]"),
    ("post", cmd_post, "Post draft N (Telegram channel or LinkedIn); /post N 5pm posts it at 5 PM", "[N] [time]"),
    ("skip", cmd_skip, "Drop draft N", "[N]"),
    ("fill", cmd_fill, "Your answer to a draft's [gap]: /fill N <your words>; Vidur rewrites it and shows it again",
     "[N] [your words]"),
    ("linkedin", cmd_linkedin, "Write a LinkedIn draft in your voice, with a picture; /linkedin <about what>",
     "[about]"),
    ("photo", cmd_image, "Put the screenshot you just sent on LinkedIn draft N", "[N]"),
    ("result", cmd_result, "A LinkedIn post's numbers: /result N 1200 views 35 likes 4 comments", "[N numbers]"),
    ("linkedin_numbers", cmd_linkedin_numbers, "Read LinkedIn's analytics file you sent (Analytics → Content → "
     "Export): every post's numbers at once", ""),
    ("brief", cmd_brief, "Today's update now, from Vidur's own data", ""),
    ("daily", cmd_daily, "Yesterday on each channel, the pace to monetise by 1 Feb, today's work (also at 9 AM)", ""),
    ("ideas", cmd_ideas, "This week's ideas; /ideas gaming for one channel with reasons", "[channel]"),
    ("idea", cmd_idea, "One idea in full: /idea G12", "[id]"),
    ("pack", cmd_pack, "Take an idea and make its script pack: /pack G12", "[id]"),
    ("alerts", cmd_alerts, "Hot alerts: today's, and /alerts off or /alerts on", "[on|off]"),
    ("titlecheck", cmd_titlecheck, "Check a title and thumbnail text: /titlecheck <title> | <thumbnail>",
     "[title | thumbnail]"),
    ("week", cmd_week, "The plan for the next 7 days, as a file (it also comes every Saturday at 7 PM)", ""),
    ("audit", cmd_audit, "Each channel's last 28 days, ending in one fix; /audit gaming for one", "[channel]"),
    ("comments", cmd_comments, "What viewers asked for, corrected and asked in your comments", "[channel]"),
    ("ytreplies", cmd_ytreplies, "Vidur's replies to your YouTube comments: the last day, the last replies; "
     "/ytreplies off gaming", "[on|off channel]"),
    ("igreplies", cmd_igreplies, "Vidur's replies to your Instagram comments (after the auto-DMs): the last day, the "
     "last replies; /igreplies off gaming", "[on|off account]"),
    ("important", cmd_important, "Your alerts bot (only what needs you: failures, decisions, replies that need your "
     "OK): is it working? /important test sends it a test message", "[test]"),
    ("hitrate", cmd_hitrate, "Did the ideas you took become videos, and did they hit", ""),
    ("score", cmd_score, "The scoreboard: the last 7 days per channel, Instagram, GitHub", "[channel]"),
    ("monetise", cmd_monetise, "YouTube's bars per channel (by 31 Jan, from 1 Feb, fan funding), the date at this "
     "pace", "[channel]"),
    ("studio", cmd_studio, "What Studio's Earn page shows, once a week: /studio gaming 12 lakh shorts",
     "[channel number]"),
    ("goals", cmd_goals, "This week's goals and how far along they are", ""),
    ("target", cmd_goal, "Set a goal: /target gaming: 5 shorts a week · /target drop N", "[goal]"),
    ("weekreview", cmd_review, "The business review of the week that ended (also every Sunday at 10 AM)", ""),
    ("clips", _scout_list("clips"), "Clip Scout: the last day's most-viewed clippable videos; /clips new for a new list",
     "[new]"),
    ("news", _scout_list("news"), "Tech news that matters to you; /news new for what came after the last list", "[new]"),
    ("jobs", _scout_list("jobs"), "New jobs for you: applied by e-mail where the ad allows, the rest ready to apply; "
     "/jobs new for a new look", "[new]"),
    ("applied", cmd_applied, "The jobs you applied to in the last 14 days and your reply rate; /applied reply 12 "
                             "when one replied", "[reply N]"),
    ("watches", cmd_watches, "Your daily watches: /watches on|off|time X, /watches add GTA 6 9am, /watches W1",
     "[W1|on|off|time|add|drop]"),
    ("repos", cmd_repos, "The repo watch: new GitHub repos that would improve your projects; /repos check <link> judges "
     "one now · /repos tasks · /repos new", "[check link|tasks|new]"),
    ("clip", cmd_clip, "Hand Clip Scout's video N to ClipKaro: /clip 3 (or /clip 3 7)", "[N]"),
    ("rule", cmd_rule, "Your rules for Vidur: /rule linkedin: never use the word 'journey' · /rule drop N", "[place: rule]"),
    ("learned", cmd_learned, "What Vidur has learned about you: your rules, ideas, clips, LinkedIn results", ""),
    ("autodm", cmd_autodm, "Instagram auto-DMs: how they are going; /autodm <reel link> starts one · /autodm oracle "
     "off", "[name|reel link] [on|off]"),
]


REQUIRED = {"vidur_draft": ["text"], "vidur_pack": ["idea_id"], "vidur_scout": ["action"], "vidur_learn": ["action"],
            "vidur_autodm_start": ["link"], "vidur_autodm_text": ["name"], "vidur_fill": ["answer"],
            "vidur_instagram_edit": ["change"], "vidur_wish": ["what"],
            "vidur_mail": ["to", "subject", "body"], "vidur_linkedin_numbers": ["path"],
            "vidur_make": ["kind", "account", "topic"], "vidur_settings": ["action"], "vidur_jobs": ["action"],
            "vidur_command": ["command"], "vidur_reel_music": ["song"]}


# --- buttons (code only; the AI is not involved) -------------------------------------------------------------

_TASKS: set = set()                     # taps being worked on, kept so they aren't dropped half-way


def _tap(user: str, chat: str, message_id, query_id: str, data: str, rows) -> None:
    """One button tap, off Hermes' event loop. Only the owner's taps count."""
    buttons.handle(_open, user in _owner_ids(), chat, message_id, query_id, data, rows)


async def on_tap(update, context=None) -> None:
    """Telegram calls this for a tap on one of Vidur's buttons ("vd:…"). The work runs in a thread, so Hermes keeps
    reading messages meanwhile (making a pack takes half a minute)."""
    q = getattr(update, "callback_query", None)
    if q is None:
        return
    msg = getattr(q, "message", None)
    board = getattr(getattr(msg, "reply_markup", None), "inline_keyboard", None) or ()
    rows = [[(b.text, getattr(b, "callback_data", None) or "") for b in row] for row in board]
    user = str(getattr(getattr(q, "from_user", None), "id", "") or "")
    task = asyncio.get_running_loop().create_task(asyncio.to_thread(
        _tap, user, str(getattr(msg, "chat_id", "") or ""), getattr(msg, "message_id", None), q.id, q.data or "", rows))
    _TASKS.add(task)
    task.add_done_callback(_TASKS.discard)


def telegram_buttons(application, adapter=None) -> None:
    """Hermes hands over its Telegram app: Vidur listens only to taps on his own buttons ("vd:…"), so Hermes' own
    buttons (approvals, clarify, pickers) keep working."""
    from telegram.ext import CallbackQueryHandler
    application.add_handler(CallbackQueryHandler(on_tap, pattern=r"^vd:"))


def register(ctx):
    global _CTX
    _CTX = ctx
    for name, fn, description, props in TOOLS:
        ctx.register_tool(name=name, toolset="vidur", handler=_tool(fn), schema={
            "name": name, "description": description,
            "parameters": {"type": "object", "properties": props, "required": REQUIRED.get(name, [])}})
    for name, fn, description, hint in COMMANDS:
        ctx.register_command(name, _command(fn), description=description, args_hint=hint)
    ctx.register_hook("pre_tool_call", guard)
    ctx.register_hook("pre_llm_call", before_reply)
    ctx.register_hook("post_llm_call", after_reply)
    if hasattr(ctx, "register_telegram_handler"):
        ctx.register_telegram_handler(telegram_buttons)
