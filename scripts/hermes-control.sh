#!/usr/bin/env bash
# Hermes' settings for Vidur 1.16.0: the server from his Telegram chat, each command only on his tap.
# His words (9 Dec 2026): "I want same kind of access with Telegram bot as well … I want Vidur server to control with
# that, the whole Vidur"; "full server control from Telegram, then each command run only when I tap".
#
# Changes ~/.hermes/config.yaml on the server, line by line (every comment stays; the file is never re-written by a
# YAML library):
#   - platform_toolsets.telegram gets the terminal and file tools;
#   - approvals: mode manual, timeout 300 (5 minutes), cron_mode deny, approvers = his Telegram id (read from
#     TELEGRAM_ALLOWED_USERS in ~/.hermes/.env, never printed), and a deny list: commands Hermes refuses even when he
#     taps, as a second wall behind Vidur's guard. Vidur's timed jobs run their scripts directly, so the deny list
#     never touches them.
# The old file is kept once as config.yaml.before-1.16.0. Running it again changes nothing. It prints only what changes,
# never the file. Hermes reads approvals at once; the new chat tools come with the next chat (or a restart of Hermes'
# chat link, done from the laptop).
#
#   scripts/hermes-control.sh --dry-run   show what would change, write nothing
#   scripts/hermes-control.sh             make the change (after a dry run he has seen)
set -euo pipefail

MODE=apply
for arg in "$@"; do
  case "$arg" in
    --dry-run) MODE=dry ;;
    *) echo "Unknown option: $arg (use --dry-run)"; exit 2 ;;
  esac
done
HOST="${VIDUR_HOST:-vidur}"

ssh "$HOST" /usr/bin/python3 - "$MODE" <<'PY'
import os
import re
import shutil
import subprocess
import sys
import tempfile

try:
    import yaml
except ImportError:
    print("Stopped: PyYAML is missing for /usr/bin/python3 on the server; nothing was changed.")
    sys.exit(1)

DRY = sys.argv[1] == "dry"
HERMES = os.path.expanduser("~/.hermes")
CFG = os.path.join(HERMES, "config.yaml")
BACKUP = CFG + ".before-1.16.0"
ENV = os.path.join(HERMES, ".env")
HERMES_CLI = os.path.expanduser("~/.local/bin/hermes")
HOME = os.path.expanduser("~")
NOTE = ("  # Vidur 1.16.0 (9 Dec 2026): his own chat may use the terminal and file tools, each call only on his tap; "
        "deny is a second wall behind Vidur's guard.")
