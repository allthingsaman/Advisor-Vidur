#!/usr/bin/env bash
# Runs Vidur's collect twice a day on a laptop, so the views history builds up. No sudo:
# it is a timer of your own user (systemd --user), the same kind of thing as any background app.
#
#   scripts/laptop-timer.sh install    switch it on (09:00 and 21:00; a missed run is caught up at the next login)
#   scripts/laptop-timer.sh status     when it ran last, when it runs next, the last lines it printed
#   scripts/laptop-timer.sh now        run it once, right now
#   scripts/laptop-timer.sh remove     switch it off and delete the two small files
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
UNITS="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
PYTHON="$(command -v python3)"

case "${1:-}" in
  install)
    mkdir -p "$UNITS"
    cat > "$UNITS/vidur-collect.service" <<UNIT
[Unit]
Description=Vidur: read the channels and the news, then label new video titles

[Service]
Type=oneshot
WorkingDirectory=$REPO
# The leading "-" lets the labelling run even when one source was down during the collect.
ExecStart=-$PYTHON -m vidur collect
ExecStart=-$PYTHON -m vidur label
Nice=10
UNIT
    cat > "$UNITS/vidur-collect.timer" <<UNIT
[Unit]
Description=Vidur's collect, twice a day

[Timer]
OnCalendar=*-*-* 09:00:00
OnCalendar=*-*-* 21:00:00
Persistent=true
RandomizedDelaySec=300

[Install]
WantedBy=timers.target
UNIT
    systemctl --user daemon-reload
    systemctl --user enable --now vidur-collect.timer
    systemctl --user list-timers vidur-collect.timer --no-pager
    ;;
  status)
    systemctl --user list-timers vidur-collect.timer --no-pager || true
    journalctl --user -u vidur-collect.service -n 12 --no-pager || true
    ;;
  now)
    systemctl --user start vidur-collect.service
    journalctl --user -u vidur-collect.service -n 12 --no-pager || true
    ;;
  remove)
    systemctl --user disable --now vidur-collect.timer 2>/dev/null || true
    rm -f "$UNITS/vidur-collect.service" "$UNITS/vidur-collect.timer"
    systemctl --user daemon-reload
    echo "Removed."
    ;;
  *)
    sed -n '2,9p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
    exit 2
    ;;
esac
