#!/usr/bin/env bash
# Hermes' Tool Search off, so every tool stays in front of the model (Vidur 1.16.2, 14 Dec 2026).
# Why: a Hermes update put plugin tools behind a search step (13 tools shown, 31 hidden, Vidur's among them). From
# 7 to 12 Dec 2026 Nemotron told him "I can't create or edit images myself, I don't have that tool" in his chat
# instead of searching for Vidur's tools (vidur_instagram_edit, vidur_learn …). Hermes' own docs name the risk: models
# "declaring a capability nonexistent instead of calling tool_search". His yes: 14 Dec 2026.
#
# Adds to ~/.hermes/config.yaml, at its end (every other line and comment stays):
#   tools:
#     tool_search:
#       enabled: "off"
# Running it again changes nothing. deploy.sh runs it every time, so an update of Hermes can't turn it back on unseen.
# The old file is kept once as config.yaml.before-1.16.2. Hermes reads it with the next message of a chat.
#
#   scripts/hermes-tools.sh --dry-run   show what would change, write nothing
#   scripts/hermes-tools.sh             make the change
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
import os, re, shutil, subprocess, sys, tempfile
import yaml
DRY = sys.argv[1] == "dry"
HERMES = os.path.expanduser("~/.hermes")
CFG = os.path.join(HERMES, "config.yaml")
BACKUP = CFG + ".before-1.16.2"
CLI = os.path.expanduser("~/.local/bin/hermes")
BLOCK = ['# Vidur 1.16.2 (14 Dec 2026): every tool stays in front of the model. With Tool Search on, the chat said',
         '# "I don\'t have that tool" instead of searching for Vidur\'s tools. Set by Vidur/scripts/hermes-tools.sh.',
         'tools:', '  tool_search:', '    enabled: "off"']


def get(key):
    got = subprocess.run([CLI, "config", "get", key], capture_output=True, text=True, timeout=60)
    return got.stdout.strip() if got.returncode == 0 else None


if get("tools.tool_search.enabled") == "off":
    print("No change: Hermes' Tool Search is already off (every tool in front of the model).")
    sys.exit(0)
original = open(CFG, encoding="utf-8").read()
before = yaml.safe_load(original)
if not isinstance(before, dict):
    print("Stopped: config.yaml did not read as settings; nothing was changed."); sys.exit(1)
if "tools" in before or re.search(r"(?m)^tools:", original):
    print("Stopped: config.yaml already has a tools: section; set tools.tool_search.enabled to \"off\" in it by hand "
          "(nothing was changed)."); sys.exit(1)
new_text = original.rstrip("\n") + "\n" + "\n".join(BLOCK) + "\n"
after = yaml.safe_load(new_text)
if {k: v for k, v in after.items() if k != "tools"} != before or after["tools"] != {"tool_search": {"enabled": "off"}}:
    print("Stopped: the changed file would not read as planned; nothing was changed."); sys.exit(1)
print("Changes to ~/.hermes/config.yaml:\n  tools.tool_search.enabled: auto -> off (new section at the end)")
if DRY:
    print("Dry run: nothing written."); sys.exit(0)
if not os.path.exists(BACKUP):
    shutil.copy2(CFG, BACKUP)
    print(f"Kept the old file as {BACKUP}")
mode = os.stat(CFG).st_mode & 0o777
fd, tmp = tempfile.mkstemp(dir=HERMES, prefix=".config.yaml.")
with os.fdopen(fd, "w", encoding="utf-8") as f:
    f.write(new_text)
os.chmod(tmp, mode)
os.replace(tmp, CFG)
if get("tools.tool_search.enabled") != "off":
    with open(CFG, "w", encoding="utf-8") as f:
        f.write(original)
    print("Stopped: Hermes did not read it as off; the old file is back."); sys.exit(1)
print("Done: Hermes' Tool Search is off. It applies with the next message of a chat.")
PY
