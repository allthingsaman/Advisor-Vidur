#!/usr/bin/env bash
# Send Vidur's code to the server. Tests first; then the plugin (with Vidur's code inside it), the
# timed-job scripts, the on-camera voice card and the persona. The rest of Vidur's data on the server (~/.hermes/vidur/)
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
# The on-camera voice card goes into every script pack made on the server ("G12 liya"). The laptop's copy is the
# one Claude Code keeps up to date, so it is sent each time. Nothing else of the data folder is touched.
if [ -f private/cards/voice-on-camera.md ]; then
  ssh "$HOST" 'mkdir -p .hermes/vidur/cards && chmod 700 .hermes/vidur/cards .hermes/vidur/out 2>/dev/null; true'
  rsync -a --chmod=F600 private/cards/voice-on-camera.md "$HOST:.hermes/vidur/cards/voice-on-camera.md"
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
import vidur, vidur.report, vidur.publish.drafts
from vidur import paths, settings
home = paths.home()
s = settings.load(home / paths.SETTINGS_FILE) if (home / paths.SETTINGS_FILE).exists() else None
print(\"   Vidur\", vidur.__version__, \"loads; data folder\", home, \"settings\", \"fine\" if s else \"missing\")
"'

if [ "${1:-}" = "--restart" ]; then
  echo "4. Restarting the chat link"
  ssh "$HOST" 'export PATH=$HOME/.local/bin:$PATH; hermes gateway restart' | tail -2
fi
echo "Done."