TOOLS = ("terminal", "file")
SCALARS = (("mode", "manual"), ("timeout", 300), ("cron_mode", "deny"))
DENY = [
    # root power and the Oracle account (his rules)
    "sudo", "sudo *", "su", "su *", "doas *", "pkexec *", "sudoedit *", "run0 *",
    "oci", "oci *", "*/.oci", "*/.oci/*", "*oraclecloud.com*", "*169.254.169.254*",
    # keys, tokens and passwords
    "*/.hermes/.env*", "*.env*", "*/.ssh/*", "*id_rsa*", "*id_ed25519*", "*auth.json*", "*connections.json*",
    "*.pem*", "*/environ*", "*printenv*", "*show-environment*", "env", "env -0", "set", "export", "export -p",
    "declare -p*", "declare -x*", "typeset -p*", "*secret-tool*", "*$*_KEY*", "*$*TOKEN*", "*$*SECRET*",
    "*$*PASSWORD*", "*/.hermes/config.yaml*", "* config.yaml*", "*/.hermes/auth*", "*/.hermes/pairing*",
    # Hermes' code, Vidur's code and the job scripts: never changed from the chat
    "rm *hermes-agent*", "mv *hermes-agent*", "cp *hermes-agent*", "tee *hermes-agent*", "sed -i*hermes-agent*",
    "*>*hermes-agent*", "git -C *hermes-agent* pull*", "git -C *hermes-agent* checkout*", "git -C *hermes-agent* reset*",
    "git -C *hermes-agent* apply*", "git -C *hermes-agent* stash*", "git -C *hermes-agent* merge*",
    "git -C *hermes-agent* rebase*", "git -C *hermes-agent* am*", "git -C *hermes-agent* restore*",
    "rm *.hermes/plugins*", "mv *.hermes/plugins*", "*>*.hermes/plugins*", "rm *.hermes/scripts*",
    "mv *.hermes/scripts*", "*>*.hermes/scripts*",
    # Hermes' own commands that change it, start another AI, send messages or stop it
    "hermes update*", "hermes uninstall*", "hermes -z*", "hermes --oneshot*", "*hermes* --yolo*", "hermes chat*",
    "hermes config set*", "hermes config edit*", "hermes send*", "hermes plugins disable*", "hermes plugins uninstall*",
    "hermes pause*", "*localhost:9119*", "*127.0.0.1:9119*", "*gateway.sock*",
    "hermes gateway stop*", "hermes gateway restart*", "hermes gateway uninstall*", "hermes gateway run*",
    "systemctl --user stop hermes*", "systemctl --user restart hermes*", "systemctl --user kill hermes*",
    "systemctl --user disable hermes*", "systemctl --user mask hermes*", "systemctl --user exit*",
    "pkill *hermes*", "pkill *gateway*", "killall *hermes*", "reboot*", "shutdown*", "poweroff*", "halt",
    "systemctl reboot*", "systemctl poweroff*", "loginctl terminate-user*", "loginctl kill-user*",
    # the home folder and Hermes' folder deleted or moved
    "rm ~", "rm ~/", "rm * ~", "rm * ~/", "rm * ~/*", "rm * ~ *", "rm * ~/.hermes", "rm * ~/.hermes/",
    "rm * ~/.hermes *", "rm * ~/.hermes/*", "mv ~/.hermes *", "mv ~ *",
]
# Not "${HOME}": Hermes reads ${VAR} in its settings as that variable (it would come back as the home folder, which is
# listed already, and the read-back check stops; 10 Dec 2026)
for home in ("$HOME", HOME):
    DENY += [f"rm * {home}", f"rm * {home}/", f"rm * {home}/*", f"rm * {home} *", f"rm * {home}/.hermes",
             f"rm * {home}/.hermes/", f"rm * {home}/.hermes *", f"rm * {home}/.hermes/*", f"mv {home}/.hermes *"]
DENY = list(dict.fromkeys(DENY))


def stop(why):
    print(f"Stopped: {why} Nothing was changed.")
    sys.exit(1)


def owner_id() -> str:
    """His Telegram id: the last line TELEGRAM_ALLOWED_USERS=… in ~/.hermes/.env that is not a comment. Never printed."""
    value = None
    with open(ENV, encoding="utf-8") as f:
        for line in f:
            m = re.match(r"\s*(?:export\s+)?TELEGRAM_ALLOWED_USERS\s*=\s*(.*?)\s*$", line)
            if m:
                value = m.group(1).strip().strip("'\"")
    if not value or not re.fullmatch(r"\d+", value):
        stop("TELEGRAM_ALLOWED_USERS in ~/.hermes/.env is missing, or is not one plain number (his own id).")
    return value


def block_end(lines, start):
    """The line after the last line of the top-level block that starts at lines[start]."""
    end = start + 1
    last = start
    while end < len(lines) and not re.match(r"[^\s#]", lines[end]):
        if lines[end].strip() and not lines[end].startswith("#"):
            last = end
        end += 1
    return last + 1


def top(lines, key):
    found = [i for i, line in enumerate(lines) if re.match(rf"{key}:\s*(#.*)?$", line)]
    if len(found) > 1:
        stop(f"config.yaml has '{key}:' more than once.")
    return found[0] if found else None


said = []                               # what changed, in plain words
with open(CFG, encoding="utf-8") as f:
    original = f.read()
before = yaml.safe_load(original)
if not isinstance(before, dict):
    stop("config.yaml did not read as settings.")
lines = original.split("\n")
uid = owner_id()

