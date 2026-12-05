#!/usr/bin/env bash
# The work log Vidur writes LinkedIn drafts from: your projects' git commit lines, read on this laptop and sent to
# the server (~/.hermes/vidur/worklog.md, locked). Only the one file goes; your code never leaves the laptop.
# The projects are the git folders inside linkedin.work_folder (private/vidur.yaml).
#
#   scripts/worklog.sh sync       read the last 7 days of git history now and send the work log
#   scripts/worklog.sh install    do that every day at 21:00 (a timer of your own user, no sudo; a missed run is
#                                 caught up at the next login)
#   scripts/worklog.sh status     when it ran last and when it runs next
#   scripts/worklog.sh remove     switch the daily run off
#
# A note by hand: python3 -m vidur worklog add "ClipKaro: round logos for every brand", then scripts/worklog.sh sync
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
HOST="${VIDUR_HOST:-vidur}"
UNITS="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
PYTHON="$(command -v python3)"
cd "$REPO"

case "${1:-}" in
  sync)
    "$PYTHON" -m vidur worklog scan
    ssh "$HOST" 'mkdir -p .hermes/vidur'
    rsync -a --chmod=F600 private/worklog.md "$HOST:.hermes/vidur/worklog.md"
    echo "Sent to $HOST."
    ;;
  install)
    mkdir -p "$UNITS"
    cat > "$UNITS/vidur-worklog.service" <<UNIT
[Unit]
Description=Vidur: read the projects' git history and send the work log to the server

[Service]
Type=oneshot
WorkingDirectory=$REPO
ExecStart=$REPO/scripts/worklog.sh sync
Nice=10
UNIT
    cat > "$UNITS/vidur-worklog.timer" <<UNIT
[Unit]
Description=Vidur's work log, once a day

[Timer]
OnCalendar=*-*-* 21:00:00
Persistent=true
RandomizedDelaySec=300

[Install]
WantedBy=timers.target
UNIT
    systemctl --user daemon-reload
    systemctl --user enable --now vidur-worklog.timer
    systemctl --user list-timers vidur-worklog.timer --no-pager
    ;;
  status)
    systemctl --user list-timers vidur-worklog.timer --no-pager || true
    journalctl --user -u vidur-worklog.service -n 8 --no-pager || true
    ;;
  remove)
    systemctl --user disable --now vidur-worklog.timer 2>/dev/null || true
    rm -f "$UNITS/vidur-worklog.service" "$UNITS/vidur-worklog.timer"
    systemctl --user daemon-reload
    echo "Removed."
    ;;
  *)
    echo "scripts/worklog.sh sync | install | status | remove"; exit 2 ;;
esac
