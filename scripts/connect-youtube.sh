#!/usr/bin/env bash
# Sign in your YouTube channels again, with the permission to reply to comments (Vidur 1.8.0). The sign-in runs ON
# THE SERVER, so the passes are kept only there (~/.hermes/vidur/connections.json, locked), never on this laptop or
# on screen. Google's page opens here, in a fresh empty Chrome window for each channel (Google's channel chooser
# breaks in a browser with many accounts); an SSH tunnel carries Google's answer to the server.
#
#   scripts/connect-youtube.sh          sign in each channel that can't reply yet, one after another
#   scripts/connect-youtube.sh status   which channels are connected, and which can reply
#
# First, once: the reply permission on your Google app's Data Access page (docs/setup.md, section 1.11).
set -euo pipefail
HOST="${VIDUR_HOST:-vidur}"
PORT="${VIDUR_SIGNIN_PORT:-8765}"
RUN='cd ~/.hermes/plugins/vidur && VIDUR_CONNECTIONS=file /usr/bin/python3 -u -m vidur connect'
if [ "${1:-}" = "status" ]; then
  exec ssh "$HOST" "$RUN status"
fi
CHROME="$(command -v google-chrome || command -v google-chrome-stable || command -v chromium || \
          command -v chromium-browser || true)"
if [ -z "$CHROME" ]; then
  echo "No Chrome found: open each address it prints in a private window yourself."
fi
ssh -t -o ExitOnForwardFailure=yes -L "$PORT:127.0.0.1:$PORT" "$HOST" \
  "$RUN youtube --replies --port $PORT --no-browser --minutes 6" | while IFS= read -r line; do
  line="${line%$'\r'}"
  printf '%s\n' "$line"
  case "$line" in
    https://accounts.google.com/*)
      if [ -n "$CHROME" ]; then
        "$CHROME" --user-data-dir="$(mktemp -d "${TMPDIR:-/tmp}/vidur-signin-XXXXXX")" --no-first-run \
          --no-default-browser-check --new-window "$line" >/dev/null 2>&1 &
      fi ;;
  esac
done
