#!/usr/bin/env bash
# Safe deploy. Usage: deploy.sh <image_tag>
# Order: remember previous tag -> back up DB -> pull -> migrate (abort on failure, old stack untouched)
#        -> switch containers -> verify health -> auto-rollback if unhealthy.
set -euo pipefail
cd "$(dirname "$0")/../.."
TAG="${1:?usage: deploy.sh <image_tag>}"
STATE=.deploy; mkdir -p "$STATE" backups
PREV="$(cat "$STATE/current_tag" 2>/dev/null || echo "")"
export IMAGE_TAG="$TAG"
dc() { docker compose "$@"; }

echo "==> [S9] backing up database"
if dc ps --status running db 2>/dev/null | grep -q db; then
  dc exec -T db pg_dump -U bcom -d bcom_kyc -Fc > "backups/pre-${TAG}-$(date +%Y%m%d%H%M%S).dump"
fi
echo "==> pulling images ($TAG)"
dc pull --quiet backend frontend || echo "(pull skipped: building locally)"
dc up -d db
echo "==> [S9] running migrations"
if ! dc run --rm migrate; then
  echo "MIGRATION FAILED: deployment aborted, running containers were not changed." >&2
  exit 2
fi
echo "==> [S7] switching to $TAG"
dc up -d --remove-orphans backend frontend gateway
echo "==> [S11] verifying health"
if bash infrastructure/scripts/verify.sh "http://localhost:${HTTP_PORT:-8080}" 30; then
  [ -n "$PREV" ] && echo "$PREV" > "$STATE/previous_tag"
  echo "$TAG" > "$STATE/current_tag"
  echo "Deployed $TAG"
else
  echo "==> [S10] health check failed, rolling back to ${PREV:-<none>}" >&2
  [ -n "$PREV" ] && bash infrastructure/scripts/rollback.sh "$PREV"
  exit 1
fi