# 1. platform_toolsets.telegram: [ … ] gets terminal and file
pt = top(lines, "platform_toolsets")
if pt is None:
    stop("config.yaml has no platform_toolsets section.")
tg = [i for i in range(pt + 1, block_end(lines, pt)) if re.match(r"\s+telegram:", lines[i])]
if len(tg) != 1:
    stop("platform_toolsets has no single telegram line.")
m = re.match(r"(\s+)telegram:\s*\[([^\[\]#]*)\](\s*#.*)?\s*$", lines[tg[0]])
if not m:
    stop("platform_toolsets.telegram is not a one-line [ … ] list as expected.")
indent, items, comment = m.group(1), [x.strip() for x in m.group(2).split(",") if x.strip()], m.group(3)
if any(not re.fullmatch(r"[A-Za-z0-9_-]+", x) for x in items):
    stop("platform_toolsets.telegram has names in a form this script doesn't know.")
missing = [t for t in TOOLS if t not in items]
if missing:
    new_items = sorted(items + missing) if items == sorted(items) else items + missing
    old_line = lines[tg[0]]
    lines[tg[0]] = f"{indent}telegram: [{', '.join(new_items)}]" + (comment or "")
    said.append(f"platform_toolsets.telegram: adds {' and '.join(missing)}\n    - {old_line.strip()}\n"
                f"    + {lines[tg[0]].strip()}")

# 2. the approvals block
ap = top(lines, "approvals")
if ap is None:
    lines.insert(len(lines) - 1 if lines and lines[-1] == "" else len(lines), "approvals:")
    ap = top(lines, "approvals")
    said.append("approvals: a new section")
end = block_end(lines, ap)
keys = {}
for i in range(ap + 1, end):
    k = re.match(r"(\s+)([A-Za-z_]+):(.*)$", lines[i])
    if k and k.group(1) == "  ":
        keys[k.group(2)] = i
    elif k and not lines[i].startswith("   ") and k.group(1) != "  ":
        stop("the approvals section is not indented by two spaces as expected.")
adds = []
for key, want in SCALARS:
    if key in keys:
        i = keys[key]
        k = re.match(r"(\s+[A-Za-z_]+:)\s*([^#]*?)(\s*#.*)?\s*$", lines[i])
        if k.group(2) != str(want):
            lines[i] = f"{k.group(1)} {want}" + (k.group(3) or "")
            said.append(f"approvals.{key}: {k.group(2) or '(empty)'} -> {want}")
    else:
        adds.append(f"  {key}: {want}")
        said.append(f"approvals.{key}: {want} (new)")
if "approvers" in keys:
    i = keys["approvers"]
    sub_end = i + 1
    while sub_end < end and (lines[sub_end].startswith("    ") or lines[sub_end].lstrip().startswith("- ")):
        sub_end += 1
    current = (before.get("approvals") or {}).get("approvers")
    if [str(x) for x in (current or [])] != [uid]:
        lines[i:sub_end] = [f'  approvers: ["{uid}"]']
        end -= sub_end - i - 1
        said.append("approvals.approvers: changed to his Telegram id only (from ~/.hermes/.env, not shown)")
else:
    adds.append(f'  approvers: ["{uid}"]')
    said.append("approvals.approvers: his Telegram id only (from ~/.hermes/.env, not shown) (new)")
have = [str(x) for x in ((before.get("approvals") or {}).get("deny") or [])]
new_rules = [d for d in DENY if d not in have]
if "deny" in keys:
    i = keys["deny"]
    if re.match(r"\s+deny:\s*\[", lines[i]):
        stop("approvals.deny is a one-line [ … ] list; make it one rule per line first.")
    sub_end = i + 1
    while sub_end < len(lines) and (lines[sub_end].startswith("    ") or lines[sub_end].startswith("  - ")):
        sub_end += 1
    item_indent = next((re.match(r"(\s*)- ", lines[j]).group(1) for j in range(i + 1, sub_end)
                        if re.match(r"\s*- ", lines[j])), "    ")
    if new_rules:
        lines[sub_end:sub_end] = [f"{item_indent}- '{d}'" for d in new_rules]
        end = block_end(lines, ap)
        said.append(f"approvals.deny: {len(new_rules)} rules added to the {len(have)} there")
