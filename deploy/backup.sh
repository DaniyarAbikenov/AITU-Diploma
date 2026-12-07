#!/bin/sh
# PostgreSQL dumps in /backups. `backup.sh loop` makes one per day, `backup.sh once <label>` makes one now.
# Old files are removed only after a new dump succeeded, so a broken database never erases good copies.
set -eu
umask 077

dump() {
  file="/backups/diploma-$(date -u +%F)${1:-}.dump"
  pg_dump --format=custom --file="$file.tmp" && mv "$file.tmp" "$file" || { rm -f "$file.tmp"; return 1; }
  find /backups -name 'diploma-*.dump' -mtime +"${BACKUP_KEEP_DAYS:-14}" -delete
  echo "backup written: $file"
}

case "${1:-loop}" in
  once) dump "-${2:-manual}" ;;
  loop)
    while true; do
      [ -f "/backups/diploma-$(date -u +%F).dump" ] || dump || echo "backup failed, retry in an hour" >&2
      sleep 3600
    done ;;
  *) echo "usage: backup.sh [loop | once <label>]" >&2; exit 2 ;;
esac
