#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
set -a
. ./.env
set +a
if [ -f compose.release.yaml ]; then
 docker compose -f compose.yaml -f compose.release.yaml exec -T web python manage.py monitor_system --url "https://$DOMAIN" --backup-marker /app/var/backups/latest-verified --status-file /app/var/operations/monitor.json
else
 docker compose exec -T web python manage.py monitor_system --url "https://$DOMAIN" --backup-marker /app/var/backups/latest-verified --status-file /app/var/operations/monitor.json
fi
