#!/usr/bin/env bash
# Send Vidur's code to the server. Tests first; then the plugin (with Vidur's code inside it) and the
# timed-job scripts. Vidur's data on the server (~/.hermes/vidur/) is never touched.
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
