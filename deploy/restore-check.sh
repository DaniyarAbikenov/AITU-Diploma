#!/bin/sh
# Run on your computer, never on the server: proves that an encrypted dump can be restored.
# It restores into a throwaway PostgreSQL container (no network, data only in memory), prints
# the number of rows of every table and removes the container. The live database is not touched.
#   deploy/restore-check.sh <dump.age> <private key file>
set -eu
[ $# = 2 ] && [ -f "$1" ] && [ -f "$2" ] || { echo "usage: restore-check.sh <dump.age> <key file>" >&2; exit 2; }
root=$(cd "$(dirname "$0")/.." && pwd)
dump=$(cd "$(dirname "$1")" && pwd)/$(basename "$1")
key=$(cd "$(dirname "$2")" && pwd)/$(basename "$2")
name="restore-check-$$"

docker build --quiet --target restore-check --tag aitu-backup-check "$root/backup" >/dev/null
trap 'docker rm --force --volumes "$name" >/dev/null 2>&1' EXIT
trap 'exit 1' INT TERM
docker run --detach --name "$name" --network none --tmpfs /var/lib/postgresql/data \
  -e POSTGRES_HOST_AUTH_METHOD=trust -e POSTGRES_USER=diploma -e POSTGRES_DB=diploma \
  --volume "$dump:/dump.age:ro" --volume "$key:/key:ro" aitu-backup-check >/dev/null
# over TCP: the temporary server of the first start listens only on the socket
tries=0
until docker exec "$name" pg_isready -q -h 127.0.0.1 -U diploma -d diploma; do
  tries=$((tries + 1)); [ "$tries" -lt 60 ] || { echo "temporary PostgreSQL did not start" >&2; exit 1; }
  sleep 1
done
docker exec "$name" sh -c 'set -eo pipefail; age --decrypt --identity /key /dump.age |
  pg_restore --exit-on-error --no-owner -U diploma --dbname=diploma'
echo "restored, rows per table:"
docker exec -i "$name" psql -X -At -F ' ' -v ON_ERROR_STOP=1 -U diploma -d diploma < "$root/deploy/row-counts.sql"
