#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
PREVIOUS="$(cat var-release/previous-image)"
case "$PREVIOUS" in mesai:previous-*) ;; *) echo 'Geçerli önceki sürüm yok.'; exit 1;; esac
docker image inspect "$PREVIOUS" >/dev/null
printf 'services:\n  web:\n    image: %s\n' "$PREVIOUS" > compose.release.yaml
docker compose -f compose.yaml -f compose.release.yaml up -d --no-build web caddy
echo 'Önceki uygulama sürümü başlatıldı. Kayıtlar ve veritabanı değiştirilmedi.'
