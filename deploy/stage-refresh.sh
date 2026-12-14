#!/usr/bin/env bash
# Replaces the stage database with a copy of production. Run on the server as deploy (or from the
# «Refresh stage data» workflow). Production is only read (pg_dump); the dump goes through a pipe and is never
# written to disk. Stage sign-ins are dropped: production sessions are useless there anyway (another JWT_SECRET).
# Passwords are copied, so the same e-mail and password sign in on stage.
set -euo pipefail

prod_db=${PROD_DB:-aitu-diploma-db-1}
stage_db=${STAGE_DB:-aitu-diploma-stage-db-1}
stage_backend=${STAGE_BACKEND:-aitu-diploma-stage-backend-1}

for c in "$prod_db" "$stage_db" "$stage_backend"; do
  docker inspect "$c" >/dev/null 2>&1 || { echo "container $c not found: is stage set up?" >&2; exit 1; }
done

# the backend is stopped so nothing writes while the tables are replaced, and it is started again whatever happens
docker stop "$stage_backend" >/dev/null
trap 'docker start "$stage_backend" >/dev/null' EXIT

docker exec "$prod_db" pg_dump --format=custom -U diploma -d diploma \
  | docker exec -i "$stage_db" pg_restore --clean --if-exists --no-owner --single-transaction --exit-on-error \
      -U diploma -d diploma
docker exec "$stage_db" psql -X -q -U diploma -d diploma -c 'DELETE FROM auth_sessions'
# on start the stage backend adds the columns the dev code has and production has not yet
echo "stage data replaced with a copy of production: $(date -u +%FT%TZ)"
