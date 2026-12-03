#!/bin/sh
set -e

# Development only: the backend_venv volume keeps the packages installed when it was first created, so it misses
# dependencies added later. Bring it in line with uv.lock (fast when nothing changed). Only the backend container sets
# this, so containers sharing the volume never install at the same time.
if [ "${SYNC_DEPENDENCIES:-false}" = "true" ]; then
  echo "Syncing Python dependencies with uv.lock..."
  uv sync --locked --no-install-project
fi

echo "Waiting for database..."
i=0
until out=$(python manage.py check --database default 2>&1); do
  i=$((i+1))
  echo "Database check failed (attempt $i):"
  echo "$out" | tail -n 5
  [ "$i" -ge 30 ] && { echo "Giving up."; exit 1; }
  sleep 2
done

if [ -n "$PROMETHEUS_MULTIPROC_DIR" ]; then
  # Metrics files left by a previous run would be counted again.
  rm -rf "$PROMETHEUS_MULTIPROC_DIR"
  mkdir -p "$PROMETHEUS_MULTIPROC_DIR"
fi

if [ "${RUN_MIGRATIONS:-true}" = "true" ]; then
  echo "Applying database migrations..."
  python manage.py migrate --noinput
  # Site name and domain used in verification and password-reset emails (from SITE_NAME and FRONTEND_URL).
  python manage.py sync_site
fi

echo "Starting application..."
exec "$@"