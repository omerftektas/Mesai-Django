#!/bin/sh
# Tests use disposable resources identified by this script, never production data.
set -eu
cd "$(dirname "$0")/.."
[ "$#" -eq 1 ] || { echo 'Kullanım: sh deploy/test.sh surum-imaji'; exit 2; }
export MESAI_TEST_IMAGE="$1"
PROJECT="mesai-check-$(date -u +%Y%m%d%H%M%S)-$$"
cleanup() {
 status=$?
 trap - EXIT HUP INT TERM
 docker compose -p "$PROJECT" -f deploy/compose.test.yaml down --volumes --remove-orphans || { echo 'Geçici test kaynakları temizlenemedi.'; [ "$status" -ne 0 ] || status=1; }
 exit "$status"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' HUP TERM
docker compose -p "$PROJECT" -f deploy/compose.test.yaml run --rm --no-deps frontend
docker compose -p "$PROJECT" -f deploy/compose.test.yaml run --rm tests
echo 'Arayüz ve PostgreSQL testleri başarılı.'
