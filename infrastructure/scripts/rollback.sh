#!/usr/bin/env bash
# Restore a previous image version.  Usage: rollback.sh [image_tag]   (default: .deploy/previous_tag)
# Database note: migrations follow expand/contract (additive), so the previous image runs on the new schema.
# Only if a migration was destructive, restore backups/pre-<tag>-*.dump manually (see docs/runbook.md).
set -euo pipefail
cd "$(dirname "$0")/../.."
TAG="${1:-$(cat .deploy/previous_tag 2>/dev/null || true)}"
[ -n "$TAG" ] || { echo "No previous tag known. Pass one explicitly: rollback.sh <tag>" >&2; exit 1; }
export IMAGE_TAG="$TAG"
echo "==> rolling back to $TAG"
docker compose pull --quiet backend frontend || true
docker compose up -d --no-deps backend frontend gateway
bash infrastructure/scripts/verify.sh "http://localhost:${HTTP_PORT:-8080}" 30
echo "$TAG" > .deploy/current_tag
echo "Rollback to $TAG verified healthy"
