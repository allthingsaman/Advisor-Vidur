#!/usr/bin/env bash
# Sign in one Instagram account for one of your channels, through Meta's "Instagram API with Unified Login"
# (reading, plus the comment and message permissions an auto-DM uses only when you switch it on with
# /autodm NAME on). The sign-in runs ON THE SERVER, so the pass is kept only there (in
# ~/.hermes/vidur/connections.json, locked) and never on this computer or on screen.
#
#   scripts/connect-instagram.sh gaming        the Instagram account of your channel named "gaming" in vidur.yaml
#   scripts/connect-instagram.sh status        which accounts are connected
#
# First, once: the Meta app's own ID and secret (App settings → Basic) in your key file as INSTAGRAM_APP_ID and
# INSTAGRAM_APP_SECRET, then
#   python3 scripts/send-keys.py INSTAGRAM_APP_ID INSTAGRAM_APP_SECRET
# and the Login URL from the dashboard (API setup with Unified login, step 1) in vidur.yaml as instagram.login_url.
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
