#!/bin/sh
# Run from the project directory after replacing source files. Never removes database volumes.
set -eu
cd "$(dirname "$0")/.."
umask 077
exec 8>/tmp/mesai-release.lock
flock -n 8 || { echo 'Başka bir güncelleme çalışıyor.'; exit 1; }
ID="$(date -u +%Y%m%dT%H%M%SZ)"
COMPOSE="docker compose"
if [ -f compose.release.yaml ]; then COMPOSE="docker compose -f compose.yaml -f compose.release.yaml"; fi
CONTAINER="$($COMPOSE ps -q web)"
[ -n "$CONTAINER" ] || { echo 'Önce ilk kurulumu tamamlayın.'; exit 1; }
OLD="$(docker inspect --format '{{.Image}}' "$CONTAINER")"
docker image tag "$OLD" "mesai:previous-$ID"
docker build -t "mesai:release-$ID" .
# Stop before touching the running release if any check fails.
sh deploy/test.sh "mesai:release-$ID"
sh deploy/backup.sh
mkdir -p var-release
printf '%s' "mesai:previous-$ID" > var-release/previous-image
printf 'services:\n  web:\n    image: mesai:release-%s\n' "$ID" > compose.release.yaml
docker compose -f compose.yaml -f compose.release.yaml up -d --no-build web caddy
READY=0
for attempt in $(seq 1 60); do
 if docker compose -f compose.yaml -f compose.release.yaml exec -T web python manage.py check --deploy --fail-level ERROR && docker compose -f compose.yaml -f compose.release.yaml exec -T web python -c 'import json,os,urllib.request; r=urllib.request.urlopen("https://"+os.environ["DJANGO_ALLOWED_HOSTS"]+"/health/",timeout=5); assert r.status==200 and json.load(r).get("status")=="ok"'; then READY=1; break; fi
 sleep 2
done
if [ "$READY" = 1 ]; then
    echo 'Güncelleme ve HTTPS sağlık kontrolü başarılı. Giriş ve QR kabul kontrolünü tamamlayın.'
else
    sh deploy/rollback.sh
    exit 1
fi
