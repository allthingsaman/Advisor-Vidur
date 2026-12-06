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
RUN='cd ~/.hermes/plugins/vidur && VIDUR_CONNECTIONS=file /usr/bin/python3 -u -m vidur connect'
if [ "${1:-}" = "status" ]; then
  exec ssh "$HOST" "$RUN status"
fi
CHROME="$(command -v google-chrome || command -v google-chrome-stable || command -v chromium || \
          command -v chromium-browser || true)"
if [ -z "$CHROME" ]; then
  echo "No Chrome found: open each address it prints in a private window yourself."
fi
# Google sends the browser back to 127.0.0.1:<port> on this laptop; the tunnel carries it to the server. The port must
# be free on both (6 Dec 2026: PostKaro's own server held 8765 here, so Google's answer went to PostKaro).
busy() { ss -ltn 2>/dev/null | grep -q "[:.]$1 " || ssh "$HOST" "ss -ltn | grep -q ':$1 '"; }
PORT="${VIDUR_SIGNIN_PORT:-}"
if [ -z "$PORT" ]; then
  for p in 8766 8767 8768 8769 8770 8771 8772 8773 8774 8775; do
    if ! busy "$p"; then PORT="$p"; break; fi
  done
fi
if [ -z "$PORT" ] || busy "$PORT"; then
  echo "No free port for the sign-in (tried 8766 to 8775). Close what uses one, or set VIDUR_SIGNIN_PORT."
  exit 1
fi
echo "Sign-in port: $PORT (free on this laptop and on the server)."
ssh -t -o ExitOnForwardFailure=yes -L "127.0.0.1:$PORT:127.0.0.1:$PORT" "$HOST" \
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
