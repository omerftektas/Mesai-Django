#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
umask 077
DEST="${BACKUP_DIR:-/opt/mesai-backups}"
mkdir -p "$DEST"
exec 9>"$DEST/.backup.lock"
flock -n 9 || exit 0
COMPOSE="docker compose"
if [ -f compose.release.yaml ]; then COMPOSE="docker compose -f compose.yaml -f compose.release.yaml"; fi
NAME="mesai-$(date -u +%Y%m%dT%H%M%SZ).tar.gz"
$COMPOSE exec -T web python manage.py backup_data --output "/app/var/backups/$NAME"
$COMPOSE exec -T web python manage.py verify_backup "/app/var/backups/$NAME"
$COMPOSE cp "web:/app/var/backups/$NAME" "$DEST/$NAME"
(cd "$DEST" && sha256sum "$NAME" > "$NAME.sha256")
printf '%s' "$NAME" > "$DEST/latest-verified"
# Keep 30 daily copies on both server locations; only our timestamped files match.
find "$DEST" -maxdepth 1 -type f -name 'mesai-????????T??????Z.tar.gz*' -mtime +30 -delete
$COMPOSE exec -T web python -c 'from pathlib import Path; import time; root=Path("/app/var/backups"); [p.unlink() for p in root.glob("mesai-????????T??????Z.tar.gz") if time.time()-p.stat().st_mtime>31*86400]'
$COMPOSE exec -T web python -c 'from pathlib import Path; Path("/app/var/backups/latest-verified").touch()'
echo "Yedek ve deneme geri yüklemesi başarılı: $NAME"
