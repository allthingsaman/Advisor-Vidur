#!/usr/bin/env bash
# ClipKaro's transcripts of your own videos, sent to the server, so Vidur's comment replies know what each video says
# (Vidur 1.8.0). Only one small file per video goes (the transcript and each clip's title and place); videos and
# ClipKaro's other files never leave the laptop. Only videos of your own channels are sent.
#
#   scripts/transcripts.sh sync       pack the new ones now and send them
#   scripts/transcripts.sh install    do that every hour while the laptop is on (a timer of your own user, no sudo)
#   scripts/transcripts.sh status     when it ran last and when it runs next
#   scripts/transcripts.sh remove     switch the hourly run off
#
# ClipKaro's output folder: ~/Desktop/Vishwakarma/ClipKaro/output, or set CLIPKARO_OUTPUT.
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
HOST="${VIDUR_HOST:-vidur}"
UNITS="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
PYTHON="$(command -v python3)"
SOURCE="${CLIPKARO_OUTPUT:-$HOME/Desktop/Vishwakarma/ClipKaro/output}"
cd "$REPO"

case "${1:-}" in
  sync)
    "$PYTHON" -m vidur transcripts --from "$SOURCE"
    ssh "$HOST" 'mkdir -p .hermes/vidur/transcripts && chmod 700 .hermes/vidur/transcripts'
    rsync -a --chmod=F600 private/transcripts/ "$HOST:.hermes/vidur/transcripts/"
    echo "Sent to $HOST. Vidur takes them in on his next run (within 10 minutes)."
    ;;
  install)
    mkdir -p "$UNITS"
    cat > "$UNITS/vidur-transcripts.service" <<UNIT
[Unit]
Description=Vidur: send ClipKaro's transcripts of your videos to the server

[Service]
Type=oneshot
WorkingDirectory=$REPO
ExecStart=$REPO/scripts/transcripts.sh sync
Nice=10
UNIT
    cat > "$UNITS/vidur-transcripts.timer" <<UNIT
[Unit]
Description=Vidur: ClipKaro's transcripts, every hour

[Timer]
OnCalendar=hourly
Persistent=true
RandomizedDelaySec=300

[Install]
WantedBy=timers.target
UNIT
    systemctl --user daemon-reload
    systemctl --user enable --now vidur-transcripts.timer
    systemctl --user list-timers vidur-transcripts.timer --no-pager
    ;;
  status)
    systemctl --user list-timers vidur-transcripts.timer --no-pager || true
    journalctl --user -u vidur-transcripts.service -n 8 --no-pager || true
    ;;
  remove)
    systemctl --user disable --now vidur-transcripts.timer 2>/dev/null || true
    rm -f "$UNITS/vidur-transcripts.service" "$UNITS/vidur-transcripts.timer"
    systemctl --user daemon-reload
    echo "Removed."
    ;;
  *)
    echo "scripts/transcripts.sh sync | install | status | remove"; exit 2 ;;
esac
