#!/usr/bin/env bash
# Fetch a script pack that Vidur made on the server ("G12 liya" or /pack G12 on Telegram) to this laptop,
# so Claude Code can write the script from it. Prints the pack's path on the laptop.
#
#   scripts/get-pack.sh G12
#
# If the server can't be reached, or has no pack for that idea, it says so and how to make the pack here instead
# (python -m vidur pack G12, from the laptop's copy of the data, which the weekly backup refreshes).
set -uo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
HOST="${VIDUR_HOST:-vidur}"
ID="$(printf '%s' "${1:-}" | tr '[:lower:]' '[:upper:]' | tr -cd 'A-Z0-9')"
if [ -z "$ID" ]; then
  echo "Which idea? scripts/get-pack.sh G12"; exit 2
fi
DEST="$REPO/private/out/packs"
mkdir -p "$DEST"
NAME="$(ssh -o ConnectTimeout=10 -o BatchMode=yes "$HOST" "ls -t .hermes/vidur/out/packs/ 2>/dev/null | grep -i '^${ID}-' | head -1" 2>/dev/null)"
if [ $? -ne 0 ]; then
  echo "The server ($HOST) can't be reached. Make the pack here instead: python -m vidur pack $ID"
  echo "(It uses the laptop's copy of the data, refreshed by the weekly backup: scripts/backup.sh now for the newest.)"
  exit 1
fi
if [ -z "$NAME" ]; then
  echo "The server has no pack for $ID yet. Send /pack $ID on Telegram, or make it here: python -m vidur pack $ID"
  exit 1
fi
scp -q -o ConnectTimeout=10 "$HOST:.hermes/vidur/out/packs/$NAME" "$DEST/$NAME" || { echo "Copying the pack failed."; exit 1; }
chmod go-rwx "$DEST/$NAME"
echo "$DEST/$NAME"
