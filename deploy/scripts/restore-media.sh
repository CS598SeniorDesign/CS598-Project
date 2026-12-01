#!/bin/sh
# Restore uploaded files (profile covers) from the bucket that backup-db.sh mirrors them to.
#
# Usage (from the deploy directory):
#   scripts/restore-media.sh                      copy back everything in <bucket>/media/
#   scripts/restore-media.sh 20261201T031500Z     copy back the files moved to media-deleted/<that run>/ instead,
#                                                 i.e. the covers that were deleted or replaced before that backup run
#
# Files are copied into the media_data volume, overwriting any with the same name. Files that exist only on the server
# are kept, so this is safe to run while the site is up. Settings come from .env (BACKUP_S3_*).

set -eu

cd "$(dirname "$0")/.."

env_value() {
  grep -E "^$1=" .env | tail -n 1 | cut -d= -f2-
}
BACKUP_S3_BUCKET=$(env_value BACKUP_S3_BUCKET)
if [ -z "$BACKUP_S3_BUCKET" ]; then
  echo "BACKUP_S3_BUCKET is not set in .env." >&2
  exit 1
fi

if [ -n "${1:-}" ]; then
  source_dir="media-deleted/$1"
else
  source_dir="media"
fi

COMPOSE="docker compose -f docker-compose.prod.yml --env-file .env --env-file .image.env"
backend=$($COMPOSE ps -q backend | head -n 1)
if [ -z "$backend" ]; then
  echo "The backend container is not running; start the stack first." >&2
  exit 1
fi

echo "Copying store:${BACKUP_S3_BUCKET}/${source_dir}/ into the media volume..."
docker run --rm \
  --volumes-from "$backend" \
  -e RCLONE_CONFIG_STORE_TYPE=s3 \
  -e RCLONE_CONFIG_STORE_PROVIDER=Other \
  -e RCLONE_CONFIG_STORE_ENDPOINT="$(env_value BACKUP_S3_ENDPOINT)" \
  -e RCLONE_CONFIG_STORE_REGION="$(env_value BACKUP_S3_REGION)" \
  -e RCLONE_CONFIG_STORE_ACCESS_KEY_ID="$(env_value BACKUP_S3_ACCESS_KEY_ID)" \
  -e RCLONE_CONFIG_STORE_SECRET_ACCESS_KEY="$(env_value BACKUP_S3_SECRET_ACCESS_KEY)" \
  -e RCLONE_CONFIG_STORE_FORCE_PATH_STYLE=true \
  rclone/rclone:1 copy "store:${BACKUP_S3_BUCKET}/${source_dir}/" /app/media/ --checksum --fast-list

# rclone writes as root; Django runs as appuser and must be able to replace and delete these files.
$COMPOSE exec -T -u root backend chown -R appuser:appuser /app/media
echo "Restored uploaded files from ${source_dir}/."
