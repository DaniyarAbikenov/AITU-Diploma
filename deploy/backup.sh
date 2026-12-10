#!/bin/sh
# Encrypted PostgreSQL dumps in /backups. `backup.sh loop` makes one per day, `once <label>` makes one now,
# `encrypt-old` encrypts the plain dumps left from before. The server holds only the public key
# (BACKUP_AGE_RECIPIENT): it can write dumps but cannot read them back.
# Old files are removed only after a new dump succeeded, so a broken database never erases good copies.
set -euo pipefail
umask 077

: "${BACKUP_AGE_RECIPIENT:?set BACKUP_AGE_RECIPIENT to the public age key, see docs/deployment.md}"
dir=${BACKUP_PATH:-/backups}
# only root writes and reads the dumps; the backend (group 10001) sees their names and dates for the health page
chgrp 10001 "$dir" && chmod 750 "$dir"

dump() {
  file="$dir/diploma-$(date -u +%F)${1:-}.dump.age"
  # the plain dump goes through a pipe and never reaches the disk
  if pg_dump --format=custom | age --encrypt --recipient "$BACKUP_AGE_RECIPIENT" --output "$file.tmp"; then
    mv "$file.tmp" "$file"
  else
    rm -f "${file:?}.tmp"
    return 1
  fi
  find "${dir:?}" \( -name 'diploma-*.dump.age' -o -name 'diploma-*.dump' \) -mtime +"${BACKUP_KEEP_DAYS:-14}" -delete
  echo "backup written: $file"
}

encrypt_old() {
  for plain in "$dir"/diploma-*.dump; do
    [ -f "$plain" ] || continue
    age --encrypt --recipient "$BACKUP_AGE_RECIPIENT" --output "$plain.age.tmp" "$plain"
    touch -r "$plain" "$plain.age.tmp"  # the age of the copy still counts for the retention
    mv "$plain.age.tmp" "$plain.age"
    rm "${plain:?}"
    echo "encrypted: $plain.age"
  done
}

case "${1:-loop}" in
  once) dump "-${2:-manual}" ;;
  encrypt-old) encrypt_old ;;
  loop)
    while true; do
      [ -f "$dir/diploma-$(date -u +%F).dump.age" ] || dump || echo "backup failed, retry in an hour" >&2
      sleep 3600
    done ;;
  *) echo "usage: backup.sh [loop | once <label> | encrypt-old]" >&2; exit 2 ;;
esac
