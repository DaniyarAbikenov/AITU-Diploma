#!/bin/sh
# Run on your computer: copies the encrypted dumps from the server, so they survive the loss of the server.
#   BACKUP_HOST=deploy@SERVER_IP deploy/pull-backups.sh
set -eu
umask 077
: "${BACKUP_HOST:?set BACKUP_HOST=deploy@server}"
dest=${BACKUP_DEST:-$HOME/Backups/aitu-diploma}
key=${BACKUP_SSH_KEY:-$HOME/.ssh/aitu_deploy}
container=${BACKUP_CONTAINER:-aitu-diploma-backup-1}

remote() { ssh -n -i "$key" -o BatchMode=yes -o ConnectTimeout=20 "$BACKUP_HOST" "$@"; }

mkdir -p "$dest"
chmod 700 "$dest"
names=$(remote "docker exec $container find /backups -name 'diploma-*.dump.age'")
for path in $names; do
  file=${path##*/}
  case $file in *[!a-zA-Z0-9._-]*) continue ;; esac
  [ -f "$dest/$file" ] && continue
  remote "docker exec $container cat /backups/$file" > "$dest/$file.tmp"
  if [ "$(head -n 1 "$dest/$file.tmp")" = "age-encryption.org/v1" ]; then
    mv "$dest/$file.tmp" "$dest/$file"
    echo "copied: $file"
  else
    rm -f "${dest:?}/${file:?}.tmp"
    echo "not an encrypted dump, skipped: $file" >&2
  fi
done

# by the date in the name: a dump made today or yesterday (UTC) must be here, otherwise keep everything and fail
fresh=
for day in $(date -u +%F) $(date -u -v-1d +%F 2>/dev/null || date -u -d yesterday +%F); do
  for f in "$dest/diploma-$day"*.dump.age; do [ -f "$f" ] && fresh=1; done
done
[ -n "$fresh" ] || { echo "no dump of the last two days: check the backup container on the server" >&2; exit 1; }
find "${dest:?}" -name 'diploma-*.dump.age' -mtime +"${BACKUP_LOCAL_KEEP_DAYS:-60}" -delete
