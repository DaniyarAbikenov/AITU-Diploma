#!/bin/sh
# Encrypted PostgreSQL dumps in /backups. `backup.sh loop` makes one per day, `once <label>` makes one now,
# `encrypt-old` encrypts the plain dumps left from before. The server holds only the public key
# (BACKUP_AGE_RECIPIENT): it can write dumps but cannot read them back.
# Without BACKUP_AGE_RECIPIENT the dumps are written unencrypted (*.dump), as before.
# Old files are removed only after a new dump succeeded, so a broken database never erases good copies.
set -euo pipefail
umask 077

recipient=${BACKUP_AGE_RECIPIENT:-}
ext=.dump
[ -z "$recipient" ] || ext=.dump.age
dir=${BACKUP_PATH:-/backups}
# only root writes and reads the dumps; the backend (group 10001) sees their names and dates for the health page
chgrp 10001 "$dir" && chmod 750 "$dir"

# The files of failed uploads and of statements waiting in the bot are never copied into a backup: their table rows
# stay in the dump, the contents do not. After a restore the saved failures and the bot's queue are empty.
exclude="--exclude-table-data=problem_captures --exclude-table-data=telegram_pending"

write_dump() {
  if [ -z "$recipient" ]; then
    echo "BACKUP_AGE_RECIPIENT is not set: the dump is not encrypted" >&2
    pg_dump --format=custom $exclude --file="$1"
  else
    # the plain dump goes through a pipe and never reaches the disk
    pg_dump --format=custom $exclude | age --encrypt --recipient "$recipient" --output "$1"
  fi
}

dump() {
  file="$dir/diploma-$(date -u +%F)${1:-}$ext"
  if write_dump "$file.tmp"; then
    mv "$file.tmp" "$file"
  else
    rm -f "${file:?}.tmp"
    return 1
  fi
  find "${dir:?}" \( -name 'diploma-*.dump.age' -o -name 'diploma-*.dump' \) -mtime +"${BACKUP_KEEP_DAYS:-14}" -delete
  echo "backup written: $file"
}

encrypt_old() {
  [ -n "$recipient" ] || { echo "set BACKUP_AGE_RECIPIENT first: nothing encrypted, nothing removed" >&2; exit 1; }
  for plain in "$dir"/diploma-*.dump; do
    [ -f "$plain" ] || continue
    age --encrypt --recipient "$recipient" --output "$plain.age.tmp" "$plain"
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
      [ -f "$dir/diploma-$(date -u +%F)$ext" ] || dump || echo "backup failed, retry in an hour" >&2
      sleep 3600
    done ;;
  *) echo "usage: backup.sh [loop | once <label> | encrypt-old]" >&2; exit 2 ;;
esac
