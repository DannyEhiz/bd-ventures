#!/bin/sh
# Daily backup of the database and uploaded photos; keeps 30 days.
# Install:  sudo crontab -u bdventures -e   and add:
#   30 2 * * *  /srv/bd-ventures/deploy/backup.sh >> /srv/bd-ventures/data/backup.log 2>&1
# Copy /var/backups/bd-ventures off the server too (another machine, S3, Backblaze, Google Drive).
set -eu
APP=/srv/bd-ventures
DEST=/var/backups/bd-ventures
mkdir -p "$DEST"
cd "$APP"
"$APP/.venv/bin/python" manage.py backup "$DEST"
find "$DEST" -mindepth 1 -maxdepth 1 -type d -mtime +30 -exec rm -rf {} +
