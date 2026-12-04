#!/usr/bin/env bash
# Send Vidur's code to the server. Tests first; then the plugin (with Vidur's code inside it), the
# timed-job scripts, the cards (voice and profile), the work log and the persona. The rest of Vidur's data on the server (~/.hermes/vidur/)
# is never touched.
#
#   scripts/deploy.sh            send, then check the code loads on the server
#   scripts/deploy.sh --restart  also restart Hermes' chat link (it waits for a reply in progress)
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
HOST="${VIDUR_HOST:-vidur}"
cd "$REPO"

echo "1. Tests"
python3 -m unittest -q 2>&1 | tail -1

echo "2. Sending to $HOST"
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
mkdir -p "$STAGE/vidur"
cp plugin/plugin.yaml plugin/__init__.py "$STAGE/vidur/"
rsync -a --exclude __pycache__ vidur/ "$STAGE/vidur/vidur/"
rsync -a --delete "$STAGE/vidur/" "$HOST:.hermes/plugins/vidur/"
rsync -a --exclude __pycache__ scripts/server/ "$HOST:.hermes/scripts/"
# The cards: the on-camera voice card goes into every script pack made on the server ("G12 liya"); the LinkedIn voice
# card and the profile card into every LinkedIn draft. The laptop's copies are the ones Claude Code keeps up to date,
# so they are sent each time, locked. The work log goes too when there is one (scripts/worklog.sh sends it daily).
# Nothing else of the data folder is touched.
ssh "$HOST" 'mkdir -p .hermes/vidur/cards && chmod 700 .hermes/vidur/cards .hermes/vidur/out 2>/dev/null; true'
for card in voice-on-camera.md linkedin-voice.md profile.md; do
  if [ -f "private/cards/$card" ]; then
    rsync -a --chmod=F600 "private/cards/$card" "$HOST:.hermes/vidur/cards/$card"
  fi
done
if [ -f private/worklog.md ]; then
  rsync -a --chmod=F600 private/worklog.md "$HOST:.hermes/vidur/worklog.md"
fi

# The persona (SOUL.md) is the block in docs/persona.md section 9. When it differs from the server's, the old one is
# kept as SOUL.md.before-<date-time>, the new one goes in, and every running chat is told to rebuild its prompt on its
# next message: Hermes keeps the persona a chat started with, so without this he would have to send /new.
SOUL="$STAGE/SOUL.md"
awk '/^## 9\. The persona file/{f=1;next} f&&/^```markdown/{g=1;next} g&&/^```$/{exit} g' docs/persona.md > "$SOUL"
if [ -s "$SOUL" ] && ! ssh "$HOST" 'cat .hermes/SOUL.md' | cmp -s - "$SOUL"; then
  ssh "$HOST" 'cp -p .hermes/SOUL.md ".hermes/SOUL.md.before-$(date +%Y%m%d-%H%M)"'
  rsync -a --chmod=F600 "$SOUL" "$HOST:.hermes/SOUL.md"
  ssh "$HOST" 'export PATH=$HOME/.local/bin:$PATH; hermes sessions refresh-prompts' | head -1
  echo "   persona updated: every chat picks it up with its next message"
fi

echo "3. Check on the server"
ssh "$HOST" '/usr/bin/python3 -c "
import os, sys
sys.path.insert(0, os.path.expanduser(\"~/.hermes/plugins/vidur\"))
import vidur, vidur.report, vidur.publish.drafts, vidur.publish.writer, vidur.publish.linkedin, vidur.scout.watches
from vidur import paths, settings
home = paths.home()
s = settings.load(home / paths.SETTINGS_FILE) if (home / paths.SETTINGS_FILE).exists() else None
print(\"   Vidur\", vidur.__version__, \"loads; data folder\", home, \"settings\", \"fine\" if s else \"missing\")
"'

# Hermes skips a plugin command that has the name of one of its own (it did so with /goal, /review and /image), so
# every Vidur command is checked against Hermes' list on the server.
ssh "$HOST" '/usr/bin/python3 - <<"EOF"
import pathlib, re
text = (pathlib.Path.home() / ".hermes/hermes-agent/hermes_cli/commands.py").read_text()
own = set()
for chunk in text.split("CommandDef(")[1:]:
    first = re.match(r"\s*.([\w-]+).", chunk)
    if first:
        own.add(first.group(1))
    a = re.search(r"aliases=\(([^)]*)\)", chunk.split("CommandDef(")[0])
    own.update(re.findall(r"[\w-]+", a.group(1)) if a else [])
plugin = (pathlib.Path.home() / ".hermes/plugins/vidur/__init__.py").read_text()
ours = re.findall(r"^\s*\(.([\w-]+)., (?:cmd_|_scout_list\()", plugin, re.M)
clash = sorted(set(ours) & own)
print("   Vidur commands:", len(ours), "; clash with Hermes:", ", ".join(clash) if clash else "none (" + str(len(own)) + " Hermes names)")
EOF'

if [ "${1:-}" = "--restart" ]; then
  echo "4. Restarting the chat link"
  ssh "$HOST" 'export PATH=$HOME/.local/bin:$PATH; hermes gateway restart' | tail -2
fi
echo "Done."
