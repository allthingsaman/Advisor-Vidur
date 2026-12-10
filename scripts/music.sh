#!/usr/bin/env bash
# Songs from YouTube for Vidur's Reels (music on every Reel, 9 Dec 2026). His words: "give you a YouTube link, then from
# a library you download the YouTube audio, then put that part which I want in that reel." YouTube answers the server
# "Sign in to confirm you're not a bot" (and Vidur doesn't get around that), so this laptop downloads only the part of
# the song he named, with ClipKaro's yt-dlp, and copies it to the server; Vidur mixes it into the Reel there and sends
# the new card to his chat. Only that part of the song leaves the laptop.
#
#   scripts/music.sh now        fetch the songs waiting now
#   scripts/music.sh install    do that every 2 minutes while the laptop is on (a timer of your own user, no sudo)
#   scripts/music.sh status     when it ran last and when it runs next, the last lines it printed
#   scripts/music.sh remove     switch the 2-minute run off
#
# yt-dlp: $VIDUR_YTDLP, else ClipKaro's ~/Desktop/Vishwakarma/ClipKaro/.venv/bin/yt-dlp. The server: $VIDUR_HOST (vidur).
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
HOST="${VIDUR_HOST:-vidur}"
UNITS="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
YTDLP="${VIDUR_YTDLP:-$HOME/Desktop/Vishwakarma/ClipKaro/.venv/bin/yt-dlp}"
SERVER='cd ~/.hermes/plugins/vidur && /usr/bin/python3 -m vidur music'
SSH=(ssh -n -o ConnectTimeout=15 -o BatchMode=yes "$HOST")
SCP=(scp -q -o ConnectTimeout=15 -o BatchMode=yes)

# The server's list (JSON) as lines: id, what yt-dlp fetches (a link or "ytsearch1:<name>"), the part ("45-60").
read -r -d '' PARSE <<'PY' || true
import json, sys
try:
    asks = json.loads(sys.argv[1] or "[]")
except ValueError:
    sys.exit("The server's answer was not the list of songs.")
for a in asks:
    print("%d\t%s\t%s" % (int(a["id"]), " ".join(str(a["query"]).split()), a.get("section") or "0-60"))
PY

fetch() {
  local todo list id query section work file reason
  if ! todo="$("${SSH[@]}" "$SERVER todo" | tail -n 1)"; then
    echo "The server can't be reached; trying again in 2 minutes."
    return 0
  fi
  list="$(python3 -c "$PARSE" "$todo")" || return 0
  [ -n "$list" ] || return 0
  while IFS=$'\t' read -r id query section; do
    [ -n "$id" ] || continue
    if [ ! -x "$YTDLP" ]; then
      "${SSH[@]}" "$SERVER failed $id 'the laptop has no yt-dlp (set VIDUR_YTDLP)'" || true
      continue
    fi
    work="$(mktemp -d)"
    echo "Song request $id: $query ($section seconds)"
    if "$YTDLP" --no-playlist --quiet --no-warnings --no-progress -f bestaudio --download-sections "*$section" \
         -x --audio-format m4a -o "$work/$id.%(ext)s" -- "$query" >"$work/log" 2>&1 </dev/null \
         && file="$(ls "$work"/*.m4a 2>/dev/null | head -n 1)" && [ -s "$file" ]; then
      if "${SSH[@]}" 'mkdir -p .hermes/vidur/music/in && chmod 700 .hermes/vidur/music .hermes/vidur/music/in' \
         && "${SCP[@]}" "$file" "$HOST:.hermes/vidur/music/in/$id.m4a" \
         && "${SSH[@]}" "$SERVER done $id"; then
        :
      else
        echo "Song request $id: it could not be sent to the server; trying again in 2 minutes."
      fi
    else
      reason="$(tail -c 300 "$work/log" | tr '\n' ' ' | tr -cd '[:alnum:] .,:;()_/-' | tr -s ' ')"
      "${SSH[@]}" "$SERVER failed $id '${reason:-yt-dlp could not download it}'" || true
    fi
    rm -rf "$work"
  done <<<"$list"
}

case "${1:-}" in
  now)
    fetch
    ;;
  install)
    mkdir -p "$UNITS"
    cat > "$UNITS/vidur-music.service" <<UNIT
[Unit]
Description=Vidur: download the songs he asked for from YouTube and send them to the server

[Service]
Type=oneshot
WorkingDirectory=$REPO
Environment=VIDUR_HOST=$HOST
Environment=VIDUR_YTDLP=$YTDLP
ExecStart=$REPO/scripts/music.sh now
Nice=10
UNIT
    cat > "$UNITS/vidur-music.timer" <<UNIT
[Unit]
Description=Vidur: songs from YouTube, every 2 minutes

[Timer]
OnBootSec=1min
OnUnitActiveSec=2min
AccuracySec=15s

[Install]
WantedBy=timers.target
UNIT
    systemctl --user daemon-reload
    systemctl --user enable --now vidur-music.timer
    systemctl --user list-timers vidur-music.timer --no-pager
    ;;
  status)
    systemctl --user list-timers vidur-music.timer --no-pager || true
    journalctl --user -u vidur-music.service -n 12 --no-pager || true
    ;;
  remove)
    systemctl --user disable --now vidur-music.timer 2>/dev/null || true
    rm -f "$UNITS/vidur-music.service" "$UNITS/vidur-music.timer"
    systemctl --user daemon-reload
    echo "Removed."
    ;;
  *)
    sed -n '2,13p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
    exit 2
    ;;
esac