else:
    adds.append("  deny:")
    adds += [f"    - '{d}'" for d in new_rules]
    said.append(f"approvals.deny: {len(new_rules)} rules (new)")
if adds:
    if NOTE not in lines:
        adds.insert(0, NOTE)
    end = block_end(lines, ap)
    lines[end:end] = adds
if new_rules:
    rows = [", ".join(f"'{d}'" for d in new_rules[k:k + 4]) for k in range(0, len(new_rules), 4)]
    said.append("the deny rules added:\n" + "\n".join("      " + r for r in rows))

new_text = "\n".join(lines)
after = yaml.safe_load(new_text)


doc_keys = set(before)


def rest(doc):
    """The settings with the changed keys taken out: everything else must stay exactly the same."""
    import copy
    d = copy.deepcopy(doc)
    (d.get("platform_toolsets") or {}).pop("telegram", None)
    for key in ("mode", "timeout", "cron_mode", "approvers", "deny"):
        (d.get("approvals") or {}).pop(key, None)
    if d.get("approvals") == {} and "approvals" not in doc_keys:
        d.pop("approvals")
    return d


a = after.get("approvals") or {}
checks = [
    rest(before) == rest(after),
    set(items) <= set(after["platform_toolsets"]["telegram"]) and all(t in after["platform_toolsets"]["telegram"]
                                                                       for t in TOOLS),
    a.get("mode") == "manual", a.get("timeout") == 300, a.get("cron_mode") == "deny",
    [str(x) for x in a.get("approvers") or []] == [uid],
    all(d in [str(x) for x in a.get("deny") or []] for d in DENY) and all(h in a.get("deny") for h in have),
]
if not all(checks):
    stop(f"the changed file would not read as planned (check {checks.index(False) + 1} failed).")

if not said:
    print("No change: Hermes' settings already let his own chat use the terminal and file tools, each call only on "
          "his tap.")
    sys.exit(0)
print("Changes to ~/.hermes/config.yaml:")
for line in said:
    print("  " + line)
if DRY:
    print("Dry run: nothing written.")
    sys.exit(0)

if not os.path.exists(BACKUP):
    shutil.copy2(CFG, BACKUP)
    print(f"Kept the old file as {BACKUP}")
mode = os.stat(CFG).st_mode & 0o777
fd, tmp = tempfile.mkstemp(dir=HERMES, prefix=".config.yaml.")
with os.fdopen(fd, "w", encoding="utf-8") as f:
    f.write(new_text)
os.chmod(tmp, mode)
os.replace(tmp, CFG)


def hermes_get(key):
    got = subprocess.run([HERMES_CLI, "config", "get", key], capture_output=True, text=True, timeout=60)
    if got.returncode != 0:
        raise RuntimeError(f"hermes config get {key} failed")
    return yaml.safe_load(got.stdout)


try:                                    # read back through Hermes' own loader (the id is compared, never printed)
    ok = (hermes_get("approvals.mode") == "manual" and hermes_get("approvals.timeout") == 300
          and hermes_get("approvals.cron_mode") == "deny"
          and all(t in hermes_get("platform_toolsets.telegram") for t in TOOLS)
          and [str(x) for x in hermes_get("approvals.approvers")] == [uid]
          and all(d in hermes_get("approvals.deny") for d in DENY))
except Exception as e:
    ok, why = False, str(e)
else:
    why = "a value read back differs"
if not ok:
    with open(CFG, "w", encoding="utf-8") as f:
        f.write(original)
    print(f"Stopped: Hermes did not read the new settings as planned ({why}); the old file is back.")
    sys.exit(1)
print("Done: Hermes reads the new settings. Approvals apply at once; the terminal and file tools come with his next "
      "chat (/new), or after Hermes' chat link restarts.")
PY
