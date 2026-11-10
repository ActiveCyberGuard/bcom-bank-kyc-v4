#!/usr/bin/env bash
# Generates a .env with fresh random secrets. Refuses to overwrite an existing one.
set -euo pipefail
cd "$(dirname "$0")/../.."
[ -e .env ] && { echo ".env already exists, not overwriting." >&2; exit 1; }
rand() { python3 -c "import secrets;print(secrets.token_urlsafe($1))"; }
fkey() { python3 -c "import os,base64;print(base64.urlsafe_b64encode(os.urandom(32)).decode())"; }
sed -e "s|^POSTGRES_PASSWORD=.*|POSTGRES_PASSWORD=$(rand 24)|" \
    -e "s|^SECRET_KEY=.*|SECRET_KEY=$(rand 48)|" \
    -e "s|^FIELD_ENCRYPTION_KEY=.*|FIELD_ENCRYPTION_KEY=$(fkey)|" \
    -e "s|^GRAFANA_ADMIN_PASSWORD=.*|GRAFANA_ADMIN_PASSWORD=$(rand 18)|" .env.example > .env
chmod 600 .env
echo "Created .env with fresh secrets. Back it up: losing FIELD_ENCRYPTION_KEY makes stored PII unrecoverable."
