#!/usr/bin/env bash
# Weekly copy of Vidur's server data to this laptop (Oracle can take back a free server that looks idle).
# It keeps the newest four copies in private/server-backups/, and refreshes the laptop's working copy of the
# database (private/vidur.db), so script packs made on the laptop use the server's newest numbers.
# Never copied: keys (.env) and the YouTube connections; the laptop has its own.
#
#   scripts/backup.sh now        copy now
#   scripts/backup.sh install    every Sunday at 10:00 (caught up at the next login if the laptop was off)
#   scripts/backup.sh status     when it ran last and when it runs next
#   scripts/backup.sh remove     stop the weekly copy
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
HOST="${VIDUR_HOST:-vidur}"
UNITS="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"

copy_now() {
  local day dest
  day="$(date +%F)"
  dest="$REPO/private/server-backups/$day"
  mkdir -p "$dest"
  ssh "$HOST" '/usr/bin/python3 -c "
import os, sqlite3
src = sqlite3.connect(os.path.expanduser(\"~/.hermes/vidur/vidur.db\"))
out = sqlite3.connect(\"/tmp/vidur-backup.db\")
src.backup(out); out.close(); src.close()"'
  scp -q "$HOST:/tmp/vidur-backup.db" "$dest/vidur.db"
  scp -q "$HOST:.hermes/vidur/vidur.yaml" "$HOST:.hermes/SOUL.md" "$HOST:.hermes/cron/jobs.json" "$HOST:.hermes/config.yaml" "$dest/"
  ssh "$HOST" 'rm -f /tmp/vidur-backup.db'
  chmod -R go-rwx "$REPO/private/server-backups"
  cp "$dest/vidur.db" "$REPO/private/vidur.db.new" && mv "$REPO/private/vidur.db.new" "$REPO/private/vidur.db"
  rm -f "$REPO/private/vidur.db-wal" "$REPO/private/vidur.db-shm"
  ls -1d "$REPO"/private/server-backups/*/ | sort | head -n -4 | xargs -r rm -rf
  echo "Copied to private/server-backups/$day ($(du -sh "$dest" | cut -f1)); the laptop's database is refreshed."
}

case "${1:-}" in
  now) copy_now ;;
  install)
    mkdir -p "$UNITS"
    cat > "$UNITS/vidur-backup.service" <<UNIT
[Unit]
Description=Vidur: copy the server's data to this laptop

[Service]
Type=oneshot
ExecStart=$REPO/scripts/backup.sh now
UNIT
    cat > "$UNITS/vidur-backup.timer" <<UNIT
[Unit]
Description=Vidur's weekly backup

[Timer]
OnCalendar=Sun *-*-* 10:00:00
Persistent=true

[Install]
WantedBy=timers.target
UNIT
    systemctl --user daemon-reload
    systemctl --user enable --now vidur-backup.timer
    systemctl --user list-timers vidur-backup.timer --no-pager
    ;;
  status)
    systemctl --user list-timers vidur-backup.timer --no-pager || true
    journalctl --user -u vidur-backup.service -n 5 --no-pager || true
    ;;
  remove)
    systemctl --user disable --now vidur-backup.timer 2>/dev/null || true
    rm -f "$UNITS/vidur-backup.service" "$UNITS/vidur-backup.timer"
    systemctl --user daemon-reload
    echo "Removed."
    ;;
  *) sed -n '2,11p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 2 ;;
esac
