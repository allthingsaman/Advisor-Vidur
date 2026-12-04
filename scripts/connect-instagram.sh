#!/usr/bin/env bash
# Sign in one Instagram account for one of your channels (reading, plus the comment and message permissions
# the auto-DM uses only when you switch it on with /autodm on). The sign-in runs ON THE SERVER, so the pass is
# kept only there (in ~/.hermes/vidur/connections.json, locked) and never on this computer or on screen.
#
#   scripts/connect-instagram.sh gaming        the Instagram account of Gaming Things
#   scripts/connect-instagram.sh status        which accounts are connected
#
# First, once: the Instagram app ID and secret in your key file, then
#   python3 scripts/send-keys.py INSTAGRAM_APP_ID INSTAGRAM_APP_SECRET
set -euo pipefail
HOST="${VIDUR_HOST:-vidur}"
CHANNEL="${1:-}"
if [ -z "$CHANNEL" ]; then
  echo "Which channel? scripts/connect-instagram.sh gaming (or: status)"; exit 2
fi
if ! [[ "$CHANNEL" =~ ^[A-Za-z0-9]+$ ]]; then
  echo "A channel's short name is letters only, like gaming"; exit 2
fi
if [ "$CHANNEL" = "status" ]; then
  exec ssh "$HOST" 'cd ~/.hermes/plugins/vidur && VIDUR_CONNECTIONS=file /usr/bin/python3 -m vidur connect status'
fi
exec ssh -t "$HOST" "cd ~/.hermes/plugins/vidur && VIDUR_CONNECTIONS=file /usr/bin/python3 -m vidur connect instagram '$CHANNEL'"
