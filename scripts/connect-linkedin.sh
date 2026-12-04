#!/usr/bin/env bash
# Sign in to LinkedIn so /post can post on your profile. The sign-in runs ON THE SERVER, so the pass is kept only
# there (in ~/.hermes/vidur/connections.json, locked) and never on this computer or on screen. It lasts 60 days;
# the morning brief reminds you 10 days before, and then you run this again.
#
#   scripts/connect-linkedin.sh            sign in (open the address it prints, press Allow, paste the address back)
#   scripts/connect-linkedin.sh status     is it connected, and how many days the pass has left
#
# First, once (docs/setup.md 1.6): the redirect URL https://localhost/vidur/ in your LinkedIn app's Auth tab, the
# Client ID and Secret in your key file, then
#   python3 scripts/send-keys.py LINKEDIN_CLIENT_ID LINKEDIN_CLIENT_SECRET
set -euo pipefail
HOST="${VIDUR_HOST:-vidur}"
case "${1:-}" in
  status) exec ssh "$HOST" 'cd ~/.hermes/plugins/vidur && VIDUR_CONNECTIONS=file /usr/bin/python3 -m vidur connect status' ;;
  "")     exec ssh -t "$HOST" 'cd ~/.hermes/plugins/vidur && VIDUR_CONNECTIONS=file /usr/bin/python3 -m vidur connect linkedin' ;;
  *)      echo "scripts/connect-linkedin.sh (sign in) or scripts/connect-linkedin.sh status"; exit 2 ;;
esac
